"""知识库空间路由（v1.9，LLD §1.10.4 v1.9 小节）。

空间是**业务域视图**而非独立向量库：物理上仍是同一 Chroma collection，
仅以 `doc_visibility`（员工可见授权，FR-029）划分——
  - shared  企业共享库 = 已授权 employee 的 source（员工问答可直接引用）
  - private 草稿区（未发布）= 其余全部 source（仅 admin 可见）

端点：`GET /api/spaces` 两空间统计；`GET /api/spaces/{key}/docs` 空间内文档；
`POST /api/spaces/{key}/docs` 空间内上传（按空间自动授权/收权）；
`POST|DELETE /api/spaces/{key}/docs/{source}/visibility` 发布 / 撤回（v1.41.0 语义，
写入统一经 `document/visibility.py`，发布态 = `doc_visibility` 存在 employee 行）。
"""

from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile

from api.deps import get_cfg, require_admin
from api.docs import _enrich_doc_meta, _now, _source_key, _split_and_add, _sync_chunks
from config import get_embedder
from db import (
    create_task,
    finish_task,
    get_visibility,
    list_doc_meta,
    upsert_doc_meta,
)
from document.indexer import list_sources
from document.loader import resolve_source
from document.visibility import publish_on_ingest

router = APIRouter()

# 空间定义（key → 名称/描述/是否默认空间），前端空间卡文案与后端同源。
# v1.41.0 语义收敛：两区 = 同一知识库的「已发布 / 未发布」两个状态视图，
# 不是两个可分别提问的知识库——草稿区不参与员工检索，也没有独立问答入口。
SPACES: dict[str, dict] = {
    "shared": {
        "name": "企业共享库",
        "desc": "已发布 · 员工问答可直接引用",
        "is_default": True,
    },
    "private": {
        "name": "草稿区",
        "desc": "未发布 · 不参与员工检索（仅供管理员暂存与发布）",
        "is_default": False,
    },
}


def _check_key(key: str) -> None:
    """空间 key 校验：仅 shared / private，其余 400（防任意空间注入）。"""
    if key not in SPACES:
        raise HTTPException(400, f"空间不存在：{key}")


def _file_time(path: Path) -> str | None:
    """索引时间兜底（v1.9）：CLI 入库的旧文档无 doc_meta，用文件 mtime 近似。"""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    except OSError:
        return None


def _doc_items(cfg) -> list[dict]:
    """全部已入库文档 → 空间视图条目（含可见性 / 文件体积 / 索引时间）。"""
    from api.docs import _list_sources_all
    rows = _list_sources_all(cfg)
    metas = list_doc_meta(cfg.db_path_abs)
    visible = set(get_visibility(cfg.db_path_abs, "employee"))
    data_dir = Path(cfg.data_dir_abs)
    items = []
    for r in rows:
        src = r["source"]
        m = metas.get(src) or {}
        path = resolve_source(src, cfg.data_dir_abs)
        if not path.is_file():  # 相对 data/ 键（v1.31.0）或老绝对路径失效 → 同名兜底
            fallback = data_dir / path.name
            path = fallback if fallback.is_file() else path
        size = path.stat().st_size if path.is_file() else None
        items.append({
            "source": src,
            "name": path.name,
            "ext": path.suffix.lstrip(".").lower(),
            "size": size,
            "chunks": r["chunks"],
            "section_count": len(r["sections"]),
            "sections": r["sections"],
            "visible": src in visible,
            "status": m.get("status", "indexed"),
            "indexed_at": m.get("indexed_at") or _file_time(path),
        })
    return items


def _split_by_space(items: list[dict], key: str) -> tuple[list[dict], list[dict]]:
    """按空间口径拆分：(空间内, 另一空间)；shared 口径 = 员工可见。"""
    want = key == "shared"
    mine = [i for i in items if i["visible"] == want]
    other = [i for i in items if i["visible"] != want]
    return mine, other


@router.get("")
def list_spaces(user: dict = Depends(require_admin)):
    """空间列表 + 统计（v1.9）：文档数 / 内容块 / 内容节 / 最近索引时间。"""
    cfg = get_cfg()
    items = _doc_items(cfg)
    out = []
    for key, meta in SPACES.items():
        mine, _ = _split_by_space(items, key)
        stamps = [i["indexed_at"] for i in mine if i["indexed_at"]]
        out.append({
            "key": key,
            "name": meta["name"],
            "desc": meta["desc"],
            "is_default": meta["is_default"],
            "doc_count": len(mine),
            "chunk_count": sum(i["chunks"] for i in mine),
            "section_count": sum(i["section_count"] for i in mine),
            "updated_at": max(stamps) if stamps else None,
        })
    return out


@router.get("/{key}/docs")
def space_docs(key: str, user: dict = Depends(require_admin)):
    """空间内文档列表（v1.9）：shared = 员工已授权，private = 其余。"""
    _check_key(key)
    mine, _ = _split_by_space(_doc_items(get_cfg()), key)
    return mine


@router.post("/{key}/docs")
def upload_to_space(key: str, file: UploadFile, background: BackgroundTasks,
                    user: dict = Depends(require_admin)):
    """空间内上传（v1.9）：入库后按空间自动授权——shared 授权 employee，
    private 收回授权；失败落元数据/任务后原样抛出（与 docs.upload 同口径）。
    v1.11.0：成功后后台生成摘要标签（与 docs.upload 同口径）。"""
    _check_key(key)
    cfg = get_cfg()
    from db import init_db
    init_db(cfg.db_path_abs)  # 老库兼容：v1.11 增强列幂等补齐
    name = Path(file.filename or "").name or "unnamed"
    dest = Path(cfg.data_dir_abs) / name
    dest.write_bytes(file.file.read())
    key_name = _source_key(cfg, dest)  # v1.31.0：相对 data/ 的统一 source 键
    task_id = create_task(cfg.db_path_abs, key_name, "upload")
    stages = [{"stage": "load", "at": _now()}]
    try:
        chunks = _split_and_add(cfg, str(dest), stages)
        _sync_chunks(cfg, chunks)
        upsert_doc_meta(cfg.db_path_abs, key_name, "indexed", chunk_count=len(chunks))
        finish_task(cfg.db_path_abs, task_id, "done", stages)
    except Exception as e:  # noqa: BLE001 —— 失败落元数据与任务后原样抛出
        upsert_doc_meta(cfg.db_path_abs, key_name, "failed", error=str(e))
        finish_task(cfg.db_path_abs, task_id, "failed", stages, error=str(e))
        raise
    if not cfg.offline and cfg.doc_meta_enrich:
        background.add_task(_enrich_doc_meta, cfg, key_name)
    visible = _apply_visibility(cfg, key_name, key)
    return {"added": len(chunks), "chunks": len(chunks), "source": key_name,
            "visible": visible}


def _apply_visibility(cfg, source: str, key: str) -> bool:
    """按所在区落授权（v1.41.0 收敛到统一写入点）：企业共享库=发布，草稿区=未发布。"""
    return publish_on_ingest(cfg.db_path_abs, source, cfg.data_dir_abs,
                             published=(key == "shared"))


def _source_exists(cfg, source: str) -> bool:
    from api.docs import _list_sources_all
    rows = _list_sources_all(cfg)
    return any(r["source"] == source for r in rows)


@router.post("/{key}/docs/{source:path}/visibility")
def move_in(key: str, source: str, user: dict = Depends(require_admin)):
    """移入空间（v1.9）：shared 授权 employee / private 收回授权。"""
    _check_key(key)
    cfg = get_cfg()
    if not _source_exists(cfg, source):
        raise HTTPException(404, "文档不在索引中")
    return {"visible": _apply_visibility(cfg, source, key)}


@router.delete("/{key}/docs/{source:path}/visibility")
def move_out(key: str, source: str, user: dict = Depends(require_admin)):
    """移出空间（v1.9）：与移入相反——shared 收回 / private 授权。"""
    _check_key(key)
    cfg = get_cfg()
    if not _source_exists(cfg, source):
        raise HTTPException(404, "文档不在索引中")
    return {"visible": _apply_visibility(cfg, source, "private" if key == "shared" else "shared")}
