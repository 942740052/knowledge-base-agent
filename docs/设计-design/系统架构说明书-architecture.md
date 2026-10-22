# 系统架构说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.1（v1.0 + 前后端分离演进入框）
> 状态：撰写中（待评审）
> 前置：功能规格说明书-functional-spec.md
> 后置：概要设计说明书-hld.md

---

## 1 总体架构

### 1.1 分层架构

系统采用**前后端分离**双端形态（v1.1 演进，见《前后端分离演进方案-architecture-evolution.md》），自上而下：

```
┌─────────────────────────────────────────────┐
│  前端展示层（Vue 3 SPA）                       │  登录 / 问答 / 会话 / 管理端视图（HTTP/JSON + SSE）
├─────────────────────────────────────────────┤
│  API 服务层（FastAPI 网关）                    │  路由 / 鉴权（JWT Authorization 头）/ SSE 流式 / CORS
├─────────────────────────────────────────────┤
│  编排层（Agent 编排）                          │  LangGraph 意图路由 / 多轮记忆 / 工具调用
├─────────────────────────────────────────────┤
│  检索层（检索增强）                            │  语义检索 / 拒答判定 / 引用溯源
├─────────────────────────────────────────────┤
│  存储层（数据）                                │  Chroma 向量库 / 元数据 / SQLite / 文档文件
└─────────────────────────────────────────────┘
```

> **双形态说明**：演进前为 Streamlit 服务端渲染（SSR）单进程形态（v0.8.0，页面直调业务模块）；演进后为前后端分离形态——**业务内核（编排/检索/存储层）完全复用**，仅表示层替换为「Vue 3 SPA + FastAPI 网关」。~~SSR 形态保留为兼容 / 管理 CLI 形态（详见 §3.6）~~ **v1.2 起 SSR 形态已彻底移除**（`src/web/` 删除），当前唯一 Web 形态为 FastAPI :8000 + Vue SPA。

- **前端展示层**：Vue 3 SPA（Vite + Element Plus），承载登录/问答/会话/管理端视图，通过 HTTP/JSON + SSE 与 API 服务交互，JWT 令牌经 `Authorization` 头携带（演进后）
- **API 服务层**：FastAPI 网关——路由分发、JWT 鉴权中间件（`Depends(get_current_user)`）、SSE 流式问答、CORS 与静态托管
- **编排层**：LangGraph 组织流程——意图分类 → 路由 → 生成/拒答，多轮记忆与工具调用
- **检索层**：向量化、相似度检索、拒答阈值判定、引用编号
- **存储层**：向量库（Chroma）+ 关系库（SQLite：用户/会话/审计/LangGraph 检查点）+ 原始文档

### 1.2 技术选型

| 层次 | 技术 | 选型理由 |
|---|---|---|
| 前端框架（演进后） | Vue 3 + Vite + Element Plus + Pinia | 中文生态成熟、模板语法接近 HTML 上手快、Element Plus 企业级组件契合智能绿设计语言（2026-10-22 用户拍板） |
| 后端网关（演进后） | FastAPI | 异步原生 + SSE 流式（`StreamingResponse`）+ 自动 OpenAPI 文档 + 复用现有 Python 业务模块 |
| 对话模型 | DeepSeek（deepseek-chat） | OpenAI 兼容接口，性价比高 |
| 向量模型 | 硅基流动 BAAI/bge-m3 | 中文语义效果好，1024 维，成本低 |
| 重排模型 | 硅基流动 BAAI/bge-reranker-v2-m3（`/v1/rerank`） | Cross-Encoder 交叉编码，域内/域外区分度远超向量相似度（v0.4.0 实测分隔带宽 0.9986） |
| 关键词检索 | rank-bm25 + jieba | BM25 关键词通道，补向量通道措辞敏感短板（FR-016） |
| 向量库 | Chroma | 嵌入式、零运维、适合中小规模 |
| 关系库 | SQLite | 嵌入式、零运维，承载用户/会话/审计/检查点持久化 |
| 表示层框架（兼容形态） | Streamlit | Python 原生、单人开发效率最高（SSR 形态保留） |
| 编排框架 | LangChain + LangGraph | 组件统一 + 有状态多步 Agent 图 |
| 工具协议 | MCP | 工具标准化，一次实现处处接入 |
| 认证 | JWT（pyjwt，HS256） | 无状态令牌认证（v0.5.1）；演进后经 HTTP `Authorization` 头承载 |
| 开发语言 | Python 3.11+ | 大模型生态最成熟 |

---

## 2 模块划分

### 2.1 模块清单

| 模块 | 职责 | 对应功能清单 | 依赖 |
|---|---|---|---|
| document | 文档加载 / 切分 / 向量化 / 入库 | FR-001~008 | Chroma、bge-m3 |
| retrieval | 语义检索 / 混合检索（BM25+RRF）/ Cross-Encoder 重排 / 双口径拒答判定 | FR-009/016/017 | document（入库结果）、bge-m3、rank-bm25、bge-reranker-v2-m3 |
| qa | 提示词构建 / 带引用流式生成 | FR-010~015 | retrieval、DeepSeek |
| guard | 阈值拒答 / 引用 / 出处 | FR-018~021 | retrieval |
| agent | LangGraph 编排 / 工具 / MCP | FR-022~026 | qa、guard、retrieval |
| auth | 用户认证 / 角色权限 / 文档可见性 | FR-027~029 | SQLite（user / doc_visibility 表） |
| web | Streamlit 表示层（**SSR 兼容形态**）：问答 / 文档管理 / 会话列表 | FR-030~033 | auth、agent、document、db |
| api | **FastAPI 网关（演进后）**：REST + SSE 路由 / JWT 鉴权中间件 / CORS / 静态托管 | FR-030~033 演进 | auth、agent、document、db、auth_jwt |
| frontend | **Vue 3 SPA（演进后）**：登录 / 问答 / 会话 / 管理端视图 | FR-030~033 演进 | api（HTTP/JSON + SSE） |
| eval | 评测集 / 指标 / 调优 | FR-038~042 | retrieval、qa |
| db | SQLite 持久化：会话 / 审计 / LangGraph 检查点 | FR-014/021/023 | — |
| utils | 配置 / 日志 / 外部调用容错 | FR-026/034/035/037 | — |

### 2.2 模块依赖关系

```
document ──► retrieval ──► guard（拒答判定）
                │
                └──────► qa（带引用生成）
                           │
                           └──► agent（LangGraph 编排入口）
                                    │
                                    ├──► main（CLI 入口）
                                    ├──► web（Streamlit 表示层·SSR 兼容形态）
                                    └──► api（FastAPI 网关·演进后）──► frontend（Vue 3 SPA）
                                           │
                                           └──► auth（认证/可见性过滤）
eval ──► retrieval / qa（评测复用检索与生成能力）
db ──► agent（SqliteSaver 检查点）/ web（会话/审计读写）/ api / auth（用户表）
utils ──► 全局（配置 / 日志 / 外部调用容错）
```

---

## 3 数据流

### 3.1 离线索引链路（build）

```
文档文件 → loader（解析） → splitter（切分） → bge-m3（向量化） → Chroma（入库，幂等保护）
```

### 3.2 在线查询链路（chat，v0.4.0）

```
用户问题 ──► 意图路由（闲聊规则 / 知识库 / 拒答）
              └─ 知识库 → 混合检索管道（hybrid_retrieve 统一入口）
                           ├─ 向量通道：bge-m3 → Chroma topK
                           ├─ 关键词通道：jieba 分词 → BM25 topK
                           ├─ RRF 倒数排名融合（k=60，去重）
                           ├─ Cross-Encoder 精排（bge-reranker-v2-m3，取 top_k）
                           └─ 拒答判定（双口径阈值）
                                ├─ rerank 口径：最高分 < 0.50 → 拒答
                                ├─ cosine 口径（降级/对照/离线）：最高相似度 < 0.39 → 拒答
                                └─ 通过 → qa（format_docs 编号 → 拼提示词 → DeepSeek 流式生成）
                                          → 返回带引用编号的答案 + 出处
```

> 降级策略（FR-026）：rerank 调用失败 / 离线自检 / vector 对照模式自动回退纯向量链路，
> 分数口径与拒答阈值整体联动切换（cosine 口径），保证降级不崩溃、判定口径不混用。

### 3.3 Agent 编排链路（agent，v0.4.4）

```
问题 → rewrite_node（FR-015 查询改写：首轮/离线透传，在线 LLM 指代消解；
        改写仅供检索通道，生成仍用原问题）
  → classify_node 意图分类（闲聊规则 / 知识库 / 拒答，检索走改写后问题）
  → 条件边路由
    ├─ 知识库 → kb_node（走 3.2 检索与生成链路，带引用）
    ├─ 闲聊 → casual_node（直接生成）
    └─ 拒答 → refuse_node（统一拒答文案，防幻觉）
  → audit_node（FR-014/021 公共汇聚：按 thread_id 登记会话 + 每轮问答
        落 qa_record：问题/回答/拒答标记/引用明细 JSON；未传 thread_id
        跳过，落库失败仅告警不影响回答）→ END
```

> 会话历史与审计（v0.4.4）：`sessions` CLI 模式直接消费 audit_node 落库的
> session / qa_record 表（列表 + 明细）；Web 端 FR-033 复用同一数据源。

### 3.4 离线自检链路（FR-038，v0.4.0 说明）

```
文档文件 → loader → splitter → 哈希向量器（MD5 2-gram，1024 维）
  → chroma_db_offline/（独立向量库，与真实库空间隔离）
  → chat/eval 全链路 → 假模型（模板生成，正则抽取引用块）
```

> 双模式架构：在线（bge-m3 + DeepSeek + bge-reranker）与离线（哈希向量器 + 假模型）
> 共享同一套 graph / eval / main 入口，仅注入不同的 embedder / chat_model / 检索口径——
> 离线模式自动切换独立向量库、独立检查点库、独立拒答阈值（0.10），与真实数据互不污染。

### 3.5 登录认证链路（JWT，v0.5.1 / v1.1 演进，FR-027）

**SSR 形态（v0.5.1，Streamlit）**：

```
登录：用户名 + 密码 → auth.login（bcrypt.checkpw 校验）
  ├─ 校验失败 → 提示「用户名不存在或密码错误」（不区分，防枚举）
  └─ 校验通过 → web.auth_jwt.create_token（HS256，payload：id/username/role/iat/exp=24h）
                 → 存 st.session_state["jwt_token"] → st.rerun()（app.py 按登录态重建页面表）

页面访问（无状态校验）：bootstrap.current_user → verify_token（验签名 + 验过期）
  ├─ 有效 → 还原 {id, username, role} → 按角色注册页面 / 鉴权
  └─ 缺失 / 过期 / 篡改 → 未登录 → 仅注册登录页 / 守卫跳登录页
```

**前后端分离形态（v1.1 演进，API + SPA）**：

```
登录：POST /api/auth/login {username, password}
  → auth.login 校验 → create_token → 响应 {token, user} → 前端存 localStorage
后续请求：Authorization: Bearer <token> → FastAPI Depends(get_current_user) 校验
  ├─ 有效 → 注入 {id, username, role} → 按 RBAC 放行
  └─ 401 → 前端路由跳登录页（过期 / 篡改统一处理）
```

> 无状态特性：服务端不保存登录会话记录，登录态完全由 JWT 自证（签名 + 过期）；
> 双形态共用同一 `auth_jwt` 签发 / 校验函数与 `JWT_SECRET`——**令牌跨形态互认**，
> 共存期 Streamlit 与 API 登录态等价。密钥 `JWT_SECRET` 与 API 密钥同源管理
> （环境变量注入，不入 Git）。
> **✅ v1.2**：`auth_jwt` 权威实现归一至 `src/api/auth_jwt.py`（Streamlit 端已随 `src/web/` 移除），互认描述历史化。

### 3.6 前后端分离 API 链路（v1.1 演进，演进方案 §5 阶段 1）

```
Vue 3 SPA ──HTTP/JSON + SSE──► FastAPI 网关（/api/*）
  ├─ /api/auth/*   登录签发 JWT / 注册（Bearer 无）
  ├─ /api/chat     POST → SSE 流式：复用 stream_answer 双通道
  │                  逐块 event: token（delta）→ 终态 event: final（route/citations/score）
  ├─ /api/sessions GET 会话列表 / 单会话历史（Bearer，user_id 过滤）
  ├─ /api/docs     GET/POST/DELETE 文档上传/删除/列表（Bearer + admin）
  └─ /api/admin/*  用户 / 空间 / 日志（Bearer + admin）
        │
        └──► 业务内核原样复用：agent / retrieval / qa / document / auth / db
```

> SSR 兼容：演进阶段 1 起 API 与 Streamlit **双轨并存**（各自独立端口，JWT 互认）；
> 前端 SPA 完成后（阶段 2/3），Streamlit 保留为管理 CLI 形态或下线。
> **✅ v1.2 已执行「下线」：Streamlit 移除，唯一 Web 形态为 FastAPI :8000 + Vue SPA。**

---

## 4 运行时架构

### 4.1 进程与部署形态

**演进后（v1.1，前后端分离）**：单机双入口部署（嵌入式存储，零运维）：

```
┌────────────────────────────────────────────────────────┐
│  FastAPI API 服务（uvicorn，:8000）                        │
│  ├─ /api/* REST + SSE 路由（鉴权中间件）                    │
│  ├─ 静态托管：frontend/dist（Vue 3 SPA 构建产物）           │
│  └─ 业务内核：agent / retrieval / qa / document / auth / db │
└────────────────────────────────────────────────────────┘
        │  HTTPS（HTTP/JSON + SSE + Bearer）        │ OpenAI 兼容 HTTP
  ┌─────▼────────┐                            ┌──────▼──────┐
  │ Vue 3 SPA    │                            │ DeepSeek /  │
  │ 浏览器客户端   │                            │ 硅基流动 API  │
  └──────────────┘                            └─────────────┘

~~兼容形态：Streamlit（SSR，独立端口）在演进阶段 1 保留，与 API 双轨并存（JWT 互认）~~  ← v1.2 起移除
```

- 外部依赖仅两个：DeepSeek 对话 API、硅基流动 embedding/rerank API（密钥经环境变量注入）
- 前端静态由 API 服务托管（同机单服务），延续「嵌入式存储 + 零运维」哲学

### 4.2 并发与扩展边界

- 单进程内串行处理请求；LangGraph checkpointer 以 thread_id 隔离会话（FR-023）
- 当前瓶颈：Chroma 单机内存索引 + bge-m3 编码延迟 → 扩展路径为「向量库独立部署 + 并发请求队列」（论文展望章节素材）

---

## 5 安全架构

| 关注点 | 设计 | 对应功能 |
|---|---|---|
| 密钥管理 | API 密钥仅从环境变量 / .env 读取，不落库、不进 Git（.env 已 ignore，.env.example 模板入库） | FR-034 |
| 认证机制 | **JWT 令牌认证（v0.5.1 / v1.1 演进）**：登录成功由 `auth_jwt.create_token` 签发 HS256 签名令牌（payload 含用户 id/username/role + 签发/过期时间，24h 有效）。**SSR 形态**存 `st.session_state["jwt_token"]`；**演进后**由前端持有、经 HTTP `Authorization: Bearer` 头携带，FastAPI `Depends(get_current_user)` 鉴权中间件每次请求无状态校验——过期/篡改统一 401 处理；双形态共用签发/校验函数与密钥，令牌跨形态互认。密钥取环境变量 `JWT_SECRET`（缺省开发默认值，生产必须配置） | FR-027 |
| 口令存储 | 用户密码 bcrypt 哈希入库（`user` 表存哈希，不存明文），登录时 `bcrypt.checkpw` 校验 | FR-027 |
| 越权防护 | 角色权限（管理员/员工，RBAC：基于角色的访问控制）+ 文档可见性过滤（检索前按权限过滤 doc_visibility） | FR-028/029 |
| 幻觉治理 | 拒答闸（阈值双口径）+ 引用编号约束（仅依据资料回答）+ 溯源审计（引用明细落库） | FR-018~021 |
| 数据完整性 | 幂等入库保护（collection.count() 检查，非空拒绝重复入库） | FR-005 |

---

## 6 非功能性需求映射

| 属性 | 架构支撑 | 状态 |
|---|---|---|
| 可测试性 | 离线自检双模式（假 embedding/假模型）→ pytest 13/13 + 评测 10/10；在线/离线双链路验证 | 已实现 |
| 可维护性 | 文档驱动开发：SRS → 功能规格 → 架构 → HLD → LLD → 代码，功能编号全程贯穿；模块边界清晰（10 模块） | 已实现 |
| 可扩展性 | 检索层管道化（向量→混合→重排→可再插 BM25 权重调优）；MCP 工具标准化（FR-025）；模块新增不侵入已有链路；**前后端分离演进（v1.1）**——业务内核与表示层解耦，UI 迭代不触内核，API 独立扩展 | 已实现 |
| 可靠性 | 检索/生成失败降级：rerank 失败回退纯向量（口径联动切换）、检索失败降级拒答（FR-026） | 已实现 |
| 安全性 | 见 §5 安全架构 | 已实现（bcrypt 口令 + RBAC 权限 + JWT 令牌认证 v0.5.1） |
| 可观测性 | 日志双输出（控制台 + 文件）+ eval/experiment 定量报告 | 已实现 |
