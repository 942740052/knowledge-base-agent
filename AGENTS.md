# AGENTS.md — AI 会话开发规范（本仓库）

> 面向对象：任何在本仓库工作的 AI 助手（含新会话接手开发）
> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计，论文 + 系统双交付）
> 权威交接入口：[docs/计划-plan/交接文档-handover.md](docs/计划-plan/交接文档-handover.md) —— 接手先读它

---

## 1. 必守铁律（违反即返工）

1. **文档驱动开发**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**。开发任何功能前，先在《详细设计说明书-lld.md》补签名/表格（签名先行），再动代码。
2. **文档-代码联动**：每次优化/功能落地必须同步更新受影响文档——LLD、测试用例说明书（用例表 + 执行记录新章节）、功能规格说明书、接口/架构说明书（如涉及）、README（版本 + 功能 + 成果）、TodoList、功能清单 xlsx。**v0.4.0 曾因漏更新引发全量审计返工，勿重蹈**。**README 只写「当前状态」（定位 / 能力 / 快速开始 / 架构 / 当前指标 / 已知边界），版本历史与逐版改动一律写 `CHANGELOG.md`；每次迭代必须「README 当前状态 + CHANGELOG 顶部一条」同时改，缺一即算漏更新。**
3. **Git 双备份推送**：推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交 → `git tag vX.Y.Z` → 向 GitHub `origin` 推送 master + backup 分支 + tag 三者。主仓库为 [942740052/knowledge-base-agent](https://github.com/942740052/knowledge-base-agent)，master 永远最新。
4. **经验仓库回写**（`d:\学习\经验仓库\经验仓库\`）：踩坑与模板沉淀写入对应分类目录 + **手动**更新其索引-index.md（rebuild 脚本含失效 E 盘路径，勿运行）。
5. **前端卡点**：FR-030~033 开工前，必须先以设计师身份产出**非 AI 风** UI 方案（多套）交用户拍板，**拍板前禁止写前端代码**。
6. **术语白话**：文档/回复中术语首次出现用（）加白话解释。
7. **论文**：正文等学校模板到位后再写，勿提前开工。
8. **【安全】RBAC 前端不得自选角色**（v0.6.0 新增铁律）：注册链路**一律 `employee`**，前端**不提供**角色选择控件——角色分配能力**完全收归管理端「用户与权限」页**。理由：前端自选角色 = RBAC（基于角色的访问控制，把权限按角色分配给用户的一种做法）**前端失控**，任何人可自助注册 admin 直通后台（v0.5.2 曾存在此提权漏洞，v0.6.0 已修）。改注册页时**不得**新增 `st.selectbox("角色", ...)` 或读 `reg_role`。
9. **【视觉口径】默认浅色主题**（v0.6.0 新增铁律）：`web/theme.py` 的 `DEFAULT_THEME = "light"`（**v0.7.0 起底色 `#F8FAFC` + 白卡片 + 品牌绿 `#10B981`**，v0.6.0 原为 `#F5F7FA` + `#00A16F`），深色**降为可切换的备选主题**——不得改回默认深色。历史依据：`docs/设计-design/前端UI方案-demo-trae.html` 是**深色 IDE 风格**归档件（保留作为深色主题取值来源，**不删不改**），与当前默认口径不同属预期，非笔误。
10. **【视觉口径】v0.7.0 设计令牌**（v0.7.0 新增铁律）：改样式**必须走 `design.py` / `theme.py` 的令牌，不得写死色值**。令牌口径固定如下——
    - **主色**：`#10B981`（翡翠绿），**深浅两主题共用同一个主色**（登录页与内页绿色**不得有色差**）；hover `#059669`、禁用 `#6EE7B7`；
    - **中性灰阶五色**（**弃纯黑纯白**）：页面底 `#F8FAFC` / 次级面 `#F1F5F9` / 描边 `#CBD5E1` / 次级文字 `#64748B` / 正文 `#1E293B`；
    - **功能色**：WARN 橙 `#F59E0B`、ERROR 红 `#EF4444`、INFO 绿 `#10B981`——**严格只用于状态提示**，不得拿来做装饰；
    - **圆角三级**：卡片/弹窗 **8px**（`--radius-card`）/ 基础组件（按钮·输入框）**6px**（`--radius-comp`）/ 标签 **4px**（`--radius-tag`）——拒绝圆润卡通感；
    - **阴影三级**：默认 `0 1px 3px 0 rgba(0,0,0,.08)` / 悬浮 `0 4px 12px 0 rgba(0,0,0,.10)` / 模态 `0 20px 48px 0 rgba(0,0,0,.18)`——用阴影区分层级，替代旧的厚重模糊阴影；
    - **字体栈**：`Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`；
    - **字号四级**：一级标题 16px/500、二级 14px/500、正文 14px/400、辅助 12px/400（行高 24/22/20/18）；
    - **动效**：过渡 **150–200ms**，缓动 `cubic-bezier(0.16,1,0.3,1)`（ease-out 变体）。
    - **落地位置**：结构令牌登记在 `theme.py` 的 `_STRUCT` 表（圆角 / 阴影 / 字体 / 尺寸），颜色令牌在 `theme.THEMES`；`palette_css()` 同时渲染两者。页面侧一律引用 `var(--xxx)` 变量。
11. **【视觉口径】v0.8.0 组件规范**（v0.8.0 新增铁律）：改前端组件时**必须走 `design.py` 的组件类**，不得各页面各写各的。规范固定如下——
    - **五态交互**：每个可交互组件必须齐备 **默认 / hover / 选中 / 聚焦 / 禁用** 五态（**禁用态必须显式覆写**——Streamlit 原生按钮自带深色底，浅色主题下会渲染成黑方块）；键盘焦点态用 `:focus-visible` **2px 主色描边**；
    - **四级文字体系**：一级标题 **16px/500**（`--text`）/ 二级 **14px/500**（`--text`）/ 正文 **14px/400**（`--text2`）/ 辅助 **12px/400**（`--text2`），对应 `.t-l1` ~ `.t-l4`；**字号与行高成对使用**（24/22/20/18）；
    - **【可读性】承载信息的辅助文案不得用第三级灰 `--text3`**（浅色主题下 `#94A3B8` 过浅，长文本读不清）——一律收敛到次级灰 `--text2`（`#64748B`）；**装饰性**元素（占位符、图标、装饰点）才可用 `--text3`；
    - **组件色系走 tone 类**：统计卡图标等**按语义分色**的组件走 `.sc-tone-green/.blue/.orange/.red/.gray`（`stat_card(..., tone=...)`）——**不要**依赖 `:nth-of-type` 的顺序兜底（色系不随语义固定）；文件类型标签走 `.ftag-*`；状态色（WARN 橙 / ERROR 红 / INFO 绿）**严格只用于状态提示**；
    - **卡片化**：内容块用**白卡 + 柔和阴影 + 8px 栅格**（`--radius-card: 8px` + `--shadow-1/2`）；**操作列用绿色文字按钮**（`.act-link` 形态），**危险操作必须红字**（`[class*="_danger"]` 通用态）。

## 2. 环境事实（踩过的坑，直接照做）

| 事项 | 规则 |
|---|---|
| 解释器 | 一律用项目 venv：`.venv\Scripts\python.exe`（系统 Python 缺依赖）；pytest / CLI 同理 |
| Shell | Windows PowerShell 5.1：不支持 `&&`（用 `;`）；不支持 tail；`python -c` 超一行逻辑写临时 .py |
| 中文管道输入 | `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false`，长输入用 UTF8 文件中转 |
| 配置文件读取 | 统一 `encoding="utf-8-sig"`（PS5.1 的 UTF8 必带 BOM） |
| Git 身份 | `git -c "user.name=纸鹞石" -c "user.email=942740052@qq.com"` |
| Commit message | 写入 `.git/COMMIT_MSG_TMP` 文件再 `git commit -F`（避开 PS5.1 引号转义坑） |
| 离线验证 | 全链路离线可测（`--offline` + 假模型 + 静态数据），**测试不允许依赖网络** |
| MCP 坑 | adapters 0.3.2 无 `async with`；工具 async-only（invoke 判 `coroutine` 后 `asyncio.run(ainvoke)`）；结果为 content blocks 需提取 text |

## 3. 验证流程（每个功能收口必做）

1. LLD 签名补全 → 2. 代码实现 → 3. pytest 新增用例（离线可测）→ 4. 全量 `pytest tests -q` 全绿 → 5. CLI 实跑真实链路（在线 + 离线）→ 6. 文档全联动（§1.2 清单）→ 7. 经验仓库回写（如有坑）→ 8. Git 双备份推送（§1.3）

## 3.1 ~~Streamlit CSS 作用域三条纪律~~（历史存档：v1.2 起 Streamlit 已移除；第 1、3 条对 Vue SPA 仍适用——scoped 样式只写组件内，全局样式统一进 `frontend/src/styles/`）

> 写在 `src/web/design.py` 的 `COMPONENT_CSS` 里供全产品复用。**改任何前端样式前先读这三条**。

1. **button 必须用后代选择器，且显式覆写三态**
   Streamlit 1.66 的按钮**不是** `.stButton > button`——它嵌在 `span.stTooltipHoverTarget` 里，DOM 实测为
   `.stElementContainer > .stButton > div > span.stTooltipHoverTarget > button`。
   故选择器写 **`.stButton button`**（后代组合器），**不得**写 `.stButton > button`。
   且 Streamlit 自带深色底（`rgb(28,30,34)`）+ 浅色文字，浅色主题下**必须显式覆写三态**：
   **默认 / hover / disabled**（primary 再单独覆写）——只覆写默认态会渲染成黑方块。
2. **图标与文字的硬编码色必须用 `* { color: inherit }` 覆盖**
   Streamlit 给 `page_link` 的图标 span 写了浅色内联 `color`、给文字的 `stMarkdownContainer > p` 写了
   `rgba(237,239,241,.4)`（**深色主题遗留**）——浅色主题下会撞色甚至隐形。
   覆写写法：`[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] * { color: inherit !important; }`
   ⚠️ `color: inherit` 取**父元素计算值**——若父层仍是硬编码浅色则无效，故必须让**每一层后代**都 inherit，最终落到锚点自身的 `var(--text2)` / `var(--green)`。
3. **不得用 HTML 标签包裹 Streamlit 组件**
   `st.markdown("<div>…</div>")` 里的 widget **不会被包进 div**——标签被丢弃、内容错位跑出容器。
   正确做法：**markdown 只画纯装饰**（图标、色块、装饰文字），**组件样式用 CSS 选择器作用于其所在容器**
   （如登录页卡片用 `.block-container > .stVerticalBlock` 命中——DOM 实测这是内容的唯一容器）。

> 补充两条经验：**CSS 作用域定位不得用 `:first-child` / `:nth-child`**（会误伤页面内嵌套的 `st.columns`，实测曾把主列压成 44px）——改用**标记类**（如 `.sb-brand`）；**`st.page_link` 不接受 `key` 参数**（仅退化分支用 key），且它渲染为 `<a>` 而非 `<button>`，Material 图标在 `[data-testid="stIconMaterial"]` 内。

## 3.2 Streamlit 自绘布局三条纪律（v0.7.0 实测，违反必出布局 bug）

> v0.7.0 重建全局布局框架（48px 顶部栏 + 240px 侧边栏 + 流体内容区 + 左右分栏登录页）时踩出来的三条。**写自绘布局前先读这三条**。

1. **组件不可被 HTML 标签包裹 → 用 `st.container(key=...)` 拿 `.st-key-*` 钩子**
   `st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div——标签被丢弃、widget 掉出容器（§3.1 第 3 条的老坑，v0.7.0 再遇一次）。
   **v0.7.0 的解法**：需要「一整块」定位时（顶栏、登录卡片），用 `st.container(key="topbar")` / `st.container(key="login_card")` 拿到**稳定的 `st-key-topbar` / `st-key-login_card` 钩子**，再用 CSS 把整块定位为 fixed 顶栏 / 推到右侧。
   原则不变：**markdown 只画纯装饰**，组件样式用 CSS 选择器作用于其所在容器。
2. **自绘 fixed 顶栏要处理 `stHeader` 遮挡**
   Streamlit 自带的 `[data-testid="stHeader"]` 是 **fixed 顶层元素**，会**盖住**自绘顶部栏——点击主题钮时 `elementFromPoint` 命中 header，**按钮收不到事件**（表现为「按钮点不动」）。
   解法：`[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }` + `[data-testid="stHeader"] * { pointer-events: none !important; }`，并把自绘顶栏 `z-index` 提到 `9999`。
3. **表格列对齐必须用同权重 `st.columns`**
   表头与数据行**必须用同一套列权重**（如 `W = [0.5, 3.4, 0.9, 1.4, 1.5, 0.8]`）——Streamlit 两侧按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），故**天然严格对齐**。
   **不得**用 HTML `<table>` 与 `st.columns` 混排（数据列与表头必然错位——v0.5.2 的已知缺陷）。

## 3.3 Streamlit 交互与状态驱动三条纪律（v0.8.0 实测，违反必出「点了没反应」）

> v0.8.0 做「登录页单卡片 3D 翻转」与「日志级别分段控件」时踩出来的三条。**写任何交互前先读这三条**。

1. **`<script>` 不会被浏览器执行 → 交互入口必须原生 widget，状态由 server 端 class 驱动**
   `st.markdown` / `st.html` 里的 `<script>` **不会执行**——Streamlit 用 **`innerHTML`** 插入内容，而 **`innerHTML` 插入的 `<script>` 不执行**。
   **实测现象**：DOM 里**能看到**脚本文本，但 `window.__x` 是 **`undefined`**；页面**点了没反应**（且**不报错**，极难定位）。
   **正解（两条同时满足）**：
   - **交互入口必须是原生 `st.button`**（能触发 Streamlit rerun）——HTML 按钮同样无法触发 rerun；
   - **视觉状态由 server 端 class 驱动**——用 `st.container(key=f"xxx_{'on' if cond else 'off'}")` 拿到 `.st-key-xxx_on` 钩子，再由 CSS 命中（如分段控件的 `.st-key-seg_all_on`、翻转卡的 `.st-key-flip_card_back`）。
   **回归防护**：`tests/test_web_v080.py::test_no_script_tags`（登录页不得出现成对 `<script>` 标签）+ `::test_chat_has_no_dead_scripts`（问答页）+ `::test_shell_has_no_dead_scripts`（`shell.py` 源码剔除注释后检查）。
   **⚠️ 历史遗留的 `<script>` 要逐处核实——它们可能一直失效**：本条**不是 v0.8.0 才有的现象**——**v0.6.0 / v0.7.0 期间写的 `<script>` 同样不可信**。**v0.8.0 浏览器实测发现 3 处全是死代码**（`window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）：快捷键（Ctrl+N / Ctrl+F）、「查看原文」跳转、侧栏折叠——**用户以为能用、实际点了没反应，且不报错**。**处置口径**：能用**原生 widget / 原生 `<a>`** 就用；**不能用的明确标注暂缓，不装成可用功能**。
2. **组件不可被 HTML 包裹（原 §3.1 纪律 3 的延伸）→ 3D 翻转用 CSS 定位兄弟节点**
   HTML 标签**不能包裹** Streamlit 组件——正反两面**不是**同一 `<div>` 的子节点，而是 `st.container(key=...)` 渲染出的**兄弟节点**。
   **解法**：用 **CSS 定位叠放**（`position: absolute; inset: 0`）把两个 wrapper 叠在一起，再各自转正 / 反转（`transform: rotateY(180deg)` + `backface-visibility: hidden`）。
   **DOM 实测**：正反两面**各自在一个 `stLayoutWrapper` 里**——`flip_card` 的两个子节点都是 `stLayoutWrapper`，各自包一个 `stVerticalBlock.st-key-flip_front` / `_back`。
3. **隐藏面拦截点击 → `visibility: hidden` 必须配 `pointer-events: none`**
   CSS 把两个元素**绝对定位叠放**时，隐藏的那个虽 `visibility: hidden`，但它的**父容器仍占满整卡**，会**拦截点击**——表现为「另一面的按钮点不动」。
   **解法**：隐藏面**同时**设 `pointer-events: none`，并用 `:has()` 选中对应 wrapper 一并禁用。
   **附带**：`st.container(key=)` 与 `st.button(key=)` **共用同一个 key 命名空间**——同页内 key **不得重复**（重复会抛 `StreamlitAPIException`）；分段控件的「容器 key」与「按钮 key」必须错开命名（如容器 `seg_all_on` / 按钮 `log_seg_ALL`）。

## 4. 目录结构速览

```
├── AGENTS.md / README.md            # 本规范 / 项目门面（版本、能力、命令）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio）
├── docs/
│   ├── 设计-design/                  # 9 份说明书 + 功能清单 xlsx（LLD 为开发直接依据）
│   ├── 计划-plan/                    # 长期计划 / 周期 / TodoList / 交接文档
│   └── 论文-thesis/                  # 提纲 / 开题（正文等模板）
├── src/                              # config / main(CLI 六模式) / db / auth / document / retrieval / qa / guard / agent / eval / api(FastAPI 网关：REST + SSE + JWT) / utils —— web(Streamlit) 已于 v1.2 移除
├── frontend/                         # Vue 3 SPA（v1.1：Vite + Element Plus + Pinia，唯一 Web 形态）
├── data/                             # 知识库素材 + 评测集
└── tests/                            # pytest 560 收集 / 531 passed / 29 skipped（v1.42.1 实测，全离线）
```

### 4.1 ~~`src/web/` 展示层模块职责~~（历史存档：v1.2 起整目录已移除，主入口唯一为 FastAPI :8000）

> 下表为 v0.5.0–v0.8.0 Streamlit 形态的历史职责记录，**仅作论文素材与演进追溯**；其中 `auth_jwt` 已上移 `src/api/auth_jwt.py`、`stream_answer` 已内聚 `src/api/chat.py`（v1.2）。

| 模块 | 职责 | 状态 |
|---|---|---|
| `src/web/app.py` | 主入口：`st.navigation` 按登录态注册页面（未登录仅 login；登录后 chat + sessions；admin 额外注册管理端四页） | 现行 |
| `src/web/bootstrap.py` | 共享基础设施：配置加载（缺密钥自动降级离线）/ `ensure_app` / 主题注入 / **设计系统注入** / 登录态与权限守卫 / 图缓存 / 流式问答 / 引用渲染 | 现行 |
| `src/web/design.py` | **企业级设计系统**：**排版与尺寸常量**（`FONT_H1`/`FONT_H2`/`FONT_BODY`/`FONT_AUX` 四级字号 + `LINE_*` 四级行高 / `TOPBAR_H`/`SIDEBAR_W`/`CONTENT_W`/`CONTENT_W_CHAT` / `DUR`/`EASE`）+ 语义色 `LEVEL_COLORS` + 组件 CSS + 通用 HTML 片段（`file_type_meta` / `file_icon` / `pill` / `tag` / `alert` / **`stat_card`（含 `icon` 与 `tone` 参数）** / **`toast`** / **`empty_art`** / **`file_tag`（v0.8.0 新增）** / `file_permission_tag` / `esc` / `inject_design`）。颜色一律引用 `theme.py` 的 CSS 变量 | **v0.6.0 新增，v0.7.0 重写，v0.8.0 扩为设计系统 v3**（分段控件 / 绿色文字按钮 / 四级文字体系 / 文件类型标签 / 统计卡 tone / 空间卡角标 / 3D 翻转卡 / 危险红按钮通用态 / 输入框外壳浅色化 / 自定义复选框 / 会话条目状态） |
| `src/web/nav.py` | **统一侧边栏导航 + 全局顶部栏**：`NAV_ITEMS` / `ADMIN_KEYS` / `sidebar` / `_nav_link` / `_session_list` / **`topbar`（48px 顶部栏）** / `CONTENT_W` / `CONTENT_W_CHAT`。问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组） | **v0.6.0 新增，v0.7.0 扩展**（v0.8.0 追加会话条目选中态 / hover 态与搜索框放大镜图标） |
| `src/web/theme.py` | 深/浅两套调色板 + **结构令牌表 `_STRUCT`（圆角 8/6/4px / 三级阴影 / 字体栈 / 顶栏 48px / 侧栏 240px）** + 主题状态（session 级）+ 调色板 CSS 生成（**颜色令牌 + 结构令牌同时渲染**）+ Streamlit 原生主题同步。**`DEFAULT_THEME = "light"`** | 现行（v0.7.0 扩展结构令牌） |
| `src/web/feedback.py` | **操作反馈与确认**（v0.7.0 新增模块）：`notify`（登记 Toast）/ `render_toasts`（渲染并清空队列）/ `request_confirm` / `confirm_dialog`（`st.dialog` 二次确认）/ `consume_confirm` / `maybe_dialog` | **v0.7.0 新增** |
| `src/web/auth_jwt.py` | **JWT 令牌认证**（v0.8.0 新增模块，FR-027 Web 化）：`create_token(user, secret=None)`（签发 HS256，24h 过期）/ `verify_token(token, secret=None)`（校验签名+过期，失败统一返回 `None`）/ `_secret(secret=None)`（显式传参 > 环境变量 `JWT_SECRET` > 开发默认值）。依赖 `pyjwt` | **v0.8.0 新增** |
| `src/web/shell.py` | 页面外壳：`open_layout(active, user, cfg, side_kind)` 上下文管理器。**v0.7.0 起在两栏基础上增加四项职责**：渲染顶部栏 / Toast / 危险操作确认框 / 按页覆写 `--content-w`（问答 900px / 管理 1200px） | 现行（职责已扩展） |
| `src/web/rail.py` | ~~活动栏（52px 竖条）~~ | **v0.6.0 已删除**——双导航并存是规格所指「导航分组混乱」的根因，导航统一到 `nav.py` |
| `src/web/pages/` | 问答端三页（login / chat / sessions）+ 管理端四页（admin/docs / admin/users / admin/spaces / admin/logs） | 现行 |

## 5. 当前版本与下一步（详见交接文档 §6）

- 当前 **v1.42.1**（2026-11-13）：删除文档同步撤销发布授权——`DELETE /api/docs/{source}`、CLI `build --remove`、`build --rebuild` 三路删文档入口先撤 `doc_visibility` 再删向量/文件；前序 v1.42.0（模板短文档重排补充文档身份 + 评测双口径）、v1.41.0（发布授权统一到唯一写入点 `src/document/visibility.py`）；全量 pytest **531 passed / 29 skipped**（560 收集）；README / 交接文档 §80 为权威明细
- 历史 **v1.2**（2026-10-22）：**Streamlit 表示层彻底移除**——`src/web/` + `.streamlit/` 删除、streamlit 依赖与 6 个 web 测试文件移除；依赖内聚归一（JWT 权威实现 → `src/api/auth_jwt.py`，`stream_answer` → `api/chat.py`）；回归 pytest **86/86** 全绿；主入口**唯一**为 `uvicorn src.api.app:app --port 8000`（FastAPI 静态托管 Vue SPA）。历史迭代：v1.1 前后端分离落地（FastAPI 网关 + Vue 3 SPA + 静态托管联调）→ v1.1.1 Vue 登录页企业级改版（左右分栏 + 视口锁定 + EP 主色对齐 + 第三方登录占位）→ v1.2 Streamlit 移除
- 历史 **v0.8.0**（Streamlit 形态终版）：42 项功能已实现 40 项，CLI 层 + Web 层功能全部收口（认证/RBAC/可见性 + 配置/空间/日志 + Streamlit **前端第三轮精修**：**登录页单卡片 3D 翻转**（45:55 分栏 + ≥80px 安全边距）+ **组件风格统一**（设计系统 v3）+ **信息层级分层** + **卡片化** + **文字可读性治理** + **JWT 无状态登录态** + **历史遗留 `<script>` 死代码清理**；v0.7.0 / v0.6.0 的设计令牌统一 / 48px 顶栏 / 240px 侧栏 / 统一设计系统 / 注册安全修复等全部随 v1.2 形态退役，设计资产由 Vue SPA 沿用（tokens.css 同源令牌））
- 下一步顺序：**论文（等学校模板，素材已备齐）**；可选补 FR-013 追问澄清（LLM 提示词层独立小功能）
