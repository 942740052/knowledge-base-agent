# 企业知识库 Agent（毕业设计）

> 论文题目：基于大语言模型的企业知识库智能问答系统设计与实现
> 项目性质：毕业设计（论文 + 系统双重交付）
> 独立仓库：Gitee 单独维护（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 当前版本：**v1.9.9**（**附件强制作答丢弃低分检索噪声**：v1.9.8 用户实测发现附件提问「使用咖啡机的第一步是什么？」引用来源卡混入「简历写作规范」「AI产品知识库」等 4 条无关来源——根因是附件在场且检索低分（`should_refuse` 命中 + `attachment_docs` 非空 → 强制 kb 作答）时，**低于拒答阈值的噪声片段仍被 `classify_node` 原样带出**（本例最高分 0.0002 << 阈值 0.50），被 `format_docs` 编号进提示词并全量产出引用明细，引用卡照单全收。修复口径「**显式圈定保留，隐式噪声丢弃**」：① 附件在场强制 kb → `context: []` **丢弃**（附件是用户显式圈定的唯一答案来源，低于阈值按其语义即「知识库无相关内容」，编号进提示词只会稀释注意力、污染引用卡）；② @ 限定在场强制 kb → **保留不变**（指令型提问与切片语义相似度天然偏低，v1.8.1 结论，展示范围正是用户所需）；③ 正常 kb 高分命中 → 保留不变。实测：同题引用来源卡只剩「咖啡机使用说明.md（用户附件）」，回答正文不变；pytest **162/162**）← v1.9.8（**无效 @ 引用显式 400 + 附件来源标注**：按交接文档遗留清单落地两项修复——① 无效 `mention_sources` 修复前静默过滤、交集空后默认（hybrid）链路**转 `web` 联网**，与「只依据 @ 文档回答」的显式意图相悖；新增 `api/chat.py::_validate_mentions`，不存在 / 用户不可见的 source 一律 **400「引用文档不存在或不可见」**（统一文案不回显具体 source，防探测存在性）；② 附件与知识库引用共用编号体系，模型答对附件内容却声明「并非来自附件」——新增 `qa/prompt.py::ATTACHMENT_SECTION` 常量贯穿三处：`format_docs` 附件片段带「（用户附件）」前缀、`build_prompt(has_attachment=)` 追加来源辨析条款（附加条款改 5 起动态编号）、`citation_details` 引用明细新增 `attachment` 布尔，前端引用卡据其渲染蓝色「用户附件」徽标。**附带修复前端缺口**：`chatStream` 的 fire-and-forget async 体内 throw（含既有 400：智能体停用 / 附件过期 / 参数非法）从未被接住——未处理 rejection + `streaming` 永远停在「生成中」；新增 `onError` 回调，`ElMessage.error` 弹后端文案并复位生成态。实测：无效 mention 400 / 附件回答明确声明来源 / 引用卡徽标（浏览器 E2E 截图确认）/ 推荐问题「公司年假有几天？」「报销流程是什么样的？」随 Tavily key 就位全部 `route=web` 真实作答（v1.9.6 遗留「空壳推荐问题」兑现）；pytest **161/161**）← v1.9.7（**会话明细归属校验 + 文档归类目标校验 + Tavily 联网实测**：v1.9.6 收口后继续回归其余模块（会话历史 / 文件夹 / 记忆 / Wiki / 附件 / 产物 / 任务中心 / 空间上传删除 / 重索引），挖出 2 处真实缺陷并修复——① `GET /api/sessions/{id}/history` 只按 id 查记录、不校验归属，实测 demo 账号可读到 admin 的问答历史；新增 `db.get_session_user()`，非 admin 且非本人一律 **404**（不泄露会话是否存在），admin 保留全量查看；② `POST /api/docs/move` 接受任意 `folder_id`（实测 999999 返回 200 并落库，留下悬空数据），新增 `db.folder_exists()` 前置校验，目标目录不存在返回 **400**，`folder_id=None` 仍允许移出；测试补「员工越权 404 / admin 可读 200 / 不存在目录 400 / 存在目录 200 且 doc_count=1 / 删目录后归 None」，pytest **158/158**。同步用用户提供的 TAVILY_API_KEY 写入项目根 `.env`（已 gitignore），重启后实测「今天上海天气」深度推理 `route=web` 分点带引用、「最近 AI 行业新闻」快速问答 `route=tools` 真实取数）← v1.9.6（**检索召回宽度修正 + 文档统计口径对齐**：用户选「修检索召回参数（推荐）+ 修文档统计口径（推荐）」——① 混合检索 RRF 融合后**固定截前 10** 会把「只在单通道靠前、双通道融合后排名 11+」的正确切片挡在重排之外（实测「简历写作规范推荐的结构」只答出第 6/7 部分 0.8087；对照题直接 `web` 回落「资料未给出」）。修复：`hybrid_candidate_k` 默认 **8→16**、范围 **4–16→4–32**，新增 `RERANK_CANDIDATE_FACTOR=2` 改为取 `候选 × 2` 进重排，不再硬编码 10；② `get_doc_stats` 只读 `doc_meta` 导致 **CLI 入库文档漏统计**（2 篇/17 块 vs 实际 4 篇/28 块），改以**向量库 `list_sources` 为主表**、`doc_meta` 仅补索引状态与文件夹，口径与 `/api/docs`、`/api/spaces` 对齐。实测：结构题 0.8087→**0.9214**（1–7 完整输出，引用 4）、对照题 `web`→**`kb` 0.9584**、统计 **4 篇/28 分块**；pytest **158/158**）← v1.9.5（**Text2SQL 只读查询 + 按类型拆分块数 + 有界多轮 ReAct**：v1.9.4 收口时 §21.6 记下两条遗留项，用户要求「测试一下刚才提到的遗留项：Text2SQL 和按类型拆分块数」——实测 5 例判定**两条都是真实未实现而非隐藏 Bug**（Text2SQL 三题全部 `route=fallback`，只给通用 SQL 教程无真实数字；分块数只有总数，追问「markdown 文件有多少分块」因缺主体词落 `fallback`）。用户选择「两项都补」，本轮补齐：① 新增 `query_db` **只读 SQL 工具**——四层安全闸（SQLite `mode=ro` URI 连接，写操作由引擎级拒绝 / 语句白名单仅单条 SELECT·WITH，禁多语句·注释·DDL·DML / 13 张业务表白名单 + `sqlite_master` / 敏感列脱敏 password·api_key·token 等）+ 自动补 `LIMIT 100`，校验顺序**先表白名单、后敏感列**（否则 `secret_table` 的拦截文案会错位到「敏感列」）；② `get_doc_stats` 三维改**双计数桶**——folder / type / status 每项同时输出「N 篇 / M 分块」；③ 意图正则补「分块/切片 + 数量词」「markdown/md/docx/pdf/txt/word + 分块」两分支，新增 `query_db` 分支（用「表里 / 表内 / 张表 / 数据表 / SQL」限定词，「整理成表格」不误判）；④ 单轮 ReAct 无法完成「先查表清单、再逐表计数」，抽出**有界多轮 ReAct** `_react_with_tools(max_rounds=3)`，超限即停 + 终答为空给可读兜底；⑤ 种子 `seed_version` 5→6 给数据分析师补 `query_db`（共五项），`<4` 分支顺带补预设有工具的清单，修复 v1.8.3 跨版本升级漏工具。实测 7 例：qa_record 106 条 / user 角色 4+2 / 13 张表行数清单 / 写操作不进工具链 / 显式删库被模型只读拒绝 / 按类型 `.docx 1 篇·1 分块` + `.md 1 篇·16 分块` / 追问 markdown 16 分块；pytest **157/157**）← v1.9.4（**修复覆盖面专项验证 + 数据分析师真实取数**：v1.9.3 收口后用户要求「测试一下其他的，看修复的是片面还是全面，并测试一下数据分析」——换 **20 个跨场景用例**复测（5 种日期写法 × 快速/深度、汇率 / 天气 / 菜谱 / 概念 / 知识库命中 / 严格拒答 / 闲聊 / 员工 / 双城对比 / 纯计算），**结论：v1.9.3 修复覆盖全面成立**，非单点修补。专项验证中查出唯一真缺陷——数据分析师自带的推荐问题「统计一下知识库里各类文档的数量」**没有对应取数工具**（只有时间 / 天气 / 员工 / 联网），必落 `fallback` 输出通用框架，属对用户的空壳承诺。修复：① 新增 `get_doc_stats` **真实取数工具**（读 `doc_meta` 表统计文档数与分块数，按文件夹 / 扩展名 / 索引状态三维分组，支持 `group_by` 参数；库缺失 / 表空 / 读取异常一律降级为可读文本提示不抛异常）；② 意图规则三分支——「知识库/文档/资料 + 数量词」双向顺序 + 「文件类型/索引状态/文件夹 + 统计词」承接多轮追问，列举型提问（「都收录了哪些文档」）不误判；③ 种子升 `seed_version` 4→5，**只给预设有 tools 的内置智能体补清单**，其余仅推版本号（避免清空用户自选工具）；④ `GET /api/tools` local 组改从 `TOOL_CATALOG` 同源下发，新增 `test_tool_catalog_matches_registry` 双向断言（目录 ⊆ 注册表 + 内置智能体勾选工具可装载），把「推荐问题有、工具没有」变成红灯；实测推荐问题 / 换语序 / 多轮追问三条全部 `route=tools` 并输出真实统计表格（2 篇 / 17 分块）；pytest **144/144**。另用同题对照实验澄清一次误判：同一问题在默认 / 严格库 / 数据分析师分别走 `web` / `refuse` / `fallback`，但换成普通提问三者都能 `kb` 命中——差异源于**指令型提问与切片语义相似度天然偏低**，各智能体按低分策略分化，属设计口径而非缺陷）← v1.9.3（**联网召回质量升级**：用户实测「快速的可以，为什么深度的反而不行了」——同一句「英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么」，快速问答答出四队全败，深度推理却说「只确认赛程、比分查不到」。复现三条根因：① 日期正则只认「月」字，「202610.24日年」这类**混写**漏过规范化（补 `2026.10.24` / `2026/10/24` / `2026-10.24` / `2026-10.24` / 尾巴「日号年」等形态，月份/日越界仍原样保留防误改编号）；② **检索深度不足**——`basic` + 5 条召回的只是赛程前瞻稿，比分完全不在结果集内；切 `advanced` + 8 条后 Tavily 自生成的摘要即含逐场赛果（AL lost to KC、BLG to MKOI…）；③ 每条 content 截断 300 字过于激进（提到 1000 字），摘要段未标优先级（改标「【联网搜索摘要（多来源整合）】」并在提示词要求优先采信）；另加固**数据口径**——比分/胜负/名次/金额只能照抄，资料未给一律写「资料未给出」，禁止凭赛制推算（此前深度推理会把赛程表补成「四队全败 0:1」再自我撤回）；同 thread 先快速后深度复测两轮均 `route=web` 且四队对手齐全；pytest **137/137**）← v1.9.2（**口语日期检索规范化 + 默认链路联网**：用户实测同题三个入口结果不一致——深度推理/快速问答答「只查到赛程、查不到赛果」，「默认」答通用知识。复现归因两条：① 查询词「英雄联盟202610月24号的…」年月日连写且缺「年」，搜索引擎把它当普通字符串，召回到**赛前预告稿**而非赛后战报稿（换成「2026年10月24号」即召回 BLG 0:1 MKOI）；新增纯函数 `normalize_web_query()`，在 `web_search` 调 Tavily 前把 `202610月24号` 规范成 `2026年10月24日`（月份/日越界原样保留，防误改编号）；② 「默认（不用智能体）」`agent=None` → `agent_type=rag` / `web_enabled=False` → 未命中只走兜底闲聊；改为**非离线时按 `hybrid` 处理**（先库后网，未命中自动联网），离线仍按 `rag` 保持演示与测试口径；前端默认项文案改「默认 / 先库后网」+ title 说明；用**用户原句**复测三链路全部 `route=web` 且均答出 BLG 0:1 MKOI；pytest **136/136**）← v1.9.1（**知识库未命中自动联网 + 回答来源可辨**：用户实测「知识库没有的内容」只走通用知识兜底、体感很笨——根因是四个内置智能体全为 `agent_type='rag'` / `web_search=0`（v1.8.2 建种子默认值），而路由只有 `hybrid` 且联网开关打开才转 `web_node`，叠加 `TAVILY_API_KEY` 未配置。修复：① 种子升 `seed_version` 3→4，**快速问答 / 深度推理改为 `hybrid` + `web_search=1`**（知识库问答仍 `strict_kb` 拒答、数据分析师仍 `rag` 不变）；升级分支只覆盖行为列，**不覆盖用户改过的 name/description/prompt/bindings**；② 存量 `app.db` 已幂等迁移并逐行核对；③ 前端新增**回答来源徽标**（知识库依据 / 联网检索 / 通用知识 · 知识库未命中 / 未作答 · 知识库无相关内容 / 通用对话 / 工具调用），数据源为 SSE `final.route`；④ Tavily key 走用户环境变量（不入 Git），未配置时如实提示「网络搜索未启用」而非假装作答；pytest **135/135**、真实联网实测 `route=web` 且回答带 `[1][2]` 来源标注）← v1.9（**知识库空间文档管理 + 问答检索参数面板**：空间从「占位的集合列表」升级为**按授权口径划分的真实文档域**——`GET /api/spaces` 返回两空间统计（文档数 / 内容块 / 内容节 / 最近索引时间），空间内文档列表 + 上传（按空间自动授权：shared → 员工可见，private → 仅管理员）+ 移入 / 移出 + 文档详情（分节标题、切片数、索引时间、授权状态）+ 原文下载（`fetch` + `blob` 带 Bearer，后端路径严格限定 `data_dir` 内）；物理上两空间共用同一 Chroma collection，**检索内核零改动**。问答页新增**检索参数面板**（top_k / hybrid_candidate_k / 拒答阈值 / 重排拒答阈值 / 温度 / 检索模式），参数经 `dataclasses.replace` 生成**请求级 Config 快照**（每请求重建图，无全局污染），默认值与范围由 `GET /api/retrieval/defaults` **与 Config 同源下发**，白名单外的键 / 越界值一律 400；前端 localStorage 记忆 + 改动标记点 + 一键恢复默认；pytest **134/134**）← v1.8.5（**模型配置字段校验与生效来源可观测**：用户发现模型选择器出现「DeepSeek ??」——非 UTF-8 客户端（PowerShell 默认编码）POST 中文名时汉字被逐字替换成问号并原样落库；同时「默认（内置）」不显示实际落点，容易被误认为另一个内置模型。修复：① 写入侧新增 `_clean_text/_clean_base_url/_clean_api_key`——name/model_name 含 `?`（编码损坏特征）、控制字符、超长一律 400，base_url 必须 `http(s)://` 且无空白，api_key 内部空白 400（防误粘贴换行），POST/PATCH 同口径；② 新增 `GET /api/model-configs/effective` 返回 `{source: db/env/none/offline, config, env, warnings}`，与 chat.py 优先级链同口径，默认行缺 Key / 无任何配置时给出可读告警；③ 模型管理页新增「当前生效」条（来源 + base_url + 告警变色），表单预校验同口径并回显后端 400 文案；④ 对话页「默认（内置）」新增副标题显示实际落点（智能体专属模型 / DB 默认行 model_name / 未配置）；pytest **129/129**）← v1.8.4（**智能体类型 × 网络搜索联动校验**：修复「两套开关各读各的」——v1.8.2 引入的 `agent_type`（rag/web/hybrid）与 `web_search` 独立读取，可组合出矛盾状态：`web` + 关联网仍走 `web_node` 直调搜索（开关关不掉）、`hybrid` + 关联网时「未命中转网」永不触发等同 rag。统一以 `agent_type` 为唯一事实来源，三处口径一致：① 后端 `_validate_config` 用「库中现值 + 本次改动」合并判定，`web/hybrid` 未开联网直接 400（PATCH 只改类型或只关开关都拦得住）；② `build_graph` 读侧归一化 `web_enabled = web_search or agent_type in (web, hybrid)`，兼容历史脏数据；③ 前端 `webForced` 计算属性——类型切到 web/hybrid 时自动置开并锁定开关（`disabled` + 行半透明），副文案改为「联网能力已强制启用」；pytest **128/128**）← v1.8.3（**智能体行为真正差异化**：用户实测反馈「深度推理不像深度推理」——三项根因全修：① 新增 `strict_kb` 严格库模式（`agent` 表第 19 个扩展列）：未达重排阈值即拒答并说明「该智能体仅依据企业知识库作答」，不做通用知识兜底、也不转全网搜索；② 新增推理脚手架 `_REASONING_DIRECTIVE`（先拆解问题（目标/约束/子问题）→ 分步推理并逐步给依据 → 结构化结论），注入 kb / fallback / web / direct / tools 全部作答节点，兜底分支为 reasoning 单独提供不限 150 字的展开式提示词；③ 内置 4 种子按行为重写（快速问答 fast + 512 tokens + 150 字口径 / 深度推理 reasoning + 2048 tokens + 结构化拆解 / 知识库问答 strict_kb 严格拒答 / 数据分析师 reasoning + 3 个取数工具 + table 技能 + 0.1 温度），种子升级 `seed_version=3` 只补行为列、不覆盖用户已改的人设；④ 生成链路新增空响应护栏——上游返回 0 token 自动重试一次，仍空则返回可感知提示而非空白回答；⑤ 默认模型由免费 `kimi-k3-free` 换为 `deepseek-chat`（K3 保留可选）——实测同一问题四智能体回答 **121 / 1624 / 70（严格拒答）/ 1903 字**，形态肉眼可区分；pytest **126/126**）← v1.8.2（**智能体企业级配置全量对齐 WeKnora + 全功能 E2E 检验**：`agent` 表 18 个扩展列覆盖「基础 / 知识检索 / 能力扩展」三大分区 19 项配置，且每项均由对话链路真实消费——运行模式 fast/reasoning（fast 跳过改写）、智能体类型 rag/web/hybrid（web 直连全网、hybrid 未命中转网、kb_enabled=False 纯对话）、专属模型 + temperature/top_p/max_tokens 覆盖、history_rounds 历史上限、欢迎语 + 推荐问题、bindings 收窄检索、web_search 工具装载、attachment_enabled 附件闸、tools 按 id 过滤、MCP stdio/sse/streamable_http 拉起（失败降级）、skills 提示词注入、long_term_memory 记忆开关、enabled 停用 400；新增 `GET /api/agents/catalog` 能力目录（与 `TOOL_CATALOG`/`SKILLS` 同源）+ 非法工具/技能/MCP 400 校验 + PATCH 空值守卫；前端 AgentsView 双栏配置对话框、工具箱技能组同源渲染；同轮 E2E 修复登录响应 `password_hash` 泄露、删除文档 `data/` 源文件残留、个人中心版本号陈旧、测试连接文案重复、max_tokens 步进校验；pytest **119/119** + 浏览器全功能 E2E）← v1.8.1（**用户实测反馈四项修复**：① @ 限定在场低分不再拒答——「总结一下」等指令型提问与切片语义相似度天然偏低，classify_node 信任用户圈定范围强制 kb 作答；② 模型/智能体选择弹层改为**向上展开**（is-up: translateY(-100%)，输入卡贴近视口底部不再溢出）；③ 模型配置**真实连通性测试**——`POST /api/model-configs/test` 真调一次 /chat/completions（404 自动补 /v1 重试并提示规范格式），模型管理页「测试连接」按钮 + 成功/失败结果条；④ 侧栏右缘**拖拽调宽**——6px 热区 200~420px 自由拖动 + localStorage 持久化，拖到下限自动收起、右拖重新展开；pytest 113/113）← v1.8（**全面对齐 WeKnora 二期·四能力**：Stage A 模型管理 ✅——`model_config` 表 + `/api/model-configs` CRUD（admin 管控 / 全员可读 / api_key 脱敏不回显）+ 对话链路按 `model_id` 或默认行即时构建模型实例（离线测试口径不变）+ 模型管理页第三方配置卡 + 问答页模型选择弹层（选择持久化）；Stage B 智能体 ✅——`agent` 表（内置 4 种子：快速问答/深度推理/知识库问答/数据分析师）+ `/api/agents` CRUD（内置可编辑禁删）+ 对话链路 `agent_id` 注入人设 prompt、bindings 绑定文档收窄检索范围（与可见性取交集）+ 智能体页改后端驱动（admin 可新建/编辑/删除）+ 问答页智能体选择弹层（`?agent=` 兼容 legacy）；Stage C @知识库 ✅——对话输入区 @ 按钮/`@` 键弹层（搜索+多选，数据源复用 GET /api/docs 可见性口径），`mention_sources` 与可见性/智能体绑定取交集后限定检索（越权静默过滤、交集空拒答），发送即清空并展示「已限定 N 篇文档」徽标；Stage D 附件 ✅——`POST /api/chat/attachments` 上传解析为临时全文（进程内存态 1 小时过期，.md/.txt/.pdf/.docx）+ 编入编号资料（source=附件名引用照常标注）+ 检索未命中/低分时仍强制 kb 以附件作答 + 问答页回形针附件 chips（发送即清空）；pytest **113/113**）← v1.7（**全面对齐 WeKnora 第二期 · 四 Stage**：① **问答体验深化**——SSE stage 事件三步指示条「改写/检索/生成」（运行脉冲/完成打勾）+ **引用切片浮层**（`chunk_index` 定位切片原文 `GET /api/docs/chunk`，旧索引降级提示）+ 重新生成 + 问题大纲锚点条；② **知识库管理深化**——文件夹树（CRUD + 文档归类）+ **切片抽屉**（切片浏览 / 编辑重嵌入，SQLite `chunk` 双写表 + Chroma 同 chroma_id 覆盖）+ 重索引队列 + **任务中心**（阶段时间线）；③ **平台能力补齐**——**长期记忆**（Agent 抽取 pending → 个人中心确认 → 注入问答 prompt，与资料冲突以资料为准）+ 模型目录只读页 + **⌘K 命令面板**；④ **Wiki 与知识图谱**——LLM 生成 `[[]]` 互链 Wiki 页 + 自绘 SVG 力导向图谱；pytest **99/99**）← v1.6（**对齐 WeKnora 企业级形态**：应用壳改「无顶栏纯侧栏 260px」（可收起 72px、<960px 自适应）——品牌行 + 主导航 5 项 + 管理分组 + **侧栏会话区**（点击续聊/事件驱动刷新）+ 底部用户卡；登录页改 WeKnora 式「左右分栏 + 纯 CSS 品牌轮播」，右表单原生校验（口径与后端一致）；**新增智能体页**（4 预设一键发起）/ **产物页**（问答引用知识产物自动聚合沉淀，citations 派生不建新表）/ **工具箱页**（工具注册表 + MCP 状态只读一览）；新增统一页头组件 PageHeader 覆盖 8 个存量页；后端新增 `GET /api/artifacts`、`GET /api/tools`；pytest 90/90 + Puppeteer 全页面实测）← v1.5.2（**来源卡聚合 + 正文加粗**：同文件多片段合并单卡——文件名 + 「N 处」徽标 + 节标题胶囊，不再重复完整路径；`**加粗**` 正常渲染；pytest 90/90）← v1.5.1（**前端缓存策略根治**：`app.py` 新增 `cache_control` 中间件——HTML 入口 `no-cache` + `/assets/` 长 hash 资源 `immutable` 一年缓存，发新版浏览器自动拉取，根治「需手动 Ctrl+F5 强刷」）← v1.5（**主界面全站重构**：9 页统一「暖白石灰 + 翡翠点缀」设计语言（与登录页同源 `--zhiku-*` 令牌）、新增管理总览/知识库概览/个人中心三页、SPA history 路由刷新回退，pytest 90/90）← 历史：v1.2（**Streamlit 表示层彻底移除**：`src/web/` + `.streamlit/` 删除、auth_jwt/stream_answer 内聚归一至 `src/api/`、streamlit 依赖与 6 个 web 测试文件移除，pytest 86/86；主入口唯一为 FastAPI :8000）← 更早：v0.8.0（Web 前端**第三轮精修**：**登录页单卡片 3D 翻转** + **组件风格统一** + **信息层级清晰** + **交互反馈完整** + **卡片化布局** + **文字可读性治理** + **JWT 无状态登录态**；核心引擎 + 表示层全部就绪）+ **v1.1 前后端分离已落地**（FastAPI 网关 + Vue 3 SPA，业务内核原样复用，见《前后端分离演进方案-architecture-evolution.md》）+ **v1.1.1**（Vue 登录页企业级改版：左右分栏 + 视口锁定 + 第三方登录占位）

> 前后端分离演进（v1.1）进展：**阶段 1 API 化 ✅**（`src/api/` FastAPI 网关：REST + SSE + JWT `Authorization` 头鉴权，pytest 197/197）→ **阶段 2 Vue 3 SPA ✅**（`frontend/`：登录/问答/会话/管理端四视图 + SSE 流式 + 路由守卫）→ **阶段 3 收尾 ✅**（静态托管 `frontend/dist` + 前后端联调验证打通）→ **v1.1.1 收尾迭代 ✅**（Vue 登录页左右分栏改版 + EP 主色对齐翡翠绿 + Streamlit 弃用口径记录）→ **v1.2 Streamlit 移除 ✅**（`src/web/` 删除 + 依赖内聚归一 + pytest 86/86 回归）→ **v1.3/v1.4**（登录页极简重构 + 密码策略统一 / 知识库未命中兜底闲聊）→ **v1.5 主界面重构 ✅**（设计稿驱动：10 页高保真 → Vue 落地，9 页改版 + 3 新页 + SPA 回退，pytest 90/90）→ **v1.5.1 缓存策略根治 ✅**（`cache_control` 中间件：HTML `no-cache` / assets `immutable`，发新版免手动强刷）→ **v1.5.2 来源卡聚合 ✅**（同文件片段合并单卡 + 仅显示文件名 + `**加粗**` 渲染）→ **v1.6 对齐 WeKnora ✅**（纯侧栏应用壳 + 登录页轮播改版 + 智能体/产物/工具箱三新页 + PageHeader 统一页头 + /api/artifacts / /api/tools 两端点，pytest 90/90）→ **v1.7 全面对齐 WeKnora 第二期 ✅**（四 Stage：问答 stage 指示条 + 引用切片浮层 + 重新生成 / 文件夹树 + 切片编辑重嵌入 + 任务中心 / 长期记忆 + 模型目录 + ⌘K 命令面板 / Wiki 生成 + 知识图谱，pytest 99/99）→ **v1.7.1 Wiki 图谱修复 ✅**（图谱 0 边根因：prompt 未注入真实页面标题致模型编造关联全部匹配失败；修复为注入标题列表 + 严禁列表外引用，pytest 100/100）→ **v1.8 对齐 WeKnora 二期 · 进行中**（Stage A 模型管理 ✅：model_config 表 + /api/model-configs CRUD + 对话按 model_id/默认行即时构建模型 + 模型管理页配置卡 + 问答页模型选择弹层，pytest 102/102；Stage B 自定义智能体 ✅：agent 表 + 内置 4 种子 + /api/agents CRUD（内置可编辑禁删）+ 对话 agent_id 注入人设/bindings 收窄检索 + 智能体页后端驱动 + 问答页智能体选择弹层，pytest 106/106；Stage C @知识库限定检索 ✅：@ 按钮/`@` 键弹层多选文档 + mention_sources 交集限定检索 + 发送即清空与「已限定」徽标，pytest 109/109；Stage D 对话附件 ✅：/api/chat/attachments 上传解析临时全文（内存态 1 小时过期）+ 编入编号资料引用标注附件名 + 检索未命中仍强制 kb 以附件作答 + 问答页附件 chips，pytest 113/113）→ **v1.8.1 用户实测反馈修复 ✅**（@ 限定低分强制作答 + 弹层向上展开 + /api/model-configs/test 真实连通性测试 + 侧栏拖拽调宽 200~420px 持久化，pytest 113/113）→ **v1.8.2 智能体企业级配置 ✅**（对齐 WeKnora 创建智能体三大分区 19 项配置全量落库且逐项被对话链路消费 + `GET /api/agents/catalog` 能力目录同源 + 工具箱技能组真实下发 + 非法工具/技能/MCP 400 校验 + 前端双栏配置对话框 + 浏览器全功能 E2E 修复 5 处缺陷，pytest 119/119）→ **v1.8.3 智能体行为差异化 ✅**（`strict_kb` 严格库模式（第 19 扩展列）+ 推理脚手架注入全部作答节点 + 兜底分支 reasoning 专用展开式提示词 + 内置 4 种子按行为重写（seed_version=3 只补行为列）+ 生成空响应重试护栏 + 默认模型切 deepseek-chat（K3 保留可选）；同题实测 121 / 1624 / 70 严格拒答 / 1903 字，pytest 126/126）→ **v1.8.4 智能体配置联动校验 ✅**（`agent_type` 为唯一事实来源：`web/hybrid` 必须开 `web_search`——后端 POST/PATCH 合并现值 400 校验 + 图运行时归一化兼容旧脏数据 + 前端类型切换自动开启并锁定开关；pytest 128/128）→ **v1.8.5 模型配置校验与生效来源 ✅**（写入侧 `_clean_text/_clean_base_url/_clean_api_key`：名称/模型名含 `?`（编码损坏特征）/ 控制字符 / 超长 400，URL 必须 http(s) 无空白，Key 内部空白 400（POST/PATCH 同口径）；新增 `GET /api/model-configs/effective` 返回 `{source: db/env/none/offline, config, env, warnings}` 与优先级链同口径；模型管理页「当前生效」条 + 表单预校验 + 后端 400 回显；对话页「默认（内置）」显示实际落点；pytest 129/129）→ **v1.9 知识库空间文档管理 + 检索参数面板 ✅**（`GET /api/spaces` 两空间真实统计（文档 / 内容块 / 内容节 / 最近索引）+ `GET|POST /api/spaces/{key}/docs` 空间内列表与上传（按空间自动授权）+ visibility POST/DELETE 移入移出 + `GET /api/docs/{source}/detail` 文档详情（分节标题 / 切片数 / 索引时间）+ `GET /api/docs/{source}/file` 原文下载（路径限定 `data_dir`）；空间 = 授权口径视图，物理同库、检索内核零改动；问答页检索参数面板（top_k / hybrid_candidate_k / 双拒答阈值 / 温度 / 检索模式）经 `dataclasses.replace` 生成请求级 Config 快照，`GET /api/retrieval/defaults` 与 Config 同源下发默认值与范围，非白名单键 / 越界值 400，localStorage 记忆 + 恢复默认；pytest **134/134**）→ **v1.9.1 知识库未命中自动联网 ✅**（种子 `seed_version` 3→4：快速问答 / 深度推理改 `hybrid` + `web_search=1`，知识库问答仍 `strict_kb`、数据分析师仍 `rag`；升级只覆盖行为列不覆盖用户改动；存量库幂等迁移；前端七态来源徽标；Tavily key 走环境变量，未配置如实提示；pytest 135/135）→ **v1.9.2 口语日期检索规范化 + 默认链路联网 ✅**（`normalize_web_query()` 检索前把 `202610月24号` 规范成 `2026年10月24日`（越界值原样保留）；`agent=None` 非离线按 `hybrid` 处理（先库后网）、离线仍 `rag` 保演示与测试口径；问答页默认项文案改「默认 / 先库后网」；用户原句复测三链路全部 `route=web` 且均答出 BLG 0:1 MKOI；pytest 136/136）→ **v1.9.3 联网召回质量升级 ✅**（日期正则补 `2026.10.24` / `2026/10/24` / `2026-10.24` / 年份粘连等混写形态，`202610.24日年` 也能规范成 `2026年10月24日`；Tavily 检索参数 `basic/5` → `advanced/8`——前者只召回赛程前瞻稿、比分不在结果集，后者摘要直接给出四场赛果；单条 content 截断 300 → 1000 字；摘要段标「【联网搜索摘要（多来源整合）】」并在提示词要求优先采信；`_WEB_SYSTEM` 与 `_REASONING_DIRECTIVE` 加固数据口径「比分/胜负/名次/金额只能照抄，资料未给一律写『资料未给出』」；同 thread 先快速后深度复测两轮均 `route=web` 且四队对手齐全；pytest 137/137）→ **v1.9.4 修复覆盖面专项验证 + 数据分析师真实取数 ✅**（20 个跨场景用例验证 v1.9.3 修复**覆盖全面**（5 种日期写法 / 汇率 / 天气 / 菜谱 / 概念 / 知识库命中 / 严格拒答 / 闲聊 / 员工 / 双城对比 / 纯计算）；查出唯一真缺陷——数据分析师推荐问题「统计知识库里各类文档的数量」无对应工具；新增 `get_doc_stats` 读 `doc_meta` 真实取数（文件夹 / 扩展名 / 索引状态三维 + `group_by` 参数 + 异常降级文本）；意图规则三分支（含多轮追问「按文件类型分别统计」）；种子 `seed_version` 4→5 只补预设有 tools 的智能体；`GET /api/tools` 与 `TOOL_CATALOG` 同源 + 双向断言防空壳；实测三条均 `route=tools` 输出真实表格（2 篇 / 17 分块）；pytest **144/144**）→ **v1.9.5 Text2SQL 只读查询 + 按类型拆分块数 ✅**（§21.6 两条遗留项实测判定真实未实现 → 新增 `query_db` 只读 SQL 工具（四层安全闸：`mode=ro` / 语句白名单 / 13 表白名单 / 敏感列脱敏 + 自动 `LIMIT 100`）+ `get_doc_stats` 双计数桶（篇数 / 分块数）+ 意图正则补分块追问 + 有界多轮 ReAct（`max_rounds=3`，单轮做不了「查表清单 → 逐表计数」）+ 种子 `seed_version` 5→6；实测 7 例全部 `route=tools` 或受控拒绝，pytest **157/157**）→ **v1.9.6 检索召回宽度修正 + 统计口径对齐 ✅**（回归扫描发现两处真实缺陷：① `hybrid_retrieve` 在 RRF 融合后**固定截前 10**——正确切片在单通道排第 10、融合后排第 18，直接被挡在重排之外，导致「简历结构」只答 6/7 部分、对照题 `web` 回落失败；`hybrid_candidate_k` 8→16、范围 4–16→4–32，新增 `RERANK_CANDIDATE_FACTOR=2` 取 `候选×2` 进重排；② `get_doc_stats` 只读 `doc_meta` 漏统计 CLI 入库文档（2 篇/17 块 vs 4 篇/28 块），改以向量库 `list_sources` 为主表、`doc_meta` 仅补状态/文件夹，与 `/api/docs`、`/api/spaces` 同口径；实测结构题 0.9214 / 对照题 kb 0.9584 / 统计 4 篇 28 分块，pytest **158/158**）→ **v1.9.7 会话越权 + 归类校验修复 ✅**（其余模块写链路回归：`GET /api/sessions/{id}/history` 无归属校验，demo 可读 admin 历史；`POST /api/docs/move` 接受不存在 folder_id 留悬空数据。新增 `get_session_user`（越权 404、admin 全量）+ `folder_exists`（目标不存在 400）；补 5 条断言，pytest **158/158**；Tavily key 写入 `.env` 后联网实测 `route=web` / `tools` 均通过）

---

## 一、项目简介

一个基于 **大语言模型（LLM）+ 检索增强生成（RAG）+ Agent 编排** 的企业知识库智能问答系统：用户上传文档后，通过自然语言提问，系统经**混合检索（BM25 关键词 + 向量语义双通道，RRF 融合）+ Cross-Encoder 重排**找到最相关内容，结合大模型生成**带出处、可溯源**的准确回答；对于知识库未覆盖的问题，系统**主动拒答**而非编造——实测将裸调大模型的幻觉编造率从 25% 压至 0%。

## 二、核心能力

| 模块 | 职责 | 关键技术 |
|------|------|---------|
| 文档处理 | 加载（md/txt/pdf/docx）、切分（中文分隔符 + 节标题块头）、幂等入库、增量更新、按来源删除、来源列表 | langchain-community Loaders / RecursiveCharacterTextSplitter / bge-m3 / Chroma |
| 检索增强 | 混合检索 + 重排 + 双口径拒答判定 | rank-bm25（jieba 分词）/ RRF 融合 / bge-reranker-v2-m3 / Chroma |
| 智能问答 | 提示词构建、带引用流式生成、多轮对话、查询改写（指代消解） | ChatOpenAI 流式 / SqliteSaver 检查点记忆 |
| Agent 编排 | 意图分类路由（知识库/闲聊/兜底闲聊/拒答/**工具**）、多轮记忆、溯源审计落库 | LangGraph StateGraph / 条件边 / add_messages / SQLite |
| 工具调用 | 本地演示工具（时间/天气/花名册）+ 真实取数工具（文档统计 / 只读 SQL）+ MCP 外部工具（stdio）+ 离线规则降级 | LangChain bind_tools / 有界多轮 ReAct（max 3 轮）/ langchain-mcp-adapters / FastMCP |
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
| **设计令牌统一**（v0.7.0） | 全站设计语言真正收敛到一处：色彩 / 圆角 / 阴影 / 字体字号 / 动效全部登记为令牌，页面只引用变量不写死值 | `theme._STRUCT` 结构令牌表 + `design.py` 排版常量 / 翡翠绿 `#10B981` 主色 / 灰阶 `#F8FAFC`·`#F1F5F9`·`#CBD5E1`·`#64748B`·`#1E293B` / 圆角 8·6·4px / 三级阴影 / Inter 字体栈 / 150–200ms ease-out |
| **48px 全局顶部栏**（v0.7.0） | 新增贯穿全站顶部栏：Logo + 产品名 → 全局搜索 → 空间切换 / 主题切换 / 用户头像；**用户信息从侧边栏底部迁至顶部栏** | `nav.topbar()` / `st.container(key="topbar")` + CSS `position: fixed` 自绘 |
| **240px 侧边栏 + 流体内容区**（v0.7.0） | 侧边栏收窄至 240px、选中态改「左侧 2px 绿条 + 浅绿背景」；内容区按页限宽（问答 900px / 管理 1200px），左右边距 24px | `nav.CONTENT_W` / `nav.CONTENT_W_CHAT` / `--content-w` 按页覆写 / 侧边栏可一键收起 |
| **左右分栏登录页**（v0.7.0） | 左侧 40% 品牌价值区（渐变底 + 知识图谱 SVG + slogan + 三条能力点），右侧 60% 垂直居中放 360px 登录卡片；注册页**实时密码强度提示**（弱/中/强）+ **确认密码实时校验** | `pages/login.py` + `design.py` 的 `.login-side` / `.st-key-login_card` / `.pw-strength` |
| **Toast 与二次确认**（v0.7.0） | 操作成功/失败**右上角 Toast** 浮层；删除等**危险操作先弹确认框**（`st.dialog`）再执行 | **新增模块 `src/web/feedback.py`**（`notify` / `render_toasts` / `request_confirm` / `consume_confirm`） |
| **空状态插画**（v0.7.0） | 空白页杜绝：SVG 线性插画 + 引导文案 + 操作按钮 | `design.empty_art(kind)`（doc / chat / search） |
| **暗黑模式适配**（v0.7.0） | 深色主题令牌独立成表（底 `#0F172A` / 面板 `#1E293B`），与浅色**共用同一主色**——登录页与内页绿色无色差 | `theme.THEMES["dark"]` / 顶栏主题切换钮 |
| **登录页单卡片 3D 翻转**（v0.8.0） | 一张卡、正反两面（正面登录 / 背面注册），**取消 Tab 切换**；45:55 分栏 + **≥80px 安全边距**；沿 Y 轴 180° 翻转（`perspective: 1200px` / `backface-visibility: hidden` / 0.6s ease） | `pages/login.py` 的 `st.container(key=f"flip_card_{face}")` + `design.py` 的 `.st-key-flip_card_front/_back` |
| **组件风格统一**（v0.8.0） | 全站同一组件同一形态：输入框**外壳浅色化**（原自带黑底）+ 密码「眼睛」**内嵌透明** + **自定义复选框**（品牌绿填充 + 白勾）+ 表格**表头浅灰底加粗** + 操作列**绿色文字按钮** + 危险操作**红字** | `design.py` 的 `[data-testid="stTextInputRootElement"]` / `[data-testid="stCheckbox"]` / `.tbl-th` / `.act-link` / `[class*="_danger"]` |
| **信息层级清晰**（v0.8.0） | 问答主界面**顶部分层**（第一行面包屑 + 状态标签 / 第二行新建·清空次按钮）；空态**插画放大 + 主文案加粗**、4 个引导问题改 **2×2 浅灰圆角卡**（hover 变浅绿底）；输入框加高至 **48px**；侧边会话条目加**选中态**（左侧 3px 绿边 + 浅绿底）与 **hover 态**（浅灰底） | `pages/chat.py` + `design.py` 的 `.suggest-grid` / `.suggest-item` / `.st-key-sessitem_cur` / `[data-testid="stChatInput"] textarea` |
| **胶囊式分段控件**（v0.8.0） | 运行日志级别筛选由 `st.tabs` 改为**分段控件**：ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红（选中实心底白字）、未选中浅灰底；一个胶囊壳 + 若干药丸项 | `design.py` 的 `.seg` / `.seg-item.on` + `[class*="st-key-seg_xxx_on"]`（**server 端 class 驱动**） |
| **权限树层级缩进**（v0.8.0） | 权限分配改**层级可视化**：父节点 `st.expander` 带展开/折叠箭头 + 文件夹图标 + 计数徽标；子节点**左缩进 26px + 导引竖线 + 横向连接短线** | `pages/admin/users.py` + `design.py` 的 `.tree-group` / `.tree-leaf` |
| **空间卡「当前」角标**（v0.8.0） | 当前空间卡 = **绿边框 + 浅绿底色** + 右上角**「当前」绿色角标**（与左上对勾并存）；普通卡白卡 + 浅阴影、hover 上浮 + 边框变绿；新建空间卡与实体卡同尺寸 | `pages/admin/spaces.py` + `design.py` 的 `.sp-flag` / `.sp-check` |
| **文件类型标签**（v0.8.0） | 文档列表「类型」列改**不同底色的圆角标签**（MD 蓝 / TXT 灰 / PDF 红 / DOCX 蓝 / WEB 绿 / 其它灰） | `design.file_tag(ext)` + `.ftag-*` |
| **文字可读性治理**（v0.8.0） | 确立**四级文字体系**（`.t-l1` ~ `.t-l4`）+ **可点击文字**（`.t-link` 品牌色 + 下划线）；**承载信息的辅助文案统一收敛到次级灰 `--text2`**，不再用过浅的 `--text3` | `design.py` + `tests/test_web_v080.py::test_aux_text_not_too_light`（回归守护） |
| **JWT 无状态登录态**（v0.8.0） | 登录/注册成功签发 **HS256 JWT**（24h 过期），令牌存 `session_state["jwt_token"]`；页面每次运行经 `verify_token` **无状态校验**还原登录态（过期/篡改自动登出）；无令牌时**回退**读 `session_state["user"]`（兼容旧路径与测试） | **新增模块 `src/web/auth_jwt.py`**（`create_token` / `verify_token` / `_secret`）+ `bootstrap.current_user()` |
| **前后端分离演进**（v1.1 规划） | 业务内核原样复用，表示层演进为「FastAPI 网关 + Vue 3 SPA」：REST + SSE 流式问答 / JWT `Authorization` 头鉴权中间件 / 双形态令牌互认 | `src/api/`（FastAPI）+ `frontend/`（Vue 3）——**见《前后端分离演进方案-architecture-evolution.md》** |
| **Vue 登录页企业级改版**（v1.1.1） | 左右分栏（左 44% 品牌区：深色渐变 + 知识图谱 SVG + slogan + 三条能力点 / 右表单区 360px 居中）；**整页 100dvh 视口锁定零滚动**；分段切换 + el-form rules 校验 + 注册密码强度条 + 记住用户名 + **第三方登录占位**（企业微信/钉钉/GitHub）+ 登录 401 错误反馈补齐；EP 主色全局对齐翡翠绿 | `frontend/src/views/LoginView.vue` + `styles/tokens.css` 的 `--el-color-primary` 色阶 |
| **主界面全站重构**（v1.5） | 9 页统一「暖白石灰 stone 底 `#FAFAF9` + 翡翠点缀 `#10B981` + 深林绿主按钮」设计语言（与登录页同源 `--zhiku-*` 令牌，设计稿驱动）：应用壳（56px 顶栏 + 216px 侧栏分组导航）、问答双态（欢迎态建议 chips / 对话态引用角标 + 来源卡 + 流式骨架）、会话列表（筛选段控 + 统计带）；**新增** 管理总览 / 知识库概览 / 个人中心 三页；管理端四页按真实接口改版；SPA history 路由刷新回退 | `MainLayout.vue` + `styles/tokens.css` + 9 个视图 + `components/AppIcon.vue`（lucide 线稿内联图标）+ `app.py` 的 `SPAStaticFiles` |
| **对齐 WeKnora 企业级形态**（v1.6） | 应用壳改「**无顶栏纯侧栏 260px**」：品牌行（收起钮）+ 主导航 5 项 + admin 管理分组 + **侧栏会话区**（点击续聊 + `zhiku:sessions-updated` 事件刷新）+ 底部用户卡，可收起 72px、<960px 自适应；登录页改「**左右分栏 + 纯 CSS 品牌轮播**」（深绿渐变品牌区 4 帧 16s + 右表单原生校验）；**新增三页**——智能体（4 预设一键发起 `?agent=` 预填）/ 产物（问答引用知识产物自动聚合沉淀，citations 派生**不建新表** + 扩展名类型推断）/ 工具箱（工具注册表 + MCP 状态只读一览）；新建 **PageHeader 统一页头**（图标徽标 + 标题 + actions 插槽）覆盖 8 个存量页；圆角令牌三档 4/8/14 | `MainLayout.vue` / `LoginView.vue` / `ChatView.vue` 重写 + `AgentsView` / `ArtifactsView` / `ToolboxView` 新增 + `components/PageHeader.vue` + `api/artifacts.py`、`api/tools.py` + `db.list_artifacts`（`_artifact_type` 推断） |
| **全面对齐 WeKnora 第二期**（v1.7） | **四 Stage 并行深化**：① 问答体验——SSE 三通道 stage 事件（`event: stage`）驱动「改写/检索/生成」三步指示条 + 引用角标点击弹**切片原文浮层**（`chunk_index` 定位，旧索引降级提示）+ **重新生成**（前端 pop 最后一轮重发）+ 问题大纲锚点条；② 知识库管理——**文件夹树**（CRUD + 文档归类 move）+ **切片抽屉**（浏览 / 编辑内容触发重嵌入，`chunk` 表 SQLite 双写 + Chroma 同 `chroma_id` 覆盖）+ **重索引**（原路径优先回退 data_dir）+ **任务中心**（阶段时间线 stages JSON）；③ 平台能力——**长期记忆**（kb/casual 轮次后抽取 pending → 个人中心确认/忽略/编辑/删除 → confirmed 注入 prompt 条款「与资料冲突以资料为准」）+ **模型目录**（chat/embed/rerank + 检索参数只读，不回显密钥）+ **⌘K 命令面板**（全局导航/新建会话）；④ **Wiki**——LLM 按资料生成含 `[[页面标题]]` 互链的 Wiki 页（admin 触发异步任务，generating→ready/failed 轮询）+ **知识图谱**（wiki_edge 建边 + 自绘 SVG 力导向：斥力/弹簧/向心 200 步收敛，度数决定半径） | `api/chat.py` 三通道 stage + `document/indexer.py` `_with_chunk_index` + `guard/citation.py` chunk_index 透传 + `api/docs.py` 三路由组（docs/chunks/tasks/folders）+ `db.py` 五新表（doc_meta/chunk/folder/ingest_task/memory/wiki_page/wiki_edge）+ `agent/graph.py` memory_node + `api/memories.py`、`api/models.py`、`api/wiki.py` + `wiki/generator.py` + 前端 `ChatView.vue` / `DocsView.vue` / `FolderTree.vue` / `TasksView.vue` / `ProfileView.vue` / `ModelsView.vue` / `CommandPalette.vue` / `WikiView.vue` / `WikiGraph.vue` |

## 三、技术栈

- **对话模型**：DeepSeek（deepseek-chat，OpenAI 兼容）
- **向量模型**：硅基流动 BAAI/bge-m3（1024 维）
- **重排模型**：硅基流动 BAAI/bge-reranker-v2-m3（Cross-Encoder，`/v1/rerank`）
- **关键词检索**：rank-bm25 + jieba 中文分词
- **向量数据库**：Chroma（嵌入式，cosine 距离）
- **关系数据库**：SQLite（会话 / 审计 / LangGraph 检查点）
- **编排框架**：LangChain + LangGraph
- **工具协议**：MCP（Model Context Protocol）—— langchain-mcp-adapters + FastMCP（stdio）
- **表示层（SSR 兼容形态）**：Streamlit（Web 前端，v0.8.0 前端第三轮精修：**登录页单卡片 3D 翻转** `flip_card_front/_back` + **组件风格统一**（输入框外壳浅色化 / 自定义复选框 / 绿色文字按钮 / 分段控件）+ **信息层级分层** + **文字可读性治理** + **JWT 无状态登录态** `auth_jwt.py`；沿用 v0.7.0 的 **设计令牌统一** `theme._STRUCT` + `design.py` + **48px 全局顶部栏** `nav.topbar()` + **240px 侧边栏 / 流体内容区** `nav.CONTENT_W` + **操作反馈** `feedback.py`；页面集合：问答端「登录 / 问答 / 会话列表」+ 管理端「文档管理 / 用户与权限 / 知识库空间 / 运行日志」，两端共用同一套侧边栏）
- **后端网关（v1.1 演进）**：FastAPI（REST + SSE 流式问答 / JWT 鉴权中间件 `Authorization: Bearer` / CORS / 静态托管，见演进方案）
- **前端 SPA（v1.1 演进，Vue 3 定稿）**：Vue 3 + Vite + TypeScript + Element Plus + Pinia（登录 / 问答 SSE 流式 / 会话 / 知识库概览 / 个人中心 / 管理端五视图；v1.5 起设计语言与登录页同源 `--zhiku-*` 暖白石灰 + 翡翠令牌）
- **认证**：JWT（pyjwt，HS256 无状态令牌，24h 过期；SSR 形态存 `session_state`，演进后经 HTTP 头承载，双形态令牌互认）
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
│   ├── wiki/                        # Wiki 生成（v1.7：prompt [[]] 互链协议 / generator 采集文档→LLM 生成→解析建边）
│   ├── api/                         # FastAPI 网关（v1.1 起：app.py 路由+静态托管 / auth.py 登录签发 JWT / auth_jwt.py JWT 权威实现（v1.2 归一） / chat.py SSE 流式（stream_answer 内聚 + v1.7 stage 事件） / docs.py（v1.7：folders/chunks/tasks 三路由组） / memories.py / models.py / wiki.py / admin.py / artifacts.py / tools.py）
│   └── utils/                       # logger / retry / offline（离线假实现）
├── frontend/                        # Vue 3 SPA（v1.1 演进：Vite + Element Plus + Pinia；v1.5 主界面重构：9 页统一暖白石灰 + 翡翠设计语言 / 3 新页 / SPA 回退）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio，公告查询）
├── data/                            # 知识库素材 + 评测集 + 诱导幻觉评测集
└── tests/                           # pytest（离线 99 项，全绿；v1.2 移除 111 条 Streamlit 端用例）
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

# 8. 前后端分离（v1.1——见《前后端分离演进方案-architecture-evolution.md》；v1.2 起唯一 Web 形态）
# 8a. 后端 API 服务（FastAPI 网关）
uvicorn src.api.app:app --port 8000
#     /api/health 健康检查；/docs 自动 OpenAPI 文档；无密钥自动降级离线
# 8b. 前端 Vue SPA
cd frontend && npm install && npm run dev      # 开发：http://localhost:5173（/api 代理到 8000）
cd frontend && npm run build                   # 生产：构建到 frontend/dist，由 FastAPI 静态托管
#     JWT 权威实现：src/api/auth_jwt.py（v1.2 归一，Streamlit 端已移除）
```

## 六、当前成果（截至 v0.8.0）

- **功能**：42 项功能清单已实现 40 项（16 项高优先级核心 + 评测支撑件 + 混合检索/重排/幻觉实验 + 文档管理三件套 + 溯源审计落库/会话历史/查询改写 + 工具调用/MCP 集成/完整降级链路 + 用户认证/角色权限/文档可见性 + 配置管理/知识库空间/日志管理 + Web 前端问答/文档管理/引用跳转/会话列表）
- **检索质量**：rerank 分数带正向 [0.9995, 0.9999] / 域外 [0.0005, 0.0009]，分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治；评测 10/10 全 PASS
- **幻觉治理**：对比实验 8 题——裸调编造率 25% vs RAG+拒答闸 0%（v1.4 起低分域外题走兜底闲聊：诚实声明未命中并标注「不来自知识库」，审计仍按未覆盖归档）
- **工具调用**：deepseek-chat 真实 bind_tools 双工具验证通过；MCP stdio 外部工具（公告查询）离线全链路验证；离线规则选工具降级保证自检可测
- **降级链路**：8 处故障点全覆盖（检索/分类/改写/工具执行/MCP/生成中断/rerank/密钥检查），全部 WARN 留痕不崩溃；两类拒答文案分离（未收录 vs 暂不可用）
- **会话与审计**：每轮问答（含拒答/闲聊/工具）自动落 SQLite——问题/回答/拒答标记/引用明细；`sessions` 模式可查会话列表与逐轮明细；多轮指代消解改写已接入编排图
- **认证与权限（v0.4.6）**：bcrypt 注册/登录（种子用户不可登录）；RBAC 矩阵（employee 越权管理被拦截、会话限本人）；文档可见性三通道过滤——授权文档正常回答带引用、未授权内容正确拒答且内容零泄露（pytest 全离线验证）
- **配置 / 空间 / 日志（v0.4.7）**：参数三级优先级（CLI > JSON > 默认值）+ 密钥防注入；`--collection` 多空间隔离（删除/重建互不影响）；日志全链路可查可追踪——修复路由/降级日志只进控制台不落文件的缺口（`logs/run.log` 按模块过滤、时间线回放）
- **Web 前端（v0.8.0 前端第三轮精修）**：在 v0.7.0「令牌统一 + 布局框架重建」的基础上，做**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化 + 文字可读性**——
  - **登录页单卡片 3D 翻转**：一张卡、正反两面（正面登录 / 背面注册），**取消 Tab 切换**；**45:55 分栏** + **≥80px 安全边距**（解决「注册表单更长时底部角色说明 / 用户协议被视口遮挡」）；沿 Y 轴 180° 翻转（`perspective: 1200px` / `backface-visibility: hidden` / 0.6s `cubic-bezier(0.4,0,0.2,1)`）；卡片内边距上下 40px / 左右 36px + `--shadow-2` 柔和投影
  - **组件风格统一**：输入框**外壳浅色化**（原自带黑底 `rgb(22,24,27)`，密码框「眼睛」周围是黑块）+ 密码眼睛**内嵌透明** + **自定义复选框**（品牌绿填充 + 白勾）+ 表格**表头浅灰底加粗** + **行 hover 浅灰底** + 操作列**绿色文字按钮** + 危险操作**红字**（通用态 `[class*="_danger"]`）
  - **信息层级清晰**：问答主界面**顶部分层**（第一行面包屑 + 状态标签 / 第二行新建·清空次按钮）；空态**插画放大 + 主文案加粗加大**、4 个引导问题改 **2×2 浅灰圆角卡**（hover 变浅绿底）；输入框**加高至 48px**；快捷键提示 12px 辅助灰；侧边会话区**搜索框加放大镜**、会话条目**选中态**（左侧 3px 绿边 + 浅绿底）与 **hover 态**（浅灰底）
  - **胶囊式分段控件**：运行日志级别筛选由 `st.tabs` 改为**分段控件**（ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红，未选中浅灰底）+ 一个胶囊壳；日志列表**行高 + 行底分隔线**、三列对齐、**ERROR 行浅红底**、分页**当前页绿底白字**
  - **权限树层级缩进**：父节点 `st.expander` 带**展开/折叠箭头 + 文件夹图标** + 计数徽标；子节点**左缩进 26px + 导引竖线 + 横向连接短线**
  - **知识库空间页**：当前空间卡 = **绿边框 + 浅绿底色 + 右上角「当前」绿色角标**（与左上对勾并存）；普通卡白卡 + 浅阴影、hover 上浮 + 边框变绿；新建空间卡与实体卡同尺寸
  - **文件类型标签**：文档「类型」列改**不同底色的圆角标签**（`design.file_tag`）
  - **文字可读性治理**：**四级文字体系** `.t-l1` ~ `.t-l4` + **可点击文字** `.t-link`；**承载信息的辅助文案统一收敛到次级灰 `--text2`**（不再用过浅的 `--text3`）——已由 `test_aux_text_not_too_light` 回归守护
  - **JWT 无状态登录态**（**新增 `src/web/auth_jwt.py`**）：登录/注册成功签发 **HS256 JWT**（24h 过期）存 `session_state["jwt_token"]`；`bootstrap.current_user()` **双路径**——JWT 优先（无效即自动登出）+ 无令牌时回退读 `session_state["user"]`
  - **历史遗留 `<script>` 死代码清理**（本轮**静默失效**的坑）：浏览器实测发现 v0.6.0/v0.7.0 期间写的 3 处 `<script>` **从来没执行过**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）——**「查看原文」→ ✅ 改真实 `<a href="?src=...">`**（原生导航，真能点了）；**侧栏折叠 → ✅ 改服务端输出 `<style>`**（240px → 1px，真生效了）；**快捷键 → ⏸️ 明确暂缓**（Streamlit 无键盘 API，不可能实现）——**能用原生 widget / 原生 `<a>` 就用，不能用的不装成可用功能**
  - **v0.7.0 基础仍全部保留**：**设计令牌统一**（`theme._STRUCT` + `design.py`，翡翠绿 `#10B981` 深浅共用、灰阶五色、圆角三级、阴影三级、四级字号、动效 150–200ms ease-out）+ **48px 全局顶部栏** + **240px 侧边栏 / 流体内容区** + **操作反馈 `feedback.py`**（Toast + 二次确认）+ **空状态插画** + **暗黑模式适配** + **【安全】注册安全修复**（注册页无角色自选）
  - 后端登录态已全量就绪（auth/build_graph(user)），Web 层 st.session_state 绑定；无密钥自动降级离线自检
- **测试**：pytest **187/187**（离线全绿）+ TC-001~078 全 PASS；v0.8.0 新增 `tests/test_web_v080.py` **23 条**（设计系统 v3 / 文字可读性 / 登录页 3D 翻转 / **历史遗留 `<script>` 死代码回归** / 问答页分层 / 布局不变项）+ `tests/test_web.py` **+4 条**（JWT 签发·过期·篡改·错密钥）
- **前后端分离（v1.1，阶段 1 + 2）**：`src/api/` FastAPI 网关 + `frontend/` **Vue 3 SPA** 落地——
  - **后端**：`/api/auth`（JWT 签发，双形态令牌互认）/ `/api/chat`（**SSE 流式** `event: token`/`final`）/ `/api/sessions` / `/api/docs` / `/api/admin/*`；`get_current_user`（Bearer 鉴权中间件）+ `require_admin`（RBAC 403）；
  - **前端**：登录/注册、问答（SSE 流式 `ReadableStream` + 引用角标/来源卡）、会话列表、知识库概览、个人中心、管理端五页（总览/文档上传/用户/空间/日志；v1.5）；axios 拦截器 + 路由守卫；Vite 代理 /api→8000；
  - **验证**：pytest **197/197** 全绿（含 `tests/test_api.py` 10 条）+ Playwright 浏览器全链路（注册→SSE 问答→会话→admin 四页→文档上传入库→登出）
- **Vue 登录页企业级改版（v1.1.1）**：左右分栏（左 44% 品牌区：渐变 + 知识图谱 SVG + slogan「让每一次提问都有出处」+ 三条能力点；右 360px 表单区 `margin:auto` 弹性居中）+ **视口锁定**（`100dvh` + `overflow:hidden`，零滚动条）+ 完整功能（声明式校验 / 密码强度三档 / 记住用户名 / 401 错误反馈 / focus-visible / <880px 响应式）+ 第三方登录占位（企业微信/钉钉/GitHub）+ Element Plus 主色阶对齐翡翠绿
- **Streamlit 表示层移除（v1.2）**：删除 `src/web/` 全目录 + `.streamlit/` + streamlit 依赖 + 6 个 web 测试文件（111 条用例）；**依赖内聚归一**——JWT 权威实现自 `web/auth_jwt.py` 上移至 `src/api/auth_jwt.py`（HS256 签发/校验不变），`stream_answer` 双通道流式辅助自 `web/bootstrap.py` 内聚进 `src/api/chat.py`（纯 LangGraph 实现，零框架依赖）；回归 pytest **86/86** 全绿；**主入口唯一为 FastAPI :8000**
- **主界面全站重构（v1.5）**：`docs/设计-design/主界面重构-design/` 10 页高保真驱动——`MainLayout.vue` 应用壳（56px 顶栏 + 216px 侧栏用户区 4 项/管理区 5 项）、`tokens.css` 升级 `--zhiku-*` 全语义令牌、问答页双态（欢迎 chips / 引用角标 + 来源卡 + 流式骨架，SSE 逻辑零改动）、会话列表筛选+统计带、管理端四页按真实接口改版；**新增** `/admin/dashboard` 管理总览、`/kb-overview` 知识库概览、`/profile` 个人中心三页；后端 `GET /api/sessions?limit=` + `SPAStaticFiles` history 回退（刷新不 404）；pytest **90/90** 全绿
- **前端缓存策略根治（v1.5.1）**：v1.5 全量重建后 hash 变更，浏览器缓存旧 `index.html` 引用已删除 chunk → 脚本不挂载 →「登录点击无反应」（同类问题二次复发）；根因为静态托管未对 HTML 入口下发缓存控制头——`app.py` 新增 `cache_control` HTTP 中间件：`text/html` 响应（含 SPA 回退产物）→ `Cache-Control: no-cache`（每次协商校验，发新版立即生效），`/assets/*`（文件名含内容 hash）→ `public, max-age=31536000, immutable`（长缓存一年），API 不受影响；pytest **90/90** 全绿
- **来源卡聚合与正文加粗（v1.5.2）**：用户反馈来源卡不美观（同文件 4 片段各占一行、每行重复完整本地路径暴露盘符）+ 正文 `**加粗**` 星号原样显示——`ChatView.vue` 新增 `groupCites` 同文件聚合（眉题「引用来源 · N」+ 文件名 basename + 「N 处」翡翠徽标 + 节标题胶囊 chips，角标 `[n]` 锚点挂 chips 溯源不变），`renderAnswer` 渲染链升级 `esc → bold → citeify`（极简 `**text**` → `<strong>`，转义后执行无注入风险）
- **全面对齐 WeKnora 第二期（v1.7，四 Stage）**：
  - **Stage1 问答体验**：`api/chat.py` SSE 三通道（messages/values/updates）捕获节点生命周期，`_NODE_STAGES` 映射节点→阶段（rewrite→改写+检索、classify→检索、回答节点→生成），新增 `event: stage {stage,status}`；`document/indexer.py` `_with_chunk_index()` 注入 `chunk_index` 元数据 + 稳定 ID `f"{source}::{i}"`（重入库同 id 覆盖防漂移）；`guard/citation.py` citation_details 透传 chunk_index；新增 `GET /api/docs/chunk?source=&chunk_index=`（可见性闸 `_visible_source_or_404`）；前端 `ChatView.vue` 三步指示条（运行脉冲/完成打勾）+ 引用切片浮层（Teleport 380px）+ 重新生成 + 问题大纲锚点条
  - **Stage2 知识库管理**：`db.py` 新增 folder / doc_meta / chunk / ingest_task 四表及 CRUD（`replace_chunks` 整文档先删后插、`finish_task` stages 时间线 JSON）；`api/docs.py` 重写为三路由组（/api/docs + /api/chunks + /api/tasks）：文件夹 CRUD、文档归类 move、切片浏览（origin: sqlite|legacy）、切片编辑（内容未变跳过重嵌入；变更则 Chroma delete+add 同 chroma_id）、重索引（BackgroundTasks，原路径优先回退 data_dir）、任务列表（admin）；前端 `DocsView.vue` 重写（232px `FolderTree.vue` + 状态徽标 + 切片抽屉）+ 新增 `TasksView.vue`
  - **Stage3 平台能力**：`db.py` memory 表 + `agent/graph.py` memory_node（仅 kb/casual 且非离线，audit 后执行，失败仅 WARN）+ `qa/prompt.py` memories 注入（条款「与参考资料冲突时以资料为准」）；新增 `api/memories.py`（列表/确认/编辑/删除，user_id 归属隔离）+ `api/models.py`（模型目录只读，key_configured 布尔不回显明文）；前端 `ProfileView.vue` 长期记忆卡（四态 tab + 确认/忽略/编辑/删除）+ 新增 `ModelsView.vue` + `CommandPalette.vue`（Ctrl/⌘+K 全局唤起导航）
  - **Stage4 Wiki 与图谱**：`db.py` wiki_page（slug 唯一 / content_md / status / sources）/ wiki_edge（UNIQUE(src,dst)）+ 级联清理；`wiki/generator.py` collect_docs_text（每文档 4000 字/总量 8000 字封顶）→ LLM 生成 `[[页面标题]]` 互链 Markdown → parse_wiki_links 建边（排除自身与未匹配）；`api/wiki.py`（pages 列表/详情全员可读、generate/retry/delete admin、graph 端点）；前端 `WikiView.vue` 双栏（列表 + mini-Markdown 渲染 + [[]] 链接跳页 + generating 3s 轮询 + 生成对话框）+ `WikiGraph.vue` 自绘 SVG 力导向（斥力 + 弹簧 + 向心 200 步静态收敛，度数决定半径 8~18）
  - **测试**：pytest **99/99** 全绿（新增 TestStageAndChunk / TestKBManage / TestPlatform / TestWiki 共 9 条）+ vue-tsc 0 错误 + 构建通过 + 浏览器实测
- **Wiki 图谱建边修复（v1.7.1）**：图谱 0 边根因——`wiki/prompt.py` 让模型「猜测」可能存在的 Wiki 主题（如 [[检索策略]]）但未注入真实页面标题，模型编造的标题在 `generator.py` 建边匹配（`t in page_titles`）时全部丢弃；修复为 `build_wiki_messages` 注入【既有 Wiki 页面】标题列表（排除本页，generator 提前取页面表），system 守则改为「只允许从列表选择、确无相关可省略、严禁引用列表之外」；`WikiView.vue` 图谱区新增无边引导提示（页面间暂无 [[关联]]——重新生成自动建立连线）；pytest **100/100** 全绿（新增 test_prompt_injects_existing_titles）+ vue-tsc 0 错误 + 构建通过
- **过程资产**：四轮检索调优留痕、双口径阈值定稿法、LangChain 1.x 迁移坑、LangGraph config 注入坑、MCP async-only 工具坑、PowerShell BOM 坑、langchain-chroma filter 参数坑、INSERT OR IGNORE 唯一索引坑、logging 模块级初始化不落文件坑、Streamlit AppTest 三坑（st.form 不可交互 / switch_page 未注册异常 / 相对路径解析）、Streamlit 前端双端布局与主题切换五坑（url_path 嵌套白屏 / page_link 签名与渲染结构 / CSS 位置选择器误伤嵌套 columns / 浅色主题原生组件残留 / 窄列图标撑破布局）、**Streamlit CSS 作用域三条纪律**（button 后代选择器 + 三态覆写 / 图标与文字 `* { color: inherit }` / 不得用 HTML 标签包裹组件）、**v0.7.0 新增三坑**（Streamlit 组件不可被 HTML 包裹 → 用 `st.container(key=...)` 拿 `.st-key-*` 钩子 / `stHeader` 遮挡自绘顶栏 → `pointer-events: none` + 压低 z-index / 表格列对齐必须表头与数据行同权重 `st.columns`）、**v0.8.0 新增四坑**（`st.markdown` 里的 `<script>` **不执行** → 交互必须原生 widget + 状态由 server 端 class 驱动 / 组件不可被 HTML 包裹 → 3D 翻转用 CSS 定位兄弟节点 / `st.container(key=)` 与 `st.button(key=)` 共用 key 命名空间 / 隐藏面 `visibility: hidden` 必须配 `pointer-events: none`）+ **v0.8.0 静默失效坑**（历史遗留的 `<script>` 可能一直失效——v0.6.0/v0.7.0 期间写的 3 处全是死代码，用户以为能用实际点了没反应且不报错）——均沉淀经验仓库

## 七、进度

详见 [长期计划](docs/计划-plan/长期计划-long-plan.md)、[毕设周期](docs/计划-plan/毕设周期-schedule.md)、[TodoList](docs/计划-plan/TodoList.md)。
