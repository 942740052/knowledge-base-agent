"""管理端 · 运行日志（FR-037 日志管理，v0.7.0 管理端改版）。

**v0.7.0 改版要点**（规格 §二 5）：
- **级别筛选改标签页样式**——用原生 `st.tabs(["ALL","INFO","WARN","ERROR"])`，
  设计系统已给 `.stTabs` 加了「选中态底部绿条」（规格 §二 5），原生组件
  状态可靠（不需要自己维护 session 标记）；
- **日志等宽字体 + 三列对齐**：「时间 | 级别标签 | 内容」三列，级别改成
  **彩色小标签**（`design.tag`），内容区用 `.term`（`ui-monospace`）；
- **关键词搜索**：输入框过滤日志行，**命中片段用 `<mark>` 高亮**
  （`.term mark` 样式已备好）；
- **分页**：每页 50 行 + 「上一页 / 下一页」按钮 + 页码显示；
- **保留级别统计概览卡**（用 `design.stat_card(..., icon=...)`）。

日志源：`logs/run.log`（`utils.logger` 统一格式，UTF-8）。解析交给
`bootstrap.log_lines`（不重复实现）；页面只负责过滤 + 高亮 + 分页 + 渲染。
"""

import re
import sys
from pathlib import Path

# src/web/pages/admin/logs.py → 上溯四层即 src/
SRC = Path(__file__).resolve().parent.parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

if not bootstrap.require_admin(user):
    st.error("权限不足：管理端仅 admin 可访问（FR-028）")
    st.stop()

# 级别过滤项：标签页文案即级别名（Lead 按 tab 文本查找）
_LEVELS = ["ALL", "INFO", "WARN", "ERROR"]

# 每页行数
PAGE_SIZE = 50

# 级别 → 标签配色（设计系统 .tag-* 类：浅底深字）
_LEVEL_TAG = {
    "INFO": "info",
    "DEBUG": "info",
    "WARN": "warning",
    "WARNING": "warning",
    "ERROR": "danger",
    "CRITICAL": "danger",
}

# 页面级局部样式（颜色一律引用 theme.py 的 CSS 变量，AGENTS.md 铁律 §1.10）
_PAGE_CSS = f"""
<style>
/* ---- 终端区：等宽字体 + 三列对齐（时间 | 级别 | 内容） ---- */
.log-term {{
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 12px 16px;
  box-shadow: var(--shadow-1);
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  font-size: 12px; line-height: 20px;
  max-height: 520px; overflow-y: auto;
}}
.log-term .ln {{
  display: flex; gap: 12px; align-items: baseline;
  padding: 1px 0;
}}
.log-term .ln:hover {{ background: var(--panel2); }}
.log-term .time {{
  flex-shrink: 0; width: 132px; color: var(--text3); font-size: 11px;
  white-space: nowrap;
}}
.log-term .lvcell {{
  flex-shrink: 0; width: 78px; display: flex; justify-content: flex-start;
}}
.log-term .ln-msg {{
  flex: 1; min-width: 0; color: var(--text2);
  white-space: pre-wrap; word-break: break-all;
}}
.log-term mark {{
  background: rgba(245,158,11,.30); color: var(--text);
  border-radius: 2px; padding: 0 2px;
}}
/* ---- 搜索框 ---- */
[class*="st-key-logsearch_"] input {{
  height: 36px !important; font-size: 13px !important;
  background: var(--panel) !important;
  border: 1px solid var(--border2) !important;
  border-radius: var(--radius-comp) !important;
}}
/* ---- 分页条 ---- */
.pager {{
  display: flex; align-items: center; gap: 12px;
  margin-top: 12px; padding-top: 12px;
  border-top: 1px solid var(--border);
}}
.pager .pg-info {{ font-size: 12px; color: var(--text3); }}
.pager .pg-num {{ font-size: 13px; color: var(--text2); font-weight: 500; }}
</style>
"""


def _highlight(text: str, keyword: str) -> str:
    """把命中关键词的片段包进 `<mark>`（先转义再替换，避免 XSS）。

    Args:
        text: 原始日志内容。
        keyword: 搜索关键词（空串则原样返回）。

    Returns:
        渲染用的 HTML 片段。
    """
    safe = design.esc(text)
    kw = keyword.strip()
    if not kw:
        return safe
    # 转义后的关键词（可能含被转义的特殊字符）
    safe_kw = design.esc(kw)
    if not safe_kw:
        return safe
    # 大小写不敏感匹配，用分组把命中片段单独包起来
    pattern = re.compile(re.escape(safe_kw), re.IGNORECASE)
    return pattern.sub(lambda m: f"<mark>{m.group(0)}</mark>", safe)


def _filter_level(lines: list, level: str) -> list:
    """按级别过滤日志行。

    口径（对齐 `utils.logger._FORMAT` 的真实级别名）：
    - ALL  → 全显示，但隐去 `RAW`（无法解析的碎行——它们没有级别也没有模块，
      混进终端会打断阅读节奏）；
    - INFO → 隐去 WARN / ERROR 行（DEBUG 归入 INFO 档）；
    - WARN → 只留 WARN 行；
    - ERROR→ 只留 ERROR 行。
    """
    if level == "INFO":
        return [
            ln for ln in lines
            if ln["level"] not in ("WARN", "WARNING", "ERROR", "CRITICAL")
        ]
    if level == "WARN":
        return [ln for ln in lines if ln["level"] in ("WARN", "WARNING")]
    if level == "ERROR":
        return [ln for ln in lines if ln["level"] in ("ERROR", "CRITICAL")]
    return [ln for ln in lines if ln["level"] != "RAW"]


with shell.open_layout("logs", user, cfg, side_kind="admin") as main_col:
    with main_col:
        bootstrap.admin_topbar("运行日志", cfg)
        st.markdown(_PAGE_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">运行日志</div>'
            '<div class="pg-sub">系统运行记录（时间 · 级别 · 消息），'
            "按级别标签页筛选并支持关键词搜索</div>"
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        # ---- 读取日志（解析交给 bootstrap.log_lines） ----
        all_lines = bootstrap.log_lines(cfg.log_file_abs, limit=1000)

        # ---- 顶部工具条：搜索框 + 日志路径 ----
        s1, s2 = st.columns([2, 3])
        with s1:
            with st.container(key="logsearch"):
                keyword = st.text_input(
                    "关键词搜索", key="log_kw", placeholder="搜索日志内容…",
                    label_visibility="collapsed",
                ).strip()
        with s2:
            st.markdown(
                f'<div class="pg-aux" style="text-align:right;padding-top:8px">'
                f'{design.esc(Path(cfg.log_file).as_posix())} · UTF-8 · '
                f"最近 {len(all_lines)} 行</div>",
                unsafe_allow_html=True,
            )

        if not all_lines:
            st.markdown(
                '<div class="empty-state">'
                f'<div class="es-art">{design.empty_art("search")}</div>'
                '<div class="es-title">暂无日志文件</div>'
                '<div class="es-sub">请先运行 CLI（build / chat）或在 Web 端产生一次问答，'
                f"日志将写入 {design.esc(cfg.log_file_abs)}</div></div>",
                unsafe_allow_html=True,
            )
        else:
            # ---- 级别筛选：标签页（选中态底部绿条，规格 §二 5） ----
            tabs = st.tabs(_LEVELS)
            for tab, level in zip(tabs, _LEVELS):
                with tab:
                    # 当前级别下的日志行
                    lines = _filter_level(all_lines, level)

                    # 关键词过滤（大小写不敏感）
                    if keyword:
                        kw = keyword.lower()
                        lines = [
                            ln for ln in lines
                            if kw in (ln["message"] or "").lower()
                            or kw in (ln["module"] or "").lower()
                            or kw in (ln["level"] or "").lower()
                        ]

                    if not lines:
                        reason = (
                            f"没有匹配「{keyword}」的日志行" if keyword
                            else f"当前级别（{level}）下没有日志行"
                        )
                        st.markdown(
                            '<div class="empty-state">'
                            f'<div class="es-art">{design.empty_art("search")}</div>'
                            f'<div class="es-sub">{design.esc(reason)}</div>'
                            "</div>",
                            unsafe_allow_html=True,
                        )
                        continue

                    # ---- 分页（每页 50 行） ----
                    total_pages = max(1, (len(lines) + PAGE_SIZE - 1) // PAGE_SIZE)
                    # 当前页码存 session（每个级别各一份，切页签不串页）
                    page_key = f"log_page_{level}"
                    page = st.session_state.get(page_key, 1)
                    if page > total_pages:
                        page = total_pages
                    if page < 1:
                        page = 1
                    start = (page - 1) * PAGE_SIZE
                    page_lines = lines[start:start + PAGE_SIZE]

                    # ---- 终端渲染：时间 | 级别标签 | 内容 ----
                    rows = []
                    for ln in page_lines:
                        # 时间列：日志格式为「时间 | 级别 | 模块 | 消息」，
                        # 时间戳较长，截到秒级（去掉毫秒）以贴合窄列排版
                        ts = (ln["time"] or "").split(",")[0]
                        lv = ln["level"]
                        tag_kind = _LEVEL_TAG.get(lv, "muted")
                        # 模块信息并入内容列（规格：时间 | 级别标签 | 内容）
                        module = ln["module"]
                        msg = ln["message"] or ""
                        body = f"[{module}] {msg}" if module else msg
                        rows.append(
                            f'<div class="ln">'
                            f'<span class="time">{design.esc(ts)}</span>'
                            f'<span class="lvcell">{design.tag(lv, tag_kind)}</span>'
                            f'<span class="ln-msg">{_highlight(body, keyword)}</span>'
                            f"</div>"
                        )
                    st.markdown(
                        '<div class="log-term">' + "".join(rows) + "</div>",
                        unsafe_allow_html=True,
                    )

                    # ---- 分页条 ----
                    p1, p2, p3 = st.columns([1, 2, 1])
                    with p1:
                        if st.button(
                            "上一页", key=f"log_prev_{level}",
                            icon=":material/chevron_left:",
                            disabled=page <= 1,
                            width="content",
                        ):
                            st.session_state[page_key] = page - 1
                            st.rerun()
                    with p2:
                        st.markdown(
                            f'<div class="pager" style="justify-content:center;'
                            f'border-top:none;margin:0;padding:8px 0">'
                            f'<span class="pg-num">第 {page} / {total_pages} 页</span>'
                            f'<span class="pg-info">'
                            f"共 {len(lines)} 行 · 显示 "
                            f"{start + 1}-{min(start + PAGE_SIZE, len(lines))}"
                            f"</span></div>",
                            unsafe_allow_html=True,
                        )
                    with p3:
                        if st.button(
                            "下一页", key=f"log_next_{level}",
                            icon=":material/chevron_right:",
                            disabled=page >= total_pages,
                            width="content",
                        ):
                            st.session_state[page_key] = page + 1
                            st.rerun()

        # ---- 概览卡：各级别行数（带图标统计卡） ----
        if all_lines:
            def _cnt(names: tuple[str, ...]) -> int:
                return sum(1 for ln in all_lines if ln["level"] in names)

            st.markdown(
                '<div style="height:24px"></div>'
                '<div class="stat-grid">'
                + design.stat_card(
                    "日志总行数", len(all_lines), "行", "最近 1000 行", icon="📋"
                )
                + design.stat_card(
                    "INFO", _cnt(("INFO", "DEBUG")), "行", "常规记录", icon="ℹ️"
                )
                + design.stat_card(
                    "WARN", _cnt(("WARN", "WARNING")), "行", "告警", icon="⚠️"
                )
                + design.stat_card(
                    "ERROR", _cnt(("ERROR", "CRITICAL")), "行", "错误", icon="⛔"
                )
                + "</div>",
                unsafe_allow_html=True,
            )