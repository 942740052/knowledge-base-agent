"""会话列表页（FR-033 会话列表 / FR-014 历史，v0.6.0 企业级改版）。

Trae/企业级风格：页面标题 + 面板化会话容器（续聊 / 历史明细）+
按时间分组 + 搜索。侧栏由 shell 统一渲染（问答区 / 管理区分组）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

from db import get_history, list_sessions  # noqa: E402

# FR-028：非 admin 仅见本人会话（user_id 过滤）；admin 全量
user_id = user["id"] if user["role"] != "admin" else None
rows = list_sessions(cfg.db_path_abs, user_id=user_id)

with shell.open_layout("sessions", user, cfg, side_kind="chat") as main_col:
    with main_col:
        st.markdown(
            '<div class="pg-title">会话列表</div>'
            '<div class="pg-sub">历史问答记录，可查看明细或继续对话</div>'
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        if not rows:
            # 空状态：插画 + 引导文案 + 操作按钮（规格 §三 3）
            st.markdown(
                '<div class="card"><div class="empty-state" '
                'style="padding:48px 20px">'
                f'<div class="es-art" style="color:var(--text3)">'
                f"{design.empty_art('chat')}</div>"
                '<div class="es-title">暂无会话记录</div>'
                '<div class="es-sub">去问答页提第一个问题，会话会自动保存在这里</div>'
                "</div></div>",
                unsafe_allow_html=True,
            )
            if st.button("去问答页", key="go_chat", type="primary"):
                bootstrap.switch_or_stop(bootstrap.PAGE_CHAT)
        else:
            # 按时间分组（今天 / 昨天 / 更早）
            groups: dict[str, list] = {}
            for r in rows:
                groups.setdefault(
                    bootstrap.session_group_label(r.get("updated_at", "")), []
                ).append(r)

            for group, items in groups.items():
                st.markdown(
                    f'<div class="pg-sub" style="margin:20px 0 8px">'
                    f'{design.esc(group)}</div>',
                    unsafe_allow_html=True,
                )
                for r in items:
                    title = r["title"] or "（无标题）"
                    with st.container(border=True):
                        c1, c2 = st.columns([4, 1], vertical_alignment="center")
                        with c1:
                            st.markdown(
                                f'<div class="cell-name">{design.esc(title)}</div>'
                                f'<div class="cell-aux">'
                                f'{design.esc(r["id"][:8])} · {r["turns"]} 轮 · '
                                f'{design.esc(r["updated_at"])}</div>',
                                unsafe_allow_html=True,
                            )
                        with c2:
                            if st.button(
                                "续聊", key=f"cont_{r['id']}", use_container_width=True
                            ):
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
