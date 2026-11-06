"""FR-048 知识库查询改写单测（v1.26.0）。

覆盖：
- 开关 / 离线 / 异常 / 输出清洗 / 长度与等价校验（纯函数级）
- expand_and_retrieve 只替换 query、不改链路其它参数
- 图路由：基础检索落拒答带时，改写命中可把 fallback 抬回 kb（离线构造）
"""

import uuid
from pathlib import Path
from types import SimpleNamespace

from langchain_core.documents import Document

from agent.graph import build_graph
from config import Config, get_embedder
from document.indexer import build_index, get_collection
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from qa.query_expand import (_clean, expand_and_retrieve, expand_query)


class _FakeModel:
    """假模型：返回固定文本或抛异常（不起网络）。"""

    def __init__(self, content: str = "", exc: Exception | None = None):
        self.content = content
        self.exc = exc
        self.calls = 0

    def invoke(self, messages):  # noqa: ANN001
        self.calls += 1
        if self.exc:
            raise self.exc
        return SimpleNamespace(content=self.content)


def _cfg(**kw) -> Config:
    base = {"deepseek_api_key": "x", "siliconflow_api_key": "x"}
    base.update(kw)
    return Config(**base)


# ---------- 开关与降级 ----------

def test_default_enabled():
    assert Config().query_expand_enabled is True


def test_disabled_returns_none():
    model = _FakeModel("简历 ATS 兼容的排版要求")
    assert expand_query("简历排版和 ATS 冲突？", _cfg(query_expand_enabled=False),
                        model=model) is None
    assert model.calls == 0, "关闭开关时不得调用模型"


def test_offline_returns_none():
    model = _FakeModel("简历 ATS 兼容的排版要求")
    assert expand_query("简历排版和 ATS 冲突？", _cfg(offline=True), model=model) is None
    assert model.calls == 0


def test_blank_question_returns_none():
    assert expand_query("   ", _cfg(), model=_FakeModel("x")) is None


def test_exception_degrades():
    model = _FakeModel(exc=TimeoutError("boom"))
    assert expand_query("简历排版和 ATS 冲突？", _cfg(), model=model) is None


# ---------- 输出清洗与校验 ----------

def test_clean_strips_prefix_and_quotes():
    assert _clean("改写： 「简历中 ATS 兼容的排版要求」") == "简历中 ATS 兼容的排版要求"
    assert _clean("输出：简历 ATS 要求\n多余的第二行") == "简历 ATS 要求"


def test_rewrite_success_and_clean():
    model = _FakeModel("改写后：简历中 ATS 兼容的排版要求与注意事项")
    out = expand_query("简历排版和 ATS 兼容之间要注意哪些冲突？", _cfg(), model=model)
    assert out == "简历中 ATS 兼容的排版要求与注意事项"


def test_too_long_rejected():
    model = _FakeModel("排版" * 200)
    assert expand_query("简历排版和 ATS 冲突？", _cfg(query_expand_max_chars=20),
                        model=model) is None


def test_empty_output_rejected():
    assert expand_query("简历排版和 ATS 冲突？", _cfg(), model=_FakeModel("  ")) is None


def test_equivalent_output_rejected():
    q = "简历排版和 ATS 兼容之间要注意哪些冲突？"
    assert expand_query(q, _cfg(), model=_FakeModel(q)) is None


# ---------- expand_and_retrieve ----------

def test_expand_and_retrieve_passes_expanded_query():
    seen = {}

    def retrieve(q):  # noqa: ANN001
        seen["q"] = q
        return [("doc", 0.9)], "rerank"

    hit = expand_and_retrieve(
        "简历排版和 ATS 冲突？", retrieve, _cfg(),
        model=_FakeModel("简历中 ATS 兼容的排版要求"))
    assert hit and hit[0] == "简历中 ATS 兼容的排版要求"
    assert seen["q"] == "简历中 ATS 兼容的排版要求"
    assert hit[1] == [("doc", 0.9)] and hit[2] == "rerank"


def test_expand_and_retrieve_skips_when_disabled():
    def retrieve(q):  # noqa: ANN001
        raise AssertionError("不应检索")

    assert expand_and_retrieve("q", retrieve, _cfg(query_expand_enabled=False),
                               model=_FakeModel("x")) is None


# ---------- 图路由集成（离线构造） ----------

def _build_kb(cfg, sample_data_dir):
    docs = load_document(
        str(next(p for p in Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(
        docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    build_index(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir)
    return get_collection(cfg.collection_name, cfg.persist_dir, get_embedder(cfg))


def test_graph_expand_branch_lifts_fallback_to_kb(monkeypatch, offline_cfg,
                                                  sample_data_dir):
    """基础检索低分落 fallback 时，改写命中应改走 kb（且上下文来自库内真实块）。"""
    _build_kb(offline_cfg, sample_data_dir)
    real = get_collection(offline_cfg.collection_name, offline_cfg.persist_dir,
                          get_embedder(offline_cfg))
    doc = Document(page_content="【构造样本】改写命中块，用于验证兜底路径。",
                   metadata={"source": "构造样本.md", "section": "构造节"})

    def fake_expand(question, retrieve, cfg, model=None):
        return "改写后的文档式问法", [(doc, 0.99)], "cosine"

    monkeypatch.setattr("agent.graph.expand_and_retrieve", fake_expand)
    graph = build_graph(offline_cfg)
    state = graph.invoke({"question": "红烧肉怎么做才好吃？"},
                         {"configurable": {"thread_id": str(uuid.uuid4())}})
    assert state["route"] == "kb"
    ctx = state.get("context") or []
    assert "改写命中块" in "".join(
        (d.page_content if hasattr(d, "page_content") else d[0].page_content)
        for d in ctx)
    assert real.get("ids"), "向量库应已建好"


def test_graph_expand_disabled_keeps_fallback(offline_cfg, sample_data_dir,
                                              monkeypatch):
    """关闭开关后行为必须与现状完全一致（fallback）。"""
    _build_kb(offline_cfg, sample_data_dir)
    offline_cfg.query_expand_enabled = False
    monkeypatch.setattr(
        "agent.graph.expand_and_retrieve",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("不应调用改写")))
    graph = build_graph(offline_cfg)
    state = graph.invoke({"question": "红烧肉怎么做才好吃？"},
                         {"configurable": {"thread_id": str(uuid.uuid4())}})
    assert state["route"] == "fallback"
