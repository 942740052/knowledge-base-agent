"""v1.28.0 分段计时（obs.timing）离线单测。

覆盖两条关键语义：
1. `activated()` 能跨线程重新挂载同一 trace —— SSE 同步生成器由 Starlette
   逐次 next() 驱动时，contextvar 不会跨 next() 保留，节点内 `current()`
   必须仍取到同一对象，否则 segments 会退化为空。
2. `timing_enabled=false` 时 `start_trace` 直接返回 None，埋点全部空操作。
"""

import json
import threading

from obs import timing


def test_activated_keeps_same_trace_across_threads(tmp_path):
    cfg = type("C", (), {"timing_enabled": True,
                         "timing_log_path": str(tmp_path / "t.jsonl")})()
    trace = timing.start_trace("req-1", "问题", kind="chat", config=cfg)
    assert trace is not None
    assert timing.current() is trace

    seen = []

    def worker():
        # 模拟 Starlette 逐次 next()：新线程的上下文副本里没有 trace
        assert timing.current() is None
        with timing.activated(trace):
            assert timing.current() is trace
            timing.current().add("rerank", 12.5)
            seen.append(True)

    th = threading.Thread(target=worker)
    th.start()
    th.join()
    assert seen == [True]

    rec = timing.finish(trace, route="kb", config=cfg)
    assert rec["segments"]["rerank"] == 12.5
    assert timing.current() is None

    lines = (tmp_path / "t.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    stored = json.loads(lines[0])
    assert stored["request_id"] == "req-1"
    assert stored["route"] == "kb"
    assert stored["segments"]["rerank"] == 12.5


def test_disabled_timing_is_noop(tmp_path):
    cfg = type("C", (), {"timing_enabled": False,
                         "timing_log_path": str(tmp_path / "t.jsonl")})()
    trace = timing.start_trace("req-2", "问题", kind="chat", config=cfg)
    assert trace is None
    assert timing.current() is None
    # 无 trace 时 activated 是空操作，不得抛错
    with timing.activated(None):
        pass
    assert not (tmp_path / "t.jsonl").exists()


def test_stats_reports_percentiles():
    records = [
        {"segments": {"rerank": v}, "total_ms": v + 10} for v in (1.0, 2.0, 3.0)
    ]
    out = timing.stats(records)
    assert out["rerank"]["n"] == 3
    assert out["rerank"]["p50"] == 2.0
    assert out["rerank"]["max"] == 3.0
    assert out["_total"]["n"] == 3
