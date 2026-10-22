"""管理端路由（v1.1 演进，LLD §1.10.4）。

`GET /api/admin/users` 用户表（含可见文档数）；`GET /api/admin/spaces` 空间列举；
`GET /api/admin/logs` 日志解析（?level= 过滤）。全部 require_admin。
"""

from pathlib import Path

from fastapi import APIRouter, Depends

from api.deps import get_cfg, require_admin
from db import get_conn, get_visibility

router = APIRouter()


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


@router.get("/spaces")
def spaces(user: dict = Depends(require_admin)):
    cfg = get_cfg()
    try:
        import chromadb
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
