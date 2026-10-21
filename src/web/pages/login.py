"""登录 / 注册页（FR-027，v0.6.0 企业级改版，LLD §1.10.2）。

v0.6.0 变更：
- **【安全】移除注册页的角色自选**：新注册用户一律 `employee`，角色分配
  能力收归管理端（FR-028 权限边界）——前端自选角色等于 RBAC 前端失控，
  任何人都能自助注册 admin 直通后台，属严重安全设计缺陷。
- 卡片化布局（420px 宽 / 12px 圆角 / 轻阴影 / 居中）+ 输入校验 +
  提交加载态 + 顶部错误提示条 + 「记住用户名」。
- 统一浅色主题（与主界面同源，登录前后不跳脱）。

用普通 widget + 按钮（非 st.form——form 内 widget 在 AppTest 不可交互，
见经验仓库 StreamlitAppTest 三坑之坑 1）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design  # noqa: E402
from web import theme as web_theme  # noqa: E402

cfg = bootstrap.ensure_app()

# 登录页：隐藏侧栏（未登录态无导航）+ 居中卡片容器
# 注：Streamlit 的 markdown 与 widget 各自渲染成独立块，不能用 HTML 标签
# 把 widget "包进" div（标签被丢弃、内容错位）。卡片用 CSS 作用于
# .block-container 内的纵向块实现（DOM 实测结构：
# .block-container > .stVerticalBlock 是全部内容的唯一容器）。
st.markdown(
    "<style>"
    "[data-testid='stSidebar']{display:none}"
    ".block-container{max-width:420px !important;padding:48px 0 32px !important}"
    ".block-container > .stVerticalBlock {"
    "  background: var(--panel) !important;"
    "  border: 1px solid var(--border) !important;"
    "  border-radius: 12px !important;"
    "  padding: 32px !important;"
    "  box-shadow: 0 8px 32px rgba(16,24,40,.10) !important;"
    "}"
    "</style>",
    unsafe_allow_html=True,
)

from auth import login, register  # noqa: E402

MIN_PWD_LEN = 6  # 密码最小长度（前端校验口径，与后端 bcrypt 无冲突）


def _remember_key() -> str:
    """记住的用户名落盘位置（项目根 .remember_user）。

    用文件而非 cookie：Streamlit 无跨会话的服务端存储，且此处只需记住
    一个用户名，文件方案最简单可靠（不含密码）。
    """
    return str(Path(cfg.data_dir_abs).parent / ".remember_user")


def _load_remembered() -> str:
    p = Path(_remember_key())
    try:
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    except OSError:
        return ""


def _save_remembered(name: str) -> None:
    p = Path(_remember_key())
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(name, encoding="utf-8")
    except OSError:
        pass  # 记住用户名失败不阻断登录


def _clear_remembered() -> None:
    p = Path(_remember_key())
    try:
        if p.exists():
            p.unlink()
    except OSError:
        pass


def _do_login() -> None:
    """登录：前端校验 → bcrypt 校验 → 绑定 session。

    注：无论成功失败都要清掉 `login_submitting`（提交加载态标记）——
    否则按钮会永久停在 disabled 的「登录中...」态。
    """
    name = (st.session_state.get("login_name") or "").strip()
    pwd = st.session_state.get("login_pwd") or ""
    st.session_state["login_error"] = ""
    st.session_state["login_field_err"] = ""
    st.session_state["login_submitting"] = False
    if not name:
        st.session_state["login_field_err"] = "请输入用户名"
        st.rerun()
        return
    if not pwd:
        st.session_state["login_field_err"] = "请输入密码"
        st.rerun()
        return
    user = login(cfg.db_path_abs, name, pwd)
    if user is None:
        st.session_state["login_error"] = "用户名不存在或密码错误"
        st.rerun()  # 重跑让顶部提示条渲染出来
        return
    st.session_state["user"] = user
    if st.session_state.get("login_remember"):
        _save_remembered(name)
    else:
        _clear_remembered()
    # 登录成功：不用 switch_page——此刻 chat 页未注册进 navigation
    # （StreamlitPageNotFoundError，真实浏览器实测），改 st.rerun() 让
    # app.py 按登录态重建页面表（chat 为 default，自动落问答页）。
    st.rerun()


def _do_register() -> None:
    """注册：前端校验 → 新用户一律 employee（角色不开放自选）。

    【安全】role 固定 "employee"：角色分配收归管理端，Web 注册入口不再
    提供角色下拉框，避免自助提权。
    """
    name = (st.session_state.get("reg_name") or "").strip()
    pwd = st.session_state.get("reg_pwd") or ""
    confirm = st.session_state.get("reg_pwd2") or ""
    st.session_state["reg_error"] = ""
    st.session_state["reg_field_err"] = ""
    st.session_state["reg_submitting"] = False
    if not name:
        st.session_state["reg_field_err"] = "请输入用户名"
        st.rerun()
        return
    if len(pwd) < MIN_PWD_LEN:
        st.session_state["reg_field_err"] = f"密码长度不能少于 {MIN_PWD_LEN} 位"
        st.rerun()
        return
    if pwd != confirm:
        st.session_state["reg_field_err"] = "两次输入的密码不一致"
        st.rerun()
        return
    try:
        # 角色固定 employee——不开放前端自选（RBAC 收归管理端）
        user = register(cfg.db_path_abs, name, pwd, role="employee")
    except ValueError as e:
        st.session_state["reg_error"] = str(e)
        st.rerun()
        return
    st.session_state["user"] = user
    st.session_state["reg_error"] = ""
    st.rerun()  # 同 _do_login：rerun 后按登录态注册页面表


# ---- 登录卡片（品牌 → Tabs → 表单 → 按钮 → 合规小字） ----
st.markdown(
    f'<div class="login-brand"><div class="logo-box">{design._PIXEL_PAL}</div>'
    '<div class="lb-text"><div class="t">知库</div>'
    '<div class="s">企业知识库智能问答系统</div></div></div>',
    unsafe_allow_html=True,
)

tab_login, tab_reg = st.tabs(["登录", "注册"])

with tab_login:
    # 顶部错误提示条（规格 §一 P0-2「全局提示」）
    if st.session_state.get("login_error"):
        st.markdown(
            design.alert(st.session_state["login_error"], "error"),
            unsafe_allow_html=True,
        )

    field_err = st.session_state.get("login_field_err", "")
    # 校验失败时给输入框加 .input-error（CSS 里是红框 + 淡红底）
    err_cls = " input-error" if field_err else ""
    st.markdown(
        f'<div class="lg-field{err_cls}">', unsafe_allow_html=True
    )
    st.text_input("用户名", key="login_name", value=_load_remembered())
    st.text_input("密码", type="password", key="login_pwd")
    st.markdown("</div>", unsafe_allow_html=True)
    if field_err:
        st.markdown(
            f'<div class="field-error">{design.esc(field_err)}</div>',
            unsafe_allow_html=True,
        )

    c_remember, c_forgot = st.columns([2, 1])
    with c_remember:
        st.checkbox("记住用户名", key="login_remember")
    with c_forgot:
        st.markdown(
            '<div style="text-align:right">'
            '<span class="btn-link" title="找回密码功能暂未开放（需接入邮件/短信服务）">'
            "忘记密码？</span></div>",
            unsafe_allow_html=True,
        )

    # 提交加载态（规格 §一 P0-2）：点击后本轮显示旋转图标 +「登录中...」
    # + 按钮禁用（防重复提交）→ 下一轮执行真实登录。
    if st.session_state.get("login_submitting"):
        st.markdown(
            '<div class="submit-bar"><span class="spinner"></span>登录中...</div>',
            unsafe_allow_html=True,
        )
        st.button(
            "登 录", key="login_submit", type="primary",
            use_container_width=True, disabled=True,
        )
        _do_login()  # 内部按校验结果清标记 / 登录成功
    else:
        if st.button(
            "登 录", key="login_submit", type="primary", use_container_width=True
        ):
            st.session_state["login_submitting"] = True
            st.rerun()

with tab_reg:
    if st.session_state.get("reg_error"):
        st.markdown(
            design.alert(st.session_state["reg_error"], "error"),
            unsafe_allow_html=True,
        )

    reg_err = st.session_state.get("reg_field_err", "")
    st.markdown(
        f'<div class="lg-field{" input-error" if reg_err else ""}">',
        unsafe_allow_html=True,
    )
    st.text_input("用户名", key="reg_name")
    st.text_input("密码", type="password", key="reg_pwd")
    st.text_input("确认密码", type="password", key="reg_pwd2")
    st.markdown("</div>", unsafe_allow_html=True)
    if reg_err:
        st.markdown(
            f'<div class="field-error">{design.esc(reg_err)}</div>',
            unsafe_allow_html=True,
        )

    # 【安全】角色选择框已移除——新注册用户一律 employee（FR-028）
    st.markdown(
        '<div class="pg-aux" style="margin-top:-4px">注册后默认为普通员工（employee）角色，'
        "管理员权限由管理员在「用户与权限」页面分配。</div>",
        unsafe_allow_html=True,
    )

    if st.session_state.get("reg_submitting"):
        st.markdown(
            '<div class="submit-bar"><span class="spinner"></span>注册中...</div>',
            unsafe_allow_html=True,
        )
        st.button(
            "注 册", key="reg_submit", type="primary",
            use_container_width=True, disabled=True,
        )
        _do_register()
    else:
        if st.button(
            "注 册", key="reg_submit", type="primary", use_container_width=True
        ):
            st.session_state["reg_submitting"] = True
            st.rerun()

    st.markdown(
        '<div class="login-compliance">注册即代表同意《用户协议》和《隐私政策》</div>',
        unsafe_allow_html=True,
    )
