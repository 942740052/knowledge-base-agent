"""v1.13.0 全量对齐（集成中心一期：MCP 服务注册中心 / 联网搜索提供商）测试。

覆盖（LLD §1.10.4 v1.13.0 小节）：
- db 层：mcp_service CRUD / check 落库 / 引用计数；search_provider CRUD /
  is_default 唯一切换 / api_key 保留语义
- expand_mcp_services：注册表展开 / 禁用丢弃 / 旧内联透传 / 混合
- API mcp-services：CRUD admin 闸 / 语义校验 / 同名 400 / 被引用 400 /
  env_vars 脱敏 / **真实 stdio 连接测试**（mcp_demo_server.py 子进程）
- API search-providers：CRUD + api_key 脱敏 + is_default + /types
- 智能体校验：service_id 不存在 400
- web_search 链：DB 默认行优先（monkeypatch env 清空也能走 DB key）
"""

import importlib
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402

DEMO_SERVER = SRC.parent / "mcp_demo_server.py"


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（同 test_api.py）。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.automations",
                "api.notifications", "api.favorites",
                "api.mcp_services", "api.search_providers"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_headers(client, offline_cfg, name="boss13"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


# ---------- db 层 ----------

class TestDb:
    def test_mcp_service_crud_and_check(self, offline_cfg):
        from db import (
            create_mcp_service, get_mcp_service, init_db,
            list_mcp_services, set_mcp_service_check, update_mcp_service,
        )
        init_db(offline_cfg.db_path_abs)
        s = create_mcp_service(offline_cfg.db_path_abs, "demo", "演示", "stdio",
                               "python", ["mcp_demo_server.py"], "", {}, 1)
        assert s["enabled"] == 1
        # 同名
        from db import get_mcp_service_by_name
        assert get_mcp_service_by_name(offline_cfg.db_path_abs, "demo")["id"] == s["id"]
        # check 落库
        set_mcp_service_check(offline_cfg.db_path_abs, s["id"], "ok", None, ["get_notice"])
        row = get_mcp_service(offline_cfg.db_path_abs, s["id"])
        assert row["last_status"] == "ok" and "get_notice" in row["tool_names"]
        # 停用 + enabled_only 过滤
        update_mcp_service(offline_cfg.db_path_abs, s["id"], {"enabled": 0})
        assert list_mcp_services(offline_cfg.db_path_abs, enabled_only=True) == []

    def test_search_provider_default_unique(self, offline_cfg):
        from db import (
            create_search_provider, get_default_search_provider,
            get_search_provider, init_db,
            set_default_search_provider, update_search_provider,
        )
        init_db(offline_cfg.db_path_abs)
        a = create_search_provider(offline_cfg.db_path_abs, "主", "tavily",
                                   "sk-a", "https://api.tavily.com", 1)
        set_default_search_provider(offline_cfg.db_path_abs, a["id"])
        assert get_default_search_provider(offline_cfg.db_path_abs)["id"] == a["id"]
        b = create_search_provider(offline_cfg.db_path_abs, "备", "tavily",
                                   "sk-b", "https://api.tavily.com", 1)
        set_default_search_provider(offline_cfg.db_path_abs, b["id"])
        assert get_default_search_provider(offline_cfg.db_path_abs)["id"] == b["id"]
        # api_key 保留语义：PATCH 空 key 不覆盖
        update_search_provider(offline_cfg.db_path_abs, a["id"], {"api_key": ""})
        assert get_search_provider(offline_cfg.db_path_abs, a["id"])["api_key"] == "sk-a"


# ---------- expand_mcp_services ----------

class TestExpand:
    def test_expand_service_id_and_legacy(self, offline_cfg):
        from agent.tools import expand_mcp_services
        from db import create_mcp_service, init_db, update_mcp_service
        init_db(offline_cfg.db_path_abs)
        s = create_mcp_service(offline_cfg.db_path_abs, "reg", "", "stdio",
                               "python", ["demo.py"], "", {"TOKEN": "x"}, 1)
        legacy = {"name": "old", "transport": "stdio", "command": "py", "args": []}
        out = expand_mcp_services(offline_cfg.db_path_abs,
                                  [{"service_id": s["id"]}, legacy])
        assert out[0]["name"] == "reg" and out[0]["env"] == {"TOKEN": "x"}
        assert out[1] == legacy  # 旧内联透传
        # 停用的服务被丢弃
        update_mcp_service(offline_cfg.db_path_abs, s["id"], {"enabled": 0})
        out2 = expand_mcp_services(offline_cfg.db_path_abs, [{"service_id": s["id"]}])
        assert out2 == []
        # 不存在的 service_id 丢弃
        assert expand_mcp_services(offline_cfg.db_path_abs, [{"service_id": 999}]) == []


# ---------- API：MCP 服务 ----------

class TestMcpServicesApi:
    def test_crud_and_gates(self, offline_cfg, client, api_cfg):
        headers = _admin_headers(client, api_cfg)
        # employee 403
        from auth import register
        try:
            register(api_cfg.db_path_abs, "emp13", "pw123456")
        except ValueError:
            pass
        emp = client.post("/api/auth/login", json={"username": "emp13", "password": "pw123456"}).json()["token"]
        assert client.get("/api/mcp-services",
                          headers={"Authorization": f"Bearer {emp}"}).status_code == 403
        # 语义校验
        assert client.post("/api/mcp-services", json={"name": "x", "transport": "stdio"},
                           headers=headers).status_code == 400
        # 创建（env_vars 脱敏）
        resp = client.post("/api/mcp-services", json={
            "name": "演示服务", "transport": "stdio", "command": "python",
            "args": ["mcp_demo_server.py"], "env_vars": {"TOKEN": "secret"}},
            headers=headers)
        assert resp.status_code == 200
        row = resp.json()
        assert row["env_vars"] == {"TOKEN": "***"}  # 值脱敏
        sid = row["id"]
        # 同名 400
        assert client.post("/api/mcp-services", json={
            "name": "演示服务", "transport": "stdio", "command": "x"},
            headers=headers).status_code == 400
        # 列表脱敏
        rows = client.get("/api/mcp-services", headers=headers).json()
        assert rows[0]["env_vars"] == {"TOKEN": "***"}

        # 真实 stdio 连接测试（mcp_demo_server.py 子进程）
        check = client.post(f"/api/mcp-services/{sid}/check", headers=headers).json()
        assert check["status"] == "ok", check
        assert any(t["name"] == "get_notice" for t in check["tools"])
        # tools 端点（不重连）
        tools = client.get(f"/api/mcp-services/{sid}/tools", headers=headers).json()
        assert "get_notice" in tools["tool_names"]

        # 智能体引用后删除被拒
        client.post("/api/agents", json={
            "name": "引用智能体", "mcp_servers": [{"service_id": sid}]}, headers=headers)
        assert client.delete(f"/api/mcp-services/{sid}", headers=headers).status_code == 400

        # service_id 不存在校验（智能体创建）
        assert client.post("/api/agents", json={
            "name": "坏引用", "mcp_servers": [{"service_id": 999}]}, headers=headers).status_code == 400


# ---------- API：搜索提供商 ----------

class TestSearchProvidersApi:
    def test_crud_and_masking(self, offline_cfg, client, api_cfg):
        headers = _admin_headers(client, api_cfg)
        resp = client.post("/api/search-providers", json={
            "name": "Tavily主", "provider": "tavily", "api_key": "sk-live-123",
            "base_url": "https://api.tavily.com"}, headers=headers)
        assert resp.status_code == 200
        row = resp.json()
        assert "api_key" not in row and row["key_configured"] is True  # 脱敏
        pid = row["id"]
        # types 矩阵
        types = client.get("/api/search-providers/types", headers=headers).json()["types"]
        assert {t["id"] for t in types} == {"tavily", "serpapi", "bing"}
        # 设默认 + 未实现执行器的 test 400
        assert client.post(f"/api/search-providers/{pid}/default", headers=headers).json() == {"default": True}
        # 无 key 的提供商 test → failed（不发网络请求）
        r2 = client.post("/api/search-providers", json={
            "name": "无Key", "provider": "tavily"}, headers=headers).json()
        t = client.post(f"/api/search-providers/{r2['id']}/test", headers=headers).json()
        assert t["status"] == "failed" and "Key" in t["error"]
        # DELETE
        assert client.delete(f"/api/search-providers/{pid}", headers=headers).status_code == 200


# ---------- web_search 提供商链 ----------

class TestSearchChain:
    def test_db_default_preferred(self, offline_cfg, monkeypatch):
        """DB 默认行优先于 env：清空 env 后仍能用 DB 行的 key 解析。"""
        from agent import tools as T
        monkeypatch.delenv("TAVILY_API_KEY", raising=False)
        from db import create_search_provider, init_db, set_default_search_provider
        init_db(offline_cfg.db_path_abs)
        p = create_search_provider(offline_cfg.db_path_abs, "DB行", "tavily",
                                   "sk-from-db", "https://api.tavily.com", 1)
        set_default_search_provider(offline_cfg.db_path_abs, p["id"])
        # monkeypatch load_config 指向临时库
        import config as cfg_mod
        monkeypatch.setattr(cfg_mod, "load_config", lambda offline=False: offline_cfg)
        resolved = T._resolve_search_provider()
        assert resolved == ("sk-from-db", "https://api.tavily.com")

    def test_env_fallback(self, offline_cfg, monkeypatch):
        """无 DB 行 → env TAVILY_API_KEY 兜底。"""
        from agent import tools as T
        monkeypatch.setenv("TAVILY_API_KEY", "sk-env-1")
        import config as cfg_mod
        monkeypatch.setattr(cfg_mod, "load_config", lambda offline=False: offline_cfg)
        resolved = T._resolve_search_provider()
        assert resolved == ("sk-env-1", "https://api.tavily.com")

    def test_no_key_message(self, offline_cfg, monkeypatch):
        """两者皆无 → web_search 返回可读提示。"""
        from agent import tools as T
        monkeypatch.delenv("TAVILY_API_KEY", raising=False)
        import config as cfg_mod
        monkeypatch.setattr(cfg_mod, "load_config", lambda offline=False: offline_cfg)
        msg = T.web_search.invoke({"query": "今天天气"})
        assert "集成中心" in msg
