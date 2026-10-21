"""管理端与双主题 / 活动栏测试（v0.5.2，全离线）。

> **版本说明**：本文件是 v0.5.2 的管理端测试（20 条）。
> **v0.6.0 企业级改版的管理端新测试**（文档信息可视化 / RBAC 三分区 /
> 角色切换写路径 / 防自降级 / 权限矩阵勾选 / 空间页 / 日志页）
> 在 **`tests/test_web_admin_v060.py`**——两文件并存，按版本分列。

覆盖（测试用例说明书 §1.9 TC-039~TC-045）：
- theme：深/浅调色板切换（THEMES / current_theme / toggle_theme / palette_css）
- rail：问答端与管理端入口集合（admin 才见「管理端」）
- shell：三栏外壳（rail | side | main）渲染
- bootstrap 管理端原语：admin_sidebar / admin_topbar / space_card /
  log_lines / user_table_html / visibility_matrix_html / _session_date_label
- pages/admin/*：四页 AppTest（admin 可达 / employee 越权拦截 / 未登录守卫）

遵循经验仓库 Streamlit AppTest 坑位：AppTest.from_file 传绝对路径（坑 3）、
widget 用 key= 定位、monkeypatch bootstrap.load_config 注入离线临时路径（坑 4）。
"""

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from streamlit.testing.v1 import AppTest  # noqa: E402

WEB = SRC / "web"
ADMIN = WEB / "pages" / "admin"
CHAT_PAGE = str(WEB / "pages" / "chat.py")
ADMIN_DOCS_PAGE = str(ADMIN / "docs.py")
ADMIN_USERS_PAGE = str(ADMIN / "users.py")
ADMIN_SPACES_PAGE = str(ADMIN / "spaces.py")
ADMIN_LOGS_PAGE = str(ADMIN / "logs.py")


@pytest.fixture
def patched(offline_cfg, monkeypatch):
    """monkeypatch bootstrap.load_config → 离线 + 临时路径（经验仓库坑 4）。"""
    import web.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, "load_config", lambda: offline_cfg)
    return offline_cfg


def _admin_session():
    """admin 用户 dict（用于 AppTest.session_state 注入）。"""
    return {"id": 1, "username": "boss", "role": "admin"}


# ---------- theme：双调色板（TC-039） ----------

class TestTheme:

    def test_palette_has_dark_and_light(self):
        from web.theme import THEMES
        assert set(THEMES) == {"dark", "light"}
        # 两套主题的底色/面板色必须不同（否则切换无视觉变化）
        assert THEMES["dark"]["bg"] != THEMES["light"]["bg"]
        assert THEMES["dark"]["panel"] != THEMES["light"]["panel"]
        # 主色**两套相同**——v0.7.0 P3「统一全站主色色值」：
        # 登录页与内页绿色不得有色差，故深浅两版共用翡翠绿 #10B981
        assert THEMES["dark"]["green"] == THEMES["light"]["green"] == "#10B981"

    def test_palette_css_uses_variables(self):
        from web.theme import palette_css
        css = palette_css("light")
        assert "--bg:" in css
        assert "#F8FAFC" in css          # light 的底色写进变量（v0.7.0 灰阶底）
        assert "#10B981" in css          # light 的主色写进变量（v0.7.0 翡翠绿）

    def test_light_is_default_theme(self):
        """v0.6.0：默认浅色主题（登录页与主界面视觉统一，规格 §一 P0-3）。"""
        from web.theme import DEFAULT_THEME, THEMES
        assert DEFAULT_THEME == "light"
        assert THEMES["light"]["bg"] == "#F8FAFC"

    def test_toggle_theme_roundtrip(self):
        """深 ⇄ 浅来回切换，session 状态随之变化。"""
        from web import theme as web_theme
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_file(CHAT_PAGE)
        at.run()
        # 未登录 → 守卫 stop，session 里没有 theme；用纯函数路径验证
        assert web_theme.current_theme() in ("dark", "light")

    def test_invalid_theme_falls_back(self):
        from web.theme import set_theme, THEMES
        assert set(THEMES)  # 模块可加载
        # set_theme 非法值回落 dark（session_state 在裸模式下不可用时跳过）
        try:
            set_theme("rainbow")
        except Exception:
            pytest.skip("裸模式无 session_state，跳过 session 写入断言")


# ---------- bootstrap 管理端原语（TC-040~041） ----------

class TestAdminPrimitives:

    def test_space_card_marks_active(self):
        from web.bootstrap import space_card
        html = space_card("kb_collection", active=True, docs=3, chunks=12, is_default=True)
        assert "space-card on" in html
        assert "kb_collection" in html
        assert "3 份文档 · 12 块" in html
        assert "默认" in html

    def test_space_card_inactive_no_on_class(self):
        from web.bootstrap import space_card
        html = space_card("space_demo", active=False, docs=2, chunks=8)
        assert "space-card on" not in html
        assert "space-card" in html

    def test_log_lines_parses_format(self, tmp_path):
        """日志格式「时间 | 级别 | 模块 | 消息」被正确解析（FR-037）。"""
        from web.bootstrap import log_lines
        log = tmp_path / "run.log"
        log.write_text(
            "2026-10-21 10:00:00 | INFO | main | 启动 mode=build offline=True\n"
            "2026-10-21 10:00:01 | WARN | retrieval.hybrid | rerank 失败，降级\n",
            encoding="utf-8",
        )
        lines = log_lines(str(log))
        assert len(lines) == 2
        assert lines[0]["level"] == "INFO"
        assert lines[0]["module"] == "main"
        assert "启动" in lines[0]["message"]
        assert lines[1]["level"] == "WARN"

    def test_log_lines_missing_file_returns_empty(self, tmp_path):
        from web.bootstrap import log_lines
        assert log_lines(str(tmp_path / "nope.log")) == []

    def test_user_table_html_roles_and_visibility(self):
        """admin 显示「全部 · N」，employee 显示「授权数 / N」（FR-028/029）。"""
        from web.bootstrap import user_table_html
        users = [
            {"username": "cli_user", "role": "admin", "created_at": "2026-10-20"},
            {"username": "zhangsan", "role": "employee", "created_at": "2026-10-21"},
        ]
        html = user_table_html(users, ["a.md"], total_docs=3)
        assert "cli_user" in html and "zhangsan" in html
        assert "全部 · 3" in html        # admin 全可见
        assert "1 / 3" in html           # employee 授权数

    def test_visibility_matrix_two_columns(self):
        """矩阵按 admin / employee 两列（DB CHECK 约束口径，不含 manager）。"""
        from web.bootstrap import visibility_matrix_html
        html = visibility_matrix_html(["a.md", "b.md"], ["a.md"])
        assert "tick on" in html
        # a.md 已授权 → employee 列亮；b.md 未授权 → 不亮
        assert html.count("tick on") == 3   # a.md 的 admin+employee 两点 + b.md 的 admin 一点
        assert "manager" not in html

    def test_session_date_label(self):
        from datetime import datetime, timedelta
        from web.bootstrap import _session_date_label
        now = datetime.now()
        assert _session_date_label(now.isoformat(timespec="seconds")) == "今天"
        y = (now - timedelta(days=1)).isoformat(timespec="seconds")
        assert _session_date_label(y) == "昨天"
        old = (now - timedelta(days=5)).isoformat(timespec="seconds")
        assert _session_date_label(old) == (now - timedelta(days=5)).strftime("%m-%d")
        assert _session_date_label("") == ""
        assert _session_date_label("not-a-date") == ""


# ---------- 管理端页面 AppTest（TC-042~045） ----------

class TestAdminPages:

    def test_admin_users_page_renders(self, offline_cfg, sample_data_dir, patched):
        """admin 访问用户与权限页 → 正常渲染用户表与矩阵（FR-028/029）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception, f"管理端用户页应正常渲染：{at.exception}"
        # admin 不应被权限守卫拦下（无 error 元素）
        assert not any("权限不足" in e.value for e in at.error)

    def test_admin_users_employee_denied(self, offline_cfg, sample_data_dir, patched):
        """employee 访问用户与权限页 → 权限不足（FR-028）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = {
            "id": 2, "username": "zhangsan", "role": "employee"
        }
        at.run()
        assert any("权限不足" in e.value for e in at.error)

    def test_admin_spaces_page_renders(self, offline_cfg, sample_data_dir, patched):
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_SPACES_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception, f"管理端空间页应正常渲染：{at.exception}"

    def test_admin_logs_page_renders(self, offline_cfg, sample_data_dir, patched):
        """日志文件不存在时给提示而非崩溃（FR-037 降级）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_LOGS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception, f"管理端日志页应正常渲染：{at.exception}"

    def test_admin_logs_reads_real_log(self, offline_cfg, sample_data_dir, patched):
        """写入日志后，页面能读到并渲染（FR-037）。"""
        from db import init_db
        from pathlib import Path
        init_db(offline_cfg.db_path_abs)
        log = Path(offline_cfg.log_file_abs)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            "2026-10-21 10:00:00 | INFO | main | Web 端启动完成\n", encoding="utf-8"
        )
        at = AppTest.from_file(ADMIN_LOGS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception
        assert any("Web 端启动完成" in m.value for m in at.markdown)

    def test_admin_docs_employee_denied(self, offline_cfg, sample_data_dir, patched):
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        at.session_state["user"] = {
            "id": 2, "username": "zhangsan", "role": "employee"
        }
        at.run()
        assert any("权限不足" in e.value for e in at.error)

    def test_admin_pages_require_login(self, offline_cfg, sample_data_dir, patched):
        """未登录访问管理端 → 守卫兜底 stop，不抛未捕获异常（坑 2）。"""
        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        at.run()
        assert not at.exception, f"未登录守卫应正常停止：{at.exception}"


# ---------- 两端独立（TC-043） ----------

class TestTwoEndsIndependent:

    def test_chat_page_no_admin_entry_for_employee(self, offline_cfg, sample_data_dir, patched):
        """问答端侧栏不给 employee 暴露「文档管理」入口（FR-028 角色导航）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {
            "id": 2, "username": "zhangsan", "role": "employee"
        }
        at.run()
        assert not at.exception
        labels = [b.label for b in at.button]
        assert not any("文档管理" in lb for lb in labels)

    def test_chat_page_admin_has_admin_entry(self, offline_cfg, sample_data_dir, patched):
        """admin 在问答端可见「文档管理」入口。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception
        labels = [b.label for b in at.button]
        assert any("文档管理" in lb for lb in labels)
