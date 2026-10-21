"""活动栏（rail）：问答端 ⇄ 管理端切换（v0.5.2，LLD §1.10.1）。

对应设计文档 `前端UI方案-demo-trae.html` 的 `.rail`——52px 宽的固定竖条，
自上而下：Pixel Pal 品牌标 → 问答 → 管理端（仅 admin）→ 会话历史 →
（底部）设置。demo 用 `onclick="switchPage('chat')"` 做端间切换。

实现说明（Streamlit 限制与取舍）：
- Streamlit 无「最左侧竖条」原生容器，demo 的纯 JS `onclick` 不可用；
- `st.page_link` 只能跳「已注册进当前 navigation 表」的页面，未注册必抛
  `StreamlitPageNotFoundError`（经验仓库坑 5）——**页面脚本单跑**（AppTest
  或直跑 `streamlit run src/web/pages/chat.py`）时必然踩到；
- 故 rail 的每个入口用 **`st.page_link` 优先 + 兜底禁用按钮**：
  真实导航走 page_link（保留可访问性与真实跳转），未注册页面时
  退化为禁用按钮（视觉仍完整，测试可跑），不抛未捕获异常。

两端独立：问答端与管理端各自渲染 rail，但跳转集合不同
（问答端不向 employee 暴露管理端入口；管理端提供「回到问答」）。
"""

import streamlit as st

from web import bootstrap

# rail 项：键 → (标签, 目标页面路径, Material 图标)
# 图标取 demo 的等价语义（chat→chat bubble / admin→文档 / sessions→时钟）
ITEMS = {
    "chat": ("问答", bootstrap.PAGE_CHAT, ":material/chat:"),
    "admin": ("管理端", bootstrap.PAGE_ADMIN_DOCS, ":material/dashboard:"),
    "sessions": ("会话历史", bootstrap.PAGE_SESSIONS, ":material/history:"),
}


def rail(active: str, user: dict) -> None:
    """渲染活动栏（Demo `.rail`）。

    Args:
        active: 当前高亮项（chat / admin / sessions）。
        user: 登录用户（决定是否显示「管理端」入口）。
    """
    is_admin = user.get("role") == "admin"

    st.markdown(
        f'<div class="rail-brand">{bootstrap._PIXEL_PAL}</div>',
        unsafe_allow_html=True,
    )

    _link("chat", "rail_chat", active == "chat")
    if is_admin:
        _link("admin", "rail_admin", active == "admin")
    _link("sessions", "rail_sessions", active == "sessions")

    st.markdown('<div class="rail-gap"></div>', unsafe_allow_html=True)

    # 设置：本期为占位（主题切换在顶部条），点击给出行内提示
    if st.button(
        ":material/settings:",
        key="rail_settings",
        help="设置（主题 / 密钥 / 空间）",
        disabled=False,
    ):
        st.caption("设置项：顶部条可切换深 / 浅主题")


def _link(item_key: str, widget_key: str, on: bool) -> None:
    """单个 rail 入口：page_link 优先，未注册页面退化为禁用按钮。

    Args:
        item_key: ITEMS 的键。
        widget_key: widget 唯一 key（仅退化按钮用——st.page_link 无 key 参数）。
        on: 是否为当前高亮项。

    注：Streamlit 1.66 的 `st.page_link` **不接受 key 参数**（签名核对：
    page / label / icon / icon_position / help / disabled / use_container_width /
    width / query_params），因此 page_link 分支不带 key；仅退化分支用 key。
    """
    label, page, icon = ITEMS[item_key]
    try:
        st.page_link(
            page,
            label=label,
            icon=icon,
            disabled=on,
            width="content",
        )
    except Exception:
        # 页面未注册进当前 navigation 表（单页直跑 / AppTest）→
        # 退化为禁用按钮，保持视觉完整且不抛异常（坑 5 的兜底口径）
        st.button(icon, key=widget_key, disabled=True, help=label)
