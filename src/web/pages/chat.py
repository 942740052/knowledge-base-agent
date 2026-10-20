"""问答页（FR-030 问答界面 / FR-011 流式 / FR-032 引用跳转，v0.5.0）。

侧栏：会话列表（FR-033 快捷入口）+ 空间/用户信息；主区：消息流 + 输入。
流式渲染用双通道 stream（stream_answer），完成后替换为可点击引用角标。
"""

import sys
import uuid
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from agent.graph import cite_sources  # noqa: E402
from db import get_history, list_sessions  # noqa: E402

# ---- 会话状态初始化 ----
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state["messages"] = []


def _load_session_into_state(session_id: str) -> None:
    """续聊：绑定 thread_id + 从审计历史恢复消息（多轮记忆由检查点恢复）。"""
    st.session_state["thread_id"] = session_id
    msgs = []
    for h in get_history(cfg.db_path_abs, session_id):
        msgs.append({"role": "user", "content": h["question"]})
        msgs.append({"role": "assistant", "content": h["answer"], "citations": h["citations"]})
    st.session_state["messages"] = msgs


# ---- 侧栏：会话列表 + 用户/空间信息 ----
with st.sidebar:
    st.markdown("**会 话**")
    if st.button("＋ 新建会话", key="new_chat"):
        st.session_state["thread_id"] = str(uuid.uuid4())
        st.session_state["messages"] = []
        st.rerun()
    user_id = user["id"] if user["role"] != "admin" else None
    for s in list_sessions(cfg.db_path_abs, user_id=user_id):
        label = (s["title"] or "（无标题）")[:16]
        if st.button(f"{label} · {s['turns']}轮", key=f"sid_{s['id']}"):
            _load_session_into_state(s["id"])
            st.rerun()
    st.divider()
    mode = "离线自检" if cfg.offline else "在线（deepseek-chat）"
    st.caption(f"空间 `{cfg.collection_name}` · {mode}")
    st.caption(f"用户 {user['username']}（{user['role']}）")
    if st.button("退出登录", key="logout"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()

# ---- 主区：消息流 + 输入 ----
st.title("知库")
st.caption("回答基于已授权文档生成 · 角标 [n] 可点击跳转引用出处")

for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        if msg["role"] == "assistant" and msg.get("citations"):
            st.markdown(bootstrap.citeify(msg["content"]), unsafe_allow_html=True)
            for c in msg["citations"]:
                st.markdown(bootstrap.refcard_html(c), unsafe_allow_html=True)
        else:
            st.markdown(msg["content"])

if prompt := st.chat_input("向知库提问…"):
    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        graph = bootstrap.get_graph(cfg, user)
        gen, final = bootstrap.stream_answer(graph, prompt, st.session_state["thread_id"])
        box = st.empty()
        full = ""
        for chunk in gen:
            full += chunk
            box.markdown(full)
        # 拒答/工具分支不经流式：从终态补打答案
        if not full:
            full = final.get("answer", "")
            box.markdown(full)
        else:
            box.markdown(bootstrap.citeify(full), unsafe_allow_html=True)
        citations = cite_sources(final) if final.get("route") == "kb" else []
        for c in citations:
            st.markdown(bootstrap.refcard_html(c), unsafe_allow_html=True)
        st.session_state["messages"].append(
            {"role": "assistant", "content": full, "citations": citations}
        )
