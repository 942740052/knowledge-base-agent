"""登录 / 注册页（FR-027，v0.7.0 企业级改版，LLD §1.10.3）。

**v0.7.0 改版**（规格 §二 1）：
- **左右分栏布局**：左侧 40% 品牌价值区（渐变底 + 知识图谱插画 +
  「企业知识智能问答系统」slogan + 三条能力点），右侧 60% 垂直居中放登录卡片
  ——解决旧版"大白屏空洞感"与"像外包系统"的问题；
- **登录卡片 360px 宽 / 32px 内边距**（旧版 420px 偏大）；
- **输入框 focus 态**：主色边框 + 20% 透明度主色外发光（替换旧版粗绿边）；
- 「记住我」与「忘记密码」左右分布；
- **注册页实时密码强度提示** + 确认密码校验提示（提交前就能看到问题）。

**【安全】保留 v0.6.0 的 RBAC 修复**：注册链路一律 `employee`，
前端**不提供**角色选择控件（角色分配收归管理端，见 AGENTS.md 铁律 §1.8）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design  # noqa: E402

cfg = bootstrap.ensure_app()

# 登录页：隐藏侧栏 + 顶部栏（未登录态无导航）
# 注：Streamlit 的 markdown / widget 各自渲染成独立块，HTML 标签无法跨块
# 包裹（标签被丢弃、内容错位）。故左右分栏用 **CSS 定位** 实现：
# 左侧品牌区 `position: fixed` 独立成块，右侧主区用 margin-left 让位。
st.markdown(
    "<style>"
    "[data-testid='stSidebar']{display:none}"
    ".block-container{max-width:none !important;padding:0 !important}"
    ".stMainBlockContainer{padding:0 24px !important;max-width:none !important}"
    "</style>",
    unsafe_allow_html=True,
)

from auth import login, register  # noqa: E402

MIN_PWD_LEN = 6  # 密码最小长度（前端校验口径）


# =============================================================================
# 记住用户名（存本地文件，不含密码）
# =============================================================================

def _remember_path() -> Path:
    return Path(cfg.data_dir_abs).parent / ".remember_user"


def _load_remembered() -> str:
    p = _remember_path()
    try:
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""
    except OSError:
        return ""


def _save_remembered(name: str) -> None:
    p = _remember_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(name, encoding="utf-8")
    except OSError:
        pass  # 记住用户名失败不阻断登录


def _clear_remembered() -> None:
    p = _remember_path()
    try:
        if p.exists():
            p.unlink()
    except OSError:
        pass


# =============================================================================
# 密码强度（注册页实时提示，规格 §二 1）
# =============================================================================

def _pw_strength(pwd: str) -> tuple[int, str, str]:
    """评估密码强度。

    Returns:
        (档位 0~3, 提示文案, 颜色)
    """
    if not pwd:
        return 0, "", "#94A3B8"
    score = 0
    if len(pwd) >= 6:
        score += 1
    if len(pwd) >= 10:
        score += 1
    kinds = sum(
        1
        for ch in pwd
        if ch.islower() or ch.isupper() or ch.isdigit() or not ch.isalnum()
    )
    if kinds >= 2:
        score += 1
    score = min(score, 3)
    if score <= 1:
        return score, "强度：弱", "#EF4444"
    if score == 2:
        return score, "强度：中", "#F59E0B"
    return score, "强度：强", "#10B981"


def _strength_html(pwd: str) -> str:
    """密码强度条 HTML。"""
    if not pwd:
        return ""
    level, text, color = _pw_strength(pwd)
    pct = (level / 3) * 100
    return (
        '<div class="pw-strength"><div class="bar">'
        f'<i style="width:{pct:.0f}%;background:{color}"></i></div>'
        f'<span class="txt" style="color:{color}">{text}</span></div>'
    )


# =============================================================================
# 登录 / 注册动作
# =============================================================================

def _do_login() -> None:
    """登录：前端校验 → bcrypt 校验 → 绑定 session。

    注：无论成功失败都要清掉 `login_submitting`（提交加载态标记），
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


# =============================================================================
# 左侧品牌价值区（40%）
# =============================================================================

_BRAND_GRAPH = """
<svg class="ls-graph" width="320" height="180" viewBox="0 0 320 180" fill="none"
     xmlns="http://www.w3.org/2000/svg">
  <g stroke="rgba(255,255,255,.22)" stroke-width="1">
    <line x1="60"  y1="90"  x2="160" y2="45"/>
    <line x1="60"  y1="90"  x2="160" y2="135"/>
    <line x1="160" y1="45"  x2="262" y2="70"/>
    <line x1="160" y1="45"  x2="262" y2="118"/>
    <line x1="160" y1="135" x2="262" y2="118"/>
  </g>
  <g fill="#10B981">
    <circle cx="60"  cy="90"  r="7"/>
    <circle cx="160" cy="45"  r="5"/>
    <circle cx="160" cy="135" r="5"/>
  </g>
  <g fill="rgba(255,255,255,.55)">
    <circle cx="262" cy="70"  r="4"/>
    <circle cx="262" cy="118" r="4"/>
  </g>
  <g fill="rgba(255,255,255,.30)">
    <circle cx="30"  cy="30"  r="3"/><circle cx="292" y1="30"  r="3"/>
    <circle cx="30"  cy="152" r="3"/><circle cx="292" y2="152" r="3"/>
  </g>
</svg>
"""

st.markdown(
    '<div class="login-side">'
    '<div class="ls-tag">ZHIKU · ENTERPRISE RAG</div>'
    '<div class="ls-title">企业知识智能问答系统</div>'
    '<div class="ls-sub">把散落在文档、表格、公告里的知识，变成每个人都能问的答案。'
    "每一句回答都带引用出处，可溯源、可审计。</div>"
    f"{_BRAND_GRAPH}"
    '<div class="ls-feats">'
    '<div class="ls-feat"><span class="dot"></span>向量检索 + 重排序，命中更准</div>'
    '<div class="ls-feat"><span class="dot"></span>细粒度权限，文档按角色可见</div>'
    '<div class="ls-feat"><span class="dot"></span>回答可溯源，引用逐条可查</div>'
    "</div></div>",
    unsafe_allow_html=True,
)

# =============================================================================
# 右侧登录卡片（60%，垂直居中）
# =============================================================================

with st.container(key="login_card"):
    st.markdown(
        '<div class="login-brand"><div class="lb-text">'
        '<div class="t">欢迎回来</div>'
        '<div class="s">登录以继续访问企业知识库</div></div></div>',
        unsafe_allow_html=True,
    )

    tab_login, tab_reg = st.tabs(["登录", "注册"])

    with tab_login:
        if st.session_state.get("login_error"):
            st.markdown(
                design.alert(st.session_state["login_error"], "error"),
                unsafe_allow_html=True,
            )

        field_err = st.session_state.get("login_field_err", "")
        err_cls = " input-error" if field_err else ""
        st.markdown(f'<div class="lg-field{err_cls}">', unsafe_allow_html=True)
        st.text_input("用户名", key="login_name", value=_load_remembered())
        st.text_input("密码", type="password", key="login_pwd")
        st.markdown("</div>", unsafe_allow_html=True)
        if field_err:
            st.markdown(
                f'<div class="field-error">{design.esc(field_err)}</div>',
                unsafe_allow_html=True,
            )

        # 「记住我」与「忘记密码」左右分布（规格 §二 1）
        # 注：右侧「忘记密码？」用 white-space:nowrap 防止竖排换行。
        c_remember, c_forgot = st.columns([1, 1], vertical_alignment="center")
        with c_remember:
            st.checkbox("记住我", key="login_remember", label_visibility="visible")
        with c_forgot:
            st.markdown(
                '<div style="text-align:right">'
                '<span class="btn-link" style="white-space:nowrap" '
                'title="找回密码功能暂未开放（需接入邮件 / 短信服务）">'
                "忘记密码？</span></div>",
                unsafe_allow_html=True,
            )

        # 提交加载态：点击后本轮显示旋转图标 +「登录中...」+ 按钮禁用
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
        st.markdown(
            _strength_html(st.session_state.get("reg_pwd") or ""),
            unsafe_allow_html=True,
        )
        st.text_input("确认密码", type="password", key="reg_pwd2")
        st.markdown("</div>", unsafe_allow_html=True)
        if reg_err:
            st.markdown(
                f'<div class="field-error">{design.esc(reg_err)}</div>',
                unsafe_allow_html=True,
            )
        else:
            # 确认密码实时校验提示（提交前就能看到问题）
            confirm = st.session_state.get("reg_pwd2") or ""
            pwd = st.session_state.get("reg_pwd") or ""
            if confirm and pwd and confirm != pwd:
                st.markdown(
                    '<div class="field-error">两次输入的密码不一致</div>',
                    unsafe_allow_html=True,
                )

        # 【安全】角色选择框已移除——新注册用户一律 employee（FR-028）
        st.markdown(
            '<div class="pg-aux" style="margin-top:-2px">注册后默认为普通员工（employee）角色，'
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
