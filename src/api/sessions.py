"""会话路由（v1.1 演进，LLD §1.10.4）。

`GET /api/sessions` 会话列表（非 admin 仅本人，user_id 过滤）；
`GET /api/sessions/{id}/history` 单会话逐轮明细（含拒答标记与引用）；
非 admin 仅能读取本人会话，越权一律 404（不泄露会话是否存在）。
"""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_cfg, get_current_user
from db import get_history, get_session_user, list_sessions

router = APIRouter()


@router.get("")
def sessions(limit: int = 20, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    user_id = user["id"] if user["role"] != "admin" else None
    # limit 供会话列表页一次拉全（如 limit=500），默认 20
    return list_sessions(cfg.db_path_abs, user_id=user_id, limit=max(1, min(limit, 500)))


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
