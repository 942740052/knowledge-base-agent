"""通知中心路由（v1.12.0，对齐 WeKnora notifications）。

生产方：自动化执行完成/失败（scheduler.run_one）、入库任务收口
（docs.py 上传/重索引）。本人口径；逐用户落行，无广播歧义。
"""

from fastapi import APIRouter, Depends, HTTPException

from api.deps import get_cfg, get_current_user
from db import (
    init_db,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    unread_notification_count,
)

router = APIRouter()


@router.get("")
def my_notifications(user: dict = Depends(get_current_user)):
    """本人通知：{unread: 未读数, items: [未读优先 → 时间倒序]}。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：notification 表幂等补齐
    return {
        "unread": unread_notification_count(cfg.db_path_abs, user["id"]),
        "items": list_notifications(cfg.db_path_abs, user["id"]),
    }


@router.post("/read-all")
def read_all(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    return {"marked": mark_all_notifications_read(cfg.db_path_abs, user["id"])}


@router.post("/{notification_id}/read")
def read_one(notification_id: int, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not mark_notification_read(cfg.db_path_abs, notification_id, user["id"]):
        raise HTTPException(404, "通知不存在")
    return {"read": True}
