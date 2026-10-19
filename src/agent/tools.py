"""工具调用与 MCP 集成（FR-024 工具调用 / FR-025 MCP 集成 / FR-026 降级策略）。

职责（第四阶段实现，本期为框架占位——不在高优先级 16 项范围）：
- 工具调用：bind_tools，模型决策调用工具（FR-024）
- MCP 集成：langchain-mcp-adapters 接入外部工具（FR-025）
- 降级策略：检索/生成失败优雅降级留痕（FR-026 的重试基础件已由
  utils.retry 落地，完整降级链路第四阶段接入）

TODO（第四阶段实现）：
- bind_tools 绑定工具
- MCP Server 工具转 LangChain 工具（load_mcp_tools）
- try-except 降级 + 日志
"""
