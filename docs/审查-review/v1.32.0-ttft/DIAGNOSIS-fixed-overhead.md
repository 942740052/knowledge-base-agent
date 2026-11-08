# TTFT 剩余固定开销：只读诊断报告（v1.32.0，2026-11-08）

> 本轮性质：**只读诊断**。零业务代码改动、零默认值改动、零缓存实现；探针为临时脚本（`logs/_diag_perf.py`，已删除），仅保留原始输出 `logs/diag_perf.log`（`logs/` 已 gitignore）。
> 相关文档：`report.md`（TTFT 三项优化实测）、`CLOSEOUT.md`（闭环清单）。

## 0. 结论

1. **`load_corpus` 每请求必执行**：`build_graph` 每请求调用一次，多库模式下对 3 个 collection 各拉一次全量语料，热态合计 **125–303ms**（冷态 800ms）。
2. **`_build_bm25` 不在图构建里执行，但每次查询执行**：多库上下文 `build_hybrid_ctx_multi` 返回 `(corpus, None)`，BM25 由 `hybrid_retrieve` 惰性构建——长问法 **1 次（~842ms）**，≤12 字短问法 **2 次（主索引 + 标题索引，合计 ~2.0–2.1s）**，每次都无缓存命中。
3. **上一轮 `build_graph ≈1.19s/请求` 不是稳态值**：稳态热态 **281.9ms**（180.5–353.0ms），冷态 **3388.9ms**；1.19s 落在两者之间，属于「embedder 已建、Chroma/语料仍冷」的过渡态单次采样。本轮以热/冷两态分别给出分解。

## 1. 测量口径

| 项 | 说明 |
|---|---|
| 环境 | 本机 Windows，`.venv`，`PYTHONPATH=src`，在线模式（SiliconFlow + Chroma 1.5.9 本地库） |
| 数据 | `kb_collection` 2532 块 / 3 个库拼接 2540 块（含 FAQ 2 + clarify 6） |
| 探针方式 | 进程内 monkeypatch 包裹既有函数（`init_db` / `get_embedder` / `get_collection` / `list_kbs` / `list_doc_meta` / `visible_sources` / `load_corpus` / `_build_bm25` / `build_hybrid_ctx` / `build_skill_prompt` / `get_local_tools`），只计时计数，不改逻辑 |
| 冷态 | 进程内第一次 `build_graph()`（含模块导入、embedder 客户端、Chroma 首开） |
| 热态 | 同进程连续 `build_graph()` × 3 |
| 请求模拟 | 与 chat 端点同路径：`build_hybrid_ctx_multi()` + `hybrid_retrieve(..., visible=None)` × 3，每次前清空计数 |
| 异常值 | 全部保留，不做剔除；同项给出 3 次采样与均值/最大值 |
| 边界 | 仅覆盖免登录/admin（`visible=None`）；非 admin 的 `visible` 过滤路径只做了静态判定，未实测 |

## 2. Q1：`load_corpus` / `_build_bm25` 是否每请求执行

### 2.1 静态调用链（证据）

| 调用点 | 代码位置 | 结论 |
|---|---|---|
| 端点每请求构建图 | `src/api/chat.py:510` `graph = build_graph(cfg, ...)` | 每请求执行一次 |
| 图内构建语料 | `src/agent/graph.py:328-330` `build_hybrid_ctx_multi(get_collections(...), cfg)` | 每请求执行 |
| 多库语料拼接 | `src/retrieval/hybrid.py:293-296` `for coll in collections: corpus.extend(load_corpus(coll))`；`return corpus, None` | `load_corpus` × 库数；**BM25 返回 None** |
| 查询期 BM25 惰性构建 | `src/retrieval/hybrid.py:362` `retriever = bm25_retriever or _build_bm25(all_docs, ...)` | 每查询执行（`bm25_retriever` 恒为 None） |
| 短问法标题索引 | `src/retrieval/hybrid.py:368-372` `_title_index(corpus, ..., cache=visible is None)` | ≤12 字时每查询再构建一次 |
| 非 admin 过滤语料 | `src/retrieval/hybrid.py:357-359` | 每查询按可见范围重建 BM25（`cache=False`，标题索引同样重建） |

### 2.2 计数日志（证据）

```
REQ#1: corpus_ctx=145.7ms query=3626.0ms total=3771.7ms
  retrieval.hybrid._build_bm25       calls=2 total= 2120.6ms
  retrieval.hybrid.load_corpus       calls=3 total=  145.6ms
REQ#2: corpus_ctx=125.8ms query=3405.0ms total=3530.8ms
  retrieval.hybrid._build_bm25       calls=2 total= 2043.6ms
  retrieval.hybrid.load_corpus       calls=3 total=  124.6ms
REQ#3: corpus_ctx=125.3ms query=3473.9ms total=3599.3ms
  retrieval.hybrid._build_bm25       calls=2 total= 2040.6ms
  retrieval.hybrid.load_corpus       calls=3 total=  124.0ms
```

（查询为 10 字短问法 `什么是大模型幻觉？`，故触发标题通道。）

**结论**：`load_corpus` 每请求 3 次；`_build_bm25` 每查询 2 次（长问法 1 次）。**标题索引的缓存从未命中**——缓存键是 `(id(docs), len(docs))`，而 `all_docs` 每请求重建为新 list，地址与长度不稳定，因此等价于"每请求重建"。这是本轮最大的单项固定开销。

## 3. Q2：`build_graph` 分解（毫秒）

### 3.1 热态（连续 3 次，实测）

| 子步骤 | 3 次采样（ms） | 说明 |
|---|---|---|
| `load_corpus` ×3（语料拉取） | 302.9 / 130.0 / 258.2 | 主库 2532 块占绝大部分，两个小库各约 1ms |
| `get_collection` ×3 | 14.6 / 14.9 / 14.0 | 约 5ms/库（Chroma 客户端已热） |
| `db.init_db` + `list_kbs` + `list_doc_meta` | 3.5+3.1+3.4 / 3.5+3.2+3.1 / 4.2+4.7+2.9 | SQLite 读 |
| `build_skill_prompt` | 2.8 / 3.3 / 4.4 | 读 skill 配置 |
| `get_embedder` + `get_chat_model` | 1.5+0.5 / 1.4+0.5 / 2.2+0.7 | 已缓存，仅取实例 |
| **图装配/节点注册/`SqliteSaver`/compile（残差）** | **约 20.2 / 20.7 / 21.1** | 总时长减去以上各项 |
| **合计** | **353.0 / 180.5 / 312.1（均值 281.9）** | |

### 3.2 冷态（进程内首次，实测）

| 子步骤 | ms | 备注 |
|---|---|---|
| `get_embedder` | 1634.7 | 首次创建 SiliconFlow 客户端（TLS/连接池） |
| `get_collection` ×3 | 874.9 | 首次打开 Chroma 持久化目录 + 载入 HNSW |
| `load_corpus` ×3 | 800.0 | 首次全量 `collection.get`（2532 块） |
| `get_chat_model` | 44.8 | 首次构建 |
| DB / skill / 残差 | 约 34 | |
| **合计** | **3388.9** | |

**结论**：`build_graph` 的 1.19s 是过渡态采样，不能当作每请求成本。稳态下**语料拉取占 60%–86%**，图装配与 checkpointer 只占约 21ms（7%）。

## 4. Q3：`similarity_search_with_score` 里 embedding 占比（实测，非推断）

同窗口 3 次采样：

| 步骤 | 采样（ms） |
|---|---|
| `embed_query`（纯网络往返） | 600.9（首次）/ 132.0 / 106.9 |
| `_collection.query(query_embeddings=...)`（纯 ANN） | 10.1 / 4.9 / 3.7 |
| `similarity_search_with_score`（合计） | 119.6 / 114.3 / 112.9 |
| **embedding 占比（合计−ANN）/合计** | **92% / 96% / 97%** |

**结论**：16 候选项的 ANN 只占 4–10ms，**该调用 92%–97% 的时间是 embedding 网络往返**。此前"推断为 embedding 为主"本轮已转为实测结论。

## 5. 每请求固定开销清单（`visible=None`，热态）

| # | 项 | 实测 ms | 来源 | 是否可缓存（仅判断） |
|---|---|---|---|---|
| 1 | 图装配 + 节点注册 + `SqliteSaver` + compile | ~21 | `build_graph` 残差 | 可缓存（进程级图实例） |
| 2 | `get_collection` ×3 | ~14（冷 875） | `build_graph` | 可缓存（进程级） |
| 3 | DB 读取（`init_db`/`list_kbs`/`list_doc_meta`） | ~10 | `build_graph` | 可缓存（短 TTL） |
| 4 | `build_skill_prompt` | ~3–4 | `build_graph` | 可缓存 |
| 5 | `load_corpus` ×3（全量语料） | **125–303（冷 800）** | `build_graph` | 可缓存（语料版本失效） |
| 6 | BM25 主索引（2540 块） | **~842** | `hybrid_retrieve` 惰性 | 可缓存（收益最大） |
| 7 | 标题 BM25（文件名+章节拼接） | **~1198–1279（仅 ≤12 字）** | 短问法通道 | 可缓存（收益最大） |
| 8 | `embed_query` | 107–132（首次 601） | 向量通道 | 否（查询相关）；LRU 可省重复问句 |
| 9 | 纯 ANN 检索（16 候选） | 4–10 | 向量通道 | 否；收益可忽略 |
| 10 | `bm25.invoke` | ~3.7 | BM25 通道 | 否 |
| 11 | Cross-Encoder rerank（32 候选） | ~1050 | `hybrid_retrieve` | 否（缩候选已实测损精度） |
| 12 | 可答性判定 | 470–870；高置信已跳过 | `answerability_node` | 已按 v1.32.0 优化 1 处理 |
| 13 | 生成首 token | 供应商侧，未拆 | LLM | 否 |

**与问题无关、每请求必定发生**的是 #1–#7，合计热态 **约 1.1s（长问法）/ 约 2.3s（短问法）**；其中 #5–#7 占 **97%+**。

## 6. "可缓存但本轮未实施"候选（按收益/风险排序）

| 排序 | 候选 | 预计收益（热态） | 风险 | 未实施原因 |
|---|---|---|---|---|
| 1 | BM25 主索引 + 标题索引按「语料版本 + 可见范围 + 配置」缓存 | −842ms（长问）/ −2040ms（短问） | 中：失效条件必须覆盖入库/删除/@mention/多库开关；缓存键不能用 `id()` | 本轮只做只读诊断；且属行为改动，需单独版本与四条基线 |
| 2 | `load_corpus` + `get_collection` 进程级复用（语料版本号或 corpus mtime 失效） | −125~303ms（冷态首请求 −1.6s） | 中：入库后必须失效，否则检索到旧数据 | 同上 |
| 3 | `build_graph` 图实例复用（配置/工具集/语料版本失效） | −281ms | 中高：`SqliteSaver` 会话隔离、`visible` 与 tools 需按请求重绑 | 同上；需先验证 checkpointer 复用不串会话 |
| 4 | `embed_query` LRU（键=模型+规范化问句） | −107ms，命中率取决于重复问句 | 低 | 收益小（v1.32.0 优化 3 已实测同类缓存 TTFT 仅 −1.7ms） |
| 5 | ANN 调参 / 候选数调整 | 4–10ms | 低 | 收益可忽略；缩候选已实测掉 3 题 |

## 7. 与上一轮数字的差异说明

| 数字 | 上一轮 | 本轮 | 解释 |
|---|---|---|---|
| `build_graph` | ~1.19s/请求 | 热 281.9ms / 冷 3388.9ms | 上一轮为过渡态单次采样；本轮区分冷/热 |
| `_build_bm25` | 1043.5ms | 842.3ms（2532 块） | 语料规模与 jieba 词典预热状态不同；同一量级 |
| `similarity_search_with_score` | 165.9ms | 112.9–119.6ms | 网络抖动；embedding 占比结论一致（92%–97%） |

## 8. 未验证项 / 推断项

- **未验证**：非 admin（`visible` 非空）路径的 BM25 重建成本——静态判定为每查询重建（`cache=False`），但未实测具体毫秒；过滤后语料通常远小于全量，预计低于 842ms。
- **未验证**：真实 HTTP 链路的端到端时序（本轮为进程内同路径调用，不含 FastAPI/SSE 开销）。
- **未验证**：多实例/容器部署下 `get_collection` 与语料缓存的收益是否一致。
- **推断**：`get_embedder` 冷态 1634.7ms 主要花在客户端初始化与 TLS 握手；未用抓包/分段计时证实。
- **风险记录（未改）**：`_title_index` / `_glossary` 的缓存键为 `(id(docs), len(docs))`，依赖对象地址，既可能误命中旧语料，也可能如本轮实测那样永不命中。本轮按要求不动逻辑，仅记录。

## 9. 结论：值不值得优化

**值得，但只在"BM25 + 语料拉取"这一处**：短问法每请求约 **2.0s**、长问法约 **0.84s** 花在每次重建同一份 2540 块语料的索引上，这是 TTFT 中唯一"重复计算同一输入"的大块。相比之下 rerank（~1.05s）、embedding（~110ms）、生成首 token 都是查询相关、不可复用；图装配（21ms）和 ANN（4–10ms）即使归零也无感。

因此后续若继续做 TTFT，正确顺序是 **BM25/语料缓存（高收益、中风险）→ 图复用（中收益、中高风险）→ 其余不值得做**。本轮不实施。
