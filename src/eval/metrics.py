"""评测指标（FR-040 检索效果评测 / FR-041 幻觉治理对比）。

职责：
- run_eval：逐题走「检索 → 拒答判定」链路，产出命中率 / 拒答正确率报告
  —— 检索经 hybrid_retrieve 统一入口（FR-016/017，v0.4.0）：与 chat 链路
  同口径（hybrid 模式 rerank 分数 / 降级 cosine 相似度），评测即真实行为
- hallucination：见 eval/hallucination.py（FR-041，v0.4.0）
- FR-042 网格调优：第四阶段后续迭代

指标口径（测试用例说明书 §2）：
- 命中率 = 正向题命中数 / 8，目标 ≥ 0.75；命中 = topK 片段的 section
  集合包含 expected_section，且该题未被拒答
- 拒答正确率 = 拒答题中正确触发拒答的比例（2 题）
"""

from dataclasses import dataclass, field

from eval.completeness import block_coverage, coverage_rate, required_blocks
from eval.dataset import EvalItem
from guard.refuse import should_refuse
from retrieval.hybrid import build_hybrid_ctx, hybrid_retrieve


@dataclass
class EvalReport:
    """评测报告（FR-040）。"""

    hit_rate: float = 0.0                 # 正向题命中率
    refusal_accuracy: float = 0.0         # 拒答题正确率
    total: int = 0                        # 总题数
    details: list = field(default_factory=list)  # 逐题明细
    coverage: float = 0.0                 # 必需块覆盖率（v1.22.1，仅登记题）
    coverage_items: int = 0               # 参与覆盖率统计的题数

    def summary(self) -> str:
        base = (
            f"评测报告：共 {self.total} 题 | "
            f"正向命中率 {self.hit_rate:.2%}（目标 ≥ 75%） | "
            f"拒答正确率 {self.refusal_accuracy:.2%}"
        )
        if self.coverage_items:
            base += (
                f" | 必需块覆盖率 {self.coverage:.2%}"
                f"（{self.coverage_items} 题，单块题不计）"
            )
        return base


def _judge(item: EvalItem, collection, config, hybrid_ctx) -> dict:
    """单题走完整判定链路：混合检索 → 口径阈值 → 拒答判定 → 命中核对。"""
    scored, metric = hybrid_retrieve(
        item.question, collection, config, *hybrid_ctx
    )
    max_score = max((s for _, s in scored), default=0.0)
    if metric == "rerank":
        threshold = config.rerank_refuse_threshold
    else:
        threshold = config.effective_refuse_threshold
    refused = should_refuse(max_score, threshold)

    if item.expect_refusal:
        ok = refused  # 拒答题：系统拒答 = 正确
    else:
        # 正向题：未拒答 且 topK 的 section 集合含预期节标题
        hit_section = any(
            doc.metadata.get("section") == item.expected_section for doc, _ in scored
        )
        ok = (not refused) and hit_section

    return {
        "question": item.question,
        "expect_refusal": item.expect_refusal,
        "expected_section": item.expected_section,
        "metric": metric,                     # 分数口径：rerank / cosine（LLD §2.5）
        "max_score": round(max_score, 4),     # 口径内最高分（越大越相关）
        "refused": refused,
        "passed": ok,
        # v1.22.1：只有登记过的跨块题才有 coverage，单块题为 None
        "coverage": block_coverage(scored, required_blocks(item.question)),
    }


def hit_rate(items: list[EvalItem], results: list[dict]) -> float:
    """命中率 = 正向题命中数 / 正向题数。"""
    positives = [r for r, it in zip(results, items) if not it.expect_refusal]
    if not positives:
        return 0.0
    return sum(1 for r in positives if r["passed"]) / len(positives)


def refusal_accuracy(items: list[EvalItem], results: list[dict]) -> float:
    """拒答正确率 = 拒答题正确拒答比例。"""
    negatives = [r for r, it in zip(results, items) if it.expect_refusal]
    if not negatives:
        return 0.0
    return sum(1 for r in negatives if r["passed"]) / len(negatives)


def run_eval(items: list[EvalItem], collection, config) -> EvalReport:
    """逐题评测并汇总（FR-040）：加载链路后的唯一评测入口。

    hybrid 模式下 BM25 语料 + 索引只构建一次（build_hybrid_ctx），
    全部题共享；评测口径与 chat 链路完全一致。
    """
    hybrid_ctx = build_hybrid_ctx(collection, config)
    results = [_judge(item, collection, config, hybrid_ctx) for item in items]
    cov, cov_items = coverage_rate(results)
    return EvalReport(
        hit_rate=hit_rate(items, results),
        refusal_accuracy=refusal_accuracy(items, results),
        total=len(items),
        details=results,
        coverage=cov,
        coverage_items=cov_items,
    )


def print_report(report: EvalReport) -> None:
    """命中率报告输出（FR-040 验收：输出命中率报告）。"""
    print(report.summary())
    print("-" * 72)
    for d in report.details:
        tag = "拒答题" if d["expect_refusal"] else f"正向题（预期：{d['expected_section']}）"
        mark = "PASS" if d["passed"] else "FAIL"
        cov = d.get("coverage") or {}
        cov_note = (
            f" | 必需块 {cov.get('found')}/{cov.get('required')}"
            if cov.get("coverage") is not None else ""
        )
        print(
            f"[{mark}] {tag} | 口径 {d['metric']} 最高分 {d['max_score']:.4f} | "
            f"{'已拒答' if d['refused'] else '未拒答'}{cov_note} | {d['question']}"
        )
