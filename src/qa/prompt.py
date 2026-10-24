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

# 附件来源标记（v1.9.8）：附件伪文档的 metadata.section 与资料编号、
# 引用明细、提示词条款共用此常量，杜绝第二份字面量漂移
ATTACHMENT_SECTION = "用户附件"


def format_docs(docs) -> str:
    """检索片段编号（FR-010 / FR-019）：逐块编号拼接。

    Args:
        docs: Document 列表（检索结果，按相关度降序；可含附件伪文档）。
    Returns:
        "[1] 内容\\n[2] 内容..." 编号与 guard.number_docs 一致；
        附件片段（section == ATTACHMENT_SECTION）加「（用户附件）」
        前缀——与知识库切片共用编号体系，但来源可辨（v1.9.8：修复
        模型答对附件内容却声明「并非来自附件」的口径混淆）。
    """
    lines = []
    for i, doc in enumerate(docs, 1):
        mark = (f"（{ATTACHMENT_SECTION}）"
                if doc.metadata.get("section") == ATTACHMENT_SECTION else "")
        lines.append(f"[{i}] {mark}{doc.page_content}")
    return "\n".join(lines)


def build_prompt(context: str, question: str,
                 memories: list[str] | None = None,
                 agent_prompt: str | None = None,
                 has_attachment: bool = False) -> list[BaseMessage]:
    """组装当前轮提示词（FR-010）。

    Args:
        context: format_docs 产出的编号资料块。
        question: 用户问题。
        memories: 用户已确认长期记忆（v1.7，可选）——追加到 system 条款，
            供个性化参考；与资料冲突时以资料为准（防记忆污染检索事实）。
        agent_prompt: 智能体人设/回答要求（v1.8 StageB，可选）——追加到
            system 条款，约束回答风格与范围。
        has_attachment: 资料中含附件片段（v1.9.8）——追加来源辨析条款，
            让模型正确声明「该内容来自用户上传的附件」而非否认附件。
    Returns:
        [SystemMessage(引用条款), HumanMessage(资料 + 问题)]；
        多轮历史由调用方在两者之间插入。
    """
    system = SYSTEM_TEMPLATE
    # 附加条款从第 5 条起连续编号（不写死序号，插入顺序即编号顺序）
    extras: list[str] = []
    if has_attachment:
        extras.append(
            "资料中带「（用户附件）」标记的内容来自用户随消息上传的附件，"
            "不属于企业知识库收录资料；引用该内容时同样标注编号，"
            "但应说明这部分内容来自用户上传的附件，而不是知识库文档。"
        )
    if memories:
        extras.append(
            "用户长期记忆（供个性化口吻与上下文参考，与参考资料冲突时以资料为准）：\n"
            + "\n".join(f"- {m}" for m in memories)
        )
    if agent_prompt:
        extras.append(f"当前智能体设定（必须遵循）：{agent_prompt}")
    if extras:
        system += "\n" + "\n".join(
            f"{no}. {text}" for no, text in enumerate(extras, 5)
        )
    human = (
        f"【参考资料】\n{context}\n\n"
        f"【问题】\n{question}"
    )
    return [SystemMessage(content=system), HumanMessage(content=human)]
