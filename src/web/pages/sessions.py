"""会话列表页（FR-033 会话列表 / FR-014 历史，v0.5.2）。

Trae 风格：接入三栏外壳（rail | 侧栏 | 主区）+ 顶部条 + 面板化会话容器
（续聊 / 历史明细）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from db import get_history, list_sessions  # noqa: E402

# FR-028：非 admin 仅见本人会话（user_id 过滤）；admin 全量
user_id = user["id"] if user["role"] != "admin" else None
rows = list_sessions(cfg.db_path_abs, user_id=user_id)

with shell.open_layout("sessions", user, cfg, side_kind="chat") as main_col:
    with main_col:
        bootstrap.topbar("会话", "历史", cfg)

        if not rows:
            st.info("暂无会话记录，请先在问答页提问。")
        else:
            for r in rows:
                with st.container(border=True):
                    c1, c2 = st.columns([4, 1])
                    title = r["title"] or "（无标题）"
                    c1.markdown(
                        f'<span class="src-name"># {title}</span>',
                        unsafe_allow_html=True,
                    )
                    c1.caption(
                        f"`{r['id'][:8]}` · {r['turns']} 轮 · 活跃 {r['updated_at']}"
                    )
                    if c2.button("续聊", key=f"cont_{r['id']}"):
                        bootstrap._load_session_into_state(cfg, r["id"])
                        bootstrap.switch_or_stop(bootstrap.PAGE_CHAT)
                    with st.expander("查看记录"):
                        for h in get_history(cfg.db_path_abs, r["id"]):
                            st.markdown(f"**问**：{h['question']}")
                            mark = "（拒答）" if h["refused"] else ""
                            st.markdown(
                                f"**答**{mark}：{bootstrap.citeify(h['answer'])}",
                                unsafe_allow_html=True,
                            )
                            for c in h["citations"]:
                                st.markdown(
                                    bootstrap.refcard_html(c), unsafe_allow_html=True
                                )
                            st.divider()
