"""智能体路由（v1.8 StageB，对齐 WeKnora 智能体管理）。

内置 4 个种子智能体（快速问答/深度推理/知识库问答/数据分析师，db.py
seed_builtin_agents 启动时幂等落库）+ 自定义智能体 CRUD：
GET 全员可读（智能体页与对话内选择器共用数据源）；POST / PATCH /
DELETE 仅 admin；内置行禁止删除（数据层 is_builtin 保护，转 400）、
允许改 prompt 等字段。对话请求按 agent_id 取行注入 prompt 并收窄
bindings 检索范围（agent/graph.py build_graph）。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (create_agent, delete_agent, get_agent, init_db, list_agents,
                seed_builtin_agents, update_agent)

router = APIRouter()


class AgentBody(BaseModel):
    name: str
    description: str = ""
    icon: str = "bot"
    prompt: str = ""
    bindings: list[str] = []   # 文档 source 列表，空 = 不限定检索范围


@router.get("")
def list_all(user: dict = Depends(get_current_user)):
    """智能体列表（内置在前）：智能体页与对话内选择器共用数据源。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：agent 表可能尚未建（幂等）
    seed_builtin_agents(cfg.db_path_abs)  # 幂等：保证空库/升级后也有内置行
    return list_agents(cfg.db_path_abs)


@router.post("")
def create(body: AgentBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not body.name.strip():
        raise HTTPException(400, "name 不能为空")
    return create_agent(
        cfg.db_path_abs, name=body.name.strip(),
        description=body.description.strip(), icon=body.icon,
        prompt=body.prompt, bindings=body.bindings, creator_id=user["id"],
    )


@router.patch("/{agent_id}")
def patch(agent_id: int, body: AgentBody, user: dict = Depends(require_admin)):
    """更新智能体：内置行允许改（对齐 WeKnora「内置可编辑不可删」）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_agent(cfg.db_path_abs, agent_id) is None:
        raise HTTPException(404, "智能体不存在")
    update_agent(
        cfg.db_path_abs, agent_id, name=body.name.strip() or None,
        description=body.description, icon=body.icon,
        prompt=body.prompt, bindings=body.bindings,
    )
    return {"updated": True}


@router.delete("/{agent_id}")
def remove(agent_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_agent(cfg.db_path_abs, agent_id)
    if row is None:
        raise HTTPException(404, "智能体不存在")
    if row["is_builtin"]:
        raise HTTPException(400, "内置智能体不可删除")
    delete_agent(cfg.db_path_abs, agent_id)
    return {"deleted": True}
