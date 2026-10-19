"""带引用流式生成（FR-010 带引用生成 / FR-011 流式输出 / FR-012 多轮对话）。

职责：检索片段 + 问题 → 模型生成带引用的流式回答。
技术要点：ChatOpenAI(deepseek-chat).stream 逐块产出（FR-011 验收：
逐块流式输出）；离线模式由 config.get_chat_model 注入 OfflineChatModel，
本函数无需感知（多态：同一 stream 接口，两种实现）。

多轮（FR-012）：messages 由调用方组装（首轮 system + 历史 + 当轮 human），
本函数只负责把消息流式喂给模型。
"""

from typing import Iterator

from langchain_core.messages import BaseMessage


def stream_answer(model, messages: list[BaseMessage]) -> Iterator[str]:
    """流式生成（FR-011）：逐块 yield 文本增量。

    Args:
        model: ChatOpenAI（真）或 OfflineChatModel（FR-038 离线）。
        messages: 完整消息序列（system + 历史 + 当轮 human）。
    Yields:
        每个 chunk 的文本增量。
    """
    for chunk in model.stream(messages):
        content = chunk.content
        if content:  # 过滤空增量（个别模型 / 假模型的空块）
            yield content


def generate_answer(model, messages: list[BaseMessage]) -> str:
    """非流式生成（评测 / 离线自检取整答案用）。"""
    return model.invoke(messages).content
