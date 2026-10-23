"""模型配置路由（v1.8 StageA，对齐 WeKnora 模型设置页）。

第三方 OpenAI 兼容模型的连接配置 CRUD：GET 全员可读（对话内模型
选择器数据源，api_key 脱敏只回 key_configured）；POST / PATCH / DELETE
仅 admin。对话请求按 model_id 取本表行构建 ChatOpenAI（config.py
build_chat_model_from_config），不改变 .env 全局配置。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (create_model_config, delete_model_config, init_db,
                list_model_configs, update_model_config)

router = APIRouter()


class ModelConfigBody(BaseModel):
    name: str
    base_url: str
    model_name: str
    api_key: str = ""          # PATCH 时空串 = 保留旧 key
    provider: str = "openai-compatible"
    temperature: float | None = None
    is_default: bool = False


@router.get("")
def list_configs(user: dict = Depends(get_current_user)):
    """模型配置列表（脱敏）：对话内选择器与模型管理页共用数据源。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：model_config 表可能尚未建（幂等）
    return list_model_configs(cfg.db_path_abs)


@router.post("")
def create_config(body: ModelConfigBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not body.name.strip() or not body.base_url.strip() or not body.model_name.strip():
        raise HTTPException(400, "name / base_url / model_name 均不能为空")
    return create_model_config(
        cfg.db_path_abs, name=body.name.strip(), base_url=body.base_url.strip(),
        model_name=body.model_name.strip(), api_key=body.api_key,
        provider=body.provider, temperature=body.temperature,
        is_default=body.is_default, creator_id=user["id"],
    )


@router.patch("/{config_id}")
def patch_config(config_id: int, body: ModelConfigBody,
                 user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    ok = update_model_config(
        cfg.db_path_abs, config_id, name=body.name.strip() or None,
        base_url=body.base_url.strip() or None,
        model_name=body.model_name.strip() or None,
        api_key=body.api_key if body.api_key != "" else None,
        temperature=body.temperature, is_default=body.is_default,
    )
    if not ok:
        raise HTTPException(404, "模型配置不存在")
    return {"updated": True}


@router.delete("/{config_id}")
def remove_config(config_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not delete_model_config(cfg.db_path_abs, config_id):
        raise HTTPException(404, "模型配置不存在")
    return {"deleted": True}
