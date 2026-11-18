"""上线前验证（阶段2）补充测试：异常输入 / 并发调用 / 重复提交。

对应上线前验证流程第 2 项要求，覆盖 v1.50.0 评审修复的回归口径：
- 异常输入：空/超长 question、非法检索参数、参数 clamp 越界、他人 thread_id 越权
- 并发调用：多线程并发写 SQLite（busy_timeout 生效，无 database is locked）
  与并发 API 调用
- 重复提交：重复注册、同 thread_id 重复提问（UPSERT 收口）、重复反馈（幂等）、
  重复重命名 / 置顶

离线口径与 test_api.py 一致（假 embedding / 假模型，不依赖外部 API）。
"""

import concurrent.futures
import importlib

import pytest
from fastapi.testclient import TestClient

from tests.test_api import _seed_employee, _token

EMPLOYEE_PW = "pw123456"


# api_cfg / client 夹具定义在 test_api.py 模块内（非 conftest），本文件
# 无法直接复用，按同一口径在本地声明（monkeypatch 各 api 子模块 get_cfg）。
@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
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


def _admin_token(client, cfg):
    """注册 admin 并取 token（上传类用例需要 admin 权限）。"""
    from auth import register
    from db import init_db
    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, "upadmin", EMPLOYEE_PW, role="admin")
    return _token(client, "upadmin", EMPLOYEE_PW)


# ---------- 一、异常输入 ----------

class TestExceptionInputs:
    """异常输入：400/越权/clamp，逐项对齐评审修复口径。"""

    def test_chat_empty_question(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        resp = client.post("/api/chat", json={"question": "   ", "thread_id": "e1"},
                           headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 400

    def test_chat_overlong_question(self, offline_cfg, sample_data_dir, client, api_cfg):
        """v1.50.0 修复回归：question > 4000 字直接 400，不进 prompt 不落库。"""
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        resp = client.post(
            "/api/chat",
            json={"question": "测" * 4001, "thread_id": "e2"},
            headers={"Authorization": f"Bearer {t}"},
        )
        assert resp.status_code == 400
        assert "4000" in resp.json()["detail"]

    @pytest.mark.parametrize("params", [
        {"top_k": "5"},                # 类型错误
        {"top_k": 99},                 # 越界
        {"refuse_threshold": True},    # bool 伪装数值
        {"unknown_key": 1},            # 非白名单键
    ])
    def test_chat_invalid_params(self, offline_cfg, sample_data_dir, client, api_cfg, params):
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        resp = client.post("/api/chat", json={"question": "你好", "params": params},
                           headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 400

    def test_chat_other_users_thread_forbidden(self, offline_cfg, sample_data_dir,
                                               client, api_cfg):
        """v1.50.0 越权防线回归：非 admin 传他人 thread_id 续聊 → 404。"""
        from auth import register as db_register
        from db import count_turns, init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        # 另注册一个员工，先用他的 token 建立会话
        db_register(api_cfg.db_path_abs, "victim", EMPLOYEE_PW)
        vt = _token(client, "victim", EMPLOYEE_PW)
        resp = client.post("/api/chat", json={"question": " victim 的会话"},
                           headers={"Authorization": f"Bearer {vt}"})
        assert resp.status_code == 200
        tid = resp.json().get("thread_id") if resp.headers.get("content-type", "").startswith("application/json") else None
        # SSE 流：thread_id 在 audit 落库，从会话列表反查
        if not tid:
            sess = client.get("/api/sessions", headers={"Authorization": f"Bearer {vt}"})
            tid = sess.json()[0]["id"]
        # 张三拿 victim 的 tid 续聊 → 404
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        resp = client.post("/api/chat", json={"question": "越权续聊", "thread_id": tid},
                           headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 404
        assert count_turns(api_cfg.db_path_abs, tid) == 1  # victim 仅本人 1 轮，张三未写入

    def test_admin_can_touch_any_thread(self, offline_cfg, sample_data_dir, client, api_cfg):
        """admin 保留全量续聊口径（与 history 一致），不受越权闸影响。"""
        from auth import register as db_register
        from db import init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        db_register(api_cfg.db_path_abs, "victim2", EMPLOYEE_PW)
        vt = _token(client, "victim2", EMPLOYEE_PW)
        client.post("/api/chat", json={"question": "v2 的会话"},
                    headers={"Authorization": f"Bearer {vt}"})
        sess = client.get("/api/sessions", headers={"Authorization": f"Bearer {vt}"})
        tid = sess.json()[0]["id"]
        db_register(api_cfg.db_path_abs, "adm", EMPLOYEE_PW, role="admin")
        at = _token(client, "adm", EMPLOYEE_PW)
        resp = client.post("/api/chat", json={"question": "管理员接管", "thread_id": tid},
                           headers={"Authorization": f"Bearer {at}"})
        assert resp.status_code == 200

    def test_trend_days_clamped(self, offline_cfg, sample_data_dir, client, api_cfg):
        """days=0 / 999 / 负数 → clamp 1..90，不抛错。"""
        from auth import register as db_register
        from db import init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        db_register(api_cfg.db_path_abs, "admt", EMPLOYEE_PW, role="admin")
        h = {"Authorization": f"Bearer {_token(client, 'admt', EMPLOYEE_PW)}"}
        for days in (0, 999, -5):
            resp = client.get(f"/api/stats/session-trend?days={days}", headers=h)
            assert resp.status_code == 200
            body = resp.json()
            assert 1 <= len(body["days"]) <= 90

    def test_sessions_limit_clamped(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        h = {"Authorization": f"Bearer {_token(client, 'zhangsan', EMPLOYEE_PW)}"}
        assert client.get("/api/sessions?limit=0", headers=h).status_code == 200
        assert client.get("/api/sessions?limit=-1", headers=h).status_code == 200

    def test_search_empty_q(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        h = {"Authorization": f"Bearer {_token(client, 'zhangsan', EMPLOYEE_PW)}"}
        assert client.get("/api/sessions/search?q=", headers=h).status_code == 400

    def test_feedback_value_out_of_range(self, offline_cfg, sample_data_dir,
                                         client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        h = {"Authorization": f"Bearer {t}"}
        resp = client.post("/api/chat", json={"question": "反馈对象"},
                           headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 200
        tid = client.get("/api/sessions", headers=h).json()[0]["id"]
        resp = client.post(f"/api/sessions/{tid}/feedback",
                           json={"question": "反馈对象", "value": 5}, headers=h)
        assert resp.status_code == 400

    def test_upload_oversize_rejected(self, offline_cfg, sample_data_dir, client, api_cfg):
        """v1.50.0 回归：上传 >50MB 直接 400，不进 file.read() 不落盘入库。"""
        at = _admin_token(client, api_cfg)
        big = b"x" * (50 * 1024 * 1024 + 1)
        resp = client.post("/api/docs",
                           files={"file": ("big.md", big, "text/markdown")},
                           headers={"Authorization": f"Bearer {at}"})
        assert resp.status_code == 400
        assert "50MB" in resp.json()["detail"]

    def test_sse_error_event_on_midstream_failure(self, offline_cfg, sample_data_dir,
                                                  client, api_cfg, monkeypatch):
        """v1.50.0 回归：流中途异常 → SSE 显式发 error 事件，而非无提示截断。"""
        from langchain_core.messages import AIMessageChunk

        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)

        class _BoomGraph:
            def get_state(self, _cfg):
                from types import SimpleNamespace
                return SimpleNamespace(values={})

            def stream(self, _inp, _cfg, stream_mode=None):
                yield ("messages",
                       (AIMessageChunk(content="部分"), {"langgraph_node": "kb_node"}))
                raise RuntimeError("模拟流中途崩溃")

        import api.chat as chat_mod
        monkeypatch.setattr(chat_mod, "build_graph", lambda *a, **k: _BoomGraph())
        resp = client.post("/api/chat", json={"question": "你好", "thread_id": "boom-1"},
                           headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 200
        assert "event: error" in resp.text
        assert "服务执行异常" in resp.text


# ---------- 二、并发调用 ----------

class TestConcurrentCalls:
    """并发调用：多线程并发写同一 SQLite 库 + 并发 API 请求。"""

    def test_concurrent_db_writes_no_locked_error(self, offline_cfg):
        """v1.50.0 busy_timeout 回归：10 线程并发写 message_usage 全部成功。"""
        from db import init_db, save_message_usage
        init_db(offline_cfg.db_path_abs)

        def write(i):
            # 签名：(db_path, session_id, user_id, route, model_name, usage, duration_ms)
            save_message_usage(offline_cfg.db_path_abs, f"t-{i}", 1, "kb",
                               None, {"total_tokens": 100 + i}, 50 + i)
            return True

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
            results = list(pool.map(write, range(10)))
        assert all(results)
        # 行数对账：并发不丢写
        import sqlite3
        conn = sqlite3.connect(offline_cfg.db_path_abs)
        n = conn.execute("SELECT COUNT(*) FROM message_usage").fetchone()[0]
        conn.close()
        assert n == 10

    def test_concurrent_api_requests(self, offline_cfg, sample_data_dir, client, api_cfg):
        """TestClient 多线程并发请求（健康检查 + 会话列表）全部 200。"""
        _seed_employee(api_cfg, sample_data_dir)
        h = {"Authorization": f"Bearer {_token(client, 'zhangsan', EMPLOYEE_PW)}"}

        def hit(i):
            if i % 2:
                r = client.get("/api/health")
            else:
                r = client.get("/api/sessions", headers=h)
            return r.status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            codes = list(pool.map(hit, range(16)))
        assert all(c == 200 for c in codes)

    def test_concurrent_chat_same_db(self, offline_cfg, sample_data_dir, client, api_cfg):
        """并发 SSE 问答落库：3 线程各 1 轮，qa_record 3 条、会话 3 个。"""
        from db import get_conn, init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        h = {"Authorization": f"Bearer {t}"}

        def ask(i):
            r = client.post("/api/chat", json={"question": f"并发问题{i}",
                                               "thread_id": f"cc-{i}"},
                            headers=h)
            return r.status_code

        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
            codes = list(pool.map(ask, range(3)))
        assert all(c == 200 for c in codes)
        conn = get_conn(api_cfg.db_path_abs)
        turns = conn.execute(
            "SELECT COUNT(*) FROM qa_record WHERE session_id LIKE 'cc-%'"
        ).fetchone()[0]
        sessions = conn.execute(
            "SELECT COUNT(*) FROM session WHERE id LIKE 'cc-%'"
        ).fetchone()[0]
        conn.close()
        assert turns == 3
        assert sessions == 3


# ---------- 三、重复提交 ----------

class TestDuplicateSubmission:
    """重复提交：注册唯一性 / 会话 UPSERT 收口 / 反馈与重命名幂等。"""

    def test_duplicate_register_rejected(self, offline_cfg, sample_data_dir,
                                         client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        r1 = client.post("/api/auth/register",
                         json={"username": "dup", "password": EMPLOYEE_PW})
        assert r1.status_code == 200
        r2 = client.post("/api/auth/register",
                         json={"username": "dup", "password": EMPLOYEE_PW})
        assert r2.status_code == 400  # auth.register ValueError → 400

    def test_duplicate_chat_same_thread_single_session(self, offline_cfg,
                                                       sample_data_dir, client, api_cfg):
        """同 thread_id 重复提问：session UPSERT 单行、qa_record 累计轮次。"""
        from db import count_turns, get_conn, init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        h = {"Authorization": f"Bearer {t}"}
        for i in range(2):
            resp = client.post("/api/chat", json={"question": f"重复提问{i}",
                                                  "thread_id": "dup-t"},
                               headers=h)
            assert resp.status_code == 200
        conn = get_conn(api_cfg.db_path_abs)
        n = conn.execute("SELECT COUNT(*) FROM session WHERE id='dup-t'").fetchone()[0]
        conn.close()
        assert n == 1
        assert count_turns(api_cfg.db_path_abs, "dup-t") == 2

    def test_duplicate_feedback_idempotent(self, offline_cfg, sample_data_dir,
                                           client, api_cfg):
        """同一 (会话, 问题) 重复反馈：更新而非新增，行数恒为 1。"""
        from db import get_conn, init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        h = {"Authorization": f"Bearer {t}"}
        client.post("/api/chat", json={"question": "幂等反馈"},
                    headers={"Authorization": f"Bearer {t}"})
        tid = client.get("/api/sessions", headers=h).json()[0]["id"]
        for v in (1, -1, 0):
            resp = client.post(f"/api/sessions/{tid}/feedback",
                               json={"question": "幂等反馈", "value": v}, headers=h)
            assert resp.status_code == 200
        conn = get_conn(api_cfg.db_path_abs)
        rows = conn.execute(
            "SELECT COUNT(*) FROM qa_record WHERE session_id=? AND question='幂等反馈'",
            (tid,)).fetchone()[0]
        conn.close()
        assert rows == 1

    def test_duplicate_rename_and_pin(self, offline_cfg, sample_data_dir,
                                      client, api_cfg):
        """重复重命名同名标题 / 重复置顶：均 200，无副作用累积。"""
        from db import init_db
        init_db(api_cfg.db_path_abs)
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", EMPLOYEE_PW)
        h = {"Authorization": f"Bearer {t}"}
        client.post("/api/chat", json={"question": "重命名对象"},
                    headers={"Authorization": f"Bearer {t}"})
        tid = client.get("/api/sessions", headers=h).json()[0]["id"]
        for _ in range(2):
            assert client.patch(f"/api/sessions/{tid}/title",
                                json={"title": "固定标题"}, headers=h).status_code == 200
            assert client.post(f"/api/sessions/{tid}/pin?pinned=true",
                               headers=h).status_code == 200
        sess = [s for s in client.get("/api/sessions", headers=h).json()
                if s["id"] == tid]
        # 置顶会话标题带 📌 前缀（前端展示约定），断言时剥离
        assert len(sess) == 1 and sess[0]["title"].lstrip("📌") == "固定标题"
        assert sess[0]["pinned"] in (1, True)

    def test_reupload_same_source_no_vector_residue(self, offline_cfg, sample_data_dir,
                                                    client, api_cfg):
        """v1.50.0 回归：同名文档重传先清旧向量切片——向量库为追加写，
        不清理则残留首轮切片并污染检索（SQLite 侧本就幂等，只验向量库）。"""
        import chromadb

        at = _admin_token(client, api_cfg)
        h = {"Authorization": f"Bearer {at}"}
        # 首传长内容（多切片）
        r1 = client.post(
            "/api/docs",
            files={"file": ("dup.md", "# 标题\n\n" + "这是用于切片的长段落内容。\n\n" * 30,
                            "text/markdown")},
            headers=h)
        assert r1.status_code == 200
        c1 = chromadb.PersistentClient(
            path=offline_cfg.persist_dir).get_collection(
            offline_cfg.collection_name).count()
        # 同名重传短内容（单切片）
        r2 = client.post(
            "/api/docs",
            files={"file": ("dup.md", "# 标题\n\n重传后的短内容", "text/markdown")},
            headers=h)
        assert r2.status_code == 200
        c2 = chromadb.PersistentClient(
            path=offline_cfg.persist_dir).get_collection(
            offline_cfg.collection_name).count()
        # 若旧切片未清理，c2 必然 ≥ c1；清理后应等于新内容的切片数（明显更少）
        assert c2 < c1, f"重传后向量数未减少（{c1} → {c2}），旧切片残留"
