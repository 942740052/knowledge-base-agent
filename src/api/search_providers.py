"""联网搜索提供商路由（v1.13.0，对齐 WeKnora web-search-providers）。

提供商注册表（tavily 执行器先行，serpapi/bing 预留）+ 真实连通性测试；
api_key 永不回显（key_configured 布尔）；is_default 全局唯一。
web_search 工具按「DB 默认行 → env TAVILY_API_KEY」优先级链取密钥。
"""

import json
import urllib.request

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, require_admin
from db import (
    create_search_provider,
    delete_search_provider,
    get_search_provider,
    init_db,
    list_search_providers,
    set_default_search_provider,
    set_search_provider_check,
    update_search_provider,
)

router = APIRouter()

# 执行器矩阵（对齐 WeKnora /web-search-providers/types）：
# tavily 已实现；serpapi/bing 预留（保存配置但 test 执行器未接入）
PROVIDER_TYPES = [
    {"id": "tavily", "name": "Tavily", "desc": "RAG 优化搜索（默认推荐，advanced 深度检索）",
     "implemented": True},
    {"id": "serpapi", "name": "SerpAPI", "desc": "Google SERP 代理（执行器预留）",
     "implemented": False},
    {"id": "bing", "name": "Bing Search", "desc": "必应搜索 API（执行器预留）",
     "implemented": False},
]


class SearchProviderBody(BaseModel):
    name: str = ""
    provider: str = "tavily"
    api_key: str = ""      # PATCH 传空 = 保留旧 Key
    base_url: str = "https://api.tavily.com"
    enabled: bool = True


def _masked(row: dict) -> dict:
    """api_key 永不回显（key_configured 布尔）。"""
    out = dict(row)
    out.pop("api_key", None)
    out["key_configured"] = bool(row.get("api_key"))
    return out


def _validate(cfg, body: SearchProviderBody) -> None:
    if not body.name.strip():
        raise HTTPException(400, "名称不能为空")
    if body.provider not in {t["id"] for t in PROVIDER_TYPES}:
        raise HTTPException(400, "不支持的提供商类型")
    if body.provider == "tavily" and not body.base_url.strip().startswith("http"):
        raise HTTPException(400, "base_url 必须为 http(s) 地址")


@router.get("")
def list_all(user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：search_provider 表幂等补齐
    return [_masked(r) for r in list_search_providers(cfg.db_path_abs)]


@router.get("/types")
def types(user: dict = Depends(require_admin)):
    return {"types": PROVIDER_TYPES}


@router.post("")
def create(body: SearchProviderBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    _validate(cfg, body)
    row = create_search_provider(
        cfg.db_path_abs, name=body.name.strip(), provider=body.provider,
        api_key=body.api_key.strip(), base_url=body.base_url.strip(),
        creator_id=user["id"],
    )
    return _masked(row)


@router.patch("/{provider_id}")
def patch(provider_id: int, body: SearchProviderBody,
          user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_search_provider(cfg.db_path_abs, provider_id) is None:
        raise HTTPException(404, "搜索提供商不存在")
    _validate(cfg, body)
    update_search_provider(cfg.db_path_abs, provider_id, {
        "name": body.name.strip(), "provider": body.provider,
        "api_key": body.api_key.strip(), "base_url": body.base_url.strip(),
        "enabled": int(body.enabled),
    })
    return _masked(get_search_provider(cfg.db_path_abs, provider_id))


@router.delete("/{provider_id}")
def remove(provider_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    deleted = delete_search_provider(cfg.db_path_abs, provider_id)
    if not deleted:
        raise HTTPException(404, "搜索提供商不存在")
    return {"deleted": True}


@router.post("/{provider_id}/default")
def make_default(provider_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not set_default_search_provider(cfg.db_path_abs, provider_id):
        raise HTTPException(404, "搜索提供商不存在")
    return {"default": True}


@router.post("/{provider_id}/test")
def test_provider(provider_id: int, user: dict = Depends(require_admin)):
    """真实连通性测试：按该行 key/base_url 调一次 Tavily（query=ping）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_search_provider(cfg.db_path_abs, provider_id)
    if row is None:
        raise HTTPException(404, "搜索提供商不存在")
    if row["provider"] != "tavily":
        raise HTTPException(400, f"{row['provider']} 执行器将在后续版本支持，请先使用 tavily")
    key = (row.get("api_key") or "").strip()
    if not key:
        set_search_provider_check(cfg.db_path_abs, provider_id, "failed", "API Key 未配置")
        return {"status": "failed", "error": "API Key 未配置"}
    payload = json.dumps({
        "api_key": key, "query": "ping", "max_results": 1,
        "search_depth": "basic", "include_answer": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{(row.get('base_url') or 'https://api.tavily.com').rstrip('/')}/search",
        data=payload, headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        ok = isinstance(data, dict)
        set_search_provider_check(cfg.db_path_abs, provider_id,
                                  "ok" if ok else "failed", None)
        return {"status": "ok" if ok else "failed"}
    except Exception as e:  # noqa: BLE001 —— 测试失败落库返回
        set_search_provider_check(cfg.db_path_abs, provider_id, "failed", str(e)[:200])
        return {"status": "failed", "error": str(e)[:200]}
