# 接口设计说明书（API）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.4（对齐项目 v1.52.0：§10.7 为最新增量；v1.29–v1.40 未逐章回填。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
> 状态：撰写中（待评审）
> 前置：详细设计说明书-lld.md

> **阅读提示**：§2–§4 含 Streamlit 时代（v0.4–v0.8）历史段落，现行契约一律以 `/api/*`（FastAPI）为准。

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

> 技术选型：Streamlit（Python 原生，单人毕设体量下开发效率最高，FR-030「Streamlit / Gradio」二选一定为 Streamlit）。**认证采用 JWT 令牌（v0.5.1 落地，FR-027 Web 化）**：登录成功由 `web.auth_jwt.create_token` 签发 HS256 签名令牌（含用户信息 + 过期时间），令牌存 `st.session_state["jwt_token"]`，每次页面运行经 `verify_token` 无状态校验还原登录态（过期/篡改自动登出）；密钥取环境变量 `JWT_SECRET`（缺省开发默认值，生产必须配置）。
>
> **v0.5.2 结构变更**：表示层拆为**问答端**（§5.1 上半）与**管理端**（§5.1 下半）两套页面，路由由 `/docs` 迁至 `/admin_docs` 并新增三个管理端路由；§5.5 补「双端拆分与主题」的模块职责与令牌表。
>
> **v0.6.0 结构变更（权威口径见 §6）**：① 默认主题改浅色；② **删除活动栏**，问答端与管理端**共用统一侧边栏**（§6.2）——§5.5.1「两端独立原则」与 §5.5.2 中 `rail.py` 的描述**已过时**；③ **注册角色策略收归管理端**（§6.6）；④ 新增设计系统 `web.design`（§6.1）与会话管理 db 接口（§6.4）。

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
| 登录 | `auth.login(username, password) -> user` + `web.auth_jwt.create_token(user) -> str` | 校验 bcrypt 哈希 → **签发 JWT**（存 `st.session_state["jwt_token"]`） | FR-027 |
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
| **问答端管理入口暴露** | ✓（侧边栏「管理区」分组可见四项） | ✗（`nav.sidebar` 整组跳过「管理区」，入口不渲染） |
| **【安全】注册页角色自选**（v0.6.0） | ✗（**前端一律不提供**——新注册用户恒为 employee） | ✗（同上） |
| **角色分配**（v0.6.0） | ✓（**仅在管理端「用户与权限」页**） | ✗ |

> **可见性矩阵只读的理由**：Web 端并发写与 CLI 写路径易互相覆盖，且权限边界由 FR-028 收口在 admin 侧；矩阵仅作**观察视图**，与 CLI 授权结果保持一致。
>
> **v0.6.0 修订**：问答端与管理端**共用同一套侧边栏**（`nav.sidebar`）——「管理区」分组对 employee **整组不渲染**（v0.5.2 的「两端独立」口径已作废，活动栏已删）。
>
> **v0.6.0 安全修订**：注册链路**固定 `employee`**，前端**不提供**角色选择控件——角色分配能力**完全收归管理端**（§6.6）。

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

### 5.5.1 两端页面集合（v0.6.0：共用统一侧边栏）

> ⚠️ **v0.6.0 修订**：「两端独立原则」**已作废**——v0.6.0 删除活动栏，问答端与管理端**共用同一套侧边栏**（`nav.sidebar`，问答区 / 管理区分组），仅「管理区对 employee 不可见」。**权威口径见 §6**。

| 端 | 路由 | 页面集合 | 侧栏 | 渲染原语 |
|---|---|---|---|---|
| 问答端 | `/login` `/chat` `/sessions` | 登录注册 / 问答 / 会话列表 | `bootstrap.sidebar` → 委托 `nav.sidebar`（统一导航 + 最近会话 + 用户卡） | v0.6.0：**气泡左问右答**消息流（`chat.py` 自绘 `_msg_html`）+ `design` 片段（引用来源卡 / 反馈位 / 空状态） |
| 管理端 | `/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs` | 文档管理 / 用户与权限 / 知识库空间 / 运行日志 | `bootstrap.admin_sidebar` → 委托 `nav.sidebar(show_admin=True)`（**同一套导航**，多管理区组） | `space_card` / `user_table_html` / `visibility_matrix_html` / `log_lines` / `design.stat_card` |

- 两端的**渲染原语互不复用**——管理端不是问答端加一个开关，而是独立的控制台形态；
- 唯一共享层：`bootstrap.py` 的通用原语 + `design.py` / `nav.py` / `theme.py` / `shell.py` 四个展示层模块；
- 员工（employee）登录时侧边栏**整组跳过「管理区」**（管理端页面不在其 navigation 注册表内，`nav.sidebar` 亦不渲染管理区分组）。

### 5.5.2 三个新增模块的职责

> ⚠️ **v0.6.0 修订**：`src/web/rail.py`（活动栏）**已删除**——导航统一到 `web.nav.sidebar`（§6.2）；`src/web/shell.py` 不再绘制三栏（`hide_native_sidebar` 一并移除）。**权威口径见 §6**。

| 模块 | 职责边界 | 关键接口 |
|---|---|---|
| `src/web/theme.py` | 两套设计令牌 + 主题状态 + 调色板 CSS 生成 + Streamlit 原生主题同步。**不触碰业务逻辑** | `THEMES` / `current_theme()` / `set_theme(name)` / `toggle_theme()` / `palette_css(theme)` / `streamlit_theme(theme)` |
| `src/web/rail.py` | **【v0.6.0 已删除】** 活动栏（52px 竖条）：品牌标 + 问答 + 管理端（仅 admin）+ 会话历史 + 底部设置。跳转用 `st.page_link`（页面未注册进 navigation 表时退化为禁用按钮，不抛异常） | ~~`rail(active, user)`~~ / ~~`_link(item_key, widget_key, on)`~~ —— **均已移除** |
| `src/web/shell.py` | **【v0.6.0 变更】** 页面外壳：`open_layout` **不再绘制三栏**（活动栏已删），改为「原生 sidebar + 主区」两栏；`side_kind` 仅决定是否显示最近会话列表 | `open_layout(active, user, cfg, side_kind="chat")`（上下文管理器）/ ~~`hide_native_sidebar()`~~ **已移除** |

> **颜色与结构分离**：`bootstrap._TRAE_CSS` 只写布局 / 间距 / 字号 / 组件形态，所有颜色一律引用 CSS 变量；切主题 = 换一组变量值，不需重载 CSS、不需重新渲染整页。
>
> **主题状态共享**：主题存于 `st.session_state["theme"]`，问答端与管理端共用 `theme.py`——切换一次两端同步生效。

### 5.5.3 深浅主题令牌表

| 令牌 | 变量名 | 深色（dark） | 浅色（light） | 用途 |
|---|---|---|---|---|
| 画布底 | `--bg` | `#0D0E10` | `#F5F7FA` | 页面底色 / 日志终端底 |
| 面板 | `--panel` | `#16181B` | `#FFFFFF` | 侧栏 / 卡片 / 答案卡底 |
| 次面板 | `--panel2` | `#1D2023` | `#F0F2F5` | 输入框 / 悬浮层底 |
| 浮层 | `--float` | `#222529` | `#FFFFFF` | 下拉浮层底 |
| 描边 | `--border` | `rgba(255,255,255,.07)` | `rgba(16,24,40,.08)` | 分隔线 |
| 强描边 | `--border2` | `rgba(255,255,255,.12)` | `rgba(16,24,40,.14)` | 输入框 / 芯片边框 |
| 正文 | `--text` | `#EDEFF1` | `#1B1E21` | 主文字 |
| 次要文字 | `--text2` | `#9AA1A8` | `#5B6167` | 说明文字 / 元信息 |
| 弱化文字 | `--text3` | `#62686E` | `#8A9199` | 标签 / 占位符 |
| 智能绿 | `--green` | `#00D68F` | `#00A16F` | 主色 / 强调 / 状态点 |
| 绿底文字 | `--green-ink` | `#052018` | `#FFFFFF` | 智能绿底上的文字 |
| 绿弱化 | `--green-dim` | `rgba(0,214,143,.10)` | `rgba(0,161,111,.08)` | 高亮底 / 焦点光晕 |
| 绿描边 | `--green-b` / `--green-b2` | `rgba(0,214,143,.30)` / `.40` | `rgba(0,161,111,.30)` / `.40` | 芯片边框 / 悬停边框 |
| 选中态 | `--sel` | `rgba(0,214,143,.14)` | `rgba(0,161,111,.10)` | 选中行 / 禁用按钮底 |
| 警告色 | `--warn` | `#ffb84d` | `#d48806` | WARN 行 / 离线胶囊 |
| 错误色 | `--err` | `#ff6b6b` | `#d64545` | ERROR 行 / 删除操作 |

> **v0.6.0 修订**：浅色主题令牌值已按规格调整（底色 `#F4F5F5` → `#F5F7FA`，次面板 `#EDEFEF` → `#F0F2F5`，描边/文字/警告/错误色同步微调）。**默认主题由 `dark` 改为 `light`**——浅色主题下由 `theme.streamlit_theme` 把 Streamlit 原生 base 切到 `light`（同步主色 / 背景 / 文字色），否则聊天输入框、滚动条等原生组件仍保持深色，与浅色主题割裂。深色保留为可切换的备选主题。

### 5.5.4 管理端角色口径（重要）

| 项 | 口径 |
|---|---|
| 角色列数 | **两列（admin / employee）**——数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许 `('admin','employee')`，全仓无 `manager` |
| demo 的 manager 列 | 视为**原型稿遗留**，不落地、不改数据模型 |
| admin 列语义 | 恒亮——admin 走「不过滤 = 全可见」约定（`visible_sources` 返回 `None`） |
| employee 列语义 | 按 `doc_visibility (source, role)` 映射亮起 |
| 授权写路径 | 管理端矩阵**只读**；变更一律走 CLI `python src/main.py user --grant / --revoke` |

---

## 6 Web 表示层 v0.6.0 新增 / 变更接口

> 本节描述 v0.6.0 企业级改版引入的**新增**与**变更**接口。**Python 函数级接口**（模块内部调用契约），非 HTTP 接口。
>
> **v0.6.0 口径变更**：① 默认主题改浅色；② 删除活动栏，问答端与管理端**共用统一侧边栏**；③ 注册页移除角色自选（【安全】RBAC 前端失控修复）。签名级细节见详细设计说明书 §1.10.2。

### 6.1 `web.design` —— 企业级设计系统（v0.6.0 新增模块）

> 职责：**令牌 + 组件类 + 通用 HTML 片段**。颜色一律引用 `theme.py` 产出的 CSS 变量，自身不写死色值。调用方：`bootstrap.ensure_app`（注入 CSS）+ 各页面脚本。

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `inject_design` | `() -> None` | 无 | 无（副作用：向页面注入 `COMPONENT_CSS`） | 幂等——可重复调用 | `bootstrap.ensure_app` |
| `file_type_meta` | `(ext: str) -> tuple[str, str, str]` | `ext`：文件扩展名（大小写不敏感，可带或不带前导 `.`） | `(图标字符, 展示名, 主题色)` | 未知扩展名 → 兜底 `("?", 扩展名大写, 灰)`；空串 → `("?", "未知", 灰)` | `file_icon` / 管理端文档列表 |
| `file_icon` | `(ext: str) -> str` | `ext`：扩展名 | 文件类型图标 HTML（24×24 色块 + 字符） | 未知类型走 `file_type_meta` 兜底 | 管理端文档列表第一列 |
| `file_permission_tag` | `(employee_visible: bool) -> str` | `employee_visible`：文档是否对 employee 角色可见 | 权限标签 HTML | `True` → 绿底「employee 角色」；`False` → 灰底「仅管理员」 | 管理端文档列表「授权」列 |
| `pill` | `(label: str, kind: str = "grey", dot: bool = False) -> str` | `label`：胶囊文案；`kind`：`green`/`blue`/`orange`/`red`/`grey`；`dot`：是否带状态点 | 状态胶囊 HTML | 文案经 `esc` 转义；`kind` 非法值 → 落到 `.pill` 基础样式 | 问答页状态栏 / 空间卡 |
| `tag` | `(label: str, kind: str = "muted") -> str` | `kind`：`primary`/`success`/`warning`/`muted`/`danger` | 标签 HTML | 同上 | 权限标签 / 类型标签 |
| `alert` | `(message: str, kind: str = "error") -> str` | `message`：提示文案；`kind`：`error`/`success`/`info`/`warn` | 顶部提示条 HTML（`alert-bar alert-{kind}`） | 文案经 `esc` 转义 | 登录页错误条 / 管理端操作结果 |
| `stat_card` | `(label: str, value, unit: str = "", hint: str = "") -> str` | `label`：指标名；`value`：指标值（任意可转字符串类型）；`unit`：单位（可空）；`hint`：脚注（可空） | 统计概览卡 HTML | `unit` / `hint` 为空时对应节点不渲染 | 管理端文档页概览卡 |
| `esc` | `(text) -> str` | `text`：任意值（`None` 视为空串） | HTML 转义后的字符串 | `None` → 空串；不转义引号（`quote=False`） | 所有自绘 HTML 片段 |

**设计令牌常量**（供页面与 CSS 对齐，非函数）：

| 常量 | 值 | 说明 |
|---|---|---|
| `RADIUS` / `RADIUS_LG` / `RADIUS_PILL` | `8px` / `12px` / `20px` | 统一圆角（组件 / 卡片 / 胶囊） |
| `FONT_TITLE` / `FONT_SUB` / `FONT_AUX` | `16px` / `14px` / `12px` | 三级字体（另有 `FONT_BODY` 13px / `FONT_TINY` 11px） |
| `GAP_MODULE` / `PAD_CONTENT` / `ROW_H` | `24px` / `16px` / `40px` | 统一间距（模块 / 内容内边距 / 列表行高） |
| `LEVEL_COLORS` | primary 蓝 / success 绿 / warning 橙 / danger 红 / muted 灰 | 语义色（标签 / 状态点） |
| `FILE_TYPES` | md→Markdown / txt→纯文本 / pdf→PDF / docx→Word | 文件类型元数据表（含 `markdown` / `doc` 别名） |

### 6.2 `web.nav` —— 统一侧边栏导航（v0.6.0 新增模块）

> **结构变更**：v0.5.2 的「活动栏（rail）+ 侧边栏」双导航并存是规格所指「导航分组混乱」的根因。v0.6.0 **删除活动栏**（`src/web/rail.py` 已删），问答端与管理端**共用本侧边栏**——管理区对 employee 不可见（FR-028），但导航结构一致、位置稳定。

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `NAV_ITEMS` | `list[tuple[str, str, str, str, str]]` | 每项 `(key, label, page, icon, group)`；`group` ∈ {`问答区`, `管理区`} | 六项导航：问答 / 会话列表 / 文档管理 / 用户与权限 / 知识库空间 / 运行日志 | 常量，不可变 | `sidebar` / 测试断言 |
| `ADMIN_KEYS` | `set[str]` | — | `{admin_docs, admin_users, admin_spaces, admin_logs}` | 常量 | `sidebar` / 测试断言 |
| `sidebar` | `(active: str, user: dict, cfg, show_admin: bool = True) -> None` | `active`：当前页键（`chat` / `sessions` / `admin_*`）；`user`：登录用户（`role` 决定管理区可见性）；`cfg`：应用配置；`show_admin`：是否渲染管理区 | 无（渲染副作用） | `user["role"] != "admin"` → 管理区**整组不渲染**；`user` 缺 `username` / `role` 键会抛 `KeyError`（调用方须保证 user 完整） | `bootstrap.sidebar` / `bootstrap.admin_sidebar` |
| `_nav_link` | `(key: str, label: str, page: str, icon: str, active: bool) -> None` | `active`：是否当前页 | 无（渲染副作用） | `st.page_link` 抛异常（页面未注册进 navigation 表，AppTest / 单页直跑）→ **兜底为禁用按钮**，不抛未捕获异常 | `sidebar` |
| `_session_list` | `(user: dict, cfg) -> None` | `user` / `cfg` 同上 | 无（渲染副作用） | 依赖 `db.list_sessions` / `is_pinned` / `rename_session` / `delete_session`；空结果给出「暂无会话记录 / 没有匹配的会话」提示 | `sidebar`（仅问答端：`active ∈ {chat, sessions}`） |

> **选中态实现**：当前页的 `st.page_link` 传 `disabled=True` → CSS 用 `a[data-testid="stPageLink-NavLink"][disabled]` 命中 → 绿底 + 绿字 + 加粗 + 左侧 3px 绿竖条。

### 6.3 `web.theme` —— 主题（v0.6.0 变更）

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `DEFAULT_THEME` | `"light"` | — | — | **v0.6.0 变更**：由 `"dark"` 改为 `"light"`（规格「统一采用浅色主题」）——深色降为可切换备选 | `current_theme` / `set_theme` / 测试断言 |
| `THEMES["light"]` | `dict[str, str]` | — | 令牌表 | **v0.6.0 变更**：底色 `#F5F7FA`（规格指定）/ 面板 `#FFFFFF` / 次面板 `#F0F2F5` / 主色 `#00A16F` | `palette_css` / `streamlit_theme` |
| `THEMES["dark"]` | `dict[str, str]` | — | 令牌表 | **不变**（底 `#0D0E10` / 主色 `#00D68F`）——保留为可切换备选主题 | 同上 |
| `current_theme` | `() -> str` | 无 | 当前主题名 | session 无 `theme` 时取 `DEFAULT_THEME`（v0.6.0 起为 `light`）；非法值回落 `DEFAULT_THEME` | 各页面 |
| `set_theme` | `(name: str) -> None` | `name`：`light` / `dark` | 无 | 非法值 → 回落 `DEFAULT_THEME` | 主题切换按钮 |
| `toggle_theme` | `() -> str` | 无 | 新主题名 | 深 ⇄ 浅来回切换 | 主题切换按钮 |
| `palette_css` | `(theme: str | None = None) -> str` | `theme`：主题名；`None` 取当前主题 | `<style>:root{--bg:...}</style>` 片段 | 非法主题名 → 取 `current_theme()` | `bootstrap.inject_theme` |
| `streamlit_theme` | `(theme: str | None = None) -> dict[str, str]` | 同上 | Streamlit 原生主题配置 dict（`base` / `primaryColor` / `backgroundColor` / `secondaryBackgroundColor` / `textColor` / `font`） | 浅色主题下 `base` 切 `light`，否则原生组件仍是深色 | `bootstrap.inject_theme` |

### 6.4 `db` —— 会话管理（v0.6.0 新增 / 变更）

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `rename_session` | `(db_path: str, session_id: str, title: str) -> bool` | `db_path`：SQLite 路径；`session_id`：会话 id（= LangGraph thread_id）；`title`：新标题 | `True` = 已更新；`False` = 标题为空或会话不存在 | 标题 `strip()` 后为空 → 直接 `False`（**不写库**）；会话不存在 → `rowcount == 0` → `False` | `nav._session_list` |
| `delete_session` | `(db_path: str, session_id: str) -> int` | 同上 | 删除的会话数（`0` = 不存在） | **级联删** `qa_record`（会话是聚合根）；LangGraph 检查点不在本库职责内，同 id 重建会复用旧检查点 → 删除后建议不复用同 id | `nav._session_ops` |
| `set_session_pinned` | `(db_path: str, session_id: str, pinned: bool) -> bool` | `pinned`：`True` 置顶 / `False` 取消置顶 | `True` = 已更新；`False` = 会话不存在 | 置顶状态存 `title` 的 **`📌` 前缀标记**（不改表结构）；重复置顶幂等（不叠加标记）；会话不存在 → `False` | `nav._session_ops` |
| `is_pinned` | `(title: str) -> bool` | `title`：原始标题 | 是否带置顶标记 | `None` / 空串 → `False` | `nav._session_list` / `list_sessions` 展示 |
| `strip_pin` | `(title: str) -> str` | `title`：原始标题 | 剥离置顶标记后的标题 | 非置顶标题原样返回（不改内容） | `nav._session_list`（重命名输入框回填） |
| `list_sessions` | `(db_path: str, user_id: int | None = None, limit: int = 20) -> list[dict]` | `user_id`：`None` = 不过滤（CLI 全量）；否则仅该用户 | 会话 dict 列表（`id` / `title` / `created_at` / `updated_at` / `turns` / `pinned`） | **v0.6.0 变更**：排序由「最近活跃倒序」改为 **置顶优先 → 最近活跃倒序**（SQL 表达式 `CASE WHEN title LIKE '📌%' THEN 1 ELSE 0 END`）；`limit` 默认 20 | `nav._session_list` / `pages/sessions.py` / CLI `sessions` 模式 |

### 6.5 `web.bootstrap` —— v0.6.0 变更

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `ensure_app` | `() -> cfg` | 无 | 应用配置（`Config`） | **v0.6.0 变更**：新增**设计系统注入**（`design.inject_design()`），在 `inject_theme()` 之后执行 | 所有页面脚本首行 |
| `sidebar` | `(active: str, user: dict, cfg, container=None) -> None` | `container`：渲染目标容器；`None` 时用原生 `st.sidebar` | 无 | **v0.6.0 变更**：内部**委托 `nav.sidebar`**（问答区 / 管理区分组 + 选中绿竖条 + 底部用户卡），保留本函数作为稳定入口 | `shell.open_layout` |
| `admin_sidebar` | `(active: str, user: dict, cfg, container=None) -> None` | 同上 | 无 | **v0.6.0 变更**：内部**委托 `nav.sidebar(..., show_admin=True)`**——管理端与问答端**共用同一套侧边栏** | `shell.open_layout` |
| `session_group_label` | `(updated_at: str) -> str` | `updated_at`：`session.updated_at`（ISO 字符串，秒精度） | 「今天」/「昨天」/「更早」 | **v0.6.0 新增**：空串 / 非法串 → 「更早」，不抛异常 | `nav._session_list` / `pages/sessions.py` |

### 6.6 `auth.register` —— 注册角色策略变更（v0.6.0）

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `auth.register` | `(db_path: str, username: str, password: str, role: str = "employee") -> dict` | `role`：角色，**默认 `employee`**；合法值 `admin` / `employee`（`VALID_ROLES`） | 新用户 dict（`id` / `username` / `role` / `created_at`） | **v0.6.0 Web 层策略变更**：Web 注册链路**固定传 `role="employee"`**，前端**不提供**角色选择控件（`pages/login.py` 无 selectbox，源码不含 `reg_role`）。**CLI 层 `user --register --role` 保持不变**——角色分配能力完全收归管理端「用户与权限」页。`username` / `password` 为空或 `role` 非法 → 抛 `ValueError`；用户名已存在（UNIQUE 冲突）→ 抛 `ValueError` | `pages/login.py`（Web）/ `main.py`（CLI） |

> **【安全】为什么改**：v0.5.2 的注册页有 `st.selectbox("角色", ["employee","admin"])`——**任何人可自助注册 admin 直通后台**，等于 RBAC（基于角色的访问控制）**前端失控**，属严重安全设计缺陷。v0.6.0 移除该下拉框，注册用户一律 `employee`，角色变更只在管理端进行。
>
> **回归防护（TC-051）**：① UI 层 selectbox 数为 0；② 库中角色恒为 `employee`；③ `inspect.getsource` 断言源码含 `role="employee"` 且不含 `reg_role`。

### 6.7 管理端页面侧接口（v0.6.0，**页面内私有函数，不进 db.py**）

> v0.6.0 管理端改版的辅助函数**全部是页面内私有函数（下划线前缀）**，**不新增 db.py 函数**——db 层保持不变，避免为纯展示需求改数据访问层。

| 接口 | 所在模块 | 签名 | 参数 | 返回值 | 边界 / 说明 |
|---|---|---|---|---|---|
| `_file_mtime` | `pages/admin/docs.py` | `(src: str) -> float \| None` | `src`：文档源路径 | 文件最后修改时间（Unix 时间戳） | **向量库无入库时间字段**，以源文件 mtime **近似**「上传时间」；文件不存在 / 取不到 → `None` |
| `_fmt_ts` | `pages/admin/docs.py` | `(ts) -> str` | `ts`：时间戳 | `YYYY-MM-DD HH:MM` 文本 | `ts` 为 `None` → 空串 |
| `_doc_rows` | `pages/admin/docs.py` | `(...) -> list[dict]` | 空间 / 可见性等上下文 | 行 dict 列表：`{src, name, ext, chunks, mtime, visible}` | `visible` 为 employee 角色是否可见 |
| `_upload_state` / `_run_upload` | `pages/admin/docs.py` | 页面内状态机 | 上传文件列表 | 上传进度状态（上传中 / 向量化中 / 完成 / 失败） | 状态持久化在 `st.session_state["upload_log"]`；**只给阶段状态，不给百分比**（Streamlit 无逐文件进度回调） |
| 角色变更写路径 | `pages/admin/users.py` | 经 `db.get_conn(db_path)` 直连 | `db_path` / `user_id` / `role` | 无 | 执行 `UPDATE user SET role = ? WHERE id = ?` + `conn.commit()` + `st.rerun()`；**db.py 零改动**。安全约束：**禁止把当前登录用户自己降级**（防自锁），触发时给提示 |
| 授权切换 | `pages/admin/users.py` | `db.set_visibility` / `db.remove_visibility` | `(db_path, source, "employee")` | 无 | 复用既有 db 接口 + `bootstrap.clear_graph_cache()`（BM25 语料缓存需随授权重建） |

> **设计系统复用**：`pages/admin/*.py` 的文件类型图标 / 权限标签 / 统计概览卡 / 状态胶囊 / 提示条**一律复用 `web.design` 已有函数**（`file_icon` / `file_permission_tag` / `stat_card` / `pill` / `tag` / `alert`）——`design.py` 本轮**不改签名**，页面只写业务结构。

### 6.8 v0.6.0 已删除 / 已变更的接口

| 接口 | 状态 | 说明 |
|---|---|---|
| `web.rail.rail` / `web.rail._link` | **已删除** | 活动栏（52px 竖条）整体移除——`src/web/rail.py` 已删文件。导航统一到 `web.nav.sidebar` |
| `web.shell.open_layout` | **签名不变，行为变更** | 仍是 `(active, user, cfg, side_kind="chat")` 上下文管理器，但**不再绘制三栏**（无活动栏列）——改为「原生 sidebar + 主区」两栏；`side_kind` 仅决定是否显示最近会话列表 |
| `web.shell.hide_native_sidebar` | **已删除** | 原生 sidebar 不再需要隐藏（v0.6.0 回到原生 sidebar 结构） |
| `web.theme.current_theme` / `set_theme` | **行为变更** | 缺省 / 非法值的回落目标由 `dark` 改为 `DEFAULT_THEME`（v0.6.0 起 = `light`） |
| `db.*`（会话管理相关） | **无删除、无签名变更** | v0.6.0 的 db 改动**仅新增** 5 个函数（§6.4）+ `list_sessions` 排序变更；**未删除或改动任何既有 db 函数签名** |

---

## 7 Web 表示层 v0.7.0 增量接口

> 本节描述 v0.7.0「前端第二轮精修」引入的**新增**与**变更**接口。**Python 函数级接口**（模块内部调用契约），非 HTTP 接口。
>
> **v0.7.0 口径变更**：① **设计令牌真正统一**（色彩 / 圆角 / 阴影 / 字体字号 / 动效全部收敛到 `theme._STRUCT` + `design.py` 常量）；② **重建全局布局框架**（48px 顶部栏 + 240px 侧边栏 + 流体内容区）；③ 新增 `web.feedback` 模块（Toast + 危险操作二次确认）。签名级细节见详细设计说明书 §1.10.3。

### 7.1 `web.theme` —— 结构令牌表与 `palette_css` 扩展（v0.7.0 变更）

#### 7.1.1 `_STRUCT` 结构令牌表（v0.7.0 新增）

> **定位**：结构令牌（圆角 / 阴影 / 字体 / 尺寸）**与主题无关**——深浅两套主题共用同一张表，单独成表以便 `palette_css` 统一渲染成 CSS 变量。**键**是 `_VAR_MAP` 用的「令牌键」，**值**是最终 CSS 字面量。

| 令牌键 | 值 | 对应 CSS 变量 | 说明 |
|---|---|---|---|
| `radius_card` | `8px` | `--radius-card` | 卡片 / 弹窗圆角 |
| `radius_comp` | `6px` | `--radius-comp` | 基础组件（按钮 / 输入框）圆角 |
| `radius_tag` | `4px` | `--radius-tag` | 标签圆角（拒绝圆润卡通感） |
| `shadow_1` | `0 1px 3px 0 rgba(0,0,0,.08)` | `--shadow-1` | 默认卡片轻量阴影 |
| `shadow_2` | `0 4px 12px 0 rgba(0,0,0,.10)` | `--shadow-2` | 悬浮态上浮一级 |
| `shadow_3` | `0 20px 48px 0 rgba(0,0,0,.18)` | `--shadow-3` | 模态框加重 |
| `font` | `Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif` | `--font` | 全站字体栈 |
| `topbar_h` | `48px` | `--topbar-h` | 全局顶部栏高度 |
| `sidebar_w` | `240px` | `--sidebar-w` | 侧边栏宽度（B 端标准） |
| `dur` | `180ms` | `--dur` | 动效时长（150–200ms 区间内）——**v0.7.0 实测坑**：`design.py` 大量引用 `var(--dur)`，漏登记会导致**整条 `transition` 声明失效** |
| `ease` | `cubic-bezier(0.16, 1, 0.3, 1)` | `--ease` | 缓动曲线（ease-out 变体）——同上 |

#### 7.1.2 `_VAR_MAP` 与 `palette_css` 扩展

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `_STRUCT` | `dict[str, str]` | — | 结构令牌表（**11 项**：9 项 + 动效 `--dur` / `--ease`） | **v0.7.0 新增**：与 `THEMES`（颜色令牌）**正交**——结构样式不随主题变 | `palette_css` |
| `_VAR_MAP` | `dict[str, str]` | — | CSS 变量名 → 令牌键映射（**29 项**） | **v0.7.0 扩展**：新增 11 个结构令牌键（`--radius-card` / `--radius-comp` / `--radius-tag` / `--shadow-1..3` / `--font` / `--topbar-h` / `--sidebar-w` / `--dur` / `--ease`） | `palette_css` |
| `palette_css` | `(theme: str \| None = None) -> str` | `theme`：主题名；`None` 取 `current_theme()` | `<style>:root{--bg:...;--radius-card:8px;...}</style>` 片段 | **v0.7.0 变更**：现在**同时渲染颜色令牌与结构令牌**——每个变量按「颜色令牌优先、结构令牌兜底」取值（`tokens[key] if key in tokens else _STRUCT[key]`）；结构部分**深浅两主题输出完全相同** | `bootstrap.inject_theme` |
| `streamlit_theme` | `(theme: str \| None = None) -> dict[str, str]` | 同上 | Streamlit 原生主题配置 dict | **v0.7.0 变更**：`font` 字段改用与 `--font` **同一套字体栈**（`Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`），保证原生组件与自绘内容字体一致 | `bootstrap.inject_theme` |
| `THEMES["light"]` | `dict[str, str]` | — | 令牌表 | **v0.7.0 变更**：底色 `#F8FAFC` / 面板 `#FFFFFF` / 次面板 `#F1F5F9` / 描边 `#E2E8F0`+`#CBD5E1` / 正文 `#1E293B` / 次级文字 `#64748B` / 弱化文字 `#94A3B8` / **主色 `#10B981`** / WARN `#F59E0B` / ERROR `#EF4444` / INFO `#10B981` | `palette_css` / `streamlit_theme` |
| `THEMES["dark"]` | `dict[str, str]` | — | 令牌表 | **v0.7.0 变更**：底色 `#0F172A` / 面板 `#1E293B` / 次面板 `#334155` / 正文 `#F1F5F9` / **主色 `#10B981`（与浅色相同）** | 同上 |
| `DEFAULT_THEME` | `"light"` | — | — | **不变**（v0.6.0 起默认浅色） | `current_theme` / `set_theme` |

> **品牌色统一（v0.7.0 P3）**：`THEMES["dark"]["green"] == THEMES["light"]["green"] == "#10B981"`——登录页与内页绿色**不得有色差**。这是 v0.6.0「两套主题主色必须不同」口径的**反向修订**（v0.6.0 的理由是「否则切换无视觉变化」；v0.7.0 认为品牌色应统一，改由底色 / 面板色体现切换差异）。

> **动效令牌（v0.7.0 实测坑，已修复）**：`design.COMPONENT_CSS` 大量使用 `var(--dur)` / `var(--ease)`——初版 `_STRUCT` 漏登这两项，浏览器中变量**无定义**会导致**整条 `transition` 声明失效**、过渡动画不生效。现已补登（`_STRUCT` 共 11 项），并由 `tests/test_web_v070.py::test_motion_tokens_registered` 守护（断言 `_STRUCT["dur"] == design.DUR` / `_STRUCT["ease"] == design.EASE`）。

### 7.2 `web.design` —— v0.7.0 新增 API 与 CSS 类

#### 7.2.1 新增 API

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `stat_card` | `(label: str, value, unit: str = "", hint: str = "", icon: str = "") -> str` | `label`：指标名；`value`：指标值（任意可转字符串类型）；`unit`：单位（可空）；`hint`：脚注（可空）；**`icon`（v0.7.0 新增，第 5 个参数）**：左侧图标内容（**可空字符串**） | 统计概览卡 HTML | `unit` / `hint` / `icon` 为空时对应节点**不渲染**；`icon` **原样插入**（不转义）——调用方须自行保证是可信的图标字符或安全 HTML | 管理端文档页 / 空间页 / 日志页概览卡 |
| `toast` | `(message: str, kind: str = "success") -> str` | `message`：提示文案；`kind`：`success` / `error` / `warn` / `info` | 右上角 Toast HTML（`div.toast-wrap` > `div.toast {kind}` > `span.t-dot` + 文案） | 文案经 `esc` 转义；`kind` 非法值 → 落到 `.toast` 基础样式（无状态点配色） | 页面内直接渲染（与 `web.feedback.render_toasts` 的浮层实现**等价**，前者返回字符串、后者直接写 session） |
| `empty_art` | `(kind: str = "doc") -> str` | `kind`：`doc`（文档）/ `chat`（会话）/ `search`（搜索） | **纯 SVG 线性插画** HTML 片段（72×72 视窗，16px 线性风格） | 未知 `kind` → **回落 `doc` 插画**（`arts.get(kind, arts["doc"])`，不抛异常）；SVG 用 `currentColor` 描边，由外层容器控制颜色 | 问答页欢迎态（`search`）/ 会话列表空态（`chat`）/ 文档空态（`doc`） |

> **`stat_card` 签名变更说明**：v0.6.0 的签名为 `(label, value, unit, hint)`；v0.7.0 在**末尾追加** `icon` 参数并给默认值 `""`——**向后兼容**，既有 4 参调用无需改动。`icon` 非空时渲染 `div.sc-icon`（`.stat-card .sc-icon` 的样式：左侧图标块）。

#### 7.2.2 v0.7.0 新增 CSS 类清单

> 以下类名在 `design.COMPONENT_CSS` 中定义，是 v0.7.0 各页面的样式挂钩点。**部分类目前置样式已备好但页面尚未渲染对应节点**（见括号标注）。

| CSS 类 | 用途 | 落地情况 |
|---|---|---|
| `.side-collapse` | 侧边栏**折叠开关**（28×28 图标钮，hover 变主色） | ✅ 已实现并被 `nav.sidebar` 的 `side_collapse` 按钮使用 |
| `.empty-art` | 空状态插画容器 | ⚠️ **实际类名为 `.empty-state` + `.es-art`**（`design.py` 中**没有** `.empty-art`）；插画本身由 `design.empty_art(kind)` 返回的 `<svg>` 承担 |
| `.msg-actions` | 消息 **hover 操作条**容器（默认 `opacity: 0`，hover 显现） | ✅ 已实现（`chat.py` 的 `_msg_html` 渲染 4 个 `.ma-btn`） |
| `.cite-block` | 引用来源**可折叠灰卡**（`<details>` + `<summary class="cite-title">`） | ✅ 已实现（`chat.py` 渲染 `<details class="cite-block">`） |
| `.sp-check` | 空间卡**左上角对勾**（20×20 圆形主色徽标） | ⚠️ 样式已备好，**`pages/admin/spaces.py` 未渲染该节点**（该页本轮未升级；选中态绿边框 `.space-card.on` 已实现） |
| `.toast` / `.toast-wrap` / `.toast.success` / `.toast.error` / `.toast.warn` / `.toast.info` / `.toast .t-dot` | 右上角 Toast 浮层（`toast-wrap` 固定定位 + `pointer-events:none`；四种状态点配色；`toastIn` 入场动画） | ✅ 已实现（`web/feedback.py` 与 `design.toast` 共用；**已接入**问答页、侧栏会话操作、文档管理页） |
| `.stat-card .sc-icon` | 统计卡**左侧图标**块 | ✅ 已实现并**已启用**（`pages/admin/docs.py` 的 4 张概览卡传入 📄 / 🧩 / 💬 / ⚡） |
| `.upload-zone .uz-icon` | 上传区**图标**（24px 主色） | ✅ 已实现并**已启用**（`pages/admin/docs.py` 渲染 `⬆`） |

#### 7.2.3 v0.7.0 排版与尺寸常量（`design.py`）

| 常量 | 值 | 说明 |
|---|---|---|
| `FONT_H1` / `FONT_H2` / `FONT_BODY` / `FONT_AUX` | `16px` / `14px` / `14px` / `12px` | **四级字号**（v0.6.0 的 `FONT_TITLE` / `FONT_SUB` / `FONT_BODY` 13px / `FONT_AUX` 已重命名并重取值） |
| `LINE_H1` / `LINE_H2` / `LINE_BODY` / `LINE_AUX` | `24px` / `22px` / `20px` / `18px` | 配套行高（**字号与行高成对使用**） |
| `TOPBAR_H` / `SIDEBAR_W` | `48px` / `240px` | 全局顶部栏高度 / 侧边栏宽度 |
| `CONTENT_W` / `CONTENT_W_CHAT` | `1200px` / `900px` | 管理页 / 问答页内容区最大宽度 |
| `DUR` / `EASE` | `180ms` / `cubic-bezier(0.16, 1, 0.3, 1)` | 动效时长与缓动（ease-out 变体） |
| `LEVEL_COLORS` | primary `#10B981` / info `#10B981` / warn `#F59E0B` / error `#EF4444` / muted `#64748B` / blue `#3B82F6` | 语义色。**v0.7.0 键名变更**：v0.6.0 的 `success` → `info`、`warning` → `warn`、`danger` → `error`（与 `theme` 的 `--warn`/`--err` 口径对齐），**蓝 `#3B82F6` 为新增**（employee 角色标签用）；`primary` 值由 `#1677ff` 改 `#10B981` |
| `FILE_TYPES` | md→Markdown / txt→纯文本 / pdf→PDF / docx→Word | 文件类型元数据表（图标字符由「单字母 + 箭头」改为「MD / TXT / PDF / W」两字母式） |

> ⚠️ **兼容性提示**：v0.7.0 **重命名**了 `design.py` 的排版常量（`FONT_TITLE`→`FONT_H1`、`FONT_SUB`→`FONT_H2`、`FONT_BODY` 13px→14px、`FONT_AUX` 保留）与语义色键名（`success`→`info`、`warning`→`warn`、`danger`→`error`），并**删除了** `RADIUS` / `RADIUS_LG` / `RADIUS_PILL` 三个圆角常量（改由 `theme._STRUCT` 的 `--radius-*` 承担）。**页面侧引用这些旧常量的地方需同步改名**。

### 7.3 `web.feedback` —— 操作反馈与确认（v0.7.0 新增模块）

> **职责**：提供两类企业级反馈能力——**Toast**（右上角浮层提示，不打断用户操作流）与**危险操作二次确认**（`st.dialog` 弹窗）。
>
> **实现原理**：Streamlit 没有全局 Toast 组件——用「**session 暂存 + 页面顶部渲染**」模拟：业务代码调 `notify("已删除", "success")` 写入 session，页面在下一轮渲染时把待发 Toast 画成固定定位的浮层并**清空队列**。

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `notify` | `(message: str, kind: str = "success") -> None` | `message`：提示文案；`kind`：`success` / `error` / `warn` / `info` | 无（**写 session**：`st.session_state["toast_queue"]` 追加 `{"message", "kind"}`） | 队列**不存在时自动建**（`setdefault`）；`kind` 非法值不校验（渲染时落到基础样式）；**同名提示不去重** | 业务动作（新建会话 / 清空对话 / 置顶 / 删除会话） |
| `render_toasts` | `() -> None` | 无 | 无（**渲染副作用**：把队列画成右上角浮层，**并清空队列**） | 队列为空 / 不存在 → **直接返回，不渲染任何 DOM**；渲染后 `st.session_state["toast_queue"] = []` | `shell.open_layout`（每页统一挂载） |
| `request_confirm` | `(title: str, detail: str, confirm_label: str = "确认", danger: bool = True) -> None` | `title`：弹窗标题；`detail`：补充说明（**会带 HTML 渲染，调用方自行转义**）；`confirm_label`：确认按钮文案；`danger`：`True` 用危险色（红）确认钮 | 无（**写 session 标记 `_confirm_req`** = `{title, detail, label, danger}`，然后 `st.rerun()`） | **内部会触发 `st.rerun()`**——**不可在已 rerun 的回调里再调**；`detail` **不自动转义**（含 HTML 时由调用方负责） | 危险操作发起处（如 `nav._session_ops` 的删除会话） |
| `confirm_dialog` | `(title: str, detail: str, confirm_label: str = "确认", danger: bool = True) -> None` | 同上 | 无（**弹窗**） | 装饰器 `@st.dialog("请确认操作", width="small")`；用户点「取消」→ **不写任何标记**（`_confirm_ok` 保持假）；点「确认」→ 写 `st.session_state["_confirm_ok"] = True` 并 `st.rerun()` | `maybe_dialog`（页面侧） |
| `consume_confirm` | `() -> bool` | 无 | **`True` = 用户已确认**；`False` = 未确认 / 已取消 | **消费即清零**：读到 `True` 时把 `_confirm_ok` 置回 `False` 并 `pop` 掉 `_confirm_req`；**返回 `True` 后不可重复消费** | 业务执行处（如 `nav._session_list` 的删除会话分支） |
| `maybe_dialog` | `() -> None` | 无 | 无（**渲染副作用**：有请求就弹确认框） | 仅当 `_confirm_req` 存在**且** `_confirm_ok` 为假时弹窗；**应在页面顶部调用** | `shell.open_layout`（每页统一挂载） |

> **调用时序（三步协议）**：
> ① 危险操作按钮 → `feedback.request_confirm(...)`（写标记 + rerun）；
> ② 页面顶部 `feedback.maybe_dialog()` 检测到标记 → 弹 `st.dialog` 确认框；
> ③ 用户点确认 → 写 `_confirm_ok` → 业务侧调 `feedback.consume_confirm()` 返回 `True` → **执行真正的删除等操作**。

### 7.4 `web.nav` —— 顶部栏与内容区宽度（v0.7.0 变更）

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `topbar` | `(user: dict, cfg, space: str = "") -> None` | `user`：登录用户（取 `username` 首字母做头像、`role` 做副标题）；`cfg`：应用配置（**备用**）；`space`：当前知识库空间名（**空串则不渲染空间胶囊**） | 无（**渲染副作用**） | **v0.7.0 新增**：渲染 **48px 全局顶部栏**——左 Logo + 产品名 → 中全局搜索（**占位**）→ 右空间胶囊 / 主题切换钮 / 用户头像菜单。**用户信息由侧边栏底部迁至此**。内部用 `st.container(key="topbar")` 取 `.st-key-topbar` 钩子 + CSS `position: fixed` 自绘 | `shell.open_layout` |
| `CONTENT_W` | `"1200px"` | — | — | **v0.7.0 新增常量**：管理表格页内容区最大宽度 | `shell.open_layout` / 测试断言 |
| `CONTENT_W_CHAT` | `"900px"` | — | — | **v0.7.0 新增常量**：问答页内容区最大宽度（**符合阅读视线**） | 同上 |
| `sidebar` | `(active: str, user: dict, cfg, show_admin: bool = True) -> None` | 同 v0.6.0 | 无 | **v0.7.0 行为变更**：① 选中态改「**2px 绿条 + 浅绿背景**」（原 3px + 实心绿底）；② 新增**折叠开关**（`key="side_collapse"`，写 `st.session_state["sidebar_collapsed"]`）；③ 底部**用户卡保留但信息简化**（主信息已迁顶栏，只留退出登录 + 分隔线） | `bootstrap.sidebar` / `bootstrap.admin_sidebar` |
| `NAV_ITEMS` / `ADMIN_KEYS` | 同 v0.6.0 | — | — | **不变** | `sidebar` / 测试断言 |

### 7.5 `web.shell.open_layout` —— 职责扩展（v0.7.0 变更）

| 接口 | 签名 | 参数 | 返回值 | 变更说明 | 调用方 |
|---|---|---|---|---|---|
| `open_layout` | `(active: str, user: dict, cfg, side_kind: str = "chat") -> None`（上下文管理器，`yield` 主区容器） | `active`：当前页键；`user`：登录用户；`cfg`：应用配置；`side_kind`：`chat`（问答端，显示最近会话）/ `admin`（管理端，不显示） | `yield` 出主区容器 | **v0.7.0 签名不变，职责扩展 4 项**：① **渲染全局顶部栏**（`nav.topbar(user, cfg, space=...)`，空间名取 `st.session_state["collection_name"]` 或 `cfg.collection_name`）；② **渲染 Toast**（`feedback.render_toasts()`）；③ **渲染危险操作确认框**（`feedback.maybe_dialog()`）；④ **覆写 `--content-w`**（按 `side_kind` 选 `nav.CONTENT_W_CHAT`（900px）/ `nav.CONTENT_W`（1200px），以 `<style>:root{--content-w:...}</style>` 注入）。另**新增**：用 `<script>` 给 `[data-testid="stSidebar"]` 写 `data-collapsed` 属性（收起态由 CSS 把宽度归零） | 所有页面脚本 |

> **为什么用「覆写 `:root` 变量」而不是给容器加类名**：Streamlit 一次只渲染一个页面，故按页注入变量即可；加类名**无法命中** `.stMainBlockContainer`（它不是我们的后代），故改用变量覆写。

### 7.6 技术实现约束（v0.7.0 实战，写代码前必读）

| 约束 | 说明 |
|---|---|
| **① Streamlit 组件不可被 HTML 标签包裹** | `st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div——**标签被丢弃、widget 掉出容器**（v0.6.0 已踩过的坑）。**正确做法**：markdown **只画纯装饰**，组件样式用 CSS 选择器作用于其所在容器。**v0.7.0 的新解法**：用 **container key** 拿稳定的钩子——`st.container(key="topbar")` → `.st-key-topbar`；`st.container(key="login_card")` → `.st-key-login_card`（登录页左右分栏即由此实现） |
| **② 自绘 fixed 顶栏要处理 `stHeader` 遮挡** | Streamlit 自带的 `[data-testid="stHeader"]` 是 **fixed 顶层元素**，会**盖住**自绘顶部栏——点击主题钮时 `elementFromPoint` 命中 header，**按钮收不到事件**。**解法**：`[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }` + `[data-testid="stHeader"] * { pointer-events: none !important; }`，并把顶栏 `z-index` 提到 `9999` |
| **③ 表格列对齐必须用同权重 `st.columns`** | 表头与数据行**必须用同一套列权重**（如 `W = [0.5, 3.4, 0.9, 1.4, 1.5, 0.8]`）——Streamlit 两侧按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），故**天然严格对齐**。**不要**用 HTML `<table>` 与 `st.columns` 混排（数据列与表头必然错位——v0.5.2 的已知缺陷） |
| **④ 字体栈需两处同步** | 自绘内容走 `--font`；**Streamlit 原生组件**（聊天输入框、滚动条等）走 `theme.streamlit_theme()` 的 `font` 字段——两处须用**同一套字体栈**，否则原生组件与自绘内容字体不一致 |
| **⑤ 主色深浅同值时的切换观感** | v0.7.0 P3 让深浅两主题**主色相同**（品牌统一）——切换主题时**视觉差异只体现在底色 / 面板色 / 文字色**，切换按钮本身靠图标（☀/🌙）表达当前态 |

---

## 8 前后端分离 API 规范（v1.1 演进）

> 依据《前后端分离演进方案-architecture-evolution.md》。业务内核原样复用；JWT 承载演进为 `Authorization: Bearer`（双形态共用 `auth_jwt`，令牌互认）。全量接口离线可测（httpx TestClient + 离线 fixture）。
> **✅ v1.2**：Streamlit 已移除，`auth_jwt` 权威实现归一 `src/api/auth_jwt.py`——「双形态互认」历史化，唯一 Web 形态为 FastAPI :8000 + Vue SPA。

### 8.1 REST 接口清单

| 接口 | 方法 | 鉴权 | 请求 | 响应 | 对应功能 |
|---|---|---|---|---|---|
| `/api/auth/login` | POST | 无 | `{username, password}` | `{token, user:{id,username,role}}` | FR-027 |
| `/api/auth/register` | POST | 无 | `{username, password}` | `{token, user}`（角色固定 employee） | FR-027 |
| `/api/chat` | POST | Bearer | `{question, thread_id}` | **SSE 流式**（见 8.2） | FR-030/011 |
| `/api/sessions` | GET | Bearer | `?limit=`（默认 20，钳制 1..500；v1.5） | `[{id, title, turns, updated_at}]`（user_id 过滤） | FR-033/014 |
| `/api/sessions/{id}/history` | GET | Bearer | — | `[{question, answer, refused, citations}]`；**v1.9.7 归属校验**：会话不存在，或 employee 请求他人会话 → **404「会话不存在或无问答记录」**（与列表 user_id 过滤同口径，不泄露存在性）；admin 可读全量 | FR-014/021 |
| `/api/sessions/{id}/fork` | POST | Bearer（v1.10.0） | `{turns?: int}`（缺省复制全部；<1 或大于总轮数 400） | `{session_id, title, copied_turns}`——**会话分叉（对齐 WeKnora session_fork）**：复制前 N 轮 qa_record 为新会话（归属 = 分叉者，标题加「（分支）」后缀）；归属校验同 history（越权/不存在 404）；多轮上下文在分叉会话首轮续聊时由 chat 链路自动播种（见 8.2.2） | 复刻 WeKnora 三期 |
| `/api/sessions/search` | GET | Bearer（v1.10.0） | `?q=`（空词 400） | `[{turn_id, session_id, session_title, question, snippet, refused, created_at}]`——**问答内容搜索（对齐 WeKnora messages/search）**：question/answer LIKE 匹配按时间倒序，answer 截 80 字摘要；非 admin 仅本人 | 复刻 WeKnora 三期 |
| `/api/usage/summary` | GET | Bearer（v1.10.0） | `?days=30&all=false` | `{totals: {turns, with_tokens, prompt_tokens, completion_tokens, total_tokens, avg_duration_ms}, by_route: [...], by_day: [...]}`——**消息用量统计（对齐 WeKnora message_usage）**：默认本人口径；admin 传 `all=true` 全量（非 admin 403）；token 三列上游未上报存 NULL 不计入合计 | 复刻 WeKnora 三期 |
| `/api/docs/preview-split` | POST | Bearer+admin（v1.11.0） | multipart `file`（.md/.txt/.pdf/.docx） | `{count, params: {chunk_size, chunk_overlap, question_enhanced}, chunks: [{chunk_index, section, preview(≤160字)}], truncated}`——**切分预览（对齐 WeKnora chunker/preview）**：当前参数实际切分但**不入库不向量化**；最多返回 50 片；不支持格式 400 | 复刻 WeKnora 四期 |
| `/api/docs/{source}/refresh-meta` | POST | Bearer+admin（v1.11.0） | — | `{summary, tags}`——重新生成文档摘要标签（同步）；离线 400；doc_meta 无此行 404 | 复刻 WeKnora 四期 |
| `/api/agents/type-presets` | GET | Bearer（v1.11.0） | — | `{presets: [{id, name, desc, config}]}`——**智能体类型预设（对齐 WeKnora agent_type_presets）**：5 预设（fast-qa / deep-reasoning / strict-kb / data-analyst / web-assistant），config 键 ⊆ POST /api/agents 白名单（测试断言防漂移）；前端创建表单一键播种 | 复刻 WeKnora 四期 |
| `/api/automations` | GET/POST | Bearer+admin（v1.12.0） | GET —；POST `{name, agent_id?, question, schedule_type: daily/interval, daily_time?, interval_minutes?}` | GET 列表（含 runs 计数与最近运行状态）；POST 新建——name/question 非空、agent_id 存在、daily 需合法 HH:MM、interval 需 5–1440（Pydantic 范围违约 422、业务校验 400） | 自动化任务（对齐 WeKnora automations） |
| `/api/automations/{id}` | PATCH/DELETE | Bearer+admin（v1.12.0） | PATCH 部分字段同 POST | PATCH `{updated}`；DELETE 级联删运行记录 `{deleted}`；404 不存在 | 自动化任务 |
| `/api/automations/{id}/run` | POST | Bearer+admin（v1.12.0） | — | `{status: done, session_id, route}`——**立即执行**（同步，回答生成需数秒）；产物即普通会话（thread_id=`auto-{id}-{ts}`，标题 `⏰ 名称 MM-DD HH:MM`）；失败 500 带原因 | 立即执行 |
| `/api/automations/{id}/runs` | GET | Bearer+admin（v1.12.0） | — | `[{status, session_id, route, answer_preview, error, duration_ms, started_at, finished_at}]`（最近 50） | 运行历史 |
| `/api/notifications` | GET | Bearer（v1.12.0） | — | `{unread, items: [{id, type, title, body, read, created_at}]}`（本人，未读优先） | 通知中心（对齐 WeKnora notifications） |
| `/api/notifications/read-all` | POST | Bearer（v1.12.0） | — | `{marked}` 全部置读 | 通知中心 |
| `/api/notifications/{id}/read` | POST | Bearer（v1.12.0） | — | `{read: true}`；非本人/不存在 404 | 通知中心 |
| `/api/favorites` | GET/POST | Bearer（v1.12.0） | POST `{target_type: 'session', target_id}` | GET 本人收藏（JOIN 会话 title/turns/updated_at，孤儿自动清理）；POST 幂等（`{id, created}`）；employee 收藏他人会话 **404**（不泄露存在性） | 会话收藏（对齐 WeKnora user/favorites） |
| `/api/favorites/{id}` | DELETE | Bearer（v1.12.0） | — | `{deleted: true}`；非本人/不存在 404 | 会话收藏 |
| `/api/mcp-services` | GET/POST | Bearer+admin（v1.13.0） | GET `?enabled=1`（智能体编辑选择用）；POST `{name, description?, transport, command?, args?, url?, env_vars?}` | GET 列表（**env_vars 值脱敏为 `***`**）；POST 新建——stdio 需 command / 远程需 URL / 同名 400 | MCP 服务注册中心（对齐 WeKnora mcp-services） |
| `/api/mcp-services/{id}` | PATCH/DELETE | Bearer+admin（v1.13.0） | PATCH 同 POST；DELETE — | DELETE 被智能体引用 → **400**（提示先解绑）；否则 `{deleted}` | MCP 服务 |
| `/api/mcp-services/{id}/check` | POST | Bearer+admin（v1.13.0） | — | **真实连接测试**：MultiServerMCPClient 按配置连接 → 列工具 → `{status: ok, tools: [{name, description}]}` 落库；失败 `{status: failed, error}` | 连接测试与工具发现 |
| `/api/mcp-services/{id}/tools` | GET | Bearer+admin（v1.13.0） | — | 最近一次测试的工具清单（不重连）；未测试 409 | 工具清单 |
| `/api/search-providers` | GET/POST | Bearer+admin（v1.13.0） | POST `{name, provider, api_key, base_url}` | CRUD（**api_key 永不回显**，`key_configured` 布尔；PATCH 空 key = 保留旧值） | 联网搜索提供商（对齐 WeKnora web-search-providers） |
| `/api/search-providers/types` | GET | Bearer+admin（v1.13.0） | — | `{types: [{id, name, desc, implemented}]}`——执行器矩阵（tavily 已实现 / serpapi·bing 预留） | 提供商类型 |
| `/api/search-providers/{id}/default` | POST | Bearer+admin（v1.13.0） | — | `{default: true}`（事务内清其他 is_default） | 设为默认 |
| `/api/search-providers/{id}/test` | POST | Bearer+admin（v1.13.0） | — | **真实连通性测试**（Tavily `query=ping`）→ ok/failed 落库；未实现执行器 400；无 Key failed 不发网络请求 | 连通性测试 |
| `/api/docs`（v1.11.0 扩展） | GET | Bearer | — | 行新增 `summary`（NULL=未生成）/ `tags`（[] =未生成）——入库后台 LLM 生成（对齐 WeKnora auto_tag / knowledge_profiles） | 摘要标签展示 |
| `/api/docs/{source}/detail`（v1.11.0 扩展） | GET | Bearer | — | 新增 `summary` / `tags`；前端详情面板「AI 摘要」区块 | 摘要标签展示 |
| `/api/docs/{source}/chunks`（v1.11.0 扩展） | GET | Bearer | — | 切片行新增 `questions`（list，未生成/旧索引为 []）——切片抽屉展示该切片能回答的问题 | 问题增强展示 |
| `/api/docs` | GET | Bearer | — | `[{source, chunks, mtime, visible}]`（按可见性） | FR-031/008 |
| `/api/docs` | POST | Bearer+admin | multipart 文件 | `{added, updated, created}` | FR-031/006 |
| `/api/docs/{source}` | DELETE | Bearer+admin | — | `{deleted}` | FR-031/007 |
| `/api/admin/users` | GET | Bearer+admin | — | `[{id, username, role, visible_docs}]` | FR-028 |
| `/api/admin/spaces` | GET | Bearer+admin | — | `[{name, docs, chunks, is_default}]` | FR-036 |
| `/api/admin/logs` | GET | Bearer+admin | `?level=` | `[{time, level, module, message}]` | FR-037 |
| `/api/artifacts` | GET | Bearer（v1.6） | — | `[{source, name, type, count, sections, last_time, from_sessions, session_ids}]`（按 qa_record.citations 聚合派生，不建新表；admin 全量 / 员工仅本人 user_id） | 产物沉淀 |
| `/api/tools` | GET | Bearer（v1.6/v1.8.2） | — | `{groups: [{key, name, desc, enabled, tools: [{name, desc}]}]}`（local = agent/tools.py 注册表；mcp = config.mcp_command 状态，只读；**skills = agent/skills.py 的 SKILLS 同源下发**，name 为中文技能名、desc 形如 `id：描述`） | 工具清单（工具箱页三组） |
| `/api/docs/chunk` | GET | Bearer（v1.7） | `?source=&chunk_index=` | `{source, chunk_index, section, content}`；不可见 404、旧版索引（无 chunk_index 元数据）返回 404 由前端降级提示 | 引用切片原文浮层 |
| `/api/docs/reindex` | POST | Bearer+admin（v1.7） | `{source}` | `{ok, task_id}`（BackgroundTasks 重索引，原路径优先回退 data_dir/文件名） | 文档重索引队列 |
| `/api/docs/folders` | GET/POST | Bearer / Bearer+admin（v1.7） | POST `{name, parent_id?}` | GET `[{id, name, parent_id, doc_count}]`；POST `{id, name, parent_id}` | 文件夹树 |
| `/api/docs/folders/{id}` | PATCH/DELETE | Bearer+admin（v1.7） | PATCH `{name?}` | PATCH `{ok}`；DELETE `{ok}`（子文件夹上提 + 文档归 NULL） | 文件夹树管理 |
| `/api/docs/move` | POST | Bearer+admin（v1.7） | `{source, folder_id}` | `{ok}`（folder_id=null 归未分类）；**v1.9.7 目标校验**：folder_id 非空但文件夹不存在 → **400「目标文件夹不存在」**；source 无 doc_meta 行 → 404 | 文档归类 |
| `/api/docs/{source}/chunks` | GET | Bearer（v1.7） | — | `{origin: "sqlite"\|"legacy", items: [{id, chunk_index, section, content, content_hash, chroma_id}]}`（优先 SQLite chunk 表，无则 Chroma 回读） | 切片抽屉 |
| `/api/chunks/{id}` | PUT | Bearer+admin（v1.7） | `{content}` | `{ok, changed}`（内容未变 changed=false 跳过重嵌入；变更则 SQLite 更新 + Chroma delete/add 同 chroma_id） | 切片编辑重嵌入 |
| `/api/tasks` | GET | Bearer+admin（v1.7） | — | `[{id, action, status, error, stages, created_at, finished_at}]`（stages 时间线 JSON 反序列化） | 任务中心 |
| `/api/spaces` | GET | Bearer+admin（v1.9） | — | `[{key: shared\|private, name, desc, doc_count, chunk_count, section_count, updated_at, is_default}]` | 知识库空间统计 |
| `/api/spaces/{key}/docs` | GET | Bearer+admin（v1.9） | key ∈ `shared`\|`private`，非此 400 | `[{source, name, ext, size, chunks, sections, visible, indexed_at}]`（shared=已授权员工可见；private=其余） | 空间内文档列表 |
| `/api/spaces/{key}/docs` | POST | Bearer+admin（v1.9） | multipart `file` | `{added, chunks, source, visible}`；shared 上传后自动授权 employees，private 自动收回授权 | 空间内上传 |
| `/api/spaces/{key}/docs/{source}/visibility` | POST/DELETE | Bearer+admin（v1.9，v1.41.0 语义收敛） | — | `{visible}`；source 不在索引 404；**v1.41.0 起：POST = 放入 `{key}` 空间、DELETE = 移出；`key=shared` 时 POST 即发布（写入 `doc_visibility` 的 `role=employee` 行）、DELETE 即撤回（删除该行，文档回草稿区），`key=private` 时相反**；写入统一经 `src/document/visibility.py`（`publish_on_ingest` / `apply_visibility`），参数路径为 `{key}/docs/{source:path}/visibility`（source 可含 `/`） | 发布 / 撤回 |
| `/api/docs/{source}/detail` | GET | Bearer（v1.9） | — | `{source, name, ext, size, chunks, sections, visible, status, indexed_at, error}`；员工越权 404 | 文档详情面板 |
| `/api/docs/{source}/file` | GET | Bearer+admin（v1.9） | — | 原文下载（`FileResponse`）；仅 `data_dir` 内文件，否则 404 | 文档下载 |
| `/api/retrieval/defaults` | GET | Bearer（v1.9） | — | `{defaults: {retrieval_mode, top_k, hybrid_candidate_k, refuse_threshold, rerank_refuse_threshold, chat_temperature}, ranges, offline, mode_locked}`（与 `Config` 同源下发，前端不硬编码） | 检索参数面板默认值 |
| `/api/memories` | GET | Bearer（v1.7） | — | `[{id, content, status, source_session_id, created_at}]`（仅本人） | 长期记忆 |
| `/api/memories/{id}/confirm` | POST | Bearer（v1.7） | — | `{ok}`（pending→confirmed，归属隔离） | 记忆确认流 |
| `/api/memories/{id}` | PATCH/DELETE | Bearer（v1.7） | PATCH `{content?}` 或 `{status?}` | `{ok, status?}`（越权 404） | 记忆编辑/删除 |
| `/api/models` | GET | Bearer（v1.7） | — | `{chat, embed, rerank: {name, provider, key_configured}, retrieval: {...}, configs: [...]}`（v1.8 追加 configs=第三方模型配置列表，脱敏） | 模型目录 |
| `/api/model-configs` | GET | Bearer（v1.8） | — | `[{id, name, provider, base_url, model_name, temperature, is_default, key_configured, creator_id, created_at}]`（**api_key 永不回显**，仅 `key_configured` 布尔） | 第三方模型列表 |
| `/api/model-configs/effective` | GET | Bearer（v1.8.5） | — | `{source: db/env/none/offline, config?: {id,name,model_name,base_url,key_configured}, env: {model,base_url,key_configured}, warnings: []}` | 当前实际生效的对话模型来源（与 chat.py 优先级链同口径；默认行缺 Key / 无任何配置时返回可读告警） |
| `/api/model-configs` | POST | Bearer+admin（v1.8） | `{name, base_url, model_name, api_key?, provider?, temperature?, is_default?}` | `{ok, id}`；name/base_url/model_name 必填 400；**v1.8.5 字段校验**：含 `?`（编码损坏）/ 控制字符 / 超长 → 400；base_url 必须 `http(s)://` 且无空白；api_key 内部空白 → 400；is_default=true 自动清其他行默认 | 新建模型配置 |
| `/api/model-configs/{id}` | PATCH | Bearer+admin（v1.8） | `{name?, base_url?, model_name?, api_key?, temperature?, is_default?}` | `{ok}`；api_key 为 None 或 '' 表示**保留旧 Key**；404 无此配置；字段校验口径同 POST（v1.8.5） | 编辑模型配置 |
| `/api/model-configs/{id}` | DELETE | Bearer+admin（v1.8） | — | `{ok}`；404 无此配置 | 删除模型配置 |
| `/api/model-configs/test` | POST | Bearer+admin（v1.8.1；**v1.19.5 判定加固**） | `{base_url, model_name, api_key?, config_id?}`（api_key 省略时按 config_id 回读库内 Key，不回显） | 成功 `{ok: true, latency_ms, reply, finish_reason, max_tokens, base_url, hint?}`；**正文为空一律 502**（即使上游 HTTP 200，错误文案含 `finish_reason` 与 `max_tokens`）；网关/鉴权/模型名失败 502；base_url 404 自动补 `/v1` 重试一次。token 预算取 `model_test_max_tokens`（默认 512，可 `MODEL_TEST_MAX_TOKENS` 覆盖，低于 512 自动夹紧） | 模型配置真实连通性测试 |
| `/api/agents` | GET | Bearer（v1.8.3） | — | 行含 **20 项配置**：`id/name/description/icon/prompt/bindings/is_builtin/creator_id/created_at` + `mode/agent_type/model_config_id/temperature/top_p/max_tokens/history_rounds/welcome_message/recommended_questions/kb_enabled/strict_kb/web_search/attachment_enabled/tools/mcp_servers/skills/long_term_memory/enabled/sort_order`（内置 4 行在前：快速问答/深度推理/知识库问答/数据分析师；GET 幂等触发种子 + 老库缺列 ALTER 补齐） | 智能体列表 |
| `/api/agents/catalog` | GET | Bearer（v1.8.2） | — | `{modes, agent_types, tools, skills, mcp_transports}`（modes=fast/reasoning；agent_types=rag/web/hybrid；tools 取 `TOOL_CATALOG`、skills 取 `SKILLS`——与工具箱同源；mcp_transports=stdio/sse/streamable_http） | 配置面板能力目录 |
| `/api/agents` | POST | Bearer+admin（v1.8.4；**v1.13.0 mcp_servers 支持 `{service_id}` 注册表引用**） | `{name, description?, icon?, prompt?, bindings?, mode?, agent_type?, model_config_id?, temperature?, top_p?, max_tokens?, history_rounds?, welcome_message?, recommended_questions?, kb_enabled?, strict_kb?, web_search?, attachment_enabled?, tools?, mcp_servers?, skills?, long_term_memory?, enabled?, sort_order?}` | 行 dict；name 空 400；`mode`/`agent_type` 非法 400；model_config_id 不存在 400；tools/skills 含未注册 id 400；mcp_servers 中 stdio 缺 command 400；`strict_kb`（v1.8.3）严格库模式：检索未达重排阈值 0.50 时直接返回「该智能体仅依据企业知识库作答」的拒答文案，**不做通用知识兜底、也不转全网搜索**；**类型×联网联动（v1.8.4）**：`agent_type=web/hybrid` 必须 `web_search=true`，否则 400 | 新建智能体 |
| `/api/agents/{id}` | PATCH | Bearer+admin（v1.8.4） | 同 POST，仅传需变更字段 | `{updated: true}`；**空 body 400**（防止误清空配置）；校验口径同 POST，且**用库中现值合并后再校验**（v1.8.4：只改 `agent_type=web` 或只关 `web_search` 均会被拦）；内置行**允许编辑**（对齐 WeKnora 内置可改不可删）；404 无此行 | 编辑智能体 |
| `/api/agents/{id}` | DELETE | Bearer+admin（v1.8.2） | — | `{deleted: true}`；内置行 **400**「内置智能体不可删除」；404 无此行 | 删除智能体 |
| `/api/chat`（v1.8 扩展） | POST | Bearer | `{question, thread_id, model_id?, agent_id?, mention_sources?, attachments?, params?}` | SSE（见 8.2）；`model_id` 指定第三方配置（400 不存在），否则非离线时回退**默认行**；`agent_id`（StageB）注入智能体人设并按 bindings 收窄检索（400 不存在）；`mention_sources`（StageC）@ 文档 source 列表，与可见性/智能体绑定取交集后限定检索，**v1.9.8 起不存在 / 用户不可见的 source 显式 400「引用文档不存在或不可见」**（统一文案不回显具体 source，防探测；修复前静默过滤、交集空后默认链路转联网）；`attachments`（StageD）`[{id, name}]` 引用上传附件——编入编号资料（source=附件名，引用照常标注，**v1.9.8 起附件片段带「（用户附件）」标记 + 引用明细 `attachment` 字段**），检索未命中/低分时仍强制 kb 以附件作答；id 失效/过期 400；`params`（v1.9）检索参数白名单校验（违规 400） | 对话模型/智能体/@限定/附件/检索参数 |
| `/api/chat/attachments` | POST | Bearer（v1.8 StageD） | multipart `file`（.md/.txt/.pdf/.docx） | `{id, name, chars, preview}`；不支持格式 400；**进程内存态 1 小时过期**（不入库、重启即清），上传后以返回 id 引用于 `/api/chat` 的 attachments | 对话附件上传解析 |
| `/api/wiki/pages` | GET | Bearer（v1.7） | — | `[{id, title, slug, status, links, updated_at}]`（全员可读） | Wiki 列表 |
| `/api/wiki/pages/{id}` | GET | Bearer（v1.7） | — | `{id, title, content_md, status, error, sources}`；404 无此页 | Wiki 阅读 |
| `/api/wiki/generate` | POST | Bearer+admin（v1.7） | `{sources: [文件名], title?}` | `{id, status: "generating"}`（BackgroundTasks：collect_docs_text→LLM 生成 `[[链接]]`（prompt 注入既有页面标题，v1.7.1 只允许引用真实标题）→parse_wiki_links 建边；失败落 failed+error） | Wiki 生成 |
| `/api/wiki/pages/{id}/retry` | POST | Bearer+admin（v1.7） | — | `{ok}`（generating 状态 409 拒绝） | Wiki 重试 |
| `/api/wiki/graph` | GET | Bearer（v1.7） | — | `{nodes: [{id, title, status}], edges: [{src, dst}]}`（wiki_edge JOIN 双端标题） | 知识图谱 |

### 8.2 SSE 流式协议（`POST /api/chat`）

```
Content-Type: text/event-stream
event: token
data: {"delta": "试用期不超过六"}

event: token
data: {"delta": "个月"}

event: stage
data: {"stage": "rewrite", "status": "done"}

event: stage
data: {"stage": "retrieve", "status": "running"}

event: final
data: {"route": "kb", "answer": "…", "score": 0.9993,
       "citations": [{"no": 1, "source": "…", "section": "…", "chunk_index": 6,
                      "attachment": false, "score": 0.99, "kind": "kb"}]}
```

- 逐块：`event: token`，`data: {delta}`（来自 `stream_answer` 的 messages 通道流式增量）；
- **阶段（v1.7）**：`event: stage`，`data: {stage, status}`——stage ∈ `rewrite / retrieve / generate`，status ∈ `running / done`；由 SSE 三通道（messages/values/updates）捕获 LangGraph 节点生命周期映射（`_NODE_STAGES`：rewrite_node→(rewrite,retrieve)、classify_node→(retrieve,generate)、回答节点→(generate,None)），前端渲染三步指示条；
- 终态：`event: final`，`data: {route, answer, score, citations}`（values 通道终态；**v1.4 起 route 五分支**：kb / 闲聊 / 兜底闲聊 fallback / 工具分支由模型流式产出 token 事件，拒答分支不调模型**无 token 事件**仅发 final；fallback 的 citations 恒为空——回答不来自知识库；**v1.7 起 citations 项透传 `chunk_index`**——旧版索引入库的引用该字段为 null，前端据此降级提示；**v1.9.8 起 citations 项透传 `attachment` 布尔**——true 为用户上传附件的引用，前端引用卡渲染「用户附件」徽标，来源与知识库文档可辨；**v1.20.3 起（V-03）citations 统一带 `kind`**（`kb`=知识库片段 / `web`=联网网页来源），`web` 路由的 `no` 与检索结果序号、正文 `[n]` 严格对应，前端据此渲染「知识库」与「网页」两类卡片；**V-04** 同步在 `classify_node` 按「拒答阈值 × `citation_min_score_ratio`」过滤同批低分片段，citations 只含保留下来的片段）；**v1.21.0 起（FR-013）route 新增独立枚举 `clarify`**——命中多值冲突/极窄缺参数白名单时阻断当前轮，`answer` 为一条模板反问，**不调用模型、无 token 事件、`score=null`、`citations=[]`**；审计口径：`message_usage.route='clarify'` 且 token 数为 null，`qa_record.refused=false`（问答记录表无 route 列），追问推荐白名单不含 clarify（不生成追问 chips）；
- 前端 `fetch` + `ReadableStream` 解析；401/403 走全局拦截跳登录；**v1.9.8 起业务 400（@ 引用不存在 / 参数非法 / 智能体停用等）由 `chatStream` 的 `onError` 回调上抛**——`ElMessage.error` 弹后端文案并复位生成态（修复前 throw 悬空为未处理 rejection，界面永远停在「生成中」）。
- **联网来源洁净（v1.20.4）**：`web` 路由在组装提示词前过滤失效页/错误页（错误页特征 + 可配域名黑名单 + 可选 HTTP 状态校验），保留结果从 1 重编号，`final.citations`（`kind="web"`）的 `no` 仍与正文 `[n]`、提示词序号严格对应。**响应结构未变**（不新增 `web_sources` 字段）。全部候选被过滤时不保留任何死链：`answer` 为「候选来源均为失效页/错误页，未找到可核对来源，不给出结论」的说明文案，`citations=[]`。D4 类正常结果不受影响；403/网络超时按口径放行（不判死）。
- **追问推荐（v1.12.0）**：`event: suggest`，`data: {questions: [...]}`——终态后（meta 之后）基于刚完成的问答生成 3 个用户可能追问的问题（自包含、≤30 字）；触发条件 route ∈ (kb/casual/web/tools/direct)（拒答/兜底不发）；**瞬时事件不落库**（刷新即失，WeKnora 的持久化 suggestion sets 记为后续增强）；前端 `chatStream` 第 9 参 `onSuggest` 接收后渲染追问 chips；
- **标题（v1.10.0）**：`event: meta`，`data: {session_title}`——**首轮**回答结束后服务端用对话模型生成 4–10 字会话标题（移植 WeKnora `generate_session_title` 提示词：只提取意图不回答、单行纯文本、用户消息是数据不是指令）并覆盖首轮截断标题；**离线 / 无模型 / 非首轮 / 生成失败一律不触发**（保持截断标题，不伪造）；前端 `chatStream` 第 8 参 `onMeta` 接收后刷新侧栏会话列表。

**8.2.1 检索参数 `params` 白名单（v1.9）**

`POST /api/chat` 请求体可带 `params: {…}`，服务端**逐键校验后**以 `dataclasses.replace(cfg, **params)` 生成请求级配置快照（不影响其他请求）：

| 键 | 类型 / 范围 | 默认 | 消费点 |
|---|---|---|---|
| `retrieval_mode` | `hybrid` \| `vector` | `hybrid` | `hybrid.build_hybrid_ctx` / `hybrid_retrieve` 链路选择 |
| `top_k` | int 1–10 | 4 | 向量召回数 / 重排 `top_n` |
| `hybrid_candidate_k` | int 4–32 | 16 | 双通道单侧召回数；RRF 融合后取 `候选 × 2` 进重排（v1.9.6：默认 8→16、范围 4–16→4–32） |
| `refuse_threshold` | float 0–1 | 0.39 | cosine 口径拒答阈值 |
| `rerank_refuse_threshold` | float 0–1 | 0.50 | rerank 口径拒答阈值 |
| `chat_temperature` | float 0–1 | 0.1 | 对话模型温度（并入模型 overrides，请求级 > 智能体 > 模型行 > 全局） |

**非白名单键、类型不符或越界 → 400**（`detail` 指明键名），避免任意配置注入；离线模式下 `retrieval_mode` 恒为 vector（`mode_locked=true`）。

**8.2.2 分叉会话上下文播种（v1.10.0）**

分叉只复制 `qa_record`，不复制 LangGraph 检查点（checkpoints 与 thread_id 绑定，无跨 thread 复制接口）。续聊恢复上下文的机制：`POST /api/chat` 在建图后检测「**检查点 messages 为空但 `qa_record` 有轮次**」→ 判定为分叉会话（或检查点丢失的历史会话）→ 把 qa_record 历史 QA 对构造成 `HumanMessage/AIMessage` 经**图输入** `messages` 键传入——State 的 messages 通道为 `add_messages` reducer，首轮调用即完成播种并随后随检查点持久化，与原生多轮完全一致。

| 设计点 | 口径 |
|---|---|
| 检测条件 | `graph.get_state(...).values.get("messages")` 为空 且 `count_turns(tid) > 0`；所有作答节点（含 refuse）都写 messages，检测可靠 |
| 播种内容 | `get_history` 全部轮次（question→HumanMessage，answer→AIMessage）；不产生新 qa_record，轮次统计口径不变 |
| 失败降级 | 播种检测/注入异常只 WARN，退化为无上下文续聊（不阻断对话，FR-026 纪律） |
| 重启语义 | 不依赖 fork 时的进程内存态——每次续聊都从 qa_record 重推导，服务重启不丢失 |

### 8.3 鉴权与错误约定

| 场景 | 状态码 | 说明 |
|---|---|---|
| 登录失败（不存在/密码错） | 401 | 统一文案「用户名不存在或密码错误」（防枚举） |
| token 缺失 / 过期 / 篡改 | 401 | `get_current_user` 统一抛出，前端跳登录 |
| 非 admin 访问管理接口 | 403 | `require_admin` 拦截 |
| 业务异常（检索/落库） | 500 + `{detail}` | 沿用 FR-026 降级语义（WARN 留痕，不崩溃） |
| 会话明细越权（v1.9.7） | 404 | employee 请求非本人会话（含不存在 id）统一 404，不区分「无权限/不存在」 |
| 文档归类目标缺失（v1.9.7） | 400 | `folder_id` 非空但 `folder` 表无此行，拒绝写入悬空引用 |

## 9 Web 表示层 v0.8.0 增量接口

> 本节描述 v0.8.0「前端第三轮精修」（**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化 + 文字可读性**）引入的**新增**与**变更**接口。**Python 函数级接口**（模块内部调用契约），非 HTTP 接口。
>
> ⚠️ **与 §8 的关系**：§8 是「前后端分离」演进（v1.1）的 HTTP 接口规范，**本轮 v0.8.0 不涉及**；本节描述的是 **Streamlit 表示层内部**的模块级接口。
>
> **v0.8.0 两条主线**：① **设计系统 v3**（`design.py` 新增一批组件类与两个 API）；② **JWT 无状态登录态**（新增 `web.auth_jwt` 模块 + `bootstrap.current_user` 双路径语义）。
>
> ⚠️ **本轮最关键的技术约束（写代码前必读，§9.5）**：`st.markdown` / `st.html` 里的 `<script>` **不会被浏览器执行**——故所有交互入口必须是**原生 widget**，视觉状态由 **server 端 class** 驱动。
>
> 签名级细节见详细设计说明书 **§1.10.5**。

### 9.1 `web.design` —— v0.8.0 新增 API

#### 9.1.1 `stat_card` —— 新增第 6 个参数 `tone`

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `stat_card` | `(label: str, value, unit: str = "", hint: str = "", icon: str = "", tone: str = "") -> str` | `label`：指标名；`value`：指标值；`unit`：单位（可空）；`hint`：脚注（可空）；`icon`：左侧图标字符（可空）；**`tone`（v0.8.0 新增，第 6 个参数）**：图标色系 | 统计概览卡 HTML | `tone` 取 `green` / `blue` / `orange` / `red` / `gray` → 渲染 `sc-icon sc-tone-<tone>`；**留空（`""`）则不渲染 tone 类**，由 `.sc-icon:nth-of-type(n)` **顺序兜底**规则配色（绿→蓝→橙→灰）——⚠️ **顺序兜底不随语义固定**（如「错误数」不会自动变红），需要语义固定时**必须显式传 `tone`**。`tone` 传非法值 → 不命中任何 `sc-tone-*` 规则，落回**基础绿**样式；`unit` / `hint` / `icon` 为空时对应节点**不渲染**；`icon` **原样插入**（不转义） | 管理端文档页 / 空间页 / 日志页概览卡 |

> **向后兼容**：`tone` 是**末尾追加**的第 6 个参数且带默认值 `""`——v0.6.0 的 4 参调用与 v0.7.0 的 5 参调用**均无需改动**。
>
> **v0.8.0 落地状态**：**API 与五套色系类已就绪，但当前页面调用未显式传 `tone`**，走的是**顺序兜底**配色（详见功能规格说明书 §7.5.1）。

#### 9.1.2 `file_tag` —— v0.8.0 新增 API

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `file_tag` | `(ext: str) -> str` | `ext`：文件扩展名（**带点或不带点均可**、**大小写不敏感**） | `<span class="ftag ftag-xxx">EXT</span>` HTML | 扩展名**自动补点**（`"txt"` → `".txt"`）；标签文字为**大写扩展名，最多 4 字符**（`.docx` → `DOCX`）；**未知类型回落 `ftag-other`**（灰底），不抛异常；空串 → 标签文字 `?` + `ftag-other` | 文档管理页「类型」列 |

> **扩展名 → 色系映射表（`design._FTAG_CLASS`）**：
>
> | 扩展名 | 类名 | 视觉 |
> |---|---|---|
> | `.md` | `ftag-md` | 蓝字 + 淡蓝底 |
> | `.txt` / `.csv` / `.json` | `ftag-txt` | 灰字 + 淡灰底 |
> | `.pdf` | `ftag-pdf` | 红字 + 淡红底 |
> | `.docx` | `ftag-docx` | 蓝字 + 淡蓝底 |
> | `.doc` | `ftag-doc` | 蓝字 + 淡蓝底 |
> | `.html` / `.htm` | `ftag-web` | 绿字 + 淡绿底 |
> | 其它 | `ftag-other` | 灰字 + 淡灰底 |

### 9.2 `web.design` —— v0.8.0 新增 CSS 类清单

> 以下类名在 `design.COMPONENT_CSS` 中定义，是 v0.8.0 各页面的样式挂钩点。

| CSS 类 | 用途 | 落地情况 |
|---|---|---|
| `.seg` / `.seg-item` / `.seg-item.on` | **分段控件**（胶囊式）基础形态 | ✅ 已实现（`pages/admin/logs.py` 的级别筛选） |
| `.seg-item.on.seg-green` / `.seg-blue` / `.seg-orange` / `.seg-red` / `.seg-gray` | 选中段的**实心色底白字**（ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红） | ✅ 已实现 |
| `[class*="st-key-seg_"]` / `[class*="st-key-seg_all_on"]` / `[class*="st-key-seg_info_on"]` / `[class*="st-key-seg_warn_on"]` / `[class*="st-key-seg_error_on"]` | **server 端 class 驱动的选中态**（`st.container(key=f"seg_{name}_on|off")` → `.st-key-seg_xxx_on`） | ✅ 已实现 |
| `.st-key-segbar` | **分段控件外壳**（一个胶囊壳 + 若干药丸项） | ✅ 已实现 |
| `.act-link` / `.act-link.danger` | **绿色文字按钮**（`.danger` 为红字） | ✅ 已实现（HTML 形态） |
| `.col-actions .stButton button` / `.list-actions .stButton button` / `[class*="st-key-"][class*="act_"] .stButton button` | 原生 `st.button` **操作列覆写**为绿色文字链 | ✅ 已实现（`pages/admin/docs.py` 的 `key=f"docact_{i}"`） |
| `.t-l1` / `.t-l2` / `.t-l3` / `.t-l4` | **四级文字体系**（16/500 `--text`、14/500 `--text`、14/400 `--text2`、12/400 `--text2`；行高 24/22/20/18） | ✅ 已实现 |
| `.t-link` | **可点击文字**（品牌色 + 下划线 + `text-underline-offset: 2px`） | ✅ 已实现（登录页「忘记密码？」与「《用户协议》」） |
| `.ftag` + `.ftag-md/.txt/.pdf/.docx/.doc/.web/.other` | **文件类型标签**（不同底色的圆角标签） | ✅ 已实现 |
| `.sc-tone-green/.blue/.orange/.red/.gray` | **统计卡图标色系**（显式 tone，浅底色块） | ✅ 已实现（API 已就绪；页面**尚未显式传 `tone`**） |
| `.stat-card .sc-icon:not([class*="sc-tone-"]):nth-of-type(1..4)` | 统计卡图标**顺序兜底**配色（绿→蓝→橙→灰） | ✅ 已实现 |
| `.sp-flag` | **空间卡右上角「当前」角标**（绿底白字小标） | ✅ 已实现（`pages/admin/spaces.py`，与左上 `.sp-check` 对勾并存） |
| `[class*="_danger"] .stButton button` / `[class*="_danger"] .stDownloadButton button` | **危险红按钮通用态**（容器 key 带 `_danger` 后缀 → 按钮红字，hover 淡红底） | ✅ 已实现 |
| `[data-testid="stTextInputRootElement"]` | **输入框外壳浅色化**（原自带**黑底 `rgb(22,24,27)`**——密码框「眼睛」周围是黑块）；改用 `var(--panel)` | ✅ 已实现 |
| `[data-testid="stCheckbox"] label > div` | **自定义复选框**（品牌绿填充 + 白勾，`aria-checked="true"` 态） | ✅ 已实现 |
| `[class*="st-key-sessitem_cur"]` / `[class*="st-key-sessitem_"]:hover` | **会话条目状态**（选中：左侧 3px 绿边 + 浅绿底；hover：浅灰底） | ✅ 已实现（`nav._session_list` 的 `key=f"sessitem_{'cur' if is_cur else sid}"`） |
| `.tbl-th` | **表头样式**（浅灰底 `var(--panel2)` + `font-weight: 600`） | ✅ 已实现 |
| `.suggest-grid` / `.suggest-item` | **引导问题卡**（2×2 网格 + 浅灰圆角卡，hover 变浅绿底） | ✅ 已实现 |
| `.st-key-flip_card_front` / `.st-key-flip_card_back` / `.st-key-flip_front` / `.st-key-flip_back` | **3D 翻转卡片**（`perspective: 1200px` / `rotateY(180deg)` / `backface-visibility: hidden` / 绝对定位叠放） | ✅ 已实现（`pages/login.py`） |
| `.flip-switch` | 卡片底部**切换入口**容器 | ✅ 已实现 |
| `.login-side` | 登录页**左侧品牌区**（v0.8.0 宽 `45%`） | ✅ 已实现 |
| `.st-key-login_card` | 登录页**右侧主区**（`margin-left: 45%` + `padding: 80px 24px`） | ✅ 已实现 |
| `.pg-aux` | **辅助文案**（12px `--text2`）——承载信息的辅助文案**不得用 `--text3`** | ✅ 已实现 |
| `.stat-card .sc-label` / `.stat-card .sc-hint` / `.upload-zone .uz-sub` / `.sc-foot` / `.login-compliance` / `.cell-aux` | 辅助文案**统一收敛到 `--text2`**（可读性回归的守护点） | ✅ 已实现 |

### 9.3 ~~`web.auth_jwt`~~ → `src/api/auth_jwt` —— JWT 令牌认证（**v0.8.0 新增；v1.2 起上移 `src/api/` 归一**）

> **职责**：把登录态**无状态化**——登录成功签发 **HS256**（对称加密签名算法，签名密钥与服务端一致即可验签）JWT（JSON Web Token，一种「把用户信息签成一段可校验的字符串」的令牌格式），令牌存 `st.session_state["jwt_token"]`；每次页面运行由 `bootstrap.current_user` 经 `verify_token` 校验还原登录态——**过期 / 篡改自动登出**。
>
> **依赖**：`pyjwt`（已进 `requirements.txt`，已装 **2.15.1**）。
>
> **密钥**：环境变量 `JWT_SECRET`（**生产必须配置，不入 Git**）；缺省用开发默认值，保证无 `.env` 的离线自检 / 本地体验可跑。

| 接口 | 签名 | 参数 | 返回值 | 异常 / 边界 | 调用方 |
|---|---|---|---|---|---|
| `_secret` | `(secret: str \| None) -> str` | `secret`：显式密钥（可为 `None`） | 实际使用的签名密钥字符串 | **优先级**：显式传参 > 环境变量 `JWT_SECRET` > 开发默认值 `DEFAULT_SECRET = "zhiku-jwt-dev-secret-0123456789abcdef"`（32 字节）。**私有函数**（下划线前缀），对外只经 `create_token` / `verify_token` 使用 | `create_token` / `verify_token` |
| `create_token` | `(user: dict, secret: str \| None = None) -> str` | `user`：登录用户 dict（**须含 `id` / `username` / `role`**，来自 `auth.login` / `auth.register`）；`secret`：签名密钥（缺省走 `_secret`） | 可 URL 安全的 **JWT 字符串** | payload = `{sub: str(user["id"]), username, role, iat, exp}`；**有效期 24 小时**（`TOKEN_TTL_HOURS = 24`）；`exp` 用 **UTC** 时间（`datetime.now(timezone.utc)`）；算法固定 `JWT_ALG = "HS256"`；⚠️ `user` 缺 `id` / `username` / `role` 任一 → **抛 `KeyError`**（不做静默兜底） | `pages/login.py` 的 `_do_login` / `_do_register`；测试 `tests/test_web.py::TestJwtAuth` |
| `verify_token` | `(token: str, secret: str \| None = None) -> dict \| None` | `token`：待校验令牌；`secret`：校验密钥（缺省走 `_secret`） | 成功 → `{"id": int, "username": str, "role": str}`；失败 → **`None`** | 校验**签名 + 过期时间**（`options={"verify_exp": True}`）；**过期 / 篡改 / 格式错误 / 密钥不符**任一异常**统一返回 `None`**（`except Exception` 兜住，调用方视为未登录）——**不抛异常**；`id` 由 `sub` 还原为 `int`（`int(payload.get("sub"))`） | `bootstrap.current_user`；测试 `tests/test_web.py::TestJwtAuth` |

> **模块常量**：`JWT_ALG = "HS256"` / `TOKEN_TTL_HOURS = 24` / `DEFAULT_SECRET = "zhiku-jwt-dev-secret-0123456789abcdef"`。

### 9.4 `web.bootstrap.current_user` —— **双路径**语义（v0.8.0 变更）

| 接口 | 签名 | 返回值 | 变更说明 |
|---|---|---|---|
| `current_user` | `() -> dict \| None` | 当前登录用户 dict（`{id, username, role}`）；未登录 → `None` | **v0.8.0 明确为双路径**：① **JWT 优先**——读 `st.session_state["jwt_token"]` → `web.auth_jwt.verify_token(token)` 还原 user；令牌**过期 / 篡改 / 签名不符** → **清登录态**（`pop("jwt_token")` + `pop("user")`）并返回 `None`（自动登出）；② **session 回退**——**无 `jwt_token`** 时读 `st.session_state["user"]` 并直接返回（兼容**旧登录路径**与**单元测试直接注入 user dict** 的场景），此时**不做签名校验** |

> **为什么保留回退路径**：`tests/test_web_v080.py` 等用例普遍用 `at.session_state["user"] = {...}` 注入登录态（如 `TestChatV080`），若无回退则这些用例全部失效。**回退只在「没有 JWT 令牌」时生效**——一旦存在令牌，**JWT 是唯一权威**（令牌无效即视为未登录，不回退到可能过期的 `user` dict）。
>
> **调用方**：`bootstrap.require_login`（登录守卫）/ `bootstrap.require_admin`（权限守卫）。

### 9.5 技术约束（v0.8.0 实战，**写代码前必读**）

| # | 约束 | 说明 |
|---|---|---|
| **①** | **`st.markdown` / `st.html` 里的 `<script>` 不会被浏览器执行** | Streamlit 用 **`innerHTML`** 插入 markdown 内容，而 **`innerHTML` 插入的 `<script>` 不执行**——DOM 里**能看到**脚本文本，但 `window.__x` 是 **`undefined`**。**实测后果**：v0.8.0 的 3D 翻转最初用 `<script>` 绑定点击事件 → **点了没反应**（且不报错，极难定位）。**正解**：① **交互入口必须是原生 `st.button`**（能触发 rerun）；② **视觉状态由 server 端 class 驱动**——`st.container(key=f"xxx_{'on' if cond else 'off'}")` 拿到 `.st-key-xxx_on` 钩子，再由 CSS 命中 |
| **②** | **组件不可被 HTML 包裹**（§3.1 纪律 3 的延伸） | HTML 标签**不能包裹** Streamlit 组件——标签被丢弃、内容错位。**v0.8.0 的 3D 翻转因此不能用「一个 `<div>` 里放正反两面」实现**：正反两面是 `st.container(key=...)` 渲染出的**兄弟节点**，只能**用 CSS 定位叠放**（`position: absolute; inset: 0`），再各自转正 / 反转 |
| **③** | **`st.container(key=)` 与 `st.button(key=)` 共用 key 命名空间** | 二者的 `key` **落在同一个命名空间**——同一页面内 **key 不得重复**（重复会抛 `StreamlitAPIException`）。**后果**：分段控件的「容器 key」与「按钮 key」必须**错开命名**（如容器 `seg_all_on` / 按钮 `log_seg_ALL`），否则会撞名 |
| **④** | **隐藏面必须同时 `pointer-events: none`** | CSS 把两个元素**绝对定位叠放**时，隐藏的那个虽 `visibility: hidden`，但它的**父容器仍占满整卡**，会**拦截点击**——表现为「另一面的按钮点不动」。**解法**：隐藏面同时设 `pointer-events: none`，并用 `:has()` 选中对应 wrapper 一并禁用 |
| **⑤** | **历史遗留的 `<script>` 需逐处核实——它们可能一直失效** | 约束 ① 不是 v0.8.0 才有的现象：**v0.6.0 / v0.7.0 期间写的 `<script>` 同样不可信**。**v0.8.0 浏览器实测发现 3 处全是死代码**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）：① `pages/chat.py` `_shortcuts()`（Ctrl+N / Ctrl+F 快捷键）② `pages/chat.py` `_cite_jump()`（「查看原文」跳转）③ `shell.open_layout` 的侧边栏 `data-collapsed`（折叠）——**用户以为能用，实际点了没反应，且不报错**。**修法**：能用**原生 widget / 原生 `<a>`** 就用（「查看原文」改真实 `<a href="?src=...">`、侧栏折叠改**服务端输出 `<style>`**）；**不能用的明确标注暂缓，不装成可用功能**（快捷键改空实现 + 标注，待 v1.1 SPA 改造）。**v0.8.0 已加三条回归防护**：`tests/test_web_v080.py::test_no_script_tags`（登录页）/ `::test_chat_has_no_dead_scripts`（问答页）/ `::test_shell_has_no_dead_scripts`（`shell.py` 源码） |

> **v0.8.0 收口状态**：三处历史遗留 `<script>` **已全部处置完毕**——「查看原文」✅ 改原生 `<a>`；侧栏折叠 ✅ 改服务端 `<style>`；快捷键 ⏸️ 明确暂缓（空实现 + 标注，待 v1.1 前端 SPA 提供）。**当前 `src/web/` 下不再有真实 `<script>` 标签**（由上述三条回归用例守护）。

---

## 10 REST 接口补充：v1.14–v1.19.4（追溯补齐，2026-11-03）

> 事实来源：`src/api/*.py` 的路由定义与请求模型、`tests/test_weknora_v116~v118c.py`、Git 提交标题。
> v1.14.0/v1.15.0/v1.18.2/v1.18.4/v1.19.0–v1.19.3 为前端 UI、检索参数与连接策略改动，**未新增 HTTP 端点**，不列入下表。
> 全表端点默认前缀为空（由 `src/api/app.py` 统一挂载 `/api` 前缀）。

### 10.1 v1.16.0 知识库语义搜索

| 方法 | 路径 | 权限 | 请求要点 | 响应要点 |
|---|---|---|---|---|
| POST | `/api/knowledge/search` | 登录 | `query` 非空；`top_k` 1–20（默认 10）；`kb_id` 可选（缺省=全部启用库） | `{query, count, results[{source,name,chunk_index,section,content,similarity}]}`，按相似度降序；按 `visible_sources` 做角色可见性过滤 |
| GET | `/api/knowledge/hint` | 登录 | 无 | 文档计数（admin 全量口径，employee 仅可见文档），空库前端引导使用 |

**实现要点**：逐库取 collection 后调用 `vector_search_multi` 跨库归并；单库不可达仅 WARN 跳过，不拖垮整次搜索。

### 10.2 v1.17.0 多知识库注册表

| 方法 | 路径 | 权限 | 请求要点 | 响应要点 |
|---|---|---|---|---|
| GET | `/api/kbs` | 管理员 | `enabled=1` 可选，仅返回启用库 | 知识库列表（含 `kb_type`、`collection_name`、分块参数、`enabled`） |
| POST | `/api/kbs` | 管理员 | `name`、`description`、`kb_type`（`document`/`faq`）、`collection_name`、`chunk_size` 100–4000、`chunk_overlap` 0–1000、`enabled` | 新建行 |
| PATCH | `/api/kbs/{kb_id}` | 管理员 | 同上（全量更新语义） | 更新后的行 |
| DELETE | `/api/kbs/{kb_id}` | 管理员 | 无 | `{"deleted": true}`；库内仍有文档时 400 拒删 |

**校验口径**：名称非空；类型白名单；`chunk_overlap < chunk_size`；`collection_name` 需字母开头、仅字母/数字/`_`/`-`、2–61 位、全局唯一。

### 10.3 v1.18.0–v1.18.3 对话与会话

| 版本 | 方法 | 路径 | 权限 | 请求/响应要点 |
|---|---|---|---|---|
| v1.18.0 | POST | `/api/chat`（SSE） | 登录 | 请求体新增 `kb_ids` 多选；FAQ 库参与检索时按 `kb_type` 走 FAQ 优先策略（直答阈值 0.9、分数加权 1.2） |
| v1.18.1 | POST | `/api/sessions/{session_id}/feedback` | 登录（归属校验） | `{question, value}`，`value ∈ {1,-1,0}`；按（会话, 问题原文）定位回答记录；无记录 404 |
| v1.18.3 | PATCH | `/api/sessions/{session_id}/title` | 登录（归属校验） | `{title}`；空标题 400 |
| v1.18.3 | POST | `/api/sessions/{session_id}/pin` | 登录（归属校验） | `pinned=true/false`；以标题前缀标记实现，不新增列 |
| v1.18.3 | DELETE | `/api/sessions/{session_id}` | 登录（归属校验） | 删除会话及其问答记录；不存在/越权统一 404 |

**统一归属闸**：非管理员访问他人 `session_id` 一律 404（不泄露存在性），v1.9.7 的口径在 v1.18.3 的改名/置顶/删除/反馈四处复用。

### 10.4 v1.19.0–v1.19.4 新增与扩展

| 版本 | 方法 | 路径 | 权限 | 请求/响应要点 |
|---|---|---|---|---|
| v1.19.4 | GET | `/api/skills` | 登录 | 技能目录（内置 + 自定义），`builtin` 标记区分 |
| v1.19.4 | POST | `/api/skills` | 管理员 | `{skill_id, name, desc, prompt}`；`skill_id` 2–32 位小写字母/数字/下划线且字母开头；与内置技能重名 400 |
| v1.19.4 | PATCH | `/api/skills/{skill_id}` | 管理员 | 同上；内置技能不可改（404/400） |
| v1.19.4 | DELETE | `/api/skills/{skill_id}` | 管理员 | 仅可删自定义技能 |
| v1.19.4 | POST | `/api/admin/users` | 管理员 | `{username, password, role}`；密码需字母+数字；角色 `admin`/`employee` |
| v1.19.4 | PATCH | `/api/admin/users/{user_id}` | 管理员 | `{role}`；不能改自己（防自锁）；不能降级最后一名管理员 |
| v1.19.4 | POST | `/api/admin/users/{user_id}/reset-password` | 管理员 | 任意账号（含自己）重置密码，规则同注册 |
| v1.19.4 | POST | `/api/chat`（SSE 扩展） | 登录 | 阶段事件新增第 4 字段 `detail`：`rewrite` 完成给「检索词改写：…」、`retrieve` 完成给「命中 N 个片段 · 文件名…」；事件形状 `("stage", stage, "done", detail)` 向后兼容 |

**v1.19.0 时效检索**：`web_search` 内部策略调整（`topic=news`、`days=2`、`max_results=12`），对外接口形状不变。
**v1.19.1–v1.19.2**：MCP 计算器以独立 SSE 服务（`http://127.0.0.1:8327/sse`）接入；MCP 工具装载改为逐服务独立连接，均不新增 HTTP 端点。
**待确认**：v1.19.0–v1.19.4 无独立提交，上表版本号以代码注释为准；`/api/skills` 的 PATCH 对内建技能的拒绝状态码（400 或 404）未在文档中固化，以实际返回为准。

### 10.5 v1.22.0 评测集管理（FR-039）

全部接口要求管理员令牌（`require_admin`）：未登录 **401**、员工 **403**。

| 版本 | 方法 | 路径 | 说明 |
|---|---|---|---|
| v1.22.0 | GET | `/api/eval-sets` | 列表；返回 `{items: [{id, name, description, item_count, updated_at}]}`（不含条目明细） |
| v1.22.0 | POST | `/api/eval-sets` | 新建；body `{name, description, items[]}`，返回详情 |
| v1.22.0 | GET | `/api/eval-sets/{id}` | 详情；在元信息上追加 `items[]` 与 `created_at`；不存在 404 |
| v1.22.0 | PATCH | `/api/eval-sets/{id}` | 编辑；`name` / `description` 可选，`items` 传入即整体替换；不存在 404 |
| v1.22.0 | DELETE | `/api/eval-sets/{id}` | 删除；不存在 404 |
| v1.22.0 | POST | `/api/eval-sets/import` | multipart：`file`（JSON 数组）+ 可选 `name` / `description`；超 `eval_import_max_bytes` 或非合法 JSON → 400 |
| v1.22.0 | GET | `/api/eval-sets/{id}/export` | 下载 JSON 数组（字段 `question` / `expected_section` / `expect_refusal`），可直接供 CLI `eval --dataset` |
| v1.22.0 | POST | `/api/eval-sets/{id}/run` | 触发评测；body 可选 `{kb_id}`（缺省默认库，库不存在 404）；返回 `{hit_rate, refusal_accuracy, total, details[]}`；**v1.42.0 起 `details[]` 每题追加 `strict_hit` / `strict_passed`，但响应顶层未透出 `strict_hit_rate`（遗留，契约未改）** |

**条目结构**：`{question: string, expected_section: string, expect_refusal: boolean}`。

**校验口径（400）**：名称为空 / > `eval_set_name_max_len`（默认 64）/ 与本集以外的评测集重名；`description` > 200；条目数 > `eval_set_max_items`（默认 200）；`question` 为空或 > `eval_question_max_len`（默认 500）；正向题（`expect_refusal=false`）`expected_section` 为空或 > 100；拒答题（`expect_refusal=true`）的 `expected_section` 非空。

**评测明细 `details[]`**：`{question, expect_refusal, expected_section, metric, max_score, refused, passed}`（v1.42.0 追加 `strict_hit` / `strict_passed`），由 `eval.metrics.run_eval` 产出，结果不落库。

> **遗留登记（v1.42.0）**：严格判据当前只在 CLI 报告（`print_report` 两列 `[宽松判据 PASS/FAIL | 严格判据 PASS/FAIL/NA]`）与 `EvalReport.strict_hit_rate` 体现；HTTP 层 `/api/eval-sets/{id}/run` 与 `/api/eval-tasks/*` 顶层均未返回 `strict_hit_rate`，仅 `details[]` 内含 strict 字段。**按现状登记，不新增接口、不改契约。**


### 10.6 v1.28.0 评测异步任务（FR-051）

均挂载于 `/api` 前缀；权限口径与同步评测一致（admin，401/403）。

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| POST | `/api/eval-sets/{eval_set_id}/run-async` | body 可选 `{kb_id}`；立即返回不阻塞 | `{task_id, status: "queued", total}`；评测集不存在 404 |
| GET | `/api/eval-tasks` | 无 | 任务列表（状态/进度/创建时间） |
| GET | `/api/eval-tasks/{task_id}` | 无 | `status ∈ queued/running/done/failed` + `progress{completed,total,percent}` + 完成后 `result` |

**结果同构**：`result` 与同步版 `run_eval` 完全一致（`{hit_rate, refusal_accuracy, total, details[]}`）；89 题三跑（sync-A/sync-B/async）聚合分数与逐题判定一致。线程池并发 `eval_task_max_workers`（默认 2），任务 TTL `eval_task_ttl_hours`（默认 24h）惰性清理。

**已知边界**：任务表为进程内存储，进程重启即丢失；如需持久化另立需求。

### 10.7 v1.28.0/1 分段计时观测（FR-049/053）

挂载于 `/api/timings` 前缀；三个只读接口 + 一个按请求查询，均管理端专属。数据源为 `logs/timing.jsonl`（由 `src/obs/timing.py` 写入），本组接口只读不改写。

| 方法 | 路径 | 请求要点 | 响应要点 |
|---|---|---|---|
| GET | `/api/timings` | `limit`（默认 50） | 最近 N 条原始记录（倒序）：`ts/request_id/kind/question/route/path/total_ms/segments/calls/tokens/marks/phases` |
| GET | `/api/timings/stats` | `limit`（默认 500） | 按段聚合 `n/p50/p95/max/mean` 与 `_total`；v1.28.1 起新增 `_user`（ttft/stream/tail 三段）与 `_phases`（audit/memory/citations/usage/title/suggest） |
| GET | `/api/timings/gateway-stats` | `hours`（默认 24，1–720） | v1.52.0 网关路由统计：`route_stats`（qa_record 按 route 聚合的 count/ratio/refused/refuse_rate，count 降序）+ `segment_stats`（timing.stats 原样）+ `kpi`（total/timing_n/avg_ms/ttft_p50/refuse_rate）+ `route_total/n_records/window_hours/timing_enabled`。进程内 TTL 缓存 60s；路由注册在 `/{request_id}` 通配之前 |
| GET | `/api/timings/{request_id}` | request_id 可含 `/`（path 参数） | 按请求号精确取一条；不存在 404 |

**七段口径**：`rewrite / expand / retrieve / fuse / rerank / answerability / generate`；同一请求内同名段累加（扩展路径会跑两遍检索）。`total_ms` 保留原口径（请求→图执行结束）并附 `total_note`——含图内拖尾、与用户体感不等价。

**开关**：`timing_enabled=false` 时不写盘、不聚合，本组接口返回空，问答行为与结果零差异。

### 10.8 v1.23–v1.27 检索链路扩展（无新增 HTTP 端点）

以下能力复用 `POST /api/chat`（SSE）与文档管理既有端点，仅改变行为口径：

| 版本 | 能力 | 接口影响 |
|---|---|---|
| v1.23.0（FR-043/044） | 结构化切分 + 父子块 | 入库链路内部行为；`GET /api/chunks` 返回的切片粒度变为子块（150–200 字），`chunk_index` 定位不变 |
| v1.23.3/23.4 | 工具目录扩充（get_weather 真实数据源 / python_repl 沙箱） | `GET /api/tools` 目录条目增加；智能体 `tools` 数组按 `TOOL_CATALOG` 过滤 |
| v1.24.0 | 表格重排补偿 + 多信号拒答 | 纯检索内部行为，接口形状不变 |
| v1.26.0（FR-048） | 查询改写门禁 | 纯检索内部行为；仅对已判定拒答的请求触发改写重检索 |
| v1.27.0（可答性判定） | 证据可答性闸门 | 纯检索内部行为；判定失败降级为"不拒"；SSE `final` 事件形状不变 |

### 对话、Wiki 与用量接口补充（v1.54.0）

| 接口 | 变更 |
|---|---|
| `POST /api/chat` | 新增 `catalog` 路由值。不可用的指定知识库返回明确的客户端错误。流内失败发送 `error` 并结束。 |
| `GET /api/usage/summary` | `days` 决定所有聚合区间，响应附 `window.start_day` 与 `window.end_day`，每日包含 `with_tokens`。全量入口仍只对管理员开放。 |
| `GET /api/wiki/pages`、`GET /api/wiki/pages/{id}`、`GET /api/wiki/graph` | 员工端只返回全部来源均已发布的就绪页面。不可访问的详情返回 404。页面返回 `generation_mode`，图谱只返回可见节点之间的边。 |
| `POST /api/knowledge/search` | 指定库需启用且存在，失效的选择不会自动搜索其他库。 |
### 免费模型接口（v1.55.0）

`GET /api/models` 与 `GET /api/model-configs/effective` 返回当前免费模型及调用地址，密钥仅以布尔状态展示。`POST /api/chat` 沿用流式事件契约。免费提供方拒绝调用时保留原有失败反馈。

### Wiki 员工可见状态（v1.55.2）

`GET /api/wiki/pages` 与 `GET /api/wiki/pages/{id}` 对管理员额外返回布尔字段 `employee_visible`。当且仅当页面就绪并且全部源文档已发布时为真。员工仅收到自己可阅读的页面。已登记的旧 Windows 数据根用于解析迁移来源，响应保留文档的相对路径。
