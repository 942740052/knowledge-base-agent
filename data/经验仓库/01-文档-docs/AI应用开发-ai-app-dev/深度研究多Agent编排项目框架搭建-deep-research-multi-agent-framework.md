# 深度研究多 Agent 编排项目框架搭建

> 创建日期：2026-10-21
> 最后更新：2026-10-21
> 关联模块：AI应用开发 / Agent 编排 / 架构方法论

---

## 一、背景

### 1.1 问题从哪来

做「深度研究 Agent」这类系统时，真正难的不是写检索代码，也不是写报告模板，而是**把一组能力组织成一个能长期演进的系统**。这个系统要同时满足：

- 多 Agent 分工（规划 / 研究 / 验证 / 写作 / 审查），每个 Agent 只干一段；
- 结论可核验（每句话能点回原文）；
- 矛盾不隐藏（多源打架时如实呈现）；
- 多份文档（需求、架构、接口、测试）之间不打架；
- 离线可跑、无密钥也能出结果。

第一次做这类系统时，很容易直接开写代码：先写个检索脚本，再写个 prompt，然后发现「子 Agent 之间传什么格式」没定义、
「冲突要不要展示」没人拍板、「测试怎么写」无从下手。等到有第二个人（或第二个模块）加入时，分叉立刻出现。

### 1.2 这条经验要沉淀什么

**沉淀方法论，不沉淀项目流水账。**具体是七件可迁移的事：

1. 先立「框架规约」再写代码——宪法级文档怎么消除分叉；
2. FR 编号如何全程贯穿、如何成为跨文档对齐的锚；
3. 跨 Agent 数据契约先行怎么落地（schema_version + 校验 + 降级）；
4. 单轮路由 vs 多轮有状态编排的本质差异，以及决策规则怎么写成**可执行规则表**；
5. 离线优先为什么是架构决策而不是测试技巧；
6. 检索源抽象与「Mock 语料要故意植入矛盾」的验证设计；
7. 引用可核验的四件套与反 AI 风 UI 的设计方法。

以及两条「元经验」：项目 A（企业知识库 Agent）的踩坑如何直接规避，以及**经验仓库自身的工作流**该怎么用。

### 1.3 术语约定（首次出现加白话解释）

| 术语 | 白话解释 |
|------|----------|
| **框架规约** | 项目里的「宪法」：一份文档说清定位、技术栈、功能编号、模块依赖、数据契约、设计系统、铁律与门禁，其他文档引用它而不复述它 |
| **FR 编号** | 功能需求编号（Functional Requirement），如 `FR-024`；一经发布永不复用，废弃项保留占位 |
| **数据契约** | 跨模块/跨 Agent 传递时约定的数据结构（字段、类型、版本），双方都按它写 |
| **schema_version** | 数据结构版本号字段；结构变了升版本号，旧数据据此判断能否解析 |
| **单轮路由** | 进来先分类一次，然后走固定分支，全程不回头——像电话接线员 |
| **多轮有状态编排** | 每轮都基于上一轮的实际结果重新决策，可能重规划、可能回退——像项目经理 |
| **Supervisor** | 编排 Agent：不下场干活，只决定「下一步让谁干、干几件、什么时候收工」 |
| **Evidence（证据）** | 一次检索的产物：链接 + 原文摘录 + 一句话要点，是报告的事实底座 |
| **Claim（断言）** | 报告里的一句结论，必须挂到至少一条证据上，否则不允许出现 |
| **Conflict（冲突）** | 两个来源说法矛盾时**显式记录并展示**的一对断言，而不是偷偷挑一个信 |
| **EvidenceGap（证据缺口）** | 计划要的东西但没查到：证据不足 / 只有单一来源 / 来源太弱 |
| **SearchProvider** | 检索源插件接口——换源不改上层代码 |
| **引用四件套** | marker（编号）+ URL + 原文摘录 + 定位符，四样齐了引用才可核验 |
| **降级（degradation）** | 某一级失败时退回更弱的可用形态，产出部分结果而不是整链作废 |
| **ADR** | 架构决策记录——一条决策的「背景 / 选择 / 为什么不选别的 / 后果」 |
| **设计令牌（Design Token）** | 把颜色、字号、间距集中成一份变量表，组件只引用变量不写死值 |

---

## 二、核心经验

### 2.1 先立「框架规约」再写代码：一份宪法级文档消除分叉

**问题**：多 Agent 系统的分叉点极多——角色怎么分、模块谁调谁、Agent 之间传什么、UI 什么风格、什么算完成。
这些决策如果散落在各人的脑子里或各份文档里，等到写第三份设计文档时就已经开始互相矛盾。

**方案**：开工前先写一份**框架规约**（本项目叫《框架规约》），它是**唯一口径来源**，其他文档只引用不复述。

框架规约必须包含十块内容，缺一块就有一类分叉：

| # | 内容块 | 消除的分叉 |
|---|--------|-----------|
| 1 | 项目定位与目标 / **非目标** | "这个功能要不要做"——写死非目标比写目标更省事 |
| 2 | 技术栈与版本、关键选型理由 | "该用 Streamlit 还是原生前端" |
| 3 | **FR 功能清单（编号 + 优先级 + 归属）** | "这个需求算不算已覆盖" |
| 4 | 模块清单 + **依赖方向图** | "谁 import 谁" |
| 5 | 跨 Agent **数据契约清单** | "这个字段叫什么、谁产出谁消费" |
| 6 | 关键接口签名 | "函数返回什么" |
| 7 | 存储设计（表 + 唯一索引 + 状态机） | "数据怎么落、幂等靠什么" |
| 8 | **UI 设计系统**（令牌 + 排版 + 组件 + 红线） | "界面长什么样" |
| 9 | 开发铁律 + 验收门禁 | "什么算做完、能不能跳过" |
| 10 | 变更控制流程 + 术语表 | "改什么算重大变更" |

**引用规则要写死**：其他文档引用规约时写「见《框架规约》§X.Y」，**不得复制粘贴整段**——规约是唯一事实源，复制即产生分叉。

> 这一条几乎决定了项目的成败。一份 700 行的框架规约，比后面十几份设计说明书加起来更值钱：它是所有分叉的裁判。

---

### 2.2 FR 编号全程贯穿：编号一旦发布不复用，编号是跨文档对齐的锚

**FR（功能需求编号）** 是整个项目的对齐锚点。规则：

- **编号一经发布永不复用**；废弃项标 `DEPRECATED` **保留占位**（不能回收，否则历史文档里的引用会指向错误的功能）；
- 编号在 **SRS → 功能规格 → 架构 → HLD → LLD → 数据库 → 接口 → 测试用例 → README → TodoList** 全程贯穿；
- 每个 FR 必须能追到：实现它的模块、验证它的测试用例、描述它的文档章节。

**文档链必须逐级收敛，不能跳步**：

```
功能清单(xlsx) → 需求规格(SRS) → 功能规格 → 系统架构 → 概要设计(HLD)
    → 详细设计(LLD) → 数据库设计 → 接口设计 → Agent编排设计
    → 前端架构 → UI设计规范 → 测试计划 → 测试用例 → 代码实现
```

跳步的典型后果：先写代码后补 LLD，导致函数签名、返回结构与调用方对不上，后面全返工。

**编号为什么是"锚"**：多份文档、多个人、多轮迭代里，唯一稳定不变的是编号。文档改名、章节重排都不影响「FR-024 这个功能」的指代；而"检索源抽象"这种描述性说法会随措辞变化而失配。

> 配套做法：每个 FR 标注**优先级**（高 = MVP 必做 / 中 = 增强 / 低 = 预留本期不做），
> 门禁检查直接查「高优先级项是否全绿」，而不是靠感觉判断完成度。

---

### 2.3 跨 Agent 数据契约先行：结构化对象 + schema_version + 校验重试 ≤3 + 降级保留

**原则**（本项目直接借鉴经验仓库《AI大模型竞赛》的 Schema 驱动规范）：

> Agent 间**只传结构化对象**，不传自由文本；每个对象带 `schema_version`；**Pydantic 校验失败自动重试 ≤ 3 次**；
> 仍失败则降级（保留已完成环节的部分结果，不整链崩溃）。

**为什么不能传自由文本**：自由文本的歧义在下游才爆发，且无法定位是上游写错还是下游理解错。
结构化对象让错误在**边界处**就暴露。

**契约清单长这样**（这是整个系统最重要的一张表）：

| 契约 | 生产者 | 消费者 | 关键字段 |
|------|--------|--------|----------|
| `ResearchPlan` | Planner | Supervisor / Researcher / Writer | schema_version, topic, sub_questions[], created_at |
| `SubQuestion` | Planner | Researcher / Verifier | id, idx, question, rationale, priority, expected_evidence_types[], status |
| `Evidence` | Researcher | Verifier / Writer | schema_version, id, sub_question_id, url, domain, title, quote, snippet, published_at, retrieved_at, source_tier, reliability_score, content_hash |
| `CrossCheckResult` | Verifier | Supervisor / Writer / Reviewer | schema_version, sub_question_id, consistency, supported_claims[], conflicts[], gaps[], verdict |
| `Conflict` | Verifier | Writer / 前端 | id, claim_a, claim_b, evidence_ids[], severity, description, resolution_note |
| `EvidenceGap` | Verifier | Supervisor | sub_question_id, gap_type, detail, suggested_queries[] |
| `Section` | Writer | Writer / Reviewer | id, heading, sub_question_id, body_md, citation_markers[], conflict_notes[], word_count |
| `Citation` | Writer | Reviewer / 前端 | marker, evidence_id, url, quote, locator, source_tier |
| `ReviewReport` | Reviewer | Supervisor / api | verdict(pass/fail), issues[{level, code, target, message}], coverage, citation_integrity |

**通用约定**（写进规约，不可各 Agent 自定）：

- **版本字段**：每个契约顶层必有 `schema_version: str`；破坏性变更升主版本号，向后兼容变更升次版本号；
- **时间**：一律 ISO 8601 带时区（`+08:00`）的字符串；
- **ID**：跨进程/跨表稳定。**注意**：跨阶段反复出现的 ID（子问题、证据、冲突）用**可读短 ID**（`SQ-01` / `EV-001` / `CF-01`），
  因为它要出现在报告正文、章节标题、引用标记里，可读性优先；只有任务/报告这类一次性对象用 UUID4；
- **失败语义**：Agent 失败返回 `status="degraded"` + `partial_result`，**不抛空结果**。

---

### 2.4 单轮路由 vs 多轮有状态编排：Supervisor 的决策必须写成可执行规则表

#### 2.4.1 本质差异

| 维度 | 单轮路由（项目 A：企业知识库 Agent） | 多轮有状态编排（项目 B：深度研究 Agent） |
|------|-----------------------------------|--------------------------------------------|
| 决策次数 | 1 次（入口分类） | N 次（每轮基于上一轮实际结果） |
| 路径 | 静态：意图 → 固定分支 → 结束 | 动态：可加检索、可重规划、可回退、可提前收敛 |
| 状态 | 近似无状态（只有对话历史） | 显式状态机（pending/planning/searching/verifying/writing/reviewing/done/failed/cancelled） |
| 失败处理 | 拒答 / 降级 | 源级失败隔离 + 缺口回补 + 预算耗尽收敛 |
| 成本控制 | 无（一次问答） | 必须有预算（时间/轮次/证据配额），否则会无限检索 |

**一句话**：单轮路由是"接线员"，多轮编排是"项目经理"。

#### 2.4.2 决策规则必须可执行，不能是含糊描述

写「Supervisor 应该根据情况灵活决定是否补充检索」等于没写——不同轮次、不同人会做出不同判断，且无法测试。
正确做法是写成**有序规则表**：按顺序匹配，命中第一条即执行，**不得跳序**。

本项目用的规则表（节选，完整版见《深度研究编排 Agent》）：

| 规则 | 条件 | action | 理由 |
|------|------|--------|------|
| R1 | 任务被取消 | cancel | 硬约束优先 |
| R2 | 预算余量 ≤ 0 | converge | 硬约束优先，带缺口进写作 |
| R3 | 全部检索源失败 | abort | 无证据则不产出空报告 |
| R4 | 尚无研究计划 | plan | 流程起点 |
| R5 | 有计划无证据 | research | 按优先级派发研究员 |
| R6 | 有缺口且预算充足 | research | 针对性补充检索 |
| R7 | 连续 2 轮检索与子问题语义不相关 | replan | 主题偏离，改写子问题 |
| R8 | 存在未验证证据 | verify | 交叉验证 |
| R9 | 一致性达标且无高危冲突 | write | 可以成文 |
| R10 | 报告已生成 | review | 质量门禁 |
| R11 | 审查未通过且预算充足 | write | 带问题清单返工 |
| R12 | 审查未通过且预算耗尽 | converge | 定稿但问题必须显式保留 |

**配套的三张规则**同样要写死：

- **派发数量规则**：`并行研究员数 = min(剩余子问题数, 配置并发数, 预算允许数)`；
  同一子问题多派研究员，仅当该子问题被标记为「高优先级 且 存在争议」；
- **预算余量模型**：`{time_left_seconds, rounds_left, evidence_slots}` 三个维度，派发前先扣减预估消耗；
- **决策留痕**：每轮决策写入 `decision_log`（action + 命中规则 + 一句话理由），供复盘与前端时间线展示。

> 为什么规则表要**有序**：因为决策之间有优先级（硬约束 > 证据完整性 > 覆盖率 > 效率）。
> 有序规则表把"优先级"变成了可执行的匹配顺序，而不是留给 Agent 自由心证。

---

### 2.5 离线优先是架构决策，不是测试技巧

**问题**：一个依赖真实检索源 + 真实 LLM 的系统，测试极难写：没网、没密钥、模型输出不稳定，CI 挂成常态。

**常见的错误做法**：先按在线写完，最后再想办法 mock 一下。结果是注入点藏在代码深处，mock 要改一堆 `if`。

**正解**：**假检索源 / 假模型 / 假向量器的注入点必须在架构层设计**，在线与离线是**两种装配方式**，不是两套代码。

本项目的隔离方式：

| 资源 | 在线 | 离线自检 |
|------|------|----------|
| 业务库 | `app.db` | `app_offline.db` |
| 检索源 | Tavily 等真实源 | `MockSearchProvider`（本地 `data/corpus/`） |
| LLM | DeepSeek | `FakeChatModel`（模板生成 + 确定性输出） |
| 报告导出 | `exports/` | `exports_offline/` |

**关键：在线 / 离线必须物理隔离**——独立库 + 独立目录，**不得靠运行时开关混用同一份数据**。
理由：同一个库混用会导致「离线跑出来的数据污染在线数据」这类难以定位的问题，且回放不可复现。

**离线优先带来的额外收益**：离线模式能跑通 = 测试可写 = CI 可用 = 演示随时可复现。
本项目把「无密钥、无网络时全链路可跑通且结果一致」直接列为**成功判据（北极星指标）之一**。

---

### 2.6 检索源抽象：换源不改上层，单源失败隔离，Mock 语料要故意植入矛盾

#### 2.6.1 检索源抽象接口

```python
class SearchProvider(Protocol):
    name: str
    supports_fetch: bool

    async def search(self, query: str, *, limit: int, lang: str = "zh") -> list[SearchHit]: ...
    async def fetch(self, url: str) -> FetchedDoc | None: ...   # 不支持时返回 None
```

- `SearchHit`：`url, title, snippet, domain, published_at, provider`
- `FetchedDoc`：`url, title, text, published_at, fetched_at`
- **能力声明**：`supports_fetch=False` 的源只提供线索（标题+摘要），正文由其他源或抓取器补——
  这让「假源」可以只实现 `search`，降低 mock 成本；
- **注册表**：`registry.register(provider)` / `registry.search_all(query, limit)` → 并发执行，
  **单源失败隔离**，返回 `(hits, per_provider_errors)`。

#### 2.6.2 降级原则（必须写进规约）

> 任一源失败 → **该源结果丢弃并留痕**，其余源继续；全部源失败 → 任务标记 `failed` 并给出可操作提示，
> **不静默产出空报告**。

#### 2.6.3 Mock 语料要「故意植入矛盾与近重复」

这是离线优先最有价值的一环，也是最容易被忽略的一环。**如果 Mock 语料都是和谐一致的文档，
那么离线测试根本验证不了「冲突检测」和「去重」这两个最难的逻辑**——线上才发现 bug，返工成本极高。

Mock 语料的硬性要求：

| 要求 | 数量 | 验证什么能力 |
|------|------|--------------|
| 至少 3 个主题 × 8 篇模拟网页 | 24 篇 | 检索基本盘 |
| **故意植入的矛盾信息** | ≥ 1 对/主题 | 冲突检测（FR-018）——两个来源对同一事实说法相反 |
| **近重复页面** | ≥ 1 对/主题 | 近重复去重（FR-013）——同稿转载 / 模板化重复 |
| 低质源内容（论坛、个人博客） | ≥ 20% | 来源分级与可靠性评分 |
| 时间跨度 | ≥ 2 年 | 时间衰减与时间范围过滤 |
| 明显不相关内容 | ≥ 10% | 不相关结果必须被丢弃而不是硬凑 |

> 经验：**Mock 语料的设计难度不亚于写实现**。先写「我要能证明哪些能力」，再据此设计语料，
> 而不是随便造几篇看起来像网页的文字。

---

### 2.7 引用可核验是硬指标：四件套 + 悬空引用检测 + 未引用断言拦截

「结论可核验」不是一句口号，要拆成可测的指标：

| 指标 | 目标值 | 口径 |
|------|--------|------|
| **引用可核验率** | 100% | 报告中每条引用都能定位到真实 URL + 原文摘录 |
| **悬空引用数** | 0 | 引用了但证据库中不存在的引用条数 |
| **冲突显式呈现率** | 100% | 多源矛盾点被标注为「存在分歧」而非隐去 |
| **章节覆盖率** | ≥ 90% | 研究计划中的子问题在报告中均有对应章节 |

#### 2.7.1 引用四件套

一条引用必须齐四样：

| 件 | 作用 | 缺失后果 |
|----|------|----------|
| **marker**（`[n]`） | 正文里的锚 | 读者点不回去 |
| **URL** | 原始出处 | 无法验证 |
| **原文摘录（quote）** | 证明原文确实这么写 | 无法排除断章取义 |
| **定位符（locator）** | 章节名 / 段落序号 / 页码 / 时间戳 | 只能全文检索，慢且不可靠 |

> 定位符取不到时写「全文检索定位」并保留摘录——**降级但不省略**。

#### 2.7.2 悬空引用检测（机器可查）

不变量：`Section.body_md` 内出现的每个 `[n]` ⟺ `citation_markers[]` 中存在 ⟺ `Citation[]` 中存在对应 marker ⟺ 引用到的 `evidence_id` 真实存在。

双向检查（缺一不可）：

- **正查**：`citation_markers[]` 里的每个 marker 是否都在 `Citation[]` 中有定义；
- **反查**：正文里出现的每个 `[n]` 是否都在 `citation_markers[]` 中登记；
- **深查**：每个 `Citation.evidence_id` 是否在证据库中存在（否则是悬空引用）。

实现上靠唯一索引兜底：`CREATE UNIQUE INDEX ... ON citation(report_id, marker)`——marker 重复直接被数据库拦住。

#### 2.7.3 未引用断言必须被 Reviewer 拦下

「无引用不落笔」要有人守。审查 Agent 必须检查：

| 检查项 | 判定 |
|--------|------|
| 正文中的事实性断言（数字、时间、结论、对比、因果）是否都有 `[n]` | 缺一个 → issue(level=high) |
| 悬空引用（引用了但证据不存在） | 有一个 → issue(level=high)，直接 fail |
| 未在证据池中的 URL / quote | 有 → issue(level=high) |
| `contested` 的结论是否在正文内联标注了分歧 | 未标注 → issue(level=high) |
| 章节覆盖率（子问题 ↔ 章节） | < 阈值 → issue(level=medium) |
| 措辞越界（把"单一来源"写成"公认"） | 命中 → issue(level=medium) |

---

### 2.8 反 AI 风 UI 的设计方法

「AI 生成的界面」有非常稳定的视觉特征：渐变、发光、玻璃拟态、大圆角、emoji 图标、居中大标题 + 三个功能卡的落地页布局。
**做专业工具就要明确禁止这些。**

#### 2.8.1 三条方法

1. **设计令牌单一来源**：颜色 / 字号 / 间距 / 圆角 / 阴影**只在 `tokens.css` 定义**，组件样式一律 `var(--xxx)`，
   **组件里禁止写死颜色**；
2. **结构与调色分离**：`tokens.css` 只放令牌，`themes.css` 只放主题覆盖，**结构不动、只换值**——
   深浅主题因此天然一致，不存在"暗色模式还得改一遍组件"的问题；
3. **明确的红线清单**：把禁项写进规约，做成评审可勾选的表，而不是靠"注意审美"。

#### 2.8.2 本项目用的红线清单

| 禁止 | 原因 |
|------|------|
| 紫/蓝渐变按钮、发光阴影 | 典型 AI 生成界面特征 |
| 玻璃拟态（`backdrop-filter` + 半透明） | 同上 |
| 圆角胶囊按钮 + 大圆角卡片（> 8px） | 消费级 App 风，非专业工具 |
| emoji 作为功能图标 | 不专业 |
| 大面积渐变 / 大面积色块 | 印刷品质感丢失 |
| 居中大标题 + 副标题 + 三个功能卡的「落地页」布局 | 典型 AI 模板 |
| 纯黑 `#000` 与纯白 `#FFF` | 印刷用近黑 / 纸白更柔和 |
| 多个强调色并存 | 强调色只有一个（赭石），其余靠灰阶 |
| 「✨ 智能分析」这类文案 | 换成中性动词：「生成报告」「交叉验证」 |

#### 2.8.3 令牌样例（墨白 Editorial 学术期刊风）

```css
:root {
  /* 纸墨 */
  --paper:      #FBFAF7;   /* 纸白底 */
  --paper-sunk: #F4F2ED;   /* 下沉面（侧栏/表头/代码块） */
  --ink:        #16161A;   /* 主文字（近黑不纯黑） */
  --ink-70:     #4A4A52;   /* 次级文字 */
  --ink-45:     #86868F;   /* 辅助文字/元信息 */
  --rule:       #E3E0D8;   /* 发丝分隔线 */
  --rule-firm:  #C9C5BA;   /* 强分隔线 */

  /* 强调（克制使用：仅错误/冲突/关键引用） */
  --accent:     #B4472A;   /* 赭石 —— 唯一强调色 */
  --accent-soft:#F6EDE8;
  --ok:         #2F6B4F;   /* 松绿 —— 一致/通过 */
  --warn:       #9A6B12;   /* 琥珀 —— 缺口/弱来源 */

  /* 排版 */
  --font-serif: "Source Serif 4", "Songti SC", "Noto Serif SC", Georgia, serif;
  --font-sans:  "Inter", "PingFang SC", "Noto Serif SC", system-ui, sans-serif;
  --font-mono:  "JetBrains Mono", "SFMono-Regular", Consolas, monospace;

  /* 尺度 */
  --measure: 68ch;         /* 正文行宽 */
  --lh-body: 1.78;
  --lh-tight: 1.28;
  --fs-h1: 40px; --fs-h2: 26px; --fs-h3: 19px;
  --fs-body: 16px; --fs-meta: 13px; --fs-micro: 11px;

  /* 节奏 */
  --sp-1: 4px; --sp-2: 8px; --sp-3: 12px; --sp-4: 16px;
  --sp-5: 24px; --sp-6: 32px; --sp-7: 48px; --sp-8: 64px;

  /* 形态 */
  --radius: 2px;           /* 极小圆角 */
  --radius-lg: 4px;
  --shadow: none;          /* 无阴影体系 */
  --border: 1px solid var(--rule);
}

/* 暗色主题（墨黑版）——同名令牌换值，结构不动 */
[data-theme="dark"] {
  --paper:      #131316;
  --paper-sunk: #1B1B20;
  --ink:        #E8E6E1;
  --ink-70:     #A8A6A1;
  --ink-45:     #74727A;
  --rule:       #2A2A31;
  --rule-firm:  #3A3A43;
  --accent:     #D9704F;
  --accent-soft:#2A1B16;
  --ok:         #6FBF94;
  --warn:       #D2A24C;
}
```

**配套的排版规则**（同一套令牌在不同元素上的用法，写进规约避免各页面自行发挥）：

| 元素 | 规则 |
|------|------|
| H1 报告标题 | 衬线 40px，字重 500，行高 1.15，字距 -0.02em；下方 1px `--rule-firm` 通栏 |
| H2 章节 | 衬线 26px，**前置 mono 章节序号**（`02` + `--ink-45`），上间距 48px |
| 正文 | 无衬线 16px，行高 1.78，最大宽 `--measure`（68ch），段间距 16px |
| 引用标记 `[n]` | mono 12px，上标，`--accent` 色；hover 出现下划线与 tooltip |
| 冲突标注 | 左侧 2px `--accent` 竖线 + `--accent-soft` 底，文首「存在分歧」徽标 |
| 表格 | 无竖线，仅表头下 1px `--rule-firm`；行间 1px `--rule` |
| 卡片 `.card` | **无阴影**，仅 1px `--rule` 边 + 6px 内距 |
| 主按钮 `.btn-primary` | `--ink` 底 + `--paper` 字（**不用强调色做大按钮**，避免 AI 风）；圆角 2px |

#### 2.8.4 交互红线

| 规则 | 说明 |
|------|------|
| 点击引用 → 侧栏显示详情 | URL **必须完整可见，不截断**（截断的 URL 无法核验） |
| 冲突显式呈现 | 报告内内联冲突块 + 独立冲突视图，**不折叠、不隐藏** |
| 执行流实时更新 | SSE 推送，节点逐个点亮；**不自动滚动打断用户** |
| 键盘可达 | 所有交互元素可 Tab 聚焦，焦点环 2px `--ink` |
| 降级可用 | JS 禁用时报告正文仍可读（服务端渲染优先） |

---

### 2.9 项目 A 复用清单：哪些坑可以直接规避

做项目 B 时，**先读项目 A 踩过的坑**，很多是可以直接规避而不是重新踩一遍的：

| A 的坑 | A 的现象 | B 的规避做法 |
|--------|---------|-------------|
| **LangGraph 节点 config 注入** | 节点内拿不到运行时传入的 config（并发/线程配置丢失） | 节点签名统一为 `(state, config)`，config 只经 `RunnableConfig` 入口传，禁止用全局变量旁路 |
| **messages 通道回放** | `stream_mode="messages"` 会把**非生成节点**的 LLM chunk 一起吐出来，拒答文案被吞 | 流式消费时按 `meta["langgraph_node"]` 过滤节点来源；过滤条件与图的节点集合必须一致 |
| **INSERT OR IGNORE 依赖唯一索引** | 没有唯一索引时 `OR IGNORE` 退化为普通 INSERT，重复行无限堆积 | **建表时同步声明唯一索引**，不得事后补：`evidence(task_id, content_hash)`、`citation(report_id, marker)` |
| **PS 5.1 编码** | PowerShell 5.1 的 UTF-8 必带 BOM；中文管道输入乱码 | 配置文件统一 `encoding="utf-8-sig"`；中文管道用 `$env:PYTHONIOENCODING='utf-8'`；长输入用 UTF8 文件中转 |
| **getpass 不能进自动化** | 检测到 TTY 走 `msvcrt` 逐键读，管道喂不进、自动化挂起 | 交互输入不进任何自动化链路；测试统一 monkeypatch；CLI 不加明文密码旁路（安全优先） |
| **MCP async-only** | MCP 工具只有异步接口，同步调用直接报错 | 工具调用层统一 `async`，同步入口用 `asyncio.run` 包装；不写"同步调 MCP"的代码路径 |
| **RAG 拒答/澄清分流判据** | 领域词白名单判"是否已说明对象"会误判 | 判据用**句法位置**（主语区是否为空）而非词表；判据位置钉在"检索命中不足"层，澄清轮**不计入拒答率** |
| **Streamlit 主题令牌** | 组件 DOM 受框架约束，定制需大量 `!important`，控件"塑料感" | 换原生前端 + CSS 变量，**零 `!important`**；令牌单一来源，结构与调色分离 |
| **日志模块级初始化不落文件** | `logging` 在模块级初始化时 handler 没挂上，日志不落文件 | 统一在应用入口初始化日志，写完立刻断言文件存在（单测覆盖） |
| **IDE 自动删未使用 import** | 删掉"看起来没用"的 import，实际是注册副作用 | 副作用型 import 加 `# noqa` + 注释说明，或集中到 `__init__.py` 显式注册 |

> **经验**：A 的每次返工都在 B 里对应一次架构决策。B 省下的不只是时间，更是"当初为什么这么写"的解释成本。
> **做法**：开工前先读 A 的经验文档，把每条坑转成 B 规约里的一条约束（而不是"注意别犯"）。

---

### 2.10 经验仓库自身的工作流

这条经验是关于**沉淀机制本身**的：

| 事项 | 做法 |
|------|------|
| **踩坑必须回写** | 项目里每解决一个坑，当天回写经验文档；不攒到最后——记忆会失真，细节会丢失 |
| **索引手动更新** | ⚠️ **不要运行 `05-工具-tools\重建索引-rebuild-index.ps1`**——该脚本含失效的 E 盘路径，在当前机器（D 盘）上会跑失败或写坏文件。**手动改 `索引-index.md`**：追加表格行 + 改统计数字 + 改顶部"自动生成于"日期 |
| **命名规范** | 一律「中文-英文」连字符：`深度研究编排Agent-deep-research-supervisor-agent.md`；中文在前英文在后，便于排序与检索 |
| **只沉淀可迁移的** | 写方法论与判据，不写项目流水账（"第 3 天做了什么"没有复用价值，"判据放在检索命中层"才有） |
| **Agent 定义与经验文档分离** | Agent 定义 = 可直接粘贴的提示词 + 输入输出契约；经验文档 = 为什么这么设计。前者给机器用，后者给未来的自己看 |
| **术语白话化** | 首次出现的术语加（白话解释），否则半年后的自己也不懂 |
| **结构对齐模板** | Agent 定义严格按「六段式」，经验文档严格按「五段式」，不要自创结构——统一结构才能被快速扫读与对比 |

### 2.11 宪法也要被交叉校验：一致性错误与完备性错误要分两轮抓

「单一事实源」**降低了**文档间的分叉，但**不保证事实源本身正确**。本项目实测把错误分成两类，发现时机完全不同：

| 错误类型 | 特征 | 何时暴露 | 本项目实例 |
|---|---|---|---|
| **一致性错误** | 同一件事在两处写法不同；或算错了数 | **文档侧互校**时（各下游文档互相对齐） | 优先级口径声明 24 项、实为 25 项；引用了不存在的 FR-046；SSE 事件枚举漏 2 种 |
| **完备性错误** | 某处引用了一个从未被定义的东西 | **实现侧反查**时（照着规约写签名 / 建表 / 定状态机） | §7.2 签名用了 `Budget` 等 5 个未定义类型；状态机允许回退却**没定回退次数上限**（死循环风险） |

**结论：文档链的交叉核对至少要跑两轮**——

1. **文档侧互校** → 抓一致性错误（成本低，多人并行）
2. **实现侧反查** → 抓完备性错误（成本高，但致命）

第 2 轮**不必真写代码**：让一个人「照着规约把要建的东西列一遍」（要建哪些表、哪些签名、哪些类型、哪些状态迁移），就能暴露绝大多数完备性缺口。**成本极低，收益极高**。

### 2.12 校验脚本要「可反证」：断言必须能真的拦下问题

写了校验脚本 ≠ 有质量保障。**如果断言写空了，它永远通过，反而给人虚假的安全感**。本项目实测抓到两类「空转断言」：

| 坑 | 现象 | 正解 |
|---|---|---|
| **颜色断言用 hex 字符串比** | `getComputedStyle` **一律**把颜色序列化成 `rgb(180, 71, 42)`——无论 CSS 写 `#B4472A`、`var(--accent)` 还是 `rgb()`。字符串比对 `#B4472A` **在任何实现下都不可能通过** | 断言改为**按 RGB 数值比对**（解析三通道 == 180/71/42），并补 `borderLeftWidth == 2px` 这类**更严**的判据 |
| **正则的负向前瞻被回溯绕过** | `(?!none)` 写在 `\s*` 之后时，正则会回溯让 `\s*` 匹配空串，负向断言失效——`box-shadow: none` 被误报成「有阴影」 | 负向前瞻**紧跟在冒号后**；或干脆**不用正则**，先抓声明再按值过滤 |

**每写一条断言，必须做一次「反向验证」**：故意把被测对象改坏，确认脚本**真的报红**。本项目两次靠这个抓到了自己的错——

```
# 把令牌改回旧值 #86868F 重跑
[对比度-浅色] --ink-45=#86868F on #FBFAF7 = 3.46:1 < 门槛 4.5:1
[对比度-浅色] --warn=#9A6B12 on #FBFAF7 = 4.49:1 < 门槛 4.5:1
退出码 1  ✓（不是空转）
```

### 2.13 设计令牌的对比度必须实测，不能目测

「反 AI 风」与「可访问性」**不是对立面**。把字调灰以营造克制感，恰恰是 AI 生成界面的典型特征（低对比 + 大留白 + 弱层次）；**真正的克制是更少的颜色 + 更准的灰阶**。

本项目 `--ink-45`（辅助文字灰）从定稿到被发现不合格，**经过 3 位同事、约 2 小时、4 份文档**——它一直是「看起来挺灰、挺高级、挺克制」的。实测：

| 主题 | 原值 | 对比度 | 门槛 | 修正后 |
|---|---|---|---|---|
| 浅色（底 `#FBFAF7`） | `#86868F` | 3.46:1 | 4.5:1 | `#6E6E72` → **4.86:1** |
| 暗色（底 `#131316`） | `#74727A` | 3.91:1 | 4.5:1 | `#868690` → **5.15:1** |
| 浅色 `--warn` | `#9A6B12` | 4.49:1 | 4.5:1 | `#966810` → **4.70:1** |

**通则**：

- 正文/主要文字 ≥ **7:1**（AAA）；辅助文字与状态色 ≥ **4.5:1**（AA），**≤13px 的小字必须 AA 及以上**
- **每个令牌双主题各测一次**；改任何颜色都必须重测
- **禁止用降低对比度营造「高级感」**
- 任何「设计令牌表」都该配一张**双主题实测对比度表**作为基线，**改色即重测**——把对比度从「设计感」变成**可机检的工程约束**

> WCAG 相对亮度公式（可直接复制）：
> ```python
> def lum(h):
>     h = h.lstrip("#"); c = [int(h[i:i+2], 16) / 255 for i in (0, 2, 4)]
>     c = [(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c]
>     return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
> def ratio(a, b):
>     la, lb = lum(a), lum(b); hi, lo = max(la, lb), min(la, lb)
>     return (hi + 0.05) / (lo + 0.05)
> ```

### 2.14 文档里的数据必须来自实测，不得转述

本项目测试文档初稿里的语料 id（`A01/B01/C01`）与矛盾数字（`$0.35/M`）**全是凭印象编的**——当时语料还没落盘。语料真正做出来后，**无一与真实数据对得上**。

**通则**：文档中引用的**任何实测值**（id、数字、时间、统计）都必须**跑脚本取真值**，不能照抄他人转述、不能凭印象编写。更新文档前先跑一遍校验脚本，拿到真值再写。

这一条后来被写进了《测试用例说明书》附录 A 的「约束 12」，**约束 12 的正文里直接记录了这段教训的由来**。

### 2.15 已推送的 tag 不可移动：版本号用错了就跳号

`v0.1.0` 在初始骨架提交时**已推送到远端**。框架搭建完成后想复用这个号，Git 报 `tag already exists`。

**通则**：**已推送的 tag 视为不可变**——强制移动会让别人的克隆错乱。打错了就**用下一个版本号**，代价是版本号与阶段的对应关系错开一位（需在 Git 规范里写明）。**远端已有 tag 时，先 `git ls-remote --tags origin` 确认再动手。**

### 2.16 长文档任务要分批落盘

本项目并行产出多份万字级文档时，有 4 位同事**在写到一半时中断**（上下文超限或进程被杀），产出「已写 3 份、还差 3 份」的半成品，需要专门重启一轮补齐。

**通则**：长文档任务**先落盘骨架再扩写**——第一轮把章节骨架 + 关键章节写完并落盘，第二轮再补细节。**不要一次性憋大招**，中断时的损失会小得多。

---

## 三、实践示例

> 以下片段均为**可直接复制**的形态，字段名与本项目契约一致。

### 3.1 SearchProvider 抽象与注册表（换源不改上层）

```python
# src/search/provider.py
from typing import Protocol, Literal
from pydantic import BaseModel, Field

SourceTier = Literal["official", "academic", "media", "forum", "unknown"]


class SearchHit(BaseModel):
    url: str
    title: str
    snippet: str
    domain: str
    published_at: str | None = None
    provider: str


class FetchedDoc(BaseModel):
    url: str
    title: str
    text: str
    published_at: str | None = None
    fetched_at: str


class SearchProvider(Protocol):
    name: str
    supports_fetch: bool

    async def search(self, query: str, *, limit: int, lang: str = "zh") -> list[SearchHit]: ...
    async def fetch(self, url: str) -> FetchedDoc | None: ...
```

```python
# src/search/registry.py —— 单源失败隔离的关键就这一处
import asyncio
from dataclasses import dataclass, field


@dataclass
class ProviderError:
    provider: str
    error_type: str
    message: str


@dataclass
class SearchOutcome:
    hits: list = field(default_factory=list)
    errors: list[ProviderError] = field(default_factory=list)
    failed_all: bool = False


class SearchRegistry:
    def __init__(self) -> None:
        self._providers: list = []

    def register(self, provider) -> None:
        self._providers.append(provider)

    async def search_all(self, query: str, *, limit: int, lang: str = "zh") -> SearchOutcome:
        outcome = SearchOutcome()
        if not self._providers:
            outcome.failed_all = True
            outcome.errors.append(ProviderError("-", "no_provider", "未注册任何检索源"))
            return outcome

        async def _one(p):
            try:
                return p, await p.search(query, limit=limit, lang=lang), None
            except Exception as exc:                       # 源级失败隔离：不抛出，交给上层判断
                return p, [], ProviderError(p.name, type(exc).__name__, str(exc))

        results = await asyncio.gather(*(_one(p) for p in self._providers))

        for provider, hits, err in results:
            if err is not None:
                outcome.errors.append(err)                   # 留痕：失败必须可见
                continue
            outcome.hits.extend(hits)

        outcome.failed_all = len(outcome.errors) == len(self._providers)
        return outcome
```

### 3.2 数据契约与 schema_version（跨 Agent 只传结构化对象）

```python
# src/schemas.py —— 节选：ResearchPlan / SubQuestion / Evidence
from pydantic import BaseModel, Field

SCHEMA_VERSION = "1.0"


class SubQuestion(BaseModel):
    id: str                       # 短 ID：SQ-01（跨阶段反复出现，可读性优先）
    idx: int
    question: str
    rationale: str                # 为什么必须拆它
    priority: Literal["high", "medium", "low"] = "medium"
    expected_evidence_types: list[str] = Field(default_factory=list)
    status: str = "pending"


class ResearchPlan(BaseModel):
    schema_version: str = SCHEMA_VERSION
    topic: str
    sub_questions: list[SubQuestion] = Field(default_factory=list)
    created_at: str               # ISO 8601 带时区


class Evidence(BaseModel):
    schema_version: str = SCHEMA_VERSION
    id: str                       # 短 ID：EV-001
    sub_question_id: str          # 指向 SubQuestion.id
    url: str
    domain: str
    title: str
    claim: str                    # 一句话要点
    quote: str                    # 逐字原文摘录（可核验的地基）
    snippet: str = ""
    published_at: str | None = None
    retrieved_at: str
    source_tier: Literal["official", "academic", "media", "forum", "unknown"] = "unknown"
    reliability_score: float = 0.0
    content_hash: str             # 入库幂等依据（依赖唯一索引）
    confidence: Literal["high", "medium", "low"] = "medium"
```

**校验 + 重试 + 降级**（借鉴竞赛三钳流水线的 Schema 驱动规范）：

```python
# src/schemas.py
import json
from typing import TypeVar
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)
MAX_RETRY = 3                    # 校验失败自动重试上限


def parse_with_retry(model: type[T], raw: str, *, on_degrade=None) -> T:
    """校验失败自动重试 ≤3；仍失败则降级保留部分结果，不抛空结果。"""
    last_err: Exception | None = None
    for _ in range(MAX_RETRY):
        try:
            return model.model_validate_json(raw)
        except ValidationError as exc:
            last_err = exc
    if on_degrade is not None:
        return on_degrade(last_err)      # 降级路径：返回 partial_result
    raise last_err
```

### 3.3 Supervisor 决策规则表片段（可执行，不是描述）

```python
# src/graph/routing.py —— 节选：把规则表落成代码
from dataclasses import dataclass


@dataclass
class Decision:
    action: str                   # plan/research/verify/write/review/replan/converge/abort/cancel
    targets: list[str]           # 子问题 ID / 缺口 ID / 章节 ID
    concurrency: int = 1
    rule: str = ""               # 命中的规则编号，用于留痕
    reason: str = ""             # 决策理由（必须引用具体事实）


def decide(state: "ResearchState") -> Decision:
    """按顺序匹配，命中第一条即执行，不得跳序。"""
    # R1 取消
    if state.cancelled:
        return Decision("cancel", [], rule="R1", reason="收到取消指令，终止流程并保留部分结果")

    # R2 预算耗尽 → 带缺口收敛
    if state.budget.remaining_seconds <= 0 or state.budget.rounds_left <= 0:
        return Decision("converge", state.open_gaps, rule="R2",
                        reason=f"预算耗尽（剩 {state.budget.remaining_seconds}s / "
                               f"{state.budget.rounds_left} 轮），带缺口进入写作并在报告中标注")

    # R3 全部源失败 → 放弃（不产出空报告）
    if state.providers_failed and not state.providers_alive:
        return Decision("abort", [], rule="R3",
                        reason="全部检索源失败，无法产出任何证据；应提示换源/换网络而非输出空报告")

    # R4 尚无计划
    if state.plan is None:
        return Decision("plan", [], rule="R4", reason="尚无研究计划，先拆题")

    # R5 有计划无证据
    if not state.evidences:
        subs = [s.id for s in state.plan.sub_questions if s.status == "pending"]
        n = min(len(subs), state.budget.max_concurrency, state.budget.evidence_slots)
        return Decision("research", subs[:n], concurrency=n, rule="R5",
                        reason=f"计划含 {len(subs)} 个待检索子问题，本轮派发 {n} 个")

    # R6 有缺口且预算充足 → 补充检索
    if state.gaps and state.budget.evidence_slots > 0:
        targets = [g.sub_question_id for g in state.gaps]
        n = min(len(targets), state.budget.max_concurrency, state.budget.evidence_slots)
        return Decision("research", targets[:n], concurrency=n, rule="R6",
                        reason=f"存在 {len(state.gaps)} 条证据缺口（"
                               f"{', '.join(sorted({g.gap_type for g in state.gaps}))}），预算尚余 "
                               f"{state.budget.evidence_slots} 条配额")

    # R7 连续 2 轮与子问题语义不相关 → 重规划
    if state.consecutive_irrelevant_rounds >= 2:
        return Decision("replan", state.irrelevant_sub_ids, rule="R7",
                        reason=f"连续 {state.consecutive_irrelevant_rounds} 轮检索结果与子问题语义不相关，"
                               f"子问题可能偏离主题，改写计划")

    # R8 有未验证证据 → 交叉验证
    if state.unverified_sub_ids:
        return Decision("verify", state.unverified_sub_ids,
                        concurrency=min(len(state.unverified_sub_ids), state.budget.max_concurrency),
                        rule="R8", reason="存在未验证证据，进入交叉验证")

    # R9 一致性达标且无高危冲突 → 成文
    if state.all_verified and not state.has_high_conflict:
        return Decision("write", state.outline_section_ids, rule="R9",
                        reason="各子问题一致性达标且无高危冲突，可进入成文")

    # R10 报告已生成 → 审查
    if state.report is not None:
        return Decision("review", [state.report.id], rule="R10", reason="报告已生成，进入质量门禁")

    # R11 审查未通过且预算充足 → 返工
    if state.review and state.review.verdict == "fail" and state.budget.remaining_seconds > 0:
        return Decision("write", state.outline_section_ids, rule="R11",
                        reason=f"审查未通过（{len(state.review.issues)} 个问题），预算充足，带问题清单返工")

    # R12 审查未通过且预算耗尽 → 定稿但保留问题
    if state.review and state.review.verdict == "fail":
        return Decision("converge", state.outline_section_ids, rule="R12",
                        reason="审查未通过但预算耗尽，定稿并把问题清单显式保留在报告中")

    return Decision("converge", state.outline_section_ids, rule="fallback",
                    reason="未命中任何规则，按保守策略收敛")
```

### 3.4 一致性评分与冲突检测（冲突不隐藏）

```python
# src/evidence/crosscheck.py —— 节选
TIER_WEIGHT = {
    "official": 1.0,
    "academic": 0.9,
    "media": 0.6,
    "forum": 0.4,
    "unknown": 0.2,
}
CONSISTENCY_THRESHOLD = 0.8
MIN_EVIDENCE = 2


def consistency(supported: list, total: int) -> float:
    """consistency = 支持方占比 × 来源权重均值（重复项只计 1 条）"""
    if not total:
        return 0.0
    support_ratio = len(supported) / total
    weight = sum(TIER_WEIGHT.get(e.source_tier, 0.2) for e in supported) / len(supported)
    return round(support_ratio * weight, 2)


def verdict_of(score: float, conflicts: list, evidence_count: int) -> str:
    high_conflict = any(c.severity == "high" for c in conflicts)
    if evidence_count < MIN_EVIDENCE or score < 0.5:
        return "insufficient"
    if score < CONSISTENCY_THRESHOLD or high_conflict:
        return "contested"
    return "confirmed"


def detect_gaps(sub, evidences, deduped) -> list:
    """证据缺口：不足 / 单来源 / 来源太弱 / 预期类型未覆盖"""
    gaps = []
    if len(deduped) < MIN_EVIDENCE:
        gaps.append(Gap(sub.id, "insufficient",
                        f"有效证据仅 {len(deduped)} 条，少于最低要求 {MIN_EVIDENCE} 条",
                        suggested_queries=[f"{sub.question} 实测 数据"]))
    if len(deduped) == 1:
        gaps.append(Gap(sub.id, "single_source", "仅有单一来源，无法交叉验证",
                        suggested_queries=[f"{sub.question} 对比 评测"]))
    if deduped and all(e.source_tier in ("forum", "unknown") for e in deduped):
        gaps.append(Gap(sub.id, "weak_source", "全部证据来自弱来源层级",
                        suggested_queries=[f"{sub.question} 官方文档"]))
    covered = {e.evidence_type for e in deduped}
    missing = set(sub.expected_evidence_types) - covered
    if missing:
        gaps.append(Gap(sub.id, "missing_type", f"预期证据类型未覆盖：{sorted(missing)}",
                        suggested_queries=[f"{sub.question} {t}" for t in missing]))
    return gaps
```

### 3.5 引用四件套与悬空引用检测

```python
# src/report/citations.py —— 节选
import re

MARKER_RE = re.compile(r"\[(\d+)\]")


def build_citations(evidence_list) -> list[Citation]:
    """引用四件套：marker + URL + 摘录 + 定位符"""
    citations = []
    for i, ev in enumerate(evidence_list, start=1):
        citations.append(Citation(
            marker=str(i),
            evidence_id=ev.id,
            url=ev.url,                       # 必须完整，不截断
            quote=ev.quote,                   # 逐字原文摘录
            locator=ev.locator or "全文检索定位",   # 降级但不省略
            source_tier=ev.source_tier,
        ))
    return citations


def check_citation_integrity(body_md: str, citation_markers: list[str],
                             citations: list[Citation], evidence_ids: set[str]) -> list[Issue]:
    """双向 + 深查：正文用到的、登记的、实际存在的，三处必须对齐。"""
    issues = []
    defined = {c.marker for c in citations}
    used = set(MARKER_RE.findall(body_md))
    registered = set(citation_markers)

    for m in sorted(used - defined):
        issues.append(Issue("high", "dangling_marker", f"正文出现引用标记 [{m}] 但引用表中无定义"))
    for m in sorted(registered - used):
        issues.append(Issue("medium", "unused_marker", f"引用标记 [{m}] 已登记但正文未使用"))
    for m in sorted(used - registered):
        issues.append(Issue("high", "unregistered_marker", f"正文引用 [{m}] 未登记到 citation_markers"))
    for c in citations:
        if c.evidence_id not in evidence_ids:
            issues.append(Issue("high", "dangling_citation",
                                f"引用 [{c.marker}] 指向不存在的证据 {c.evidence_id}"))
    return issues
```

### 3.6 唯一索引：幂等的真正依赖

```sql
-- 幂等语义完全依赖唯一约束；建表时同步声明，不得事后补
CREATE UNIQUE INDEX IF NOT EXISTS idx_evidence_task_hash
    ON evidence(task_id, content_hash);

CREATE UNIQUE INDEX IF NOT EXISTS idx_citation_report_marker
    ON citation(report_id, marker);

-- 配套：离线 / 在线物理隔离
--   app.db        （在线业务库）
--   app_offline.db（离线自检库，独立文件）
--   exports/      与 exports_offline/
```

### 3.7 降级链路表片段（每级降级都留痕）

| 级别 | 异常场景 | 检测方式 | 恢复策略 | 最大重试 | 留痕 |
|------|----------|----------|----------|----------|------|
| 源级 | 单个检索源超时/报错 | 捕获异常 | 丢弃该源结果，其余源继续 | 1 | `ProviderError` 记入 `errors[]` |
| 抓取级 | 正文抓取失败但有摘要 | `fetched is None` | 用 snippet 兜底，`confidence=low`，quote 标注 `snippet` | 0 | Evidence.confidence=low |
| 校验级 | 输出不符合 schema | Pydantic 校验失败 | 自动重试；仍失败则降级为 partial_result | 3 | `status="degraded"` + 降级原因 |
| 任务级 | 全部检索源失败 | `failed_all=True` | 任务标记 failed + 可操作提示 | 0 | **不静默产出空报告** |
| 预算级 | 时间/轮次/证据配额耗尽 | 预算余量 ≤ 0 | 收敛进写作，缺口在报告中显式标注 | 0 | 决策留痕 `rule="R2"` |

### 3.8 反 AI 风组件样式（只引用变量，不写死颜色）

```css
/* web/static/css/components.css —— 节选：所有颜色一律 var(--xxx) */
.card {
  background: var(--paper);
  border: var(--border);
  border-radius: var(--radius);
  padding: var(--sp-4) var(--sp-5);
  box-shadow: none;                 /* 无阴影体系 */
}

.btn-primary {
  background: var(--ink);
  color: var(--paper);
  border: 1px solid var(--ink);
  border-radius: var(--radius);      /* 极小圆角，不做胶囊 */
  padding: var(--sp-2) var(--sp-4);
  transition: opacity .15s ease;
}
.btn-primary:hover { opacity: .88; }

.btn-ghost {
  background: transparent;
  color: var(--ink-70);
  border: 1px solid var(--rule);
  border-radius: var(--radius);
}

.chip {                              /* 状态徽标：12px mono + 1px 边 + 同色 8% 底 */
  font: 500 12px/1 var(--font-mono);
  border: 1px solid currentColor;
  border-radius: var(--radius);
  padding: 3px 6px;
}
.chip--ok    { color: var(--ok);    background: color-mix(in srgb, var(--ok) 8%, transparent); }
.chip--warn  { color: var(--warn);  background: color-mix(in srgb, var(--warn) 8%, transparent); }
.chip--conflict { color: var(--accent); background: var(--accent-soft); }

.cite {                              /* 引用标记 [n] */
  font: 500 12px/1 var(--font-mono);
  color: var(--accent);
  vertical-align: super;
  text-decoration: none;
}
.cite:hover { text-decoration: underline; }

.conflict {                          /* 冲突块：不折叠、不隐藏 */
  border-left: 2px solid var(--accent);
  background: var(--accent-soft);
  padding: var(--sp-3) var(--sp-4);
  margin: var(--sp-4) 0;
}
```

### 3.9 Mock 语料目录设计（故意植入矛盾与近重复）

```
data/corpus/
├── rag_framework_2026/          # 主题 1
│   ├── official-langchain-retrieval.md      # official 档
│   ├── official-llamaindex-retrieval.md     # official 档
│   ├── academic-hybrid-bench-2026.md        # academic 档
│   ├── media-rag-benchmark-noise.md         # media 档
│   ├── media-rag-benchmark-noise-copy.md    # ← 近重复（同稿转载，验证去重）
│   ├── forum-chunking-tail-recall.md        # forum 档（弱来源）
│   ├── stale-2023-comparison.md             # ← 超时间范围（验证过滤）
│   └── unrelated-python-web.md              # ← 明显不相关（验证丢弃）
├── agent_orchestration_2026/     # 主题 2（同样 8 篇结构，含 1 对矛盾）
└── llm_cost_2026/                # 主题 3（同样 8 篇结构，含 1 对矛盾）
```

> **每个主题的 8 篇里都固定埋这四类**：矛盾对、近重复对、弱来源、超期/不相关。
> 这样「冲突检出率 / 去重率 / 丢弃正确率」三个指标才能在离线模式下被真正度量。

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 多份设计文档对同一模块的描述逐渐分叉 | 没有单一事实源，各文档各自复述架构细节 | 先写《框架规约》作为宪法；其他文档只写「见《框架规约》§X.Y」，禁止复制整段 |
| 编号被复用，废弃功能的新功能与历史文档对不上 | 编号未规定「发布后不复用」，废弃时直接回收 | 编号一经发布永不复用；废弃项标 `DEPRECATED` 保留占位；每个 FR 必须能追到实现模块与测试用例 |
| Agent 之间传自由文本，下游反复误解上游意图 | 没定义跨 Agent 数据契约，靠 prompt 里的自然语言约定 | 只传结构化对象 + `schema_version`；Pydantic 校验失败重试 ≤3；契约清单写进规约，字段名不各写各的 |
| 契约演进后旧数据无法解析，任务批量失败 | 没有版本字段与迁移策略 | 顶层必有 `schema_version`；破坏性变更升主版本号，向后兼容升次版本号；解析失败走降级而非抛错 |
| Supervisor 的调度决策每次都不一样，无法复盘与测试 | 决策写成"根据情况灵活判断"这类描述 | 决策写成**有序规则表**（R1~R12），命中第一条即执行；每轮决策写留痕（action + 命中规则 + 理由） |
| 编排出现无限检索循环，任务跑几小时不结束 | 没有预算模型 | 预算三维度（时间 / 轮次 / 证据配额）派发前扣减；R2 命中即收敛；派发并发数 ≤ 配置上限 |
| 离线测试写不出来，或写了就要改一堆 `if` | 在线实现写完了才想 mock，注入点藏在深处 | 假检索源 / 假模型 / 假向量器的注入点在**架构层**设计；在线/离线是两种装配方式而非两套代码 |
| 离线跑出来的数据污染在线数据，回放结果不一致 | 在线离线共用同一个库，靠开关切换 | 在线/离线**物理隔离**：独立库（`app.db` / `app_offline.db`）+ 独立目录（`exports/` / `exports_offline/`） |
| 冲突检测逻辑在离线测试里永远不报错，上线才暴露 | Mock 语料都是和谐一致的文档 | Mock 语料**故意植入矛盾对与近重复对**，每个主题各埋 1 对；弱来源、超期、不相关内容也各配一定比例 |
| 报告里的引用点开发现没有对应证据 | 引用只存了 marker 与 URL，没做双向校验 | 引用四件套 + 三重校验：正文用到的 marker ⟺ 已登记 marker ⟺ `Citation` 存在 ⟺ `evidence_id` 真实存在 |
| 引用摘录被改写过，不再是原文，无法核验 | 写作 Agent 自行"润色"摘录 | quote 必须逐字来自原文；审查 Agent 检查摘录是否存在于原文；抓取失败的证据只允许用 snippet 并标 `snippet` |
| 两个来源矛盾，报告里只写了一个 | 写作阶段只拿"排序后的证据"，没拿冲突清单 | 验证 Agent 产出「可写入结论的边界」三分类（确定 / 需标注分歧 / 不可写入）；`contested` 的结论**必须**在正文内联呈现分歧 |
| 写了"据称公认"这类无出处的断言 | 写作 Agent 追求行文流畅，把无证据的概括写顺了 | 「无引用不落笔」写成硬规则；审查 Agent 把"事实性断言缺引用"判为 high 级问题并 fail |
| 查不到证据的地方，用模型记忆补齐了 | 没有"证据不足"的表达方式 | 写作 Agent 允许并要求写「（证据不足：缺少 XXX）」；缺口由 Verifier 产出 `EvidenceGap` |
| 幂等插入变成重复堆积 | `INSERT OR IGNORE` 没有唯一索引时退化为普通 INSERT | 建表时同步声明唯一索引（`evidence(task_id, content_hash)`、`citation(report_id, marker)`），不得事后补 |
| UI 界面一眼"AI 风" | 没有明确红线，全凭审美 | 规约里写死红线清单（禁渐变/发光/玻璃拟态/大圆角/emoji 图标/落地页式布局）；组件样式只引用设计令牌，禁止写死颜色 |
| 深色主题要改一遍组件样式，改到一半漏了 | 结构与调色混在同一份 CSS | 结构与调色分离：`tokens.css` 只放令牌，`themes.css` 只放主题覆盖，同名令牌换值 |
| 经验文档写完后索引没更新，仓库检索不到 | 依赖自动重建索引脚本 | 该脚本含失效的 E 盘路径不可用 → **手动更新 `索引-index.md`**：追加表格行 + 改统计数字 + 改顶部"自动生成于"日期 |
| 半年后回看经验文档，不记得当初为什么这么定 | 只记了做法没记原因 | 经验文档写"问题 → 原因 → 解决方案"三段；踩坑必须当天回写，不攒到最后 |

---

## 五、关联资源

### 5.1 相关 Agent（本文档配套的 5 个 Agent 定义）

| Agent | 角色 | 在本文档中的对应 |
|-------|------|------------------|
| [深度研究编排Agent-deep-research-supervisor-agent](../../02-Agents-agents/深度研究编排Agent-deep-research-supervisor-agent.md) | 编排 | §2.4 决策规则表 R1~R12 |
| [研究规划Agent-planner-agent](../../02-Agents-agents/研究规划Agent-planner-agent.md) | 其他 | §2.2 FR 编号 / §2.3 契约 |
| [信息研究Agent-researcher-agent](../../02-Agents-agents/信息研究Agent-researcher-agent.md) | 其他 | §2.6 检索源抽象与 Mock 语料 |
| [交叉验证Agent-verifier-agent](../../02-Agents-agents/交叉验证Agent-verifier-agent.md) | 其他 | §2.7 冲突显式化 |
| [报告写作Agent-writer-agent](../../02-Agents-agents/报告写作Agent-writer-agent.md) | 其他 | §2.7 引用四件套 / 无引用不落笔 |

> 与既有 Agent 的关系：本文档的「编排 Agent / 子 Agent」模式沿用仓库既有的
> [CodeReview编排Agent](../../02-Agents-agents/CodeReview编排Agent-code-review-orchestrator.md)、
> [求职编排Agent](../../02-Agents-agents/求职编排Agent-job-hunting-orchestrator-agent.md)、
> [项目护航Agent](../../02-Agents-agents/项目护航Agent-project-guardian-agent.md) 的协作约定（子 Agent 不互调、统一由编排 Agent 调度）。

### 5.2 相关文档（经验仓库内）

- [AI大模型创新应用大赛项目经验](../AI大模型竞赛-ai-model-competition/AI大模型创新应用大赛项目经验-ai-model-competition-experience.md)
  —— §2.3 数据契约的来源（Schema 驱动规范、三钳流水线、异常矩阵与降级链路）
- [LangGraph流式输出与CLI自动化坑三则](./LangGraph流式输出与CLI自动化坑三则-langgraph-stream-cli-automation.md)
  —— §2.9 复用清单中 messages 通道回放 / getpass / INSERT OR IGNORE 三坑
- [LangGraph节点config注入坑](./LangGraph节点config注入坑-langgraph-config-injection.md) —— §2.9 config 注入规避
- [RAG拒答与澄清分流判据设计](./RAG拒答与澄清分流判据设计-rag-refuse-clarify-routing.md) —— §2.9 判据位置与白话化
- [SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引](../通用开发-task-dev/SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引-insert-or-ignore-unique-index.md) —— §3.6 唯一索引
- [PowerShell5编码坑全集](../通用开发-task-dev/PowerShell5编码坑全集-ps5-encoding-pitfalls.md) —— §2.9 PS 5.1 编码

### 5.3 相关模板与工具

- 经验文档模板：[经验文档-模板-experience-template.md](../../04-模板-templates/经验文档-模板-experience-template.md)
- Agent 定义模板：[Agent定义-模板-agent-definition-template.md](../../04-模板-templates/Agent定义-模板-agent-definition-template.md)
- 创建经验文档：[创建经验文档-create-experience.ps1](../../05-工具-tools/创建经验文档-create-experience.ps1)
- ⚠️ 重建索引脚本 [重建索引-rebuild-index.ps1](../../05-工具-tools/重建索引-rebuild-index.ps1) —— **含失效 E 盘路径，本机勿运行**，索引手动更新

### 5.4 项目侧文档

- 框架规约（宪法）：`D:\学习\深度研究Agent-deep-research-agent\docs\框架-framework\框架规约-framework-spec.md`
- 本文档的 §2.1~§2.10 即对该规约十块内容的逆向提炼

### 5.5 外部参考

- LangGraph 官方文档（多 Agent / supervisor 模式）：https://langchain-ai.github.io/langgraph/
- Pydantic v2 校验与校验别名：https://docs.pydantic.dev/latest/
- SSE 规范（MDN）：https://developer.mozilla.org/docs/Web/API/Server-sent_events

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-21 | 初始创建：基于《框架规约 v1.0》逆向提炼 10 条方法论（宪法级规约 / FR 编号贯穿 / 数据契约先行 / 单轮 vs 多轮编排 / 离线优先架构决策 / 检索源抽象与 Mock 语料 / 引用可核验四件套 / 反 AI 风 UI / 项目 A 复用清单 / 经验仓库工作流）+ 9 段可复制实践示例 + 18 条踩坑记录 + 配套 5 个 Agent 定义 |
| 2026-10-21 | **扩充 6 条方法论**（§2.11~§2.16，均来自框架搭建收口期的实战）：① 宪法也要被交叉校验——**一致性错误**（文档侧互校抓）与**完备性错误**（实现侧反查抓）要分两轮；② 校验脚本要**可反证**，断言必须能真的拦下问题（附两种「空转断言」的正解）；③ 设计令牌对比度**必须实测不能目测**（附 WCAG 公式与双主题实测表）；④ 文档里的数据**必须来自实测不得转述**（附「约束 12」的由来）；⑤ **已推送的 tag 不可移动**，版本号用错就跳号；⑥ 长文档任务**分批落盘**，不要一次性憋大招 |
