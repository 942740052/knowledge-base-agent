"""模型配置路由（v1.8 StageA，对齐 WeKnora 模型设置页）。

第三方 OpenAI 兼容模型的连接配置 CRUD：GET 全员可读（对话内模型
选择器数据源，api_key 脱敏只回 key_configured）。

v1.43.0 员工端模型归属：员工（employee）可创建自己的私有模型并在
对话中使用；列表按视角过滤（admin 全量，员工见公共行 + 本人行）；
改/删仅 admin 或 owner；「设为默认」仅 admin；对话链路按 model_id
取本表行构建 ChatOpenAI（config.py build_chat_model_from_config），
不改变 .env 全局配置。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (create_model_config, delete_model_config, get_default_model_config,
                get_model_config, init_db, list_model_configs, update_model_config)

router = APIRouter()

_CTRL_CHARS = {chr(i) for i in range(32)}


def _is_admin(user: dict) -> bool:
    return user.get("role") == "admin"


def _view_owner_id(user: dict) -> int | None:
    """视角过滤参数：admin 传 None（全量），员工传本人 id。"""
    return None if _is_admin(user) else user["id"]


def _can_view(row: dict | None, user: dict) -> bool:
    """v1.43.0 可见性判定：admin 全量；员工可见公共行与本人私有行。"""
    if row is None:
        return False
    if _is_admin(user):
        return True
    return row.get("owner_id") in (None, user.get("id"))


def _clean_text(label: str, value: str, max_len: int = 200) -> str:
    """字段清洗 + 乱码拦截（v1.8.5）。

    `?` 是编码损坏的典型特征：非 UTF-8 客户端（如 PowerShell 默认编码）
    写中文时每个汉字会被替换成一个问号，落库后就是「DeepSeek ??」。
    名称 / 模型名出现问号一律拒绝，避免脏数据再次入库。
    """
    v = (value or "").strip()
    if not v:
        raise HTTPException(400, f"{label} 不能为空")
    if "?" in v:
        raise HTTPException(
            400, f"{label}包含「?」，疑似编码损坏（中文被替换为问号），请重新输入")
    if any(ch in _CTRL_CHARS for ch in v):
        raise HTTPException(400, f"{label}包含不可见控制字符")
    if len(v) > max_len:
        raise HTTPException(400, f"{label}长度不能超过 {max_len} 字符")
    return v


def _clean_base_url(value: str) -> str:
    v = (value or "").strip().rstrip("/")
    if not v:
        raise HTTPException(400, "base_url 不能为空")
    if not v.startswith(("http://", "https://")):
        raise HTTPException(400, "base_url 必须以 http:// 或 https:// 开头")
    if any(ch.isspace() for ch in v):
        raise HTTPException(400, "base_url 不能包含空白字符")
    return v


def _clean_api_key(value: str) -> str:
    """密钥清洗：首尾空白去掉；内部空白多为误粘贴（换行/空格），直接拒绝。"""
    v = (value or "").strip()
    if v and any(ch.isspace() for ch in v):
        raise HTTPException(400, "api_key 不能包含空白字符（检查是否误粘贴了空格或换行）")
    return v


def _clean_provider(value: str | None) -> str:
    """v1.44.0 provider 宽松校验：strip + ≤32 截断 + 空值回落默认标识。

    provider 只是前端展示/分组用的标识符（不入对话链路），不做硬拒绝，
    脏值截断落库即可；编辑端点不更新 provider，无需在此处理。
    """
    return (value or "").strip()[:32] or "openai-compatible"


def _resolve_effective(cfg, row: dict | None) -> dict:
    """生效模型解析（v1.8.5）：与 chat.py 的优先级链同口径。

    对话模型优先级：显式 model_id → 智能体专属 → DB 默认行 → .env。
    这里只解析「未显式指定时」的最终来源，并把隐患变成可读告警：
    默认行缺密钥、无默认行且 .env 无密钥（此时对话必然失败）。
    """
    env = {
        "model": cfg.chat_model,
        "base_url": cfg.deepseek_base_url,
        "key_configured": bool(cfg.deepseek_api_key),
    }
    if getattr(cfg, "offline", False):
        return {"source": "offline", "config": None, "env": env, "warnings": []}
    if row:
        config = {
            "id": row["id"],
            "name": row["name"],
            "model_name": row["model_name"],
            "base_url": row["base_url"],
            "key_configured": bool(row.get("api_key")),
        }
        warnings = [] if config["key_configured"] else [
            "默认模型未配置 API Key，对话调用会失败——请编辑该配置补全密钥"]
        return {"source": "db", "config": config, "env": env,
                "warnings": warnings}
    if not env["key_configured"]:
        return {"source": "none", "config": None, "env": env, "warnings": [
            "未设置默认模型，且 .env / 环境变量未配置 DEEPSEEK_API_KEY，"
            "对话将无法调用模型"]}
    return {"source": "env", "config": None, "env": env, "warnings": []}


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
    """模型配置列表（脱敏）：对话内选择器与模型管理页共用数据源。

    v1.43.0 视角过滤：admin 全量；员工只见公共行 + 本人私有行。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：model_config 表可能尚未建（幂等）
    return list_model_configs(cfg.db_path_abs, owner_id=_view_owner_id(user))


@router.get("/effective")
def effective(user: dict = Depends(get_current_user)):
    """当前实际生效的对话模型（v1.8.5）：来源 DB 默认行 / .env / 离线。

    只回 base_url、model_name 与 key_configured，不回显密钥；warnings 供
    前端直接提示（如默认行缺 Key、无默认行且无 .env 密钥）。
    v1.43.0：默认行按视角解析——员工视角下默认行为他人私有行时视为
    无默认行（回退 .env）。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：model_config 表可能尚未建（幂等）
    return _resolve_effective(
        cfg, get_default_model_config(cfg.db_path_abs, owner_id=_view_owner_id(user)))


@router.post("")
def create_config(body: ModelConfigBody, user: dict = Depends(get_current_user)):
    """新建模型配置（v1.43.0 开放全员）。

    admin：owner_id=NULL（公共），is_default 按 body（可设为全局默认）。
    employee：强制 owner_id=本人（私有），is_default 忽略（固定 False，
    默认模型仅 admin 可定）。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    name = _clean_text("name", body.name)
    base_url = _clean_base_url(body.base_url)
    model_name = _clean_text("model_name", body.model_name, max_len=120)
    api_key = _clean_api_key(body.api_key)
    admin = _is_admin(user)
    return create_model_config(
        cfg.db_path_abs, name=name, base_url=base_url,
        model_name=model_name, api_key=api_key,
        provider=_clean_provider(body.provider), temperature=body.temperature,
        is_default=body.is_default if admin else False,
        creator_id=user["id"],
        owner_id=None if admin else user["id"],
    )


class TestBody(BaseModel):
    base_url: str
    model_name: str
    api_key: str = ""       # 空 = 按 config_id 取已存 key（测试已保存配置）
    config_id: int | None = None
    temperature: float | None = None


@router.post("/test")
def test_connection(body: TestBody, user: dict = Depends(get_current_user)):
    """连通性测试（v1.8 收口，v1.19.5 判定加固）：按给定配置真实调一次
    /chat/completions。

    base_url 404 时自动补 /v1 重试一次（OpenAI 兼容网关的通用约定），
    命中则在结果中提示规范格式；任何失败 502 带原因（超时/鉴权/模型名）。

    v1.19.5：token 预算从硬编码 32 改为 `cfg.model_test_max_tokens`
    （可配置、下限 512）；**正文为空一律判失败（502）**——推理型模型
    会先消耗 reasoning token，预算耗尽时 HTTP 200 但 content 为空，
    不能当作「连接成功」（如 moonshotai/kimi-k3.1-pro 的 finish_reason=length）。
    """
    import time

    from openai import OpenAI

    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    base = body.base_url.strip().rstrip("/")
    api_key = body.api_key
    if body.config_id is not None:
        # v1.43.0：引用已存配置时校验可见性（员工不能借他人配置测密钥）
        row = get_model_config(cfg.db_path_abs, body.config_id)
        if not _can_view(row, user):
            raise HTTPException(403, "无权访问该模型配置")
        if not api_key:
            api_key = (row or {}).get("api_key") or ""
    key = api_key or "EMPTY"
    max_tokens = max(512, int(getattr(cfg, "model_test_max_tokens", 512) or 512))

    def _call(client: "OpenAI"):
        started = time.time()
        resp = client.chat.completions.create(
            model=body.model_name.strip(),
            messages=[{"role": "user", "content": "连接测试，请回复：连接成功"}],
            max_tokens=max_tokens, temperature=0,
        )
        ms = int((time.time() - started) * 1000)
        choice = resp.choices[0]
        reply = (choice.message.content or "").strip()
        return ms, reply[:80], getattr(choice, "finish_reason", None)

    def _result(ms: int, reply: str, finish_reason: str | None,
                used_base: str, hint: str | None = None) -> dict:
        if not reply:
            raise HTTPException(502, (
                f"模型返回空正文（finish_reason={finish_reason or 'unknown'}，"
                f"max_tokens={max_tokens}）——连接可达但未产出内容，"
                "请提高 MODEL_TEST_MAX_TOKENS 或更换模型"
            ))
        payload = {
            "ok": True, "latency_ms": ms, "reply": reply, "base_url": used_base,
            "finish_reason": finish_reason, "max_tokens": max_tokens,
        }
        if hint:
            payload["hint"] = hint
        return payload

    client = OpenAI(api_key=key, base_url=base, timeout=25, max_retries=0)
    try:
        ms, reply, finish = _call(client)
    except Exception as e:  # noqa: BLE001 —— 第三方网关错误形态各异，统一归口
        msg = str(e)
        if not base.endswith("/v1") and ("404" in msg or "Not Found" in msg or "405" in msg):
            base2 = base + "/v1"
            try:
                client2 = OpenAI(api_key=key, base_url=base2, timeout=25, max_retries=0)
                ms, reply, finish = _call(client2)
            except Exception as e2:  # noqa: BLE001
                raise HTTPException(502, f"补 /v1 重试仍失败：{str(e2)[:300]}") from e2
            return _result(ms, reply, finish, base2,
                           f"原地址 404，已自动改用 {base2} 测试成功——建议按此格式填写")
        raise HTTPException(502, f"连接失败：{msg[:300]}") from e
    return _result(ms, reply, finish, base)


@router.patch("/{config_id}")
def patch_config(config_id: int, body: ModelConfigBody,
                 user: dict = Depends(get_current_user)):
    """编辑模型配置（v1.43.0 收紧为 admin 或 owner）。

    owner（非 admin）可改基本字段，但 is_default 忽略（None = 不改动
    原默认标记——默认模型仅 admin 可定）；owner_id 编辑不变更。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_model_config(cfg.db_path_abs, config_id)
    if row is None:
        raise HTTPException(404, "模型配置不存在")
    if not _can_view(row, user):
        raise HTTPException(403, "无权修改该模型配置")
    name = _clean_text("name", body.name)
    base_url = _clean_base_url(body.base_url)
    model_name = _clean_text("model_name", body.model_name, max_len=120)
    api_key = _clean_api_key(body.api_key)
    ok = update_model_config(
        cfg.db_path_abs, config_id, name=name, base_url=base_url,
        model_name=model_name, api_key=api_key or None,
        temperature=body.temperature,
        is_default=body.is_default if _is_admin(user) else None,
    )
    if not ok:
        raise HTTPException(404, "模型配置不存在")
    return {"updated": True}


@router.delete("/{config_id}")
def remove_config(config_id: int, user: dict = Depends(get_current_user)):
    """删除模型配置（v1.43.0 收紧为 admin 或 owner）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_model_config(cfg.db_path_abs, config_id)
    if row is None:
        raise HTTPException(404, "模型配置不存在")
    if not _can_view(row, user):
        raise HTTPException(403, "无权删除该模型配置")
    if not delete_model_config(cfg.db_path_abs, config_id):
        raise HTTPException(404, "模型配置不存在")
    return {"deleted": True}
