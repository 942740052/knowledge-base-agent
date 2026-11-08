# RAG 召回候选截断与统计口径漂移：两个「看起来在答、其实没答全」的缺陷

> 沉淀日期：2026-10-25 ｜ 项目：企业知识库 Agent（RAG + LangGraph） ｜ 版本：v1.9.6
> 关键词：混合检索、RRF（倒数排名融合）、候选截断、rerank（重排）、召回宽度、统计口径、单一口径原则

## 1. 现象：两个不像 Bug 的 Bug

回归测试时遇到两类「回答能出来，但内容不对」的问题：

| 现象 | 用户看到 | 实际 |
|---|---|---|
| 结构题缺章漏节 | 「简历写作规范里推荐的简历结构」只答出第 6、7 部分，score 0.8087 | 正确切片根本没进重排候选集 |
| 统计口径漂移 | 数据分析师答「2 篇 / 17 分块」 | `/api/spaces` 显示 4 篇 / 28 分块 |

两者共同点：**链路没报错、没有异常日志、回答也不是空**，所以很容易被误判成「模型能力不行」或「资料本身没写」。这类问题只能靠**已知答案的对照题**才能挖出来。

## 2. 缺陷一：RRF 融合后固定截前 10

### 2.1 链路回顾

```
query
 ├─ 向量检索 top hybrid_candidate_k（8）
 ├─ BM25(jieba) top hybrid_candidate_k（8）
 ├─ rrf_fuse(vec_hits, bm25_hits, k=60)
 └─ [:10]  ← 硬编码截断
      └─ rerank（bge-reranker-v2-m3）→ top_k=4
```

### 2.2 为什么「向量排第 10」会掉到「融合后排第 18」

RRF 的打分公式：

```
score(d) = Σ_channels 1 / (rrf_k + rank_channel(d))     # rrf_k = 60，rank 从 1 开始
```

- 双通道都命中的块：两项贡献 ≈ `2/61 ≈ 0.0328`
- 只在单通道命中的块：只有一项贡献 ≈ `1/61 ≈ 0.0164`

也就是说，**只在一个通道出现的块，天然只有双通道命中块的一半分**。本项目实测的那条正确切片：

- 向量通道 rank 10 → 贡献 `1/70 ≈ 0.0143`
- BM25 通道未命中 → 无贡献
- 前面挤了 17 条「双通道命中」的块 → 融合后 rank 18

而代码写的是 `[:10]`，**它连重排的门都进不去**。重排模型再强也救不回一个不在候选集里的块。

> 关键认知：`hybrid_candidate_k`（单通道召回数）和「进重排的候选数」是两个独立参数。前者调大、后者写死，等于白调。

### 2.3 修复

```python
# config.py
hybrid_candidate_k: int = 16      # 8 → 16

# retrieval/hybrid.py
RERANK_CANDIDATE_FACTOR = 2
fused = rrf_fuse(vec_hits, bm25_hits, k=cfg.rrf_k)[
    :cfg.hybrid_candidate_k * RERANK_CANDIDATE_FACTOR]   # 原来是 [:10]
```

口径定为「双通道各 k 条 → RRF → 取 2k 进重排」，`api/chat.py` 的 `_INT_RANGES` 上限同步从 16 放到 32，否则前端调到 32 会被 400 拦下。

### 2.4 效果

| 用例 | 修复前 | 修复后 |
|---|---|---|
| 简历结构（快速问答） | 只答第 6、7 部分，0.8087 | 1–7 完整，**0.9214**，引用 4 |
| 同题（严格库） | 同上 | 1–7 完整 + 占比，0.9214 |
| 应届生 vs 1-3 年（深度推理） | `web` 回落「资料未给出」 | **`kb` 0.9584**，结论 + 拆解 + 对比 |

### 2.5 改动时的三处联动（容易漏）

1. `config.py` 的默认值
2. `hybrid.py` 的 `RERANK_CANDIDATE_FACTOR`
3. `api/chat.py` 的 `_INT_RANGES` 上限（参数面板与后端同源，漏改会出现「默认值合法、手动调大被拒」）

## 3. 缺陷二：文档统计口径漂移

### 3.1 根因

`get_doc_stats` 只读 `doc_meta` 表：

- 走 `POST /api/docs` 上传的文档 → 会写 `doc_meta` ✅
- 走 CLI 入库（`main.py` 直接 `load_document → split → add_documents`）→ **不写 `doc_meta`** ❌

结果就是「向量库里有 4 篇，`doc_meta` 只有 2 行」，统计答 2 篇 / 17 块。验证方式很直接：把漏掉的那篇经 API 重新入库，数字立刻从 2/17 变成 3/27 —— 坐实是「按元数据表统计」而不是「按实际索引统计」。

### 3.2 修复：以向量库为主表

```python
def _merge_doc_rows(sources, metas):
    """向量库文档清单 + doc_meta 元数据 → 统计行"""
    rows = []
    for r in sources:                       # 主表：list_sources（Chroma 真实内容）
        m = metas.get(r["source"]) or {}
        rows.append({
            "source": r["source"],
            "chunks": int(r.get("chunks") or 0),
            "status": m.get("status") or "indexed",   # 缺失回退
            "folder_id": m.get("folder_id"),          # 缺失回退 None
        })
    return rows
```

`doc_meta` 降级为**补充表**，只负责「索引状态 / 归属文件夹」这类业务元信息；**「有没有、有多少」永远以向量库为准**。这样 `get_doc_stats` 才与 `/api/docs`、`/api/spaces` 同口径。

### 3.3 判定原则

> 统计类能力的**主表必须是「事实来源」**，不能是「可能没写的辅助表」。
> 辅助表缺行时要能回退（`status` → `indexed`），而不是让整条记录消失。

## 4. 排查模式（可复用）

挖这类「静默错误」的固定套路：

1. **准备已知答案的对照题**：从知识库原文里挑一个多级结构（1–7 条），问「结构是什么」，逐条数输出覆盖了几条；
2. **同题换智能体**：同一问题在快速 / 深度 / 严格库 / 数据分析师各问一遍，对比 `route` 与 `score`——若某一路由直接转 `web` 或拒答，说明该链路候选集有缺口；
3. **打印中间态**：直接调 `hybrid_retrieve()` 拿融合后的排名列表，看正确切片的 `chunk_index` 落在第几名，与截断阈值对比；
4. **口径对账**：任何「统计 / 计数」类回答，都拿同源 API（`/api/spaces`、`/api/docs`）的返回值对一遍，不一致即为口径漂移；
5. **改实现后同步改测试**：旧测试若 patch 的是「DB 路径」，说明它与「只读 SQLite」的旧实现耦合，改实现后会打到真实 Chroma，必须改成 patch 造数函数。

## 5. 测试影响

- `test_doc_stats_reads_doc_meta` → `test_doc_stats_reads_vector_sources`（patch `_doc_stats_rows`，不再依赖真实库）
- 新增 `test_doc_stats_counts_cli_docs_without_meta`：无 `doc_meta` 的 CLI 文档仍计入、`status` 回退 `indexed`
- 范围断言 `hybrid_candidate_k == [4, 32]`
- 全量回归 **158/158**（全离线）

## 6. 结论清单

- [x] 单通道命中块在 RRF 下天然低分，**进重排的候选数必须 ≥ 单通道召回数**，不能硬编码
- [x] `hybrid_candidate_k` / `RERANK_CANDIDATE_FACTOR` / `_INT_RANGES` 三处必须联动
- [x] 统计类工具以「事实来源」为主表，辅助表只做补充并允许缺行回退
- [x] 「能答出来」不等于「答全了」，回归必须准备**已知答案的结构题 + 口径对账题**
- [x] 改实现后先检查测试的耦合点，再动断言，避免测试变成「打到真实库」的隐性慢测
