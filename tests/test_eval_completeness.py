"""必需块覆盖率单测（v1.22.1，v1.24.0 增补可用覆盖率）。"""

from langchain_core.documents import Document

from eval.completeness import (REQUIRED_BLOCKS, block_coverage, coverage_rate,
                               required_blocks, usable_block_coverage)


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
    """42 号七个部分合并为一个 code 块，进入 topK → 覆盖率 1.0。"""
    q = "简历推荐的七个部分按什么顺序排列？"
    scored = [
        (_doc("推荐结构（按顺序）", 2), 0.9),
        (_doc("格式规范", 8), 0.7),
    ]
    cov = block_coverage(scored, required_blocks(q))
    assert cov["found"] == 1 and cov["required"] == 1
    assert cov["coverage"] == 1.0
    assert cov["missing"] == []


def test_partial_coverage_reports_missing_block():
    """61 号缺「格式规范」→ 0.5，且 missing 指出具体块。"""
    q = "简历排版和 ATS 兼容之间要注意哪些冲突？"
    scored = [(_doc("2.3 ATS（ applicant tracking system ）优化", 10), 0.16)]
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
    ]
    assert block_coverage(scored, required_blocks(q), top_n=4)["coverage"] == 0.0
    assert block_coverage(scored, required_blocks(q), top_n=6)["coverage"] == 1.0


def test_missing_chunk_index_falls_back_to_section():
    """chunk_index 缺失时按 section 命中，避免加载器差异导致误判。"""
    q = "简历推荐的七个部分按什么顺序排列？"
    scored = [(_doc("推荐结构（按顺序）"), 0.9)]
    cov = block_coverage(scored, required_blocks(q))
    assert cov["found"] == 1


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


# ---- v1.24.0 可用覆盖率（过滤后真实进入上下文） -------------------------

def _req(*pairs):
    return tuple(pairs)


def test_usable_coverage_filters_below_threshold():
    """候选 1.0、可用 0.5：低于引用下限的必需块不算真正进入上下文。"""
    q = _req(("A", 1), ("B", 2))
    scored = [(_doc("A", 1), 0.80), (_doc("B", 2), 0.10)]
    assert block_coverage(scored, q)["coverage"] == 1.0
    usable = usable_block_coverage(scored, q, threshold=0.39, ratio=1.0)
    assert usable["coverage"] == 0.5
    assert usable["found"] == 1
    assert usable["kept"] == 1 and usable["candidates"] == 2
    assert any("B#2" in item for item in usable["missing"])


def test_usable_coverage_refused_question_is_zero():
    """被拒答题 context=[]：即使候选里含必需块，可用覆盖率也必须为 0。"""
    q = _req(("A", 1))
    scored = [(_doc("A", 1), 0.90)]
    usable = usable_block_coverage(
        scored, q, threshold=0.39, ratio=1.0, refused=True)
    assert usable["coverage"] == 0.0
    assert usable["kept"] == 0 and usable["candidates"] == 1
    assert usable["missing"] == ["A#1"]


def test_usable_coverage_zero_citation_question():
    """检索恒空 / 零引用：kept=0，可用覆盖率为 0，不抛异常。"""
    usable = usable_block_coverage([], _req(("A", 1)), threshold=0.39)
    assert usable["coverage"] == 0.0
    assert usable["kept"] == 0 and usable["candidates"] == 0


def test_usable_coverage_unregistered_excluded_from_denominator():
    """未登记题两口径均为 None，不计入分母。"""
    assert required_blocks("RAG 的中文全称是什么？") is None
    scored = [(_doc("RAG 检索增强生成", 2), 0.9)]
    cand = block_coverage(scored, required_blocks("RAG 的中文全称是什么？"))
    usable = usable_block_coverage(
        scored, required_blocks("RAG 的中文全称是什么？"), threshold=0.39)
    assert cand["coverage"] is None and usable["coverage"] is None
    rate, n = coverage_rate([{"usable_coverage": usable}], key="usable_coverage")
    assert (rate, n) == (0.0, 0)


def test_usable_coverage_duplicate_parent_child_counts_once():
    """父子块重复：同一 (section, chunk_index) 出现多次只计一次，不抬高分母。"""
    q = _req(("A", 1))
    # 同一子块被重复展开（父子块同内容）后仍只算一个必需块
    scored = [
        (_doc("A", 1), 0.90),
        (_doc("A", 1), 0.90),
        (_doc("A", 1), 0.89),
    ]
    usable = usable_block_coverage(scored, q, threshold=0.39)
    assert usable["found"] == 1 and usable["required"] == 1
    assert usable["coverage"] == 1.0


def test_usable_coverage_ratio_zero_disables_filter():
    """ratio<=0 关闭过滤（与 prune_low_score 语义一致）。"""
    q = _req(("A", 1), ("B", 2))
    scored = [(_doc("A", 1), 0.80), (_doc("B", 2), 0.10)]
    usable = usable_block_coverage(scored, q, threshold=0.39, ratio=0.0)
    assert usable["coverage"] == 1.0 and usable["kept"] == 2


def test_coverage_rate_reads_selected_key():
    """两个口径各自聚合，互不串值。"""
    results = [
        {"candidate_coverage": {"coverage": 1.0},
         "usable_coverage": {"coverage": 0.5}},
        {"candidate_coverage": {"coverage": 0.5},
         "usable_coverage": {"coverage": 0.0}},
    ]
    assert coverage_rate(results, key="candidate_coverage") == (0.75, 2)
    assert coverage_rate(results, key="usable_coverage") == (0.25, 2)
