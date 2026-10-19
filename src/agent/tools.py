"""工具调用与 MCP 集成（FR-024 工具调用 / FR-025 MCP 集成 / FR-026 降级策略）。

职责：
- 工具调用：bind_tools，模型决策调用工具（FR-024）
- MCP 集成：langchain-mcp-adapters 接入外部工具（FR-025）
- 降级策略：检索/生成失败优雅降级留痕（FR-026）

TODO（第三阶段实现）：
- bind_tools 绑定工具
- MCP Server 工具转 LangChain 工具
- try-except 降级 + 日志
"""
