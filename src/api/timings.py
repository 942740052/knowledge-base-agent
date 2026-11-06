"""全链路分段计时查询路由（v1.28.0，观测）。

两个只读接口，均管理端专属：
- GET /api/timings?limit=50          最近 N 条请求的分段记录（倒序）
- GET /api/timings/stats?limit=500   按段聚合 p50/p95/max/mean
- GET /api/timings/{request_id}      按请求 id 精确查一条

数据源为 `timing_log_path` 指向的 JSONL（一行一请求），由
`obs.timing.finish()` 写入；本路由只读，不做任何计算口径改写。
"""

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
