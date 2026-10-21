# TodoList - 企业知识库 Agent

> 创建日期：2026-10-19
> 最后更新：2026-10-21（v0.5.2 前端双端拆分：管理端四节 + 活动栏 + 深浅双主题）
> 当前状态：第一阶段全部完成 ✅；第三阶段核心 + 检索质量升级完成 ✅；第四阶段功能开发全部完成 ✅（前端 UI 拍板落地 + 双端拆分完成，40/42 项已实现）

---

## 第一阶段：选题与框架搭建（10.19 – 10.26）✅ 已全部完成

- [x] 步骤一：确定论文题目——「基于大语言模型的企业知识库智能问答系统设计与实现」
- [x] 步骤二：搭建项目目录骨架 + Git 仓库（Gitee 独立维护）
- [x] 步骤三：撰写三层提纲初稿（七章三层）
- [x] 步骤四：撰写设计文档（9 份说明书 + 功能清单，文档驱动开发链完整）
- [x] 步骤五：撰写长期计划 + 毕设周期 + 开题报告
- [x] 步骤六：提交选题确认（学校系统，2026-10-19 通过）

## 第三阶段：核心功能实现（提前完成，v0.3.0 + v0.4.0）✅

- [x] 高优先级 16 项功能（FR-001~005 / 009~012 / 018~020 / 022~023 / 034 / 038）
- [x] 检索质量升级提前冲刺：FR-016 混合检索 / FR-017 Cross-Encoder 重排 / FR-041 幻觉对比实验
- [x] 系统架构说明书扩版（运行时/安全/非功能映射，v0.4.1）
- [ ] 论文初稿（**等学校模板，用户后续提供后再启动**；素材已备齐：调优留痕 / 分隔带对比 / 幻觉实验）

## 第四阶段：剩余功能开发（进行中 🔄）

> 按 LLD 既有设计实现，文档驱动；前端开工前必须先确认 UI 方案

- [x] FR-006/007/008 文档管理三件套（增量更新 / 删除 / 列表）（v0.4.3：pytest 16/16 + CLI 实跑验证）
- [x] FR-021 溯源审计落库 + FR-014 会话历史 + FR-015 查询改写（指代消解）（v0.4.4：pytest 22/22 + CLI 实跑验证；audit_node 公共汇聚 + sessions 模式 + rewrite_node）
- [x] FR-024/025/026 工具调用 + MCP 集成 + 完整降级链路（v0.4.5：pytest 42/42 + 在线 deepseek 真实工具选择 + MCP stdio 离线全链路 + 8 处降级逐一验证；mcp_demo_server.py + tools_node + stream_answer_safe）
- [x] FR-027/028/029 认证 + RBAC + 文档可见性（v0.4.6：pytest 66/66 + 离线全矩阵验证；auth.py + user 模式 + --user 登录态注入 + 检索三通道过滤）
- [x] FR-035/036/037 配置管理 / 知识库空间 / 日志管理（v0.4.7 收口：pytest 76/76；--collection 参数 + 优先级 CLI>JSON>默认值 + logger 补挂修复路由日志不落文件缺口）
- [x] **【卡点已解除】前端 UI 方案——以 Trae 风格（智能绿 + 深色画布 + 等宽字体）出高保真 Demo，用户拍板定稿**（前端 UI 方案-demo-trae.html 归档）
- [x] FR-030/031/032/033 Web 前端四页（v0.5.0：登录注册 / 问答流式+引用跳转 / 文档管理 / 会话列表续聊；Streamlit + st.navigation 角色路由 + Trae 主题，pytest 85/85 + 浏览器实跑验证）
- [x] **v0.5.2 双端拆分**：管理端四节补齐（文档管理 / 用户与权限 / 知识库空间 / 运行日志）+ 活动栏（问答 ⇄ 管理端）+ 深浅双主题 + 三栏外壳（rail | side | main）；pytest 105/85（新增 20 项）+ Playwright 逐页浏览器验证

---

## 进度追踪

| 里程碑 | 状态 | 完成时间 | 版本 |
|--------|------|---------|------|
| 第一阶段 选题与框架 | ✅ | 10-19 | v0.1.x |
| 第二阶段 设计文档链 | ✅ | 10-19 | v0.2.x |
| 第三阶段 核心 16 项 | ✅ | 10-19 | v0.3.0 |
| 检索升级+幻觉实验（提前） | ✅ | 10-20 | v0.4.0 |
| 架构文档扩版+全量审计 | ✅ | 10-20 | v0.4.1 |
| 审计落库+会话历史+查询改写 | ✅ | 10-20 | v0.4.4 |
| 工具调用+MCP+完整降级链路 | ✅ | 10-20 | v0.4.5 |
| 认证+RBAC+文档可见性 | ✅ | 10-21 | v0.4.6 |
| 配置管理+知识库空间+日志管理 | ✅ | 10-21 | v0.4.7 |
| Web 前端（FR-030~033，UI 拍板后） | ✅ | 10-21 | v0.5.0 |
| Web 前端双端拆分（管理端四节 + 活动栏 + 双主题） | ✅ | 10-21 | v0.5.2 |
| 论文初稿（等模板） | ⬜ | 12-25 截止 | - |

---

## 遇到的问题

| 问题 | 解决方案 | 状态 |
|------|---------|------|
| 域外底噪致拒答失效 | 块头前缀 + FAQ 化 + 阈值定稿（v0.3.0）；根治：混合检索 + Cross-Encoder（v0.4.0） | ✅ 已沉淀经验仓库 |
| LangGraph 节点 config 注入失效（audit_node TypeError） | 节点第二参数必须字面命名 `config` 且注解 `RunnableConfig`；避闭包遮蔽用预取变量而非改参数名 | ✅ 已沉淀经验仓库 |
| 文档滞后于代码（v0.4.0 架构/HLD/接口/测试计划/README 漏更新） | 2026-10-20 全量一致性审计并修复，此后每次优化必须联动更新文档 + README | ✅ 本轮修复 |
| MCP 工具 async-only 直接 invoke 抛 NotImplementedError | invoke_tool 统一驱动：asyncio.run(ainvoke) + content blocks 提取 text；另 MultiServerMCPClient 0.3.2 不再支持 async with | ✅ 已沉淀经验仓库 |
| PowerShell 5.1 配置文件 BOM 致 json.load 报错 | load_config 改用 utf-8-sig 读取（Set-Content -Encoding UTF8 必写 BOM） | ✅ 已沉淀经验仓库 |
| langchain-chroma 过滤参数名为 filter 而非 where | similarity_search_with_score 用 filter 传 Chroma where 语法（传 where 与底层冲突 multiple values） | ✅ 已沉淀经验仓库 |
| INSERT OR IGNORE 幂等失效 | OR IGNORE 依赖唯一约束——doc_visibility 加 (source, role) UNIQUE INDEX，否则重复映射堆积 rowcount 恒 1 | ✅ 已沉淀经验仓库 |
| logging 模块级初始化 + _configured 缓存 → agent 路由/降级日志只进控制台不落文件（FR-037 缺口） | get_logger 语义分离「首配」与「补挂」（baseFilename 幂等）+ _init_logs 名单对齐实际 8 个 logger 名 + 原生 getLogger 统一改 get_logger | ✅ 已沉淀经验仓库 |
| Streamlit `url_path` 不支持嵌套（`admin/docs` 抛 APIException + 整页白屏） | 改单段前缀 `admin_docs` / `admin_users` / `admin_spaces` / `admin_logs`（GitHub #8971） | ✅ 已沉淀经验仓库 |
| `st.page_link` 无 key 参数 + 渲染为 `<a>` 而非 `<button>` | 退化分支才用 key；CSS 用 `[data-testid="stIconMaterial"]` 命中图标，文字标签用 CSS 隐藏只留图标 | ✅ 已沉淀经验仓库 |
| CSS `:first-child` / `:nth-child` 误伤页面内嵌套 columns（主列被压成 44px） | 改用**标记类**定位（`.rail-brand` / `.sb-brand`），不用位置选择器 | ✅ 已沉淀经验仓库 |
| 浅色主题下原生组件残留深色（聊天输入框描边 / rail 图标撞色） | 同步 `st.context.theme`（base + primary + 背景色）+ 两层容器都覆写 + icon `color: inherit` | ✅ 已沉淀经验仓库 |

---

## 经验沉淀

- [x] RAG 检索调优 → `经验仓库/01-文档-docs/AI应用开发-ai-app-dev/RAG检索质量调优-rag-retrieval-tuning.md`（含 v0.4.0 战后记）
- [x] LangChain 1.x 迁移坑 → 同目录 `LangChain1x迁移坑-langchain-migration.md`
- [ ] 后续开发中新问题随时入仓库对应分类（经验仓库 = 项目模板库）
