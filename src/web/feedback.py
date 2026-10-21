"""操作反馈与确认（v0.7.0 规格 §三 1）。

提供两类企业级反馈能力：
- **Toast**：右上角浮层提示（成功 / 失败 / 警告），不打断用户操作流；
- **危险操作二次确认**：删除文档 / 批量删除 / 改角色等，先弹确认框。

**实现说明**：Streamlit 没有全局 Toast 组件——用「session 暂存 + 页面顶部
渲染」模拟：业务代码调 `notify("已删除", "success")` 写入 session，
页面在下一轮渲染时把待发 Toast 画成固定定位的浮层并清空队列。
"""

import streamlit as st


def notify(message: str, kind: str = "success") -> None:
    """登记一条 Toast 提示（下一轮渲染时显示在右上角）。

    Args:
        message: 提示文案。
        kind: success / error / warn / info。
    """
    queue = st.session_state.setdefault("toast_queue", [])
    queue.append({"message": message, "kind": kind})


def render_toasts() -> None:
    """渲染待发 Toast（固定右上角浮层），并清空队列。"""
    queue = st.session_state.get("toast_queue") or []
    if not queue:
        return
    st.session_state["toast_queue"] = []
    html = '<div class="toast-wrap">'
    for t in queue:
        kind = t.get("kind", "success")
        html += (
            f'<div class="toast {kind}"><span class="t-dot"></span>'
            f'{t.get("message", "")}</div>'
        )
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


def _on_cancel() -> None:
    """「取消」回调：清掉请求标记。

    用 `on_click` 回调而非 `if st.button(...) + st.rerun()`——
    回调在脚本重跑**之前**执行，不需要手动 rerun，
    且在 dialog（弹窗）场景下行为稳定（v0.7.0 实测坑：
    dialog 里的 `st.rerun()` 在 AppTest 下不生效，按钮点了没反应）。
    """
    st.session_state.pop("_confirm_req", None)
    st.session_state["_confirm_result"] = False


def _on_confirm() -> None:
    """「确认」回调。

    注：结果写 `_confirm_result` 而非 `_confirm_ok`——
    `_confirm_ok` 是按钮的 widget key，Streamlit 禁止往
    widget key 对应的 session_state 槽位写值
    （StreamlitValueAssignmentNotAllowedError）。
    """
    st.session_state["_confirm_result"] = True
    st.session_state.pop("_confirm_req", None)


@st.dialog("请确认操作", width="small")
def confirm_dialog(
    title: str,
    detail: str,
    confirm_label: str = "确认",
    danger: bool = True,
) -> None:
    """危险操作二次确认弹窗（规格 §三 1）。

    用法：业务代码设 `st.session_state["_confirm_req"] = {...}` 后 `st.rerun()`，
    页面检测到该标记就调本函数；用户在弹窗里点「确认」时，
    `st.session_state["_confirm_result"] = True`，业务代码据此执行。

    Args:
        title: 弹窗标题。
        detail: 补充说明（会带 HTML 渲染，调用方自行转义）。
        confirm_label: 确认按钮文案。
        danger: True 用危险色（红）确认按钮。
    """
    st.markdown(
        f'<div class="pg-title" style="margin-bottom:8px">{title}</div>'
        f'<div class="pg-body" style="color:var(--text2)">{detail}</div>',
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        st.button(
            "取消", key="_confirm_cancel", use_container_width=True,
            on_click=_on_cancel,
        )
    with c2:
        st.button(
            confirm_label,
            key="_confirm_ok",
            type="primary",
            use_container_width=True,
            on_click=_on_confirm,
        )


def request_confirm(
    title: str,
    detail: str,
    confirm_label: str = "确认",
    danger: bool = True,
) -> None:
    """请求二次确认（业务侧调用）。

    写 session 标记并 rerun，页面下一轮检测到标记即弹确认框。

    **幂等保护**：若已有待确认请求则**不重复 rerun**——否则在「无条件调用」
    的场景（如 fragment 局部重跑）会陷入 rerun 死循环
    （v0.7.0 实测坑：AppTest 直接报 RuntimeError）。
    """
    if st.session_state.get("_confirm_req"):
        return  # 已有待确认请求，等用户处理
    st.session_state["_confirm_req"] = {
        "title": title,
        "detail": detail,
        "label": confirm_label,
        "danger": danger,
    }
    st.rerun()


def consume_confirm() -> bool:
    """检查并消费确认结果。返回 True = 用户已确认。"""
    if st.session_state.get("_confirm_result"):
        st.session_state["_confirm_result"] = False
        st.session_state.pop("_confirm_req", None)
        return True
    return False


def maybe_dialog() -> None:
    """页面侧调用：若有待确认请求则弹确认框（应在页面顶部调用）。"""
    req = st.session_state.get("_confirm_req")
    if req and not st.session_state.get("_confirm_result"):
        confirm_dialog(
            req.get("title", "请确认操作"),
            req.get("detail", ""),
            req.get("label", "确认"),
            req.get("danger", True),
        )
