"""会话列表页（FR-033 会话列表 / FR-014 历史，v0.5.0，LLD §1.10）。

列表（按登录用户过滤）+ 单会话历史查看 + 续聊（跳问答页绑定 thread_id）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from db import get_history, list_sessions  # noqa: E402

st.title("会话列表")
st.caption("历史会话查看与续聊")

# FR-028：非 admin 仅见本人会话（user_id 过滤）；admin 全量
user_id = user["id"] if user["role"] != "admin" else None
rows = list_sessions(cfg.db_path_abs, user_id=user_id)

if not rows:
    st.info("暂无会话记录，请先在问答页提问。")
else:
    for r in rows:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{r['title'] or '（无标题）'}**")
            c1.caption(f"`{r['id'][:8]}` · {r['turns']} 轮 · 活跃 {r['updated_at']}")
            if c2.button("续聊", key=f"cont_{r['id']}"):
                st.session_state["thread_id"] = r["id"]
                msgs = []
                for h in get_history(cfg.db_path_abs, r["id"]):
                    msgs.append({"role": "user", "content": h["question"]})
                    msgs.append(
                        {"role": "assistant", "content": h["answer"], "citations": h["citations"]}
                    )
                st.session_state["messages"] = msgs
                bootstrap.switch_or_stop("chat")
            with st.expander("查看记录"):
                for h in get_history(cfg.db_path_abs, r["id"]):
                    st.markdown(f"**问**：{h['question']}")
                    mark = "（拒答）" if h["refused"] else ""
                    st.markdown(
                        f"**答**{mark}：{bootstrap.citeify(h['answer'])}",
                        unsafe_allow_html=True,
                    )
                    for c in h["citations"]:
                        st.markdown(bootstrap.refcard_html(c), unsafe_allow_html=True)
                    st.divider()
