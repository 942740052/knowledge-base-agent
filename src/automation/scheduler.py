"""自动化任务调度器（v1.12.0，对齐 WeKnora automations）。

职责：
- 调度数学：next_run_at / is_due（纯函数，now 显式注入，离线可测）
- 执行：run_one 复用对话内核（build_graph + invoke），产物落既有
  会话 / 审计 / 产物体系——运行结果就是一个普通会话（thread_id =
  ``auto-{automation_id}-{时间戳}``），不另造结果存储
- 通知：执行完成 / 失败给创建者落站内通知（db.create_notification）

设计约束：
- **免新依赖**：守护线程 + sleep 轮询（检查间隔 config.automation_check_seconds），
  不引入 APScheduler；调度数学为纯函数，测试直接调 run_due(now=...) 注入时钟；
- **错过窗口不补偿**：错过的 daily 到下一个窗口执行（重启不风暴）；
- **单 worker 口径**：多 uvicorn worker 会各自起线程重复调度（README 记录）；
- **离线不启动**：OfflineChatModel 产出无意义，调度器只在在线模式启动
  （测试仍可离线直接调 run_one / run_due 验证执行链路）。
"""

import threading
import time
from datetime import datetime, timedelta

from utils.logger import get_logger

logger = get_logger("automation.scheduler")

_ANSWER_PREVIEW_LEN = 120  # 运行记录摘要长度


def parse_daily_time(s: str | None) -> tuple[int, int] | None:
    """'HH:MM' → (hour, minute)；非法（空/越界/格式错）返回 None。"""
    if not s:
        return None
    parts = s.strip().split(":")
    if len(parts) != 2:
        return None
    try:
        h, m = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h, m


def next_run_at(auto: dict, now: datetime) -> datetime | None:
    """计算下一次应执行时间（供 is_due 判定）。

    - daily：今日 daily_time（已过则明日）；
    - interval：last_run_at + interval_minutes；**从未运行 → 返回 now**
      （新建即到期，首跑立即）。
    """
    stype = auto.get("schedule_type") or "daily"
    if stype == "daily":
        hm = parse_daily_time(auto.get("daily_time"))
        if hm is None:
            return None
        candidate = now.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
        return candidate if candidate > now else candidate + timedelta(days=1)
    # interval：以最近一次运行为基准
    last = auto.get("last_run_at")
    if not last:
        return now
    try:
        base = datetime.fromisoformat(last)
    except ValueError:
        return now
    return base + timedelta(minutes=int(auto.get("interval_minutes") or 60))


def is_due(auto: dict, now: datetime) -> bool:
    """是否到期应执行：enabled 且（从未运行 或 now ≥ next_run_at）。"""
    if not auto.get("enabled", False):
        return False
    nxt = next_run_at(auto, now)
    if nxt is None:
        return False
    return now >= nxt


def run_one(cfg, auto: dict, now: datetime) -> dict:
    """执行一条自动化（完整链路，异常转 failed 不外抛）。

    产物口径：新会话（thread_id = auto-{id}-{时间戳}）+ qa_record（图内
    audit_node 落库）+ automation_run 记录 + creator 通知。会话标题
    ``⏰ {名称} {MM-DD HH:MM}``；检索权限按 admin（创建者即管理员）。
    """
    from db import (
        create_automation_run,
        create_notification,
        finish_automation_run,
        rename_session,
        set_automation_run_state,
    )
    started = time.time()
    run_id = None
    db_path = cfg.db_path_abs
    title_stamp = now.strftime("%m-%d %H:%M")
    try:
        run_id = create_automation_run(db_path, auto["id"])
        from db import get_agent
        agent = get_agent(db_path, auto["agent_id"]) if auto.get("agent_id") else None
        if auto.get("agent_id") and agent is None:
            raise ValueError(f"智能体不存在：{auto['agent_id']}")
        from agent.graph import build_graph
        tid = f"auto-{auto['id']}-{now.strftime('%Y%m%d%H%M%S')}"
        graph = build_graph(
            cfg,
            {"id": auto["creator_id"], "username": f"auto:{auto['name']}",
             "role": "admin"},
            agent=agent,
        )
        final = graph.invoke(
            {"question": auto["question"]},
            {"configurable": {"thread_id": tid}},
        )
        answer = final.get("answer", "")
        route = final.get("route", "")
        rename_session(db_path, tid, f"⏰ {auto['name']} {title_stamp}")
        duration_ms = int((time.time() - started) * 1000)
        finish_automation_run(
            db_path, run_id, "done", tid, route,
            answer[:_ANSWER_PREVIEW_LEN], None, duration_ms,
        )
        set_automation_run_state(
            db_path, auto["id"], now.isoformat(timespec="seconds"), "done")
        create_notification(
            db_path, auto["creator_id"], "automation",
            f"自动化「{auto['name']}」执行完成",
            f"回答摘要：{answer[:80]}{'…' if len(answer) > 80 else ''}",
        )
        logger.info("自动化「%s」执行完成（route=%s，%dms）",
                    auto["name"], route, duration_ms)
        return {"status": "done", "session_id": tid, "run_id": run_id,
                "route": route}
    except Exception as e:  # noqa: BLE001 —— 执行失败落记录与通知，不影响调度器
        duration_ms = int((time.time() - started) * 1000)
        try:
            if run_id is not None:
                finish_automation_run(
                    db_path, run_id, "failed", None, None, None,
                    str(e), duration_ms,
                )
            set_automation_run_state(
                db_path, auto["id"], now.isoformat(timespec="seconds"), "failed")
            create_notification(
                db_path, auto["creator_id"], "automation",
                f"自动化「{auto['name']}」执行失败", str(e)[:200],
            )
        except Exception:  # noqa: BLE001 —— 收口失败只留日志
            logger.exception("自动化失败收口异常：%s", e)
        logger.warning("自动化「%s」执行失败：%s", auto.get("name"), e)
        return {"status": "failed", "run_id": run_id, "error": str(e)}


def run_due(cfg, now: datetime | None = None) -> list[dict]:
    """执行全部到期自动化（now 注入时钟，测试友好）。"""
    from db import init_db, list_automations
    init_db(cfg.db_path_abs)  # 老库兼容：四张新表幂等补齐
    now = now or datetime.now()
    results = []
    for auto in list_automations(cfg.db_path_abs):
        if not is_due(auto, now):
            continue
        results.append({"automation_id": auto["id"], "name": auto["name"],
                        **run_one(cfg, auto, now)})
    return results


def start_scheduler(cfg) -> threading.Thread:
    """启动调度守护线程（FastAPI lifespan 调用；离线/关闭则不启动）。

    返回线程对象（便于测试/调试 join）；循环体异常只记日志不断线程。
    """
    if cfg.offline or not cfg.automations_enabled:
        logger.info("自动化调度器未启动（offline=%s, enabled=%s）",
                    cfg.offline, cfg.automations_enabled)
        return None

    def _loop():
        logger.info("自动化调度器已启动（每 %ds 检查一次到期任务）",
                    cfg.automation_check_seconds)
        while True:
            try:
                run_due(cfg)
            except Exception:  # noqa: BLE001 —— 单轮异常不断线程
                logger.exception("自动化调度轮询异常")
            time.sleep(max(10, int(cfg.automation_check_seconds)))

    t = threading.Thread(target=_loop, name="automation-scheduler", daemon=True)
    t.start()
    return t
