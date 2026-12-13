"""演示模式（KB_DEMO_MODE=1）测试：路由裁剪 + 匿名 chat + 额度熔断。

覆盖：
- 白名单：/api/health 200；chat 路由存在（空问题 400 而非 404）
- 只读白名单：models / agents / docs 的 GET 可用（前端首屏数据源）
- 裁剪：/api/auth/login 404、/api/sessions 404、POST /api/docs（上传）不注册
- 熔断：同一分钟第 11 次 POST /api/chat 返回 429 + Retry-After
- 回归：非 demo 模式路由完整（/api/docs 存在，401 而非 404）
"""

import importlib
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 白名单路由模块的 get_cfg → 离线 + 临时路径（隔离项目数据）。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.chat", "api.knowledge", "api.kb",
                "api.models", "api.agents", "api.docs"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def demo_client(api_cfg, monkeypatch, tmp_path):
    """demo 模式应用：临时限流库隔离，避免污染系统临时目录共享计数。"""
    monkeypatch.setenv("KB_DEMO_MODE", "1")
    monkeypatch.setenv("KB_DEMO_RATE_DB", str(tmp_path / "rate.db"))
    from api.app import create_app
    with TestClient(create_app()) as c:
        yield c
    # 卸载以 demo 环境构建的 api.app 模块（模块级 app = create_app() 会缓存），
    # 后续测试文件重 import 时以恢复后的环境重建非 demo 应用，避免会话内串扰。
    # 注意：此处先手动清 env——本清理先于 monkeypatch 的 env 还原执行
    import os
    os.environ.pop("KB_DEMO_MODE", None)
    sys.modules.pop("api.app", None)


class TestDemoRoutes:
    def test_health_ok(self, demo_client):
        resp = demo_client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_auth_login_404(self, demo_client):
        # 路由未注册：API 前缀 GET 落 404，POST 命中 SPA 静态挂载回 405（均符合口径）
        assert demo_client.post(
            "/api/auth/login", json={"username": "x", "password": "y"}).status_code == 405
        assert demo_client.get("/api/auth/login").status_code == 404

    def test_docs_get_ok(self, demo_client):
        """docs 只读白名单：GET /api/docs（文档列表）在演示环境可用。"""
        assert demo_client.get("/api/docs").status_code == 200

    def test_models_get_ok(self, demo_client):
        """演示环境补注册模型目录只读路由：GET /api/models 非 404（前端首屏依赖）。"""
        resp = demo_client.get("/api/models")
        assert resp.status_code == 200
        assert "chat" in resp.json()

    def test_docs_upload_still_404(self, demo_client):
        """只读白名单口子只放 GET：POST /api/docs（上传）仍不注册（404/405）。"""
        assert demo_client.post("/api/docs").status_code in (404, 405)

    def test_sessions_404(self, demo_client):
        assert demo_client.get("/api/sessions").status_code == 404

    def test_chat_route_exists(self, demo_client):
        """chat 在白名单：空问题走业务校验返回 400（而非路由不存在的 404）。"""
        resp = demo_client.post("/api/chat", json={"question": ""})
        assert resp.status_code == 400


class TestDemoRateLimit:
    def test_11th_chat_429(self, demo_client):
        for i in range(10):
            resp = demo_client.post("/api/chat", json={"question": ""})
            assert resp.status_code == 400, f"第 {i + 1} 次应为业务 400"
        resp = demo_client.post("/api/chat", json={"question": ""})
        assert resp.status_code == 429
        assert resp.headers.get("Retry-After", "").isdigit()


class TestNonDemoRegression:
    def test_routes_present_without_demo(self, api_cfg, monkeypatch):
        """非 demo 模式回归：管理路由照常注册（未登录 401 而非 404）。"""
        monkeypatch.delenv("KB_DEMO_MODE", raising=False)
        from api.app import create_app
        with TestClient(create_app()) as c:
            assert c.get("/api/health").status_code == 200
            assert c.get("/api/docs").status_code == 401
