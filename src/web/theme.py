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
        "bg": "#0D0E10",
        "panel": "#16181B",
        "panel2": "#1D2023",
        "float": "#222529",
        "border": "rgba(255,255,255,.07)",
        "border2": "rgba(255,255,255,.12)",
        "text": "#EDEFF1",
        "text2": "#9AA1A8",
        "text3": "#62686E",
        "green": "#00D68F",
        "green_ink": "#052018",
        "green_dim": "rgba(0,214,143,.10)",
        "green_b": "rgba(0,214,143,.30)",
        "green_b2": "rgba(0,214,143,.40)",
        "sel": "rgba(0,214,143,.14)",
        "warn": "#ffb84d",
        "err": "#ff6b6b",
    },
    "light": {
        "bg": "#F5F7FA",
        "panel": "#FFFFFF",
        "panel2": "#F0F2F5",
        "float": "#FFFFFF",
        "border": "rgba(16,24,40,.08)",
        "border2": "rgba(16,24,40,.14)",
        "text": "#1B1E21",
        "text2": "#5B6167",
        "text3": "#8A9199",
        "green": "#00A16F",
        "green_ink": "#FFFFFF",
        "green_dim": "rgba(0,161,111,.08)",
        "green_b": "rgba(0,161,111,.30)",
        "green_b2": "rgba(0,161,111,.40)",
        "sel": "rgba(0,161,111,.10)",
        "warn": "#d48806",
        "err": "#d64545",
    },
}

# v0.6.0：默认改浅色（规格 §一 P0-3「统一采用浅色主题」——登录页与主界面
# 视觉连贯，背景 #f5f7fa + 白色卡片）。深色保留为可切换的备选主题。
DEFAULT_THEME = "light"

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
}


def current_theme() -> str:
    """当前主题名（缺省 dark，与 .streamlit/config.toml 的 base=dark 一致）。"""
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
    """生成调色板 CSS 变量块（LLD §1.10.1）。

    Args:
        theme: 主题名；None 取 current_theme()。

    Returns:
        `<style>:root{--bg:...;...}</style>` 片段，交给 st.markdown 注入。
    """
    name = theme if theme in THEMES else current_theme()
    tokens = THEMES[name]
    decls = ";".join(f"{var}:{tokens[key]}" for var, key in _VAR_MAP.items())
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
        "font": "sans serif",
    }
