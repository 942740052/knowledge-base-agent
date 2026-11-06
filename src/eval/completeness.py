"""必需块覆盖率（v1.22.1，FR-040 指标补充）。

现有命中率只判「expected_section 是否出现在 topK」，测不出跨节题的答案
是否完整——例如 61 号题命中 ATS 节，但同样必需的「格式规范」块完全没
进入检索结果，命中率仍记 PASS。本模块为**确实跨块**的题登记必需块，
按 (section, chunk_index) 统计其进入 topN 的比例。

口径：
- 只有登记过的题参与统计，其余题不进入分母（单块题不应被算成 0）；
- 必需块由语料取证得出（见 REQUIRED_BLOCKS 注释），不按指标结果反推；
- 覆盖率 = 命中必需块数 / 必需块总数，逐题求值后取宏平均。
"""

# 必需块登记表：question -> ((section, chunk_index), ...)
# 仅登记「答案原文确实分布在多个块」的题；未登记 = 单块题，不统计。
# v1.23.0 例外：42 号在结构化切分后由 2 块并为 1 个整块，保留登记以便
# 跨版本对照（覆盖率=1 仅表示该整块进入 TopN，不再衡量“完整性”）。
REQUIRED_BLOCKS: dict[str, tuple[tuple[str, int], ...]] = {
    # v1.23.0：代码块整块保留后七个部分合并为一个 code 块（L21-55）。
    # 保留登记以便跨版本对照；覆盖率=1 表示该整块进入 TopN。
    "简历推荐的七个部分按什么顺序排列？": (
        ("推荐结构（按顺序）", 2),
    ),
    # 冲突规则在 ATS 列表块（L98-101「避免表格、图表、页眉页脚…ATS 可能
    # 无法正确解析」），而「排版」基准（字体/字号/边距/行距）只在格式规范
    # 表块（L83-91）。v1.23.0 重建后 chunk_index 为 10 / 8。
    "简历排版和 ATS 兼容之间要注意哪些冲突？": (
        ("2.3 ATS（ applicant tracking system ）优化", 10),
        ("格式规范", 8),
    ),
    # 治理总述在「大模型幻觉」第 2 块（chunk 2）：「抑制幻觉的常用手段包括
    # RAG / 拒答 / 引用……本系统通过「检索 + 拒答 + 引用」三道防线治理幻觉」；
    # 第 1 块只讲定义与成因，不含治理方案，不能作为必需块。
    # 两条防线各自在拒答机制块（chunk 14）与引用与溯源块（chunk 12）。
    "拒答机制和引用机制分别如何治理幻觉？": (
        ("大模型幻觉", 2),
        ("拒答机制", 14),
        ("引用与溯源", 12),
    ),
    # 文件格式要求分别落在格式规范表块的「文件格式 / 文件命名」行（L89-90）
    # 与 ATS 检查清单「文件名为 PDF 格式」（L104-109）。
    "简历的格式规范和 ATS 优化对文件格式的要求一致吗？": (
        ("2.3 ATS（ applicant tracking system ）优化", 12),
        ("格式规范", 8),
    ),
}


def required_blocks(question: str) -> tuple[tuple[str, int], ...] | None:
    """取该题的必需块定义；未登记返回 None（单块题不参与覆盖率）。"""
    return REQUIRED_BLOCKS.get(question or "")


def _doc_key(doc) -> tuple[str, object]:
    meta = getattr(doc, "metadata", None) or {}
    return str(meta.get("section") or ""), meta.get("chunk_index")


def block_coverage(scored, required, top_n: int | None = None) -> dict:
    """统计必需块进入 topN 的比例。

    Args:
        scored: [(Document, score)]，按相关性降序。
        required: ((section, chunk_index), ...) 或 None。
        top_n: 只统计前 N 条；None = 全部。
    Returns:
        {"required": n, "found": k, "coverage": k/n 或 None, "missing": [..]}
        未登记（required 为空/None）时 coverage 为 None，由调用方排除出分母。
    """
    if not required:
        return {"required": 0, "found": 0, "coverage": None, "missing": []}

    band = list(scored or [])
    if top_n is not None:
        band = band[:top_n]
    present = {_doc_key(doc) for doc, _ in band}
    # chunk_index 可能因加载器不同而缺失：该 section 有索引缺失的块时，
    # 退化为按 section 匹配（无法再区分同节内的具体块）。
    sections_without_index = {key[0] for key in present if key[1] is None}

    found = 0
    missing: list[str] = []
    for section, chunk_index in required:
        if (section, chunk_index) in present or section in sections_without_index:
            found += 1
        else:
            missing.append(f"{section}#{chunk_index}")
    return {
        "required": len(required),
        "found": found,
        "coverage": found / len(required),
        "missing": missing,
    }


def usable_block_coverage(
    scored,
    required,
    threshold: float,
    ratio: float = 1.0,
    refused: bool = False,
) -> dict:
    """可用覆盖率（v1.24.0）：按真实进入上下文的片段统计必需块。

    与 `block_coverage`（候选覆盖率）的区别：先走与生产 kb 分支相同的
    `prune_low_score` 过滤，再统计必需块是否仍被保留。候选里有、过滤后
    没有的块不再算「覆盖」。

    Args:
        scored: [(Document, 分数)]，按相关性降序（hybrid_retrieve 输出）。
        required: ((section, chunk_index), ...) 或 None。
        threshold: 当前口径拒答阈值（rerank / cosine）。
        ratio: 引用过滤比例（与 config.citation_min_score_ratio 一致）。
        refused: 该题是否被判拒答。拒答路径 context=[]，可用覆盖率为 0。
    Returns:
        block_coverage 结果 + {"kept": 保留片段数, "candidates": 候选片段数}。
    """
    from guard.citation import prune_low_score

    candidates = list(scored or [])
    # 拒答题不进 kb 分支（context=[]）；过滤逻辑只对被采纳的题生效
    kept = [] if refused else prune_low_score(candidates, threshold, ratio)
    cov = block_coverage(kept, required)
    cov.update({"kept": len(kept), "candidates": len(candidates)})
    return cov


def coverage_rate(results: list[dict], key: str = "coverage") -> tuple[float, int]:
    """全部已登记题的覆盖率宏平均；返回 (覆盖率, 参与题数)。

    Args:
        results: 逐题结果。
        key: 读取哪个口径的字段（candidate_coverage / usable_coverage）。
    """
    rows = [r[key] for r in results
            if isinstance(r.get(key), dict)
            and r[key].get("coverage") is not None]
    if not rows:
        return 0.0, 0
    return sum(r["coverage"] for r in rows) / len(rows), len(rows)
