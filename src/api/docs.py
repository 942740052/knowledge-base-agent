"""文档管理路由（v1.1 演进，LLD §1.10.4）。

`GET /api/docs` 来源列表（按可见性过滤）；`POST /api/docs` 上传入库（admin）；
`DELETE /api/docs/{source}` 按来源删除（admin）。业务内核复用 document 模块。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from config import get_embedder
from db import get_visibility
from document.indexer import add_documents, delete_by_source, list_sources
from document.loader import load_document
from document.splitter import build_splitter, split_documents

router = APIRouter()


class DeleteBody(BaseModel):
    source: str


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


@router.delete("/{source}")
def delete(source: str, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    deleted = delete_by_source(source, cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    return {"deleted": deleted}
