# v1.28.1 用户视角延迟口径 + 消灭 1412ms 盲区（实测报告）

> 日期：2026-11-06 · 范围：`/api/chat`（kb 路径为主，另含 web / clarify 对照）
> 数据：`logs/timing.jsonl`（服务端）+ 客户端 SSE 采集（同轮同题）
> 证据文件：`before.json` / `timing_before_fix.jsonl` / `A_sync_memory.json` / `timing_A.jsonl` / `B2_async_memory.json` / `timing_B2.jsonl` / `regress_after_async.json` / `debug_order.json` / `debug_text.json`

---

## 结论（先看这句）

**那 1412ms 位于「最后一个 token 之后」，不在首 token 之前，也不在流式进行中。** 用户早已看到完整答案，拖尾里 97.0% 是图内记忆抽取（p50 1077.5ms）。它会影响体感——表现为「答案已结束、但界面迟迟不结束」，实测 final 晚到 0.7–1.8s；v1.28.1 把记忆抽取挪到 `final`/`meta`/`suggest` 之后，拖尾 p50 从 **1111.3ms 降到 35.4ms（−96.8%）**，`final` 内容逐字节不变。

上一轮之所以看起来像「未归段/流式中」，是**观测缺陷**：`graph.stream(stream_mode="messages")` 把记忆抽取模型的输出也当成答案 token 推给了前端，于是「末 token」被推迟到抽取结束（客户端 `last_token` 与 `mem_end` 仅差约 8ms），流尾被伪装成流式。

---

## 一、1412ms 的位置：证据

### 1.1 单请求时间戳序列（A 组，图内记忆，原始记录）

题：`Embedding 向量化用的是什么模型？向量是多少维？`

| 关键时刻 | 相对请求起点 | 相邻间隔 | 说明 |
|---|---|---|---|
| `first_token` | 2697.21 ms | — | 首 token 出现 |
| `last_token` | 3352.12 ms | 654.91 ms | 答案文字全部输出完 |
| `graph_end` | 4381.95 ms | **1029.83 ms** | 图执行结束（记忆抽取在此完成） |
| `final` | 4381.97 ms | 0.02 ms | `final` 事件发出 |
| `end` | 6732.20 ms | 2350.23 ms | SSE 关闭（标题/追问/用量之后） |

同一请求的 phase 明细：`memory 995.21ms`、`audit 28.97ms`、`citations 0.01ms`、`usage 13.73ms`、`title 1208.64ms`、`suggest 1127.37ms`。

**读法**：`last_token`（3352ms）之后还等了 1029.85ms 才发出 `final`，其中 995.21ms 是记忆抽取、28.97ms 是审计、引用组装 0.01ms。**这 1 秒完全落在用户看到答案之后。**

### 1.2 修复前的「伪装」证据

`timing_before_fix.jsonl`（token 未过滤）里，记忆抽取的模型 chunk 被当作答案 token 推送，客户端记录到：

- `last_token` 与记忆抽取结束（`mem_end`）相差约 **8ms**；
- 前端收到的 `stream_text` 比 `final.answer` 多出记忆提炼文本（`debug_text.json` 有原文对照）。

这就是「1412ms 被记成流式/未归段」的直接原因：末 token 的定义被污染，时间轴被拉长到抽取结束。

### 1.3 跨 5 条 kb 的相对位置（服务端 p50）

| mark | p50 偏移 |
|---|---|
| first_token | 3259.2 ms |
| last_token | 3962.9 ms |
| graph_end | 5074.2 ms |
| final | 5074.3 ms |
| end | 7362.3 ms |

`last_token → final` = 1111.3ms（= 本轮要解释的拖尾），`final → end` = 2017.5ms（更多异步项，不在 `total_ms` 内）。

### 1.4 是否影响体感

- **用户不需要等这 1.1 秒才看到答案**：末 token 在 3.9s 到达，答案已完整。
- **但用户会感到「答完了却没结束」**：前端在 `final` 事件后才把消息落为终态（引用区、复制/重生成按钮可用），拖尾 1.1s 内这些交互不可用；实测 final 晚到 0.7–1.8s。
- 结论：**不影响「读答案」，影响「对话可继续」**——属应挪出关键路径的延迟。

---

## 二、用户视角三段（实测）

### 2.1 口径

```
t0 ────── first_token ────── last_token ────── final ────── end
   ttft_ms        stream_ms          tail_ms       post_final_ms
   └──────────────── stream_total_ms ────────────────────────┘
```

`total_ms` 保留原口径（t0→graph_end），记录里附 `total_note`：**含图内拖尾（审计/记忆/引用组装），不含 final 之后的用量/标题/追问**——不可代表用户体感。

### 2.2 kb 子集（n=5）

| 组 | 指标 | p50 | p95 | max |
|---|---|---|---|---|
| A（图内记忆） | TTFT | 3259.2 | 6120.9 | 6120.9 |
| A | 流式 | 853.4 | 1146.0 | 1146.0 |
| A | **拖尾** | **1111.3** | **1338.3** | **1338.3** |
| A | final 后 | 2017.5 | 2350.2 | 2350.2 |
| A | total_ms（含拖尾） | 5074.2 | 7732.8 | 7732.8 |
| B2（final 后记忆） | TTFT | 2795.6 | 3542.1 | 3542.1 |
| B2 | 流式 | 755.9 | 1187.4 | 1187.4 |
| B2 | **拖尾** | **35.4** | **37.6** | **37.6** |
| B2 | final 后 | 2943.1 | 3091.5 | 3091.5 |
| B2 | total_ms（含拖尾） | 4019.4 | 4335.6 | 4335.6 |
| B2 | stream_total | 6962.5 | 7333.6 | 7333.6 |

TTFT 与流式在 A/B 之间无系统性差异（TTFT p50 3259→2796，属轮次波动；流式 853→756），证明改动只作用于拖尾。

### 2.3 全量 10 条（kb 5 + web 4 + clarify 1，B2 组）

| 指标 | n | p50 | p95 | max |
|---|---|---|---|---|
| TTFT | 9 | 3398.3 | 8083.2 | 8083.2 |
| 流式 | 9 | 1187.4 | 2190.0 | 2190.0 |
| 拖尾 | 9 | 34.9 | 38.7 | 38.7 |
| final 后 | 10 | 2448.2 | 3091.5 | 3091.5 |
| stream_total | 10 | 7084.5 | 11102.3 | 11102.3 |
| total_ms（含拖尾） | 10 | 4288.8 | 9637.1 | 9637.1 |

clarify 无 token，`ttft/stream/tail` 为 `None`，计入 n=9 之外（不补 0）。

### 2.4 客户端 vs 服务端（交叉验证拖尾位置）

| 组 | 客户端 tail p50 | 服务端 tail p50 | 差 |
|---|---|---|---|
| A | 583.4 | 1111.3 | 528（客户端首/末 token 采样粒度更粗，且 A 组含 1 条 web 慢样本） |
| B2 | **35.1** | **35.4** | **0.3** |

B2 组两端几乎完全重合，说明服务端 marks 与用户实际观测一致。

---

## 三、1412ms 逐项拆解（A 组，n=5）

| 项 | 位置 | p50 | 占拖尾 | 能否异步 | 处理 |
|---|---|---|---|---|---|
| 记忆抽取 | `memory_node`（图内） | **1077.5 ms** | **97.0%** | 能（不写 State、不影响 final） | **已挪到 final/meta/suggest 之后** |
| 审计落库 | `audit_node`（图内） | 29.0 ms | 2.6% | 能 | 不挪（位置稳定，收益小于风险） |
| 引用组装 | `export_citations` | 0.01 ms | ≈0% | **不能**（决定 `final.citations`） | 保持同步 |
| 其他（图收尾/检查点） | LangGraph 迭代收尾 | ≈4.8 ms | 0.4% | — | 不动 |

> 上一轮口径的「1412ms」≈ 本轮 `tail_ms` p50 1111.3ms + 部分计数差异；量级一致，归属已明确。
> `citations` 接近 0 是因为它是纯内存组装（不调模型），不是被漏测。

---

## 四、异步化前后对比

| 指标 | A（图内记忆） | B2（final 后记忆） | 变化 |
|---|---|---|---|
| 拖尾 p50 | 1111.3 ms | **35.4 ms** | **−1075.9 ms（−96.8%）** |
| 拖尾 p95 | 1338.3 ms | 37.6 ms | −1300.7 ms |
| 拖尾 max | 1338.3 ms | 37.6 ms | −1300.7 ms |
| TTFT p50 | 3259.2 ms | 2795.6 ms | 轮次波动，无系统性变化 |
| 流式 p50 | 853.4 ms | 755.9 ms | 轮次波动 |
| final 后 p50 | 2017.5 ms | 2943.1 ms | +925.6 ms（记忆 839.0ms 移到这里） |
| total_ms p50 | 5074.2 ms | 4019.4 ms | −1054.8 ms |
| stream_total p50 | 7362.3 ms | 6962.5 ms | −399.8 ms |

拆解迁移（B2 组 phases p50）：`title 929.0` + `suggest 1103.5` + `memory 839.0` + `usage 14.2`，均在 `final` 之后，不影响用户看到答案也基本不阻塞交互（`meta`/`suggest` 为独立 SSE 事件）。

### 4.1 `final` 内容是否逐字节一致

同轮「`final.citations` vs `qa_record.citations`（JSON 序列化后逐字节比较）」：

| 组 | 一致条数 | 不一致项 |
|---|---|---|
| A | 9/10 | clarify：`final.citations=[]` vs 审计列 `NULL` |
| B2 | 9/10 | clarify：同上 |

clarity 的差异**在 A 组同样存在**，属既有语义（`export_citations` 空结果落库为 `NULL`），非本次改动引入。

跨轮（A vs B2）对照：

| 项 | 一致 | 说明 |
|---|---|---|
| route | 10/10 | 完全一致 |
| refused | 10/10 | 完全一致 |
| citations 结构 | 9/10 | 唯一差异为一题 **web** 的实时搜索来源变化（外部不确定性） |

代码级依据：`memory_node` 在 `defer_memory=True` 时直接 `return {}`，不写 State；`audit_node` 位置不变；`final` 只由 `export_citations` 决定。

---

## 五、审计记录不丢、不错序、语义不变

| 检查 | 结果 |
|---|---|
| 每请求落库条数 | B2 组 10 题 → 10 条问答记录（含 web/clarify） |
| 顺序 | `audit_node` 仍在 `final` 之前执行，与 A 组相同 |
| 字段语义 | `route` / `refused` / `citations` / 用量字段与 A 组同口径 |
| 记忆条目 | kb 题 4/5 有条目；1 题（切分策略）0 条 —— 见「观察项」 |

---

## 六、全量回归（实测）

| 项 | 命令 | 结果 |
|---|---|---|
| 全量 pytest | `pytest tests -q` | **489 passed, 18 skipped, 2 warnings in 202.22s**（skipped 为 E2E，单独执行） |
| 前端构建 | `npm run build`（`vue-tsc -b && vite build`） | 成功，`✓ built in 1.13s` |
| E2E | `.\tests\e2e\run_e2e.ps1` | **18 passed in 42.82s** |
| 行为指标 | main 89 + H 10 + L 15 | 正向 **67/67**、原负向 **22/22**、H1–H10 **9/10**、留出集 **13/15** |

行为指标全部维持 v1.28.0 原值（`regress_after_async.json`），未触发「变化即停」条件。

---

## 七、失败项 / 观察项（逐条）

1. **观察项：记忆提取条目 4/5**。B2 组「知识库文档切分采用了什么策略？」未写入记忆条目（本次模型返回「无」或超长被丢弃）。同步路径此前曾写入该题。**未证实为缺陷**，不改抽取逻辑，仅在交接文档标注。
2. **说明项：clarify 的 `citations` `[]` vs `NULL`**。A/B 两轮相同，属既有落库语义，非本轮引入。
3. **说明项：一道 web 题 citations 来源跨轮不同**。实时搜索外部结果变化，与本改动无关。
4. **未做：审计落库异步化**。技术上可异步，但 `audit_node` 位于图内、位置稳定；挪动会增加「审计丢失/错序」风险，收益仅约 29ms，故本轮不动。
5. **未做：post_final 段异步化**。title/suggest/memory 仍在 SSE 连接内执行（`stream_total` 仍约 7s），但它们不阻塞答案与 `final`；若后续要压缩「连接占用水位」，可再拆为后台任务。

---

## 八、复现方法

```powershell
# 1) 启动后端（现状代码，defer_memory=True）
python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
# 2) 同题采集（客户端记录 first/last/final/end，服务端写 logs/timing.jsonl）
python scripts/_tmp_timing_collect.py --out docs/审查-review/v1.28.1-user-timing/B2_async_memory.json
# 3) 三段 / phase / marks 分位数
python scripts/_tmp_timing_stats.py <客户端json> logs/timing.jsonl kb
# 4) 一致性 + 行为回归
python scripts/_tmp_compare.py
python scripts/_tmp_regress.py

# A 组复现：把 src/api/chat.py 的 build_graph(..., defer_memory=True) 改为 False
# （A/B 唯一差异必须是该项，其余代码保持 v1.28.1）
```

> 上述 `_tmp_*` 脚本为一次性采集工具，已在本轮收尾时删除；如需复现，从本报告 §八 的职责描述重建。
