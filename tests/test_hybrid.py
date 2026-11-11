"""混合检索与重排离线测试（FR-016/017 离线可测子集，TC-017/018 基础件）。

覆盖：
- RRF 倒数排名融合：双通道命中块升权、去重、排序（纯逻辑，无 API）
- BM25 中文通道：jieba 分词精确词召回
- load_corpus：Chroma 全量拉取还原 Document（BM25 语料）
- 拒答口径切换：vector 模式 / 离线 → cosine；rerank 失败 → 降级 cosine（FR-026）
- FR-041 诱导幻觉评测集加载

Cross-Encoder rerank 的真实调用由在线评测（TC-018）验证，离线仅验证降级链路。
"""

import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

from config import PROJECT_ROOT, load_config
from document.indexer import build_index, get_collection
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from eval.hallucination import load_hallucination_dataset
from retrieval.hybrid import (bm25_search, hybrid_retrieve, load_corpus,
                              rrf_fuse, rerank, _rerank_text)

from config import get_embedder  # noqa: E402  (与上面 config 导入同模块，便于阅读)


def _build_kb(offline_cfg, sample_data_dir):
    """把样例文档建入临时向量库（离线假 embedding，FR-038），返回 collection。"""
    docs = load_document(
        str(next(p for p in Path(sample_data_dir).glob("*.md")))
    )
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


# ---------- RRF 融合（FR-016，纯逻辑） ----------

def test_rrf_fuse():
    """双通道均命中的块融合分最高；去重正确；排序按融合分降序。"""
    vec_hits = [
        Document(page_content="A"),
        Document(page_content="B"),
        Document(page_content="C"),
    ]
    bm25_hits = [
        Document(page_content="B"),
        Document(page_content="D"),
        Document(page_content="A"),
    ]
    fused = rrf_fuse(vec_hits, bm25_hits, k=60)
    # B: 1/62 + 1/61（两通道均靠前）> A: 1/61 + 1/63 > D: 1/62 > C: 1/63
    assert [d.page_content for d in fused] == ["B", "A", "D", "C"]
    assert len(fused) == 4, "同块去重失败"


# ---------- BM25 中文通道（FR-016） ----------

def test_bm25_search():
    docs = [
        Document(page_content="大模型幻觉是指模型生成看似合理但与事实不符内容的现象"),
        Document(page_content="拒答机制通过相似度阈值过滤知识库未覆盖的问题"),
        Document(page_content="文档切分采用递归字符切分并保留 overlap"),
    ]
    hits = bm25_search("幻觉是什么", docs, 2)
    assert hits, "BM25 召回为空"
    assert "幻觉" in hits[0].page_content, "精确关键词未排最前"
    assert len(hits) <= 2


# ---------- load_corpus（BM25 语料构建） ----------

def test_load_corpus(offline_cfg, sample_data_dir):
    collection = _build_kb(offline_cfg, sample_data_dir)
    corpus = load_corpus(collection)
    assert corpus, "全量拉取为空"
    assert all("source" in d.metadata and "section" in d.metadata for d in corpus), \
        "metadata 未随 corpus 还原"


# ---------- 拒答口径切换（FR-017 / FR-026 降级） ----------

def test_hybrid_offline_forces_vector_mode(offline_cfg, sample_data_dir):
    """离线自检：load_config 强制 retrieval_mode=vector → cosine 口径。"""
    assert offline_cfg.retrieval_mode == "vector"
    collection = _build_kb(offline_cfg, sample_data_dir)
    scored, metric = hybrid_retrieve("什么是大模型幻觉？", collection, offline_cfg)
    assert metric == "cosine", "离线链路必须走纯向量口径"
    assert scored, "cosine 回退链路检索为空"


def test_hybrid_fallback_on_rerank_failure(offline_cfg, sample_data_dir, monkeypatch):
    """hybrid 模式下 rerank 失败 → 降级 cosine 口径（FR-026：降级不崩溃）。"""
    collection = _build_kb(offline_cfg, sample_data_dir)

    cfg = load_config(offline=False)  # 在线配置（rerank 分支可达）
    cfg.retrieval_mode = "hybrid"
    # 复用离线建的临时库与路径（哈希向量空间内自查自，分数自洽）
    cfg.persist_dir = offline_cfg.persist_dir
    cfg.db_path = offline_cfg.db_path
    cfg.log_file = offline_cfg.log_file

    def _boom(*args, **kwargs):
        raise RuntimeError("rerank unavailable")

    monkeypatch.setattr("retrieval.hybrid.rerank", _boom)
    scored, metric = hybrid_retrieve(
        "什么是大模型幻觉？", collection, cfg,
        all_docs=load_corpus(collection),
    )
    assert metric == "cosine", "rerank 失败后应降级 cosine 口径"
    assert scored, "降级链路检索为空"


# ---------- FR-041 诱导幻觉评测集 ----------

def test_hallucination_dataset_load():
    path = str(PROJECT_ROOT / "data" / "hallucination_dataset.json")
    items = load_hallucination_dataset(path)
    assert len(items) == 8, "诱导幻觉题数量与设计不符"
    assert all(i.question for i in items)
    assert all(i.judge_hint for i in items), "裁判判据提示缺失"


# ---------- v1.24.0 表格块拼 section_path ----------

def _doc(block_type: str, text: str = "样式 | 规范") -> Document:
    return Document(
        page_content=f"【格式规范】\n{text}",
        metadata={"section": "格式规范", "section_path": "简历写作规范 > 格式规范",
                  "block_type": block_type},
    )


def test_rerank_text_prefixes_table_only():
    """仅表格块拼路径；段落块保持原样，关闭开关后全部原样。"""
    cfg = load_config(offline=False)
    cfg.rerank_section_prefix_enabled = True
    table = _doc("table")
    para = _doc("paragraph", "正文与标题字号不得小于 10.5 磅。")
    assert _rerank_text(table, cfg).startswith("路径：简历写作规范 > 格式规范\n")
    assert _rerank_text(para, cfg) == para.page_content

    cfg.rerank_section_prefix_enabled = False
    assert _rerank_text(table, cfg) == table.page_content


def test_rerank_uses_prefixed_text_but_returns_original(monkeypatch):
    """送评文本带路径，返回的 Document 仍是原文（前缀不污染上下文/引用）。"""
    import retrieval.hybrid as hybrid_mod

    cfg = load_config(offline=False)
    cfg.siliconflow_api_key = "test-key"
    cfg.rerank_section_prefix_enabled = True
    docs = [_doc("table"), _doc("paragraph", "段落正文")]
    captured = {}

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"results": [
                {"index": i, "relevance_score": 0.9 - i * 0.1}
                for i in range(len(docs))
            ]}

    def _post(url, headers=None, json=None, timeout=None):
        captured.update(json)
        return _Resp()

    monkeypatch.setattr(hybrid_mod.requests, "post", _post)
    scored = rerank("简历文件应该怎么命名？", docs, len(docs), cfg)

    assert captured["documents"][0].startswith("路径：简历写作规范 > 格式规范\n")
    assert captured["documents"][1] == docs[1].page_content
    assert [d.page_content for d, _ in scored] == [d.page_content for d in docs]


# ---------- v1.42.0 模板目录重排前置文件名 ----------

def _template_doc(block_type: str = "paragraph") -> Document:
    return Document(
        page_content="【Agent 定义 - [Agent 名称]】\n> Agent 类型：[评审 / 审查 / 验证]",
        metadata={
            "source": "经验仓库/04-模板-templates/Agent定义-模板-agent-definition-template.md",
            "section": "Agent 定义 - [Agent 名称]",
            "section_path": "Agent 定义 - [Agent 名称]",
            "block_type": block_type,
        },
    )


def test_rerank_text_template_prefix_when_query_mentions_template():
    """命中：模板目录 + 问句含「模板」→ 前置「文档：<文件名主干>」。"""
    from types import SimpleNamespace

    cfg = SimpleNamespace(rerank_section_prefix_enabled=True)
    doc = _template_doc()
    text = _rerank_text(doc, cfg, "Agent 模板的「Agent 类型」有哪些可选值？")
    assert text.startswith("文档：Agent定义-模板-agent-definition-template\n")
    assert text.endswith(doc.page_content)


def test_rerank_text_no_template_prefix_when_query_lacks_keyword():
    """问句不含「模板」→ 保持原样（不因目录命中而加前缀）。"""
    from types import SimpleNamespace

    cfg = SimpleNamespace(rerank_section_prefix_enabled=True)
    doc = _template_doc()
    assert _rerank_text(doc, cfg, "Agent 定义要求填写哪几个类型？") == doc.page_content


def test_rerank_text_no_template_prefix_outside_template_dir():
    """非模板目录 + 问句含「模板」→ 保持原样。"""
    from types import SimpleNamespace

    cfg = SimpleNamespace(rerank_section_prefix_enabled=True)
    doc = Document(
        page_content="【格式规范】\n正文与标题字号不得小于 10.5 磅。",
        metadata={"source": "经验仓库/01-AI应用开发/简历写作规范.md",
                  "section": "格式规范", "section_path": "简历写作规范 > 格式规范",
                  "block_type": "paragraph"},
    )
    assert _rerank_text(doc, cfg, "模板里的格式规范是什么？") == doc.page_content
