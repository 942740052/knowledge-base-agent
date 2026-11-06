"""评测异步任务（v1.28.0，工程完备性）。

背景：v1.22.0 的 `POST /api/eval-sets/{id}/run` 是同步阻塞调用，题一多就
触发网关超时。本模块提供「提交即返回 task_id + 轮询查进度/结果」的异步形态，
底层仍复用 `eval.metrics.run_eval`（同一套检索/判定口径），保证与同步版
逐题同分。

接口（均管理端专属）：
- POST /api/eval-sets/{id}/run-async   提交任务 → {"task_id", "status"}
- GET  /api/eval-tasks/{task_id}       查询进度与结果
- GET  /api/eval-tasks                 最近任务列表

任务状态存内存（进程级），按 eval_task_ttl_hours 惰性清理；进程重启后
未完成任务丢失（评测本身可重跑，不落库是既定口径）。
"""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg, require_admin
from db import get_eval_set, get_kb, init_db
from eval.dataset import EvalItem
from eval.metrics import run_eval
from utils.logger import get_logger

router = APIRouter()
logger = get_logger("api.eval_tasks")

_LOCK = threading.Lock()
_TASKS: dict[str, "EvalTask"] = {}
_EXECUTOR: ThreadPoolExecutor | None = None
_EXECUTOR_WORKERS: int = 0


class RunAsyncBody(BaseModel):
    kb_id: int | None = None


@dataclass
class EvalTask:
    task_id: str
    eval_set_id: int
    eval_set_name: str
    status: str                      # queued / running / done / failed
    total: int
    completed: int = 0
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    result: dict | None = None
    error: str | None = None

    def public(self) -> dict:
        data = asdict(self)
        data["progress"] = {
            "completed": self.completed,
            "total": self.total,
            "percent": round(self.completed / self.total * 100, 1) if self.total else 0.0,
        }
        return data


def _prune(cfg) -> None:
    ttl = max(1, int(cfg.eval_task_ttl_hours)) * 3600
    cutoff = time.time() - ttl
    for tid in [k for k, v in _TASKS.items()
                if (v.finished_at or v.created_at) < cutoff]:
        _TASKS.pop(tid, None)


def _executor(cfg) -> ThreadPoolExecutor:
    global _EXECUTOR, _EXECUTOR_WORKERS
    workers = max(1, int(cfg.eval_task_max_workers))
    if _EXECUTOR is None or _EXECUTOR_WORKERS != workers:
        _EXECUTOR = ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="eval-task")
        _EXECUTOR_WORKERS = workers
    return _EXECUTOR


def _run_job(task_id: str, items, collection_name: str, cfg) -> None:
    """后台执行：与同步版同一条 run_eval 链路，仅额外回报进度。"""
    from config import get_embedder
    from document.indexer import get_collection

    with _LOCK:
        task = _TASKS.get(task_id)
    if task is None:
        return
    task.status = "running"
    task.started_at = time.time()

    def _tick(completed: int, total: int) -> None:
        task.completed = completed

    try:
        collection = get_collection(
            collection_name, cfg.persist_dir_abs, get_embedder(cfg))
        report = run_eval(items, collection, cfg, progress_cb=_tick)
        task.result = {
            "hit_rate": report.hit_rate,
            "refusal_accuracy": report.refusal_accuracy,
            "total": report.total,
            "details": report.details,
        }
        task.status = "done"
        logger.info("异步评测完成：task=%s eval_set=%s total=%d",
                    task_id, task.eval_set_id, report.total)
    except Exception as exc:  # noqa: BLE001 —— 任务失败只落状态，不抛回请求线程
        task.error = str(exc)
        task.status = "failed"
        logger.warning("异步评测失败：task=%s err=%s", task_id, exc)
    finally:
        task.finished_at = time.time()


def submit_eval_task(cfg, eval_set_id: int, kb_id: int | None = None) -> dict:
    """提交异步评测（供路由调用；单独抽出便于脚本内复用与对照测试）。"""
    db_path = cfg.db_path_abs
    init_db(db_path)
    row = get_eval_set(db_path, eval_set_id)
    if row is None:
        raise HTTPException(404, "评测集不存在")

    collection_name = cfg.collection_name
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

    task_id = uuid.uuid4().hex
    task = EvalTask(
        task_id=task_id,
        eval_set_id=eval_set_id,
        eval_set_name=row["name"],
        status="queued",
        total=len(items),
    )
    with _LOCK:
        _prune(cfg)
        _TASKS[task_id] = task
    _executor(cfg).submit(_run_job, task_id, items, collection_name, cfg)
    logger.info("异步评测已提交：task=%s eval_set=%s items=%d collection=%s",
                task_id, eval_set_id, len(items), collection_name)
    return {"task_id": task_id, "status": task.status, "total": task.total}


@router.post("/eval-sets/{eval_set_id}/run-async")
def run_async(eval_set_id: int, body: RunAsyncBody | None = None,
              user: dict = Depends(require_admin)):
    """提交异步评测任务，立即返回 task_id（不阻塞请求）。"""
    cfg = get_cfg()
    return submit_eval_task(cfg, eval_set_id, body.kb_id if body else None)


@router.get("/eval-tasks")
def list_tasks(user: dict = Depends(require_admin)):
    """最近任务列表（创建时间倒序）。"""
    cfg = get_cfg()
    with _LOCK:
        _prune(cfg)
        rows = sorted(_TASKS.values(), key=lambda t: t.created_at, reverse=True)
    return {"items": [t.public() for t in rows]}


@router.get("/eval-tasks/{task_id}")
def get_task(task_id: str, user: dict = Depends(require_admin)):
    """查询任务进度与结果。"""
    with _LOCK:
        task = _TASKS.get(task_id)
    if task is None:
        raise HTTPException(404, "任务不存在或已过期")
    return task.public()
