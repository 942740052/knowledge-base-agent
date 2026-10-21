"""登录 / 注册页（FR-027，v0.5.1 视觉还原，LLD §1.10）。

Trae 风格：居中品牌卡（Pixel Pal + 知库）+ chip 式 tabs。
用普通 widget + 按钮（非 st.form——form 内 widget 在 AppTest 不可交互，
见经验仓库 StreamlitAppTest 三坑之坑 1）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap  # noqa: E402

cfg = bootstrap.ensure_app()

# 登录页隐藏侧栏（未登录态无导航）
st.markdown(
    "<style>[data-testid='stSidebar']{display:none} "
    ".block-container{max-width:460px}</style>",
    unsafe_allow_html=True,
)

from auth import login, register  # noqa: E402


def _do_login() -> None:
    name = (st.session_state.get("login_name") or "").strip()
    pwd = st.session_state.get("login_pwd") or ""
    if not name or not pwd:
        st.session_state["login_error"] = "用户名和密码不能为空"
        return
    user = login(cfg.db_path_abs, name, pwd)
    if user is None:
        st.session_state["login_error"] = "用户名不存在或密码错误"
        return
    st.session_state["user"] = user
    st.session_state["login_error"] = ""
    # 登录成功：不用 switch_page——此刻 chat 页未注册进 navigation
    # （StreamlitPageNotFoundError，真实浏览器实测），改 st.rerun() 让
    # app.py 按登录态重建页面表（chat 为 default，自动落问答页）。
    st.rerun()


def _do_register() -> None:
    name = (st.session_state.get("reg_name") or "").strip()
    pwd = st.session_state.get("reg_pwd") or ""
    role = st.session_state.get("reg_role") or "employee"
    try:
        user = register(cfg.db_path_abs, name, pwd, role=role)
    except ValueError as e:
        st.session_state["reg_error"] = str(e)
        return
    st.session_state["user"] = user
    st.session_state["reg_error"] = ""
    st.rerun()  # 同 _do_login：rerun 后按登录态注册页面表


# ---- 品牌卡（Demo .login-brand） ----
st.markdown(
    f'<div class="login-brand">{bootstrap._PIXEL_PAL}'
    f'<div class="t">知库</div>'
    f'<div class="s">ZHIKU · 企业知识库智能问答系统</div></div>',
    unsafe_allow_html=True,
)

tab_login, tab_reg = st.tabs(["登录", "注册"])

with tab_login:
    st.text_input("用户名", key="login_name")
    st.text_input("密码", type="password", key="login_pwd")
    if st.button("登 录", key="login_submit", type="primary"):
        _do_login()
    if st.session_state.get("login_error"):
        st.error(st.session_state["login_error"])

with tab_reg:
    st.text_input("用户名", key="reg_name")
    st.text_input("密码", type="password", key="reg_pwd")
    st.selectbox("角色", ["employee", "admin"], key="reg_role")
    if st.button("注 册", key="reg_submit", type="primary"):
        _do_register()
    if st.session_state.get("reg_error"):
        st.error(st.session_state["reg_error"])
