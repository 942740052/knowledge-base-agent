"""v1.20.4 联网来源洁净测试（D3 错误页取证 → 过滤口径）。

覆盖：错误页特征、域名黑名单、在线状态校验（4xx/5xx 剔除、403/超时放行）、
去重、全过滤降级、正常来源不误杀、配置可调。
"""

import json

import urllib.request

import agent.tools as tools
from guard.web_sources import (
    WEB_NO_SOURCE_MESSAGE,
    filter_web_results,
    is_blocked_domain,
    looks_like_error_page,
)


class _FakeResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _install_tavily(monkeypatch, results, answer=""):
    """伪装 Tavily 返回；返回捕获的请求体列表。"""
    captured = []

    monkeypatch.setattr(tools, "_resolve_search_provider",
                        lambda: ("tvly-test", "https://tavily.test.local"))

    def fake_urlopen(req, timeout=None):
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse({"answer": answer, "results": results})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return captured


# ---------- 1. 错误页特征 ----------

class TestErrorPageHeuristics:
    def test_d3_fao_error_page_is_recognized(self):
        # 真实取证：title="404 Error Page"，URL 本身 HTTP 200（软 404）
        assert looks_like_error_page("404 Error Page", "FAO 页面导航…")

    def test_common_error_titles(self):
        for title in ("Page Not Found", "404 Not Found", "页面不存在",
                      "页面未找到", "访问的页面不存在", "Error Page"):
            assert looks_like_error_page(title), title

    def test_tutorial_like_title_not_killed(self):
        for title in ("深入理解 HTTP 404 状态码", "如何排查 404 Not Found 错误",
                      "LangGraph checkpointer 支持哪些存储后端"):
            assert not looks_like_error_page(title), title

    def test_content_prefix_fallback(self):
        assert looks_like_error_page("FAO", "404 Not Found：请求的页面不存在。")
        assert not looks_like_error_page("FAO", "粮农组织统计数据库正式页面。")


# ---------- 2. 域名黑名单 ----------

class TestDomainBlacklist:
    def test_exact_and_subdomain(self):
        assert is_blocked_domain("https://www.fao.org/faostat/en", "fao.org")
        assert is_blocked_domain("https://fao.org/a", " fao.org ")
        assert not is_blocked_domain("https://fao.org.evil.com/a", "fao.org")
        assert not is_blocked_domain("https://example.com/a", "")

    def test_multiple_domains(self):
        assert is_blocked_domain("https://a.bad.com/x", "bad.com, junk.net")


# ---------- 3. 在线状态校验（可配置） ----------

class TestUrlStatusFilter:
    def _results(self):
        return [
            {"title": "正常来源 A", "url": "https://ok.test/a", "content": "正文"},
            {"title": "正常来源 B", "url": "https://ok.test/b", "content": "正文"},
            {"title": "正常来源 C", "url": "https://ok.test/c", "content": "正文"},
            {"title": "正常来源 D", "url": "https://ok.test/d", "content": "正文"},
        ]

    def test_4xx_5xx_removed(self):
        codes = {"https://ok.test/a": 404, "https://ok.test/b": 503}
        kept, rejected = filter_web_results(
            self._results(), check_urls=True, workers=4,
            status_lookup=lambda url, timeout: codes.get(url, 200),
        )
        assert [r["url"] for r in kept] == ["https://ok.test/c", "https://ok.test/d"]
        reasons = dict(rejected)
        assert reasons["https://ok.test/a"] == "http_404"
        assert reasons["https://ok.test/b"] == "http_503"

    def test_403_and_unknown_kept(self):
        codes = {"https://ok.test/a": 403, "https://ok.test/b": None}
        kept, rejected = filter_web_results(
            self._results(), check_urls=True, workers=4,
            status_lookup=lambda url, timeout: codes.get(url, 200),
        )
        assert {r["url"] for r in kept} == {r["url"] for r in self._results()}
        assert rejected == []

    def test_dead_codes_configurable(self):
        kept, rejected = filter_web_results(
            self._results()[:1], check_urls=True,
            status_lookup=lambda url, timeout: 418,
            dead_status_codes="418",
        )
        assert kept == [] and rejected[0][1] == "http_418"

    def test_status_check_disabled_keeps_all(self):
        kept, rejected = filter_web_results(
            self._results(), check_urls=False,
            status_lookup=lambda url, timeout: 404,
        )
        assert len(kept) == 4 and rejected == []


# ---------- 4. 组合过滤 / 保底 ----------

class TestFilterComposition:
    def test_fao_dropped_normal_kept(self):
        results = [
            {"title": "404 Error Page", "url": "https://www.fao.org/faostat/en",
             "content": "页面不存在"},
            {"title": "LangGraph 持久化文档", "url": "https://docs.example/langgraph",
             "content": "Checkpointer 支持 SQLite/Postgres/内存"},
        ]
        kept, rejected = filter_web_results(results)
        assert [r["url"] for r in kept] == ["https://docs.example/langgraph"]
        assert rejected == [("https://www.fao.org/faostat/en", "error_page")]

    def test_duplicate_url_kept_once(self):
        results = [
            {"title": "同一篇", "url": "https://a.test/x", "content": "1"},
            {"title": "同一篇（重复）", "url": "https://a.test/x", "content": "2"},
        ]
        kept, rejected = filter_web_results(results)
        assert len(kept) == 1
        assert rejected[0][1] == "duplicate"


# ---------- 5. web_search 集成：过滤前置 + 全过滤降级 ----------

class TestWebSearchIntegration:
    def test_all_filtered_returns_no_source_sentinel(self, monkeypatch):
        _install_tavily(monkeypatch, [
            {"title": "404 Error Page", "url": "https://www.fao.org/faostat/en",
             "content": "页面不存在"},
            {"title": "Page Not Found", "url": "https://bad.test/404",
             "content": "not found"},
        ])
        out = tools.web_search.invoke({"query": "LangGraph checkpointer 存储后端"})
        assert out == WEB_NO_SOURCE_MESSAGE

    def test_filtered_results_renumbered_from_one(self, monkeypatch):
        _install_tavily(monkeypatch, [
            {"title": "404 Error Page", "url": "https://www.fao.org/faostat/en",
             "content": "页面不存在"},
            {"title": "LangGraph 持久化文档", "url": "https://docs.example/langgraph",
             "content": "Checkpointer 支持 SQLite"},
        ])
        out = tools.web_search.invoke({"query": "LangGraph checkpointer 存储后端"})
        assert "404 Error Page" not in out
        assert "www.fao.org" not in out
        assert out.startswith("1. LangGraph 持久化文档（https://docs.example/langgraph）")

    def test_blocked_domain_via_env(self, monkeypatch):
        monkeypatch.setenv("WEB_SOURCE_BLOCKED_DOMAINS", "fao.org")
        _install_tavily(monkeypatch, [
            {"title": "FAOSTAT", "url": "https://www.fao.org/faostat/en", "content": "统计库"},
            {"title": "正常来源", "url": "https://docs.example/a", "content": "正文"},
        ])
        out = tools.web_search.invoke({"query": "粮食数据"})
        assert "www.fao.org" not in out
        assert "https://docs.example/a" in out

    def test_empty_results_not_misreported_as_filtered(self, monkeypatch):
        _install_tavily(monkeypatch, [])
        out = tools.web_search.invoke({"query": "任意问题"})
        assert out != WEB_NO_SOURCE_MESSAGE
        assert "没有返回结果" in out


# ---------- 6. 全过滤降级口径（图节点级） ----------

class _DummyChat:
    """降级分支不调模型，占位即可。"""

    def invoke(self, messages, **kwargs):
        raise AssertionError("全过滤降级不应再调用模型")

    def stream(self, messages, **kwargs):
        raise AssertionError("全过滤降级不应再调用模型")


class TestGraphDegrade:
    def test_all_filtered_graph_answers_without_citation(
            self, offline_cfg, monkeypatch):
        """全部候选被过滤 → web_node 降级为「无来源说明」，不产出引用。"""
        import dataclasses

        import agent.graph as graph_mod
        import config as config_mod
        from guard.web_sources import WEB_NO_SOURCE_ANSWER

        cfg2 = dataclasses.replace(
            offline_cfg, offline=False, tools_enabled=False,
            deepseek_api_key="p1-dummy", siliconflow_api_key="p1-dummy",
        )
        real_embedder = config_mod.get_embedder(offline_cfg)
        monkeypatch.setattr(config_mod, "get_embedder", lambda cfg: real_embedder)
        monkeypatch.setattr(graph_mod, "invoke_tool",
                            lambda fn, kw: WEB_NO_SOURCE_MESSAGE)

        graph = graph_mod.build_graph(
            cfg2, chat_model=_DummyChat(),
            agent={"agent_type": "web", "name": "T", "tools": [], "skills": []},
        )
        state = graph.invoke(
            {"question": "LangGraph 的 checkpointer 支持哪些存储后端？"},
            {"configurable": {"thread_id": "t-degrade"}},
        )
        assert state["route"] == "web"
        assert state["answer"] == WEB_NO_SOURCE_ANSWER
        assert state["web_sources"] == []
        assert graph_mod.export_citations(state) == []


# ---------- 7. 配置可调 ----------

class TestFilterConfig:
    def test_env_toggle_and_defaults(self, monkeypatch):
        from config import load_config

        monkeypatch.delenv("WEB_SOURCE_BLOCKED_DOMAINS", raising=False)
        monkeypatch.delenv("WEB_URL_CHECK_ENABLED", raising=False)
        cfg = load_config()
        assert cfg.web_source_filter_enabled is True
        assert cfg.web_url_check_enabled is False
        assert cfg.web_source_blocked_domains == ""

        monkeypatch.setenv("WEB_SOURCE_BLOCKED_DOMAINS", "fao.org, spam.example")
        monkeypatch.setenv("WEB_URL_CHECK_ENABLED", "1")
        cfg = load_config()
        assert cfg.web_source_blocked_domains == "fao.org, spam.example"
        assert cfg.web_url_check_enabled is True
