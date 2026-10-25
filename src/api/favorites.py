"""会话收藏路由（v1.12.0，对齐 WeKnora user/favorites）。

v1.12 口径：仅会话收藏（target_type 预留扩展）；employee 仅可收藏
本人会话（越权按 404 处理，不泄露会话存在性）；重复收藏幂等。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from db import (
    add_favorite,
    get_session_user,
    init_db,
    list_favorites,
    remove_favorite,
)

router = APIRouter()


class FavoriteBody(BaseModel):
    target_type: str = "session"
    target_id: str = ""


@router.get("")
def my_favorites(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：favorite 表幂等补齐
    return list_favorites(cfg.db_path_abs, user["id"])


@router.post("")
def add(body: FavoriteBody, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if body.target_type != "session":
        raise HTTPException(400, "仅支持会话收藏")
    target_id = (body.target_id or "").strip()
    if not target_id:
        raise HTTPException(400, "target_id 不能为空")
    # 会话存在且本人可见：employee 收藏他人会话按 404（不泄露存在性）
    owner = get_session_user(cfg.db_path_abs, target_id)
    if owner is None or (user["role"] != "admin" and owner != user["id"]):
        raise HTTPException(404, "会话不存在")
    fav_id, created = add_favorite(cfg.db_path_abs, user["id"], target_id)
    return {"id": fav_id, "created": created}


@router.delete("/{favorite_id}")
def remove(favorite_id: int, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not remove_favorite(cfg.db_path_abs, user["id"], favorite_id):
        raise HTTPException(404, "收藏不存在")
    return {"deleted": True}
