"""文档管理路由（v1.1 演进，LLD §1.10.4）。

`GET /api/docs` 来源列表（按可见性过滤）；`POST /api/docs` 上传入库（admin）；
`DELETE /api/docs/{source}` 按来源删除（admin）；`GET /api/docs/chunk`
切片原文预览（v1.7 引用 popover，按可见性过滤）。业务内核复用 document 模块。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from config import get_embedder
from db import get_visibility
from document.indexer import (
    add_documents,
    delete_by_source,
    get_chunk_by_index,
    list_sources,
)
from document.loader import load_document
from document.splitter import build_splitter, split_documents

router = APIRouter()


class DeleteBody(BaseModel):
    source: str


def _visible_source_or_404(cfg, user: dict, source: str) -> None:
    """可见性闸（FR-029）：employee 仅可见已授权来源，否则按不存在处理
    （不泄露存在性，与检索口径一致）。"""
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        if source not in visible:
            raise HTTPException(404, "切片不存在")


@router.get("")
def list_docs(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    # 可见性过滤（FR-029）：admin 全量；employee 仅可见已授权来源
    if user["role"] != "admin":
        visible = set(get_visibility(cfg.db_path_abs, "employee"))
        rows = [r for r in rows if r["source"] in visible]
    return rows


@router.post("")
def upload(file: UploadFile, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    name = Path(file.filename or "").name or "unnamed"
    dest = Path(cfg.data_dir_abs) / name
    dest.write_bytes(file.file.read())
    docs = load_document(str(dest))
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    result = add_documents(
        chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir_abs
    )
    return {"added": result["added"], "updated": result["updated"], "created": result["created"]}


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


@router.delete("/{source}")
def delete(source: str, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    deleted = delete_by_source(source, cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    return {"deleted": deleted}
