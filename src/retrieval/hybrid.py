"""混合检索与重排（FR-016 混合检索 / FR-017 重排，v0.4.0）。

职责（详细设计说明书 §2.4 / §2.5）：
- 双通道召回：向量（bge-m3 语义）+ BM25（jieba 分词关键词），互补措辞差异
- RRF 倒数排名融合：按排名融合规避两通道分数量纲差异
- Cross-Encoder 精排：硅基流动 /v1/rerank（bge-reranker-v2-m3），输出 0~1 相关性分数
- 拒答口径切换：hybrid 正常链路返回 "rerank" 口径；降级（rerank 失败/离线/
  vector 模式）回退纯向量 "cosine" 口径（FR-026 降级策略预演）

分数语义约定：hybrid_retrieve 返回的分数统一「越大越相关」——
- rerank 口径：relevance_score（0~1）
- cosine 口径：余弦相似度（1 - 距离，由距离换算）
调用方按口径选择拒答阈值（rerank_refuse_threshold / effective_refuse_threshold）。
"""

import hashlib
import os
import re
import threading
import time
from collections import OrderedDict

import requests
from langchain_core.documents import Document

from guard.refuse import distance_to_similarity
from retrieval.retriever import search_with_score
from utils.logger import get_logger
from utils.retry import with_retry

logger = get_logger("retrieval.hybrid")

# RRF 融合去重后进入重排的候选倍数（v1.9.6）：上限 = hybrid_candidate_k × 该倍数。
# 不再固定取前 10——固定截断会把只在单通道靠前、双通道融合后排名 11+ 的
# 正确块挡在重排之外，导致答案缺章漏节（实测：简历结构题只答出第 6/7 部分）。
#
# v1.32.0（TTFT 优化 2，实测后不采用）：曾尝试 2 → 1（进重排 32 → 16），
# 交错 A/B 实测重排段仅省约 175ms（远小于预期的 400–500ms），且正向命中
# 67/67 → 64/67、L 硬负例 14/15 → 13/15（三道题的正确块被 16 名门槛挡掉）。
# 按「损精度即撤回」纪律保留 2。若要重试，必须重跑四条基线并确认 67/67。
RERANK_CANDIDATE_FACTOR = 2

# v1.32.0（TTFT 优化 3，实测后不采用）：曾实现「向量化与 BM25 并行 + 查询向量缓存」。
# 探针实测（logs/embed_probe.log）：向量化 136ms、按向量检索 5ms、BM25 召回 4.5ms
# ——BM25 只占 5ms，并行没有空间；缓存只在重复同一问句时省约 136ms，交错 A/B
# 的 TTFT p50 仅差 1.7ms。收益远小于预期，按「收益不达预期即撤回」纪律移除。


def _jieba_tokenize(text: str) -> list[str]:
    """BM25 中文分词（jieba 惰性加载：首次 import 构建词典较慢）。"""
    import jieba
    return [t for t in jieba.cut(text) if t.strip()]



def load_corpus(collection) -> list[Document]:
    """从向量库拉全量文档（BM25 语料）。

    Chroma collection.get 返回原始 chunks，还原为 LangChain Document
    （page_content + metadata，供 BM25Retriever 建索引）。
    """
    data = collection.get(include=["documents", "metadatas"])
    return [
        Document(page_content=text, metadata=meta or {})
        for text, meta in zip(data["documents"], data["metadatas"])
    ]


class _EmptyBM25Retriever:
    """空语料占位检索器（v1.33.1）。

    知识库删到 0 文档时 `BM25Retriever.from_documents([])` 会抛 ValueError，
    进而让 `build_hybrid_ctx` 在建图期失败（请求 500）。这里统一返回空结果，
    由上层 `hybrid_retrieve` → 空候选 → 拒答分支给出可读文案（REFUSAL_MESSAGE），
    不会静默变成「能答」。
    """

    def __init__(self, k: int):
        self.k = k

    def invoke(self, query, config=None, **kwargs):
        return []


def _build_bm25(docs: list[Document], top_k: int):
    """构建 BM25Retriever（关键词通道，FR-016）。

    语料在 build_graph / run_eval 启动时构建一次，逐题复用，避免重复建索引。
    v1.33.1：空语料返回占位检索器（检索恒空），不抛异常。
    """
    if not docs:
        logger.warning("BM25 语料为空（0 块），返回空检索器：检索结果为空，将走拒答")
        return _EmptyBM25Retriever(top_k)
    from langchain_community.retrievers import BM25Retriever
    return BM25Retriever.from_documents(
        docs, preprocess_func=_jieba_tokenize, k=top_k
    )


# ===== BM25 索引缓存（v1.33.0）=====
# 背景：BM25 主索引（2532 块约 0.84s/次）与短问法标题索引（约 1.2s/次）原先
# 按请求重建；旧标题缓存以 (id(docs), len(docs)) 作键——语料列表每请求新建，
# 地址不可能复用，实测命中率恒 0（且 Python 地址复用可能误命中旧语料）。
# 现改为「collection 名 + 文档数 + 语料内容指纹 + visible 范围 + 分词配置」稳定键，
# 入库/删除/切库/重建后「键天然变化」+ indexer 侧主动清理双保险。
BM25_CACHE_ENABLED_ENV = "BM25_CACHE_ENABLED"
BM25_CACHE_MAX_ENTRIES_ENV = "BM25_CACHE_MAX_ENTRIES"
# 默认容量 6：单语料最多占 3 项（主索引 / 标题索引 / 术语表），
# 即约两套「知识库 + 可见范围」组合常驻；超出按 LRU 淘汰，不会无限增长。
_DEFAULT_CACHE_MAX_ENTRIES = 6
# 分词/停用词配置变化必须让旧索引失效——配置口径升级版本号即可。
_TOKENIZER_SIGNATURE = "jieba-default-dict|filter-space|v1"

_CACHE_LOCK = threading.Lock()
_BM25_CACHE: "OrderedDict[tuple, object]" = OrderedDict()
_CACHE_STATS = {"hit": 0, "miss": 0, "evict": 0, "invalidate": 0}


def bm25_cache_enabled() -> bool:
    """环境变量开关（默认开）；关掉后每次重建，输出与旧实现逐字节一致。"""
    return os.getenv(BM25_CACHE_ENABLED_ENV, "1").strip().lower() not in (
        "0", "false", "off", "no",
    )


def _cache_capacity() -> int:
    try:
        return max(1, int(os.getenv(
            BM25_CACHE_MAX_ENTRIES_ENV, _DEFAULT_CACHE_MAX_ENTRIES)))
    except (TypeError, ValueError):
        return _DEFAULT_CACHE_MAX_ENTRIES


def bm25_cache_stats() -> dict:
    """缓存计数快照（测试与诊断用；不含命中内容）。"""
    with _CACHE_LOCK:
        return {**_CACHE_STATS, "entries": len(_BM25_CACHE),
                "capacity": _cache_capacity()}


def reset_bm25_cache_stats() -> None:
    with _CACHE_LOCK:
        for key in _CACHE_STATS:
            _CACHE_STATS[key] = 0


def invalidate_bm25_cache(reason: str = "") -> int:
    """主动清理（入库/删除/切片编辑/重建索引后调用）。返回清理条数。"""
    with _CACHE_LOCK:
        removed = len(_BM25_CACHE)
        _BM25_CACHE.clear()
        _CACHE_STATS["invalidate"] += 1
    if removed:
        logger.info("BM25 缓存已清理（%s）：%d 项", reason or "manual", removed)
    return removed


def _collection_names(collections) -> tuple:
    """collection 名签名（区分知识库来源；取不到名时用 anonymous 占位）。"""
    names = []
    for coll in collections or []:
        inner = getattr(coll, "_collection", None)
        name = getattr(inner, "name", None) or getattr(coll, "name", None)
        names.append(str(name) if name else "anonymous")
    return tuple(names)


def corpus_fingerprint(docs: list[Document]) -> str:
    """语料内容指纹：全部 metadata + 正文 + 分词配置。

    用内容摘要而非 mtime/size：Chroma 文档不带文件 mtime，且内容哈希能
    识别「同大小同时间」的编辑；内容或元数据任何字节变化必然换键。
    """
    h = hashlib.blake2b(digest_size=16)
    h.update(_TOKENIZER_SIGNATURE.encode("utf-8"))
    for doc in docs:
        meta = doc.metadata or {}
        for k in sorted(meta):
            h.update(str(k).encode("utf-8", "replace"))
            h.update(b"=")
            h.update(str(meta[k]).encode("utf-8", "replace"))
            h.update(b"\x1f")
        body = doc.page_content.encode("utf-8", "replace")
        h.update(str(len(body)).encode("ascii"))
        h.update(b"\x1f")
        h.update(body)
        h.update(b"\x1e")
    return h.hexdigest()


def _cache_key(kind: str, docs: list[Document], top_k: int, collections=None,
               visible=None, fingerprint: str | None = None) -> tuple:
    return (
        kind,
        _collection_names(collections),
        len(docs),
        tuple(sorted(visible)) if visible is not None else None,
        top_k,
        _TOKENIZER_SIGNATURE,
        fingerprint or corpus_fingerprint(docs),
    )


def _cache_get_or_build(key: tuple, builder):
    """命中返回缓存；未命中锁外构建后写入，超容量按 LRU 淘汰。"""
    if not bm25_cache_enabled():
        return builder()
    with _CACHE_LOCK:
        cached = _BM25_CACHE.get(key)
        if cached is not None:
            _BM25_CACHE.move_to_end(key)
            _CACHE_STATS["hit"] += 1
            return cached
        _CACHE_STATS["miss"] += 1
    value = builder()  # 锁外构建：建索引秒级，持锁会串行化并发请求
    with _CACHE_LOCK:
        _BM25_CACHE[key] = value
        _BM25_CACHE.move_to_end(key)
        while len(_BM25_CACHE) > _cache_capacity():
            _BM25_CACHE.popitem(last=False)
            _CACHE_STATS["evict"] += 1
    return value


def _bm25_index(docs: list[Document], top_k: int, collections=None,
                visible=None, fingerprint: str | None = None):
    """BM25 主索引（稳定键缓存；开关关闭时等价旧实现：每次重建）。"""
    if not bm25_cache_enabled():
        return _build_bm25(docs, top_k)
    key = _cache_key("bm25_main", docs, top_k, collections, visible, fingerprint)
    return _cache_get_or_build(key, lambda: _build_bm25(docs, top_k))


# 短问法查询扩展（v1.31.1，只动检索层）
# 背景：语料扩容（45 → 2532 块）后，两条正向题掉分——正确答案块的重排裸分很高
# （「简历文件应该怎么命名？」0.836、「Agent 是什么？」0.973），却因单通道只排到
# 第 20~31 名、被 hybrid_candidate_k=16 的候选池挡住，从未进入重排。
# 仅对短问法（≤12 字）追加两条召回通道，候选池上限与拒答阈值均不变：
#   1) 标题通道：source 文件名 + 章节路径 + 正文重建 BM25，查询用去掉疑问词的
#      关键词（标题/文档级加权）；
#   2) 术语对照通道：从语料「英文（中文）」括注提取译名扩展查询（Agent → 智能体），
#      再跑向量 + BM25。
SHORT_QUERY_MAX_CHARS = 12
_QUESTION_STOP_PHRASES = (
    "是什么", "什么", "怎么样", "怎么", "如何", "为什么", "哪些", "多少", "应该", "可以",
)
_LATIN_TERM_RE = re.compile(r"[A-Za-z][A-Za-z0-9+._-]{1,}")
_GLOSS_RE = re.compile(
    r"([A-Za-z][A-Za-z0-9+._-]{1,20})\s*[（(]([\u4e00-\u9fa5]{2,10})[)）]"
)


def _keyword_query(query: str) -> str:
    """去掉疑问词/情态词，保留检索关键词（短问法扩展用）。"""
    out = query
    for phrase in _QUESTION_STOP_PHRASES:
        out = out.replace(phrase, " ")
    return " ".join(out.split()) or query


def _title_augmented(docs: list[Document]) -> list[Document]:
    """把「文件名 + 章节路径」拼进正文，供标题通道 BM25 使用。"""
    augmented = []
    for doc in docs:
        meta = doc.metadata or {}
        name = str(meta.get("source", "")).rsplit("/", 1)[-1].rsplit(".", 1)[0]
        path = meta.get("section_path") or meta.get("section") or ""
        augmented.append(
            Document(page_content=f"{name} {path} {doc.page_content}", metadata=meta)
        )
    return augmented


def _title_index(docs: list[Document], top_k: int, cache: bool = True,
                 collections=None, visible=None,
                 fingerprint: str | None = None):
    """标题通道 BM25（稳定键缓存，避免逐题重建 ~1.2s）。"""
    if not cache or not bm25_cache_enabled():
        return _build_bm25(_title_augmented(docs), top_k)
    key = _cache_key("bm25_title", docs, top_k, collections, visible, fingerprint)
    return _cache_get_or_build(
        key, lambda: _build_bm25(_title_augmented(docs), top_k))


def _glossary(docs: list[Document], cache: bool = True, collections=None,
              visible=None, fingerprint: str | None = None) -> dict[str, str]:
    """从语料「英文（中文）」括注提取术语对照表（稳定键缓存）。"""
    if not cache or not bm25_cache_enabled():
        return _build_glossary(docs)
    key = _cache_key("glossary", docs, 0, collections, visible, fingerprint)
    return _cache_get_or_build(key, lambda: _build_glossary(docs))


def _build_glossary(docs: list[Document]) -> dict[str, str]:
    table: dict[str, str] = {}
    for doc in docs:
        for latin, chinese in _GLOSS_RE.findall(doc.page_content):
            table.setdefault(latin.lower(), chinese)
    return table


def _glossary_extended_queries(
    query: str, docs: list[Document], cache: bool = True, collections=None,
    visible=None, fingerprint: str | None = None,
) -> list[str]:
    """按语料术语对照扩展短问法（如「Agent 是什么？」→「Agent 是什么？ 智能体」）。"""
    glossary = _glossary(docs, cache=cache, collections=collections,
                         visible=visible, fingerprint=fingerprint)
    extras = []
    for term in dict.fromkeys(_LATIN_TERM_RE.findall(query)):
        chinese = glossary.get(term.lower())
        if chinese:
            extras.append(f"{query} {chinese}")
    return extras


def build_hybrid_ctx(collection, cfg):
    """预构建混合检索上下文：(all_docs, bm25_retriever)。

    非 hybrid 模式 / 离线自检返回 (None, None)——cosine 链路无需 BM25 语料，
    保证离线测试与 vector 对照链路零额外开销。
    """
    if cfg.retrieval_mode != "hybrid" or cfg.offline:
        return None, None
    corpus = load_corpus(collection)
    logger.info("混合检索上下文就绪：BM25 语料 %d 块", len(corpus))
    # v1.33.0：主索引走稳定键缓存（同一语料跨请求复用，节省约 0.84s/请求）
    return corpus, _bm25_index(
        corpus, cfg.hybrid_candidate_k, collections=[collection])


def bm25_search(query: str, docs: list[Document], top_k: int) -> list[Document]:
    """BM25 关键词通道召回（FR-016，可独立离线测试）。"""
    return _build_bm25(docs, top_k).invoke(query)[:top_k]


def rrf_fuse(vec_hits: list[Document], bm25_hits: list[Document],
             *extra_channels: list[Document], k: int = 60) -> list[Document]:
    """RRF 倒数排名融合（FR-016）：score(d) = Σ_通道 1/(k + rank)。

    按排名（而非原始分数）融合，规避向量相似度与 BM25 分数量纲差异；
    同块（page_content 一致）去重累加，返回按融合分降序的文档列表。
    extra_channels（v1.31.1）：短问法扩展通道（标题通道 / 术语扩展通道），
    每个通道各自按排名计票，不改变融合公式。
    """
    scores: dict[str, float] = {}
    docs: dict[str, Document] = {}
    for hits in (vec_hits, bm25_hits, *extra_channels):
        for rank, doc in enumerate(hits, start=1):
            key = doc.page_content
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            docs.setdefault(key, doc)
    ranked = sorted(scores, key=lambda key: -scores[key])
    return [docs[key] for key in ranked]


# 模板类短文档的重排上下文补充（2026-11-12）。
# 为什么只对这个目录：04-模板-templates 下的正文是占位符（如「Agent 类型：
# [评审 / 审查 / ...]」），区分词「模板」/「TodoList」只存在于文件名，不进
# page_content；实测模板块向量排 310/710 名、重排裸分仅 0.17~0.24，低于
# rerank_refuse_threshold=0.39 而被拒答。
# 为什么要求问句含「模板」：只在用户明确问模板时前置文件名，避免模板块在
# 其它问法的候选池里被抬高、挤掉原本正确的块（实测无门控时 20 道题里 2 道
# 由通过变失败）。问句不含「模板」时本分支完全不生效。
TEMPLATE_RERANK_DIR = "经验仓库/04-模板-templates/"
TEMPLATE_RERANK_QUERY_KEYWORD = "模板"


def _template_rerank_prefix(doc: Document, query: str) -> str:
    """模板目录 + 问句含「模板」时返回「文档：<文件名主干>\\n」前缀。

    返回空串表示不命中；调用方据此保持原有送评文本不变。
    """
    source = str((doc.metadata or {}).get("source", ""))
    if not source.startswith(TEMPLATE_RERANK_DIR):
        return ""
    if TEMPLATE_RERANK_QUERY_KEYWORD not in (query or ""):
        return ""
    stem = source.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return f"文档：{stem}\n" if stem else ""


def _rerank_text(doc: Document, cfg, query: str = "") -> str:
    """构造送进 Cross-Encoder 的文本（v1.24.0 / v1.42.0）。

    仅对表格块拼接「路径：<section_path>」：表格转为结构化文本后缺少
    上下文词（如「命名」「页数」），拼上章节路径能显著提升相关性打分；
    段落/列表块自带上下文，拼路径反而会抬高负样本分数（实测 77 号）。

    v1.42.0：模板目录的块在问句含「模板」时再前置「文档：<文件名主干>」，
    补回只存在于文件名里的区分词（详见 TEMPLATE_RERANK_DIR 注释）。
    """
    meta = doc.metadata or {}
    text = doc.page_content
    if (getattr(cfg, "rerank_section_prefix_enabled", False)
            and meta.get("block_type") == "table"):
        path = meta.get("section_path") or meta.get("section") or ""
        if path:
            text = f"路径：{path}\n{text}"
    prefix = _template_rerank_prefix(doc, query)
    return f"{prefix}{text}" if prefix else text


def rerank(query: str, docs: list[Document], top_k: int, cfg) -> list[tuple[Document, float]]:
    """Cross-Encoder 精排（FR-017）：硅基流动 POST /v1/rerank。

    bge-reranker-v2-m3 将 query 与文档拼接整体编码，输出 0~1 相关性分数，
    域内/域外区分度远高于向量余弦相似度（LLD §2.5）。
    429/5xx/网络错误经 with_retry 退避重试；重试用尽抛出，
    由 hybrid_retrieve 降级为纯向量链路。

    v1.24.0：送评文本经 `_rerank_text` 加工（表格块拼 section_path），
    返回的仍是原始 Document，避免路径前缀污染上下文与引用明细。
    """
    if not docs:
        return []
    if not cfg.siliconflow_api_key:
        raise RuntimeError("SILICONFLOW_API_KEY 未配置（rerank 不可用）")
    texts = [_rerank_text(d, cfg, query) for d in docs]
    template_hits = sum(
        1 for d in docs if _template_rerank_prefix(d, query))
    if template_hits:
        logger.info(
            "rerank 命中模板前置分支：%d/%d 块（问句含「%s」）",
            template_hits, len(docs), TEMPLATE_RERANK_QUERY_KEYWORD)
    payload = {
        "model": cfg.rerank_model,
        "query": query,
        "documents": texts,
        "top_n": top_k,
    }

    def _post():
        resp = requests.post(
            f"{cfg.siliconflow_base_url}/rerank",
            headers={"Authorization": f"Bearer {cfg.siliconflow_api_key}"},
            json=payload,
            timeout=30,
        )
        resp.raise_for_status()
        return resp

    resp = with_retry(_post)()
    results = resp.json()["results"]
    return [
        (docs[r["index"]], float(r["relevance_score"]))
        for r in results[:top_k]
    ]


def _cosine_retrieve(query, collection, cfg, visible=None) -> list[tuple[Document, float]]:
    """余弦口径回退链路：[(Document, 相似度)]，分数统一「越大越相关」。

    visible（v0.4.6，FR-029）：source 白名单，透传 search_with_score 过滤。
    """
    return [
        (doc, distance_to_similarity(dist))
        for doc, dist in search_with_score(query, collection, cfg.top_k, visible)
    ]


def vector_search_multi(
    query: str, collections: list, k: int, visible: list[str] | None = None,
) -> list[tuple[Document, float]]:
    """多库向量检索（v1.17.0 多知识库）：逐库召回 → 跨库按相似度归并取前 k。

    Returns:
        [(Document, similarity)]，similarity ∈ [0,1] 降序；跨库同内容
        （page_content 一致）去重保最优，避免 RRF/重排重复计票。
    """
    merged: dict[str, tuple[Document, float]] = {}
    for coll in collections:
        for doc, dist in search_with_score(query, coll, k, visible):
            sim = distance_to_similarity(dist)
            key = doc.page_content
            if key not in merged or sim > merged[key][1]:
                merged[key] = (doc, sim)
    ranked = sorted(merged.values(), key=lambda p: -p[1])
    return ranked[:k]


def build_hybrid_ctx_multi(collections: list, cfg):
    """多库混合检索上下文：语料跨库拼接（BM25 通道一次构建）。

    非 hybrid 模式 / 离线返回 (None, None)——与单库 build_hybrid_ctx 同口径。
    """
    if cfg.retrieval_mode != "hybrid" or cfg.offline:
        return None, None
    corpus: list[Document] = []
    for coll in collections:
        corpus.extend(load_corpus(coll))
    logger.info("多库混合检索上下文就绪：BM25 语料 %d 块（%d 库）", len(corpus), len(collections))
    return corpus, None


def hybrid_retrieve(query, collection, cfg,
                    all_docs=None, bm25_retriever=None,
                    visible=None,
                    collections: list | None = None) -> tuple[list, str]:
    """混合检索统一入口（FR-016/017，LLD §1.2 hybrid.py）。

    Args:
        query: 用户问题。
        collection: 主 Chroma collection（向量通道；collections 缺省时使用）。
        cfg: Config（retrieval_mode / hybrid_candidate_k / rrf_k / rerank 参数）。
        all_docs: BM25 语料（build_hybrid_ctx / build_hybrid_ctx_multi 预构建）。
        bm25_retriever: 预构建的 BM25Retriever（可选，惰性构建兜底）。
        visible: 可见 source 白名单（v0.4.6，FR-029，LLD §2.9）。None = 不过滤
            （admin/免登录）；空列表 = 检索恒空；非空 = 向量 where 过滤 +
            BM25 语料预过滤（rerank 候选集已继承过滤）。
        collections:（v1.17.0 多知识库）非空时向量通道逐库检索跨库归并
            （vector_search_multi），collection 参数被忽略；BM25 语料仍来自
            all_docs（build_hybrid_ctx_multi 拼接）。

    Returns:
        ([(Document, 分数)], 分数口径)：
        - 口径 "rerank"：分数为 Cross-Encoder 相关性（0~1），拒答阈值用
          cfg.rerank_refuse_threshold；
        - 口径 "cosine"：分数为余弦相似度（降级/对照链路），阈值用
          cfg.effective_refuse_threshold。
        分数统一「越大越相关」，调用方 max() 后按口径传阈值即可。
    """
    # 降级判定：vector 对照模式 / 离线 / 无 BM25 语料（collections 模式下
    # all_docs 由 build_hybrid_ctx_multi 提供，同样走此判定）
    if cfg.retrieval_mode != "hybrid" or cfg.offline or all_docs is None:
        if collections:
            # 多库 + vector 模式：逐库 cosine 归并（对照链路也跨库）
            merged: list[tuple[Document, float]] = []
            seen: set[str] = set()
            for coll in collections:
                for doc, dist in search_with_score(query, coll, cfg.top_k, visible):
                    if doc.page_content in seen:
                        continue
                    seen.add(doc.page_content)
                    merged.append((doc, distance_to_similarity(dist)))
            merged.sort(key=lambda p: -p[1])
            return merged[: cfg.top_k], "cosine"
        return _cosine_retrieve(query, collection, cfg, visible), "cosine"
    try:
        # v1.28.0 分段计时：检索（向量 + BM25）→ 融合 → rerank 三段独立计时。
        from obs import timing as _timing
        _trace = _timing.current()
        _t_seg = time.perf_counter()
        # 向量通道：source 白名单过滤（FR-029，LLD §2.9）
        if collections:
            vec_hits = [doc for doc, _ in vector_search_multi(
                query, collections, cfg.hybrid_candidate_k, visible)]
        else:
            vec_hits = [
                doc for doc, _ in search_with_score(
                    query, collection, cfg.hybrid_candidate_k, visible)
            ]
        # BM25 通道：语料按 visible 预过滤，避免未授权块进入 RRF 融合。
        # v1.33.0：主索引/标题索引/术语表统一走稳定键缓存；visible 范围进键，
        # 不同可见范围不会串库（键天然不同）。
        if visible is not None:
            corpus = [d for d in all_docs if d.metadata.get("source") in visible]
        else:
            corpus = all_docs
        coll_scope = collections or ([collection] if collection is not None else [])
        # 指纹只算一次：主索引需要（visible 过滤 / 无预构建索引）或短问法扩展需要。
        # 单库长问法的预构建索引已在 build_hybrid_ctx 算过键，这里不重复哈希。
        is_short = len(query.strip()) <= SHORT_QUERY_MAX_CHARS
        need_fp = bm25_cache_enabled() and (
            visible is not None or bm25_retriever is None or is_short)
        corpus_fp = corpus_fingerprint(corpus) if need_fp else None
        if visible is not None:
            retriever = _bm25_index(
                corpus, cfg.hybrid_candidate_k, collections=coll_scope,
                visible=visible, fingerprint=corpus_fp)
        else:
            retriever = bm25_retriever or _bm25_index(
                corpus, cfg.hybrid_candidate_k, collections=coll_scope,
                visible=None, fingerprint=corpus_fp)
        bm25_hits = retriever.invoke(query)
        # 短问法扩展通道（v1.31.1，仅检索层）：标题通道 + 术语对照扩展。
        # 候选池上限不变（仍按 hybrid_candidate_k × 2 截断），只是让被 16 名
        # 门槛挡住的正确块有机会进入重排。
        extra_channels: list[list[Document]] = []
        if is_short:
            extra_channels.append(
                _title_index(
                    corpus, cfg.hybrid_candidate_k, cache=True,
                    collections=coll_scope, visible=visible,
                    fingerprint=corpus_fp,
                ).invoke(_keyword_query(query))
            )
            for extra_query in _glossary_extended_queries(
                query, corpus, cache=True, collections=coll_scope,
                visible=visible, fingerprint=corpus_fp,
            ):
                if collections:
                    extra_channels.append([doc for doc, _ in vector_search_multi(
                        extra_query, collections, cfg.hybrid_candidate_k, visible)])
                else:
                    extra_channels.append([doc for doc, _ in search_with_score(
                        extra_query, collection, cfg.hybrid_candidate_k, visible)])
                extra_channels.append(retriever.invoke(extra_query))
        if _trace is not None:
            _trace.add("retrieve", (time.perf_counter() - _t_seg) * 1000)
        _t_seg = time.perf_counter()
        fused = rrf_fuse(vec_hits, bm25_hits, *extra_channels, k=cfg.rrf_k)[
            :cfg.hybrid_candidate_k * RERANK_CANDIDATE_FACTOR]
        if _trace is not None:
            _trace.add("fuse", (time.perf_counter() - _t_seg) * 1000)
        _t_seg = time.perf_counter()
        ranked = rerank(query, fused, cfg.top_k, cfg)
        if _trace is not None:
            _trace.add("rerank", (time.perf_counter() - _t_seg) * 1000)
        return ranked, "rerank"
    except Exception as e:  # noqa: BLE001 —— FR-026 降级：重排失败回退纯向量
        logger.warning("混合检索降级为纯向量链路（FR-026）：%s", e)
        if collections:
            merged = []
            for coll in collections:
                merged.extend(_cosine_retrieve(query, coll, cfg, visible))
            merged.sort(key=lambda p: -p[1])
            return merged[: cfg.top_k], "cosine"
        return _cosine_retrieve(query, collection, cfg, visible), "cosine"
