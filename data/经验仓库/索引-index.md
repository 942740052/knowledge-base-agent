# 经验仓库索引

> 自动生成于：2026-10-21 22:34（2026-10-24 手动追加 8 篇；2026-10-25 追加 2 篇；2026-10-24 追加 1 篇；2026-10-25 手动追加 2 篇；2026-11-03 追加 3 篇；2026-11-03 追加 1 篇（P1 分层模板）；2026-11-03 追加 1 篇（浏览器 E2E 模板）；2026-11-04 追加 2 篇（flex 收缩分配 / UI 指标真实口径）；2026-11-04 追加 1 篇（列举型意图 + 请求级受限工具）；2026-11-04 追加 1 篇（一次性数据清洗固化为幂等 CLI）；2026-11-05 追加 1 篇（人工走查的机器代验证据链）；2026-11-05 追加 1 篇（阈值判定与片段过滤是两件事）；2026-11-06 追加 1 篇（条件触发式追问澄清 + 降级附注）；2026-11-06 追加 1 篇（指标口径分层 + 小样本对照 + 多信号拒答）；2026-11-06 追加 1 篇（RAG 链路分段计时 + 容器化）；2026-11-06 追加 1 篇（流式观测三段时间轴与 token 通道污染））
> 使用 .\05-工具-tools\重建索引-rebuild-index.ps1 更新
> ⚠️ 注意：重建索引脚本含失效的 E 盘路径，本机（D 盘）**勿运行**，请手动维护下方表格与统计

---

## 经验文档 (01-文档-docs)

### AI应用开发 (ai-app-dev)

| 文档 | 大小 | 修改时间 |
|------|------|----------|
| [流式观测三段时间轴与token通道污染-streaming-timing-segments-and-token-channel-pollution](./01-文档-docs/AI应用开发-ai-app-dev/流式观测三段时间轴与token通道污染-streaming-timing-segments-and-token-channel-pollution.md) | 6.0 KB | 2026-11-06 |
| [RAG链路分段计时与容器化-rag-observability-docker](./01-文档-docs/AI应用开发-ai-app-dev/RAG链路分段计时与容器化-rag-observability-docker.md) | 6.3 KB | 2026-11-06 |
| [LangChain1x迁移坑-langchain-migration](./01-文档-docs/AI应用开发-ai-app-dev/LangChain1x迁移坑-langchain-migration.md) | — | 2026-10-19 |
| [TypedDict状态在Agent编排里的陷阱getattr读dict会读到全默认值-langgraph-typeddict-state](./01-文档-docs/AI应用开发-ai-app-dev/TypedDict状态在Agent编排里的陷阱getattr读dict会读到全默认值-langgraph-typeddict-state.md) | 6.8 KB | 2026-10-22 |
| [LangGraph节点config注入坑-langgraph-config-injection](./01-文档-docs/AI应用开发-ai-app-dev/LangGraph节点config注入坑-langgraph-config-injection.md) | — | 2026-10-20 |
| [LangGraph流式输出与CLI自动化坑三则-langgraph-stream-cli-automation](./01-文档-docs/AI应用开发-ai-app-dev/LangGraph流式输出与CLI自动化坑三则-langgraph-stream-cli-automation.md) | — | 2026-10-20 |
| [LangGraph会话分叉图输入播种与E2E中文编码坑-langgraph-fork-seed-and-e2e-encoding](./01-文档-docs/AI应用开发-ai-app-dev/LangGraph会话分叉图输入播种与E2E中文编码坑-langgraph-fork-seed-and-e2e-encoding.md) | 4.1 KB | 2026-10-25 |
| [langchain-chroma预计算向量与真实库老schema坑-chroma-upsert-and-legacy-schema](./01-文档-docs/AI应用开发-ai-app-dev/langchain-chroma预计算向量与真实库老schema坑-chroma-upsert-and-legacy-schema.md) | 3.2 KB | 2026-10-25 |
| [ZCode-Bash工具heredoc截断坑与规避-heredoc-truncation](./01-文档-docs/AI应用开发-ai-app-dev/ZCode-Bash工具heredoc截断坑与规避-heredoc-truncation.md) | 2.6 KB | 2026-10-25 |
| [MCP工具调用三坑-mcp-adapters-pitfalls](./01-文档-docs/AI应用开发-ai-app-dev/MCP工具调用三坑-mcp-adapters-pitfalls.md) | — | 2026-10-20 |
| [RAG拒答与澄清分流判据设计-rag-refuse-clarify-routing](./01-文档-docs/AI应用开发-ai-app-dev/RAG拒答与澄清分流判据设计-rag-refuse-clarify-routing.md) | — | 2026-10-21 |
| [条件触发式追问澄清-多值冲突判据与降级附注-conditional-clarify-with-fallback-note](./01-文档-docs/AI应用开发-ai-app-dev/条件触发式追问澄清-多值冲突判据与降级附注-conditional-clarify-with-fallback-note.md) | 8.9 KB | 2026-11-06 |
| [RAG检索质量调优-rag-retrieval-tuning](./01-文档-docs/AI应用开发-ai-app-dev/RAG检索质量调优-rag-retrieval-tuning.md) | — | 2026-10-19 |
| [langchain-chroma过滤参数filter非where-langchain-chroma-filter-pitfall](./01-文档-docs/AI应用开发-ai-app-dev/langchain-chroma过滤参数filter非where-langchain-chroma-filter-pitfall.md) | 2.4 KB | 2026-10-21 03:48 |
| [深度研究多Agent编排项目框架搭建-deep-research-multi-agent-framework](./01-文档-docs/AI应用开发-ai-app-dev/深度研究多Agent编排项目框架搭建-deep-research-multi-agent-framework.md) | 60.2 KB | 2026-10-21 |
| [并发聚合的多源痕迹要两趟回填-asyncio-gather-ordering-pitfall](./01-文档-docs/AI应用开发-ai-app-dev/并发聚合的多源痕迹要两趟回填-asyncio-gather-ordering-pitfall.md) | 7.1 KB | 2026-10-22 |
| [Vue3-Vite前端工程五坑-vue3-vite-frontend-pitfalls](./01-文档-docs/AI应用开发-ai-app-dev/Vue3-Vite前端工程五坑-vue3-vite-frontend-pitfalls.md) | 9.1 KB | 2026-10-25 |
| [Text2SQL真实准确率5类失败模式-text2sql-ex-failure-modes](./01-文档-docs/AI应用开发-ai-app-dev/Text2SQL真实准确率5类失败模式-text2sql-ex-failure-modes.md) | 13.4 KB | 2026-10-25 |
| [智能体配置必须全链路有消费点-agent-config-runtime-consumption](./01-文档-docs/AI应用开发-ai-app-dev/智能体配置必须全链路有消费点-agent-config-runtime-consumption.md) | 6.5 KB | 2026-10-24 |
| [智能体差异化要落在行为列而不是名字-agent-behavior-differentiation](./01-文档-docs/AI应用开发-ai-app-dev/智能体差异化要落在行为列而不是名字-agent-behavior-differentiation.md) | 8.0 KB | 2026-10-24 |
| [Vue单文件组件不加scoped的代价与替代约束-vue-sfc-no-scoped](./01-文档-docs/AI应用开发-ai-app-dev/Vue单文件组件不加scoped的代价与替代约束-vue-sfc-no-scoped.md) | 3.0 KB | 2026-10-24 |
| [空间授权视图与请求级参数快照-space-view-and-per-request-config](./01-文档-docs/AI应用开发-ai-app-dev/空间授权视图与请求级参数快照-space-view-and-per-request-config.md) | 5.5 KB | 2026-10-24 |
| [知识库未命中不联网的三重口径-knowledge-miss-web-fallback](./01-文档-docs/AI应用开发-ai-app-dev/知识库未命中不联网的三重口径-knowledge-miss-web-fallback.md) | 5.2 KB | 2026-10-24 |
| [联网检索答查不到先查查询词-web-query-normalization](./01-文档-docs/AI应用开发-ai-app-dev/联网检索答查不到先查查询词-web-query-normalization.md) | 9.4 KB | 2026-10-24 |
| [Text2SQL安全闸与预校验四坑（含 v1.9.5 只读闸/有界多轮 ReAct 补充）-text2sql-guard-and-precheck-pitfalls](./01-文档-docs/AI应用开发-ai-app-dev/Text2SQL安全闸与预校验四坑-text2sql-guard-and-precheck-pitfalls.md) | 8.3 KB | 2026-10-25 |
| [FastAPI分层与测试隔离三坑-fastapi-layering-and-test-isolation](./01-文档-docs/AI应用开发-ai-app-dev/FastAPI分层与测试隔离三坑-fastapi-layering-and-test-isolation.md) | 6 KB | 2026-10-24 |
| [FastAPI兜底错误吞原因与500缺CORS头-fastapi-error-handler-cors](./01-文档-docs/AI应用开发-ai-app-dev/FastAPI兜底错误吞原因与500缺CORS头-fastapi-error-handler-cors.md) | 7.1 KB | 2026-10-25 |
| [推荐问题必须有对应工具-tool-catalog-coverage](./01-文档-docs/AI应用开发-ai-app-dev/推荐问题必须有对应工具-tool-catalog-coverage.md) | 7.6 KB | 2026-10-24 |
| [RAG召回候选截断与统计口径漂移-rerank-candidate-truncation-and-stats-drift](./01-文档-docs/AI应用开发-ai-app-dev/RAG召回候选截断与统计口径漂移-rerank-candidate-truncation-and-stats-drift.md) | 6.7 KB | 2026-10-25 |
| [明细接口归属校验与引用完整性-session-ownership-and-folder-fk](./01-文档-docs/AI应用开发-ai-app-dev/明细接口归属校验与引用完整性-session-ownership-and-folder-fk.md) | 5.6 KB | 2026-10-25 |
| [fire-and-forget异步体内throw无人接-fire-forget-async-error](./01-文档-docs/AI应用开发-ai-app-dev/fire-and-forget异步体内throw无人接-fire-forget-async-error.md) | 3.4 KB | 2026-10-25 |
| [浏览器E2E文件上传免选择器注入法-datatransfer-file-inject](./01-文档-docs/AI应用开发-ai-app-dev/浏览器E2E文件上传免选择器注入法-datatransfer-file-inject.md) | 2.8 KB | 2026-10-25 |
| [LLM用量键名与连接测试假通过-usage-alias-and-empty-reply-false-positive](./01-文档-docs/AI应用开发-ai-app-dev/LLM用量键名与连接测试假通过-usage-alias-and-empty-reply-false-positive.md) | 4.4 KB | 2026-11-03 |
| [flex长列表把兄弟区压扁与分层滚动-flex-shrink-basis-and-nested-scroll](./01-文档-docs/AI应用开发-ai-app-dev/flex长列表把兄弟区压扁与分层滚动-flex-shrink-basis-and-nested-scroll.md) | 4.6 KB | 2026-11-04 |
| [UI指标真实口径与网格断点验算-ui-metric-truthfulness-and-grid-breakpoints](./01-文档-docs/AI应用开发-ai-app-dev/UI指标真实口径与网格断点验算-ui-metric-truthfulness-and-grid-breakpoints.md) | 4.8 KB | 2026-11-04 |
| [列举型与统计型意图分工-按请求构造受限工具实例-list-vs-stats-intent-and-request-scoped-tools](./01-文档-docs/AI应用开发-ai-app-dev/列举型与统计型意图分工-按请求构造受限工具实例-list-vs-stats-intent-and-request-scoped-tools.md) | 6.0 KB | 2026-11-04 |
| [一次性数据清洗固化为幂等CLI脚本-dry-run-and-idempotent-cleanup-cli](./01-文档-docs/AI应用开发-ai-app-dev/一次性数据清洗固化为幂等CLI脚本-dry-run-and-idempotent-cleanup-cli.md) | 5.9 KB | 2026-11-04 |
| [阈值判定与片段过滤是两件事-引用噪声与联网引用分流-threshold-vs-chunk-filter-and-citation-kind](./01-文档-docs/AI应用开发-ai-app-dev/阈值判定与片段过滤是两件事-引用噪声与联网引用分流-threshold-vs-chunk-filter-and-citation-kind.md) | 4.6 KB | 2026-11-05 |
| [搜索源不可信-软404与过滤前重编号-web-source-filtering](./01-文档-docs/AI应用开发-ai-app-dev/搜索源不可信-软404与过滤前重编号-web-source-filtering.md) | 5.8 KB | 2026-11-05 |
| [结构化切分重建-表格碎片与父子块溯源-structured-split-and-parent-child](./01-文档-docs/AI应用开发-ai-app-dev/结构化切分重建-表格碎片与父子块溯源-structured-split-and-parent-child.md) | 5.8 KB | 2026-11-06 |
| [指标口径分层与小样本对照实验-metric-layering-and-ab-test](./01-文档-docs/AI应用开发-ai-app-dev/指标口径分层与小样本对照实验-metric-layering-and-ab-test.md) | 4.9 KB | 2026-11-06 |
| [证据可答性闸门-答案槽判据与延迟治理-answerability-gate](./01-文档-docs/AI应用开发-ai-app-dev/证据可答性闸门-答案槽判据与延迟治理-answerability-gate.md) | 7.2 KB | 2026-11-06 |

### AI大模型竞赛 (ai-model-competition)

| 文档 | 大小 | 修改时间 |
|------|------|----------|
| [AI大模型创新应用大赛项目经验-ai-model-competition-experience](./01-文档-docs/AI大模型竞赛-ai-model-competition/AI大模型创新应用大赛项目经验-ai-model-competition-experience.md) | 18.9 KB | 2026-08-22 22:43 |

### CodeReview (code-review)

*(暂无文档)*

### SOP工作流 (sop-workflow)

| 文档 | 大小 | 修改时间 |
|------|------|----------|
| [多Agent并行开发的越权与编排纪律-multi-agent-scope-discipline](./01-文档-docs/SOP工作流-sop-workflow/多Agent并行开发的越权与编排纪律-multi-agent-scope-discipline.md) | 11.0 KB | 2026-10-22 |
| [前端改造的验收顺序-code-build-gates-pytest-docs-git](./01-文档-docs/SOP工作流-sop-workflow/前端改造的验收顺序-code-build-gates-pytest-docs-git.md) | 3.4 KB | 2026-10-24 |
| [一次性补丁脚本清理与文档追补取证-patch-script-cleanup-and-doc-backfill](./01-文档-docs/SOP工作流-sop-workflow/一次性补丁脚本清理与文档追补取证-patch-script-cleanup-and-doc-backfill.md) | 4.0 KB | 2026-11-03 |
| [测试覆盖缺口分级与P0用例模板-test-coverage-gap-triage-and-p0-template](./01-文档-docs/SOP工作流-sop-workflow/测试覆盖缺口分级与P0用例模板-test-coverage-gap-triage-and-p0-template.md) | 4.8 KB | 2026-11-03 |
| [P1补测试的分层模板-源码断言mock外部层与SSE契约-p1-test-layering-template](./01-文档-docs/SOP工作流-sop-workflow/P1补测试的分层模板-源码断言mock外部层与SSE契约-p1-test-layering-template.md) | 6.0 KB | 2026-11-03 |
| [浏览器E2E分层与真实类名枚举模板-browser-e2e-layering-and-selector-enumeration](./01-文档-docs/SOP工作流-sop-workflow/浏览器E2E分层与真实类名枚举模板-browser-e2e-layering-and-selector-enumeration.md) | 6.3 KB | 2026-11-03 |
| [人工走查的机器代验-截图帧率与几何量证据链-manual-audit-machine-proxy](./01-文档-docs/SOP工作流-sop-workflow/人工走查的机器代验-截图帧率与几何量证据链-manual-audit-machine-proxy.md) | 7.1 KB | 2026-11-05 |

### 文本处理 (text-processing)

*(暂无文档)*

### 求职 (job-hunting)

| 文档 | 大小 | 修改时间 |
|------|------|----------|
| [国央企求职项目经验-state-owned-enterprise-job-hunting-experience](./01-文档-docs/求职-job-hunting/国央企求职项目经验-state-owned-enterprise-job-hunting-experience.md) | 11.9 KB | 2026-08-22 17:35 |
| [求职全流程指南-job-hunting-full-guide](./01-文档-docs/求职-job-hunting/求职全流程指南-job-hunting-full-guide.md) | 5.5 KB | 2026-08-22 17:24 |
| [简历写作规范-resume-writing-standard](./01-文档-docs/求职-job-hunting/简历写作规范-resume-writing-standard.md) | 5.9 KB | 2026-08-22 17:24 |
| [面试高频问题库-interview-qa-bank](./01-文档-docs/求职-job-hunting/面试高频问题库-interview-qa-bank.md) | 7.7 KB | 2026-08-22 17:24 |

### 通用开发 (task-dev)

| 文档 | 大小 | 修改时间 |
|------|------|----------|
| [Flash游戏复刻-资源考古与外围界面移植-flash-remake-archaeology](./01-文档-docs/通用开发-task-dev/Flash游戏复刻-资源考古与外围界面移植-flash-remake-archaeology.md) | 5.2 KB | 2026-10-05 13:59 |
| [RBAC的回落最小角色是fail-open认不出的角色必须没有任何权限-rbac-fail-closed](./01-文档-docs/通用开发-task-dev/RBAC的回落最小角色是fail-open认不出的角色必须没有任何权限-rbac-fail-closed.md) | 6.2 KB | 2026-10-22 |
| [端到端真机实测挖出五层连环缺陷-每层单测都绿-e2e-reveals-layered-defects](./01-文档-docs/通用开发-task-dev/端到端真机实测挖出五层连环缺陷-每层单测都绿-e2e-reveals-layered-defects.md) |
| [IDE自动删除未使用import导致编译找不到符号-ide-unused-import-deletion](./01-文档-docs/通用开发-task-dev/IDE自动删除未使用import导致编译找不到符号-ide-unused-import-deletion.md) | 4.2 KB | 2026-09-04 02:55 |
| [Obsidian-CLI连接测试与配置-obsidian-cli-connection-setup](./01-文档-docs/通用开发-task-dev/Obsidian-CLI连接测试与配置-obsidian-cli-connection-setup.md) | 2.6 KB | 2026-10-16 03:57 |
| [PowerShell5编码坑全集-ps5-encoding-pitfalls](./01-文档-docs/通用开发-task-dev/PowerShell5编码坑全集-ps5-encoding-pitfalls.md) | 3.5 KB | 2026-10-20 18:47 |
| [Python日志logging模块级初始化不落文件坑-logging-module-init-pitfall](./01-文档-docs/通用开发-task-dev/Python日志logging模块级初始化不落文件坑-logging-module-init-pitfall.md) | 6.0 KB | 2026-10-20 19:59 |
| [StreamlitAppTest单测三坑-streamlit-apptest-pitfalls](./01-文档-docs/通用开发-task-dev/StreamlitAppTest单测三坑-streamlit-apptest-pitfalls.md) | 4.6 KB | 2026-10-21 01:50 |
| [Streamlit前端双端布局与主题切换坑-streamlit-two-end-layout-theming](./01-文档-docs/通用开发-task-dev/Streamlit前端双端布局与主题切换坑-streamlit-two-end-layout-theming.md) | 14.3 KB | 2026-10-21 22:02 |
| [Streamlit前端精修十一坑-设计令牌与自绘布局-streamlit-frontend-refinement-pitfalls](./01-文档-docs/通用开发-task-dev/Streamlit前端精修十一坑-设计令牌与自绘布局-streamlit-frontend-refinement-pitfalls.md) | 11.1 KB | 2026-10-22 03:30 |
| [Streamlit交互与状态驱动五坑-脚本不执行与3D翻转-streamlit-interaction-state-pitfalls](./01-文档-docs/通用开发-task-dev/Streamlit交互与状态驱动五坑-脚本不执行与3D翻转-streamlit-interaction-state-pitfalls.md) | 8.6 KB | 2026-10-22 21:05 |
| [Streamlit企业级UI改造七坑-浅色主题与统一导航-streamlit-enterprise-ui-light-theme](./01-文档-docs/通用开发-task-dev/Streamlit企业级UI改造七坑-浅色主题与统一导航-streamlit-enterprise-ui-light-theme.md) | 14.1 KB | 2026-10-22 00:35 |
| [Trae自定义智能体创建-trae-custom-agent-setup](./01-文档-docs/通用开发-task-dev/Trae自定义智能体创建-trae-custom-agent-setup.md) | 4.1 KB | 2026-10-16 04:06 |
| [已推送的tag不要force-move用新版本号承载修正-git-tag-immutability](./01-文档-docs/通用开发-task-dev/已推送的tag不要force-move用新版本号承载修正-git-tag-immutability.md) | 5.4 KB | 2026-10-22 |
| [登录态平台数据接入与内置浏览器选型-logged-in-session-data-access-and-browser-policy](./01-文档-docs/通用开发-task-dev/登录态平台数据接入与内置浏览器选型-logged-in-session-data-access-and-browser-policy.md) | 7.0 KB | 2026-10-17 02:34 |
| [管理后台重构方法论-admin-refactor-playbook](./01-文档-docs/通用开发-task-dev/管理后台重构方法论-admin-refactor-playbook.md) | 5.8 KB | 2026-09-11 02:23 |
| [SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引-insert-or-ignore-unique-index](./01-文档-docs/通用开发-task-dev/SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引-insert-or-ignore-unique-index.md) | 2.4 KB | 2026-10-21 03:48 |
| [Windows下pip安装WinError32文件锁坑-pip-winerror32-file-lock](./01-文档-docs/通用开发-task-dev/Windows下pip安装WinError32文件锁坑-pip-winerror32-file-lock.md) | 4.8 KB | 2026-10-22 |
| [Python正则贪婪不回溯导致合法文件名被误报-python-re-no-backtrack](./01-文档-docs/通用开发-task-dev/Python正则贪婪不回溯导致合法文件名被误报-python-re-no-backtrack.md) | 7.1 KB | 2026-10-22 |
| [isinstance守卫漏import导致字段静默丢失-silent-field-loss-missing-import](./01-文档-docs/通用开发-task-dev/isinstance守卫漏import导致字段静默丢失-silent-field-loss-missing-import.md) | 6.3 KB | 2026-10-22 |
| [假时钟假UUID必须运行时查找才能被monkeypatch替换-fake-clock-uuid-monkeypatch](./01-文档-docs/通用开发-task-dev/假时钟假UUID必须运行时查找才能被monkeypatch替换-fake-clock-uuid-monkeypatch.md) | 7.4 KB | 2026-10-22 |
| [唯一索引要表级约束与具名索引双份-sqlite-unique-dual-declaration](./01-文档-docs/通用开发-task-dev/唯一索引要表级约束与具名索引双份-sqlite-unique-dual-declaration.md) | 7.8 KB | 2026-10-22 |
| [延迟导入不能替代依赖注入-延迟导入不能替代依赖注入](./01-文档-docs/通用开发-task-dev/延迟导入不能替代依赖注入-延迟导入不能替代依赖注入.md) | 6.2 KB | 2026-10-22 |
| [图编排的每个节点必须有出边-图编排的每个节点必须有出边](./01-文档-docs/通用开发-task-dev/图编排的每个节点必须有出边-图编排的每个节点必须有出边.md) | 5.8 KB | 2026-10-22 |
| [防御机制存在不等于生效-防御机制存在不等于生效](./01-文档-docs/通用开发-task-dev/防御机制存在不等于生效-防御机制存在不等于生效.md) | 6.5 KB | 2026-10-22 |
| [离线替身必须按角色按输入产出-离线替身必须按角色按输入产出](./01-文档-docs/通用开发-task-dev/离线替身必须按角色按输入产出-离线替身必须按角色按输入产出.md) | 7.1 KB | 2026-10-22 |
| [评测集逼出单条自检掩盖的缺陷-冒烟测试的六类盲区-eval-set-vs-smoke-test](./01-文档-docs/通用开发-task-dev/评测集逼出单条自检掩盖的缺陷-冒烟测试的六类盲区-eval-set-vs-smoke-test.md) | 6.4 KB | 2026-10-24 |
| [FastAPI返回dict会丢弃set-cookie-FastAPI返回dict丢弃响应头](./01-文档-docs/通用开发-task-dev/FastAPI返回dict会丢弃set-cookie-FastAPI返回dict丢弃响应头.md) | 4.6 KB | 2026-10-22 |
| [文档写了启动命令不代表跑得起来-文档写了启动命令不代表跑得起来](./01-文档-docs/通用开发-task-dev/文档写了启动命令不代表跑得起来-文档写了启动命令不代表跑得起来.md) | 6.4 KB | 2026-10-22 |
| [纯无状态JWT的吊销全部令牌要靠版本号-纯无状态JWT吊销靠版本号而非时间戳](./01-文档-docs/通用开发-task-dev/纯无状态JWT的吊销全部令牌要靠版本号-纯无状态JWT吊销靠版本号而非时间戳.md) | 6.2 KB | 2026-10-22 |
| [企业级全功能E2E检验七坑-enterprise-e2e-verification-pitfalls](./01-文档-docs/通用开发-task-dev/企业级全功能E2E检验七坑-enterprise-e2e-verification-pitfalls.md) | 6.8 KB | 2026-10-24 |
| [标签由语料决定而非指标-评测标签取证与必需块覆盖率](./01-文档-docs/通用开发-task-dev/标签由语料决定而非指标-评测标签取证与必需块覆盖率.md) | 4.4 KB | 2026-11-06 |

---

## Agent 定义 (02-Agents-agents)

| Agent | 大小 | 修改时间 |
|-------|------|----------|
| [CodeReview编排Agent-code-review-orchestrator](./02-Agents-agents/CodeReview编排Agent-code-review-orchestrator.md) | 2.4 KB | 2026-08-22 15:04 |
| [Diff审查Agent-diff-agent](./02-Agents-agents/Diff审查Agent-diff-agent.md) | 1.9 KB | 2026-08-22 15:04 |
| [Offer分析Agent-offer-analyst-agent](./02-Agents-agents/Offer分析Agent-offer-analyst-agent.md) | 3.3 KB | 2026-08-22 17:25 |
| [交叉验证Agent-verifier-agent](./02-Agents-agents/交叉验证Agent-verifier-agent.md) | 10.9 KB | 2026-10-21 |
| [信息研究Agent-researcher-agent](./02-Agents-agents/信息研究Agent-researcher-agent.md) | 10.1 KB | 2026-10-21 |
| [全栈开发经验库管理Agent-fullstack-experience-librarian-agent](./02-Agents-agents/全栈开发经验库管理Agent-fullstack-experience-librarian-agent.md) | 18.3 KB | 2026-10-16 04:06 |
| [报告写作Agent-writer-agent](./02-Agents-agents/报告写作Agent-writer-agent.md) | 10.8 KB | 2026-10-21 |
| [求职编排Agent-job-hunting-orchestrator-agent](./02-Agents-agents/求职编排Agent-job-hunting-orchestrator-agent.md) | 3.3 KB | 2026-08-22 17:25 |
| [深度研究编排Agent-deep-research-supervisor-agent](./02-Agents-agents/深度研究编排Agent-deep-research-supervisor-agent.md) | 11.9 KB | 2026-10-21 |
| [研究规划Agent-planner-agent](./02-Agents-agents/研究规划Agent-planner-agent.md) | 9.9 KB | 2026-10-21 |
| [简历优化Agent-resume-optimizer-agent](./02-Agents-agents/简历优化Agent-resume-optimizer-agent.md) | 2.4 KB | 2026-08-22 17:25 |
| [评审Agent-review-agent](./02-Agents-agents/评审Agent-review-agent.md) | 1.7 KB | 2026-08-22 15:04 |
| [面试准备Agent-interview-prep-agent](./02-Agents-agents/面试准备Agent-interview-prep-agent.md) | 2.8 KB | 2026-08-22 17:25 |
| [项目护航Agent-project-guardian-agent](./02-Agents-agents/项目护航Agent-project-guardian-agent.md) | 9.0 KB | 2026-09-26 01:46 |
| [验证Agent-verify-agent](./02-Agents-agents/验证Agent-verify-agent.md) | 1.9 KB | 2026-08-22 15:04 |

---

## 脚本资产 (03-脚本-scripts)
| [Python批量写前端文件的转义陷阱-vue-js-escape-pitfall](./01-文档-docs/通用开发-task-dev/Python批量写前端文件的转义陷阱-vue-js-escape-pitfall.md) | 3.5 KB | 2026-10-24 |
| [文档说零改动不等于实现零改动-doc-says-zero-change](./01-文档-docs/通用开发-task-dev/文档说零改动不等于实现零改动-doc-says-zero-change.md) | 3.8 KB | 2026-10-24 |
| [门禁脚本会抓到自己写的代码-gate-catches-your-own-code](./01-文档-docs/SOP工作流-sop-workflow/门禁脚本会抓到自己写的代码-gate-catches-your-own-code.md) | 5.8 KB | 2026-10-24 |
| [Python文本替换在CRLF文件上静默失配-crlf-replace-silent-miss](./01-文档-docs/通用开发-task-dev/Python文本替换在CRLF文件上静默失配-crlf-replace-silent-miss.md) | 6.1 KB | 2026-10-24 |

### js

| 脚本 | 大小 | 修改时间 |
|------|------|----------|
| [接入界面美术-import-ui-art.mjs](./03-脚本-scripts/js/接入界面美术-import-ui-art.mjs) | 6.9 KB | 2026-10-05 12:25 |
| [提取协议文本-extract-agreement.mjs](./03-脚本-scripts/js/提取协议文本-extract-agreement.mjs) | 1.8 KB | 2026-10-05 12:11 |
| [生成界面锚点-generate-ui-anchors.mjs](./03-脚本-scripts/js/生成界面锚点-generate-ui-anchors.mjs) | 4.3 KB | 2026-10-05 13:03 |

### py

| 脚本 | 大小 | 修改时间 |
|------|------|----------|
| [md转docx生成器-md2docx.py](./03-脚本-scripts/py/md转docx生成器-md2docx.py) | 7.1 KB | 2026-09-10 21:38 |
| [md转xlsx生成器-md2xlsx.py](./03-脚本-scripts/py/md转xlsx生成器-md2xlsx.py) | 9.2 KB | 2026-09-10 21:38 |
| [SWF注册点提取-sprite-anchor-extractor.py](./03-脚本-scripts/py/SWF注册点提取-sprite-anchor-extractor.py) | 8.3 KB | 2026-09-27 03:47 |
| [SWF资源压缩-SVG位图外置纹理池-svg-shapes-to-texture-pool.py](./03-脚本-scripts/py/SWF资源压缩-SVG位图外置纹理池-svg-shapes-to-texture-pool.py) | 5.3 KB | 2026-09-27 02:33 |
| [SWF资源压缩-SVG内嵌位图统计-svg-embedded-image-stats.py](./03-脚本-scripts/py/SWF资源压缩-SVG内嵌位图统计-svg-embedded-image-stats.py) | 1.8 KB | 2026-09-27 02:17 |
| [SWF资源压缩-产出校验-verify-web-assets.py](./03-脚本-scripts/py/SWF资源压缩-产出校验-verify-web-assets.py) | 2.9 KB | 2026-09-27 02:38 |
| [SWF资源压缩-精灵帧转WebP-sprite-frames-to-webp.py](./03-脚本-scripts/py/SWF资源压缩-精灵帧转WebP-sprite-frames-to-webp.py) | 3.3 KB | 2026-09-27 02:22 |
| [SWF资源压缩-素材转WebP-assets-misc-to-webp.py](./03-脚本-scripts/py/SWF资源压缩-素材转WebP-assets-misc-to-webp.py) | 2.4 KB | 2026-09-27 02:23 |
| [SWF资源压缩-资源清单生成-web-manifest-finalize.py](./03-脚本-scripts/py/SWF资源压缩-资源清单生成-web-manifest-finalize.py) | 5.0 KB | 2026-09-27 02:37 |
| [简历排版-docx转pdf导出器-docx2pdf-export.py](./03-脚本-scripts/py/简历排版-docx转pdf导出器-docx2pdf-export.py) | 0.6 KB | 2026-10-10 03:09 |

### shell

| 脚本 | 大小 | 修改时间 |
|------|------|----------|
| [SWF资源压缩-过场动画转MP4-cutscenes-to-mp4.ps1](./03-脚本-scripts/shell/SWF资源压缩-过场动画转MP4-cutscenes-to-mp4.ps1) | 1.7 KB | 2026-09-27 02:38 |

---

## 模板 (04-模板-templates)

| 模板 | 大小 | 修改时间 |
|------|------|----------|
| [Agent定义-模板-agent-definition-template](./04-模板-templates/Agent定义-模板-agent-definition-template.md) | 1.0 KB | 2026-08-22 15:04 |
| [Offer对比分析表模板-offer-comparison-template](./04-模板-templates/Offer对比分析表模板-offer-comparison-template.md) | 3.3 KB | 2026-08-22 17:26 |
| [求职进度追踪表模板-job-tracking-template](./04-模板-templates/求职进度追踪表模板-job-tracking-template.md) | 2.8 KB | 2026-08-22 17:26 |
| [简历模板-resume-template](./04-模板-templates/简历模板-resume-template.md) | 2.8 KB | 2026-08-22 17:26 |
| [经验文档-模板-experience-template](./04-模板-templates/经验文档-模板-experience-template.md) | 0.7 KB | 2026-08-22 15:03 |
| [长项目计划-模板-long-project-plan-template](./04-模板-templates/长项目计划-模板-long-project-plan-template.md) | 1.1 KB | 2026-08-22 15:03 |
| [面试准备Checklist模板-interview-checklist-template](./04-模板-templates/面试准备Checklist模板-interview-checklist-template.md) | 3.4 KB | 2026-08-22 17:26 |
| [项目TodoList-模板-project-todolist-template](./04-模板-templates/项目TodoList-模板-project-todolist-template.md) | 0.9 KB | 2026-08-22 15:03 |

---

## 工具 (05-工具-tools)

| 工具 | 大小 | 修改时间 |
|------|------|----------|
| [创建Agent-create-agent.ps1](./05-工具-tools/创建Agent-create-agent.ps1) | 2.1 KB | 2026-08-22 15:05 |
| [创建经验文档-create-experience.ps1](./05-工具-tools/创建经验文档-create-experience.ps1) | 2.6 KB | 2026-08-22 22:43 |
| [重建索引-rebuild-index.ps1](./05-工具-tools/重建索引-rebuild-index.ps1) | 7.1 KB | 2026-08-22 15:08 |

---

## 仓库统计

| 类别 | 数量 |
|------|------|
| 经验文档 | 93 |
| Agent 定义 | 15 |
| 脚本资产 | 14 |
| 模板 | 8 |
| 工具 | 3 |
| **总计** | **133** |

> ⚠️ **统计口径**：`01-文档-docs` 下的**全部 `.md` 文件数**（含各分类子目录），
> 而非「分类目录数」。重建索引脚本含失效的 E 盘路径，**勿运行**——本表按实际文件数手动维护。

---

> 提示：每次添加/修改/删除文档后，运行 .\05-工具-tools\重建索引-rebuild-index.ps1 更新此索引
> ⚠️ **但该脚本含失效的 E 盘路径，本机（D 盘）必须手动维护下方表格与统计**