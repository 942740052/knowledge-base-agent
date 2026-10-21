"""问答页（FR-030 问答界面 / FR-011 流式 / FR-032 引用跳转，v0.5.2）。

消息流按 Demo（前端UI方案-demo-trae.html）采用 IDE 块式自绘（非 Streamlit
气泡）：user turn（像素点 + » 前缀）+ assistant turn（a-card 答案卡 + a-foot
路由信息）+ 引用卡（:target 高亮跳转）。流式以闪烁光标推进，完成后替换为
可点击引用角标 + 引用卡。

v0.5.2：接入三栏外壳（rail | side | main）+ 深/浅主题切换按钮；
问答端**不暴露管理端入口**（rail 的管理按钮仅 admin 可见）。
"""

import sys
import uuid
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, shell  # noqa: E402
from web import theme as web_theme  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from agent.graph import cite_sources  # noqa: E402

# ---- 会话状态初始化 ----
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state["messages"] = []


def _attach_frags(citations: list, context) -> list:
    """把检索片段摘录（frag）嵌入 citation，供引用卡展示原文摘录。"""
    out = []
    for c in citations:
        c = dict(c)
        idx = int(c.get("no", 1)) - 1
        if context and 0 <= idx < len(context):
            doc = context[idx][0]
            c["frag"] = (doc.page_content or "").strip()[:96] + "…"
        out.append(c)
    return out


def _render(flow, streaming_partial=None) -> None:
    """把完整消息流（历史 + 可选流式临时块）渲染进 flow 容器。"""
    parts = []
    for msg in st.session_state["messages"]:
        if msg["role"] == "user":
            parts.append(bootstrap.q_turn(user["username"], msg["content"]))
        else:
            citations = msg.get("citations") or []
            html = (
                bootstrap.citeify(msg["content"])
                if citations
                else bootstrap._md_inline(msg["content"])
            )
            parts.append(
                bootstrap.a_turn(
                    "知库 · ZHIKU",
                    html,
                    route=msg.get("route", ""),
                    score=msg.get("score"),
                    n_refs=len(citations),
                )
            )
            if citations:
                parts.append(bootstrap.refs_html(citations))
    if streaming_partial is not None:
        parts.append(bootstrap.stream_turn("知库 · ZHIKU", streaming_partial))
    flow.markdown(
        '<div class="chatwrap">' + "".join(parts) + "</div>",
        unsafe_allow_html=True,
    )


def _input_meta_html(cfg, user: dict) -> str:
    """输入区状态行（Demo `.input-row .meta`）。

    展示当前生效的模型 / 检索链路 / 可见范围——让用户一眼看到
    「这次问答是在什么口径下跑的」。

    Args:
        cfg: 应用配置。
        user: 登录用户（决定可见性口径：admin 全库 / employee 按授权）。
    """
    from auth import visible_sources

    model = "离线自检模型" if cfg.offline else cfg.chat_model
    retrieval = (
        "vector" if cfg.retrieval_mode == "vector" else "hybrid+rerank"
    )
    try:
        vis = visible_sources(cfg.db_path_abs, user)
        vis_text = "全库可见" if vis is None else f"{len(vis)} 类文档"
    except Exception:
        vis_text = "未知"
    return (
        '<div class="input-meta">模型 <b>'
        + bootstrap._esc(model)
        + "</b> · 检索 <b>"
        + bootstrap._esc(retrieval)
        + "</b> · 可见性 <b>"
        + bootstrap._esc(vis_text)
        + "</b></div>"
    )


def _theme_toggle() -> None:
    """深 / 浅主题切换按钮（demo 的 theme-btn）。

    切换后 rerun：inject_theme 会按新调色板重新注入 CSS 变量，
    整页即时换色（结构 CSS 不变，颜色走变量）。

    注：Streamlit 的 Material 图标要用 `icon=` 参数传（写成 label
    虽然也能被 markdown 渲染成图标，但拿不到 `stIconMaterial`
    标记，CSS 无法精准定位样式）。
    """
    cur = web_theme.current_theme()
    icon = ":material/light_mode:" if cur == "dark" else ":material/dark_mode:"
    if st.button(
        icon,
        key="theme_toggle",
        help="切换深 / 浅主题",
        width="content",
    ):
        web_theme.toggle_theme()
        st.rerun()


# ---- 三栏外壳（rail | 侧栏 | 主区） ----
with shell.open_layout("chat", user, cfg, side_kind="chat") as main_col:
    with main_col:
        # ---- 顶部条（面包屑 + 空间/模式胶囊 + 主题切换） ----
        # 主题按钮放在顶部条**同一行**右侧（demo 的 .top：crumb 左、胶囊中、
        # 主题钮右）。用 columns 把按钮推到最右，避免 topbar 被切两段。
        top_l, top_r = st.columns([11, 1], vertical_alignment="center")
        with top_l:
            bootstrap.topbar("企业知识库", "问答", cfg)
        with top_r:
            _theme_toggle()

        # ---- 消息流（IDE 块式自绘） ----
        flow = st.empty()
        _render(flow)

        # ---- 输入 ----
        # 注：demo 的顺序是「输入框 → 状态行 → 提示行」，故状态行在
        # st.chat_input **之后**渲染（Streamlit 按调用顺序输出）。
        if prompt := st.chat_input("向知库提问…"):
            st.session_state["messages"].append({"role": "user", "content": prompt})

            graph = bootstrap.get_graph(cfg, user)
            gen, final = bootstrap.stream_answer(
                graph, prompt, st.session_state["thread_id"]
            )

            # 流式：闪烁光标推进
            full = ""
            for chunk in gen:
                full += chunk
                _render(flow, streaming_partial=full)

            # 拒答 / 工具 / 闲聊分支不经流式：从终态补打答案
            if not full:
                full = final.get("answer", "")

            route = final.get("route", "")
            context = final.get("context") or []
            score = max((s for _, s in context), default=None) if context else None
            citations = cite_sources(final) if route == "kb" else []
            citations = _attach_frags(citations, context)

            st.session_state["messages"].append(
                {
                    "role": "assistant",
                    "content": full,
                    "citations": citations,
                    "route": route,
                    "score": score,
                }
            )
            _render(flow)

        # ---- 输入区状态行（Demo .input-row .meta：模型 / 检索 / 可见性） ----
        st.markdown(_input_meta_html(cfg, user), unsafe_allow_html=True)
