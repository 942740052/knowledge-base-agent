# v1.28.0 评测异步化：实现与同步/异步一致性对照（实测）

> 原始数据：`async_consistency.json`、`kept_boundary_probe.txt`
> 脚本：`_tmp_async_consistency.py`（三跑对照）、`_tmp_kept_probe.py`（边界抖动探针）——已按交付要求清理，原始输出见同目录 json
> 评测集：`v1.28.0-async-consistency`（89 题，源 `data/eval_dataset_v2.json`，与正式评测集同题同顺序）

## 1. 结论先行

| 断言 | 结果 | 证据 |
|---|---|---|
| 聚合分数与同步版一致 | ✅ `hit_rate=1.0 / refusal_accuracy=1.0 / total=89` 三跑完全相同 | `async_consistency.json` → `scores` |
| 逐题「是否拒答/是否通过/覆盖率」一致 | ✅ 88/89 题完全一致；1 题仅 `usable_coverage.kept` 由 3 变 2 | `decision_examples` |
| 该 1 处差异是否由异步实现引入 | ❌ 否。同题连续 6 次同步检索，`kept` 在 3/2 间交替（第 3 名分数 0.3852~0.3968 压在过滤下限 0.39 上） | `kept_boundary_probe.txt` |
| 逐题 `max_score` 是否逐位相同 | ❌ 不逐位相同，但**同步 A vs 同步 B 的抖动更大**（0.0778 vs 0.0069） | `score_jitter_*` |
| 异步是否真的解除阻塞 | ✅ 提交后 `run-async` 立即返回 task_id，89 题在后台跑约 176s，期间可轮询进度 | `api.eval_tasks` 日志 |

> 一句话：**分数口径（命中率/拒答正确率/总题数）与逐题通过/拒答判定完全一致**；唯一的字段级差异是重排分数在阈值边界上的固有抖动，已被同路径 6 次重复实验复现，与同步/异步无关。

## 2. 实现

### 2.1 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/eval-sets/{eval_set_id}/run-async` | 提交异步评测，立即返回 `{task_id, status, total}` |
| GET | `/api/eval-tasks` | 任务列表（含 `progress.completed/total/percent`） |
| GET | `/api/eval-tasks/{task_id}` | 单任务进度与结果；`status ∈ queued/running/done/failed` |

- 全部接口 `require_admin`，与同步评测同一权限口径。
- 任务注册表为进程内 `dict` + 锁；`ThreadPoolExecutor(max_workers=eval_task_max_workers)`（默认 2）。
- 结果结构与同步版 `run_eval` 完全同构：`{hit_rate, refusal_accuracy, total, details}`。
- 任务按 `eval_task_ttl_hours`（默认 24h）惰性清理，避免内存无限增长。
- 同步接口 `/run` 保留不动，行为零变化。

### 2.2 进度回调

`run_eval(..., progress_cb=...)` 每完成一题回调一次，任务对象更新 `completed`；轮询接口据此返回百分比。

## 3. 对照实验设计

```
sync-A   → 直接调用 run_eval（同步基线）
sync-B   → 再跑一遍同步（对照组：量化上游 rerank 的天然随机性）
async    → submit_eval_task → 轮询 → 取 task.result
```

比对分两层：

- **决策层**：`question / expect_refusal / expected_section / metric / refused / passed / candidate_coverage / usable_coverage / refuse_signal.by`
- **分数层**：逐题 `max_score` 的绝对差值；用 A/B 对照判断抖动来源。

## 4. 结果

### 4.1 聚合分数（三跑一致）

| 运行 | hit_rate | refusal_accuracy | total | 耗时 |
|---|---:|---:|---:|---:|
| sync-A | 1.0 | 1.0 | 89 | 171.4s |
| sync-B（对照） | 1.0 | 1.0 | 89 | 162.5s |
| async | 1.0 | 1.0 | 89 | ≈176s（13:57:40 → 14:04:36） |

### 4.2 决策层差异

| 对比 | 差异条数 | 说明 |
|---|---:|---|
| sync-A vs sync-B | 0 | 对照组无差异 |
| sync-A vs async | 1 | 仅 1 题 `usable_coverage.kept`：3 → 2 |

差异明细（唯一一条）：

```
题目：简历的格式规范和 ATS 优化对文件格式的要求一致吗？
字段：usable_coverage.kept
sync-A：required=2 found=1 coverage=0.5 missing=["格式规范#8"] kept=3 candidates=4
async ：required=2 found=1 coverage=0.5 missing=["格式规范#8"] kept=2 candidates=4
```

`found / coverage / missing / refused / passed` 全部相同，只有「过滤后保留条数」差 1。

### 4.3 为什么 `kept` 会跳动（已复现，非异步导致）

过滤下限 `floor = rerank_refuse_threshold × citation_min_score_ratio = 0.39 × 1.0 = 0.39`。
同一题**同步路径连续检索 6 次**：

| 次数 | max_score | 保留 | 分数（降序） |
|---:|---:|---:|---|
| 0 | 0.7646 | 3 | 0.7646, 0.6545, **0.3968**, 0.3897 |
| 1 | 0.7663 | 2 | 0.7663, 0.6545, **0.3892**, 0.3873 |
| 2 | 0.7663 | 3 | 0.7663, 0.6545, **0.3949**, 0.3852 |
| 3 | 0.7649 | 2 | 0.7649, 0.6565, **0.3892**, 0.3873 |
| 4 | 0.7649 | 3 | 0.7649, 0.6533, **0.3949**, 0.3852 |
| 5 | 0.7663 | 2 | 0.7663, 0.6545, **0.3892**, 0.3873 |

第 3 名分数在 0.3852~0.3968 间抖动，正好跨过 0.39 → 保留数在 3/2 间交替。
**同一份代码、同一进程、同步调用**即可复现，因此该字段差异属于上游 rerank 的边界效应。

### 4.4 分数层抖动（同步对照更大）

| 对比 | max_abs_diff | 超过 0.01 的题数 | 最大差异题 |
|---|---:|---:|---|
| sync-A vs sync-B | **0.0778** | 1 | 简历排版和 ATS 兼容之间要注意哪些冲突？(0.8973 vs 0.8195) |
| sync-A vs async | 0.0069 | 0 | 简历数字化原则里，好的写法通常具备什么特征？(0.6704 vs 0.6635) |

> 同步 A/B 之间的抖动上限（0.0778）比异步对比（0.0069）大一个数量级，说明抖动来自上游重排服务，不是异步线程池引入的。

## 5. 遗留与边界

- 进程内任务表：进程重启后任务丢失（`status` 不持久化）。这是「异步任务 + 状态查询」的最小实现，重建任务需要持久化则改用 DB 表——本轮不做，已写入交接文档。
- 并发上限默认 2，避免同时打爆上游 API；可用 `eval_task_max_workers` 调整。
