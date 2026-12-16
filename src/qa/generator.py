"""带引用流式生成（FR-010 带引用生成 / FR-011 流式输出 / FR-012 多轮对话）。

职责：检索片段 + 问题 → 模型生成带引用的流式回答。
技术要点：ChatOpenAI(deepseek-chat).stream 逐块产出（FR-011 验收：
逐块流式输出）；离线模式由 config.get_chat_model 注入 OfflineChatModel，
本函数无需感知（多态：同一 stream 接口，两种实现）。

多轮（FR-012）：messages 由调用方组装（首轮 system + 历史 + 当轮 human），
本函数只负责把消息流式喂给模型。
"""

from collections.abc import Iterator

from langchain_core.messages import BaseMessage


def message_text(content: str | list | None) -> str:
    """只提取正文文本，兼容 OpenAI Responses 等接口的内容块。"""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type") in ("text", "output_text"):
            text = block.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "".join(parts)


def stream_answer(model, messages: list[BaseMessage]) -> Iterator[str]:
    """流式生成（FR-011）：逐块 yield 文本增量。

    Args:
        model: ChatOpenAI（真）或 OfflineChatModel（FR-038 离线）。
        messages: 完整消息序列（system + 历史 + 当轮 human）。
    Yields:
        每个 chunk 的文本增量。
    """
    for chunk in model.stream(messages):
        content = message_text(chunk.content)
        if content:  # 过滤空增量（个别模型 / 假模型的空块）
            yield content


def generate_answer(model, messages: list[BaseMessage]) -> str:
    """非流式生成（评测 / 离线自检取整答案用）。"""
    return message_text(model.invoke(messages).content)


# 生成中断尾部标记（FR-026，接口设计说明书 §4.2「生成中断」行）
INTERRUPTED_SUFFIX = "\n[回答中断：生成服务暂时不可用，以上为已生成的部分内容]"

# 连续空响应提示（v1.8.3）：部分 OpenAI 兼容供应商（如免费额度模型）会
# 正常结束但返回 0 个 token，此时若原样返回空串，前端表现为「点不动/无回答」
EMPTY_ANSWER_MESSAGE = (
    "本轮模型未返回任何内容（上游空响应，通常为供应商限流或额度用尽）。"
    "请稍后重试，或在「模型管理」中更换默认模型。"
)


def stream_answer_safe(model, messages: list[BaseMessage], retries: int = 1) -> str:
    """拼接流式回答的防中断封装（FR-026，v0.4.5，LLD §1.3）。

    正常：消费完流式增量返回完整回答。
    异常：WARN 留痕 + 保留已生成部分 + 尾附 INTERRUPTED_SUFFIX
    （用户可感知部分回答与明确中断，而非整轮丢失）。
    空响应（v1.8.3）：上游返回 0 个 token 时重试一次；仍为空则返回
    EMPTY_ANSWER_MESSAGE，避免把空串当正常回答返回给前端。
    kb / casual / fallback / web / direct 节点共用。
    """
    from utils.logger import get_logger

    log = get_logger("qa.generator")
    for attempt in range(retries + 1):
        parts: list[str] = []
        try:
            parts.extend(stream_answer(model, messages))
        except Exception as e:  # noqa: BLE001 —— 生成中断降级，不向上抛
            # 统一 get_logger（v0.4.7，FR-037）：_init_logs 已补挂文件 handler，
            # 降级 WARN 落 logs/run.log 可追踪（原生 getLogger 只进控制台）
            log.warning(
                "生成中断（降级：保留已生成部分并附中断标记）：%s", e
            )
            return "".join(parts) + INTERRUPTED_SUFFIX
        if parts:
            return "".join(parts)
        if attempt < retries:
            log.warning("模型空响应（第 %d 次），重试一次", attempt + 1)
    log.warning("模型连续空响应（已重试 %d 次），返回兜底提示", retries)
    return EMPTY_ANSWER_MESSAGE
