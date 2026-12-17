"""模型目录路由（v1.7 Stage3，对齐 WeKnora 模型设置页）。

只读暴露当前生效的对话 / 向量 / 重排模型与接入点；API 密钥只回是否已配置
（布尔），绝不回显明文。修改配置走 .env（页面明示），不做热更新。
"""

from fastapi import APIRouter, Depends

from api.deps import get_cfg, get_current_user
from db import init_db, list_model_configs

router = APIRouter()


@router.get("")
def model_catalog(user: dict = Depends(get_current_user)):
    """模型目录（只读）：密钥仅回 bool（key_configured），不泄露明文。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：model_config 表可能尚未建（幂等）
    return {
        "offline": cfg.offline,
        "chat": {
            "model": cfg.chat_model,
            "base_url": cfg.chat_endpoint,
            "temperature": cfg.chat_temperature,
            "key_configured": bool(cfg.chat_credential),
            "free": cfg.free_chat and not cfg.offline,
        },
        "embed": {
            "model": cfg.embed_model,
            "base_url": cfg.siliconflow_base_url,
            "key_configured": bool(cfg.siliconflow_api_key),
        },
        "rerank": {
            "model": cfg.rerank_model,
            "base_url": cfg.siliconflow_base_url,
            "key_configured": bool(cfg.siliconflow_api_key),
        },
        "retrieval": {
            "mode": cfg.retrieval_mode,
            "top_k": cfg.top_k,
            "chunk_size": cfg.chunk_size,
            "chunk_overlap": cfg.chunk_overlap,
            "refuse_threshold": cfg.effective_refuse_threshold,
        },
        # v1.8 StageA：第三方模型配置列表（脱敏），对话内选择器数据源
        # v1.43.0 视角过滤：admin 全量；员工见公共行 + 本人私有行
        "configs": list_model_configs(
            cfg.db_path_abs, owner_id=None if user["role"] == "admin" else user["id"]),
    }
