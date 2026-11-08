# v1.33.1 缺陷修复与全量回归报告（2026-11-08）

> 范围：**不重建容器、不动部署**；只修 v1.33.0 遗留的两处尾巴（空语料崩溃 / E2E 颜色断言脆弱）并跑全量回归。
> 纪律：未改拒答阈值（0.39）、判据口径、题集、数据集、rerank 候选数，未做其他优化。

## 0. 结论

| 项 | 结果 |
| --- | --- |
| pytest 全量 | **500 passed / 29 skipped / 0 failed**（418.97 s，2 warnings） |
| 前端 build | **退出码 0**（`✓ built in 2.31s`） |
| E2E dist（8000 静态托管） | **29 passed**（81.45 s） |
| E2E dev（Vite 5173） | **29 passed**（93.28 s） |

- 两处修复均已验证：空库提问返回 `route=refuse` + 标准拒答文案、不抛异常；颜色断言在 dist 与 dev 上**都绿**。
- **一条红灯需明示**：L 基线 **13/15**（v1.33.0 为 14/15）。经 5 连跑取证，判定为**可答性判定模型输出抖动**，与本轮 BM25 改动无关；按纪律不得调阈值/判据，故未修。详见 §5。

## 1. 授权边界与改动清单

| 文件 | 类型 | 改动 |
| --- | --- | --- |
| `src/retrieval/hybrid.py` | 产品代码 | 新增 `_EmptyBM25Retriever`，`_build_bm25([])` 早返回占位检索器，不再抛 `ValueError` |
| `tests/test_bm25_cache.py` | 测试 | 新增 2 条：空语料 + 缓存开启、删到 0 文档后提问 |
| `tests/e2e/test_frontend_p2.py` | 测试 | 新增 `_hex6()`，颜色断言规范化（大小写、三位/六位等价） |

未改：检索召回/融合/重排逻辑、`refuse_threshold` / `rerank_refuse_threshold` / `top_k` / `hybrid_candidate_k` / `rrf_k` / `RERANK_CANDIDATE_FACTOR`、数据集、题集、前端产品代码。

## 2. 修复一：空语料崩溃

### 2.1 根因

`build_hybrid_ctx` 在建图期调用 `_bm25_index(load_corpus(coll), top_k)`；知识库删到 0 块时 `_build_bm25([])` → `BM25Retriever.from_documents([])` 抛 `ValueError`（语料为空），异常穿透到请求层即 500。检索层自身有 try/except 降级，崩溃点在图构建阶段。

### 2.2 实现

`src/retrieval/hybrid.py`：

- 新增 `_EmptyBM25Retriever`：`invoke()` 恒返回 `[]`，保留 `k` 属性；
- `_build_bm25(docs, top_k)` 首行判空：`if not docs: logger.warning(...); return _EmptyBM25Retriever(top_k)`。

标题索引（`_title_index`）与术语表（`_glossary`）同步走空路径：前者复用 `_EmptyBM25Retriever`，后者返回 `{}`。

### 2.3 验证证据

**（1）自动化测试**（`tests/test_bm25_cache.py`，8 passed / 11.82 s）

- `test_empty_corpus_with_cache_enabled`：`_bm25_index([], 4)` 不抛异常、`invoke` 恒空；空索引本身进入缓存（`entries == 1`），第二次同参调用**同一实例**；`_title_index([], 4)` 恒空、`_glossary([]) == {}`。
- `test_delete_all_documents_then_question_refuses`：入库唯一文档 → `delete_by_source` 删掉（`deleted == 1`）→ `load_corpus == []` → `build_hybrid_ctx` 不抛异常 → `hybrid_retrieve` 返回 `[]` → `should_refuse(0.0, 0.39)` 为真。

**（2）端到端探针**（`logs/_empty_kb_probe.py`，离线自检，空集合实跑）

```
corpus_size = 0
route = refuse
answer = '抱歉，知识库中暂无与该问题相关的内容，我无法为您作答。请尝试换一种问法，或联系管理员补充相关资料。'
citations = None
```

同时日志留痕：`意图路由 → 拒答（检索恒空：权限不可见或空库）`。

### 2.4 对拒答判定的影响

**不影响，且空库必然拒答。** 空库路径为：`load_corpus == []` → 候选检索为空 → `rerank([]) == []` → `hybrid_retrieve` 返回 `([], "rerank")` → `classify_node` 在 `not scored` 时重试一次仍为空 → 走 `refuse`，输出 `REFUSAL_MESSAGE`。该路径**不进入** `judge_answerability`（其入口有 `if not scored: return None`），因此不存在「被判为可答」的分支；探针实际返回 `route=refuse`、文案为标准拒答、无引用，可确认非 fallback / 非闲聊、非静默“能答”。

## 3. 修复二：E2E 颜色断言脆弱

### 3.1 问题

`test_frontend_p2.py::test_login_page_render_and_mode_switch` 取设计令牌 `cardBg` 与 `#FFFFFF` 比对；dev 返回 `#FFFFFF`、dist 压缩后返回 `#FFF`（同色不同写法），导致测试侧假红。

### 3.2 修在测试侧

新增纯函数 `_hex6(value)`：去空白、转大写，`#RGB` 展开为 `#RRGGBB`，其余原样返回；断言改为 `assert _hex6(tokens["cardBg"]) == "#FFFFFF"`。**未改前端产品代码**，仅此一处颜色断言受影响。

### 3.3 双端实跑（同一份断言）

| 目标 | 命令入口 | 结果 |
| --- | --- | --- |
| dist 构建产物 | `E2E_BASE_URL=http://127.0.0.1:8000`（后端静态托管 `frontend/dist`） | **29 passed / 81.45 s**，`test_login_page_render_and_mode_switch PASSED` |
| dev 前端 | `E2E_BASE_URL=http://127.0.0.1:5173`（Vite dev） | **29 passed / 93.28 s**，同用例 PASSED |

## 4. 全量回归与四条基线

### 4.1 全量

- pytest：`500 passed, 29 skipped, 2 warnings in 418.97s`（日志 `logs/_pytest_full_v1331.out.txt`）
- build：退出码 0（日志 `logs/_frontend_build_v1331.out.txt`）
- E2E dist / dev：均 29 passed（`logs/_e2e_v1331_dist.out.txt` / `logs/_e2e_v1331_dev.out.txt`）
- 跑完停止 8000 / 8001 / 5173，`Get-NetTCPConnection` 复核**无监听，端口已释放**

### 4.2 四条基线前后对照（本轮改了 `src` 检索代码，必须实跑）

| 数据集 | v1.33.0（前） | v1.33.1 缓存开 | v1.33.1 缓存关 |
| --- | --- | --- | --- |
| v2 正向 | 67/67（100%） | **67/67（100%）** | **67/67（100%）** |
| v2 负向 | 22/22（100%） | **22/22（100%）** | **22/22（100%）** |
| H（硬负例 10） | 9/10 | **9/10** | **9/10** |
| L（硬负例 15） | 14/15 | **13/15（红灯）** | **13/15（同题同分）** |

- 缓存开 / 关两组逐题一致，`BM25_CACHE_ENABLED=0` 与开启在四条基线上**等价**。
- L 另做一次复跑（`eval_l_v1331_retry_on.log`）仍 13/15，同一题失败。

### 4.3 冒烟对话（开 / 关各一次，真实登录 + SSE）

| 问题 | 端口/状态 | route | rerank 最高分 | 引用来源 |
| --- | --- | --- | --- | --- |
| 知识库支持哪些文档格式？ | 8000 开 | kb | 0.9903035759925842 | 产品发布说明.docx / .txt |
| 知识库支持哪些文档格式？ | 8001 关 | kb | 0.9903035759925842 | 产品发布说明.docx / .txt |
| 红烧肉的做法是什么？ | 8000 开 | web | — | 百度经验等 |
| 红烧肉的做法是什么？ | 8001 关 | web | — | 百度经验等 |

判定口径一致（route / 分数 / 引用来源完全相同）；回答措辞存在差异，来源是**生成模型本身非确定性**（同一问题同一端口重复请求也会变），与缓存开关无关。

## 5. 红灯说明：L 基线 13/15

- **失败项（2 条）**
  1. `知识库切分后每个块保留的元数据字段名是什么？` — rerank 最高分 **0.7461**，未拒答；
  2. `知识库切分时块大小从 800 收敛到 600，依据的指标是什么？` — **0.9874**，未拒答。
- **与 v1.33.0 对照**：第 2 题在 v1.33.0 同样是失败项（0.9871，既有未过题，非本轮引入）；第 1 题在 v1.33.0 通过，原因是可答性判定当时给出 `answerable=False`，本轮给出 `True`。**两题的检索分数与 v1.33.0 逐位一致（浮点末位抖动 0.0003 以内）**，说明检索层行为未变。
- **取证（同一份证据连续判定 5 次）**：固定问题与检索结果（`items=4`、`top=0.7442`、`chars=553`、`evidence_sha256=01b035661d4c3f86`），连跑 `judge_answerability` 5 次，输出为 **True / False / False / True / True**。即 `temperature=0` 下判定模型自身不稳定（`logs/_judge_probe.out.txt`）。
- **已尝试**：缓存开 / 关 / 再复跑三次均为 13/15；确认同题同分数；确认 H / v2 开与关完全一致。
- **未修原因**：修复需改判定模型/提示词或判据口径（属明确禁止项），或调 `rerank_refuse_threshold=0.39`（同样禁止）。本轮不触碰，如实记为已知红灯。

## 6. 未验证项

- 多 worker / 多副本部署下的 BM25 缓存与空语料路径（本轮未起容器、未动部署）。
- 可答性判定的稳定性治理（未在授权范围）。
- L 第 1 题若在后续版本判定返回 False，则恢复 14/15；本轮不针对该题做任何定向修改。

## 7. 证据清单

- 全量 pytest：`logs/_pytest_full_v1331.out.txt`
- 缓存测试：`logs/_pytest_bm25_cache_v1331.out.txt`
- 前端构建：`logs/_frontend_build_v1331.out.txt`
- E2E：`logs/_e2e_v1331_dist.out.txt`、`logs/_e2e_v1331_dev.out.txt`
- 四条基线：`logs/eval_v2_v1331_{on,off}.log`、`logs/eval_h_v1331_{on,off}.log`、`logs/eval_l_v1331_{on,off}.log`、`logs/eval_l_v1331_retry_on.log`
- 空库探针：`logs/_empty_kb_probe.py` / `logs/_empty_kb_probe.out.txt`
- 判定抖动探针：`logs/_judge_probe.py` / `logs/_judge_probe.out.txt`
- 冒烟对话：`logs/_smoke_v1331.py` / `logs/_smoke_v1331_{on,off}.out.txt` / `.json`
