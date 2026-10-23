"""产物路由（v1.6 新增，对齐 WeKnora「知识产物」）。

`GET /api/artifacts`：聚合问答中引用过的知识产物。
数据从 qa_record.citations 派生（不建新表）：按引用 source 聚合，
统计引用次数 / 片段数 / 最近引用时间 / 来源会话。admin 全量，员工仅本人。
"""

from fastapi import APIRouter, Depends

from api.deps import get_cfg, get_current_user
from db import list_artifacts

router = APIRouter()


@router.get("")
def artifacts(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    user_id = user["id"] if user["role"] != "admin" else None
    return list_artifacts(cfg.db_path_abs, user_id=user_id)
