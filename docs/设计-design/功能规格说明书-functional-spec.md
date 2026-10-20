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
| FR-028 | 角色权限 | has_permission 矩阵（upload/delete/config 仅 admin）；build 管理动作 + user 授权管理调用前校验；会话限本人（sessions --user 过滤 user_id）（v0.4.6） | 角色权限正确生效（employee 越权删除被拦截；本人会话隔离） |
| FR-029 | 文档可见性 | doc_visibility (source, role) 唯一索引映射 + 授权/收回 CLI；检索三通道过滤（向量 filter / BM25 语料预过滤 / rerank 继承）；空可见恒拒答不泄露存在性（v0.4.6） | 不同角色看到不同文档（employee 未授权拒答 / 授权命中；admin 全可见；pytest 9 项） |
| FR-030 | Web 问答界面 | Streamlit（src/web/app.py + pages/chat.py）：st.navigation 角色路由 + 双通道流式（messages 取增量 / values 取终态）+ 引用卡（v0.5.0） | Web 端可正常流式问答（pytest AppTest + 浏览器实测） |
| FR-031 | 文档管理界面 | pages/docs.py：上传（存 data/ → load_document → split → add_documents 增量入库）/ 删除 delete_by_source / 列表 list_sources + employee 可见性授权（仅 admin，v0.5.0） | Web 端可管理文档（employee 越权拦截） |
| FR-032 | 引用高亮 | bootstrap.citeify 把 [n] 转为可点击 Trae 绿角标 `<a href="#ref-n">` + refcard_html 引用卡带 id=ref-n（v0.5.0） | 引用可点击跳转原文出处 |
| FR-033 | 会话列表 | pages/sessions.py + chat 侧栏：db.list_sessions（按 user_id 过滤）/ get_history / 续聊绑定 thread_id（v0.5.0） | 可查看历史会话并续聊 |
| FR-035 | 配置管理 | Config 数据类集中持有全部参数 + load_config JSON 覆盖（utf-8-sig 兼容 BOM）；优先级：CLI 显式参数 > `--config` JSON > 代码默认值；密钥仅从环境变量取，JSON 中密钥字段一律忽略（FR-034 安全口径，v0.4.7 收口固化） | 参数可集中修改（pytest 4 项：覆盖/密钥防注入/未知键忽略/BOM 兼容） |
| FR-036 | 知识库空间 | collection_name 全链路参数化（LLD §4），`--collection` CLI 直接指定目标空间（build/chat/eval 生效，默认 kb_collection；v0.4.7） | 多空间互不影响（pytest 3 项双空间删除/重建隔离） |
| FR-037 | 日志管理 | get_logger 控制台 + 文件双输出（时间/级别/模块统一格式）；main 启动 _init_logs 给 8 个实际 logger 名补挂 logs/run.log（v0.4.7 修复 agent 路由/降级日志只进控制台不落文件的缺口） | 日志可查可追踪（pytest 3 项：文件写入/补挂幂等/chat 路由落文件） |
| FR-039 | 评测集管理 | 评测集文件 + 标注 | 评测集可用 |
| FR-040 | 检索效果评测 | 命中率统计脚本 | 输出命中率报告 |
| FR-041 | 幻觉治理验证 | 有/无 RAG 对比实验 | 出具对比结论 |
| FR-042 | 参数调优 | chunk/topK/阈值网格实验 | 输出最优参数 |
