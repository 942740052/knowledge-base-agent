"""技能注册路由（v1.19.4）：技能目录查询 + 管理员自定义技能增删改。

- GET /api/skills：内置（agent/skills.py）+ 自定义（db skill 表）合并目录；
- POST/PATCH/DELETE：仅管理员，且只作用于自定义技能（内置随版本演进，
  不可改删——保证产品基线能力不被误清）。
自定义技能与内置技能同构（id/name/desc/prompt），在智能体编辑抽屉的
「技能」分区一起勾选，build_skill_prompt 统一注入提示词。
"""

import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import create_custom_skill, delete_custom_skill, list_custom_skills

router = APIRouter()

_SKILL_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")


class SkillBody(BaseModel):
    skill_id: str = ""
    name: str = ""
    desc: str = ""
    prompt: str = ""


def _validate(body: SkillBody, exclude: str | None = None, cfg=None) -> str:
    sid = body.skill_id.strip()
    name = body.name.strip()
    prompt = body.prompt.strip()
    if not _SKILL_ID_RE.match(sid):
        raise HTTPException(400, "技能标识需为 2~32 位小写字母/数字/下划线，且以字母开头")
    if not name:
        raise HTTPException(400, "技能名称不能为空")
    if not prompt:
        raise HTTPException(400, "技能提示词不能为空")
    from agent.skills import list_all_skills

    taken = {s["id"] for s in list_all_skills(cfg.db_path_abs) if s["id"] != exclude}
    if sid in taken:
        raise HTTPException(400, f"技能标识「{sid}」已存在（内置或自定义）")
    return sid, name, prompt


@router.get("")
def list_skills(user: dict = Depends(get_current_user)):
    """技能目录（内置 + 自定义，builtin 标记区分）。"""
    cfg = get_cfg()
    from agent.skills import list_all_skills

    return list_all_skills(cfg.db_path_abs)


@router.post("")
def create(body: SkillBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    sid, name, prompt = _validate(body, cfg=cfg)
    try:
        row = create_custom_skill(cfg.db_path_abs, sid, name, body.desc.strip(), prompt)
    except Exception as e:  # noqa: BLE001 —— UNIQUE 冲突转 400
        raise HTTPException(400, f"技能标识「{sid}」已存在") from e
    return {**row, "builtin": False}


@router.patch("/{skill_id}")
def patch(skill_id: str, body: SkillBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    customs = {s["skill_id"]: s for s in list_custom_skills(cfg.db_path_abs)}
    if skill_id not in customs:
        raise HTTPException(404, "自定义技能不存在（内置技能不可编辑）")
    sid, name, prompt = _validate(body, exclude=skill_id, cfg=cfg)
    from db import update_custom_skill

    row = update_custom_skill(cfg.db_path_abs, skill_id, sid, name, body.desc.strip(), prompt)
    return {**row, "builtin": False}


@router.delete("/{skill_id}")
def remove(skill_id: str, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    from agent.skills import list_all_skills

    if any(s["id"] == skill_id and s.get("builtin") for s in list_all_skills(cfg.db_path_abs)):
        raise HTTPException(400, "内置技能不可删除")
    if not delete_custom_skill(cfg.db_path_abs, skill_id):
        raise HTTPException(404, "自定义技能不存在")
    return {"ok": True}
