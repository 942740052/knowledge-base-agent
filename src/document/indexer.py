"""向量化与入库（FR-004 向量化 / FR-005 入库，FR-006/007/008 预留）。

职责：
- 入库（FR-005）：Chroma.from_documents 写入 + 幂等保护
- 删除（FR-007）：按 metadata.source 过滤删除（签名按 LLD §1.1 落地）
- 增量（FR-006）/ 列表（FR-008）：第四阶段

技术要点：embedder 由调用方注入（真 bge-m3 或 FR-038 哈希向量器）；
collection 距离度量固定 cosine（数据库设计说明书 §1），拒答阈值
比较公式依赖这一配置（详细设计说明书 §2.3）。
"""

import sys

from langchain_core.documents import Document


def _chroma_class():
    """惰性导入 langchain-chroma，避免包未装时其他模块受牵连。"""
    from langchain_chroma import Chroma
    return Chroma


def get_collection(collection_name: str, persist_dir: str, embedder) -> "object":
    """连接（不重建）已有 collection（检索 / 评测入口）。

    Args:
        collection_name / persist_dir / embedder: 与建库时保持一致，
        embedder 供查询时对问题做向量化。
    Returns:
        Chroma 实例；collection 不存在时抛错（先 build 再查）。
    """
    Chroma = _chroma_class()
    return Chroma(
        collection_name=collection_name,
        persist_directory=persist_dir,
        embedding_function=embedder,
    )


def build_index(
    docs: list[Document],
    embedder,
    collection_name: str,
    persist_dir: str,
) -> None:
    """全量入库（FR-005）。

    幂等保护（LLD §1.1）：入库前检查 collection 现有数量，已有数据
    则 sys.exit 拦截，避免重复 build 造成片段重复（TC-005 验收）。
    开发迭代需重建时：删除 chroma_db/ 目录或运行 build --rebuild。
    """
    Chroma = _chroma_class()
    collection = Chroma(
        collection_name=collection_name,
        persist_directory=persist_dir,
        embedding_function=embedder,
        collection_metadata={"hnsw:space": "cosine"},  # 余弦距离（拒答公式依赖）
    )
    # langchain-chroma 1.x：计数经底层 chromadb collection（Chroma.count 已移除）
    existing = collection._collection.count()
    if existing > 0:
        sys.exit(
            f"[幂等拦截] collection「{collection_name}」已有 {existing} 条数据，"
            "禁止重复入库。如需重建请使用 --rebuild 或手动删除 chroma_db/ 目录。"
        )
    if not docs:
        sys.exit("[入库拦截] 没有可入库的文档块，请检查 data/ 目录。")
    Chroma.from_documents(
        documents=docs,
        embedding=embedder,
        collection_name=collection_name,
        persist_directory=persist_dir,
        collection_metadata={"hnsw:space": "cosine"},
    )


def delete_by_source(source: str, collection_name: str, persist_dir: str, embedder) -> int:
    """按来源删除（FR-007）：删除指定 source 的全部向量片段。

    Returns:
        删除的片段数（0 表示该来源不存在）。
    """
    collection = get_collection(collection_name, persist_dir, embedder)
    got = collection.get(where={"source": source})
    ids = got.get("ids", [])
    if ids:
        collection.delete(ids)
    return len(ids)


def reset_collection(collection_name: str, persist_dir: str) -> None:
    """整库重建（build --rebuild）：删除 collection 及其物理数据。

    与幂等保护配套：迭代期频繁重建索引时免手动删目录。
    """
    Chroma = _chroma_class()
    Chroma(
        collection_name=collection_name,
        persist_directory=persist_dir,
    ).delete_collection()  # langchain-chroma 1.x 顶层方法；不存在时静默
