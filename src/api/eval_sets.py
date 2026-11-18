"""评测集管理路由（v1.22.0，FR-039 界面化）。

8 个接口全部管理端专属（require_admin）：
- GET    /api/eval-sets              列表（元信息）
- POST   /api/eval-sets              新建
- GET    /api/eval-sets/{id}         详情（含条目）
- PATCH  /api/eval-sets/{id}         编辑（items 整体替换）
- DELETE /api/eval-sets/{id}         删除
- POST   /api/eval-sets/import       导入 JSON 数组文件
- GET    /api/eval-sets/{id}/export  导出 JSON 数组
- POST   /api/eval-sets/{id}/run     触发评测（可选 kb_id）

评分逻辑复用 eval.metrics.run_eval，不另写一套；评测结果只返回当次，
不落库（无历史记录）。文件格式与 data/eval_dataset.json 一致，
CLI `eval --dataset` 不受影响。
"""

import json
import sqlite3

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from api.deps import get_cfg, require_admin
from config import get_embedder
from db import (
    create_eval_set,
    delete_eval_set,
    get_eval_set,
    get_kb,
    init_db,
    list_eval_sets,
    update_eval_set,
)
from eval.metrics import run_eval
from utils.logger import get_logger

router = APIRouter()

logger = get_logger("api.eval_sets")

# 节标题长度上限（功能规格 FR-039；不进 Config，作为领域常量）
SECTION_MAX_LEN = 100
DESCRIPTION_MAX_LEN = 200


class EvalItemModel(BaseModel):
    question: str = ""
    expected_section: str = ""
    expect_refusal: bool = False


class EvalSetBody(BaseModel):
    name: str = ""
    description: str = ""
    items: list[EvalItemModel] = Field(default_factory=list)


class RunBody(BaseModel):
    kb_id: int | None = None


def _validate_name(raw: str, cfg) -> str:
    """名称去空白后 1–eval_set_name_max_len 字符。"""
    name = (raw or "").strip()
    if not name:
        raise HTTPException(400, "评测集名称不能为空")
    if len(name) > cfg.eval_set_name_max_len:
        raise HTTPException(
            400, f"评测集名称不能超过 {cfg.eval_set_name_max_len} 字符"
        )
    return name


def _validate_items(raw_items: list[EvalItemModel], cfg) -> list[dict]:
    """条目校验：数量、问题长度、正向题必须有 expected_section、拒答题必须为空。"""
    if len(raw_items) > cfg.eval_set_max_items:
        raise HTTPException(
            400, f"评测集条目不能超过 {cfg.eval_set_max_items} 条"
        )
    items: list[dict] = []
    for idx, item in enumerate(raw_items, 1):
        question = (item.question or "").strip()
        section = (item.expected_section or "").strip()
        if not question:
            raise HTTPException(400, f"第 {idx} 题：问题不能为空")
        if len(question) > cfg.eval_question_max_len:
            raise HTTPException(
                400,
                f"第 {idx} 题：问题不能超过 {cfg.eval_question_max_len} 字符",
            )
        if len(section) > SECTION_MAX_LEN:
            raise HTTPException(
                400, f"第 {idx} 题：预期节标题不能超过 {SECTION_MAX_LEN} 字符"
            )
        if item.expect_refusal and section:
            raise HTTPException(
                400, f"第 {idx} 题：拒答题的预期节标题必须为空"
            )
        if not item.expect_refusal and not section:
            raise HTTPException(
                400, f"第 {idx} 题：正向题必须填写预期节标题"
            )
        items.append({
            "question": question,
            "expected_section": section,
            "expect_refusal": bool(item.expect_refusal),
        })
    return items


def _validate_description(raw: str) -> str:
    description = (raw or "").strip()
    if len(description) > DESCRIPTION_MAX_LEN:
        raise HTTPException(
            400, f"评测集描述不能超过 {DESCRIPTION_MAX_LEN} 字符"
        )
    return description


def _db(cfg) -> str:
    init_db(cfg.db_path_abs)  # 老库兼容（与其他入口一致的幂等纪律）
    return cfg.db_path_abs


def _ensure_name_free(db_path: str, name: str, exclude_id: int | None = None) -> None:
    """名称全局唯一（编辑时排除自身）。"""
    for row in list_eval_sets(db_path):
        if row["name"] == name and row["id"] != exclude_id:
            raise HTTPException(400, f"评测集名称已存在：{name}")


@router.get("")
def list_sets(user: dict = Depends(require_admin)):
    """评测集列表（名称升序，只返回元信息）。"""
    cfg = get_cfg()
    return {"items": list_eval_sets(_db(cfg))}


@router.post("")
def create_set(body: EvalSetBody, user: dict = Depends(require_admin)):
    """新建评测集。"""
    cfg = get_cfg()
    db_path = _db(cfg)
    name = _validate_name(body.name, cfg)
    description = _validate_description(body.description)
    items = _validate_items(body.items, cfg)
    _ensure_name_free(db_path, name)
    try:
        row = create_eval_set(db_path, name, description, items)
    except sqlite3.IntegrityError:
        raise HTTPException(400, f"评测集名称已存在：{name}")
    logger.info("评测集新建：id=%s name=%s items=%d", row["id"], name, len(items))
    return row


@router.get("/{eval_set_id}")
def get_set(eval_set_id: int, user: dict = Depends(require_admin)):
    """评测集详情（含条目）。"""
    cfg = get_cfg()
    row = get_eval_set(_db(cfg), eval_set_id)
    if row is None:
        raise HTTPException(404, "评测集不存在")
    return row


@router.patch("/{eval_set_id}")
def patch_set(eval_set_id: int, body: EvalSetBody,
              user: dict = Depends(require_admin)):
    """编辑评测集（字段可选；items 传入即整体替换）。"""
    cfg = get_cfg()
    db_path = _db(cfg)
    if get_eval_set(db_path, eval_set_id) is None:
        raise HTTPException(404, "评测集不存在")
    name = _validate_name(body.name, cfg) if body.name else None
    if name:
        _ensure_name_free(db_path, name, exclude_id=eval_set_id)
    description = _validate_description(body.description)
    # 空数组视为「不改条目」，与「清空到 0 题」区分（评测集必须有题）
    items = _validate_items(body.items, cfg) if body.items else None
    try:
        row = update_eval_set(
            db_path, eval_set_id, name=name,
            description=description, items=items,
        )
    except sqlite3.IntegrityError:
        raise HTTPException(400, f"评测集名称已存在：{name}")
    if row is None:
        raise HTTPException(404, "评测集不存在")
    return row


@router.delete("/{eval_set_id}")
def remove_set(eval_set_id: int, user: dict = Depends(require_admin)):
    """删除评测集。"""
    cfg = get_cfg()
    if not delete_eval_set(_db(cfg), eval_set_id):
        raise HTTPException(404, "评测集不存在")
    return {"ok": True}


@router.post("/import")
async def import_set(
    file: UploadFile = File(...),
    name: str = Form(""),
    description: str = Form(""),
    user: dict = Depends(require_admin),
):
    """导入 JSON 数组文件（与 data/eval_dataset.json 同格式）。"""
    cfg = get_cfg()
    db_path = _db(cfg)
    raw = await file.read(cfg.eval_import_max_bytes + 1)
    if len(raw) > cfg.eval_import_max_bytes:
        raise HTTPException(
            400, f"导入文件超过 {cfg.eval_import_max_bytes} 字节上限"
        )
    try:
        rows = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(400, "导入文件不是合法的 UTF-8 JSON")
    if not isinstance(rows, list):
        raise HTTPException(400, "导入文件必须是 JSON 数组")
    try:
        items = _validate_items([EvalItemModel(**r) for r in rows], cfg)
    except TypeError:
        raise HTTPException(400, "导入条目字段不合法")
    set_name = _validate_name(name or (file.filename or "").rsplit(".", 1)[0], cfg)
    description = _validate_description(description)
    _ensure_name_free(db_path, set_name)
    try:
        row = create_eval_set(db_path, set_name, description, items)
    except sqlite3.IntegrityError:
        raise HTTPException(400, f"评测集名称已存在：{set_name}")
    logger.info("评测集导入：id=%s name=%s items=%d", row["id"], set_name, len(items))
    return row


@router.get("/{eval_set_id}/export")
def export_set(eval_set_id: int, user: dict = Depends(require_admin)):
    """导出为 JSON 数组（可直接被 CLI `eval --dataset` 使用）。"""
    cfg = get_cfg()
    row = get_eval_set(_db(cfg), eval_set_id)
    if row is None:
        raise HTTPException(404, "评测集不存在")
    payload = json.dumps(row["items"], ensure_ascii=False, indent=2)
    return Response(
        content=payload,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="eval_set_{eval_set_id}.json"'
        },
    )


@router.post("/{eval_set_id}/run")
def run_set(eval_set_id: int, body: RunBody | None = None,
            user: dict = Depends(require_admin)):
    """触发评测（可选 kb_id，缺省默认库）；结果只返回当次，不落库。"""
    from document.indexer import get_collection
    from eval.dataset import EvalItem

    cfg = get_cfg()
    db_path = _db(cfg)
    row = get_eval_set(db_path, eval_set_id)
    if row is None:
        raise HTTPException(404, "评测集不存在")

    collection_name = cfg.collection_name
    kb_id = body.kb_id if body else None
    if kb_id is not None:
        kb = get_kb(db_path, kb_id)
        if kb is None:
            raise HTTPException(404, "目标知识库不存在")
        collection_name = kb["collection_name"]

    items = [
        EvalItem(
            question=it["question"],
            expected_section=it.get("expected_section", ""),
            expect_refusal=bool(it.get("expect_refusal", False)),
        )
        for it in row["items"]
    ]
    if not items:
        raise HTTPException(400, "评测集没有条目，无法评测")
    try:
        collection = get_collection(
            collection_name, cfg.persist_dir_abs, get_embedder(cfg)
        )
        report = run_eval(items, collection, cfg)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 —— 统一降级为 400，避免裸 500
        logger.warning("评测执行失败：%s", exc)
        raise HTTPException(400, f"评测执行失败：{exc}")
    logger.info("评测触发：id=%s kb=%s total=%d", eval_set_id, collection_name,
                report.total)
    return {
        "hit_rate": report.hit_rate,
        "refusal_accuracy": report.refusal_accuracy,
        "total": report.total,
        "details": report.details,
    }
