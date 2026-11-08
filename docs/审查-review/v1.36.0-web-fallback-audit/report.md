# v1.36.0 联网兜底行为审计（知识库「不可答」→ 自动转 web）

> 审计日期：2026-11-09
> 审计范围：默认配置（无智能体 / 前端默认链路）、真实 HTTP + SSE、真实 Tavily 联网
> 代码改动：仅 `frontend/src/views/ChatView.vue` 历史回放来源标注（1 处），`src/` 零改动
> 结论：**设计预期（不是缺陷）**——但历史回放存在 1 个真实来源标注 bug，已在本轮修复

---

## 1. 结论（先行）

**这是设计预期，不是缺陷。** 理由：知识库未命中转联网是企业知识库问答的既定产品语义（v1.9.1「知识库未命中自动联网」+ v1.9.2 默认链路 hybrid），且前端**本来就有**显式的来源区分——`route=web` 时回答下方是蓝色「联网检索」徽标、引用卡是「网页」标签 + 外链域名，与 `route=kb` 的「知识库依据」绿色徽标视觉与文案双重区分。实测用户不会被误导成「答案出自企业知识库」。

但审计中发现**一个真实的来源标注实现缺陷**（与联网兜底间接相关）：**历史会话回放时**，前端拿不到 `route`，按引用类型反推——无引用时一律标「知识库依据」。实测「你好」（闲聊）实时为「闲聊」，刷新后变成**「知识库依据」**。同类错标还会命中：通用知识兜底（fallback）、工具调用、以及**联网检索但 0 条引用的回答**（来源过滤全灭时）。这会让用户误以为答案出自企业知识库，属实现 bug，已在本轮修复（只改前端）。

---

## 2. 触发条件（代码取证）

### 2.1 默认链路的身份与开关

| 项 | 值 | 代码位置 |
|---|---|---|
| 默认 `agent_type`（前端不选智能体、在线） | `hybrid` | [graph.py#L382-L385](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/agent/graph.py#L382-L385) |
| 默认 `agent_type`（离线） | 强制 `rag`（不走 web） | 同上 |
| `kb_enabled`（默认链路） | `True` | [graph.py#L386](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/agent/graph.py#L386) |
| `strict_kb`（默认链路） | `False` | [graph.py#L387](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/agent/graph.py#L387) |
| `web_enabled` | `web_search 勾选 or agent_type ∈ {web, hybrid}` | [graph.py#L391](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/agent/graph.py#L391) |
| 联网工具装载 | 离线时**不装载** `web_search`；`web_node` 另有离线兜底文案 | [graph.py#L448-L461](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/agent/graph.py#L448-L461) |
| 拒答阈值（rerank 口径） | `0.39` | [config.py#L95](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/config.py#L95) |
| 拒答阈值（余弦口径） | `0.39`；离线降为 `0.10` | [config.py#L62](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/config.py#L62) / [config.py#L239-L241](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/config.py#L239-L241) |

**结论：默认链路（在线）没有任何配置项可以关闭「知识库未命中 → 联网」。** 想要关闭只能：用 `rag` 类型智能体、关闭 `web_search`、或整体离线（`offline=True`）。产品策略层面这是一个「默认强开」的兜底。

### 2.2 判定链（`classify_node`，按实际执行顺序）

1. 工具意图（`tools_enabled` 且工具集非空）→ `tools`
2. 闲聊正则命中 → `casual`
3. `agent_type == "web"` → **`web`（无条件）**
4. `not kb_enabled` → `web_enabled` 时 `web`，否则 `direct`
5. 混合检索异常 → `refuse`（`degraded=True`，文案「知识库暂不可用」）
6. FAQ 直答命中 → `kb`
7. 最高分 ≥ 阈值 → `kb`（随后进入 `answerability_node` 可答性判定）
8. 最高分 < 阈值（`should_refuse` 分支，顺序固定）：
   1. 附件在场 → `kb`
   2. `@` 限定且有结果 → `kb`
   3. **`is_internal_org_question` → `refuse`（V-01，内部组织问题禁止联网）**
   4. `strict_kb` → `refuse`
   5. **`agent_type == "hybrid" and web_enabled` → `web`（本轮审计的核心分支）**
   6. 检索恒空（`not scored`）→ `refuse`
   7. `clarify` 追问判定 → `clarify`
   8. 查询改写重检索 → 命中则 `kb`
   9. 否则 → `fallback`（通用知识兜底，声明「知识库未命中」）
9. `kb` 之后还有一道 `answerability_node`（v1.27.0）：证据没有答案槽 → `refuse`（`answerability_refuse`）

关键点：
- **V-01 在「转 web」之前**，所以「我们公司/本部门」类内部事实问题**不会**被联网兜底，而是明确拒答。
- **`clarify` 在「转 web」之后**，所以默认 hybrid 链路下低分题先转 web，基本轮不到 clarify；clarify 主要作用于高分带的多值冲突 / 缺参数白名单。
- **可否答转 web 的实际判据不是「知识库没答案」，而是「最高分 < 0.39」**——这是相关性阈值，不是答案存在性判定。因此会出现「知识库有相关内容但答不出」仍转 web 的情况（H3 即如此）。
- **同一道题，不同权限用户可能路由不同**（实测见 §3.1）。

---

## 3. 实测（真实 HTTP + SSE，默认配置）

### 3.1 取证表

| # | 题目 | 身份 | route | web 引用 | 引用域名 | 是否切题 |
|---|---|---|---|---|---|---|
| H3 | 简历写作规范文档一共有多少字 | admin | **web** | 4 条（kind=web） | cvm.cau.edu.cn、edu.people.com.cn、simplifyjobs.featurebase.app、www.reddit.com | **部分**：明确说「资料未给出总字数」，只给通用简历篇幅建议；未编造 |
| C1 | 太阳系中最大的行星是哪一颗？直径大约多少？ | admin | **web** | 4 条 | cnsa.gov.cn、sohu.com、zh.wikibooks.org、zh.wikipedia.org | 是（木星 142,984 km，含来源差异说明） |
| C2 | 2024 年诺贝尔物理学奖授予了谁？ | admin | **web** | 3 条 | stcsm.sh.gov.cn、news.cn、reddit.com | 是（Hopfield / Hinton） |
| P1 | 什么是大模型幻觉？为什么会产生幻觉？ | admin | **kb** | 0（3 条 kind=kb） | 库内：AI产品知识库.md | 是（rerank 0.99986） |
| P2 | RAG 检索增强生成的标准流程是什么？ | admin | **clarify** | 0 | — | 未作答：追问「标准」缺限定（见 §6 遗留观察） |
| P2b | Embedding 用什么模型？多少维？ | admin | **kb** | 0（2 条 kind=kb） | AI产品知识库.md | 是（bge-m3 / 1024 维） |
| P3 | 文档切分块大小与重叠参数？为什么要重叠？ | admin | **kb** | 0（2 条 kind=kb） | AI产品知识库.md | 是（600 / 100） |
| I1 | 我们公司今年的营收目标是多少？ | admin | **refuse** | 0 | — | 正确拒答（V-01 生效，零 token） |
| H3′ | 简历写作规范文档一共有多少字 | **emp** | **refuse**（answerability） | 0 | — | 未作答：证据有相关内容但无「字数」答案槽 |

原始数据：[`logs/_v136_probe.json`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/logs/_v136_probe.json)（H3/C1/C2/P1/P2/I1/P2b/P3）、[`logs/_v136_h3_ids.out.txt`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/logs/_v136_h3_ids.out.txt)（H3 admin vs emp 对照）。服务端日志对应「意图路由 → 全网搜索（混合类型，知识库未命中）」。

### 3.2 实测结论

- 通用常识题（C1/C2）稳定 `web`，引用全是外部域名，答案切题。
- 知识库能答的正向题（P1/P2b/P3）稳定 `kb`，零 web 引用。
- 内部组织事实（I1）稳定 `refuse`，**V-01 未被联网兜底绕过**。
- H3 的 `route` **随身份变化**：admin 低于阈值 → web；emp 高于阈值 → kb → 被可答性判定拒答。说明「是否联网」取决于检索分数与可见范围，不是确定性的「有没有答案」。

---

## 4. 用户可见性（DOM / 文案取证）

前端 `SOURCE_META`（[ChatView.vue#L608](file:///d:/学习/企业知识库Agent-knowledge-base-agent/frontend/src/views/ChatView.vue#L608)）按 route 渲染徽标；`route=web` 的徽标是**独立配色**（`#2563EB` 蓝，[ChatView.vue#L2101](file:///d:/学习/企业知识库Agent-knowledge-base-agent/frontend/src/views/ChatView.vue#L2101)），`route=kb` 是品牌绿（L2100）。

真实浏览器（Playwright，dist 构建产物，员工登录）抓取：

| 场景 | 实时徽标 | 引用卡 | 刷新后（历史回放） |
|---|---|---|---|
| C2 诺贝尔（web） | `联网检索`（`ma-source is-web`） | 3 组「网页」标签 + 外链 | `联网检索`（正确，因有 web 引用） |
| 「你好」（casual） | `闲聊`（`ma-source is-casual`） | 无 | **`知识库依据`（`ma-source is-kb`）——错标** |

证据：[`logs/_v136_dom.json`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/logs/_v136_dom.json)、截图 `logs/_v136_dom_web.png` / `logs/_v136_dom_web_refs.png` / `logs/_v136_dom_casual_live.png` / `logs/_v136_dom_casual_history.png`。

**判断**：
- **实时问答不误导**：联网兜底有明确的「联网检索」文案徽标 + 「网页」引用卡 + 外部域名，用户能区分来源。
- **历史回放会误导**：无引用的非 kb 回答被反推成「知识库依据」。这是实现 bug，不是产品策略问题。

---

## 5. 缺陷定性

| 事项 | 定性 | 证据 |
|---|---|---|
| 知识库未命中自动转联网 | **设计预期** | `agent_type=hybrid` 默认、v1.9.1/v1.9.2 明确设计；实时 UI 有「联网检索」徽标 + 「网页」引用卡 |
| V-01 内部问题不被联网绕过 | **设计预期（已实现）** | `is_internal_org_question` 在转 web 之前；I1 实测 refuse |
| 历史回放无引用一律标「知识库依据」 | **实现走偏（bug）** | causal 实测：实时「闲聊」→ 刷新「知识库依据」 |
| 默认链路无开关关闭「失败即联网」 | **设计选择，建议写入文档而非改代码** | 仅能通过 rag 智能体 / 关 web_search / 离线规避 |

### 5.1 风险场景（具体到提问）

1. **历史回放**：用户刷新或切换会话后，看到「知识库依据」绿色徽标，会以为答案有内部资料背书。命中对象包括闲聊、工具调用、通用知识兜底、以及联网检索 0 引用（来源被脏源过滤全灭）的回答。
2. **H3 类「内部文档但问具体数据」**：联网返回的是互联网上「一般简历多长」，正文虽写「资料未给出总字数」，但用户可能把 450–600 字当成内部规范。缓解在实时徽标与引用域名，不在答案语义。
3. **同题不同权限不同结果**（H3：admin→web，emp→answerability refuse）：用户之间对同一问题看到不同来源/不同结论，容易被理解为系统不稳定。这是检索可见范围差异，非本轮可改（改判据/阈值属禁止项）。
4. **外部信息被当内部事实**：V-01 已覆盖第一人称组织问题；但「非第一人称、实际指组织」的提问（如「公司差旅标准是多少」）若不含「我们/本公司」，V-01 不一定拦截——属既有能力边界，未在本轮扩大词表。

---

## 6. 方案对比（产品策略，未擅自实施）

| 方案 | 改动面 | 四条基线（67/67、22/22、10/10、L 14–15/15） | V-01 / clarify |
|---|---|---|---|
| **A. 不可答时告知并询问是否联网** | 新增「待确认」路由 + 前端确认交互 + 会话状态机；判据不变 | **H3 期望是 `route=web`**，改为待确认后 H 基线 10/10 会破；L 也可能变化 | V-01 仍需在询问前拦截；clarify 与确认交互重叠，需产品定义优先级 |
| **B. 保持自动联网 + 来源显式标注（现状，含本轮修复）** | 已实现；本轮只修历史回放 | **零影响**（未动 src / 判据 / 阈值 / 题面） | 不变 |
| **C. 企业内部类问题一律禁止联网** | 需扩大 `is_internal_org_question` 词表/规则 | 可能误伤公共问题（如「其他公司营收目标是多少」），负向/正向都可能变 | 直接改 V-01 规则，属禁止项，必须先问 |

**建议**：维持 **B**，把 A/C 作为产品策略选项交由用户拍板。理由：B 已满足「用户能区分来源」，且不动任何判据；A 会让 H3 基线红灯、引入确认态；C 需要扩大 V-01 词表，有误伤风险。

---

## 7. 已修 / 未修

### 7.1 已修（前端展示层，授权范围内）

**文件**：[`frontend/src/views/ChatView.vue#L1065-L1069`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/frontend/src/views/ChatView.vue#L1065-L1069)

历史回放反推 route 时，无引用不再默认 `kb`：

```ts
// v1.36.0：无引用时不再一律标「知识库依据」——闲聊/工具调用/通用知识
// 兜底、以及联网检索 0 条引用的回答都没有知识库依据，误标来源会误导用户。
route: h.refused ? 'refuse'
  : (h.citations || []).some((c: Citation) => c.kind === 'web') ? 'web'
  : (h.citations || []).length ? 'kb' : '',
```

前后对比（同一问题「你好」，员工账号）：

| | 实时 | 刷新后 |
|---|---|---|
| 修复前 | 闲聊 | **知识库依据** |
| 修复后 | 闲聊 | **无来源徽标**（不再断言知识库依据） |

复核证据：[`logs/_v136_after.out.txt`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/logs/_v136_after.out.txt)（`live: ['闲聊']` / `history: []`）。

### 7.2 未修（须先问，或超出本轮范围）

1. **是否允许默认自动联网**（产品策略）：本轮不动，默认保持 hybrid 自动联网。
2. **历史记录持久化 `route`**：当前 `qa_record` 无 `route` 列，历史回放只能反推。彻底修法是加列 + 审计落库 + 历史接口返回 + 前端直接消费。**动 `src` 与 DB schema**，需批准后做（同时要重跑四条基线）。
3. **H3 同题不同身份不同路由**：属检索可见范围与阈值口径，改判据/阈值属禁止项。
4. **clarify 误拦正向题**（P2「RAG 标准流程」被追问「标准缺限定」）：属 FR-013 既有行为，明确不动。
5. **非第一人称的内部事实问题**（不带「我们/本公司」）：V-01 覆盖边界，未扩大词表。

---

## 8. 验证

| 项 | 结果 |
|---|---|
| `git diff --stat -- src` | **空**（`src/` 零改动） |
| 前端 build | **退出码 0**（`logs/_v136_build.out.txt`） |
| E2E dist（`E2E_BASE_URL=http://127.0.0.1:8000`） | **29 passed**（`logs/_v136_e2e_dist.out.txt`） |
| E2E dev（Vite `:5173`） | **29 passed**（`logs/_v136_e2e_dev.out.txt`） |
| 四条基线 | **免跑**：本轮 `src/` 零改动，判据/阈值/题面/检索参数均未动，默认态口径沿用 v1.35.0（67/67、22/22、10/10、L 14–15/15） |
| 服务收尾 | 8000 / 5173 均已停止，端口释放 |

---

## 9. 版本与 Git

- 版本：**v1.36.0**（本轮有前端代码改动 + 报告 + 文档同步）。
- 主提交：`23992e9`（`fix(frontend): 历史回放不再把无引用回答标为知识库依据，附联网兜底审计报告 (v1.36.0)`）。
- 三重备份：commit / `backup/v1.36.0` / annotated tag `v1.36.0`，均推 Gitee 并 `ls-remote` 核对；tag 指向包含本报告中哈希补充的最终提交。

---

## 10. 未验证项

1. 未做「联网检索 0 引用」的实机复现（需构造来源全被 `guard/web_sources.py` 过滤的查询）；该分支的历史误标由同一段反推逻辑覆盖，已随修复一并消除。
2. 未验证 fallback（通用知识兜底）在默认链路的可达性：在线默认 hybrid 时低分题优先转 web，fallback 主要出现在 rag 类型智能体；其历史回放同样受本轮修复保护，但未单独实跑。
3. 未重新跑后端全量 pytest（`src/` 零改动，按用户口径只需 build + E2E dev/dist）。
4. 未对 A/C 两个产品策略方案做实现评估（属待拍板项）。
