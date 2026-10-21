# 功能规格说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.0
> 状态：撰写中（待评审）
> 前置：需求规格说明书-srs.md
> 后置：系统架构说明书-architecture.md

---

## 1 引言

### 1.1 目的

逐功能定义「输入、处理逻辑、输出、验收标准」，作为系统设计（架构/概要/详细）与编码、测试的直接依据。

### 1.2 范围

覆盖功能清单 42 项功能。其中高优先级 16 项（MVP）逐项详述，中低优先级 26 项以表格简要描述。

> **v0.5.2 口径**：本轮**未新增功能编号**——42 项功能清单与「已实现 40 项」的口径保持不变。Web 表示层的双端拆分（管理端四节 + 活动栏 + 深浅主题）是 FR-028~033 / FR-036 / FR-037 的**能力扩充与路由调整**，故在既有 FR 行内扩充实现说明与验收标准，不另立新编号（详见 §3 表 FR-028~FR-037 各行）。新增的三个展示层模块（`theme.py` / `rail.py` / `shell.py`）属实现手段，不对应独立功能项。

---

## 2 功能规格（高优先级 16 项，MVP）

### 2.1 文档管理

#### FR-001 文档上传

- **输入**：本地文件（PDF / MD / TXT / Word）
- **处理**：文件格式校验，支持的格式放行，其余提示不支持
- **输出**：文件路径 + 格式信息
- **验收标准**：能上传并识别至少 4 种格式

#### FR-002 文档加载解析

- **输入**：文档文件路径
- **处理**：按后缀选择 Loader（TextLoader / PyPDFLoader / Docx2txtLoader），提取正文，挂 metadata.source
- **输出**：LangChain Document 对象列表
- **验收标准**：各格式均能提取正文，无乱码

#### FR-003 文档切分

- **输入**：Document 对象列表
- **处理**：RecursiveCharacterTextSplitter 递归切分，chunk_size / chunk_overlap 可配，中文分隔符层级降级
- **输出**：切分后的 Document 块列表（带节标题元数据）
- **验收标准**：切分块数合理，无语义截断

#### FR-004 向量化

- **输入**：文档文本块
- **处理**：OpenAIEmbeddings 调用硅基流动 BAAI/bge-m3，生成 1024 维向量
- **输出**：每块的 1024 维向量
- **验收标准**：成功生成 1024 维向量

#### FR-005 入库

- **输入**：向量 + 原文块 + metadata
- **处理**：Chroma.from_documents 写入；入库前 count 检查，已有数据则拦截（幂等保护）
- **输出**：collection 持久化到本地目录
- **验收标准**：重复 build 被拦截

### 2.2 智能问答

#### FR-009 语义检索

- **输入**：用户问题文本
- **处理**：问题向量化 → Chroma similarity_search(topK)
- **输出**：topK 个相关文档片段（含 metadata）
- **验收标准**：检索返回相关片段

#### FR-010 带引用生成

- **输入**：检索片段 + 用户问题
- **处理**：format_docs 给片段编号 [1][2][3] → 拼入 system（引用条款）+ human 提示词 → 调模型生成
- **输出**：带 [n] 引用编号的答案
- **验收标准**：答案带 [n] 引用编号

#### FR-011 流式输出

- **输入**：生成请求
- **处理**：model.stream 逐块生成
- **输出**：流式返回答案
- **验收标准**：逐块流式输出

#### FR-012 多轮对话（能力层）

- **输入**：多轮消息序列
- **处理**：依托 FR-023 的会话记忆机制，将历史上下文纳入当轮问答，只传增量消息 + 首轮 system
- **输出**：带上下文记忆的回答
- **验收标准**：多轮上下文不丢失（与 FR-023 的区别：本项验收用户视角的问答连续性，FR-023 验收会话隔离与持久化机制）

### 2.3 拒答与溯源

#### FR-018 阈值拒答

- **输入**：检索结果 + 相似度分数
- **处理**：similarity_search_with_score 取最高分，与阈值比较；低于阈值走拒答
- **输出**：低于阈值时返回拒答提示
- **验收标准**：无关问题被拒答

#### FR-019 引用编号

- **输入**：检索片段列表
- **处理**：按顺序编号 [1][2][3]，编号与片段一一对应
- **输出**：带编号的 context
- **验收标准**：答案含引用编号

#### FR-020 出处展示

- **输入**：检索片段的 metadata
- **处理**：提取 source / 节标题，随答案返回
- **输出**：来源文件名与位置
- **验收标准**：出处可核对

### 2.4 Agent 编排

#### FR-022 意图分类路由

- **输入**：用户问题
- **处理**：LangGraph 分类节点判定意图（知识库问题 / 闲聊 / 拒答）→ 条件边路由到对应节点
- **输出**：分流到对应处理节点
- **验收标准**：不同意图正确分流

#### FR-023 多轮记忆（机制层）

- **输入**：会话线程（thread_id）
- **处理**：SqliteSaver + thread_id 隔离不同会话（SQLite 持久化，见数据库设计说明书 §3.3）
- **输出**：会话级记忆（供 FR-012 消费）
- **验收标准**：多会话相互隔离且重启后会话可恢复

### 2.5 系统管理

#### FR-034 密钥管理

- **输入**：环境变量（DEEPSEEK_API_KEY / SILICONFLOW_API_KEY）
- **处理**：从环境变量读取，不落库明文
- **输出**：API 密钥供调用使用
- **验收标准**：密钥不入库明文

### 2.6 评测与优化

#### FR-038 离线自检模式

- **输入**：无（本地离线）
- **处理**：用假 embedding（哈希向量）跑通全链路，不依赖外部 API
- **输出**：链路自检结果
- **验收标准**：无 API 可跑通全链路

---

## 3 功能规格（中低优先级 26 项，简要）

| 编号 | 功能 | 核心处理逻辑 | 验收标准 |
|---|---|---|---|
| FR-006 | 增量更新 | 新文档 add 到已有 collection | 新文档入库不影响旧数据 |
| FR-007 | 文档删除 | 按 metadata.source 过滤删除 | 删除后检索不到该文档 |
| FR-008 | 文档列表查询 | collection.get 查元数据 | 能列出全部文档及状态 |
| FR-013 | 追问与澄清 | 提示词引导澄清 | 模糊问题触发澄清 |
| FR-014 | 会话历史 | SQLite session/qa_record 落库 + sessions 模式列表/明细查询 | 能查看历史会话及逐轮问答明细 |
| FR-015 | 查询改写 | LLM 预处理指代消解（改写仅供检索通道；首轮/离线/异常透传降级） | 「它」能正确改写 |
| FR-016 | 混合检索 | BM25（jieba 中文分词）+ 向量双通道召回，RRF 倒数排名融合去重 | 融合后 topK 命中目标节；纯向量通道保留为对照组 |
| FR-017 | 重排 Rerank | bge-reranker-v2-m3 Cross-Encoder 对候选集精排；rerank 最高分低于阈值则拒答 | 重排后 top1 相关性提升；域外题被正确拒答 |
| FR-021 | 溯源审计 | audit_node 每轮问答落 qa_record（问题/回答/拒答标记/引用明细 JSON） | 每次回答可回溯来源（sessions 明细可查） |
| FR-024 | 工具调用 | bind_tools 单轮 ReAct（模型决策 tool_calls → 执行 → 回填 → 二次调用终答）；离线降级规则选工具；工具意图优先于闲聊路由（v0.4.5） | 模型正确选择工具（联机 deepseek-chat 双工具验证）；离线规则降级可用 |
| FR-025 | MCP 工具集成 | langchain-mcp-adapters + mcp_demo_server.py（stdio），配置 mcp_command 拉起外部 Server 装载工具（v0.4.5） | MCP 工具可被调用（公告查询离线全链路验证） |
| FR-026 | 降级策略 | 完整降级链路 8 处：rerank 失败回退向量 / 检索失败暂不可用文案 / 分类失败默认知识库 / 改写失败透传 / 工具执行失败错误回填 / MCP 失败本地兜底 / 生成中断保留部分 + 标记 / 密钥缺失启动前检查；全部 WARN 留痕（v0.4.5 收口） | 失败时降级不崩溃（pytest 42/42 + CLI 实跑逐一验证） |
| FR-027 | 用户认证 | bcrypt 哈希注册/登录（auth.register/login）；种子 cli_user 占位哈希不可登录；user 模式 --register/--list-users + chat/sessions/build --user 登录态注入（getpass 输密码）（v0.4.6） | 登录后可识别用户（pytest 15 项：注册哈希/唯一/白名单/登录成败/种子不可登录） |
| FR-028 | 角色权限 | has_permission 矩阵（upload/delete/config 仅 admin）；build 管理动作 + user 授权管理调用前校验；会话限本人（sessions --user 过滤 user_id）（v0.4.6）；v0.5.2 管理端四页（`/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`）统一走 require_admin 守卫，问答端侧栏与活动栏不向 employee 暴露管理入口 | 角色权限正确生效（employee 越权删除被拦截；本人会话隔离；employee 直连管理端路由被拦截） |
| FR-029 | 文档可见性 | doc_visibility (source, role) 唯一索引映射 + 授权/收回 CLI；检索三通道过滤（向量 filter / BM25 语料预过滤 / rerank 继承）；空可见恒拒答不泄露存在性（v0.4.6）；v0.5.2 管理端「用户与权限」页 `/admin_users` 展示用户表 + 可见性矩阵（文档 × 角色，按数据库两角色 admin/employee 落地），**矩阵只读**——授权变更仍走 CLI `user --grant / --revoke` | 不同角色看到不同文档（employee 未授权拒答 / 授权命中；admin 全可见；pytest 9 项）；管理端矩阵与 CLI 授权结果一致 |
| FR-030 | Web 问答界面 | Streamlit（src/web/app.py + pages/chat.py）：st.navigation 角色路由 + 双通道流式（messages 取增量 / values 取终态）+ 引用卡（v0.5.0）；v0.5.2 接入三栏外壳（活动栏 \| 侧栏 \| 主区，shell.open_layout）+ 活动栏（rail.py，问答 ⇄ 管理端切换，管理入口仅 admin 可见）+ 深/浅双主题（theme.py 调色板 + 顶部条主题钮），输入区状态行展示模型 / 检索链路 / 可见范围 | Web 端可正常流式问答；跨端切换与深浅主题即时生效（pytest AppTest + 浏览器实测） |
| FR-031 | 文档管理界面 | 管理端「文档管理」页 pages/admin/docs.py（v0.5.2 由 v0.5.0 的 pages/docs.py 迁入，路由 `/docs` → `/admin_docs`）：上传（存 data/ → load_document → split → add_documents 增量入库）/ 删除 delete_by_source / 列表 list_sources + employee 可见性授权（仅 admin）；侧栏换为管理端 CONSOLE 四项（bootstrap.admin_sidebar），与问答端组件互不复用 | Web 端可管理文档（employee 越权拦截；管理端四页路由可直达） |
| FR-032 | 引用高亮 | bootstrap.citeify 把 [n] 转为可点击 Trae 绿角标 `<a href="#ref-n">` + refcard_html 引用卡带 id=ref-n（v0.5.0） | 引用可点击跳转原文出处 |
| FR-033 | 会话列表 | pages/sessions.py + chat 侧栏：db.list_sessions（按 user_id 过滤）/ get_history / 续聊绑定 thread_id（v0.5.0）；v0.5.2 会话列表页接入三栏外壳 + 侧栏会话日期标记（今天 / 昨天 / MM-DD，bootstrap._session_date_label） | 可查看历史会话并续聊（列表页与侧栏日期标记正确） |
| FR-035 | 配置管理 | Config 数据类集中持有全部参数 + load_config JSON 覆盖（utf-8-sig 兼容 BOM）；优先级：CLI 显式参数 > `--config` JSON > 代码默认值；密钥仅从环境变量取，JSON 中密钥字段一律忽略（FR-034 安全口径，v0.4.7 收口固化） | 参数可集中修改（pytest 4 项：覆盖/密钥防注入/未知键忽略/BOM 兼容） |
| FR-036 | 知识库空间 | collection_name 全链路参数化（LLD §4），`--collection` CLI 直接指定目标空间（build/chat/eval 生效，默认 kb_collection；v0.4.7）；v0.5.2 管理端「知识库空间」页 `/admin_spaces` 列出 Chroma collection（list_collections）+ 空间卡（文档份数 / 块数）+ 当前空间切换（写 session_state，**不新建空间**——新建 = 指定 --collection 名称入库时由 Chroma 按需创建） | 多空间互不影响（pytest 3 项双空间删除/重建隔离）；Web 端可查看并切换当前空间 |
| FR-037 | 日志管理 | get_logger 控制台 + 文件双输出（时间/级别/模块统一格式）；main 启动 _init_logs 给 8 个实际 logger 名补挂 logs/run.log（v0.4.7 修复 agent 路由/降级日志只进控制台不落文件的缺口）；v0.5.2 管理端「运行日志」页 `/admin_logs` 以终端样式展示 logs/run.log（bootstrap.log_lines 解析）+ ALL / INFO / WARN 级别过滤 | 日志可查可追踪（pytest 3 项：文件写入/补挂幂等/chat 路由落文件）；管理端可按级别查看运行日志 |
| FR-039 | 评测集管理 | 评测集文件 + 标注 | 评测集可用 |
| FR-040 | 检索效果评测 | 命中率统计脚本 | 输出命中率报告 |
| FR-041 | 幻觉治理验证 | 有/无 RAG 对比实验 | 出具对比结论 |
| FR-042 | 参数调优 | chunk/topK/阈值网格实验 | 输出最优参数 |

---

## 4 Web 表示层补充规格（v0.5.2 双端拆分）

> 本节是 §3 中 FR-028~033 / FR-036 / FR-037 各行的**落地细则**，不新增功能编号。设计依据：`docs/设计-design/前端UI方案-demo-trae.html`（用户拍板定稿的 UI 方案，含 `pageAdmin` 管理端块）；签名级细节见详细设计说明书 §1.10.1。

### 4.1 两端独立原则

| 端 | 路由 | 页面集合 | 侧栏组件 | 渲染原语 |
|---|---|---|---|---|
| 问答端 | `/login` `/chat` `/sessions` | 登录注册 / 问答流式 / 会话列表 | `bootstrap.sidebar`（导航 + 会话列表 + 用户卡） | `q_turn` / `a_turn` / `refs_html` / `typing_turn`（IDE 块式消息流） |
| 管理端 | `/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs` | 文档管理 / 用户与权限 / 知识库空间 / 运行日志 | `bootstrap.admin_sidebar`（CONSOLE 四项 + admin 用户卡） | `space_card` / `user_table_html` / `visibility_matrix_html` / `log_lines`（表格 / 矩阵 / 终端） |

- 问答端**不向 employee 暴露管理端入口**：活动栏（rail）的「管理端」项仅 admin 可见，问答端侧栏的「文档管理」导航同样仅 admin 可见；
- 管理端**不复用**问答端的消息流组件（两者视觉与交互模型不同：一个是对话流，一个是控制台）；
- 唯一共享层是 `bootstrap.py` 的通用原语与 `theme.py` / `rail.py` / `shell.py` 三个展示层模块。

### 4.2 三个新增展示层模块

| 模块 | 职责 | 关键接口 |
|---|---|---|
| `src/web/theme.py` | 深/浅两套设计令牌（取自 demo 的 `[data-theme=dark\|light]` 两段 CSS 变量）+ 主题状态读写 + 调色板 CSS 生成 + Streamlit 原生主题同步 | `THEMES` / `current_theme()` / `set_theme(name)` / `toggle_theme()` / `palette_css(theme)` / `streamlit_theme(theme)` |
| `src/web/rail.py` | 活动栏（52px 竖条）：Pixel Pal 品牌标 + 问答 + 管理端（仅 admin）+ 会话历史 + 底部设置 | `rail(active, user)` / `_link(item_key, widget_key, on)` |
| `src/web/shell.py` | 三栏外壳（活动栏 \| 侧栏 \| 主区），`side_kind` 决定侧栏内容（`chat` / `admin`） | `open_layout(active, user, cfg, side_kind="chat")`（上下文管理器）/ `hide_native_sidebar()` |

> **颜色与结构分离**：`bootstrap._TRAE_CSS` 只写布局 / 间距 / 字号 / 组件形态，所有颜色一律引用 CSS 变量；切主题 = 换一组变量值，不需重载 CSS、不需重新渲染整页。
>
> **两端共用主题状态**：主题存于 `st.session_state`，问答端与管理端共用 `theme.py`，切换一次两端同步生效。

### 4.3 深浅主题令牌表

| 令牌 | 变量名 | 深色（dark） | 浅色（light） | 用途 |
|---|---|---|---|---|
| 画布底 | `--bg` | `#0D0E10` | `#F4F5F5` | 页面底色 / 日志终端底 |
| 面板 | `--panel` | `#16181B` | `#FFFFFF` | 侧栏 / 卡片 / 答案卡底 |
| 次面板 | `--panel2` | `#1D2023` | `#EDEFEF` | 输入框 / 悬浮层底 |
| 浮层 | `--float` | `#222529` | `#FFFFFF` | 下拉浮层底 |
| 描边 | `--border` / `--border2` | `rgba(255,255,255,.07)` / `.12` | `rgba(20,24,28,.10)` / `.16` | 分隔线 / 边框 |
| 正文 | `--text` | `#EDEFF1` | `#1B1E21` | 主文字 |
| 次要文字 | `--text2` | `#9AA1A8` | `#5B6167` | 说明文字 / 元信息 |
| 弱化文字 | `--text3` | `#62686E` | `#9BA1A7` | 标签 / 占位 |
| 智能绿 | `--green` | `#00D68F` | `#00A16F` | 主色 / 强调 / 状态点 |
| 绿底文字 | `--green-ink` | `#052018` | `#FFFFFF` | 智能绿底上的文字 |
| 绿弱化 | `--green-dim` | `rgba(0,214,143,.10)` | `rgba(0,161,111,.08)` | 高亮底 / 光晕 |
| 选中态 | `--sel` | `rgba(0,214,143,.14)` | `rgba(0,161,111,.10)` | 选中行 / 禁用按钮底 |
| 警告色 | `--warn` | `#ffb84d` | `#b26b00` | WARN 行 / 离线胶囊 |
| 错误色 | `--err` | `#ff6b6b` | `#d64545` | ERROR 行 / 删除操作 |

> 默认主题 `dark`（与 `.streamlit/config.toml` 的 `base = "dark"` 一致）。浅色主题下同步把 Streamlit 原生 base 切到 `light`（`theme.streamlit_theme`），否则聊天输入框、滚动条等原生组件仍保持深色，与浅色主题割裂。

### 4.4 路由调整与约束

| 项 | 口径 |
|---|---|
| 路由变更 | `/docs` → `/admin_docs`（旧页面文件 `pages/docs.py` 已删除，内容迁至 `pages/admin/docs.py`）；新增 `/admin_users` `/admin_spaces` `/admin_logs` |
| 问答端路由 | `/login` `/chat` `/sessions` **不变** |
| 命名约束 | Streamlit **不支持嵌套 url_path**（`admin/docs` 抛 `StreamlitAPIException`，GitHub #8971；且浏览器会把静态资源解析到 `/admin/` 下 → 整页白屏），故管理端一律用**单段前缀** `admin_xxx` |
| 注册时机 | `st.navigation` 按登录态注册：未登录仅 `login`；登录后 `chat` + `sessions`；admin 额外注册管理端四页 |
