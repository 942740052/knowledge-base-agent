# AGENTS.md — AI 会话开发规范（本仓库）

> 面向对象：任何在本仓库工作的 AI 助手（含新会话接手开发）
> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计，论文 + 系统双交付）
> 权威交接入口：[docs/计划-plan/交接文档-handover.md](docs/计划-plan/交接文档-handover.md) —— 接手先读它

---

## 1. 必守铁律（违反即返工）

1. **文档驱动开发**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**。开发任何功能前，先在《详细设计说明书-lld.md》补签名/表格（签名先行），再动代码。
2. **文档-代码联动**：每次优化/功能落地必须同步更新受影响文档——LLD、测试用例说明书（用例表 + 执行记录新章节）、功能规格说明书、接口/架构说明书（如涉及）、README（版本 + 功能 + 成果）、TodoList、功能清单 xlsx。**v0.4.0 曾因漏更新引发全量审计返工，勿重蹈**。
3. **Git 双备份推送**：推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交 → `git tag vX.Y.Z` → 推送 master + backup 分支 + tag 三者。master 永远最新。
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

## 3.1 Streamlit CSS 作用域三条纪律（v0.6.0 实测，违反必出视觉 bug）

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

## 4. 目录结构速览

```
├── AGENTS.md / README.md            # 本规范 / 项目门面（版本、能力、命令）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio）
├── docs/
│   ├── 设计-design/                  # 9 份说明书 + 功能清单 xlsx（LLD 为开发直接依据）
│   ├── 计划-plan/                    # 长期计划 / 周期 / TodoList / 交接文档
│   └── 论文-thesis/                  # 提纲 / 开题（正文等模板）
├── src/                              # config / main(CLI 六模式) / db / auth / document / retrieval / qa / guard / agent / eval / web(Streamlit 前端：问答端 + 管理端) / utils
├── data/                             # 知识库素材 + 评测集
└── tests/                            # pytest 160 项全离线
```

### 4.1 `src/web/` 展示层模块职责（v0.7.0）

| 模块 | 职责 | 状态 |
|---|---|---|
| `src/web/app.py` | 主入口：`st.navigation` 按登录态注册页面（未登录仅 login；登录后 chat + sessions；admin 额外注册管理端四页） | 现行 |
| `src/web/bootstrap.py` | 共享基础设施：配置加载（缺密钥自动降级离线）/ `ensure_app` / 主题注入 / **设计系统注入** / 登录态与权限守卫 / 图缓存 / 流式问答 / 引用渲染 | 现行 |
| `src/web/design.py` | **企业级设计系统**：**排版与尺寸常量**（`FONT_H1`/`FONT_H2`/`FONT_BODY`/`FONT_AUX` 四级字号 + `LINE_*` 四级行高 / `TOPBAR_H`/`SIDEBAR_W`/`CONTENT_W`/`CONTENT_W_CHAT` / `DUR`/`EASE`）+ 语义色 `LEVEL_COLORS` + 组件 CSS + 通用 HTML 片段（`file_type_meta` / `file_icon` / `pill` / `tag` / `alert` / **`stat_card`（含 `icon` 参数）** / **`toast`** / **`empty_art`** / `file_permission_tag` / `esc` / `inject_design`）。颜色一律引用 `theme.py` 的 CSS 变量 | **v0.6.0 新增，v0.7.0 重写** |
| `src/web/nav.py` | **统一侧边栏导航 + 全局顶部栏**：`NAV_ITEMS` / `ADMIN_KEYS` / `sidebar` / `_nav_link` / `_session_list` / **`topbar`（48px 顶部栏）** / `CONTENT_W` / `CONTENT_W_CHAT`。问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组） | **v0.6.0 新增，v0.7.0 扩展** |
| `src/web/theme.py` | 深/浅两套调色板 + **结构令牌表 `_STRUCT`（圆角 8/6/4px / 三级阴影 / 字体栈 / 顶栏 48px / 侧栏 240px）** + 主题状态（session 级）+ 调色板 CSS 生成（**颜色令牌 + 结构令牌同时渲染**）+ Streamlit 原生主题同步。**`DEFAULT_THEME = "light"`** | 现行（v0.7.0 扩展结构令牌） |
| `src/web/feedback.py` | **操作反馈与确认**（v0.7.0 新增模块）：`notify`（登记 Toast）/ `render_toasts`（渲染并清空队列）/ `request_confirm` / `confirm_dialog`（`st.dialog` 二次确认）/ `consume_confirm` / `maybe_dialog` | **v0.7.0 新增** |
| `src/web/shell.py` | 页面外壳：`open_layout(active, user, cfg, side_kind)` 上下文管理器。**v0.7.0 起在两栏基础上增加四项职责**：渲染顶部栏 / Toast / 危险操作确认框 / 按页覆写 `--content-w`（问答 900px / 管理 1200px） | 现行（职责已扩展） |
| `src/web/rail.py` | ~~活动栏（52px 竖条）~~ | **v0.6.0 已删除**——双导航并存是规格所指「导航分组混乱」的根因，导航统一到 `nav.py` |
| `src/web/pages/` | 问答端三页（login / chat / sessions）+ 管理端四页（admin/docs / admin/users / admin/spaces / admin/logs） | 现行 |

## 5. 当前版本与下一步（详见交接文档 §6）

- 当前 **v0.7.0**：42 项功能已实现 40 项，pytest **160/160**，CLI 层 + Web 层功能全部收口（认证/RBAC/可见性 + 配置/空间/日志 + Streamlit **前端第二轮精修**：**设计令牌统一**（`theme._STRUCT` + `design.py`）+ **48px 全局顶部栏** + **240px 侧边栏 / 流体内容区** + **左右分栏登录页** + **Toast 与二次确认**（`feedback.py`）+ **空状态插画** + **暗黑模式适配**；v0.6.0 的统一设计系统 / 统一侧边栏 / 浅色默认主题 / 注册安全修复 / 会话管理 / RBAC 三级页全部保留）
- 下一步顺序：**论文（等学校模板，素材已备齐）**；可选补 FR-013 追问澄清（LLM 提示词层独立小功能）
