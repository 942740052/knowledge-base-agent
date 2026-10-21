"""v0.6.0 企业级改版测试（浅色主题 / 设计系统 / 统一导航 / 安全修复 / 会话管理）。

覆盖（测试用例说明书 §1.10 TC-046~TC-056）：
- 设计系统 design.py：令牌、文件类型、权限标签、提示条、统计卡
- 主题 theme.py：默认浅色 + 调色板同步
- 统一导航 nav.py：分组结构 + employee 不可见管理区
- 【安全】注册页无角色自选（RBAC 前端失控 = 提权漏洞）
- 会话管理 db.py：重命名 / 删除 / 置顶
- 登录页：校验 + 错误提示 + 记住用户名

全离线，不依赖网络与外部 API。
"""

import sys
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


@pytest.fixture
def patched(offline_cfg, monkeypatch):
    """monkeypatch bootstrap.load_config → 离线 + 临时路径。"""
    import web.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, "load_config", lambda: offline_cfg)
    return offline_cfg


# ---------- 设计系统 design.py（TC-046~048） ----------

class TestDesignSystem:

    def test_theme_default_is_light(self):
        """v0.6.0：默认浅色（规格 §一 P0-3 统一浅色主题）。"""
        from web.theme import DEFAULT_THEME
        assert DEFAULT_THEME == "light"

    def test_light_palette_values(self):
        """浅色主题令牌（v0.7.0：灰阶 + 翡翠绿）。"""
        from web.theme import THEMES
        t = THEMES["light"]
        assert t["bg"] == "#F8FAFC"
        assert t["panel"] == "#FFFFFF"
        assert t["panel2"] == "#F1F5F9"
        assert t["border2"] == "#CBD5E1"
        assert t["text2"] == "#64748B"
        assert t["text"] == "#1E293B"
        assert t["green"] == "#10B981"

    def test_dark_palette_still_available(self):
        """深色保留为可切换的备选主题。"""
        from web.theme import THEMES
        assert "dark" in THEMES
        assert THEMES["dark"]["bg"] == "#0F172A"
        assert THEMES["dark"]["green"] == "#10B981"

    def test_struct_tokens_registered(self):
        """v0.7.0 结构令牌：圆角 8/6/4 + 三级阴影 + 字体栈 + 尺寸。"""
        from web.theme import palette_css
        css = palette_css("light")
        assert "--radius-card:8px" in css
        assert "--radius-comp:6px" in css
        assert "--radius-tag:4px" in css
        assert "--shadow-1:0 1px 3px 0 rgba(0,0,0,.08)" in css
        assert "--shadow-2:0 4px 12px 0 rgba(0,0,0,.10)" in css
        assert "--shadow-3:0 20px 48px 0 rgba(0,0,0,.18)" in css
        assert "Inter" in css
        assert "--topbar-h:48px" in css
        assert "--sidebar-w:240px" in css

    def test_file_type_meta(self):
        """文件类型 → (图标, 展示名, 颜色)。"""
        from web.design import file_type_meta
        assert file_type_meta("md")[1] == "Markdown"
        assert file_type_meta("docx")[1] == "Word"
        assert file_type_meta("pdf")[1] == "PDF"
        assert file_type_meta("txt")[1] == "纯文本"
        assert file_type_meta("unknown")[1] == "UNKNOWN"

    def test_permission_tag_semantics(self):
        """文档权限标签：employee 可见 / 仅管理员（规格 §三 P0-1）。"""
        from web.design import file_permission_tag
        assert "employee" in file_permission_tag(True)
        assert "仅管理员" in file_permission_tag(False)

    def test_alert_and_stat_card(self):
        from web.design import alert, stat_card
        a = alert("出错了", "error")
        assert "alert-error" in a and "出错了" in a
        s = stat_card("总文档数", 12, "份", "含全部类型")
        assert "总文档数" in s and "12" in s and "份" in s

    def test_esc_escapes_html(self):
        from web.design import esc
        assert "<script>" not in esc("<script>alert(1)</script>")
        assert "&lt;" in esc("<b>")


# ---------- 统一导航 nav.py（TC-049~050） ----------

class TestUnifiedNav:

    def test_nav_groups_defined(self):
        """导航分组：问答区（问答/会话列表）+ 管理区（管理端四页）。"""
        from web.nav import NAV_ITEMS
        groups = {g for _, _, _, _, g in NAV_ITEMS}
        assert groups == {"问答区", "管理区"}
        labels = [lb for _, lb, _, _, _ in NAV_ITEMS]
        assert "问答" in labels and "会话列表" in labels
        for admin in ["文档管理", "用户与权限", "知识库空间", "运行日志"]:
            assert admin in labels

    def test_admin_keys_match_pages(self):
        """管理区四项与已注册的四个管理端页面一致。"""
        from web.nav import ADMIN_KEYS
        assert ADMIN_KEYS == {
            "admin_docs", "admin_users", "admin_spaces", "admin_logs"
        }

    def test_employee_chat_page_no_admin_entry(self):
        """employee 在问答端看不到管理端入口（FR-028）。"""
        from db import init_db
        init_db
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {
            "id": 2, "username": "zhangsan", "role": "employee"
        }
        at.run()
        assert not at.exception
        labels = [b.label for b in at.button]
        for admin in ["文档管理", "用户与权限", "知识库空间", "运行日志"]:
            assert not any(admin in lb for lb in labels), f"employee 可见管理入口 {admin}"


# ---------- 【安全】注册页角色自选（TC-051） ----------

class TestRegisterSecurity:

    def test_no_role_selectbox(self, offline_cfg, patched):
        """【P0 安全】注册页不得提供角色下拉框——前端自选角色 = 提权漏洞。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        assert len(at.selectbox) == 0, "注册页仍存在角色选择下拉框（安全漏洞）"

    def test_registered_user_is_employee(self, offline_cfg, patched):
        """注册出的用户角色必须是 employee（即使试图传 admin 也被固定）。"""
        from db import get_user_by_username, init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_name").set_value("sec_test")
        at.text_input(key="reg_pwd").set_value("pw123456")
        at.text_input(key="reg_pwd2").set_value("pw123456")
        at.run()
        at.button(key="reg_submit").click().run()
        u = get_user_by_username(offline_cfg.db_path_abs, "sec_test")
        assert u is not None
        assert u["role"] == "employee"

    def test_role_change_only_via_admin_page(self, offline_cfg, patched):
        """角色分配能力收归管理端：注册链路不写 role 参数。"""
        import inspect

        from web.pages import login as login_page
        src = inspect.getsource(login_page)
        # 注册调用必须使用固定角色
        assert 'role="employee"' in src
        # 不得出现读取 reg_role 的代码（旧实现的自选角色入口）
        assert "reg_role" not in src


# ---------- 登录页交互（TC-052~054） ----------

class TestLoginInteractions:

    def test_field_validation_empty_username(self, offline_cfg, patched):
        """空用户名 → 前端拦截并提示，不发请求。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.button(key="login_submit").click().run()
        assert "user" not in at.session_state
        assert any("用户名" in m.value for m in at.markdown)

    def test_short_password_rejected(self, offline_cfg, patched):
        """密码少于 6 位 → 注册被拦截。"""
        from db import get_user_by_username, init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_name").set_value("shortpw")
        at.text_input(key="reg_pwd").set_value("123")
        at.text_input(key="reg_pwd2").set_value("123")
        at.run()
        at.button(key="reg_submit").click().run()
        assert "user" not in at.session_state
        assert get_user_by_username(offline_cfg.db_path_abs, "shortpw") is None
        assert any("6" in m.value for m in at.markdown)

    def test_remember_username_checkbox_exists(self, offline_cfg, patched):
        """「记住我」复选框存在（v0.7.0 由「记住用户名」改名）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        labels = [c.label for c in at.checkbox]
        assert any(("记住我" in lb) or ("记住用户名" in lb) for lb in labels)

    def test_login_error_alert_shown(self, offline_cfg, sample_data_dir, patched):
        """密码错误 → 顶部错误提示条（alert-error）。"""
        from auth import register
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        register(offline_cfg.db_path_abs, "u1", "pw123456")
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="login_name").set_value("u1")
        at.text_input(key="login_pwd").set_value("bad")
        at.run()
        at.button(key="login_submit").click().run()
        assert any("alert-error" in m.value for m in at.markdown)
        assert any("密码" in m.value for m in at.markdown)


# ---------- 会话管理 db.py（TC-055~056） ----------

class TestSessionManagement:

    def _mk_session(self, db_path, sid="sess-1", title="原标题", user_id=1):
        from db import create_session
        create_session(db_path, sid, user_id=user_id, title=title)
        return sid

    def test_rename_session(self, offline_cfg):
        """重命名会话。"""
        from db import init_db, rename_session
        init_db(offline_cfg.db_path_abs)
        self._mk_session(offline_cfg.db_path_abs)
        assert rename_session(offline_cfg.db_path_abs, "sess-1", "新标题") is True
        rows = list_sessions_for_test(offline_cfg.db_path_abs)
        assert rows[0]["title"] == "新标题"

    def test_rename_empty_ignored(self, offline_cfg):
        """空标题不生效。"""
        from db import init_db, rename_session
        init_db(offline_cfg.db_path_abs)
        self._mk_session(offline_cfg.db_path_abs)
        assert rename_session(offline_cfg.db_path_abs, "sess-1", "  ") is False

    def test_delete_session_cascades_qa(self, offline_cfg):
        """删除会话 → 级联删除该会话的问答记录。"""
        from db import init_db, save_qa_record, delete_session
        init_db(offline_cfg.db_path_abs)
        self._mk_session(offline_cfg.db_path_abs)
        save_qa_record(
            offline_cfg.db_path_abs, "sess-1", "问题", "回答", False, []
        )
        assert delete_session(offline_cfg.db_path_abs, "sess-1") == 1
        from db import get_history
        assert get_history(offline_cfg.db_path_abs, "sess-1") == []

    def test_pin_session(self, offline_cfg):
        """置顶：标题加标记，列表排序置顶优先。"""
        from db import (
            init_db, is_pinned, list_sessions, set_session_pinned, strip_pin,
        )
        init_db(offline_cfg.db_path_abs)
        self._mk_session(offline_cfg.db_path_abs, "sess-a", "A")
        self._mk_session(offline_cfg.db_path_abs, "sess-b", "B")
        assert set_session_pinned(offline_cfg.db_path_abs, "sess-b", True) is True
        rows = list_sessions(offline_cfg.db_path_abs)
        assert rows[0]["id"] == "sess-b", "置顶会话应排在最前"
        assert is_pinned(rows[0]["title"])
        assert strip_pin(rows[0]["title"]) == "B"
        # 取消置顶
        set_session_pinned(offline_cfg.db_path_abs, "sess-b", False)
        rows2 = list_sessions(offline_cfg.db_path_abs)
        assert not is_pinned(rows2[0]["title"]) or rows2[0]["id"] != "sess-b"

    def test_session_group_label(self):
        """时间分组标签：今天 / 昨天 / 更早。"""
        from datetime import datetime, timedelta
        from web.bootstrap import session_group_label
        now = datetime.now()
        assert session_group_label(now.isoformat(timespec="seconds")) == "今天"
        y = (now - timedelta(days=1)).isoformat(timespec="seconds")
        assert session_group_label(y) == "昨天"
        old = (now - timedelta(days=5)).isoformat(timespec="seconds")
        assert session_group_label(old) == "更早"
        assert session_group_label("") == "更早"


def list_sessions_for_test(db_path):
    """测试辅助：取全部会话（不限条数）。"""
    from db import list_sessions
    return list_sessions(db_path, limit=100)
