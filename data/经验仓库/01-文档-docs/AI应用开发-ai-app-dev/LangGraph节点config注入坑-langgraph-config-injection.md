# LangGraph 节点 config 注入坑（langgraph-config-injection）

> 创建日期：2026-10-20
> 最后更新：2026-10-20
> 关联模块：AI 应用开发 / 企业知识库 Agent（毕设 A）
> 适用版本：langgraph 1.x / langchain-core 1.x（2026-10 的当前版本）

---

## 一、背景

毕设项目 v0.4.4 新增 `audit_node`（每轮问答审计落库，需从 RunnableConfig 取 `thread_id`）。为避免节点第二参数遮蔽外层闭包变量 `config: Config`，把参数改名成 `run_config`——结果 pytest 三个用例连环 TypeError：`audit_node() missing 1 required positional argument: 'run_config'`。

根因：**LangGraph 的 RunnableCallable 按函数签名检查注入**，节点函数第二参数必须满足两个条件才注入 RunnableConfig：

1. 参数**字面命名**为 `config`（按名字匹配，不是按位置）；
2. 参数**类型注解**为 `RunnableConfig`（或 `RunnableConfig | None`）。

二者缺一：

| 写法 | 结果 |
|---|---|
| `def node(state, config: RunnableConfig)` | ✅ 正常注入 |
| `def node(state, run_config: RunnableConfig)` | ❌ 不注入，TypeError: missing argument（按名字匹配失败） |
| `def node(state, config: dict)` | ❌ 不注入，仅 UserWarning（`The 'config' parameter should be typed as 'RunnableConfig' ...`），同样 TypeError |
| `def node(state)` | ✅ 合法，但拿不到 config（不需要时这样写） |

注意第三行最阴险：**只有 Warning 没有异常入口提示**，若测试没覆盖该节点的 config 依赖，会静默丢失 thread_id 逻辑（本例为「跳过审计落库」分支，主流程不报错）。

---

## 二、闭包遮蔽的正确解法

问题起点是「参数 `config` 遮蔽外层 `build_graph(config: Config)`」。错误直觉是改参数名避开——正确做法是**保留参数名 `config`，把外层对象预先取出为局部变量**：

```python
def build_graph(config: Config):          # 外层：项目自己的 Config
    ...
    db_path = config.db_path_abs          # ✅ 先预取节点需要的值
    init_db(db_path)

    def audit_node(state: State, config: RunnableConfig) -> dict:
        # 参数 config 此处指 RunnableConfig（LangGraph 强制命名）
        tid = (config.get("configurable") or {}).get("thread_id")
        create_session(db_path, tid, ...)  # ✅ 用预取变量，不碰外层 Config
        return {}
```

原则：**框架约定的参数名（协议）不可改**；名字冲突时让路的是「我方变量」，通过预取/重命名我方变量解决。同类协议命名还有 `graph.stream` 的 `config` 参数、`invoke(input, config)` 等。

---

## 三、thread_id 从哪取（顺带沉淀）

- 检查点：`invoke({"question": q}, {"configurable": {"thread_id": tid}})`——configurable 字典即 RunnableConfig；
- 节点内：`config.get("configurable") or {}` 再 `.get("thread_id")`（调用方不传 config 时整个键可能缺失，双 get 防 None）；
- 与 `SqliteSaver` 检查点同源：session.id == thread_id，业务表（session/qa_record）与 LangGraph checkpoints 天然关联（数据库设计说明书 §3.3）。

---

## 四、排查清单（复用姿势）

1. 节点 TypeError: missing argument → 先查第二参数名是否字面为 `config`；
2. 只见 UserWarning（should be typed as 'RunnableConfig'）→ 查注解，改 `from langchain_core.runnables import RunnableConfig`；
3. 注入成功但取不到 thread_id → 查 invoke/stream 是否传了 `{"configurable": {"thread_id": ...}}`；
4. 节点逻辑「静默不执行」（如落库为空）→ LangGraph 多数注入失败不抛异常到主流程，必须有针对该分支的断言测试兜底（本项目以 test_graph_audit_persistence 落库行数断言捕获了该坑）。
