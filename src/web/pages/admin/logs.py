"""管理端 · 运行日志（FR-037 日志管理，v0.6.0 企业级改版）。

**v0.6.0 改版**：级别过滤改用 design.py 的 `.pill` 体系（替代 v0.5.2 的
局部 CSS chip），日志终端用 design 的 `.term`（`.ln` / `.lv.i|w|e` / `.time`
/ `.md` / `.ln-msg`），并补齐页面标题层级（`.pg-title` / `.pg-sub`）。

日志源：`logs/run.log`（`utils.logger` 统一格式，UTF-8）。解析交给
`bootstrap.log_lines`（不重复实现）；页面只负责按级别过滤 + 终端渲染。

过滤状态存 `st.session_state["log_level"]`（ALL / INFO / WARN / ERROR），
切换后 `st.rerun()` 立即生效。
"""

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

# 级别 → 终端着色类（design 的 `.term .lv.i` / `.lv.w` / `.lv.e`）
_LEVEL_CLASS = {
    "INFO": "i",
    "DEBUG": "i",
    "WARN": "w",
    "WARNING": "w",
    "ERROR": "e",
    "CRITICAL": "e",
}

# 级别过滤项：(key, 展示名, pill 配色)
_LEVELS = [
    ("ALL", "全部", "grey"),
    ("INFO", "INFO", "blue"),
    ("WARN", "WARN", "orange"),
    ("ERROR", "ERROR", "red"),
]

# 过滤 chip 按钮：胶囊外观（贴 design 的 .pill 视觉）
# 注意：Streamlit 把 `st-key-*` 类挂在 stElementContainer 上、button 是其
# 后代（非直接子元素），故选择器必须用后代组合器。
_CHIP_CSS = """
<style>
[class*="st-key-lfchip_"] button {
  width: auto !important; min-width: 0 !important; height: 28px !important;
  min-height: 28px !important; padding: 0 14px !important;
  border-radius: 20px !important; border: 1px solid var(--border) !important;
  background: var(--panel2) !important; color: var(--text2) !important;
  font-family: var(--mono) !important; font-size: 11px !important;
  font-weight: 500 !important; text-align: center !important;
  letter-spacing: .5px; justify-content: center !important;
}
[class*="st-key-lfchip_"] button:hover {
  border-color: var(--green) !important; color: var(--green) !important;
  background: var(--green-dim) !important;
}
[class*="st-key-lfchip_"] button[kind="primary"] {
  color: var(--green) !important; border-color: var(--green-b) !important;
  background: var(--green-dim) !important; font-weight: 600 !important;
}
</style>
"""

with shell.open_layout("logs", user, cfg, side_kind="admin") as main_col:
    with main_col:
        bootstrap.admin_topbar("运行日志", cfg)
        st.markdown(_CHIP_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">运行日志</div>'
            '<div class="pg-sub">系统运行记录（时间 · 级别 · 模块 · 消息），'
            "按级别过滤查看</div>"
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        level = st.session_state.get("log_level", "ALL")
        if level not in [k for k, _, _ in _LEVELS]:
            level = "ALL"

        # ---- 过滤 chip 行（ALL / INFO / WARN / ERROR） + 右侧日志路径 ----
        chips = st.columns([1, 1, 1, 1, 6])
        for col, (key, _label, _kind) in zip(chips[:4], _LEVELS):
            with col:
                if st.button(
                    key,
                    key=f"lfchip_{key.lower()}",
                    type="primary" if level == key else "secondary",
                ):
                    st.session_state["log_level"] = key
                    st.rerun()
        with chips[4]:
            st.markdown(
                f'<div class="pg-aux" style="text-align:right">'
                f'{design.esc(Path(cfg.log_file).as_posix())} · UTF-8</div>',
                unsafe_allow_html=True,
            )

        # ---- 终端渲染 ----
        all_lines = bootstrap.log_lines(cfg.log_file_abs, limit=300)
        lines: list = []
        if not all_lines:
            st.info(
                "暂无日志文件，请先运行 CLI（build / chat）或在 Web 端产生一次问答，"
                f"日志将写入 {cfg.log_file_abs}。"
            )
        else:
            # 过滤（按级别精确匹配）：
            #   ALL  → 全显示；INFO → 隐去 WARN/ERROR 行；
            #   WARN → 只留 WARN 行；ERROR → 只留 ERROR 行。
            # RAW（无法解析的原始行）不属于任何级别，ALL 时一并隐去，
            # 避免终端里出现无级别无模块的碎行。
            if level == "INFO":
                lines = [ln for ln in all_lines if ln["level"] not in ("WARN", "WARNING", "ERROR", "CRITICAL")]
            elif level == "WARN":
                lines = [ln for ln in all_lines if ln["level"] in ("WARN", "WARNING")]
            elif level == "ERROR":
                lines = [ln for ln in all_lines if ln["level"] in ("ERROR", "CRITICAL")]
            else:
                lines = list(all_lines)

            if not lines:
                st.info(f"当前级别（{level}）下没有日志行。")

            rows = []
            for ln in lines:
                cls = _LEVEL_CLASS.get(ln["level"], "")
                # 时间列：日志格式为「时间 | 级别 | 模块 | 消息」，
                # 时间戳较长，截到秒级（去掉毫秒）以贴合窄列排版
                ts = (ln["time"] or "").split(",")[0]
                rows.append(
                    f'<div class="ln"><span class="time">{bootstrap._esc(ts)}</span>'
                    f'<span class="lv {cls}">{bootstrap._esc(ln["level"])}</span>'
                    f'<span class="md">{bootstrap._esc(ln["module"])}</span>'
                    f'<span class="ln-msg">{bootstrap._esc(ln["message"])}</span></div>'
                )
            if rows:
                st.markdown(
                    '<div class="term mono">' + "".join(rows) + "</div>",
                    unsafe_allow_html=True,
                )

        # ---- 概览卡：各级别行数 ----
        if all_lines:
            def _cnt(names: tuple[str, ...]) -> int:
                return sum(1 for ln in all_lines if ln["level"] in names)

            st.markdown(
                '<div class="stat-grid">'
                + design.stat_card("日志总行数", len(all_lines), "行", "最近 300 行")
                + design.stat_card("INFO", _cnt(("INFO", "DEBUG")), "行", "常规记录")
                + design.stat_card("WARN", _cnt(("WARN", "WARNING")), "行", "告警")
                + design.stat_card("ERROR", _cnt(("ERROR", "CRITICAL")), "行", "错误")
                + "</div>",
                unsafe_allow_html=True,
            )
