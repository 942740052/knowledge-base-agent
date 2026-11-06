"""v1.23.2 get_weather 全国地区支持（LLD §6.16）。

覆盖 data/cn_geo.json（3257 省市区）坐标表加载、地区名归一化
（剥/补后缀）、同名消歧（显著性排序：大城市路径优先）、组合拆分
（「深圳南山区」）、降级链（表缺失回 7 键 / Open-Meteo 失败如实提示 /
离线不发请求 FR-038）。
"""

import json

import pytest

import agent.tools as tools
from agent.tools import (
    _normalize_region_name,
    _resolve_region,
    _WEATHER_GEO,
    get_weather,
)


@pytest.fixture(autouse=True)
def _reset_geo_cache():
    """每条用例重置模块级坐标表缓存，避免跨用例污染。"""
    tools._GEO_TABLE = None
    yield
    tools._GEO_TABLE = None


class TestGeoTable:
    def test_load_returns_3000_plus_rows(self):
        table = tools._load_geo_table()
        assert table and len(table) >= 3000

    def test_table_has_municipality_and_districts(self):
        """地级市在表中名为「成都市」（deep=1），精确名断言按源数据口径。"""
        table = tools._load_geo_table()
        names = {r["n"] for r in table}
        assert {"重庆市", "两江新区", "南山区", "成都市"} <= names

    def test_missing_file_falls_back_to_fixed_table(self, monkeypatch, tmp_path):
        """cn_geo.json 缺失 → None → _resolve_region 退回 7 键表。"""

        class _Cfg:
            data_dir_abs = str(tmp_path)  # 空目录，无 cn_geo.json

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        assert tools._load_geo_table() is None
        r = _resolve_region("北京")
        assert r == ("北京", _WEATHER_GEO["北京"][0], _WEATHER_GEO["北京"][1])
        assert _resolve_region("成都") is None  # 7 键表无成都

    def test_corrupt_file_falls_back(self, monkeypatch, tmp_path):
        (tmp_path / "cn_geo.json").write_text("{broken", encoding="utf-8")

        class _Cfg:
            data_dir_abs = str(tmp_path)

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        assert tools._load_geo_table() is None


class TestNormalize:
    def test_strip_suffix(self):
        assert _normalize_region_name("重庆市") == ["重庆市", "重庆"]
        assert _normalize_region_name("九龙坡区") == ["九龙坡区", "九龙坡"]

    def test_add_suffix(self):
        out = _normalize_region_name("深圳")
        assert out[0] == "深圳" and "深圳市" in out

    def test_plain_name_single_candidate_plus_suffixes(self):
        out = _normalize_region_name("成都")
        assert out == ["成都", "成都市", "成都县", "成都区"]


class TestResolve:
    def test_prefecture_city(self):
        assert _resolve_region("成都")[0] == "四川省成都市"

    def test_district(self):
        assert _resolve_region("武侯区")[0] == "四川省成都市武侯区"

    def test_namesake_disambiguation_prefers_major_city(self):
        """「南山区」两条：深圳（大城市）优先于鹤岗（LLD §6.16.2 口径）。"""
        assert _resolve_region("南山区")[0] == "广东省深圳市南山区"

    def test_combined_city_district(self):
        assert _resolve_region("深圳南山区")[0] == "广东省深圳市南山区"
        assert _resolve_region("上海浦东新区")[0] == "上海市上海市浦东新区"

    def test_municipality_combined(self):
        """直辖市 d=0 也参与组合拆分的 head 解析。"""
        assert _resolve_region("重庆两江新区")[0] == "重庆市重庆城区两江新区"
        assert _resolve_region("北京海淀区")[0] == "北京市北京市海淀区"

    def test_suffix_stripped_retry(self):
        assert _resolve_region("成都市")[0] == "四川省成都市"

    def test_hk_macau_covered_taipei_not(self):
        assert _resolve_region("香港")[0].startswith("香港特别行政区")
        assert _resolve_region("澳门")[0].startswith("澳门特别行政区")
        assert _resolve_region("台北") is None  # 台湾区县坐标 EMPTY，如实边界

    def test_unknown_returns_none(self):
        assert _resolve_region("不存在的地名XYZ") is None
        assert _resolve_region("") is None


class TestGetWeatherNationwide:
    def test_chengdu_live(self, monkeypatch):
        monkeypatch.setattr(tools, "_fetch_open_meteo",
                            lambda lat, lon, timeout=5.0: "晴，气温 17.5℃")
        out = get_weather.invoke({"city": "成都"})
        assert "四川省成都市" in out and "17.5" in out and "Open-Meteo" in out

    def test_unknown_region_guidance(self, monkeypatch):
        monkeypatch.setattr(tools, "_fetch_open_meteo", lambda *a, **k: "x")
        out = get_weather.invoke({"city": "火星"})
        assert "暂未找到" in out and "四川省成都市" in out  # 引导含示例

    def test_live_failure_honest_message(self, monkeypatch):
        """表命中但 Open-Meteo 失败且演示表无该市 → 如实说不可用（不编数据）。"""
        monkeypatch.setattr(tools, "_fetch_open_meteo", lambda *a, **k: None)
        out = get_weather.invoke({"city": "成都"})
        assert "暂时不可用" in out

    def test_live_failure_demo_fallback_for_listed_city(self, monkeypatch):
        """演示表城市（北京）失败 → 回演示串（FR-026 降级口径不变）。"""
        monkeypatch.setattr(tools, "_fetch_open_meteo", lambda *a, **k: None)
        out = get_weather.invoke({"city": "北京"})
        assert "北京今日天气：" in out and "。" in out

    def test_offline_mode_no_request(self, monkeypatch):
        """FR-038：离线不发请求；表外城市（成都）演示表也没有 → 引导。"""
        calls: list = []

        class _Cfg:
            offline = True

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        monkeypatch.setattr(tools, "_fetch_open_meteo",
                            lambda *a, **k: calls.append(1) or "x")
        out = get_weather.invoke({"city": "成都"})
        assert calls == []
        assert "暂无" in out  # 演示表口径文案
        # 演示表城市仍走演示串
        assert "北京今日天气：" in get_weather.invoke({"city": "北京"})

    def test_coords_passed_to_fetch(self, monkeypatch):
        seen: dict = {}

        def fake(lat, lon, timeout=5.0):
            seen.update(lat=lat, lon=lon)
            return "阴"

        monkeypatch.setattr(tools, "_fetch_open_meteo", fake)
        get_weather.invoke({"city": "重庆两江新区"})
        assert 29 < seen["lat"] < 30 and 106 < seen["lon"] < 107
