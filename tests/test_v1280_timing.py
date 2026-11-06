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


def test_derived_user_timeline():
    """v1.28.1 用户视角三段：TTFT / 流式 / 流尾拖尾 + 流后事件。"""
    trace = timing.RequestTrace("req-3", "问题")
    trace.marks.update({"first_token": 100.0, "last_token": 400.0,
                        "graph_end": 450.0, "final": 460.0, "end": 700.0})
    d = trace.derived()
    assert d["ttft_ms"] == 100.0
    assert d["stream_ms"] == 300.0
    assert d["tail_ms"] == 60.0
    assert d["post_final_ms"] == 240.0
    assert d["total_ms"] == 450.0      # 图执行的结束点（含图内拖尾）
    assert d["stream_total_ms"] == 700.0

    # 缺关键点时为 None（不补 0），非流式路径 total_ms 回落实时口径
    bare = timing.RequestTrace("req-4", "问题")
    d2 = bare.derived()
    assert d2["ttft_ms"] is None and d2["stream_ms"] is None
    assert d2["tail_ms"] is None and d2["stream_total_ms"] is None
    assert d2["total_ms"] is not None


def test_stats_reports_user_segments_and_phases():
    records = [
        {"timings": {"ttft_ms": 100.0, "stream_ms": 200.0, "tail_ms": 30.0,
                     "post_final_ms": 400.0, "stream_total_ms": 730.0},
         "phases": {"memory": 20.0, "audit": 5.0}},
        {"timings": {"ttft_ms": 300.0, "stream_ms": 400.0, "tail_ms": 50.0,
                     "post_final_ms": 600.0, "stream_total_ms": 1350.0},
         "phases": {"memory": 40.0}},
        {"timings": {"ttft_ms": None}, "phases": {}},  # clarify：无 token
    ]
    out = timing.stats(records)
    assert out["_user"]["ttft_ms"]["n"] == 2      # None 不参与
    assert out["_user"]["tail_ms"]["p50"] == 40.0
    assert out["_user"]["tail_ms"]["max"] == 50.0
    assert out["_phases"]["memory"]["n"] == 2
    assert out["_phases"]["memory"]["max"] == 40.0


def test_stream_answer_filters_non_answer_nodes():
    """记忆抽取等节点的模型输出不得混入答案 token，其 usage 不得覆盖作答用量。"""
    from langchain_core.messages import AIMessageChunk

    from api.chat import stream_answer

    def chunk(text, node, usage=None):
        msg = AIMessageChunk(content=text)
        if usage:
            msg.usage_metadata = usage
        return ("messages", (msg, {"langgraph_node": node}))

    class FakeGraph:
        def stream(self, *_a, **_k):
            yield chunk("答案一", "kb_node",
                        {"input_tokens": 10, "output_tokens": 5})
            yield chunk("记忆提炼文本", "memory_node",
                        {"input_tokens": 99, "output_tokens": 99})
            yield chunk("答案二", "kb_node")
            yield ("values", {"answer": "答案一答案二", "route": "kb"})

    gen, final, usage = stream_answer(FakeGraph(), "问题", "tid")
    tokens = [item[1] for item in gen if item[0] == "token"]
    assert tokens == ["答案一", "答案二"]
    assert usage["output_tokens"] == 5
    assert final["answer"] == "答案一答案二"
