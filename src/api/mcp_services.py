"""MCP 服务注册中心路由（v1.13.0，对齐 WeKnora mcp-services）。

全局注册表 + 真实连接测试 + 工具发现：`/api/mcp-services` CRUD、
`/{id}/check` 真连（MultiServerMCPClient 拉工具清单）、`/{id}/tools`
最近测试结果。智能体通过 service_id 引用（运行时 expand_mcp_services
展开，停用即生效）。api_key 类敏感字段：env_vars 脱敏返回。
"""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_cfg, require_admin
from db import (
    count_mcp_service_references,
    create_mcp_service,
    delete_mcp_service,
    get_mcp_service,
    get_mcp_service_by_name,
    init_db,
    list_mcp_services,
    set_mcp_service_check,
    update_mcp_service,
)

router = APIRouter()


class McpServiceBody(BaseModel):
    name: str = ""
    description: str = ""
    transport: str = "stdio"
    command: str = ""
    args: list[str] = Field(default_factory=list)
    url: str = ""
    env_vars: dict[str, str] = Field(default_factory=dict)
    enabled: bool = True


def _masked(row: dict) -> dict:
    """env_vars 值脱敏（保留键名，值打码）——列表/详情统一出口。"""
    out = dict(row)
    try:
        env = json.loads(row.get("env_vars") or "{}")
    except (json.JSONDecodeError, TypeError):
        env = {}
    out["env_vars"] = {k: "***" for k in env}
    out["args"] = json.loads(row.get("args") or "[]") if row.get("args") else []
    out["tool_names"] = json.loads(row.get("tool_names") or "[]") if row.get("tool_names") else []
    return out


def _validate(cfg, body: McpServiceBody, exclude_id: int | None = None) -> None:
    """创建/更新共用语义校验（违者 400）。"""
    if not body.name.strip():
        raise HTTPException(400, "名称不能为空")
    if body.transport not in ("stdio", "sse", "streamable_http", "http"):
        raise HTTPException(400, "transport 仅支持 stdio / sse / streamable_http / http")
    if body.transport == "stdio" and not body.command.strip():
        raise HTTPException(400, "stdio 传输必须填写启动命令")
    if body.transport in ("sse", "streamable_http", "http") and not body.url.strip():
        raise HTTPException(400, "远程传输必须填写 URL")
    existing = get_mcp_service_by_name(cfg.db_path_abs, body.name.strip())
    if existing and existing["id"] != exclude_id:
        raise HTTPException(400, "同名 MCP 服务已存在")


@router.get("")
def list_all(enabled: int | None = None, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：mcp_service 表幂等补齐
    rows = list_mcp_services(cfg.db_path_abs, enabled_only=bool(enabled))
    return [_masked(r) for r in rows]


@router.post("")
def create(body: McpServiceBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    _validate(cfg, body)
    row = create_mcp_service(
        cfg.db_path_abs, name=body.name.strip(), description=body.description.strip(),
        transport=body.transport, command=body.command.strip(),
        args=body.args, url=body.url.strip(), env_vars=body.env_vars,
        creator_id=user["id"],
    )
    return _masked(row)


@router.patch("/{service_id}")
def patch(service_id: int, body: McpServiceBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_mcp_service(cfg.db_path_abs, service_id) is None:
        raise HTTPException(404, "MCP 服务不存在")
    _validate(cfg, body, exclude_id=service_id)
    update_mcp_service(cfg.db_path_abs, service_id, {
        "name": body.name.strip(), "description": body.description.strip(),
        "transport": body.transport, "command": body.command.strip(),
        "args": body.args, "url": body.url.strip(), "env_vars": body.env_vars,
        "enabled": int(body.enabled),
    })
    return _masked(get_mcp_service(cfg.db_path_abs, service_id))


@router.delete("/{service_id}")
def remove(service_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    refs = count_mcp_service_references(cfg.db_path_abs, service_id)
    if refs:
        raise HTTPException(400, f"该服务被 {refs} 个智能体引用，请先在智能体配置中解绑")
    deleted = delete_mcp_service(cfg.db_path_abs, service_id)
    if not deleted:
        raise HTTPException(404, "MCP 服务不存在")
    return {"deleted": True}


@router.post("/{service_id}/check")
def check(service_id: int, user: dict = Depends(require_admin)):
    """真实连接测试：按配置连接并列出工具清单（结果落库）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_mcp_service(cfg.db_path_abs, service_id)
    if row is None:
        raise HTTPException(404, "MCP 服务不存在")
    import asyncio

    from langchain_mcp_adapters.client import MultiServerMCPClient
    transport = row["transport"]
    if transport == "stdio":
        try:
            args = json.loads(row.get("args") or "[]")
            env = json.loads(row.get("env_vars") or "{}")
        except (json.JSONDecodeError, TypeError):
            args, env = [], {}
        conns = {"svc": {"transport": "stdio", "command": row["command"],
                         "args": args, **({"env": {k: str(v) for k, v in env.items()}} if env else {})}}
    else:
        conns = {"svc": {"transport": "sse" if transport == "sse" else "streamable_http",
                         "url": row["url"]}}

    async def _probe() -> list[dict]:
        client = MultiServerMCPClient(conns)
        tools = await client.get_tools()
        return [{"name": t.name, "description": (t.description or "")[:80]} for t in tools]

    try:
        tools = asyncio.run(_probe())
        set_mcp_service_check(
            cfg.db_path_abs, service_id, "ok", None,
            [t["name"] for t in tools],
        )
        return {"status": "ok", "tools": tools}
    except Exception as e:  # noqa: BLE001 —— 连接失败落库返回
        set_mcp_service_check(cfg.db_path_abs, service_id, "failed", str(e)[:200], None)
        return {"status": "failed", "error": str(e)[:200]}


@router.get("/{service_id}/tools")
def tools_of(service_id: int, user: dict = Depends(require_admin)):
    """最近一次连接测试发现的工具清单（不重连）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_mcp_service(cfg.db_path_abs, service_id)
    if row is None:
        raise HTTPException(404, "MCP 服务不存在")
    if not row.get("tool_names"):
        raise HTTPException(409, "尚未执行连接测试")
    return {"tool_names": json.loads(row["tool_names"]), "checked_at": row.get("checked_at")}
