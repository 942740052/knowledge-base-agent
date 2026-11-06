"""v1.28.0 全链路分段计时（观测层，零行为影响）。

设计要点：
- 七段固定口径：rewrite / expand / retrieve / fuse / rerank / answerability /
  generate；未走到的段不出现（不补 0，避免把「未触发」误读成「耗时 0」）。
- 用 contextvars 传递 trace：graph 节点与 retrieval 内部函数都无需改签名，
  请求结束在入口 `finally` 里 reset，避免线程复用串号。
- 落盘为结构化 JSONL（一行一请求），同时提供 `recent()` 供 API 按请求查。
- 关闭开关：`timing_enabled=false` 时所有埋点为无操作，行为完全一致。
"""

from __future__ import annotations

import contextvars
import json
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SEGMENTS = ("rewrite", "expand", "retrieve", "fuse", "rerank",
            "answerability", "generate")

_TRACE: contextvars.ContextVar = contextvars.ContextVar("qa_trace", default=None)
_WRITE_LOCK = threading.Lock()
_ERROR_COUNT = 0


class RequestTrace:
    """单次请求的分段计时容器。"""

    __slots__ = ("request_id", "kind", "question", "segments", "calls",
                 "tokens", "started_at", "_t0")

    def __init__(self, request_id: str, question: str, kind: str = "chat"):
        self.request_id = request_id
        self.kind = kind
        self.question = question
        self.segments: dict[str, float] = {}
        self.calls: dict[str, int] = {}
        self.tokens: dict[str, int] = {"input": 0, "output": 0}
        self.started_at = datetime.now().isoformat(timespec="seconds")
        self._t0 = time.perf_counter()

    def add(self, name: str, ms: float) -> None:
        """累加一段耗时（同名多次调用累加，如查询改写触发两次检索）。"""
        if ms < 0:
            return
        self.segments[name] = round(self.segments.get(name, 0.0) + ms, 2)
        self.calls[name] = self.calls.get(name, 0) + 1

    def count(self, name: str) -> None:
        """只记次数不记耗时（用于「有没有触发」的判定）。"""
        self.calls[name] = self.calls.get(name, 0) + 1

    def add_usage(self, usage: dict | None) -> None:
        if not usage:
            return
        self.tokens["input"] += int(usage.get("input_tokens") or 0)
        self.tokens["output"] += int(usage.get("output_tokens") or 0)

    def total_ms(self) -> float:
        return round((time.perf_counter() - self._t0) * 1000, 2)

    def as_record(self, route: str | None = None) -> dict:
        return {
            "ts": self.started_at,
            "request_id": self.request_id,
            "kind": self.kind,
            "question": self.question[:200],
            "route": route or "",
            "path": "expand" if "expand" in self.calls else "plain",
            "total_ms": self.total_ms(),
            "segments": self.segments,
            "calls": self.calls,
            "tokens": self.tokens,
        }


def enabled(config=None) -> bool:
    if config is None:
        return _TRACE.get() is not None
    return bool(getattr(config, "timing_enabled", True))


def start_trace(request_id: str, question: str, kind: str = "chat",
                config=None) -> RequestTrace | None:
    """开始一次请求计时；关闭时返回 None，调用方后续埋点全是空操作。"""
    if config is not None and not getattr(config, "timing_enabled", True):
        return None
    trace = RequestTrace(request_id, question, kind)
    _TRACE.set(trace)
    return trace


def current() -> RequestTrace | None:
    return _TRACE.get()


@contextmanager
def activated(trace: RequestTrace | None):
    """在当前线程临时挂上 trace（供流式生成器逐步执行时使用）。

    SSE 同步生成器由 Starlette 的 `iterate_in_threadpool` 逐次 next() 驱动，
    每次 next() 都在**不同的工作线程上下文副本**里执行，contextvar 不会跨
    next() 保留；因此在每次驱动生成器前重新挂载 trace，节点内的 `current()`
    才能取到同一对象（耗时仍累加到同一个 RequestTrace 上）。
    """
    if trace is None:
        yield
        return
    token = _TRACE.set(trace)
    try:
        yield
    finally:
        _TRACE.reset(token)


def reset() -> None:
    _TRACE.set(None)


def finish(trace: RequestTrace | None, route: str | None = None,
           config=None) -> dict | None:
    """结束计时并写 JSONL；任何写盘异常都吞掉（观测不得影响主链路）。"""
    global _ERROR_COUNT
    if trace is None:
        return None
    record = trace.as_record(route)
    path = Path(getattr(config, "timing_log_path", "logs/timing.jsonl"))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False)
        with _WRITE_LOCK:
            with path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
    except Exception:  # noqa: BLE001 —— 观测失败不影响主链路
        _ERROR_COUNT += 1
    _TRACE.set(None)
    return record


def recent(limit: int = 50, config=None) -> list[dict]:
    """按请求倒序读取最近 N 条（供 /api/timings 查询）。"""
    path = Path(getattr(config, "timing_log_path", "logs/timing.jsonl"))
    if not path.exists():
        return []
    try:
        with path.open("r", encoding="utf-8") as fh:
            lines = fh.readlines()[-max(1, min(limit, 1000)):]
    except OSError:
        return []
    out: list[dict] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))


def find(request_id: str, config=None) -> dict | None:
    for rec in recent(1000, config):
        if rec.get("request_id") == request_id:
            return rec
    return None


def stats(records: list[dict]) -> dict:
    """按段聚合 p50/p95/max 与占比（只统计出现过该段的请求）。"""
    import statistics

    seg_values: dict[str, list[float]] = {}
    for rec in records:
        for name, ms in (rec.get("segments") or {}).items():
            seg_values.setdefault(name, []).append(float(ms))
    out: dict[str, dict] = {}
    for name in SEGMENTS:
        vals = sorted(seg_values.get(name) or [])
        if not vals:
            continue
        p50 = statistics.median(vals)
        idx = min(len(vals) - 1, int(round(0.95 * (len(vals) - 1))))
        out[name] = {
            "n": len(vals),
            "p50": round(p50, 2),
            "p95": round(vals[idx], 2),
            "max": round(vals[-1], 2),
            "mean": round(sum(vals) / len(vals), 2),
        }
    totals = [float(r.get("total_ms") or 0) for r in records]
    if totals:
        totals.sort()
        idx = min(len(totals) - 1, int(round(0.95 * (len(totals) - 1))))
        out["_total"] = {
            "n": len(totals),
            "p50": round(statistics.median(totals), 2),
            "p95": round(totals[idx], 2),
            "max": round(totals[-1], 2),
            "mean": round(sum(totals) / len(totals), 2),
        }
    return out
