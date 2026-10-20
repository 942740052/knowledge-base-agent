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

## 3 工具接口（MCP）

- 协议：MCP（Model Context Protocol），stdio 传输
- 集成：`langchain-mcp-adapters` 将 MCP 工具转为 LangChain 工具
- 工具示例：查询时间、查询天气、查询员工信息（演示用）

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
| 检索失败（chat 时） | 降级为拒答提示 | 「知识库暂不可用，请稍后再试」 |
| 生成中断（流式中断） | 已生成部分照常展示，尾部附中断标记 | 部分 + 「回答中断」提示 |
| 意图分类失败 | 默认走知识库链路（宁检索勿闲聊） | 用户无感 |
| 全部外部依赖不可用 | 提示切换离线自检模式（FR-038） | 明确引导 |

### 4.3 降级留痕

所有降级事件经 `utils.logger` 以 WARN 级别记录（时间 / 模块 / 错误摘要），供 FR-021 溯源审计与运行排障共用。

---

## 5 表示层与认证接口（FR-027 ~ FR-033）

> 技术选型：Streamlit（Python 原生，单人毕设体量下开发效率最高，FR-030「Streamlit / Gradio」二选一定为 Streamlit）。认证采用服务端 session（Streamlit `st.session_state` + Cookie），JWT 仅在后续前后端分离时启用，本期不引入。

### 5.1 页面路由（Streamlit 页面）

| 页面 | 路由 | 功能 | 对应功能 |
|---|---|---|---|
| 登录/注册 | `/` | 登录、注册（首用户默认 admin） | FR-027 |
| 问答页 | `/chat` | 对话式问答、流式输出、引用展示 | FR-030 |
| 文档管理页 | `/docs` | 上传/列表/删除（仅 admin 可见） | FR-031 |
| 会话列表页 | `/sessions` | 历史会话查看与续聊 | FR-033 |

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

### 5.3 权限边界

| 操作 | admin | employee |
|---|---|---|
| 问答 | ✓ | ✓（仅可见文档范围） |
| 上传/删除文档 | ✓ | ✗ |
| 会话历史 | 全部用户 | 本人 |
| 配置管理 | ✓ | ✗ |
