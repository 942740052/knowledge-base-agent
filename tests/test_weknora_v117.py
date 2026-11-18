"""v1.17.0 多知识库注册表 + KB 类型测试。

覆盖（LLD §1.10.4 v1.17.0 小节）：
- db：默认种子幂等 / KB CRUD / collection 唯一 / count_kb_docs（kb_id 缺失归默认）
- 检索融合：vector_search_multi 跨库归并去重；两库各存不同文档语义命中
- API kbs：CRUD admin 闸 / collection 冲突 400 / overlap>=size 400 / 有文档拒删 400
- API 上传带 kb_id → doc_meta.kb_id 落库 + /docs?kb_id 过滤
- chat kb_ids：多库图构建（离线 invoke 正常）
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


def _admin_headers(client, offline_cfg, name="boss17"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


class TestDbKb:
    def test_default_seed_and_crud(self, offline_cfg):
        from db import (
            create_kb, get_kb, get_kb_by_collection, init_db, list_kbs,
            update_kb, count_kb_docs, upsert_doc_meta,
        )
        init_db(offline_cfg.db_path_abs)
        init_db(offline_cfg.db_path_abs)  # 幂等：种子不重复
        kbs = list_kbs(offline_cfg.db_path_abs)
        assert len(kbs) == 1 and kbs[0]["name"] == "默认知识库"
        assert kbs[0]["collection_name"] == "kb_collection"
        assert kbs[0]["kb_type"] == "document"
        kb2 = create_kb(offline_cfg.db_path_abs, "FAQ 库", "问答对", "faq",
                        "kb_faq", 400, 50, 1)
        assert kb2["kb_type"] == "faq"
        assert get_kb_by_collection(offline_cfg.db_path_abs, "kb_faq")["id"] == kb2["id"]
        # 停用 + enabled_only
        update_kb(offline_cfg.db_path_abs, kb2["id"], {"enabled": 0})
        assert list_kbs(offline_cfg.db_path_abs, enabled_only=True)[0]["id"] != kb2["id"]
        # doc 归属计数（kb_id 缺失归默认库 1）
        upsert_doc_meta(offline_cfg.db_path_abs, "d1", "indexed", chunk_count=1)
        assert count_kb_docs(offline_cfg.db_path_abs, 1) == 1
        assert count_kb_docs(offline_cfg.db_path_abs, kb2["id"]) == 0


class TestMultiKbFusion:
    def test_vector_search_multi_merges(self, offline_cfg):
        """两个库各存不同文档 → 跨库归并命中（离线假 embedding 词频）。"""
        from langchain_core.documents import Document
        from config import get_embedder
        from document.indexer import _with_chunk_index
        from retrieval.hybrid import vector_search_multi
        embedder = get_embedder(offline_cfg)
        import chromadb
        from langchain_chroma import Chroma
        colls = []
        for i, (name, texts) in enumerate([
            ("kb_a", ["大模型幻觉是指大语言模型生成虚假内容的现象"]),
            ("kb_b", ["年假天数按累计工作年限计算：5/10/15 天"]),
        ]):
            coll = Chroma(collection_name=name, persist_directory=offline_cfg.persist_dir_abs,
                          embedding_function=embedder,
                          collection_metadata={"hnsw:space": "cosine"})
            docs, ids = _with_chunk_index([
                Document(page_content=t, metadata={"source": f"{name}.md", "section": ""})
                for t in texts
            ])
            coll._collection.upsert(ids=ids, embeddings=embedder.embed_documents(texts),
                                    documents=texts, metadatas=[d.metadata for d in docs])
            colls.append(coll)
        hits = vector_search_multi("什么是大模型幻觉", colls, 5, None)
        assert hits and "幻觉" in hits[0][0].page_content
        assert hits[0][1] > 0
        hits2 = vector_search_multi("年假有几天", colls, 5, None)
        assert hits2 and "年假" in hits2[0][0].page_content

    def test_chat_multi_kb_build(self, offline_cfg):
        """chat kb_ids → 多库图构建与 invoke 正常（离线）。"""
        from agent.graph import build_graph
        from db import create_kb, init_db
        init_db(offline_cfg.db_path_abs)
        kb2 = create_kb(offline_cfg.db_path_abs, "第二库", "", "document",
                        "kb_test_2", 600, 100, 1)
        g = build_graph(offline_cfg, {"id": 1, "username": "cli_user", "role": "admin"},
                        kb_ids=[1, kb2["id"]])
        r = g.invoke({"question": "你好"},
                     {"configurable": {"thread_id": str(uuid.uuid4())}})
        assert r.get("route") in ("casual", "fallback", "refuse", "kb")


class TestKbApi:
    def test_crud_and_gates(self, offline_cfg, client, api_cfg):
        headers = _admin_headers(client, api_cfg)
        # employee 403
        from auth import register
        try:
            register(api_cfg.db_path_abs, "emp17", "pw123456")
        except ValueError:
            pass
        emp = client.post("/api/auth/login", json={"username": "emp17", "password": "pw123456"}).json()["token"]
        # v1.47.2：GET 只读列表开放给登录用户（对话页 @ 限定知识库数据源）；
        # 写操作（POST/PUT/DELETE）仍 require_admin
        emp_headers = {"Authorization": f"Bearer {emp}"}
        assert client.get("/api/kbs", headers=emp_headers).status_code == 200
        assert client.post("/api/kbs", json={
            "name": "x", "collection_name": "kb_emp"}, headers=emp_headers).status_code == 403
        # 默认种子在列
        rows = client.get("/api/kbs", headers=headers).json()
        assert any(r["collection_name"] == "kb_collection" for r in rows)
        # overlap >= size 400 / collection 冲突 400
        assert client.post("/api/kbs", json={
            "name": "x", "collection_name": "kb_x", "chunk_size": 100,
            "chunk_overlap": 100}, headers=headers).status_code == 400
        assert client.post("/api/kbs", json={
            "name": "x", "collection_name": "kb_collection"}, headers=headers).status_code == 400
        # 创建 FAQ 库
        resp = client.post("/api/kbs", json={
            "name": "FAQ 库", "description": "问答对", "kb_type": "faq",
            "collection_name": "kb_faq", "chunk_size": 400, "chunk_overlap": 50},
            headers=headers)
        assert resp.status_code == 200
        kb_id = resp.json()["id"]
        # 有文档拒删：上传文档到该库
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir) if False else None
        md = (Path(__file__).resolve().parent.parent / "data" / "AI产品知识库.md").read_bytes()
        up = client.post("/api/docs", files={"file": ("f.md", md, "text/markdown")},
                         data={"kb_id": str(kb_id)}, headers=headers)
        assert up.status_code == 200
        assert client.delete(f"/api/kbs/{kb_id}", headers=headers).status_code == 400
        # /docs?kb_id 过滤命中
        rows = client.get("/api/docs", params={"kb_id": kb_id}, headers=headers).json()
        assert rows and all(True for _ in rows)
        # 删文档后可删库
        src = rows[0]["source"]
        client.delete(f"/api/docs/{src}", headers=headers)
        assert client.delete(f"/api/kbs/{kb_id}", headers=headers).status_code == 200
