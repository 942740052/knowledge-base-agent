# 系统架构说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.2（对齐项目 v1.35.0：移除 SSR 历史表述、补 obs/automation/wiki 模块、本地一键启动与可观测架构）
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
│  接入层网关（nginx，:8080，v1.51.0）           │  两级限流 / 真实转发头 / SSE 免缓冲 / 访问日志 / TLS 终结位
├─────────────────────────────────────────────┤
│  API 服务层（FastAPI 网关，:8000）             │  路由 / 鉴权（JWT Authorization 头）/ SSE 流式 / CORS / 缓存头 / SPA 托管
├─────────────────────────────────────────────┤
│  编排层（Agent 编排）                          │  LangGraph 意图路由 / 多轮记忆 / 工具调用
├─────────────────────────────────────────────┤
│  检索层（检索增强）                            │  语义检索 / 拒答判定 / 引用溯源
├─────────────────────────────────────────────┤
│  存储层（数据）                                │  Chroma 向量库 / 元数据 / SQLite / 文档文件
└─────────────────────────────────────────────┘
```

> **形态说明**：演进前曾为 Streamlit SSR 单进程形态（v0.8.0 前，已废弃）；当前唯一 Web 形态为 **FastAPI :8000 + Vue 3 SPA**（v1.2 起 `src/web/` 已删除），业务内核（编排/检索/存储层）与表示层完全解耦。
>
> **✅ v1.51.0 两级网关**：新增接入层 nginx 网关（`docker/nginx.conf` + `docker-compose.yml` 双容器，宿主 :8080 → 内网 app :8000）——限流（auth 5r/m + api 20r/s，超限 429）、SSE 免缓冲（`location = /api/chat`）、真实转发头（X-Real-IP / X-Forwarded-*）、访问日志与 TLS 终结位；应用层网关（JWT/CORS/缓存头/SPA 托管）仍在 FastAPI 内不变。直连开发模式（`scripts/start-local.ps1`）不经 nginx，端口 8000 直跑不受影响。

- **接入层网关（v1.51.0）**：nginx 容器——接入层限流、SSE 免缓冲、转发头透传、访问日志聚合、TLS 终结位（上云时启用）
- **前端展示层**：Vue 3 SPA（Vite + Element Plus），承载登录/问答/会话/管理端视图，通过 HTTP/JSON + SSE 与 API 服务交互，JWT 令牌经 `Authorization` 头携带（演进后）
- **API 服务层**：FastAPI 应用层网关——路由分发、JWT 鉴权中间件（`Depends(get_current_user)`）、SSE 流式问答、CORS 与静态托管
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
| wiki | Wiki 页面与知识图谱生成（LLM 生成 `[[互链]]` Markdown，力导向 SVG 图谱） | FR-031 扩展（v1.7） | db、qa（LLM） |
| automation | 自动化任务调度（daily/interval 定时执行智能体，产物即普通会话） | 平台能力（v1.12） | agent、db |
| obs | 全链路分段计时（contextvars + JSONL 落盘 + p50/p95/max 聚合） | FR-049/053 | utils |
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
                                    ├──► api（FastAPI 网关）──► frontend（Vue 3 SPA）
                                    ├──► automation（调度器，定时触发 agent）
                                    └──► wiki（LLM 生成 Wiki 页与图谱）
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

### 3.5 登录认证链路（JWT，FR-027；v1.2 起唯一形态）

> 历史：v0.5.1 曾在 Streamlit SSR 内签发 JWT（已随 SSR 移除）；v1.2 起 `auth_jwt` 权威实现归一至 `src/api/auth_jwt.py`。

**前后端分离形态（当前）**：

```
登录：POST /api/auth/login {username, password}
  → auth.login 校验 → create_token → 响应 {token, user} → 前端存 localStorage
后续请求：Authorization: Bearer <token> → FastAPI Depends(get_current_user) 校验
  ├─ 有效 → 注入 {id, username, role} → 按 RBAC 放行
  └─ 401 → 前端路由跳登录页（过期 / 篡改统一处理）
```

> 无状态特性：服务端不保存登录会话记录，登录态完全由 JWT 自证（签名 + 过期）。
> 密钥 `JWT_SECRET` 与 API 密钥同源管理（环境变量注入，不入 Git）。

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

> **✅ v1.2**：Streamlit SSR 已移除，唯一 Web 形态为 FastAPI :8000 + Vue SPA。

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

```

- 外部依赖仅两个：DeepSeek 对话 API、硅基流动 embedding/rerank API（密钥经环境变量注入）
- 前端静态由 API 服务托管（同机单服务），延续「嵌入式存储 + 零运维」哲学
- **本地一键启动（v1.35.0 起，FR-052 部署形态调整）**：`scripts\start-local.ps1` 完成「密钥检查 → 前端 `npm run build` → 起 `uvicorn api.app:app --app-dir src`（默认 `127.0.0.1:8000`）」；后端同源托管 `frontend/dist`（history 回退）与 `/api`，无需反向代理；日志 `logs/local-server.out.log` / `.err.log`、PID `logs/local-server.pid`，`-Stop` 停止并释放端口、`-Logs` 查看日志、`-Port` 改端口；密钥只经 `.env`/环境变量注入，不落任何构建产物。**v1.35.0 移除容器部署形态（原 Dockerfile / compose / nginx 已删除），无容器隔离**
- **启动期配置校验（FR-050）**：在线模式缺密钥或参数非法 → lifespan 阶段抛 `ConfigError` 拒绝启动；仅显式 `KB_ALLOW_OFFLINE=1` 允许无密钥启动

### 4.2 并发与扩展边界

- 单进程内串行处理请求；LangGraph checkpointer 以 thread_id 隔离会话（FR-023）
- 评测异步任务线程池并发 `eval_task_max_workers`（默认 2）；自动化调度器 60s 检查间隔（离线不启动）
- 当前瓶颈：Chroma 单机内存索引 + bge-m3 编码延迟 → 扩展路径为「向量库独立部署 + 并发请求队列」（论文展望章节素材）

### 4.3 可观测架构（v1.28.0/v1.28.1，FR-049/053）

```
请求（request_id，contextvars 贯穿异步链路）
  → obs.timing 七段埋点：rewrite / expand / retrieve / fuse / rerank / answerability / generate
  → logs/timing.jsonl（一行一请求：marks 关键时刻 + phases 流尾阶段 + tokens）
  → GET /api/timings（最近 N 条）/ stats（按段聚合 p50/p95/max/mean，含用户视角 _user 三段）/ {request_id}（精确查询）
```

- `timing_enabled=false` 时埋点为空操作，问答行为与结果零差异
- 用户视角四段：ttft（请求→首 token）/ stream（首→末 token）/ tail（末 token→final）/ post_final（final→SSE 结束）
- 记忆抽取延后至 final 之后执行（`defer_memory`），拖尾 p50 1111ms → 35.4ms，`final` 内容逐字节一致

---

## 5 安全架构

| 关注点 | 设计 | 对应功能 |
|---|---|---|
| 密钥管理 | API 密钥仅从环境变量 / .env 读取，不落库、不进 Git（.env 已 ignore，.env.example 模板入库） | FR-034 |
| 认证机制 | **JWT 令牌认证**：登录成功由 `src/api/auth_jwt.create_token` 签发 HS256 签名令牌（payload 含用户 id/username/role + 签发/过期时间，24h 有效），前端持有、经 HTTP `Authorization: Bearer` 头携带，FastAPI `Depends(get_current_user)` 鉴权中间件每次请求无状态校验——过期/篡改统一 401 处理。密钥取环境变量 `JWT_SECRET`（缺省开发默认值，生产必须配置） | FR-027 |
| 口令存储 | 用户密码 bcrypt 哈希入库（`user` 表存哈希，不存明文），登录时 `bcrypt.checkpw` 校验 | FR-027 |
| 越权防护 | 角色权限（管理员/员工，RBAC：基于角色的访问控制）+ 文档可见性过滤（检索前按权限过滤 doc_visibility） | FR-028/029 |
| 幻觉治理 | 拒答闸（阈值双口径）+ 引用编号约束（仅依据资料回答）+ 溯源审计（引用明细落库） | FR-018~021 |
| 数据完整性 | 幂等入库保护（collection.count() 检查，非空拒绝重复入库） | FR-005 |

---

## 6 非功能性需求映射

| 属性 | 架构支撑 | 状态 |
|---|---|---|
| 可测试性 | 离线自检双模式（假 embedding/假模型）；pytest **560 条（531 passed / 29 skipped，v1.42.1 实测）** + E2E + GitHub Actions CI（FR-052） | 已实现 |
| 可维护性 | 文档驱动开发：SRS → 功能规格 → 架构 → HLD → LLD → 代码，功能编号全程贯穿；模块边界清晰（13 模块） | 已实现 |
| 可扩展性 | 检索层管道化（向量→混合→重排→可再插 BM25 权重调优）；MCP 工具标准化（FR-025）；模块新增不侵入已有链路；**前后端分离演进（v1.1）**——业务内核与表示层解耦，UI 迭代不触内核，API 独立扩展 | 已实现 |
| 可靠性 | 检索/生成失败降级：rerank 失败回退纯向量（口径联动切换）、检索失败降级拒答（FR-026） | 已实现 |
| 安全性 | 见 §5 安全架构 | 已实现（bcrypt 口令 + RBAC 权限 + JWT 令牌认证 v0.5.1） |
| 可观测性 | 日志双输出（控制台 + 文件）+ 全链路分段计时（七段 JSONL + 聚合查询接口，FR-049/053）+ eval/experiment 定量报告 + `/api/health` 健康检查 | 已实现 |
