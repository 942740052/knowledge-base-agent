"""v1.19.5 回归：用量细分键名 + 模型连接测试判定。

覆盖三类断言：
1) usage 细分字段：LangChain `usage_metadata`（input/output）能写入
   message_usage.prompt_tokens / completion_tokens，旧键名仍兼容；
2) 空正文必须判失败：HTTP 200 + content="" + finish_reason=length → 502；
3) 推理模型在足够 token 预算下正常返回：max_tokens 可配置（≥512）且
   正文非空 → 200 ok=true。
"""

import importlib
import sqlite3
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture()
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_headers(client, cfg):
    from auth import register
    from db import init_db

    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, "fix_admin", "admin123456", role="admin")
    resp = client.post("/api/auth/login",
                       json={"username": "fix_admin", "password": "admin123456"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


class _FakeMsg:
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    def __init__(self, content, finish_reason):
        self.message = _FakeMsg(content)
        self.finish_reason = finish_reason


class _FakeResp:
    def __init__(self, content, finish_reason):
        self.choices = [_FakeChoice(content, finish_reason)]


class _FakeCompletions:
    def __init__(self, content, finish_reason, captured):
        self._content = content
        self._finish = finish_reason
        self._captured = captured

    def create(self, **kwargs):
        self._captured.update(kwargs)
        return _FakeResp(self._content, self._finish)


class _FakeChat:
    def __init__(self, content, finish_reason, captured):
        self.completions = _FakeCompletions(content, finish_reason, captured)


class _FakeOpenAI:
    def __init__(self, content, finish_reason, captured):
        self._content = content
        self._finish = finish_reason
        self._captured = captured

    def __call__(self, **kwargs):
        captured_client = _FakeChat(self._content, self._finish, self._captured)
        return type("Client", (), {"chat": captured_client})()


def _patch_openai(monkeypatch, content, finish_reason="stop"):
    captured = {}
    fake = _FakeOpenAI(content, finish_reason, captured)
    monkeypatch.setattr("openai.OpenAI", fake)
    return captured


class TestUsageDetail:
    """断言 1：usage 细分字段正确落库（v1.10–v1.19.4 恒为 NULL）。"""

    def test_langchain_usage_metadata_persists_input_output(self, offline_cfg):
        from db import init_db, save_message_usage

        cfg = offline_cfg
        init_db(cfg.db_path_abs)
        save_message_usage(
            cfg.db_path_abs, "sess-v1195", 1, "rag", "deepseek-chat",
            {"input_tokens": 120, "output_tokens": 36, "total_tokens": 156},
            duration_ms=880,
        )
        conn = sqlite3.connect(cfg.db_path_abs)
        try:
            row = conn.execute(
                "SELECT prompt_tokens, completion_tokens, total_tokens "
                "FROM message_usage WHERE session_id='sess-v1195'"
            ).fetchone()
        finally:
            conn.close()
        assert row == (120, 36, 156)

    def test_openai_legacy_keys_still_supported(self, offline_cfg):
        from db import init_db, save_message_usage

        cfg = offline_cfg
        init_db(cfg.db_path_abs)
        save_message_usage(
            cfg.db_path_abs, "sess-legacy", 1, "chat", "deepseek-chat",
            {"prompt_tokens": 64, "completion_tokens": 18, "total_tokens": 82},
            duration_ms=300,
        )
        conn = sqlite3.connect(cfg.db_path_abs)
        try:
            row = conn.execute(
                "SELECT prompt_tokens, completion_tokens, total_tokens "
                "FROM message_usage WHERE session_id='sess-legacy'"
            ).fetchone()
        finally:
            conn.close()
        assert row == (64, 18, 82)

    def test_total_backfilled_when_absent(self, offline_cfg):
        from db import init_db, save_message_usage

        cfg = offline_cfg
        init_db(cfg.db_path_abs)
        save_message_usage(
            cfg.db_path_abs, "sess-sum", 1, "rag", "kimi",
            {"input_tokens": 100, "output_tokens": 20},
            duration_ms=500,
        )
        conn = sqlite3.connect(cfg.db_path_abs)
        try:
            row = conn.execute(
                "SELECT prompt_tokens, completion_tokens, total_tokens "
                "FROM message_usage WHERE session_id='sess-sum'"
            ).fetchone()
        finally:
            conn.close()
        assert row == (100, 20, 120)


class TestConnectionJudge:
    """断言 2/3：空正文判失败 + 推理模型足够预算能通过。"""

    def test_empty_reply_is_failure(self, offline_cfg, client, monkeypatch):
        headers = _admin_headers(client, offline_cfg)
        captured = _patch_openai(monkeypatch, "", finish_reason="length")
        resp = client.post("/api/model-configs/test", headers=headers, json={
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test",
            "model_name": "moonshotai/kimi-k3.1-pro",
        })
        assert captured["max_tokens"] == 512
        assert resp.status_code == 502
        detail = resp.json()["detail"]
        assert "空正文" in detail
        assert "finish_reason=length" in detail

    def test_reasoning_model_with_enough_budget_passes(self, offline_cfg, client, monkeypatch):
        offline_cfg.model_test_max_tokens = 1024
        headers = _admin_headers(client, offline_cfg)
        captured = _patch_openai(monkeypatch, "连接成功", finish_reason="stop")
        resp = client.post("/api/model-configs/test", headers=headers, json={
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test",
            "model_name": "moonshotai/kimi-k3.1-pro",
        })
        assert captured["max_tokens"] == 1024
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["reply"] == "连接成功"
        assert body["finish_reason"] == "stop"
        assert body["max_tokens"] == 1024

    def test_budget_below_floor_is_clamped(self, offline_cfg, client, monkeypatch):
        """配置写 32 也必须夹到 512，避免再次出现推理模型预算耗尽。"""
        offline_cfg.model_test_max_tokens = 32
        headers = _admin_headers(client, offline_cfg)
        captured = _patch_openai(monkeypatch, "连接成功", finish_reason="stop")
        resp = client.post("/api/model-configs/test", headers=headers, json={
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test",
            "model_name": "deepseek-chat",
        })
        assert resp.status_code == 200
        assert captured["max_tokens"] == 512
