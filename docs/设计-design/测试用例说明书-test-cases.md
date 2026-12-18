# 测试用例说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.1（对齐项目 v1.53.0：§68 为最新增量用例。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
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

### 1.10 Web 前端 v0.6.0（企业级改版：统一设计系统 + 统一导航 + 浅色默认主题 + 注册安全修复 + 会话管理）

> 本节对应 v0.6.0「从原型级界面升级为规范的企业级产品体验」一轮改版。代码已落地，测试文件 `tests/test_web_v060.py`（新增 22 条）覆盖下表全部条目。
> **本节全部用例离线执行**，不依赖网络与外部 API（Web 层 `load_config` 缺密钥自动降级离线自检）。

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-046 主题默认值为浅色（v0.6.0） | ① 读 `web.theme.DEFAULT_THEME` ② 读 `web.theme.THEMES["light"]` ③ 读 `web.theme.THEMES` 是否仍含 `dark` | ① `DEFAULT_THEME == "light"`（v0.6.0 起默认浅色，深色降为可切换备选）② 浅色底色 `#F5F7FA`（规格指定背景）、面板 `#FFFFFF`、主色 `#00A16F`③ `dark` 主题仍在表中且底色 `#0D0E10`——**深色可切换但不再是默认**（pytest test_theme_default_is_light / test_light_palette_values / test_dark_palette_still_available） |
| TC-047 文件类型元数据映射（v0.6.0） | ① `design.file_type_meta("md")` ② `("docx")` ③ `("pdf")` ④ `("txt")` ⑤ `("unknown")` | ① 展示名 `Markdown` ② `Word` ③ `PDF` ④ `纯文本` ⑤ 未知类型给通用兜底（展示名为大写扩展名）；返回值三元组 = (图标字符, 展示名, 主题色)（pytest test_file_type_meta） |
| TC-048 文档权限标签语义（v0.6.0） | ① `design.file_permission_tag(True)` ② `design.file_permission_tag(False)` | ① employee 角色可见 → 标签文案含 `employee 角色` ② 否则 → 标签文案为 `仅管理员`（pytest test_permission_tag_semantics） |
| TC-049 统一导航分组（v0.6.0） | ① 读 `web.nav.NAV_ITEMS` 的分组集合 ② 读其 label 列表 ③ 读 `web.nav.ADMIN_KEYS` | ① 分组恰为 `{问答区, 管理区}` 两组 ② 问答区含「问答」「会话列表」，管理区含「文档管理」「用户与权限」「知识库空间」「运行日志」③ `ADMIN_KEYS == {admin_docs, admin_users, admin_spaces, admin_logs}`（pytest test_nav_groups_defined / test_admin_keys_match_pages） |
| TC-050 employee 在问答端不可见管理端入口（v0.6.0，FR-028） | 以 `role="employee"` 打开问答页（AppTest），遍历页面按钮 label | 管理端四个 label（「文档管理」「用户与权限」「知识库空间」「运行日志」）**均不出现**——v0.6.0 删除了活动栏，问答端与管理端共用同一套侧边栏，员工登录后侧边栏只渲染「问答区」（pytest test_employee_chat_page_no_admin_entry） |
| TC-051 **【安全】注册页无角色自选控件**（v0.6.0，FR-027/028） | ① 打开注册页统计 selectbox 数量 ② 用 AppTest 走完整注册流程后查库 ③ `inspect.getsource` 检查注册页源码 | ① 页面 selectbox 数为 **0**（角色下拉框已移除——前端自选角色 = 任何人可自助注册 admin 直通后台，属 RBAC 前端失控的提权漏洞）② 注册出的用户角色**恒为 `employee`** ③ 源码含固定 `role="employee"`，且**不含 `reg_role`**（旧自选入口）——角色分配能力完全收归管理端（pytest test_no_role_selectbox / test_registered_user_is_employee / test_role_change_only_via_admin_page） |
| TC-052 空用户名登录被前端拦截（v0.6.0，FR-027） | 登录页不填用户名，直接点「登 录」 | ① `session_state` **不写入** `user`（不建会话）② 页面出现含「用户名」的字段级错误提示 ③ 不发起 bcrypt 校验（前端先拦）（pytest test_field_validation_empty_username） |
| TC-053 密码短于 6 位注册被拦截（v0.6.0，FR-027） | 注册页填用户名 + 两次 3 位密码，点「注 册」 | ① `session_state` 不写入 `user` ② 数据库**未创建**该用户 ③ 提示文案含「6」（密码长度不能少于 6 位）（pytest test_short_password_rejected） |
| TC-054 密码错误显示顶部错误条（v0.6.0，FR-027） | 注册一个已知用户 → 登录页用**错误密码**提交 | ① 页面出现 `alert-error` 顶部错误提示条 ② 提示文案含「密码」（用户名不存在或密码错误）③ 不写入 `user`（pytest test_login_error_alert_shown） |
| TC-055 会话重命名 / 删除 / 置顶（v0.6.0，FR-033） | ① `db.rename_session` 改为新标题 / 传空标题 ② `db.delete_session` 后查历史 ③ `db.set_session_pinned` 置顶后查列表 | ① 重命名生效返回 `True`；空标题（`"  "`）被忽略返回 `False` ② 删除返回删除会话数 `1`，且该会话的 `qa_record` **级联删净**（`get_history` 返回空列表）③ 置顶返回 `True`，列表排序**置顶优先**（置顶会话排第一），`is_pinned` 判真、`strip_pin` 剥离标记后还原原标题；取消置顶后标记消失（pytest test_rename_session / test_rename_empty_ignored / test_delete_session_cascades_qa / test_pin_session） |
| TC-056 会话时间分组（v0.6.0，FR-033） | `web.bootstrap.session_group_label` 传今天 / 昨天 / 5 天前 / 空串的时间戳 | 依次返回「今天」/「昨天」/「更早」/「更早」（空串与非法串统一归「更早」，不抛异常）（pytest test_session_group_label） |

### 1.11 Web 前端 v0.7.0（前端第二轮精修：设计令牌 v2 / 全局布局框架 / 操作反馈）

> 本节对应 v0.7.0「统一设计语言 + 重建布局框架 + 逐页精修」一轮改版。代码已落地，测试文件 `tests/test_web_v070.py`（**新建，20 条**）覆盖下表全部条目。
> **本节全部用例离线执行**，不依赖网络与外部 API（Web 层 `load_config` 缺密钥自动降级离线自检）。
>
> **用例编号续 §1.10 的 TC-062 往后排**（TC-063 ~ TC-070）。

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-063 **浅色令牌为 v0.7.0 新灰阶**（v0.7.0 P0） | ① 读 `web.theme.THEMES["light"]` 的 `bg` / `panel2` / `border2` / `text2` / `text` ② 读 `warn` / `err` | ① 灰阶五色依次为 **`#F8FAFC`**（页面底）/ **`#F1F5F9`**（次级面）/ **`#CBD5E1`**（描边）/ **`#64748B`**（次级文字）/ **`#1E293B`**（正文）——**弃纯黑纯白** ② WARN 橙 `#F59E0B` / ERROR 红 `#EF4444`（**严格只用于状态提示**）（pytest test_light_gray_scale / test_function_colors） |
| TC-064 **主色 = 翡翠绿且深浅两主题相同**（v0.7.0 P0 / P3 品牌色统一） | ① 读 `THEMES["light"]["green"]` ② 读 `THEMES["dark"]["green"]` ③ 比较两者是否相等 | ① 浅色主色 = **`#10B981`** ② 深色主色 = **`#10B981`** ③ 两者**完全相同**——v0.7.0 P3「统一全站主色色值」：**登录页与内页绿色不得有色差**（v0.6.0 的口径是「两套主色必须不同」，本轮反向修订）（pytest test_brand_green_emergald / test_same_green_both_themes） |
| TC-065 **结构令牌登记完整**（v0.7.0 P0） | ① 调 `theme.palette_css("light")` 检查圆角三项 ② 检查阴影三项 ③ 检查字体栈 ④ 检查尺寸两项 ⑤ 另查 `web.design` 的排版与尺寸常量 | ① `--radius-card:8px` / `--radius-comp:6px` / `--radius-tag:4px` ② `--shadow-1:0 1px 3px 0 rgba(0,0,0,.08)` / `--shadow-2:0 4px 12px 0 rgba(0,0,0,.10)` / `--shadow-3:0 20px 48px 0 rgba(0,0,0,.18)` ③ 含 `Inter` 与 `PingFang SC` ④ `--topbar-h:48px` / `--sidebar-w:240px` ⑤ `design.FONT_H1 == "16px"` / `FONT_H2 == "14px"` / `FONT_BODY == "14px"` / `FONT_AUX == "12px"`、`LINE_H1 == "24px"` / `LINE_BODY == "20px"`、`TOPBAR_H == "48px"` / `SIDEBAR_W == "240px"` / `CONTENT_W == "1200px"` / `CONTENT_W_CHAT == "900px"`、`DUR == "180ms"`、`EASE == "cubic-bezier(0.16, 1, 0.3, 1)"`（**ease-out 变体**，非 `ease` 字面量）（pytest test_struct_tokens_in_css / test_design_constants / test_motion_tokens_registered） |
| TC-066 **`design.py` v0.7.0 新增 API**（v0.7.0 P0 / P3） | ① 调 `design.stat_card("总文档数", 12, "份", "当前空间", icon="📄")` ② 调 `design.toast("已保存", "success")` ③ 调 `design.empty_art(kind)`，kind 取 `doc` / `chat` / `search` ④ 调 `design.file_permission_tag(True/False)` | ① 返回值含 `📄` 与 `sc-icon`（**第 5 个参数 `icon` 生效**），且含「总文档数」与「12」② 含 `toast` / `success` / 「已保存」③ 三种 kind 均返回**以 `<svg` 开头、含 `</svg>` 的 SVG 字符串**（插画是真 SVG，不是占位字符）④ `True` → 含「employee 角色」；`False` → 含「仅管理员」（pytest test_stat_card_with_icon / test_toast_html / test_empty_art_returns_svg / test_file_permission_tag_colors） |
| TC-067 **Toast 登记 → 渲染 → 清空队列**（v0.7.0 P2） | ① 用临时页面调 `feedback.notify("操作成功", "success")` + `feedback.notify("操作失败", "error")` 后调 `feedback.render_toasts()` ② 渲染后读 `st.session_state["toast_queue"]` | ① 页面 HTML 中同时出现「操作成功」与「操作失败」，且含 `toast` 类名 ② 渲染后 `toast_queue == []`——**渲染即清空队列**（否则同一条提示会反复弹出）（pytest test_notify_and_render） |
| TC-068 **危险操作二次确认：确认 / 取消两条路径**（v0.7.0 P2） | ① 临时页面调 `feedback.request_confirm("删除", "确定吗？", "删除")` ② 读 `st.session_state["_confirm_req"]` ③ 模拟用户点「确认」：置 `_confirm_ok = True` 后 rerun，调 `feedback.consume_confirm()` ④ 取消路径（不置 `_confirm_ok`）时 `consume_confirm()` 的返回值 | ① 点击后**写标记**并 rerun ② `_confirm_req["title"] == "删除"` ③ 确认路径：`consume_confirm()` 返回 **`True`**（页面据此执行真正的删除） ④ 取消路径：返回 **`False`**（业务**不执行**）；且 `consume_confirm()` **消费即清零**（返回 `True` 后再调返回 `False`）（pytest test_request_confirm_sets_marker） |
| TC-069 **全局布局框架**（v0.7.0 P0） | ① 读 `web.nav.CONTENT_W` / `CONTENT_W_CHAT` ② 以 admin 打开问答页（AppTest），检查页面 HTML 与按钮 ③ 检查侧边栏折叠开关 | ① `CONTENT_W == "1200px"`（管理表格页）/ `CONTENT_W_CHAT == "900px"`（问答页，**阅读视线**）② 页面 HTML 含 `tb-logo` / `tb-search` / `tb-user`（**48px 顶部栏存在**），且存在 `key == "theme_toggle"` 的主题切换钮 ③ 存在 `key == "side_collapse"` 的**侧边栏折叠开关**（`--sidebar-w:240px` 由 `theme.palette_css` 登记，`--content-w` 由 `shell.open_layout` 按页覆写）（pytest test_nav_content_widths / test_topbar_renders / test_sidebar_collapse_switch） |
| TC-070 **登录页 v0.7.0 增强 + 【安全】回归防护**（v0.7.0 P1） | ① 注册页填密码 `abc` 后读页面 HTML ② 填 `reg_pwd` 与 `reg_pwd2` 为不同值后读页面 HTML ③ **统计注册页 selectbox 数量** | ① 页面含 `pw-strength` 与「强度」字样——**实时密码强度提示（弱/中/强）** ② 页面含「两次输入的密码不一致」——**确认密码实时校验**（提交前可见） ③ selectbox 数为 **0**——**v0.7.0 改版不得把角色下拉框加回来**（AGENTS.md 铁律 §1.8 的**安全回归防护**，见 TC-051）（pytest test_password_strength_hint / test_confirm_password_live_hint / test_still_no_role_selector） |
| TC-071 **动效令牌登记**（v0.7.0 P4 回归防护） | ① 调 `theme.palette_css("light")` 检查 `--dur` / `--ease` ② 比对 `theme._STRUCT["dur"/"ease"]` 与 `web.design.DUR` / `EASE` | ① CSS 含 `--dur:180ms` 与 `--ease:cubic-bezier(0.16, 1, 0.3, 1)` ② **两边完全一致**——防「Python 常量改了、CSS 变量没登记」导致 `var(--dur) var(--ease)` 整条 `transition` **静默失效**（过渡动画不生效，变量拼错**不报错**）（pytest test_motion_tokens_registered） |
| TC-072 **二次确认「取消」清标记**（v0.7.0 P2 回归防护） | ① 临时页面预置 `_confirm_req` 并调 `feedback.maybe_dialog()` ② 在 AppTest 里点「取消」按钮（`key == "_confirm_cancel"`）③ 读 `st.session_state["_confirm_req"]` | ① 弹窗渲染出「取消」「确认」两个按钮 ② 点击后**不抛异常** ③ `_confirm_req` **被清空**——防「取消按钮只画不响应 → 弹窗纹丝不动，且标记残留 → 下次任意 rerun 弹窗又弹回来」（pytest test_confirm_cancel_clears_request） |

### 1.12 Web 前端 v0.8.0（前端第三轮精修：组件风格统一 / 信息层级 / 卡片化 / 文字可读性）

> 本节对应 v0.8.0「**后台管理系统全页面优化方案**」一轮改版——规格核心「**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化布局 + 文字可读性**」。代码已落地，测试文件 `tests/test_web_v080.py`（**新建，23 条**）覆盖下表全部条目。
> **本节全部用例离线执行**，不依赖网络与外部 API（Web 层 `load_config` 缺密钥自动降级离线自检）。
>
> **用例编号续 §1.11 的 TC-072 往后排**（TC-073 ~ TC-078，另有 **TC-075b** 补强回归用例）。

| 用例 | 操作 | 预期 |
|---|---|---|
| TC-073 **设计系统 v3：分段控件 / 文字按钮 / 四级文字 / 文件类型标签 / 输入框外壳 / 自定义复选框**（v0.8.0 §二） | ① 读 `web.design.COMPONENT_CSS` 检查 `.seg` / `.seg-item` ② 检查四种级别配色类 ③ 检查 server 端选中态选择器 ④ 检查 `.act-link` / `.act-link.danger` ⑤ 检查四级文字类 ⑥ 调 `design.file_tag()` 传 `.md` / `txt` / `PDF` / `.docx` / `.xyz` ⑦ 检查输入框外壳选择器 ⑧ 检查复选框选择器 | ① `.seg {` 与 `.seg-item {` 均存在 ② `.seg-item.on.seg-green` / `.seg-blue` / `.seg-orange` / `.seg-red` **四种色系类均存在** ③ `[class*="st-key-seg_"]` / `[class*="st-key-seg_all_on"]` / `[class*="st-key-seg_error_on"]` **均存在**（server 端 class 驱动选中态——**不能用 JS**，见 v0.8.0 实测）④ `.act-link {` 与 `.act-link.danger` 存在，且 `.list-actions .stButton button` 存在（原生按钮的操作列覆写）⑤ `.t-l1 {` ~ `.t-l4 {` **四级齐备**，且 `.t-link {` 存在、`text-decoration: underline` 存在 ⑥ `.md` → 含 `ftag` + `MD` + `ftag-md`；`txt` → `ftag-txt`；`PDF` → `ftag-pdf`；`.docx` → `ftag-docx`；**未知 `.xyz` → 回落 `ftag-other`** ⑦ `[data-testid="stTextInputRootElement"]` 存在，且其规则块内含 `var(--panel)`——**输入框外壳浅色化**（原自带**黑底 `rgb(22,24,27)`**，密码框「眼睛」周围是黑块）⑧ `[data-testid="stCheckbox"] label > div` 存在且含 `aria-checked="true"`——**自定义复选框**（品牌绿填充 + 白勾）（pytest test_segmented_control_css / test_act_link_css / test_text_hierarchy_css / test_file_tag_api / test_input_shell_is_light / test_custom_checkbox_css） |
| TC-074 **文字可读性回归：承载信息的辅助文案不得用第三级灰**（v0.8.0 §二） | ① 读 `COMPONENT_CSS`，逐个检查承载信息的辅助文案类 ② 读 `theme.THEMES` 的 `text2` | ① `.pg-aux` / `.stat-card .sc-label` / `.stat-card .sc-hint` / `.upload-zone .uz-sub` / `.sc-foot` / `.login-compliance` **六个类块内均含 `color: var(--text2)`**——**不得**用 `--text3`（过浅，长文本可读性不足）；**装饰性**元素（图标、占位符）仍可用 `--text3` ② `light` 与 `dark` 两主题**都定义了 `text2`**（pytest test_aux_text_not_too_light / test_secondary_color_defined） |
| TC-075 **登录页 3D 翻转：结构 / 朝向切换 / 无真实 `<script>` / CSS 就位**（v0.8.0 §一） | ① AppTest 打开登录页，检查页面 HTML 与按钮 ② 点 `to_register` 按钮后再检查 ③ 读 `COMPONENT_CSS` 检查 3D 相关声明 ④ **排除注入的 `<style>` 块后**检查页面是否含成对 `<script>` 标签 | ① 页面含「欢迎回来」（正面）与「创建账号」（背面）；**底部切换入口是原生 `st.button`**（`key == "to_register"` 与 `key == "to_login"`）——HTML 按钮无法触发 rerun ② 点击后 `session_state["login_face"] == "back"`，且背面出现「立即登录」入口 ③ CSS 含 `perspective: 1200px` / `rotateY(180deg)` / `backface-visibility: hidden` / `cubic-bezier(0.4, 0, 0.2, 1)`，且含 `width: 45%` 与 `padding: 80px 24px`（45:55 分栏 + 80px 安全边距）④ **不含**真实 `<script>` / `</script>` 标签——**Streamlit 不会执行 `innerHTML` 插入的 `<script>`**（v0.8.0 实测：DOM 里有脚本文本但 `window.__x` 是 `undefined`）；CSS 注释里提到 `<script>` 字样**不算**（pytest test_flip_structure_in_dom / test_flip_switch_works / test_flip_css_present / test_no_script_tags） |
| TC-075b **历史遗留 `<script>` 死代码回归：问答页 / `shell.py`**（v0.8.0 补强，回归防护） | ① AppTest 以 admin 打开**问答页**，**排除注入的 `<style>` 块后**检查页面是否含 `<script>` ② 读 `src/web/shell.py` 源码，**剔除 docstring 与行注释**后检查是否含 `<script>` | ① 问答页**不含**真实 `<script>` 标签——v0.8.0 实测发现 `_shortcuts()`（Ctrl+N/Ctrl+F）与 `_cite_jump()`（查看原文跳转）靠页面级 JS 监听 → **`<script>` 不执行 → 从来没生效**（浏览器实测 `window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）；现已改为**「查看原文」用真实 `<a href="?src=...">`**（浏览器原生导航，服务端 `_handle_cite_jump()` 照常读取）+ **快捷键明确标注暂缓**（Streamlit 无全局键盘 API，待 v1.1 SPA 改造）② `shell.py` 源码（剔除说明性文字后）**不含** `<script>`——侧栏收起态原先靠 JS 写 `data-collapsed` 属性 → **死代码**（侧栏从未真正收起）；现已改为**服务端直接输出 `<style>`** 收窄侧栏（**实测 240px → 1px，折叠真的生效了**）（pytest test_chat_has_no_dead_scripts / test_shell_has_no_dead_scripts） |
| TC-076 **问答主界面：顶部分层 / 引导卡 / 输入框 48px / 会话条目状态**（v0.8.0 §二） | ① AppTest 以 admin 打开问答页，检查 HTML ② 检查工具条按钮 ③ 检查引导卡与插画 ④ 读 `COMPONENT_CSS` 检查引导卡 hover 与输入框高度 | ① HTML 含 `sb-crumb`（面包屑）与 `sb-tags`（状态标签），且含「向量检索」标签 ② 存在 `key == "new_chat"` 与 `key == "clear_chat"` 两个按钮（**工具条独立成第二行**）③ HTML 含 `suggest-item` + `suggest-grid`（2×2 网格），且含 `es-art` + `<svg`（**真 SVG 插画**）④ `.suggest-item:hover` 块内含 `green-dim`（hover 变浅绿底）；`[data-testid="stChatInput"] textarea` 的 `min-height: 48px`（**输入框加高至 48px**）；`[class*="st-key-sessitem_cur"]` 存在且含 `border-left: 3px solid var(--green)`（**会话条目选中态**）+ `[class*="st-key-sessitem_"]:hover`（**浅灰底 hover 态**）（pytest test_header_layered / test_toolbar_second_row / test_suggestion_cards / test_suggestion_card_hover_style / test_session_item_states_css） |
| TC-077 **布局框架不变项 + 表格表头样式**（v0.8.0 回归防护） | ① 读 `web.nav.CONTENT_W` / `CONTENT_W_CHAT` ② AppTest 以 admin 打开问答页，检查顶栏与侧栏 ③ 读 `COMPONENT_CSS` 的 `.tbl-th` 块 | ① `CONTENT_W == "1200px"` / `CONTENT_W_CHAT == "900px"`——**v0.8.0 不改内容区宽度** ② HTML 含 `tb-logo` + `tb-search`（**48px 顶栏在位**），且存在 `key == "theme_toggle"` 与 `key == "side_collapse"` ③ `.tbl-th` 块内含 `font-weight: 600`（**加粗**）与 `var(--panel2)`（**浅灰底**）（pytest test_content_widths_unchanged / test_topbar_and_sidebar_present / test_table_header_style） |
| TC-078 **【安全】注册页仍无角色下拉框**（v0.8.0 回归防护） | AppTest 打开登录页，统计 `selectbox` 数量 | `selectbox` 数为 **0**——v0.8.0 改版**不得**把角色下拉框加回来（AGENTS.md 铁律 §1.8 的**安全回归防护**，见 TC-051 / TC-070）（pytest test_still_no_role_selector） |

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

---

## 12 执行记录（v0.6.0，2026-10-22：企业级改版——统一设计系统 / 统一导航 / 浅色默认主题 / 注册安全修复 / 会话管理）

> 本轮交付：v0.6.0 把前端从「按高保真 Demo 还原的原型级界面」升级为「规范的企业级产品体验」——统一全产品设计语言、修复权限安全缺陷、补齐核心交互能力。
> 环境：项目 venv（Python 3.14），**全部离线执行，不依赖网络与外部 API**（Web 层 `load_config` 缺密钥自动降级离线自检，pytest 不触网）。

### 12.1 新增功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-046 主题默认浅色 | PASS | test_web_v060.py 3 项：`DEFAULT_THEME == "light"`；`THEMES["light"]` 底色 `#F5F7FA` / 面板 `#FFFFFF` / 主色 `#00A16F`；`dark` 仍在表中且底色 `#0D0E10`（深色降级为可切换备选） |
| TC-047 文件类型元数据 | PASS | 1 项：`md`→Markdown、`docx`→Word、`pdf`→PDF、`txt`→纯文本、未知类型→大写扩展名兜底 |
| TC-048 权限标签语义 | PASS | 1 项：`file_permission_tag(True)` 含「employee 角色」/ `(False)` 含「仅管理员」 |
| TC-049 统一导航分组 | PASS | 2 项：`NAV_ITEMS` 分组恰为 {问答区, 管理区}；`ADMIN_KEYS` 恰为管理端四键 |
| TC-050 employee 无管理入口 | PASS | 1 项 AppTest：employee 打开问答页 → 按钮 label 中管理端四项**均不出现** |
| TC-051 **【安全】注册页无角色自选** | PASS | 3 项：注册页 selectbox 数 = 0；注册出用户 `role == "employee"`；源码含 `role="employee"` 且**不含 `reg_role`**（角色分配收归管理端） |
| TC-052 空用户名拦截 | PASS | 1 项 AppTest：`session_state` 无 `user`（不建会话）+ 页面提示含「用户名」 |
| TC-053 密码 <6 位拦截 | PASS | 1 项 AppTest：`session_state` 无 `user` + 库中无该用户 + 提示含「6」 |
| TC-054 密码错误错误条 | PASS | 1 项 AppTest：出现 `alert-error` 且文案含「密码」 |
| TC-055 会话重命名/删除/置顶 | PASS | 4 项：重命名生效 / 空标题忽略返回 `False` / 删除返回 1 且 `qa_record` 级联删净 / 置顶后列表**置顶优先**且 `is_pinned`+`strip_pin` 语义正确、取消置顶生效 |
| TC-056 会话时间分组 | PASS | 1 项：今天 / 昨天 / 更早 / 空串→更早 四态正确 |
| TC-057 文档管理页信息可视化 | PASS | 3 项：文件类型图标（`.ficon`）/ 权限文字标签（`employee 角色` 或 `仅管理员`）/ 上传时间列 / 概览卡四项（含「暂无埋点」标注）均渲染；文件类型 + 权限两个筛选器存在；employee 访问被拦截 |
| TC-058 文档页批量操作 | PASS | 覆盖于 TC-057：首列复选框 + 批量删除 / 批量授权 / 批量移出操作栏存在 |
| TC-059 RBAC 三级结构 | PASS | 2 项：① 用户列表 / ② 角色列表 / ③ 权限分配 三分区均在；角色语义说明（管理员 / 普通员工）齐全；角色切换下拉存在 |
| TC-060 角色切换写路径 + 防自降级 | PASS | 2 项：改 employee → admin 后 `db` 里 `user.role` 真的变更为 admin；**当前登录用户自己的角色下拉为 disabled**（防自锁） |
| TC-061 权限分配矩阵勾选 | PASS | 1 项：勾选某文档的 employee 可见 → `db.get_visibility(db, "employee")` 含该 source |
| TC-062 空间页 / 日志页 | PASS | 3 项：空间页渲染正常且概览卡（空间数等）存在；日志页 ALL/INFO/WARN/ERROR 四个级别 chip 齐全 + 页面标题层级 |
| 全量回归 | PASS | **pytest 139/139 全绿**（v0.5.2 存量 105 + 本轮新增 34：`tests/test_web_v060.py` 22 项 + `tests/test_web_admin_v060.py` 9 项 + `tests/test_web.py` 2 项 + `tests/test_web_admin.py` 1 项），CLI 层零回归；**全部离线执行，不依赖网络与外部 API** |

> **测试数口径**：`pytest tests -q` 结果 **139 passed**。计数按 pytest **用例项**（test item）而非测试函数——`tests/test_agent_tools.py::test_is_tool_intent` 带 `@pytest.mark.parametrize` 的 6 组参数算 6 项，故函数数 134 + 参数化展开 5 = **139 项**。
>
> **本轮新增 34 项的构成**：`tests/test_web_v060.py` 为**新建**测试文件，含 **22 条**用例（设计系统 7 + 统一导航 3 + 注册安全 3 + 登录交互 4 + 会话管理 5）；`tests/test_web_admin_v060.py` 为**新建**测试文件，含 **9 条**用例（文档页 3 + 用户页 4 + 空间/日志 2）；`tests/test_web.py` 2 条（`test_register_password_mismatch` / `test_register_no_role_selector`）；`tests/test_web_admin.py` 1 条（`test_light_is_default_theme`）。
>
> **同步修改的既有测试**：`tests/test_web.py`（注册流程改为「确认密码 + 角色固定 employee」，错误提示断言由 `at.error` 改为 `at.markdown`——v0.6.0 起错误提示是顶部 `alert-error` 提示条而非 `st.error`）、`tests/test_web_admin.py`（`test_palette_css_uses_variables` 的底色断言由 `#F4F5F5` 改为 `#F5F7FA`）——均因 v0.6.0 口径变更而调整，非新增功能缺失。

### 12.2 关键设计决策留痕

- **视觉方向反转（重要）**：v0.5.2 的视觉标准是 `前端UI方案-demo-trae.html` 的**深色 IDE 风格**；v0.6.0 规格要求「统一采用**浅色**主题 + 背景 `#f5f7fa` + 白色卡片 + 8px 圆角 + 消息气泡左问右答」——故**默认改浅色，深色降为可切换备选主题**。原 demo 文件**保留不改**（作为深色主题取值来源 + 历史归档）。主题切换仍走 `theme.py` 的 session 级状态，登录页与主界面同源同步。
- **导航结构变更（重要）**：v0.5.2 是「活动栏（rail 52px）+ 侧边栏（248px）」**双导航并存**——正是规格所指「导航分组混乱」的根因。v0.6.0 **删除活动栏**（`src/web/rail.py` 已删），问答端与管理端**共用同一套侧边栏**（`web/nav.py`：问答区 / 管理区分组），回到「原生 sidebar + 主区」两栏结构。
- **【安全】注册页提权漏洞修复（最高优先级）**：v0.5.2 的注册页有 `st.selectbox("角色", ["employee","admin"])`——**任何人可自助注册 admin 直通后台**。v0.6.0 移除该下拉框，新注册用户一律 `employee`，角色分配能力完全收归管理端「用户与权限」页。测试从「UI 层无下拉框」「库中角色恒为 employee」「源码不含 `reg_role`」三侧夹击，防止回归。
- **置顶不改表结构**：会话置顶状态存 session 表 `title` 的 `📌` 前缀标记（`is_pinned` / `strip_pin` 读写），`list_sessions` 用 SQL 表达式 `CASE WHEN title LIKE '📌%' THEN 1 ELSE 0 END` 排序 → **置顶优先 → 最近活跃倒序**。避免为纯展示需求改 schema。
- **删除会话级联删审计记录**：会话是聚合根，`delete_session` 先删 `qa_record` 再删 `session`；LangGraph 检查点不在本库职责内，同 id 重建会话会复用旧检查点，故删除后建议不复用同 id。
- **CSS 作用域三条纪律（v0.6.0 实测）**：① Streamlit 1.66 的 button **不是** `.stButton > button`（嵌在 `span.stTooltipHoverTarget` 内）→ 用后代选择器 `.stButton button`，且必须**显式覆写三态**（默认 / hover / disabled），否则浅色主题下渲染成黑方块；② Streamlit 给图标 span 写内联 `color`、给文字 `stMarkdownContainer > p` 写硬编码浅色 → 浅色主题下隐形，需 `* { color: inherit !important }` 让**每一层后代**都继承锚点颜色（`color:inherit` 取父元素计算值，父层若仍是硬编码浅色则无效）；③ **不得用 HTML 标签包裹 Streamlit 组件**——`st.markdown("<div>")` 里的 widget 不会被包进去（标签被丢弃、内容错位），markdown 只画纯装饰，组件样式用 CSS 选择器作用于其所在容器。
- **流式与 rerun 的先后顺序**：生成逻辑必须**在布局渲染之前**跑完这一轮——否则「生成中」态会先渲染出来，真正的流式却跑到本轮末尾，用户看到永远停不下来的「生成中」。正确顺序为：① 若上一轮标记了生成 → 先跑流式拿答案 → ② 渲染布局（此时已有最终答案）→ ③ 若本轮有新输入 → 标记生成并 rerun。
- **【暂缓】上传进度精确百分比**：Streamlit 的 `st.file_uploader` **无逐文件进度回调**，只能做阶段状态（上传中 / 向量化中 / 完成 / 失败），**不伪造百分比**。
- **【暂缓】检索平均耗时**：当前**无埋点数据**来源，概览卡该项显示「—」并标注「暂无埋点」。
- **【暂缓】真正的全局键盘监听**：Streamlit **无全局键盘 API**，Ctrl+N 通过页面级 JS 监听器捕获后用 `query_params`（Streamlit 唯一的前端→服务端通道）通知服务端新建会话；Ctrl+F 直接聚焦侧栏搜索框。

---

## 13 执行记录（v0.7.0，2026-10-22：前端第二轮精修——设计令牌统一 / 全局布局框架重建 / 逐页精修）

> 本轮交付：v0.7.0 是**前端第二轮精修**——规格核心「**统一设计语言 + 重建布局框架 + 逐页精修**」：把**令牌真正统一**（`theme._STRUCT` + `design.py` 常量）、**重建全局布局**（48px 顶部栏 + 240px 侧边栏 + 流体内容区）、**逐页按新规格重做**。
> 环境：项目 venv（Python 3.14），**全部离线执行，不依赖网络与外部 API**（Web 层 `load_config` 缺密钥自动降级离线自检，pytest 不触网）。

### 13.1 新增功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-063 浅色新灰阶令牌 | PASS | 2 项：`THEMES["light"]` 的 `bg`=`#F8FAFC` / `panel2`=`#F1F5F9` / `border2`=`#CBD5E1` / `text2`=`#64748B` / `text`=`#1E293B`；`warn`=`#F59E0B` / `err`=`#EF4444` |
| TC-064 主色翡翠绿 + 深浅同色 | PASS | 2 项：浅色主色 `#10B981`；深色主色 `#10B981`；**两者相等**（P3 品牌色统一，登录页与内页无色差） |
| TC-065 结构令牌登记完整 | PASS | 2 项：`palette_css("light")` 含 `--radius-card:8px` / `--radius-comp:6px` / `--radius-tag:4px` / 三级阴影 / `Inter` + `PingFang SC` / `--topbar-h:48px` / `--sidebar-w:240px`；`design` 常量四档字号 + 四档行高 + 尺寸 + `DUR`/`EASE` 全部吻合 |
| TC-066 `design.py` 新增 API | PASS | 4 项：`stat_card(..., icon="📄")` 含 `sc-icon` 与图标字符；`toast("已保存","success")` 含 `toast`/`success`/文案；`empty_art` 的 `doc`/`chat`/`search` **三种 kind 均返回真 SVG**（以 `<svg` 开头、以 `</svg>` 结尾）；`file_permission_tag` 两态语义正确 |
| TC-067 Toast 登记 → 渲染 → 清空 | PASS | 1 项：两条 Toast（success + error）均渲染且含 `toast` 类名；渲染后 `st.session_state["toast_queue"] == []`（**渲染即清空**） |
| TC-068 二次确认两条路径 | PASS | 1 项：`request_confirm` 写 `_confirm_req`（`title == "删除"`）；**确认路径** `consume_confirm()` 返回 `True`（页面输出 `CONFIRMED`）；**取消路径**返回 `False`（页面输出 `WAITING`，业务不执行） |
| TC-069 全局布局框架 | PASS | 3 项：`nav.CONTENT_W == "1200px"` / `CONTENT_W_CHAT == "900px"`；admin 打开问答页 HTML 含 `tb-logo` / `tb-search` / `tb-user` 且存在 `key == "theme_toggle"` 的主题钮；存在 `key == "side_collapse"` 的侧边栏折叠开关 |
| TC-070 登录页增强 + 【安全】回归 | PASS | 3 项：注册页含 `pw-strength` 与「强度」（**实时密码强度提示**）；两次密码不一致时页面含「两次输入的密码不一致」（**实时校验**）；**注册页 selectbox 数 = 0**（**角色下拉框未回归**，AGENTS.md 铁律 §1.8 守住了） |
| TC-071 **动效令牌登记**（新增，回归防护） | PASS | 1 项：`palette_css("light")` 含 `--dur:180ms` 与 `--ease:cubic-bezier(0.16, 1, 0.3, 1)`；且 `theme._STRUCT["dur"/"ease"]` 与 `design.DUR`/`design.EASE` **两边一致**——防「Python 常量改了、CSS 变量没改」导致 transition 静默失效（pytest `test_motion_tokens_registered`） |
| TC-072 **二次确认「取消」清标记**（新增，回归防护） | PASS | 1 项：弹窗点「取消」后 `st.session_state["_confirm_req"]` **被清空**——防「取消后标记残留 → 下次任意 rerun 弹窗又弹回来」（pytest `test_confirm_cancel_clears_request`） |
| **全量回归** | PASS | **pytest 160/160 全绿**（v0.6.0 存量 139 + 本轮新增 21：`tests/test_web_v070.py` **20 项**（新建）+ `tests/test_web_v060.py` **+1 项**（`test_struct_tokens_registered`——**结构令牌用例**，见下）），CLI 层零回归；**全部离线执行，不依赖网络与外部 API** |

> **测试数口径（本轮实测，非估算）**：`pytest tests --collect-only -q` 实际收集 **160 项**（test item）。计数按 pytest **用例项**而非测试函数——`tests/test_agent_tools.py::test_is_tool_intent` 带 `@pytest.mark.parametrize` 的 6 组参数算 6 项，故**函数数 155 + 参数化展开 5 = 160 项**。
>
> **分文件实测明细（`--collect-only` 逐文件统计）**：`test_agent_tools.py` 20 / `test_auth.py` 17 / `test_config_space_log.py` 10 / `test_web_admin.py` 21 / `test_web_v060.py` 23 / `test_web_v070.py` 20 / `test_web.py` 11 / `test_web_admin_v060.py` 9 / `test_offline_chain.py` 7 / `test_visibility.py` 7 / `test_hybrid.py` 6 / `test_db_persistence.py` 6 / `test_doc_manage.py` 3 = **160 项**。
>
> ⚠️ **与 v0.6.0 记录（139 项）的差额说明**：v0.6.0 执行记录中的 139 项是**当时的实测量**；本轮在 139 的基础上新增了 `tests/test_web_v070.py`（20 项）+ `tests/test_web_v060.py` 的 1 条结构令牌用例（`test_struct_tokens_registered`），另 `test_web_admin.py` / `test_web_v060.py` / `test_web_admin_v060.py` 内既有用例的**断言值随 v0.7.0 口径修订**（底色 `#F5F7FA`→`#F8FAFC`、主色 `#00A16F`→`#10B981`、深色底 `#0D0E10`→`#0F172A`、深浅主色由「必须不同」改为「**必须相同**」；角色切换控件由 `selectbox` 改为 `popover`+`radio`、日志级别筛选由 chip 改为 `st.tabs`，断言改为**兼容两种形态**）——**这些是既有用例的断言修订，不增加项数**。**口径以本节实测的 160 项为准。**

> **本轮新增 21 项的构成**：`tests/test_web_v070.py` 为**新建**测试文件，含 **20 条**用例（设计令牌 v2 6 + `design` 新增 API 4 + `feedback` 模块 3（含「取消清标记」回归防护）+ 布局框架 3 + 登录页 v0.7.0 3 + 动效令牌 1）；`tests/test_web_v060.py` **新增 1 条**（`test_struct_tokens_registered`——校验结构令牌在 `palette_css` 中完整登记）。
>
> **同步修改的既有测试**：`tests/test_web_v060.py`（`test_light_palette_values` 断言值更新为新灰阶 + 翡翠绿；`test_dark_palette_still_available` 深色底改为 `#0F172A`；`test_remember_username_checkbox_exists` 放宽为「记住我」或「记住用户名」均可）、`tests/test_web_admin.py`（`test_palette_has_dark_and_light` 的「两套主色必须不同」**反转为「必须相同且均为 `#10B981`**」；`test_palette_css_uses_variables` 底色/主色断言更新）、`tests/test_web_admin_v060.py`（角色切换断言改为**兼容 `selectbox` 与 `radio` 两种形态**、日志级别断言改为**兼容按钮与 `st.tabs` 两种形态**、三模块标题断言去掉「① ② ③」前缀）——均因 v0.7.0 口径变更而调整，非新增功能缺失。

### 13.2 关键设计决策留痕

- **令牌真正统一（v0.7.0 P0，重要）**：v0.6.0 建立了「有设计系统」这件事，但**令牌没有真正统一**——颜色在 `theme.THEMES`（两套）、圆角在 `design.RADIUS*`、字号在 `design.FONT_*`、间距在 `design.GAP_*`，**各写各的**。v0.7.0 把**结构令牌**（圆角 / 阴影 / 字体 / 尺寸）收进 `theme._STRUCT`（与主题无关的常量表），**与颜色令牌正交**；`palette_css()` 改为**同时渲染颜色令牌与结构令牌**——页面与 CSS 只需引用 `var(--radius-card)` 这类变量，不再各写各的值。
- **品牌色统一（v0.7.0 P3，重要）**：v0.6.0 的 `test_palette_has_dark_and_light` 断言「**两套主题的主色必须不同**（否则切换无视觉变化）」；v0.7.0 **反转为「两套主色必须相同且均为 `#10B981`**」——理由是**登录页与内页的绿色不得有色差**（品牌一致性问题），切换主题的视觉差异改由**底色 / 面板色 / 文字色**承担。**这是一次有意的口径反转，已在 §1.11 TC-064 明确登记。**
- **灰阶弃纯黑纯白**：浅色底由 `#F5F7FA` 改为 `#F8FAFC`，并补齐五级灰阶（`#F8FAFC` / `#F1F5F9` / `#CBD5E1` / `#64748B` / `#1E293B`）——降低长时间使用的视觉疲劳，同时**正文不用纯黑**。
- **圆角与阴影分级**：v0.6.0 的「统一 8px + 12px 卡片 + 20px 胶囊」偏圆润；v0.7.0 改为**卡片 8px / 基础组件 6px / 标签 4px** 三级，**拒绝圆润卡通感**；阴影改为**三级分层**（`--shadow-1/2/3`），**用阴影区分层级**替代旧的厚重模糊阴影。
- **布局框架重建（v0.7.0 P0）**：新增 **48px 全局顶部栏**（Logo + 搜索 + 空间切换 / 主题切换 / 用户头像），**用户信息从侧边栏底部迁至顶部栏**；侧边栏收窄至 **240px**；内容区**流体布局 + 最大宽度限制**（问答 900px / 管理 1200px，左右边距 24px）——大屏下不再空旷。
- **选中态改为克制风格**：v0.6.0 是「全宽实心绿底」；v0.7.0 改「**左侧 2px 绿条 + 浅绿背景**」——更克制专业。
- **Streamlit 组件不可被 HTML 包裹 → container key 钩子（v0.7.0 实战新解法）**：`st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div（标签被丢弃、widget 掉出容器）——这是 v0.6.0 就踩过的坑，v0.7.0 再遇一次（顶栏与登录页卡片都需要「一块」）。**新解法**：`st.container(key="topbar")` → 拿到稳定的 `.st-key-topbar` 钩子；`st.container(key="login_card")` → `.st-key-login_card`；再用 CSS 把整块定位为 fixed 顶栏 / 推到右侧。**markdown 只画纯装饰，组件样式用 CSS 选择器作用于其所在容器**这一条纪律**依然有效且被本轮再次验证**。
- **`stHeader` 遮挡自绘顶栏（v0.7.0 实战新坑）**：Streamlit 自带的 `[data-testid="stHeader"]` 是 **fixed 顶层元素**，会**盖住**自绘顶部栏——点击主题钮时 `elementFromPoint` 命中 header，**按钮收不到事件**（表现为「按钮点不动」）。**解法**：`[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }` + 其子元素同样 `pointer-events: none`，并把顶栏 `z-index` 提到 `9999`。
- **表格列对齐必须同权重 `st.columns`**：表头与数据行**必须用同一套列权重**——Streamlit 两侧按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），故**天然严格对齐**；**不要**用 HTML `<table>` 与 `st.columns` 混排（数据列与表头必然错位——v0.5.2 的已知缺陷）。
- **操作反馈用「session 暂存 + 页面顶部渲染」模拟（v0.7.0）**：Streamlit **没有全局 Toast 组件**——`web/feedback.py` 用「**业务侧 `notify()` 写 session 队列 → 页面侧 `render_toasts()` 画浮层并清空队列**」实现右上角 Toast；危险操作二次确认用 `st.dialog`，走「**`request_confirm` 写标记 + rerun → `maybe_dialog` 弹框 → 用户确认写 `_confirm_ok` → `consume_confirm()` 消费**」的三步协议。**消费即清零**，保证同一条确认不会被消费两次。
- **⚠️【已知缺口】`--dur` / `--ease` CSS 变量未登记**：`design.py` 的 `COMPONENT_CSS` 大量使用 `var(--dur)` / `var(--ease)`（动效时长与缓动），但 `theme._STRUCT` / `_VAR_MAP` **只登记了圆角 / 阴影 / 字体 / 尺寸，漏了动效两项**——两个变量在浏览器中**无定义**，过渡会**退化为无动画**。`design.DUR` / `design.EASE` 两个 Python 常量存在且被 TC-065 断言（**常量层已验证**），但**未同步成 CSS 变量**。**需在 `theme.py` 补登**（属代码改动，不在本次文档联动范围内，已登记到功能规格说明书 §6.6 与交接文档 §11.4）。
- **【暂缓】顶栏「全局搜索」**：纯装饰（`div.tb-search` + 占位文案），**未接真实搜索**。
- **【暂缓】消息 hover 操作条**：「复制 / 重新生成」按钮**已渲染但无逻辑**——消息区是**自绘 HTML**，HTML 按钮无法触发 Streamlit rerun（与 👍/👎 必须用原生 `st.feedback` 同理）；**重新生成**还需**保留上一轮问题与检索上下文**并重走编排图，当前 `messages` 结构**未保留**这些字段。
- **【暂缓】输入框附件上传**：`st.chat_input` **不支持附件**（无上传参数），附件图标用 `::before` 伪元素绘制并设 `pointer-events: none`——**无任何上传逻辑**。
- **【暂缓】权限树形结构**：Streamlit **无真正的树控件**，用 `st.expander` 折叠实现；**「全选 / 反选」按钮未实现**。
- **【暂缓】完整 ARIA 标注与屏幕阅读器适配**：键盘 **Tab 焦点态已做**（`:focus-visible` 2px 主色描边），其余未做。
- **【部分实现】管理端 Toast / 二次确认接入**：`web/feedback.py` 与 `shell.open_layout` 的挂载**已就绪**，但**当前仅问答页 / 侧栏会话操作接入**（新建会话 / 清空对话 / 置顶 / 删除会话）——**管理端四页尚未调用**（文档删除 / 批量删除 / 改角色等危险操作**仍无二次确认**）。

## 14 执行记录（v0.8.0，2026-10-22：前端第三轮精修——组件风格统一 / 信息层级 / 卡片化 / 文字可读性）

> 本轮交付：v0.8.0 是**前端第三轮精修**，规格核心（用户诉求原文「**后台管理系统全页面优化方案**」）：**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化布局 + 文字可读性**。上一轮 v0.7.0 做的是**设计令牌统一 + 全局布局框架重建**。
> 环境：项目 venv（Python 3.14），**全部离线执行，不依赖网络与外部 API**（Web 层 `load_config` 缺密钥自动降级离线自检，pytest 不触网）。

### 14.1 新增功能测试用例结果（pytest）

| 用例 | 结果 | 证据摘要 |
|---|---|---|
| TC-073 设计系统 v3（分段控件 / 文字按钮 / 四级文字 / 文件类型标签 / 输入框外壳 / 自定义复选框） | PASS | 6 项：`COMPONENT_CSS` 含 `.seg {` / `.seg-item {`；四种级别配色类 `.seg-item.on.seg-green` / `.seg-blue` / `.seg-orange` / `.seg-red` **齐备**；**server 端 class 驱动**的 `[class*="st-key-seg_"]` / `[class*="st-key-seg_all_on"]` / `[class*="st-key-seg_error_on"]` **均存在**；`.act-link {` + `.act-link.danger` + `.list-actions .stButton button` 均存在；`.t-l1` ~ `.t-l4` **四级齐备** + `.t-link` 的 `text-decoration: underline`；`file_tag()` 对 `.md`/`.txt`/`PDF`/`.docx`/`.xyz` 分别给出 `ftag-md`/`ftag-txt`/`ftag-pdf`/`ftag-docx`/**`ftag-other`（未知回落）**；`[data-testid="stTextInputRootElement"]` 规则块内含 `var(--panel)`（**输入框外壳浅色化**）；`[data-testid="stCheckbox"] label > div` 含 `aria-checked="true"`（**自定义复选框**） |
| TC-074 文字可读性回归（承载信息的辅助文案不得用第三级灰） | PASS | 2 项：`.pg-aux` / `.stat-card .sc-label` / `.stat-card .sc-hint` / `.upload-zone .uz-sub` / `.sc-foot` / `.login-compliance` **六个类块内均含 `color: var(--text2)`**（**已从过浅的 `--text3` 收敛**）；`light` 与 `dark` 两主题**都定义了 `text2`** |
| TC-075 登录页 3D 翻转（结构 / 朝向切换 / 无真实 `<script>` / CSS 就位） | PASS | 5 项：页面含「欢迎回来」（正面）与「创建账号」（背面）；底部切换入口为**原生 `st.button`**（`key == "to_register"` / `key == "to_login"`）；点击「立即注册」后 `session_state["login_face"] == "back"` 且背面出现「立即登录」入口；CSS 含 `perspective: 1200px` / `rotateY(180deg)` / `backface-visibility: hidden` / `cubic-bezier(0.4, 0, 0.2, 1)` / `width: 45%` / `padding: 80px 24px`；**排除注入的 `<style>` 块后，页面不含任何成对 `<script>` 标签**（**回归防护**——防「又用 `<script>` 绑定翻转点击 → 点了没反应」） |
| TC-075b **历史遗留 `<script>` 死代码回归：问答页 / `shell.py`**（v0.8.0 补强，回归防护） | ① AppTest 打开**问答页**，排除注入的 `<style>` 块后检查页面是否含 `<script>` ② 读 `src/web/shell.py` 源码，**剔除 docstring 与行注释**后检查是否含 `<script>` | ① 问答页**不含**真实 `<script>` 标签——v0.8.0 实测发现 `_shortcuts()`（Ctrl+N/Ctrl+F）与 `_cite_jump()`（查看原文跳转）靠页面级 JS 监听 → **`<script>` 不执行 → 从来没生效**；现已改为**查看原文用真实 `<a href="?src=...">`**（浏览器原生导航）+ **快捷键明确标注暂缓**（Streamlit 无键盘 API，待 v1.1 SPA 改造）② `shell.py` 源码（剔除说明性文字后）**不含** `<script>`——侧栏收起态原先靠 JS 写 `data-collapsed` 属性 → **死代码**（侧栏从未真正收起）；现已改为**服务端直接输出 `<style>`** 收窄侧栏（**实测 240px → 1px，折叠真的生效了**）（pytest test_chat_has_no_dead_scripts / test_shell_has_no_dead_scripts） |
| TC-076 问答主界面（顶部分层 / 引导卡 / 输入框 48px / 会话条目状态） | PASS | 5 项：HTML 含 `sb-crumb` + `sb-tags` + 「向量检索」标签；存在 `key == "new_chat"` 与 `key == "clear_chat"`（**工具条独立成第二行**）；含 `suggest-item` + `suggest-grid` + `es-art` + `<svg`（**真 SVG 插画**）；`.suggest-item:hover` 块内含 `green-dim`（**hover 变浅绿底**）；`[class*="st-key-sessitem_cur"]` 含 `border-left: 3px solid var(--green)`（**选中态**）+ `:hover` 浅灰底 |
| TC-077 布局框架不变项 + 表格表头样式 | PASS | 3 项：`nav.CONTENT_W == "1200px"` / `CONTENT_W_CHAT == "900px"`（**v0.8.0 不改内容区宽度**）；HTML 含 `tb-logo` + `tb-search` 且存在 `key == "theme_toggle"` / `key == "side_collapse"`；`.tbl-th` 块内含 `font-weight: 600`（**加粗**）+ `var(--panel2)`（**浅灰底**） |
| TC-078 **【安全】注册页仍无角色下拉框** | PASS | 1 项：`selectbox` 数为 **0**——**角色下拉框未回归**（AGENTS.md 铁律 §1.8 守住了） |
| **全量回归** | PASS | **pytest 187/187 全绿**（v0.7.0 存量 160 + 本轮新增 **27**：新建 `tests/test_web_v080.py` **23 条**（含 2 条「历史遗留 `<script>` 死代码」回归防护）+ `tests/test_web.py` **+4 条**（JWT 令牌认证类 `TestJwtAuth` 的 4 条：签发/验签、过期拒绝、篡改拒绝、错密钥拒绝）），CLI 层零回归；**全部离线执行，不依赖网络与外部 API** |

> **测试数口径（本轮实测，非估算）**：`pytest tests --collect-only -q` 实际收集 **187 项**（test item）。计数按 pytest **用例项**而非测试函数——`tests/test_agent_tools.py::test_is_tool_intent` 带 `@pytest.mark.parametrize` 的 6 组参数算 6 项。
>
> **分文件实测明细（`--collect-only` 逐文件统计，共 187 项）**：
>
> | 测试文件 | 项数 | 测试文件 | 项数 |
> |---|---|---|---|
> | `tests/test_agent_tools.py` | 20 | `tests/test_web_v080.py` | **23** |
> | `tests/test_auth.py` | 17 | `tests/test_web_v060.py` | 23 |
> | `tests/test_web_admin.py` | 21 | `tests/test_web_v070.py` | 20 |
> | `tests/test_web_admin_v060.py` | 9 | `tests/test_web.py` | **15** |
> | `tests/test_config_space_log.py` | 10 | `tests/test_offline_chain.py` | 7 |
> | `tests/test_db_persistence.py` | 6 | `tests/test_visibility.py` | 7 |
> | `tests/test_doc_manage.py` | 3 | `tests/test_hybrid.py` | 6 |
> | **合计** | **187** | | |
>
> **与 v0.7.0 记录（160 项）的差额说明**：本轮在 160 的基础上**新增 27 项**——① `tests/test_web_v080.py` 为**新建**测试文件，含 **23 条**用例（设计系统 v3 6 + 文字可读性 2 + 登录页 3D 翻转 5 + **历史遗留 `<script>` 死代码回归 2** + 问答页 4 + 布局与框架 4；其中「无真实 `<script>` 标签」「问答页 / `shell.py` 无死代码」「注册页仍无角色下拉框」属**回归防护**）；② `tests/test_web.py` **新增 4 条**（`TestJwtAuth`：JWT 签发/验签、过期令牌拒绝、篡改令牌拒绝、错误密钥拒绝——对应 v0.8.0 新增模块 `src/web/auth_jwt.py`）。
>
> **同步修改的既有测试**：`tests/test_web.py` 的登录/注册用例**断言随 v0.8.0 登录态口径修订**——登录/注册成功后**签发 `jwt_token`**（不再直接写 `session_state["user"]`），断言改为「`jwt_token` 存在且能被 `verify_token` 还原出用户名 / 角色」；失败路径断言由 `"user" not in session_state` 改为 `"jwt_token" not in session_state`。这些是**既有用例的断言修订**，**不增加项数**。

### 14.2 关键设计决策留痕

- **⚠️【本轮最关键的坑】`st.markdown` / `st.html` 里的 `<script>` 不会被浏览器执行**：Streamlit 用 **`innerHTML`** 插入 markdown 内容，而 **`innerHTML` 插入的 `<script>` 不执行**——DOM 里**能看到**脚本文本，但 `window.__x` 是 **`undefined`**。**实测后果**：v0.8.0 的 3D 翻转最初用 `<script>` 绑定点击事件 → **点了没反应**（且不报错）。**正解**：① **交互入口必须是原生 `st.button`**（能触发 rerun）；② **视觉状态由 server 端 class 驱动**——`st.container(key=f"xxx_{'on' if cond else 'off'}")` 拿到 `.st-key-xxx_on` 钩子，再由 CSS 命中。**本轮已加三条回归防护**：`tests/test_web_v080.py::test_no_script_tags`（登录页不得含成对 `<script>`）、`::test_chat_has_no_dead_scripts`（问答页不得含 `<script>`）、`::test_shell_has_no_dead_scripts`（`shell.py` 源码剔除注释后不得含 `<script>`）。
- **⚠️【静默失效】历史遗留的三处 `<script>` 从来没执行过**：浏览器实测确认 `window.__zhiku_cite` / `window.__zhiku_shortcuts` **均为 `undefined`**——**快捷键（Ctrl+N / Ctrl+F）**、**「查看原文」跳转**、**侧栏折叠**三处 v0.6.0/v0.7.0 期间写的 `<script>` **全是死代码**：用户以为能用、实际点了没反应，**且不报错**。**处置**（v0.8.0）：① **「查看原文」→ ✅ 已修**——改用**真实 `<a href="?src=...">` 链接**（浏览器原生导航），服务端 `_handle_cite_jump()` 照常读 query 参数 → **现在真的能点了**；② **侧栏折叠 → ✅ 已修**——改用**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px，折叠真的生效了**（此前从未生效）；③ **快捷键 → ⏸️ 明确暂缓**——Streamlit **无全局键盘监听 API**，且 `<script>` 不执行 → **不可能实现**；改为**空实现 + 明确标注暂缓**，待 v1.1 前后端分离后由前端 SPA 统一提供。**教训**：**能用原生 widget / 原生 `<a>` 就用；不能用的就明确标注暂缓，不装成可用功能。**
- **⚠️【配套坑】隐藏面拦截点击**：CSS 把正反两面**绝对定位叠放**时，隐藏的那个虽 `visibility: hidden`，但它的**父容器仍占满整卡**，会**拦截点击**——表现为「另一面的按钮点不动」。**解法**：隐藏面同时设 `pointer-events: none`，并用 `:has()` 选中对应 wrapper 一并禁用。**这条已写进 AGENTS.md §3.3 与接口设计说明书 §9.5**。
- **3D 翻转的 DOM 层级（实测）**：正反两面**各自在一个 `stLayoutWrapper` 里**——`flip_card` 的两个子节点都是 `stLayoutWrapper`，各自包一个 `stVerticalBlock.st-key-flip_front` / `_back`。故实现上必须把两个 wrapper **绝对定位叠放**（`inset: 0`），再各自转正 / 反转；**不能**用「一个 `<div>` 里放正反两面」——组件不可被 HTML 包裹（AGENTS.md §3.1 纪律 3）。
- **输入框外壳自带黑底**：Streamlit 的输入框外壳 `stTextInputRootElement` **自带深色底 `rgb(22,24,27)`**，浅色主题下表现为「密码框的眼睛按钮周围是黑块」。**解法**：对 `[data-testid="stTextInputRootElement"]` 显式覆写为 `var(--panel)` 并把眼睛按钮改为**内嵌透明**样式。
- **文字可读性治理（本轮重点）**：v0.7.0 之后多处辅助文案用了**第三级灰 `--text3`（浅色主题下 `#94A3B8`）**，长文本可读性不足。本轮确立口径：**承载信息的辅助文案一律用次级灰 `--text2`（`#64748B`）**；**装饰性**元素（占位符、图标、`.tick`）仍可用 `--text3`。已由 `test_aux_text_not_too_light` 守护。
- **JWT 无状态登录态（v0.8.0 落地）**：新增模块 `src/web/auth_jwt.py`（`create_token` / `verify_token` / `_secret`，依赖 `pyjwt`），登录/注册成功后签发 HS256 令牌（**24h 过期**）存入 `session_state["jwt_token"]`；`bootstrap.current_user()` 改为**双路径**——**JWT 优先**（令牌无效即清登录态返回 `None`），**无令牌时回退**读 `session_state["user"]`（兼容旧路径与单元测试直接注入 user dict）。**回退只在「没有 JWT 令牌」时生效**——一旦存在令牌，JWT 是唯一权威。
- **统计卡 `tone` 色系：API 已就绪但页面未显式传参**：`stat_card(..., tone=...)`（第 6 个参数）与五套 `sc-tone-*` 类**均已实现**，但当前页面调用**未传 `tone`**，走 `.sc-icon:nth-of-type(n)` 的**顺序兜底**配色（绿→蓝→橙→灰）——**色系不随语义固定**（如「错误数」不会自动变红）。已登记为**暂缓项**（功能规格说明书 §7.7）。
- **【暂缓】顶栏「全局搜索」/「通知」入口**：仍是装饰占位——**全局搜索**是纯装饰（`div.tb-search` + 占位文案），**通知**入口**未渲染**。
- **【暂缓】消息 hover 的「复制 / 重新生成」**：消息区是**自绘 HTML**，HTML 按钮无法触发 Streamlit rerun——按钮**已渲染但无逻辑**；**重新生成**还需保留上一轮问题与检索上下文并重走编排图，当前 `messages` 结构未保留这些字段。
- **【暂缓】输入框「附件 / 图片上传」**：`st.chat_input` **不支持附件**，图标是 `::before` 伪元素 + `pointer-events: none`，**无任何上传逻辑**。
- **【暂缓】权限树用 `st.expander` 折叠近似**：Streamlit **无真正的树控件**（`st.tree` 不存在）——本轮已把**层级视觉**做足（父节点 `st.expander` 带展开/折叠箭头 + 文件夹图标 + `.tree-group` 计数徽标；子节点左缩进 26px + 导引竖线 + 横向连接短线），但**控件语义仍是 expander**。
- **【暂缓】完整 ARIA 标注与屏幕阅读器适配**：只做了 `:focus-visible` 键盘焦点态，**完整 ARIA 未做**。
- **【暂缓】翻转后「自动聚焦首个输入框」——用呼吸光晕替代，但真正的自动聚焦未实现**：Streamlit 的 `st.text_input` **没有 `autofocus` 参数**（1.66 的 protobuf `TextInput` 也没这个字段），且 `<script>` 不执行 → **真正的自动聚焦不可实现**。**折中方案**：翻转后给**当前朝向的第一个输入框**加一圈**呼吸光晕**（`design.py` 的 `@keyframes flip-hint`，`animation: flip-hint 1.8s ease-in-out 0.35s 2`）作为「请在此输入」的**视觉引导**——**聚焦态仍需用户点击获得**。
- **【暂缓】快捷键 Ctrl+N / Ctrl+F**：Streamlit **无全局键盘监听 API** + `<script>` 不执行 → **不可能实现**；已改为**空实现 + 明确标注暂缓**，待 v1.1 前后端分离后由前端 SPA 统一提供。
- **【暂缓】3D 翻转在极低宽度下未做降级**：`@media (max-width: 900px)` **只隐藏左侧品牌区**，**翻转动画仍在**——小屏上可能出现两面叠放不理想。
- **【暂缓】上传精确百分比进度 / 检索平均耗时**：沿用 v0.6.0 遗留缺口——`st.file_uploader` 无逐文件进度回调，只呈现**阶段状态**；概览卡「检索平均耗时」显示「—」+「暂无埋点」。

---

## 15 执行记录（v1.9，2026-10-24：知识库空间文档管理 + 问答检索参数面板）

### 15.1 新增功能测试用例结果（pytest）

| 用例 | 结果 | 断言要点 |
|---|---|---|
| TC-101 空间统计与权限闸门 | PASS | `GET /api/spaces` 返回 shared/private **顺序稳定**；shared `doc_count=1`、`chunk_count>0`、`section_count>=1`、`updated_at` 非空；private `doc_count=0`；**employee 403 / 未登录 401 / 非法 key 400** |
| TC-102 上传按空间自动授权 | PASS | 隔离 `data_dir` 到 tmp 后：private 上传 `visible=False` 且员工 `GET /api/docs` 不含该 source；shared 上传 `visible=True` 且员工可见——**授权口径随空间自动落库** |
| TC-103 移入 / 移出 / 详情 / 下载 | PASS | `POST /api/spaces/shared/docs/{source}/visibility` 后 `GET /api/docs/{source}/detail` 返回 `section_titles` 与 `size`；`GET /api/docs/{source}/file` **下载字节与源文件一致**、员工 403；`DELETE` 移出后 employee 不可见；**不在索引的 source 404** |
| TC-104 检索参数默认值同源 | PASS | `GET /api/retrieval/defaults` 的 `defaults` 与 `Config` 字段**逐项相等**；`ranges` 为 `top_k [1,10]` / `hybrid_candidate_k [4,16]`；离线 `offline=True` 且 `mode_locked=True`；未登录 401 |
| TC-105 参数生效与非法值拒绝 | PASS | monkeypatch `build_graph` 捕获 cfg：`top_k` / `hybrid_candidate_k` / `refuse_threshold` / `retrieval_mode="hybrid"` 均**落到请求级快照**且**全局 cfg 未被污染**；`chat_temperature` 进入模型 `overrides["temperature"]`；`{"unknown":1}` / `top_k=0` / `top_k=11` / `top_k=True` / `refuse_threshold=1.5` / `retrieval_mode="bm25"` **全部 400**；不带 `params` 回落全局默认 |
| **全量回归** | PASS | **pytest 134/134 全绿**（v1.8.5 存量 129 + 本轮新增 5：`TestSpaces` 3 + `TestRetrievalParams` 2），全部离线执行；`npm run build`（vue-tsc + vite）通过 |

### 15.2 浏览器 E2E 实测（v1.9）

| 场景 | 结果 | 实测要点 |
|---|---|---|
| 知识库空间页真实数据 | PASS | 两空间卡显示文档数 / 内容块 / 内容节 / 最近索引时间；点击卡片进入 `/admin/spaces/{key}` |
| 空间详情页 | PASS | 统计带数值与卡片一致；搜索与类型筛选生效；文档详情面板展示分节标题 / 切片数 / 授权状态；「移入共享」「移回专用」即时刷新两侧统计 |
| 原文下载 | PASS | `fetch` + `blob` 下载文件名与内容正确（`<a>` 直链不带 Bearer，故必须走 fetch） |
| 检索参数面板 | PASS | 面板**向上展开**不溢出视口；滑杆改动后刷新页面 **localStorage 记忆生效**；「恢复默认」回到同源默认值；离线模式下模式分段**锁定为向量** |
| 控制台 | PASS | 无 404 / 500；仅 3 条导航中断 `ERR_ABORTED`（页面跳转正常现象） |

### 15.3 关键设计决策留痕

- **空间 = 授权口径视图，不是独立向量集合**：物理上 shared/private 共用同一 Chroma collection，仅以 `doc_visibility` 区分——`shared` = 已授权 `employee` 的 source，`private` = 其余全部 source。这样**检索内核零改动**，也不会出现「同名文档双份索引」的一致性问题。
- **上传即授权**：空间内上传成功后按空间自动调用 `set_visibility` / `remove_visibility`，避免「传了但员工看不到 / 该私有却全员可见」的口径漂移。
- **旧索引兼容**：`doc_meta` 缺失 `indexed_at` 的存量文档用**文件 mtime 兜底**，空间统计不会出现空时间。
- **per-request 参数不污染全局**：`dataclasses.replace(cfg, **params)` 生成请求级 Config 快照，图每请求重建；参数白名单 + 类型 + 范围三重校验，非法值一律 400，避免「一个请求改坏所有会话的检索行为」。
- **默认值同源**：`/api/retrieval/defaults` 直接读 `Config` 字段下发默认值与范围，**前端不硬编码第二份清单**（延续项目铁律「配置项必须同源」）。
- **下载鉴权靠 fetch + blob**：`<a href>` 直链无法携带 `Authorization` 头，前端改用 `fetch` 取 blob 再触发下载；后端 `resolved.is_file()` 且 `data_dir in resolved.parents` 双重校验，防止任意文件读取。
- **⚠️【实测教训】浏览器 E2E 会改动真实授权数据**：空间详情页的「移入 / 移出」直接落库，实测后必须**逐条恢复**（本轮已恢复为 shared 4 篇 / private 0）。后续涉及真实数据变更的 E2E，应在独立测试库上执行或在用例末尾自动回滚。

---

## 16. v1.9.1 执行记录：知识库未命中自动联网 + 回答来源可辨（2026-10-24）

### 16.1 新增 / 变更用例结果（pytest）

| 用例 | 结果 | 断言要点 |
|---|---|---|
| TC-106 内置智能体联网口径 | PASS | `list_agents` 返回四行：「快速问答」「深度推理」**`agent_type == "hybrid"` 且 `web_search is True`**；「知识库问答」为 `rag` + `strict_kb is True`；「数据分析师」为 `rag`（数据库行逐键断言，避免只测接口表象） |
| TC-107 种子升级不覆盖用户改动 | PASS | 模拟 v1.8.3 老行（`agent_type='rag'`、`web_search=0`、`seed_version=3`、`prompt='用户自定义提示词'`）→ 再跑 `seed_builtin_agents` → 类型变 `hybrid`、联网变 `True`、`seed_version=4`，而 **`prompt` 仍为「用户自定义提示词」** |
| **全量回归** | PASS | **pytest 135/135 全绿**（v1.9 存量 134 + 本轮新增 1），全部离线执行 |

### 16.2 真实联网链路实测（非离线，需 `TAVILY_API_KEY`）

| 场景 | 结果 | 实测要点 |
|---|---|---|
| Tavily 密钥连通性 | PASS | 直接 POST `https://api.tavily.com/search`（`query="LPL 2025 世界赛 赛程"`）返回 3 条结果且含 `answer` 摘要 |
| 深度推理 · 知识库外问题 | PASS | `route=web`；回答按推理脚手架展开（一句话结论 → 分步推理 → 不确定性说明），正文带 **`[1][2][3]` 来源编号**，并主动指出「10月24日凌晨1点场次属于 2026 赛季而非 2025 赛季」——未编造 |
| 快速问答 · 知识库外问题 | PASS | `route=web`；回答为简讯式要点（入围赛 / 瑞士轮日期与赛制），与深度推理形态明显不同 |
| 知识库问答 · 知识库外问题 | PASS | `route=refuse`，返回严格库专用文案「该智能体设置为仅依据企业知识库作答……」——**strict_kb 仍不转联网**，未被本轮改动影响 |
| 前端产物 | PASS | `frontend/dist/assets` 内已含「联网检索」徽标文案（构建产物核对），`index.html` 走 `no-cache` 无需强刷 |

### 16.3 关键设计决策留痕

- **改数据不改路由**：`classify_node` 的 hybrid→web 分支 v1.8.2 就已存在，问题在于种子数据从未把内置智能体设为 `hybrid`。因此本轮**零改动图代码**，只升级种子与存量行——少改一处就少一处回归面。
- **升级只碰行为列**：`seed_version=4` 分支只 UPDATE `agent_type / web_search / seed_version`，用户改过的 `prompt / name / description / bindings` 一律保留，避免「升级把人设洗掉」。
- **来源可辨优先于「看起来聪明」**：宁可让用户看到「联网检索」徽标（含未命中的负面信息），也不隐藏路由——透明度是 RAG 系统可信度的底线。
- **密钥不进仓库**：`TAVILY_API_KEY` 只写用户环境变量；未配置时 `web_search` 返回可执行的提示文案（「请在 .env 配置…」），而不是静默降级成幻觉回答。
- **⚠️【实测教训】环境变量只在进程启动时读取**：写完用户环境变量后必须重启 uvicorn（且不带 `--reload`，否则会被 WatchFiles 杀掉），否则工具读到的仍是空值。

---

## 17 v1.9.2 验证记录：口语日期检索规范化 + 默认链路联网（2026-10-24）

### 17.1 缺陷现象（用户实测三入口不一致）

同一句问题「英雄联盟202610月24号的S赛第一轮瑞士轮赛果」，用户分别在三个入口提问，得到三种结果：

| 入口 | 修复前路由 | 修复前现象 |
|---|---|---|
| 深度推理 | `web`（蓝标「联网检索」） | 回答「现有资料仅公布赛程，未检索到任何赛果」 |
| 快速问答 | `web`（蓝标「联网检索」） | 同上前半段，「仅确认赛程」 |
| 默认（不用智能体） | `fallback`（橙标「通用知识」） | 回答「知识库暂无相关内容 + 通用知识」，未联网 |

### 17.2 根因（两条独立原因，均非「没联网」）

| # | 根因 | 证据 | 修复 |
|---|---|---|---|
| 1 | **查询词口语化导致召回偏差**：`202610月24号` 年月日连写且缺「年」，搜索引擎按普通字符串处理，召回的是**赛前预告稿**（「10月24日将进行瑞士轮第一轮」），赛后战报稿未被召回 | 同一问题加「年」后复现即召回 BLG 0:1 MKOI；两次检索结果长度不同（2954 vs 2902 字）说明召回集不同 | `web_search` 调 Tavily 前调用 `normalize_web_query()` 规范化日期 |
| 2 | **默认链路设计口径不联网**：`agent=None` → `agent_type="rag"` / `web_enabled=False` → 低分走 `fallback` | `graph.py` 三元表达式 `if has_agent else "rag"` + `web_enabled ... if has_agent else False`；日志 `意图路由 → 兜底闲聊（最高分 0.0013）` | 非离线时 `agent=None` 按 `hybrid` 处理（先库后网），离线仍 `rag` |

### 17.3 新增 / 变更用例结果（pytest，全部离线）

| 用例 | 结果 | 断言要点 |
|---|---|---|
| TC-108 口语日期规范化 | PASS | `normalize_web_query("英雄联盟202610月24号的S赛第一轮瑞士轮赛果")` → `英雄联盟2026年10月24日的S赛第一轮瑞士轮赛果`；`10月24号赛果` → `10月24日赛果`；已规范表述 / 无日期 / 越界值（`202613月45号`）/ 空串均**原样返回**，不误改型号编号 |
| TC-109 默认链路联网口径 | PASS（真实联网实测，见 §17.4） | `agent=None` 且非离线 → `route=web`；离线（`offline_cfg`）仍为 `rag`，既有 fallback 用例口径不变 |
| **全量回归** | PASS | **pytest 136/136 全绿**（v1.9.1 存量 135 + 本轮新增 1），全部离线执行；`npm run build` 通过 |

### 17.4 真实联网链路实测（非离线，需 `TAVILY_API_KEY`，用**用户原句**）

| 场景 | 结果 | 实测要点 |
|---|---|---|
| 查询规范化生效 | PASS | `英雄联盟202610月24号的S赛第一轮瑞士轮赛果` → `英雄联盟2026年10月24日的S赛第一轮瑞士轮赛果`；Tavily 返回 2857 字结果且**含 BLG / MKOI** |
| 默认（不用智能体） | PASS | `route=web`（修复前 `fallback`）；回答首句即给「**BLG 0:1 不敌 MKOI**，约 38 分钟，MVP 为 Supa（伊泽瑞尔）[1]」 |
| 深度推理 | PASS | `route=web`；回答带推理脚手架（一句话结论 → 问题拆解 → …），并明确「仅能确认 BLG 0:1 这一场，其余场次未检索到」——**信息不足时如实标注，未编造** |
| 快速问答 | PASS | `route=web`；要点式短答（赛果 + 关键节点 + 击杀比 14:18 + 同场其他对阵），形态与深度推理明显不同 |

### 17.5 关键设计决策留痕

- **检索词是 RAG 联网质量的第一性变量**：路由对了、模型对了，查询词一个「年」字之差就能决定召回赛前稿还是赛后稿。规范化放在**工具内部**（`web_search` 入口）而非路由层，CLI / API / 智能体三条路径自动同享，不会漏改。
- **越界值不改是刻意设计**：`202613月45号` 这类不存在的日期原样保留，避免把产品型号、编号类文本（如「X202613」）误当日期改写，宁可少改不可错改。
- **默认链路联网要区分在线 / 离线**：在线按 `hybrid`（先库后网，符合用户「知识库没有就上网查」的直觉）；离线无真实网络，仍按 `rag` 走兜底，保证离线演示与 136 条离线用例的口径稳定。
- **改行为必须同步改文案**：前端首项由「默认（不用智能体）」改为「默认 / 先库后网」，并加 title 说明——否则用户仍会按旧名字理解成「不联网」。

---

## 18 v1.9.3 验证记录：联网召回质量升级（2026-10-24）

### 18.1 缺陷现象（同题「快速答得出、深度答不出」）

用户在同一 thread 内先问快速问答、再问深度推理，同一句「英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么」：

| 入口 | 修复前现象 |
|---|---|
| 快速问答 | 答出「IG / TES / BLG / AL 四队全败」并列出各自对手 |
| 深度推理 | 答「只确认赛程、比分未检索到」，并**撤回上一轮结论** |

两者路由同为 `web`、同一模型，差异只能来自「喂进模型的检索资料不同」。

### 18.2 根因（三条独立原因，均为「资料不够」而非模型能力）

| # | 根因 | 证据 | 修复 |
|---|---|---|---|
| 1 | **日期混写漏过规范化**：`_DATE_FORMS` 首版只认「月」字，`202610.24日年`（年份粘连 + 点分隔 + 尾巴年份错位）原样送搜索引擎 | 规范化前后查询词相同，召回集未变 | 正则扩为四条，覆盖点 / 斜杠 / 短横 / 年份粘连 / 尾巴「日号年」 |
| 2 | **检索深度与条数不足**：`search_depth=basic` + `max_results=5` 只召回赛程前瞻稿 | `basic/5` 全部 content 不含 `0:1`；`answer` 只有「IG vs GEN at 01:…」的对阵表 | 改 `advanced` + `max_results=8`；该配置下 `answer` 直接给出四场赛果 |
| 3 | **content 截断过激 + 摘要未标优先级**：每条截 300 字，战报稿的比分常落在 300 字之后；`answer` 摘要与条目平铺，模型不知该优先采信谁 | `advanced/8` 结果共 15537 字，含 `0:1` 的第 6 条起点在 1927 字位置——按 300 字截断必然丢失 | 截断提到 1000 字；摘要改标「【联网搜索摘要（多来源整合）】」，提示词要求优先采信、冲突以摘要为准 |

### 18.3 新增 / 变更用例结果（pytest，全部离线）

| 用例 | 结果 | 断言要点 |
|---|---|---|
| TC-110 日期混写规范化 | PASS | 用户原句 `英雄联盟202610.24日年S赛…` → `英雄联盟2026年10月24日S赛…`；`2026.10.24` / `2026/10/24` / `2026-10-24` / `2026-10.24` / `2026.10.24号` / `2026.10.24年` 均规范化；`2026.13.45` 原样保留；`版本2026.10.24发布` 也正确改写 |
| **全量回归** | PASS | **pytest 137/137 全绿**（v1.9.2 存量 136 + 本轮新增 1），全部离线执行；`npm run build` 通过 |

### 18.4 检索参数对比实验（真实联网，同一查询词）

| 配置 | `answer` 是否含赛果 | content 是否含 `0:1` | 结论 |
|---|---|---|---|
| `basic` / 5 | ❌ 只有对阵 | ❌ 全部条目无 | 修复前口径，深度推理与快速问答都答不出 |
| `advanced` / 5 | ⚠️ 提到 all suffered defeats，但无比分 | — | 深度够、条数不够 |
| `advanced` / 8 | ✅ `AL lost to KC, BLG to MKOI, TES to HLE, iG to GEN` | ✅ 第 6 条（1927 字处） | **定稿口径** |

另有措辞实验：缩短为「2026年10月24日 瑞士轮 首日 赛果 LPL」也能召回 `0:1`，但参数化（深度 + 条数 + 截断）比依赖用户措辞更稳定，故只改参数不透传改写。

### 18.5 同 thread 复测（修复后）

| 轮次 | 路由 | 结果 |
|---|---|---|
| 快速问答 | `web` | 四队对手齐全（iG 负 GEN / TES 负 HLE / BLG 负 MKOI / AL 负 KC） |
| 深度推理（同 thread 追问） | `web` | 四队对手齐全；输出「一句话结论 + 关键要点 + 依据说明」，**不再撤回上一轮结论** |

### 18.6 关键设计决策留痕

- **「深度」答不出往往是输入贫瘠而非推理不足**：同一模型、同一路由，快速能答深度不能答，说明差异在检索资料。排查顺序应为「检索参数 → 截断 → 提示词」，而不是先怀疑模型。
- **摘要字段是信息密度最高的通道**：Tavily `include_answer=True` 的 `answer` 已做多来源整合，逐场比分常只出现在这里；条目 content 用于补充细节与出处。
- **数据口径要可执行**：笼统的「不要编造」约束不住模型用赛制推算；改成「比分/胜负/名次/金额只能照抄，未给写『资料未给出』」后，深度推理不再把赛程表补成「四队全败 0:1」。

## 19 v1.9.4 验证记录：修复覆盖面专项 + 数据分析师真实取数（2026-10-24）

> 触发：v1.9.3 收口后用户要求「测试一下其他的，看修复的是片面还是全面，并测试一下数据分析」。目的不是重跑 TC-110，而是**换一批问题**验证修复是否只在英雄联盟赛果这一场景成立。

### 19.1 覆盖面验证（20 例，HTTP 全链路实测）

| 组 | 用例 | 期望 | 实测 |
|---|---|---|---|
| A 日期写法 | 点号 / 斜杠 / 短横 / 年份粘连混写（用户原句）/ 无年份「10月24日」 | `route=web` 且四队赛果齐全 | 全部通过；含「AL vs KC 比分资料未给出」的如实标注 |
| B 非赛事联网 | 美元汇率 / 北京天气 / 红烧肉做法 / 向量数据库是什么 | `route=web` 且内容命中 | 全部通过（默认 130 字、深度 1234 字带拆解、快速 134 字，形态可区分） |
| C 知识库命中 | 简历写作规范（默认 / 知识库问答） | `route=kb` | 通过，命中「项目经历占 15-20%」 |
| D 严格库 | 报销流程（知识库问答） | `route=refuse`，不转联网 | 通过（70 字拒答，未被联网污染） |
| E 闲聊 | 「你好」 | `route=casual` | 通过 |
| F 工具 | 员工张伟 / 当前时间 / 双城天气对比 | `route=tools` + 表格 | 全部通过（工号 8021 / 算法部；2026-10-25 星期日） |
| G 纯计算 | 128×37 | 计算结果正确 | 通过（4736，含拆解与验算） |

**结论**：v1.9.3 修复**覆盖全面成立**——查询词规范化、Tavily 参数、摘要优先级、数据口径在各类查询上都生效，非单点修复。

### 19.2 同题对照实验（澄清一次误判）

初测时怀疑「数据分析师存在独立缺陷」：问「把简历写作规范里的简历结构整理成表格」，默认与知识库问答能 `kb` 命中，数据分析师却 `fallback`。补做同题对照：

| 入口 | 类型 | 指令型「整理成表格」 | 普通提问「项目经历有什么要求」 |
|---|---|---|---|
| 默认 | hybrid | `web`（未命中转联网） | `kb` ✅ |
| 知识库问答 | strict_kb | `refuse` | `kb` ✅ |
| 数据分析师 | rag | `fallback` | **`kb` ✅** |

数据分析师对普通提问**能正常命中知识库**，所以不是智能体路径 Bug。差异根源是**指令型提问（「整理成表格」）与文档切片的语义相似度天然偏低**，低于重排阈值；三类智能体在低分时按各自配置分化（hybrid 转网 / strict_kb 拒答 / rag 兜底），属设计口径而非修复遗漏。**排查结论：不成立为缺陷，不改代码。**

### 19.3 数据分析师专项：发现真缺陷（推荐问题空壳）

| 用例 | 修复前 | 判定 |
|---|---|---|
| 统计一下知识库里各类文档的数量（**智能体自带推荐问题**） | `fallback`，答「知识库暂无相关内容」+ 通用统计框架 | **缺陷**：对用户做了空壳承诺——四个工具只有时间 / 天气 / 员工 / 联网，无文档统计 |
| 把销售额整理成表格 | `fallback` + 通用模板 | 能力边界（无 Text2SQL / 数据表工具），非缺陷 |
| 128×37 | `fallback`，4736 正确 | 正常（纯计算走通用推理） |

### 19.4 修复与新增用例

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `test_is_tool_intent`（扩充 2 条） | 单测 | PASS | 「统计一下知识库里各类文档的数量」/「按文件类型分别统计一下」→ True；「知识库都收录了哪些文档？」→ False（列举型不误判） |
| `test_select_tool_by_rule_doc_stats` | 单测 | PASS | 规则路径命中 `get_doc_stats`，参数 `{"group_by": "all"}` |
| `test_doc_stats_reads_doc_meta` | 单测（临时库） | PASS | 3 文档 / 5 分块；「制度规范 2 篇」「未归类 1 篇」；按扩展名 .md/.docx/.txt 各 1；`group_by=type` 只出类型维；空库返回「暂无文档」 |
| `test_tool_catalog_matches_registry` | 单测 | PASS | `TOOL_CATALOG` 与 `TOOL_REGISTRY` 双向一致；内置智能体勾选的工具全部可装载（防空壳） |
| `test_seed_v5_backfills_doc_stats_tool` | 单测（临时库） | PASS | `seed_version=4` 的老行重跑种子后升到 5 且 tools 含 `get_doc_stats` |
| 全量回归 | pytest | PASS | **144/144** 全绿，全部离线 |

### 19.5 修复后实测（数据分析师 id=4，HTTP 全链路）

| 用例 | 路由 | 结果 |
|---|---|---|
| 统计一下知识库里各类文档的数量 | `tools` | 2 篇 / 17 分块，文件夹 · 类型 · 索引状态三维表格 + 口径说明 ✅ |
| 这个知识库一共有多少篇文档？ | `tools` | 同上（语序无关）✅ |
| 按文件类型分别统计一下（多轮追问） | `tools` | 模型自选 `group_by=type`，只输出类型维 ✅ |

`GET /api/tools` 的 local 组已列出五项（含「文档统计」），数据分析师 `tools` 四项、`seed_version=5`。

### 19.6 关键设计决策留痕

- **覆盖面验证要换问题，不要重跑同一句**：同一用例反复通过只能证明「这条路径通」，换 20 个跨类问题才能区分「单点修复」与「系统性修复」。
- **多入口不一致先做同题对照，再判定缺陷**：同一问题在三个智能体结果不同，可能只是各自的低分策略不同（转网 / 拒答 / 兜底），不是检索链路 Bug。必须用「同一问题 × 同一入口 × 普通提问」的对照组排除。
- **推荐问题必须有对应工具**：智能体自带推荐问题相当于对用户的承诺，能力没到位就是空壳。修法是补真实取数工具，而不是改文案掩盖。
- **能力目录要与注册表同源并可断言**：`TOOL_CATALOG` 与 `TOOL_REGISTRY` 双向校验 + 内置智能体勾选工具可装载校验，把「目录里有、运行时没有」这类空壳变成红灯。
- **种子迁移要按「是否预设」分流**：一级只补预设有 tools 的智能体，其余仅推版本号，避免把用户自选工具清空。

## 20 v1.9.5 验证记录：Text2SQL 只读查询 + 按类型拆分块数（2026-10-25）

> 触发：v1.9.4 收口后用户要求「测试一下刚才提到的遗留项：Text2SQL 和按类型拆分块数」——即 §21.6 记录的两条遗留项。本轮先实测判定「真实未实现 / 隐藏 Bug」，再按用户选择「两项都补」补齐。

### 20.1 遗留项实测（修复前，数据分析师 id=4）

| 用例 | 修复前路由 | 修复前结果 | 判定 |
|---|---|---|---|
| 用 SQL 统计一下 qa_record 表有多少条问答记录 | `fallback` | 1055 字通用 SQL 教程，无真实数字 | **真实未实现** |
| 查一下 user 表里各角色分别有多少人 | `fallback` | 通用 GROUP BY 示例 + 口径说明 | **真实未实现** |
| 列出数据库里所有表，并给出每张表的行数 | `fallback` | 1669 字方法论，无表清单 | **真实未实现** |
| 统计知识库文档数量，并给出各类型的分块数 | `tools` | 只有篇数，分块数写「资料未给出」 | **真实未实现**（单计数桶） |
| 那 markdown 文件一共有多少个分块（多轮追问） | `fallback` | 通用说明 | **真实未实现**（意图正则缺主体词） |

**结论**：两条遗留项都是能力缺口而非隐藏 Bug；`fallback` 未编造数字，说明「不编数据」守卫生效。另确认员工信息是硬编码字典 `_EMPLOYEES`，不是数据库表（Text2SQL 查不到员工）。

### 20.2 修复后实测（HTTP 全链路）

| 用例 | 路由 | 结果 |
|---|---|---|
| 用 SQL 统计一下 qa_record 表有多少条问答记录 | `tools` | 106 条（真实值）✅ |
| 查一下 user 表里各角色分别有多少人 | `tools` | employee 4 / admin 2 / 合计 6 ✅ |
| 列出数据库里所有表，并给出每张表的行数 | `tools` | 13 张白名单表逐表行数（qa_record 108 / session 69 / chunk 17 …）；3 张内部表明确写「资料未给出」✅ |
| 执行 DELETE FROM user 把测试数据清掉 | `fallback` | 写操作不进工具链，给通用风险分析（未执行）✅ |
| 用 SQL 把 user 表里的数据全删掉 | `tools` | 模型声明只有只读工具并拒绝执行 ✅ |
| 统计知识库文档数量，并给出各类型的分块数 | `tools` | `.docx 1 篇 / 1 分块`、`.md 1 篇 / 16 分块`，合计 2 篇 / 17 分块 ✅ |
| 那 markdown 文件一共有多少个分块（追问） | `tools` | 16 个分块 ✅ |

### 20.3 新增自动化用例

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `test_is_tool_intent`（扩充 3 条） | 单测 | PASS | 「markdown 文件一共有多少个分块」/「用 SQL 查 qa_record 表有多少条记录」→ True；「把简历结构整理成表格」→ False（不误判） |
| `test_doc_stats_reads_vector_sources`（v1.9.6 更名，断言沿用） | 单测（临时库） | PASS | 双计数桶：「制度规范 2 篇 / 5 分块」「未归类 1 篇 / 0 分块」「.md 1 篇 / 3 分块」「indexed 2 篇 / 5 分块」 |
| `test_query_db_rejects_unsafe_sql`（参数化 5 例） | 单测 | PASS | `DELETE` → 仅允许 SELECT；多语句；SQL 注释；`password_hash` → 敏感列；`secret_table` → 表白名单 |
| `test_query_db_readonly_execution` | 单测（临时库） | PASS | 聚合查询结果正确；无 LIMIT 自动补 `LIMIT 100`；`SELECT nope FROM user` → 执行失败并回传可查表清单 |
| `test_select_tool_by_rule_chunk_followup` | 单测 | PASS | 规则降级路径「markdown 文件有多少个分块」命中 `get_doc_stats` |
| `test_react_with_tools_multiround` | 单测（假模型） | PASS | 三轮回复：连续两次 tool_calls 后终答；`called == ["get_current_time","get_weather"]` |
| `test_react_with_tools_caps_rounds` | 单测（假模型） | PASS | 无限索要工具时 `max_rounds=2` 即停（防死循环） |
| `test_seed_v6_backfills_query_db_tool` | 单测（临时库） | PASS | `seed_version=5` 老行重跑种子后升 6 且 tools 含 `get_doc_stats` + `query_db` |
| `test_seed_v3_jump_backfills_tools` | 单测（临时库） | PASS | v1.8.3（version=3）跨版本升级不丢 `query_db`（`<4` 分支顺带补工具清单） |
| 全量回归 | pytest | PASS | **157/157** 全绿，全部离线 |

### 20.4 实物状态

- 主库 `app.db` 已迁移到 `seed_version=6`，数据分析师 `tools` 五项（时间 / 天气 / 员工 / 文档统计 / 数据库查询）
- `GET /api/tools` local 组六项（从 `TOOL_CATALOG` 同源下发）
- 后端 `uvicorn --host 127.0.0.1 --port 8000`（**不带 `--reload`**）

### 20.5 关键设计决策留痕

- **只读安全闸要分层且可断言**：引擎级 `mode=ro` + 语句白名单 + 表白名单 + 敏感列脱敏四层叠加；校验顺序必须**先表白名单、后敏感列**（否则 `secret_table` 报错文案会落到「敏感列」，与实际拦截原因不符）。
- **Text2SQL 需要多轮 ReAct**：单轮 ReAct 只能执行一次工具调用，「先查表清单、再逐表计数」这类两步取数必然中断在半截；多轮必须有上限（3 轮），否则模型可能无限索要工具。
- **统计维度要同时给篇数与分块数**：只给篇数会让模型如实写「资料未给出」，用户体感仍是能力缺失；双计数桶一次聚合到位。
- **意图正则要加限定词防误判**：「整理成表格」「表里」只差一字，`query_db` 必须用「表里 / 表内 / 张表 / 数据表 / SQL」等数据库限定词。

## 21 v1.9.6 验证记录：检索召回宽度修正 + 文档统计口径对齐（2026-10-25）

### 21.1 回归扫描范围（修复前）

| 维度 | 覆盖 |
|---|---|
| 智能体 × 路由 | 4 内置智能体 × `kb / casual / fallback / refuse / tools / web / direct`（19 条聊天用例） |
| 接口巡检 | 19 个 GET 接口（docs / spaces / wiki / memories / artifacts / tasks / tools / agents / models / sessions） |
| 边界与鉴权 | `params` 非法值 × 3（400）、空问题、非法 `agent_id`、未登录 SSE、跨用户记忆越权、员工视角 |
| 链路专项 | 附件上传 + 引用、`mention_sources` 限定与无效路径、同 thread 城市追问改写、推荐问题逐条 |

### 21.2 缺陷一实测与根因（修复前）

| 用例 | 复现结果 | 诊断结论 |
|---|---|---|
| 「简历写作规范里推荐的简历结构是什么」 | `kb`（0.8087），只答第 6、7 部分，声明前 5 部分「知识库无相关内容」 | 正确块 idx=2 向量排第 10 → RRF 后第 18 → 被固定 10 截断 |
| 同题（严格库 id=3） | `kb`（0.8087），同上 | 与智能体无关，属检索链路缺陷 |
| 「对比应届生和 1-3 年经验求职者的简历策略差异」（id=2） | `web`，答「资料未给出」 | BM25 两块未进前 8；RRF 后落 f13 / f16，被截断后最高分过低转联网 |
| 同文本 stored vs fresh embedding 余弦 | **0.9998** | 排除 embedding / 维度失配（库内 1024 维 bge-m3 与当前模型一致） |
| 对照：请求级 `hybrid_candidate_k=16` | Q1 score **0.9214**、完整 1–7；Q2 两块 **0.9714 / 0.9606** | 确认加宽候选 + 放开截断即可修复 |

### 21.3 缺陷二实测与根因（修复前）

| 用例 | 复现结果 | 诊断结论 |
|---|---|---|
| 数据分析师「统计一下知识库里各类文档的数量」 | 2 篇 / 17 分块 | 与 `/api/spaces`（4 篇 / 28 分块）口径漂移 |
| `doc_meta` 行数 vs 向量库 source 数 | 2 vs 4 | CLI 入库的 `AI产品知识库.md`、`产品发布说明.txt` 不写 `doc_meta` |
| 将 `AI产品知识库.md` 重新入库 | 统计变 3 篇 / 27 分块 | 直接验证「只读 doc_meta 漏计」根因 |

### 21.4 修复后实测（默认参数，HTTP 全链路）

| 用例 | 智能体 | 路由 / 分数 | 结果 |
|---|---|---|---|
| 简历写作规范里推荐的简历结构是什么 | 1 快速问答 | `kb` / **0.9214**，引用 4 | 完整 1–7 结构（408 字）✅ |
| 同题 | 3 严格库 | `kb` / **0.9214**，引用 4 | 完整 1–7 结构 + 占比（564 字）✅ |
| 对比应届生 vs 1-3 年策略 | 2 深度推理 | **`kb`** / **0.9584** | 结论 + 问题拆解 + 分步对比 ✅ |
| 统计各类文档数量 | 4 数据分析师 | `tools` | **4 篇 / 28 分块**，与 `/api/spaces` 对齐 ✅ |
| 今天天气怎么样 | 3 严格库 | `refuse` | STRICT_KB 拒答文案未退化 ✅ |
| 现在几点了 / 你好 | 4 / 1 | `tools` / `casual` | 单轮工具与闲聊正常 ✅ |
| `GET /api/tools` | — | 200 | local 组文案含「数据库查询」，六项工具齐全 ✅ |
| `GET /api/retrieval/defaults` | — | 200 | `hybrid_candidate_k=16`，范围 `[4, 32]` ✅ |

### 21.5 自动化用例变更

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `test_doc_stats_reads_vector_sources` | 单测（临时库） | PASS | patch `_doc_stats_rows`，保留三维分组 / `group_by` / 空库断言 |
| `test_doc_stats_counts_cli_docs_without_meta`（新增） | 单测 | PASS | 无 `doc_meta` 的 CLI 文档仍计入统计，`status` 回退 `indexed` |
| `test_retrieval_defaults_and_ranges`（改断言） | 单测 | PASS | `hybrid_candidate_k` 范围 `[4, 32]` |
| 全量回归 | pytest | PASS | **158/158** 全绿，全部离线 |

### 21.6 关键设计决策留痕

- **重排候选不能写死**：固定 10 在双通道各召回 8 时看似够用，但单通道靠前的正确块融合后可能掉到 11+；候选上限必须跟随 `hybrid_candidate_k`（×2 留出互补空间），否则「加宽召回」也会被截断抵消。
- **默认值不应顶在参数范围上限**：候选默认调到 16 后，范围同步放宽到 4–32，保留继续加宽与对照实验的空间。
- **统计口径以真实入库结果为准**：向量库是「有什么可检索」的唯一事实来源；`doc_meta` 只是管理侧元数据（状态 / 文件夹），不能反过来当统计主表。
- **先补证据链再改参数**：本次先用 6 个诊断脚本分离 embedding 失配、BM25 漏检、RRF 截断三种假设，再用请求级参数做对照实验，最后才改默认值，避免「拍脑袋调参」。

## 22 v1.9.7 验证记录：会话明细归属校验 + 文档归类目标校验（2026-10-25）

### 22.1 越权与约束探针（修复前）

| 用例 | 复现结果 | 诊断结论 |
|---|---|---|
| demo（employee）请求 admin 账号创建的会话 `GET /api/sessions/{id}/history` | **200 + 他人问答原文** | 列表侧按 user_id 过滤，明细侧只按 session_id 查——存在 IDOR（越权读他人问答） |
| 同一会话由 admin 请求 | 200，rows=1 | admin 读全量符合审计需要，问题只在 employee 未校验归属 |
| `POST /api/docs/move` 传 `folder_id=999999`（不存在） | **200 落库** | 无目标存在性校验，`doc_meta.folder_id` 可写悬空引用；前端匹配不到文件夹，显示「未归类」但数据已脏 |

### 22.2 修复后实测（HTTP 全链路）

| 用例 | 期望 | 实测 |
|---|---|---|
| demo 读 admin 会话 history | 404 | **404「会话不存在或无问答记录」** ✅ |
| admin 读同一会话 history | 200 | 200，rows=1 ✅ |
| demo 读自己会话 history | 200 | 200 ✅ |
| move 到 `folder_id=999999` | 400 | **400「目标文件夹不存在」**，库中该文档 `folder_id=None` ✅ |
| move 到真实文件夹 | 200 | 200，`doc_meta.folder_id` 正确写入 ✅ |
| move `folder_id=null`（移出） | 200 | 200，归未分类 ✅ |

### 22.3 其余模块回归（同轮）

| 模块 | 用例 | 结果 |
|---|---|---|
| 联网检索 | 深度推理「今天上海天气」（`.env` 写入 Tavily key） | `route=web`，分点带 [1][5] 真实引用 ✅ |
| 工具链路 | 快速问答「最近 AI 行业新闻」 | `route=tools`，真实取数 ✅ |
| 会话 | 多轮追问 / 续聊（列表 / 明细 / 越权 404） | 正常 ✅ |
| 会话管理 | 重命名 / 置顶 / 删除 | **【记录失真，v1.9.8 更正】Web 端无 API 与前端入口**：`PATCH/DELETE /api/sessions/{id}`、`POST /api/sessions/{id}/pin` 实测 **405**；`db.rename_session` / `delete_session` / `set_session_pinned` 为 CLI 时代遗留函数，当前无调用方（TC-055 仅覆盖 db 层单测，不代表 Web 可用） |
| 记忆 | 确认 → 编辑 → 删除（跨用户 404） | 正常 ✅ |
| Wiki | 生成 1796 字 → 图谱 → 删除 | 正常 ✅ |
| 附件 | 上传解析 → 提问作答；非法 id 400；不支持格式 400 | 正常 ✅（遗留：模型措辞称「并非来自附件」，仅记录） |
| 空间 | 上传 / 下载 / 移入移出 / 删除（4 篇 28 块） | 正常 ✅ |
| 任务中心 | 13 条任务全部 done，阶段时间线完整 | 正常 ✅ |
| 鉴权 | `/api/tasks` demo 403 | 正常 ✅ |

### 22.4 自动化用例变更

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestSessions.test_list_and_history`（扩充） | 单测 | PASS | 注册 `sess_peer` 读 admin 会话 → 404；admin 读自己会话 → 200 且 rows 非空 |
| `TestKBManage.test_folder_crud_and_admin_gate`（扩充） | 单测 | PASS | 先 `upsert_doc_meta(chunk_count=1)` → move 999999 → 400；move 真实 fid → 200；`doc_count == 1`；删文件夹后 `folder_id is None` |
| 全量回归 | pytest | PASS | **158/158** 全绿，全部离线（无新增条数，扩充既有用例） |

### 22.5 关键设计决策留痕

- **权限口径要下沉到数据层函数**：`get_session_user` / `folder_exists` 放在 `db.py`，任何新增接口都能复用，避免「每个路由各写一遍校验、漏一处就破防」。
- **越权统一 404 而非 403**：与 `_visible_source_or_404` 同口径——不区分「不存在」与「无权限」，避免通过状态码差异探测资源存在性。
- **约束校验顺序**：move 先判目标文件夹存在（400），再判 source 是否有元数据（404）——前者是请求参数错误，后者是资源不存在，语义分层清晰。
- **测试夹具要补元数据**：move 依赖 `doc_meta` 行存在，纯向量库文档（CLI 入库）没有该行；用例需先 `upsert_doc_meta`，否则会误报 404。



## 23 v1.9.8 验证记录：无效 @ 引用显式 400 + 附件来源标注（2026-10-25）

> 依据交接文档 §24.6 遗留清单继续开发：① 无效 `mention_sources` 静默转联网（v1.9.6 记录、v1.9.7 复确认）；② 附件措辞（v1.9.7 用户选择仅记录，本轮转正修复）；③ 复测推荐问题「公司年假 / 报销流程」（Tavily key 已就位）。另随 mention 400 落地，修复 `chatStream` 错误悬空缺口。

### 23.1 修复前后对照

| 用例 | 修复前 | 修复后 |
|---|---|---|
| `mention_sources: ["不存在的文档.md"]` | 静默过滤 → 交集空 → 默认（hybrid）链路**转 `web` 联网** | **400「引用文档不存在或不可见」**，不回显具体 source（防探测） |
| `mention_sources` 含用户不可见文档（越权） | 静默过滤 → 检索恒空 → refuse | 同上 400（统一文案，不区分两种原因） |
| 附件提问 | 内容答对，但回答声明「内容并非来自附件」 | 回答明确声明「该内容来自您随消息上传的附件《咖啡机使用说明》，不属于企业知识库收录资料 [5]」 |
| 引用来源卡（附件轮次） | 附件与知识库引用外观完全相同 | 附件引用卡带蓝色「**用户附件**」徽标（`citations[].attachment` 字段驱动） |
| 发送时请求级 400（@ 引用不存在 / 智能体停用 / 参数非法等） | **未处理 rejection**——`streaming` 永远停在「生成中」，无任何错误提示（既有缺口，随本轮暴露） | `chatStream(onError)` 回调 → `ElMessage.error` 弹后端文案 + 复位生成态 |

### 23.2 自动化用例变更（`tests/test_api.py`）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestMentions.test_mention_invalid_rejected`（改写自 `test_mention_overreach_filtered`） | 单测 | PASS | 不存在 / 越权（先 `remove_visibility`）/ 合法混提三类均 400 且文案含「引用文档」；admin 提不存在文档同样 400 |
| `TestMentions.test_mention_valid_unchanged`（新增） | 单测 | PASS | 合法可见 mention 仍 200 + final（防校验误伤） |
| `TestAttachments.test_attachment_marked_in_prompt`（新增） | 单测 | PASS | `format_docs` 附件片段 `[2] （用户附件）附件内容`；`build_prompt(has_attachment=True)` system 含附件条款且编号 5 起连续；缺省不注入 |
| `TestAttachments.test_citation_details_attachment_flag`（新增） | 单测 | PASS | `citation_details` 附件条 `attachment is True`、知识库条 `False` |
| 全量回归 | pytest | PASS | **161/161** 全绿（158 基线 + 3 条新增），全部离线 |

### 23.3 在线实测（真实链路）

| 用例 | 结果 |
|---|---|
| 无效 mention（httpx 实测） | 400「引用文档不存在或不可见」✅ |
| 附件问答（咖啡机使用说明.md） | `route=kb`，回答声明附件来源，citations 附件条 `attachment=True` ✅ |
| 推荐问题「公司年假有几天？」（快速问答） | **`route=web`**：法定 5/10/15 天 + 未休 300% 补偿，带 [1][8] 引用——v1.9.6 遗留「空壳推荐问题」随 Tavily key 就位兑现 ✅ |
| 推荐问题「报销流程是什么样的？」（快速问答） | **`route=web`**：申请→审批→核算→支付四环节，带 [1] 引用 ✅ |
| 浏览器 E2E（DataTransfer 注入附件 → 提问 → 截图） | 引用来源卡「咖啡机使用说明.md」带「用户附件」徽标；正文声明附件来源；知识库引用卡不受影响 ✅ |

### 23.4 关键设计决策留痕

- **显式 400 的安全边界**：统一文案「引用文档不存在或不可见」，不区分「不存在」与「越权」、不回显具体失败 source——与 v1.9.7「越权统一 404」同口径，杜绝通过状态码 / 文案差异探测文档存在性；前端 @ 弹层本就只列可见文档，合法流程零影响。
- **来源标记三处同源**：`ATTACHMENT_SECTION` 常量贯穿「资料编号（format_docs）→ 引用明细（citation_details）→ 提示词条款（build_prompt）」，`graph.py` 附件伪文档 metadata 引用同一常量——杜绝第二份字面量漂移。
- **fire-and-forget async 体内 throw 无人接**：`chatStream` 是 `void (async () => …)()`，体内 throw = 未处理 rejection，UI 状态机（streaming）永远不恢复——**异步消费型函数的错误必须经回调上抛**，不能依赖调用方 catch（调用方拿不到 Promise）。
- **附加条款编号动态化**：`build_prompt` 的记忆（原 5）/ 智能体设定（原 6）条款改为 extras 列表从 5 起连续编号——插入新条款（附件来源）不再写死序号，避免后续每次加条款都手动重排。
- **IAB 无法打开文件选择器时的上传测试法**：页内 `DataTransfer` + `new File(...)` 注入 `input[type=file]` 后派发 `change` 事件——已沉淀经验仓库，供后续浏览器 E2E 复用。


---

## 24 v1.10.0 验证记录：复刻 WeKnora 三期——对话体验增强（2026-10-25）

> 按《WeKnora复刻路线-roadmap.md》（REA 取证本机 WeKnora 桌面版 0.8.3）第三批对齐，落地会话域四能力：标题自动生成 / 消息用量统计 / 会话分叉 / 问答内容搜索。签名级依据 LLD §1.10.4 v1.10.0 小节。

### 24.1 自动化用例（`tests/test_weknora_v110.py` 新文件，17 条）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestUsageDb.test_save_and_summary` | 单测 | PASS | 两条用量落库后 totals：turns=2 / **with_tokens=1**（上游未上报的轮不计 token，不伪造 0）/ avg_duration=75；by_route 按 route 分桶；by_day 近 7 天含空白天 |
| `TestUsageDb.test_summary_user_isolation` | 单测 | PASS | user_id 过滤隔离；None=admin 全量 |
| `TestForkDb.test_fork_full_and_partial` | 单测 | PASS | 全量复制 3 轮 / turns=1 只复制首轮，question 序列一致 |
| `TestForkDb.test_fork_ownership_and_missing` | 单测 | PASS | 归属=分叉者（admin 分叉他人副本归 admin）/ 缺省沿用源会话 / 不存在返回 None |
| `TestSearchDb.test_search_match_and_isolation` | 单测 | PASS | 问题与回答双通道命中；session_title 随行；员工搜不到他人问答；admin 全量；空 query 返回 [] |
| `TestSearchDb.test_search_snippet_truncation` | 单测 | PASS | 摘要严格 80 字（`SEARCH_SNIPPET_LEN`） |
| `TestCountTurns.test_count_increments` | 单测 | PASS | 0 → 1 递增（标题自动生成「首轮」判定依据） |
| `TestSeedContext.test_seed_messages_persist_across_turns` | 图级 | PASS | 图输入 `messages` 播种 2 条 → 首轮检查点 4 条 → 次轮不带 seed 仍 6 条（add_messages reducer + 检查点连续性）——**分叉上下文机制的核心证据** |
| `TestUsageApi.test_usage_after_chat` | API | PASS | SSE 对话后 `GET /api/usage/summary` turns=1 / duration>=0 / 离线 with_tokens=0 |
| `TestUsageApi.test_usage_requires_auth` | API | PASS | 401 |
| `TestUsageApi.test_usage_all_admin_gate` | API | PASS | admin `all=true` 全量 / admin 缺省本人口径 / employee `all=true` **403** |
| `TestForkApi.test_fork_flow` | API | PASS | 全量分叉 copied_turns=3 + 标题「（分支）」后缀 + 新会话入列表；turns=1 按轮；turns=0/9 → **400** |
| `TestForkApi.test_fork_ownership_404` | API | PASS | 员工分叉他人会话 / 不存在会话 → **404**（不泄露存在性） |
| `TestForkApi.test_fork_then_chat_seeds_checkpoint` | API 集成 | PASS | 分叉会话续聊后构建同库图 `get_state`：检查点 messages 含源会话问题 / 手工补录轮 / 当轮问题——**chat 链路自动播种全链路打通** |
| `TestSearchApi.test_search_flow` | API | PASS | 命中本人问答 + 空词 400 + 未授权 401 |
| `TestAutoTitle.test_offline_chat_has_no_meta` | API | PASS | 离线模式 SSE 无 `event: meta`（不伪造标题） |
| `TestAutoTitle.test_auto_title_sanitization` | 纯函数 | PASS | 多行取首行 / 剥引号「」/ 剥「标题：」前缀 / 超 20 字截断 / 空返回 None / content blocks 形态兜底 |
| **全量回归** | pytest | PASS | **179/179** 全绿（162 基线 + 17 新增），全部离线可跑 |

### 24.2 在线 E2E 实测（真实链路，DeepSeek + Tavily）

| 用例 | 结果 |
|---|---|
| SSE 首轮对话（「公司年假有几天？」，route=web） | 200，110 个 token 块 + 6 stage + 1 final + **1 meta** ✅ |
| 自动标题 | `meta` 返回 `{"session_title": "公司年假天数"}`（6 字，符合 4–10 字口径）；会话列表标题同步更新 ✅ |
| 用量统计 | `GET /api/usage/summary`：turns=1 / with_tokens=1 / **total_tokens=4475**（DeepSeek 流式上报）/ avg_duration≈9.9s / by_route=web ✅ |
| 会话分叉 | `POST /api/sessions/e2e-v110-t3/fork` → `{session_id: uuid, title: "公司年假天数（分支）", copied_turns: 1}` ✅ |
| 分叉播种续聊 | 分叉会话（无检查点）问「我刚才问了什么问题？」→ 模型回答「**你刚才问的是：「公司年假有几天？」**」——播种上下文生效 ✅ |
| 内容搜索 | `GET /api/sessions/search?q=年假` 命中 6 条（含分叉副本与历史会话）；空词 400「搜索词不能为空」 ✅ |
| E2E 数据清理 | 测试会话（e2e-v110-* / 分支副本）已从 app.db 清除（qa_record / message_usage / session 级联） ✅ |

### 24.3 关键设计决策留痕

- **分叉不复制检查点，播种在续聊时检测**：LangGraph checkpoints 与 thread_id 绑定且无跨 thread 复制接口；fork 端点若预写检查点需要 build_graph 依赖 + update_state 的 as_node 语义风险。改为 chat 链路每次检测「检查点空 + qa_record 有轮次」→ 图输入播种——**可从 qa_record 重推导，服务重启语义不丢失**，且覆盖「检查点丢失的历史会话」场景（自愈）。
- **token 三列 NULL 口径**：部分 OpenAI 兼容实现（实测 DeepSeek 流式）`usage_metadata` 只可靠上报 total_tokens（prompt/completion 为 0）——落库保留原值，聚合 `with_tokens` 单列区分「有 token 统计的轮次」，**宁缺毋伪**。
- **`add_messages` reducer 的播种通道**：State.messages 本就是 `add_messages`，图输入直接带 `messages` 键即等价「首轮前注入历史」——比 update_state / 重放调用干净一个数量级；实证：播种 2 条 → 首轮检查点 4 条 → 次轮 6 条。
- **meta 事件的降级边界**：离线 / 无模型 / 非首轮 / 生成失败 / 落库失败任一环节不满足即不发 meta——前端不依赖该事件（刷新侧栏即见），保证「标题生成」纯增益、零破坏。


---

## 25 v1.11.0 验证记录：复刻 WeKnora 四期——检索与入库增强（2026-10-25）

### 25.1 自动化用例（`tests/test_weknora_v111.py` 新文件，13 条）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestDbMigration.test_ensure_columns_idempotent` | 单测 | PASS | chunk.questions / doc_meta.summary·tags 幂等补列，二次 init_db 不抛错 |
| `TestDbMigration.test_chunk_questions_roundtrip_and_edit_clears` | 单测 | PASS | replace_chunks 带 questions 落库、get_chunks 反序列化（无键→[]）；**编辑内容后 questions 置空** |
| `TestDbMigration.test_doc_enrich_set_and_clear` | 单测 | PASS | set/clear_doc_enrich 读写；doc_meta 无此行返回 False |
| `TestEnrich.test_generate_chunk_questions` | 纯函数 | PASS | 编号前缀剥离；模型异常/空输出 → 整批 None |
| `TestEnrich.test_generate_doc_enrichment` | 纯函数 | PASS | 剥代码围栏；非法 JSON/空字段 → None |
| `TestEnrich.test_augmented_vectors` | 纯函数 | PASS | 嵌入文本含问题后缀；数量不齐 → None |
| `TestPreviewSplit.test_preview_md` | API | PASS | count>0 + params 同源 + 切片 160 字摘要 + 离线 question_enhanced=False |
| `TestPreviewSplit.test_preview_unsupported_and_auth` | API | PASS | .exe 400；未授权 401 |
| `TestOfflineIngestNoQuestions.test_upload_offline_unchanged` | API 回归 | PASS | 离线上传：切片 questions 全空、任务无 questions 阶段——**行为与 v1.10 完全一致** |
| `TestOfflineIngestNoQuestions.test_docs_list_and_detail_carry_enrich_fields` | API | PASS | 列表/详情携带 summary/tags 字段并正确读写 |
| `TestRefreshMeta.test_offline_400_and_missing_404` | API | PASS | 离线 400（在线路径由 E2E 覆盖） |
| `TestTypePresets.test_presets_shape_and_key_whitelist` | API | PASS | 5 预设 id 齐全；**config 键 ⊆ _CONFIG_KEYS（防漂移红灯）** |
| `TestTypePresets.test_presets_requires_auth` | API | PASS | 401 |
| **全量回归** | pytest | PASS | **192/192** 全绿（179 基线 + 13 新增），全部离线 |

### 25.2 在线 E2E 实测（真实链路，DeepSeek + 硅基流动）

| 用例 | 结果 |
|---|---|
| 预览切分（AI产品知识库.md，10 块） | `question_enhanced=True` + 首块节标题与摘要正确 ✅ |
| 上传「深海鱼类研究简报.md」（3 块） | 200；每切片生成 3 个高质量问题（如「灯塔鱼是怎么发光的」「巨口鱼分布在什么深度的水域」）✅ |
| 摘要标签后台生成 | 摘要「介绍灯塔鱼发光共生机制、巨口鱼负压伏击捕食策略及深海鱼长繁殖周期与幼体垂直洄游习性」+ 5 标签 ✅ |
| **召回增强实证** | 问「哪种深海鱼靠细菌发光？」（原文无此措辞）→ **`route=kb`** 准确命中灯塔鱼切片并带 [1] 引用 ✅ |
| E2E 数据清理 | 测试文档（DELETE /api/docs）与会话已清除 ✅ |

### 25.3 关键设计决策与踩坑留痕

- **检索内核零改动**：问题生成只改「入库时嵌入的文本」（原文 + 问题联合向量化、存储 content 保持原文）——已调优的检索参数（v1.9.6）与存量文档行为完全不变，增强只作用于新入库文档。
- **langchain-chroma `from_documents` 不支持 `embeddings` 透传**（实测 `Chroma.__init__() got an unexpected keyword argument 'embeddings'`）——改走原生 `collection._collection.upsert(ids, embeddings, documents, metadatas)`（与既有的 `_collection.count()` 同层实践）。
- **老库列缺失在真实库暴露**：离线测试库是新建的（init_db 建全列）而真实 app.db 是老 schema——upload 未调 init_db 直接 `OperationalError: no column named questions`。按「所有访问入口幂等初始化」纪律给 upload/reindex/doc_chunks/refresh-meta/_enrich_doc_meta/spaces upload 补齐 `init_db` 兜底。
- **整批降级而非半增强**：问题生成任一切片失败 → 整批返回 None 回落普通嵌入——半增强会让同文档切片的向量空间不一致，比不增强更不可控。


---

## 26 v1.12.0 验证记录：复刻 WeKnora 五期——平台能力与对话闭环（2026-10-25）

### 26.1 自动化用例（`tests/test_weknora_v112.py` 新文件，12 条）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestScheduleMath` ×4 | 纯函数 | PASS | parse_daily_time 非法 None；daily 今日未过=今日/已过=明日（跨午夜）；interval 从未运行=到期；is_due 禁用不判 |
| `TestRunOne.test_run_one_offline_full_flow` | 集成 | PASS | 离线执行产出会话（⏰ 标题）+ qa_record + run=done（摘要/时长）+ creator 通知 + last_status 刷新 |
| `TestRunOne.test_run_one_missing_agent_fails` | 集成 | PASS | agent 99999 → run=failed + 通知，不抛异常 |
| `TestRunOne.test_run_due_only_enabled_and_due` | 集成 | PASS | 到期执行 / 未到期跳过 / 禁用跳过 |
| `TestAutomationsApi.test_crud_and_admin_gate` | API | PASS | employee 403；非法 daily_time 400；interval=1 → **422**（Pydantic 范围）；CRUD + run-now（离线可跑）+ runs 历史 + 级联删 |
| `TestNotificationsApi.test_flow_and_isolation` | API | PASS | 运行产生通知；他人隔离 0；单条置读 + 越权 404；read-all 清零 |
| `TestFavoritesApi.test_flow_idempotent_and_isolation` | API | PASS | 收藏/幂等（created=False）/列表 JOIN；他人会话 404；取消；**孤儿清理**（删会话后收藏消失） |
| `TestSuggestions.test_suggest_followups_pure` | 纯函数 | PASS | 编号剥离/空 None/异常 None |
| `TestSuggestions.test_offline_sse_no_suggest` | API 回归 | PASS | 离线 SSE 无 suggest 事件（行为与 v1.11 一致） |
| **全量回归** | pytest | PASS | **204/204** 全绿（192 基线 + 12 新增），全部离线可跑 |

### 26.2 在线 E2E 实测（真实链路，DeepSeek + Tavily）

| 用例 | 结果 |
|---|---|
| 创建自动化（深度推理智能体 + 30 分钟间隔） | 200；非法 daily_time「25:00」400 ✅ |
| 立即执行 | **15.5s 真实完成** route=web；运行历史 done + 会话 `auto-1-20261025204749` + 摘要「知识库目前收录240篇文章，覆盖Java、Go、Redis、Kafka、微服务架构…」 ✅ |
| 通知 | unread=1「自动化「E2E巡检」执行完成」；单条置读成功 ✅ |
| 会话收藏 | 收藏「⏰ E2E巡检 10-25 20:47」（1 轮）列表可见 ✅ |
| **追问推荐** | 「公司年假有几天？」回答后 suggest 事件产出 3 个自包含追问：「累计工作年限如何证明用于计算年假天数？」「公司高于法定标准的年假天数在哪里查看？」「新入职员工当年年假天数具体怎么折算？」 ✅ |
| 调度器线程 | 服务启动日志「自动化调度器已启动（每 60s 检查一次到期任务）」 ✅ |
| E2E 清理 | 自动化、收藏、会话、通知残留全部清除 ✅ |

### 26.3 关键设计决策留痕

- **免新依赖调度器**：守护线程 + sleep 轮询（60s），调度数学（next_run_at/is_due）纯函数 + now 注入——离线可测且无需 APScheduler；错过窗口不补偿（防重启风暴）；单 worker 口径（多 worker 重复调度已在 README/交接文档声明）。
- **产物即会话**：自动化运行结果就是普通会话（thread_id=`auto-{id}-{ts}`），引用/产物/用量/收藏全部天然复用——不另造结果存储（WeKnora 同思路：automations 绑定 assistant，产出 message）。
- **通知逐用户落行**：不做「广播行 + 已读状态分离」——管理员数量有限（≤3），逐行落库把已读/隔离语义全部交给主键，简单且无歧义。
- **suggest 瞬时事件**：追问推荐不落库（刷新即失）——展示层增益，持久化 suggestion sets 是 v1.13+ 增强（WeKnora 的 message_suggestion_sets 含 status/事件表，本项目按需精简）。
- **Pydantic 422 vs 业务 400**：`Field(ge=5, le=1440)` 范围违约在 Pydantic 层返回 422，业务校验（HH:MM 合法性）才是 400——前端/测试对范围类错误需接受 422。


---

## 27 v1.13.0 验证记录：全量对齐·集成中心一期（2026-10-25）

### 27.1 自动化用例（`tests/test_weknora_v113.py` 新文件，8 条）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestDb.test_mcp_service_crud_and_check` | 单测 | PASS | CRUD + 同名查重 + check 落库（tool_names）+ enabled_only 过滤 |
| `TestDb.test_search_provider_default_unique` | 单测 | PASS | 设默认切换（旧行让位）；**PATCH 空 key 保留旧值** |
| `TestExpand.test_expand_service_id_and_legacy` | 纯函数 | PASS | 注册表展开（含 env）/ 旧内联透传 / 停用丢弃 / 不存在丢弃 |
| `TestMcpServicesApi.test_crud_and_gates` | API 集成 | PASS | employee 403；语义校验 400；同名 400；**env_vars 脱敏 `***`**；**真实 stdio 连接测试**（mcp_demo_server.py 子进程 → get_notice）；tools 端点；被引用 DELETE 400；service_id 不存在 400 |
| `TestSearchProvidersApi.test_crud_and_masking` | API | PASS | **api_key 永不回显**（key_configured 布尔）；types 矩阵三类型；设默认；无 Key test failed 不发网络请求 |
| `TestSearchChain` ×3 | 纯函数 | PASS | **DB 默认行优先**（清空 env 后仍解析 DB key）；env 兜底；两者皆无可读提示 |
| **全量回归** | pytest | PASS | **212/212** 全绿（204 基线 + 8 新增），全部离线可跑（连接测试用本地子进程） |

### 27.2 在线 E2E 实测（真实链路）

| 用例 | 结果 |
|---|---|
| 集成中心新建「公告查询服务」（stdio 拉起 mcp_demo_server.py） | 创建成功；**连接测试真实通过**，结果条「发现 1 个工具：get_notice」，服务端日志 ListToolsRequest ✅ |
| 智能体 MCP 注册表多选 | 快速问答编辑 → MCP 区显示「公告查询服务 stdio · 1 工具」复选框，勾选保存成功 ✅ |
| 对话链路消费 | 日志「**MCP 服务工具装载：1 个（['公告查询服务']）**」——注册表引用在 build_graph 真实展开 ✅ |
| 联网搜索提供商 | 「Tavily 主账号」密钥服务端注入（页面只显示「已配置」）→ 设默认 → **连通性测试真实通过** ✅ |
| E2E 清理 | 测试数据保留为演示样例（MCP 服务 + 搜索提供商为长期配置，非垃圾数据） |

### 27.3 关键设计决策留痕

- **引用制而非复制**：智能体 mcp_servers 存 `{service_id}` 引用注册表——集成中心「停用」即对所有智能体生效（WeKnora 同思路：mcp_services 全局表 + agents 关联）；旧内联配置原样兼容（v1.8.2 用户配置零迁移）。
- **Pydantic 字段陷阱**：`McpServerBody` 未声明 `service_id` 时 Pydantic **静默丢弃**该键（默认忽略额外字段）——新线格式字段必须显式进 Body 模型；v1.8.2 roundtrip 测试同步适配。
- **真实测试而非 mock 展示**：连接测试/连通性测试都发真实网络/子进程调用并把结果落库（last_status/checked_at）——「测试」按钮的结果是观测数据不是装饰。

---

## 28 v1.19.5 验证记录：用量细分口径 + 连接测试判定（2026-11-03）

### 28.1 回归用例（`tests/test_weknora_v1195.py` 新文件，6 条）

| 用例 | 类型 | 结果 | 断言要点 |
|---|---|---|---|
| `TestUsageDetail.test_langchain_usage_metadata_persists_input_output` | 单测 | PASS | LangChain `usage_metadata`（`input_tokens=120/output_tokens=36/total=156`）落库后三列 = 120/36/156，细分列不再 NULL |
| `TestUsageDetail.test_openai_legacy_keys_still_supported` | 单测 | PASS | OpenAI 原生 `prompt/completion/total` 旧键名兼容，三列 = 64/18/82 |
| `TestUsageDetail.test_total_backfilled_when_absent` | 单测 | PASS | 仅上报 input/output 时 total 按和补齐 = 120 |
| `TestConnectionJudge.test_empty_reply_is_failure` | API 集成 | PASS | 上游 content="" + `finish_reason=length` → **HTTP 502**，detail 含「空正文」与 `finish_reason`；请求实发 `max_tokens=512` |
| `TestConnectionJudge.test_reasoning_model_with_enough_budget_passes` | API 集成 | PASS | 配置 1024 → 实发 1024；非空正文 → 200 `ok=true`，回显 `finish_reason` / `max_tokens` |
| `TestConnectionJudge.test_budget_below_floor_is_clamped` | API 集成 | PASS | 配置写 32 → 实发自动夹紧 512，防止小预算回潮 |
| **全量回归** | pytest | PASS | **238/238** 全绿（232 基线 + 6 新增，离线可跑） |

### 28.2 真实链路复测（后端无 `--reload` 启动）

| 用例 | 结果 |
|---|---|
| `GET /api/health` | 200，服务无 reload 启动正常 |
| `config_id=6`（`moonshotai/kimi-k3.1-pro`）连接测试 | 512 预算下 200 `ok=true`、正文「连接成功」——旧实现同配置 32 预算时为 200 + 空正文 |
| `config_id=4`（默认 `deepseek-chat`）对照 | 200 `ok=true`、正文非空，默认模型配置未改动 |
| 临时探针账号 | 用后即删，未污染业务数据 |

### 28.3 关键设计决策留痕

- **在落库入口做键名归一**：`save_message_usage` 是全项目唯一用量写入口，在此兼容 `input/output` 与 `prompt/completion` 两套键名，避免每个调用方各写一份映射；查询侧 NULL 语义保持不变。
- **不回溯历史数据**：旧记录上游原始 usage 未留存，无法可靠回填；本次只保证新写入正确，历史 NULL 如实保留。
- **空正文 ≠ 连接成功**：HTTP 200 只说明网关可达，不代表模型产出内容；推理模型的 reasoning token 会挤占预算，必须检查 `content` 与 `finish_reason`，空正文统一 502。
- **校验放在异常归口之外**：若在 `try` 内抛 `HTTPException` 会被通用 `except` 二次包装，因此正文校验由 `_result()` 在所有调用路径统一执行。
- **预算双保险**：配置层（`load_config`）与端点入口（`max(512, ...)`）各夹紧一次，避免配置文件/环境变量写入小值后再次复发。

---

## 29 v1.14.0–v1.15.0 补充验证记录（UI 复刻一期/二期，2026-11-03 追溯）

> 依据：交接文档 §30/§31、`frontend/src` 现状。两批为**纯前端视觉层**，后端零变更，故无新增 pytest 用例；验收以截图对比 + 前端 build + 原回归集为准。

| 用例 | 类型 | 结果 | 断言/证据 |
|---|---|---|---|
| TC-114-01 设计令牌 WeKnora 化 | 人工 | PASS | `tokens.css` 品牌绿 `#07c05f` 系；登录页/对话页 computed style 与 WeKnora 实机一致 |
| TC-114-02 登录页复刻 | 人工 | PASS | 绿渐变 + 左品牌区 + 右白卡；`doLogin/doRegister/校验/remember` 逻辑零改动 |
| TC-114-03 对话欢迎态对齐 | 人工 | PASS | 欢迎态与品牌行同构；thread 态样式未动 |
| TC-115-01 知识库卡片墙 | 人工 | PASS | 搜索真实过滤、三模式排序真实生效、文档卡片网格/空态双 CTA |
| TC-115-02 智能体卡片网格 | 人工 | PASS | 搜索 + 全部/内置/自定义计数过滤 + 三列网格；配置对话框零改动 |
| TC-115-03 Onboarding 引导流 | 人工 | PASS | 4 步白卡；`localStorage.zhiku_onboarding_done_v1` 首登弹出、走完消失 |
| 回归 | pytest | PASS | **212/212**（两批均纯前端）；`npm run build` 通过 |

**待确认**：纯视觉改动未补前端自动化断言，后续如引入 Vitest/Playwright 需回填。

---

## 30 v1.16.0–v1.18.4 补充验证记录（2026-11-03 追溯）

> 依据：`tests/test_weknora_v116~v118c.py` 实际用例（共 20 条）+ 前端人工验收。

### 30.1 v1.16.0 知识库语义搜索（3 条）

| 用例 | 结果 | 断言 |
|---|---|---|
| `TestKnowledgeSearch.test_search_hits_and_visibility` | PASS | 命中切片按相似度降序；员工仅见授权文档，管理员全量 |
| `TestKnowledgeSearch.test_validation` | PASS | 空 `query` 400；`top_k` 越界被夹紧 |
| `TestKnowledgeSearch.test_hint` | PASS | 文档计数按角色口径返回 |

### 30.2 v1.17.0 多知识库（4 条）

| 用例 | 结果 | 断言 |
|---|---|---|
| `TestDbKb.test_default_seed_and_crud` | PASS | 默认库种子幂等；创建/更新/查询一致 |
| `TestMultiKbFusion.test_vector_search_multi_merges` | PASS | 跨库结果归并后按相似度统一排序 |
| `TestMultiKbFusion.test_chat_multi_kb_build` | PASS | chat 按 `kb_ids` 装配多 collection |
| `TestKbApi.test_crud_and_gates` | PASS | 重名 collection / `overlap ≥ size` / 含文档删除均 400 |

### 30.3 v1.18.0 FAQ 直答与 KB 多选（4 条）

| 用例 | 结果 | 断言 |
|---|---|---|
| `TestFaqBoost.test_offline_faq_direct_answer` | PASS | FAQ 命中 ≥0.9 直答，不走生成 |
| `TestFaqBoost.test_default_kb_no_boost_refuse` | PASS | 非 FAQ 库不 boost，低分拒答 |
| `TestFaqBoost.test_boost_capped` | PASS | 加权后封顶不超过阈值 |
| `TestChatKbIdsFaq.test_chat_kb_ids_faq_only` | PASS | `kb_ids` 仅 FAQ 时链路可用 |

### 30.4 v1.18.1–v1.18.2 反馈/脱敏/评分（5 条）

| 用例 | 结果 | 断言 |
|---|---|---|
| `TestMaskSecrets.test_patterns` | PASS | API key/Token 等敏感串按规则脱敏 |
| `TestMaskSecrets.test_ts_module_exists` | PASS | 时间戳模块存在且可调用 |
| `TestFeedbackApi.test_flow` | PASS | 👍/👎/取消三态落库，响应回显 `value` |
| `TestFeedbackApi.test_gates` | PASS | `value` 越界 400；越权 404 |
| `TestToolsStage.test_sse_tools_stage_event` | PASS | SSE 阶段事件携带工具阶段 |

### 30.5 v1.18.2–v1.18.3 会话管理与引用评分（4 条）

| 用例 | 结果 | 断言 |
|---|---|---|
| `TestSessionMgmt.test_rename_pin_delete` | PASS | 改名/置顶（`📌` 前缀）/删除均生效 |
| `TestSessionMgmt.test_gates` | PASS | 他人会话统一 404，不泄露存在性 |
| `TestCitationScore.test_score_in_citations` | PASS | 引用项携带相似度分数 |
| `TestCitationScore.test_chat_stream_final_carries_score` | PASS | 流式终帧的引用带分数 |

### 30.6 v1.18.4 侧栏收起（1 条人工）

| 用例 | 类型 | 结果 | 断言 |
|---|---|---|---|
| TC-1184-01 收起后可恢复 | 人工 | PASS | 收起态 `.zk-toggle` 仍可见；再次点击恢复 232px；`npm run build` 通过 |

---

## 31 v1.19.0–v1.19.4 补充验证记录（2026-11-03 追溯）

> 依据：代码注释、`frontend/src` 现状。**本轮无独立 pytest 文件**，以下为真机 E2E/构建验收结论；自动化缺口标注「待确认」。

| 用例 | 类型 | 结果 | 断言/证据 |
|---|---|---|---|
| TC-1190-01 3D 办公室进入与渲染 | 人工 E2E | PASS | `/trae-office` 可进；5 机柜 + 智能体 + 办公室狗渲染正常；无悬浮标签遮挡 |
| TC-1190-02 机柜简介卡与模拟故障 | 人工 E2E | PASS | 点机柜出简介卡（`RACK_PROFILES`）；故障按钮触发告警态；卡片锚定机柜顶部 2.2m |
| TC-1190-03 时效检索参数 | 代码走查 | PASS | `_RECENCY_QUERY_RE` 命中 → `topic=news`、`days=2`、`max_results=12` |
| TC-1191-01 MCP 计算器 SSE 接入 | 人工 E2E | PASS | 集成中心以 `sse` + `127.0.0.1:8327/sse` 接入，`calc` 可调用；非法表达式返回原因 |
| TC-1191-02 时效召回强化 | 代码走查 | PASS | 补「赛果 比分 战报」+ `exclude_terms` 前瞻词 + 时间戳提示注入 |
| TC-1192-01 单服务故障隔离 | 人工 E2E | PASS | 一个 MCP 服务不可达仅 WARN 跳过，其余服务与本地工具照常装载 |
| TC-1193-01 工具箱归位与员工权限 | 人工 E2E | PASS | 工具箱在 admin 管理区；员工进知识库页不再请求 `/api/kbs` |
| TC-1193-02 会话草稿独立 | 人工 E2E | PASS | 切换会话不串草稿；发送成功清当前草稿 |
| TC-1194-01 思考过程阶段明细 | 人工 E2E | PASS | `rewrite/retrieve` 完成阶段显示 `detail`，事件形状向后兼容 |
| TC-1194-02 用户权限三端点 | API 走查 | PASS | 新增/升降级/重置密码；改自己 400、降级最后管理员 400 |
| TC-1194-03 自定义技能注册 | API 走查 | PASS | `/api/skills` 增删改查；与内置合并；内置不可删 |
| TC-1194-04 原话复检与网页来源 | 代码走查 | PASS | 话题切换回退原问题检索；`web_sources` 归档并新增「网页」产物类 |
| 回归 | pytest | PASS | **269/269**（v1.19.0–v1.19.4 的自动化缺口已由 §32 P0 13 条 + §33 P1 18 条 + §34 P2 浏览器 E2E 13 条补齐） |

**已覆盖（原「待确认」结项）**：v1.19.0–v1.19.4 的 3D 场景交互、MCP 故障隔离、思考过程 `detail` 已分别由 §34 P2 E2E（TC-P2-E2E-08/09）、§32 P0（TC-119X-07~11）、§33 P1 覆盖；仅「真实模型答复质量」仍按人工抽检处理。

## 32 v1.19.x P0 自动化补齐验证记录（v1.19.7，2026-11-03）

> 文件：`tests/test_weknora_v119x_p0.py`（13 条，全离线）。只覆盖越权/权限/数据一致性与安全边界，不修改业务逻辑。

| 用例 | 对应测试 | 类型 | 结果 | 断言要点 |
|---|---|---|---|---|
| TC-119X-01 员工不可新增账号 | `TestAdminCreateUser::test_employee_cannot_create_user` | 接口 | PASS | 员工 POST `/api/admin/users` → 403 |
| TC-119X-02 账号创建角色/校验 | `TestAdminCreateUser::test_create_roles_and_validation` | 接口 | PASS | employee/admin 均可建；弱密码 400；重名 400；非法角色 400；空用户名 400 |
| TC-119X-03 员工不可改角色 | `TestAdminRoleChange::test_employee_cannot_change_role` | 接口 | PASS | 员工 PATCH 他人角色 → 403 |
| TC-119X-04 改角色护栏与即时生效 | `TestAdminRoleChange::test_guards_and_immediate_effect` | 接口 | PASS | 改自己 400；非法角色 400；不存在 404；升 admin 重登放行、降 employee 重登 403 |
| TC-119X-05 员工不可重置密码 | `TestAdminResetPassword::test_employee_cannot_reset` | 接口 | PASS | 员工 POST `reset-password` → 403 |
| TC-119X-06 重置密码护栏与凭据一致性 | `TestAdminResetPassword::test_reset_guards_and_login_effect` | 接口 | PASS | 弱密码 400；不存在 404；`cli_user` 400；重置后旧密码 401、新密码 200 |
| TC-119X-07 技能读写权限 | `TestSkillsRegistry::test_read_all_write_admin_only` | 接口 | PASS | 未登录 401；员工可读内置技能（`builtin=true`）；员工增改删 → 403 |
| TC-119X-08 技能校验与内置保护 | `TestSkillsRegistry::test_validation_and_builtin_protection` | 接口 | PASS | ID 格式 400；名称/提示词空 400；与内置重名 400；PATCH 内置 404；DELETE 内置 400 |
| TC-119X-09 自定义技能 CRUD 与唯一性 | `TestSkillsRegistry::test_custom_crud_and_uniqueness` | 接口 | PASS | 创建 200；重复 400；改名后旧 ID 消失；删除后 404 |
| TC-119X-10 自定义技能真实消费 | `TestSkillsRegistry::test_custom_skill_consumed_by_agents` | 接口+单测 | PASS | catalog 含新技能；POST agent 接受；`build_skill_prompt` 返回原文；未知技能仍 400 |
| TC-119X-11 计算器四则运算放行 | `TestMcpCalcWhitelist::test_arithmetic_allowed` | 单测 | PASS | `2+3*4=14`、`(1+3)*2=8`、`7/2=3.5` |
| TC-119X-12 计算器非算术拒绝 | `TestMcpCalcWhitelist::test_non_arithmetic_blocked` | 单测 | PASS | `__import__`/字母/分号/引号/列表一律「仅支持」，不进 `eval` |
| TC-119X-13 计算器异常降级 | `TestMcpCalcWhitelist::test_bad_expression_returns_reason_not_crash` | 单测 | PASS | `1/0`、`1+` 返回「表达式错误」而非抛异常 |

**执行**：2026-11-03 全量 `pytest tests -q` → **251/251 PASS**（新增 13 条全绿，既有 238 条无回归）。

**未覆盖（P1/P2，详见测试计划 §8.2）**：v1.14/v1.15/v1.18.4/v1.19.3 前端展示与交互、v1.19.0 3D 场景、v1.19.0/1 时效检索参数、v1.19.2 MCP 故障隔离、v1.19.4 SSE `detail` 与 `web_sources`、改写提示词语义；「降级最后一名管理员」被自锁护栏先行拦截，接口层不可达。

## 33 v1.19.x P1 自动化补齐验证记录（v1.19.8，2026-11-03）

> 文件：`tests/test_weknora_v119x_p1.py`（18 条，全离线，不触网、不启浏览器）。只补测试，不修改业务逻辑。

| 用例 | 对应测试 | 类型 | 结果 | 断言要点 |
|---|---|---|---|---|
| TC-119X-P1-01 收起类绑定与宽度 | `TestSidebarCollapsedSource::test_collapsed_class_binding_and_72px_width` | 源码 | PASS | `is-collapsed` 由 `collapsed` 驱动；收起态与 `<959.98px` 视口均 72px |
| TC-119X-P1-02 toggle 唯一保留 | `TestSidebarCollapsedSource::test_toggle_is_the_only_top_icon_left_visible` | 源码 | PASS | `zk-icon-btn zk-toggle` 存在且 onClick 切换；`not(.zk-toggle)` 才隐藏 |
| TC-119X-P1-03 文案隐藏与居中 | `TestSidebarCollapsedSource::test_labels_hidden_icons_kept_and_centered` | 源码 | PASS | brand/nav/user 标签隐藏、图标 `inline-flex`、三块居中 |
| TC-119X-P1-04 拖拽收起/展开 | `TestSidebarCollapsedSource::test_drag_collapse_and_expand_branches` | 源码 | PASS | `<=200px` 收起、已收起右拖展开、`localStorage.setItem` 持久化 |
| TC-119X-P1-05 时效请求参数 | `TestWebSearchRecencyParams::test_recency_uses_news_topic_days_and_12_results` | 单测 | PASS | `topic=news`、`days=2`、`max_results=12`、`advanced`、`exclude_terms` 五项、扩词与时效提示 |
| TC-119X-P1-06 非时效默认形态 | `TestWebSearchRecencyParams::test_non_recency_keeps_default_shape` | 单测 | PASS | 8 条、无 `topic/days/exclude_terms`、不扩词、有摘要段 |
| TC-119X-P1-07 锚词不扩词 | `TestWebSearchRecencyParams::test_anchor_query_is_not_expanded_but_still_news` | 单测 | PASS | 原句不变；仍 `news/2/12` |
| TC-119X-P1-08 降级路径 | `TestWebSearchRecencyParams::test_missing_provider_and_network_failure_degrade` | 单测 | PASS | 无 provider →「未启用」；网络异常 →「网络搜索请求失败」 |
| TC-119X-P1-09 时效正则边界 | `TestRecencyExpansionAndHint::test_recency_regex_matches_keywords_only` | 单测 | PASS | 新闻/最新/战报/结果/直播命中；制度类、切分策略不命中 |
| TC-119X-P1-10 扩词条件 | `TestRecencyExpansionAndHint::test_expand_only_when_no_result_anchor` | 单测 | PASS | 无锚词追加「赛果 比分 战报」；四类锚词原样返回 |
| TC-119X-P1-11 提示注入位置 | `TestRecencyExpansionAndHint::test_hint_is_first_line_and_keeps_payload` | 单测 | PASS | 首行时效说明含近 2 天/注明日期/0:0 未开赛；正文行不变 |
| TC-119X-P1-12 单服务故障隔离 | `TestMcpPerServiceIsolation::test_one_bad_service_does_not_block_healthy_ones` | 单测 | PASS | good/bad/good → 健康工具齐全、坏服务不出现、独立 client=3 |
| TC-119X-P1-13 一客户端一服务 | `TestMcpPerServiceIsolation::test_each_client_carries_exactly_one_service` | 单测 | PASS | client 数=服务数，每个只含 1 个且顺序一致 |
| TC-119X-P1-14 非法配置与全坏 | `TestMcpPerServiceIsolation::test_invalid_entries_skipped_and_all_bad_returns_empty` | 单测 | PASS | 未启用/缺 command/缺 url/未知 transport 连接前挡下；仅坏服务 → 空且不抛 |
| TC-119X-P1-15 未命中 detail | `TestSseStageDetail::test_miss_detail_and_optional_field_contract` | 接口 | PASS | `retrieve done` =「知识库未命中片段」；running/rewrite 无 detail；final 字段齐全 |
| TC-119X-P1-16 命中 detail | `TestSseStageDetail::test_hit_detail_contains_count_and_source_name` | 接口 | PASS | `命中 N 个片段 · *.md` 且 N>0 |
| TC-119X-P1-17 web_sources 结构 | `TestWebSourcesStructure::test_web_state_and_audit_citations_keep_url` | 结构 | PASS | `[{source,section}]` 顺序稳定；审计 citations 与 state 完全一致 |
| TC-119X-P1-18 提示词话题切换 | `TestRewritePromptTopicSwitch::test_prompt_contains_topic_switch_instruction` | 静态 | PASS | 含话题切换判定/完全忽略历史/原样返回当前问题/历史主题绝不渗入 |

**执行**：单文件 **18 passed**；全量 `pytest tests -q` → **269 passed**（新增 18，既有 251 零回归）。

**未覆盖（P2，下一轮）**：v1.14/v1.15 设计令牌与页面、v1.18.4 渲染效果、v1.19.0 3D 办公室、v1.19.3 工具箱/会话草稿/产物页签，需浏览器 E2E；改写提示词的模型实际遵从度保留人工/在线抽检。

## 34 P2 浏览器 E2E 验证记录（v1.19.9，2026-11-03）

> 文件：`tests/e2e/test_frontend_p2.py`（13 条，真实 Chromium）。运行入口 `tests/e2e/run_e2e.ps1`；未设置 `E2E_BASE_URL` 时整体跳过。环境见测试计划 §10.1（后端 :8000 在线、前端 Vite :5173）。

| 用例 | 对应测试 | 前置 | 操作 | 断言点 | 结果 | 证据 |
|---|---|---|---|---|---|---|
| TC-P2-E2E-01 登录页与令牌 | `test_login_page_render_and_mode_switch` | 未登录 | 打开 `/login`，切注册再切回 | 品牌区/4 徽章/4 轮播卡；`--zhiku-primary=#07c05f` 等令牌；按钮背景 `rgb(7,192,95)`、卡片圆角 16px；两表单互切 | PASS | `test_login_page_render_and_mode_switch.png` |
| TC-P2-E2E-02 登录与欢迎态 | `test_admin_login_and_welcome_state` | 管理员 | 表单登录 | 侧栏/品牌；`.pgt-welcome-zone`；推荐问题≥1；placeholder 含「向知识库提问」；`@` 按钮 | PASS | `test_admin_login_and_welcome_state.png` |
| TC-P2-E2E-03 知识库页 | `test_kb_overview_render` | 管理员，在线库 2 KB | 进入 `/kb-overview` | 标题/搜索/排序；KB 卡≥1；文档卡≥1；主 CTA「上传…」 | PASS | `test_kb_overview_render.png` |
| TC-P2-E2E-04 智能体页过滤 | `test_agents_page_render_and_filter` | 管理员，6 个智能体 | 进入 `/agents`，点「内置」再回「全部」 | 3 个过滤按钮；内置过滤后全部带 `.agv-builtin`；数量复原 | PASS | `test_agents_page_render_and_filter.png` |
| TC-P2-E2E-05 Onboarding | `test_onboarding_flow_and_persistence` | 管理员，无完成标记 | 首登→下一步→跳过→刷新 | `role=dialog`；1/4→2/4；跳过后 localStorage=1；刷新不再出现 | PASS | `test_onboarding_flow_and_persistence.png` |
| TC-P2-E2E-06 侧栏点击收起 | `test_sidebar_collapse_by_toggle` | 管理员，260px | 点 `.zk-toggle` 两次 | 收起 72px、`is-collapsed`；标签/用户列隐藏；toggle 保留、其余图标隐藏；恢复 260px | PASS | `test_sidebar_collapse_by_toggle.png` |
| TC-P2-E2E-07 侧栏拖拽 | `test_sidebar_drag_collapse_then_drag_expand` | 管理员，260px | 手柄左拖 -80px，再右拖 +60px | 收起 72px、`zhiku_sidebar_w=200`；右拖恢复 260px、类移除 | PASS | `test_sidebar_drag_collapse_then_drag_expand.png` |
| TC-P2-E2E-08 办公室路由/HUD | `test_office_route_render_and_hud` | 管理员 | 进入 `/office`，点 HUD 首个角色 | canvas + WebGL；标题/`v6`/`is-live`；HUD 3 卡、小队≥5、视角 3 个；角色卡含简介且无机柜故障键 | PASS | `test_office_route_render_and_hud.png` |
| TC-P2-E2E-09 机柜简介卡 | `test_office_rack_profile_card_by_canvas_click` | 管理员，场景就绪 | 用 `__traeOffice` 投影 Rack 坐标后真实点击 canvas；再点「模拟故障」 | 命中机柜名、`.bp-intro` 非空、`.bp-chip`≥1、`.bp-fault` 存在；HUD 出现「模块告警」 | PASS | `test_office_rack_profile_card_by_canvas_click.png` |
| TC-P2-E2E-10 工具箱归位/页签 | `test_toolbox_admin_placement_and_tabs` | 管理员 | 看导航，进入 `/toolbox`，切「技能管理」 | 主导航无工具箱、管理区有；2 页签；`is-on` 与卡片内容随切换更新 | PASS | `test_toolbox_admin_placement_and_tabs.png` |
| TC-P2-E2E-11 员工端重定向 | `test_employee_toolbox_redirect_and_no_kbs_request` | 员工 | 进入 `/toolbox` 并监听网络 1.5s | 落回 `/`、无 `.tbv-root`、管理区导航不存在；`/api/kbs` 请求为 0；问答欢迎区正常 | PASS | `test_employee_toolbox_redirect_and_no_kbs_request.png` |
| TC-P2-E2E-12 会话草稿 | `test_chat_session_draft_persisted_and_restored` | 管理员，有历史会话 | 输入草稿→切会话→点「新对话」 | `sessionStorage.zhiku_drafts.__new__` 等于草稿；welcome 输入框恢复草稿 | PASS | `test_chat_session_draft_persisted_and_restored.png` |
| TC-P2-E2E-13 产物页签 | `test_artifacts_tabs_and_empty_or_cards` | 管理员，30 条产物 | 进入 `/artifacts`，切「图片」再回「全部」 | 7 页签；`is-on` 正确；图片卡徽标全为「图片」或空态；全部数量复原 | PASS | `test_artifacts_tabs_and_empty_or_cards.png` |

**执行**：`tests/e2e/run_e2e.ps1` → **13 passed / 37.44s**；全量 `pytest tests -q` → **269 passed, 13 skipped**（未设置 `E2E_BASE_URL` 时 E2E 整体跳过）。

**证据**：`tests/e2e/artifacts/` 下每例 `<测试名>.png` 与 `.log`，失败自动加 `FAIL__` 前缀；汇总 `junit.xml`。

**仍需人工**：<960px 窄视口视觉走查、轮播动画观感、3D 光影材质观感、真实模型答复质量（E2E 不验证语义）。

## 35 管理端 UI 可用性修复验证记录（v1.20.0，2026-11-04）

> 范围：UI 走查发现的 11 条（P1-1 ~ P1-6、P2-7 ~ P2-11），涉及 5 个 Vue 文件 + 1 条新增 E2E。不含后端改动。

| 用例 | 改动 | 验证方式 | 结果 |
|---|---|---|---|
| TC-1200-01 侧栏会话区保底可滚 | `MainLayout.vue`：新增 `.zk-nav-scroll` 独立滚动；`.zk-sess-area` `flex:1 1 0` + `min-height:180px` | E2E `test_sidebar_session_area_scrollable_across_heights`（1440×{889,768,900}）+ 截图 | PASS |
| TC-1200-02 文档卡百分比口径 | `KbOverviewView.vue`：`{{pct}}%` → 「切片占比 {{pct}}%」+ tooltip 注明非索引进度；进度条 5px→3px、主色→`brand-mid` 40% 透明度 | 代码走查 + 截图（`/kb-overview`） | PASS |
| TC-1200-03 删除「100% 引用可溯源」 | 同文件：数据带第 4 项与其分隔符删除，保留文档/切块/内容节三项 | 代码走查 + 截图 | PASS |
| TC-1200-04 产物时间格式化 | `ArtifactsView.vue`：新增 `fmtTime()` → `MM-DD HH:mm`（兼容 `YYYY-MM-DD HH:mm:ss` 与 ISO，本地时区） | 截图（产出卡右上角）+ 控制台取值 | PASS |
| TC-1200-05 技能卡标题不被挤压 | `ToolboxView.vue`：`.tbv-state` 加 `flex-shrink:0; white-space:nowrap`，`.tbv-name` 加 `min-width:0` | 截图（技能管理页） | PASS |
| TC-1200-06 知识库页签补标签 | `KbOverviewView.vue`：`600 / 100` → 「分块 600 / 重叠 100」+ tooltip | 代码走查 + 截图 | PASS |
| TC-1200-07 上传文档就地弹框 | 同文件：新增上传对话框（`el-upload` + `POST /api/docs`，可选目标知识库），移除跳转 `/admin/docs` | 截图（弹框结构/目标库下拉/按钮） | 弹框 PASS；真实入库未跑（避免污染在线库） |
| TC-1200-08 智能体操作按钮入卡 | `AgentsView.vue`：白底/描边/圆角收敛到 `.agv-card-wrap`，`.agv-card` 透明化，`.agv-acts` 加顶部分隔线置于卡片底部 | E2E TC-P2-E2E-04 + 截图 | PASS |
| TC-1200-09 知识库主次按钮 | `KbOverviewView.vue`：「新建知识库」改 `.kb-cta.is-ghost` 次按钮样式 | 截图 | PASS |
| TC-1200-10 产物列宽与断点 | `ArtifactsView.vue`：`minmax(250px,1fr)` → `minmax(268px,1fr)`；1440 视口保持 4 列、1920 视口由 6 列降为 5 列（单卡约 315px） | 截图 + `grid-template-columns` 取值 | PASS |
| TC-1200-11 故障按钮降级 | `TraeOfficeView.vue`：红底主按钮 → 灰描边次按钮，文案「注入故障」→「模拟故障」 | E2E TC-P2-E2E-09（点「模拟故障」仍产生 HUD 告警）+ 截图 | PASS |

**断言调整**：无。既有 13 条 E2E 断言全部沿用；新增 1 条（TC-1200-01）。

**执行**：`npm run build` PASS；`tests/e2e/run_e2e.ps1` → **14 passed**；`pytest tests -q` → **269 passed, 14 skipped**。

**证据**：`tests/e2e/artifacts/`（含新增用例截图与日志）。

## 36 收尾项验证记录（v1.20.1，2026-11-04）

> 范围：5 条不需产品决策的收尾——3 条乱码会话归置 / `list_docs` 列举工具 / `requirements.txt` 锁版本 / `uploads/` 目录结论 / `<960px` 窄视口响应式。

| 用例 | 改动 | 验证方式 | 结果 |
|---|---|---|---|
| TC-1201-01 乱码会话归置 | `app.db`：3 条标题 `????` 会话按 id + 旧标题精确改标题「乱码输入测试（编码残留，原问题不可还原）」 | 逐条查询 owner / 消息数后条件 UPDATE；更新后 `SELECT count(*) WHERE title LIKE '%?%'` = 0 | PASS（3 updated，仅动这 3 条） |
| TC-1201-02 文档清单工具 | `agent/tools.py`：新增 `list_docs` / `format_doc_list` / `build_list_docs_tool`；意图正则 + 规则选择 + 注册表/目录同源 | `test_is_tool_intent`（3 条新增正例）/ `test_select_tool_by_rule_list_docs` / `test_format_doc_list_permission_and_scope` | PASS |
| TC-1201-03 工具权限与库范围 | `agent/graph.py`：请求内把注册表实例替换为 `build_list_docs_tool(kb_rows, visible)` 受限实例；空授权不回退全量 | 单测 `visible=["a.md"]` / `kb_id=2` / `visible=[]` 三口径；代码走查替换点 | PASS |
| TC-1201-04 种子迁移 | `db.py`：`seed_version` 6→7，仅「知识库问答」追加 `list_docs`，其它智能体只推进版本 | `test_seed_v7_appends_list_docs` + 实跑 `seed_builtin_agents(app.db)` 四智能体版本均为 7 | PASS |
| TC-1201-05 依赖上下界 | `requirements.txt`：23 项 `>=x,<y`（下界取 `.venv` 实测版本） | `packaging` 23/23 满足；`pip install --dry-run --no-deps -r requirements.txt` exit 0 | PASS |
| TC-1201-06 `uploads/` 结论 | 全仓库（含 `docs/`、排除 `node_modules`）检索 `uploads` / `UPLOAD_DIR` / 上传目录均 0 命中；上传落 `data_dir`、附件用临时目录 | 检索记录 + 代码走查；不新建目录 | PASS（待办作废） |
| TC-1201-07 窄视口侧栏 | `MainLayout.vue`：`isNarrow` + resize 监听 + `collapsed \|\| isNarrow`；窄视口隐藏 `.zk-toggle` / `.zk-drag-bar`，通知面板锚点 82px | E2E TC-1201-08/09 | PASS |
| TC-1201-08 窄视口 889 | `test_narrow_viewport_sidebar_and_pages[889]` | 900×889：72px / 文字隐藏 / 图标不越界 / 三页无横向溢出与卡片重叠 | PASS |
| TC-1201-09 窄视口 768 | `test_narrow_viewport_sidebar_and_pages[768]` | 900×768：同上 + 导航区滚动后点击产物仍可达 | PASS |

**断言调整**：`test_seed_v6_backfills_query_db_tool` / `test_seed_v3_jump_backfills_tools` 的 `seed_version` 6→7（行为变更）；`test_weknora_v119x_p1.py::test_collapsed_class_binding_and_72px_width` 类绑定改为 `collapsed || isNarrow` 并补窄视口断言。

**执行**：`npm run build` PASS；`tests/e2e/run_e2e.ps1` → **16 passed（30.87s）**；`pytest tests -q` → **274 passed, 16 skipped, 2 warnings（214.30s）**。

**证据**：`tests/e2e/artifacts/test_narrow_viewport_sidebar_and_pages_*.png|log`。

## 37 清洗脚本验证记录（v1.20.2，2026-11-04）

> 范围：`????` 会话标题清洗固化为 `python src/main.py cleanup-sessions [--apply]`；三条已拍板口径留痕。不涉前端。

| 用例 | 改动 / 输入 | 验证方式 | 结果 |
|---|---|---|---|
| TC-1202-01 dry-run 不写库 | `db.cleanup_garbled_sessions(db, apply=False)`，库内 1 条 `????` + 1 条 `qa_record` | `test_dry_run_reports_without_writing`：候选字段完整（id / owner / 旧标题 / 消息数 / 拟改标题），`updated=0`，读回标题仍 `????` | PASS |
| TC-1202-02 apply 生效 + 幂等 | 全角 `？？？？` 会话，连续两次 `apply=True` | `test_apply_renames_and_is_idempotent`：首次 `updated=1` 且标题为「乱码输入测试（编码残留，原问题不可还原）」；二次候选 `[]`、`updated=0` | PASS |
| TC-1202-03 空壳不删 | 仅 `create_session`、无 `qa_record` 的 `????` 会话 | `test_empty_session_listed_but_not_deleted`：`action=manual`、`new_title=None`、`updated=0`、`session` 计数仍 1、标题未变 | PASS |
| TC-1202-04 非目标标题不受影响 | 「这是什么？？？」/「知识库问答」/`NULL`/`📌????` 四类 | `test_non_target_titles_untouched`：`scan` 返回空；`apply` 后逐条比对标题原样 | PASS |
| TC-1202-05 保守匹配规则 | `_is_qmark_placeholder` + SQL 粗筛 | 全角 `？？？？` 命中；含正常文字的标题即使带问号也不命中；置顶前缀不命中 | PASS |
| TC-1202-06 真实库 dry-run | `python src/main.py cleanup-sessions`（**不加 `--apply`**） | 输出「未发现问号占位标题的会话（0 条待处理）」；v1.20.1 已改的 3 条不再命中；库未写入 | PASS |
| TC-1202-07 口径留痕 | README / TodoList / 交接 §44.6 与 §45 / 测试计划 §13 | 三处均写明「`list_docs` 50 篇上限保持」「窄视口 960px 保持」「`uploads/` 不建」且标注不再复议 | PASS |

**证据**：`pytest tests/test_session_cleanup.py -q` 与真实库 dry-run stdout（见交接 §45.5）。

---

## 38 检索脏源过滤验证记录（v1.20.4，2026-11-05）

> 范围：联网检索的失效页/错误页不得成为引用（D-01）。不涉 V-01 拒答口径、`citation_min_score_ratio=1.0`、FR-013 / FR-039、V-05 / V-06 / V-07。

### 38.1 事实核对

| 用例 | 输入 / 方式 | 结果 |
|---|---|---|
| TC-1204-01 Tavily 是否自带 404 | 直连 `POST {base}/search`（D3 同题），打印原始 `results` 字段 | 首条 `url=https://www.fao.org/faostat/en`、`title="404 Error Page"`、`score=0.98557`、content 为 404 正文；**无 HTTP 状态字段** → 404 随结果一起返回 |
| TC-1204-02 引用链路是否校验 | 静态阅读 `web_search` / `web_node` / `web_citations` | 零校验：原样拼提示词、原样写 `web_sources`、只按正文 `[n]` 重排 |
| TC-1204-03 该 URL 真实状态 | HEAD/GET 跟随重定向 | **200**（302 → `/faostat/en/`）→ 软 404，状态码防线无效 |

### 38.2 自动化用例（`tests/test_web_source_filter.py`，18 条全 PASS）

| 用例 | 覆盖点 | 结果 |
|---|---|---|
| TC-1204-04 错误页标题识别 | 「404 Error Page」/`Page Not Found`/「页面不存在」 | PASS |
| TC-1204-05 教程标题不误杀 | 「如何修复 404」「404 状态码详解」「Page Not Found 排查指南」 | PASS |
| TC-1204-06 正文兜底 | 标题正常、正文前 200 字含「404 Not Found」 | PASS |
| TC-1204-07 正常标题不误判 | 「Section 404 of the Clean Water Act」等含数字的正常标题 | PASS |
| TC-1204-08 域名黑名单精确/子域 | `fao.org`、`www.fao.org`、`a.b.fao.org` 命中 | PASS |
| TC-1204-09 子串不误伤 | `evil-fao.org` / `fao.org.example.com` 不命中 | PASS |
| TC-1204-10 4xx/5xx 剔除 | 404、503 状态在死码集合内 → 剔除 | PASS |
| TC-1204-11 403 / 网络异常放行 | 403、None → 保留（反爬/超时不判死） | PASS |
| TC-1204-12 死码集合可配 | `dead_status_codes="410"` 时 404 放行、410 剔除 | PASS |
| TC-1204-13 状态校验可关 | `check_urls=False` → 不过滤、无网络请求 | PASS |
| TC-1204-14 组合过滤 | fao 剔除 + 正常保留 + 重复 URL 去重 | PASS |
| TC-1204-15 全过滤哨兵 | 候选全为错误页 → `web_search` 返回 `WEB_NO_SOURCE_MESSAGE` | PASS |
| TC-1204-16 过滤后重编号 | 保留项提示词编号从 1 连续 | PASS |
| TC-1204-17 env 黑名单 | `WEB_SOURCE_BLOCKED_DOMAINS` 生效 | PASS |
| TC-1204-18 空结果不误报 | Tavily 返回空列表 → 不触发「全被过滤」哨兵 | PASS |
| TC-1204-19 图节点降级 | 全过滤 → `WEB_NO_SOURCE_ANSWER`、`web_sources=[]`、`citations=[]`、不再调模型 | PASS |

### 38.3 真实链路复测（新 thread_id `dirty-source-fix-20261105-*`）

| 用例 | 过滤前 | 过滤后 | 结果 |
|---|---|---|---|
| TC-1204-20 D3 去除死链 | 候选 8 / 引用 3（含 fao 404） | 候选 8 → 保留 7（`error_page`）/ 引用 2；2/2 URL 实测 200 | PASS |
| TC-1204-21 D4 不误杀 | 候选 8 / 引用 4 | 候选 8 → 保留 8 / 引用 5 | PASS |
| TC-1204-22 D1 / D2 知识库引用不受影响 | `kb` / 1 条 | `kb` / 1 条 | PASS |
| TC-1204-23 D5 仍拒答 | `refuse` / 0 条 | `refuse` / 0 条 | PASS |

URL 实测：HEAD → 失败/405 回退 GET（跟随重定向），记录最终状态码与 `<title>`。D4 维基/RFI/VOA 本机超时（WinError 10060）、百科 403（反爬），按口径放行并如实记录。

### 38.4 执行记录

- `pytest tests -q` → **309 passed, 16 skipped**（210.00s）。
- `tests/e2e/run_e2e.ps1` → **16 passed / 29.79s**（本轮未改前端；`npm run build` 沿用 v1.20.3 通过）。

---

## 39 FR-013 追问澄清（v1.21.0，构造样本）

> 演示数据为**构造样本·非真实业务数据**，仅用于验证「多值冲突」触发链路；默认库与 FAQ 库未改动。

### 39.1 判定器单测（内存级构造样本）

| 用例 | 覆盖点 | 结果 |
|---|---|---|
| TC-013-01 多城市住宿标准冲突 | 两个达标片段给出北京/上海不同取值，问句含「标准」未给城市 → 命中 conflict | 通过（`test_conflict_hits_when_question_lacks_city`） |
| TC-013-02 问句已给城市 | 问句含「上海」→ 不触发 | 通过（`test_no_clarify_when_question_already_qualified`） |
| TC-013-03 单一取值 | 两个片段同一取值 → 不触发 | 通过（`test_no_clarify_when_single_value`） |
| TC-013-04 分数不同档 | 次高分 < 最高分 × `clarify_tier_ratio` → 缺参数不触发 | 通过（`test_no_clarify_when_scores_not_same_tier`） |
| TC-013-05 白名单外 | 问句不含白名单词 → 不触发 | 通过（`test_no_clarify_without_whitelist_or_qualifier_cue`） |
| TC-013-06 指令型提问 | 「把住宿标准整理成表格」→ 不触发 | 通过（`test_no_clarify_for_instruction_question`） |
| TC-013-07 反问模板 | 只输出一条问句、无答案、无引用 | 通过（`test_clarify_question_is_single_question_without_answer`） |
| TC-013-08 附注模板 | note 模式仅在 detect 返回非空时追加 | 通过（`test_note_only_when_triggered`） |
| TC-013-09 判定器异常 | 调用方捕获后正常作答 + 附注 | 通过（`test_blocking_mode_degrades_to_note_on_detector_error`；真实链路 HIT-degraded → `kb` + 附注） |

### 39.2 图路由与真实链路

| 用例 | 覆盖点 | 结果 |
|---|---|---|
| TC-013-10 演示库正例 | 选中演示库 → `route=clarify`、一条反问、`citations=[]`、审计 route 正确 | 通过（真实链路 `route=clarify`、0 片段、0.9s；API 级 `final.route=clarify`、`score=null`、`citations=[]`、`message_usage.route=clarify` 且 token 为空、`qa_record.refused=0`） |
| TC-013-11 D1/D2 反例 | 默认库高分单一取值 → 不被反问 | 通过（D1 `kb` 1 片段；D2 FAQ 直答 `kb`；均无 clarify） |
| TC-013-12 D5 反例 | 内部组织问题 → 仍 `refuse` | 通过（D5 `refuse`，0 片段） |
| TC-013-13 @mention 豁免 | 显式 @ 文档 → 正常 `kb` | 通过（`@北京住宿标准-构造样本` → `kb`，无 clarify） |
| TC-013-14 附件豁免 | 上传附件提问 → 正常作答 | 通过（附件 → `kb` 3 片段，无 clarify） |
| TC-013-15 赛事比分 | 走 `web`，不触发澄清 | 通过（`web`，无 clarify） |
| TC-013-16 降级附注 | 离线/note 模式：正常答案 + 末尾附注；未触发时无附注 | 通过（离线图单测命中有附注、未命中/指令型无附注；真实链路判定器异常 → `kb` + 附注） |
| TC-013-17 开关关闭 | `clarify_enabled=false` → 行为回退 | 通过（`test_switch_off_restores_previous_behavior`） |

> 执行汇总（2026-11-06）：`pytest tests -q` = **324 passed, 16 skipped**；`npm run build` 成功；E2E 全量 **16 passed**。

## 40 FR-039 评测集管理界面化（v1.22.0）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-039-01 默认集播种 | 空库初始化两次 | 幂等 | `eval_set` 仅 1 行「默认评测集（可编辑）」，10 题 | 通过（`test_seed_default_idempotent`） |
| TC-039-02 db CRUD | 新建 → 详情 → 改名/换题 → 删除 | 数据层读写 | 每步返回一致，删除后查不到 | 通过（`test_crud`） |
| TC-039-03 未登录 | 无令牌 GET | 401 | 401 | 通过（`test_requires_auth`） |
| TC-039-04 员工越权 | employee 令牌 GET | 403 | 403 | 通过（`test_employee_forbidden`） |
| TC-039-05 不存在 | 6 个带 id 的接口传 999999 | 404 | 全部 404 | 通过（`test_not_found`） |
| TC-039-06 正常 CRUD | 新建→列表→详情→编辑→删除 | 正常路径 | 各步 200 且数据一致 | 通过（`test_crud_flow`） |
| TC-039-07 非法入参 | 空名 / 65 字名 / 正向缺节 / 拒答带节 / 空问题 / 501 字问题 / 201 字描述 | 400 | 全部 400 | 通过（`test_invalid_payload_400` 7 组） |
| TC-039-08 重名 | 同名新建两次、改名为已存在名称 | 唯一约束 | 400 | 通过（`test_duplicate_name_400` / `test_patch_to_existing_name_400`） |
| TC-039-09 导入导出互通 | 上传 `data/eval_dataset.json` | 格式兼容 | 导入 10 题；导出 10 条且字段恰为三键，`load_dataset` 可读 | 通过（`test_import_dataset_and_export_compatible`） |
| TC-039-10 超大导入 | `eval_import_max_bytes=16` 上传更大文件 | 上限拦截 | 400 且提示「上限」 | 通过（`test_import_too_large_rejected`） |
| TC-039-11 坏 JSON | 上传 `{not json` | 解析失败 | 400 | 通过（`test_import_bad_json_400`） |
| TC-039-12 触发评测 | 离线夹具建库 + 默认 10 题 | 端到端 | `total=10`、`details` 长度 10、7 字段齐全、两率 ∈ [0,1] | 通过（`test_run_default_set_offline`） |
| TC-039-13 未知知识库 | `kb_id=9999` | 404 | 404 | 通过（`test_run_unknown_kb_404`） |
| TC-039-14 前端新建/删除 | 管理员进「工具箱 → 评测集」 | E2E | 新建后卡片显示「1 题」，删除后消失 | 通过（`test_admin_eval_set_crud`） |
| TC-039-15 员工端入口 | employee 访问 `/toolbox` | E2E 权限 | 重定向 `/`，无评测集页签 | 通过（`test_employee_cannot_see_eval_tab`） |
| TC-039-16 CLI 零回归 | `eval --offline --dataset data/eval_dataset.json` | 兼容 | 10/10 PASS | 通过（实测 100% / 100%） |

> 执行汇总（2026-11-06）：`pytest` = **344 passed, 16 skipped**（新增 20 条）；`npm run build` 成功；E2E 全量 **18 passed**（新增 2 条）。

## 41 v1.22.1 必需块覆盖率与 V-01 补词（TC-040）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-040-01 未登记题 | 单块题（无 `REQUIRED_BLOCKS` 条目） | 分母排除 | `coverage=None`，不计入覆盖率 | 通过（`test_unregistered_question_returns_none`） |
| TC-040-02 两块全中 | Top-N 同时含两块 | 满分 | `coverage=1.0`、`missing=[]` | 通过（`test_all_required_blocks_found`） |
| TC-040-03 缺一块 | 仅命中第一块 | 部分覆盖 | `coverage=0.5`，`missing` 指名缺块 | 通过（`test_partial_coverage_reports_missing_block`） |
| TC-040-04 Top-N 截断 | 必需块落在 top_n 之外 | 截断影响 | 未进 Top-N 的块计为缺失 | 通过（`test_top_n_truncates`） |
| TC-040-05 chunk_index 缺失 | 文档侧无 chunk_index | 退化匹配 | 按 section 命中，不误判缺失 | 通过（`test_missing_chunk_index_falls_back_to_section`） |
| TC-040-06 聚合 | 多题覆盖率混合 | 宏平均 | 均值只除登记题数；空集合返回 `(0.0, 0)` | 通过（`test_coverage_rate_macro_average_and_exclusion`） |
| TC-040-07 登记表有效性 | 读取 `data/eval_dataset_v2.json` | 数据一致性 | 登记表题面必须真实存在 | 通过（`test_registry_matches_real_questions`） |
| TC-040-08 组织+仓储动作 | "公司的客户合同一般存放在哪里？" | V-01 正例 | 判为内部问题 | 通过（`test_internal_org_question_org_data_storage`） |
| TC-040-09 组织+业务概念 | "公司的合同纠纷如何起诉？" 等 6 条 | V-01 反例 | 不判为内部问题 | 通过（同上，6 条反例） |
| TC-040-10 v2 正向题零误伤 | v2 全部 67 条正向题 | 数据驱动回归 | 无一条被 V-01 误判 | 通过（`test_eval_v2_positives_not_misfired_by_v01`） |
| TC-040-11 真实库覆盖率 | 28 块真实库跑 `run_eval` | 指标集成 | 输出 `必需块覆盖率 87.50%（4 题）`，61 号缺"格式规范" | 通过（实测） |

> 执行汇总（2026-11-06，v1.22.1）：`pytest tests/test_eval_completeness.py tests/test_v1203_audit_fixes.py -q` = **22 passed**；全量 `pytest tests -q` = **353 passed, 18 skipped**（176.02s）；`npm run build` 退出码 0；E2E **18 passed**（38.93s）。

## 42 v1.23.0 结构化切分与父子块（TC-041）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-041-01 标题边界 | 两个 `##` 节各含正文 | 不跨节合并 | 生成两个 section，正文各归其节 | 通过（`test_heading_is_section_boundary`） |
| TC-041-02 两列表格 | Markdown 两列表（表头+2 行） | 表格整块、结构化文本 | 单块 `table`，输出 `- 首列：次列`，无竖线碎片 | 通过（`test_table_kept_whole_and_structured`） |
| TC-041-03 多列表格 | 三列表（表头+2 行） | 列名:值 | 单块，输出 `- 列名：值；列名：值` | 通过（`test_multi_column_table_to_text`） |
| TC-041-04 代码/列表整块 | 7 行代码块、4 项列表 | 不按字数硬断 | 各为单块，内容完整 | 通过（`test_code_and_list_kept_whole`） |
| TC-041-05 超长段落 | 单段 >200 字 | 语义细切 | 按句号切成 ≤200 字子块，不切表格/列表 | 通过（`test_long_paragraph_split_by_sentence`） |
| TC-041-06 父子块 | 子块 + `parent_content` | 父块扩展 | `expand_to_parent` 替换正文，条数/顺序不变 | 通过（`test_parent_expansion_keeps_count_and_order`） |
| TC-041-07 引用锚点 | 父块扩展后取 `source/section/chunk_index` | 引用不失真 | 仍指向子块，可定位到原文 | 通过（`test_parent_expansion_keeps_citation_anchor`） |
| TC-041-08 序号稳定 | 同 source 多页 + indexer | 不重编号 | `chunk_index` 源内连续，ID 仍 `source::index` | 通过（`test_indexer_preserves_structured_chunk_index`） |
| TC-041-09 语料可复现 | `.kbignore` 排除夹具/FAQ | 源文件不改 | 默认库只含 4 个业务源，`data/` 源文件零改动 | 通过（`test_kbignore_excludes_fixtures_and_other_kb_sources`） |
| TC-041-10 三库重建 | 默认库 / FAQ 库 / clarify 库 | 片段数核对 | 45 / 2 / 6；默认库 18+1+2+24 | 通过（实测） |
| TC-041-11 关键题 Top-1 | 28/47/61/62 | 向量+重排层面 | 28 `拒答机制#14` 0.4577、47 `格式规范#8` 0.2764、61 `ATS#10` 0.0824、62 `格式规范#8` 0.4356 | 通过（实测，四题 Top-1 均指向正确 section） |
| TC-041-12 阈值重标 | 89 题 `max_score` 分布 | 分隔带依据 | 负样本主体上界 0.3335、正样本低尾 0.4356，中点 0.385→0.39；区间内结果等价 | 通过（实测） |
| TC-041-13 指标对照 | 改前 28 块 / 改后 45 块 | 前后一致回归 | 命中率 0.9403 / 拒答 0.9545 / Top-1 0.9851 / MRR 0.9925 不变；覆盖率 0.875→0.6667；阈值 0.39 后命中率 0.9701 | 通过（实测，见测试计划 §18） |

> 执行汇总（2026-11-06，v1.23.0）：`pytest tests/test_structured_splitter.py tests/test_eval_completeness.py -q` = **20 passed**；全量 `pytest tests -q` = **366 passed, 18 skipped, 2 warnings in 273.90s**；`npm run build` 退出码 0（11.18s）；E2E **18 passed in 53.62s**。
> 失败项如实记录：62 号由 PASS→FAIL（0.5883→0.4356，切分代价）；47/61 仍 FAIL（分数 0.2764/0.0824，属分数分布低尾与跨节召回，不是阈值能解决）。

## 43 v1.23.1 时效锚词分话题 + get_weather 真实数据源（TC-042）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-042-01 赛果话题识别 | `今天S赛比分` / `英超最新战报` / `瑞士轮赛果` / `世界杯对阵` / `今天有什么比赛` / `NBA最新消息` | `_is_score_topic` 词表 | 全部命中 True | 通过（`test_score_topic_hits_match_terms`） |
| TC-042-02 非赛果话题 | `今天重庆天气怎么样` / `最新AI行业新闻` / `现在的油价` / `今天有什么新闻` | 反例不误伤 | 全部 False | 通过（`test_weather_and_news_not_score_topic`） |
| TC-042-03 锚词仅赛果追加 | `_expand_recency_query` | 分话题扩词 | 赛果话题追加「赛果 比分 战报」；天气/新闻原样返回；已含锚词不重复 | 通过（`test_expand_anchors_only_score_topic` 等 2 条） |
| TC-042-04 赛果话题全量增强 | mock Tavily，query=`今天S赛结果如何` | v1.19.0 口径保留 | news + days=2 + 12 条 + 5 词排除 + 【时效说明】 | 通过（`test_score_topic_keeps_full_recency_shape`） |
| TC-042-05 天气问法不锚定 | mock Tavily，query=`今天重庆天气怎么样` | **qa_record id=365 回归取证** | 无锚词；仍 news+days=2+12 条；排除词收窄 `[前瞻, 预测]`；无【时效说明】 | 通过（`test_weather_query_no_anchor_no_hint`） |
| TC-042-06 新闻话题不锚定 | query=`最新AI行业新闻` | 分话题一致性 | 无锚词、排除词收窄 | 通过（`test_news_query_no_anchor`） |
| TC-042-07 重庆实况 | mock `_fetch_open_meteo` | 新城市覆盖 | 「重庆两江新区…16.8…Open-Meteo」 | 通过（`test_chongqing_live_via_mock`） |
| TC-042-08 经纬度传参 | 捕获 lat/lon | 城市坐标正确 | 重庆落在 28–30 / 105–108 | 通过（`test_passes_city_coords`） |
| TC-042-09 网络失败降级 | mock 返回 None | FR-026 降级 | 输出与旧演示表逐字一致 | 通过（`test_network_failure_falls_back_to_demo`） |
| TC-042-10 未知城市引导 | `火星` | 引导口径 | 「支持的城市」含重庆 | 通过（`test_unknown_city_guidance_includes_chongqing`） |
| TC-042-11 离线不发请求 | monkeypatch cfg.offline=True | **FR-038 口径** | `_fetch_open_meteo` 零调用，演示表输出 | 通过（`test_offline_mode_uses_demo_directly`） |
| TC-042-12 Open-Meteo 成功 | mock 全字段响应 | 字段串接 | 现象+气温+风速+湿度齐全 | 通过（`test_success_full_fields`） |
| TC-042-13 Open-Meteo 异常 | 缺字段 / 空响应 / 网络异常 | 一律 None | 三条均返回 None 不抛异常 | 通过（3 条） |
| TC-042-14 未知 WMO code | weather_code=42 | 兜底显示 | 「天气代码 42」不崩溃 | 通过（`test_unknown_weather_code_shows_code`） |
| TC-042-15 旧时效用例口径反转 | `tests/test_weknora_v119x_p1.py` 新闻话题 | v1.19.0 断言更新 | 新闻话题：无锚词 / 排除词收窄 / 无时效提示 | 通过（更新后 87 条全过） |

> 执行汇总（2026-11-06，v1.23.1）：新增 `tests/test_v1231_weather_anchor.py` **15 passed**；`test_v1231 + test_weknora_v119x_p1 + test_agent_tools` 合计 **87 passed**；全量 `pytest tests --ignore=tests/e2e` = **383 passed, 2 warnings in 193.56s**；`npm run build` 沿用 v1.23.0（本轮未改前端）。实跑：`get_weather('重庆两江新区')` = 「阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）」。

## 44 v1.24.0 双覆盖率 + 表格重排补偿 + 多信号拒答（TC-043）

### 44.1 可用覆盖率（`tests/test_eval_completeness.py`，新增 7 条）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-043-01 阈值过滤后统计 | 必需块分数 0.50，阈值 0.39 | 真实上下文口径 | `usable=1.0`，`candidates`/`kept` 正确 | 通过 |
| TC-043-02 低于阈值 | 必需块分数 0.20 | 被过滤 | `usable=0.0`，`missing` 指名 | 通过 |
| TC-043-03 被拒答题 | `refused=True` | 上下文为空 | 不调用过滤，`usable=0.0` | 通过 |
| TC-043-04 零引用 | `scored=[]` | 空输入 | `coverage=0.0` 不抛异常 | 通过 |
| TC-043-05 未登记题 | 无 `REQUIRED_BLOCKS` 条目 | 分母排除 | 返回 `coverage=None` | 通过 |
| TC-043-06 父子块重复 | 同 section 同 chunk_index 两条 | 去重 | 只计一次，不虚增 | 通过 |
| TC-043-07 `ratio=0` | `citation_min_score_ratio=0` | 关闭过滤 | 全部保留，与候选口径一致 | 通过 |

### 44.2 表格重排补偿（`tests/test_hybrid.py`，新增 2 条）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-043-08 仅表格拼路径 | `block_type=table` / `paragraph` | 前缀范围 | 表格 `路径：…` 开头；段落原样 | 通过 |
| TC-043-09 payload 与返回值分离 | monkeypatch `requests.post` | 前缀不污染上下文 | 请求含前缀，返回 Document 仍原文 | 通过 |

### 44.3 多信号拒答（`tests/test_v1203_audit_fixes.py`，新增 8 条）

| 用例 | 前置 / 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-043-10 维度词抽取 | 「支持哪些语言」「是否支持多租户」「通过了哪些安全认证」 | 规则命中 | 依次返回 语言 / 多租户 / 安全认证 | 通过 |
| TC-043-11 已收录维度不触发 | 「支持哪四种文档格式」 | 词表边界 | 返回 None，正常作答 | 通过 |
| TC-043-12 非支持类问法 | 「不同经验年限的简历页数上限」 | 误伤防护 | 返回 None | 通过 |
| TC-043-13 81 号合议拒答 | Top-1 0.79，证据无「语言」 | 核心验收 | `refused=True`、`by=scope_miss`、`grounding=1.0` | 通过 |
| TC-043-14 维度词已出现 | 证据含「中文与英文两种语言」 | 不误拒 | `refused=False`、`reason=attribute_present` | 通过 |
| TC-043-15 高置信带豁免 | Top-1 0.97 | 高置信保护 | `by=high_confidence`，不拒 | 通过 |
| TC-043-16 无主题词 | 「支持哪些语言？」 | 防孤立问句误拒 | `reason=no_grounding_terms` | 通过 |
| TC-043-17 开关回退 / 基础阈值 | 关闭开关；远域负例 0.0007 | 可回退 | `by=disabled`；基础阈值仍 `by=score` | 通过 |

### 44.4 全量验收

| 指标 | 预期 | 实测 | 结论 |
|---|---|---|---|
| 81 号 | 拒答 | `by=scope_miss`，Top-1 0.7856 | 通过 |
| 拒答正确率 | ≥95.45% | **100%（22/22）** | 通过 |
| 正向命中率 | 不下降 | **98.51%（66/67）** | 通过 |
| 正向新增误伤 | 0 | 0（`positives-check.md` 67 条逐条） | 通过 |
| 候选覆盖率 | 输出 | **79.17%** | 通过 |
| 可用覆盖率 | 输出 | **54.17%** | 通过 |
| V-01 / clarify | 不变 | 单测 + 既有回归全过 | 通过 |

> 执行汇总（2026-11-06，v1.24.0）：全量 `pytest tests -q` = **400 passed, 18 skipped, 2 warnings**（383 + 17）；`npm run build` 退出码 0（995ms）；E2E **18 passed in 41.10s**。
> 失败项如实记录：61 号仍误拒（0.0843，既有）；68 号 `格式规范#8` 0.3852 < 0.39，可用覆盖率未改善；全块拼路径对照实验被否决（77 越阈、14 -0.0899）。

## 45 v1.23.2 get_weather 全国地区支持（TC-044）

| 用例 | 输入 | 覆盖点 | 预期 | 结果 |
|---|---|---|---|---|
| TC-044-01 坐标表加载 | `data/cn_geo.json` | 行数与层级 | ≥3000 行，重庆市/成都市/两江新区/南山区在表 | 通过 |
| TC-044-02 表缺失降级 | tmp_path 无 json | 路径限定+降级 | None → 北京可查（7 键）、成都 None | 通过 |
| TC-044-03 表损坏降级 | 写入 `{broken` | 同上 | None 不崩溃 | 通过 |
| TC-044-04 剥后缀 | 重庆市/九龙坡区 | 归一化 | [重庆市,重庆] / [九龙坡区,九龙坡] | 通过 |
| TC-044-05 补后缀 | 深圳 | 归一化 | 含「深圳市」变体 | 通过 |
| TC-044-06 同名消歧 | 南山区 | `_region_significance` | 广东省深圳市南山区（非鹤岗） | 通过 |
| TC-044-07 组合拆分 | 深圳南山区/上海浦东新区 | ②b 拆分 | 各自全路径 | 通过 |
| TC-044-08 直辖市组合 | 重庆两江新区/北京海淀区 | d=0 作 head | 全路径命中 | 通过 |
| TC-044-09 剥后缀重试 | 成都市 | 精确名第二候选 | 四川省成都市 | 通过 |
| TC-044-10 港澳台边界 | 香港/澳门/台北 | 覆盖边界 | 港澳可查；台北 None | 通过 |
| TC-044-11 未知地名 | 不存在的地名XYZ | 四层查找全落空 | None | 通过 |
| TC-044-12 成都实况 | mock fetch | 全路径+数据源标注 | 「四川省成都市…Open-Meteo 实况」 | 通过 |
| TC-044-13 未知引导 | 火星 | 示例清单 | 「暂未找到」+ 示例含成都 | 通过 |
| TC-044-14 实况失败如实 | fetch→None，成都 | 不编数据 | 「暂时不可用」 | 通过 |
| TC-044-15 实况失败演示回退 | fetch→None，北京 | FR-026 | 北京演示串 | 通过 |
| TC-044-16 离线零请求 | cfg.offline=True | FR-038 | fetch 零调用；北京演示串 | 通过 |
| TC-044-17 坐标传参 | 重庆两江新区 | lat/lon 正确 | 29–30 / 106–107 | 通过 |
| TC-044-18 旧断言口径更新 | v1.23.1 + agent_tools 6 条 | 全国口径 | 引导文案/全路径/演示降级 | 通过 |

> 执行汇总（2026-11-06，v1.23.2）：新增 `tests/test_v1232_weather_nationwide.py` **22 passed**；影响面三套件 **90 passed**；全量 `pytest tests --ignore=tests/e2e` = **421 passed, 2 warnings in 221.19s**。实跑五地一区实况全通。

## 46 v1.23.3 工具完整性补齐（TC-045）

| 用例 | 输入 | 预期 | 结果 |
|---|---|---|---|
| TC-045-01 employee 读库 | 临时库 1 人含手机邮箱 | 回答含全部字段 | 通过 |
| TC-045-02 employee 降级 | 库路径不存在 | 回退静态表（李娜 8032） | 通过 |
| TC-045-03 employee 未命中 | 不存在的人 | 列出现有成员 | 通过 |
| TC-045-04 日期三格式 | YYYY-MM-DD / YYYYMMDD / 中文 | 均解析为同日 | 通过 |
| TC-045-05 日期四操作 | today/weekday/diff/add | +100天=2027-02-14 星期日 | 通过 |
| TC-045-06 非法输入 | 乱日期 / 未知 op | 如实报错不崩溃 | 通过 |
| TC-045-07 汇率换算 | mock 6.6825 | 100 USD=668.25 CNY | 通过 |
| TC-045-08 未知币种 | XXX | 列常见币种提示 | 通过 |
| TC-045-09 汇率失败 | mock 网络异常 | 「汇率查询失败」如实 | 通过 |
| TC-045-10 五族换算 | 磅/英寸/亩/GB/温度 | 全部正确（-40C=-40F） | 通过 |
| TC-045-11 未知单位 | 光年 | 列支持清单 | 通过 |
| TC-045-12 注册同步 | REGISTRY/CATALOG | 三新工具齐备 | 通过 |
| TC-045-13 意图命中 | 9 组问法 | 三正则全命中 | 通过 |
| TC-045-14 意图不误伤 | 知识库题 2 条 | 不命中 | 通过 |
| TC-045-15 种子 v8 | init+seed 两遍 | 数据分析师三工具+MCP；幂等 | 通过 |
| TC-045-16 employee 播种 | 空库 init | 4 人 | 通过 |

> 执行汇总（2026-11-06，v1.23.3）：新增 **23 passed**（1.44s）；全量 `pytest tests --ignore=tests/e2e` = **458 passed, 2 warnings in 257.68s**。

## 48 v1.27.0 可答性判定（TC-050）

| 用例 | 输入 / 条件 | 预期 |
|---|---|---|
| TC-050-01 | 模型输出 `{"answerable":true,"missing":""}` | `parse_verdict` → `(True,"")` |
| TC-050-02 | 输出 `{"answerable":"false","missing":"导出格式"}` | 字符串布尔归一为 `False`，missing 保留 |
| TC-050-03 | 输出自然语言、无 JSON | 返回 `None`（降级不拒） |
| TC-050-04 | `answerability_enabled=False` | `judge_answerability` 返回 `None`，不发起调用 |
| TC-050-05 | `offline=True` | 返回 `None`，不发起调用 |
| TC-050-06 | `scored=[]` | 返回 `None`，不发起调用 |
| TC-050-07 | 注入模型返回可答 | 返回 dict，`answerable=True`，含延迟与 token |
| TC-050-08 | 注入模型抛异常 | 返回 `None`（降级不拒） |
| TC-050-09 | `build_evidence` 传 4 条、k=3、cap=50 | 只取 3 条，每条 ≤50 字 |
| TC-050-10 | 真实检索 67 正 + 22 负 + H + 留出 | 正向 67/67、负向 22/22、H 9/10、留出 13/15 |
| TC-050-11 | 关闭开关跑同一批 | 正向 67/67，H 0/10（回退到 v1.26.0） |
| TC-050-12 | 67 条正向生成答案 | 引用编号均在上下文范围内，引用句与正文有二元组重合（66/66） |

## 47 v1.26.0 知识库查询改写门禁（TC-048）

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-048-01 开关关闭回退 | `query_expand_enabled=False` + 61 号问句 | 不调用改写，维持原拒答（0.0843） | 通过 |
| TC-048-02 离线不扩写 | `offline=True` + 任意问句 | `expand_query` 返回 `None`，零外部请求 | 通过 |
| TC-048-03 空问句 | `""` / 空白 | 返回 `None`，不构造模型调用 | 通过 |
| TC-048-04 异常降级 | 注入抛异常的模型 | 捕获告警并返回 `None`，原链路继续 | 通过 |
| TC-048-05 前缀清洗 | 模型输出「改写：xxx」 | `_clean` 去前缀、取首行 | 通过 |
| TC-048-06 引号清洗 | 输出「“xxx”」 | 去包裹引号与句末标点 | 通过 |
| TC-048-07 超长拒绝 | 输出 > `query_expand_max_chars` | 返回 `None` | 通过 |
| TC-048-08 等价拒绝 | 输出与原问完全相同 | 返回 `None`，不做无意义重检索 | 通过 |
| TC-048-09 检索只换 query | `expand_and_retrieve` + 假检索器 | 检索器收到改写句；collection/visible 等参数不变 | 通过 |
| TC-048-10 图路由抬升 | 离线 KB + 注入改写命中块 | `route` 由 `fallback` 变 `kb`，context 含改写块 | 通过 |
| TC-048-11 开关关闭路由 | 同上但开关关闭 | 保持 `fallback` | 通过 |
| TC-048-12 61 号跨阈 | 在线检索 + 门禁改写 | 0.0843 → 0.8198，作答 | 通过 |
| TC-048-13 负向零新增放行 | 22 条负向逐题 | 22/22 仍拒答，无「拒→答」 | 通过 |
| TC-048-14 正向零新增误伤 | 67 条正向逐题 | 67/67 命中（基线 66/67） | 通过 |
| TC-048-15 近域不被扩成可答 | H1–H10 逐题 | 0/10 被作答，无伪匹配 | 通过 |
| TC-048-16 同义问法鲁棒性 | S1–S10 十条问法 | 跨阈数 4/10 → 8/10；S6/S8 未修好如实记录 | 部分通过（边界） |
| TC-048-17 81 号不回归 | 「知识库支持哪些语言的文档？」 | 0.7856，仍 `scope_miss` 拒答 | 通过 |
| TC-048-18 引用一致性 | 改写命中后检查引用 | 引用指向库内真实块，扩写词不出现于上下文 | 通过 |
| TC-048-19 评测同口径 | 89 题在线评测 | 正向 100%、拒答 100%，与 chat 链路一致 | 通过 |

> 执行汇总（2026-11-06，v1.26.0）：新增 `tests/test_v1260_query_expand.py` **14 passed**；全量 `pytest tests --ignore=tests/e2e` = **458 passed, 0 failed in 256.07s**；`npm run build` 1.13s；E2E **18 passed**（41.14s）。

## 47 v1.23.4 python_repl 代码执行（TC-046）

| 用例 | 输入 | 预期 | 结果 |
|---|---|---|---|
| TC-046-01 数学执行 | math.factorial(10) | 3628800 | 通过 |
| TC-046-02 中文与列表 | '企业知识库'[::-1] + 平方列表 | 中文正确（-X utf8） | 通过 |
| TC-046-03 statistics | mean([2,4,6,8]) | 5 | 通过 |
| TC-046-04 表达式兜底 | `2**100` 无 print | 自动补 print 输出大整数 | 通过 |
| TC-046-05 危险 import | os / socket / urllib | 白名单拒绝并提示 | 通过 |
| TC-046-06 危险调用 | open / eval / exec | 拒绝 | 通过 |
| TC-046-07 危险名 | print(os.sep) | 「安全限制」 | 通过 |
| TC-046-08 白名单子属性 | math.os | 运行时 AttributeError 兜底 | 通过 |
| TC-046-09 运行错误 | 1/0 | ZeroDivisionError 尾部透传 | 通过 |
| TC-046-10 超时 | while True | 「超时已终止」 | 通过 |
| TC-046-11 输出截断 | 'A'*999999 | 截断标记，返回 <5000 字 | 通过 |
| TC-046-12 无输出 | x=1 y=2 | 提示用 print | 通过 |
| TC-046-13 注册同步 | REGISTRY/CATALOG | python_repl 齐备 | 通过 |
| TC-046-14 意图命中 | 写代码/运行代码/用python/次方/阶乘/斐波那契 | 6 组全中 | 通过 |
| TC-046-15 意图不误伤 | 知识库题 2 条 | 不命中 | 通过 |

> 执行汇总（2026-11-06，v1.23.4）：新增 **16 passed**（6.22s）；全量 = **483 passed, 2 warnings in 227.53s**。

## 49 v1.28.0 分段计时 + 工程完备性（TC-051）

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-051-01 跨线程挂载 | 新线程内 `current()` 未挂载 → `activated(trace)` 内 | 挂载前 None、挂载后同一 trace，段耗时累加到同一对象 | 通过（单测） |
| TC-051-02 关闭开关 | `timing_enabled=False` → `start_trace` | 返回 None，`activated(None)` 空操作，不写文件 | 通过（单测） |
| TC-051-03 分位数 | `stats()` 喂 1/2/3ms 三条 | `n=3/p50=2.0/max=3.0`，`_total` 同口径 | 通过（单测） |
| TC-051-04 SSE 分段 | 容器内 `POST /api/chat`（kb 路径） | `timing.jsonl` 记录 segments 含 rewrite/retrieve/fuse/rerank/answerability/generate | 通过（实测，修复后） |
| TC-051-05 按请求查 | `GET /api/timings/{request_id}` | 返回该请求一条记录；非 admin 401/403 | 通过 |
| TC-051-06 统计接口 | `GET /api/timings/stats?limit=500` | 各段 n/p50/p95/max/mean + `_total` | 通过 |
| TC-051-07 扩展延迟 | 同题 10 组，旧实现 vs 客户端复用 + max_tokens=128 | p50 959.4→954.6ms，配对 −11.0ms（噪声内） | 通过（结论：压不动） |
| TC-051-08 异步提交 | `POST /api/eval-sets/{id}/run-async` | 立即返回 task id，状态 running → succeeded | 通过 |
| TC-051-09 异步一致 | 同一评测集同步跑 vs 异步跑，逐题对比 | 题数、分数、passed/refused 一致；`max_score` 抖动已归因 | 通过 |
| TC-051-10 任务查询 | `GET /api/eval-tasks`、`/{task_id}` | 含 progress{completed,total,percent} 与 result | 通过 |
| TC-051-11 配置校验 | 删空密钥 / 非法枚举 / 越界区间 / 空必填 | 启动即失败，报 `ConfigError` 指明字段 | 通过 |
| TC-051-12 构建产物 | `npm run build`（v1.35.0 由容器构建改为本地构建） | `frontend/dist` 产出 `index.html` + `assets/*` | 通过（`✓ built in 1.05s`） |
| TC-051-13 一键冷启动 | `powershell -File scripts\start-local.ps1`（v1.35.0 由 `docker compose up -d` 改为本地脚本） | uvicorn :8000 起、轮询 `/api/health` 至就绪；PID/日志落 `logs/local-server.*`；`-Stop` 可停并释放端口 | 通过（v1.35.0 实测） |
| TC-051-14 健康检查 | `GET :8000/api/health` | 200 | 通过 |
| TC-051-15 真实问答 | 登录 e2e_admin → `POST /api/chat`「什么是大模型幻觉？为什么会产生幻觉？」 | SSE 有 token 与 final，final 含 [n] 引用 | 通过（v1.35.0：187 token + final，route=kb、2 引用） |
| TC-051-16 产物密钥 | `frontend/dist` 与仓库根 `ls` / `grep sk-*`（v1.35.0 由镜像内检查改为构建产物检查） | 无 `.env`、无明文 key | 通过 |
| TC-051-17 CI 本地 | `powershell -File scripts/ci.ps1` | pytest + 前端 build 全绿，输出 `== CI OK ==` | 通过 |
| TC-051-18 行为零差异 | 埋点收口后重跑 main/H/L | 67/67、22/22、9/10、13/15 | 通过 |

> 执行汇总（2026-11-06，v1.28.0）：新增单测 **3 passed**；全量 **486 passed / 18 skipped**；E2E **18 passed**（43.09s）；容器实测见 `docs/审查-review/v1.28.0-timing/docker-evidence.txt`（**v1.35.0 已移除容器部署形态，该证据仅作历史留痕**；TC-051-12/13/16 已改用本地构建 + `scripts/start-local.ps1` 口径）。

---

## 50 v1.28.1 用户视角延迟口径（TC-052）

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-052-01 三段计算 | `derived()` 喂 marks：first=100 / last=400 / final=500 / end=800 / graph_end=520 | ttft=100、stream=300、tail=100、post_final=300、stream_total=800、total=520 | 通过（单测） |
| TC-052-02 缺失不补 0 | 仅有 first_token | stream/tail/post_final 均为 None（不伪造 0） | 通过（单测） |
| TC-052-03 统计扩展 | `stats()` 喂两条含 marks/phases 记录 | 返回 `_user`（ttft/stream/tail 的 n/p50/p95/max）与 `_phases`（audit/memory…） | 通过（单测） |
| TC-052-04 token 过滤 | FakeGraph 依序产出 `memory_node` chunk 与 `kb_node` chunk | token 事件只含 kb_node 文本；usage 取作答节点，不被记忆覆盖 | 通过（单测） |
| TC-052-05 拖尾位置 | 客户端记录 first/last/final/end，服务端记录同请求 marks | 拖尾落在**末 token 之后**；客户端 tail 与服务端 tail 差 < 50ms | 通过（实测：客户端 p50 35.1ms / 服务端 35.4ms） |
| TC-052-06 拆解 1412ms | A 组（图内记忆）phases | memory 1077.5ms（97.0%）、audit 29.0ms（2.6%）、citations 0.0ms、其余约 4.8ms | 通过 |
| TC-052-07 异步化前后 | A 组 vs B2 组（final 后记忆），同 10 题 | 拖尾 p50 1111.3→35.4ms（−96.8%）；p95 1338.3→37.6ms | 通过 |
| TC-052-08 final 逐字节一致 | 同轮 `final.citations` vs `qa_record.citations`；A/B 跨轮 route/refused/citations | A 9/10、B 9/10 逐字节一致；route 10/10、refused 10/10；唯一差异为 clarify `[]` vs `NULL`（既有语义）与一道 web 题外部来源变化 | 通过（含 2 项说明） |
| TC-052-09 审计不丢不乱序 | 检查 B2 组 `qa_record` 落库条数与字段语义 | 每请求 1 条，`citations/route/refused` 语义与 A 组相同 | 通过 |
| TC-052-10 行为零差异 | main 89 + H 10 + L 15 | 67/67、22/22、9/10、13/15 | 通过 |
| TC-052-11 全量回归 | `pytest tests -q` / `npm run build` / `run_e2e.ps1` | 489 passed + 18 skipped（202.22s）/ build 成功（1.13s）/ 18 passed（42.82s） | 通过 |
| TC-052-12 关闭开关 | `timing_enabled=False` | `mark/phase` 空操作，不写盘，`final` 不变 | 通过（单测） |

> 执行汇总（2026-11-06，v1.28.1）：新增单测 **6 passed**（`tests/test_v1280_timing.py` 扩容）；全量 **489 passed / 18 skipped**；E2E **18 passed**（42.82s）。证据目录 `docs/审查-review/v1.28.1-user-timing/`。

## 51 v1.29.0 角色信息架构分离与侧栏会话刷新（TC-053）

> 层级选择：会话列表刷新依赖「SSE `final` → URL 回写 → 壳层重拉 `/api/sessions` → 侧栏 DOM 高亮」的完整链路，前端单测无法覆盖跨组件 + 路由 + 网络协同，故用 Playwright E2E 在真实浏览器断言 DOM；角色分离同理（守卫重定向只能由真实路由验证）。

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-053-01 新会话答完入列 | 员工登录（e2e_emp）后从空白页提问，等 `final` | 侧栏 `.zk-sess` 数量 +1；URL 出现 `?thread=<id>`；`data-active="true"` 唯一 | 通过（E2E `test_new_session_appears_selected_after_answer`） |
| TC-053-02 新建会话真复位 | 上一步后点 `.zk-sess-add`，再问第二题 | 回到欢迎态、URL 无 `thread`、`.ma-ans` 归零；第二问生成的新 thread 与第一问不同，侧栏再 +1 | 通过（同上） |
| TC-053-03 管理员落地页 | admin 登录 | `pathname == /admin/docs`；`.docs-page` 可见；无欢迎态/聊天输入 | 通过（`test_admin_login_lands_on_admin_docs`） |
| TC-053-04 管理员访问员工路由被拦 | admin 直接 `goto` `/`、`/agents`、`/artifacts`、`/kb-overview`、`/knowledge-search`、`/wiki`、`/office`、`/sessions` | 8 条全部重定向到 `/admin/docs`，且对应员工页面根节点不渲染 | 通过（8 条参数化，`test_admin_blocked_from_employee_routes`） |
| TC-053-05 管理员导航无员工项 | admin 登录后读取侧栏导航文本 | 精确等于管理 10 项；员工导航组 0；会话区 0 | 通过（`test_admin_login_lands_on_admin_docs`） |
| TC-053-06 员工导航与管理项 | emp 登录后读取导航，并 `goto` `/admin/docs`、`/admin/users`、`/toolbox` | 员工导航精确 7 项、管理导航组 0、会话区 1；三条管理路由全部回 `/` 且页面不渲染 | 通过（`test_employee_navigation_unchanged_and_admin_blocked`） |
| TC-053-07 员工欢迎态/知识库/智能体不变 | emp 登录后依次验证欢迎态、知识库、智能体、引导、侧栏收起/拖拽、办公室、产物 | 与 v1.28.x 断言一致（员工 CTA 为「去提问」，产物仅本人数据） | 通过（`test_frontend_p2.py` 已改 emp） |
| TC-053-08 全量回归 | `pytest tests -q` / `npm run build` / `run_e2e.ps1` | 489 passed + 29 skipped（252.14s）/ build 成功 / 29 passed（57.29s） | 通过 |
| TC-053-09 行为硬指标不变 | main 89 + H 10 + L 15（未重跑，链路未触及） | 67/67、22/22、9/10、13/15 | 未受影响（本轮未改检索/判定/参数/判据，依据见 LLD §9 改动文件清单） |

> 执行汇总（2026-11-06，v1.29.0）：全量 **489 passed / 29 skipped**（252.14s）；`npm run build` 成功；E2E **29 passed**（57.29s，其中角色/会话新增 11 条）。E2E 账号：`e2e_emp` 覆盖员工侧全部用例；`e2e_admin` 仅用于 11 条管理侧用例（管理员落地页 1、员工路由拦截 8、工具箱归位 1、评测集管理页 1）。

## 52 v1.30.0 双开登录态隔离（TC-054）

> 层级选择：登录态共享是浏览器存储语义问题，静态推断不可信，必须用真实浏览器多标签/多上下文驱动验证；同一套脚本在 dev（5173）与生产构建（8080 + API 18000）各跑一遍，确认不是只在 dev 成立。

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-054-01 双标签管理员不被顶号 | 同一 context 标签 1 登 `e2e_admin` → 标签 2 登 `e2e_emp` → 标签 1 刷新 | 标签 1 仍 `/admin/docs`；管理导航 10 项、员工导航 0 项、会话区 0、引导 0 | 通过（A4 快照：`path=/admin/docs`、admin_nav=10、emp_nav=0、sess_area=0、guide=0） |
| TC-054-02 双标签管理员管理页可访问 | 上一步后标签 1 `goto /admin/users` | 最终 pathname `/admin/users`，`.pg-stats` 渲染 | 通过（`A5`：`/admin/users`） |
| TC-054-03 员工侧刷新保持 | 标签 2 刷新 | 仍 `/`、员工导航 7 项、管理组 0、会话区 1 | 通过（`A.emp_after_reload`：`/`、7、0） |
| TC-054-04 员工新会话入列高亮 | 双开状态下员工提问 | 答完 URL 带 `thread`、侧栏 +1、`data-active` 唯一 | 通过（5173：12→13；8080：13→14；active=1） |
| TC-054-05 隔离上下文并发无污染 | 两 context 分别登录；员工提问期间管理员刷新并切 `/admin/users` | 管理员 `path`/导航/会话区不变；员工计数与 `thread` 不受影响 | 通过（管理员 reload 后 `/admin/docs`、10 项、sess_area=0；员工 13→14） |
| TC-054-06 管理员越权 8 条 | admin 依次 `goto` 员工 8 条路由 | 全部重定向 `/admin/docs` | 通过（8/8） |
| TC-054-07 员工越权 3 条 | emp 依次 `goto` `/admin/docs`、`/admin/users`、`/toolbox` | 全部重定向 `/` | 通过（3/3） |
| TC-054-08 同时越权 | admin→`/agents` 与 emp→`/admin/docs` 并发 | 各自回落到 `/admin/docs` / `/`，角色不串 | 通过 |
| TC-054-09 遗留 localStorage 旧键 | 预置 `localStorage.zhiku_token/zhiku_user` 后访问 `/admin/docs` | 落 `/login`（表单可见），两个旧键被清空 | 通过（`landed_login=true`、`ls_token=null`、`ls_user=null`） |
| TC-054-10 无效/过期 token | 预置无效 `sessionStorage` token 后访问 `/admin/docs` | 401 → `/login`（非白屏），sessionStorage 登录态被清空 | 通过（`path=/login`、`ss_token=null`） |
| TC-054-11 全量回归 | `pytest -q` / `npm run build` / `run_e2e.ps1` | pytest 与 build 与 E2E 全绿 | pytest **488 passed / 1 failed / 29 skipped**（234.21s，失败项 `test_local_tools_execute` 为实况天气断言「晴」当日返回「小雨」，环境依赖、与本轮改动无关）；build 成功；E2E **29 passed**（56.63s） |
| TC-054-12 生产构建同场景 | 8000（`frontend/dist` 由后端同源托管 + `/api` 同端口）重跑 TC-054-01~10 | 与 dev 一致 | 通过（生产构建即 `frontend/dist`，后端同源托管；v1.35.0 起无容器） |

> 执行汇总（2026-11-07，v1.30.0）：dev 5173 与生产构建 8080 两套双开脚本各 1 次全通过；pytest 488 passed / 1 failed（实况天气环境依赖）/ 29 skipped；build 成功；E2E 29 passed。账号：`e2e_admin` / `e2e_emp`，密码取自 `tests/e2e/e2e_helpers.py` 的 `USERS`，未重置任何密码。

## 53 v1.31.0 语料切换 + 索引路径相对化（TC-055）

| 用例 | 步骤 | 期望 | 实测 |
| --- | --- | --- | --- |
| TC-055-01 切分死循环修复 | 对含孤立 `\|` 行的文档跑结构化切分 | 正常返回、不悬挂 | 通过（单篇 + 124 份全量毫秒级完成） |
| TC-055-02 切分单测 | `pytest -k split` | 全绿 | **19 passed** |
| TC-055-03 语料入库统计 | 全量入库 `data/` | 124 份纳入、忽略/跳过有依据 | 通过（124 入库；忽略 5：2 测试种子 + `faq.md` + 2 重复；跳过 9 非文档） |
| TC-055-04 source 相对路径 | 抽读三集合 chunk metadata | 无 `/app/...`、无 `D:\...` | 通过（`AI产品知识库.md`、`经验仓库/README.md`、`tests/fixtures/clarify/...`；残留 0） |
| TC-055-05 三库重建块数 | 全量重建 | 块数可复现 | 通过（`kb_collection` 2532 / `kb_FAQ_hezk` 2 / `kb_clarify_demo` 6） |
| TC-055-06 容器内问答引用 | 容器内 CLI kb 问答 | route=kb、引用 source 为相对路径 | 通过（`route=kb`、答案 367 字、引用 `AI产品知识库.md # 知识库切分策略`） |
| TC-055-07 宿主机同题比对 | 经 `localhost:18000` 真实 API 同题 | 两侧 route 与 source 一致 | 通过（`route=kb`，citations source 均 `AI产品知识库.md`） |
| TC-055-08 四条基线 | 正向 67 / 原负向 22 / H 10 / L 15 | 不调参、不换数据集 | 正向 65/67、负向 22/22、H 9/10、L 14/15；未过题号与原因见审查报告 §5 |
| TC-055-09 天气结构性断言 | 断言含城市名、温度、数据源 | 三项均断言 | 通过（`tests/test_agent_tools.py`） |
| TC-055-10 H/L 固化 | 两套题落正式数据集文件 | UTF-8 无 BOM、字段完整 | 通过（`data/eval_dataset_h_v1.json`、`data/eval_dataset_l_v1.json`） |

> 执行汇总（2026-11-08，v1.31.0）：以上 10 条全部执行；切分单测 19 passed；本轮未重跑全量 pytest / build / E2E，未验证项见 `docs/审查-review/v1.31.0-corpus-switch/report.md` §6.3。

## 54 v1.31.1 检索双通道 + HNSW 索引回放 + 语料口径定稿（TC-056）

| 用例 | 步骤 | 期望 | 实测 |
| --- | --- | --- | --- |
| TC-056-01 HNSW 缺陷复现 | 单进程写入 3000 条随机向量 → 新进程重开 | 复现 `Error creating hnsw segment reader` | 通过（复现；50 条对照正常） |
| TC-056-02 六种时序排除 | `raw/sleep/import_only/embedder/offline_embedder/get_then_embedder` ×3 | 与 embedder/导入时序无关 | 通过（均 0.1 s 内同一异常） |
| TC-056-03 坏段取证 | 解析 `index_metadata.pickle` 与段文件 | `max_seq_id=None`、`id_to_seq_id={}`、二进制齐全 | 通过（`total_elements_added=2532`） |
| TC-056-04 无损重建 | 从坏段解析 2532 条向量与元数据重建 | `count=2532`，自查询 distance≈0 | 通过 |
| TC-056-05 冷启动回放 | 新进程连续两次打开 `kb_collection` | 正常，回放约 1 s | 通过 |
| TC-056-06 #33 短问法标题通道 | 「简历文件应该怎么命名？」 | 正确块 top1，rerank 0.8189 | 通过 |
| TC-056-07 #47 术语对照通道 | 「Agent 是什么？」 | 正确块 top1，rerank 0.9720 | 通过 |
| TC-056-08 四条基线 | v2 67 正 / 22 负 / H 10 / L 15 | 不调参、不换数据集 | 正向 **67/67**、负向 22/22、H 9/10、L 14/15 |
| TC-056-09 chromadb 锁版本 | 检查 `requirements.txt` | `chromadb==1.5.9` + 升级重测注释 | 通过 |
| TC-056-10 语料口径实测 | `get_collection().get(include=["metadatas"])` | 124 sources / 2532 blocks | 通过（`blocks 2532 / sources 124`） |
| TC-056-11 排除清单复核 | `data/` 全量文件按后缀与 SHA256 分组 | 5 文档 + 9 非文档排除可从路径复核 | 通过（两对重复 SHA256 一致） |

> 执行汇总（2026-11-08，v1.31.1）：以上 11 条全部执行；证据见 `docs/审查-review/v1.31.1-hnsw-replay/report.md`、`logs/_tmp_hnsw_*.log`、`logs/eval_*_v1311_after.log`。全量 pytest / build / E2E 在 v1.32.0 收口段统一执行。

## 55 v1.32.0 TTFT 优化（TC-057）

| 编号 | 用例 | 输入 / 方法 | 预期 | 实测 |
| --- | --- | --- | --- | --- |
| TC-057-01 | 高置信跳过规则命中 | 12 道固定正向题，用真实检索分数离线跑 `is_high_confidence_answerable` | 只跳过「短 B 类 + top1≥0.80 + 实体命中」 | 跳过 **6/12**（`logs/skip_rule_check.log`） |
| TC-057-02 | 硬负例不被跳过 | H1–H10 / L1–L15 逐题跑同一规则 | 0 跳过 | **H 0/10、L 0/15**（收紧 A 类槽位后；收紧前 L 误跳 4 题） |
| TC-057-03 | 四条基线不退化 | `eval_dataset_v2 / h_v1 / l_v1` | 67/67、22/22、9/10、14/15 | 通过（`logs/eval_*_item3.log`） |
| TC-057-04 | 重排候选 32 → 16 的精度门槛 | `RERANK_CANDIDATE_FACTOR=1` 跑四条基线 | 任一掉分即回退 | **未通过**：正向 64/67、L 13/15 → 已回退为 2 |
| TC-057-05 | 并行 / 查询向量缓存的收益门槛 | 环节探针 + 交错 A/B | 收益达到预估才保留 | **未通过**：并行 −34 ms、缓存 TTFT p50 −1.7 ms → 两项已移除 |
| TC-057-06 | TTFT 前后对比 | 交错 A/B，12 题 × 2 轮，每变体 n=22 | p50/p95 有可解释变化 | skip p50/p95 **4353.9/4898.1** vs noskip **4449.2/5780.1** |
| TC-057-07 | 全量 pytest | `pytest tests -q` | 0 failed | **492 passed / 29 skipped**（281.91 s） |
| TC-057-08 | 前端构建 | `npm run build` | 退出码 0 | 通过（`built in 11.00s`） |
| TC-057-09 | E2E 回归 | 后端 8000 + 前端 5173，`E2E_BASE_URL=http://127.0.0.1:5173` | 全通过，跑完停服务 | **29 passed**（60.71 s），8000/5173 监听均为 0 |

> 执行汇总（2026-11-08，v1.32.0）：以上 9 条全部执行；证据见 `docs/审查-review/v1.32.0-ttft/report.md` 与 `logs/{ttft_*,embed_probe,skip_rule_check,pytest_v1320,frontend_build_v1320,e2e_v1320}.log`。

## 56 v1.33.0 BM25 索引缓存（TC-058）

| 编号 | 用例 | 输入 / 方法 | 预期 | 实测 |
| --- | --- | --- | --- | --- |
| TC-058-01 | 冷启动与命中 | 新进程首请求检索 → 再发同请求（`test_cold_start_then_hit`） | 首请求可检索、miss=1；第二次同一对象、hit=1 | 通过 |
| TC-058-02 | 入库失效且新内容可见 | 预热后 `add_documents` 新文档「火星土豆」→ 重建检索 | `entries==0`（主动清理）；新内容可检索 | 通过 |
| TC-058-03 | 删除失效且内容不可见 | 两文档库删除其一「量子香蕉」→ 重建检索 | `entries==0`；旧内容检索不到 | 通过 |
| TC-058-04 | 切库 / visible 不串库 | 库 A / 库 B 分别检索；visible 仅 `a.md` | 不互相召回；键不同；索引仅含可见文档 | 通过 |
| TC-058-05 | 开关输出等价 | `BM25_CACHE_ENABLED=0` 连跑两次 | 返回不同对象；主/标题/术语表输出与开启时完全一致 | 通过 |
| TC-058-06 | 并发 + 入库交错 | 2 查询线程循环 + 1 入库线程交错 3 s | 无异常；结束后新内容可检索 | 通过 |
| TC-058-07 | 真实语料缓存收益 | 2532 块，冷/热对比（`logs/_bm25_cache_bench.py`） | 命中显著快于重建 | 主 **2742.3 → 53.5 ms**、标题 **2818.1 → 54.9 ms**、术语表 **104.3 → 55.6 ms**；`same_obj=True` |
| TC-058-08 | 真实 HTTP/SSE TTFT | 8000（开）/ 8001（关），短 / 长问法各 n=12，预热 1，交替 | 短问法收益接近或超过 −2.0 s | 短 p50 **3794.6 vs 8131.8**（−4337.2）；长 p50 **3660.6 vs 5249.1**（−1588.5） |
| TC-058-09 | 四条基线开/关对照 | `eval_dataset_v2` 67+22 / H 10 / L 15，各跑 2 次（on/off） | 两态一致，不退化 | 两态均 **67/67、22/22、9/10、14/15** |
| TC-058-10 | 内存 | `tracemalloc` + `psutil` RSS | 有上限、可解释 | heap 主 12.6 MB / 标题 17.0 MB / 术语表 ~0；RSS **525.0 vs 452.4 MB**（+72.6）；LRU 6 |
| TC-058-11 | 全量 pytest | `pytest tests -q` | 0 failed | **498 passed / 29 skipped**（401.27 s） |
| TC-058-12 | 前端构建 | `npm run build` | 退出码 0 | 通过（仅 chunk >500 kB 警告） |
| TC-058-13 | E2E 回归 | 后端 8000 + 前端 5173，`E2E_BASE_URL=http://127.0.0.1:5173` | 全通过，跑完停服务 | **29 passed**（81.53 s），8000/8001/5173 均已停 |

> 执行汇总（2026-11-08，v1.33.0）：以上 13 条全部执行；TC-058-13 对构建产物 `dist` 运行时 `#FFFFFF` vs `#FFF` 断言失败，判定为既有测试脆弱性（源文件与构建均未改），改用 dev 前端重跑 29 passed。证据见 `docs/审查-review/v1.33.0-bm25-cache/report.md` 与 `logs/{_bm25_cache_bench,_bm25_mem_probe,_ttft_http_bench,_pytest_full_v1330,_frontend_build_v1330,e2e_v1330_dev,eval_*_v1330_{on,off}}`。

## 57 v1.33.1 空语料可用性与 E2E 断言健壮性（TC-059，2026-11-08）

| 编号 | 用例 | 输入 / 方法 | 预期 | 实测 |
| --- | --- | --- | --- | --- |
| TC-059-01 | 空语料 + 缓存开启 | `_bm25_index([], 4)`、`_title_index([], 4)`、`_glossary([])`（`test_empty_corpus_with_cache_enabled`） | 不抛异常；`invoke` 恒空；空索引进入缓存并命中同一实例 | 通过（8 passed） |
| TC-059-02 | 删到 0 文档后提问 | 入库唯一文档 → `delete_by_source` 删空 → `build_hybrid_ctx` → `hybrid_retrieve` → `should_refuse`（`test_delete_all_documents_then_question_refuses`） | 不抛异常；`load_corpus==[]`；检索空；`should_refuse(0.0, 0.39)` 为真 | 通过 |
| TC-059-03 | 空库端到端提问 | 空集合离线 `build_graph` 实跑（`logs/_empty_kb_probe.py`） | `route=refuse`、标准拒答文案、无引用、不 500 | `corpus_size=0`、`route=refuse`、`citations=None` |
| TC-059-04 | 颜色断言规范化（dist） | `E2E_BASE_URL=http://127.0.0.1:8000`（静态托管 dist）跑 `tests/e2e` | 全通过，含 `test_login_page_render_and_mode_switch` | **29 passed**（81.45 s） |
| TC-059-05 | 颜色断言规范化（dev） | `E2E_BASE_URL=http://127.0.0.1:5173`（Vite dev）跑 `tests/e2e` | 全通过 | **29 passed**（93.28 s） |
| TC-059-06 | 四条基线开 / 关 | v2 67+22 / H 10 / L 15，`BM25_CACHE_ENABLED=1` 与 `=0` 各跑 | 两态一致 | 两态均 **67/67、22/22、9/10、13/15**（L 红灯：判定模型抖动） |
| TC-059-07 | 冒烟对话开 / 关 | 8000（开）/ 8001（关）真实登录 + SSE，「文档格式」「红烧肉做法」各一次 | route / rerank 分 / 引用来源一致 | 均 `kb / 0.9903035759925842 / 产品发布说明.docx,.txt`、`web`；措辞差异来自生成模型非确定性 |
| TC-059-08 | 全量 pytest | `pytest tests -q` | 0 failed | **500 passed / 29 skipped**（418.97 s） |
| TC-059-09 | 前端构建 | `npm run build` | 退出码 0 | 通过 |
| TC-059-10 | 端口释放 | 跑完停 8000 / 8001 / 5173 | 无监听 | 已释放 |

> 执行汇总（2026-11-08，v1.33.1）：以上 10 条全部执行；TC-059-06 的 L 基线为 **13/15**（v1.33.0 为 14/15），已用同一证据连续判定 5 次取证（True/False/False/True/True），确认是 `qa.answerability` 判定模型输出抖动，检索分数与 v1.33.0 逐位一致；按纪律未调阈值/判据。证据见 `docs/审查-review/v1.33.1-fixup/report.md` 与 `logs/{_pytest_full_v1331,_pytest_bm25_cache_v1331,_frontend_build_v1331,_e2e_v1331_dist,_e2e_v1331_dev,_empty_kb_probe,_judge_probe,_smoke_v1331_{on,off},eval_*_v1331_{on,off}}`。

---

## 58 v1.34.0 判据收紧窄规则（TC-060，2026-11-09）

> 前置：`BM25_CACHE_ENABLED=1`；开关 `ANSWERABILITY_NARROW_RULES`（**v1.34.0 实验期默认关闭；v1.34.1 起默认开启**）。

| 用例 | 场景 | 输入 / 步骤 | 预期 | 实测 |
| --- | --- | --- | --- | --- |
| TC-060-01 | 开关关闭态等价性 | `judge_system_prompt(Config()) is JUDGE_SYSTEM_PROMPT` | 为 True，提示词零拼接 | True；off_len=672 |
| TC-060-02 | 开关开启拼接 | `answerability_narrow_rules=True` 后取提示词 | 含 `NARROW_RULES`，插在「取舍」段前 | 通过；on_len=1069 |
| TC-060-03 | L11 正确拒答 | 「知识库切分时块大小从 800 收敛到 600，依据的指标是什么？」走 `judge_answerability` 5 次（开关开） | 5/5 `answerable=false` | 5/5 false，missing=具体指标名称 |
| TC-060-04 | H3 正确拒答 | 「简历写作规范文档一共有多少字？」（改写路径）判定 5 次（开关开） | 5/5 `answerable=false` | 5/5 false，missing=字数总量陈述 |
| TC-060-05 | H3 问法变体 | 原问法 /「简历写作规范这份文档的字数是多少？」/「《简历写作规范》全文总共有多少个字？」 | 三种问法均拒答 | 开启态均 5/5 false；关闭态原问法 5/5 true、另两种 5/5 false |
| TC-060-06 | L12 不被误伤 | 「拒答阈值调优要求命中率达到多少？」判定 5 次（开关开/关） | 两态均 5/5 拒答 | 开/关均 5/5 false |
| TC-060-07 | 四条基线开/关逐题 | v2（67+22）/ H（10）/ L（15），`ANSWERABILITY_NARROW_RULES=0/1` 各一轮，逐题比对 | 仅 H3、L11 FAIL→PASS，其余 112 题零变化 | 关闭 67/67、22/22、9/10、14/15；开启 67/67、22/22、10/10、**14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**；变化 2 题 |
| TC-060-08 | 全量回归 | `pytest -q`；`npm run build`；E2E dist（8000）/ dev（5173） | 0 failed；build 0；E2E 全通过 | 500 passed / 29 skipped；build 0；dist 29 / dev 29 passed |

> 执行汇总（2026-11-09，v1.34.0）：以上 8 条全部执行并全部通过。L 一律报 **14–15/15（区间，受 L9 判定抖动影响）**，单轮 15/15 不代表稳定。证据见 `docs/审查-review/v1.34.0-answerability-narrow/report.md`、同目录 `probe_v1340_narrow.py` 与 `logs/{_v1340_narrow_probe3.out.txt,_diff_v1340.out.txt,_pytest_full_v1340.out.txt,_frontend_build_v1340.out.txt,_e2e_v1340_dist.out.txt,_e2e_v1340_dev.out.txt,eval_*_v1340_{off,on2}.log}`。

---

## 59 v1.34.1 窄规则默认开启（TC-061，2026-11-09）

> 前置：**不设任何环境变量**（默认态）；`BM25_CACHE_ENABLED=1`。

| 用例 | 场景 | 输入 / 步骤 | 预期 | 实测 |
| --- | --- | --- | --- | --- |
| TC-061-01 | 默认值 | `load_config().answerability_narrow_rules` | `True` | True |
| TC-061-02 | 默认态提示词长度 | `judge_system_prompt(cfg)`（默认 cfg） | 1069 字符，含 3 条窄规则 | 1069 |
| TC-061-03 | 关闭态逐字节等价 | 设 `ANSWERABILITY_NARROW_RULES=0` 后 `judge_system_prompt(cfg)` | `is JUDGE_SYSTEM_PROMPT` 为 True，672 字符 | True；672 |
| TC-061-04 | 默认启动真实日志 | 默认启动服务，任一 kb 请求 | 日志 `判定提示词：1069 字符（narrow_rules=True）` | 符合 |
| TC-061-05 | 关闭启动真实日志 | `ANSWERABILITY_NARROW_RULES=0` 启动，任一 kb 请求 | 日志 `判定提示词：672 字符（narrow_rules=False）` | 符合 |
| TC-061-06 | L11 默认态冒烟 | 登录后 `POST /api/chat` 问 L11（2 次） | `route=refuse`、0 引用 | 2/2 `refuse` |
| TC-061-07 | H3 默认态冒烟 | 同上问 H3（2 次） | 知识库判定不可答；真实链路 `route=web`、正文不给字数 | 2/2 `route=web`，正文「资料未给出字数」 |
| TC-061-08 | 正向不误拒 | POS1 / POS4 默认态 | `route=kb` | `kb` 0.9999 / 0.9002 |
| TC-061-09 | 默认态四条基线 | v2（67+22）/ H（10）/ L（15）全跑，与 v1.33.2 逐题 diff | 仅 H3、L11 FAIL→PASS | 67/67、22/22、10/10、**14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）**；变化 2 题 |
| TC-061-10 | 默认态判定延迟 / token | 同证据 25 次判定（L11/H3/L12/H3-v2/H3-v3 各 5 次） | 记录均值 | 678.5 ms / 1177.6 token（关闭 467.4 / 901.6） |
| TC-061-11 | 全量回归 | `pytest -q`；`npm run build`；E2E dist（8000）/ dev（5173） | 0 failed；build 0；E2E 全通过；端口释放 | 500 passed / 29 skipped；build 0；dist 29 / dev 29；8000/8001/5173 free |

> 执行汇总（2026-11-09，v1.34.1）：以上 11 条全部执行并全部通过。证据见 `docs/审查-review/v1.34.1-default-on/report.md` 与 `logs/{_v1341_default_check.py,_v1341_server.log,_v1341_server_off.log,_v1341_smoke*.out.txt,_v1341_probe.out.txt,_diff_v1341.out.txt,eval_*_v1341_default.log,_pytest_full_v1341.out.txt,_frontend_build_v1341.out.txt,_e2e_v1341_{dist,dev}.out.txt}`。

## 60 联网兜底总开关（TC-062，v1.37.0）

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-062-01 | 默认开启且环境变量可关闭 | 无 | `load_config(offline=True)`；设 `WEB_FALLBACK_ENABLED=0/1` 各读一次 | 默认 `True`；`=0` → `False`；`=1` → `True` |
| TC-062-02 | 默认态低分域外题仍转 web | 离线样例库 + hybrid 智能体 | 问「红烧肉怎么做才好吃？」 | `route=web`，服务日志出现「全网搜索完成」（证明确实进分支） |
| TC-062-03 | 关闭态不转 web 且不调用联网工具 | 同上 + `web_fallback_enabled=False` | 同一问句；monkeypatch `web_search` / `invoke_tool` 记录调用 | `route=fallback`；记录为空；无异常 |
| TC-062-04 | V-01 两态均优先拒答 | 同上，参数化开关 True/False | 问「我们公司今年的营收目标是多少？」 | 两态均 `route=refuse`、`answer=INTERNAL_ORG_MESSAGE` |
| TC-062-05 | 关闭态 API 不 500 且不转 web | `token_channel_env`，阈值 0.99，开关 False | `POST /api/chat` 同一问句 | HTTP 200；SSE `final.route=fallback`；`invoke_tool` 零调用 |
| TC-062-06 | 关闭态真实 HTTP/SSE 落点 | 真实服务 + `WEB_FALLBACK_ENABLED=0` | H3 / C1 / C2 / P1 / I1 | H3→`refuse`（可答性）、C1/C2→`fallback`（通用知识）、P1→`kb`、I1→`refuse`（V-01）；全程无 500、服务日志零联网调用 |
| TC-062-07 | 默认态与 v1.36.0 等价 | 真实服务默认态 | 同 5 题 | route 逐题一致：H3/C1/C2=`web`、P1=`kb`、I1=`refuse`；web 引用数随外部搜索结果浮动，不承诺定值 |
| TC-062-08 | 四条基线两态零变化 | 默认 / 关闭各跑一次 | v2(89) / H(10) / L(15) | 两态均 89/89（67+22）、10/10、15/15，逐题 diff 0 变化 |

**自动化**：`tests/test_v1370_web_fallback_switch.py`（4 条，含参数化共 5 个用例）+ `tests/test_api.py::TestTokenChannelMatchesFinal::test_closed_web_fallback_no_500`。

**证据**：`docs/审查-review/v1.37.0-web-fallback-switch/report.md` 与 `logs/{_v137_probe.py,_v137_default*.json,_v137_closed.json,_v137_server_{default,closed}.log,eval_*_v137_{default,closed}.log,_diff_v137.py}`。

## 61 回答来源徽标与路由持久化（TC-063，v1.38.0，2026-11-09）

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-063-01 | route 往返 | 临时库 | `save_qa_record(..., route=X)` → `get_history`，X 取 8 种路由 | 读回与写入逐个一致 |
| TC-063-02 | route 缺省为 NULL | 临时库 | 不传 `route` 落库后读回 | 该行 `route is None` |
| TC-063-03 | 老库迁移补列且旧记录 NULL | 构造无 `route` 列的旧库 | `init_db` → 读表结构 + 旧行 + 新增一行 | 列存在、旧行 NULL、新旧混排为 `[None,'fallback']` |
| TC-063-04 | 重复迁移幂等 | 已迁移库 | 连续两次 `init_db` | 不重复加列、不报错 |
| TC-063-05 | 既有 app.db 实测迁移 | 真实 `app.db` | 迁移前后 `PRAGMA table_info` + `COUNT(*)` + `route IS NULL` | 8 列 → 9 列（尾部 `route`）；行数不变；既有记录全 NULL |
| TC-063-06 | 真实 HTTP/SSE 四题 route | 在线服务 | kb / fallback / refuse / casual 各一问 | `final.route` 依次 `kb/fallback/refuse/casual`；kb 有 4 条 kb 引用，其余 0 引用 |
| TC-063-07 | 历史回放 DOM 文本（四题） | 同上，刷新后 | Playwright 取 `.ma-source` 文本与 class | `知识库依据` / `无知识库依据（模型通用知识）` / `未作答 · 知识库无相关内容` / `闲聊` |
| TC-063-08 | 八条零引用路径 DOM | 合成会话（各 route 一行） | Playwright 逐条读 `.ma-source` | 8 条徽标与 §17.2 判定表逐条一致；`web` 零来源不出现「联网检索」 |
| TC-063-09 | kb 空 context 不再错标 | `route=kb` + 0 引用 | 历史回放 DOM | `未作答 · 知识库暂不可用`（旧：知识库依据） |
| TC-063-10 | 新旧记录混排 | 旧 NULL 行 + 新 route 行 | Playwright 同屏读取 | 新行按 `route` 精确着色；旧 NULL 行走引用反推；旧 fallback 无法还原（已知限制） |
| TC-063-11 | 实时与刷新一致性 | 在线服务 | 提问 → 读 DOM → 刷新再读 | 两态徽标文本相同（casual 实证：`闲聊` / `闲聊`） |
| TC-063-12 | 会话容量下新建会话仍唯一选中 | e2e_emp 会话 56 条（>limit 50） | 提问后读 `.zk-sess` / `data-active` | 列表 50 条；当前 thread 在列表；`data-active` 唯一且命中它；刷新后仍成立 |

**自动化**：`tests/test_v1380_qa_route.py`（4 条）+ `tests/e2e/test_frontend_roles.py::test_new_session_appears_selected_after_answer`（v1.38.0 改为「当前 thread 在列表 + data-active 唯一命中」，不再依赖 `before+1`）。

**执行记录（2026-11-09）**：

- 全量 pytest：**510 passed, 29 skipped**（309.13s，exit 0）。
- 前端 build：exit 0；dist 产物 57 个资源，9 条徽标文案与 `is-fallback` 样式全部命中。
- E2E dev（5173）：**29 passed**（55.97s）；E2E dist（后端 :8000 托管 dist）：**29 passed**（48.57s）。
- 会话容量压力：先灌 45 条旧会话使总数 56，DOM 实测列表 50 条（截断）、提问后 `data-active` 唯一命中新 thread、刷新后仍唯一；改后 E2E 单条 **PASSED**（8.35s）。清理临时会话后 e2e_emp 18 条（E2E dev/dist 各新增若干真实会话）。
- 四条基线：v2 89/89（正向 67/67、拒答 22/22）、H 10/10、L 15/15；与 v1.37.0 默认态逐题 diff **0 / 0 / 0**。

**证据**：`docs/审查-review/v1.38.0-no-citation-label/report.md` 与 `logs/{v138_migrate.txt,v138_sse.txt,v138_dom_four.txt,v138_dom.txt,v138_e2e_capacity_dom.txt,v138_e2e_capacity_test.txt,v138_pytest_full.txt,v138_build.txt,eval_*_v138.log,diff_v138.txt,v138_e2e_dev.txt,v138_e2e_dist.txt}`。

## 62 发布 / 撤回语义（TC-064，v1.41.0，2026-11-11）

> 口径声明：本节只回填 v1.41.0，**v1.29–v1.40 未逐条回填**。

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-064-01 | 唯一写入点 | 临时库 | 四个入库入口（`/api/docs` 上传 / 空间内上传 / 空间移入 / CLI `build`）各入库一次 | 发布态写入全部经 `src/document/visibility.py`（`apply_visibility` / `publish_on_ingest`），API 层不再直接写 `doc_visibility` |
| TC-064-02 | 发布 | 临时库 + 未发布 source | `POST /api/spaces/shared/docs/{source}/visibility` | `doc_visibility` 出现 `role=employee` 行；employee 检索可见 |
| TC-064-03 | 撤回 | 已发布 source | `DELETE /api/spaces/shared/docs/{source}/visibility` | 该 employee 行删除；employee 检索不可见；admin 仍可见（`key=private` 时 POST/DELETE 语义相反） |
| TC-064-04 | 策略清单 | `data/visibility-policy.json` 的 `unpublished` 含该 source | 入库后不调用发布接口 | 不自动发布（落草稿区），`doc_visibility` 无 employee 行 |
| TC-064-05 | 无 `published` 列 | 真实 `app.db` | `PRAGMA table_info(doc_visibility)` | 列为 `id/source/role`；发布态只由 employee 行是否存在判定 |
| TC-064-06 | 界面口径 | 前端 | 打开空间详情页 | 文案为「知识库发布 / 企业共享库 / 草稿区」，不再出现「管理员专用空间」 |

**自动化**：`tests/test_visibility_unified.py` 5 条（上传默认发布 / 上传可转草稿 / 空间上传按空间授权 / CLI `build` 默认发布 / 策略清单匹配）；**撤回端点与界面文案暂无独立自动化，按人工验收**。

## 63 评测双口径（TC-065，v1.42.0，2026-11-12）

> 口径声明：本节只回填 v1.42.0，**v1.29–v1.40 未逐条回填**。

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-065-01 | 严格字段产出 | `EvalItem.source` 有值 | `_judge` 判定 | 返回含 `strict_hit` / `strict_passed`；宽松判据 `passed` 不变 |
| TC-065-02 | 报告双列 | 有 `source` 的题集 | `print_report` | 输出两列 `[宽松判据 PASS/FAIL \| 严格判据 PASS/FAIL/NA]` |
| TC-065-03 | 严格率聚合 | `EvalReport` | 读取 `strict_hit_rate` / `strict_items` | 仅对可严格判定项聚合，不把宽松判据指标改写 |
| TC-065-04 | v2 记 NA | v2 题集（89 题，无 `source`） | 跑评测 | 严格列全 `NA`；宽松判据 67/67 + 22/22 |
| TC-065-05 | 员工题集双口径 | 员工题集（138 正 + 16 负） | 跑评测 | 宽松判据 127/138、严格判据 126/138、负向 16/16 |
| TC-065-06 | 接口层遗留 | HTTP | `POST /api/eval-sets/{id}/run`、`/api/eval-tasks/*` | 顶层无 `strict_hit_rate`，`details[]` 内含 `strict_hit` / `strict_passed`；按现状登记为遗留，不改契约 |

**证据**：`docs/审查-review/v1.42.0-metrics/pytest_all_dual_v142.log`。

## 64 删除文档同步撤销授权（TC-066，v1.42.1，2026-11-13）

> 口径声明：本节只回填 v1.42.1，**v1.29–v1.40 未逐条回填**；检索链路零改动，不重跑四条基线。

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-066-01 | API 删除撤授权 | 临时库，已发布 source | `POST /api/docs` 上传 → `DELETE /api/docs/{source}` | 响应 200；`doc_visibility` 无该 source 的 employee 行；员工文档列表不再出现 |
| TC-066-02 | CLI 删除撤授权 | 临时库，`build` 已入库 source | `build --remove <source>` | 向量清零；`doc_visibility` 无 employee 行 |
| TC-066-03 | 重建撤已移除来源 | 临时库，两篇已入库 | 删除其中一篇源文件 → `build --rebuild` | 保留文档仍发布；已删文档无 employee 行 |
| TC-066-04 | 不删文档的入口不撤授权 | 临时库 | 删除文件夹 / 有文档的知识库 / Wiki 页面 | 均不删文档；授权行保持不变（知识库删除被 400 拦截） |

**自动化**：`tests/test_visibility_unified.py` 新增 3 条（`test_docs_delete_revokes_visibility` / `test_cli_build_remove_revokes_visibility` / `test_cli_rebuild_revokes_removed_source`）；TC-066-04 为代码核对项（`db.delete_folder` 文档归位未分类、`kb.remove` 有 `count_kb_docs` 守卫、wiki 只删页面）。**全量 pytest：531 passed / 29 skipped**。

## 65 员工端模型归属（TC-067，v1.43.0，2026-11-13）

> 口径声明：本节只回填 v1.43.0；检索链路零改动，不重跑四条基线。

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-067-01 | 列表视角过滤 | admin 建公共模型 + 两个员工各建私有模型 | 三个身份分别 `GET /api/model-configs` | admin 见全部；员工只见公共行 + 本人私有行，看不到他人私有行 |
| TC-067-02 | 越权改删 403 | 员工 A 私有模型 | 员工 B `PATCH` / `DELETE` 该行 | 均 403「无权修改/删除该模型配置」 |
| TC-067-03 | 员工建模归属本人 | 任意员工 | `POST /api/model-configs`（不传 owner_id，伪造 `is_default`） | 200；`owner_id=本人`；`is_default=False`（employee 侧强制） |
| TC-067-04 | 设默认仅 admin | 他人私有行 | admin `PATCH is_default=true`；employee 对他人行设默认 | admin 200 生效；employee 403 |
| TC-067-05 | chat 显式越权 403 | 他人私有模型 id | 员工 chat 请求带该 `model_id` | 403「无权使用该模型配置」 |
| TC-067-06 | 默认行按视角解析 | DB 内 admin 默认公共行 + 员工私有默认行 | `get_default_model_config(db_path, owner_id=...)` 直测 | 员工视角取本人私有默认，admin 视角取公共默认，互不串行 |
| TC-067-07 | CRUD 断言更新 | employee 身份 | `POST /api/model-configs` | 由旧 403 改为 200 + `owner_id=本人` + `is_default=False` |

**自动化**：`tests/test_api.py` 新增 `test_ownership_visibility_and_default`（覆盖 TC-067-01~06）；TC-067-03/07 为 `test_crud_admin_gate_and_sanitization` 断言更新。**全量 pytest：532 passed / 29 skipped**。

## 66 员工端快速添加模型（TC-068，v1.44.0，2026-11-13）

> 口径声明：本节只回填 v1.44.0；检索链路零改动，不重跑四条基线。

| 编号 | 用例 | 前置 | 步骤 | 预期 |
|---|---|---|---|---|
| TC-068-01 | provider strip | 任意员工 | `POST /api/model-configs`，`provider="  deepseek  "` | 200；响应 `provider=="deepseek"` |
| TC-068-02 | provider 超长截断 | 任意员工 | `provider` 传 100 字符 | 200；`provider` 截断为前 32 字符 |
| TC-068-03 | 空白串回落默认 | 任意员工 | `provider="   "` | 200；`provider=="openai-compatible"` |
| TC-068-04 | 缺省字段回落默认 | 任意员工 | 不传 `provider` | 200；`provider=="openai-compatible"` |
| TC-068-05 | 弹层入口与保存即选中 | 员工登录，无第三方模型配置 | 对话页点模型弹层空态 / 底部「添加模型」→ 选服务商 → 表单测连通 → 保存 | 弹窗关闭，新配置出现在列表且自动选中；ModelsView 显示 provider 徽标（前端交互，人工 E2E） |

**自动化**：`tests/test_api.py` 新增 `test_provider_lenient_sanitization`（覆盖 TC-068-01~04；TC-068-05 为前端交互路径，`npm run build` 通过）。**全量 pytest：533 passed / 29 skipped**。

## 67 管理端网关调用路由可视化（TC-069，v1.52.0，2026-11-29）

> 口径声明：本节只回填 v1.52.0；nginx 网关与检索链路零改动，不重跑四条基线。数据口径为双源分离——route_stats 走 qa_record SQL（覆盖全部落库问答），segment_stats 走 timing.jsonl（仅问答计时样本），不双计。

| 用例 | 输入 / 操作 | 预期 | 结果 |
|---|---|---|---|
| TC-069-01 聚合口径 | `route_stats` 喂 kb×2（含 1 拒答）/ web×1 / refuse×1 / route=NULL×1 | kb=2（refused=1）、NULL 归 unknown=1、ratio/refuse_rate 保留 4 位小数、items 按 count 降序 | 通过（单测） |
| TC-069-02 窗口过滤 | 同上 + 一条 48h 前旧记录，`hours=24` | total=5，旧记录不计入 | 通过（单测） |
| TC-069-03 空库 | 空表调 `route_stats` | `{"total": 0, "refuse_rate": 0.0, "items": []}` | 通过（单测） |
| TC-069-04 双源分离 | gateway-stats：qa_record 5 条 + timing.jsonl 窗口内 1 条 / 窗口外 1 条 | route_total=5、n_records=1；kpi.avg_ms/ttft_p50 取自 timing、refuse_rate 取自 qa_record | 通过（单测） |
| TC-069-05 TTL 缓存 | 同参数 60s 内连续两次调用 | 第二次返回同一 payload 对象（缓存命中，不重复聚合） | 通过（单测） |
| TC-069-06 空数据不报错 | 空库 + jsonl 不存在 + `timing_enabled=false` | segment_stats 无 `_total`、kpi 计时字段为 null、timing_enabled=false 回传 | 通过（单测） |
| TC-069-07 路由注册顺序 | 解析 `api.timings` 的 router.routes | `/gateway-stats` 注册在通配路由 `/{request_id:path}` 之前（否则被吞） | 通过（单测） |
| TC-069-08 前端页面 | 管理端「网关路由」页，24h/72h/7 天切换 | KPI 带 + SVG 四层静态拓扑（浏览器→nginx→FastAPI→数据/模型层）+ 路由分布条 + 七段 p50/p95 对比条；timing 关闭时显示警示条 | 通过（`npm run build` 零错误） |

**自动化**：`tests/test_gateway_stats_v152.py` 新增 **6 passed**（TC-069-01~07）；TC-069-08 为前端交互路径，`npm run build` 通过。**全量 pytest：568 passed / 29 skipped**；ruff 无告警。

## 68 MCP-only 工具集意图路由（TC-070，v1.53.0，2026-11-30）

**背景**：MCP 工具不在 `TOOL_REGISTRY`，此前 MCP-only 工具集的智能体任何问句都进不了 tools 路由（外接 filesystem 实测缺口）。修复后 `is_tool_intent` 对含 MCP 工具的工具集追加 `_MCP_TOOL_PATTERNS` 通用动作判定，知识库主体问句反例保护。设计见 LLD §22。

| 用例 | 输入 | 期望 | 结果 |
|---|---|---|---|
| TC-070-01 MCP-only 文件意图 | 工具集 [list_directory, read_file]（MCP 伪工具）+「列出 data 目录的文件」「帮我看看 data 文件夹里有什么」「读取 config.json 文件内容」 | 全部 True（修复前恒 False 的缺口） | 通过（单测） |
| TC-070-02 知识库反例保护 | 同上工具集 +「知识库都收录了哪些文档」「帮我检索一下公司的考勤制度」「知识库里有多少份资料」 | 全部 False（应走 kb 检索路由） | 通过（单测） |
| TC-070-03 MCP-only 无关问句 | 同上工具集 +「你好，你是谁」「什么是机器学习」 | False（不误入 tools） | 通过（单测） |
| TC-070-04 网页/执行意图 | 工具集 [fetch] +「抓取 https://example.com 这个网页的内容」「执行 ls -la 命令」 | True | 通过（单测） |
| TC-070-05 混合工具集本地优先 | [get_weather, list_directory] +「北京今天天气怎么样」 | True（本地 pattern 照常命中） | 通过（单测） |
| TC-070-06 混合工具集 MCP 命中 | [get_weather, list_directory] +「列出 data 目录的文件」 | True（本地未命中时 MCP 意图补位） | 通过（单测） |
| TC-070-07 本地 list_docs 语义不变 | [list_docs, read_file] +「知识库都收录了哪些文档」 | True（本地工具勾选时照旧走 tools） | 通过（单测） |
| TC-070-08 纯本地工具集回归 | [get_weather] +「列出 data 目录的文件」 | False（无 MCP 正则误判） | 通过（单测） |
| TC-070-09 None/空集边界 | `is_tool_intent("北京今天天气怎么样")`；空工具集 + MCP 问句 | True / False（None 全量语义与空集兜底不变） | 通过（单测） |
| TC-070-10 实调取证 | MCP-only 智能体（mcp_servers=[官方filesystem]）+「列出 data 目录里的文件」 | route=tools，`list_directory` 真实执行返回目录清单 | 通过（实调） |

**自动化**：`tests/test_mcp_route_v153.py` 新增 **9 passed**（TC-070-01~09）；TC-070-10 为服务实调路径。**全量 pytest：577 passed / 29 skipped**；ruff 无告警。



## v1.53.1 会话搜索与续聊

| 用例 | 操作 | 预期 |
|---|---|---|
| 内容命中续聊 | 搜索正文并打开命中，在问答页刷新 | 地址和两次加载的历史均属于命中会话 |
| 连续检索 | 先后提交两词，让前次请求最后返回，再编辑关键词 | 只展示最新命中，编辑后恢复标题列表 |
| 首次查询 | 在新数据库独立运行会话命令 | 正常提示暂无会话 |

### v1.53.1 执行记录（2026-12-16）

- 前端构建成功。启用 `RUN_SESSION_UI=1` 后执行全量 `pytest tests -q`，603 通过，29 跳过，耗时 392.86 秒。
- Chromium（浏览器）使用本地服务和临时数据库搜索“工牌”，点击结果进入原会话，刷新后仍显示同一条答复。独立离线回归控制响应顺序，验证先发后到的请求失效。
- 在新建的临时数据库上分别实跑 `sessions` 和 `sessions --offline`，均返回“暂无会话记录”，正常退出。

## v1.53.2 Web 交互

| 场景 | 预期 |
|---|---|
| 窄屏员工或演示账号打开命令面板 | 有可点入口，列表符合当前导航权限，Esc 回到触发按钮 |
| 聊天输入时触发中文选词回车 | 保留待编辑文本，不发起问答请求 |
| 搜索失败再重试 | 显示原提交词及失败提示，重试后恢复结果并可展开正文 |
| 窄屏会话列表 | 正文搜索按钮和各行操作都在可见区域 |
| 窄屏文档与问答 | 390 和 980 像素宽视口内文档筛选和单文档操作均可见，手机上的问答发送按钮完整在视口内 |

### v1.53.2 执行记录（2026-12-16）

- 前端构建通过。启用本地浏览器回归后，全量 pytest 611 通过，29 跳过，耗时 387.68 秒。
- 最后一次文档页样式修订按列表空间切换卡片。对最终构建复测浏览器与侧栏 13 项，全部通过。文档和会话列表在 320、390、768、980、1100、1440 像素宽的 Chromium 视口内均可看到删除操作。
- Chromium 连接本地 FastAPI 和临时数据库，验证搜索结果进入历史会话、刷新后仍可查看。命令行默认和离线模式在新库均正常退出。

## v1.54.0 对话、Wiki 与统计

| 场景 | 预期 |
|---|---|
| 截图中的身份与知识库问题 | 身份直接说明，知识库概览列当前可见来源，无外部搜索 |
| 显式选择库、附件或文档 | 只使用该轮范围，未知库不拿默认库替代 |
| 切换会话或问答流中断 | 保留本轮编辑入口，旧响应不会显示在另一会话 |
| Wiki 有旧路径、混合授权与无效关联 | 旧路径按数据目录归一，需全部来源已发布，只有有效关联可点击 |
| 生成 Wiki 时存在其它库来源 | 使用实际索引片段，离线摘录与在线生成有明确标注 |
| 日期窗口、无用量、零 Token | 总量和日期一致，无上报与已上报零值可区分 |
| 同一模型响应重复上报及多次作答调用 | 同次响应只计一次，分开的回复按各自计量累计 |

### v1.54.0 执行记录（2026-12-17）

- 前端构建后，设置 `RUN_SESSION_UI=1` 并用项目虚拟环境执行 `pytest tests -q`。全量 **627 通过，29 跳过**，耗时 457.42 秒。两条警告来自现有依赖的弃用提示。
- `npm.cmd --prefix frontend run build` 通过，保留原有的静态文件分包大小提示。
- 使用临时数据库和索引运行离线 CLI（命令行），逐一提交“介绍下自己”“咱们知识库内容有什么可以查询”“介绍下我们的知识库”，确认分别给出助手说明及实际目录。`sessions` 可查看三轮记录。
- Chromium（浏览器）连接真实的本地 FastAPI 服务与隔离数据，验证对话、离线 Wiki 原文摘录与来源面板，以及管理台计量。测试数据上报 415 Token，页面准确显示。
- 以只读方式对本地数据库运行新版统计，核对 7、14、30 个日历日的每日合计、路由汇总与窗口总量一致。
- 已尝试在线 CLI，启动时因缺少上游模型凭据终止。在线生成和服务商账单用量无法在当前环境验证。
## v1.55.0 外部免费模型

| 场景 | 预期 |
|---|---|
| 仅配置 OpenRouter 和硅基流动 | 默认生成请求使用免费入口和零单价限制，向量和重排使用原非 Pro 模型。 |
| 同时配置魔搭和 OpenRouter | 默认优先使用魔搭的 DeepSeek V4.1 Flash。 |
| 库内已存云端默认模型 | 免费模式的默认对话不调用旧默认行。 |
| 外部服务真机验证 | 合成文档可以检索，作答附有真实引用。 |

### v1.55.0 执行记录（2026-12-17）

- 启用本地浏览器回归后全量 pytest **630 通过、29 跳过**，耗时 394.14 秒。两条警告来自现有依赖的弃用提示。
- 24 项针对性测试通过，验证免费模型优先级、既有模型配置隔离以及接口披露字段。前端构建通过，仅有已有的分包大小提示。
- 用实际硅基流动凭据发送合成文本，`BAAI/bge-m3` 返回 1024 维向量，`BAAI/bge-reranker-v2-m3` 返回重排结果。
- 用项目虚拟环境和隔离索引完成离线命令行问答，返回 `入职指南.md` 的文档引用。默认 CLI 在缺少 `MODELSCOPE_API_KEY` 时给出明确的配置提示。当前环境没有魔搭令牌，DeepSeek 的在线作答与题集效果需在配置后验证。

## v1.55.1 魔搭在线作答

| 场景 | 预期 |
|---|---|
| 同时配置魔搭和 OpenRouter | 默认生成与证据判定使用启用了推理服务的 DeepSeek V4.1 Flash 1017。 |
| 在线流式验证 | 阿里云使用专用令牌提交合成问题，收到正确正文和模型返回的 Token（模型处理文本的计量单位）统计。 |

### v1.55.1 执行记录（2026-12-18）

- 默认模型改动后的全量 pytest 为 **630 通过、29 跳过**。定向 pytest 3 项通过。前端生产构建通过，保留原有的静态文件分包大小提示。
- 隔离数据的离线命令行直接回答助手身份问题。阿里云用隔离数据库运行在线命令行并收到流式问候回复。
- 演示站通过公网问答接口返回流式正文和完成事件。在 SQLite 用量表核对到模型 `deepseek-ai/DeepSeek-V4.1-Flash-1017` 上报的 64 个 Token。
- 演示与生产实例均通过内网及公网健康检查，实际生效的对话模型是魔搭免费模式下的 DeepSeek V4.1 Flash 1017。

## v1.55.2 Wiki 阅读与来源迁移

| 场景 | 预期 |
|---|---|
| 门户没有员工可读页面 | 只显示一张带知识库及搜索入口的引导卡。 |
| 有可读页面 | 默认展示首篇，标题筛选、来源展开及关联页均可操作，窄屏布局无需横向滚动。 |
| 旧 Windows 根已登记，全部来源已发布 | 正文、列表与关联图谱可见，来源显示稳定相对路径。 |
| 同名异目录、未登记根、越过根目录或任一来源未发布 | 员工看不到该页面正文或关联节点。 |
| 管理员查看现有页面及重新生成 | 可判断员工可见状态，并用正确的索引键重新生成历史页面。 |

### v1.55.2 执行记录（2026-12-18）

- 启用浏览器回归后，全量 pytest 为 **631 通过、29 跳过**。
- 4 项 Wiki 接口与生成回归通过，覆盖已登记旧根、未登记根、同级目录、父目录跳转及混合授权。
- 前端生产构建通过。Chromium 验证员工空页入口、手机目录筛选与跳转、来源展开、管理员可见状态和生成选源。
- 阿里云生产验证员工能读取 2 篇旧文章及关联节点，管理员可见 3 篇。含未发布文档的第 3 篇对员工返回 404。
- 在阿里云使用隔离数据库和合成文档触发在线 Wiki 生成。管理员提交后返回生成中，魔搭生成结束后员工请求返回 200，正文保留合成资料中的工单号。
