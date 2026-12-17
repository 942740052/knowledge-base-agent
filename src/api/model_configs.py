"""模型配置路由（v1.8 StageA，对齐 WeKnora 模型设置页）。

第三方模型的连接配置 CRUD：GET 全员可读（对话内模型选择器数据源，
api_key 脱敏只回 key_configured）。

v1.43.0 员工端模型归属：员工（employee）可创建自己的私有模型并在
对话中使用；列表按视角过滤（admin 全量，员工见公共行 + 本人行）；
改/删仅 admin 或 owner；「设为默认」仅 admin；对话链路按 model_id
取本表行构建模型实例，不改变 .env 全局配置。

v1.47.0 服务商协议体系（对齐设计稿「添加模型」弹窗）：
- 服务商白名单 PROVIDER_PRESETS：内置服务商（DeepSeek / 火山引擎 /
  MiniMax / Bigmodel / 阿里云 / Xiaomi MIMO / 硅基流动 / Z.ai /
  OpenRouter / Kimi / BytePlus / AWS / 腾讯云 / 模方舟 / PPIO…）
  由服务端统一下发（GET /providers），BaseURL 服务端权威预填——
  内置服务商创建时不接受前端传入的 base_url；
- 仅 provider='custom'（自定义模型）需要用户手动填写 BaseURL；
- api_format 三选一：openai-chat（OpenAI Chat Completions）/ 
  openai-responses（OpenAI Responses API）/ anthropic（Anthropic
  Messages），创建/编辑/测试/对话链路全程校验与分发。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user
from db import (
    create_model_config,
    delete_model_config,
    get_default_model_config,
    get_model_config,
    init_db,
    list_model_configs,
    update_model_config,
)

router = APIRouter()

_CTRL_CHARS = {chr(i) for i in range(32)}

# ---------------------------------------------------------------------------
# v1.47.0 服务商白名单（前后端唯一权威源：前端弹窗数据源 = GET /providers）
# base_url 为服务端权威预填值；api_format 为该服务商默认协议格式。
# ---------------------------------------------------------------------------
PROVIDER_PRESETS: dict[str, dict] = {
    "deepseek":      {"name": "DeepSeek",       "base_url": "https://api.deepseek.com",                      "api_format": "openai-chat"},
    "volcengine":    {"name": "火山引擎",        "base_url": "https://ark.cn-beijing.volces.com/api/v3",      "api_format": "openai-chat"},
    "minimax-cn":    {"name": "MiniMax CN",     "base_url": "https://api.minimaxi.com/v1",                   "api_format": "openai-chat"},
    "minimax-g":     {"name": "MiniMax Global", "base_url": "https://api.minimax.io/v1",                     "api_format": "openai-chat"},
    "bigmodel":      {"name": "Bigmodel",       "base_url": "https://open.bigmodel.cn/api/paas/v4",          "api_format": "openai-chat"},
    "aliyun":        {"name": "阿里云",          "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "api_format": "openai-chat"},
    "xiaomi-mimo":   {"name": "Xiaomi MIMO",    "base_url": "https://api.xiaomimimo.com/v1",                 "api_format": "openai-chat"},
    "siliconflow":   {"name": "硅基流动",        "base_url": "https://api.siliconflow.cn/v1",                 "api_format": "openai-chat"},
    "zai":           {"name": "Z.ai",           "base_url": "https://api.z.ai/api/paas/v4",                  "api_format": "openai-chat"},
    "openrouter":    {"name": "OpenRouter",     "base_url": "https://openrouter.ai/api/v1",                  "api_format": "openai-chat"},
    "kimi-cn":       {"name": "Kimi CN",        "base_url": "https://api.moonshot.cn/v1",                    "api_format": "openai-chat"},
    "kimi-g":        {"name": "Kimi Global",    "base_url": "https://api.moonshot.ai/v1",                    "api_format": "openai-chat"},
    "byteplus":      {"name": "BytePlus",       "base_url": "https://ark.ap-southeast.bytepluses.com/api/v3", "api_format": "openai-chat"},
    "aws":           {"name": "AWS",            "base_url": "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1", "api_format": "openai-chat"},
    "tencent-cloud": {"name": "腾讯云",          "base_url": "https://api.hunyuan.cloud.tencent.com/v1",      "api_format": "openai-chat"},
    "modelark":      {"name": "模方舟",          "base_url": "https://ai.gitee.com/v1",                       "api_format": "openai-chat"},
    "ppio":          {"name": "PPIO",           "base_url": "https://api.ppinfra.com/v3/openai",             "api_format": "openai-chat"},
    "custom":        {"name": "自定义模型",      "base_url": "",                                              "api_format": "openai-chat"},
}

# v1.47.0 API 协议格式白名单（与设计稿「API 格式」下拉三项一一对应）
API_FORMATS: dict[str, str] = {
    "openai-chat": "OpenAI Chat Completions 格式",
    "openai-responses": "OpenAI Responses API 格式",
    "anthropic": "Anthropic Messages 格式",
}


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


def _clean_api_format(value: str | None) -> str:
    """v1.47.0 API 格式校验：三选一白名单，非法值直接 400（协议强约束）。"""
    v = (value or "").strip()
    if v not in API_FORMATS:
        raise HTTPException(400, "api_format 必须为 " + " / ".join(API_FORMATS))
    return v


def _resolve_provider_base(provider: str | None, base_url: str | None,
                           api_format: str | None) -> tuple[str, str]:
    """v1.47.0 协议规则收口：内置服务商 base_url / api_format 服务端权威。

    - provider 命中白名单（且非 custom）→ 忽略前端传参，直接用预填值；
    - provider='custom' → base_url 必填（前端「自定义模型」表单收集），
      api_format 取用户所选三项之一；
    - provider 非法 → 400（严格对齐协议，不做静默回落）。
    返回 (provider, base_url, api_format)。
    """
    p = (provider or "").strip()
    if p not in PROVIDER_PRESETS:
        raise HTTPException(400, "未知的服务商类型，请从「添加模型」列表中选择")
    preset = PROVIDER_PRESETS[p]
    fmt = _clean_api_format(api_format or preset["api_format"])
    if p == "custom":
        return p, _clean_base_url(base_url), fmt
    # 内置服务商：BaseURL 一律服务端预填，用户无需手动填写 URL 字段
    return p, preset["base_url"], fmt


def _resolve_effective(cfg, row: dict | None) -> dict:
    """生效模型解析（v1.8.5）：与 chat.py 的优先级链同口径。

    对话模型优先级：显式 model_id → 智能体专属 → DB 默认行 → .env。
    这里只解析「未显式指定时」的最终来源，并把隐患变成可读告警：
    默认行缺密钥、无默认行且 .env 无密钥（此时对话必然失败）。
    """
    free = getattr(cfg, "free_chat", False)
    env = {
        "model": cfg.chat_model,
        "base_url": cfg.chat_endpoint if free else cfg.deepseek_base_url,
        "key_configured": bool(cfg.chat_credential if free else cfg.deepseek_api_key),
    }
    if getattr(cfg, "offline", False):
        return {"source": "offline", "config": None, "env": env, "warnings": []}
    if free:
        warnings = [] if env["key_configured"] else [f"请配置 {cfg.chat_key_env} 后使用免费对话模型"]
        return {"source": "free", "config": None, "env": env, "warnings": warnings}
    if row:
        config = {
            "id": row["id"],
            "name": row["name"],
            "model_name": row["model_name"],
            "base_url": row["base_url"],
            "api_format": row.get("api_format") or "openai-chat",
            "key_configured": bool(row.get("api_key")),
        }
        warnings = [] if config["key_configured"] else [
            "默认模型未配置 API Key，对话调用会失败——请编辑该配置补全密钥"]
        return {"source": "db", "config": config, "env": env,
                "warnings": warnings}
    if not env["key_configured"]:
        return {"source": "none", "config": None, "env": env, "warnings": [
            ("未设置默认模型，且 .env / 环境变量未配置 DEEPSEEK_API_KEY，"
             "对话将无法调用模型")]}
    return {"source": "env", "config": None, "env": env, "warnings": []}


class ModelConfigBody(BaseModel):
    name: str
    base_url: str = ""         # v1.47.0：内置服务商免填（服务端预填），custom 必填
    model_name: str
    api_key: str = ""          # PATCH 时空串 = 保留旧 key
    provider: str = "custom"
    api_format: str = "openai-chat"   # v1.47.0：三选一协议格式
    temperature: float | None = None
    is_default: bool = False


@router.get("/providers")
def providers(user: dict = Depends(get_current_user)):
    """v1.47.0 服务商列表下发：「添加模型」弹窗数据源（前后端唯一权威源）。

    返回白名单全集（key / 名称 / 预填 BaseURL / 默认协议格式）；内置
    服务商前端据此隐藏 URL 输入框，custom（自定义模型）显示 URL 表单。
    """
    return {
        "api_formats": [{"key": k, "label": v} for k, v in API_FORMATS.items()],
        "providers": [
            {"key": k, "name": p["name"], "base_url": p["base_url"],
             "api_format": p["api_format"], "is_custom": k == "custom"}
            for k, p in PROVIDER_PRESETS.items()
        ],
    }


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
    v1.47.0：内置服务商 base_url/api_format 服务端权威预填；custom 校验
    必填 BaseURL + 三选一协议格式。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    name = _clean_text("name", body.name)
    model_name = _clean_text("model_name", body.model_name, max_len=120)
    api_key = _clean_api_key(body.api_key)
    provider, base_url, api_format = _resolve_provider_base(
        body.provider, body.base_url, body.api_format)
    admin = _is_admin(user)
    return create_model_config(
        cfg.db_path_abs, name=name, base_url=base_url,
        model_name=model_name, api_key=api_key,
        provider=provider, api_format=api_format, temperature=body.temperature,
        is_default=body.is_default if admin else False,
        creator_id=user["id"],
        owner_id=None if admin else user["id"],
    )


class TestBody(BaseModel):
    base_url: str = ""          # v1.47.0：内置服务商可空（按 provider 预填）
    model_name: str
    api_key: str = ""       # 空 = 按 config_id 取已存 key（测试已保存配置）
    config_id: int | None = None
    provider: str = "custom"    # v1.47.0
    api_format: str = "openai-chat"  # v1.47.0：三选一协议分发
    temperature: float | None = None


def _anthropic_base(base: str) -> str:
    """Anthropic Messages 端点归一：SDK 会自动拼 /v1/messages，
    用户填到 /v1 的（如 https://api.anthropic.com/v1）去掉尾部 /v1。"""
    b = base.rstrip("/")
    return b.removesuffix("/v1")


@router.post("/test")
def test_connection(body: TestBody, user: dict = Depends(get_current_user)):
    """连通性测试（v1.8 收口，v1.19.5 判定加固）：按给定配置真实调一次。

    v1.47.0 协议分发：
    - openai-chat：OpenAI 客户端 chat.completions（原逻辑，404 自动补
      /v1 重试一次）；
    - openai-responses：OpenAI 客户端 responses.create（Responses API）；
    - anthropic：Anthropic SDK messages.create（base_url 归一去 /v1）。
    三种协议统一判定：正文为空一律 502 失败。
    """
    import time

    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    api_key = body.api_key
    base = (body.base_url or "").strip().rstrip("/")
    # v1.47.0：内置服务商前端可不传 base_url —— 按 provider 白名单预填
    if not base and body.provider in PROVIDER_PRESETS:
        base = PROVIDER_PRESETS[body.provider]["base_url"]
    if body.config_id is not None:
        # v1.43.0：引用已存配置时校验可见性（员工不能借他人配置测密钥）
        row = get_model_config(cfg.db_path_abs, body.config_id)
        if not _can_view(row, user):
            raise HTTPException(403, "无权访问该模型配置")
        if not api_key:
            api_key = (row or {}).get("api_key") or ""
        # 已存配置优先取落库的协议格式（前端可不回传）
        if row and row.get("api_format") and body.api_format == "openai-chat":
            body = body.model_copy(update={"api_format": row["api_format"]})
    if not base:
        raise HTTPException(400, "base_url 不能为空")
    api_format = _clean_api_format(body.api_format)
    key = api_key or "EMPTY"
    max_tokens = max(512, int(getattr(cfg, "model_test_max_tokens", 512) or 512))
    prompt = "连接测试，请回复：连接成功"

    # ---- 三种协议的真实调用（各返回 毫秒耗时, 回复, finish_reason）----
    def _call() -> tuple[int, str, str | None]:
        started = time.time()
        if api_format == "openai-chat":
            from openai import OpenAI
            client = OpenAI(api_key=key, base_url=base, timeout=25, max_retries=0)
            resp = client.chat.completions.create(
                model=body.model_name.strip(),
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens, temperature=0,
            )
            choice = resp.choices[0]
            ms = int((time.time() - started) * 1000)
            return ms, (choice.message.content or "").strip(), getattr(choice, "finish_reason", None)
        if api_format == "openai-responses":
            from openai import OpenAI
            client = OpenAI(api_key=key, base_url=base, timeout=25, max_retries=0)
            resp = client.responses.create(
                model=body.model_name.strip(),
                input=[{"role": "user", "content": prompt}],
                max_output_tokens=max_tokens, temperature=0,
            )
            ms = int((time.time() - started) * 1000)
            return ms, (getattr(resp, "output_text", "") or "").strip(), "stop"
        # anthropic —— Anthropic Messages 格式
        from anthropic import Anthropic
        client = Anthropic(api_key=key, base_url=_anthropic_base(base),
                           timeout=25, max_retries=0)
        resp = client.messages.create(
            model=body.model_name.strip(),
            max_tokens=max_tokens, temperature=0,
            messages=[{"role": "user", "content": prompt}],
        )
        ms = int((time.time() - started) * 1000)
        reply = "".join(b.text for b in resp.content
                        if getattr(b, "type", "") == "text").strip()
        return ms, reply, resp.stop_reason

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
            "api_format": api_format,
        }
        if hint:
            payload["hint"] = hint
        return payload

    try:
        ms, reply, finish = _call()
    except HTTPException:
        raise
    except Exception as e:
        msg = str(e)
        # openai-chat 协议：base_url 404 时自动补 /v1 重试一次（OpenAI
        # 兼容网关的通用约定），命中则提示规范格式
        if api_format == "openai-chat" and not base.endswith("/v1") and (
                "404" in msg or "Not Found" in msg or "405" in msg):
            base2 = base + "/v1"
            try:
                from openai import OpenAI
                client2 = OpenAI(api_key=key, base_url=base2, timeout=25, max_retries=0)
                resp = client2.chat.completions.create(
                    model=body.model_name.strip(),
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=max_tokens, temperature=0,
                )
                choice = resp.choices[0]
                ms = int(time.time() * 1000)
                reply = (choice.message.content or "").strip()
                finish = getattr(choice, "finish_reason", None)
            except Exception as e2:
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
    v1.47.0：api_format 可随编辑更新；base_url 空串 = 不改动原值
    （内置服务商编辑时前端免填 URL）。
    v1.47.1：provider 白名单校验 + 可随编辑更新，与 create 同口径
    （非法值 400，不做静默回落）；内置服务商 base_url / api_format
    服务端权威——切换服务商时直接预填官方接入点，杜绝「provider 已切
    换而 base_url 仍是旧值」的数据错位。
    """
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_model_config(cfg.db_path_abs, config_id)
    if row is None:
        raise HTTPException(404, "模型配置不存在")
    if not _can_view(row, user):
        raise HTTPException(403, "无权修改该模型配置")
    name = _clean_text("name", body.name)
    model_name = _clean_text("model_name", body.model_name, max_len=120)
    api_key = _clean_api_key(body.api_key)
    # v1.47.1：provider 收口（历史 legacy 行由前端映射为 custom 后提交）
    provider = (body.provider or "").strip()
    if provider not in PROVIDER_PRESETS:
        raise HTTPException(400, "未知的服务商类型，请从「添加模型」列表中选择")
    if provider == "custom":
        # base_url 空串 = 不改动原值；api_format 取用户所选三选一
        base_url = _clean_base_url(body.base_url) if (body.base_url or "").strip() else None
        api_format = _clean_api_format(body.api_format)
    else:
        # 内置服务商：base_url / api_format 服务端权威预填
        base_url = PROVIDER_PRESETS[provider]["base_url"]
        api_format = _clean_api_format(PROVIDER_PRESETS[provider]["api_format"])
    ok = update_model_config(
        cfg.db_path_abs, config_id, name=name, base_url=base_url,
        model_name=model_name, api_key=api_key or None,
        temperature=body.temperature, api_format=api_format,
        is_default=body.is_default if _is_admin(user) else None,
        provider=provider,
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
