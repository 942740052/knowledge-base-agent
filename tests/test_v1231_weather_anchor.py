"""v1.23.1 时效锚词分话题 + get_weather 真实数据源（LLD §6.15）。

覆盖两块改动：
1. web_search 锚词增强按赛果类话题区分（`_is_score_topic` / `_expand_recency_query`
   / exclude_terms 收窄 / `_inject_recency_hint` 仅赛果话题注入）；
2. get_weather 在线走 Open-Meteo（mock），离线/失败/缺字段降级演示表；
   城市表含重庆与两江新区（qa_record id=365 取证的用户实际问法）。
"""

import json
import urllib.request

import pytest

import agent.tools as tools
from agent.tools import (
    _WEATHER_DEMO,
    _expand_recency_query,
    _fetch_open_meteo,
    _is_score_topic,
    get_weather,
)


# ---------------- 锚词分话题 ----------------


class TestScoreTopic:
    def test_score_topic_hits_match_terms(self):
        for q in ("今天S赛比分", "英超最新战报", "瑞士轮赛果", "世界杯对阵",
                  "今天有什么比赛", "NBA最新消息"):
            assert _is_score_topic(q), q

    def test_weather_and_news_not_score_topic(self):
        for q in ("今天重庆天气怎么样", "最新AI行业新闻", "现在的油价",
                  "今天有什么新闻"):
            assert not _is_score_topic(q), q

    def test_expand_anchors_only_score_topic(self):
        assert _expand_recency_query("今天赛事") == "今天赛事 赛果 比分 战报"
        assert _expand_recency_query("今天重庆天气怎么样") == "今天重庆天气怎么样"
        assert _expand_recency_query("今天新闻") == "今天新闻"

    def test_expand_score_topic_with_anchor_unchanged(self):
        for anchored in ("今天的赛果", "现在的比分", "最新战报", "比赛结果"):
            assert _expand_recency_query(anchored) == anchored


class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")


def _install_fake_web(monkeypatch):
    """拦截 Tavily 请求，返回捕获的请求体（复用 test_weknora_v119x_p1 的口径）。"""
    captured: list[dict] = []
    monkeypatch.setattr(tools, "_resolve_search_provider",
                        lambda: ("tvly-x", "https://tavily.local"))

    def fake_urlopen(req, timeout=None):
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse({
            "answer": "摘要",
            "results": [{"title": "标题", "url": "https://n.example/a",
                         "content": "正文"}],
        })

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return captured


class TestWebSearchTopicSplit:
    def test_score_topic_keeps_full_recency_shape(self, monkeypatch):
        captured = _install_fake_web(monkeypatch)
        out = tools.web_search.invoke({"query": "今天S赛结果如何"})
        body = captured[0]
        assert body["topic"] == "news" and body["days"] == 2
        assert body["max_results"] == 12
        assert body["exclude_terms"] == ["前瞻", "预测", "对阵公布", "抽签结果", "赛程公布"]
        assert "【时效说明】" in out

    def test_weather_query_no_anchor_no_hint(self, monkeypatch):
        """回归取证（qa_record id=365）：天气问法不再被锚到体育新闻。"""
        captured = _install_fake_web(monkeypatch)
        out = tools.web_search.invoke({"query": "今天重庆天气怎么样"})
        body = captured[0]
        assert "赛果 比分 战报" not in body["query"]
        assert body["topic"] == "news" and body["days"] == 2  # 时效窗口保留
        assert body["max_results"] == 12
        assert body["exclude_terms"] == ["前瞻", "预测"]
        assert "【时效说明】" not in out

    def test_news_query_no_anchor(self, monkeypatch):
        captured = _install_fake_web(monkeypatch)
        tools.web_search.invoke({"query": "最新AI行业新闻"})
        body = captured[0]
        assert "赛果 比分 战报" not in body["query"]
        assert body["exclude_terms"] == ["前瞻", "预测"]


# ---------------- get_weather 真实数据源 ----------------


class TestGetWeatherLive:
    def test_chongqing_live_via_mock(self, monkeypatch):
        """重庆两江新区可查（v1.23.1 前不在城市表；v1.23.2 回答带全路径）。"""
        monkeypatch.setattr(tools, "_fetch_open_meteo",
                            lambda lat, lon, timeout=5.0: "阴，气温 16.8℃")
        out = get_weather.invoke({"city": "重庆两江新区"})
        assert "重庆城区两江新区" in out and "16.8" in out and "Open-Meteo" in out

    def test_passes_city_coords(self, monkeypatch):
        seen: dict = {}

        def fake(lat, lon, timeout=5.0):
            seen.update(lat=lat, lon=lon)
            return "晴，气温 20℃"

        monkeypatch.setattr(tools, "_fetch_open_meteo", fake)
        get_weather.invoke({"city": "重庆"})
        assert 28 < seen["lat"] < 30 and 105 < seen["lon"] < 108

    def test_network_failure_falls_back_to_demo(self, monkeypatch):
        """v1.23.2：北京解析为「北京市北京市」，演示降级按基名匹配。"""
        monkeypatch.setattr(tools, "_fetch_open_meteo", lambda *a, **k: None)
        out = get_weather.invoke({"city": "北京"})
        assert "北京" in out and "今日天气" in out and "晴" in out

    def test_unknown_city_guidance_includes_chongqing(self):
        """v1.23.2：引导文案改示例清单，仍含重庆。"""
        out = get_weather.invoke({"city": "火星"})
        assert "暂未找到" in out and "重庆" in out

    def test_offline_mode_uses_demo_directly(self, monkeypatch):
        """FR-038：离线模式不发网络请求，直接演示表。"""
        calls: list = []

        class _Cfg:
            offline = True

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        monkeypatch.setattr(tools, "_fetch_open_meteo",
                            lambda *a, **k: calls.append(1) or "不该被调用")
        out = get_weather.invoke({"city": "上海"})
        assert calls == []
        assert out == f"上海今日天气：{_WEATHER_DEMO['上海']}。"


class TestFetchOpenMeteo:
    def _patch_urlopen(self, monkeypatch, payload):
        monkeypatch.setattr(
            urllib.request, "urlopen",
            lambda req, timeout=None: _FakeResponse(payload))

    def test_success_full_fields(self, monkeypatch):
        self._patch_urlopen(monkeypatch, {
            "current": {"temperature_2m": 16.8, "weather_code": 3,
                        "wind_speed_10m": 4.4, "relative_humidity_2m": 94}})
        out = _fetch_open_meteo(29.71, 106.55)
        assert out and "阴" in out and "16.8" in out and "4.4" in out and "94" in out

    def test_missing_fields_returns_none(self, monkeypatch):
        self._patch_urlopen(monkeypatch, {"current": {"temperature_2m": 16.8}})
        assert _fetch_open_meteo(29.71, 106.55) is None

    def test_empty_body_returns_none(self, monkeypatch):
        self._patch_urlopen(monkeypatch, {})
        assert _fetch_open_meteo(29.71, 106.55) is None

    def test_network_error_returns_none(self, monkeypatch):
        def boom(req, timeout=None):
            raise OSError("network down")

        monkeypatch.setattr(urllib.request, "urlopen", boom)
        assert _fetch_open_meteo(29.71, 106.55) is None

    def test_unknown_weather_code_shows_code(self, monkeypatch):
        self._patch_urlopen(monkeypatch, {
            "current": {"temperature_2m": 10.0, "weather_code": 42}})
        out = _fetch_open_meteo(39.90, 116.41)
        assert out and "42" in out
