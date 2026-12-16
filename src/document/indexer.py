"""向量化与入库（FR-004 向量化 / FR-005 入库 / FR-006 增量更新 / FR-007 删除 / FR-008 列表）。

职责：
- 入库（FR-005）：Chroma.from_documents 写入 + 幂等保护
- 增量更新（FR-006）：同 source 先删后入（更新语义），新 source 追加
- 删除（FR-007）：按 metadata.source 过滤删除
- 列表（FR-008）：按 source 聚合块数与节标题，供文档管理展示

技术要点：embedder 由调用方注入（真 bge-m3 或 FR-038 哈希向量器）；
collection 距离度量固定 cosine（数据库设计说明书 §1），拒答阈值
比较公式依赖这一配置（详细设计说明书 §2.3）。
"""

import sys
import threading
from contextlib import contextmanager

from langchain_core.documents import Document

# v1.33.0：向量库变更后主动清理 BM25 缓存（入库/删除/重建均经过本模块）。
# hybrid 不反向依赖 document，顶层导入无循环。
from retrieval.hybrid import invalidate_bm25_cache


def _chroma_class():
    """惰性导入 langchain-chroma，避免包未装时其他模块受牵连。"""
    from langchain_chroma import Chroma
    return Chroma


# 集合级 HNSW 配置（v1.31.1）
# - hnsw:space=cosine：拒答阈值公式依赖余弦距离（数据库设计说明书 §1）。
# - sync_threshold/batch_size 调到极大：chromadb 1.5.9 在本机（Windows）存在
#   持久化缺陷——写入量越过默认同步阈值后，index_metadata.pickle 落成
#   max_seq_id=None、id_to_seq_id 为空（与 total_elements_added / HNSW 二进制
#   不一致）；新进程打开即报「Error creating hnsw segment reader: Error
#   loading hnsw index」。
#   把阈值抬到 1e8 后索引始终保存在 embeddings_queue 日志中，进程启动时回放
#   重建（2532 块约 1s），读写均正常。证据见 logs/v1311_progress.md 段3。
HNSW_METADATA = {
    "hnsw:space": "cosine",
    "hnsw:sync_threshold": 100000000,
    "hnsw:batch_size": 100000000,
}


# ── v1.39.1：chromadb 全局 System 首次构造串行化（修 P1 冷启动竞态）──
# chromadb 1.5.9 的 SharedSystemClient._create_system_if_not_exists
# （site-packages/chromadb/api/shared_system_client.py:29-39）是
# 「查 dict → 新建 System → 写 dict → system.start()」的无锁 check-then-act。
# 同一 persist_directory 的首次并发构造会让多个线程同时判空、各建一个
# System，后写者覆盖先写者；另一线程在 RustBindingsAPI.start() 完成前取用，
# 就报：
#   ValueError: Could not connect to tenant default_tenant. ...
#   AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'
# Client.__init__ 失败时还会 _release_system() 把共享 System 从 dict pop 掉，
# 后续调用变成 KeyError('...\\chroma_db')。
# 这里对「每个 persist_dir 的首次构造」加进程内锁串行化：第一个线程完整走完
# chroma 全局初始化后其余线程才进入，之后直接放行（不再持锁）。这是等待/
# 串行化语义，不是重试；失败不标记 ready，下次调用会在锁内重新初始化，且
# 异常原样抛给调用方（不会静默降级）。
_CHROMA_INIT_LOCK = threading.RLock()
_CHROMA_READY_DIRS: set[str] = set()


@contextmanager
def chroma_init_guard(persist_dir: str):
    """串行化同一 persist_dir 的首次 chromadb 全局初始化（v1.39.1）。"""
    if persist_dir in _CHROMA_READY_DIRS:
        yield
        return
    with _CHROMA_INIT_LOCK:
        if persist_dir in _CHROMA_READY_DIRS:
            yield
            return
        yield
        _CHROMA_READY_DIRS.add(persist_dir)


def get_collection(collection_name: str, persist_dir: str, embedder) -> "object":
    """连接（不重建）已有 collection（检索 / 评测入口）。

    Args:
        collection_name / persist_dir / embedder: 与建库时保持一致，
        embedder 供查询时对问题做向量化。
    Returns:
        Chroma 实例；collection 不存在时抛错（先 build 再查）。
    """
    Chroma = _chroma_class()
    # v1.39.1：首次构造必须串行，避免 chromadb 共享 System 的建/写竞态。
    with chroma_init_guard(persist_dir):
        return Chroma(
            collection_name=collection_name,
            persist_directory=persist_dir,
            embedding_function=embedder,
            collection_metadata=HNSW_METADATA,
        )


def _with_chunk_index(docs: list[Document]) -> tuple[list[Document], list[str]]:
    """注入 chunk_index 元数据与稳定 ID（v1.7）。

    切片可溯源（引用 popover 取原文）与切片编辑（SQLite 双写真身）都
    依赖稳定的 (source, chunk_index) 定位；ID 取 f"{source}::{index}"，
    重入库同 id 覆盖，避免 Chroma 随机 ID 导致的真身漂移。

    结构化切分器会自带源内 chunk_index（v1.23.0 FR-043），此处保留既有值；
    旧切分器未提供时按 source 分组补号。ID 仍为 f"{source}::{chunk_index}"。
    """
    counters: dict[str, int] = {}
    used: set[str] = set()
    ids: list[str] = []
    for doc in docs:
        source = str(doc.metadata.get("source", "unknown"))
        index = doc.metadata.get("chunk_index")
        index = counters.get(source, 0) if index is None else int(index)
        while f"{source}::{index}" in used:
            index += 1
        doc.metadata["chunk_index"] = index
        used.add(f"{source}::{index}")
        counters[source] = max(counters.get(source, 0), index + 1)
        ids.append(f"{source}::{index}")
    return docs, ids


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
    with chroma_init_guard(persist_dir):  # v1.39.1：首次构造串行化
        collection = Chroma(
            collection_name=collection_name,
            persist_directory=persist_dir,
            embedding_function=embedder,
            collection_metadata=HNSW_METADATA,  # 余弦距离 + 规避 1.5.9 落盘缺陷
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
    docs, ids = _with_chunk_index(docs)
    Chroma.from_documents(
        documents=docs,
        embedding=embedder,
        ids=ids,
        collection_name=collection_name,
        persist_directory=persist_dir,
        collection_metadata=HNSW_METADATA,
    )
    invalidate_bm25_cache("build_index")


def add_documents(
    chunks: list[Document],
    embedder,
    collection_name: str,
    persist_dir: str,
    embeddings: list | None = None,
) -> dict:
    """增量更新入库（FR-006）：同 source 先删后入，新 source 追加。

    与 build_index 的全量幂等拦截互补：增量入口允许对已有 collection
    追加（幂等只保护首次全量 build 不重复）。

    Args:
        embeddings（v1.11.0）：预计算向量（切片问题增强，见 document/enrich.py）。
        非 None 时长度须等于 chunks，Chroma 直接采用（跳过 embedder 对
        page_content 的默认嵌入——嵌入文本含生成问题、存储文本保持原文）；
        None 行为与 v1.10 完全一致。

    Returns:
        {"added": 新增块数, "updated": 更新（先删后入）的 source 列表,
         "created": 全新 source 列表}
    """
    if not chunks:
        sys.exit("[增量拦截] 没有可入库的文档块。")
    if embeddings is not None and len(embeddings) != len(chunks):
        raise ValueError(
            f"embeddings 数量与切片不一致：{len(embeddings)} != {len(chunks)}"
        )
    collection = get_collection(collection_name, persist_dir, embedder)
    existing_sources = {m.get("source") for m in collection.get()["metadatas"]}

    updated, created = [], []
    by_source: dict[str, list[Document]] = {}
    for chunk in chunks:
        by_source.setdefault(chunk.metadata.get("source", ""), []).append(chunk)

    # 预计算向量按对象引用对齐（by_source 持有 chunks 的同一对象）
    vec_by_id = (
        {id(doc): vec for doc, vec in zip(chunks, embeddings)}
        if embeddings is not None else None
    )
    Chroma = _chroma_class()
    for source, docs in by_source.items():
        if source in existing_sources:  # 更新语义：先删旧块再入新块
            delete_by_source(source, collection_name, persist_dir, embedder)
            updated.append(source)
        else:
            created.append(source)
        docs, ids = _with_chunk_index(docs)
        if vec_by_id is not None:
            # 预计算向量：langchain-chroma 的 from_documents 不支持 embeddings
            # 透传（v1.11.0 实测 TypeError），改走原生 upsert（embeddings 与
            # ids/documents 一一对应）——嵌入文本含生成问题、存储文本保持原文
            get_collection(collection_name, persist_dir, embedder)._collection.upsert(
                ids=ids,
                embeddings=[vec_by_id[id(d)] for d in docs],
                documents=[d.page_content for d in docs],
                metadatas=[d.metadata for d in docs],
            )
        else:
            Chroma.from_documents(
                documents=docs,
                embedding=embedder,
                ids=ids,
                collection_name=collection_name,
                persist_directory=persist_dir,
                collection_metadata=HNSW_METADATA,
            )
    invalidate_bm25_cache("add_documents")
    return {"added": len(chunks), "updated": updated, "created": created}


def get_chunk_by_index(
    collection_name: str, persist_dir: str, embedder, source: str, chunk_index: int
) -> dict | None:
    """按 (source, chunk_index) 取切片原文（v1.7 引用 popover / 切片浏览）。

    Returns:
        {"source", "chunk_index", "section", "content"}；不存在返回 None。
        旧版索引（v1.7 之前入库）无 chunk_index 元数据，返回 None，
        由调用方提示重新入库。
    """
    collection = get_collection(collection_name, persist_dir, embedder)
    got = collection.get(
        where={"$and": [{"source": source}, {"chunk_index": chunk_index}]},
        include=["documents", "metadatas"],
    )
    ids = got.get("ids") or []
    if not ids:
        return None
    meta = (got.get("metadatas") or [{}])[0] or {}
    return {
        "source": source,
        "chunk_index": (meta or {}).get("chunk_index", chunk_index),
        "section": (meta or {}).get("section", ""),
        "content": (got.get("documents") or [""])[0] or "",
    }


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
        invalidate_bm25_cache("delete_by_source")
    return len(ids)


def list_sources(collection_name: str, persist_dir: str, embedder) -> list[dict]:
    """已入库文档列表（FR-008）：按 source 聚合块数与节标题集合。

    Returns:
        [{"source": 来源路径, "chunks": 块数, "sections": 节标题列表}]，
        按来源名排序，供文档管理界面（FR-031）与 CLI --list-sources 展示。
    """
    return list_collection_sources(get_collection(collection_name, persist_dir, embedder))


def list_collection_sources(collection) -> list[dict]:
    """从已打开的索引聚合文档来源，无需嵌入调用。"""
    got = collection.get(include=["metadatas"])
    stats: dict[str, dict] = {}
    for meta in got.get("metadatas", []):
        source = (meta or {}).get("source", "")
        if not source:
            continue
        entry = stats.setdefault(source, {"source": source, "chunks": 0, "sections": set()})
        entry["chunks"] += 1
        section = (meta or {}).get("section", "")
        if section:
            entry["sections"].add(section)
    return [
        {"source": s, "chunks": v["chunks"], "sections": sorted(v["sections"])}
        for s, v in sorted(stats.items())
    ]


def reset_collection(collection_name: str, persist_dir: str) -> None:
    """整库重建（build --rebuild）：删除 collection 及其物理数据。

    与幂等保护配套：迭代期频繁重建索引时免手动删目录。
    """
    Chroma = _chroma_class()
    with chroma_init_guard(persist_dir):  # v1.39.1：首次构造串行化
        Chroma(
            collection_name=collection_name,
            persist_directory=persist_dir,
        ).delete_collection()  # langchain-chroma 1.x 顶层方法；不存在时静默
    invalidate_bm25_cache("reset_collection")
