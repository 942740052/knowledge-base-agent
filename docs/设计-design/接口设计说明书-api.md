# 接口设计说明书（API）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.0
> 状态：撰写中（待评审）
> 前置：详细设计说明书-lld.md

---

## 1 外部接口（调用第三方）

### 1.1 DeepSeek 对话接口

- 协议：OpenAI 兼容 Chat Completions
- 端点：`https://api.deepseek.com/v1/chat/completions`
- 认证：`Authorization: Bearer <DEEPSEEK_API_KEY>`
- 模型：`deepseek-chat`
- 关键参数：messages / temperature / stream

### 1.2 硅基流动 embedding 接口

- 协议：OpenAI 兼容 Embeddings
- 端点：`https://api.siliconflow.cn/v1/embeddings`
- 认证：`Authorization: Bearer <SILICONFLOW_API_KEY>`
- 模型：`BAAI/bge-m3`（输出 1024 维）

### 1.3 硅基流动 rerank 接口（v0.4.0 新增，FR-017）

- 协议：HTTP POST（JSON 请求/响应）
- 端点：`https://api.siliconflow.cn/v1/rerank`
- 认证：`Authorization: Bearer <SILICONFLOW_API_KEY>`
- 模型：`BAAI/bge-reranker-v2-m3`（Cross-Encoder，query 与文档拼接整体编码）
- 关键参数：query / documents / top_n；响应 `results[].relevance_score`（0~1）

---

## 2 内部模块接口

| 接口函数 | 签名 | 数据流 |
|---|---|---|
| `document.load_document` | `(path) -> list[Document]` | 文件 → Document 列表 |
| `document.build_index` | `(docs, embedder) -> Chroma` | Document → collection |
| `retrieval.search_with_score` | `(query, collection, k) -> list[(Document, float)]` | 问题 → 片段+分数 |
| `retrieval.hybrid_retrieve` | `(query, collection, cfg, all_docs, bm25_retriever) -> (list[(Document, float)], str)` | 混合检索统一入口：双通道 → RRF → 重排；返回分数与口径（rerank / cosine），降级自动回退向量链路（FR-016/017/026） |
| `guard.should_refuse` | `(max_score, threshold) -> bool` | 分数 → 拒答判定 |
| `qa.build_prompt` | `(context, question) -> messages` | 片段 → 提示词 |
| `qa.stream_answer` | `(model, messages) -> Iterator[str]` | 提示词 → 流式回答 |
| `agent.build_graph` | `() -> CompiledGraph` | 组装编排图 |

---

## 3 工具接口（FR-024 工具调用 / FR-025 MCP 集成，v0.4.5 实现）

### 3.1 本地演示工具（离线可测，FR-038 口径）

| 工具 | 签名 | 说明 |
|---|---|---|
| `get_current_time` | `() -> str` | 当前日期时间（`datetime.now`） |
| `get_weather` | `(city: str) -> str` | **静态演示天气表**——不调外部天气 API，保证离线可测；未知城市返回支持城市清单 |
| `query_employee` | `(name: str) -> str` | 演示员工花名册查询（姓名 → 部门/职务/分机） |

### 3.2 MCP 接入（FR-025）

- 协议：MCP（Model Context Protocol，连接 AI 应用与外部工具/数据源的开放标准协议），**stdio 传输**（子进程标准输入输出通信，无需网络端口）
- 集成：`langchain-mcp-adapters` 的 `MultiServerMCPClient`，chat 启动时按 `config.mcp_command`（shlex 切分）拉起 Server 子进程，`get_tools()` 拉取工具清单转为 LangChain 工具
- 演示 Server：`mcp_demo_server.py`（项目根，FastMCP stdio 实现，暴露 `get_notice(keyword)` 公司公告查询）
- 降级（FR-026）：Server 启动失败 / 超时 / 未配置 `mcp_command` → WARN 日志 + 空工具集，本地工具兜底，问答主流程不受影响

### 3.3 工具调用循环（FR-024）

- **在线**：`bind_tools(model, tools)` 绑定 → 模型决策产出 `tool_calls` → `run_tool_calls` 执行（异常回填错误文本，不中断）→ `ToolMessage` 回填 → 二次调用产出终答（单轮 ReAct 式）
- **离线 / 绑定失败降级**：假模型不支持工具协议 → `select_tool_by_rule` 规则选工具（城市白名单 / 花名册正则抽参）→ 模板组织终答
- 工具中间消息（AIMessage(tool_calls) / ToolMessage）不进多轮历史，只追加「原问题 + 终答」，保持上下文干净

---

## 4 外部接口容错约定（FR-026 降级策略的设计依据）

### 4.1 超时与重试

| 项 | 约定 |
|---|---|
| 对话接口超时 | 首块 30s（`stream` 模式以首 token 到达计），非流式 60s |
| embedding 接口超时 | 单次 30s；build 全量入库按块数 × 30s 上限预估 |
| 重试策略 | 4xx（除 429）不重试；429 / 5xx / 网络错误退避重试 ≤ 2 次（间隔 2s / 4s） |
| 调用入口 | 所有外部调用经统一封装（`utils` 提供带重试的 client），模块内不散落 try-except |

### 4.2 错误码与降级行为

| 场景 | 处理 | 用户可见结果 |
|---|---|---|
| embedding 失败（build 时） | 停止入库并回滚本次写入 | 报错提示 + 日志留痕 |
| rerank 失败（chat/eval 时，v0.4.0 已实现） | 降级回退纯向量链路，分数口径与拒答阈值联动切换（cosine 口径） | 用户无感，回答照常 |
| 检索失败（chat 时，v0.4.5 已实现） | 降级为拒答 + `degraded` 标记，文案用 `UNAVAILABLE_MESSAGE` | 「知识库暂不可用，请稍后再试」（区别于「知识库未覆盖」拒答——服务侧异常与内容侧未收录语义不同） |
| 生成中断（流式中断，v0.4.5 已实现） | `stream_answer_safe` 保留已生成部分，尾部附 `INTERRUPTED_SUFFIX` 中断标记 | 部分 + 「回答中断」提示 |
| 意图分类失败（v0.4.5 已实现） | 分类器整体异常默认走知识库链路（宁检索勿闲聊）；链路内检索再失败按上一行「检索失败」处理（kb_node 空 context 兜底） | 用户无感或收到「暂不可用」 |
| 工具执行失败（v0.4.5 已实现） | 异常捕获后以错误文本回填 ToolMessage，模型据此自然语言告知 | 工具暂不可用类提示，主流程不中断 |
| MCP Server 启动失败（v0.4.5 已实现） | WARN 留痕 + 空工具集降级，本地工具兜底 | 用户无感（除非全部工具不可用） |
| 密钥未配置（在线启动，v0.4.5 已实现） | main.py 启动前检查，打印引导并退出 | 明确引导加 `--offline` 离线自检模式（FR-038） |

### 4.3 降级留痕

所有降级事件经 `utils.logger` 以 WARN 级别记录（时间 / 模块 / 错误摘要），供 FR-021 溯源审计与运行排障共用。

---

## 5 表示层与认证接口（FR-027 ~ FR-033 / FR-036 / FR-037）

> 技术选型：Streamlit（Python 原生，单人毕设体量下开发效率最高，FR-030「Streamlit / Gradio」二选一定为 Streamlit）。认证采用服务端 session（Streamlit `st.session_state` + Cookie），JWT 仅在后续前后端分离时启用，本期不引入。
>
> **v0.5.2 结构变更**：表示层拆为**问答端**（§5.1 上半）与**管理端**（§5.1 下半）两套页面，路由由 `/docs` 迁至 `/admin_docs` 并新增三个管理端路由；§5.5 补「双端拆分与主题」的模块职责与令牌表。

### 5.1 页面路由（Streamlit 页面）

| 页面 | 路由 | 端 | 功能 | 对应功能 |
|---|---|---|---|---|
| 登录/注册 | `/login` | 问答端 | 登录、注册（首用户默认 admin） | FR-027 |
| 问答页 | `/chat` | 问答端 | 对话式问答、流式输出、引用展示 | FR-030 |
| 会话列表页 | `/sessions` | 问答端 | 历史会话查看与续聊 | FR-033 |
| 文档管理页 | `/admin_docs` | 管理端 | 上传/列表/删除（仅 admin 可见） | FR-031 |
| 用户与权限页 | `/admin_users` | 管理端 | 用户表 + 可见性矩阵（只读，FR-028/029） | FR-028 / FR-029 |
| 知识库空间页 | `/admin_spaces` | 管理端 | 空间卡列表 + 当前空间切换（FR-036） | FR-036 |
| 运行日志页 | `/admin_logs` | 管理端 | 日志终端 + 级别过滤（FR-037） | FR-037 |

> **路由变更（v0.5.2）**：管理端「文档管理」由 `/docs` 迁至 `/admin_docs`（旧页面文件 `pages/docs.py` 已删除，内容迁至 `pages/admin/docs.py`）；新增 `/admin_users` `/admin_spaces` `/admin_logs`。问答端 `/login` `/chat` `/sessions` **不变**。
>
> **命名约束（v0.5.2 实测）**：Streamlit **不支持嵌套 url_path**——`url_path="admin/docs"` 抛 `StreamlitAPIException`（GitHub #8971），且会让浏览器把静态资源解析到 `/admin/` 子路径下，导致**整页白屏**（实测复现）。故管理端一律用**单段前缀** `admin_xxx`，页面文件虽按目录组织在 `pages/admin/` 下，但 url_path 保持单段。
>
> **注册时机**：`st.navigation` 按登录态注册页面——未登录仅注册 `login`；登录后注册 `chat` + `sessions`；admin 额外注册管理端四页。页面集合随角色变化，是「两端独立」的第一层体现。

### 5.2 页面级操作接口（web 模块 → 各业务模块）

| 操作 | 调用 | 数据流 | 对应功能 |
|---|---|---|---|
| 登录 | `auth.login(username, password) -> user` | 校验 bcrypt 哈希 → 绑定 session | FR-027 |
| 注册 | `auth.register(username, password, role)` | 唯一性校验 → bcrypt 入库 | FR-027 |
| 提问 | `agent.graph.stream(question, thread_id)` | SSE 流式回传答案增量 | FR-030 / FR-011 |
| 上传文档 | `document.load_document → build_index` | 表单文件 → 全链路入库 | FR-031 / FR-001~005 |
| 删除文档 | `document.delete_by_source(source)` | 列表勾选 → 向量删除 | FR-031 / FR-007 |
| 可见性过滤 | `auth.visible_sources(user) -> list[str]` | 查 doc_visibility → 检索 where 条件 | FR-029 |
| 引用跳转 | `guard.citation.extract_source(doc)` | 点击 [n] → 定位 source/section | FR-032 |
| 会话列表 | `db.list_sessions(user_id) -> list[session]` | 查 session 表 | FR-033 / FR-014 |
| **用户列表**（管理端） | `db.list_users(db_path) -> list[dict]` | 查 user 表 → 用户表（用户名 / 角色徽标 / 可见文档数 / 注册时间） | FR-028 |
| **可见性查询**（管理端） | `db.get_visibility(db_path, "employee") -> list[str]` | 查 doc_visibility → 矩阵 employee 列亮起点 + employee 可见文档计数 | FR-029 |
| **可见性写入**（管理端文档页） | `db.set_visibility` / `db.remove_visibility(db_path, source, "employee")` | 勾选框 → 授权/收回（(source, role) 唯一索引幂等）→ 清 graph 缓存 | FR-029 / FR-006 |
| **空间列举**（管理端） | `chromadb.PersistentClient(persist_dir).list_collections() -> [collection]` | 列全部 Chroma collection → 空间卡名称列表 | FR-036 |
| **空间统计**（管理端） | `document.indexer.list_sources(collection, persist_dir, embedder) -> list[dict]` | 按空间统计文档份数 / 块数（单空间异常 try/except 兜底，不影响其他空间） | FR-036 / FR-008 |
| **空间切换**（管理端） | 写 `st.session_state["collection_name"]` | 切换后文档页 / 用户页 / 顶部条空间胶囊同步生效（不改全局 cfg） | FR-036 |
| **日志解析**（管理端） | `bootstrap.log_lines(log_path, limit=300) -> list[dict]` | 读 `logs/run.log` → `[{time, level, module, message}]`，无法解析行归为 `level="RAW"`；文件不存在返回空列表 | FR-037 |
| **日志过滤**（管理端） | 页面侧按 `level` 过滤 | ALL 全显示 / INFO 隐去 WARN / WARN 只留 WARN（RAW 行不属任何级别，一并隐去） | FR-037 |
| **用户表渲染**（管理端） | `bootstrap.user_table_html(users, employee_visible, total_docs) -> str` | 用户表行 HTML：admin「全部 · N」/ employee「授权数 / N」 | FR-028 / FR-029 |
| **可见性矩阵渲染**（管理端） | `bootstrap.visibility_matrix_html(sources, employee_visible) -> str` | 矩阵行 HTML：文档 × 角色（admin 恒亮 / employee 按授权亮起，**两列**） | FR-029 |
| **空间卡渲染**（管理端） | `bootstrap.space_card(name, active, docs, chunks, is_default, note) -> str` | 空间卡 HTML：状态点 + 名称 + 默认徽标 + 文档/块数 + 落盘目录 | FR-036 |

### 5.3 权限边界

| 操作 | admin | employee |
|---|---|---|
| 问答 | ✓ | ✓（仅可见文档范围） |
| 上传/删除文档 | ✓ | ✗ |
| 会话历史 | 全部用户 | 本人 |
| 配置管理 | ✓ | ✗ |
| **管理端四页**（`/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`） | ✓ | ✗（直连路由被 `require_admin` 守卫拦截，报「权限不足」） |
| **管理端可见性矩阵写操作** | ✗（**只读**——授权/收回走 CLI `user --grant / --revoke`） | ✗ |
| **问答端管理入口暴露** | ✓（活动栏与侧栏可见「管理端」/「文档管理」） | ✗（两端独立，入口不渲染） |

> **可见性矩阵只读的理由**：Web 端并发写与 CLI 写路径易互相覆盖，且权限边界由 FR-028 收口在 admin 侧；矩阵仅作**观察视图**，与 CLI 授权结果保持一致。
>
> **两端独立**：问答端页面集合、侧栏组件与渲染原语均不含管理端内容——员工登录问答端时不渲染任何管理入口（管理端四页仅在 admin 的 navigation 注册表内可见）。

### 5.4 CLI 认证与授权命令（v0.4.6 已实现，FR-027/028/029）

> v0.4.6 落地 CLI 层：auth 模块签名显式首参 db_path（`login(db_path, username, password)` / `register(db_path, username, password, role="employee")` / `visible_sources(db_path, user)`）；Web 层（§5.1/§5.2）已随 v0.5.0 落地（`web/bootstrap.py`：ensure_app / require_login / require_admin / stream_answer / citeify，页面脚本按实际签名对齐）。种子 cli_user 占位哈希不可登录（仅作 CLI 免登录会话归属）。

```powershell
# 用户管理（user 模式；管理动作以种子 cli_user=admin 身份执行，避免引导死锁）
python src/main.py user --register zhangsan              # 注册（getpass 两次确认，默认 employee）
python src/main.py user --register boss --role admin     # 注册管理员
python src/main.py user --list-users                     # 列出全部用户
python src/main.py user --grant 员工手册.md --role employee   # 授权文档对 employee 可见
python src/main.py user --revoke 员工手册.md --role employee  # 收回可见性

# 登录态注入（--user，getpass 输密码；不带则保持免登录：cli_user 归属 + 全库可见）
python src/main.py chat --user zhangsan                  # 会话归属该用户 + 检索按其可见性过滤
python src/main.py sessions --user zhangsan              # 非 admin 仅见本人会话
python src/main.py build --remove 来源 --user boss       # 管理动作校验权限（employee 拒绝退出）
```

> 兼容约定（LLD §1.9）：`--user` 为可选参数，不带时全部命令保持 v0.4.5 行为，既有脚本与 pytest 不受影响。employee 问未授权文档：检索经可见性过滤后恒空 → 拒答文案统一（不泄露未授权文档的存在性，语义与「知识库未覆盖」一致）。

> **--collection 优先级（v0.4.7，FR-036 口径）**：CLI 显式 `--collection` > `--config` JSON 的 `collection_name` > 代码默认值 `kb_collection`。「空间」= 同一 persist_dir 下不同 Chroma collection，数据完全隔离互不影响（TC-033 双空间删除/重建隔离验证）。build/chat/eval 生效。

---

## 5.5 Web 表示层 v0.5.2 双端拆分与主题（FR-028~033 / FR-036 / FR-037）

> 本节描述 v0.5.2 新增的三个**纯展示层**模块的职责边界与深浅主题令牌表。签名级细节见详细设计说明书 §1.10.1。

### 5.5.1 两端独立原则

| 端 | 路由 | 页面集合 | 侧栏 | 渲染原语 |
|---|---|---|---|---|
| 问答端 | `/login` `/chat` `/sessions` | 登录注册 / 问答 / 会话列表 | `bootstrap.sidebar`（导航 + 会话列表 + 用户卡） | `q_turn` / `a_turn` / `refs_html` / `typing_turn`（IDE 块式消息流） |
| 管理端 | `/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs` | 文档管理 / 用户与权限 / 知识库空间 / 运行日志 | `bootstrap.admin_sidebar`（CONSOLE 四项 + admin 用户卡） | `space_card` / `user_table_html` / `visibility_matrix_html` / `log_lines` |

- 两端的**页面集合、侧栏组件、渲染原语互不复用**——管理端不是问答端加一个开关，而是独立的控制台形态；
- 唯一共享层：`bootstrap.py` 的通用原语 + `theme.py` / `rail.py` / `shell.py` 三个展示层模块；
- 员工（employee）登录问答端时不渲染任何管理入口（管理端页面不在其 navigation 注册表内，活动栏「管理端」项也不渲染）。

### 5.5.2 三个新增模块的职责

| 模块 | 职责边界 | 关键接口 |
|---|---|---|
| `src/web/theme.py` | 两套设计令牌 + 主题状态 + 调色板 CSS 生成 + Streamlit 原生主题同步。**不触碰业务逻辑** | `THEMES` / `current_theme()` / `set_theme(name)` / `toggle_theme()` / `palette_css(theme)` / `streamlit_theme(theme)` |
| `src/web/rail.py` | 活动栏（52px 竖条）：品牌标 + 问答 + 管理端（仅 admin）+ 会话历史 + 底部设置。跳转用 `st.page_link`（页面未注册进 navigation 表时退化为禁用按钮，不抛异常） | `rail(active, user)` / `_link(item_key, widget_key, on)` |
| `src/web/shell.py` | 三栏外壳（活动栏 \| 侧栏 \| 主区），`side_kind` 决定侧栏内容；隐藏 Streamlit 原生 sidebar（原生 sidebar 永远在最左，与 demo 的「rail 在最左」顺序相反） | `open_layout(active, user, cfg, side_kind="chat")` / `hide_native_sidebar()` |

> **颜色与结构分离**：`bootstrap._TRAE_CSS` 只写布局 / 间距 / 字号 / 组件形态，所有颜色一律引用 CSS 变量；切主题 = 换一组变量值，不需重载 CSS、不需重新渲染整页。
>
> **主题状态共享**：主题存于 `st.session_state["theme"]`，问答端与管理端共用 `theme.py`——切换一次两端同步生效。

### 5.5.3 深浅主题令牌表

| 令牌 | 变量名 | 深色（dark） | 浅色（light） | 用途 |
|---|---|---|---|---|
| 画布底 | `--bg` | `#0D0E10` | `#F4F5F5` | 页面底色 / 日志终端底 |
| 面板 | `--panel` | `#16181B` | `#FFFFFF` | 侧栏 / 卡片 / 答案卡底 |
| 次面板 | `--panel2` | `#1D2023` | `#EDEFEF` | 输入框 / 悬浮层底 |
| 浮层 | `--float` | `#222529` | `#FFFFFF` | 下拉浮层底 |
| 描边 | `--border` | `rgba(255,255,255,.07)` | `rgba(20,24,28,.10)` | 分隔线 |
| 强描边 | `--border2` | `rgba(255,255,255,.12)` | `rgba(20,24,28,.16)` | 输入框 / 芯片边框 |
| 正文 | `--text` | `#EDEFF1` | `#1B1E21` | 主文字 |
| 次要文字 | `--text2` | `#9AA1A8` | `#5B6167` | 说明文字 / 元信息 |
| 弱化文字 | `--text3` | `#62686E` | `#9BA1A7` | 标签 / 占位符 |
| 智能绿 | `--green` | `#00D68F` | `#00A16F` | 主色 / 强调 / 状态点 |
| 绿底文字 | `--green-ink` | `#052018` | `#FFFFFF` | 智能绿底上的文字 |
| 绿弱化 | `--green-dim` | `rgba(0,214,143,.10)` | `rgba(0,161,111,.08)` | 高亮底 / 焦点光晕 |
| 绿描边 | `--green-b` / `--green-b2` | `rgba(0,214,143,.30)` / `.40` | `rgba(0,161,111,.30)` / `.40` | 芯片边框 / 悬停边框 |
| 选中态 | `--sel` | `rgba(0,214,143,.14)` | `rgba(0,161,111,.10)` | 选中行 / 禁用按钮底 |
| 警告色 | `--warn` | `#ffb84d` | `#b26b00` | WARN 行 / 离线胶囊 |
| 错误色 | `--err` | `#ff6b6b` | `#d64545` | ERROR 行 / 删除操作 |

> 默认主题 `dark`（与 `.streamlit/config.toml` 的 `base = "dark"` 一致）。浅色主题下由 `theme.streamlit_theme` 把 Streamlit 原生 base 切到 `light`（同步主色 / 背景 / 文字色），否则聊天输入框、滚动条等原生组件仍保持深色，与浅色主题割裂。

### 5.5.4 管理端角色口径（重要）

| 项 | 口径 |
|---|---|
| 角色列数 | **两列（admin / employee）**——数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许 `('admin','employee')`，全仓无 `manager` |
| demo 的 manager 列 | 视为**原型稿遗留**，不落地、不改数据模型 |
| admin 列语义 | 恒亮——admin 走「不过滤 = 全可见」约定（`visible_sources` 返回 `None`） |
| employee 列语义 | 按 `doc_visibility (source, role)` 映射亮起 |
| 授权写路径 | 管理端矩阵**只读**；变更一律走 CLI `python src/main.py user --grant / --revoke` |
