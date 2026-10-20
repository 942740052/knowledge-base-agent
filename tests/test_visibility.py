"""文档可见性过滤测试（FR-029，v0.4.6，全离线）。

覆盖（测试用例说明书 §1.4 / LLD §2.9）：
- 检索层 where 过滤（search_with_score visible：空/None/白名单）
- 端到端：employee 未授权拒答 / 授权命中 / admin 全可见 / 免登录全可见
"""

import uuid
from pathlib import Path

from agent.graph import build_graph
from auth import register
from config import get_embedder
from db import init_db, set_visibility
from document.indexer import build_index, get_collection, list_sources
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from retrieval.retriever import search_with_score


def _build_kb(offline_cfg, sample_data_dir):
    """样例文档建入临时向量库（离线假 embedding）。"""
    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(
        docs, build_splitter(offline_cfg.chunk_size, offline_cfg.chunk_overlap)
    )
    build_index(chunks, get_embedder(offline_cfg),
                offline_cfg.collection_name, offline_cfg.persist_dir)
    return get_collection(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )


def _sources(offline_cfg) -> list[str]:
    return [r["source"] for r in list_sources(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg))]


# ---------- 检索层 where 过滤（LLD §2.9 向量通道） ----------

class TestRetrievalFilter:

    def test_visible_empty_returns_none(self, offline_cfg, sample_data_dir):
        collection = _build_kb(offline_cfg, sample_data_dir)
        assert search_with_score("什么是大模型幻觉？", collection, 4, visible=[]) == []

    def test_visible_none_returns_all(self, offline_cfg, sample_data_dir):
        collection = _build_kb(offline_cfg, sample_data_dir)
        assert search_with_score("什么是大模型幻觉？", collection, 4)

    def test_visible_whitelist_filters(self, offline_cfg, sample_data_dir):
        collection = _build_kb(offline_cfg, sample_data_dir)
        src = _sources(offline_cfg)[0]
        scored = search_with_score("什么是大模型幻觉？", collection, 4, visible=[src])
        assert scored, "白名单命中来源应有检索结果"
        assert all(d.metadata["source"] == src for d, _ in scored), \
            "白名单过滤后不应混入其他来源"


# ---------- 端到端可见性（build_graph(user) 注入） ----------

class TestVisibilityEndToEnd:

    def _emp(self, offline_cfg):
        init_db(offline_cfg.db_path_abs)
        return register(offline_cfg.db_path_abs, "zhangsan", "pw123456")

    def test_employee_unauthorized_refuses(self, offline_cfg, sample_data_dir):
        """FR-029 核心：employee 无授权 → 检索恒空 → 统一拒答（不泄露存在性）。"""
        _build_kb(offline_cfg, sample_data_dir)
        emp = self._emp(offline_cfg)  # 未授权任何文档
        graph = build_graph(offline_cfg, emp)
        state = graph.invoke(
            {"question": "什么是大模型幻觉？"},
            {"configurable": {"thread_id": str(uuid.uuid4())}},
        )
        assert state["route"] == "refuse", "未授权员工应拒答"

    def test_employee_authorized_answers(self, offline_cfg, sample_data_dir):
        """授权后命中：回答带引用。"""
        _build_kb(offline_cfg, sample_data_dir)
        emp = self._emp(offline_cfg)
        for src in _sources(offline_cfg):
            set_visibility(offline_cfg.db_path_abs, src, "employee")
        graph = build_graph(offline_cfg, emp)
        state = graph.invoke(
            {"question": "什么是大模型幻觉？"},
            {"configurable": {"thread_id": str(uuid.uuid4())}},
        )
        assert state["route"] == "kb" and "[1]" in state["answer"]

    def test_admin_all_visible(self, offline_cfg, sample_data_dir):
        _build_kb(offline_cfg, sample_data_dir)
        init_db(offline_cfg.db_path_abs)
        admin = register(offline_cfg.db_path_abs, "boss", "pw123456", role="admin")
        graph = build_graph(offline_cfg, admin)
        state = graph.invoke(
            {"question": "什么是大模型幻觉？"},
            {"configurable": {"thread_id": str(uuid.uuid4())}},
        )
        assert state["route"] == "kb", "admin 应全可见命中"

    def test_no_user_all_visible(self, offline_cfg, sample_data_dir):
        """免登录（user=None）保持 v0.4.5 现状：全可见命中。"""
        _build_kb(offline_cfg, sample_data_dir)
        graph = build_graph(offline_cfg)  # None
        state = graph.invoke(
            {"question": "什么是大模型幻觉？"},
            {"configurable": {"thread_id": str(uuid.uuid4())}},
        )
        assert state["route"] == "kb", "免登录应保持全可见（向后兼容）"
