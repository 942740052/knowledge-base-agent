"""v1.52.0 网关路由统计（gateway-stats）离线单测。

覆盖四条关键语义：
1. `db.route_stats` 聚合口径：按 route 分组计数、refused 子计数、
   NULL route 归入 unknown、窗口外记录不计入。
2. `api.timings.gateway_stats` 双源分离：qa_record（route_stats）与
   timing.jsonl（segment_stats）各自过滤窗口，互不双计。
3. TTL 缓存：同参数第二次调用直接命中缓存（同一 payload 对象）。
4. 路由注册顺序：`/gateway-stats` 必须在通配路由 `/{request_id:path}`
   之前，否则被通配吞掉。
"""

import json
import sqlite3
from datetime import datetime, timedelta

import pytest

from api import timings as timings_api
from db import init_db, route_stats, save_qa_record


@pytest.fixture()
def qa_db(tmp_path):
    """初始化临时库并造数：kb×2（含 1 拒答）/ web×1 / refuse×1 /
    route=None×1（→unknown），另有一条 48 小时前的旧记录（窗口外）。"""
    db = str(tmp_path / "app.db")
    init_db(db)
    now_iso = datetime.now().isoformat(timespec="seconds")
    with sqlite3.connect(db) as conn:
        for sid in ("s1", "s2", "s3", "s4"):
            conn.execute(
                "INSERT OR IGNORE INTO session (id, user_id, created_at, updated_at)"
                " VALUES (?, 1, ?, ?)",
                (sid, now_iso, now_iso),
            )
    save_qa_record(db, "s1", "q1", "a1", False, None, route="kb")
    save_qa_record(db, "s1", "q2", "a2", True, None, route="kb")
    save_qa_record(db, "s2", "q3", "a3", False, None, route="web")
    save_qa_record(db, "s3", "q4", None, True, None, route="refuse")
    save_qa_record(db, "s4", "q5", "a5", False, None, route=None)
    save_qa_record(db, "s1", "q-old", "a-old", False, None, route="kb")
    # 把最后一条的 created_at 拨回 48 小时前（窗口外）
    with sqlite3.connect(db) as conn:
        old_iso = (datetime.now() - timedelta(hours=48)).isoformat(timespec="seconds")
        conn.execute(
            "UPDATE qa_record SET created_at = ? WHERE question = 'q-old'",
            (old_iso,),
        )
    return db


def _fake_cfg(db, tmp_path, timing_enabled=True):
    return type("C", (), {
        "db_path_abs": db,
        "timing_enabled": timing_enabled,
        "timing_log_path": str(tmp_path / "timing.jsonl"),
    })()


def test_route_stats_aggregates_and_filters_window(qa_db):
    out = route_stats(qa_db, hours=24)
    assert out["total"] == 5
    by_route = {it["route"]: it for it in out["items"]}
    assert by_route["kb"]["count"] == 2
    assert by_route["kb"]["refused"] == 1
    assert by_route["web"]["count"] == 1
    assert by_route["refuse"]["count"] == 1
    assert by_route["unknown"]["count"] == 1      # route=None 归 unknown
    counts = [it["count"] for it in out["items"]]
    assert counts == sorted(counts, reverse=True)  # count 降序
    assert abs(by_route["kb"]["ratio"] - 0.4) < 1e-6
    assert abs(out["refuse_rate"] - 0.4) < 1e-6    # 2 拒答 / 5 总数


def test_route_stats_empty_db(tmp_path):
    db = str(tmp_path / "empty.db")
    init_db(db)
    out = route_stats(db, hours=24)
    assert out == {"total": 0, "refuse_rate": 0.0, "items": []}


def test_gateway_stats_dual_source(qa_db, tmp_path):
    """qa_record 与 timing.jsonl 双源分离：各按窗口过滤。"""
    # timing.jsonl：1 条当前 + 1 条 48h 前（窗口外）
    path = tmp_path / "timing.jsonl"
    now = datetime.now()
    recs = [
        {"ts": now.isoformat(timespec="seconds"), "request_id": "r1",
         "segments": {"retrieve": 10.0}, "total_ms": 100.0,
         "timings": {"ttft_ms": 80.0}},
        {"ts": (now - timedelta(hours=48)).isoformat(timespec="seconds"),
         "request_id": "r2", "segments": {"retrieve": 999.0},
         "total_ms": 9999.0, "timings": {}},
    ]
    path.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    timings_api._GATEWAY_CACHE.clear()
    cfg = _fake_cfg(qa_db, tmp_path)
    out = timings_api.gateway_stats(hours=24, cfg=cfg, _user=None)
    assert out["route_total"] == 5          # qa_record 窗口内 5 条
    assert out["n_records"] == 1            # timing 窗口内 1 条
    assert out["segment_stats"]["_total"]["n"] == 1
    assert out["kpi"]["total"] == 5
    assert out["kpi"]["avg_ms"] == 100.0
    assert out["kpi"]["ttft_p50"] == 80.0
    assert out["kpi"]["refuse_rate"] == 0.4


def test_gateway_stats_cache_hit(qa_db, tmp_path):
    timings_api._GATEWAY_CACHE.clear()
    cfg = _fake_cfg(qa_db, tmp_path)
    out1 = timings_api.gateway_stats(hours=24, cfg=cfg, _user=None)
    out2 = timings_api.gateway_stats(hours=24, cfg=cfg, _user=None)
    assert out2 is out1  # TTL 内同 payload 对象（缓存命中）


def test_gateway_stats_empty_sources_no_error(tmp_path):
    db = str(tmp_path / "empty.db")
    init_db(db)
    timings_api._GATEWAY_CACHE.clear()
    cfg = _fake_cfg(db, tmp_path, timing_enabled=False)
    out = timings_api.gateway_stats(hours=24, cfg=cfg, _user=None)
    assert out["timing_enabled"] is False
    assert out["n_records"] == 0
    assert out["route_total"] == 0
    assert out["segment_stats"].get("_total") is None  # 空窗口：无聚合段
    assert out["kpi"]["avg_ms"] is None
    assert out["kpi"]["ttft_p50"] is None


def test_gateway_stats_route_registered_before_wildcard():
    """/gateway-stats 必须注册在 /{request_id:path} 之前（否则被吞）。"""
    paths = [getattr(r, "path", "") for r in timings_api.router.routes]
    assert "/gateway-stats" in paths
    assert paths.index("/gateway-stats") < paths.index("/{request_id:path}")
