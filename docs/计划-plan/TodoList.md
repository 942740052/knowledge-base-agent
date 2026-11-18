# TodoList - 企业知识库 Agent

> 创建日期：2026-10-19
> 最后更新：2026-11-13（v1.42.1：**删除文档同步撤销发布授权**——`DELETE /api/docs/{source}`、CLI `build --remove`、`build --rebuild` 三路删文档入口先撤 `doc_visibility` 再删向量/文件，修复删除已发布文档残留孤儿授权行；pytest **531 passed / 29 skipped**）。前序 2026-11-12（v1.42.0：**评测双口径**——`src/eval/metrics.py` 新增 `EvalItem.source` / `_judge` 返回 `strict_hit`·`strict_passed` / `EvalReport.strict_hit_rate`·`strict_items` / `strict_hit_rate()`，`print_report` 输出 `[宽松判据 PASS/FAIL | 严格判据 PASS/FAIL/NA]` 两列，**宽松判据 `passed` 未改**；v2 题集无 `source` → 严格列全 NA；员工题集宽松判据 127/138、严格判据 126/138、负向 16/16；H 10/10、L 15/15；pytest **528 passed / 29 skipped**（`docs/审查-review/v1.42.0-metrics/pytest_all_dual_v142.log`）；**遗留**：HTTP 层 `/api/eval-sets/{id}/run` 与 `/api/eval-tasks/*` 顶层未透出 `strict_hit_rate`，仅 `details[]` 内含 strict 字段，按现状登记不改契约。前序 v1.41.0（2026-11-11）：**发布授权统一**——发布态收敛到唯一写入点 `src/document/visibility.py`（`should_publish` / `apply_visibility` / `is_published` / `publish_on_ingest` / `publish_sources`），四个入库入口统一走该层，策略清单为 `data/visibility-policy.json` 的 `unpublished` 列表（不入库，`doc_visibility` 无 `published` 列）；发布 / 撤回走 `POST|DELETE /api/spaces/{key}/docs/{source}/visibility`；前端文案改为知识库发布 / 企业共享库 / 草稿区，见交接 §78.8）。前序 2026-11-10（v1.40.0：**`app.db` 增长治理（F-05，冻结期例外 / 用户授权）**——诊断确认 38.4 KB/请求中约 96% 是 LangGraph 图执行态（`checkpoints` 70.7% + `writes` 25.9%，每轮 8 检查点 + 14 条 writes，`context` 在两类 BLOB 重复且历史整份叠加），`qa_record` 仅 2.4%（≈1.17 KB/请求）；**口径核对：38.4 KB 正确**（只算主文件，WAL +79 B/请求未混算）；修复＝每 thread 只留最新 2 个检查点（`DB_CHECKPOINT_KEEP=2`，SSE `finally` 裁剪、失败降级）＋可配置留存（`DB_RETENTION_DAYS`/`DB_RETENTION_MAX_ROWS` **默认 0 = 不删**，`memory` 只删 pending/rejected、`session` 不删）＋`PRAGMA optimize` 默认开、`VACUUM` 默认关（2.23 s、并发写阻塞 1.73 s、锁错误 0）＋`KB_DB_PATH` 测试隔离；真实 SSE 40 请求实测 **40,857.6 → 13,619.2 B/请求（−66.7%）**，keep=1 为 6,963.2（−83.0%），同代码 keep=0 对照 40,448.0；清理后窗口内可回放、`confirmed` 保留、`integrity_check=ok`；四条基线 89/89、10/10、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）** 逐题 diff 0，pytest 520 passed / 29 skipped（+6），build 0，E2E dist/dev 各 29 passed；**运维补做（2026-11-10）**：本机库开启 `auto_vacuum=INCREMENTAL`（值 2）+ 整库 `VACUUM`，文件 93,069,312 → 92,606,464 B（−0.50%，2.63 s），`freelist` 3→0、各表行数逐表一致、`integrity_check=ok`、冒烟（登录 + SSE 到 `final` + 历史回放）通过，当前 92,643,328 B；详见 `docs/审查-review/v1.40.0-appdb/report.md` 与交接文档 §78.7）。前序 2026-11-09（v1.37.0：**联网兜底总开关 `WEB_FALLBACK_ENABLED`**——`Config.web_fallback_enabled: bool = True`（默认 True 保持 v1.36.0 行为），接入 `classify_node` 的「hybrid 低分 → web」唯一分支，关闭后不转 web、不调用 `web_search`；关闭态按既有优先级落 V-01 拒答 / 检索恒空拒答 / clarify / 查询改写 / fallback，5 题真实 HTTP/SSE 实测 H3 `web→refuse`、C1/C2 `web→fallback`（零引用 + 「不来自企业知识库」声明）、P1 仍 `kb`、I1 两态均 V-01 `refuse`，无 500、无静默能答；默认态 5 题与 v1.36.0 route 逐题等价；四条基线**默认态/关闭态逐题 diff 0 变化**（67/67、22/22、10/10、15/15，评测 CLI 不消费 web 分支）；**关闭的代价**：H3 失去联网答案改判 `refuse`、公共常识/时效题失去网页引用；pytest 506 passed / 29 skipped、build 0、E2E dist/dev 各 29 passed，端口已释放；详见 `docs/审查-review/v1.37.0-web-fallback-switch/report.md`）。前序 v1.36.0：**联网兜底行为审计 + 历史回放来源标注修复**——结论「知识库不可答自动转联网属设计预期、不是缺陷」；默认在线 `agent_type=hybrid`，最高分 < 拒答阈值 0.39 → web（V-01 内部组织问题在转网之前拒答、`strict_kb` 拒答、离线不装载 `web_search`，且默认链路无配置项可关闭该兜底）；真实 HTTP/SSE 实测 8 题——通用常识 2 题 `web`、正向 3 题 `kb`、内部事实 `refuse`，H3 因权限不同分别为 `web`（admin）/ `answerability refuse`（emp）；前端实时有蓝色「联网检索」徽标 + 「网页」引用卡，与 `kb` 品牌绿「知识库依据」双重区分；修复历史回放拿不到 `route`、无引用一律标「知识库依据」的前端 bug（实测「闲聊」刷新后错标，仅改 `ChatView.vue`，`src` 零改动）；前端 build 退出码 0、E2E dist/dev 各 **29 passed**，四条基线按规则免跑（默认态口径沿用 v1.35.0：67/67、22/22、10/10、L 14–15/15）；详见 `docs/审查-review/v1.36.0-web-fallback-audit/report.md`）。前序 v1.35.0：**移除 Docker 部署形态**——删除根 `Dockerfile` / `docker-compose.yml` / `.dockerignore` 与 `frontend/Dockerfile` / `frontend/.dockerignore` / `frontend/nginx.conf` 共 6 个容器部署文件；新增 `scripts/start-local.ps1`（密钥检查 → 构建 dist → 起 uvicorn :8000 同源托管 dist 与 `/api`，`-Stop`/`-Logs`/`-Port`/`-SkipBuild`）；删净后冷启动实测首页 200、`/api/health` 200、真实登录 SSE 187 token + final（route=kb、2 引用）；`git diff -- src` 为空 → 四条基线按规则免跑、口径沿用 v1.34.1；CI 无 docker 步骤仍有效；详见 `docs/审查-review/v1.35.0-remove-docker/report.md`）。前序 v1.34.1：可答性窄规则改为**默认开启**——`Config.answerability_narrow_rules` `False→True`，`ANSWERABILITY_NARROW_RULES=0` 可完全回退（关闭态与 v1.33.2 逐字节等价）；默认生效三重证据（cfg=True / 真实服务日志 `判定提示词：1069 字符（narrow_rules=True）`、关闭 672 / L11 `refuse`、H3 `web`、正向未误拒）；默认态四条基线 67/67、22/22、10/10、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**，仅 H3/L11 FAIL→PASS；判定段 678.5 ms / 1177.6 token；pytest 500 passed / 29 skipped、build 0、E2E dist/dev 各 29 passed；详见 `docs/审查-review/v1.34.1-default-on/report.md`）。前序 v1.34.0：可答性判据窄规则实验——H3/L11 窄规则 + 开关 `ANSWERABILITY_NARROW_RULES`（默认关闭）；四条基线 开/关：67/67、22/22、9/10→10/10、14/15→**14–15/15（区间，受 L9 判定抖动影响）**，逐题仅 H3/L11 两处 FAIL→PASS；pytest 500 passed / 29 skipped、build 0、E2E dist/dev 各 29 passed；详见 `docs/审查-review/v1.34.0-answerability-narrow/report.md`）。前序 v1.31.0：语料切换方案 C + 索引元数据相对路径 + 全量重建 + 四条基线复核——入库 124 份（原有 4 + 经验仓库 120），`kb_collection` **2532 块** / `kb_FAQ_hezk` 2 块 / `kb_clarify_demo` 6 块；chunk `source` 统一相对路径，绝对路径残留 **0**，引用卡不再出现 `/app/...` 或 `D:\...`；修复结构化切分器孤立 `|` 行死循环（`_parse_blocks`），切分单测 19 项通过；H/L 固化为 `data/eval_dataset_h_v1.json` / `data/eval_dataset_l_v1.json`；天气用例改结构性断言；四条基线（未调参）正向 **65/67**、原负向 **22/22**、H **9/10**、L **14/15**，未过题号与原因见 `docs/审查-review/v1.31.0-corpus-switch/report.md` §5）
> 上一版：2026-11-06（v1.26.0：FR-048 知识库查询改写门禁——先做 A/B/C/D 四组对照实验（A 不改写 / B 单次改写 / C 多查询 RRF / D 关键词扩展），硬门槛「负向 22 零新增放行 + 正向零新增误伤」；D 负向 15/22 翻车（N72/N77/N78/N79/N81 越阈）淘汰，C 门槛同 B 但 p95 +293% 不采纳，最终落地 B+门禁：61 号 0.0843→0.8198、89 题正向 100%、负向 22/22、同义问法跨阈 4/10→8/10；`query_expand_enabled` 可完全回退，插入点在 V-01/clarify 之后、@mention 与附件豁免；pytest 458 passed、build 通过、E2E 18/18；功能规格/LLD/测试计划/用例/README/交接均已同步）
> 前次更新：2026-11-06（v1.25.0：61 号根因诊断 + 拒答判据去词表化三期验证——A 词表 10/22、B 通用覆盖 0/22、C 通用覆盖+兜底 0/22 且 14 条正向误伤；结论「词表不可替代、覆盖率不等于答案存在」，保留词表并写入能力边界；pytest 421 passed / 18 skipped）
> 更早更新：2026-11-06（v1.22.0：FR-039 评测集管理界面化——8 接口全部 `require_admin` / SQLite `eval_set` 表 + 默认集播种 / 前端工具箱第三页签「评测集」 / 新增 20 单测 + 2 E2E；`pytest` 344 passed / 16 skipped，`npm run build` 通过，E2E 18/18；需求规格、功能规格、接口设计、LLD、测试计划/用例、README、交接均已同步）
> 历史更新：2026-11-05（v1.20.4：检索脏源过滤 D-01——Tavily 直接返回 `fao.org` 的 `404 Error Page`（无 HTTP 状态字段），新增 `guard/web_sources.py` 在提示词组包前过滤并重编号；全被过滤时明确无来源、零引用；D3 来源 8→7 / 引用 3→2，D4 8→8 / 引用 5；新增 18 条单测；V-01 拒答口径 / `citation_min_score_ratio=1.0` / FR-013 / FR-039 / V-05·V-06·V-07 均未动。前序 v1.20.3：人工走查四条修复，291 passed / 16 skipped，E2E 16/16）
> 当前状态：第一阶段全部完成 ✅；第三阶段核心 + 检索质量升级完成 ✅；第四阶段功能开发全部完成 ✅（v0.8.0 前端第三轮精修完成，40/42 项已实现）；第七阶段（前端第三轮精修 v0.8.0）✅ 完成；**第八阶段（前后端分离演进 v1.1）✅ 三阶段全部落地**（API 化 + Vue 3 SPA + 收尾）；**第九阶段（前后端分离收尾）✅ v1.1.1 登录页改版 + v1.2 Streamlit 移除全部完成**（主入口唯一为 FastAPI :8000，pytest 86/86）；**第十阶段（v1.3 → v1.8.5 连续迭代）✅ 完成**（WeKnora 对齐七期：模型管理 / 智能体 / @知识库 / 附件 / 文件夹与切片 / 任务中心 / Wiki 图谱 / 企业级配置 / 行为差异化 / 配置联动 / 模型配置校验）；**v1.9 知识库空间文档管理 + 检索参数面板 ✅ 完成**（空间真实统计与文档域管理 + 请求级检索参数，pytest 134/134）；**v1.9.1 知识库未命中自动联网 + 回答来源徽标 ✅**（种子 3→4 快速问答/深度推理改 hybrid，pytest 135/135）；**v1.9.2 口语日期检索规范化 + 默认链路联网 ✅**（`normalize_web_query` + `agent=None` 非离线按 hybrid，pytest 136/136）；**v1.9.3 联网召回质量升级 ✅**（日期混写形态全覆盖 + Tavily `advanced/8` + 摘要优先 + 数据口径，pytest 137/137）；**v1.9.4 修复覆盖面专项验证 + 数据分析师真实取数 ✅**（20 例跨场景验证 v1.9.3 修复全面成立 + 新增 `get_doc_stats` 文档统计工具，pytest 144/144）；**v1.9.5 Text2SQL 只读查询 + 按类型拆分块数 ✅**（§21.6 两条遗留项实测确认「真实未实现」→ 新增 `query_db` 只读 SQL 工具（四层安全闸）+ `get_doc_stats` 双计数桶 + 有界多轮 ReAct + 种子 v6，pytest 157/157）；**v1.9.6 检索召回宽度修正 + 统计口径对齐 ✅**（全智能体×全路由回归发现两处真缺陷：固定 `RERANK_CANDIDATES=10` 截断正确块致答案缺章漏节 / `get_doc_stats` 只读 doc_meta 漏计 CLI 文档；`hybrid_candidate_k` 8→16 + 重排上限跟随候选 + 统计改以向量库为主表，pytest 158/158）；**v1.9.7 会话越权 + 归类校验修复 ✅**（其余模块回归发现：`GET /api/sessions/{id}/history` 未做归属校验，员工可按 thread_id 读他人问答；文档归类接受不存在的 folder_id 留悬空数据；两处已修并补 pytest 断言，同时写入用户提供的 TAVILY_API_KEY 实测 `route=web` 真实检索通过）；**v1.19.0–v1.19.4 累积迭代 ✅**（3D Trae 办公室 / 时效检索与 MCP 计算器 / MCP 服务独立连接 / 思考过程与用户权限 / 自定义技能注册，详见交接文档 §39）；**v1.19.5 用量细分口径 + 连接测试判定修复 ✅**（`save_message_usage` 双键名归一（`input_tokens/output_tokens` ↔ `prompt_tokens/completion_tokens`）+ total 缺失按和补齐；连接测试 token 预算改配置项（默认/下限 512，`MODEL_TEST_MAX_TOKENS` 可覆盖）+ 空正文一律 502 + 回显 `finish_reason`；新增 6 条回归，pytest 238/238；真实 id=6 / id=4 均 `ok=true`）；**v1.19.6 文档追补 + 临时脚本清理 ✅**（删除 `.patch10.py`/`.patch13.py`（全项目 0 引用的一次性补丁）；README/LLD §6/API §10/数据库 §3.5/测试计划 §7/测试用例 §29–§31/交接 §39 补齐 v1.14–v1.19.4；pytest 238/238）；**v1.19.7 v1.19.x P0 自动化覆盖补齐 ✅**（新增 `tests/test_weknora_v119x_p0.py` 13 条：管理员账号三端点越权/自锁/`cli_user` 保护/重置后凭据生效；技能注册表内置保护与自定义技能真实消费；MCP 计算器白名单防代码注入；缺口清单与 P1/P2 降级理由见测试计划 §8；pytest 251/251）；**v1.19.8 v1.19.x P1 自动化覆盖补齐 ✅**（新增 `tests/test_weknora_v119x_p1.py` 18 条，全离线：v1.18.4 侧栏收起态源码级断言（类绑定/72px/toggle 保留/标签隐藏/拖拽持久化）；v1.19.0/1 时效检索（`topic=news`、`days=2`、`max_results=12`、`exclude_terms`、扩词与提示注入、两条降级）；v1.19.2 MCP 逐服务独立连接（一服务挂不影响健康服务与主链路）；v1.19.4 SSE `stage.detail` 命中/未命中与可选字段契约；`web_sources` 结构及审计 citations 一致；改写提示词话题切换静态断言；六项 P1 无降级，P2 浏览器 E2E 留待下一轮；pytest 269/269）；**v1.19.9 v1.19.x P2 浏览器 E2E 补齐 ✅**（新增 `tests/e2e/`（Playwright Python 1.64.0 + pytest，真实 Chromium 无头）13 条：设计令牌（主色/圆角/侧栏宽/卡片色）+ 登录页渲染与登录注册互切 / 管理员登录与欢迎态 / 知识库概览 / 智能体页 6 卡与 3 过滤 / Onboarding 四步与跳过持久化 / 侧栏按钮收起 260→72 与复原 / 侧栏拖拽收起与右拖展开（含 `zhiku_sidebar_w=200` 持久化）/ 3D 办公室路由与 HUD + 角色卡 / 机柜简介卡（`__traeOffice` 世界坐标投影 + 多偏移真实点击）/ 工具箱双页签与员工端重定向 / 员工端 1.5s 网络监听零 `/api/kbs` / 会话草稿 `sessionStorage.zhiku_drafts.__new__` 存取 / 产物 7 页签与类型过滤；`E2E_BASE_URL` 门控（未设置整目录 skip），E2E 单跑 **13/13 PASS**（37.44s），全量 pytest **269 passed / 13 skipped**，零业务代码改动；四组无降级；详见测试计划 §10 / 测试用例 §34 / 交接 §42 / 经验仓库「浏览器 E2E 分层与真实类名枚举模板」）；**v1.20.0 管理端 UI 可用性修复 ✅**（11 条已核实问题，范围不外扩：侧栏导航与会话区拆分层滚动（`.zk-nav-scroll` + `.zk-sess-area` `flex:1 1 0` / `min-height:180px`，889/768/900 三高度 + 收起态 72px + 常规态 260px 复验）/ 文档卡百分比改「切片占比」并弱化进度条（后端无索引进度字段，不做假进度）/ 删除「100% 引用可溯源」硬编码假指标 / 产物时间统一 `MM-DD HH:mm` + 网格列宽下限 268px / 技能卡徽标 `flex-shrink:0` / 知识库分块参数补「分块 600 / 重叠 100」标签与 tooltip / 上传文档就地弹框（`el-upload` + `POST /api/docs`）/ 智能体操作收进卡片底部 / 「新建知识库」降次按钮 / 「注入故障」改「模拟故障」降次按钮；新增 E2E `test_sidebar_session_area_scrollable_across_heights`，E2E **14/14 PASS**、全量 pytest **269 passed / 14 skipped**、`npm run build` 通过；详见测试计划 §11 / 测试用例 §35 / LLD §6.8 / 交接 §43）；**v1.20.1 收尾项清理 ✅**（5 条不需产品决策的收尾：3 条 `????` 会话查实 owner=boss、各 1 条消息、原问题不可还原 → 精确改标题不删；推荐问题「知识库都收录了哪些文档？」新增 `list_docs`（真实列举 + `visible` 权限 + `kb_rows` 库范围，种子 v7）；`requirements.txt` 23 项改 `>=x,<y`；`uploads/` 全仓零引用待办作废；`<960px` 侧栏自动 72px + 三页无横向溢出/重叠，E2E 新增 2 条；E2E **16/16 PASS**、pytest **274 passed / 16 skipped**；详见测试计划 §12 / 测试用例 §36 / LLD §6.9 / 交接 §44）；**v1.20.2 乱码会话清洗脚本化 ✅**（v1.20.1 的一次性 `????` 标题处置固化为第七个 CLI 模式 `python src/main.py cleanup-sessions [--apply]`：默认 dry-run 打印 id / owner / 旧标题 / 消息数 / 拟改标题，`--apply` 才写；核心 `db.scan_garbled_sessions` / `db.cleanup_garbled_sessions` 复用 `get_conn` + `with conn:` 事务、路径取 `cfg.db_path_abs`；SQL 粗筛 + 正则 `^[\s?？]+$` 全匹配，正常问句/置顶/NULL 不动；有消息改「乱码输入测试（编码残留，原问题不可还原）」，空壳只列 `manual` 不删；`WHERE id=? AND title=?` 精确更新且重复执行 0 条；新增 `tests/test_session_cleanup.py` 4 条；三条已定口径写入文档不再复议：`list_docs` 每库 50 篇上限保持、窄视口 960px 保持、`uploads/` 不建；真实库 dry-run **0 条**；详见交接 §45）；**v1.20.3 人工走查四条修复 ✅**（V-01 主体错配：新增第一人称组织指代识别，知识库无依据直接拒答、不联网兜底；V-03 联网引用：`export_citations` 统一知识库/网页出口，`kind` 区分来源、`no` 对应正文 `[n]`，前端引用卡可展开核对；V-04 引用噪声：根因为阈值只做路由未过滤片段，改为「阈值×`citation_min_score_ratio`」并至少保留最高分 1 条；V-02 首帧空态：知识库页请求态骨架 + 导航选中态瞬时到位；新增 `tests/test_v1203_audit_fixes.py` 14 条；真实链路 D5 拒答 3.92s / D2 引用 4→1 / D3 0→3 / D4 0→4；pytest 291 passed / 16 skipped，E2E 16/16，build 通过；V-05/V-06 按约定不动，详见交接 §46）；**v1.20.4 检索脏源过滤 ✅**（D-01：Tavily 把 `fao.org` 的 `404 Error Page` 当正常结果返回（`title` 即错误页、`score=0.98557`、响应无 HTTP 状态字段），而 `web_search` / `web_sources` / `web_citations` 全链路无可用性校验 → 新增 `guard/web_sources.py`（错误页特征〔教程标题不误杀〕+ 可配域名黑名单 + 可选状态码校验〔403/超时放行〕+ 去重），在提示词组包**前**过滤并从 1 重编号，编号链恒定一致；全被过滤时 `WEB_NO_SOURCE_ANSWER` 说明无来源、零引用，不保留死链保底；6 项配置（黑名单/开关支持 env）；新增 `tests/test_web_source_filter.py` 18 条；D3 来源 8→7（`error_page`）/ 引用 3→2（2/2 实测 200），D4 8→8 / 引用 5，D1·D2 仍 `kb`，D5 仍 `refuse`；详见测试计划 §14 / LLD §6.11 / 交接 §48）

---

## 冻结期候选（功能冻结，v1.39.1 起）

> 规矩见交接文档 §77 / README §八：**只允许修崩溃、用户可见错误结果、基线掉分**三类；其余（性能再优化、体验打磨、新功能、新开关、新指标）一律登记在本清单，**不实施**。
> 理由：单次改动需重跑四条基线 + 全量 pytest + E2E，成本 30–40 分钟；四条基线自 v1.34.1 起稳定未抖，边际收益已低于风险。

| 编号 | 候选事项 | 来源 | 登记日期 | 状态 |
| --- | --- | --- | --- | --- |
| F-01 | 库降级对用户可见化（提示条 / 徽标）——需动 FR-026 与前端文案 | v1.39.1 已知边界 1 | 2026-11-10 | 冻结中 |
| F-02 | P2 SSE 流 final 后偶发不关闭（1/1012）——服务端 `finally` 关流 | v1.39.0 P2 | 2026-11-10 | 冻结中 |
| F-03 | 缓存命中率可观测（BM25 `_CACHE_STATS` 暴露 HTTP 端点 / 日志） | v1.39.0 §2.3 | 2026-11-10 | 冻结中 |
| F-04 | ≥2 小时浸泡复测以定性内存泄漏 | v1.39.1 已知边界 2 | 2026-11-10 | 冻结中 |
| F-05 | `app.db` 增长治理（≈38.4 KB/请求，留存/归档策略） | v1.39.0 P3 | 2026-11-10 | **已实施 v1.40.0（冻结期例外，用户授权）**：检查点裁剪 + 可配置留存 + `VACUUM` 脚本，40,857.6 → 13,619.2 B/请求；**两条遗留未解决项**：① 默认 `DB_RETENTION_DAYS=0` 仍无限增长（约 13 MB/天 @1000 次/天，上云前必须设 90）；② 检查点裁剪对 ≥10 轮长对话的影响未验证（功能规格 **L-03**，残留风险）。详见 `docs/审查-review/v1.40.0-appdb/report.md` §9 |
| F-06 | 为 `src/main.py eval` 增加 `--collections` / `--visible-role`，使 CLI 可直接复跑员工口径（当前须用 `scripts/run_emp_baseline.py`） | v1.42.0 员工基线口径诊断 | 2026-11-12 | 冻结中（只登记不实现） |
| F-07 | 管理端优化回归验证清单 4 项 UI 浏览器实测：①模型弹层滚动时「添加模型」按钮固定可见（≤42vh）②管理端仅显 `is_default` / 员工端公共+私有口径 ③错误/警示/成功语义色与 `--zhiku-state-*` 令牌一致（含仪表盘状态点）④`npm run build` 无新增告警 | 管理端优化方案.md §六（v1.46.0 落地遗留验证） | 2026-11-18 | **已完成**（2026-11-19 浏览器实测全过：①弹层 36.9vh、列表滚到底按钮位置不变；②管理端仅 1 条「DeepSeek 对话·默认·公共」且页面明示「用户自建模型不在管理端列表展示」；③`.pg-status-dot`/`.pg-legend-dot`/`.pg-log-level`/`.zk-bell-badge` 全部 `var(--zhiku-state-*)` 引用、渲染色与令牌一致；④v1.50.2 体检通过。备注：`.pg-legend-dot.is-indexing` 为硬编码紫色 rgb(139,92,246)，属「索引中」进度态不在错误/警示/成功语义三元组内，不改） |


## 第一阶段：选题与框架搭建（10.19 – 10.26）✅ 已全部完成

- [x] 步骤一：确定论文题目——「基于大语言模型的企业知识库智能问答系统设计与实现」
- [x] 步骤二：搭建项目目录骨架 + Git 仓库（Gitee 独立维护）
- [x] 步骤三：撰写三层提纲初稿（七章三层）
- [x] 步骤四：撰写设计文档（9 份说明书 + 功能清单，文档驱动开发链完整）
- [x] 步骤五：撰写长期计划 + 毕设周期 + 开题报告
- [x] 步骤六：提交选题确认（学校系统，2026-10-19 通过）

## 第三阶段：核心功能实现（提前完成，v0.3.0 + v0.4.0）✅

- [x] 高优先级 16 项功能（FR-001~005 / 009~012 / 018~020 / 022~023 / 034 / 038）
- [x] 检索质量升级提前冲刺：FR-016 混合检索 / FR-017 Cross-Encoder 重排 / FR-041 幻觉对比实验
- [x] 系统架构说明书扩版（运行时/安全/非功能映射，v0.4.1）
- [ ] 论文初稿（**等学校模板，用户后续提供后再启动**；素材已备齐：调优留痕 / 分隔带对比 / 幻觉实验）

## 第四阶段：剩余功能开发（进行中 🔄）

> 按 LLD 既有设计实现，文档驱动；前端开工前必须先确认 UI 方案

- [x] FR-006/007/008 文档管理三件套（增量更新 / 删除 / 列表）（v0.4.3：pytest 16/16 + CLI 实跑验证）
- [x] FR-021 溯源审计落库 + FR-014 会话历史 + FR-015 查询改写（指代消解）（v0.4.4：pytest 22/22 + CLI 实跑验证；audit_node 公共汇聚 + sessions 模式 + rewrite_node）
- [x] FR-024/025/026 工具调用 + MCP 集成 + 完整降级链路（v0.4.5：pytest 42/42 + 在线 deepseek 真实工具选择 + MCP stdio 离线全链路 + 8 处降级逐一验证；mcp_demo_server.py + tools_node + stream_answer_safe）
- [x] FR-027/028/029 认证 + RBAC + 文档可见性（v0.4.6：pytest 66/66 + 离线全矩阵验证；auth.py + user 模式 + --user 登录态注入 + 检索三通道过滤）
- [x] FR-035/036/037 配置管理 / 知识库空间 / 日志管理（v0.4.7 收口：pytest 76/76；--collection 参数 + 优先级 CLI>JSON>默认值 + logger 补挂修复路由日志不落文件缺口）
- [x] **【卡点已解除】前端 UI 方案——以 Trae 风格（智能绿 + 深色画布 + 等宽字体）出高保真 Demo，用户拍板定稿**（前端 UI 方案-demo-trae.html 归档）
- [x] FR-030/031/032/033 Web 前端四页（v0.5.0：登录注册 / 问答流式+引用跳转 / 文档管理 / 会话列表续聊；Streamlit + st.navigation 角色路由 + Trae 主题，pytest 85/85 + 浏览器实跑验证）
- [x] **v0.5.2 双端拆分**：管理端四节补齐（文档管理 / 用户与权限 / 知识库空间 / 运行日志）+ 活动栏（问答 ⇄ 管理端）+ 深浅双主题 + 三栏外壳（rail | side | main）；pytest 105/85（新增 20 项）+ Playwright 逐页浏览器验证

## 第五阶段：前端企业级改版（v0.6.0，2026-10-22）✅ 已完成

> 定位：从「按高保真 Demo 还原的原型级界面」升级为「规范的企业级产品体验」——**统一全产品设计语言 + 修复权限安全缺陷 + 补齐核心交互能力**。
> 口径变更：**默认改浅色主题**（深色降为可切换备选）；**删除活动栏**，两端共用统一侧边栏；**注册页移除角色自选**。

### 5.1 已完成 ✅

- [x] **统一设计系统**（新建 `src/web/design.py`）——设计令牌（字体 16/14/12px 三级体系、间距 24/16/40px、圆角 8/12/20px、语义色）+ 组件 CSS（卡片 / 胶囊 / 标签 / 列表 / 按钮 / 表单 / Tabs / 侧边栏 / 气泡 / 空状态 / 统计卡 / 表格 / 终端 / 上传区）+ 通用 HTML 片段（`file_type_meta` / `file_icon` / `pill` / `tag` / `alert` / `stat_card` / `file_permission_tag` / `esc` / `inject_design`）
- [x] **统一侧边栏**（新建 `src/web/nav.py`）——`NAV_ITEMS`（六项，两组：问答区 / 管理区）+ `ADMIN_KEYS` + `sidebar` + `_nav_link`（`st.page_link` 真实跳转，未注册页兜底禁用按钮）+ `_session_list`（搜索 + 时间分组 + 续聊 + 置顶/重命名/删除）
- [x] **删除活动栏**——`src/web/rail.py` 已删；`shell.py` 由三栏改为「原生 sidebar + 主区」两栏；`bootstrap.sidebar` / `admin_sidebar` 改为委托 `nav.sidebar`
- [x] **浅色默认主题**——`theme.DEFAULT_THEME` 改 `"light"`；浅色底色 `#F5F7FA` / 白卡片 `#FFFFFF` / 主色 `#00A16F`；深色保留为可切换备选；登录页与主界面同源
- [x] **【安全】注册页提权漏洞修复**——移除 `st.selectbox("角色", ...)`，新注册用户一律 `employee`，角色分配收归管理端「用户与权限」页
- [x] **登录注册页卡片化**——v0.7.0 改为**左右分栏**（左侧 40% 品牌价值区：渐变底 + 知识图谱插画 + slogan「企业知识智能问答系统」+ 三条能力点；右侧 60% 垂直居中放卡片）：卡片 360px 宽 / 32px 内边距 / 8px 圆角 / 一级阴影；输入框 42px 撑满、focus = 主色边框 + 20% 外发光；顶部错误提示条；「记住我」与「忘记密码」左右分布；**注册页实时密码强度提示**（弱/中/强三档进度条）+ **确认密码实时校验提示**；**提交加载态**（旋转图标 +「登录中...」+ 按钮禁用，所有失败分支清标记）；**无角色自选**（RBAC 收归管理端，铁律 §1.8）
- [x] **问答页布局重构**——顶部状态栏（知识库 + 检索模式 + 模型胶囊）→ 气泡左问右答对话区（带时间 + 角色标识）→ 底部居中输入区（`st.chat_input` 原生底部固定 + Enter/Shift+Enter）；空状态欢迎语 + 4 条推荐问题；生成中「停止生成」可中断；「清空对话」（**80% 宽度 / 5 行上限 / 引用 2~3 条截断 / 引用展开原文暂缓，见 §5.2**）
- [x] **引用来源 + 反馈 + 导出**——每条 AI 回答底部引用来源卡（文件名 + 片段摘要）；`st.feedback` 👍/👎；导出 Markdown（**当前导出范围为当前会话全部问答**）；`Ctrl+N` 新建 / `Ctrl+F` 搜索（**Ctrl+N 走 query_params，非真正全局 hook**）
- [x] **会话管理**——`db.rename_session` / `delete_session`（级联删问答记录）/ `set_session_pinned`（📌 前缀标记）/ `is_pinned` / `strip_pin`；`list_sessions` 排序改置顶优先；`bootstrap.session_group_label`（今天/昨天/更早）；侧栏搜索框 + hover 操作
- [x] **会话列表页面板化**——`pages/sessions.py` 面板化列表 + 时间分组 + 续聊 + 历史明细
- [x] **管理端 v0.6.0 改版**——文档页：文件类型图标 / 授权文字标签 / 块数悬浮提示 / 上传时间列（倒序）/ 上传进度整合到上传区 / 首列复选框批量选中 + 批量操作栏 / 筛选器 / 顶部数据概览卡；权限页：RBAC 三级结构（用户列表 / 角色列表 / 权限分配，角色变更走页面侧 `db.get_conn` 直连 UPDATE，**db.py 零改动**，并禁止把当前登录用户自己降级防自锁）；日志页：**沿用终端样式 + 级别过滤 chip**（ALL / INFO / WARN），改用 design 的 `.pill` / `.term` 样式
- [x] **测试**——新建 `tests/test_web_v060.py`（22 条）；`tests/test_web.py` +2 条 / `tests/test_web_admin.py` +1 条；全量 **pytest 139/139 全绿**（全离线，不依赖网络与外部 API）
- [x] **文档全联动**——LLD §1.10.2（Lead 改）/ 测试用例 §1.10 + §12 / 功能规格 §5 + FR 行改写 / 接口说明书 §6 / README / AGENTS / TodoList / 本文 / demo 归档注释

### 5.2 未做 / 暂缓 ⏸️（明确记录，不写成已实现）

| 项 | 状态 | 原因 | 当前实现 / 后续建议 |
|---|---|---|---|
| 上传文件的**精确百分比进度** | **暂缓** | Streamlit 的 `st.file_uploader` **无逐文件进度回调**——只能做**阶段状态**，**不伪造百分比**（伪造进度是产品上的欺骗） | 已实现**阶段状态机**（上传中 → 向量化中 → 完成 / 失败）+ 每文件独立行 + 失败原因 + 重试按钮，**不显示百分比数字**。若要真实百分比，需绕开 Streamlit 上传组件（自建端点 + 前端 XHR 进度事件），成本高 |
| **检索平均耗时** | **暂缓** | 当前**无埋点数据**来源——检索链路没有耗时采集点 | 概览卡该项显示「**—**」并标注「**暂无埋点**」；总文档数 / 总向量块数走 `list_sources`，今日问答次数走 `qa_record` 查询。后续在 `retrieval.hybrid_retrieve` / `agent.graph` 的 kb_node 加耗时打点后接入真实值 |
| 日志页的**时间区间筛选** | **暂缓** | 日志行时间戳是纯文本，未实现区间解析 | v0.7.0 已做**级别**筛选（`st.tabs` 的 ALL / INFO / WARN / ERROR，标签页样式）+ 关键词搜索 + 分页；时间区间仍待做 |
| 日志页的**成功 / 失败筛选** | **暂缓** | 日志格式「时间 \| 级别 \| 模块 \| 消息」**无「成功 / 失败」字段** | 同上；级别用彩色小标签（INFO 蓝 / WARN 橙 / ERROR 红）提供等价的可读性区分 |
| 真正的**全局键盘监听** | **部分实现** | Streamlit **无全局键盘 API** | `Ctrl+N` 现走「页面级 JS 监听器 → `query_params` 通知服务端」（Streamlit 唯一的前端→服务端通道）；`Ctrl+F` 直接聚焦侧栏搜索框。真正的全局 hook 需要自建前端或 Streamlit 组件包 |
| 「忘记密码」**真实找回流程** | **暂缓（仅占位）** | 需要邮箱/短信等外部服务，与「全离线可测」的项目约束冲突 | 本期只留文案位；如需实现，需引入邮件服务并新增配置项与降级策略 |
| 上传**拖拽**（拖文件到页面） | **暂缓** | `st.file_uploader` 本身即支持拖拽投放，但无法自定义拖入时的文件预览列表 | 样式已在 `design.py` 的 `.upload-zone` / `[data-testid="stFileUploaderDropzone"]` 做美化；后续如需「拖入即显示待传列表」，需自建组件 |
| 登录页**品牌 Logo 放大 20%** | **暂缓** | `.pixel-pal` 为 5×7 像素点阵（5px/格），未做整体放大 | `design.py` 的 `.login-brand` 已备好品牌区样式；放大 20% 需给 `.pixel-pal` 加 `transform: scale(1.2)` |
| 登录页 Tab **底部绿色下划线** | **暂缓** | `design.py` **显式隐藏**了 Streamlit 自带的 `tab-highlight` / `tab-border` | 当前选中态靠**绿字 + 加粗**表达；若要底部绿线，需自绘伪元素（`::after` + 渐变/边框） |
| 登录表单**输入框标红** | ✅ **已实现** | — | v0.7.0 登录页给容器加了 `.input-error` class（`design.py` 已有该规则），输入框标红 + 红色小字提示（`.field-error`）同时生效 |
| 登录/注册**提交加载态** | ✅ **已实现** | — | v0.7.0 已实现：点击后本轮显示旋转图标（`.spinner`）+「登录中...」/「注册中...」+ 按钮禁用；**所有失败分支都会清掉提交标记**，不会卡在永久 disabled 态 |
| 「忘记密码」占位入口 | ✅ **已实现**（仅占位） | 真实找回流程仍暂缓（需邮件服务） | v0.7.0 登录页已有「忘记密码？」文案位（与「记住我」左右分布），`title` 提示「暂未开放」；**点击无跳转**（纯文案） |
| 引用来源**「2~3 条」上限** | ✅ **已实现** | — | v0.7.0 `_msg_html` 引用卡片循环已加 `[:3]`，超出部分折叠为「另有 N 条引用」 |
| 引用卡片**点击展开原文** | ⚠️ **部分实现** | 消息气泡是自绘 HTML，无法直接嵌原生 widget | v0.7.0 已用**纯 HTML `<details>`** 实现可折叠（默认收起，展开显示来源/片段/「查看原文 ›」入口）；「查看原文」经 `query_params` 跳转到管理端文档管理页并定位来源 |
| 输入区**宽度占内容区 80%** / **最高 5 行** | **部分实现** | `st.chat_input` 实际是**固定 760px 居中**，且**未设 5 行上限** | Streamlit 原生输入框不支持百分比宽度与行数上限；如需精确控制，需自绘 textarea + 按钮（但会失去 Enter/Shift+Enter 原生语义） |

## 第六阶段：前端精修（v0.7.0，2026-10-22）✅ 已完成

> 定位：**前端第二轮精修**——规格核心「**统一设计语言 + 重建布局框架 + 逐页精修**」。v0.6.0 建立了「有设计系统」这件事（`design.py` 令牌 + `nav.py` 统一导航 + 浅色默认主题），本轮把**令牌真正统一**、**重建全局布局框架**、**逐页按新规格重做**。
> 口径变更：主色**深浅两主题相同**（`#10B981` 翡翠绿）；圆角改三级（8/6/4px）；阴影改三级；字号改四级；新增 48px 全局顶部栏；侧边栏收窄 240px；内容区按页限宽。

### 6.1 已完成 ✅

- [x] **P0 设计令牌统一**——色彩 / 圆角 / 阴影 / 字体字号 / 动效全部收敛到一处：主色 `#10B981`（**深浅两主题共用**，登录页与内页绿色无色差）、hover `#059669`、禁用 `#6EE7B7`；新灰阶五色（`#F8FAFC` / `#F1F5F9` / `#CBD5E1` / `#64748B` / `#1E293B`，**弃纯黑纯白**）；功能色 WARN 橙 `#F59E0B` / ERROR 红 `#EF4444` / INFO 绿 `#10B981`（**严格只用于状态提示**）；圆角三级（卡片 8 / 组件 6 / 标签 4px）；阴影三级（`--shadow-1/2/3`）；字体栈 `Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`；字号四级（16/14/14/12px + 行高 24/22/20/18）；动效 150–200ms ease-out
- [x] **结构令牌统一登记**——`theme.py` 新增 `_STRUCT` 表（圆角 / 阴影 / 字体 / `--topbar-h:48px` / `--sidebar-w:240px`）+ `_VAR_MAP` 扩展；`palette_css()` 改为**同时渲染颜色令牌与结构令牌**
- [x] **P0 全局布局框架重构**——新增 **48px 全局顶部栏**（左 Logo + 产品名「知库」→ 中全局搜索 → 右空间切换 / 主题切换 / 用户头像菜单；**用户信息从侧边栏底部迁至顶部栏**）；侧边栏收窄至 **240px**（选中态改「**左侧 2px 绿条 + 浅绿背景**」）；内容区**流体布局 + 最大宽度限制**（问答 **900px** / 管理 **1200px**，左右边距 24px）；侧边栏**可一键收起**（内容区自动变宽）
- [x] **P1 登录 / 注册页**——**左右分栏**：左 40% 品牌价值区（渐变底 `#0F172A`→`#134E4A`→`#065F46` + 知识图谱 SVG 插画 + slogan「企业知识智能问答系统」+ 三条能力点），右 60% 垂直居中放 **360px / 32px 内边距**登录卡片；输入框 focus = 主色边框 + 20% 透明度主色外发光；「记住我」与「忘记密码」左右分布；**注册页实时密码强度提示**（弱/中/强三档进度条）+ **确认密码实时校验提示**
- [x] **P1 问答主界面**——顶部状态栏改「**面包屑**（知识库名 / 问答）+ 右侧**浅底深字标签**（向量检索 / 离线模式 / 全库可见 / 模型名）」，去掉描边绿；欢迎页加**空状态插画** + 引导文案 + 快捷提问改**白色小卡片**（hover 上浮）；**引用来源改可折叠 `<details>` 灰卡** + 「查看原文 ›」；**每条消息 hover 显示操作按钮**（复制 / 👍 / 👎 / 重新生成）；输入框 **44px 高**、提示文字**移到右下角 12px 灰色**、左侧附件图标
- [x] **P1 文档管理页**——标准拖拽上传框（虚线 + hover 浅绿 + 灰色小字格式说明）；4 张统计卡数字**加粗放大**；文档列表改**标准表格**（表头与数据行**同权重 `st.columns`**，天然对齐），列定义「文件名 | 类型 | 向量块数 | 授权范围 | 上传时间 | 操作」
- [x] **P1 用户与权限页**——三模块**白色卡片物理分区**（各带标题栏）；角色**彩色标签**（admin 绿 / employee 蓝）
- [x] **P1 知识库空间页 / 运行日志页**——空间卡网格 + **选中态绿边框**；「新建空间」加号卡；日志级别筛选**标签页样式**（选中底部绿条）；**等宽字体**；「时间 | 级别 | 内容」**多列对齐**
- [x] **P2 操作反馈**——**新增 `src/web/feedback.py`**：Toast（**右上角浮层**，四种状态）+ **危险操作二次确认**（`st.dialog`，确认钮用危险色）；`shell.open_layout` 统一挂载（每页自动具备）
- [x] **P2 交互四态 + 空状态 + 角色差异化**——默认 / hover / active / 禁用四态覆盖；键盘 **`:focus-visible` 2px 主色描边**焦点态；employee 自动隐藏管理区、admin 侧边栏可折叠；空状态 = 插画 + 引导文案 + 操作按钮（**杜绝空白页**）
- [x] **P3 质感打磨**——微动效 150–200ms ease-out（侧边栏收起/展开、卡片 hover 上浮、按钮点击缩放）；**品牌色统一**（深浅两主题共用翡翠绿）；**暗黑模式适配**（深色令牌 `#0F172A` 底 / `#1E293B` 面板）
- [x] **测试**——新建 `tests/test_web_v070.py`（**18 条**：设计令牌 v2 6 + `design` 新增 API 4 + `feedback` 模块 2 + 布局框架 3 + 登录页 v0.7.0 3）；`tests/test_web_v060.py` **+1 条**（结构令牌登记）；全量 **pytest 158/158 全绿**（全离线，不依赖网络与外部 API）
- [x] **文档全联动**——LLD §1.10.3（**仅新增一节**）/ 测试用例 §1.11 + §13 / 功能规格 §6 + §5 旧口径修订 / 接口说明书 §7 / README / AGENTS / TodoList / 交接文档 §11

### 6.2 未做 / 暂缓 ⏸️（明确记录，不写成已实现）

| 项 | 状态 | 原因 | 当前实现 / 后续建议 |
|---|---|---|---|
| 顶部栏「**全局搜索**」 | **暂缓** | 未接真实搜索能力——需跨会话 / 文档 / 用户的统一检索后端 | `div.tb-search` **纯装饰**（`⌕` + 占位文案「搜索会话、文档、用户…」），**无任何交互**。后续如需实现，可先做「仅搜会话标题」（侧栏已有搜索逻辑可复用） |
| 顶部栏「**通知**」入口 | **暂缓** | 无通知中心数据源 | 顶栏**未渲染通知入口**（结构位预留）。后续如需实现，可先接「未读消息数」这类已有数据 |
| 消息 hover 的「**复制**」按钮 | **暂缓** | 消息区是**自绘 HTML**，HTML 按钮**无法触发 Streamlit rerun**（与 👍/👎 必须用原生 widget 同理） | `.msg-actions` 容器与 4 个按钮**已渲染**（`data-copy` / `data-like` / `data-dislike` / `data-regen`），**均无实际逻辑**；**👍/👎 仍走原生 `st.feedback`**（真实可交互） |
| 消息 hover 的「**重新生成**」按钮 | **暂缓** | 需要**保留上一轮问题与检索上下文**并重走一遍编排图 | **未实现**——`messages` 结构只存 `role` / `content` / `citations` / `route` / `score` / `ts`，**未保留上一轮提问与检索片段**。后续需扩 `messages` 结构 + 补一条「重跑上一问」的编排入口 |
| 输入框「**附件 / 图片上传**」 | **暂缓** | `st.chat_input` **不支持附件**（无上传参数），需自建输入组件 | `::before` 伪元素画了 📎 图标，但 **`pointer-events: none`，无任何上传逻辑** |
| 权限树的「**树形结构**」 | ✅ **已实现** | Streamlit **无真正的树控件**（`st.tree` 不存在），用 `st.expander` 折叠近似 | 按 `Path(source).parent.name` 分组，无目录归「根目录」组，组名字典序；**「全选 / 反选」+ 组级「全选本组 / 取消本组」已真写库**（`doc_visibility` + `clear_graph_cache()` 重建 BM25 语料） |
| **完整 ARIA 标注与屏幕阅读器适配** | **暂缓** | Streamlit 原生组件的 ARIA 由框架负责，自绘 HTML 部分需逐个补标注 | 键盘 **Tab 焦点态已做**（`:focus-visible` 2px 主色描边），**其余未做** |
| 管理端四页的 **Toast / 二次确认接入** | ✅ **已实现** | v0.7.0 四页全部接入 | `web/feedback.py` 与 `shell.open_layout` 挂载**已就绪**；**文档管理页**（删除单份 / 批量删除）、**用户与权限页**（改角色）均走 `request_confirm` + `consume_confirm` 二次确认，结果走 Toast；载荷另存页面自己的 session key（`_delete_target` / `_role_req`） |
| 文档列表操作列的「**下载 / 权限设置**」 | ✅ **已实现** | — | `pages/admin/docs.py` 已实现三个图标钮（**下载**读源文件 / **删除**走二次确认 / **权限设置**就地翻转 employee 可见性），**hover 才显示** |
| 统计卡「**左侧图标**」 / 上传区「**图标**」 | ✅ **已实现** | — | `stat_card(..., icon=...)` 已启用（文档页 📄/🧩/💬/⚡，空间页 📁/📄/🧩/🎯）；上传区已渲染 `⬆`（`.uz-icon`）+ 虚线框 + hover 浅绿 + 居中 |
| 空间卡「**左上角对勾**」 | ✅ **已实现** | — | `.sp-check` 定位已在 design.py 统一为**左上角**；`pages/admin/spaces.py` 已渲染；另有「新建空间」**加号卡**（`.gp-plus`，虚线描边） |
| 角色「**改彩色标签替代表格内下拉框**」 | ✅ **已实现** | — | 表格内**只显示彩色标签**（admin 绿 / employee 蓝），**下拉框已移除**；切换入口为行尾「改角色」→ `st.popover` → `st.radio` → 「确认修改」→ **再弹二次确认框** → 写库；**防自降级**：当前登录用户自己那行 popover `disabled=True` |
| 日志「**关键词搜索 + 高亮 + 分页**（每页 50 行）」 | ✅ **已实现** | — | 搜索框过滤 + `<mark>` 高亮命中片段；每页 50 行 + 上一页/下一页 + 页码（**每个级别 tab 各自独立页码**）；级别筛选改 `st.tabs`（选中态底部绿条） |
| 管理端四页的**空状态插画** | ✅ **已实现** | — | 文档页（无文档）、空间页、日志页（无日志 / 无匹配）均用 `design.empty_art`；权限矩阵无文档时用 `st.info`（内容本身即提示） |
| 日志级别筛选的**胶囊 chip → 标签页** | ✅ **已实现** | 规格 §二 5：改 `st.tabs(["ALL","INFO","WARN","ERROR"])`，选中态底部绿条 | ⚠️ 真实日志级别名是 **`WARN`**（`logging` 的 `levelname`），**不是 `WARNING`**——按 `WARNING` 过滤会导致 ALL 档全空（v0.7.0 实测） |
| **`--dur` / `--ease` CSS 变量登记** | ✅ **已补登** | v0.7.0 实测坑：初版 `theme._STRUCT` 只登记了圆角 / 阴影 / 字体 / 尺寸，**漏了动效两项** | `design.py` 大量引用 `var(--dur)` / `var(--ease)`，变量未定义会导致**整条 `transition` 声明失效**、过渡动画不生效。现已补登（`_STRUCT` **11 项** / `_VAR_MAP` **29 项**），并由 `tests/test_web_v070.py::test_motion_tokens_registered` 守护 |
| **页面局部 CSS 提升到 design.py 通用规则** | ✅ **已收口** | 避免「每页都抄一遍」 | 三处提升：`.sp-check` 定位（左上角）/ `.stExpander` 浅色摘要条 / `[class*="st-key-mod_"]` **卡片容器原语**（白底 + 8px 圆角 + 一级阴影 + 标题栏）——解决「HTML 标签包不住 widget → `.card` 类用不上」的通用问题 |

## 第七阶段：前端第三轮精修（v0.8.0，2026-10-22）✅ 已完成

> 定位：**前端第三轮精修**——规格核心（用户诉求原文「**后台管理系统全页面优化方案**」）：**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化布局 + 文字可读性**。v0.6.0 建立了「有设计系统」，v0.7.0 把**令牌真正统一**并**重建全局布局框架**，本轮把**各页面的组件形态统一**、**信息层级理清**、**文字可读性治理**。
> 口径变更：登录页由「左右分栏 + Tab 切换」改为「**45:55 分栏 + 单卡片 3D 翻转**」；新增 **JWT 无状态登录态**模块 `src/web/auth_jwt.py`。

### 7.1 已完成 ✅

- [x] **登录页单卡片 3D 翻转**——一张卡、正反两面（正面登录 / 背面注册），**取消 Tab 切换入口**；**45:55 分栏**（左 45% 品牌价值区 + 右 55% 垂直+水平双居中）；**上下 ≥80px 安全边距**（解决「注册表单更长时底部角色说明 / 用户协议被视口遮挡」）；沿 **Y 轴 180°** 翻转（外层 `perspective: 1200px` + `backface-visibility: hidden` 防透显，时长 **0.6s**、缓动 `cubic-bezier(0.4, 0, 0.2, 1)`）；**卡片尺寸统一**（内边距上下 40px / 左右 36px + `--shadow-2` 柔和投影）；朝向由 **server 端 class**（`.st-key-flip_card_front/_back`）驱动
- [x] **登录页组件风格统一**——输入框**浅灰细边框 + 聚焦品牌绿外发光**；密码「眼睛」按钮改**内嵌透明样式**（原为黑块）；**自定义复选框**（品牌绿填充 + 白勾）；辅助文案统一**次级灰**；协议文字**品牌色 + 下划线**
- [x] **问答主界面信息层级分层**——顶部区域**分层**（第一行面包屑 + 状态标签 / 第二行新建·清空次按钮）；空态引导区**放大插画 + 加粗加大主文案**，4 个引导问题改**浅灰圆角卡 2×2 居中、hover 变浅绿底**；输入框**加高至 48px**；快捷键提示 12px 辅助灰
- [x] **侧边会话区状态化**——搜索框**加放大镜图标**；会话条目加**选中态**（左侧 3px 绿边 + 浅绿背景）与 **hover 态**（浅灰背景）
- [x] **文档管理页精修**——上传区**加大内边距 + 图标放大配浅绿底色块 + 主文案加粗**、格式与入库说明**分两行次级灰**、Upload 升级为**全局主按钮**；统计卡 4 张**统一白卡 + 左侧图标四色系浅底色块 + 数字加粗放大**；表格**表头浅灰底 + 加粗**、**行 hover 浅灰背景**、**MD/TXT/DOCX 统一为不同底色的圆角标签**、**操作列改绿色文字按钮**（删除为危险红）；底部统计 12px 辅助灰
- [x] **用户与权限页精修**——三模块**独立白卡分区 + 去掉数字序号**；用户名列**加宽**；角色标签 admin 绿 / employee 蓝；「改角色」统一为**全局次按钮**；**管理员角色卡默认选中**（绿边框 + 浅绿背景）；**权限树层级缩进**（父节点 `st.expander` 带展开/折叠箭头 + 文件夹图标，子节点**左缩进 26px + 导引竖线 + 横向连接短线**）
- [x] **知识库空间页精修**——当前空间卡 = **绿边框 + 浅绿底色 + 右上角「当前」绿色角标**（`.sp-flag`，与左上对勾并存）；普通卡白卡 + 浅阴影、**hover 上浮 + 边框变绿**；新建空间卡**尺寸与实体卡完全一致**；统计卡与文档页规范一致；**留白平衡**
- [x] **运行日志页精修**——级别筛选改**胶囊式分段控件**（ALL 选中实心绿底白字 / INFO 蓝 / WARN 橙 / ERROR 红，未选中浅灰底）；**一个胶囊壳 + 若干药丸项**；日志列表**行高 + 行底分隔线**、三列对齐（时间等宽 + 级别彩色小标签 + 内容等宽）、**ERROR 行浅红底**；右上角文件信息 12px 辅助灰；分页**当前页绿底白字高亮**
- [x] **设计系统 v3 新增能力**（`src/web/design.py`）——**分段控件**（`.seg` / `.seg-item` / `.seg-item.on` + `.seg-green/.blue/.orange/.red`，**server 端 class 驱动**）；**分段控件外壳**（`.st-key-segbar`）；**绿色文字按钮**（`.act-link` / `.act-link.danger` + 原生 `st.button` 操作列覆写）；**四级文字体系**（`.t-l1` ~ `.t-l4`）；**可点击文字**（`.t-link`）；**文件类型标签**（`.ftag` + `.ftag-md/.txt/.pdf/.docx/.doc/.web/.other` + API `design.file_tag(ext)`）；**统计卡色系**（`.sc-tone-green/.blue/.orange/.red/.gray` + API `stat_card(..., tone=)`）；**空间卡角标**（`.sp-flag`）；**危险红按钮通用态**（`[class*="_danger"]`）；**输入框外壳浅色化**（`[data-testid="stTextInputRootElement"]`）；**自定义复选框**（`[data-testid="stCheckbox"]`）；**会话条目状态**（`.st-key-sessitem_cur` / `:hover`）；**表头样式**（`.tbl-th`）；**3D 翻转卡**（`.st-key-flip_card_*` / `.st-key-flip_*`）；**引导卡网格**（`.suggest-grid` / `.suggest-item`）
- [x] **文字可读性治理**——确立**四级文字体系 + 对应色阶**；**承载信息的辅助文案统一收敛到次级灰 `--text2`**（`.pg-aux` / `.stat-card .sc-label` / `.stat-card .sc-hint` / `.upload-zone .uz-sub` / `.sc-foot` / `.login-compliance` / `.cell-aux`）——**不再用过浅的第三级灰**；由 `tests/test_web_v080.py::test_aux_text_not_too_light` 回归守护
- [x] **JWT 无状态登录态**（**新增模块 `src/web/auth_jwt.py`**，依赖 `pyjwt`）——`create_token(user, secret=None)` 签发 HS256 令牌（**24h 过期**）/ `verify_token(token, secret=None)` 校验（过期·篡改·错密钥**统一返回 `None`**）/ `_secret(secret=None)`（显式传参 > 环境变量 `JWT_SECRET` > 开发默认值）；`bootstrap.current_user()` 改为**双路径**（**JWT 优先** + **无令牌时回退**读 `session_state["user"]`）
- [x] **历史遗留 `<script>` 死代码清理**——浏览器实测发现 v0.6.0/v0.7.0 期间写的 3 处 `<script>` **从来没执行过**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）：**「查看原文」→ ✅ 改真实 `<a href="?src=...">`**（原生导航，服务端 `_handle_cite_jump()` 照常读取 → 真能点了）；**侧栏折叠 → ✅ 改服务端输出 `<style>`**（240px → 1px，真生效了）；**快捷键 → ⏸️ 明确暂缓**（Streamlit 无键盘 API，不可能实现，改空实现 + 标注，待 v1.1 SPA 提供）
- [x] **测试**——新建 `tests/test_web_v080.py`（**23 条**：设计系统 v3 6 + 文字可读性 2 + 登录页 3D 翻转 5 + **历史遗留 `<script>` 死代码回归 2** + 问答页 4 + 布局与框架 4）；`tests/test_web.py` **+4 条**（JWT 签发·过期·篡改·错密钥）；全量 **pytest 187/187 全绿**（全离线，不依赖网络与外部 API）
- [x] **文档全联动**——LLD **§1.10.5**（**仅新增一节**，§1.10 / §1.10.2 未动，只更新 §1.10.3.6 落地状态表）/ 测试用例 **§1.12 + §14** / 功能规格 **§7** + 旧口径修订 / 接口说明书 **§9** / README / AGENTS / TodoList / 交接文档 §12

### 7.2 未做 / 暂缓 ⏸️（明确记录，不写成已实现）

| 项 | 状态 | 原因 | 当前实现 / 后续建议 |
|---|---|---|---|
| 顶部栏「**全局搜索**」 | **暂缓** | 未接真实搜索能力——需跨会话 / 文档 / 用户的统一检索后端 | `div.tb-search` **纯装饰**（`⌕` + 占位文案），**无任何交互**。后续可先做「仅搜会话标题」（侧栏已有搜索逻辑可复用） |
| 顶部栏「**通知**」入口 | **暂缓** | 无通知中心数据源 | 顶栏**未渲染通知入口**（结构位预留）。后续可先接「未读消息数」这类已有数据 |
| 消息 hover 的「**复制 / 重新生成**」按钮 | **暂缓** | 消息区是**自绘 HTML**，HTML 按钮无法触发 Streamlit rerun；且 `<script>` 不执行（v0.8.0 实测） | `.msg-actions` 与 4 个按钮**已渲染**（`data-copy` / `data-like` / `data-dislike` / `data-regen`），**均无实际逻辑**；**👍/👎 仍走原生 `st.feedback`**（真实可交互）。后续需扩 `messages` 结构 + 补「重跑上一问」的编排入口 |
| 输入框「**附件 / 图片上传**」 | **暂缓** | `st.chat_input` **不支持附件**（无 `accept` / 上传参数），需自建输入组件 | `::before` 伪元素画了 📎 图标，但 **`pointer-events: none`，无任何上传逻辑** |
| 权限树的「**真正树控件**」 | **暂缓** | Streamlit **无真正的树控件**（`st.tree` 不存在） | 本轮用 `st.expander` **折叠近似**——**层级视觉已做足**（父节点展开/折叠箭头 + 文件夹图标 + 计数徽标；子节点左缩进 26px + 导引竖线 + 横向连接短线），但**控件语义仍是 expander** |
| **完整 ARIA 标注与屏幕阅读器适配** | **暂缓** | Streamlit 原生组件的 ARIA 由框架负责，自绘 HTML 部分需逐个补标注 | 本轮只做了 `:focus-visible` **键盘焦点态**（2px 主色描边），**完整 ARIA 未做** |
| 翻转后「**自动聚焦首个输入框**」 | **暂缓（用呼吸光晕替代，但真正的自动聚焦未实现）** | Streamlit 的 `st.text_input` **没有 `autofocus` 参数**（1.66 的 protobuf `TextInput` 也没这个字段），且 `<script>` 不执行 → **真正的自动聚焦不可实现** | **折中**：翻转后给**当前朝向的第一个输入框**加一圈**呼吸光晕**（`design.py` 的 `@keyframes flip-hint`，`animation: flip-hint 1.8s ease-in-out 0.35s 2`）作「请在此输入」的**视觉引导**——**聚焦态仍需用户点击获得** |
| **快捷键 Ctrl+N / Ctrl+F** | **暂缓（明确标注）** | Streamlit **无全局键盘监听 API**，且 `<script>` 不执行 → **不可能实现**（原实现是**死代码**，快捷键从来按不响） | 已改为**空实现 + 明确标注暂缓**（`_shortcuts()` 只作占位说明），**待 v1.1 前后端分离后由前端 SPA 统一提供** |
| 3D 翻转在「**极低宽度**」下的降级 | **暂缓** | 本轮窄屏只做了「隐藏品牌区」 | `@media (max-width: 900px)` **只隐藏左侧品牌区**，**翻转动画仍在**——小屏上可能出现两面叠放不理想 |
| 统计卡**显式 `tone` 色系** | **部分实现** | API 与五套色系类**已就绪**，但页面调用**未显式传参** | 当前走 `.sc-icon:nth-of-type(n)` **顺序兜底**配色（绿→蓝→橙→灰）——**色系不随语义固定**（如「错误数」不会自动变红）。后续按语义补传 `tone` |
| 上传**精确百分比进度** | **暂缓** | `st.file_uploader` **无逐文件进度回调**，只能做**阶段状态** | 只呈现**阶段状态机**（上传中 / 向量化中 / 完成 / 失败），每文件独立行 + 失败原因 + **重试按钮**，**不伪造百分比数字** |
| **检索平均耗时** | **暂缓** | 当前**无埋点数据**来源 | 概览卡该项显示「**—**」并标注「**暂无埋点**」；总文档数 / 总向量块数走 `list_sources`，今日问答次数走 `qa_record` 查询 |
| 「**查看原文**」跳转 | ✅ **已修** | 原实现靠页面级 JS 监听 `.cite-go` 点击 → **死代码**（从来点不动） | 已改为**真实 `<a href="?src=...">` 链接**（浏览器原生导航），服务端 `_handle_cite_jump()` 照常读取 → **现在真的能点了** |
| **侧边栏折叠** | ✅ **已修** | 原实现靠 JS 写 `data-collapsed` 属性 → **死代码**（侧栏从未真正收起） | 已改为**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px，折叠真的生效了** |

---

## 第八阶段：前后端分离演进（v1.1，2026-10-22）✅ 三阶段全部落地

> 依据《前后端分离演进方案-architecture-evolution.md》。**用户已拍板推进**；业务内核（agent/retrieval/qa/document/auth/db）原样复用，仅表示层演进为「FastAPI 网关 + Vue 3 SPA」。JWT 承载从 `session_state` 演进为 `Authorization: Bearer` 头（双形态共用 `auth_jwt`，令牌互认）。

- [x] **框架文档入框**：架构说明书 v1.1（双端架构图 / 模块表加 api·frontend / §3.5 双形态认证链路 / §3.6 API 链路 / §4.1 部署形态 / §5 JWT 头承载 / §6 可扩展性已实现）+ HLD §1.11~1.12（api / frontend 模块）+ LLD §1.10.4（`src/api/` 签名表 + `frontend/` 结构）+ 接口说明书 §8（REST + SSE 协议 + 鉴权错误约定）+ README（技术栈 / 目录 / 运行方式）+ 交接文档 §6 路线
- [x] **阶段 1：后端 API 化**——`src/api/` FastAPI 网关：`app.py`（create_app / get_current_user / require_admin）+ `auth.py`（login/register 签发 JWT）+ `chat.py`（SSE 流式，复用 `stream_answer` 双通道）+ `docs.py` + `admin.py`；Streamlit 双轨并存，令牌互认；httpx TestClient 离线用例（**pytest 197/197 全绿**，新增 `tests/test_api.py` 10 条）
- [x] **阶段 2：前端 SPA 化（Vue 3 定稿）**——`frontend/` Vue 3 + Vite + TypeScript + Element Plus + Pinia + vue-router + axios：登录/注册（JWT 签发，双形态令牌互认）、问答（**SSE 流式** `ReadableStream` 解析 token/final + 引用卡 :target）、会话列表、管理端四页（文档上传删除/用户/空间/日志）；axios 拦截器统一 Bearer 头 + 401 跳登录；路由守卫（未登录→/login、admin 页 employee 拦截）；Vite 代理 /api→8000；`npm run build` 产出 dist；Playwright 浏览器全链路验证（注册→SSE 问答→会话→admin 四页→文档上传 3 行入库→登出）
- [x] **阶段 3：收尾切换**——CORS（dev 同源经 Vite 代理 /api→8000，生产静态托管无需 CORS，`allow_origins` 保留可收紧项）+ **静态托管**（FastAPI `app.mount("/", StaticFiles(frontend/dist))`，实测 `:8000/` 返回 SPA）+ **前后端联调验证**（Playwright：SPA 登录→SSE 流式问答+引用卡→会话列表全链路打通）；Streamlit 保留 SSR 兼容形态（双轨并存，JWT 令牌互认）

## 第九阶段：前后端分离收尾（v1.1.1 → v1.2，2026-10-22）✅ Streamlit 移除完成

> 口径变更（**用户拍板**）：「之前的 Streamlit 端不要了，项目得前后分离，要求工程化、规范架构」——主入口**唯一**为 `uvicorn src.api.app:app --port 8000`（FastAPI 静态托管 Vue SPA）。

- [x] **Vue 登录页企业级改版**——居中单卡片 → **左右分栏**：左 44% 深色渐变品牌区（知库 Logo + 知识图谱 SVG 插画 + slogan + 三条真实能力点），右白底表单区 360px 垂直水平居中；**整页 100dvh 视口锁定**（`overflow:hidden` + `margin:auto` 弹性居中，桌面零滚动条，实测 `scrollHeight === innerHeight`，仅窄高视口才内部滚动）；登录/注册**自定义分段切换**；**el-form rules 声明式校验**（用户名 2–20 / 密码 ≥6 / 两次一致）；注册**密码强度条**（弱红/中橙/强绿三段）；**记住用户名**（localStorage `zhiku_remember_username`）；「忘记密码」引导联系管理员（企业场景）；**第三方登录占位**（企业微信/钉钉/GitHub 线性图标圆钮，点击提示暂未接入，后端 OAuth 为后续项）；登录失败 **401 错误提示补齐**（修复拦截器对 401 不弹消息的 UX 缺口）；`:focus-visible` 焦点可达；<880px 品牌区隐藏响应式
- [x] **EP 主色全局对齐**——`frontend/src/styles/tokens.css` 增补 Element Plus 官方色阶变量 `--el-color-primary(-light-3/5/7/8/9, -dark-2)` 对齐翡翠绿 #10B981（修复全站 EP 按钮/复选框/焦点默认蓝色与品牌不符）；浏览器实测五项全过（桌面布局 / 错密反馈 / 强度条 / OAuth 占位 / 800×700 响应式，零滚动条、主色绿）
- [x] **Streamlit 端移除（v1.2）**——① `web/auth_jwt` 权威实现上移 `src/api/auth_jwt.py`（替换 re-export，HS256 签发/校验行为不变）；② `web.bootstrap.stream_answer` 内聚进 `api/chat.py`（纯 LangGraph 双通道实现，零框架依赖）；③ 删 `src/web/` 全目录 + `.streamlit/` + `streamlit` 依赖行 + 6 个 web 测试文件（111 条用例）；④ 回归 **pytest 86/86 全绿** + README/TodoList/交接文档/演进方案/AGENTS 口径同步（论文提纲待学校模板后随初稿统一）
- [ ] **论文提纲终稿口径同步**（JWT + 前后端分离唯一形态，等学校模板）

---

## 第十阶段：知识库空间文档管理 + 检索参数面板（v1.9，2026-10-24）✅ 已完成

> 依据交接文档 §15.1「暂缓方案」定稿转正。口径：空间 = **授权口径的业务域视图**（物理共用同一 Chroma collection，检索内核零改动）。

- [x] **空间真实统计**——`GET /api/spaces` 返回 shared/private 两空间的文档数 / 内容块 / 内容节 / 最近索引时间；`_doc_items` 由 `list_sources` + `list_doc_meta` + `get_visibility` 聚合，旧索引缺 `indexed_at` 用文件 mtime 兜底
- [x] **空间内文档管理**——`GET|POST /api/spaces/{key}/docs` 列表与上传（上传按空间自动授权：shared → `set_visibility(employee)`，private → `remove_visibility`）；`POST|DELETE /api/spaces/{key}/docs/{source}/visibility` 移入 / 移出；非法 key 400、不在索引 404、非管理员 403
- [x] **文档详情与原文下载**——`GET /api/docs/{source}/detail`（分节标题 / 切片数 / 索引时间 / 授权状态）；`GET /api/docs/{source}/file` 返回 `FileResponse`，路径严格限定 `data_dir` 内；上传与重索引成功补写 `doc_meta(indexed)` 修复统计空值
- [x] **请求级检索参数**——`POST /api/chat` 新增 `params` 白名单（top_k / hybrid_candidate_k / refuse_threshold / rerank_refuse_threshold / chat_temperature / retrieval_mode），`dataclasses.replace(cfg, **params)` 生成请求级 Config 快照后重建图，全局配置零污染；非白名单键 / 越界值 / 类型错误 400；温度并入模型 overrides（请求级 > 智能体 > 模型行 > 全局）
- [x] **默认值同源下发**——`GET /api/retrieval/defaults` 返回 `{defaults, ranges, offline, mode_locked}`，直接读 Config 字段，离线强制 vector 且前端锁定模式切换
- [x] **前端三处落地**——`SpacesView` 接真数据（两空间卡统计 + 点击进入）；新增 `SpaceDetailView`（统计带 + 搜索/类型筛选 + 上传 + 文档表 + 详情面板 + 移入移出 + fetch blob 下载）；`ChatView` 检索参数面板（向上展开、5 滑杆 + 模式分段、localStorage `zhiku_retrieval_params` 记忆、改动标记点、恢复默认）
- [x] **测试与实测**——新增 `TestSpaces`（3）+ `TestRetrievalParams`（2）共 5 条用例，pytest **134/134** 全绿；`npm run build`（vue-tsc + vite）通过；浏览器 E2E 全链路 PASS（空间卡统计 / 详情搜索与移交 / 下载 / 参数面板记忆与恢复默认）
- [x] **文档全联动**——LLD §1.10.4 新增 v1.9 小节（含 `_doc_items/_split_by_space/_apply_visibility` 签名）/ 接口设计说明书（6 个新端点 + §8.2.1 参数白名单表）/ README / TodoList / 测试用例说明书 / 交接文档 §15.1 转正 / 经验仓库

## 第十一阶段：知识库未命中自动联网 + 回答来源可辨（v1.9.1，2026-10-24）✅ 已完成

> 用户实测反馈：「我测试知识库没有的东西，为什么没有联网搜索，感觉就是很笨的感觉」。定位为**默认数据未开联网**（代码能力 v1.8.2 已具备），非功能缺失。

- [x] **种子升级 seed_version 3 → 4**——「快速问答」「深度推理」改 `agent_type="hybrid"` + `web_search=True`；「知识库问答」保持 `strict_kb` 严格拒答、「数据分析师」保持 `rag`（仅本地工具）
- [x] **升级不覆盖用户改动**——两条升级分支（`<3` 补全部行为列 / `==3` 只改类型与联网），name / description / prompt / bindings 一律保留；新增用例 `test_builtin_seed_upgrade_to_hybrid_keeps_user_edits` 锁定该口径
- [x] **存量库幂等迁移**——`app.db` 跑 `seed_builtin_agents` 后逐行核对（快速问答 hybrid/True、深度推理 hybrid/True、知识库问答 rag/True+strict、数据分析师 rag/False）
- [x] **前端回答来源徽标**——`ChatView.vue` 新增 `SOURCE_META` 七态（知识库依据 / 联网检索 / 通用知识 · 知识库未命中 / 未作答 · 知识库无相关内容 / 通用对话 / 工具调用 / 闲聊），数据源 SSE `final.route`；CSS 分色胶囊
- [x] **Tavily 密钥接入**——`TAVILY_API_KEY` 写入 Windows 用户环境变量（不入 Git / 不入 `.env`）；未配置时 `web_search` 如实返回「未启用」提示
- [x] **真实联网实测**——Tavily 直连返回 3 条结果；深度推理 `route=web`（推理脚手架 + `[1][2][3]` 来源 + 主动指出年份不符）；快速问答 `route=web`（要点式）；知识库问答 `route=refuse`（严格库未受影响）
- [x] **回归与产物**——pytest **135/135** 全绿；`npm run build` 通过；`dist/assets` 含「联网检索」徽标文案
- [x] **文档全联动**——README 版本链 v1.9.1 / 本页第十一阶段 / 测试用例说明书 §16 / LLD §1.10.4 内 v1.9.1 小节 / 交接文档 §18 / 经验仓库

## 第十二阶段：口语日期检索规范化 + 默认链路联网（v1.9.2，2026-10-24）✅ 已完成

> 用户实测反馈：「我自己测试了，分别是深度推理，默认和快速，为什么和你给的不一样，我这为什么不知道，明明结果已经出来了，难道没有联网吗」。复现归因**两条独立原因**，均非「没联网」：① 查询词 `202610月24号` 年月日连写且缺「年」，搜索引擎当普通字符串处理，召回到赛前预告稿（赛果稿未被召回）；② 「默认（不用智能体）」在设计上就是 `rag` + 未命中走兜底，不联网。

- [x] **查询规范化 `normalize_web_query()`**——`src/agent/tools.py` 新增纯函数，`web_search` 调 Tavily 前把 `202610月24号` → `2026年10月24日`、`10月24号` → `10月24日`；月份/日越界（如 `202613月45号`）原样保留，防误改型号编号；纯函数离线可测
- [x] **默认链路改为先库后网**——`build_graph` 中 `agent=None` 且**非离线**时 `agent_type="hybrid"`（未命中自动联网），离线仍按 `rag`（保证离线演示与既有 fallback 用例口径不变）；`web_enabled` 相应去掉 `has_agent` 短路
- [x] **前端默认项文案**——`ChatView.vue` 智能体弹层首项由「默认（不用智能体）」改为「默认 / 先库后网」，title 说明「不指定智能体：先检索知识库，未命中自动联网搜索」
- [x] **回归测试**——新增 `test_normalize_web_query_date_colloquialism`（内联日期 → 规范日期 / 越界不误改 / 空串），pytest **136/136** 全绿；`npm run build` 通过
- [x] **用用户原句实测**——「英雄联盟202610月24号的S赛第一轮瑞士轮赛果」三条链路：深度推理 `route=web`、快速问答 `route=web`、默认 `route=web`，**全部答出 BLG 0:1 MKOI**（修复前：前两者只答「仅查到赛程」，默认答通用知识）
- [x] **文档全联动**——README 版本链 v1.9.2 / 本页第十二阶段 / 测试用例说明书 §17 / LLD v1.9.2 小节 / 交接文档 §19 / 经验仓库

## 第十三阶段：联网召回质量升级（v1.9.3，2026-10-24）✅ 已完成

> 用户实测反馈：「快速的可以，为什么深度的反而不行了」。同一句「英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么」，快速问答答出四队全败，深度推理却说「只确认赛程、比分查不到」。复现**三条独立根因**（都不是模型能力问题，而是「喂进模型的资料不够」）。

- [x] **日期正则补混写形态**——`_DATE_FORMS` 由「只认月字」扩为四条正则，覆盖 `2026.10.24` / `2026/10/24` / `2026-10-24` / `2026-10.24` / `2026.10.24日年` 等；月份/日越界仍原样保留（`2026.13.45` 不改写）
- [x] **检索深度与条数**——`search_depth: basic → advanced`、`max_results: 5 → 8`；实测 `basic/5` 全部 content 不含 `0:1`（只有赛程前瞻稿），`advanced/8` 的 `answer` 摘要直接给出 `AL lost to KC / BLG to MKOI / TES to HLE / iG to GEN`
- [x] **单条 content 截断 300 → 1000 字**——战报稿的关键比分常落在 300 字之后，截断过激会把答案切掉
- [x] **摘要段标优先级**——`answer` 前缀改「【联网搜索摘要（多来源整合）】」，`_WEB_SYSTEM` 增加「摘要优先采信、摘要与条目冲突以摘要为准」
- [x] **数据口径加固**——`_WEB_SYSTEM` 新增「比分/胜负/名次/金额/日期只能照抄原文，未给写『资料未给出』，禁止凭常识与赛制推算」；`_REASONING_DIRECTIVE` 第 4 条同步强化，避免深度推理把赛程表补成「四队全败 0:1」再自我撤回
- [x] **回归测试**——新增 `test_normalize_web_query_mixed_separators`（用户原句 + 点/斜杠/短横/粘连/越界 9 组断言），pytest **137/137** 全绿
- [x] **同 thread 实测**——先快速后深度两轮均 `route=web` 且四队对手齐全（GEN / HLE / MKOI / KC）；深度推理输出「一句话结论 + 关键要点 + 依据说明」，不再撤回上一轮结论
- [x] **文档全联动**——README 版本链 v1.9.3 / 本页第十三阶段 / 测试用例说明书 §18 / LLD v1.9.3 小节 / 交接文档 §20 / 经验仓库补检索深度章节

## 第十四阶段：修复覆盖面专项验证 + 数据分析师真实取数（v1.9.4，2026-10-24）✅ 已完成

> 用户要求「测试一下其他的，看修复的是片面还是全面，并测试一下数据分析」。走 **20 个跨场景用例**（5 种日期写法 × 快速/深度、汇率 / 天气 / 菜谱 / 概念 / 知识库命中 / 严格拒答 / 闲聊 / 员工 / 双城对比 / 纯计算）+ 同题对照实验，结论：v1.9.3 修复**是全面的**，唯一真缺陷是数据分析师的推荐问题为空壳。

- [x] **覆盖面验证（20 例）**——日期五写法全部 `route=web` 且四队赛果齐全；汇率 / 天气 / 菜谱 / 概念联网命中；知识库命中走 `kb`；严格库走 `refuse`（未被联网污染）；闲聊走 `casual`；数据口径生效（未给出的比分明确写「资料未给出」）
- [x] **同题对照实验（澄清误判）**——「简历结构整理成表格」在默认走 `web`、严格库走 `refuse`、数据分析师走 `fallback`，但同一知识库的**普通提问**三个入口都能 `kb` 命中。说明差异源于**指令型提问与切片语义相似度天然偏低**，三类智能体按各自配置分化（hybrid 转网 / strict_kb 拒答 / rag 兜底），属设计口径而非修复遗漏
- [x] **新增 `get_doc_stats` 真实取数工具**——读 `doc_meta` 表统计文档数与分块数，按文件夹 / 扩展名 / 索引状态三维分组，支持 `group_by` 参数；库缺失 / 表空 / 读取异常一律降级为可读文本提示，不抛异常
- [x] **意图规则三分支**——「知识库/文档/资料 + 数量词」双向顺序 + 「文件类型/索引状态/文件夹 + 统计词」承接多轮追问；列举型提问（「都收录了哪些文档」）不误判
- [x] **种子升 `seed_version` 4→5**——仅给「预设有 tools」的内置智能体补清单（数据分析师四项），其余智能体只推版本号，避免清空用户自选工具
- [x] **能力目录与注册表同源**——`GET /api/tools` local 组改从 `TOOL_CATALOG` 取，`test_tool_catalog_matches_registry` 双向断言（目录 ⊆ 注册表、内置智能体勾选的工具都能装载），防再次出现「推荐问题有、工具没有」的空壳
- [x] **实测三条**——推荐问题 / 换语序 / 多轮追问（模型自选 `group_by=type`）全部 `route=tools` 并输出真实统计表格（2 篇 / 17 分块）
- [x] **回归测试**——pytest **144/144**（新增 7 条）
- [x] **文档全联动**——README 版本链 v1.9.4 / 本页第十四阶段 / 测试用例说明书 §19 / LLD v1.9.4 小节（含工具表更新）/ 交接文档 §21 / 经验仓库新增「推荐问题必须有对应工具」条目

## 第十五阶段：Text2SQL 只读查询 + 按类型拆分块数（v1.9.5，2026-10-25）✅ 已完成

> 用户要求「测试一下刚才提到的遗留项：Text2SQL 和按类型拆分块数」——即 §21.6 记录的两条遗留项。实测结论：**两条都不是隐藏 Bug，而是真实未实现**（Text2SQL 3 题全部 `route=fallback`，只给通用 SQL 教程无真实数字；分块数只有总数，追问「markdown 文件有多少分块」因缺主体词落 `fallback`）。用户选择「两项都补」，本轮补齐。

- [x] **遗留项实测（修复前）**——A1~A3 Text2SQL 三题全部 `route=fallback`（1055~1669 字通用教程，无真实数字，优点是「不编数字」守卫生效）；B1 `route=tools` 但只有篇数（分块数写「资料未给出」）；B2 追问分块数 `route=fallback`（意图正则缺主体词）；另确认员工信息是硬编码字典 `_EMPLOYEES`，不是数据库表
- [x] **新增 `query_db` 只读 SQL 工具**——SQLite `mode=ro` URI 连接 + 语句白名单（仅单条 SELECT/WITH，禁多语句 / 注释 / DDL / DML）+ 表白名单（13 张业务表 + `sqlite_master`）+ 敏感列脱敏（password / api_key / token 等列不输出）+ 自动补 `LIMIT 100`
- [x] **`get_doc_stats` 双计数桶**——folder / type / status 三维均同时输出「N 篇 / M 分块」，支持按类型看分块明细
- [x] **意图正则扩充**——`get_doc_stats` 补「分块/切片 + 数量词」「markdown/md/docx/pdf/txt/word + 分块」两分支；新增 `query_db` 分支（用「表里 / 表内 / 张表 / 数据表」限定词，避免「整理成表格」误判）
- [x] **有界多轮 ReAct**——`_react_with_tools(max_rounds=3)`：单轮 ReAct 无法完成「先查表清单、再逐表计数」两步取数，工具结果回填后允许模型继续决策；超限即停防死循环；终答为空给可读兜底文案
- [x] **种子升 `seed_version` 5→6**——数据分析师 tools 补 `query_db`（五项）；`<4` 分支顺带补预设有工具的智能体清单，修复 v1.8.3 跨版本升级漏工具
- [x] **修复后实测（数据分析师 id=4）**——A1 统计 qa_record → `tools` 106 条；A2 查 user 各角色 → `tools` employee 4 / admin 2；A3 各表行数清单 → `tools` 13 张白名单表逐表行数；A4 写操作（DELETE）→ `fallback`（不进工具链）；A4b 显式要删 → `tools` 且模型声明只读拒绝执行；B1 按类型给分块数 `.docx 1 篇/1 分块`、`.md 1 篇/16 分块`；B2 追问 markdown 分块 → `tools` 16 个
- [x] **回归测试**——pytest **157/157**（新增 13 条：意图 3 条、安全闸参数化 5 例、只读执行 1 条、多轮 ReAct 2 条、种子跨版本 1 条、分块追问规则 1 条）
- [x] **文档全联动**——README 版本链 v1.9.5 / 本页第十五阶段 / 测试用例说明书 §20 / LLD §1.5 工具表 + §1.10.4 v1.9.5 小节 / 交接文档 §22 / 经验仓库新增「Text2SQL 只读安全闸 + 有界多轮 ReAct」条目

## 第十六阶段：检索召回宽度修正 + 文档统计口径对齐（v1.9.6，2026-10-25）✅ 已完成

> 用户要求「先不提交，继续测试其他功能」——本轮对 v1.9.5 改动做**全智能体 × 全路由回归扫描**（4 智能体 × 7 路由 + 接口巡检 + 鉴权/边界 + 附件链路 + 推荐问题逐条），确认 v1.9.5 多轮 ReAct 无副作用，同时挖出两处真缺陷。

- [x] **缺陷一：召回被固定截断，答案缺章漏节**——「简历写作规范里推荐的简历结构是什么」只答第 6、7 部分并声明前 5 部分「知识库无相关内容」；深度推理同类对比题误走 `web`。6 个诊断脚本证实同一根因：正确块 idx=2 向量通道仅排第 10、RRF 融合后落至第 18 位，被 `RERANK_CANDIDATES=10` 挡在重排之外；**非 embedding 失配**（同文本 stored vs fresh 余弦 0.9998，库内 1024 维 bge-m3 与当前模型一致）
- [x] **修复一**——`hybrid_candidate_k` 默认 **8→16**；`RERANK_CANDIDATES` 固定 10 改为 `RERANK_CANDIDATE_FACTOR=2`（上限 = 候选 × 2，不再截掉单通道靠前块）；请求级参数范围 `4–16 → 4–32`（默认值不再顶在范围上限）
- [x] **缺陷二：文档统计口径漂移**——数据分析师报「2 篇 / 17 分块」，实际向量库 4 篇 / 28 分块且 `/api/spaces` 同口径；根因 `get_doc_stats` 只读 `doc_meta`，CLI 批量入库的 `AI产品知识库.md`、`产品发布说明.txt` 从不写该表（重新入库其一后统计变为 3/27，直接验证根因）
- [x] **修复二**——抽出 `_doc_stats_rows()` / `_merge_doc_rows()`：以向量库 `list_sources` 为主表，`doc_meta` 仅补状态与文件夹；文件夹表异常降级为「未归类」
- [x] **修复后实测**——同一简历结构题返回完整 1–7 结构（快速问答 408 字 / 严格库 564 字，score 0.8087→**0.9214**，引用 4 条）；深度推理「应届生 vs 1-3 年」由 `web` 回落 `kb`（score **0.9584**，含结论/拆解/对比结构）；统计输出 **4 篇 / 28 分块** 并与 `/api/spaces` 对齐；`/api/tools` 文案补回「数据库查询」（重启加载）
- [x] **回归测试**——pytest **158/158**（改写 `test_doc_stats_reads_vector_sources` + 新增 `test_doc_stats_counts_cli_docs_without_meta` + 参数范围断言同步）
- [x] **文档全联动**——README 版本链 v1.9.6 / 本页第十六阶段 / 测试用例说明书 §21 / LLD §1.2·§2.4·§2.10 参数表 / 接口设计说明书 §检索参数表 / 交接文档 §23 / 经验仓库新增「RAG 召回候选截断 + 统计口径漂移」条目

## 第十七阶段：会话越权 + 文档归类校验修复（v1.9.7，2026-10-25）✅ 已完成

> 用户「先不提交，继续测试其他功能」的延续——v1.9.6 收口后对其余模块做写链路回归（会话历史 / 文件夹 / 记忆 / Wiki / 附件 / 产物 / 任务中心 / 空间上传与删除 / 重索引），发现 2 处真实缺陷（另 1 处附件措辞问题按用户选择仅记录）。

- [x] **缺陷一：会话明细越权**——`GET /api/sessions/{id}/history` 只按 id 查记录，不校验归属；实测 demo 账号可读到 admin 的问答历史（200 + 原文）。列表接口已按 `user_id` 过滤，明细接口漏掉了同一约束
- [x] **修复一**——`db.get_session_user()` 查会话归属；history 接口非 admin 且非本人一律 **404**（不泄露会话是否存在），admin 保留全量查看能力
- [x] **缺陷二：文档归类接受悬空文件夹**——`POST /api/docs/move` 对任意 `folder_id` 都写入成功；实测 999999 返回 200 并落库，前端显示「未归类」但数据脏
- [x] **修复二**——`db.folder_exists()` + move 前置校验：目标文件夹不存在返回 400，`folder_id=None` 仍允许移出
- [x] **测试补齐**——会话用例增加「员工读他人会话 404 / admin 可读 200」；文件夹用例增加「不存在目录 400 / 存在目录 200 / doc_count=1 / 删除后 folder_id 归 None」，pytest **158/158**
- [x] **Tavily 联网实测**——用户提供 key 写入项目根 `.env`（已 gitignore），重启后「今天上海天气」经深度推理 `route=web` 输出分点带引用；「最近 AI 行业新闻」快速问答 `route=tools` 真实取数
- [x] **文档全联动**——README 版本链 v1.9.7 / 本页第十七阶段 / 测试用例说明书 §22 / LLD 会话与文件夹小节 + §1.10.7 / 接口设计说明书会话与文档接口 / 交接文档 §24 / 经验仓库新增「明细接口归属校验」条目
- [x] **附件措辞问题（未修，用户选择仅记录）**——附件被当作普通引用编号，模型答对后仍声明「内容并非来自附件」；已在交接文档 §24.6 记为遗留项（v1.9.8 已转正修复）

## 第十八阶段：无效 @ 引用显式 400 + 附件来源标注（v1.9.8，2026-10-25）✅ 已完成

> 按交接文档 §24.6 遗留清单继续开发，落地两项遗留修复 + 一项配套前端缺口修复。

- [x] **缺陷一：无效 `mention_sources` 静默转联网**——传不存在的文件名时静默过滤、交集空后默认（hybrid）链路转 `web` 联网，与「只依据 @ 文档回答」的显式意图相悖（v1.9.6 记录、v1.9.7 复确认）
- [x] **修复一**——`api/chat.py::_validate_mentions`：不存在 / 用户不可见的 source 一律 **400「引用文档不存在或不可见」**（统一文案不回显具体 source，防探测存在性；仅在 mentions 非空时读向量库，常规请求零开销）
- [x] **缺陷二：附件与知识库来源不分**——附件伪文档与知识库切片共用编号体系，模型答对附件内容却声明「内容并非来自附件」（v1.9.7 用户选择仅记录，本轮转正修复）
- [x] **修复二**——`qa/prompt.py::ATTACHMENT_SECTION` 常量贯穿三处：`format_docs` 附件片段带「（用户附件）」前缀、`build_prompt(has_attachment=)` 追加来源辨析条款（附加条款改 5 起动态连续编号）、`citation_details` 引用明细新增 `attachment` 布尔；前端引用卡渲染蓝色「用户附件」徽标
- [x] **配套修复：`chatStream` 错误悬空**——fire-and-forget async 体内 throw（含既有 400：智能体停用 / 附件过期 / 参数非法）从未被接住 = 未处理 rejection + `streaming` 永远停在「生成中」；新增 `onError` 回调，`ElMessage.error` 弹后端文案并复位生成态
- [x] **测试**——pytest **161/161** 全绿（新增 3 条：mention 400 三分类 / 合法 mention 防误伤 / 附件标记与引用明细纯函数）；`npm run build` 通过
- [x] **在线实测**——无效 mention 400 ✅ / 附件回答明确声明「来自您上传的附件」+ citations `attachment=True` ✅ / 浏览器 E2E 引用卡徽标截图确认 ✅ / 推荐问题「公司年假有几天？」「报销流程是什么样的？」`route=web` 真实作答（v1.9.6 遗留「空壳推荐问题」随 Tavily key 就位兑现）✅
- [x] **文档全联动**——README 版本链 v1.9.8 / 本页第十八阶段 / 测试用例说明书 §23 / LLD §1.10.4 v1.9.8 小节 / 接口设计说明书 §8.1+§8.2 / 交接文档 §25 / 经验仓库新增「DataTransfer 注入上传」与「fire-and-forget async throw」条目
- [x] **遗留记录**——会话管理（重命名 / 置顶 / 删除）Web 端无 API 与前端入口（`db.rename_session` 等为 CLI 时代遗留，实测 405）；内置推荐问题「知识库都收录了哪些文档？」列举型仍无对应工具（**v1.20.1 已补 `list_docs` 真实工具并接入，本条结项 ✅**）；`checkpoints`/`writes` 不在 SQL 白名单（设计取舍）

## 第十九阶段：附件强制作答丢弃低分检索噪声（v1.9.9，2026-10-25）✅ 已完成

> v1.9.8 用户实测界面发现附件提问的引用来源卡混入无关知识库来源，复现定位后修复（签名见 LLD §1.10.4 v1.9.9 小节）。

- [x] **缺陷复现**——附件提问「使用咖啡机的第一步是什么？」回答只用 [5]（附件），引用来源卡却混入「简历写作规范」「AI产品知识库」等 4 条无关来源；混合检索最高分 **0.0002 << 阈值 0.50**
- [x] **根因**——`classify_node` 附件分支强制 kb 作答时 `return {"context": scored}` 把低于阈值的噪声原样带出 → `format_docs` 编号进提示词（模型正确地未引用）+ `cite_sources` 全量产出引用明细 → 引用卡照单全收
- [x] **修复口径「显式圈定保留，隐式噪声丢弃」**——① 附件在场 + 检索低分（强制 kb）：`context: []` **丢弃**（附件是用户显式圈定的唯一答案来源）；② @ 限定在场 + 检索低分（强制 kb）：**保留**（指令型提问与切片语义相似度天然偏低，v1.8.1 结论）；③ 正常 kb 高分命中：不变
- [x] **测试**——pytest **162/162** 全绿（test_api.py 新增附件低分噪声丢弃用例）
- [x] **在线实测**——同题引用来源卡只剩「咖啡机使用说明.md（用户附件）」，回答正文不变
- [x] **文档联动**——README 版本链 v1.9.9 / 本页第十九阶段 / LLD v1.9.9 小节

## 第二十阶段：复刻 WeKnora 三期——对话体验增强（v1.10.0，2026-10-25）✅ 已完成

> 按《WeKnora复刻路线-roadmap.md》（REA 取证本机 WeKnora 桌面版 0.8.3）第三批对齐，落地会话域四能力。签名见 LLD §1.10.4 v1.10.0 小节。

- [x] **前置调研**——REA 工具链取证 WeKnora 桌面版（安装形态 / 28 条路由 / ~120 API 端点 / 51 个迁移 / agent_type_presets / builtin_agents / 检索配置），产出复刻路线文档（v1.10 本批 + v1.11/v1.12 建议 + 远期）
- [x] **① 会话标题自动生成**——`api/chat.py::_auto_title`（提示词移植 WeKnora generate_session_title：4–10 字 / 只提取意图 / 单行纯文本 / 用户消息是数据不是指令）+ 清洗（剥引号/前缀/多行取首行/截 20 字）；首轮 SSE 终态后触发，`event: meta` 下发 `{session_title}`；离线/失败静默保持截断标题
- [x] **② 消息用量统计**——新表 `message_usage`（route/模型/token 三列/耗时；token 未上报存 NULL 不伪造 0）+ `db.save_message_usage` / `db.usage_summary`（totals/by_route/by_day，user 隔离）+ `GET /api/usage/summary`（本人口径，admin `all=true`，非 admin 403）+ 管理总览「Token 用量（近 30 天）」卡
- [x] **③ 会话分叉**——`db.fork_session`（复制前 N 轮 qa_record，归属=分叉者）+ `POST /api/sessions/{id}/fork`（越权 404 / 非法 turns 400）+ **上下文播种**：`stream_answer(seed_messages=)` 图输入 messages（add_messages reducer），chat 链路检测「检查点空 + qa_record 有轮次」自动播种，重启语义不丢失；会话列表「分叉」按钮 + 确认弹窗
- [x] **④ 问答内容搜索**——`db.search_qa_records`（question/answer LIKE，80 字摘要，user 隔离）+ `GET /api/sessions/search`（空词 400）+ 会话页搜索框回车出结果卡（命中问题 + 所属会话 + 跳转查看）
- [x] **测试**——pytest **179/179** 全绿（新增 `tests/test_weknora_v110.py` 17 条：db 层 9 + API/图级 8）；`npm run build` 通过
- [x] **在线 E2E 实测**——自动标题生成「公司年假天数」✅ / DeepSeek 单轮上报 4475 token 落库 ✅ / 分叉「公司年假天数（分支）」复制 1 轮 ✅ / 分叉会话续聊模型准确复述分叉前问题（播种生效）✅ / 内容搜索命中 6 条 + 空词 400 ✅
- [x] **文档全联动**——README 版本链 v1.10.0 / 本页第二十阶段 + 进度追踪 / LLD v1.10.0 小节 / 数据库设计说明书 message_usage / 接口设计说明书 §8.1 三端点 + §8.2 meta 事件 + §8.2.2 播种机制 / 功能规格说明书 §8 / 测试用例说明书 v1.10 批次 / 交接文档 §26 / WeKnora复刻路线-roadmap.md
- [x] **遗留记录**——管理端用量卡 token 由上游上报口径（部分 OpenAI 兼容实现只报 total_tokens，prompt/completion 为 0 属上游行为）；分叉仅复制问答记录（附件临时态 / Wiki 引用不随分叉，见 roadmap v1.11 建议）

## 第二十一阶段：复刻 WeKnora 四期——检索与入库增强（v1.11.0，2026-10-25）✅ 已完成

> 按《WeKnora复刻路线-roadmap.md》第四批对齐。**检索内核零改动**：问题生成只改入库时嵌入文本，检索查询路径一字不动，已调优参数与存量文档行为不变。签名见 LLD §1.10.4 v1.11.0 小节。

- [x] **① 切分预览**——`POST /api/docs/preview-split`（不入库不向量化）+ 文档管理页「预览切分」对话框（块数统计 + 节标题 + 160 字摘要 + 问题增强徽标）
- [x] **② 切片问题生成增强召回**——新模块 `document/enrich.py`（generate_chunk_questions / augmented_vectors / generate_doc_enrichment / resolve_ingest_model）+ `add_documents(embeddings=)` 原生 upsert + `chunk.questions` 列 + 切片抽屉展示 + 编辑置 NULL + 失败整批降级
- [x] **③ 文档自动摘要与标签**——`doc_meta.summary/tags` 列 + 入库后台 `_enrich_doc_meta` + 列表/详情/空间详情展示 + `POST /api/docs/{source}/refresh-meta` 手动再生
- [x] **④ 智能体类型预设**——`AGENT_TYPE_PRESETS` 5 预设 + `GET /api/agents/type-presets` + 前端创建态「从预设开始」播种（config 键 ⊆ _CONFIG_KEYS 测试防漂移）
- [x] **实现期修正**——langchain-chroma `from_documents` 不支持 `embeddings` 透传（TypeError）→ 原生 `_collection.upsert`；入库端点（upload/reindex/doc_chunks/refresh-meta/enrich/空间上传）补 `init_db` 幂等兜底（老库缺新列在真实库 OperationalError，离线新建库未暴露）
- [x] **测试**——pytest **192/192** 全绿（新增 `tests/test_weknora_v111.py` 13 条）；`npm run build` 通过
- [x] **在线 E2E**——预览切分 10 块 ✅ / 上传 3 块每片 3 问题 ✅ / 摘要标签自动生成 ✅ / **召回增强实证**：「哪种深海鱼靠细菌发光？」原文无此措辞仍 `route=kb` 命中 ✅
- [x] **文档全联动**——README 版本链 v1.11.0 / 本页第二十一阶段 + 进度追踪 / LLD v1.11.0 小节（含实现期修正）/ 数据库设计说明书（chunk.questions + doc_meta.summary/tags）/ 接口设计说明书（3 新端点 + 3 扩展字段）/ 功能规格说明书 §9 / 测试用例说明书 §25 / 交接文档 §27 / 功能清单变更记录 / 经验仓库

## 第二十二阶段：复刻 WeKnora 五期——平台能力与对话闭环（v1.12.0，2026-10-25）✅ 已完成

> 按《WeKnora复刻路线-roadmap.md》第五批对齐；调度器免新依赖，执行复用对话内核（产物即普通会话）。签名见 LLD §1.10.4 v1.12.0 小节。

- [x] **① 自动化任务**——`automation`/`automation_run` 两表 + 新模块 `automation/scheduler.py`（parse_daily_time / next_run_at / is_due 纯函数 + run_one 完整执行 + run_due + start_scheduler 守护线程）+ `/api/automations` 六端点 + AutomationsView 管理页（启停/立即执行/运行历史抽屉/新建编辑）
- [x] **② 通知中心**——`notification` 表（逐用户落行）+ `/api/notifications` 三端点 + 生产方（自动化执行 + 入库任务收口逐管理员）+ 前端铃铛角标 30s 轮询 + 下拉面板（打开即置读，点击跳转）
- [x] **③ 会话收藏**——`favorite` 表 UNIQUE 幂等 + `/api/favorites` 三端点（employee 越权 404 / 孤儿自动清理）+ 会话列表星标 + 「只看收藏」筛选
- [x] **④ 追问推荐生成**——chat SSE 新增 `event: suggest`（终态后 3 个自包含追问；拒答/兜底/离线不发、瞬时不落库）+ chat.ts `onSuggest` + ChatView 追问 chips 点击即问
- [x] **roadmap 缩减声明**——「队列运行时观测」由 v1.7 任务中心（stages 时间线）+ 本批任务失败通知覆盖，不再单独建页
- [x] **测试**——pytest **204/204** 全绿（新增 `tests/test_weknora_v112.py` 12 条：调度数学 4 + 执行链路 3 + API 3 + 建议 2）；`npm run build` 通过
- [x] **在线 E2E**——创建自动化（深度推理 + 30 分钟间隔，非法计划 400/422）✅ / **立即执行 15.5s 真实完成** route=web 沉淀会话 ✅ / 通知 unread=1 + 置读 ✅ / 收藏「⏰ E2E巡检」会话 ✅ / 追问推荐 3 个自包含年假追问 ✅ / 调度器线程启动日志 ✅
- [x] **文档全联动**——README 版本链 v1.12.0 / 本页第二十二阶段 + 进度追踪 / LLD v1.12.0 小节 / 数据库设计说明书四新表 / 接口设计说明书 12 端点 + suggest 事件 / 功能规格说明书 §10 / 测试用例说明书 §26 / roadmap 状态 / 交接文档 §28 / 功能清单变更记录 / 经验仓库（工具 heredoc 截断坑）

## 第二十三阶段：全量对齐 WeKnora·集成中心一期（v1.13.0，2026-10-25）✅ 已完成

> **口径变更**：用户指示放弃毕业设计口径限制、全量对齐 WeKnora 桌面版（点名「插件、MCP 服务」缺口）；roadmap 重排 v1.14–v1.16 全量对齐批次。签名见 LLD §1.10.4 v1.13.0 小节。

- [x] **① MCP 服务注册中心**——`mcp_service` 表（stdio/远程双形态 + 连接测试状态）+ `/api/mcp-services` 六端点（CRUD/**真实连接测试**/工具清单/引用拒删/脱敏）+ `expand_mcp_services` 注册表展开（graph 装载前 hook）+ 智能体引用制校验
- [x] **② 联网搜索提供商**——`search_provider` 表（tavily 先行/serpapi·bing 预留）+ `/api/search-providers` 七端点（CRUD/types/**真实连通性测试**/设默认）+ web_search 工具密钥优先级链（DB 默认行 → env 兜底）
- [x] **前端集成中心**——IntegrationsView 新页（双 Tab：MCP 服务/联网搜索；连接测试结果条/启停开关/新建编辑对话框）+ 路由 + 侧栏入口；AgentsView MCP 区改注册表多选（旧内联只读兼容展示）
- [x] **实现期修正**——`McpServerBody` 缺 `service_id` 字段被 Pydantic 静默丢弃 → 补字段并适配 v1.8.2 roundtrip 测试；AgentsView 旧模板死代码被 vue-tsc 拦截 → 清除
- [x] **测试**——pytest **212/212** 全绿（新增 `tests/test_weknora_v113.py` 8 条，含**真实 stdio 子进程连接测试**离线可跑）；`npm run build` 通过
- [x] **在线 E2E**——集成中心接入「公告查询服务」→ 连接测试发现 get_notice ✅ / 智能体多选勾选保存 ✅ / 对话日志「工具装载 1 个」✅ / Tavily 提供商连通性真实通过（密钥服务端注入不落页面）✅
- [x] **文档全联动**——README 版本链 v1.13.0 / 本页第二十三阶段 / LLD v1.13.0 小节 / 数据库设计说明书两新表 / 接口设计说明书 13 端点 / 功能规格说明书 §11 / 测试用例说明书 §27 / roadmap 重排 / 交接文档 §29 / 功能清单变更记录

## 第二十四阶段：全量对齐 WeKnora·UI 复刻一期（v1.14.0，2026-10-25）✅ 已完成

> **取证升级**：实机运行 WeKnora 桌面版（WeKnora-lite.exe + env，:8080）注册账号逐页截图，并运行时读取 computed style 提取真实设计令牌（品牌绿 #07c05f 系）——复刻基准 = WeKnora 实机观感（用户拍板「UI 和后端都要」）。签名见 LLD §1.10.4 v1.14.0 小节。

- [x] **令牌层 WeKnora 化**——tokens.css 全站生效：品牌绿系 #07c05f/#06b04d/#038626/#E9F8EC 替换翡翠绿系、Element Plus 主色阶重算、页面底 #EEE、描边 #E7E7E7、文字 rgba 口径、系统字体栈
- [x] **登录页全复刻**——LoginView 重写（逻辑/API 零改动）：全屏绿渐变 + 玻璃态装饰 + 左品牌区（大标题/特性徽章/四张白色轮播特性卡）+ 右白色圆角卡（必填星号/提示条/全宽绿钮/分隔线/描边创建账户/✓ 列表）
- [x] **对话欢迎态对齐**——ChatView 样式层：标题 30px/700、悬浮 12px 圆角大输入卡、36px 圆形绿发送钮；品牌行 700 字重 + Lite 上标
- [x] **测试**——pytest **212/212** 全绿（后端零变更）；`npm run build` 通过；浏览器截图与 WeKnora 实机同构对比确认
- [x] **文档联动**——README 版本链 v1.14.0 / 本页第二十四阶段 / LLD v1.14.0 小节（含实测令牌表）/ 交接文档 §30 / roadmap / 功能清单变更记录

## 第二十五阶段：全量对齐 WeKnora·UI 复刻二期（v1.15.0，2026-10-25）✅ 已完成

> 沿用 §30 实机取证方法论（WeKnora 实机 :8080 对照 + 卡片风格推断）。签名见 LLD §1.10.4 v1.15.0 小节。

- [x] **知识库页重构**——WeKnora 式页头（搜索/排序真实生效/上传绿钮）+ 文档卡片网格（类型图标块/两行截断/meta/进度条/hover 上浮）+ WeKnora 式空态（admin=去上传 / employee=去提问）
- [x] **智能体页 WeKnora 化**——大标题行 + 搜索 + 「全部/内置/自定义」计数过滤段 + 三列卡片网格 + 搜索空态
- [x] **Onboarding 引导流**——新组件 OnboardingGuide：4 步（欢迎/知识库/对话/管理）白卡 + 进度点 + 跳过/上下步，localStorage 标记，MainLayout 首登弹出
- [x] **测试**——pytest **212/212** 全绿（纯前端）；`npm run build` 通过；截图同构对比确认
- [x] **文档联动**——README / 本页第二十五阶段 / LLD v1.15.0 小节 / 交接文档 §31 / roadmap / 功能清单变更记录

## 第二十六阶段：全量对齐 WeKnora·知识库语义搜索（v1.16.0，2026-10-25）✅ 已完成

> 补齐 WeKnora `knowledge-search` 独立路由缺口（知识内容直达语义搜索）。签名见 LLD §1.10.4 v1.16.0 小节。

- [x] **后端**——新模块 `api/knowledge.py`：`POST /api/knowledge/search`（复用 `search_with_score` + FR-029 可见性 + similarity 换算 + top_k 钳制 20 + chromadb KeyError 重试兜底）+ `GET /hint` 文档计数
- [x] **前端**——KnowledgeSearchView 新页（`/knowledge-search` 主导航「知识搜索」入口）：WeKnora 式搜索卡 + 结果卡（来源/节/相似度徽章三档着色/全文折叠）+ 空库/无结果引导
- [x] **实现期修正**——chromadb 首次并发建 PersistentClient 瞬时 KeyError（缓存竞争）→ 重试一次
- [x] **测试**——pytest **215/215** 全绿（新增 `tests/test_weknora_v116.py` 3 条：语义命中与降序 / employee 可见性隔离与不泄露 / 校验钳制）；`npm run build` 通过
- [x] **在线 E2E**——「大模型幻觉」真实命中 10 切片（bge-m3 在线嵌入），相似度徽章与折叠展开正常
- [x] **文档联动**——README / 本页第二十六阶段 / LLD v1.16.0 小节 / 交接文档 §32 / roadmap / 功能清单变更记录

## 第二十七阶段：全量对齐 WeKnora·多知识库注册表 + KB 类型（v1.17.0，2026-10-25）✅ 已完成

> 对齐 WeKnora 核心架构：每库独立 Chroma collection + 类型 + 分块参数；检索多库融合（重排/阈值内核零改动）。签名见 LLD §1.10.4 v1.17.0 小节。

- [x] **db 层**——`knowledge_base` 表 + 默认种子幂等（存量零迁移）+ CRUD/删除闸（有文档拒删）+ `doc_meta.kb_id`（缺失归默认库）
- [x] **检索融合**——`vector_search_multi`（逐库召回→相似度归并去重）+ `build_hybrid_ctx_multi`（BM25 语料跨库拼接）+ `hybrid_retrieve(collections=)`（单库行为不变）
- [x] **链路接线**——upload/reindex `Form(kb_id)` per-KB collection+分块+归属；chat `kb_ids`；知识搜索跨库归并+kb_id 过滤；/docs 列表/detail/delete/spaces 跨库聚合
- [x] **前端**——知识库页 KB 卡片行（类型徽标/分块参数/点击过滤）+ 新建对话框（WeKnora 式类型 radio+分块设置）+ 文档管理上传目标库下拉
- [x] **实现期修正**——① upload kb_id 必须 `Form()`（FastAPI 标量参数不绑 multipart）；② /docs 只扫默认 collection → `_list_sources_all` 聚合；③ build_graph 注册表读取前 init_db（老测试时序）
- [x] **测试**——pytest **219/219** 全绿（新增 `tests/test_weknora_v117.py` 4 条）；`npm run build` 通过
- [x] **E2E**——浏览器新建 FAQ 库 ✅ / 上传 per-KB 分块 ✅ / 归属断言 ✅ / 跨库搜索 ✅ / **chat kb_ids 限定 FAQ 库答案正是 FAQ 内容** ✅
- [x] **文档联动**——README / 本页第二十七阶段 / LLD v1.17.0 小节 / 交接文档 §33 / roadmap / 功能清单变更记录

## 第二十八阶段：全量对齐 WeKnora·FAQ 直答 + 对话 KB 选择收尾（v1.18.0，2026-10-26）✅ 已完成

> 补 v1.17 两遗留（FAQ 类型差异化行为 + chat kb_ids 前端选择器）。签名见 LLD §1.10.4 v1.18.0 小节。

- [x] **FAQ 优先直答**——config 三字段（faq_priority_enabled / faq_direct_answer_threshold 0.9 / faq_score_boost 1.2）+ graph faq_sources 预解析 + classify_node cosine 加权（封顶 1.0）重排 + 加权分 ≥ 阈值直接 route kb（检索内核零改动）
- [x] **对话 @ 弹层 KB 多选**——弹层顶部知识库 chips（多选/输入卡徽标/随会话持续）+ ChatExtras.kb_ids 下发；实现期修正挂载点（onInputKey → toggleMentionPop 主路径）
- [x] **测试**——pytest **223/223** 全绿（新增 `tests/test_weknora_v118.py` 4 条）；`npm run build` 通过
- [x] **E2E**——@ 弹层勾选 FAQ 库 ✅ / 提问触发**「FAQ 直答（加权分 0.9984 ≥ 0.90）→ kb」**（服务端日志）✅
- [x] **文档联动**——README / 本页第二十八阶段 / LLD v1.18.0 小节 / 交接文档 §34 / roadmap / 功能清单变更记录

## 第二十九阶段：全量对齐 WeKnora·对话细节四件（v1.18.1，2026-10-26）✅ 已完成

> REA 对照审计（聚焦 AgentStreamDisplay 等 chunk + 全量关键词扫描）发现的四件细节差距全部落地。签名见 LLD §1.10.4 v1.18.1 小节。

- [x] **① 敏感信息掩码**——`utils/secrets.ts`（前缀令牌/键值对/Bearer/长哈希，前4后2）+ renderAnswer 统一接入（展示层打码，存储保留原文）；实测 `sk-AbCd…Kl`
- [x] **② 消息操作条**——复制 / 👍👎 反馈（`qa_record.feedback` 列 + feedback API 按问题定位 + 历史回填）/ 从这里分叉（消息级 fork，复用 turns 参数）/ 重新生成（末条）
- [x] **③ 工具调用阶段**——tools_node 独立 stage 事件 + 前端第三步动态「调用工具」+ onStage 桥接闭合 generate
- [x] **测试**——pytest **228/228** 全绿（新增 `tests/test_weknora_v118b.py` 5 条）；`npm run build` 通过
- [x] **E2E**——掩码打码 ✅ / 操作条五按钮 ✅ / 反馈落库与取消 ✅ / tools SSE 事件直连 ✅ / web 路由第三步正确保持「生成回答」✅
- [x] **文档联动**——README / 本页第二十九阶段 / LLD v1.18.1 小节 / 交接文档 §35 / 功能清单变更记录

## 第三十阶段：全量对齐 WeKnora·引用 UI 复刻（v1.18.2，2026-10-26）✅ 已完成

> 用户实测反馈「引用太丑」——REA 提取 WeKnora 引用域语义后整体重写。签名见 LLD §1.10.4 v1.18.2 小节。

- [x] **汇总行收纳**——「引用了 N 个相关资料」默认收起，点击展开（原平铺全展开导致回答被来源卡淹没）
- [x] **文档卡 + 片段原文**——绿色图标块/「N 个片段」计数/附件徽标；片段列表按需拉 `/api/docs/chunk`，3 行渐隐预览 + 展开原文/收起原文（WeKnora 原文案）
- [x] **三级折叠态**——openRefs / openRefDocs / openChunkText 逐消息；历史加载重置；发送按钮 aria-label 顺手修复
- [x] **测试**——pytest **228/228**（纯前端不变）+ build + E2E 交互链（汇总→文档卡→片段→原文折叠，evaluate 驱动绕开 IAB actionability 超时）
- [x] **文档联动**——README / 本页第三十阶段 / LLD v1.18.2 小节 / 交接文档 §36 / 功能清单变更记录

## 第三十一阶段：会话管理收尾 + 引用细节两件（v1.18.3，2026-10-26）✅ 已完成

> v0.6.0 长期遗留（会话管理无 Web 入口）收尾 + WeKnora 引用域最后两细节。签名见 LLD §1.10.4 v1.18.3 小节。

- [x] **会话管理三 API**——rename/pin/delete（db 函数 v0.6.0 复用零新写；归属闸 + 空标题 400）；SessionsView 操作列「置顶（橙态）/重命名/删除（红字确认）」
- [x] **引用检索过程行**——「找到 N 个匹配片段，来自 M 个文档」（WeKnora 原文案）
- [x] **片段相似度徽章**——citation_details scored 参数（content 映射最优分）全链携带（SSE final / 审计 / 历史回填）；三档着色
- [x] **测试**——pytest **232/232** 全绿（新增 `tests/test_weknora_v118c.py` 4 条）；`npm run build` 通过
- [x] **E2E**——检索过程行 + 徽章（100.0%/52.4%/0.4%/0.1% 三档）+ 历史回填带分 ✅
- [x] **文档联动**——README / 本页第三十一阶段 / LLD v1.18.3 小节（含 patch 脚本静默丢失坑）/ 交接文档 §37 / 功能清单变更记录

## 第三十二阶段：FR-013 追问澄清（方案 B，v1.21.0，2026-11-06）✅ 已完成

> 用户拍板方案 B：策略 ② 条件触发为主（多值冲突 + 极窄缺参数白名单），异常/离线降级到 ③ 非阻断附注。新增独立路由 `clarify`，不复用 `refuse`。

- [x] **规格先行**——功能规格 FR-013 行（触发/豁免/交互/验收）、LLD `clarify.py` 签名表 + `clarify_node` + `State.route/clarify` + §4 配置项、接口设计 route 枚举与 final 字段、测试计划 §15、测试用例 §39；先改文档再改代码
- [x] **判定器**——`src/guard/clarify.py`：`detect_clarify`（先冲突后缺参数）、`build_clarify_question`（纯模板单条反问）、`build_clarify_note` / `append_clarify_note`、`polish_clarify_question`（默认关）
- [x] **路由接入**——`classify_node` 插入点在 V-01 `is_internal_org_question` **之后**；`@mention` / 附件显式豁免；指令型提问不反问；赛事比分仍走 `web`；`clarify_node` 不调模型、零引用
- [x] **降级**——判定器异常 / 离线 / `clarify_mode="note"` → 正常作答 + 末尾附注；修复「异常时仍阻断」缺陷（degraded 强制走附注分支）
- [x] **配置**——`clarify_enabled` / `clarify_mode` / `clarify_min_score_ratio` / `clarify_min_chunks` / `clarify_tier_ratio` / `clarify_slot_whitelist` / `clarify_llm_polish`，无魔数
- [x] **前端**——`ChatView.vue` 新增 `clarify` 来源徽标「待补充信息 · 已暂停作答」
- [x] **演示库（构造样本·非真实业务数据）**——`tests/fixtures/clarify/` 两份样本（首行标注）+ `build_demo_kb.py`（`build()` / `--cleanup`）；collection `kb_clarify_demo` 4 片段、注册表可启用；默认库 28 片段与 FAQ 2 片段未动
- [x] **测试**——`tests/test_clarify.py` 15 条；真实链路：冲突问句 `clarify`（0 片段/单条反问/0.9s）、D1/D2 `kb`、D5 `refuse`、@mention/附件 `kb`、比分 `web`、异常降级 `kb` + 附注；API 级 `final.route=clarify`、`score=null`、`citations=[]`、`message_usage.route=clarify` 且 token 空、`qa_record.refused=0`
- [x] **全量**——`pytest tests -q` **324 passed / 16 skipped**；`npm run build` 通过；E2E **16 passed**
- [x] **清理**——验证产生的 `memory` pending 行（id 50–59）与 `fr013-*` 会话/审计行已清理

## 第三十三阶段：FR-039 评测集管理界面化（v1.22.0，2026-11-06）✅ 已完成

> 用户拍板 5 项：SQLite `eval_set` 表（`items_json` 整体存取）/ 结果不落库 / 可选 `kb_id` / 空表播种默认集 / 前端工具箱第三页签；版本 v1.22.0。功能清单 41/42 → **42/42**。

- [x] **规格先行**——SRS §3.8.1、功能规格 FR-039 行、LLD §6.12（表/函数/接口/配置/前端/验证）、接口设计 §10.5、测试计划 §16、测试用例 §40
- [x] **后端**——`src/db.py` 增 `eval_set` 建表 + `_seed_default_eval_set` 播种 + 5 个 CRUD 函数；`src/api/eval_sets.py` 8 接口（全部 `require_admin`）；`app.py` 挂载 `/api/eval-sets`
- [x] **评分复用**——`POST /{id}/run` 调 `eval.metrics.run_eval`，不另写评分；`kb_id` 缺省默认库、不存在 404；结果只返回当次
- [x] **配置**——`eval_set_max_items=200` / `eval_set_name_max_len=64` / `eval_question_max_len=500` / `eval_import_max_bytes=1048576`，无写死魔数
- [x] **校验**——名称 1–64 且唯一、描述 ≤200、正向题必须有 `expected_section`、拒答题必须为空、条目数/问题长度/导入体积上限
- [x] **前端**——`ToolboxView.vue` 第三页签「评测集」：列表 / 新建 / 编辑条目 / 删除 / 导入 / 导出 / 触发评测与逐题明细；员工端不可见且直连重定向
- [x] **兼容**——`load_dataset` / `save_dataset` 未改；CLI `eval --offline --dataset data/eval_dataset.json` 10/10 PASS
- [x] **测试**——新增 `tests/test_eval_sets.py` 20 条 + `tests/e2e/test_frontend_eval_sets.py` 2 条；`pytest` **344 passed / 16 skipped**；`npm run build` 通过；E2E **18 passed**
- [x] **未动**——V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤、v1.21.0 clarify 路由

## 第三十四阶段：标签取证 + 必需块覆盖率 + V-01 补词（v1.22.1，2026-11-06）✅ 已完成

> 口径：标签由语料决定，不由指标决定；指标变化只作观测，不表述为系统提升。

- [x] **标签取证（只改 1 题）**——66 号 `Embedding 向量化` → `RAG 检索增强生成`（依据 `data/AI产品知识库.md` chunk 2 标准流程原文）；改后最高分 0.4933–0.4950 仍 < 0.50，**标签修正不改变结果**
- [x] **保留并记为边界**——61 号保留 ATS（冲突规则确在 ATS 块 chunk 7，格式规范块未进 Top-10，属跨节完整性缺口）；81 号保留拒答（28 块无「文档语言」内容，硬负例；要拒掉至少误杀 14 道正向题）
- [x] **新指标**——`src/eval/completeness.py`（`REQUIRED_BLOCKS` 4 题 / `required_blocks` / `block_coverage` / `coverage_rate`）；`metrics.py` 聚合 `coverage / coverage_items`；真实库实测 **87.50%（4 题）**，61 号缺「格式规范」被显式暴露
- [x] **边界**——未登记 / 单块题 `coverage=None` 不计入分母；`chunk_index` 缺失按 section 退化匹配
- [x] **短文本诊断（不改代码）**——推翻「短文本系统性偏低」：r = -0.117；28 为块内多主题稀释（完整块 0.1756 → 短语+解释 0.8735）；47 为表格碎片（完整块 0.0132 → 改写陈述句 0.9112）；方案 A–E 待拍板
- [x] **V-01 补 88 号**——新增 `_ORG_DATA_STORAGE`（组织 + 内部记录 + 仓储动作）；误伤检查：候选 A 3/20、C 2/20、**B 0/67 正向 + 0/20 公共知识**；原三分支未改
- [x] **测试**——`tests/test_eval_completeness.py` 7 条 + `tests/test_v1203_audit_fixes.py` 2 条；两文件合计 **22 passed**；全量数字见测试计划 §17.3
- [x] **文档**——实验报告 §10、测试计划 §17、测试用例 §41、LLD §6.13、功能规格 FR-018/FR-040、交接 §51

## 第三十五阶段：结构化切分重建（v1.23.0，2026-11-06）✅ 已完成

> 口径：根因修复，不为过测试改数据；`data/` 源文件一个字不动；指标下降如实报。

- [x] **结构化切分**——`src/document/structured_splitter.py`：按标题层级建 section（不跨标题合并）；表格整块转结构化文本（2 列 `- 首列：次列` / 多列 `- 列名：值；…`）；列表、代码块整块保留；仅超长段按语义边界细切
- [x] **配置化**——`split_child_target_chars=150` / `split_child_max_chars=200` / `split_child_overlap_chars=0` / `split_min_child_chars=100` / `split_table_as_text=true` / `parent_expansion_enabled=true` / `structured_split_enabled=true`
- [x] **父子块**——子块检索 + 父块 `parent_content` 喂模型；`expand_to_parent` 只替换正文，条数与顺序不变；引用仍指向子块 `source + section + chunk_index`
- [x] **三库重建**——`kb_collection` 28→**45**、`kb_FAQ_hezk` 2→**2**、`kb_clarify_demo` 4→**6**；新增 `data/.kbignore` 排除测试种子与 FAQ 种子
- [x] **改前基线**——`docs/审查-review/v1.23.0-structured-split/baseline-eval-v2.json`（28 块 / 阈值 0.50）：命中率 0.940299、拒答 0.954545、Top-1 0.985075、MRR 0.992537、覆盖率 0.875
- [x] **改后复测**——同题集 89 题同模型：命中率 **0.970149**、拒答 **0.954545**、Top-1 **0.985075**、MRR **0.992537**、覆盖率 **0.666667**
- [x] **关键题**——28 FAIL→PASS（0.4577）；62 PASS（0.4356，0.50 下会 FAIL）；47 仍 FAIL（0.2764）；61 Top-1 已到正确节 `ATS#10` 但 0.0824 仍 FAIL
- [x] **阈值重标**——`rerank_refuse_threshold` 0.50→**0.39**（负样本主体上界 0.3335 / 正样本低尾 0.4356 的中点）；`citation_min_score_ratio=1.0`、`hybrid_candidate_k=16`、`rrf_k=60` 维持并附扫描依据
- [x] **诚实失败项**——47/61 仍 FAIL、覆盖率下降 0.875→0.666667、62 分数余量变小、66 Top-1 由对变错（靠节排名 2 通过）
- [x] **测试**——全量 pytest **366 passed / 18 skipped**（273.90s）；`npm run build` 退出码 0（11.18s）；E2E **18 passed**（53.62s）
- [x] **文档**——功能规格 §12.4、LLD §6.14.11、测试计划 §18、测试用例 §42、交接 §52、经验仓库新增 1 篇
- [x] **未动**——V-01 口径、v1.20.4 脏源过滤、v1.21.0 clarify 行为、v1.22.0 评测集接口口径

## 进度追踪

| 里程碑 | 状态 | 完成时间 | 版本 |
|--------|------|---------|------|
| 第一阶段 选题与框架 | ✅ | 10-19 | v0.1.x |
| 第二阶段 设计文档链 | ✅ | 10-19 | v0.2.x |
| 第三阶段 核心 16 项 | ✅ | 10-19 | v0.3.0 |
| 检索升级+幻觉实验（提前） | ✅ | 10-20 | v0.4.0 |
| 架构文档扩版+全量审计 | ✅ | 10-20 | v0.4.1 |
| 审计落库+会话历史+查询改写 | ✅ | 10-20 | v0.4.4 |
| 工具调用+MCP+完整降级链路 | ✅ | 10-20 | v0.4.5 |
| 认证+RBAC+文档可见性 | ✅ | 10-21 | v0.4.6 |
| 配置管理+知识库空间+日志管理 | ✅ | 10-21 | v0.4.7 |
| Web 前端（FR-030~033，UI 拍板后） | ✅ | 10-21 | v0.5.0 |
| Web 前端双端拆分（管理端四节 + 活动栏 + 双主题） | ✅ | 10-21 | v0.5.2 |
| **前端企业级改版（设计系统 + 统一侧边栏 + 浅色主题 + 注册安全 + 会话管理）** | ✅ | 10-22 | **v0.6.0** |
| **前端精修（设计令牌统一 + 全局布局框架 + 逐页精修 + 操作反馈）** | ✅ | 10-22 | **v0.7.0** |
| **前端第三轮精修（组件风格统一 + 信息层级 + 卡片化 + 文字可读性 + JWT 登录态）** | ✅ | 10-22 | **v0.8.0** |
| **WeKnora 对齐连续迭代（模型管理 / 智能体 / @知识库 / 附件 / 文件夹与切片 / 任务中心 / Wiki 图谱 / 企业级配置 / 行为差异化 / 配置联动 / 模型配置校验）** | ✅ | 10-24 | v1.3 → v1.8.5 |
| **知识库空间文档管理 + 问答检索参数面板** | ✅ | 10-24 | **v1.9** |
| **知识库未命中自动联网 + 回答来源可辨** | ✅ | 10-24 | **v1.9.1** |
| **口语日期检索规范化 + 默认链路联网** | ✅ | 10-24 | **v1.9.2** |
| **联网召回质量升级（检索深度 + 摘要优先 + 数据口径）** | ✅ | 10-24 | **v1.9.3** |
| **修复覆盖面专项验证 + 数据分析师真实取数（get_doc_stats）** | ✅ | 10-24 | **v1.9.4** |
| **Text2SQL 只读查询 + 按类型拆分块数 + 有界多轮 ReAct（query_db）** | ✅ | 10-25 | **v1.9.5** |
| **检索召回宽度修正 + 文档统计口径对齐向量库** | ✅ | 10-25 | **v1.9.6** |
| **会话明细归属校验 + 文档归类目标校验 + Tavily 联网实测** | ✅ | 10-25 | **v1.9.7** |
| **无效 @ 引用显式 400 + 附件来源标注 + chatStream 错误回调** | ✅ | 10-25 | **v1.9.8** |
| **附件强制作答丢弃低分检索噪声** | ✅ | 10-25 | **v1.9.9** |
| **复刻 WeKnora 三期（标题自动生成 / 用量统计 / 会话分叉 / 内容搜索）** | ✅ | 10-25 | **v1.10.0** |
| **复刻 WeKnora 四期（切分预览 / 切片问题生成 / 摘要标签 / 类型预设）** | ✅ | 10-25 | **v1.11.0** |
| **复刻 WeKnora 五期（自动化任务 / 通知中心 / 会话收藏 / 追问推荐）** | ✅ | 10-25 | **v1.12.0** |
| **全量对齐·集成中心一期（MCP 服务注册中心 / 联网搜索提供商）** | ✅ | 10-25 | **v1.13.0** |
| **全量对齐·UI 复刻一期（设计令牌 / 登录页 / 对话欢迎态）** | ✅ | 10-25 | **v1.14.0** |
| **全量对齐·UI 复刻二期（知识库页 / 智能体页 / Onboarding）** | ✅ | 10-25 | **v1.15.0** |
| **全量对齐·知识库语义搜索（knowledge-search）** | ✅ | 10-25 | **v1.16.0** |
| **全量对齐·多知识库注册表 + KB 类型** | ✅ | 10-25 | **v1.17.0** |
| **全量对齐·FAQ 直答 + 对话 KB 选择收尾** | ✅ | 10-26 | **v1.18.0** |
| **全量对齐·对话细节四件（REA 对照审计）** | ✅ | 10-26 | **v1.18.1** |
| **全量对齐·引用 UI 复刻（REA 提取语义）** | ✅ | 10-26 | **v1.18.2** |
| **会话管理收尾 + 引用细节两件** | ✅ | 10-26 | **v1.18.3** |
| **FR-013 追问澄清（方案 B：条件触发 + 降级附注）** | ✅ | 11-06 | **v1.21.0** |
| **FR-039 评测集管理界面化（8 接口 + 工具箱第三页签）** | ✅ | 11-06 | **v1.22.0** |
| **标签取证 + 必需块覆盖率 + V-01 补 88 号** | ✅ | 11-06 | **v1.22.1** |
| **结构化切分重建（标题分节 + 表格整块 + 父子块溯源）** | ✅ | 11-06 | **v1.23.0** |
| **时效锚词分话题 + get_weather 真实数据源（Open-Meteo）** | ✅ | 11-06 | **v1.23.1** |
| **双覆盖率 + 表格重排补偿 + 拒答多信号合议** | ✅ | 11-06 | **v1.24.0** |
| 论文初稿（等模板） | ⬜ | 12-25 截止 | - |

---

## 遇到的问题

| 问题 | 解决方案 | 状态 |
|------|---------|------|
| 域外底噪致拒答失效 | 块头前缀 + FAQ 化 + 阈值定稿（v0.3.0）；根治：混合检索 + Cross-Encoder（v0.4.0） | ✅ 已沉淀经验仓库 |
| LangGraph 节点 config 注入失效（audit_node TypeError） | 节点第二参数必须字面命名 `config` 且注解 `RunnableConfig`；避闭包遮蔽用预取变量而非改参数名 | ✅ 已沉淀经验仓库 |
| 文档滞后于代码（v0.4.0 架构/HLD/接口/测试计划/README 漏更新） | 2026-10-20 全量一致性审计并修复，此后每次优化必须联动更新文档 + README | ✅ 本轮修复 |
| MCP 工具 async-only 直接 invoke 抛 NotImplementedError | invoke_tool 统一驱动：asyncio.run(ainvoke) + content blocks 提取 text；另 MultiServerMCPClient 0.3.2 不再支持 async with | ✅ 已沉淀经验仓库 |
| PowerShell 5.1 配置文件 BOM 致 json.load 报错 | load_config 改用 utf-8-sig 读取（Set-Content -Encoding UTF8 必写 BOM） | ✅ 已沉淀经验仓库 |
| langchain-chroma 过滤参数名为 filter 而非 where | similarity_search_with_score 用 filter 传 Chroma where 语法（传 where 与底层冲突 multiple values） | ✅ 已沉淀经验仓库 |
| INSERT OR IGNORE 幂等失效 | OR IGNORE 依赖唯一约束——doc_visibility 加 (source, role) UNIQUE INDEX，否则重复映射堆积 rowcount 恒 1 | ✅ 已沉淀经验仓库 |
| logging 模块级初始化 + _configured 缓存 → agent 路由/降级日志只进控制台不落文件（FR-037 缺口） | get_logger 语义分离「首配」与「补挂」（baseFilename 幂等）+ _init_logs 名单对齐实际 8 个 logger 名 + 原生 getLogger 统一改 get_logger | ✅ 已沉淀经验仓库 |
| Streamlit `url_path` 不支持嵌套（`admin/docs` 抛 APIException + 整页白屏） | 改单段前缀 `admin_docs` / `admin_users` / `admin_spaces` / `admin_logs`（GitHub #8971） | ✅ 已沉淀经验仓库 |
| `st.page_link` 无 key 参数 + 渲染为 `<a>` 而非 `<button>` | 退化分支才用 key；CSS 用 `[data-testid="stIconMaterial"]` 命中图标，文字标签用 CSS 隐藏只留图标 | ✅ 已沉淀经验仓库 |
| CSS `:first-child` / `:nth-child` 误伤页面内嵌套 columns（主列被压成 44px） | 改用**标记类**定位（`.rail-brand` / `.sb-brand`），不用位置选择器 | ✅ 已沉淀经验仓库 |
| 浅色主题下原生组件残留深色（聊天输入框描边 / rail 图标撞色） | 同步 `st.context.theme`（base + primary + 背景色）+ 两层容器都覆写 + icon `color: inherit` | ✅ 已沉淀经验仓库 |
| **【安全】注册页可自助注册 admin**（v0.6.0 修复） | 移除注册页角色下拉框；Web 层固定 `role="employee"`；角色分配收归管理端；测试从 UI/库/源码三侧夹击防回归 | ✅ 已沉淀经验仓库 |
| **Streamlit button 嵌在 tooltip 容器内**（v0.6.0） | `.stButton > button` 选不中——用后代选择器 `.stButton button`，且浅色主题下必须显式覆写默认/hover/disabled 三态 | ✅ 已沉淀经验仓库 |
| **Streamlit 图标/文字硬编码色在浅色主题下隐形**（v0.6.0） | `* { color: inherit !important }` 覆盖**每一层**后代（`inherit` 取父元素计算值，父层硬编码则无效） | ✅ 已沉淀经验仓库 |
| **HTML 标签包不住 Streamlit 组件**（v0.6.0） | `st.markdown("<div>")` 里的 widget 不会被包进去（标签丢弃、内容错位）——markdown 只画纯装饰，组件样式用 CSS 选择器作用于容器 | ✅ 已沉淀经验仓库 |
| **流式生成与 rerun 顺序颠倒**（v0.6.0） | 生成逻辑必须在布局渲染**之前**跑完一轮，否则「生成中」态先渲染、真流式跑到末尾，用户看到永远停不下来 | ✅ 已沉淀经验仓库 |
| **Streamlit 组件不可被 HTML 包裹 → 用 container key 拿钩子**（v0.7.0） | `st.markdown("<div>")` 里的 widget 不会被包进去（标签丢弃、widget 掉出容器）——需要「一整块」定位时用 `st.container(key="topbar")` / `st.container(key="login_card")` 拿 `.st-key-*` 钩子，再用 CSS 定位 | ✅ 已沉淀经验仓库 |
| **`stHeader` 遮挡自绘 fixed 顶栏**（v0.7.0） | Streamlit 自带 header 是 fixed 顶层元素，会盖住自绘顶栏导致按钮点不动 → `z-index: 10` + `pointer-events: none`（含其子元素），自绘顶栏 `z-index: 9999` | ✅ 已沉淀经验仓库 |
| **表格列对齐必须同权重 `st.columns`**（v0.7.0） | 表头与数据行用**同一套列权重**——Streamlit 两侧按同一 flex 公式算列宽，天然严格对齐；不得用 HTML `<table>` 与 `st.columns` 混排 | ✅ 已沉淀经验仓库 |
| **`st.markdown` 里的 `<script>` 不执行**（v0.8.0） | Streamlit 用 `innerHTML` 插入 markdown，`innerHTML` 插入的 `<script>` **不会执行**——DOM 里有脚本文本但 `window.__x` 是 `undefined`；**交互入口必须原生 `st.button`，视觉状态由 server 端 class（`st.container(key=...)` → `.st-key-*`）驱动** | ✅ 已沉淀经验仓库 |
| **隐藏面拦截点击**（v0.8.0） | CSS 绝对定位叠放两个元素时，隐藏的那个虽 `visibility: hidden`，但**父容器仍占满整卡**会拦截点击 → 隐藏面必须**同时** `pointer-events: none`，并用 `:has()` 选中对应 wrapper | ✅ 已沉淀经验仓库 |
| **3D 翻转的 DOM 层级与 wrapper 定位**（v0.8.0） | 正反两面**各自在一个 `stLayoutWrapper` 里**（`flip_card` 的两个子节点都是 wrapper，各包一个 `st-key-flip_front/_back`）→ 不能用「一个 `<div>` 装两面」，只能**绝对定位叠放**（`inset: 0`）再各自 `rotateY` | ✅ 已沉淀经验仓库 |
| **输入框外壳自带黑底**（v0.8.0） | Streamlit 的 `stTextInputRootElement` **自带深色底 `rgb(22,24,27)`**——浅色主题下密码框「眼睛」周围是黑块 → 显式覆写为 `var(--panel)`，眼睛按钮改**内嵌透明** | ✅ 已沉淀经验仓库 |
| **历史遗留 `<script>` 静默失效**（v0.8.0） | v0.6.0/v0.7.0 期间写的 `<script>` **从来没执行过**（浏览器实测 `window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）——快捷键 / 查看原文 / 侧栏折叠三处全是死代码，**用户以为能用、实际点了没反应且不报错** → 「查看原文」改原生 `<a>`、侧栏折叠改服务端 `<style>`、快捷键明确暂缓 | ✅ 已沉淀经验仓库 |

---

## 版本记录 v1.25.0（2026-11-06）：61 号根因诊断 + 拒答去词表化可行性

- [x] 61 号逐层取证（向量/BM25/RRF/rerank/同节块/逐词/问法敏感性）→ 判定 **(d) reranker 措辞校准边界**，不修代码
- [x] 构造 67 正向 + 22 原负向 + 12 词表外远域 + 10 词表外近域测试面
- [x] 三套判据对比（现状 / 纯通用覆盖率 / 词表∪通用信号）→ **零误伤点召回 0/10，硬门槛不达标**
- [x] 结论：**无法去词表化**，不改 `src/guard/refuse.py`，能力边界写入 README
- [x] 报告落盘：`docs/审查-review/v1.25.0-issue61/report.md`、`docs/审查-review/v1.25.0-refuse-generic/report.md`
- [x] 回归：pytest 421 passed / 18 skipped（198.65s）；`npm run build` 1.15s；E2E 18 passed（38.06s）

## 版本记录 v1.26.0（2026-11-06）：知识库查询改写门禁（FR-048）

- [x] 先定判据再跑：硬门槛「负向 22 零新增放行 + 正向零新增误伤」、主指标 61 跨阈/正向命中/同义鲁棒性、成本上限 50%（`docs/审查-review/v1.26.0-query-rewrite/design.md`）
- [x] A/B/C/D 四组对照（109 题 × 4 组，逐题原始分数落 `raw.json`）
- [x] 判定：B 过门槛且代价最小；C 门槛同 B 但 p95 +293% 不采纳；D 负向 15/22 淘汰（放行 N72/N77/N78/N79/N81）
- [x] 落地 B + 门禁：仅基础检索拒答时改写；插入点在 V-01 / 严格库 / mixed 转 web / 检索恒空 / clarify 之后；`@mention` 与附件豁免
- [x] 新增 `src/qa/query_expand.py`、`tests/test_v1260_query_expand.py`（14 passed）；`src/agent/graph.py`、`src/eval/metrics.py`、`src/config.py` 接入
- [x] 实测：61 号 0.0843→0.8198；89 题正向 100%、负向 22/22；同义跨阈 4/10→8/10；81 号仍 `scope_miss`
- [x] 成本：单条扩展 p50 1.00→2.03s（+103%）、p95 1.31→2.32s、+230 tokens；触发面仅 23/89 题，整体约 +26%，采纳并明示
- [x] 回归：pytest **458 passed / 0 failed**（256.07s）；`npm run build` 1.13s；E2E **18 passed**（41.14s）
- [x] 文档同步：功能规格 §13（FR-048）、LLD §6.19、测试计划 §23、测试用例 §47、README、交接 §57

## 版本记录 v1.28.0（2026-11-06）：全链路分段计时 + 工程完备性

- [x] **先观测**：`src/obs/timing.py`（contextvars + JSONL + p50/p95/max），七段埋点（rewrite/expand/retrieve/fuse/rerank/answerability/generate）
- [x] 查询接口：`GET /api/timings`、`/api/timings/stats`、`/api/timings/{request_id}`（admin）；开关 `timing_enabled`
- [x] 耗时剖面实测（89 题）：plain n=66 最大段 rerank 745.77ms（54.1%）；expand n=23 扩展段 1778.15ms，总耗时 +100.5%
- [x] 真实问答剖面（chat kb n=8）：最大段 generate 1618ms（34.6%），rerank 786.7ms（16.8%）
- [x] 多轮改写实测：p50 894.7ms / p95 1382.8ms / mean 956.8ms（n=6）
- [x] 扩展延迟复测（客户端复用 + max_tokens=128）：配对差值均值 −11.0ms，p50 959.4→954.6ms → **压不动**，原因定位为上游解码 + 第二次重排
- [x] 评测异步化：`POST /api/eval-sets/{id}/run-async` + `GET /api/eval-tasks[/{id}]`；线程池 + TTL；同步接口保留
- [x] 异步一致性对照：sync-A / sync-B / async 三跑 `1.0 / 1.0 / 89`；逐题判定 89/89 一致；唯一 `kept` ±1 用同题 6 次重复检索复现（floor=0.39 边界）
- [x] Docker：后端 Dockerfile + 前端 Dockerfile/nginx.conf + compose + .dockerignore ×2；密钥运行时注入
- [x] CI：`.github/workflows/ci.yml` + 本地 `scripts/ci.ps1`
- [x] 启动期配置校验：`ConfigError` + `validate_config`，`main.py` 与 `api/app.py` lifespan 均在启动前校验
- [x] 硬约束复核：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15（与 v1.27.0 一致）
- [x] 文档同步：功能规格 §15（FR-049~052）、LLD §7、测试计划 §24、测试用例 §48、README（部署/观测）、交接文档、经验仓库
- [x] 证据落盘：`docs/审查-review/v1.28.0-timing/`（profile.md / async.md / *.json / *.jsonl / docker 日志）

## 版本记录 v1.31.1（2026-11-08）：语料口径定稿 + 检索双通道 + HNSW 索引回放

- [x] 语料口径书面化：`data/` 纳入 `.md/.txt/.docx`，排除 2 测试种子 + `faq.md` + 2 SHA256 重复 + 9 非文档后缀；实测 **124 sources / 2532 blocks**，不凑 133
- [x] 排除清单路径级落档（数据库设计 §6.2，两对重复给出 SHA256）
- [x] 重建索引步骤落档（数据库设计 §6.4，含 `HNSW_METADATA` 绕坑说明）
- [x] `chromadb==1.5.9` 锁死 + 升级重测注释
- [x] HNSW 根因定位：`max_seq_id=None` / `id_to_seq_id` 为空，非并发 / 非旧索引 / 非 embedder 时序；坏段无损重建 2532 块
- [x] 检索双通道：#33 正确块 top1（0.8189）、#47 正确块 top1（0.9720）
- [x] 四条基线：正向 **65/67 → 67/67**、负向 22/22、H 9/10、L 14/15
- [x] 文档同步：功能规格 §19、LLD §11、测试用例 §54、交接 §64、README 版本历史、数据库设计 §6、README 语料说明、本 TodoList
- [x] 审查报告：`docs/审查-review/v1.31.1-hnsw-replay/report.md`
- [x] 全量 pytest / build / E2E：随 v1.32.0 收口段执行（492 passed / 29 skipped、build 11.00 s、E2E 29 passed）

## 版本记录 v1.32.0（2026-11-08）：TTFT 优化三项验证（1 保留 / 2 撤回）

- [x] 优化 1 保留：高置信 B 类跳过可答性判定（clarify 之后、`judge_answerability` 之前），`src/eval/metrics.py` 同口径镜像
- [x] 规则客观化：≤40 字 + B 类问法 + 无 A/C 类事实槽 + top1≥0.80 + 主实体命中证据
- [x] 误判核验：12 基准题跳过 6/12；H 0/10、L 0/15 跳过（收紧 A 类槽位前 L 误跳 4 题）
- [x] TTFT（交错 A/B，每变体 n=22）：skip p50/p95 **4353.9/4898.1 ms** vs noskip **4449.2/5780.1 ms**；判定调用 22 → 14
- [x] 四条基线：v2 正向 67/67、负向 22/22、H 9/10、L 14/15（与 v1.31.1 一致）
- [x] 优化 2 撤回：重排候选 32 → 16 省约 175 ms，但正向 64/67、L 13/15 → `RERANK_CANDIDATE_FACTOR` 保持 2
- [x] 优化 3 撤回：探针 BM25 召回 4.5 ms / 向量化 136 ms，并行 A/B −34 ms、缓存 TTFT p50 −1.7 ms → 代码移除
- [x] 全量回归：pytest 492 passed / 29 skipped（281.91 s）、前端 build 通过、E2E 29 passed（60.71 s，跑完停服务）
- [x] 文档同步：功能规格 §20、LLD §12、测试用例 §55、交接 §65、README 版本历史、数据库设计 §6.5、审查报告 `docs/审查-review/v1.32.0-ttft/`、本 TodoList
- [x] 临时脚本与临时数据集清理（`logs/_tmp_*.py`），证据日志保留且被 `logs/` 整体 gitignore

## 版本记录 v1.33.0（2026-11-08）：BM25 索引缓存（TTFT 优化第二步）

- [x] 问题证据复核：短问法每请求 `_build_bm25` 2 次（主 2742 ms + 标题 2818 ms）；旧键 `(id(docs), len(docs))` 3 次同路径请求**零命中**，且存在 `id()` 地址复用误命中旧语料风险
- [x] 实现：`src/retrieval/hybrid.py` 新增 `bm25_main` / `bm25_title` / `glossary` 进程内缓存；键 = `(kind, collection 名, 文档数, sorted(visible), top_k, 分词签名, blake2b-128 语料指纹)`，**彻底移除 `id()`**
- [x] 开关与上限：`BM25_CACHE_ENABLED`（默认 1）、`BM25_CACHE_MAX_ENTRIES`（默认 6，最小 1，LRU）；关闭后与 v1.32.0 行为逐字节等价
- [x] 失效：`build_index` / `add_documents` / `delete_by_source` / `reset_collection` / `update_chunk` 主动 `invalidate_bm25_cache`；切库 / visible / 跨进程写入靠键天然变化
- [x] 新增 `tests/test_bm25_cache.py` 6 条：冷启动命中、入库可见、删除不可见、切库/visible 不串库、开关输出等价、2 查询 + 1 入库并发交错 → **6 passed**
- [x] 真实 HTTP/SSE TTFT（N=12/组，预热 1，开/关交替，无剔除）：短问法 p50 **3794.6 vs 8131.8 ms（−4337.2）**；长问法 p50 **3660.6 vs 5249.1 ms（−1588.5）**
- [x] 四条基线开/关一致：正向 67/67、负向 22/22、H 9/10、L 14/15
- [x] 内存：`tracemalloc` 主 12.6 MB + 标题 17.0 MB；服务器 RSS **525.0 vs 452.4 MB**（+72.6）；指纹 52–61 ms/次
- [x] 全量回归：pytest **498 passed / 29 skipped**（401.27 s）、前端 build 退出码 0、E2E **29 passed**（81.53 s，跑完停服务）
- [x] 文档同步：功能规格 §21、LLD §13、测试用例 §56、交接 §66、README 版本历史、审查报告 `docs/审查-review/v1.33.0-bm25-cache/report.md`、本 TodoList；数据库设计不涉及
- [x] 未做（授权边界）：`load_corpus` 复用、图实例复用、`embed_query` LRU、rerank 候选数调参；拒答阈值 / 判据 / 题集 / 数据集未改


## 版本记录 v1.33.1（2026-11-08）：尾巴修复 + 全量回归

- [x] 修复一：空语料崩溃——`src/retrieval/hybrid.py` 新增 `_EmptyBM25Retriever`，`_build_bm25([])` 早返回占位检索器（`invoke` 恒 `[]`），知识库删到 0 块**不抛异常、不 500**
- [x] 空库链路确认：`load_corpus==[]` → 检索空 → `rerank([])==[]` → `classify_node` 重试仍空 → **拒答**（`REFUSAL_MESSAGE`、无引用）；**不进入** `judge_answerability`，不存在静默「能答」
- [x] 修复二：E2E 颜色断言——`tests/e2e/test_frontend_p2.py` 新增 `_hex6()`（三位/六位等价、大小写归一），**修在测试侧**，产品前端零改动
- [x] 新增测试：`tests/test_bm25_cache.py` +2（空语料 + 缓存开启、删到 0 文档后提问）→ 该文件 **8 passed**
- [x] 空库探针（`logs/_empty_kb_probe.py`）：`corpus_size=0`、`route=refuse`、标准拒答文案、`citations=None`
- [x] E2E 双端同一份断言：dist（8000 静态托管）**29 passed**（81.45 s）、dev（Vite 5173）**29 passed**（93.28 s）
- [x] 四条基线开/关一致：正向 67/67、负向 22/22、H 9/10、**L 13/15（红灯）**；L 失败为「元数据字段名」0.7461 与「块大小 800→600 依据指标」0.9874（后者 v1.33.0 同题同失败）
- [x] 红灯取证：同证据连跑 `judge_answerability` 5 次 = True/False/False/True/True，检索分数与 v1.33.0 逐位一致 → 判定模型抖动；按纪律未调阈值/判据
- [x] 冒烟对话开/关：route（kb / web）、rerank 分（0.9903035759925842）、引用来源一致；措辞差异来自生成模型非确定性
- [x] 全量回归：pytest **500 passed / 29 skipped / 0 failed**（418.97 s）、前端 build 退出码 0、E2E dist/dev 各 29 passed；跑完 8000/8001/5173 全停、端口已释放
- [x] 文档同步：功能规格 §22、LLD §14、测试用例 §57、交接 §67、README 版本历史、审查报告 `docs/审查-review/v1.33.1-fixup/report.md`、本 TodoList；数据库设计不涉及
- [x] 未验证：多 worker / 多副本部署下的空语料路径（本轮不碰 Docker、不动部署）；可答性判定稳定性治理（不在授权范围）


## 版本记录 v1.34.0（2026-11-09）：判据收紧窄规则（H3 / L11，默认关闭）

- [x] 新增 `NARROW_RULES`（3 条）+ `judge_system_prompt(cfg)`：文档字数总量题必须有明确总量陈述（文件大小/分块数/条目数不算）；「依据的指标是什么」题必须写出具体指标名称（「经评测调优」/机制解释不算）；问某指标取值必须给出明确数值（仅出现名称不算）
- [x] 开关 `ANSWERABILITY_NARROW_RULES`（`Config.answerability_narrow_rules`，默认 `False`）；关闭时提示词对象与 v1.33.2 相同，逐字节等价
- [x] 未改 `rerank_refuse_threshold=0.39`、未加投票、未改题面/标注/检索参数、未动高置信跳过分支
- [x] 四条基线开/关逐题比对：仅 **H3、L11** 两题 FAIL→PASS；v2 89 题零变化
  - 关闭：正向 67/67、负向 22/22、H 9/10、L 14/15
  - 开启：正向 67/67、负向 22/22、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**
- [x] 专项取证：L11 关闭 5/5 可答 → 开启 5/5 不可答（missing=具体指标名称）；H3 关闭 5/5 可答 → 开启 5/5 不可答（missing=字数总量陈述）；H3 三种问法开启后全部拒答
- [x] 回归记录：初版规则「指标名称或数值」曾把 L12 从 5/5 拒答翻成 5/5 放行，补第 3 条后恢复 5/5 拒答
- [x] 全量回归：pytest **500 passed / 29 skipped**、前端 build 退出码 0、E2E dist 29 / dev 29 passed；跑完端口已释放
- [x] 文档同步：功能规格 §23、LLD §15、测试用例 §58、交接 §69、README 版本历史、审查报告 `docs/审查-review/v1.34.0-answerability-narrow/report.md`、本 TodoList
- [x] 未验证：L9 抖动未治理；仅 Qwen2.5-14B 实测；H3 只测 3 种问法；线上 TTFT 未统计；语料侧「字数」元数据未补


## 版本记录 v1.34.1（2026-11-09）：窄规则默认开启 + 默认态四条基线

- [x] 默认值变更：`Config.answerability_narrow_rules` **`False → True`**；`.env.example` 说明块写明默认开启与 `ANSWERABILITY_NARROW_RULES=0` 回退；env 解析逻辑未改
- [x] 关闭态逐字节等价复跑：`judge_system_prompt(关闭 cfg) is JUDGE_SYSTEM_PROMPT` 为 True；默认态与 `env=0` 两种方式均验证（672 字符）
- [x] 默认生效证据 ①：默认 cfg `answerability_narrow_rules=True`、开启态提示词 1069 字符
- [x] 默认生效证据 ②：真实服务日志 `判定提示词：1069 字符（narrow_rules=True）`；`=0` 启动为 `672 字符（narrow_rules=False）`（`judge_answerability` 新增短日志行）
- [x] 默认生效证据 ③：真实 HTTP/SSE 冒烟——L11 `route=refuse`（2/2、0 引用）；H3 `route=web`（2/2，正文「资料未给出字数」）；POS1/POS4 `kb`（0.9999 / 0.9002，未误拒）；POS2 `clarify`（开关前后一致）；POS3 弱检索边界（两态均未给出答案）
- [x] 默认态四条基线（不设环境变量）：v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**；与 v1.33.2 关闭态逐题 diff **仅 H3、L11 FAIL→PASS**
- [x] 延迟 / token（默认态 25 次判定）：均值 **678.5 ms / 1177.6 token**（关闭 467.4 / 901.6；上一轮开启态 573 / 1121，+18.4% / +5.0%；含 1 次 4372 ms 离群）
- [x] 全量回归：pytest **500 passed / 29 skipped**（312.41 s）、前端 build 退出码 0、E2E **dist 29 passed**（56.99 s）/ **dev 29 passed**（56.63 s）；跑完 8000/8001/5173 端口已释放
- [x] 口径统一：所有「四条基线」表述改默认态口径，L 一律 **14–15/15（区间，受 L9 判定抖动影响）**（README 顶部/版本历史、交接 §69/§70、功能规格 §23、LLD §15、测试用例 §58/§59）
- [x] 未改：阈值 0.39、投票、题面/标注、检索参数、规则文本
- [x] 报告：`docs/审查-review/v1.34.1-default-on/report.md`


## 版本记录 v1.35.0（2026-11-09）：移除 Docker 部署形态，本地一键启动替代

- [x] 先建替代：`scripts/start-local.ps1`（UTF-8 with BOM）——`.env`/系统环境变量密钥检查（模板占位值视为未配置）→ 端口占用检查 → `npm run build` → `Start-Process` 起 `uvicorn api.app:app --app-dir src`（默认 `127.0.0.1:8000`）→ 轮询 `/api/health` 至就绪；`-Port` / `-SkipBuild` / `-Stop` / `-Logs`；日志 `logs/local-server.out.log` / `.err.log`、PID `logs/local-server.pid`
- [x] 冷启动实测（删除前）：首页 `GET /` 200 + Vue 挂载点；`/api/health` 200；`e2e_admin` 登录 → `POST /api/chat` SSE **187 token** + `final`（route=kb、2 引用、score 0.99986）；`-Stop` 后端口释放
- [x] 删除 6 个容器部署文件：根 `Dockerfile`、`docker-compose.yml`、`.dockerignore`；`frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf`（三者仅服务容器，本地路径未复用）
- [x] 全仓 `grep -ri docker`（排除 `.git`/`node_modules`/`docs/审查-review`/`logs`）：`src/`、`tests/`、CI、配置 **0 命中**；剩余命中＝`data/经验仓库/**` 知识库语料（Docker 技术文档，属检索数据，禁改）+ `docs/审查-review/**` 历史留痕（不改）
- [x] CI 核对：`.github/workflows/ci.yml` 与 `scripts/ci.ps1` 本就无 docker build/push 步骤，无需改动；YAML 静态校验通过
- [x] `.gitignore`：无 docker 相关条目，未改
- [x] 删除后从零复验：再次执行 `scripts\start-local.ps1` → 首页 200、health 200、登录 + SSE 问答（token + final）全部通过；`-Stop` 释放端口
- [x] 全量回归：pytest 全量、前端 build、E2E dist（8000）+ dev（5173）各一遍；未删任何用例（TC-051-12/13/16 改用本地构建/脚本口径）
- [x] 四条基线：`git diff -- src` 为空 → 按用户规则免于重跑；口径沿用 v1.34.1 默认态 67/67、22/22、10/10、14–15/15
- [x] 文档同步：README（快速开始 8c + 顶部版本 + 版本历史）、SRS §1.2/FR-052、架构 §4.1、功能规格 §15.2 验收 + §15.4、LLD §7.4/§7.5、测试计划 §25.3/§25.5、测试用例 TC-051/TC-054、交接 §62.5 + §71、本 TodoList
- [x] 历史留痕：`docs/审查-review/**` 保留原文；README 与交接注明「历史报告中的容器部署记录已随 v1.35.0 移除部署形态，仅作历史留痕」
- [x] 未改：`src/`、`tests/`、`data/`、阈值 0.39、投票、题面/标注、检索参数、判定规则文本
- [x] 报告：`docs/审查-review/v1.35.0-remove-docker/report.md`（含 git 找回方法）
- [x] 风险/未验证：唯一部署路径变为脚本、无容器隔离；未提供 `.sh`（Windows 主路径优先）；仅 Windows PowerShell 5.1 实测

## 版本记录 v1.37.0（2026-11-09）：联网兜底总开关 + 关闭态落点与代价实测

- [x] 配置项：`src/config.py` 新增 `web_fallback_enabled: bool = True`；env `WEB_FALLBACK_ENABLED`（`1/true/yes/on` 开、`0/false/no/off` 关）；`.env.example` 新增说明块（默认行为 / 关闭方式 / 落点顺序 / 代价 / 不受影响范围）
- [x] 唯一接入点：`src/agent/graph.py::classify_node` 的 `agent_type=="hybrid" and web_enabled` 分支追加 `and config.web_fallback_enabled`；关闭时不进分支、不调用 `web_search`；显式 `agent_type=web`、`kb_enabled=False`、离线模式不受影响
- [x] 关闭态落点实测（真实 HTTP/SSE，5 题）：H3 `web→refuse`（可答性拒答文案）；C1 太阳系 `web→fallback`；C2 诺贝尔奖 `web→fallback`（均零引用 + 「不来自企业知识库」声明）；P1 快速问答 `kb` 不变；I1「我们公司今年营收目标」两态均 V-01 `refuse` 且文案一致；**无 500、无静默能答**
- [x] 默认态等价（5 题逐题对 v1.36.0）：H3/C1/C2=`web`、P1=`kb`、I1=`refuse`，route 逐题一致；web 引用条数受外部搜索结果影响（H3 4–8、C1 3–4、C2 3–4），不承诺定值
- [x] 四条基线两态（逐题 diff）：默认态 v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **15/15**；关闭态完全相同，`TOTAL changed questions (default -> closed): 0`。原因：评测 CLI 只走检索 + 判据，不消费 web 分支；H3 的 `web→refuse` 只在产品链路
- [x] 关闭的代价（写入报告 §6）：H3 类题失去联网答案改判 `refuse`；公共常识/时效题失去网页引用与实时信息；评测基线看不到变化（两态均 10/10），不得以「基线未掉」证明关闭无代价
- [x] 新增测试：`tests/test_v1370_web_fallback_switch.py` 4 函数 / 5 例（默认转 web、关闭 `route=fallback` 且 `web_search` 零调用、V-01 两态拒答 parametrize、默认值 + env 覆盖）；`tests/test_api.py` 新增关闭态不 500（SSE final `route=fallback`、`invoke_tool` 零调用）
- [x] 全量回归：pytest **506 passed / 29 skipped**（286.63 s）、前端 build 退出码 0、E2E **dist 29 passed** / **dev 29 passed**；跑完 8000/5173 已停、端口释放
- [x] E2E 首轮失败定位：`test_new_session_appears_selected_after_answer` 因 `e2e_emp` 累积 53 条会话 > 侧栏 `limit=50`，`before+1` 不可达；清理测试数据后单条通过、两遍全绿（非代码回归，前端零改动）
- [x] 文档同步：功能规格 §24（FR-059）、LLD §16、测试用例 §60（TC-062）、交接 §73、README 版本历史 + 8f-1 配置段、审查报告 `docs/审查-review/v1.37.0-web-fallback-switch/report.md`、本 TodoList
- [x] 未改：阈值 0.39、投票、题面/标注、检索参数、判定规则文本；未为「两态都满分」调其它分支
- [x] 未验证：Tavily 依赖本机 `NO_PROXY=api.tavily.com` 直连（系统代理导致 SSL EOF，属环境问题）；web 引用条数不定值；仅 Windows PowerShell 5.1 实测

## 版本记录 v1.38.0（2026-11-09）：回答来源徽标四类可辨 + `qa_record.route` 持久化

- [x] 后端最小改动（已获确认）：`src/db.py` 的 `qa_record` DDL 增可空 `route TEXT`（无默认、无索引）；`_ENRICH_COLUMNS["qa_record"]` 增 `("route","TEXT")` 走 `_ensure_columns` 幂等迁移；`save_qa_record(..., route=None)`；`get_history` SELECT 原样带出 `route`
- [x] `src/agent/graph.py::audit_node` 落库追加 `route=state["route"]`——只写已算好的路由，不参与判定、不改分支顺序
- [x] 既有 `app.db` 实测迁移：8 列 → 9 列（尾部 `route`）、行数不变、666 条旧记录全 `NULL`；迁移中发现 `idx_qa_session` 等索引条目损坏（历史强杀遗留），`integrity_check` 确认非本次引起，`REINDEX` 后 ok
- [x] 前端 `ChatView.vue`：`badgeFor(route, citations)`（引用优先）四类主徽标 + 五类零引用细分；`Msg.badge` 接口；`loadHistory` 优先 `h.route`、旧记录反推回退；`final` 事件同步赋 badge；`MainLayout.vue` 会话按钮加 `data-sid`
- [x] 纠错 4 处：`kb` 空 context 不再显示「知识库依据」；`web` 零来源不再显示「联网检索」；`fallback/direct` 统一「无知识库依据（模型通用知识）」；`tools` 明确为「工具调用 · 无知识库依据」
- [x] 真实 HTTP/SSE 四题：`route=kb/fallback/refuse/casual`，kb 4 条引用、其余 0；Playwright 历史回放 DOM 依次 `知识库依据` / `无知识库依据（模型通用知识）` / `未作答 · 知识库无相关内容` / `闲聊`
- [x] DOM 取证：8 条零引用路径逐条核对、新旧记录混排、实时/刷新一致性（casual `闲聊`/`闲聊`）
- [x] E2E 脆弱断言改为「当前 thread 在列表 + `data-active` 唯一命中」；真实数据验证：灌到 56 条（>limit 50）后列表 50 条、唯一命中、刷新仍成立，单条 **PASSED**；临时会话已清理
- [x] 新增 `tests/test_v1380_qa_route.py`（8 route 往返 / 缺省 None / 老库迁移补列且旧记录 NULL / 重复迁移幂等）
- [x] 全量回归：pytest **510 passed / 29 skipped**（309.13 s）、build 退出码 0（11.10 s，dist 9 条文案全命中）、E2E **dev 29 passed** / **dist 29 passed**；跑完 8000/5173 已停、端口释放
- [x] 四条基线（`src` 确有改动，必须重跑）：v2 **89/89**、H **10/10**、L **15/15**，与 v1.37.0 默认态逐题 `changed questions: 0 / 0 / 0`
- [x] 文档同步：功能规格 §25、LLD §17、测试用例 §61（TC-063）、**数据库设计 §3.6 + `qa_record` 表结构/DDL**、交接 §74、README 版本历史 + 评测覆盖边界、审查报告 `docs/审查-review/v1.38.0-no-citation-label/report.md`、本 TodoList
- [x] 未改：阈值 0.39、投票、题面/标注、检索参数、判定规则文本、分支顺序、生成内容
- [x] 已知限制：旧记录 `route=NULL`，旧 `fallback` 与旧 `refuse` 无法精确区分（不可恢复）；`is-casual` 无独立配色，闲聊用中性基底 + 文案/图标区分

## 经验沉淀

- [x] RAG 检索调优 → `经验仓库/01-文档-docs/AI应用开发-ai-app-dev/RAG检索质量调优-rag-retrieval-tuning.md`（含 v0.4.0 战后记）
- [x] RAG 链路分段计时与观测 → `经验仓库/01-文档-docs/AI应用开发-ai-app-dev/RAG链路分段计时与容器化-rag-observability-docker.md`（v1.28.0）
- [x] LangChain 1.x 迁移坑 → 同目录 `LangChain1x迁移坑-langchain-migration.md`
- [ ] 后续开发中新问题随时入仓库对应分类（经验仓库 = 项目模板库）
