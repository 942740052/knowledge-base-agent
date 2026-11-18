"""会话路由（v1.1 演进，LLD §1.10.4）。

`GET /api/sessions` 会话列表（非 admin 仅本人，user_id 过滤）；
`GET /api/sessions/{id}/history` 单会话逐轮明细（含拒答标记与引用）；
非 admin 仅能读取本人会话，越权一律 404（不泄露会话是否存在）。
v1.10.0 追加：`POST /{id}/fork` 会话分叉（对齐 WeKnora session_fork）、
`GET /search` 问答内容搜索（对齐 WeKnora messages/search）。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from db import (
    SESSION_TITLE_LEN,
    delete_session,
    fork_session,
    get_history,
    get_session_user,
    list_sessions,
    rename_session,
    search_qa_records,
    set_qa_feedback,
    set_session_pinned,
    strip_pin,
)

router = APIRouter()


@router.get("")
def sessions(limit: int = 20, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    user_id = user["id"] if user["role"] != "admin" else None
    # limit 供会话列表页一次拉全（如 limit=500），默认 20
    return list_sessions(cfg.db_path_abs, user_id=user_id, limit=max(1, min(limit, 500)))


@router.get("/search")
def search(q: str = "", user: dict = Depends(get_current_user)):
    """问答内容搜索（v1.10.0）：question/answer 关键词匹配，按时间倒序。

    非 admin 仅搜本人问答；空关键词 400（前端输入框 Enter 触发）。
    """
    query = (q or "").strip()
    if not query:
        raise HTTPException(400, "搜索词不能为空")
    cfg = get_cfg()
    user_id = user["id"] if user["role"] != "admin" else None
    return search_qa_records(cfg.db_path_abs, user_id, query)


@router.get("/{session_id}/history")
def history(session_id: str, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    owner = get_session_user(cfg.db_path_abs, session_id)
    # v1.9.7 归属校验：列表已按用户过滤，明细此前只按 id 查——员工可猜
    # thread_id 读到他人问答。admin 保留全量查看，普通用户越权按 404 处理。
    if owner is None or (user["role"] != "admin" and owner != user["id"]):
        raise HTTPException(404, "会话不存在或无问答记录")
    rows = get_history(cfg.db_path_abs, session_id)
    if not rows:
        raise HTTPException(404, "会话不存在或无问答记录")
    return rows


class RenameBody(BaseModel):
    title: str


def _owned_or_404(cfg, session_id: str, user: dict) -> None:
    """归属闸（v1.18.3 会话管理）：admin 全量 / 他人 404（同 history 口径）。"""
    owner = get_session_user(cfg.db_path_abs, session_id)
    if owner is None or (user["role"] != "admin" and owner != user["id"]):
        raise HTTPException(404, "会话不存在")


@router.patch("/{session_id}/title")
def rename(session_id: str, body: RenameBody,
           user: dict = Depends(get_current_user)):
    """重命名会话（v1.18.3，db.rename_session v0.6.0 遗留收尾）。"""
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "标题不能为空")
    cfg = get_cfg()
    _owned_or_404(cfg, session_id, user)
    if not rename_session(cfg.db_path_abs, session_id, title[:SESSION_TITLE_LEN * 2]):
        raise HTTPException(404, "会话不存在")
    return {"renamed": True}


@router.post("/{session_id}/pin")
def pin(session_id: str, pinned: bool = True,
        user: dict = Depends(get_current_user)):
    """置顶 / 取消置顶（v1.18.3，db.set_session_pinned v0.6.0 遗留收尾）。"""
    cfg = get_cfg()
    _owned_or_404(cfg, session_id, user)
    if not set_session_pinned(cfg.db_path_abs, session_id, pinned):
        raise HTTPException(404, "会话不存在")
    return {"pinned": pinned}


@router.delete("/{session_id}")
def remove(session_id: str, user: dict = Depends(get_current_user)):
    """删除会话及问答记录（v1.18.3，db.delete_session v0.6.0 遗留收尾）。"""
    cfg = get_cfg()
    _owned_or_404(cfg, session_id, user)
    deleted = delete_session(cfg.db_path_abs, session_id)
    if not deleted:
        raise HTTPException(404, "会话不存在")
    return {"deleted": True}


class FeedbackBody(BaseModel):
    question: str
    value: int  # 1 有用 / -1 无效 / 0 取消


@router.post("/{session_id}/feedback")
def feedback(session_id: str, body: FeedbackBody,
             user: dict = Depends(get_current_user)):
    """回答反馈（v1.18.1，对齐 WeKnora 点赞/踩）：按 (会话, 问题文本) 定位。

    归属校验同 history（越权 404 不泄露存在性）；value 越界 400。
    """
    if body.value not in (1, -1, 0):
        raise HTTPException(400, "value 仅支持 1 / -1 / 0")
    cfg = get_cfg()
    owner = get_session_user(cfg.db_path_abs, session_id)
    if owner is None or (user["role"] != "admin" and owner != user["id"]):
        raise HTTPException(404, "会话不存在")
    if not set_qa_feedback(cfg.db_path_abs, session_id,
                           body.question.strip(), body.value):
        raise HTTPException(404, "未找到该问题的回答记录")
    return {"ok": True, "value": body.value or None}


class ForkBody(BaseModel):
    turns: int | None = None  # 复制前 N 轮；None = 全部


@router.post("/{session_id}/fork")
def fork(session_id: str, body: ForkBody, user: dict = Depends(get_current_user)):
    """会话分叉（v1.10.0，对齐 WeKnora session_fork）：复制问答历史为新会话。

    - 归属校验同 history（越权/不存在 404，不泄露存在性）；
    - turns 非法（<1 或大于总轮数）→ 400；
    - 新会话归属**分叉者**（admin 分叉他人会话时副本归 admin，续聊才可见）；
    - 多轮上下文不在本接口预写检查点：分叉会话首轮对话时由 chat 链路
      检测「检查点无历史但 qa_record 有轮次」自动播种（见 api/chat.py），
      服务重启也不丢失该语义（可从 qa_record 重推导）。
    """
    cfg = get_cfg()
    owner = get_session_user(cfg.db_path_abs, session_id)
    if owner is None or (user["role"] != "admin" and owner != user["id"]):
        raise HTTPException(404, "会话不存在或无问答记录")
    history = get_history(cfg.db_path_abs, session_id)
    if not history:
        raise HTTPException(404, "会话不存在或无问答记录")
    turns = body.turns
    if turns is not None and (isinstance(turns, bool) or not isinstance(turns, int)
                              or turns < 1 or turns > len(history)):
        raise HTTPException(400, f"turns 需为 1-{len(history)} 的整数")
    # 源标题加「（分支）」后缀；置顶标记不带入（新会话从列表尾部重新开始）
    from db import get_session_title_raw
    src_title = get_session_title_raw(cfg.db_path_abs, session_id) or ""
    base = strip_pin(src_title).strip() or "未命名会话"
    new_title = f"{base[:SESSION_TITLE_LEN]}（分支）"
    result = fork_session(cfg.db_path_abs, session_id, turns, new_title,
                          owner_user_id=user["id"])
    if result is None:  # 理论不可达（上方已 404），防御性兜底
        raise HTTPException(404, "会话不存在或无问答记录")
    new_id, copied = result
    return {"session_id": new_id, "title": new_title, "copied_turns": copied}
