"""v1.23.3 工具完整性补齐（LLD §6.17）。

覆盖：employee 表读库与降级（query_employee 真实化）、date_calc 四操作、
exchange_rate 成功/失败（mock）、unit_convert 五族换算（含温度三向与 -40
边界）、意图正则命中与不误伤、种子 v8（数据分析师追加三工具 + calc MCP）。
"""

import json
import sqlite3
from datetime import datetime

import pytest

import agent.tools as tools
from agent.tools import (
    TOOL_CATALOG,
    TOOL_REGISTRY,
    _parse_date,
    date_calc,
    exchange_rate,
    query_employee,
    unit_convert,
)


class TestEmployee:
    def test_reads_from_real_db(self, monkeypatch, tmp_path):
        """employee 表有数据 → 读库（含 mobile/email 字段）。"""
        db = tmp_path / "t.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE employee (name TEXT, department TEXT,"
                     " title TEXT, extension TEXT, mobile TEXT, email TEXT)")
        conn.execute("INSERT INTO employee VALUES ('王五','测试部','QA','9001',"
                     "'13900000000','wangwu@x.com')")
        conn.commit(); conn.close()

        class _Cfg:
            db_path_abs = str(db)

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        out = query_employee.invoke({"name": "王五"})
        assert "测试部" in out and "13900000000" in out and "wangwu@x.com" in out

    def test_falls_back_to_static_table_on_error(self, monkeypatch):
        """库不可达 → 回退静态演示表（FR-026）。"""

        class _Cfg:
            db_path_abs = "/nonexistent/x.db"

        import config as config_mod
        monkeypatch.setattr(config_mod, "load_config", lambda *a, **k: _Cfg())
        out = query_employee.invoke({"name": "李娜"})
        assert "产品部" in out and "8032" in out

    def test_unknown_member_lists_roster(self, monkeypatch):
        out = query_employee.invoke({"name": "不存在的人"})
        assert "未找到" in out and "张伟" in out


class TestParseDate:
    def test_three_formats(self):
        assert _parse_date("2026-11-06") == datetime(2026, 11, 6)
        assert _parse_date("20261106") == datetime(2026, 11, 6)
        assert _parse_date("2026年11月6日") == datetime(2026, 11, 6)

    def test_invalid_raises(self):
        with pytest.raises(ValueError):
            _parse_date("not-a-date")
        with pytest.raises(ValueError):
            _parse_date("")


class TestDateCalc:
    def test_today(self):
        out = date_calc.invoke({"op": "today"})
        assert datetime.now().strftime("%Y-%m-%d") in out and "星期" in out

    def test_weekday(self):
        assert "星期一" in date_calc.invoke({"op": "weekday", "date": "2027-06-07"})

    def test_diff(self):
        out = date_calc.invoke({"op": "diff", "date": "2026-12-31"})
        assert "相差" in out and "天" in out

    def test_add_known_value(self):
        out = date_calc.invoke({"op": "add", "date": "2026-11-06", "days": 100})
        assert "2027-02-14" in out and "星期日" in out

    def test_bad_date_and_op(self):
        assert "无法解析" in date_calc.invoke({"op": "diff", "date": "xx"})
        assert "不支持的操作" in date_calc.invoke({"op": "zzz", "date": "2026-01-01"})


class _FakeRateResponse:
    def __init__(self, payload):
        self._p = payload

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps(self._p).encode("utf-8")


class TestExchangeRate:
    def test_success_conversion(self, monkeypatch):
        payload = {"result": "success", "rates": {"CNY": 6.6825},
                   "time_last_update_utc": "Fri, 06 Nov 2026"}
        monkeypatch.setattr(__import__("urllib.request", fromlist=["urlopen"]),
                            "urlopen", lambda req, timeout=None: _FakeRateResponse(payload))
        out = exchange_rate.invoke({"base": "USD", "target": "CNY", "amount": 100})
        assert "668.25" in out and "6.6825" in out

    def test_unknown_currency(self, monkeypatch):
        payload = {"result": "success", "rates": {"CNY": 6.68}}
        monkeypatch.setattr(__import__("urllib.request", fromlist=["urlopen"]),
                            "urlopen", lambda req, timeout=None: _FakeRateResponse(payload))
        out = exchange_rate.invoke({"base": "USD", "target": "XXX"})
        assert "不支持" in out

    def test_network_failure_honest_error(self, monkeypatch):
        """汇率失败如实报错，不编数、无演示降级（LLD §6.17.3 口径）。"""
        import urllib.request

        def boom(req, timeout=None):
            raise OSError("network down")

        monkeypatch.setattr(urllib.request, "urlopen", boom)
        out = exchange_rate.invoke({})
        assert "汇率查询失败" in out


class TestUnitConvert:
    def test_length(self):
        assert "2.54" in unit_convert.invoke({"value": 1, "from_unit": "英寸",
                                              "to_unit": "厘米"})

    def test_weight(self):
        assert "45.3592" in unit_convert.invoke({"value": 100, "from_unit": "磅",
                                                 "to_unit": "公斤"})

    def test_area_and_data(self):
        assert "6666.67" in unit_convert.invoke({"value": 10, "from_unit": "亩",
                                                 "to_unit": "平方米"}) or \
               "6666.7" in unit_convert.invoke({"value": 10, "from_unit": "亩",
                                                "to_unit": "平方米"})
        assert "5120" in unit_convert.invoke({"value": 5, "from_unit": "GB",
                                              "to_unit": "MB"})

    def test_temperature_three_way(self):
        assert "37.7" in unit_convert.invoke({"value": 100, "from_unit": "F",
                                              "to_unit": "C"})
        assert "-40" in unit_convert.invoke({"value": -40, "from_unit": "C",
                                             "to_unit": "F"})  # -40C = -40F
        assert "273.15" in unit_convert.invoke({"value": 0, "from_unit": "C",
                                                "to_unit": "K"})

    def test_unknown_unit_lists_supported(self):
        out = unit_convert.invoke({"value": 1, "from_unit": "光年", "to_unit": "米"})
        assert "暂不支持" in out and "公斤" in out


class TestRegistryAndIntent:
    def test_new_tools_registered(self):
        assert {"date_calc", "exchange_rate", "unit_convert"} <= set(TOOL_REGISTRY)
        ids = {t["id"] for t in TOOL_CATALOG}
        assert {"date_calc", "exchange_rate", "unit_convert"} <= ids

    def test_intent_patterns_hit(self):
        from agent.tools import _TOOL_PATTERNS
        for q in ("到年底还剩多少天", "1000天后是哪天", "两个日期相差几天"):
            assert _TOOL_PATTERNS["date_calc"].search(q), q
        for q in ("美元兑人民币汇率", "100美元换多少人民币", "今天欧元汇率"):
            assert _TOOL_PATTERNS["exchange_rate"].search(q), q
        for q in ("100磅等于多少公斤", "5GB是多少MB", "把30摄氏度换算成华氏度"):
            assert _TOOL_PATTERNS["unit_convert"].search(q), q

    def test_intent_no_false_positive(self):
        from agent.tools import _TOOL_PATTERNS
        assert not _TOOL_PATTERNS["date_calc"].search("公司年假有几天政策是什么")
        assert not _TOOL_PATTERNS["exchange_rate"].search("知识库切分策略")


class TestSeedV8:
    def test_analyst_gets_new_tools_and_calc_mcp(self, tmp_path):
        """种子 v8：数据分析师追加三工具 + service_id=3；幂等。"""
        from db import init_db, seed_builtin_agents
        db = str(tmp_path / "seed.db")
        init_db(db)
        seed_builtin_agents(db)
        seed_builtin_agents(db)  # 幂等：跑两遍结果一致
        conn = sqlite3.connect(db)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT tools, mcp_servers, seed_version FROM agent "
                           "WHERE name='数据分析师'").fetchone()
        conn.close()
        tool_list = json.loads(row["tools"])
        for t in ("date_calc", "exchange_rate", "unit_convert"):
            assert t in tool_list
        assert any(m.get("service_id") == 3
                   for m in json.loads(row["mcp_servers"]))
        assert row["seed_version"] == 8

    def test_employee_seeded(self, tmp_path):
        from db import init_db
        db = str(tmp_path / "emp.db")
        init_db(db)
        conn = sqlite3.connect(db)
        n = conn.execute("SELECT COUNT(*) FROM employee").fetchone()[0]
        conn.close()
        assert n == 4
