"""文档管理三件套离线测试（FR-006 增量更新 / FR-007 删除 / FR-008 列表，TC-020~022）。

覆盖：
- FR-006 增量入库：同 source 先删后入（更新语义，块数不膨胀）、新 source 追加
- FR-007 按来源删除：目标来源清零、其他来源不受影响
- FR-008 列表：按 source 聚合块数与节标题，结构正确

全部离线可测（哈希向量器 + 临时库），不依赖外部 API。
"""

from pathlib import Path

from langchain_core.documents import Document

from config import get_embedder
from document.indexer import (
    add_documents,
    build_index,
    delete_by_source,
    get_collection,
    list_sources,
)
from document.loader import load_document
from document.splitter import build_splitter, split_documents


def _build_kb(offline_cfg, sample_data_dir):
    """样例文档建入临时向量库（离线假 embedding），返回 collection。"""
    docs = load_document(str(next(p for p in Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(
        docs, build_splitter(offline_cfg.chunk_size, offline_cfg.chunk_overlap)
    )
    build_index(
        chunks, get_embedder(offline_cfg),
        offline_cfg.collection_name, offline_cfg.persist_dir,
    )
    return get_collection(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )


def _count(collection) -> int:
    return collection._collection.count()


# ---------- FR-006 增量更新（TC-020） ----------

def test_add_documents_update_semantics(offline_cfg, sample_data_dir):
    """同 source 再入库 = 更新（先删后入，块数不翻倍）；新 source = 追加。"""
    collection = _build_kb(offline_cfg, sample_data_dir)
    baseline = _count(collection)

    # 取一个已入库的 source，构造「更新后」的块（内容变化、source 不变）
    existing = collection.get(limit=1)["metadatas"][0]
    old_source = existing["source"]
    old_count = _chunks_of(offline_cfg, old_source)  # 增量前记录，add 后旧块已替换
    updated_chunk = Document(
        page_content="更新后的内容：拒答阈值说明（v2）",
        metadata={**existing, "section": "更新节"},
    )
    # 新来源的块
    new_chunk = Document(
        page_content="全新文档的内容：会议纪要节选",
        metadata={"source": "data/新文档.md", "section": "会议纪要"},
    )

    result = add_documents(
        [updated_chunk, new_chunk], get_embedder(offline_cfg),
        offline_cfg.collection_name, offline_cfg.persist_dir,
    )
    assert old_source in result["updated"], "已有 source 应归类为 updated"
    assert "data/新文档.md" in result["created"], "新 source 应归类为 created"

    # 更新语义 = 删整个旧 source（old_count 块）+ 入新批次给它的 1 块 + 新 source 1 块
    after = _count(collection)
    assert after == baseline - old_count + 1 + 1, \
        "更新应为「删整个旧 source + 入新批次」，新 source 净增"


def _chunks_of(offline_cfg, source) -> int:
    collection = get_collection(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )
    got = collection.get(where={"source": source})
    return len(got.get("ids", []))


# ---------- FR-007 按来源删除（TC-021） ----------

def test_delete_by_source(offline_cfg, sample_data_dir):
    """删除指定来源：目标清零，其他来源不受影响。"""
    collection = _build_kb(offline_cfg, sample_data_dir)
    rows = list_sources(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )
    assert rows, "建库后列表非空"
    target = rows[0]["source"]
    other_total = sum(r["chunks"] for r in rows[1:])

    removed = delete_by_source(
        target, offline_cfg.collection_name, offline_cfg.persist_dir,
        get_embedder(offline_cfg),
    )
    assert removed == rows[0]["chunks"], "删除块数应与列表统计一致"
    assert _chunks_of(offline_cfg, target) == 0, "目标来源应清零"

    rows_after = list_sources(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )
    assert all(r["source"] != target for r in rows_after), "列表中目标应消失"
    assert sum(r["chunks"] for r in rows_after) == other_total, "其他来源不应受影响"


# ---------- FR-008 列表（TC-022） ----------

def test_list_sources_aggregation(offline_cfg, sample_data_dir):
    """列表聚合：source 去重、块数累计、节标题收集排序。"""
    _build_kb(offline_cfg, sample_data_dir)
    rows = list_sources(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )
    assert rows, "列表非空"
    for r in rows:
        assert r["source"], "source 字段非空"
        assert r["chunks"] >= 1, "每份文档至少 1 块"
        assert isinstance(r["sections"], list), "节标题应为列表"
    sources = [r["source"] for r in rows]
    assert len(sources) == len(set(sources)), "source 不应重复"
    assert rows == sorted(rows, key=lambda r: r["source"]), "按 source 排序"
