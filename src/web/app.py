"""Web 主入口：路由与登录态守卫（FR-030~033，v0.5.0，LLD §1.10）。

运行：`streamlit run src/web/app.py`（项目根目录）。
按登录态用 st.navigation 注册页面：未登录仅 login；登录后 chat + sessions，
admin 额外 docs（FR-028 角色导航）。
"""

import sys
from pathlib import Path

# 保证 import src 顶层模块（web / auth / db / config 等）
SRC = Path(__file__).resolve().parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

st.set_page_config(
    page_title="知库 · 企业知识库 Agent",
    page_icon="🤖",
    layout="wide",
)

from web import bootstrap  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.current_user()

if user is None:
    pages = [st.Page("pages/login.py", title="登录", url_path="login", default=True)]
else:
    pages = [
        st.Page("pages/chat.py", title="问答", url_path="chat", default=True),
        st.Page("pages/sessions.py", title="会话列表", url_path="sessions"),
    ]
    if user.get("role") == "admin":
        pages.insert(1, st.Page("pages/docs.py", title="文档管理", url_path="docs"))

st.navigation(pages).run()
