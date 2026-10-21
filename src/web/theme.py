"""双主题调色板与主题状态（v0.5.2，LLD §1.10.1）。

职责：
- 两套设计令牌（深 / 浅），取自设计文档 前端UI方案-demo-trae.html 的
  `[data-theme="dark"]` / `[data-theme="light"]` 两段 CSS 变量；
- 主题状态读写（session 级），供顶部条的主题切换按钮调用；
- 调色板 CSS 生成：把令牌渲染成 `:root{--bg:...}` 变量块。

设计要点（v0.5.2）：
- **结构样式与颜色分离**：bootstrap._TRAE_CSS 只写布局 / 间距 / 字号 /
  组件形态，所有颜色一律引用 CSS 变量；主题切换 = 换一组变量值，
  不需要重载 CSS、不需要重新渲染整页。
- 两端（问答端 / 管理端）共用本模块，保证切换一次两端同步生效
  （session 级状态，rerun 时按新调色板注入）。
"""

import streamlit as st

# =============================================================================
# 设计令牌（demo-trae.html 的 [data-theme] 两段 CSS 变量逐项对齐）
# =============================================================================

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#0F172A",
        "panel": "#1E293B",
        "panel2": "#334155",
        "float": "#1E293B",
        "border": "rgba(148,163,184,.16)",
        "border2": "rgba(148,163,184,.28)",
        "text": "#F1F5F9",
        "text2": "#94A3B8",
        "text3": "#64748B",
        "green": "#10B981",
        "green_ink": "#052E24",
        "green_dim": "rgba(16,185,129,.12)",
        "green_b": "rgba(16,185,129,.32)",
        "green_b2": "rgba(16,185,129,.45)",
        "sel": "rgba(16,185,129,.14)",
        "warn": "#F59E0B",
        "err": "#EF4444",
        "info": "#10B981",
    },
    "light": {
        # 页面底 —— 现代 B 端灰阶（不用纯白，降低长时间使用疲劳）
        "bg": "#F8FAFC",
        # 卡片 / 面板
        "panel": "#FFFFFF",
        # 次级面 / hover 底
        "panel2": "#F1F5F9",
        "float": "#FFFFFF",
        "border": "#E2E8F0",
        "border2": "#CBD5E1",
        # 文字三级：正文 / 次级 / 辅助
        "text": "#1E293B",
        "text2": "#64748B",
        "text3": "#94A3B8",
        # 品牌主色：翡翠绿（v0.7.0 规格 §一 1）
        "green": "#10B981",
        "green_ink": "#FFFFFF",
        "green_dim": "rgba(16,185,129,.08)",
        "green_b": "rgba(16,185,129,.20)",
        "green_b2": "rgba(16,185,129,.32)",
        "sel": "rgba(16,185,129,.10)",
        # 功能色：严格只用于状态提示，不滥用主色
        "warn": "#F59E0B",
        "err": "#EF4444",
        "info": "#10B981",
    },
}

# v0.6.0：默认改浅色（规格 §一 P0-3「统一采用浅色主题」——登录页与主界面
# 视觉连贯）。深色保留为可切换的备选主题（v0.7.0 P3 继续完善暗色适配）。
DEFAULT_THEME = "light"

# v0.7.0 结构令牌（规格 §一 1：圆角 / 阴影 / 字体 / 尺寸）——与主题无关，
# 单独成表，便于 palette_css 统一渲染成 CSS 变量。
# 键是 _VAR_MAP 里用的「令牌键」，值是最终 CSS 字面量。
_STRUCT: dict[str, str] = {
    "radius_card": "8px",      # 卡片 / 弹窗圆角
    "radius_comp": "6px",      # 基础组件（按钮 / 输入框）圆角
    "radius_tag": "4px",       # 标签圆角（拒绝圆润卡通感）
    "shadow_1": "0 1px 3px 0 rgba(0,0,0,.08)",      # 默认卡片轻量阴影
    "shadow_2": "0 4px 12px 0 rgba(0,0,0,.10)",     # 悬浮态上浮一级
    "shadow_3": "0 20px 48px 0 rgba(0,0,0,.18)",    # 模态框加重
    "font": 'Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif',
    "topbar_h": "48px",         # 全局顶部栏高度
    "sidebar_w": "240px",       # 侧边栏宽度（B 端标准）
    # 动效（规格 §四 1：150-200ms + ease-out）——**必须登记**，
    # 否则 design.py 里 var(--dur) / var(--ease) 未定义，
    # 整条 transition 声明失效（过渡动画不生效）。
    "dur": "180ms",
    "ease": "cubic-bezier(0.16, 1, 0.3, 1)",
}

# 变量名 → 令牌键（CSS 侧统一用 --xxx，值由令牌表填充）
_VAR_MAP = {
    "--bg": "bg",
    "--panel": "panel",
    "--panel2": "panel2",
    "--float": "float",
    "--border": "border",
    "--border2": "border2",
    "--text": "text",
    "--text2": "text2",
    "--text3": "text3",
    "--green": "green",
    "--green-ink": "green_ink",
    "--green-dim": "green_dim",
    "--green-b": "green_b",
    "--green-b2": "green_b2",
    "--sel": "sel",
    "--warn": "warn",
    "--err": "err",
    "--info": "info",
    # ---- v0.7.0：结构令牌（不随主题变，但统一在此登记，避免各页各写各的） ----
    "--radius-card": "radius_card",
    "--radius-comp": "radius_comp",
    "--radius-tag": "radius_tag",
    "--shadow-1": "shadow_1",
    "--shadow-2": "shadow_2",
    "--shadow-3": "shadow_3",
    "--font": "font",
    "--topbar-h": "topbar_h",
    "--sidebar-w": "sidebar_w",
    "--dur": "dur",
    "--ease": "ease",
}


def current_theme() -> str:
    """当前主题名（缺省 DEFAULT_THEME = "light"）。"""
    name = st.session_state.get("theme", DEFAULT_THEME)
    return name if name in THEMES else DEFAULT_THEME


def set_theme(name: str) -> None:
    """设置主题（非法值回落 dark）。"""
    st.session_state["theme"] = name if name in THEMES else DEFAULT_THEME


def toggle_theme() -> str:
    """深 ⇄ 浅切换，返回新主题名（供按钮回调用）。"""
    new = "light" if current_theme() == "dark" else "dark"
    set_theme(new)
    return new


def palette_css(theme: str | None = None) -> str:
    """生成调色板 CSS 变量块（LLD §1.10.1 / §1.10.3）。

    Args:
        theme: 主题名；None 取 current_theme()。

    Returns:
        `<style>:root{--bg:...;...}</style>` 片段，交给 st.markdown 注入。
    """
    name = theme if theme in THEMES else current_theme()
    tokens = THEMES[name]
    # 颜色令牌取主题表；结构令牌（圆角/阴影/字体/尺寸）是常量，两边都一样
    decls = ";".join(
        f"{var}:{tokens[key] if key in tokens else _STRUCT[key]}"
        for var, key in _VAR_MAP.items()
    )
    return (
        f"<style>:root{{{decls}}}"
        f'[data-testid="stApp"]{{background:{tokens["bg"]} !important;'
        f'color:{tokens["text"]};}}</style>'
    )


def streamlit_theme(theme: str | None = None) -> dict[str, str]:
    """生成 Streamlit 原生主题配置（配合 `.streamlit/config.toml` 覆盖）。

    Streamlit 的 base theme（dark/light）决定大量组件的原生配色——只换
    CSS 变量的话，聊天输入框、滚动条等原生组件仍是深色。故浅色主题下
    同步把 base 切到 light，并把 primary / 背景 / 文字色一并对齐令牌。

    Args:
        theme: 主题名；None 取 current_theme()。

    Returns:
        可直接传给 `st.context.theme` 的配置 dict。
    """
    name = theme if theme in THEMES else current_theme()
    t = THEMES[name]
    return {
        "base": "light" if name == "light" else "dark",
        "primaryColor": t["green"],
        "backgroundColor": t["bg"],
        "secondaryBackgroundColor": t["panel"],
        "textColor": t["text"],
        "font": 'Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif',
    }
