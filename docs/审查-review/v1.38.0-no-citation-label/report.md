# v1.38.0 审查报告：回答来源徽标四类可辨 + `qa_record.route` 持久化

- 日期：2026-11-09
- 范围：`src/db.py`、`src/agent/graph.py`、`frontend/src/views/ChatView.vue`、`frontend/src/layouts/MainLayout.vue`、`tests/e2e/test_frontend_roles.py`、新增 `tests/test_v1380_qa_route.py`
- 结论：**四类徽标一眼可辨；4 处错标已纠正；`route` 迁移对既有 `app.db` 实测通过；四条基线与 v1.37.0 逐题零变化；E2E 脆弱断言改为唯一定位并通过真实容量验证。**

---

## 1 结论摘要

| 项 | 结论 |
|---|---|
| 后端最小改动 | `qa_record.route TEXT` 可空、无默认、无索引；`_ensure_columns` 幂等迁移；`audit_node` 只写已算好的 route |
| 既有库迁移 | 8 列 → 9 列（尾部 `route`）；行数不变；既有记录全 `NULL` |
| 迁移中发现的既有问题 | `idx_qa_session` 等索引条目损坏（历史强杀遗留），`integrity_check` 确认非本次迁移引起，`REINDEX` 后 ok |
| 前端判定 | 引用优先：有 web 引用→联网检索，有引用→知识库依据，零引用再看 route |
| 纠错 | `kb` 空 context、`web` 零来源、`fallback/direct`、`tools` 共 4 处 |
| 真实取证 | HTTP/SSE 四题 + Playwright DOM（四题、8 路径、混排、实时/刷新） |
| 回归 | pytest 510 passed / 29 skipped；build exit 0；E2E dev 29 / dist 29 |
| 四条基线 | v2 89/89、H 10/10、L 15/15；逐题 diff **0 / 0 / 0** |
| 口径 | 阈值 0.39、投票、题面/标注、检索参数、判定规则文本、分支顺序、生成内容**全未改** |

---

## 2 八条「有答案/未作答但零引用」路径的徽标（逐条）

| # | route | 是否有答案 | 改后徽标 | 改动前 | 是否纠正 |
|---|---|---|---|---|---|
| 1 | `fallback` | 有（通用知识） | **无知识库依据（模型通用知识）** | `通用知识 · 知识库未命中`；历史回放曾因零引用显示「未作答」 | 是（文案明确化 + 历史回放修复） |
| 2 | `kb`（空 context 兜底） | 有（「暂不可用」提示） | **未作答 · 知识库暂不可用** | `知识库依据` | **是（核心错标）** |
| 3 | `web`（来源被过滤为空） | 有（无来源说明） | **未作答 · 联网未获可核验来源** | `联网检索` | **是（核心错标）** |
| 4 | `casual` | 有（寒暄） | **闲聊** | `闲聊` | 否（保持） |
| 5 | `tools` | 有（工具结果） | **工具调用 · 无知识库依据** | `工具调用` | 是（明确化） |
| 6 | `direct` | 有（通用对话） | **无知识库依据（模型通用知识）** | `通用对话` | 是（明确化） |
| 7 | `clarify` | 否（追问） | **待补充信息 · 已暂停作答** | 同左 | 否（保持，且不算作答） |
| 8 | `refuse` | 否 | **未作答 · 知识库无相关内容** | 同左 | 否（保持） |

> **由错标变成正确**：#2（`kb` 空 context 曾显示「知识库依据」）、#3（`web` 零来源曾显示「联网检索」）。
> 另 #1、#5、#6 属文案明确化/历史回放修复，不计入「错标」。

---

## 3 后端改动与既有库迁移实测

### 3.1 改动点

| 文件 | 改动 |
|---|---|
| `src/db.py` | DDL `qa_record` 增 `route TEXT`；`_ENRICH_COLUMNS["qa_record"]` 增 `("route","TEXT")`；`save_qa_record(..., route=None)` 写入；`get_history` SELECT 带出 `route` |
| `src/agent/graph.py` | `audit_node` 调 `save_qa_record` 时追加 `route=state["route"]`（3 行） |

`git diff --stat -- src`：

```
 src/agent/graph.py |  3 +++
 src/db.py          | 18 ++++++++++++++----
 2 files changed, 17 insertions(+), 4 deletions(-)
```

**`src` 确实变更**，因此四条基线全部重跑（见 §6），不以「仅持久化」为由免跑。

### 3.2 既有 `app.db` 实测（`logs/v138_migrate.txt`）

| 时点 | 表结构 | 行数 |
|---|---|---|
| 迁移前 | `id, session_id, question, answer, refused, citations, created_at, feedback`（8 列） | 665 |
| 迁移后 | 上述 8 列 + 尾部 `route`（9 列） | 665 |

- `route IS NULL` 计数 **666 > 行数 665**，逻辑矛盾 → `PRAGMA integrity_check` 报 `idx_qa_session`、`sqlite_autoindex_writes_1` 等索引条目损坏。
- 判断：索引损坏由历史上强杀进程遗留，**非本次迁移引起**（迁移仅 `ALTER TABLE ADD COLUMN`）。
- 处理：`REINDEX` 后 `integrity_check = ok`，真实总行数 666，`route` 全为 `NULL`（旧记录未回填，符合方案）。

### 3.3 新旧记录混排的前端表现（真实 DOM）

`logs/v138_dom.txt` 的 `mixed` 段（同一会话内旧 NULL 行 + 新 route 行）：

| 行 | 库里数据 | DOM 徽标 | 说明 |
|---|---|---|---|
| 旧行 1 | `route=NULL`，3 条 kb 引用 | `知识库依据` | 走引用反推，正确 |
| 新行 2 | `route=kb`，3 条 kb 引用 | `知识库依据` | 追加请求受该会话历史记忆/改写影响，最终 route 为 `kb`（未产生 `fallback` 新行） |
| 合成旧行 3 | `route=NULL`、`refused=1`，正文为「知识库中暂无相关内容……（旧版记录示例）」 | `未作答 · 知识库无相关内容` | 旧 `refused=1` 可正确判拒答 |

> 说明：混排场景未能造出「新 `fallback` 行」，因为该旧会话的追加请求被上下文改写为 `kb`；
> 新 `fallback` 行的正确着色改由 §4.2/§4.3 的独立 `v138-fallback` 会话（`route=fallback`、0 引用）证明。

**已知限制（不可恢复）**：v1.38.0 之前写入的 `route=NULL` 且 `refused=0`、零引用的旧 `fallback` 记录，无法与旧 `refuse` 之外的语义精确区分，只能按引用反推；新记录不再有此问题。

---

## 4 前端判定与真实取证

### 4.1 判定函数（引用优先）

```
citations 含 web → 联网检索
citations 非空    → 知识库依据
casual → 闲聊 | clarify → 待补充信息 · 已暂停作答 | refuse → 未作答 · 知识库无相关内容
kb(0 引用) → 未作答 · 知识库暂不可用 | web(0 引用) → 未作答 · 联网未获可核验来源
tools → 工具调用 · 无知识库依据 | 其余(fallback/direct) → 无知识库依据（模型通用知识）
```

历史回放：`h.route` 优先；`NULL` 时 `refused→refuse` / 有 web 引用→web / 有引用→kb / 否则空。

### 4.2 真实 HTTP/SSE 四题（`logs/v138_sse.txt`）

| 题 | thread | route | score | 引用 | answer 摘要 |
|---|---|---|---|---|---|
| kb「什么是大模型幻觉？」 | `v138-kb-dfb2fb39` | `kb` | 0.99964 | 4（全 kb） | 模型幻觉定义 + [1] |
| fallback「红烧肉怎么做？」（agent 7） | `v138-fallback-df83b518` | `fallback` | 0.00026 | 0 | 「知识库中暂无相关内容」+ 通用做法 |
| refuse（agent 3 `strict_kb`） | `v138-refuse-5817beb8` | `refuse` | — | 0 | 严格知识库拒答文案 |
| casual「你好」 | `v138-casual-01115d8d` | `casual` | — | 0 | 「你好！有什么可以帮你的吗？」 |

### 4.3 历史回放 DOM（`logs/v138_dom_four.txt`）

| route | DOM 徽标 | class |
|---|---|---|
| kb | 知识库依据 | `ma-source is-kb` |
| fallback | 无知识库依据（模型通用知识） | `ma-source is-fallback` |
| refuse | 未作答 · 知识库无相关内容 | `ma-source is-refuse` |
| casual | 闲聊 | `ma-source is-casual` |

### 4.4 八条路径 + 实时/刷新（`logs/v138_dom.txt`）

10 条合成记录 DOM 依次为：知识库依据、联网检索、未作答 · 联网未获可核验来源、未作答 · 知识库暂不可用、无知识库依据（模型通用知识）、无知识库依据（模型通用知识）、工具调用 · 无知识库依据、闲聊、待补充信息 · 已暂停作答、未作答 · 知识库无相关内容。

- `route=web` 零来源显示「未作答 · 联网未获可核验来源」，**未出现**「联网检索」，与正文一致。
- `route=kb` 零引用显示「未作答 · 知识库暂不可用」，**未出现**「知识库依据」。
- 实时 `casual` → `闲聊`；刷新后 → `闲聊`（一致）。

---

## 5 E2E 脆弱断言（改断言，不加绕过）

### 5.1 改动

`tests/e2e/test_frontend_roles.py::test_new_session_appears_selected_after_answer`：

- 删除：`before = 会话数`、断言 `after == before + 1`。
- 改为：等待 `.zk-sess[data-sid='<thread>']` 出现；断言 `.zk-sess[data-active='true']` 数量为 1 且 `data-sid == thread`；第二次新建会话后同样断言新 thread 唯一选中。
- 配套：`MainLayout.vue` 会话按钮加 `:data-sid="s.id"`。

### 5.2 真实数据验证（53+ 条）

给 `e2e_emp` 灌入 45 条旧会话（总数 56 > 前端 `limit=50`）后实测（`logs/v138_e2e_capacity_dom.txt`）：

```
[BEFORE] 列表条数 = 50 (DB 56 条, limit=50)
[BEFORE] 首条 = 打招呼问候 | 末条 = E2E容量临时会话-39
[BEFORE] data-active 数 = 0
[ASK] thread = d406467a-1139-4963-84a0-d63c26f54882
[AFTER ] 列表条数 = 50 | 当前 thread 在列表 = True
[AFTER ] data-active 数 = 1 | 命中 sid = d406467a-... | 与 thread 一致 = True
[RELOAD] 列表条数 = 50 | data-active 数 = 1 | 命中 sid = d406467a-...
```

改后单条用例 **PASSED**（8.35s，`logs/v138_e2e_capacity_test.txt`），临时会话已清理（e2e_emp 回到 18 条真实会话）。

**结论**：旧断言在会话 >50 时必挂（`before+1` 不可达）；新断言与会话总数无关，56 条下通过，且刷新后仍唯一。

---

## 6 回归与四条基线

### 6.1 回归

| 项 | 结果 |
|---|---|
| pytest 全量 | **510 passed, 29 skipped**（309.13s，exit 0，`logs/v138_pytest_full.txt`） |
| 前端 build | exit 0（11.10s）；dist 57 个资源，9 条徽标文案 + `is-fallback` 全部命中（`logs/v138_dist_check.txt`） |
| E2E dev（5173） | **29 passed**（55.97s，`logs/v138_e2e_dev.txt`） |
| E2E dist（:8000 托管 dist） | **29 passed**（48.57s，`logs/v138_e2e_dist.txt`） |
| 服务收尾 | 8000 / 5173 已停，端口释放 |

### 6.2 四条基线（`src` 有改动，必须重跑）

| 数据集 | v1.37.0 默认态 | v1.38.0 | 逐题变化 |
|---|---|---|---|
| v2（89 = 正 67 + 负 22） | 89 PASS | 89 PASS（正向 67/67、拒答 22/22） | **0** |
| H（10） | 10 PASS | 10 PASS | **0** |
| L（15） | 15 PASS | 15 PASS | **0** |

`TOTAL changed questions (v1.37.0 -> v1.38.0): 0`（`logs/diff_v138.txt`）。

**边界（必须如实说明）**：评测 CLI 只走「检索 + 拒答/可答性判据」，不消费 `route`、不渲染前端徽标、不覆盖 `web` 兜底分支。因此 **0 变化只证明判定链未被改动，不证明徽标文案正确**；徽标正确性由 §4 的 HTTP/SSE + Playwright DOM 独立承担。

---

## 7 已知限制与证据索引

### 7.1 已知限制

1. 旧记录 `route=NULL`：旧 `fallback`（有答案零引用、未拒答）与旧 `refuse` 无法精确区分，只能反推，属不可恢复的遗留限制。
2. `is-casual` 无独立配色，闲聊使用中性基底，靠文案 + 图标区分四类。
3. 评测基线不覆盖前端徽标与 `web` 兜底分支（见 §6.2）。
4. 迁移过程中发现的索引损坏来自历史强杀进程；本轮已 `REINDEX` 修复，但无法从代码层阻止未来强杀导致的索引不一致。

### 7.2 证据文件（`logs/` 已 gitignored，仅本机留存）

| 文件 | 内容 |
|---|---|
| `v138_migrate.txt` | 迁移前后列名、行数、NULL 计数 |
| `v138_diag.py` / `v138_reindex.py` | 索引损坏诊断与 `REINDEX` |
| `v138_sse.txt` / `.json` | 四题真实 HTTP/SSE |
| `v138_dom_four.txt` / `.json` | 四题历史回放 DOM |
| `v138_dom.txt` / `.json` | 8 路径 + 混排 + 实时/刷新 |
| `v138_e2e_capacity.py` / `v138_e2e_capacity_dom.py` / `.txt` | 56 条会话容量准备 + DOM 取证 |
| `v138_e2e_capacity_test.txt` | 容量压力下改后 E2E 单条结果 |
| `v138_pytest_full.txt` | 全量 pytest |
| `v138_build.txt` / `v138_dist_check.txt` / `.py` | 前端 build 与 dist 文案核对 |
| `eval_v2_v138.log` / `eval_h_v138.log` / `eval_l_v138.log` / `diff_v138.txt` | 四条基线 + 逐题 diff |
| `v138_e2e_dev.txt` / `v138_e2e_dist.txt` | E2E 两态 |
| `v138_e2e_stat.py` | e2e_emp 会话/记录统计 |
