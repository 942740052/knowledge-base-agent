# v1.33.0 BM25 索引缓存（TTFT 优化第二步）

> 执行日期：2026-11-08
> 结论口径：中文、结论先行；失败项 / 未验证项 / 推断项分列。
> 本轮范围：只做 BM25 缓存（主索引 + 短问法标题索引 + 术语表）。`load_corpus` 复用、图实例复用、`embed_query` LRU、rerank 候选数调参**均未做**。

## 0. 结论速览

| 项 | 结果 |
| --- | --- |
| 短问法 TTFT p50 | **3794.6 ms**（开启）vs **8131.8 ms**（关闭）→ **−4337.2 ms** |
| 长问法 TTFT p50 | **3660.6 ms**（开启）vs **5249.1 ms**（关闭）→ **−1588.5 ms** |
| 四条基线 | 开启 / 关闭完全一致：正向 **67/67**、负向 **22/22**、H **9/10**、L **14/15** |
| 新增失效测试 | `tests/test_bm25_cache.py` **6 passed**（冷启动、入库可见、删除不可见、切库/visible 不串库、开关等价、并发交错） |
| 常驻内存 | 服务器 RSS **525.0 MB**（开）vs **452.4 MB**（关），**+72.6 MB**；LRU 上限 6 项 |
| 全量回归 | pytest **498 passed / 29 skipped**（401.27 s）、前端 build 退出码 0、E2E **29 passed**（81.53 s） |

**收益评价**：短问法收益（−4.34 s）**高于** v1.32.0 诊断给出的 −2.0 s 预估；原因是实测两次重建分别为 2742 ms（主索引）与 2818 ms（标题索引），合计 5.56 s，高于诊断阶段的 842 + 1198~1279 ms 粗估。长问法 −1.59 s 与「约 0.84 s 主索引 + 语料指纹」同量级但更乐观，因关闭态还叠加了请求排队效应。

---

## 1. 问题证据

### 1.1 旧标题缓存「永不命中」的计数日志

v1.32.0 诊断阶段对真实 2532 块语料做 3 次同路径请求（短问法 `什么是大模型幻觉？`），每次 `_build_bm25` 调用 2 次，缓存命中 0 次：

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

来源：`docs/审查-review/v1.32.0-ttft/DIAGNOSIS-fixed-overhead.md` §2。旧键 `(id(docs), len(docs))` 中 `docs` 是每请求新建的 list，地址不可能稳定复用，因此三次请求全部 miss、每次重建。

### 1.2 `id()` 作键的复用风险

`id()` 是对象地址，不是身份：

- **假失败（本轮实测）**：同一逻辑语料每请求新建 list，地址不同 → 永远 miss，缓存形同虚设；
- **假成功（潜在事故）**：旧语料被 GC 后，新 list 可能分配到同一地址且 `len` 相同 → 命中**旧语料的索引**，检索结果与当前库不一致（串库 / 检索到已删除内容）。

因此本轮把 `id()` 从所有缓存键中彻底移除，改为**内容指纹**。

---

## 2. 实现

改动文件：`src/retrieval/hybrid.py`（缓存基础设施）、`src/document/indexer.py`（失效）、`src/api/docs.py`（切片编辑失效）、`tests/test_bm25_cache.py`（新增）。

### 2.1 缓存对象

| 缓存对象 | kind | 说明 |
| --- | --- | --- |
| BM25 主索引 | `bm25_main` | `_build_bm25(corpus, hybrid_candidate_k)`，2532 块单次构建实测 **2742 ms** |
| 短问法标题索引 | `bm25_title` | 文件名 + 章节路径 + 正文重建 BM25，实测 **2818 ms** |
| 术语对照表 | `glossary` | 「英文（中文）」括注提取，实测 **104 ms**（66 条） |

主索引覆盖长/短问法；标题索引只在 ≤12 字时使用，是短问法最大单项收益来源。

### 2.2 缓存键（`_cache_key`）

```python
(
  kind,                    # bm25_main / bm25_title / glossary
  collection_names,        # 由 coll._collection.name 取得，取不到用 "anonymous"
  len(docs),               # 文档数
  sorted(visible) or None, # 可见 source 白名单（排序后）
  top_k,                   # hybrid_candidate_k（术语表固定 0）
  _TOKENIZER_SIGNATURE,    # "jieba-default-dict|filter-space|v1"
  corpus_fingerprint,      # blake2b-128，见下
)
```

`corpus_fingerprint` 覆盖：分词配置签名 + 每个文档**全部 metadata**（key 排序、`str(value)`）+ 正文长度 + 正文。用内容摘要而非 `mtime`/`size`：Chroma 文档不带文件 mtime，且「同大小同时间」的编辑只有内容哈希能识别。实测单次指纹 **52.2–61.0 ms**。

键不含任何对象地址，因此「同语料必命中、语料变化必换键」。

### 2.3 调用点

- `build_hybrid_ctx`（单库）：`return corpus, _bm25_index(corpus, cfg.hybrid_candidate_k, collections=[collection])`——图构建期就命中缓存，单库长问法不再二次哈希。
- `hybrid_retrieve`：`visible` 非空或 `bm25_retriever is None`（多库）或短问法时计算一次指纹，主索引 / 标题索引 / 术语表共用；单库长问法直接复用 `bm25_retriever`，**不重复计算指纹**。
- `_title_index` / `_glossary`：`cache=True` 时走同一稳定键缓存；`cache=False` 仍直接构建（保留对照能力）。

---

## 3. 失效策略（双保险）

| 触发点 | 处理 | 类型 |
| --- | --- | --- |
| `build_index`（全量重建） | `invalidate_bm25_cache("build_index")` | 主动清理 |
| `add_documents`（入库） | 循环结束后 `invalidate_bm25_cache("add_documents")` | 主动清理 |
| `delete_by_source`（删除文档） | 删除成功后 `invalidate_bm25_cache("delete_by_source")` | 主动清理 |
| `reset_collection`（重置集合） | 删除 collection 后 `invalidate_bm25_cache("reset_collection")` | 主动清理 |
| `update_chunk`（切片编辑） | delete+add 成功后 `invalidate_bm25_cache("update_chunk")` | 主动清理 |
| 切换知识库 / 调整 `@mention` 可见范围 | 键内 `collection_names` 与 `sorted(visible)` 不同 | **键天然变化** |
| 跨进程写入 / 未走上述代码路径的改动 | 内容指纹变化 | **键天然变化** |

即：同进程内的写入走**主动清理**（测试断言 `entries == 0`）；跨进程或异常路径靠**指纹换键**兜底，不会命中旧索引。

---

## 4. 并发与内存

### 4.1 锁策略

- 一把模块级 `_CACHE_LOCK`（`threading.Lock`），只保护 `OrderedDict` 的读、`move_to_end`、写、`popitem` 与统计计数；
- **构建在锁外执行**：建索引秒级，持锁会把并发请求串行化。代价是并发首请求可能重复构建一次，但结果确定（同键写入同值），后写覆盖前写不影响正确性；
- 指纹在键内，旧语料索引绝不会被新语料命中。

### 4.2 容量与淘汰

- 默认 `BM25_CACHE_MAX_ENTRIES=6`，最小 1；超出按 LRU（`popitem(last=False)`）淘汰，**不会无限增长**；
- 经验口径：单套「知识库 + 可见范围」最多占 3 项（主 / 标题 / 术语表），6 项 ≈ 2 套组合常驻；
- 多库 / 多租户场景可下调到 2–3，或关闭开关完全回退。

### 4.3 内存实测

`tracemalloc`（2532 块语料，jieba 词典已预热排除）：

| 对象 | heap 增量 | peak 增量 | 说明 |
| --- | --- | --- | --- |
| 主索引 | **12.6 MB** | 17.6 MB | 稀疏倒排 + 文档副本 |
| 标题索引 | **17.0 MB** | 27.6 MB | 拼接后文本更长，占用更高 |
| 术语表 | ~0 MB | 0 MB | 66 条 |
| 合计（一套） | **约 29.6 MB** | — | 单进程 |

真实服务器进程 RSS（`psutil`，跑完 HTTP 基准后）：**开启 525.0 MB / 关闭 452.4 MB，+72.6 MB**（一套主 + 标题索引 + LRU 内其他组合与分配器碎片）。按 6 项上限估算最坏约 **100–150 MB**，属可接受范围。

---

## 5. TTFT 前后（真实 HTTP/SSE 端到端）

### 5.1 口径

- **链路**：`POST /api/auth/login` 取 token → `POST /api/chat`（`text/event-stream`），TTFT = 请求发出到**首条 `event: token`** 到达；不取 `stage`/`meta`。
- **服务**：8000 端口缓存开（`BM25_CACHE_ENABLED=1`）、8001 端口缓存关（`BM25_CACHE_ENABLED=0`），同一份代码、同一份 2532 块索引、同一 `.env`。
- **样本**：每个「问法 × 模式」**N=12** 次有效请求；每种模式先发 **1 次预热**（不计入统计）。
- **顺序**：开/关**交替**发请求，避免供应商侧漂移单向偏置。
- **统计**：numpy `percentile(..., method="linear")`；**无错误样本、无异常值剔除**（4 组 `errors` 均为空）。
- 脚本：`logs/_ttft_http_bench.py`；原始样本：`logs/_ttft_http_bench.out.txt`。

### 5.2 结果

| 问法 | 模式 | n | p50 | p95 | min | max |
| --- | --- | --- | --- | --- | --- | --- |
| 短问法「Agent 是什么？」 | 开 | 12 | **3794.6** | **4616.5** | 3332.7 | 4832.1 |
| 短问法「Agent 是什么？」 | 关 | 12 | **8131.8** | **8813.9** | 7534.3 | 9004.4 |
| 长问法「RAG 的工作流程包括哪些步骤？」 | 开 | 12 | **3660.6** | **4195.3** | 2972.3 | 4278.7 |
| 长问法「RAG 的工作流程包括哪些步骤？」 | 关 | 12 | **5249.1** | **6762.4** | 4916.6 | 7941.6 |

- 短问法 p50 **−4337.2 ms**、p95 **−4197.4 ms**；
- 长问法 p50 **−1588.5 ms**、p95 **−2567.1 ms**。

> 长问法关闭态 max 7941.6 ms 为单次抖动（p95 6762.4 仍明显高于开启态），按要求**保留未剔除**。

### 5.3 与前序预估的差异

| 项 | 诊断预估 | 本轮实测 |
| --- | --- | --- |
| 主索引重建 | ~842 ms | **2742.3 ms**（首建含 2532 块全量 jieba 分词） |
| 标题索引重建 | 1198–1279 ms | **2818.1 ms**（拼接后文本更长） |
| 短问法总收益 | −2040 ms | **−4337 ms** |
| 长问法总收益 | −842 ms | **−1588 ms** |

命中态单次取用：主 / 标题 / 术语表分别 **53.5 / 54.9 / 55.6 ms**，且返回**同一对象**（`same_obj=True`），即命中后不再重建。指纹 52–61 ms 已包含在上述命中耗时内。

---

## 6. 四条基线（开 / 关逐字节一致）

同一代码、同一索引、同一题集，仅切 `BM25_CACHE_ENABLED`：

| 基线 | 开启 | 关闭 | 结论 |
| --- | --- | --- | --- |
| v2 正向（67） | 67/67 = 100% | 67/67 = 100% | 一致 |
| v2 负向（22） | 22/22 = 100% | 22/22 = 100% | 一致 |
| H 硬负例（10） | 9/10 = 90% | 9/10 = 90% | 一致 |
| L 留出（15） | 14/15 = 93.33% | 14/15 = 93.33% | 一致 |

未过题与已知一致（未改判据、未换数据集、未缩题）：

- H：`简历写作规范文档一共有多少字？` 最高分 0.4891 未拒答；
- L：`知识库切分时块大小从 800 收敛到 600，依据的指标是什么？` 最高分 0.9871 未拒答。

证据：`logs/eval_v2_v1330_{on,off}.log`、`logs/eval_h_v1330_{on,off}.log`、`logs/eval_l_v1330_{on,off}.log`（on/off 文件大小分别为 21120/21120、3508/3511、5108/5113 字节，差异仅为日志头部路径/时间）。

---

## 7. 自动化失效测试（`tests/test_bm25_cache.py`，6 passed / 9.95 s）

| 用例 | 断言 | 结果 |
| --- | --- | --- |
| `test_cold_start_then_hit` | 冷启动首请求可检索；miss=1、entries=1；同语料第二次返回**同一对象**、hit=1 | 通过 |
| `test_ingest_invalidates_and_new_content_searchable` | 预热后 `add_documents` → `entries==0`（**主动清理**）；重建后可检索新内容「火星土豆」 | 通过 |
| `test_delete_invalidates_and_content_gone` | 两文档库删除其一 → `entries==0`；重建后检索不到已删内容「量子香蕉」 | 通过 |
| `test_switch_kb_and_visible_do_not_cross` | 库 A/B 不互相召回；`_cache_key` 因 collection 名 / visible 不同而不同；visible 过滤后索引仅含 `a.md` | 通过 |
| `test_switch_off_is_output_equivalent` | 关闭开关后两次返回**不同对象**；主 / 标题 / 术语表输出与开启时**完全一致**；不新增条目 | 通过 |
| `test_concurrent_queries_with_ingest` | 2 个查询线程循环 + 1 个入库线程交错 3 s，无异常；结束后新内容可检索 | 通过 |

> 说明：删除用例构造「两文档库删其一」，避免触发 `_build_bm25([])` 空语料报错（该行为为既有实现，未在本轮改动，列为未覆盖项）。

---

## 8. 全量回归

| 项 | 结果 | 证据 |
| --- | --- | --- |
| 全量 pytest | **498 passed / 29 skipped**（401.27 s） | `logs/_pytest_full_v1330.out.txt` |
| 前端构建 | 退出码 0（仅 chunk >500 kB 警告） | `logs/_frontend_build_v1330.out.txt` |
| 浏览器 E2E | **29 passed**（81.53 s），跑完已停服务 | `logs/e2e_v1330_dev.log` |

E2E 说明：对**构建产物**（`dist`）跑 E2E 时 `test_login_page_render_and_mode_switch` 失败——断言 `cardBg == "#FFFFFF"`，压缩产物为 `#FFF`。源文件 `frontend/src/styles/tokens.css` 仍为 `#FFFFFF`，`frontend/dist` 被 gitignore，判定为**与本次后端改动无关的既有断言脆弱性**；改按项目标准方式（前端 Vite dev :5173 + 后端 :8000）重跑 **29 passed**。**未修改测试、未修改前端**。

---

## 9. 开关用法

| 环境变量 | 默认 | 取值 | 作用 |
| --- | --- | --- | --- |
| `BM25_CACHE_ENABLED` | `1`（开） | `0/false/off/no` 关闭 | 关闭后**每次重建**，与 v1.32.0 行为逐字节等价（同输入同输出） |
| `BM25_CACHE_MAX_ENTRIES` | `6` | 正整数，最小 1 | LRU 容量上限 |

```powershell
# 关闭缓存（回退到旧行为）
$env:BM25_CACHE_ENABLED = '0'

# 多租户场景限制常驻组合数
$env:BM25_CACHE_MAX_ENTRIES = '2'
```

诊断接口（进程内调用，非 HTTP）：

```python
from retrieval.hybrid import bm25_cache_stats
print(bm25_cache_stats())
# {'hit': 3, 'miss': 3, 'evict': 0, 'invalidate': 0, 'entries': 3, 'capacity': 6}
```

---

## 10. 未验证项 / 风险

1. **空语料**：`_build_bm25([])` 报错为既有行为，本轮未改；删除到 0 文档的库仍可能触发。建议后续单独处理（不在本轮授权范围）。
2. **多实例进程**：缓存为**进程内**，多 worker / 容器副本各自一份；跨进程写入由内容指纹换键兜底，但内存按副本数线性增长。未做多实例实测。
3. **指纹成本**：单次 52–61 ms；非 admin（`visible` 非空）路径每请求需算 1 次，短问法 1 次共享给三个对象。收益仍大于成本，但低配机器上该成本占比会上升。
4. **服务器 RSS**：525.0 / 452.4 MB 为单次进程实测（`psutil`），原始探针输出未单独落盘（本轮会话内记录）；`tracemalloc` 的 12.6 + 17.0 MB 已落盘（`logs/_bm25_mem_probe.out.txt`）。
5. **E2E 构建产物口径**：`#FFF` vs `#FFFFFF` 断言失败未修，属既有测试脆弱性；本轮未授权改前端/测试。
6. **长问法关闭态单次抖动**（7941.6 ms）未剔除，属真实样本。

---

## 11. 结论

- 旧缓存键 `(id(docs), len(docs))` 在本轮实测中**三次请求零命中**，且存在地址复用误命中旧语料的真实风险；已彻底移除。
- 新键以「collection 名 + 文档数 + 内容指纹 + visible + 分词配置 + top_k」表达语料真实身份；写入路径主动清理、跨进程靠键天然变化，测试对两者都有断言。
- 短问法 TTFT p50 从 **8131.8 ms** 降至 **3794.6 ms**（**−4337.2 ms**），长问法从 **5249.1 ms** 降至 **3660.6 ms**（**−1588.5 ms**），超出 v1.32.0 的 −2.0 s 预估。
- 四条基线、全量 pytest、前端构建、E2E 全部通过；内存有 LRU 上限，实测单套约 29.6 MB heap。
- 未做项（`load_corpus` 复用、图复用、`embed_query` LRU、rerank 候选数）按授权保持原样。
