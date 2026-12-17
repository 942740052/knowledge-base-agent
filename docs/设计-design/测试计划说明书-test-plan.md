# 测试计划说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.4（对齐项目 v1.52.0：当前全量 pytest 568 passed / 29 skipped（v1.52.0 实测）；v1.29–v1.40 回归未逐章回填。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
> 状态：撰写中（待评审）
> 前置：详细设计说明书-lld.md

---

## 1 测试范围

- **功能测试**：高优先级 16 项（文档管理 5 项、智能问答 4 项、拒答溯源 3 项、Agent 编排 2 项、密钥管理、离线自检）+ v0.4.0 提前项（混合检索 FR-016 / 重排 FR-017 / 幻觉治理对比实验 FR-041），共 19 个测试用例（TC-001~019）
- **检索效果评测**：评测集命中率统计（在线混合检索 / 纯向量对照 / 离线自检三口径）
- **幻觉治理验证**：有 / 无 RAG 对比实验（LLM 裁判二分判定）

## 2 测试策略

| 类型 | 方法 | 工具 |
|---|---|---|
| 单元测试 | 纯函数断言（切分、拒答判定、编号、路由） | pytest |
| 集成测试 | 离线自检（假 embedding 跑通全链路） | 哈希向量自检 |
| 系统测试 | 三必测问题（生成/拒答/同义问法） | CLI chat 模式 |
| 评测 | 评测集命中率 + 对比实验 | eval 模式 |

## 3 测试环境

- Python 3.11+ venv
- 依赖：见 requirements.txt
- 外部服务：DeepSeek + 硅基流动（或假 embedding 离线自检）

## 4 测试安排

- 单元/集成：随开发进行（第三阶段）
- 系统/评测：第三阶段末集中执行
- 通过标准：TC-001~019 验收标准全过 + 检索命中率达标
- **执行状态**：当前全量 pytest 568 passed / 29 skipped（v1.52.0 实测）；历轮执行明细以测试用例说明书 §4/§5 与 CHANGELOG.md 为准

---

## 5 三必测问题（系统级验收）

| 问题 | 预期 | 对应功能 |
|---|---|---|
| 「怎么缓解大模型幻觉？」 | 带 [n] 引用的回答 | FR-010/019 |
| 「红烧肉怎么做？」 | 拒答提示（知识库未覆盖） | FR-018 |
| 同义改写再问幻觉 | 同样命中（语义检索非字面匹配） | FR-009 |

---

## 6 回归补充（v1.19.5，2026-11-03）

- **范围**：`message_usage` 用量细分口径、`POST /api/model-configs/test` 判定与 token 预算。
- **用例**：`tests/test_weknora_v1195.py` 6 条（usage 双键名 / 空正文失败 / 推理模型足额预算 / 小预算夹紧）。
- **通过标准**：三类断言全 PASS + 全量 `pytest 238/238` + 真实 `config_id=6` 与默认 `config_id=4` 连接测试均为 `ok=true` 且正文非空。
- **环境**：全部离线可跑；真实链路复测后端以**无 `--reload`** 方式启动。
- **执行结果（2026-11-03）**：6/6 新增 PASS，全量 238/238 PASS；真实链路复测 2/2 PASS。

---

## 7 回归补充：v1.14–v1.19.4（追溯补记，2026-11-03）

- **范围**：v1.14.0 UI 复刻一期、v1.15.0 UI 复刻二期、v1.16.0 知识库语义搜索、v1.17.0 多知识库注册表、v1.18.0 FAQ 直答与对话 KB 多选、v1.18.1 反馈/脱敏/工具阶段、v1.18.2 引用评分、v1.18.3 会话管理与归属闸、v1.18.4 侧栏收起、v1.19.0–v1.19.4 累积迭代。
- **事实来源**：Git 提交/tag、`tests/test_weknora_v116~v118c.py`、代码注释；无提交可证的项按「待确认」处理。
- **策略**：
  - v1.16.0–v1.18.3 有独立 pytest 文件，按文件执行；
  - v1.14.0/v1.15.0/v1.18.4 无独立 pytest，验收依赖前端 `build` + 真机 E2E；
  - v1.19.x 已补齐：P0 13 条（§8，`tests/test_weknora_v119x_p0.py`）、P1 18 条（§9，`tests/test_weknora_v119x_p1.py`）、P2 浏览器 E2E 13 条（§10，`tests/e2e/`），不再保留「是否补单测」待确认项。
- **通过标准**：对应文件全 PASS；前端 `npm run build` 通过；接口类改动需真实账号走通（管理员/员工双角色）。
- **环境**：pytest 全程离线（`offline_cfg` + 临时 db + 样例文档）；E2E 使用本地后端 + 真实模型配置。

### 7.1 用例分布（现有文件）

| 版本 | 文件 | 用例数 | 覆盖类 |
|---|---|---|---|
| v1.16.0 | `tests/test_weknora_v116.py` | 3 | 语义搜索命中与可见性 / 参数校验 / hint 计数 |
| v1.17.0 | `tests/test_weknora_v117.py` | 4 | 默认库种子与 CRUD / 跨库归并 / chat 多库装配 / KB API 闸门 |
| v1.18.0 | `tests/test_weknora_v118.py` | 4 | FAQ 直答 / 默认库不 boost 拒答 / boost 封顶 / chat `kb_ids` FAQ-only |
| v1.18.1–v1.18.2 | `tests/test_weknora_v118b.py` | 5 | 密钥脱敏 / 反馈 flow 与闸门 / SSE tools 阶段事件 / 时间戳模块 |
| v1.18.2–v1.18.3 | `tests/test_weknora_v118c.py` | 4 | 改名/置顶/删除 / 归属闸 / 引用分数 / 流式终帧带分 |

### 7.2 关键回归点

- **v1.16.0**：空 `query` 400；`top_k` 上限夹紧；员工仅见授权文档；`kb_id` 过滤生效。
- **v1.17.0**：默认库种子幂等；`collection_name` 重复 400、`chunk_overlap ≥ chunk_size` 400、库内有文档删除 400；`doc_meta.kb_id` 存量默认 1。
- **v1.18.0**：FAQ 直答阈值 0.9；非 FAQ 库不做 boost；`kb_ids` 仅 FAQ 时链路可用。
- **v1.18.1/v1.18.2**：反馈 `value ∈ {1,-1,0}`、越权 404；API key 脱敏；引用分数透传到流式终帧。
- **v1.18.3**：改名/置顶/删除三端点归属闸；置顶以 `📌` 前缀落 `session.title`。
- **v1.18.4**：收起态 `.zk-toggle` 可见、可恢复展开（前端 build 人工验证）。
- **v1.19.0–v1.19.4**：`/trae-office` 路由可进、机柜卡片与模拟故障可用；时效检索走 `news` + `days=2`；MCP 计算器 SSE 接入；单服务故障不影响其它 MCP 工具；思考过程 `detail` 字段可见；用户升降级护栏；自定义技能增删改与内置保护。以上原以真机 E2E 为准；v1.19.7 起已由 §8 P0（13 条）、§9 P1（18 条）、§10 P2 浏览器 E2E（13 条）覆盖，全量 `pytest tests -q` 269 passed 零回归。

### 7.3 执行记录

- 2026-11-03 全量回归：`238/238 PASS`（含 v1.19.5 新增 6 条），与 v1.16–v1.18.3 既有 20 条共同构成当前基线（v1.14/v1.15/v1.18.4/v1.19.x 尚未自动化，见 §8 补齐）。

## 8 自动化补齐：v1.19.x P0（v1.19.7，2026-11-03）

- **目标**：把 §7 中「仅前端 build + 人工走查」的高风险项落到 pytest，先做 P0，不铺开 P1/P2。
- **优先级口径**：越界/权限/计费口径/数据一致性 → P0；纯展示与交互细节 → P1/P2。
- **本轮范围**：v1.19.1 MCP 计算器白名单、v1.19.4 管理员账号三端点、v1.19.4 技能注册表与自定义技能消费，共 13 条用例。
- **不做**：v1.14/v1.15/v1.18.4 前端展示、v1.19.0 3D 场景、v1.19.2 MCP 故障隔离、v1.19.3 前端交互、v1.19.4 展示字段与提示词语义（降级 P1/P2，原因见 §8.2）。

### 8.1 覆盖缺口清单（判定依据：提交 + 源码 + 现有测试）

| 版本 | 功能点 | 补齐前现状 | 建议层级 | 优先级 |
|---|---|---|---|---|
| v1.14.0 | 设计令牌 / 登录页 / 欢迎态 | 仅 build + 人工 | E2E | P2 |
| v1.15.0 | 知识库页 / 智能体页 / Onboarding | 仅人工 | E2E | P2 |
| v1.18.4 | 侧栏收起态展开按钮 | 仅人工 | 源码断言 / E2E | P1 |
| v1.19.0 | 3D 办公室路由与机柜卡 | 仅人工 | E2E | P2 |
| v1.19.0 | 时效检索 `news/days=2/12` | 无 | 单测（mock 检索） | P1 |
| v1.19.1 | 时效扩词 / 排除词 / 提示注入 | 无 | 单测 | P1 |
| v1.19.1 | MCP 计算器表达式白名单 | 无 | 单测 | **P0** |
| v1.19.2 | MCP 逐服务故障隔离 | 无 | 单测（mock client） | P1 |
| v1.19.3 | 工具箱归位 / 员工不请求 `/api/kbs` / 会话草稿 / 产物页签 | 仅人工 | E2E | P2 |
| v1.19.4 | `POST /api/admin/users` | 无 | 接口测试 | **P0** |
| v1.19.4 | `PATCH /api/admin/users/{id}` 角色变更 | 无 | 接口测试 | **P0** |
| v1.19.4 | `POST /api/admin/users/{id}/reset-password` | 无 | 接口测试 | **P0** |
| v1.19.4 | `/api/skills` 增删改查 | 无 | 接口测试 | **P0** |
| v1.19.4 | 自定义技能被 agents/catalog/提示词消费 | 无 | 接口 + 单测 | **P0** |
| v1.19.4 | SSE `stage.detail` | 无 | 接口测试 | P1 |
| v1.19.4 | `web_sources` 网页产物 | 无 | E2E | P1 |
| v1.19.4 | 改写提示词话题切换 | 无 | 单测（静态） | P1 |
| v1.19.4 | 降级最后一名管理员护栏 | 无 | 代码级 | P1 |

### 8.2 P1/P2 降级原因（不造假通过）

- **无外部依赖可自动化但非 P0**：时效检索、MCP 故障隔离、SSE `detail`、`web_sources` 均可用 mock 覆盖，但按口径不属于越权/权限/计费/一致性，排 P1。
- **必须浏览器**：v1.14/v1.15/v1.18.4/v1.19.0/v1.19.3 为展示与交互，pytest 无法验证渲染，排 E2E。
- **接口层不可达**：`PATCH /api/admin/users/{id}` 的「不能降级最后一名管理员」被「不能变更自己」先行拦截——唯一管理员即操作者本人，永远走不到该分支；按代码级护栏记录，不构造假通过。
- **离线不可验证语义**：改写提示词「话题切换」与「原话复检」依赖真实模型输出，离线假模型无法证伪，只保留 P1 静态断言建议。

### 8.3 执行记录

- 新增 `tests/test_weknora_v119x_p0.py`，13 条用例，全部离线（临时 db + `offline_cfg`）可复现。
- 2026-11-03 全量回归：`251/251 PASS`（238 既有 + 13 新增）。

## 9 自动化补齐：v1.19.x P1（v1.19.8，2026-11-03）

- **目标**：把 §8.1 中六项 P1 全部落地，仍不修改业务逻辑、不引入新框架。
- **文件**：新增 `tests/test_weknora_v119x_p1.py`，沿用 `offline_cfg` / `client` 与既有 helper 命名。
- **口径校正**：用户口径写作「`news`、`days=2`、`days=12`」，代码事实为 **`topic=news`、`days=2`、`max_results=12`**——12 是返回条数而非天数。用例显式断言 `days == 2` 且 `max_results == 12`，并加 `days != 12` 反向断言，不做迎合式放宽。

### 9.1 六项落地结果

| # | 版本 | 功能点 | 层级 | 用例数 | 关键断言 |
|---|---|---|---|---|---|
| 1 | v1.18.4 | 侧栏收起态可用性 | 源码级（不依赖浏览器） | 4 | `:class` 按 `collapsed` 切 `is-collapsed`；收起态与 `<959.98px` 视口均 72px；`zk-toggle` 保留且是唯一未隐藏的顶部图标；文案/会话区/用户列 `display:none`，图标 `inline-flex`；拖拽 `<=200px` 收起、已收起右拖展开、`localStorage` 持久化 |
| 2 | v1.19.0 | 时效检索参数取值与生效路径 | 单测（mock 检索层） | 4 | 时效问法请求体 `topic=news` / `days=2` / `max_results=12` / `advanced` / `include_answer` / `exclude_terms` 五项齐全；非时效保持 `max_results=8` 且无 `topic/days/exclude_terms`；带锚词（比分/赛果）不扩词但仍走 news；无 provider 与网络异常分别降级为「未启用」「网络搜索请求失败」 |
| 3 | v1.19.1 | 时效扩词、排除词、提示注入 | 单测 | 3 | `_RECENCY_QUERY_RE` 命中新闻/最新/战报/结果/直播，不命中制度类与切分策略；`_expand_recency_query` 仅在无 `赛果/比分/战报/结果` 锚词时追加，锚词原样返回；`_inject_recency_hint` 首行含「近 2 天 / 注明日期 / 0:0 未开赛」，其余行原样保留 |
| 4 | v1.19.2 | MCP 逐服务独立连接与故障隔离 | 单测（mock client） | 3 | `good → bad → good` 时健康服务工具全部返回、坏服务工具不出现、独立 client 数为 3；每个 client 只携带 1 个服务且顺序一致；非法配置（未启用 / 缺 command / 缺 url / 未知 transport）在连接前被挡下（0 client）；仅坏服务时连接失败只 WARN、返回空工具且不抛出 |
| 5 | v1.19.4 | SSE `stage.detail` | 接口测试（offline 夹具） | 2 | 空库 `retrieve done` 的 `detail == 知识库未命中片段`；命中后 `detail` 匹配 `命中 N 个片段 · *.md` 且 N>0；`running` 事件不带 `detail`，离线首轮 `rewrite done` 也不带；`final` 仍含 `route/answer/citations` |
| 6 | v1.19.4 | `web_sources` 网页产物 + 改写提示词话题切换 | 结构断言 + 静态断言 | 2 | `web_node` 产出的 `web_sources` 为 `[{source: URL, section: 标题}]` 且顺序稳定；审计落库 `citations` 与状态中的 `web_sources` 完全一致；`_REWRITE_SYSTEM` 含「话题切换判定 / 完全忽略历史 / 原样返回当前问题 / 历史主题绝不允许渗入」 |

### 9.2 降级与未完成

- 六项 P1 **全部离线可验证，无一项降级**。
- 明确保留：v1.14/v1.15 设计令牌与页面、v1.18.4 渲染效果、v1.19.0 3D 办公室、v1.19.3 工具箱/会话草稿/产物页签仍属 P2，必须浏览器 E2E，下一轮处理。
- 改写提示词的「实际模型是否遵守话题切换」仍无法离线证伪；本轮只做提示词文本静态断言，语义效果保留人工/在线抽检。

### 9.3 执行记录

- 单文件：`pytest tests/test_weknora_v119x_p1.py -q` → **18 passed**。
- 全量：`pytest tests -q` → **269 passed**（既有 251 零回归 + 新增 18）。

## 10 浏览器 E2E 补齐：P2 四组（v1.19.9，2026-11-03）

- **目标**：把 §8.1 / §9.2 保留的 P2 四组，用真实浏览器跑通并固化为可重复脚本；不使用 jsdom/静态断言替代。
- **方案**：Playwright（Python venv 已装 1.64.0，Chromium headless）+ pytest；新增 `tests/e2e/`，以 `E2E_BASE_URL` 作为开关，未设置时整目录跳过（不拖慢常规 `pytest tests`）。
- **入口**：`tests/e2e/run_e2e.ps1`（默认 `E2E_BASE_URL=http://127.0.0.1:5173`）。

### 10.1 环境口径

| 项 | 实际值 |
|---|---|
| 后端 | FastAPI `127.0.0.1:8000`，在线库（`/api/health` → `offline:false`），**不带 `--reload`** |
| 前端 | Vite 开发服务 `127.0.0.1:5173`，`vite.config.ts` 将 `/api` 代理到 8000 |
| 入口 URL | `http://127.0.0.1:5173/login`（登录后进入 `/`） |
| 浏览器 | Playwright Chromium headless，视口 1440×900，`locale=zh-CN` |
| 账号 | `e2e_admin` / `e2e_emp`，密码 `e2e123456`（均已注册于在线 `app.db`） |

### 10.2 用例与结果

| # | 版本 | 用例 | 前置 | 关键断言 | 结果 |
|---|---|---|---|---|---|
| 1 | v1.14 | 登录页渲染 + 登录/注册切换 + 设计令牌 | 未登录 | `.lg-root/.lg-brand` 可见；4 个特性徽章 + 4 张轮播卡；`--zhiku-primary=#07c05f`、`--zhiku-radius-lg=14px`、`--sidebar-w=260px`；提交按钮实际 `rgb(7,192,95)`、卡片圆角 16px；`.lgf-outline` 双向往返 | PASS |
| 2 | v1.14/v1.15 | 管理员登录 + 欢迎态 | 管理员 | 侧栏与品牌名；欢迎区 `.pw-title/.pw-sub`；推荐问题 `.pw-chip`≥1；输入框 placeholder 含「向知识库提问」；`@` 按钮在 | PASS |
| 3 | v1.15 | 知识库页真实渲染 | 管理员 | `.kb-title` 含「知识库」；搜索框/排序可见；`.kb-kb-card`≥1（在线库 2 个 KB）；文档卡≥1；主 CTA 为「上传…」 | PASS |
| 4 | v1.15 | 智能体页渲染 + 过滤 | 管理员 | 6 张 `.agv-card-wrap`；3 个过滤按钮；「内置」过滤后全部带 `.agv-builtin`；回「全部」数量复原 | PASS |
| 5 | v1.15 | Onboarding 流程与持久化 | 管理员且无完成标记 | 弹层 `role=dialog`；步骤 1/4→2/4 标题切换；跳过写 `zhiku_onboarding_done_v1=1`；刷新后不再出现 | PASS |
| 6 | v1.18.4 | 侧栏点击收起/展开 | 管理员，260px | 收起后 `.zk-sidebar.is-collapsed`、宽度 72px；导航文案/用户列隐藏；toggle 仍在，其余顶部图标隐藏；再点恢复 260px | PASS |
| 7 | v1.18.4 | 侧栏拖拽收起 + 右拖展开 | 管理员，260px | 手柄左内侧拖 -80px → 收起 72px 且 `zhiku_sidebar_w=200`；收起态右拖 +60px → 恢复 260px | PASS |
| 8 | v1.19.0 | `/office` 路由 + WebGL + HUD | 管理员 | `.office-stage canvas` 存在且取到 WebGL 上下文；标题/`v6`/`is-live`；HUD 3 卡；小队 `.hud-bot`≥5；视角按钮 3 个；HUD 角色入口真实点击弹卡 | PASS |
| 9 | v1.19.0 | 3D 机柜简介卡（canvas 实点） | 管理员，场景就绪 | 用既有 `window.__traeOffice` 将 `Rack_0x` 投影到屏幕坐标后真实 `mouse.click`；命中后 `.bp-title` 为机柜名、`.bp-intro` 非空、`.bp-chip`≥1、`.bp-fault` 存在；点「模拟故障」后 `.hud-ev` 出现「模块告警」 | PASS |
| 10 | v1.19.3 | 工具箱归位 + 两页签 | 管理员 | 主导航无「工具箱」、管理区导航有；`/toolbox` 两页签；默认 MCP 服务、切「技能管理」后 `is-on` 与卡片内容更新 | PASS |
| 11 | v1.19.3 | 员工端 `/toolbox` 重定向 + 不请求 `/api/kbs` | 员工 | 管理区导航不存在；访问 `/toolbox` 落到 `/` 且无 `.tbv-root`；全程网络监听 `/api/kbs` 为空 | PASS |
| 12 | v1.19.3 | 会话草稿写入与恢复 | 管理员，有历史会话 | 输入后切会话 → `sessionStorage.zhiku_drafts.__new__` 等于草稿；点「新对话」→ welcome 输入框恢复该草稿 | PASS |
| 13 | v1.19.3 | 产物页签过滤 | 管理员，在线库 30 条产物 | 7 个页签；「图片」页签 `is-on`，卡片徽标全为「图片」或显示空态；回「全部」数量复原 | PASS |

### 10.3 证据与可重复性

- 证据目录：`tests/e2e/artifacts/`，每个用例一份全页截图 `<用例名>.png` + 控制台日志 `<用例名>.log`；失败用例自动前缀 `FAIL__`；汇总 `junit.xml`。
- 重复执行：`.\tests\e2e\run_e2e.ps1`；单条：`pytest tests/e2e/test_frontend_p2.py::test_xxx -v`（需先设置 `E2E_BASE_URL`）。
- 常规全量：未设置 `E2E_BASE_URL` 时 13 条整体 `skipped`，不影响离线回归。

### 10.4 降级与仍需人工

- 本轮四组 **均可自动化，无降级**。
- **状态更新（v1.20.2 人工走查代验，2026-11-05）**：原「仍需人工」四项均已完成机器代验，结论与证据见 `docs/审查-review/v1.20.2-manual-audit/走查报告-manual-audit-v1.20.2.md`（80 张截图同目录）。
  - 窄视口视觉走查（<960px，768×1024 / 900×768 / 900×889 / 1440×900）：**已代验**——4 视口 × 5 页无横向滚动、无硬裁切、无导航重叠、输入区未遮挡；仅剩真机触屏手感 → **待人工**。
  - 登录页轮播观感与节奏：**已代验**——4 卡 / 4s 每卡 / 约 1s 交叉淡入 / 16s 循环，无跳变闪白；节奏好坏 → **待人工**。
  - 3D 场景光影/材质观感：**已代验**——HUD 与画布零重叠、机柜卡字段齐全、静态未见穿模或明显接缝；**真机 GPU 光影与流畅度待人工**（本机 headless 为 SwiftShader 软件渲染，21.5 FPS 不可外推）。
  - 真实模型答复质量：**已代验（抽检 5 条）**——`kb` 2 条正确且 `[1]` 与原文吻合，`web` 2 条与公开资料一致但 `citations=[]` 无引用卡，1 条归属类问题（「我们公司 2026 Q4 营收目标」）未拒答且主体错配；抽检不等于评测集，整体语义质量 → **待人工抽检**。
- 快捷键与拖拽上传补充口径：`Ctrl+K` 生效；`Ctrl+N` / `Ctrl+F` / 拖拽上传**实测未生效**，与 `docs/计划-plan/TodoList.md` 的「暂缓 / 仅样式」一致，属已知未实现，不作为本轮缺陷。
- 数据前置敏感：知识库页断言依赖在线库至少 1 个 KB、产物页依赖 ≥10 条产物、草稿用例依赖至少 1 个历史会话；换库后需先造数，否则对应用例应视为「前置不满足」而非功能失败。

### 10.5 执行记录

- 浏览器 E2E：**13 passed / 37.44s**（Chromium headless）。
- 全量离线回归：`pytest tests -q` → **269 passed, 13 skipped**（skip 即 E2E 未启用）。

## 11 回归补充：管理端 UI 可用性修复（v1.20.0，2026-11-04）

- **范围**：侧栏会话区挤压（P1-1）、知识库卡百分比口径与假指标（P1-2/P1-3）、产物时间与列宽（P1-4/P2-10）、工具箱/智能体/3D 办公室层级（P1-5/P2-8/P2-11）、知识库文案与按钮（P1-6/P2-7/P2-9）。共 11 条，均不含后端接口改动。
- **策略**：UI 行为改动全部纳入既有浏览器 E2E（新增 1 条侧栏高度回归），离线 pytest 只做零回归确认。
- **通过标准**：`npm run build` 通过；浏览器 E2E 14 条 PASS；`pytest tests -q` 269 passed（E2E 未启用时 skipped）。

### 11.1 新增用例

| # | 用例 | 关键断言 | 结果 |
|---|---|---|---|
| 14 | `test_sidebar_session_area_scrollable_across_heights` | 1440×{889,768,900} 三高度下 `.zk-sess-area` 高度 ≥170px 且自身可滚；首条会话不裁切；`.zk-nav-scroll` 存在且独立滚动；收起态 72px 无横向溢出；常规态宽度仍 260px | PASS |

### 11.2 断言调整

- 无：既有 13 条断言全部保持，未改产品行为。

### 11.3 执行记录

- 浏览器 E2E：**14 passed**（新增 1 条，Chromium headless，1440×900 基线视口 + 三档高度切换）。
- 全量离线回归：`pytest tests -q` → **269 passed, 14 skipped**（新增 E2E 用例在未设置 `E2E_BASE_URL` 时同样跳过）。
- 仍需人工：三档高度的**视觉**观感（滚动条可见性、导航区截断提示）、1920 产物列宽的实际观感（已按 5 列验算，仍需真机宽屏确认）。

## 12 回归补充：v1.20.1 收尾项（2026-11-04）

- **范围**：3 条乱码会话归置（数据处置，不涉功能）/ `list_docs` 列举工具（新增工具 + 意图规则 + 权限与库范围 + 种子迁移）/ `requirements.txt` 上下界锁定 / `uploads/` 目录结论 / `<960px` 窄视口响应式。
- **策略**：工具与种子走离线 pytest（真实调用 `format_doc_list` 与 `select_tool_by_rule`，不 mock 业务分支）；窄视口走既有浏览器 E2E 体系（同夹具、同 `E2E_BASE_URL` 门控）。
- **通过标准**：`npm run build` 通过；浏览器 E2E 16 条 PASS；`pytest tests -q` 274 passed（E2E 未启用时 skipped）。

### 12.1 窄视口用例（`tests/e2e/test_frontend_responsive.py`）

| # | 用例 | 关键断言 | 结果 |
|---|---|---|---|
| 15 | `test_narrow_viewport_sidebar_and_pages[889]` | 900×889：侧栏 72px 且撑满视口；`.zk-nav-label` / 品牌名 / 会话区隐藏，`.zk-toggle` 与 `.zk-drag-bar` 不渲染；导航区无横向溢出、每个图标不越出侧栏；点图标可达 `/kb-overview`、`/artifacts`、`/agents` | PASS |
| 16 | `test_narrow_viewport_sidebar_and_pages[768]` | 900×768：同上 + 768 高度下导航区可滚动且点击第 7 项（产物）仍可命中；三页无横向溢出、卡片两两不重叠 | PASS |

- 页面断言口径：文档级 `scrollWidth - clientWidth <= 1px`、`.zk-page-main` 同级、页面根同级；卡片重叠用 `getBoundingClientRect` 两两相交检测（1px 容差）。
- 前置依赖：知识库 ≥1 库与 ≥1 文档卡、产物 ≥1 卡、智能体 ≥1 卡（沿用 v1.19.9 §10.4 的造数前提）。

### 12.2 离线用例（pytest）

| 用例 | 断言 |
|---|---|
| `test_is_tool_intent`（参数化追加） | 「知识库都收录了哪些文档？」「列一下知识库里的文档」「知识库里有哪些资料」→ `True`；「把简历结构整理成表格」等仍 `False` |
| `test_select_tool_by_rule_list_docs` | 规则路径命中 `list_docs`，`kwargs == {"kb_id": 0}` |
| `test_format_doc_list_permission_and_scope` | 全量 3 篇分组；`visible=["a.md"]` 仅 1 篇且不出现未授权文档；`kb_id=2` 仅 c.md；`visible=[]` 返回「暂无可见文档」且不列具体文档（不泄露存在性） |
| `test_seed_v7_appends_list_docs` | `seed_version=6 → 7` 仅给「知识库问答」追加 `list_docs` 且保留自选；其它智能体不追加 |
| `test_seed_v6_backfills_query_db_tool` / `test_seed_v3_jump_backfills_tools` | 断言版本 7（行为变更，非回归） |
| `test_weknora_v119x_p1.py::test_collapsed_class_binding_and_72px_width` | 类绑定改为 `collapsed || isNarrow`；新增 `isNarrow` / resize 监听 / 拖拽手柄 `v-if` 断言 |

### 12.3 执行记录

- 基线（改动前）：`pytest tests -q` → **269 passed / 14 skipped / 2 warnings（224.57s）**。
- 完成后：`npm run build` 通过；浏览器 E2E **16 passed（30.87s）**；`pytest tests -q` → **274 passed / 16 skipped / 2 warnings（214.30s）**。
- 依赖校验：`requirements.txt` 23 项对本地 `.venv` 实测版本 **23/23 满足**；`pip install --dry-run --no-deps -r requirements.txt` 全部 `Requirement already satisfied`（exit 0），未改动现有环境。
- 仍需人工：真实平板/手机设备上的触摸滚动与字号观感；窄视口下长文档标题的视觉换行效果。

## 13 回归补充：v1.20.2 乱码会话清洗脚本化 + 三条口径留痕（2026-11-04）

- **范围**：把 v1.20.1 的一次性 `????` 标题处置固化为可重复 CLI（`cleanup-sessions`），并留痕三条已拍板口径；不改前端、不改检索/工具行为。
- **策略**：核心逻辑走 `db.py` 纯函数 + 临时库 pytest（不 mock 业务分支）；真实库只跑 **dry-run**（不执行 `--apply`），验证 v1.20.1 改过的 3 条已不再命中。
- **通过标准**：新增 4 条用例 PASS；真实库 dry-run 报 0 条候选；`pytest tests -q` 全量绿；本轮不涉前端，**不跑** `npm run build`。

### 13.1 离线用例（`tests/test_session_cleanup.py`）

| # | 用例 | 关键断言 | 结果 |
|---|---|---|---|
| 17 | `test_dry_run_reports_without_writing` | 默认 `apply=False`；候选含 id / owner=`cli_user` / 旧标题 `????` / 消息数 1 / `action=rename` / 拟改标题；库内标题保持 `????`；`updated=0` | PASS |
| 18 | `test_apply_renames_and_is_idempotent` | 全角 `？？？？` 命中；`apply=True` 后标题为 `GARBLED_TITLE_FIX`、`updated=1`；第二次执行候选 `[]` 且 `updated=0` | PASS |
| 19 | `test_empty_session_listed_but_not_deleted` | 无 `qa_record` 的空壳：`action=manual`、`new_title=None`、`updated=0`；会话仍在（count=1）且标题未变 | PASS |
| 20 | `test_non_target_titles_untouched` | 「这是什么？？？」/「知识库问答」/`NULL`/`📌????` 均不进候选；`apply` 后四个标题逐字不变 | PASS |

### 13.2 真实库 dry-run

| 项 | 结果 |
|---|---|
| 命令 | `python src/main.py cleanup-sessions`（**未加 `--apply`**） |
| 输出 | `[cleanup-sessions] 库：...\app.db \| 模式：dry-run（只打印，不写库）` → `[cleanup-sessions] 未发现问号占位标题的会话（0 条待处理）` |
| 判定 | PASS——v1.20.1 已把 3 条 `????` 改为可读标题，脚本按预期报 0 条；库未被写入 |

### 13.3 三条已定口径（留痕，不再复议）

| # | 口径 | 验证口径 |
|---|---|---|
| 1 | `list_docs` 每库 50 篇上限保持，超出显示「还有 N 篇未列出」，不做分页/搜索 | 代码走查 `format_doc_list` 截断文案；未新增分页/搜索参数 |
| 2 | 窄视口阈值保持 960px，1024px 平板横屏不收侧栏 | `MainLayout.vue` 媒体查询 `max-width: 959.98px` 与 `isNarrow` 阈值 `innerWidth < 960` 未改 |
| 3 | `uploads/` 不建，保持零引用 | 全仓 `uploads` / `UPLOAD_DIR` 仍 0 命中；未新建目录 |

### 13.4 执行记录

- 新增用例：`pytest tests/test_session_cleanup.py -q` → **4 passed**。
- 全量回归：`pytest tests -q` → **278 passed, 16 skipped, 2 warnings（232.41s）**（v1.20.1 基线 274 passed / 16 skipped）。
- 真实库 dry-run：`python src/main.py cleanup-sessions` → **0 条待处理**（未加 `--apply`）。
- 前端：本轮不涉及，未执行 `npm run build`。

## 13 回归补充：v1.20.3 人工走查四条修复（2026-11-05）

- **范围**：V-01 主语错配（内部组织问题拒答）/ V-03 联网引用卡 / V-04 引用噪声阈值 / V-02 首帧空态与导航高亮。V-05、V-06、V-07 按约定不动。
- **策略**：判定逻辑走离线单测（不调模型）；引用链路走真实后端复测（D2/D3/D4/D5，新 thread_id）；前端行为走既有浏览器 E2E + 一次真实 UI 观察。

### 13.1 新增用例（`tests/test_v1203_audit_fixes.py`，14 条）

| 组 | 用例 | 关键断言 |
|---|---|---|
| V-01 | `test_internal_org_question_positive` | 「我们公司 2026 Q4 营收目标」「我司…」「本部门…」「我们 … 营收目标」命中 |
| V-01 | `test_internal_org_question_public_knowledge_not_misfired` | 「大模型幻觉成因」「LangGraph 存储」「大模型内部注意力机制」「Transformer 内部结构」不命中 |
| V-03 | `test_web_citations_numbering_and_kind` | 正文 [1][3] → citations 只含 no=1/3，`kind="web"`，`chunk_index=None` |
| V-03 | `test_web_citations_without_markers_keeps_all` | 正文无编号时保留全部来源（不产生零引用） |
| V-03 | `test_web_citations_empty_sources` / `test_kb_citation_details_have_kind` | 空来源返回 []；知识库条 `kind="kb"` |
| V-04 | `test_prune_low_score_filters_noise` | 0.99 保留，0.01 / 1e-4 过滤 |
| V-04 | `test_prune_low_score_ratio_zero_disables_filter` | `ratio=0` 关闭过滤，全量保留 |
| V-04 | `test_prune_low_score_never_returns_empty` | 阈值高于最高分时仍保留最高分 1 条（防止「有依据却零引用」） |
| V-04 | `test_prune_low_score_keeps_relative_boundary` | `ratio=0.5` 保留 ≥0.25 的两条 |
| 分流 | `test_export_citations_web_route` / `kb_route` / `refuse_route_empty` | web/kb/refuse 三路由引用出口一致 |

### 13.2 既有用例调整

- `tests/test_weknora_v119x_p1.py` 联网引用落库断言：由「`citations == web_sources` 原结构」改为结构化明细（`no`/`source`/`section`/`kind="web"` 等），与 V-03 新口径对齐。

### 13.3 真实链路复测（修复后，2026-11-05）

| 用例 | 修复前 | 修复后 | 结论 |
|---|---|---|---|
| D5 我们公司 2026 Q4 营收目标 | `web` 14.62s / 未拒答 / 主体错配 | **`refuse` 3.92s / 零 token / 明确拒答** | ✅ V-01 |
| D2 差旅报销审批流程 | `kb` 引用 4 条（3 条 score≈1e-4 噪声） | **`kb` 引用 1 条（faq.md，score≈0.96）** | ✅ V-04 |
| D3 LangGraph checkpointer 存储 | `web` 10.51s / `citations=[]` | **`web` 12.16s / 3 条 `kind=web`** | ✅ V-03 |
| D4 2026 世界杯冠军 | `web` 12.02s / `citations=[]` | **`web` 12.59s / 4 条 `kind=web`，正文 [1][3][4][5] 对上** | ✅ V-03 |
| D1 大模型幻觉成因（对照） | `kb` 4.83/6.87s | `kb` 4.84/6.84s，引用一致 | ✅ 未误伤 |

- 前端真实 UI 观察：D4 同题在页面发起，引用卡出现 4 个「网页」徽标，展开后标题与 URL 可核对（`https://zh.wikipedia.org/…`），截图 `docs/审查-review/v1.20.2-manual-audit/after-v1203-web-citation.png`。
- 已知未处理：D3 检索结果中有一条 `fao.org` 的 404 页面被模型引用（搜索源质量问题，非引用结构问题），本轮不扩大改动，记录待后续评估。**（已在 §14 v1.20.4 处理）**

### 13.4 执行记录

- `pytest tests -q` → **291 passed, 16 skipped**（203.54s；skip 为未启用 E2E）。
- `npm run build` → **通过**（vue-tsc + vite，901ms）。
- `tests/e2e/run_e2e.ps1` → **16 passed / 29.39s**（含 `test_kb_overview_render`；骨架卡使用独立类名，避免被「数据已到」等待误判）。

---

## 14 回归补充：v1.20.4 检索脏源过滤（2026-11-05）

> 范围：联网检索结果里的失效页/错误页不得成为引用（D-01，`fao.org/faostat/en` 404 版面）。不涉 V-01 拒答口径、`citation_min_score_ratio=1.0`、FR-013 / FR-039、V-05 / V-06 / V-07。

### 14.1 事实核对（先取证再改）

| 检查 | 方式 | 结果 |
|---|---|---|
| Tavily 是否自带 404 | 直连 `POST {base}/search`，打印 D3 同题原始返回的 `title/score/url/content` | 首条 `url=https://www.fao.org/faostat/en`、`title="404 Error Page"`、`score=0.98557`、content 为 404 正文；**响应无 HTTP 状态字段** |
| 是否我们没校验就写入 | 读 `tools.py::web_search` / `graph.web_node` / `guard.citation::web_citations` | 三处均原样透传，引用只按正文 `[n]` 重排，**零可用性校验** |
| 该 URL 真实状态 | HEAD/GET（跟随重定向） | **200**（302 → `/faostat/en/` 渲染 404）——软 404，状态码防线无效 |

### 14.2 自动化用例（`tests/test_web_source_filter.py`，18 条）

| 组 | 覆盖点 | 条数 |
|---|---|---|
| 错误页特征 | D3 真实标题「404 Error Page」、`Page Not Found` / 中文「页面不存在」等、教程类标题（「如何修复 404」「404 状态码详解」）不误杀、标题不命中时正文前 200 字兜底 | 6 |
| 域名黑名单 | 精确命中、子域命中、逗号分隔多域名、`evil-fao.org` 不因含 `fao.org` 被误伤 | 4 |
| HTTP 状态 | 404/503 剔除；403 放行；None（网络异常）放行；死码集合可配；关闭校验后全保留 | 4 |
| 组合 | fao 被剔 + 正常来源保留 + 重复 URL 去重 | 2 |
| 工具集成 | 全过滤返回哨兵；过滤后从 1 重编号；env 黑名单生效；空结果不误报为过滤 | 1 类（4 断言） |
| 图节点降级 | 全过滤 → `WEB_NO_SOURCE_ANSWER`、`web_sources=[]`、`citations=[]` | 1 |

### 14.3 真实链路复测（新 thread_id `dirty-source-fix-20261105-*`）

| 用例 | 过滤前 | 过滤后 | 结论 |
|---|---|---|---|
| D3 LangGraph checkpointer | 候选 8 / 引用 3（含 1 条 fao 404） | **候选 8 → 保留 7（剔除 `error_page`）/ 引用 2**，2/2 URL 实测 200 | ✅ D-01 |
| D4 2026 世界杯冠军 | 候选 8 / 引用 4 | **候选 8 → 保留 8 / 引用 5** | ✅ 未误杀 |
| D1 大模型幻觉（对照） | `kb` / 1 条 | `kb` / 1 条 | ✅ 不受影响 |
| D2 差旅报销（对照） | `kb` / 1 条 | `kb` / 1 条 | ✅ 不受影响 |
| D5 公司营收目标（对照） | `refuse` / 0 条 | `refuse` / 0 条 | ✅ 仍拒答 |

URL 实测方式：对每条 `kind=web` 引用先 HEAD（失败/405 回退 GET，跟随 302/301），记录最终状态码与 `<title>`。D4 中维基 / RFI / VOA 在本机超时（WinError 10060，网络不可达）、百科 403（反爬）——按口径放行，如实记录，不当作死链。

### 14.4 执行记录

- `pytest tests -q` → **309 passed, 16 skipped**（210.00s；skip 为未启用 E2E）。
- 本轮未改前端；`npm run build` 沿用 v1.20.3 **通过**。
- `tests/e2e/run_e2e.ps1` → **16 passed / 29.79s**（后端已换新代码，前端用例全绿，说明过滤未影响既有交互链路）。

---

## 15 回归补充：v1.21.0 FR-013 追问澄清（方案 B，2026-11-06）

> 范围：策略 ② 条件触发为主、异常/离线降级 ③ 非阻断附注。演示库为**构造样本·非真实业务数据**，默认库 28 片段与 FAQ 库 2 片段不动。
> 不涉：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤与「过滤前重编号」。

### 15.1 触发与豁免矩阵

| 场景 | 期望 | 依据 |
|---|---|---|
| 多值冲突（同参数不同城市/职级/年度/口径，问句未给限定） | `route=clarify`，一条反问，零引用，不调模型 | FR-013 主路径 |
| 极窄缺参数白名单（标准/额度/上限/目标/比例/期限）且无单一取值 | `route=clarify` | FR-013 辅路径 |
| D1/D2 高分单一取值 | 正常 `kb`，不被反问 | 不该问不问 |
| D5 内部组织问题无依据 | 仍 `refuse`（V-01 先于澄清） | 不破坏 V-01 |
| `@mention` / 附件分支 | 显式豁免，正常作答 | 用户显式限定 |
| 赛事比分 | 走 web 分支，不触发澄清、不推算 | 既有口径 |
| 指令型提问（整理成表格/翻译/总结等） | 维持 fallback 原行为 | 防止把指令当缺参 |
| 判定器异常 | 正常作答 + 末尾附注（不阻断） | 降级路径 |
| 离线模式 | 正常作答 + 末尾附注，且附注仅在检出时出现 | 降级路径 |
| `clarify_enabled=false` | 全部回到 v1.20.4 行为 | 可配置 |

### 15.2 验证层级

- 单测：内存级构造样本（片段文本 + 分数），覆盖判定器正反例、模板话术、附注开关；`tests/test_clarify.py` 共 15 条；
- 真实链路：独立演示库（`kb_clarify_demo`）+ 默认库反例；
- 全量：`pytest tests -q` + 前端有改动则 `npm run build` + `tests/e2e/run_e2e.ps1`。

### 15.3 演示库位置与清理（构造样本）

| 项 | 内容 |
|---|---|
| 样本文件 | `tests/fixtures/clarify/北京住宿标准-构造样本.md`、`上海住宿标准-构造样本.md`；正文首行均标注「【构造样本·非真实业务数据】」 |
| 构建脚本 | `tests/fixtures/clarify/build_demo_kb.py`（`build()` / `cleanup()`）；离线模式拒绝构建 |
| 注册表 | 库名「演示库-FR013澄清（构造样本）」，collection `kb_clarify_demo`，`enabled=1`，4 个片段 |
| 清理 | `python tests/fixtures/clarify/build_demo_kb.py --cleanup`：删除 collection 与注册行；验证产生的 `memory` pending 行同步清理（本次已清 id 50–59） |
| 默认库 | `kb_collection` 28 片段、`kb_FAQ_hezk` 2 片段，验证前后计数一致 |

### 15.4 实测结果（2026-11-06）

- `pytest tests -q`：**324 passed, 16 skipped**；
- `npm run build`：成功；
- `tests/e2e/run_e2e.ps1`：**16 passed**；
- 真实链路：演示库冲突问句 `route=clarify`（0 片段、单条反问、0.9s）；D1/D2 `kb`、D5 `refuse`、赛事比分 `web`、@mention 与附件正常 `kb`；判定器异常 → `kb` + 附注；
- API 级：`final` 中 `route=clarify`、`score=null`、`citations=[]`；`message_usage.route=clarify` 且 token 为空；`qa_record.refused=0`。

## 16 v1.22.0 评测集管理（FR-039）测试

### 16.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（db） | `tests/test_eval_sets.py::TestDbEvalSet` | 建表幂等、默认集播种只一次（10 题）、CRUD |
| 接口 | `tests/test_eval_sets.py::TestEvalSetApiAuth` / `TestEvalSetApiCrud` | 401 / 403 / 404、CRUD 正常路径、7 类非法入参 400、重名 400 |
| 接口（导入导出） | `tests/test_eval_sets.py::TestEvalSetImportExport` | `data/eval_dataset.json` 导入 10 题、导出可被 `eval.dataset.load_dataset` 读取、超限拦截、坏 JSON 400 |
| 接口（评测） | `tests/test_eval_sets.py::TestEvalSetRun` | 离线夹具默认 10 题端到端（`total=10`、`details` 长度 10、字段齐全）、未知 kb 404 |
| CLI 兼容 | 手工/接口导出文件 | `load_dataset` 读取导出文件 10 条 |
| E2E | `tests/e2e/test_frontend_eval_sets.py` | 管理端新建→卡片出现→删除；员工端 `/toolbox` 被重定向且无评测集页签 |

### 16.2 实测结果（2026-11-06，已验证）

| 项 | 实际结果 |
|---|---|
| `pytest tests -q` | **344 passed, 16 skipped, 2 warnings in 193.19s**（v1.21.0 基线 324 passed，新增 20 条） |
| `npm run build` | 退出码 0（构建成功） |
| `tests/e2e/run_e2e.ps1 -q` | **18 passed**（v1.21.0 基线 16，新增 2 条） |
| CLI `eval --offline --dataset data/eval_dataset.json` | 10/10 PASS（正向命中率 100%、拒答正确率 100%） |
| 触发评测端到端 | 离线夹具默认集：`total=10`、`details` 长度 10 |

### 16.3 回归边界

- `eval.dataset.load_dataset` / `save_dataset` 签名与 JSON 格式未改，CLI `eval --dataset` 行为不变；
- 未触碰 V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤、v1.21.0 clarify 路由；
- 新增 `eval_set` 表为 `CREATE TABLE IF NOT EXISTS`，老库启动即自动补表并播种默认集，不影响既有表。

## 17 v1.22.1 评测完整性指标与 V-01 补词（2026-11-06）

### 17.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（覆盖率） | `tests/test_eval_completeness.py` | 未登记返回 `None`；两块全中 = 1.0；缺块 = 0.5 且 `missing` 指名；Top-N 截断；`chunk_index` 缺失退化按 section；宏平均与空集合；登记表题面必须存在于 v2 题集 |
| 单元（V-01 补词） | `tests/test_v1203_audit_fixes.py::test_internal_org_question_org_data_storage` | 正例 3（公司/企业/部门 + 内部记录 + 存放动作）；反例 6（只有组织 + 业务概念、无仓储动作） |
| 数据驱动回归 | `tests/test_v1203_audit_fixes.py::test_eval_v2_positives_not_misfired_by_v01` | v2 题集全部 67 条正向题不得被 V-01 误判 |
| 指标集成 | `eval.metrics.EvalReport.summary()` | 覆盖率为 0 题时不输出该指标；登记题输出 `必需块 found/required` |
| 真实库实测 | 手工 `run_eval`（28 块真实库） | 必需块覆盖率 87.50%（4 题，单块题不计） |

### 17.2 实测结果

| 项 | 实际结果 |
|---|---|
| `pytest tests/test_eval_completeness.py tests/test_v1203_audit_fixes.py -q` | **22 passed** |
| `pytest tests -q`（全量） | 见 §17.3（本轮全量回归回填） |
| `npm run build` | 见 §17.3 |
| `tests/e2e/run_e2e.ps1 -q` | 见 §17.3 |
| 必需块覆盖率（真实库 28 块） | **87.50%**（42 = 2/2、61 = 1/2、67 = 3/3、68 = 2/2） |

### 17.3 本轮全量回归

- `pytest tests -q`：**353 passed, 18 skipped, 2 warnings in 176.02s**（较 v1.22.0 的 344 passed 增加 9 条；skip +2 为 E2E 目录在未设 `E2E_BASE_URL` 时的门控跳过）；
- `npm run build`：退出码 0，`✓ built in 1.04s`（仅 chunk >500 kB 的既有告警）；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 38.93s**（前后端真实起服：`/api/health` → `{"status":"ok","offline":false}`，前端 5173 返回 200）。

### 17.4 回归边界

- `REQUIRED_BLOCKS` 只登记经语料取证的 4 题，未登记题一律 `coverage=None`，不参与分母；
- V-01 仅新增 `_ORG_DATA_STORAGE` 一个窄口径分支，原有三分支与拒答文案未改；
- 未改任何默认检索参数（`top_k=4` / `hybrid_candidate_k=16` / `rerank_refuse_threshold=0.50` / `refuse_threshold=0.39`）；
- 短文本打分仅做诊断，未改代码，方案待用户拍板。

## 18 v1.23.0 结构化切分重建（2026-11-06）

### 18.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（切分器） | `tests/test_structured_splitter.py` | 标题建 section、不跨标题合并；表格整块转结构化文本（无竖线碎片）；列表 / 代码块整块保留；超长段按语义边界细切；父子块 `parent_content` 与 `expand_to_parent`；`.kbignore` 排除规则 |
| 单元（索引） | `tests/test_structured_splitter.py` / `tests/test_indexer.py` | 结构化 `chunk_index` 保留源内序号；ID 仍为 `source::chunk_index`；引用可溯源 |
| 单元（覆盖率） | `tests/test_eval_completeness.py` | 42 改单块断言；61 partial 用 ATS#10；Top-N 截断；未登记题不参与分母 |
| 配置回归 | 全量 `pytest tests` | 默认参数快照（`split_child_target_chars=150` / `max=200` / `min=100` / overlap=0 / `parent_expansion_enabled=true`） |
| 真实库实测 | `run_eval`（45 块新库） | 89 题全量：基线 28 块 / 改后 45 块 / 改后阈值 0.39 三列对照 |
| 端到端 | `tests/e2e/run_e2e.ps1 -q` | 前后端真实起服，问答 / 引用 / 会话 / 知识库 / 管理全模块 |

### 18.2 改前基线（28 块，阈值 0.50）

| 指标 | 实测值 |
|---|---|
| 命中率 hit_rate | 0.940299（63/67） |
| 拒答准确率 refusal_accuracy | 0.954545（21/22） |
| Top-1 准确率 | 0.985075（66/67） |
| MRR@10 | 0.992537 |
| 必需块覆盖率 | 0.875（4 题：42 1.0 / 61 0.5 / 67 1.0 / 68 1.0） |
| 28 号 Top-1 | `拒答机制#7` 0.290307 → 低于阈值，FAIL |
| 47 号 Top-1 | `格式规范#6` 0.224686 → FAIL |
| 61 号 Top-1 | `四、踩坑记录#13` 0.162863（正确节排名 2）→ FAIL，覆盖率 0.5 |
| 62 号 Top-1 | `格式规范#6` 0.588279 → PASS |

### 18.3 改后结果（45 块）

| 指标 | 改后阈值 0.50 | 改后阈值 0.39 | 基线（28 块 / 0.50） |
|---|---|---|---|
| 命中率 | 0.940299（63/67） | **0.970149（65/67）** | 0.940299 |
| 拒答准确率 | 0.954545（21/22） | 0.954545（21/22） | 0.954545 |
| Top-1 准确率 | 0.985075（66/67） | 0.985075（66/67） | 0.985075 |
| MRR@10 | 0.992537 | 0.992537 | 0.992537 |
| 必需块覆盖率 | 0.666667（4 题） | 0.666667（4 题） | 0.875 |

四道关键题（阈值 0.39）：

| 题号 | 期望节 | 改前 Top-1 / 分数 | 改后 Top-1 / 分数 | 结论 |
|---|---|---|---|---|
| 28 | 拒答机制 | `拒答机制#7` 0.290307 | `拒答机制#14` **0.457678** | FAIL → **PASS** |
| 47 | 格式规范 | `格式规范#6` 0.224686 | `格式规范#8` 0.276363 | 仍 FAIL（分数 +0.0517，未过阈值） |
| 61 | 2.3 ATS 优化 | `踩坑记录#13` 0.162863 | `2.3 ATS…#10` **0.082355** | 节排名 1→正确，但分数更低，仍 FAIL；覆盖率 0.5 |
| 62 | 格式规范 | `格式规范#6` 0.588279 | `格式规范#8` **0.435615** | PASS（0.50 下 FAIL，0.39 下恢复） |

其余通过状态变化：66 号 FAIL → PASS（0.495039 → 0.706069，Top-1 由 `RAG 检索增强生成#2` 变为 `Embedding 向量化#6`，节排名 1→2）。

### 18.4 阈值重标（实测分布）

| 参数 | 结论 | 依据 |
|---|---|---|
| `rerank_refuse_threshold` | **0.50 → 0.39** | 负样本主体上界 0.3335（77 号 QPS 上限），硬负例 0.7924（81 号文档语言，无法靠阈值拒绝）；正样本低尾 61=0.0824、47=0.2764、62=0.4356、28=0.4577。取 (0.3335, 0.4356) 的中点 ≈0.385 → 0.39。区间内结果等价；0.50 与 0.39 的拒答正确率同为 21/22，但 0.50 多误伤 28/62 两道正向题 |
| `citation_min_score_ratio` | 维持 1.0 | 1.0 时正向题 67/67 保留正确 section，平均约 1.37 条引用；放宽不增加覆盖率，仅增多噪声引用 |
| `hybrid_candidate_k` | 维持 16 | 候选池扫描：8 时 pool_recall 0.9851，12 起 1.0 饱和，16 留余量；24/32 不再增加召回，只增加重排成本 |
| `rrf_k` | 维持 60 | 16 候选档位下实测对结果无影响 |

> 说明：阈值选择依据正负样本分隔带与误伤代价，不以指标好看为目标。若只追求拒答准确率，0.39 与 0.50 等价；选 0.39 是因为它同时救回 2 道正向题且不引入新的负样本误放。

### 18.5 片段数与 section 分布

| 库 | 改前 | 改后 | 说明 |
|---|---|---|---|
| `kb_collection` | 28 | **45** | AI产品知识库 10→18；产品发布说明.txt 1→2；产品发布说明.docx 1→1；简历写作规范 16→24 |
| `kb_FAQ_hezk` | 2 | 2 | faq.md 两个 section 各 1 块 |
| `kb_clarify_demo` | 4 | 6 | 每份构造样本 2→3 块（正文 1 + 标准节 2） |

45 块的 block_type 构成：paragraph 29 / list 9 / table 4 / code 3。表格 4 块全部整块保留并转结构化文本，未产生竖线碎片；列表 9 块、代码 3 块均未被字数硬断。

### 18.6 诚实的失败项

1. **47 号仍 FAIL**：Top-1 已定位到正确节 `格式规范#8`，但 rerank 分数 0.276363 仍低于 0.39。切分只解决「定位到正确节」，未解决短文本打分偏低。
2. **61 号仍 FAIL 且分数下降**：Top-1 从错误的 `踩坑记录#13` 变为正确的 `ATS#10`，但分数 0.082355（改前 0.162863）。向量检索层面已打到正确块，rerank 对简历类列表块系统性偏低。
3. **必需块覆盖率 0.875 → 0.666667**：67 号缺 `引用与溯源#12`、68 号缺 `格式规范#8`，均因重建后块粒度变细、top4 容纳不下多节证据；42 号仍 1.0、61 号仍 0.5。这是加块带来的真实干扰项代价，未通过调整分母掩盖。
4. **62 号分数下降**（0.588279 → 0.435615）：仍 PASS，但余量变小；在 0.50 阈值下会 FAIL。
5. **66 号 Top-1 由对变错**（`RAG#2` → `Embedding#6`），靠节排名 2 与阈值 0.39 才 PASS；Top-1 总数未变（66/67）。

### 18.7 本轮全量回归

- `pytest tests -q`：**366 passed, 18 skipped, 2 warnings in 273.90s**；
- `npm run build`：退出码 0，`✓ built in 11.18s`（仅 chunk >500 kB 的既有告警）；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 53.62s**（`/api/health` → `{"status":"ok","offline":false}`，前端 5173 返回 200）。

### 18.8 回归边界

- `data/` 源文件未修改；`data/.kbignore` 仅排除 `_test_seed_*.md` 与 `faq.md`，用于保证默认库语料可复现；
- 未改 V-01 拒答口径、v1.20.4 脏源过滤、v1.21.0 clarify 行为、v1.22.0 评测集接口口径；
- 仅调整 `rerank_refuse_threshold`（0.50 → 0.39），`citation_min_score_ratio` / `hybrid_candidate_k` / `rrf_k` 均保持原值并有扫描依据；
- 引用仍指向子块真实来源（`source + section + chunk_index`），父块只替换喂模型的正文，不改变引用条数与顺序。

## 19 v1.23.1 时效锚词分话题 + get_weather 真实数据源（2026-11-06）

### 19.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（锚词分话题） | `tests/test_v1231_weather_anchor.py::TestScoreTopic` | `_is_score_topic` 正反例（赛果话题 6 例命中 / 天气·新闻 4 例不命中）；`_expand_recency_query` 仅赛果话题追加锚词、已有锚词不重复 |
| 单元（web_search 分支） | `tests/test_v1231_weather_anchor.py::TestWebSearchTopicSplit` | 赛果话题全量增强（news + days=2 + 12 条 + 5 词排除 + 时效提示）；**天气问法无锚词**（qa_record id=365 回归取证）、排除词收窄 `[前瞻, 预测]`、无时效提示；新闻话题同理 |
| 单元（get_weather 实况） | `tests/test_v1231_weather_anchor.py::TestGetWeatherLive` | 重庆两江新区实况 mock；经纬度传参正确；网络失败回落演示表（输出与旧版逐字一致）；未知城市引导含重庆；离线模式不发请求（FR-038） |
| 单元（Open-Meteo 客户端） | `tests/test_v1231_weather_anchor.py::TestFetchOpenMeteo` | 全字段成功串接；缺字段 / 空响应 / 网络异常 → None；未知 WMO code 显示代码值 |
| 回归 | `tests/test_weknora_v119x_p1.py` | 时效用例 1 条更新（新闻话题断言反转：无锚词 / 排除词收窄 / 无提示）；其余 17 条不动 |
| 全量 | `pytest tests --ignore=tests/e2e` | **383 passed**（193.56s），零失败零跳过新增 |

### 19.2 实跑验证

| 场景 | 输入 | 结果 |
|---|---|---|
| 真实实况 | `get_weather('重庆两江新区')` | 「重庆两江新区今日天气：阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）。」 |
| 真实实况 | `get_weather('北京')` | 「北京今日天气：晴，气温 5.8℃，风速 2.7km/h，湿度 47%（数据源：Open-Meteo 实况）。」 |
| 未知城市 | `get_weather('火星')` | 引导文案列出 7 城（含重庆/两江新区），与旧口径一致 |

### 19.3 边界口径

- `npm run build` 沿用 v1.23.0 结果（本轮未改前端）；E2E 沿用 v1.23.0（18 passed）；
- `_RECENCY_QUERY_RE` 未改——时效判定与召回窗口口径不变，只区分锚词与赛果语境提示；
- 演示表 `_WEATHER_DEMO` 5 城保留（离线口径与降级输出不变，`test_agent_tools.py` 既有断言零改动通过）。

## 20 v1.24.0 双覆盖率 + 表格重排补偿 + 多信号拒答（2026-11-06）

### 20.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（可用覆盖率） | `tests/test_eval_completeness.py`（新增 7 条） | 阈值过滤后统计、被拒答题为 0、零引用、未登记不入分母、父子块重复只计一次、`ratio=0` 关闭过滤、双口径聚合 |
| 单元（表格前缀） | `tests/test_hybrid.py`（新增 2 条） | `_rerank_text` 仅表格块拼路径；payload 含前缀但返回值仍是原始 Document |
| 单元（多信号拒答） | `tests/test_v1203_audit_fixes.py`（新增 8 条） | 维度词抽取、81 合议拒答、维度词已出现不拒、已收录维度不拒、高置信带豁免、无主题词不拒、开关回退、基础阈值仍接管远域负例 |
| 评测 | `_tmp_dual_cov.py`（临时，已清理） | 89 题双覆盖率 + 拒答信号落 JSON |
| 对照实验 | `_tmp_rerank_prefix.py`（临时，已清理） | A 基线 / B 全块 / C 仅表格三组 rerank 对照 |

### 20.2 判据与门槛的测试化

- 重排补偿有效性判据写死在实验脚本中：目标题跨阈 + 对照题变化 ≤0.004 + 负样本不越阈；结论与原始分数落 `docs/审查-review/v1.24.0-rerank-prefix/report.md`。
- 多信号每个门槛都有分布依据（0.95 高置信带、0.5 主题词覆盖、维度词表），逐条写入功能规格 §12.7 与 LLD §6.18.2；未使用 `same_section` / `gap` / 可用覆盖率参与判定。
- 8 条新增多信号单测覆盖「拒 / 不拒 / 回退」三态，避免只测成功路径（383 + 7 + 2 + 8 = 400）。

### 20.3 本轮全量回归

- `pytest tests -q`：**400 passed, 18 skipped, 2 warnings**（较 v1.23.1 的 383 增加 17 条）；
- `npm run build`（frontend）：退出码 0，`✓ built in 995ms`（仅 chunk >500 kB 的既有告警；本轮未改前端）；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 41.10s**（需先启动前端 5173；首次运行时前端未起导致 18 skipped，已补跑）。

### 20.4 评测数字

| 指标 | v1.23.1 | v1.24.0 |
|---|---|---|
| 正向命中率 | 97.01%（65/67） | **98.51%（66/67）** |
| 拒答正确率 | 95.45%（21/22） | **100%（22/22）** |
| 候选覆盖率 | 66.67% | **79.17%** |
| 可用覆盖率 | —（未统计） | **54.17%** |

### 20.5 失败项

1. 61 号仍误拒（Top-1 0.0843，`by=score`），非本轮新增；
2. 68 号 `格式规范#8` 0.3852 < 0.39，可用覆盖率仍 1/2；
3. 全块拼路径方案被实验否决（77 号越阈、14 号 -0.0899），未落地。

## 21 v1.23.2 get_weather 全国地区支持（2026-11-06）

> 注：另一并行会话的 v1.24.0 已先行占用 §20；本节顺延 §21，版本号按时间线仍为 v1.23.2（基于 v1.23.1）。

### 21.1 测试范围

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| 单元（坐标表） | `tests/test_v1232_weather_nationwide.py::TestGeoTable` | 3257+ 行加载；直辖市/区县/地级市在表；**文件缺失/损坏降级 7 键表**（北京可查、成都 None） |
| 单元（归一化） | `::TestNormalize` | 剥后缀（重庆市→重庆）；补后缀（深圳→深圳市）；纯名四变体 |
| 单元（解析消歧） | `::TestResolve` | 地级市/区县/剥后缀重试；**同名消歧**（南山区→深圳非鹤岗）；**组合拆分**（深圳南山区/上海浦东新区/重庆两江新区/北京海淀区）；港澳可查台北如实 None；未知 None |
| 单元（get_weather） | `::TestGetWeatherNationwide` | 成都实况 mock 带全路径；未知地名示例引导；**Open-Meteo 失败如实「暂时不可用」**；演示表城市失败回演示串；**离线零请求**（FR-038）；坐标传参正确 |
| 回归 | v1.23.1 / test_agent_tools | 6 条断言按全国口径更新（引导文案/全路径/演示降级） |
| 全量 | `pytest tests --ignore=tests/e2e` | **421 passed**（221.19s） |

### 21.2 实跑验证

| 输入 | 输出（节选） |
|---|---|
| 成都 | 四川省成都市今日天气：晴，气温 17.5℃…（Open-Meteo 实况） |
| 重庆两江新区 | 重庆市重庆城区两江新区…毛毛雨（轻），18.4℃ |
| 乌鲁木齐 | 新疆维吾尔自治区乌鲁木齐市…阴，3.6℃ |
| 哈尔滨 | 黑龙江省哈尔滨市…多云，-7.5℃ |
| 香港 | 27.4℃ 毛毛雨（中）；台北 → 如实「暂未找到」 |

### 21.3 边界口径

- `data/cn_geo.json` 为静态快照（AreaCity 2025.251231.260403），行政区划变更需重新生成；
- Open-Meteo Geocoding 中文 API 经实测**不采用**（区县缺失 + 同名误配），结论留痕 LLD §6.16。

## 22 v1.23.3 工具完整性补齐（2026-11-06）

| 层 | 用例文件 | 覆盖 |
|---|---|---|
| employee | `tests/test_v1233_tool_completion.py::TestEmployee` | 读库含 mobile/email；库异常回退静态表；未命中列花名册 |
| date_calc | `::TestParseDate` / `::TestDateCalc` | 三种日期格式；today/weekday/diff/add；非法日期与非法 op |
| exchange_rate | `::TestExchangeRate` | 换算正确；未知币种列常见币种；**网络失败如实报错不编数** |
| unit_convert | `::TestUnitConvert` | 长度/重量/面积/数据；温度三向含 -40C=-40F、0C=273.15K；未知单位列清单 |
| 注册/路由 | `::TestRegistryAndIntent` | REGISTRY/CATALOG 同步；意图命中三组问法；不误伤知识库题 |
| 种子 | `::TestSeedV8` | 数据分析师三工具 + service_id=3；seed_version=8；**幂等跑两遍一致**；employee 播种 4 人 |
| 全量 | `pytest tests --ignore=tests/e2e` | **458 passed**（257.68s） |

实跑：李娜查库命中；+100 天=2027-02-14 星期日；100 USD=668.2525 CNY；100 磅=45.3592 公斤。

## 24 v1.27.0 可答性判定（FR-050，2026-11-06）

**目标**：验证证据可答性闸门在「不掉正向、不破负向」的前提下，拒掉词表外近域题，且延迟增量 ≤600ms。

### 24.1 测试范围

| 层 | 内容 |
|---|---|
| 单元测试 | `tests/test_v1270_answerability.py`：JSON 解析、开关/离线返回 None、空证据、可答/不可答、异常与不可解析降级、证据裁剪 |
| 对照实验 | A0（关闭）/ A2（Qwen2.5-14B 真实检索），123 题 = 67 正 + 22 负 + 10 H + 24 留出 |
| 模型选型 | Qwen2.5-14B / 32B / 7B / deepseek-chat（缓存证据 77 条 + 真实检索复测） |
| 引用真实性 | 67 条正向逐题生成，校验引用编号范围与引用句—正文二元组重合 |
| 回归 | 全量 pytest、`npm run build`、E2E |

### 24.2 通过标准（先写死）

1. 正向 **67/67** 作答；
2. 原负向 **22/22** 拒答；
3. H1–H10 **≥7/10** 拒答；
4. 端到端 p50 增量 **≤600ms**（同时报朴素前后差与配对增量）；
5. 引用真实性 **0 例**「判可答但引用对不上正文」；
6. `answerability_enabled=False` 可完全回退；
7. 留出集报告拒答率（基线可答样本中新增拒答比例）。

### 24.3 实测结果

| 项 | 结果 |
|---|---|
| 单测 | 9 passed |
| 正向 | 67/67 |
| 原负向 | 22/22 |
| H 拒答 | 9/10（H6 语料确有导出 PDF，属正确可答） |
| 判定延迟 | p50 489ms / p95 663ms |
| 端到端 | p50 944→1511ms（+567ms）；配对增量 p50 430ms |
| token | 输入均 778、输出均 9.8 |
| 留出集 | 13/15 = 86.7%（基线可答样本） |
| 引用真实性 | 66/66 通过 |

### 24.4 不通过时的处置

四条硬指标任一不过 → 不落地，把实验数据与根因写入 README「能力边界」；不得调阈值、改判据或缩小测试面。

### 24.5 回归实测（2026-11-06）

| 项 | 命令 | 结果 |
|---|---|---|
| 单测 | `pytest tests/test_v1270_answerability.py -q` | **9 passed** |
| 全量 | `pytest tests -q` | **483 passed, 18 skipped**（189.16s；collect 501） |
| 前端构建 | `npm run build` | **退出码 0**（895ms） |
| E2E | `tests/e2e/run_e2e.ps1`（后端 8000 + Vite 5173） | **18 passed**（36.38s） |

### 24.6 未达标 / 边界项（如实记录）

| 项 | 实测 | 说明 |
|---|---|---|
| H6「支持哪些导出格式」 | 判**可答** | 语料确有「导出 PDF」类表述，判定正确；H 仍 9/10 达标 |
| 留出集漏拒 1/15 | 「知识库切分后每个块保留的元数据字段名是什么？」判可答 | 证据含 metadata 字段相关表述，判定认为槽已陈述；基线亦作答，非新增误放行 |
| 留出集漏拒 2/15 | 「知识库切分时块大小从 800 收敛到 600，依据的指标是什么？」判可答 | 证据含「命中率」等调优依据表述，判定认为槽已陈述 |
| 查询改写 +103% 降延迟 | **未实测** | 本轮未用「客户端复用 + 小 max_tokens」复测改写链路，属未完成项，不宣称已优化 |
| 判定 max 延迟 | 1504ms | p50/p95 达标，长尾由 3s 硬超时兜底（超时即不拒） |

## 23 v1.26.0 知识库查询改写门禁（FR-048，2026-11-06）

### 23.1 测试目标与判据

验证「仅基础检索已判定拒答时做一次文档式改写重检索」是否满足：负向 22 条**零新增放行**、正向**零新增误伤**、61 号跨阈、同义问法鲁棒性提升；同时量化延迟与 token 代价。判据先写死于 `docs/审查-review/v1.26.0-query-rewrite/design.md`，跑完只追加结果、不改判据。

### 23.2 测试范围

| 层 | 用例 / 资产 | 覆盖 |
|---|---|---|
| 单元 | `tests/test_v1260_query_expand.py`（14 条） | 开关关闭 / 离线 / 空问 / 异常降级；`_clean` 前缀与引号清洗；超长、空输出、与原问等价 → `None`；`expand_and_retrieve` 只替换 query 并透传参数；图路由扩展分支把 fallback 抬为 kb；开关关闭保持 fallback |
| 对照实验 | `docs/审查-review/v1.26.0-query-rewrite/raw.json` | 109 题 × A/B/C/D：61 号、67 正向、22 负向、H1–H10、10 条同义问法逐题分数与拒答状态 |
| 模型层 | `rewrites.json` / `latency.json` / `metrics.json` | 改写文本留痕、12 题顺序计时（p50/p95）、LLM token 与 rerank 送评字符数 |
| 在线评测 | `eval_after.json` | 89 题逐题明细（正向命中 67/67、拒答 22/22、81 号仍 `scope_miss`） |
| 图路由 | `test_graph_expand_branch_lifts_fallback_to_kb` | `@mention` / 附件分支不进入扩展（代码门禁 + 单测断言） |
| 回归 | 全量 `pytest tests --ignore=tests/e2e` | 不破坏既有链路 |

### 23.3 进入 / 退出条件

- 进入：设计判据已定稿；`data/`、v1.20.4 脏源过滤、v1.21.0 clarify、v1.22.0 评测集接口、V-01 判据均未改动。
- 退出：硬门槛两条同时满足；60 秒级 p50/p95 与 token 增量已记录；关闭开关可完全回退；全量 pytest / build / E2E 通过。

### 23.4 对照实验结果

门禁策略（仅拒答后扩展）：

| 组 | 正向命中 | 负向拒答 | H1–H10 被作答 | 同义跨阈 | 61 号 |
|---|---|---|---|---|---|
| A 不改写 | 66/67 | 22/22 | 0/10 | 4/10 | 0.0843 |
| B 单次改写 | **67/67** | **22/22** | 0/10 | **8/10** | **0.8198** |
| C 多查询扩展 | 67/67 | 22/22 | 0/10 | 8/10 | 0.5101 |
| D 关键词扩展 | 67/67 | 17/22 | 0/10 | 10/10 | 0.6167 |

- D 淘汰：N72 0.0008→0.9804、N77 0.3343→0.8349、N78 0.0138→0.9009、N79 0.0331→0.8795、N81 0.7924→0.9618，5 条「拒→答」；
- C 淘汰：门槛与 B 相同，但单请求 p95 2.32s→4.36s（+293%）、rerank 送评 3313→9820 字符（+196%）；
- B 统一策略曾误伤 P33（0.9698→0.3420）、P56（0.9322→0.0443），门禁策略下不触发扩展，误伤归零。

### 23.5 成本实测

| 指标 | A | B | C | D |
|---|---|---|---|---|
| p50（12 题顺序） | 1.00s | 2.03s | 3.93s | 2.10s |
| p95 | 1.31s | 2.32s | 4.36s | 2.20s |
| 额外 LLM token / 次 | — | +230 | +250（3 次调用） | +250 |
| rerank 送评字符 | 3313 | 3424（+3.4%） | 9820（+196%） | — |

B 单条扩展请求 +103%，超过 50% 成本上限；但触发面仅限被拒请求（89 题中 23 道，折算整体约 +0.27s / +26%），收益为主指标跨阈 + 同义鲁棒性 4/10→8/10，按「收益足够才采纳并明示」条款采纳。

### 23.6 全量回归

- `pytest tests -q --ignore=tests/e2e`：**458 passed, 0 failed**（256.07s）；
- `npm run build`（frontend）：退出码 0，`✓ built in 1.13s`（仅既有 chunk 体积告警）；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed**（41.14s）。

### 23.7 失败项

1. 同义问法 S6（0.0385）、S8（0.2816）改写后仍未跨阈；C 可修 S8 但延迟不可接受；
2. H1–H10 虽 0/10 被作答，但 v1.25.0 记录的词表外近域漏检边界依旧存在（本轮不处理）；
3. 单条扩展请求延迟 +103%，超过 50% 上限，仅因触发面窄与主指标收益采纳。

## 23 v1.23.4 python_repl 代码执行（2026-11-06）

| 层 | 用例 | 覆盖 |
|---|---|---|
| 合法执行 | math.factorial / 中文字符串反转+列表推导 / statistics.mean | 全部正确（含 -X utf8 中文口径） |
| 静态闸 | import os·socket·urllib / open·eval·exec / os.sep Name / math.os 白名单子属性 | 前四拒绝；math.os 运行时 AttributeError 兜底（LLD §6.18.3 口径） |
| 运行时 | 1/0 错误透传 / while True 超时 / 空代码 / 10^6 字符截断 / 单表达式自动 print | 全部符合 |
| 注册/意图 | REGISTRY/CATALOG 同步；6 组命中 + 2 组不误伤 | 通过 |
| 全量 | `pytest tests --ignore=tests/e2e` | **483 passed**（227.53s） |

## 25 v1.28.0 全链路分段计时 + 工程完备性（2026-11-06）

**目标**：先观测、后建设。七段耗时可按请求查；补齐评测异步化、容器化、CI 与启动期配置校验；**行为零差异**（67/67、22/22、9/10、13/15），不改任何检索/判定参数。

### 25.1 测试范围

| 层 | 内容 |
|---|---|
| 观测 | `obs.timing` 七段（rewrite/expand/retrieve/fuse/rerank/answerability/generate）落 `logs/timing.jsonl`；`/api/timings` 三接口（admin）；开关关闭零开销 |
| 剖面 | 89 题评测口径（plain n=66 / expand n=23）+ 真实问答口径（kb n=8）+ 多轮改写 n=6 |
| 扩展优化 | 客户端实例复用 + `query_expand_max_tokens=128`，同题 10 组配对前后对比 |
| 异步评测 | `POST /api/eval-sets/{id}/run-async` + `GET /api/eval-tasks[/{id}]`；与同步逐题同分对照 |
| 容器化 | 后端 + 前端 compose 真实构建、启动、健康检查、容器内真实问答、镜像明文密钥扫描 |
| CI | `.github/workflows/ci.yml` + 本地等价 `scripts/ci.ps1` |
| 配置校验 | `validate_config()`：密钥/枚举/区间/非空四类，启动即失败 |
| 回归 | 全量 pytest、`npm run build`、E2E、四项行为指标复核 |

### 25.2 通过标准（先写死）

1. 七段 p50/p95/max 齐全，且能指出最大段与优化空间；
2. 扩展延迟给优化前后对比，压不动需给结论；
3. 异步评测与同步**逐题一致**（同题同分），差异必须归因；
4. 容器真实构建 + 启动，`/api/health` 通，容器内完成一次真实问答，镜像内无明文密钥；
5. CI 可执行并给实际输出；
6. 启动期配置非法时进程直接退出/应用启动失败；
7. 四项行为指标维持原值，任一变化立即停止并报告；
8. 新增单测 3 条（跨线程挂载、关闭开关、分位数）；
9. 行为复核覆盖 main 正/负、H、L 四组，与 v1.27.0 同口径；
10. SSE 路径 `segments` 非空（`total_ms` 与分段同时可读）。

### 25.3 实测结果

| 项 | 结果 |
|---|---|
| 全量 pytest | **486 passed / 18 skipped**（`scripts/ci.ps1` 口径，含新增 3 条） |
| 前端构建 | `npm run build` 退出码 0 |
| E2E | **18 passed**（43.09s，后端 8000 + Vite 5173） |
| 容器 | backend/frontend 镜像均构建成功；`docker compose ps` 两服务 healthy；`/api/health` 200；容器内真实问答返回带引用答案（**v1.35.0 已移除容器部署形态，本条仅作历史留痕**） |
| 镜像密钥 | `/app` 无 `.env`、无 `API_KEY`/`SECRET` 环境变量、`grep sk-*` 无命中 |
| 异步一致性 | 见 `docs/审查-review/v1.28.0-timing/async.md`（决策层差异 1 条已归因为 rerank 边界抖动，非异步引入） |
| 行为指标 | 见 25.4 |

### 25.4 行为零差异复核

| 指标 | v1.27.0 | v1.28.0（本轮实测） | 结论 |
|---|---|---|---|
| 正向 | 67/67 | 67/67 | 持平 |
| 原负向 | 22/22 | 22/22 | 持平 |
| H1–H10 拒答 | 9/10 | 9/10 | 持平 |
| 留出集拒答 | 13/15 | 13/15 | 持平 |

> 复核发生在全部代码改动之后；本轮改动仅为埋点、SSE 驱动方式、异步任务封装、容器/CI/配置校验，未触碰检索、融合、重排、判定与生成逻辑。

### 25.5 未达标 / 边界项

| 项 | 实测 | 说明 |
|---|---|---|
| 查询扩展延迟 | 959.4→954.6ms（配对 −11.0ms） | **压不动**：耗时由上游模型解码主导，输出未触及 max_tokens 上限；第二次重排检索固定成本 |
| 异步评测存储 | 进程内 `_TASKS` + TTL 24h | 进程重启即丢失，多副本不共享；已写入交接文档 |
| 容器内检索耗时 | 热态 retrieve 587ms / rerank 478ms | Docker Desktop + 绑定挂载环境差异，非代码回归（**v1.35.0 已移除容器部署形态，本条仅作历史留痕**） |

---

## 26 v1.28.1 用户视角延迟口径（2026-11-06）

**目标**：把 `/api/chat` 计时拆成 TTFT / 流式 / 流尾拖尾三段，回答「1412ms 在哪、要不要紧」；只挪可异步项，行为零差异。

### 26.1 用例设计

| 编号 | 用例 | 方法 | 判据 |
|---|---|---|---|
| TC-26-01 | `derived()` 三段计算 | 单测：构造 marks（first=100/last=400/final=500/end=800/graph_end=520） | ttft=100、stream=300、tail=100、post_final=300、total=520、stream_total=800 |
| TC-26-02 | 缺关键点不补 0 | 单测：仅 first_token | ttft 有值，stream/tail/post_final 为 None |
| TC-26-03 | `stats()` 输出 `_user` / `_phases` | 单测：两条样本 | `_user` 含 ttft/stream/tail 的 n/p50/p95/max；`_phases` 含 memory |
| TC-26-04 | token 通道过滤 | 单测：FakeGraph 依次产出 `memory_node`、`kb_node` chunk | 仅 kb_node 文本进入 token 事件；usage 不被 memory 覆盖 |
| TC-26-05 | 记忆延后不写状态 | 单测 + 实测 | `memory_node` 返回 `{}`；`final` 与图内模式逐字节一致 |
| TC-26-06 | 拖尾位置实测 | 真机采集 10 题，客户端记录 first/last/final/end | `tail_ms` 的中位数落在末 token 之后；客户端与服务端相差 < 50ms |
| TC-26-07 | 全量回归 | pytest / build / E2E / 四级行为指标 | 489 passed / build 成功 / 18 passed / 67-22-9-13 维持 |

### 26.2 实测结果

| 项 | 结果 |
|---|---|
| 全量 pytest | **489 passed / 18 skipped / 2 warnings**（202.22s；skipped 为 E2E，单独执行） |
| 前端构建 | `vue-tsc -b && vite build` 成功，`✓ built in 1.13s` |
| E2E | **18 passed**（42.82s） |
| 行为指标 | 正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15（全部持平） |
| 拖尾（kb，n=5） | A 组 p50 1111.3ms → B2 组 p50 35.4ms（−96.8%）；p95 1338.3 → 37.6 |
| 一致性 | 同轮 `final.citations` vs 审计列逐字节一致 A 9/10、B 9/10（唯一差异为 clarify 的 `[]` vs `NULL`，两轮相同，属既有语义） |

证据：`docs/审查-review/v1.28.1-user-timing/report.md`。

---

## 27 v1.41.0 / v1.42.0 回归补充（2026-11-12）

> 口径声明：本节只回填 v1.41.0 与 v1.42.0 两版，**v1.29–v1.40 未逐条回填**，不得据此认为中间版本已全部补测。

### 27.1 v1.41.0 发布授权统一

- **范围**：发布授权收敛到唯一写入点 `src/document/visibility.py`（`should_publish` / `apply_visibility` / `is_published` / `publish_on_ingest` / `publish_sources`），四个入库入口统一走该层；策略清单为文件 `data/visibility-policy.json` 的 `unpublished` 列表（不入库）。
- **用例**：
  - 发布 → `doc_visibility` 出现 `role=employee` 行，检索可见；
  - 撤回 → 该行删除，employee 检索不可见、admin 仍可见；
  - 策略清单内 source 入库后不自动发布（草稿区）；
  - 四个入库入口（`/api/docs` 上传 / 空间内上传 / 空间移入 / CLI `build`）行为一致（现有自动化见 `tests/test_visibility_unified.py`）。
- **判据**：`doc_visibility` 中 `(source, role)` 唯一索引成立，同一 source 不出现重复 employee 行；发布态**仅由 employee 行是否存在**判定（表无 `published` 列）。

### 27.2 v1.42.0 评测双口径

- **范围**：`src/eval/metrics.py` 新增 `EvalItem.source`、`_judge` 返回 `strict_hit` / `strict_passed`、`EvalReport.strict_hit_rate` / `strict_items`、`strict_hit_rate(items, results)`，`print_report` 输出两列 `[宽松判据 PASS/FAIL | 严格判据 PASS/FAIL/NA]`；**宽松判据 `passed` 未改**。
- **用例**：
  - v2 题集（89 题 = 67 正 + 22 负，无 `source` 标注）→ 严格列全 `NA`；
  - 员工题集（138 正 + 16 负，有 `source`）→ 同时输出宽松判据与严格判据两列，负向 16/16。
- **实测（2026-11-12）**：
  | 项 | 结果 |
  |---|---|
  | 全量 pytest | **531 passed / 29 skipped**（v1.42.1 全量实跑；v1.42.0 基线 528/29 见 `docs/审查-review/v1.42.0-metrics/pytest_all_dual_v142.log`；29 skip 为未设 `E2E_BASE_URL` 时的 E2E） |
  | v2 题集 | 宽松判据正向 **67/67**、负向 **22/22**；严格判据 **NA**（题集无 `source`） |
  | 员工题集 | 宽松判据 **127/138（92.03%）**、严格判据 **126/138（91.30%）**、负向 **16/16** |
  | H / L | H **10/10**、L **15/15**（L 历史存在 14–15/15 抖动，不宣称稳定满分） |
- **已知遗留**：HTTP 层 `/api/eval-sets/{id}/run` 与 `/api/eval-tasks/*` 顶层未透出 `strict_hit_rate`，仅在 `details[]` 内含 `strict_hit` / `strict_passed`；按现状登记为遗留，不改 API 契约。

### v1.53.2 Web 交互回归

使用 Chromium（浏览器）在桌面和 390 像素宽视口验证导航、输入法、知识搜索反馈及会话操作。测试用固定接口响应，不连接外部服务。

### v1.54.0 回归范围

使用离线模型、模拟的供应商响应和临时库，覆盖身份、库内清单、指定范围、流失败与跨会话切换。用已有数据库样本只读对账用量时间窗和 Wiki 来源。浏览器验证 Wiki 跳转、管理端覆盖状态与聊天断流。
### 免费外部模型验证（v1.55.0）

离线用例覆盖默认免费地址、到期前后选择、旧数据库默认隔离、明确的凭据错误。在线烟测使用合成文本验证生成、向量、重排、引用与用量记录。
