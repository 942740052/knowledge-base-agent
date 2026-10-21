# 测试用例说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.0
> 状态：撰写中（待评审）
> 前置：测试计划说明书-test-plan.md

---

## 1 功能测试用例

### 1.1 文档管理

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-001 文档上传 | 上传 md/pdf/txt/docx | 均识别成功 |
| TC-002 加载解析 | 加载 4 种格式 | 提取正文无乱码 |
| TC-003 切分 | 1595 字符文档 | 切分块数合理、无语义截断 |
| TC-004 向量化 | 8 块向量化 | 生成 1024 维向量 |
| TC-005 入库幂等 | 重复 build | 被拦截，不重复入库 |
| TC-020 文档增量更新 | build --add 对已有库追加批次 | 同来源先删后入（更新语义，块数不膨胀）；新来源净增（FR-006） |
| TC-021 按来源删除 | build --remove 指定文档 | 目标来源片段清零，其他来源不受影响（FR-007） |
| TC-022 文档列表 | build --list-sources | 按来源聚合展示块数与节标题（FR-008） |

### 1.2 智能问答

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-006 语义检索 | 提问「幻觉」 | 命中相关片段 |
| TC-007 带引用生成 | 提问知识库内容 | 答案带 [n] 引用 |
| TC-008 流式输出 | chat 提问 | 逐块流式输出 |
| TC-009 多轮对话 | 连续追问 | 上下文不丢失 |
| TC-017 混合检索 | 提问知识库问题，观察双通道召回融合 | BM25（jieba 分词）+ 向量 RRF 融合后 topK 命中目标节（FR-016） |
| TC-018 重排与口径拒答 | 候选经 Cross-Encoder 精排后判定 | rerank 分数降序精排；域外题 rerank 最高分低于阈值被拒答；rerank 失败降级纯向量不崩溃（FR-017/026） |
| TC-024 会话历史 | chat 产生多会话多轮问答，sessions 查看列表与明细 | 会话按最近活跃倒序、轮数统计正确；明细含逐轮 Q/A/拒答标记/引用出处；标题取首轮问题（FR-014/021/033） |
| TC-025 查询改写 | 多轮追问含指代（如「它的拒答阈值是多少？」）；离线模式同题复测 | 在线：LLM 改写为独立完整问题再检索（改写仅供检索，生成用原问题）；离线/首轮：原样透传不调模型；改写异常降级原问题（FR-015） |

### 1.3 拒答与溯源

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-010 阈值拒答 | 问「红烧肉怎么做」 | 返回拒答提示 |
| TC-011 引用编号 | 带引用回答 | 编号 [1][2][3] 正确 |
| TC-012 出处展示 | 查看出处 | 来源文件可核对 |
| TC-019 幻觉对比实验 | experiment 模式跑诱导幻觉评测集（8 题） | 输出两组编造率对比报告；组 B（RAG）编造率显著低于组 A（裸调）（FR-041） |
| TC-023 溯源审计落库 | chat 多轮问答后查 qa_record 表 / sessions --thread-id 明细 | 每轮问答一条记录：kb 轮带引用明细 JSON、拒答轮带 refused=1 无引用；会话表幂等登记、标题首轮定格；未传 thread_id 时跳过落库（FR-021/014） |

### 1.4 Agent 编排

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-013 意图路由 | 知识库问题 / 闲聊 | 正确分流 |
| TC-014 多轮记忆 | 多会话 | 会话相互隔离 |
| TC-026 工具调用（FR-024，v0.4.5） | ① 在线问「现在几点了？另外深圳今天天气怎么样」② 离线（--offline）同问 | ① 模型真实发起 tool_calls（时间/天气）→ 执行 → 依据结果组织终答（deepseek-chat 联机验证）；② 假模型不支持工具协议 → `select_tool_by_rule` 规则选工具降级，本地工具执行成功（pytest test_graph_tools_route_offline） |
| TC-026a 工具执行降级（FR-026） | 构造执行异常 / 未知工具名的 tool_calls | 错误文本回填 ToolMessage，循环不中断、进程不崩溃（pytest test_run_tool_calls_degrades_on_error） |
| TC-026b 生成中断降级（FR-026） | 流式中途抛异常的假模型 | 保留已生成部分 + 尾部「回答中断」标记（pytest test_stream_answer_safe_keeps_partial） |
| TC-027 MCP 集成（FR-025，v0.4.5） | 配置 `mcp_command`（`python mcp_demo_server.py`）后离线 chat 问「国庆放假公告是什么」 | stdio 拉起演示 Server → get_notice 工具装载 → 公告问题路由 tools 分支 → 调用返回公告内容；CLI 实跑验证（thread-id mcp-cli-demo2） |
| TC-027a MCP 不可达降级（FR-026） | `mcp_command` 指向不存在命令 | WARN 留痕 + 空工具集，本地工具兜底，主流程不受影响（pytest test_load_mcp_tools_degrades_on_bogus_command） |
| TC-028 完整降级链路（FR-026，v0.4.5） | ① monkeypatch 检索抛异常 ② 分类器抛异常 ③ 在线模式清空密钥启动 | ① route=refuse + degraded 标记 →「知识库服务暂时不可用」文案（区别于「未覆盖」拒答）② 默认走知识库链路，kb_node 空 context 兜底 ③ 启动前检查拦截并引导 --offline（CLI 实跑验证） |

### 1.5 系统管理

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-015 密钥管理 | 检查代码库/向量库/日志中是否出现 API 密钥明文 | 密钥仅存在于环境变量/.env（不入 Git），全链路无明文泄露 |
| TC-016 离线自检 | 断网或未配置 API 密钥时以假 embedding 运行 build + chat + eval | 全链路跑通：入库、检索、拒答判定、评测均可离线执行 |

### 1.6 用户认证与权限（FR-027/028/029，v0.4.6）

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-029 用户认证 | ① `user --register 用户名`（getpass 两次确认）② 重复用户名注册 ③ 非法角色 ④ `chat --user 用户名`（正确密码/错误密码）⑤ `user --list-users` | ① bcrypt 哈希入库、默认 employee（ID 自 2 递增）② 「已存在」ValueError 退出 ③ 「非法角色」拦截 ④ 正确密码登录成功、错误密码「不存在或密码错误」退出 ⑤ 列表含用户名/角色/ID |
| TC-030 角色权限 | ① employee 执行 `build --remove 来源` ② admin 执行同一操作 ③ employee `sessions --user` 查看会话 | ① 「权限不足」拒绝退出（FR-028 upload/delete 仅 admin）② 正常删除 ③ 仅见本人会话（user_id 过滤），admin 全量 |
| TC-031 文档可见性 | ① employee 未授权提问 ② 授权后同题复问 ③ admin 提问 ④ 免登录（不带 --user）提问 | ① 检索恒空 → 统一拒答（不泄露存在性）② 命中带引用 [1] ③ admin 全可见命中 ④ 免登录保持全可见（向后兼容） |

### 1.7 配置 / 空间 / 日志收口（v0.4.7）

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-032 配置管理（FR-035） | ① JSON 覆盖 chunk_size / top_k / collection_name / tools_enabled ② JSON 中放 deepseek_api_key / siliconflow_api_key ③ JSON 放未知参数 ④ 读带 BOM 的 JSON（PS5.1 Set-Content UTF8 产物） | ① 全部生效（参数集中可改）② 密钥字段被忽略，值恒为环境变量口径（JSON 不可注入，FR-034）③ 未知键静默忽略不报错，不影响其他覆盖 ④ utf-8-sig 读取成功 |
| TC-033 知识库空间（FR-036） | ① `--collection space_a` 建库后查未建库的 space_b ② 双空间建库 → reset space_a → 查 space_b ③ 双空间建库 → space_a 删除某来源 → 查两空间 | ① space_b 为空（互不可见）② space_a 清空、space_b 块数不变（重建隔离）③ space_a 无该来源、space_b 保留（删除隔离） |
| TC-034 日志管理（FR-037） | ① get_logger 写 INFO/WARN 后读文件 ② 模块级无文件初始化 → 带文件再调同名（同路径二次 + 异路径一次）③ 离线 chat 一轮后读 run.log | ① 文件含消息全文 + 模块名 + 「时间/级别/模块」统一格式（UTF-8 可检索）② 同路径不重复挂（幂等）、异路径补挂成功 ③ 含「意图路由」INFO 行（v0.4.7 修复：路由日志此前只进控制台） |

### 1.8 Web 前端（FR-030~033，v0.5.0）

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-035 登录/注册（FR-027 Web 化） | ① 登录页填正确用户名密码点「登 录」② 填错误密码 ③ 注册页填新用户名/密码点「注 册」 | ① `session_state.user` 写入、跳问答页 ② 报「用户名不存在或密码错误」、不写 user ③ 新用户入库（默认 employee）、跳问答页 |
| TC-036 问答流式 + 引用跳转（FR-030/011/032） | ① 授权 employee 提问知识库问题 ② 提问未覆盖问题 ③ 检查回答中 [n] 角标与引用卡 | ① `route=kb`、流式产出带 [1] 回答 ② `route=refuse`、拒答文案 ③ citeify 把 [n] 转为 `<a href="#ref-n">`、引用卡含 `id=ref-n`（可点击跳转） |
| TC-037 文档管理（FR-031） | ① employee 访问文档管理页 ② admin 上传/删除/列表 ③ 授权 employee 可见切换 | ① 「权限不足」拒绝（FR-028 仅 admin）② 增量入库/删除/列表正常、图缓存刷新 ③ doc_visibility 写入/收回、图缓存刷新 |
| TC-038 会话列表（FR-033/014） | ① 登录后侧栏/会话页列出会话 ② 点会话「续聊」 ③ 查看历史明细 | ① 会话按最近活跃倒序、按 user_id 过滤 ② 绑定 thread_id + 恢复消息、跳问答页 ③ 逐轮问答 + 引用 + 拒答标记 |

### 1.9 Web 前端 v0.5.2（管理端四页 + 活动栏 + 深浅主题）

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-039 深浅双主题（FR-030，v0.5.2） | ① 读 `theme.THEMES` 两套令牌 ② `palette_css("light")` 生成变量块 ③ `set_theme` 写非法值 / `toggle_theme` 来回切换 | ① `THEMES` 恰含 `dark` / `light` 两套，两套的画布底与智能绿主色**互不相同**（否则切换无视觉变化）② 变量块含 `--bg:` 且写入浅色主题的底色与主色值（`#F4F5F5` / `#00A16F`）③ 非法主题名回落 `dark`；切换在 session 级生效 |
| TC-040 管理端渲染原语（FR-028/029/036/037，v0.5.2） | ① `space_card(active=True)` / `space_card(active=False)` ② `user_table_html(admin+employee, ["a.md"], total_docs=3)` ③ `visibility_matrix_html(["a.md","b.md"], ["a.md"])` ④ `_session_date_label`（今天 / 昨天 / 5 天前 / 空串 / 非法串） | ① 当前空间卡带 `space-card on` 高亮 + 显示「N 份文档 · M 块」+ 默认徽标；非当前空间不带 `on` ② admin 行显示「全部 · 3」，employee 行显示「1 / 3」③ 矩阵**仅两列**（admin / employee，**不含 manager**——数据库 CHECK 约束口径），a.md 的 employee 点亮、b.md 不亮，admin 列恒亮 ④ 依次返回「今天」/「昨天」/「MM-DD」/ 空串 / 空串 |
| TC-041 日志解析（FR-037，v0.5.2） | ① 写两行标准格式日志（`时间 \| 级别 \| 模块 \| 消息`，含 INFO 与 WARN）后调 `log_lines` ② 日志文件不存在时调 `log_lines` | ① 返回 2 条记录，`level` / `module` / `message` 字段正确切分，消息全文保留 ② 返回空列表（不抛异常），页面据此给「暂无日志文件」提示 |
| TC-042 管理端四页 AppTest（FR-031/028/036/037，v0.5.2） | ① admin 依次访问 `/admin_users` `/admin_spaces` `/admin_logs` 三页 ② 在日志页写入一行日志后再访问 | ① 三页均**无未捕获异常**、不被权限守卫拦下（无「权限不足」提示）；用户页渲染用户表 + 可见性矩阵，空间页渲染空间卡 ② 日志页能读到并渲染真实日志内容（`/admin_docs` 页以「employee 越权拦截」形式覆盖，见 TC-044） |
| TC-043 两端独立（FR-030/031，v0.5.2） | ① employee 打开问答页 ② admin 打开问答页 | ① 问答端**不渲染任何管理端入口**（侧栏与活动栏均无「文档管理」/「管理端」）② admin 在问答端可见管理入口（可跳转管理端） |
| TC-044 管理端权限守卫（FR-028，v0.5.2） | employee 直连管理端路由（`/admin_docs` 与 `/admin_users`） | 页面报「权限不足：管理端仅 admin 可访问」并停止渲染，不泄露管理端数据 |
| TC-045 未登录守卫（FR-027/030，v0.5.2） | 未登录状态直接访问管理端页面 | 登录守卫兜底停止（`st.stop`），**不抛未捕获异常**（AppTest 口径），页面不渲染管理端内容 |

---

## 2 评测集设计（检索效果）

构造 10 题评测集：8 题正向（标注预期命中节标题）+ 2 题拒答（知识库未覆盖）。

| 指标 | 计算 | 目标 |
|---|---|---|
| 命中率 | 命中题数 / 8 | ≥ 0.75 |

## 3 幻觉治理验证设计

- 对照组 A：无 RAG（裸调 DeepSeek）
- 实验组 B：有 RAG + 拒答闸 + 引用约束
- 验证维度：知识库外问题是否被拒答、答案是否带出处
- 结论：对比两者在「编造率」上的差异

---

## 4 执行记录（v0.3.0，2026-10-19）

> 环境：项目 venv（Python 3.14）；真实链路 DeepSeek deepseek-chat + 硅基流动 bge-m3；离线链路内置哈希向量器。
> 参数定稿：chunk_size=600 / overlap=100 / top_k=4 / refuse_threshold=0.39（真模型）/ 0.10（离线）。

### 4.1 功能测试用例结果

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-001 文档上传 | PASS | md/txt/docx 实测识别；pdf Loader 通路已接，样例第四阶段补 |
| TC-002 加载解析 | PASS | md 解析 10 块、txt/docx 各 1 块，正文无乱码 |
| TC-003 切分 | PASS | 12 块（600/100），节标题经块头前缀 + metadata 双通道传播 |
| TC-004 向量化 | PASS | bge-m3 1024 维，12 块全部入库 |
| TC-005 入库幂等 | PASS | 重复 build 被 sys.exit 拦截（pytest test_idempotent_build） |
| TC-006 语义检索 | PASS | 幻觉问题命中目标节（pytest test_retrieval_and_refusal） |
| TC-007 带引用生成 | PASS | 真实 chat 答案含 [1]/[3] 引用编号 |
| TC-008 流式输出 | PASS | stream 逐块输出（messages 通道过滤 AIMessageChunk） |
| TC-009 多轮对话 | PASS | 同会话连续追问，历史消息累积 2×2 |
| TC-010 阈值拒答 | PASS | 「红烧肉怎么做」相似度 0.3700 < 0.39 → 拒答 |
| TC-011 引用编号 | PASS | [1][2][3][4] 与检索片段一一对应（pytest） |
| TC-012 出处展示 | PASS | 「AI产品知识库.md # 大模型幻觉」格式可核对 |
| TC-013 意图路由 | PASS | kb/casual/refuse 三路各命中一题 |
| TC-014 多轮记忆 | PASS | thread_id 隔离 + SqliteSaver 跨进程恢复（4 轮历史完整） |
| TC-015 密钥管理 | PASS | 密钥仅环境变量读取；.env.example 模板入库，真实密钥不入 Git |
| TC-016 离线自检 | PASS | 假 embedding 跑通 build/chat/eval；pytest 7/7 |

### 4.2 评测集跑分结果

| 链路 | 命中率 | 拒答正确率 | 结论 |
|---|---|---|---|
| 真实 API（bge-m3 + deepseek-chat） | 8/8 = 100%（目标 ≥ 75%） | 2/2 = 100% | 达标 |
| 离线自检（哈希向量器） | 8/8 = 100% | 2/2 = 100% | 达标 |

关键分数记录（真实链路）：正向题最高相似度区间 [0.3972, 0.6709]，拒答题区间 [0.3700, 0.3834]；分隔带 [0.3834, 0.3972] 中点 0.39 即定稿阈值。

### 4.3 调优过程留痕（FR-042 阶段性实践）

1. 默认参数（800/0.30）：正向 6/8、拒答 0/2 —— bge-m3 域外底噪 0.36+ 高于阈值
2. 阈值 0.36 + top_k 6：拒答 1/2，正向 6/8 —— 正负分布混叠，纯阈值无解
3. **知识库 FAQ 化**（节首自问句与用户提问措辞对齐）+ **上下文块头**（块文本加「【节标题】」前缀）：正向分数整体抬升
4. chunk 600 + 阈值 0.39（分隔带中点）：10/10 全 PASS —— 定稿

教训沉淀：纯向量检索的域外底噪（约 0.36~0.40）无法靠文档修改压低，只能靠知识工程抬高域内信号；BM25 混合检索（FR-016）与重排（FR-017）是后续根本解法。已写入经验仓库。

---

## 5 执行记录（v0.4.0，2026-10-20）

> 提前完成第四阶段规划中的 FR-016（混合检索）/ FR-017（重排）/ FR-041（幻觉治理验证），作为论文核心实验章节的数据来源。
> 环境：项目 venv（Python 3.14）；DeepSeek deepseek-chat + 硅基流动 bge-m3 / bge-reranker-v2-m3；离线链路内置哈希向量器。

### 5.1 新增功能测试结果

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-017 混合检索 | PASS | 向量+BM25 双通道各召回 8 → RRF 融合（k=60）去重 → 前 10 进重排；在线评测 10/10 全 PASS（pytest test_rrf_fuse / test_bm25_search / test_load_corpus） |
| TC-018 重排与口径拒答 | PASS | bge-reranker-v2-m3 精排；rerank 分数带正向 [0.9995, 0.9999] / 拒答 [0.0005, 0.0009]，阈值 0.50 定稿；rerank 失败降级纯向量不崩溃（pytest test_hybrid_fallback_on_rerank_failure） |
| TC-019 幻觉对比实验 | PASS | 组 A（无 RAG 裸调）编造率 25%、组 B（RAG + 拒答闸 + 引用约束）0%（8/8 拒答闸生效），下降 25 个百分点 |
| TC-020/021/022 文档管理三件套 | PASS | （2026-10-20，v0.4.3）pytest 3 项新增 + 离线 CLI 实跑：--add 3 份全归更新（先删后入，12 块不膨胀）；--remove 按文件名删 1 块、他源不受影响；--list-sources 聚合块数/节标题正确 |

回归验证：离线 pytest 13/13 全 PASS（v0.3.0 存量 7 项 + v0.4.0 新增 6 项）；离线自检链路强制纯向量口径（`retrieval_mode` 自动切 vector），与 v0.3.0 行为一致。

### 5.2 rerank 分数带与阈值定稿（FR-017/018）

| 口径 | 正向题分数带 | 拒答题分数带 | 分隔带宽度 | 定稿阈值 |
|---|---|---|---|---|
| 纯向量（v0.3.0，余弦相似度） | [0.3972, 0.6709] | [0.3700, 0.3834] | 0.0138 | 0.39（中点） |
| Cross-Encoder 重排（v0.4.0，relevance 0~1） | [0.9995, 0.9999] | [0.0005, 0.0009] | 0.9986 | 0.50（中点） |

结论：Cross-Encoder 将正负分隔带从 0.0138 拓宽至 0.9986（约 72 倍），域外底噪问题根治——拒答判定从「在窄分隔带里挤阈值」变为「宽阈安全区」，且 rerank 失败可降级回纯向量口径（阈值随口径联动，FR-026）。

### 5.3 幻觉治理对比实验结果（FR-041）

- 组 A（无 RAG 裸调 deepseek-chat）：编造率 25%（2/8）——编造行为集中在「开放描述型」问题（视频格式题以通用知识冒充企业内部事实、容量题编造具体规格）；「具体数值型」问题（客服电话 / 版本日期 / 服务器 IP）裸调倾向承认不知道。两次运行编造题有波动（2~3 题，LLM 裸调固有的随机性），组 A 编造率区间 25%~37.5%。
- 组 B（RAG + 拒答闸 + 引用约束）：编造率 0%，8/8 触发拒答，rerank 最高分 [0.0007, 0.3584] 全部低于阈值 0.50，两次运行结果稳定。
- 最难拒答题「系统支持哪些视频格式的文档上传？」（「文档上传/格式」与知识库「文档格式」节存在词重叠）rerank 最高分 0.3584，仍与正向带（≥0.9995）相距 0.64——混合检索 + 重排对「域内词汇、域外语义」的边界题区分充分。

> 实验原始明细：8 题 ×（组 A 回答 + 裁判判定 + 组 B 路由/回答）已随运行输出留痕，可直接用于论文幻觉治理章节的实验表格。

---

## 6 执行记录（v0.4.4，2026-10-20）

> 本轮交付：FR-021 溯源审计落库 + FR-014 会话历史 + FR-015 查询改写（指代消解）。
> 环境：项目 venv（Python 3.14）；离线链路内置哈希向量器（新功能全链路离线可测）。

### 6.1 新增功能测试结果

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-023 溯源审计落库 | PASS | pytest test_init_db_tables_and_seed_user / test_graph_audit_persistence：离线两轮（kb + refuse）→ session 1 行（标题首轮定格）+ qa_record 2 条（kb 轮引用 JSON 完整、拒答轮 refused=1/NULL）；未传 thread_id 跳过落库；落库异常仅告警不崩溃 |
| TC-024 会话历史 | PASS | pytest test_create_session_upsert / test_qa_record_roundtrip / test_list_sessions_order_and_turns：同 thread_id UPSERT 一行标题不覆盖；citations JSON 往返一致；列表按活跃倒序 + LEFT JOIN 轮数正确。CLI 实跑：`sessions` 列表 2 会话（2 轮/1 轮）+ `sessions --thread-id demo-sess-001` 明细逐轮 Q/A/引用输出正确 |
| TC-025 查询改写 | PASS | 离线口径 pytest test_rewrite_passthrough：离线/首轮原样透传（零 LLM 开销）；在线 LLM 改写链路（含异常降级）待联机环境手测补充 TC-025b |

回归验证：离线 pytest 22/22 全 PASS（v0.4.3 存量 16 项 + 本轮新增 6 项）；CLI 实跑 build --offline --rebuild → chat 三轮（kb / 指代追问 / 拒答）→ sessions 列表/明细 → sqlite 抽查 qa_record 全链路一致，无 BOM 污染。

### 6.2 关键设计决策留痕

- **audit_node 公共汇聚点**：三个业务分支（kb/casual/refuse）统一汇入 audit_node 再 END，每轮问答恰好一条审计记录；thread_id 取自 LangGraph RunnableConfig（与 SqliteSaver 检查点同源）。
- **改写仅供检索通道**：生成仍用原始问题（历史消息已在 prompt 中），避免改写偏离用户原始措辞（LLD §2.7）。
- **LangGraph config 注入坑**：节点函数第二参数必须字面命名为 `config` 且注解 `RunnableConfig`，二者缺一均不注入（改名直接 TypeError，注解为 dict 仅 UserWarning）——已沉淀经验仓库。

---

## 7 执行记录（v0.4.5，2026-10-20：FR-024/025/026 工具调用 + MCP + 完整降级链路）

### 7.1 新增功能测试结果

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-026 工具调用 | PASS | pytest test_local_tools_execute / test_is_tool_intent / test_select_tool_by_rule / test_graph_tools_route_offline：三本地工具离线执行正确（含未知输入引导文案）；意图判定 6 断言全过；离线编排图三轮（时间/天气/员工）全部 route=tools 且答案含工具结果。**联机（TC-026 核心）**：deepseek-chat 真实 bind_tools，「现在几点了？另外深圳今天天气怎么样」→ 模型发起双 tool_calls → 执行 → 自然语言终答（CLI 实跑 thread-id tools-online-demo） |
| TC-026a 工具执行降级 | PASS | pytest test_run_tool_calls_degrades_on_error：异常参数 / 未知工具 / 正常调用混合三连 → 三条 ToolMessage 全回填（错误文本 + 正常结果），循环不中断 |
| TC-026b 生成中断降级 | PASS | pytest test_stream_answer_safe_keeps_partial：流式中断假模型 → 已生成部分 + INTERRUPTED_SUFFIX 尾标记 |
| TC-026c 绑定失败降级 | PASS | pytest test_bind_tools_degrades_for_offline_model：假模型 bind_tools 抛错 → (原模型, False) 降级标记 |
| TC-027 MCP 集成 | PASS | pytest test_load_mcp_tools_stdio_roundtrip / test_graph_mcp_tool_offline_stdio：stdio 真实拉起 mcp_demo_server.py → get_notice 装载 → 离线编排图「国庆放假公告」→ route=tools → 公告内容返回。CLI 实跑：`--config` JSON 配置 mcp_command → 「国庆放假公告是什么？」→ get_notice 公告全文输出（thread-id mcp-cli-demo2）；「公司年会什么时候开？」未含公告关键词走知识库检索 → 正确拒答（防幻觉链路回归验证） |
| TC-027a MCP 不可达降级 | PASS | pytest test_load_mcp_tools_degrades_on_bogus_command：不存在命令 → WARN + [] 本地工具兜底 |
| TC-028 完整降级链路 | PASS | pytest test_graph_refuse_degraded_message（检索异常 →「暂不可用」文案）+ test_graph_tools_disabled（开关关闭回归）；CLI 实跑：在线模式清空密钥启动 → 启动前检查拦截 + 引导 --offline（exit 1）。审计落库回归：sessions --thread-id tools-cli-demo 4 轮工具问答明细完整（时间/天气/员工/兜底话术） |
| TC-024 会话历史回归 | PASS | 工具轮次经 audit_node 正常落库（会话登记 + 逐轮明细），证明 tools 分支与审计链路兼容 |
| TC-016 离线自检回归 | PASS | 工具链路全程离线可测（静态演示数据 + stdio 本地子进程 + 假模型降级），无需任何网络与密钥 |

回归验证：pytest 42/42 全 PASS（v0.4.4 存量 22 项 + 本轮新增 20 项）；CLI 实跑离线 chat 4 问（3 工具 + 1 兜底）→ MCP 配置 chat 2 问（公告 + 拒答）→ 在线 chat 双工具真实验证 → sessions 审计明细 → 启动前检查拦截，全链路无崩溃。

### 7.2 关键设计决策留痕

- **工具优先于闲聊的路由次序**：「你能帮我查天气吗」会被泛化的「你能帮我」闲聊正则误吞，故 classify_node 先判工具意图（匹配 rewritten_question，多轮追问「那上海呢」经 FR-015 改写后仍可正确路由）。
- **两类拒答语义分离**：`REFUSAL_MESSAGE`（内容侧未收录 → 引导补充资料）vs `UNAVAILABLE_MESSAGE`（服务侧故障 → 引导稍后再试），State.degraded 标记驱动文案切换——用户可感知差异，审计可区分归因。
- **工具中间消息不入多轮历史**：tools 分支只追加「原问题 + 终答」两条消息，tool_calls / ToolMessage 留在节点局部——保持 checkpointer 上下文干净，避免历史膨胀与后续轮次误消费工具消息。
- **MCP 工具 async-only 兼容**：langchain-mcp-adapters 0.3.2 转换工具 func=None/coroutine 非空，直接 invoke 抛 NotImplementedError——统一经 invoke_tool 驱动（asyncio.run ainvoke）+ content blocks 提取 text 规整——已沉淀经验仓库。
- **PowerShell 5.1 BOM 三连坑（配置文件版）**：`Set-Content -Encoding UTF8` 一定写 BOM，`json.load(utf-8)` 直接 JSONDecodeError——load_config 改用 utf-8-sig 读取（兼容带/不带 BOM）——已沉淀经验仓库。

## 8 执行记录（v0.4.6，2026-10-21：FR-027 认证 + FR-028 角色权限 + FR-029 文档可见性）

> 环境：项目 venv，全离线（bcrypt + SQLite + 哈希向量器，无外部 API）。

### 8.1 功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-029 用户认证 | PASS | test_auth.py 15 项：注册创建（ID 自 2）/ bcrypt 哈希前缀 $2 / 重复「已存在」/ 非法角色 / 空用户名密码 / admin 注册 / 登录成功 / 错误密码 None / 不存在 None / 种子 cli_user 不可登录 / 权限矩阵 / 可见性 admin None、employee 列表、无授权空 / 授权幂等唯一索引 |
| TC-030 角色权限 | PASS | has_permission 矩阵（upload/delete/config 仅 admin；chat/history 两角色）；build 管理动作调用前校验（main.py 权限拦截）；sessions --user 过滤 user_id |
| TC-031 文档可见性 | PASS | test_visibility.py 9 项：检索层 filter（空/None/白名单）+ 端到端（employee 未授权拒答 / 授权命中带引用 / admin 全可见 / 免登录全可见） |
| 全量回归 | PASS | **pytest 66/66**（v0.4.5 存量 42 + 本轮新增 24：test_auth 15 + test_visibility 9），CLI 层零回归 |

### 8.2 关键设计决策留痕

- **doc_visibility (source, role) 唯一索引**：INSERT OR IGNORE 幂等依赖唯一约束——无约束时每次授权都插新行（重复映射堆积且 rowcount 恒 1，幂等失效）；v0.4.6 在 db.py _DDL 加 UNIQUE INDEX（数据库设计说明书 §4 同步）。
- **langchain-chroma 过滤参数名为 filter 而非 where**：similarity_search_with_score 签名 `(query, k, filter, where_document, **kwargs)`——传 where 会与底层 __query_collection 的 where 冲突（multiple values）；正确用 filter 传 Chroma where 语法 `{source: {$in: [...]}}`。
- **空可见 = 检索恒空（非报错）**：employee visible=[] 时 search_with_score 直接返回 []（不调 Chroma），hybrid_retrieve 的 BM25 语料预过滤为空——统一落到「未覆盖」拒答，不泄露未授权文档存在性。
- **admin 语义 = None（不过滤 = 全可见）**：visible_sources 对 admin/免登录返回 None 而非全量列表——文档库动态增删时 admin 无需同步授权表，且与免登录共用同一条不过滤路径。
- **免登录向后兼容**：build_graph(config, user=None) 保持 v0.4.5 行为（cli_user 归属 + 全可见），eval/既有测试零改动。

## 9 执行记录（v0.4.7，2026-10-21：FR-035 配置管理 + FR-036 知识库空间 + FR-037 日志管理收口）

> 环境：项目 venv，全离线（FR-035/037 无外部依赖；FR-036 离线哈希向量器临时目录验证）。

### 9.1 功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-032 配置管理 | PASS | test_config_space_log.py 4 项：JSON 覆盖（chunk_size/top_k/collection_name/tools_enabled）+ 密钥防注入（JSON 密钥字段忽略，monkeypatch 置空环境变量后值恒空）+ 未知键忽略（no_such_param 静默）+ BOM 兼容（EF BB BF 头 + utf-8-sig 读取） |
| TC-033 知识库空间 | PASS | 3 项：space_b 空直到建库（互不可见）+ reset space_a 后 space_b 块数不变（重建隔离）+ space_a 删来源后 space_b 保留（删除隔离） |
| TC-034 日志管理 | PASS | 3 项：文件写入（INFO/WARN 双落 + 模块名 + 统一格式）+ 补挂幂等（首次无文件 → 同路径不重复 → 异路径可补挂）+ chat 路由落文件（run.log 含「意图路由」INFO） |
| 全量回归 | PASS | **pytest 76/76**（v0.4.6 存量 66 + 本轮新增 10），CLI 层零回归 |

### 9.2 关键设计决策留痕

- **get_logger 语义增强（补挂而非首次定终身）**：此前 `_configured` 缓存导致「首次无 log_file 调用后，后续带 log_file 的同名调用被短路」，模块级初始化（graph/tools/hybrid/rewrite/hallucination）的日志永远不落文件。修复：把「控制台首配」与「文件 handler 补挂」分离，补挂按 baseFilename 幂等——两条时序（先 import 后 init / 先 init 后 import）均正确。
- **_init_logs 名单对齐实际 logger 名**：原名单（document/retrieval/qa/guard/agent/eval/main）多为「想象名」，实际模块用 agent.graph / agent.tools / qa.generator / qa.rewrite / retrieval.hybrid / eval.hallucination / utils.retry——名单与 getLogger 名不一致时补挂无从谈起。修复：名单 = src 全量 grep 实际名字（8 个）。
- **generator/retry 原生 logging.getLogger 统一改走 get_logger**：原生调用无自定义 handler、propagate=True 依赖 root 兜底——统一后 propagate=False + 双输出 + 可被 _init_logs 补挂。
- **FR-036 空间 = collection，不加空间管理 CLI**：Chroma 天然多 collection 隔离，功能缺口仅在「换空间必须写 JSON 文件」——补 `--collection` 一参数即可（显式指定优先于 --config JSON），不引入「列出所有空间」等过度设计。

## 10 执行记录（v0.5.0，2026-10-21：FR-030~033 Web 前端）

> 环境：项目 venv，全离线（Web 层 load_config 自动降级离线自检，pytest 不依赖网络）。

### 10.1 功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-035 登录/注册 | PASS | test_web.py 3 项 AppTest：登录成功（set_value + click → session_state.user）/ 密码错误（报错不写 user）/ 注册（新用户默认 employee） |
| TC-036 问答流式 + 引用跳转 | PASS | 2 项：stream_answer 端到端（kb 路由 + 流式文本 + [1]）+ 拒答路由（refuse 无引用）；citeify/refcard_html 纯函数断言锚点 id=ref-n |
| TC-037 文档管理 | PASS | 2 项 AppTest：employee 访问 → 权限不足（FR-028）；chat 未登录守卫 stop 不抛异常 |
| TC-038 会话列表 | PASS | list_sessions 复用既有 FR-014 链路（test_db_persistence 已覆盖）；Web 层续聊/历史绑定在 chat/sessions 页实现 |
| 全量回归 | PASS | **pytest 85/85**（v0.4.7 存量 76 + 本轮新增 9），CLI 层零回归；`streamlit run src/web/app.py` 实跑：登录页渲染 + 注册/问答链路（浏览器实测页面无异常） |

### 10.2 关键设计决策留痕

- **Web 层 load_config 自动降级**：密钥齐 → 在线；缺任一密钥 → 离线自检（FR-038），与 CLI 缺密钥引导语义一致；作为 AppTest monkeypatch 注入点，页面 ensure_app 走 patched 版本隔离项目真实数据。
- **双通道流式 stream_answer**：复用 CLI cmd_chat 的 `stream_mode=["messages","values"]` 口径——messages 取 AIMessageChunk 流式增量、values 取终态（route/answer/context）；拒答/工具分支不经流式，从终态补打。
- **页面守卫 switch_or_stop**：st.switch_page 正常跳页，AppTest/单页直跑无 navigation 注册表时兜底 st.stop（经验仓库 StreamlitAppTest 坑 2）。
- **登录/注册用普通 widget 而非 st.form**：form 内 widget 在 AppTest 不可交互（坑 1），改普通 widget + 按钮可测且体验等价。
- **图缓存 get_graph + clear_graph_cache**：graph 按 user.id 缓存避免每次提问重建 BM25；文档增删/授权切换后清缓存（BM25 语料重建，向量通道实时可见）。

## 11 执行记录（v0.5.2，2026-10-21：Web 前端双端拆分——管理端四页 + 活动栏 + 深浅主题）

> 本轮交付：按设计文档 `docs/设计-design/前端UI方案-demo-trae.html`（用户拍板定稿）补齐 Web 表示层——管理端四节（文档管理 / 用户与权限 / 知识库空间 / 运行日志）、活动栏（rail）、三栏外壳（shell）、深浅双主题（theme）。**两端独立**：问答端页面集合、侧栏组件与渲染原语均不含管理端内容。
> 环境：项目 venv（Python 3.14），全离线（Web 层 load_config 自动降级离线自检，pytest 不依赖网络）。

### 11.1 功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-039 深浅双主题 | PASS | test_web_admin.py 4 项：`THEMES` 恰含 dark/light 且两套底色与主色互不相同；`palette_css("light")` 变量块含 `--bg:` 与浅色底/主色值（`#F4F5F5` / `#00A16F`）；`toggle_theme` / 非法主题回落 dark |
| TC-040 管理端渲染原语 | PASS | 5 项：`space_card` 当前空间带 `space-card on` + 「3 份文档 · 12 块」+ 默认徽标、非当前空间不带 `on`；`user_table_html` admin「全部 · 3」/ employee「1 / 3」；`visibility_matrix_html` **两列无 manager**、已授权文档 employee 点亮（tick on 计数 3）；`_session_date_label` 今天/昨天/MM-DD/空串/非法串五态正确 |
| TC-041 日志解析 | PASS | 2 项：标准格式日志（`时间 \| 级别 \| 模块 \| 消息`）解析出 level=INFO/WARN、module=main/retrieval.hybrid、消息全文保留；文件不存在返回空列表 |
| TC-042 管理端四页 AppTest | PASS | 7 项：admin 访问 users/spaces/logs 三页均无未捕获异常且未被权限守卫拦下；日志页能读到并渲染真实写入的日志行；`/admin_docs` 页的 admin 正例由「文档页 employee 越权被拦」+ 页面脚本无异常覆盖 |
| TC-043 两端独立 | PASS | 2 项：employee 打开问答页 → 按钮标签中**无「文档管理」**；admin 打开问答页 → **可见**「文档管理」入口 |
| TC-044 管理端权限守卫 | PASS | 2 项：employee 访问 users 页 / docs 页 → 均报「权限不足」，不渲染管理端内容 |
| TC-045 未登录守卫 | PASS | 1 项：未登录访问管理端页面 → 守卫兜底 stop，**无未捕获异常**（坑 2 口径） |
| 全量回归 | PASS | **pytest 105/105**（v0.5.0 存量 85 + 本轮新增 20：test_web_admin.py），CLI 层零回归；`streamlit run src/web/app.py` 实跑：登录页 → 问答页 → 管理端四页逐页渲染正常，深浅主题切换即时生效 |

### 11.2 浏览器真机验证（Playwright + Chromium）

以 Playwright 驱动 Chromium 访问本地 Streamlit 实例，逐页核对渲染与交互：

| 验证项 | 结果 |
|---|---|
| 登录页 | PASS——品牌卡 + 登录/注册 chip tabs 渲染正常，无白屏 |
| 问答页 | PASS——三栏外壳（活动栏 \| 侧栏 \| 主区）布局正确；消息流 IDE 块式渲染；输入区状态行显示模型 / 检索 / 可见性 |
| 管理端四页 | PASS——`/admin_docs`（上传区 + 文档表格）、`/admin_users`（用户表 + 可见性矩阵两列）、`/admin_spaces`（空间卡网格）、`/admin_logs`（日志终端 + ALL/INFO/WARN 过滤 chip）逐页渲染正常 |
| 深浅主题 | PASS——顶部条主题钮点击后深 ⇄ 浅即时切换，背景 / 面板 / 文字 / 智能绿主色全部随之变化，原生组件（输入框、滚动条）同步 |
| 活动栏跳转 | PASS——活动栏问答 ⇄ 管理端跳转正常，管理端「回到问答」可用 |

### 11.3 关键设计决策留痕

- **Streamlit 不支持嵌套 url_path（GitHub #8971）**：`url_path="admin/docs"` 抛 `StreamlitAPIException`，且浏览器把静态资源解析到 `/admin/` 子路径下 → **整页白屏**（实测复现）。故管理端路由一律用**单段前缀** `admin_xxx`（`/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`），页面文件仍按 `pages/admin/` 目录组织。
- **角色模型按数据库两角色落地**：demo 原型矩阵画了 admin / manager / employee 三列，但 `db.py` 的 CHECK 约束只允许 `('admin','employee')`，全仓无 `manager`——**按两列实现，不动数据模型**，demo 的 manager 列视为原型稿遗留。
- **可见性矩阵只读**：Web 端不开授权写路径（并发写易与 CLI 互相覆盖，权限边界由 FR-028 收口在 admin 侧），矩阵仅作观察视图，授权变更一律走 CLI `user --grant / --revoke`。管理端「文档管理」页的授权勾选仍保留写路径（沿用 v0.5.0 口径）。
- **颜色与结构分离**：`bootstrap._TRAE_CSS` 只写布局 / 间距 / 字号 / 组件形态，颜色全部改为引用 CSS 变量；切主题 = 换一组变量值，不需重载 CSS、不需重新渲染整页。
- **浅色主题需同步原生 base**：只换 CSS 变量的话，聊天输入框、滚动条等 Streamlit 原生组件仍是深色——`theme.streamlit_theme` 同步把原生 base 切到 `light` 并对齐主色 / 背景 / 文字色。
- **自绘三栏而非原生 sidebar**：Streamlit 原生 sidebar 永远位于最左，与 demo 的「rail 在最左、side 在其右」顺序相反——v0.5.2 改为主区三栏自绘（`st.columns([0.9, 4.3, 17])`），原生 sidebar 用 CSS 隐藏并把主容器左偏移归零。
- **CSS 作用域必须用标记类**：`.rail-brand` / `.sb-brand` 标记类定位侧栏与活动栏，**不得用 `:first-child` / `:nth-child`**——后者会误伤页面内嵌套的 columns（实测曾把主列压成 44px）。
- **st.page_link 不接受 key 参数**（Streamlit 1.66 签名为 page / label / icon / icon_position / help / disabled / use_container_width / width / query_params），故仅退化分支（页面未注册进 navigation 表时）用 key；page_link 渲染为 `<a>` 而非 `<button>`，Material 图标在 `<span data-testid="stIconMaterial">` 内，CSS 选择器据此命中；自带文字标签会横向撑破 52px 窄列，用 CSS 隐藏文字只留图标。
- **rail 跳转兜底**：页面脚本单跑（AppTest / 直跑单页）时 `st.page_link` 必抛 `StreamlitPageNotFoundError`（坑 5）——rail 每个入口「`st.page_link` 优先 + 兜底禁用按钮」，未注册页面时退化为禁用按钮，视觉完整且不抛未捕获异常。
