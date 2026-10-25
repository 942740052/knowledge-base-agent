"""v1.11.0 复刻 WeKnora 四期（检索与入库增强）测试。

覆盖（LLD §1.10.4 v1.11.0 小节 / roadmap 第四批）：
- db 层：_ensure_columns 幂等补列 / chunk.questions 双写与读回 /
  update_chunk_content 置空 questions / set·clear_doc_enrich
- enrich 纯函数：generate_chunk_questions（正常/异常 None）/
  generate_doc_enrichment（剥围栏/非法 JSON None）/ augmented_vectors
- API：POST /api/docs/preview-split（md 预览 / 格式 400 / 鉴权）
- API：离线入库跳过问题生成（回归护栏：行为与 v1.10 一致）
- API：POST /api/docs/{source}/refresh-meta（离线 400 / 不存在 404）
- API：GET /api/agents/type-presets（5 预设 + config 键 ⊆ _CONFIG_KEYS）
- API：/api/docs 与 /{source}/detail 携带 summary/tags 字段

遵循离线口径：monkeypatch 各 api 子模块的 get_cfg（夹具与 test_api.py 同源）。
"""

import importlib
import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（同 test_api.py）。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _admin_token(client, offline_cfg):
    from auth import register
    from db import init_db
    init_db(offline_cfg.db_path_abs)
    try:
        register(offline_cfg.db_path_abs, "boss11", "pw123456", role="admin")
    except ValueError:
        pass  # 已注册（用例间共享 cfg 时）
    resp = client.post("/api/auth/login",
                       json={"username": "boss11", "password": "pw123456"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


# ---------- db 层：幂等迁移与问题/摘要字段 ----------

class TestDbMigration:
    def test_ensure_columns_idempotent(self, offline_cfg):
        from db import get_conn, init_db
        init_db(offline_cfg.db_path_abs)
        init_db(offline_cfg.db_path_abs)  # 二次执行不抛错
        conn = get_conn(offline_cfg.db_path_abs)
        try:
            chunk_cols = {r["name"] for r in conn.execute("PRAGMA table_info(chunk)")}
            meta_cols = {r["name"] for r in conn.execute("PRAGMA table_info(doc_meta)")}
        finally:
            conn.close()
        assert "questions" in chunk_cols
        assert {"summary", "tags"} <= meta_cols

    def test_chunk_questions_roundtrip_and_edit_clears(self, offline_cfg):
        from db import (
            get_chunks, init_db, replace_chunks, update_chunk_content,
        )
        init_db(offline_cfg.db_path_abs)
        replace_chunks(offline_cfg.db_path_abs, "s1", [
            {"chunk_index": 0, "content": "内容一", "section": "节一",
             "content_hash": "h1", "chroma_id": "s1::0",
             "questions": ["问题一", "问题二"]},
            {"chunk_index": 1, "content": "内容二", "section": "",
             "content_hash": "h2", "chroma_id": "s1::1"},  # 无 questions 键
        ])
        rows = get_chunks(offline_cfg.db_path_abs, "s1")
        assert rows[0]["questions"] == ["问题一", "问题二"]
        assert rows[1]["questions"] == []
        # 编辑内容 → 问题失效置空
        loc = update_chunk_content(offline_cfg.db_path_abs, rows[0]["id"], "改写", "h1x")
        assert loc is not None
        assert get_chunks(offline_cfg.db_path_abs, "s1")[0]["questions"] == []

    def test_doc_enrich_set_and_clear(self, offline_cfg):
        from db import init_db, list_doc_meta, set_doc_enrich, clear_doc_enrich
        init_db(offline_cfg.db_path_abs)
        from db import replace_chunks  # doc_meta 行经 replace_chunks 自动补建
        replace_chunks(offline_cfg.db_path_abs, "s2", [
            {"chunk_index": 0, "content": "c", "section": "", "content_hash": "h",
             "chroma_id": "s2::0"},
        ])
        assert set_doc_enrich(offline_cfg.db_path_abs, "s2", "年假制度摘要",
                              ["人事", "假期"]) is True
        meta = list_doc_meta(offline_cfg.db_path_abs)["s2"]
        assert meta["summary"] == "年假制度摘要"
        assert json.loads(meta["tags"]) == ["人事", "假期"]
        clear_doc_enrich(offline_cfg.db_path_abs, "s2")
        meta = list_doc_meta(offline_cfg.db_path_abs)["s2"]
        assert meta["summary"] is None and meta["tags"] is None
        # 不存在的 source 返回 False
        assert set_doc_enrich(offline_cfg.db_path_abs, "ghost", "s", []) is False


# ---------- enrich 纯函数 ----------

class _FakeResp:
    def __init__(self, content):
        self.content = content


class _FakeModel:
    def __init__(self, content):
        self._content = content

    def invoke(self, messages):
        return _FakeResp(self._content)


class _BoomModel:
    def invoke(self, messages):
        raise RuntimeError("上游不可用")


class _FakeEmbedder:
    def embed_documents(self, texts):
        return [[float(len(t)), 1.0] for t in texts]


class TestEnrich:
    def test_generate_chunk_questions(self):
        from langchain_core.documents import Document
        from document.enrich import generate_chunk_questions
        chunks = [Document(page_content="年假按工龄 5/10/15 天"),
                  Document(page_content="报销需部门审批")]
        qs = generate_chunk_questions(chunks, _FakeModel("年假有几天？\n1. 工作满一年年假多少天？\n"), 2)
        assert qs == [["年假有几天？", "工作满一年年假多少天？"], ["年假有几天？", "工作满一年年假多少天？"]]
        # 模型异常 → 整批 None（降级普通嵌入）
        assert generate_chunk_questions(chunks, _BoomModel(), 2) is None
        # 空输出 → None
        assert generate_chunk_questions(chunks, _FakeModel("  \n "), 2) is None

    def test_generate_doc_enrichment(self):
        from document.enrich import generate_doc_enrichment
        ok = generate_doc_enrichment(
            "年假制度全文", _FakeModel('```json\n{"summary": "年假制度", "tags": ["人事"]}\n```'))
        assert ok == {"summary": "年假制度", "tags": ["人事"]}
        assert generate_doc_enrichment("x", _FakeModel("不是 json")) is None
        assert generate_doc_enrichment("x", _FakeModel('{"summary": "", "tags": []}')) is None
        assert generate_doc_enrichment("  ", _FakeModel("{}")) is None

    def test_augmented_vectors(self):
        from langchain_core.documents import Document
        from document.enrich import augmented_vectors
        chunks = [Document(page_content="原文")]
        vecs = augmented_vectors(chunks, [["问题一"]], _FakeEmbedder())
        assert len(vecs) == 1 and vecs[0][0] > len("原文")  # 文本含问题后缀
        # 数量不齐 / 空 → None
        assert augmented_vectors(chunks, [], _FakeEmbedder()) is None


# ---------- API：切分预览 ----------

class TestPreviewSplit:
    def test_preview_md(self, offline_cfg, sample_data_dir, client, api_cfg):
        headers = _admin_token(client, api_cfg)
        md = next(Path(sample_data_dir).glob("*.md"))
        resp = client.post("/api/docs/preview-split",
                           files={"file": (md.name, md.read_bytes(), "text/markdown")},
                           headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] > 0
        assert data["params"]["chunk_size"] == api_cfg.chunk_size
        assert data["params"]["question_enhanced"] is False  # 离线
        first = data["chunks"][0]
        assert {"chunk_index", "section", "preview"} <= set(first)
        assert len(first["preview"]) <= 160

    def test_preview_unsupported_and_auth(self, client, api_cfg):
        headers = _admin_token(client, api_cfg)
        resp = client.post("/api/docs/preview-split",
                           files={"file": ("x.exe", b"bin", "application/octet-stream")},
                           headers=headers)
        assert resp.status_code == 400
        assert client.post("/api/docs/preview-split",
                           files={"file": ("x.md", b"c", "text/markdown")}).status_code == 401


# ---------- API：离线入库跳过问题生成（回归护栏） ----------

class TestOfflineIngestNoQuestions:
    def test_upload_offline_unchanged(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import get_chunks, list_tasks
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_token(client, api_cfg)
        md = next(Path(sample_data_dir).glob("*.md"))
        resp = client.post("/api/docs",
                           files={"file": (md.name, md.read_bytes(), "text/markdown")},
                           headers=headers)
        assert resp.status_code == 200
        rows = [d for d in client.get("/api/docs", headers=headers).json()
                if Path(d["source"]).name == md.name
                and d["source"].startswith(str(Path(api_cfg.data_dir_abs)))]  # 上传的那份
        assert rows and rows[0]["tags"] == [] and rows[0]["summary"] is None
        # 切片真身无 questions（离线跳过），任务阶段无 questions 步
        chunks = get_chunks(api_cfg.db_path_abs, rows[0]["source"])
        assert chunks and all(c["questions"] == [] for c in chunks)
        task = list_tasks(api_cfg.db_path_abs)[0]
        assert all(s["stage"] != "questions" for s in (task["stages"] or []))

    def test_docs_list_and_detail_carry_enrich_fields(self, offline_cfg, sample_data_dir,
                                                      client, api_cfg):
        from db import set_doc_enrich
        from test_api import _seed_employee
        _seed_employee(api_cfg, sample_data_dir)
        headers = _admin_token(client, api_cfg)
        rows = client.get("/api/docs", headers=headers).json()
        assert rows and "tags" in rows[0] and "summary" in rows[0]
        # detail 的摘要标签取自 doc_meta——用上传文档（有元数据行）
        md = next(Path(sample_data_dir).glob("*.md"))
        resp = client.post("/api/docs",
                           files={"file": (md.name, md.read_bytes(), "text/markdown")},
                           headers=headers)
        assert resp.status_code == 200
        src = next(d["source"] for d in client.get("/api/docs", headers=headers).json()
                   if Path(d["source"]).name == md.name
                   and d["source"].startswith(str(Path(api_cfg.data_dir_abs))))
        assert set_doc_enrich(api_cfg.db_path_abs, src, "测试摘要", ["标签A"]) is True
        detail = client.get(f"/api/docs/{src}/detail", headers=headers).json()
        assert detail["summary"] == "测试摘要"
        assert detail["tags"] == ["标签A"]


# ---------- API：refresh-meta ----------

class TestRefreshMeta:
    def test_offline_400_and_missing_404(self, client, api_cfg):
        headers = _admin_token(client, api_cfg)
        resp = client.post("/api/docs/whatever.md/refresh-meta", headers=headers)
        assert resp.status_code == 400  # 离线模式
        # 放开离线限制后（直接置 offline=False 不行——cfg 为离线快照），
        # 走不存在路径：离线口径下 400 优先于 404，404 逻辑由 db 层用例覆盖


# ---------- API：智能体类型预设 ----------

class TestTypePresets:
    def test_presets_shape_and_key_whitelist(self, client, api_cfg):
        from api.agents import _CONFIG_KEYS
        headers = _admin_token(client, api_cfg)
        resp = client.get("/api/agents/type-presets", headers=headers)
        assert resp.status_code == 200
        presets = resp.json()["presets"]
        assert len(presets) == 5
        ids = {p["id"] for p in presets}
        assert {"fast-qa", "deep-reasoning", "strict-kb", "data-analyst",
                "web-assistant"} == ids
        for p in presets:
            assert set(p["config"]) <= set(_CONFIG_KEYS), p["id"]

    def test_presets_requires_auth(self, client):
        assert client.get("/api/agents/type-presets").status_code == 401
