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
from db import init_db
from document.indexer import get_collection
from guard.refuse import distance_to_similarity
from utils.logger import get_logger
from retrieval.retriever import search_with_score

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
    from db import list_kbs
    from retrieval.hybrid import vector_search_multi
    kbs = list_kbs(cfg.db_path_abs, enabled_only=True)
    if body.kb_id:
        kbs = [k for k in kbs if k["id"] == body.kb_id]
    collections = []
    for kb in kbs:
        try:
            collections.append(get_collection(
                kb["collection_name"], cfg.persist_dir_abs, get_embedder(cfg)))
        except Exception as e:  # noqa: BLE001 —— 单库不可达跳过
            # v1.39.1：ERROR + 堆栈留痕，不再静默降级。
            logger.error("知识库「%s」向量库不可达，跳过：%s", kb["name"], e, exc_info=True)
    if not collections:
        try:
            collections = [get_collection(
                cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))]
        except KeyError:
            collections = [get_collection(
                cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))]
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
    from document.indexer import list_sources
    rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    if user["role"] != "admin":
        visible = set(visible_sources(cfg.db_path_abs, user) or [])
        rows = [r for r in rows if r["source"] in visible]
    return {"doc_count": len(rows)}
