"""Wiki 路由（v1.7 Stage4，对齐 WeKnora Wiki + 知识图谱）。

页面：`GET /api/wiki/pages` 列表、`GET /api/wiki/pages/{id}` 详情（Markdown
全文）、`DELETE /api/wiki/pages/{id}` 删除（admin，级联清理关联边）。
生成：`POST /api/wiki/generate`（admin，选文档批量生成，BackgroundTasks）；
`POST /api/wiki/pages/{id}/retry` 失败页重试。
图谱：`GET /api/wiki/graph` 节点 + 边（前端自绘 SVG 力导向）。
"""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, get_current_user, require_admin
from db import (
    create_wiki_page,
    delete_wiki_page,
    get_wiki_page,
    list_wiki_edges,
    list_wiki_pages,
)
from wiki.generator import generate_page_task

router = APIRouter()


class GenerateBody(BaseModel):
    title: str
    sources: list[str]


@router.get("/pages")
def pages(user: dict = Depends(get_current_user)):
    """页面列表：全部登录用户可读（内容源自知识库，口径同知识库概览）。"""
    return list_wiki_pages(get_cfg().db_path_abs)


@router.get("/pages/{page_id}")
def page_detail(page_id: int, user: dict = Depends(get_current_user)):
    got = get_wiki_page(get_cfg().db_path_abs, page_id)
    if got is None:
        raise HTTPException(404, "页面不存在")
    return got


@router.post("/generate")
def generate(body: GenerateBody, background: BackgroundTasks,
             user: dict = Depends(require_admin)):
    """生成 Wiki 页（admin）：登记 generating 行 → 后台生成 → ready/failed。"""
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "页面标题不能为空")
    if not body.sources:
        raise HTTPException(400, "请至少选择一个源文档")
    cfg = get_cfg()
    page = create_wiki_page(cfg.db_path_abs, title, body.sources)
    background.add_task(generate_page_task, cfg, page["id"], title, body.sources)
    return page


@router.post("/pages/{page_id}/retry")
def retry(page_id: int, background: BackgroundTasks,
          user: dict = Depends(require_admin)):
    """失败页重试（admin）：复用原 sources 重新走生成任务。"""
    cfg = get_cfg()
    page = get_wiki_page(cfg.db_path_abs, page_id)
    if page is None:
        raise HTTPException(404, "页面不存在")
    if page["status"] == "generating":
        raise HTTPException(409, "该页面正在生成中")
    if not page["sources"]:
        raise HTTPException(400, "该页面没有源文档记录，请删除后重新生成")
    update_status(page_id, cfg)
    background.add_task(
        generate_page_task, cfg, page_id, page["title"], page["sources"]
    )
    return {"retrying": True}


def update_status(page_id: int, cfg) -> None:
    from db import update_wiki_page

    update_wiki_page(cfg.db_path_abs, page_id, "generating", error=None)


@router.delete("/pages/{page_id}")
def remove(page_id: int, user: dict = Depends(require_admin)):
    if not delete_wiki_page(get_cfg().db_path_abs, page_id):
        raise HTTPException(404, "页面不存在")
    return {"deleted": True}


@router.get("/graph")
def graph(user: dict = Depends(get_current_user)):
    """知识图谱数据：wiki 页为节点、[[关联]] 为边（前端自绘力导向）。"""
    cfg = get_cfg()
    return {
        "nodes": [
            {"id": p["id"], "title": p["title"], "status": p["status"]}
            for p in list_wiki_pages(cfg.db_path_abs)
        ],
        "edges": list_wiki_edges(cfg.db_path_abs),
    }
