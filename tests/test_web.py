"""Web 表示层测试（FR-030~033，v0.5.0，全离线）。

覆盖（测试用例说明书 §1.7 TC-035~038）：
- bootstrap 纯函数：citeify 引用角标 / refcard_html 引用卡（FR-032）
- stream_answer 端到端流式（FR-030/011，离线假模型）
- 页面 AppTest：登录 / 注册（FR-027）、文档管理 admin 守卫（FR-028/031）、
  会话列表（FR-033）

遵循经验仓库 StreamlitAppTest 三坑：AppTest.from_file 传绝对路径（坑 3）、
widget 用 key= 定位、monkeypatch bootstrap.load_config 注入离线临时路径（坑 4）。
"""

import sys
import uuid
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from streamlit.testing.v1 import AppTest  # noqa: E402

WEB = SRC / "web"
LOGIN_PAGE = str(WEB / "pages" / "login.py")
CHAT_PAGE = str(WEB / "pages" / "chat.py")
SESSIONS_PAGE = str(WEB / "pages" / "sessions.py")
# 管理端四页（v0.5.2：文档管理迁至 pages/admin/）
ADMIN_DOCS_PAGE = str(WEB / "pages" / "admin" / "docs.py")
ADMIN_USERS_PAGE = str(WEB / "pages" / "admin" / "users.py")
ADMIN_SPACES_PAGE = str(WEB / "pages" / "admin" / "spaces.py")
ADMIN_LOGS_PAGE = str(WEB / "pages" / "admin" / "logs.py")


@pytest.fixture
def patched(offline_cfg, monkeypatch):
    """monkeypatch bootstrap.load_config → 离线 + 临时路径（经验仓库坑 4）。"""
    import web.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, "load_config", lambda: offline_cfg)
    return offline_cfg


def _build_kb(cfg, sample_data_dir):
    """样例文档建入临时向量库（离线假 embedding，FR-038）。"""
    from config import get_embedder
    from document.indexer import build_index
    from document.loader import load_document
    from document.splitter import build_splitter, split_documents

    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    build_index(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir)


def _authorized_employee(cfg, sample_data_dir):
    """建库 + 注册 employee 并授权全部文档，返回 user dict。"""
    from auth import register
    from config import get_embedder
    from db import init_db, set_visibility
    from document.indexer import list_sources

    _build_kb(cfg, sample_data_dir)
    init_db(cfg.db_path_abs)
    user = register(cfg.db_path_abs, "zhangsan", "pw123456")
    for src in [
        r["source"]
        for r in list_sources(cfg.collection_name, cfg.persist_dir, get_embedder(cfg))
    ]:
        set_visibility(cfg.db_path_abs, src, "employee")
    return user


# ---------- bootstrap 纯函数（FR-032） ----------

class TestCiteify:

    def test_citeify_clickable(self):
        from web.bootstrap import citeify
        html = citeify("试用期不超过六个月[1]。")
        assert '<a href="#ref-1">[1]</a>' in html

    def test_refcard_html_anchor_and_source(self):
        from web.bootstrap import refcard_html
        html = refcard_html({"no": 2, "source": "/a/b/员工手册.md", "section": "第3条"})
        assert 'id="ref-2"' in html
        assert "员工手册.md" in html
        assert "第3条" in html


# ---------- stream_answer 端到端（FR-030/011，离线） ----------

class TestStreamAnswer:

    def test_kb_answer_streams_with_citations(self, offline_cfg, sample_data_dir):
        from agent.graph import build_graph
        from web.bootstrap import stream_answer

        user = _authorized_employee(offline_cfg, sample_data_dir)
        graph = build_graph(offline_cfg, user)
        gen, final = stream_answer(graph, "什么是大模型幻觉？", str(uuid.uuid4()))
        text = "".join(gen)
        assert final["route"] == "kb"
        assert text or final.get("answer"), "流式或终态至少其一有回答"
        assert "[1]" in (text or final.get("answer", ""))

    def test_refuse_route_no_citations(self, offline_cfg, sample_data_dir):
        from agent.graph import build_graph
        from web.bootstrap import stream_answer

        user = _authorized_employee(offline_cfg, sample_data_dir)
        graph = build_graph(offline_cfg, user)
        gen, final = stream_answer(graph, "红烧肉怎么做才好吃？", str(uuid.uuid4()))
        "".join(gen)
        assert final["route"] == "refuse"
        assert final["answer"]  # 拒答文案


# ---------- 页面 AppTest（登录 / 注册，JWT 认证 v0.5.1） ----------

class TestLoginPage:

    def test_login_success(self, offline_cfg, sample_data_dir, patched):
        _authorized_employee(offline_cfg, sample_data_dir)  # 建库 + 注册 zhangsan
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="login_name").set_value("zhangsan")
        at.text_input(key="login_pwd").set_value("pw123456")
        at.run()
        at.button(key="login_submit").click().run()
        # JWT：登录成功签发令牌（不存 user dict），可无状态还原登录态
        token = at.session_state["jwt_token"]
        assert token
        from web.auth_jwt import verify_token
        assert verify_token(token)["username"] == "zhangsan"
        assert "user" not in at.session_state

    def test_login_wrong_password(self, offline_cfg, sample_data_dir, patched):
        _authorized_employee(offline_cfg, sample_data_dir)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="login_name").set_value("zhangsan")
        at.text_input(key="login_pwd").set_value("wrong")
        at.run()
        at.button(key="login_submit").click().run()
        assert "jwt_token" not in at.session_state
        # v0.6.0：错误提示改为顶部提示条（design.alert），不再是 st.error
        assert any("密码" in m.value for m in at.markdown)

    def test_register_new_user(self, offline_cfg, sample_data_dir, patched):
        """注册：v0.6.0 需确认密码；新用户角色固定 employee（前端不开放自选）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_name").set_value("newbie")
        at.text_input(key="reg_pwd").set_value("pw123456")
        at.text_input(key="reg_pwd2").set_value("pw123456")
        at.run()
        at.button(key="reg_submit").click().run()
        token = at.session_state["jwt_token"]
        assert token  # 注册即登录：签发 JWT
        from web.auth_jwt import verify_token
        user = verify_token(token)
        assert user["username"] == "newbie"
        assert user["role"] == "employee"

    def test_register_password_mismatch(self, offline_cfg, sample_data_dir, patched):
        """两次密码不一致 → 前端校验拦截，不建用户。"""
        from db import init_db, get_user_by_username
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_name").set_value("mismatch")
        at.text_input(key="reg_pwd").set_value("pw123456")
        at.text_input(key="reg_pwd2").set_value("pw654321")
        at.run()
        at.button(key="reg_submit").click().run()
        assert "jwt_token" not in at.session_state
        assert any("不一致" in m.value for m in at.markdown)
        assert get_user_by_username(offline_cfg.db_path_abs, "mismatch") is None

    def test_register_no_role_selector(self, offline_cfg, sample_data_dir, patched):
        """【安全】注册页不得提供角色自选控件（RBAC 前端失控 = 提权漏洞）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        # 页面上不应存在任何 selectbox（角色下拉框已被移除）
        assert len(at.selectbox) == 0, "注册页仍存在角色选择下拉框（安全漏洞）"


# ---------- JWT 令牌认证（v0.5.1，FR-027 Web 化） ----------

class TestJwtAuth:

    def test_create_and_verify(self):
        from web.auth_jwt import create_token, verify_token
        user = {"id": 7, "username": "boss", "role": "admin"}
        token = create_token(user)
        assert verify_token(token) == user

    def test_expired_token_rejected(self):
        import jwt as pyjwt
        from datetime import datetime, timedelta, timezone
        from web.auth_jwt import verify_token

        now = datetime.now(timezone.utc)
        payload = {
            "sub": "1", "username": "u", "role": "employee",
            "iat": int(now.timestamp()),
            "exp": now - timedelta(hours=1),  # 已过期
        }
        expired = pyjwt.encode(
            payload, "zhiku-jwt-dev-secret-0123456789abcdef", algorithm="HS256"
        )
        assert verify_token(expired) is None

    def test_tampered_token_rejected(self):
        from web.auth_jwt import create_token, verify_token
        token = create_token({"id": 1, "username": "u", "role": "employee"})
        tampered = token[:-6] + ("XXXXXX" if not token.endswith("XXXXXX") else "YYYYYY")
        assert verify_token(tampered) is None

    def test_wrong_secret_rejected(self):
        from web.auth_jwt import create_token, verify_token
        # 用其他密钥签发 → 默认密钥校验必拒（签名不符）
        token = create_token(
            {"id": 1, "username": "u", "role": "employee"},
            secret="another-secret-0123456789abcdefghij",
        )
        assert verify_token(token) is None


# ---------- 页面 AppTest（守卫 / 权限 / 会话） ----------

class TestPageGuards:

    def test_chat_requires_login(self, offline_cfg, sample_data_dir, patched):
        """未登录访问问答页 → switch_or_stop 兜底 stop（不抛未捕获异常）。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.run()
        assert not at.exception, f"未登录守卫应正常停止，实际异常：{at.exception}"

    def test_docs_admin_only(self, offline_cfg, sample_data_dir, patched):
        """employee 访问文档管理 → 权限不足提示（FR-028）。"""
        from db import init_db
        from web.auth_jwt import create_token
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        # JWT：注入 employee 令牌（无状态校验还原 user），访问管理端被拒
        at.session_state["jwt_token"] = create_token(
            {"id": 2, "username": "zhangsan", "role": "employee"}
        )
        at.run()
        assert any("权限不足" in e.value for e in at.error)
