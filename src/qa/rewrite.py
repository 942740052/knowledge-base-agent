"""查询改写（FR-015）：多轮指代消解，产出独立完整的检索问题。

设计依据：详细设计说明书 §2.7。

策略（LLD §1.3 rewrite.py）：
- 首轮（history 为空）或离线模式 → 原样透传（零 LLM 开销，离线可测）；
- 在线多轮 → LLM 提示词改写（非流式，只输出问题本身）；
- LLM 异常 → 降级返回原问题（FR-026 精神：辅助链路失败不影响主流程）。

改写结果仅供检索通道（classify_node），生成仍用原始问题——
历史消息已在生成 prompt 中，改写问题反而可能偏离用户原始措辞。
"""

from utils.logger import get_logger

logger = get_logger("qa.rewrite")

# 只透传最近 3 轮（6 条消息）：改写只需最近的指代锚点，全量历史徒增 token
_MAX_HISTORY_MESSAGES = 6

_REWRITE_SYSTEM = """你是企业知识库问答系统的查询改写器。任务：根据对话历史，把用户当前问题改写成一个独立、完整、可脱离对话理解的检索问题。

规则：
1. 消解指代与省略成分（它 / 这 / 该 / 上面提到的 / 第二点等），用历史中的具体实体替代
2. 不要回答问题，不要解释，只输出改写后的问题本身
3. 不要添加历史中不存在的限定或新信息
4. 若当前问题已经独立完整（不含指代），原样返回当前问题
5. 话题切换判定：若当前问题引入了历史中没有的新主题，必须完全忽略历史、
   原样返回当前问题。历史主题绝不允许渗入一个自成一体的新问题
   （反例：历史都在聊体育赛事，用户突然问「知识库的切分策略是什么」，
   改写成「体育赛事的分组策略」即为严重错误——正确输出是原问题本身）"""


def rewrite_query(question: str, history: list, model, offline: bool) -> str:
    """指代消解改写（FR-015）：返回检索通道应使用的问题。

    Args:
        question: 用户当前轮原始问题
        history: state["messages"]（add_messages 累积的 LangChain 消息列表）
        model: 对话模型（在线 ChatOpenAI；离线传入也不会被使用）
        offline: 离线自检模式（FR-038）——假模型不支持改写任务，跳过
    Returns:
        改写后的独立问题；首轮 / 离线 / 异常时为原问题。
    """
    if offline or not history:
        return question
    from langchain_core.messages import HumanMessage

    # 取最近 N 条消息，按「用户：/助手：」拼成对话历史文本
    recent = history[-_MAX_HISTORY_MESSAGES:]
    lines = []
    for msg in recent:
        role = "用户" if isinstance(msg, HumanMessage) else "助手"
        content = msg.content if isinstance(msg.content, str) else str(msg.content)
        # 长回答截断：改写只需主题锚点，无需全文
        if len(content) > 200:
            content = content[:200] + "…"
        lines.append(f"{role}：{content}")
    prompt = (
        "对话历史：\n" + "\n".join(lines)
        + "\n\n当前问题：" + question
        + "\n\n改写后的独立检索问题："
    )
    try:
        rewritten = model.invoke(
            [
                {"role": "system", "content": _REWRITE_SYSTEM},
                {"role": "user", "content": prompt},
            ]
        ).content.strip()
    except Exception as e:  # noqa: BLE001 —— 改写失败降级原问题（LLD §2.7）
        logger.warning("查询改写失败，降级用原问题检索（FR-026）：%s", e)
        return question
    if not rewritten:
        return question
    logger.info("查询改写（FR-015）：%s → %s", question, rewritten)
    return rewritten
