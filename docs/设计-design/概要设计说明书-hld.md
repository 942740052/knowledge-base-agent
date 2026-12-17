# 概要设计说明书（HLD）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.4（对齐项目 v1.52.0：模块边界含 obs / automation / wiki / mcp。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
> 状态：撰写中（待评审）
> 前置：系统架构说明书-architecture.md
> 后置：详细设计说明书-lld.md

---

## 1 模块设计

### 1.1 document 模块（文档管理）

- **职责**：文档加载、切分、向量化、入库、删除、列表
- **主要组件**：`loader.py`（解析）/ `splitter.py`（切分）/ `indexer.py`（向量化入库）
- **输入**：文档文件路径；**输出**：入库后的 Chroma collection
- **依赖**：bge-m3、Chroma

### 1.2 retrieval 模块（混合检索与重排）

- **职责**：向量语义检索 + BM25 关键词检索双通道召回、RRF 倒数排名融合、Cross-Encoder 重排、双口径拒答判定（FR-009/016/017）
- **主要组件**：`retriever.py`（向量通道）/ `hybrid.py`（BM25 + RRF 融合 + bge-reranker-v2-m3 精排 + 降级回退）
- **输入**：问题文本 + collection + 配置；**输出**：topK 个文档片段（含分数与口径标记 rerank/cosine）
- **依赖**：document（入库结果）、rank-bm25 + jieba、bge-reranker-v2-m3

### 1.3 qa 模块（智能问答）

- **职责**：提示词构建、带引用流式生成
- **主要组件**：`prompt.py`（format_docs 编号 / system 引用条款）/ `generator.py`（stream 生成）
- **输入**：检索片段 + 问题；**输出**：带引用的流式回答
- **依赖**：retrieval、DeepSeek

### 1.4 guard 模块（拒答与溯源）

- **职责**：阈值拒答、引用编号、出处展示
- **主要组件**：`refuse.py`（阈值判定）/ `citation.py`（编号与出处映射）
- **输入**：检索结果 + 相似度分数；**输出**：拒答判定 / 引用编号 / 出处信息
- **依赖**：retrieval

### 1.5 agent 模块（Agent 编排）

- **职责**：LangGraph 意图路由、多轮记忆、工具调用、MCP 集成
- **主要组件**：`graph.py`（StateGraph / 节点 / 条件边）/ `tools.py`（bind_tools / MCP 适配）
- **输入**：用户问题；**输出**：路由到对应节点执行
- **依赖**：qa、guard、retrieval

### 1.6 eval 模块（评测与幻觉实验）

- **职责**：评测集管理、检索效果评测、幻觉治理对比实验、参数调优（FR-038~042）
- **主要组件**：`dataset.py`（评测集）/ `metrics.py`（指标计算）/ `hallucination.py`（无 RAG vs 有 RAG 两组对照 + LLM 裁判判定，FR-041）
- **依赖**：retrieval、qa、agent

### 1.7 utils 模块（工具）

- **职责**：配置管理、日志记录、外部调用容错（超时/重试封装，FR-026 依据见接口设计说明书 §4）
- **主要组件**：`logger.py`；配置在 `config.py`（顶层）
- **依赖**：无

### 1.8 db 模块（SQLite 持久化）

- **职责**：会话历史（FR-014）、问答审计（FR-021）、LangGraph SqliteSaver 检查点（FR-023）的统一读写入口
- **主要组件**：`db.py`（连接管理 / 建表 / 会话与审计 CRUD）
- **输入**：会话与问答数据；**输出**：`app.db` 中的 session / qa_record / checkpoints 表
- **依赖**：sqlite3 标准库、langgraph-checkpoint-sqlite
- **表结构**：见数据库设计说明书 §3

### 1.9 auth 模块（用户与权限）

- **职责**：用户认证（FR-027）、角色权限（FR-028）、文档可见性控制（FR-029）
- **主要组件**：`auth.py`（login / register / visible_sources）+ `web/auth_jwt.py`（**JWT 令牌签发与校验**，v0.5.1）
- **输入**：用户名 + 密码；**输出**：登录用户上下文 / 可见文档 source 集合
- **依赖**：db 模块（user / doc_visibility 表）、bcrypt、pyjwt

### 1.10 api 模块（FastAPI 网关）

> 历史：v0.8.0 前表示层为 Streamlit SSR（`src/web/`），v1.2 起已移除；JWT 权威实现同步上移至 `src/api/auth_jwt.py`。

- **职责**：业务内核暴露为 REST + SSE API——路由分发、JWT 鉴权中间件（`Depends(get_current_user)`）、SSE 流式问答、CORS 与静态托管、启动期配置校验（FR-050）
- **主要组件**：`src/api/app.py`（FastAPI 入口 + 路由注册 + lifespan 校验 + SPA 静态托管）+ `src/api/auth.py`（get_current_user / RBAC 依赖）+ `src/api/chat.py`（SSE 流式 + stage 事件）+ `src/api/docs.py`（文档/切片/任务三路由组）+ `src/api/admin.py`（用户/空间/日志）+ `src/api/auth_jwt.py`（签发/校验）+ `src/api/eval_tasks.py`（异步评测，FR-051）+ `src/api/timings.py`（分段计时查询，FR-049）
- **输入**：HTTP 请求（`Authorization: Bearer <token>`）；**输出**：JSON / `text/event-stream`（SSE）
- **依赖**：agent、retrieval、qa、document、auth、db、obs（业务内核**原样复用**）
- **接口规范**：见接口设计说明书 §8、§10

### 1.11 frontend 模块（Vue 3 SPA）

- **职责**：业务内核暴露为 REST + SSE API——路由分发、JWT 鉴权中间件（`Depends(get_current_user)`）、SSE 流式问答、CORS 与静态托管
- **主要组件**：`src/api/app.py`（FastAPI 入口 + 路由注册）+ `src/api/auth.py`（get_current_user / RBAC 依赖）+ `src/api/chat.py`（SSE 流式）+ `src/api/docs.py`（文档管理）+ `src/api/admin.py`（用户/空间/日志）+ `src/api/auth_jwt.py`（签发/校验，与 web 共用或迁移）
- **输入**：HTTP 请求（`Authorization: Bearer <token>`）；**输出**：JSON / `text/event-stream`（SSE）
- **依赖**：agent、retrieval、qa、document、auth、db（业务内核**原样复用**）
- **接口规范**：见接口设计说明书 §8（前后端分离 API 规范）

### 1.12 wiki 模块（Wiki 与知识图谱，v1.7）

- **职责**：LLM 按知识库资料生成含 `[[页面标题]]` 互链的 Wiki 页，解析互链建边，前端力导向 SVG 图谱
- **主要组件**：`src/wiki/generator.py`（收集文档文本 → LLM 生成 → 建边）+ `src/wiki/prompt.py`（注入既有页面标题，防悬空引用）+ `src/api/wiki.py`（pages/graph 路由）
- **依赖**：db（wiki_page / wiki_edge 表）、qa（LLM）

### 1.13 automation 模块（自动化任务，v1.12）

- **职责**：daily / interval 两种调度的定时任务，到期自动执行智能体提问，产物即普通会话（thread_id=`auto-{id}-{ts}`）
- **主要组件**：`src/automation/scheduler.py`（调度数学与执行循环）+ `src/api/automations.py`（CRUD / 立即运行 / 运行历史）
- **依赖**：agent、db（automation / automation_run / notification 表）；离线模式不启动

### 1.14 obs 模块（可观测，v1.28.0，FR-049/053）

- **职责**：全链路分段计时——contextvars 贯穿异步链路、七段埋点（rewrite/expand/retrieve/fuse/rerank/answerability/generate）、JSONL 落盘、p50/p95/max 聚合
- **主要组件**：`src/obs/timing.py` + `src/api/timings.py`（查询路由）
- **依赖**：utils；`timing_enabled=false` 时埋点为空操作，行为零差异

---

> 模块清单与依赖现状：document / retrieval / qa / guard / agent / eval / utils / db / auth / api / frontend / wiki / automation / obs（共 14 个业务模块，v1.28.1）。

---

## 2 模块接口定义

| 接口 | 提供方 | 消费方 | 数据形态 |
|---|---|---|---|
| 入库结果（collection） | document | retrieval | Chroma collection 对象 |
| 检索片段（含分数与口径） | retrieval | guard / qa | List[Document] + 分数 + 口径（rerank / cosine，阈值随口径联动） |
| 拒答判定 | guard | agent | 布尔 + 提示 |
| 带引用回答 | qa | agent / main / web | 流式文本 + 出处 |
| 登录用户上下文 | api | frontend / document | User（id / username / role）——登录成功由 `api/auth_jwt.create_token` 签发 JWT，前端持 token 经 `Authorization: Bearer` 回传 |
| 可见文档 source 集合 | auth | retrieval（where 过滤）/ api | List[str] |
| 会话与审计记录 | db | agent（写入）/ api（读取） | session / qa_record 行 |
| 问答流式 | api | frontend | **SSE**：`event: stage`（阶段）+ `event: token`（delta）+ `event: final`（route/citations/score） |
| 分段计时记录 | obs | api（timings 查询） | `logs/timing.jsonl` 行（七段 + marks + phases） |
| 自动化任务执行 | automation | agent | 到期触发一次问答（thread_id=`auto-{id}-{ts}`），产物写 session / notification |

---

## 3 关键数据结构

- **Document**：page_content（文本块）+ metadata（source、节标题）
- **消息列表**：SystemMessage + HumanMessage + AIMessage（LangChain 消息对象）
- **State**（LangGraph）：TypedDict，含问题、路由结果、检索片段、回答
- **User**：id / username / role（admin | employee），认证通过后的会话上下文（JWT payload 内容）
- **JWT Token**：HS256 签名令牌，payload = `{sub=user.id, username, role, iat, exp=now+24h}`；前端存 localStorage 并经 `Authorization: Bearer` 头携带（v1.2 起 SSR 的 `session_state` 存储已随 SSR 移除），服务端无会话记录，过期/篡改自动登出
- **QARecord**：session_id / question / answer / refused / citations（引用溯源审计）

### Web 交互回归（v1.53.2）

应用壳将当前角色可用的导航传入命令面板。命令面板借助浏览器原生模态框管理键盘焦点。搜索页面自行维护请求视图状态，沿用已有服务接口。

### 来源与会话状态（v1.54.0）

问答图在每轮重置路由临时字段并保留历史消息。浏览器把流式事件和历史加载绑定到当前会话。Wiki 对创建时的输入来源和读取时的发布状态分别做校验。管理台用量卡从统计接口获取请求时间窗及数据覆盖。
### 外部免费模式（v1.55.0）

默认优先使用魔搭 API-Inference 的 DeepSeek，使用平台免费额度。只配置 OpenRouter 时使用其免费入口。缺少凭据时显示配置错误。直连 DeepSeek 官方付费接口需显式启用。
