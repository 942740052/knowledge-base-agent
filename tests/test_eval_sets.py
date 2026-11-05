"""v1.22.0 FR-039 评测集管理界面化测试（全离线）。

覆盖（LLD §6.12）：
- db：建表 + 默认评测集播种幂等 + CRUD
- API：列表/详情/新建/编辑/删除/导入/导出/触发评测
- 鉴权：未登录 401 / 员工 403
- 校验：空名、重名、超长、正向题缺 expected_section、拒答题带 expected_section → 400
- 导入导出与 data/eval_dataset.json 互通，CLI load_dataset 可直接读取导出文件
- 导入超大文件被 eval_import_max_bytes 拦截
- 触发评测：离线夹具跑默认 10 题，total=10 / details 长度 10
"""

import importlib
import json
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DATA = Path(SRC).parent / "data"
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.eval_sets"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _headers(client, cfg, name="eval_admin", role="admin"):
    from auth import register
    from db import init_db
    init_db(cfg.db_path_abs)
    try:
        register(cfg.db_path_abs, name, "pw123456", role=role)
    except ValueError:
        pass
    resp = client.post("/api/auth/login",
                       json={"username": name, "password": "pw123456"})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _one_item(**kw):
    item = {"question": "加班餐补标准是多少？", "expected_section": "福利制度",
            "expect_refusal": False}
    item.update(kw)
    return item


# ---------- db 层 ----------

class TestDbEvalSet:

    def test_seed_default_idempotent(self, offline_cfg):
        from db import get_eval_set, init_db, list_eval_sets
        init_db(offline_cfg.db_path_abs)
        init_db(offline_cfg.db_path_abs)
        rows = list_eval_sets(offline_cfg.db_path_abs)
        assert len(rows) == 1
        assert rows[0]["name"] == "默认评测集（可编辑）"
        assert rows[0]["item_count"] == 10
        detail = get_eval_set(offline_cfg.db_path_abs, rows[0]["id"])
        assert len(detail["items"]) == 10

    def test_crud(self, offline_cfg):
        from db import (
            create_eval_set, delete_eval_set, get_eval_set, init_db,
            list_eval_sets, update_eval_set,
        )
        init_db(offline_cfg.db_path_abs)
        row = create_eval_set(offline_cfg.db_path_abs, "回归集", "desc", [_one_item()])
        assert row["id"] and row["item_count"] == 1
        got = get_eval_set(offline_cfg.db_path_abs, row["id"])
        assert got["items"][0]["question"] == "加班餐补标准是多少？"
        updated = update_eval_set(
            offline_cfg.db_path_abs, row["id"], name="回归集2",
            items=[_one_item(question="年假多少天？")],
        )
        assert updated["name"] == "回归集2"
        assert updated["items"][0]["question"] == "年假多少天？"
        assert delete_eval_set(offline_cfg.db_path_abs, row["id"]) is True
        assert get_eval_set(offline_cfg.db_path_abs, row["id"]) is None
        assert all(r["id"] != row["id"] for r in list_eval_sets(offline_cfg.db_path_abs))


# ---------- API：鉴权 / CRUD ----------

class TestEvalSetApiAuth:

    def test_requires_auth(self, client, api_cfg):
        assert client.get("/api/eval-sets").status_code == 401

    def test_employee_forbidden(self, client, api_cfg):
        headers = _headers(client, api_cfg, "emp_eval", role="employee")
        assert client.get("/api/eval-sets", headers=headers).status_code == 403

    def test_not_found(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        assert client.get("/api/eval-sets/999999", headers=headers).status_code == 404
        assert client.patch("/api/eval-sets/999999", json={"name": "x"},
                            headers=headers).status_code == 404
        assert client.delete("/api/eval-sets/999999", headers=headers).status_code == 404
        assert client.post("/api/eval-sets/999999/run", json={},
                           headers=headers).status_code == 404
        assert client.get("/api/eval-sets/999999/export",
                          headers=headers).status_code == 404


class TestEvalSetApiCrud:

    def test_crud_flow(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        created = client.post(
            "/api/eval-sets",
            json={"name": "接口回归集", "description": "用例", "items": [_one_item()]},
            headers=headers,
        )
        assert created.status_code == 200, created.text
        sid = created.json()["id"]

        listed = client.get("/api/eval-sets", headers=headers).json()["items"]
        assert any(r["id"] == sid and r["item_count"] == 1 for r in listed)

        detail = client.get(f"/api/eval-sets/{sid}", headers=headers).json()
        assert detail["items"][0]["expected_section"] == "福利制度"

        patched = client.patch(
            f"/api/eval-sets/{sid}",
            json={"name": "接口回归集-改", "items": [_one_item(question="年假多少天？")]},
            headers=headers,
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["name"] == "接口回归集-改"
        assert patched.json()["items"][0]["question"] == "年假多少天？"

        assert client.delete(f"/api/eval-sets/{sid}", headers=headers).status_code == 200
        assert client.get(f"/api/eval-sets/{sid}", headers=headers).status_code == 404

    @pytest.mark.parametrize("payload", [
        {"name": "", "items": [_one_item()]},
        {"name": "x" * 65, "items": [_one_item()]},
        {"name": "缺节标题", "items": [_one_item(expected_section="")]},
        {"name": "拒答带节标题", "items": [_one_item(expect_refusal=True)]},
        {"name": "空问题", "items": [_one_item(question="")]},
        {"name": "超长问题", "items": [_one_item(question="问" * 501)]},
        {"name": "超长描述", "description": "描" * 201, "items": [_one_item()]},
    ])
    def test_invalid_payload_400(self, client, api_cfg, payload):
        headers = _headers(client, api_cfg)
        resp = client.post("/api/eval-sets", json=payload, headers=headers)
        assert resp.status_code == 400, resp.text

    def test_duplicate_name_400(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        body = {"name": "重名集", "items": [_one_item()]}
        assert client.post("/api/eval-sets", json=body, headers=headers).status_code == 200
        assert client.post("/api/eval-sets", json=body, headers=headers).status_code == 400

    def test_patch_to_existing_name_400(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        a = client.post("/api/eval-sets", json={"name": "集A", "items": [_one_item()]},
                        headers=headers).json()
        client.post("/api/eval-sets", json={"name": "集B", "items": [_one_item()]},
                    headers=headers)
        resp = client.patch(f"/api/eval-sets/{a['id']}", json={"name": "集B"},
                            headers=headers)
        assert resp.status_code == 400


# ---------- API：导入 / 导出 ----------

class TestEvalSetImportExport:

    def test_import_dataset_and_export_compatible(self, client, api_cfg, tmp_path):
        headers = _headers(client, api_cfg)
        raw = (DATA / "eval_dataset.json").read_bytes()
        resp = client.post(
            "/api/eval-sets/import",
            files={"file": ("eval_dataset.json", raw, "application/json")},
            data={"name": "导入回归集", "description": "来自默认文件"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["item_count"] == 10
        sid = body["id"]

        exported = client.get(f"/api/eval-sets/{sid}/export", headers=headers)
        assert exported.status_code == 200
        rows = json.loads(exported.content.decode("utf-8"))
        assert len(rows) == 10
        assert set(rows[0]) == {"question", "expected_section", "expect_refusal"}

        # 导出文件可被 CLI 既有 loader 直接读取（格式零回归）
        out = tmp_path / "exported.json"
        out.write_bytes(exported.content)
        from eval.dataset import load_dataset
        assert len(load_dataset(str(out))) == 10

    def test_import_too_large_rejected(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        api_cfg.eval_import_max_bytes = 16
        raw = json.dumps([_one_item()], ensure_ascii=False).encode("utf-8")
        assert len(raw) > 16
        resp = client.post(
            "/api/eval-sets/import",
            files={"file": ("big.json", raw, "application/json")},
            data={"name": "超大导入"},
            headers=headers,
        )
        assert resp.status_code == 400
        assert "上限" in resp.json()["detail"]

    def test_import_bad_json_400(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        resp = client.post(
            "/api/eval-sets/import",
            files={"file": ("bad.json", b"{not json", "application/json")},
            data={"name": "坏文件"},
            headers=headers,
        )
        assert resp.status_code == 400


# ---------- API：触发评测 ----------

class TestEvalSetRun:

    def test_run_default_set_offline(self, client, api_cfg, sample_data_dir):
        """离线夹具：默认 10 题跑通，total=10 / details 长度 10。"""
        from config import get_embedder
        from db import init_db, list_eval_sets
        from document.indexer import build_index
        from document.loader import load_document
        from document.splitter import build_splitter, split_documents

        headers = _headers(client, api_cfg)
        init_db(api_cfg.db_path_abs)
        docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
        chunks = split_documents(
            docs, build_splitter(api_cfg.chunk_size, api_cfg.chunk_overlap)
        )
        build_index(chunks, get_embedder(api_cfg), api_cfg.collection_name,
                    api_cfg.persist_dir)

        sid = next(r["id"] for r in list_eval_sets(api_cfg.db_path_abs)
                   if r["name"] == "默认评测集（可编辑）")
        resp = client.post(f"/api/eval-sets/{sid}/run", json={}, headers=headers)
        assert resp.status_code == 200, resp.text
        result = resp.json()
        assert result["total"] == 10
        assert len(result["details"]) == 10
        assert {"question", "expect_refusal", "expected_section", "metric",
                "max_score", "refused", "passed"} <= set(result["details"][0])
        assert 0.0 <= result["hit_rate"] <= 1.0
        assert 0.0 <= result["refusal_accuracy"] <= 1.0

    def test_run_unknown_kb_404(self, client, api_cfg):
        headers = _headers(client, api_cfg)
        from db import init_db, list_eval_sets
        init_db(api_cfg.db_path_abs)
        sid = list_eval_sets(api_cfg.db_path_abs)[0]["id"]
        resp = client.post(f"/api/eval-sets/{sid}/run",
                           json={"kb_id": 9999}, headers=headers)
        assert resp.status_code == 404
