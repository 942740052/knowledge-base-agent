# 项目指标卡（口径快照：v1.42.0 / 2026-11-12）

> 用途：对外引用（论文 / 汇报 / 评审）时直接抄这张表。**表内每个数字都必须能在「来源」列指到的日志或文件里找到**；没有实跑来源的数字不进来。
> 维护规则：新增指标必须同时写口径与来源；历史数字继续按宽松判据引用，不改历史报告与历史日志。

> ⚠️ **口径警告（引用员工数字前必读）**：`src/main.py eval` 是**单库 + 不过滤可见性**口径（员工题集实测 **125/138**、严格 **124/138**），与下表员工数字**不等价**。员工侧数字必须用 **3 库 + 107 篇已发布可见**链路复跑：`python scripts/run_emp_baseline.py`。两种入口混用会得出错误的回归结论。

## 1. 口径定义

| 口径 | 定义 | 用途 |
|---|---|---|
| **宽松判据** | `passed` = 未拒答 且 topK 中存在 `metadata.section == expected_section` 的块（**只比对节名，不比对文档**） | 历史可比基线；`src/eval/metrics.py` 原判据，v1.42.0 未改动 |
| **严格判据** | `strict_passed` = 未拒答 且 topK 中存在 `source == item.source` **且** `section == expected_section` 的块 | 真实命中；v1.42.0 新增并列字段，**不替换**宽松判据 |
| 分数口径 | hybrid 正常 = rerank `relevance_score`（0~1）；降级 = cosine 相似度；拒答阈值 `rerank_refuse_threshold=0.39`（本轮未改） | 判断「答不答」 |
| NA | 题集未标注 `source`，或该题是负向题（无文档命中概念）→ 严格判据记 `None`，不计入严格判据分母 | 防止用 0 分冒充「严格未命中」 |

> **命名沿革**：v1.42.0 之前称「官方口径」，现统一称「**宽松判据**」；「严格口径」统一称「**严格判据**」。二者判据本身未变——宽松判据仍是 `hit_section` 只比对 `section` 名，严格判据仍要求 `source` + `section` 双命中。`docs/审查-review/` 下的历史审查报告保留旧称「官方口径 / 严格口径」，不做改写，指向的是同一套判据。

## 2. 主指标表（全部为 2026-11-12 实跑）

| 指标 | 数值 | 口径 | 来源（实跑 / 日志） |
|---|---|---|---|
| 员工题集 正向命中率 | **126–127 / 138（本轮 127，92.03%）** | 宽松 | `docs/审查-review/v1.42.0-metrics/emp_baseline_dual_v142.log`；逐题明细 `emp_baseline_result.json`。复现条件：**3 库 + 107 篇已发布可见，脚本 `scripts/run_emp_baseline.py`** |
| 员工题集 正向严格命中率 | **125–126 / 138（本轮 126，91.30%）** | 严格 | 同上（`emp_baseline_result.json` 的 `strict_passed`）；区间来源见 §3.6 |
| 员工题集 拒答正确率 | **16 / 16 = 100%** | 宽松 | 同上 |
| 管理员 v2 正向 | **67 / 67 = 100%** | 宽松 | `docs/审查-review/v1.42.0-metrics/eval_v2_dual_v142.log`（`python src/main.py eval --dataset data/eval_dataset_v2.json`） |
| 管理员 v2 负向 | **22 / 22 = 100%** | 宽松 | 同上 |
| 管理员 v2 正向严格命中率 | **67 / 67 = 100%** | 严格 | `docs/审查-review/v1.42.0-metrics/eval_v2_after_source.log`（2026-11-12 补 `source` 后实跑；分母为 67 道正向题） |
| H 硬负例 拒答正确率 | **10 / 10 = 100%** | 宽松 | `docs/审查-review/v1.42.0-metrics/eval_h_dual_v142.log`（`data/eval_dataset_h_v1.json`） |
| L 长尾负例 拒答正确率 | **15 / 15 = 100%** | 宽松 | `docs/审查-review/v1.42.0-metrics/eval_l_dual_v142.log`（`data/eval_dataset_l_v1.json`） |
| 单元测试 | **531 passed / 29 skipped** | — | 2026-11-13 全量 `pytest -q`（v1.42.1；v1.42.0 基线 528/29 见 `docs/审查-review/v1.42.0-metrics/pytest_all_dual_v142.log`） |
| 语料规模（全量索引） | **127 篇 / 2,540 块** | — | 2026-11-12 直接读 Chroma 三库（`kb_collection` 2,532 / `kb_FAQ_hezk` 2 / `kb_clarify_demo` 6） |
| 已发布（员工可见） | **107 篇 / 2,164 块** | — | 同上；`doc_visibility` 107 行，可见集与索引 source 完全对齐（缺 0 / 幽灵 0） |
| 未发布 | **20 篇 / 376 块** | — | 同上（2,540 − 2,164 = 376） |
| 模板题 rerank 稳定性（Agent） | 三次 **0.4035 / 0.4029 / 0.4052**，目标块均 top1 | rerank | `docs/审查-review/v1.42.0-metrics/stability_template_prefix.txt` |
| 模板题 rerank 稳定性（TodoList） | 三次 **0.5756 / 0.5725 / 0.5756**，目标块均 top1 | rerank | 同上 |

## 3. 必须单列的项

### 3.1 H06 是口径冲突题

H06 在不同历史口径下「该答」与「该拒」的标注解释不一致（v1.41.0 交接 §78.8 记录：剔除后按 9/9 统计）。本轮 H **10/10 全过**，但 **H06 仍单列**，不与其它 9 道混算趋势；引用 H 指标时必须注明这一点。

### 3.2 L 有判定抖动，不宣称稳定满分

L 项历史区间为 **14–15 / 15**（v1.40.1 交接已注明 L9 抖动），本轮实跑 **15/15**。**单次满分不等于稳定**，对外表述用「14–15/15 区间，本轮 15/15」。

### 3.3 模板类改动后 Agent 题余量仅 +0.0129

Agent 定义模板题三次最低 rerank 分 **0.4029**，阈值 **0.39**，余量 **+0.0129**；比改动前的 0.4066 更薄。任何影响候选池（`hybrid_candidate_k` / `RERANK_CANDIDATE_FACTOR`）或重排模型的改动都必须重跑该题。来源：`stability_template_prefix.txt`。

### 3.4 v2 严格判据：补 `source` 后由 NA 转实跑

v2 题集（67 正 + 22 负）的 67 道正向题已于 2026-11-12 回填 `source`（逐题对照索引真实 source 字符串，不许按文件名近似），补后严格判据**实跑 67 / 67 = 100%**，宽松判据同时复跑为 **67 / 67 + 22 / 22**（与补标注前一致）。22 道负向题无答案来源、不标 `source`，仍不进入严格判据（分母仅 67 道正向题），报告中负向行沿用宽松判据的拒答判定。补标注的逐项记录见 §7。

### 3.5 v2 严格判据 100% 只代表 3 篇文档，不代表全库

v2 的 67 道正向题只覆盖 3 篇文档（`AI产品知识库.md` 41 题、`简历写作规范-resume-writing-standard.md` 24 题、`产品发布说明.txt` 2 题）。因此 **v2 严格判据 100% 只反映这 3 篇的节级命中，不能用来表述全库检索准确率**；全库覆盖验证以员工题集为准（138 题覆盖 107 篇已发布文档，每篇至少一题）。来源：`data/eval_dataset_v2.json` 的 `source` 分布（§7）；员工题集见 `emp_baseline_dual_v142.log`。

### 3.6 员工 #28 可答性判定抖动（区间来源）

#28「侧栏 50 条会话（内容高 2758px）后，列表区与底部导航分别被压成多高，元凶是哪个 CSS 值？」走可答性判定（`refuse_signal.by='answerability'`）。**6 次观测仅 1 次通过**：检索侧稳定（目标节固定 rank 2，分数 0.9687–0.9688，三次配置探针差 ≤0.0002），抖动发生在 `judge_answerability` 的结论与 `missing` 字段（一次判 `answerable=True`，其余判 `missing=具体高度值`）。因此员工宽松/严格各留 1 题余量，写成 **126–127/138** 与 **125–126/138**；单轮 127/126 不代表稳定满分。

## 4. 已知弱点（必须与成绩一起引用）

1. **跨文档同名节假通过 1 道**：员工题集「经验文档模板的『五、关联资源』一节要求列出哪三类资源？」——宽松判据判 section 名命中，但 topK 里是其它文档的同名节，目标文档的块不在 top4。这是宽松判据 127 与严格判据 126 的唯一差值。来源：`emp_baseline_dual_v142.log` 的「宽松判据过/严格判据挂」清单。
2. **检索命中但被可答性判定拦下：本轮实测 5 道**（均在员工 138 题集：`create_app(settings_with_tmp_db)`、`侧栏 50 条会话`、`旧指标 block_coverage`、`patch_lines 命中行数`、`pip install -e WinError 32`），`refuse_signal.by='answerability'`，检索里已有本 source 同节块。属判定侧问题，不是召回问题。**口径差异说明**：历史沟通提到「6 道」，本轮双口径实跑只能复核到 5 道；v2 题集 67 道正向题已补 `source`（严格判据 **67 / 67**，负向 22 题仍为 NA），但在 v2 中同样没有复核到第 6 道，故此处按实测写 5，不按历史口径凑 6。来源：`emp_baseline_result.json` 的 `strict_hit=True & passed=False` 记录。
3. **短块重排绝对分偏低**：`04-模板-templates` 31 块字符数 min/中位/max = 18 / 39 / 145（token 9 / 21 / 88），裸送评分 0.17~0.24，低于 0.39 会被直接拒答。来源：`docs/审查-review/v1.42.0-metrics/template_recall_diag.txt`。
4. **模板两篇短文靠文件名门控才召回**：向量通道名次 310 / 710（诊断当次可见语料 2,154 块），BM25 16 / 6；v1.42.0 只改重排送评文本，**未改善向量与 BM25 名次**，候选池一变就可能掉出。来源：`template_rank_diag.txt`。
5. **门控是必要条件**：无门控地把文件名前置时，20 道含模板块的非模板题中有 2 道由通过变失败（employee thread_id、graph 节点 import），因此「问句含『模板』」这条门控不能放宽。来源：`template_fix_sim.txt`。
6. **`产品发布说明.txt` / `.docx` 重复导出，两者都带「正文」节**：同一内容导出了两份（TXT 2 块 / DOCX 1 块），`section` 都是「正文」，宽松判据只比对节名，因此另一份的块也能让 section 判据成立。**本次未造成假通过**：v2 的 2 道发布说明题靠 topK 命中 TXT 版、且严格判据要求 `source == 产品发布说明.txt` 才判过（严格 67/67）；一旦 topK 换成 DOCX 版，严格判据会立刻挂出，可当作重复导出的哨兵。来源：`docs/审查-review/v1.42.0-metrics/v2_source_map.txt` 的 source/section 枚举；`eval_v2_after_source.log`。
7. **`faq.md` 只存在于 `kb_FAQ_hezk`（2 块）**：任何只查 `kb_collection` 的入口都检索不到它。#134「年假天数按累计工作年限如何计算？」在单库入口实测最高分 **0.0441**（直接拒答），三库链路实测 **0.9996** 通过。员工口径必须 3 库，不是可选优化。实测：`logs/_diag/probe_topk.txt`。
8. **不传 `visible` 会把模板文档挤出重排候选**：#118「Agent 定义模板头部要求填写的『Agent 类型』有哪几个可选值？」在不过滤可见性时最高分仅 **0.2236**（目标块掉出 top4），传入 107 篇可见集后 **0.4035** 且目标块 top1（模板前缀生效）。同 §3.3 的余量提示——候选池与可见集任一变化都要重跑该题。实测：`logs/_diag/probe_topk.txt`。

## 5. 现状复核（2026-11-12）

- 版本号：README 与交接文档头部均为 **v1.42.1**（2026-11-13，删除文档同步撤销发布授权）；v1.42.0 复核时 `git log -1` = `docs(eval): v2 题集补 source 标注，严格口径覆盖管理员侧`（`77641c8`）。
- 发布态：**107 篇 / 2,164 块**已发布、**20 篇 / 376 块**未发布、全量 **127 篇 / 2,540 块** —— 与 README「发布授权」小节及本次直接读库结果一致。
- 单测：README 写 **531 passed / 29 skipped**（v1.42.1 全量实跑）；v1.42.0 基线 528/29 与 `pytest_all_dual_v142.log` 一致。
- 未跑项：`vue-tsc + vite build`（本轮无前端改动）。

## 6. 来源清单（`docs/审查-review/v1.42.0-metrics/`，已入库）

| 文件 | 内容 |
|---|---|
| `emp_baseline_dual_v142.log` / `emp_baseline_result.json` | 员工 154 题双口径逐题明细与汇总 |
| `eval_v2_dual_v142.log` | 管理员 v2 89 题双口径（补 `source` 前的 NA 快照） |
| `eval_v2_after_source.log` | 管理员 v2 补 `source` 后复跑（宽松 67/67 + 22/22，严格 67/67） |
| `eval_h_dual_v142.log` / `eval_l_dual_v142.log` | H 10 / L 15 双口径 |
| `pytest_all_dual_v142.log` | 全量单测 |
| `stability_template_prefix.txt` | 两道模板题各 3 次重排分数与名次 |
| `template_recall_diag.txt` / `template_rank_diag.txt` / `template_fix_sim.txt` | 模板召回诊断、全量通道名次、方案模拟 |
| `emp_baseline_result_before_v142.json` | 改动前员工基线（用于 125→127 逐题对比） |

## 7. v2 题集 source 标注记录（2026-11-12）

| 项 | 内容 |
|---|---|
| 范围 | `data/eval_dataset_v2.json` 的 **67 道正向题**；22 道负向题未动（无答案来源，不标 `source`） |
| 标注依据 | 直接读 `kb_collection` 的 `metadata.source` / `metadata.section`，只填索引里真实存在的字符串；**未改题干、未改 `expected_section`、未动阈值与判据** |
| 分布 | `AI产品知识库.md` 41 题、`简历写作规范-resume-writing-standard.md` 24 题、`产品发布说明.txt` 2 题（「正文」节） |
| 校验 | 67 / 67 的 `(source, expected_section)` 对均存在于当前索引块元数据；source 字符串 0 个不存在、0 个按文件名近似 |
| 同名节处理 | 「一、背景」「四、踩坑记录」「五、关联资源」「迭代记录」「正文」在多篇文档同名；按题目实际所问的文档取 source（简历题取简历写作规范、发布说明题取 TXT 样例），不靠文件名相似度猜 |
| 复跑结果 | 宽松判据 **67 / 67 + 22 / 22**（与补标注前完全一致 → 标注未影响宽松判据）、严格判据 **67 / 67**；口径不一致 **0** 道 |
| 来源 | `docs/审查-review/v1.42.0-metrics/eval_v2_after_source.log`；校验与回填输出 `docs/审查-review/v1.42.0-metrics/v2_fill_source.txt` |
