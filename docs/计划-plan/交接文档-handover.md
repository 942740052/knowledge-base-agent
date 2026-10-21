# 交接文档（Handover）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计 A 项目）
> 交接版本：v0.5.2（2026-10-21）
> 仓库：Gitee paper-kite-stone/knowledge-base-agent（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 用途：任何新会话 / 新协作者接手开发时的**唯一权威入口**，读完即可继续开发

---

## 1. 项目当前状态一览

| 维度 | 状态 |
|---|---|
| 功能进度 | **42 项功能清单已实现 40 项**（16 项高优先级 MVP + Web 前端全部完成） |
| 当前版本 | v0.5.2（Web 前端**双端拆分**：问答端 + 管理端四节 + 活动栏 + 深浅双主题） |
| 测试 | pytest **105/105 全绿**（全离线可跑，无网络无密钥可复现）+ CLI/Web 实跑验证 + Playwright 浏览器逐页验证 |
| 检索质量 | 评测 10/10 全 PASS；rerank 分数分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治 |
| 幻觉治理 | 对比实验 8 题：裸调编造率 25% vs RAG+拒答闸 **0%** |
| 认证权限 | bcrypt 注册登录（种子不可登录）+ RBAC 矩阵 + 文档可见性三通道过滤（FR-027/028/029） |
| 系统管理 | 参数三级优先级（CLI > JSON > 默认值，密钥不可注入）+ `--collection` 多空间隔离 + 日志全链路落文件可追踪（FR-035/036/037） |
| 前端 | **已实现并双端拆分**（v0.5.2）：**问答端**（登录注册 / 问答流式+引用跳转 / 会话列表续聊）+ **管理端四节**（文档管理 / 用户与权限 / 知识库空间 / 运行日志）；两端共用**活动栏**（52px 竖条，问答 ⇄ 管理端）与**深浅双主题** |
| 论文 | 素材已备齐，**等学校模板**（用户后续提供后再启动） |

## 2. 技术栈与架构要点

- **链路**：文档加载（md/txt/pdf/docx）→ 递归切分（中文分隔符 + 节标题块头）→ bge-m3 向量化 → Chroma 入库
- **检索**：混合检索（BM25/jieba + 向量双通道 → RRF 融合）→ bge-reranker-v2-m3 Cross-Encoder 重排 → 双口径拒答阈值（rerank 0.50 / cosine 联动）
- **编排**：LangGraph 状态图 `rewrite_node → classify_node → route_decision → {kb / casual / refuse / tools} → audit_node → END`；SqliteSaver 检查点持久化多轮记忆（thread_id 隔离会话）
- **工具**：本地演示工具（时间/天气/花名册，静态数据离线可测）+ MCP stdio 外部工具（mcp_demo_server.py，FastMCP 公告查询）；在线 bind_tools 单轮 ReAct，离线规则选工具降级
- **降级**：8 处故障点全覆盖（见接口设计说明书 §4.2 与 LLD §2.8 降级链路全景表），全部 WARN 留痕不崩溃；两类拒答文案分离：`REFUSAL_MESSAGE`（未收录）vs `UNAVAILABLE_MESSAGE`（暂不可用）
- **认证与权限（v0.4.6）**：bcrypt 哈希（密码单向加密）/ 种子 cli_user 占位哈希不可登录 / `has_permission` 动作矩阵（upload/delete/config 仅 admin）/ `--user` 登录态注入（会话归属 + 检索过滤）
- **文档可见性（v0.4.6）**：`doc_visibility` (source, role) 唯一索引映射 + 检索三通道过滤（向量 filter / BM25 语料预过滤 / rerank 继承）；admin/免登录 → None（不过滤 = 全可见）；employee 空可见 → 检索恒空 → 统一拒答（不泄露未授权文档存在性）
- **持久化**：SQLite（user 用户 / doc_visibility 授权映射 / session 会话登记 / qa_record 审计明细 / LangGraph checkpoints），CLI 免登录归属种子用户 `cli_user`

## 3. 已实现功能（40 项，按版本）

| 版本 | 功能 |
|---|---|
| v0.3.0 | FR-001~005 文档链路 / FR-009~012 问答 / FR-018~020 拒答引用 / FR-022~023 编排记忆 / FR-034 密钥 / FR-038 离线自检 |
| v0.4.0 | FR-016 混合检索 / FR-017 重排 / FR-041 幻觉对比实验 |
| v0.4.3 | FR-006/007/008 增量更新 / 删除 / 列表 |
| v0.4.4 | FR-021 审计落库 / FR-014 会话历史 / FR-015 查询改写 |
| v0.4.5 | FR-024 工具调用 / FR-025 MCP 集成 / FR-026 完整降级链路 |
| v0.4.6 | FR-027 用户认证 / FR-028 角色权限 / FR-029 文档可见性 |
| v0.4.7 | FR-035 配置管理 / FR-036 知识库空间 / FR-037 日志管理 |
| **v0.5.0** | **FR-030 Web 问答界面 / FR-031 文档管理界面 / FR-032 引用高亮 / FR-033 会话列表** |

未实现 2 项：FR-013（追问澄清，可选独立小功能）/ FR-039（评测集管理，已随评测流程使用，仅缺独立管理界面）。

## 4. 开发铁律（违反即返工）

1. **文档驱动开发顺序**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**；每轮开发先补 LLD 签名（表格形式），再写代码。
2. **文档-代码联动**：每次优化必须同步更新受影响文档（LLD / 测试用例执行记录 / 功能规格 / README / TodoList / 功能清单 xlsx / 架构或接口说明书），**漏更新曾在 v0.4.0 发生并引发全量审计返工**。
3. **Git 双备份**：每次推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交新版本 → `git tag vX.Y.Z` → 推送三分支（master + backup + tag）。
4. **经验仓库**（`d:\学习\经验仓库\经验仓库\`）：开发中踩的新坑 / 沉淀的模板**必须**写入对应分类目录并手动更新索引-index.md（rebuild 脚本有失效 E 盘路径，勿用）。
5. **术语首现加白话**：文档与回复中术语第一次出现用（）解释。

## 5. 环境与命令速查

- **解释器**：项目 venv `d:\学习\企业知识库Agent-knowledge-base-agent\.venv\Scripts\python.exe`（手敲命令必须用它或先激活，系统 Python 缺依赖）
- **密钥**：项目根 `.env`（DEEPSEEK_API_KEY / SILICONFLOW_API_KEY，不入 Git）；在线启动密钥缺失会被启动前检查拦截并引导 `--offline`（user 模式纯 db 操作，跳过检查）
- **PowerShell 5.1 坑**：不支持 `&&`；中文管道输入需 `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false` + 文件中转；配置文件读取统一 `utf-8-sig`（详见经验仓库 PowerShell5编码坑全集）
- **常用命令**（详见 README §五）：`build --rebuild` / `chat --thread-id x` / `sessions [--thread-id x]` / `eval` / `experiment` / `pytest tests -q`
- **用户与权限（v0.4.6）**：`user --register 用户名 [--role]` / `user --list-users` / `user --grant 来源 --role` / `user --revoke 来源 --role`；登录态注入 `chat/sessions/build --user 用户名`（getpass 输密码）
- **知识库空间（v0.4.7）**：`build/chat/eval --collection 空间名`（默认 kb_collection，多空间完全隔离；显式指定优先于 --config JSON）
- **MCP 演示**：`--config` JSON 传 `{"mcp_command": "python mcp_demo_server.py"}`（路径正斜杠）
- **Web 前端（v0.5.2）**：`streamlit run src/web/app.py`（项目根目录；缺密钥自动降级离线自检）
  - 路由：`/login` `/chat` `/sessions`（问答端）+ `/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`（管理端，仅 admin 注册）
  - **url_path 必须单段**（`admin/docs` 会白屏，GitHub #8971）——管理端用 `admin_` 前缀
  - 两端独立：问答端不向 employee 暴露管理端入口（活动栏的管理按钮仅 admin 可见）
  - 深/浅主题：顶部条右上角切换，状态存 session（`st.session_state["theme"]`）

## 6. 下一步开发路线（按序执行）

1. **论文（等学校模板，用户会提供）**：正文等模板到位后再写；素材已备齐（测试用例说明书 §10 执行记录 + 幻觉实验 §5.3 + 调优留痕 §4.3）。
2. **可选补齐 FR-013 追问与澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。

> a7（v0.4.6）、a8（v0.4.7）、a9（v0.5.0 Web 前端）均已收口完成：CLI 层 + Web 层功能全部落地，pytest 85/85。
> a10（v0.5.2 双端拆分）收口完成：管理端四节 + 活动栏 + 深浅双主题落地，pytest 105/105 + Playwright 逐页验证。

## 7. 本轮（v0.5.2）新增/修改文件清单

| 文件 | 变更 |
|---|---|
| `src/web/theme.py` | **新增**：深/浅双调色板（THEMES 令牌表 / current_theme / set_theme / toggle_theme / palette_css / streamlit_theme） |
| `src/web/rail.py` | **新增**：活动栏（52px 竖条，rail 渲染 + `_link` 用 `st.page_link` 真实跳转，未注册页退化为禁用按钮） |
| `src/web/shell.py` | **新增**：三栏外壳 `open_layout(active, user, cfg, side_kind)` + `hide_native_sidebar` |
| `src/web/pages/admin/docs.py` | **新增**（由旧 `pages/docs.py` 迁入）：管理端文档管理（上传 / IDE 表格 / 授权 / 删除 / stat-bar） |
| `src/web/pages/admin/users.py` | **新增**：用户与权限（用户表 + 可见性矩阵，**只读**，矩阵两列 admin/employee） |
| `src/web/pages/admin/spaces.py` | **新增**：知识库空间（collection 卡网格 + 切换当前空间 + ghost 新建卡只提示不真建） |
| `src/web/pages/admin/logs.py` | **新增**：运行日志（终端样式 + ALL/INFO/WARN 过滤 chip） |
| `src/web/pages/docs.py` | **删除**：迁移至 `pages/admin/docs.py`（避免两份文档管理页） |
| `src/web/bootstrap.py` | **修改**：CSS 变量化（颜色全部走 CSS 变量，结构与调色板分离）+ 管理端原语（admin_sidebar / admin_topbar / space_card / log_lines / user_table_html / visibility_matrix_html / _session_date_label）+ `inject_theme(theme)` 参数化并同步 `st.context.theme` |
| `src/web/app.py` | **修改**：注册管理端四页（`/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`） |
| `src/web/pages/chat.py` | **修改**：接入三栏外壳 + 深浅主题切换按钮 + 输入区状态行（模型/检索/可见性） |
| `src/web/pages/sessions.py` | **修改**：接入三栏外壳 |
| `tests/test_web_admin.py` | **新增**：20 项（theme / 管理端原语 / 四页 AppTest / 两端独立 / 权限守卫，全离线） |
| `tests/test_web.py` | **修改**：DOCS_PAGE 路径改为 `pages/admin/docs.py` |
| 文档联动 | LLD §1.10.1（新增小节：theme / rail / shell / 管理端四页签名）+ 接口说明书 §5 + 功能规格 + 测试用例 §1.9 TC-039~045 + §10 执行记录 + README + TodoList + 本文 |

## 7.1 上一轮（v0.5.0）新增/修改文件清单

| 文件 | 变更 |
|---|---|
| `.streamlit/config.toml` | **新增**：Trae 风格主题（智能绿 #00D68F + 深色画布 + 等宽字体） |
| `src/web/__init__.py` | **新增**：Web 表示层包说明 |
| `src/web/bootstrap.py` | **新增**：共享基础设施——load_config（缺密钥自动降级离线，测试注入点）/ ensure_app / switch_or_stop / current_user / require_login / require_admin / get_graph / clear_graph_cache / stream_answer（双通道流式）/ citeify / refcard_html + Trae CSS |
| `src/web/app.py` | **新增**：主入口 st.navigation 角色路由 + 登录态守卫 |
| `src/web/pages/login.py` | **新增**：登录/注册页（FR-027 Web 化，普通 widget 非 st.form） |
| `src/web/pages/chat.py` | **新增**：问答页（FR-030/011/032 双通道流式 + 引用跳转 + 侧栏会话列表） |
| `src/web/pages/docs.py` | **新增**：文档管理页（FR-031 上传/删除/列表 + employee 授权，仅 admin） |
| `src/web/pages/sessions.py` | **新增**：会话列表页（FR-033/014 列表/历史/续聊） |
| `docs/设计-design/前端UI方案-demo-trae.html` | **新增**：Trae 风格高保真可交互 Demo（UI 方案归档） |
| `tests/test_web.py` | **新增**：9 项测试（citeify/refcard_html/stream_answer + 登录/注册/守卫 AppTest，全离线） |
| 文档联动 9 处 | LLD §1.10（web 模块签名）+ 测试用例 §1.8 TC-035~038 + §10 执行记录 + 功能规格 FR-030~033 + 接口说明书 §5.4 + README + TodoList + AGENTS + 功能清单 xlsx（40 项已实现）+ 本文 |
| 经验仓库 | Streamlit AppTest 三坑（st.form 不可交互 / switch_page 未注册异常 / 相对路径解析）——此前已沉淀，本轮 Web 前端落地正是该坑的印证 |

## 8. 关键坑位速查（全部已沉淀经验仓库）

| 坑 | 一句话解法 |
|---|---|
| **logging 模块级初始化不落文件**（v0.4.7 修复） | get_logger 把「首配」与「补挂」分离（baseFilename 幂等）；_init_logs 名单必须 = grep 实际 logger 名，不能想当然写模块名 |
| **langchain-chroma 过滤参数名**（v0.4.6） | similarity_search_with_score 用 `filter` 传 Chroma where 语法 `{source:{$in:[...]}}`（传 where 与底层冲突 multiple values） |
| **INSERT OR IGNORE 幂等失效**（v0.4.6） | OR IGNORE 依赖唯一约束——doc_visibility 先建 (source, role) UNIQUE INDEX，否则重复映射堆积 rowcount 恒 1 |
| LangGraph 节点 config 不注入 | 第二参数必须字面命名 `config` + 注解 `RunnableConfig`；闭包遮蔽用预取变量 |
| MCP 工具 async-only | invoke 判别 coroutine → `asyncio.run(ainvoke)` + content blocks 提取 text；0.3.2 无 async with |
| PS5.1 配置文件 BOM | 读配置统一 `utf-8-sig`；Set-Content -Encoding UTF8 必带 BOM |
| OpenAI 兼容接口取值 | 响应结构固定「答案块+计费块+元数据块」，键名必须逐字一致，打印原始 JSON 最可靠 |
| 域外底噪致拒答失效 | 节标题块头 + 混合检索 + Cross-Encoder 重排（已根治） |
| **Streamlit url_path 不支持嵌套**（v0.5.2） | `admin/docs` 抛 `StreamlitAPIException` 且整页白屏（GitHub #8971）→ 用单段前缀 `admin_docs` |
| **st.page_link 无 key 参数 / 渲染为 `<a>`**（v0.5.2） | key 只在退化分支用；图标在 `[data-testid="stIconMaterial"]`；文字标签用 CSS 隐藏只留图标（否则撑破 52px 窄列） |
| **CSS 位置选择器误伤嵌套 columns**（v0.5.2） | `:first-child` / `:nth-child` 会命中页面内嵌套的 columns（实测主列被压成 44px）→ 改用标记类 `.rail-brand` / `.sb-brand` |
| **浅色主题原生组件残留深色**（v0.5.2） | 同步 `st.context.theme`（base + primary + 背景色）；聊天输入两层容器都要覆写；icon 用 `color: inherit` |
| **st.context.theme 在裸模式不可用** | `inject_theme` 里 try/except 兜底——AppTest 无 ScriptRunContext 时跳过，不影响其余注入 |

## 9. 相关文档地图

- 设计文档链（docs/设计-design/）：9 份说明书 + 功能清单 xlsx，**LLD 是开发直接依据**
- 计划（docs/计划-plan/）：长期计划 / 毕设周期 / TodoList / Git 工作流规范 / 本文
- 仓库规范：AGENTS.md（项目根，AI 会话必读）
