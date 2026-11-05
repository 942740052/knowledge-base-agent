"""必需块覆盖率单测（v1.22.1）。"""

from langchain_core.documents import Document

from eval.completeness import (REQUIRED_BLOCKS, block_coverage, coverage_rate,
                               required_blocks)


def _doc(section: str, chunk_index=None) -> Document:
    meta = {"section": section}
    if chunk_index is not None:
        meta["chunk_index"] = chunk_index
    return Document(page_content="x", metadata=meta)


def test_unregistered_question_returns_none():
    """单块题未登记 → 不参与覆盖率，避免被算成 0。"""
    assert required_blocks("RAG 的中文全称是什么？") is None
    cov = block_coverage([(_doc("RAG 检索增强生成", 2), 0.9)],
                         required_blocks("RAG 的中文全称是什么？"))
    assert cov["coverage"] is None
    assert cov["required"] == 0


def test_all_required_blocks_found():
    """42 号两块都进 topK → 覆盖率 1.0。"""
    q = "简历推荐的七个部分按什么顺序排列？"
    scored = [
        (_doc("推荐结构（按顺序）", 2), 0.9),
        (_doc("推荐结构（按顺序）", 3), 0.8),
        (_doc("格式规范", 6), 0.7),
    ]
    cov = block_coverage(scored, required_blocks(q))
    assert cov["found"] == 2 and cov["required"] == 2
    assert cov["coverage"] == 1.0
    assert cov["missing"] == []


def test_partial_coverage_reports_missing_block():
    """61 号缺「格式规范」→ 0.5，且 missing 指出具体块。"""
    q = "简历排版和 ATS 兼容之间要注意哪些冲突？"
    scored = [(_doc("2.3 ATS（ applicant tracking system ）优化", 7), 0.16)]
    cov = block_coverage(scored, required_blocks(q))
    assert cov["coverage"] == 0.5
    assert any("格式规范" in item for item in cov["missing"])


def test_top_n_truncates():
    """必需块排在 top_n 之外 → 不计入。"""
    q = "简历推荐的七个部分按什么顺序排列？"
    scored = [
        (_doc("其他", 1), 0.9),
        (_doc("其他", 2), 0.8),
        (_doc("其他", 3), 0.7),
        (_doc("其他", 4), 0.6),
        (_doc("推荐结构（按顺序）", 2), 0.5),
        (_doc("推荐结构（按顺序）", 3), 0.4),
    ]
    assert block_coverage(scored, required_blocks(q), top_n=4)["coverage"] == 0.0
    assert block_coverage(scored, required_blocks(q), top_n=6)["coverage"] == 1.0


def test_missing_chunk_index_falls_back_to_section():
    """chunk_index 缺失时按 section 命中，避免加载器差异导致误判。"""
    q = "简历推荐的七个部分按什么顺序排列？"
    scored = [(_doc("推荐结构（按顺序）"), 0.9)]
    cov = block_coverage(scored, required_blocks(q))
    assert cov["found"] == 2


def test_coverage_rate_macro_average_and_exclusion():
    """宏平均：只统计已登记题；空集合返回 (0.0, 0)。"""
    results = [
        {"coverage": {"coverage": 1.0}},
        {"coverage": {"coverage": 0.5}},
        {"coverage": {"coverage": None}},
    ]
    rate, n = coverage_rate(results)
    assert n == 2
    assert abs(rate - 0.75) < 1e-9
    assert coverage_rate([{"coverage": {"coverage": None}}]) == (0.0, 0)


def test_registry_matches_real_questions():
    """登记表只允许出现在 v2 题集里，防止题面漂移后静默失效。"""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "data" / "eval_dataset_v2.json"
    questions = {row["question"] for row in json.loads(path.read_text(encoding="utf-8"))}
    assert set(REQUIRED_BLOCKS) <= questions, "必需块登记表的题面与 v2 题集不一致"
