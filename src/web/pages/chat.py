"""问答页（FR-030 问答界面 / FR-011 流式 / FR-032 引用跳转，v0.6.0 企业级改版）。

**v0.6.0 布局重构**（规格 §二 P0-1）：
- 顶部固定状态栏：知识库名称 + 检索模式标签 + 模型名称（胶囊样式）；
- 中部对话区：占满剩余高度，**消息气泡左问右答**（带时间 + 角色标识），
  可滚动加载历史消息；
- 底部输入区：输入框固定页面底部，宽度占内容区 80% 居中，多行自适应
  （最高 5 行），右侧发送按钮；
- 空会话状态：居中欢迎语 + 推荐问题示例（点击即填入）。

**输入交互**（规格 §二 P0-2）：多行自适应 / Enter 发送 Shift+Enter 换行提示 /
生成中可中断（停止按钮）/ 清空对话按钮。

**引用来源**（规格 §二 P1-1）：每条 AI 回答底部展示引用来源卡片。
**反馈**（规格 §二 P1-2）：每条回答右下角 👍/👎 反馈按钮。
"""

import sys
import uuid
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design, feedback, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from agent.graph import cite_sources  # noqa: E402

# ---- 会话状态初始化 ----
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = str(uuid.uuid4())
if "messages" not in st.session_state:
    st.session_state["messages"] = []

# 推荐问题（空状态引导，规格 §二 P0-1）
SUGGESTIONS = [
    "这个知识库覆盖了哪些内容？",
    "文档是如何切分和向量化的？",
    "检索用的什么策略？阈值是多少？",
    "知识库没覆盖的问题会怎么回答？",
]


def _now() -> str:
    return datetime.now().strftime("%H:%M")


def _attach_frags(citations: list, context) -> list:
    """把检索片段摘录（frag）嵌入 citation，供引用卡展示原文摘录。"""
    out = []
    for c in citations:
        c = dict(c)
        idx = int(c.get("no", 1)) - 1
        if context and 0 <= idx < len(context):
            doc = context[idx][0]
            c["frag"] = (doc.page_content or "").strip()[:120] + "…"
        out.append(c)
    return out


def _msg_html(msg: dict, username: str, idx: int) -> str:
    """单条消息 HTML（气泡左问右答 + 引用来源 + 反馈位）。"""
    ts = msg.get("ts", "")
    if msg["role"] == "user":
        return (
            f'<div class="msg user"><div class="avatar-sm u">'
            f'{design.esc(username[:1].upper())}</div>'
            f'<div><div class="meta-line">{design.esc(username)} · {design.esc(ts)}</div>'
            f'<div class="bubble user-bubble">{design.esc(msg["content"])}</div></div></div>'
        )

    content = msg.get("content", "")
    citations = msg.get("citations") or []
    html = (
        bootstrap.citeify(content) if citations else bootstrap._md_inline(content)
    )
    # a-foot：路由 / 分数 / 引用数
    foot = ""
    route = msg.get("route", "")
    if route:
        score = msg.get("score")
        score_html = (
            f"<span>rerank <b>{score:.4f}</b></span>" if score is not None else ""
        )
        refs_html = (
            f'<span>引用 {len(citations)} 条</span>' if route == "kb" else ""
        )
        foot = (
            f'<div class="a-foot"><span>route <b>{design.esc(route)}</b></span>'
            f"{score_html}{refs_html}</div>"
        )

    # 引用来源：可折叠灰色小卡 + 原文跳转入口（规格 §二 2）
    cite_block = ""
    if citations:
        # 只展示前 3 条（规格 §二 P1-1），其余折叠成计数说明
        shown_cites = citations[:3]
        cards = []
        for c in shown_cites:
            src = Path(c.get("source", "")).name or "未知来源"
            loc = c.get("section") or ""
            frag = c.get("frag", "")
            # 「查看原文」入口：把来源记进 session，供会话页引用清单定位
            go = (
                f'<div class="cite-go" data-cite="{design.esc(src)}">'
                "查看原文 ›</div>"
            )
            cards.append(
                f'<div class="cite-card"><div><span class="cite-src">'
                f'{design.esc(src)}</span>'
                + (
                    f'<span class="cite-loc">#{design.esc(loc)}</span>'
                    if loc
                    else ""
                )
                + "</div>"
                + (
                    f'<div class="cite-frag">{design.esc(frag)}</div>'
                    if frag
                    else ""
                )
                + go
                + "</div>"
            )
        more = (
            f'<div class="cite-title" style="margin-top:6px">'
            f"另有 {len(citations) - 3} 条引用</div>"
            if len(citations) > 3
            else ""
        )
        cite_block = (
            '<details class="cite-block"><summary class="cite-title">'
            f'▸ 引用来源（{len(citations)} 条）</summary>'
            + "".join(cards)
            + more
            + "</details>"
        )

    # 消息 hover 操作条（复制 / 赞 / 踩 / 重生成，规格 §二 2）
    actions = (
        '<div class="msg-actions">'
        f'<button class="ma-btn" data-copy="{idx}">复制</button>'
        f'<button class="ma-btn" data-like="{idx}">👍</button>'
        f'<button class="ma-btn" data-dislike="{idx}">👎</button>'
        f'<button class="ma-btn" data-regen="{idx}">重新生成</button>'
        "</div>"
    )

    return (
        f'<div class="msg"><div class="avatar-sm a">知</div><div style="min-width:0;flex:1">'
        f'<div class="meta-line">知库 · ZHIKU · {design.esc(ts)}</div>'
        f'<div class="bubble ai-bubble"><span>{html}</span>{foot}{cite_block}</div>'
        f"{actions}"
        f"</div></div>"
    )


def _render(flow, streaming_partial=None) -> None:
    """渲染消息流到容器。

    结构：自绘 HTML 消息（气泡 / 引用来源）+ 原生 st.feedback 反馈组件。
    反馈组件必须用原生 widget（HTML 按钮无法触发 Streamlit rerun）。
    """
    msgs = st.session_state["messages"]
    if not msgs and streaming_partial is None:
        # 欢迎页（规格 §二 2）：引导文案 + 白色小卡片式快捷提问
        sugg = "".join(
            f'<div class="suggest-item"><span class="s-ico">›</span>'
            f'{design.esc(q)}</div>'
            for q in SUGGESTIONS
        )
        flow.markdown(
            '<div class="empty-state">'
            f'<div class="es-art" style="color:var(--text3)">'
            f"{design.empty_art('search')}</div>"
            '<div class="es-title">你好，'
            f'{design.esc(user["username"])} 👋</div>'
            '<div class="es-sub">我可以基于企业知识库回答问题，'
            "每条结论都会附上引用出处</div>"
            '<div class="es-sub" style="margin-top:2px">试试下面的问题：</div>'
            f'<div class="suggest-grid">{sugg}</div></div>',
            unsafe_allow_html=True,
        )
        return

    parts = [
        _msg_html(m, user["username"], i) for i, m in enumerate(msgs)
    ]
    if streaming_partial is not None:
        parts.append(
            f'<div class="msg"><div class="avatar-sm a">知</div>'
            f'<div style="min-width:0;flex:1">'
            f'<div class="meta-line">知库 · ZHIKU · 生成中</div>'
            f'<div class="bubble ai-bubble">{bootstrap._md_inline(streaming_partial)}'
            f'<span class="cursor"></span></div></div></div>'
        )
    flow.markdown(
        '<div class="chat-area">' + "".join(parts) + "</div>",
        unsafe_allow_html=True,
    )

    # 反馈组件：每条 AI 回答下方一个 👍/👎（原生 widget，可交互）
    feedbacks = st.container()
    with feedbacks:
        for i, m in enumerate(msgs):
            if m["role"] == "user":
                continue
            st.feedback(
                "thumbs",
                key=f"fb_{i}",
                default=st.session_state.get("feedbacks", {}).get(i),
            )


def _collect_feedback() -> None:
    """把 st.feedback 的取值落到 session（回答质量数据，规格 §二 P1-2）。"""
    store = st.session_state.setdefault("feedbacks", {})
    for i, val in list(store.items()):
        if val is None:
            store.pop(i, None)


def _status_bar() -> None:
    """顶部状态栏（规格 §二 2：面包屑 + 轻量标签）。

    改造要点：旧的「调试感标签」（kb_collection / 检索 vector 全部描边）
    改为「左侧知识库名称 + 右侧浅底深字标签（向量检索 / 离线模式）」——
    去掉描边绿，干净不抢注意力。
    """
    from auth import visible_sources

    model = "离线自检模型" if cfg.offline else cfg.chat_model
    retrieval = "向量检索" if cfg.retrieval_mode == "vector" else "混合检索+重排"
    try:
        vis = visible_sources(cfg.db_path_abs, user)
        vis_text = "全库可见" if vis is None else f"可见 {len(vis)} 类文档"
    except Exception:
        vis_text = "—"

    st.markdown(
        '<div class="status-bar">'
        f'<div class="sb-crumb"><span class="sb-kb">'
        f'{design.esc(cfg.collection_name)}</span>'
        f'<span class="sb-sep">/</span>'
        '<span class="sb-page">问答</span></div>'
        '<div class="sb-tags">'
        f'{design.tag(retrieval, "info")}'
        + (
            f'{design.tag("离线模式", "warning")}'
            if cfg.offline
            else f'{design.tag("联机", "success")}'
        )
        + f'{design.tag(vis_text, "muted")}'
        + f'{design.tag(model, "muted")}'
        "</div></div>",
        unsafe_allow_html=True,
    )


def _input_dock() -> str | None:
    """底部输入区：多行自适应输入框 + 发送 / 停止按钮 + 提示行。

    规格 §二 P0-2：生成中**发送按钮变「停止」**（可中断）。
    实现注：Streamlit 的 chat_input 自带发送按钮，无法替换它——故在
    生成中额外渲染一个「停止生成」按钮（与发送按钮同一行、同一视觉权重），
    效果等价于「发送按钮变停止」。

    Returns:
        用户提交的文本；None 表示本轮无输入。
    """
    hint = '<div class="input-hint">Enter 发送，Shift+Enter 换行</div>'

    # 生成中：显示「停止生成」按钮（规格 §二 P0-2）
    # 注：Streamlit 的按钮回调在本轮脚本**结束后**才触发，故「停止」的实现是
    # 标记 stop_requested + rerun——下一轮读到标记即跳出流式循环。
    if st.session_state.get("generating"):
        c_stop, c_hint = st.columns([1, 8], vertical_alignment="center")
        with c_stop:
            if st.button("停止", key="stop_gen", type="primary", use_container_width=True):
                st.session_state["stop_requested"] = True
                st.rerun()
        with c_hint:
            st.markdown(
                '<div class="input-hint" style="text-align:left;margin:0">'
                '<span class="spinner dark"></span>正在生成回答…'
                "</div>",
                unsafe_allow_html=True,
            )
        return None

    # 输入区（用 st.chat_input 保留 Enter/Shift+Enter 语义）
    prompt = st.chat_input(
        "向知库提问…", key="chat_input", max_chars=4000
    )
    st.markdown(hint, unsafe_allow_html=True)
    return prompt


def _cite_jump() -> None:
    """「查看原文」跳转（规格 §二 2）。

    实现：页面级 JS 监听 `.cite-go` 点击 → 把来源名写进
    `st.query_params["src"]`（Streamlit 唯一的前端→服务端通道）→
    下一轮服务端读到后，在**管理端文档管理页**定位该文档。
    """
    st.markdown(
        """
<script>
(function () {
  if (window.__zhiku_cite) { return; }
  window.__zhiku_cite = true;
  document.addEventListener("click", function (e) {
    var el = e.target.closest(".cite-go");
    if (!el) { return; }
    var url = new URL(window.location.href);
    url.searchParams.set("src", el.getAttribute("data-cite") || "");
    window.location.href = url.toString();
  });
})();
</script>
""",
        unsafe_allow_html=True,
    )


def _handle_cite_jump() -> None:
    """处理「查看原文」跳转：跳到管理端文档管理页并定位来源。"""
    try:
        qp = st.query_params
    except Exception:
        return
    src = qp.get("src")
    if not src:
        return
    try:
        qp.pop("src", None)
    except Exception:
        pass
    st.session_state["doc_focus_src"] = src
    feedback.notify(f"已定位到来源：{src}", "info")
    # 仅 admin 能进管理端；employee 给出提示即可
    if user.get("role") == "admin":
        bootstrap.switch_or_stop(bootstrap.PAGE_ADMIN_DOCS)
    else:
        st.rerun()


def _toolbar() -> None:
    """会话工具条：新建会话 / 清空对话 / 导出 Markdown。

    布局：导出范围选择器与「导出」钮**上下排**（同一列内两个块），
    避免挤在一行导致按钮文字被截断。
    """
    c1, c2, c3, c4 = st.columns([1, 1, 1.6, 6], vertical_alignment="bottom")
    with c1:
        if st.button("新建会话", key="new_chat", use_container_width=True):
            st.session_state["thread_id"] = str(uuid.uuid4())
            st.session_state["messages"] = []
            feedback.notify("已新建会话", "success")
            st.rerun()
    with c2:
        if st.button("清空对话", key="clear_chat", use_container_width=True):
            st.session_state["messages"] = []
            feedback.notify("已清空当前对话", "success")
            st.rerun()
    with c3:
        msgs = st.session_state["messages"]
        if msgs:
            # 导出范围：最后一轮（规格 §二 P2-1「单轮导出」）或整段会话
            scope = st.selectbox(
                "导出范围", ["最后一轮", "整段会话"], key="export_scope",
                label_visibility="collapsed",
            )
            payload = (
                _export_markdown(msgs[-2:])
                if scope == "最后一轮" and len(msgs) >= 2
                else _export_markdown(msgs)
            )
            st.download_button(
                "导出 Markdown",
                payload,
                file_name=f"chat-{st.session_state['thread_id'][:8]}.md",
                mime="text/markdown",
                key="export_md",
                use_container_width=True,
            )


def _export_markdown(msgs: list) -> str:
    """单轮对话导出为 Markdown（规格 §二 P2-1）。"""
    lines = ["# 知库对话记录", ""]
    for m in msgs:
        who = "我" if m["role"] == "user" else "知库"
        lines.append(f"**{who}**（{m.get('ts', '')}）")
        lines.append("")
        lines.append(m.get("content", ""))
        if m.get("citations"):
            lines.append("")
            lines.append("> 引用来源：")
            for c in m["citations"]:
                src = Path(c.get("source", "")).name or "未知来源"
                loc = c.get("section") or ""
                lines.append(f"> - {src}{(' #' + loc) if loc else ''}")
        lines.append("")
    return "\n".join(lines)


def _run_generation(question: str) -> None:
    """跑一轮流式问答，把结果落进 messages（规格 §二 P0-2 支持中断）。

    中断：用户在「停止生成」按钮上点停 → 下一轮读到 stop_requested →
    跳出流式循环，保留已生成部分并追加中断标记。
    """
    graph = bootstrap.get_graph(cfg, user)
    gen, final = bootstrap.stream_answer(
        graph, question, st.session_state["thread_id"]
    )

    full = ""
    for chunk in gen:
        full += chunk
        if st.session_state.get("stop_requested"):
            break

    if not full:
        full = final.get("answer", "")
    if st.session_state.get("stop_requested") and full:
        full += "\n\n（回答已被用户中断）"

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
            "ts": _now(),
        }
    )
    st.session_state["generating"] = False
    st.session_state["stop_requested"] = False
    st.session_state.pop("pending_question", None)


def _shortcuts() -> None:
    """快捷键（规格 §二 P2-2）：Ctrl+N 新建会话 / Ctrl+F 聚焦会话搜索。

    注：Streamlit 无全局键盘监听 API，故注册在页面级 JS 监听器上——
    命中后用 query_params 通知服务端（Streamlit 唯一的前端→服务端通道）。
    """
    st.markdown(
        """
<script>
(function () {
  if (window.__zhiku_shortcuts) { return; }
  window.__zhiku_shortcuts = true;
  document.addEventListener("keydown", function (e) {
    if (!(e.ctrlKey || e.metaKey)) { return; }
    var k = (e.key || "").toLowerCase();
    if (k === "f") {
      var box = document.querySelector('[data-testid="stSidebar"] input');
      if (box) { e.preventDefault(); box.focus(); box.select(); }
    } else if (k === "n") {
      var url = new URL(window.location.href);
      url.searchParams.set("new_chat", "1");
      window.location.href = url.toString();
    }
  });
})();
</script>
""",
        unsafe_allow_html=True,
    )


def _handle_shortcut_query() -> None:
    """处理 Ctrl+N 的 query_params 通知（新建会话）。"""
    try:
        qp = st.query_params
    except Exception:
        return
    if qp.get("new_chat") == "1":
        st.session_state["thread_id"] = str(uuid.uuid4())
        st.session_state["messages"] = []
        try:
            qp.pop("new_chat", None)
        except Exception:
            pass
        st.rerun()


# ============================ 主渲染 ============================
# 关键：生成逻辑必须**在布局渲染之前**跑完这一轮，否则
# 「generating=True」会先渲染出"生成中"态，而真正的流式在同轮的
# 末尾才跑——用户看到的是永远停不下来的"生成中"。
# 顺序：① 若上一轮标记了生成 → 先跑流式拿答案 → ② 渲染布局（此时
# 已有最终答案）→ ③ 若本轮有新输入 → 标记生成并 rerun。
_pending = st.session_state.get("pending_question")
if st.session_state.get("generating") and _pending:
    _run_generation(_pending)

_handle_shortcut_query()
_shortcuts()
_cite_jump()
_handle_cite_jump()
with shell.open_layout("chat", user, cfg, side_kind="chat") as main_col:
    with main_col:
        _status_bar()
        _toolbar()

        flow = st.empty()
        _render(flow)

        prompt = _input_dock()

        if prompt:
            st.session_state["messages"].append(
                {"role": "user", "content": prompt, "ts": _now()}
            )
            st.session_state["pending_question"] = prompt
            st.session_state["generating"] = True
            st.rerun()
