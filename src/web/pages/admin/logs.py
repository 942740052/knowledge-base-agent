"""管理端 · 运行日志（FR-037 日志管理，v0.5.2）。

Trae 风格（demo `mp-logs` 节）：级别过滤 chip（ALL / INFO / WARN，贴
`.lf-chip`）+ 终端样式日志区（Demo `.term`：`.ln` 行 + `.lv.i/.lv.w/.lv.e`
级别着色 + `.md` 模块列），行式 `时间 | 级别 | 模块 | 消息`。

日志源：`logs/run.log`（`utils.logger` 统一格式，UTF-8）。解析交给
`bootstrap.log_lines`（不重复实现）；页面只负责按级别过滤 + 终端渲染。

过滤状态存 `st.session_state["log_level"]`（ALL / INFO / WARN），切换后
`st.rerun()` 立即生效。
"""

import sys
from pathlib import Path

# src/web/pages/admin/logs.py → 上溯四层即 src/
SRC = Path(__file__).resolve().parent.parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

if not bootstrap.require_admin(user):
    st.error("权限不足：管理端仅 admin 可访问（FR-028）")
    st.stop()

# 级别 → 终端着色类（Demo `.term .lv.i` / `.lv.w` / `.lv.e`）
_LEVEL_CLASS = {
    "INFO": "i",
    "DEBUG": "i",
    "WARN": "w",
    "WARNING": "w",
    "ERROR": "e",
    "CRITICAL": "e",
}

# 过滤 chip：贴 demo `.lf-chip`（等宽圆角小标签）——bootstrap 默认按钮是
# 整宽块按钮，故按 widget key（st-key-lfchip_*）局部覆写为 chip 外观。
# 注意：Streamlit 把 `st-key-*` 类挂在 stElementContainer 上、button 是其
# 后代（非直接子元素），故选择器必须用后代组合器。
_CHIP_CSS = """
<style>
[class*="st-key-lfchip_"] button {
  width: auto !important; min-width: 0 !important; height: 24px !important;
  min-height: 24px !important; padding: 3px 12px !important;
  border-radius: 20px !important; border: 1px solid var(--border2) !important;
  background: transparent !important; color: var(--text3) !important;
  font-family: var(--mono) !important; font-size: 10px !important;
  font-weight: 400 !important; text-align: center !important; letter-spacing: .5px;
}
[class*="st-key-lfchip_"] button:hover {
  color: var(--green) !important; border-color: var(--green-b) !important;
  background: var(--green-dim) !important;
}
[class*="st-key-lfchip_all"] button[kind="primary"],
[class*="st-key-lfchip_info"] button[kind="primary"] {
  color: var(--green) !important; border-color: var(--green-b) !important;
  background: var(--green-dim) !important;
}
[class*="st-key-lfchip_warn"] button[kind="primary"] {
  color: var(--warn) !important; border-color: var(--warn) !important;
  background: color-mix(in srgb, var(--warn) 8%, transparent) !important;
}
</style>
"""

with shell.open_layout("logs", user, cfg, side_kind="admin") as main_col:
    with main_col:
        bootstrap.admin_topbar("运行日志", cfg)
        st.markdown(_CHIP_CSS, unsafe_allow_html=True)

        level = st.session_state.get("log_level", "ALL")
        if level not in ("ALL", "INFO", "WARN"):
            level = "ALL"

        # ---- 过滤 chip 行（ALL / INFO / WARN）+ 右侧日志路径 ----
        chips = st.columns([1, 1, 1, 6])
        for col, key in zip(chips[:3], ["ALL", "INFO", "WARN"]):
            with col:
                if st.button(
                    key,
                    key=f"lfchip_{key.lower()}",
                    type="primary" if level == key else "secondary",
                ):
                    st.session_state["log_level"] = key
                    st.rerun()
        with chips[3]:
            st.markdown(
                f'<div class="lf-path mono">{Path(cfg.log_file).as_posix()} · UTF-8 · '
                "时间 | 级别 | 模块 | 消息</div>",
                unsafe_allow_html=True,
            )

        # ---- 终端渲染 ----
        all_lines = bootstrap.log_lines(cfg.log_file_abs, limit=300)
        if not all_lines:
            st.info(
                "暂无日志文件，请先运行 CLI（build / chat）或在 Web 端产生一次问答，"
                f"日志将写入 {cfg.log_file_abs}。"
            )
            lines = all_lines
        else:
            # 过滤（demo logLevel 口径）：
            #   ALL  → 全显示；INFO → 隐去 WARN 行；WARN → 只留 WARN 行。
            # demo 的判据是「该行是否带 .lv.w 类」，即按级别精确匹配；
            # RAW（无法解析的原始行）不属于任何级别，一并隐去，
            # 避免终端里出现无级别无模块的碎行。
            if level == "INFO":
                lines = [ln for ln in all_lines if ln["level"] != "WARN"]
            elif level == "WARN":
                lines = [ln for ln in all_lines if ln["level"] == "WARN"]
            else:
                lines = list(all_lines)

            if not lines:
                st.info(f"当前级别（{level}）下没有日志行。")

            rows = []
            for ln in lines:
                cls = _LEVEL_CLASS.get(ln["level"], "")
                # 时间列（.time）：日志格式为「时间 | 级别 | 模块 | 消息」，
                # 时间戳较长，截到秒级（去掉毫秒）以贴合 demo 的窄列排版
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

        st.markdown(
            '<div class="stat-bar">'
            f'<span>共 <b>{len(lines)}</b> 行 · 级别 <b>{level}</b> · 最近 300 行</span>'
            f'<span class="mono dim">— {bootstrap._esc(cfg.log_file_abs)}</span></div>',
            unsafe_allow_html=True,
        )
