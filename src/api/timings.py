"""全链路分段计时查询路由（v1.28.0，观测）。

四个只读接口，均管理端专属：
- GET /api/timings?limit=50          最近 N 条请求的分段记录（倒序）
- GET /api/timings/stats?limit=500   按段聚合 p50/p95/max/mean
- GET /api/timings/gateway-stats     网关路由分布 + 分段耗时 + KPI（v1.52.0）
- GET /api/timings/{request_id}      按请求 id 精确查一条

数据源为 `timing_log_path` 指向的 JSONL（一行一请求），由
`obs.timing.finish()` 写入；本路由只读，不做任何计算口径改写。
注意：gateway-stats 必须注册在通配路由 `/{request_id:path}` 之前，
否则会被通配吞掉。
"""

import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from api.deps import get_cfg, require_admin
from obs import timing

router = APIRouter()


@router.get("")
def list_timings(
    limit: int = Query(50, ge=1, le=1000),
    cfg=Depends(get_cfg),
    _user=Depends(require_admin),
):
    """最近 N 条分段计时记录（新的在前）。"""
    return {
        "enabled": bool(getattr(cfg, "timing_enabled", True)),
        "log_path": getattr(cfg, "timing_log_path", "logs/timing.jsonl"),
        "items": timing.recent(limit, cfg),
    }


@router.get("/stats")
def timing_stats(
    limit: int = Query(500, ge=1, le=5000),
    cfg=Depends(get_cfg),
    _user=Depends(require_admin),
):
    """按段聚合 p50 / p95 / max / mean（仅统计出现过该段的请求）。"""
    records = timing.recent(limit, cfg)
    return {
        "n": len(records),
        "segments": timing.stats(records),
    }


@router.get("/gateway-stats")
def gateway_stats(
    hours: int = Query(24, ge=1, le=720),
    cfg=Depends(get_cfg),
    _user=Depends(require_admin),
):
    """网关调用路由统计（v1.52.0，管理端拓扑页）：路由分布 + 分段耗时 + KPI。

    双源分离不双计（LLD §21.1）：route_stats 走 qa_record SQL（覆盖全部
    落库问答），segment_stats 走 timing.jsonl（仅问答计时样本，窗口内
    cap 1000 条）。进程内 TTL 缓存 60s（同 chat.py 趋势缓存模式）。
    """
    from db import route_stats

    hours = max(1, min(hours, 720))
    key = (cfg.db_path_abs, hours)
    now = time.monotonic()
    cached = _GATEWAY_CACHE.get(key)
    if cached and now - cached[0] < _GATEWAY_TTL:
        return cached[1]

    route_data = route_stats(cfg.db_path_abs, hours)
    # timing.jsonl 窗口过滤：ts 与 since 均为本地 ISO 秒级字符串，可直接比较
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    records = [r for r in timing.recent(1000, cfg) if r.get("ts", "") >= since]
    segment_stats = timing.stats(records)

    user_stats = segment_stats.get("_user") or {}
    total_stats = segment_stats.get("_total") or {}
    data = {
        "window_hours": hours,
        "timing_enabled": bool(getattr(cfg, "timing_enabled", True)),
        "n_records": len(records),
        "route_total": route_data["total"],
        "route_stats": route_data["items"],
        "segment_stats": segment_stats,
        "kpi": {
            "total": route_data["total"],
            "timing_n": len(records),
            "avg_ms": total_stats.get("mean"),
            "ttft_p50": (user_stats.get("ttft_ms") or {}).get("p50"),
            "refuse_rate": route_data["refuse_rate"],
        },
    }
    _GATEWAY_CACHE[key] = (now, data)
    return data


# v1.52.0 网关路由统计缓存：(db_path, hours) → (取数时刻, payload)。
# 与 chat.py 会话趋势缓存同款：进程内 TTL 60s，管理端拓扑页对实时性
# 要求低，管理员反复切换/刷新页面不重复聚合。
_GATEWAY_CACHE: dict[tuple, tuple] = {}
_GATEWAY_TTL = 60


@router.get("/{request_id:path}")
def get_timing(
    request_id: str,
    cfg=Depends(get_cfg),
    _user=Depends(require_admin),
):
    """按 request_id 精确查询一条分段记录。"""
    record = timing.find(request_id, cfg)
    if record is None:
        raise HTTPException(status_code=404, detail="未找到该请求的分段记录")
    return record
