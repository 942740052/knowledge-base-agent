from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import config
from api import chat, deps, model_configs, models
from db import create_model_config, init_db
from qa import answerability
from utils.offline import OfflineChatModel


@pytest.fixture()
def configured(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "_ENV_FILE", tmp_path / "absent.env")
    for key in ("KB_CHAT_PROVIDER", "KB_ALLOW_OFFLINE", "KB_DB_PATH", "OPENROUTER_API_KEY",
                "DEEPSEEK_API_KEY", "MODELSCOPE_API_KEY", "SILICONFLOW_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("JWT_SECRET", "test-signing-key")
    monkeypatch.setenv("SILICONFLOW_API_KEY", "test-embedding-key")
    monkeypatch.setenv("KB_DB_PATH", str(tmp_path / "app.db"))


def test_prefers_deepseek_with_cloud_free_allowance(configured, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    monkeypatch.setenv("MODELSCOPE_API_KEY", "ms-credential")
    cfg = config.load_config()
    config.validate_config(cfg)
    assert cfg.free_chat and cfg.chat_provider == "modelscope-free"
    assert config.get_chat_model(cfg).model_name == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert answerability._build_model(cfg).openai_api_base == "https://api-inference.modelscope.cn/v1"
    assert cfg.embed_model == "BAAI/bge-m3" and cfg.rerank_model == "BAAI/bge-reranker-v2-m3"


def test_openrouter_is_zero_price_and_offline_is_isolated(configured, monkeypatch):
    cfg = config.load_config()
    with pytest.raises(config.ConfigError, match="MODELSCOPE_API_KEY"):
        config.validate_config(cfg)
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    cfg = deps.get_cfg()
    model = config.get_chat_model(cfg)
    assert model.model_name == "openrouter/free"
    assert model.extra_body["provider"]["max_price"] == {"prompt": 0, "completion": 0, "request": 0}
    monkeypatch.setenv("KB_ALLOW_OFFLINE", "1")
    assert isinstance(config.get_chat_model(deps.get_cfg()), OfflineChatModel)


def test_saved_cloud_default_does_not_override_free_mode(configured, monkeypatch):
    monkeypatch.setenv("MODELSCOPE_API_KEY", "ms-credential")
    cfg = config.load_config()
    init_db(cfg.db_path_abs)
    cloud = create_model_config(cfg.db_path_abs, "已有云模型", "https://example.com/v1",
                                "paid-model", "example-key", is_default=True)
    app = FastAPI()
    app.dependency_overrides[deps.get_current_user] = lambda: {"id": 1, "role": "admin"}
    for module, prefix in ((chat, "/api"), (models, "/api/models"),
                           (model_configs, "/api/model-configs")):
        monkeypatch.setattr(module, "get_cfg", lambda: cfg)
        app.include_router(module.router, prefix=prefix)

    class Graph:
        def __init__(self, _cfg, _user, chat_model=None, **_kwargs):
            self.name = (chat_model or config.get_chat_model(_cfg)).model_name

        def get_state(self, _cfg):
            return SimpleNamespace(values={})

        def stream(self, *_args, **_kwargs):
            yield "values", {"route": "kb", "answer": self.name}

    monkeypatch.setattr(chat, "build_graph", Graph)
    monkeypatch.setattr(chat, "_auto_title", lambda *_: None)
    monkeypatch.setattr(chat, "_suggest_followups", lambda *_: [])
    client = TestClient(app)
    assert client.get("/api/model-configs/effective").json()["source"] == "free"
    catalog = client.get("/api/models").json()
    assert catalog["chat"]["free"] is True
    assert catalog["chat"]["base_url"] == "https://api-inference.modelscope.cn/v1"
    assert '"answer": "deepseek-ai/DeepSeek-V4.1-Flash-1017"' in client.post(
        "/api/chat", json={"question": "请回答"}).text
    explicit = client.post("/api/chat", json={"question": "请回答", "model_id": cloud["id"]})
    assert '"answer": "paid-model"' in explicit.text
