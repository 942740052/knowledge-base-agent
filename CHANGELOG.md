# 变更记录（CHANGELOG）

> 维护规则：
> - 每次迭代在**最上方**加一条 `## [版本号] - YYYY-MM-DD`，子节固定为 `### 新增` / `### 变更` / `### 修复` / `### 移除`（没有的省略）。
> - 只写**结果与数字**，不写过程；数字尽量带出处文件。
> - [README.md](README.md) 只放**当前状态**；历史版本全部放这里，两边互相链接。
> - 格式参照 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)。

## [v1.55.2] - 2026-12-18

### 修复

- Wiki 支持按明确登记的迁移前 Windows 数据根识别旧来源，员工读权限继续沿用完整来源键及当前发布状态。
- Wiki 空页提供角色对应的后续入口。目录可以按标题筛选，文章集中展示正文和源文档。管理员可以筛选源文档生成页面，并查看员工能否阅读。

## [v1.55.1] - 2026-12-18

### 修复

- 魔搭默认作答固定到已在阿里云实测可用的 `deepseek-ai/DeepSeek-V4.1-Flash-1017`。流式推理返回正文与上游用量。
- 命令行启动提示显示实际配置的模型标识。

## [v1.55.0] - 2026-12-17

### 变更

- 内置对话优先使用魔搭免费额度内的 DeepSeek V4.1 Flash。只配置 OpenRouter 时使用其免费入口。判定和改写复用当前免费配置。
- 默认回落不采用历史云端默认模型，同步更新模型管理和对话菜单的实际模型标识。免费模式继续使用硅基流动的非 Pro BGE-M3 向量与重排。

## [v1.54.0] - 2026-12-17

### 修复

- 助手身份和当前知识库概览直接作答，目录来自当前范围的索引和发布授权。显式选库与引用文档在缺少依据时守住检索范围。
- 会话切换隔离旧历史和旧流，断流或停止后恢复待编辑问题。回读历史时保留滚动位置，再次提问会保存完整的新一轮。
- Wiki 兼容旧来源路径并检查全部源文档的发布权限。生成覆盖选定文档所在的启用库，标明生成方式，关联仅跳转有效页面。
- 管理台将 Token 总量、日期趋势和路由汇总限定在同一统计区间。区分零值和未上报，独立处理各数据卡的请求结果。

## [v1.53.2] - 2026-12-16

### 修复

- 命令面板与侧栏复用当前角色的导航。窄屏保留命令面板和通知入口，关闭面板后恢复原键盘焦点。
- 中文输入法确认候选词时保留提问草稿。窄屏问答工具栏、会话操作和文档工具条支持换行。
- 知识搜索与会话正文搜索显示等待状态、结果数量和失败重试。知识搜索支持展开长片段，会话列表提供可触屏提交的“搜正文”按钮。

## [v1.53.1] - 2026-12-16

### 修复

- 会话列表与正文搜索结果现在使用原会话地址续聊。编辑关键词或返回列表后，迟到的搜索结果会被丢弃。
- 命令行 `sessions` 在新数据库中初始化会话表，使用本地历史时无需配置模型密钥。

## [v1.53.0] - 2026-11-30

### 修复

- **MCP-only 工具集永远进不了 tools 路由**（FR-022 × FR-025 缺口，外接官方 filesystem MCP server 实测发现）：MCP 工具经 langchain-mcp-adapters 动态装载、不在 `TOOL_REGISTRY`，`is_tool_intent` 按「工具名 ∈ 工具集」匹配 `_TOOL_PATTERNS` 时恒 False——MCP-only 智能体问「列出 data 目录的文件」落入知识库检索 → 可答性拒答，MCP 链路形同虚设。修复（`src/agent/tools.py`）：工具集含非注册表工具时追加 `_MCP_TOOL_PATTERNS` 通用动作正则（文件/目录操作、读取/查找、网页/发送/转换/执行三类，IGNORECASE）判定，问句含「知识库/文档/资料/检索」主体词时反例保护不误路由。本地工具 pattern 优先、tools=None 全量语义、纯规则判定哲学（无 LLM 开销）、`select_tool_by_rule` 离线降级全部不变。

### 测试与文档

- `tests/test_mcp_route_v153.py` 新增 9 passed（MCP-only 意图命中 / 知识库反例保护 / 混合与纯本地工具集回归 / None 与空集边界）；全量 **577 passed / 29 skipped**；ruff 无告警。
- 实调取证：MCP-only 智能体问「列出 data 目录里的文件」→ route=tools，`list_directory` 真实执行返回目录清单。
- 文档联动：LLD §22、测试用例说明书 §68（TC-070）、功能规格 §28、TodoList。

## [v1.52.0] - 2026-11-29

### 新增

- **管理端网关调用路由可视化**（对齐 Magpie 类网关控制台形态，纯观测新增页，问答链路与 nginx 网关零改动）：
  - 后端 `GET /api/timings/gateway-stats?hours=24`（1–720，管理端专属，进程内 TTL 缓存 60s，`src/api/timings.py`）：`route_stats` 走 qa_record SQL 聚合（count/ratio/refused/refuse_rate，count 降序，route=NULL 归 unknown，覆盖全部落库问答）；`segment_stats` 走 timing.jsonl 窗口样本（cap 1000，`timing.stats()` 原样）；`kpi`（total/timing_n/avg_ms/ttft_p50/refuse_rate）。双源分离不双计。新增 `db.route_stats()`（`src/db.py`）。
  - 前端管理端新页 `/admin/gateway`「网关路由」（`frontend/src/views/admin/GatewayTopologyView.vue`）：时间窗切换（24h/72h/7d）→ KPI 带 → SVG 四层静态拓扑（浏览器→nginx:8080→FastAPI:8000→数据/模型层，hover 高亮）→ 路由分布横条（refuse 警示色）→ 七段 p50/p95 对比条。零新依赖，颜色全走 `--zhiku-*` 令牌；`timing_enabled=false` 时显示警示条（`frontend/src/api/client.ts` 新增 `gatewayStats()`）。

### 变更

- `src/api/timings.py`：端点清单 3→4；`/gateway-stats` 注册在通配路由 `/{request_id:path}` 之前（有单测断言防回归）。

### 测试与文档

- `tests/test_gateway_stats_v152.py` 新增 6 passed（聚合口径/窗口过滤/双源分离/TTL 缓存/空数据/路由注册顺序）；全量 **568 passed / 29 skipped**；ruff 无告警；`npm run build` 零错误。
- 文档联动：LLD §21、接口说明书 §10.7、测试用例说明书 §67（TC-069）、功能规格 §27、TodoList。

## [v1.51.0] - 2026-11-25

### 新增

- **接入层 nginx 网关（两级网关架构）**：新增 `docker/nginx.conf` + `docker-compose.yml`（app + gateway 双容器）——nginx :8080 承担接入层职责（两级限流：auth 5r/m 挂登录/注册 + api 20r/s 挂 `/api/`，超限 429；SSE 免缓冲 `location = /api/chat`（`proxy_buffering off` + 300s 读超时）；真实转发头 X-Real-IP/X-Forwarded-For/X-Forwarded-Proto/Host；`client_max_body_size 50m`；gzip；`/nginx-health` 探活；TLS 443 终结位注释保留），FastAPI :8000 应用层网关职责（JWT/CORS/缓存头/SPA 托管）不变。`Dockerfile` CMD 追加 `--proxy-headers --forwarded-allow-ips="*"` 透传真实客户端 IP。app 容器不绑宿主端口，gateway 8080 为唯一对外入口。直连开发模式（`scripts/start-local.ps1`）行为零变化。
- **网关回归测试**：新增 `tests/test_gateway_v151.py` 7 条（纯配置文件解析，全离线）——SSE 免缓冲、两级限流、转发头与 upstream、基础加固、双服务编排、nginx.conf 挂载、proxy-headers。

### 变更

- **文档联动**：部署规范 §8 新增接入层网关章节并替换"Nginx 不安装"旧口径（防火墙放行 8080 替代 8000 直连公网）；上云清单 A6/B2 更新为网关模式口径；系统架构说明书拓扑加接入层网关层；LLD 新增 §20 部署拓扑签名表；README 快速开始加网关模式启动方式 + 架构表加接入层。

## [v1.50.2] - 2026-11-18

> 补记说明：v1.45.0–v1.50.2 为一次累积开发批次（未按版本逐次提交），本条以代码注释中的版本标记为据归纳补记，随提交 `dcd303d` 一并入库。

### 新增

- **v1.47.0 服务商预设与协议分发**：`src/api/model_configs.py` 新增 `PROVIDER_PRESETS`（与前端 `frontend/src/constants/modelProviders.ts` 严格对齐）；内置服务商（DeepSeek / 硅基流动等）**服务端权威预填 BaseURL**（前端传空串），仅自定义服务商需填 URL；`build_chat_model_from_config` 按 `api_format` 协议分发：`openai-chat`（默认）/ `openai-responses`（Responses API）/ `anthropic`（Messages，base_url 归一去 /v1），未知格式回落 `openai-chat` 兼容老数据；模型连通性测试与对话链路同口径。
- **v1.47.0 快速添加模型弹窗按设计稿重构**：`ModelQuickAddDialog.vue` 重写（+355 行）——「添加模型」入口移出滚动列表，固定渲染在模型列表下方独立 footer；服务商选择卡片内置服务商自动预填 BaseURL 只读展示。
- **v1.48.0 文件夹分类规则与自动归类**：文件夹新增 `rules` 字段（逗号分隔关键词，`db.set_folder_rules`）；`POST /api/docs/auto-classify` 一键按规则归类；上传/入库链路 `_auto_classify_source` 依文件名与文档元信息命中关键词自动归入规则文件夹。
- **v1.48.0 管理端数据可视化**：管理总览新增文档状态环图 + 会话趋势柱状图（纯 CSS 实现，无图表库依赖）。
- **v1.46.0 管理端仪表盘增强**：核心功能入口宫格（复用现有管理端路由，高频页面直达）+ 系统状态概览（数据源 `/api/health`：服务健康 + 运行模式/离线标识）。
- **v1.49.0 会话趋势服务端聚合**：`db.session_trend_stats` 新增近 14 天按日聚合端点（响应约 200B），管理总览不再拉全量会话列表（原 limit=500 截断失真），近 7 天活跃改为趋势序列末 7 桶求和；会话列表仅取最近 5 条。
- **v1.45.0 起管理端体系化迭代**：`AdminDashboardView`（+357 行）、`DocsView`（+168 行）、`MainLayout`（+121 行）等管理端页面成批增强。

### 变更

- **v1.45.0 模型管理页口径收敛**：仅展示系统默认模型行（`is_default`），用户自建模型不在管理端列表出现。
- **v1.47.2 知识库列表全员可读**：`GET /kbs` 开放给全部登录用户，员工可按库限定检索（对话页 KB 多选联动）。
- **v1.48.0 管理总览设为默认落地页**（核心指标先行，原为通用页）+ **用户下拉卡片重设计**（popper teleport 到 body、宽度动态对齐账号卡、圆角卡片）。
- **v1.46.0 状态语义色令牌化**：状态色统一走 `--zhiku-state-*` CSS 变量（浅色底/浅边框为派生色）。
- **ruff lint 规范落地**：新增 `ruff.toml`，全仓按规则清理（`src/` 多文件小幅修正：未用导入、异常链 `from`、行宽等）。
- **`scripts/start-local.ps1` 微调**；`tests/e2e/test_frontend_p2.py`、`test_weknora_v117.py` 适配同步。
- **测试**：新增 `tests/test_pre_release.py`（388 行，上线前验证阶段 2：异常输入 / 并发调用 / 重复提交三大类，覆盖 v1.50.0 修复回归口径）；`tests/test_api.py` 扩充归属与协议相关断言。全量 pytest **555 passed / 29 skipped**（基线 533/29，净增 22 条）；`npm run build` 通过（仅历史既有 chunk 体积警告）；冷启动冒烟 w1×6 **6/6 通过**（offset 3.5–3.6s，`logs/v1391_coldstart_232840.jsonl`）。

### 修复

- **v1.50.0 上线前评审修复（含 3 项高危）**：
  1. `SqliteSaver` 连接按 `db_path` 进程内复用缓存（原每轮新建连接，潜在锁竞争）；
  2. **越权防线**：非 admin 续聊他人会话一律 404（原可越权访问）；
  3. 同名文档重传**先删该 source 旧向量切片**（向量库为追加写，原会残留旧切片）；
  4. 问题长度上限：超 4000 字直接 400，不进 prompt 不落库；
  5. 上传大小上限 50MB（原 `file.read()` 全量进内存）；
  6. SQLite `busy_timeout` 3s（多线程并发短写）；
  7. SSE 流中途异常显式发 `error` 事件，而非无提示截断。
- **v1.50.1 JWT_SECRET 在线模式强校验（高危，接管级）**：`validate_config` 在在线模式下强制 `JWT_SECRET` 非空——缺省回退源码内开发默认值时任何拿到源码者可伪造 admin JWT；离线自检不受影响。部署实测凭此校验拦下未配置即可启动的风险（`README.md` 快速开始与 `.env.example` 已要求生产必配）。
- **v1.47.1 历史数据兼容**：历史行 `provider='openai-compatible'` 不在 v1.47.0 服务商白名单内的兼容处理。
- **v1.50.2 `MainLayout` el-dropdown 根 div 修复**（用户下拉卡片样式挂载点）。

## [v1.44.0] - 2026-11-13

### 新增

- **员工端快速添加模型（对齐 Trae 交互）**：对话页模型弹层空态整块可点 + 底部「添加模型」按钮，打开新组件 `ModelQuickAddDialog.vue`（两层单弹窗：服务商卡片 → 预填表单）。预设 **DeepSeek / 硅基流动 / 自定义** 三个服务商卡片（`base_url` / `model_name` / `provider` 前端常量预填、均可编辑，自定义走 `openai-compatible`）；表单支持连通性测试（`POST /api/model-configs/test`，成功回显 `latency_ms` + 模型回复，规范化 `base_url` 自动回填）；保存即 `POST /api/model-configs` 创建员工私有配置（v1.43.0 归属语义），成功后刷新列表并**自动选中**该模型进入对话。
- **模型管理页 provider 徽标**：`ModelsView.vue` 配置卡片新增 provider 标识（如 `deepseek` / `siliconflow` / `openai-compatible`）。

### 变更

- **后端 provider 宽松校验**：`src/api/model_configs.py` 新增 `_clean_provider`（strip + ≤32 字符截断 + 空值回落 `openai-compatible`；仅 create 生效，PATCH 不更新 provider——provider 只是前端展示/分组标识，不入对话链路，故不做硬拒绝）。
- **测试**：`tests/test_api.py` 新增 `test_provider_lenient_sanitization`（strip / 超 32 截断 / 空白串回落 / 缺省回落四分支，断言 POST 响应 `provider`），全量 pytest **533 passed / 29 skipped**（基线 532/29，净增 1 条）；`npm run build` 通过。

## [v1.43.0] - 2026-11-13

### 新增

- **员工端模型归属**：员工（employee）可创建并使用自己的私有模型配置，此前只有 admin 可配置模型。`model_config` 表新增 `owner_id` 列（NULL = 公共行）：admin 见全部模型，员工见「公共行 + 本人私有行」；员工建模自动归属本人且 `is_default` 固定 False；改 / 删仅 admin 或 owner（越权 403「无权修改/删除该模型配置」）；「设为默认」仅 admin 可操作；对话链路显式 `model_id` 指向不可见行时 403「无权使用该模型配置」；`GET /effective` 与默认行解析按视角取值（员工视角下他人私有默认行视为无默认行，回落 `.env`）；`init_db` 幂等 `ALTER TABLE` 迁移老库（存量行全部为公共行，行为不变）。
- **前端模型管理页对员工开放**：`/models` 路由去掉 admin guard，员工可进入；列表带归属徽标（公共 / 我的 / 他人），员工只对自己创建的配置显示编辑 / 删除按钮，「设为默认」按钮仅 admin 可见。

### 变更

- **测试**：`tests/test_api.py` 员工建模断言由 POST 403 改为 200 + `owner_id=本人` + `is_default=False`；新增 `test_ownership_visibility_and_default`（视角过滤 / 越权改删 403 / 员工 PATCH 自己 / admin 可设他人私有行为默认 / 同事 chat 引用他人私有模型 403 / `get_default_model_config` 视角直测），全量 pytest **532 passed / 29 skipped**（基线 531/29，净增 1 条）。

## [v1.42.1] - 2026-11-13

### 修复

- **删除文档残留授权行**：`DELETE /api/docs/{source}` 原先只删向量 / `chunk` / `doc_meta` / 源文件，未调用 `remove_visibility`，删除一篇已发布文档会在 `doc_visibility` 留下 1 条孤儿授权。现改为**先撤授权再删数据**（`src/api/docs.py` → `apply_visibility(db_path, source, False)`），中途失败最坏是「文档还在但转为未发布」，不会出现「文档已删、授权仍挂着」。修复前库内无此类脏数据（107 条授权与 Chroma source 集合 107/107 全命中），属代码缺口兜底。
- **同类删除路径补齐**：CLI `build --remove`（`src/main.py`）删向量前先撤授权；CLI `build --rebuild` 先记录重建前来源，重建后对「已从 `data/` 消失」的来源撤授权（新增 `_revoke_removed_auth`）。
- **已核对、无需撤授权的删除入口**：`DELETE /api/docs/folders/{id}` 只删文件夹，文档归位「未分类」（`db.delete_folder` 不删文档，授权仍对应真实文档）；`DELETE /api/kb/{id}` 有「库内仍有文档则 400 拒删」守卫，不删文档；空间移出（`DELETE /spaces/{key}/docs/{source}/visibility`）本身就是撤授权动作；`DELETE /api/wiki/pages/{id}` 只删 Wiki 页面，不涉知识文档。
- **回归**：`tests/test_visibility_unified.py` 新增 3 条（API 发布→删除→授权行消失；CLI `--remove` 撤授权；`--rebuild` 撤已移除来源授权），全量 pytest **531 passed / 29 skipped**（新增 3 条；检索链路零改动，未重跑四条基线）。

## [v1.42.0] - 2026-11-12

### 变更

- 版本摘要（原文）：**v1.42.0** —— **模板短文档重排补充文档身份（2026-11-12）**：`_rerank_text` 在「source 位于 `经验仓库/04-模板-templates/` 且问句含『模板』」时前置 `文档：<文件名主干>`，补回只存在于文件名里的区分词（模板块向量排 310/2154、重排裸分 0.17~0.24 被 0.39 拒答）；员工 138 正向 **125→127（+2 / 0 掉分）**、负向 16/16，严格判据（source + section 双命中，宽松判据未动）**126/138**（差 1 道为跨文档同名节假通过），v2 **67/67 + 22/22**（v2 题集无 source 标注，严格判据 NA）、H **10/10**、L **15/15**，pytest **528 passed / 29 skipped**；**风险：Agent 模板题 rerank 余量仅 +0.0129**，详见交接文档 §79 与指标卡 `docs/计划-plan/指标卡-metrics-card.md`。
- 主题：模板短文档重排补充文档身份
- **性质**：重排送评文本补充文档身份。不改阈值（`rerank_refuse_threshold=0.39`）、不改宽松判据、不改题集、不重建索引、不动授权表。
- **根因**：`经验仓库/04-模板-templates/` 的正文只有占位符，区分词「模板 / TodoList / 项目」只存在于文件名与父目录，不进 `page_content`；模板块重排裸分 0.17~0.24，低于 0.39 被 `by='score'` 拒答（不是可答性判定）。向量名次 310 / 710。
- **改动**：`src/retrieval/hybrid.py` 新增 `TEMPLATE_RERANK_DIR` / `TEMPLATE_RERANK_QUERY_KEYWORD` 与具名门控 `_template_rerank_prefix()`；`_rerank_text` 仅当「source 在模板目录」且「问句含『模板』」时前置 `文档：<文件名主干>`；`rerank()` 命中时打 INFO 日志。表格 `section_path` 逻辑未动。
- **为什么加门控**：无门控时 20 道含模板块的非模板题有 2 道由通过变失败（employee thread_id、graph 节点 import），模板块抬分后挤掉正确块。
- **双口径指标**：`src/eval/metrics.py` 新增并列字段 `strict_hit` / `strict_passed`（source + section 双命中），`print_report` 输出 `[宽松判据 X | 严格判据 Y]` 并单列两口径不一致题；**宽松判据 `passed` 逻辑未改**。`EvalItem` 增 `source` 字段（v1.42.0）。
- **实测**：员工 138 正向 **125→127（宽松判据 92.03%）**、严格 **126/138（91.30%）**、负向 16/16；v2 **67/67 + 22/22**（严格判据因题集无 `source` 为 NA）、H 10/10、L 15/15；pytest **528 passed / 29 skipped**。
- **风险**：Agent 模板题 rerank 三次最低 0.4029，余量仅 **+0.0129**；方案 1 不改善向量 / BM25 名次，候选池一变即可能掉出。详见交接文档 §79 与 `docs/计划-plan/指标卡-metrics-card.md`。
- **判据命名收口**：输出列名由「官方 / 严格」统一为「宽松判据 / 严格判据」，判据逻辑、阈值、统计口径均未变（提交 `14aa532`）。

## [v1.41.0] - 2026-11-11

### 变更

- 版本摘要（原文）：**发布授权统一 + 授权层对账（2026-11-11）**：发布态收敛到唯一写入点 `src/document/visibility.py`（上传 / CLI `build` / 空间移入移出三路同源），修复草稿区「发布到共享库」按钮落成未发布的后端路由 Bug；员工可见 **107 篇 / 2,164 块**、未发布 **20 篇 / 376 块**，`doc_visibility` 与索引 source 完全对齐（109→107 行，幽灵 0）；员工口径 v2 **44/67 正 + 22/22 负**，其中 **24 题为简历规范失效题**。
- 主题：发布授权统一 + 授权层对账
- **性质**：根因修复 + 授权层对账。不改判定 / 阈值 0.39 / 检索参数 / 题面 / 标注 / 生成内容，不删语料、不删测试、不动历史 v2 题集与审查报告。
- **唯一写入点**：新增 `src/document/visibility.py`（`apply_visibility` / `publish_on_ingest` / `publish_sources` / `should_publish` / `load_policy`），上传（`src/api/docs.py`）、CLI `build`（`src/main.py`，新增 `--draft`）、空间移入移出（`src/api/spaces.py`）三路统一调用；策略清单 `data/visibility-policy.json`（`default: published` + 20 条 `unpublished`，求职目录按前缀登记）。
- **对账（实测）**：索引 127 篇 / 2,540 块 → 已发布 **107 篇 / 2,164 块**、未发布 **20 篇 / 376 块**；`doc_visibility` 清理 2 条幽灵后 **109 → 107 行**，缺授权 0、重复 0、非 employee 角色 0。
- **员工口径基线**：v2 **44/67 正 + 22/22 负**、H 10/10、L 15/15；**23 道失败全部落在简历规范，1:1 对应 24 道失效题**（「五、关联资源」为假通过，命中了另一文档同名节），非简历题 43/43；H06 口径冲突剔除后 9/9。管理员口径仍 67/67 + 22/22。
- **回归**：`tests/test_visibility_unified.py` 5 passed；全量 pytest **525 passed / 29 skipped**；前端 `npm run build` 通过。
- **证据**：`logs/_diag/`（gitignore，未提交）。详见交接文档 §78.8。

### 修复

- **Bug 修复**：草稿区「发布到共享库」原请求 `/spaces/private/docs/{source}/visibility`，后端按 private 落成未发布（实测 `200 {"visible": false}` 且 `doc_visibility` 无记录）；前端 `SpaceDetailView.vue` 改为统一请求 `/spaces/shared/docs/{source}/visibility`，`POST` = 发布、`DELETE` = 撤回，闭环实测员工侧 top5 命中 / 消失均即时生效。

## [v1.40.1] - 2026-11-10

### 变更

- 版本摘要（原文）：**文档同步到真实状态 + 仓库清理（无业务代码改动，2026-11-10）**：把全部数字与边界校准到实测现状（基线 89/89（67+22）、H 10/10、L **14–15/15 区间**；pytest **520 passed / 29 skipped**；E2E dev/dist 各 **29 passed**；语料 **124 来源 / 2532 块**；`app.db` **92,643,328 B**、`auto_vacuum=2` INCREMENTAL），清理 A 类临时产物；产品代码零改动（仅运维脚本 `scripts/db_maintenance.py` 补 `wal_checkpoint(TRUNCATE)` 与耗时输出）。
- 主题：文档同步到真实状态 + 仓库清理（无业务代码改动）
- **性质**：纯文档 + 清理。`git diff -- src frontend` 为空；唯一代码改动是运维脚本 `scripts/db_maintenance.py`（`--enable-auto-vacuum` 补前后 `wal_checkpoint(TRUNCATE)`、打印耗时与前后字节，并修正 `0=NONE / 1=FULL / 2=INCREMENTAL` 的注释错误）。
- **文档校准**：README / 交接 / 功能规格 / TodoList / v1.40.0 报告统一到实测值——基线 **89/89（67+22）、H 10/10、L 14–15/15 区间**（不写「稳定 15/15」），pytest **520 passed / 29 skipped**，E2E dev/dist 各 **29 passed**，语料 **124 来源 / 2532 块**，`app.db` **92,643,328 B**、`auto_vacuum=2`。已知边界补三条：**L9 判定抖动**（L 只报区间）、**单 worker 8 并发是性能起点**、**评测不覆盖 `web` / `fallback` 分支**。
- **启动方式**：README 快速开始只保留本地 `scripts/start-local.ps1`（Docker 已于 v1.35.0 移除），无 Docker 操作残留。
- **回归**：不改产品代码，未重跑四条基线全量；`pytest --collect-only` **549 项收集成功**（520 + 29 skip 口径未变）。

### 移除

- **清理**：删除 A 类临时产物——`logs/_tmp_*` 25 个一次性日志、旧 commit message、全仓 `__pycache__` / `.pytest_cache` / 空 `.streamlit`，释放约 **3.4 MB**；B 类（`logs/_diag` ≈1.3 GB、`logs/db_backup_20261110` ≈88.8 MB、`chroma_db.bak_*` ≈54.6 MB、E2E 截图 ≈7.4 MB、历史 eval 日志）只列清单待确认；报告引用过的证据（`_tmp_hnsw_*`、`_diag`、`chroma_db.bak_v130` 等）一律保留。（2026-11-12 经用户确认，B 类中的 `logs/db_backup_20261110`、`logs/_diag/clean.db`、`logs/_diag/after_run.db` 及各 `chroma_db.bak_*` 已清理删除。）

## [v1.40.0] - 2026-11-10

### 新增

- **新增测试**：`tests/test_db_growth_governance.py` 6 条（默认保守、环境变量覆盖、默认不清理、只删窗口外且历史可读、max_rows 保留最新、检查点裁剪后最新状态仍可读）。

### 变更

- 版本摘要（原文）：**`app.db` 增长治理（F-05，冻结期例外 / 用户授权）**：v1.39.0 浸泡实测 43.46→82.32 MB / 1012 请求（≈38.4 KB/请求）的真实归因是 **LangGraph 图执行态**——`checkpoints` **70.7%** + `writes` **25.9%**（每轮写 8 个检查点 + 14 条 writes），业务审计 `qa_record` 仅 **2.4%**（≈1.17 KB/请求）；**口径核对：38.4 KB 正确**，只算 `app.db` 主文件，WAL 单列（+79 B/请求）未混算；修复 = 每 thread 只留最新 2 个检查点（`DB_CHECKPOINT_KEEP=2`，SSE `finally` 裁剪、失败降级）+ 可配置留存（`DB_RETENTION_DAYS` / `DB_RETENTION_MAX_ROWS` **默认 0 = 一条不删**，`memory` 只删 pending/rejected、`session` 不删）+ `PRAGMA optimize` 默认开、`VACUUM` 默认关（实测 2.23 s，并发写最长阻塞 1.73 s、锁错误 0）；真实 HTTP/SSE 40 请求同口径实测 **40,857.6 → 13,619.2 B/请求（−66.7%）**，`DB_CHECKPOINT_KEEP=1` 为 **6,963.2（−83.0%）**；清理后窗口内记录可回放（10/10 会话）、`confirmed` 记忆保留、`PRAGMA integrity_check=ok`；四条基线 **89/89（67+22）、10/10、L 14–15/15（区间，受 L9 抖动影响）逐题 diff 0**，pytest **520 passed / 29 skipped**，build 退出码 0，E2E **dist/dev 各 29 passed**；详见 `docs/审查-review/v1.40.0-appdb/report.md`。
- 容量警告（原文）：⚠️ **容量警告（v1.40.0，上云前必读）**：`DB_RETENTION_DAYS=0` 是**「不删数据」的安全默认**，**不是「增长已解决」**——改后 13.6 KB/请求**仍无上限**。按 1,000 次/天换算 ≈ **13 MB/天 ≈ 400 MB/月 ≈ 4.8 GB/年**。**上云（阿里云）前必须显式设置 `DB_RETENTION_DAYS`（建议 90）** 并把 `scripts/db_maintenance.py --cleanup` + `--vacuum` 排进低峰定时任务，否则磁盘终将写满（写满后会话落库/用量统计/检查点全部失败，重启不可恢复）。
- 残留风险（原文）：另：`DB_CHECKPOINT_KEEP=2` 只保留最近 2 个检查点，**≥10 轮长对话中早期信息是否仍被正确带入未验证**，属**残留风险**（回退方式=调大 KEEP）。两条硬边界详见交接文档 §0。
- 主题：`app.db` 增长治理（F-05，冻结期例外 / 用户授权）
- **性质**：**冻结期例外第一例，用户已显式授权**。够格理由：`app.db` 单调增长属「最终会崩」——按 38.4 KB/请求外推 10 万请求约 +3.8 GB，磁盘写满后 SQLite 写失败会连带会话落库、用量统计、LangGraph 检查点全部失败，问答链路不可用且重启不可恢复。**未改**判定 / 阈值 0.39 / 检索参数 / 题面 / 标注 / 生成内容。
- **诊断（先拆数字）**：静态归因（93,069,312 B 快照，DROP+VACUUM 差值法）`checkpoints` **70.72%**、`writes` **25.86%**、`qa_record` 2.37%，其余 <0.3%；动态归因（真实 SSE 40 请求 + 2 预热）`checkpoints` 1,228,800 B（70.1%）、`writes` 442,368 B（25.2%）、`qa_record` 49,152 B（2.8%）。`page_size=4096`、`freelist_count=3`、`auto_vacuum=0` → **不是碎片/空闲页问题**。根因是**每轮写 8 个检查点 + 14 条 writes，且 `context` 文本在两类 BLOB 中重复、历史轮次整份随检查点叠加**。
- **口径核对**：v1.39.0 的 38.4 KB/请求**口径正确**——只算 `app.db` 主文件（十进制 MB），WAL 单列 3.93→4.01 MB（≈79 B/请求）**未混算**；本轮同口径复测 40.45–40.86 KB/请求（+5%–6% 来自浸泡样本含拒答/失败轮与记忆条数波动）。
- **实测**：改前 40,857.6 B/请求 → 默认 **13,619.2（−66.7%）** → keep=1 **6,963.2（−83.0%）**；同代码 keep=0 对照 40,448.0，证明裁剪是唯一变量。清理 `days=30`：qa 5,083→100、usage 1,689→100、memory 1,525→2（0.1 s），文件不缩、freelist 972 页；`VACUUM` 94,904,320→90,349,568（−4.55 MB，2.23 s），并发写最长阻塞 1.731 s、锁错误 0。
- **不破坏数据**：窗口内 100 条可读、`get_history` 回放 10/10、`confirmed` 记忆保留、`session` 未删、`PRAGMA integrity_check=ok`；启动期接线实测（`DB_RETENTION_DAYS=7` + `DB_VACUUM_ON_STARTUP=1`）删 194/51/43 行、`VACUUM` 1.91 s、窗口外残留 0。
- **回归**：四条基线 **89/89（67+22）、10/10、L 14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）** 逐题 diff 0；pytest **520 passed / 29 skipped**（+6 新增）；前端 build 退出码 0；E2E dev **29 passed** / dist **29 passed**。
- **运维补做（2026-11-10，不改代码）**：本机库开启 `auto_vacuum=INCREMENTAL`（值 2）并紧跟一次整库 `VACUUM`（`scripts/db_maintenance.py --enable-auto-vacuum`）——文件 93,069,312 → 92,606,464 B（−462,848 B / −0.50%），`VACUUM` 2.63 s，`freelist_count` 3→0，`page_count` 22,722→22,609，`integrity_check=ok`，`foreign_key_check` 仍为既有 90 条（无新增），各表行数逐表一致；冒烟（登录 + SSE 到 `final` + 历史回放）通过后库为 92,643,328 B、WAL 0。**说明**：INCREMENTAL 只把空闲页记入 freelist，需 `PRAGMA incremental_vacuum` 或定时任务才真正回收，当前**未配置定时触发**；历史碎片只被这次 `VACUUM` 清掉。详见交接文档 §78.7。
- **证据**：`docs/审查-review/v1.40.0-appdb/report.md`；日志 `logs/v140_*`、`logs/eval_*_v140.log`、`logs/_diff_v140.out.txt`（gitignore）。

### 修复

- **修法**：① 写入侧 —— `src/api/chat.py` SSE `finally` 调 `prune_thread_checkpoints`（`src/db.py`），每 thread 只留最新 `DB_CHECKPOINT_KEEP=2` 个检查点（先删 writes 再删 checkpoints，每批 200、独立事务，失败降级不影响回答）；② 留存 —— `cleanup_old_records` 支持 `DB_RETENTION_DAYS` / `DB_RETENTION_MAX_ROWS`（**默认 0 = 一条不删**，批量 + `busy_timeout=5000`），`memory` 只删 pending/rejected、`confirmed` 永不删、`session` 不删；③ 空间回收 —— `PRAGMA optimize` 默认开、`VACUUM` 默认关（`vacuum_db` 前后各一次 `wal_checkpoint(TRUNCATE)`），`auto_vacuum` 仅 `scripts/db_maintenance.py --enable-auto-vacuum` 显式启用，并新增 `KB_DB_PATH` 供测试隔离。

## [运维补做] - 2026-11-10

### 变更

- 版本摘要（原文）：本机库已执行 `auto_vacuum=INCREMENTAL`（值 2）+ 整库 `VACUUM`——93,069,312 → 92,606,464 B（−462,848 B / −0.50%，2.63 s），`freelist 3→0`、`integrity_check=ok`、各表行数逐表一致；冒烟后当前 **92,643,328 B**（记录见交接文档 §78.7）。

## [v1.39.1] - 2026-11-10

### 变更

- 版本摘要（原文）：P1 冷启动 chroma 初始化竞态正式修复 + RSS 口径重核（详见版本历史 v1.39.1）。
- 主题：P1 冷启动 chroma 竞态修复 + RSS 口径重核
- **性质**：修 P1（初始化 / 错误处理路径）+ 文档口径重核。**未改**判定 / 拒答阈值 0.39 / 检索参数 / 题面 / 标注 / 生成内容。
- **根因（代码位置级）**：`src/document/indexer.py` 的 `get_collection` / `build_index` 每次并发首次调用 `Chroma(...)` 都会进入 `chromadb` 的 `SharedSystemClient._create_system_if_not_exists`（`shared_system_client.py:29-49`），该函数**无锁 check-then-act**：`:32` 新建 `System` → `:34` 先写 `_identifier_to_system[identifier]` → `:39` 才 `new_system.start()` → `:49` 返回共享实例；而 `System.start()` 直到 `rust.py:122` 才赋值 `self.bindings`。窗口期内另一线程从字典取到 System 并调 `get_tenant`（`rust.py:175`）→ `client.py:105 _validate_tenant_database` 抛 `ValueError`，`client.py:650` 包装成 `Could not connect to tenant default_tenant...`；失败路径 `client.py:113-114` 把共享 System `pop` 掉 → 后续线程 `KeyError(persist_dir)`；`client.py:124 system.stop()` 再次 `del self.bindings`（`rust.py:131`）→ `AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'`。**三处异常**都被 `agent/graph.py::build_graph` 的逐库 `try/except` 捕获，日志只打 `warning 向量库不可达，跳过`，**主库被静默跳过**（只剩 2 个旁路库 8 块）。
- **修前/修后对照**：修前 **4/4**（`v139_worker_n1.log`、`n2`、`n4`、`v139_soak_server.log`，**含单 worker**，窗口约 9 s，期间 kb 题落 `web`）；修后 **12/12 冷启动 0 复现**（N=1 ×6、N=2 ×3、N=4 ×3），启动后 **211–262 ms** 即发 8 条 kb 题，`route=kb` **96/96**、主库 **2532 块**、降级日志 0、Traceback/ERROR 0、端口与残留进程 0。
- **回归测试**：`tests/test_chroma_init_race.py` 4 条 —— 串行化生效、并发首建不抛异常、冷启动后首个问题 `route=kb`、**注入回退（guard 换 no-op + `System.start` 内 sleep 0.6 s）必红**；修复前该用例红、修复后绿。
- **回归**：四条基线 **67/67、22/22、10/10、L 15/15** 且逐题 diff 0；pytest **514 passed / 29 skipped**；前端 build 退出码 0（vite 5.4.21，1671 modules）；E2E dev **29 passed** / dist **29 passed**。
- **RSS 口径更正**：原「+11.5 MB（+1.9%）」= 首/末 **5 分钟桶均值**差（首桶含冷启动爬坡，非首末瞬时样本）；原「+2.9 MB/min」= **全程线性回归**（340 clean 样本，实测 +2.88），×30 min ≈ +86 MB。两者口径不同故不矛盾，但原报告未标注口径 → 已在 v1.39.0 报告新增 §4.3 更正并保留「原表述错在哪」记录；**18/358 采样缺失**与**原始未存逐进程 RSS** 无法复原，不推算补。
- **证据**：`docs/审查-review/v1.39.1-p1-fix/report.md`；日志 `logs/v1391_*`（gitignore）。

### 修复

- **修法（不是重试）**：`src/document/indexer.py` 新增 `chroma_init_guard(persist_dir)` —— `threading.RLock` + `_CHROMA_READY_DIRS` 就绪集合，同一 `persist_dir` 的**首次初始化串行化**，后来者阻塞等待；成功后登记就绪、后续直接放行（零额外开销）。`get_collection` / `build_index` / `reset_collection` 与 `src/api/admin.py` 的 `/spaces` 四处 Chroma 构造全部纳入；`graph.py` / `api/knowledge.py` 的降级日志 `warning` → `error(exc_info=True)`，**失败显式可见**。串行化保证「要么拿到完整 System、要么抛错并留堆栈」，不再有半成品实例。

## [v1.39.0] - 2026-11-09

### 变更

- 主题：压测 / 测量轮：多 worker · 真实并发 · 长时间稳定性
- **性质**：纯测量轮。`git diff -- src` 为空；判定 / 拒答阈值 0.39 / 检索参数 / 题面 / 标注 / 分支顺序全程未动。新增可复用采集脚本 `scripts/loadtest.py`（`probe / concurrent / soak / workers / crosstalk`），原始日志 `logs/v139_*`（gitignore）
- **多 worker（Windows 本地、无 Docker）**：`uvicorn --workers 1/2/4` **能跑**，业务 worker 实测 **1/2/4 个**（OS 进程 2/4/6，另含 4.2 MB venv 启动器；N≥2 时唯一监听 PID 为 supervisor，worker 继承 socket）；健康就绪 7–8 s。预热后总 RSS **382.2 / 736.3 / 1448.2 MB**，各 worker 378.1 / (365.9,333.7) / (368.3,352.0,355.6,335.7)，**每增 1 worker ≈ +354 MB** → BM25 缓存与 Chroma 客户端均为进程内、不共享内存，部署按 `≈360 MB × N` 预留
- **缓存命中率**：**本轮测不出来**。`src/retrieval/hybrid.py` 的 `bm25_cache_stats()` 只有进程内实现，**无 HTTP 端点、无日志**，远程读不到；不推断稀释比例，只报「每 worker 各自持有完整索引」这一 RSS 事实
- **真实并发（HTTP/SSE `/api/chat`，每档 40 请求，含 p99）**：
  | 并发 | 成功/失败 | 吞吐 req/s | TTFT p50/p95/**p99** | final p99 | end p50/p95/**p99** |
  | --- | --- | --- | --- | --- | --- |
  | 1 | 40/0 | 0.158 | 2790 / 3377 / **4587** | 5148 | 6302 / 7924 / **8334** |
  | 4 | 40/0 | 0.615 | 2897 / 3686 / **3873** | 5227 | 6193 / 7801 / **8134** |
  | 8 | 40/0 | **1.081** | 3328 / 5716 / **5945** | 7041 | 6764 / 9438 / **9891** |
  | 16 | 40/0 | 0.966 | 4744 / 9989 / **10038** | 10834 | 8625 / 13698 / **21435** |
  **劣化点：8 并发开始（TTFT p95 +55%）、16 并发明显且吞吐不再增长（−10.6%）**；错误数全程 0，瓶颈在上游 LLM 排队 + 单进程 GIL，不是 SQLite/BM25/chroma 报错
- **三个已知风险点实测结论**：① **SQLite 并发写**：`database is locked` **0 次**，`qa_record`/`message_usage` 实际新增 == 成功数（四档 40/40、浸泡 1012/1012），WAL 3.93→4.01 MB；② **BM25 缓存锁**：临界区仅 dict 读写（索引构建在锁外），1→8 并发吞吐 ×6.8 未见锁塌陷，160 并发 route 全 `kb` + 引用 section 命中 160/160；③ **chroma/hnsw**：`hnsw` 相关报错 **0**、无 500、段未损坏；但 **4/4 次全新进程复现冷启动初始化竞争**（P1）
- **并发正确性**：160 条并发 `route=kb` 160/160、`citation_miss=0`；8 会话 × 2 轮串会话专项 **行数 16/16、foreign 0、cite_miss 0** → 未出现「A 的答案跑到 B 的会话」
- **长时间稳定性（固定并发 4，实跑 30.08 分钟）**：**1012 请求 / 1805.06 s / 0.561 req/s**，成功 1011、失败 1（`Read timed out`，final/meta/suggest 均到、答案正确），错误率 **0.1%**；另有 1 次上游 `Connection error` 致降级 `refuse`（非判定误拒）。RSS 三口径（**不可互换**，v1.39.1 复核更正）：首末样本差 **372.7 → 597.6 MB（+224.9 MB，+60.3%，含冷启动爬坡）**、全程回归（340 clean 样本）**+2.88 MB/min**、末段 20–30 min 回归 **−5.22 MB/min**，锯齿形**非单调**（多次 −141/−68/−36 MB 回落）→ **未观察到泄漏特征，但 30 分钟不足以判定「无泄漏」**（原「594.6→606.1 / +11.5 MB / +1.9%」是 5 分钟桶均值差、「+2.9 MB/min」是全程回归，两口径混用致矛盾，更正见 v1.39.1 报告）；handles 619.5→648.4、threads 85.3→88.1（停机回 74）、TCP 32.4→40.4（峰值 55）均非单调；TTFT 首 10% vs 末 10% p50 3000.4→3383.0（+12.8%）、p95 4924.3→4558.4（−7.4%），错误率不随时间上升
- **磁盘**：`app.db` 43.46 → 82.32 MB（浸泡期 **+38.86 MB / 1012 请求 ≈ 38.4 KB/请求**），长跑按此估算
- **问题清单（本轮只报不修，等定）**：**P1** 冷启动 chroma 初始化竞争致主库被静默跳过、前 ~9 s 内 kb 题路由 `web`（**v1.39.1 已修**，见上）；**P2** SSE 流 final 后偶发不关闭（1/1012，`Read timed out`）；**P3** DB 每请求 +38.4 KB（观察项）；**P4** 多 worker 内存线性 +354 MB/worker（设计约束，非缺陷）；**P5** 单 worker 8→16 并发只增延迟不增吞吐（观察项，提吞吐应加 worker）
- **无法测项（如实保留）**：BM25 命中率/驱逐次数、多 worker 命中率稀释比例（无端点）、Docker/多副本/多机（不在本轮范围）、16 并发以上长跑（避免打崩机器）、真正的泄漏判定（需 ≥2 h）、HNSW 段级内部完整性（无独立校验工具）
- **收尾**：8000/8010 监听 **0**、python 进程 **0**；`app.db integrity_check=ok`、qa_record 1933 行；详见 `docs/审查-review/v1.39.0-load-test/report.md`

## [v1.38.0] - 2026-11-09

### 变更

- 主题：回答来源徽标四类可辨 + `qa_record.route` 持久化
- **问题**：来源徽标只靠「引用是否为空 + 是否拒答」反推，历史回放把 `kb` 空 context 兜底错标为「知识库依据」、把 `web` 零来源错标为「联网检索」，正文与徽标矛盾；旧 `fallback` 与 `direct` 文案混同
- **后端（最小改动，`src` 确实变更）**：`src/db.py` 的 `qa_record` 增可空 `route TEXT`（无默认、无索引），`_ENRICH_COLUMNS` 走 `_ensure_columns` 幂等补列；`save_qa_record(..., route=None)`；`get_history` 原样返回 `route`。`src/agent/graph.py::audit_node` 只写**已算好的** `state["route"]`，不参与判定
- **既有 `app.db` 实测迁移**：迁移前 8 列（`id,session_id,question,answer,refused,citations,created_at,feedback`）→ 迁移后 9 列（尾部 `route`）；行数不变；666 条既有记录 `route` 全为 `NULL`。迁移中同时发现该库 `idx_qa_session` 等索引条目损坏（历史强杀进程遗留），`PRAGMA integrity_check` 确认非本次迁移引起，`REINDEX` 后 `integrity_check = ok`
- **前端四类徽标（引用优先）**：`知识库依据`（绿）/ `联网检索`（蓝）/ `无知识库依据（模型通用知识）`（琥珀，`fallback`、`direct`）/ `闲聊`（中性）；零引用细分 `未作答 · 知识库暂不可用`（`route=kb`）、`未作答 · 联网未获可核验来源`（`route=web`）、`未作答 · 知识库无相关内容`（`refuse`）、`待补充信息 · 已暂停作答`（`clarify`）、`工具调用 · 无知识库依据`（`tools`）。有 web 引用才显示「联网检索」，来源被过滤为空时不再冒充
- **真实取证**：HTTP/SSE 四题 route=`kb/fallback/refuse/casual`（kb 4 条引用、其余 0）；Playwright 历史回放 DOM 依次 `知识库依据` / `无知识库依据（模型通用知识）` / `未作答 · 知识库无相关内容` / `闲聊`；8 条零引用路径 + 新旧记录混排 + 实时/刷新一致性均取真实 DOM 文本
- **E2E 脆弱断言（改断言，不加绕过）**：`test_new_session_appears_selected_after_answer` 删除 `before+1` 计数，改为「当前 thread 出现在会话列表且 `data-active` 唯一命中它」。真实数据验证：给 `e2e_emp` 灌到 **56 条**（前端 `limit=50` 截断）后，DOM 实测列表 50 条、新 thread 在列表、`data-active` 唯一命中、刷新后仍成立，改后用例 **PASSED**；临时会话已清理
- **回归**：pytest **510 passed / 29 skipped**（309.13s）、前端 build 退出码 0、E2E **dev 29 passed** / **dist 29 passed**（后端 :8000 托管 dist）；跑完 8000/5173 已停、端口释放
- **四条基线（`src` 变更后必跑）**：v2 **89/89**（正向 67/67、拒答 22/22）、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**；与 v1.37.0 默认态逐题 diff **0 / 0 / 0**
- **评测覆盖边界（如实说明）**：评测 CLI 只走「检索 + 拒答/可答性判据」，**不消费 `route`、不渲染前端徽标、不覆盖 `web` 兜底分支**。因此「四条基线 0 变化」只证明判定链未被改动，**不能**证明徽标文案正确；徽标正确性由 HTTP/SSE + Playwright DOM 取证单独承担（四题 + 8 路径 + 混排）
- **未动口径**：阈值 0.39、投票、题面/标注、检索参数、判定规则文本、分支顺序、生成内容全程未改
- **文档同步**：功能规格 §25、LLD §17、测试用例 §61（TC-063）、数据库设计 §3.6 + `qa_record` 表结构/DDL、交接 §74、README 版本历史、审查报告 `docs/审查-review/v1.38.0-no-citation-label/report.md`、TodoList

### 修复

- **纠错**：① `kb` 空 context：`知识库依据 → 未作答 · 知识库暂不可用`；② `web` 零来源：`联网检索 → 未作答 · 联网未获可核验来源`；③ `fallback/direct`：`通用对话/通用知识 · 知识库未命中 → 无知识库依据（模型通用知识）`；④ `tools`：`工具调用 → 工具调用 · 无知识库依据`

## [v1.37.0] - 2026-11-09

### 新增

- **新增测试**：`tests/test_v1370_web_fallback_switch.py` 4 个函数 / 5 例——默认态转 web、关闭态 `route=fallback` 且 `web_search` 零调用（monkeypatch 哨兵）、V-01 两态均拒答（parametrize）、配置默认值与 env 覆盖；`tests/test_api.py` 新增关闭态不 500（SSE final `route=fallback`、`invoke_tool` 零调用）

### 变更

- 主题：联网兜底总开关：可配置关闭 + 关闭态落点与代价实测
- **开关**：`src/config.py` 新增 `web_fallback_enabled: bool = True`（env `WEB_FALLBACK_ENABLED`，`1/true/yes/on` 开、`0/false/no/off` 关），默认 True 保持 v1.36.0 行为；`.env.example` 同步说明块
- **接入点（唯一）**：`src/agent/graph.py::classify_node` 的「`agent_type=="hybrid" and web_enabled` → web」分支追加 `and config.web_fallback_enabled`；关闭时**不进 web 分支、不调用 `web_search`**。显式联网智能体（`agent_type=web`）、`kb_enabled=False` 分支、离线模式不受影响
- **关闭态落点（按既有优先级，实测）**：V-01 内部组织问题拒答 → 检索恒空拒答 → clarify → 查询改写 → fallback。5 题真实 HTTP/SSE：H3 `web→refuse`（可答性拒答文案）、C1 太阳系 `web→fallback`、C2 诺贝尔奖 `web→fallback`（均零引用 + 「不来自企业知识库」声明）、P1 快速问答 `kb` 不变、I1「我们公司今年营收目标」两态均 V-01 `refuse`（同文案）；**无 500、无静默「能答」**
- **默认态等价（5 题逐题对比 v1.36.0）**：H3/C1/C2=`web`、P1=`kb`、I1=`refuse`，route 逐题一致；web 引用条数受外部搜索结果影响（H3 4–8、C1 3–4、C2 3–4），不承诺定值
- **四条基线两态逐题 diff**：默认态 v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **15/15**；关闭态完全相同，`TOTAL changed questions (default -> closed): 0`。原因：评测 CLI 只走「检索 + 拒答/可答性判据」，**不消费 web 分支**，故关闭不改变 H 基线；H3 的 `web→refuse` 只在产品链路出现
- **关闭的代价（必须知情）**：① H3 类「库内无具体答案」题失去联网答案，由 `web` 变 `refuse`；② 公共常识 / 时效题由 `web` 变 `fallback`，不再有网页引用与实时信息；③ 评测口径看不到这些变化（两态均 10/10），**不能以基线未掉分作为「关闭无代价」的证据**
- **全量回归**：pytest **506 passed / 29 skipped**（286.63 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed** / **dev 29 passed**；跑完 8000/5173 已停、端口释放
- **未动口径**：拒答阈值 0.39、投票、题面/标注、检索参数、判定规则文本全程未改；未为「两态都满分」调其它分支
- **文档同步**：功能规格 §24（FR-059）、LLD §16、测试用例 §60（TC-062）、交接 §73、README 版本历史 + 8f-1 配置说明、审查报告 `docs/审查-review/v1.37.0-web-fallback-switch/report.md`、TodoList
- **前序 v1.36.0（联网兜底审计）**：见顶部版本说明与 `docs/审查-review/v1.36.0-web-fallback-audit/report.md`

## [v1.36.0] - 2026-11-09

### 变更

- （仅提交记录，无详细说明）提交：v1.36.0 联网兜底审计 + 历史回放来源标注修复

## [v1.35.0] - 2026-11-09

### 变更

- 主题：移除 Docker 部署形态：本地一键启动替代
- **为什么删**：Docker 从未成为可验证的主路径（v1.30.0 记录本机 Docker Desktop 无法启动、容器未起），却持续被文档当作部署方式引用，形成「文档说有、实际没跑」的失真。本轮先做可实测的本地替代，再移除部署形态
- **替代路径**：新增 `scripts/start-local.ps1`——检查 `.env`/系统环境变量的 `DEEPSEEK_API_KEY`、`SILICONFLOW_API_KEY`（模板占位值视为未配置）→ 端口占用检查 → `npm run build` → `Start-Process` 起 `uvicorn api.app:app --app-dir src`（默认 `127.0.0.1:8000`，同源托管 `frontend/dist` 与 `/api`）；参数 `-Port` / `-SkipBuild` / `-Stop` / `-Logs`，日志 `logs/local-server.out.log` / `.err.log`，PID `logs/local-server.pid`
- **CI 不变仍有效**：`.github/workflows/ci.yml` 与 `scripts/ci.ps1` 本就只做 `pytest` + `npm run build`，无 docker build/push 步骤，删除后无需改动（YAML 已静态校验）
- **验证**：删净后从零执行脚本，首页 **200**、`/api/health` **200**（`offline:false`）、真实登录后 SSE 问答 **187 token + final**（route=kb、2 引用、score 0.99986）；`-Stop` 后端口释放；pytest 全量、前端 build、E2E dist + dev 均通过
- **未动口径**：`git diff -- src` 为空；拒答阈值 0.39、投票、题面/标注、检索参数、判定规则文本全程未改，四条基线按规则免于重跑（结论沿用 v1.34.1 默认态 67/67、22/22、10/10、14–15/15）
- **历史留痕**：`docs/审查-review/**` 与 v1.28.0/v1.30.0 等历史版本条目里的容器记录保留原文；历史报告中的容器部署记录已随 v1.35.0 移除部署形态，仅作历史留痕
- **文档同步**：README（快速开始 8c / 版本历史）、功能规格 §15.4、LLD §7.5、SRS §1.2+FR-052、架构 §容器化部署段、测试计划 §11、测试用例 §29、交接 §62.5+§71、TodoList
- **证据**：`docs/审查-review/v1.35.0-remove-docker/report.md`、`logs/_v135_start2.out.txt`、`logs/_v135_smoke_after.out.txt`

### 移除

- **删除清单（6 个容器部署文件）**：根 `Dockerfile`、`docker-compose.yml`、`.dockerignore`；`frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf`

## [v1.34.1] - 2026-11-09

### 变更

- 主题：窄规则默认开启：默认态四条基线重跑 + 默认生效取证
- **默认值变更**：`Config.answerability_narrow_rules` **`False → True`**；`.env.example` 同步说明，关闭方式 `ANSWERABILITY_NARROW_RULES=0`（关闭态判定提示词与 v1.33.2 逐字节等价，`judge_system_prompt(关闭 cfg) is JUDGE_SYSTEM_PROMPT` 复跑为 True）。未改阈值 0.39、未加投票、未改题面/标注/检索参数、未改规则文本
- **默认生效证据（不设任何环境变量，默认启动）**：判定提示词 **1069 字符**（关闭态 672），真实服务日志 `判定提示词：1069 字符（narrow_rules=True）`；设 `ANSWERABILITY_NARROW_RULES=0` 启动为 `672 字符（narrow_rules=False）`
- **真实 HTTP/SSE 冒烟**：L11 `route=refuse`（2 次一致、0 引用）；H3 `route=web`（知识库判定不可答后走 v1.9.1 联网兜底，1–2 引用，正文「资料未给出字数」）；正向 POS1/POS4 均 `kb`（0.9999 / 0.9002，未误拒），POS2 命中 clarify（开关前后一致），POS3 为弱检索边界（两态均未给出答案）
- **默认态四条基线（对比 v1.33.2 关闭态逐题 diff）**：v2 正向 **67/67**、负向 **22/22**（89 题零变化）、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）**；全 114 题**仅 H3、L11 两处 FAIL→PASS**
- **代价（默认态 25 次判定）**：延迟均值 **678.5 ms**（关闭 467.4，上一轮开启态 573，+18.4%）、input token **1177.6**（关闭 901.6，上一轮开启态 1121，+5.0%）；含 1 次 4372 ms 离群，单会话样本仅作量级参考
- **全量回归**：pytest **500 passed / 29 skipped**（312.41 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed**（56.99 s）/ **dev 29 passed**（56.63 s）；跑完 8000/8001/5173 全停、端口已释放
- **口径统一**：本文档及所有设计与计划文档中，L 一律写 **14–15/15（区间，受 L9 判定抖动影响）**；历史单次观测值（14/15、15/15）不再作为稳定基线
- **未验证**：L9 抖动未治理；H 10/10 仅单轮；真实链路 H3 为 `route=web` 而非 `refuse`（联网兜底策略未改）；仅 Qwen2.5-14B；多 worker 未验证。详见 `docs/审查-review/v1.34.1-default-on/report.md`

## [v1.34.0] - 2026-11-09

### 变更

- 主题：可答性判据窄规则实验：H3 / L11 正确拒答
- **目标**：只修两道系统性误判——H3「简历写作规范文档一共有多少字？」（把 `5.9 KB` / 分块数当字数）与 L11「块大小 800→600 依据的指标是什么？」（把「经评测调优」当指标），**不许牺牲正向集**
- **改动面**：`src/qa/answerability.py` 新增 `NARROW_RULES` + `judge_system_prompt(cfg)`，仅在开关打开时插到原提示词「取舍」段之前；`src/config.py` 新增 `answerability_narrow_rules`（env `ANSWERABILITY_NARROW_RULES`，默认关闭）。**未改** `rerank_refuse_threshold=0.39`、未加投票、未改题面/标注/检索参数、未动高置信跳过分支
- **三条窄规则**：① 文档字数总量题必须有明确总量陈述，文件大小/分块数/条目数不算；② 「依据的指标是什么」题必须写出具体指标名称，「经评测调优」「优化后收敛」或机制解释不算；③ 问某指标的具体取值必须给出明确数值，仅出现指标名称不算（第三条同时修掉初版规则引入的 L12 回归）
- **四条基线（开/关逐题比对，非仅总数）**：v2 正向 **67/67 → 67/67**（0 变化）、负向 **22/22 → 22/22**（0 变化）、H **9/10 → 10/10**（H3 FAIL→PASS）、L **14–15/15（区间，受 L9 判定抖动影响；关闭 14/15 → 开启单轮 15/15）**（L11 FAIL→PASS）。全 114 题**只有 2 道变化，且都是 FAIL→PASS**
- **专项取证**：L11 关闭态 5/5 判可答 → 开启态 5/5 判不可答（missing=具体指标名称）；H3 关闭态 5/5 判可答 → 开启态 5/5 判不可答（missing=字数总量陈述）；H3 三种问法（原问法 / 「这份文档的字数是多少？」/「全文总共有多少个字？」）开启后**全部稳定拒答**
- **口径说明**：L 的对外口径为 **14–15/15（区间，受 L9 判定抖动影响）**；单轮 15/15 不代表稳定。v1.34.1 起该规则默认开启，故现默认态基线即 14–15/15
- **全量回归**：pytest **500 passed / 29 skipped**（286.68 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed**（61.94 s）/ **dev 29 passed**（55.25 s）；跑完 8000/5173 端口已释放
- **文档同步**：功能规格 §23、LLD §15、测试用例 §58、交接 §69、README 版本历史、审查报告 `docs/审查-review/v1.34.0-answerability-narrow/report.md`、TodoList；数据库设计不涉及

## [v1.33.2] - 2026-11-09

### 变更

- 主题：基线抖动测量：把「稳定 14/15」换成实测区间
- **背景**：v1.33.1 出现 L 13/15 红灯，且取证到判定模型在 `temperature=0` 下同一输入 5 次出现 True/False/False/True/True。本轮只测量、不改判据（未改 `refuse_threshold=0.39` / `rerank_refuse_threshold=0.39`、未加投票、未改提示词、未改题集与数据集），`git diff -- src` 为空
- **四条基线 8 轮**：v2 正向 **67/67、67/67**（2 轮）；v2 负向 **22/22、22/22**（2 轮）；H **9/10、9/10、9/10**（3 轮）；L **14/15、14/15、13/15**（3 轮）→ H 区间 **9/10**、L 区间 **13–14/15（均值 13.67）**。v2 因单轮约 240 s（89 题）只跑 2 轮，两轮均满分无翻转，再增轮次不改变结论
- **翻转题（逐题比对，非只看总数）**：全 114 题**只有 1 道**翻转——L9「知识库切分后每个块保留的元数据字段名是什么？」`P/P/F`；v2 与 H 跨轮零翻转
- **判定稳定性（H+L 全 25 题 × 同一证据 5 次）**：**24 题 5/5 完全一致**；唯一边界题（True 比例 ∈ 0.2–0.8）是 **L9 = 0.60（T/T/F/T/F）**。L9 rerank 分 0.7461、距阈值 0.39 余量 **+0.3561**、三轮分差仅 **0.0011** → **抖动来自判定模型非确定性，不是分数贴边**；分数最贴边的 L13（余量 +0.0452）反而 5/5 稳定拒答，本轮**零例**「分数贴边→翻转」
- **两道确定性误判（不属抖动，决定绝对水平）**：L11「块大小 800→600 依据指标」0.9872 **5/5 判可答**；H3「简历写作规范文档一共有多少字？」基础 0.2137 被合议拦下、文档式改写后 0.4816–0.4891 **5/5 判可答**（改写路径与 eval 同口径补测）
- **结论**：**「稳定 14/15」不成立，L 对外报区间 13–14/15（3 轮实测，非统计置信区间）**；抖动只涉及 1/25 题、影响 ±1 题（6.7 pp），改判据/加投票修不掉 L11 与 H3，**不值得为它改判据**
- **产物**：`docs/审查-review/v1.33.2-baseline-variance/report.md`（含每轮逐题、每题 5 次判定明细）；本条目同时修正 README v1.33.0 条目中 L 14/15 的单次观测表述与交接文档 §66/§67

## [v1.33.1] - 2026-11-09

### 变更

- （仅提交记录，无详细说明）提交：v1.33.1 空语料可用性 + E2E 颜色断言规范化 + 全量回归

## [v1.33.0] - 2026-11-08

### 新增

- **新增测试**：`tests/test_bm25_cache.py` 6 条——冷启动命中、入库失效且可见、删除失效且不可见、切库/visible 不串库、开关输出等价、2 查询 + 1 入库并发交错；**6 passed**

### 变更

- 主题：BM25 索引缓存：主索引 / 标题索引 / 术语表进程内复用
- **问题证据**：v1.32.0 诊断实测短问法每请求 `_build_bm25` 调用 2 次（主 2742 ms + 标题 2818 ms），旧标题缓存键 `(id(docs), len(docs))` 在 3 次同路径请求中**零命中**——`docs` 每请求新建 list，地址不可能复用；`id()` 还存在地址复用后**误命中旧语料**的串库风险
- **实现**：`src/retrieval/hybrid.py` 新增进程内缓存，覆盖 `bm25_main` / `bm25_title` / `glossary`；键 = `(kind, collection 名, 文档数, sorted(visible), top_k, 分词签名, blake2b-128 语料指纹)`，**不再使用 `id()`**；`BM25_CACHE_ENABLED`（默认 1，`0/false/off/no` 关闭）与 `BM25_CACHE_MAX_ENTRIES`（默认 6，最小 1，LRU）
- **失效（双保险）**：`build_index` / `add_documents` / `delete_by_source` / `reset_collection`（`src/document/indexer.py`）与 `update_chunk`（`src/api/docs.py`）主动 `invalidate_bm25_cache(reason)`；切库 / `@mention` 可见范围 / 跨进程写入靠**键天然变化**
- **TTFT 前后（真实 HTTP/SSE，N=12/组，预热 1，开/关交替，numpy linear，无错误无剔除）**：短问法 p50 **3794.6 vs 8131.8 ms（−4337.2）**、p95 **4616.5 vs 8813.9**；长问法 p50 **3660.6 vs 5249.1 ms（−1588.5）**、p95 **4195.3 vs 6762.4**；单次重建→命中：主 **2742.3→53.5 ms**、标题 **2818.1→54.9 ms**、术语表 **104.3→55.6 ms**（`same_obj=True`）
- **四条基线**：开启 / 关闭完全一致——正向 **67/67**、负向 **22/22**、H **9/10**、L **14/15**；未过题与已知一致（H「简历写作规范文档一共有多少字？」0.4891；L「块大小 800→600 依据指标」0.9871）。**口径修正（v1.33.2）**：此处的 L **14/15 是单次观测**，三轮复测为 **13–14/15**（14/14/13，均值 13.67），波动来自 L9 一道题的判定模型非确定性——**不构成稳定基线**，对外应报区间，详见 `docs/审查-review/v1.33.2-baseline-variance/report.md`
- **并发与内存**：锁只保护 `OrderedDict` 与统计，**构建在锁外**；LRU 上限 6；`tracemalloc` 主 **12.6 MB** + 标题 **17.0 MB**，服务器 RSS **525.0 vs 452.4 MB**（+72.6）；指纹 52–61 ms/次
- **全量回归**：pytest **498 passed / 29 skipped**（401.27 s）、前端 `npm run build` 退出码 0、E2E **29 passed**（81.53 s，临时服务已停）
- **未做（授权边界）**：`load_corpus` 复用、图实例复用、`embed_query` LRU、rerank 候选数调参；拒答阈值 0.39、判据口径、题集、数据集全程未改
- **文档同步**：功能规格 §21、LLD §13、测试用例 §56、交接 §66、README 版本历史、审查报告 `docs/审查-review/v1.33.0-bm25-cache/report.md`、TodoList；数据库设计不涉及（无表结构变更）

## [v1.32.0] - 2026-11-08

### 变更

- 主题：TTFT 优化三项验证：可答性判定跳过保留、重排候选与并行缓存撤回
- **保留（优化 1）**：高置信 B 类题跳过可答性判定——`≤40 字` + B 类问法 + 无 A/C 类事实槽 + `top1 rerank ≥ 0.80` + 主实体命中证据，插在 clarify 之后、`judge_answerability` 之前；`src/eval/metrics.py` 同口径镜像，保证基线能测到真实影响。判定判据、`0.39` 双阈值、题集、数据集**均未改**
- **TTFT 前后（交错 A/B，12 题 × 2 轮，每变体 n=22，不去异常值）**：skip p50/p95 **4353.9 / 4898.1 ms**，noskip **4449.2 / 5780.1 ms**（p50 −95.3、p95 −882.0）；判定调用 22 → 14（跳过 8 次），被跳过题预生成段 Δ −525 ms（均值）/ −742 ms（中位）
- **误判评估**：12 道基准题跳过 6/12；H 硬负例 **0/10**、L 硬负例 **0/15** 跳过（收紧 A 类槽位前 L 会误跳 4 题）；四条基线不变
- **四条基线**：正向 **67/67**、负向 **22/22**、H **9/10**、L **14–15/15（区间，受 L9 判定抖动影响；当期单次观测 14/15）**（与 v1.31.1 一致）
- **全量回归**：pytest **492 passed / 29 skipped**（281.91 s）、前端 `npm run build` 通过（11.00 s）、E2E **29 passed**（60.71 s，临时服务已停）
- **文档同步**：功能规格 §20、LLD §12、测试用例 §55、交接 §65、数据库设计 §6.5、README 版本历史、审查报告 `docs/审查-review/v1.32.0-ttft/`、TodoList
- **未优化（已记录）**：每请求 `build_graph` → `build_hybrid_ctx` 约 1.19 s（`load_corpus` 143 ms + `_build_bm25` 1043 ms），计入生产 TTFT，不在本轮三项范围

### 移除

- **撤回（优化 2）**：重排候选 32 → 16 实测 rerank 段仅省约 175 ms（远小于预估 400–500 ms），且正向 67/67 → **64/67**、L 14/15 → **13/15**，按纪律回退 `RERANK_CANDIDATE_FACTOR=2`
- **撤回（优化 3）**：探针显示 BM25 召回仅 4.5 ms、向量化 136 ms——并行 A/B retrieve 段 −34 ms（噪声级），查询向量缓存 TTFT p50 仅 −1.7 ms；两项代码已移除，只留注释记录实测依据

## [v1.31.1] - 2026-11-08

### 变更

默认知识库 `kb_collection` 的语料口径**写实**为 **124 个来源 / 2532 个分块**（2026-11-08 实测 `blocks 2532 / sources 124`），不为凑「133 篇」加入任何不该入库的文件。范围定义与路径级排除清单见《数据库设计说明书》§6，摘要如下：
- **纳入**：`data/` 递归扫描的 `.md` / `.txt` / `.docx`（loader 支持的文档后缀），且未被 `data/.kbignore` 排除。
- **排除（5 个文档文件）**：2 个测试种子 `_test_seed_0.md` / `_test_seed_1.md`；`faq.md`（独立库 `kb_FAQ_hezk`）；2 个 SHA256 完全相同的重复文件（`经验仓库/.../简历写作规范-resume-writing-standard.md` 与 `经验仓库/开发提示词经验总结文档.txt`，只保留根目录 / `.md` 版本）。
- **排除（9 个非文档后缀）**：`.gitkeep` / `.kbignore` / `app_offline.db` / `cn_geo.json` / 5 个评测集与幻觉实验 `.json`。
- **不凑数的依据**：「133」来自经验仓库 `md120 + py10 + mjs3`，`.py` / `.mjs` 不在 loader 支持范围，故不纳入。
- **索引重建**：`python src/main.py build --rebuild`（先 `$env:PYTHONPATH='src'`）。`src/document/indexer.py` 的 `HNSW_METADATA`（`hnsw:space=cosine` + `sync_threshold/batch_size=1e8`）是规避 chromadb 1.5.9 Windows 落盘缺陷的必要设置，**不可删除**；`requirements.txt` 已锁死 `chromadb==1.5.9`，升级前必须重跑重建与四条基线。
- 主题：检索双通道补齐 + HNSW 索引回放 + 语料口径书面化
- **版本锁死**：`requirements.txt` 改 `chromadb==1.5.9` 并注明「升级前必须重跑重建 + 四条基线 + 新进程重开」
- **语料口径书面化**：124 sources / 2532 blocks（不凑 133），排除 5 个文档文件 + 9 个非文档后缀，路径级清单与重建步骤见数据库设计 §6 与 README「语料范围」
- **四条基线**：正向 **67/67**、负向 22/22、H 9/10、L **14–15/15（区间，受 L9 判定抖动影响；当期单次观测 14/15）**（后两项为既有未过题，未改判据/未换数据集/未缩题）
- **文档同步**：功能规格 §19、LLD §11、测试用例 §54、交接 §64、数据库设计 §6、README 语料范围、README 版本历史、TodoList
- **证据**：`docs/审查-review/v1.31.1-hnsw-replay/report.md`、`logs/_tmp_hnsw_*.log`、`logs/eval_{v2,h,l}_v1311_after.log`

### 修复

- **两条掉分修复（只动检索层）**：新增短问法（≤12 字）标题通道（`文件名 + 章节路径 + 正文` 重建 BM25，去疑问词查询）与术语对照通道（语料「英文（中文）」括注扩展译名）；`rrf_fuse` 支持 `*extra_channels`。正向 **65/67 → 67/67**：#33 正确块 top1（0.8189）、#47 正确块 top1（0.9720）
- **HNSW 报错根因定位与修复**：chromadb 1.5.9 Windows 持久化缺陷——`index_metadata.pickle` 的 `max_seq_id=None`、`id_to_seq_id` 为空（二进制齐全），新进程报 `Error creating hnsw segment reader`；非并发 / 非旧索引残留 / 非 embedder 时序。修复：三处 Chroma 构造传 `HNSW_METADATA`（`hnsw:space=cosine` + `sync_threshold/batch_size=1e8`），索引常驻 `embeddings_queue`，启动回放（2532 块约 1 s）；坏索引从 `chroma_db.bak_v1311_broken` 无损重建 2532 块

## [v1.31.0] - 2026-11-08

### 变更

- 主题：语料切换（方案 C）+ 索引路径相对化 + 全量重建
- **语料扩容**：知识库并入经验仓库，入库 **124 份**（原有 4 份 + 经验仓库 120 份）；三库重建 `kb_collection` **2532 块**、`kb_FAQ_hezk` 2 块、`kb_clarify_demo` 6 块
- **路径相对化**：`source` 统一为相对 `data/`（默认库）/ 项目根（演示库）的 posix 路径，容器与宿主机同逻辑路径，引用卡片不再出现 `/app/...` 或 `D:\...`
- **基线**：正向 65/67（#33 / #47 掉分，v1.31.1 已修复）、负向 22/22、H 9/10、L 14/15
- **遗留**：语料「方案 C」口径为推断、宿主机 hnsw 报错未定位（均已在 v1.31.1 收口）

### 修复

- **切分死循环修复**：`structured_splitter.py::_parse_blocks` 对孤立 `|` 行不前进，124 份毫秒级完成

## [v1.30.0] - 2026-11-07

### 变更

- 主题：登录态迁至 sessionStorage（同浏览器双标签可双身份在线）
- **问题**：v1.29.0 双端双开实测发现同配置双标签会话互斥——`zhiku_token`/`zhiku_user` 存 localStorage，且 axios 每个请求都从 localStorage 取 token，后登录者覆盖前者；管理员标签一刷新即被顶成员工（`/admin/docs` → `/`，管理 10 项 → 员工 7 项）
- **改动**：`stores/auth.ts`、`api/client.ts`、`router/index.ts`、`api/chat.ts`、`TraeOfficeView.vue`、`admin/SpaceDetailView.vue`、`admin/UsersView.vue`、`ModelsView.vue`、`AgentsView.vue` 统一改读写 `sessionStorage`；`auth.ts` 启动时幂等清理 localStorage 旧键；无效/过期 token 由 401 清登录态并跳 `/login`（不白屏）
- **实测（dev 5173 + 生产构建 8080/API 18000 两套）**：同配置双标签管理员刷新仍 `/admin/docs` + 管理 10 项 + 会话区 0，`/admin/users` 可访问；员工刷新仍 `/` + 员工 7 项；隔离上下文并发互不污染；越权双向逐条拦截；员工新会话答完入列且唯一高亮
- **回归**：pytest **488 passed / 1 failed / 29 skipped**（234.21s，失败项为实况天气断言「晴」当日返回「小雨」，环境依赖、与本次改动无关）、`npm run build` 成功、E2E **29 passed**（56.63s）
- **环境说明**：本机 Docker Desktop 服务无法启动（需管理员权限），8080/18000 用生产构建 + `/api` 反代复测，容器未起

## [v1.29.0] - 2026-11-08

### 新增

- **E2E 适配与新增**：原用 `e2e_admin` 跑聊天/知识库/智能体/产物/办公室等用例改用 `e2e_emp`；新增 `tests/e2e/test_frontend_roles.py` 11 条（管理员落地页、8 条员工路由拦截、员工导航与管理项互斥、新会话答完入列并选中）

### 变更

登录后按账号角色进入各自界面，两侧互不串门：
| 角色 | 落地页 | 可见导航 | 说明 |
|---|---|---|---|
| `employee`（员工） | `/`（问答欢迎态） | 新对话、知识库、知识搜索、Wiki、智能体、Trae 办公室、产物（7 项）+ 侧栏会话列表 | 与 v1.28.x 完全一致，未做任何改动 |
| `admin`（管理员） | `/admin/docs`（文档管理） | 工具箱、管理总览、文档管理、任务中心、用户与权限、知识库空间、运行日志、自动化、集成中心、模型目录（10 项） | 不渲染员工导航、会话列表、首登引导，也不发 `/api/sessions` 请求 |
- **藏 + 拦**：员工侧路由（`/`、`/agents`、`/artifacts`、`/kb-overview`、`/knowledge-search`、`/wiki`、`/office`、`/sessions`）均带 `meta.employee`，管理员直接输入 URL 会被 `router.beforeEach` 重定向到 `/admin/docs`；管理侧路由带 `meta.admin`，员工访问回 `/`。
- **无后门**：不提供「去员工端」入口，也不做预览式聊天；管理员要体验问答须用员工账号登录。
- **落地页理由**：文档管理是知识入库运维的起点（文档不入库，问答/知识库空间/评测都无从谈起），也是管理员最高频动作。
- **登录态存储（v1.30.0）**：`zhiku_token` / `zhiku_user` 存 `sessionStorage`（标签页级隔离），同浏览器两个标签可各持一个身份；localStorage 旧键在启动时幂等清理。
- 实现位置：`frontend/src/router/index.ts`（`ADMIN_HOME` + 守卫）、`frontend/src/layouts/MainLayout.vue`（条件渲染）、`frontend/src/views/LoginView.vue`（登录跳转）、`frontend/src/components/CommandPalette.vue`（命令分流）。
- 主题：角色信息架构分离 + 侧栏会话刷新修复
- **管理员/员工信息架构分离**：员工导航、会话区、首登引导、下拉「会话列表」对 admin 全部不渲染；员工侧 8 条路由加 `meta.employee`，管理员直达 URL 一律重定向 `/admin/docs`；管理员登录落地 `/admin/docs`；命令面板按角色分流。员工端导航（7 项）、默认页 `/`、权限行为零变化
- **回归**：pytest **489 passed / 29 skipped**（252.14s）、`npm run build` 成功、E2E **29 passed**（57.29s）
- **硬约束**：未改检索/判定/参数/判据，四条行为硬指标 67/67、22/22、9/10、13/15 不受影响
- **副作用（如实记录）**：只有管理员账号的人无法在 Web 端体验问答与知识库问答，需另建员工账号；本轮按要求不加后门

### 修复

- **会话列表不刷新（缺陷修复）**：根因是 `ChatView.vue` 的 `onFinal` 只派发了 `zhiku:sessions-updated`，**从未把后端返回的 `session_id` 写回 URL**；侧栏选中态是 `data-active = route.query.thread === s.id`，URL 无 `thread` 时新会话既不高亮也无法区分。另一处同源问题是 `MainLayout.vue` 的 `newChat()` 在已处于 `/` 时调 `router.push` 属重复导航，`watch(route.query.thread)` 不触发、`threadId`/消息不复位，下一次提问会续写旧会话，侧栏自然不新增。修复：`final` 后 `router.replace` 回写 `?thread=<id>`；空白页「新建会话」改广播 `zhiku:new-chat` 显式复位

## [v1.28.1] - 2026-11-06

### 变更

- 主题：用户视角延迟口径 + 消灭 1412ms 观测盲区
- **结论**：那 1412ms **不在首 token 之前，而在末 token 之后**——用户早已看到完整答案；拖尾中 1077.5ms（97.0%）是图内记忆抽取。上一轮误判为「未归段」，是因为记忆抽取的模型输出被当成答案 token 推给前端，末 token 被推迟到抽取结束（客户端 last_token 与 mem_end 仅差约 8ms）
- **口径改造**：`src/obs/timing.py` 新增 `marks`（first_token/last_token/graph_end/final/end 相对偏移）与 `phases`（audit/memory/citations/usage/title/suggest），`derived()` 输出 `ttft_ms / stream_ms / tail_ms / post_final_ms / stream_total_ms`；`total_ms` 保留并附 `total_note`：含图内拖尾（审计/记忆/引用组装），不含 final 之后的用量/标题/追问
- **记忆抽取延后**：`build_graph(defer_memory=True)` 时 `memory_node` 返回 `{}` 不写状态，抽取在 `final`/`meta`/`suggest` 之后执行；`final` 的 `citations/route/answer` 与延前逐字节一致
- **实测（kb，n=5）**：拖尾 p50 **1111.3 → 35.4ms（−96.8%）**，p95 1338.3 → 37.6；TTFT p50 2795.6ms、流式 p50 755.9ms（无系统性变化，说明砍掉的只是拖尾）
- **一致性**：同轮 `final.citations` vs 审计列逐字节一致 A 9/10、B 9/10（唯一差异 clarify 的 `[]` vs `NULL`，两轮相同，属既有语义）；route 10/10、refused 10/10
- **硬约束复核**：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15 —— 与 v1.28.0 完全一致
- **回归**：pytest **489 passed / 18 skipped**（202.22s）、前端 build 成功（1.13s）、E2E **18 passed**（42.82s）。证据见 `docs/审查-review/v1.28.1-user-timing/report.md`

### 修复

- **token 通道修复**：`src/api/chat.py` 按 `langgraph_node` 白名单（`_ANSWER_NODES`）过滤 messages 通道，只有作答节点的增量可成为答案 token，用量也只取作答节点

## [v1.28.0] - 2026-11-06

### 变更

- 主题：全链路分段计时 + 工程完备性
- **观测（先做）**：新增 `src/obs/timing.py`（contextvars + JSONL 落盘 + p50/p95/max 聚合），在 `rewrite / expand / retrieve / fuse / rerank / answerability / generate` 七处埋点；新增 `GET /api/timings`、`/api/timings/stats`、`/api/timings/{request_id}`（admin）。开关 `timing_enabled=false` 时全部为空操作
- **实测剖面**：评测口径（89 题、无生成）最大段 **rerank p50 745.77ms（54.1%）**；真实问答口径最大段 **generate p50 1618ms（34.6%）**；扩展触发后总耗时 1378→2763ms（+100.5%），其中扩展段 1778ms ≈ 959ms 上游改写 + 819ms 第二次检索。详见 `docs/审查-review/v1.28.0-timing/profile.md`
- **扩展延迟复测**：客户端实例复用 + `query_expand_max_tokens=128` 后，配对差值均值 **−11.0ms**（噪声内），p50 959.4→954.6ms——**压不动**，耗时由上游模型解码 + 第二次重排检索主导（`expand_latency.json`）
- **评测异步化**：新增 `src/api/eval_tasks.py`——`POST /api/eval-sets/{id}/run-async` 返回 task_id，`GET /api/eval-tasks[/{id}]` 轮询进度与结果；线程池 `eval_task_max_workers`（默认 2）+ TTL 清理。同步/异步三跑对照：`hit_rate=1.0 / refusal_accuracy=1.0 / total=89` 完全一致，逐题通过/拒答判定 89/89 一致（唯一 `kept` ±1 已用同路径 6 次重复实验证明为 rerank 边界抖动）
- **Docker 化**：新增根 `Dockerfile`（python:3.11-slim）、`frontend/Dockerfile`（node:20 → nginx:1.27）、`frontend/nginx.conf`（SPA 回退 + SSE 关闭 buffering + `/api` 反代）、`docker-compose.yml`（后端 18000、前端 8080、healthcheck、数据挂载）、`.dockerignore` ×2；**密钥只走运行时环境变量，镜像内无明文**
- **CI**：新增 `.github/workflows/ci.yml`（backend pytest + frontend build）与本地等价脚本 `scripts/ci.ps1`
- **启动期配置校验**：`src/config.py` 新增 `ConfigError` + `validate_config(cfg, require_keys)`；`api/app.py` lifespan 与 `src/main.py` 入口均先校验后启动（在线缺密钥 / 参数越界 → 启动即报错）
- **硬约束复核**：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15 —— 与 v1.27.0 完全一致；未改任何检索/判定参数

## [v1.27.0] - 2026-11-06

### 变更

- **判定只解决「话题相关但答案槽缺失」，不解决检索召回**：H6「支持哪些导出格式」被判可答，因为语料踩坑记录确有「导出 PDF 后多设备检查」，PDF 是真实导出格式——这是判据下的正确可答，不是漏拒；H 拒答 9/10 仍达标。
- **B 类边界题会放行**：留出集 15 条基线可答题中 2 条被判可答——「切分后每块保留的元数据字段名是什么」（语料写了「来源文件与节标题」但没写 `source`/`section` 字段名）、「块大小 800→600 依据的指标是什么」（语料写了「经评测调优」但没写指标）。按「边界偏可答」的既定取舍放行，不通过改判据/调阈值掩盖。
- **判定失败一律不拒**：关闭开关、离线（FR-038）、超时（3s）、异常、输出非 JSON → 维持现状作答。这是可用性优先的显式取舍；代价是模型抖动时漏拒会回到 v1.26.0 水平。
- **延迟不是零成本**：配对增量 p50 430ms、朴素前后差 +567ms，均在 600ms 门槛内但已占大头；判定位于生成之前，**没有可并行的有效对象**，进一步提速只能换更小模型（7B 实测正向误拒 5 条）或减少证据条数（有误拒风险）。
- **判据依赖小模型遵循指令**：14B 在「计数题逐字数」「指认题同义表述」两条规则缺失时会误拒（P28/P58），提示词已补通用规则而非个案；换模型需重跑 67 正 + H + 留出集。
- **引用真实性不等于答案正确**：本轮核验的是「引用编号在上下文范围内且引用句与正文有重合」（66/66），不覆盖「答案选错片段但引用合法」的语义错误。

## [v1.26.0] - 2026-11-06

### 变更

**以下为 v1.26.0 记录（仍然成立）：**
**能力边界（v1.26.0 实测记录）**
- **查询改写只作用于「已判定拒答」的请求**：基础检索跨阈的请求不触发改写，因此不可能把原本作答的正向题改坏（89 题正向 100%）；关闭 `query_expand_enabled` 即完全回退 v1.25.0 行为。
- **改写不是万能**：61 号同义问法 10 条中 S6（0.0385）与 S8（0.2816）改写后仍未跨阈；C 方案能修 S8（0.7270）但 p95 延迟 +293%，不采纳。这两条属改写能力边界，不通过下调阈值规避。
- **近域拒答边界不变**：H1–H10 在门禁策略下仍 0/10 被作答（改写只在已拒请求上做，未制造伪匹配）；v1.25.0 记录的维度词表外漏检问题依旧存在。
- **单条扩展请求延迟 +103%**（p50 1.00s→2.03s，p95 1.31s→2.32s，额外约 230 LLM tokens / 次），超过 50% 成本上限；因触发面仅限被拒请求（89 题中 23 道，整体约 +26%）、且主指标收益明确（61 号跨阈 + 同义鲁棒性 4/10→8/10）而采纳。若后续全量开启改写，需重新评估该上限。
- **改写依赖 LLM 可用性**：超时（`query_expand_timeout_s=8.0`）、异常、离线（FR-038）或输出不合约（空/超长/与原问等价）一律返回 `None`，原链路照常拒答/兜底，增强路径不得拉低可用性。

## [v1.25.0] - 2026-11-06

### 变更

**以下为 v1.25.0 记录（仍然成立）：**
- **近域拒答依赖可配置维度词表**：`refuse_scope_attributes`（语言/租户/并发/私有化/价格等）由 22 道负向题取证枚举。词表外、且 rerank 分落在 `[0.39, 0.95)` 的「属性缺失型」问题会被作答。
- **词表外漏检三类**（10 条难近域实测 0/10 拒答）：①数量/参数未写（幻觉率降幅 0.9139、网格步长 0.9119、文档字数 0.8139）；②名称未写（算法名 0.7488、解析器名 0.9606、规划策略 0.4755）；③关系未写（Chroma 持久化路径 0.6624、导出格式 0.5329、制定方 0.4285）。
- **通用查询词覆盖率无法替代词表**：0 误伤点对上述 10 条召回 **0/10**；要召回 7/10 需把阈值设到 0.80，代价是 **14 条正向误伤**（如「简历要写几页？」「RAG 的中文全称是什么？」）。覆盖率只判断「词是否出现」，不判断「答案是否存在」——3 条漏检题的覆盖率仍为 1.00。详见 [可行性实验报告](docs/审查-review/v1.25.0-refuse-generic/report.md)。
- **高置信带豁免**：Top-1 ≥ 0.95 不做规则拒答（H10 0.9606 因此漏检），该豁免为保护正向题而保留。
- **词表外「远域」问题仍由基础阈值覆盖**：12 条词表外远域题（数据源/办公软件/操作系统/浏览器/移动端/SSO/并发/上下文窗口/推理成本/二次开发/备份/训练数据）Top-1 均 < 0.24，全部被 0.39 阈值拒答，不受上述边界影响。
- **61 号属 reranker 措辞校准边界**：正确块 `ATS#10` 已是 rerank 第 1 名，但该问句措辞下仅 0.0824；同一块换问法可达 0.9495–0.9784，整节父块全文也仅 0.2477。属模型能力边界，**不通过下调阈值规避**。详见 [61 号诊断报告](docs/审查-review/v1.25.0-issue61/report.md)。

## [v1.24.0] - 2026-11-06

### 变更

- （仅提交记录，无详细说明）提交：feat(eval): v1.24.0 双覆盖率 + 表格重排补偿 + 拒答多信号合议

## [v1.23.4] - 2026-11-06

### 变更

- 主题：python_repl 代码执行工具（沙箱子进程，2026-11-06）
- **背景**：工具全景清点后用户追问「代码解释器/执行呢」——补齐 ChatGPT Advanced Data Analysis 类标配；拍板方案 A（本地沙箱子进程，AskUserQuestion 超时未响应按预置推荐实施，B/C 记录 LLD 备查）
- **实现**（`src/agent/tools.py`）：AST 静态闸（import 白名单 14 标准库 / 禁 open·eval·exec·compile·`__import__`·input / 禁 os·sys·subprocess·socket·urllib 等危险名）→ `subprocess.run([python, -I, -X, utf8, -c, code], timeout=5)`（`-I` 隔离模式；`-X utf8` 解决 Windows 子进程中文乱码——`-I` 会忽略 PYTHONIOENCODING，实测踩坑）；输出截断 4000 字符；无 print 的单表达式自动补 print（REPL 兜底）；超时/运行错误/无输出均友好提示
- **注册与路由**：TOOL_REGISTRY/CATALOG +1；意图正则含「写代码/运行代码/用 python/N次方/阶乘/斐波那契/素数」；由用户在智能体管理勾选装载（种子 v8 已发布不动）
- **测试**：新增 `tests/test_v1234_python_repl.py` 16 条（合法执行/字符串中文/白名单外 import/危险调用/危险名/运行错误/超时/截断/表达式兜底/注册/意图 6 命中 2 不误伤）；全量 pytest **483 passed**（227.53s）
- **安全口径**：白名单模块未知子属性（如 math.os）AST 层不可判定，由运行时 AttributeError 兜底，逃逸面实测不存在；文件/网络/进程三类能力全封

## [v1.23.3] - 2026-11-06

### 变更

- 主题：工具完整性补齐（现有修复 + 三新工具，2026-11-06）
- **背景**：工具清点确认 `query_employee` 为静态 4 人演示表、计算器 MCP 未被默认智能体装载；对照主流 AI 产品标准工具集缺日期运算/汇率/单位换算三类，用户拍板四项全做
- **query_employee 真实化**：新表 `employee`（v1.23.3 建表 + 种子 4 人迁移）；工具改读库（含 mobile/email 字段），库异常/表空回退静态演示表（FR-026）；管理端 CRUD 留待后续拍板
- **计算器 MCP 启用**：种子 `seed_version=8`——数据分析师 `mcp_servers` 追加 `{"service_id": 3}`（SSE 计算器），只追加不清空
- **三新工具**：`date_calc`（today/diff/add/weekday，纯离线，支持 YYYY-MM-DD/YYYYMMDD/YYYY年M月D日）、`exchange_rate`（open.er-api.com 免密钥 160+ 币种，失败如实报错**不编数**）、`unit_convert`（长度/重量/面积/数据/温度五族离线换算，含 -40C=-40F 边界）
- **注册与路由**：`TOOL_REGISTRY`/`TOOL_CATALOG` 各 +3；意图正则含「N天后/还剩多少天」数字形态；`is_tool_intent` 仍按智能体勾选过滤
- **测试**：新增 `tests/test_v1233_tool_completion.py` 23 条（employee 读库/降级、日期四 op、汇率成功/未知币种/网络失败、五族换算、意图命中/不误伤、种子 v8 幂等）；全量 pytest **458 passed**（257.68s）
- **实跑**：李娜查库命中（分机 8032）；2026-11-06+100天=2027-02-14 星期日；100 USD=668.25 CNY；100 磅=45.36 公斤；详见 LLD §6.17

## [v1.23.2] - 2026-11-06

### 变更

- 主题：get_weather 全国地区支持
- **问题**：v1.23.1 城市表仅 7 键，「成都天气」「九龙坡区天气」答不支持；用户要求覆盖中国所有地区
- **取数验证**：Open-Meteo 地理编码地级市可用但**区县级大量缺失**（两江新区/垫江县/九龙坡区均无结果）且拼音同名误配率高（九龙坡→云南镇、腾冲→广东、香格里拉→河北社区）；Nominatim 连续超时；高德/百度需 API key → 选 **AreaCity ok_geo.csv（GitHub 公开数据）离线内置**：deep≤2 且坐标非 EMPTY 共 **3257 条** → `data/cn_geo.json` 289 KB（台港澳区县坐标 EMPTY 未收录，如实边界）
- **实现**（`src/agent/tools.py`）：`_load_geo_table`（懒加载 + 路径限定 `data_dir_abs` + 缺失/损坏降级 7 键）/ `_normalize_region_name`（剥后缀重试 + 补「市/县/区」变体）/ `_region_significance`（同名消歧：`_MAJOR_CITIES` 路径优先 + d=1 优先，「南山区」→深圳非鹤岗）/ `_resolve_region` 四层查找（精确名 → 全路径包含 → **组合拆分**「深圳南山区/重庆两江新区」（直辖市 d=0 也作 head）→ 前缀）；回答带**全路径**（「广东省深圳市南山区」）供用户辨别
- **降级链**：表未命中 → 示例引导；Open-Meteo 失败 → 演示表城市（按基名匹配「北京市北京市」→北京）回演示串，其余**如实「暂时不可用」不编数据**；离线 FR-038 不变（不发请求）
- **测试**：新增 `tests/test_v1232_weather_nationwide.py` 22 条；按全国口径更新 v1.23.1 与 test_agent_tools 断言 6 条；全量 pytest **421 passed**（221.19s）
- **实跑**：成都 17.5℃ 晴 / 重庆两江新区毛毛雨 18.4℃ / 乌鲁木齐 3.6℃ 阴 / 哈尔滨 -7.5℃ 多云 / 杭州西湖区 15.9℃ / 香港 27.4℃ 毛毛雨中；「台北」如实提示未收录；详见 LLD §6.16

## [v1.23.1] - 2026-11-06

### 变更

- 主题：时效锚词分话题 + get_weather 真实数据源
- **问题取证**：qa_record id=365——「今天重庆两江新区天龙石路气怎么样」（笔误漏「天」）未命中天气工具正则 `(天气|气温|下雨)`，知识库未命中转全网后，v1.19.0 时效增强对含「今天」的问法**无条件追加「赛果 比分 战报」+ news 主题**，天气页非新闻 → 唯一召回为两江新区足球赛报道
- **测试**：新增 `tests/test_v1231_weather_anchor.py` 15 条（锚词分话题 6 / get_weather 实况与降级 9）；更新 `tests/test_weknora_v119x_p1.py` 时效用例 1 条（新闻话题断言反转）；全量 pytest **383 passed**（193.56s）；`npm run build` 沿用 v1.23.0（本轮未改前端）
- **实跑**：在线「重庆两江新区今日天气：阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）」；未知城市引导文案含重庆；详见 LLD §6.15

### 修复

- **修复 1（锚词分话题）**：新增 `_SCORE_TOPIC_RE` / `_is_score_topic`（赛事/联赛/比分/电竞…词表，纯函数）；`_expand_recency_query` 仅赛果话题追加锚词；`exclude_terms` 赛果话题全量 5 词、非赛果收窄 `[前瞻, 预测]`；`_inject_recency_hint` 仅赛果话题注入；`_RECENCY_QUERY_RE`（时效判定）不变——天气/新闻仍享受 news + days=2 + 12 条时效窗口
- **修复 2（真实天气）**：`get_weather` 升级 Open-Meteo 实况（免密钥，`_WEATHER_GEO` 7 键含重庆/重庆两江新区/两江新区，`_WMO_TEXT` 22 档中文映射）；降级链：离线（`cfg.offline`）不发请求直接演示表（FR-038）→ 网络异常/字段缺失 warning 留痕回落演示表（FR-026，输出与旧版逐字一致）

## [v1.23.0] - 2026-11-06

### 变更

- 主题：结构化切分重建
- **能力**：`structured_splitter` 按标题层级建 section（不跨标题合并）；表格整块转结构化文本（无竖线碎片）；列表/代码块整块保留；超长段才按语义边界细切
- **父子块**：子块检索 + 父块喂模型；`parent_content` 与 `expand_to_parent` 保证上下文完整，引用仍指向子块真实来源
- **重建**：`kb_collection` 28→45、`kb_FAQ_hezk` 2→2、`kb_clarify_demo` 4→6；`data/` 源文件未改，新增 `.kbignore` 保证默认库语料可复现
- **实测（89 题，同一模型）**：命中率 0.940299→**0.970149**；拒答 0.954545 持平；Top-1 0.985075 持平；MRR@10 0.992537 持平；覆盖率 0.875→**0.666667**（下降如实报）
- **关键题**：28 FAIL→PASS；62 PASS（0.50 下会 FAIL）；47 仍 FAIL；61 Top-1 已到正确节但分数 0.0824 仍 FAIL
- **配置**：新增 `structured_split_enabled` / `split_child_target_chars` / `split_child_max_chars` / `split_child_overlap_chars` / `split_min_child_chars` / `split_table_as_text` / `parent_expansion_enabled`；`rerank_refuse_threshold` 0.50→0.39
- **未动**：V-01 口径、v1.20.4 脏源过滤、v1.21.0 clarify 行为、v1.22.0 评测集接口口径
- **测试**：全量 `pytest` = **366 passed / 18 skipped**（273.90s）；`npm run build` 成功（11.18s）；E2E **18 passed**（53.62s）

## [v1.22.1] - 2026-11-06

### 变更

- （仅提交记录，无详细说明）提交：v1.22.1 标签取证 + 必需块覆盖率 + V-01 补 88 号

## [v1.22.0] - 2026-11-06

### 变更

- 主题：FR-039 评测集管理界面化
- **能力**：管理端「工具箱」第三页签「评测集」，可新建/编辑/删除评测集、增删改题目、导入/导出 `data/eval_dataset.json` 同格式文件、触发评测并查看命中率/拒答正确率与逐题明细；员工端不可见、直连 403
- **接口**：8 个接口全部 `require_admin`（列表/详情/新建/编辑/删除/导入/导出/触发评测），触发评测复用 `eval.metrics.run_eval`，不另写评分；结果只返回当次、不落库
- **存储**：SQLite `eval_set` 表（`items_json` 整体存取）；表为空时把 `data/eval_dataset.json` 播种为「默认评测集（可编辑）」，删除后不自动重建
- **兼容**：`load_dataset` / `save_dataset` 签名与 JSON 格式不变，CLI `eval --dataset` 零回归（10/10 PASS）
- **配置**：`eval_set_max_items` / `eval_set_name_max_len` / `eval_question_max_len` / `eval_import_max_bytes` 进 `Config`
- **未动**：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤、v1.21.0 clarify 路由
- **测试**：新增 `tests/test_eval_sets.py` 20 条 + E2E 2 条；`pytest` = 344 passed / 16 skipped；`npm run build` 成功；E2E 18 passed（详见测试计划 §16）

## [v1.21.0] - 2026-11-06

### 变更

- 主题：FR-013 追问澄清（方案 B，2026-11-06）
- **能力**：多值冲突（主）+ 极窄缺参数白名单（标准/额度/上限/目标/比例/期限）命中时，**阻断当前轮只发一条模板反问**——不调模型、零 token、零引用；新增独立路由 `clarify`（不复用 `refuse`）
- **插入点**：`classify_node` 内、V-01 `is_internal_org_question` 判定**之后**；`@mention` 与附件分支显式豁免；指令型提问（整理成表格/翻译/总结等）不反问；赛事比分仍走 `web`
- **降级**：判定器异常 / 离线 / `clarify_mode="note"` → 不进 `clarify_node`，正常作答 + 末尾附注，且附注只在检出时出现
- **配置**：`clarify_enabled` / `clarify_mode` / `clarify_min_score_ratio` / `clarify_min_chunks` / `clarify_tier_ratio` / `clarify_slot_whitelist` / `clarify_llm_polish`（默认关）
- **演示库（构造样本·非真实业务数据）**：`tests/fixtures/clarify/` 两份样本 + `build_demo_kb.py` 构建/清理；库名「演示库-FR013澄清（构造样本）」，collection `kb_clarify_demo`，4 片段；默认库 `kb_collection` 28 片段与 `kb_FAQ_hezk` 2 片段未动
- **未动**：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤与「过滤前重编号」
- **测试**：新增 `tests/test_clarify.py` 15 条；`pytest tests -q` = 324 passed / 16 skipped；`npm run build` 成功；E2E 16 passed；真实链路与 API 级审计均验证通过（详见测试计划 §15）

## [v1.20.4] - 2026-11-05

### 变更

- 主题：检索脏源过滤
- **根因（实测证据）**：D3 联网结果里 `https://www.fao.org/faostat/en` 是 Tavily 直接返回的错误页——`title="404 Error Page"`、`score=0.98557`（该批最高）、`content` 为 404 正文，**响应不带 HTTP 状态字段**；我方 `web_search` 原样编号拼进提示词、`web_node` 原样写入 `web_sources`、`guard/citation.py::web_citations` 只按正文 `[n]` 重排不校验 URL。该 URL 实测 HTTP **200**（302 后渲染 404），是软 404
- **过滤**：新增 `guard/web_sources.py`，在提示词组包**之前**过滤并**从 1 重编号**（`[n]` ↔ 提示词 ↔ `web_sources` ↔ 引用卡恒定对齐）。静态过滤默认开：非法 URL / 域名黑名单 / 错误页特征（标题或正文前 200 字，教程类标题不误杀）/ 去重；在线状态校验默认关（软 404 拦不住，且 403/超时会误杀正常站点），可配死码集合，403 与异常一律放行
- **全过滤决策**：`web_search` 返回哨兵 → `web_node` 输出「候选均为失效页/错误页，未找到可核对来源，不给出结论」且 `web_sources=[]`、`citations=[]`——**不保留死链做保底**
- **复测（新 thread_id）**：D3 来源 8→7（剔除 fao，`error_page`）、引用 3→2，2/2 URL 实测 200；D4 来源 8→8、引用 5 条（维基/RFI/VOA 本机超时属网络不可达、百科 403 反爬，按口径放行）；D1·D2 仍 `kb` 各 1 条，D5 仍 `refuse`
- **配置**：`web_source_filter_enabled` / `web_source_blocked_domains` / `web_url_check_enabled` / `web_url_check_timeout` / `web_url_check_workers` / `web_dead_status_codes`（黑名单与开关支持 `WEB_SOURCE_BLOCKED_DOMAINS` / `WEB_URL_CHECK_ENABLED`）
- **测试**：新增 `tests/test_web_source_filter.py` 18 条；本轮未改前端，`npm run build` 与 E2E 沿用 v1.20.3 结果（16/16）

## [v1.20.3] - 2026-11-05

### 变更

- 主题：人工走查四条修复
- **V-01 主体错配**：新增 `guard/refuse.py::is_internal_org_question`（第一人称组织指代识别，单独「内部」不命中以防误伤公共知识）；知识库无依据时 `route=refuse`、不联网兜底，输出内部资料缺失文案。D5 由 `web` 未拒答 14.62s → `refuse` 3.92s
- **V-03 联网引用卡**：`guard/citation.py::web_citations` + `graph.export_citations` 统一 kb/web 引用出口（`kind` 区分来源，`no` 对应正文 `[n]`）；接口与审计落库共用；前端引用卡区分「网页/知识库」，网页可展开看标题并打开原链接。D3 0→3 条、D4 0→4 条
- **V-04 引用噪声**：根因是阈值只做路由、未过滤同批片段；新增 `citation_min_score_ratio`（默认 1.0，≤0 关闭）与 `prune_low_score`（至少保留最高分 1 条）。D2 引用 4→1
- **V-02 首帧空态**：知识库页新增请求态骨架与「—」统计，空态只在请求完成且为空时出现；导航选中态去掉 150ms 渐变。E2E `test_kb_overview_render` 恢复通过
- 未动：V-05 侧栏顿挫、V-06 3D 构图、V-07 标题颜色；FR-013 / FR-039 仍待后续
- 测试：新增 `tests/test_v1203_audit_fixes.py` 14 条；全量 pytest **291 passed / 16 skipped**；`npm run build` 通过；E2E **16 passed / 29.39s**

## [v1.20.2] - 2026-11-04

### 变更

- 主题：乱码会话清洗脚本化 + 三条口径留痕
- 脚本：`python src/main.py cleanup-sessions [--apply]`（第七个 CLI 模式）；核心 `db.scan_garbled_sessions` / `db.cleanup_garbled_sessions` 复用 `get_conn` + `with conn:` 事务，库路径取 `cfg.db_path_abs` 不硬编码
- 匹配：SQL 先粗筛标题含半/全角问号，再用正则 `^[\s?？]+$` 全匹配——只命中「整体由问号/空白构成」的占位标题，「这是什么？？？」等正常问句与置顶前缀标题不动
- 处置：有问答记录 → 改「乱码输入测试（编码残留，原问题不可还原）」；无消息空壳 → 只列 `manual` + 提示人工确认，**不自动删**；`UPDATE session SET title=? WHERE id=? AND title=?` 精确更新，重复执行第二次报 0 条
- 口径留痕（已定，不再复议）：`list_docs` 每库 50 篇上限保持（超出显示「还有 N 篇未列出」，不做分页/搜索）；窄视口阈值保持 960px（1024px 平板横屏不收侧栏）；`uploads/` 不建（保持零引用）
- 测试：新增 `tests/test_session_cleanup.py` 4 条（dry-run 不写库 / apply 生效且幂等 / 空壳不删 / 非目标标题不受影响）；真实库 dry-run **0 条待处理**；全量 pytest **278 passed / 16 skipped**，本轮不涉前端未跑 build
- **v1.20.2 乱码会话清洗脚本化 ✅**（`????` 会话标题清洗固化为 CLI 第七模式 `cleanup-sessions`（默认 dry-run / `--apply` 才写 / 复用 `db.py` 连接与事务 / 路径取 `cfg.db_path_abs`），匹配只命中「整体由半/全角问号构成」的占位标题（正则 `^[\s?？]+$`），有消息改「乱码输入测试（编码残留，原问题不可还原）」、空壳只提示不删，`WHERE id=? AND title=?` 精确更新且重复执行 0 条；三条已定口径写入文档（`list_docs` 每库 50 篇上限保持 / 窄视口 960px 保持 / `uploads/` 不建）；新增 `tests/test_session_cleanup.py` 4 条，真实库 dry-run **0 条待处理**）

## [v1.20.1] - 2026-11-04

### 变更

- 主题：收尾项清理
- 数据：3 条标题为 `????` 的会话（owner=`boss` / user 14，各 1 条 `qa_record`，首条提问本身即乱码、无法还原）统一改标题「乱码输入测试（编码残留，原问题不可还原）」；按 id + 旧标题精确更新，仅动这 3 条
- 工具：新增 `list_docs`（按库分组列出收录文档 + 分块数；`visible` 权限过滤 + `kb_rows` 库范围过滤；空授权不回退全量防泄露），接入「知识库都收录了哪些文档？」推荐问题；`_TOOL_PATTERNS` / `select_tool_by_rule` / `TOOL_REGISTRY` / `TOOL_CATALOG` 同源；graph 按请求把注册表实例替换为受限实例；内置种子 `seed_version` 6→7 仅给「知识库问答」追加工具，不覆盖用户自选
- 依赖：`requirements.txt` 23 项由只写下界改为 `>=实测版本,<下一个大/小版本`；本地 23/23 满足 + `pip install --dry-run --no-deps -r` 解析通过，未改动现有环境
- 目录：全仓库与文档对 `uploads/` 均零引用（上传文件落 `data_dir`、附件用临时目录）——该待办作废，不新建目录
- 响应式：`<960px` 时侧栏由 CSS 强制 72px，但 Vue `collapsed` 未同步导致文字仍渲染被裁切；新增 `isNarrow` 监听 + `collapsed || isNarrow` 绑定，窄视口隐藏拖拽手柄与收起按钮并修正通知面板锚点
- 测试：新增 `tests/e2e/test_frontend_responsive.py` 2 条（900 宽 × 889/768 高：侧栏 72px / 文字隐藏 / 导航图标可点击 / 知识库·产物·智能体三页无横向溢出与卡片重叠）；更新 1 条源码级断言（类绑定新口径）；E2E **16/16 PASS**、全量 pytest **274 passed / 16 skipped**、`npm run build` 通过
- **v1.20.1 收尾项清理 ✅**（3 条 `????` 会话查实均为 boss 名下、各 1 条消息且原问题不可还原 → 统一改标题「乱码输入测试（编码残留，原问题不可还原）」不删空壳外的有效会话 / 推荐问题「知识库都收录了哪些文档？」新增真实 `list_docs` 工具（分组清单 + 权限与库范围过滤 + 意图规则 + 种子 v7）/ `requirements.txt` 23 个依赖改 `>=x,<y` 并 dry-run 验证 / `uploads/` 全仓零引用，确认上传落 `data_dir`，待办作废 / `<960px` 窄视口侧栏自动 72px 图标栏 + 知识库/产物/智能体三页无横向溢出与卡片重叠（E2E 新增 2 条）；E2E **16/16 PASS**、pytest **274 passed / 16 skipped**）

## [v1.20.0] - 2026-11-04

### 变更

- 主题：管理端 UI 可用性修复
- 侧栏（`MainLayout.vue`）：主导航 + 管理区导航收进 `.zk-nav-scroll`（自滚），`.zk-sess-area` 改 `flex:1 1 0` + `min-height:180px` 独立滚动，修复 50 条会话把会话区压到 56px、首条被裁切与右缘异常竖条；889/768/900 三高度 + 收起态 72px + 常规态 260px 均复验通过
- 知识库页（`KbOverviewView.vue`）：文档卡百分比改「切片占比 X%」（后端无索引进度字段，不做假进度）+ 进度条弱化；删除「100% 引用可溯源」硬编码指标；分块参数补「分块 600 / 重叠 100」标签与 tooltip；「上传文档」改为就地弹框（`el-upload` + `POST /api/docs`，默认库或选中库）；「新建知识库」降为次按钮
- 产物页（`ArtifactsView.vue`）：时间统一 `MM-DD HH:mm`（本地时区解析）；网格列宽下限 250→268px，1920 下由 6 列降 5 列，标题截断明显减少
- 工具箱页（`ToolboxView.vue`）：状态徽标 `flex-shrink:0`，技能标题完整可读
- 智能体页（`AgentsView.vue`）：白卡边界收敛到 `.agv-card-wrap`，操作按钮收进卡片底部操作区
- 办公室页（`TraeOfficeView.vue`）：`⚠ 注入故障` 改 `⚠ 模拟故障` 并降为次按钮
- 测试：新增 E2E `test_sidebar_session_area_scrollable_across_heights`；E2E **14/14 PASS**、全量 pytest **269 passed / 14 skipped**、`npm run build` 通过
- **v1.20.0 管理端 UI 可用性修复 ✅**（侧栏导航与会话区分层滚动（`.zk-nav-scroll` 导航自滚 + `.zk-sess-area` `flex:1 1 0` / `min-height:180px`，889/768/900 三高度与收起态 72px、常规态 260px 全覆盖）/ 文档卡百分比改「切片占比」并弱化进度条 / 删除「100% 引用可溯源」硬编码假指标 / 产物时间统一 `MM-DD HH:mm` 与网格列宽 268px / 技能卡徽标 `flex-shrink:0` / 知识库分块参数补「分块/重叠」标签与 tooltip / 上传文档就地弹框 / 智能体操作收进卡片底部 / 「新建知识库」降次按钮 / 「注入故障」改「模拟故障」降次按钮；新增侧栏三高度 E2E 回归，E2E **14/14 PASS**、pytest **269 passed / 14 skipped**）

## [v1.19.9] - 2026-11-03

### 变更

- **v1.19.9 P2 浏览器 E2E 补齐 ✅**（`tests/e2e/`：Playwright Python + pytest 真实 Chromium 13 条（设计令牌与登录页 / 欢迎态 / 知识库页 / 智能体页 / Onboarding / 侧栏收起与拖拽 / 3D 办公室与机柜卡 / 工具箱归位 / 员工端零 `/api/kbs` / 会话草稿 / 产物页签），`E2E_BASE_URL` 门控，E2E 单跑 **13/13 PASS**、全量 pytest **269 passed / 13 skipped**，零业务代码改动）

## [v1.19.8] - 2026-11-03

### 变更

- **v1.19.8 P1 自动化覆盖补齐 ✅**（v1.18.4 侧栏收起态源码级断言 / v1.19.0–1 时效检索参数与扩词排除提示 / v1.19.2 MCP 逐服务隔离 / v1.19.4 SSE `stage.detail` 与 `web_sources` / 改写提示词话题切换；新增 18 条全离线用例，pytest **269/269**）

## [v1.19.7] - 2026-11-03

### 变更

- **v1.19.7 测试覆盖补齐 ✅**（v1.19.x P0：管理员账号三端点权限/自锁/凭据一致、技能注册表内置保护与真实消费、MCP 计算器白名单；新增 13 条全离线用例，pytest **251/251**）

## [v1.19.6] - 2026-11-03

### 变更

- **v1.19.6 文档追补 + 临时脚本清理 ✅**（删除 `.patch10.py` / `.patch13.py`，补齐 v1.14–v1.19.4 文档，pytest **238/238**）

## [v1.19.5] - 2026-11-03

### 变更

- **v1.19.5 用量细分 + 连接测试判定修复 ✅**（`save_message_usage` 兼容 `input_tokens/output_tokens` 与 `prompt_tokens/completion_tokens` 两套键名，细分列不再恒 NULL；连接测试 token 预算可配置（默认/下限 512）；**空正文一律 502** 并回显 `finish_reason`；pytest **238/238**）

## [v1.19.0] - 日期未记录

### 变更

- 主题：Trae宝知识库办公室（项目内 3D 页）
- 新增 `frontend/src/views/TraeOfficeView.vue` + 路由 `/office` + 侧边栏「Trae办公室」入口
- 六宝小队围绕知识库业务：问答流水线可视化（派单→检索→生成→引用），机柜重标为 A1知识入库/A2向量检索/A3问答生成/B1会话管理/B2任务调度
- 真实数据联动：知识库实况卡实读 /api 计数；后端离线自动演示模式
- 工程：three + GLB 全部本地打包（574KB chunk / gzip 149KB），构建通过

## [v1.19.0–v1.19.4] - 日期未记录

### 变更

- **v1.19.0–v1.19.4 累积迭代 ✅**（3D Trae 办公室（`/trae-office`，机柜简介卡 + 模拟故障）/ 时效检索（`news` 主题 + 近 2 天窗 + 12 条）/ SSE MCP 计算器与时效召回强化（前瞻稿 `exclude_terms`）/ MCP 服务逐服务独立连接故障隔离 / 工具箱归位 + 会话草稿 + 产物页签等细节 / 思考过程阶段明细 + 用户权限管理 + 自定义技能注册），详见交接文档 §39）

## [v1.18.4] - 2026-10-26

### 变更

- **v1.18.4 侧栏收起死局修复 ✅**（收起态误隐藏展开按钮，改 `.zk-toggle` 白名单只隐藏通知/命令面板两钮）

## [v1.18.3] - 2026-10-26

### 变更

- **v1.18.3 会话管理收尾 ✅**（重命名 / 置顶 / 删除三端点 + 统一归属闸，补齐 v0.6.0 遗留 db 函数）

## [v1.18.2] - 2026-10-26

### 变更

- **v1.18.2 引用 UI 复刻 ✅**（按 REA 提取语义对齐引用块）

## [v1.18.1] - 2026-10-26

### 变更

- **v1.18.1 对话细节四件 ✅**（回答反馈 `POST /api/sessions/{id}/feedback`（👍/👎，按会话+问题定位）等，REA 对照审计）

## [v1.18.0] - 2026-10-26

### 变更

- **v1.18.0 FAQ 直答 + 对话 KB 选择收尾 ✅**（FAQ 优先 / 直答阈值 0.9 / 分数加权 1.2 + chat `kb_ids` 前端多选）

## [v1.17.0] - 2026-10-25

### 变更

- **v1.17.0 多知识库注册表 + KB 类型 ✅**（`/api/kbs` 增删改查（有文档拒删）+ 每库独立 Chroma collection + `document/faq` 类型 + 分块参数 + `doc_meta.kb_id` 归属）

## [v1.16.0] - 2026-10-25

### 变更

- **v1.16.0 知识库语义搜索 ✅**（`POST /api/knowledge/search` + `GET /api/knowledge/hint` + 独立搜索页；与问答链路检索分离）

## [v1.15.0] - 2026-10-25

### 变更

- **v1.15.0 UI 复刻二期 ✅**（知识库页 / 智能体页 / Onboarding 引导流）

## [v1.14.0] - 2026-10-25

### 变更

- **v1.14.0 全量对齐 WeKnora · UI 复刻一期 ✅**（设计令牌 + 登录页改版 + 对话欢迎态）

## [v1.13.0] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.13.0: 全量对齐 WeKnora·集成中心一期——MCP 服务注册中心 + 联网搜索提供商

## [v1.12.0] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.12.0: 复刻 WeKnora 五期——平台能力与对话闭环

## [v1.11.0] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.11.0: 复刻 WeKnora 四期——检索与入库增强

## [v1.10.0] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.10.0: 复刻 WeKnora 三期——对话体验增强

## [v1.9.9] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.9.9: 附件强制作答丢弃低分检索噪声

## [v1.9.8] - 2026-10-25

### 变更

- （仅提交记录，无详细说明）提交：v1.9.8: 无效 @ 引用显式 400 + 附件来源标注 + chatStream 错误回调

## [v1.9.7] - 2026-10-25

### 变更

- **v1.9.7 会话越权 + 归类校验修复 ✅**（其余模块写链路回归：`GET /api/sessions/{id}/history` 无归属校验，demo 可读 admin 历史；`POST /api/docs/move` 接受不存在 folder_id 留悬空数据。新增 `get_session_user`（越权 404、admin 全量）+ `folder_exists`（目标不存在 400）；补 5 条断言，pytest **158/158**；Tavily key 写入 `.env` 后联网实测 `route=web` / `tools` 均通过）

## [v1.9.6] - 日期未记录

### 变更

- **v1.9.6 检索召回宽度修正 + 统计口径对齐 ✅**（回归扫描发现两处真实缺陷：① `hybrid_retrieve` 在 RRF 融合后**固定截前 10**——正确切片在单通道排第 10、融合后排第 18，直接被挡在重排之外，导致「简历结构」只答 6/7 部分、对照题 `web` 回落失败；`hybrid_candidate_k` 8→16、范围 4–16→4–32，新增 `RERANK_CANDIDATE_FACTOR=2` 取 `候选×2` 进重排；② `get_doc_stats` 只读 `doc_meta` 漏统计 CLI 入库文档（2 篇/17 块 vs 4 篇/28 块），改以向量库 `list_sources` 为主表、`doc_meta` 仅补状态/文件夹，与 `/api/docs`、`/api/spaces` 同口径；实测结构题 0.9214 / 对照题 kb 0.9584 / 统计 4 篇 28 分块，pytest **158/158**）

## [v1.9.5] - 2026-10-25

### 变更

- **v1.9.5 Text2SQL 只读查询 + 按类型拆分块数 ✅**（§21.6 两条遗留项实测判定真实未实现 → 新增 `query_db` 只读 SQL 工具（四层安全闸：`mode=ro` / 语句白名单 / 13 表白名单 / 敏感列脱敏 + 自动 `LIMIT 100`）+ `get_doc_stats` 双计数桶（篇数 / 分块数）+ 意图正则补分块追问 + 有界多轮 ReAct（`max_rounds=3`，单轮做不了「查表清单 → 逐表计数」）+ 种子 `seed_version` 5→6；实测 7 例全部 `route=tools` 或受控拒绝，pytest **157/157**）

## [v1.9.4] - 2026-10-25

### 变更

- **v1.9.4 修复覆盖面专项验证 + 数据分析师真实取数 ✅**（20 个跨场景用例验证 v1.9.3 修复**覆盖全面**（5 种日期写法 / 汇率 / 天气 / 菜谱 / 概念 / 知识库命中 / 严格拒答 / 闲聊 / 员工 / 双城对比 / 纯计算）；查出唯一真缺陷——数据分析师推荐问题「统计知识库里各类文档的数量」无对应工具；新增 `get_doc_stats` 读 `doc_meta` 真实取数（文件夹 / 扩展名 / 索引状态三维 + `group_by` 参数 + 异常降级文本）；意图规则三分支（含多轮追问「按文件类型分别统计」）；种子 `seed_version` 4→5 只补预设有 tools 的智能体；`GET /api/tools` 与 `TOOL_CATALOG` 同源 + 双向断言防空壳；实测三条均 `route=tools` 输出真实表格（2 篇 / 17 分块）；pytest **144/144**）

## [v1.9.3] - 2026-10-24

### 变更

- **v1.9.3 联网召回质量升级 ✅**（日期正则补 `2026.10.24` / `2026/10/24` / `2026-10.24` / 年份粘连等混写形态，`202610.24日年` 也能规范成 `2026年10月24日`；Tavily 检索参数 `basic/5` → `advanced/8`——前者只召回赛程前瞻稿、比分不在结果集，后者摘要直接给出四场赛果；单条 content 截断 300 → 1000 字；摘要段标「【联网搜索摘要（多来源整合）】」并在提示词要求优先采信；`_WEB_SYSTEM` 与 `_REASONING_DIRECTIVE` 加固数据口径「比分/胜负/名次/金额只能照抄，资料未给一律写『资料未给出』」；同 thread 先快速后深度复测两轮均 `route=web` 且四队对手齐全；pytest 137/137）

## [v1.9.2] - 2026-10-24

### 变更

- **v1.9.2 口语日期检索规范化 + 默认链路联网 ✅**（`normalize_web_query()` 检索前把 `202610月24号` 规范成 `2026年10月24日`（越界值原样保留）；`agent=None` 非离线按 `hybrid` 处理（先库后网）、离线仍 `rag` 保演示与测试口径；问答页默认项文案改「默认 / 先库后网」；用户原句复测三链路全部 `route=web` 且均答出 BLG 0:1 MKOI；pytest 136/136）

## [v1.9.1] - 2026-10-24

### 变更

- **v1.9.1 知识库未命中自动联网 ✅**（种子 `seed_version` 3→4：快速问答 / 深度推理改 `hybrid` + `web_search=1`，知识库问答仍 `strict_kb`、数据分析师仍 `rag`；升级只覆盖行为列不覆盖用户改动；存量库幂等迁移；前端七态来源徽标；Tavily key 走环境变量，未配置如实提示；pytest 135/135）

## [v1.9] - 2026-10-24

### 变更

- **v1.9 知识库空间文档管理 + 检索参数面板 ✅**（`GET /api/spaces` 两空间真实统计（文档 / 内容块 / 内容节 / 最近索引）+ `GET|POST /api/spaces/{key}/docs` 空间内列表与上传（按空间自动授权）+ visibility POST/DELETE 移入移出 + `GET /api/docs/{source}/detail` 文档详情（分节标题 / 切片数 / 索引时间）+ `GET /api/docs/{source}/file` 原文下载（路径限定 `data_dir`）；空间 = 授权口径视图，物理同库、检索内核零改动；问答页检索参数面板（top_k / hybrid_candidate_k / 双拒答阈值 / 温度 / 检索模式）经 `dataclasses.replace` 生成请求级 Config 快照，`GET /api/retrieval/defaults` 与 Config 同源下发默认值与范围，非白名单键 / 越界值 400，localStorage 记忆 + 恢复默认；pytest **134/134**）

## [v1.8.5] - 2026-10-24

### 变更

- **v1.8.5 模型配置校验与生效来源 ✅**（写入侧 `_clean_text/_clean_base_url/_clean_api_key`：名称/模型名含 `?`（编码损坏特征）/ 控制字符 / 超长 400，URL 必须 http(s) 无空白，Key 内部空白 400（POST/PATCH 同口径）；新增 `GET /api/model-configs/effective` 返回 `{source: db/env/none/offline, config, env, warnings}` 与优先级链同口径；模型管理页「当前生效」条 + 表单预校验 + 后端 400 回显；对话页「默认（内置）」显示实际落点；pytest 129/129）

## [v1.8.4] - 2026-10-24

### 变更

- **v1.8.4 智能体配置联动校验 ✅**（`agent_type` 为唯一事实来源：`web/hybrid` 必须开 `web_search`——后端 POST/PATCH 合并现值 400 校验 + 图运行时归一化兼容旧脏数据 + 前端类型切换自动开启并锁定开关；pytest 128/128）

## [v1.8.3] - 2026-10-24

### 变更

- **v1.8.3 智能体行为差异化 ✅**（`strict_kb` 严格库模式（第 19 扩展列）+ 推理脚手架注入全部作答节点 + 兜底分支 reasoning 专用展开式提示词 + 内置 4 种子按行为重写（seed_version=3 只补行为列）+ 生成空响应重试护栏 + 默认模型切 deepseek-chat（K3 保留可选）；同题实测 121 / 1624 / 70 严格拒答 / 1903 字，pytest 126/126）

## [v1.8.2] - 2026-10-24

### 变更

- **v1.8.2 智能体企业级配置 ✅**（对齐 WeKnora 创建智能体三大分区 19 项配置全量落库且逐项被对话链路消费 + `GET /api/agents/catalog` 能力目录同源 + 工具箱技能组真实下发 + 非法工具/技能/MCP 400 校验 + 前端双栏配置对话框 + 浏览器全功能 E2E 修复 5 处缺陷，pytest 119/119）

## [v1.8.1] - 2026-10-24

### 变更

- **v1.8.1 用户实测反馈修复 ✅**（@ 限定低分强制作答 + 弹层向上展开 + /api/model-configs/test 真实连通性测试 + 侧栏拖拽调宽 200~420px 持久化，pytest 113/113）

## [v1.8] - 2026-10-24

### 变更

- **v1.8 对齐 WeKnora 二期 · 进行中**（Stage A 模型管理 ✅：model_config 表 + /api/model-configs CRUD + 对话按 model_id/默认行即时构建模型 + 模型管理页配置卡 + 问答页模型选择弹层，pytest 102/102；Stage B 自定义智能体 ✅：agent 表 + 内置 4 种子 + /api/agents CRUD（内置可编辑禁删）+ 对话 agent_id 注入人设/bindings 收窄检索 + 智能体页后端驱动 + 问答页智能体选择弹层，pytest 106/106；Stage C @知识库限定检索 ✅：@ 按钮/`@` 键弹层多选文档 + mention_sources 交集限定检索 + 发送即清空与「已限定」徽标，pytest 109/109；Stage D 对话附件 ✅：/api/chat/attachments 上传解析临时全文（内存态 1 小时过期）+ 编入编号资料引用标注附件名 + 检索未命中仍强制 kb 以附件作答 + 问答页附件 chips，pytest 113/113）

## [v1.7.1] - 2026-10-23

### 变更

- **Wiki 图谱建边修复（v1.7.1）**：图谱 0 边根因——`wiki/prompt.py` 让模型「猜测」可能存在的 Wiki 主题（如 [[检索策略]]）但未注入真实页面标题，模型编造的标题在 `generator.py` 建边匹配（`t in page_titles`）时全部丢弃；修复为 `build_wiki_messages` 注入【既有 Wiki 页面】标题列表（排除本页，generator 提前取页面表），system 守则改为「只允许从列表选择、确无相关可省略、严禁引用列表之外」；`WikiView.vue` 图谱区新增无边引导提示（页面间暂无 [[关联]]——重新生成自动建立连线）；pytest **100/100** 全绿（新增 test_prompt_injects_existing_titles）+ vue-tsc 0 错误 + 构建通过
- **v1.7.1 Wiki 图谱修复 ✅**（图谱 0 边根因：prompt 未注入真实页面标题致模型编造关联全部匹配失败；修复为注入标题列表 + 严禁列表外引用，pytest 100/100）

## [v1.7] - 2026-10-23

### 新增

- **全面对齐 WeKnora 第二期**（v1.7）：**四 Stage 并行深化**：① 问答体验——SSE 三通道 stage 事件（`event: stage`）驱动「改写/检索/生成」三步指示条 + 引用角标点击弹**切片原文浮层**（`chunk_index` 定位，旧索引降级提示）+ **重新生成**（前端 pop 最后一轮重发）+ 问题大纲锚点条；② 知识库管理——**文件夹树**（CRUD + 文档归类 move）+ **切片抽屉**（浏览 / 编辑内容触发重嵌入，`chunk` 表 SQLite 双写 + Chroma 同 `chroma_id` 覆盖）+ **重索引**（原路径优先回退 data_dir）+ **任务中心**（阶段时间线 stages JSON）；③ 平台能力——**长期记忆**（kb/casual 轮次后抽取 pending → 个人中心确认/忽略/编辑/删除 → confirmed 注入 prompt 条款「与资料冲突以资料为准」）+ **模型目录**（chat/embed/rerank + 检索参数只读，不回显密钥）+ **⌘K 命令面板**（全局导航/新建会话）；④ **Wiki**——LLM 按资料生成含 `[[页面标题]]` 互链的 Wiki 页（admin 触发异步任务，generating→ready/failed 轮询）+ **知识图谱**（wiki_edge 建边 + 自绘 SVG 力导向：斥力/弹簧/向心 200 步收敛，度数决定半径）；`api/chat.py` 三通道 stage + `document/indexer.py` `_with_chunk_index` + `guard/citation.py` chunk_index 透传 + `api/docs.py` 三路由组（docs/chunks/tasks/folders）+ `db.py` 五新表（doc_meta/chunk/folder/ingest_task/memory/wiki_page/wiki_edge）+ `agent/graph.py` memory_node + `api/memories.py`、`api/models.py`、`api/wiki.py` + `wiki/generator.py` + 前端 `ChatView.vue` / `DocsView.vue` / `FolderTree.vue` / `TasksView.vue` / `ProfileView.vue` / `ModelsView.vue` / `CommandPalette.vue` / `WikiView.vue` / `WikiGraph.vue`

### 变更

- **全面对齐 WeKnora 第二期（v1.7，四 Stage）**：
  - **Stage1 问答体验**：`api/chat.py` SSE 三通道（messages/values/updates）捕获节点生命周期，`_NODE_STAGES` 映射节点→阶段（rewrite→改写+检索、classify→检索、回答节点→生成），新增 `event: stage {stage,status}`；`document/indexer.py` `_with_chunk_index()` 注入 `chunk_index` 元数据 + 稳定 ID `f"{source}::{i}"`（重入库同 id 覆盖防漂移）；`guard/citation.py` citation_details 透传 chunk_index；新增 `GET /api/docs/chunk?source=&chunk_index=`（可见性闸 `_visible_source_or_404`）；前端 `ChatView.vue` 三步指示条（运行脉冲/完成打勾）+ 引用切片浮层（Teleport 380px）+ 重新生成 + 问题大纲锚点条
  - **Stage2 知识库管理**：`db.py` 新增 folder / doc_meta / chunk / ingest_task 四表及 CRUD（`replace_chunks` 整文档先删后插、`finish_task` stages 时间线 JSON）；`api/docs.py` 重写为三路由组（/api/docs + /api/chunks + /api/tasks）：文件夹 CRUD、文档归类 move、切片浏览（origin: sqlite|legacy）、切片编辑（内容未变跳过重嵌入；变更则 Chroma delete+add 同 chroma_id）、重索引（BackgroundTasks，原路径优先回退 data_dir）、任务列表（admin）；前端 `DocsView.vue` 重写（232px `FolderTree.vue` + 状态徽标 + 切片抽屉）+ 新增 `TasksView.vue`
  - **Stage3 平台能力**：`db.py` memory 表 + `agent/graph.py` memory_node（仅 kb/casual 且非离线，audit 后执行，失败仅 WARN）+ `qa/prompt.py` memories 注入（条款「与参考资料冲突时以资料为准」）；新增 `api/memories.py`（列表/确认/编辑/删除，user_id 归属隔离）+ `api/models.py`（模型目录只读，key_configured 布尔不回显明文）；前端 `ProfileView.vue` 长期记忆卡（四态 tab + 确认/忽略/编辑/删除）+ 新增 `ModelsView.vue` + `CommandPalette.vue`（Ctrl/⌘+K 全局唤起导航）
  - **Stage4 Wiki 与图谱**：`db.py` wiki_page（slug 唯一 / content_md / status / sources）/ wiki_edge（UNIQUE(src,dst)）+ 级联清理；`wiki/generator.py` collect_docs_text（每文档 4000 字/总量 8000 字封顶）→ LLM 生成 `[[页面标题]]` 互链 Markdown → parse_wiki_links 建边（排除自身与未匹配）；`api/wiki.py`（pages 列表/详情全员可读、generate/retry/delete admin、graph 端点）；前端 `WikiView.vue` 双栏（列表 + mini-Markdown 渲染 + [[]] 链接跳页 + generating 3s 轮询 + 生成对话框）+ `WikiGraph.vue` 自绘 SVG 力导向（斥力 + 弹簧 + 向心 200 步静态收敛，度数决定半径 8~18）
  - **测试**：pytest **99/99** 全绿（新增 TestStageAndChunk / TestKBManage / TestPlatform / TestWiki 共 9 条）+ vue-tsc 0 错误 + 构建通过 + 浏览器实测
- **v1.7 全面对齐 WeKnora 第二期 ✅**（四 Stage：问答 stage 指示条 + 引用切片浮层 + 重新生成 / 文件夹树 + 切片编辑重嵌入 + 任务中心 / 长期记忆 + 模型目录 + ⌘K 命令面板 / Wiki 生成 + 知识图谱，pytest 99/99）

## [v1.6] - 2026-10-23

### 新增

- **对齐 WeKnora 企业级形态**（v1.6）：应用壳改「**无顶栏纯侧栏 260px**」：品牌行（收起钮）+ 主导航 5 项 + admin 管理分组 + **侧栏会话区**（点击续聊 + `zhiku:sessions-updated` 事件刷新）+ 底部用户卡，可收起 72px、<960px 自适应；登录页改「**左右分栏 + 纯 CSS 品牌轮播**」（深绿渐变品牌区 4 帧 16s + 右表单原生校验）；**新增三页**——智能体（4 预设一键发起 `?agent=` 预填）/ 产物（问答引用知识产物自动聚合沉淀，citations 派生**不建新表** + 扩展名类型推断）/ 工具箱（工具注册表 + MCP 状态只读一览）；新建 **PageHeader 统一页头**（图标徽标 + 标题 + actions 插槽）覆盖 8 个存量页；圆角令牌三档 4/8/14；`MainLayout.vue` / `LoginView.vue` / `ChatView.vue` 重写 + `AgentsView` / `ArtifactsView` / `ToolboxView` 新增 + `components/PageHeader.vue` + `api/artifacts.py`、`api/tools.py` + `db.list_artifacts`（`_artifact_type` 推断）

### 变更

- **v1.6 对齐 WeKnora ✅**（纯侧栏应用壳 + 登录页轮播改版 + 智能体/产物/工具箱三新页 + PageHeader 统一页头 + /api/artifacts / /api/tools 两端点，pytest 90/90）

## [v1.5.2] - 2026-10-23

### 变更

- **来源卡聚合与正文加粗（v1.5.2）**：用户反馈来源卡不美观（同文件 4 片段各占一行、每行重复完整本地路径暴露盘符）+ 正文 `**加粗**` 星号原样显示——`ChatView.vue` 新增 `groupCites` 同文件聚合（眉题「引用来源 · N」+ 文件名 basename + 「N 处」翡翠徽标 + 节标题胶囊 chips，角标 `[n]` 锚点挂 chips 溯源不变），`renderAnswer` 渲染链升级 `esc → bold → citeify`（极简 `**text**` → `<strong>`，转义后执行无注入风险）
- **v1.5.2 来源卡聚合 ✅**（同文件片段合并单卡 + 仅显示文件名 + `**加粗**` 渲染）

## [v1.5.1] - 2026-10-23

### 变更

- **前端缓存策略根治（v1.5.1）**：v1.5 全量重建后 hash 变更，浏览器缓存旧 `index.html` 引用已删除 chunk → 脚本不挂载 →「登录点击无反应」（同类问题二次复发）；根因为静态托管未对 HTML 入口下发缓存控制头——`app.py` 新增 `cache_control` HTTP 中间件：`text/html` 响应（含 SPA 回退产物）→ `Cache-Control: no-cache`（每次协商校验，发新版立即生效），`/assets/*`（文件名含内容 hash）→ `public, max-age=31536000, immutable`（长缓存一年），API 不受影响；pytest **90/90** 全绿
- **v1.5.1 缓存策略根治 ✅**（`cache_control` 中间件：HTML `no-cache` / assets `immutable`，发新版免手动强刷）

## [v1.5] - 2026-10-23

### 新增

- **主界面全站重构**（v1.5）：9 页统一「暖白石灰 stone 底 `#FAFAF9` + 翡翠点缀 `#10B981` + 深林绿主按钮」设计语言（与登录页同源 `--zhiku-*` 令牌，设计稿驱动）：应用壳（56px 顶栏 + 216px 侧栏分组导航）、问答双态（欢迎态建议 chips / 对话态引用角标 + 来源卡 + 流式骨架）、会话列表（筛选段控 + 统计带）；**新增** 管理总览 / 知识库概览 / 个人中心 三页；管理端四页按真实接口改版；SPA history 路由刷新回退；`MainLayout.vue` + `styles/tokens.css` + 9 个视图 + `components/AppIcon.vue`（lucide 线稿内联图标）+ `app.py` 的 `SPAStaticFiles`

### 变更

- **主界面全站重构（v1.5）**：`docs/设计-design/主界面重构-design/` 10 页高保真驱动——`MainLayout.vue` 应用壳（56px 顶栏 + 216px 侧栏用户区 4 项/管理区 5 项）、`tokens.css` 升级 `--zhiku-*` 全语义令牌、问答页双态（欢迎 chips / 引用角标 + 来源卡 + 流式骨架，SSE 逻辑零改动）、会话列表筛选+统计带、管理端四页按真实接口改版；**新增** `/admin/dashboard` 管理总览、`/kb-overview` 知识库概览、`/profile` 个人中心三页；后端 `GET /api/sessions?limit=` + `SPAStaticFiles` history 回退（刷新不 404）；pytest **90/90** 全绿
- **v1.5 主界面重构 ✅**（设计稿驱动：10 页高保真 → Vue 落地，9 页改版 + 3 新页 + SPA 回退，pytest 90/90）

## [v1.3/v1.4] - 日期未记录

### 变更

- **v1.3/v1.4**（登录页极简重构 + 密码策略统一 / 知识库未命中兜底闲聊）

## [v1.2] - 2026-10-22

### 变更

- **Streamlit 表示层移除（v1.2）**：删除 `src/web/` 全目录 + `.streamlit/` + streamlit 依赖 + 6 个 web 测试文件（111 条用例）；**依赖内聚归一**——JWT 权威实现自 `web/auth_jwt.py` 上移至 `src/api/auth_jwt.py`（HS256 签发/校验不变），`stream_answer` 双通道流式辅助自 `web/bootstrap.py` 内聚进 `src/api/chat.py`（纯 LangGraph 实现，零框架依赖）；回归 pytest **86/86** 全绿；**主入口唯一为 FastAPI :8000**
- **v1.2 Streamlit 移除 ✅**（`src/web/` 删除 + 依赖内聚归一 + pytest 86/86 回归）

## [v1.1.1] - 2026-10-22

### 新增

- **Vue 登录页企业级改版**（v1.1.1）：左右分栏（左 44% 品牌区：深色渐变 + 知识图谱 SVG + slogan + 三条能力点 / 右表单区 360px 居中）；**整页 100dvh 视口锁定零滚动**；分段切换 + el-form rules 校验 + 注册密码强度条 + 记住用户名 + **第三方登录占位**（企业微信/钉钉/GitHub）+ 登录 401 错误反馈补齐；EP 主色全局对齐翡翠绿；`frontend/src/views/LoginView.vue` + `styles/tokens.css` 的 `--el-color-primary` 色阶

### 变更

- **Vue 登录页企业级改版（v1.1.1）**：左右分栏（左 44% 品牌区：渐变 + 知识图谱 SVG + slogan「让每一次提问都有出处」+ 三条能力点；右 360px 表单区 `margin:auto` 弹性居中）+ **视口锁定**（`100dvh` + `overflow:hidden`，零滚动条）+ 完整功能（声明式校验 / 密码强度三档 / 记住用户名 / 401 错误反馈 / focus-visible / <880px 响应式）+ 第三方登录占位（企业微信/钉钉/GitHub）+ Element Plus 主色阶对齐翡翠绿
- **v1.1.1 收尾迭代 ✅**（Vue 登录页左右分栏改版 + EP 主色对齐翡翠绿 + Streamlit 弃用口径记录）

## [v1.1] - 2026-10-22

### 新增

- **前后端分离演进**（v1.1 规划）：业务内核原样复用，表示层演进为「FastAPI 网关 + Vue 3 SPA」：REST + SSE 流式问答 / JWT `Authorization` 头鉴权中间件 / 双形态令牌互认；`src/api/`（FastAPI）+ `frontend/`（Vue 3）——**见《前后端分离演进方案-architecture-evolution.md》**

### 变更

- **前后端分离（v1.1，阶段 1 + 2）**：`src/api/` FastAPI 网关 + `frontend/` **Vue 3 SPA** 落地——
  - **后端**：`/api/auth`（JWT 签发，双形态令牌互认）/ `/api/chat`（**SSE 流式** `event: token`/`final`）/ `/api/sessions` / `/api/docs` / `/api/admin/*`；`get_current_user`（Bearer 鉴权中间件）+ `require_admin`（RBAC 403）；
  - **前端**：登录/注册、问答（SSE 流式 `ReadableStream` + 引用角标/来源卡）、会话列表、知识库概览、个人中心、管理端五页（总览/文档上传/用户/空间/日志；v1.5）；axios 拦截器 + 路由守卫；Vite 代理 /api→8000；
  - **验证**：pytest **197/197** 全绿（含 `tests/test_api.py` 10 条）+ Playwright 浏览器全链路（注册→SSE 问答→会话→admin 四页→文档上传入库→登出）
- **阶段 1 API 化 ✅**（`src/api/` FastAPI 网关：REST + SSE + JWT `Authorization` 头鉴权，pytest 197/197）
- **阶段 2 Vue 3 SPA ✅**（`frontend/`：登录/问答/会话/管理端四视图 + SSE 流式 + 路由守卫）
- **阶段 3 收尾 ✅**（静态托管 `frontend/dist` + 前后端联调验证打通）

## [v0.8.0] - 2026-10-22

### 新增

- **登录页单卡片 3D 翻转**（v0.8.0）：一张卡、正反两面（正面登录 / 背面注册），**取消 Tab 切换**；45:55 分栏 + **≥80px 安全边距**；沿 Y 轴 180° 翻转（`perspective: 1200px` / `backface-visibility: hidden` / 0.6s ease）；`pages/login.py` 的 `st.container(key=f"flip_card_{face}")` + `design.py` 的 `.st-key-flip_card_front/_back`
- **组件风格统一**（v0.8.0）：全站同一组件同一形态：输入框**外壳浅色化**（原自带黑底）+ 密码「眼睛」**内嵌透明** + **自定义复选框**（品牌绿填充 + 白勾）+ 表格**表头浅灰底加粗** + 操作列**绿色文字按钮** + 危险操作**红字**；`design.py` 的 `[data-testid="stTextInputRootElement"]` / `[data-testid="stCheckbox"]` / `.tbl-th` / `.act-link` / `[class*="_danger"]`
- **信息层级清晰**（v0.8.0）：问答主界面**顶部分层**（第一行面包屑 + 状态标签 / 第二行新建·清空次按钮）；空态**插画放大 + 主文案加粗**、4 个引导问题改 **2×2 浅灰圆角卡**（hover 变浅绿底）；输入框加高至 **48px**；侧边会话条目加**选中态**（左侧 3px 绿边 + 浅绿底）与 **hover 态**（浅灰底）；`pages/chat.py` + `design.py` 的 `.suggest-grid` / `.suggest-item` / `.st-key-sessitem_cur` / `[data-testid="stChatInput"] textarea`
- **胶囊式分段控件**（v0.8.0）：运行日志级别筛选由 `st.tabs` 改为**分段控件**：ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红（选中实心底白字）、未选中浅灰底；一个胶囊壳 + 若干药丸项；`design.py` 的 `.seg` / `.seg-item.on` + `[class*="st-key-seg_xxx_on"]`（**server 端 class 驱动**）
- **权限树层级缩进**（v0.8.0）：权限分配改**层级可视化**：父节点 `st.expander` 带展开/折叠箭头 + 文件夹图标 + 计数徽标；子节点**左缩进 26px + 导引竖线 + 横向连接短线**；`pages/admin/users.py` + `design.py` 的 `.tree-group` / `.tree-leaf`
- **空间卡「当前」角标**（v0.8.0）：当前空间卡 = **绿边框 + 浅绿底色** + 右上角**「当前」绿色角标**（与左上对勾并存）；普通卡白卡 + 浅阴影、hover 上浮 + 边框变绿；新建空间卡与实体卡同尺寸；`pages/admin/spaces.py` + `design.py` 的 `.sp-flag` / `.sp-check`
- **文件类型标签**（v0.8.0）：文档列表「类型」列改**不同底色的圆角标签**（MD 蓝 / TXT 灰 / PDF 红 / DOCX 蓝 / WEB 绿 / 其它灰）；`design.file_tag(ext)` + `.ftag-*`
- **文字可读性治理**（v0.8.0）：确立**四级文字体系**（`.t-l1` ~ `.t-l4`）+ **可点击文字**（`.t-link` 品牌色 + 下划线）；**承载信息的辅助文案统一收敛到次级灰 `--text2`**，不再用过浅的 `--text3`；`design.py` + `tests/test_web_v080.py::test_aux_text_not_too_light`（回归守护）
- **JWT 无状态登录态**（v0.8.0）：登录/注册成功签发 **HS256 JWT**（24h 过期），令牌存 `session_state["jwt_token"]`；页面每次运行经 `verify_token` **无状态校验**还原登录态（过期/篡改自动登出）；无令牌时**回退**读 `session_state["user"]`（兼容旧路径与测试）；**新增模块 `src/web/auth_jwt.py`**（`create_token` / `verify_token` / `_secret`）+ `bootstrap.current_user()`

### 变更

- **Web 前端（v0.8.0 前端第三轮精修）**：在 v0.7.0「令牌统一 + 布局框架重建」的基础上，做**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化 + 文字可读性**——
  - **登录页单卡片 3D 翻转**：一张卡、正反两面（正面登录 / 背面注册），**取消 Tab 切换**；**45:55 分栏** + **≥80px 安全边距**（解决「注册表单更长时底部角色说明 / 用户协议被视口遮挡」）；沿 Y 轴 180° 翻转（`perspective: 1200px` / `backface-visibility: hidden` / 0.6s `cubic-bezier(0.4,0,0.2,1)`）；卡片内边距上下 40px / 左右 36px + `--shadow-2` 柔和投影
  - **组件风格统一**：输入框**外壳浅色化**（原自带黑底 `rgb(22,24,27)`，密码框「眼睛」周围是黑块）+ 密码眼睛**内嵌透明** + **自定义复选框**（品牌绿填充 + 白勾）+ 表格**表头浅灰底加粗** + **行 hover 浅灰底** + 操作列**绿色文字按钮** + 危险操作**红字**（通用态 `[class*="_danger"]`）
  - **信息层级清晰**：问答主界面**顶部分层**（第一行面包屑 + 状态标签 / 第二行新建·清空次按钮）；空态**插画放大 + 主文案加粗加大**、4 个引导问题改 **2×2 浅灰圆角卡**（hover 变浅绿底）；输入框**加高至 48px**；快捷键提示 12px 辅助灰；侧边会话区**搜索框加放大镜**、会话条目**选中态**（左侧 3px 绿边 + 浅绿底）与 **hover 态**（浅灰底）
  - **胶囊式分段控件**：运行日志级别筛选由 `st.tabs` 改为**分段控件**（ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红，未选中浅灰底）+ 一个胶囊壳；日志列表**行高 + 行底分隔线**、三列对齐、**ERROR 行浅红底**、分页**当前页绿底白字**
  - **权限树层级缩进**：父节点 `st.expander` 带**展开/折叠箭头 + 文件夹图标** + 计数徽标；子节点**左缩进 26px + 导引竖线 + 横向连接短线**
  - **知识库空间页**：当前空间卡 = **绿边框 + 浅绿底色 + 右上角「当前」绿色角标**（与左上对勾并存）；普通卡白卡 + 浅阴影、hover 上浮 + 边框变绿；新建空间卡与实体卡同尺寸
  - **文件类型标签**：文档「类型」列改**不同底色的圆角标签**（`design.file_tag`）
  - **文字可读性治理**：**四级文字体系** `.t-l1` ~ `.t-l4` + **可点击文字** `.t-link`；**承载信息的辅助文案统一收敛到次级灰 `--text2`**（不再用过浅的 `--text3`）——已由 `test_aux_text_not_too_light` 回归守护
  - **JWT 无状态登录态**（**新增 `src/web/auth_jwt.py`**）：登录/注册成功签发 **HS256 JWT**（24h 过期）存 `session_state["jwt_token"]`；`bootstrap.current_user()` **双路径**——JWT 优先（无效即自动登出）+ 无令牌时回退读 `session_state["user"]`
  - **历史遗留 `<script>` 死代码清理**（本轮**静默失效**的坑）：浏览器实测发现 v0.6.0/v0.7.0 期间写的 3 处 `<script>` **从来没执行过**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）——**「查看原文」→ ✅ 改真实 `<a href="?src=...">`**（原生导航，真能点了）；**侧栏折叠 → ✅ 改服务端输出 `<style>`**（240px → 1px，真生效了）；**快捷键 → ⏸️ 明确暂缓**（Streamlit 无键盘 API，不可能实现）——**能用原生 widget / 原生 `<a>` 就用，不能用的不装成可用功能**
  - **v0.7.0 基础仍全部保留**：**设计令牌统一**（`theme._STRUCT` + `design.py`，翡翠绿 `#10B981` 深浅共用、灰阶五色、圆角三级、阴影三级、四级字号、动效 150–200ms ease-out）+ **48px 全局顶部栏** + **240px 侧边栏 / 流体内容区** + **操作反馈 `feedback.py`**（Toast + 二次确认）+ **空状态插画** + **暗黑模式适配** + **【安全】注册安全修复**（注册页无角色自选）
  - 后端登录态已全量就绪（auth/build_graph(user)），Web 层 st.session_state 绑定；无密钥自动降级离线自检
- **测试**：pytest **187/187**（离线全绿）+ TC-001~078 全 PASS；v0.8.0 新增 `tests/test_web_v080.py` **23 条**（设计系统 v3 / 文字可读性 / 登录页 3D 翻转 / **历史遗留 `<script>` 死代码回归** / 问答页分层 / 布局不变项）+ `tests/test_web.py` **+4 条**（JWT 签发·过期·篡改·错密钥）
- **过程资产**：四轮检索调优留痕、双口径阈值定稿法、LangChain 1.x 迁移坑、LangGraph config 注入坑、MCP async-only 工具坑、PowerShell BOM 坑、langchain-chroma filter 参数坑、INSERT OR IGNORE 唯一索引坑、logging 模块级初始化不落文件坑、Streamlit AppTest 三坑（st.form 不可交互 / switch_page 未注册异常 / 相对路径解析）、Streamlit 前端双端布局与主题切换五坑（url_path 嵌套白屏 / page_link 签名与渲染结构 / CSS 位置选择器误伤嵌套 columns / 浅色主题原生组件残留 / 窄列图标撑破布局）、**Streamlit CSS 作用域三条纪律**（button 后代选择器 + 三态覆写 / 图标与文字 `* { color: inherit }` / 不得用 HTML 标签包裹组件）、**v0.7.0 新增三坑**（Streamlit 组件不可被 HTML 包裹 → 用 `st.container(key=...)` 拿 `.st-key-*` 钩子 / `stHeader` 遮挡自绘顶栏 → `pointer-events: none` + 压低 z-index / 表格列对齐必须表头与数据行同权重 `st.columns`）、**v0.8.0 新增四坑**（`st.markdown` 里的 `<script>` **不执行** → 交互必须原生 widget + 状态由 server 端 class 驱动 / 组件不可被 HTML 包裹 → 3D 翻转用 CSS 定位兄弟节点 / `st.container(key=)` 与 `st.button(key=)` 共用 key 命名空间 / 隐藏面 `visibility: hidden` 必须配 `pointer-events: none`）+ **v0.8.0 静默失效坑**（历史遗留的 `<script>` 可能一直失效——v0.6.0/v0.7.0 期间写的 3 处全是死代码，用户以为能用实际点了没反应且不报错）——均沉淀经验仓库
- 旧表示层（原文迁移）：**表示层（SSR 兼容形态）**：Streamlit（Web 前端，v0.8.0 前端第三轮精修：**登录页单卡片 3D 翻转** `flip_card_front/_back` + **组件风格统一**（输入框外壳浅色化 / 自定义复选框 / 绿色文字按钮 / 分段控件）+ **信息层级分层** + **文字可读性治理** + **JWT 无状态登录态** `auth_jwt.py`；沿用 v0.7.0 的 **设计令牌统一** `theme._STRUCT` + `design.py` + **48px 全局顶部栏** `nav.topbar()` + **240px 侧边栏 / 流体内容区** `nav.CONTENT_W` + **操作反馈** `feedback.py`；页面集合：问答端「登录 / 问答 / 会话列表」+ 管理端「文档管理 / 用户与权限 / 知识库空间 / 运行日志」，两端共用同一套侧边栏）

## [v0.7.0] - 2026-10-22

### 新增

- **设计令牌统一**（v0.7.0）：全站设计语言真正收敛到一处：色彩 / 圆角 / 阴影 / 字体字号 / 动效全部登记为令牌，页面只引用变量不写死值；`theme._STRUCT` 结构令牌表 + `design.py` 排版常量 / 翡翠绿 `#10B981` 主色 / 灰阶 `#F8FAFC`·`#F1F5F9`·`#CBD5E1`·`#64748B`·`#1E293B` / 圆角 8·6·4px / 三级阴影 / Inter 字体栈 / 150–200ms ease-out
- **48px 全局顶部栏**（v0.7.0）：新增贯穿全站顶部栏：Logo + 产品名 → 全局搜索 → 空间切换 / 主题切换 / 用户头像；**用户信息从侧边栏底部迁至顶部栏**；`nav.topbar()` / `st.container(key="topbar")` + CSS `position: fixed` 自绘
- **240px 侧边栏 + 流体内容区**（v0.7.0）：侧边栏收窄至 240px、选中态改「左侧 2px 绿条 + 浅绿背景」；内容区按页限宽（问答 900px / 管理 1200px），左右边距 24px；`nav.CONTENT_W` / `nav.CONTENT_W_CHAT` / `--content-w` 按页覆写 / 侧边栏可一键收起
- **左右分栏登录页**（v0.7.0）：左侧 40% 品牌价值区（渐变底 + 知识图谱 SVG + slogan + 三条能力点），右侧 60% 垂直居中放 360px 登录卡片；注册页**实时密码强度提示**（弱/中/强）+ **确认密码实时校验**；`pages/login.py` + `design.py` 的 `.login-side` / `.st-key-login_card` / `.pw-strength`
- **Toast 与二次确认**（v0.7.0）：操作成功/失败**右上角 Toast** 浮层；删除等**危险操作先弹确认框**（`st.dialog`）再执行；**新增模块 `src/web/feedback.py`**（`notify` / `render_toasts` / `request_confirm` / `consume_confirm`）
- **空状态插画**（v0.7.0）：空白页杜绝：SVG 线性插画 + 引导文案 + 操作按钮；`design.empty_art(kind)`（doc / chat / search）
- **暗黑模式适配**（v0.7.0）：深色主题令牌独立成表（底 `#0F172A` / 面板 `#1E293B`），与浅色**共用同一主色**——登录页与内页绿色无色差；`theme.THEMES["dark"]` / 顶栏主题切换钮

## [v0.6.0] - 2026-10-22

### 新增

- **统一设计系统**（v0.6.0）：全产品设计语言收敛到单一模块：令牌 / 组件 CSS / 通用 HTML 片段；`web/design.py` / 三级字体 / 8px 统一圆角 / 白卡片 + 轻阴影 / 24px-16px-40px 统一间距
- **统一导航**（v0.6.0）：问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组），删除活动栏；`web/nav.py` / 选中绿竖条 / 底部用户卡 / 原生 sidebar 可折叠
- **浅色默认主题**（v0.6.0）：默认浅色（底 `#F5F7FA` + 白卡片 + 品牌绿 `#00A16F`），深色降为可切换备选；登录页与主界面同源同步；`theme.DEFAULT_THEME = "light"` / session 级主题状态 / 原生 base 同步
- **注册安全修复**（v0.6.0）：【安全】注册页**移除角色自选**，新用户一律 employee，角色分配收归管理端；修掉「任何人可自助注册 admin 直通后台」的提权漏洞
- **会话管理**（v0.6.0）：会话重命名 / 删除（级联删问答记录）/ 置顶（排序置顶优先）+ 时间分组；`db.rename_session` / `delete_session` / `set_session_pinned`
- **引用来源与反馈**（v0.6.0）：每条 AI 回答带引用来源卡（文件名 + 片段摘要）+ 👍/👎 反馈 + 单轮导出 Markdown；`st.feedback` / `st.download_button` / 引用卡 `cite-card`
- **RBAC 三级页**（v0.6.0）：管理端「用户与权限」改三级结构：用户列表 / 角色列表 / 权限分配，可视化；给用户分配角色 / 给角色绑定文档权限

## [v0.5.2] - 2026-10-21

### 变更

- （交接文档 §7 有文件级明细）管理端四页（docs / users / spaces / logs）+ 深/浅主题 + 三栏外壳 + tests/test_web_admin.py 20 项离线测试。

## [v0.5.0] - 2026-10-21

### 变更

- （交接文档 §7.1 有文件级明细）Web 表示层落地：bootstrap / app / 登录 / 问答 / 文档管理 / 会话列表 + tests/test_web.py 9 项离线测试。

## [v0.4.7] - 2026-10-21

### 变更

- **配置 / 空间 / 日志（v0.4.7）**：参数三级优先级（CLI > JSON > 默认值）+ 密钥防注入；`--collection` 多空间隔离（删除/重建互不影响）；日志全链路可查可追踪——修复路由/降级日志只进控制台不落文件的缺口（`logs/run.log` 按模块过滤、时间线回放）

## [v0.4.6] - 2026-10-21

### 变更

- **认证与权限（v0.4.6）**：bcrypt 注册/登录（种子用户不可登录）；RBAC 矩阵（employee 越权管理被拦截、会话限本人）；文档可见性三通道过滤——授权文档正常回答带引用、未授权内容正确拒答且内容零泄露（pytest 全离线验证）

## [v0.4.5] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：feat: FR-024/025/026 工具调用 + MCP 集成 + 完整降级链路（v0.4.5）

## [v0.4.4] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：feat: FR-021/014/015 溯源审计落库 + 会话历史 + 查询改写（v0.4.4）

## [v0.4.3] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：﻿feat: FR-006/007/008 文档管理三件套——增量更新 / 按来源删除 / 来源列表

## [v0.4.2] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：﻿docs: 全量文档-版本一致性审计修复（6 处滞后项）

## [v0.4.1] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：﻿docs: 系统架构说明书扩版——v0.4.0 联动 + 论文级深度章节

## [v0.4.0] - 2026-10-20

### 变更

- （仅提交记录，无详细说明）提交：﻿v0.4.0：提前落地混合检索（FR-016）+ Cross-Encoder 重排（FR-017）+ 幻觉治理对比实验（FR-041）

## [v0.3.0] - 2026-10-19

### 变更

- （仅提交记录，无详细说明）提交：第三阶段：核心功能 16 项实现，真实链路评测 10/10（命中率 100% / 拒答 100%）

## [v0.2.1] - 2026-10-19

### 变更

- （仅提交记录，无详细说明）提交：设计文档链补全：SRS/功能规格/架构/HLD/LLD/数据库/接口/测试计划/用例，提纲v1.1

## [v0.2.0] - 2026-10-19

### 变更

- （仅提交记录，无详细说明）提交：第二阶段：代码框架+开题报告+提纲定稿

## [v0.1.1] - 2026-10-19

### 变更

- （仅提交记录，无详细说明）提交：补充 Git 工作流规范

## [v0.1.0] - 2026-10-19

### 变更

- （仅提交记录，无详细说明）提交：framework scaffolding: outline + design docs + functional list

## [附录：累计评测指标（截至 v0.8.0）] - 日期未记录

### 变更

- **功能**：42 项功能清单已实现 42 项（16 项高优先级核心 + 评测支撑件 + 混合检索/重排/幻觉实验 + 文档管理三件套 + 溯源审计落库/会话历史/查询改写 + 工具调用/MCP 集成/完整降级链路 + 用户认证/角色权限/文档可见性 + 配置管理/知识库空间/日志管理 + Web 前端问答/文档管理/引用跳转/会话列表 + 追问澄清（v1.21.0，FR-013） + 评测集管理界面化（v1.22.0，FR-039））
- **检索质量**：rerank 分数带正向 [0.9995, 0.9999] / 域外 [0.0005, 0.0009]，分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治；评测 10/10 全 PASS
- **幻觉治理**：对比实验 8 题——裸调编造率 25% vs RAG+拒答闸 0%（v1.4 起低分域外题走兜底闲聊：诚实声明未命中并标注「不来自知识库」，审计仍按未覆盖归档）
- **工具调用**：deepseek-chat 真实 bind_tools 双工具验证通过；MCP stdio 外部工具（公告查询）离线全链路验证；离线规则选工具降级保证自检可测
- **降级链路**：8 处故障点全覆盖（检索/分类/改写/工具执行/MCP/生成中断/rerank/密钥检查），全部 WARN 留痕不崩溃；两类拒答文案分离（未收录 vs 暂不可用）
- **会话与审计**：每轮问答（含拒答/闲聊/工具）自动落 SQLite——问题/回答/拒答标记/引用明细；`sessions` 模式可查会话列表与逐轮明细；多轮指代消解改写已接入编排图


## [附：README「快速开始」命令原文（迁移存档）] - 日期未记录

### 变更

- 说明：README 瘦身为「当前状态文档」后，原「三、快速开始」的完整命令注释**逐字存档于此**，避免细节丢失；日常最短路径见 README「快速开始」，权威说明见交接文档 §1 / §45 / §78。

```powershell
# 1. 文档入库（首次或 --rebuild 重建）
python src/main.py build --rebuild

# 2. 文档管理（增量更新 / 按来源删除 / 列表）
python src/main.py build --add
python src/main.py build --remove "产品发布说明.txt"
python src/main.py build --list-sources

# 3. 交互问答（流式输出，--thread-id 可跨进程恢复会话；每轮自动审计落库）
python src/main.py chat
python src/main.py chat --thread-id demo-session   # 复用会话 ID 续聊（多轮记忆恢复）
#    工具调用示例：问「现在几点了」「深圳天气怎么样」「帮我查员工李娜的电话」
#    MCP 外部工具接入（可选）：--config 指定 JSON 配置 {"mcp_command": "python mcp_demo_server.py"}

# 4. 会话历史查询（列表 / 单会话逐轮明细，含拒答标记与引用出处）
python src/main.py sessions
python src/main.py sessions --thread-id demo-session

# 4.1 乱码会话标题清洗（v1.20.2：问号占位标题，默认 dry-run 只打印候选）
python src/main.py cleanup-sessions            # dry-run：列出 id / owner / 旧标题 / 消息数 / 拟改标题
python src/main.py cleanup-sessions --apply    # 确认后写库（按 id + 旧标题精确更新，幂等）

# 4.5 用户与权限管理（v0.4.6：注册 / 列表 / 文档可见性授权）
python src/main.py user --register zhangsan            # 注册（getpass 两次确认，默认 employee）
python src/main.py user --register boss --role admin   # 注册管理员
python src/main.py user --list-users
python src/main.py user --grant 员工手册.md --role employee   # 授权文档对 employee 可见
python src/main.py user --revoke 员工手册.md --role employee  # 收回可见性
#    登录态注入：chat/sessions/build 加 --user 用户名（getpass 输密码），会话归属 + 检索按可见性过滤
#    知识库空间（v0.4.7）：build/chat/eval 加 --collection 空间名（默认 kb_collection，数据完全隔离）

# 5. 评测跑分（在线混合检索 / --offline 离线自检）
python src/main.py eval

# 6. 幻觉治理对比实验（无 RAG 裸调 vs RAG+拒答闸，LLM 裁判）
python src/main.py experiment

# 7. 全量离线测试（无外部 API 依赖）
python -m pytest tests/ -v

# 8. 前后端分离（v1.1——见《前后端分离演进方案-architecture-evolution.md》；v1.2 起唯一 Web 形态）
# 8a. 后端 API 服务（FastAPI 网关）
uvicorn src.api.app:app --port 8000
#     （可选）计算器 MCP：python mcp_calc_server.py  # SSE :8327，数据分析师智能体已装载
#     /api/health 健康检查；/docs 自动 OpenAPI 文档；无密钥自动降级离线
# 8b. 前端 Vue SPA
cd frontend && npm install && npm run dev      # 开发：http://localhost:5173（/api 代理到 8000）
cd frontend && npm run build                   # 生产：构建到 frontend/dist，由 FastAPI 静态托管
#     JWT 权威实现：src/api/auth_jwt.py（v1.2 归一，Streamlit 端已移除）

# 8c. 本地一键启动（v1.35.0 起，替代原 Docker Compose）
#     前置：Python 3.11+ / Node 18+；根目录 .env 或系统环境变量提供 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1          # 构建 dist + 起后端 :8000（同源托管前端与 /api）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Port 8010   # 端口可配置
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -SkipBuild    # 跳过前端构建（dist 已就绪）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Logs         # 查看后端日志（logs/local-server.out.log / .err.log）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Stop         # 停止服务并释放端口
#     启动后：前端 http://127.0.0.1:8000；健康检查 GET /api/health；PID 与日志落 logs/local-server.*
#     无容器隔离：单进程 uvicorn 同时提供 SPA 静态资源（history 回退）与 API/SSE

# 8d. 启动期配置校验（v1.28.0）
#     在线模式缺密钥 / 参数非法 → 启动即失败并给出具体字段（FR-050）
#     例：python src/main.py build  → [启动检查] 缺少 DEEPSEEK_API_KEY ...
#         uvicorn 启动同样在 lifespan 阶段抛 ConfigError，不会带病运行
#         （校验的是「在线配置」本身，不会因为 get_cfg() 自动降级离线而漏检）
#     仅显式 KB_ALLOW_OFFLINE=1 才允许无密钥启动（pytest / 纯离线演示）

# 8e. 观测：全链路分段计时（v1.28.0，FR-049）
#     七段：rewrite / expand / retrieve / fuse / rerank / answerability / generate
#     结构化日志落 logs/timing.jsonl（一行一请求，含 request_id）
#     admin 接口按请求查询：
#       GET /api/timings?limit=50               最近 N 条原始记录
#       GET /api/timings/stats?limit=500        按段聚合 p50/p95/max/mean
#       GET /api/timings/{request_id}           按请求号精确取一条
#     关闭开关：config.timing_enabled=false（埋点变空操作，行为零差异）
#
# 8e-1. 用户视角三段口径（v1.28.1，FR-053）
#     TTFT      : 请求 → 首个 token          （用户在等白屏）
#     stream    : 首 token → 末 token        （用户边看边出）
#     tail      : 末 token → final           （答案已完整，用户在等「结束」）
#     post_final: final → SSE 结束           （用量落库 / 标题 / 追问 / 记忆抽取）
#     total_ms  : 请求 → 图执行结束，【含拖尾】，与用户体感不等价，仅内部对照
#     读取：GET /api/timings/stats → _user（三段 p50/p95/max）+ _phases（流尾各阶段）
#     备注：v1.28.1 起记忆抽取延后到 final 之后，拖尾 p50 1111ms → 35ms

# 8f-1. 联网兜底总开关（v1.37.0）
#     默认（不设变量）= True：知识库低分且未命中 V-01 内部问题 / strict_kb 时自动转联网（v1.36.0 行为）
#     关闭：WEB_FALLBACK_ENABLED=0（或 false / no / off）
#       → 不进 web 分支、不调用 web_search；继续按 V-01 拒答 / 检索恒空拒答 / clarify / 查询改写 / fallback 顺序落点
#       → 代价：H3 类「库内无具体答案」题由 web 变 refuse；公共常识/时效题由 web 变 fallback（零引用 + 「不来自企业知识库」声明）
#     不受影响：显式「联网」智能体（agent_type=web）、kb_enabled=False 分支、离线模式（本就不装载 web_search）；V-01 两态均优先拒答
#     适用：企业内网 / 离线交付 / 禁止问题外发第三方搜索的部署

# 8f. CI（v1.28.0）
#     GitHub Actions：.github/workflows/ci.yml（backend pytest + frontend npm build）
#     本地等价模拟：powershell -ExecutionPolicy Bypass -File scripts/ci.ps1
```
