"""v1.10.0 复刻 WeKnora 三期（对话体验增强）测试。

覆盖（LLD §1.10.4 v1.10.0 小节 / 复刻路线 roadmap.md 第三批）：
- db 层：message_usage 落库与聚合 / fork_session / search_qa_records / count_turns
- API：GET /api/usage/summary（本人口径 / admin all / employee 403）
- API：POST /api/sessions/{id}/fork（全量 / 按轮 / 越权 404 / 非法 turns 400）
- 分叉上下文播种：图输入 messages（add_messages reducer）检查点连续性
- API：GET /api/sessions/search（命中 / 用户隔离 / 空词 400）
- 首轮 meta 标题事件：离线跳过（不伪造标题）；_auto_title 清洗纯函数

遵循离线口径：monkeypatch 各 api 子模块的 get_cfg（夹具与 test_api.py 同源）。
"""

import importlib
import sys
import uuid
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage, HumanMessage  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（同 test_api.py）。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _seed_user(cfg, name="lisi", role="employee"):
    """注册测试用户，返回 (username, password)。"""
    from auth import register
    from db import init_db
    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, name, "pw123456")
    return name, "pw123456"


def _token(client, username, password):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["token"]


def _seed_session_with_turns(cfg, user_id=1, turns=3, title="样例会话"):
    """造一个带 N 轮问答的会话，返回 thread_id。"""
    from db import create_session, save_qa_record
    tid = str(uuid.uuid4())
    create_session(cfg.db_path_abs, tid, user_id=user_id, title=title)
    for i in range(turns):
        save_qa_record(cfg.db_path_abs, tid, f"问题{i + 1}", f"回答{i + 1}", False, None)
    return tid


# ---------- db 层：消息用量 ----------

class TestUsageDb:
    def test_save_and_summary(self, offline_cfg):
        from db import create_session, init_db, save_message_usage, save_qa_record, usage_summary
        init_db(offline_cfg.db_path_abs)
        tid = _seed_session_with_turns(offline_cfg, turns=1)
        save_qa_record(offline_cfg.db_path_abs, tid, "q", "a", False, None)
        save_message_usage(offline_cfg.db_path_abs, tid, 1, "kb", "m1",
                           {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}, 100)
        save_message_usage(offline_cfg.db_path_abs, tid, 1, "refuse", "m1", None, 50)
        s = usage_summary(offline_cfg.db_path_abs, user_id=1, days=7)
        assert s["totals"]["turns"] == 2
        # 上游未上报 token 的轮次不计入 token 合计（不伪造 0）
        assert s["totals"]["with_tokens"] == 1
        assert s["totals"]["total_tokens"] == 15
        assert s["totals"]["avg_duration_ms"] == 75
        routes = {r["route"]: r for r in s["by_route"]}
        assert routes["kb"]["turns"] == 1 and routes["kb"]["total_tokens"] == 15
        assert routes["refuse"]["turns"] == 1 and routes["refuse"]["total_tokens"] == 0
        assert sum(d["turns"] for d in s["by_day"]) == 2
        assert len(s["by_day"]) == 7

    def test_summary_user_isolation(self, offline_cfg):
        from db import create_session, init_db, save_message_usage, usage_summary
        init_db(offline_cfg.db_path_abs)
        tid1 = _seed_session_with_turns(offline_cfg, user_id=1, turns=0)
        tid2 = _seed_session_with_turns(offline_cfg, user_id=2, turns=0)
        save_message_usage(offline_cfg.db_path_abs, tid1, 1, "kb", None, None, 10)
        save_message_usage(offline_cfg.db_path_abs, tid2, 2, "kb", None, None, 20)
        assert usage_summary(offline_cfg.db_path_abs, user_id=1)["totals"]["turns"] == 1
        # None = admin 全量
        assert usage_summary(offline_cfg.db_path_abs, None)["totals"]["turns"] == 2


# ---------- db 层：会话分叉 ----------

class TestForkDb:
    def test_fork_full_and_partial(self, offline_cfg):
        from db import fork_session, get_history, init_db
        init_db(offline_cfg.db_path_abs)
        tid = _seed_session_with_turns(offline_cfg, user_id=1, turns=3)
        new_id, copied = fork_session(offline_cfg.db_path_abs, tid, None, "全量分支")
        assert copied == 3
        hist = get_history(offline_cfg.db_path_abs, new_id)
        assert [h["question"] for h in hist] == ["问题1", "问题2", "问题3"]
        new_id2, copied2 = fork_session(offline_cfg.db_path_abs, tid, 1, "按轮分支")
        assert copied2 == 1
        assert [h["question"] for h in get_history(offline_cfg.db_path_abs, new_id2)] == ["问题1"]

    def test_fork_ownership_and_missing(self, offline_cfg):
        from db import fork_session, get_session_user, init_db
        init_db(offline_cfg.db_path_abs)
        tid = _seed_session_with_turns(offline_cfg, user_id=1, turns=1)
        # 分叉者归属：admin 分叉他人会话时副本归 admin
        new_id, _ = fork_session(offline_cfg.db_path_abs, tid, None, "x", owner_user_id=99)
        assert get_session_user(offline_cfg.db_path_abs, new_id) == 99
        # 缺省沿用源会话归属
        new_id2, _ = fork_session(offline_cfg.db_path_abs, tid, None, "y")
        assert get_session_user(offline_cfg.db_path_abs, new_id2) == 1
        assert fork_session(offline_cfg.db_path_abs, "no-such", None, "z") is None


# ---------- db 层：内容搜索 ----------

class TestSearchDb:
    def test_search_match_and_isolation(self, offline_cfg):
        from db import create_session, init_db, save_qa_record, search_qa_records
        init_db(offline_cfg.db_path_abs)
        tid1 = _seed_session_with_turns(offline_cfg, user_id=1, turns=0, title="甲的会话")
        tid2 = _seed_session_with_turns(offline_cfg, user_id=2, turns=0, title="乙的会话")
        save_qa_record(offline_cfg.db_path_abs, tid1, "年假有几天", "五天", False, None)
        save_qa_record(offline_cfg.db_path_abs, tid2, "报销流程是什么", "先提交", False, None)
        # 命中问题与回答两个通道
        hits = search_qa_records(offline_cfg.db_path_abs, 1, "年假")
        assert len(hits) == 1 and hits[0]["session_id"] == tid1
        assert hits[0]["session_title"] == "甲的会话" and hits[0]["turn_id"]
        hits2 = search_qa_records(offline_cfg.db_path_abs, 1, "报销")
        assert len(hits2) == 0  # 员工搜不到他人问答
        # admin（None）全量
        assert len(search_qa_records(offline_cfg.db_path_abs, None, "流程")) == 1
        assert search_qa_records(offline_cfg.db_path_abs, None, "  ") == []

    def test_search_snippet_truncation(self, offline_cfg):
        from db import SEARCH_SNIPPET_LEN, create_session, init_db, save_qa_record, search_qa_records
        init_db(offline_cfg.db_path_abs)
        tid = _seed_session_with_turns(offline_cfg, user_id=1, turns=0)
        save_qa_record(offline_cfg.db_path_abs, tid, "问", "长" * 300, False, None)
        hit = search_qa_records(offline_cfg.db_path_abs, 1, "问")[0]
        assert len(hit["snippet"]) == SEARCH_SNIPPET_LEN


class TestCountTurns:
    def test_count_increments(self, offline_cfg):
        from db import count_turns, init_db, save_qa_record
        init_db(offline_cfg.db_path_abs)
        tid = _seed_session_with_turns(offline_cfg, user_id=1, turns=0)
        assert count_turns(offline_cfg.db_path_abs, tid) == 0
        save_qa_record(offline_cfg.db_path_abs, tid, "q", "a", False, None)
        assert count_turns(offline_cfg.db_path_abs, tid) == 1


# ---------- 分叉上下文播种（图级）----------

class TestSeedContext:
    def test_seed_messages_persist_across_turns(self, offline_cfg):
        """图输入 messages（add_messages reducer）播种 → 检查点跨轮保留。

        这是会话分叉的上下文机制：播种 2 条 → 首轮检查点 4 条（seed+问答
        2 条）→ 次轮不带 seed 仍 6 条（多轮连续性）。
        """
        from agent.graph import build_graph
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        g = build_graph(offline_cfg, {"id": 1, "username": "cli_user", "role": "admin"})
        tid = str(uuid.uuid4())
        cfgm = {"configurable": {"thread_id": tid}}
        seed = [HumanMessage(content="第一问"), AIMessage(content="第一答")]
        g.invoke({"question": "第二问", "messages": seed}, cfgm)
        snap = g.get_state(cfgm)
        assert len(snap.values.get("messages") or []) == 4
        g.invoke({"question": "第三问"}, cfgm)
        msgs = g.get_state(cfgm).values.get("messages") or []
        assert len(msgs) == 6
        assert msgs[0].content == "第一问"


# ---------- API：用量统计 ----------

class TestUsageApi:
    def test_usage_after_chat(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        headers = {"Authorization": f"Bearer {token}"}
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": str(uuid.uuid4())}, headers=headers)
        assert resp.status_code == 200
        resp = client.get("/api/usage/summary", headers=headers)
        assert resp.status_code == 200
        totals = resp.json()["totals"]
        assert totals["turns"] == 1
        assert totals["duration_ms_total"] >= 0
        # 离线假模型不伪造 token：with_tokens 为 0
        assert totals["with_tokens"] == 0

    def test_usage_requires_auth(self, client):
        assert client.get("/api/usage/summary").status_code == 401

    def test_usage_all_admin_gate(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import create_session, init_db, save_message_usage
        from auth import register
        init_db(offline_cfg.db_path_abs)
        register(offline_cfg.db_path_abs, "boss2", "pw123456", role="admin")
        _seed_user(offline_cfg, "emp2")
        tid = _seed_session_with_turns(offline_cfg, user_id=1, turns=0)
        save_message_usage(offline_cfg.db_path_abs, tid, 1, "kb", None, None, 10)
        admin_h = {"Authorization": f"Bearer {_token(client, 'boss2', 'pw123456')}"}
        emp_h = {"Authorization": f"Bearer {_token(client, 'emp2', 'pw123456')}"}
        # admin 全量
        resp = client.get("/api/usage/summary", params={"all": "true"}, headers=admin_h)
        assert resp.status_code == 200
        assert resp.json()["totals"]["turns"] == 1
        # admin 本人口径（user_id=1 是种子 cli_user，boss2 无用量）
        resp = client.get("/api/usage/summary", headers=admin_h)
        assert resp.json()["totals"]["turns"] == 0
        # employee 请求全量 → 403
        assert client.get("/api/usage/summary", params={"all": "true"},
                          headers=emp_h).status_code == 403


# ---------- API：会话分叉 ----------

class TestForkApi:
    def test_fork_flow(self, offline_cfg, client, api_cfg):
        name, pw = _seed_user(offline_cfg, "forker")
        token = _token(client, name, pw)
        headers = {"Authorization": f"Bearer {token}"}
        # 建一个属于 forker 的 3 轮会话
        from auth import login
        uid = login(offline_cfg.db_path_abs, name, pw)["id"]
        tid = _seed_session_with_turns(offline_cfg, user_id=uid, turns=3)
        # 全量分叉
        resp = client.post(f"/api/sessions/{tid}/fork", json={}, headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["copied_turns"] == 3
        assert data["title"].endswith("（分支）")
        # 新会话出现在本人列表
        ids = [s["id"] for s in client.get("/api/sessions", headers=headers).json()]
        assert data["session_id"] in ids
        # 按轮分叉 turns=1
        resp = client.post(f"/api/sessions/{tid}/fork", json={"turns": 1}, headers=headers)
        assert resp.json()["copied_turns"] == 1
        # 非法 turns
        assert client.post(f"/api/sessions/{tid}/fork", json={"turns": 0},
                           headers=headers).status_code == 400
        assert client.post(f"/api/sessions/{tid}/fork", json={"turns": 9},
                           headers=headers).status_code == 400

    def test_fork_ownership_404(self, offline_cfg, client, api_cfg):
        _seed_user(offline_cfg, "owner1")
        _seed_user(offline_cfg, "other1")
        from auth import login
        uid = login(offline_cfg.db_path_abs, "owner1", "pw123456")["id"]
        tid = _seed_session_with_turns(offline_cfg, user_id=uid, turns=1)
        other_h = {"Authorization": f"Bearer {_token(client, 'other1', 'pw123456')}"}
        # 员工分叉他人会话 → 404（不泄露存在性）
        assert client.post(f"/api/sessions/{tid}/fork", json={}, headers=other_h).status_code == 404
        assert client.post("/api/sessions/no-such/fork", json={},
                           headers=other_h).status_code == 404

    def test_fork_then_chat_seeds_checkpoint(self, offline_cfg, sample_data_dir, client, api_cfg):
        """分叉会话续聊：chat 链路自动播种 qa_record 历史 → 检查点完整。"""
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        name, pw = _seed_user(offline_cfg, "seeder")
        token = _token(client, name, pw)
        headers = {"Authorization": f"Bearer {token}"}
        # 先真实问答一轮（qa_record + 均为 refuse 路径，消息照写检查点）
        src_tid = str(uuid.uuid4())
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": src_tid}, headers=headers)
        assert resp.status_code == 200
        # 模拟「源会话有多轮」：手工补一轮 qa_record（不进检查点）
        from db import save_qa_record
        save_qa_record(offline_cfg.db_path_abs, src_tid, "历史追问", "历史回答", False, None)
        # 分叉（复制 2 轮）
        resp = client.post(f"/api/sessions/{src_tid}/fork", json={}, headers=headers)
        new_tid = resp.json()["session_id"]
        # 分叉会话续聊：播种应把 2 轮 QA 对（4 条）+ 当轮 2 条写进检查点
        resp = client.post("/api/chat", json={"question": "分叉后的追问",
                                              "thread_id": new_tid}, headers=headers)
        assert resp.status_code == 200
        from agent.graph import build_graph
        g = build_graph(offline_cfg, {"id": 999, "username": "x", "role": "employee"})
        msgs = g.get_state({"configurable": {"thread_id": new_tid}}).values.get("messages") or []
        contents = [m.content for m in msgs]
        assert "什么是大模型幻觉？" in contents
        assert "历史追问" in contents
        assert "分叉后的追问" in contents


# ---------- API：内容搜索 ----------

class TestSearchApi:
    def test_search_flow(self, offline_cfg, client, api_cfg):
        name, pw = _seed_user(offline_cfg, "searcher")
        token = _token(client, name, pw)
        headers = {"Authorization": f"Bearer {token}"}
        from auth import login
        uid = login(offline_cfg.db_path_abs, name, pw)["id"]
        tid = _seed_session_with_turns(offline_cfg, user_id=uid, turns=0, title="搜索源")
        from db import save_qa_record
        save_qa_record(offline_cfg.db_path_abs, tid, "年假有几天", "五天", False, None)
        resp = client.get("/api/sessions/search", params={"q": "年假"}, headers=headers)
        assert resp.status_code == 200
        hits = resp.json()
        assert len(hits) == 1
        assert hits[0]["session_id"] == tid and hits[0]["question"] == "年假有几天"
        assert hits[0]["session_title"] == "搜索源"
        # 空词 400 / 未授权 401
        assert client.get("/api/sessions/search", params={"q": " "},
                          headers=headers).status_code == 400
        assert client.get("/api/sessions/search", params={"q": "x"}).status_code == 401


# ---------- 首轮 meta 标题事件 ----------

class TestAutoTitle:
    def test_offline_chat_has_no_meta(self, offline_cfg, sample_data_dir, client, api_cfg):
        """离线模式不生成标题（保持首轮截断口径，不伪造）。"""
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": str(uuid.uuid4())},
                           headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        assert "event: meta" not in resp.text

    def test_auto_title_sanitization(self, offline_cfg):
        """_auto_title 清洗：剥引号/前缀/多行取首行/超长截断/空返回 None。"""
        from api.chat import _auto_title

        class _FakeResp:
            def __init__(self, content):
                self.content = content

        class _FakeModel:
            def __init__(self, content):
                self._content = content

            def invoke(self, messages):
                return _FakeResp(self._content)

        assert _auto_title(_FakeModel("公司年假政策\n第二行"), "公司年假有几天？") == "公司年假政策"
        assert _auto_title(_FakeModel("「报销流程」"), "报销") == "报销流程"
        assert _auto_title(_FakeModel("标题：入职指引"), "入职") == "入职指引"
        assert _auto_title(_FakeModel("字" * 50), "问") == "字" * 20  # SESSION_TITLE_LEN
        assert _auto_title(_FakeModel("   "), "问") is None
        assert _auto_title(_FakeModel(""), "问") is None
        # content blocks 形态兜底
        assert _auto_title(_FakeModel([{"text": "块形态标题"}]), "问") == "块形态标题"
