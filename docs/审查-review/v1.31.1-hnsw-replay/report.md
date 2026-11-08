# v1.31.1 HNSW 段读取失败定位 + 检索双通道 + 索引回放

> 执行日期：2026-11-08
> 结论口径：中文、结论先行；失败项 / 未验证项 / 推断项分列。
> 关联代码：`src/document/indexer.py`、`src/retrieval/hybrid.py`、`tests/test_weknora_v111.py`

## 0. 结论（一句话）

`Error creating hnsw segment reader: Error loading hnsw index` 的根因是 **chromadb 1.5.9 在本机 Windows 上的 HNSW 元数据持久化缺陷**：写入越过默认同步阈值后，`index_metadata.pickle` 落成 `max_seq_id=None`、`id_to_seq_id` 为空（而 `total_elements_added=2532`、HNSW 二进制齐全），新进程构造 segment reader 时无法回放校验即失败；**不是并发、不是旧索引残留、不是 embedder/导入时序**。修复为集合级 `HNSW_METADATA`（`sync_threshold/batch_size=1e8`，索引常驻 `embeddings_queue`，启动回放），并从坏段无损重建 2532 块。同一轮完成检索层双通道修复，四条基线正向 **65/67 → 67/67**，其余三条不变。

## 1. 现象与触发条件

| 项 | 事实 |
| --- | --- |
| 报错 | `chromadb.errors.InternalError: Error executing plan: Error sending backfill request to compactor: Error constructing hnsw segment reader: Error creating hnsw segment reader: Error loading hnsw index` |
| 触发入口 | 宿主机新进程首次访问 `kb_collection`（`count()` / `build_hybrid_ctx()` / 检索）即失败 |
| 时序 | **同进程内建索引后可读**；换新进程首读必现，故表现为「间歇」 |
| 语料规模 | 修复前 `kb_collection` = 2532 块；小集合 `kb_FAQ_hezk`(2) / `kb_clarify_demo`(6) 从未复发 |

## 2. 复现与排除（先排除三类常见猜测）

复现脚本与原始输出保留在 `logs/_tmp_hnsw_*.log`（属证据产物，临时脚本已清理）。

1. **同步阈值假设（成立）**：3000 条随机向量单进程写入后目录状态异常；50 条（低于默认同步阈值）写入后重开正常。
2. **并发 / 锁假设（排除）**：对坏索引副本单独打开仍失败，单进程无并发、`_system.stop()`、等待 30 s 均无效。
3. **embedder / 导入时序假设（排除）**：`logs/_tmp_hnsw_causal.log` 覆盖 `raw` / `sleep` / `import_only` / `embedder` / `offline_embedder` / `get_then_embedder` 六种时序，各 3 次复现，全部在 **0.1 s 内**同一异常失败——与 embedder 是否构建、是否 import 无关。
4. **旧索引残留假设（排除）**：坏段目录内 HNSW 二进制（`header.bin` / `data_level0.bin` / `length.bin` / `link_lists.bin`）齐全，不是「文件缺失」；副本目录同样失败。

## 3. 根因证据链

关键证据（`logs/_tmp_hnsw_trace.log` / `logs/_tmp_hnsw_state.log`）：

1. 坏段 `9c8181b1-4c83-45de-b749-75d8f53f3979` 的 `header.bin` 元素数为 **2532**，`data_level0.bin` 10,725,552 B、`length.bin` 10,128 B、`link_lists.bin` 22,504 B——二进制是完整的。
2. 同段 `index_metadata.pickle` 解析结果：

   ```
   total_elements_added = 2532
   max_seq_id           = None          ← 异常
   id_to_label          = dict(len=2532)
   label_to_id          = dict(len=2532)
   id_to_seq_id         = dict(len=0)   ← 异常
   ```

3. 段 `max_seq_id`（SQLite 记录）为 2703，而 `embeddings_queue` 已推进到 2711；新进程构造 reader 时以 `pickle.max_seq_id` 为回放起点，`None` + 空 `id_to_seq_id` 导致 HNSW 加载/回放校验失败，异常链固定为 `backfill → constructing hnsw segment reader → creating hnsw segment reader → loading hnsw index`。
4. 同一缺陷在 3000 条随机向量最小复现中稳定出现，50 条稳定不出现——与「默认 `sync_threshold` 触发持久化路径」一致。

**根因判定**：chromadb **1.5.9** 在 Windows 上的 HNSW 元数据持久化缺陷（越过同步阈值后 `max_seq_id` / `id_to_seq_id` 落盘不完整），与业务代码、语料内容、并发访问无关。

## 4. 修复与收口

1. **集合级配置**（`src/document/indexer.py::HNSW_METADATA`，三处 Chroma 构造统一传入）：

   ```python
   HNSW_METADATA = {
       "hnsw:space": "cosine",
       "hnsw:sync_threshold": 100000000,
       "hnsw:batch_size": 100000000,
   }
   ```

   效果：索引不再走有缺陷的同步落盘路径，常驻 `embeddings_queue`；进程启动时回放重建。
2. **无损重建**：从 `chroma_db.bak_v1311_broken` 的坏段直接解析 2532 条向量与元数据，重建 `kb_collection`；自查询 distance≈0，`count=2532`、`build_hybrid_ctx=2532`、`similarity_search` 均正常。
3. **冷启动验证**：新进程连续两次重开，均正常；2532 块回放耗时约 **1 s**（代价，见 §7）。
4. **版本锁死**：`requirements.txt` 改为 `chromadb==1.5.9`，注释写明缺陷与「升级前必须重跑重建 + 四条基线 + 冷启动重开」；`docs/设计-design/数据库设计说明书-database.md` §6.4 同步说明。

## 5. 检索双通道收益（两条掉分修复）

**诊断**：两题都未被拒答；正确答案块的 rerank 裸分很高，但单通道召回排名在 `hybrid_candidate_k=16` 之外，从未进入重排——属「召回丢失」，不是打分或阈值问题。

| 题号 | 问题 | 改前 | 改后 | 手段 |
| --- | --- | --- | --- | --- |
| #33 | 简历文件应该怎么命名？ | 正确块「格式规范」被 `经验仓库/README.md#命名规范` 抢占；正确块单通道排名第 169（向量）/ 第 31（BM25） | 正确块 **top1，rerank 0.8189** | 短问法（≤12 字）标题通道：`文件名 + 章节路径 + 正文` 重建 BM25，查询去疑问词 |
| #47 | Agent 是什么？ | rerank 0.5343 未过 kb 路由阈值，被路由到 web | 正确块 **top1，rerank 0.9720**（「Agent 智能体」块） | 短问法术语对照通道：从语料「英文（中文）」括注提取译名扩展查询，再跑向量 + BM25 |

**实现边界**：

- 仅对 `len(query) <= 12` 的短问法生效（`SHORT_QUERY_MAX_CHARS=12`）；
- `rrf_fuse` 增加 `*extra_channels`，每通道按排名计票，**融合公式与 `rrf_k=60` 不变**；
- `hybrid_candidate_k=16`、`top_k=4`、`refuse_threshold=0.39`、`rerank_refuse_threshold=0.39`、`citation_min_score_ratio=1.0` **全部未改**；
- 标题通道 / 术语表按语料对象缓存（`id(docs)+len(docs)`），只构建一次。

## 6. 四条基线对照（改前 → 改后）

| 基线 | 改前 | 改后 | 变化 |
| --- | --- | --- | --- |
| 正向（v2 67 题） | 65/67 | **67/67（100%）** | +#33 +#47 |
| 负向（v2 22 题） | 22/22 | **22/22（100%）** | 0 |
| H 近域（10 题） | 9/10 | **9/10（90%）** | 0（「简历写作规范文档一共有多少字？」0.4815 未拒，非本轮引入） |
| L 留出（15 题） | 14/15 | **14/15（93.3%）** | 0（「块大小 800→600 依据指标」0.9874 未拒，非本轮引入） |

证据日志：`logs/eval_v2_v1311_after.log`、`logs/eval_h_v1311_after.log`、`logs/eval_l_v1311_after.log`。

## 7. 代价与风险

- **冷启动回放**：每个新进程首次打开 `kb_collection` 需回放 `embeddings_queue` 重建 HNSW，2532 块约 **1 s**；对常驻服务只发生一次（lifespan 内），对 CLI 单次命令可见。
- **内存/磁盘**：索引常驻 queue 日志，`chroma.sqlite3` 体积随写入增长；重建后 55.97 MB（含三库与日志）。
- **升级风险**：`chromadb==1.5.9` 锁死；任何升级都必须重跑「重建 + 四条基线 + 新进程重开」三项，否则可能复发。
- **短问法边界**：仅 ≤12 字触发，长问法仍走原双通道；新增通道只增加候选，不改变拒答判据。

## 8. 失败 / 未验证项

- **失败项**：无（四条基线均达到或高于改前）。
- **未验证项**：
  - H 题「简历写作规范文档一共有多少字？」（0.4815）与 L 题「块大小 800→600 依据指标」（0.9874）仍是既有未拒项，本轮按要求未动判据，未修复。
  - 冷启动 1 s 为单机单次观测，未做多机型/多数据量回归。
- **推断项**：`max_seq_id=None` 的具体写入时序（compactor 何时落 pickle）未深入到 chromadb Rust 源码逐行确认；结论基于可复现的文件状态与异常链，而非上游 commit/issue 对照。
