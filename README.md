# 企业知识库 Agent（毕业设计）

> 论文题目：基于大语言模型的企业知识库智能问答系统设计与实现
> 项目性质：毕业设计（论文 + 系统双重交付）
> 独立仓库：Gitee 单独维护（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 当前版本：v0.6.0（Web 前端**企业级改版**：统一设计系统 + 统一侧边栏导航 + **浅色默认主题** + **注册安全修复** + 会话管理；核心引擎 + 表示层全部就绪）

---

## 一、项目简介

一个基于 **大语言模型（LLM）+ 检索增强生成（RAG）+ Agent 编排** 的企业知识库智能问答系统：用户上传文档后，通过自然语言提问，系统经**混合检索（BM25 关键词 + 向量语义双通道，RRF 融合）+ Cross-Encoder 重排**找到最相关内容，结合大模型生成**带出处、可溯源**的准确回答；对于知识库未覆盖的问题，系统**主动拒答**而非编造——实测将裸调大模型的幻觉编造率从 25% 压至 0%。

## 二、核心能力

| 模块 | 职责 | 关键技术 |
|------|------|---------|
| 文档处理 | 加载（md/txt/pdf/docx）、切分（中文分隔符 + 节标题块头）、幂等入库、增量更新、按来源删除、来源列表 | langchain-community Loaders / RecursiveCharacterTextSplitter / bge-m3 / Chroma |
| 检索增强 | 混合检索 + 重排 + 双口径拒答判定 | rank-bm25（jieba 分词）/ RRF 融合 / bge-reranker-v2-m3 / Chroma |
| 智能问答 | 提示词构建、带引用流式生成、多轮对话、查询改写（指代消解） | ChatOpenAI 流式 / SqliteSaver 检查点记忆 |
| Agent 编排 | 意图分类路由（知识库/闲聊/拒答/**工具**）、多轮记忆、溯源审计落库 | LangGraph StateGraph / 条件边 / add_messages / SQLite |
| 工具调用 | 本地演示工具（时间/天气/花名册）+ MCP 外部工具（stdio）+ 离线规则降级 | LangChain bind_tools / 单轮 ReAct / langchain-mcp-adapters / FastMCP |
| 容错降级 | 8 处降级链路：检索/分类/改写/工具执行/MCP/生成中断/密钥检查全兜底 | try-except 分层 + WARN 留痕 + 降级文案分离 |
| 幻觉治理 | 拒答闸 + 引用约束 + 溯源，对比实验验证 | 双分数口径阈值联动 / LLM 裁判评测 |
| 离线自检 | 无 API 密钥全链路自测 | 哈希向量器 + 模板假模型（与真实库空间隔离） |
| **统一设计系统**（v0.6.0） | 全产品设计语言收敛到单一模块：令牌 / 组件 CSS / 通用 HTML 片段 | `web/design.py` / 三级字体 / 8px 统一圆角 / 白卡片 + 轻阴影 / 24px-16px-40px 统一间距 |
| **统一导航**（v0.6.0） | 问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组），删除活动栏 | `web/nav.py` / 选中绿竖条 / 底部用户卡 / 原生 sidebar 可折叠 |
| **浅色默认主题**（v0.6.0） | 默认浅色（底 `#F5F7FA` + 白卡片 + 品牌绿 `#00A16F`），深色降为可切换备选；登录页与主界面同源同步 | `theme.DEFAULT_THEME = "light"` / session 级主题状态 / 原生 base 同步 |
| **注册安全修复**（v0.6.0） | 【安全】注册页**移除角色自选**，新用户一律 employee，角色分配收归管理端 | 修掉「任何人可自助注册 admin 直通后台」的提权漏洞 |
| **会话管理**（v0.6.0） | 会话重命名 / 删除（级联删问答记录）/ 置顶（排序置顶优先）+ 时间分组 | `db.rename_session` / `delete_session` / `set_session_pinned` |
| **引用来源与反馈**（v0.6.0） | 每条 AI 回答带引用来源卡（文件名 + 片段摘要）+ 👍/👎 反馈 + 单轮导出 Markdown | `st.feedback` / `st.download_button` / 引用卡 `cite-card` |
| **RBAC 三级页**（v0.6.0） | 管理端「用户与权限」改三级结构：用户列表 / 角色列表 / 权限分配，可视化 | 给用户分配角色 / 给角色绑定文档权限 |

## 三、技术栈

- **对话模型**：DeepSeek（deepseek-chat，OpenAI 兼容）
- **向量模型**：硅基流动 BAAI/bge-m3（1024 维）
- **重排模型**：硅基流动 BAAI/bge-reranker-v2-m3（Cross-Encoder，`/v1/rerank`）
- **关键词检索**：rank-bm25 + jieba 中文分词
- **向量数据库**：Chroma（嵌入式，cosine 距离）
- **关系数据库**：SQLite（会话 / 审计 / LangGraph 检查点）
- **编排框架**：LangChain + LangGraph
- **工具协议**：MCP（Model Context Protocol）—— langchain-mcp-adapters + FastMCP（stdio）
- **表示层**：Streamlit（Web 前端，v0.6.0 企业级改版：统一设计系统 `design.py` + 统一侧边栏 `nav.py` + 浅色默认主题；页面集合：问答端「登录 / 问答 / 会话列表」+ 管理端「文档管理 / 用户与权限 / 知识库空间 / 运行日志」，两端共用同一套侧边栏）
- **语言**：Python 3.11+

## 四、目录结构

```
企业知识库Agent-knowledge-base-agent/
├── README.md / .gitignore / requirements.txt / .env.example
├── docs/
│   ├── 论文-thesis/                 # 提纲/开题/任务书/正文（正文待学校模板）
│   ├── 设计-design/                 # 企业级设计文档链（9 份说明书 + 功能清单 xlsx）
│   └── 计划-plan/                   # 长期计划/毕设周期/TodoList/Git 工作流规范
├── src/                             # 源代码
│   ├── config.py                    # 配置中枢（含离线空间隔离、双口径阈值、工具开关）
│   ├── main.py                      # CLI 入口（build/chat/sessions/eval/experiment 五模式）
│   ├── db.py                        # SQLite 持久化（建表/会话登记/审计落库/历史查询）
│   ├── document/                    # loader / splitter / indexer
│   ├── retrieval/                   # retriever（向量）/ hybrid（BM25+RRF+重排+降级）
│   ├── qa/                          # prompt / generator / rewrite（指代消解改写）
│   ├── guard/                       # refuse（拒答+暂不可用双文案）/ citation（引用溯源）
│   ├── agent/                       # graph（LangGraph 编排）/ tools（工具+MCP+降级）
│   ├── eval/                        # dataset / metrics / hallucination（幻觉实验）
│   ├── web/                         # Streamlit 前端（app.py 路由 + bootstrap.py 基础设施 + design.py 设计系统 + nav.py 统一侧边栏 + theme.py 主题 + shell.py 两栏外壳 + pages/ 问答端三页 + pages/admin/ 管理端四页）
│   └── utils/                       # logger / retry / offline（离线假实现）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio，公告查询）
├── data/                            # 知识库素材 + 评测集 + 诱导幻觉评测集
└── tests/                           # pytest（离线 139 项，全绿）
```

## 五、运行方式

> 前置：项目根目录 `.env` 配置 `DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY`（模板见 `.env.example`，密钥不入 Git）；
> 使用项目 venv 解释器运行（`.venv\Scripts\python.exe`）。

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

# 8. Web 前端（Streamlit，v0.6.0 企业级改版）
streamlit run src/web/app.py
#    浏览器打开 http://localhost:8501：
#    问答端  /login（注册/登录，卡片化 + 校验 + 记住用户名） /chat（流式问答，气泡左问右答 + 引用来源 + 👍👎 反馈 + 导出 Markdown） /sessions（历史会话续聊，支持重命名/删除/置顶）
#    管理端  /admin_docs（文档管理） /admin_users（用户与权限 RBAC 三级页） /admin_spaces（知识库空间） /admin_logs（运行日志）—— 仅 admin
#    侧边栏统一导航：顶部「问答区」→ 分割线 → 底部「管理区」，底部固定用户卡；当前页左侧绿色竖条高亮
#    默认浅色主题（底 #F5F7FA + 白卡片），状态栏右侧按钮可切换深 / 浅
#    无 API 密钥时自动降级离线自检模式
```

## 六、当前成果（截至 v0.6.0）

- **功能**：42 项功能清单已实现 40 项（16 项高优先级核心 + 评测支撑件 + 混合检索/重排/幻觉实验 + 文档管理三件套 + 溯源审计落库/会话历史/查询改写 + 工具调用/MCP 集成/完整降级链路 + 用户认证/角色权限/文档可见性 + 配置管理/知识库空间/日志管理 + Web 前端问答/文档管理/引用跳转/会话列表）
- **检索质量**：rerank 分数带正向 [0.9995, 0.9999] / 域外 [0.0005, 0.0009]，分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治；评测 10/10 全 PASS
- **幻觉治理**：对比实验 8 题——裸调编造率 25% vs RAG+拒答闸 0%
- **工具调用**：deepseek-chat 真实 bind_tools 双工具验证通过；MCP stdio 外部工具（公告查询）离线全链路验证；离线规则选工具降级保证自检可测
- **降级链路**：8 处故障点全覆盖（检索/分类/改写/工具执行/MCP/生成中断/rerank/密钥检查），全部 WARN 留痕不崩溃；两类拒答文案分离（未收录 vs 暂不可用）
- **会话与审计**：每轮问答（含拒答/闲聊/工具）自动落 SQLite——问题/回答/拒答标记/引用明细；`sessions` 模式可查会话列表与逐轮明细；多轮指代消解改写已接入编排图
- **认证与权限（v0.4.6）**：bcrypt 注册/登录（种子用户不可登录）；RBAC 矩阵（employee 越权管理被拦截、会话限本人）；文档可见性三通道过滤——授权文档正常回答带引用、未授权内容正确拒答且内容零泄露（pytest 全离线验证）
- **配置 / 空间 / 日志（v0.4.7）**：参数三级优先级（CLI > JSON > 默认值）+ 密钥防注入；`--collection` 多空间隔离（删除/重建互不影响）；日志全链路可查可追踪——修复路由/降级日志只进控制台不落文件的缺口（`logs/run.log` 按模块过滤、时间线回放）
- **Web 前端（v0.6.0 企业级改版）**：从「按高保真 Demo 还原的原型级界面」升级为「规范的企业级产品体验」——
  - **统一设计系统**（新增 `src/web/design.py`）：令牌 + 组件 CSS + 通用 HTML 片段，三级字体（16/14/12px）、8px 统一圆角、白卡片 + 轻阴影、24px/16px/40px 统一间距，全产品视觉语言收敛到单一模块
  - **统一导航**（新增 `src/web/nav.py`）：**删除活动栏**（`src/web/rail.py` 已删），问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组 + 分割线 + 底部用户卡 + 当前页左侧绿色竖条），回到「原生 sidebar + 主区」两栏结构
  - **浅色默认主题**：`theme.DEFAULT_THEME` 改 `"light"`（底 `#F5F7FA` + 白卡片 + 品牌绿 `#00A16F`），深色降为可切换备选；登录页与主界面同源，切换一次两端同步
  - **【安全】注册安全修复**：移除注册页角色自选下拉框（**任何人可自助注册 admin 直通后台**的提权漏洞），新注册用户一律 `employee`，角色分配能力完全收归管理端「用户与权限」页
  - **问答页重构**：顶部状态栏（知识库 + 检索模式 + 模型胶囊）→ 气泡左问右答对话区 → 底部 80% 居中输入区（多行自适应最高 5 行、Enter 发送 / Shift+Enter 换行、生成中可停止中断）；引用来源卡 + 👍/👎 反馈 + 单轮导出 Markdown + `Ctrl+N`/`Ctrl+F` 快捷键
  - **会话管理**：重命名 / 删除（级联删问答记录）/ 置顶（排序置顶优先）+ 今天/昨天/更早时间分组 + 搜索框
  - **RBAC 三级页**：管理端「用户与权限」升级为用户列表 / 角色列表 / 权限分配三级结构
  - 后端登录态已全量就绪（auth/build_graph(user)），Web 层 st.session_state 绑定；无密钥自动降级离线自检
- **测试**：pytest **139/139**（离线全绿）+ TC-001~056 全 PASS + Playwright 真浏览器逐页验证（登录 / 问答 / 管理端四页 / 深浅主题 / 活动栏跳转）；本轮新增 `tests/test_web_v060.py` 22 条（设计系统 / 统一导航 / 注册安全 / 登录交互 / 会话管理）
- **过程资产**：四轮检索调优留痕、双口径阈值定稿法、LangChain 1.x 迁移坑、LangGraph config 注入坑、MCP async-only 工具坑、PowerShell BOM 坑、langchain-chroma filter 参数坑、INSERT OR IGNORE 唯一索引坑、logging 模块级初始化不落文件坑、Streamlit AppTest 三坑（st.form 不可交互 / switch_page 未注册异常 / 相对路径解析）、Streamlit 前端双端布局与主题切换五坑（url_path 嵌套白屏 / page_link 签名与渲染结构 / CSS 位置选择器误伤嵌套 columns / 浅色主题原生组件残留 / 窄列图标撑破布局）、**Streamlit CSS 作用域三条纪律**（button 后代选择器 + 三态覆写 / 图标与文字 `* { color: inherit }` / 不得用 HTML 标签包裹组件）——均沉淀经验仓库

## 七、进度

详见 [长期计划](docs/计划-plan/长期计划-long-plan.md)、[毕设周期](docs/计划-plan/毕设周期-schedule.md)、[TodoList](docs/计划-plan/TodoList.md)。
