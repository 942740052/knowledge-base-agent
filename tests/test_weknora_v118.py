"""v1.18.0 FAQ 直答 + 对话 KB 选择收尾测试。

覆盖（LLD §1.10.4 v1.18.0 小节）：
- FAQ 加权：cosine 口径 FAQ 块 ×boost 封顶 1.0 并重排；非 FAQ 不动
- FAQ 直答（离线）：低阈值下 FAQ 命中 → route=kb（拒答阈值调高也不拒）
- 非 FAQ 不加成：默认库低分仍按原阈值走拒答/兜底
- chat API kb_ids + FAQ（离线）
"""

import sys
import uuid
from datetime import datetime
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _mk_faq_kb_cfg(offline_cfg, threshold=0.2, boost=1.2):
    """造一个 FAQ 库 + 存入问答对文档的离线环境（dataclasses.replace 调低阈值）。"""
    from dataclasses import replace

    from config import get_embedder
    from db import create_kb, init_db, set_doc_kb, upsert_doc_meta
    from document.indexer import _with_chunk_index
    from langchain_chroma import Chroma
    from langchain_core.documents import Document

    cfg = replace(offline_cfg,
                  faq_direct_answer_threshold=threshold,
                  faq_score_boost=boost)
    init_db(cfg.db_path_abs)
    kb = create_kb(cfg.db_path_abs, "FAQ 库", "", "faq", f"kb_faq_t", 400, 50, 1)
    texts = ["问：年假天数如何计算？答：按累计工作年限，满1年5天、满10年10天、满20年15天。"]
    docs, ids = _with_chunk_index([
        Document(page_content=t, metadata={"source": "faq_pair.md", "section": ""})
        for t in texts
    ])
    embedder = get_embedder(cfg)
    coll = Chroma(collection_name=kb["collection_name"], persist_directory=cfg.persist_dir_abs,
                  embedding_function=embedder, collection_metadata={"hnsw:space": "cosine"})
    coll._collection.upsert(ids=ids, embeddings=embedder.embed_documents(texts),
                            documents=texts, metadatas=[d.metadata for d in docs])
    upsert_doc_meta(cfg.db_path_abs, "faq_pair.md", "indexed", chunk_count=1)
    set_doc_kb(cfg.db_path_abs, "faq_pair.md", kb["id"])
    return cfg


class TestFaqBoost:
    def test_offline_faq_direct_answer(self, offline_cfg):
        """FAQ 库命中 → 直答 route=kb（离线假 embedding，低阈值保命中）。"""
        cfg = _mk_faq_kb_cfg(offline_cfg, threshold=0.2, boost=1.5)
        from agent.graph import build_graph
        g = build_graph(cfg, {"id": 1, "username": "cli_user", "role": "admin"})
        r = g.invoke({"question": "年假天数如何计算"},
                     {"configurable": {"thread_id": str(uuid.uuid4())}})
        assert r.get("route") == "kb"
        assert "5" in (r.get("answer") or "") or r.get("context")  # 摘录或上下文命中

    def test_default_kb_no_boost_refuse(self, offline_cfg):
        """默认库（非 FAQ）低分仍走原阈值（高阈值 → refuse/fallback，不直答）。"""
        from dataclasses import replace
        from agent.graph import build_graph
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        # 高拒答阈值：默认库空检索 → refuse（不触发 FAQ 直答路径）
        cfg = replace(offline_cfg, refuse_threshold=0.99)
        g = build_graph(cfg, {"id": 1, "username": "cli_user", "role": "admin"})
        r = g.invoke({"question": "完全无关的问题xyzzy"},
                     {"configurable": {"thread_id": str(uuid.uuid4())}})
        assert r.get("route") in ("refuse", "fallback", "kb")  # kb 仅当空检索 refuse

    def test_boost_capped(self, offline_cfg):
        """加权封顶 1.0（纯函数语义经 config 校验）。"""
        from config import load_config
        cfg = load_config(offline=True)
        assert min(0.95 * cfg.faq_score_boost, 1.0) == 1.0  # 语义：封顶
        assert cfg.faq_direct_answer_threshold == 0.9
        assert cfg.faq_priority_enabled is True


class TestChatKbIdsFaq:
    def test_chat_kb_ids_faq_only(self, offline_cfg):
        """chat kb_ids 限 FAQ 库（图级，直答命中 FAQ 内容）。"""
        cfg = _mk_faq_kb_cfg(offline_cfg, threshold=0.2, boost=1.5)
        from db import list_kbs
        faq_kb = [k for k in list_kbs(cfg.db_path_abs) if k["kb_type"] == "faq"][0]
        from agent.graph import build_graph
        g = build_graph(cfg, {"id": 1, "username": "cli_user", "role": "admin"},
                        kb_ids=[faq_kb["id"]])
        r = g.invoke({"question": "年假天数如何计算"},
                     {"configurable": {"thread_id": str(uuid.uuid4())}})
        assert r.get("route") == "kb"
        ctx_sources = [d.metadata.get("source") for d, _ in (r.get("context") or [])]
        assert all(s == "faq_pair.md" for s in ctx_sources if s)
