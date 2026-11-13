"""v1.41.0 统一发布授权回归：所有入库入口都必须让员工侧立刻可检索。

覆盖四个入口：
- `POST /api/docs`（前端「文档管理」「知识库总览」上传都走这里）
- `POST /api/spaces/{key}/docs`（发布区 / 草稿区上传）
- CLI `build`（含 --add / --rebuild）
- 显式 `published=false`（管理员暂不公开）

口径：`doc_visibility` 是唯一事实来源；默认入库即发布，未发布 = 无授权行。
"""

import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def api_cfg(offline_cfg, monkeypatch):
    """与 test_api.py 同口径：api 子模块的 get_cfg → 离线 + 临时路径。"""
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


@pytest.fixture()
def vis_cfg(api_cfg, tmp_path):
    """在离线夹具上追加独立的 data/ 目录，避免测试写进仓库真实 data/。"""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    api_cfg.data_dir = str(data_dir)
    return api_cfg


def _headers(client, username, password="pw123456"):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _seed_users(cfg, client):
    from auth import register
    from db import init_db

    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, "vis_admin", "pw123456", role="admin")
    register(cfg.db_path_abs, "vis_emp", "pw123456")
    return _headers(client, "vis_admin"), _headers(client, "vis_emp")


def _employee_sources(client, emp):
    resp = client.get("/api/docs", headers=emp)
    assert resp.status_code == 200
    return {r["source"] for r in resp.json()}


def test_docs_upload_publishes_by_default(client, vis_cfg):
    """入口 1：POST /api/docs 默认发布，员工侧立刻可见。"""
    adm, emp = _seed_users(vis_cfg, client)
    resp = client.post("/api/docs", headers=adm,
                       files={"file": ("新人手册.md", "新人入职手册：工位在 3 楼。".encode(), "text/markdown")})
    assert resp.status_code == 200, resp.text
    assert resp.json()["visible"] is True
    assert "新人手册.md" in _employee_sources(client, emp)


def test_docs_upload_can_stay_draft(client, vis_cfg):
    """入口 1 显式草稿：published=false 不写授权，员工不可见、管理员可见。"""
    adm, emp = _seed_users(vis_cfg, client)
    resp = client.post("/api/docs", headers=adm,
                       data={"published": "false"},
                       files={"file": ("草稿.md", "内部草稿：尚未定稿。".encode(), "text/markdown")})
    assert resp.status_code == 200, resp.text
    assert resp.json()["visible"] is False
    assert "草稿.md" not in _employee_sources(client, emp)
    assert "草稿.md" in {r["source"] for r in client.get("/api/docs", headers=adm).json()}


def test_space_upload_respects_space(client, vis_cfg):
    """入口 2：企业共享库上传 → 发布；草稿区上传 → 未发布。"""
    adm, emp = _seed_users(vis_cfg, client)
    r1 = client.post("/api/spaces/shared/docs", headers=adm,
                     files={"file": ("共享文档.md", "共享内容。".encode(), "text/markdown")})
    assert r1.status_code == 200, r1.text
    assert r1.json()["visible"] is True
    assert "共享文档.md" in _employee_sources(client, emp)

    r2 = client.post("/api/spaces/private/docs", headers=adm,
                     files={"file": ("草稿文档.md", "草稿内容。".encode(), "text/markdown")})
    assert r2.status_code == 200, r2.text
    assert r2.json()["visible"] is False
    assert "草稿文档.md" not in _employee_sources(client, emp)


def test_cli_build_publishes_by_default(vis_cfg, tmp_path):
    """入口 3：CLI build 默认发布（--draft 时本次不发布）。"""
    from main import cmd_build
    from api.docs import _list_sources_all

    src = Path(vis_cfg.data_dir_abs)
    (src / "cli文档.md").write_text("# CLI 文档\n\n正文内容。\n", encoding="utf-8")
    args = SimpleNamespace(add=False, rebuild=False, remove=None,
                           list_sources=False, draft=False)
    admin = {"id": 1, "username": "cli_user", "role": "admin"}
    cmd_build(vis_cfg, args, admin)

    rows = {r["source"] for r in _list_sources_all(vis_cfg)}
    assert "cli文档.md" in rows
    from document.visibility import is_published
    assert is_published(vis_cfg.db_path_abs, "cli文档.md") is True

    # 再来一次全量重建 + 策略清单排除：仍然不发布
    import json
    (src / "个人笔记.md").write_text("# 个人笔记\n\n私人内容。\n", encoding="utf-8")
    (src / "visibility-policy.json").write_text(
        json.dumps({"unpublished": ["个人笔记.md"]}, ensure_ascii=False), encoding="utf-8")
    cmd_build(vis_cfg, SimpleNamespace(add=False, rebuild=True, remove=None,
                                       list_sources=False, draft=False), admin)
    assert is_published(vis_cfg.db_path_abs, "cli文档.md") is True
    assert is_published(vis_cfg.db_path_abs, "个人笔记.md") is False


def test_policy_matching(tmp_path):
    """策略清单：精确 source / 目录前缀命中即不发布，其余默认发布。"""
    import json
    from document.visibility import should_publish

    (tmp_path / "visibility-policy.json").write_text(json.dumps({
        "unpublished": ["a/b.md", "私人/"]
    }, ensure_ascii=False), encoding="utf-8")
    assert should_publish("a/b.md", tmp_path) is False
    assert should_publish("私人/c.md", tmp_path) is False
    assert should_publish("a/c.md", tmp_path) is True
    assert should_publish("a/b.md.bak", tmp_path) is True


# ---------- v1.42.1：删除文档必须同步撤销授权（防 doc_visibility 孤儿行）----------


def test_docs_delete_revokes_visibility(client, vis_cfg):
    """发布一篇 → API 删除 → 授权行同时消失（员工侧也不再可见）。"""
    from db import get_visibility

    adm, emp = _seed_users(vis_cfg, client)
    source = "待删文档.md"
    up = client.post("/api/docs", headers=adm,
                     files={"file": (source, "临时内容：删除回归。".encode(), "text/markdown")})
    assert up.status_code == 200, up.text
    assert up.json()["visible"] is True
    assert source in get_visibility(vis_cfg.db_path_abs, "employee")
    assert source in _employee_sources(client, emp)

    gone = client.delete(f"/api/docs/{source}", headers=adm)
    assert gone.status_code == 200, gone.text
    assert source not in get_visibility(vis_cfg.db_path_abs, "employee"), \
        "删除后不得残留 doc_visibility 授权行"
    assert source not in _employee_sources(client, emp)


def test_cli_build_remove_revokes_visibility(vis_cfg):
    """CLI `build --remove`：删向量前先撤授权，不留孤儿行。"""
    from api.docs import _list_sources_all
    from document.visibility import is_published
    from main import cmd_build

    source = "cli待删.md"
    (Path(vis_cfg.data_dir_abs) / source).write_text("# 待删\n\n正文。\n", encoding="utf-8")
    admin = {"id": 1, "username": "cli_user", "role": "admin"}
    cmd_build(vis_cfg, SimpleNamespace(add=False, rebuild=False, remove=None,
                                       list_sources=False, draft=False), admin)
    assert is_published(vis_cfg.db_path_abs, source) is True

    cmd_build(vis_cfg, SimpleNamespace(add=False, rebuild=False, remove=source,
                                       list_sources=False, draft=False), admin)
    assert source not in {r["source"] for r in _list_sources_all(vis_cfg)}
    assert is_published(vis_cfg.db_path_abs, source) is False, \
        "CLI 删除后不得残留 doc_visibility 授权行"


def test_cli_rebuild_revokes_removed_source(vis_cfg):
    """CLI `build --rebuild`：磁盘上已删除的文档，授权随重建一并撤销。"""
    from document.visibility import is_published
    from main import cmd_build

    data_dir = Path(vis_cfg.data_dir_abs)
    keep, gone = "保留文档.md", "已删文档.md"
    (data_dir / keep).write_text("# 保留\n\n正文。\n", encoding="utf-8")
    (data_dir / gone).write_text("# 已删\n\n正文。\n", encoding="utf-8")
    admin = {"id": 1, "username": "cli_user", "role": "admin"}
    cmd_build(vis_cfg, SimpleNamespace(add=False, rebuild=True, remove=None,
                                       list_sources=False, draft=False), admin)
    assert is_published(vis_cfg.db_path_abs, keep) is True
    assert is_published(vis_cfg.db_path_abs, gone) is True

    (data_dir / gone).unlink()
    cmd_build(vis_cfg, SimpleNamespace(add=False, rebuild=True, remove=None,
                                       list_sources=False, draft=False), admin)
    assert is_published(vis_cfg.db_path_abs, gone) is False, \
        "重建后被移除文档的授权行也应消失"
    assert is_published(vis_cfg.db_path_abs, keep) is True
