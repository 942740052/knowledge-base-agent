"""评测指标（FR-040 检索效果评测，第三阶段落实基础件）。

职责（第三阶段范围）：
- run_eval：逐题走「检索 → 拒答判定」链路，产出命中率 / 拒答正确率报告
  —— 离线自检（FR-038 / TC-016）与在线评测（TC 用例 §2）共用同一实现
- FR-041 幻觉治理对比 / FR-042 网格调优：第四阶段实现

指标口径（测试用例说明书 §2）：
- 命中率 = 正向题命中数 / 8，目标 ≥ 0.75；命中 = topK 片段的 section
  集合包含 expected_section，且该题未被拒答
- 拒答正确率 = 拒答题中正确触发拒答的比例（2 题）
"""

from dataclasses import dataclass, field

from eval.dataset import EvalItem
from guard.refuse import distance_to_similarity, should_refuse
from retrieval.retriever import search_with_score


@dataclass
class EvalReport:
    """评测报告（FR-040）。"""

    hit_rate: float = 0.0                 # 正向题命中率
    refusal_accuracy: float = 0.0         # 拒答题正确率
    total: int = 0                        # 总题数
    details: list = field(default_factory=list)  # 逐题明细

    def summary(self) -> str:
        return (
            f"评测报告：共 {self.total} 题 | "
            f"正向命中率 {self.hit_rate:.2%}（目标 ≥ 75%） | "
            f"拒答正确率 {self.refusal_accuracy:.2%}"
        )


def _judge(item: EvalItem, collection, config) -> dict:
    """单题走完整判定链路：检索 → 分数换算 → 拒答判定 → 命中核对。"""
    scored = search_with_score(item.question, collection, config.top_k)
    max_sim = max((distance_to_similarity(d) for _, d in scored), default=0.0)
    refused = should_refuse(max_sim, config.effective_refuse_threshold)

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
        "max_similarity": round(max_sim, 4),
        "refused": refused,
        "passed": ok,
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
    """逐题评测并汇总（FR-040）：加载链路后的唯一评测入口。"""
    results = [_judge(item, collection, config) for item in items]
    return EvalReport(
        hit_rate=hit_rate(items, results),
        refusal_accuracy=refusal_accuracy(items, results),
        total=len(items),
        details=results,
    )


def print_report(report: EvalReport) -> None:
    """命中率报告输出（FR-040 验收：输出命中率报告）。"""
    print(report.summary())
    print("-" * 72)
    for d in report.details:
        tag = "拒答题" if d["expect_refusal"] else f"正向题（预期：{d['expected_section']}）"
        mark = "PASS" if d["passed"] else "FAIL"
        print(
            f"[{mark}] {tag} | 最高相似度 {d['max_similarity']:.4f} | "
            f"{'已拒答' if d['refused'] else '未拒答'} | {d['question']}"
        )
