"""模型配置路由（v1.8 StageA，对齐 WeKnora 模型设置页）。

第三方 OpenAI 兼容模型的连接配置 CRUD：GET 全员可读（对话内模型
选择器数据源，api_key 脱敏只回 key_configured）；POST / PATCH / DELETE
仅 admin。对话请求按 model_id 取本表行构建 ChatOpenAI（config.py
build_chat_model_from_config），不改变 .env 全局配置。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (create_model_config, delete_model_config, get_model_config,
                init_db, list_model_configs, update_model_config)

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


class TestBody(BaseModel):
    base_url: str
    model_name: str
    api_key: str = ""       # 空 = 按 config_id 取已存 key（测试已保存配置）
    config_id: int | None = None
    temperature: float | None = None


@router.post("/test")
def test_connection(body: TestBody, user: dict = Depends(require_admin)):
    """连通性测试（v1.8 收口）：按给定配置真实调一次 /chat/completions。

    base_url 404 时自动补 /v1 重试一次（OpenAI 兼容网关的通用约定），
    命中则在结果中提示规范格式；任何失败 502 带原因（超时/鉴权/模型名）。
    """
    import time

    from openai import OpenAI

    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    base = body.base_url.strip().rstrip("/")
    api_key = body.api_key
    if not api_key and body.config_id is not None:
        row = get_model_config(cfg.db_path_abs, body.config_id)
        api_key = (row or {}).get("api_key") or ""
    key = api_key or "EMPTY"

    def _call(client: "OpenAI"):
        started = time.time()
        resp = client.chat.completions.create(
            model=body.model_name.strip(),
            messages=[{"role": "user", "content": "连接测试，请回复：连接成功"}],
            max_tokens=32, temperature=0,
        )
        ms = int((time.time() - started) * 1000)
        reply = (resp.choices[0].message.content or "").strip()
        return ms, reply[:80]

    client = OpenAI(api_key=key, base_url=base, timeout=25, max_retries=0)
    try:
        ms, reply = _call(client)
        return {"ok": True, "latency_ms": ms, "reply": reply, "base_url": base}
    except Exception as e:  # noqa: BLE001 —— 第三方网关错误形态各异，统一归口
        msg = str(e)
        if not base.endswith("/v1") and ("404" in msg or "Not Found" in msg or "405" in msg):
            base2 = base + "/v1"
            try:
                client2 = OpenAI(api_key=key, base_url=base2, timeout=25, max_retries=0)
                ms, reply = _call(client2)
                return {"ok": True, "latency_ms": ms, "reply": reply, "base_url": base2,
                        "hint": f"原地址 404，已自动改用 {base2} 测试成功——建议按此格式填写"}
            except Exception as e2:  # noqa: BLE001
                raise HTTPException(502, f"补 /v1 重试仍失败：{str(e2)[:300]}") from e2
        raise HTTPException(502, f"连接失败：{msg[:300]}") from e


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
