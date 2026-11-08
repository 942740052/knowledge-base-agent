# TypedDict 状态在 Agent 编排里的陷阱：getattr 读 dict 会读到全默认值

> 沉淀日期：2026-10-22
> 适用场景：任何用 LangGraph / 状态机编排多 Agent 的项目
> 关联模块：Agent 编排
> 源头：深度研究 Agent · 第三阶段「编排完整」实现期

---

## 一、现象：编排图陷入无限重规划死循环

深度研究 Agent 的编排图（9 节点 / 6 条件边）跑起来后，事件流是这样的：

```text
agent_step     | supervisor | decision=plan
plan_ready     | planner    | sub_questions_count=1
agent_step     | supervisor | decision=plan      ← 又要拆题？
replan_triggered | replan   | plan_present=true
agent_step     | supervisor | decision=plan
replan_triggered | replan   | plan_present=true
...  无限循环，永远走不到 research_node
```

**表现**：报告恒为空、证据恒为 0、任务永远不收敛。
**最难查的地方**：所有节点都「成功」了，没有一个抛异常；单独调用 Supervisor 也是对的。

---

## 二、根因：`getattr()` 读 TypedDict 读不到东西

`ResearchState` 是 LangGraph 要求的状态类型：

```python
class ResearchState(TypedDict, total=False):
    task_id: str
    plan: ResearchPlan | None
    sub_questions: list[SubQuestion]
    round: int
    ...
```

Supervisor 读状态写成了：

```python
def _get(state, name, default=None):
    value = getattr(state, name, default)   # ❌ 只认对象
    return default if value is None else value
```

**致命点**：LangGraph 传给节点的状态是 **dict**（`TypedDict` 的运行时就是 dict），
而 `getattr(dict, "plan", None)` 恒为 `None`——**dict 的属性是 `keys`/`items`/`get`，
不是业务字段**。

于是：

1. Supervisor 读到 `plan = None` → 判定「还没拆题」→ 决策 `action="plan"`
2. 路由 `route_after_supervisor` 看到「`action == "plan"` 且 `plan` 非空」→ 走 `replan_node`
3. `replan_node` 写回 `plan` → Supervisor 仍读到 `None` → 又决策 `plan`
4. → **无限重规划**

**为什么单独测不出来**：单元测试里状态常用 **dataclass / 简单对象** 替身，
`getattr` 对它**完全正常**——只有真正接上 LangGraph（传 dict）才炸。

---

## 三、修复

```python
def _get(state, name, default=None):
    if isinstance(state, dict):
        value = state.get(name, default)      # ✅ 先按 dict 读
    else:
        value = getattr(state, name, default) # ✅ 再按属性读
    return default if value is None else value
```

**两种形态都支持**——既兼容 LangGraph 传的 dict，也兼容测试里的对象替身。

---

## 四、教训

1. **「状态读取器」必须同时支持 dict 与对象**。凡是用 `getattr` 读状态的
   **编排层**代码，都要问一句：「LangGraph 传进来的是 dict 还是对象？」
2. **单元测试用对象替身，会掩盖这类缺陷**。必须**有一个测试真的把状态交给
   LangGraph 跑一遍**（哪怕只是一次 `graph.stream()`），否则「节点都成功、
   报告恒为空」这种问题会一直逃过单测。
3. **「每个节点都成功但结果为空」是编排 bug 的典型信号**——优先怀疑
   **状态没读进去**，而不是「某节点算错了」。
4. **加断言防退化**：G3 门禁里加了一条「离线全链路必须产出 `evidence_found` 事件」，
   正是这条断言把「跑完了」和「跑对了」区分开——只验「不抛异常」的门禁**测不出死循环**。

---

## 五、关联沉淀

- 本项目的《框架规约》§5.3 依赖方向 · §4 状态机与图定义
- 经验仓库《LangGraph 节点 config 注入坑》——同一批 LangGraph 实践的另一个坑

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 第三阶段，Supervisor 因只认对象不认 dict 而永远读到默认值，编排图陷入无限重规划死循环，永远走不到检索节点、报告恒为空。修复为「先按 dict 读、再按属性读」 |
