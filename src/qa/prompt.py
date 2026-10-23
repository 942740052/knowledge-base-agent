"""提示词构建（FR-010 带引用生成 / FR-013 追问澄清 / FR-015 查询改写）。

职责：
- format_docs：检索片段编号（[1][2][3]，FR-019 引用编号的 context 侧）
- system 引用条款：仅依据资料回答，标注引用编号（幻觉治理核心约束）
- FR-013 追问澄清 / FR-015 查询改写：第四阶段实现

多轮约定（FR-012）：历史消息由 agent 层从 checkpointer 恢复，
本模块只负责「当前轮」提示词组装（增量消息 + 首轮 system 原则）。
"""

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

SYSTEM_TEMPLATE = (
    "你是企业知识库智能问答助手。请严格遵守以下规则：\n"
    "1. 仅依据【参考资料】回答问题，不得使用资料以外的知识编造答案；\n"
    "2. 引用资料时在对应语句末尾标注编号，如 [1]、[2]；\n"
    "3. 若参考资料不足以回答问题，直接回答「知识库中无相关内容」，不得臆测；\n"
    "4. 回答使用简体中文，条理清晰，先给结论再展开。"
)


def format_docs(docs) -> str:
    """检索片段编号（FR-010 / FR-019）：逐块编号拼接。

    Args:
        docs: Document 列表（检索结果，按相关度降序）。
    Returns:
        "[1] 内容\\n[2] 内容..." 编号与 guard.number_docs 一致。
    """
    return "\n".join(f"[{i}] {doc.page_content}" for i, doc in enumerate(docs, 1))


def build_prompt(context: str, question: str,
                 memories: list[str] | None = None,
                 agent_prompt: str | None = None) -> list[BaseMessage]:
    """组装当前轮提示词（FR-010）。

    Args:
        context: format_docs 产出的编号资料块。
        question: 用户问题。
        memories: 用户已确认长期记忆（v1.7，可选）——追加到 system 条款，
            供个性化参考；与资料冲突时以资料为准（防记忆污染检索事实）。
        agent_prompt: 智能体人设/回答要求（v1.8 StageB，可选）——追加到
            system 条款，约束回答风格与范围。
    Returns:
        [SystemMessage(引用条款), HumanMessage(资料 + 问题)]；
        多轮历史由调用方在两者之间插入。
    """
    system = SYSTEM_TEMPLATE
    if memories:
        system += (
            "\n5. 用户长期记忆（供个性化口吻与上下文参考，与参考资料冲突时以资料为准）：\n"
            + "\n".join(f"- {m}" for m in memories)
        )
    if agent_prompt:
        system += f"\n6. 当前智能体设定（必须遵循）：{agent_prompt}"
    human = (
        f"【参考资料】\n{context}\n\n"
        f"【问题】\n{question}"
    )
    return [SystemMessage(content=system), HumanMessage(content=human)]
