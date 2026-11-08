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

import re
import time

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


def _build_bm25(docs: list[Document], top_k: int):
    """构建 BM25Retriever（关键词通道，FR-016）。

    语料在 build_graph / run_eval 启动时构建一次，逐题复用，避免重复建索引。
    """
    from langchain_community.retrievers import BM25Retriever
    return BM25Retriever.from_documents(
        docs, preprocess_func=_jieba_tokenize, k=top_k
    )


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
_TITLE_INDEX_CACHE: dict[tuple[int, int], object] = {}
_GLOSSARY_CACHE: dict[tuple[int, int], dict[str, str]] = {}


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


def _title_index(docs: list[Document], top_k: int, cache: bool = True):
    """标题通道 BM25（按语料对象缓存，避免逐题重建）。"""
    key = (id(docs), len(docs))
    if cache:
        cached = _TITLE_INDEX_CACHE.get(key)
        if cached is not None:
            return cached
    retriever = _build_bm25(_title_augmented(docs), top_k)
    if cache:
        _TITLE_INDEX_CACHE[key] = retriever
    return retriever


def _glossary(docs: list[Document], cache: bool = True) -> dict[str, str]:
    """从语料「英文（中文）」括注提取术语对照表（默认按语料对象缓存）。"""
    key = (id(docs), len(docs))
    if cache:
        cached = _GLOSSARY_CACHE.get(key)
        if cached is not None:
            return cached
    table: dict[str, str] = {}
    for doc in docs:
        for latin, chinese in _GLOSS_RE.findall(doc.page_content):
            table.setdefault(latin.lower(), chinese)
    if cache:
        _GLOSSARY_CACHE[key] = table
    return table


def _glossary_extended_queries(
    query: str, docs: list[Document], cache: bool = True
) -> list[str]:
    """按语料术语对照扩展短问法（如「Agent 是什么？」→「Agent 是什么？ 智能体」）。"""
    glossary = _glossary(docs, cache=cache)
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
    return corpus, _build_bm25(corpus, cfg.hybrid_candidate_k)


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


def _rerank_text(doc: Document, cfg) -> str:
    """构造送进 Cross-Encoder 的文本（v1.24.0）。

    仅对表格块拼接「路径：<section_path>」：表格转为结构化文本后缺少
    上下文词（如「命名」「页数」），拼上章节路径能显著提升相关性打分；
    段落/列表块自带上下文，拼路径反而会抬高负样本分数（实测 77 号）。
    """
    if not getattr(cfg, "rerank_section_prefix_enabled", False):
        return doc.page_content
    meta = doc.metadata or {}
    if meta.get("block_type") != "table":
        return doc.page_content
    path = meta.get("section_path") or meta.get("section") or ""
    return f"路径：{path}\n{doc.page_content}" if path else doc.page_content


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
    payload = {
        "model": cfg.rerank_model,
        "query": query,
        "documents": [_rerank_text(d, cfg) for d in docs],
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
        # BM25 通道：语料按 visible 预过滤，避免未授权块进入 RRF 融合
        if visible is not None:
            corpus = [d for d in all_docs if d.metadata.get("source") in visible]
            retriever = _build_bm25(corpus, cfg.hybrid_candidate_k)
        else:
            corpus = all_docs
            retriever = bm25_retriever or _build_bm25(all_docs, cfg.hybrid_candidate_k)
        bm25_hits = retriever.invoke(query)
        # 短问法扩展通道（v1.31.1，仅检索层）：标题通道 + 术语对照扩展。
        # 候选池上限不变（仍按 hybrid_candidate_k × 2 截断），只是让被 16 名
        # 门槛挡住的正确块有机会进入重排。
        extra_channels: list[list[Document]] = []
        if len(query.strip()) <= SHORT_QUERY_MAX_CHARS:
            extra_channels.append(
                _title_index(corpus, cfg.hybrid_candidate_k, cache=visible is None)
                .invoke(_keyword_query(query))
            )
            for extra_query in _glossary_extended_queries(
                query, corpus, cache=visible is None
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
