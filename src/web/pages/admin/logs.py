"""管理端 · 运行日志（FR-037 日志管理，v0.7.0 管理端改版）。

**v0.8.0 改版要点**（第三轮精修：分段控件 / 行分隔 / 分页规范）：
- **级别筛选**：从 `st.tabs` 改为**胶囊式分段控件**（规格原文：「级别 Tab
  改为胶囊式分段控件，ALL 选中用实心绿底白字，INFO/WARN/ERROR 分别对应
  蓝/橙/红色系，未选中为浅灰底」）。
  ⚠️ **实现约束**（v0.8.0 实测）：`st.markdown` 里的 `<script>` **不会**
  被浏览器执行 → 选中态**不能靠 JS**，必须由 **server 端 class** 驱动：
  当前级别存 session → `st.container(key=f"seg_{name}_on|off")` 拿到
  `.st-key-seg_xxx_on` 钩子 → design.py 的通用规则着色。
  **按钮 label 就是 ALL / INFO / WARN / ERROR**（测试按此查找）；
- **日志列表**：增加**行高与行底分隔线**；每行三列对齐 —— 时间列等宽字体、
  级别列统一颜色小标签（`design.tag`）、内容等宽字体；**ERROR / CRITICAL
  行增加浅红底色**（快速定位异常）；
- **右上角日志文件信息** → 12px 辅助灰色；
- **底部分页**：遵循全局规范 —— **当前页高亮为绿色**（绿底白字的页码指示器），
  上下页按钮统一次按钮样式。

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

# 级别过滤项：**分段控件**的按钮文案即级别名
# （测试 `test_logs_page_has_level_filters` 按这四个词找按钮 label）
_LEVELS = ["ALL", "INFO", "WARN", "ERROR"]

# 级别 → 分段控件的 server 端 key 前缀（design.py 用 `.st-key-seg_<name>_on`
# 判定选中态；名字小写）
_LEVEL_KEY = {"ALL": "all", "INFO": "info", "WARN": "warn", "ERROR": "error"}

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
_PAGE_CSS = """
<style>
/* ===================================================================
   一、级别分段控件（胶囊式，规格 §二 5）
   -------------------------------------------------------------------
   ⚠️ 实现约束（v0.8.0 实测）：`st.markdown` 里的 `<script>` **不会**
   被浏览器执行 → 选中态**不能靠 JS**，必须由 **server 端 class** 驱动：
   `st.container(key=f"seg_{level}_{'on' if cur else 'off'}")` 拿到
   `.st-key-seg_xxx_on` 钩子，由 design.py 的通用规则着色。
   本页局部 CSS 只做两件事：
   ① 外层 `.st-key-segbar` 画成**一个**胶囊壳（灰底 + 圆角 + 内边距）；
   ② 内层各段去掉自带边框 → 药丸项由 design.py 的 `_on` 规则着色。
   =================================================================== */
.st-key-segbar {
  display: inline-flex !important; align-items: center !important;
  padding: 3px !important;
  background: var(--panel2) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important;
  margin-bottom: 14px !important;
}
.st-key-segbar [data-testid="stHorizontalBlock"] {
  display: inline-flex !important; align-items: center !important;
  gap: 2px !important; width: auto !important;
}
.st-key-segbar [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; flex: none !important;
}
/* 未选中段：去掉内层容器的框（灰底由外层壳统一提供） */
[class*="st-key-seg_"]:not([class*="_on"]) {
  padding: 0 !important; border: none !important;
  background: transparent !important;
  border-radius: var(--radius-tag) !important;
}
/* 选中段：色块由 design.py 的 `st-key-seg_all_on` 等规则提供，
   这里只去掉边框让色块成为药丸本身 */
[class*="st-key-seg_"][class*="_on"] {
  padding: 0 !important; border: none !important;
  border-radius: var(--radius-tag) !important;
}

/* ===================================================================
   二、终端区：等宽字体 + 三列对齐（时间 | 级别 | 内容）
   =================================================================== */
.log-term {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 6px 16px;
  box-shadow: var(--shadow-1);
  font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
  font-size: 12px; line-height: 22px;
  max-height: 560px; overflow-y: auto;
}
/* 行高 + 行底分隔线（v0.8.0：日志纯文本平铺 → 有行分隔） */
.log-term .ln {
  display: flex; gap: 12px; align-items: baseline;
  padding: 5px 0;
  border-bottom: 1px solid var(--border);
}
.log-term .ln:last-child { border-bottom: none; }
.log-term .ln:hover { background: var(--panel2); }
/* ERROR 行：浅红底色，方便快速定位异常 */
.log-term .ln.err {
  background: rgba(239,68,68,.06);
  border-radius: var(--radius-tag);
}
.log-term .ln.err:hover { background: rgba(239,68,68,.10); }
.log-term .time {
  flex-shrink: 0; width: 132px; color: var(--text2); font-size: 11px;
  white-space: nowrap;
}
.log-term .lvcell {
  flex-shrink: 0; width: 78px; display: flex; justify-content: flex-start;
}
.log-term .ln-msg {
  flex: 1; min-width: 0; color: var(--text2);
  white-space: pre-wrap; word-break: break-all;
}
.log-term mark {
  background: rgba(245,158,11,.30); color: var(--text);
  border-radius: 2px; padding: 0 2px;
}
/* ---- 搜索框 ---- */
[class*="st-key-logsearch_"] input {
  height: 36px !important; font-size: 13px !important;
  background: var(--panel) !important;
  border: 1px solid var(--border2) !important;
  border-radius: var(--radius-comp) !important;
}
/* ===================================================================
   三、分页条：当前页高亮为绿色 + 上下页按钮样式统一
   =================================================================== */
.pager {
  display: flex; align-items: center; gap: 12px;
  margin-top: 12px; padding-top: 12px;
  border-top: 1px solid var(--border);
}
.pager .pg-info { font-size: 12px; color: var(--text2); }
.pager .pg-num { font-size: 13px; color: var(--green); font-weight: 500; }
/* 页码指示器：当前页绿底白字 */
.pager .pg-cur {
  display: inline-flex; align-items: center; justify-content: center;
  min-width: 28px; height: 28px; padding: 0 8px;
  border-radius: var(--radius-comp);
  background: var(--green); color: #fff;
  font-size: 13px; font-weight: 500;
}
/* 页码按钮：统一次按钮形态 */
[class*="st-key-logpage_"] .stButton button {
  min-height: 30px !important; height: 30px !important;
  padding: 0 12px !important;
  border-radius: var(--radius-comp) !important;
  border: 1px solid var(--border2) !important;
  background: var(--panel) !important; color: var(--text2) !important;
  font-size: 13px !important; font-weight: 500 !important;
  transition: all var(--dur) var(--ease) !important;
}
[class*="st-key-logpage_"] .stButton button:hover {
  color: var(--green) !important; border-color: var(--green) !important;
  background: var(--green-dim) !important;
}
[class*="st-key-logpage_"] .stButton button:disabled,
[class*="st-key-logpage_"] .stButton button[disabled] {
  opacity: 1 !important; color: var(--text3) !important;
  background: var(--panel2) !important; border-color: var(--border) !important;
  cursor: not-allowed !important;
}
/* ===================================================================
   四、统计卡：4 张等宽 + 左侧图标配对应色系浅底色块
   （与文档管理页 / 知识库空间页完全一致）
   =================================================================== */
.stat-grid .stat-card:nth-child(1) .sc-icon {
  background: var(--green-dim); color: var(--green);
}
.stat-grid .stat-card:nth-child(2) .sc-icon {
  background: var(--adm-blue-dim); color: var(--adm-blue);
}
.stat-grid .stat-card:nth-child(3) .sc-icon {
  background: var(--adm-warn-dim); color: var(--warn);
}
.stat-grid .stat-card:nth-child(4) .sc-icon {
  background: var(--adm-err-dim); color: var(--err);
}
</style>
"""

# 页面局部色板（注入为 CSS 变量）：颜色源头是 design.LEVEL_COLORS 语义色表，
# 浅底色由同一色值派生（8 位 hex = RGB + alpha）——页面不写死色值。
_TINT_CSS = (
    "<style>:root{"
    f"--adm-blue:{design.LEVEL_COLORS['blue']};"
    f"--adm-blue-dim:{design.LEVEL_COLORS['blue']}1A;"
    f"--adm-warn-dim:{design.LEVEL_COLORS['warn']}1E;"
    f"--adm-muted-dim:{design.LEVEL_COLORS['muted']}1A;"
    f"--adm-err-dim:{design.LEVEL_COLORS['error']}1A;"
    "}</style>"
)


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
        st.markdown(_TINT_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">运行日志</div>'
            '<div class="pg-sub">系统运行记录（时间 · 级别 · 消息），'
            "按级别分段控件筛选并支持关键词搜索</div>"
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
            # v0.8.0：右上角日志文件信息 → 12px 辅助灰色
            st.markdown(
                f'<div class="pg-aux" style="text-align:right;padding-top:10px">'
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
            # =================================================================
            # 级别筛选：**胶囊式分段控件**（规格 §二 5）
            # -----------------------------------------------------------------
            # 实现方式（v0.8.0 实测约束）：
            #   `st.markdown` 里的 `<script>` 不会被浏览器执行 → 选中态**不能**
            #   靠 JS，必须由 **server 端 class** 驱动。本页把当前级别存
            #   session，再用 `st.container(key=f"seg_{name}_{'on'|'off'}")`
            #   拿到 `.st-key-seg_xxx_on` 钩子，由 design.py 的通用规则着色：
            #   ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红，未选中浅灰底。
            #   按钮 label 就是 ALL / INFO / WARN / ERROR（测试按此查找）。
            # =================================================================
            cur_level = st.session_state.get("log_level", "ALL")
            if cur_level not in _LEVELS:
                cur_level = "ALL"

            with st.container(key="segbar"):
                seg_cols = st.columns(len(_LEVELS))
                for col, level in zip(seg_cols, _LEVELS):
                    with col:
                        # 选中态 = server 端 class（on / off）
                        with st.container(
                            key=f"seg_{_LEVEL_KEY[level]}_"
                                f"{'on' if level == cur_level else 'off'}"
                        ):
                            if st.button(
                                level,
                                key=f"log_seg_{level}",
                                help=f"只看 {level} 级别日志",
                                width="content",
                            ):
                                st.session_state["log_level"] = level
                                # 切级别 → 页码复位（避免停在越界页）
                                st.session_state["log_page"] = 1
                                st.rerun()

            # 当前级别下的日志行
            lines = _filter_level(all_lines, cur_level)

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
                    else f"当前级别（{cur_level}）下没有日志行"
                )
                st.markdown(
                    '<div class="empty-state">'
                    f'<div class="es-art">{design.empty_art("search")}</div>'
                    f'<div class="es-sub">{design.esc(reason)}</div>'
                    "</div>",
                    unsafe_allow_html=True,
                )
            else:
                # ---- 分页（每页 50 行） ----
                total_pages = max(1, (len(lines) + PAGE_SIZE - 1) // PAGE_SIZE)
                # 当前页码存 session（切级别时复位）
                page_key = "log_page"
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
                    # ERROR / CRITICAL 行加浅红底色（快速定位异常）
                    is_err = lv in ("ERROR", "CRITICAL")
                    err_cls = " err" if is_err else ""
                    # 模块信息并入内容列（规格：时间 | 级别标签 | 内容）
                    module = ln["module"]
                    msg = ln["message"] or ""
                    body = f"[{module}] {msg}" if module else msg
                    rows.append(
                        f'<div class="ln{err_cls}">'
                        f'<span class="time">{design.esc(ts)}</span>'
                        f'<span class="lvcell">{design.tag(lv, tag_kind)}</span>'
                        f'<span class="ln-msg">{_highlight(body, keyword)}</span>'
                        f"</div>"
                    )
                st.markdown(
                    '<div class="log-term">' + "".join(rows) + "</div>",
                    unsafe_allow_html=True,
                )

                # ---- 分页条（当前页绿色高亮 + 上下页统一按钮样式） ----
                p1, p2, p3 = st.columns([1, 3, 1])
                with p1:
                    with st.container(key="logpage_prev"):
                        if st.button(
                            "上一页", key="log_prev",
                            icon=":material/chevron_left:",
                            disabled=page <= 1,
                            width="content",
                        ):
                            st.session_state[page_key] = page - 1
                            st.rerun()
                with p2:
                    # 页码指示器：当前页绿底白字（规格「当前页高亮为绿色」）
                    nums = []
                    for n in range(1, total_pages + 1):
                        if n == page:
                            nums.append(f'<span class="pg-cur">{n}</span>')
                        else:
                            nums.append(f'<span class="pg-num">{n}</span>')
                    st.markdown(
                        f'<div class="pager" style="justify-content:center;'
                        f'border-top:none;margin:0;padding:10px 0;flex-wrap:wrap">'
                        f'{"".join(nums)}'
                        f'<span class="pg-info">'
                        f"第 {page} / {total_pages} 页 · 共 {len(lines)} 行 · 显示 "
                        f"{start + 1}-{min(start + PAGE_SIZE, len(lines))}"
                        f"</span></div>",
                        unsafe_allow_html=True,
                    )
                with p3:
                    with st.container(key="logpage_next"):
                        if st.button(
                            "下一页", key="log_next",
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