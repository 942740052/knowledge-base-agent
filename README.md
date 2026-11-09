# 企业知识库 Agent（毕业设计）

> 论文题目：基于大语言模型的企业知识库智能问答系统设计与实现
> 项目性质：毕业设计（论文 + 系统双重交付）
> 独立仓库：Gitee 单独维护（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 当前版本：**v1.37.0** —— **联网兜底总开关 `WEB_FALLBACK_ENABLED`**：新增 `Config.web_fallback_enabled: bool = True`（默认 True，保持 v1.36.0 行为），接入 `classify_node` 的「hybrid 低分 → web」唯一分支，关闭后**不转 web、不调用 `web_search`**；关闭态按既有优先级落 V-01 拒答 / 检索恒空拒答 / clarify / 查询改写 / fallback，实测 H3 由 `web` 变 `refuse`、公共常识题 C1/C2 由 `web` 变 `fallback`（零引用 + 「不来自企业知识库」声明）、P1 仍 `kb`、I1 两态均 V-01 拒答（同文案），**全程无 500**。默认态 5 题真实 HTTP/SSE 与 v1.36.0 逐题 `route` 等价（H3/C1/C2=`web`、P1=`kb`、I1=`refuse`）；四条基线**默认态与关闭态逐题 diff 0 变化**（v2 正向 67/67、负向 22/22、H 10/10、L 15/15）——评测 CLI 只走检索 + 判据、不消费 web 分支，故关闭不改变 H 基线，H3 的 `web→refuse` 只发生在产品链路。**关闭的代价**：H3 失去联网答案改判 `refuse`，公共常识/时效题失去网页引用。pytest **506 passed / 29 skipped**、前端 build 退出码 0、E2E dist **29 passed** / dev **29 passed**，跑完端口已释放；拒答阈值 0.39 / 投票 / 题面标注 / 检索参数 / 判定规则文本全程未动。详见 `docs/审查-review/v1.37.0-web-fallback-switch/report.md`。前序 **v1.36.0** —— **联网兜底行为审计 + 历史回放来源标注修复**：默认链路（无智能体、在线）`agent_type=hybrid`，知识库最高分低于拒答阈值 `0.39` 时自动转联网（V-01 内部组织问题在转网之前拒答、`strict_kb` 拒答、离线不装载 `web_search`）；实测 8 题——通用常识 2 题稳定 `route=web`（引用均为外部域名）、正向 3 题稳定 `route=kb`（零 web 引用）、内部事实题 `refuse`（V-01 生效）、H3 因权限不同分别落 `web`（admin）与 `answerability refuse`（emp）。**结论：自动联网属设计预期，不是缺陷**（前端 `route=web` 有蓝色「联网检索」徽标 + 「网页」引用卡，与 `kb` 的品牌绿「知识库依据」双重区分）；但历史回放拿不到 `route`、无引用时一律反推成「知识库依据」，实测「闲聊」刷新后错标——已只改前端修复（无引用不再断言知识库依据），`src/` 零改动。前端 build 退出码 0、E2E dist **29 passed** / dev **29 passed**，四条基线按规则免跑（默认态口径沿用 v1.35.0：67/67、22/22、10/10、L 14–15/15）；拒答阈值 0.39 / 投票 / 题面标注 / 检索参数 / 判定规则文本全程未动。详见 `docs/审查-review/v1.36.0-web-fallback-audit/report.md`。前序 **v1.35.0** —— **移除 Docker 部署形态（本地一键启动替代）**：删除根 `Dockerfile` / `docker-compose.yml` / `.dockerignore` 与 `frontend/Dockerfile` / `frontend/.dockerignore` / `frontend/nginx.conf` 共 6 个容器部署文件；新增 `scripts/start-local.ps1`（检查 `.env` 必需密钥 → 构建 `frontend/dist` → 起 uvicorn `:8000` 并同源托管 dist 与 `/api`，支持 `-Stop` / `-Logs` / `-Port`）。冷启动实测首页 **200**、`/api/health` **200**、真实登录后 SSE 问答 **187 token + final**（route=kb、2 条引用）；`git diff -- src` 为空，拒答阈值 0.39 / 投票 / 题面标注 / 检索参数 / 判定规则文本全程未动。详见 `docs/审查-review/v1.35.0-remove-docker/report.md`。前序 **v1.34.1** —— **窄规则默认开启（H3 / L11 修正进入默认链路）**：`ANSWERABILITY_NARROW_RULES` 由默认关改为**默认开**（`ANSWERABILITY_NARROW_RULES=0` 可完全回退，回退态判定提示词与 v1.33.2 逐字节等价）；未改阈值 0.39、未加投票、未改题面/标注/检索参数、未改规则文本。**默认态**四条基线：v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）**，对比 v1.33.2 关闭态**仅 H3 与 L11 两题 FAIL→PASS**。默认生效已用三重证据闭环：真实服务日志 `判定提示词：1069 字符（narrow_rules=True）`，设 `=0` 时为 672 字符；真实 HTTP/SSE 冒烟 L11 `route=refuse`、H3 `route=web` 且正文「资料未给出字数」、正向题未被误拒。pytest **500 passed / 29 skipped**、前端 build 退出码 0、E2E dist **29 passed** / dev **29 passed**。详见 `docs/审查-review/v1.34.1-default-on/report.md`。前序 **v1.34.0** —— **可答性判据窄规则实验（H3 / L11，默认关闭）**：只改判定提示词（新增 3 条窄规则，开关 `ANSWERABILITY_NARROW_RULES`，默认关；未改阈值 0.39、未加投票、未改题面/标注/检索参数）。开关开/关四条基线：v2 正向 **67/67→67/67**、负向 **22/22→22/22**（89 题逐题零变化）、H **9/10→10/10**、L **14–15/15（区间，受 L9 判定抖动影响；关闭 14/15 → 开启单轮 15/15）**，**仅 H3 与 L11 两题 FAIL→PASS**。H3「简历写作规范文档一共有多少字？」不再把 `5.9 KB`/分块数当字数；L11「块大小 800→600 依据的指标是什么？」不再把「经评测调优」当指标。关闭态与 v1.33.2 逐字节等价。pytest **500 passed / 29 skipped**、前端 build 退出码 0、E2E dist **29 passed** / dev **29 passed**。详见 `docs/审查-review/v1.34.0-answerability-narrow/report.md`。前序 **v1.33.2** —— **基线抖动测量（纯测量 / 零代码改动）**：四条基线复跑 **v2 正向 67/67（2 轮）、负向 22/22（2 轮）、H 9/10（3 轮）、L 13–14/15（3 轮：14/14/13，均值 13.67）**；跨轮**仅 1 道翻转题**（L9「切分后元数据字段名」P/P/F）；H/L 全 25 题同一证据各 5 次判定，**24 题 5/5 一致**，唯一边界题 L9 为 T/T/F/T/F（True 比例 0.60）；L9 rerank 分 0.7461、距阈值 0.39 余量 **+0.3561**、跨轮分差仅 0.0011 → **抖动来自判定模型非确定性，不是分数贴边**（分数最贴边的 L13 余量 +0.0452 仍 5/5 稳定）。结论：**「稳定 14/15」的说法不成立，L 应对外报区间 13–14/15**；抖动只涉及 1/25 题，且 L11（0.9872，5/5 可答）与 H3（改写后 0.4816–0.4891，5/5 可答）是**确定性误判**，投票/调阈值/改提示词都修不掉 → **不值得为它改判据**。`git diff -- src` 为空，未改判据、阈值 0.39、题集、数据集。详见 `docs/审查-review/v1.33.2-baseline-variance/report.md`。前序 **v1.33.1** —— **尾巴修复 + 全量回归**：①**空语料不再崩溃**——`src/retrieval/hybrid.py` 新增 `_EmptyBM25Retriever`，`_build_bm25([])` 早返回占位检索器（`invoke` 恒 `[]`），知识库删到 0 块时**不抛异常、不 500**；空库链路为 `load_corpus==[]` → 检索空 → `rerank([])==[]` → `classify_node` 重试仍空 → **拒答**（标准 `REFUSAL_MESSAGE`、无引用），**不进入** `judge_answerability`，不存在静默「能答」。②**E2E 颜色断言修在测试侧**——新增 `_hex6()` 做三位/六位等价与大小写归一，产品前端零改动，同一份断言在 **dist 构建产物（29 passed）与 dev 前端（29 passed）都绿**。③**全量回归**：pytest **500 passed / 29 skipped / 0 failed**（418.97 s）、前端 build **退出码 0**、E2E dist **29 passed**（81.45 s）/ dev **29 passed**（93.28 s），跑完 8000/8001/5173 全停且端口已释放；四条基线开/关一致——v2 正向 **67/67**、负向 **22/22**、H **9/10**、**L 13/15（红灯）**。L 红灯经同证据连跑 5 次判定取证（True/False/False/True/True），属 `qa.answerability` 判定模型抖动，检索分数与 v1.33.0 逐位一致；按纪律**未改**拒答阈值 0.39、判据口径、题集、数据集、rerank 候选数。冒烟对话开/关 route、rerank 分（0.9903035759925842）、引用来源一致，措辞差异来自生成模型非确定性。详见 `docs/审查-review/v1.33.1-fixup/report.md`。前序 **v1.33.0** —— **BM25 索引缓存（TTFT 优化第二步）**：把「每请求重建 BM25 索引」改为进程内缓存，覆盖**主索引**、**短问法标题索引**、**术语表**三项，键为 `(kind, collection 名, 文档数, sorted(visible), top_k, 分词签名, blake2b-128 语料指纹)`，**彻底移除 `id()` 键**（旧键 3 次同路径请求零命中，且地址复用可能误命中旧语料）；入库 / 删除 / 重建 / 重置集合 / 切片编辑主动 `invalidate_bm25_cache`，切库与 `@mention` 可见范围靠键天然变化。真实 HTTP/SSE 端到端 TTFT（N=12/组、预热 1、开/关交替、无剔除）：短问法 p50 **3794.6 vs 8131.8 ms（−4337.2）**、p95 4616.5 vs 8813.9；长问法 p50 **3660.6 vs 5249.1 ms（−1588.5）**、p95 4195.3 vs 6762.4；单次重建→命中：主 2742.3→53.5 ms、标题 2818.1→54.9 ms、术语表 104.3→55.6 ms。四条基线开/关完全一致：正向 **67/67**、负向 **22/22**、H **9/10**、L **14/15**（**单次观测，见 v1.33.2 口径修正：三轮复测 13–14/15，不构成稳定基线**）；新增 `tests/test_bm25_cache.py` 6 条（冷启动 / 入库可见 / 删除不可见 / 切库与 visible 不串库 / 开关输出等价 / 并发交错）。内存 LRU 上限 6（`BM25_CACHE_MAX_ENTRIES`，约 2 套「知识库 + 可见范围」），单套 heap 主 12.6 MB + 标题 17.0 MB，服务器 RSS 525.0 vs 452.4 MB（+72.6）；`BM25_CACHE_ENABLED=0` 关闭后与 v1.32.0 逐字节等价。全量 pytest **498 passed / 29 skipped**、前端 build 通过、E2E **29 passed**（临时服务已停）；拒答阈值 0.39、判据口径、题集、数据集、rerank 候选数全程未改。`load_corpus` 复用 / 图复用 / `embed_query` LRU / rerank 调参**本轮未做**。详见 `docs/审查-review/v1.33.0-bm25-cache/report.md`。前序 **v1.32.0** —— **TTFT 优化三项验证（1 保留 / 2 撤回）**：保留「高置信 B 类跳过可答性判定」（≤40 字 + B 类问法 + 无 A/C 类事实槽 + `top1≥0.80` + 主实体命中，插在 clarify 之后、判定之前，评测同口径镜像），交错 A/B 实测 TTFT p50 **4353.9 vs 4449.2 ms**、p95 **4898.1 vs 5780.1 ms**，判定调用 22 → 14，被跳过题预生成段 −525 ms 均值；H 硬负例 0/10、L 硬负例 0/15 被跳过，四条基线 **67/67、22/22、9/10、14/15 不变**。重排候选 32 → 16 省约 175 ms 但正向 64/67、L 13/15 → **撤回**；「向量化与 BM25 并行 + 查询向量缓存」探针显示 BM25 仅 4.5 ms、A/B 收益噪声级（−34 ms / TTFT p50 −1.7 ms）→ **撤回**。全量 pytest **492 passed / 29 skipped**、前端 build 通过、E2E **29 passed**；判据、拒答阈值 0.39、题集、数据集全程未改。详见 `docs/审查-review/v1.32.0-ttft/report.md`。前序 **v1.31.1** —— **检索双通道补齐 + HNSW 索引回放 + 语料口径书面化**：修复语料扩容后两条正向掉分（#33「简历文件应该怎么命名？」被 `经验仓库/README.md#命名规范` 抢占、#47「Agent 是什么？」0.5343 未过 kb 路由阈值）——只动检索层，新增**短问法（≤12 字）标题通道**（文件名 + 章节路径 + 正文重建 BM25）与**术语对照通道**（「英文（中文）」括注扩展译名），`rrf_fuse` 支持额外通道，`rrf_k=60` / `hybrid_candidate_k=16` / `top_k=4` / 双拒答阈值 `0.39` **全部未改**；两题正确块均升至 top1（rerank 0.8189 / 0.9720）。同时定位并修复宿主机间歇 `Error creating hnsw segment reader`：根因是 **chromadb 1.5.9 Windows 持久化缺陷**（越过同步阈值后 `index_metadata.pickle` 的 `max_seq_id=None`、`id_to_seq_id` 为空，HNSW 二进制齐全），三处 Chroma 构造统一传 `HNSW_METADATA`（`hnsw:space=cosine` + `sync_threshold/batch_size=1e8`），索引常驻 `embeddings_queue`、新进程启动回放（2532 块约 1 s）；坏索引从备份无损重建 2532 块；`requirements.txt` 锁死 `chromadb==1.5.9`（升级前必须重跑重建 + 四条基线 + 新进程重开）。**语料口径书面定稿为 124 个来源 / 2532 个分块，不凑 133**（133 = 经验仓库 md120 + py10 + mjs3，`.py`/`.mjs` 非文档后缀），排除清单（2 测试种子 + `faq.md` + 2 个 SHA256 相同重复 + 9 个非文档后缀）与重建步骤写入数据库设计 §6 与本 README「语料范围」。四条基线：正向 **65/67 → 67/67**、负向 **22/22**、H **9/10**、L **14/15**（后两项为既有未过题，未改判据）。详见 `docs/审查-review/v1.31.1-hnsw-replay/report.md`。前序 **v1.31.0** —— **语料切换（方案 C）+ 索引元数据相对路径 + 全量重建 + 基线复核**：知识库语料并入经验仓库（入库 **124 份** = 原有 4 份 + 经验仓库 120 份），三库全量重建 `kb_collection` **2532 块**（124 sources）、`kb_FAQ_hezk` **2 块**、`kb_clarify_demo` **6 块**；chunk metadata 的 `source` 统一为相对 `data/`（默认库）与项目根（演示库）的 posix 路径，**全集合绝对路径残留 0**，引用卡片不再出现 `/app/...` 或 `D:\...`，容器内与宿主机解析同一逻辑路径；修复结构化切分器对孤立 `|` 行不前进导致的死循环（`src/document/structured_splitter.py::_parse_blocks`），124 份毫秒级切分、切分单测 19 项通过；H1–H10 / L1–L15 固化为 `data/eval_dataset_h_v1.json` / `data/eval_dataset_l_v1.json`；天气用例改结构性断言（含城市名、温度、数据源）。四条基线（容器内同一代码 + 同一索引，**未调参/未改判据/未换数据集/未缩题**）：正向 **65/67**（未过 #33「简历文件应该怎么命名？」被新增 `经验仓库/README.md#命名规范` 抢占、#47「Agent 是什么？」0.5343 未过 kb 路由阈值）、原负向 **22/22**、H 拒答 **9/10**（未过「简历写作规范文档一共有多少字？」0.4815，与切换前同题）、L 拒答 **14/15**（未过「块大小 800→600 依据指标」0.9874，标注边界；较切换前 13/15 升 1）。详见 `docs/审查-review/v1.31.0-corpus-switch/report.md`。前序 **v1.30.0** —— 登录态迁至 sessionStorage，同浏览器双标签可双身份在线。前序 **v1.29.0** —— 角色信息架构分离 + 侧栏会话刷新修复。前序 **v1.28.1** —— 用户视角三段延迟口径 + memory 抽取移出关键路径。前序 **v1.28.0** —— CI 实跑证据（486 passed + build 通过）与采集脚本清理。前序 **v1.27.0** —— **可答性判定 + 延迟治理（FR-050）**：针对 H1–H10「覆盖率 1.00、证据里没有答案却照常作答（0/10 拒答）」的高危缺口，在 V-01 / clarify / 拒答合议 / 查询改写**之后**、生成**之前**新增一道证据可答性闸门。判据先写死为「证据是否显式陈述问题所问的答案槽」（A 事实型严格 / B 解释型宽松 / C 指认型见名即可），**不看词覆盖与分数**；边界偏可答（误拒代价大于误答）。模型选 Qwen2.5-14B（temperature=0、max_tokens=48、3s 超时、只输出一行 JSON，进程内复用客户端），附件分支豁免、`@mention` 不豁免；关闭/离线/超时/异常/解析失败一律**降级为不拒**。实测 123 题（67 正 + 22 负 + 10 H + 24 留出）：正向 **67/67**、原负向 **22/22**、H 拒答 **9/10**、留出集（基线可答 15 条）拒答 **13/15 = 86.7%**；判定 p50 **489ms** / p95 **663ms**，端到端 p50 944→1511ms（**+567ms**，配对增量 p50 **430ms**），额外 token 输入均 778 / 输出均 9.8；67 条正向引用核验 **66/66** 通过；`answerability_enabled=false` 可完全回退。全量 pytest / `npm run build` / E2E 结果见下（详见测试计划 §24 / 测试用例 §48 / LLD §6.20 / 功能规格 §14 / 交接 §58 / 审查目录 `docs/审查-review/v1.27.0-answerability/`）。前序 **v1.26.0** —— **知识库查询改写门禁（FR-048）**：针对 61 号「同一块内容换措辞从 0.0824 拒答变成 0.9784 作答」的措辞敏感问题，先做 A/B/C/D 四组对照实验（A 不改写 / B 单次文档式改写 / C 多查询 RRF / D 关键词扩展），**判据先写死再跑**（硬门槛：负向 22 条零新增放行 + 正向零新增误伤）。实测**只有 B 过门槛且代价最小**（C 门槛相同但 p95 +293%、D 负向 15/22 翻车：N72/N77/N78/N79/N81 越阈），最终落地「**仅基础检索已判定拒答时**才对问句做一次文档式改写重检索」的门禁策略：61 号 0.0843→**0.8198 作答**，89 题正向 **100%（67/67）**、负向 **22/22 零新增放行**，61 号同义问法跨阈 4/10→**8/10**；单条扩展请求 p50 1.00s→2.03s（**+103%**），但只作用于被拒请求（89 题中 23 道，折算整体约 +0.27s / +26%），收益明确故采纳并在报告明示。插入点在 V-01 内部问题 / 严格库 / mixed 转 web / 检索恒空 / clarify 判定**之后**，`@mention` 与附件**显式豁免**；改写只进检索请求，引用仍指向库内真实块；`query_expand_enabled=false` 可完全回退。全量 pytest **458 passed / 0 failed**（256.07s）、`npm run build` 通过、E2E **18 passed**（详见测试计划 §23 / 测试用例 §47 / LLD §6.19 / 功能规格 §13 / 交接 §57 / 审查报告 `docs/审查-review/v1.26.0-query-rewrite/report.md`）。前序 **v1.24.0** —— **双覆盖率 + 表格重排补偿 + 多信号拒答**：①新增**可用覆盖率**（`prune_low_score` 过滤后真实进入上下文的片段口径），保留原 `block_coverage` 并标注为**候选覆盖率**，两口径并列输出——89 题实测 **候选 79.17% / 可用 54.17%**，暴露 61 号「被拒答却仍算候选覆盖」、68 号「`格式规范#8` 0.3852 被过滤」两类高估；边界单测覆盖被拒答题、零引用、未登记题、父子块重复、`ratio=0`。②**重排补偿先对照后落地**：实验前写定判据（目标题跨阈 + ≥10 道对照变化 ≤0.004 + 负样本不越阈）；**全块拼路径被否决**（77 号 0.3327→**0.4019 越阈**、14 号 -0.0899），**仅表格块拼 `section_path`** 采纳——47 号 0.2764→**0.8362**、62 号 0.4356→**0.9061**、68 号目标块 0.1788→**0.3852**（仍差 0.0048）、61 号 0.0824→0.0841（仍拒）、77 仍 0.3365 拒、81 不变；配置 `rerank_section_prefix_enabled` 默认开、关闭即回退，前缀只进 rerank 不进上下文/引用。③**拒答多信号合议**：基础阈值 0.39 之上增加「能力维度问法 + 维度词在证据中缺失 + 其余主题词覆盖 ≥0.5」规则，0.95 以上高置信豁免，`same_section` / `gap` / 可用覆盖率因分布重叠或循环论证**明确不参与判定**；81 号由 **`by=scope_miss` 拒答**，拒答正确率 **100%（22/22）**、正向 **98.51%（66/67，零新增误伤）**，开关 `refuse_multi_signal_enabled` 可完全回退。全量 pytest **400 passed / 18 skipped**、`npm run build` 退出码 0（995ms）、E2E **18 passed**（41.10s）（详见测试计划 §20 / 测试用例 §44 / LLD §6.17–6.18 / 功能规格 §12.6–12.7 / 交接 §54 / 审查报告 `docs/审查-review/v1.24.0-*/report.md`）。前序 **v1.23.1** —— **时效锚词分话题 + get_weather 真实数据源（Open-Meteo）**：修复「天气问题被赛果锚词带偏到体育新闻」（qa_record id=365 取证：笔误问法 → 工具正则未命中 → 知识库未命中转全网 → v1.19.0 时效增强对「今天重庆两江新区…气怎么样」**无条件追加「赛果 比分 战报」+ news 主题**，天气页非新闻，唯一召回为两江新区足球赛报道）；新增 `_is_score_topic`（赛果类话题识别，纯函数）——**仅赛果话题**保留 v1.19.0 全量增强（锚词 + 赛果排除词 + 时效提示），**天气/新闻等一般时效问法**仍走 news + days=2 + 12 条但不追加锚词、`exclude_terms` 收窄为 `[前瞻, 预测]`；`_RECENCY_QUERY_RE` 不变；`get_weather` 从静态演示表升级为 **Open-Meteo 实况**（免密钥全球气象 API，`_WEATHER_GEO` 城市 → 经纬度，新增重庆 / 重庆两江新区 / 两江新区，WMO code 中文映射），降级链：离线模式（FR-038）**不发请求直接演示表** / 网络异常或字段缺失 `warning` 留痕回落演示表（FR-026 口径，旧输出逐字保留）；新增 `tests/test_v1231_weather_anchor.py` 15 条 + 更新 v1.19.x 时效用例 1 条（新闻话题不再断言锚词）；全量 pytest **383 passed**（193.56s）；实跑验证「重庆两江新区今日天气：阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）」（详见 LLD §6.15）。前序 **v1.23.0** —— **结构化切分重建（标题分节 + 表格整块 + 父子块溯源）**：用 `src/document/structured_splitter.py` 替换固定字数切分——按标题层级建 section（不跨标题合并）、表格整块转结构化文本（2 列 → `- 首列：次列`，多列 → `- 列名：值；…`，**不再产生竖线碎片**）、列表/代码块整块保留、仅超长段落按语义边界细切（`split_child_target_chars=150` / `max=200` / `min=100`，规则全部进 `Config`）；子块用于检索、父块 `parent_content` 用于喂模型（`expand_to_parent` 只换正文，条数/顺序不变，引用仍指向子块 `source + section + chunk_index`）；`data/` 源文件零改动，新增 `data/.kbignore` 排除测试种子与 FAQ 种子保证默认库可复现。三库重建：`kb_collection` **28 → 45** 块（AI产品知识库 10→18、产品发布说明.txt 1→2、简历写作规范 16→24）、`kb_FAQ_hezk` **2 → 2**、`kb_clarify_demo` **4 → 6**。同题集 89 题（同一模型）：命中率 **0.940299 → 0.970149**（65/67），拒答准确率 **0.954545** 持平（21/22），Top-1 **0.985075** 持平，MRR@10 **0.992537** 持平，必需块覆盖率 **0.875 → 0.666667**（真实下降，未调分母）；关键题 28 号 FAIL→**PASS**（`拒答机制#14` 0.4577）、62 号 **PASS**（`格式规范#8` 0.4356）、47 号仍 FAIL（0.2764）、61 号 Top-1 已到正确节 `ATS#10` 但 0.0824 仍 FAIL。阈值按实测分布重标：`rerank_refuse_threshold` **0.50 → 0.39**（负样本主体上界 0.3335 / 正样本低尾 0.4356 的中点），`citation_min_score_ratio=1.0` / `hybrid_candidate_k=16` / `rrf_k=60` 维持并有扫描依据。全量 pytest **366 passed / 18 skipped**（273.90s）、`npm run build` 退出码 0（11.18s）、E2E **18 passed**（53.62s）（详见测试计划 §18 / 测试用例 §42 / LLD §6.14 / 功能规格 §12 / 交接 §52）。前序 **v1.22.1** —— **评测完整性补强（标签取证 + 必需块覆盖率 + V-01 补词）**：66 号标签经**语料取证**改为「RAG 检索增强生成」（`data/AI产品知识库.md` chunk 2 标准流程原文），改后最高分 0.4933–0.4950 **仍 < 0.50 仍 FAIL——标签修正不改变该题结果**；61 号保留 ATS（冲突规则确在 ATS 块，格式规范块未进 Top-10，属**跨节完整性缺口**）；81 号保留拒答（28 块**无「文档语言」内容**，为硬负例；要拒掉它阈值需提到 0.80，至少**误杀 14 道正向题**）；新增「必需块覆盖率」指标 `src/eval/completeness.py`（登记 42/61/67/68 四题，`coverage = found / required`，单块题与未登记题返回 `None` **不计入分母**，`chunk_index` 缺失按 section 退化），真实库实测 **87.50%（4 题）**，61 号缺「格式规范」被显式暴露；28/47 短文本诊断**推翻上一版「短文本系统性偏低」假设**（r = -0.117；28 为块内多主题稀释、47 为表格竖线碎片化），方案 A–E **仅记录待拍板、未改代码**；V-01 新增第三人称组织规则 `_ORG_DATA_STORAGE`（组织 + 内部记录 + 仓储动作）补 88 号缺口，误伤检查 **正向 0/67、公共知识 0/20**，原三分支未改；新增 9 条单测，两文件合计 **22 passed**；全量 pytest **353 passed / 18 skipped**（176.02s）、`npm run build` 退出码 0、E2E **18 passed**（38.93s）（详见测试计划 §17 / 测试用例 §41 / LLD §6.13 / 交接 §51）。前序 **v1.22.0** —— **FR-039 评测集管理界面化**：`eval_set` 表 + 8 个 `/api/eval-sets` 接口（全部 `require_admin`）+ 工具箱第三页签「评测集」（列表/新建/编辑条目/删除/导入/导出/触发评测与逐题明细）；播种「默认评测集（可编辑）」10 题、删除后不自动重建、触发评测不落库；全量 pytest **344 passed / 16 skipped**、`npm run build` 通过、E2E **18 passed**（详见测试计划 §16 / 测试用例 §40 / LLD §6.12 / 交接 §50）。前序 **v1.21.0** —— **FR-013 追问澄清（方案 B）**：多值冲突（主）+ 极窄缺参数白名单（标准/额度/上限/目标/比例/期限）命中时**阻断当前轮只发一条模板反问**——不调模型、零 token、零引用；新增独立路由 `clarify`，插入点在 V-01 内部组织判定**之后**，`@mention`/附件/指令型提问/赛事比分均显式豁免；判定器异常或离线降级为「正常作答 + 末尾附注」，附注仅在检出时出现；新增 7 个 config 项（`clarify_*`）与 `tests/test_clarify.py` 15 条；演示库为**构造样本·非真实业务数据**（`tests/fixtures/clarify/`，collection `kb_clarify_demo`），默认库 28 片段与 FAQ 库 2 片段未动；全量 pytest **324 passed / 16 skipped**、`npm run build` 通过、E2E **16/16**（详见测试计划 §15 / 测试用例 §39 / LLD §4）。前序 **v1.20.4** —— **检索脏源过滤（D-01）**：Tavily 把 `fao.org` 的 `404 Error Page` 当正常结果返回（`score=0.98557`，响应无 HTTP 状态字段），我方提示词组装与引用生成全链路无可用性校验，死链直通引用卡；新增 `guard/web_sources.py`（错误页特征 + 可配域名黑名单 + 可选状态码校验 + 去重），在提示词组包**之前**过滤并重编号，`[n]` ↔ 来源 ↔ 引用卡始终一致；**全被过滤时明确说明无来源、不给结论且零引用，不保留死链做保底**；D3 8→7 来源 / 引用 3→2（剔除 fao，2/2 实测 200），D4 8→8 / 引用 5 条，D1·D2 仍 `kb`、D5 仍 `refuse`；新增 18 条单测（详见测试计划 §14 / LLD §6.11 / 交接 §48）。前序 **v1.20.3** —— **人工走查四条修复**：V-01 内部组织问题在知识库无依据时直接拒答（不联网兜底）／V-03 联网引用结构化（`kind=web`，`no` 对齐正文 `[n]`，前端引用卡可展开核对）／V-04 引用低分过滤（`citation_min_score_ratio`，至少保留最高分 1 条）／V-02 首屏请求态骨架 + 导航选中态瞬时高亮；新增 14 条单测，全量 pytest **291 passed / 16 skipped**，E2E **16/16**，`npm run build` 通过（详见测试计划 §13 / 交接 §47）。前序 **v1.20.2** —— **乱码会话清洗脚本化 + 三条口径留痕**：`????` 会话标题清洗固化为可重复 CLI（`python src/main.py cleanup-sessions [--apply]`，默认 dry-run、按 id + 旧标题精确更新、重复执行 0 条、空壳只提示不删），复用 `db.py` 连接/事务、不硬编码库路径；同时把「`list_docs` 每库 50 篇上限保持」「窄视口阈值保持 960px」「`uploads/` 不建」三条已定口径写入文档，不再复议；新增 4 条离线 pytest，真实库 dry-run **0 条待处理**（详见测试计划 §12 / 测试用例 §36 / 交接 §45）。前序 **v1.20.1** —— **收尾项清理**：5 条不需要产品决策的收尾（3 条乱码会话归置 / 推荐问题接入真实 `list_docs` 工具 / `requirements.txt` 上下界锁定 / `uploads/` 目录结论 / <960px 窄视口 E2E）；E2E **16/16 PASS**、全量 pytest **274 passed / 16 skipped**、`npm run build` 通过（详见测试计划 §12 / 测试用例 §36 / LLD §6.9 / 交接 §44）。前序 **v1.20.0** —— **管理端 UI 可用性修复**：11 条管理端 UI 问题（侧栏会话区拆独立滚动容器、文档卡百分比改「切片占比」、删除「100% 引用可溯源」假指标、产物时间统一 `MM-DD HH:mm`、产物网格列宽 268px、技能卡标题完整可读、知识库分块参数补标签、上传文档就地弹框、智能体操作收进卡片底部、主次按钮与故障演练按钮降级）；新增侧栏三高度 E2E 回归，E2E **14/14 PASS**、全量 pytest **269 passed / 14 skipped**（详见测试计划 §11 / 测试用例 §35 / LLD §6.8 / 交接 §43）。前序 **v1.19.9** —— **v1.19.x P2 浏览器 E2E 补齐**：新增 `tests/e2e/`（Playwright Python + pytest，真实 Chromium 无头）13 条用例，覆盖 v1.14/v1.15 设计令牌·登录页·欢迎态·知识库页·智能体页·Onboarding、v1.18.4 侧栏收起与拖拽展开、v1.19.0 3D 办公室路由与机柜简介卡、v1.19.3 工具箱归位·员工端不请求 `/api/kbs`·会话草稿·产物页签；`E2E_BASE_URL` 门控（未设置整目录 skip），全量 pytest **269 passed / 13 skipped**、E2E 单跑 **13/13 PASS**（37.44s），零业务代码改动（详见测试计划 §10 / 测试用例 §34 / 交接 §42）。前序 **v1.19.8** —— **v1.19.x P1 自动化覆盖补齐**：新增 `tests/test_weknora_v119x_p1.py` 18 条（v1.18.4 侧栏收起态源码级断言；v1.19.0/1 时效检索 `news/days=2/12 条`、扩词/排除词/提示注入；v1.19.2 MCP 逐服务独立连接与「一服务挂不影响其它与主链路」；v1.19.4 SSE `stage.detail` 命中/未命中契约；`web_sources` 结构与审计 citations 一致；改写提示词话题切换静态断言），全部离线、无业务代码改动，全量 pytest **269/269**；六项 P1 无降级（详见测试计划 §9）。前序 **v1.19.7** —— **v1.19.x P0 自动化覆盖补齐**：新增 `tests/test_weknora_v119x_p0.py` 13 条（管理员新增/角色变更/重置密码的越权与自锁、`cli_user` 保护、重置后凭据即时生效；`/api/skills` 内置技能保护与管理员写权限；自定义技能被 agents 校验/catalog/提示词真实消费；MCP 计算器表达式白名单拒绝代码注入），全量 pytest **251/251**；缺口清单与 P1/P2 降级理由见测试计划 §8。前序 **v1.19.6** —— **v1.14–v1.19.4 文档追补 + 一次性补丁脚本清理**：删除工作区根 `.patch10.py` / `.patch13.py`（全项目 0 引用、断言式一次性补丁，删除后 pytest **238/238**）；README 演进履历、LLD §6、API §10、数据库 §3.5、测试计划 §7、测试用例 §29–§31、交接 §39 补齐 v1.14–v1.19.4；经验仓库新增「一次性补丁脚本清理与文档追补取证」并更新索引（68 篇 / 总计 109）。前序 **v1.19.5** —— **用量细分口径 + 模型连接测试判定修复**：`save_message_usage` 兼容 LangChain `usage_metadata`（`input_tokens/output_tokens`）与 OpenAI 原生键名，`prompt/completion` 细分列不再恒 NULL；`POST /api/model-configs/test` 的 token 预算改为可配置（`model_test_max_tokens`，默认 512、下限 512），**正文为空一律 502**，不再把推理模型「预算耗尽 + HTTP 200 + 空正文」误报为连接成功；pytest **238/238**。前序 v1.19.0–v1.19.4 已交付：3D Trae 办公室 / 时效检索与计算器 / MCP 独立连接 / 思考过程与用户权限 / 自定义技能（见交接文档 §39）。

> 前后端分离演进（v1.1）进展：**阶段 1 API 化 ✅**（`src/api/` FastAPI 网关：REST + SSE + JWT `Authorization` 头鉴权，pytest 197/197）→ **阶段 2 Vue 3 SPA ✅**（`frontend/`：登录/问答/会话/管理端四视图 + SSE 流式 + 路由守卫）→ **阶段 3 收尾 ✅**（静态托管 `frontend/dist` + 前后端联调验证打通）→ **v1.1.1 收尾迭代 ✅**（Vue 登录页左右分栏改版 + EP 主色对齐翡翠绿 + Streamlit 弃用口径记录）→ **v1.2 Streamlit 移除 ✅**（`src/web/` 删除 + 依赖内聚归一 + pytest 86/86 回归）→ **v1.3/v1.4**（登录页极简重构 + 密码策略统一 / 知识库未命中兜底闲聊）→ **v1.5 主界面重构 ✅**（设计稿驱动：10 页高保真 → Vue 落地，9 页改版 + 3 新页 + SPA 回退，pytest 90/90）→ **v1.5.1 缓存策略根治 ✅**（`cache_control` 中间件：HTML `no-cache` / assets `immutable`，发新版免手动强刷）→ **v1.5.2 来源卡聚合 ✅**（同文件片段合并单卡 + 仅显示文件名 + `**加粗**` 渲染）→ **v1.6 对齐 WeKnora ✅**（纯侧栏应用壳 + 登录页轮播改版 + 智能体/产物/工具箱三新页 + PageHeader 统一页头 + /api/artifacts / /api/tools 两端点，pytest 90/90）→ **v1.7 全面对齐 WeKnora 第二期 ✅**（四 Stage：问答 stage 指示条 + 引用切片浮层 + 重新生成 / 文件夹树 + 切片编辑重嵌入 + 任务中心 / 长期记忆 + 模型目录 + ⌘K 命令面板 / Wiki 生成 + 知识图谱，pytest 99/99）→ **v1.7.1 Wiki 图谱修复 ✅**（图谱 0 边根因：prompt 未注入真实页面标题致模型编造关联全部匹配失败；修复为注入标题列表 + 严禁列表外引用，pytest 100/100）→ **v1.8 对齐 WeKnora 二期 · 进行中**（Stage A 模型管理 ✅：model_config 表 + /api/model-configs CRUD + 对话按 model_id/默认行即时构建模型 + 模型管理页配置卡 + 问答页模型选择弹层，pytest 102/102；Stage B 自定义智能体 ✅：agent 表 + 内置 4 种子 + /api/agents CRUD（内置可编辑禁删）+ 对话 agent_id 注入人设/bindings 收窄检索 + 智能体页后端驱动 + 问答页智能体选择弹层，pytest 106/106；Stage C @知识库限定检索 ✅：@ 按钮/`@` 键弹层多选文档 + mention_sources 交集限定检索 + 发送即清空与「已限定」徽标，pytest 109/109；Stage D 对话附件 ✅：/api/chat/attachments 上传解析临时全文（内存态 1 小时过期）+ 编入编号资料引用标注附件名 + 检索未命中仍强制 kb 以附件作答 + 问答页附件 chips，pytest 113/113）→ **v1.8.1 用户实测反馈修复 ✅**（@ 限定低分强制作答 + 弹层向上展开 + /api/model-configs/test 真实连通性测试 + 侧栏拖拽调宽 200~420px 持久化，pytest 113/113）→ **v1.8.2 智能体企业级配置 ✅**（对齐 WeKnora 创建智能体三大分区 19 项配置全量落库且逐项被对话链路消费 + `GET /api/agents/catalog` 能力目录同源 + 工具箱技能组真实下发 + 非法工具/技能/MCP 400 校验 + 前端双栏配置对话框 + 浏览器全功能 E2E 修复 5 处缺陷，pytest 119/119）→ **v1.8.3 智能体行为差异化 ✅**（`strict_kb` 严格库模式（第 19 扩展列）+ 推理脚手架注入全部作答节点 + 兜底分支 reasoning 专用展开式提示词 + 内置 4 种子按行为重写（seed_version=3 只补行为列）+ 生成空响应重试护栏 + 默认模型切 deepseek-chat（K3 保留可选）；同题实测 121 / 1624 / 70 严格拒答 / 1903 字，pytest 126/126）→ **v1.8.4 智能体配置联动校验 ✅**（`agent_type` 为唯一事实来源：`web/hybrid` 必须开 `web_search`——后端 POST/PATCH 合并现值 400 校验 + 图运行时归一化兼容旧脏数据 + 前端类型切换自动开启并锁定开关；pytest 128/128）→ **v1.8.5 模型配置校验与生效来源 ✅**（写入侧 `_clean_text/_clean_base_url/_clean_api_key`：名称/模型名含 `?`（编码损坏特征）/ 控制字符 / 超长 400，URL 必须 http(s) 无空白，Key 内部空白 400（POST/PATCH 同口径）；新增 `GET /api/model-configs/effective` 返回 `{source: db/env/none/offline, config, env, warnings}` 与优先级链同口径；模型管理页「当前生效」条 + 表单预校验 + 后端 400 回显；对话页「默认（内置）」显示实际落点；pytest 129/129）→ **v1.9 知识库空间文档管理 + 检索参数面板 ✅**（`GET /api/spaces` 两空间真实统计（文档 / 内容块 / 内容节 / 最近索引）+ `GET|POST /api/spaces/{key}/docs` 空间内列表与上传（按空间自动授权）+ visibility POST/DELETE 移入移出 + `GET /api/docs/{source}/detail` 文档详情（分节标题 / 切片数 / 索引时间）+ `GET /api/docs/{source}/file` 原文下载（路径限定 `data_dir`）；空间 = 授权口径视图，物理同库、检索内核零改动；问答页检索参数面板（top_k / hybrid_candidate_k / 双拒答阈值 / 温度 / 检索模式）经 `dataclasses.replace` 生成请求级 Config 快照，`GET /api/retrieval/defaults` 与 Config 同源下发默认值与范围，非白名单键 / 越界值 400，localStorage 记忆 + 恢复默认；pytest **134/134**）→ **v1.9.1 知识库未命中自动联网 ✅**（种子 `seed_version` 3→4：快速问答 / 深度推理改 `hybrid` + `web_search=1`，知识库问答仍 `strict_kb`、数据分析师仍 `rag`；升级只覆盖行为列不覆盖用户改动；存量库幂等迁移；前端七态来源徽标；Tavily key 走环境变量，未配置如实提示；pytest 135/135）→ **v1.9.2 口语日期检索规范化 + 默认链路联网 ✅**（`normalize_web_query()` 检索前把 `202610月24号` 规范成 `2026年10月24日`（越界值原样保留）；`agent=None` 非离线按 `hybrid` 处理（先库后网）、离线仍 `rag` 保演示与测试口径；问答页默认项文案改「默认 / 先库后网」；用户原句复测三链路全部 `route=web` 且均答出 BLG 0:1 MKOI；pytest 136/136）→ **v1.9.3 联网召回质量升级 ✅**（日期正则补 `2026.10.24` / `2026/10/24` / `2026-10.24` / 年份粘连等混写形态，`202610.24日年` 也能规范成 `2026年10月24日`；Tavily 检索参数 `basic/5` → `advanced/8`——前者只召回赛程前瞻稿、比分不在结果集，后者摘要直接给出四场赛果；单条 content 截断 300 → 1000 字；摘要段标「【联网搜索摘要（多来源整合）】」并在提示词要求优先采信；`_WEB_SYSTEM` 与 `_REASONING_DIRECTIVE` 加固数据口径「比分/胜负/名次/金额只能照抄，资料未给一律写『资料未给出』」；同 thread 先快速后深度复测两轮均 `route=web` 且四队对手齐全；pytest 137/137）→ **v1.9.4 修复覆盖面专项验证 + 数据分析师真实取数 ✅**（20 个跨场景用例验证 v1.9.3 修复**覆盖全面**（5 种日期写法 / 汇率 / 天气 / 菜谱 / 概念 / 知识库命中 / 严格拒答 / 闲聊 / 员工 / 双城对比 / 纯计算）；查出唯一真缺陷——数据分析师推荐问题「统计知识库里各类文档的数量」无对应工具；新增 `get_doc_stats` 读 `doc_meta` 真实取数（文件夹 / 扩展名 / 索引状态三维 + `group_by` 参数 + 异常降级文本）；意图规则三分支（含多轮追问「按文件类型分别统计」）；种子 `seed_version` 4→5 只补预设有 tools 的智能体；`GET /api/tools` 与 `TOOL_CATALOG` 同源 + 双向断言防空壳；实测三条均 `route=tools` 输出真实表格（2 篇 / 17 分块）；pytest **144/144**）→ **v1.9.5 Text2SQL 只读查询 + 按类型拆分块数 ✅**（§21.6 两条遗留项实测判定真实未实现 → 新增 `query_db` 只读 SQL 工具（四层安全闸：`mode=ro` / 语句白名单 / 13 表白名单 / 敏感列脱敏 + 自动 `LIMIT 100`）+ `get_doc_stats` 双计数桶（篇数 / 分块数）+ 意图正则补分块追问 + 有界多轮 ReAct（`max_rounds=3`，单轮做不了「查表清单 → 逐表计数」）+ 种子 `seed_version` 5→6；实测 7 例全部 `route=tools` 或受控拒绝，pytest **157/157**）→ **v1.9.6 检索召回宽度修正 + 统计口径对齐 ✅**（回归扫描发现两处真实缺陷：① `hybrid_retrieve` 在 RRF 融合后**固定截前 10**——正确切片在单通道排第 10、融合后排第 18，直接被挡在重排之外，导致「简历结构」只答 6/7 部分、对照题 `web` 回落失败；`hybrid_candidate_k` 8→16、范围 4–16→4–32，新增 `RERANK_CANDIDATE_FACTOR=2` 取 `候选×2` 进重排；② `get_doc_stats` 只读 `doc_meta` 漏统计 CLI 入库文档（2 篇/17 块 vs 4 篇/28 块），改以向量库 `list_sources` 为主表、`doc_meta` 仅补状态/文件夹，与 `/api/docs`、`/api/spaces` 同口径；实测结构题 0.9214 / 对照题 kb 0.9584 / 统计 4 篇 28 分块，pytest **158/158**）→ **v1.9.7 会话越权 + 归类校验修复 ✅**（其余模块写链路回归：`GET /api/sessions/{id}/history` 无归属校验，demo 可读 admin 历史；`POST /api/docs/move` 接受不存在 folder_id 留悬空数据。新增 `get_session_user`（越权 404、admin 全量）+ `folder_exists`（目标不存在 400）；补 5 条断言，pytest **158/158**；Tavily key 写入 `.env` 后联网实测 `route=web` / `tools` 均通过）→ **v1.14.0 全量对齐 WeKnora · UI 复刻一期 ✅**（设计令牌 + 登录页改版 + 对话欢迎态）→ **v1.15.0 UI 复刻二期 ✅**（知识库页 / 智能体页 / Onboarding 引导流）→ **v1.16.0 知识库语义搜索 ✅**（`POST /api/knowledge/search` + `GET /api/knowledge/hint` + 独立搜索页；与问答链路检索分离）→ **v1.17.0 多知识库注册表 + KB 类型 ✅**（`/api/kbs` 增删改查（有文档拒删）+ 每库独立 Chroma collection + `document/faq` 类型 + 分块参数 + `doc_meta.kb_id` 归属）→ **v1.18.0 FAQ 直答 + 对话 KB 选择收尾 ✅**（FAQ 优先 / 直答阈值 0.9 / 分数加权 1.2 + chat `kb_ids` 前端多选）→ **v1.18.1 对话细节四件 ✅**（回答反馈 `POST /api/sessions/{id}/feedback`（👍/👎，按会话+问题定位）等，REA 对照审计）→ **v1.18.2 引用 UI 复刻 ✅**（按 REA 提取语义对齐引用块）→ **v1.18.3 会话管理收尾 ✅**（重命名 / 置顶 / 删除三端点 + 统一归属闸，补齐 v0.6.0 遗留 db 函数）→ **v1.18.4 侧栏收起死局修复 ✅**（收起态误隐藏展开按钮，改 `.zk-toggle` 白名单只隐藏通知/命令面板两钮）→ **v1.19.0–v1.19.4 累积迭代 ✅**（3D Trae 办公室（`/trae-office`，机柜简介卡 + 模拟故障）/ 时效检索（`news` 主题 + 近 2 天窗 + 12 条）/ SSE MCP 计算器与时效召回强化（前瞻稿 `exclude_terms`）/ MCP 服务逐服务独立连接故障隔离 / 工具箱归位 + 会话草稿 + 产物页签等细节 / 思考过程阶段明细 + 用户权限管理 + 自定义技能注册），详见交接文档 §39）→ **v1.19.5 用量细分 + 连接测试判定修复 ✅**（`save_message_usage` 兼容 `input_tokens/output_tokens` 与 `prompt_tokens/completion_tokens` 两套键名，细分列不再恒 NULL；连接测试 token 预算可配置（默认/下限 512）；**空正文一律 502** 并回显 `finish_reason`；pytest **238/238**）→ **v1.19.6 文档追补 + 临时脚本清理 ✅**（删除 `.patch10.py` / `.patch13.py`，补齐 v1.14–v1.19.4 文档，pytest **238/238**）→ **v1.19.7 测试覆盖补齐 ✅**（v1.19.x P0：管理员账号三端点权限/自锁/凭据一致、技能注册表内置保护与真实消费、MCP 计算器白名单；新增 13 条全离线用例，pytest **251/251**）→ **v1.19.8 P1 自动化覆盖补齐 ✅**（v1.18.4 侧栏收起态源码级断言 / v1.19.0–1 时效检索参数与扩词排除提示 / v1.19.2 MCP 逐服务隔离 / v1.19.4 SSE `stage.detail` 与 `web_sources` / 改写提示词话题切换；新增 18 条全离线用例，pytest **269/269**）→ **v1.19.9 P2 浏览器 E2E 补齐 ✅**（`tests/e2e/`：Playwright Python + pytest 真实 Chromium 13 条（设计令牌与登录页 / 欢迎态 / 知识库页 / 智能体页 / Onboarding / 侧栏收起与拖拽 / 3D 办公室与机柜卡 / 工具箱归位 / 员工端零 `/api/kbs` / 会话草稿 / 产物页签），`E2E_BASE_URL` 门控，E2E 单跑 **13/13 PASS**、全量 pytest **269 passed / 13 skipped**，零业务代码改动）→ **v1.20.0 管理端 UI 可用性修复 ✅**（侧栏导航与会话区分层滚动（`.zk-nav-scroll` 导航自滚 + `.zk-sess-area` `flex:1 1 0` / `min-height:180px`，889/768/900 三高度与收起态 72px、常规态 260px 全覆盖）/ 文档卡百分比改「切片占比」并弱化进度条 / 删除「100% 引用可溯源」硬编码假指标 / 产物时间统一 `MM-DD HH:mm` 与网格列宽 268px / 技能卡徽标 `flex-shrink:0` / 知识库分块参数补「分块/重叠」标签与 tooltip / 上传文档就地弹框 / 智能体操作收进卡片底部 / 「新建知识库」降次按钮 / 「注入故障」改「模拟故障」降次按钮；新增侧栏三高度 E2E 回归，E2E **14/14 PASS**、pytest **269 passed / 14 skipped**）→ **v1.20.1 收尾项清理 ✅**（3 条 `????` 会话查实均为 boss 名下、各 1 条消息且原问题不可还原 → 统一改标题「乱码输入测试（编码残留，原问题不可还原）」不删空壳外的有效会话 / 推荐问题「知识库都收录了哪些文档？」新增真实 `list_docs` 工具（分组清单 + 权限与库范围过滤 + 意图规则 + 种子 v7）/ `requirements.txt` 23 个依赖改 `>=x,<y` 并 dry-run 验证 / `uploads/` 全仓零引用，确认上传落 `data_dir`，待办作废 / `<960px` 窄视口侧栏自动 72px 图标栏 + 知识库/产物/智能体三页无横向溢出与卡片重叠（E2E 新增 2 条）；E2E **16/16 PASS**、pytest **274 passed / 16 skipped**）→ **v1.20.2 乱码会话清洗脚本化 ✅**（`????` 会话标题清洗固化为 CLI 第七模式 `cleanup-sessions`（默认 dry-run / `--apply` 才写 / 复用 `db.py` 连接与事务 / 路径取 `cfg.db_path_abs`），匹配只命中「整体由半/全角问号构成」的占位标题（正则 `^[\s?？]+$`），有消息改「乱码输入测试（编码残留，原问题不可还原）」、空壳只提示不删，`WHERE id=? AND title=?` 精确更新且重复执行 0 条；三条已定口径写入文档（`list_docs` 每库 50 篇上限保持 / 窄视口 960px 保持 / `uploads/` 不建）；新增 `tests/test_session_cleanup.py` 4 条，真实库 dry-run **0 条待处理**）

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

### 能力边界（v1.27.0 实测记录）

- **判定只解决「话题相关但答案槽缺失」，不解决检索召回**：H6「支持哪些导出格式」被判可答，因为语料踩坑记录确有「导出 PDF 后多设备检查」，PDF 是真实导出格式——这是判据下的正确可答，不是漏拒；H 拒答 9/10 仍达标。
- **B 类边界题会放行**：留出集 15 条基线可答题中 2 条被判可答——「切分后每块保留的元数据字段名是什么」（语料写了「来源文件与节标题」但没写 `source`/`section` 字段名）、「块大小 800→600 依据的指标是什么」（语料写了「经评测调优」但没写指标）。按「边界偏可答」的既定取舍放行，不通过改判据/调阈值掩盖。
- **判定失败一律不拒**：关闭开关、离线（FR-038）、超时（3s）、异常、输出非 JSON → 维持现状作答。这是可用性优先的显式取舍；代价是模型抖动时漏拒会回到 v1.26.0 水平。
- **延迟不是零成本**：配对增量 p50 430ms、朴素前后差 +567ms，均在 600ms 门槛内但已占大头；判定位于生成之前，**没有可并行的有效对象**，进一步提速只能换更小模型（7B 实测正向误拒 5 条）或减少证据条数（有误拒风险）。
- **判据依赖小模型遵循指令**：14B 在「计数题逐字数」「指认题同义表述」两条规则缺失时会误拒（P28/P58），提示词已补通用规则而非个案；换模型需重跑 67 正 + H + 留出集。
- **引用真实性不等于答案正确**：本轮核验的是「引用编号在上下文范围内且引用句与正文有重合」（66/66），不覆盖「答案选错片段但引用合法」的语义错误。

**以下为 v1.26.0 记录（仍然成立）：**

### 能力边界（v1.26.0 实测记录）

- **查询改写只作用于「已判定拒答」的请求**：基础检索跨阈的请求不触发改写，因此不可能把原本作答的正向题改坏（89 题正向 100%）；关闭 `query_expand_enabled` 即完全回退 v1.25.0 行为。
- **改写不是万能**：61 号同义问法 10 条中 S6（0.0385）与 S8（0.2816）改写后仍未跨阈；C 方案能修 S8（0.7270）但 p95 延迟 +293%，不采纳。这两条属改写能力边界，不通过下调阈值规避。
- **近域拒答边界不变**：H1–H10 在门禁策略下仍 0/10 被作答（改写只在已拒请求上做，未制造伪匹配）；v1.25.0 记录的维度词表外漏检问题依旧存在。
- **单条扩展请求延迟 +103%**（p50 1.00s→2.03s，p95 1.31s→2.32s，额外约 230 LLM tokens / 次），超过 50% 成本上限；因触发面仅限被拒请求（89 题中 23 道，整体约 +26%）、且主指标收益明确（61 号跨阈 + 同义鲁棒性 4/10→8/10）而采纳。若后续全量开启改写，需重新评估该上限。
- **改写依赖 LLM 可用性**：超时（`query_expand_timeout_s=8.0`）、异常、离线（FR-038）或输出不合约（空/超长/与原问等价）一律返回 `None`，原链路照常拒答/兜底，增强路径不得拉低可用性。


**以下为 v1.25.0 记录（仍然成立）：**

- **近域拒答依赖可配置维度词表**：`refuse_scope_attributes`（语言/租户/并发/私有化/价格等）由 22 道负向题取证枚举。词表外、且 rerank 分落在 `[0.39, 0.95)` 的「属性缺失型」问题会被作答。
- **词表外漏检三类**（10 条难近域实测 0/10 拒答）：①数量/参数未写（幻觉率降幅 0.9139、网格步长 0.9119、文档字数 0.8139）；②名称未写（算法名 0.7488、解析器名 0.9606、规划策略 0.4755）；③关系未写（Chroma 持久化路径 0.6624、导出格式 0.5329、制定方 0.4285）。
- **通用查询词覆盖率无法替代词表**：0 误伤点对上述 10 条召回 **0/10**；要召回 7/10 需把阈值设到 0.80，代价是 **14 条正向误伤**（如「简历要写几页？」「RAG 的中文全称是什么？」）。覆盖率只判断「词是否出现」，不判断「答案是否存在」——3 条漏检题的覆盖率仍为 1.00。详见 [可行性实验报告](docs/审查-review/v1.25.0-refuse-generic/report.md)。
- **高置信带豁免**：Top-1 ≥ 0.95 不做规则拒答（H10 0.9606 因此漏检），该豁免为保护正向题而保留。
- **词表外「远域」问题仍由基础阈值覆盖**：12 条词表外远域题（数据源/办公软件/操作系统/浏览器/移动端/SSO/并发/上下文窗口/推理成本/二次开发/备份/训练数据）Top-1 均 < 0.24，全部被 0.39 阈值拒答，不受上述边界影响。
- **61 号属 reranker 措辞校准边界**：正确块 `ATS#10` 已是 rerank 第 1 名，但该问句措辞下仅 0.0824；同一块换问法可达 0.9495–0.9784，整节父块全文也仅 0.2477。属模型能力边界，**不通过下调阈值规避**。详见 [61 号诊断报告](docs/审查-review/v1.25.0-issue61/report.md)。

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
│   ├── main.py                      # CLI 入口（七模式：build/chat/sessions/eval/experiment/user/cleanup-sessions）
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

### 语料范围（v1.31.1 书面口径）

默认知识库 `kb_collection` 的语料口径**写实**为 **124 个来源 / 2532 个分块**（2026-11-08 实测 `blocks 2532 / sources 124`），不为凑「133 篇」加入任何不该入库的文件。范围定义与路径级排除清单见《数据库设计说明书》§6，摘要如下：

- **纳入**：`data/` 递归扫描的 `.md` / `.txt` / `.docx`（loader 支持的文档后缀），且未被 `data/.kbignore` 排除。
- **排除（5 个文档文件）**：2 个测试种子 `_test_seed_0.md` / `_test_seed_1.md`；`faq.md`（独立库 `kb_FAQ_hezk`）；2 个 SHA256 完全相同的重复文件（`经验仓库/.../简历写作规范-resume-writing-standard.md` 与 `经验仓库/开发提示词经验总结文档.txt`，只保留根目录 / `.md` 版本）。
- **排除（9 个非文档后缀）**：`.gitkeep` / `.kbignore` / `app_offline.db` / `cn_geo.json` / 5 个评测集与幻觉实验 `.json`。
- **不凑数的依据**：「133」来自经验仓库 `md120 + py10 + mjs3`，`.py` / `.mjs` 不在 loader 支持范围，故不纳入。
- **索引重建**：`python src/main.py build --rebuild`（先 `$env:PYTHONPATH='src'`）。`src/document/indexer.py` 的 `HNSW_METADATA`（`hnsw:space=cosine` + `sync_threshold/batch_size=1e8`）是规避 chromadb 1.5.9 Windows 落盘缺陷的必要设置，**不可删除**；`requirements.txt` 已锁死 `chromadb==1.5.9`，升级前必须重跑重建与四条基线。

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

# 4.1 乱码会话标题清洗（v1.20.2：问号占位标题，默认 dry-run 只打印候选）
python src/main.py cleanup-sessions            # dry-run：列出 id / owner / 旧标题 / 消息数 / 拟改标题
python src/main.py cleanup-sessions --apply    # 确认后写库（按 id + 旧标题精确更新，幂等）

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
#     （可选）计算器 MCP：python mcp_calc_server.py  # SSE :8327，数据分析师智能体已装载
#     /api/health 健康检查；/docs 自动 OpenAPI 文档；无密钥自动降级离线
# 8b. 前端 Vue SPA
cd frontend && npm install && npm run dev      # 开发：http://localhost:5173（/api 代理到 8000）
cd frontend && npm run build                   # 生产：构建到 frontend/dist，由 FastAPI 静态托管
#     JWT 权威实现：src/api/auth_jwt.py（v1.2 归一，Streamlit 端已移除）

# 8c. 本地一键启动（v1.35.0 起，替代原 Docker Compose）
#     前置：Python 3.11+ / Node 18+；根目录 .env 或系统环境变量提供 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1          # 构建 dist + 起后端 :8000（同源托管前端与 /api）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Port 8010   # 端口可配置
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -SkipBuild    # 跳过前端构建（dist 已就绪）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Logs         # 查看后端日志（logs/local-server.out.log / .err.log）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Stop         # 停止服务并释放端口
#     启动后：前端 http://127.0.0.1:8000；健康检查 GET /api/health；PID 与日志落 logs/local-server.*
#     无容器隔离：单进程 uvicorn 同时提供 SPA 静态资源（history 回退）与 API/SSE

# 8d. 启动期配置校验（v1.28.0）
#     在线模式缺密钥 / 参数非法 → 启动即失败并给出具体字段（FR-050）
#     例：python src/main.py build  → [启动检查] 缺少 DEEPSEEK_API_KEY ...
#         uvicorn 启动同样在 lifespan 阶段抛 ConfigError，不会带病运行
#         （校验的是「在线配置」本身，不会因为 get_cfg() 自动降级离线而漏检）
#     仅显式 KB_ALLOW_OFFLINE=1 才允许无密钥启动（pytest / 纯离线演示）

# 8e. 观测：全链路分段计时（v1.28.0，FR-049）
#     七段：rewrite / expand / retrieve / fuse / rerank / answerability / generate
#     结构化日志落 logs/timing.jsonl（一行一请求，含 request_id）
#     admin 接口按请求查询：
#       GET /api/timings?limit=50               最近 N 条原始记录
#       GET /api/timings/stats?limit=500        按段聚合 p50/p95/max/mean
#       GET /api/timings/{request_id}           按请求号精确取一条
#     关闭开关：config.timing_enabled=false（埋点变空操作，行为零差异）
#
# 8e-1. 用户视角三段口径（v1.28.1，FR-053）
#     TTFT      : 请求 → 首个 token          （用户在等白屏）
#     stream    : 首 token → 末 token        （用户边看边出）
#     tail      : 末 token → final           （答案已完整，用户在等「结束」）
#     post_final: final → SSE 结束           （用量落库 / 标题 / 追问 / 记忆抽取）
#     total_ms  : 请求 → 图执行结束，【含拖尾】，与用户体感不等价，仅内部对照
#     读取：GET /api/timings/stats → _user（三段 p50/p95/max）+ _phases（流尾各阶段）
#     备注：v1.28.1 起记忆抽取延后到 final 之后，拖尾 p50 1111ms → 35ms

# 8f-1. 联网兜底总开关（v1.37.0）
#     默认（不设变量）= True：知识库低分且未命中 V-01 内部问题 / strict_kb 时自动转联网（v1.36.0 行为）
#     关闭：WEB_FALLBACK_ENABLED=0（或 false / no / off）
#       → 不进 web 分支、不调用 web_search；继续按 V-01 拒答 / 检索恒空拒答 / clarify / 查询改写 / fallback 顺序落点
#       → 代价：H3 类「库内无具体答案」题由 web 变 refuse；公共常识/时效题由 web 变 fallback（零引用 + 「不来自企业知识库」声明）
#     不受影响：显式「联网」智能体（agent_type=web）、kb_enabled=False 分支、离线模式（本就不装载 web_search）；V-01 两态均优先拒答
#     适用：企业内网 / 离线交付 / 禁止问题外发第三方搜索的部署

# 8f. CI（v1.28.0）
#     GitHub Actions：.github/workflows/ci.yml（backend pytest + frontend npm build）
#     本地等价模拟：powershell -ExecutionPolicy Bypass -File scripts/ci.ps1
```

### 角色说明（v1.29.0：管理员与员工信息架构分离）

登录后按账号角色进入各自界面，两侧互不串门：

| 角色 | 落地页 | 可见导航 | 说明 |
|---|---|---|---|
| `employee`（员工） | `/`（问答欢迎态） | 新对话、知识库、知识搜索、Wiki、智能体、Trae 办公室、产物（7 项）+ 侧栏会话列表 | 与 v1.28.x 完全一致，未做任何改动 |
| `admin`（管理员） | `/admin/docs`（文档管理） | 工具箱、管理总览、文档管理、任务中心、用户与权限、知识库空间、运行日志、自动化、集成中心、模型目录（10 项） | 不渲染员工导航、会话列表、首登引导，也不发 `/api/sessions` 请求 |

- **藏 + 拦**：员工侧路由（`/`、`/agents`、`/artifacts`、`/kb-overview`、`/knowledge-search`、`/wiki`、`/office`、`/sessions`）均带 `meta.employee`，管理员直接输入 URL 会被 `router.beforeEach` 重定向到 `/admin/docs`；管理侧路由带 `meta.admin`，员工访问回 `/`。
- **无后门**：不提供「去员工端」入口，也不做预览式聊天；管理员要体验问答须用员工账号登录。
- **落地页理由**：文档管理是知识入库运维的起点（文档不入库，问答/知识库空间/评测都无从谈起），也是管理员最高频动作。
- **登录态存储（v1.30.0）**：`zhiku_token` / `zhiku_user` 存 `sessionStorage`（标签页级隔离），同浏览器两个标签可各持一个身份；localStorage 旧键在启动时幂等清理。
- 实现位置：`frontend/src/router/index.ts`（`ADMIN_HOME` + 守卫）、`frontend/src/layouts/MainLayout.vue`（条件渲染）、`frontend/src/views/LoginView.vue`（登录跳转）、`frontend/src/components/CommandPalette.vue`（命令分流）。

## 六、当前成果（截至 v0.8.0）

- **功能**：42 项功能清单已实现 42 项（16 项高优先级核心 + 评测支撑件 + 混合检索/重排/幻觉实验 + 文档管理三件套 + 溯源审计落库/会话历史/查询改写 + 工具调用/MCP 集成/完整降级链路 + 用户认证/角色权限/文档可见性 + 配置管理/知识库空间/日志管理 + Web 前端问答/文档管理/引用跳转/会话列表 + 追问澄清（v1.21.0，FR-013） + 评测集管理界面化（v1.22.0，FR-039））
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

## 版本历史

### v1.38.0 —— 回答来源徽标四类可辨 + `qa_record.route` 持久化（2026-11-09）

- **问题**：来源徽标只靠「引用是否为空 + 是否拒答」反推，历史回放把 `kb` 空 context 兜底错标为「知识库依据」、把 `web` 零来源错标为「联网检索」，正文与徽标矛盾；旧 `fallback` 与 `direct` 文案混同
- **后端（最小改动，`src` 确实变更）**：`src/db.py` 的 `qa_record` 增可空 `route TEXT`（无默认、无索引），`_ENRICH_COLUMNS` 走 `_ensure_columns` 幂等补列；`save_qa_record(..., route=None)`；`get_history` 原样返回 `route`。`src/agent/graph.py::audit_node` 只写**已算好的** `state["route"]`，不参与判定
- **既有 `app.db` 实测迁移**：迁移前 8 列（`id,session_id,question,answer,refused,citations,created_at,feedback`）→ 迁移后 9 列（尾部 `route`）；行数不变；666 条既有记录 `route` 全为 `NULL`。迁移中同时发现该库 `idx_qa_session` 等索引条目损坏（历史强杀进程遗留），`PRAGMA integrity_check` 确认非本次迁移引起，`REINDEX` 后 `integrity_check = ok`
- **前端四类徽标（引用优先）**：`知识库依据`（绿）/ `联网检索`（蓝）/ `无知识库依据（模型通用知识）`（琥珀，`fallback`、`direct`）/ `闲聊`（中性）；零引用细分 `未作答 · 知识库暂不可用`（`route=kb`）、`未作答 · 联网未获可核验来源`（`route=web`）、`未作答 · 知识库无相关内容`（`refuse`）、`待补充信息 · 已暂停作答`（`clarify`）、`工具调用 · 无知识库依据`（`tools`）。有 web 引用才显示「联网检索」，来源被过滤为空时不再冒充
- **纠错**：① `kb` 空 context：`知识库依据 → 未作答 · 知识库暂不可用`；② `web` 零来源：`联网检索 → 未作答 · 联网未获可核验来源`；③ `fallback/direct`：`通用对话/通用知识 · 知识库未命中 → 无知识库依据（模型通用知识）`；④ `tools`：`工具调用 → 工具调用 · 无知识库依据`
- **真实取证**：HTTP/SSE 四题 route=`kb/fallback/refuse/casual`（kb 4 条引用、其余 0）；Playwright 历史回放 DOM 依次 `知识库依据` / `无知识库依据（模型通用知识）` / `未作答 · 知识库无相关内容` / `闲聊`；8 条零引用路径 + 新旧记录混排 + 实时/刷新一致性均取真实 DOM 文本
- **E2E 脆弱断言（改断言，不加绕过）**：`test_new_session_appears_selected_after_answer` 删除 `before+1` 计数，改为「当前 thread 出现在会话列表且 `data-active` 唯一命中它」。真实数据验证：给 `e2e_emp` 灌到 **56 条**（前端 `limit=50` 截断）后，DOM 实测列表 50 条、新 thread 在列表、`data-active` 唯一命中、刷新后仍成立，改后用例 **PASSED**；临时会话已清理
- **回归**：pytest **510 passed / 29 skipped**（309.13s）、前端 build 退出码 0、E2E **dev 29 passed** / **dist 29 passed**（后端 :8000 托管 dist）；跑完 8000/5173 已停、端口释放
- **四条基线（`src` 变更后必跑）**：v2 **89/89**（正向 67/67、拒答 22/22）、H **10/10**、L **15/15**；与 v1.37.0 默认态逐题 diff **0 / 0 / 0**
- **评测覆盖边界（如实说明）**：评测 CLI 只走「检索 + 拒答/可答性判据」，**不消费 `route`、不渲染前端徽标、不覆盖 `web` 兜底分支**。因此「四条基线 0 变化」只证明判定链未被改动，**不能**证明徽标文案正确；徽标正确性由 HTTP/SSE + Playwright DOM 取证单独承担（四题 + 8 路径 + 混排）
- **未动口径**：阈值 0.39、投票、题面/标注、检索参数、判定规则文本、分支顺序、生成内容全程未改
- **文档同步**：功能规格 §25、LLD §17、测试用例 §61（TC-063）、数据库设计 §3.6 + `qa_record` 表结构/DDL、交接 §74、README 版本历史、审查报告 `docs/审查-review/v1.38.0-no-citation-label/report.md`、TodoList

### v1.37.0 —— 联网兜底总开关：可配置关闭 + 关闭态落点与代价实测（2026-11-09）

- **开关**：`src/config.py` 新增 `web_fallback_enabled: bool = True`（env `WEB_FALLBACK_ENABLED`，`1/true/yes/on` 开、`0/false/no/off` 关），默认 True 保持 v1.36.0 行为；`.env.example` 同步说明块
- **接入点（唯一）**：`src/agent/graph.py::classify_node` 的「`agent_type=="hybrid" and web_enabled` → web」分支追加 `and config.web_fallback_enabled`；关闭时**不进 web 分支、不调用 `web_search`**。显式联网智能体（`agent_type=web`）、`kb_enabled=False` 分支、离线模式不受影响
- **关闭态落点（按既有优先级，实测）**：V-01 内部组织问题拒答 → 检索恒空拒答 → clarify → 查询改写 → fallback。5 题真实 HTTP/SSE：H3 `web→refuse`（可答性拒答文案）、C1 太阳系 `web→fallback`、C2 诺贝尔奖 `web→fallback`（均零引用 + 「不来自企业知识库」声明）、P1 快速问答 `kb` 不变、I1「我们公司今年营收目标」两态均 V-01 `refuse`（同文案）；**无 500、无静默「能答」**
- **默认态等价（5 题逐题对比 v1.36.0）**：H3/C1/C2=`web`、P1=`kb`、I1=`refuse`，route 逐题一致；web 引用条数受外部搜索结果影响（H3 4–8、C1 3–4、C2 3–4），不承诺定值
- **四条基线两态逐题 diff**：默认态 v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **15/15**；关闭态完全相同，`TOTAL changed questions (default -> closed): 0`。原因：评测 CLI 只走「检索 + 拒答/可答性判据」，**不消费 web 分支**，故关闭不改变 H 基线；H3 的 `web→refuse` 只在产品链路出现
- **关闭的代价（必须知情）**：① H3 类「库内无具体答案」题失去联网答案，由 `web` 变 `refuse`；② 公共常识 / 时效题由 `web` 变 `fallback`，不再有网页引用与实时信息；③ 评测口径看不到这些变化（两态均 10/10），**不能以基线未掉分作为「关闭无代价」的证据**
- **新增测试**：`tests/test_v1370_web_fallback_switch.py` 4 个函数 / 5 例——默认态转 web、关闭态 `route=fallback` 且 `web_search` 零调用（monkeypatch 哨兵）、V-01 两态均拒答（parametrize）、配置默认值与 env 覆盖；`tests/test_api.py` 新增关闭态不 500（SSE final `route=fallback`、`invoke_tool` 零调用）
- **全量回归**：pytest **506 passed / 29 skipped**（286.63 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed** / **dev 29 passed**；跑完 8000/5173 已停、端口释放
- **未动口径**：拒答阈值 0.39、投票、题面/标注、检索参数、判定规则文本全程未改；未为「两态都满分」调其它分支
- **文档同步**：功能规格 §24（FR-059）、LLD §16、测试用例 §60（TC-062）、交接 §73、README 版本历史 + 8f-1 配置说明、审查报告 `docs/审查-review/v1.37.0-web-fallback-switch/report.md`、TodoList
- **前序 v1.36.0（联网兜底审计）**：见顶部版本说明与 `docs/审查-review/v1.36.0-web-fallback-audit/report.md`

### v1.35.0 —— 移除 Docker 部署形态：本地一键启动替代（2026-11-09）

- **为什么删**：Docker 从未成为可验证的主路径（v1.30.0 记录本机 Docker Desktop 无法启动、容器未起），却持续被文档当作部署方式引用，形成「文档说有、实际没跑」的失真。本轮先做可实测的本地替代，再移除部署形态
- **替代路径**：新增 `scripts/start-local.ps1`——检查 `.env`/系统环境变量的 `DEEPSEEK_API_KEY`、`SILICONFLOW_API_KEY`（模板占位值视为未配置）→ 端口占用检查 → `npm run build` → `Start-Process` 起 `uvicorn api.app:app --app-dir src`（默认 `127.0.0.1:8000`，同源托管 `frontend/dist` 与 `/api`）；参数 `-Port` / `-SkipBuild` / `-Stop` / `-Logs`，日志 `logs/local-server.out.log` / `.err.log`，PID `logs/local-server.pid`
- **删除清单（6 个容器部署文件）**：根 `Dockerfile`、`docker-compose.yml`、`.dockerignore`；`frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf`
- **CI 不变仍有效**：`.github/workflows/ci.yml` 与 `scripts/ci.ps1` 本就只做 `pytest` + `npm run build`，无 docker build/push 步骤，删除后无需改动（YAML 已静态校验）
- **验证**：删净后从零执行脚本，首页 **200**、`/api/health` **200**（`offline:false`）、真实登录后 SSE 问答 **187 token + final**（route=kb、2 引用、score 0.99986）；`-Stop` 后端口释放；pytest 全量、前端 build、E2E dist + dev 均通过
- **未动口径**：`git diff -- src` 为空；拒答阈值 0.39、投票、题面/标注、检索参数、判定规则文本全程未改，四条基线按规则免于重跑（结论沿用 v1.34.1 默认态 67/67、22/22、10/10、14–15/15）
- **历史留痕**：`docs/审查-review/**` 与 v1.28.0/v1.30.0 等历史版本条目里的容器记录保留原文；历史报告中的容器部署记录已随 v1.35.0 移除部署形态，仅作历史留痕
- **文档同步**：README（快速开始 8c / 版本历史）、功能规格 §15.4、LLD §7.5、SRS §1.2+FR-052、架构 §容器化部署段、测试计划 §11、测试用例 §29、交接 §62.5+§71、TodoList
- **证据**：`docs/审查-review/v1.35.0-remove-docker/report.md`、`logs/_v135_start2.out.txt`、`logs/_v135_smoke_after.out.txt`

### v1.34.1 —— 窄规则默认开启：默认态四条基线重跑 + 默认生效取证（2026-11-09）

- **默认值变更**：`Config.answerability_narrow_rules` **`False → True`**；`.env.example` 同步说明，关闭方式 `ANSWERABILITY_NARROW_RULES=0`（关闭态判定提示词与 v1.33.2 逐字节等价，`judge_system_prompt(关闭 cfg) is JUDGE_SYSTEM_PROMPT` 复跑为 True）。未改阈值 0.39、未加投票、未改题面/标注/检索参数、未改规则文本
- **默认生效证据（不设任何环境变量，默认启动）**：判定提示词 **1069 字符**（关闭态 672），真实服务日志 `判定提示词：1069 字符（narrow_rules=True）`；设 `ANSWERABILITY_NARROW_RULES=0` 启动为 `672 字符（narrow_rules=False）`
- **真实 HTTP/SSE 冒烟**：L11 `route=refuse`（2 次一致、0 引用）；H3 `route=web`（知识库判定不可答后走 v1.9.1 联网兜底，1–2 引用，正文「资料未给出字数」）；正向 POS1/POS4 均 `kb`（0.9999 / 0.9002，未误拒），POS2 命中 clarify（开关前后一致），POS3 为弱检索边界（两态均未给出答案）
- **默认态四条基线（对比 v1.33.2 关闭态逐题 diff）**：v2 正向 **67/67**、负向 **22/22**（89 题零变化）、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）**；全 114 题**仅 H3、L11 两处 FAIL→PASS**
- **代价（默认态 25 次判定）**：延迟均值 **678.5 ms**（关闭 467.4，上一轮开启态 573，+18.4%）、input token **1177.6**（关闭 901.6，上一轮开启态 1121，+5.0%）；含 1 次 4372 ms 离群，单会话样本仅作量级参考
- **全量回归**：pytest **500 passed / 29 skipped**（312.41 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed**（56.99 s）/ **dev 29 passed**（56.63 s）；跑完 8000/8001/5173 全停、端口已释放
- **口径统一**：本文档及所有设计与计划文档中，L 一律写 **14–15/15（区间，受 L9 判定抖动影响）**；历史单次观测值（14/15、15/15）不再作为稳定基线
- **未验证**：L9 抖动未治理；H 10/10 仅单轮；真实链路 H3 为 `route=web` 而非 `refuse`（联网兜底策略未改）；仅 Qwen2.5-14B；多 worker 未验证。详见 `docs/审查-review/v1.34.1-default-on/report.md`

### v1.34.0 —— 可答性判据窄规则实验：H3 / L11 正确拒答（2026-11-09，默认关闭）

- **目标**：只修两道系统性误判——H3「简历写作规范文档一共有多少字？」（把 `5.9 KB` / 分块数当字数）与 L11「块大小 800→600 依据的指标是什么？」（把「经评测调优」当指标），**不许牺牲正向集**
- **改动面**：`src/qa/answerability.py` 新增 `NARROW_RULES` + `judge_system_prompt(cfg)`，仅在开关打开时插到原提示词「取舍」段之前；`src/config.py` 新增 `answerability_narrow_rules`（env `ANSWERABILITY_NARROW_RULES`，默认关闭）。**未改** `rerank_refuse_threshold=0.39`、未加投票、未改题面/标注/检索参数、未动高置信跳过分支
- **三条窄规则**：① 文档字数总量题必须有明确总量陈述，文件大小/分块数/条目数不算；② 「依据的指标是什么」题必须写出具体指标名称，「经评测调优」「优化后收敛」或机制解释不算；③ 问某指标的具体取值必须给出明确数值，仅出现指标名称不算（第三条同时修掉初版规则引入的 L12 回归）
- **四条基线（开/关逐题比对，非仅总数）**：v2 正向 **67/67 → 67/67**（0 变化）、负向 **22/22 → 22/22**（0 变化）、H **9/10 → 10/10**（H3 FAIL→PASS）、L **14–15/15（区间，受 L9 判定抖动影响；关闭 14/15 → 开启单轮 15/15）**（L11 FAIL→PASS）。全 114 题**只有 2 道变化，且都是 FAIL→PASS**
- **专项取证**：L11 关闭态 5/5 判可答 → 开启态 5/5 判不可答（missing=具体指标名称）；H3 关闭态 5/5 判可答 → 开启态 5/5 判不可答（missing=字数总量陈述）；H3 三种问法（原问法 / 「这份文档的字数是多少？」/「全文总共有多少个字？」）开启后**全部稳定拒答**
- **口径说明**：L 的对外口径为 **14–15/15（区间，受 L9 判定抖动影响）**；单轮 15/15 不代表稳定。v1.34.1 起该规则默认开启，故现默认态基线即 14–15/15
- **全量回归**：pytest **500 passed / 29 skipped**（286.68 s）、前端 `npm run build` 退出码 0、E2E **dist 29 passed**（61.94 s）/ **dev 29 passed**（55.25 s）；跑完 8000/5173 端口已释放
- **文档同步**：功能规格 §23、LLD §15、测试用例 §58、交接 §69、README 版本历史、审查报告 `docs/审查-review/v1.34.0-answerability-narrow/report.md`、TodoList；数据库设计不涉及

### v1.33.2 —— 基线抖动测量：把「稳定 14/15」换成实测区间（2026-11-09，纯测量 / 零代码改动）

- **背景**：v1.33.1 出现 L 13/15 红灯，且取证到判定模型在 `temperature=0` 下同一输入 5 次出现 True/False/False/True/True。本轮只测量、不改判据（未改 `refuse_threshold=0.39` / `rerank_refuse_threshold=0.39`、未加投票、未改提示词、未改题集与数据集），`git diff -- src` 为空
- **四条基线 8 轮**：v2 正向 **67/67、67/67**（2 轮）；v2 负向 **22/22、22/22**（2 轮）；H **9/10、9/10、9/10**（3 轮）；L **14/15、14/15、13/15**（3 轮）→ H 区间 **9/10**、L 区间 **13–14/15（均值 13.67）**。v2 因单轮约 240 s（89 题）只跑 2 轮，两轮均满分无翻转，再增轮次不改变结论
- **翻转题（逐题比对，非只看总数）**：全 114 题**只有 1 道**翻转——L9「知识库切分后每个块保留的元数据字段名是什么？」`P/P/F`；v2 与 H 跨轮零翻转
- **判定稳定性（H+L 全 25 题 × 同一证据 5 次）**：**24 题 5/5 完全一致**；唯一边界题（True 比例 ∈ 0.2–0.8）是 **L9 = 0.60（T/T/F/T/F）**。L9 rerank 分 0.7461、距阈值 0.39 余量 **+0.3561**、三轮分差仅 **0.0011** → **抖动来自判定模型非确定性，不是分数贴边**；分数最贴边的 L13（余量 +0.0452）反而 5/5 稳定拒答，本轮**零例**「分数贴边→翻转」
- **两道确定性误判（不属抖动，决定绝对水平）**：L11「块大小 800→600 依据指标」0.9872 **5/5 判可答**；H3「简历写作规范文档一共有多少字？」基础 0.2137 被合议拦下、文档式改写后 0.4816–0.4891 **5/5 判可答**（改写路径与 eval 同口径补测）
- **结论**：**「稳定 14/15」不成立，L 对外报区间 13–14/15（3 轮实测，非统计置信区间）**；抖动只涉及 1/25 题、影响 ±1 题（6.7 pp），改判据/加投票修不掉 L11 与 H3，**不值得为它改判据**
- **产物**：`docs/审查-review/v1.33.2-baseline-variance/report.md`（含每轮逐题、每题 5 次判定明细）；本条目同时修正 README v1.33.0 条目中 L 14/15 的单次观测表述与交接文档 §66/§67

### v1.33.0 —— BM25 索引缓存：主索引 / 标题索引 / 术语表进程内复用（2026-11-08）

- **问题证据**：v1.32.0 诊断实测短问法每请求 `_build_bm25` 调用 2 次（主 2742 ms + 标题 2818 ms），旧标题缓存键 `(id(docs), len(docs))` 在 3 次同路径请求中**零命中**——`docs` 每请求新建 list，地址不可能复用；`id()` 还存在地址复用后**误命中旧语料**的串库风险
- **实现**：`src/retrieval/hybrid.py` 新增进程内缓存，覆盖 `bm25_main` / `bm25_title` / `glossary`；键 = `(kind, collection 名, 文档数, sorted(visible), top_k, 分词签名, blake2b-128 语料指纹)`，**不再使用 `id()`**；`BM25_CACHE_ENABLED`（默认 1，`0/false/off/no` 关闭）与 `BM25_CACHE_MAX_ENTRIES`（默认 6，最小 1，LRU）
- **失效（双保险）**：`build_index` / `add_documents` / `delete_by_source` / `reset_collection`（`src/document/indexer.py`）与 `update_chunk`（`src/api/docs.py`）主动 `invalidate_bm25_cache(reason)`；切库 / `@mention` 可见范围 / 跨进程写入靠**键天然变化**
- **TTFT 前后（真实 HTTP/SSE，N=12/组，预热 1，开/关交替，numpy linear，无错误无剔除）**：短问法 p50 **3794.6 vs 8131.8 ms（−4337.2）**、p95 **4616.5 vs 8813.9**；长问法 p50 **3660.6 vs 5249.1 ms（−1588.5）**、p95 **4195.3 vs 6762.4**；单次重建→命中：主 **2742.3→53.5 ms**、标题 **2818.1→54.9 ms**、术语表 **104.3→55.6 ms**（`same_obj=True`）
- **四条基线**：开启 / 关闭完全一致——正向 **67/67**、负向 **22/22**、H **9/10**、L **14/15**；未过题与已知一致（H「简历写作规范文档一共有多少字？」0.4891；L「块大小 800→600 依据指标」0.9871）。**口径修正（v1.33.2）**：此处的 L **14/15 是单次观测**，三轮复测为 **13–14/15**（14/14/13，均值 13.67），波动来自 L9 一道题的判定模型非确定性——**不构成稳定基线**，对外应报区间，详见 `docs/审查-review/v1.33.2-baseline-variance/report.md`
- **并发与内存**：锁只保护 `OrderedDict` 与统计，**构建在锁外**；LRU 上限 6；`tracemalloc` 主 **12.6 MB** + 标题 **17.0 MB**，服务器 RSS **525.0 vs 452.4 MB**（+72.6）；指纹 52–61 ms/次
- **新增测试**：`tests/test_bm25_cache.py` 6 条——冷启动命中、入库失效且可见、删除失效且不可见、切库/visible 不串库、开关输出等价、2 查询 + 1 入库并发交错；**6 passed**
- **全量回归**：pytest **498 passed / 29 skipped**（401.27 s）、前端 `npm run build` 退出码 0、E2E **29 passed**（81.53 s，临时服务已停）
- **未做（授权边界）**：`load_corpus` 复用、图实例复用、`embed_query` LRU、rerank 候选数调参；拒答阈值 0.39、判据口径、题集、数据集全程未改
- **文档同步**：功能规格 §21、LLD §13、测试用例 §56、交接 §66、README 版本历史、审查报告 `docs/审查-review/v1.33.0-bm25-cache/report.md`、TodoList；数据库设计不涉及（无表结构变更）

### v1.32.0 —— TTFT 优化三项验证：可答性判定跳过保留、重排候选与并行缓存撤回（2026-11-08）

- **保留（优化 1）**：高置信 B 类题跳过可答性判定——`≤40 字` + B 类问法 + 无 A/C 类事实槽 + `top1 rerank ≥ 0.80` + 主实体命中证据，插在 clarify 之后、`judge_answerability` 之前；`src/eval/metrics.py` 同口径镜像，保证基线能测到真实影响。判定判据、`0.39` 双阈值、题集、数据集**均未改**
- **TTFT 前后（交错 A/B，12 题 × 2 轮，每变体 n=22，不去异常值）**：skip p50/p95 **4353.9 / 4898.1 ms**，noskip **4449.2 / 5780.1 ms**（p50 −95.3、p95 −882.0）；判定调用 22 → 14（跳过 8 次），被跳过题预生成段 Δ −525 ms（均值）/ −742 ms（中位）
- **误判评估**：12 道基准题跳过 6/12；H 硬负例 **0/10**、L 硬负例 **0/15** 跳过（收紧 A 类槽位前 L 会误跳 4 题）；四条基线不变
- **撤回（优化 2）**：重排候选 32 → 16 实测 rerank 段仅省约 175 ms（远小于预估 400–500 ms），且正向 67/67 → **64/67**、L 14/15 → **13/15**，按纪律回退 `RERANK_CANDIDATE_FACTOR=2`
- **撤回（优化 3）**：探针显示 BM25 召回仅 4.5 ms、向量化 136 ms——并行 A/B retrieve 段 −34 ms（噪声级），查询向量缓存 TTFT p50 仅 −1.7 ms；两项代码已移除，只留注释记录实测依据
- **四条基线**：正向 **67/67**、负向 **22/22**、H **9/10**、L **14–15/15（区间，受 L9 判定抖动影响；当期单次观测 14/15）**（与 v1.31.1 一致）
- **全量回归**：pytest **492 passed / 29 skipped**（281.91 s）、前端 `npm run build` 通过（11.00 s）、E2E **29 passed**（60.71 s，临时服务已停）
- **文档同步**：功能规格 §20、LLD §12、测试用例 §55、交接 §65、数据库设计 §6.5、README 版本历史、审查报告 `docs/审查-review/v1.32.0-ttft/`、TodoList
- **未优化（已记录）**：每请求 `build_graph` → `build_hybrid_ctx` 约 1.19 s（`load_corpus` 143 ms + `_build_bm25` 1043 ms），计入生产 TTFT，不在本轮三项范围

### v1.31.1 —— 检索双通道补齐 + HNSW 索引回放 + 语料口径书面化（2026-11-08）

- **两条掉分修复（只动检索层）**：新增短问法（≤12 字）标题通道（`文件名 + 章节路径 + 正文` 重建 BM25，去疑问词查询）与术语对照通道（语料「英文（中文）」括注扩展译名）；`rrf_fuse` 支持 `*extra_channels`。正向 **65/67 → 67/67**：#33 正确块 top1（0.8189）、#47 正确块 top1（0.9720）
- **HNSW 报错根因定位与修复**：chromadb 1.5.9 Windows 持久化缺陷——`index_metadata.pickle` 的 `max_seq_id=None`、`id_to_seq_id` 为空（二进制齐全），新进程报 `Error creating hnsw segment reader`；非并发 / 非旧索引残留 / 非 embedder 时序。修复：三处 Chroma 构造传 `HNSW_METADATA`（`hnsw:space=cosine` + `sync_threshold/batch_size=1e8`），索引常驻 `embeddings_queue`，启动回放（2532 块约 1 s）；坏索引从 `chroma_db.bak_v1311_broken` 无损重建 2532 块
- **版本锁死**：`requirements.txt` 改 `chromadb==1.5.9` 并注明「升级前必须重跑重建 + 四条基线 + 新进程重开」
- **语料口径书面化**：124 sources / 2532 blocks（不凑 133），排除 5 个文档文件 + 9 个非文档后缀，路径级清单与重建步骤见数据库设计 §6 与 README「语料范围」
- **四条基线**：正向 **67/67**、负向 22/22、H 9/10、L **14–15/15（区间，受 L9 判定抖动影响；当期单次观测 14/15）**（后两项为既有未过题，未改判据/未换数据集/未缩题）
- **文档同步**：功能规格 §19、LLD §11、测试用例 §54、交接 §64、数据库设计 §6、README 语料范围、README 版本历史、TodoList
- **证据**：`docs/审查-review/v1.31.1-hnsw-replay/report.md`、`logs/_tmp_hnsw_*.log`、`logs/eval_{v2,h,l}_v1311_after.log`

### v1.31.0 —— 语料切换（方案 C）+ 索引路径相对化 + 全量重建（2026-11-08）

- **语料扩容**：知识库并入经验仓库，入库 **124 份**（原有 4 份 + 经验仓库 120 份）；三库重建 `kb_collection` **2532 块**、`kb_FAQ_hezk` 2 块、`kb_clarify_demo` 6 块
- **路径相对化**：`source` 统一为相对 `data/`（默认库）/ 项目根（演示库）的 posix 路径，容器与宿主机同逻辑路径，引用卡片不再出现 `/app/...` 或 `D:\...`
- **切分死循环修复**：`structured_splitter.py::_parse_blocks` 对孤立 `|` 行不前进，124 份毫秒级完成
- **基线**：正向 65/67（#33 / #47 掉分，v1.31.1 已修复）、负向 22/22、H 9/10、L 14/15
- **遗留**：语料「方案 C」口径为推断、宿主机 hnsw 报错未定位（均已在 v1.31.1 收口）

### v1.30.0 —— 登录态迁至 sessionStorage（同浏览器双标签可双身份在线）（2026-11-07）

- **问题**：v1.29.0 双端双开实测发现同配置双标签会话互斥——`zhiku_token`/`zhiku_user` 存 localStorage，且 axios 每个请求都从 localStorage 取 token，后登录者覆盖前者；管理员标签一刷新即被顶成员工（`/admin/docs` → `/`，管理 10 项 → 员工 7 项）
- **改动**：`stores/auth.ts`、`api/client.ts`、`router/index.ts`、`api/chat.ts`、`TraeOfficeView.vue`、`admin/SpaceDetailView.vue`、`admin/UsersView.vue`、`ModelsView.vue`、`AgentsView.vue` 统一改读写 `sessionStorage`；`auth.ts` 启动时幂等清理 localStorage 旧键；无效/过期 token 由 401 清登录态并跳 `/login`（不白屏）
- **实测（dev 5173 + 生产构建 8080/API 18000 两套）**：同配置双标签管理员刷新仍 `/admin/docs` + 管理 10 项 + 会话区 0，`/admin/users` 可访问；员工刷新仍 `/` + 员工 7 项；隔离上下文并发互不污染；越权双向逐条拦截；员工新会话答完入列且唯一高亮
- **回归**：pytest **488 passed / 1 failed / 29 skipped**（234.21s，失败项为实况天气断言「晴」当日返回「小雨」，环境依赖、与本次改动无关）、`npm run build` 成功、E2E **29 passed**（56.63s）
- **环境说明**：本机 Docker Desktop 服务无法启动（需管理员权限），8080/18000 用生产构建 + `/api` 反代复测，容器未起

### v1.29.0 —— 角色信息架构分离 + 侧栏会话刷新修复（2026-11-06）

- **会话列表不刷新（缺陷修复）**：根因是 `ChatView.vue` 的 `onFinal` 只派发了 `zhiku:sessions-updated`，**从未把后端返回的 `session_id` 写回 URL**；侧栏选中态是 `data-active = route.query.thread === s.id`，URL 无 `thread` 时新会话既不高亮也无法区分。另一处同源问题是 `MainLayout.vue` 的 `newChat()` 在已处于 `/` 时调 `router.push` 属重复导航，`watch(route.query.thread)` 不触发、`threadId`/消息不复位，下一次提问会续写旧会话，侧栏自然不新增。修复：`final` 后 `router.replace` 回写 `?thread=<id>`；空白页「新建会话」改广播 `zhiku:new-chat` 显式复位
- **管理员/员工信息架构分离**：员工导航、会话区、首登引导、下拉「会话列表」对 admin 全部不渲染；员工侧 8 条路由加 `meta.employee`，管理员直达 URL 一律重定向 `/admin/docs`；管理员登录落地 `/admin/docs`；命令面板按角色分流。员工端导航（7 项）、默认页 `/`、权限行为零变化
- **E2E 适配与新增**：原用 `e2e_admin` 跑聊天/知识库/智能体/产物/办公室等用例改用 `e2e_emp`；新增 `tests/e2e/test_frontend_roles.py` 11 条（管理员落地页、8 条员工路由拦截、员工导航与管理项互斥、新会话答完入列并选中）
- **回归**：pytest **489 passed / 29 skipped**（252.14s）、`npm run build` 成功、E2E **29 passed**（57.29s）
- **硬约束**：未改检索/判定/参数/判据，四条行为硬指标 67/67、22/22、9/10、13/15 不受影响
- **副作用（如实记录）**：只有管理员账号的人无法在 Web 端体验问答与知识库问答，需另建员工账号；本轮按要求不加后门

### v1.28.1 —— 用户视角延迟口径 + 消灭 1412ms 观测盲区（2026-11-06）

- **结论**：那 1412ms **不在首 token 之前，而在末 token 之后**——用户早已看到完整答案；拖尾中 1077.5ms（97.0%）是图内记忆抽取。上一轮误判为「未归段」，是因为记忆抽取的模型输出被当成答案 token 推给前端，末 token 被推迟到抽取结束（客户端 last_token 与 mem_end 仅差约 8ms）
- **口径改造**：`src/obs/timing.py` 新增 `marks`（first_token/last_token/graph_end/final/end 相对偏移）与 `phases`（audit/memory/citations/usage/title/suggest），`derived()` 输出 `ttft_ms / stream_ms / tail_ms / post_final_ms / stream_total_ms`；`total_ms` 保留并附 `total_note`：含图内拖尾（审计/记忆/引用组装），不含 final 之后的用量/标题/追问
- **token 通道修复**：`src/api/chat.py` 按 `langgraph_node` 白名单（`_ANSWER_NODES`）过滤 messages 通道，只有作答节点的增量可成为答案 token，用量也只取作答节点
- **记忆抽取延后**：`build_graph(defer_memory=True)` 时 `memory_node` 返回 `{}` 不写状态，抽取在 `final`/`meta`/`suggest` 之后执行；`final` 的 `citations/route/answer` 与延前逐字节一致
- **实测（kb，n=5）**：拖尾 p50 **1111.3 → 35.4ms（−96.8%）**，p95 1338.3 → 37.6；TTFT p50 2795.6ms、流式 p50 755.9ms（无系统性变化，说明砍掉的只是拖尾）
- **一致性**：同轮 `final.citations` vs 审计列逐字节一致 A 9/10、B 9/10（唯一差异 clarify 的 `[]` vs `NULL`，两轮相同，属既有语义）；route 10/10、refused 10/10
- **硬约束复核**：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15 —— 与 v1.28.0 完全一致
- **回归**：pytest **489 passed / 18 skipped**（202.22s）、前端 build 成功（1.13s）、E2E **18 passed**（42.82s）。证据见 `docs/审查-review/v1.28.1-user-timing/report.md`

### v1.28.0 —— 全链路分段计时 + 工程完备性（2026-11-06）

- **观测（先做）**：新增 `src/obs/timing.py`（contextvars + JSONL 落盘 + p50/p95/max 聚合），在 `rewrite / expand / retrieve / fuse / rerank / answerability / generate` 七处埋点；新增 `GET /api/timings`、`/api/timings/stats`、`/api/timings/{request_id}`（admin）。开关 `timing_enabled=false` 时全部为空操作
- **实测剖面**：评测口径（89 题、无生成）最大段 **rerank p50 745.77ms（54.1%）**；真实问答口径最大段 **generate p50 1618ms（34.6%）**；扩展触发后总耗时 1378→2763ms（+100.5%），其中扩展段 1778ms ≈ 959ms 上游改写 + 819ms 第二次检索。详见 `docs/审查-review/v1.28.0-timing/profile.md`
- **扩展延迟复测**：客户端实例复用 + `query_expand_max_tokens=128` 后，配对差值均值 **−11.0ms**（噪声内），p50 959.4→954.6ms——**压不动**，耗时由上游模型解码 + 第二次重排检索主导（`expand_latency.json`）
- **评测异步化**：新增 `src/api/eval_tasks.py`——`POST /api/eval-sets/{id}/run-async` 返回 task_id，`GET /api/eval-tasks[/{id}]` 轮询进度与结果；线程池 `eval_task_max_workers`（默认 2）+ TTL 清理。同步/异步三跑对照：`hit_rate=1.0 / refusal_accuracy=1.0 / total=89` 完全一致，逐题通过/拒答判定 89/89 一致（唯一 `kept` ±1 已用同路径 6 次重复实验证明为 rerank 边界抖动）
- **Docker 化**：新增根 `Dockerfile`（python:3.11-slim）、`frontend/Dockerfile`（node:20 → nginx:1.27）、`frontend/nginx.conf`（SPA 回退 + SSE 关闭 buffering + `/api` 反代）、`docker-compose.yml`（后端 18000、前端 8080、healthcheck、数据挂载）、`.dockerignore` ×2；**密钥只走运行时环境变量，镜像内无明文**
- **CI**：新增 `.github/workflows/ci.yml`（backend pytest + frontend build）与本地等价脚本 `scripts/ci.ps1`
- **启动期配置校验**：`src/config.py` 新增 `ConfigError` + `validate_config(cfg, require_keys)`；`api/app.py` lifespan 与 `src/main.py` 入口均先校验后启动（在线缺密钥 / 参数越界 → 启动即报错）
- **硬约束复核**：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15 —— 与 v1.27.0 完全一致；未改任何检索/判定参数

### v1.23.4 —— python_repl 代码执行工具（沙箱子进程，2026-11-06）

- **背景**：工具全景清点后用户追问「代码解释器/执行呢」——补齐 ChatGPT Advanced Data Analysis 类标配；拍板方案 A（本地沙箱子进程，AskUserQuestion 超时未响应按预置推荐实施，B/C 记录 LLD 备查）
- **实现**（`src/agent/tools.py`）：AST 静态闸（import 白名单 14 标准库 / 禁 open·eval·exec·compile·`__import__`·input / 禁 os·sys·subprocess·socket·urllib 等危险名）→ `subprocess.run([python, -I, -X, utf8, -c, code], timeout=5)`（`-I` 隔离模式；`-X utf8` 解决 Windows 子进程中文乱码——`-I` 会忽略 PYTHONIOENCODING，实测踩坑）；输出截断 4000 字符；无 print 的单表达式自动补 print（REPL 兜底）；超时/运行错误/无输出均友好提示
- **注册与路由**：TOOL_REGISTRY/CATALOG +1；意图正则含「写代码/运行代码/用 python/N次方/阶乘/斐波那契/素数」；由用户在智能体管理勾选装载（种子 v8 已发布不动）
- **测试**：新增 `tests/test_v1234_python_repl.py` 16 条（合法执行/字符串中文/白名单外 import/危险调用/危险名/运行错误/超时/截断/表达式兜底/注册/意图 6 命中 2 不误伤）；全量 pytest **483 passed**（227.53s）
- **安全口径**：白名单模块未知子属性（如 math.os）AST 层不可判定，由运行时 AttributeError 兜底，逃逸面实测不存在；文件/网络/进程三类能力全封


### v1.23.3 —— 工具完整性补齐（现有修复 + 三新工具，2026-11-06）

- **背景**：工具清点确认 `query_employee` 为静态 4 人演示表、计算器 MCP 未被默认智能体装载；对照主流 AI 产品标准工具集缺日期运算/汇率/单位换算三类，用户拍板四项全做
- **query_employee 真实化**：新表 `employee`（v1.23.3 建表 + 种子 4 人迁移）；工具改读库（含 mobile/email 字段），库异常/表空回退静态演示表（FR-026）；管理端 CRUD 留待后续拍板
- **计算器 MCP 启用**：种子 `seed_version=8`——数据分析师 `mcp_servers` 追加 `{"service_id": 3}`（SSE 计算器），只追加不清空
- **三新工具**：`date_calc`（today/diff/add/weekday，纯离线，支持 YYYY-MM-DD/YYYYMMDD/YYYY年M月D日）、`exchange_rate`（open.er-api.com 免密钥 160+ 币种，失败如实报错**不编数**）、`unit_convert`（长度/重量/面积/数据/温度五族离线换算，含 -40C=-40F 边界）
- **注册与路由**：`TOOL_REGISTRY`/`TOOL_CATALOG` 各 +3；意图正则含「N天后/还剩多少天」数字形态；`is_tool_intent` 仍按智能体勾选过滤
- **测试**：新增 `tests/test_v1233_tool_completion.py` 23 条（employee 读库/降级、日期四 op、汇率成功/未知币种/网络失败、五族换算、意图命中/不误伤、种子 v8 幂等）；全量 pytest **458 passed**（257.68s）
- **实跑**：李娜查库命中（分机 8032）；2026-11-06+100天=2027-02-14 星期日；100 USD=668.25 CNY；100 磅=45.36 公斤；详见 LLD §6.17


### v1.23.2 —— get_weather 全国地区支持（2026-11-06）

- **问题**：v1.23.1 城市表仅 7 键，「成都天气」「九龙坡区天气」答不支持；用户要求覆盖中国所有地区
- **取数验证**：Open-Meteo 地理编码地级市可用但**区县级大量缺失**（两江新区/垫江县/九龙坡区均无结果）且拼音同名误配率高（九龙坡→云南镇、腾冲→广东、香格里拉→河北社区）；Nominatim 连续超时；高德/百度需 API key → 选 **AreaCity ok_geo.csv（GitHub 公开数据）离线内置**：deep≤2 且坐标非 EMPTY 共 **3257 条** → `data/cn_geo.json` 289 KB（台港澳区县坐标 EMPTY 未收录，如实边界）
- **实现**（`src/agent/tools.py`）：`_load_geo_table`（懒加载 + 路径限定 `data_dir_abs` + 缺失/损坏降级 7 键）/ `_normalize_region_name`（剥后缀重试 + 补「市/县/区」变体）/ `_region_significance`（同名消歧：`_MAJOR_CITIES` 路径优先 + d=1 优先，「南山区」→深圳非鹤岗）/ `_resolve_region` 四层查找（精确名 → 全路径包含 → **组合拆分**「深圳南山区/重庆两江新区」（直辖市 d=0 也作 head）→ 前缀）；回答带**全路径**（「广东省深圳市南山区」）供用户辨别
- **降级链**：表未命中 → 示例引导；Open-Meteo 失败 → 演示表城市（按基名匹配「北京市北京市」→北京）回演示串，其余**如实「暂时不可用」不编数据**；离线 FR-038 不变（不发请求）
- **测试**：新增 `tests/test_v1232_weather_nationwide.py` 22 条；按全国口径更新 v1.23.1 与 test_agent_tools 断言 6 条；全量 pytest **421 passed**（221.19s）
- **实跑**：成都 17.5℃ 晴 / 重庆两江新区毛毛雨 18.4℃ / 乌鲁木齐 3.6℃ 阴 / 哈尔滨 -7.5℃ 多云 / 杭州西湖区 15.9℃ / 香港 27.4℃ 毛毛雨中；「台北」如实提示未收录；详见 LLD §6.16


### v1.23.1 —— 时效锚词分话题 + get_weather 真实数据源（2026-11-06）

- **问题取证**：qa_record id=365——「今天重庆两江新区天龙石路气怎么样」（笔误漏「天」）未命中天气工具正则 `(天气|气温|下雨)`，知识库未命中转全网后，v1.19.0 时效增强对含「今天」的问法**无条件追加「赛果 比分 战报」+ news 主题**，天气页非新闻 → 唯一召回为两江新区足球赛报道
- **修复 1（锚词分话题）**：新增 `_SCORE_TOPIC_RE` / `_is_score_topic`（赛事/联赛/比分/电竞…词表，纯函数）；`_expand_recency_query` 仅赛果话题追加锚词；`exclude_terms` 赛果话题全量 5 词、非赛果收窄 `[前瞻, 预测]`；`_inject_recency_hint` 仅赛果话题注入；`_RECENCY_QUERY_RE`（时效判定）不变——天气/新闻仍享受 news + days=2 + 12 条时效窗口
- **修复 2（真实天气）**：`get_weather` 升级 Open-Meteo 实况（免密钥，`_WEATHER_GEO` 7 键含重庆/重庆两江新区/两江新区，`_WMO_TEXT` 22 档中文映射）；降级链：离线（`cfg.offline`）不发请求直接演示表（FR-038）→ 网络异常/字段缺失 warning 留痕回落演示表（FR-026，输出与旧版逐字一致）
- **测试**：新增 `tests/test_v1231_weather_anchor.py` 15 条（锚词分话题 6 / get_weather 实况与降级 9）；更新 `tests/test_weknora_v119x_p1.py` 时效用例 1 条（新闻话题断言反转）；全量 pytest **383 passed**（193.56s）；`npm run build` 沿用 v1.23.0（本轮未改前端）
- **实跑**：在线「重庆两江新区今日天气：阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）」；未知城市引导文案含重庆；详见 LLD §6.15


### v1.23.0 —— 结构化切分重建（2026-11-06）
- **能力**：`structured_splitter` 按标题层级建 section（不跨标题合并）；表格整块转结构化文本（无竖线碎片）；列表/代码块整块保留；超长段才按语义边界细切
- **父子块**：子块检索 + 父块喂模型；`parent_content` 与 `expand_to_parent` 保证上下文完整，引用仍指向子块真实来源
- **重建**：`kb_collection` 28→45、`kb_FAQ_hezk` 2→2、`kb_clarify_demo` 4→6；`data/` 源文件未改，新增 `.kbignore` 保证默认库语料可复现
- **实测（89 题，同一模型）**：命中率 0.940299→**0.970149**；拒答 0.954545 持平；Top-1 0.985075 持平；MRR@10 0.992537 持平；覆盖率 0.875→**0.666667**（下降如实报）
- **关键题**：28 FAIL→PASS；62 PASS（0.50 下会 FAIL）；47 仍 FAIL；61 Top-1 已到正确节但分数 0.0824 仍 FAIL
- **配置**：新增 `structured_split_enabled` / `split_child_target_chars` / `split_child_max_chars` / `split_child_overlap_chars` / `split_min_child_chars` / `split_table_as_text` / `parent_expansion_enabled`；`rerank_refuse_threshold` 0.50→0.39
- **未动**：V-01 口径、v1.20.4 脏源过滤、v1.21.0 clarify 行为、v1.22.0 评测集接口口径
- **测试**：全量 `pytest` = **366 passed / 18 skipped**（273.90s）；`npm run build` 成功（11.18s）；E2E **18 passed**（53.62s）

### v1.22.0 —— FR-039 评测集管理界面化（2026-11-06）
- **能力**：管理端「工具箱」第三页签「评测集」，可新建/编辑/删除评测集、增删改题目、导入/导出 `data/eval_dataset.json` 同格式文件、触发评测并查看命中率/拒答正确率与逐题明细；员工端不可见、直连 403
- **接口**：8 个接口全部 `require_admin`（列表/详情/新建/编辑/删除/导入/导出/触发评测），触发评测复用 `eval.metrics.run_eval`，不另写评分；结果只返回当次、不落库
- **存储**：SQLite `eval_set` 表（`items_json` 整体存取）；表为空时把 `data/eval_dataset.json` 播种为「默认评测集（可编辑）」，删除后不自动重建
- **兼容**：`load_dataset` / `save_dataset` 签名与 JSON 格式不变，CLI `eval --dataset` 零回归（10/10 PASS）
- **配置**：`eval_set_max_items` / `eval_set_name_max_len` / `eval_question_max_len` / `eval_import_max_bytes` 进 `Config`
- **未动**：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤、v1.21.0 clarify 路由
- **测试**：新增 `tests/test_eval_sets.py` 20 条 + E2E 2 条；`pytest` = 344 passed / 16 skipped；`npm run build` 成功；E2E 18 passed（详见测试计划 §16）

### v1.21.0 —— FR-013 追问澄清（方案 B，2026-11-06）
- **能力**：多值冲突（主）+ 极窄缺参数白名单（标准/额度/上限/目标/比例/期限）命中时，**阻断当前轮只发一条模板反问**——不调模型、零 token、零引用；新增独立路由 `clarify`（不复用 `refuse`）
- **插入点**：`classify_node` 内、V-01 `is_internal_org_question` 判定**之后**；`@mention` 与附件分支显式豁免；指令型提问（整理成表格/翻译/总结等）不反问；赛事比分仍走 `web`
- **降级**：判定器异常 / 离线 / `clarify_mode="note"` → 不进 `clarify_node`，正常作答 + 末尾附注，且附注只在检出时出现
- **配置**：`clarify_enabled` / `clarify_mode` / `clarify_min_score_ratio` / `clarify_min_chunks` / `clarify_tier_ratio` / `clarify_slot_whitelist` / `clarify_llm_polish`（默认关）
- **演示库（构造样本·非真实业务数据）**：`tests/fixtures/clarify/` 两份样本 + `build_demo_kb.py` 构建/清理；库名「演示库-FR013澄清（构造样本）」，collection `kb_clarify_demo`，4 片段；默认库 `kb_collection` 28 片段与 `kb_FAQ_hezk` 2 片段未动
- **未动**：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤与「过滤前重编号」
- **测试**：新增 `tests/test_clarify.py` 15 条；`pytest tests -q` = 324 passed / 16 skipped；`npm run build` 成功；E2E 16 passed；真实链路与 API 级审计均验证通过（详见测试计划 §15）

### v1.20.4 —— 检索脏源过滤（2026-11-05）
- **根因（实测证据）**：D3 联网结果里 `https://www.fao.org/faostat/en` 是 Tavily 直接返回的错误页——`title="404 Error Page"`、`score=0.98557`（该批最高）、`content` 为 404 正文，**响应不带 HTTP 状态字段**；我方 `web_search` 原样编号拼进提示词、`web_node` 原样写入 `web_sources`、`guard/citation.py::web_citations` 只按正文 `[n]` 重排不校验 URL。该 URL 实测 HTTP **200**（302 后渲染 404），是软 404
- **过滤**：新增 `guard/web_sources.py`，在提示词组包**之前**过滤并**从 1 重编号**（`[n]` ↔ 提示词 ↔ `web_sources` ↔ 引用卡恒定对齐）。静态过滤默认开：非法 URL / 域名黑名单 / 错误页特征（标题或正文前 200 字，教程类标题不误杀）/ 去重；在线状态校验默认关（软 404 拦不住，且 403/超时会误杀正常站点），可配死码集合，403 与异常一律放行
- **全过滤决策**：`web_search` 返回哨兵 → `web_node` 输出「候选均为失效页/错误页，未找到可核对来源，不给出结论」且 `web_sources=[]`、`citations=[]`——**不保留死链做保底**
- **复测（新 thread_id）**：D3 来源 8→7（剔除 fao，`error_page`）、引用 3→2，2/2 URL 实测 200；D4 来源 8→8、引用 5 条（维基/RFI/VOA 本机超时属网络不可达、百科 403 反爬，按口径放行）；D1·D2 仍 `kb` 各 1 条，D5 仍 `refuse`
- **配置**：`web_source_filter_enabled` / `web_source_blocked_domains` / `web_url_check_enabled` / `web_url_check_timeout` / `web_url_check_workers` / `web_dead_status_codes`（黑名单与开关支持 `WEB_SOURCE_BLOCKED_DOMAINS` / `WEB_URL_CHECK_ENABLED`）
- **测试**：新增 `tests/test_web_source_filter.py` 18 条；本轮未改前端，`npm run build` 与 E2E 沿用 v1.20.3 结果（16/16）

### v1.20.3 —— 人工走查四条修复（2026-11-05）
- **V-01 主体错配**：新增 `guard/refuse.py::is_internal_org_question`（第一人称组织指代识别，单独「内部」不命中以防误伤公共知识）；知识库无依据时 `route=refuse`、不联网兜底，输出内部资料缺失文案。D5 由 `web` 未拒答 14.62s → `refuse` 3.92s
- **V-03 联网引用卡**：`guard/citation.py::web_citations` + `graph.export_citations` 统一 kb/web 引用出口（`kind` 区分来源，`no` 对应正文 `[n]`）；接口与审计落库共用；前端引用卡区分「网页/知识库」，网页可展开看标题并打开原链接。D3 0→3 条、D4 0→4 条
- **V-04 引用噪声**：根因是阈值只做路由、未过滤同批片段；新增 `citation_min_score_ratio`（默认 1.0，≤0 关闭）与 `prune_low_score`（至少保留最高分 1 条）。D2 引用 4→1
- **V-02 首帧空态**：知识库页新增请求态骨架与「—」统计，空态只在请求完成且为空时出现；导航选中态去掉 150ms 渐变。E2E `test_kb_overview_render` 恢复通过
- 未动：V-05 侧栏顿挫、V-06 3D 构图、V-07 标题颜色；FR-013 / FR-039 仍待后续
- 测试：新增 `tests/test_v1203_audit_fixes.py` 14 条；全量 pytest **291 passed / 16 skipped**；`npm run build` 通过；E2E **16 passed / 29.39s**

### v1.20.2 —— 乱码会话清洗脚本化 + 三条口径留痕（2026-11-04）
- 脚本：`python src/main.py cleanup-sessions [--apply]`（第七个 CLI 模式）；核心 `db.scan_garbled_sessions` / `db.cleanup_garbled_sessions` 复用 `get_conn` + `with conn:` 事务，库路径取 `cfg.db_path_abs` 不硬编码
- 匹配：SQL 先粗筛标题含半/全角问号，再用正则 `^[\s?？]+$` 全匹配——只命中「整体由问号/空白构成」的占位标题，「这是什么？？？」等正常问句与置顶前缀标题不动
- 处置：有问答记录 → 改「乱码输入测试（编码残留，原问题不可还原）」；无消息空壳 → 只列 `manual` + 提示人工确认，**不自动删**；`UPDATE session SET title=? WHERE id=? AND title=?` 精确更新，重复执行第二次报 0 条
- 口径留痕（已定，不再复议）：`list_docs` 每库 50 篇上限保持（超出显示「还有 N 篇未列出」，不做分页/搜索）；窄视口阈值保持 960px（1024px 平板横屏不收侧栏）；`uploads/` 不建（保持零引用）
- 测试：新增 `tests/test_session_cleanup.py` 4 条（dry-run 不写库 / apply 生效且幂等 / 空壳不删 / 非目标标题不受影响）；真实库 dry-run **0 条待处理**；全量 pytest **278 passed / 16 skipped**，本轮不涉前端未跑 build

### v1.20.1 —— 收尾项清理（2026-11-04）
- 数据：3 条标题为 `????` 的会话（owner=`boss` / user 14，各 1 条 `qa_record`，首条提问本身即乱码、无法还原）统一改标题「乱码输入测试（编码残留，原问题不可还原）」；按 id + 旧标题精确更新，仅动这 3 条
- 工具：新增 `list_docs`（按库分组列出收录文档 + 分块数；`visible` 权限过滤 + `kb_rows` 库范围过滤；空授权不回退全量防泄露），接入「知识库都收录了哪些文档？」推荐问题；`_TOOL_PATTERNS` / `select_tool_by_rule` / `TOOL_REGISTRY` / `TOOL_CATALOG` 同源；graph 按请求把注册表实例替换为受限实例；内置种子 `seed_version` 6→7 仅给「知识库问答」追加工具，不覆盖用户自选
- 依赖：`requirements.txt` 23 项由只写下界改为 `>=实测版本,<下一个大/小版本`；本地 23/23 满足 + `pip install --dry-run --no-deps -r` 解析通过，未改动现有环境
- 目录：全仓库与文档对 `uploads/` 均零引用（上传文件落 `data_dir`、附件用临时目录）——该待办作废，不新建目录
- 响应式：`<960px` 时侧栏由 CSS 强制 72px，但 Vue `collapsed` 未同步导致文字仍渲染被裁切；新增 `isNarrow` 监听 + `collapsed || isNarrow` 绑定，窄视口隐藏拖拽手柄与收起按钮并修正通知面板锚点
- 测试：新增 `tests/e2e/test_frontend_responsive.py` 2 条（900 宽 × 889/768 高：侧栏 72px / 文字隐藏 / 导航图标可点击 / 知识库·产物·智能体三页无横向溢出与卡片重叠）；更新 1 条源码级断言（类绑定新口径）；E2E **16/16 PASS**、全量 pytest **274 passed / 16 skipped**、`npm run build` 通过

### v1.20.0 —— 管理端 UI 可用性修复（2026-11-04）
- 侧栏（`MainLayout.vue`）：主导航 + 管理区导航收进 `.zk-nav-scroll`（自滚），`.zk-sess-area` 改 `flex:1 1 0` + `min-height:180px` 独立滚动，修复 50 条会话把会话区压到 56px、首条被裁切与右缘异常竖条；889/768/900 三高度 + 收起态 72px + 常规态 260px 均复验通过
- 知识库页（`KbOverviewView.vue`）：文档卡百分比改「切片占比 X%」（后端无索引进度字段，不做假进度）+ 进度条弱化；删除「100% 引用可溯源」硬编码指标；分块参数补「分块 600 / 重叠 100」标签与 tooltip；「上传文档」改为就地弹框（`el-upload` + `POST /api/docs`，默认库或选中库）；「新建知识库」降为次按钮
- 产物页（`ArtifactsView.vue`）：时间统一 `MM-DD HH:mm`（本地时区解析）；网格列宽下限 250→268px，1920 下由 6 列降 5 列，标题截断明显减少
- 工具箱页（`ToolboxView.vue`）：状态徽标 `flex-shrink:0`，技能标题完整可读
- 智能体页（`AgentsView.vue`）：白卡边界收敛到 `.agv-card-wrap`，操作按钮收进卡片底部操作区
- 办公室页（`TraeOfficeView.vue`）：`⚠ 注入故障` 改 `⚠ 模拟故障` 并降为次按钮
- 测试：新增 E2E `test_sidebar_session_area_scrollable_across_heights`；E2E **14/14 PASS**、全量 pytest **269 passed / 14 skipped**、`npm run build` 通过

### v1.19.0 —— Trae宝知识库办公室（项目内 3D 页）
- 新增 `frontend/src/views/TraeOfficeView.vue` + 路由 `/office` + 侧边栏「Trae办公室」入口
- 六宝小队围绕知识库业务：问答流水线可视化（派单→检索→生成→引用），机柜重标为 A1知识入库/A2向量检索/A3问答生成/B1会话管理/B2任务调度
- 真实数据联动：知识库实况卡实读 /api 计数；后端离线自动演示模式
- 工程：three + GLB 全部本地打包（574KB chunk / gzip 149KB），构建通过
