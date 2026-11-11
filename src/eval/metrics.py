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

import time
import uuid
from dataclasses import dataclass, field

from eval.completeness import (block_coverage, coverage_rate, required_blocks,
                               usable_block_coverage)
from eval.dataset import EvalItem
from guard.refuse import should_refuse_multi
from obs import timing as obs_timing
from qa.answerability import is_high_confidence_answerable, judge_answerability
from qa.query_expand import expand_and_retrieve
from retrieval.hybrid import build_hybrid_ctx, hybrid_retrieve


@dataclass
class EvalReport:
    """评测报告（FR-040）。"""

    hit_rate: float = 0.0                 # 正向题命中率（宽松判据，仅比对 section）
    strict_hit_rate: float = 0.0          # 正向题严格命中率（v1.42.0：source + section 双命中）
    strict_items: int = 0                 # 参与严格判据统计的正向题数（题集无 source 标注的不计）
    refusal_accuracy: float = 0.0         # 拒答题正确率
    total: int = 0                        # 总题数
    details: list = field(default_factory=list)  # 逐题明细
    coverage: float = 0.0                 # 候选覆盖率（旧口径，v1.22.1，仅登记题）
    coverage_items: int = 0               # 参与候选覆盖率统计的题数
    usable_coverage: float = 0.0          # 可用覆盖率（v1.24.0，过滤后真实进入上下文）
    usable_coverage_items: int = 0        # 参与可用覆盖率统计的题数

    def summary(self) -> str:
        base = (
            f"评测报告：共 {self.total} 题 | "
            f"正向命中率 {self.hit_rate:.2%}（宽松判据，仅比对 section；目标 ≥ 75%） | "
            f"拒答正确率 {self.refusal_accuracy:.2%}"
        )
        if self.strict_items:
            base += (
                f" | 正向严格命中率 {self.strict_hit_rate:.2%}"
                f"（source + section 双命中，{self.strict_items} 题）"
            )
        if self.coverage_items:
            base += (
                f" | 候选覆盖率（旧口径: topN 是否含必需块）{self.coverage:.2%}"
                f"（{self.coverage_items} 题，单块题不计）"
            )
        if self.usable_coverage_items:
            base += (
                f" | 可用覆盖率（过滤后真实进入上下文）{self.usable_coverage:.2%}"
                f"（{self.usable_coverage_items} 题）"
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
    # v1.24.0：多信号合议（基础阈值 + 近域能力维度未收录），与 chat 链路同口径
    refused, refuse_signal = should_refuse_multi(
        item.question, scored, threshold, config)
    # v1.26.0（FR-048）：与 chat 链路同口径的查询改写兜底——仅当基础检索判定
    # 拒答时，用「文档式问法」再检索一次；改写结果跨阈才替换判定依据。
    # 评测仍以同一套 retrieval + 拒答口径为准，不引入独立打分逻辑。
    if refused and config.query_expand_enabled:
        _t_exp = time.perf_counter()
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.count("expand")
        try:
            hit_x = expand_and_retrieve(
                item.question,
                lambda q: hybrid_retrieve(q, collection, config, *hybrid_ctx),
                config,
            )
            if hit_x:
                _, scored_x, metric_x = hit_x
                thr_x = (config.rerank_refuse_threshold if metric_x == "rerank"
                         else config.effective_refuse_threshold)
                refused_x, signal_x = should_refuse_multi(
                    item.question, scored_x, thr_x, config)
                if not refused_x:
                    scored, metric, threshold = scored_x, metric_x, thr_x
                    refused, refuse_signal = False, signal_x
                    max_score = max((s for _, s in scored), default=0.0)
        except Exception:  # noqa: BLE001 —— 增强路径失败按基础检索判定
            pass
        finally:
            if _tr is not None:
                _tr.add("expand", (time.perf_counter() - _t_exp) * 1000)

    # v1.27.0（FR-050）：与 chat 链路同口径的可答性判定——只对「未拒答、
    # 准备作答」的题执行（即 V-01/clarify/合议/改写都已完成）；判为不可答
    # 按拒答计。离线/超时/异常/解析失败 → None，维持原判定（降级不拒）。
    judge_verdict = None
    if not refused:
        _t_ans = time.perf_counter()
        # v1.32.0（TTFT 优化 1）：与 chat 链路同口径——高置信 B 类题跳过判定调用。
        # 评测的意义是「即真实行为」，故这里必须同步跳过，否则基线测不到该改动
        # 对拒答正确率的影响（L/H 硬负例正是风险评估的关键样本）。
        if not is_high_confidence_answerable(item.question, scored, config):
            verdict = judge_answerability(item.question, scored, config)
            judge_verdict = verdict
            if verdict is not None and not verdict.get("answerable"):
                refused = True
                refuse_signal = {
                    "by": "answerability",
                    "missing": verdict.get("missing", ""),
                    "judge_ms": verdict.get("latency_ms", 0),
                }
        _tr = obs_timing.current()
        if _tr is not None:
            _tr.add("answerability", (time.perf_counter() - _t_ans) * 1000)

    # v1.42.0 严格判据（并列指标，不替换宽松判据 passed）：宽松判据只比对 section
    # 名，跨文档同节名会假通过；严格判据要求 topK 里同时命中 item.source 与
    # expected_section。题集未标注 source 的正向题记为 None（不可判定）。
    strict_hit = None       # topK 是否含「本 source 同节」块
    strict_passed = None    # 严格判据是否通过（未拒答 且 strict_hit）
    if item.expect_refusal:
        ok = refused  # 拒答题：系统拒答 = 正确
        strict_passed = ok  # 拒答题无文档命中概念，严格判据与宽松判据一致
    else:
        # 正向题：未拒答 且 topK 的 section 集合含预期节标题
        hit_section = any(
            doc.metadata.get("section") == item.expected_section for doc, _ in scored
        )
        ok = (not refused) and hit_section
        if item.source:
            strict_hit = any(
                doc.metadata.get("source") == item.source
                and doc.metadata.get("section") == item.expected_section
                for doc, _ in scored
            )
            strict_passed = (not refused) and strict_hit

    required = required_blocks(item.question)
    return {
        "question": item.question,
        "expect_refusal": item.expect_refusal,
        "expected_section": item.expected_section,
        "metric": metric,                     # 分数口径：rerank / cosine（LLD §2.5）
        "max_score": round(max_score, 4),     # 口径内最高分（越大越相关）
        "refused": refused,
        "refuse_signal": refuse_signal,   # v1.24.0 多信号审计：by=score/scope_miss/none…
        "passed": ok,
        # v1.42.0 严格判据（并列指标）：None = 题集无 source 标注 / 拒答题不适用
        "strict_hit": strict_hit,
        "strict_passed": strict_passed,
        # v1.22.1 候选覆盖率：检索 topN 里是否含必需块（召回视角）
        "candidate_coverage": block_coverage(scored, required),
        # v1.24.0 可用覆盖率：prune_low_score 后是否仍含必需块（真实上下文）
        "usable_coverage": usable_block_coverage(
            scored, required, threshold, config.citation_min_score_ratio,
            refused=refused,
        ),
        # v1.27.0 可答性判定审计：None = 未执行/降级（按不拒处理）
        "answerability": judge_verdict,
    }


def hit_rate(items: list[EvalItem], results: list[dict]) -> float:
    """命中率 = 正向题命中数 / 正向题数。"""
    positives = [r for r, it in zip(results, items) if not it.expect_refusal]
    if not positives:
        return 0.0
    return sum(1 for r in positives if r["passed"]) / len(positives)


def strict_hit_rate(items: list[EvalItem],
                    results: list[dict]) -> tuple[float, int]:
    """严格命中率 = source + section 双命中的正向题 / 可判定正向题数。

    v1.42.0 并列指标：题集未标注 source、或该题未执行严格判定（拒答题）时
    不计入分母，避免用 0 分冒充「严格未命中」。返回 (命中率, 参与题数)。
    """
    pairs = [
        (r, it) for r, it in zip(results, items)
        if not it.expect_refusal and r.get("strict_passed") is not None
    ]
    if not pairs:
        return 0.0, 0
    return sum(1 for r, _ in pairs if r["strict_passed"]) / len(pairs), len(pairs)


def refusal_accuracy(items: list[EvalItem], results: list[dict]) -> float:
    """拒答正确率 = 拒答题正确拒答比例。"""
    negatives = [r for r, it in zip(results, items) if it.expect_refusal]
    if not negatives:
        return 0.0
    return sum(1 for r in negatives if r["passed"]) / len(negatives)


def run_eval(items: list[EvalItem], collection, config,
             progress_cb=None) -> EvalReport:
    """逐题评测并汇总（FR-040）：加载链路后的唯一评测入口。

    hybrid 模式下 BM25 语料 + 索引只构建一次（build_hybrid_ctx），
    全部题共享；评测口径与 chat 链路完全一致。
    progress_cb（v1.28.0）：可选进度回调 (completed, total)，仅供异步任务
    回报进度，不影响评测结果。
    """
    hybrid_ctx = build_hybrid_ctx(collection, config)
    # v1.28.0：逐题分段计时（与 chat 链路同一套埋点口径），落 timing.jsonl
    results: list[dict] = []
    total = len(items)
    for idx, item in enumerate(items):
        trace = obs_timing.start_trace(
            request_id=f"eval:{idx:03d}:{uuid.uuid4().hex[:6]}",
            question=item.question, kind="eval", config=config)
        result = None
        try:
            result = _judge(item, collection, config, hybrid_ctx)
        finally:
            obs_timing.finish(
                trace,
                route=None if result is None else (
                    "refuse" if result.get("refused") else "kb"),
                config=config)
        results.append(result)
        if progress_cb is not None:
            progress_cb(len(results), total)
    cand, cand_items = coverage_rate(results, key="candidate_coverage")
    usable, usable_items = coverage_rate(results, key="usable_coverage")
    strict, strict_items = strict_hit_rate(items, results)
    return EvalReport(
        hit_rate=hit_rate(items, results),
        strict_hit_rate=strict,
        strict_items=strict_items,
        refusal_accuracy=refusal_accuracy(items, results),
        total=len(items),
        details=results,
        coverage=cand,
        coverage_items=cand_items,
        usable_coverage=usable,
        usable_coverage_items=usable_items,
    )


def print_report(report: EvalReport) -> None:
    """命中率报告输出（FR-040 验收：输出命中率报告）。

    v1.42.0：每行并列两个口径——宽松判据（仅 section，历史可比）/ 严格判据
    （source + section 双命中）；文末单列两口径不一致的题。
    """
    print(report.summary())
    print("-" * 72)
    for d in report.details:
        tag = "拒答题" if d["expect_refusal"] else f"正向题（预期：{d['expected_section']}）"
        mark = "PASS" if d["passed"] else "FAIL"
        sp = d.get("strict_passed")
        strict_mark = "NA" if sp is None else ("PASS" if sp else "FAIL")
        cand = d.get("candidate_coverage") or {}
        usable = d.get("usable_coverage") or {}
        cov_note = ""
        if cand.get("required"):
            cov_note = (
                f" | 候选必需块 {cand.get('found')}/{cand.get('required')}"
                f" | 可用必需块 {usable.get('found')}/{usable.get('required')}"
                f"（保留 {usable.get('kept')}/{usable.get('candidates')}）"
            )
        print(
            f"[宽松判据 {mark} | 严格判据 {strict_mark}] {tag} | "
            f"口径 {d['metric']} 最高分 {d['max_score']:.4f} | "
            f"{'已拒答' if d['refused'] else '未拒答'}{cov_note} | {d['question']}"
        )
    # v1.42.0：两口径不一致的题单列（便于逐题解释差异来源）
    false_pass = [d for d in report.details
                  if d["passed"] and d.get("strict_passed") is False]
    false_fail = [d for d in report.details
                  if not d["passed"] and d.get("strict_hit") is True]
    print("-" * 72)
    print(f"口径不一致：宽松判据过/严格判据挂 {len(false_pass)} 道 | 宽松判据挂/严格判据中 {len(false_fail)} 道")
    for d in false_pass:
        print(f"  [宽松判据过/严格判据挂] {d['question']} | 期望节 {d['expected_section']}")
    for d in false_fail:
        print(f"  [宽松判据挂/严格判据中] {d['question']} | 期望节 {d['expected_section']}"
              f" | 拒答={d['refused']} | {d.get('refuse_signal')}")
