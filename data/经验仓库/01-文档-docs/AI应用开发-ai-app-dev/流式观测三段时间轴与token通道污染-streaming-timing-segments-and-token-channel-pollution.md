# 流式观测三段时间轴与 token 通道污染

> 沉淀日期：2026-11-06 · 来源：企业知识库 Agent v1.28.1
> 关键词：SSE、TTFT、LangGraph `stream_mode="messages"`、节点白名单、拖尾、异步化边界

---

## 一句话

**流式接口的 `total_ms` 是三个不同用户体验时段的混合值；不拆成「首 token 前 / 流式中 / 末 token 后」，就会把流尾误判成流式，然后花力气优化错的地方。**

---

## 一、问题现象

单请求总耗时 p50 = 4678.7ms，其中 1412.5ms（30.2%）归不到已有的七段计时里，被记为「未归段」，怀疑是「流式期间的隐藏开销」。

## 二、真实原因（两个叠加）

### 2.1 `graph.stream(stream_mode="messages")` 会捕获图内所有模型调用

LangGraph 的 messages 通道不是「只有回答节点」，而是**所有节点的 LLM chunk**。RAG 图里 `audit_node` / `memory_node` 也会调模型（记忆抽取），它们的输出会作为 chunk 流出来。

后果：
1. 记忆抽取文本被当作答案 token 推给前端 → 答案尾部污染；
2. 「末 token」时刻被推迟到记忆抽取结束 → **流尾被伪装成流式**（实测客户端 `last_token` 与 `mem_end` 仅差 8ms）；
3. 用量统计被抽取调用的 usage 覆盖。

修复：按 `chunk_meta["langgraph_node"]` 白名单过滤，用量也只取作答节点。

```python
_ANSWER_NODES = {"kb_node", "casual_node", "fallback_node",
                 "tools_node", "web_node", "direct_node"}

node_name = (chunk_meta or {}).get("langgraph_node")
if node_name is not None and node_name not in _ANSWER_NODES:
    continue
```

### 2.2 `total_ms` 的口径是「请求 → 图执行结束」

它包含图内的审计落库与记忆抽取（拖尾），但不包含 `final` 之后的用量/标题/追问。所以：

- 拿它当「用户感知时长」→ 高估；
- 拿它减七段 → 多出一个「未归段」。

## 三、正确口径：三段 + 两段流后

```
t0 ────── first_token ────── last_token ────── final ────── end
   ttft_ms        stream_ms          tail_ms       post_final_ms
   └──────────────── stream_total_ms ────────────────────────┘
```

| 段 | 含义 | 用户状态 |
|---|---|---|
| `ttft_ms` | 请求 → 首 token | 白屏等待（最该优化） |
| `stream_ms` | 首 token → 末 token | 边看边出 |
| `tail_ms` | 末 token → `final` | **答案已完整**，等「结束」 |
| `post_final_ms` | `final` → SSE 结束 | 终态已渲染，等异步尾巴 |
| `total_ms` | 请求 → 图执行结束 | 保留，但必须标注「含拖尾」 |

实现要点：
- `marks` 存**相对偏移**，段时长由相邻 mark 相减；**不要**把每段当独立计时器累加（会重复/漏算）。
- 缺失关键点返回 `None`，**不补 0**（clarify 无 token，补 0 会污染分位数）。
- 流尾各阶段用独立 `phases` 记录耗时（audit/memory/citations/usage/title/suggest），与七段口径分开。

## 四、异步化边界（判断标准）

一句话判据：**「这个产物是否进入 `final` 事件？」** 进入就不能异步。

| 项 | 能否异步 | 原因 |
|---|---|---|
| 引用组装 | **不能** | 决定 `final.citations` |
| 审计落库 | 能 | 但图内位置稳定，挪动风险 > 29ms 收益 |
| 记忆抽取 | 能 | 不写 State、不影响 final |
| 用量 / 标题 / 追问 | 能 | 各自独立事件，不影响 final |

**关键技巧**：不改节点签名也能延后——节点里 `return {}`（不写状态），把函数挂到编译产物上（`compiled.deferred_memory = fn`），由 SSE 层在 `final` 之后调用。这样「`final` 不受影响」有代码级依据，而不是靠口头保证。

## 五、实测效果（kb 子集 n=5）

| 指标 | 改前 | 改后 |
|---|---|---|
| 拖尾 p50 | 1111.3 ms | **35.4 ms（−96.8%）** |
| 拖尾 p95 | 1338.3 ms | 37.6 ms |
| TTFT p50 | 3259.2 ms | 2795.6 ms（轮次波动，无系统性变化） |
| 流式 p50 | 853.4 ms | 755.9 ms（同上） |

拖尾拆解（改前）：memory 1077.5ms（97.0%）、audit 29.0ms（2.6%）、citations 0.01ms。

## 六、一致性怎么证明

1. **同轮对照**：`final.citations` 与审计列 `citations` 序列化后逐字节比较（9/10 一致，唯一差异是 clarify 的 `[]` vs `NULL`，两轮相同）。
2. **跨轮对照**：route 10/10、refused 10/10。
3. **代码级**：被延后的节点 `return {}`，不写 State。
4. **行为回归**：正向 67/67、负向 22/22、专项 9/10、留出集 13/15，全部与改前相同。

## 七、踩坑清单

- 只看 `total_ms` 就下结论 → 必然误判。先拆口径再优化。
- 不按 `langgraph_node` 过滤 messages 通道 → 答案污染 + 末 token 失真。
- 用同一套 marks 兼容非流式路径 → 记得 `None` 回落，别硬造时间点。
- 异步化后忘记验证审计条数与顺序 → `audit_node` 位置不能动。
- 小样本（n=5）的 p95 等于 max，汇报时要说清 n，别假装稳定。

## 八、可复用检查表

- [ ] 是否定义了 ttft / stream / tail / post_final 四个边界？
- [ ] `total_ms` 是否标注了口径（含哪些、不含哪些）？
- [ ] messages 通道是否按节点白名单过滤？用量是否只取作答节点？
- [ ] 缺失关键点时是否返回 `None` 而非 0？
- [ ] 可异步项是否用「是否进入 final」判定？
- [ ] 异步化后是否做了同轮 + 跨轮 + 行为回归三重对照？
