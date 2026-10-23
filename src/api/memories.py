"""用户长期记忆路由（v1.7 Stage3，对齐 WeKnora 记忆确认流）。

Agent 的 memory_node 抽取产出 pending 记忆（graph.py），本模块供个人中心
管理：列表 / 确认 / 驳回 / 编辑 / 删除，全部按当前登录用户隔离（越权 404）。
确认后的记忆注入 kb_node → build_prompt（qa/prompt.py）。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from db import delete_memory, list_memories, update_memory

router = APIRouter()


class MemoryBody(BaseModel):
    content: str | None = None
    status: str | None = None


@router.get("")
def my_memories(status: str | None = None, user: dict = Depends(get_current_user)):
    """当前用户记忆列表：?status=pending/confirmed/rejected 过滤可选。"""
    cfg = get_cfg()
    return list_memories(cfg.db_path_abs, user["id"], status=status)


@router.post("/{memory_id}/confirm")
def confirm_memory(memory_id: int, user: dict = Depends(get_current_user)):
    """确认记忆（v1.7）：pending → confirmed，确认后注入后续问答提示词。"""
    cfg = get_cfg()
    if not update_memory(cfg.db_path_abs, memory_id, user["id"], status="confirmed"):
        raise HTTPException(404, "记忆不存在或不可确认")
    return {"updated": True}


@router.patch("/{memory_id}")
def patch_memory(memory_id: int, body: MemoryBody, user: dict = Depends(get_current_user)):
    """编辑内容 / 流转状态（confirmed/rejected）：一处端点共用。"""
    cfg = get_cfg()
    ok = update_memory(cfg.db_path_abs, memory_id, user["id"],
                       content=body.content, status=body.status)
    if not ok:
        raise HTTPException(404, "记忆不存在或参数无效")
    return {"updated": True}


@router.delete("/{memory_id}")
def remove_memory(memory_id: int, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    if not delete_memory(cfg.db_path_abs, memory_id, user["id"]):
        raise HTTPException(404, "记忆不存在")
    return {"deleted": True}
