"""v1.12.0 复刻 WeKnora 五期（平台能力与对话闭环）测试。

覆盖（LLD §1.10.4 v1.12.0 小节 / roadmap 第五批）：
- 调度数学：parse_daily_time / next_run_at（daily 跨午夜 / interval 基准）/
  is_due（禁用不判）
- run_one 离线执行：会话（⏰ 标题）+ qa_record + run=done + creator 通知；
  agent 不存在 → failed + 通知；run_due 只跑到期项
- API automations：CRUD admin 闸 / 非法 schedule 400 / run-now 离线可跑 / runs
- API notifications：运行产生通知 / 本人隔离 / read / read-all / 未读计数
- API favorites：收藏/幂等/取消 / employee 收藏他人会话 404 / 孤儿清理
- 建议：_suggest_followups 清洗与异常 None；离线 SSE 无 suggest 事件（回归护栏）

遵循离线口径：monkeypatch 各 api 子模块的 get_cfg（夹具与 test_api.py 同源）。
"""

import importlib
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（同 test_api.py）。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.automations",
                "api.notifications", "api.favorites"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_headers(client, offline_cfg, name="boss12"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _make_automation(cfg, name="知识库巡检", agent_id=None, schedule_type="interval",
                     interval_minutes=60, creator_id=1, enabled=True):
    from db import create_automation, init_db, update_automation
    init_db(cfg.db_path_abs)
    row = create_automation(
        cfg.db_path_abs, name=name, agent_id=agent_id,
        question="总结一下知识库的最新内容", schedule_type=schedule_type,
        daily_time="09:00" if schedule_type == "daily" else None,
        interval_minutes=interval_minutes, creator_id=creator_id,
    )
    if not enabled:
        update_automation(cfg.db_path_abs, row["id"], {"enabled": 0})
    return row


# ---------- 调度数学 ----------

class TestScheduleMath:
    def test_parse_daily_time(self):
        from automation.scheduler import parse_daily_time
        assert parse_daily_time("09:00") == (9, 0)
        assert parse_daily_time("23:59") == (23, 59)
        assert parse_daily_time("24:00") is None
        assert parse_daily_time("9:0") == (9, 0)
        assert parse_daily_time("abc") is None
        assert parse_daily_time("") is None
        assert parse_daily_time(None) is None

    def test_next_run_at_daily(self):
        from automation.scheduler import next_run_at
        auto = {"schedule_type": "daily", "daily_time": "09:00"}
        now = datetime(2026, 10, 25, 8, 0)
        assert next_run_at(auto, now) == datetime(2026, 10, 25, 9, 0)  # 今日未过
        now2 = datetime(2026, 10, 25, 10, 0)
        assert next_run_at(auto, now2) == datetime(2026, 10, 26, 9, 0)  # 已过 → 明日

    def test_next_run_at_interval(self):
        from automation.scheduler import next_run_at
        now = datetime(2026, 10, 25, 10, 0)
        # 从未运行 → 已到期（返回 now）
        assert next_run_at({"schedule_type": "interval", "interval_minutes": 30},
                           now) == now
        # 间隔未到 → 未到期
        auto = {"schedule_type": "interval", "interval_minutes": 30,
                "last_run_at": "2026-10-25T09:50:00"}
        assert next_run_at(auto, now) == datetime(2026, 10, 25, 10, 20)

    def test_is_due(self):
        from automation.scheduler import is_due
        now = datetime(2026, 10, 25, 10, 0)
        due = {"schedule_type": "interval", "interval_minutes": 30, "enabled": 1}
        assert is_due(due, now) is True  # 从未运行
        not_due = {**due, "last_run_at": "2026-10-25T09:50:00"}
        assert is_due(not_due, now) is False  # 间隔未到
        assert is_due({**not_due, "enabled": 0}, now) is False  # 禁用不判


# ---------- 执行链路（离线） ----------

class TestRunOne:
    def test_run_one_offline_full_flow(self, offline_cfg):
        """离线执行：会话（⏰ 标题）+ qa_record + run=done + creator 通知。"""
        from automation.scheduler import run_one
        from db import init_db, list_notifications
        init_db(offline_cfg.db_path_abs)
        auto = _make_automation(offline_cfg, agent_id=None)
        result = run_one(offline_cfg, auto, datetime.now())
        assert result["status"] == "done"
        # 会话落库且标题带 ⏰ 前缀
        from db import get_history, get_session_title_raw
        title = get_session_title_raw(offline_cfg.db_path_abs, result["session_id"])
        assert title.startswith("⏰") and "知识库巡检" in title
        # qa_record 落库（图内 audit_node）
        assert get_history(offline_cfg.db_path_abs, result["session_id"])
        # 运行记录 done
        from db import get_automation, list_automation_runs
        run = list_automation_runs(offline_cfg.db_path_abs, auto["id"])[0]
        assert run["status"] == "done" and run["session_id"] == result["session_id"]
        assert run["answer_preview"] and run["duration_ms"] >= 0
        # creator 通知
        notifs = list_notifications(offline_cfg.db_path_abs, auto["creator_id"])
        assert any("执行完成" in n["title"] for n in notifs)
        # 最近运行状态刷新
        assert get_automation(offline_cfg.db_path_abs, auto["id"])["last_status"] == "done"

    def test_run_one_missing_agent_fails(self, offline_cfg):
        """agent 不存在 → failed run + 通知，不抛异常。"""
        from automation.scheduler import run_one
        from db import init_db, list_automation_runs, list_notifications
        init_db(offline_cfg.db_path_abs)
        auto = _make_automation(offline_cfg, agent_id=99999)
        result = run_one(offline_cfg, auto, datetime.now())
        assert result["status"] == "failed"
        run = list_automation_runs(offline_cfg.db_path_abs, auto["id"])[0]
        assert run["status"] == "failed" and run["error"]
        notifs = list_notifications(offline_cfg.db_path_abs, auto["creator_id"])
        assert any("执行失败" in n["title"] for n in notifs)

    def test_run_due_only_enabled_and_due(self, offline_cfg):
        from automation.scheduler import run_due
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        a1 = _make_automation(offline_cfg, name="到期任务")  # 从未运行 → 到期
        a2 = _make_automation(offline_cfg, name="未到期任务", interval_minutes=60)
        from db import set_automation_run_state
        set_automation_run_state(offline_cfg.db_path_abs, a2["id"],
                                 datetime.now().isoformat(timespec="seconds"), "done")
        a3 = _make_automation(offline_cfg, name="禁用任务", enabled=False)
        results = run_due(offline_cfg)
        ran_ids = {r["automation_id"] for r in results}
        assert a1["id"] in ran_ids
        assert a2["id"] not in ran_ids and a3["id"] not in ran_ids


# ---------- API：自动化 ----------

class TestAutomationsApi:
    def test_crud_and_admin_gate(self, offline_cfg, client, api_cfg):
        headers = _admin_headers(client, api_cfg)
        # employee 403
        from auth import register
        try:
            register(api_cfg.db_path_abs, "emp12", "pw123456")
        except ValueError:
            pass
        emp_token = client.post("/api/auth/login",
                                json={"username": "emp12", "password": "pw123456"}).json()["token"]
        assert client.get("/api/automations",
                          headers={"Authorization": f"Bearer {emp_token}"}).status_code == 403
        # 创建（非法 schedule 400）
        assert client.post("/api/automations", json={
            "name": "x", "question": "q", "schedule_type": "daily",
            "daily_time": "99:99"}, headers=headers).status_code == 400
        assert client.post("/api/automations", json={
            "name": "x", "question": "q", "schedule_type": "interval",
            "interval_minutes": 1}, headers=headers).status_code in (400, 422)
        resp = client.post("/api/automations", json={
            "name": "每日简报", "question": "总结知识库",
            "schedule_type": "daily", "daily_time": "09:00"}, headers=headers)
        assert resp.status_code == 200
        auto_id = resp.json()["id"]
        # 列表含 runs 计数
        rows = client.get("/api/automations", headers=headers).json()
        assert any(a["id"] == auto_id and a["runs"] == 0 for a in rows)
        # PATCH
        assert client.patch(f"/api/automations/{auto_id}", json={
            "name": "每日简报 v2", "question": "总结知识库",
            "schedule_type": "interval", "interval_minutes": 30,
        }, headers=headers).status_code == 200
        # run-now（离线可跑）
        resp = client.post(f"/api/automations/{auto_id}/run", headers=headers)
        assert resp.status_code == 200 and resp.json()["status"] == "done"
        # runs 历史
        runs = client.get(f"/api/automations/{auto_id}/runs", headers=headers).json()
        assert runs and runs[0]["status"] == "done"
        # DELETE
        assert client.delete(f"/api/automations/{auto_id}",
                             headers=headers).status_code == 200
        assert client.get(f"/api/automations/{auto_id}/runs",
                          headers=headers).status_code == 404


# ---------- API：通知 ----------

class TestNotificationsApi:
    def test_flow_and_isolation(self, offline_cfg, client, api_cfg):
        from auth import get_user_by_username
        headers = _admin_headers(client, api_cfg)
        uid = get_user_by_username(api_cfg.db_path_abs, "boss12")["id"]
        auto = _make_automation(api_cfg, name="通知源", creator_id=uid)
        from automation.scheduler import run_one
        run_one(api_cfg, auto, datetime.now())
        # 本人收到
        data = client.get("/api/notifications", headers=headers).json()
        assert data["unread"] >= 1
        assert any(n["type"] == "automation" for n in data["items"])
        # 他人隔离
        from auth import register
        try:
            register(api_cfg.db_path_abs, "emp12b", "pw123456")
        except ValueError:
            pass
        emp_token = client.post("/api/auth/login",
                                json={"username": "emp12b", "password": "pw123456"}).json()["token"]
        other = client.get("/api/notifications",
                           headers={"Authorization": f"Bearer {emp_token}"}).json()
        assert other["unread"] == 0
        # 单条置读 + 归属校验
        nid = data["items"][0]["id"]
        assert client.post(f"/api/notifications/{nid}/read", headers=headers).json() == {"read": True}
        assert client.post(f"/api/notifications/{nid}/read",
                           headers={"Authorization": f"Bearer {emp_token}"}).status_code == 404
        # 全部置读
        marked = client.post("/api/notifications/read-all", headers=headers).json()["marked"]
        assert client.get("/api/notifications", headers=headers).json()["unread"] == 0


# ---------- API：收藏 ----------

class TestFavoritesApi:
    def test_flow_idempotent_and_isolation(self, offline_cfg, client, api_cfg):
        from auth import login, register
        from db import create_session, init_db, save_qa_record
        init_db(api_cfg.db_path_abs)
        register(api_cfg.db_path_abs, "favuser", "pw123456")
        uid = login(api_cfg.db_path_abs, "favuser", "pw123456")["id"]
        headers = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'favuser', 'password': 'pw123456'}).json()['token']}"}
        tid = str(uuid.uuid4())
        create_session(api_cfg.db_path_abs, tid, user_id=uid, title="我的收藏会话")
        save_qa_record(api_cfg.db_path_abs, tid, "q", "a", False, None)
        # 收藏
        r1 = client.post("/api/favorites", json={"target_type": "session", "target_id": tid},
                         headers=headers).json()
        assert r1["created"] is True
        # 重复收藏幂等
        r2 = client.post("/api/favorites", json={"target_type": "session", "target_id": tid},
                         headers=headers).json()
        assert r2["created"] is False and r2["id"] == r1["id"]
        # 列表 JOIN 会话信息
        favs = client.get("/api/favorites", headers=headers).json()
        assert len(favs) == 1 and favs[0]["session_id"] == tid
        assert favs[0]["title"] == "我的收藏会话" and favs[0]["turns"] == 1
        # 他人会话 404（不泄露存在性）
        from auth import register as reg2
        try:
            reg2(api_cfg.db_path_abs, "other12", "pw123456")
        except ValueError:
            pass
        other_h = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'other12', 'password': 'pw123456'}).json()['token']}"}
        assert client.post("/api/favorites", json={"target_type": "session", "target_id": tid},
                           headers=other_h).status_code == 404
        # 取消
        assert client.delete(f"/api/favorites/{r1['id']}", headers=headers).json() == {"deleted": True}
        assert client.get("/api/favorites", headers=headers).json() == []
        # 孤儿清理：删除会话后收藏消失
        client.post("/api/favorites", json={"target_type": "session", "target_id": tid},
                    headers=headers)
        from db import delete_session
        delete_session(api_cfg.db_path_abs, tid)
        assert client.get("/api/favorites", headers=headers).json() == []


# ---------- 追问推荐 ----------

class TestSuggestions:
    def test_suggest_followups_pure(self, offline_cfg):
        from api.chat import _suggest_followups

        class _Resp:
            def __init__(self, c):
                self.content = c

        class _Model:
            def __init__(self, c):
                self._c = c

            def invoke(self, msgs):
                return _Resp(self._c)

        out = _suggest_followups(_Model("年假可以跨年使用吗\n1. 离职时年假怎么折算\n"), "年假有几天", "五天")
        assert out == ["年假可以跨年使用吗", "离职时年假怎么折算"]
        assert _suggest_followups(_Model("   "), "q", "a") is None

        class _Boom:
            def invoke(self, msgs):
                raise RuntimeError("上游故障")

        assert _suggest_followups(_Boom(), "q", "a") is None

    def test_offline_sse_no_suggest(self, offline_cfg, sample_data_dir, client, api_cfg):
        """离线模式不发 suggest 事件（回归护栏，行为与 v1.11 一致）。"""
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg, name="boss12b")
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": str(uuid.uuid4())},
                           headers=headers)
        assert resp.status_code == 200
        assert "event: suggest" not in resp.text
