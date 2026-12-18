"""Wiki 路由（v1.7 Stage4，对齐 WeKnora Wiki + 知识图谱）。

页面：`GET /api/wiki/pages` 列表、`GET /api/wiki/pages/{id}` 详情（Markdown
全文）、`DELETE /api/wiki/pages/{id}` 删除（admin，级联清理关联边）。
生成：`POST /api/wiki/generate`（admin，选文档批量生成，BackgroundTasks）；
`POST /api/wiki/pages/{id}/retry` 失败页重试。
图谱：`GET /api/wiki/graph` 节点 + 边（前端自绘 SVG 力导向）。
"""

from collections import Counter

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (
    claim_wiki_retry,
    create_wiki_page,
    delete_wiki_page,
    get_wiki_page,
    list_wiki_edges,
    list_wiki_pages,
)
from wiki.access import can_read_wiki_page, visible_wiki_pages, wiki_source_keys, wiki_visible_sources
from wiki.generator import WIKI_LINK, generate_page_task

router = APIRouter()


class GenerateBody(BaseModel):
    title: str
    sources: list[str]


@router.get("/pages")
def pages(user: dict = Depends(get_current_user)):
    """页面列表和关联数遵循源文档可见性。"""
    cfg = get_cfg()
    rows = visible_wiki_pages(cfg, user)
    counts = Counter(edge["src_page_id"] for edge in _visible_edges(cfg.db_path_abs, rows))
    if user["role"] == "admin":
        shared = wiki_visible_sources(cfg, {"role": "employee"})
        return [{**page, "links": counts[page["id"]],
                 "employee_visible": can_read_wiki_page(page, page["sources"], shared)}
                for page in rows]
    return [{**page, "links": counts[page["id"]]} for page in rows]


@router.get("/pages/{page_id}")
def page_detail(page_id: int, user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    got = get_wiki_page(cfg.db_path_abs, page_id)
    if got is None:
        raise HTTPException(404, "页面不存在")
    visible = wiki_visible_sources(cfg, user)
    sources = wiki_source_keys(got, cfg)
    if not can_read_wiki_page(got, sources, visible):
        raise HTTPException(404, "页面不存在")
    got["sources"] = sources
    if visible is not None:
        all_pages = list_wiki_pages(cfg.db_path_abs)
        readable_titles = {
            row["title"] for row in all_pages
            if can_read_wiki_page(row, wiki_source_keys(row, cfg), visible)
        }
        private_titles = {row["title"] for row in all_pages} - readable_titles
        got["content_md"] = WIKI_LINK.sub(
            lambda match: "关联页面" if match.group(1).strip() in private_titles else match.group(0),
            got["content_md"] or "",
        )
    else:
        shared = wiki_visible_sources(cfg, {"role": "employee"})
        got["employee_visible"] = can_read_wiki_page(got, sources, shared)
    return got


@router.post("/generate")
def generate(body: GenerateBody, background: BackgroundTasks,
             user: dict = Depends(require_admin)):
    """生成 Wiki 页（admin）：登记 generating 行 → 后台生成 → ready/failed。"""
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "页面标题不能为空")
    sources = list(dict.fromkeys(source.strip() for source in body.sources if source.strip()))
    if not sources:
        raise HTTPException(400, "请至少选择一个源文档")
    cfg = get_cfg()
    page = create_wiki_page(cfg.db_path_abs, title, sources)
    background.add_task(generate_page_task, cfg, page["id"], title, sources)
    return page


@router.post("/pages/{page_id}/retry")
def retry(page_id: int, background: BackgroundTasks,
          user: dict = Depends(require_admin)):
    """失败页重试（admin）：复用原 sources 重新走生成任务。"""
    cfg = get_cfg()
    page = get_wiki_page(cfg.db_path_abs, page_id)
    if page is None:
        raise HTTPException(404, "页面不存在")
    if not wiki_source_keys(page, cfg):
        raise HTTPException(400, "该页面没有源文档记录，请删除后重新生成")
    if not claim_wiki_retry(cfg.db_path_abs, page_id):
        raise HTTPException(409, "该页面正在生成中或状态已变更")
    background.add_task(
        generate_page_task, cfg, page_id, page["title"], page["sources"]
    )
    return {"retrying": True}


@router.delete("/pages/{page_id}")
def remove(page_id: int, user: dict = Depends(require_admin)):
    if not delete_wiki_page(get_cfg().db_path_abs, page_id):
        raise HTTPException(404, "页面不存在")
    return {"deleted": True}


@router.get("/graph")
def graph(user: dict = Depends(get_current_user)):
    """知识图谱数据：wiki 页为节点、[[关联]] 为边（前端自绘力导向）。"""
    cfg = get_cfg()
    rows = visible_wiki_pages(cfg, user)
    return {
        "nodes": [
            {"id": p["id"], "title": p["title"], "status": p["status"]}
            for p in rows if p["status"] == "ready"
        ],
        "edges": _visible_edges(cfg.db_path_abs, rows),
    }


def _visible_edges(db_path: str, rows: list[dict]) -> list[dict]:
    ready_ids = {row["id"] for row in rows if row["status"] == "ready"}
    return [edge for edge in list_wiki_edges(db_path)
            if edge["src_page_id"] in ready_ids and edge["dst_page_id"] in ready_ids]
