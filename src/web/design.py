"""企业级设计系统（v0.7.0 重构，LLD §1.10.3）。

**v0.7.0 定位**：v0.6.0 建立了「有设计系统」这件事，v0.7.0 做两件事——
① **把令牌真正统一**（色彩体系 / 圆角 / 阴影 / 字体字号 / 间距全部收敛到
   一处，页面不再各写各的）；② **重构全局布局框架**（48px 顶部栏 +
   240px 侧边栏 + 流体内容区）。

**规格要点**（本次改版依据）：
- 主色：翡翠绿 `#10B981`，hover `#059669`，禁用 `#6EE7B7`；
- 灰阶：`#F8FAFC / #F1F5F9 / #CBD5E1 / #64748B / #1E293B`（弃纯黑纯白）；
- 圆角：卡片/弹窗 8px，基础组件（按钮/输入框）6px，标签 4px；
- 阴影：默认 `0 1px 3px 0 rgba(0,0,0,.08)`，悬浮 `0 4px 12px 0 rgba(0,0,0,.10)`，
  模态 `0 20px 48px 0 rgba(0,0,0,.18)`；
- 字体：`Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`；
- 字号：一级标题 16px/500、二级 14px/500、正文 14px/400、辅助 12px/400，
  行高 24/22/20/18；
- 动效：过渡 150-200ms，缓动 `ease-out`。

**与 theme.py 的关系**：`theme.py` 管「两套调色板 + 主题状态」（切深/浅），
`design.py` 管「结构令牌 + 组件形态 + 通用片段」。两者正交：
`design.inject_design()` 引用 `theme.palette_css()` 产出的 CSS 变量。
"""

import streamlit as st

# Pixel Pal 像素机器人（品牌标识，沿用 v0.5.x 定稿画）
_PIXEL_PAL = (
    '<div class="pixel-pal" title="Pixel Pal">'
    '<i class="o"></i><i class="o"></i><i class="o"></i><i class="o"></i><i class="o"></i>'
    '<i class="o"></i><i></i><i></i><i></i><i class="o"></i>'
    '<i></i><i></i><i class="o"></i><i></i><i></i>'
    '<i></i><i class="e"></i><i class="o"></i><i class="e"></i><i></i>'
    '<i></i><i></i><i class="o"></i><i></i><i></i>'
    '<i class="o"></i><i></i><i></i><i></i><i class="o"></i>'
    '<i class="o"></i><i class="o"></i><i class="o"></i><i class="o"></i><i class="o"></i>'
    "</div>"
)

# =============================================================================
# 排版规范（规格 §一 1：字号层级 + 行高）
# =============================================================================

# 字号 + 行高（成对使用，页面不要只写 font-size）
FONT_H1 = "16px"    # 一级标题（页面标题）weight 500 / lh 24px
FONT_H2 = "14px"    # 二级标题（卡片标题、分组名）weight 500 / lh 22px
FONT_BODY = "14px"  # 正文 weight 400 / lh 20px
FONT_AUX = "12px"   # 辅助文字 weight 400 / lh 18px

LINE_H1 = "24px"
LINE_H2 = "22px"
LINE_BODY = "20px"
LINE_AUX = "18px"

# 布局尺寸
TOPBAR_H = "48px"     # 全局顶部栏高度
SIDEBAR_W = "240px"   # 侧边栏宽度（B 端标准）
CONTENT_W = "1200px"  # 管理表格页内容区最大宽度
CONTENT_W_CHAT = "900px"  # 问答页内容区最大宽度（符合阅读视线）
GAP_MODULE = "24px"   # 模块间距
PAD_CONTENT = "16px"  # 内容内边距
ROW_H = "40px"        # 列表行高

# 动效（规格 §四 1：150-200ms + ease-out）
# 注：这两个值同时登记在 theme._STRUCT（渲染为 CSS 变量 --dur / --ease），
# **必须两边一致**——design.py 的 CSS 用 var(--dur) var(--ease)，
# 若变量未登记，整条 transition 声明失效（过渡动画不生效，v0.7.0 实测坑）。
DUR = "180ms"
EASE = "cubic-bezier(0.16, 1, 0.3, 1)"  # ease-out 变体（更顺滑）

# 语义色（浅色主题下的状态色，严格只用于状态提示）
LEVEL_COLORS = {
    "primary": "#10B981",   # 品牌绿（= 主色）
    "info": "#10B981",      # INFO 绿
    "warn": "#F59E0B",      # WARN 橙
    "error": "#EF4444",     # ERROR 红
    "muted": "#64748B",     # 灰（仅管理员 / 辅助）
    "blue": "#3B82F6",      # 蓝（employee 角色标签）
}

# 文件类型 → (图标字符, 展示名, 主题色)
FILE_TYPES = {
    "md": ("MD", "Markdown", "#10B981"),
    "markdown": ("MD", "Markdown", "#10B981"),
    "txt": ("TXT", "纯文本", "#64748B"),
    "pdf": ("PDF", "PDF", "#EF4444"),
    "docx": ("W", "Word", "#3B82F6"),
    "doc": ("W", "Word", "#3B82F6"),
}


def file_type_meta(ext: str) -> tuple[str, str, str]:
    """按扩展名取 (图标字符, 展示名, 主题色)。未知类型给通用兜底。"""
    e = (ext or "").lower().lstrip(".")
    return FILE_TYPES.get(e, ("?", e.upper() or "未知", "#64748B"))


# =============================================================================
# 组件 CSS（结构样式，颜色一律引用 theme.py 产出的 CSS 变量）
# =============================================================================

COMPONENT_CSS = """
<style>
/* ===================================================================
   0. 基础重置与排版体系
   =================================================================== */
.stApp { background: var(--bg) !important; color: var(--text) !important; }
.stMainBlockContainer { background: var(--bg) !important; }
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
  font-family: var(--font) !important;
}
* { -webkit-font-smoothing: antialiased; }

/* 字号层级（规格 §一 1） */
.pg-title { font-size: 16px; font-weight: 500; color: var(--text); line-height: 24px; }
.pg-sub   { font-size: 14px; font-weight: 500; color: var(--text2); line-height: 22px; }
.pg-body  { font-size: 14px; font-weight: 400; color: var(--text); line-height: 20px; }
.pg-aux   { font-size: 12px; font-weight: 400; color: var(--text3); line-height: 18px; }
.pg-mono  { font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace; }

/* ===================================================================
   1. 全局布局框架（规格 §一 2）
   =================================================================== */

/* ---- 顶部栏：48px，固定在顶，贯穿全站 ----
   实现：用 container key 拿 `st-key-topbar` 钩子，整块 fixed 定位。
   （Streamlit 的 HTML 标签不能跨块包裹 widget——见登录页同款约束） */
.st-key-topbar {
  position: fixed !important; top: 0; left: 0; right: 0; z-index: 9999;
  height: 48px !important; min-height: 48px !important;
  display: flex !important; align-items: center !important;
  padding: 0 20px !important; margin: 0 !important;
  background: var(--panel) !important;
  border-bottom: 1px solid var(--border) !important;
  box-shadow: var(--shadow-1) !important;
}
.st-key-topbar > div { width: 100% !important; background: transparent !important; }
.st-key-topbar [data-testid="stHorizontalBlock"] { gap: 12px !important; }
.st-key-topbar [data-testid="stColumn"] { min-width: 0 !important; }
.topbar .tb-logo, .st-key-topbar .tb-logo {
  display: flex; align-items: center; gap: 10px;
}
.st-key-topbar .tb-name { font-size: 15px; font-weight: 600; color: var(--text); letter-spacing: .5px; }
.st-key-topbar .tb-search {
  height: 32px; display: flex; align-items: center; gap: 8px;
  padding: 0 12px; border-radius: var(--radius-comp);
  background: var(--panel2); border: 1px solid transparent;
  color: var(--text3); font-size: 13px; cursor: pointer;
  transition: all var(--dur) var(--ease);
}
.st-key-topbar .tb-search:hover { background: var(--panel); border-color: var(--border2); }
.st-key-topbar .tb-icon {
  width: 32px; height: 32px; display: flex; align-items: center; justify-content: center;
  border-radius: var(--radius-comp); border: none; background: transparent;
  color: var(--text2); cursor: pointer; transition: all var(--dur) var(--ease);
}
.st-key-topbar .tb-avatar {
  width: 30px; height: 30px; border-radius: 50%; display: flex;
  align-items: center; justify-content: center; font-size: 12px; font-weight: 600;
  background: var(--green); color: #fff; flex-shrink: 0;
}
.st-key-topbar .tb-user {
  display: flex; align-items: center; gap: 8px; justify-content: flex-end;
}
.st-key-topbar .tb-user .meta { line-height: 1.25; text-align: right; }
.st-key-topbar .tb-user .meta b { display: block; font-size: 13px; font-weight: 500; color: var(--text); }
.st-key-topbar .tb-user .meta span { font-size: 11px; color: var(--text3); }
/* 顶部栏里的按钮：图标钮（无边框） */
.st-key-topbar .stButton button {
  background: transparent !important; border: none !important;
  width: 32px !important; min-width: 32px !important; height: 32px !important;
  min-height: 32px !important; padding: 0 !important;
  color: var(--text2) !important; border-radius: var(--radius-comp) !important;
}
.st-key-topbar .stButton button:hover { background: var(--panel2) !important; color: var(--text) !important; }

/* 主区为顶部栏让位；--content-w 由 shell.py 按页覆写（问答 900 / 管理 1200）
   注：Streamlit 自带的 stHeader 是 fixed 顶层元素，会**盖住**自绘顶部栏
   （点击主题钮时 elementFromPoint 命中 header，按钮收不到事件）——
   故把它的 z-index 压到顶部栏之下、pointer-events 关掉。 */
[data-testid="stHeader"] {
  z-index: 10 !important; pointer-events: none !important;
  background: transparent !important;
}
[data-testid="stHeader"] * { pointer-events: none !important; }
.st-key-topbar { z-index: 9999 !important; }
.stMain .block-container, .stMainBlockContainer {
  padding-top: calc(var(--topbar-h) + 20px) !important;
  padding-bottom: 96px !important;
  max-width: var(--content-w, 1200px) !important;
  margin: 0 auto !important;
  padding-left: 24px !important; padding-right: 24px !important;
}

/* ---- 侧边栏：240px + 分组标题 + 2px 绿条选中态 ---- */
[data-testid="stSidebar"] {
  width: var(--sidebar-w) !important;
  background: var(--panel) !important;
  border-right: 1px solid var(--border);
  padding-top: calc(var(--topbar-h) + 12px) !important;
  transition: width var(--dur) var(--ease);
}
/* 侧边栏收起（规格 §三 2）：内容区自动变宽 */
[data-testid="stSidebar"][data-collapsed="true"] { width: 0 !important; min-width: 0 !important; }
[data-testid="stSidebar"][data-collapsed="true"] * { display: none !important; }
[data-testid="stSidebarNav"] { display: none !important; }
[data-testid="stSidebarContent"] { padding: 8px 12px 16px; }
[data-testid="stSidebarContent"] [data-testid="stVerticalBlock"] { gap: 2px; }
[data-testid="stSidebar"] [data-testid="stSidebarContent"] { padding-top: 0; }

/* 导航项：左侧 2px 绿条 + 浅绿背景（克制专业，非全宽实心绿底） */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {
  display: flex !important; align-items: center; gap: 10px;
  width: 100% !important; padding: 8px 12px !important;
  border-radius: var(--radius-comp) !important; font-size: 14px !important;
  color: var(--text2) !important; text-decoration: none !important;
  transition: all var(--dur) var(--ease) !important; position: relative;
  background: transparent !important; border: none !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {
  background: var(--panel2) !important; color: var(--text) !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][disabled] {
  background: var(--green-dim) !important; color: var(--green) !important;
  font-weight: 500 !important; opacity: 1 !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][disabled]::before {
  content: ""; position: absolute; left: 0; top: 7px; bottom: 7px; width: 2px;
  background: var(--green); border-radius: 1px;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] * { color: inherit !important; }
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] {
  font-size: 16px !important;
}

/* ---- 侧边栏折叠（规格 §三 2：admin 侧边栏支持一键收起） ----
   Streamlit 自带侧边栏折叠钮（Collapse sidebar）但位置在顶部，
   这里额外给一个侧边栏内的开关，收起时内容区自动变宽。 */
.side-collapse {
  display: flex; align-items: center; justify-content: center;
  width: 28px; height: 28px; border-radius: var(--radius-comp);
  border: 1px solid var(--border); background: var(--panel);
  color: var(--text3); cursor: pointer; font-size: 13px;
  transition: all var(--dur) var(--ease);
}
.side-collapse:hover { color: var(--green); border-color: var(--green); }

/* 分组标题 + 分割线 */
.nav-group-label {
  font-size: 12px; font-weight: 500; color: var(--text3);
  letter-spacing: .4px; padding: 16px 12px 6px;
}
.nav-sep { border: none; border-top: 1px solid var(--border); margin: 10px 6px; }

/* 侧边栏品牌行（顶部栏已放 Logo，这里只留空间名） */
.brand-row {
  display: flex; align-items: center; gap: 10px;
  padding: 0 4px 10px; margin-bottom: 6px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
.brand-row .name { font-size: 14px; font-weight: 600; color: var(--text); }
.brand-row .sub { font-size: 10px; color: var(--text3); display: block; letter-spacing: .5px; }
.brand-row .pixel-pal { flex-shrink: 0; }

/* 侧边栏内的普通按钮 */
[data-testid="stSidebar"] .stButton button {
  background: transparent !important; color: var(--text2) !important;
  border: 1px solid transparent !important; border-radius: var(--radius-comp) !important;
  font-size: 13px !important; text-align: left !important;
  padding: 7px 12px !important; min-height: 34px !important;
  justify-content: flex-start !important; width: 100% !important;
  box-shadow: none !important;
  transition: all var(--dur) var(--ease) !important;
}
[data-testid="stSidebar"] .stButton button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
}
[data-testid="stSidebar"] .stButton button:disabled,
[data-testid="stSidebar"] .stButton button[disabled] {
  background: var(--green-dim) !important; color: var(--green) !important;
  border-color: transparent !important; font-weight: 500 !important; opacity: 1 !important;
}
[data-testid="stSidebar"] .stButton button > div,
[data-testid="stSidebar"] .stButton button > div > div {
  justify-content: flex-start !important; width: 100% !important;
  color: inherit !important; font-size: 13px !important;
}
[data-testid="stSidebar"] .stButton button p,
[data-testid="stSidebar"] .stButton button [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] .stButton button [data-testid="stMarkdownContainer"] p {
  color: inherit !important; text-align: left !important;
  font-size: 13px !important; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis;
}
[data-testid="stSidebar"] .stButton button:has([data-testid="stIconMaterial"]) {
  width: 30px !important; min-width: 30px !important; height: 30px !important;
  padding: 0 !important; border-radius: var(--radius-comp) !important;
  font-size: 13px !important; justify-content: center !important;
}
[data-testid="stSidebar"] .stButton button:has([data-testid="stIconMaterial"]) > div {
  justify-content: center !important; width: auto !important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input {
  height: 34px !important; font-size: 13px !important;
  background: var(--panel2) !important; border-radius: var(--radius-comp) !important;
  border: 1px solid transparent !important; color: var(--text) !important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] input:focus {
  background: var(--panel) !important; border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
}
[data-testid="stSidebar"] [data-testid="stTextInput"] label {
  font-size: 12px !important; color: var(--text3) !important;
}

/* 用户卡（侧边栏底部保留一份，顶部栏也有） */
.user-card {
  display: flex; align-items: center; gap: 10px; padding: 8px 10px;
  border-radius: var(--radius-comp); background: var(--panel2);
}
.user-card .avatar {
  width: 28px; height: 28px; border-radius: 50%; background: var(--green);
  color: #fff; display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600; flex-shrink: 0;
}
.user-card .meta { line-height: 1.3; min-width: 0; }
.user-card .meta b { font-size: 13px; font-weight: 500; color: var(--text); display: block; }
.user-card .meta span { font-size: 11px; color: var(--text3); }

/* ========== Pixel Pal（品牌像素机器人） ========== */
.pixel-pal { display: grid; grid-template-columns: repeat(5, 4px); grid-template-rows: repeat(7, 4px); gap: 1px; }
.pixel-pal i { background: var(--green); border-radius: .5px; }
.pixel-pal i.e { background: var(--green); transform: rotate(45deg) scale(.82); }
.pixel-pal i.o { background: transparent; }
.topbar .pixel-pal i { background: var(--green); }
.topbar .pixel-pal i.e { background: var(--green); }
.topbar .pixel-pal i.o { background: transparent; }

/* ===================================================================
   2. 卡片 / 阴影 / 圆角（规格 §一 1）
   =================================================================== */
.card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 16px;
  box-shadow: var(--shadow-1);
  transition: box-shadow var(--dur) var(--ease), transform var(--dur) var(--ease);
}
.card-hover:hover { box-shadow: var(--shadow-2); transform: translateY(-2px); }
.card-tight { padding: 12px 16px; }
.card-head {
  display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
  padding-bottom: 10px; border-bottom: 1px solid var(--border);
}
.card-head .pg-sub { margin: 0; }
.card-head .pg-aux { margin-left: auto; text-align: right; }

/* ===================================================================
   3. 状态胶囊 / 标签（标签圆角 4px）
   =================================================================== */
.pill {
  display: inline-flex; align-items: center; gap: 6px;
  height: 24px; padding: 0 10px; border-radius: var(--radius-tag);
  font-size: 12px; font-weight: 500; white-space: nowrap;
  background: var(--panel2); color: var(--text2); border: 1px solid var(--border);
  transition: all var(--dur) var(--ease);
}
.pill .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.pill-green  { color: #059669; background: rgba(16,185,129,.08);  border-color: rgba(16,185,129,.22); }
.pill-blue   { color: #2563EB; background: rgba(59,130,246,.08);  border-color: rgba(59,130,246,.22); }
.pill-orange { color: #B45309; background: rgba(245,158,11,.10);  border-color: rgba(245,158,11,.26); }
.pill-red    { color: #DC2626; background: rgba(239,68,68,.08);   border-color: rgba(239,68,68,.22); }
.pill-grey   { color: #64748B; background: var(--panel2);          border-color: var(--border); }

/* 标签：浅底深字，无描边（规格 §二 2「浅底深字」） */
.tag {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 2px 8px; border-radius: var(--radius-tag);
  font-size: 12px; font-weight: 500; white-space: nowrap;
  border: none;
}
.tag-primary { color: #047857; background: rgba(16,185,129,.10); }
.tag-info    { color: #2563EB; background: rgba(59,130,246,.10); }
.tag-success { color: #047857; background: rgba(16,185,129,.10); }
.tag-warning { color: #B45309; background: rgba(245,158,11,.12); }
.tag-muted   { color: #64748B; background: rgba(100,116,139,.10); }
.tag-danger  { color: #DC2626; background: rgba(239,68,68,.10); }

/* 文件类型图标（带色块） */
.ficon {
  display: inline-flex; align-items: center; justify-content: center;
  width: 26px; height: 26px; border-radius: var(--radius-tag); margin-right: 10px;
  font-size: 10px; font-weight: 700; flex-shrink: 0; letter-spacing: -.2px;
}

/* ===================================================================
   4. 按钮（四态：默认 / hover / active / 禁用，规格 §三 1）
   =================================================================== */
.stButton button, .stDownloadButton button {
  border-radius: var(--radius-comp) !important;
  font-size: 14px !important; font-weight: 500 !important;
  transition: all var(--dur) var(--ease) !important;
  box-shadow: none !important; min-height: 38px !important;
  background: var(--panel) !important; color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
}
.stButton button:hover, .stDownloadButton button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--green) !important;
}
.stButton button:active, .stDownloadButton button:active {
  transform: scale(.98) !important;
}
.stButton button[kind="primary"] {
  background: var(--green) !important; color: #fff !important;
  border: none !important; font-weight: 500 !important;
}
.stButton button[kind="primary"]:hover {
  background: #059669 !important; color: #fff !important;
  filter: none !important;
}
.stButton button[kind="primary"]:active { background: #047857 !important; }
.stButton button:disabled, .stButton button[disabled] {
  opacity: 1 !important; color: #6EE7B7 !important;
  background: var(--panel2) !important; border-color: var(--border) !important;
  cursor: not-allowed !important;
}
.stButton button p, .stDownloadButton button p,
.stButton button [data-testid="stMarkdownContainer"],
.stDownloadButton button [data-testid="stMarkdownContainer"],
.stButton button [data-testid="stMarkdownContainer"] p,
.stDownloadButton button [data-testid="stMarkdownContainer"] p {
  color: inherit !important;
}
/* popover 触发钮：Streamlit 1.66 的 st.popover 渲染成**带深色底**的按钮，
   浅色主题下是黑方块（v0.7.0 实测）——覆写为普通次级按钮。 */
.stPopover button, [data-testid="stPopover"] button {
  background: var(--panel) !important;
  color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
  border-radius: var(--radius-comp) !important;
  font-size: 14px !important; font-weight: 500 !important;
  min-height: 38px !important;
  box-shadow: none !important;
  transition: all var(--dur) var(--ease) !important;
}
.stPopover button:hover, [data-testid="stPopover"] button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--green) !important;
}
.stPopover button p, [data-testid="stPopover"] button p,
.stPopover button [data-testid="stMarkdownContainer"] p {
  color: inherit !important;
}

/* 文字链式按钮 */
.btn-link {
  font-size: 12px; color: var(--text2); cursor: pointer;
  padding: 4px 8px; border-radius: var(--radius-tag); border: none;
  background: transparent; transition: all var(--dur) var(--ease);
}
.btn-link:hover { color: var(--green); background: var(--green-dim); }
.btn-link:active { transform: scale(.96); }
.btn-link.danger:hover { color: #EF4444; background: rgba(239,68,68,.09); }

/* ===================================================================
   5. 表单控件（42px 高 + 主色焦点光晕 + 错误红框）
   =================================================================== */
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea {
  background: var(--panel) !important; border: 1px solid var(--border2) !important;
  border-radius: var(--radius-comp) !important; color: var(--text) !important;
  font-size: 14px !important; height: 42px !important; padding: 0 12px !important;
  font-family: var(--font) !important;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease) !important;
}
[data-testid="stTextArea"] textarea { height: auto !important; min-height: 76px !important; }
[data-testid="stTextInput"] input:focus, [data-testid="stTextArea"] textarea:focus {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
  outline: none !important;
}
[data-testid="stTextInput"] label, [data-testid="stTextArea"] label,
[data-testid="stSelectbox"] label, [data-testid="stCheckbox"] label {
  font-size: 14px !important; color: var(--text) !important; font-weight: 400 !important;
  margin-bottom: 6px !important;
}
.input-error input, .input-error textarea {
  border-color: #EF4444 !important; background: rgba(239,68,68,.03) !important;
}
.field-error { font-size: 12px; color: #EF4444; margin-top: 6px; line-height: 18px; }

/* 提示条 */
.alert-bar {
  display: flex; align-items: flex-start; gap: 8px;
  padding: 10px 12px; border-radius: var(--radius-comp);
  font-size: 14px; line-height: 20px; margin-bottom: 16px;
  border: 1px solid transparent;
}
.alert-error { color: #B91C1C; background: rgba(239,68,68,.08); border-color: rgba(239,68,68,.24); }
.alert-success { color: #047857; background: rgba(16,185,129,.08); border-color: rgba(16,185,129,.24); }
.alert-info { color: #1D4ED8; background: rgba(59,130,246,.08); border-color: rgba(59,130,246,.24); }
.alert-warn { color: #B45309; background: rgba(245,158,11,.10); border-color: rgba(245,158,11,.26); }

/* Toast（右上角浮层，规格 §三 1） */
.toast-wrap {
  position: fixed; top: 60px; right: 20px; z-index: 1100;
  display: flex; flex-direction: column; gap: 8px; pointer-events: none;
}
.toast {
  display: flex; align-items: center; gap: 8px;
  min-width: 220px; max-width: 360px; padding: 10px 14px;
  border-radius: var(--radius-card); background: var(--panel);
  border: 1px solid var(--border); box-shadow: var(--shadow-3);
  font-size: 14px; color: var(--text);
  animation: toastIn .2s var(--ease) both;
}
.toast .t-dot { width: 8px; height: 8px; border-radius: 50%; flex-shrink: 0; }
.toast.success .t-dot { background: #10B981; }
.toast.error .t-dot { background: #EF4444; }
.toast.warn .t-dot { background: #F59E0B; }
.toast.info .t-dot { background: #3B82F6; }
@keyframes toastIn { from { opacity: 0; transform: translateX(16px); } to { opacity: 1; transform: none; } }

/* ===================================================================
   6. Tabs（选中底部绿条，规格 §二 5）
   =================================================================== */
.stTabs [data-baseweb="tab-list"] { gap: 24px; background: transparent; border-bottom: 1px solid var(--border); }
.stTabs [data-baseweb="tab"] {
  background: transparent; padding: 10px 2px; font-size: 14px; color: var(--text2);
  transition: color var(--dur) var(--ease);
}
.stTabs [data-baseweb="tab"]:hover { color: var(--text); }
.stTabs [data-baseweb="tab"][aria-selected="true"] { color: var(--green) !important; font-weight: 500 !important; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
.stTabs button[role="tab"] { position: relative; }
.stTabs button[role="tab"][aria-selected="true"]::after {
  content: ""; position: absolute; left: 0; right: 0; bottom: -1px;
  height: 2px; background: var(--green); border-radius: 1px;
  animation: tabUnderline .18s var(--ease);
}
@keyframes tabUnderline {
  from { transform: scaleX(.4); opacity: .4; }
  to { transform: scaleX(1); opacity: 1; }
}

/* ===================================================================
   7. 复选框 / 下拉框（Streamlit 1.66 = React Aria）
   =================================================================== */
[data-testid="stCheckbox"] label, [data-testid="stRadio"] label { font-size: 14px !important; }
[data-testid="stCheckbox"] label > div:not([data-testid="stWidgetLabel"]),
[data-testid="stRadio"] label > div:not([data-testid="stWidgetLabel"]) {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  border-radius: var(--radius-tag) !important;
}
[data-testid="stCheckbox"] input[type="checkbox"] {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  accent-color: var(--green) !important;
}
[data-testid="stCheckbox"] svg, [data-testid="stRadio"] svg { color: var(--green) !important; }
[data-testid="stSelectbox"] .react-aria-ComboBox > div {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  color: var(--text) !important;
  border-radius: var(--radius-comp) !important;
  min-height: 42px !important;
}
[data-testid="stSelectbox"] .react-aria-ComboBox input {
  color: var(--text) !important; background-color: transparent !important;
}
[data-testid="stSelectbox"] .react-aria-ComboBox svg { color: var(--text2) !important; }

/* ===================================================================
   8. 列表 / 表格
   =================================================================== */
.list { background: var(--panel); border: 1px solid var(--border);
        border-radius: var(--radius-card); overflow: hidden; box-shadow: var(--shadow-1); }
.list-head, .list-row { display: flex; align-items: center; padding: 0 16px; }
.list-head {
  height: 38px; font-size: 12px; font-weight: 500; color: var(--text3);
  background: var(--panel2); border-bottom: 1px solid var(--border); letter-spacing: .3px;
}
.list-row {
  min-height: 40px; font-size: 14px; color: var(--text);
  border-bottom: 1px solid var(--border); transition: background var(--dur) var(--ease);
}
.list-row:last-child { border-bottom: none; }
.list-row:hover { background: var(--panel2); }
.list-row .cell-main { flex: 1; min-width: 0; display: flex; align-items: center; }
.list-row .cell-name { font-size: 14px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.list-row .cell-aux { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: var(--text3); }
.list-actions { display: flex; gap: 4px; align-items: center; opacity: 0; transition: opacity var(--dur) var(--ease); }
.list-row:hover .list-actions { opacity: 1; }
/* 通用 hover 显隐（v0.7.0）：用 st.container(key=...) 挂 st-key-* 钩子的行，
   hover 时显出操作列。适用于 st.columns 拼的表格行（没有 .list-row 祖先）。 */
[class*="st-key-"] .list-actions { opacity: 0; transition: opacity var(--dur) var(--ease); }
[class*="st-key-"]:hover .list-actions { opacity: 1; }

/* 用 st.columns 拼的表格：表头 / 数据列同一套权重 → 像素级对齐 */
.tbl-th {
  font-size: 12px; font-weight: 500; color: var(--text3);
  padding: 8px 12px; border-bottom: 1px solid var(--border);
  letter-spacing: .3px; white-space: nowrap;
}
.cell-main, .cell-aux { padding: 6px 0; }
.cell-name { font-size: 14px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cell-aux { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: var(--text3); }
.tbl { width: 100%; border-collapse: collapse; font-size: 14px; }
.tbl th { font-size: 12px; font-weight: 500; color: var(--text3); text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }
.tbl td { padding: 11px 12px; border-bottom: 1px solid var(--border); vertical-align: middle; }
.tbl tbody tr { transition: background var(--dur) var(--ease); }
.tbl tbody tr:hover { background: var(--panel2); }
.tbl tbody tr:last-child td { border-bottom: none; }
.tbl-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card); overflow: hidden; box-shadow: var(--shadow-1); }
.matrix th:not(:first-child), .matrix td:not(:first-child) { text-align: center; width: 96px; }
.tick { cursor: pointer; color: var(--text3); opacity: .35; font-size: 14px; transition: all var(--dur) var(--ease); }
.tick.on { color: var(--green); opacity: 1; }

/* ===================================================================
   9. 统计卡（左侧图标 + 加粗数字 + 灰色说明，规格 §二 3）
   =================================================================== */
.stat-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; }
.stat-card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 16px;
  box-shadow: var(--shadow-1);
  display: flex; align-items: flex-start; gap: 12px;
  transition: all var(--dur) var(--ease);
}
.stat-card:hover { box-shadow: var(--shadow-2); transform: translateY(-2px); }
.stat-card .sc-icon {
  width: 36px; height: 36px; border-radius: var(--radius-comp); flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  background: var(--green-dim); color: var(--green); font-size: 16px;
}
.stat-card .sc-body { min-width: 0; }
.stat-card .sc-label { font-size: 12px; color: var(--text3); line-height: 18px; margin-bottom: 2px; }
.stat-card .sc-value { font-size: 24px; font-weight: 600; color: var(--text); line-height: 30px; letter-spacing: -.4px; }
.stat-card .sc-unit { font-size: 13px; color: var(--text3); font-weight: 400; margin-left: 4px; }
.stat-card .sc-hint { font-size: 12px; color: var(--text3); line-height: 18px; margin-top: 2px; }

/* ===================================================================
   10. 状态栏（面包屑 + 轻量标签，规格 §二 2）
   =================================================================== */
.status-bar {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 10px 16px; margin-bottom: 20px;
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); box-shadow: var(--shadow-1);
}
.status-bar .sb-crumb { display: flex; align-items: center; gap: 8px; }
.status-bar .sb-kb { font-size: 14px; font-weight: 500; color: var(--text); }
.status-bar .sb-sep { color: var(--text3); font-size: 14px; }
.status-bar .sb-page { font-size: 14px; color: var(--text2); }
.status-bar .sb-tags { display: flex; align-items: center; gap: 6px; margin-left: auto; }

/* ===================================================================
   11. 对话区（气泡左问右答 + 引用折叠卡 + hover 操作）
   =================================================================== */
.chat-area { display: flex; flex-direction: column; gap: 24px; padding-bottom: 8px; }
.msg { display: flex; gap: 12px; }
.msg.user { flex-direction: row-reverse; }
.msg .bubble {
  max-width: 78%; padding: 12px 16px; border-radius: var(--radius-card);
  font-size: 14px; line-height: 22px; word-break: break-word;
}
.msg .bubble.user-bubble { background: var(--green); color: #fff; border-bottom-right-radius: 4px; }
.msg .bubble.ai-bubble {
  background: var(--panel); color: var(--text);
  border: 1px solid var(--border); border-bottom-left-radius: 4px;
  box-shadow: var(--shadow-1);
}
.msg .bubble.ai-bubble code {
  background: var(--panel2); padding: 1px 5px; border-radius: var(--radius-tag); font-size: 13px;
}
.msg .meta-line {
  display: flex; align-items: center; gap: 8px; margin-bottom: 6px;
  font-size: 12px; color: var(--text3);
}
.msg.user .meta-line { justify-content: flex-end; }
.msg .avatar-sm {
  width: 30px; height: 30px; border-radius: var(--radius-comp); flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600;
}
.msg .avatar-sm.u { background: var(--panel2); color: var(--text2); border: 1px solid var(--border); }
.msg .avatar-sm.a { background: var(--green-dim); color: var(--green); border: 1px solid var(--green-b); }

/* 引用来源：可折叠灰色小卡 + 原文跳转入口（规格 §二 2） */
.cite-block { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border); }
.cite-block .cite-title {
  font-size: 12px; color: var(--text3); margin-bottom: 8px;
  display: flex; align-items: center; gap: 6px; cursor: pointer;
  list-style: none; user-select: none;
  transition: color var(--dur) var(--ease);
}
.cite-block .cite-title::-webkit-details-marker { display: none; }
.cite-block .cite-title:hover { color: var(--text2); }
.cite-block[open] .cite-title { margin-bottom: 8px; color: var(--text2); }
.cite-card {
  border: 1px solid var(--border); border-radius: var(--radius-comp);
  padding: 8px 12px; margin-bottom: 6px; background: var(--panel2);
  transition: all var(--dur) var(--ease);
}
.cite-card:hover { background: var(--panel); border-color: var(--border2); }
.cite-card .cite-src { font-size: 13px; font-weight: 500; color: var(--text); }
.cite-card .cite-loc { font-size: 12px; color: var(--text3); margin-left: 6px; }
.cite-card .cite-frag { font-size: 13px; color: var(--text2); line-height: 20px; margin-top: 4px; }
.cite-card .cite-go {
  font-size: 12px; color: var(--green); cursor: pointer; margin-top: 6px;
  display: inline-block; transition: color var(--dur) var(--ease);
}
.cite-card .cite-go:hover { text-decoration: underline; }
sup.cite { font-size: 10px; color: var(--green); cursor: pointer; padding: 0 2px; }
sup.cite a { color: var(--green); text-decoration: none; }
sup.cite a:hover { background: var(--green-dim); border-radius: 3px; }

/* 消息 hover 操作条（复制 / 赞 / 踩 / 重生成，规格 §二 2） */
.msg-actions {
  display: flex; align-items: center; gap: 2px; margin-top: 6px;
  opacity: 0; transition: opacity var(--dur) var(--ease);
}
.msg:hover .msg-actions { opacity: 1; }
.msg-actions .ma-btn {
  font-size: 12px; color: var(--text3); cursor: pointer;
  padding: 3px 7px; border-radius: var(--radius-tag); border: none;
  background: transparent; transition: all var(--dur) var(--ease);
}
.msg-actions .ma-btn:hover { color: var(--green); background: var(--green-dim); }
.msg-actions .ma-btn:active { transform: scale(.94); }

/* 空状态（规格 §三 3：插画 + 引导文案 + 操作按钮） */
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; padding: 56px 24px; gap: 10px;
}
.empty-state .es-art { margin-bottom: 12px; opacity: .9; }
.empty-state .es-title { font-size: 16px; font-weight: 500; color: var(--text); line-height: 24px; }
.empty-state .es-sub { font-size: 14px; color: var(--text2); line-height: 22px; }
.empty-state .es-actions { margin-top: 14px; display: flex; gap: 8px; }
.suggest-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-top: 20px; max-width: 640px; }
.suggest-item {
  display: flex; align-items: center; gap: 8px; padding: 12px 14px;
  border: 1px solid var(--border); border-radius: var(--radius-card);
  background: var(--panel); font-size: 14px; color: var(--text2);
  cursor: pointer; text-align: left;
  box-shadow: var(--shadow-1);
  transition: all var(--dur) var(--ease);
}
.suggest-item:hover {
  border-color: var(--green); color: var(--text);
  box-shadow: var(--shadow-2); transform: translateY(-2px);
}
.suggest-item .s-ico { color: var(--green); flex-shrink: 0; }

/* ===================================================================
   11. 输入区（44px + 多行 + 附件按钮，规格 §二 2）
   =================================================================== */
[data-testid="stChatInput"] {
  max-width: 100% !important; margin: 0 auto !important; width: 100% !important;
}
[data-testid="stChatInput"] > div {
  border-radius: var(--radius-card) !important;
  border: 1px solid var(--border2) !important;
  background: var(--panel) !important;
  box-shadow: var(--shadow-1) !important;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease) !important;
}
[data-testid="stChatInput"]:focus-within > div {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
}
[data-testid="stChatInput"] textarea {
  font-size: 14px !important; line-height: 22px !important;
  color: var(--text) !important; background: transparent !important;
  font-family: var(--font) !important;
  min-height: 44px !important;
  border: none !important; box-shadow: none !important; outline: none !important;
}
/* 左侧附件按钮（规格 §二 2）：Streamlit 的 chat_input 自带发送钮，
   附件钮用绝对定位贴在输入框左侧内缘（textarea 左侧留出 32px 让位） */
[data-testid="stChatInput"] { position: relative; }
[data-testid="stChatInput"]::before {
  content: "📎"; position: absolute; left: 46px; bottom: 14px; z-index: 5;
  font-size: 15px; opacity: .45; cursor: pointer; pointer-events: none;
  transition: opacity var(--dur) var(--ease);
}
[data-testid="stChatInput"]:hover::before { opacity: .85; }
[data-testid="stChatInput"] button[kind="primary"] {
  background: var(--green) !important; color: #fff !important;
  border: none !important; border-radius: var(--radius-comp) !important;
  transition: all var(--dur) var(--ease) !important;
}
[data-testid="stChatInput"] button[kind="primary"]:hover { background: #059669 !important; }
[data-testid="stChatInput"] button[kind="primary"]:active { background: #047857 !important; transform: scale(.96); }
[data-testid="stChatInput"] button[kind="primary"] svg { color: #fff !important; }
.input-hint {
  max-width: 820px; margin: 6px auto 0; font-size: 12px; color: var(--text3);
  text-align: right; line-height: 18px;
}

/* ===================================================================
   12. 上传区（标准拖拽框，规格 §二 3）
   =================================================================== */
.upload-zone {
  border: 1.5px dashed var(--border2); border-radius: var(--radius-card);
  padding: 32px 20px; display: flex; flex-direction: column; align-items: center; gap: 8px;
  color: var(--text2); cursor: pointer; margin-bottom: 16px;
  background: var(--panel); transition: all var(--dur) var(--ease);
}
.upload-zone:hover { border-color: var(--green); background: var(--green-dim); color: var(--text); }
.upload-zone .uz-icon { font-size: 24px; color: var(--green); }
.upload-zone .uz-title { font-size: 14px; font-weight: 500; color: var(--text); }
.upload-zone .uz-sub { font-size: 12px; color: var(--text3); }
[data-testid="stFileUploaderDropzone"] { background: transparent !important; border: none !important; }
[data-testid="stFileUploaderDropzone"] button {
  background: var(--panel2) !important; color: var(--green) !important;
  border: 1px solid var(--green-b) !important; border-radius: var(--radius-comp) !important;
  font-size: 13px !important; min-height: 34px;
  transition: all var(--dur) var(--ease) !important;
}
[data-testid="stFileUploaderDropzone"] button:hover { background: var(--green-dim) !important; }
.upload-row {
  display: flex; align-items: center; gap: 12px; padding: 10px 14px;
  border: 1px solid var(--border); border-radius: var(--radius-comp); margin-bottom: 8px;
  background: var(--panel);
}
.upload-row .ur-name { flex: 1; font-size: 14px; color: var(--text); }
.progress-track { height: 4px; background: var(--panel2); border-radius: 2px; overflow: hidden; flex: 1; }
.progress-bar { height: 100%; background: var(--green); border-radius: 2px; transition: width .3s var(--ease); }

/* ===================================================================
   13. 空间卡 / 日志终端
   =================================================================== */
.space-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 16px; }
.space-card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 16px; cursor: pointer;
  box-shadow: var(--shadow-1); position: relative;
  transition: all var(--dur) var(--ease);
}
.space-card:hover { border-color: var(--green); box-shadow: var(--shadow-2); transform: translateY(-2px); }
.space-card.on { border-color: var(--green); box-shadow: 0 0 0 3px var(--green-dim); }
.space-card.ghost { border-style: dashed; color: var(--text3); background: transparent; box-shadow: none; }
.space-card .sp-check {
  /* 规格 §二 5：选中态对勾在**左上角**（原为右上角） */
  position: absolute; top: 10px; left: 12px; width: 20px; height: 20px;
  border-radius: 50%; background: var(--green); color: #fff;
  display: flex; align-items: center; justify-content: center; font-size: 12px;
}
.sc-head { display: flex; align-items: center; gap: 9px; margin-bottom: 8px; font-size: 14px; font-weight: 500; }
.sc-head .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.sc-head .dot.dim { background: var(--text3); }
.sc-meta { font-size: 13px; color: var(--text2); margin-bottom: 12px; }
.sc-foot { font-size: 12px; border-top: 1px solid var(--border); padding-top: 10px; color: var(--text3); }

.term {
  background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card);
  padding: 14px 16px; font-size: 12px; line-height: 22px; max-height: calc(100vh - 300px);
  overflow-y: auto; box-shadow: var(--shadow-1);
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
.term .ln { display: flex; gap: 12px; align-items: baseline; }
.term .lv { flex-shrink: 0; width: 48px; font-size: 11px; font-weight: 600; }
.term .lv.i { color: #059669; }
.term .lv.w { color: #B45309; }
.term .lv.e { color: #DC2626; }
.term .time { flex-shrink: 0; color: var(--text3); font-size: 11px; }
.term .md { flex-shrink: 0; width: 150px; color: var(--text3); overflow: hidden; text-overflow: ellipsis; }
.term .ln-msg { color: var(--text2); white-space: pre; overflow: hidden; text-overflow: ellipsis; }
.term mark { background: rgba(245,158,11,.28); color: inherit; border-radius: 2px; }

/* ===================================================================
   14. 登录页（左右分栏，规格 §二 1）
   注：Streamlit 的 markdown / widget 各自成块，HTML 标签无法跨块包裹，
   故左右分栏用 **CSS 定位** 实现：左侧品牌区 position:fixed 独立成块，
   右侧主区用 margin-left 让位。 */
.login-side {
  position: fixed; top: 0; left: 0; bottom: 0; width: 40%; min-width: 340px;
  background: linear-gradient(160deg, #0F172A 0%, #134E4A 60%, #065F46 100%);
  color: #fff; display: flex; flex-direction: column; justify-content: center;
  padding: 48px 44px; overflow: hidden; z-index: 5;
}
.login-side .ls-tag { font-size: 12px; letter-spacing: 2px; color: rgba(255,255,255,.55); text-transform: uppercase; }
.login-side .ls-title { font-size: 30px; font-weight: 600; line-height: 40px; margin: 14px 0 10px; }
.login-side .ls-sub { font-size: 14px; line-height: 24px; color: rgba(255,255,255,.72); max-width: 340px; }
.login-side .ls-graph { margin-top: 32px; opacity: .9; }
.login-side .ls-feats { margin-top: 28px; display: flex; flex-direction: column; gap: 12px; }
.login-side .ls-feat { display: flex; align-items: center; gap: 10px; font-size: 13px; color: rgba(255,255,255,.82); }
.login-side .ls-feat .dot { width: 5px; height: 5px; border-radius: 50%; background: #10B981; }
/* 右侧主区：让出左侧 40%
   注：Streamlit 的 widget 不能被 HTML 标签包裹，故用 **container key**
   拿到稳定的 `st-key-login_card` 钩子，再用 CSS 把整块推到右侧。 */
.st-key-login_card {
  margin-left: 40% !important; min-width: 340px;
  max-width: 360px !important; margin-right: auto !important;
  padding: 48px 24px !important;
  /* 垂直居中：撑满视口高度后用 flex 对齐 */
  min-height: 100vh; display: flex; flex-direction: column; justify-content: center;
}
.st-key-login_card > div { background: transparent !important; padding: 0 !important; }
/* 卡片本体 = tabs 容器（DOM 实测：品牌区是 stMarkdown 兄弟节点，
   表单在 tabs → stTabPanel → stVerticalBlock 里）。
   故**只给 tabs 容器加卡片底**，纵向块不加——否则会出现双层卡片。 */
.st-key-login_card [data-testid="stTabs"] {
  background: var(--panel) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-card) !important;
  box-shadow: var(--shadow-1) !important;
  padding: 20px 32px 32px !important;
  margin-top: 0 !important;
}
.st-key-login_card [data-testid="stTabs"] [data-baseweb="tab-list"] {
  margin-top: -20px;
}
.st-key-login_card [data-testid="stTabs"] [data-testid="stTabPanel"] [data-testid="stVerticalBlock"] {
  background: transparent !important;
  border: none !important; box-shadow: none !important; padding: 0 !important;
}
@media (max-width: 900px) {
  .login-side { display: none !important; }
  .st-key-login_card { margin-left: 0 !important; max-width: 100% !important; }
}
.login-brand { text-align: center; margin-bottom: 24px; }
.login-brand .lb-text { text-align: left; }
.login-brand .t { font-size: 20px; font-weight: 600; color: var(--text); letter-spacing: 1px; line-height: 28px; }
.login-brand .s { font-size: 13px; color: var(--text3); margin-top: 4px; }
.login-compliance { font-size: 12px; color: var(--text3); text-align: center; margin-top: 20px; line-height: 18px; }
.login-compliance a { color: var(--green); text-decoration: none; }
.login-compliance a:hover { text-decoration: underline; }
.lg-field { border-radius: var(--radius-comp); transition: box-shadow var(--dur) var(--ease); }
.lg-field.input-error [data-testid="stTextInput"] input {
  border-color: #EF4444 !important; background: rgba(239,68,68,.03) !important;
}
.submit-bar {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  padding: 10px 0; font-size: 14px; color: var(--text2);
}
/* 密码强度提示 */
.pw-strength { display: flex; align-items: center; gap: 6px; margin-top: 6px; }
.pw-strength .bar { flex: 1; height: 3px; border-radius: 2px; background: var(--panel2); overflow: hidden; }
.pw-strength .bar i { display: block; height: 100%; border-radius: 2px; transition: width var(--dur) var(--ease); }
.pw-strength .txt { font-size: 12px; color: var(--text3); flex-shrink: 0; }

/* ========== 折叠区块（st.expander） ==========
   Streamlit 的 expander 摘要条自带**深色底**，浅色主题下是突兀黑块
   （v0.7.0 实测）——这里统一覆写为浅色，页面侧不用再各自兜一遍。 */
.stExpander {
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important;
  background: var(--panel) !important;
  overflow: hidden;
}
.stExpander summary,
.stExpander [data-testid="stExpanderHeader"] {
  background: var(--panel2) !important;
  color: var(--text) !important;
}
.stExpander summary * { color: var(--text) !important; }
.stExpander [data-testid="stExpanderDetails"] { background: var(--panel) !important; }

/* ========== 卡片容器原语 ==========
   因 Streamlit 的 widget **不能被 HTML 标签包裹**（AGENTS.md §3.1 纪律 3），
   「白色卡片物理分区」只能靠 `st.container(key=...)` 取 `.st-key-*` 钩子后
   用 CSS 画卡片。故这里提供**通用规则**：任何以 `.st-key-mod_*` 命名的
   容器（即「模块卡片」）自动获得白卡外观 + 标题栏间距。
   页面侧只需 `st.container(key="mod_xxx")` + 一个 `.mod-head` 标题块。 */
[class*="st-key-mod_"] {
  background: var(--panel) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-card) !important;
  box-shadow: var(--shadow-1) !important;
  padding: 18px 20px !important;
  margin-bottom: var(--gap-module, 24px) !important;
}
[class*="st-key-mod_"] .mod-head {
  display: flex; align-items: center; gap: 8px;
  padding-bottom: 12px; margin-bottom: 14px;
  border-bottom: 1px solid var(--border);
}
[class*="st-key-mod_"] .mod-head .mh-idx {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 18px; height: 18px; padding: 0 5px; border-radius: var(--radius-tag);
  background: var(--green-dim); color: var(--green);
  font-size: 11px; font-weight: 600;
}
[class*="st-key-mod_"] .mod-head .mh-title {
  font-size: 14px; font-weight: 500; color: var(--text);
}
[class*="st-key-mod_"] .mod-head .mh-aux {
  margin-left: auto; font-size: 12px; color: var(--text3);
}

/* ===================================================================
   15. 动效 / 焦点态（规格 §三 1、§四 1）
   =================================================================== */
@keyframes fadeUp { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.fade-up { animation: fadeUp .2s var(--ease) both; }
/* 页面切换淡入（规格 §四 1） */
.stMainBlockContainer { animation: pageIn .2s var(--ease) both; }
@keyframes pageIn { from { opacity: .6; } to { opacity: 1; } }
@keyframes spin { to { transform: rotate(360deg); } }
.spinner {
  display: inline-block; width: 13px; height: 13px; border-radius: 50%;
  border: 2px solid rgba(255,255,255,.35); border-top-color: #fff;
  animation: spin .7s linear infinite; vertical-align: -2px; margin-right: 6px;
}
.spinner.dark { border-color: var(--border2); border-top-color: var(--green); }

/* 骨架屏（规格 §三 1：耗时操作配合局部骨架屏） */
.skeleton {
  background: linear-gradient(90deg, var(--panel2) 25%, var(--border) 50%, var(--panel2) 75%);
  background-size: 200% 100%; animation: shimmer 1.2s infinite;
  border-radius: var(--radius-tag); height: 12px; margin-bottom: 8px;
}
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }

/* 键盘焦点态清晰可见（无障碍，规格 §三 3） */
button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible,
[tabindex]:focus-visible {
  outline: 2px solid var(--green) !important;
  outline-offset: 2px !important;
}
</style>
"""


def inject_design() -> None:
    """注入设计系统组件 CSS（LLD §1.10.3）。"""
    st.markdown(COMPONENT_CSS, unsafe_allow_html=True)


# =============================================================================
# 通用 HTML 片段（页面复用，避免各处重复拼串）
# =============================================================================

def esc(text) -> str:
    """HTML 转义。"""
    import html as _html
    return _html.escape(str(text if text is not None else ""), quote=False)


def pill(label: str, kind: str = "grey", dot: bool = False) -> str:
    """状态胶囊 HTML。kind: green/blue/orange/red/grey。"""
    d = '<span class="dot"></span>' if dot else ""
    return f'<span class="pill pill-{kind}">{d}{esc(label)}</span>'


def tag(label: str, kind: str = "muted") -> str:
    """标签 HTML。kind: primary/info/success/warning/muted/danger。"""
    return f'<span class="tag tag-{kind}">{esc(label)}</span>'


def file_icon(ext: str) -> str:
    """文件类型图标 HTML（带色块 + 字符）。"""
    ch, _, color = file_type_meta(ext)
    return (
        f'<span class="ficon" style="color:{color};background:{color}1A">{esc(ch)}</span>'
    )


def alert(message: str, kind: str = "error") -> str:
    """顶部提示条 HTML。kind: error/success/info/warn。"""
    return f'<div class="alert-bar alert-{kind}">{esc(message)}</div>'


def toast(message: str, kind: str = "success") -> str:
    """右上角 Toast HTML（规格 §三 1）。"""
    return (
        '<div class="toast-wrap">'
        f'<div class="toast {kind}"><span class="t-dot"></span>{esc(message)}</div>'
        "</div>"
    )


def stat_card(label: str, value, unit: str = "", hint: str = "", icon: str = "") -> str:
    """统计概览卡 HTML（左侧图标 + 加粗数字 + 灰色说明）。"""
    u = f'<span class="sc-unit">{esc(unit)}</span>' if unit else ""
    h = f'<div class="sc-hint">{esc(hint)}</div>' if hint else ""
    ico = (
        f'<div class="sc-icon">{icon}</div>' if icon else ""
    )
    return (
        f'<div class="stat-card">{ico}<div class="sc-body">'
        f'<div class="sc-label">{esc(label)}</div>'
        f'<div class="sc-value">{esc(value)}{u}</div>{h}</div></div>'
    )


def file_permission_tag(employee_visible: bool) -> str:
    """文档权限标签：employee 可见（蓝） / 仅管理员（灰）。"""
    if employee_visible:
        return tag("employee 角色", "info")
    return tag("仅管理员", "muted")


def empty_art(kind: str = "doc") -> str:
    """空状态插画（规格 §三 3：杜绝空白页面）。

    纯 SVG 线性插画（16px 线性风格、克制不喧宾夺主）：

    Args:
        kind: doc（文档）/ chat（会话）/ search（搜索）/ file（文件）。

    Returns:
        SVG HTML 片段。
    """
    arts = {
        "doc": (
            '<svg width="72" height="72" viewBox="0 0 72 72" fill="none" '
            'xmlns="http://www.w3.org/2000/svg">'
            '<rect x="18" y="12" width="36" height="48" rx="4" '
            'stroke="currentColor" stroke-width="2" opacity=".35"/>'
            '<path d="M26 28h20M26 36h20M26 44h12" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" opacity=".55"/>'
            '<circle cx="52" cy="52" r="12" stroke="currentColor" '
            'stroke-width="2" opacity=".5"/>'
            '<path d="M47 52h10M52 47v10" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" opacity=".7"/>'
            "</svg>"
        ),
        "chat": (
            '<svg width="72" height="72" viewBox="0 0 72 72" fill="none" '
            'xmlns="http://www.w3.org/2000/svg">'
            '<rect x="12" y="16" width="48" height="32" rx="6" '
            'stroke="currentColor" stroke-width="2" opacity=".35"/>'
            '<path d="M24 48v8l8-8" stroke="currentColor" stroke-width="2" '
            'stroke-linejoin="round" opacity=".45"/>'
            '<path d="M24 30h24M24 38h14" stroke="currentColor" '
            'stroke-width="2" stroke-linecap="round" opacity=".55"/>'
            "</svg>"
        ),
        "search": (
            '<svg width="72" height="72" viewBox="0 0 72 72" fill="none" '
            'xmlns="http://www.w3.org/2000/svg">'
            '<circle cx="32" cy="32" r="16" stroke="currentColor" '
            'stroke-width="2" opacity=".4"/>'
            '<path d="M44 44l12 12" stroke="currentColor" stroke-width="2" '
            'stroke-linecap="round" opacity=".6"/>'
            "</svg>"
        ),
    }
    return arts.get(kind, arts["doc"])
