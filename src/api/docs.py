"""文档管理路由（v1.1 演进，LLD §1.10.4；v1.7 知识库管理深化）。

文档：`GET /api/docs` 来源列表（合并 doc_meta 状态，按可见性过滤）；
`POST /api/docs` 上传入库（admin，切片双写 SQLite）；`DELETE /api/docs/{source}`
按来源删除（admin，同步清理元数据）；`POST /api/docs/reindex` 批量重新入库
（admin，BackgroundTasks 后台执行）；`GET /api/docs/{source}/chunks` 切片真身列表。

切片：`GET /api/docs/chunk` 按 (source, chunk_index) 取原文（v1.7 引用 popover）；
`PUT /api/chunks/{id}`（chunk_router）切片编辑——SQLite 更新 → 重嵌入 → Chroma
同 chroma_id 覆盖。

文件夹：`GET/POST /api/docs/folders`、`PATCH/DELETE /api/docs/folders/{id}`。
任务：`GET /api/tasks` 入库任务时间线。业务内核复用 document 模块。
"""

import hashlib
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from langchain_core.documents import Document
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from config import get_embedder
from db import (
    create_folder,
    create_task,
    delete_doc_meta,
    delete_folder,
    finish_task,
    folder_exists,
    get_chunk,
    get_chunks,
    get_visibility,
    list_doc_meta,
    list_folders,
    list_tasks,
    rename_folder,
    replace_chunks,
    set_doc_folder,
    update_chunk_content,
    upsert_doc_meta,
)
from document.indexer import (
    add_documents,
    delete_by_source,
    get_chunk_by_index,
    get_collection,
    list_sources,
)
from document.loader import load_document
from document.splitter import build_splitter, split_documents

router = APIRouter()
# 切片编辑挂独立前缀 /api/chunks（与计划 API 设计一致，见 app.py 装配）
chunk_router = APIRouter()
# 入库任务中心挂独立前缀 /api/tasks
task_router = APIRouter()


@task_router.get("")
def tasks(user: dict = Depends(require_admin)):
    """入库任务列表（v1.7）：最近优先，含阶段时间线与失败原因。"""
    return list_tasks(get_cfg().db_path_abs)


class DeleteBody(BaseModel):
    source: str


class FolderBody(BaseModel):
    name: str
    parent_id: int | None = None


class ReindexBody(BaseModel):
    sources: list[str]


class ChunkBody(BaseModel):
    content: str


class MoveBody(BaseModel):
    source: str
    folder_id: int | None = None


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _visible_source_or_404(cfg, user: dict, source: str) -> None:
    """可见性闸（FR-029）：employee 仅可见已授权来源，否则按不存在处理
    （不泄露存在性，与检索口径一致）。"""
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        if source not in visible:
            raise HTTPException(404, "文档不存在")


def _chunk_rows(chunks: list[Document]) -> dict[str, list[dict]]:
    """Document 切片 → SQLite 真身行（按 source 分组，v1.7 双写用）。

    chunk_index 由 add_documents 的 _with_chunk_index 注入 metadata，
    chroma_id 与其稳定 ID 规则一致（f"{source}::{index}"）。
    """
    grouped: dict[str, list[dict]] = {}
    for c in chunks:
        src = c.metadata.get("source", "")
        idx = c.metadata.get("chunk_index")
        content = c.page_content
        grouped.setdefault(src, []).append(
            {
                "chunk_index": idx,
                "content": content,
                "section": c.metadata.get("section", ""),
                "content_hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "chroma_id": f"{src}::{idx}",
            }
        )
    return grouped


def _sync_chunks(cfg, chunks: list[Document]) -> None:
    """切片真身双写（v1.7）：按 source 整文档替换 SQLite chunk 表。"""
    for src, rows in _chunk_rows(chunks).items():
        replace_chunks(cfg.db_path_abs, src, rows)


def _split_and_add(cfg, source: str, stages: list) -> list[Document]:
    """加载 → 切分 → 向量入库（上传与重索引共用），记录阶段时间线。"""
    docs = load_document(source)
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    stages.append({"stage": "split", "at": _now(), "chunks": len(chunks)})
    add_documents(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir_abs)
    stages.append({"stage": "embed", "at": _now()})
    return chunks


def _reindex_one(cfg, req_source: str, task_id: int) -> None:
    """单文档重索引（BackgroundTasks 线程池执行，v1.7）。

    优先取原始 source 路径（上传与 build 的 source 元数据均为文件绝对路径），
    不存在时回退 data_dir/<文件名>；source 键保持不漂移。
    """
    stages = [{"stage": "load", "at": _now()}]
    path = Path(req_source)
    if not path.exists():
        path = Path(cfg.data_dir_abs) / Path(req_source).name
    try:
        if not path.exists():
            raise FileNotFoundError(f"源文件不存在：{path}")
        chunks = _split_and_add(cfg, str(path), stages)
        _sync_chunks(cfg, chunks)
        upsert_doc_meta(cfg.db_path_abs, str(path), "indexed", chunk_count=len(chunks))
        finish_task(cfg.db_path_abs, task_id, "done", stages)
    except Exception as e:  # noqa: BLE001 —— 后台任务失败落任务与元数据，不炸进程
        upsert_doc_meta(cfg.db_path_abs, str(path), "failed", error=str(e))
        finish_task(cfg.db_path_abs, task_id, "failed", stages, error=str(e))


@router.get("")
def list_docs(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    # 可见性过滤（FR-029）：admin 全量；employee 仅可见已授权来源
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        rows = [r for r in rows if r["source"] in visible]
    # 合并 doc_meta（v1.7）：入库状态 / 归属文件夹 / 失败原因；旧索引无元数据按 indexed 展示
    metas = list_doc_meta(cfg.db_path_abs)
    for r in rows:
        m = metas.get(r["source"]) or {}
        r["status"] = m.get("status", "indexed")
        r["folder_id"] = m.get("folder_id")
        r["error"] = m.get("error")
        r["indexed_at"] = m.get("indexed_at")
    return rows


@router.post("")
def upload(file: UploadFile, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    name = Path(file.filename or "").name or "unnamed"
    dest = Path(cfg.data_dir_abs) / name
    dest.write_bytes(file.file.read())
    task_id = create_task(cfg.db_path_abs, str(dest), "upload")
    stages = [{"stage": "load", "at": _now()}]
    try:
        chunks = _split_and_add(cfg, str(dest), stages)
        _sync_chunks(cfg, chunks)
        upsert_doc_meta(cfg.db_path_abs, str(dest), "indexed", chunk_count=len(chunks))
        finish_task(cfg.db_path_abs, task_id, "done", stages)
    except Exception as e:  # noqa: BLE001 —— 失败落元数据与任务后原样抛出
        upsert_doc_meta(cfg.db_path_abs, str(dest), "failed", error=str(e))
        finish_task(cfg.db_path_abs, task_id, "failed", stages, error=str(e))
        raise
    return {"added": len(chunks), "chunks": len(chunks)}


@router.post("/reindex")
def reindex(body: ReindexBody, background: BackgroundTasks,
            user: dict = Depends(require_admin)):
    """批量重新入库（v1.7）：BackgroundTasks 逐文档后台执行，立即返回任务数。"""
    cfg = get_cfg()
    task_ids = []
    for src in body.sources:
        tid = create_task(cfg.db_path_abs, src, "reindex")
        background.add_task(_reindex_one, cfg, src, tid)
        task_ids.append(tid)
    return {"queued": len(task_ids), "task_ids": task_ids}


@router.get("/folders")
def folders(user: dict = Depends(get_current_user)):
    return list_folders(get_cfg().db_path_abs)


@router.post("/folders")
def add_folder(body: FolderBody, user: dict = Depends(require_admin)):
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "文件夹名不能为空")
    return create_folder(get_cfg().db_path_abs, name, body.parent_id)


@router.patch("/folders/{folder_id}")
def patch_folder(folder_id: int, body: FolderBody, user: dict = Depends(require_admin)):
    if not rename_folder(get_cfg().db_path_abs, folder_id, body.name):
        raise HTTPException(404, "文件夹不存在或名称为空")
    return {"updated": True}


@router.delete("/folders/{folder_id}")
def remove_folder(folder_id: int, user: dict = Depends(require_admin)):
    if not delete_folder(get_cfg().db_path_abs, folder_id):
        raise HTTPException(404, "文件夹不存在")
    return {"deleted": True}


@router.get("/chunk")
def chunk(source: str, chunk_index: int, user: dict = Depends(get_current_user)):
    """切片原文（v1.7）：按 (source, chunk_index) 定位，引用 popover 预览。

    旧版索引（v1.7 前入库）无 chunk_index 元数据 → 404，前端提示重新入库。
    """
    cfg = get_cfg()
    _visible_source_or_404(cfg, user, source)
    got = get_chunk_by_index(
        cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg), source, chunk_index
    )
    if got is None:
        raise HTTPException(404, "切片不存在或为旧版索引，请重新入库")
    return got


@router.get("/{source}/detail")
def doc_detail(source: str, user: dict = Depends(get_current_user)):
    """文档详情（v1.9，知识库空间详情面板）：元数据 + 节标题清单 + 索引状态。

    可见性闸复用 `_visible_source_or_404`（员工越权按不存在 404）；
    section_titles 供前端渲染「内容节」chips。
    """
    cfg = get_cfg()
    _visible_source_or_404(cfg, user, source)
    rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    row = next((r for r in rows if r["source"] == source), None)
    if row is None:
        raise HTTPException(404, "文档不在索引中")
    meta = list_doc_meta(cfg.db_path_abs).get(source) or {}
    path = Path(source)
    if not path.is_file():
        fallback = Path(cfg.data_dir_abs) / path.name
        path = fallback if fallback.is_file() else path
    visible = source in set(get_visibility(cfg.db_path_abs, "employee"))
    if user["role"] != "admin":
        visible = True  # 员工只看得到已授权文档，口径统一为可见
    indexed_at = meta.get("indexed_at")
    if not indexed_at and path.is_file():  # CLI 旧文档无元数据 → 文件 mtime 兜底
        indexed_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
    return {
        "source": source,
        "name": path.name,
        "ext": path.suffix.lstrip(".").lower(),
        "size": path.stat().st_size if path.is_file() else None,
        "chunks": row["chunks"],
        "section_count": len(row["sections"]),
        "section_titles": row["sections"],
        "visible": visible,
        "status": meta.get("status", "indexed"),
        "folder_id": meta.get("folder_id"),
        "indexed_at": indexed_at,
        "error": meta.get("error"),
    }


@router.get("/{source}/file")
def doc_file(source: str, user: dict = Depends(require_admin)):
    """原文下载（v1.9）：仅 `data_dir` 内文件，防任意路径读取。

    source 通常为绝对路径；文件已移动/删除时回退 `data_dir/<文件名>`。
    """
    cfg = get_cfg()
    path = Path(source)
    if not path.is_file():
        path = Path(cfg.data_dir_abs) / path.name
    data_dir = Path(cfg.data_dir_abs).resolve()
    try:
        resolved = path.resolve()
    except OSError:
        raise HTTPException(404, "源文件不存在")
    if not resolved.is_file() or data_dir not in resolved.parents:
        raise HTTPException(404, "源文件不存在")
    return FileResponse(str(resolved), filename=resolved.name)


@router.get("/{source}/chunks")
def doc_chunks(source: str, user: dict = Depends(get_current_user)):
    """切片真身列表（v1.7）：SQLite chunk 表按序输出，供切片抽屉浏览。

    origin=legacy 表示该文档尚无切片真身（v1.7 前入库未重索引），
    前端提示「重新入库后可浏览与编辑切片」。
    """
    cfg = get_cfg()
    _visible_source_or_404(cfg, user, source)
    rows = get_chunks(cfg.db_path_abs, source)
    return {"origin": "sqlite" if rows else "legacy", "chunks": rows}


@router.delete("/{source}")
def delete(source: str, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    task_id = create_task(cfg.db_path_abs, source, "delete")
    deleted = delete_by_source(source, cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    delete_doc_meta(cfg.db_path_abs, source)
    # 源文件同步清理（仅 data/ 内，避免误删外部目录文件）：否则删除后
    # 残留文件会被 CLI 批量入库重新扫回，且占用磁盘（E2E 实测发现）
    try:
        src = Path(source).resolve()
        data_dir = Path(cfg.data_dir_abs).resolve()
        if src.is_file() and data_dir in src.parents:
            src.unlink()
    except OSError:
        pass
    finish_task(cfg.db_path_abs, task_id, "done",
                [{"stage": "delete", "at": _now(), "chunks": deleted}])
    return {"deleted": deleted}


@router.post("/move")
def move_doc(body: MoveBody, user: dict = Depends(require_admin)):
    """文档归类（v1.7）：设置 / 清除所属文件夹（folder_id=None 移出）。

    v1.9.7：目标文件夹必须存在，否则 400——此前任意 id 都写入成功，
    库里会留下悬空 folder_id（前端显示为未归类但数据脏）。
    """
    if body.folder_id is not None and not folder_exists(
            get_cfg().db_path_abs, body.folder_id):
        raise HTTPException(400, "目标文件夹不存在")
    ok = set_doc_folder(get_cfg().db_path_abs, body.source, body.folder_id)
    if not ok:
        raise HTTPException(404, "文档不存在（请先重新入库生成元数据）")
    return {"moved": True}


# ===== 切片编辑（独立挂载 /api/chunks，见 app.py）=====


@chunk_router.put("/{chunk_id}")
def update_chunk(chunk_id: int, body: ChunkBody, user: dict = Depends(require_admin)):
    """切片编辑（v1.7）：SQLite 更新 → 重嵌入 → Chroma 同 chroma_id 覆盖。

    内容未变化时跳过重嵌入（changed=false）。
    """
    cfg = get_cfg()
    row = get_chunk(cfg.db_path_abs, chunk_id)
    if row is None:
        raise HTTPException(404, "切片不存在")
    if row["content"] == body.content:
        return {"updated": True, "changed": False}
    new_hash = hashlib.sha256(body.content.encode("utf-8")).hexdigest()
    loc = update_chunk_content(cfg.db_path_abs, chunk_id, body.content, new_hash)
    if loc is None:
        raise HTTPException(404, "切片不存在")
    collection = get_collection(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    if loc["chroma_id"]:
        collection.delete(ids=[loc["chroma_id"]])
        collection.add_documents(
            [Document(
                page_content=body.content,
                metadata={
                    "source": loc["doc_source"],
                    "section": loc["section"] or "",
                    "chunk_index": loc["chunk_index"],
                },
            )],
            ids=[loc["chroma_id"]],
        )
    return {"updated": True, "changed": True}
