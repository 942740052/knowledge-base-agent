"""会话路由（v1.1 演进，LLD §1.10.4）。

`GET /api/sessions` 会话列表（非 admin 仅本人，user_id 过滤）；
`GET /api/sessions/{id}/history` 单会话逐轮明细（含拒答标记与引用）。
"""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_cfg, get_current_user
from db import get_history, list_sessions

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
    rows = get_history(cfg.db_path_abs, session_id)
    if not rows:
        raise HTTPException(404, "会话不存在或无问答记录")
    return rows
