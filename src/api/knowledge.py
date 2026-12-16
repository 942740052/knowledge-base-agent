"""知识库语义搜索路由（v1.16.0，对齐 WeKnora knowledge-search）。

对知识库切片做语义检索（非问答）：复用检索内核 search_with_score，
可见性走 FR-029 口径（admin 全量 / employee 授权列表，检索恒空不泄露
存在性）。前端独立搜索页直达切片原文。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_cfg, get_current_user
from auth import visible_sources
from config import get_embedder
from db import init_db, list_kbs
from document.indexer import get_collection, list_collection_sources
from utils.logger import get_logger

router = APIRouter()

logger = get_logger("api.knowledge")


class SearchBody(BaseModel):
    query: str = ""
    top_k: int = Field(default=10, ge=1, le=20)
    kb_id: int | None = None  # v1.17：限定知识库（None = 全部启用库）


@router.post("/search")
def search(body: SearchBody, user: dict = Depends(get_current_user)):
    """语义检索知识库切片（登录即可，按角色可见性过滤）。

    返回按相似度降序的切片列表（content 为切片全文，前端折叠展示）。
    """
    query = (body.query or "").strip()
    if not query:
        raise HTTPException(400, "搜索词不能为空")
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容（与其他入口一致的幂等纪律）
    # v1.17 多知识库：全部启用库（可选 kb_id 过滤）逐库检索跨库归并
    from retrieval.hybrid import vector_search_multi
    kbs = list_kbs(cfg.db_path_abs, enabled_only=True)
    if body.kb_id:
        kbs = [k for k in kbs if k["id"] == body.kb_id]
        if not kbs:
            raise HTTPException(404, "所选知识库不存在或已停用")
    collections = []
    embedder = get_embedder(cfg) if kbs else None
    for kb in kbs:
        try:
            collections.append(get_collection(
                kb["collection_name"], cfg.persist_dir_abs, embedder))
        except Exception:
            # v1.39.1：ERROR + 堆栈留痕，不再静默降级。
            logger.exception("知识库「%s」向量库不可达，跳过", kb["name"])
    if kbs and not collections:
        raise HTTPException(503, "知识库暂时不可用，请稍后重试")
    visible = visible_sources(cfg.db_path_abs, user)
    hits = vector_search_multi(query, collections, min(body.top_k, 20), visible)
    results = []
    for doc, sim in hits:
        meta = doc.metadata or {}
        source = meta.get("source", "")
        results.append({
            "source": source,
            "name": source.replace("\\", "/").rsplit("/", 1)[-1],
            "chunk_index": meta.get("chunk_index"),
            "section": meta.get("section", ""),
            "content": doc.page_content,
            "similarity": round(sim, 4),
        })
    results.sort(key=lambda r: -r["similarity"])
    return {"query": query, "count": len(results), "results": results}


@router.get("/hint")
def hint(user: dict = Depends(get_current_user)):
    """文档计数（空库前端引导用；admin 全量 / employee 可见口径）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    visible = visible_sources(cfg.db_path_abs, user)
    allowed = set(visible) if visible is not None else None
    sources = set()
    for kb in list_kbs(cfg.db_path_abs, enabled_only=True):
        coll = get_collection(kb["collection_name"], cfg.persist_dir_abs, None)
        sources.update(row["source"] for row in list_collection_sources(coll)
                       if allowed is None or row["source"] in allowed)
    return {"doc_count": len(sources)}
