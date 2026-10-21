"""页面外壳（v0.6.0，LLD §1.10.2）。

**v0.6.0 结构性变化**：v0.5.x 是「活动栏（rail 52px）+ 侧边栏（248px）+ 主区」
三栏自绘，两套导航并存。规格 §四 P0-1 要求「导航分组清晰、选中态明确」，
故 v0.6.0 **删除活动栏**，回到 **原生 sidebar + 主区** 两栏结构：
- 导航统一在 `nav.py` 的侧边栏里（问答区 / 管理区分组 + 选中绿竖条）；
- 原生 sidebar 可直接折叠（小屏收起导航扩大内容区——规格 §四 P0-1 末条）；
- 布局稳定、心智统一，问答端与管理端切换时导航位置不动。

保留 `open_layout` 签名，页面脚本改动最小。
"""

from contextlib import contextmanager

import streamlit as st

from web import bootstrap


@contextmanager
def open_layout(active: str, user: dict, cfg, side_kind: str = "chat"):
    """打开页面布局，yield 主区容器。

    Args:
        active: 当前页键（chat / sessions / admin_*）。
        user: 登录用户。
        cfg: 应用配置。
        side_kind: 侧栏类型（chat / admin）——v0.6.0 两端共用同一套导航，
            仅会话列表的显示与否不同（管理端不显示最近会话）。
    """
    with st.sidebar:
        if side_kind == "admin":
            bootstrap.admin_sidebar(active, user, cfg)
        else:
            bootstrap.sidebar(active, user, cfg)

    with st.container():
        yield st.container()
