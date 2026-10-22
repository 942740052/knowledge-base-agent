# 概要设计说明书（HLD）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.0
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

### 1.10 web 模块（Streamlit 表示层·SSR 兼容形态）

- **职责**：登录页 / 问答页 / 管理端四页 / 会话列表页（FR-030~033）+ **JWT 登录态无状态校验**（v0.5.1：`bootstrap.current_user` 每次页面运行经 `verify_token` 还原登录态，不存服务端会话记录）
- **主要组件**：`app.py`（入口与路由）+ `bootstrap.py`（基础设施 / 登录态）+ `pages/`（chat / admin 四页 / sessions / login）+ `web/auth_jwt.py`（签发/校验）
- **输入**：用户交互；**输出**：页面渲染与操作分发（直调各业务模块，不走 HTTP）
- **依赖**：auth、agent、document、db
- **页面与调用约定**：见接口设计说明书 §5
- **v1.1 演进定位**：SSR 兼容形态——前后端分离落地后保留为管理 CLI 形态或下线（见演进方案 §5 阶段 3）

### 1.11 api 模块（FastAPI 网关，v1.1 演进）

- **职责**：业务内核暴露为 REST + SSE API——路由分发、JWT 鉴权中间件（`Depends(get_current_user)`）、SSE 流式问答、CORS 与静态托管
- **主要组件**：`src/api/app.py`（FastAPI 入口 + 路由注册）+ `src/api/auth.py`（get_current_user / RBAC 依赖）+ `src/api/chat.py`（SSE 流式）+ `src/api/docs.py`（文档管理）+ `src/api/admin.py`（用户/空间/日志）+ `src/api/auth_jwt.py`（签发/校验，与 web 共用或迁移）
- **输入**：HTTP 请求（`Authorization: Bearer <token>`）；**输出**：JSON / `text/event-stream`（SSE）
- **依赖**：agent、retrieval、qa、document、auth、db（业务内核**原样复用**）
- **接口规范**：见接口设计说明书 §8（前后端分离 API 规范）

### 1.12 frontend 模块（Vue 3 SPA，v1.1 演进）

- **职责**：登录 / 问答 / 会话 / 管理端视图（FR-030~033 演进）
- **主要组件**：`frontend/`（Vite + Vue 3 + TypeScript + Element Plus + Pinia + vue-router + axios）：登录页、问答页（SSE 流式渲染 + 引用卡）、会话列表、管理端（文档/用户/空间/日志）；设计令牌抽取自 `web/design.py`（智能绿体系 → CSS 变量）
- **输入**：用户交互；**输出**：HTTP 请求（Bearer 头）+ SSE 消费
- **依赖**：api（HTTP/JSON + SSE）；JWT 存 localStorage（安全备选 HttpOnly Cookie）

---

## 2 模块接口定义

| 接口 | 提供方 | 消费方 | 数据形态 |
|---|---|---|---|
| 入库结果（collection） | document | retrieval | Chroma collection 对象 |
| 检索片段（含分数与口径） | retrieval | guard / qa | List[Document] + 分数 + 口径（rerank / cosine，阈值随口径联动） |
| 拒答判定 | guard | agent | 布尔 + 提示 |
| 带引用回答 | qa | agent / main / web | 流式文本 + 出处 |
| 登录用户上下文 | auth | web / document | User（id / username / role）——**登录后由 `web/auth_jwt.create_token` 签发 JWT 令牌（v0.5.1），页面经 `verify_token` 无状态还原** |
| 可见文档 source 集合 | auth | retrieval（where 过滤）/ web | List[str] |
| 会话与审计记录 | db | agent（写入）/ web（读取） | session / qa_record 行 |
| 登录用户上下文（演进） | api | frontend | **HTTP 响应 `{token, user}`**——`auth_jwt.create_token` 签发，前端持 token 经 `Authorization: Bearer` 回传（v1.1） |
| 问答流式（演进） | api | frontend | **SSE**：`event: token`（delta）+ `event: final`（route/citations/score）（v1.1） |

---

## 3 关键数据结构

- **Document**：page_content（文本块）+ metadata（source、节标题）
- **消息列表**：SystemMessage + HumanMessage + AIMessage（LangChain 消息对象）
- **State**（LangGraph）：TypedDict，含问题、路由结果、检索片段、回答
- **User**：id / username / role（admin | employee），认证通过后的会话上下文（JWT payload 内容，v0.5.1）
- **JWT Token**（v0.5.1）：HS256 签名令牌，payload = `{sub=user.id, username, role, iat, exp=now+24h}`；存 `st.session_state["jwt_token"]`，服务端无会话记录，过期/篡改自动登出
- **QARecord**：session_id / question / answer / refused / citations（引用溯源审计）
