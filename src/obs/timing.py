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

    __slots__ = (
        "_t0",
        "calls",
        "kind",
        "marks",
        "phases",
        "question",
        "request_id",
        "segments",
        "started_at",
        "tokens",
    )

    def __init__(self, request_id: str, question: str, kind: str = "chat"):
        self.request_id = request_id
        self.kind = kind
        self.question = question
        self.segments: dict[str, float] = {}
        self.calls: dict[str, int] = {}
        self.tokens: dict[str, int] = {"input": 0, "output": 0}
        # v1.28.1 用户视角关键时刻（相对请求起点的毫秒偏移）：
        # first_token / last_token / graph_end / final / end。
        self.marks: dict[str, float] = {}
        # 流尾拆解（末 token → final / SSE 结束）：audit / memory / citations /
        # usage / title / suggest。与七段 segments 分开，二者口径不混。
        self.phases: dict[str, float] = {}
        self.started_at = datetime.now().isoformat(timespec="seconds")
        self._t0 = time.perf_counter()

    def mark(self, name: str, once: bool = False) -> float:
        """记录关键时刻（相对 t0 的毫秒偏移）；once=True 时只记第一次。"""
        if once and name in self.marks:
            return self.marks[name]
        self.marks[name] = round((time.perf_counter() - self._t0) * 1000, 2)
        return self.marks[name]

    def phase(self, name: str, ms: float) -> None:
        """流尾阶段耗时（累加，口径独立于七段）。"""
        if ms < 0:
            return
        self.phases[name] = round(self.phases.get(name, 0.0) + ms, 2)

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

    def derived(self) -> dict:
        """用户视角三段（v1.28.1）：TTFT / 流式 / 流尾拖尾 + 流后事件。

        口径（全部相对请求起点，缺关键点时为 None，不补 0）：
        - ttft_ms：请求开始 → 首个 token
        - stream_ms：首 token → 末 token
        - tail_ms：末 token → final 事件（含图内审计/记忆与引用组装）
        - post_final_ms：final → SSE 结束（用量落库/标题/追问推荐）
        - stream_total_ms：请求开始 → SSE 结束（用户感知的完整时长）
        total_ms 保留原口径（图执行结束点，含图内拖尾），由 marks.graph_end
        取得；非流式路径（评测）无 marks，回落 total_ms()。
        """
        m = self.marks
        first = m.get("first_token")
        last = m.get("last_token")
        fin = m.get("final")
        end = m.get("end")
        graph_end = m.get("graph_end")

        def sub(a, b):
            return round(a - b, 2) if a is not None and b is not None else None

        return {
            "ttft_ms": first,
            "stream_ms": sub(last, first),
            "tail_ms": sub(fin, last),
            "post_final_ms": sub(end, fin),
            "total_ms": graph_end if graph_end is not None else self.total_ms(),
            "stream_total_ms": end,
        }

    def as_record(self, route: str | None = None) -> dict:
        derived = self.derived()
        return {
            "ts": self.started_at,
            "request_id": self.request_id,
            "kind": self.kind,
            "question": self.question[:200],
            "route": route or "",
            "path": "expand" if "expand" in self.calls else "plain",
            "total_ms": derived["total_ms"],
            "total_note": "含图内拖尾（审计/记忆/引用组装），不含 final 之后的用量/标题/追问",
            "segments": self.segments,
            "calls": self.calls,
            "tokens": self.tokens,
            "marks": self.marks,
            "phases": self.phases,
            "timings": derived,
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
        with _WRITE_LOCK, path.open("a", encoding="utf-8") as fh:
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
    """按段聚合 p50/p95/max 与占比（只统计出现过该段的请求）。

    v1.28.1 追加：
    - `_user`：TTFT / 流式 / 流尾拖尾 / 流后事件 / 流总时长的分位数
    - `_phases`：流尾拆解（audit / memory / citations / usage / title / suggest）
    均只统计该字段有值的请求（None 不参与，不按 0 计）。
    """
    import statistics

    def agg(values: list[float]) -> dict:
        vals = sorted(values)
        if not vals:
            return {}
        idx = min(len(vals) - 1, round(0.95 * (len(vals) - 1)))
        return {
            "n": len(vals),
            "p50": round(statistics.median(vals), 2),
            "p95": round(vals[idx], 2),
            "max": round(vals[-1], 2),
            "mean": round(sum(vals) / len(vals), 2),
        }

    seg_values: dict[str, list[float]] = {}
    for rec in records:
        for name, ms in (rec.get("segments") or {}).items():
            seg_values.setdefault(name, []).append(float(ms))
    out: dict[str, dict] = {}
    for name in SEGMENTS:
        vals = seg_values.get(name) or []
        if not vals:
            continue
        out[name] = agg(vals)
    totals = [float(r.get("total_ms") or 0) for r in records]
    if totals:
        out["_total"] = agg(totals)
    # 用户视角三段与流尾拆解
    user_keys = ("ttft_ms", "stream_ms", "tail_ms", "post_final_ms",
                 "stream_total_ms")
    user_values: dict[str, list[float]] = {k: [] for k in user_keys}
    phase_values: dict[str, list[float]] = {}
    for rec in records:
        timings = rec.get("timings") or {}
        for key in user_keys:
            val = timings.get(key)
            if val is not None:
                user_values[key].append(float(val))
        for name, ms in (rec.get("phases") or {}).items():
            phase_values.setdefault(name, []).append(float(ms))
    out["_user"] = {k: agg(v) for k, v in user_values.items() if v}
    out["_phases"] = {k: agg(v) for k, v in phase_values.items()}
    return out
