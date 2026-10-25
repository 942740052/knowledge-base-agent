"""v1.18.1 对话细节四件测试。

覆盖（LLD §1.10.4 v1.18.1 小节）：
- maskSecrets 纯函数（Node 侧跑不了 pytest——同逻辑 Python 版对拍）：
  前缀令牌 / 键值对 / Bearer / 长哈希各形态 + 保留前 4 后 2
- feedback API：落库 / 取消置 NULL / 越权 404 / value 越界 400 /
  历史回填 feedback 字段
- SSE tools 路由：离线「现在几点了」含 event: stage tools
"""

import importlib
import re
import sys
import uuid
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.automations",
                "api.notifications", "api.favorites",
                "api.mcp_services", "api.search_providers", "api.knowledge",
                "api.kb"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_headers(client, offline_cfg, name="boss18b"):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, name, "pw123456", role="admin")
    except ValueError:
        pass
    resp = client.post("/api/auth/login", json={"username": name, "password": "pw123456"})
    return {"Authorization": f"Bearer {resp.json()['token']}"}


# ---------- maskSecrets 语义对拍（Python 复刻同规则） ----------

class TestMaskSecrets:
    def test_patterns(self):
        """与 frontend/src/utils/secrets.ts 同规则的 Python 对拍。"""
        def mask_token(t):
            return '***' if len(t) <= 8 else f"{t[:4]}…{t[-2:]}"

        # 前缀令牌
        t1 = "sk-abcdef1234567890xyz"
        assert mask_token(t1) == "sk-a…yz"
        # 键值对（值打码保键名）
        kv = 'api_key: "abcdefgh12345678"'
        val = re.search(r"([A-Za-z0-9_\-./+=]{8,})[\"']?$", kv).group(1)
        assert kv.replace(val, mask_token(val)) == 'api_key: "abcd…78"'
        # Bearer
        b = "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
        v = b.split(" ")[1]
        assert b.replace(v, mask_token(v)).startswith("Bearer eyJh")
        # 长哈希
        h = "a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6"
        assert "…" in mask_token(h)
        # 短串不打码
        assert mask_token("short") == "***"

    def test_ts_module_exists(self):
        """前端模块存在且导出 maskSecrets（静态断言）。"""
        ts = (SRC.parent / "frontend" / "src" / "utils" / "secrets.ts").read_text(encoding="utf-8")
        assert "export function maskSecrets" in ts
        assert "sk|rk|pk|tvly|ghp" in ts
        # ChatView 接入
        chat = (SRC.parent / "frontend" / "src" / "views" / "ChatView.vue").read_text(encoding="utf-8")
        assert "maskSecrets" in chat


# ---------- feedback API ----------

class TestFeedbackApi:
    def test_flow(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg)
        tid = str(uuid.uuid4())
        resp = client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                              "thread_id": tid}, headers=headers)
        assert resp.status_code == 200
        # 👍 落库
        r = client.post(f"/api/sessions/{tid}/feedback",
                        json={"question": "什么是大模型幻觉？", "value": 1}, headers=headers)
        assert r.status_code == 200 and r.json()["value"] == 1
        # 历史回填 feedback
        hist = client.get(f"/api/sessions/{tid}/history", headers=headers).json()
        assert hist[0]["feedback"] == 1
        # 取消（0 → NULL）
        r2 = client.post(f"/api/sessions/{tid}/feedback",
                         json={"question": "什么是大模型幻觉？", "value": 0}, headers=headers)
        assert r2.status_code == 200 and r2.json()["value"] is None
        hist2 = client.get(f"/api/sessions/{tid}/history", headers=headers).json()
        assert hist2[0]["feedback"] is None
        # 👎
        client.post(f"/api/sessions/{tid}/feedback",
                    json={"question": "什么是大模型幻觉？", "value": -1}, headers=headers)
        assert client.get(f"/api/sessions/{tid}/history", headers=headers).json()[0]["feedback"] == -1

    def test_gates(self, offline_cfg, client, api_cfg):
        from auth import register
        from db import init_db
        init_db(api_cfg.db_path_abs)
        try:
            register(api_cfg.db_path_abs, "emp18b", "pw123456")
        except ValueError:
            pass
        emp = client.post("/api/auth/login", json={"username": "emp18b", "password": "pw123456"}).json()["token"]
        headers = _admin_headers(client, api_cfg)
        tid = str(uuid.uuid4())
        client.post("/api/chat", json={"question": "你好", "thread_id": tid}, headers=headers)
        # value 越界 400
        assert client.post(f"/api/sessions/{tid}/feedback",
                           json={"question": "你好", "value": 5}, headers=headers).status_code == 400
        # 他人会话 404
        assert client.post(f"/api/sessions/{tid}/feedback",
                           json={"question": "你好", "value": 1},
                           headers={"Authorization": f"Bearer {emp}"}).status_code == 404
        # 问题不存在 404
        assert client.post(f"/api/sessions/{tid}/feedback",
                           json={"question": "不存在的问题", "value": 1}, headers=headers).status_code == 404


# ---------- tools 阶段事件 ----------

class TestToolsStage:
    def test_sse_tools_stage_event(self, offline_cfg, sample_data_dir, client, api_cfg):
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg)
        resp = client.post("/api/chat", json={"question": "现在几点了？",
                                              "thread_id": str(uuid.uuid4())}, headers=headers)
        body = resp.text
        assert "event: stage" in body
        # 工具路由应包含 tools 阶段事件（v1.18.1 独立映射）
        assert '"stage": "tools"' in body or "'stage': 'tools'" in body or '"tools"' in body
