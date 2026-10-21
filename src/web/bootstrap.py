"""Web 表示层共享基础设施（FR-030~033，v0.5.1 视觉还原，LLD §1.10）。

职责：配置加载 / 应用初始化 / 登录态 / 页面守卫 / Trae 主题注入（完整设计体系）/
侧栏渲染 / 图缓存 / 流式问答工具 / IDE 块式消息渲染（turn / a-card / 引用卡）。

视觉标准（定稿）：docs/设计-design/前端UI方案-demo-trae.html ——
Intelligent Green 智能绿 + 黑白分层灰阶 + Pixel Pal + 等宽字体点缀。
v0.5.1 起整层按 Demo 完整移植：设计令牌 / 消息流 IDE 块式（非气泡）/
打字机光标 / 引用卡 :target 高亮 / 侧栏 sess 列表 / 顶部 crumb 面包屑。
"""

import html as _html
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

# 保证从任意工作目录 / Streamlit 页面脚本运行都能 import src 顶层模块
# （auth / db / config / agent 等）。bootstrap.py 位于 src/web/，其父的父即 src/。
SRC = Path(__file__).resolve().parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from config import load_config as _config_load_config  # noqa: E402
from db import init_db  # noqa: E402

# Trae 智能绿（前端 UI 方案-demo-trae.html 设计令牌）
TRAE_GREEN = "#00D68F"
_MONO = '"Cascadia Code", "JetBrains Mono", Consolas, "Courier New", monospace'

# 页面路径（st.switch_page 按主脚本相对路径跳转；AppTest 未注册时兜底 stop）
PAGE_LOGIN = "pages/login.py"
PAGE_CHAT = "pages/chat.py"
PAGE_SESSIONS = "pages/sessions.py"
# 管理端四页（v0.5.2：/docs 迁至 /admin/docs，与问答端路由分离）
PAGE_ADMIN_DOCS = "pages/admin/docs.py"
PAGE_ADMIN_USERS = "pages/admin/users.py"
PAGE_ADMIN_SPACES = "pages/admin/spaces.py"
PAGE_ADMIN_LOGS = "pages/admin/logs.py"
# 兼容别名：v0.5.0 的 PAGE_DOCS 指向旧文档管理页
PAGE_DOCS = PAGE_ADMIN_DOCS

# 管理端四项（Demo CONSOLE 侧栏：键 → (标签, 页面路径)）
ADMIN_TABS: dict[str, tuple[str, str]] = {
    "docs": ("文档管理", PAGE_ADMIN_DOCS),
    "users": ("用户与权限", PAGE_ADMIN_USERS),
    "spaces": ("知识库空间", PAGE_ADMIN_SPACES),
    "logs": ("运行日志", PAGE_ADMIN_LOGS),
}

# =============================================================================
# Trae 风格完整 CSS（demo-trae.html 逐段移植 + Streamlit chrome 覆写）
# =============================================================================
_TRAE_CSS = """
<style>
/* ---------- 字体令牌（颜色令牌由 theme.palette_css 按主题注入） ---------- */
:root {
  --mono: "Cascadia Code", "JetBrains Mono", Consolas, "Courier New", monospace;
}

/* ---------- Streamlit chrome 覆写 ---------- */
.stApp { background: var(--bg) !important; color: var(--text); font-size: 13.5px; }
[data-testid="stHeader"] { background: transparent !important; }
/* 隐藏 Streamlit 工具栏（Deploy 按钮会压住 demo 的顶部条） */
[data-testid="stToolbar"] { display: none !important; }
[data-testid="stDecoration"] { display: none; }
.block-container { max-width: 832px; padding: 1.1rem 36px 100px; }
#MainMenu, footer { visibility: hidden; }

/* 侧栏：Demo .side（panel 底 + 右边框） */
[data-testid="stSidebar"] {
  background: var(--panel) !important;
  border-right: 1px solid var(--border);
}
[data-testid="stSidebarNav"] { display: none !important; }
[data-testid="stSidebarContent"] { padding: 10px 8px; }

/* 主区间距收紧（Demo .turn margin 26px 由组件自身控制） */
[data-testid="stVerticalBlock"] { gap: 0.45rem; }

/* 按钮：普通 → Demo .sess 风格；primary → Demo .new-chat 绿 */
.stButton > button {
  background: transparent; color: var(--text2);
  border: 1px solid transparent; border-radius: 7px;
  font-size: 12.5px; font-weight: 500; padding: 7px 12px;
  transition: .15s; width: 100%; text-align: left;
}
.stButton > button:hover { background: var(--panel2); color: var(--text); border-color: var(--border); }
.stButton > button[kind="primary"], .stButton > button.primary {
  background: var(--green) !important; color: var(--green-ink) !important;
  border: none !important; font-weight: 600; text-align: center;
}
.stButton > button[kind="primary"]:hover { filter: brightness(1.08); }
.stButton > button[kind="primary"]:disabled {
  opacity: 1 !important; background: var(--sel) !important;
  color: var(--green) !important; cursor: default;
}
.stButton > button:disabled { opacity: 1 !important; color: var(--green); background: var(--sel); }

/* 文本输入（登录/管理页）：panel2 底 + 绿 focus 光晕 */
[data-testid="stTextInput"] input {
  background: var(--panel2); border: 1px solid var(--border2); border-radius: 8px;
  color: var(--text); font-size: 13px;
}
[data-testid="stTextInput"] input:focus {
  border-color: var(--green) !important; box-shadow: 0 0 0 3px var(--green-dim);
}
[data-testid="stTextInput"] label, [data-testid="stSelectbox"] label,
[data-testid="stFileUploader"] label, [data-testid="stCheckbox"] label {
  font-size: 11px !important; color: var(--text3) !important;
  font-family: var(--mono) !important; letter-spacing: 1px;
}

/* selectbox 下拉 */
[data-baseweb="select"] > div {
  background: var(--panel2) !important; border: 1px solid var(--border2) !important;
  border-radius: 8px !important; color: var(--text) !important; font-size: 13px;
}
[data-baseweb="popover"] { background: var(--float) !important; border: 1px solid var(--border2); }
[data-baseweb="menu"] li { color: var(--text2) !important; font-size: 13px; }

/* 聊天输入：Demo .input-box（panel 底 + 绿 focus 光晕 + 底部居中 760px）
   注：Streamlit 的聊天输入有**两层**容器（外层 .stChatInput > div 与
   内层 form），两层都要覆写底色与边框，否则浅色主题下仍残留深色描边。 */
[data-testid="stChatInput"] {
  background: transparent !important;
  display: flex; justify-content: center;
  padding: 0 36px 20px !important;
}
[data-testid="stChatInput"] > div {
  max-width: 760px; width: 100%;
  background: transparent !important; border: none !important;
}
[data-testid="stChatInput"] form,
[data-testid="stChatInput"] > div > div,
[data-testid="stChatInput"] > div > div > div {
  background: var(--panel) !important;
  border: 1px solid var(--border2) !important;
  border-radius: 11px !important;
  padding: 4px 16px !important;
  transition: .15s; box-shadow: none !important;
}
[data-testid="stChatInput"]:focus-within form {
  border-color: var(--green) !important; box-shadow: 0 0 0 3px var(--green-dim);
}
[data-testid="stChatInput"] textarea {
  background: transparent !important; color: var(--text) !important;
  font-size: 13.5px !important; box-shadow: none !important;
  caret-color: var(--green) !important;
}
[data-testid="stChatInput"] textarea:focus { box-shadow: none !important; }
[data-testid="stChatInput"] textarea::placeholder { color: var(--text3) !important; }
/* 发送按钮：智能绿实心（Demo .send） */
[data-testid="stChatInput"] button {
  background: var(--green) !important; color: var(--green-ink) !important;
  border: none !important;
}
[data-testid="stChatInput"] button:hover { filter: brightness(1.08); }
[data-testid="stChatInput"] button svg { fill: var(--green-ink) !important; }

/* 文件上传：Demo .upload（虚线框 hover 绿） */
[data-testid="stFileUploaderDropzone"] {
  background: transparent !important;
  border: 1.5px dashed var(--border2) !important; border-radius: 11px !important;
}
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--green) !important; background: var(--green-dim) !important; }
[data-testid="stFileUploaderDropzone"] button {
  background: var(--panel2) !important; color: var(--green) !important;
  border: 1px solid var(--green-b) !important; border-radius: 7px !important;
  font-family: var(--mono); font-size: 11px;
}

/* 带边框容器 / expander：panel 面板化 */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--panel); border: 1px solid var(--border) !important;
  border-radius: 10px;
}
[data-testid="stExpander"] {
  background: var(--panel); border: 1px solid var(--border); border-radius: 9px;
  overflow: hidden;
}
[data-testid="stExpanderDetails"] summary { font-size: 12px; color: var(--text2); }
[data-testid="stExpanderDetails"] summary:hover { color: var(--green); }
[data-testid="stExpanderDetails"] { border-top: 1px solid var(--border); }

/* tabs（登录页）：Demo .chip 风格 */
.stTabs [data-baseweb="tab-list"] { gap: 8px; background: transparent; }
.stTabs [data-baseweb="tab"] {
  background: transparent; border-radius: 20px; padding: 5px 16px;
  font-size: 12.5px; color: var(--text3);
}
.stTabs [aria-selected="true"] { background: var(--sel) !important; color: var(--green) !important; }
.stTabs [data-baseweb="tab-highlight"] { background: transparent !important; }
.stTabs [data-baseweb="tab-border"] { display: none; }

/* alert：面板化 + 左侧色条 */
[data-testid="stAlert"] {
  background: var(--panel) !important; border: 1px solid var(--border) !important;
  border-left: 3px solid var(--green) !important; border-radius: 8px !important;
  color: var(--text2) !important; font-size: 13px !important;
}
[data-testid="stAlert"] svg { fill: var(--green); }

/* 滚动条 */
::-webkit-scrollbar { width: 8px; height: 8px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--border2); border-radius: 4px; }
::-webkit-scrollbar-thumb:hover { background: var(--text3); }

/* ---------- Pixel Pal（Demo 像素机器人） ---------- */
.pixel-pal { display: grid; grid-template-columns: repeat(5, 5px); grid-template-rows: repeat(7, 5px); gap: 1px; }
.pixel-pal i { background: var(--green); border-radius: .5px; }
.pixel-pal i.e { background: var(--green); transform: rotate(45deg) scale(.82); }
.pixel-pal i.o { background: transparent; }

/* ---------- 侧栏组件 ---------- */
.brand-row {
  display: flex; align-items: center; gap: 10px;
  padding: 6px 10px 14px; border-bottom: 1px solid var(--border); margin-bottom: 10px;
}
.brand-row .name { font-size: 15px; font-weight: 700; color: var(--text); letter-spacing: 1px; }
.brand-row .sub { font-family: var(--mono); font-size: 9px; color: var(--text3); letter-spacing: 2px; display: block; margin-top: 2px; }
.sb-label {
  font-family: var(--mono); font-size: 10px; letter-spacing: 1.5px;
  color: var(--text3); padding: 6px 12px 6px;
}
.sb-sep { border: none; border-top: 1px solid var(--border); margin: 10px 4px; }
.me-card { display: flex; align-items: center; gap: 9px; padding: 4px 6px; }
.me-card .av {
  width: 27px; height: 27px; border-radius: 7px; background: var(--green-dim); color: var(--green);
  display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 600;
  border: 1px solid var(--green-b); flex-shrink: 0;
}
.me-card .who b { font-size: 12.5px; font-weight: 600; display: block; color: var(--text); }
.me-card .who span { font-family: var(--mono); font-size: 10px; color: var(--text3); }

/* ---------- 顶部条（Demo .top） ---------- */
.topbar {
  display: flex; align-items: center; gap: 14px; padding: 0 0 14px;
  border-bottom: 1px solid var(--border); margin-bottom: 20px;
  flex-wrap: wrap;
}
.crumb { font-family: var(--mono); font-size: 11.5px; color: var(--text3); letter-spacing: .5px; white-space: nowrap; }
.crumb b { color: var(--text2); font-weight: 500; }
.crumb .sep { margin: 0 8px; opacity: .5; }
.space-chip {
  display: inline-flex; align-items: center; gap: 7px; font-family: var(--mono); font-size: 11px;
  color: var(--text2); background: var(--panel); border: 1px solid var(--border);
  padding: 4px 11px; border-radius: 20px;
}
.space-chip .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--green); box-shadow: 0 0 6px var(--green); }
.space-chip.off .dot { background: var(--warn); box-shadow: 0 0 6px var(--warn); }

/* ---------- 消息流（IDE 块式，非气泡） ---------- */
/* min-height 让短会话时输入框贴到页面底部（demo 的 .main 布局：
   消息区可滚动、输入框固定在底部）；长会话时内容自然撑高。 */
.chatwrap {
  display: flex; flex-direction: column; gap: 26px;
  padding-bottom: 8px; min-height: calc(100vh - 360px);
}
.turn-head {
  display: flex; align-items: center; gap: 9px; margin-bottom: 10px;
  font-family: var(--mono); font-size: 10.5px; letter-spacing: 1px;
}
.turn-head .who-u { color: var(--text3); }
.turn-head .who-a { color: var(--green); }
.turn-head .ts { color: var(--text3); opacity: .6; }
.turn-head .pixel-u { width: 6px; height: 6px; border-radius: 50%; background: var(--text3); }
.turn-head .pixel-a { width: 6px; height: 6px; background: var(--green); transform: rotate(45deg); }
.q-line { display: flex; gap: 10px; }
.q-line .p { color: var(--green); font-family: var(--mono); font-weight: 700; }
.q-line .q { font-size: 14.5px; font-weight: 600; line-height: 1.6; color: var(--text); }
.a-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
  padding: 18px 22px 16px; line-height: 1.9; font-size: 13.5px;
}
.a-card .ans { color: var(--text); }
.a-foot {
  display: flex; gap: 14px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border);
  font-family: var(--mono); font-size: 10px; color: var(--text3);
}
.a-foot b { color: var(--text2); font-weight: 500; }
.a-foot .ok { color: var(--green); }
.turn { margin-bottom: 26px; }
.turn:last-child { margin-bottom: 0; }

/* 打字机 / 思考态 */
.typing { display: inline-flex; gap: 4px; padding: 4px 0; }
.typing i { width: 5px; height: 5px; border-radius: 50%; background: var(--green); animation: blink 1.2s infinite; }
.typing i:nth-child(2) { animation-delay: .2s; } .typing i:nth-child(3) { animation-delay: .4s; }
@keyframes blink { 0%,80%,100% { opacity: .25; } 40% { opacity: 1; } }
.cursor {
  display: inline-block; width: 7px; height: 15px; background: var(--green);
  vertical-align: -2px; margin-left: 2px; animation: blink 1s steps(1) infinite;
}

/* ---------- 引用角标 / 引用卡 ---------- */
.cite {
  font-family: var(--mono); font-size: 10px; color: var(--green); cursor: pointer;
  padding: 0 2px; vertical-align: 1px; border-bottom: 1px dotted var(--green);
}
.cite a { color: var(--green); text-decoration: none; }
.cite a:hover { background: var(--green-dim); }
.refs { margin-top: 10px; display: grid; gap: 8px; }
.refcard {
  background: var(--panel); border: 1px solid var(--border); border-radius: 9px;
  padding: 12px 15px; transition: .15s; position: relative;
}
.refcard:hover { border-color: var(--green-b2); background: var(--panel2); }
.refcard:target { border-color: var(--green); box-shadow: 0 0 0 3px var(--green-dim); }
.refcard .src { display: flex; align-items: center; gap: 9px; font-size: 12px; font-weight: 600; margin-bottom: 4px; color: var(--text); }
.refcard .n {
  font-family: var(--mono); font-size: 10px; color: var(--green-ink); background: var(--green);
  width: 16px; height: 16px; border-radius: 4px; display: inline-flex; align-items: center;
  justify-content: center; flex-shrink: 0;
}
.refcard .loc { font-family: var(--mono); font-size: 10px; color: var(--text3); font-weight: 400; margin-left: auto; }
.refcard .frag { font-size: 12px; color: var(--text2); line-height: 1.75; }

/* 输入区状态行（Demo .input-row .meta）
   st.chat_input 被 Streamlit 固定在页面底部（DOM 在主区之外），
   状态行用负 margin 上移，视觉上落在 chat input 下方（demo 顺序：
   输入框 → 状态行 → 提示行）。 */
.input-meta {
  font-family: var(--mono); font-size: 10px; color: var(--text3);
  text-align: center; padding: 2px 0 8px;
}
.input-meta b { color: var(--green); font-weight: 500; }

/* 主题切换按钮（Demo .theme-btn：28×28 圆角方钮）
   注：st.button(icon=":material/light_mode:") 渲染为
   <span role="img" aria-label="light_mode icon">（与 page_link 的
   stIconMaterial 标记不同），故用 [aria-label$=" icon"] 命中。 */
.st-key-theme_toggle button {
  width: 28px !important; min-width: 28px !important; height: 28px !important;
  padding: 0 !important; border-radius: 7px !important;
  background: var(--panel) !important; color: var(--text2) !important;
  border: 1px solid var(--border) !important;
}
.st-key-theme_toggle button:hover {
  color: var(--green) !important; border-color: var(--border2) !important;
}
.st-key-theme_toggle button [role="img"] {
  font-size: 14px !important; line-height: 1 !important;
}

/* ---------- 管理端：表格 / 角标 / 统计条 ---------- */
.mono { font-family: var(--mono); }
.dim { color: var(--text3); }
.fico {
  font-family: var(--mono); font-size: 9px; color: var(--green); background: var(--green-dim);
  border: 1px solid var(--green-b); border-radius: 4px; padding: 1.5px 5px; margin-right: 9px;
}
.tbl-head {
  display: flex; font-family: var(--mono); font-size: 10px; letter-spacing: 1.5px;
  color: var(--text3); padding: 7px 12px; border-bottom: 1px solid var(--border2);
}
.tbl-row {
  display: flex; align-items: center; padding: 11px 12px;
  border-bottom: 1px solid var(--border); transition: .12s; border-radius: 4px;
}
.tbl-row:hover { background: var(--panel2); }
.tbl-row .src-name { font-size: 12.5px; color: var(--text); font-weight: 500; }
.tbl-row .chunks { font-family: var(--mono); font-size: 11px; color: var(--text2); }
.stat-bar {
  display: flex; justify-content: space-between; align-items: center; margin-top: 14px;
  font-size: 11px; color: var(--text3); font-family: var(--mono);
}
.stat-bar b { color: var(--green); font-weight: 500; }
.badge {
  font-family: var(--mono); font-size: 10px; padding: 2.5px 9px; border-radius: 5px;
  background: var(--panel2); color: var(--text2); border: 1px solid var(--border);
}
.badge.g { color: var(--green); background: var(--green-dim); border-color: var(--green-b); }

/* ---------- 登录页 ---------- */
.login-brand {
  text-align: center; padding: 10px 0 22px;
}
.login-brand .t { font-size: 22px; font-weight: 700; color: var(--text); letter-spacing: 2px; margin-top: 14px; }
.login-brand .s { font-family: var(--mono); font-size: 10px; color: var(--text3); letter-spacing: 2px; margin-top: 6px; }

/* ---------- 活动栏 rail（Demo .rail，52px 固定竖条） ---------- */
.rail-strip { display: flex; flex-direction: column; align-items: center; }
.rail-brand { margin-bottom: 12px; }
.rail-gap { flex: 1; min-height: 40px; }
[data-testid="stVerticalBlockBorderWrapper"] .rail-gap { min-height: 40px; }
.rail-strip + div, .rail-brand { margin-bottom: 4px; }

/* rail 按钮：36×36 方形，激活态绿底 + 左侧绿条（Demo .rail-btn.on）
   注 1：Streamlit 的 Material 图标渲染为 <span data-testid="stIconMaterial">，
         不是 .material-icons 类，故用 [data-testid="stIconMaterial"] 命中。
   注 2：st.page_link 渲染为 **<a>**（不是 <button>），结构为
         <a><span data-testid="stIconMaterial">chat</span><span>问答</span></a>，
         文字标签横向排列会撑破 52px 窄列 → 隐藏文字只留图标
         （与 demo 的纯图标竖条一致）。
   注 3：作用域用 .rail-brand 标记类定位（:first-child 会误伤页面内嵌套 columns）。 */
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a {
  display: flex !important; align-items: center; justify-content: center;
  width: 36px !important; height: 36px !important; min-width: 36px !important;
  padding: 0 !important; border-radius: 8px !important;
  color: var(--text3) !important; text-decoration: none !important;
  background: transparent !important; border: 1px solid transparent !important;
  overflow: hidden; transition: .15s;
}
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a:hover {
  background: var(--panel2) !important; color: var(--text) !important;
}
/* 图标颜色：Streamlit 给 page_link 的 icon span 写了内联 color，
   浅色主题下会与浅底撞色 → 强制用 currentColor 继承（CSS 变量控制） */
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a [data-testid="stIconMaterial"] {
  font-size: 18px !important; line-height: 1 !important;
  color: inherit !important;
}
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a [data-testid="stIconMaterial"] span {
  color: inherit !important;
}
/* 隐藏文字标签，只留图标 */
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a > span:last-child {
  display: none !important;
}
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a > span:first-child {
  display: inline-flex !important;
}
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a [data-testid="stIconMaterial"] {
  font-size: 18px !important; line-height: 1 !important;
}
/* 当前页高亮（disabled 的 page_link = 当前项，Demo .rail-btn.on） */
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) a[disabled] {
  background: var(--green-dim) !important; color: var(--green) !important;
  border-color: var(--green-b) !important;
}
/* rail 品牌标（Pixel Pal）居中，不撑开列宽 */
[data-testid="stHorizontalBlock"] > div:has(.rail-brand) .pixel-pal {
  margin: 0 auto;
}

/* ---------- 三栏外壳（Demo .rail | .side | .main） ---------- */
[data-testid="stMainBlockContainer"], [data-testid="stMain"] { padding-top: 0; }
.block-container { max-width: 1400px; padding: 0.9rem 20px 100px; }
/* 侧栏列：panel 底 + 右边框（Demo .side）
   作用域用 .sb-brand 标记类定位，避免 :nth-child 误伤嵌套 columns */
[data-testid="stHorizontalBlock"] > div:has(.sb-brand) {
  background: var(--panel); border-right: 1px solid var(--border);
  border-radius: 0; align-self: stretch;
}
/* 主区列：顶部条不被裁切 */
[data-testid="stHorizontalBlock"] > div:last-child { min-width: 0; }
.topbar { overflow: hidden; }

/* ---------- 管理端：空间卡（Demo .space-card） ---------- */
.space-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; }
.space-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 11px;
  padding: 17px 19px; transition: .16s;
}
.space-card.on { border-color: var(--green); box-shadow: 0 0 0 3px var(--green-dim); }
.space-card.ghost { border-style: dashed; color: var(--text3); background: transparent; }
.sc-head { display: flex; align-items: center; gap: 9px; margin-bottom: 10px; font-size: 13.5px; }
.sc-head .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--green); box-shadow: 0 0 7px var(--green); }
.sc-head .dot.dim { background: var(--text3); box-shadow: none; }
.sc-meta { font-size: 11.5px; color: var(--text2); margin-bottom: 12px; }
.sc-foot { font-size: 10px; border-top: 1px solid var(--border); padding-top: 10px; }

/* ---------- 管理端：可见性矩阵 / 日志终端 ---------- */
.matrix th:not(:first-child), .matrix td:not(:first-child) { text-align: center; width: 90px; }
.tick { cursor: pointer; color: var(--text3); opacity: .35; font-size: 14px; transition: .13s; user-select: none; }
.tick.on { color: var(--green); opacity: 1; text-shadow: 0 0 8px var(--green-dim); }

.lf-chip {
  font-family: var(--mono); font-size: 10px; padding: 3px 12px; border-radius: 20px;
  border: 1px solid var(--border2); color: var(--text3); cursor: pointer;
  transition: .13s; user-select: none; display: inline-block;
}
.lf-chip.on { color: var(--green); border-color: var(--green-b); background: var(--green-dim); }
.lf-chip.warn.on { color: var(--warn); border-color: var(--warn); background: rgba(255,184,77,.08); }
.term {
  background: var(--bg); border: 1px solid var(--border); border-radius: 11px;
  padding: 16px 20px; font-size: 11.5px; line-height: 2.1; overflow-y: auto;
  max-height: calc(100vh - 220px);
}
.term .ln { display: flex; gap: 12px; align-items: baseline; white-space: nowrap; }
.term .lv { flex-shrink: 0; width: 40px; font-size: 10px; }
.term .lv.i { color: var(--green); }
.term .lv.w { color: var(--warn); }
.term .lv.e { color: var(--err); }
.term .md { flex-shrink: 0; width: 130px; color: var(--text3); overflow: hidden; text-overflow: ellipsis; }
.term .ln-msg { color: var(--text2); white-space: pre; overflow: hidden; text-overflow: ellipsis; }
.term .time { flex-shrink: 0; color: var(--text3); font-size: 10px; }

/* 管理端小标题（Demo .sub-ttl） */
.sub-ttl { font-size: 13px; font-weight: 600; margin: 24px 0 12px; display: flex; align-items: baseline; gap: 10px; }
.sub-ttl span { font-family: var(--mono); font-size: 10px; color: var(--text3); font-weight: 400; }
.lf-path { margin-left: auto; font-size: 10px; color: var(--text3); }

/* IDE 风格表格（Demo .tbl） */
.tbl { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.tbl th {
  font-family: var(--mono); font-size: 10px; letter-spacing: 1.5px; color: var(--text3);
  text-align: left; padding: 7px 12px; border-bottom: 1px solid var(--border2); font-weight: 500;
}
.tbl td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
.tbl tbody tr { transition: .12s; }
.tbl tbody tr:hover { background: var(--panel2); }
</style>
"""

# Pixel Pal 像素机器人（Demo 5×7 定稿画）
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


def load_config():
    """Web 配置加载（测试注入点，LLD §1.10）。

    密钥齐 → 在线（deepseek + 硅基流动）；缺任一密钥 → 自动降级离线
    （FR-038 自检可跑，与 CLI 缺密钥引导语义一致）。AppTest 通过 monkeypatch
    覆盖本函数注入「离线 + 临时 db/chroma」cfg，隔离项目真实数据。
    """
    online = _config_load_config(offline=False)
    if online.deepseek_api_key and online.siliconflow_api_key:
        return online
    return _config_load_config(offline=True)


def inject_theme(theme: str | None = None) -> None:
    """注入 Trae 风格 CSS（LLD §1.10 / §1.10.1）。

    v0.5.2 拆两段注入：
    1. 结构 CSS（`_TRAE_CSS`，固定）：布局 / 间距 / 字号 / 组件形态，
       颜色一律引用 CSS 变量；
    2. 调色板 CSS（`theme.palette_css`，随主题）：把设计令牌渲染成
       `:root{--bg:...}` 变量块，深/浅切换即时生效。

    同时同步 Streamlit 原生主题（base 深/浅 + 主色），否则聊天输入框、
    滚动条等原生组件仍保持深色，与浅色主题割裂。
    """
    from web import theme as web_theme

    name = theme if theme is not None else web_theme.current_theme()
    try:
        st.context.theme = web_theme.streamlit_theme(name)
    except Exception:
        # 裸模式 / 旧版本无 st.context.theme → 跳过（只影响原生组件配色）
        pass

    st.markdown(_TRAE_CSS, unsafe_allow_html=True)
    st.markdown(web_theme.palette_css(name), unsafe_allow_html=True)


def ensure_app():
    """幂等初始化：建表 + 配置缓存 + 主题注入；返回 cfg（LLD §1.10）。"""
    if "app_cfg" not in st.session_state:
        st.session_state["app_cfg"] = load_config()
    cfg = st.session_state["app_cfg"]
    init_db(cfg.db_path_abs)
    inject_theme()
    return cfg


def current_user():
    """当前登录用户（None = 未登录）。"""
    return st.session_state.get("user")


def switch_or_stop(page: str) -> None:
    """容错跳页（经验仓库 StreamlitAppTest 三坑之坑 2）：正常跳页，
    AppTest/单页直跑无 navigation 注册表时兜底 stop。"""
    try:
        st.switch_page(page)
    except Exception:
        st.stop()


def require_login():
    """登录守卫：未登录跳登录页，已登录返回 user。"""
    user = current_user()
    if user is None:
        switch_or_stop(PAGE_LOGIN)
    return user


def require_admin(user) -> bool:
    """权限守卫（FR-028）：upload/delete/config 仅 admin。"""
    from auth import has_permission
    return has_permission(user, "upload")


# =============================================================================
# Trae 风格渲染原语（demo-trae.html 对应组件，页面脚本复用）
# =============================================================================

def _esc(text: str) -> str:
    """HTML 转义（用户输入 / LLM 输出嵌入自绘 HTML 前）。"""
    return _html.escape(text or "", quote=False)


def _md_inline(text: str) -> str:
    """轻量行内 markdown → HTML（**粗体** / `代码`），换行转 <br>。"""
    s = _esc(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s.replace("\n", "<br>")


def brand_row() -> str:
    """侧栏品牌行（Pixel Pal + 知库）。

    根节点带 `.sb-brand` 标记类——CSS 用它定位「侧栏列」做面板化处理
    （`:nth-child` 会误伤页面内嵌套的 columns，故用标记类）。
    """
    return (
        f'<div class="brand-row sb-brand">{_PIXEL_PAL}'
        f'<div><span class="name">知库</span>'
        f'<span class="sub">ZHIKU · AGENT</span></div></div>'
    )


def topbar(crumb: str, page: str, cfg=None, extra: str = "") -> None:
    """渲染顶部条（Demo .top）：crumb 面包屑 + 空间胶囊 + 模式胶囊。

    Args:
        crumb: 面包屑中段（如「企业制度库」）。
        page: 面包屑末段（当前页，如「问答」）。
        cfg: 传入则展示空间名与在线/离线模式。
        extra: 追加胶囊 HTML（可选）。
    """
    space_chip = ""
    mode_chip = ""
    if cfg is not None:
        space_chip = (
            f'<span class="space-chip"><span class="dot"></span>{_esc(cfg.collection_name)}</span>'
        )
        if cfg.offline:
            mode_chip = '<span class="space-chip off"><span class="dot"></span>离线自检</span>'
        else:
            mode_chip = '<span class="space-chip"><span class="dot"></span>online · deepseek-chat</span>'
    st.markdown(
        f'<div class="topbar"><span class="crumb">kb<b>/</b>{_esc(crumb)}'
        f'<span class="sep">/</span>{_esc(page)}</span>{space_chip}{mode_chip}{extra}</div>',
        unsafe_allow_html=True,
    )


def sidebar(active: str, user: dict, cfg, container=None) -> None:
    """渲染完整侧栏（Demo .side）：品牌 + 导航 + 会话列表 + 用户卡。

    Args:
        active: 当前页标识（chat / sessions），用于导航高亮。
        user: 登录用户（含 role / username / id）。
        cfg: 应用配置（空间名 / db 路径）。
        container: 渲染目标容器；None 时用原生 st.sidebar（v0.5.0 兼容
            路径，v0.5.2 三栏外壳下传 side 列容器）。
    """
    with (container if container is not None else st.sidebar):
        st.markdown(brand_row(), unsafe_allow_html=True)
        st.markdown('<div class="sb-label">导航 NAV</div>', unsafe_allow_html=True)

        def _nav(label: str, page: str, key: str) -> None:
            if st.button(
                label,
                key=key,
                disabled=(page == active),
                type="primary" if page == active else "secondary",
            ):
                switch_or_stop(page)

        _nav("# 问答", PAGE_CHAT, "nav_chat")
        _nav("# 会话列表", PAGE_SESSIONS, "nav_sessions")
        if user.get("role") == "admin":
            _nav("# 文档管理", PAGE_ADMIN_DOCS, "nav_docs")

        st.markdown('<hr class="sb-sep">', unsafe_allow_html=True)
        if st.button("＋ 新建会话", key="new_chat", type="primary"):
            st.session_state["thread_id"] = str(uuid.uuid4())
            st.session_state["messages"] = []
            if active != "chat":
                switch_or_stop(PAGE_CHAT)
            else:
                st.rerun()

        # 会话列表（FR-033：非 admin 仅见本人；当前会话高亮不可点）
        st.markdown('<div class="sb-label">HISTORY</div>', unsafe_allow_html=True)
        from db import list_sessions  # noqa: E402

        user_id = user["id"] if user.get("role") != "admin" else None
        cur_thread = st.session_state.get("thread_id")
        for s in list_sessions(cfg.db_path_abs, user_id=user_id):
            label = (s["title"] or "（无标题）")[:16]
            is_cur = s["id"] == cur_thread
            # demo 侧栏每项右侧带日期标记（今天 / 昨天 / MM-DD）
            when = _session_date_label(s.get("updated_at", ""))
            if st.button(
                f"# {label}    {when}",
                key=f"sid_{s['id']}",
                disabled=is_cur,
            ):
                _load_session_into_state(cfg, s["id"])
                if active != "chat":
                    switch_or_stop(PAGE_CHAT)
                else:
                    st.rerun()

        # 底部：用户卡 + 退出（贴近侧栏底）
        st.markdown('<hr class="sb-sep">', unsafe_allow_html=True)
        vis = "全库可见" if user.get("role") == "admin" else "按授权文档"
        st.markdown(
            f'<div class="me-card"><div class="av">{_esc(user["username"][:1])}</div>'
            f'<div class="who"><b>{_esc(user["username"])}</b>'
            f'<span>{_esc(user["role"])} · {vis}</span></div></div>',
            unsafe_allow_html=True,
        )
        if st.button("退出登录", key="logout"):
            for k in list(st.session_state.keys()):
                del st.session_state[k]
            st.rerun()


def _session_date_label(updated_at: str) -> str:
    """会话日期标记（demo 侧栏右侧：今天 / 昨天 / MM-DD）。

    Args:
        updated_at: session.updated_at（ISO 字符串，秒精度）。

    Returns:
        今天 / 昨天 / MM-DD / 空串（无法解析时）。
    """
    if not updated_at:
        return ""
    try:
        ts = datetime.fromisoformat(updated_at)
    except ValueError:
        return ""
    today = datetime.now().date()
    delta = (today - ts.date()).days
    if delta == 0:
        return "今天"
    if delta == 1:
        return "昨天"
    return ts.strftime("%m-%d")


def _load_session_into_state(cfg, session_id: str) -> None:
    """续聊：绑定 thread_id + 从审计历史恢复消息（多轮记忆由检查点恢复）。"""
    from db import get_history  # noqa: E402

    st.session_state["thread_id"] = session_id
    msgs = []
    for h in get_history(cfg.db_path_abs, session_id):
        msgs.append({"role": "user", "content": h["question"]})
        msgs.append({"role": "assistant", "content": h["answer"], "citations": h["citations"]})
    st.session_state["messages"] = msgs


# ---- 消息流（IDE 块式） ----

def q_turn(username: str, text: str, ts: str = "") -> str:
    """用户 turn（Demo .turn：turn-head 像素点 + q-line » 前缀）。"""
    return (
        f'<div class="turn"><div class="turn-head"><span class="pixel-u"></span>'
        f'<span class="who-u">{_esc(username).upper()}</span>'
        f'<span class="ts">{_esc(ts)}</span></div>'
        f'<div class="q-line"><span class="p">»</span><span class="q">{_esc(text)}</span></div></div>'
    )


def a_turn(username: str, content_html: str, ts: str = "",
           route: str = "", score=None, n_refs: int = 0, cursor: bool = False) -> str:
    """助手 turn（Demo .turn + .a-card：IDE 块式回答卡，非气泡）。

    Args:
        content_html: 已 citeify 的回答 HTML。
        route: 路由结果（kb/refuse/casual/tools），空则不渲染 a-foot。
        score: 检索最高分（rerank/cosine），None 不渲染。
        n_refs: 引用条数（a-foot 展示）。
        cursor: 流式进行中尾部追加闪烁光标。
    """
    foot = ""
    if route:
        score_html = f"<span>{'rerank' if route == 'kb' else 'score'} <b>{score:.4f}</b></span>" if score else ""
        refs_html = f'<span><span class="ok">●</span> 引用 {n_refs} 条</span>' if route == "kb" else ""
        foot = (
            f'<div class="a-foot"><span>route <b>{_esc(route)}</b></span>{score_html}{refs_html}</div>'
        )
    cur = '<span class="cursor"></span>' if cursor else ""
    return (
        f'<div class="turn"><div class="turn-head"><span class="pixel-a"></span>'
        f'<span class="who-a">{_esc(username)}</span>'
        f'<span class="ts">{_esc(ts)}</span></div>'
        f'<div class="a-card"><span class="ans">{content_html}</span>{cur}{foot}</div></div>'
    )


def typing_turn(username: str = "知库 · ZHIKU") -> str:
    """思考态（Demo .typing 三点闪动）。"""
    return (
        f'<div class="turn"><div class="turn-head"><span class="pixel-a"></span>'
        f'<span class="who-a">{_esc(username)}</span></div>'
        f'<div class="a-card"><span class="typing"><i></i><i></i><i></i></span></div></div>'
    )


def stream_turn(username: str, partial_text: str, ts: str = "") -> str:
    """流式进行态（Demo .a-card + .cursor 闪烁光标）。"""
    return a_turn(
        username, _md_inline(partial_text), ts=ts, cursor=True,
    )


# ---- 图缓存 / 流式问答 ----

def get_graph(cfg, user):
    """图缓存（LLD §1.10）：按 user.id 键缓存，避免每次提问重建 BM25/collection。"""
    key = f"graph_{user['id'] if user else 'anon'}"
    if key not in st.session_state:
        from agent.graph import build_graph
        st.session_state[key] = build_graph(cfg, user)
    return st.session_state[key]


def clear_graph_cache() -> None:
    """文档增删后清 graph 缓存（BM25 语料重建，向量通道实时可见）。"""
    for key in [k for k in st.session_state if k.startswith("graph_")]:
        del st.session_state[key]


def stream_answer(graph, question, thread_id):
    """双通道流式（LLD §1.10）：messages 取流式增量、values 取终态。

    Returns:
        (gen, final)：gen 为文本增量生成器（供手动消费），final 为 dict
        （消费完 gen 后写入终态：route / answer / context 等）。
    """
    final: dict = {}
    invoke_cfg = {"configurable": {"thread_id": thread_id}}

    def gen():
        from langchain_core.messages import AIMessageChunk
        for mode_key, payload in graph.stream(
            {"question": question}, invoke_cfg, stream_mode=["messages", "values"]
        ):
            if mode_key == "messages":
                chunk, _ = payload
                if isinstance(chunk, AIMessageChunk) and chunk.content:
                    yield chunk.content
            else:
                final.clear()
                final.update(payload)

    return gen(), final


def citeify(answer: str) -> str:
    """把 [n] 转为可点击 Trae 绿角标（FR-032 引用跳转，锚点 #ref-n）。"""
    return re.sub(
        r"\[(\d+)\]",
        r'<sup class="cite"><a href="#ref-\1">[\1]</a></sup>',
        answer,
    )


def refcard_html(citation: dict, frag: str = "") -> str:
    """引用卡 HTML（FR-032，Demo .refcard）：编号绿块 + 来源 + 位置 + 片段。

    id=ref-n 锚点供角标跳转；:target 高亮由 CSS 实现。
    """
    src = Path(citation.get("source", "")).name or "未知来源"
    section = citation.get("section") or "（无节标题）"
    n = citation.get("no", 0)
    frag_html = f'<div class="frag">{_esc(frag)}</div>' if frag else ""
    return (
        f'<div class="refcard" id="ref-{n}">'
        f'<div class="src"><span class="n">{n}</span>{_esc(src)}'
        f'<span class="loc"># {_esc(section)}</span></div>'
        f"{frag_html}</div>"
    )


def refs_html(citations: list, context=None) -> str:
    """引用卡组（Demo .refs 网格）。frag 优先取 citation["frag"]，
    否则 context 提供时按 no 取检索片段。"""
    cards = []
    for c in citations:
        frag = (c or {}).get("frag", "") if isinstance(c, dict) else ""
        if not frag and context:
            idx = int(c.get("no", 1)) - 1
            if 0 <= idx < len(context):
                doc = context[idx][0]
                frag = (doc.page_content or "").strip()[:96] + "…"
        cards.append(refcard_html(c, frag=frag))
    return f'<div class="refs">{"".join(cards)}</div>' if cards else ""


# =============================================================================
# 管理端渲染原语（v0.5.2，LLD §1.10.1）——与问答端消息流互不复用
# =============================================================================

def admin_sidebar(active: str, user: dict, cfg, container=None) -> None:
    """管理端侧栏（Demo 管理端 `.side`）。

    结构：品牌行 + CONSOLE 四项（文档管理 / 用户与权限 / 知识库空间 /
    运行日志，当前项高亮禁用）+ 底部 admin 用户卡（圆形头像 + 全库可见）。

    Args:
        active: 当前页键（docs / users / spaces / logs）。
        user: 登录用户（管理端仅 admin 可达）。
        cfg: 应用配置。
        container: 渲染目标容器；None 时用原生 st.sidebar。
    """
    with (container if container is not None else st.sidebar):
        st.markdown(brand_row(), unsafe_allow_html=True)
        st.markdown('<div class="sb-label">CONSOLE</div>', unsafe_allow_html=True)

        for key, (label, page) in ADMIN_TABS.items():
            if st.button(
                label,
                key=f"mtab_{key}",
                disabled=(key == active),
                type="primary" if key == active else "secondary",
            ):
                switch_or_stop(page)

        st.markdown('<hr class="sb-sep">', unsafe_allow_html=True)
        st.markdown(
            f'<div class="me-card"><div class="av" style="border-radius:50%">'
            f'{_esc(user["username"][:1])}</div>'
            f'<div class="who"><b>{_esc(user["username"])}</b>'
            f'<span>{_esc(user["role"])} · 全库可见</span></div></div>',
            unsafe_allow_html=True,
        )


def admin_topbar(crumb: str, cfg, extra: str = "") -> None:
    """管理端顶部条（Demo `console/管理/<页>` 面包屑 + 空间胶囊）。"""
    space_chip = ""
    mode_chip = ""
    if cfg is not None:
        space_chip = (
            f'<span class="space-chip"><span class="dot"></span>'
            f'{_esc(cfg.collection_name)}</span>'
        )
        if cfg.offline:
            mode_chip = '<span class="space-chip off"><span class="dot"></span>离线自检</span>'
        else:
            mode_chip = '<span class="space-chip"><span class="dot"></span>online</span>'
    st.markdown(
        f'<div class="topbar"><span class="crumb">console<b>/</b>管理'
        f'<span class="sep">/</span>{_esc(crumb)}</span>{space_chip}{mode_chip}{extra}</div>',
        unsafe_allow_html=True,
    )


def space_card(
    name: str,
    active: bool,
    docs: int = 0,
    chunks: int = 0,
    is_default: bool = False,
    note: str = "",
) -> str:
    """知识库空间卡 HTML（Demo `.space-card`）。

    Args:
        name: 空间名（collection_name）。
        active: 是否为当前空间（`.on` 高亮）。
        docs: 文档份数。
        chunks: 片段总数。
        is_default: 是否默认空间（徽标）。
        note: 底部说明（默认给落盘目录）。
    """
    badge = '<span class="badge g">默认</span>' if is_default else ""
    dot_cls = "dot" if active else "dot dim"
    foot = note or "chroma persist: data/chroma_db"
    return (
        f'<div class="space-card{" on" if active else ""}">'
        f'<div class="sc-head"><span class="{dot_cls}"></span>'
        f'<b class="mono">{_esc(name)}</b>{badge}</div>'
        f'<div class="sc-meta mono">{docs} 份文档 · {chunks} 块</div>'
        f'<div class="sc-foot mono dim">{_esc(foot)}</div></div>'
    )


def log_lines(path: str, limit: int = 300) -> list[dict]:
    """解析运行日志文件（FR-037）。

    日志格式（utils.logger._FORMAT）：`时间 | 级别 | 模块 | 消息`。

    Args:
        path: 日志文件路径。
        limit: 最多返回的末尾行数。

    Returns:
        `[{"time","level","module","message"}]`；无法解析的行归为
        `{"level":"RAW","message":原行}`；文件不存在返回空列表。
    """
    p = Path(path)
    if not p.exists():
        return []
    try:
        raw = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    out: list[dict] = []
    for line in raw[-limit:] if limit > 0 else raw:
        parts = [x.strip() for x in line.split("|", 3)]
        if len(parts) == 4 and parts[1] in ("INFO", "WARN", "ERROR", "DEBUG", "CRITICAL"):
            out.append(
                {
                    "time": parts[0],
                    "level": parts[1],
                    "module": parts[2],
                    "message": parts[3],
                }
            )
        else:
            out.append({"time": "", "level": "RAW", "module": "", "message": line})
    return out


def user_table_html(
    users: list[dict],
    employee_visible: list[str],
    total_docs: int,
) -> str:
    """用户与权限表 HTML（Demo `.tbl` 首表）。

    Args:
        users: 用户列表（db.list_users 输出）。
        employee_visible: employee 角色可见的 source 列表（doc_visibility）。
        total_docs: 文档总数（用于「可见文档 n / 总数」）。

    角色口径：数据库 CHECK 约束仅允许 admin / employee 两角色
    （LLD §1.10.1）。admin 恒「全库可见」（检索不过滤），
    employee 按 doc_visibility 计数。
    """
    n_emp = len(employee_visible)
    rows = []
    for u in users:
        role = u.get("role", "employee")
        badge = (
            '<span class="badge g">admin</span>'
            if role == "admin"
            else '<span class="badge">employee</span>'
        )
        vis_text = f"全部 · {total_docs}" if role == "admin" else f"{n_emp} / {total_docs}"
        rows.append(
            f'<tr><td class="mono">{_esc(u.get("username", ""))}</td>'
            f"<td>{badge}</td>"
            f'<td class="mono">{_esc(vis_text)}</td>'
            f'<td class="mono dim">{_esc(u.get("created_at", ""))}</td></tr>'
        )
    return "".join(rows)


def visibility_matrix_html(
    sources: list[str],
    employee_visible: list[str],
) -> str:
    """可见性矩阵 HTML（Demo `.tbl matrix`：文档 × 角色）。

    Args:
        sources: 全部文档来源列表。
        employee_visible: employee 角色已授权的 source 列表。

    角色口径：仅 admin / employee 两列（数据库 CHECK 约束，LLD §1.10.1）。
    admin 列恒亮——admin 走「不过滤 = 全可见」约定；
    employee 列按 doc_visibility (source, role) 映射亮起。
    """
    emp = set(employee_visible)
    rows = []
    for src in sources:
        name = Path(src).name or src
        emp_tick = (
            '<span class="tick on">●</span>' if src in emp else '<span class="tick">●</span>'
        )
        rows.append(
            f'<tr><td class="mono">{_esc(name)}</td>'
            f'<td><span class="tick on">●</span></td>'
            f"<td>{emp_tick}</td></tr>"
        )
    return "".join(rows)
