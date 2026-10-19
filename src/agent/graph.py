"""Agent 编排图（FR-022 意图分类路由 / FR-023 多轮记忆）。

职责：用 LangGraph 组织 Agent 流程——意图分类 → 路由 → 生成/拒答。
技术要点：StateGraph / 分类节点 / 条件边 / MemorySaver + thread_id。

TODO（第三阶段实现）：
- 定义 State（TypedDict）
- classify_node / kb_node / casual_node / refuse_node
- route_decision 条件边
- checkpointer 多轮记忆
"""
