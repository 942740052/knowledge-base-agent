"""页面外壳：demo 三栏布局（活动栏 rail | 侧栏 side | 主区 main）。

对应设计文档 `前端UI方案-demo-trae.html` 的骨架：

```
.rail (52px) │ .side (248px) │ .main
```

**为什么不用 Streamlit 原生 sidebar**：原生 sidebar 永远位于最左，
与 demo 的「rail 在最左、side 在其右」顺序相反，且宽度 / 配色要与
demo 逐像素对齐时处处受限。因此 v0.5.2 改为**主区三栏自绘**：
原生 sidebar 用 CSS 隐藏，三栏内容全部在 main 区内按列排布。

**两端独立**：`side_kind` 决定侧栏内容——
- `chat`：问答端（会话列表 + 新建会话 + 用户卡）
- `admin`：管理端（CONSOLE 四项 + admin 用户卡）

两端共用外壳与 rail，但侧栏内容与跳转集合各自独立。
"""

from contextlib import contextmanager

import streamlit as st

from web import bootstrap, rail as rail_mod

# 三栏宽度（对应 demo 的 52px / 248px / 剩余；Streamlit 列宽单位为「相对权重」，
# 基准容器约 1280px 可用宽 → 52:248:980 ≈ 0.9 : 4.3 : 17）
_RAIL_W = 0.9
_SIDE_W = 4.3


@contextmanager
def open_layout(active: str, user: dict, cfg, side_kind: str = "chat"):
    """打开三栏布局，yield 主区列容器。

    Args:
        active: rail 高亮项（chat / admin / sessions）。
        user: 登录用户。
        cfg: 应用配置。
        side_kind: 侧栏类型（chat / admin）。
    """
    hide_native_sidebar()

    rail_col, side_col, main_col = st.columns(
        [_RAIL_W, _SIDE_W, 17], gap="small", vertical_alignment="top"
    )

    with rail_col:
        rail_mod.rail(active, user)
    with side_col:
        if side_kind == "admin":
            bootstrap.admin_sidebar(active, user, cfg, container=side_col)
        else:
            bootstrap.sidebar(active, user, cfg, container=side_col)
    with main_col:
        yield main_col


def hide_native_sidebar() -> None:
    """隐藏 Streamlit 原生 sidebar（v0.5.2 三栏自绘需要）。

    同时把主容器左偏移归零，避免隐藏后仍留出侧栏宽度。
    """
    st.markdown(
        "<style>"
        '[data-testid="stSidebar"], [data-testid="stSidebarCollapsed"] { display: none !important; }'
        '[data-testid="stAppViewContainer"] > .main { margin-left: 0 !important; }'
        "</style>",
        unsafe_allow_html=True,
    )
