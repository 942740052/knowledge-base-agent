"""v1.37.0：联网兜底总开关（WEB_FALLBACK_ENABLED）回归用例。

覆盖四件事（全部离线可跑，FR-038）：
1. 配置默认开启 + 环境变量可关闭；
2. 默认态：混合智能体低分题仍转 web（v1.36.0 行为不变）；
3. 关闭态：不转 web、不触达联网工具，按优先级落到 fallback；
4. V-01 内部组织问题在开关两态都优先拒答（不被联网兜底抢走）。
"""

import sys
import uuid
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import agent.graph as G  # noqa: E402
from agent.graph import build_graph  # noqa: E402
from config import get_embedder, load_config  # noqa: E402
from document.indexer import build_index, get_collection  # noqa: E402
from document.loader import load_document  # noqa: E402
from document.splitter import build_splitter, split_documents  # noqa: E402
from guard.refuse import INTERNAL_ORG_MESSAGE  # noqa: E402

HYBRID_AGENT = {
    "mode": "fast", "agent_type": "hybrid", "kb_enabled": True,
    "web_search": False,  # v1.8.4：类型是唯一事实来源
}
OFFTOPIC = "红烧肉怎么做才好吃？"


def _build_kb(cfg, sample_data_dir):
    """把样例文档建入临时向量库（离线假 embedding）。"""
    docs = load_document(str(next(p for p in Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(
        docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap)
    )
    build_index(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir)
    return get_collection(cfg.collection_name, cfg.persist_dir, get_embedder(cfg))


def _ask(cfg, question):
    graph = build_graph(cfg, agent=dict(HYBRID_AGENT))
    return graph.invoke(
        {"question": question},
        {"configurable": {"thread_id": str(uuid.uuid4())}},
    )


def test_config_default_enabled_and_env_override(monkeypatch):
    """默认 True；WEB_FALLBACK_ENABLED=0 时 load_config 读到 False。"""
    monkeypatch.delenv("WEB_FALLBACK_ENABLED", raising=False)
    assert load_config(offline=True).web_fallback_enabled is True
    monkeypatch.setenv("WEB_FALLBACK_ENABLED", "0")
    assert load_config(offline=True).web_fallback_enabled is False
    monkeypatch.setenv("WEB_FALLBACK_ENABLED", "1")
    assert load_config(offline=True).web_fallback_enabled is True


def test_default_state_still_routes_to_web(offline_cfg, sample_data_dir, caplog):
    """默认态（开关未关）：低分域外题仍进 web 分支（v1.36.0 行为不变）。

    离线模式下 web_node 不触网、由离线模型接管生成，因此以服务日志
    「全网搜索完成」作为分支确实执行过的证据（而非只看 route 字段）。
    """
    _build_kb(offline_cfg, sample_data_dir)
    assert offline_cfg.web_fallback_enabled is True
    with caplog.at_level("INFO", logger="agent.graph"):
        state = _ask(offline_cfg, OFFTOPIC)
    assert state["route"] == "web"
    assert any("全网搜索完成" in r.message for r in caplog.records), \
        [r.message for r in caplog.records]


def test_closed_state_falls_back_without_web_search(
        offline_cfg, sample_data_dir, monkeypatch):
    """关闭态：不转 web、不调用联网工具，按优先级落到 fallback（不异常）。"""
    _build_kb(offline_cfg, sample_data_dir)
    offline_cfg.web_fallback_enabled = False

    touched = []

    class _Sentinel:
        def invoke(self, *args, **kwargs):  # pragma: no cover - 不应被执行
            touched.append(("web_search.invoke", args))
            raise AssertionError("关闭态不得调用 web_search")

    monkeypatch.setattr(G, "web_search", _Sentinel())
    monkeypatch.setattr(
        G, "invoke_tool",
        lambda tool, args: touched.append(("invoke_tool", args)) or "不应出现",
    )

    state = _ask(offline_cfg, OFFTOPIC)
    assert state["route"] == "fallback", state["route"]
    assert touched == [], touched


@pytest.mark.parametrize("enabled", [True, False])
def test_v01_internal_question_refuses_in_both_states(
        offline_cfg, sample_data_dir, enabled):
    """V-01（内部组织问题）在开关开启/关闭两态都优先拒答。"""
    _build_kb(offline_cfg, sample_data_dir)
    offline_cfg.web_fallback_enabled = enabled
    offline_cfg.refuse_multi_signal_enabled = False
    offline_cfg.answerability_enabled = False

    state = _ask(offline_cfg, "我们公司今年的营收目标是多少？")
    assert state["route"] == "refuse", (enabled, state["route"])
    assert state["answer"] == INTERNAL_ORG_MESSAGE
