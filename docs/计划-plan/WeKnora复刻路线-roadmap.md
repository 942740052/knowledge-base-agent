# WeKnora 复刻路线（REA 取证 + 差距分析 + 分批计划）

> 生成：2026-10-25（v1.10.0 开发前置调研）
> 取证对象：本机安装的 WeKnora 桌面版 v0.8.3（`C:\Users\ASUS\AppData\Local\Programs\WeKnora`）
> 取证方式：REA（Reverse Engineering Anything）MCP 工具 + 安装目录静态盘点
> 用途：指导本项目（毕业设计）按批次复刻 WeKnora 平台能力；本文是后续「对齐 WeKnora」迭代的对照基线

---

## 1 REA 取证结论

### 1.1 安装形态（`binary_session` + 目录盘点）

WeKnora 桌面版 0.8.3（Tencent WeKnora，Electron 打包）= 三层结构：

| 组件 | 路径 | 说明 |
|---|---|---|
| Electron 壳 | `WeKnora.exe`（246MB，Electron/Chromium） | 启动器；`resources/app.asar` 仅 9KB |
| Go 后端 | `resources/runtime/WeKnora-lite.exe`（264MB） | WeKnora Lite 单机后端（Gin 框架，`.env.lite` 暴露 `GIN_MODE`），SQLite 驱动 |
| Vue Web UI | `resources/runtime/web`（83 个 JS chunk，17.5MB 文本） | Vite 构建的 TDesign 风格 SPA |
| 配置 | `resources/runtime/config/*.yaml` | 智能体预设 / 内置智能体 / 提示词模板（13 个） |
| 迁移脚本 | `resources/runtime/migrations/sqlite/`（51 个 up.sql） | 完整数据模型演化史 |

### 1.2 REA 证据清单

| 证据 | 来源 | 结论 |
|---|---|---|
| `binary_session`（会话状态） | REA MCP | 服务器可用；Windows 主机，Ghidra/Hopper/Kuna 未配置（本任务无需） |
| `analyze_javascript_application`（web 目录全量） | REA MCP `ev_1897b0a8…` 与 CLI 首跑（300s/源时限中断，partial_observation） | 两轮超限；按补救建议改为**选定入口 chunk + 提高时限**的修正重试 |
| `analyze_javascript_application`（入口 chunk 修正重试） | REA CLI，Evidence `ev_38f572af…`（javascript-routes 视图） | ✅ 成功：入口 chunk（`main-TdD4J4GD.js` / `index-BmH7HPHU.js`）解析完成，产出 **23 条路由候选**（router-configuration 机制，带源码行列溯源）；其余 81 个 chunk 未选入（inventory 完整、关系范围受限，limitations 已声明） |
| `inspect_go_binary`（WeKnora-lite.exe） | REA MCP | 文件 264MB > 256MB 上限，显式拒绝（后端本为开源 Tencent/WeKnora，无需二进制分析） |
| 前端路由 + API 提取 | 静态字符串提取（main chunk 路由定义 + 全 chunk API 字面量） | 28 条路由、约 120 个 `/api/v1/*` 端点（§2）；与 REA 路由候选互相印证 |

> 口径：路由与 API 端点来自产物字面量（shipped-artifact 观察）；运行时行为未执行验证（REA 规范：静态观察不证明运行时执行）。

### 1.3 检索与运行配置（`config.yaml` + `.env.lite`）

- 检索：`embedding_top_k=30` / `vector_threshold=0.2` / `keyword_threshold=0.3` / `rerank_top_k=30` / `rerank_threshold=0.3`；`enable_rewrite` + `enable_query_expansion`；fallback `model`（模型兜底回答）
- 存储：SQLite + **FTS5 + sqlite-vec**（`RETRIEVE_DRIVER=sqlite`）——WeKnora Lite 版不用独立向量库
- 模型：Ollama 本地（`OLLAMA_BASE_URL`）或 OpenAI 兼容；`CONCURRENCY_POOL_SIZE=3`
- 可选能力开关：`NEO4J_ENABLE`（图谱）、`ENABLE_GRAPH_RAG`、`WEKNORA_SANDBOX_MODE`（代码沙箱）、Langfuse 可观测、Docreader gRPC（文档解析）+ VLM OCR（扫描件）

## 2 WeKnora 0.8.3 功能面全图

### 2.1 路由（28 条）

```
/login /register /join /onboarding/workspace
knowledge-bases(+ /:kbId + /creatChat)  knowledgeBase  knowledge-search
agents  chat/:chatid  creatChat  artifacts  automations/:automationId?
integrations  organizations  tenant
platform(/knowledge-bases /organizations /settings)
system(/admins /queues /settings)  settings  toolbox/:section?
```

### 2.2 API 端点分组（约 120 个，按前缀归并）

| 分组 | 端点（要点） | 本项目现状 |
|---|---|---|
| 认证 | auth（登录/注册/刷新/me/OIDC/**邀请注册**/auto-setup） | ✅ 基础版（bcrypt+JWT），无 OIDC/邀请 |
| 智能体 | agents（**placeholders / tools / type-presets**）、agent-chat、shared-agents | ✅ v1.8 对齐主体；**类型预设 / 共享未做** |
| 知识库 | knowledge-bases、knowledge（batch-delete/batch-reparse/folder/move/tags）、knowledge-chat、knowledge-search | ✅ v1.7/v1.9 对齐主体；批量重解析 / 自动标签未做 |
| 会话 | sessions（**batch**）、messages（**chat-history-stats / search**）、**session fork**（迁移 v18/19） | ✅ 基础版；**分叉 / 用量统计 / 内容搜索未做** |
| 工件 | artifacts | ✅ v1.6 对齐 |
| 自动化 | **automations**（定时任务 + 执行时长 + 绑定模型/助手，迁移 v45–50） | ❌ 未做 |
| 协作 | **agent_collaborations**（迁移 v41）、ChildAgentStream 前端 | ❌ 未做（子智能体编排） |
| 记忆 | memory（items/**consolidate/export/settings** + 向量检索 v16） | ✅ v1.7 确认流；巩固/导出/向量检索未做 |
| MCP | mcp-endpoints（+tools/oauth）、mcp-services、tool risk（v43） | ✅ v0.4.5 基础版；端点托管/OAuth 未做 |
| 模型 | models（**catalog/resolve、providers**）、model catalog config（v31）、principal model（v11） | ✅ v1.8 基础版 |
| 向导 | initialization（ollama 状态/模型下载、embedding/rerank/remote check） | ❌ 未做（安装向导形态，Web 部署本项目价值低） |
| 系统 | system（info/capabilities/**parser-engines**/sandbox-check）、admin（api-keys/queues/settings/promote/revoke） | 部分（v0.4.7 管理端）；队列运行时/API Key 托管未做 |
| 多租户 | tenants + kv 配置（assistant/chat-history/memory/parser/prompt/retrieval/storage）、organizations（join 等） | ❌ 单租户设计（RBAC 已够毕业设计口径） |
| 基础设施 | vector-stores、storage-backends（可插拔）、web-search-providers（+test）、sandbox-configs | ❌ 写死 Chroma/本地盘/Tavily |
| 渠道 | im-channels、embed-channels、wechat/qrcode、datasource（Notion/飞书/ima）、browser authorization | ❌ 未做 |
| 文档处理 | **chunker/preview**、image-pipelines、image-attrs、chunk_images/source_locators | ❌ 切分预览未做 |
| 杂项 | notifications、user/favorites、skills(+catalog)、me/env-vars | ❌ 未做 |

### 2.3 数据模型要点（51 个迁移）

核心表：tenants / models / knowledge_bases / knowledges / sessions / messages / **message_suggestion_sets**（推荐问题）/ chunks（parent_chunk_id 树 + chunk_type + content_hash）/ knowledge_tags（v3/v10）/ memory（v4/v15/v16）/ **task_queue + dead_letters**（v6）/ system_settings（v7）/ **processing_spans + pending_subtasks**（v8）/ **message_usage**（v12）/ **session_fork + fork_snapshot_lease**（v18/v19）/ knowledge_profiles（v21）/ **message_artifacts**（v23）/ message_context_checkpoint（v24）/ **tenant_skills + env_vars**（v28）/ **agent_prompts**（v37）/ **agent_collaborations**（v41）/ **agent_grants**（v44）/ **automations**（v45–50）。

### 2.4 智能体体系（配置取证）

- 双模式：`quick-answer`（直答）/ `smart-reasoning`（ReAct，max_iterations=50）
- **类型预设**（`agent_type_presets.yaml`）：rag-qa / wiki-qa / hybrid-rag-wiki / data-analysis / custom，每类绑定 `system_prompt_id + allowed_tools + kb_filter`（按知识库能力 vector/keyword/wiki/graph/faq 过滤可选库）
- 内置智能体（`builtin_agents.yaml`）：快速问答 / 智能推理 / 数据分析师（data_schema + data_analysis 工具）
- 检索参数全部智能体级可配（faq_priority / faq_score_boost / embedding_top_k / 双阈值 / query_expansion / rewrite / fallback_strategy）

## 3 差距分析结论与分批路线

### 3.1 口径

本项目是毕业设计（单租户企业知识库问答 + 论文交付），复刻以**答辩可演示 + 论文有话可写**为准绳：多租户 / IM 渠道 / 沙箱 / OIDC / 安装向导等运维形态能力**不纳入**；对话体验与 RAG 质量能力**优先**。

### 3.2 路线图

| 批次 | 主题 | 功能（对应 WeKnora 能力） | 状态 |
|---|---|---|---|
| v1.3–v1.8（已完成） | 对齐二期 | 模型管理 / 自定义智能体 / @知识库 / 附件 / 文件夹切片 / 任务中心 / Wiki 图谱 / 记忆确认流 | ✅ |
| v1.9（已完成） | 空间与参数 | 知识库空间 / 检索参数面板（对应 tenants kv retrieval-config） | ✅ |
| **v1.10** | **对话体验增强** | ① 会话标题自动生成（generate_session_title）② 消息用量统计（message_usage）③ 会话分叉（session_fork）④ 问答内容搜索（messages/search） | ✅ 2026-10-25 |
| **v1.11** | **检索与入库增强** | 切分预览（chunker/preview）/ 切片问题生成增强召回（generate_questions）/ 文档自动摘要与标签（summary_status + auto_tag）/ 智能体类型预设（type-presets；kb_filter 不适配单 collection 架构由 bindings 承担） | ✅ 2026-10-25 |
| **v1.12** | **平台能力与对话闭环** | 自动化任务（automations）/ 通知中心（notifications）/ 会话收藏（favorites）/ 追问推荐生成（message_suggestion_sets 精简为 SSE 瞬时事件）；~~队列运行时观测~~ 由 v1.7 任务中心 + 任务失败通知覆盖，缩减 | ✅ 2026-10-25 |
| **v1.13** | **全量对齐启动：集成中心一期**（用户指示放弃毕设口径、全量对齐 WeKnora） | **MCP 服务注册中心**（mcp-services：注册表 + 真实连接测试 + 工具发现 + 智能体引用制）/ **联网搜索提供商**（web-search-providers：多提供商 + 连通性测试 + 默认行优先级链） | ✅ 2026-10-25 |
| **v1.14** | **全量对齐：UI 复刻一期**（用户要求 UI 同样复刻） | **实机取证**（运行 WeKnora-lite.exe 逐页截图 + 运行时令牌提取：品牌绿 #07c05f 系）+ tokens.css 令牌 WeKnora 化 + 登录页全复刻 + 对话欢迎态对齐 | ✅ 2026-10-25 |
| **v1.15** | **全量对齐：UI 复刻二期** | 知识库页重构（大标题行/卡片网格/空态）+ 智能体页 WeKnora 化（过滤段/卡片网格）+ **Onboarding 引导流**（4 步白卡）；KB 类型与多区配置对话框 = v1.16 能力面 | ✅ 2026-10-25 |
| **v1.16** | **全量对齐：知识库语义搜索** | `knowledge-search` 路由缺口补齐：后端语义检索端点（复用检索内核 + FR-029 可见性）+ 前端独立搜索页（主导航入口/相似度徽章/全文折叠）| ✅ 2026-10-25 |
| **v1.17** | **全量对齐：多知识库 + KB 类型** | `knowledge_base` 注册表（独立 collection/类型/分块 + 默认种子零迁移）+ 检索多库融合（重排内核零改动）+ upload/chat/search/列表跨库接线 + KB 卡片行/新建对话框/上传库选择 | ✅ 2026-10-25 |
| **v1.18** | **全量对齐：FAQ 直答 + KB 选择收尾** | FAQ 优先三参数（faq_priority/direct_answer 0.9/boost 1.2，cosine 加权 + 直答跳拒答）+ 对话 @ 弹层 KB 多选（kb_ids 前端）；实测「FAQ 直答（0.9984 ≥ 0.90）」 | ✅ 2026-10-26 |
| **v1.18.1** | **全量对齐：对话细节四件（REA 审计）** | 敏感信息掩码（展示层打码）/ 消息操作条（复制·反馈·消息级分叉）/ qa_record.feedback + API / 工具调用独立阶段 | ✅ 2026-10-26 |
| v1.19+（可选） | 细节面深化 / 外部依赖项 | 引用 PDF 定位高亮（PdfSourceViewer）/ 深度思考折叠（deepThink）/ RAG 管线进度细化 / suggest 持久化 / 消息 artifacts 卡 / 数据源（需账号）/ IM 渠道 / 沙箱 / OIDC / 多租户 | ⬜ |
| v1.16（全量对齐） | 安全与企业身份 | 沙箱代码执行（sandbox-configs + me/env-vars）/ OIDC 登录 / 多租户与组织（tenants / organizations / 邀请注册）/ system admin 增强（api-keys / 队列运行时 / parser-engines / storage-engine） | ⬜ |
| v1.17（全量对齐） | 基础设施可插拔 | vector-stores / storage-backends 可插拔（Chroma 之外接 Milvus/pgvector 等）/ image-pipelines（VLM OCR）/ Langfuse 可观测 / 知识库能力面（capabilities + faq 类型）| ⬜ |
| 远期（可选） | 进阶 | 智能体协作 / 共享（collaborations + grants + shared-agents）/ 记忆巩固与向量检索 / 数据分析智能体强化（已有 Text2SQL 基础）/ Langfuse 可观测 | ⬜ |

### 3.3 v1.10 本批详细范围

见《详细设计说明书-lld.md》v1.10.0 节与《功能规格说明书》v1.10 节；REA 证据编号与端点对照在各功能条目标注。

---

## 4 复现取证的命令（留档）

```bash
# REA CLI 回退（MCP 30s 时限不够时）：前端应用图
npx -y rea-agents@6.8.0 analyze-javascript-application \
  "C:\Users\ASUS\AppData\Local\Programs\WeKnora\resources\runtime\web" --json

# 路由 / API 字面量提取（本报告 §2 数据来源）
grep -o 'path:"[^"]*"' web/assets/main-*.js
grep -oh '"/api/v1[a-zA-Z0-9/_${}.-]*"' web/assets/*.js
```
