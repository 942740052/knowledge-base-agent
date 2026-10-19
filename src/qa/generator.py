"""带引用流式生成（FR-010 带引用生成 / FR-011 流式输出 / FR-012 多轮对话）。

职责：检索片段 + 问题 → 模型生成带引用的流式回答。
技术要点：ChatOpenAI(deepseek-chat) + stream。

TODO（第三阶段实现）：
- 组装 context + prompt，调用模型 stream
- 流式输出答案
"""
