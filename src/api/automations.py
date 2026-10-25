"""自动化任务路由（v1.12.0，对齐 WeKnora automations）。

`GET /api/automations` 列表（含执行计数）；`POST / PATCH / DELETE` 管理
（仅 admin）；`POST /{id}/run` 立即执行（同步复用调度器 run_one，回答
生成需数秒）；`GET /{id}/runs` 运行历史。调度数学与执行见
`src/automation/scheduler.py`（守护线程由 app lifespan 启动）。
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_cfg, require_admin
from db import (
    create_automation,
    delete_automation,
    get_agent,
    get_automation,
    init_db,
    list_automation_runs,
    list_automations,
    update_automation,
)
from automation.scheduler import parse_daily_time, run_one

router = APIRouter()

# interval 分钟数范围：下限 5 防秒级风暴；上限 1440 = 24h（更长的用 daily）
INTERVAL_RANGE = (5, 1440)


class AutomationBody(BaseModel):
    name: str = ""
    agent_id: int | None = None
    question: str = ""
    schedule_type: str = "daily"
    daily_time: str | None = None          # 'HH:MM'（本地时区）
    interval_minutes: int = Field(default=60, ge=5, le=1440)
    enabled: bool = True


def _validate(cfg, body: AutomationBody) -> None:
    """创建/更新共用的字段校验（违者 400）。"""
    if not body.name.strip():
        raise HTTPException(400, "名称不能为空")
    if not body.question.strip():
        raise HTTPException(400, "执行问题不能为空")
    if body.schedule_type not in ("daily", "interval"):
        raise HTTPException(400, "schedule_type 仅支持 daily / interval")
    if body.schedule_type == "daily" and parse_daily_time(body.daily_time) is None:
        raise HTTPException(400, "daily 计划需合法的 HH:MM（如 09:00）")
    if body.schedule_type == "interval" and not (
        INTERVAL_RANGE[0] <= body.interval_minutes <= INTERVAL_RANGE[1]
    ):
        raise HTTPException(
            400, f"interval_minutes 需为 {INTERVAL_RANGE[0]}-{INTERVAL_RANGE[1]} 的整数")
    if body.agent_id is not None and get_agent(cfg.db_path_abs, body.agent_id) is None:
        raise HTTPException(400, "智能体不存在")


@router.get("")
def list_all(user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：四张新表幂等补齐
    return list_automations(cfg.db_path_abs)


@router.post("")
def create(body: AutomationBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    _validate(cfg, body)
    row = create_automation(
        cfg.db_path_abs, name=body.name.strip(), agent_id=body.agent_id,
        question=body.question.strip(), schedule_type=body.schedule_type,
        daily_time=body.daily_time if body.schedule_type == "daily" else None,
        interval_minutes=body.interval_minutes, creator_id=user["id"],
    )
    return row


@router.patch("/{automation_id}")
def patch(automation_id: int, body: AutomationBody,
          user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_automation(cfg.db_path_abs, automation_id) is None:
        raise HTTPException(404, "自动化不存在")
    _validate(cfg, body)
    ok = update_automation(cfg.db_path_abs, automation_id, {
        "name": body.name.strip(),
        "agent_id": body.agent_id,
        "question": body.question.strip(),
        "schedule_type": body.schedule_type,
        "daily_time": body.daily_time if body.schedule_type == "daily" else None,
        "interval_minutes": body.interval_minutes,
        "enabled": int(body.enabled),
    })
    return {"updated": ok}


@router.delete("/{automation_id}")
def remove(automation_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    deleted = delete_automation(cfg.db_path_abs, automation_id)
    if not deleted:
        raise HTTPException(404, "自动化不存在")
    return {"deleted": True}


@router.post("/{automation_id}/run")
def run_now(automation_id: int, user: dict = Depends(require_admin)):
    """立即执行（同步）：复用调度器 run_one，回答生成需数秒。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    auto = get_automation(cfg.db_path_abs, automation_id)
    if auto is None:
        raise HTTPException(404, "自动化不存在")
    from datetime import datetime
    result = run_one(cfg, auto, datetime.now())
    if result["status"] != "done":
        raise HTTPException(500, f"执行失败：{result.get('error', '未知错误')}")
    return result


@router.get("/{automation_id}/runs")
def runs(automation_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if get_automation(cfg.db_path_abs, automation_id) is None:
        raise HTTPException(404, "自动化不存在")
    return list_automation_runs(cfg.db_path_abs, automation_id)
