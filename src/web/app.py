"""Web 主入口：路由与登录态守卫（FR-030~033，v0.5.0；v0.5.2 双端拆分）。

运行：`streamlit run src/web/app.py`（项目根目录）。
按登录态用 st.navigation 注册页面：未登录仅 login；登录后 chat + sessions，
admin 额外注册管理端四页（/admin/docs|users|spaces|logs）——**两端独立**：
问答端不暴露管理端入口（rail 的管理按钮仅 admin 可见），管理端不复用
问答端的消息流组件。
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
        # 管理端四页（v0.5.2）：文档管理 / 用户与权限 / 知识库空间 / 运行日志
        # 注：Streamlit 不支持嵌套 url_path（`/` 会抛 StreamlitAPIException，
        # 见 GitHub #8971），故管理端用单段前缀 admin_xxx 区分问答端路由。
        pages.extend(
            [
                st.Page("pages/admin/docs.py", title="文档管理", url_path="admin_docs"),
                st.Page("pages/admin/users.py", title="用户与权限", url_path="admin_users"),
                st.Page("pages/admin/spaces.py", title="知识库空间", url_path="admin_spaces"),
                st.Page("pages/admin/logs.py", title="运行日志", url_path="admin_logs"),
            ]
        )

st.navigation(pages).run()
