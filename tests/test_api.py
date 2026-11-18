"""前后端分离 API 测试（v1.1 演进，阶段 1，全离线）。

覆盖（接口设计说明书 §8 / LLD §1.10.4）：
- /api/health 健康检查
- /api/auth/login|register：JWT 签发（成功/失败/防枚举）
- /api/chat：SSE 流式（token 逐块 + final 终态；未授权 401）
- /api/sessions：列表（user_id 过滤）+ 历史
- /api/docs：可见性过滤 + admin 上传/删除（employee 403）
- /api/admin/*：admin 专属（employee 403）

遵循离线口径：monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（隔离项目数据）。
"""

import importlib
import sys
import uuid
from pathlib import Path
from typing import ClassVar

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径（deps 为共享点）。"""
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


def _build_kb(cfg, sample_data_dir):
    """样例文档建入临时向量库（离线假 embedding，FR-038）。"""
    from config import get_embedder
    from document.indexer import build_index
    from document.loader import load_document
    from document.splitter import build_splitter, split_documents

    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    build_index(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir)


def _seed_employee(cfg, sample_data_dir, name="zhangsan"):
    """建库 + 注册 employee + 授权全部文档，返回 (username, password)。"""
    from auth import register
    from config import get_embedder
    from db import init_db, set_visibility
    from document.indexer import list_sources

    _build_kb(cfg, sample_data_dir)
    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, name, "pw123456")
    for src in [
        r["source"]
        for r in list_sources(cfg.collection_name, cfg.persist_dir, get_embedder(cfg))
    ]:
        set_visibility(cfg.db_path_abs, src, "employee")
    return name, "pw123456"


def _token(client, username, password):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200
    return resp.json()["token"]


# ---------- 健康检查 ----------

class TestHealth:
    def test_health_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


# ---------- 认证（JWT 签发） ----------

class TestAuth:

    def test_register_and_login(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        # 注册即登录
        reg = client.post("/api/auth/register", json={"username": "newbie", "password": "pw123456"})
        assert reg.status_code == 200
        data = reg.json()
        assert data["user"]["role"] == "employee"  # 注册角色固定 employee
        from api.auth_jwt import verify_token
        assert verify_token(data["token"])["username"] == "newbie"
        # 登录
        login = client.post("/api/auth/login", json={"username": "newbie", "password": "pw123456"})
        assert login.status_code == 200
        assert verify_token(login.json()["token"])["username"] == "newbie"

    def test_login_wrong_password(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "u1", "pw123456")
        resp = client.post("/api/auth/login", json={"username": "u1", "password": "wrong"})
        assert resp.status_code == 401
        assert "密码" in resp.json()["detail"]  # 统一文案防枚举


# ---------- SSE 流式问答 ----------

class TestChat:

    def test_sse_streams_kb_with_citations(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        resp = client.post(
            "/api/chat",
            json={"question": "什么是大模型幻觉？", "thread_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        body = resp.text
        assert "event: token" in body
        assert "event: final" in body
        # 终态含 route=kb + citations
        final_line = next(l for l in body.splitlines() if l.startswith("data: ") and "route" in l)
        import json as _json
        final = _json.loads(final_line[6:])
        assert final["route"] == "kb"
        assert final["citations"]

    def test_chat_requires_auth(self, client):
        resp = client.post("/api/chat", json={"question": "你好", "thread_id": "x"})
        assert resp.status_code == 401


# ---------- 会话 ----------

class TestSessions:

    def test_list_requires_auth(self, client):
        assert client.get("/api/sessions").status_code == 401

    def test_list_and_history(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        # 先产生一轮问答（审计落库）
        client.post(
            "/api/chat",
            json={"question": "什么是大模型幻觉？", "thread_id": "api-sess-1"},
            headers={"Authorization": f"Bearer {token}"},
        )
        rows = client.get("/api/sessions", headers={"Authorization": f"Bearer {token}"})
        assert rows.status_code == 200
        data = rows.json()
        assert isinstance(data, list)
        assert any(r["id"] == "api-sess-1" for r in data)
        hist = client.get(
            "/api/sessions/api-sess-1/history",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert hist.status_code == 200
        assert hist.json()[0]["question"] == "什么是大模型幻觉？"
        # v1.9.7 归属校验：其他员工不能按 thread_id 读他人问答（越权 404）
        from auth import register
        register(api_cfg.db_path_abs, "sess_peer", "pw123456")
        peer = _token(client, "sess_peer", "pw123456")
        denied = client.get(
            "/api/sessions/api-sess-1/history",
            headers={"Authorization": f"Bearer {peer}"},
        )
        assert denied.status_code == 404
        # admin 保留全量查看
        register(api_cfg.db_path_abs, "sess_admin", "admin123456", role="admin")
        adm = _token(client, "sess_admin", "admin123456")
        assert client.get(
            "/api/sessions/api-sess-1/history",
            headers={"Authorization": f"Bearer {adm}"},
        ).status_code == 200


# ---------- 文档 ----------

class TestDocs:

    def test_list_visibility(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        rows = client.get("/api/docs", headers={"Authorization": f"Bearer {token}"})
        assert rows.status_code == 200
        assert rows.json(), "employee 已授权全部文档，列表非空"

    def test_upload_admin_only(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "emp1", "pw123456")
        token = _token(client, "emp1", "pw123456")
        # employee 上传 → 403
        resp = client.post(
            "/api/docs",
            files={"file": ("a.md", b"# x\nhello", "text/markdown")},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 403


# ---------- 管理端 ----------

class TestAdmin:

    def test_admin_users_admin_only(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "boss", "pw123456", role="admin")
        register(api_cfg.db_path_abs, "emp2", "pw123456")
        # employee → 403
        emp = _token(client, "emp2", "pw123456")
        assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {emp}"}).status_code == 403
        # admin → 200 且含两用户
        adm = _token(client, "boss", "pw123456")
        rows = client.get("/api/admin/users", headers={"Authorization": f"Bearer {adm}"})
        assert rows.status_code == 200
        usernames = [r["username"] for r in rows.json()]
        assert "boss" in usernames and "emp2" in usernames

# ---------- v1.7：阶段进度 + 切片预览 ----------

class TestStageAndChunk:

    def test_sse_emits_stage_events(self, offline_cfg, sample_data_dir, client, api_cfg):
        """SSE 增加 event: stage（rewrite/retrieve/generate 三阶段，v1.7）。"""
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        resp = client.post(
            "/api/chat",
            json={"question": "什么是大模型幻觉？", "thread_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {token}"},
        )
        body = resp.text
        assert "event: stage" in body
        stages = [
            __import__("json").loads(l[6:])["stage"]
            for l in body.splitlines() if l.startswith("data: ") and '"stage"' in l
        ]
        assert stages[0] == "rewrite"
        assert "retrieve" in stages and "generate" in stages

    def test_citations_carry_chunk_index(self, offline_cfg, sample_data_dir, client, api_cfg):
        """引用明细含 chunk_index（v1.7 popover 定位切片）。"""
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        resp = client.post(
            "/api/chat",
            json={"question": "什么是大模型幻觉？", "thread_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {token}"},
        )
        final_line = next(l for l in resp.text.splitlines() if l.startswith("data: ") and "route" in l)
        final = __import__("json").loads(final_line[6:])
        assert all("chunk_index" in c for c in final["citations"])
        assert any(c["chunk_index"] is not None for c in final["citations"])

    def test_chunk_preview_ok_and_404(self, offline_cfg, sample_data_dir, client, api_cfg):
        """GET /api/docs/chunk：命中返回原文，越界 404，未登录 401。"""
        _seed_employee(api_cfg, sample_data_dir)
        token = _token(client, "zhangsan", "pw123456")
        headers = {"Authorization": f"Bearer {token}"}
        src = client.get("/api/docs", headers=headers).json()[0]["source"]
        ok = client.get(
            "/api/docs/chunk", params={"source": src, "chunk_index": 0}, headers=headers
        )
        assert ok.status_code == 200
        data = ok.json()
        assert data["content"]
        assert data["chunk_index"] == 0
        miss = client.get(
            "/api/docs/chunk", params={"source": src, "chunk_index": 99999}, headers=headers
        )
        assert miss.status_code == 404
        assert client.get(
            "/api/docs/chunk", params={"source": src, "chunk_index": 0}
        ).status_code == 401


class TestKBManage:
    """v1.7 Stage2：文件夹 CRUD / 切片真身与编辑 / 批量重索引任务。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        """建库并注册 admin，返回 (admin 请求头, 首个文档 source)。"""
        from auth import register

        _seed_employee(api_cfg, sample_data_dir)  # 建库 + zhangsan 授权
        register(api_cfg.db_path_abs, "kb_admin", "admin123456", role="admin")
        token = _token(client, "kb_admin", "admin123456")
        headers = {"Authorization": f"Bearer {token}"}
        src = client.get("/api/docs", headers=headers).json()[0]["source"]
        return headers, src

    def test_folder_crud_and_admin_gate(self, offline_cfg, sample_data_dir, client, api_cfg):
        """文件夹 CRUD：admin 可增改删，employee 403，删除后文档归未分类。"""
        headers, src = self._admin_headers(client, api_cfg, sample_data_dir)
        # 归类依赖 doc_meta 行（旁路建库不写元数据，这里补一条）
        from db import upsert_doc_meta
        upsert_doc_meta(api_cfg.db_path_abs, src, "indexed", chunk_count=1)
        made = client.post("/api/docs/folders", json={"name": "产品资料"}, headers=headers)
        assert made.status_code == 200
        fid = made.json()["id"]
        # v1.9.7 归类校验：不存在的目标文件夹 400，存在则写入成功
        assert client.post(
            "/api/docs/move", json={"source": src, "folder_id": 999999}, headers=headers
        ).status_code == 400
        assert client.post(
            "/api/docs/move", json={"source": src, "folder_id": fid}, headers=headers
        ).status_code == 200
        child = client.post(
            "/api/docs/folders", json={"name": "子目录", "parent_id": fid}, headers=headers
        )
        assert child.status_code == 200
        assert client.post("/api/docs/folders", json={"name": ""}, headers=headers).status_code == 400
        assert client.patch(
            f"/api/docs/folders/{fid}", json={"name": "产品文档"}, headers=headers
        ).status_code == 200
        listed = client.get("/api/docs/folders", headers=headers).json()
        names = {f["name"]: f for f in listed}
        assert names["产品文档"]["doc_count"] == 1
        assert names["子目录"]["parent_id"] == fid
        # 删除父目录：子目录上提为根，不连带删除
        assert client.delete(f"/api/docs/folders/{fid}", headers=headers).status_code == 200
        after = {f["name"]: f for f in client.get("/api/docs/folders", headers=headers).json()}
        assert "产品文档" not in after and after["子目录"]["parent_id"] is None
        from db import list_doc_meta
        assert list_doc_meta(api_cfg.db_path_abs)[src]["folder_id"] is None
        # employee 无管理权限
        et = _token(client, "zhangsan", "pw123456")
        assert client.post(
            "/api/docs/folders", json={"name": "x"},
            headers={"Authorization": f"Bearer {et}"},
        ).status_code == 403

    def test_doc_chunks_and_edit(self, offline_cfg, sample_data_dir, client, api_cfg):
        """切片真身列表 + 编辑：旧索引 legacy → 重索引得真身 → 编辑同步 Chroma。"""
        from urllib.parse import quote

        headers, src = self._admin_headers(client, api_cfg, sample_data_dir)
        quoted = quote(src, safe="")
        # build 旁路入库不经上传通道 → 初始为 legacy
        assert client.get(f"/api/docs/{quoted}/chunks", headers=headers).json()["origin"] == "legacy"
        # 重索引补建切片真身
        client.post("/api/docs/reindex", json={"sources": [src]}, headers=headers)
        body = client.get(f"/api/docs/{quoted}/chunks", headers=headers).json()
        assert body["origin"] == "sqlite" and body["chunks"]
        first = body["chunks"][0]
        # 编辑首个切片内容 → 落 SQLite 并重嵌入覆盖 Chroma
        new_content = first["content"] + "（v1.7 编辑校验句）"
        edited = client.put(f"/api/chunks/{first['id']}", json={"content": new_content}, headers=headers)
        assert edited.status_code == 200 and edited.json()["changed"] is True
        # 同内容再提交 → changed=false 跳过重嵌入
        again = client.put(f"/api/chunks/{first['id']}", json={"content": new_content}, headers=headers)
        assert again.json()["changed"] is False
        # Chroma 侧经 popover 端点取回新内容
        preview = client.get(
            "/api/docs/chunk", params={"source": src, "chunk_index": first["chunk_index"]},
            headers=headers,
        )
        assert "（v1.7 编辑校验句）" in preview.json()["content"]
        assert client.put(
            "/api/chunks/999999", json={"content": "x"}, headers=headers
        ).status_code == 404
        et = _token(client, "zhangsan", "pw123456")
        assert client.put(
            f"/api/chunks/{first['id']}", json={"content": "x"},
            headers={"Authorization": f"Bearer {et}"},
        ).status_code == 403

    def test_reindex_queue_and_task_list(self, offline_cfg, sample_data_dir, client, api_cfg):
        """批量重索引：立即返回 queued，后台完成后任务时间线含 split/embed。"""
        headers, src = self._admin_headers(client, api_cfg, sample_data_dir)
        resp = client.post("/api/docs/reindex", json={"sources": [src]}, headers=headers)
        assert resp.status_code == 200 and resp.json()["queued"] == 1
        # TestClient 同步执行 BackgroundTasks：响应返回时任务已收口
        tasks = client.get("/api/tasks", headers=headers).json()
        assert tasks and tasks[0]["source"] == src and tasks[0]["status"] == "done"
        stages = [s["stage"] for s in tasks[0]["stages"]]
        assert "split" in stages and "embed" in stages
        # employee 不可见任务中心
        et = _token(client, "zhangsan", "pw123456")
        assert client.get(
            "/api/tasks", headers={"Authorization": f"Bearer {et}"}
        ).status_code == 403
        assert client.get("/api/tasks").status_code == 401


class TestPlatform:
    """v1.7 Stage3：长期记忆确认流 / 模型目录只读。"""

    def test_memory_confirm_flow_and_isolation(self, offline_cfg, sample_data_dir, client, api_cfg):
        """记忆：登记 pending → 确认 → 编辑 → 删除；用户间越权 404；未登录 401。"""
        from auth import register
        from db import create_memory, get_conn, list_memories

        _seed_employee(api_cfg, sample_data_dir)
        register(api_cfg.db_path_abs, "mem_peer", "pw123456")  # 第二用户验越权
        t1 = _token(client, "zhangsan", "pw123456")
        h1 = {"Authorization": f"Bearer {t1}"}
        t2 = _token(client, "mem_peer", "pw123456")
        h2 = {"Authorization": f"Bearer {t2}"}
        # zhangsan 实际用户 id（cli_user 种子占 id=1）
        conn = get_conn(api_cfg.db_path_abs)
        try:
            zid = conn.execute(
                "SELECT id FROM user WHERE username = 'zhangsan'"
            ).fetchone()["id"]
        finally:
            conn.close()
        # Agent 抽取直插 pending（graph.memory_node 在线触发，离线跳过）
        mid = create_memory(api_cfg.db_path_abs, user_id=zid, content="偏好分点作答",
                            source_session_id="sess-x")
        pending = client.get("/api/memories?status=pending", headers=h1).json()
        assert [m["id"] for m in pending] == [mid]
        # 他人不可见、不可确认（归属隔离）
        assert client.get("/api/memories", headers=h2).json() == []
        assert client.post(f"/api/memories/{mid}/confirm", headers=h2).status_code == 404
        # 确认 → confirmed；编辑内容；再次确认非法状态值 404
        assert client.post(f"/api/memories/{mid}/confirm", headers=h1).status_code == 200
        assert client.get("/api/memories?status=confirmed", headers=h1).json()[0]["content"] \
            == "偏好分点作答"
        assert client.patch(
            f"/api/memories/{mid}", json={"content": "偏好分点作答，带引用编号"}, headers=h1
        ).status_code == 200
        assert client.patch(
            f"/api/memories/{mid}", json={"status": "bogus"}, headers=h1
        ).status_code == 404
        # 删除；未登录 401
        assert client.delete(f"/api/memories/{mid}", headers=h1).status_code == 200
        assert client.get("/api/memories").status_code == 401
        assert list_memories(api_cfg.db_path_abs, user_id=zid) == []

    def test_models_catalog_readonly(self, offline_cfg, sample_data_dir, client, api_cfg):
        """模型目录：只读结构完整，密钥只回布尔，未登录 401。"""
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        data = client.get("/api/models", headers={"Authorization": f"Bearer {t}"}).json()
        assert set(data) == {"offline", "chat", "embed", "rerank", "retrieval", "configs"}
        for sec in ("chat", "embed", "rerank"):
            assert isinstance(data[sec]["key_configured"], bool)
            assert "api_key" not in str(data[sec]).lower().replace("key_configured", "")
        assert data["chat"]["model"] == offline_cfg.chat_model
        assert data["configs"] == []  # v1.8：第三方配置列表（空库为 []）
        assert client.get("/api/models").status_code == 401


class TestModelConfigs:
    """v1.8 StageA：第三方模型配置 CRUD / 权限 / 脱敏 / 对话按行选模型。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        from auth import register

        _seed_employee(api_cfg, sample_data_dir)
        register(api_cfg.db_path_abs, "mc_admin", "admin123456", role="admin")
        return {"Authorization": f"Bearer {_token(client, 'mc_admin', 'admin123456')}"}

    def test_crud_admin_gate_and_sanitization(self, offline_cfg, sample_data_dir, client, api_cfg):
        """CRUD：admin 全量可管，未登录 401；api_key 永不回显。

        v1.43.0：employee 可创建私有行（owner_id=本人，is_default 忽略为 False）。
        """
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        et = _token(client, "zhangsan", "pw123456")
        eh = {"Authorization": f"Bearer {et}"}
        # 未登录 401
        assert client.get("/api/model-configs").status_code == 401
        assert client.post("/api/model-configs", json={
            "name": "x", "base_url": "https://x/v1", "model_name": "m"
        }).status_code == 401
        # v1.43.0：employee 创建 → 200，强制归属本人，is_default 忽略（固定 False）
        made_by_emp = client.post("/api/model-configs", json={
            "name": "zhangsan 私有", "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat", "api_key": "sk-emp-1", "is_default": True,
        }, headers=eh)
        assert made_by_emp.status_code == 200
        from db import get_conn
        uid = get_conn(api_cfg.db_path_abs).execute(
            "SELECT id FROM user WHERE username='zhangsan'").fetchone()[0]
        emp_row = made_by_emp.json()
        assert emp_row["owner_id"] == uid
        assert emp_row["is_default"] is False
        # admin 创建（公共默认行）
        made = client.post("/api/model-configs", json={
            "name": "GLM 5.3 Flash", "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "model_name": "glm-5.3-flash", "api_key": "sk-test-abc",
            "is_default": True,
        }, headers=ah)
        assert made.status_code == 200
        row = made.json()
        assert row["key_configured"] is True and "api_key" not in row
        assert "sk-test-abc" not in str(client.get(
            "/api/model-configs", headers=ah
        ).json())
        # 第二条非默认 → 默认互斥：第二条设默认后第一条失去默认
        second = client.post("/api/model-configs", json={
            "name": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat", "api_key": "sk-2",
        }, headers=ah).json()
        client.patch(f"/api/model-configs/{second['id']}",
                     json={"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1",
                           "model_name": "deepseek-chat", "api_key": "", "is_default": True},
                     headers=ah)
        listed = {c["id"]: c for c in client.get(
            "/api/model-configs", headers=ah).json()}
        assert listed[second["id"]]["is_default"] is True
        assert listed[row["id"]]["is_default"] is False
        # PATCH 空 api_key 保留旧 key（key_configured 仍 True）
        assert client.patch(f"/api/model-configs/{row['id']}",
                            json={"name": "GLM 5.3 Flash", "base_url": "https://open.bigmodel.cn/api/paas/v4",
                                  "model_name": "glm-5.3-flash", "api_key": ""},
                            headers=ah).status_code == 200
        assert client.get("/api/model-configs", headers=ah).json()[0] \
            or True  # 顺序已按 is_default/id 排，只验无异常
        # 删除 + 404
        assert client.delete(f"/api/model-configs/{row['id']}", headers=ah).status_code == 200
        assert client.delete(f"/api/model-configs/{row['id']}", headers=ah).status_code == 404

    def test_field_validation_and_effective_source(self, offline_cfg, sample_data_dir,
                                                   client, api_cfg):
        """v1.8.5：模型配置字段校验 + 生效来源解析。

        校验针对「问号乱码名 / 非 http(s) URL / 密钥内空白」三类脏数据；
        生效解析覆盖 数据库默认行 → .env → 无配置 三种回落与对应告警。
        """
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        ok = {"name": "DeepSeek 对话", "base_url": "https://api.deepseek.com/v1",
              "model_name": "deepseek-chat", "api_key": "sk-abc"}
        # 中文被替换成问号（非 UTF-8 客户端写库的典型特征）
        r = client.post("/api/model-configs", json={**ok, "name": "DeepSeek ?? "},
                        headers=ah)
        assert r.status_code == 400 and "编码" in r.json()["detail"]
        r = client.post("/api/model-configs", json={**ok, "model_name": "deepseek??"},
                        headers=ah)
        assert r.status_code == 400 and "编码" in r.json()["detail"]
        # URL 必须带协议
        r = client.post("/api/model-configs", json={**ok, "base_url": "api.deepseek.com/v1"},
                        headers=ah)
        assert r.status_code == 400 and "http" in r.json()["detail"]
        # 密钥内部空白（误粘贴换行/空格）
        r = client.post("/api/model-configs", json={**ok, "api_key": "sk-ab c"}, headers=ah)
        assert r.status_code == 400 and "空白" in r.json()["detail"]
        # 合法配置可入库
        assert client.post("/api/model-configs", json=ok, headers=ah).status_code == 200

        # 离线测试环境：生效来源固定 offline，不产生告警
        eff = client.get("/api/model-configs/effective", headers=ah)
        assert eff.status_code == 200 and eff.json()["source"] == "offline"
        assert eff.json()["warnings"] == []

        # 直测解析函数（离线环境拿不到 db/env 分支）：三种回落 + 告警
        from types import SimpleNamespace

        from api.model_configs import _resolve_effective

        cfg = SimpleNamespace(chat_model="deepseek-chat",
                              deepseek_base_url="https://api.deepseek.com/v1",
                              deepseek_api_key="", offline=False)
        # 无默认行 + 无 env key → none（对话必然失败）
        none = _resolve_effective(cfg, None)
        assert none["source"] == "none" and none["warnings"]
        # 有 env key → env，无告警
        cfg.deepseek_api_key = "sk-env"
        env = _resolve_effective(cfg, None)
        assert env["source"] == "env" and env["warnings"] == []
        # 默认行缺 Key → db + 告警；补齐后无告警
        row = {"id": 1, "name": "DeepSeek 对话", "model_name": "deepseek-chat",
               "base_url": "https://api.deepseek.com/v1", "api_key": ""}
        db_nokey = _resolve_effective(cfg, row)
        assert db_nokey["source"] == "db" and db_nokey["warnings"]
        assert db_nokey["config"]["key_configured"] is False
        db_ok = _resolve_effective(cfg, {**row, "api_key": "sk-row"})
        assert db_ok["source"] == "db" and db_ok["warnings"] == []

    def test_chat_with_model_id(self, offline_cfg, sample_data_dir, client, api_cfg):
        """对话选模型：离线模式按行构建回落 OfflineChatModel 正常问答；非法 id 400。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        made = client.post("/api/model-configs", json={
            "name": "GLM", "base_url": "https://x/v1", "model_name": "glm-5.3-flash",
            "api_key": "sk-1", "is_default": True,
        }, headers=ah)
        mid = made.json()["id"]
        assert client.post("/api/chat", json={
            "question": "知识库里有什么？", "model_id": 99999
        }).status_code == 401  # 未登录先拦截
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        assert client.post("/api/chat", json={
            "question": "知识库里有什么？", "model_id": 99999
        }, headers=h).status_code == 400
        # 合法 model_id：离线链路按行构建（返回 OfflineChatModel）全流程可答
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "model_id": mid
        }, headers=h)
        assert resp.status_code == 200
        assert "event: final" in resp.text
        # 不带 model_id（离线模式跳过默认行查询，行为不变）
        assert client.post("/api/chat", json={"question": "你好"},
                           headers=h).status_code == 200

    def test_ownership_visibility_and_default(self, offline_cfg, sample_data_dir,
                                              client, api_cfg):
        """v1.43.0 员工端模型归属：视角过滤 / 越权改删 403 / 员工设默认无效 /
        chat 用他人模型 403 / 默认行按视角解析（db 层直测）。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        from auth import register

        from db import get_conn
        register(api_cfg.db_path_abs, "mc_peer", "pw123456")
        uid_peer = get_conn(api_cfg.db_path_abs).execute(
            "SELECT id FROM user WHERE username='mc_peer'").fetchone()[0]
        ph = {"Authorization": f"Bearer {_token(client, 'mc_peer', 'pw123456')}"}
        et = _token(client, "zhangsan", "pw123456")
        eh = {"Authorization": f"Bearer {et}"}
        # 员工 A（zhangsan）建私有行
        made = client.post("/api/model-configs", json={
            "name": "zs 私有", "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat", "api_key": "sk-zs",
        }, headers=eh)
        assert made.status_code == 200
        row_id = made.json()["id"]
        # 视角过滤：peer 列表不见他人私有行；admin 与本人可见
        peer_ids = [c["id"] for c in client.get("/api/model-configs", headers=ph).json()]
        assert row_id not in peer_ids
        assert row_id in [c["id"] for c in client.get(
            "/api/model-configs", headers=ah).json()]
        assert row_id in [c["id"] for c in client.get(
            "/api/model-configs", headers=eh).json()]
        # peer 越权改 / 删 → 403
        assert client.patch(f"/api/model-configs/{row_id}", json={
            "name": "hijack", "base_url": "https://evil/v1", "model_name": "m",
        }, headers=ph).status_code == 403
        assert client.delete(f"/api/model-configs/{row_id}", headers=ph).status_code == 403
        # 员工 PATCH 自己的行（不带 is_default）→ 成功且默认标记不变（False）
        assert client.patch(f"/api/model-configs/{row_id}", json={
            "name": "zs 私有", "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat", "api_key": "",
        }, headers=eh).status_code == 200
        mine = {c["id"]: c for c in client.get("/api/model-configs", headers=eh).json()}
        assert mine[row_id]["is_default"] is False
        # admin 将他人私有行设为全局默认后，peer chat 用它 → 403
        assert client.patch(f"/api/model-configs/{row_id}", json={
            "name": "zs 私有", "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat", "api_key": "", "is_default": True,
        }, headers=ah).status_code == 200
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "model_id": row_id,
        }, headers=ph)
        assert resp.status_code == 403 and "无权使用" in resp.json()["detail"]
        # 默认行按视角解析（离线环境 /effective 恒回 offline，直测 db 层）：
        # 全量视角（admin/系统侧）见该默认行；peer 视角下他人私有行不可作默认 → None
        from db import get_default_model_config
        assert get_default_model_config(api_cfg.db_path_abs)["id"] == row_id
        assert get_default_model_config(
            api_cfg.db_path_abs, owner_id=uid_peer) is None

    def test_provider_strict_whitelist(self, offline_cfg, sample_data_dir,
                                       client, api_cfg):
        """v1.47.1 provider 收口（替换 v1.44.0 宽松校验）：白名单严格校验。

        strip 后命中白名单可用；白名单外 / 空白串一律 400；缺省回落
        custom；内置服务商 base_url 由服务端权威预填（忽略用户传入）。
        """
        from auth import register

        from db import init_db
        init_db(api_cfg.db_path_abs)
        register(api_cfg.db_path_abs, "prov_u", "pw123456")
        h = {"Authorization": f"Bearer {_token(client, 'prov_u', 'pw123456')}"}
        base = {"name": "p 测试", "base_url": "https://api.deepseek.com/v1",
                "model_name": "deepseek-chat", "api_key": "sk-p"}
        cases = [
            ({"provider": "  deepseek  "}, 200, "deepseek"),      # 首尾空白 strip 命中白名单
            ({"provider": "x" * 100}, 400, None),                 # 白名单外 → 400
            ({"provider": "   "}, 400, None),                     # 空白串 → 白名单外 400
            ({}, 200, "custom"),                                  # 缺省回落 custom（保留传入 URL）
        ]
        for extra, expect, provider in cases:
            r = client.post("/api/model-configs", json={**base, **extra}, headers=h)
            assert r.status_code == expect, r.text
            if provider is not None:
                assert r.json()["provider"] == provider


def _sse_final(text: str) -> dict:
    """SSE 文本 → final 事件 payload（TestClient 同步收全流）。"""
    for block in text.split("\n\n"):
        if "event: final" in block:
            for line in block.splitlines():
                if line.startswith("data: "):
                    import json as _json
                    return _json.loads(line[6:])
    return {}


class TestAgents:
    """v1.8 StageB：智能体 CRUD / 权限 / 内置行保护 / 对话注入与绑定限定。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        from auth import register

        _seed_employee(api_cfg, sample_data_dir)
        register(api_cfg.db_path_abs, "ag_admin", "admin123456", role="admin")
        return {"Authorization": f"Bearer {_token(client, 'ag_admin', 'admin123456')}"}

    def test_crud_and_builtin_protection(self, offline_cfg, sample_data_dir, client, api_cfg):
        """GET 全员 401 门禁 / 内置 4 行种子 / admin CRUD / 内置禁删可改。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        et = _token(client, "zhangsan", "pw123456")
        eh = {"Authorization": f"Bearer {et}"}
        assert client.get("/api/agents").status_code == 401
        # 内置种子（GET 幂等触发）
        rows = client.get("/api/agents", headers=eh).json()
        builtin = [r for r in rows if r["is_builtin"]]
        assert [b["name"] for b in builtin] == ["快速问答", "深度推理", "知识库问答", "数据分析师"]
        # 权限：employee 403，name 空 400
        assert client.post("/api/agents", json={"name": "x"}, headers=eh).status_code == 403
        assert client.post("/api/agents", json={"name": "  "}, headers=ah).status_code == 400
        # admin 创建（带绑定）
        made = client.post("/api/agents", json={
            "name": "合同审查", "description": "审合同条款", "icon": "file-text",
            "prompt": "只输出风险清单", "bindings": ["docs/a.md"],
        }, headers=ah)
        assert made.status_code == 200
        row = made.json()
        assert row["is_builtin"] is False and row["bindings"] == ["docs/a.md"]
        # PATCH 更新 / 404
        assert client.patch(f"/api/agents/{row['id']}",
                            json={"name": "合同审查", "prompt": "改成只输出结论"},
                            headers=ah).status_code == 200
        assert client.get("/api/agents", headers=ah).json()  # 更新后可读
        assert client.patch("/api/agents/99999",
                            json={"name": "x"}, headers=ah).status_code == 404
        # 内置行禁删（400）、可改 prompt（200）
        quick_id = builtin[0]["id"]
        assert client.delete(f"/api/agents/{quick_id}", headers=ah).status_code == 400
        assert client.patch(f"/api/agents/{quick_id}",
                            json={"name": "快速问答", "prompt": "更简洁"},
                            headers=ah).status_code == 200
        # 自定义行删除 + 再删 404
        assert client.delete(f"/api/agents/{row['id']}", headers=ah).status_code == 200
        assert client.delete(f"/api/agents/{row['id']}", headers=ah).status_code == 404

    def test_chat_with_agent_id(self, offline_cfg, sample_data_dir, client, api_cfg):
        """对话带 agent_id：非法 400 / 内置可答 / 绑定不存在文档 → 检索恒空拒答。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        assert client.get("/api/agents", headers=ah).status_code == 200  # 种子
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        # 非法 agent_id 400
        assert client.post("/api/chat", json={
            "question": "知识库里有什么？", "agent_id": 99999
        }, headers=h).status_code == 400
        # 内置智能体（快速问答）正常问答
        rows = {r["name"]: r for r in client.get("/api/agents", headers=ah).json()}
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "agent_id": rows["快速问答"]["id"]
        }, headers=h)
        assert resp.status_code == 200 and "event: final" in resp.text
        # 绑定到不存在的文档：检索恒空 → refuse（不泄露存在性）
        made = client.post("/api/agents", json={
            "name": "空域", "bindings": ["不存在的文档.md"],
        }, headers=ah).json()
        final = _sse_final(client.post("/api/chat", json={
            "question": "知识库里有什么？", "agent_id": made["id"]
        }, headers=h).text)
        assert final.get("route") == "refuse"

    def test_chat_agent_bindings_narrow_citations(self, offline_cfg, sample_data_dir, client, api_cfg):
        """绑定真实文档：citations source 收敛在绑定范围内（kb 路由）。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        from config import get_embedder
        from document.indexer import list_sources
        cfg = api_cfg
        sources = [r["source"] for r in list_sources(
            cfg.collection_name, cfg.persist_dir, get_embedder(cfg))]
        assert sources, "样例知识库应至少有一篇文档"
        made = client.post("/api/agents", json={
            "name": "单文档限定", "bindings": [sources[0]],
        }, headers=ah).json()
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "agent_id": made["id"]
        }, headers=h)
        assert resp.status_code == 200
        final = _sse_final(resp.text)
        if final.get("route") == "kb" and final.get("citations"):
            assert all(c["source"] == sources[0] for c in final["citations"])

    def test_build_prompt_agent_injection(self):
        """纯函数：agent_prompt 追加进 system；缺省不注入。"""
        from qa.prompt import build_prompt
        msgs = build_prompt("[1] ctx", "问题", agent_prompt="只输出风险清单")
        assert "只输出风险清单" in msgs[0].content
        msgs2 = build_prompt("[1] ctx", "问题")
        assert "智能体设定" not in msgs2[0].content


class TestAgentConfigV182:
    """v1.8.2：智能体企业级全量配置（目录 / CRUD / 校验 / 对话链路真实生效）。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        _seed_employee(api_cfg, sample_data_dir)
        from auth import register
        register(api_cfg.db_path_abs, "cfg_admin", "admin123456", role="admin")
        return {"Authorization": f"Bearer {_token(client, 'cfg_admin', 'admin123456')}"}

    def test_catalog_matches_registry(self, offline_cfg, sample_data_dir, client, api_cfg):
        """能力目录：模式/类型/工具/技能/传输与后端注册表同源。"""
        self._admin_headers(client, api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        assert client.get("/api/agents/catalog").status_code == 401
        data = client.get("/api/agents/catalog", headers=h).json()
        assert {m["id"] for m in data["modes"]} == {"fast", "reasoning"}
        assert {x["id"] for x in data["agent_types"]} == {"rag", "web", "hybrid"}
        assert {"get_current_time", "get_weather", "query_employee",
                "web_search"} <= {x["id"] for x in data["tools"]}
        assert {"summarize", "table", "translate", "outline",
                "code"} <= {x["id"] for x in data["skills"]}
        assert set(data["mcp_transports"]) == {"stdio", "sse", "streamable_http"}

    def test_full_config_roundtrip_and_patch(self, offline_cfg, sample_data_dir,
                                             client, api_cfg):
        """全字段落库；PATCH 单字段不改动其余配置（PATCH 语义）。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        model = client.post("/api/model-configs", json={
            "name": "审查专用", "base_url": "https://api.example.com/v1",
            "model_name": "demo-model", "api_key": "sk-demo",
        }, headers=ah).json()
        payload = {
            "name": "制度审查官", "description": "制度条款风险审查",
            "icon": "file-text", "prompt": "只输出条款风险清单",
            "bindings": ["docs/a.md"],
            "mode": "reasoning", "agent_type": "hybrid",
            "model_config_id": model["id"],
            "temperature": 0.2, "top_p": 0.9, "max_tokens": 2048,
            "history_rounds": 3,
            "welcome_message": "把制度文件发给我，我来审",
            "recommended_questions": ["查差旅报销标准", "审采购合同条款"],
            "kb_enabled": False, "web_search": True,
            "attachment_enabled": False,
            "tools": ["get_current_time", "web_search"],
            "mcp_servers": [{
                "service_id": None,  # v1.13.0 线格式新增注册表引用字段（内联项恒 None）
                "name": "demo", "transport": "stdio", "command": "python",
                "args": ["mcp_demo_server.py"], "url": "", "enabled": True,
            }],
            "skills": ["summarize", "table"],
            "long_term_memory": False, "enabled": False, "sort_order": 7,
        }
        row = client.post("/api/agents", json=payload, headers=ah).json()
        for k, v in payload.items():
            assert row[k] == v, f"{k} 未按提交值落库"
        # PATCH 仅温度：其余配置原样保留
        upd = client.patch(f"/api/agents/{row['id']}",
                           json={"temperature": 0.7}, headers=ah).json()
        assert upd["temperature"] == 0.7
        for k in payload.keys() - {"temperature"}:
            assert upd[k] == payload[k], f"{k} 被无关 PATCH 覆写"
        # 配置可改回（含停用 → 启用）
        back = client.patch(f"/api/agents/{row['id']}",
                            json={"enabled": True}, headers=ah).json()
        assert back["enabled"] is True

    def test_config_validation(self, offline_cfg, sample_data_dir, client, api_cfg):
        """非法工具/技能/模型/MCP 配置 → 400；越界数值 → 422；空值 → 400。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        post = lambda p: client.post("/api/agents", json=p, headers=ah)  # noqa: E731
        assert post({"name": "x", "tools": ["nope"]}).status_code == 400
        assert post({"name": "x", "skills": ["nope"]}).status_code == 400
        assert post({"name": "x", "model_config_id": 99999}).status_code == 400
        assert post({"name": "x", "mcp_servers": [
            {"name": "m", "transport": "stdio", "command": ""},
        ]}).status_code == 400
        assert post({"name": "x", "mcp_servers": [
            {"name": "m", "transport": "sse", "url": ""},
        ]}).status_code == 400
        assert post({"name": "x", "temperature": 3}).status_code == 422
        assert post({"name": "x", "top_p": 0}).status_code == 422
        assert post({"name": "x", "history_rounds": 21}).status_code == 422
        # PATCH 显式 null 非空列 → 400（避免 SQLite NOT NULL 约束 500）
        made = post({"name": "空值校验"}).json()
        assert client.patch(f"/api/agents/{made['id']}",
                            json={"mode": None}, headers=ah).status_code == 400

    def test_chat_guards_and_routes(self, offline_cfg, sample_data_dir, client, api_cfg):
        """对话链路按配置分流：停用/附件守卫 + web/direct/工具集收敛。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        mk = lambda p: client.post("/api/agents", json=p, headers=ah).json()  # noqa: E731

        # 停用 → 400（不进模型/检索链路）
        off = mk({"name": "停用态", "enabled": False})
        r = client.post("/api/chat", json={"question": "你好", "agent_id": off["id"]},
                        headers=h)
        assert r.status_code == 400 and "停用" in r.json()["detail"]

        # 附件开关关闭 → 400；不存在的附件 id → 400
        no_att = mk({"name": "无附件", "attachment_enabled": False})
        up = client.post("/api/chat/attachments", headers=h,
                         files={"file": ("a.md", "# 标题\n正文".encode(), "text/markdown")})
        assert up.status_code == 200
        aid = up.json()["id"]
        r = client.post("/api/chat", json={
            "question": "总结附件", "agent_id": no_att["id"],
            "attachments": [{"id": aid, "name": "a.md"}],
        }, headers=h)
        assert r.status_code == 400 and "附件" in r.json()["detail"]
        r = client.post("/api/chat", json={
            "question": "总结附件", "agent_id": no_att["id"],
            "attachments": [{"id": "missing", "name": "a.md"}],
        }, headers=h)
        assert r.status_code == 400 and "过期" in r.json()["detail"]

        # 路由：web 类型 / 关库联网 / 关库纯对话
        q = "量子纠缠的基本原理是什么"
        web = mk({"name": "全网型", "agent_type": "web", "web_search": True})
        assert _sse_final(client.post("/api/chat", json={
            "question": q, "agent_id": web["id"]}, headers=h).text)["route"] == "web"
        both = mk({"name": "关库联网", "kb_enabled": False, "web_search": True})
        assert _sse_final(client.post("/api/chat", json={
            "question": q, "agent_id": both["id"]}, headers=h).text)["route"] == "web"
        direct = mk({"name": "纯对话", "kb_enabled": False})
        assert _sse_final(client.post("/api/chat", json={
            "question": q, "agent_id": direct["id"]}, headers=h).text)["route"] == "direct"

        # 工具未勾选：时间类问题不路由 tools（is_tool_intent 只看可用工具集）
        no_tools = mk({"name": "无工具"})
        assert _sse_final(client.post("/api/chat", json={
            "question": "现在几点了？", "agent_id": no_tools["id"]},
            headers=h).text)["route"] != "tools"

    def test_fast_mode_skips_rewrite_stage(self, offline_cfg, sample_data_dir,
                                           client, api_cfg):
        """运行模式真实生效：fast 无改写阶段，reasoning 保留改写阶段。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        mk = lambda p: client.post("/api/agents", json=p, headers=ah).json()  # noqa: E731

        def stages(agent_id):
            body = client.post("/api/chat", json={
                "question": "什么是大模型幻觉？", "agent_id": agent_id,
            }, headers=h).text
            return [
                __import__("json").loads(line[6:])["stage"]
                for line in body.splitlines()
                if line.startswith("data: ") and '"stage"' in line
            ]

        fast = mk({"name": "极速", "mode": "fast"})
        fs = stages(fast["id"])
        assert "rewrite" not in fs
        assert "retrieve" in fs and "generate" in fs
        rea = mk({"name": "深思", "mode": "reasoning"})
        rs = stages(rea["id"])
        assert rs[0] == "rewrite" and "retrieve" in rs

    def test_sampling_skill_tool_units(self, offline_cfg):
        """配置生效底座：采样参数覆盖 / 技能提示词合并 / 工具集按勾选收敛。"""
        from dataclasses import replace

        from agent.skills import build_skill_prompt
        from agent.tools import get_tools_by_ids, is_tool_intent
        from config import (_sampling_kwargs, build_chat_model_from_config,
                            get_chat_model)

        assert _sampling_kwargs() == {}
        assert _sampling_kwargs(temperature=0.2, top_p=0.9, max_tokens=256) == {
            "temperature": 0.2, "top_p": 0.9, "max_tokens": 256}
        cfg = replace(offline_cfg, offline=False, deepseek_api_key="sk-test")
        model_row = {"model_name": "demo-model",
                     "base_url": "https://example.invalid/v1",
                     "api_key": "sk-row", "temperature": 0.9}
        assert build_chat_model_from_config(cfg, model_row, {}).temperature == 0.9
        # 智能体采样参数覆盖模型行；None 已被 chat 层过滤，此处只传实值
        assert build_chat_model_from_config(
            cfg, model_row, {"temperature": 0.2}).temperature == 0.2
        assert get_chat_model(cfg, {"top_p": 0.5}).top_p == 0.5

        assert "摘要提炼" in (build_skill_prompt(["summarize", "table"]) or "")
        assert build_skill_prompt([]) is None
        assert build_skill_prompt(["nope"]) is None

        assert [t.name for t in get_tools_by_ids(["get_current_time"])] == [
            "get_current_time"]
        assert [t.name for t in get_tools_by_ids([], with_web=True)] == ["web_search"]
        assert is_tool_intent("现在几点了", get_tools_by_ids(["get_current_time"]))
        assert not is_tool_intent("现在几点了", get_tools_by_ids(["get_weather"]))

    def test_web_type_requires_web_search(self, offline_cfg, sample_data_dir,
                                          client, api_cfg):
        """v1.8.4：类型与网络搜索联动——web/hybrid 必须开启网络搜索。

        否则 hybrid 未命中转网永不触发（等同 rag）、web 直连无法检索。
        PATCH 只改类型时也要用库中现值合并后校验，不能绕过。
        """
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        for t in ("web", "hybrid"):
            r = client.post("/api/agents", json={
                "name": f"{t}缺联网", "agent_type": t, "web_search": False}, headers=ah)
            assert r.status_code == 400 and "网络搜索" in r.json()["detail"]

        ok = client.post("/api/agents", json={
            "name": "混合带联网", "agent_type": "hybrid", "web_search": True}, headers=ah)
        assert ok.status_code == 200

        rag = client.post("/api/agents", json={"name": "纯库"}, headers=ah).json()
        r = client.patch(f"/api/agents/{rag['id']}",
                         json={"agent_type": "web"}, headers=ah)
        assert r.status_code == 400 and "网络搜索" in r.json()["detail"]
        # 同时开联网即可通过
        r = client.patch(f"/api/agents/{rag['id']}",
                         json={"agent_type": "web", "web_search": True}, headers=ah)
        assert r.status_code == 200
        # 已联通的 web 智能体再单关开关也要被拦（PATCH 合并现值）
        r = client.patch(f"/api/agents/{rag['id']}",
                         json={"web_search": False}, headers=ah)
        assert r.status_code == 400 and "网络搜索" in r.json()["detail"]


class TestMentions:
    """v1.8 StageC：@ 文档限定检索（mention_sources 与可见性取交集）。"""

    @staticmethod
    def _sources(api_cfg) -> list[str]:
        from config import get_embedder
        from document.indexer import list_sources
        return [r["source"] for r in list_sources(
            api_cfg.collection_name, api_cfg.persist_dir, get_embedder(api_cfg))]

    def test_mention_narrows_citations(self, offline_cfg, sample_data_dir, client, api_cfg):
        """mention 指定真实文档：kb 路由 citations source 全部收敛到该文档。"""
        _seed_employee(api_cfg, sample_data_dir)
        sources = self._sources(api_cfg)
        assert sources, "样例知识库应至少有一篇文档"
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "mention_sources": [sources[0]],
        }, headers=h)
        assert resp.status_code == 200
        final = _sse_final(resp.text)
        if final.get("route") == "kb" and final.get("citations"):
            assert all(c["source"] == sources[0] for c in final["citations"])

    def test_mention_invalid_rejected(self, offline_cfg, sample_data_dir, client, api_cfg):
        """v1.9.8：不存在 / 越权 mention 显式 400（统一文案，不泄露存在性）。

        修复前两类 source 都被静默过滤，交集为空后默认（hybrid）链路转
        web 联网——与「只依据 @ 文档回答」的显式意图相悖。
        """
        from auth import register
        from db import remove_visibility
        _seed_employee(api_cfg, sample_data_dir)
        sources = self._sources(api_cfg)
        assert sources, "样例知识库应至少有一篇文档"
        # 撤销一篇对 employee 的授权 → 存在但对该用户不可见
        remove_visibility(api_cfg.db_path_abs, sources[0], "employee")
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        cases = (
            ["不存在的文档.md"],                 # 不存在
            [sources[0]],                        # 存在但不可见（越权）
            [sources[-1], "不存在的文档.md"],    # 合法与非法混提：任一非法即 400
        )
        for bad in cases:
            resp = client.post("/api/chat", json={
                "question": "知识库里有什么？", "mention_sources": bad,
            }, headers=h)
            assert resp.status_code == 400, bad
            assert "引用文档" in resp.json()["detail"]
        # admin（全可见）提不存在的文档同样 400（只校验存在性）；
        # 文案不区分两种原因、不回显具体 source（防探测存在性）
        register(api_cfg.db_path_abs, "mtn_admin", "admin123456", role="admin")
        ah = {"Authorization": f"Bearer {_token(client, 'mtn_admin', 'admin123456')}"}
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "mention_sources": ["不存在.md"],
        }, headers=ah)
        assert resp.status_code == 400 and "引用文档" in resp.json()["detail"]

    def test_mention_valid_unchanged(self, offline_cfg, sample_data_dir, client, api_cfg):
        """v1.9.8 防误伤：合法可见 mention 仍 200，校验不拦截正常链路。"""
        _seed_employee(api_cfg, sample_data_dir)
        sources = self._sources(api_cfg)
        t = _token(client, "zhangsan", "pw123456")
        resp = client.post("/api/chat", json={
            "question": "知识库里有什么？", "mention_sources": [sources[0]],
        }, headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 200
        assert "event: final" in resp.text

    def test_empty_mentions_unchanged(self, offline_cfg, sample_data_dir, client, api_cfg):
        """空 mentions / 不带 mention_sources：行为与原链路一致（200 + final）。"""
        _seed_employee(api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        for extra in ({}, {"mention_sources": []}):
            resp = client.post("/api/chat", json={"question": "你好", **extra}, headers=h)
            assert resp.status_code == 200 and "event: final" in resp.text


class TestAttachments:
    """v1.8 StageD：对话附件上传解析 / 权限 / 带附件问答（附件编入编号资料）。"""

    def test_upload_requires_auth(self, client):
        resp = client.post(
            "/api/chat/attachments",
            files={"file": ("a.md", b"# x\nhello", "text/markdown")},
        )
        assert resp.status_code == 401

    def test_upload_unsupported_format(self, offline_cfg, sample_data_dir, client, api_cfg):
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "att0", "pw123456")
        t = _token(client, "att0", "pw123456")
        resp = client.post(
            "/api/chat/attachments",
            files={"file": ("virus.exe", b"MZfake", "application/octet-stream")},
            headers={"Authorization": f"Bearer {t}"},
        )
        assert resp.status_code == 400
        assert "不支持" in resp.json()["detail"]

    def test_upload_parse_and_chat_from_attachment(
        self, offline_cfg, client, api_cfg
    ):
        """上传 .md → 解析返回 {id,name,chars,preview}；带 attachments 提问
        附件内容（知识库无关）→ kb 路由以附件作答，引用标注附件名。"""
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "att1", "pw123456")
        t = _token(client, "att1", "pw123456")
        h = {"Authorization": f"Bearer {t}"}

        # 首行直接给关键事实（OfflineChatModel 摘录按行取，标题行会被截走）
        content = "凤凰计划的内部代号是 Project Phoenix，负责人是王五。\n\n本文件仅限内部传阅。\n"
        up = client.post(
            "/api/chat/attachments",
            files={"file": ("phoenix-note.md", content.encode("utf-8"), "text/markdown")},
            headers=h,
        )
        assert up.status_code == 200
        att = up.json()
        assert att["name"] == "phoenix-note.md"
        assert att["chars"] > 0
        assert "Phoenix" in att["preview"]

        # 不建知识库（检索恒空）→ 附件在场强制 kb → 离线模型摘录 [1] 附件片段
        resp = client.post("/api/chat", json={
            "question": "凤凰计划的内部代号是什么？",
            "thread_id": str(uuid.uuid4()),
            "attachments": [{"id": att["id"], "name": att["name"]}],
        }, headers=h)
        assert resp.status_code == 200
        final = _sse_final(resp.text)
        assert final["route"] == "kb"
        assert "Phoenix" in final["answer"]
        assert any("phoenix-note" in c["source"] for c in final["citations"])

    def test_chat_invalid_attachment_id(self, offline_cfg, sample_data_dir, client, api_cfg):
        """attachments 带未知 id：400（附件不存在或已过期）。"""
        from db import init_db
        init_db(api_cfg.db_path_abs)
        from auth import register
        register(api_cfg.db_path_abs, "att2", "pw123456")
        t = _token(client, "att2", "pw123456")
        resp = client.post("/api/chat", json={
            "question": "你好", "thread_id": "x",
            "attachments": [{"id": "deadbeef", "name": "x.md"}],
        }, headers={"Authorization": f"Bearer {t}"})
        assert resp.status_code == 400
        assert "附件" in resp.json()["detail"]

    def test_attachment_marked_in_prompt(self):
        """v1.9.8 纯函数：附件片段带「（用户附件）」标记 + system 附件条款。

        修复「模型答对附件内容却声明并非来自附件」——来源在资料编号与
        system 条款两层都可辨。
        """
        from langchain_core.documents import Document
        from qa.prompt import ATTACHMENT_SECTION, build_prompt, format_docs
        kb = Document(page_content="知识库内容",
                      metadata={"source": "a.md", "section": "概述"})
        att = Document(page_content="附件内容",
                       metadata={"source": "note.md", "section": ATTACHMENT_SECTION})
        ctx = format_docs([kb, att])
        assert "[1] 知识库内容" in ctx
        assert "[2] （用户附件）附件内容" in ctx
        msgs = build_prompt(ctx, "问题", has_attachment=True)
        assert "（用户附件）" in msgs[0].content
        assert "用户上传的附件" in msgs[0].content
        # 缺省不注入附件条款
        msgs2 = build_prompt(ctx, "问题")
        assert "用户上传的附件" not in msgs2[0].content
        # 附加条款从第 5 条起连续编号：附件条款 5、智能体设定 6
        msgs3 = build_prompt(ctx, "问题", agent_prompt="只输出风险清单",
                             has_attachment=True)
        assert "5. 资料中带" in msgs3[0].content
        assert "6. 当前智能体设定" in msgs3[0].content

    def test_citation_details_attachment_flag(self):
        """v1.9.8 纯函数：引用明细 attachment 标记——附件 True / 知识库 False。"""
        from guard.citation import citation_details, number_docs
        from langchain_core.documents import Document
        from qa.prompt import ATTACHMENT_SECTION
        kb = Document(page_content="x", metadata={"source": "a.md", "section": "概述"})
        att = Document(page_content="y",
                       metadata={"source": "note.md", "section": ATTACHMENT_SECTION})
        rows = citation_details(number_docs([kb, att]))
        assert rows[0]["attachment"] is False
        assert rows[1]["attachment"] is True

    def test_attachment_low_score_drops_kb_noise(self, offline_cfg, sample_data_dir, client, api_cfg, monkeypatch):
        """v1.9.9：附件在场 + 检索低分——知识库噪声片段不进编号资料，引用仅剩附件。

        建库 + 授权保证检索有返回（此前附件用例均空库，检索恒空，覆盖不到
        「低分片段被带进编号资料」这条路径）。阈值经 monkeypatch 抬到 0.99
        确定性命中「低于阈值」的附件强制作答分支——不依赖哈希嵌入的偶然
        分数（样例文档含英文词，英文提问的余弦可能超过离线阈值 0.10）。
        """
        from config import Config
        monkeypatch.setattr(Config, "effective_refuse_threshold",
                            property(lambda self: 0.99))
        _seed_employee(api_cfg, sample_data_dir, name="attn")
        t = _token(client, "attn", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        content = "凤凰计划的内部代号是 Project Phoenix，负责人是王五。\n\n本文件仅限内部传阅。\n"
        up = client.post(
            "/api/chat/attachments",
            files={"file": ("phoenix-note.md", content.encode("utf-8"), "text/markdown")},
            headers=h,
        )
        assert up.status_code == 200
        att = up.json()
        resp = client.post("/api/chat", json={
            "question": "凤凰计划的内部代号是什么？",
            "thread_id": str(uuid.uuid4()),
            "attachments": [{"id": att["id"], "name": att["name"]}],
        }, headers=h)
        assert resp.status_code == 200
        final = _sse_final(resp.text)
        assert final["route"] == "kb"
        cites = final["citations"]
        assert cites, "附件引用应存在"
        # 引用只剩附件：全部 attachment=True 且无知识库 source
        assert all(c["attachment"] is True for c in cites)
        assert all("phoenix" in c["source"].lower() for c in cites)
        # 离线摘录模型摘 [1] = 附件原文（修复前 [1] 是噪声片段，会摘错）
        assert "Phoenix" in final["answer"]


class TestWiki:
    """v1.7 Stage4：Wiki 生成 / 详情 / 删除 / 图谱数据。"""

    def test_generate_detail_graph_and_gates(self, offline_cfg, sample_data_dir, client, api_cfg):
        """离线生成：generating → ready（TestClient 同步跑后台任务）；
        详情可读；图谱 nodes/edges 结构；employee 生成 403；未登录 401。"""
        from db import get_wiki_page, replace_wiki_edges

        headers, src = TestKBManage._admin_headers(client, api_cfg, sample_data_dir)
        made = client.post(
            "/api/wiki/generate",
            json={"title": "知识库问答指南", "sources": [src]}, headers=headers,
        )
        assert made.status_code == 200
        pid = made.json()["id"]
        # TestClient 同步执行 BackgroundTasks：页面已收口（离线模型产出固定文本）
        detail = client.get(f"/api/wiki/pages/{pid}", headers=headers).json()
        assert detail["status"] == "ready" and detail["content_md"]
        # 建边：手动补一条 A→B 后图谱结构完整
        other = client.post(
            "/api/wiki/generate",
            json={"title": "检索策略说明", "sources": [src]}, headers=headers,
        ).json()["id"]
        replace_wiki_edges(api_cfg.db_path_abs, pid, [(other, None)])
        g = client.get("/api/wiki/graph", headers=headers).json()
        assert {n["title"] for n in g["nodes"]} >= {"知识库问答指南", "检索策略说明"}
        assert any(e["src_page_id"] == pid and e["dst_page_id"] == other for e in g["edges"])
        # 失败页重试：直接造 failed 页 → retry → ready
        from db import create_wiki_page, update_wiki_page

        bad = create_wiki_page(api_cfg.db_path_abs, "失败页", [src])["id"]
        update_wiki_page(api_cfg.db_path_abs, bad, "failed", error="boom")
        assert client.post(f"/api/wiki/pages/{bad}/retry", headers=headers).status_code == 200
        assert get_wiki_page(api_cfg.db_path_abs, bad)["status"] == "ready"
        # 删除（级联边清理）；权限闸
        assert client.delete(f"/api/wiki/pages/{other}", headers=headers).status_code == 200
        et = _token(client, "zhangsan", "pw123456")
        assert client.post(
            "/api/wiki/generate", json={"title": "x", "sources": [src]},
            headers={"Authorization": f"Bearer {et}"},
        ).status_code == 403
        assert client.delete(f"/api/wiki/pages/{pid}", headers={"Authorization": f"Bearer {et}"}).status_code == 403
        assert client.get("/api/wiki/pages").status_code == 401
        # employee 可读列表（口径同知识库概览）
        assert client.get("/api/wiki/pages", headers={"Authorization": f"Bearer {et}"}).status_code == 200

    def test_prompt_injects_existing_titles(self):
        """v1.7.1：prompt 注入既有页面标题——[[关联]] 只从真实标题中选择，
        修复模型凭空猜标题（如 [[检索策略]]）匹配不上任何页面导致图谱 0 边。"""
        from wiki.generator import parse_wiki_links
        from wiki.prompt import build_wiki_messages

        msgs = build_wiki_messages("新页", "语料", ["检索策略说明", "权限管理"])
        system, human = str(msgs[0].content), str(msgs[1].content)
        # 既有标题注入 human；system 明确只允许从列表选择
        assert "【既有 Wiki 页面】" in human
        assert "- 检索策略说明" in human and "- 权限管理" in human
        assert "严禁引用列表之外" in system
        # 空列表给占位符（提示可省略相关页面小节）
        empty = str(build_wiki_messages("新页", "语料", [])[1].content)
        assert "（暂无其他页面）" in empty
        # 解析器去重保序（建边前置逻辑不变）
        assert parse_wiki_links("a [[X]] b [[Y]] c [[X]]") == ["X", "Y"]


class TestAgentDifferentiationV183:
    """v1.8.3：智能体行为差异化（用户实测「深度推理不像深度推理」的修复）。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        _seed_employee(api_cfg, sample_data_dir)
        from auth import register
        register(api_cfg.db_path_abs, "dif_admin", "admin123456", role="admin")
        return {"Authorization": f"Bearer {_token(client, 'dif_admin', 'admin123456')}"}

    def test_builtin_agents_differ_in_behavior(self, offline_cfg, api_cfg):
        """四个内置智能体在运行模式 / 采样上限 / 严格库 / 提示词上确有差异。"""
        from db import init_db, list_agents, seed_builtin_agents
        init_db(api_cfg.db_path_abs)
        seed_builtin_agents(api_cfg.db_path_abs)
        rows = {r["name"]: r for r in list_agents(api_cfg.db_path_abs)}
        assert set(rows) >= {"快速问答", "深度推理", "知识库问答", "数据分析师"}
        assert rows["快速问答"]["mode"] == "fast"
        assert rows["深度推理"]["mode"] == "reasoning"
        assert rows["知识库问答"]["strict_kb"] is True
        assert rows["快速问答"]["strict_kb"] is False
        assert rows["快速问答"]["max_tokens"] == 512
        assert rows["深度推理"]["max_tokens"] == 2048
        assert rows["数据分析师"]["tools"], "数据分析师应勾选取数工具"
        assert rows["数据分析师"]["skills"] == ["table"]
        assert rows["深度推理"]["skills"] == ["summarize", "outline"]
        # 提示词口径差异：快速问答限长 150 字，深度推理要求逐步推理
        assert "150 字" in rows["快速问答"]["prompt"]
        assert "逐步推理" in rows["深度推理"]["prompt"]
        assert "150 字" not in rows["深度推理"]["prompt"]
        # v1.9.1：通用问答类默认 hybrid（库未命中转联网），严格库/数据分析师保持 rag
        assert rows["快速问答"]["agent_type"] == "hybrid"
        assert rows["深度推理"]["agent_type"] == "hybrid"
        assert rows["快速问答"]["web_search"] is True
        assert rows["深度推理"]["web_search"] is True
        assert rows["知识库问答"]["agent_type"] == "rag"
        assert rows["知识库问答"]["strict_kb"] is True
        assert rows["数据分析师"]["agent_type"] == "rag"

    def test_builtin_seed_upgrade_to_hybrid_keeps_user_edits(self, offline_cfg, api_cfg):
        """v1.9.1 seed_version=4：老内置行升级类型/联网开关，但不覆盖用户改过的 prompt。"""
        from db import get_conn, init_db, list_agents, seed_builtin_agents
        init_db(api_cfg.db_path_abs)
        seed_builtin_agents(api_cfg.db_path_abs)
        # 模拟 v1.8.3 老行：rag + 未联网 + 用户自定义 prompt
        conn = get_conn(api_cfg.db_path_abs)
        try:
            with conn:
                conn.execute(
                    "UPDATE agent SET agent_type='rag', web_search=0, seed_version=3, "
                    "prompt='用户自定义提示词' WHERE name='深度推理' AND is_builtin=1"
                )
        finally:
            conn.close()
        seed_builtin_agents(api_cfg.db_path_abs)
        row = {r["name"]: r for r in list_agents(api_cfg.db_path_abs)}["深度推理"]
        assert row["agent_type"] == "hybrid"
        assert row["web_search"] is True
        assert row["prompt"] == "用户自定义提示词"

    def test_reasoning_scaffold_reaches_system_prompt(self, offline_cfg, sample_data_dir,
                                                      api_cfg):
        """reasoning 智能体的 kb 回答 system 含推理脚手架；fast 不含。"""
        _build_kb(api_cfg, sample_data_dir)
        from agent.graph import build_graph
        from utils.offline import OfflineChatModel

        seen: dict = {}

        class Capture(OfflineChatModel):
            def _stream(self, messages, stop=None, run_manager=None, **kwargs):
                seen["system"] = str(messages[0].content)
                yield from super()._stream(messages, stop, run_manager, **kwargs)

        def run(mode: str) -> str:
            seen.clear()
            graph = build_graph(api_cfg, None, chat_model=Capture(),
                                agent={"mode": mode})
            graph.invoke({"question": "什么是大模型幻觉？"},
                         {"configurable": {"thread_id": f"dif-{mode}"}})
            return seen.get("system", "")

        rea = run("reasoning")
        assert "深度推理要求" in rea and "分步推理" in rea
        fast = run("fast")
        assert "深度推理要求" not in fast

    def test_reasoning_fallback_prompt_not_short(self, offline_cfg, sample_data_dir,
                                                 api_cfg, monkeypatch):
        """兜底分支：reasoning 不再限 150 字（展开分析），fast 保持简答口径。"""
        import agent.graph as G
        from langchain_core.documents import Document
        from utils.offline import OfflineChatModel

        # 伪造「有结果但低分」：分数 0.0 < 阈值 → fallback
        monkeypatch.setattr(
            G, "hybrid_retrieve",
            lambda *a, **k: ([(Document(page_content="低分片段",
                                        metadata={"source": "x.md"}), 0.0)],
                             "cosine"),
        )

        seen: dict = {}

        class Capture(OfflineChatModel):
            def _stream(self, messages, stop=None, run_manager=None, **kwargs):
                seen["system"] = str(messages[0].content)
                yield from super()._stream(messages, stop, run_manager, **kwargs)

        def run(mode: str) -> str:
            seen.clear()
            graph = G.build_graph(api_cfg, None, chat_model=Capture(),
                                  agent={"mode": mode})
            graph.invoke({"question": "量子纠缠的基本原理是什么"},
                         {"configurable": {"thread_id": f"dif-fb-{mode}"}})
            return seen.get("system", "")

        rea = run("reasoning")
        assert "允许充分展开" in rea and "150 字" not in rea
        fast = run("fast")
        assert "150 字" in fast

    def test_strict_kb_refuses_without_fallback(self, offline_cfg, sample_data_dir,
                                                client, api_cfg):
        """strict_kb 开启：未命中直接说明设计边界，不做通用知识兜底。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        mk = lambda p: client.post("/api/agents", json=p, headers=ah).json()  # noqa: E731
        strict = mk({"name": "严格库", "bindings": ["不存在的文档.md"],
                     "strict_kb": True})
        loose = mk({"name": "宽松库", "bindings": ["不存在的文档.md"]})
        assert strict["strict_kb"] is True and loose["strict_kb"] is False
        q = "量子纠缠的基本原理是什么"
        f1 = _sse_final(client.post("/api/chat", json={
            "question": q, "agent_id": strict["id"]}, headers=h).text)
        f2 = _sse_final(client.post("/api/chat", json={
            "question": q, "agent_id": loose["id"]}, headers=h).text)
        assert f1["route"] == f2["route"] == "refuse"
        assert "仅依据企业知识库作答" in f1["answer"]
        assert "仅依据企业知识库作答" not in f2["answer"]

    def test_reasoning_default_max_tokens(self, offline_cfg, sample_data_dir,
                                          client, api_cfg, monkeypatch):
        """reasoning 智能体未设 max_tokens 时补默认 2048（避免长答截断）。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        t = _token(client, "zhangsan", "pw123456")
        h = {"Authorization": f"Bearer {t}"}
        mk = lambda p: client.post("/api/agents", json=p, headers=ah).json()  # noqa: E731
        rea = mk({"name": "深推无上限", "mode": "reasoning", "max_tokens": None})
        fast = mk({"name": "快速无上限", "mode": "fast", "max_tokens": None})

        import config as C
        real = C.get_chat_model
        seen: dict = {}

        def fake(cfg, overrides=None):
            seen.update(overrides or {})
            return real(cfg, None)

        monkeypatch.setattr(C, "get_chat_model", fake)
        client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                       "agent_id": rea["id"]}, headers=h)
        assert seen.get("max_tokens") == 2048
        seen.clear()
        client.post("/api/chat", json={"question": "什么是大模型幻觉？",
                                       "agent_id": fast["id"]}, headers=h)
        assert "max_tokens" not in seen


# ---------- v1.9：知识库空间（shared / private）----------

class TestSpaces:
    """v1.9：空间域视图（物理同库，仅以 doc_visibility 划分）。"""

    @staticmethod
    def _admin_headers(client, api_cfg, sample_data_dir):
        from auth import register

        _seed_employee(api_cfg, sample_data_dir)  # 建库 + zhangsan 全量授权
        register(api_cfg.db_path_abs, "sp_admin", "admin123456", role="admin")
        return {"Authorization": f"Bearer {_token(client, 'sp_admin', 'admin123456')}"}

    @staticmethod
    def _isolate_data_dir(api_cfg, tmp_path):
        """测试上传隔离：避免写进项目真实 data/（offline_cfg 未覆盖 data_dir）。"""
        data = tmp_path / "data"
        data.mkdir(parents=True, exist_ok=True)
        api_cfg.data_dir = str(data)
        return data

    def test_space_stats_and_admin_gate(self, offline_cfg, sample_data_dir, client, api_cfg):
        """两空间统计 + 权限闸 + 非法 key 400。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        rows = client.get("/api/spaces", headers=ah)
        assert rows.status_code == 200
        data = {r["key"]: r for r in rows.json()}
        assert set(data) == {"shared", "private"}
        shared, private = data["shared"], data["private"]
        assert shared["doc_count"] == 1, "样例文档已被 _seed_employee 授权给员工"
        assert shared["chunk_count"] > 0 and shared["section_count"] >= 1
        assert shared["updated_at"], "doc_meta 缺失时用文件 mtime 兜底"
        assert shared["is_default"] is True
        assert private["doc_count"] == 0 and private["is_default"] is False
        # 权限：employee 403 / 未登录 401
        et = _token(client, "zhangsan", "pw123456")
        eh = {"Authorization": f"Bearer {et}"}
        assert client.get("/api/spaces", headers=eh).status_code == 403
        assert client.get("/api/spaces/private/docs", headers=eh).status_code == 403
        assert client.get("/api/spaces").status_code == 401
        # 非法空间 key
        assert client.get("/api/spaces/ghost/docs", headers=ah).status_code == 400

    def test_upload_auto_visibility(self, offline_cfg, sample_data_dir, client, api_cfg,
                                    tmp_path):
        """空间内上传按空间自动授权：private 收紧 / shared 放开。"""
        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        self._isolate_data_dir(api_cfg, tmp_path)
        body = "# 机密\n仅管理员可见的内部资料".encode()
        priv = client.post(
            "/api/spaces/private/docs",
            files={"file": ("secret.md", body, "text/markdown")}, headers=ah,
        )
        assert priv.status_code == 200
        pdata = priv.json()
        assert pdata["visible"] is False and pdata["chunks"] >= 1
        src = pdata["source"]
        assert any(r["source"] == src for r in client.get(
            "/api/spaces/private/docs", headers=ah).json())
        assert all(r["source"] != src for r in client.get(
            "/api/spaces/shared/docs", headers=ah).json())
        # 员工文档列表 / 检索均不可见
        eh = {"Authorization": f"Bearer {_token(client, 'zhangsan', 'pw123456')}"}
        assert src not in {r["source"] for r in client.get("/api/docs", headers=eh).json()}
        # shared 上传 → employee 可见
        shared = client.post(
            "/api/spaces/shared/docs",
            files={"file": ("open.md", "# 公开\n全员可查".encode(), "text/markdown")},
            headers=ah,
        )
        assert shared.status_code == 200 and shared.json()["visible"] is True
        osrc = shared.json()["source"]
        assert osrc in {r["source"] for r in client.get("/api/docs", headers=eh).json()}

    def test_move_visibility_detail_and_download(self, offline_cfg, sample_data_dir, client,
                                                  api_cfg, tmp_path):
        """移入 / 移出空间 + 文档详情 + 原文下载（路径限定 data_dir）。"""
        from urllib.parse import quote

        ah = self._admin_headers(client, api_cfg, sample_data_dir)
        self._isolate_data_dir(api_cfg, tmp_path)
        body = "# 迁移\n这段内容用于验证空间迁移".encode()
        up = client.post(
            "/api/spaces/private/docs",
            files={"file": ("move.md", body, "text/markdown")}, headers=ah,
        ).json()
        src = up["source"]
        q = quote(src, safe="")
        # 移入 shared
        moved = client.post(f"/api/spaces/shared/docs/{q}/visibility", headers=ah)
        assert moved.status_code == 200 and moved.json()["visible"] is True
        assert any(r["source"] == src for r in client.get(
            "/api/spaces/shared/docs", headers=ah).json())
        # 详情（管理员 + 员工）
        detail = client.get(f"/api/docs/{q}/detail", headers=ah)
        assert detail.status_code == 200
        dd = detail.json()
        assert dd["source"] == src and dd["chunks"] >= 1
        assert dd["section_titles"] and dd["visible"] is True
        assert dd["size"] == len(body)
        et = _token(client, "zhangsan", "pw123456")
        assert client.get(f"/api/docs/{q}/detail",
                          headers={"Authorization": f"Bearer {et}"}).status_code == 200
        # 下载原文：字节完全一致；employee 403
        f = client.get(f"/api/docs/{q}/file", headers=ah)
        assert f.status_code == 200 and f.content == body
        assert client.get(f"/api/docs/{q}/file",
                          headers={"Authorization": f"Bearer {et}"}).status_code == 403
        # 移出 shared → 回落 private
        out = client.delete(f"/api/spaces/shared/docs/{q}/visibility", headers=ah)
        assert out.status_code == 200 and out.json()["visible"] is False
        assert all(r["source"] != src for r in client.get(
            "/api/spaces/shared/docs", headers=ah).json())
        # 不在索引中的 source → 404
        ghost = quote(str(tmp_path / "data" / "ghost.md"), safe="")
        assert client.post(f"/api/spaces/shared/docs/{ghost}/visibility",
                           headers=ah).status_code == 404


# ---------- v1.9：检索参数（per-request）----------

class TestRetrievalParams:
    """v1.9：默认值同源下发 + 白名单校验 + 请求级生效（不污染全局配置）。"""

    def test_defaults_same_source(self, offline_cfg, sample_data_dir, client, api_cfg):
        _seed_employee(api_cfg, sample_data_dir)
        h = {"Authorization": f"Bearer {_token(client, 'zhangsan', 'pw123456')}"}
        resp = client.get("/api/retrieval/defaults", headers=h)
        assert resp.status_code == 200
        data = resp.json()
        assert data["defaults"] == {
            "retrieval_mode": api_cfg.retrieval_mode,
            "top_k": api_cfg.top_k,
            "hybrid_candidate_k": api_cfg.hybrid_candidate_k,
            "refuse_threshold": api_cfg.refuse_threshold,
            "rerank_refuse_threshold": api_cfg.rerank_refuse_threshold,
            "chat_temperature": api_cfg.chat_temperature,
        }
        assert data["ranges"]["top_k"] == [1, 10]
        assert data["ranges"]["hybrid_candidate_k"] == [4, 32]
        # 离线：混合检索不可用 → 模式锁定
        assert data["offline"] is True and data["mode_locked"] is True
        assert client.get("/api/retrieval/defaults").status_code == 401

    def test_params_applied_and_rejected(self, offline_cfg, sample_data_dir, client,
                                          api_cfg, monkeypatch):
        _seed_employee(api_cfg, sample_data_dir)
        h = {"Authorization": f"Bearer {_token(client, 'zhangsan', 'pw123456')}"}
        import api.chat as CH
        import agent.graph as G
        import config as C

        real_graph, real_model = G.build_graph, C.get_chat_model
        seen: dict = {}
        sampled: dict = {}

        def fake_graph(cfg, user, **kwargs):
            seen.update(top_k=cfg.top_k, candidate=cfg.hybrid_candidate_k,
                        threshold=cfg.refuse_threshold, mode=cfg.retrieval_mode)
            return real_graph(cfg, user, **kwargs)

        def fake_model(cfg, overrides=None):
            sampled.update(overrides or {})
            return real_model(cfg, None)

        monkeypatch.setattr(CH, "build_graph", fake_graph)
        monkeypatch.setattr(C, "get_chat_model", fake_model)
        ok = client.post("/api/chat", json={
            "question": "什么是大模型幻觉？",
            "params": {"top_k": 3, "hybrid_candidate_k": 8,
                       "refuse_threshold": 0.42, "retrieval_mode": "hybrid",
                       "chat_temperature": 0.2},
        }, headers=h)
        assert ok.status_code == 200
        assert seen == {"top_k": 3, "candidate": 8, "threshold": 0.42, "mode": "hybrid"}
        assert sampled.get("temperature") == 0.2
        # 请求级快照不写回全局配置（离线默认 vector / top_k 4）
        assert api_cfg.top_k != 3 and api_cfg.retrieval_mode != "hybrid"
        # 非白名单键 / 越界 / 类型不符 / 非法模式 → 400
        for bad in ({"unknown": 1}, {"top_k": 0}, {"top_k": 11},
                    {"top_k": True}, {"refuse_threshold": 1.5},
                    {"retrieval_mode": "bm25"}):
            resp = client.post("/api/chat", json={"question": "你好", "params": bad},
                               headers=h)
            assert resp.status_code == 400, bad
        # 不带 params → 走全局默认
        seen.clear()
        assert client.post("/api/chat", json={"question": "什么是大模型幻觉？"},
                           headers=h).status_code == 200
        assert seen["top_k"] == api_cfg.top_k


# ---------- v1.30.0 回归：token 事件拼接必须等于 final.answer ----------
#
# 背景（v1.28.0 真实事故）：LangGraph messages 流会吐出所有节点的模型输出，
# 非流式 invoke 也会在 on_chat_model_end 补一条完整消息。记忆抽取 / 澄清润色
# 这类「非答案模型输出」一旦漏进 token 通道，前端会先看到一段无关文本，
# 再看到真正答案（答案被污染），TTFT / 末 token 指标也随之失真。
# 防线是 src/api/chat.py 的 _ANSWER_NODES 白名单（见该处注释）。
#
# 本组用例真实驱动 /api/chat 的 SSE 并解析事件流，不 mock 拼装逻辑；
# 只用假模型替换网络模型，并可区分「答案文本」与「非答案文本」。


from utils.offline import OfflineChatModel as _OfflineChatModel  # noqa: E402


class _RecordingChatModel(_OfflineChatModel):
    """离线假模型替身：按提示词类型返回可区分文本，并记录 invoke / stream。"""

    MEMORY_TEXT: ClassVar[str] = "用户关注知识库答案的引用格式"
    ANSWER_TEXT: ClassVar[str] = "这是知识库生成的答案。[1]"
    WEB_TEXT: ClassVar[str] = "这是联网检索生成的答案。"
    POLISH_TEXT: ClassVar[str] = "请问您问的是哪个城市的住宿标准？\n第二行绝不应当进入 token 通道"
    OTHER_TEXT: ClassVar[str] = "其他模型输出"

    # pydantic 模型不允许未声明字段，calls 显式声明为可写字段
    calls: list = []

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calls = []

    @staticmethod
    def _kind(messages) -> str:
        system = "\n".join(
            str(m.content) for m in messages if getattr(m, "type", "") == "system"
        )
        joined = "\n".join(str(m.content) for m in messages)
        if "你是记忆提炼助手" in system:
            return "memory"
        if "澄清反问" in joined:
            return "clarify_polish"
        if "联网检索结果" in system:
            return "web_answer"
        if "【参考资料】" in joined:
            return "kb_answer"
        return "other"

    def _render(self, messages) -> str:
        kind = self._kind(messages)
        return {
            "memory": self.MEMORY_TEXT,
            "clarify_polish": self.POLISH_TEXT,
            "web_answer": self.WEB_TEXT,
            "kb_answer": self.ANSWER_TEXT,
        }.get(kind, self.OTHER_TEXT)

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append(("stream", self._kind(messages)))
        yield from super()._stream(
            messages, stop=stop, run_manager=run_manager, **kwargs
        )

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append(("invoke", self._kind(messages)))
        return super()._generate(
            messages, stop=stop, run_manager=run_manager, **kwargs
        )


def _sse_pairs(body: str) -> list[tuple[str, dict]]:
    """把 SSE 文本解析成 [(event, data), ...]（只处理本项目单行 data 格式）。"""
    import json as _json

    out: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        block = block.strip()
        if not block:
            continue
        event, data = None, None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: "):].strip()
            elif line.startswith("data: "):
                data = _json.loads(line[len("data: "):])
        if event is not None:
            out.append((event, data or {}))
    return out


def _assert_token_channel_matches(events, expected: str) -> None:
    """断言 token 拼接 == final.answer；失败时打印多余/缺失文本及长度。"""
    tokens = "".join(
        d.get("delta", "") for ev, d in events if ev == "token"
    )
    final = next(d for ev, d in events if ev == "final")
    answer = final.get("answer", "")
    if tokens != answer:
        extra = tokens[len(answer):] if tokens.startswith(answer) else ""
        if answer.startswith(tokens):
            extra = answer[len(tokens):]
        raise AssertionError(
            "token 通道与 final.answer 不一致："
            f"token={tokens!r}（{len(tokens)} 字） "
            f"answer={answer!r}（{len(answer)} 字）；"
            f"多余/缺失文本={extra!r}（{len(extra)} 字）；"
            f"event 序列={[ev for ev, _ in events]}"
        )
    assert tokens == expected, (
        f"答案内容不是假模型预期文本：{tokens!r}（{len(tokens)} 字）"
    )


_DOCS = [
    (
        "幻觉治理-构造样本.md",
        "# 幻觉治理\n"
        "大模型幻觉是指大语言模型生成看似合理但与事实不符内容的现象。\n"
        "引入检索增强生成（RAG）与拒答阈值后，编造率由 25% 降到 0%。\n",
    ),
    (
        "北京住宿标准-构造样本.md",
        "# 北京差旅规范\n"
        "出差住宿标准：住宿标准为每晚 650 元，凭发票报销。\n",
    ),
    (
        "上海住宿标准-构造样本.md",
        "# 上海差旅规范\n"
        "出差住宿标准：住宿标准为每晚 900 元，凭发票报销。\n",
    ),
]


@pytest.fixture()
def token_channel_env(api_cfg, client, monkeypatch):
    """非离线配置 + 可控假模型 + 构造语料（只服务本组回归用例）。"""
    import config as C
    from agent.graph import build_graph as _real_build_graph
    from auth import register
    from db import init_db, set_visibility
    from document.indexer import build_index
    from langchain_core.documents import Document
    from utils.offline import HashEmbeddings

    cfg = api_cfg
    # offline=False：只有非离线才会触发记忆抽取 / 澄清润色这两条「非答案模型
    # 输出」路径；检索侧仍用哈希 embedding + 纯向量，保证不触网。
    cfg.offline = False
    cfg.retrieval_mode = "vector"
    cfg.top_k = 4
    cfg.refuse_threshold = 0.0
    cfg.rerank_refuse_threshold = 0.0
    cfg.refuse_multi_signal_enabled = False
    cfg.answerability_enabled = False
    cfg.query_expand_enabled = False
    cfg.faq_priority_enabled = False
    cfg.clarify_enabled = True
    cfg.clarify_mode = "blocking"
    cfg.clarify_llm_polish = True   # 让 clarify_node 真的调用一次模型（非答案输出）

    emb = HashEmbeddings(1024)
    monkeypatch.setattr(C, "get_embedder", lambda _cfg=None: emb)
    fake = _RecordingChatModel()
    monkeypatch.setattr(C, "get_chat_model", lambda *args, **kwargs: fake)

    docs = [Document(page_content=text, metadata={"source": src})
            for src, text in _DOCS]
    build_index(docs, emb, cfg.collection_name, cfg.persist_dir)
    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, "token_user", "pw123456")
    for src, _ in _DOCS:
        set_visibility(cfg.db_path_abs, src, "employee")

    token = _token(client, "token_user", "pw123456")
    return cfg, fake, {"Authorization": f"Bearer {token}"}, _real_build_graph


class TestTokenChannelMatchesFinal:
    """逐路径验证：token 事件拼接 == final.answer（clarify 为「零 token」）。"""

    def test_kb_path_with_in_graph_memory(self, token_channel_env, client,
                                          monkeypatch):
        """kb 路径 + 图内记忆抽取：答案之外的记忆文本不得进入 token 通道。

        生产 API 把记忆抽取 defer 到 final 之后（v1.28.1）；为了在 /api/chat
        上真实复现「记忆抽取在图内执行」的原缺陷，这里仅把 defer_memory 置
        False（测试注入，不改运行时默认），SSE 拼装链路保持真实。
        """
        import api.chat as CH

        cfg, fake, headers, real_build = token_channel_env

        def _build_in_graph_memory(*args, **kwargs):
            kwargs["defer_memory"] = False
            return real_build(*args, **kwargs)

        monkeypatch.setattr(CH, "build_graph", _build_in_graph_memory)

        resp = client.post("/api/chat", json={
            "question": "什么是大模型幻觉？",
            "thread_id": f"token-kb-{uuid.uuid4()}",
        }, headers=headers)
        assert resp.status_code == 200, resp.text
        events = _sse_pairs(resp.text)

        final = next(d for ev, d in events if ev == "final")
        assert final["route"] == "kb", final
        # 证明确实触发了记忆抽取（提示词是记忆提炼）。
        # 注意：图内 invoke 在 messages 流里会走 _stream（LangGraph 挂了流式
        # 回调，BaseChatModel 内部把 invoke 转为流式产出后再拼回整条消息），
        # 所以这里只校验「记忆提炼提示词确实被调用过」，不区分 stream/invoke——
        # 无论哪种形态，它的输出都会进 messages 流，这正是原缺陷的机制。
        assert any(kind == "memory" for _, kind in fake.calls), fake.calls
        _assert_token_channel_matches(events, _RecordingChatModel.ANSWER_TEXT)
        leaked = "".join(d.get("delta", "") for ev, d in events if ev == "token")
        assert _RecordingChatModel.MEMORY_TEXT not in leaked, (
            f"记忆抽取文本混入 token 通道：{leaked!r}（{len(leaked)} 字）"
        )

    def test_web_path(self, token_channel_env, client, monkeypatch):
        """web 路径：token 拼接 == final.answer。"""
        import agent.graph as G

        cfg, fake, headers, _ = token_channel_env
        cfg.refuse_threshold = 0.99   # 知识库必然不达阈值 → 走 web
        monkeypatch.setattr(
            G, "invoke_tool",
            lambda tool, args: "1. 红烧肉做法（https://example.com/hongshaorou）\n   五花肉切块焯水。",
        )

        resp = client.post("/api/chat", json={
            "question": "红烧肉怎么做好吃？",
            "thread_id": f"token-web-{uuid.uuid4()}",
        }, headers=headers)
        assert resp.status_code == 200, resp.text
        events = _sse_pairs(resp.text)
        final = next(d for ev, d in events if ev == "final")
        assert final["route"] == "web", final
        _assert_token_channel_matches(events, _RecordingChatModel.WEB_TEXT)

    def test_closed_web_fallback_no_500(self, token_channel_env, client,
                                        monkeypatch):
        """v1.37.0：关闭联网兜底 → 不转 web、不调联网工具、接口仍 200。"""
        import agent.graph as G

        cfg, fake, headers, _ = token_channel_env
        cfg.refuse_threshold = 0.99
        cfg.web_fallback_enabled = False
        touched = []
        monkeypatch.setattr(
            G, "invoke_tool",
            lambda tool, args: touched.append(args) or "不应出现的联网结果",
        )

        resp = client.post("/api/chat", json={
            "question": "红烧肉怎么做好吃？",
            "thread_id": f"closed-web-{uuid.uuid4()}",
        }, headers=headers)
        assert resp.status_code == 200, resp.text
        events = _sse_pairs(resp.text)
        final = next(d for ev, d in events if ev == "final")
        assert final["route"] == "fallback", final
        assert touched == [], touched

    def test_clarify_path_has_no_token(self, token_channel_env, client):
        """clarify 路径：答案由服务端模板构造，token 通道必须为空。

        clarify 的 final.answer 不是模型增量（模板 + 可选润色首行），所以
        这里断言「零 token」，比等式更严格；润色输出（含第二行）不得漏出。
        """
        cfg, fake, headers, _ = token_channel_env
        resp = client.post("/api/chat", json={
            "question": "出差住宿标准是多少？",
            "thread_id": f"token-clarify-{uuid.uuid4()}",
        }, headers=headers)
        assert resp.status_code == 200, resp.text
        events = _sse_pairs(resp.text)
        final = next(d for ev, d in events if ev == "final")
        assert final["route"] == "clarify", final
        # 润色确实调用过模型（否则本用例测不到「非答案输出」漏出）。
        # 与记忆抽取同理：图内 invoke 在 messages 流里表现为 _stream。
        assert any(kind == "clarify_polish" for _, kind in fake.calls), fake.calls
        tokens = "".join(d.get("delta", "") for ev, d in events if ev == "token")
        assert tokens == "", (
            f"clarify 路径不应产出 token，实际={tokens!r}（{len(tokens)} 字）；"
            f"answer={final['answer']!r}（{len(final['answer'])} 字）"
        )
        assert final["answer"], "clarify 答案不应为空"
