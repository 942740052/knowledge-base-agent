"""知识库注册中心路由（v1.17.0，对齐 WeKnora 多 KB 架构）。

每库独立 Chroma collection + 类型（document/faq）+ 分块参数；
CRUD + 删除闸（有文档拒删）。上传/检索按 kb 引用（api/docs.py、
api/chat.py、api/knowledge.py）。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_cfg, get_current_user, require_admin
from db import (
    count_kb_docs,
    create_kb,
    delete_kb,
    get_kb,
    get_kb_by_collection,
    init_db,
    list_kbs,
    update_kb,
)

router = APIRouter()


class KbBody(BaseModel):
    name: str = ""
    description: str = ""
    kb_type: str = "document"
    collection_name: str = ""
    chunk_size: int = Field(default=600, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=1000)
    enabled: bool = True


def _validate(cfg, body: KbBody, exclude_id: int | None = None) -> None:
    """创建/更新共用校验（违者 400）。"""
    if not body.name.strip():
        raise HTTPException(400, "名称不能为空")
    if body.kb_type not in ("document", "faq"):
        raise HTTPException(400, "知识库类型仅支持 document / faq")
    if body.chunk_overlap >= body.chunk_size:
        raise HTTPException(400, "chunk_overlap 必须小于 chunk_size")
    if not body.collection_name.strip():
        raise HTTPException(400, "collection_name 不能为空")
    import re
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,60}", body.collection_name.strip()):
        raise HTTPException(400, "collection_name 需为字母开头，仅含字母/数字/_/-（2–61 位）")
    existing = get_kb_by_collection(cfg.db_path_abs, body.collection_name.strip())
    if existing and existing["id"] != exclude_id:
        raise HTTPException(400, "同名 collection 已被其他知识库使用")


@router.get("")
def list_all(enabled: int | None = None, user: dict = Depends(get_current_user)):
    """v1.47.2：只读列表开放给全部登录用户（对话页 @ 限定知识库需要库元数据）；
    增删改仍 require_admin。只回库元数据（名称/描述/类型/chunk 参数），无敏感内容。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：knowledge_base 表 + 默认种子幂等
    return list_kbs(cfg.db_path_abs, enabled_only=bool(enabled))


@router.post("")
def create(body: KbBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    _validate(cfg, body)
    row = create_kb(
        cfg.db_path_abs, name=body.name.strip(), description=body.description.strip(),
        kb_type=body.kb_type, collection_name=body.collection_name.strip(),
        chunk_size=body.chunk_size, chunk_overlap=body.chunk_overlap,
        creator_id=user["id"],
    )
    return row


@router.patch("/{kb_id}")
def patch(kb_id: int, body: KbBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_kb(cfg.db_path_abs, kb_id) is None:
        raise HTTPException(404, "知识库不存在")
    _validate(cfg, body, exclude_id=kb_id)
    update_kb(cfg.db_path_abs, kb_id, {
        "name": body.name.strip(), "description": body.description.strip(),
        "kb_type": body.kb_type, "chunk_size": body.chunk_size,
        "chunk_overlap": body.chunk_overlap, "enabled": int(body.enabled),
    })
    return get_kb(cfg.db_path_abs, kb_id)


@router.delete("/{kb_id}")
def remove(kb_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    kb = get_kb(cfg.db_path_abs, kb_id)
    if kb is None:
        raise HTTPException(404, "知识库不存在")
    docs = count_kb_docs(cfg.db_path_abs, kb_id)
    if docs:
        raise HTTPException(400, f"该库还有 {docs} 篇文档，请先删除或迁移后再删除知识库")
    delete_kb(cfg.db_path_abs, kb_id)
    return {"deleted": True}
