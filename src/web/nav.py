"""统一侧边栏导航（v0.6.0，LLD §1.10.2）。

规格 §四 P0-1「侧边栏导航重构」：
- 导航分组：顶部「问答区」（问答 / 会话列表），底部「管理区」（文档管理 /
  用户与权限 / 知识库空间 / 运行日志），用分割线分隔；
- 选中态：左侧绿色竖条 + 文字加粗高亮；
- 用户信息区固定在侧边栏最底部（头像 + 角色 + 退出登录）；
- 支持折叠（小屏幕收起导航扩大内容区）。

**v0.6.0 的结构性变化**：v0.5.x 是「活动栏（rail）+ 侧边栏」两套导航并存
（这正是规格所说的「导航分组混乱」根因）。v0.6.0 **删除活动栏**，
问答端与管理端**共用本侧边栏**——管理区对 employee 不可见（FR-028），
但导航结构一致，位置稳定，用户不必在两种布局间切换心智。

跳转用 `st.page_link`（真实 URL、可收藏、可前进后退），
页面未注册进 navigation 表时退化为禁用按钮（AppTest / 单页直跑）。
"""

import uuid

import streamlit as st

from web import bootstrap, design

# 导航项：键 → (标签, 目标页面, Material 图标, 分组)
NAV_ITEMS: list[tuple[str, str, str, str, str]] = [
    # (key, label, page, icon, group)
    ("chat", "问答", bootstrap.PAGE_CHAT, ":material/forum:", "问答区"),
    ("sessions", "会话列表", bootstrap.PAGE_SESSIONS, ":material/history:", "问答区"),
    ("admin_docs", "文档管理", bootstrap.PAGE_ADMIN_DOCS, ":material/description:", "管理区"),
    ("admin_users", "用户与权限", bootstrap.PAGE_ADMIN_USERS, ":material/group:", "管理区"),
    ("admin_spaces", "知识库空间", bootstrap.PAGE_ADMIN_SPACES, ":material/storage:", "管理区"),
    ("admin_logs", "运行日志", bootstrap.PAGE_ADMIN_LOGS, ":material/receipt_long:", "管理区"),
]

ADMIN_KEYS = {"admin_docs", "admin_users", "admin_spaces", "admin_logs"}


def _nav_link(key: str, label: str, page: str, icon: str, active: bool) -> None:
    """单个导航项：st.page_link 真实跳转 + .nav-item 外观。

    样式由 design.py 的 `.nav-item` 规则控制（左侧绿竖条 + 加粗高亮）。
    """
    try:
        st.page_link(
            page,
            label=label,
            icon=icon,
            disabled=active,
            width="stretch",
        )
    except Exception:
        # 页面未注册进 navigation 表（AppTest / 单页直跑）→ 退化为禁用按钮
        st.button(label, key=f"nav_{key}", disabled=True, use_container_width=True)


def sidebar(active: str, user: dict, cfg, show_admin: bool = True) -> None:
    """渲染统一侧边栏（问答端 / 管理端共用）。

    Args:
        active: 当前页键（chat / sessions / admin_docs / ...）。
        user: 登录用户（决定管理区是否可见）。
        cfg: 应用配置。
        show_admin: 是否渲染管理区（employee 恒为 False）。
    """
    with st.sidebar:
        # ---- 品牌行 ----
        st.markdown(
            f'<div class="brand-row sb-brand">{design._PIXEL_PAL}'
            '<div><span class="name">知库</span>'
            '<span class="sub">ZHIKU · AGENT</span></div></div>',
            unsafe_allow_html=True,
        )

        is_admin = user.get("role") == "admin" and show_admin
        current_group = ""

        for key, label, page, icon, group in NAV_ITEMS:
            if group == "管理区" and not is_admin:
                continue
            if group != current_group:
                if current_group:
                    st.markdown('<hr class="nav-sep">', unsafe_allow_html=True)
                st.markdown(
                    f'<div class="nav-group-label">{design.esc(group)}</div>',
                    unsafe_allow_html=True,
                )
                current_group = group
            _nav_link(key, label, page, icon, active == key)

        # ---- 会话列表（仅问答端需要，挂在「会话列表」组下） ----
        if active in ("chat", "sessions"):
            _session_list(user, cfg)

        # ---- 底部：用户卡 + 退出 ----
        st.markdown('<hr class="nav-sep">', unsafe_allow_html=True)
        vis = "全库可见" if user.get("role") == "admin" else "按授权文档"
        st.markdown(
            f'<div class="user-card"><div class="avatar">'
            f'{design.esc(user["username"][:1])}</div>'
            f'<div class="meta"><b>{design.esc(user["username"])}</b>'
            f'<span>{design.esc(user["role"])} · {design.esc(vis)}</span></div></div>',
            unsafe_allow_html=True,
        )
        c_theme, c_logout = st.columns([1, 3], vertical_alignment="center")
        with c_theme:
            _theme_toggle()
        with c_logout:
            if st.button("退出登录", key="logout", use_container_width=True):
                for k in list(st.session_state.keys()):
                    del st.session_state[k]
                st.rerun()


def _theme_toggle() -> None:
    """深 / 浅主题切换按钮（全局，规格 §四 P1-1）。

    切换后 rerun：inject_theme 按新调色板重新注入 CSS 变量，整页即时换色
    （结构 CSS 不变，颜色全走变量）。

    注：Streamlit 的 Material 图标要用 `icon=` 参数传——写成 label 虽然也能
    渲染成图标，但拿不到 `stIconMaterial` 标记，CSS 无法精准定位。
    """
    from web import theme as web_theme

    cur = web_theme.current_theme()
    icon = ":material/light_mode:" if cur == "dark" else ":material/dark_mode:"
    if st.button(icon, key="theme_toggle", help="切换深 / 浅主题", width="content"):
        web_theme.toggle_theme()
        st.rerun()


def _session_list(user: dict, cfg) -> None:
    """侧栏会话列表（FR-033）：搜索 + 按时间分组 + 续聊 + 管理操作。

    规格 §二 P0-3：列表顶部搜索框、按今天/昨天/更早分组，
    每条会话 hover 显示重命名 / 删除 / 置顶操作。
    """
    from db import delete_session, is_pinned, list_sessions, rename_session

    st.markdown('<hr class="nav-sep">', unsafe_allow_html=True)
    st.markdown(
        '<div class="nav-group-label">最近会话</div>', unsafe_allow_html=True
    )

    keyword = st.text_input(
        "搜索会话", key="sess_search", placeholder="按标题搜索…"
    ).strip()

    user_id = user["id"] if user.get("role") != "admin" else None
    rows = list_sessions(cfg.db_path_abs, user_id=user_id)

    if keyword:
        rows = [r for r in rows if keyword in (r["title"] or "")]

    if not rows:
        st.markdown(
            '<div class="pg-aux" style="padding:4px 12px 8px">'
            + ("没有匹配的会话" if keyword else "暂无会话记录")
            + "</div>",
            unsafe_allow_html=True,
        )
        return

    groups: dict[str, list] = {}
    for r in rows:
        groups.setdefault(bootstrap.session_group_label(r.get("updated_at", "")), []).append(r)

    cur_thread = st.session_state.get("thread_id")
    for group, items in groups.items():
        st.markdown(
            f'<div class="pg-aux" style="padding:6px 12px 2px">{design.esc(group)}</div>',
            unsafe_allow_html=True,
        )
        for r in items:
            raw_title = r["title"] or "（无标题）"
            pinned = is_pinned(raw_title)
            label = raw_title[:18]
            is_cur = r["id"] == cur_thread
            sid = r["id"]

            col_main, col_ops = st.columns([4, 1.2], vertical_alignment="center")
            with col_main:
                if st.button(
                    label,
                    key=f"sid_{sid}",
                    disabled=is_cur,
                    use_container_width=True,
                    help=raw_title,
                ):
                    bootstrap._load_session_into_state(cfg, sid)
                    bootstrap.switch_or_stop(bootstrap.PAGE_CHAT)
            with col_ops:
                _session_ops(cfg, sid, raw_title, pinned)

    # ---- 重命名弹层（避免在按钮旁直接改标题） ----
    st.markdown('<div class="pg-aux" style="padding:8px 12px 2px">重命名</div>', unsafe_allow_html=True)
    rename_target = st.session_state.get("rename_session_id")
    if rename_target:
        cur = next((r for r in rows if r["id"] == rename_target), None)
        if cur:
            new_title = st.text_input(
                "新标题", key="rename_input",
                value=(cur["title"] or "").replace("📌", "").strip(),
            )
            c1, c2 = st.columns(2)
            with c1:
                if st.button("保存", key="rename_save", use_container_width=True):
                    if rename_session(cfg.db_path_abs, rename_target, new_title):
                        st.session_state["rename_session_id"] = None
                        st.rerun()
            with c2:
                if st.button("取消", key="rename_cancel", use_container_width=True):
                    st.session_state["rename_session_id"] = None
                    st.rerun()


def _session_ops(cfg, session_id: str, title: str, pinned: bool) -> None:
    """单条会话的操作按钮：置顶 / 重命名 / 删除。"""
    from db import delete_session, set_session_pinned

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button(
            "📌" if not pinned else "📍",
            key=f"pin_{session_id}",
            help="取消置顶" if pinned else "置顶",
            use_container_width=True,
        ):
            set_session_pinned(cfg.db_path_abs, session_id, not pinned)
            st.rerun()
    with c2:
        if st.button("✎", key=f"ren_{session_id}", help="重命名", use_container_width=True):
            st.session_state["rename_session_id"] = session_id
            st.rerun()
    with c3:
        if st.button("🗑", key=f"del_{session_id}", help="删除", use_container_width=True):
            delete_session(cfg.db_path_abs, session_id)
            if st.session_state.get("thread_id") == session_id:
                st.session_state["thread_id"] = str(uuid.uuid4())
                st.session_state["messages"] = []
            st.rerun()
