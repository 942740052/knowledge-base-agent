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
.pg-aux   { font-size: 12px; font-weight: 400; color: var(--text2); line-height: 18px; }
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
  font-size: 12px; font-weight: 500; color: var(--text2);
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
/* 文件类型标签（v0.8.0 规格 §二 2「MD/TXT/DOCX 文件类型统一为不同底色的
   圆角标签」）——按扩展名给不同色系，与图标色块呼应。 */
.ftag {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 34px; padding: 2px 8px; border-radius: var(--radius-tag);
  font-size: 11px; font-weight: 700; letter-spacing: .3px;
}
.ftag-md   { color: #2563EB; background: rgba(59,130,246,.12); }
.ftag-txt  { color: #64748B; background: rgba(100,116,139,.12); }
.ftag-pdf  { color: #DC2626; background: rgba(239,68,68,.12); }
.ftag-docx { color: #2563EB; background: rgba(59,130,246,.12); }
.ftag-doc  { color: #2563EB; background: rgba(59,130,246,.12); }
.ftag-web  { color: #047857; background: rgba(16,185,129,.12); }
.ftag-other{ color: #64748B; background: rgba(100,116,139,.12); }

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
  background: var(--panel) !important; border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important; color: var(--text) !important;
  font-size: 14px !important; height: 42px !important; padding: 0 12px !important;
  font-family: var(--font) !important;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease) !important;
}
[data-testid="stTextArea"] textarea { height: auto !important; min-height: 76px !important; }
[data-testid="stTextInput"] input:hover, [data-testid="stTextArea"] textarea:hover {
  border-color: var(--border2) !important;
}
[data-testid="stTextInput"] input:focus, [data-testid="stTextArea"] textarea:focus {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
  outline: none !important;
}
[data-testid="stTextInput"] input::placeholder,
[data-testid="stTextArea"] textarea::placeholder { color: var(--text3) !important; }
[data-testid="stTextInput"] label, [data-testid="stTextArea"] label,
[data-testid="stSelectbox"] label, [data-testid="stCheckbox"] label {
  font-size: 14px !important; color: var(--text) !important; font-weight: 400 !important;
  margin-bottom: 6px !important;
}
.input-error input, .input-error textarea {
  border-color: #EF4444 !important; background: rgba(239,68,68,.03) !important;
}
.field-error { font-size: 12px; color: #EF4444; margin-top: 6px; line-height: 18px; }

/* ---- 密码可见按钮 / 输入框外壳（v0.8.0）----
   Streamlit 的输入框外壳 `stTextInputRootElement` 自带**深色底**
   （rgb(22,24,27)）→ 浅色主题下，密码框右侧的「眼睛」按钮周围
   是一块突兀的黑色（实测）。故把外壳底色改成面板色，
   并让眼睛图标（`[data-testid="stIconMaterial"]`）与输入框融为一体。 */
[data-testid="stTextInputRootElement"] {
  background: var(--panel) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important;
  overflow: hidden !important;
  transition: border-color var(--dur) var(--ease), box-shadow var(--dur) var(--ease) !important;
}
[data-testid="stTextInputRootElement"]:focus-within {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
}
[data-testid="stTextInputRootElement"] input {
  background: transparent !important; border: none !important;
  box-shadow: none !important;
}
/* 眼睛按钮：内嵌透明样式，与输入框融为一体 */
[data-testid="stTextInputRootElement"] [data-testid="stIconMaterial"] {
  background: transparent !important; color: var(--text3) !important;
  border-radius: var(--radius-tag) !important;
  transition: all var(--dur) var(--ease) !important;
}
[data-testid="stTextInputRootElement"] [data-testid="stIconMaterial"]:hover {
  color: var(--text) !important; background: var(--panel2) !important;
}
[data-testid="stTextInputRootElement"] button {
  background: transparent !important; border: none !important;
  box-shadow: none !important;
}
[data-testid="stTextInputRootElement"] button:hover {
  background: var(--panel2) !important;
}

/* ---- 自定义复选框（v0.8.0）----
   浏览器原生 checkbox 与全页设计语言割裂——改为品牌绿填充 + 白色对勾。
   Streamlit 1.66 的 React Aria checkbox 结构是 `label > div`（不是
   `[data-testid="stWidgetLabel"]`），故选择器命中 `label > div`。 */
[data-testid="stCheckbox"] label > div:not([data-testid="stWidgetLabel"]) {
  width: 16px !important; height: 16px !important; min-width: 16px !important;
  border: 1px solid var(--border2) !important;
  border-radius: var(--radius-tag) !important;
  background: var(--panel) !important;
  transition: all var(--dur) var(--ease) !important;
  cursor: pointer;
}
[data-testid="stCheckbox"] label > div:not([data-testid="stWidgetLabel"]):hover {
  border-color: var(--green) !important; background: var(--green-dim) !important;
}
[data-testid="stCheckbox"] label > div[aria-checked="true"],
[data-testid="stCheckbox"] label > div[data-checked="true"] {
  background: var(--green) !important; border-color: var(--green) !important;
}
/* 选中态的对勾（React Aria 用 svg 画） */
[data-testid="stCheckbox"] label > div[aria-checked="true"] svg,
[data-testid="stCheckbox"] label > div[data-checked="true"] svg {
  stroke: #fff !important; color: #fff !important;
}
/* 复选框的文字标签 */
[data-testid="stCheckbox"] label p,
[data-testid="stCheckbox"] label [data-testid="stMarkdownContainer"] p {
  color: var(--text2) !important; font-size: 14px !important;
}

/* ---- 分段控件（胶囊式，v0.8.0）----
   规格：「ALL 选中用实心绿底白字，INFO/WARN/ERROR 分别对应蓝/橙/红色系，
   未选中为浅灰底」。
   ⚠️ **实现约束**：`st.markdown` 里的 `<script>` 不会被浏览器执行
   （v0.8.0 实测）→ 选中态**必须靠 server 端 class 驱动**，
   页面侧用 `st.container(key=f"seg_{name}_{'on' if cur else 'off'}")` 拿到
   `.st-key-seg_xxx_on` 钩子，再由下面的 CSS 选中态规则命中。 */
.seg {
  display: inline-flex; align-items: center; gap: 2px; padding: 3px;
  background: var(--panel2); border-radius: var(--radius-comp);
  border: 1px solid var(--border);
}
.seg-item {
  padding: 5px 14px; border-radius: var(--radius-tag);
  font-size: 13px; font-weight: 500; color: var(--text2);
  background: transparent; border: none; cursor: pointer;
  transition: all var(--dur) var(--ease); white-space: nowrap;
}
.seg-item:hover { color: var(--text); background: rgba(255,255,255,.5); }
.seg-item.on { background: var(--panel); color: var(--text); box-shadow: var(--shadow-1); }
.seg-item.on.seg-green { background: var(--green); color: #fff; box-shadow: none; }
.seg-item.on.seg-blue  { background: #3B82F6; color: #fff; box-shadow: none; }
.seg-item.on.seg-orange{ background: #F59E0B; color: #fff; box-shadow: none; }
.seg-item.on.seg-red   { background: #EF4444; color: #fff; box-shadow: none; }
.seg-item.on.seg-gray  { background: var(--text3); color: #fff; box-shadow: none; }

/* **server 端 class 驱动**的选中态（推荐用法）：
   页面侧 `st.container(key=f"seg_{name}_{'on' if cur else 'off'}")`
   → 命中 `.st-key-seg_*_on` 规则。 */
/* ---- 分段控件外壳（v0.8.0）----
   视觉上应是「**一个**胶囊壳 + 若干药丸项」，而不是四个独立药丸。
   故提供 `.st-key-segbar` 作为**外层壳**，内层各段去掉自己的壳。 */
.st-key-segbar {
  display: inline-flex !important; align-items: center !important;
  gap: 2px !important; padding: 3px !important;
  background: var(--panel2) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important;
}
.st-key-segbar > div { background: transparent !important; }
/* 壳内的段：无边框无底色（底色由选中态规则给） */
.st-key-segbar [class*="st-key-seg_"] {
  background: transparent !important; border: none !important;
  padding: 0 !important; border-radius: var(--radius-tag) !important;
}
/* 壳内的段若自带壳样式，会重复边框——用 `:not` 排除 */
.st-key-segbar [class*="st-key-seg_"] > div { background: transparent !important; }
.st-key-segbar [class*="st-key-seg_"] .stButton button {
  background: transparent !important; border: none !important;
  box-shadow: none !important; min-height: 30px !important; padding: 0 14px !important;
  font-size: 13px !important; font-weight: 500 !important;
  color: var(--text2) !important; border-radius: var(--radius-tag) !important;
  transition: all var(--dur) var(--ease) !important;
}
.st-key-segbar [class*="st-key-seg_"] .stButton button:hover {
  color: var(--text) !important; background: rgba(255,255,255,.5) !important;
}
/* 壳内的选中段：实心色底白字 */
.st-key-segbar [class*="_on"] .stButton button { color: #fff !important; }
.st-key-segbar .st-key-seg_all_on   { background: var(--green) !important; }
.st-key-segbar .st-key-seg_info_on  { background: #3B82F6 !important; }
.st-key-segbar .st-key-seg_warn_on  { background: #F59E0B !important; }
.st-key-segbar .st-key-seg_error_on { background: #EF4444 !important; }
[class*="st-key-seg_"] {
  display: inline-flex !important; align-items: center !important;
  padding: 3px !important; border-radius: var(--radius-comp) !important;
  background: var(--panel2) !important;
  border: 1px solid var(--border) !important;
}
[class*="st-key-seg_"] > div { background: transparent !important; }
/* 选中态：实心色底白字（按级别配色） */
[class*="st-key-seg_all_on"]   { background: var(--green) !important; border-color: var(--green) !important; }
[class*="st-key-seg_info_on"]  { background: #3B82F6 !important; border-color: #3B82F6 !important; }
[class*="st-key-seg_warn_on"]  { background: #F59E0B !important; border-color: #F59E0B !important; }
[class*="st-key-seg_error_on"] { background: #EF4444 !important; border-color: #EF4444 !important; }
[class*="st-key-seg_"][class*="_on"] .stButton button {
  background: transparent !important; border: none !important;
  color: #fff !important; font-weight: 500 !important;
  box-shadow: none !important; min-height: 30px !important; padding: 0 12px !important;
}
[class*="st-key-seg_"]:not([class*="_on"]) .stButton button {
  background: transparent !important; border: none !important;
  color: var(--text2) !important; font-weight: 500 !important;
  box-shadow: none !important; min-height: 30px !important; padding: 0 12px !important;
}
[class*="st-key-seg_"]:not([class*="_on"]) .stButton button:hover {
  color: var(--text) !important; background: var(--panel) !important;
}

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
  height: 38px; font-size: 12px; font-weight: 500; color: var(--text2);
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
.list-row .cell-aux { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: var(--text2); }
.list-actions { display: flex; gap: 4px; align-items: center; opacity: 0; transition: opacity var(--dur) var(--ease); }
.list-row:hover .list-actions { opacity: 1; }
/* 通用 hover 显隐（v0.7.0）：用 st.container(key=...) 挂 st-key-* 钩子的行，
   hover 时显出操作列。适用于 st.columns 拼的表格行（没有 .list-row 祖先）。 */
[class*="st-key-"] .list-actions { opacity: 0; transition: opacity var(--dur) var(--ease); }
[class*="st-key-"]:hover .list-actions { opacity: 1; }

/* 用 st.columns 拼的表格：表头 / 数据列同一套权重 → 像素级对齐 */
.tbl-th {
  font-size: 12px; font-weight: 600; color: var(--text2);
  padding: 9px 12px; border-bottom: 1px solid var(--border);
  letter-spacing: .3px; white-space: nowrap;
  background: var(--panel2);   /* v0.8.0：表头浅灰底 + 加粗 */
  border-radius: var(--radius-tag) var(--radius-tag) 0 0;
}
.cell-main, .cell-aux { padding: 6px 0; }
.cell-name { font-size: 14px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cell-aux { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; color: var(--text2); }
/* v0.8.0：表格数据行 hover 浅灰底（用 st-key 钩子的行也能命中） */
[class*="st-key-"]:hover > div > div > [data-testid="stHorizontalBlock"] {
  background: var(--panel2);
}
.tbl { width: 100%; border-collapse: collapse; font-size: 14px; }
.tbl th {
  font-size: 12px; font-weight: 600; color: var(--text2); text-align: left;
  padding: 10px 12px; border-bottom: 1px solid var(--border);
  background: var(--panel2); white-space: nowrap;
}
.tbl td { padding: 11px 12px; border-bottom: 1px solid var(--border); vertical-align: middle; }
.tbl tbody tr { transition: background var(--dur) var(--ease); }
.tbl tbody tr:hover { background: var(--panel2); }
.tbl tbody tr:last-child td { border-bottom: none; }
.tbl-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: var(--radius-card); overflow: hidden; box-shadow: var(--shadow-1); }
.matrix th:not(:first-child), .matrix td:not(:first-child) { text-align: center; width: 96px; }
.tick { cursor: pointer; color: var(--text3); opacity: .35; font-size: 14px; transition: all var(--dur) var(--ease); }
.tick.on { color: var(--green); opacity: 1; }

/* ---- 操作列：绿色文字按钮（v0.8.0）----
   规格：「操作列改为绿色文字按钮」——比图标钮更易识别点击目标。
   ⚠️ Streamlit 的表格操作列是**原生 st.button**（不是 HTML），
   故用 `.act-link` 的视觉规则作用在按钮上：
   页面侧给操作列容器加 class `col-actions`，或直接用
   `[class*="st-key-docact_"]` 这类钩子。 */
.act-link {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 4px 8px; border-radius: var(--radius-tag);
  font-size: 13px; color: var(--green); cursor: pointer;
  background: transparent; border: none;
  transition: all var(--dur) var(--ease); white-space: nowrap;
}
.act-link:hover { background: var(--green-dim); color: var(--green); }
.act-link.danger { color: #EF4444; }
.act-link.danger:hover { background: rgba(239,68,68,.10); color: #DC2626; }

/* 表格操作列里的原生按钮 → 绿色文字链 */
[class*="st-key-"][class*="act_"] .stButton button,
.col-actions .stButton button,
.list-actions .stButton button {
  background: transparent !important; border: none !important;
  box-shadow: none !important; color: var(--green) !important;
  font-size: 13px !important; font-weight: 500 !important;
  padding: 2px 6px !important; min-height: 24px !important;
  border-radius: var(--radius-tag) !important;
  transition: all var(--dur) var(--ease) !important;
}
[class*="st-key-"][class*="act_"] .stButton button:hover,
.col-actions .stButton button:hover,
.list-actions .stButton button:hover {
  background: var(--green-dim) !important; color: var(--green) !important;
}
/* 危险操作（删除）用红字 */
.col-actions .stButton button[data-testid="stBaseButton-primary"],
.list-actions .stKey__del button { color: #EF4444 !important; }
/* 危险红按钮通用态（v0.8.0）：容器 key 带 `_danger` 后缀 → 按钮红字 */
[class*="_danger"] .stButton button,
[class*="_danger"] .stDownloadButton button {
  color: #EF4444 !important;
}
[class*="_danger"] .stButton button:hover,
[class*="_danger"] .stDownloadButton button:hover {
  background: rgba(239,68,68,.10) !important; color: #DC2626 !important;
}

/* ===================================================================
   7.5 四级文字体系（v0.8.0 规格「二 · 规范文字层级」）
   —— 建立明确的四级字阶与色阶，替代「凭感觉调浅」的写法。
   =================================================================== */
.t-l1 { font-size: 16px; font-weight: 500; line-height: 24px; color: var(--text); }
.t-l2 { font-size: 14px; font-weight: 500; line-height: 22px; color: var(--text); }
.t-l3 { font-size: 14px; font-weight: 400; line-height: 20px; color: var(--text2); }
.t-l4 { font-size: 12px; font-weight: 400; line-height: 18px; color: var(--text2); }
/* 辅助/说明文字：统一收敛到 text2（不再用 text3 的过浅色）——
   规格「所有辅助文案统一使用规范次级灰色，保证可读性」 */
.pg-aux { font-size: 12px; line-height: 18px; color: var(--text2) !important; }
.cell-aux { color: var(--text2) !important; }
/* 协议类文字：品牌色 + 下划线，明确可点击（规格「协议文字增加品牌色 + 下划线」） */
.t-link {
  color: var(--green); text-decoration: underline;
  text-underline-offset: 2px; cursor: pointer;
}
.t-link:hover { color: var(--green-h, #059669); }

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
/* ---- 统计卡图标色系（v0.8.0 规格 §二 2「左侧图标配对应色系浅底色块」）----
   提供**两套**机制，页面侧二选一：
   ① **tone 类**（推荐，稳定）：`stat_card(..., tone="blue")` →
      `<div class="sc-icon sc-tone-blue">`；
   ② **顺序兜底**：`.stat-card:nth-child(n)` —— 仅在页面没有显式 tone 时生效，
      故**放在 tone 规则之后**（同权重时后者胜），显式 tone 不会被串色。 */
.sc-tone-green { background: rgba(16,185,129,.12) !important; color: #047857 !important; }
.sc-tone-blue  { background: rgba(59,130,246,.12) !important; color: #2563EB !important; }
.sc-tone-orange{ background: rgba(245,158,11,.14) !important; color: #B45309 !important; }
.sc-tone-red   { background: rgba(239,68,68,.12) !important; color: #DC2626 !important; }
.sc-tone-gray  { background: rgba(100,116,139,.12) !important; color: #64748B !important; }
/* 顺序兜底（仅对**没有** tone 类的图标生效） */
.stat-card .sc-icon:not([class*="sc-tone-"]):nth-of-type(1) { background: rgba(16,185,129,.12); color: #047857; }
.stat-card .sc-icon:not([class*="sc-tone-"]):nth-of-type(2) { background: rgba(59,130,246,.12); color: #2563EB; }
.stat-card .sc-icon:not([class*="sc-tone-"]):nth-of-type(3) { background: rgba(245,158,11,.14); color: #B45309; }
.stat-card .sc-icon:not([class*="sc-tone-"]):nth-of-type(4) { background: rgba(100,116,139,.12); color: #64748B; }
.stat-card .sc-body { min-width: 0; }
.stat-card .sc-label { font-size: 12px; color: var(--text2); line-height: 18px; margin-bottom: 2px; }
.stat-card .sc-value { font-size: 24px; font-weight: 600; color: var(--text); line-height: 30px; letter-spacing: -.4px; }
.stat-card .sc-unit { font-size: 13px; color: var(--text2); font-weight: 400; margin-left: 4px; }
.stat-card .sc-hint { font-size: 12px; color: var(--text2); line-height: 18px; margin-top: 2px; }

/* ---- 侧边会话区（v0.8.0 规格 §二 1）----
   「会话条目增加选中态（左侧 3px 绿边 + 浅绿背景）与 hover 态（浅灰背景），
   会话标题用正文字号，时间用小号灰色，拉开信息层级」 */
.sess-search-icon {
  position: absolute; z-index: 5; pointer-events: none;
  left: 34px; top: 3px; color: var(--text3); font-size: 13px;
}
/* 搜索框内缩，给放大镜图标让位 */
[data-testid="stSidebar"] .st-key-sess_search input { padding-left: 28px !important; }
/* 会话条目容器：hover 浅灰底 + 左侧绿边 */
.st-key-sessitem_cur, .st-key-sessitem_cur { position: relative; }
[class*="st-key-sessitem_"] {
  border-radius: var(--radius-comp) !important;
  transition: background var(--dur) var(--ease) !important;
}
[class*="st-key-sessitem_"]:hover { background: var(--panel2) !important; }
/* 选中态：左侧 3px 绿边 + 浅绿背景 */
[class*="st-key-sessitem_cur"] {
  background: var(--green-dim) !important;
  border-left: 3px solid var(--green) !important;
  padding-left: 6px !important;
}
[class*="st-key-sessitem_cur"] .stButton button {
  background: transparent !important; border: none !important;
  color: var(--green) !important; font-weight: 500 !important;
  opacity: 1 !important;
}
[class*="st-key-sessitem_cur"] .stButton button:disabled { color: var(--green) !important; }
/* 会话标题：正文字号；时间：小号灰（会话标题与时间拉开层级） */
.sess-title { font-size: 13px; color: var(--text2); line-height: 18px; }
.sess-time { font-size: 11px; color: var(--text2); line-height: 16px; }

/* ===================================================================
   10. 状态栏（面包屑 + 轻量标签，规格 §二 2）
   =================================================================== */
.status-bar {
  display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
  padding: 10px 16px; margin-bottom: 20px;
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); box-shadow: var(--shadow-1);
}
.status-bar .sb-row { display: flex; align-items: center; gap: 12px; width: 100%; }
.status-bar .sb-crumb { display: flex; align-items: center; gap: 8px; }
.status-bar .sb-kb { font-size: 14px; font-weight: 500; color: var(--text); }
.status-bar .sb-sep { color: var(--text3); font-size: 14px; }
.status-bar .sb-page { font-size: 14px; color: var(--text2); }
.status-bar .sb-tags { display: flex; align-items: center; gap: 6px; margin-left: auto; }

/* ---- 问答页顶部分层（v0.8.0 规格 §二 1）----
   第一行：面包屑 + 状态标签（.status-bar）
   第二行：新建 / 清空 次按钮（独立成行，工具条不与面包屑混排） */
.chat-toolbar { margin: -8px 0 20px 0; }
.chat-toolbar [data-testid="stButton"] button {
  background: var(--panel) !important; color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
}
.chat-toolbar [data-testid="stButton"] button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--green) !important;
}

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
  font-size: 12px; color: var(--text2); margin-bottom: 8px;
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
.cite-card .cite-loc { font-size: 12px; color: var(--text2); margin-left: 6px; }
.cite-card .cite-frag { font-size: 13px; color: var(--text2); line-height: 20px; margin-top: 4px; }
.cite-card .cite-go {
  font-size: 12px; color: var(--green); cursor: pointer; margin-top: 6px;
  display: inline-block; transition: color var(--dur) var(--ease);
  text-decoration: none;   /* v0.8.0：改为真实 <a> 后需去掉浏览器默认下划线 */
}
.cite-card .cite-go:hover { text-decoration: underline; color: #059669; }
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

/* 空状态（规格 §三 3：插画 + 引导文案 + 操作按钮；
   v0.8.0：放大插画 + 加粗加大主文案 + 辅助说明次级灰） */
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; padding: 64px 24px; gap: 10px;
}
.empty-state .es-art { margin-bottom: 16px; opacity: .95; }
.empty-state .es-art svg { width: 88px !important; height: 88px !important; }
.empty-state .es-title {
  font-size: 20px; font-weight: 600; color: var(--text); line-height: 28px;
}
.empty-state .es-sub { font-size: 14px; color: var(--text2); line-height: 22px; }
.empty-state .es-actions { margin-top: 14px; display: flex; gap: 8px; }

/* ---- 引导问题卡片（v0.8.0 规格 §二 1）----
   「4 个引导问题按钮统一为浅灰圆角样式，2×2 居中排列，
   hover 时变为浅绿底色」 */
.suggest-grid {
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px; margin-top: 20px; width: 100%; max-width: 560px;
}
.suggest-item {
  display: flex; align-items: center; gap: 8px;
  padding: 12px 14px; border-radius: var(--radius-card);
  background: var(--panel2); border: 1px solid transparent;
  font-size: 14px; color: var(--text2); text-align: left; cursor: pointer;
  transition: all var(--dur) var(--ease);
}
.suggest-item:hover {
  background: var(--green-dim); border-color: var(--green-b, rgba(16,185,129,.2));
  color: var(--text); transform: translateY(-2px);
  box-shadow: var(--shadow-1);
}
.suggest-item .s-ico { color: var(--green); font-weight: 700; flex-shrink: 0; }

/* ===================================================================
   11. 输入区（48px + 多行 + 附件按钮，v0.8.0 规格 §二 1）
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
  min-height: 48px !important;      /* v0.8.0：输入框高度加至 48px */
  border: none !important; box-shadow: none !important; outline: none !important;
}
/* 左侧附件按钮（规格 §二 2）：Streamlit 的 chat_input 自带发送钮，
   附件钮用绝对定位贴在输入框左侧内缘（textarea 左侧留出 32px 让位） */
[data-testid="stChatInput"] { position: relative; }
[data-testid="stChatInput"]::before {
  content: "📎"; position: absolute; left: 46px; bottom: 16px; z-index: 5;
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
/* 快捷键提示：12px 辅助灰，右下角（规格 §二 1：保证可读） */
.input-hint {
  max-width: 820px; margin: 8px auto 0; font-size: 12px; color: var(--text2);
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
.upload-zone .uz-sub { font-size: 12px; color: var(--text2); }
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
/* 「当前」角标（v0.8.0：右上角绿底白字小标，与左上对勾并存——
   对勾标**位置**，角标标**状态**） */
.sp-flag {
  position: absolute; top: 10px; right: 10px;
  padding: 2px 7px; border-radius: var(--radius-tag);
  background: var(--green); color: #fff;
  font-size: 11px; font-weight: 600; line-height: 16px; white-space: nowrap;
}
.sc-head { display: flex; align-items: center; gap: 9px; margin-bottom: 8px; font-size: 14px; font-weight: 500; }
.sc-head .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.sc-head .dot.dim { background: var(--text3); }
.sc-meta { font-size: 13px; color: var(--text2); margin-bottom: 12px; }
.sc-foot { font-size: 12px; border-top: 1px solid var(--border); padding-top: 10px; color: var(--text2); }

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
.term .time { flex-shrink: 0; color: var(--text2); font-size: 11px; }
.term .md { flex-shrink: 0; width: 150px; color: var(--text2); overflow: hidden; text-overflow: ellipsis; }
.term .ln-msg { color: var(--text2); white-space: pre; overflow: hidden; text-overflow: ellipsis; }
.term mark { background: rgba(245,158,11,.28); color: inherit; border-radius: 2px; }

/* ===================================================================
   14. 登录页（v0.8.0：45:55 分栏 + 单卡片 3D 翻转）
   -------------------------------------------------------------------
   注：Streamlit 的 markdown / widget 各自成块，HTML 标签无法跨块包裹
   （AGENTS.md §3.1 纪律 3），故左右分栏与翻转都用 **CSS 定位** 实现：
   左侧品牌区 `position: fixed` 独立成块，右侧主区用 margin-left 让位；
   卡片正反两面用 `transform: rotateY()` + `backface-visibility: hidden`。
   =================================================================== */
.login-side {
  position: fixed; top: 0; left: 0; bottom: 0;
  width: 45%; min-width: 360px;      /* v0.8.0：品牌区 45% */
  background: linear-gradient(160deg, #0F172A 0%, #134E4A 60%, #065F46 100%);
  color: #fff; display: flex; flex-direction: column; justify-content: center;
  padding: 48px 44px; overflow: hidden; z-index: 5;
}
.login-side .ls-tag { font-size: 12px; letter-spacing: 2px; color: rgba(255,255,255,.62); text-transform: uppercase; }
.login-side .ls-title { font-size: 30px; font-weight: 600; line-height: 40px; margin: 14px 0 10px; }
.login-side .ls-sub { font-size: 14px; line-height: 24px; color: rgba(255,255,255,.78); max-width: 340px; }
.login-side .ls-graph { margin-top: 32px; opacity: .9; }
.login-side .ls-feats { margin-top: 28px; display: flex; flex-direction: column; gap: 12px; }
.login-side .ls-feat { display: flex; align-items: center; gap: 10px; font-size: 13px; color: rgba(255,255,255,.88); }
.login-side .ls-feat .dot { width: 5px; height: 5px; border-radius: 50%; background: #10B981; }

/* 右侧主区：让出左侧 45%；上下预留 ≥80px 安全边距（v0.8.0）——
   解决「注册表单更长时底部角色说明 / 用户协议被视口遮挡」。 */
.st-key-login_card {
  margin-left: 45% !important; min-width: 360px;
  max-width: 380px !important; margin-right: auto !important;
  padding: 80px 24px !important;      /* 上下安全边距 ≥80px */
  min-height: 100vh;
  display: flex !important; flex-direction: column !important;
  justify-content: center !important; align-items: center !important;
}
.st-key-login_card > div { background: transparent !important; padding: 0 !important; }

/* ---- 3D 翻转卡片（v0.8.0）----
   一张卡、正反两面：正面登录 / 背面注册，切换入口在卡片底部。
   ⚠️ **实现约束**（v0.8.0 实测，两条都踩过）：
   ① Streamlit 的 HTML 标签**不能包裹组件**（AGENTS.md §3.1 纪律 3），
      故正反两面**不是**同一 `<div>` 的子节点——它们是
      `st.container(key=...)` 渲染出的**兄弟节点** → 用 CSS 定位叠放；
   ② `st.markdown` / `st.html` 里的 `<script>` **不会被浏览器执行**
      （DOM 里能看到脚本文本，但 innerHTML 插入的 script 不执行），
      故**不能用 JS 驱动翻转** → 朝向用**容器 key 的类名**驱动
      （`st.container(key="flip_card_front")` → `.st-key-flip_card_front`），
      翻转入口用**原生 st.button** 改 session 后 rerun。 */
.st-key-flip_card_front, .st-key-flip_card_back { perspective: 1200px; width: 100%; }
/* 卡片本体：撑出统一高度（正反两面绝对定位叠放其中）。
   注：`.st-key-flip_card_*` 是 stVerticalBlock，Streamlit 用 flex 布局，
   直接写 height 会被 flex 拉伸规则抵消 → 改用 `min-height` + `flex: none`。 */
.st-key-flip_card_front, .st-key-flip_card_back {
  min-height: 620px !important;             /* 卡片尺寸统一（正面/背面同高，
                                               按**背面**（注册，内容更多）定高） */
  position: relative !important;
  flex: none !important;
}
/* 翻转体：整卡沿 Y 轴旋转，带 0.6s 缓动 */
.st-key-flip_card_front > [data-testid="stLayoutWrapper"],
.st-key-flip_card_back > [data-testid="stLayoutWrapper"] {
  position: absolute !important; inset: 0;
  transform-style: preserve-3d;
  transition: transform .6s cubic-bezier(0.4, 0, 0.2, 1);
}
/* 翻到背面：整卡沿 Y 轴 180° */
.st-key-flip_card_back > [data-testid="stLayoutWrapper"] {
  transform: rotateY(180deg);
}
/* 正反两面**各自在一个 stLayoutWrapper 里**（DOM 实测：
   flip_card 的两个子节点都是 stLayoutWrapper，各自包一个
   stVerticalBlock.st-key-flip_front / _back），
   故把这两个 wrapper 绝对定位叠放（inset:0），再各自转正/反转。 */
.st-key-flip_card_front .st-key-flip_front,
.st-key-flip_card_front .st-key-flip_back,
.st-key-flip_card_back .st-key-flip_front,
.st-key-flip_card_back .st-key-flip_back {
  position: absolute !important; inset: 0;
  backface-visibility: hidden; -webkit-backface-visibility: hidden;
  display: flex !important; flex-direction: column !important;
  background: var(--panel) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-card) !important;
  box-shadow: var(--shadow-2) !important;   /* v0.8.0：柔和投影提升层级感 */
  padding: 40px 36px !important;             /* v0.8.0：上下 40 / 左右 36 */
  overflow-y: auto;
}
/* 背面内容也要背向隐藏（子元素独立成层时父级的 backface 不生效） */
.st-key-flip_card_front .st-key-flip_front *,
.st-key-flip_card_front .st-key-flip_back *,
.st-key-flip_card_back .st-key-flip_front *,
.st-key-flip_card_back .st-key-flip_back * {
  backface-visibility: hidden; -webkit-backface-visibility: hidden;
}
/* ---- 朝向可见性 ----
   正面态：父容器未旋转 → 正面朝前可见，背面**显式隐藏**
   （否则两面文字叠在一起——backface-visibility 只管「转过去」，
     不管「同角度叠放」）；
   背面态：父容器已旋转 180° → 正面变成「背面朝前」被 backface 隐藏，
          背面则需要**自身再转 180°**才能把镜像的文字转正（3D 卡片经典做法）。

   ⚠️ **pointer-events**：隐藏的那一面虽然 `visibility: hidden`，
   但它的 **stLayoutWrapper 仍占满整卡**，会**拦截点击**——
   故隐藏面必须同时禁掉 pointer-events。 */
.st-key-flip_card_front .st-key-flip_back,
.st-key-flip_card_front .st-key-flip_back * {
  visibility: hidden !important; pointer-events: none !important;
}
/* 隐藏面的 **stLayoutWrapper** 也要禁 pointer-events——
   它铺满整卡，不禁会拦截正面面的点击（实测「立即注册」点不动）。 */
.st-key-flip_card_front > [data-testid="stLayoutWrapper"]:has(.st-key-flip_back),
.st-key-flip_card_back > [data-testid="stLayoutWrapper"]:has(.st-key-flip_front) {
  pointer-events: none !important;
}
.st-key-flip_card_back .st-key-flip_back { transform: rotateY(180deg); }
/* 背面态：正面朝后被 backface 隐藏；再显式隐藏一次防止透显 + 拦截点击 */
.st-key-flip_card_back .st-key-flip_front,
.st-key-flip_card_back .st-key-flip_front * {
  visibility: hidden !important; pointer-events: none !important;
}
/* 卡片底部切换入口（推到卡片底部） */
.flip-switch {
  text-align: center; margin-top: auto; padding-top: 18px;
  border-top: 1px solid var(--border); font-size: 13px; color: var(--text2);
}
/* 卡片内纵向块：给「标题区 / 表单 / 底部切换」之间留出呼吸感，
   避免 markdown 块与按钮贴死（实测「角色提示」压在「注册」钮上）。
   注：Streamlit 的 markdown 与 widget 各自成块 → 用块间距而非嵌套容器。 */
.st-key-flip_front > [data-testid="stVerticalBlock"],
.st-key-flip_back > [data-testid="stVerticalBlock"] { gap: 2px !important; }
.st-key-flip_front [data-testid="stMarkdownContainer"] p,
.st-key-flip_back [data-testid="stMarkdownContainer"] p { margin-bottom: 2px !important; }
/* 底部切换按钮：文字链样式（不是实心按钮） */
.st-key-login_card .st-key-to_register button,
.st-key-login_card .st-key-to_login button {
  background: transparent !important; border: none !important;
  box-shadow: none !important; color: var(--green) !important;
  font-size: 13px !important; font-weight: 500 !important;
  min-height: 28px !important; padding: 0 !important;
  text-decoration: underline; text-underline-offset: 3px;
}
.st-key-login_card .st-key-to_register button:hover,
.st-key-login_card .st-key-to_login button:hover { color: #059669 !important; }

/* ---- 翻转后的输入提示（v0.8.0）----
   规格要求「翻转后自动聚焦首个输入框」。
   ⚠️ **实测不可实现**：Streamlit 的 `st.text_input` **没有 autofocus 参数**
   （1.66 的 protobuf `TextInput` 也没有该字段），而唯一能补上的
   `<script>` **不会被浏览器执行**（v0.8.0 实测）。
   → 折中：翻转后给当前朝向的**第一个输入框加一圈呼吸光晕**，
     作为「请在此输入」的视觉引导（聚焦态仍由用户点击获得）。
   实现：给朝向容器加 `.is-front` / `.is-back` 修饰 class。 */
.st-key-flip_card_front .st-key-flip_front [data-testid="stTextInput"] input:first-of-type,
.st-key-flip_card_back .st-key-flip_back [data-testid="stTextInput"] input:first-of-type {
  animation: flip-hint 1.8s ease-in-out 0.35s 2;
}
@keyframes flip-hint {
  0%, 100% { box-shadow: 0 0 0 0 rgba(16,185,129,0); }
  50%      { box-shadow: 0 0 0 3px rgba(16,185,129,.28); }
}
}
.flip-switch .t-link { font-weight: 500; }

/* 登录/注册页内的标题区 */
.login-brand { margin-bottom: 24px; }
.login-brand .lb-text { text-align: left; }
.login-brand .t { font-size: 20px; font-weight: 600; color: var(--text); letter-spacing: 1px; line-height: 28px; }
.login-brand .s { font-size: 13px; color: var(--text2); margin-top: 4px; }
.login-compliance { text-align: center; font-size: 12px; color: var(--text2); margin-top: 14px; line-height: 18px; }
.login-compliance a, .login-compliance .t-link { color: var(--green); text-decoration: underline; text-underline-offset: 2px; }

@media (max-width: 900px) {
  .login-side { display: none !important; }
  .st-key-login_card { margin-left: 0 !important; max-width: 100% !important; padding: 32px 20px !important; }
}
.login-brand { text-align: center; margin-bottom: 24px; }
.login-brand .lb-text { text-align: left; }
.login-brand .t { font-size: 20px; font-weight: 600; color: var(--text); letter-spacing: 1px; line-height: 28px; }
.login-brand .s { font-size: 13px; color: var(--text2); margin-top: 4px; }
.login-compliance { font-size: 12px; color: var(--text2); text-align: center; margin-top: 20px; line-height: 18px; }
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
  margin-left: auto; font-size: 12px; color: var(--text2);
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


def stat_card(
    label: str,
    value,
    unit: str = "",
    hint: str = "",
    icon: str = "",
    tone: str = "",
) -> str:
    """统计概览卡 HTML（左侧图标 + 加粗数字 + 灰色说明）。

    Args:
        label: 指标名。
        value: 指标值。
        unit: 单位（可空）。
        hint: 下方说明（可空）。
        icon: 左侧图标字符（可空）。
        tone: 图标色系（v0.8.0）——`green`/`blue`/`orange`/`red`/`gray`。
            **留空则按卡片顺序自动配色**（`.sc-icon:nth-of-type(n)` 兜底规则）。
            显式传 tone 时**不会**被顺序规则串色。
    """
    u = f'<span class="sc-unit">{esc(unit)}</span>' if unit else ""
    h = f'<div class="sc-hint">{esc(hint)}</div>' if hint else ""
    tone_cls = f" sc-tone-{tone}" if tone else ""
    ico = f'<div class="sc-icon{tone_cls}">{icon}</div>' if icon else ""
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


# 文件扩展名 → 标签色系（v0.8.0 规格 §二 2「不同底色的圆角标签」）
_FTAG_CLASS = {
    ".md": "ftag-md", ".txt": "ftag-txt", ".pdf": "ftag-pdf",
    ".docx": "ftag-docx", ".doc": "ftag-doc", ".html": "ftag-web",
    ".htm": "ftag-web", ".csv": "ftag-txt", ".json": "ftag-txt",
}


def file_tag(ext: str) -> str:
    """文件类型圆角标签（v0.8.0：按扩展名给不同底色）。

    Args:
        ext: 扩展名（带或不带点均可，大小写不敏感）。

    Returns:
        `<span class="ftag ftag-xxx">EXT</span>` HTML。
    """
    e = (ext or "").strip().lower()
    if not e.startswith("."):
        e = "." + e
    label = e[1:].upper()[:4] if len(e) > 1 else "?"
    cls = _FTAG_CLASS.get(e, "ftag-other")
    return f'<span class="ftag {cls}">{esc(label)}</span>'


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
