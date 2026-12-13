"""管理端路由（v1.1 演进，LLD §1.10.4）。

`GET /api/admin/users` 用户表（含可见文档数）；`GET /api/admin/spaces` 空间列举；
`GET /api/admin/logs` 日志解析（?level= 过滤）。全部 require_admin。
v1.19.4：用户新增 / 角色变更 / 密码重置（此前只能读——管理员无实际管理能力）。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, require_admin
from db import (
    get_conn,
    get_user_by_id,
    get_visibility,
    list_users,
    update_user_password,
    update_user_role,
)
from document.indexer import chroma_init_guard

router = APIRouter()


class UserCreateBody(BaseModel):
    username: str = ""
    password: str = ""
    role: str = "employee"


class UserRoleBody(BaseModel):
    role: str


class UserPasswordBody(BaseModel):
    new_password: str


def _valid_role(role: str) -> bool:
    return role in ("admin", "employee")


@router.get("/users")
def users(user: dict = Depends(require_admin)):
    cfg = get_cfg()
    conn = get_conn(cfg.db_path_abs)
    rows = conn.execute(
        "SELECT id, username, role, created_at FROM user ORDER BY id"
    ).fetchall()
    conn.close()
    visible = set(get_visibility(cfg.db_path_abs, "employee"))
    return [
        {
            "id": r[0],
            "username": r[1],
            "role": r[2],
            "created_at": r[3],
            "visible_docs": "全部" if r[2] == "admin" else len(visible),
        }
        for r in rows
    ]


@router.post("/users")
def create_user(body: UserCreateBody, user: dict = Depends(require_admin)):
    """新增账号（v1.19.4）：管理员可指定角色——补上「注册接口固定员工、
    CLI 交互式」之外的第三条正路。密码规则沿用 auth.register（需含字母+数字）。"""
    from auth import register

    cfg = get_cfg()
    try:
        u = register(cfg.db_path_abs, body.username.strip(), body.password, role=body.role)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": u["id"], "username": u["username"], "role": u["role"], "created_at": u.get("created_at", "")}


@router.patch("/users/{user_id}")
def patch_user(user_id: int, body: UserRoleBody, user: dict = Depends(require_admin)):
    """角色变更（v1.19.4）：员工↔管理员升降级。

    护栏：不能改自己的角色（防自锁）；目标必须存在；角色白名单；
    系统至少保留一名管理员（降级最后一名 admin → 400）。
    """
    if not _valid_role(body.role):
        raise HTTPException(400, "非法角色：必须为 admin 或 employee")
    if user_id == user["id"]:
        raise HTTPException(400, "不能变更自己的角色（防自锁，请由其他管理员操作）")
    cfg = get_cfg()
    target = get_user_by_id(cfg.db_path_abs, user_id)
    if target is None:
        raise HTTPException(404, "用户不存在")
    if target["role"] == "admin" and body.role == "employee":
        admins = [u for u in list_users(cfg.db_path_abs) if u["role"] == "admin"]
        if len(admins) <= 1:
            raise HTTPException(400, "系统至少保留一名管理员，无法降级最后一个管理员")
    updated = update_user_role(cfg.db_path_abs, user_id, body.role)
    if updated is None:
        raise HTTPException(404, "用户不存在")
    return {"id": updated["id"], "username": updated["username"], "role": updated["role"]}


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, body: UserPasswordBody, user: dict = Depends(require_admin)):
    """密码重置（v1.19.4）：管理员在用户与权限页重置任意账号（含自己）。
    密码规则沿用注册口径：非空、需同时包含字母和数字。"""
    import re

    cfg = get_cfg()
    pwd = body.new_password or ""
    if not pwd or not (re.search(r"[A-Za-z]", pwd) and re.search(r"\d", pwd)):
        raise HTTPException(400, "密码需同时包含字母和数字")
    target = get_user_by_id(cfg.db_path_abs, user_id)
    if target is None:
        raise HTTPException(404, "用户不存在")
    if target["username"] == "cli_user":
        raise HTTPException(400, "种子账号 cli_user 不可重置密码（占位哈希，不可登录）")
    import bcrypt

    ok = update_user_password(
        cfg.db_path_abs, user_id,
        bcrypt.hashpw(pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8"),
    )
    if not ok:
        raise HTTPException(404, "用户不存在")
    return {"ok": True, "username": target["username"]}


@router.get("/spaces")
def spaces(user: dict = Depends(require_admin)):
    cfg = get_cfg()
    try:
        import chromadb
        # v1.39.1：与问答链路共用同一把首次构造锁，避免并发初始化竞态。
        with chroma_init_guard(cfg.persist_dir_abs):
            client = chromadb.PersistentClient(path=cfg.persist_dir_abs)
        names = sorted(c.name for c in client.list_collections())
    except Exception:  # noqa: BLE001 —— 空间列举失败不崩溃
        names = []
    return [
        {"name": n, "is_default": n == cfg.collection_name}
        for n in names
    ]


@router.get("/logs")
def logs(level: str | None = None, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    path = Path(cfg.log_file_abs)
    if not path.exists():
        return []
    lines = []
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        # 日志格式：时间 | 级别 | 模块 | 消息（utils.logger 统一格式）
        parts = raw.split("|", 3)
        if len(parts) == 4:
            time_, lv, module, message = (p.strip() for p in parts)
        else:
            time_, lv, module, message = "", "RAW", "", raw
        if level and lv != level.upper() and level.upper() != "ALL":
            continue
        lines.append({"time": time_, "level": lv, "module": module, "message": message})
    return lines[-300:]


@router.get("/audit")
def audit_logs(
    username: str | None = None,
    action: str | None = None,
    limit: int = 100,
    user: dict = Depends(require_admin),
):
    """审计日志检索（阶段3 生产化）：append-only audit_log，按 id 倒序。

    过滤参数：username / action；limit 默认 100、上限 500（防大结果集拖垮接口）。
    """
    from db import init_db
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库幂等补建 audit_log（IF NOT EXISTS）
    limit = max(1, min(limit, 500))
    sql = (
        "SELECT id, ts_utc, user_id, username, ip, ua, action, resource"
        " FROM audit_log WHERE 1=1"
    )
    params: list = []
    if username:
        sql += " AND username = ?"
        params.append(username)
    if action:
        sql += " AND action = ?"
        params.append(action)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    conn = get_conn(cfg.db_path_abs)
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()
    return [
        {
            "id": r["id"], "ts_utc": r["ts_utc"], "user_id": r["user_id"],
            "username": r["username"], "ip": r["ip"], "ua": r["ua"],
            "action": r["action"], "resource": r["resource"],
        }
        for r in rows
    ]
