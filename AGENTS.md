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
9. **【视觉口径】默认浅色主题**（v0.6.0 新增铁律）：`web/theme.py` 的 `DEFAULT_THEME = "light"`（底 `#F5F7FA` + 白卡片 + 品牌绿 `#00A16F`），深色**降为可切换的备选主题**——不得改回默认深色。历史依据：`docs/设计-design/前端UI方案-demo-trae.html` 是**深色 IDE 风格**归档件（保留作为深色主题取值来源，**不删不改**），与当前默认口径不同属预期，非笔误。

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
└── tests/                            # pytest 139 项全离线
```

### 4.1 `src/web/` 展示层模块职责（v0.6.0）

| 模块 | 职责 | 状态 |
|---|---|---|
| `src/web/app.py` | 主入口：`st.navigation` 按登录态注册页面（未登录仅 login；登录后 chat + sessions；admin 额外注册管理端四页） | 现行 |
| `src/web/bootstrap.py` | 共享基础设施：配置加载（缺密钥自动降级离线）/ `ensure_app` / 主题注入 / **设计系统注入** / 登录态与权限守卫 / 图缓存 / 流式问答 / 引用渲染 | 现行 |
| `src/web/design.py` | **企业级设计系统**：设计令牌（字体 / 间距 / 圆角 / 语义色）+ 组件 CSS + 通用 HTML 片段（`file_type_meta` / `file_icon` / `pill` / `tag` / `alert` / `stat_card` / `file_permission_tag` / `esc` / `inject_design`）。颜色一律引用 `theme.py` 的 CSS 变量 | **v0.6.0 新增** |
| `src/web/nav.py` | **统一侧边栏导航**：`NAV_ITEMS` / `ADMIN_KEYS` / `sidebar` / `_nav_link` / `_session_list`。问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组） | **v0.6.0 新增** |
| `src/web/theme.py` | 深/浅两套调色板 + 主题状态（session 级）+ 调色板 CSS 生成 + Streamlit 原生主题同步。**`DEFAULT_THEME = "light"`**（v0.6.0 起默认浅色，深色为可切换备选） | 现行（默认值已改） |
| `src/web/shell.py` | 页面外壳：`open_layout(active, user, cfg, side_kind)` 上下文管理器。**v0.6.0 起是「原生 sidebar + 主区」两栏**（不再绘制活动栏列） | 现行（结构已改） |
| `src/web/rail.py` | ~~活动栏（52px 竖条）~~ | **v0.6.0 已删除**——双导航并存是规格所指「导航分组混乱」的根因，导航统一到 `nav.py` |
| `src/web/pages/` | 问答端三页（login / chat / sessions）+ 管理端四页（admin/docs / admin/users / admin/spaces / admin/logs） | 现行 |

## 5. 当前版本与下一步（详见交接文档 §6）

- 当前 **v0.6.0**：42 项功能已实现 40 项，pytest **139/139**，CLI 层 + Web 层功能全部收口（认证/RBAC/可见性 + 配置/空间/日志 + Streamlit **企业级前端**：统一设计系统 `design.py` + 统一侧边栏 `nav.py`（活动栏已删）+ **浅色默认主题** + **注册安全修复** + 会话管理 + RBAC 三级页）
- 下一步顺序：**论文（等学校模板，素材已备齐）**；可选补 FR-013 追问澄清（LLM 提示词层独立小功能）
