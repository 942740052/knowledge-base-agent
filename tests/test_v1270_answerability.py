"""v1.27.0 可答性判定（FR-050）单测：判据解析、降级语义、证据裁剪、开关回退。"""
from langchain_core.documents import Document

from config import Config
from qa.answerability import (build_evidence, judge_answerability,
                              parse_verdict)


class _Resp:
    def __init__(self, content):
        self.content = content
        self.usage_metadata = {"input_tokens": 120, "output_tokens": 12}


class _FakeModel:
    def __init__(self, content=None, exc=None):
        self.content = content
        self.exc = exc
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        if self.exc:
            raise self.exc
        return _Resp(self.content)


def _scored(*texts):
    return [(Document(page_content=t, metadata={"section": "s"}), 0.9) for t in texts]


def test_parse_verdict_valid():
    assert parse_verdict('{"answerable": false, "missing": "导出格式"}') == (False, "导出格式")
    assert parse_verdict('前缀 {"answerable": true, "missing": ""} 后缀') == (True, "")


def test_parse_verdict_string_bool_and_invalid():
    assert parse_verdict('{"answerable": "false"}') == (False, "")
    assert parse_verdict("无法判断") is None
    assert parse_verdict('{"missing": "x"}') is None
    assert parse_verdict('{"answerable": maybe}') is None


def test_disabled_and_offline_return_none():
    cfg = Config(offline=False, answerability_enabled=False)
    assert judge_answerability("q", _scored("证据"), cfg, model=_FakeModel('{"answerable":false}')) is None
    cfg2 = Config(offline=True, answerability_enabled=True)
    assert judge_answerability("q", _scored("证据"), cfg2, model=_FakeModel('{"answerable":false}')) is None


def test_empty_evidence_returns_none():
    cfg = Config(answerability_enabled=True)
    assert judge_answerability("q", [], cfg, model=_FakeModel('{"answerable":false}')) is None


def test_unanswerable_verdict_and_tokens():
    cfg = Config(answerability_enabled=True)
    m = _FakeModel('{"answerable": false, "missing": "导出格式"}')
    v = judge_answerability("支持哪些导出格式？", _scored("文件格式支持 PDF"), cfg, model=m)
    assert v["answerable"] is False
    assert v["missing"] == "导出格式"
    assert v["input_tokens"] == 120 and v["output_tokens"] == 12
    assert m.calls == 1


def test_answerable_verdict():
    cfg = Config(answerability_enabled=True)
    v = judge_answerability("ATS 注意什么？", _scored("ATS 优化要点：关键词、格式"),
                            cfg, model=_FakeModel('{"answerable": true, "missing": ""}'))
    assert v["answerable"] is True


def test_exception_degrades_to_none():
    """超时/异常必须降级为 None（调用方维持作答），不得降级为拒答。"""
    cfg = Config(answerability_enabled=True)
    v = judge_answerability("q", _scored("证据"), cfg, model=_FakeModel(exc=TimeoutError("x")))
    assert v is None


def test_unparsable_output_degrades_to_none():
    cfg = Config(answerability_enabled=True)
    v = judge_answerability("q", _scored("证据"), cfg, model=_FakeModel("好的，答案是可答的"))
    assert v is None


def test_build_evidence_limits_k_and_chars():
    ev = build_evidence(_scored("A" * 500, "B" * 500, "C" * 500, "D" * 500), k=2, cap=10)
    assert ev.count("[") == 2
    assert "A" * 10 in ev and "A" * 11 not in ev
    assert "D" not in ev
