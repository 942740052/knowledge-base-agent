"""v1.16.0 知识库语义搜索（对齐 WeKnora knowledge-search）测试。

覆盖（LLD §1.10.4 v1.16.0 小节）：
- API search：离线建库语义命中 / similarity ∈ [0,1] / chunk_index 随行 /
  employee 不可见过滤（不泄露存在性）/ 空 query 400 / top_k 钳制 / 未授权 401
- API hint：doc_count（admin 全量 / employee 可见口径）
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


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.automations",
                "api.notifications", "api.favorites",
                "api.mcp_services", "api.search_providers", "api.knowledge"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c




def _admin_headers(client, offline_cfg, name="boss13"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


class TestKnowledgeSearch:
    def test_search_hits_and_visibility(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)  # 建库 + 注册 zhangsan + 授权
        ah = _admin_headers(client, api_cfg)
        zhangsan = client.post("/api/auth/login", json={"username": "zhangsan", "password": "pw123456"}).json()["token"]
        eh = {"Authorization": f"Bearer {zhangsan}"}

        # admin 语义命中（离线假 embedding 词频匹配）
        resp = client.post("/api/knowledge/search", json={"query": "大模型幻觉", "top_k": 5}, headers=ah)
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] > 0
        first = data["results"][0]
        assert 0 <= first["similarity"] <= 1
        assert first["content"] and first["source"]
        assert "chunk_index" in first and "section" in first
        # 相似度降序
        sims = [r["similarity"] for r in data["results"]]
        assert sims == sorted(sims, reverse=True)

        # employee 已授权 → 同样命中
        resp2 = client.post("/api/knowledge/search", json={"query": "大模型幻觉"}, headers=eh)
        assert resp2.status_code == 200 and resp2.json()["count"] > 0

        # employee 不可见（撤销授权）→ 结果空（不泄露存在性）
        from auth import login as auth_login
        from db import init_db, remove_visibility
        from document.indexer import list_sources
        from config import get_embedder
        init_db(api_cfg.db_path_abs)
        for src in [r["source"] for r in list_sources(
                api_cfg.collection_name, api_cfg.persist_dir_abs, get_embedder(api_cfg))]:
            remove_visibility(api_cfg.db_path_abs, src, "employee")
        resp3 = client.post("/api/knowledge/search", json={"query": "大模型幻觉"}, headers=eh)
        assert resp3.status_code == 200 and resp3.json()["count"] == 0

    def test_validation(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        ah = _admin_headers(client, api_cfg)
        # 空 query 400
        assert client.post("/api/knowledge/search", json={"query": "  "}, headers=ah).status_code == 400
        # top_k 越界 → Pydantic 422（ge=1 le=20）
        assert client.post("/api/knowledge/search", json={"query": "x", "top_k": 99}, headers=ah).status_code == 422
        # 未授权 401
        assert client.post("/api/knowledge/search", json={"query": "x"}).status_code == 401

    def test_hint(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        ah = _admin_headers(client, api_cfg)
        resp = client.get("/api/knowledge/hint", headers=ah)
        assert resp.status_code == 200
        assert resp.json()["doc_count"] > 0
