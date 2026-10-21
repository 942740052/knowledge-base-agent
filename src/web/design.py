"""企业级设计系统（v0.6.0，LLD §1.10.2）。

统一全产品设计语言：浅色为主 + 深色可切换；8px 统一圆角；三级字体体系；
模块间距 24px / 内容内边距 16px / 列表行高 40px；白色卡片 + 轻微阴影。

**为什么单独建模块**：v0.5.x 的样式散落在 `bootstrap._TRAE_CSS` 一大段里，
配色、圆角、间距各页面各写各的，登录页与主界面割裂、组件形态不统一。
v0.6.0 把「令牌 + 组件类 + 通用片段」收敛到本模块，页面只写业务结构。

**与 theme.py 的关系**：`theme.py` 管「两套调色板 + 主题状态」（切深/浅），
`design.py` 管「组件形态与排版规范」（不随主题变）。两者正交：
`design.component_css()` 引用 `theme.palette_css()` 产出的 CSS 变量。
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
# 排版与尺寸规范（规格 §四 P0-2：三级字体 / 统一间距 / 统一圆角）
# =============================================================================

RADIUS = "8px"          # 统一圆角
RADIUS_LG = "12px"      # 卡片圆角
RADIUS_PILL = "20px"    # 胶囊

FONT_TITLE = "16px"     # 页面标题（加粗）
FONT_SUB = "14px"       # 次级标题（中等）
FONT_BODY = "13px"      # 正文
FONT_AUX = "12px"       # 辅助文字（灰）
FONT_TINY = "11px"      # 标签 / 徽标

GAP_MODULE = "24px"     # 模块间距
PAD_CONTENT = "16px"    # 内容内边距
ROW_H = "40px"          # 列表行高

# 层级色（浅色主题下的语义色，供标签 / 状态点使用）
LEVEL_COLORS = {
    "primary": "#1677ff",   # 蓝：全员可见 / 链接
    "success": "#00A16F",   # 绿：已授权 / 正常
    "warning": "#d48806",   # 橙：待处理 / 受限
    "danger": "#d64545",    # 红：删除 / 失败
    "muted": "#8c8c8c",     # 灰：仅管理员
}

# 文件类型 → (图标字符, 展示名, 主题色)
FILE_TYPES = {
    "md": ("M↓", "Markdown", "#00A16F"),
    "markdown": ("M↓", "Markdown", "#00A16F"),
    "txt": ("T", "纯文本", "#8c8c8c"),
    "pdf": ("P", "PDF", "#d64545"),
    "docx": ("W", "Word", "#1677ff"),
    "doc": ("W", "Word", "#1677ff"),
}


def file_type_meta(ext: str) -> tuple[str, str, str]:
    """按扩展名取 (图标字符, 展示名, 主题色)。未知类型给通用兜底。"""
    e = (ext or "").lower().lstrip(".")
    return FILE_TYPES.get(e, ("?", e.upper() or "未知", "#8c8c8c"))


# =============================================================================
# 组件 CSS（结构样式，颜色一律引用 theme.py 产出的 CSS 变量）
# =============================================================================

COMPONENT_CSS = """
<style>
/* ========== 基础重置与排版体系 ========== */
.stApp { background: var(--bg) !important; color: var(--text) !important; }
.stMainBlockContainer { background: var(--bg) !important; }
.block-container { max-width: 1180px; padding: 20px 24px 100px; }

/* 侧边栏品牌行 */
.brand-row {
  display: flex; align-items: center; gap: 10px;
  padding: 4px 8px 14px; border-bottom: 1px solid var(--border); margin-bottom: 10px;
}
.brand-row .name { font-size: 16px; font-weight: 700; color: var(--text); letter-spacing: 1px; }
.brand-row .sub { font-family: var(--mono); font-size: 10px; color: var(--text3); display: block; margin-top: 2px; }

/* 页面标题 16px 加粗 / 次级标题 14px / 辅助文字 12px 灰 */
.pg-title { font-size: 16px; font-weight: 600; color: var(--text); line-height: 1.5; }
.pg-sub   { font-size: 14px; font-weight: 500; color: var(--text2); line-height: 1.5; }
.pg-aux   { font-size: 12px; color: var(--text3); line-height: 1.6; }
.pg-mono  { font-family: var(--mono); }

/* ========== 卡片（白底 + 轻微阴影 + 统一圆角） ========== */
.card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; padding: 16px; box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.card-tight { padding: 12px 16px; }
/* 卡片头：标题左、说明右（用 margin-left:auto 推右边） */
.card-head {
  display: flex; align-items: center; gap: 10px; margin-bottom: 12px;
  padding-bottom: 10px; border-bottom: 1px solid var(--border);
}
.card-head .pg-sub { margin: 0; }
.card-head .pg-aux { margin-left: auto; text-align: right; }

/* ========== 状态胶囊 ========== */
.pill {
  display: inline-flex; align-items: center; gap: 6px;
  height: 26px; padding: 0 12px; border-radius: 20px;
  font-size: 12px; font-weight: 500; white-space: nowrap;
  background: var(--panel2); color: var(--text2); border: 1px solid var(--border);
}
.pill .dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.pill-green   { color: #00A16F; background: rgba(0,161,111,.08);  border-color: rgba(0,161,111,.24); }
.pill-blue    { color: #1677ff; background: rgba(22,119,255,.08);  border-color: rgba(22,119,255,.24); }
.pill-orange  { color: #d48806; background: rgba(212,136,6,.10);  border-color: rgba(212,136,6,.26); }
.pill-red     { color: #d64545; background: rgba(214,69,69,.08);  border-color: rgba(214,69,69,.24); }
.pill-grey    { color: #8c8c8c; background: rgba(140,140,140,.10); border-color: rgba(140,140,140,.24); }

/* ========== 标签（权限 / 类型） ========== */
.tag {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 2px 9px; border-radius: 6px; font-size: 12px; font-weight: 500;
  white-space: nowrap;
}
.tag-primary { color: #1677ff; background: rgba(22,119,255,.10); }
.tag-success { color: #00A16F; background: rgba(0,161,111,.10); }
.tag-warning { color: #d48806; background: rgba(212,136,6,.12); }
.tag-muted   { color: #6b7280; background: rgba(140,140,140,.12); }
.tag-danger  { color: #d64545; background: rgba(214,69,69,.10); }
.tag .fico { margin-right: 0; }

/* 文件类型图标（带色块） */
.ficon {
  display: inline-flex; align-items: center; justify-content: center;
  width: 24px; height: 24px; border-radius: 6px; margin-right: 10px;
  font-family: var(--mono); font-size: 11px; font-weight: 700; flex-shrink: 0;
}

/* ========== 列表（行高 40px） ========== */
.list { background: var(--panel); border: 1px solid var(--border);
        border-radius: 12px; overflow: hidden; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
.list-head, .list-row {
  display: flex; align-items: center; padding: 0 16px;
}
.list-head {
  height: 38px; font-size: 12px; font-weight: 500; color: var(--text3);
  background: var(--panel2); border-bottom: 1px solid var(--border);
  letter-spacing: .3px;
}
.list-row {
  min-height: 40px; font-size: 13px; color: var(--text);
  border-bottom: 1px solid var(--border); transition: background .12s;
}
.list-row:last-child { border-bottom: none; }
.list-row:hover { background: var(--panel2); }
.list-row .cell-main { flex: 1; min-width: 0; display: flex; align-items: center; }
.list-row .cell-name {
  font-size: 13px; color: var(--text); white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.list-row .cell-aux { font-family: var(--mono); font-size: 12px; color: var(--text3); }
.list-actions { display: flex; gap: 6px; align-items: center; opacity: 0; transition: opacity .15s; }
.list-row:hover .list-actions { opacity: 1; }

/* ========== 按钮 ========== */
/* 注：Streamlit 1.66 的 button 嵌在 span.stTooltipHoverTarget 里，
   不是 .stButton 的直接子元素 → 用后代选择器；
   同时 Streamlit 给 button 写了深色底（rgb(28,30,34)），
   浅色主题下必须显式覆写三态（默认 / hover / primary / disabled）。 */
.stButton button, .stDownloadButton button {
  border-radius: 8px !important; font-size: 13px !important;
  font-weight: 500 !important; transition: all .15s !important;
  box-shadow: none !important; min-height: 38px !important;
  background: var(--panel) !important; color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
}
.stButton button:hover, .stDownloadButton button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--green) !important;
}
.stButton button[kind="primary"] {
  background: var(--green) !important; color: #fff !important;
  border: none !important; font-weight: 600 !important;
}
.stButton button[kind="primary"]:hover { filter: brightness(1.06); background: var(--green) !important; }
.stButton button:disabled, .stButton button[disabled] {
  opacity: .55 !important; color: var(--text3) !important;
  background: var(--panel2) !important; border-color: var(--border) !important;
}
/* 按钮内部文字块继承颜色 */
.stButton button p, .stDownloadButton button p,
.stButton button [data-testid="stMarkdownContainer"],
.stDownloadButton button [data-testid="stMarkdownContainer"],
.stButton button [data-testid="stMarkdownContainer"] p,
.stDownloadButton button [data-testid="stMarkdownContainer"] p {
  color: inherit !important;
}
/* 文字链式按钮（表格行内操作） */
.btn-link {
  font-size: 12px; color: var(--text3); cursor: pointer;
  padding: 4px 8px; border-radius: 6px; border: none; background: transparent;
  transition: all .13s;
}
.btn-link:hover { color: var(--green); background: var(--green-dim); }
.btn-link.danger:hover { color: #d64545; background: rgba(214,69,69,.09); }

/* ========== 表单控件（42px 高 + 焦点绿环 + 错误红框） ========== */
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea {
  background: var(--panel) !important; border: 1px solid var(--border2) !important;
  border-radius: 8px !important; color: var(--text) !important;
  font-size: 13px !important; height: 42px !important; padding: 0 12px !important;
  transition: border-color .15s, box-shadow .15s !important;
}
[data-testid="stTextArea"] textarea { height: auto !important; min-height: 76px !important; }
[data-testid="stTextInput"] input:focus, [data-testid="stTextArea"] textarea:focus {
  border-color: var(--green) !important; box-shadow: 0 0 0 3px var(--green-dim) !important;
}
[data-testid="stTextInput"] label, [data-testid="stTextArea"] label,
[data-testid="stSelectbox"] label, [data-testid="stCheckbox"] label {
  font-size: 13px !important; color: var(--text2) !important; font-weight: 400 !important;
  margin-bottom: 8px !important;
}
/* 错误态（前端校验失败时加 .input-error） */
.input-error input, .input-error textarea {
  border-color: #d64545 !important; background: rgba(214,69,69,.03) !important;
}
.field-error {
  font-size: 12px; color: #d64545; margin-top: 6px; line-height: 1.5;
}
/* 顶部错误提示条 */
.alert-bar {
  display: flex; align-items: flex-start; gap: 8px;
  padding: 10px 12px; border-radius: 8px; font-size: 13px; line-height: 1.6;
  margin-bottom: 16px; border: 1px solid transparent;
}
.alert-error { color: #d64545; background: rgba(214,69,69,.08); border-color: rgba(214,69,69,.24); }
.alert-success { color: #00A16F; background: rgba(0,161,111,.08); border-color: rgba(0,161,111,.24); }
.alert-info { color: #1677ff; background: rgba(22,119,255,.08); border-color: rgba(22,119,255,.24); }
.alert-warn { color: #d48806; background: rgba(212,136,6,.10); border-color: rgba(212,136,6,.26); }

/* ========== Tabs（选中加粗 + 底部绿下划线 + 过渡） ========== */
.stTabs [data-baseweb="tab-list"] { gap: 24px; background: transparent; border-bottom: 1px solid var(--border); }
.stTabs [data-baseweb="tab"] {
  background: transparent; padding: 10px 2px; font-size: 14px; color: var(--text3);
  transition: color .15s;
}
.stTabs [data-baseweb="tab"]:hover { color: var(--text2); }
.stTabs [data-baseweb="tab"][aria-selected="true"] { color: var(--green) !important; font-weight: 600; }
.stTabs [data-baseweb="tab-highlight"], .stTabs [data-baseweb="tab-border"] { display: none; }
/* 选中态底部绿下划线（规格 §二 P1-1）——Streamlit 1.66 的 tab 内部结构随
   版本变，故同时给两套选择器兜底；都没命中时靠「绿字 + 加粗」表达选中。 */
.stTabs button[role="tab"] { position: relative; }
.stTabs button[role="tab"][aria-selected="true"]::after {
  content: ""; position: absolute; left: 0; right: 0; bottom: -1px;
  height: 2px; background: var(--green); border-radius: 2px;
  animation: tabUnderline .18s ease-out;
}
@keyframes tabUnderline {
  from { transform: scaleX(.4); opacity: .4; }
  to { transform: scaleX(1); opacity: 1; }
}

/* ========== 复选框 / 单选 ========== */
/* 注：Streamlit 1.66 改用 React Aria 组件（不再是 baseweb 的
   [data-baseweb="checkbox"]），勾选框的可见方块是
   `label > div`（与隐藏的 input 同级，文本在 [data-testid="stWidgetLabel"] 里）。
   底色跟随 base 主题，浅色主题下未同步 → 渲染成黑方块，故显式覆写。 */
[data-testid="stCheckbox"] label, [data-testid="stRadio"] label { font-size: 13px !important; }
[data-testid="stCheckbox"] label > div:not([data-testid="stWidgetLabel"]),
[data-testid="stRadio"] label > div:not([data-testid="stWidgetLabel"]) {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
}
[data-testid="stCheckbox"] input[type="checkbox"] {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  accent-color: var(--green) !important;
}
[data-testid="stCheckbox"] svg, [data-testid="stRadio"] svg { color: var(--green) !important; }

/* 下拉框（selectbox）：React Aria ComboBox 触发器 */
[data-testid="stSelectbox"] .react-aria-ComboBox > div {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  color: var(--text) !important;
  border-radius: 8px !important;
}
[data-testid="stSelectbox"] .react-aria-ComboBox input {
  color: var(--text) !important;
  background-color: transparent !important;
}
[data-testid="stSelectbox"] .react-aria-ComboBox svg { color: var(--text2) !important; }

/* ========== 侧边栏（规范导航） ========== */
[data-testid="stSidebar"] { background: var(--panel) !important; border-right: 1px solid var(--border); }
[data-testid="stSidebarNav"] { display: none !important; }
[data-testid="stSidebarContent"] { padding: 12px 8px; }
[data-testid="stSidebarContent"] [data-testid="stVerticalBlock"] { gap: 2px; }
/* 主区按钮：下载按钮与普通按钮保持一致（避免默认深色底在浅色主题下突兀） */
[data-testid="stDownloadButton"] > button {
  background: var(--panel) !important; color: var(--text2) !important;
  border: 1px solid var(--border2) !important; border-radius: 8px !important;
  font-size: 13px !important; color: var(--text2) !important;
}
[data-testid="stDownloadButton"] > button:hover {
  color: var(--green) !important; border-color: var(--green) !important;
}
[data-testid="stDownloadButton"] > button * { color: inherit !important; }

/* 侧边栏内的普通按钮（会话列表项 / 退出登录）
   注：Streamlit 1.66 的按钮 DOM 是
   .stElementContainer > .stButton > div > span.stTooltipHoverTarget > button
   ——button 不是 .stButton 的直接子元素，故用后代选择器；
   另 Streamlit 给 button 写了深色背景（rgb(28,30,34)），
   浅色主题下必须显式覆写（含 hover / disabled 三态）。 */
[data-testid="stSidebar"] .stButton button {
  background: transparent !important; color: var(--text2) !important;
  border: 1px solid transparent !important; border-radius: 8px !important;
  font-size: 13px !important; text-align: left !important;
  padding: 8px 12px !important; min-height: 36px !important;
  justify-content: flex-start !important; width: 100% !important;
  box-shadow: none !important;
}
[data-testid="stSidebar"] .stButton button:hover {
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--border) !important;
}
[data-testid="stSidebar"] .stButton button:disabled,
[data-testid="stSidebar"] .stButton button[disabled] {
  background: var(--green-dim) !important; color: var(--green) !important;
  border-color: transparent !important;
  font-weight: 600 !important; opacity: 1 !important;
}
/* 按钮内部 flex 容器与文字块：左对齐 + 继承颜色 */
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
/* 图标小按钮（会话操作：置顶/重命名/删除）——方形、居中、紧凑 */
[data-testid="stSidebar"] .stButton button:has([data-testid="stIconMaterial"]) {
  width: 30px !important; min-width: 30px !important; height: 30px !important;
  padding: 0 !important; border-radius: 6px !important; font-size: 13px !important;
  justify-content: center !important;
}
[data-testid="stSidebar"] .stButton button:has([data-testid="stIconMaterial"]) > div {
  justify-content: center !important; width: auto !important;
}

/* 侧边栏搜索框 */
[data-testid="stSidebar"] [data-testid="stTextInput"] input {
  height: 34px !important; font-size: 12px !important;
  background: var(--panel2) !important; border-radius: 8px !important;
}

/* 导航项：左侧绿竖条 + 文字加粗高亮
   注：st.page_link 在 sidebar 里渲染为
   <a data-testid="stPageLink-NavLink">，外层是 [data-testid="stPageLink"]；
   Streamlit 自带样式给图标 span 写了浅色内联 color（深色主题遗留），
   浅色主题下会与浅底撞色 → 统一用 currentColor 继承。 */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {
  display: flex !important; align-items: center; gap: 10px;
  width: 100% !important; padding: 9px 12px !important;
  border-radius: 8px !important; font-size: 13px !important;
  color: var(--text2) !important; text-decoration: none !important;
  transition: all .15s !important; position: relative;
  background: transparent !important; border: none !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {
  background: var(--panel2) !important; color: var(--text) !important;
}
/* 激活态（disabled = 当前页）：绿底 + 绿字 + 加粗 + 左侧绿竖条 */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][disabled] {
  background: var(--green-dim) !important; color: var(--green) !important;
  font-weight: 600 !important; opacity: 1 !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][disabled]::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px;
  background: var(--green); border-radius: 3px;
}
/* 图标与文字标签的颜色：Streamlit 给图标 span 写了浅色内联 color、
   给文字的 stMarkdownContainer > p 写了 rgba(237,239,241,.4)
   （深色主题遗留），浅色主题下会与浅底撞色甚至隐形。
   统一用「全部后代 inherit 锚点自身颜色」覆盖：
   color:inherit 会取父元素计算值——若父元素仍是硬编码浅色则无效，
   故必须让**每一层**都 inherit，最终落到锚点的 var(--text2)/var(--green)。 */
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] * {
  color: inherit !important;
}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"] {
  font-size: 16px !important;
}
.nav-group-label {
  font-size: 11px; font-weight: 600; color: var(--text3);
  letter-spacing: 1px; padding: 14px 12px 6px;
}
.nav-sep { border: none; border-top: 1px solid var(--border); margin: 8px 4px; }

/* 用户卡（侧边栏底部） */
.user-card {
  display: flex; align-items: center; gap: 10px; padding: 10px 12px;
  border-radius: 8px; background: var(--panel2);
}
.user-card .avatar {
  width: 30px; height: 30px; border-radius: 8px; background: var(--green-dim);
  color: var(--green); display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 600; flex-shrink: 0;
  border: 1px solid var(--green-b);
}
.user-card .meta { line-height: 1.4; min-width: 0; }
.user-card .meta b { font-size: 13px; font-weight: 600; color: var(--text); display: block; }
.user-card .meta span { font-size: 11px; color: var(--text3); }

/* ========== 顶部状态栏 ========== */
.status-bar {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 12px 16px; margin-bottom: 24px;
  background: var(--panel); border: 1px solid var(--border);
  border-radius: 12px; box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.status-bar .spacer { flex: 1; }

/* ========== 对话区（气泡左问右答） ========== */
.chat-area { display: flex; flex-direction: column; gap: 24px; padding-bottom: 8px; }
.msg { display: flex; gap: 12px; }
.msg.user { flex-direction: row-reverse; }
.msg .bubble {
  max-width: 78%; padding: 12px 16px; border-radius: 12px;
  font-size: 13px; line-height: 1.75; word-break: break-word;
}
.msg .bubble.user-bubble {
  background: var(--green); color: #fff; border-bottom-right-radius: 4px;
}
.msg .bubble.ai-bubble {
  background: var(--panel); color: var(--text);
  border: 1px solid var(--border); border-bottom-left-radius: 4px;
  box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.msg .bubble.ai-bubble code {
  background: var(--panel2); padding: 1px 5px; border-radius: 4px; font-size: 12px;
}
.msg .meta-line {
  display: flex; align-items: center; gap: 8px; margin-bottom: 6px;
  font-size: 11px; color: var(--text3); font-family: var(--mono);
}
.msg.user .meta-line { justify-content: flex-end; }
.msg .avatar-sm {
  width: 30px; height: 30px; border-radius: 8px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600;
}
.msg .avatar-sm.u { background: var(--panel2); color: var(--text2); border: 1px solid var(--border); }
.msg .avatar-sm.a { background: var(--green-dim); color: var(--green); border: 1px solid var(--green-b); }

/* 引用来源区 */
.cite-block { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border); }
.cite-block .cite-title {
  font-size: 11px; color: var(--text3); font-family: var(--mono);
  letter-spacing: .5px; margin-bottom: 8px;
}
.cite-card {
  border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px;
  margin-bottom: 6px; background: var(--panel2);
}
.cite-card .cite-src { font-size: 12px; font-weight: 500; color: var(--text); }
.cite-card .cite-loc { font-size: 11px; color: var(--text3); font-family: var(--mono); margin-left: 6px; }
.cite-card .cite-frag { font-size: 12px; color: var(--text2); line-height: 1.7; margin-top: 4px; }
sup.cite { font-size: 10px; color: var(--green); cursor: pointer; padding: 0 2px; }
sup.cite a { color: var(--green); text-decoration: none; }
sup.cite a:hover { background: var(--green-dim); border-radius: 3px; }

/* 空状态 */
.empty-state {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  text-align: center; padding: 56px 24px; gap: 10px;
}
.empty-state .es-title { font-size: 16px; font-weight: 600; color: var(--text); }
.empty-state .es-sub { font-size: 13px; color: var(--text3); }
.suggest-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 18px; max-width: 620px; }
.suggest-item {
  display: flex; align-items: center; gap: 8px; padding: 11px 14px;
  border: 1px solid var(--border); border-radius: 8px; background: var(--panel);
  font-size: 13px; color: var(--text2); cursor: pointer; text-align: left;
  transition: all .15s; box-shadow: 0 1px 2px rgba(16,24,40,.04);
}
.suggest-item:hover { border-color: var(--green); color: var(--text); box-shadow: 0 2px 8px rgba(16,24,40,.08); }
.suggest-item .s-ico { color: var(--green); flex-shrink: 0; }

/* 反馈位（规格 §二 P1-2） */
.msg-feedback {
  display: flex; align-items: center; gap: 4px; margin-top: 6px;
  opacity: 0; transition: opacity .15s;
}
.msg:hover .msg-feedback { opacity: 1; }
.msg-feedback .fb-label { font-size: 11px; color: var(--text3); margin-right: 4px; }
.msg-feedback .btn-link { font-size: 13px; padding: 2px 6px; }
.msg-feedback .fb-up:hover { color: var(--green); }
.msg-feedback .fb-down:hover { color: #d64545; }
.msg-feedback .voted { color: var(--green); background: var(--green-dim); }

/* ========== 输入区 ========== */
/* 注：Streamlit 的 st.chat_input 是**固定宽度**组件（内部 max-width 760px），
   规格要求「宽 80% 居中」→ 用 CSS 覆写它的容器宽度。 */
[data-testid="stChatInput"] {
  max-width: 80% !important;
  margin: 0 auto !important;
  width: 80% !important;
}
[data-testid="stChatInput"] > div {
  border-radius: 12px !important;
  border: 1px solid var(--border2) !important;
  background: var(--panel) !important;
  box-shadow: 0 2px 10px rgba(16,24,40,.07) !important;
  transition: border-color .15s, box-shadow .15s !important;
}
[data-testid="stChatInput"]:focus-within > div {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
}
[data-testid="stChatInput"] textarea {
  font-size: 13px !important; line-height: 1.7 !important;
  color: var(--text) !important; background: transparent !important;
}
/* 发送按钮：品牌绿 */
[data-testid="stChatInput"] button[kind="primary"] {
  background: var(--green) !important; color: #fff !important;
  border: none !important; border-radius: 8px !important;
}
[data-testid="stChatInput"] button[kind="primary"]:hover { filter: brightness(1.06); }
[data-testid="stChatInput"] button[kind="primary"] svg { color: #fff !important; }
.input-dock {
  display: flex; align-items: flex-end; gap: 10px; max-width: 820px;
  margin: 0 auto; padding: 10px 12px; background: var(--panel);
  border: 1px solid var(--border2); border-radius: 12px;
  box-shadow: 0 2px 10px rgba(16,24,40,.07); transition: border-color .15s, box-shadow .15s;
}
.input-dock:focus-within { border-color: var(--green); box-shadow: 0 0 0 3px var(--green-dim); }
.input-dock textarea {
  flex: 1; border: none !important; background: transparent !important;
  box-shadow: none !important; resize: none; font-size: 13px !important;
  line-height: 1.7 !important; color: var(--text) !important; height: 42px !important;
  min-height: 42px !important; padding: 10px 0 !important;
}
.input-hint {
  max-width: 820px; margin: 8px auto 0; font-size: 11px; color: var(--text3);
  text-align: center; font-family: var(--mono);
}

/* ========== 统计概览卡 ========== */
.stat-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.stat-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px; box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.stat-card .sc-label { font-size: 12px; color: var(--text3); margin-bottom: 6px; }
.stat-card .sc-value { font-size: 24px; font-weight: 600; color: var(--text); line-height: 1.2; }
.stat-card .sc-unit { font-size: 12px; color: var(--text3); font-weight: 400; margin-left: 4px; }
.stat-card .sc-hint { font-size: 11px; color: var(--text3); margin-top: 6px; }

/* ========== 悬浮提示（title 属性增强） ========== */
[data-testid="stTooltipHoverTarget"] { cursor: help; }

/* ========== 动效 ========== */
@keyframes fadeUp { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.fade-up { animation: fadeUp .22s ease-out both; }
@keyframes spin { to { transform: rotate(360deg); } }
.spinner {
  display: inline-block; width: 13px; height: 13px; border-radius: 50%;
  border: 2px solid rgba(255,255,255,.35); border-top-color: #fff;
  animation: spin .7s linear infinite; vertical-align: -2px; margin-right: 6px;
}
.spinner.dark { border-color: var(--border2); border-top-color: var(--green); }

/* ========== 表格（管理端） ========== */
.tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.tbl th {
  font-size: 12px; font-weight: 500; color: var(--text3); text-align: left;
  padding: 10px 12px; border-bottom: 1px solid var(--border); white-space: nowrap;
}
.tbl td { padding: 11px 12px; border-bottom: 1px solid var(--border); vertical-align: middle; }
.tbl tbody tr { transition: background .12s; }
.tbl tbody tr:hover { background: var(--panel2); }
.tbl tbody tr:last-child td { border-bottom: none; }
.tbl-wrap { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; box-shadow: 0 1px 3px rgba(16,24,40,.06); }
.matrix th:not(:first-child), .matrix td:not(:first-child) { text-align: center; width: 96px; }
.tick { cursor: pointer; color: var(--text3); opacity: .35; font-size: 14px; }
.tick.on { color: var(--green); opacity: 1; }

/* 用 st.columns 拼的「表格」：表头单元格（与数据列同一套列宽权重） */
.tbl-th {
  font-size: 12px; font-weight: 500; color: var(--text3);
  padding: 8px 12px; border-bottom: 1px solid var(--border);
  letter-spacing: .3px; white-space: nowrap;
}
/* 数据单元格：与 .tbl-th 同样的内边距，保证纵向节奏一致 */
.cell-main, .cell-aux { padding: 6px 0; }
.cell-name { font-size: 13px; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cell-aux { font-family: var(--mono); font-size: 12px; color: var(--text3); }

/* ========== 日志终端 ========== */
.term {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 16px; font-size: 12px; line-height: 2; max-height: calc(100vh - 260px);
  overflow-y: auto; box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.term .ln { display: flex; gap: 12px; align-items: baseline; white-space: nowrap; }
.term .lv { flex-shrink: 0; width: 46px; font-size: 11px; font-weight: 600; }
.term .lv.i { color: #00A16F; }
.term .lv.w { color: #d48806; }
.term .lv.e { color: #d64545; }
.term .time { flex-shrink: 0; color: var(--text3); font-size: 11px; }
.term .md { flex-shrink: 0; width: 150px; color: var(--text3); overflow: hidden; text-overflow: ellipsis; }
.term .ln-msg { color: var(--text2); white-space: pre; overflow: hidden; text-overflow: ellipsis; }

/* ========== 空间卡 ========== */
.space-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 14px; }
.space-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px; cursor: pointer; transition: all .16s; box-shadow: 0 1px 3px rgba(16,24,40,.06);
}
.space-card:hover { border-color: var(--green-b2); box-shadow: 0 4px 12px rgba(16,24,40,.08); }
.space-card.on { border-color: var(--green); box-shadow: 0 0 0 3px var(--green-dim); }
.space-card.ghost { border-style: dashed; color: var(--text3); background: transparent; box-shadow: none; }
.sc-head { display: flex; align-items: center; gap: 9px; margin-bottom: 8px; font-size: 14px; }
.sc-head .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); }
.sc-head .dot.dim { background: var(--text3); }
.sc-meta { font-size: 12px; color: var(--text2); margin-bottom: 12px; }
.sc-foot { font-size: 11px; border-top: 1px solid var(--border); padding-top: 10px; color: var(--text3); }

/* ========== 上传区 ========== */
.upload-zone {
  border: 1.5px dashed var(--border2); border-radius: 12px; padding: 28px 20px;
  display: flex; flex-direction: column; align-items: center; gap: 6px;
  color: var(--text2); cursor: pointer; margin-bottom: 16px; transition: all .18s;
  background: var(--panel);
}
.upload-zone:hover { border-color: var(--green); background: var(--green-dim); color: var(--text); }
.upload-zone .uz-title { font-size: 14px; font-weight: 500; color: var(--text); }
.upload-zone .uz-sub { font-size: 12px; color: var(--text3); font-family: var(--mono); }
[data-testid="stFileUploaderDropzone"] { background: transparent !important; border: none !important; }
[data-testid="stFileUploaderDropzone"] button {
  background: var(--panel2) !important; color: var(--green) !important;
  border: 1px solid var(--green-b) !important; border-radius: 8px !important;
  font-size: 13px !important; min-height: 36px;
}
.upload-row {
  display: flex; align-items: center; gap: 12px; padding: 10px 14px;
  border: 1px solid var(--border); border-radius: 8px; margin-bottom: 8px;
  background: var(--panel);
}
.upload-row .ur-name { flex: 1; font-size: 13px; color: var(--text); }
.progress-track { height: 4px; background: var(--panel2); border-radius: 2px; overflow: hidden; flex: 1; }
.progress-bar { height: 100%; background: var(--green); border-radius: 2px; transition: width .3s; }

/* ========== Pixel Pal（品牌像素机器人） ========== */
.pixel-pal { display: grid; grid-template-columns: repeat(5, 5px); grid-template-rows: repeat(7, 5px); gap: 1px; }
.pixel-pal i { background: var(--green); border-radius: .5px; }
.pixel-pal i.e { background: var(--green); transform: rotate(45deg) scale(.82); }
.pixel-pal i.o { background: transparent; }

/* ========== 登录页 ========== */
/* 注：Streamlit 的 markdown 与 widget 各自渲染成独立块，不能用 HTML 标签
   把 widget "包进" div（标签会被丢弃、内容错位）。卡片样式由 login.py
   针对 .block-container > .stVerticalBlock 注入（DOM 实测唯一内容容器），
   本模块只负责品牌区与合规小字等纯装饰元素。 */
.login-brand { text-align: center; margin-bottom: 20px; }
.login-brand .lb-text { display: inline-block; text-align: left; vertical-align: middle; margin-left: 12px; }
.login-brand .t { font-size: 22px; font-weight: 700; color: var(--text); letter-spacing: 2px; line-height: 1.2; }
.login-brand .s { font-size: 14px; color: var(--text3); margin-top: 6px; }
/* 品牌 Logo 放大 20%（规格 §二 P1-1）——用外层盒子留出放大后的空间，
   避免 transform 溢出卡片左边缘（实测会跑出卡片外）。 */
.login-brand .logo-box {
  display: inline-block; width: 42px; height: 52px;
  display: inline-flex; align-items: center; justify-content: center;
  vertical-align: middle;
}
.login-brand .pixel-pal { transform: scale(1.2); transform-origin: center; }
.login-compliance { font-size: 12px; color: var(--text3); text-align: center; margin-top: 20px; line-height: 1.7; }
.login-compliance a { color: var(--green); text-decoration: none; }
.login-compliance a:hover { text-decoration: underline; }

/* 登录表单容器：校验失败时整体加红框（.input-error） */
.lg-field { border-radius: 8px; transition: box-shadow .15s; }
.lg-field.input-error [data-testid="stTextInput"] input {
  border-color: #d64545 !important;
  background: rgba(214,69,69,.03) !important;
}
/* 提交加载态（旋转图标 + 文字） */
.submit-bar {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  padding: 10px 0; font-size: 13px; color: var(--text2);
}
</style>
"""


def inject_design() -> None:
    """注入设计系统组件 CSS（LLD §1.10.2）。"""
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
    """标签 HTML。kind: primary/success/warning/muted/danger。"""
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


def stat_card(label: str, value, unit: str = "", hint: str = "") -> str:
    """统计概览卡 HTML。"""
    u = f'<span class="sc-unit">{esc(unit)}</span>' if unit else ""
    h = f'<div class="sc-hint">{esc(hint)}</div>' if hint else ""
    return (
        f'<div class="stat-card"><div class="sc-label">{esc(label)}</div>'
        f'<div class="sc-value">{esc(value)}{u}</div>{h}</div>'
    )


def file_permission_tag(employee_visible: bool) -> str:
    """文档权限标签：全员可见 / 仅管理员 / employee 角色。"""
    if employee_visible:
        return tag("employee 角色", "success")
    return tag("仅管理员", "muted")
