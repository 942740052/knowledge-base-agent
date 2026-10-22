"""页面外壳（v0.7.0 布局框架，LLD §1.10.3）。

**v0.7.0 结构性变化**（规格 §一 2「全局布局框架重构」）：
- **新增 48px 全局顶部栏**：左侧产品 Logo + 名称，中间全局搜索，
  右侧空间切换 / 通知 / 用户头像菜单；用户信息从侧边栏底部**移到顶部栏**；
- 侧边栏收窄至 **240px**（B 端标准），导航项选中态改「左侧 2px 绿条 +
  浅绿背景」（克制专业，非全宽实心绿底）；
- 内容区**流体布局 + 最大宽度限制**：问答页 900px（阅读视线）、
  管理表格页 1200px，左右边距 24px——大屏下不再空旷。

布局实现说明：顶部栏用 CSS `position: fixed` 自绘（Streamlit 没有页面级
header 组件），主区 `padding-top` 让位；内容区宽度通过给主区加
`.content-chat` / `.content-admin` 类切换——CSS 选择器作用于
`.stMainBlockContainer`，比逐页改 max-width 更稳。
"""

from contextlib import contextmanager

import streamlit as st

from web import bootstrap, nav


@contextmanager
def open_layout(active: str, user: dict, cfg, side_kind: str = "chat"):
    """打开页面布局，yield 主区容器。

    Args:
        active: 当前页键（chat / sessions / admin_*）。
        user: 登录用户。
        cfg: 应用配置。
        side_kind: 侧栏类型（chat / admin）——v0.7.0 两端共用同一套导航，
            仅最近会话列表的显示与否不同（管理端不显示）。
    """
    # ---- 顶部栏（全局，含当前知识库空间名） ----
    space = st.session_state.get("collection_name") or cfg.collection_name
    nav.topbar(user, cfg, space=space)

    # ---- Toast（右上角浮层，规格 §三 1） + 危险操作二次确认 ----
    from web import feedback

    feedback.render_toasts()
    feedback.maybe_dialog()

    # ---- 侧边栏 ----
    # 收起态用 **class** 驱动（CSS 据此把宽度归零、内容区变宽）。
    # ⚠️ v0.8.0 实测：`st.markdown` 里的 `<script>` **不会被浏览器执行**
    # （Streamlit 用 innerHTML 插入，innerHTML 插入的 script 不执行）
    # → 原先写 `data-collapsed` 属性的那段 JS **是死代码**（侧栏从未真正收起）。
    #    现改为**服务端输出 class**（`.st-key-sidebar_collapsed`），
    #    由 design.py 的 CSS 命中。
    if st.session_state.get("sidebar_collapsed"):
        st.markdown(
            "<style>"
            '[data-testid="stSidebar"] { width: 0 !important; min-width: 0 !important; }'
            '[data-testid="stSidebar"] > div { display: none !important; }'
            "</style>",
            unsafe_allow_html=True,
        )
    with st.sidebar:
        if side_kind == "admin":
            bootstrap.admin_sidebar(active, user, cfg)
        else:
            bootstrap.sidebar(active, user, cfg)

    # ---- 主区：内容区最大宽度（问答 900px / 管理 1200px） ----
    # 实现方式：覆写 `:root` 的 `--content-w` 变量。Streamlit 一次只渲染
    # 一个页面，故按页注入变量即可，不必给容器加类名（加类名无法命中
    # `.stMainBlockContainer`——它不是我们的后代）。
    width = nav.CONTENT_W_CHAT if side_kind == "chat" else nav.CONTENT_W
    st.markdown(
        f'<style>:root{{--content-w:{width} !important;}}</style>',
        unsafe_allow_html=True,
    )

    with st.container():
        yield st.container()
