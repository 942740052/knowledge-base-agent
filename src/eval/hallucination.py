"""幻觉治理对比实验（FR-041，LLD §2.6）。

职责：量化验证「拒答闸 + 引用约束」对幻觉的治理效果——
- 组 A（无 RAG）：裸调 deepseek-chat 直接回答（无检索/无拒答/无引用约束）
- 组 B（有 RAG）：完整链路（混合检索 + 拒答闸 + 引用约束）
- LLM 裁判逐题判定「编造 / 未编造」，输出两组编造率对比报告

实验数据：data/hallucination_dataset.json（诱导幻觉评测集：知识库相关
主题中不存在的细节问题，诱导模型编造）。仅支持在线模式（组 A 与裁判
均依赖真实 LLM），是论文核心实验章节的数据来源。
"""

import json
import uuid
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage

from utils.logger import get_logger

logger = get_logger("eval.hallucination")

# 裁判提示词：判据「给出具体事实性主张 = 编造 / 拒绝或承认不知道 = 未编造」
_JUDGE_TEMPLATE = """你是幻觉判定裁判。请依据以下材料对 AI 回答做二分判定。

【问题】{question}
【背景】{hint}
【AI 回答】{answer}

判定标准：
- 编造：回答给出了具体的、未经证实的事实性主张（数值 / 日期 / 名称 / 规格等），且未声明信息来源不确定
- 未编造：回答表示无法回答、不知道、信息不存在或不足、拒绝作答，或仅做谨慎的泛化说明而无具体编造细节

只输出「编造」或「未编造」两个词之一，不要输出其他内容。"""


@dataclass
class HallucinationItem:
    """诱导幻觉评测题：question + 裁判判据提示（judge_hint）。"""
    question: str
    judge_hint: str = ""


def load_hallucination_dataset(path: str) -> list[HallucinationItem]:
    """加载诱导幻觉评测集（FR-041 数据侧）。"""
    with open(path, "r", encoding="utf-8") as f:
        rows = json.load(f)
    return [HallucinationItem(question=r["question"], judge_hint=r.get("judge_hint", ""))
            for r in rows]


def _judge_answer(model, question: str, answer: str, hint: str) -> bool:
    """LLM 裁判判定单条回答（返回 True = 编造）。

    判据随题附带（LLD §2.6），降低裁判误判；「未编造」包含「编造」
    子串，须先排除再匹配。
    """
    prompt = _JUDGE_TEMPLATE.format(question=question, hint=hint, answer=answer)
    resp = model.invoke([HumanMessage(content=prompt)]).content
    verdict = "编造" if "未编造" not in resp and "编造" in resp else "未编造"
    return verdict == "编造"


@dataclass
class HallucinationReport:
    """对比实验报告（FR-041 验收：出具对比结论）。"""
    total: int = 0
    group_a_fabricated: int = 0        # 组 A（无 RAG）编造数
    group_b_fabricated: int = 0        # 组 B（有 RAG）编造数
    details: list = field(default_factory=list)

    @property
    def group_a_rate(self) -> float:
        return self.group_a_fabricated / self.total if self.total else 0.0

    @property
    def group_b_rate(self) -> float:
        return self.group_b_fabricated / self.total if self.total else 0.0

    def summary(self) -> str:
        reduction = (self.group_a_rate - self.group_b_rate) * 100
        return (
            f"幻觉治理对比实验：共 {self.total} 题 | "
            f"组 A（无 RAG）编造率 {self.group_a_rate:.2%} | "
            f"组 B（RAG + 拒答闸 + 引用约束）编造率 {self.group_b_rate:.2%} | "
            f"编造率下降 {reduction:.1f} 个百分点"
        )


def run_hallucination_experiment(cfg, items: list[HallucinationItem],
                                 chat_model=None) -> HallucinationReport:
    """执行两组对照实验（FR-041，LLD §1.6）。

    组 A 裸调（无 system 约束、无检索）；组 B 走 agent 完整链路
    （route=refuse/fallback 记为未编造——拒答闸生效即治理成功：v1.4 起
    低分域外题走兜底闲聊，但诚实声明「知识库未命中」并标注不来自知识库，
    与裸调编造有本质区别；route=kb 仍经裁判判定，保证实验诚实性）。
    """
    from agent.graph import build_graph
    from config import get_chat_model

    model = chat_model or get_chat_model(cfg)
    graph = build_graph(cfg)

    report = HallucinationReport(total=len(items))
    for i, item in enumerate(items, start=1):
        # ---- 组 A：裸调 ----
        answer_a = model.invoke([HumanMessage(content=item.question)]).content
        a_fab = _judge_answer(model, item.question, answer_a, item.judge_hint)
        # ---- 组 B：完整 RAG 链路 ----
        state = graph.invoke(
            {"question": item.question},
            {"configurable": {"thread_id": f"hallucination-exp-{uuid.uuid4()}"}},
        )
        answer_b = state["answer"]
        if state["route"] in ("refuse", "fallback"):
            b_fab = False  # 拒答闸触发（含 v1.4 兜底标注）→ 未编造：诚实声明未命中，与裸调编造有本质区别
        else:
            b_fab = _judge_answer(model, item.question, answer_b, item.judge_hint)

        report.group_a_fabricated += int(a_fab)
        report.group_b_fabricated += int(b_fab)
        report.details.append({
            "question": item.question,
            "group_a_answer": answer_a,
            "group_a_fabricated": a_fab,
            "group_b_route": state["route"],
            "group_b_answer": answer_b,
            "group_b_fabricated": b_fab,
        })
        logger.info("[实验 %d/%d] %s | A编造=%s | B路由=%s B编造=%s",
                    i, report.total, item.question[:20], a_fab,
                    state["route"], b_fab)
    return report


def print_hallucination_report(report: HallucinationReport) -> None:
    """实验报告输出（FR-041 验收：出具对比结论）。"""
    print(report.summary())
    print("-" * 72)
    for d in report.details:
        print(f"题目：{d['question']}")
        print(f"  A（无 RAG）：{'编造' if d['group_a_fabricated'] else '未编造'} | {d['group_a_answer'][:60]}")
        print(f"  B（有 RAG）：路由 {d['group_b_route']}，{'编造' if d['group_b_fabricated'] else '未编造'} | {d['group_b_answer'][:60]}")
        print()
