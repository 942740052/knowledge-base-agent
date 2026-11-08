"""BM25 索引缓存（v1.33.0）：失效正确性 / 并发 / 开关等价。

覆盖验收要求：
- 冷启动首请求正常；同语料第二次请求命中（同一对象）
- 入库新文档后缓存被主动清理，且新内容可被 BM25 检索到
- 删除文档后不可再被检索到
- 切换知识库 / visible 范围不串库（键含 collection 名与 visible）
- 环境变量关闭缓存时结果与开启逐字节一致（每次重建、不复用对象）
- 两个并发查询 + 一个入库交错，不崩、不串、最终能看到新内容
"""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from langchain_core.documents import Document

from config import get_embedder
from document.indexer import add_documents, delete_by_source, get_collection
from guard.refuse import should_refuse
from retrieval import hybrid as H


def _fresh(cfg, name):
    return get_collection(name, cfg.persist_dir, get_embedder(cfg))


def _make_kb(cfg, name, source, text):
    """建一个只含单块文档的知识库（离线假 embedding）。"""
    coll = _fresh(cfg, name)
    coll.add_documents(
        [Document(page_content=text, metadata={"source": source, "section": "测试"})],
        ids=[f"{source}::0"],
    )
    return coll


def _texts(hits):
    return [d.page_content for d in hits]


@pytest.fixture(autouse=True)
def _clean_cache(monkeypatch):
    monkeypatch.setenv(H.BM25_CACHE_ENABLED_ENV, "1")
    H.invalidate_bm25_cache("test-start")
    H.reset_bm25_cache_stats()
    yield
    H.invalidate_bm25_cache("test-end")
    H.reset_bm25_cache_stats()


@pytest.fixture()
def cache_kb(offline_cfg):
    return _make_kb(
        offline_cfg, "kb_cache_a", "a.md", "量子香蕉是缓存测试用的虚构水果")


# ---------- 冷启动 + 命中 ----------

def test_cold_start_then_hit(cache_kb):
    docs = H.load_corpus(cache_kb)
    assert docs, "语料为空"

    first = H._bm25_index(docs, 4, collections=[cache_kb])
    hits = first.invoke("量子香蕉")
    assert any("量子香蕉" in t for t in _texts(hits)), "冷启动首请求检索失败"
    stats = H.bm25_cache_stats()
    assert stats["miss"] == 1 and stats["hit"] == 0 and stats["entries"] == 1

    second = H._bm25_index(docs, 4, collections=[cache_kb])
    assert second is first, "同语料第二次请求未命中缓存"
    assert H.bm25_cache_stats()["hit"] == 1


# ---------- 入库 / 删除失效 ----------

def test_ingest_invalidates_and_new_content_searchable(offline_cfg, cache_kb):
    docs = H.load_corpus(cache_kb)
    H._bm25_index(docs, 4, collections=[cache_kb])
    assert H.bm25_cache_stats()["entries"] >= 1

    add_documents(
        [Document(page_content="火星土豆是入库失效测试的虚构蔬菜",
                  metadata={"source": "new.md", "section": "新增"})],
        get_embedder(offline_cfg), "kb_cache_a", offline_cfg.persist_dir,
    )
    # 主动清理生效（而不是只靠指纹刚好变化）
    assert H.bm25_cache_stats()["entries"] == 0, "入库后缓存未主动清理"

    coll = _fresh(offline_cfg, "kb_cache_a")
    rebuilt = H._bm25_index(H.load_corpus(coll), 4, collections=[coll])
    assert any("火星土豆" in t for t in _texts(rebuilt.invoke("火星土豆"))), \
        "入库后新内容不可检索"


def test_delete_invalidates_and_content_gone(offline_cfg):
    coll = _fresh(offline_cfg, "kb_cache_del")
    coll.add_documents([
        Document(page_content="保留片段用于维持非空语料",
                 metadata={"source": "keep.md", "section": "保留"}),
        Document(page_content="量子香蕉将被删除失效测试覆盖",
                 metadata={"source": "del.md", "section": "删除"}),
    ], ids=["keep.md::0", "del.md::0"])
    docs = H.load_corpus(coll)
    idx = H._bm25_index(docs, 4, collections=[coll])
    assert any("量子香蕉" in t for t in _texts(idx.invoke("量子香蕉")))

    deleted = delete_by_source("del.md", "kb_cache_del", offline_cfg.persist_dir,
                               get_embedder(offline_cfg))
    assert deleted == 1
    assert H.bm25_cache_stats()["entries"] == 0, "删除后缓存未主动清理"

    coll = _fresh(offline_cfg, "kb_cache_del")
    rebuilt = H._bm25_index(H.load_corpus(coll), 4, collections=[coll])
    assert all("量子香蕉" not in t for t in _texts(rebuilt.invoke("量子香蕉"))), \
        "已删除内容仍被检索到"


# ---------- 切库 / visible 不串库 ----------

def test_switch_kb_and_visible_do_not_cross(offline_cfg):
    a = _make_kb(offline_cfg, "kb_switch_a", "a.md", "量子香蕉属于知识库甲")
    b = _make_kb(offline_cfg, "kb_switch_b", "b.md", "火星土豆属于知识库乙")
    docs_a, docs_b = H.load_corpus(a), H.load_corpus(b)

    idx_a = H._bm25_index(docs_a, 4, collections=[a])
    idx_b = H._bm25_index(docs_b, 4, collections=[b])
    assert all("火星土豆" not in t for t in _texts(idx_a.invoke("火星土豆")))
    assert all("量子香蕉" not in t for t in _texts(idx_b.invoke("量子香蕉")))

    key_a = H._cache_key("bm25_main", docs_a, 4, [a], None)
    key_b = H._cache_key("bm25_main", docs_a, 4, [b], None)
    assert key_a != key_b, "collection 名未进入缓存键"

    combined = docs_a + docs_b
    scoped = [d for d in combined if d.metadata.get("source") in ("a.md",)]
    key_none = H._cache_key("bm25_main", scoped, 4, [a], None)
    key_vis = H._cache_key("bm25_main", scoped, 4, [a], ["a.md"])
    assert key_none != key_vis, "visible 范围未进入缓存键"

    scoped_idx = H._bm25_index(scoped, 4, collections=[a], visible=["a.md"])
    assert all("火星土豆" not in t for t in _texts(scoped_idx.invoke("火星土豆")))
    # visible 过滤后语料只有 a.md，索引也只应含 a.md
    assert {d.metadata.get("source") for d in scoped_idx.docs} == {"a.md"}


# ---------- 开关等价 ----------

def test_switch_off_is_output_equivalent(cache_kb, monkeypatch):
    docs = H.load_corpus(cache_kb)
    question = "量子香蕉"

    on_idx = H._bm25_index(docs, 4, collections=[cache_kb])
    on_hits = _texts(on_idx.invoke(question))
    on_title = _texts(H._title_index(docs, 4, collections=[cache_kb]).invoke(question))
    on_gloss = dict(H._glossary(docs, collections=[cache_kb]))

    monkeypatch.setenv(H.BM25_CACHE_ENABLED_ENV, "0")
    off_idx1 = H._bm25_index(docs, 4, collections=[cache_kb])
    off_idx2 = H._bm25_index(docs, 4, collections=[cache_kb])
    assert off_idx1 is not off_idx2, "开关关闭后仍在复用缓存对象"
    assert _texts(off_idx1.invoke(question)) == on_hits == _texts(off_idx2.invoke(question))

    assert _texts(H._title_index(docs, 4, collections=[cache_kb]).invoke(question)) == on_title
    assert dict(H._glossary(docs, collections=[cache_kb])) == on_gloss

    # 关闭状态下不产生新的缓存条目（旧命中项被忽略）
    before = H.bm25_cache_stats()["entries"]
    H._bm25_index(docs, 4, collections=[cache_kb])
    assert H.bm25_cache_stats()["entries"] == before


# ---------- 并发：2 查询 + 1 入库交错 ----------

def test_concurrent_queries_with_ingest(offline_cfg):
    name = "kb_cache_concurrent"
    coll = _make_kb(offline_cfg, name, "base.md", "基础缓存并发测试内容")
    H._bm25_index(H.load_corpus(coll), 4, collections=[coll])

    errors = []
    stop = time.time() + 3.0

    def query_worker(question):
        try:
            while time.time() < stop:
                fresh = _fresh(offline_cfg, name)
                H._bm25_index(H.load_corpus(fresh), 4, collections=[fresh]).invoke(question)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    def ingest_worker():
        try:
            time.sleep(0.2)
            add_documents(
                [Document(page_content="量子香蕉并发入库片段",
                          metadata={"source": "conc.md", "section": "并发"})],
                get_embedder(offline_cfg), name, offline_cfg.persist_dir,
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(query_worker, "基础缓存"),
                   pool.submit(query_worker, "量子香蕉"),
                   pool.submit(ingest_worker)]
        for fut in futures:
            fut.result()

    assert not errors, f"并发交错出现异常：{errors!r}"
    fresh = _fresh(offline_cfg, name)
    idx = H._bm25_index(H.load_corpus(fresh), 4, collections=[fresh])
    assert any("量子香蕉" in t for t in _texts(idx.invoke("量子香蕉"))), \
        "并发入库后新内容不可检索（疑似返回旧索引）"


# ---------- 空语料（v1.33.1）----------

def test_empty_corpus_with_cache_enabled():
    """空语料 + 缓存开启：不抛异常、检索恒空，空索引本身也能命中缓存。"""
    main1 = H._bm25_index([], 4)
    assert main1.invoke("任意问题") == []
    assert H.bm25_cache_stats()["entries"] == 1
    assert H._bm25_index([], 4) is main1, "空语料第二次未命中缓存"

    assert H._title_index([], 4).invoke("任意问题") == []
    assert H._glossary([]) == {}


def test_delete_all_documents_then_question_refuses(offline_cfg, monkeypatch):
    """删到 0 文档后提问：不抛异常、不 500；检索为空 → 拒答（不是「能答」）。"""
    name = "kb_cache_empty"
    _make_kb(offline_cfg, name, "only.md", "唯一文档将被删除")
    deleted = delete_by_source("only.md", name, offline_cfg.persist_dir,
                               get_embedder(offline_cfg))
    assert deleted == 1
    coll = _fresh(offline_cfg, name)
    assert H.load_corpus(coll) == []

    # 离线配置默认走 vector 会绕过 BM25 建索引；临时切到 hybrid 复现旧崩溃路径
    monkeypatch.setattr(offline_cfg, "offline", False)
    monkeypatch.setattr(offline_cfg, "retrieval_mode", "hybrid")
    corpus, retriever = H.build_hybrid_ctx(coll, offline_cfg)  # 旧实现此处抛 ValueError
    assert corpus == []
    assert retriever.invoke("知识库里的唯一文档讲了什么") == []

    ranked, _metric = H.hybrid_retrieve(
        "知识库里的唯一文档讲了什么", coll, offline_cfg, corpus, retriever)
    assert ranked == []
    # 空库不该静默变成「能答」：classify_node 对恒空结果走 refuse 分支
    max_score = max((s for _, s in ranked), default=0.0)
    assert should_refuse(max_score, offline_cfg.rerank_refuse_threshold)
