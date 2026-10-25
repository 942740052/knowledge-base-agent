"""v1.18.3 会话管理收尾 + 引用细节两件测试。"""

import importlib
import sys
import uuid
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.documents import Document  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.automations",
                "api.notifications", "api.favorites",
                "api.mcp_services", "api.search_providers", "api.knowledge",
                "api.kb"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_headers(client, offline_cfg, name="boss18c"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


class TestSessionMgmt:
    def test_rename_pin_delete(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg)
        tid = str(uuid.uuid4())
        client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                      "thread_id": tid}, headers=headers)
        # 重命名
        r = client.patch(f"/api/sessions/{tid}/title",
                         json={"title": "我的幻觉专题"}, headers=headers)
        assert r.status_code == 200
        rows = client.get("/api/sessions", headers=headers).json()
        row = next(x for x in rows if x["id"] == tid)
        assert row["title"] == "我的幻觉专题"
        # 置顶 → 列表置首 + pinned=1
        client.post(f"/api/sessions/{tid}/pin", params={"pinned": "true"}, headers=headers)
        rows2 = client.get("/api/sessions", headers=headers).json()
        assert rows2[0]["id"] == tid and rows2[0]["pinned"] == 1
        # 取消置顶
        client.post(f"/api/sessions/{tid}/pin", params={"pinned": "false"}, headers=headers)
        rows3 = client.get("/api/sessions", headers=headers).json()
        assert next(x for x in rows3 if x["id"] == tid)["pinned"] == 0
        # 删除 → 记录级联消失
        r3 = client.delete(f"/api/sessions/{tid}", headers=headers)
        assert r3.status_code == 200
        assert client.get(f"/api/sessions/{tid}/history", headers=headers).status_code == 404
        rows4 = [x for x in client.get("/api/sessions", headers=headers).json() if x["id"] == tid]
        assert not rows4

    def test_gates(self, offline_cfg, client, api_cfg):
        from auth import register
        from db import create_session, init_db
        init_db(api_cfg.db_path_abs)
        try:
            register(api_cfg.db_path_abs, "own18", "pw123456")
        except ValueError:
            pass
        try:
            register(api_cfg.db_path_abs, "oth18", "pw123456")
        except ValueError:
            pass
        from auth import login
        uid = login(api_cfg.db_path_abs, "own18", "pw123456")["id"]
        tid = str(uuid.uuid4())
        create_session(api_cfg.db_path_abs, tid, user_id=uid, title="x")
        own = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'own18', 'password': 'pw123456'}).json()['token']}"}
        oth = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'username': 'oth18', 'password': 'pw123456'}).json()['token']}"}
        # 他人 404（rename/pin/delete 三口）
        assert client.patch(f"/api/sessions/{tid}/title", json={"title": "y"}, headers=oth).status_code == 404
        assert client.post(f"/api/sessions/{tid}/pin", headers=oth).status_code == 404
        assert client.delete(f"/api/sessions/{tid}", headers=oth).status_code == 404
        # 空标题 400
        assert client.patch(f"/api/sessions/{tid}/title", json={"title": " "}, headers=own).status_code == 400
        # 本人 OK
        assert client.post(f"/api/sessions/{tid}/pin", params={"pinned": "true"}, headers=own).status_code == 200


class TestCitationScore:
    def test_score_in_citations(self):
        """citation_details 带 score（page_content 映射最优分）。"""
        from guard.citation import citation_details
        d1 = Document(page_content="内容A", metadata={"source": "a.md", "section": "S1", "chunk_index": 0})
        d2 = Document(page_content="内容B", metadata={"source": "b.md", "section": "S2", "chunk_index": 1})
        numbered = [(1, d1), (2, d2)]
        scored = [(d1, 0.9123), (d2, 0.45)]
        out = citation_details(numbered, scored=scored)
        assert out[0]["score"] == 0.9123 and out[1]["score"] == 0.45
        # 不传 scored → score None（旧调用兼容）
        out2 = citation_details(numbered)
        assert out2[0]["score"] is None

    def test_chat_stream_final_carries_score(self, offline_cfg, sample_data_dir,
                                             client, api_cfg):
        """离线 kb 命中 → final.citations[].score 非 None。"""
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg)
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": str(uuid.uuid4())}, headers=headers)
        import json as _json
        final_line = next(l for l in resp.text.splitlines()
                          if l.startswith("data: ") and "route" in l)
        final = _json.loads(final_line[6:])
        assert final["route"] == "kb" and final["citations"]
        assert all(c.get("score") is not None for c in final["citations"])
