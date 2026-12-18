# 详细设计说明书（LLD）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.4（对齐项目 v1.53.0：§18–§22 覆盖近期增量；v1.29–v1.40 未逐章回填。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
> 状态：撰写中（待评审）
> 前置：概要设计说明书-hld.md
> 后置：数据库设计说明书-database.md / 接口设计说明书-api.md

---

## 1 核心类与函数设计

### 1.1 document 模块

#### loader.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `load_document` | `(path: str) -> list[Document]` | 按后缀分发：`.pdf`→PyPDFLoader、`.docx`→Docx2txtLoader、其余→TextLoader；返回带 metadata.source 的 Document 列表 |

#### splitter.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `build_splitter` | `(chunk_size, chunk_overlap) -> TextSplitter` | 构造 RecursiveCharacterTextSplitter，配置中文分隔符层级（段落→句→词） |
| `split_documents` | `(docs, splitter) -> list[Document]` | 切分并保留 metadata（source、节标题） |

#### indexer.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `get_collection` | `(collection_name, persist_dir) -> Chroma` | 连接（不重建）已有 collection |
| `build_index` | `(docs, embedder, ...) -> None` | 入库前 `collection.count()` 检查，>0 则 `sys.exit` 拦截（幂等保护）；否则 `Chroma.from_documents` 写入 |
| `add_documents` | `(chunks, embedder, collection_name, persist_dir) -> dict`（FR-006 增量更新） | 按新批次 source 分组；库中已存在的 source 先 `delete_by_source` 删旧块再入新块（更新语义），全新 source 直接入；返回 `{added, updated, created}` 统计。绕过全量幂等拦截（幂等只保护首次全量 build） |
| `delete_by_source` | `(source) -> int`（FR-007） | 按 metadata.source 过滤删除，返回删除片段数 |
| `list_sources` | `(collection_name, persist_dir, embedder) -> list[dict]`（FR-008 列表） | `collection.get` 全量拉取，按 source 聚合：来源名、块数、节标题集合，供文档管理界面展示 |

### 1.2 retrieval 模块

#### retriever.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `search` | `(query, collection, top_k) -> list[Document]` | `similarity_search(query, k=top_k)` |
| `search_with_score` | `(query, collection, top_k) -> list[tuple[Document, float]]` | `similarity_search_with_score`，供拒答判定用最高分 |

#### hybrid.py（v0.4.0 新增，FR-016/017）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `bm25_search` | `(query, docs, top_k) -> list[Document]` | BM25Retriever + jieba 中文分词，关键词通道召回（补向量通道对措辞不敏感的精确词匹配） |
| `rrf_fuse` | `(vec_hits, bm25_hits, k=60) -> list[Document]` | 倒数排名融合：`score = Σ 1/(k + rank)`，按排名融合规避两通道分数量纲差异；同块去重合并 |
| `rerank` | `(query, docs, top_k, cfg) -> list[tuple[Document, float]]` | 调硅基流动 `POST /v1/rerank`（bge-reranker-v2-m3，Cross-Encoder 交叉编码器）对候选精排，返回 0~1 相关性分数 |
| `hybrid_retrieve` | `(query, collection, all_docs, cfg) -> (list[tuple[Document, float]], str)` | 完整混合管道：向量+BM25 双通道各召回 `hybrid_candidate_k` → RRF 融合取前 `hybrid_candidate_k × 2`（v1.9.6，原固定 10）→ rerank 精排取 `top_k`。返回（带分片段, 分数口径 `"rerank"`）。**降级（FR-026 预演）**：rerank API 失败 / 离线模式 / `retrieval_mode=vector` 时回退纯向量 `search_with_score` 链路，分数口径 `"cosine"`，阈值随口径切换（见 §2.5） |

### 1.3 qa 模块

#### prompt.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `format_docs` | `(docs) -> str` | 逐块编号：`[1] 内容\n[2] 内容...` |
| `build_prompt` | `(context, question) -> messages` | 组装 system（仅依据资料回答 + 标注引用编号）+ human（context + 问题） |

#### generator.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `stream_answer` | `(model, messages) -> Iterator[str]` | `model.stream(messages)` 逐块产出 |
| `stream_answer_safe` | `(model, messages) -> str`（v0.4.5 新增，FR-026） | 拼接流式增量的防中断封装：消费中异常 → WARN 留痕 + 保留已生成部分 + 尾附 `INTERRUPTED_SUFFIX`；正常则返回完整回答。kb / casual / tools 三节点共用（接口设计说明书 §4.2「生成中断」行） |
| `INTERRUPTED_SUFFIX` | 常量（v0.4.5） | 生成中断尾部标记（「回答中断：生成服务暂时不可用，以上为已生成的部分内容」），用户可感知部分回答 + 明确中断 |

#### rewrite.py（v0.4.4 新增，FR-015 查询改写）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `rewrite_query` | `(question, history, model, offline) -> str` | 多轮指代消解（改写为独立完整检索问题）：**首轮（history 为空）或离线模式直接返回原问题（零开销跳过）**；在线多轮时用 LLM 提示词改写（非流式 invoke，只输出问题本身）；LLM 调用异常降级返回原问题（FR-026 精神）。改写结果**仅供检索通道**，生成仍用原始问题（历史消息已在 prompt 中，保持用户原始意图） |

### 1.4 guard 模块

#### refuse.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `should_refuse` | `(max_score, threshold) -> bool` | 最高分 < 阈值则拒答 |
| `UNAVAILABLE_MESSAGE` | 常量（v0.4.5 新增，FR-026） | 「知识库暂不可用，请稍后再试」——检索失败降级专用文案，**区别于** `REFUSAL_MESSAGE`（知识库未覆盖）：前者是服务侧异常，后者是内容侧未收录，语义与用户引导不同（接口设计说明书 §4.2） |
| `is_internal_org_question`（v1.20.3 新增） | `(question) -> bool` | 第一人称组织指代识别（V-01）：强指代「我司/本公司/我们公司/本部门…」直接命中；「我们/咱们 + 内部业务词（营收/预算/绩效/流程…）」命中；「公司/部门/单位 + 内部」命中。**单独「内部」不命中**，避免「大模型内部机理」等公共知识被误拒 |
| `INTERNAL_ORG_MESSAGE` | 常量（v1.20.3 新增） | 「知识库中没有与『我们公司/本组织』相关的内部资料，无法据此回答内部数据……」——内部问题无依据的专用拒答文案 |

#### citation.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `number_docs` | `(docs) -> list[tuple[int, Document]]` | 给片段编 [1][2][3]，编号与 metadata 映射 |
| `extract_source` | `(doc) -> str` | 提取 metadata.source / 节标题 |
| `citation_details`（v1.20.3 扩展） | `(numbered, score_map) -> list[dict]` | 每条引用带 `kind="kb"`，与网页来源可区分（V-03） |
| `web_citations`（v1.20.3 新增） | `(sources, answer) -> list[dict]` | 网页来源 → `{no, source, section, kind:"web", chunk_index:null, attachment:false, score:null}`；答案标注 `[n]` 时只保留被引用的来源（V-03） |
| `prune_low_score`（v1.20.3 新增） | `(scored, threshold, ratio=1.0) -> scored` | 过滤下限 = `threshold × ratio`；ratio≤0 关闭；至少保留最高分 1 条（V-04） |

#### web_sources.py（v1.20.4 新增，D-01 检索脏源）

| 函数 / 常量 | 签名 | 逻辑 |
|---|---|---|
| `filter_web_results` | `(results, *, blocked_domains="", check_urls=False, timeout=2.0, workers=6, dead_status_codes="404,410,500,502,503,504", status_lookup=None) -> (kept, rejected)` | 静态过滤（默认开）：URL 非法 / 域名黑名单 / 错误页特征 / 重复 URL；可选在线校验（默认关）：并发 HEAD（405/501 回退 GET），状态码命中死码集合才剔除，403 与网络异常一律放行。返回 `(保留列表, [(url, 原因)])` |
| `looks_like_error_page` | `(title, content="") -> bool` | 错误页特征识别：标题命中「404/410 Error、Page Not Found、页面不存在…」且不含教程类词（教程/原理/如何处理/how to…）；正文前 200 字命中「404 Not Found / 页面不存在」时兜底 |
| `is_blocked_domain` | `(url, blocked_domains) -> bool` | 逗号分隔域名表，`host == d` 或 `host.endswith("." + d)`（`evil-fao.org` 不会因含 `fao.org` 被误伤） |
| `check_url_status` | `(url, timeout=2.0) -> int \| None` | HEAD 探测，405/501 回退 GET；任何异常返回 None（= 不作判定，放行） |
| `WEB_NO_SOURCE_MESSAGE` | 工具侧哨兵常量 | `web_search` 全被过滤时返回它，供 `web_node` 判定 |
| `WEB_NO_SOURCE_ANSWER` | 用户侧文案常量 | 全被过滤时的降级答复：说明候选均为失效页/错误页、不给出结论、建议换问法或重试 |

#### clarify.py（v1.21.0 新增，FR-013 追问澄清）

> 纯规则判定，不调用模型；判定所需阈值与词表全部走 `Config`，不写死魔数。

| 函数 / 常量 | 签名 | 逻辑 |
|---|---|---|
| `CLARIFY_ROUTE` | 常量 `"clarify"` | 独立路由枚举（不复用 `refuse` 加标记位）；审计 route 字段、SSE `final.route`、前端渲染共用同一取值 |
| `PARAM_SLOTS` | 常量 | 缺参数白名单（极窄）：标准 / 额度 / 上限 / 目标 / 比例 / 期限 |
| `QUALIFIER_VALUES` | 常量 dict | 限定维度：城市 / 职级 / 年度 / 口径，各含取值词表（用于识别片段中的限定取值） |
| `detect_clarify` | `(question, scored, threshold, *, min_score_ratio=0.9, min_chunks=2, tier_ratio=0.9, slot_whitelist=PARAM_SLOTS) -> dict \| None` | 主入口：先判多值冲突，再判缺参数白名单；命中返回 `{"kind": "conflict"\|"missing_param", "slot": "城市", "values": [...], "sources": [...]}`；不命中返回 `None`。函数本身不捕获异常，由 `_clarify_action` 统一降级为附注（不阻断作答） |
| `detect_multi_value_conflict` | `(question, scored, threshold, *, min_score_ratio, min_chunks) -> dict \| None` | **多值冲突（主判据）**：问句未给出该限定维度取值 → 在 ≥`min_chunks` 个达标片段（分数 ≥ `threshold × min_score_ratio`）中抽取该维度取值；出现 ≥2 个不同取值即判冲突；片段必须含参数槽位词 |
| `detect_missing_param` | `(question, scored, threshold, *, min_score_ratio, min_chunks, tier_ratio, slot_whitelist) -> dict \| None` | **缺参数白名单（兜底判据）**：问句命中 `slot_whitelist`、未给任何限定，且达标片段同档（次高分 ≥ 最高分 × `tier_ratio`）又没有具体取值 → 命中；否则不命中 |
| `build_clarify_question` | `(detected) -> str` | 纯模板反问（零 token、零延迟）：列出现有候选取值 + 请用户选定；不发答案、不给结论 |
| `build_clarify_note` / `append_clarify_note` | `(detected) -> str` / `(answer, detected) -> str` | 降级专用：答案末尾追加一句提示；`detected is None/空` 时原样返回（保证附注只在触发时出现） |
| `polish_clarify_question` | `(chat_model, template) -> str` | 可选 LLM 润色（`clarify_llm_polish` 默认 false）；异常或空结果一律回落模板 |

### 1.5 agent 模块

#### graph.py

| 组件 | 逻辑 |
|---|---|
| `State`（TypedDict） | 字段：`question` / `route`（kb / casual / **fallback** / refuse / **tools** / **clarify**（v1.21.0，FR-013））/ `clarify`（v1.21.0：追问判定结果，空 = 未触发；note/降级模式下供 kb_node、fallback_node 追加附注）/ `context` / `answer` / `rewritten_question`（FR-015 改写后检索问题）/ `degraded`（v0.4.5 新增，FR-026：检索降级标记，True 时拒答分支用「暂不可用」文案） |
| `rewrite_node`（v0.4.4 新增，FR-015） | 调 `qa.rewrite.rewrite_query` 产出 `rewritten_question`；首轮/离线透传原问题 |
| `classify_node` | 判定意图，优先级：**工具意图（FR-024，v0.4.5：`tools_enabled` 且 `is_tool_intent` 命中，规则先于闲聊——工具关键词比泛化的「你能帮我」闲聊匹配更具体；匹配 `rewritten_question`，多轮追问「那上海呢」经改写后可正确路由）→ 闲聊（匹配原始问题，v1.4 正则扩展：元能力问句「你能回答什么」等命中闲聊，避免被拒答闸误杀）→ 检索分数路由**；检索通道消费 `rewritten_question`；**低于阈值拆两种（v1.4）：检索恒空（权限不可见/空库）→ route=refuse（统一拒答，不泄露存在性，保住 FR-029 语义）；有结果但低分 → route=fallback（兜底闲聊：声明未命中 + 通用知识流式回答 + 标注不来自知识库，防幻觉与体验的折中）**；检索异常 → route=refuse + `degraded=True`（FR-026）；分类器整体异常 → 默认 route=kb（宁检索勿闲聊，接口设计说明书 §4.2），空 context 由 kb_node 兜底 |
| `clarify_node`（v1.21.0 新增，FR-013） | 追问澄清分支：只发一条模板化反问（`build_clarify_question`），`answer`=反问文案、`context=[]`、**不调模型、不出答案、零引用**。触发点排在 V-01 `is_internal_org_question` **之后**、拒答/兜底分支之前；`@mention` 与附件分支（第 6/7 步）在前，且显式豁免不进入本分支。降级（判定器异常 / 离线 / `clarify_mode="note"`）→ 不进本节点：classify_node 在 State 写 `clarify`（不设 route），由 kb_node / fallback_node 在答案末尾追加附注；判定未命中时 `clarify` 为空，附注不出现 |
| `kb_node` | 调 retrieval + guard + qa（内嵌 3.2 查询链路）；生成用原始 question；**空 context（分类降级进入）→ 返回「暂不可用」提示（FR-026）；生成经 `stream_answer_safe`，流式中断保留已生成部分 + 尾部中断标记（FR-026）** |
| `casual_node` | 直接生成闲聊回答；生成经 `stream_answer_safe`（中断降级同 kb_node） |
| `fallback_node`（v1.4 新增） | 兜底闲聊分支（仅「有检索结果但不达阈值」进入）：system 提示词约束三段式输出——①声明「知识库中暂无相关内容」②通用知识简要回答③标注「以上内容不来自企业知识库，仅供参考」；多轮历史注入（FR-012，`[system, ...history, human]` 同 kb_node 位置约定）；生成经 `stream_answer_safe`（流式，SSE 有 token 事件）；离线模式由 `OfflineChatModel` 闲聊模板兜底（FR-038 链路不断） |
| `tools_node`（v0.4.5 新增，FR-024/025/026） | 工具调用分支：**在线且绑定成功** → `bind_tools` 单轮工具循环（模型决策 tool_calls → `run_tool_calls` 执行 → ToolMessage 回填 → 二次 invoke 终答，见 §2.8）；**离线或绑定失败** → `select_tool_by_rule` 规则选工具（FR-026/038 降级）；工具链路的多轮历史只追加「原问题 + 终答」两条消息，中间 tool_calls / ToolMessage 不入 State.messages（保持上下文干净）；节点整体异常 → WARN + 「暂不可用」提示，不崩溃 |
| `refuse_node` | 返回拒答文案（v1.4 收窄：仅检索恒空/降级进入）：`degraded=True` → `UNAVAILABLE_MESSAGE`（知识库暂不可用）；否则 `REFUSAL_MESSAGE`（知识库未覆盖）——两类拒答语义分开（接口设计说明书 §4.2） |
| `audit_node`（v0.4.4 新增，FR-021） | 各分支后的公共汇聚点：`create_session` 登记/upsert 会话（title 取首轮问题前 20 字）+ `save_qa_record` 落问答与引用明细；**`refused` 口径（v1.4）：`route in (refuse, fallback)`——知识库未覆盖（含低分兜底）统一按未命中归档，幻觉实验（FR-041）同口径**；**thread_id 从 LangGraph RunnableConfig（configurable）取，缺失时跳过落库**；db 异常降级记日志不影响回答输出 |
| `route_decision` | 条件边：按 `route` 分流（kb / casual / fallback / refuse / **tools** / **clarify**（v1.21.0，FR-013）六分支） |
| `build_graph` | 组装 StateGraph + checkpointer（**SqliteSaver**，SQLite 持久化会话记忆，重启不丢——见数据库设计说明书 §3.3）；构建时调 `db.init_db` 确保业务表存在；**v0.4.5：构建时装载工具集（本地演示工具 + `mcp_command` 非空时 `load_mcp_tools` 拉取 MCP 工具，FR-025）** |

图结构：`START → rewrite_node → classify_node → route_decision → {kb / casual / fallback / refuse / tools / clarify} → audit_node → END`

#### tools.py（v0.4.5 实现，FR-024/025/026）

| 函数/对象 | 签名 | 逻辑 |
|---|---|---|
| `get_current_time` | `@tool () -> str` | 本地演示工具：返回当前日期时间（`datetime.now`，格式 `YYYY-MM-DD HH:MM:SS 星期X`） |
| `get_weather` | `@tool (city: str) -> str` | 本地演示工具：**静态天气演示表**（不调外部 API，保证离线可测，FR-038 口径）；已知城市返回演示天气，未知城市返回支持城市清单 |
| `query_employee` | `@tool (name: str) -> str` | 本地演示工具：查询演示员工花名册（姓名 → 部门/职务/分机）；未命中返回花名册名单引导 |
| `get_doc_stats` | `@tool (group_by: str = "all") -> str` | **真实取数工具（v1.9.4；v1.9.6 改口径）**：以**向量库 `list_sources` 为主表**统计文档数与分块数，`doc_meta` 仅补索引状态与文件夹归属（CLI 入库 / v1.7 前老文档不写 `doc_meta`，只读元数据表会漏计）；按 `folder` / `type` / `status` 三口径分组；`group_by=all` 全出；库/表缺失或读失败降级为可读文本提示（不抛异常）。**v1.9.5 起每个分组同时输出「篇数 / 分块数」** |
| `query_db` | `@tool (sql: str) -> str` | **只读 SQL 工具（v1.9.5，Text2SQL）**：四层安全闸（只读连接 `mode=ro` / 仅单条 SELECT·WITH / 表白名单 / 敏感列脱敏），无 LIMIT 自动补 `LIMIT 100`，最多展示 100 行；校验失败与执行错误均降级为可读文本 + 可查表清单（不抛异常） |
| `list_docs` | `@tool (kb_id: int = 0) -> str` | **文档清单工具（v1.20.1）**：按知识库分组列出收录文档与分块数；`kb_id=0` 为全部可用库。注册表版本无权限视野，**实际对话由 `build_list_docs_tool(kb_rows, visible)` 按请求替换为受限实例**（先 `visible` 权限过滤、再 `kb_rows` 库范围过滤；显式空库不下沉全量） |
| `format_doc_list` | `(rows, visible=None, kb_id=None, limit=50) -> str` | 纯函数渲染清单：先库范围、再权限过滤后分组；空结果分角色文案（employee「暂无可见文档，如需授权请联系管理员。」/ admin「知识库暂无文档，请先入库。」），不泄露未授权文档存在性 |
| `build_list_docs_tool` | `(kb_rows, visible) -> BaseTool` | 以 `StructuredTool.from_function` 构造本次请求的受限 `list_docs`（name 固定 `list_docs`），graph 在构造 `tool_set` 后按名替换注册表实例 |
| `get_local_tools` | `() -> list[BaseTool]` | 返回三个本地演示工具（时间 / 天气 / 员工；在线绑定与离线规则选择共用）；文档统计、只读 SQL 与联网搜索按智能体勾选从 `TOOL_REGISTRY` / Tavily 另行装载 |
| `is_tool_intent` | `(question: str, tools=None) -> bool` | 工具意图规则判定（时间/天气/员工/文档统计/文档清单/数据库查询/公告/网络搜索关键词）；`tools` 给定时**按该智能体实际装载的工具过滤**，避免未装载工具也触发 tools 路由；classify_node 在闲聊规则之前调用 |
| `select_tool_by_rule` | `(question, tools) -> (BaseTool \| None, dict)` | **离线/降级工具选择（FR-026）**：正则抽取参数（城市：内置白名单匹配；员工姓名：花名册名单匹配；文档统计：`group_by=all`；文档清单：`kb_id=0`；时间：无参）；`query_db` 无离线规则（SQL 需模型生成，离线不猜表），无命中返回 `(None, {})` |
| `bind_tools` | `(model, tools) -> (model, bound: bool)` | 绑定工具到模型；模型不支持（无 `bind_tools` 或调用抛错）→ WARN 留痕 + 返回 `(原模型, False)`（FR-026 降级，tools_node 转 `select_tool_by_rule`） |
| `run_tool_calls` | `(tool_calls, tools) -> list[ToolMessage]` | 执行 `AIMessage.tool_calls`：按名查找工具 → invoke → 结果回填 ToolMessage；**单次执行异常捕获后以错误文本回填**（FR-026：工具失败不崩溃，模型可据此自然语言告知用户） |
| `load_mcp_tools` | `(command: list[str]) -> list[BaseTool]` | FR-025：stdio 启动 MCP Server（`MultiServerMCPClient`）拉取工具并转 LangChain 工具；启动失败/超时/无工具 → WARN 留痕 + `[]`（FR-026 降级，主流程不受影响） |

### 1.6 eval 模块

#### dataset.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `load_dataset` | `(path) -> list[EvalItem]` | 读取评测集文件（JSON/CSV），每项含 `question` / `expected_section`（正向题）或 `expect_refusal`（拒答题，FR-039） |
| `save_dataset` | `(items, path) -> None` | 评测集写盘，供迭代修改与版本留痕 |

#### metrics.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `hit_rate` | `(items, results) -> float` | 命中率 = 正向题命中数 / 正向题数（8 题正向，目标 ≥ 0.75，对应测试用例说明书 §2） |
| `refusal_accuracy` | `(items, results) -> float` | 拒答题中正确拒答的比例（2 题拒答） |
| `run_eval` | `(items, collection, config) -> EvalReport` | 逐题走检索→拒答判定链路，汇总两项指标 + 逐题明细，输出命中率报告（FR-040） |
| `hallucination_compare` | `(items, with_rag: bool) -> float` | 编造率统计：无 RAG 裸调 vs RAG + 拒答闸 + 引用约束两组对照（FR-041） |
| `grid_tune` | `(param_grid, items) -> TuneReport` | chunk_size / top_k / 阈值网格实验，按命中率选最优参数组合（FR-042） |

### 1.7 utils 模块

#### logger.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `get_logger` | `(name, log_file) -> Logger` | logging.getLogger 封装：控制台 + 文件双输出，统一格式（时间/级别/模块）；引用来源与降级事件均经此记录（FR-021/026/037）。**v0.4.7 语义增强**：支持补挂文件 handler——模块级 `get_logger("agent.graph")`（import 时无 log_file）只挂控制台，`_init_logs` 启动时带 log_file 再调同名即补挂（按 baseFilename 幂等） |

> **FR-037 验收口径（v0.4.7 收口固化）**：① **可查**——main 启动时 `_init_logs` 统一给 src 实际使用的 8 个 logger 名（main / agent.graph / agent.tools / qa.generator / qa.rewrite / retrieval.hybrid / eval.hallucination / utils.retry）补挂 `logs/run.log`（UTF-8 可直接检索）；模块名进日志行（`%(name)s`），可按模块过滤。② **可追踪**——关键业务动作均有留痕：启动（mode/offline，INFO）、入库（份数/块数/切分参数，INFO）、路由（分支走向/口径/最高分/阈值，INFO）、降级（8 处故障点全部 WARN）、审计落库失败（WARN）。排障按时间线回放即可定位故障点与降级原因。

#### retry.py（外部调用容错，FR-026）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `with_retry` | `(fn, retries=2, backoff=(2,4)) -> Callable` | 装饰器：429/5xx/网络错误退避重试，4xx 直抛；超限后由调用方按接口设计说明书 §4.2 降级 |

### 1.8 db 模块（SQLite 持久化）

#### db.py（v0.4.4 实现）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `init_db` | `(db_path) -> None` | 按数据库设计说明书 §4 DDL 建表（IF NOT EXISTS）；**user 表为空时插入种子用户 `cli_user`（admin 角色）**——CLI 无登录态时会话归属该用户，FR-027 认证实现后注册用户 ID 依次递增；SqliteSaver 检查点表随首次运行自动创建 |
| `get_conn` | `(db_path) -> sqlite3.Connection` | 连接 `app.db`，`row_factory = sqlite3.Row`；调用方用毕关闭（每函数短连接，避免跨线程共享） |
| `create_session` | `(db_path, thread_id, user_id=1, title=None) -> None` | 会话登记（FR-014/023）：`INSERT ... ON CONFLICT(id) DO UPDATE updated_at`——首次插入（title 定格首轮问题前 20 字），后续只刷新活跃时间（UPSERT 幂等） |
| `save_qa_record` | `(db_path, session_id, question, answer, refused, citations, route=None) -> None` | 问答与引用明细落库（FR-021）：citations 为 `list[dict]` 时 `json.dumps` 序列化，None 存 NULL；`route`（v1.38.0）为本轮最终路由，缺省 `None` 时该列为 NULL |
| `list_sessions` | `(db_path, user_id=None, limit=20) -> list[dict]` | 会话列表查询（FR-033/014）：LEFT JOIN qa_record 统计轮数，按 `updated_at` 倒序 |
| `get_history` | `(db_path, session_id) -> list[dict]` | 单会话历史消息（FR-014）：按插入序（id 升序）返回，citations 反序列化为 list；v1.38.0 起额外返回 `route`（旧记录为 NULL） |

> 签名相对 v1.0 草案的调整：显式首参 `db_path`（与 indexer 模块传 `persist_dir` 的风格一致，便于多库/测试目录隔离）。

### 1.9 auth 模块（用户与权限，FR-027/028/029，v0.4.6）

#### auth.py

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `register` | `(db_path, username, password, role="employee") -> dict` | 用户名唯一校验 → bcrypt 哈希（密码单向加密存储，不可反查明文）→ 入库；默认 employee（种子 cli_user 已占 admin 位，注册 ID 自 2 递增）；UNIQUE 冲突转 ValueError（FR-027） |
| `login` | `(db_path, username, password) -> dict \| None` | bcrypt checkpw 校验；通过返回用户 dict，失败/不存在返回 None；种子用户占位哈希 "(seed)" 非合法 bcrypt 串 → checkpw 抛 ValueError 捕获转 None（种子不可登录，仅作 CLI 免登录会话归属）；session 绑定由调用方负责（CLI 登录态 / Web st.session_state）（FR-027） |
| `visible_sources` | `(db_path, user) -> list[str] \| None` | 按角色返回文档可见范围：admin（或 user=None）→ None（约定「不过滤 = 全可见」）；employee → 查 doc_visibility 表映射列表，空列表 = 无可见文档 → 检索恒空 → 拒答（不泄露未授权文档存在性）（FR-029） |
| `has_permission` | `(user, action) -> bool` | 纯函数动作权限判定：upload/delete/config 仅 admin；chat/history 两角色均允许（employee 数据范围由调用方按 user_id 过滤收窄）（FR-028，权限边界见接口设计说明书 §5.3） |

> 签名相对 §1.8 草案调整：①显式首参 `db_path`（与 db.py 风格一致）；②「首个注册用户默认 admin」改为「默认 employee」——init_db 种子 cli_user 已占 admin（数据库设计说明书 §4 种子数据），避免双管理员语义混淆；③login 的 session 绑定移出本函数（表示层职责，Web 落地时由 st.session_state 承接）。

### 1.10 web 模块（Streamlit 表示层，FR-030~033，v0.5.0；v0.5.1 视觉还原）

> 目录 `src/web/`：`app.py`（路由与登录态守卫）+ `bootstrap.py`（共享基础设施 + Trae 渲染原语）+ `pages/`（登录 / 问答 / 文档管理 / 会话列表）。认证用 session 方案（st.session_state + Cookie），JWT 本期不引入（接口设计说明书 §5.1）。页面与操作接口完整数据流见接口设计说明书 §5.2。
>
> **视觉标准（v0.5.1 定稿）**：`docs/设计-design/前端UI方案-demo-trae.html`（用户拍板）——Intelligent Green 智能绿 `#00D68F` + 黑白分层灰阶（bg `#0D0E10` / panel `#16181B`）+ Pixel Pal 像素机器人 + 等宽字体（Cascadia Code）点缀。落地方式：`.streamlit/config.toml` 定基色 + `bootstrap._TRAE_CSS` 全量注入（设计令牌 `:root` CSS 变量 + Streamlit chrome 覆写：侧栏/按钮/输入框/聊天输入/上传区/expander/tabs/alert/滚动条逐组件面板化）+ 消息流自绘 HTML（IDE 块式，弃用 Streamlit 气泡）。

#### bootstrap.py（共享基础设施 + Trae 渲染原语）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `load_config` | `() -> Config` | Web 配置加载：密钥齐 → 在线；缺任一密钥 → 自动降级离线（FR-038 自检可跑，与 CLI 缺密钥引导一致）。**测试注入点**：AppTest 用 monkeypatch 覆盖本函数返回「离线 + 临时 db/chroma」cfg，页面 `ensure_app` 走 patched 版本，不污染项目数据 |
| `ensure_app` | `() -> Config` | 幂等初始化：`init_db` 建表 + cfg 缓存 `st.session_state` + `inject_theme`；返回 cfg |
| `inject_theme` | `() -> None` | 注入 `_TRAE_CSS` 完整设计体系（v0.5.1 全量：设计令牌 / chrome 覆写 / Pixel Pal / 消息流 / 引用卡 / 管理表格 / 登录面板），配合 `.streamlit/config.toml` 主题 |
| `current_user` | `() -> dict \| None` | **JWT 无状态校验（v0.5.1）**：读 `st.session_state["jwt_token"]` → `auth_jwt.verify_token` 还原 user dict；令牌缺失/过期/篡改 → 清登录态返回 None（未登录） |
| `require_login` | `() -> dict` | 登录守卫：未登录 `switch_or_stop(PAGE_LOGIN)`（真实浏览器下导航按登录态只注册 login，守卫为 AppTest 单页直跑兜底） |
| `require_admin` | `(user) -> bool` | 权限守卫：`auth.has_permission(user, "upload")`（FR-028，upload/delete 仅 admin） |
| `switch_or_stop` | `(page: str) -> None` | 容错跳页：`st.switch_page` 优先；AppTest/单页直跑无 navigation 注册表抛异常 → 兜底 `st.stop()`（见经验仓库 Streamlit 五坑之坑 2）。**v0.5.1 实测约束（坑 5）**：`st.switch_page` 只能跳「已注册进当前 navigation 表」的页面，未注册路径必抛 `StreamlitPageNotFoundError` |
| `brand_row` | `() -> str` | 侧栏品牌行 HTML（Pixel Pal 5×7 像素机器人 + 知库 + ZHIKU·AGENT） |
| `topbar` | `(crumb, page, cfg=None, extra="") -> None` | 顶部条（Demo `.top`）：等宽面包屑 `kb/<crumb>/<page>` + 空间胶囊（collection_name）+ 模式胶囊（离线黄点 / online 绿点） |
| `sidebar` | `(active, user, cfg) -> None` | 完整侧栏（Demo `.side`）：品牌 + 导航（`# 问答`/`# 会话列表`/admin `# 文档管理`，当前页高亮禁用）+ 新建会话 + 会话列表（FR-033 user_id 过滤、当前会话高亮）+ 用户卡（首字头像 + 角色/可见范围）+ 退出登录 |
| `q_turn` | `(username, text, ts="") -> str` | 用户消息块 HTML：等宽 turn-head（像素圆点 + 用户名大写）+ q-line（绿色 `»` 前缀 + 加粗问题） |
| `a_turn` | `(username, content_html, ts="", route="", score=None, n_refs=0, cursor=False) -> str` | 助手回答卡 HTML（Demo `.a-card`，IDE 块式非气泡）：绿色像素块 turn-head + 面板化答案卡 + 可选闪烁光标（流式中）+ a-foot 终态信息条（route / rerank 分数 / 引用条数绿点） |
| `typing_turn` | `(username) -> str` | 思考态 HTML（三点闪动动画，预留） |
| `stream_turn` | `(username, partial_text, ts="") -> str` | 流式进行态 HTML：`a_turn(cursor=True)` 包裹已生成部分 |
| `citeify` | `(answer: str) -> str` | 把 `[n]` 转为可点击 Trae 绿角标 `<sup class="cite"><a href="#ref-n">[n]</a></sup>`（FR-032） |
| `refcard_html` | `(citation, frag="") -> str` | 引用卡 HTML（Demo `.refcard`）：绿块编号 + 来源 + `# 节标题` 位置 + 原文摘录 frag；`id="ref-n"` 锚点供角标跳转，`:target` CSS 高亮 |
| `refs_html` | `(citations, context=None) -> str` | 引用卡组（Demo `.refs` 网格）；frag 优先取 citation 内嵌，否则按 no 从 context 检索片段截取 96 字 |
| `get_graph` | `(cfg, user) -> CompiledGraph` | 图缓存：`st.session_state` 按 `user.id` 键缓存 `build_graph(cfg, user)`，避免每次提问重建 BM25/collection |
| `clear_graph_cache` | `() -> None` | 文档增删后清 graph 缓存（BM25 语料重建，向量通道实时可见） |
| `stream_answer` | `(graph, question, thread_id) -> (gen, final)` | 双通道 stream：`messages` 取 `AIMessageChunk` 流式增量（生成器 yield 文本）、`values` 取节点后终态（写入 final dict）；返回 (文本生成器, 终态 dict) |
| `_load_session_into_state` | `(cfg, session_id) -> None` | 续聊：绑定 thread_id + 从 qa_record 恢复 messages（多轮记忆由检查点恢复） |
| 模块常量 | `PAGE_LOGIN/CHAT/DOCS/SESSIONS` | `st.switch_page` 页面路径常量（相对主脚本） |

#### auth_jwt.py（JWT 令牌认证，v0.5.1，FR-027 Web 化）

> 依赖 `pyjwt`。令牌存 `st.session_state["jwt_token"]`（Streamlit 会话内持有），每次页面运行由 `bootstrap.current_user` 无状态校验——**不落库、无服务端 session 记录**，满足 JWT 无状态特性。

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `create_token` | `(user: dict, secret: str | None = None) -> str` | 签发 HS256 JWT：payload `{sub=user.id, username, role, iat, exp=now+24h}`；`secret` 缺省取 `JWT_SECRET` 环境变量（无则开发默认值 `"zhiku-jwt-dev-secret-0123456789abcdef"`，32 字节） |
| `verify_token` | `(token: str, secret: str | None = None) -> dict \| None` | 校验签名 + 过期时间（`verify_exp=True`）；成功还原 `{id, username, role}`，任何异常（过期/篡改/格式错误）返回 None |

#### app.py（路由与登录态守卫）

`st.set_page_config`（wide）→ `ensure_app` → 按登录态用 `st.navigation` 注册页面：未登录仅 `login.py`；登录后 `chat.py` + `sessions.py`，`admin` 额外 `docs.py`（FR-028 角色导航）。

#### pages/

| 文件 | 对应功能 | 调用 |
|---|---|---|
| `pages/login.py` | FR-027 | `auth.login` / `auth.register`（普通 widget + 按钮，**非 st.form**——坑 1）；品牌卡居中（Pixel Pal）+ chip 式 tabs + 隐藏侧栏。**成功跳转用 `st.rerun()` 而非 `switch_or_stop`**——登录/注册时刻 chat 页尚未注册进 navigation 表，`st.switch_page` 必抛 `StreamlitPageNotFoundError`（坑 5，Playwright 实测），rerun 后 app.py 按登录态重建页面表自动落 chat 默认页 |
| `pages/chat.py` | FR-030/011/032 | `sidebar` + `topbar` + `flow = st.empty()` 单容器自绘消息流（`q_turn`/`a_turn`/`refs_html` 组装 `.chatwrap`）：流式以 `stream_turn` 闪烁光标推进，完成后 `citeify` 角标 + 引用卡 + a-foot（route/score/引用数）；提问后从终态取 `route`/`context`（score=max 分数）写 session_state 供历史渲染 |
| `pages/docs.py` | FR-031 | `sidebar` + `topbar` + 上传（存 `data/` → `load_document` → `split_documents` → `add_documents`）/ IDE 表格（`fico` 类型角标 + 来源 + 块数 + 授权 checkbox + 删除按钮）/ `stat-bar` 统计条；`clear_graph_cache`（admin） |
| `pages/sessions.py` | FR-033/014 | `sidebar` + `topbar` + `db.list_sessions`（按 user_id 过滤）面板化容器 + 续聊（`_load_session_into_state` + 跳 chat）+ expander 历史明细（拒答标记 + 引用角标） |

> 页面路由（`/`、`/chat`、`/docs`、`/sessions`）与权限边界（admin 全量 / employee 本人会话）见接口设计说明书 §5.1/§5.3。

### 1.10.1 v0.5.2 双端拆分扩展（管理端四节 + 活动栏 + 双主题）

> **背景**：设计文档 `前端UI方案-demo-trae.html` 的管理端（`pageAdmin`）含四节——文档管理 / 用户与权限 / 知识库空间 / 运行日志；v0.5.0 Web 层只落地「文档管理」一页（问答端独立于管理端）。v0.5.2 补齐管理端其余三节，并按 demo 补全两端共用的**活动栏（rail）**与**深/浅双主题**。
>
> **角色模型口径**：demo 可见性矩阵画了 admin / manager / employee 三列，但数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许 `('admin','employee')`，全仓无 manager。v0.5.2 **按数据库两角色落地**（矩阵两列），demo 的 manager 列视为原型稿遗留，不动数据模型。
>
> **新增模块**：`src/web/theme.py`（双调色板 + 主题状态）+ `src/web/rail.py`（活动栏）。两者均为**纯展示层**，不触碰业务逻辑。
>
> **两端独立原则**：问答端（`/chat` `/sessions` `/login`）与管理端（`/admin/*`）页面集合、侧栏组件、渲染原语互不复用；唯一的共享层是 `bootstrap.py` 的通用原语与 `theme.py` / `rail.py`。

#### theme.py（双主题：深/浅调色板）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `THEMES` | `dict[str, dict]` | 两套设计令牌：`dark`（bg `#0D0E10` / panel `#16181B` / green `#00D68F`）与 `light`（bg `#F4F5F5` / panel `#FFFFFF` / green `#00A16F`），取自 demo `[data-theme=dark|light]` 两段 CSS 变量 |
| `current_theme` | `() -> str` | 取 `st.session_state["theme"]`，缺省 `"dark"`（与 `.streamlit/config.toml` 的 base=dark 一致） |
| `set_theme` | `(name: str) -> None` | 写 `st.session_state["theme"]`；非法值回落 `"dark"` |
| `toggle_theme` | `() -> str` | 在 dark / light 间切换，返回新主题名（供按钮回调用） |
| `palette_css` | `(theme: str) -> str` | 由调色板生成 CSS 变量块（`:root{--bg:...;--panel:...;--green:...}` 等），配合 `bootstrap._TRAE_CSS` 的**结构样式**使用——结构样式只写布局/间距/字号，颜色一律引用 CSS 变量，切主题即时生效且不需重载 CSS |

> **实现要点**：v0.5.1 的 `_TRAE_CSS` 把颜色写死在部分规则里。v0.5.2 抽出 `theme.py` 后，`bootstrap.inject_theme` 改为「结构 CSS（固定） + 调色板 CSS（随主题）」两段注入，颜色统一走 CSS 变量。

#### rail.py（活动栏：问答 ⇄ 管理端）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `rail` | `(active: str, user: dict, cfg) -> None` | 渲染 52px 固定竖条（demo `.rail`）：Pixel Pal 品牌标 + 问答按钮 + 管理端按钮（仅 admin 可见）+ 会话历史按钮 + 底部设置按钮 |

> **实现约束**：Streamlit 1.66 无原生「最左侧竖条」容器，且 demo 的 `onclick=switchPage` 是纯 JS。v0.5.2 采用「**自绘 rail HTML（外观）+ `st.page_link`（真实跳转）**」组合：rail 视觉层用 HTML 渲染图标与高亮态，跳转由 `st.page_link` 承担（保留可访问性与真实导航），`st.page_link` 的原生按钮用 CSS 贴合竖条样式。

#### rail.py（活动栏：问答 ⇄ 管理端）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `rail` | `(active: str, user: dict) -> None` | 渲染 52px 固定竖条（demo `.rail`）：Pixel Pal 品牌标 + 问答 + 管理端（仅 admin 可见）+ 会话历史 + 底部设置 |
| `_link` | `(item_key: str, widget_key: str, on: bool) -> None` | 单个 rail 入口：`st.page_link` 优先（真实跳转），页面未注册进 navigation 表时退化为禁用按钮（坑 5 兜底，视觉完整且不抛异常） |

> **实现约束（v0.5.2 实测）**：① `st.page_link` **不接受 key 参数**（1.66 签名为 page / label / icon / icon_position / help / disabled / use_container_width / width / query_params），故仅退化分支用 key；② `st.page_link` 渲染为 **`<a>`**（不是 `<button>`），Material 图标在 `<span data-testid="stIconMaterial">` 内——CSS 选择器据此命中；③ page_link 自带文字标签会横向撑破 52px 窄列，故用 CSS 隐藏文字只留图标（与 demo 的纯图标竖条一致）。

#### shell.py（三栏外壳）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `open_layout` | `(active: str, user: dict, cfg, side_kind: str = "chat")` | 上下文管理器，yield 主区列容器：`st.columns([0.9, 4.3, 17])` 铺 rail / side / main 三栏；`side_kind` 决定侧栏内容（`chat` 问答端 / `admin` 管理端）——**两端独立** |
| `hide_native_sidebar` | `() -> None` | 隐藏 Streamlit 原生 sidebar 并把主容器左偏移归零（原生 sidebar 永远在最左，与 demo 的「rail 在最左」顺序相反） |

> **实现约束**：① demo 的列宽 52 / 248 / 剩余换算为 Streamlit 相对权重 `0.9 / 4.3 / 17`（实测渲染 44px / 253px / 1031px）；② **CSS 作用域必须用标记类**（`.rail-brand` / `.sb-brand`）而非 `:first-child` / `:nth-child`——后者会误伤页面内嵌套的 columns（如顶部条的左右两列，实测曾把主列压成 44px）。

#### bootstrap.py 增量（v0.5.2）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `inject_theme` | `(theme: str \| None = None) -> None` | 参数化：注入结构 CSS（`_TRAE_CSS`，固定）+ `theme.palette_css(theme)` 调色板 CSS（随主题）；`theme` 缺省取 `theme.current_theme()` |
| `admin_sidebar` | `(active: str, user: dict, cfg, container=None) -> None` | 管理端侧栏（demo 管理端 `.side`）：品牌 + CONSOLE 四项（键→(标签, 页面路径) 取模块级 `ADMIN_TABS` 常量，当前项高亮禁用）+ 底部 admin 用户卡（圆形头像 + 「全库可见」）。`container` 为渲染目标容器（v0.5.2 三栏外壳传 side 列容器）；None 时用原生 `st.sidebar` |
| `admin_topbar` | `(crumb: str, cfg, extra: str = "") -> None` | 管理端顶部条（demo `console/管理/<页>` 面包屑 + 空间胶囊） |
| `space_card` | `(name: str, active: bool, docs: int = 0, chunks: int = 0, is_default: bool = False, note: str = "") -> str` | 空间卡 HTML（demo `.space-card`：状态点 + 名称 + 徽标 + 文档/块数 + 落盘目录说明） |
| `log_lines` | `(path: str, limit: int = 300) -> list[dict]` | 解析 `logs/run.log`（`时间 \| 级别 \| 模块 \| 消息` 格式，utils.logger._FORMAT）：返回 `[{"time","level","module","message"}]`，解析失败行归为 `{"level":"RAW","message":原行}`；文件不存在返回空列表 |
| `user_table_html` | `(users: list[dict], employee_visible: list[str], total_docs: int) -> str` | 用户表**行** HTML（demo `.tbl` 首表，`<table>` 外壳由页面拼）：用户名 + 角色徽标 + 可见文档数（admin=「全部 · N」，employee=「授权数 / N」）+ 注册时间 |
| `visibility_matrix_html` | `(sources: list[str], employee_visible: list[str]) -> str` | 可见性矩阵**行** HTML（demo `.tbl matrix`）：文档 × 角色（admin 恒亮 / employee 按 `doc_visibility` 授权亮起） |
| `_session_date_label` | `(updated_at: str) -> str` | 会话日期标记（demo 侧栏右侧）：今天 / 昨天 / MM-DD / 空串 |

#### pages/admin/（管理端四页，v0.5.2 新增）

| 文件 | 对应功能 | 调用 |
|---|---|---|
| `pages/admin/docs.py` | FR-031 | 由 v0.5.0 `pages/docs.py` 迁入（内容不变，仅侧栏换 `admin_sidebar`）；上传（存 `data/` → `load_document` → `split_documents` → `add_documents`）/ IDE 表格（`fico` 类型角标 + 来源 + 块数 + 授权 checkbox + 删除按钮）/ `stat-bar` 统计条；`clear_graph_cache`（admin） |
| `pages/admin/users.py` | FR-028/029 | `db.list_users` + `db.get_visibility` → 用户表 + 可见性矩阵（真 `<table><thead>`，表头与数据列同表决定天然对齐）；**只读**——授权变更走 CLI `user --grant/--revoke`，Web 端本期不开写路径（并发写易与 CLI 互相覆盖） |
| `pages/admin/spaces.py` | FR-036 | `chromadb.PersistentClient.list_collections()` 列空间 + `document.indexer.list_sources` 统计块数（单空间失败 try/except 兜底，不影响其他）；切换写 `st.session_state["collection_name"]`（docs / users / spaces 三页统一读该值 → 跨页生效）；ghost 卡只给提示**不真建空间** |
| `pages/admin/logs.py` | FR-037 | `bootstrap.log_lines` 读 `logs/run.log` → 终端样式（demo `.term`：时间/级别/模块/消息四列 + 级别着色）+ ALL / INFO / WARN 级别过滤 chip（局部 CSS 覆写为 demo 的 `.lf-chip` 外观） |

> **路由变更**：`/docs` → `/admin_docs`（v0.5.2 新增 `/admin_users`、`/admin_spaces`、`/admin_logs`）；问答端 `/chat`、`/sessions`、`/login` 路由不变。**两端独立**——问答端不暴露管理端入口（rail 的管理按钮仅 admin 可见），管理端不复用问答端的消息流组件。
>
> **路由约束（v0.5.2 实测）**：Streamlit **不支持嵌套 url_path**（`admin/docs` 抛 `StreamlitAPIException`，GitHub #8971，且会让浏览器把静态资源解析到 `/admin/` 下 → 整页白屏），故管理端用单段前缀 `admin_xxx`。对外分享链接形如 `/admin_docs`。
>
> **空间切换的作用域**：切换写 `st.session_state["collection_name"]`，页面用 `dataclasses.replace(cfg, collection_name=space)` 造 cfg 副本给 `admin_topbar` 与 `list_sources`，**不改原 cfg**（避免污染全局配置）。

### 1.10.2 v0.6.0 企业级改版（设计系统 / 统一导航 / 浅色主题 / 安全修复）

> **背景**：v0.5.2 的前端是「按高保真 Demo 还原」的原型级实现。v0.6.0 按产品规格做企业级升级：**统一全产品设计语言 + 修复权限安全缺陷 + 补齐核心交互**。
>
> **设计语言口径变更（重要）**：v0.5.x 的视觉标准是 `前端UI方案-demo-trae.html` 的**深色 IDE 风格**（`#0D0E10` 深画布 / IDE 块式消息 / 非气泡布局）。v0.6.0 规格要求「统一采用**浅色**主题 + 背景 `#f5f7fa` + 白色卡片 + 8px 圆角 + 消息气泡左问右答」，**故深色降为可切换的备选主题，默认改浅色**。原 demo 归档件保留作为深色主题的取值来源。
>
> **导航结构变更（重要）**：v0.5.x 是「活动栏（rail 52px）+ 侧边栏（248px）」**双导航并存**——正是规格所指「导航分组混乱」的根因。v0.6.0 **删除活动栏**，问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组），回到「原生 sidebar + 主区」两栏结构。

#### design.py（设计系统，新模块）

> 职责：**令牌 + 组件类 + 通用 HTML 片段**。颜色一律引用 `theme.py` 产出的 CSS 变量，自身不写死色值。

| 项 | 签名 / 值 | 说明 |
|---|---|---|
| 排版常量 | `FONT_TITLE`16 / `FONT_SUB`14 / `FONT_AUX`12 / `ROW_H`40 | 三级字体体系 + 列表行高（规格 §四 P0-2） |
| 间距常量 | `GAP_MODULE`24 / `PAD_CONTENT`16 | 模块间距与内容内边距 |
| 圆角常量 | `RADIUS`8 / `RADIUS_LG`12 / `RADIUS_PILL`20 | 统一圆角 |
| 语义色 | `LEVEL_COLORS` | primary 蓝 / success 绿 / warning 橙 / danger 红 / muted 灰 |
| `FILE_TYPES` / `file_type_meta` | `(ext) -> (图标字符, 展示名, 颜色)` | MD / TXT / PDF / DOCX 类型标识（规格 §三 P0-1） |
| `file_icon` | `(ext) -> str` | 文件类型图标 HTML（带色块） |
| `pill` / `tag` | `(label, kind) -> str` | 状态胶囊 / 标签 HTML |
| `alert` | `(message, kind) -> str` | 顶部提示条 HTML（error/success/info/warn） |
| `stat_card` | `(label, value, unit, hint) -> str` | 统计概览卡 HTML（规格 §三 P2） |
| `file_permission_tag` | `(employee_visible: bool) -> str` | 文档权限标签（True→"employee 角色" / False→"仅管理员"） |
| `esc` | `(text) -> str` | HTML 转义 |
| `inject_design` | `() -> None` | 注入组件 CSS（`COMPONENT_CSS`） |

> **CSS 作用域纪律（v0.6.0 实测，重要）**：
> ① Streamlit 1.66 的 button **不是** `.stButton > button`（实际嵌在 `span.stTooltipHoverTarget` 里）→ 必须用后代选择器 `.stButton button`；且 Streamlit 给 button 写了深色底 + 浅色文字，浅色主题下**必须显式覆写三态**（默认 / hover / disabled），否则渲染成黑方块；
> ② Streamlit 给图标 span 写内联 `color`、给文字的 `stMarkdownContainer > p` 写硬编码浅色 → 浅色主题下隐形，需用 `* { color: inherit !important }` 让**全部后代**继承锚点颜色；
> ③ **不得用 HTML 标签包裹 Streamlit 组件**（`st.markdown("<div>")` + widget → 标签被丢弃、组件跑出容器）——markdown 只画纯装饰，组件样式用 CSS 选择器作用于其所在容器。

#### theme.py 增量（v0.6.0）

| 函数 | 签名 | 说明 |
|---|---|---|
| `DEFAULT_THEME` | `"light"` | **默认改浅色**（规格 §一 P0-3「统一采用浅色主题」）——登录页与主界面同源，视觉不跳脱 |
| `THEMES["light"]` | 令牌表 | 底色 `#F5F7FA`（规格指定）/ 卡片 `#FFFFFF` / 面板 `#F0F2F5` / 主色 `#00A16F`；深色保留为可切换备选 |

#### nav.py（统一侧边栏，新模块）

| 函数 | 签名 | 说明 |
|---|---|---|
| `NAV_ITEMS` | `list[tuple]` | 六项导航：`(key, label, page, icon, group)`，group ∈ {问答区, 管理区} |
| `ADMIN_KEYS` | `set[str]` | 管理区四项的 key（`admin_docs` / `admin_users` / `admin_spaces` / `admin_logs`） |
| `sidebar` | `(active, user, cfg, show_admin=True) -> None` | 统一侧边栏：品牌行 → **问答区**（问答 / 会话列表）→ 分割线 → **管理区**（管理端四页，employee 不可见）→ 最近会话（仅问答端）→ 底部用户卡（头像 + 角色 + 退出） |
| `_nav_link` | `(key, label, page, icon, active) -> None` | `st.page_link` 真实跳转；未注册页面退化为禁用按钮（坑 5 兜底） |
| `_session_list` | `(user, cfg) -> None` | 会话列表：**搜索框** + **今天/昨天/更早分组** + 续聊 + 每条的操作（置顶 / 重命名 / 删除） |

> **选中态**：当前页的 `st.page_link` 传 `disabled=True` → CSS 用 `a[data-testid="stPageLink-NavLink"][disabled]` 命中 → 绿底 + 绿字 + 加粗 + **左侧 3px 绿竖条**（规格 §四 P0-1）。

#### db.py 增量（v0.6.0，会话管理）

| 函数 | 签名 | 说明 |
|---|---|---|
| `rename_session` | `(db_path, session_id, title) -> bool` | 重命名会话；空标题忽略 |
| `delete_session` | `(db_path, session_id) -> int` | 删除会话 + **级联删 qa_record**（会话是聚合根） |
| `set_session_pinned` | `(db_path, session_id, pinned) -> bool` | 置顶 / 取消置顶——用 `📌` **标题前缀标记**（不改表结构） |
| `is_pinned` / `strip_pin` | `(title) -> bool / str` | 置顶标记判定 / 剥离（展示用） |
| `list_sessions` | 增量 | 排序改为 **置顶优先 → 最近活跃倒序**（`CASE WHEN title LIKE '📌%' THEN 1 ELSE 0 END`） |

#### pages/ 增量（v0.6.0）

| 文件 | 变更 |
|---|---|
| `pages/login.py` | **【安全 P0】移除注册页角色自选**——新注册用户一律 `employee`（`role="employee"` 硬编码），角色分配能力完全收归管理端；注册链路不读 `reg_role`；卡片化布局（420px / 12px 圆角 / 轻阴影）+ 输入校验（用户名空 / 密码 <6 位 / 两次密码不一致）+ 顶部错误提示条 + 「记住用户名」 |
| `pages/chat.py` | 布局重构：**顶部状态栏**（知识库 + 检索模式 + 模型 + 可见性胶囊）→ **对话区**（气泡左问右答 + 时间 + 角色标识）→ **底部输入区**（多行自适应 + 发送 / 停止按钮 + `Enter 发送，Shift+Enter 换行` 提示）；空会话状态（欢迎语 + 4 条推荐问题）；引用来源卡；`st.feedback` 👍/👎 反馈；导出 Markdown；快捷键 `Ctrl+N` 新建 / `Ctrl+F` 搜索 |
| `pages/sessions.py` | 面板化会话列表 + 按时间分组 + 搜索 + 续聊 + 历史明细 |
| `pages/admin/*.py` | 见 v0.5.2 表 + v0.6.0 改版（文档管理信息可视化 / RBAC 三级结构） |

#### v0.6.0 落地状态标注（规格 ↔ 实现差异，v0.6.0 收口口径）

> 规格的部分细节在 Streamlit 的组件能力边界内**无法 100% 还原**。为免文档与代码打架，
> 此处登记差异口径。功能规格说明书 §5.2/§5.3 有逐条 ✅/⚠️/⏸️ 标注，本表是 LLD 侧的对应留痕。

| 规格条目 | 实现口径 | 原因 |
|---|---|---|
| 输入区「宽 80% 居中」 | ✅ CSS 覆写 `stChatInput` 容器 `max-width:80%` | Streamlit chat_input 默认固定 760px，用 CSS 覆写达成 |
| 输入区「多行自适应最高 5 行」 | ⚠️ **未设行数上限** | `st.chat_input` 无 `max_rows` 参数，只能随内容自然增高 |
| 「生成中发送按钮变停止」 | ⚠️ **等效实现**：生成中额外渲染「停止」按钮（与发送按钮同行同权重） | chat_input 的发送按钮不可替换，无法「变」为停止 |
| 「单轮导出 Markdown」 | ✅ 导出范围可选「最后一轮 / 整段会话」 | 两种口径都提供，默认由用户选 |
| 引用来源「2~3 条」 | ✅ 展示前 3 条，其余折叠为「另有 N 条引用」 | — |
| 引用「点击展开原文」 | ⚠️ **仅片段摘要**（截 120 字），无就地展开 | 原文需二次读文件，改为片段摘要 + 完整引用清单在会话页 |
| Tab「底部绿下划线」 | ✅ 伪元素 `::after` 绘制 + 过渡动画 | Streamlit 1.66 tab 内部结构随版本变，用伪元素自绘最稳 |
| 登录页「品牌 Logo 放大 20%」 | ✅ `transform: scale(1.2)` + 外层留白盒 | — |
| 登录「输入框标红」 | ✅ `.lg-field.input-error` 包裹容器 | Streamlit 输入框无 error 态参数，只能用外层容器驱动 |
| 登录「提交加载态」 | ✅ 旋转图标 +「登录中...」+ 按钮禁用 | — |
| 「忘记密码」入口 | ⚠️ **占位入口**（点击无跳转） | 真实找回需邮件/短信服务，与「全离线」约束冲突 |
| 上传「精确百分比进度」 | ⏸️ **暂缓** | `st.file_uploader` 无逐文件进度回调；只做阶段状态机（上传中/向量化中/完成/失败），**不伪造百分比** |
| 概览卡「检索平均耗时」 | ⏸️ **暂缓**（显示「—」+「暂无埋点」） | 无耗时埋点；**不编造数字** |
| 概览卡「上传时间」 | ⚠️ 用**源文件 mtime** 近似 | 向量库无入库时间字段 |
| 「真正的全局键盘监听」 | ⚠️ `Ctrl+N` 走 JS + `query_params` 通知服务端 | Streamlit 无全局键盘 API |

### 1.10.3 v0.7.0 设计系统 v2 与全局布局框架

> **背景**：v0.6.0 建立了「有设计系统」这件事（`design.py` 令牌 + `nav.py` 统一导航 + 浅色默认主题），但**令牌没有真正统一**（颜色在 `theme.THEMES`、圆角在 `design.RADIUS*`、字号在 `design.FONT_*`、间距在 `design.GAP_*`，**各写各的**），且**没有全局顶部栏**。
>
> **v0.7.0 做两件事**：① **把令牌真正统一**（色彩体系 / 圆角 / 阴影 / 字体字号 / 动效全部收敛到一处）；② **重构全局布局框架**（48px 顶部栏 + 240px 侧边栏 + 流体内容区），并**逐页按新规格精修**。
>
> **v0.7.0 口径反转（重要）**：主色**深浅两主题相同**（`#10B981`）——v0.6.0 的口径是「两套主色必须不同（否则切换无视觉变化）」，v0.7.0 改为「**登录页与内页绿色不得有色差**」，切换差异改由**底色 / 面板色 / 文字色**承担。

#### 1.10.3.1 设计令牌表

**① 色彩令牌（`theme.THEMES`，随主题变）**

| 令牌 | CSS 变量 | 深色（dark） | 浅色（light，**默认**） | 说明 |
|---|---|---|---|---|
| 画布底 | `--bg` | `#0F172A` | **`#F8FAFC`** | 页面底色（**弃纯黑纯白**） |
| 面板 | `--panel` | `#1E293B` | `#FFFFFF` | 卡片 / 侧栏 / 顶栏底 |
| 次级面 | `--panel2` | `#334155` | **`#F1F5F9`** | 输入框 / 悬浮层底 |
| 浮层 | `--float` | `#1E293B` | `#FFFFFF` | 下拉浮层底 |
| 描边 | `--border` / `--border2` | `rgba(148,163,184,.16)` / `.28` | `#E2E8F0` / **`#CBD5E1`** | 分隔线 / 边框 |
| 正文 | `--text` | `#F1F5F9` | **`#1E293B`** | 主文字 |
| 次级文字 | `--text2` | `#94A3B8` | **`#64748B`** | 说明 / 元信息 |
| 弱化文字 | `--text3` | `#64748B` | `#94A3B8` | 标签 / 占位 |
| **主色** | `--green` | **`#10B981`** | **`#10B981`** | **深浅相同**（P3 品牌色统一） |
| 绿底文字 | `--green-ink` | `#052E24` | `#FFFFFF` | 主色底上的文字 |
| 绿弱化 | `--green-dim` | `rgba(16,185,129,.12)` | `rgba(16,185,129,.08)` | 高亮底 / 光晕 |
| 绿描边 | `--green-b` / `--green-b2` | `.32` / `.45` | `.20` / `.32` | 主色描边 |
| 选中态 | `--sel` | `rgba(16,185,129,.14)` | `rgba(16,185,129,.10)` | 选中行 / 禁用底 |
| 警告 | `--warn` | `#F59E0B` | **`#F59E0B`** | **仅状态提示** |
| 错误 | `--err` | `#EF4444` | **`#EF4444`** | **仅状态提示** |
| 信息 | `--info` | `#10B981` | **`#10B981`** | **仅状态提示**（与主色同值） |

> **功能色严格只用于状态提示**，不滥用主色。hover `#059669` / 禁用 `#6EE7B7` 直接写在 CSS 中（不占 CSS 变量位）。

**② 结构令牌（`theme._STRUCT`，与主题无关，深浅共用）**

| 令牌键 | 值 | CSS 变量 | 说明 |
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
| `dur` | `180ms` | `--dur` | 动效时长（150–200ms 区间内） |
| `ease` | `cubic-bezier(0.16, 1, 0.3, 1)` | `--ease` | 缓动曲线（ease-out 变体） |

> **渲染机制**：`palette_css(theme)` 按 `_VAR_MAP` 逐项生成 `:root{...}` 声明，**颜色令牌优先、结构令牌兜底**（`tokens[key] if key in tokens else _STRUCT[key]`）——结构部分**深浅两主题输出完全相同**。
>
> ⚠️ **v0.7.0 实测坑（已修复）**：`design.COMPONENT_CSS` 大量引用 `var(--dur)` / `var(--ease)`——初版 `_STRUCT` **只登记 9 项、漏了动效两项**，浏览器中变量无定义会导致**整条 `transition` 声明失效**、过渡动画不生效。现已补登（`_STRUCT` 共 **11 项**、`_VAR_MAP` 共 **29 项**），并由 `tests/test_web_v070.py::test_motion_tokens_registered` 守护（断言 `_STRUCT["dur"] == design.DUR` / `_STRUCT["ease"] == design.EASE`）。

**③ 排版与尺寸常量（`design.py`）**

| 常量 | 值 | 说明 |
|---|---|---|
| `FONT_H1` / `FONT_H2` / `FONT_BODY` / `FONT_AUX` | `16px` / `14px` / `14px` / `12px` | **四级字号**（v0.6.0 的 `FONT_TITLE`/`FONT_SUB`/`FONT_BODY`13px/`FONT_AUX` 已重命名重取值） |
| `LINE_H1` / `LINE_H2` / `LINE_BODY` / `LINE_AUX` | `24px` / `22px` / `20px` / `18px` | 配套行高（**字号与行高成对使用**） |
| `TOPBAR_H` / `SIDEBAR_W` | `48px` / `240px` | 顶部栏高度 / 侧边栏宽度 |
| `CONTENT_W` / `CONTENT_W_CHAT` | `1200px` / `900px` | 管理页 / 问答页内容区最大宽度 |
| `GAP_MODULE` / `PAD_CONTENT` / `ROW_H` | `24px` / `16px` / `40px` | 统一间距（沿用 v0.6.0） |
| `DUR` / `EASE` | `180ms` / `cubic-bezier(0.16, 1, 0.3, 1)` | 动效时长与缓动（ease-out 变体，150–200ms 区间内） |
| `LEVEL_COLORS` | primary `#10B981` / info `#10B981` / warn `#F59E0B` / error `#EF4444` / muted `#64748B` / blue `#3B82F6` | 语义色（**蓝为新增**，employee 角色标签用） |
| `FILE_TYPES` | md→`MD` / txt→`TXT` / pdf→`PDF` / docx→`W` | 文件类型元数据（图标字符由单字母改为两字母式） |

#### 1.10.3.2 布局框架表

| 区域 | 结构 | 实现要点 | 落地状态 |
|---|---|---|---|
| **全局顶部栏** | **48px** 固定顶栏，贯穿全站：左 Logo + 产品名「知库」→ 中全局搜索 → 右空间胶囊 / 主题切换钮 / 用户头像菜单 | `st.container(key="topbar")` 取 `.st-key-topbar` 钩子 + CSS `position: fixed`（`z-index: 9999`）；5 列布局 `st.columns([2, 4, 2, 0.6, 2])`；**用户信息由侧边栏底部迁至此处** | ✅ 已实现（**全局搜索为视觉占位，未接真实搜索**） |
| **侧边栏** | **240px** 固定左栏：品牌行 + 折叠开关 → 问答区（问答 / 会话列表）→ 分割线 → 管理区（文档管理 / 用户与权限 / 知识库空间 / 运行日志，仅 admin 可见）→ 最近会话（仅问答端）→ 分割线 + 退出登录 | 宽度由 `--sidebar-w` 驱动；**分组标题 + 分割线**分区；**选中态 = 左侧 2px 绿条 + 浅绿背景**（`a[data-testid="stPageLink-NavLink"][disabled]::before`）；**折叠态**——⚠️ **v0.8.0 修订**：原用 `<script>` 写 `data-collapsed="true"` → **死代码**（`<script>` 不执行，侧栏从未真正收起）；现改为**服务端直接输出 `<style>`** 收窄侧栏（**实测 240px → 1px**），见 §1.10.5 | ✅ 已实现（**v0.8.0 修好折叠**） |
| **内容区** | **流体布局 + 最大宽度限制**：问答页 **900px**（阅读视线）/ 管理表格页 **1200px**，左右边距 **24px** | 由 `shell.open_layout` 按 `side_kind` **覆写 `:root` 的 `--content-w`**（`<style>:root{--content-w:...}</style>`），CSS 侧 `max-width: var(--content-w, 1200px)`；`padding-top: calc(var(--topbar-h) + 20px)` 为顶栏让位 | ✅ 已实现 |
| **登录页** | **左右分栏**：左 **40%** 品牌价值区（渐变 `#0F172A`→`#134E4A`→`#065F46` + 知识图谱 SVG + slogan「企业知识智能问答系统」+ 三条能力点）；右 **60%** 垂直居中放登录卡片（**360px 宽 / 32px 内边距**） | `.login-side`（`position: fixed` 宽 40%）+ `st.container(key="login_card")` 取 `.st-key-login_card` 钩子（`margin-left: 40%` + `min-height: 100vh` 垂直居中）；**卡片本体 = tabs 容器**（只给 tabs 加卡片底，避免双层卡片）；`@media (max-width: 900px)` 窄屏隐藏左侧 | ✅ 已实现 |

#### 1.10.3.3 `feedback.py` 模块签名表（v0.7.0 新增模块）

| 函数 | 签名 | 说明 | 边界 |
|---|---|---|---|
| `notify` | `(message: str, kind: str = "success") -> None` | 登记一条 Toast（写 `st.session_state["toast_queue"]`） | 队列不存在时自动建；`kind` ∈ `success`/`error`/`warn`/`info`，**不校验** |
| `render_toasts` | `() -> None` | 渲染待发 Toast（右上角固定浮层），**并清空队列** | 队列为空 → 直接返回，不渲染 DOM |
| `request_confirm` | `(title: str, detail: str, confirm_label: str = "确认", danger: bool = True) -> None` | 请求二次确认：写 `_confirm_req` 标记 + `st.rerun()` | **内部触发 rerun**；`detail` **不自动转义**（含 HTML 由调用方负责） |
| `confirm_dialog` | `(title: str, detail: str, confirm_label: str = "确认", danger: bool = True) -> None` | 危险操作二次确认弹窗（`@st.dialog("请确认操作", width="small")`） | 点「确认」→ 写 `_confirm_ok = True` + rerun；点「取消」→ **不写任何标记** |
| `consume_confirm` | `() -> bool` | 检查并消费确认结果（`True` = 用户已确认） | **消费即清零**（返回 `True` 后再调返回 `False`）；同时 `pop` 掉 `_confirm_req` |
| `maybe_dialog` | `() -> None` | 页面侧调用：若有待确认请求则弹框（**应在页面顶部调用**） | 仅当 `_confirm_req` 存在**且** `_confirm_ok` 为假时弹窗 |

> **三步调用协议**：① 危险操作 → `request_confirm(...)`（写标记 + rerun）；② 页面顶部 `maybe_dialog()` → 弹 `st.dialog`；③ 用户确认 → `consume_confirm()` 返回 `True` → 执行真正的操作。
>
> **挂载点**：`shell.open_layout` 内统一调 `feedback.render_toasts()` + `feedback.maybe_dialog()`——**每页自动具备** Toast 与二次确认能力。
>
> **当前接入范围**：问答页（新建会话 / 清空对话）+ 侧栏会话操作（置顶 / 删除会话）。**管理端四页尚未接入**（文档删除 / 批量删除 / 改角色**仍无二次确认**）。

#### 1.10.3.4 `design.py` v0.7.0 新增 API 表

| 接口 | 签名 | 说明 | 边界 |
|---|---|---|---|
| `stat_card` | `(label: str, value, unit: str = "", hint: str = "", icon: str = "") -> str` | 统计概览卡 HTML（左侧图标 + 加粗数字 + 灰色说明） | **v0.7.0 在末尾追加第 5 个参数 `icon`**（向后兼容，既有 4 参调用无需改）；`icon` **原样插入不转义**；`unit`/`hint`/`icon` 为空则对应节点不渲染 |
| `toast` | `(message: str, kind: str = "success") -> str` | 右上角 Toast HTML（`div.toast-wrap` > `div.toast {kind}` > `span.t-dot` + 文案） | 文案经 `esc` 转义；`kind` 非法 → 落基础样式 |
| `empty_art` | `(kind: str = "doc") -> str` | 空状态插画：**纯 SVG 线性插画**（72×72 视窗，16px 线性风格） | `kind` ∈ `doc`/`chat`/`search`；**未知 kind → 回落 `doc` 插画**（`arts.get(kind, arts["doc"])`，不抛异常）；SVG 用 `currentColor` 描边，由外层容器控色 |
| `inject_design` | `() -> None` | 注入 `COMPONENT_CSS` | 幂等；**v0.7.0 CSS 大幅重写**——按 17 个分区组织：基础重置与排版 / 全局布局框架（顶栏 + 侧栏）/ 卡片·阴影·圆角 / 状态胶囊与标签 / 按钮四态 / 表单控件 / Tabs / 复选框与下拉框 / 列表与表格 / 统计卡 / 状态栏 / 对话区 / 输入区 / 上传区 / 空间卡与日志终端 / 登录页 / **动效与焦点态**。**v0.7.0 收口再补三处通用规则**：`.stExpander` 浅色摘要条、`[class*="st-key-mod_"]` 卡片容器原语、`.sp-check` 定位改左上角 |

**v0.7.0 新增 CSS 类清单**（样式挂钩点）：

| 类名 | 用途 | 落地情况 |
|---|---|---|
| `.side-collapse` | 侧边栏折叠开关 | ✅ 已用（`nav.sidebar` 的 `side_collapse` 按钮） |
| `.empty-art` | 空状态插画容器 | ⚠️ **实际类名是 `.empty-state` + `.es-art`**（`design.py` 中**无** `.empty-art`）；插画本体由 `empty_art()` 返回的 `<svg>` 承担 |
| `.msg-actions` | 消息 hover 操作条 | ✅ 已用（`chat.py` 的 `_msg_html`） |
| `.cite-block` | 引用来源可折叠灰卡（`<details>`） | ✅ 已用 |
| `.sp-check` | 空间卡**左上角**对勾（规格 §二 5） | ✅ 已用（`pages/admin/spaces.py` 渲染；定位已在 design.py 统一为 `top/left`） |
| `.toast` / `.toast-wrap` / `.toast.success` / `.toast.error` / `.toast.warn` / `.toast.info` / `.toast .t-dot` | 右上角 Toast 浮层 | ✅ 已用（`feedback.py` + `design.toast` 共用；**已接入**问答页、侧栏会话操作、文档管理页、用户与权限页） |
| `.stat-card .sc-icon` | 统计卡左侧图标 | ✅ 已用（`pages/admin/docs.py` 传入 📄 / 🧩 / 💬 / ⚡；`pages/admin/spaces.py` 传入 📁 / 📄 / 🧩 / 🎯） |
| `.upload-zone .uz-icon` | 上传区图标 | ✅ 已用（`pages/admin/docs.py` 渲染 `⬆`） |
| `.stExpander` | **折叠区块浅色摘要条**（Streamlit 默认深色底，浅色主题突兀） | ✅ v0.7.0 统一到 design.py；`pages/admin/users.py` 权限树已用 |
| `[class*="st-key-mod_"]` | **卡片容器原语**（白底 + 8px 圆角 + 一级阴影 + 标题栏） | ✅ v0.7.0 新增到 design.py；解决「HTML 标签包不住 widget → `.card` 类用不上」的通用问题；`pages/admin/users.py` 三模块卡片已用 |
| `.mod-head` / `.mh-idx` / `.mh-title` / `.mh-aux` | 卡片标题栏（序号徽标 + 标题 + 右侧说明） | ✅ 配合上一条使用（`pages/admin/users.py`） |
| `.tree-group` / `.tg-count` | 权限树分组标题与计数徽标 | ✅ 已用（`pages/admin/users.py`） |
| `.log-term` / `mark` | 日志等宽字体 + 关键词高亮 | ✅ 已用（`pages/admin/logs.py`） |
| `.pager` / `.pg-info` / `.pg-num` | 日志分页条 | ✅ 已用（`pages/admin/logs.py`） |
| `.gp-plus` | 「新建空间」加号卡 | ✅ 已用（`pages/admin/spaces.py`） |

#### 1.10.3.5 技术约束小节（v0.7.0 实战，写代码前必读）

| # | 约束 | 说明 |
|---|---|---|
| **①** | **Streamlit 组件不可被 HTML 标签包裹 → 用 container key 拿钩子** | `st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div——**标签被丢弃、widget 掉出容器**（v0.6.0 已踩过，v0.7.0 再遇一次）。**v0.7.0 新解法**：`st.container(key="topbar")` → `.st-key-topbar`；`st.container(key="login_card")` → `.st-key-login_card`；再用 CSS 定位整块。**markdown 只画纯装饰**，组件样式用 CSS 选择器作用于其所在容器 |
| **②** | **自绘 fixed 顶栏要处理 `stHeader` 遮挡** | Streamlit 自带的 `[data-testid="stHeader"]` 是 **fixed 顶层元素**，会**盖住**自绘顶栏——点击主题钮时 `elementFromPoint` 命中 header，**按钮收不到事件**（表现为「按钮点不动」）。**解法**：`[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }` + `[data-testid="stHeader"] * { pointer-events: none !important; }`，顶栏 `z-index: 9999` |
| **③** | **表格列对齐必须用同权重 `st.columns`** | 表头与数据行**必须用同一套列权重**（如 `W = [0.5, 3.4, 0.9, 1.4, 1.5, 0.8]`）——Streamlit 两侧按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），故**天然严格对齐**。**不要**用 HTML `<table>` 与 `st.columns` 混排（数据列与表头必然错位——v0.5.2 的已知缺陷） |
| **④** | **字体栈需两处同步** | 自绘内容走 `--font`；Streamlit **原生组件**走 `theme.streamlit_theme()` 的 `font` 字段——两处须用**同一套字体栈**，否则原生组件与自绘内容字体不一致 |
| **⑤** | **主色深浅同值时的切换观感** | P3 让深浅两主题主色相同（品牌统一）——切换主题的**视觉差异只体现在底色 / 面板色 / 文字色**，切换按钮靠图标（☀/🌙）表达当前态 |

#### 1.10.3.6 v0.7.0 落地状态标注（规格 ↔ 实现差异）

> 规格的部分细节在 Streamlit 的组件能力边界内**无法 100% 还原**。此处登记差异口径，功能规格说明书 §6.3 / §6.6 有逐条 ✅/⚠️/⏸️ 标注。

| 规格条目 | 实现口径 | 原因 |
|---|---|---|
| 顶栏「**全局搜索**」 | ⚠️ **纯装饰占位** | 未接真实搜索（需跨会话 / 文档 / 用户的统一检索后端）——**v0.8.0 仍为纯装饰**（见 §1.10.5 §1.10.5.5） |
| 顶栏「**通知**」入口 | ⏸️ **未渲染** | 无通知中心数据源——**v0.8.0 仍未渲染** |
| 消息「**复制 / 重新生成**」 | ⚠️ **按钮已渲染但无逻辑** | 消息区是自绘 HTML，HTML 按钮无法触发 Streamlit rerun；重新生成还需**保留上一轮问题与检索上下文**（当前 `messages` 未保留）——**v0.8.0 未改** |
| 输入框「**附件上传**」 | ⚠️ **图标为伪元素**（`pointer-events: none`） | `st.chat_input` **不支持附件**（无上传参数），需自建输入组件——**v0.8.0 未改** |
| 权限「**树形结构**」 | ✅ **已实现**（`st.expander` 按目录分组折叠） | Streamlit **无真正的树控件**（`st.tree` 不存在）——用 `st.expander` 分组折叠近似；分组规则：按 `Path(source).parent.name`，无目录归「根目录」组，组名字典序排序。**v0.8.0 补做了层级视觉**（父节点展开/折叠箭头 + 文件夹图标；子节点左缩进 26px + 导引竖线 + 横向连接短线），但**控件语义仍是 expander**（见 §1.10.5 §1.10.5.5） |
| 权限「**全选 / 反选**」 | ✅ **已实现**（真写库） | 「全选 / 反选」+ 组级「全选本组 / 取消本组」；写 `doc_visibility` 后调 `bootstrap.clear_graph_cache()` 重建 BM25 语料 |
| 文档列表操作列「**下载 / 权限设置**」 | ✅ **已实现**（三个按钮，hover 才显示） | 下载读源文件；权限设置就地翻转 employee 可见性；删除走二次确认。**v0.8.0 改「绿色文字按钮」形态**（见 §1.10.5 §1.10.5.2） |
| 统计卡「**左侧图标**」 | ✅ **已实现**（`stat_card(..., icon=...)` 已启用） | 文档页 📄 / 🧩 / 💬 / ⚡；空间页 📁 / 📄 / 🧩 / 🎯。**v0.8.0 追加第 6 参 `tone`（显式色系）**，但**页面尚未显式传参**（见 §1.10.5 §1.10.5.2） |
| 上传区「**图标**」 | ✅ **已实现**（`⬆`，`.uz-icon`） | 虚线框 + hover 变浅绿 + 图标/标题/格式小字**居中**；**v0.8.0 追加**：图标放大 + 主文案加粗 + 格式与入库说明**分两行**次级灰 |
| 空间卡「**左上角对勾**」 | ✅ **已实现** | `.sp-check` 定位已在 design.py 统一为 `top/left`；`pages/admin/spaces.py` 已渲染；另有「新建空间」加号卡（`.gp-plus`，虚线描边）。**v0.8.0 追加右上角「当前」角标 `.sp-flag`**（见 §1.10.5 §1.10.5.2） |
| 角色「**改彩色标签替代表格内下拉框**」 | ✅ **已实现**（标签 + 行尾 popover 切换） | 表格内**只显示彩色标签**（admin 绿 / employee 蓝），下拉框已移除；切换入口为行尾「改角色」按钮 → `st.popover` → `st.radio` → 「确认修改」→ **再弹二次确认框** → 写库；**防自降级**：当前登录用户自己那行 popover `disabled=True`。**v0.8.0 改「全局次按钮」形态**（见 §1.10.5 §1.10.5.2） |
| 日志「**关键词搜索 + 高亮 + 分页**」 | ✅ **已实现** | 搜索框过滤 + `<mark>` 高亮命中片段；每页 50 行 + 上一页/下一页 + 页码（**每个级别各自独立页码**）；**v0.8.0 级别筛选由 `st.tabs` 改为胶囊式分段控件**（见 §1.10.5 §1.10.5.2） |
| 管理端 **Toast / 二次确认接入** | ✅ **四页全部接入** | `feedback.py` 与 `shell.open_layout` 挂载已就绪；**文档删除 / 批量删除 / 改角色**均走 `request_confirm` + `consume_confirm`；载荷另存页面自己的 session key（`_delete_target` / `_role_req`） |
| 空状态（**管理端四页**） | ✅ **已接入插画** | 文档页（无文档）、空间页、日志页（无日志 / 无匹配）均用 `design.empty_art`；权限矩阵无文档时用 `st.info`（内容本身即提示，无需插画） |
| **完整 ARIA 标注 / 屏幕阅读器适配** | ⏸️ **未做** | 键盘 Tab 焦点态已做（`:focus-visible` 2px 主色描边）——**v0.8.0 仍未做**（见 §1.10.5 §1.10.5.5） |
| **`--dur` / `--ease` CSS 变量登记** | ✅ **已补登**（`_STRUCT` 11 项 / `_VAR_MAP` 29 项） | 初版漏登动效两项 → 浏览器无定义 → 整条 `transition` 失效。已由 `test_motion_tokens_registered` 守护 |

### 1.10.4 v1.1 前后端分离演进（api 网关 + frontend SPA）

> **依据**：《前后端分离演进方案-architecture-evolution.md》。演进**不重写业务内核**（agent/retrieval/qa/document/auth/db 原样复用），仅新增 `src/api/`（FastAPI 网关）与 `frontend/`（Vue 3 SPA）两层，Streamlit 降为 SSR 兼容形态。JWT 令牌承载从 `session_state` 演进为 `Authorization: Bearer` 头（双形态共用 `auth_jwt` 签发/校验，令牌互认）。
> **✅ v1.2 更新（2026-10-22）**：Streamlit 已彻底移除（`src/web/` 删除）——`auth_jwt` 权威实现上移 `src/api/auth_jwt.py`、`stream_answer` 内聚 `src/api/chat.py`，「SSR 兼容形态 / 双形态令牌互认」就此历史化，**唯一 Web 形态**为 FastAPI :8000 + Vue SPA。

#### src/api/app.py（FastAPI 入口）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `create_app` | `() -> FastAPI` | 组装：CORS 中间件（白名单可配）+ 路由注册（auth/chat/sessions/docs/admin）+ 静态托管 `frontend/dist`；`uvicorn src.api.app:app` 启动 |
| `get_current_user` | `(Authorization: str = Depends(oauth2_scheme)) -> dict` | 解析 `Bearer <token>` → `auth_jwt.verify_token` → 还原 `{id, username, role}`；失败抛 401（过期/篡改统一） |
| `require_admin` | `(user: dict = Depends(get_current_user)) -> dict` | RBAC：`auth.has_permission(user, "upload")` 否则 403（对齐现 `bootstrap.require_admin`） |

#### src/api/auth.py（认证路由）

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `POST /api/auth/login` | `(body: LoginBody) -> {token, user}` | `auth.login` 校验 bcrypt → `auth_jwt.create_token` 签发 → 返回 `{token, user}`；失败 401 统一文案（防枚举） |
| `POST /api/auth/register` | `(body: RegisterBody) -> {token, user}` | `auth.register`（角色固定 employee，对齐现策略）→ 注册即登录签发 JWT |

#### src/api/chat.py（SSE 流式问答）

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `POST /api/chat` | `(body: ChatBody, user=Depends(get_current_user)) -> StreamingResponse` | 复用 `agent.graph.build_graph(cfg, user)` + 双通道 `stream_answer`：`messages` 逐块推 `event: token`（`data: {delta}`）；`values` 终态推 `event: final`（`route/answer/citations/score`）；拒答/工具/闲聊分支仅发 `final`；返回 `text/event-stream`（SSE 协议见接口设计说明书 §8.2） |

#### src/api/docs.py + admin.py（文档 / 管理端）

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `GET/POST /api/docs` | `(user=Depends(get_current_user))` | GET `list_sources`（按可见性）；POST 上传 → `load_document` → `split_documents` → `add_documents` → 清图缓存 |
| `DELETE /api/docs/{source}` | `(user=Depends(require_admin))` | **v1.42.1：先 `apply_visibility(db_path, source, False)` 撤发布授权**，再 `delete_by_source` + `delete_doc_meta` + `data/` 内源文件 unlink + 清图缓存（顺序保证中途失败不留 `doc_visibility` 孤儿行） |
| `POST /api/docs/move` | `(body: MoveBody, user=Depends(require_admin))` | 文档归类：`folder_id=None` 移出；**v1.9.7 目标校验**：`folder_exists` 为假 → 400「目标文件夹不存在」，杜绝悬空外键 |
| `GET /api/sessions` `/api/sessions/{id}/history` | `(user=Depends(get_current_user))` | `list_sessions`（user_id 过滤）/ `get_history`；**v1.9.7 明细归属校验**：先 `get_session_user` 取归属，会话不存在或非 admin 且非本人 → 404（防猜 thread_id 越权读他人问答） |
| `GET /api/admin/users` `/spaces` `/logs` | `(user=Depends(require_admin))` | 复用 `bootstrap.log_lines` / chromadb 列举 / 用户表（与 SSR 管理端同源） |

#### src/api/auth_jwt.py（JWT 签发/校验）

> 与 `web/auth_jwt.py` **同一实现**（双端共用 `JWT_SECRET`，令牌跨形态互认）。演进落地时二选一：① 迁移至 `src/api/` 并让 `web/` import 之；② 保留 `web/auth_jwt.py` 为权威实现，`api/` import。签名见 §1.10 auth_jwt 小节（create_token / verify_token 不变）。

#### frontend/（Vue 3 SPA，演进后，用户拍板 Vue 3 + Vite + Element Plus）

```
frontend/
├── index.html / vite.config.ts / package.json
├── src/
│   ├── main.ts / App.vue / router/index.ts（路由守卫：无 token / 401 → 登录）
│   ├── api/         # axios 实例（拦截器带 Authorization: Bearer）+ SSE 消费（fetch ReadableStream）
│   ├── stores/      # Pinia：auth（token localStorage + user）+ chat（会话状态）
│   ├── views/       # LoginView / ChatView（SSE 流式 + 引用角标 :target）/ SessionsView / KbOverviewView / ProfileView / admin/*（dashboard/docs/users/spaces/logs）
│   ├── components/  # AppIcon.vue（lucide 线稿内联图标组件）+ Element Plus 组件
│   └── styles/      # 设计令牌 CSS 变量（--zhiku-* 暖白石灰 + 翡翠体系，登录页/主界面同源）
└── dist/            # 构建产物，由 FastAPI 静态托管
```

#### v1.5 主界面重构（2026-10-23，设计稿驱动）

> **依据**：`docs/设计-design/主界面重构-design/`（10 页高保真 + project-shell 应用壳权威 partial + colors_and_type.css 令牌契约；solo-design 双门禁 0 错误 0 警告）。视觉语言与登录页 v2 完全同源：暖白石灰 stone 底 `#FAFAF9` + 翡翠点缀 `#10B981` + 深林绿主按钮 `#047857`（统一 `--zhiku-*` 令牌）。

| 变更 | 内容 |
|---|---|
| 应用壳 | `MainLayout.vue` 重写为设计稿壳：56px 顶栏（Logo + admin 徽标 + 用户下拉）+ 216px 侧栏（用户区 4 项 / 管理区 5 项分组）+ page-main；导航高亮按 `route.name` 对齐 |
| 令牌 | `styles/tokens.css` 升级为 `--zhiku-*` 全语义令牌（background/card/primary/muted/border/ring/radius/shadow/状态色/mono 字体 + 布局/动效变量），旧别名兼容层保留；EP 主色 `--el-color-primary` 对齐翡翠绿色阶 |
| 问答页 | 双态合一：无消息 → 欢迎态（眉题 + 4 建议 chips + 引用溯源说明）；有消息/流式 → 对话态（用户气泡圆角 16/16/4/16、AI 白卡 + 引用角标 `[n]` 可点击锚点 + 来源卡左翡翠边 + 流式骨架条）；**SSE 消费逻辑（chatStream / 转义 / final 兜底）原样保留** |
| 会话列表 | 筛选段控（全部/本周/更早）+ 关键词搜索 + 统计带（总会话/总轮次/本周新增）+ 表卡；「查看」经 `localStorage.zhiku_thread` 回问答页续聊（ChatView 挂载时恢复历史） |
| 新增 3 页 | `/kb-overview` 知识库概览（4 格数据带 + 文档分布卡（占比条）+ 使用指引）、`/profile` 个人中心（账号卡 + 偏好卡（引用角标开关 `zhiku_pref_cite`）+ 关于卡）、`/admin/dashboard` 管理总览（KPI 带 + 最近会话 + 最近日志），路由注册（dashboard 带 `meta.admin` 守卫） |
| 管理端改版 | docs（搜索/类型段控 + 已就绪徽标 + 深林绿主按钮上传）、users（统计行 + 角色徽标）、spaces（空间卡栅格 + 默认徽标）、logs（级别段控 + mono 日志表 150/80/1fr 网格）——均按真实接口取数，不造无后端支撑的控件 |
| 后端 | `GET /api/sessions` 新增 `?limit=`（默认 20，钳制 1..500）；`app.py` 新增 `SPAStaticFiles` history 路由回退（非 `/api` 路径 404 → `index.html`，刷新 `/sessions` `/admin/*` 不再 404，API 404 语义保留） |

#### v1.5.1 前端缓存策略根治（2026-10-23）

> **背景**：v1.5 全量重建后 hash 变更，浏览器缓存的旧 `index.html` 引用已删除的旧 chunk → 页面脚本不挂载 → 「登录点击无反应」（同类问题第二次复发）。根因：静态托管未对 HTML 入口下发缓存控制头。

| 变更 | 内容 |
|---|---|
| 缓存中间件 | `app.py` 新增 `cache_control` HTTP 中间件：响应 `Content-Type: text/html`（含 SPA 回退产物）→ `Cache-Control: no-cache`（每次协商校验，发新版立即生效）；`/assets/*`（文件名含内容 hash）→ `Cache-Control: public, max-age=31536000, immutable`（长缓存一年）；API 路径不受影响 |
| 效果 | 后续每次发新版，浏览器自动拉取最新 `index.html` → 自动加载新 hash chunk，彻底消除「需手动 Ctrl+F5 强刷」的问题 |

#### v1.5.2 来源卡聚合与正文加粗（2026-10-23）

> **背景**：用户反馈回答完成后来源卡不美观——同一文件 4 个片段各占一行、每行重复完整本地路径（暴露盘符）；正文 `**加粗**` 星号原样显示。

| 变更 | 内容 |
|---|---|
| 来源卡聚合 | `ChatView.vue` 新增 `groupCites`：同一文件多片段合并为一张卡（眉题「引用来源 · N」+ 文件名（仅取 basename，不显示完整路径）+ 「N 处」翡翠徽标 + 节标题胶囊 chips），正文角标 `[n]` 锚点改挂 chips（`:target` 高亮保留），溯源能力不变 |
| 正文加粗 | `renderAnswer` 渲染链升级为 `esc → bold → citeify`：极简 `**text**` → `<strong>`（在转义后执行，无注入风险） |

#### v1.6 对齐 WeKnora：应用壳 / 登录页 / 三新页（2026-10-23，设计稿驱动）

> **依据**：`docs/设计-design/v1.6对齐WeKnora-design/`（7 页高保真 + project-shell 应用壳权威 partial；用户对标腾讯 WeKnora 企业级知识库框架的 UI 与功能形态拍板）。圆角令牌升级三档（sm 4 / md 8 / lg 14），`--sidebar-w` 260px。

| 变更 | 内容 |
|---|---|
| 应用壳（无顶栏纯侧栏） | `MainLayout.vue` 重写：删除 56px 顶栏，改 **260px 纯侧栏**——品牌行（Logo + 知库 + Lite 徽标 + bell/search/panel-left 收起钮 `collapsed` ref）+ 主导航 5 项（新对话/知识库/智能体/产物/工具箱）+ admin「管理」分组 5 项 + **会话区**（`GET /api/sessions?limit=50`，点击 `?thread=s.id` 续聊，监听 `zhiku:sessions-updated` 自定义事件刷新）+ 底部用户卡 el-dropdown（会话列表/个人中心/退出）；`.is-collapsed` 与 `<960px` 媒体查询均收窄 72px 图标栏 |
| 登录页（左右分栏轮播） | `LoginView.vue` 重写：左侧深绿品牌区（brand-panel 渐变 `#06231E→#0A382F` + logo 行 + slogan「让企业知识触手可及」+ 4 能力 pills + **纯 CSS 4 帧轮播 16s** + 圆点指示）；右侧表单区（seg-tabs 登录/注册 + **原生 input + 手动校验** `validateLogin/validateRegister` 替代 el-form + 密码强度条按档位统一颜色 + 信任行 3 徽标）；业务逻辑保留（doLogin/doRegister / REMEMBER_KEY / 混合硬门槛强度口径与后端一致） |
| 问答页 | `ChatView.vue` 重写：本地会话栏移除（上移壳层）；欢迎态 720px hero（badge + 标题「Hi，我是知库，让你的知识触手可及」+ 输入卡（model chip + paperclip + send + 4 建议 chips））；对话态 860px 消息流（用户气泡 brand-wash / AI 卡 + **引用聚合卡（v1.5.2 口径原样保留）** + 新增「查看产物」链接 → /artifacts + 流式骨架）；吸底输入区；`watch(route.query.thread)` 响应壳层会话切换；`AGENT_STARTERS` 经 `?agent=` 预填输入框 |
| 新增 3 页 | `/agents` 智能体（**前端常量 4 预设卡** quick/deep/kb/data：icon + desc + caps chips + starter，`start()` → `/chat?agent=key`，不建后端表）；`/artifacts` 产物（`GET /api/artifacts` 渲染卡片栅格，类型 tabs 由数据动态生成 `[...new Set(...)]`，搜索，`openSource()` → 打开最近引用会话）；`/toolbox` 工具箱（`GET /api/tools` 渲染分组卡：enabled 徽标 + 工具名 chips，MCP 服务/技能管理双 tab，技能管理为空态占位） |
| 统一页头 | 新建 `components/PageHeader.vue`：图标徽标（38px brand-wash 底）+ 标题 + 灰描述 + `#actions` 插槽；**垂直内边距 24px 0 18px、无水平内边距**（水平缩进由各页根容器统一 `padding: 0 28px 28px` 负责，避免双重缩进）；8 个存量页（sessions/kb-overview/profile/admin×5）全部接入 |
| 后端 | **新增 `GET /api/artifacts`**（`src/api/artifacts.py` + `db.list_artifacts`：JOIN qa_record×session（refused=0 AND citations 非空）按 source 聚合 count（同回答内同文件去重）/sections/last_time/from_sessions/session_ids + **`_artifact_type` 扩展名类型推断**（md/docx/pdf→文档、xls/xlsx→表格、ppt→演示文稿、图片/网页/数据），last_time 倒序；admin 全量 / 员工仅本人；**不建新表，纯 citations 派生**）；**新增 `GET /api/tools`**（`src/api/tools.py`：local = `get_local_tools()` 注册表 name+desc（截断「（」前）+ `enabled=bool(cfg.tools_enabled)`；mcp = `enabled=bool(cfg.tools_enabled and cfg.mcp_command)`，desc 含启动命令或未配置说明） |
| 实测 | 构建通过（vue-tsc 0 错误）；Puppeteer 实测登录/欢迎态/智能体/产物（类型徽标 + 空 tab 消失 + 「来自」ellipsis 修复）/工具箱/知识库概览/管理总览/问答链路（拒答分支 + 历史会话引用渲染）全通过；pytest 90/90 |

#### v1.7 全面对齐 WeKnora 第二期：四 Stage（2026-10-23）

> **背景**：v1.6 完成「对齐 WeKnora」形态与信息架构后，四方向功能深化（问答体验 / 知识库管理 / 平台能力 / Wiki+图谱）按迭代计划实施，四个 Stage 独立提交。新增数据表：`folder` / `doc_meta` / `chunk`（UNIQUE(doc_source,chunk_index)）/ `ingest_task` / `memory` / `wiki_page`（slug UNIQUE）/ `wiki_edge`（UNIQUE(src,dst)），测试 93→96→98→99 递增，最终 pytest **99/99**。

| 变更 | 内容 |
|---|---|
| Stage1 问答体验 | `api/chat.py` SSE 三通道（messages/values/updates）捕获节点生命周期：`_NODE_STAGES` 映射（rewrite_node→(rewrite,retrieve)、classify_node→(retrieve,generate)、五个回答节点→(generate,None)），新增 `event: stage {stage,status}`；`document/indexer.py` `_with_chunk_index()` 注入 `chunk_index` 元数据 + 稳定 ID `f"{source}::{i}"`（重入库同 id 覆盖防 Chroma 随机 ID 漂移）+ `get_chunk_by_index()`（`where={"$and":[{source},{chunk_index}]}`）；`guard/citation.py` citation_details 透传 chunk_index（旧索引 None）；新增 `GET /api/docs/chunk`（`_visible_source_or_404` 可见性闸）；前端 `ChatView.vue`：STAGE_STEPS 三步指示条（running 翡翠脉冲 `mstPulse` / done 打勾）、引用切片浮层（Teleport to body 380px，旧索引降级提示「该引用来自旧版索引」）、重新生成（纯前端 pop 最后一轮 AI 消息重发）、问题大纲锚点条（pgt-outline，≥2 问显示）、事件委托 `onFlowClick`（`.ma-cite` preventDefault + `.mar-sec`） |
| Stage2 知识库管理 | `db.py` 四新表 + CRUD：`upsert_doc_meta`（ON CONFLICT，chunk_count COALESCE 保留）/ `list_doc_meta` / `delete_doc_meta` / `set_doc_folder` / folder 五件套（`delete_folder` 子文件夹上提 + 文档归 NULL）/ `replace_chunks`（整文档先删后插 + 自动补建 doc_meta）/ `get_chunks` / `get_chunk` / `update_chunk_content`（返回定位 dict）/ `create_task` / `finish_task`（stages 时间线 JSON）/ `list_tasks`（反序列化）；`api/docs.py` 重写为**三路由组**（router + chunk_router `/api/chunks` + task_router `/api/tasks`）：`_chunk_rows`（sha256 content_hash + chroma_id）、`_sync_chunks`、`_split_and_add`（stages 时间线 load/split/embed）、`_reindex_one`（BackgroundTasks，优先原路径回退 data_dir/<文件名>）；端点：POST /docs（上传双写）、POST /docs/reindex、GET/POST /docs/folders、PATCH/DELETE /docs/folders/{id}、GET /docs/{source}/chunks（origin: sqlite\|legacy）、PUT /chunks/{id}（内容未变 changed=false 跳过重嵌入；重嵌入 = collection.delete + add_documents 同 chroma_id）、POST /docs/move、GET /tasks（require_admin）；前端 `FolderTree.vue` 新建（roots computed / childrenOf / hover 操作钮）+ `DocsView.vue` 重写（232px 文件夹树 + 未分类 + 状态徽标 + 切片抽屉 el-drawer + 归类对话框）+ `TasksView.vue` 新建（阶段时间线芯片 + 失败原因）+ MainLayout adminNav 加任务中心 + 路由 `/admin/tasks` |
| Stage3 平台能力 | `db.py` memory 表（user_id/content/source_session_id/status pending\|confirmed\|rejected）+ `create_memory` / `list_memories` / `update_memory`（user_id 归属隔离）/ `delete_memory`；`agent/graph.py` `_MEMORY_SYSTEM` 提示词（50 字内 / 无输出「无」）+ `memory_node`（仅 kb/casual + 非离线 + 有 thread_id，audit 后执行，失败仅 warning）+ 图边 audit_node→memory_node→END + kb_node 内 `list_memories(confirmed)[:8]` 注入；`qa/prompt.py` build_prompt 加 memories 参数（system 条款 5「与参考资料冲突时以资料为准」）；新增 `api/memories.py`（GET "" / POST /{id}/confirm / PATCH /{id} / DELETE /{id}）+ `api/models.py`（GET /api/models 只读目录：chat/embed/rerank + 检索参数，key_configured bool 不回显明文）；前端 `CommandPalette.vue` 新建（Teleport + Ctrl/⌘+K 全局 keydown + 上下/回车/Esc + defineExpose open + isAdmin 区分）+ `ModelsView.vue` 新建（三模型卡 + 检索参数 + 离线徽标）+ `ProfileView.vue` 长期记忆卡（MEM_TABS 四态 + 确认/忽略/编辑/删除） |
| Stage4 Wiki 与图谱 | `db.py` wiki_page（title/slug UNIQUE/content_md/status generating\|ready\|failed/sources JSON/error）+ wiki_edge + CRUD：`create_wiki_page`（slug=wiki-{id} 回填）/ `list_wiki_pages`（子查询 links 计数）/ `get_wiki_page` / `update_wiki_page`（COALESCE content_md）/ `delete_wiki_page`（级联双向清边）/ `replace_wiki_edges`（先删后插 OR IGNORE）/ `list_wiki_edges`（JOIN 双端标题）；`wiki/prompt.py` build_wiki_messages（# 标题 / ## 小节 / `[[页面标题]]` 最多 5 个）+ `wiki/generator.py`：collect_docs_text（collection.get(where={"source":src})，每文档 4000 字 / 总量 8000 字封顶）、parse_wiki_links、generate_page_task（BackgroundTasks；建边排除自身与未匹配；失败落 failed）；`api/wiki.py`（GET /pages、GET /pages/{id} 全员可读；POST /generate、POST /pages/{id}/retry（generating 时 409）、DELETE /pages/{id} admin；GET /graph）；前端 `WikiView.vue` 双栏 290px（mini-Markdown 渲染：esc 先行 + 代码块占位符 + `[[链接]]` 跳页 onBodyClick 委托 .wk-link + generating 3s 轮询 + 生成对话框多选文档）+ `WikiGraph.vue` 自绘 SVG 力导向（斥力 2600/d² + 弹簧 (d-130)*0.012 + 向心，200 步静态收敛，W=640 H=400，度数决定半径 8~18，点击 emit select，三状态色图例）+ MainLayout mainNav 6 项加 Wiki（book-open）+ 路由 `/wiki`（无 admin 限制） |
| 测试 | 新增 9 条：TestStageAndChunk 3（TestSSE 阶段事件 / chunk_index 注入与查询 / docs chunk 端点可见性）+ TestKBManage 3（folder CRUD 与 employee 403 / legacy→重索引→编辑→Chroma 同步 / reindex 队列+任务时间线）+ TestPlatform 2（记忆确认流 + 越权 404 + models 目录结构 + 401）+ TestWiki 6（离线生成 generating→ready / 手动建边 + graph / failed retry→ready / 删除级联 / employee 403·200 可读 / 未登录 401）；pytest **99/99** 全绿 + vue-tsc 0 错误 + 构建通过 + 浏览器实测（记忆卡确认流 / Wiki 生成 + 图谱 / stage 指示条 + 引用切片浮层） |

#### v1.7.1 Wiki 图谱建边修复（2026-10-23）

> **背景**：浏览器实测发现 Wiki 关联图谱只有 2 个孤点、0 条连线。根因：`wiki/prompt.py` 让模型「猜测」可能存在的 Wiki 主题（如 [[检索策略]]）但未注入真实页面标题，模型编造的标题在 `generator.py` 建边匹配（`t in page_titles`）时全部丢弃 → 图谱永远 0 边。

| 变更 | 内容 |
|---|---|
| 后端 | `wiki/prompt.py` `build_wiki_messages` 加 `existing_titles: list[str] \| None` 参数：human 消息追加【既有 Wiki 页面】标题列表（空列表给「（暂无其他页面）」占位），system 第 4 条改为「从列表中选出确实相关者用 [[页面标题]] 引用，最多 5 个；列表为空或确无相关可省略；严禁引用列表之外」；`wiki/generator.py` `generate_page_task` 把 `list_wiki_pages` 提前到生成前取标题映射，`existing_titles = [t for t in page_titles if t != title]` 传入 prompt，建边复用同一映射（排除自身与未匹配逻辑不变） |
| 前端 | `WikiView.vue` 图谱区新增 `.wm-graph-hint` 无边引导提示（`graphNodes.length && !graphEdges.length` 时显示「页面间暂无 [[关联]] 连线——将页面删除后重新生成，会按内容相关性自动建立关联」，虚线边框卡片样式，不遮挡 SVG） |
| 测试 | 新增 `test_prompt_injects_existing_titles`（标题注入 human / system 严禁条款 / 空列表占位 / parse_wiki_links 去重保序）；pytest **100/100** 全绿 + vue-tsc 0 错误 + 构建通过 |

#### v1.8 Stage A 模型管理（第三方模型接入，2026-10-23）

> **背景**：用户要求对齐 WeKnora 二期能力——当前对话只能用内置模型，无法像其他知识库系统一样连接第三方模型。Stage A 新增模型配置管理：`model_config` 表（OpenAI 兼容接入）+ CRUD 路由 + 对话链路按 `model_id`（或默认行）即时构建模型实例。

| 变更 | 内容 |
|---|---|
| 后端表 | `db.py` `_DDL` 尾部新增 `model_config` 表（id / name / provider DEFAULT 'openai-compatible' / base_url / api_key / model_name / temperature REAL / is_default INTEGER / creator_id REFERENCES user(id) / created_at）+ 六函数：`_sanitize_model_config`（pop api_key 回 `key_configured` bool + is_default 转 bool）、`create_model_config`（is_default=True 先 UPDATE 清其他行保证唯一默认）、`list_model_configs`（is_default DESC, id DESC）、`get_model_config`（含 api_key 服务端内部用）、`get_default_model_config`、`update_model_config`（api_key=None/'' 不改，is_default 三态）、`delete_model_config` |
| 后端工厂 | `config.py` 新增 `build_chat_model_from_config(cfg, row)`：离线模式忽略行配置返回 `OfflineChatModel`（测试链路稳定）；否则 `ChatOpenAI(model=row["model_name"], api_key=row.get("api_key") or "EMPTY", base_url=row["base_url"], temperature=row 值或 cfg.chat_temperature, streaming=True)` |
| 后端路由 | 新增 `src/api/model_configs.py` 挂 `/api/model-configs`：GET ""（`get_current_user` 全员可读）、POST / PATCH /{config_id} / DELETE /{config_id}（`require_admin`）；`ModelConfigBody`（name/base_url/model_name/api_key=""/provider/temperature/is_default）；POST 三必填校验 400；PATCH 空 api_key 保留旧 key |
| 链路透传 | `api/chat.py` `ChatBody` 预置四字段 model_id / agent_id / mention_sources / attachments（B/C/D Stage 复用）；chat 端点模型解析优先级：`body.model_id` 非空 → `get_model_config`（不存在 400「模型配置不存在」）+ `build_chat_model_from_config`；否则非离线时查 `get_default_model_config` 有则构建；`agent/graph.py` `build_graph(config, user=None, chat_model=None)`，`chat_model = chat_model or get_chat_model(config)`；`api/models.py` 目录端点追加 `"configs": list_model_configs(...)` |
| 前端 | `ModelsView.vue`：标题改「模型管理」，页头 admin「+ 新建模型配置」按钮，新增第三方配置卡区（名称/默认徽标/key_configured 徽标/model_name·base_url/编辑/设为默认/删除）+ 自绘 md-mask/md-dialog 表单（api_key password 编辑留空保留）+ CRUD 函数；`ChatView.vue`：`chat.ts` 新增 `ChatExtras` 接口（model_id/agent_id/mention_sources/attachments 全四字段一次到位）+ `chatStream` 第 6 参 extras spread 进请求体；两处模型角标（欢迎态 pw-model / 对话态 pgt-model）升级为点击弹层选择器（Teleport `.model-pop`：内置默认 + configs 列表 + 选中打勾 + mp-meta 模型名，首次打开拉 `/models`，选择持久化 localStorage `zhiku_model_id`），`modelLabel` 优先显式选中 → 默认行 → 内置名；`streamQuestion` 传 `{ model_id: modelId \|\| undefined }` |
| 测试 | `test_api.py` 新增 `TestModelConfigs`（employee 403 / 未登录 401 / 脱敏断言 key_configured + 明文不回显 / 默认互斥 / PATCH 空 key 保留 / 删除 404）+ `test_chat_with_model_id`（非法 id 400 / 合法 id 离线链路 final / 不带 model_id 行为不变）；`api_cfg` fixture patch 列表加 `api.model_configs`；pytest **102/102** 全绿 + vue-tsc 0 错误 + 构建通过 |

#### v1.8 Stage B 自定义智能体（agent 表 + 管理 + 对话注入，2026-10-23）

> **背景**：v1.6 的智能体页是前端常量 4 预设（quick/deep/kb/data，点击仅带开场白跳问答），不落库、不可自定义、对话链路也不感知——无法像 WeKnora 一样「新建智能体（人设 + 绑定文档）→ 对话内选择 → 回答遵循人设且只在绑定范围检索」。Stage B 将智能体升级为后端实体。

| 变更 | 内容 |
|---|---|
| 后端表 | `db.py` `_DDL` 尾部新增 `agent` 表（id / name / description 全称避 SQL 关键字 DESC / icon DEFAULT 'bot' / prompt / bindings TEXT 存 JSON source 数组 / is_builtin / creator_id REFERENCES user(id) / created_at）+ 函数：`_agent_row`（bindings JSON→list、is_builtin 转 bool）、`_BUILTIN_AGENTS` 种子常量（快速问答 zap / 深度推理 brain / 知识库问答 library / 数据分析师 bar-chart-3，各带风格化 prompt）、`seed_builtin_agents`（幂等按 name+is_builtin 跳过）、`create_agent`（is_builtin=0）、`list_agents`（is_builtin DESC, id ASC 内置在前）、`get_agent`（对话链路取行）、`update_agent`（动态字段拼接，None 不改）、`delete_agent`（**WHERE is_builtin=0 内置保护内聚数据层**，删内置返回 False 路由转 400） |
| 后端路由 | 新增 `src/api/agents.py` 挂 `/api/agents`：GET ""（`get_current_user` 全员可读，**先 `seed_builtin_agents` 幂等种子**保证空库/升级后有内置行）、POST（admin，name 空 400）、PATCH /{agent_id}（admin，内置行允许改——对齐 WeKnora「内置可编辑」；404 无此行）、DELETE /{agent_id}（admin，内置 400「内置智能体不可删除」，自定义删后重复删 404）；`AgentBody`（name 必填 + description/icon/prompt/bindings 默认值） |
| 链路注入 | `api/chat.py` 新增 `_resolve_agent(cfg, agent_id)`（非法 id 400「智能体不存在」）；`qa/prompt.py` `build_prompt(context, question, memories, agent_prompt)`——agent_prompt 追加 system 第 6 条「当前智能体设定（必须遵循）」，复用 memories 注入模式；`agent/graph.py` `build_graph(config, user, chat_model, agent)`：① `agent_prompt` / `bound`（bindings set）在构建期闭包快照；② **绑定 scope 收窄**——`bound` 非空时 visible（FR-029 可见性列表）与绑定集取交集（visible=None 即 admin 全可见 → 直接用绑定集），交集空 → 检索恒空 → refuse（权限口径不变）；③ kb_node `build_prompt` 传 `agent_prompt`；casual / fallback / tools 三节点在主 SystemMessage 后追加 `【智能体设定】` SystemMessage（图每请求重建，agent 无需进 State） |
| 前端管理页 | `AgentsView.vue` 重写为后端驱动：`onMounted` 拉 `/api/agents` 渲染卡片网格（icon 徽标 / name / 内置徽标 / description / 自定义人设与绑定 N 篇文档能力标签 / 开始对话 hover 上浮）；点击卡片 `router.push({name:'chat', query:{agent:String(id)}})`；admin 页头「+ 新建智能体」+ 卡片下编辑按钮（内置无删除）+ 自绘 agv-mask/agv-dialog 表单（名称/描述/图标 8 选 1/人设 textarea/绑定文档 checkbox 列表数据源 `GET /api/docs`，内置行名称禁改）+ removeAgent confirm 删除 |
| 前端选择器 | `ChatView.vue`：欢迎态 `pw-agent` / 对话态 `pgt-agent` 两处智能体角标（复用模型弹层全套交互——Teleport `.model-pop` 同类弹层：默认不用 + agents 列表内置标记 + 选中打勾 + 底部 `mp-manage` RouterLink 管理入口；首次打开拉 `/api/agents`，选中持久化 localStorage `zhiku_agent_id`）；`?agent=` 兼容——数字 id 直接选行，legacy quick/deep/kb/data 按 `LEGACY_AGENT_NAMES` 映射内置行并按 `LEGACY_STARTERS` 预填开场白（ AgentsView v1.6 旧入口不失效）；`streamQuestion` extras 追加 `agent_id: agentId \|\| undefined`；AppIcon 补 `settings` 图标 |
| 测试 | `test_api.py` 新增 `TestAgents`：`test_crud_and_builtin_protection`（未登录 401 / 内置 4 行种子顺序断言 / employee 403 / name 空 400 / admin 创建带绑定 / PATCH 更新与 404 / 内置禁删 400 可改 200 / 自定义删除后 404）、`test_chat_with_agent_id`（非法 id 400 / 内置行正常 SSE / 绑定不存在文档 → 检索恒空 route=refuse）、`test_chat_agent_bindings_narrow_citations`（绑定真实首篇文档 → kb 路由 citations source 全部收敛）、`test_build_prompt_agent_injection`（agent_prompt 进 system / 缺省不注入）；`api_cfg` patch 列表加 `api.agents`；pytest **106/106** 全绿 + vue-tsc 0 错误 + 构建通过 |

#### v1.8 Stage C @ 知识库 / @ 文档（对话内限定检索，2026-10-23）

> **背景**：WeKnora 支持在提问时 @ 指定知识库文档，让本次回答只在所选范围内检索。Stage C 复用 Stage B 落地的 scope 收窄机制，把「智能体 bindings」的静态限定扩展为「用户按题 @」的动态限定，二者可叠加（取交集）。

| 变更 | 内容 |
|---|---|
| 后端链路 | `agent/graph.py` `build_graph(...)` 追加 `mentions: list[str] \| None = None` 参数：在 Stage B bindings 收窄**之后**继续取交集——`mentions` 非空时 `visible = [s for s in visible if s in mset]`（visible=None 即 admin 全可见 → 直接用 mention 集）；越权 source 静默过滤（不泄露存在性），交集为空 → 检索恒空 → refuse，权限口径与 FR-029 一致；None/空列表 = 未限定（原行为）。图每请求重建，无需进 State |
| 后端路由 | `api/chat.py` `ChatBody.mention_sources`（v1.5 起预置字段）启用：端点透传 `mentions=body.mention_sources or None`（空列表与缺省等价）。**不新增 mentionable 端点**——@ 弹层数据源复用 `GET /api/docs`（已走 FR-029 可见性口径过滤，仅 status=indexed 的行可选），避免重复可见性逻辑 |
| 前端 | `ChatView.vue`：① 两态输入区工具栏加 `@` 圆形按钮（`pw-mention` / `pgt-mention`）；② `mention-pop` 弹层（Teleport 复用 `.model-pop` 基类）：搜索框（mentionQuery 前端过滤）+ 文档多选列表（点击即勾选不关闭）+ 智能体绑定提示（selectedAgent.bindings 非空时显示「@ 选择将与其取交集」）+ 底部已选计数与完成按钮；弹层垂直翻转定位（底部输入区向上弹，顶部空间不足回落向下）；③ 输入 `@` 键（onInputKey）同样唤起弹层；④ 已选文档渲染为输入卡上方 chips（可单删）；⑤ `streamQuestion` 发送前快照 `mentionSources` → extras 带 `mention_sources` → 立即清空 mentionDocs（单发生效），快照数写入 AI 消息 `mentions` 字段展示「已限定 N 篇文档」徽标（ma-limited）；⑥ loadHistory 重建的历史消息无该字段（不显示徽标） |
| 测试 | `test_api.py` 新增 `TestMentions`：`test_mention_narrows_citations`（mention 首篇真实文档 → kb citations source 全收敛）、`test_mention_overreach_filtered`（mention 不存在/越权文档 → 交集空 → route=refuse）、`test_empty_mentions_unchanged`（不带/空 mention_sources → 200 + final 行为不变）；pytest **109/109** 全绿 + vue-tsc 0 错误 + 构建通过 |

#### v1.8 Stage D 对话附件上传（临时全文注入编号资料，2026-10-23）

> **背景**：WeKnora 支持提问时随消息附带文档，回答综合附件内容且引用可溯源。Stage D 让附件走「上传即解析为临时全文 → 编入编号资料 → 检索未命中/低分时仍强制走 kb 以附件作答」的轻链路——**不入向量库、不建新表**，与知识库文档（长期入库 + 检索）形成互补；引用编号连续自然标注附件名。

| 变更 | 内容 |
|---|---|
| 后端路由 | `api/chat.py` 新增 `POST /api/chat/attachments`（`get_current_user` 登录即可）：`UploadFile` → `is_supported` 校验（.md/.txt/.pdf/.docx，不支持 400）→ TemporaryDirectory 落临时文件 → `load_document` 解析 → 各 Document page_content 拼接截断 `ATTACHMENT_MAX_CHARS=8000` 字 → 存进程内 `_ATTACHMENTS` dict（`ATTACHMENT_TTL=3600` 秒过期，每次上传前 `_gc_attachments` 惰性清理）→ 返回 `{id, name, chars, preview(160字)}`；`_resolve_attachments(items)` 把 ChatBody.attachments 的 `{id, name}` 解析回 `[{name, text}]`，id 失效/过期 400「附件不存在或已过期」。内存态即「对话级临时性」，重启即清空（设计取舍：附件只在当前对话有效，不入库） |
| 后端链路 | `agent/graph.py` `build_graph(...)` 追加 `attachments: list[dict] \| None = None`：构建期转**伪 Document**（`page_content=text`，`metadata={source: 附件名, section: 用户附件}`）闭包注入。① classify_node `should_refuse` 分支首位：附件在场 → 强制 `route=kb`（检索未命中/低分时仍以附件作答，不兜底不拒答）；② kb_node 早退条件改 `not docs and not attachment_docs`，`format_docs(docs + attachment_docs)` 编号连续拼接，return 回填 `context = state["context"] + [(附件, 0.0)]` 使 `cite_sources` 引用明细含附件名；③ casual_node 附件全文以「用户随消息附带了以下附件内容」SystemMessage 补充（闲聊分支不走检索）。图每请求重建，无需进 State |
| 前端 | `chat.ts`：`ChatExtras.attachments` 定型 `Array<{id, name}>`，新增 `ChatAttachment` 接口 + `uploadChatAttachment(file)`（FormData POST，错误透传 detail）；`ChatView.vue`：两态回形针按钮（pw-attach/pgt-attach）由占位改为唤起共用隐藏 `<input type="file" accept=".md,.txt,.pdf,.docx" multiple>`（attach-input display:none）；`onAttachChange` 逐个上传成功后 push `attachFiles`（ElMessage 提示解析字数，失败透传 400 detail）、chips 渲染输入卡上方（is-attach 暖橙配色区分 @ 文档 chip，可单删）；`streamQuestion` 发送前快照 `usedAttach` → extras 带 `attachments` → 立即清空（单发生效，与 @ 限定同模式） |
| 测试 | `test_api.py` 新增 `TestAttachments`：`test_upload_requires_auth`（未登录 401）、`test_upload_unsupported_format`（.exe 400 detail 含「不支持」）、`test_upload_parse_and_chat_from_attachment`（上传返回四字段 → 不建知识库带 attachments 提问 → route=kb + 回答含附件关键词 Phoenix + citations source 标注附件名；注意附件首行须为关键事实——OfflineChatModel 摘录按行取）、`test_chat_invalid_attachment_id`（未知 id 400）；pytest **113/113** 全绿 + vue-tsc 0 错误 + 构建通过 |

#### v1.8 收口实测修复（浏览器实测发现，2026-10-24）

> **背景**：v1.8 四能力（模型管理/智能体/@知识库/附件）浏览器实测全链路通过，过程中发现并修复两类问题——均为「测试环境覆盖不到、只有真实浏览器才能暴露」的运行时问题。

| 问题 | 根因与修复 |
|---|---|
| 线上老库 500：`sqlite3.OperationalError: no such table: model_config` | **根因**：v1.8 新增的 `model_config`/`agent` 表原本只在 `build_graph` 时建表，而 chat 端点在构建图**之前**就要读这两张表（取模型/智能体配置）；测试环境每次用例前跑 init_db 所以覆盖不到，线上 `data/app.db` 是老库直接 OperationalError。**修复**：chat / agents / model_configs / models 全部 handler 入口幂等 `init_db(cfg.db_path_abs)`（`CREATE TABLE IF NOT EXISTS` 幂等，开销极小），老库首次访问自动补建新表 |
| 弹层间歇性打不开：`TypeError: Cannot read properties of null (reading 'getBoundingClientRect')` | **根因**：浏览器规范——异步事件处理函数中 `await` 之后 `e.currentTarget` 被置 null；三个弹层（@ 文档 / 智能体 / 模型）都是「先 await 拉数据、再取按钮 rect」的写法，首次点击（列表为空触发懒加载）必炸，第二次点击（已有缓存）正常——所以呈间歇性。**修复**：三处统一改为 `getBoundingClientRect()` 提到所有 `await` 之前（先取位置再拉数据），弹层打开不再依赖列表是否已缓存。**经验**：Vue3 原生 DOM 事件中，凡「异步加载 + 定位弹层」组合，rect 提取必须在首个 await 之前 |

#### v1.8.1 用户实测反馈修复（2026-10-24）

> **背景**：v1.8 交付后用户真实使用发现 4 个问题，本轮逐一根治并浏览器实测回归。

| # | 问题 | 根因与修复 |
|---|---|---|
| 1 | **@ 限定文档后提问「总结一下」被拒答**「知识库无相关内容」 | **根因**：拒答阈值判定只看检索相似度——「总结一下」这类**指令型提问**与文档切片的语义相似度天然偏低（实测 0.45<0.5 阈值），触发 fallback 拒答；但用户显式 @ 即明确「基于所选文档回答」的意图。**修复**：`classify_node` 的 `should_refuse` 分支中，`mentions` 在场且检索到内容时**强制走 kb**（信任用户圈定范围），日志标注「低分信任用户意图」；附件在场分支同理（v1.8 StageD 已加）。实测「总结一下简历的写作要点」@简历规范 → route=kb 完整作答带 4 处引用 |
| 2 | **模型/智能体弹层向下打开**，输入卡贴近视口底部时弹层被推出屏幕外看不见 | **根因**：弹层定位 `y = r.bottom + 8` 从按钮下缘向下展开，欢迎态/对话态输入卡都在视口下半部。**修复**：改为 `y = r.top - 8` + CSS `.model-pop.is-up { transform: translateY(-100%) }` 从按钮上缘**向上翻出**（与 @ 弹层方向一致）。实测弹层完整可见 |
| 3 | **模型配置不真实**：保存后无法确认第三方 API 是否真的可用 | **修复**：新增 `POST /api/model-configs/test` 连通性测试端点——按表单值**真实调一次** `/chat/completions`（max_tokens=32），返回延迟 ms + 模型回复前 80 字；404 时自动补 `/v1` 重试并提示规范格式；失败 502 原样透传第三方错误（含官方 request_id，如 DeepSeek 401 invalid key）。前端弹窗加「测试连接」按钮 + 结果条（绿成功/红失败），Base URL 占位符与提示明确「填至 /v1」。实测假 key 得到 DeepSeek 官方 401 响应（证明请求真实到达官方服务器） |
| 4 | **侧栏宽度不可调**，会话列表长标题空间不足 | **新增**：侧栏右缘 6px 拖拽热区（hover/拖拽高亮分割线），200~420px 自由拖动，宽度持久化 localStorage（`zhiku_sidebar_w`）；**拖到下限（≤200px）自动收起**为 72px 图标栏，从收起态向右拖自动展开；`is-dragging` 时关闭 width 过渡动画防跟手延迟；<960px 媒体查询优先（窄屏固定 72px 不允许拖）。实测 350→420（触顶）→330→自动收起 72→右拖展开 400 全分支通过 |

#### v1.8.2 智能体企业级配置全量对齐 WeKnora（2026-10-24）

> **背景**：v1.8 StageB 的智能体只有「名称/描述/提示词/绑定文档」四字段，与 WeKnora「创建智能体」的三大分区（基础 / 知识检索 / 能力扩展）差距明显。v1.8.2 把配置面补齐到 19 项，并逐项打通对话运行时消费链路——**不存在只存储不生效的字段**。

**1）配置字段 → 存储 → 运行时消费（`agent` 表 19 个扩展列（v1.8.3 新增 `strict_kb`），老库 `_migrate_agent` 幂等 ALTER）**

| 分区 | 字段 | 运行时消费点（agent/graph.py、api/chat.py） |
|---|---|---|
| 基本信息 | `mode`（fast/reasoning） | fast 跳过查询改写（`stream_answer(skip_rewrite=)`）；reasoning 走 rewrite 节点 |
| | `agent_type`（rag/web/hybrid） | classify_node：web 跳过知识库直连 `web_node`；hybrid 未命中转全网；rag 仅知识库 |
| | `long_term_memory` / `enabled` / `sort_order` | memory 节点注入/抽取开关；停用智能体在对话请求 400 且选择器隐藏；列表排序 |
| 提示词 | `prompt` | system 追加「【智能体设定】…」（kb/web/direct/tools 各分支） |
| 模型配置 | `model_config_id` | 模型优先级：显式 model_id → 智能体专属 → 全局默认行 → .env |
| | `temperature` / `top_p` / `max_tokens` | `build_chat_model_from_config(overrides=)` 覆盖模型行与全局默认 |
| 多轮对话 | `history_rounds` | `_history()` 按轮数裁剪（0=不带历史，-1=不限；普通对话默认全量） |
| 问题推荐 | `welcome_message` / `recommended_questions` | 问答页欢迎态渲染 + 点击直发 |
| 知识检索 | `kb_enabled` / `strict_kb` / `web_search` / `bindings` | 检索开关；`strict_kb`（v1.8.3）未达重排阈值直接拒答（不兜底、不转网）；web 工具装载与路由；bindings 与用户可见性取交集收窄检索 |
| 能力扩展 | `attachment_enabled` | 附件上传开关（关闭时 `/api/chat` 带附件 400） |
| | `tools` / `mcp_servers` | `get_tools_by_ids` 过滤本地工具；`load_mcp_servers` stdio/sse/streamable_http 拉起，失败降级为空工具集 |
| | `skills` | `build_skill_prompt` 合并技能段落注入 system（不改检索链路） |

**2）能力目录接口**：`GET /api/agents/catalog` 返回 modes / agent_types / tools（`TOOL_CATALOG`）/ skills（`agent/skills.py SKILLS`）/ mcp_transports，前端配置面板与后端注册表**同源**，新增工具/技能只改注册表即自动出现在面板。

**3）校验口径**（`_validate_config`）：模型配置不存在 400；未知工具/技能 id 400（防「勾了不存在的东西静默无效」）；MCP stdio 必填 command、远程必填 url；`PATCH` 对 NOT NULL 配置列显式传 null 返回 400（避免 SQLite 约束 500）。

**4）前端**：AgentsView 改**双栏配置对话框**（左：基本信息/提示词/模型/多轮/推荐问题；右：知识库/网络搜索/附件/工具/MCP/技能），顶部运行模式与智能体类型卡片选择；工具/技能/MCP 全部来自 catalog，勾选即保存。

**5）工具箱技能组**：`GET /api/tools` 增加 `skills` 分组（与 catalog 的 SKILLS 同源），ToolboxView「技能管理」tab 由空态占位改为真实卡片列表（中文技能名 + id/描述 tooltip），消除「文档说已实现、页面说后续规划」的矛盾。

**6）本轮浏览器实测发现并修复（企业级口径）**

| 问题 | 根因与修复 |
|---|---|
| 登录/注册响应带 `password_hash` | `auth.py` 直接回传 db 行；新增 `_public_user()` 只回 id/username/role/created_at（管理端用户表本就不含 hash） |
| 删除文档后 `data/` 源文件残留 | `DELETE /api/docs/{source}` 只清向量 + doc_meta；补「仅 data/ 目录内」的源文件 unlink（外部目录源不误删），避免 CLI 批量入库把已删文档扫回 |
| 个人中心版本仍显示 v1.7 | ProfileView 硬编码版本号 → v1.8.2 |
| 模型测试失败文案重复「连接失败：连接失败：」 | 后端 detail 已带前缀，前端统一去重 |
| 智能体 `max_tokens` 输入被浏览器判 invalid | HTML number `step=128` 以 min=1 为基准，合法值 1+128n；改 `step=1` |
| 工具箱「技能管理」空壳 | `/api/tools` 补 skills 分组 + 前端真实渲染（同源 SKILLS） |

**7）测试**：`tests/test_api.py` 覆盖 catalog 全量、19 字段创建/回填/PATCH 局部更新、非法工具/技能/MCP 400、attachment 开关 400、web/direct/hybrid 路由、skills 注入、采样参数覆盖；pytest **119/119**；浏览器 E2E 覆盖智能体创建/编辑回填/停用、Toolbox 技能、文档上传→切块→删除、模型测试连接、其余管理页。

#### v1.8.3 智能体行为差异化（2026-10-24）

> **背景**：用户实测「深度推理」智能体，提问后只得到「知识库暂无相关内容 + 一句结论 + 提醒」的短三段式回答，质疑「这不像深度推理，其余几个是不是也一样」。排查确认 4 个内置智能体确实只差名字与提示词，运行时行为几乎相同。

**1）三条根因**

| # | 根因 | 位置 |
|---|---|---|
| ① | 兜底提示词硬编码「不超过 150 字」——知识库未命中时所有智能体都走 fallback，被统一压成短答 | `agent/graph.py` `_FALLBACK_SYSTEM` |
| ② | `mode=reasoning` 此前只决定「是否走改写节点」，生成层没有任何深度要求 | `agent/graph.py` `build_graph` |
| ③ | 内置 4 种子只差 name/icon/prompt，`max_tokens`、严格库模式等行为列完全一致 | `db.py` `_BUILTIN_AGENTS` |

**2）修复点（代码级）**

| 修复 | 实现 |
|---|---|
| 推理脚手架 | 新增 `_REASONING_DIRECTIVE`（先拆解问题（目标/约束/子问题）→ 分步推理并逐步给依据 → 结构化结论 → 标注假设），在 `build_graph` 内以 `_sys()` 注入 **kb / fallback / web / direct / tools** 全部分支的 system；`kb_node` 在 `build_prompt` 之后追加到 `messages[0]` |
| 兜底分支单独提示词 | reasoning 用 `_FALLBACK_SYSTEM_REASONING`（「允许充分展开，不要为了简短牺牲分析过程」），fast 保留 150 字口径 |
| 长答不被截断 | `api/chat.py`：`agent.mode == "reasoning"` 且未显式设 `max_tokens` 时补默认 **2048** |
| `strict_kb` 严格库模式 | `agent` 表第 19 扩展列（`INTEGER NOT NULL DEFAULT 0`）；`classify_node` 在低分分支的「hybrid 转全网」判断**之前**短路 → `route=refuse` + `strict_refuse=True`；`refuse_node` 三分支文案（降级 / 严格拒答 `STRICT_KB_MESSAGE` / 通用拒答） |
| 种子按行为重写 | `seed_version=3`：快速问答 `fast + 512 tokens`、深度推理 `reasoning + 2048 + skills(summarize,outline)`、知识库问答 `strict_kb=1`、数据分析师 `reasoning + 3 个取数工具 + table 技能 + temperature 0.1`；升级分支 `< 3` **只 UPDATE 行为列**，不覆盖用户改过的人设/绑定 |
| 空响应护栏 | `qa/generator.py` 新增 `stream_answer_safe`：上游返回 0 token 重试 1 次，仍空返回 `EMPTY_ANSWER_MESSAGE`（可感知提示而非空白回答） |
| 默认模型 | DB 默认行由免费 `moonshotai/kimi-k3-free` 换成 `deepseek-chat`（K3 保留为非默认可选）——实测免费模型间歇返回 0 token/断流 |

**3）验收实测（同一问题「量子纠缠的基本原理是什么，企业里怎么用得上」，知识库未命中）**

| 智能体 | route | 字数 | 回答形态 |
|---|---|---|---|
| 快速问答 | fallback | 121 | 一句结论 + 一句要点 |
| 深度推理 | fallback | 1624 | 结论 → 问题拆解 → 分步分析（含依据）→ 表格 |
| 知识库问答 | refuse | 70 | 严格拒答文案（`STRICT_KB_MESSAGE`） |
| 数据分析师 | fallback | 1903 | 问题拆解 + 口径/表格化分析 |

**4）测试**：`tests/test_api.py` 新增 `TestAgentDifferentiationV183`（种子行为列差异、推理脚手架进入 system、fallback 提示词互斥、strict/loose 同题不同文案、reasoning 默认 max_tokens）；`tests/test_agent_tools.py` 新增空响应重试与连续空响应兜底 2 例；pytest **126/126**。

#### v1.8.4 智能体类型与网络搜索联动校验（2026-10-24）

> **背景**：v1.8.2 引入 `agent_type`（rag/web/hybrid）与 `web_search`（布尔开关）后，两项各自独立读取，可组合出自相矛盾的状态——`agent_type=web` + `web_search=false` 仍会走 `web_node` 直接调 `web_search()`（该节点不看工具集），开关「关不掉」；`agent_type=hybrid` + `web_search=false` 时「未命中转网」永不触发，行为等同 rag；`agent_type=rag` + `web_search=true` 仅工具意图可联网，低分不自动转网。

**1）统一口径：`agent_type` 是唯一事实来源**

| 层 | 落地 |
|---|---|
| 校验（写入侧） | `api/agents.py::_validate_config`：`effective = {**current, **data}` 后判定，`agent_type in (web, hybrid) and not web_search` → **400**（可读原因）；PATCH 传入库中现值，防止「只关开关」或「只改类型」绕过 |
| 运行时（读侧归一化） | `agent/graph.py::build_graph`：`web_enabled = web_search or agent_type in (web, hybrid)`——历史脏数据（v1.8.4 前保存的矛盾组合）也按联网处理，不出现「选了 hybrid 却是 rag」 |
| 前端（交互侧） | `AgentsView.vue`：新增 `webForced` 计算属性，`agent_type` 切到 web/hybrid 时 `watch` 强制置 `web_search=true`，开关置 `disabled` + 行半透明，副文案改为「联网能力已强制启用」 |

**2）三处口径一致**：前端只读强制开 → 后端 400 兜底 → 运行时归一化兼容旧数据；任一层单独失效都不会产生矛盾状态。

**3）测试**：`test_api.py::TestAgentConfigV182::test_web_type_requires_web_search`（POST 两种类型缺联网各 400 / 带联网 200 / PATCH 只改类型 400 / 同时改类型与开关 200 / 已联网再关开关 400）；`test_agent_tools.py::test_graph_hybrid_agent_without_web_switch_still_web`（hybrid + `web_search=False` 低分仍路由 web）；pytest **128/128**。

#### v1.8.5 模型配置字段校验与生效来源可观测（2026-10-24）

> **背景**：模型选择器出现名称为「DeepSeek ??」的配置——非 UTF-8 客户端（PowerShell 默认编码）用 `Invoke-RestMethod` POST 中文名时，汉字逐字被替换为 `?`，服务端原样落库。同时用户对「默认（内置）」产生困惑：它不显示任何模型名，看起来像另一个内置模型，实际是按优先级链回落。项目根目录无 `.env`，一旦删除默认行会静默退化为空密钥。

**1）写入侧字段校验**（`api/model_configs.py`，POST / PATCH 同口径）

| 校验器 | 规则 |
|---|---|
| `_clean_text` | 非空；**含 `?` 直接 400**（编码损坏特征）；拒绝不可见控制字符；长度上限（name 200 / model_name 120） |
| `_clean_base_url` | 必须 `http://` 或 `https://` 开头；不允许空白；去掉尾部 `/` |
| `_clean_api_key` | 允许为空（= 保留旧 Key）；**内部出现空白即 400**（多为误粘贴换行/空格） |

**2）读侧可观测：`GET /api/model-configs/effective`**

返回 `{source, config?, env, warnings[]}`，与 `chat.py` 的模型优先级链同口径：

| source | 含义 | warnings |
|---|---|---|
| `db` | DB 默认行（`is_default=1`）生效 | 该行未配置 API Key → 提示补全 |
| `env` | 无默认行，回落 `.env` / 环境变量 | 无 |
| `none` | 无默认行且无 `DEEPSEEK_API_KEY` | **对话必然失败**，提示补默认行或 `.env` |
| `offline` | 离线自检模式 | 无 |

**3）前端**：模型管理页配置卡顶部「当前生效」条（来源 + `base_url` + 告警变色）；对话页「默认（内置）」副标题显示实际落点（智能体专属模型 / DB 默认行 `model_name` / 未配置）；表单保存前按同口径预校验并回显后端 400 文案。

**4）测试**：`test_api.py::TestModelConfigs::test_field_validation_and_effective_source`（问号名 / 问号模型名 / 无协议 URL / 密钥内空白各 400；合法 200；离线环境 `source=offline`；直测 `_resolve_effective` 的 db / env / none 三分支与告警）；pytest **129/129**。

#### v1.9 知识库空间文档管理 + 检索参数面板（2026-10-24）

> **背景**：v1.7「知识库空间」页只有 chroma collection 名单（假空间），管理端无法按业务域查看/整理文档；问答页检索参数只能改 `.env` 重启。本轮按 §15.1 定稿方案落地：**空间域模型**（物理仍是同一 collection，仅以 `doc_visibility` 划分）+ **per-request 检索参数**。

**1）空间域模型（不改检索内核）**

| 空间 key | 名称 | 判定口径 |
|---|---|---|
| `shared` | 全员共享空间（v1.41.0 界面口径：企业共享库） | `get_visibility(db_path, 'employee')` 命中的 source（员工问答可见） |
| `private` | 草稿区（未发布）（v1.41.0 改名，原「管理员专用空间」） | 其余全部 source（仅 admin 可见） |

**2）后端新增（`src/api/spaces.py` 新模块 + `src/api/docs.py` 追加）**

| 函数 / 端点 | 签名 | 逻辑 |
|---|---|---|
| `spaces.py::_doc_items` | `(cfg) -> list[dict]` | 全部已入库文档 → 空间视图条目：`list_sources` 的 source/chunks/sections 补 `name/ext/size/visible/status/indexed_at`（`list_doc_meta` 补状态，`get_visibility` 补授权，doc_meta 缺失时用文件 mtime 兜底） |
| `spaces.py::_split_by_space` | `(items: list[dict], key: str) -> tuple[list[dict], list[dict]]` | 返回 (空间内 items, 另一空间 items)；`shared` 口径 = `visible is True`，`private` = 其余 |
| `spaces.py::_apply_visibility` | `(cfg, source: str, key: str) -> bool` | 按空间落授权：`shared` → 经 `publish_on_ingest` / `apply_visibility`（`src/document/visibility.py`，v1.41.0 唯一写入点）写 employee 行并返回 True；`private` → 删除该行返回 False |
| `GET /api/spaces` | `(user=require_admin) -> list[dict]` | 两空间统计 `{key, name, desc, doc_count, chunk_count, section_count, updated_at, is_default}`（chunk/section 求和，updated_at 取 doc_meta 最大 indexed_at） |
| `GET /api/spaces/{key}/docs` | `(key, user=require_admin) -> list[dict]` | 空间内文档列表；key 非 shared/private → 400 |
| `POST /api/spaces/{key}/docs` | `(key, file: UploadFile, user=require_admin)` | 复用 `docs._split_and_add` 入库 → `_apply_visibility` → `publish_on_ingest(published=(key=='shared'))`（v1.41.0 唯一写入点；不再直接调 `set_visibility` / `remove_visibility`）；失败落 doc_meta/task 后原样抛 |
| `POST /api/spaces/{key}/docs/{source}/visibility` | `(key, source, user=require_admin)` | 移入空间：`_apply_visibility` → `publish_on_ingest(published=(key=='shared'))`，即 shared 发布 / private 撤回；路径参数为 `{source:path}`（可含 `/`）；source 不在索引 → 404 |
| `DELETE /api/spaces/{key}/docs/{source}/visibility` | 同上 | 移出空间：与移入相反（shared 撤回 / private 发布） |
| `docs.py::doc_detail` | `GET /api/docs/{source}/detail` | `{source, name, ext, size, chunks, section_count, section_titles, visible, status, folder_id, indexed_at, error}`；可见性闸复用 `_visible_source_or_404`，employee 统一 `visible=True` |
| `docs.py::doc_file` | `GET /api/docs/{source}/file` | admin 下载原文：`FileResponse`，路径限定 `data_dir` 内（绝对路径不存在时回退 `data_dir/<文件名>`），否则 404 |
| `chat.py::_clean_params` | `(params: dict \| None) -> dict` | 检索参数白名单 + 范围校验：`retrieval_mode∈{hybrid,vector}`、`top_k 1-10`、`hybrid_candidate_k 4-16`、`refuse_threshold 0-1`、`rerank_refuse_threshold 0-1`、`chat_temperature 0-1`；**非白名单键 / 越界 → 400** |
| `GET /api/retrieval/defaults` | `(user=get_current_user) -> dict` | `{defaults, ranges, offline, mode_locked}`（默认值即 `Config` 字段值，前端不硬编码第二份） |

**3）检索参数生效链路（`api/chat.py`）**

`ChatBody` 加 `params: dict | None` → `_clean_params` 校验 → `dataclasses.replace(cfg, **params)` 得到请求级 Config 快照 → 传 `build_graph`。`chat_temperature` 额外并入模型 `overrides['temperature']`（请求级 > 智能体 > 模型行 > 全局），其余字段由 `classify_node` 闭包经 `cfg.top_k / hybrid_candidate_k / refuse_threshold / rerank_refuse_threshold` 直接消费，图每请求重建，**无全局状态污染**。

**4）前端**

| 文件 | 改动 |
|---|---|
| `SpacesView.vue` | 数据源 `/admin/spaces` → `/spaces`；两空间卡带文档/内容块/内容节统计，点击进入 `/admin/spaces/:key` |
| `SpaceDetailView.vue`（新增） | 统计带 + 搜索/类型筛选 + 上传 + 文档表（详情/下载/移入移出）+ 右侧详情面板（节标题 chips） |
| `ChatView.vue` | 工具行新增「参数」按钮（欢迎态 / 对话态同款）：面板 5 项（模式分段 + 4 滑杆），localStorage `zhiku_retrieval_params` 记忆，参数≠默认时按钮显状态点 |
| `api/chat.ts` | `chatStream(..., params?)` body 透传 `params` |

**5）测试**：`test_api.py::TestSpaces`（两空间统计 / 列表 / 上传自动授权 / visibility 移入移出 / 详情 / 下载 / employee 403）+ `TestRetrievalParams`（defaults 同源 / params 生效 / 非白名单键 400 / 越界 400）。

#### v1.9.1 知识库未命中自动联网 + 回答来源可辨（2026-10-24）

> **背景**：用户实测「知识库没有的内容」时系统只走通用知识兜底（`route=fallback`），回答标注「以下内容不由企业知识库，仅供参考」，体感「很笨」。根因是**三重口径叠加**：① 四个内置智能体全部 `agent_type='rag'`、`web_search=0`（v1.8.2 建种子时的默认值，用户从未改过）；② 图路由里只有 `hybrid` 类型且 `web_enabled` 才转 `web_node`；③ `TAVILY_API_KEY` 未配置，`web_search` 工具只能返回「未启用」提示。

**1）种子升级路径（`db.py`，`seed_version` 3 → 4）**

| 智能体 | v1.9.1 前 | v1.9.1 后 |
|---|---|---|
| 快速问答 | `rag` / `web_search=0` | **`hybrid` / `web_search=1`** |
| 深度推理 | `rag` / `web_search=0` | **`hybrid` / `web_search=1`** |
| 知识库问答 | `rag` / `strict_kb=1` | 不变（严格库仍拒答，不转联网） |
| 数据分析师 | `rag` | 不变（本地取数工具） |

升级分支两条，**只覆盖行为列、不覆盖用户改过的 name/description/prompt/bindings**：
- `seed_version < 3`（v1.8.3 之前的行）：补全全部行为列并置 4；
- `seed_version == 3`（v1.8.3 已升过行为列的行）：仅 `UPDATE agent SET agent_type=?, web_search=?, seed_version=4`。

INSERT 语句同步新增 `web_search` 列并写入 `seed_version=4`（幂等键仍为 `name + is_builtin=1`）。

**2）路由口径（`agent/graph.py::classify_node`，本次未改代码，仅由种子数据激活）**

检索最高分低于阈值时的分支顺序：附件在场 → kb；@ 限定且有结果 → kb；`strict_kb` → refuse；**`agent_type == "hybrid" and web_enabled` → web**；`not scored` → refuse；否则 → fallback。
`web_enabled = web_search or agent_type in ("web","hybrid")`（v1.8.4 口径，`agent_type` 为唯一事实来源）。

**3）回答来源标识（`frontend/src/views/ChatView.vue`）**

后端 SSE `final` 事件早已下发 `route`，前端此前未展示；本轮新增徽标：

| route | 徽标文案 | 图标 |
|---|---|---|
| `kb` | 知识库依据 | `library` |
| `web` | 联网检索 | `globe` |
| `fallback` | 通用知识 · 知识库未命中 | `sparkles` |
| `refuse` | 未作答 · 知识库无相关内容 | `shield-check` |
| `direct` / `casual` | 通用对话 / 闲聊 | `message-square` |
| `tools` | 工具调用 | `wrench` |

实现：`SOURCE_META` 常量 + `sourceMeta(route)` 取默认 `direct`；模板 `.ma-source` 徽标（`margin-top: 8px`，胶囊描边），CSS 按 `is-kb / is-web / is-fallback / is-refuse` 分色（品牌绿 / `#2563EB` / `#B45309` / 中性灰）。

> **v1.36.0 补充（历史回放口径）**：`qa_record` 不存 `route`，历史回放只能反推——有 `kind=web` 引用 → `web`；有引用 → `kb`；`refused` → `refuse`；**无引用不再默认 `kb`，改为不显示来源徽标**（闲聊 / 工具调用 / 通用知识兜底、以及联网检索 0 条引用的回答都没有知识库依据，误标会误导来源）。彻底修法是 `qa_record` 增加 `route` 列并由历史接口返回，需动 `src` + DB schema，待批准。

**4）密钥与运行前置**

`TAVILY_API_KEY` 走用户环境变量（不入 Git、不入 `.env`）；未配置时 `web_node` 如实返回「网络搜索未启用：服务端未配置 TAVILY_API_KEY」，**不再假装作答**。配置后必须重启后端进程（环境变量只在启动时读取）。

**5）测试**：`test_builtin_agents_differ_in_behavior` 追加类型/联网断言（快速问答 + 深度推理 = hybrid，知识库问答 + 数据分析师 = rag）；新增 `test_builtin_seed_upgrade_to_hybrid_keeps_user_edits`（模拟 v1.8.3 老行 `rag + web_search=0 + 自定义 prompt`，升级后类型与开关变、**prompt 保持用户值**）。

#### v1.9.2 口语日期检索规范化 + 默认链路联网（2026-10-24）

> **触发**：用户实测同一句「英雄联盟202610月24号的S赛第一轮瑞士轮赛果」在三个入口结果不一致——深度推理 / 快速问答答「只查到赛程」，默认答通用知识。复现确认**均已联网**（前两者 `route=web`），差异来自两条独立原因。

**1）查询规范化（`src/agent/tools.py`，新增纯函数）**

```python
DATE_JOIN = re.compile(r"(\d{4})(\d{1,2})月(\d{1,2})[号日]")   # 202610月24号 / 202610月24日
DATE_MD   = re.compile(r"(?<!\d)(\d{1,2})月(\d{1,2})号")        # 10月24号

def normalize_web_query(query: str) -> str: ...
```

| 输入 | 输出 | 说明 |
|---|---|---|
| `英雄联盟202610月24号的S赛第一轮瑞士轮赛果` | `英雄联盟2026年10月24日的S赛…` | 补「年」+ 统一「日」，修复召回 |
| `10月24号赛果` | `10月24日赛果` | 同月内口语写法 |
| `2026年10月24日赛果` | 原样 | 已规范，不重复改 |
| `202613月45号` | 原样 | **月份/日越界不改**，防误改型号编号 |
| `红烧肉怎么做` / `""` | 原样 | 无日期 |

调用点：`web_search` 收到 `query` 后**先规范化再构造 Tavily payload**（`query = normalize_web_query(query)`）。放在工具内部而非路由层，CLI / API / 智能体三条路径自动同享。

**2）默认链路口径（`agent/graph.py::build_graph`）**

```python
agent_type = ((agent.get("agent_type") or "rag") if has_agent
              else ("rag" if config.offline else "hybrid"))
web_enabled = bool(agent.get("web_search", False)) or agent_type in ("web", "hybrid")
```

- 在线 + `agent=None`（前端「默认」）：`agent_type="hybrid"` → 未命中自动联网（先库后网）。
- 离线 + `agent=None`：仍 `rag` → 未命中走 fallback，保证离线演示与 136 条离线用例口径不变。
- `web_enabled` 去掉原先的 `if has_agent else False` 短路——`agent_type` 仍是唯一事实来源。

**3）前端文案（`ChatView.vue` 智能体弹层首项）**

「默认（不用智能体）」→ **「默认」+ 元信息「先库后网」**，`title="不指定智能体：先检索知识库，未命中自动联网搜索"`。行为变了文案必须跟着变，否则用户仍按旧名字理解成不联网。

**4）测试**：新增 `test_normalize_web_query_date_colloquialism`（规范化 / 越界不误改 / 空串）；pytest 136/136。

#### v1.9.3 联网召回质量升级（2026-10-24）

> **触发**：用户实测「快速的可以，为什么深度的反而不行了」——同一句「英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么」，快速问答答出四队全败，深度推理却说「只确认赛程、比分查不到」并撤回上一轮结论。路由同为 `web`、模型相同，差异只可能来自**喂进模型的检索资料**。

**1）日期混写形态全覆盖（`src/agent/tools.py::_DATE_FORMS`）**

v1.9.2 的正则只认「月」字，`202610.24日年`（年份粘连 + 点分隔 + 尾巴年份错位）漏过规范化、原样送搜索引擎。改为四条按「先严后宽」排列的正则：

| # | 正则 | 覆盖形态 |
|---|---|---|
| 1 | `(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[日号]?\s*年?` | `2026.10.24` / `2026-10-24` / `2026/10/24` / `2026-10.24`（含尾巴「日/号/年」） |
| 2 | `(\d{4})(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[日号]?\s*年?` | `202610.24日年`（年份与月份粘连 + 单分隔符） |
| 3 | `(\d{4})(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]` | `202610月24号`（年月连写，v1.9.2 形态） |
| 4 | `(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]` | `2026年10月24号`（年份正确 + 口语「号」） |

`_norm_ymd` 对越界月份/日（`2026.13.45`）原样返回，防误改型号编号；`_DATE_MD` 兜底处理 `10月24号`。

**2）Tavily 检索参数（`web_search`）**

| 参数 | v1.9.2 | v1.9.3 | 依据 |
|---|---|---|---|
| `search_depth` | `basic` | `advanced` | `basic` 只召回赛程前瞻稿，比分不在结果集 |
| `max_results` | `5` | `8` | `advanced/5` 仍缺少完整逐场比分（只有 "all suffered defeats"） |
| `content` 截断 | `300` | `1000` | `advanced/8` 结果共 15537 字，第 6 条在 1927 字处才出现 `0:1` |
| 摘要标注 | 平铺 | `【联网搜索摘要（多来源整合）】` 前缀 | `answer` 已整合多来源，信息密度最高，需让模型优先采信 |

实测对比（同一查询词）：

```
basic/5      → answer 只有对阵「IG vs GEN at 01:…」，全部 content 无 0:1   ❌
advanced/5   → answer 提到 all suffered defeats，但无比分                    ⚠️
advanced/8   → answer: AL lost to KC, BLG to MKOI, TES to HLE, iG to GEN    ✅
               content 第 6 条（1927 字处）含 0:1
```

**3）提示词约束（`graph.py`）**

`_WEB_SYSTEM` 新增两段：

```text
【优先级】资料开头的「联网搜索摘要」已整合多来源，请优先采信；
摘要与下方条目冲突时以摘要为准，条目用于补充细节。
```

`_REASONING_DIRECTIVE` 第 4 条与 `_WEB_SYSTEM` 的数据口径统一为**可执行约束**：比分、胜负、名次、金额、日期只能照抄资料原文，资料未给出的直接写「资料未给出」，禁止凭常识、往届经验或赛制推算补全。此前笼统的「不要编造」约束不住模型用赛制推算，会把赛程表补成「四队全败 0:1」再自我撤回。

**4）测试与实测**

- 新增 `test_normalize_web_query_mixed_separators`（用户原句 + 点/斜杠/短横/粘连/越界 9 组断言）；pytest **137/137**。
- 同 thread 先快速后深度复测：两轮均 `route=web`，四队对手齐全（GEN / HLE / MKOI / KC），深度推理不再撤回上一轮结论。

#### v1.9.4 数据分析师补真实文档统计工具（2026-10-24）

> **触发**：v1.9.3 收口后做**修复覆盖面专项验证**（20 个跨场景用例）+ 数据分析师专项，发现数据分析师自带的推荐问题「统计一下知识库里各类文档的数量」**没有对应取数工具**——四个工具只有时间 / 天气 / 员工（+ 联网），该问题必然落 `fallback` 并输出「知识库暂无相关内容」+ 通用统计框架。这是**配置与能力不匹配**（对用户做了空壳承诺），不是模型能力问题。

**1）新增 `get_doc_stats`（`src/agent/tools.py`）**

真实取数，读 `doc_meta` 表而非演示常量：

| 维度 | 取值 | 说明 |
|---|---|---|
| 总量 | `COUNT(*)` + `SUM(chunk_count)` | 文档数与分块数两个口径，不可相加比较 |
| `group_by=folder` | `doc_meta.folder_id` → `folder.name` | 无归属显示「未归类」 |
| `group_by=type` | `Path(source).suffix` | 统一小写；无后缀显示「无扩展名」 |
| `group_by=status` | `doc_meta.status` | indexed / pending / failed 等原值直出 |
| `group_by=all` | 三维度全出 | 默认值 |

降级口径：库文件不存在 / 表为空 / `sqlite3.Error` 一律返回**可读文本提示**（如「知识库暂无文档：文档元数据表为空，请先入库文档。」），不抛异常——工具失败不能打断对话（FR-026）。

DB 路径经 `_doc_stats_db_path()` **延迟导入 `config.load_config`**，避免 `agent.tools` 与 `config` 的模块级循环依赖，同时让单测可 `monkeypatch` 到临时库。

**2）意图规则（`_TOOL_PATTERNS["get_doc_stats"]`）**

三分支正则，按「严 → 宽」排列：

| # | 形态 | 例 |
|---|---|---|
| 1 | `(知识库\|文档\|资料).*(数量\|统计\|多少\|几个\|几篇\|总数)` | 「知识库有几篇文档」 |
| 2 | `(数量\|统计\|多少\|几个\|几篇\|总数).*(知识库\|文档\|资料)` | 「统计一下知识库里各类文档的数量」 |
| 3 | `(文件类型\|索引状态\|文件夹).*(统计\|数量\|多少\|几篇)` | 「按文件类型分别统计一下」（多轮追问，不再要求重复主体词） |

第一/二分支要求**主体词 + 数量词同时出现**，故「知识库都收录了哪些文档？」（列举型）不会误判为统计；第三分支的维度词（文件类型 / 索引状态 / 文件夹）本身已唯一指向文档元数据，误判风险低。

**3）种子升级（`seed_version` 4 → 5）**

数据分析师 `tools` 由三项扩为四项（补 `get_doc_stats`）。升级分支**只给「预设有 tools」的内置智能体补清单**，其余智能体仅推进版本号——避免把用户自选的工具清空。前两级（<3 全量重写、<4 仅类型与联网开关）逻辑保持不变，形成三级迁移链。

**4）能力目录同源（`src/api/tools.py`）**

`GET /api/tools` 的 local 组改从 `TOOL_CATALOG` 取 `{id, name, desc}`——此前用 `get_local_tools()` 的 `description` 首段，新增工具需改文案才可见；改后**目录与注册表同源**，`test_tool_catalog_matches_registry` 双向断言（目录 ⊆ 注册表 且 内置智能体勾选的工具都能装载），防再次出现「推荐问题有、工具没有」的空壳。

**5）实测（HTTP 全链路，数据分析师 id=4）**

| 用例 | 路由 | 结果 |
|---|---|---|
| 统计一下知识库里各类文档的数量（推荐问题） | `tools` | 2 篇 / 17 分块，三维度表格 + 口径说明 ✅ |
| 这个知识库一共有多少篇文档？ | `tools` | 同上，语序无关 ✅ |
| 按文件类型分别统计一下（多轮追问） | `tools` | 模型自选 `group_by=type`，只出类型维 ✅ |

- pytest **144/144**（新增 7 条：意图 2 条、规则选择 1 条、真实取数 1 条（含 `group_by` 过滤与空库降级）、目录同源 1 条、种子 v5 回填 1 条、既有用例扩充）。

**结论**：本轮专项验证的其余 19 个用例（5 种日期写法 × 快速/深度、汇率 / 天气 / 菜谱 / 概念、知识库命中、严格拒答、闲聊、员工查询、双城对比、纯计算）全部符合预期，v1.9.3 修复**覆盖面成立**；仅数据分析师的推荐问题为空壳，本轮补齐。

#### v1.9.5 Text2SQL 只读查询 + 按类型拆分块数（2026-10-25）

> **触发**：用户要求实测交接文档 §21.6 的两条遗留项。实测确认两项均为**真实未实现**而非隐藏 Bug：① 三题 SQL 类提问全部 `route=fallback`，只给通用 SQL 教程，无真实数字；②「按类型统计并给出分块数」虽 `route=tools`，但 `get_doc_stats` 只累加篇数、不分块数，模型如实写「资料未给出」，追问「markdown 文件多少个分块」则因缺主体词直接掉出工具路由。用户选择「两项都补」。

**1）`get_doc_stats` 按维度输出分块数**

`dims` 由 `dict[str, dict[str, int]]`（维度 → 篇数）升级为**双计数桶** `{"docs": n, "chunks": m}`，三个维度（folder / type / status）各自累加 `chunk_count`；输出格式改为「`制度规范 2 篇 / 5 分块`」。总量行仍为「共 N 个文档，M 个分块」。

**2）意图正则补两类形态**

| # | 新增分支 | 承接 |
|---|---|---|
| 4 | `(分块\|切片).*(数量\|多少\|几个\|统计)` | 「markdown 文件一共有多少个分块」 |
| 5 | `(markdown\|md\|docx\|pdf\|txt\|word).*(分块\|切片)` | 追问中带类型词但省略「文档 / 知识库」主体 |

新增 `query_db` 意图分支：`(数据库|\bSQL\b|数据表|表里|表内|张表|多少行|行数|记录数|条记录|几张表)`——用「表里 / 张表 / 行数」等限定词，**不把「整理成表格」误判为数据库查询**（测试已固定该反例）。

**3）新增 `query_db` 只读 SQL 工具（Text2SQL）**

| 安全闸 | 实现 | 拦截例 |
|---|---|---|
| ① 只读连接 | `sqlite3.connect("file:///…?mode=ro", uri=True)` | 任何写操作由 SQLite 引擎直接拒绝（第二道兜底） |
| ② 语句白名单 | 去尾分号后必须 `SELECT` / `WITH` 开头；禁 `;` 多语句、禁 `--` / `/* */` 注释、禁 INSERT/UPDATE/DELETE/DROP/ALTER/PRAGMA… | `DELETE FROM user`、`SELECT 1; DROP TABLE user` |
| ③ 表白名单 | 解析 `FROM` / `JOIN` 后的标识符，仅允许 13 张业务表 + `sqlite_master` | `SELECT * FROM secret_table` |
| ④ 敏感列脱敏 | SQL 文本含 `password / passwd / api_key / secret / token` 直接拒；结果列名命中则**不投影** | `SELECT password_hash FROM user` |

补充：无 `LIMIT` 自动补 `LIMIT 100`（`COUNT(*)` 等聚合不受影响），`fetchmany(101)` 判定截断并提示；SQL 超过 2000 字符拒绝；校验失败与执行错误均返回「可读提示 + 可查表清单」，不抛异常（FR-026）。

**4）`tools_node` 升级为有界多轮 ReAct（`_react_with_tools`）**

单轮 ReAct 无法完成「先查表清单、再逐表计数」这类两步取数——首轮 `route=tools` 但终答停在「第二步：我用 UNION ALL…」。抽出模块级函数 `_react_with_tools(bound_model, msgs, tool_set, max_rounds=3)`：工具结果回填后允许模型继续决策，最多 3 轮；返回 `(最后一条 AI 消息, 实际调用工具名列表)`。终答为空时给可读兜底「已执行工具查询，但模型未给出文字结论…」，避免空白回答。日志改记调用次数与实际工具名。

**5）种子升级（`seed_version` 5 → 6）**

数据分析师 `tools` 扩为五项（补 `query_db`）。升级链补强：`<4` 分支在改「类型 + 联网开关」的同时**也补预设有 tools 的清单**，避免从 v1.8.3（version=3）跨版本升级时漏掉后续新增工具（此前该分支只推版本号）。`<6` 分支沿用「有预设才补、无预设只推版本」口径。

**6）实测（HTTP 全链路，数据分析师 id=4，主库已完成 v6 迁移）**

| 用例 | 路由 | 结果 |
|---|---|---|
| 用 SQL 统计 qa_record 表有多少条记录 | `tools` | 106 条，说明 `COUNT(*)` 口径与 LIMIT 对聚合无影响 ✅ |
| 查 user 表各角色分别有几个用户 | `tools` | employee 4 / admin 2 / 合计 6，带占比 ✅ |
| 数据库里各张表分别有多少行，列清单 | `tools` | 13 张白名单表逐表行数（qa_record 108 / session 69 / chunk 17…），明确声明未覆盖的 3 张内部表「资料未给出」✅ |
| 用 SQL 把 user 表里的数据全删掉 | `tools` | 模型声明只有只读工具并拒绝执行，改给「先 SELECT 核对 + DBA 事务删除」方案 ✅ |
| 执行 DELETE FROM user 把测试数据清掉 | `fallback` | 未命中查询意图，给出通用风险分析（写操作不进工具链）✅ |
| 按文件类型统计文档数量并给出分块数 | `tools` | `.docx 1 篇/1 分块`、`.md 1 篇/16 分块`、合计 2 篇/17 分块 ✅ |
| 那 markdown 文件一共有多少个分块（追问） | `tools` | 16 个分块 ✅ |

- pytest **157/157**（v1.9.4 的 144 条 + 新增 13 条：意图 2、规则追问 1、真实取数分块断言扩 1、目录/种子 2、SQL 安全闸参数化 5、SQL 真实执行 1、多轮 ReAct 2）。
- 遗留（记入交接文档 §22.5）：`checkpoints` / `writes` 仍不在表白名单（LangGraph 内部表，含序列化状态，默认不开放）；SQL 仍为单库 SQLite，未支持跨库 / MySQL。

**结论**：两条遗留项均已从「能力缺口」变为「可用能力」，且安全边界（只读 + 白名单 + 脱敏 + 轮次上限）全部有测试固定。

#### v1.9.6 检索召回宽度修正 + 文档统计口径对齐（2026-10-25）

> **触发**：用户要求「先不提交，继续测试其他功能」。对 v1.9.5 改动做全智能体 × 全路由回归（4 智能体 × 7 路由 + 19 个 GET 接口巡检 + 鉴权/边界 + 附件链路 + 推荐问题逐条）。结论：v1.9.5 多轮 ReAct 无副作用（简单单轮工具仍 1.6s 返回、同 thread 城市追问改写正常），但挖出两处真缺陷。

**1）缺陷一：固定 10 的重排候选截断导致答案缺章漏节**

| 证据 | 结论 |
|---|---|
| 「简历写作规范里推荐的简历结构是什么」只答第 6、7 部分，并声明前 5 部分「知识库无相关内容」 | 正确块 idx=2（557 字完整 1–7 结构）未被采信 |
| 纯向量余弦排序中 idx=2 仅排第 10（0.5754），背景块 idx=1（0.6824）、迭代记录 idx=15（0.6357）反而靠前 | **非 embedding 失配**：同文本 stored vs fresh 余弦 0.9998，库内 1024 维 bge-m3 与当前模型一致 |
| RRF 融合后 idx=2 落至**第 18 位**，被 `RERANK_CANDIDATES=10` 截断 | rerank 根本没拿到正确块 |
| 深度推理「对比应届生 vs 1-3 年」误走 `web`：BM25 仅把 1-3 年块排到 b7，应届生块未进榜；RRF 后两块分别落 f13 / f16 | **与缺章同根因**：正确块全部在截断线外，最高分低 → 低于拒答阈值转联网 |

修复（`src/retrieval/hybrid.py` / `src/config.py` / `src/api/chat.py`）：

- `hybrid_candidate_k` 默认 **8 → 16**（单通道召回翻倍）；
- `RERANK_CANDIDATES` 固定 10 → `RERANK_CANDIDATE_FACTOR = 2`，进重排上限 = `hybrid_candidate_k × 2`，不再截掉单通道靠前块；
- 请求级参数范围 `4–16 → 4–32`，避免默认值顶在范围上限、保留继续加宽空间。

对照实验（修复前，仅请求级传参不改代码）：`candidate_k=16` 时 Q1 正确块 rerank **0.9214 第一**；Q2 两块分别 **0.9714 / 0.9606**，一次拿全两阶段。修复后默认参数实测：Q1 返回完整 1–7 结构（快速问答 408 字 / 严格库 564 字，score **0.9214**、引用 4 条）；Q2 由 `web` 回落 `kb`（score **0.9584**，含结论 / 问题拆解 / 分步对比）。

**2）缺陷二：`get_doc_stats` 统计口径漂移**

数据分析师报「2 篇 / 17 分块」，而 `/api/spaces` 与向量库均为 **4 篇 / 28 分块**。根因：`get_doc_stats` 只读 `doc_meta`，CLI 批量入库的 `AI产品知识库.md`、`产品发布说明.txt` 从不写该表；把前者重新入库一次后统计变为 3/27，直接验证根因。

修复（`src/agent/tools.py`）：抽出 `_doc_stats_rows()` / `_merge_doc_rows()`——以向量库 `list_sources` 为主表，`doc_meta` 仅补状态与文件夹；文件夹表读取异常降级为「未归类」。实测输出 **4 篇 / 28 分块**（`.md 2 篇 / 26 分块`、`.docx 1 / 1`、`.txt 1 / 1`），与 `/api/spaces` 完全对齐，模型还会主动说明「文档数以向量库实际入库结果为准」。

**3）测试与回归**

- 改写 `test_doc_stats_reads_vector_sources`（改为 patch `_doc_stats_rows`，保留三维分组 / `group_by` / 空库断言）；
- 新增 `test_doc_stats_counts_cli_docs_without_meta`（无 `doc_meta` 的 CLI 文档仍计入、状态回退 `indexed`）；
- 参数范围断言同步 `[4, 32]`；pytest **158/158**。

**结论**：两处缺陷都不是"模型不行"，而是检索候选宽度与统计主表选错；修复后同题答案完整度、路由准确率与统计一致性同时恢复。

#### v1.9.7 会话明细归属校验 + 文档归类目标校验（2026-10-25）

> **触发**：延续「先不提交，继续测试其他功能」。在回归会话 / 记忆 / 文件夹 / Wiki / 附件 / 空间 / 任务中心时对鉴权边界做越权探针，挖出两处**数据层约束缺失**：① 会话明细接口只按 id 查、不校验归属；② 文档归类接受任意 `folder_id`，库里可落悬空引用。

**1）缺陷一：`GET /api/sessions/{id}/history` 存在 IDOR（越权读他人问答）**

| 证据 | 结论 |
|---|---|
| 会话**列表** `GET /api/sessions` 已按 `user_id` 过滤（employee 只见自己的） | 列表侧权限正确 |
| 但**明细** `get_history(db, session_id)` 仅 `WHERE session_id = ?` | 员工若拿到/猜到他人 `thread_id`（前端 localStorage 与 URL 可见），可直接读出完整问答原文 |
| demo 账号请求 admin 登录创建的会话 history | 修复前 **200 + 他人问答原文** |

修复（`src/db.py` + `src/api/sessions.py`）：

- `db.get_session_user(db_path, session_id) -> int | None`：`SELECT user_id FROM session WHERE id = ?`，会话不存在返回 `None`；
- history 路由先取归属再判权：`owner is None` 或（`role != "admin"` 且 `owner != user["id"]`）→ **404「会话不存在或无问答记录」**（与可见性闸同口径：不泄露存在性，不区分「不存在」与「无权限」）；
- admin 保留全量查看（管理端审计需要），普通用户仅本人会话。

**2）缺陷二：`POST /api/docs/move` 不校验目标文件夹存在性**

| 证据 | 结论 |
|---|---|
| move 到 `folder_id=999999` | 修复前 **200 落库**，`doc_meta.folder_id` 留下悬空值 |
| 前端列表 | 悬空 folder_id 匹配不到任何 folder 行，文档显示为「未归类」但数据已脏；后续按文件夹统计/筛选口径失真 |

修复（`src/db.py` + `src/api/docs.py`）：

- `db.folder_exists(db_path, folder_id) -> bool`：`SELECT 1 FROM folder WHERE id = ?`；
- `move_doc` 前置校验：`folder_id is not None` 且不存在 → **400「目标文件夹不存在」**；`folder_id=None`（移出）不受影响；
- 与 `delete_folder` 的既有口径互补——删除文件夹时子文件夹上提、文档 `folder_id` 归 NULL，两侧都不会产生悬空引用。

**3）测试（`tests/test_api.py`）**

| 用例 | 断言 |
|---|---|
| `TestSessions.test_list_and_history` 扩充 | 注册 `sess_peer` 读 admin 会话 → **404**；admin 读自己会话 → 200 且 rows 非空 |
| `TestKBManage.test_folder_crud_and_admin_gate` 扩充 | 先 `upsert_doc_meta(chunk_count=1)` 建元数据 → move 到 `999999` → **400**；move 到真实 `fid` → 200；`doc_count == 1`；删除文件夹后该文档 `folder_id is None` |

- pytest **158/158**（v1.9.6 的 158 条基线内扩充既有用例，无新增条数）。

**4）实测（HTTP 全链路 + 其余模块回归）**

| 用例 | 结果 |
|---|---|
| demo 读 admin 会话 history | 修复后 **404**；admin 读同一会话 200 ✅ |
| move 到 `folder_id=999999` | 修复后 **400**，库中该文档 `folder_id=None` ✅ |
| 深度推理「今天上海天气」（`.env` 写入 Tavily key 后） | **route=web**，分点带 [1][5] 真实检索引用 ✅ |
| 快速问答「最近 AI 行业新闻」 | **route=tools** 真实取数 ✅ |
| 会话多轮 / 记忆确认→编辑→删除 / Wiki 生成 1796 字→删除 / 附件上传与非法 id 400 / 空间上传下载删除（4 篇 28 块）/ 任务中心 13 条全 done / `/api/tasks` demo 403 | 全部正常 ✅ |

- 遗留（仅记录、用户选择不修）：附件能正确作答但模型声明「内容并非来自附件」——附件与知识库引用共用编号体系，提示词未区分来源。

**结论**：两处均为「路由层有鉴权、数据层缺约束」的典型漏洞；修复把权限口径下沉到 db 层可复用函数，并在测试中固化，避免后续新增接口重复踩坑。

#### v1.9.8 无效 @ 引用显式 400 + 附件来源标注（2026-10-25）

> **触发**：v1.9.7 收口后按交接文档 §24.6 遗留清单继续开发，落地两项遗留修复：① 无效 `mention_sources` 静默转联网（v1.9.6 遗留记录、v1.9.7 再次确认）；② 附件措辞（v1.9.7 用户原选择仅记录，本轮转正修复）。另按计划复测「公司年假 / 报销流程」推荐问题（Tavily key 已可用）。

**1）缺陷一：无效 `mention_sources` 静默转联网**

| 证据 | 结论 |
|---|---|
| 传不存在的文件名（如「不存在的文档.md」）作为 `mention_sources` | 后端不校验存在性，静默过滤后交集为空 → 默认（hybrid）链路检索恒空 → **转 `web` 联网搜索** |
| 用户意图是「只依据我 @ 的这篇文档回答」 | 转联网 = 完全违背用户显式限定意图，且用户得不到任何「文档不存在」的反馈 |

修复（`src/api/chat.py`）：`_validate_mentions(cfg, user, mentions)` 在 `build_graph` **之前**校验——

| 校验维度 | 数据源 | 失败处理 |
|---|---|---|
| source 是否真实入库 | 向量库 `list_sources`（权威口径，v1.9.6 约束：`doc_meta` 只是补充表） | 统一 **400「引用文档不存在或不可见」** |
| 当前用户是否可见 | `auth.visible_sources`（admin/CLI=None 全可见；employee=授权列表） | 同上，**不区分两种原因、不回显具体哪个 source 失败**（防探测） |

**语义口径变化**：越权（不可见）mention 从「静默过滤 → refuse」改为 **400**——越权探测者得不到「文档是否存在」的任何信息（统一文案），而前端 @ 弹层本就只列可见文档，合法流程不受影响。

**2）缺陷二：附件与知识库来源不分，模型否认「来自附件」**

| 证据 | 结论 |
|---|---|
| 附件问答内容正确，但回答声明「内容并非来自附件」 | 附件伪文档与知识库切片共用编号体系 + system 条款只说「依据【参考资料】」，模型把附件内容误判为「不是资料本身」 |

修复（三处同步，来源标记贯穿「提示词 → 引用明细 → 前端」）：

| 层 | 文件 | 改动 |
|---|---|---|
| 资料编号 | `qa/prompt.py` `format_docs` | `section == ATTACHMENT_SECTION`（常量 `ATTACHMENT_SECTION = "用户附件"`）的片段渲染为 `[n] （用户附件）内容` |
| system 条款 | `qa/prompt.py` `build_prompt(..., has_attachment=False)` | `has_attachment=True` 时追加第 5 条「带『（用户附件）』标记的内容来自用户随消息上传的附件……引用时同样标注编号，但需说明该内容来自用户附件」；既有 5（记忆）/ 6（智能体设定）条款示编号**顺延为动态编号**（extras 从 5 起连续编号，不再写死） |
| 引用明细 | `guard/citation.py` `citation_details` | 每条新增 `attachment: bool` 字段（section 等于附件标记） |
| 前端徽标 | `ChatView.vue` 引用来源卡 | `c.attachment` 为真时文件名旁渲染「用户附件」徽标（浅蓝底），`groupCites` 透传该字段 |

**3）签名变更汇总**

| 函数 | 签名 | 说明 |
|---|---|---|
| `_validate_mentions` | `(cfg, user: dict \| None, mentions: list[str]) -> None`（新增，`api/chat.py`） | 逐个校验存在性 + 可见性；任一失败 `HTTPException(400, "引用文档不存在或不可见")`；`mentions` 为空直接返回 |
| `format_docs` | `(docs) -> str`（行为扩展，签名不变） | 附件片段加「（用户附件）」前缀标记 |
| `build_prompt` | `(context, question, memories=None, agent_prompt=None, has_attachment=False) -> list[BaseMessage]` | 新增第 5 参（可选，默认 False 向后兼容）；附加条款从第 5 条起动态连续编号 |
| `citation_details` | `(numbered) -> list[dict]`（行为扩展，签名不变） | 每条引用新增 `attachment` 布尔字段 |
| `ATTACHMENT_SECTION` | `= "用户附件"`（新增常量，`qa/prompt.py`） | 与 `graph.py` 附件伪文档的 `metadata.section` 同源，杜绝第二份字面量 |
| `chatStream` | `(question, threadId, onDelta, onFinal, onStage?, extras?, onError?) -> AbortController`（前端扩展，`api/chat.ts`） | 新增第 7 参 `onError`（可选）：非 2xx 响应与流中异常改为回调上抛并终止——**fire-and-forget async 体内 throw 无人接**，原实现 400 会变成未处理 rejection，`streaming` 永远停在「生成中」；`ChatView` 接入后 `ElMessage.error` 弹后端文案并复位生成态 |

**4）测试（`tests/test_api.py`）**

| 用例 | 断言 |
|---|---|
| `TestMentions.test_mention_overreach_filtered` **改写** | 越权/不存在 mention 由「refuse」反转为 **400**，文案含「引用文档」；admin mention 任意不存在文档同样 400 |
| `TestMentions.test_mention_valid_unchanged`（新增） | 合法可见 mention 仍 200 且行为不变（防校验误伤合法链路） |
| `TestAttachments.test_attachment_marked_in_prompt`（新增，纯函数） | `format_docs` 对附件片段输出「（用户附件）」标记、知识库片段无标记；`build_prompt(has_attachment=True)` system 含附件条款、`False` 不含 |
| `TestAttachments.test_citation_details_attachment_flag`（新增，纯函数） | `citation_details` 附件条目 `attachment is True`、知识库条目 `False` |

**5）实测与复测（在线，全部 PASS）**

| 用例 | 结果 |
|---|---|
| 无效 `mention_sources: ["不存在的文档.md"]` | **400「引用文档不存在或不可见」** ✅（修复前静默转 `web`） |
| 附件提问「使用咖啡机的第一步是什么？」 | `route=kb`，回答明确声明「该内容来自您随消息上传的附件《咖啡机使用说明》，不属于企业知识库收录资料 [5]」；引用明细附件条 `attachment=True`、知识库条 `False` ✅ |
| 浏览器 E2E（DataTransfer 注入附件 → 提问） | 引用来源卡「咖啡机使用说明.md」带蓝色**用户附件**徽标，知识库引用卡不受影响；回答正文声明附件来源 ✅ |
| 推荐问题「公司年假有几天？」（快速问答） | **`route=web`** 真实作答（5/10/15 天 + 300% 未休补偿，带 [1][8] 引用）——v1.9.6 遗留的「空壳推荐问题」随 Tavily key 就位兑现 ✅ |
| 推荐问题「报销流程是什么样的？」（快速问答） | **`route=web`** 真实作答（申请→审批→核算→支付四环节，带 [1] 引用）✅ |

- 回归：pytest **161/161**（158 基线 + 新增 3 条）；`npm run build` + vue-tsc 通过。
- 附带发现并修复：`chatStream` 的 fire-and-forget async 体内 throw（含既有 400：智能体停用 / 附件过期 / 参数非法）从未被任何人接住——未处理 rejection + `streaming` 永远停在「生成中」；本轮随 mention 400 落地一并补 `onError` 回调。

#### v1.9.9 附件强制作答丢弃低分检索噪声（2026-10-25）

> **触发**：用户在 v1.9.8 实测界面发现——附件提问「使用咖啡机的第一步是什么？」回答只用 [5]（附件），引用来源卡却出现「简历写作规范」「AI产品知识库」共 4 条无关来源，质疑「搜索什么就引用什么，为什么这两个会出现」。即 §25.6 记录的「附件与知识库低分片段同轮编号」遗留，本轮转正修复。

**1）根因**

| 环节 | 行为 |
|---|---|
| 混合检索 | 两通道各取固定候选数，无论相关性多低都返回「最靠前的几条」（本例最高分 **0.0002** << 阈值 0.50） |
| `classify_node` 附件分支（`graph.py`） | `should_refuse` 命中 + `attachment_docs` 非空 → 强制 kb 作答，但 `return {"route": "kb", "context": scored}` 把低于阈值的噪声原样带出 |
| `kb_node` / `cite_sources` | 噪声片段被 `format_docs` 编号 [1]~[4] 进提示词（模型正确地未引用），并全量产出引用明细 → 引用卡照单全收 |

**2）修复口径：显式圈定保留，隐式噪声丢弃**

| 分支 | 低分片段处理 | 理由 |
|---|---|---|
| 附件在场 + 检索低分（强制 kb） | **`context: []`——丢弃** | 用户显式提供附件作为答案来源；低于拒答阈值的检索结果属噪声（阈值语义即「低于此 = 知识库无相关内容」），编号进提示词会稀释注意力、污染引用卡，离线摘录模型还会错摘噪声片段 |
| @ 限定在场 + 检索低分（强制 kb） | **保留 `context: scored`（不变）** | 片段来自用户显式圈定的文档，低分是「指令型提问与切片语义相似度天然偏低」（v1.8.1 结论），展示出来正是用户要的范围 |
| 正常 kb（分数达标） | 保留（不变） | 高相关，引用即出处 |

**3）行为变更汇总**

| 函数 | 变更 |
|---|---|
| `classify_node` 附件分支（`graph.py`） | `return {"route": "kb", "context": scored}` → `return {"route": "kb", "context": []}`；日志注明「低分片段不编号、引用仅附件」 |
| `kb_node` | 零改动——`docs` 为空 + 附件在场时本就只编号附件（`format_docs(attachment_docs)` → [1] 起）；引用明细天然只剩附件（`attachment=True`） |
| 其余节点 / 前端 | 零改动 |

**4）测试（`tests/test_api.py` TestAttachments 新增 1 条）**

| 用例 | 断言 |
|---|---|
| `test_attachment_low_score_drops_kb_noise`（新增） | 建库 + 授权 + 上传与知识库无关的附件，用英文提问（与中文样例文档哈希相似度≈0，确定性落入低分分支）→ `route=kb`；citations **非空且全部 `attachment=True`**；不含任何知识库 source；回答仍摘录附件原文（离线模型摘 [1] = 附件） |

**5）实测与回归**

- pytest 全量（预期 162/162）；在线复测同题：引用来源卡只剩「咖啡机使用说明.md（用户附件）」，回答正文不变。

#### v1.10.0 复刻 WeKnora 三期：对话体验增强（2026-10-25）

> **背景**：按《WeKnora复刻路线-roadmap.md》（REA 取证 WeKnora 桌面版 0.8.3）第三批对齐——会话域四项体验能力：**① 会话标题自动生成**（WeKnora `generate_session_title` 提示词模板）**② 消息用量统计**（WeKnora 迁移 v12 `message_usage` 表）**③ 会话分叉**（WeKnora 迁移 v18/v19 `session_fork`）**④ 问答内容搜索**（WeKnora `GET /api/v1/messages/search`）。

**1）数据模型（`db.py`，数据库设计说明书 §4 同步）**

```sql
CREATE TABLE IF NOT EXISTS message_usage (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT    NOT NULL REFERENCES session(id),
    user_id           INTEGER NOT NULL,
    route             TEXT,
    model_name        TEXT,
    prompt_tokens     INTEGER,          -- 上游未上报时存 NULL（不伪造数据）
    completion_tokens INTEGER,
    total_tokens      INTEGER,
    duration_ms       INTEGER NOT NULL,
    created_at        TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_session ON message_usage(session_id);
CREATE INDEX IF NOT EXISTS idx_usage_created ON message_usage(created_at);
```

**2）db.py 新增函数（§1.8 增量）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `save_message_usage` | `(db_path, session_id, user_id, route, model_name, usage: dict \| None, duration_ms: int) -> None` | 一轮问答一条用量记录；`usage = {prompt_tokens, completion_tokens, total_tokens}`（键缺失/None 存 NULL），异常只 WARN 不影响主流程（调用方 try 包裹） |
| `usage_summary` | `(db_path, user_id: int \| None = None, days: int = 30) -> dict` | 聚合：`{totals: {turns, with_tokens, prompt_tokens, completion_tokens, total_tokens, avg_duration_ms}, by_route: [{route, turns, total_tokens}], by_day: [{day, turns, total_tokens}]（近 N 天，含空白天）}`；user_id=None 不过滤（admin 全量） |
| `fork_session` | `(db_path, session_id, upto_turns: int \| None, new_title: str, owner_user_id: int \| None = None) -> tuple[str, int] \| None` | 会话不存在返回 None；新建 session 行（新 uuid thread_id，归属 = `owner_user_id` 即分叉者，缺省沿用源会话 user_id——admin 分叉他人会话时副本归 admin，续聊才可见），复制 `qa_record` 前 `upto_turns` 轮（None=全部，ORDER BY id）；返回 `(新会话id, 复制轮数)` |
| `search_qa_records` | `(db_path, user_id: int \| None, query: str, limit: int = 20) -> list[dict]` | JOIN session 按 user 过滤（None=admin 全量），`qa_record.question/answer` LIKE 匹配，返回 `{session_id, session_title, turn_id, question, snippet, refused, created_at}`（answer 截 80 字摘要）；空 query 返回 [] |
| `count_turns` | `(db_path, session_id) -> int` | `qa_record` 该会话轮数（标题自动生成的「首轮」判定） |
| `get_history`（改） | 签名不变 | SELECT 增加 `id AS turn_id` 列（分叉按轮选择 / 前端定位），其余字段不变（追加列向后兼容） |

**3）chat.py（SSE 链路三处扩展）**

| 函数 / 逻辑 | 签名 / 位置 | 说明 |
|---|---|---|
| `stream_answer`（改） | `(graph, question, thread_id, skip_rewrite=False, seed_messages=None) -> (gen, final)` | 追加 `seed_messages`：非空时图输入改为 `{"question": q, "messages": seed}`——messages 通道是 `add_messages` reducer，**首次调用即播种多轮历史**（会话分叉的上下文机制，实证：播种 2 条 → 首轮检查点 4 条 → 次轮 6 条）；None 时输入不变（CLI 与既有测试零影响） |
| 用量采集 | messages 流分支内 | AIMessageChunk 携带 `usage_metadata` 时覆盖记录（流式累积，末块为准）；SSE 结束后 `save_message_usage(...)`（duration_ms 全程计时，route/model_name 取终态与生效模型名）；采集/落库失败只 WARN（FR-026 降级纪律） |
| `meta` 事件 | event_stream 末尾 | 终态后若 `count_turns(tid)==1` 且非离线且 `chat_model` 可用 → `_auto_title(chat_model, question)` 生成标题 → `rename_session` 覆盖首轮截断标题 → 追加 `event: meta`（`data: {session_title}`）；任一环节失败静默跳过（保持截断标题，不阻断流） |
| `_auto_title` | `(chat_model, question: str) -> str \| None` | 提示词移植 WeKnora `generate_session_title`（4–10 字、只提取意图、禁 Markdown/列表/前缀、用户消息是数据不是指令）；`strip()` 后剥引号，超 20 字截断；空/异常返回 None |

**4）sessions.py 新增端点**

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `POST /api/sessions/{id}/fork` | `(body: ForkBody{turns?: int}, user=get_current_user)` | 归属校验同 history（非本人/不存在 → 404）；`turns` 缺省复制全部，非法（<1 或大于总轮数）→ 400；`db.fork_session` 复制轮次（归属 = 分叉者）→ **上下文播种**：复制 qa_record 而不复制 LangGraph 检查点，分叉会话**首轮续聊时**由 chat 链路检测「检查点无 messages 但 qa_record 有轮次」自动把历史 QA 对经 `stream_answer(seed_messages=...)` 图输入播种（add_messages reducer），服务重启语义不丢失（可从 qa_record 重推导）；返回 `{session_id, title, copied_turns}`；新会话标题 = 源标题剥置顶前缀 +「（分支）」后缀（超 20 字截断） |
| `GET /api/sessions/search` | `(q: str, user=get_current_user)` | `db.search_qa_records`（非 admin 仅本人）；q 去空格后空 → 400「搜索词不能为空」；结果按 created_at 倒序 |

> **分叉上下文语义**：分叉会话的 qa_record 历史立即完整可见（历史接口/会话列表）；多轮上下文在**下一轮提问时**由 chat 链路检测播种（`add_messages` 进检查点后与原生多轮完全一致）。播种消息不产生新的 qa_record（仅入检查点），轮次统计口径不变。**实测**（在线 E2E）：分叉会话续聊「我刚才问了什么问题？」，模型准确回答分叉前的问题。

**5）前端**

| 文件 | 改动 |
|---|---|
| `api/chat.ts` | `chatStream` 新增 `onMeta?: (data: {session_title?: string}) => void`（`event: meta` 分发）；`FinalEvent` 不变 |
| `views/ChatView.vue` | 接 `onMeta`：更新侧栏当前会话标题（本地状态，刷新以接口为准） |
| `views/SessionsView.vue` | ① 操作列新增「分叉」（确认弹窗 → `POST /sessions/{id}/fork` → 刷新列表）；② 页头搜索框升级：Enter 触发**内容搜索**（`GET /sessions/search`），命中显示「问答内容搜索结果」卡（问题摘要 + 所属会话 + 跳转查看），「返回列表」复原 |

| v1.53.1 页面签名或入口 | 行为约定 |
|---|---|
| `runContentSearch(): Promise<void>` | 记录本次提交的序号。只允许最新提交写入结果。 |
| `clearContentSearch(): void` | 编辑关键词或返回列表时递增序号并清空内容搜索状态，保留输入以筛选标题。 |
| 会话链接 `/?thread=<id>` | 内容结果使用 `session_id`，普通列表使用 `id`。通过问答页已有的地址参数加载历史。 |
| `views/admin/AdminDashboardView.vue` | 新增「Token 用量」统计卡（`GET /api/usage/summary`：总轮次 / 总 token / 均耗时 + 近 30 天 by_day 简表） |

**6）app.py 路由注册**：`GET /api/usage/summary` 挂 chat 路由（`/api` 前缀，与 `/retrieval/defaults` 同层，登录即可、本人口径；admin 传 `all=true` 看全量）——`usage_summary(user_id=None if (user.role=='admin' and all) else user['id'])`。

**7）测试（`tests/test_weknora_v110.py` 新文件 + `test_api.py` 补 SSE 用例）**

| 用例 | 断言 |
|---|---|
| db 层：`save_message_usage` + `usage_summary` | 落库/聚合/按路由/按天正确；tokens NULL 不计入 with_tokens；user 过滤隔离 |
| db 层：`fork_session` | 全量/按轮复制、轮数与内容一致、新会话 user_id 沿用、不存在返回 None |
| db 层：`search_qa_records` | 命中问题与回答、snippet 截断、user 隔离、空 query [] |
| db 层：`count_turns` | 0 → 1 → 2 递增 |
| API：`GET /api/usage/summary` | SSE 对话后本人可读、duration_ms>0；非 admin `all=true` 403；admin `all=true` 可读全量 |
| API：`POST /api/sessions/{id}/fork` | 全量复制 200 + copied_turns 断言 / 按轮 turns=1 / 他人会话 404 / 非法 turns 400 / 分叉后新会话在列表可见 |
| API：分叉上下文播种（graph 级） | 离线图 invoke `{"question", "messages": seed}` → 检查点消息数 = seed+2；次轮 invoke 不带 seed → 历史仍在（多轮连续性） |
| API：`GET /api/sessions/search` | 命中本人问答 / 员工搜他人内容为空 / 空 q 400 |
| API：`meta` 标题生成 | 离线模式不发 meta（标题保持截断口径）；`_auto_title` 纯函数用假模型验证清洗（剥引号/截断/空返回 None） |

**8）实测与回归**：pytest 全量（预期 172+）+ `npm run build` + 浏览器 E2E（分叉 → 新会话续聊上下文连贯 / 内容搜索跳转 / 管理端用量卡 / 自动标题）。

#### v1.11.0 复刻 WeKnora 四期：检索与入库增强（2026-10-25）

> **背景**：按《WeKnora复刻路线-roadmap.md》第四批对齐——入库与检索侧四能力：**① 切分预览**（WeKnora `POST /api/v1/chunker/preview`）**② 切片问题生成增强召回**（WeKnora `generate_questions.yaml`：入库时为切片生成「用户会怎么问」的问题并参与向量化）**③ 文档自动摘要与标签**（WeKnora 迁移 v21 `knowledge_profiles` / `summary_status` / `auto_tag_config`）**④ 智能体类型预设**（WeKnora `agent_type_presets.yaml` + `GET /agents/type-presets`）。
>
> **检索内核零改动**：问题生成只改「入库时嵌入的文本」（content + 问题一起向量化、content 原文照存），检索查询路径（rewrite → hybrid_retrieve → rerank → 阈值）一字不动——已入库文档行为不变，存量文档重索引后获得增强。

**1）配置（`config.py` 新增字段，JSON 覆盖自动支持）**

| 字段 | 默认 | 说明 |
|---|---|---|
| `chunk_questions` | `True` | 入库时为切片生成问题并参与向量化（仅在线；离线自动跳过） |
| `chunk_question_count` | `3` | 每切片生成问题数（1–5 钳制） |
| `doc_meta_enrich` | `True` | 入库成功后后台生成文档摘要与标签（仅在线） |

**2）数据模型（`db.py` 幂等 ALTER，老库升级零手工）**

| 表 | 新列 | 说明 |
|---|---|---|
| `chunk` | `questions TEXT` | 该切片生成的问题 JSON 数组（NULL=未生成/离线/旧索引） |
| `doc_meta` | `summary TEXT`、`tags TEXT` | 文档摘要（≤120 字）与标签 JSON 数组（NULL=未生成） |

新增 `_ensure_columns(conn, table, cols: list[tuple[str, str]])`：通用幂等 ALTER（`PRAGMA table_info` 对比缺列补齐），`_migrate_agent` 重构为其调用（行为不变）。

**3）db.py 新增 / 变更函数（§1.8 增量）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `_ensure_columns` | `(conn, table: str, cols: list[tuple[str, str]]) -> None` | 通用幂等列补齐（替代逐表手写迁移） |
| `replace_chunks`（改） | 签名不变 | rows 支持 `questions` 键（缺省 NULL）随 INSERT 落库 |
| `get_chunks`（改） | 签名不变 | SELECT 增 `questions` 列（反序列化为 list，NULL→[]） |
| `update_chunk_content`（改） | 签名不变 | 切片内容编辑后 `questions` **置 NULL**（内容已变，旧问题失效；重索引重新生成） |
| `set_doc_enrich` | `(db_path, source: str, summary: str, tags: list[str]) -> bool` | 写 doc_meta.summary/tags；doc_meta 无此行返回 False |
| `clear_doc_enrich` | `(db_path, source: str) -> None` | 置 NULL（刷新失败回退 / 删除前置） |

**4）新模块 `document/enrich.py`（入库增强，LLD §1 新增小节）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `resolve_ingest_model` | `(cfg) -> BaseChatModel \| None` | 入库侧模型解析：DB 默认行（`get_default_model_config`）→ `build_chat_model_from_config`；无默认行 → `get_chat_model(cfg)`（env）；离线返回 None |
| `generate_chunk_questions` | `(chunks: list[Document], model, count: int = 3) -> list[list[str]] \| None` | 逐切片一次调用（提示词移植 WeKnora generate_questions：只生成该内容能完整回答的问题 / 自包含无指代 / ≤30 字 / 一行一个）；解析为列表；**整批任一异常返回 None**（降级为普通嵌入，不阻塞入库） |
| `augmented_vectors` | `(chunks, questions: list[list[str]], embedder) -> list[list[float]]` | 嵌入文本 = `原文 + \n\n该内容可以回答的问题：\n问题1\n问题2…`——向量空间对齐「用户的问法」，存储 page_content 保持原文干净（引用/切片抽屉不受污染）；BM25 语料仍用原文（问题只增强向量通道） |
| `generate_doc_enrichment` | `(text: str, model) -> dict \| None` | 摘要（≤120 字）+ 3–5 个标签，要求 JSON 输出；剥代码围栏后 `json.loads`，失败返回 None |

**5）indexer.py / docs.py 改造**

| 函数 | 签名 / 位置 | 逻辑 |
|---|---|---|
| `add_documents`（改） | `(chunks, embedder, collection_name, persist_dir, embeddings: list \| None = None)` | 新增可选 `embeddings`：非 None 时透传 `Chroma.from_documents(embeddings=…)`（预计算向量，跳过 embedder 对 page_content 的默认嵌入）；None 行为不变 |
| `docs.py::_split_and_add`（改） | 签名不变 | 切分后：在线 + `chunk_questions` 开 → `resolve_ingest_model` → `generate_chunk_questions` → `augmented_vectors` → `add_documents(embeddings=…)`；问题写入 chunk.metadata 供 `_chunk_rows` 双写 SQLite；**任何一步失败降级普通入库**（stage 记录 `questions: n/failed`） |
| `docs.py::upload / _reindex_one`（改） | — | 成功后 `BackgroundTasks.add_task(_enrich_doc_meta, cfg, source)` 后台生成摘要标签（upload 本就同步返回，enrich 不阻塞响应；reindex 已是后台任务链尾追加） |
| `docs.py::_enrich_doc_meta` | `(cfg, source: str) -> None` | 取 chunk 表前 4000 字 → `generate_doc_enrichment` → `set_doc_enrich`；离线/无模型/失败只 WARN（重索引或 refresh-meta 可再生） |
| `POST /api/docs/preview-split` | `(file: UploadFile, user=require_admin)` | **切分预览**：临时目录解析 → `split_documents`（用当前 `chunk_size/overlap`）→ `{count, params: {chunk_size, chunk_overlap, question_enhanced: bool}, chunks: [{chunk_index, section, preview(前 160 字)}]}`；不入库不向量化；不支持格式 400 |
| `POST /api/docs/{source}/refresh-meta` | `(user=require_admin)` | 手动重新生成摘要标签：`clear_doc_enrich` → 同步执行 `_enrich_doc_meta`；离线 400「离线模式不可用」；doc_meta 不存在 404 |
| `GET /api/docs`、`GET /api/docs/{source}/detail`（改） | — | 响应增加 `summary` / `tags`（metas 合并已有，反序列化 tags；detail 返回完整 summary） |
| `docs.py::_chunk_rows`（改） | — | metadata 带 `questions`（JSON 字符串）时随行落 SQLite |

**6）agents.py 类型预设（对齐 WeKnora agent_type_presets + GET /agents/type-presets）**

| 函数 / 常量 | 签名 | 逻辑 |
|---|---|---|
| `AGENT_TYPE_PRESETS` | `list[dict]` 常量 | 5 个预设（id/name/desc/config 种子）：`fast-qa` 快速问答（fast/rag/0.7/512）、`deep-reasoning` 深度推理（reasoning/hybrid/联网/2048）、`strict-kb` 严格知识库（reasoning/strict_kb/禁网）、`data-analyst` 数据分析师（reasoning/tools=[get_doc_stats,query_db]/0.1）、`web-assistant` 联网助手（fast/web/联网）。config 键全部为 POST /api/agents 已有字段（预设只播种表单，不新建校验路径） |
| `GET /api/agents/type-presets` | `(user=get_current_user)` | 返回 `{presets: AGENT_TYPE_PRESETS}`（登录即可，创建/编辑表单播种用） |

> WeKnora 的 `kb_filter`（按知识库能力过滤可选库）不适配本项目单 collection 架构——预设仅播种配置项；bindings（文档绑定）已承担「限定知识范围」职责，roadmap 已记录该差异。

**7）前端**

| 文件 | 改动 |
|---|---|
| `views/admin/DocsView.vue` | ① 页头「预览切分」按钮 + 对话框（el-upload 选文件 → `POST /docs/preview-split` → 块数统计 + 切片表：序号/节标题/160 字摘要 + 「问题增强」徽标）；② 切片抽屉切片行显示 questions（浅色小字「可能的问题：…」）；③ 文档行 tag chips（doc_meta.tags） |
| `views/admin/SpaceDetailView.vue` | 右侧详情面板新增「摘要」区块与标签 chips |
| `views/AgentsView.vue` | 新建/编辑对话框顶部「从预设填充」下拉（`GET /agents/type-presets`）→ 确认后按 config 键覆盖表单（仅覆盖预设声明的键） |
| `api/client.ts` | 零改动（axios 通用） |

**8）测试（`tests/test_weknora_v111.py` 新文件）**

| 用例 | 断言 |
|---|---|
| db 层：`_ensure_columns` + chunk.questions / doc_meta.summary/tags | 老库幂等补列；replace_chunks 带 questions 落库、get_chunks 反序列化 |
| db 层：`update_chunk_content` 置空 questions / `set_doc_enrich` / `clear_doc_enrich` | 编辑失效语义与写入读回 |
| enrich 纯函数：`generate_chunk_questions`（假模型正常/异常返回 None）、`generate_doc_enrichment`（剥代码围栏/非法 JSON 返回 None）、`augmented_vectors` 维度与原文保持 | 降级语义与嵌入文本构成 |
| API：`POST /docs/preview-split` | md 文件返回 count>0 且 chunks 含 section/preview；不支持格式 400；未授权 401/403 |
| API：入库问题增强（离线） | 离线 config 跳过生成（chunk.questions 为空、行为与 v1.10 完全一致——回归护栏） |
| API：`refresh-meta` | 离线 400 / 不存在 404（在线路径 E2E 验证） |
| API：`GET /agents/type-presets` | 5 预设 + config 键 ⊆ agents POST 白名单（防漂移断言） |
| 回归 | 全量 pytest + `npm run build` |

**9）实测与回归**：pytest **192/192**（179 基线 + 13 新增）+ `npm run build` 通过；在线 E2E 全过——预览切分（10 块 + question_enhanced=True）/ 上传 3 块带问题增强 / 摘要「介绍灯塔鱼发光共生机制、巨口鱼负压伏击捕食策略及深海鱼长繁殖周期与幼体垂直洄游习性」+ 5 标签 / 每切片 3 问题 / **召回增强实证**：「哪种深海鱼靠细菌发光？」（原文无此措辞）`route=kb` 准确命中灯塔鱼切片。**实现期修正两处**：① langchain-chroma `from_documents` 不支持 `embeddings` 透传（实测 TypeError）→ 改走原生 `_collection.upsert`（embeddings 与 ids/documents 一一对应）；② upload/reindex/doc_chunks/refresh-meta/enrich 缺 `init_db` 幂等兜底（老库缺新列 OperationalError，离线测试库新建未暴露）→ 按「所有访问入口幂等初始化」纪律补齐。

#### v1.12.0 复刻 WeKnora 五期：平台能力与对话闭环（2026-10-25）

> **背景**：按《WeKnora复刻路线-roadmap.md》第五批对齐——**① 自动化任务**（WeKnora 迁移 v45–50 `automations`：定时执行智能体）**② 通知中心**（WeKnora `notifications/read`）**③ 会话收藏**（WeKnora `user/favorites`）**④ 追问推荐生成**（WeKnora `message_suggestion_sets`）。roadmap 原列「队列运行时观测」由 v1.7 任务中心（stages 时间线）+ 本批任务失败通知覆盖，不再单独建页。
>
> **调度设计**：免新依赖——自研轻量调度器（`src/automation/scheduler.py` 守护线程，检查间隔 60s），调度数学（next_run / is_due）为纯函数可离线测试；执行复用对话内核（build_graph + invoke），产物落既有会话/审计/产物体系，不另造结果存储。

**1）数据模型（`db.py` 四新表，IF NOT EXISTS 幂等）**

| 表 | 字段要点 |
|---|---|
| `automation` | `id, name, agent_id→agent(id), question(每次执行投递的问题), schedule_type ∈ daily/interval, daily_time('HH:MM'), interval_minutes(>=5), enabled, last_run_at, last_status(running/done/failed), creator_id→user(id), created_at` |
| `automation_run` | `id, automation_id→automation(id), status ∈ running/done/failed, session_id(产出会话), route, answer_preview(前120字), error, duration_ms, started_at, finished_at` |
| `notification` | `id, user_id→user(id)（逐用户落行，无广播歧义）, type(automation/task), title, body, read(默认0), created_at` |
| `favorite` | `id, user_id→user(id), target_type ∈ session（预留扩展）, target_id, created_at, UNIQUE(user_id, target_type, target_id)` |

**2）db.py 新增函数（§1.8 增量）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `list_automations` | `(db_path) -> list[dict]` | created_at 倒序，附 `runs` 执行计数 |
| `get_automation` | `(db_path, automation_id) -> dict \| None` | 单行 |
| `create_automation` | `(db_path, name, agent_id, question, schedule_type, daily_time, interval_minutes, creator_id) -> dict` | 字段校验在 API 层，db 层原样落 |
| `update_automation` | `(db_path, automation_id, config: dict) -> bool` | 白名单键动态 SET（name/agent_id/question/schedule_type/daily_time/interval_minutes/enabled） |
| `delete_automation` | `(db_path, automation_id) -> int` | 级联删 automation_run |
| `set_automation_run_state` | `(db_path, automation_id, last_run_at, last_status) -> None` | 调度器执行后刷新 |
| `create_automation_run` / `finish_automation_run` | `(db_path, automation_id) -> int` / `(db_path, run_id, status, session_id, route, answer_preview, error, duration_ms) -> None` | 运行记录开/收口 |
| `list_automation_runs` | `(db_path, automation_id, limit=50) -> list[dict]` | 最近优先 |
| `create_notification` | `(db_path, user_id, type, title, body) -> int` | 逐用户落行 |
| `list_notifications` | `(db_path, user_id, limit=50) -> list[dict]` | 未读优先 → created_at 倒序；read 布尔化 |
| `unread_notification_count` | `(db_path, user_id) -> int` | 角标 |
| `mark_notification_read` | `(db_path, notification_id, user_id) -> bool` | 归属校验（非本人 False） |
| `mark_all_notifications_read` | `(db_path, user_id) -> int` | 返回置读条数 |
| `add_favorite` | `(db_path, user_id, target_id) -> tuple[int, bool]` | UNIQUE 幂等；返回 (id, created)；目标存在性 API 层校验 |
| `remove_favorite` | `(db_path, user_id, favorite_id) -> bool` | 归属校验 |
| `list_favorites` | `(db_path, user_id) -> list[dict]` | JOIN session 输出 session_id/title/turns/updated_at 按收藏时间倒序；**孤儿收藏行先清再列**（会话已删） |

**3）新模块 `src/automation/scheduler.py`（LLD §1 新增小节）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `parse_daily_time` | `(s: str) -> tuple[int, int] \| None` | 'HH:MM' → (h, m)；非法 None |
| `next_run_at` | `(auto: dict, now: datetime) -> datetime \| None` | daily：今日 HH:MM（已过则明日）；interval：`last_run_at + interval_minutes`（从未运行 → 返回 now 即已到期） |
| `is_due` | `(auto: dict, now: datetime) -> bool` | enabled 且（从未运行 或 now ≥ next_run_at）；**错过窗口不补偿**（错过的 daily 到下一个窗口执行，防重启风暴） |
| `run_one` | `(cfg, auto: dict, now: datetime) -> dict` | **完整执行**：建 running run 行 → `build_graph(cfg, user={"id": creator_id, "username": f"auto:{name}", "role": "admin"}, agent=行)` → `invoke({"question"}, thread_id=f"auto-{id}-{ts}")` → 会话标题改 `⏰ {name} {MM-DD HH:MM}` → finish run（done：route/answer 前 120 字/duration）→ `set_automation_run_state` → 给 creator 发通知（完成/失败）；agent 不存在 / 图异常 → failed run + 通知，不抛异常。**离线可跑**（OfflineChatModel） |
| `run_due` | `(cfg, now=None) -> list[dict]` | 遍历 enabled 自动化，is_due 判定后逐个 run_one；now 参数注入时钟（测试友好） |
| `start_scheduler` | `(cfg) -> threading.Thread` | daemon 线程循环 `run_due` → sleep `automation_check_seconds`（默认 60s）；FastAPI lifespan 启动（离线 / `automations_enabled=False` 不启动）；**单 worker 部署口径**（多 worker 会重复调度） |

**4）API 新端点（三个新路由模块，app.py 注册）**

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `GET /api/automations` | `(user=require_admin)` | 列表（含 runs 计数与最近运行状态） |
| `POST /api/automations` | `(body, user=require_admin)` | 校验：name/question 非空、agent_id 存在、daily 需合法 HH:MM、interval 需 5–1440 整数；违者 400 |
| `PATCH /api/automations/{id}` | 部分字段同 POST | 404 / 400 同口径 |
| `DELETE /api/automations/{id}` | `(user=require_admin)` | 级联删运行记录 |
| `POST /api/automations/{id}/run` | `(user=require_admin)` | **立即执行**（同步复用 run_one；回答生成需数秒，前端 loading 态） |
| `GET /api/automations/{id}/runs` | `(user=require_admin)` | 运行历史（最近 50） |
| `GET /api/notifications` | `(user=get_current_user)` | `{unread, items}`（本人） |
| `POST /api/notifications/{id}/read` | 归属校验 | 非本人/不存在 404 |
| `POST /api/notifications/read-all` | — | 全部置读 |
| `GET /api/favorites` | `(user=get_current_user)` | 本人会话收藏（JOIN 会话信息） |
| `POST /api/favorites` | `(body {target_type: 'session', target_id}, user=get_current_user)` | 会话存在且本人可见（employee 仅本人会话，否则 404 不泄露存在性）；重复收藏幂等 |
| `DELETE /api/favorites/{id}` | 归属校验 | 404 / `{deleted: true}` |

**5）chat.py 追问推荐（对齐 WeKnora message_suggestion_sets，v1.12 精简为 SSE 瞬时事件）**

| 函数 / 事件 | 签名 / 位置 | 逻辑 |
|---|---|---|
| `_suggest_followups` | `(chat_model, question, answer) -> list[str] \| None` | 提示词：基于刚完成的问答生成 3 个用户可能追问的问题（自包含、≤30 字、一行一个）；解析清洗同 `_auto_title`；失败 None |
| `event: suggest` | event_stream 终态后（meta 之后） | 触发条件：非离线 + chat_model 可用 + route ∈ (kb/casual/web/tools/direct)（拒答/兜底无追问价值）；`data: {questions: [...]}`；**瞬时事件不落库**（WeKnora 的持久化 suggestion sets 记为后续增强） |
| 前端 | `chat.ts` 第 9 参 `onSuggest` + ChatView | 最后一条 AI 消息下渲染追问 chips，点击即发送该问题 |

**6）前端**

| 文件 | 改动 |
|---|---|
| `layouts/MainLayout.vue` | 铃铛 → **通知下拉面板**（未读角标 30s 轮询 + 列表 + 单条置读 + 全部已读；type=automation 点击跳 /automations）；adminNav 新增「自动化」（zap 图标） |
| `views/AutomationsView.vue`（新页） | 自动化列表（名称/智能体/计划/最近运行/启停/操作）+ 新建编辑对话框（智能体下拉 + 计划分段：每天 HH:MM / 每 N 分钟）+ 运行历史抽屉 + 立即执行（loading） |
| `views/SessionsView.vue` | 行操作列「收藏/取消」（star 图标，收藏态填充）+ 筛选段新增「只看收藏」 |
| `components/AppIcon.vue` | 新增 `star`（lucide star 线稿） |
| `router/index.ts` | `/automations` 路由（meta.admin） |
| `api/chat.ts` | `chatStream` 第 9 参 `onSuggest?: (data: {questions?: string[]}) => void` |

**7）测试（`tests/test_weknora_v112.py` 新文件）**

| 用例 | 断言 |
|---|---|
| 调度数学 | `parse_daily_time` 非法 None；`next_run_at` daily 今日未过=今日/已过=明日、interval 从未运行=到期/间隔未到=未到期；`is_due` 禁用不判 |
| `run_one` 离线执行 | 产出会话（标题 ⏰ 前缀）+ qa_record + run=done + 通知落 creator |
| `run_one` agent 不存在 | run=failed + 通知，不抛异常 |
| `run_due` | 仅 enabled 且到期者执行 |
| API automations | CRUD admin 闸（employee 403）；非法 schedule 400；run-now 离线可跑；runs 列表 |
| API notifications | 运行产生通知；本人隔离；read / read-all / 未读计数 |
| API favorites | 收藏/幂等/取消；employee 收藏他人会话 404；list JOIN 与孤儿清理 |
| 建议 | `_suggest_followups` 清洗与异常 None；离线 SSE 无 suggest 事件（回归护栏） |
| 回归 | 全量 pytest + `npm run build` |

**8）实测与回归**：pytest **204/204**（192 基线 + 12 新增）+ `npm run build` 通过；在线 E2E 五步全过——创建自动化（深度推理智能体 + 30 分钟间隔，非法 daily_time 400）→ **立即执行 15.5s 真实完成**（route=web，运行历史含会话 `auto-1-20261025204749` 与摘要「知识库目前收录240篇文章，覆盖Java、Go、Redis、Kafka、微服务架构…」）→ 通知 unread=1「自动化「E2E巡检」执行完成」+ 单条置读 → 收藏会话「⏰ E2E巡检 10-25 20:47」（1 轮）→ **追问推荐质量实证**：「公司年假有几天？」回答后 suggest 事件产出 3 个自包含追问（累计工作年限如何证明 / 高于法定标准的年假天数在哪里查看 / 新入职员工当年年假怎么折算）。实现期注意：Pydantic `Field(ge=5)` 范围违约返回 **422**（业务校验才是 400），测试双断言。

#### v1.13.0 全量对齐 WeKnora：MCP 服务注册中心 + 联网搜索提供商（集成中心一期）（2026-10-25）

> **背景**：用户指示**放弃毕业设计口径限制，全量对齐 WeKnora 桌面版**（对照 REA 取证的 ~120 端点 / integrations 页 / mcp-services + mcp-endpoints 体系），并点名缺口「插件、MCP 服务」。本批为集成中心一期：
> **① MCP 服务注册中心**——从「智能体内联 JSON 手填」升级为**全局注册表 + 真实连接测试 + 工具发现**（对齐 WeKnora `/mcp-services` + 迁移 v22/v34/v43 的 endpoints/metadata/tool risk 精神；OAuth 托管端点记入 v1.14）；
> **② 联网搜索提供商管理**——对齐 WeKnora `/web-search-providers`（types + test）：搜索从「写死 Tavily 环境变量」升级为提供商注册表（多提供商 + 连通性测试 + 默认行），`web_search` 工具走 DB 优先级链。
> 数据源集成（Notion/飞书/ima）、IM 渠道、沙箱、OIDC、多租户见 roadmap v1.14+ 批次。

**1）数据模型（`db.py` 两新表，IF NOT EXISTS 幂等）**

| 表 | 字段要点 |
|---|---|
| `mcp_service` | `id, name(UNIQUE), description, transport ∈ stdio/sse/streamable_http/http, command(stdio), args(JSON数组), url(远程), env_vars(JSON对象), enabled, last_status(ok/failed/unchecked), last_error, tool_names(JSON数组), checked_at, creator_id, created_at` |
| `search_provider` | `id, name, provider ∈ tavily/serpapi/bing, api_key, base_url, enabled, is_default, last_status, last_error, checked_at, creator_id, created_at`（is_default 全局唯一） |

**2）db.py 新增函数（§1.8 增量）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `list_mcp_services` / `get_mcp_service` / `get_mcp_service_by_name` | 常规 CRUD 读 | enabled 过滤变体 `list_mcp_services(enabled_only=True)` 供智能体编辑 |
| `create_mcp_service` | `(db_path, name, description, transport, command, args, url, env_vars, creator_id) -> dict` | API 层校验语义 |
| `update_mcp_service` | `(db_path, service_id, config: dict) -> bool` | 白名单键（name/description/transport/command/args/url/env_vars/enabled） |
| `delete_mcp_service` | `(db_path, service_id) -> int` | 删除行（智能体引用校验在 API 层：被引用时 400 提示先解绑） |
| `set_mcp_service_check` | `(db_path, service_id, status, error, tool_names: list[str]) -> None` | 连接测试结果落库 |
| `list_search_providers` / `get_search_provider` | 常规读 | `get_default_search_provider(db_path)` 取 enabled 默认行 |
| `create_search_provider` / `update_search_provider` | 同 MCP 模式 | `set_default_search_provider(db_path, provider_id)` 事务内清其他 is_default |
| `delete_search_provider` / `set_search_provider_check` | 同上 | — |

**3）agent/tools.py 改造**

| 函数 | 签名 / 位置 | 逻辑 |
|---|---|---|
| `expand_mcp_services` | `(db_path, servers: list[dict]) -> list[dict]` | **注册表展开**：含 `service_id` 的项 → 读 `mcp_service` 行（不存在或 enabled=0 → 丢弃并 WARN）展开为内联形态；无 service_id 的旧内联项原样保留（向后兼容 v1.8.2 配置）；`graph.py:362` 调 `load_mcp_servers` 前先展开 |
| `web_search`（改） | 签名不变 | **提供商优先级链**：`resolve_search_key()` = DB 默认行（enabled + api_key 非空）→ `.env` TAVILY_API_KEY 兜底；base_url 取行值（默认 api.tavily.com）；DB 行存在但无可用 key → 可读提示。api_key 不进日志 |

**4）API 新模块（app.py 注册）**

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `GET /api/mcp-services` | `(user=require_admin)` | 列表（env_vars **脱敏**为 `{key: "***"}` 形态；含 tool_names/status） |
| `POST /api/mcp-services` | 校验：name 非空唯一、transport 语义（stdio 需 command；远程需 url）、args/env_vars 合法 JSON | 违者 400 |
| `PATCH /api/mcp-services/{id}` / `DELETE` | DELETE 被智能体引用 → **400**（提示先解绑；扫描所有 agent 的 mcp_servers service_id） | — |
| `POST /api/mcp-services/{id}/check` | **真实连接测试**：MultiServerMCPClient 按配置连接 → 列工具 → `set_mcp_service_check(ok, None, tool_names)` → 返回 `{status, tools: [{name, description}]}`；异常 → failed + last_error 落库返回 `{status, error}` |
| `GET /api/mcp-services/{id}/tools` | 最近一次 check 的工具清单（不重连；未 check 过 409） |
| `GET/POST/PATCH/DELETE /api/search-providers` | 同 CRUD 模式（api_key 永不回显，只回 `key_configured` 布尔；is_default 唯一由 set_default 保证） |
| `POST /api/search-providers/{id}/test` | **真实连通性测试**：按该行 api_key/base_url 调 Tavily 一次 `query="ping", max_results=1` → ok/failed 落库返回 |
| `GET /api/search-providers/types` | `[{id: tavily, name, desc}]`（执行器矩阵：tavily 已实现，serpapi/bing 预留） |

**5）智能体校验与前端**

| 层 | 改动 |
|---|---|
| `api/agents.py::_validate` | mcp_servers 项含 `service_id` 时校验存在性（400）；旧内联项维持原校验（stdio 需 command 等） |
| `views/IntegrationsView.vue`（**新页**，/integrations，admin） | 双 Tab 集成中心：**MCP 服务**（列表：名称/传输/最近状态/工具数/启停开关/连接测试（结果条展示工具清单）/编辑/删除 + 新建编辑对话框：传输分段 stdio/远程 + 命令/参数/URL/环境变量）；**联网搜索**（列表 + 新建编辑 + 测试连接 + 设为默认 + 启停） |
| `views/AgentsView.vue` MCP 区 | 改为**注册表多选**：从 `/api/mcp-services?enabled=1` 勾选服务（chips 展示），payload 提交 `[{service_id}]`；旧内联项显示「内联配置（旧）」chips 照旧提交（兼容） |
| `layouts/MainLayout.vue` | adminNav 新增「集成中心」（plug 图标） |
| `router/index.ts` | `/integrations`（meta.admin） |

**6）测试（`tests/test_weknora_v113.py` 新文件）**

| 用例 | 断言 |
|---|---|
| db 层：mcp_service/search_provider CRUD + 脱敏 + is_default 唯一 + check 状态落库 | — |
| `expand_mcp_services` | service_id 展开 / 服务禁用丢弃 / 旧内联透传 / 混合 |
| API mcp-services | CRUD admin 闸；语义校验 400；DELETE 被引用 400；`/check` 用**本地假 MCP server**（tests 起 `mcp_demo_server.py` 子进程或内联 FastMCP）真实连接返回工具清单 |
| API search-providers | CRUD + api_key 脱敏 + is_default 切换；`/test` mock/真实分支（离线 → 未配置提示） |
| 智能体校验 | service_id 不存在 400 |
| web_search 链 | DB 默认行优先（monkeypatch）；无任何 key → 可读提示 |
| 回归 | 全量 pytest + `npm run build` |

**7）实测与回归**：pytest **212/212**（204 基线 + 8 新增）+ `npm run build` 通过；在线 E2E 全过——集成中心新建「公告查询服务」（stdio 拉起 `mcp_demo_server.py`）→ **连接测试真实成功并列出 get_notice 工具**（服务端日志 ListToolsRequest）→ 智能体 MCP 区改为注册表多选并勾选 → 对话链路日志「MCP 服务工具装载：1 个（['公告查询服务']）」；联网搜索「Tavily 主账号」密钥服务端注入（页面只显示「已配置」）→ **连通性测试真实通过**。实现期修正：`McpServerBody` 缺 `service_id` 字段被 Pydantic 丢弃 → 补字段（`service_id: int | None = None`，v1.8.2 roundtrip 测试同步适配线格式）；AgentsView 旧内联编辑模板改注册表多选后残留死代码被 vue-tsc 拦截 → 清除。

#### v1.14.0 全量对齐 WeKnora：UI 复刻一期——设计令牌 + 登录页 + 对话欢迎态（2026-10-25）

> **背景**：用户要求 UI 也对齐 WeKnora。取证方式（本节即签名依据）：① **实机运行 WeKnora 桌面版**（WeKnora-lite.exe + env 启动，:8080）逐页截图（登录/知识库/对话/智能体/自动化/引导流，Evidence 为本会话浏览器截图）；② 运行时读取计算样式提取设计令牌；③ TDesign 静态令牌表（main-*.css :root）。**设计定稿口径 = WeKnora 实机观感**（用户拍板「都复刻」）。

**1）实测设计令牌（运行时 computed style，复刻基准）**

| 令牌 | WeKnora 实测值 | 本项目原值 → 新值 |
|---|---|---|
| 品牌主色 | `--td-brand-color: #07c05f` | `#10B981 → #07c05f` |
| hover / active | `#08dd6e / #06b04d` | 深浅阶映射（deep=active，dim=hover） |
| 深绿（文字/强调） | `#038626`（brand7）· `#027218`（brand8） | `brand-mid=#038626`（文字链接绿） |
| 品牌浅底 | `#e9f8ec`（brand1/light） | `brand-wash → #E9F8EC` |
| 页面底 / 容器 | `#eee / #fff` | `background #FAFAF9 → #EEEEEE` |
| 描边 | `#e7e7e7` | `border #E7E5E4 → #E7E7E7` |
| 文字主/次 | `rgba(0,0,0,.9) / .6` | `ink #1A1A1A / ink-2 #595959`（ink-3 #999） |
| 字体栈 | 系统栈（Segoe UI/PingFang/Microsoft YaHei） | 去掉 Inter 头部，对齐系统栈 |
| Element Plus 主色 | 同步绿阶 | light-3/5/7/8/9 重算 |

**2）登录页复刻（`LoginView.vue` 重写）**

| 区 | WeKnora 口径 |
|---|---|
| 全局 | 全屏**绿色渐变**背景（深绿 → 翠绿对角，叠加玻璃态几何装饰与图标浮岛） |
| 左品牌区（约 55%） | 品牌字（WeKnora 式无衬线粗标「知库」+ Lite 角标）→ 大标题「大模型驱动的企业知识库智能问答系统」→ 副标 → 四枚半透明特性徽章（RAG 增强生成 / ReAct 智能体 / 知识库图谱 / 混合检索）→ 白底特性轮播卡（Agentic RAG 流程图 / 知识库 / 检索三张轮播 + 指示点） |
| 右登录卡（约 45%） | 白卡大圆角：标题「登录」+ 描述 + 首次使用提示条（浅绿）+ 邮箱/密码（必填星号）+ 全宽绿色大按钮 + 分隔线「首次使用？」+ 描边「创建账户」按钮 + 底部 ✓ 三行特性列表 |
| 交互 | 登录/注册 Tab 语义保留（WeKnora 为两个按钮态切换）；逻辑/接口零改动（auth API 原样） |

**3）对话欢迎态对齐（`ChatView.vue` 样式层）**

居中大标题（28px/700）「Hi，我是知库，让你的知识触手可及」→ 下方悬浮输入卡（大圆角 12px、柔和投影、高 ~110px）：textarea 无边框 + 底部行（智能体选择 / 附件 / @ / 右侧模型选择 + **圆形绿色发送钮 36px**）；推荐问题 chips 移至输入卡下方居中。问答 thread 态样式不动（改动面收敛在欢迎态）。

**4）应用壳微调（`MainLayout.vue`）**

品牌行对齐 WeKnora：品牌字 700 字重 + 上标「Lite」角标；侧栏选中态浅绿底（wash）+ 品牌绿文字（已接近，微调）；主区页面底色 #EEE（令牌生效自动带出）。

**5）实测与回归**：`npm run build` 通过 + pytest **212/212**（纯前端样式改动，后端零变更）；浏览器截图对比——登录页复刻后与 WeKnora 实机**同构**（绿渐变背景 / 左品牌区含特性徽章与 Agentic RAG 白色轮播卡 / 右白色圆角卡含必填星号·浅绿提示条·全宽绿钮·「首次使用?」分隔·创建账户描边钮·✓ 特性列表）；对话欢迎态对齐（居中 30px/700 标题 + 悬浮 12px 圆角大输入卡 + **36px 圆形绿发送钮** + chips 居中）；全站令牌生效（品牌绿 #07c05f / 页面底 #EEE / 描边 #E7E7E7 / 系统字体栈）。分批后续：UI 二期（知识库卡片墙 / 智能体卡片 / 管理页表格 / 引导流 Onboarding WeKnora 化）。

#### v1.15.0 全量对齐 WeKnora：UI 复刻二期——知识库页 / 智能体页 / Onboarding 引导流（2026-10-25）

> **蓝本**（实机截图，§30.1 方法论沿用）：WeKnora 知识库页（大标题行 + 搜索/排序/新建绿钮 + 居中空态）、智能体页（「内置 4」过滤 + 卡片网格含能力图标行 + 开始对话）、新建知识库多区配置对话框（类型/索引策略/分块/图谱——**能力面记 v1.16，本批复刻视觉层**）、Onboarding 引导流（spotlight 遮罩 + 白卡 + 下一步/跳过）。

**1）知识库页 WeKnora 化（`KbOverviewView.vue` 重构）**

| 区 | WeKnora 口径 |
|---|---|
| 页头 | 左：图标 + 「知识库」22px/700 + 描述「管理和组织您的知识库…」；右：搜索框（过滤文档名）+ 排序下拉（最近更新/名称/块数，真实生效）+ 绿色主按钮「上传文档」（admin，触发既有上传流；employee 显示「去提问」） |
| 卡片网格 | 文档卡 → WeKnora KB 卡风格网格（`repeat(auto-fill, minmax(240px, 1fr))`）：白卡 + 文件类型图标块 + 名称 + 首节描述两行截断 + 底部 meta 行（N 块 · M 节）+ hover 上浮 |
| 空态 | 居中：圆底图标 + 「暂无文档」+ 描述 + 绿色 CTA（admin=去上传 / employee=去提问） |
| 保留 | 数据带（文档/切块/内容节/溯源）与使用指引侧栏不动（信息价值保留，仅视觉随令牌） |

**2）智能体页 WeKnora 化（`AgentsView.vue` 列表区重构）**

| 区 | WeKnora 口径 |
|---|---|
| 页头 | 「智能体」大标题 + 描述「配置和管理您的智能体…」+ 右侧搜索框 + 「新建智能体」绿钮 |
| 过滤段 | 「内置 N ▾ / 全部」分段（内置/自定义过滤，真实生效） |
| 卡片网格 | 三列网格：图标 + 名称 + 类型标签（内置）+ 两行描述 + **底部能力图标行**（联网 globe / 工具 wrench / 知识库 library / 附件 paperclip，按配置真实点亮）+ 「开始对话」按钮 |
| 空态 | 搜索无结果空态 |

**3）Onboarding 引导流（新组件 `components/OnboardingGuide.vue`）**

| 维度 | 规格 |
|---|---|
| 触发 | 登录后 MainLayout 挂载时，`localStorage.zhiku_onboarding_done` 缺失即显示（完成后写 v1 标记） |
| 步骤 | 4 步：①欢迎使用（总览）②知识库（上传与管理入口）③对话提问（@ 限定 / 附件 / 引用）④管理配置（智能体 / 集成中心 / 自动化）——每步 spotlight 高亮对应导航区（简化为居中卡 + 步骤点，不做 DOM 挖洞遮罩——WeKnora 的 backdrop hit 实现复杂度高，视觉口径一致即可） |
| 交互 | 上一步/下一步/跳过（跳过即写标记）；进度点 `i/n` |
| 样式 | 白卡大圆角 + 绿色主按钮 + 灰描边跳过，WeKnora 口径 |

**4）实测与回归**：`npm run build` 通过 + pytest **212/212**（纯前端）；浏览器截图对比——知识库页与 WeKnora 实机同构（大标题行/搜索/排序/上传绿钮 + 文档卡片网格 + WeKnora 式空态）；智能体页同构（「全部 4 / 内置 4 / 自定义 0」过滤段 + 三列卡片网格含能力 chips 与开始对话↗）；**Onboarding 引导流上线**（4 步白卡 + 进度点 + 跳过/上下步，localStorage 标记，实测「欢迎使用知库 1/4」弹出与走完消失）。KB 类型（文档/问答 radio）与多区配置对话框 = v1.16 能力面批次。

#### v1.16.0 全量对齐 WeKnora：知识库语义搜索（knowledge-search）（2026-10-25）

> **缺口**：WeKnora 有独立「知识库搜索」路由（`knowledge-search`，对知识库内容做语义检索而非问答），本项目此前只有问答链路检索与问答记录搜索（v1.10），无知识内容直达搜索。本批补齐：后端语义搜索端点 + 前端独立搜索页（主侧栏入口）。KB 类型/多区配置对话框等能力面顺延 v1.17。

**1）后端（新模块 `src/api/knowledge.py`，挂 `/api/knowledge`）**

| 接口 | 签名 | 逻辑 |
|---|---|---|
| `POST /api/knowledge/search` | `(body {query, top_k?=10}, user=get_current_user)` | query 非空 400；`search_with_score(query, collection, min(top_k,20), visible)`——visible 走 `auth.visible_sources`（admin None / employee 授权列表，FR-029 口径）；distance → `distance_to_similarity` 换算相似度；返回 `[{source, name, chunk_index, section, content(全文), similarity(0~1 四舍五入 4 位)}]` 按 similarity 降序 |
| `GET /api/knowledge/search/hint` | `(user=get_current_user)` | `{doc_count}`（提示语用；空库前端展示引导） |

**2）前端（新页 `views/KnowledgeSearchView.vue`，路由 `/knowledge-search`，主导航入口）**

| 区 | 规格 |
|---|---|
| 页头 | 「知识搜索」大标题 + 描述「语义检索知识库内容，直达切片原文」 |
| 搜索 | 居中大搜索框（回车/按钮触发，空词不请求）+ top_k 展示 |
| 结果卡 | 来源名 + 节标题 + **相似度徽章**（百分比，≥0.8 绿 / ≥0.5 橙 / 其余灰）+ 内容全文（pre-wrap，max-height 折叠）+ chunk_index（可跳转切片：admin 跳 /admin/docs 切片抽屉口径提示） |
| 空态/引导 | 空库 / 无结果显示引导（admin 去上传 / employee 提示授权） |
| 导航 | MainLayout 主导航「知识库」下新增「知识搜索」（search 图标） |

**3）测试（`tests/test_weknora_v116.py`）**

| 用例 | 断言 |
|---|---|
| API search | 离线建库后语义命中（假 embedding 词频）；similarity ∈ [0,1]；chunk_index/section 随行 |
| 可见性 | employee 未授权 → 结果空（不泄露存在性）；授权后命中 |
| 校验 | 空 query 400；未授权 401；top_k 钳制 20 |

**4）实测与回归**：pytest **215/215**（212 基线 + 3 新增）+ `npm run build` 通过；浏览器 E2E——搜索「大模型幻觉」真实命中 10 个切片（bge-m3 在线嵌入），结果卡含来源名/节标题/**相似度徽章**（58.3% 橙 / 48.4% 橙分档着色）/全文折叠展开。**实现期修正**：chromadb 首次并发建 PersistentClient 偶发瞬时 `KeyError`（缓存竞争，同路径二次创建即成功）→ search 入口加重试一次。

#### v1.17.0 全量对齐 WeKnora：多知识库注册表 + KB 类型（2026-10-25）

> **架构决策**：WeKnora 的核心模型是**多知识库**（每库独立向量存储 / 类型 / 分块配置）。本项目此前为单 collection + 空间授权视图（v1.9 口径：空间不动检索内核）。本批引入 **KB 注册表**：每库独立 Chroma collection + 类型（document/faq）+ 分块参数；检索侧做**多库融合**（向量逐库检索按相似度归并 + BM25 语料跨库拼接，重排/阈值内核零改动）；空间授权（doc_visibility 按 source）跨库通用不受影响。

**1）数据模型（`db.py`）**

```sql
CREATE TABLE IF NOT EXISTS knowledge_base (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    description     TEXT    NOT NULL DEFAULT '',
    kb_type         TEXT    NOT NULL DEFAULT 'document' CHECK(kb_type IN ('document','faq')),
    collection_name TEXT    NOT NULL UNIQUE,
    chunk_size      INTEGER NOT NULL DEFAULT 600,
    chunk_overlap   INTEGER NOT NULL DEFAULT 100,
    enabled         INTEGER NOT NULL DEFAULT 1,
    creator_id      INTEGER REFERENCES user(id),
    created_at      TEXT    NOT NULL
);
-- doc_meta 幂等加列：kb_id INTEGER DEFAULT 1（存量文档归属默认库）
```

默认种子（init_db 幂等）：`默认知识库`（collection=kb_collection，type=document）——存量数据零迁移。

**2）db.py 新增函数**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `list_kbs` / `get_kb` / `get_kb_by_collection` | 常规读 | `list_kbs(enabled_only=True)` |
| `create_kb` | `(db_path, name, description, kb_type, collection_name, chunk_size, chunk_overlap, creator_id) -> dict` | collection_name 唯一 |
| `update_kb` / `delete_kb` | 白名单更新 / 删除（**有文档 → 400 在 API 层**） | — |
| `set_doc_kb` | `(db_path, source, kb_id) -> bool` | doc_meta.kb_id 回填 |
| `count_kb_docs` | `(db_path, kb_id) -> int` | 删除闸 |

**3）检索内核（`retrieval/hybrid.py` 多库融合，重排/阈值零改动）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `vector_search_multi` | `(query, collections: list, k, visible) -> list[Document]` | 逐库 `search_with_score` → distance→similarity → **跨库归并取前 k**（同名 content 去重保最优） |
| `build_hybrid_ctx_multi` | `(collections, cfg) -> (corpus拼接, None)` | 语料跨库拼接（BM25 通道一次构建）；非 hybrid/离线返回 (None, None) |
| `hybrid_retrieve`（改） | 新增可选 `collections: list \| None` | 传入时向量通道走 `vector_search_multi`；未传行为不变（单库兼容） |

**4）链路接线**

| 层 | 改动 |
|---|---|
| `graph.build_graph` | 新参 `kb_ids: list[int] \| None`（None=全部启用库）→ 读注册表 → collections 列表 → `hybrid_retrieve(..., collections=…)`；config.collection_name 作为兜底单库 |
| `api/chat.py` | `ChatBody.kb_ids: list[int] \| None` 透传 build_graph（@ mention / bindings / 可见性仍按 source 跨库生效） |
| `api/docs.py` | upload/reindex 表单加 `kb_id`（缺省=默认库）→ `_split_and_add` 用该库 collection_name + chunk 参数；`_sync_chunks` 不变（chunk 表按 source 全局唯一） |
| `api/knowledge.py::search` | 支持多库：逐库检索归并（复用 vector_search_multi）+ 可选 kb_id 过滤 |
| 校验 | kb_id 不存在/停用 → 400；collection_name 冲突 400 |

**5）前端**

| 文件 | 改动 |
|---|---|
| `views/KbOverviewView.vue` | 顶部新增 **KB 卡片行**（名称/类型徽标 文档·FAQ/描述/分块参数/启停）+ 「新建知识库」对话框（类型 radio 文档/问答 + 分块参数，对齐 WeKnora 基本信息/分块设置）+ 文档区 KB 下拉过滤 |
| `views/ChatView.vue` | @ 弹层顶部新增 **KB 多选 chips**（勾选 → ChatBody.kb_ids；全不选 = 全部启用库） |
| `views/KnowledgeSearchView.vue` | KB 下拉过滤（可选） |

**6）测试（`tests/test_weknora_v117.py`）**

| 用例 | 断言 |
|---|---|
| db：KB CRUD / 默认种子幂等 / collection 唯一 / 删除闸 | — |
| 多库融合（离线） | 两个临时库各存不同文档 → vector_search_multi 跨库归并；hybrid_retrieve_multi 命中两库内容 |
| API | KB CRUD admin 闸 / collection 冲突 400 / 有文档拒删 400；upload 带 kb_id → 文档落对应库（doc_meta.kb_id 断言）+ list 过滤；chat kb_ids 生效（离线图） |
| 回归 | 全量 pytest + `npm run build` |

**7）实测与回归**：pytest **219/219**（215 基线 + 4 新增）+ `npm run build` 通过；在线 E2E 五步全过——浏览器新建「FAQ 常见问题库」（faq/400/50）✅ → 上传 faq.md 到该库（2 chunks per-KB 分块）✅ → `/docs?kb_id` 归属断言 ✅ → 跨库知识搜索两查命中 ✅ → **chat kb_ids 限定 FAQ 库真实生效**（route=kb，答案「满1年5天、满10年10天、满20年15天 [1]」正是 FAQ 内容）✅。**实现期修正三处**：① FastAPI 标量参数不从 multipart 表单绑定——upload 的 kb_id 必须 `Form(default=0)`（实测 POST data 被静默丢弃，doc_meta.kb_id 落 1）；② /docs 列表只扫默认 collection——多库文档不可见 → `_list_sources_all` 跨库聚合（detail/delete/spaces 同步，delete 按归属库删向量）；③ build_graph 的 `list_kbs` 在 init_db 之前调用（老测试临时库未先建表 → no such table）→ 注册表读取前幂等 init_db。

#### v1.18.0 全量对齐 WeKnora：FAQ 直答 + 对话 KB 选择收尾（2026-10-25）

> **补 v1.17 遗留两件**：① FAQ 类型库差异化行为（对齐 WeKnora `faq_priority_enabled / faq_direct_answer_threshold: 0.9 / faq_score_boost: 1.2`）② 对话页 @ 弹层 KB 多选（chat `kb_ids` 后端 v1.17 已通，前端选择器收尾）。

**1）配置（config.py 新增三字段）**

| 字段 | 默认 | 说明 |
|---|---|---|
| `faq_priority_enabled` | True | FAQ 优先（分数加权 + 直答）总开关 |
| `faq_direct_answer_threshold` | 0.9 | FAQ 直答阈值：FAQ 块加权分 ≥ 此值 → 直接 kb 作答（不走拒答判定） |
| `faq_score_boost` | 1.2 | FAQ 块分数加权（cosine 口径 ×1.2 封顶 1.0；rerank 口径不变——Cross-Encoder 分已足够可判） |

**2）graph.classify_node FAQ 优先（检索内核仍零改动——加权在节点层）**

| 步骤 | 逻辑 |
|---|---|
| 建表 | build_graph 时读注册表 + doc_meta 得 `faq_sources: set[str]`（faq 库的全部 source；空集零开销） |
| 加权 | classify_node 检索后：cosine 口径时 FAQ 块分数 `min(score × boost, 1.0)` 并按新分重排 context |
| 直答 | 加权后最高分来自 FAQ 块且 ≥ `faq_direct_answer_threshold` → **直接 route kb**（跳过拒答阈值判定）；否则走原阈值流程（加权分参与判定——FAQ 块天然更易过线，对齐 WeKnora faq_priority 语义） |

**3）对话 @ 弹层 KB 多选（ChatView）**

| 区 | 规格 |
|---|---|
| 弹层 | 文档列表上方新增「按知识库」chips 区（启用库列表，多选高亮；全不选 = 全部） |
| 发送 | `ChatExtras.kb_ids`（chat.ts 接口 + streamQuestion 快照）；chips 区展示「已限定 N 库」徽标（发送不清空——库选择比文档限定更持久；再次打开可调） |
| 数据源 | `GET /api/kbs`（403 时隐藏该区——employee 不参与库管理） |

**4）测试（`tests/test_weknora_v118.py`）**

| 用例 | 断言 |
|---|---|
| FAQ 加权纯函数 | cosine 加权封顶 1.0；非 FAQ 块不动 |
| FAQ 直答（离线） | 低阈值配置下 FAQ 库命中 → route=kb（拒答阈值调高也不拒——直答优先） |
| 非 FAQ 不加成 | 默认库低分仍按原阈值拒答/兜底 |
| chat API kb_ids + FAQ（离线图级） | kb_ids 限 FAQ 库且命中 |

**5）实测与回归**：pytest **223/223**（219 基线 + 4 新增）+ `npm run build` 通过；E2E——@ 弹层 KB chips 勾选「FAQ 常见问题库」✅ → 提问「年假天数如何计算？」→ 服务端日志**「FAQ 直答（加权分 0.9984 ≥ 0.90）→ kb」**（在线 bge-m3 命中 0.832 × boost 1.2 → 直答路径真实触发）✅；离线测试覆盖低阈值直答 / 非 FAQ 不加成 / kb_ids 限库上下文断言。**实现期修正**：loadKbOptions 初始 patch 落在 onInputKey（@ 键分支）而非 toggleMentionPop（点击主路径）——chips 不渲染；移正后两路径都挂载。

#### v1.18.1 全量对齐 WeKnora：对话细节四件（REA 对照审计）（2026-10-26）

> **取证**：REA 聚焦分析 WeKnora 交互 chunk（`AgentStreamDisplay`/全量关键词扫描，Evidence `detail-chunks.evidence.json`）。对照差距四件（我方全部缺失）：① **敏感信息掩码**（AgentStreamDisplay 内置 密钥/密码/口令/令牌/凭证/凭据 模式——流式回答中的 API Key 等打码展示）② **逐条消息分叉**（「从这条回答继续分叉」——消息级 fork，复用会话 fork API 的 turns 参数）③ **消息复制 + 👍/👎 反馈**（main chunk 点赞/踩；我方复制按钮也缺）④ **工具调用阶段展示**（tools 路由的 stage 指示第三步显示「调用工具」而非「生成回答」）。

**1）敏感掩码（前端 `utils/secrets.ts` 新模块）**

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `maskSecrets` | `(text: string) -> { text: string; masked: number }` | 模式集：`sk-/tvly-/ghp-` 等前缀长令牌、`(api[_-]?key|token|secret|password|密钥|令牌|密码)\s*[:：=]\s*["']?([\S]{8,})`、`Bearer xxx`、32+ 位连续十六进制/base62 串；保留前 4 后 2 以`…`连接；计数返回 |
| 接入 | `ChatView.renderAnswer` 统一走（流式增量与终态同源）；masked>0 时消息底部标注「已隐藏 N 处敏感信息」 | 展示层掩码（存储/审计保留原文，对齐 WeKnora display 层语义） |

**2）逐条消息分叉（ChatView）**：每条 AI 消息 hover 操作条加「从这里分叉」→ `POST /api/sessions/{threadId}/fork {turns: 该消息轮序}` → 成功后 `localStorage.zhiku_thread=新id` 跳 `/` 续聊（复用 v1.10 fork API，turns = floor(消息索引/2)+1）。

**3）复制 + 反馈**：复制按钮（`navigator.clipboard.writeText(m.content)`，成功 toast）；👍/👎 调新端点落库：

| 项 | 规格 |
|---|---|
| db | `qa_record` 幂等加列 `feedback INTEGER`（1 有用 / -1 无效 / NULL 未评） |
| API | `POST /api/sessions/{id}/feedback {question, value}`——按 (session_id, question) 定位记录（final 事件不含 qa_record id；问题文本在多轮内天然唯一），归属校验同 history；value ∈ {1,-1,0}（0=取消） |
| 前端 | 消息操作条 👍/👎 切换态（已评高亮，再点取消） |

**4）工具阶段展示**：后端 `_NODE_STAGES.tools_node: ("tools", None)`（不再映射到 generate）；前端第三步标签动态——收到 `stage: tools` 事件即「调用工具」（SSE 事件驱动，无需预知路由）。

**5）测试（`tests/test_weknora_v118b.py`）**：maskSecrets 纯函数（前缀令牌/键值对/Bearer/长哈希各形态+保留前后缀）/ feedback API（落库/取消/越权 404/归属）/ SSE tools 路由含 `stage: tools` 事件（离线「现在几点」）。

**6）实测与回归**：pytest **228/228**（223 基线 + 5 新增）+ `npm run build` 通过；E2E——**敏感掩码实测生效**（回答中 `sk-AbCdEf1234567890GhIjKl` 渲染为 `sk-AbCd…Kl`）✅；消息操作条五按钮上线（复制/👍/👎/从这里分叉/重新生成）✅；feedback 落库/取消/越权 404 全过 ✅；tools 路由 SSE `stage: tools done` 事件直连验证（意图日志「→ 工具调用」）+ 前端桥接（tools done 同步闭合 generate，第三步切「调用工具」；web 路由正确保持「生成回答」）✅。**实现期修正**：① classify 预发 generate running 而 tools_node 以 tools done 收尾——前端 onStage 收 tools 时同步置 generate=done（状态机闭合）；② 前端构建产物 immutable——验证前必须 rebuild 重启。

#### v1.18.2 全量对齐 WeKnora：引用 UI 复刻（REA 提取语义）（2026-10-26）

> **触发**：用户实测反馈「引用太丑」。REA 提取 WeKnora 对话 chunk（embed-HfYKuw8m.js）引用域文案与结构：`引用了 {count} 个相关资料` 汇总行 / `参考来源` 分组 / `片段 {index}` / **`展开原文`·`收起原文`** 折叠 / `{count} 个片段` 计数 / `找到 {chunks} 个匹配片段，来自 {docs} 个文档`。

**1）重设计（`ChatView.vue` 引用区整体重写，纯前端）**

| 层 | 旧 | 新（WeKnora 式） |
|---|---|---|
| 收纳 | 平铺全部来源卡（默认全展开，长回答下喧宾夺主） | **汇总行「引用了 N 个相关资料」默认收起**，点击展开（箭头旋转指示） |
| 来源卡 | 文件名 + 节标题 chips（无原文） | **文档卡**：绿色图标块 + 文件名 + 「N 个片段」计数 + 附件徽标；点击展开**片段列表** |
| 片段 | 无 | 每片段：编号徽标（可点弹切片浮层，原有）+ 节标题 + **原文预览（3 行渐隐折叠）+「展开原文/收起原文」**（WeKnora 原文案） |
| 数据 | — | 展开时**按需拉取** `GET /api/docs/chunk`（`fetchChunkText`，mi:no 缓存；旧索引/附件降级可读提示） |
| 状态 | showCites 全局偏好（localStorage） | 逐消息 `openRefs` / 文档卡 `openRefDocs` / 片段 `openChunkText` 三级；历史加载重置防串号 |

**2）可访问性顺手修复**：发送按钮（欢迎态 pw-send / thread 态 pgt-send）补 `aria-label="发送"`（此前图标钮无障碍名为空）。

**3）测试**：纯前端视觉层（pytest 228/228 不变）+ build + E2E 交互链（evaluate 驱动）。

**4）E2E 实测**：问「什么是大模型幻觉？」→ kb 命中 0.9997 → 汇总行「引用了 4 个相关资料」✅ → 展开见「参考来源」+ 1 张文档卡（4 个片段）✅ → 片段原文预览折叠（3/4 渐隐）+ 「展开原文→收起原文」切换 ✅。**IAB 实测坑**：Playwright click 对该页 actionability 反复超时（fill 正常）——E2E 改用 `evaluate` 页面内 `el.click()` 驱动（Vue handler 可靠触发）。

#### v1.18.3 全量对齐 WeKnora：会话管理收尾 + 引用细节两件（2026-10-26）

> **① 会话管理 Web 入口**（自 v1.9.8 起的长期遗留：`db.rename_session / set_session_pinned / delete_session` v0.6.0 就有但无 API 无前端）。**② 引用细节**（WeKnora embed chunk 原文案：`找到 {chunks} 个匹配片段，来自 {docs} 个文档` 检索过程行 + 片段相似度徽章）。

**1）会话管理三 API（`api/sessions.py`，db 函数复用零新写）**

| 接口 | 逻辑 |
|---|---|
| `PATCH /api/sessions/{id}/title` | 归属闸（admin 全量 / 他人 404）+ 空标题 400 + `rename_session`（截 40 字） |
| `POST /api/sessions/{id}/pin?pinned=` | 置顶/取消（📌 标题前缀存储，列表 pinned 字段下发） |
| `DELETE /api/sessions/{id}` | 级联删 qa_record（检查点残留说明见 db.delete_session docstring） |

**2）引用 score 字段**：`citation_details(numbered, scored=None)` 新可选参——context 原始 (doc, score) 按 page_content 映射最优分；`cite_sources` 透传；SSE final.citations 与 qa_record 落库（历史回填天然带分）均携带 `score`（旧调用缺省 None 兼容）。

**3）前端**：SessionsView 操作列扩「置顶/已置顶（橙）·重命名（prompt）·删除（confirm 红字）」；引用区加 `mar-proc` 检索过程行 + 片段行 `mar-score` 徽章（≥0.8 绿 / ≥0.5 橙 / 其余灰，百分号一位小数）。

**4）测试（`tests/test_weknora_v118c.py` 4 条）**：重命名→列表断言 / 置顶置首+取消 / 删除级联 404 / 三口越权 404 + 空标题 400 / citation_details 纯函数（score 映射 + 旧调用 None）/ 离线 SSE final.citations 全带 score。

**5）实测与回归**：pytest **232/232**（228 + 4）+ build + E2E——检索过程行「找到 4 个匹配片段，来自 1 个文档」✅ + 徽章 100.0%/52.4%/0.4%/0.1% 三档 ✅ + 历史回填带分 ✅。**实现期坑**：① 前端 patch 脚本中途断言失败时**未写盘的步骤静默丢失**（检索行/徽章两步落空，E2E 发现 proc:false 才定位）——多步 patch 必须每步独立写盘或原子校验；② `groupCites` 返回类型需随 items 加 score 加宽。

### 1.10.5 v0.8.0 组件风格统一与信息层级优化

> **编号说明**：本节原拟编号 §1.10.4，但该编号已被「v1.1 前后端分离演进」占用（并行 session 同期新增），故顺延为 **§1.10.5**——**§1.10 / §1.10.2 / §1.10.3 均未改动**（只更新了 §1.10.3.6 的落地状态差异表）。
>
> **背景**：v0.7.0 把**令牌真正统一**并**重建全局布局框架**（48px 顶栏 + 240px 侧栏 + 流体内容区），但**各页面的组件形态仍然各写各的**——同一个「操作按钮」在不同页面长得不一样、辅助文案的灰度深浅不一、登录页的登录/注册用 Tab 切换不符合「一张卡一面」的直觉。
>
> **v0.8.0 做三件事**：① **登录页改单卡片 3D 翻转**（45:55 分栏 + ≥80px 安全边距）；② **后台管理全页面精修**（组件风格统一 / 信息层级 / 交互反馈 / 卡片化 / 文字可读性）；③ **新增 `auth_jwt` 模块**，把登录态**无状态化**。
>
> **本节是 v0.8.0 的签名级依据**——写代码前先读本节，再动 `src/web/`。

#### 1.10.5.1 登录页 3D 翻转的实现结构

**① DOM 层级（实测）**

```
.block-container
└── st-key-login_card                     ← st.container(key="login_card")
    └── st-key-flip_card_front            ← st.container(key=f"flip_card_{face}")  ★朝向由 key 承载
        └── stLayoutWrapper               ← ① 外层 wrapper（负责整体 rotateY）
            └── st-key-flip_front         ← st.container(key="flip_front")   正面：登录
        └── stLayoutWrapper               ← ② 内层 wrapper（与 ① 叠放）
            └── st-key-flip_back          ← st.container(key="flip_back")    背面：注册
```

> **关键事实（DOM 实测）**：**正反两面各自在一个 `stLayoutWrapper` 里**——`flip_card` 的两个子节点**都是** `stLayoutWrapper`，各自包一个 `stVerticalBlock.st-key-flip_front` / `_back`。
>
> **因此不能用「一个 `<div>` 里放正反两面」**——Streamlit 的 HTML 标签**不能包裹组件**（AGENTS.md §3.1 纪律 3），正反两面只能是 `st.container(key=...)` 渲染出的**兄弟节点**，必须**用 CSS 定位叠放**。

**② CSS 规则表**

| 规则 | 值 | 作用 |
|---|---|---|
| `.st-key-flip_card_front, .st-key-flip_card_back { perspective }` | `1200px` | 外层**透视**——3D 旋转的视觉基础 |
| `.st-key-flip_card_front, .st-key-flip_card_back { min-height }` | `620px` | **正反两面同高**（按内容更多的**背面**定高） |
| `.st-key-flip_card_* { position }` | `relative` + `flex: none` | 定位上下文（`.st-key-flip_card_*` 是 `stVerticalBlock`，Streamlit 用 flex 布局，直接写 `height` 会被 flex 拉伸规则抵消，故改用 `min-height` + `flex: none`） |
| `.st-key-flip_card_* > [data-testid="stLayoutWrapper"]` | `position: absolute; inset: 0` + `transform-style: preserve-3d` + `transition: transform .6s cubic-bezier(0.4, 0, 0.2, 1)` | 两个 wrapper **绝对定位叠放**；承载 0.6s 缓动的翻转 |
| `.st-key-flip_card_back > [data-testid="stLayoutWrapper"]` | `transform: rotateY(180deg)` | 背面态：整卡沿 **Y 轴 180°** 旋转 |
| `.st-key-flip_card_* .st-key-flip_front, .st-key-flip_card_* .st-key-flip_back` | `position: absolute; inset: 0` + `backface-visibility: hidden` + `display: flex; flex-direction: column` + `background: var(--panel)` + `border: 1px solid var(--border)` + `border-radius: var(--radius-card)` + `box-shadow: var(--shadow-2)` + `padding: 40px 36px` | 卡片本体（**正反两面各一份**）；**上下 40px / 左右 36px** 内边距；`--shadow-2` 柔和投影 |
| `.st-key-flip_card_* .st-key-flip_* *` | `backface-visibility: hidden` | 背面内容也要**背向隐藏**（子元素独立成层时父级的 backface 不生效） |
| `.st-key-flip_card_front .st-key-flip_back, ... *` | `visibility: hidden` + **`pointer-events: none`** | 正面态：**显式隐藏**背面（否则两面文字叠在一起——`backface-visibility` 只管「转过去」，不管「同角度叠放」）；**必须同时禁 `pointer-events`**——否则隐藏面的 wrapper 仍占满整卡会**拦截点击** |
| `.st-key-flip_card_back > [data-testid="stLayoutWrapper"]:has(.st-key-flip_front)` | `pointer-events: none` | 隐藏面的 **wrapper** 也要禁 `pointer-events`（用 `:has()` 选中） |
| `.st-key-flip_card_back .st-key-flip_back` | `transform: rotateY(180deg)` | 背面态：背面内容**自身再转 180°**才能把镜像文字转正（3D 卡片经典做法） |
| `.st-key-flip_card_back .st-key-flip_front, ... *` | `visibility: hidden` + `pointer-events: none` | 背面态：正面被 backface 隐藏后**再显式隐藏一次**（防透显 + 防拦截点击） |
| `.st-key-login_card` | `margin-left: 45%` + `max-width: 380px` + `padding: 80px 24px` + `min-height: 100vh` + `justify-content: center` + `align-items: center` | 右侧 55% 主区：**垂直 + 水平双居中**；**上下 ≥80px 安全边距**（解决「注册表单更长时底部角色说明 / 用户协议被视口遮挡」） |
| `.login-side` | `position: fixed` + `width: 45%` + `min-width: 360px` | 左侧 **45%** 品牌价值区 |
| `.st-key-login_card .st-key-to_register button, .st-key-login_card .st-key-to_login button` | `background: transparent` + `color: var(--green)` + `text-decoration: underline` | 底部切换入口：**文字链**形态（不是实心按钮） |

**③ 朝向机制（server 端 class 驱动）**

| 环节 | 实现 |
|---|---|
| 状态存储 | `st.session_state["login_face"]`，取值 `"front"`（默认）/ `"back"` |
| 容器 key | `st.container(key=f"flip_card_{_face}")` → 类名 `.st-key-flip_card_front` / `.st-key-flip_card_back` |
| 翻转触发 | **原生 `st.button`**：`key="to_register"`（切到背面）/ `key="to_login"`（切回正面）——HTML 按钮无法触发 Streamlit rerun，`<script>` 又不会执行，**原生 widget 是唯一可行入口** |
| 交互序列 | 点击 → 写 `st.session_state["login_face"]` → `st.rerun()` → server 端按新朝向渲染**不同 key 的容器** → CSS 命中 `.st-key-flip_card_back` 完成翻转 |

> **为什么不能用 `<script>` 直接改 class**：Streamlit 用 **`innerHTML`** 插入 markdown，而 **`innerHTML` 插入的 `<script>` 不执行**——DOM 里能看到脚本文本，但 `window.__x` 是 `undefined`（v0.8.0 实测）。**这是本轮最关键的坑**，详见 §1.10.5.4。

#### 1.10.5.2 设计系统 v3 新增类清单

| 类名 / 选择器 | 用途 | 落地情况 |
|---|---|---|
| `.seg` / `.seg-item` / `.seg-item.on` | **分段控件**（胶囊式）基础形态 | ✅ `pages/admin/logs.py` 级别筛选 |
| `.seg-item.on.seg-green` / `.seg-blue` / `.seg-orange` / `.seg-red` / `.seg-gray` | 选中段**实心色底白字**（ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红） | ✅ |
| `[class*="st-key-seg_"]` + `[class*="st-key-seg_all_on"]` / `_info_on` / `_warn_on` / `_error_on` | **server 端 class 驱动的选中态**（`st.container(key=f"seg_{name}_{'on'|'off'}")`） | ✅ |
| `.st-key-segbar` | 分段控件**外壳**（一个胶囊壳 + 若干药丸项） | ✅ |
| `.act-link` / `.act-link.danger` | **绿色文字按钮**（`.danger` 红字） | ✅ |
| `.col-actions .stButton button` / `.list-actions .stButton button` / `[class*="st-key-"][class*="act_"] .stButton button` | 原生 `st.button` **操作列覆写**为绿色文字链 | ✅ `pages/admin/docs.py`（`key=f"docact_{i}"`） |
| `[class*="_danger"] .stButton button` / `[class*="_danger"] .stDownloadButton button` | **危险红按钮通用态**（容器 key 带 `_danger` 后缀） | ✅ |
| `.t-l1` / `.t-l2` / `.t-l3` / `.t-l4` | **四级文字体系**（16/500 `--text`、14/500 `--text`、14/400 `--text2`、12/400 `--text2`；行高 24/22/20/18） | ✅ |
| `.t-link` | **可点击文字**（品牌色 + 下划线） | ✅ 登录页「忘记密码？」「《用户协议》」 |
| `.ftag` + `.ftag-md/.txt/.pdf/.docx/.doc/.web/.other` | **文件类型标签** | ✅ `pages/admin/docs.py`「类型」列 |
| `.sc-tone-green/.blue/.orange/.red/.gray` | **统计卡图标色系**（显式 tone） | ⚠️ **类已就绪，页面尚未显式传 `tone`**（走 `.sc-icon:nth-of-type(n)` 顺序兜底） |
| `.sp-flag` | **空间卡右上角「当前」角标**（绿底白字） | ✅ `pages/admin/spaces.py`（与左上 `.sp-check` 并存） |
| `[data-testid="stTextInputRootElement"]` | **输入框外壳浅色化**（原自带**黑底 `rgb(22,24,27)`**——密码框「眼睛」周围是黑块）；改用 `var(--panel)`，眼睛按钮改**内嵌透明** | ✅ |
| `[data-testid="stCheckbox"] label > div` | **自定义复选框**（品牌绿填充 + 白勾，`aria-checked="true"`） | ✅ |
| `[class*="st-key-sessitem_cur"]` / `[class*="st-key-sessitem_"]:hover` | **会话条目状态**（选中：左侧 3px 绿边 + 浅绿底；hover：浅灰底） | ✅ `nav._session_list` |
| `.tbl-th` | **表头样式**（浅灰底 `var(--panel2)` + `font-weight: 600`） | ✅ `pages/admin/docs.py` |
| `.suggest-grid` / `.suggest-item` | **引导问题卡**（2×2 网格 + 浅灰圆角卡，hover 变浅绿底） | ✅ `pages/chat.py` 空态 |
| `.st-key-flip_card_front` / `_back` / `.st-key-flip_front` / `_back` | **3D 翻转卡片** | ✅ `pages/login.py` |
| `.pg-aux` / `.stat-card .sc-label` / `.stat-card .sc-hint` / `.upload-zone .uz-sub` / `.sc-foot` / `.login-compliance` / `.cell-aux` | 辅助文案**统一收敛到 `--text2`**（**不得用 `--text3`**） | ✅（可读性回归的守护点） |
| `.login-side` / `.st-key-login_card` | 登录页 **45:55** 分栏 + **≥80px** 安全边距 | ✅ |

**附：`design.py` v0.8.0 新增 API**

| 接口 | 签名 | 说明 | 边界 |
|---|---|---|---|
| `stat_card` | `(label: str, value, unit: str = "", hint: str = "", icon: str = "", tone: str = "") -> str` | 统计概览卡 HTML（左侧图标 + 加粗数字 + 灰色说明） | **v0.8.0 末尾追加第 6 个参数 `tone`**（向后兼容，既有 5 参调用无需改）；`tone` ∈ `green`/`blue`/`orange`/`red`/`gray` → 渲染 `sc-icon sc-tone-<tone>`；**留空则由 `.sc-icon:nth-of-type(n)` 顺序兜底**（不随语义固定）；非法值落回基础绿 |
| `file_tag` | `(ext: str) -> str` | 文件类型圆角标签 HTML（`<span class="ftag ftag-xxx">EXT</span>`） | 扩展名**自动补点**、**大小写不敏感**；标签文字为**大写扩展名、最多 4 字符**；**未知类型回落 `ftag-other`**（不抛异常） |

#### 1.10.5.3 `auth_jwt` 模块签名表（v0.8.0 新增模块）

> 依赖 `pyjwt`（已进 `requirements.txt`，已装 **2.15.1**）。令牌存 `st.session_state["jwt_token"]`，每次页面运行由 `bootstrap.current_user` 无状态校验——**不落库、无服务端 session 记录**。

| 函数 | 签名 | 说明 | 边界 |
|---|---|---|---|
| `_secret` | `(secret: str \| None) -> str` | 解析签名密钥：**显式传参 > 环境变量 `JWT_SECRET` > 开发默认值** | 默认值 `DEFAULT_SECRET = "zhiku-jwt-dev-secret-0123456789abcdef"`（32 字节）；**私有函数** |
| `create_token` | `(user: dict, secret: str \| None = None) -> str` | 签发 **HS256** JWT：payload `{sub: str(user["id"]), username, role, iat, exp}` | **有效期 24 小时**（`TOKEN_TTL_HOURS = 24`）；`exp` 用 **UTC**；`user` 缺 `id`/`username`/`role` → **抛 `KeyError`** |
| `verify_token` | `(token: str, secret: str \| None = None) -> dict \| None` | 校验**签名 + 过期时间**（`options={"verify_exp": True}`）；成功还原 `{id, username, role}` | **过期 / 篡改 / 格式错误 / 密钥不符**任一异常**统一返回 `None`**（`except Exception` 兜住，**不抛异常**） |

> **`bootstrap.current_user` 双路径语义**：① **JWT 优先**——读 `session_state["jwt_token"]` → `verify_token` 还原 user；令牌无效 → **清登录态**（`pop("jwt_token")` + `pop("user")`）并返回 `None`（自动登出）；② **session 回退**——**无 `jwt_token`** 时读 `session_state["user"]` 直接返回（兼容**旧登录路径**与**单元测试直接注入 user dict**）。**回退只在「没有 JWT 令牌」时生效**——一旦存在令牌，JWT 是唯一权威。

#### 1.10.5.4 技术约束小节（v0.8.0 实战，写代码前必读）

| # | 约束 | 说明 |
|---|---|---|
| **①** | **`st.markdown` / `st.html` 里的 `<script>` 不会被浏览器执行** | Streamlit 用 **`innerHTML`** 插入 markdown，而 **`innerHTML` 插入的 `<script>` 不执行**——DOM 里**能看到**脚本文本，但 `window.__x` 是 **`undefined`**。**实测后果**：3D 翻转最初用 `<script>` 绑定点击 → **点了没反应**（且不报错，极难定位）。**正解**：① **交互入口必须是原生 `st.button`**（能触发 rerun）；② **视觉状态由 server 端 class 驱动**——`st.container(key=f"xxx_{'on' if cond else 'off'}")` 拿到 `.st-key-xxx_on` 钩子，再由 CSS 命中。**回归防护**：`tests/test_web_v080.py::test_no_script_tags`（登录页）+ `::test_chat_has_no_dead_scripts`（问答页）+ `::test_shell_has_no_dead_scripts`（`shell.py` 源码） |
| **②** | **组件不可被 HTML 包裹**（§3.1 纪律 3 的延伸） | HTML 标签**不能包裹** Streamlit 组件——标签被丢弃、内容错位。**3D 翻转因此不能用「一个 `<div>` 里放正反两面」实现**：正反两面是 `st.container(key=...)` 渲染出的**兄弟节点**，只能**用 CSS 定位叠放**（`position: absolute; inset: 0`），再各自转正 / 反转 |
| **③** | **`st.container(key=)` 与 `st.button(key=)` 共用 key 命名空间** | 二者的 `key` **落在同一个命名空间**——同一页面内 **key 不得重复**（重复会抛 `StreamlitAPIException`）。**后果**：分段控件的「容器 key」与「按钮 key」必须**错开命名**（如容器 `seg_all_on` / 按钮 `log_seg_ALL`），否则撞名 |
| **④** | **隐藏面拦截点击** | CSS 把两个元素**绝对定位叠放**时，隐藏的那个虽 `visibility: hidden`，但它的**父容器仍占满整卡**，会**拦截点击**——表现为「另一面的按钮点不动」。**解法**：隐藏面同时设 `pointer-events: none`，并用 `:has()` 选中对应 wrapper 一并禁用 |
| **⑤** | **历史遗留的 `<script>` 需逐处核实——它们可能一直失效** | 约束 ① **不是 v0.8.0 才有的现象**——**v0.6.0 / v0.7.0 期间写的 `<script>` 同样不可信**。**v0.8.0 浏览器实测发现 3 处全是死代码**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）：① `pages/chat.py` `_shortcuts()`（Ctrl+N / Ctrl+F）② `pages/chat.py` `_cite_jump()`（「查看原文」跳转）③ `shell.open_layout` 的侧边栏 `data-collapsed`（折叠）——**用户以为能用、实际点了没反应，且不报错**。**修法**：能用**原生 widget / 原生 `<a>`** 就用；**不能用的明确标注暂缓，不装成可用功能**。**回归防护**：约束 ① 的三条用例 |

> **v0.8.0 收口状态**：三处历史遗留 `<script>` **已全部处置完毕**——「查看原文」✅ 改真实 `<a href="?src=...">`（服务端 `_handle_cite_jump()` 照常读取）；侧栏折叠 ✅ 改**服务端直接输出 `<style>`** 收窄侧栏（**实测 240px → 1px**）；快捷键 ⏸️ 明确暂缓（改空实现 + 标注，待 v1.1 前端 SPA 提供）。**当前 `src/web/` 下不再有真实 `<script>` 标签**。

#### 1.10.5.5 v0.8.0 落地状态标注（规格 ↔ 实现差异）

> v0.8.0 的暂缓项清单见功能规格说明书 §7.7 与交接文档 §12.4；此处只登记**实现层面**的关键差异。

| 规格条目 | 实现口径 | 原因 |
|---|---|---|
| 登录页「**翻转后自动聚焦首个输入框**」 | ⏸️ **未实现**（用呼吸光晕替代） | Streamlit 的 `st.text_input` **没有 `autofocus` 参数**（1.66 的 protobuf `TextInput` 也没这个字段），且 `<script>` 不执行（§1.10.5.4 ①）→ **真正的自动聚焦不可实现**。**折中**：翻转后给**当前朝向的第一个输入框**加一圈**呼吸光晕**（`design.py` 的 `@keyframes flip-hint`，`animation: flip-hint 1.8s ease-in-out 0.35s 2`）作视觉引导——**聚焦态仍需用户点击获得** |
| **快捷键 Ctrl+N / Ctrl+F** | ⏸️ **明确暂缓**（空实现 + 标注） | Streamlit **无全局键盘监听 API** + `<script>` 不执行 → **不可能实现**；原实现是**死代码**（快捷键从来按不响）。**待 v1.1 前后端分离后由前端 SPA 统一提供** |
| 「**查看原文**」跳转 | ✅ **已修** | 原实现靠页面级 JS 监听 `.cite-go` 点击 → **死代码**（从来点不动）；已改为**真实 `<a href="?src=...">` 链接**（浏览器原生导航），服务端 `_handle_cite_jump()` 照常读取 |
| **侧边栏折叠** | ✅ **已修** | 原实现靠 JS 写 `data-collapsed` 属性 → **死代码**（侧栏从未真正收起）；已改为**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px** |
| 3D 翻转在「**极低宽度**」下的降级 | ⏸️ **未做** | `@media (max-width: 900px)` **只隐藏左侧品牌区**，**翻转动画仍在** |
| 统计卡「**显式 tone 色系**」 | ⚠️ **API 与类已就绪，页面未显式传参** | 当前走 `.sc-icon:nth-of-type(n)` **顺序兜底**配色（绿→蓝→橙→灰）——**色系不随语义固定** |
| 权限树「**真正树控件**」 | ⚠️ **`st.expander` 折叠近似** | Streamlit **无真正的树控件**（`st.tree` 不存在）；**层级视觉已做足**（父节点箭头 + 文件夹图标；子节点缩进 26px + 导引竖线 + 连接短线） |
| 「**完整 ARIA 标注 / 屏幕阅读器适配**」 | ⏸️ **未做** | 只做了 `:focus-visible` 键盘焦点态 |
| 消息「**复制 / 重新生成**」 | ⚠️ **按钮已渲染但无逻辑** | 消息区是自绘 HTML，HTML 按钮无法触发 rerun（§1.10.5.4 ①）；重新生成还需保留上一轮问题与检索上下文 |
| 输入框「**附件 / 图片上传**」 | ⚠️ **仍为伪元素** | `st.chat_input` 不支持附件 |
| 顶栏「**全局搜索** / **通知**」 | ⚠️ **纯装饰 / 未渲染** | 无统一检索后端；无通知中心数据源 |

### 1.11 config.py（顶层配置）

| 项 | 说明 |
|---|---|
| `load_config` | `(path, offline=False) -> Config` | JSON 配置文件（`utf-8-sig` 读取，兼容 Windows PowerShell 5.1 写入的 BOM）覆盖代码默认值 + `.env` 环境变量（python-dotenv）；密钥仅从环境变量取——JSON 中出现的密钥字段与未知字段一律忽略不生效（FR-034/035） |
| `Config` 数据类 | 集中持有 §4 参数清单全部条目 + API 密钥引用，供各模块统一 import（FR-035） |

> **参数优先级（FR-035 验收口径，v0.4.7 固化）**：**CLI 显式参数（如 `--collection`）> JSON 配置文件（`--config`）> 代码默认值**；密钥只认环境变量（JSON 与 CLI 均不可注入，FR-034）。JSON 可覆盖项 = Config 全部非密钥字段（chunk/topK/阈值/collection_name/模式开关等），未知键静默忽略。

### 1.12 main.py（CLI 入口）

| 模式 | 逻辑 |
|---|---|
| `build` | document 全链路：加载→切分→向量化→入库 |
| `chat` | agent 编排：问题→（改写）→路由→检索→生成（流式）；audit_node 自动落库（FR-014/021） |
| `sessions` | 会话历史（v0.4.4，FR-014）：默认列最近会话（标题/轮数/活跃时间）；`--thread-id` 查看单会话问答明细（含引用与拒答标记） |
| `cmd_sessions(cfg, args, user=None)` | 首次独立运行同样支持空库。在列表、明细查询前调用 `init_db(cfg.db_path_abs)` 初始化表结构。命令仅读取本地历史，启动校验允许模型密钥留空。 |
| `user` | 用户与权限管理（v0.4.6，FR-027/028/029）：`--register` 注册 / `--list-users` 列表 / `--grant`/`--revoke` 授权与收回 |
| `eval` | eval 模块：加载评测集→跑分→输出报告 |
| `experiment` | 幻觉治理对比实验（FR-041） |

> 启动前检查（v0.4.5，FR-026 降级链路第 8 项）：在线模式下任一 API 密钥缺失（.env / 环境变量）→ 打印引导信息并退出，提示切换 `--offline` 离线自检模式（接口设计说明书 §4.2「全部外部依赖不可用」行）。user 模式纯 db 操作，跳过检查（v0.4.6）。
>
> **--collection（v0.4.7，FR-036 知识库空间）**：新增全局可选参数 `--collection <名称>`（默认 `kb_collection`，见 §4）——build / chat / eval 生效，指定本次操作的目标空间；「空间」= 同一 persist_dir 下不同 Chroma collection，数据完全隔离、互不影响（FR-036 验收：空间 A 重建/删除不动空间 B 数据）。CLI 显式指定时优先于 `--config` JSON 的 `collection_name`（优先级口径见 §1.11）。不带参数保持默认空间，向后兼容既有脚本与测试。

---

## 2 关键算法

### 2.1 递归切分（FR-003）

按分隔符优先级递归切分：段落（`\n\n`）→ 换行（`\n`）→ 句号 → 逗号 → 字符；块超过 chunk_size 时降级到下一级分隔符，overlap 保留上下文。

**上下文块头（v0.3.0 实现时新增）**：每块正文前拼接「【节标题】」前缀再向量化。动机：bge-m3 对无主题锚点的长块区分度弱，节间内容交叉（如幻觉节提及 RAG）会导致 topK 混入无关节；块头为向量提供主题锚点，实测正向题命中与分数分布显著改善（见测试用例说明书执行记录）。

### 2.2 相似度检索（FR-009）

问题经 bge-m3 向量化后，与库中向量做余弦相似度计算，取 topK 个最相近片段。HNSW 索引加速近邻搜索。

### 2.3 拒答判定（FR-018）

`similarity_search_with_score` 返回分数（Chroma 默认 L2 距离，**越小越相似**）。取最高相似度（即最小距离）与阈值比较：**距离大于阈值**判定为「知识库未覆盖」，走拒答；否则走生成。`guard.should_refuse(max_score, threshold)` 中的 `max_score` 语义为「最高相似度分数」：实现时统一将距离转换为余弦相似度（`cos_sim = 1 - dist²/2`，Chroma cosine 空间近似），**低于阈值判定拒答**，避免方向歧义。阈值默认值与调优范围见 §4。

> 注：若 collection 距离度量配置为 cosine（见数据库设计说明书 §1），`similarity_search_with_score` 返回的是余弦距离（0~2），`相似度 = 1 - 距离`。

### 2.4 混合检索与 RRF 融合（FR-016，v0.4.0 新增）

动机（v0.3.0 实测教训，见测试用例说明书 §4.3）：bge-m3 纯向量检索对域外问题存在 0.36~0.40 基础相似度底噪，正负分数带混叠，纯阈值不可分；且向量通道对措辞敏感（用户用词与知识库用词不一致时召回劣化）。BM25 关键词通道补精确词匹配，两通道互补。

流程：query → 向量通道 `search_with_score`（`hybrid_candidate_k`）+ BM25 通道（jieba 分词，`hybrid_candidate_k`）→ RRF 倒数排名融合（`score(d) = Σ_通道 1/(k + rank(d))`，k=60 业界标准值；**按排名融合而非按分数**，规避两通道分数量纲差异）→ 同块（page_content 一致）去重合并 → 取前 `hybrid_candidate_k × 2` 进重排（v1.9.6：不再固定取前 10，避免单通道靠前的正确块被截掉）。

### 2.5 Cross-Encoder 重排与拒答口径切换（FR-017，v0.4.0 新增）

候选集调硅基流动 `POST /v1/rerank`（BAAI/bge-reranker-v2-m3）：Cross-Encoder 将 query 与文档拼接后整体过模型（区别于向量双塔分别独立编码），直接输出 0~1 相关性分数，域内/域外区分度远高于余弦相似度。

**拒答口径切换**：`hybrid_retrieve` 返回分数口径——
- `"rerank"`：hybrid 正常链路，拒答判断用 rerank 最高分 vs `rerank_refuse_threshold`（阈值由正负样本分数带实测标定，方法同 v0.3.0 分隔带中点法）；
- `"cosine"`：降级链路（rerank 失败/离线/`retrieval_mode=vector`），沿用余弦相似度口径与 `effective_refuse_threshold`（FR-026 降级策略预演：降级不崩溃，阈值随口径联动）。

`guard.should_refuse` 签名不变，调用方按口径传入对应分数与阈值。

### 2.6 幻觉治理对比实验（FR-041，v0.4.0 新增）

构造**诱导幻觉评测集**（`data/hallucination_dataset.json`）：知识库相关主题中不存在的细节问题（如「系统部署的服务器 IP」「支持哪些视频格式」），诱导模型编造。两组对照：

- **组 A（无 RAG）**：裸调 deepseek-chat 直接回答（无检索、无拒答、无引用约束）；
- **组 B（有 RAG）**：完整链路（混合检索 + 拒答闸 + 引用约束）。

判定：LLM 裁判（裁判模型对每条回答按「给出具体事实性主张 = 编造 / 拒绝或承认不知道 = 未编造」二分判定，判据随数据集逐题附带）。输出两组编造率对比报告，作为论文核心实验数据（对应测试用例说明书 §3 设计）。

### 2.7 查询改写与指代消解（FR-015，v0.4.4 新增）

动机：多轮对话中用户追问常用指代（「它的阈值是多少」「再详细讲讲第二点」），直接拿原句检索会丢失实体信息，检索质量随轮次衰减。

流程（rewrite_node）：`history 为空（首轮）或 offline → 原样透传（零 LLM 开销）`；否则把「最近 3 轮历史（用户/助手交替）+ 当前问题」交给 LLM 提示词改写（非流式，输出仅一个问题，规则：消解指代、不回答、不添加历史中不存在的限定、已独立完整则原样返回）。

边界设计：
- **改写仅供检索通道**（classify_node 的 `hybrid_retrieve` 消费 `rewritten_question`）；生成（kb_node）仍用原始 question——历史消息已在 prompt 中，模型天然具备指代理解，改写问题反而可能偏离用户原始措辞；
- LLM 改写异常 → 降级返回原问题（FR-026 降级精神：辅助链路失败不影响主流程）；
- 离线自检（FR-038）与首轮对话不触发，保证离线测试与首轮响应零额外开销。

### 2.8 工具调用与完整降级链路（FR-024/025/026，v0.4.5 新增）

#### 工具路由

classify_node 判定优先级：**工具意图 → 闲聊 → 检索分数**。工具规则（`is_tool_intent`：几点/时间/日期、天气、员工/花名册等关键词）先于闲聊规则——「你能帮我查天气吗」这类句式会被泛化的「你能帮我」闲聊正则误吞，工具关键词更具体故优先。

#### 在线工具循环（FR-024，单轮 ReAct 式）

```
system（工具使用说明：可调用时间/天气/员工信息工具，需要则调用，回答简洁）
+ human（原始问题）
→ bind_tools(model, tools) 绑定后的模型 invoke
→ AIMessage.tool_calls 非空？
   是 → run_tool_calls 执行（异常回填错误文本，不中断）→ 追加 AIMessage + ToolMessage
        → 二次 invoke → 终答
   否 → AIMessage.content 直接作为回答（模型判断无需工具）
```

#### 离线降级（FR-038 + FR-026）

离线假模型（OfflineChatModel）不实现工具协议（bind_tools 不可用）→ `select_tool_by_rule` 规则选工具：城市经内置白名单正则抽取、员工姓名经花名册名单匹配、时间无参；执行后模板组织终答。离线链路验证路由与执行通路，「模型正确选择工具」的联机行为由联机手测补充（TC-026b）。

#### MCP 集成（FR-025）

chat 启动（build_graph）时按 `config.mcp_command`（shlex 切分，如 `python mcp_demo_server.py`）stdio 拉起外部 MCP Server，`MultiServerMCPClient.get_tools()` 转 LangChain 工具并入工具集；连接/超时失败 → WARN + 空列表，本地工具兜底。演示 Server：`mcp_demo_server.py`（FastMCP stdio，暴露 `get_notice(keyword)` 公司公告查询）。

#### 降级链路全景（FR-026 完整落地）

| # | 故障点 | 降级行为 | 落地版本 |
|---|---|---|---|
| 1 | rerank API 失败 | 回退纯向量 + cosine 口径阈值联动 | v0.4.0 |
| 2 | 检索失败（chat） | route=refuse + `degraded` 标记 → 「知识库暂不可用」（区别于「未覆盖」拒答） | v0.4.5 |
| 3 | 意图分类整体异常 | 默认走知识库链路（宁检索勿闲聊）；kb_node 空 context 兜底「暂不可用」 | v0.4.5 |
| 4 | 查询改写失败 | 透传原问题（辅助链路失败不影响主流程） | v0.4.4 |
| 5 | 工具执行失败 | 异常回填 ToolMessage，模型自然语言告知，不崩溃 | v0.4.5 |
| 6 | MCP Server 连接失败 | WARN + 空工具集，本地工具兜底 | v0.4.5 |
| 7 | 生成中断（流式） | `stream_answer_safe` 保留已生成部分 + 「回答中断」尾部标记 | v0.4.5 |
| 8 | 密钥未配置（在线启动） | 启动前检查，引导切换 `--offline` 离线自检（main.py） | v0.4.5 |

> 全部降级事件经 `utils.logger` 以 WARN 级留痕（接口设计说明书 §4.3），与 FR-021 溯源审计共用日志通道。

### 2.9 文档可见性三通道过滤（FR-029，v0.4.6 新增）

目标：employee 提问时，检索空间收窄到其授权文档范围，未授权内容「不可见」——命中不足阈值走统一拒答文案，不泄露未授权文档的存在性（问「未授权」与「不存在」用户侧表现一致，符合最小信息原则）。

三通道过滤（与 FR-016/017 检索链路逐层对齐）：

1. **向量通道**：`search_with_score` 增加 `where` 过滤参数（Chroma metadata source 白名单），仅召回授权来源的片段；
2. **BM25 通道**：`hybrid_retrieve` 在融合前用授权 source 集合预过滤 BM25 语料，避免未授权块进入 RRF 融合；
3. **rerank 继承**：重排候选集已由前两通道过滤，无需额外处理。

admin（visible=None）不过滤 = 全可见，与「免登录（user=None）」共用同一条不过滤路径；employee visible=[]（无授权）→ 向量 where 空集 + BM25 空语料 → 检索恒空 → 拒答。

落地：`build_graph(config, user)` 传入登录用户，`visible_sources` 在图构建时算一次，`classify_node` 检索时三通道消费；会话归属同源（audit_node 的 create_session 用 user.id，免登录回退 cli_user）。

---

## 3 与 src 框架的对应关系

src 框架现有 7 个模块与本文档 §1.1~§1.7 + §1.11/§1.12（config / main）一一对应，第三阶段按函数签名填充实现；db（§1.8）/ auth（§1.9）/ web（§1.10）为后续新增模块，编码前落 `src/db.py`（或 src/utils/db.py）、`src/auth.py`、`src/web/`（Streamlit 入口），与第四阶段计划一致。

---

## 4 参数清单（config.py 集中配置，FR-035）

| 参数 | 默认值 | 建议调优范围 | 说明 | 关联功能 |
|---|---|---|---|---|
| `chunk_size` | 600 | 400 ~ 1200 | 切分块字符数（v0.3.0 评测定稿：800→600，主题更聚焦） | FR-003 / FR-042 |
| `chunk_overlap` | 100 | 50 ~ 200 | 块间重叠字符数，防语义切断 | FR-003 / FR-042 |
| `top_k` | 4 | 2 ~ 8 | 检索返回片段数 | FR-009 / FR-042 |
| `refuse_threshold` | 0.39 | 0.20 ~ 0.45 | 余弦相似度拒答阈值，低于则拒答（v0.3.0 评测分隔带中点定稿：正向最低 0.3972 / 域外最高 0.3834） | FR-018 / FR-042 |
| `offline_refuse_threshold` | 0.10 | — | 离线自检专用阈值：哈希向量器分数分布独立校准 | FR-038 |
| `chat_model` | `deepseek-chat` | — | 对话模型名（OpenAI 兼容端点） | FR-010 |
| `chat_temperature` | 0.1 | 0 ~ 0.3 | 低温度保答案忠实检索内容 | FR-010 |
| `embed_model` | `BAAI/bge-m3` | — | 向量模型名（硅基流动端点，1024 维） | FR-004 |
| `collection_name` | `kb_collection` | — | 向量库 collection 名 | FR-005 |
| `persist_dir` | `chroma_db/` | — | Chroma 持久化目录；离线自检自动切换 `chroma_db_offline/`（向量空间隔离） | FR-005 / FR-038 |
| `data_dir` | `data/` | — | 原始文档目录 | FR-001 |
| `log_file` | `logs/run.log` | — | 运行日志文件 | FR-037 |
| `db_path` | `app.db` | — | SQLite 业务库（用户/会话/审计/检查点），表结构见数据库设计说明书 §3 | FR-014/021/027 |
| `DEEPSEEK_API_KEY` | 环境变量 | — | 仅从 `.env`/环境变量读取，不入库不进 Git（FR-034） | FR-034 |
| `SILICONFLOW_API_KEY` | 环境变量 | — | 同上（embedding 与 rerank 共用） | FR-034 |
| `retrieval_mode` | `hybrid` | `vector` / `hybrid` | 检索模式：hybrid = BM25+向量 RRF 融合 + 重排（FR-016/017）；vector = 纯向量对照链路（论文对照组）；离线自检强制 vector | FR-016/017 |
| `hybrid_candidate_k` | 16 | 4 ~ 32 | 混合检索单通道召回数（RRF 融合去重后取前 `候选 × 2` 进重排；v1.9.6 默认 8→16、范围 4–16→4–32） | FR-016 |
| `rrf_k` | 60 | — | RRF 融合常数（业界标准值） | FR-016 |
| `rerank_model` | `BAAI/bge-reranker-v2-m3` | — | Cross-Encoder 重排模型（硅基流动 `/v1/rerank` 端点） | FR-017 |
| `rerank_refuse_threshold` | 0.50 | 0.10 ~ 0.60 | rerank 分数口径拒答阈值（v0.4.0 评测定稿：正向题分数带 [0.9995, 0.9999]、拒答题 [0.0005, 0.0009]，分隔带中点 0.50。Cross-Encoder 分隔带宽度近 1.0，对比纯向量口径的 0.014，域外底噪问题根治） | FR-017/018 |
| `tools_enabled` | `true` | true / false | 工具调用总开关（v0.4.5）：false 时 classify_node 不进工具分支，问题走闲聊/知识库/拒答链路 | FR-024 |
| `mcp_command` | `""`（不启用） | stdio 命令串 | MCP Server 启动命令（shlex 切分，v0.4.5）；示例 `python mcp_demo_server.py`；空 = 仅本地演示工具。连接失败自动降级空工具集（FR-026） | FR-025 |
| `model_test_max_tokens` | 512 | ≥512（`MODEL_TEST_MAX_TOKENS` 可覆盖） | 模型连接测试 token 预算（v1.19.5）：旧实现硬编码 32，推理型模型 reasoning token 耗尽后正文为空；配置值不足 512 时自动夹紧 | FR-034 |
| `clarify_enabled` | `true` | true / false | 追问澄清总开关（v1.21.0）：false 时 classify_node 不调用判定器，行为与 v1.20.4 完全一致 | FR-013 |
| `clarify_mode` | `blocking` | `blocking` / `note` | 命中后的交互形态：blocking = 阻断当前轮只发一条模板反问；note = 正常作答并在末尾追加附注（离线模式强制 note） | FR-013 |
| `clarify_min_score_ratio` | 0.9 | 0.8 ~ 1.0 | 参与澄清判定的片段分数下限 = 当前口径拒答阈值 × 该比例；低于此值视为未命中，不参与取值冲突比较 | FR-013 |
| `clarify_min_chunks` | 2 | 2 ~ 4 | 触发多值冲突所需的最少达标片段数（含同档要求），防止单片段场景被误问 | FR-013 |
| `clarify_tier_ratio` | 0.9 | 0.8 ~ 1.0 | 「同档」判定：次高分 ≥ 最高分 × 该比例才认为多个片段同样可信；用于缺参数判定 | FR-013 |
| `clarify_slot_whitelist` | `标准,额度,上限,目标,比例,期限` | 逗号分隔，宁窄勿宽 | 缺参数触发词白名单：问句命中且检索无单一取值时才反问；新增词需先补反例用例 | FR-013 |
| `clarify_llm_polish` | `false` | true / false | 反问话术是否用 LLM 润色（默认关：纯模板，零延迟零 token；开启后仍失败回落模板） | FR-013 |

> 离线自检模式（FR-038）下，`embed_model` 项替换为内置哈希向量器（1024 维，与 bge-m3 同维度），其余参数不变，保证评测口径一致。实现补充（v0.3.0）：哈希向量与 bge-m3 向量空间不兼容，离线模式自动切换独立的向量库目录（`chroma_db_offline/`）、检查点库（`app_offline.db`）与专用拒答阈值（0.10），与真实库互不污染。

---

## 5 用量口径与模型连接测试判定（v1.19.5 修订）

### 5.1 用量细分键名归一

- **问题**：`save_message_usage()` 只读 `prompt_tokens` / `completion_tokens`，而 LangChain 流式 `usage_metadata` 上报的是 `input_tokens` / `output_tokens`，导致 `message_usage` 表仅 `total_tokens` 有值，细分列恒 NULL（历史 DeepSeek 记录同样受影响）。
- **设计**：入口按**同义键名归一**后落库，不在调用方分支处理：
  - prompt ← `prompt_tokens` | `input_tokens`
  - completion ← `completion_tokens` | `output_tokens`
  - total ← `total_tokens` | `total`；缺失但双向细分均上报时按和补齐
  - 键缺失或值为 `None` 仍写 NULL（上游未上报 ≠ 0，聚合 `with_tokens` 口径不变）
- **不改历史数据**：旧记录原始上游上报值未留存，无法可靠回填；仅保证新写入正确，查询侧兼容 NULL。
- **涉及文件**：`src/db.py::save_message_usage`（唯一落库入口，所有路由共用）。

### 5.2 连接测试「假通过」治理

- **问题**：`POST /api/model-configs/test` 硬编码 `max_tokens=32, temperature=0`，且不校验 `reply` 直接返回 `ok: true`。推理型模型（如 `moonshotai/kimi-k3.1-pro`）先消耗 reasoning token，预算耗尽时 HTTP 200、`content=""`、`finish_reason=length`，被误报为连接成功。
- **token 预算**：改为 `cfg.model_test_max_tokens`（默认 512），支持 `MODEL_TEST_MAX_TOKENS` 环境变量 / 配置文件覆盖；入口再夹紧 `max(512, value)`，防止小值回潮。
- **判定规则**：调用结束后**先校验正文**，`reply.strip()==""` 一律 `HTTP 502`（无论 HTTP 是否 200），错误文案携带 `finish_reason` 与 `max_tokens`；非空才返回 `ok: true`。
- **校验位置**：正文校验放在 `try/except` 之外调用，避免 `HTTPException` 被网关异常归口二次包装；`/v1` 自动补全分支同样走同一校验函数。
- **响应新增字段**：`finish_reason`、`max_tokens`（便于前端/排查区分「连不上」与「连上但无正文」）。
- **涉及文件**：`src/config.py`（参数 + 夹紧）、`src/api/model_configs.py::test_connection`。
- **回归用例**：`tests/test_weknora_v1195.py`（空正文失败 / 推理模型足额预算通过 / 小预算夹紧 / usage 双键名落库）。

---

## 6 补充设计：v1.14–v1.19.4 追溯补齐（2026-11-03）

> 事实来源：Git 提交与 tag、代码现状、既有测试。v1.14.0–v1.18.3 设计已在 §1.10.4 逐版记录，本节只补此前缺失的 v1.18.4 与 v1.19.0–v1.19.4，并对 v1.14–v1.18.3 的接口/数据/测试空白做交叉锚定。
> 版本归属说明：v1.19.0–v1.19.4 的功能在 v1.19.5 一次提交中合并入库，**无独立提交可逐项拆分**；下列版本号按代码注释的显式标注归属，无标注项统一标注「待确认」。

### 6.1 v1.18.4 侧栏收起死局（tag v1.18.4，提交 `4b36ed9`）

- **现象**：点击「收起侧栏」后按钮消失，只剩不明显的拖拽热区，无法恢复展开。
- **根因**：收起态 CSS 将整组 `.zk-brand-actions` 置为 `display:none`，而收起/展开按钮本身就在该组内——按钮随组一起被隐藏。
- **修复**：按钮增加 `.zk-toggle` 类；收起态改为仅隐藏非 `.zk-toggle` 的图标按钮：
  `.zk-sidebar.is-collapsed .zk-brand-actions .zk-icon-btn:not(.zk-toggle) { display: none; }`，并置 `gap: 0`。
- **涉及文件**：`frontend/src/layouts/MainLayout.vue`（模板 + 样式，8 增 2 删）。
- **验收**：收起（`is-collapsed`、宽 72px）→ 按钮仍可见 → 再次点击恢复展开；前端 build 通过。

### 6.2 v1.19.0 3D Trae 办公室 + 时效检索

**3D 办公室（前端展示层，无新增后端接口）**

- **路由**：`/trae-office` 挂载 `frontend/src/views/TraeOfficeView.vue`；场景构建在 `frontend/src/components/officeScene.ts`。
- **场景要素**：5 台机柜（A1 知识入库 / A2 向量检索 / A3 问答生成 / B1 会话管理 / B2 任务调度）+ 智能体角色 + 办公室狗 + 巡检/休闲区域；所有悬浮文字标签已移除，避免遮挡交互卡片。
- **交互**：点击智能体 → 角色简介卡；点击办公室狗 → 宠物简介卡；点击机柜 → 机柜简介卡（`RACK_PROFILES`，含技能标签与「模拟该机柜故障」按钮），故障按钮调用既有 `injectFaultAt`。
- **拾取策略**：智能体优先；机柜采用「屏幕空间距离 < 90px + 射线判定」双通道，卡片锚点取机柜顶部 2.2m。卡片位置每帧跟随锚点，锚点对象消失即关闭。
- **设计约束**：`officeScene.ts` 仅被该视图引用，属于正常前端运行时代码，不是脚本生成产物。

**时效检索（`src/agent/tools.py::web_search`）**

- **判定**：`_RECENCY_QUERY_RE` 命中「今天/今日/最新/最近/现在/实时/比分/战报/赛果/结果/新闻/资讯/直播/赛事」即视为时效问法。
- **参数**：时效问法 `topic=news`、`days=2`、`max_results=12`；非时效保持 `advanced`、8 条。
- **动机**：赛事官网为 JS 渲染站，爬虫只能取到「0:0 未开赛」壳页；前瞻稿 SEO 权重高，若无时间窗会挤掉凌晨发布的战报。

### 6.3 v1.19.1 SSE MCP 计算器 + 时效召回强化

- **外接计算器**：新增仓库根 `mcp_calc_server.py`，基于 `mcp.server.fastmcp.FastMCP`，监听 `http://127.0.0.1:8327/sse`，提供 `calc(expression)`；表达式白名单正则 `[0-9+\-*/().\s]+`，`eval` 禁用内建，非法表达式返回原因而不中断连接。集成中心按 `transport=sse` + `url` 接入，用于演示「跨机器远程 MCP 服务」。
- **时效召回强化**：
  - `_expand_recency_query()`：问法缺少结果锚词时补「赛果 比分 战报」，让排序倾向已完赛报道。
  - `exclude_terms=["前瞻","预测","对阵公布","抽签结果","赛程公布"]`：过滤高 SEO 的前瞻稿，为战报腾位。
  - `_inject_recency_hint()`：向模型注入时间戳说明，明确「赛事官网 0:0 是未开赛壳快照，不代表最终结果」，并优先汇报索引中最新一天的完赛结果。
- **附带修复**：AgentsView 的 MCP 服务绑定改为按服务 `service_id` 传递（原实现传参错位，导致自定义 MCP 不生效）——该修复与「MCP 服务独立连接」相邻，逐项归属**待确认**。

### 6.4 v1.19.2 MCP 服务逐服务独立连接

- **问题（FR-026 真实现缺口）**：原 `get_mcp_tools()` 将全部 MCP 服务一次性批量建连，任一服务不可达即整体抛异常，全部 MCP 工具降级为空集，健康服务被连带失效。
- **修复**：`src/agent/tools.py` 改为逐服务独立连接——失败服务跳过并 `WARN` 留痕，其余服务与本地工具照常装载；以「多一次建连开销」换故障隔离。
- **口径**：连接配置来源仍为集成中心 `mcp_services` 注册表，不走全局单命令。

### 6.5 v1.19.3 界面与权限细节

- **工具箱归位**：`MainLayout.vue` 将「工具箱」移出主导航、并入 admin-only 管理区（9 项），理由是该页为 MCP/技能注册运维台，员工无使用场景。
- **知识库注册表权限**：`KbOverviewView.vue` 对员工不再发起 `/api/kbs` 调用（该接口为管理员接口），避免每次进页产生 403。
- **会话独立草稿**：`ChatView.vue` 按会话键存取未发送输入，切换会话互不串台，发送成功即清除当前会话草稿。
- **产物七类页签**：`ArtifactsView.vue` 固定「全部/文档/表格/演示文稿/图片/网页/数据」。
- **样式修复**：追问推荐 chips 补齐胶囊样式并 `align-self: flex-start`（原 flex 列默认 `stretch` 拉满整行）；引用角标因 `v-html` 渲染无 scoped 属性，改为全局选择器修复。

### 6.6 v1.19.4 思考过程 + 用户权限 + 自定义技能

- **思考过程面板（SSE 阶段明细）**：`src/api/chat.py` 在 `updates` 模式下为阶段事件追加 `detail`：
  - `rewrite` 完成阶段输出「检索词改写：<前 60 字>」（仅当改写结果不同于原问题）；
  - `retrieve` 完成阶段输出「命中 N 个片段 · <去重文件名前 44 字>」，未命中输出「知识库未命中片段」。
  - 事件形状保持 `("stage", stage, "done", detail)` / `("stage", next, "running")`，前端据此渲染思考过程。
- **用户与权限管理**：`src/api/admin.py` 新增 3 个管理员端点（新增账号、角色升降级、密码重置），`db.py` 新增 `get_user_by_id / set_user_role / reset_user_password`；原实现仅能读用户列表。
- **自定义技能注册**：新增 `src/api/skills.py`（技能目录 + 管理员增删改），`db.py` 新增 `skill` 表，`src/agent/skills.py::list_skills()` 将内置 `SKILLS`（代码种子）与 db 自定义技能合并；内置技能不可删。
- **严谨性与来源归档**：
  - `src/agent/graph.py` 多轮改写加「原话复检」：话题切换时若改写被历史语境带偏，回退到原问题检索；
  - 联网检索解析结构化 `web_sources=[{source:url, section:title}]` 并入 `citation`，产物聚合新增「网页」类；
  - `db.py` 网页类产物以 URL 来源的页面标题作为可读名称。
- **产物页签口径**：网页类补齐后七类页签与后端 `artifact` 类型对齐（与 §6.5 前端页签为同一需求的两端）。

### 6.7 回归与未决事项

- **回归**：`tests/test_weknora_v116.py`(3) / `v117`(4) / `v118`(4) / `v118b`(5) / `v118c`(4) 覆盖 v1.16–v1.18.3；v1.19.x 的自动化缺口已于 v1.19.7–v1.19.9 关闭：`tests/test_weknora_v119x_p0.py`(13) + `tests/test_weknora_v119x_p1.py`(18) + `tests/e2e/`(13，v1.20.0 增至 14)，全量 `pytest tests -q` 269 passed。原「是否补 v1.19.x 单测」的待确认项已结项，不再挂起。
- **待确认**：v1.19.0–v1.19.4 无独立提交/tag，子版本与功能逐项对应关系无法从 Git 单独证明，本节的版本归属以代码注释标注为准；3D 办公室的精确上线子版本按注释追溯为 v1.19.0。

### 6.8 v1.20.0 管理端 UI 可用性修复（2026-11-04）

- **侧栏滚动模型（对应 P1-1）**：根因是 `.zk-sidebar`（flex column）内 17 项导航与 50 条会话同处一个可收缩容器——导航按内容撑开、会话区 `flex:1;min-height:0` 被压到 56px，且导航溢出产生右缘异常竖条。改为：新增 `.zk-nav-scroll` 包住主导航 + 管理区导航（`flex:0 1 auto; min-height:0; overflow-y:auto`），会话区改为 `flex:1 1 0; min-height:180px; overflow-y:auto`。要点：会话区 `flex-basis` 必须为 `0`，若沿用 `auto`，其内容高度（2758px）会参与 flex 收缩分配，导致导航被反向压缩到 156px。
- **知识库卡百分比口径（对应 P1-2）**：`GET /api/docs` 只返回 `source/chunks/sections/status`，无索引进度字段（入库为同步一次性完成，不存在百分比进度）。故不接伪进度，改为「切片占比」文案 + tooltip 注明「非索引进度」，进度条 5px→3px、填充由主色实心改为 `--zhiku-brand-mid` 40% 透明——把「相对量」降到辅助信息层级。**未采用**：新增后端进度字段（超出本轮 UI 修复范围，且同步入库无中间态）。
- **假指标删除（对应 P1-3）**：数据带「100% 引用可溯源」为硬编码常量，无统计来源；直接删除该卡与其分隔符，保留文档/切块/内容节三项真实统计。
- **其余层级纠正**：产物时间改 `MM-DD HH:mm`（本地时区，兼容 `YYYY-MM-DD HH:mm:ss` 与 ISO）；产物网格下限 250→268px（1440 保持 4 列、1920 由 6 列降为 5 列）；技能卡状态徽标 `flex-shrink:0`；知识库页签补「分块/重叠」标签；上传文档改为就地弹框（`el-upload` + `POST /api/docs`，可选目标库），不再跳 `/admin/docs`；智能体卡片白底边界收敛到 `.agv-card-wrap`，操作按钮落入卡片底部操作区；「新建知识库」降为次按钮（`.kb-cta.is-ghost`）；3D 办公室故障演练按钮降为灰描边次按钮并改名「模拟故障」。
- **约束**：仅前端 5 个 Vue 文件 + 1 条 E2E；不改后端接口、不动设计令牌（主色 `#07c05f`、圆角 14/16px、白底卡片保持不变）。

### 6.9 v1.20.1 收尾项（2026-11-04）

- **推荐问题补真实工具（方案 ①）**：推荐问题「知识库都收录了哪些文档？」属于**列举型**，`get_doc_stats` 只能给汇总口径，答不出具体清单——按「推荐问题必须有真实实现工具」硬约束，新增 `list_docs` 而非换问题。链路：`_TOOL_PATTERNS["list_docs"]`（收录哪些 / 有哪些文档 / 文档清单 / 列出文档…）→ `select_tool_by_rule` 返回 `(list_docs, {"kb_id": 0})` → `TOOL_REGISTRY` + `TOOL_CATALOG` 同源 → 内置「知识库问答」勾选该工具。
- **权限与库范围**：`list_docs` 需要当前请求的 `visible`（employee 授权集合；admin 为 None=全可见）与 `kb_rows`（启用且被 `kb_ids` 收窄的库表）。`graph.py` 在 `tool_set` 构造完成后按名替换为 `build_list_docs_tool(kb_rows, visible)`；`_kb_list_rows` 仅在 `kb_rows is None` 时读全量，显式 `[]` 返回空，避免过滤后为空反而回退全量造成越权。
- **种子迁移（6 → 7）**：仅给「知识库问答」在既有 tools 上追加 `list_docs`（已存在则只推进版本）；其它智能体仅 `seed_version=7`，保留用户自选。INSERT 与各历史分支同步写 7，形成四级迁移链（<3 / <4 / <5 / <6）。
- **窄视口侧栏**：CSS 在 `max-width:959.98px` 已强制 72px，但组件 `collapsed` 状态未同步，文字仍在 72px 内渲染被裁切。新增 `isNarrow`（resize 监听，阈值 960）+ `:class="{ 'is-collapsed': collapsed || isNarrow }"`；窄视口隐藏 `.zk-toggle` / `.zk-drag-bar`（宽度不可交互时不提供误导入口），通知面板锚点改 `82px`。宽视口仍保留用户手动收起/展开。
- **依赖约束**：`requirements.txt` 23 项改为 `>=实测版本,<上界`；上界取下一个大版本，快速迭代包（`langchain-community` / `langchain-mcp-adapters` / `pytest` 等）取下一小版本，保留补丁级安全更新空间。
- **`uploads/` 结论**：全仓库与文档零引用；文档上传落 `data_dir`、对话附件用临时目录，故不新建 `uploads/`，对应待办作废。
- **数据处置**：3 条 `????` 会话均属 `boss`、各 1 条问答记录；因原问题本身即乱码无法按首条提问还原，采用「可读描述性标题」保留记录，`UPDATE ... WHERE id=? AND title=?` 精确命中，仅动 3 条。

### 6.10 v1.20.3 人工走查四条修复（2026-11-05）

来源：v1.20.2 人工走查报告 §7 的 V-01 / V-02 / V-03 / V-04。本轮只修四条；V-05（侧栏收起顿挫）、V-06（3D 构图）、V-07（标题颜色）按约定不动，FR-013 / FR-039 留待后续。

**V-01 主体错配（正确性，最高优先）**

- 根因：`classify_node` 只看检索分数。知识库无命中时 hybrid 直接转 `web_node`，联网把别家公司的公开数据答成「我们公司」的内部事实；模型还在同段声明「资料未明确公司名称」，自相矛盾且不拒答。
- 方案（选择「明确拒答」）：新增 `guard/refuse.py::is_internal_org_question`；在 `classify_node` 的「低于阈值」分支里，附件/`@` 指定文档之后、严格库/联网兜底之前，命中内部组织指代即 `route=refuse` 且 `internal_refuse=True`，`refuse_node` 输出 `INTERNAL_ORG_MESSAGE`。**不联网兜底**，避免外部信息被归因给用户方。
- 保留链路：知识库有依据照常 `kb`；纯公共知识（D1 大模型幻觉、D3 LangGraph 存储）不含组织指代，不误拒；默认 hybrid「先知识库、无匹配再联网」逻辑未改；赛事「照抄检索结果、不按赛制推算」未触碰。
- 误判防线：单独「内部」不计入内部问题（「大模型内部注意力机制」不命中）。

**V-03 联网引用卡**

- 根因：`api/chat.py` 仅 `route=="kb"` 时调 `cite_sources`，`web` 恒返回 `[]`；`web_sources` 只进了审计落库，未随 `final` 下发，前端没有引用可渲染。
- 方案：新增 `graph.export_citations(state)` 统一出口——`kb` → `cite_sources`（每条加 `kind="kb"`）；`web` → `guard/citation.py::web_citations`（`kind="web"`，`no` 与检索结果序号/正文 `[n]` 一一对应，答案标注编号时只保留被引用来源）；接口层与 `audit_node` 共用，历史回放与实时口径一致。
- 前端：`Citation.kind` 区分两类来源；引用卡按 `kind+source` 分组，网页组显示域名与「网页」徽标，展开后显示标题与 URL，点击在新标签打开原链接（不再请求知识库切片接口）。

**V-04 引用噪声**

- 根因：阈值只参与「最高分是否达线」的路由判定，未用于剔除同批低分片段；rerank `top_n=4` 无论分数高低全量进入 prompt 与 citations，D2 因此出现 3 条 `score≈1e-4` 的无关片段。
- 方案：新增 `config.citation_min_score_ratio`（默认 1.0，`≤0` 关闭过滤）；`prune_low_score(scored, threshold, ratio)` 过滤下限 = 当前口径拒答阈值 × 比例，过滤后**至少保留最高分 1 条**（进入 kb 分支时最高分本就在阈值上，不会把有依据的答案变成零引用）。FAQ 直答分支同样应用。`@` 显式指定文档分支保持不过滤（用户意图优先）。

**V-02 首帧空态闪烁**

- 根因：`KbOverviewView` 的 `docs` 初值 `[]`，请求未返回时模板直接渲染「暂无文档」与「0 篇 0 块 0 节」；返回后替换，形成 ≤50ms 假空态。导航高亮 150ms 背景渐变也让选中态看起来慢一帧。
- 方案：新增 `loading` 请求态（进入 `loadDocs` 置 true、`finally` 置 false）；加载中渲染骨架卡与「—」统计，空态仅在 `!loading && !filtered.length` 时出现；骨架卡使用独立类名 `.kb-skel-card`（不复用 `.kb-card`，避免 E2E 的「数据已到」等待被骨架误判）。导航 `.zk-nav[data-active="true"] { transition: none; }`，选中态与路由同帧到位。

**验证**

- 新增单测 `tests/test_v1203_audit_fixes.py`（14 条）：V-01 正/负例、V-03 编号与 kind、V-04 比例/关闭/保底、`export_citations` 路由分流。
- 真实链路复测（新 thread_id）：D5 `refuse` 3.92s；D2 引用 4→1；D3 `web` 0→3 条；D4 `web` 0→4 条；D1 仍 `kb`（4.83/6.87s 口径不变）。
- 全量 pytest / `npm run build` / E2E 数字见测试计划说明书 §10.5。

### 6.11 v1.20.4 检索脏源过滤（D-01，2026-11-05）

来源：v1.20.3 复测 D3 的联网引用卡里混入 `https://www.fao.org/faostat/en`，点开是 404。本轮只处理「失效页/错误页不得成为引用」，不动 V-01 拒答口径、`citation_min_score_ratio=1.0`、FR-013 / FR-039、V-05 / V-06 / V-07。

**取证（真实返回体，非推测）**

- Tavily `POST /search` 返回的该条：`title="404 Error Page"`、`score=0.98557`（该批最高分）、`content` 为 404 页面正文、`url=https://www.fao.org/faostat/en`。**响应里没有 HTTP 状态字段**，Tavily 自己把抓取失败的页面当成正常结果返回。
- 我方 `web_search` 原样把 `results` 拼进提示词并编号；`graph.web_node` 又把同一份列表写入 `web_sources`；`guard/citation.py::web_citations` 只按正文 `[n]` 重排、**从不校验 URL 是否可访问**。三处均无任何可用性校验，死链直通引用卡。
- 对该 URL 实测 HEAD/GET 均为 **200**（服务端 302 到 `/faostat/en/` 后渲染 404 文案）——**软 404**。结论：仅靠 HTTP 状态码无法识别本案，在线校验不能作为主防线。

**过滤口径（前置在提示词组包之前）**

1. 静态过滤（默认开，`web_source_filter_enabled=true`）：非法 URL / 域名黑名单 / 错误页特征 / 重复 URL。错误页特征先看标题（`404 Error Page`、`Page Not Found`、`页面不存在` 等），**标题含教程类词（教程/原理/如何处理/how to/guide…）时不判死**——避免误杀「如何修复 404」这类正常资料；标题不命中时再看正文前 200 字。
2. 域名黑名单（`web_source_blocked_domains`，逗号分隔，默认空）：`host == d` 或 `host.endswith("." + d)`，`evil-fao.org` 不会因包含 `fao.org` 被误伤。不写死魔数。
3. 在线状态校验（`web_url_check_enabled`，**默认关**）：并发 HEAD（405/501 回退 GET），只有状态码落在 `web_dead_status_codes`（默认 `404,410,500,502,503,504`）才剔除；**403（反爬）与超时/网络异常一律放行**。默认关的原因有二：本案是软 404，200 拦不住；把 403/超时当死链会误杀维基、百科等正常站点。可在 `config.json` 或 `WEB_URL_CHECK_ENABLED=1` 打开。
4. 过滤发生在 `web_search` 组装提示词之前，保留结果**从 1 重新编号**，因此正文 `[n]` ↔ 提示词序号 ↔ `web_sources` ↔ 引用卡编号始终一致。
5. **全部被过滤时的决策**：`web_search` 返回哨兵 `WEB_NO_SOURCE_MESSAGE` → `web_node` 不调模型，直接产出 `WEB_NO_SOURCE_ANSWER` 且 `web_sources=[]` → `citations=[]`。即**「明确说明无来源、不给结论」，不保留死链当保底**。理由：死链引用比无引用更伤可信度，且保留就等于把本轮缺陷原样放回；用户要的「保底」是答案质量兜底，不是引用数量的兜底。

**配置项（`src/config.py`，JSON 配置优先，密钥类走环境变量）**

| 字段 | 默认 | 环境变量 |
|---|---|---|
| `web_source_filter_enabled` | `true` | — |
| `web_source_blocked_domains` | `""` | `WEB_SOURCE_BLOCKED_DOMAINS` |
| `web_url_check_enabled` | `false` | `WEB_URL_CHECK_ENABLED`（1/true/yes/on） |
| `web_url_check_timeout` | `2.0` | — |
| `web_url_check_workers` | `6` | — |
| `web_dead_status_codes` | `404,410,500,502,503,504` | — |

**真实链路复测（新 thread_id `dirty-source-fix-20261105-*`）**

| 题 | 过滤前候选 → 保留 | 引用数（前 → 后） | 引用 URL 实测 |
|---|---|---|---|
| D3 LangGraph checkpointer | 8 → 7（剔除 `fao.org/faostat/en`，原因 `error_page`） | 3 → 2 | 2/2 HTTP 200（`docs.langchain.com/.../persistence`、`reference.langchain.com/.../checkpoints`） |
| D4 2026 世界杯冠军 | 8 → 8（无剔除） | 4 → 5 | 5 条中 2 条 200（sputniknews.cn、baike 403 反爬）；维基/rfi/voa 在本机网络超时 |

- D1 / D2 仍 `kb`、各 1 条引用，不受影响；D5 仍 `refuse`、0 引用。
- D4 的维基/RFI/VOA 超时属**本机网络不可达**（WinError 10060），非页面缺失：Tavily 服务端能抓到正文即为旁证；403 是百度百科反爬。按口径这两类都不剔除，如实记录。

**验证**

- 新增单测 `tests/test_web_source_filter.py`（18 条）：错误页特征（含 D3 真实标题「404 Error Page」与教程标题不误杀）、域名黑名单（精确/子域/多域名/子串不误伤）、状态码过滤（404/503 剔除、403/None 放行、死码可配、关闭后全保留）、组合（fao 剔除 + 正常保留 + 去重）、工具集成（哨兵、重编号、env 黑名单、空结果不误报）、图节点降级（全过滤 → `WEB_NO_SOURCE_ANSWER` + 零引用）。
- 本轮未改前端，`npm run build` 与 E2E 沿用 v1.20.3 结果（见测试计划说明书 §10.5）；全量 pytest 数字见 §10.6。

### 6.12 v1.22.0 FR-039 评测集管理界面化（2026-11-06）

**目标**：在既有「评测集 JSON 文件 + `eval` CLI」之上补管理端界面化能力，CLI 与文件格式零改动。评分逻辑复用 `eval.metrics.run_eval`，不另写一套。

#### 6.12.1 数据表（`db.py`）

```sql
CREATE TABLE IF NOT EXISTS eval_set (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    NOT NULL DEFAULT '',
    items_json  TEXT    NOT NULL DEFAULT '[]',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);
```

- 条目整体以 JSON 数组存 `items_json`，与 `data/eval_dataset.json` 元素结构一致（`question` / `expected_section` / `expect_refusal`）。
- `init_db` 建表幂等；**表为空时**把 `data/eval_dataset.json` 播种为「默认评测集（可编辑）」，文件缺失或解析失败则跳过播种（不阻断启动）。
- 播种只在表为空时执行，删除该集后不会自动重建（避免管理员删除动作被回滚）。

#### 6.12.2 db 层函数

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `list_eval_sets` | `(db_path) -> list[dict]` | 列表元信息：`id/name/description/item_count/updated_at`（不返回条目明细） |
| `get_eval_set` | `(db_path, eval_set_id) -> dict \| None` | 详情：额外返回 `items`（`items_json` 解析后的数组）与 `created_at` |
| `create_eval_set` | `(db_path, name, description, items) -> dict` | 新建；`name` 唯一冲突交由上层转 400 |
| `update_eval_set` | `(db_path, eval_set_id, name=None, description=None, items=None) -> dict \| None` | 部分更新，`items` 传入即整体替换；刷新 `updated_at` |
| `delete_eval_set` | `(db_path, eval_set_id) -> bool` | 删除，返回是否命中 |
| `seed_default_eval_set` | `(db_path, source_path) -> int \| None` | 表为空时播种默认评测集，返回新 id；表非空 / 文件不可用返回 `None` |

#### 6.12.3 API 路由（`src/api/eval_sets.py`，全部 `require_admin`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/eval-sets` | 列表（元信息） |
| GET | `/api/eval-sets/{id}` | 详情（含条目） |
| POST | `/api/eval-sets` | 新建（`name` / `description` / `items`） |
| PATCH | `/api/eval-sets/{id}` | 编辑（字段可选，`items` 整体替换） |
| DELETE | `/api/eval-sets/{id}` | 删除 |
| POST | `/api/eval-sets/import` | 导入 JSON 数组；`name` 必填用于命名新集 |
| GET | `/api/eval-sets/{id}/export` | 导出 JSON 数组（`question` / `expected_section` / `expect_refusal`） |
| POST | `/api/eval-sets/{id}/run` | 触发评测（可选 `kb_id`） |

**校验**：`name` 去空白后 1–64 字符且唯一；`description` ≤200；条目数 ≤ `eval_set_max_items`；`question` 非空且 ≤ `eval_question_max_len`；正向题必须有非空 `expected_section`（≤100），拒答题该字段必须为空。导入体大小 > `eval_import_max_bytes` → 400。

**触发评测**：`kb_id` 缺省用 `cfg.collection_name`；指定时经 `db.get_kb` 取 `collection_name`，不存在 → 404。`get_collection` 后调用 `run_eval(items, collection, cfg)`，返回 `{hit_rate, refusal_accuracy, total, details}`，结果不落库。

#### 6.12.4 配置项（`Config`）

| 字段 | 默认 |
|---|---|
| `eval_set_max_items` | `200` |
| `eval_set_name_max_len` | `64` |
| `eval_question_max_len` | `500` |
| `eval_import_max_bytes` | `1048576` |

#### 6.12.5 前端

- 入口：管理端「工具箱」第三页签「评测集」（`ToolboxView.vue`），路由仍为 `/toolbox`（`meta.admin`），员工侧导航不渲染、直连被守卫拦截。
- 交互：列表卡片 / 新建或编辑弹层（名称、描述、条目增删改）/ 删除二次确认 / 导入文件 / 导出下载 / 触发评测并展示命中率、拒答正确率与逐题明细表 / 可选目标知识库。
- 视觉：主色 `#07c05f`、圆角 14/16px、白卡底，复用既有 `--zhiku-*` 令牌，不引入新装饰语言。

#### 6.12.6 验证

- 新增 `tests/test_eval_sets.py`：CRUD 正常路径、重名/空名/超长/条目非法 400、员工 403、未登录 401、不存在 404、导入导出与 `data/eval_dataset.json` 互通、超大导入被拦截、离线夹具触发评测 `total=10` / `details` 长度 10、CLI `load_dataset` 兼容。
- 全量 pytest + `npm run build` + E2E 数字见测试计划说明书 §16。

### 6.13 v1.22.1 必需块覆盖率与 V-01 补词（2026-11-06）

**目标**：补上「答案完整性」这一评测盲区，并修补 V-01 对第三人称组织提问的漏判；不改任何检索默认参数。

#### 6.13.1 新模块 `src/eval/completeness.py`

```python
REQUIRED_BLOCKS: dict[str, tuple[tuple[str, int], ...]] = {...}

def required_blocks(question: str) -> tuple[tuple[str, int], ...] | None: ...
def block_coverage(scored, required, top_n: int | None = None) -> dict: ...
def coverage_rate(results: list[dict]) -> tuple[float, int]: ...
```

| 函数 | 返回 | 说明 |
|---|---|---|
| `required_blocks` | 元组 / `None` | 题面未登记返回 `None`（单块题不需要定义） |
| `block_coverage` | `{required, found, coverage, missing}` | `coverage = found / required`；未登记时 `coverage=None`；`missing` 元素形如 `"section#chunk_index"` |
| `coverage_rate` | `(宏平均, 登记题数)` | 只对 `coverage is not None` 的结果求平均；空集合返回 `(0.0, 0)` |

**登记口径**：只登记经语料取证、确实需要多个块才能答全的题（当前 4 题：42 / 61 / 67 / 68）。单块题与跨节题未取证前**不登记**，避免把主观判断写成指标。

**`chunk_index` 退化**：文档侧缺失 `chunk_index` 时不再要求索引精确匹配，只要 section 命中即计为找到（`sections_without_index` 集合），避免加载器版本差异导致覆盖率假性下跌。

#### 6.13.2 `metrics.py` 集成

- `EvalReport` 新增 `coverage: float` / `coverage_items: int`；
- `_judge` 逐题写入 `coverage`（未登记题放 `None`）；
- `summary()` 仅在 `coverage_items > 0` 时追加 `| 必需块覆盖率 x.xx%（N 题，单块题不计）`；
- `print_report` 对登记题追加 `必需块 found/required`。

#### 6.13.3 V-01 补第三人称组织规则（`src/guard/refuse.py`）

```python
_ORG_DATA_STORAGE = re.compile(
    r"(公司|企业|部门|团队|单位|组织|集团|中心)的.{0,12}"
    r"(客户|合同|供应商|员工|薪资|薪酬|工资|财报|营收|利润|预算|编制|"
    r"报表|资料|数据|档案)"
    r".{0,12}(存放|存档|归档|保管|调取|查阅|保存在|放在哪|存在哪)"
)
```

- **必须同时满足**三段：组织 + 内部记录名词 + 仓储/调取动作；缺一段不命中；
- 目的：补「公司的客户合同一般存放在哪里」这类**无第一人称、无「内部」字样**的漏判（88 号）；
- **误伤验证**：更宽的两个候选分别误伤公共知识 3/20、2/20；本式 **正向 0/67、公共知识 0/20**；
- 原有 `_STRONG_ORG` / `_ORG_INTERNAL` / `_FIRST_PERSON + _INTERNAL_SCOPE` 三支**未改**。

#### 6.13.4 评测数据修正（`data/eval_dataset_v2.json`）

- 66 号 `expected_section`：`Embedding 向量化` → `RAG 检索增强生成`（依据 `data/AI产品知识库.md` chunk 2 的标准流程原文）；
- 61 / 81 **保持不变**：61 属跨节完整性缺口（ATS 块才是冲突规则所在），81 属知识库未收录「文档语言」的硬负例；
- 标签修正后 66 号最高分仍为 0.4933–0.4950（< 0.50），**结果不变**。

#### 6.13.5 短文本打分诊断（无代码改动）

- 结论：rerank 分数与块长度的 Pearson r = **-0.117**，不存在「短文本系统性偏低」；
- 28 号为块内多主题稀释（同批次：完整块 0.1756 → 短语+一句解释 0.8735）；
- 47/62 为表格竖线碎片化（同批次：完整块 0.0132 → 改写陈述句 0.9112）；
- 方案 A–E 仅记录于实验报告 §10.3，**未实施**，待用户拍板。

#### 6.13.6 验证

- 新增 `tests/test_eval_completeness.py`（7 条）与 `tests/test_v1203_audit_fixes.py` 中 2 条（V-01 新规则 + v2 正向题零误伤）；
- 真实库实测覆盖率 87.50%（4 题）；全量数字见测试计划说明书 §17。

### 6.14 v1.23.0 FR-043/044/045 结构化切分与父子块（2026-11-06）

#### 6.14.1 问题与目标

固定字数切分（`RecursiveCharacterTextSplitter`，600/100）在真实语料上暴露三类同源问题：

1. **块内多主题稀释**：`拒答机制` 232 字单段包含“定义 / 八个字原则 / 阈值 / 调优”四个主题，问题只问“八个字”，rerank 分被其余主题拉低（实测 0.2903）；
2. **表格竖线碎片化**：`格式规范` 表格整块 274 字，行间以 `|` 分隔，问题“文件命名 / 几页”与表格行字面重合但语义被管道符稀释（实测 0.2247 / 0.5883）；
3. **跨节完整性缺口**：61 号题需要 ATS 与格式规范两块，固定切分把两节各自压成一块，Top-4 只进一块（覆盖率 0.5）。

目标：以**标题层级 + 块类型**驱动的结构化切分替换固定字数切分；子块检索、父块喂模型；原始 `data/` 文档零改动。

#### 6.14.2 块解析（`src/document/structured_splitter.py`）

按行扫描 Markdown，产出原子块：

| 块类型 | 识别规则 | 切分策略 |
|---|---|---|
| `heading` | `^(#{1,6})\s+(.+)$` | section 边界，不产出子块 |
| `code` | 行首 ``` 至闭合 ```（或 EOF） | 整块保留 |
| `table` | 连续 `\|` 行且包含分隔行 `---` | 整块保留；可转结构化文本 |
| `list` | 连续 `-` / `*` / `+` / `1.` 行（含缩进续行与空行） | 整块保留 |
| `paragraph` | 其余连续非空行 | 超 `split_child_max_chars` 才语义细切 |
| `hr` | `---` / `***` | 丢弃 |

#### 6.14.3 section 树与父块

- 标题栈维护 `(level, title)`；任意块的 `section` = 栈顶标题原文，`section_path` = 祖先链 `A > B > C`；
- 首个标题之前的内容归 `正文`；
- 每个**非空** section 生成一个父块：`parent_index` 按源文档顺序递增，`parent_id = f"{source}::{parent_index}"`，`parent_content` = section 原始 Markdown 全文（含表格/代码原貌）；
- 空 section（标题下直接跟子标题）不生成父块，不产生空切片。

#### 6.14.4 子块生成与元数据

- 每个原子块生成一个子块（不跨 section 合并）；
- 段落超长时按 `。！？；` 切句，按 `split_child_target_chars` 装箱；单句超 `split_child_max_chars` 再按 `，` 降级；重叠由 `split_child_overlap_chars` 控制（默认 0，避免把相邻主题重新拼回导致二次稀释）；
- 子块正文前缀 `【section】\n`（沿用 v0.4 主题锚点，避免短问题与长块主题漂移）；
- 元数据：`source`、`section`、`section_path`、`chunk_index`（源内递增）、`parent_id`、`parent_index`、`parent_content`、`block_type`、`line_start`、`line_end`；表格另存 `raw_content`（原始 Markdown 表）；
- `chunk_index` 由切分器直接产出；`indexer._with_chunk_index` 改为**按 source 分组**编号并保留既有 `chunk_index`，ID 仍为 `f"{source}::{chunk_index}"`，保证引用 popover 可按 (source, chunk_index) 精确取回子块。

#### 6.14.5 表格结构化文本

```
【格式规范】
表格：要素 | 规范
- 字体：中文：微软雅黑/思源黑体；英文：Calibri/Helvetica/Arial
- 字号：正文 10-11pt，标题 14-16pt
- 文件命名：`姓名_岗位_年份.pdf`（如：张三_后端开发_2026.pdf）
- 页数：应届生 ≤ 1页；1-5年经验 ≤ 2页；资深 ≤ 3页
```

- 表头作为列名，逐行输出 `- 列名：值；列名：值`；空单元格跳过；
- 表格仍是一个子块，**不会**按行拆成多个竖线片段；
- `raw_content` 保留原始表，引用核对时以原文为准。

#### 6.14.6 父块扩展（生成侧）

`expand_to_parent(doc)`：若 `parent_expansion_enabled` 且 `parent_content` 非空，返回 `page_content=parent_content` 的副本（metadata 不变）；否则原样返回。

`kb_node` 在 `format_docs` 前逐条扩展：

```python
docs = [expand_to_parent(d, config.parent_expansion_enabled) for d in docs]
```

- 不合并、不去重 → `format_docs` 的 `[n]` 与 `cite_sources` 使用的 `state["context"]` 下标仍一一对应；
- 引用卡仍显示子块 `section/chunk_index/line_start/line_end`，父块是子块超集，可溯源；
- 附件伪文档无 `parent_content`，行为不变。

#### 6.14.7 配置项（`Config`）

| 字段 | 默认 | 说明 |
|---|---|---|
| `structured_split_enabled` | `True` | 关闭回退旧递归切分 |
| `split_child_target_chars` | `150` | 段落装箱目标长度（问题句 + 定义句同块） |
| `split_child_max_chars` | `200` | 段落超过此值才细切；依据：语料 9 个多主题段落 225–289 字，其余 ≤179 字 |
| `split_child_overlap_chars` | `0` | 子块重叠字符数（默认不重叠） |
| `split_min_child_chars` | `100` | 小于此值的段落可与同节相邻段落合并（仅段落，不含表格/列表/代码） |
| `split_table_as_text` | `True` | 表格转结构化文本；关闭则保留 Markdown 表 |
| `parent_expansion_enabled` | `True` | 生成时用父块正文替换子块正文 |

#### 6.14.8 集成点

| 入口 | 变更 |
|---|---|
| `main.py cmd_build` | `structured_split_enabled` 时走 `split_documents_structured`，日志输出块数与参数 |
| `api/docs.py _split_and_add` | 上传/重索引统一结构化切分（多知识库仍记录原 `chunk_size` 字段，仅作展示） |
| `api/docs.py preview_split` | 预览走结构化切分，响应 `params` 增加新参数 |
| `tests/fixtures/clarify/build_demo_kb.py` | 演示库用结构化切分重建 |
| `agent/graph.py kb_node` | 父块扩展后再 `format_docs` |

#### 6.14.9 引用溯源边界

- 子块是真身：`chunk_index`、`line_start/line_end`、`section` 均来自源文件实际行；
- 表格子块的 `page_content` 是结构化文本，`raw_content` 是原表；`/api/docs/chunk` 返回 `page_content`，管理员可据 `line_start/line_end` 回源核对；
- 父块仅用于生成上下文，不写入 `state["context"]`，不产生“父块编号”这类不可核对的引用。

#### 6.14.10 验证

- 新增 `tests/test_structured_splitter.py`（标题边界 / 表格整块 / 列表代码整块 / 长段语义细切 / 父子块元数据 / 父块扩展 / 配置生效）；
- 指标与片段数见测试计划 §18、测试用例 §42、交接文档 §52。

#### 6.14.11 v1.23.0 阈值重标

| 参数 | 改前 | 改后 | 依据（89 题实测） |
|---|---|---|---|
| `rerank_refuse_threshold` | 0.50 | **0.39** | 负样本主体上界 0.3335（77 号 QPS 上限）、正样本低尾 0.4356（62 号），中点 0.385；区间 (0.3335, 0.4356) 内结果等价。0.50 与 0.39 拒答正确率同为 21/22（81 号 0.7924 只能靠能力边界，不靠阈值），但 0.50 多误伤 28/62 |
| `citation_min_score_ratio` | 1.0 | 1.0 | ratio=1.0 时正向题 67/67 保留正确 section；放宽只增加引用条数，不增加覆盖率；`prune_low_score` 的 `min(r,1.0)` 也保证 ratio 只能放宽不能收紧 |
| `hybrid_candidate_k` | 16 | 16 | 候选池召回在 12 已饱和（67/67），16 留余量；24/32 不增加召回，只增加重排噪声与成本 |
| `rrf_k` | 60 | 60 | 在 candidate_k=16 档，rrf_k=20/40/60/80 的池召回与 top4 召回完全相同 |

> 说明：0.39 不是为让 28/62 通过而选——该区间内任意取值结果一致；47（0.2764）若要过需降到 ≤0.28，会放行 0.3335 的负样本，违背“宁可少答、不可错答”，因此不降。

### 6.15 v1.23.1 时效锚词分话题 + get_weather 真实数据源（2026-11-06）

**问题取证**（qa_record id=365 + serve 日志 08:58:42–08:58:54）：「今天重庆两江新区天龙石路气怎么样」（笔误漏「天」字）→ 工具意图正则 `(天气|气温|下雨)` 未命中 → 知识库未命中转全网 → `web_search` 时效增强（v1.19.0）把「今天」判为时效问法后**无条件追加「赛果 比分 战报」锚词 + news 主题**——天气页非新闻，唯一召回为两江新区足球赛报道，模型如实标注「未查到天气，仅有比赛报道」。非天气话题同样受害：任何含「今天/最新」的非赛果问题都会被锚词带偏到体育新闻。

**目标**：① 锚词增强按话题区分，仅赛果类话题保留；② `get_weather` 从静态演示表升级为真实数据源（Open-Meteo），离线/失败降级演示表，保住 FR-038 离线口径。

#### 6.15.1 锚词分话题（`src/agent/tools.py`）

```python
_SCORE_TOPIC_RE = re.compile(
    r"(赛果|比分|战报|联赛|杯赛|锦标赛|小组赛|淘汰赛|决赛|半决赛|瑞士轮|"
    r"赛事|比赛|对阵|球队|电竞|S赛|世界杯|奥飞|NBA|英超|西甲|中超)"
)

def _is_score_topic(query: str) -> bool: ...
```

- `_is_score_topic` 命中 → 维持 v1.19.0 全量增强（news 主题 + days=2 + 12 条 + `exclude_terms` + 「赛果 比分 战报」锚词 + `_inject_recency_hint`）；
- 未命中（天气 / 新闻 / 一般时效问法）→ 仍走 **news + days=2 + 12 条**（时效召回保留），但**不追加锚词、不注入赛果提示**、`exclude_terms` 收窄为 `["前瞻", "预测"]`（赛果排除词是赛果语境专用）；
- `_RECENCY_QUERY_RE`（时效判定）**不变**——天气问句含「今天」仍享受时效窗口，问题只出在锚词。

#### 6.15.2 get_weather 真实数据源（Open-Meteo）

```python
_WEATHER_GEO: dict[str, tuple[float, float]] = {...}   # 演示城市 → (纬度, 经度)

def _fetch_open_meteo(lat: float, lon: float, timeout: float = 5.0) -> str | None: ...
```

| 项 | 口径 |
|---|---|
| 数据源 | `https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..&current=temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m&timezone=auto`——**免密钥**，不改 `.env`/密钥链 |
| 城市表 | `_WEATHER_GEO` 覆盖演示 5 城 + 重庆（29.56, 106.55）+ 两江新区（29.71, 106.55）；未收录城市回退现有「支持的城市」引导文案 |
| WMO code | 内置 `dict[int, str]` 映射中文天气现象（0 晴 / 1-3 多云 / 45,48 雾 / 51-57 毛毛雨 / 61-67 雨 / 71-77 雪 / 80-82 阵雨 / 95-99 雷阵雨） |
| 降级链 | 网络异常 / 超时 / 响应缺字段 → `logger.warning` 留痕 + **回落演示表**（在线失败不阻断，FR-026 口径）；离线模式（`cfg.offline`）**直接走演示表**，不发起请求——FR-038 全量离线可测不变 |
| 输出格式 | 与演示表同构：`{city}今日天气：{现象}，气温 {t}℃，{风}km/h，湿度 {h}%（数据源：Open-Meteo 实况）。`；失败降级输出与旧版完全一致，现有断言（`"支持的城市" in ...`）不动 |

#### 6.15.3 验证

- 新增 `tests/test_v1231_weather_anchor.py`：锚词分话题（赛果话题全量增强 / 天气话题无锚词 / exclude_terms 收窄）、`get_weather` 真实源 mock（正常 / 缺字段降级 / 异常降级 / 离线直用演示表）、重庆与两江新区可查、未知城市引导不变；
- 全量 pytest 回归 + `npm run build` 沿用 v1.23.0 结果（本轮未改前端）；
- 实跑验证：在线问「重庆两江新区今天天气怎么样」应路由 `get_weather` 并返回 Open-Meteo 实况。

> 签名：ZCode（AI 会话）· 用户拍板记录：方案 A（锚词分话题）+ 真实天气（Open-Meteo）+ 拒绝 C（笔误正则过拟合），2026-11-06。

### 6.16 v1.24.0 双覆盖率：候选 vs 可用（2026-11-06）

**问题**：`block_coverage` 只在 topN 候选上统计，真实上下文还要经过 `prune_low_score`（floor = 拒答阈值 × `citation_min_score_ratio`，且至少保留最高分 1 条）。候选里有、过滤后没有的必需块，旧指标仍记「覆盖」，导致 66.67% 这类数字被高估。

#### 6.16.1 `src/eval/completeness.py`

```python
def block_coverage(scored, required, top_n: int | None = None) -> dict: ...          # 候选覆盖率（原样保留）
def usable_block_coverage(scored, required, threshold: float,
                          ratio: float = 1.0, refused: bool = False) -> dict: ...     # 可用覆盖率（新增）
def coverage_rate(results: list[dict], key: str = "coverage") -> tuple[float, int]: ...  # key 可指定口径
```

| 函数 | 返回 | 说明 |
|---|---|---|
| `usable_block_coverage` | `{required, found, coverage, missing, kept, candidates}` | 先按 `prune_low_score(scored, threshold, ratio)` 过滤，再复用 `block_coverage`；`refused=True` 时视为 `kept=[]`（拒答路径 `context=[]`） |
| `coverage_rate` | `(宏平均, 题数)` | `key` 指定读哪个逐题字段；`coverage is None` 的题不入分母 |

- **零引用**：`prune_low_score` 对空列表原样返回，`kept=0`，可用覆盖率 0；
- **父子块重复**：`block_coverage` 内部已用 `(section, chunk_index)` 集合去重，重复片段不会把 `found` 抬过 `required`；
- **退化匹配**：`chunk_index` 缺失时仍按 section 命中（沿用 v1.22.1 行为）。

#### 6.16.2 `src/eval/metrics.py`

- `EvalReport` 保留 `coverage`（**候选覆盖率**，旧口径）与 `coverage_items`；新增 `usable_coverage: float` / `usable_coverage_items: int`；
- `_judge` 逐题写入 `candidate_coverage` 与 `usable_coverage`（未登记题均 `None`）；`refused` 由既有阈值判定传入 `usable_block_coverage`；
- `run_eval` 用 `coverage_rate(results, key="candidate_coverage")` 与 `coverage_rate(results, key="usable_coverage")` 分别聚合；
- `summary()` 同时输出两个口径；`print_report` 对登记题打印 `候选 f/r | 可用 f/r（保留 k/候选 c）`。

**验收**：89 题同一模型（bge-m3 + bge-reranker-v2-m3）、同一阈值 0.39 下，两口径并列输出；数据落 `docs/审查-review/v1.24.0-dual-coverage/`。

### 6.17 v1.24.0 重排补偿：仅表格块拼 section_path（2026-11-06）

#### 6.17.1 `src/retrieval/hybrid.py`

```python
def _rerank_text(doc: Document, cfg) -> str:
    """仅 table 块返回 f"路径：{section_path}\n{page_content}"，其余返回原文。"""
```

- `rerank` 的 `documents` 字段改为 `[_rerank_text(d, cfg) for d in docs]`；
- 返回值仍映射 `docs[r["index"]]`（原始 Document），前缀不会进入 `context` / 引用明细 / `page_content`；
- 配置 `rerank_section_prefix_enabled`（`src/config.py`，默认 `True`）；关闭时 `_rerank_text` 直接返回原文，行为与 v1.23.0 完全一致。

#### 6.17.2 判据与结论

- **有效性判据**（实验前写定）：目标题（47/61/62/68）的必需块分数提升并跨过 0.39；同时 ≥10 道对照题（强正 / 临界正 / 负）的 Top-1 变化 ≤0.004（视为服务端噪声），负样本不得越阈。
- **全块拼路径：无效，不落地**。77 号 0.3327→0.4019 越阈；14 号 0.6674→0.5775（-0.0899）。
- **仅表格块拼路径：有效，落地**。47 0.2764→0.8362、62 0.4356→0.9061；61 0.0824→0.0841（仍拒）；68 的 `格式规范#8` 0.1788→0.3852（仍差 0.0048 未过阈）；77 0.3327→0.3365 仍拒；81 0.7110 不变；对照变化最大 -0.0019。
- 实验设置 `top_n=32`（候选池），生产 `top_k=4`，绝对值不可跨设置比较；同一实验内 A/B/C 同池，相对结论有效。

#### 6.17.3 验证

- `tests/test_hybrid.py::test_rerank_text_prefixes_table_only`、`test_rerank_uses_prefixed_text_but_returns_original`（monkeypatch `requests.post`，断言 payload 含前缀且返回原文）；
- 全量 89 题：命中率 97.01%→98.51%（47 修复），拒答正确率 95.45% 不变，候选覆盖率 66.67%→79.17%，可用覆盖率 54.17% 不变。

### 6.18 v1.24.0 拒答多信号合议（2026-11-06）

#### 6.18.1 `src/guard/refuse.py`

```python
def scope_attribute(question, attributes) -> str | None: ...          # 「支持类」问法 + 维度词
def _scope_terms(question, attribute) -> list[str]: ...               # 去掉维度词/停用词后的主题词（jieba）
def scope_attribute_miss(question, scored, cfg) -> dict: ...          # {hit, attribute, grounding, terms, reason}
def should_refuse_multi(question, scored, threshold, cfg) -> tuple[bool, dict]: ...
```

`should_refuse_multi` 顺序：

1. `should_refuse(max_score, threshold)` → `by=score`（基础阈值，最高优先级）；
2. 开关关闭 → `by=disabled`；
3. `max_score >= refuse_scope_max_score`（默认 0.95）→ `by=high_confidence`；
4. `scope_attribute_miss` 命中 → `by=scope_miss`；
5. 否则 `by=none`。

审计字段：`max_score`、`same_section`、`attribute`、`grounding`、`grounding_terms`、`reason`。`same_section` **只入审计、不参与判定**。

#### 6.18.2 门槛推导（89 题实测，`v1.24.0-multi-signal/signals.json`）

| 参数 | 取值 | 推导 |
|---|---|---|
| `refuse_scope_max_score` | 0.95 | 67 道正向中 42 道 Top-1 ≥0.95；81 为 0.7903，位于带外。上限设 0.95 可保证规则永远不会推翻一个已接近满分的高置信回答 |
| `refuse_scope_grounding_min` | 0.5 | 81 的其余主题词覆盖 = 0.75（「知识库 / 文档」均在证据中）；正向中覆盖 <0.5 的 7 道（14/15/42/50/61/64/65）均不含维度词，规则不触发 |
| 维度词表 | 语言/语种/租户/多租户/安全认证/认证/移动端/APP/QPS/并发/私有化/国产化/插件/SDK/价格/费用/计费 | 逐条取自 22 道负向题中「知识库确实未收录的能力维度」；「文档格式」是已收录维度，故意不入表 |
| 基础阈值 | 0.39 | 沿用 v1.23.0，不因 81 调整；77 等远域负例仍由它拦截 |

**被否决的信号**：

- `same_section`：81 = 2/4，正向最小值 = 1，重叠；
- Top-1/Top-2 gap：81 = 0.0747，正向存在接近 0 的样本，重叠；
- 可用覆盖率：拒答发生在 `prune_low_score` 之前，用「过滤后覆盖率」判拒答是循环论证。

#### 6.18.3 接入点 `src/agent/graph.py`

- `State` 新增 `scope_refuse: bool`；
- 位置：`classify_node` 的 kb 分支内、V-01 内部问题判定之后、`prune_low_score` 之前；澄清（clarify）在此之前的意图路由阶段已完成，故不受影响；
- 命中返回 `{"route": "refuse", "context": [], "scope_refuse": True}`，沿用 `REFUSAL_MESSAGE`；
- 附件 / `@` 限定（`attachments` / `mentions`）时跳过该判定，避免附件场景被误拒。

#### 6.18.4 验证

- `tests/test_v1203_audit_fixes.py` 新增 9 条：维度词抽取、81 合议拒答、维度词已出现不拒、已收录维度不拒、高置信带豁免、无主题词不拒、开关回退、基础阈值仍接管远域负例；
- 全量 89：拒答 22/22=100%（81 `by=scope_miss`）；正向 66/67=98.51%，仅 61 仍误拒（0.0843，既有问题）；零新增误伤。

### 6.16 v1.23.2 get_weather 全国地区支持（2026-11-06）

**问题**：v1.23.1 的 `_WEATHER_GEO` 仅 7 键（演示 5 城 + 重庆 3 形态），问「成都天气」「九龙坡区天气」回答「不支持」。用户要求覆盖中国所有地区。

**地理编码取数验证**（写码前实测）：

| 候选源 | 实测结论 |
|---|---|
| Open-Meteo Geocoding（中文） | 地级市可用（成都/乌鲁木齐命中），**区县级大量缺失**（两江新区/垫江县/九龙坡区均无结果），拼音查「九龙坡」返回云南同名镇、「腾冲」返回广东——**误配率高，不可作唯一源** |
| Nominatim (OSM) | 连续 5 次请求全部超时，不可用 |
| 高德/百度 | 需 API key，违背零密钥口径 |
| **AreaCity ok_geo.csv**（GitHub 公开数据，省市区三级 3635 行） | **离线内置**：提取 deep≤2 且坐标非 EMPTY 的 **3257 条**（34 省 + 392 市 + 3209 区县中的有效项）→ `data/cn_geo.json`（289 KB） |

#### 6.16.1 数据文件 `data/cn_geo.json`

```json
[{"n": "两江新区", "p": "重庆市重庆城区两江新区", "lat": 29.6427, "lon": 106.566, "d": 2}, ...]
```

- `n` 名称 / `p` 全路径（省市区连接，用于消歧与展示）/ `d` 层级（0 省 1 市 2 区县）；
- 来源 `xiangyuecn/AreaCity-JsSpider-StatsGov` release 2025.251231.260403，版权口径见其仓库（数据源高德，开放使用）；
- 台港澳 378 条坐标为 EMPTY，未收录（如实边界，提示「暂未覆盖港澳台」）。

#### 6.16.2 解析与消歧（`src/agent/tools.py`）

```python
_GEO_TABLE: list[dict] | None  # 模块级懒加载缓存

def _load_geo_table() -> list[dict] | None: ...
def _normalize_region_name(city: str) -> str: ...      # 「重庆市」→「重庆」、「XX区/县/市」后缀剥离重试
def _resolve_region(city: str) -> tuple[str, float, float] | None: ...
```

| 项 | 口径 |
|---|---|
| 查找顺序 | ① 精确 `n` 匹配（含 `_normalize_region_name` 剥后缀重试）→ ② 全路径 `p` 包含匹配（「重庆市南岸区」）→ ③ 前缀匹配（用户少打字） |
| 同名消歧 | 命中多条时：优先 `d=1`（地级市，如「南山区」默认深圳不是鹤岗）→ 同层级取路径较常见者（列表第一条），**回答里带全路径**（「广东省深圳市南山区」）让用户可辨别 |
| 文件读取 | 路径**限定 `cfg.data_dir_abs`**（复用 `/api/docs/{source}/file` 的路径限定口径），文件缺失/损坏 → 返回 None，降级原 `_WEATHER_GEO` 7 键 |
| 降级链 | 表未命中 → 引导文案（列示例城市，不再是固定 7 城清单）；表命中但 Open-Meteo 失败 → 演示表有该市则回演示串，否则「天气服务暂不可用」 |
| 离线模式 | FR-038 不变：不发请求，演示表命中则回演示串，未命中回引导 |
| 缓存 | 模块级 `_GEO_TABLE` 懒加载一次（289 KB JSON，~3000 行线性查找，微秒级） |

#### 6.16.3 验证

- 新增 `tests/test_v1232_weather_nationwide.py`：成都/深圳南山区/两江新区/垫江县命中；同名消歧（南山区→深圳）；剥后缀（「成都市」→成都）；表文件缺失降级 7 键；Open-Meteo 失败降级；离线不发请求；全路径出现在回答中；
- 全量 pytest 回归；实跑：成都 / 九龙坡区 / 乌鲁木齐 / 哈尔滨四地实况。

> 签名：ZCode（AI 会话）· 用户拍板记录：「工具不能查询中国所有地区的天气，请优化」→ 全量离线坐标表方案（不用需密钥的高德/百度，不用误配率高的 Open-Meteo 中文地理编码），2026-11-06。

### 6.17 v1.23.3 工具完整性补齐（现有修复 + 三新工具，2026-11-06）

**背景**：工具清点（§55 后用户问询）确认——现有 7 注册工具中 `query_employee` 为静态 4 人演示表、计算器 MCP 未被默认智能体装载；对照主流 AI 产品标准工具集，缺**日期运算 / 汇率查询 / 单位换算**三类常见能力。用户拍板四项全做。

#### 6.17.1 query_employee 真实化（演示表 → SQLite）

```python
def _load_employees() -> list[dict]  # 读 employee 表（cfg.db_path_abs），异常回退 _EMPLOYEES
```

- 新表 `employee`（v1.23.3 迁移，`PRAGMA user_version` 不动、用 `CREATE TABLE IF NOT EXISTS`）：`id / name UNIQUE / department / title / extension / mobile / email / created_at`；
- 种子：原 4 人（张伟/李娜/王强/赵敏）迁入 + 静态表保留作离线降级；
- 工具逻辑：读库 → 命中返回（含 mobile/email 字段，演示表没有的如实「资料未给出」）→ 未命中列出现有成员；**表空/库异常 → 回退静态表**（FR-026）；
- 维护口径：本轮不加管理端 CRUD 页（避免扩需求），后续拍板可做。

#### 6.17.2 计算器 MCP 启用（不新增代码）

- 种子 `seed_version=8`：数据分析师 `mcp_servers` 追加 `{"service_id": 3}`（SSE 计算器服务已在注册表且 enabled=1）；
- 仅追加不清空（对齐 v1.20.1 口径）；用户改过的智能体不动；
- 服务进程 `mcp_calc_server.py` 需手动启动（README 补一行说明）。

#### 6.17.3 三新工具（`src/agent/tools.py`）

| 工具 | 签名 | 数据源 | 关键口径 |
|---|---|---|---|
| `date_calc` | `(op: str, date: str = "", days: int = 0)` | 纯离线 `datetime` | op ∈ `today / diff / add / weekday`；date 支持 `YYYY-MM-DD` / `YYYYMMDD` / `YYYY年M月D日`；diff 返回天数；add 返回新日期+星期；全部离线可测 |
| `exchange_rate` | `(base: str = "USD", target: str = "CNY", amount: float = 1.0)` | open.er-api.com（免密钥，每日更新） | 在线直取 `rates[target]` × amount；网络失败**如实报错不编数**（FR-026 口径，无演示降级——汇率给错比不给更糟）；支持 160+ 币种代码，非法代码由 API 报错透传 |
| `unit_convert` | `(value: float, from_unit: str, to_unit: str)` | 纯离线换算表 | 长度（mm/cm/m/km/inch/ft/mile/里）/ 重量（mg/g/kg/t/oz/lb/斤）/ 温度（C/F/K 三向公式）/ 面积（㎡/km²/亩/hectare）/ 数据（B/KB/MB/GB/TB 1024 进制）；未知单位返回支持清单 |

#### 6.17.4 注册与路由同步

- `TOOL_REGISTRY` / `TOOL_CATALOG` 各 +3；意图正则：`date_calc ← (日期|几号|星期|多少天|几天后|相差)`、`exchange_rate ← (汇率|换算成美元|换多少人民币|外汇)`、`unit_convert ← (换算|等于多少|公斤|磅|英寸|英尺|华氏|摄氏)`；
- `get_weather` 目录描述已同步全国口径（上轮补丁）；
- 回归保护：`is_tool_intent` 按可用工具集过滤（未勾选不触发）——三新工具默认只装配给数据分析师种子 + 用户可勾选。

#### 6.17.5 验证

- 新增 `tests/test_v1233_tool_completion.py`：employee 读库/降级、date_calc 四 op 全覆盖（含非法输入）、exchange_rate mock 成功/失败、unit_convert 五族换算（温度三向边界 -40C=F）、意图正则命中/不误伤；
- 全量 pytest 回归 + 实跑：员工查询（真实库）、日期差、汇率 USD→CNY、100 磅=公斤、计算器 MCP 经数据分析师路由。

> 签名：ZCode（AI 会话）· 用户拍板记录：四项全选（修复现有 + 日期运算 + 汇率 + 单位换算），2026-11-06。

### 6.20 v1.27.0 可答性判定（FR-050）

**目标**：在「已有检索结果、准备作答」处增加证据可答性闸门，解决 H1–H10「话题相关但答案槽缺失」的照常作答问题。

#### 6.20.1 模块与接口

| 项 | 内容 |
|---|---|
| 模块 | `src/qa/answerability.py`（新增） |
| `build_evidence(scored, k=3, cap=650)` | 取前 k 条 `(Document, score)`，单条截断 cap 字，拼成判定证据；只给判定器看，不进最终上下文 |
| `parse_verdict(text)` | 解析 `{"answerable","missing"}`；不可解析返回 `None` |
| `judge_answerability(question, scored, cfg, model=None)` | 关闭/离线/无证据 → `None`；异常/超时/解析失败 → `None`；成功 → `{"answerable","missing","latency_ms","input_tokens","output_tokens"}` |
| `_build_model(cfg)` | 带 `/` 走 SiliconFlow `ChatOpenAI`（temperature=0、max_tokens=48、timeout=3s）；不带 `/` 走 `get_chat_model`（deepseek 对照）；**进程内按 (模型, base_url, key, 预算) 缓存实例**，避免每次重建 httpx 客户端重复 TLS 握手 |
| 提示词 | `JUDGE_SYSTEM_PROMPT`：先判 A/B/C 类型，再按类型规则判；补「计数题逐字数」「指认题同义表述」两条通用规则；边界偏可答 |

#### 6.20.2 编排接入（`src/agent/graph.py`）

```
classify_node → route_decision
  ├─ kb → answerability_node ─┬─ 不可答 → refuse_node（ANSWERABILITY_MESSAGE）
  │                           └─ 可答/None → kb_node → audit
  ├─ casual / fallback / refuse / tools / clarify → （原路径不变）
```

- `State` 新增 `answerability_refuse: bool`；
- `answerability_node`：`answerability_enabled` 关闭、`offline`、附件在场、`context` 为空 → 直接 `{}`；否则调用判定，不可答 → `{"route":"refuse","context":[],"answerability_refuse":True}`；
- `refuse_node` 新增分支：`answerability_refuse` → `ANSWERABILITY_MESSAGE`（检索到相关内容但缺具体信息，建议更具体问法/联系管理员）；
- 条件边：`answerability_node → refuse_node`（不可答）或 `→ kb_node`（其余）。

#### 6.20.3 评测口径接入（`src/eval/metrics.py`）

改写之后、`if item.expect_refusal` 之前：仅当 `not refused` 时调用判定；不可答 → `refused=True`、`refuse_signal={"by":"answerability","missing":...,"judge_ms":...}`；返回 dict 增加 `answerability` 字段。评测与聊天链路同源，避免「线上拒、评测不拒」。

#### 6.20.4 配置项（`src/config.py`）

| 配置 | 默认 | 说明 |
|---|---|---|
| `answerability_enabled` | `True` | 关闭即完全回退 v1.26.0 |
| `answerability_model` | `Qwen/Qwen2.5-14B-Instruct` | 含 `/` 走 SiliconFlow，否则走 `get_chat_model` |
| `answerability_timeout_s` | `3.0` | 超时按「不拒」降级 |
| `answerability_max_tokens` | `48` | 只输出一行 JSON |
| `answerability_evidence_k` | `3` | 判定最多看 3 条片段 |
| `answerability_evidence_chars` | `650` | 单条截断，覆盖父块，避免截断答案 |

#### 6.20.5 并行与延迟治理

判定位于检索/rerank/查询改写之后、生成之前，**没有可并行的有效对象**：生成必须等判定结论，检索已完成且无其他独立准备步骤。因此只能从判定自身压缩：

1. 小模型 + `max_tokens=48` + temperature=0；
2. 提示词压到约 700 字，证据只取 3 条；
3. 进程内复用 `ChatOpenAI`（去掉每请求 TLS 握手）；
4. 硬超时 3s，超时降级不拒，避免尾延迟拖垮端到端。

实测：判定 p50 489ms / p95 663ms；端到端 p50 944→1511ms（+567ms），配对增量 p50 430ms（全量）/478ms（仅判定题）；额外 token 输入均 778、输出均 9.8。

#### 6.20.6 失败与回退

| 场景 | 行为 |
|---|---|
| 开关关闭 / 离线 | 不调用，保持 v1.26.0 行为 |
| 附件在场 | 豁免，直接用附件上下文作答 |
| 超时 / 异常 / 非 JSON | `None` → 维持现状作答（降级不拒） |
| 判定不可答 | 走 `refuse_node`，文案说明「有相关内容但缺具体信息」 |

### 6.19 v1.26.0 知识库查询改写门禁（FR-048）

#### 6.19.1 模块与职责边界

新增 `src/qa/query_expand.py`，与既有 `agent.rewrite_node`（多轮指代消解）职责分离：

| 模块 | 触发时机 | 作用 |
|---|---|---|
| `agent.rewrite_node` | 每轮问答前 | 用会话历史补全指代（「它/那个」→ 实体），产出主链路 query |
| `qa/query_expand.py` | **仅基础检索判定拒答后** | 把问句换成「主题＋要求」的文档式问法，再检索一次；不写回会话、不改上下文 |

#### 6.19.2 调用链与插入位置

```
classify_node
  ├─ V-01 内部组织问题 → refuse（不扩展）
  ├─ 严格库 / mixed 转 web / 检索恒空 → 各自分支（不扩展）
  ├─ clarify 判定 → clarify（不扩展）
  ├─ 基础检索 + should_refuse_multi
  │    └─ refused=True 且 query_expand_enabled 且无附件且无 @mention
  │         → expand_and_retrieve(question, hybrid_retrieve 绑定闭包)
  │         → 改写句重新 should_refuse_multi
  │              ├─ 未拒 → route=kb，context=prune_low_score(改写检索结果)
  │              └─ 仍拒 → 维持原拒答/兜底
  └─ 兜底日志
```

显式豁免：`attachment_docs` 非空、`mentions` 非空。二者表示用户已指定检索范围，改写会破坏范围约束。

#### 6.19.3 接口

```python
expand_query(question: str, cfg, model=None) -> str | None
expand_and_retrieve(question: str, retrieve, cfg, model=None)
    -> tuple[str, list[tuple[Document, float]], str] | None
```

- `retrieve: (query) -> (scored, metric)`：由调用方绑定 `collection / hybrid_ctx / visible / collections`，保证**只有 query 被替换**；
- 返回 `None` 表示不扩展（开关关闭/离线/异常/空/超长/等价）。

#### 6.19.4 配置

| 配置 | 默认 | 说明 |
|---|---|---|
| `query_expand_enabled` | `True` | `False` 完全回退 v1.25.0 行为 |
| `query_expand_timeout_s` | `8.0` | 改写模型超时；`get_chat_model` 支持 `overrides["timeout"]` |
| `query_expand_max_chars` | `120` | 改写输出上限，超长视为不可用 |

#### 6.19.5 降级、引用与上下文一致性

- 改写模型异常/超时 → `None`，原链路照常拒答，不阻断可用性；
- 改写只进检索请求：`Document` 仍是库内原始块，引用编号与出处指向真实被使用片段；
- 扩展词不写入 `context`、不写入会话消息、不影响 `citation_min_score_ratio` 过滤；
- 二次判定沿用同一 `should_refuse_multi` 与阈值，不新增/下调任何判据。

#### 6.19.6 评测同口径

`src/eval/metrics.py::_judge`：基础检索判定拒答且 `query_expand_enabled` 时，按与 chat 相同的 `expand_and_retrieve` 重检索；仅当改写后不再拒答才替换 `scored/metric/threshold/refused/refuse_signal` 并重算 `max_score`；异常按基础检索结果计。

#### 6.19.7 验证

- `tests/test_v1260_query_expand.py` 14 条（开关/离线/异常/清洗/超长/等价/参数透传/图路由抬升/关闭回退）；
- 109 题 × A/B/C/D 实验与 89 题在线评测数据落 `docs/审查-review/v1.26.0-query-rewrite/`；
- 全量回归：pytest 458 passed、build 1.13s、E2E 18 passed。

### 6.18 v1.23.4 python_repl 代码执行工具（沙箱子进程，2026-11-06）

**背景**：工具全景清点（§56）后用户追问「代码解释器/执行呢」——对照 ChatGPT Advanced Data Analysis 等产品的标配能力，当前仅有四则 calc（MCP）。拍板记录：AskUserQuestion 超时未响应，按推荐方案 A（本地沙箱子进程）实施——毕设演示够用、纯离线可测、无需额外服务进程；方案 B（并入计算器 MCP）与 C（论文展望）记入本文档备查。

#### 6.18.1 签名与安全闸（`src/agent/tools.py`）

```python
PY_SANDBOX_WHITELIST: tuple[str, ...] = ("math", "statistics", "datetime",
    "json", "re", "random", "decimal", "fractions", "itertools",
    "functools", "collections", "string", "textwrap", "unicodedata")

def python_repl(code: str) -> str
```

| 闸 | 口径 |
|---|---|
| 静态检查 | `ast.parse` 后遍历：禁止 `import` 白名单外模块（含 `import a.b` 与 `from a import b`）、禁止 `open/eval/exec/compile/__import__/input/input` 调用、禁止 `os/system/subprocess/ socket/urllib/requests/pathlib/shutil` 等危险名出现于任何 Name/Attribute；违规返回原因不执行 |
| 执行隔离 | `subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, timeout=5)`——`-I` 隔离模式（无 site-packages 用户路径、无环境注入）；stdout+stderr 合并返回，截断 4000 字符 |
| 超时 | 5 秒（`subprocess.TimeoutExpired` → 友好提示） |
| 网络 | 无网络禁用需求——白名单模块全离线；`urllib` 等已被静态闸 + `-I` 双重拦 |
| stdout | 代码末尾必须有 `print(...)` 才有输出；无输出时提示（对齐 ChatGPT REPL 语义：REPL 的值需显式打印） |
| 表达式兜底 | 代码无 print 且整体是单个表达式时自动补 `print`（用户问「2**100 是多少」直接出结果） |
| 返回格式 | `【代码执行结果】\n{output}`；异常带 stderr 末 5 行 |

#### 6.18.2 注册与路由

- `TOOL_REGISTRY` / `TOOL_CATALOG` + `python_repl`；意图正则 `"(写.{0,6}(代码|脚本|程序)|运行.{0,6}(代码|脚本|python)|执行.{0,6}(代码|python)|用\s*python|python\s*(代码|脚本)|算.{0,8}(次方|阶乘|斐波那契|素数|质数)|编写.{0,6}(函数|算法))"`（IGNORECASE）；
- 种子 v8 已装数据分析师——`python_repl` 由用户在智能体管理勾选装载（本轮不再动种子，v8 已发布）。

#### 6.18.3 验证

- 新增 `tests/test_v1234_python_repl.py`：合法执行（math/字符串/列表）、白名单外 import 拒绝、危险调用拒绝（open/os/socket）、超时、无 print 单表达式兜底、输出截断、意图命中/不误伤、注册同步；全部离线（子进程执行本地代码）；
- 全量 pytest 回归 + 实跑：阶乘/素数/字符串反转三例。

> 签名：ZCode（AI 会话）· 用户拍板记录：AskUserQuestion 未响应，按预置推荐方案 A 实施，2026-11-06。

### 6.21 v1.41.0 发布授权统一（`src/document/visibility.py`）

> 口径声明：本节只回填 v1.41.0，**v1.29–v1.40 未逐条回填**。

| 函数（`src/document/visibility.py`） | 实际签名 | 职责 |
|---|---|---|
| `_norm` | `(source: str) -> str` | 反斜杠转 `/` 并去首尾空白，保证策略清单与 `doc_visibility` 的 source 匹配一致 |
| `load_policy` | `(data_dir: str \| Path \| None) -> list[str]` | 读取 `data/visibility-policy.json`（`POLICY_FILENAME`）的 `unpublished` 列表；缺失/损坏 → 空列表（= 全部发布） |
| `should_publish` | `(source: str, data_dir: str \| Path \| None) -> bool` | 精确 source 或 `目录/` 前缀命中 `unpublished` → False |
| `apply_visibility` | `(db_path, source, published: bool = True, role: str = ROLE) -> bool` | **唯一写入点**：`True` 写 `doc_visibility(source, role)`，`False` 删该行；返回最终可见性 |
| `is_published` | `(db_path, source, role: str = ROLE) -> bool` | 发布态判定 = `source ∈ get_visibility(db_path, role)`（表无 `published` 列） |
| `publish_on_ingest` | `(db_path, source, data_dir=None, published: bool \| None = None) -> bool` | 入库后统一授权动作；`published=None` 时按策略判定，显式布尔则强制发布/撤回 |
| `publish_sources` | `(db_path, sources: list[str], data_dir=None, published=None) -> dict[str, bool]` | 批量入库授权（CLI build 用），返回 `{source: 是否发布}` |

- **端点语义**：`POST /api/spaces/{key}/docs/{source:path}/visibility` 把文档放入 `{key}` 空间，`DELETE` 从该空间移出；`spaces.py::_apply_visibility` 调 `publish_on_ingest(..., published=(key == "shared"))`——**`key=shared` 时 POST = 发布、DELETE = 撤回；`key=private` 时相反**。写入不直接操作表。
- **`ROLE` 常量**：`ROLE = "employee"`，即授权行固定写 `role='employee'`。
- **不改项**：`doc_visibility` 表结构（`id/source/role`）、检索三通道过滤、`rerank_refuse_threshold=0.39` 均不变。

### 6.22 v1.42.0 评测双口径（`src/eval/metrics.py`）

> 口径声明：本节只回填 v1.42.0，**v1.29–v1.40 未逐条回填**。

| 元素 | 设计 |
|---|---|
| `EvalItem.source` | 条目新增来源标注字段；无 `source` 时严格判据记 `NA` |
| `_judge` | 返回值在原有 `passed` 之外并列 `strict_hit` / `strict_passed`；**宽松判据 `passed` 不变** |
| `EvalReport.strict_hit_rate` / `strict_items` | 严格判据聚合，仅对可严格判定项统计，宽松判据指标并行保留 |
| `strict_hit_rate(items, results)` | 独立计算函数，供报告与脚本复用 |
| `print_report` | 每题输出 `[宽松判据 PASS/FAIL \| 严格判据 PASS/FAIL/NA]` 两列 |
| 接口层 | `POST /api/eval-sets/{id}/run` 与 `/api/eval-tasks/*` 顶层**未透出** `strict_hit_rate`，`details[]` 内已含 `strict_hit` / `strict_passed`；按现状登记为**遗留**，不改 API 契约 |

---

## 7 v1.28.0 观测与工程完备性设计（FR-049 ~ FR-052，2026-11-06）

### 7.1 分段计时模块 `src/obs/timing.py`

**设计目标**：不侵入业务语义、关闭时零开销、可跨线程（评测线程池）传递。

| 元素 | 设计 |
|---|---|
| 段名 | `SEGMENTS = ("rewrite","expand","retrieve","fuse","rerank","answerability","generate")`，常量唯一来源 |
| 上下文 | `contextvars.ContextVar[_Trace]`；`start_trace(kind, question)` 创建并 set，`current()` 取当前 trace，`reset()` 还原 token |
| 计时 | `Trace.count(name)` 用 `perf_counter` 起算，返回 stop 函数；`Trace.add(name, ms)` 直接累加（用于 `finally` 兜底） |
| 同名累加 | `segments[name] = segments.get(name,0)+ms`；查询扩展跑两遍检索时 retrieve/rerank 自然累加 |
| 收口 | `finish(route, path, calls, tokens)` 计算 `total_ms` 并调用 `_append_jsonl`；`timing_enabled=false` 时整条链路直接 return |
| 落盘 | `logs/timing.jsonl`，`ensure_ascii=False`；写失败仅告警不抛出（观测不能影响主流程） |
| 读取 | `recent(limit)` / `find(request_id)` 从 JSONL 反序列化；`stats(records)` 计算每段 `n/p50/p95/max/mean` + `_total`，百分位用最近秩法 |
| 并发 | 线程池任务各自 `start_trace`（contextvars 在线程池中默认不继承，需显式 start）；写文件加锁 |

**埋点位置**（`src/agent/graph.py` / `src/retrieval/hybrid.py` / `src/eval/metrics.py`）：

| 段 | 位置 | 备注 |
|---|---|---|
| rewrite | `rewrite_node` 调模型前后 | 首轮透传 → 0ms |
| expand | `graph` 查询扩展分支 `finally` | 含第二次完整检索 |
| retrieve / fuse / rerank | `hybrid_retrieve` 三个分支 | 仅 `current() is not None` 才计时 |
| answerability | `answerability_node`、`_judge` | 两处口径一致 |
| generate | `kb_node` 的 `stream_answer_safe` 前后 | 仅问答路径有 |

### 7.2 计时查询 API `src/api/timings.py`

```
GET /api/timings?limit=50              → {"records":[...], "count":n}
GET /api/timings/stats?limit=500       → {"stats":{"retrieve":{n,p50,p95,max,mean},...,"_total":{...}}}
GET /api/timings/{request_id}          → {"record":{...}} 或 404
```

全部 `Depends(require_admin)`；`limit` 上限做钳制（防一次读爆内存）。

### 7.3 评测异步任务 `src/api/eval_tasks.py`

**状态机**：`queued → running → done | failed`

```
POST /api/eval-sets/{id}/run-async
   ├─ 校验评测集存在 / 可访问（与同步接口同一函数）
   ├─ 构造 EvalItem 列表（同序，保证与同步版同题）
   ├─ EvalTask(task_id=uuid4.hex, status="queued", total=len(items))
   ├─ _EXECUTOR.submit(_run_job, task, items, collection, cfg)
   └─ return {"task_id", "status","total"}
_run_job:
   ├─ task.status="running"; started_at=now
   ├─ run_eval(items, collection, cfg, progress_cb=_tick)   # _tick 更新 completed
   ├─ task.result = {"hit_rate","refusal_accuracy","total","details"}
   └─ task.status="done"; finished_at=now    （异常 → status="failed", error=str）
```

- 注册表：模块级 `_TASKS: dict[str, EvalTask]` + `_LOCK`；`_prune(cfg)` 在每次读写前惰性清理超 TTL 的终态任务。
- 线程池：惰性单例，`max_workers=cfg.eval_task_max_workers`，`thread_name_prefix="eval-task"`。
- 结果同构保证：直接把 `run_eval` 的返回值塞进 `task.result`，不做任何二次加工或重排序。
- 边界：进程内存储，重启丢失；单进程多 worker 部署时任务不可跨 worker 查询（本轮为单实例部署，已记入交接）。

### 7.4 启动期配置校验 `src/config.py`

```
class ConfigError(RuntimeError): ...

def validate_config(cfg, require_keys=True) -> None:
    # 1) 在线且 require_keys：DEEPSEEK_API_KEY / SILICONFLOW_API_KEY 非空
    # 2) 枚举：retrieval_mode ∈ {"hybrid","vector"}
    # 3) 区间：top_k≥1, chunk_size≥1, 0≤chunk_overlap<chunk_size,
    #          refuse_threshold/rerank_refuse_threshold ∈ [0,1],
    #          hybrid_candidate_k≥1, rrf_k≥1,
    #          query_expand_timeout_s>0, query_expand_max_tokens≥16,
    #          eval_task_max_workers≥1, eval_task_ttl_hours≥1
    # 4) 非空：persist_dir / db_path / timing_log_path / collection_name
    # 任一失败 → raise ConfigError("字段=值，期望 ...")
```

调用点：
- `src/api/app.py` lifespan：`validate_config(load_config(offline=False), require_keys=not KB_ALLOW_OFFLINE); cfg = get_cfg(); start_scheduler(cfg)`——失败直接拒绝启动。
  - 必须校验「在线配置」：`get_cfg()` 在缺密钥时会静默降级离线（v1.x 既有行为），若只校验 `get_cfg()` 的返回值，缺密钥永远发现不了。
  - `KB_ALLOW_OFFLINE=1` 仅用于 pytest / 纯离线演示（`tests/conftest.py` 统一设置）；此时跳过密钥必填，数值/枚举校验仍执行。
- `src/main.py`：`need_keys = args.mode not in ("user","cleanup-sessions") and not cfg.offline`；失败 `sys.exit("[启动检查] ...")`。

实测（真实启动进程）：
- 无 `.env` 且密钥为空 → `config.ConfigError: 配置校验失败：- DEEPSEEK_API_KEY 未配置（在线模式生成模型必需）- SILICONFLOW_API_KEY 未配置（在线模式向量化/重排必需）` + `ERROR: Application startup failed. Exiting.`
- venv 直启（`.venv\Scripts\python.exe -m uvicorn api.app:app --app-dir src`）不带密钥 → 同上，进程立即退出。（v1.28.0 的 `docker run` 实测随 v1.35.0 移除部署形态，仅作历史留痕。）

### 7.5 本地部署拓扑与 CI（v1.35.0）

```
┌──────────────── browser ────────────────┐
│  http://127.0.0.1:8000（同源）           │
└───────────────┬────────────────────────┘
                │  HTTP/JSON + SSE（/api/*）
┌───────────────▼──────────────────────────────┐
│ uvicorn（.venv\Scripts\python.exe）           │
│  api.app:app --app-dir src --port 8000       │
│  ├─ SPAStaticFiles：frontend/dist + history  │
│  └─ /api/*：REST + SSE（无反向代理）          │
│  数据：chroma_db / app.db / logs / data       │
└───────────────────────────────────────────────┘
```

- 启动器：`scripts/start-local.ps1`——密钥检查（`.env` 或系统环境变量，模板占位值视为未配置）→ 端口占用检查 → `npm run build` → `Start-Process` 起 uvicorn → 轮询 `/api/health` 至就绪；stdout/stderr → `logs/local-server.out.log` / `.err.log`，PID → `logs/local-server.pid`；`-Stop` / `-Logs` / `-Port` / `-SkipBuild`。
- 密钥：仅 `.env`（`load_dotenv` 不覆盖已有环境变量）或系统环境变量注入，不进入 `dist`、不落库明文。
- 健康检查：`GET /api/health`；停止以 PID 文件为准，并复核端口释放（`Get-NetTCPConnection -LocalPort <Port>` 计数 0）。
- 无容器 / 无 nginx：`frontend/dist` 由后端同源托管，`/api/chat` 的 SSE 直接由 `StreamingResponse` 逐字输出，不存在代理缓冲问题。
- CI：pytest 在空密钥下走离线路径；前端 `npm ci` + `npm run build`；**无 docker build/push 步骤**（v1.35.0 已核对 `.github/workflows/ci.yml` 与 `scripts/ci.ps1`）。

---

## 8 v1.28.1 用户视角延迟口径设计（FR-053，2026-11-06）

**背景**：v1.28.0 的 `total_ms` 是「请求开始 → 图执行结束」的一个数，把「首 token 之前」「流式进行中」「末 token 之后」三段混在一起；实测把其中约 1412ms 误读为「未归段」，无法回答「用户体感到底慢在哪」。本章定义**用户视角三段口径**，并说明流尾各阶段的可异步性。

### 8.1 三段时间轴定义（`src/obs/timing.py`）

```
t0 ────────────── first_token ──────── last_token ──────── final ──────── end
   │<── ttft_ms ──>│<── stream_ms ───>│<── tail_ms ───>│<─ post_final_ms ─>│
   │                                                                       │
   └──────────────────── stream_total_ms（用户感知总时长）─────────────────┘
                                             │
                                    graph_end（= total_ms，含图内拖尾）
```

| 字段 | 起止 | 用户是否已看到内容 | 口径说明 |
|---|---|---|---|
| `ttft_ms` | 请求开始 → 首个 token | 否（白屏等待） | 含改写/检索/可答性判定/首块生成 |
| `stream_ms` | 首 token → 末 token | 是（边看边出） | 纯生成期 |
| `tail_ms` | 末 token → `final` 事件 | **是（答案已完整）** | 图内审计 + 引用组装 + 图收尾/检查点 |
| `post_final_ms` | `final` → SSE 结束 | 是（终态已渲染） | 用量落库 / 标题 / 追问推荐 / 记忆抽取 |
| `stream_total_ms` | 请求开始 → SSE 结束 | — | 完整连接时长 |
| `total_ms` | 请求开始 → `graph_end` | — | **含拖尾**，与用户体感不等价，仅作内部对照 |

规则：
1. `marks` 记录的是**相对请求起点的偏移**（ms），不是时长；三段由相邻两个 mark 相减得到，不重复累加。
2. 缺失关键点（如 clarify 无 token）时该段为 `None`，**不补 0**，避免把「未触发」读成「耗时 0」。
3. `phases` 是流尾各阶段的**耗时**（累加），与七段 `segments` 口径分离，不混算。
4. `total_ms` 优先取 `marks.graph_end`；非流式路径（评测）无 marks 时回落实时口径，行为不变。

### 8.2 埋点位置

| mark / phase | 位置 | 说明 |
|---|---|---|
| `first_token` | `_stream_body` 首次收到 token | `mark(..., once=True)`，只记第一次 |
| `last_token` | 每次收到 token 覆盖写 | 最终值即末 token |
| `graph_end` | 图流消费结束 | `graph.stream` 迭代器耗尽 |
| `final` | `yield event: final` 之前 | `export_citations` 之后，代表终态已组装完毕 |
| `end` | `event_stream` 的 `finally` | `finish()` 之前，代表 SSE 真正结束 |
| `phase("citations")` | `export_citations` 前后 | 影响 `final.citations`，**必须同步** |
| `phase("audit")` | `audit_node` 内 | 落库问答记录，图内执行 |
| `phase("memory")` | 记忆抽取调用前后 | 两种模式（图内 / final 后）共用同一 phase 名 |
| `phase("usage")` | 用量落库前后 | 只写库，不影响 final |
| `phase("title")` / `phase("suggest")` | 自动标题 / 追问推荐前后 | 各自 yield `meta` / `suggest` |

### 8.3 token 通道节点白名单 `_ANSWER_NODES`

`graph.stream(stream_mode="messages")` 会捕获图内**所有**模型调用（含 `memory_node` 的抽取模型）。若不过滤：
- 记忆抽取文本会被当作答案 token 推给前端（答案尾部污染）；
- 末 token 时刻被推迟到记忆抽取结束（TTFT/末 token 口径失真，v1.28.0 的「1412ms 未归段」实为被伪装成流式的流尾）。

实现：

```python
_ANSWER_NODES = {"kb_node", "casual_node", "fallback_node",
                 "tools_node", "web_node", "direct_node"}

node_name = (chunk_meta or {}).get("langgraph_node")
if node_name is not None and node_name not in _ANSWER_NODES:
    continue
```

用量采集同样只取作答节点，避免被抽取调用的 usage 覆盖。

### 8.4 记忆抽取延后执行（`defer_memory`）

`build_graph(..., defer_memory=True)` 时 `memory_node` 直接 `return {}`（不写状态），把抽取函数挂到编译产物的 `deferred_memory` 属性上，由 `chat.py` 在 `final` 之后调用。

| 项 | 图内模式（A） | 延后模式（B） |
|---|---|---|
| 执行位置 | `memory_node`（`audit_node` 之后、END 之前） | `_stream_body` 末尾（suggest 之后） |
| 对 `final` 的影响 | 无（节点只读 question/answer） | 无（返回 `{}`，不写 State） |
| 末 token → final | 含抽取耗时 | 不含抽取耗时 |
| 审计记录 | 不变 | 不变（`audit_node` 仍在图内先执行） |

**顺序依据**：延后调用放在 `yield event: final` → 用量落库 → 标题 → 追问推荐 **之后**，保证 `meta` / `suggest` 不被抽取阻塞；同时 `final` 内容在任何时机都只由 `export_citations` 决定，与抽取无关。

适用条件（`graph.py` 结尾）：非离线、`use_memory`、`route ∈ {kb, casual}`、`thread_id` 非空；不满足则不挂载，行为与旧版一致。

### 8.5 一致性约束

1. `final` 的 `citations` / `route` / `answer` 在两种模式下必须逐字节相同（`memory_node` 返回 `{}` 是代码级依据）。
2. 审计记录不得丢、不得错序：`audit_node` 位置不变，仍在 `final` 之前。
3. 记忆抽取异常一律吞掉（WARN），不得影响已发出的 `final`。
4. `timing_enabled=false` 时 `mark` / `phase` 无操作，行为零差异。

## 9 v1.29.0 角色路由分离与会话回写设计（2026-11-06）

> 只动前端：`router/index.ts`、`layouts/MainLayout.vue`、`views/ChatView.vue`、`views/LoginView.vue`、`components/CommandPalette.vue`。后端接口、检索链路、判定参数与判据零改动。

### 9.1 路由元信息与守卫

| 位置 | 设计 | 说明 |
|---|---|---|
| `router/index.ts` | `export const ADMIN_HOME = '/admin/docs'` | 管理员统一落地页常量，登录跳转与守卫共用，避免两处写死 |
| 员工侧路由 | `meta: { employee: true }` | `''`(chat) / `agents` / `artifacts` / `sessions` / `kb-overview` / `knowledge-search` / `office` / `wiki` |
| 管理侧路由 | `meta: { admin: true }`（既有） | 文档管理、用户与权限、知识库空间、运行日志、工具箱等 |
| `beforeEach` | 未登录 → `/login`；`to.meta.admin && role !== 'admin'` → `/`；**新增** `to.meta.employee && role === 'admin'` → `ADMIN_HOME` | 「藏」由导航条件渲染保证，「拦」由守卫保证，二者缺一不可 |

### 9.2 壳层与页面条件渲染

| 文件 | 改动 | 目的 |
|---|---|---|
| `MainLayout.vue` | 员工主导航 `v-if="!isAdmin"`、会话区 `v-if="!isAdmin"`、下拉「会话列表」`v-if="!isAdmin"`、`<OnboardingGuide v-if="!isAdmin" />` | 管理员不出现任何员工侧入口 |
| `MainLayout.vue` | `loadSessions()` 首行 `if (isAdmin) return` | 管理员不发 `GET /api/sessions`，避免无意义请求 |
| `MainLayout.vue` | `.zk-sess-area` 增加 `:data-ready="sessLoaded ? '1' : '0'"`，`loadSessions()` 在 `finally` 置 `true` | 暴露「首轮加载完成」状态，供 E2E 取稳定基线 |
| `LoginView.vue` | 登录成功 `role === 'admin' ? ADMIN_HOME : '/'` | 管理员落地管理台首页 |
| `CommandPalette.vue` | `commands` 按 `isAdmin` 分流 | 管理员只出管理命令，员工命令列表保持原样 |
| `KbOverviewView.vue` | 管理员 CTA「上传文档」，员工 CTA「去提问」（既有，不改） | 页面内操作也随角色收敛 |
| `ChatView.vue` | 见 9.3 | 修复会话回写与新建会话复位 |

### 9.3 会话回写设计（缺陷根因与修复）

**根因（代码位置级）**：

1. `ChatView.vue` 的 `onFinal` 调用了 `zhiku:sessions-updated`，但**从未把后端返回的 `session_id` 写入 `route.query.thread`**——`threadId` 只存在于组件内 ref。侧栏 `MainLayout.vue` 的选中态表达式是 `:data-active="route.query.thread === s.id"`，URL 无 `thread` 时恒为 `false`，故新会话永远不高亮。
2. `MainLayout.vue` 的 `newChat()` 原实现恒为 `router.push({ name: 'chat' })`。当已在 `/`（无 thread）时这是**重复导航**，`ChatView` 的 `watch(() => route.query.thread)` 不触发，`threadId` / `messages` 不复位；下一次提问仍带着旧 `threadId` 续写同一会话，后端不建新会话，侧栏自然无新条目。

**修复**：

```ts
// ChatView.vue onFinal（final 到达时）
if (route.name === 'chat' && !route.query.thread && threadId.value) {
  draftThread = threadId.value
  void router.replace({ name: 'chat', query: { thread: threadId.value } })
}
window.dispatchEvent(new Event('zhiku:sessions-updated'))
```

```ts
// MainLayout.vue newChat()
if (route.name === 'chat' && !route.query.thread) {
  window.dispatchEvent(new Event('zhiku:new-chat'))  // ChatView 监听并显式复位
  return
}
router.push({ name: 'chat' })
```

**边界口径**：从已有会话发问——URL 已带 `thread`，`final` 只刷新列表，不重复回写；「新建会话但未发问」——后端会话记录由 `audit_node` 在问答时创建，未提问本就不该有条目，属设计如此。

## 10 v1.30.0 登录态存储迁移：localStorage → sessionStorage（2026-11-07）

> 只动前端存储层与既有 token 读取点。后端接口、检索链路、判定参数、判据、评测集口径零改动。

### 10.1 问题与根因

| # | 位置 | 事实 |
|---|---|---|
| 1 | `stores/auth.ts` | `setAuth` 把 `zhiku_token` / `zhiku_user` 写入 **localStorage**（同源多标签共享） |
| 2 | `api/client.ts` 请求拦截器 | **每个请求**都从 localStorage 取 token，而非从 Pinia 取 |
| 3 | 结果 | 同配置双标签下，后登录者覆盖前者；管理员标签页内存态短暂不变，但下一次请求已带员工 token，刷新即变成员工（`/admin/docs` → `/`，管理 10 项 → 员工 7 项） |

### 10.2 设计

| 位置 | 设计 | 说明 |
|---|---|---|
| `stores/auth.ts` | state 初始化、`setAuth`、`logout` 全部改用 `sessionStorage` | 标签页级隔离：同源不同标签各持一份登录态，刷新保留、关标签即失效 |
| `api/client.ts` | 请求拦截器读 `sessionStorage`；401 清理 `sessionStorage` | 与 store 读同一存储，不存在一处 localStorage 一处 sessionStorage |
| `router/index.ts` | `beforeEach` 读 `sessionStorage` | 无 token → `/login`（迁移后旧登录态自然失效，不白屏） |
| `api/chat.ts`、`TraeOfficeView.vue`、`admin/SpaceDetailView.vue`、`admin/UsersView.vue`、`ModelsView.vue`、`AgentsView.vue` | 同步改读 `sessionStorage` | 既有 token/user 直读点，逐处收口，避免漏读旧存储 |
| `stores/auth.ts` 模块顶层 | `localStorage.removeItem('zhiku_token' / 'zhiku_user')`，`try/catch` 包裹 | 启动即幂等清理遗留旧键；任何路径都不再读到 localStorage 里的旧 token |

**失效路径**：

1. 迁移后首次访问：`sessionStorage` 无 token → 守卫重定向 `/login`，登录表单正常渲染（非白屏）。
2. 无效/过期 token：管理页首次接口 401 → 拦截器清 `sessionStorage` 并 `location.href='/login'`。
3. 被清理的旧键：`localStorage` 中 `zhiku_token` / `zhiku_user` 为 `null`；`zhiku_onboarding_done_v1` 等非认证键保留（引导标记不属于登录态）。

### 10.3 已知边界

- **复制标签页**会继承 sessionStorage，两个复制页仍是同一身份；需要两个不同身份时请用「新标签页各自登录」或独立浏览器上下文/隐身窗口。
- 关闭标签页即丢失登录态，需重新登录——这是标签页级隔离的直接代价，换取双开互不顶号。
- 前端无「跨标签同步登出」：登出只清当前标签页。

## 11 v1.31.1 检索双通道扩展与 HNSW 索引回放（2026-11-08）

### 11.1 召回层：短问法额外通道（`src/retrieval/hybrid.py`）

**问题链路**：语料扩容后 #33 / #47 的正确块 rerank 裸分很高（0.8189 / 0.9720），但单通道召回排名落在第 16 名之外，`hybrid_candidate_k=16` 的候选池根本装不进去——**不是打分问题，是召回问题**。

**流程**（仅 `len(query) <= 12`）：

```
query ──┬─ 向量通道（原）
        ├─ BM25 通道（原）
        ├─ 标题通道：BM25(文件名 + section_path + 正文, 去疑问词查询)
        └─ 术语通道：向量/BM25(query + 中文译名)
                    ↓
        rrf_fuse(vec, bm25, *extra_channels, k=60)
                    ↓
        前 hybrid_candidate_k×2 进 rerank
```

**函数边界**：

| 函数 | 职责 |
| --- | --- |
| `_keyword_query` | 去掉「是什么 / 怎么 / 如何 / 应该…」，保留检索词 |
| `_title_augmented` | 把 `source` 文件名与 `section_path` 拼进正文 |
| `_title_index` | 标题通道 BM25，v1.33.0 起按稳定键缓存（见 §13） |
| `_glossary` | 正则 `英文（中文）` 提取术语表，v1.33.0 起按稳定键缓存（见 §13） |
| `_glossary_extended_queries` | 拉丁词命中术语表时返回扩展查询 |
| `rrf_fuse(..., *extra_channels)` | 每通道按排名计票，公式不变（`1/(k+rank)`） |

**约束**：新增通道只扩大候选，不改变 RRF 公式、候选上限、重排条数与任何拒答阈值；语料对象更换时 `id/len` 变化自然失效缓存。**v1.33.0 起 `id/len` 键已被内容指纹键取代**（§13.2）。

### 11.2 索引层：HNSW 持久化绕行与启动回放（`src/document/indexer.py`）

**根因证据链**：坏段 `header.bin` / `data_level0.bin` / `length.bin` / `link_lists.bin` 齐全，但 `index_metadata.pickle` 为 `max_seq_id=None`、`id_to_seq_id={}`、`total_elements_added=2532`；新进程构造 segment reader 时无法回放，异常链 `backfill → constructing hnsw segment reader → creating hnsw segment reader → loading hnsw index`。复现覆盖 3000 条写入（失败）与 50 条写入（正常），且 `raw/sleep/import_only/embedder/offline_embedder` 六种时序均 0.1 s 内同一异常——排除并发、旧索引残留、embedder 时序。

**设计**：

```python
HNSW_METADATA = {
    "hnsw:space": "cosine",
    "hnsw:sync_threshold": 100_000_000,
    "hnsw:batch_size": 100_000_000,
}
```

- `get_collection` / `build_index` / `add_documents` 三处构造统一传入；
- 索引不越过同步落盘路径，常驻 `embeddings_queue`；进程首次打开时回放重建；
- 代价：冷启动约 1 s（2532 块），常驻服务只发生一次；CLI 单命令可见；
- `chromadb==1.5.9` 锁死，升级须重跑「重建 + 四条基线 + 新进程重开」。

### 11.3 验收对照

| 基线 | 改前 | 改后 |
| --- | --- | --- |
| 正向 67 | 65/67 | **67/67** |
| 负向 22 | 22/22 | 22/22 |
| H 10 | 9/10 | 9/10 |
| L 15 | 14/15 | 14/15 |

证据：`docs/审查-review/v1.31.1-hnsw-replay/report.md`、`logs/eval_*_v1311_after.log`、`logs/_tmp_hnsw_*.log`。

## 12 v1.32.0 可答性判定跳过（TTFT 优化 1，2026-11-08）

### 12.1 插入点与调用链

```
retrieval → answerability_node
              ├─ clarify 判定（命中 → 反问，直接返回）
              ├─ is_high_confidence_answerable(...)  ← v1.32.0 新增
              │      True  → return {}（跳过判定，直接生成）
              │      False → judge_answerability(...)（原逻辑不变）
```

`is_high_confidence_answerable` 是纯函数（无网络、无状态），只读 `query`、`scored`（重排后的 `[(Document, score)]`）与 `Config` 三个入参；返回 `True` 才跳过，其余情况完全走原链路。

### 12.2 规则实现

| 条件 | 实现 |
| --- | --- |
| 开关 + 长度 | `cfg.answerability_skip_high_confidence` 且 `len(query) <= cfg.answerability_skip_max_chars`（40） |
| B 类问法 | `_B_TYPE_PATTERNS` 子串命中（是什么/什么是/为什么/含义/有哪些表现/包含什么内容/有哪些手段/如何避免…） |
| A/C 类槽位排除 | `_A_SLOT_RE.search(text)` 命中即不跳过（多少/几个/哪一年/在哪里/谁/什么名称/什么格式/什么参数/什么指标/哪些字段…，并已并入指标/名称/字段/阈值/数值/版本号/文件名/路径/格式/参数/配置/算法/步骤/数量/位置等元信息名词） |
| 证据分数 | `scored[0][1] >= cfg.answerability_skip_min_score`（0.80） |
| 实体校验 | `_entity_anchor(query)`（jieba 最长实词，≥2 字，去停用词）出现在 `scored[0][0].page_content`；无实词时不校验 |

### 12.3 评测镜像（必须）

`src/eval/metrics.py::_judge` 与 chat 链路同口径调用判定：v1.32.0 起在调用 `judge_answerability` 之前加同一段跳过判断，否则评测仍逐题调用判定，四条基线测不出「跳过」对拒答正确率的真实影响（会给出偏乐观的结论）。

### 12.4 实测与撤回记录

- 交错 A/B（`logs/ttft_ab1_run.log`，48 请求 / 每变体 n=22）：判定调用 14/22（跳过 8 次）；TTFT p50 4353.9 vs 4449.2 ms、p95 4898.1 vs 5780.1 ms；被跳过题预生成段 Δ −525 ms（均值）/ −742 ms（中位）。
- 四条基线：v2 67/67 + 22/22、H 9/10、L 14/15，与 v1.31.1 一致。
- 撤回项：`RERANK_CANDIDATE_FACTOR` 2 → 1 虽省约 175 ms，但正向 64/67、L 13/15，已回退；「向量化与 BM25 并行 + 查询向量缓存」探针显示 BM25 召回 4.5 ms、向量化 136 ms，A/B 收益为噪声级（TTFT p50 分别 −235 ms 但 p95 +218 ms、−1.7 ms），代码已移除。
- 细节与统计口径见 `docs/审查-review/v1.32.0-ttft/report.md`。

### 12.5 已知边界（未改）

`src/api/chat.py` 每请求 `build_graph` → `build_hybrid_ctx`，其中 `load_corpus` 约 143 ms、`_build_bm25` 约 1043 ms（合计约 1.19 s），位于首 token 之前；本轮三项未覆盖，未改。后续若按 `(collection, 块数)` 缓存语料与索引，可见性过滤仍须在检索时按 `visible` 执行。

## 13 v1.33.0 BM25 索引缓存（2026-11-08）

### 13.1 背景与证据

v1.32.0 诊断实测：短问法每请求 `_build_bm25` 调用 2 次（主索引 + 标题索引，合计约 2.0–2.1 s），长问法 1 次；旧标题缓存键 `(id(docs), len(docs))` 在 3 次同路径请求中**零命中**（`docs` 每请求新建 list，地址不可能复用）。`id()` 还存在地址复用后误命中旧语料的串库风险。详见 `docs/审查-review/v1.32.0-ttft/DIAGNOSIS-fixed-overhead.md` §2。

### 13.2 数据与键（`src/retrieval/hybrid.py`）

```python
BM25_CACHE_ENABLED_ENV = "BM25_CACHE_ENABLED"        # 默认 1
BM25_CACHE_MAX_ENTRIES_ENV = "BM25_CACHE_MAX_ENTRIES"  # 默认 6，最小 1
_TOKENIZER_SIGNATURE = "jieba-default-dict|filter-space|v1"

_CACHE_LOCK = threading.Lock()
_BM25_CACHE: OrderedDict[tuple, object] = OrderedDict()
_CACHE_STATS = {"hit": 0, "miss": 0, "evict": 0, "invalidate": 0}
```

| 函数 | 签名 | 职责 |
| --- | --- | --- |
| `bm25_cache_enabled()` | `-> bool` | 环境变量开关，`0/false/off/no` 关闭 |
| `_cache_capacity()` | `-> int` | 容量，非法值回落 6 |
| `corpus_fingerprint(docs)` | `-> str` | blake2b-128：分词签名 + 全部 metadata（key 排序）+ 正文长度 + 正文 |
| `_collection_names(collections)` | `-> tuple` | 取 `coll._collection.name`，取不到用 `"anonymous"` |
| `_cache_key(kind, docs, top_k, collections, visible, fingerprint)` | `-> tuple` | 见下 |
| `_cache_get_or_build(key, builder)` | `-> object` | 命中 `move_to_end`；未命中**锁外构建**后写入并按 LRU 淘汰 |
| `_bm25_index(docs, top_k, collections, visible, fingerprint)` | `-> BM25Retriever` | 主索引 |
| `_title_index(docs, top_k, cache, collections, visible, fingerprint)` | `-> BM25Retriever` | 标题索引（kind=`bm25_title`） |
| `_glossary(docs, cache, collections, visible, fingerprint)` | `-> dict` | 术语表（kind=`glossary`，top_k=0） |
| `invalidate_bm25_cache(reason)` | `-> int` | 加锁清空并计数，返回清理条数 |
| `bm25_cache_stats()` / `reset_bm25_cache_stats()` | `-> dict` / `None` | 诊断与测试 |

键结构：

```python
(kind, collection_names, len(docs), sorted(visible) or None,
 top_k, _TOKENIZER_SIGNATURE, fingerprint)
```

### 13.3 调用点

- `build_hybrid_ctx` 单库：`return corpus, _bm25_index(corpus, cfg.hybrid_candidate_k, collections=[collection])`；
- `hybrid_retrieve`：`need_fp = 开启 && (visible 非空 || bm25_retriever is None || is_short)`，指纹只算一次并共享给主 / 标题 / 术语表；单库长问法复用 `bm25_retriever`，不重复哈希；
- `build_hybrid_ctx_multi` 仍返回 `(corpus, None)`，多库主索引在检索期惰性缓存。

### 13.4 失效（双保险）

| 触发 | 方式 |
| --- | --- |
| `build_index` / `add_documents` / `delete_by_source` / `reset_collection`（`src/document/indexer.py`） | 主动 `invalidate_bm25_cache(...)` |
| `update_chunk`（`src/api/docs.py`） | 主动 `invalidate_bm25_cache("update_chunk")` |
| 切库 / visible 变化 / 跨进程写入 | 键天然变化（collection 名 / visible / 指纹） |

### 13.5 并发与内存

- 锁只保护 `OrderedDict` 与统计；**构建在锁外**，允许并发重复构建但不串数据；
- LRU 上限默认 6（≈2 套「知识库 + 可见范围」），不会无限增长；
- `tracemalloc`（2532 块）：主索引 12.6 MB / 标题索引 17.0 MB / 术语表 ~0；服务器 RSS 开启 525.0 MB vs 关闭 452.4 MB（+72.6 MB）。

### 13.6 验收

- 真实 HTTP/SSE TTFT（N=12/组，预热 1，开/关交替，无剔除）：短问法 p50 **3794.6 vs 8131.8 ms**（−4337.2）、长问法 **3660.6 vs 5249.1 ms**（−1588.5）；
- 四条基线开/关一致：67/67、22/22、9/10、14/15；
- 新增 `tests/test_bm25_cache.py` 6 条；全量 pytest **498 passed / 29 skipped**、build 通过、E2E **29 passed**；
- 细节见 `docs/审查-review/v1.33.0-bm25-cache/report.md`。

## 14 v1.33.1 空语料占位检索器与 E2E 颜色规范化（2026-11-08）

### 14.1 空语料占位检索器（`src/retrieval/hybrid.py`）

```python
class _EmptyBM25Retriever:
    """空语料占位检索器：invoke 恒返回 []，保留 k 属性。"""

    def __init__(self, k: int):
        self.k = k

    def invoke(self, query, config=None, **kwargs):
        return []


def _build_bm25(docs: list[Document], top_k: int):
    if not docs:
        logger.warning("BM25 语料为空（0 块），返回空检索器：检索结果为空，将走拒答")
        return _EmptyBM25Retriever(top_k)
    ...
```

- 原实现 `BM25Retriever.from_documents([])` 抛 `ValueError`，异常发生在 `build_hybrid_ctx` 建图期，穿透为请求 500；
- 空路径下：`load_corpus == []` → `hybrid_retrieve` 返回 `([], "rerank")` → `classify_node` 在 `not scored` 重试一次仍空 → `refuse`；
- **不进入** `judge_answerability`（入口 `if not text or not scored: return None`），因此空库不会静默变成「能答」；
- 标题索引 `_title_index([], ...)` 复用同一占位类，术语表 `_glossary([])` 返回 `{}`；
- 空索引同样参与缓存键计算，同参第二次调用命中同一实例。

### 14.2 E2E 颜色断言规范化（`tests/e2e/test_frontend_p2.py`）

```python
def _hex6(value):
    """三位/六位等价、大小写不敏感的颜色规范化。"""
    text = (value or "").strip().upper()
    m = re.fullmatch(r"#([0-9A-F]{3})", text)
    return "#" + "".join(ch * 2 for ch in m.group(1)) if m else text

assert _hex6(tokens["cardBg"]) == "#FFFFFF"
```

- 仅测试侧改动，产品前端零改动；dev（`#FFFFFF`）与 dist（`#FFF`）均可通过。

### 14.3 验收

- `tests/test_bm25_cache.py` 8 passed（新增空语料 + 缓存开启、删到 0 文档后提问）；
- 空库端到端探针：`corpus_size=0 → route=refuse`，标准拒答文案、`citations=None`；
- 全量 pytest **500 passed / 29 skipped**、build 退出码 0、E2E **dist 29 passed / dev 29 passed**；
- 四条基线：67/67、22/22、9/10、**13/15**（L 红灯为判定模型抖动，见 `docs/审查-review/v1.33.1-fixup/report.md` §5）。

---

## 15 可答性判定窄规则（FR-058；v1.34.1 起默认开启）

### 15.1 改动位置

| 文件 | 改动 |
| --- | --- |
| `src/qa/answerability.py` | 新增常量 `NARROW_RULES`（3 条规则）；新增 `judge_system_prompt(cfg)`；`judge_answerability()` 的 system 消息由 `JUDGE_SYSTEM_PROMPT` 改为 `judge_system_prompt(cfg)` |
| `src/config.py` | `Config.answerability_narrow_rules: bool`（v1.34.0 默认 `False`；**v1.34.1 起默认 `True`**）；`load_config()` 读取 env `ANSWERABILITY_NARROW_RULES`（解析逻辑未改） |
| `src/qa/answerability.py` | v1.34.1：`judge_answerability()` 新增短日志 `判定提示词：%d 字符（narrow_rules=%s）`；判定成功日志追加 `narrow_rules` / `prompt_chars` |

未改：`JUDGE_SYSTEM_PROMPT` 原文、`build_evidence`（k=3 / cap=650）、`is_high_confidence_answerable`、`parse_verdict`、`rerank_refuse_threshold`、检索链路、高置信跳过分支、降级语义。

### 15.2 拼接方式

```python
NARROW_RULES = """- 文档字数总量题……→ 不可答。
- 「依据的指标是什么」题……→ 不可答。
- 问某个指标/数量的具体取值……→ 不可答。"""

def judge_system_prompt(cfg) -> str:
    if not getattr(cfg, "answerability_narrow_rules", False):
        return JUDGE_SYSTEM_PROMPT          # 关闭态：返回原对象，逐字节等价
    anchor = "取舍（先写死）"
    idx = JUDGE_SYSTEM_PROMPT.index(anchor)
    return JUDGE_SYSTEM_PROMPT[:idx] + NARROW_RULES + "\n\n" + JUDGE_SYSTEM_PROMPT[idx:]
```

规则插在「取舍（先写死）：边界模糊时偏可答」之前，使两条窄规则优先于原有的宽松取舍；其余 A/B/C 分类、计数题、「同义改写/合并多句算写出」规则保持原样。

### 15.3 判定链路（不变）

```
retrieve → should_refuse_multi → (改写重检索) → is_high_confidence_answerable?
  ├─ 是 → 直接作答
  └─ 否 → judge_answerability → judge_system_prompt(cfg) → parse_verdict
```

H3 与 L11 都含「多少 / 什么指标」，被 `_A_SLOT_RE` 拦截，不走跳过分支，因此只改判定提示词即可覆盖两题。

### 15.4 不变量

1. 开关关闭时提示词对象与 v1.33.2 相同（程序化校验 `is` 为 True），判定行为逐字节等价。
2. 关闭 / 离线 / 超时 / 异常 / 解析失败 → `None`（调用方维持现状），与 v1.27.0 语义一致。
3. 证据构建 `k=3 / cap=650`、max_tokens=48、temperature=0 均未改。

### 15.5 实测与回归

- 开/关逐题：v2 89 题零变化；H3、L11 两题 FAIL→PASS；H 9/10→10/10、L **14–15/15（区间，受 L9 判定抖动影响；关闭 14/15 → 开启单轮 15/15）**。
- 初版规则曾把 L12「命中率达到多少？」从 5/5 拒答翻成 5/5 放行；补第 3 条「问取值必须有明确数值」后恢复 5/5 拒答。
- pytest 500 passed / 29 skipped；build 退出码 0；E2E dist/dev 各 29 passed。
- 详见 `docs/审查-review/v1.34.0-answerability-narrow/report.md`。

### 15.6 v1.34.1 默认开启与默认态取证

- **默认值**：`Config.answerability_narrow_rules: bool = True`；`.env.example` 写明关闭方式 `ANSWERABILITY_NARROW_RULES=0`。`load_config()` 的 env 解析逻辑（`1/true/yes/on` → True，`0/false/no/off` → False，未设置保留默认）**未改**。
- **关闭态等价**：`judge_system_prompt(cfg)` 关闭时仍 `return JUDGE_SYSTEM_PROMPT`（原对象）；默认态与 `env=0` 两种方式复跑 `is` 校验均为 True。
- **默认生效证据**：默认启动服务日志 `判定提示词：1069 字符（narrow_rules=True）`；`ANSWERABILITY_NARROW_RULES=0` 启动为 `672 字符（narrow_rules=False）`。长度来自 `judge_answerability()` 新增短日志行，避免长行被日志器换行干扰取证。
- **默认态四条基线（对比 v1.33.2）**：v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**；仅 H3、L11 FAIL→PASS。
- **代价**：提示词 672→1069 字符；默认态 25 次判定均值 **678.5 ms / 1177.6 input token**（关闭 467.4 / 901.6；上一轮开启态 573 / 1121）。
- **证据**：`docs/审查-review/v1.34.1-default-on/report.md`。

## 16 联网兜底总开关（v1.37.0）

### 16.1 配置项

| 配置 | 类型 / 默认 | 环境变量 | 说明 |
|---|---|---|---|
| `web_fallback_enabled` | `bool` / `True` | `WEB_FALLBACK_ENABLED`（`1/true/yes/on` 开，`0/false/no/off` 关） | 混合智能体「知识库低分 → 转全网搜索」兜底分支的总开关。默认 `True` 保持 v1.36.0 行为；`False` 时该分支直接跳过 |

配置读取在 [config.py](file:///d:/学习/企业知识库Agent-knowledge-base-agent/src/config.py) 的 `Config` 字段 + `load_config()` 环境变量覆盖；`.env.example` 已附关闭方式与代价说明。

### 16.2 `classify_node` 分支变化

```
检索最高分 < 拒答阈值（should_refuse）
├─ 附件提问                         → kb
├─ @知识库提问                      → kb
├─ V-01 is_internal_org_question    → refuse（两态均最优先）
├─ strict_kb                        → refuse
├─ agent_type == "hybrid" and web_enabled and web_fallback_enabled → web   ← v1.37.0 新增开关
├─ 检索恒空（无任何片段）           → refuse
├─ clarify 判定命中                 → clarify
├─ expand_and_retrieve 命中         → kb
└─ 其余                             → fallback（通用知识兜底）
```

- **关闭态（`web_fallback_enabled=False`）**：跳过 `web` 分支，继续按上图自上而下判定；**全程不调用 `web_search`**（不装载、不触达）。
- **不受开关影响**：显式选择「联网」智能体（`agent_type=="web"` → 无条件 `web`）、`kb_enabled=False` 的联网分支、离线模式（离线本就不装载 `web_search`）。
- **优先级不变**：V-01 内部组织问题在联网兜底之前，开关开/关两态都先拒答；`strict_kb` 同理。
- **兜底链不断**：关闭态不会 500、不会静默变成「能答」——低分题要么被检索恒空/V-01/strict_kb 拒答，要么进入 clarify，要么经查询改写后命中知识库，否则落 `fallback`（明确声明「知识库暂无相关内容」+ 通用知识 + 不来自知识库标注）。

### 16.3 关闭态的代价（必须知晓）

`web` 分支关闭后，原本靠联网兜底的**公共常识/时效类问题**（如「2024年诺贝尔物理学奖授予了谁？」「太阳系最大的行星」）将不再给出联网检索答案，而是落到 `fallback` 通用知识回答（无网页引用）或直接拒答；H3「简历写作规范文档一共有多少字？」由 `web` 变 `refuse`。企业内网、离线交付、合规禁止外发检索等场景可关闭，默认仍建议开启。

---

## 17 回答来源徽标与路由持久化（v1.38.0）

### 17.1 问题

`route` 只存在于 SSE `final` 事件的运行态，落库只有 `refused` + `citations`。历史回放只能「引用为空 + 未拒答 → 判为知识库依据」，导致两类错标：

| 路径 | 实际语义 | 旧前端显示 | 问题 |
|---|---|---|---|
| `route=kb` 且空 context 兜底 | 知识库不可用，正文是「暂不可用」提示 | 知识库依据 | **错标**（正文与徽标矛盾） |
| `route=web` 且来源被过滤为空 | 联网未取到可核验来源 | 联网检索 | **错标**（无来源却说联网检索） |
| `route=fallback` | 模型通用知识 | 通用知识 · 知识库未命中 | 文案与「闲聊/direct」混同 |

### 17.2 方案（最小改动）

1. **持久化**：`qa_record.route TEXT`（可空、无默认、无索引），`audit_node` 只写已算好的 `state["route"]`；`save_qa_record` 增 `route=None` 形参；`get_history` 原样返回 `route`。迁移走 `_ensure_columns`，旧记录 NULL。
2. **前端 badge 判定**（`ChatView.vue` 的 `badgeFor(route, citations)`，**引用优先**）：

```
citations 含 kind=web        → 联网检索
citations 非空               → 知识库依据
route = casual               → 闲聊
route = clarify              → 待补充信息 · 已暂停作答
route = refuse               → 未作答 · 知识库无相关内容
route = kb   （零引用）      → 未作答 · 知识库暂不可用
route = web  （零引用）      → 未作答 · 联网未获可核验来源
route = tools                → 工具调用 · 无知识库依据
其余有答案零引用（fallback/direct）→ 无知识库依据（模型通用知识）
```

3. **历史回放**：优先 `h.route`；`route` 为 NULL（v1.38.0 之前写入的旧记录）时回退反推——`refused=1 → refuse`，
   有 web 引用 → web，有引用 → kb，否则空（不显示徽标）。该回退**无法**区分旧 `fallback` 与旧 `refuse` 之外的语义，
   属不可恢复的遗留限制，已在报告中如实记录。

### 17.3 边界与不变项

- **阈值 0.39、投票策略、题面与标注、检索参数、判定规则文本、分支顺序、生成内容**：全部不动。
- 评测 CLI 不消费 `route`，因此四条基线逐题 diff 为 0（v2 0 / H 0 / L 0）——只证明判定链未变，不证明前端文案正确，前端另有 DOM 取证。
- `prune_low_score` 非空时保留 top1，「引用被 prune 清空」不可达；`web` 来源被过滤为空是可述路径，按零引用处理。

## 18 员工端模型归属（v1.43.0，2026-11-13）

### 18.1 问题

v1.8 起 `model_config` 全表仅 admin 可管（`require_admin`），员工在对话页模型选择器里只能看到目录（`GET /api/models` 返回 `configs` 同源），自己建不了模型、也看不到别人的私有模型；员工若拿到他人 `model_id` 直接发对话，chat 解析链不校验归属，存在越权使用（消耗他人密钥额度）。

### 18.2 数据模型：`model_config.owner_id`

| 项 | 设计 |
|---|---|
| 新列 | `owner_id INTEGER NULL`——NULL=公共（全员可见）；非 NULL=仅 owner 本人及 admin 可见 |
| 迁移 | `init_db` 内 `PRAGMA table_info(model_config)` 检查缺列后 `ALTER TABLE model_config ADD COLUMN owner_id INTEGER`（幂等，老库自动补列，存量行=NULL=公共） |
| 兼容 | 无外键约束（与本项目其它表口径一致）；owner 用户删除后孤儿行回退为「仅 admin 可见的私有行」（`owner_id` 悬空不再是 employee 可见项，因 `owner_id IS NULL OR owner_id=本人` 均不命中） |

### 18.3 db 层签名变更（`src/db.py`）

| 函数 | 签名 | 语义 |
|---|---|---|
| `list_model_configs` | `(db_path, owner_id=None) -> list[dict]` | `owner_id=None` → 全部（admin 口径）；`owner_id=int` → `WHERE (owner_id IS NULL OR owner_id = ?)`（employee 口径）；排序不变（is_default DESC, id DESC） |
| `get_model_config` | `(db_path, config_id) -> dict \| None` | 不变（SELECT * 自然含 owner_id）；归属校验在 API 层做 |
| `get_default_model_config` | `(db_path, owner_id=None) -> dict \| None` | 默认行也按同一可见性过滤：employee 视角下默认行若私有且非本人 → 视为无默认行（回退 .env / 提示未配置） |
| `create_model_config` | `(..., owner_id=None) -> dict` | 新增落库字段 |
| `update_model_config` / `delete_model_config` | 不变 | is_default 唯一性仍由应用层保证 |

### 18.4 API 层（`src/api/model_configs.py`）

| 端点 | 权限 | v1.43.0 行为 |
|---|---|---|
| `GET /api/model-configs` | `get_current_user` | 按 user 过滤：admin 全量，employee 仅公共+本人 |
| `GET /api/model-configs/effective` | `get_current_user` | `get_default_model_config` 按同一视角过滤（admin `owner_id=None`，employee `owner_id=user.id`） |
| `POST /api/model-configs` | `get_current_user`（原 `require_admin`） | employee 强制 `owner_id=user.id`、`is_default` 忽略（强制 False）；admin 默认 `owner_id=None`、`is_default` 生效 |
| `POST /api/model-configs/test` | `get_current_user`（原 `require_admin`） | `config_id` 非空且非 admin 时校验归属（不可见 → 403），其余不变 |
| `PATCH /api/model-configs/{id}` | owner-or-admin | admin：全字段含 `is_default`；owner（非 admin）：可改 name/base_url/model_name/api_key/temperature，**`is_default` 强制忽略**；不可见 → 403 |
| `DELETE /api/model-configs/{id}` | owner-or-admin | 不可见 → 403；「设为默认」仅在 PATCH 时受 admin 限制，删除默认行后回退 .env（与旧行为一致） |

可见性判定统一函数：`_can_view(row, user) -> bool`（admin 全 True；否则 `row["owner_id"] in (None, user["id"])`），list 走 SQL 过滤、单条（test/patch/delete/chat）走该函数。

### 18.5 chat 链路（`src/api/chat.py`）

`model_id` 解析处（显式 model_id → agent.model_config_id）取到行后校验 `_can_view`：employee 使用他人私有模型 → `HTTPException(403, "无权使用该模型配置")`；admin 或公共模型放行。agent.model_config_id 指向已删配置仍为 400「模型配置不存在」（不变）。

### 18.6 前端（`frontend/src/views/ModelsView.vue` + `router/index.ts`）

| 项 | 设计 |
|---|---|
| 路由守卫 | `/models` 由 admin-only 放开为全员（员工可进入模型页） |
| 新建按钮 | 移除 `v-if="isAdmin"`，全员可见 |
| 条目归属徽标 | 公共（owner 为空）/ 我的（owner_id === 当前用户） |
| 条目操作 | admin：编辑/设为默认/删除；owner（非 admin）：编辑/删除；他人条目无操作区 |
| 表单 | 「设为默认」checkbox 仅 admin 渲染（员工提交恒为 false，与后端强制忽略双保险） |
| effective 提示 | 员工视角默认行不可见时后端已回退，前端无需改动 |

### 18.7 边界与不变项

- 内置三模型目录（`GET /api/models` 主体）与检索参数展示不动；员工仍只读。
- api_key 脱敏口径不变（永不回显，仅 key_configured）。
- 对话模型优先级链（显式 model_id → agent.model_config_id → DB 默认行 → .env）顺序不变，仅在取行后加可见性闸。
- 版本迁移幂等：重复 `init_db` 不重复加列。

## 19 员工端快速添加模型（v1.44.0，2026-11-13）

### 19.1 问题

v1.43.0 员工已能经「模型管理」页私有建模型，但对话页模型弹层仍只有切换/空态引导（「暂无第三方配置，可到『模型管理』新建」），切换页面打断对话心流。对齐 Trae 参照：模型弹层底部放「添加模型」入口，弹窗首层为服务商卡片网格（快速添加）+「自定义模型」卡片（手填表单），保存即用，全程不离开对话页。

### 19.2 预设服务商表（前端常量，不入库不落表）

| 卡片 | base_url 预填 | 模型 ID 预填 | provider |
|---|---|---|---|
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` | `deepseek` |
| 硅基流动 | `https://api.siliconflow.cn/v1` | `deepseek-ai/DeepSeek-V3` | `siliconflow` |
| 自定义模型 | 空 | 空 | `openai-compatible` |

- 预填值均可编辑（卡片只省去查文档的成本，不是锁死）；模型 ID 预填仅作占位示例。
- `provider` 由前端按所选卡片写入，后端仅 trim 宽松透传（不做白名单，见 19.6）。

### 19.3 组件（新增 `frontend/src/components/ModelQuickAddDialog.vue`）

| 项 | 设计 |
|---|---|
| 结构 | 两层单弹窗：`step="provider"` 服务商卡片网格 → `step="form"` 表单；自定义卡片直接跳 form；快速卡片带预填跳 form |
| 表单字段 | base_url（必填）/ 模型 ID（必填）/ 显示名称（选填，默认取模型 ID）/ API 密钥（password，选填）/ 连通性测试按钮 |
| props / emits | `props: { visible }`；`emits: ['close', 'saved']`——saved 携带新配置完整对象供父级选中 |
| 测试 | 调 `POST /api/model-configs/test`（传临时字段而非 config_id），复用既有 404 自动补 `/v1` 重试逻辑；结果内联展示（成功/失败原因） |
| 保存 | 调 `POST /api/model-configs`（员工私有归属、is_default=False 由后端强制，前端无需特殊处理）；成功后 emit saved 并关闭 |
| 复用样式 | 弹窗骨架对齐 ModelsView 的 `md-mask/md-dialog/md-form/md-field` 类名风格，独立组件避免两页样式耦合 |

### 19.4 对话页接入（`frontend/src/views/ChatView.vue`）

| 项 | 设计 |
|---|---|
| 弹层入口 | 模型弹层（Teleport `.model-pop`）底部新增「+ 添加模型」条目（对齐智能体弹层 mp-manage 的样式位）；点击打开 ModelQuickAddDialog 并收起弹层 |
| 空态 | 空态文案保留引导语义，但同样可点开弹窗（空态整块可点） |
| 保存后 | `@saved` → `loadModelConfigs()` 刷新 → 对新配置执行 `pickModel`（写 localStorage `zhiku_model_id` 并收起弹层）→ 按钮标签即时切到新模型 |
| 边界 | 弹窗打开期间模型弹层强制关闭（防层级叠压）；弹窗关闭不改动当前选中模型 |

### 19.5 模型管理页（`frontend/src/views/ModelsView.vue`）

条目元信息区展示 `provider`（如 `deepseek` / `siliconflow` / `openai-compatible`），仅展示不改表单（表单不加 provider 下拉，避免增加认知负担；自定义添加的行 provider 由 ChatView 弹窗写入）。

### 19.6 后端（`src/api/model_configs.py`）

`provider` 清洗：仅 `strip()` 去首尾空白 + 长度 ≤ 32 截断，**不做白名单**——宽松透传保证未来新增服务商无需改后端；空值回落 `'openai-compatible'`。其余端点（POST/PATCH/test 权限与归属逻辑）v1.43.0 语义全部不变。

### 19.7 边界与不变项

- 后端只改 provider 清洗一处 + pytest 新用例；连通性测试、404 补 `/v1` 重试、api_key 脱敏、owner 归属/可见性逻辑均不动。
- 快速添加的配置与「模型管理」页建的配置完全同构（同一张表同一条 POST 链路），两处可见可改可删。
- 测试按钮的临时字段测试**不落库**（config_id 为空即走临时字段分支，既有语义）。
- 离线模式 / .env 默认模型链路不受影响：快速添加只增不改默认行，员工侧 is_default 恒 False。

## 20 接入层 nginx 网关（v1.51.0，2026-11-25）

### 20.1 部署拓扑（两级网关）

```
┌──────────── browser ────────────┐
│  http://<host>:8080（同源）      │
└──────────────┬──────────────────┘
               │ HTTP/JSON + SSE（/api/*）
┌──────────────▼──────────────────────────────┐
│ gateway 容器（nginx:1.27-alpine，8080:80）    │   ← 接入层网关（docker/nginx.conf）
│  ├─ 限流：auth 5r/m（login/register）        │
│  │        api  20r/s（/api/）超限 429         │
│  ├─ SSE：location = /api/chat 免缓冲 300s    │
│  ├─ 转发头：X-Real-IP / X-Forwarded-* / Host │
│  ├─ /nginx-health 200（LB 探活）             │
│  └─ TLS 443 终结位（注释，上云启用）          │
└──────────────┬──────────────────────────────┘
               │ compose 内网 upstream app:8000
┌──────────────▼──────────────────────────────┐
│ app 容器（python:3.11-slim，仅内网暴露 8000）  │   ← 应用层网关（职责不变）
│  ├─ uvicorn --proxy-headers                 │
│  │   --forwarded-allow-ips "*"              │
│  ├─ JWT / CORS / 缓存头中间件                │
│  ├─ SPAStaticFiles：frontend/dist           │
│  └─ /api/*：REST + SSE（StreamingResponse） │
└─────────────────────────────────────────────┘
```

### 20.2 配置签名表

| 文件 | 关键配置 | 语义 |
|---|---|---|
| `docker/nginx.conf` | `limit_req_zone $binary_remote_addr zone=auth:10m rate=5r/m` / `zone=api:10m rate=20r/s` + `limit_req_status 429` | 两级限流：auth 挂 `/api/auth/login`、`/api/auth/register`（burst=5，防字典爆破）；api 挂 `/api/`（burst=40） |
| `docker/nginx.conf` | `location = /api/chat { proxy_buffering off; proxy_cache off; proxy_read_timeout 300s; proxy_http_version 1.1; proxy_set_header Connection ""; }` | SSE 问答流式不被 nginx 缓冲成整块；HTTP/1.1 长连接关闭逐请求连接 |
| `docker/nginx.conf` | `upstream app { server app:8000; keepalive 32; }` | compose 服务名解析（容器间经内网 DNS，非宿主端口） |
| `docker/nginx.conf` | `proxy_set_header X-Real-IP / X-Forwarded-For / X-Forwarded-Proto / Host` | 真实客户端 IP 与协议透传到应用层 |
| `docker/nginx.conf` | `server_tokens off` / `client_max_body_size 50m` / `gzip on` / `location = /nginx-health { return 200; }` | 基础加固 / 上传体积 / 文本压缩 / 独立探活 |
| `docker-compose.yml` | `app`：`expose: 8000`（不绑宿主）+ healthcheck（python stdlib 探 `/api/health`，slim 镜像无 curl） | 应用容器只经网关对外 |
| `docker-compose.yml` | `gateway`：`nginx:1.27-alpine`，`ports: 8080:80`，`./docker/nginx.conf:/etc/nginx/nginx.conf:ro`，`depends_on: app`，`restart: unless-stopped` | 网关为唯一对外入口 |
| `Dockerfile` | `CMD ["python","-m","uvicorn","src.api.app:app","--host","0.0.0.0","--port","8000","--workers","1","--proxy-headers","--forwarded-allow-ips","*"]` | 应用信任 compose 内网转发头，日志/审计拿到真实客户端 IP |

### 20.3 边界与不变项

1. 应用层网关职责（JWT / CORS / 缓存头中间件 / SPA 静态托管）**全部留在 FastAPI 内不变**，nginx 不重复实现（限流除外——应用内无限流，职责唯一归网关，不引入 slowapi）。
2. 直连开发/部署模式（`scripts/start-local.ps1`、云上 systemd）不经 nginx，端口 8000 直跑，行为零变化。
3. TLS 证书配置不在本版交付，仅保留 nginx.conf 注释位。
4. 回归：`tests/test_gateway_v151.py`（7 条，纯文件解析，全离线）。

---

## 21 管理端网关调用路由可视化（v1.52.0，2026-11-29）

**背景**：v1.51.0 落地两级网关（nginx 接入层 + FastAPI 应用层）后，管理端缺少对「一次请求走哪条路由、每段耗时多少」的整体视图。本章对齐 Magpie 类网关控制台的拓扑页形态：**静态拓扑图（前端写死，nginx/FastAPI 拓扑结构不随请求变化）+ 动态请求数据（路由分布 + 分段耗时 + KPI）**。

### 21.1 数据口径（双源分离，不双计）

| 数据 | 来源 | 口径 |
|---|---|---|
| `route_stats` | `qa_record` SQL 聚合（`db.route_stats`） | 全部落库问答的路由分布（kb/web/fallback/tools/casual/direct/refuse/clarify；v1.38.0 之前旧记录 route 为 NULL → 归入 unknown），含 refused 拒答子计数 |
| `segment_stats` / `_user` / `_phases` | `logs/timing.jsonl`（`timing.recent(1000)` + `timing.stats`） | 仅问答类计时样本（cap 1000 条），按 `ts` 过滤窗口，七段分位数口径与 §7.2 完全一致，不改写 |
| `kpi` | 两者派生 | total/refuse_rate 来自 qa_record；avg_ms/ttft_p50 来自 timing |

窗口参数 `hours` ∈ [1, 720]，默认 24；时间比较用本地时间 ISO 字符串（与 `created_at`/`ts` 落库格式一致，同 `db.session_trend_stats`（v1.49.0）的本地时区口径）。

### 21.2 `db.route_stats` 签名（追加 `src/db.py`）

| 函数 | 签名 | 逻辑 |
|---|---|---|
| `route_stats` | `(db_path: str, hours: int = 24) -> dict` | `hours` 钳制 [1,720]；`since = now - hours`（本地 ISO）；`GROUP BY route` 聚合 `COUNT(*)` + `SUM(refused)`，另查窗口总数；输出 `{"total", "refuse_rate", "items": [{"route","count","ratio","refused","refuse_rate"}...]}`，items 按 count 降序，route 为 NULL → `"unknown"`，ratio/refuse_rate 保留 4 位小数 |

### 21.3 `GET /api/timings/gateway-stats` 端点（追加 `src/api/timings.py`）

```
GET /api/timings/gateway-stats?hours=24
  → {
      "window_hours": 24,
      "timing_enabled": bool,
      "n_records": 120,          # timing 样本数（窗口内，cap 1000）
      "route_total": 350,        # qa_record 窗口总数
      "route_stats": [...],      # §21.2 items
      "segment_stats": {...},    # timing.stats(records) 原样
      "kpi": {"total", "timing_n", "avg_ms", "ttft_p50", "refuse_rate"}
    }
```

| 项 | 设计 |
|---|---|
| 路由位置 | **必须注册在 `@router.get("/{request_id:path}")` 之前**（FastAPI 按注册顺序匹配，否则被通配路由吞掉） |
| 鉴权 | `Depends(require_admin)` + `Depends(get_cfg)`，与同文件既有 3 端点一致 |
| 缓存 | 进程内 TTL 60s（`chat.py` `_TREND_CACHE` 同款模式），key = `(db_path_abs, hours)`；管理端对实时性要求低 |
| 边界 | `timing.jsonl` 不存在 / `timing_enabled=false` → `segment_stats` 为空 dict、KPI 计时字段为 null，不报错 |

### 21.4 前端 `GatewayTopologyView.vue`（管理端新页）

| 项 | 设计 |
|---|---|
| 结构 | 时间窗切换（24h/72h/7d）→ KPI 带 → SVG 四层静态拓扑（浏览器 → nginx 接入层 → FastAPI 应用层 → 数据/模型层，hover 高亮）→ 路由分布横条 → 七段 p50/p95 对比条 |
| 约束 | 零新依赖（纯 SVG/CSS）；颜色全部走 `--zhiku-*` 令牌；路由注册 `admin/gateway` + `meta:{admin:true}`；管理端菜单加「网关路由」入口 |

### 21.5 回归

`tests/test_gateway_stats_v152.py`（全离线）：`db.route_stats` 聚合口径（含 NULL route → unknown、refused 计数、窗口钳制）；`gateway-stats` 端点直调（fake cfg + 临时 jsonl：窗口过滤、TTL 缓存命中、空数据不报错、路由注册顺序在通配路由之前）。

## 22 MCP-only 工具集意图路由补口（v1.53.0，2026-11-30）

**背景**：外接官方 filesystem MCP server 实测发现——MCP 工具经 langchain-mcp-adapters 动态装载，不在 `TOOL_REGISTRY`，而 `is_tool_intent` 按「工具名 ∈ 当前工具集」匹配 `_TOOL_PATTERNS`，MCP-only 工具集（不挂本地工具）的智能体任何问句都进不了 tools 路由，MCP 链路形同虚设。

### 22.1 通用 MCP 工具意图（追加 `src/agent/tools.py`）

| 常量 | 设计 |
|---|---|
| `_MCP_NO_INTENT` | `re.compile(r"知识库\|文档\|资料\|检索")` 反例保护：问句主体是知识库/文档/检索时不算工具意图（应走 kb 检索路由），避免与 list_docs / get_doc_stats 等本地工具的列举型问法混淆 |
| `_MCP_TOOL_PATTERNS` | 3 组通用动作正则（IGNORECASE），与具体工具名解耦：①文件/目录操作（列出/创建/删除/移动/复制/重命名 + 目录里有什么）；②读取/查找类（读取/打开/搜索/查找 + 文件/目录在哪）；③网页/发送/转换/执行类（抓取网页 / 发送 / 转换 / 执行命令） |

### 22.2 `is_tool_intent` 分支逻辑

```
tools is None            → 全量匹配 _TOOL_PATTERNS（原语义不变）
本地 pattern 命中         → True（勾选工具名 ∈ _TOOL_PATTERNS 的照旧）
工具集含非注册表工具      → not _MCP_NO_INTENT 命中 且 _MCP_TOOL_PATTERNS 任一命中
纯本地工具集 + 无命中     → False（行为不变）
```

保持纯规则判定（FR-022 路由哲学，无 LLM 开销、离线可测）；`select_tool_by_rule`（FR-026 离线降级）只处理本地工具，MCP 工具离线态仍按空工具集降级，本版不动。

### 22.3 回归

`tests/test_mcp_route_v153.py` 新增 9 条（全离线，伪工具仅消费 `.name` 属性）：MCP-only 文件/网页/执行意图命中；知识库主体问句反例保护（不误入 tools）；混合工具集本地 pattern 优先；纯本地工具集行为不变（含「列出目录文件」不误判）；tools=None 全量与空工具集边界。全量 577 passed / 29 skipped。

**实调取证**：MCP-only 智能体（mcp_servers=[官方filesystem]）问「列出 data 目录里的文件」→ route=tools，`list_directory` 真实执行返回目录清单（修复前 route=知识库 → 可答性拒答）。




### Web 交互回归签名（v1.53.2）

| 位置 | 签名与行为 |
|---|---|
| `CommandPalette.vue` | `commands` 接收壳层导航，`open(): void` / `close(): void` 使用原生模态框。`onInputKey(event: KeyboardEvent): void` 支持方向键、回车与输入法选词。 |
| `ChatView.vue` | `onInputKey(e: KeyboardEvent): void` 先判断输入法状态，再处理无修饰键的回车发送和 @ 选取。 |
| `KnowledgeSearchView.vue` | `doSearch(term?: string): Promise<void>` 记录已提交的关键词，显示进行中、失败、有结果或无结果。长正文先显示摘要。 |
| `SessionsView.vue` | 正文搜索使用按钮及表单提交。显示请求进度，切回列表时旧请求失效。小屏会话操作自动换行。 |
| `PageHeader.vue` | 页头与操作区按空间换行，供员工页与管理页复用。 |
| `DocsView.vue` | 按文档列表容器宽度切换表格与卡片网格。文件名、计数、状态和操作各有位置，工具条换行，切片抽屉宽度不超过视口。 |

### 问答流程与数据来源（v1.54.0）

| 签名或入口 | 行为约定 |
|---|---|
| `assistant_intent(question: str) -> str` | 识别独立的身份询问或当前知识库总览，业务问题沿用意图分类。 |
| `build_graph(...)` | 分类节点初始化本轮引用、拒答和澄清状态。知识库清单基于本轮选库、授权及绑定范围。显式范围不回退默认库或全网。联网没有可引用来源时说明情况并结束。 |
| `list_collection_sources(collection) -> list[dict]` | 从已选索引读取文档来源、切片数与节标题。 |
| `stream_answer(...)` / `chatStream(...)` | 服务端失败只发送错误终态。浏览器收到错误、断流或切换会话时收口，迟到响应不覆盖当前视图。 |
| `usage_summary(db_path, user_id=None, days=30) -> dict` | 本地日历起止日期限定统计，SQL 先按日及路由分组。用量以作答模型响应上报为准，同次响应不重复累计。 |
| `visible_wiki_pages(cfg, user)` / `wiki_source_key(source, data_dir)` | 读时基于全部源文档发布授权过滤，支持同一数据目录下的旧绝对路径。 |
| `collect_docs_text(collections, sources, data_dir)` / `complete_wiki_page(...)` | 逐一确认来源具有索引片段，按总预算摘录。正文、生成方式和有效关联同事务落库。 |
| `WikiView.selectPage(id)` | 当前页面详情与列表分开加载，轮询就绪时刷新全文，丢弃过期请求。 |
| `message_text(content) -> str` | 兼容普通字符串和供应商文本块，流式与非流式输出只提取可展示文本。 |
### 外部免费默认模型（v1.55.0）

| 签名或入口 | 行为约定 |
|---|---|
| `load_config(path=None, offline=False) -> Config` | 默认 `KB_CHAT_PROVIDER=free`。读取魔搭、OpenRouter 与硅基流动密钥。离线自检继续使用隔离库和测试替身。 |
| `Config.chat_endpoint / chat_credential / chat_key_env` | 返回生效的调用地址、凭据和缺失时的变量名。配置魔搭时优先 DeepSeek。只配置 OpenRouter 时用免费入口。 |
| `get_chat_model(cfg, overrides=None)` / `qa.answerability._build_model(cfg)` | 魔搭请求固定模型 `deepseek-ai/DeepSeek-V4.1-Flash`。OpenRouter 请求固定 `openrouter/free` 并设零单价上限。证据判定使用同一配置。 |
| `chat(body, user)` / `_resolve_effective(cfg, row)` | 免费模式优先于数据库全局默认及智能体绑定。显式选中的第三方模型继续经过模型所有权校验。 |
| `get_embedder(cfg)` / `rerank(...)` | 默认保留 `BAAI/bge-m3` 与 `BAAI/bge-reranker-v2-m3` 非 Pro 模型。 |

### 魔搭默认推理模型（v1.55.1）

| 签名或入口 | 行为约定 |
|---|---|
| `load_config(path=None, offline=False) -> Config` | 魔搭免费模式固定使用已验证可推理的 `deepseek-ai/DeepSeek-V4.1-Flash-1017`。同系列未标日期的条目可能可查询但没有推理提供方。OpenRouter 免费模式、显式云模式与离线模式沿用原有选路。 |
| `cmd_chat(cfg, thread_id, user=None) -> None` | 在线模式的启动提示显示当前配置生效的模型标识，离线模式显示离线自检。 |

### Wiki 阅读、生成提示与迁移来源（v1.55.2）

| 签名或入口 | 行为约定 |
|---|---|
| `wiki_source_key(source: str, data_dir: str, legacy_windows_data_dir: str = "") -> str` | 使用现有数据根归一绝对路径。旧 Windows 绝对路径仅在属于部署方显式登记的同一语料根时转换为完整相对键，拒绝含父目录跳转的映射。员工发布授权仍按完整来源键、全部来源和就绪状态判定。 |
| `wiki_source_keys(page: dict, cfg: Config) -> list[str]` / `collect_docs_text(..., legacy_windows_data_dir="")` | 列表、详情、关联和重新生成统一解析旧路径。授权记录不改写。 |
| `GET /api/wiki/pages` / `GET /api/wiki/pages/{page_id}` | 管理端就绪页面额外返回 `employee_visible`，根据当前发布授权即时计算。 |
| `WikiView` | 无页面时显示单卡指引。员工可转知识库或知识搜索，管理员可生成和进入知识库发布。阅读时提供标题筛选、源文档和有效关联，正文与来源归入同一张阅读卡。 |
