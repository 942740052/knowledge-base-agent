# v1.40.0 `app.db` 增长治理（F-05，冻结期例外 / 用户授权）报告

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.40.0（2026-11-10）
> 范围：**冻结期例外，用户已显式授权**。只做数据库增长治理（留存/裁剪/空间回收），**不改**判定规则、拒答阈值 0.39、检索参数、题面与标注、生成内容。
> 一句话结论：**38.4 KB/请求里约 95% 是 LangGraph 图执行态（`checkpoints` 70.7% + `writes` 25.9%），业务审计 `qa_record` 只有约 1.1–1.2 KB/请求（2.4%–2.8%）；原数字口径正确（只算 `app.db` 主文件，WAL 单列未混算）。默认检查点裁剪后实测 40.86 → 13.62 KB/请求（−66.7%），`DB_CHECKPOINT_KEEP=1` 时 6.96 KB/请求（−83.0%）。**

---

## §0 冻结期例外声明

1. **性质**：本版本是仓库「功能冻结」后的**第一条例外**，**用户已显式授权**。
2. **为什么够格**：`app.db` 单调增长属「最终会崩」一类缺陷——按 v1.39.0 浸泡实测 38.4 KB/请求线性外推，10 万请求约 +3.8 GB；磁盘写满后 SQLite 写入失败会连带会话落库、用量统计、LangGraph 检查点全部失败，问答链路不可用，且**无法靠重启恢复**。
3. **边界**：只动「历史执行态与审计数据的保留/回收」，**不动**判定链路、阈值 0.39、检索参数、题面标注、生成内容；**默认不删任何用户数据**（保留策略默认关闭），仅默认裁剪 LangGraph 执行态检查点（保留最新 2 个，多轮上下文不受影响）。
4. **可回退**：全部行为由环境变量控制，删除变量即回到 v1.39.1 行为（`DB_CHECKPOINT_KEEP=0`）。

---

## §1 结论

1. **38.4 KB/请求的真实归因**：约 **95%** 是 LangGraph `SqliteSaver` 的图执行态——`checkpoints` 每次问答写 **8 行**（约 30.7 KB/请求）、`writes` 每次写 **14 行**（约 11.1 KB/请求）；`qa_record` 每次问答 **1 行 ≈ 1.17 KB**；`message_usage` ≈ 0.29 KB；`session` ≈ 0.10 KB；`memory` ≈ 0.10 KB。
2. **原数字口径正确，不是错的**：v1.39.0 的 `43.46 → 82.32 MB / 1012 请求 = 38.4 KB/请求` 使用的是 `app.db` **主文件**大小（十进制 MB），WAL 单独列出（3.93 → 4.01 MB），**没有把 WAL 混算进 38.4 KB**。本轮受控实测同口径为 **40.45–40.86 KB/请求**，比 38.4 高 5%–6%，差异来自浸泡样本含拒答/失败轮（检查点行数更少）与记忆抽取行数波动，**量级与结论一致**。
3. **修复后实测**（同口径、真实 HTTP/SSE、40 请求、临时库）：**13,619.2 B/请求（−66.7%）**；`DB_CHECKPOINT_KEEP=1` 为 **6,963.2 B/请求（−83.0%）**。同代码关裁剪对照为 40,448.0 B/请求，证明**裁剪是唯一变量**。
4. **空间回收**：删除历史记录本身**不缩小文件**（只进 freelist）；`VACUUM` 实测 94,904,320 → 90,349,568 B（释放 4.55 MB，2.23 s），期间并发写线程最长阻塞 1.73 s、锁错误 0。
5. **不破坏数据**：清理后保留窗口内的 100 条问答全部可读、`get_history` 回放 10/10 会话正常、`confirmed` 记忆保留、`session` 一行未删。
6. **回归全绿**：四条基线 89/89（67+22）、10/10、L **14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）**，逐题 diff **0 变化**；pytest **520 passed / 29 skipped**；前端 build 退出码 0；E2E **dist 29 passed / dev 29 passed**。
7. **两条边界必须一起读（不是「注意」，是未解决项）**：① **默认配置下仍是无限增长**——`DB_RETENTION_DAYS=0` 是「不删数据」的安全默认，**不是「增长已解决」**，13.6 KB/请求仍无上限（1,000 次/天 ≈ 13 MB/天 ≈ 400 MB/月 ≈ 4.8 GB/年），**上云前必须显式设置 `DB_RETENTION_DAYS`（建议 90）**；② **检查点裁剪对长对话的影响未验证**——≥10 轮长对话中早期信息是否仍被正确带入**未证**，属残留风险（功能规格 **L-03**）。详见 §9 与交接文档 §0。

---

## §2 诊断（先拆数字，再动手）

### 2.1 测量口径核对

| 项 | 结论 | 证据 |
|---|---|---|
| v1.39.0 的 38.4 KB 是否含 WAL | **不含**。它只取 `app.db` 主文件，WAL 单列 3.93→4.01 MB | v1.39.0 报告原文；本轮复测脚本同样只取主文件 |
| WAL 增量有多大 | 3.93→4.01 MB = **+80 KB / 1012 ≈ 79 B/请求**，与 38.4 KB 差两个量级 | v1.39.0 报告 |
| 本轮 WAL 稳态 | 预热后 `-wal` 仅 **288–354 KB**（`wal_autocheckpoint=1000`），测量前 `PASSIVE`、测量后 `TRUNCATE`，**不计入增长** | `logs/_diag/*_growth.json` |
| 是否有临时文件混算 | 无。临时库、临时文件均在 `logs/_diag/`，与 `app.db` 分开统计 | `logs/_exp_growth.py` |
| 38.4 的换算 | (82.32−43.46)×10⁶ / 1012 = **38,399 B/请求**（十进制 MB 口径） | v1.39.0 数字反算 |

> 复测脚本 `logs/_exp_growth.py` 的取数逻辑：预热 2 条 → `PRAGMA wal_checkpoint(PASSIVE)` → 取 `app.db` 文件字节为基线 → 跑 N 条真实 `/api/chat` SSE → 停服 → `PRAGMA wal_checkpoint(TRUNCATE)` → 再取文件字节。**WAL 在两次取数时均为 0，主库与 WAL 不重叠计量。**

### 2.2 静态表级归因（`app.db` 快照，DROP TABLE + VACUUM 差值法）

快照：93,069,312 B（88.76 MiB）；先整体 `VACUUM` 得 92,491,776 B 作为基线，逐表 `DROP` 后再 `VACUUM`，差值即该表字节（已抵消「VACUUM 本身消除碎片」的常数底噪）。

| 表 | 行数 | 字节 | B/行 | 占归因总量 |
|---|---:|---:|---:|---:|
| **checkpoints**（LangGraph 检查点） | 16,619 | **65,392,640** | 3,935 | **70.72%** |
| **writes**（LangGraph 待写通道） | 29,415 | **23,912,448** | 813 | **25.86%** |
| **qa_record**（问答审计） | 2,045 | **2,187,264** | 1,070 | **2.37%** |
| session | 1,965 | 270,336 | 138 | 0.29% |
| memory | 1,490 | 241,664 | 162 | 0.26% |
| message_usage | 1,651 | 225,280 | 136 | 0.24% |
| chunk | 29 | 36,864 | 1,271 | 0.04% |
| wiki_page | 3 | 32,768 | 10,923 | 0.04% |
| eval_set | 2 | 24,576 | 12,288 | 0.03% |
| 其余 13 张表 | — | 各 ≤16,384 | — | 合计 <0.15% |
| **[归因合计]** | | **92,463,104** | | 100% |
| **[文件]** | | **93,069,312** | | 归因差 606,208 B（0.65%，页头/`sqlite_master`/共享索引底噪） |

**SQLite 自身开销**（同一快照 `PRAGMA`）：

| 项 | 值 | 说明 |
|---|---|---|
| `page_size` | 4,096 | 默认页大小，未改动 |
| `page_count` | 22,722 | ≈ 93.07 MB |
| `freelist_count` | 3 | 删除后空闲页仅 3 页（≈12 KB），**不是碎片问题** |
| `journal_mode` | `wal` | WAL 模式；空闲时 `-wal` 0 B、`-shm` 32 KB |
| `auto_vacuum` | 0 | 未启用（本版本默认仍不启用，见 §3.3） |
| `wal_autocheckpoint` | 1,000 页 | 约 4 MB 触发一次自动检查点 |
| `synchronous` | 2（FULL） | 产物一致性优先 |

> 结论：**不是空闲页/碎片/索引膨胀导致**。表的字节几乎全是真实行内容——`checkpoints` 每行平均 3,935 B（BLOB 内含完整上下文与消息历史），`writes` 每行 813 B；单次问答写入 8+14 行、且 `context` 文本同时出现在检查点与 writes 中，才是增长的真正来源。

### 2.3 动态表级字节增量（真实 HTTP/SSE，改前代码，40 请求 + 2 预热）

同一快照副本、临时库（`KB_DB_PATH`），登录 `e2e_emp`，`/api/chat` 读完整 SSE 流；40/40 成功、全部 `route=kb`。表级字节用「前后快照逐表 DROP+VACUUM」差值法（含 2 条预热，共 42 轮问答）。

| 表 | 行数增量 | 字节增量 | B/行 | 占文件增量 |
|---|---:|---:|---:|---:|
| checkpoints | +336 | **1,228,800** | 3,657 | **70.1%** |
| writes | +588 | **442,368** | 752 | **25.2%** |
| qa_record | +42 | 49,152 | 1,170 | 2.80% |
| message_usage | +42 | 12,288 | 293 | 0.70% |
| memory | +34 | 4,096 | 120 | 0.23% |
| session | +42 | 4,096 | 98 | 0.23% |
| **[归因合计]** | | **1,740,800** | | |
| **[文件增量]** | | **1,753,088** | | 差 12,288 B = 3 页（页粒度/边界，0.7%） |

### 2.4 38.4 KB 逐项拆解（按每次问答）

| 构成 | 每请求行数 | 每请求字节 | 占比 |
|---|---:|---:|---:|
| checkpoints（8 个/轮，含上下文 BLOB） | 8 | ≈ 29,258 | 70.1% |
| writes（14 条/轮，通道写入） | 14 | ≈ 10,532 | 25.2% |
| qa_record | 1 | ≈ 1,170 | 2.8% |
| message_usage | 1 | ≈ 293 | 0.7% |
| memory（抽取候选，~0.8 条/轮） | 0.8 | ≈ 98 | 0.2% |
| session（首轮建会话；续聊不增） | 1（仅新会话） | ≈ 98 | 0.2% |
| **合计（含 2 预热折算）** | | **≈ 41,448** | 100% |

按「严格 40 请求」口径（预热不计、`TRUNCATE` 后取数）为 **40,857.6 B/请求**；A/B 对照（同代码、`DB_CHECKPOINT_KEEP=0`）为 **40,448.0 B/请求**。两者与 v1.39.0 的 38,399 B/请求相差 5%–6%，差异可解释为浸泡样本含拒答/失败轮（检查点更少）与 `memory` 抽取条数波动。

**每请求写几张表**：`session`（仅新会话）、`qa_record`、`message_usage`、`memory`（抽取成功时）、`checkpoints`×8、`writes`×14 —— **重复写入确认存在**：同一轮 `context` 文本既进 `checkpoints.checkpoint` BLOB，也进 `writes.value` BLOB，且历史轮次在每个新检查点里**重复整份携带**，这是「一条问答 1–2 KB，却涨 40 KB」的根本原因。

> 样本核对：检查点 BLOB 单条 5.7–8.8 KB，其中 `context` 块文本约 4.5 KB，`messages` 全量历史随轮次线性叠加。

---

## §3 修复

### 3.1 写入侧减负：每 thread 只保留最新 N 个检查点（默认 2）

- 位置：`src/api/chat.py` 的 SSE `finally`（`obs_timing.finish` 之后）调用 `prune_thread_checkpoints(cfg.db_path_abs, tid, cfg.db_checkpoint_keep)`；函数在 `src/db.py`（v1.40.0 段）。
- 规则：按 `rowid DESC` 保留最新 `keep` 个 `checkpoints`，先删对应 `writes`（每批 200 行）再删 `checkpoints`（`checkpoint_id IN (...)` 且 `thread_id=?`），每批独立事务；`keep<=0` 或异常直接返回 0（**失败只降级、不影响回答**）。
- 为什么安全：LangGraph 续聊只需要**最新检查点**；保留 2 个是为了保留「上一状态」用于同轮重入/调试。多轮上下文仍可读——新测试 `test_prune_checkpoints_keeps_latest_state` 用 `SqliteSaver.get_tuple` 验证最新 `channel_values` 完整。
- 效果（实测）：每请求检查点行数 **8 → 2**，`writes` **14 → 1**；`DB_CHECKPOINT_KEEP=1` 时 **1 / 0**。

### 3.2 留存策略（可配置，默认关闭）

- 函数：`cleanup_old_records(db_path, days=0, max_rows=0, batch=500, max_batches=200)`。
- 范围：`qa_record` / `message_usage` 按 `created_at < cutoff`（`days`）分批删除；同时支持 `max_rows`（按 `id` 升序删最旧，保留最新 N 条）。
- `memory`：**只删 `status IN ('pending','rejected')` 且超期**的候选；`confirmed` 永不删；`session` 一行不删（避免破坏历史索引与前端会话列表）。
- 安全：`busy_timeout=5000`、每批独立事务（默认 500 行/批，最多 200 批）、返回 `{"qa_record": n, "message_usage": n, "memory": n}`。
- **默认值保守**：`DB_RETENTION_DAYS=0`、`DB_RETENTION_MAX_ROWS=0` → **默认一条都不删**，不会一上线就清用户数据。

### 3.3 空间回收

| 手段 | 本版本决定 | 代价 / 说明 |
|---|---|---|
| `auto_vacuum` | **默认不启用**（提供 `scripts/db_maintenance.py --enable-auto-vacuum`） | 需 `PRAGMA auto_vacuum=INCREMENTAL` 后**整库 VACUUM 一次**才生效；之后 `incremental_vacuum` 按页回收，几乎不锁全库，但会改变库文件布局 |
| `VACUUM` | **默认关闭**（`DB_VACUUM_ON_STARTUP=0`），仅在维护脚本或显式开关执行 | **锁库**：实测期间并发写最长阻塞 **1.73 s**；需要约 **1× 库大小**的临时空间；93 MB 库实测 **2.23 s** |
| `PRAGMA optimize` | **默认开启**（`DB_OPTIMIZE_ON_STARTUP=1`） | 毫秒级，更新统计信息，降低查询计划退化风险 |
| `wal_checkpoint(TRUNCATE)` | `vacuum_db` 内前后各一次 | 保证「VACUUM 结果落主库后再测文件大小」，否则 WAL 会掩盖回收效果（本轮踩过：首次测量 `before == after`） |

### 3.4 启动期接线与维护脚本

- `src/api/app.py` lifespan：`init_db` →（默认）`PRAGMA optimize` →（`days/max_rows>0` 时）`cleanup_old_records` →（`DB_VACUUM_ON_STARTUP=1` 时）`vacuum_db`；**全部 try/except 打印，维护失败不阻断启动**。
- `scripts/db_maintenance.py`：`--stats` / `--cleanup --days --max-rows --batch` / `--prune-checkpoints --keep` / `--vacuum` / `--enable-auto-vacuum`，供运维手动执行。
- 测试库隔离：新增 `KB_DB_PATH` 环境变量覆盖库路径（相对路径按项目根解析），本轮全部实测均在 `logs/_diag/*.db` 临时库上完成，**未动生产 `app.db` 的业务数据**。

### 3.5 开关（已写入 `.env.example`）

| 变量 | 默认 | 含义 |
|---|---|---|
| `DB_CHECKPOINT_KEEP` | `2` | 每 thread 保留检查点数；`0` = 关闭裁剪（回到 v1.39.1 行为） |
| `DB_RETENTION_DAYS` | `0` | 审计/用量/未确认记忆保留天数；`0` = 不清理 |
| `DB_RETENTION_MAX_ROWS` | `0` | `qa_record`/`message_usage` 最多保留行数；`0` = 不限 |
| `DB_RETENTION_BATCH` | `500` | 清理单事务行数（分批，避免长事务锁库） |
| `DB_OPTIMIZE_ON_STARTUP` | `1` | 启动执行 `PRAGMA optimize` |
| `DB_VACUUM_ON_STARTUP` | `0` | 启动执行 `VACUUM`（锁库 + 1× 临时空间，默认关） |
| `KB_DB_PATH` | `app.db` | 库路径覆盖（测试/运维用；生产不设即可） |

### 3.6 没有做什么

- 没有改 `checkpoints`/`writes` 的表结构或 LangGraph 序列化格式（会破坏续聊兼容），只做**行级保留**。
- 没有启用 `auto_vacuum` 作为默认（需要一次性整库 VACUUM，交付环境不可控）。**补记（2026-11-10）**：本机库已显式执行 `--enable-auto-vacuum`（`INCREMENTAL`=2），93,069,312 → 92,606,464 B、2.63 s、各表行数逐表一致；它仍**不是新环境的默认值**，换库需重跑，详见交接文档 §78.7。
- 没有默认删除任何业务历史（`DB_RETENTION_*` 默认 0）。
- 没有改判定/阈值 0.39/检索参数/题面标注/生成内容。

---

## §4 前后对照实测（真实 HTTP/SSE，同口径）

方法：`logs/_exp_growth.py`，`e2e_emp` 登录，`/api/chat` 读完整 SSE（含 `final` 后的 `usage`/标题/追问/记忆抽取），临时库，40 请求 + 2 预热，`TRUNCATE` 后取主文件字节。

| 组 | 配置 | 请求 | 成功 | 文件增长 | **B/请求** | 检查点增量 | writes 增量 |
|---|---|---:|---:|---:|---:|---:|---:|
| 改前（旧代码） | 无裁剪 | 40 | 40 | 1,634,304 | **40,857.6** | +320（8/轮） | +560（14/轮） |
| **对照（新代码）** | `DB_CHECKPOINT_KEEP=0` | 40 | 40 | 1,617,920 | **40,448.0** | +320（8/轮） | +560（14/轮） |
| **改后（默认）** | `DB_CHECKPOINT_KEEP=2` | 40 | 40 | 544,768 | **13,619.2（−66.7%）** | +80（2/轮） | +40（1/轮） |
| 改后（更激进） | `DB_CHECKPOINT_KEEP=1` | 20 | 20 | 139,264 | **6,963.2（−83.0%）** | +20（1/轮） | +0 |

- **对照行**用于证明「裁剪是唯一变量」：同一份新代码、只把 `keep` 设为 0，增长回到 40.4 KB/请求，与旧代码 40.86 KB 相差 1.0%（波动范围）。
- 改后（keep=2）表级归因（含 2 预热，42 轮）：`checkpoints` 503,808 B（84 行）、`qa_record` 49,152、`message_usage` 12,288、`writes` 12,288、`memory` 8,192、`session` 4,096，归因合计 589,824 vs 文件增量 634,880（差 45,056 B = 11 页，边界/页粒度）。
- **口径提醒**：上表「2 行检查点/请求」是**每请求新建独立会话**的上限场景；真实同一会话续聊时，该 thread 的检查点稳定在 `keep` 个，**稳态增量为 0**。因此生产长期运行的实际增速会低于 13.6 KB/请求。

---

## §5 清理实测（含 VACUUM 耗时与阻塞）

测试库：`logs/_diag/clean.db`（改后实测库副本，另灌入 3,000 条 90 天前的 `qa_record` 与旧候选记忆），清理参数 `days=30`。

> 注：`clean.db` 已于 2026-11-12 随本地诊断产物清理删除；本节与 §6 的所有数字均为**清理前实测**，已完整落在此处，不再依赖该文件存在。

| 阶段 | 文件字节 | freelist 页 | `qa_record` | `message_usage` | `memory` |
|---|---:|---:|---:|---:|---:|
| 清理前 | 94,904,320 | 0 | 5,083 | 1,689 | 1,525 |
| 清理后（0.1 s） | 94,904,320 | **972（≈3.98 MB）** | **100** | **100** | **2** |
| `VACUUM` 后（2.23 s） | **90,349,568** | 0 | 115* | 100 | 2 |

- 删除：`qa_record` 4,983 条、`message_usage` 1,589 条、`memory` 1,523 条（仅 `pending`/`rejected`）。
- **删除不缩文件**（只产生 972 个空闲页），必须 `VACUUM` 才释放：**94,904,320 → 90,349,568，释放 4,554,752 B（4.55 MB），耗时 2.23 s**。
- **阻塞实测**：VACUUM 期间并发写线程最长阻塞 **1.731 s**，`database is locked` 错误 **0**（`busy_timeout=5000` 生效）。
- `*` 清理后 115 条 = 保留窗口内 100 条 + 并发写线程在测量期间新增 15 条（`s-writer` 测试行）。

**启动期接线实测**（临时库副本；`DB_RETENTION_DAYS=7`、`DB_VACUUM_ON_STARTUP=1`）：

```
[db] 保留策略清理：{'qa_record': 194, 'message_usage': 51, 'memory': 43}
[db] VACUUM：{'before_bytes': 93069312, 'after_bytes': 92225536, 'seconds': 1.91}
```

启动 3 s 内健康检查 200；清理后该库 `created_at < cutoff` 的行数为 **0/0/0**（qa/usage/非确认记忆），`confirmed` 记忆 2 条保留，`session` 1,965 行未变。

---

## §6 不破坏数据（清理后完整性）

对 `clean.db`（已清理 + VACUUM，含 15 条并发写入行）核验：

| 检查项 | 结果 |
|---|---|
| 保留窗口内 `qa_record` | 115 条（100 条窗口内 + 15 条并发写入），窗口外 0 条 |
| 保留窗口内 `message_usage` | 100 条 |
| `memory` | 2 条，**均为 `confirmed`**（`confirmed` 永不删） |
| `session` | 2,003 行，**一行未删** |
| 历史回放 `get_history` | 抽样 10 个最近会话，**10/10** 有轮次且首轮答案非空（`replay_all_ok=true`） |
| 引用完整性 | 最近 100 条 `route=kb`：`citations` JSON 解析失败 **0**、空答案 **0** |
| 引用为空 | 15 条，全部来自测试并发线程 `s-writer`（该线程写入时不带引用），非清理造成；生产口径为 0 |
| 孤儿引用 | `qa_record` 15 条（同上 `s-writer`）、`message_usage` **0** |
| `PRAGMA integrity_check` | `clean.db` 与 `app.db` 均返回 **`ok`**；`freelist_count=0`、`page_size=4096`，清理后库可正常打开与查询 |

另外，改后真实 40 请求样本（`after_run.db`）最近 40 条 `route=kb` 引用 **40/40 非空**、空答案 0；已知既有孤儿数据为 **`qa_record` 12 条、`message_usage` 74 条**（`session_id` 缺失，日期 2026-10-21～11-09，均在**本轮之前**产生），非本次引入、本版本也未删除。

> 注：`after_run.db` 亦已于 2026-11-12 清理删除；上述 40/40 与孤儿数据计数为清理前实测。

---

## §7 回归

| 项 | 命令 | 结果 | 证据 |
|---|---|---|---|
| v2 基线（89 题 = 正 67 + 负 22） | `python src\main.py eval --dataset data\eval_dataset_v2.json` | **89/89 PASS**（正向 100.00%、拒答 100.00%） | `logs/eval_v2_v140.log` |
| H 基线（10 题） | `... --dataset data\eval_dataset_h_v1.json` | **10/10 PASS** | `logs/eval_h_v140.log` |
| L 基线（15 题） | `... --dataset data\eval_dataset_l_v1.json` | **15/15 PASS** | `logs/eval_l_v140.log` |
| 逐题 diff（vs v1.39.1） | `python logs\_diff_v140.py` | **TOTAL changed questions = 0** | `logs/_diff_v140.out.txt` |
| 全量 pytest | `python -m pytest tests -q` | **520 passed, 29 skipped, 2 warnings in 476.07s** | `logs/v140_pytest_full.txt` |
| 前端 build | `npm run build`（`frontend/`） | **退出码 0** | `logs/v140_frontend_build2.txt` |
| E2E（dist） | `E2E_BASE_URL=http://127.0.0.1:8000 pytest tests/e2e -q` | **29 passed in 90.72s** | `logs/v140_e2e_dist.txt` |
| E2E（dev） | `E2E_BASE_URL=http://127.0.0.1:5173 pytest tests/e2e -q` | **29 passed in 87.76s** | `logs/v140_e2e_dev.txt` |

pytest 比 v1.39.1 的 514 passed 多 **6** 条，全部为本轮新增治理用例。

---

## §8 新增测试（`tests/test_db_growth_governance.py`，6 passed）

| 用例 | 覆盖点 |
|---|---|
| `test_growth_config_defaults_are_conservative` | 默认值保守：保留天数/行数=0、`VACUUM` 关、`optimize` 开、检查点裁剪=2 |
| `test_growth_config_env_override` | 环境变量覆盖生效（180 天 / 5 万行 / keep=0 / vacuum=1） |
| `test_cleanup_disabled_by_default_keeps_everything` | **默认清理不删任何数据**（返回全 0，3 条问答全在） |
| `test_cleanup_deletes_only_out_of_window` | 只删窗口外；`confirmed` 记忆保留；窗口内 `pending` 保留；**清理后 `get_history` 仍可读** |
| `test_cleanup_max_rows_keeps_newest` | 行数上限按最旧优先，保留最新 1 条 |
| `test_prune_checkpoints_keeps_latest_state` | 只留最新检查点、`writes` 同步清理、`SqliteSaver.get_tuple` 仍返回最新多轮状态 |

（开发中修复一处测试自身问题：手工插入 `writes.value` 用 `X'00'` 导致 `get_tuple` JSON 解析失败，改为 `b'"ok"'` 后通过。）

---

## §9 未验证 / 边界

> **两条硬边界（先看这两条，同步见交接文档 §0、功能规格 L-03、README 容量警告、`.env.example`）**
>
> - **A. 默认配置下仍是无限增长**：`DB_RETENTION_DAYS=0` / `DB_RETENTION_MAX_ROWS=0` 是「不删数据」的**安全默认**，含义是**清理关闭**，**不是「增长已解决」**——13.6 KB/请求**仍无上限**。1,000 次/天 ≈ **13 MB/天 ≈ 400 MB/月 ≈ 4.8 GB/年**。**上云（阿里云）前必须显式设置 `DB_RETENTION_DAYS`（建议 90）**，否则磁盘终将写满（写满后会话落库/用量统计/检查点全部失败，重启不可恢复）。
> - **B. 检查点裁剪对长对话的影响未验证（残留风险，不是已验证安全）**：**已证** E2E（dist/dev 各 29 passed）与四条基线（89/89、10/10、L 14–15/15 区间）通过、多轮对话不报错、`get_history` 历史回放正常、`SqliteSaver.get_tuple` 能取回最新状态；**未证** 连续 **≥10 轮**长对话中**早期轮次的信息是否仍被正确带入**——`DB_CHECKPOINT_KEEP=2` 只保留最近 2 个检查点，LangGraph 状态回溯的可用深度相应缩短，被裁掉的中间态不可恢复。若后续出现「聊久了忘记前面说过的话」，**优先怀疑此项**；回退方式=把 `DB_CHECKPOINT_KEEP` 调大（4 / 8），代价是每请求字节线性增加。

1. **未做 10 万请求长跑**：增长斜率用 40 请求线性外推，未验证超大库（>1 GB）下 `VACUUM` 时长与锁窗口；按线性估算 1 GB 库 `VACUUM` 约 25–30 s，期间写入会被阻塞（`busy_timeout=5000` 时可能报锁错误）。
2. **`auto_vacuum` 切换已补测（2026-11-10，本机真实库）**：执行 `--enable-auto-vacuum` → `auto_vacuum=2（INCREMENTAL）`，文件 93,069,312 → 92,606,464 B（−0.50%，2.63 s），`freelist 3→0`、`page_count` 22,722→22,609、`integrity_check=ok`、`foreign_key_check` 仍为既有 90 条、各表行数逐表一致；应用冒烟（登录 + SSE 到 `final` + 历史回放）通过。**仍未验证长期碎片行为**：INCREMENTAL 需 `PRAGMA incremental_vacuum` 或定时任务才真正回收，当前未配置定时触发。详见交接文档 §78.7。
3. **WAL 峰值未治理**：本轮只确认 WAL 不在 38.4 KB 内；高并发长连接下 WAL 仍可能涨到数 MB（`wal_autocheckpoint=1000`），未调参。
4. **同一会话稳态未单独压测**：13.6 KB/请求是「每请求新会话」的上限口径；同会话续聊增量更小但**不为 0**（每轮仍写 `qa_record` + 2 个检查点，且检查点随历史变长而变大），**未做 1000 轮同会话实测**，不要拿任一口径做容量承诺。
5. **孤儿数据未清理**：既有 `qa_record` 12 条、`message_usage` 74 条、`memory` 4 条（`session_id` 缺失，合计 90 条 `foreign_key_check` 输出）保留不动；如需清理应单独评审（涉及删除用户数据）。
6. **未修改前端**：无任何前端改动，E2E 仅作为回归。
7. **`KEEP=4 / 8` 的增长为估算**：仅 `KEEP=1`（6,963.2 B/请求）与 `KEEP=2`（13,619.2）有实测；4 / 8 按「每多留 1 个检查点 +6,656 B」线性外推（≈26.9 KB / ≈40 KB），未实跑。`KEEP=8` 已接近关闭裁剪的上限（每轮只产生 8 个检查点）。

---

## §10 变更清单

| 文件 | 变更 |
|---|---|
| `src/config.py` | 新增 6 个治理配置字段 + `KB_DB_PATH` 覆盖 + 环境变量解析（含最小值夹取） |
| `src/db.py` | 新增 v1.40.0 段：`_busy_conn` / `prune_thread_checkpoints` / `cleanup_old_records` / `optimize_db` / `vacuum_db` |
| `src/api/app.py` | lifespan 接入 `optimize` / `cleanup` / `vacuum`（默认仅 optimize，失败不阻断） |
| `src/api/chat.py` | SSE `finally` 中按 `DB_CHECKPOINT_KEEP` 裁剪本 thread 检查点（失败降级） |
| `.env.example` | 新增治理开关段（默认关闭删除类操作） |
| `scripts/db_maintenance.py` | 新增运维脚本（stats/cleanup/prune-checkpoints/vacuum/enable-auto-vacuum） |
| `tests/test_db_growth_governance.py` | 新增 6 条测试 |

**Git 状态**：以上 5 个修改 + 3 个新增文件均**未提交**，等用户确认后再提交。
