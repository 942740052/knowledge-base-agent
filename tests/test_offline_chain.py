"""离线全链路测试（FR-038 / TC-016 及可自动化子集）。

覆盖：
- TC-002 加载解析 / TC-003 切分（metadata 传播）
- TC-004 哈希向量化（1024 维，FR-038 替代口径）
- TC-005 入库幂等拦截
- TC-006 语义检索 / TC-010 阈值拒答
- TC-011 引用编号 / TC-012 出处
- TC-013 意图路由（kb / casual / refuse）
- TC-014 多轮记忆：thread_id 隔离（SqliteSaver 持久化）
- TC-016 离线自检全链路
"""

import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from config import get_embedder
from document.indexer import build_index, get_collection
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from agent.graph import build_graph
from eval.dataset import load_dataset
from eval.metrics import run_eval
from guard.citation import extract_source, number_docs
from guard.refuse import distance_to_similarity, should_refuse
from retrieval.retriever import search_with_score


def _build_kb(offline_cfg, sample_data_dir):
    """把样例文档建入临时向量库（离线假 embedding，FR-038）。"""
    docs = load_document(
        str(next(p for p in __import__("pathlib").Path(sample_data_dir).glob("*.md")))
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


# ---------- TC-002 / TC-003：加载与切分 ----------

def test_load_and_split(sample_data_dir, offline_cfg):
    docs = load_document(
        str(next(p for p in __import__("pathlib").Path(sample_data_dir).glob("*.md")))
    )
    assert docs, "文档加载结果为空"
    assert docs[0].metadata["source"].endswith(".md")

    chunks = split_documents(
        docs, build_splitter(offline_cfg.chunk_size, offline_cfg.chunk_overlap)
    )
    assert 2 <= len(chunks) <= 30, "切分块数不合理"
    # metadata 三件套（数据库设计说明书 §2）：source / section / chunk_index
    for c in chunks:
        assert "source" in c.metadata and "section" in c.metadata and "chunk_index" in c.metadata
    sections = {c.metadata["section"] for c in chunks}
    assert any("幻觉" in s for s in sections), "节标题未传播到块 metadata"


# ---------- TC-005：入库幂等 ----------

def test_idempotent_build(offline_cfg, sample_data_dir):
    _build_kb(offline_cfg, sample_data_dir)
    docs = load_document(
        str(next(p for p in __import__("pathlib").Path(sample_data_dir).glob("*.md")))
    )
    chunks = split_documents(docs, build_splitter(800, 100))
    with pytest.raises(SystemExit):
        build_index(
            chunks, get_embedder(offline_cfg),
            offline_cfg.collection_name, offline_cfg.persist_dir,
        )


# ---------- TC-006 / TC-010：检索与拒答 ----------

def test_retrieval_and_refusal(offline_cfg, sample_data_dir):
    collection = _build_kb(offline_cfg, sample_data_dir)

    scored = search_with_score("什么是大模型幻觉？", collection, 4)
    assert scored, "检索结果为空"
    best_sim = max(distance_to_similarity(d) for _, d in scored)
    assert not should_refuse(best_sim, offline_cfg.effective_refuse_threshold)

    scored_bad = search_with_score("红烧肉怎么做才好吃？", collection, 4)
    worst_sim = max(distance_to_similarity(d) for _, d in scored_bad)
    assert should_refuse(worst_sim, offline_cfg.effective_refuse_threshold)


# ---------- TC-011 / TC-012：引用与出处 ----------

def test_citation_and_source(offline_cfg, sample_data_dir):
    collection = _build_kb(offline_cfg, sample_data_dir)
    docs = [d for d, _ in search_with_score("拒答机制是什么？", collection, 4)]
    numbered = number_docs(docs)
    assert [n for n, _ in numbered] == [1, 2, 3, 4]
    source = extract_source(numbered[0][1])
    assert "#" in source and "AI产品知识库" in source


# ---------- TC-013 / TC-014：编排路由与会话隔离 ----------

def test_graph_routes(offline_cfg, sample_data_dir):
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}

    state = graph.invoke({"question": "什么是大模型幻觉？"}, cfg)
    assert state["route"] == "kb" and "[1]" in state["answer"]

    # v1.4：有检索结果但低分 → fallback 兜底闲聊（不再冷拒答）
    state = graph.invoke({"question": "红烧肉怎么做才好吃？"}, cfg)
    assert state["route"] == "fallback" and state["answer"]

    # 元能力问句（v1.4 正则）→ 闲聊分支
    state = graph.invoke({"question": "你能回答什么问题？"}, cfg)
    assert state["route"] == "casual" and state["answer"]

    state = graph.invoke({"question": "你好"}, cfg)
    assert state["route"] == "casual" and state["answer"]


def test_thread_isolation_and_memory(offline_cfg, sample_data_dir):
    """TC-014：不同 thread_id 会话隔离；同 thread 多轮消息累积（FR-012/023）。"""
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)

    tid_a, tid_b = str(uuid.uuid4()), str(uuid.uuid4())
    q = "什么是大模型幻觉？"
    graph.invoke({"question": q}, {"configurable": {"thread_id": tid_a}})
    state_a2 = graph.invoke(
        {"question": "拒答阈值是多少？"}, {"configurable": {"thread_id": tid_a}}
    )
    humans = [m for m in state_a2["messages"] if isinstance(m, HumanMessage)]
    ais = [m for m in state_a2["messages"] if isinstance(m, AIMessage)]
    assert len(humans) == 2 and len(ais) == 2, "多轮消息未累积"

    state_b = graph.invoke({"question": q}, {"configurable": {"thread_id": tid_b}})
    humans_b = [m for m in state_b["messages"] if isinstance(m, HumanMessage)]
    assert len(humans_b) == 1, "会话隔离失败：B 会话看到了 A 的历史"


# ---------- TC-016：离线评测全链路 ----------

def test_offline_eval_report(offline_cfg, sample_data_dir):
    collection = _build_kb(offline_cfg, sample_data_dir)
    from pathlib import Path
    dataset_path = Path(__import__("sys").modules["config"].PROJECT_ROOT) / "data" / "eval_dataset.json"
    items = load_dataset(str(dataset_path))
    report = run_eval(items, collection, offline_cfg)
    assert report.total == 10
    assert report.hit_rate >= 0.75, f"命中率未达标：{report.hit_rate:.2%}"
    assert report.refusal_accuracy == 1.0
