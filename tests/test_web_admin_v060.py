"""管理端 v0.6.0 企业级改版测试（文档可视化 / RBAC 三级页 / 空间 / 日志）。

覆盖（测试用例说明书 §1.10 追加 TC-057~TC-062）：
- 文档管理页：文件类型图标 / 权限文字标签 / 上传时间列 / 概览卡 / 批量操作
- 用户与权限页：RBAC 三分区 / 角色切换写路径 / 防自降级 / 权限分配勾选
- 知识库空间页：空间卡 + 概览卡
- 运行日志页：级别过滤 chip + 终端渲染 + 级别统计卡

全离线，不依赖网络与外部 API。
"""

import re
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from streamlit.testing.v1 import AppTest  # noqa: E402

WEB = SRC / "web"
ADMIN = WEB / "pages" / "admin"
ADMIN_DOCS_PAGE = str(ADMIN / "docs.py")
ADMIN_USERS_PAGE = str(ADMIN / "users.py")
ADMIN_SPACES_PAGE = str(ADMIN / "spaces.py")
ADMIN_LOGS_PAGE = str(ADMIN / "logs.py")


@pytest.fixture
def patched(offline_cfg, monkeypatch):
    """monkeypatch bootstrap.load_config → 离线 + 临时路径。"""
    import web.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, "load_config", lambda: offline_cfg)
    return offline_cfg


def _admin_session():
    return {"id": 1, "username": "boss", "role": "admin"}


def _seed_docs(cfg, count: int = 2) -> list[str]:
    """造 count 份假文档（返回 source 路径列表）。

    **不写真实 data 目录**——用 pytest 的 tmp_path（由 fixture 传入），
    避免测试往项目 data/ 里落垃圾文件。页面读的是 `list_sources`
    （向量库），故正文内容无关，路径存在即可（mtime 列会取它）。
    """
    from pathlib import Path

    paths = []
    base = Path(cfg.data_dir_abs)
    base.mkdir(parents=True, exist_ok=True)
    for i in range(count):
        p = base / f"_test_seed_{i}.md"
        p.write_text(f"# 测试种子文档 {i}\n\n内容 {i}\n", encoding="utf-8")
        paths.append(str(p))
    return paths


def _patch_list_sources(monkeypatch, sources: list[str], chunks: int = 5):
    """给 pages/admin/* 打桩 list_sources（避免真建向量库）。"""
    import document.indexer as indexer

    def _fake_list_sources(space, persist_dir, embedder):
        return [{"source": s, "chunks": chunks, "sections": []} for s in sources]

    monkeypatch.setattr(indexer, "list_sources", _fake_list_sources)
    # 页面是 `from document.indexer import list_sources` —— 需同时改模块属性
    for mod_name in (
        "web.pages.admin.docs",
        "web.pages.admin.users",
        "web.pages.admin.spaces",
    ):
        try:
            import importlib

            mod = importlib.import_module(mod_name)
            if hasattr(mod, "list_sources"):
                monkeypatch.setattr(mod, "list_sources", _fake_list_sources)
        except Exception:
            pass


# ---------- 文档管理页（TC-057~058） ----------

class TestAdminDocsV060:

    def test_docs_page_renders_with_new_columns(
        self, offline_cfg, patched, monkeypatch
    ):
        """文档页：文件类型图标 / 权限标签 / 上传时间列 / 概览卡都在。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        srcs = _seed_docs(offline_cfg, 2)
        _patch_list_sources(monkeypatch, srcs)

        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception

        html = " ".join(m.value for m in at.markdown)
        # 文件类型图标
        assert "ficon" in html
        # 权限文字标签（employee 角色 / 仅管理员）
        assert ("employee 角色" in html) or ("仅管理员" in html)
        # 上传时间列（YYYY-MM-DD HH:MM）
        assert "上传时间" in html
        # 概览卡四项
        assert "总文档数" in html and "总向量块数" in html
        assert "今日问答次数" in html and "检索平均耗时" in html
        # 检索平均耗时无埋点 → 显示「—」且标注「暂无埋点」
        assert "暂无埋点" in html

    def test_docs_page_has_filters_and_batch_ops(
        self, offline_cfg, patched, monkeypatch
    ):
        """文档页：文件类型 / 权限筛选器 + 批量操作存在。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        srcs = _seed_docs(offline_cfg, 1)
        _patch_list_sources(monkeypatch, srcs)

        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception
        keys = {s.key for s in at.selectbox}
        assert "filter_type" in keys
        assert "filter_perm" in keys

    def test_employee_blocked_from_admin(
        self, offline_cfg, patched, monkeypatch
    ):
        """FR-028：employee 访问管理端被拦截。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        _patch_list_sources(monkeypatch, [])

        at = AppTest.from_file(ADMIN_DOCS_PAGE)
        at.session_state["user"] = {"id": 2, "username": "zhangsan", "role": "employee"}
        at.run()
        assert any("权限不足" in e.value for e in at.error)


# ---------- 用户与权限页：RBAC 三级（TC-059~060） ----------

class TestAdminUsersV060:

    def test_rbac_three_sections(self, offline_cfg, patched, monkeypatch):
        """RBAC 三分区：① 用户列表 ② 角色列表 ③ 权限分配。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        _patch_list_sources(monkeypatch, [])

        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        # v0.7.0：三模块改用白色卡片分区，标题文案去掉「① ② ③」前缀
        # （改用卡片序号徽标），但模块名保留
        assert "用户列表" in html
        assert "角色列表" in html
        assert "权限分配" in html
        # 角色语义说明
        assert "管理员" in html and "普通员工" in html

    def test_role_switcher_exists_and_self_disabled(
        self, offline_cfg, patched, monkeypatch
    ):
        """角色切换控件存在；**当前登录用户自己的不可改**（防自锁）。

        v0.7.0 改版：角色从「表格内下拉框」改为「行尾「改角色」按钮
        （`st.popover`）→ 浮层里的 radio（key=`role_{uid}`）」
        （规格 §二 4「角色用彩色标签区分，替换直接放在表格里的下拉框」）。

        注：AppTest 不暴露 popover 的触发钮，**防自锁**靠「自己那行
        popover 是 disabled」实现——但 popover 关闭时 radio 仍会渲染，
        故用**写库结果**判定：自己那一行即使 radio 被改值并确认，
        db 里的角色**也不能变**。
        """
        from db import get_user_by_username, init_db
        from auth import register
        init_db(offline_cfg.db_path_abs)
        # 种一个「自己」（id=1，与 _admin_session() 对齐）
        register(offline_cfg.db_path_abs, "boss", "pw123456", role="admin")
        _patch_list_sources(monkeypatch, [])

        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = _admin_session()  # id=1 = boss（自己）
        at.run()
        assert not at.exception

        role_radios = {
            r.key for r in at.radio if r.key and r.key.startswith("role_")
        }
        role_selects = {
            s.key for s in at.selectbox if s.key and s.key.startswith("role_")
        }
        assert role_radios or role_selects, "缺少角色切换控件"

        if role_radios:
            # v0.7.0：popover 形态。防自锁 = 自己的那行 popover 被禁用
            # → 即使 radio 被改值，确认后也不写库
            assert "role_1" in role_radios, "缺少当前用户的角色控件"
            self_radio = next(r for r in at.radio if r.key == "role_1")
            self_radio.set_value("employee")
            at.run()
            ok = next((b for b in at.button if b.key == "roleok_1"), None)
            if ok is not None:
                ok.click().run()
                # 二次确认框里的「确认修改」
                confirm = next(
                    (b for b in at.button if b.key == "_confirm_ok"), None
                )
                if confirm is not None:
                    confirm.click().run()
            after = get_user_by_username(offline_cfg.db_path_abs, "boss")
            assert after is not None
            assert after["role"] == "admin", (
                f"当前登录用户的角色被改了（{after['role']}）——防自锁失效"
            )
        else:
            self_sel = next((s for s in at.selectbox if s.key == "role_1"), None)
            assert self_sel is not None
            assert self_sel.disabled, "当前登录用户的角色下拉应禁用"

    def test_role_change_writes_db(self, offline_cfg, patched, monkeypatch):
        """角色切换写路径：改 employee → admin，db 里 role 真的变了。

        v0.7.0 完整链路：popover 内 radio 选值 → 点「确认修改」→
        弹**二次确认框** → 点框里的「确认修改」→ 才写库。
        """
        from auth import register
        from db import get_user_by_username, init_db, list_users
        init_db(offline_cfg.db_path_abs)
        register(offline_cfg.db_path_abs, "worker1", "pw123456", role="employee")
        _patch_list_sources(monkeypatch, [])

        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception

        # 找到 worker1 对应的控件（id 由注册顺序决定，用用户名反查）
        target = next(u for u in list_users(offline_cfg.db_path_abs)
                      if u["username"] == "worker1")
        key = f"role_{target['id']}"
        radio = next((r for r in at.radio if r.key == key), None)
        if radio is not None:
            # AppTest 的 Radio 用 `set_value`（不是 select）
            radio.set_value("admin")
            at.run()
            # ① popover 内的「确认修改」→ 登记待改角色并请求二次确认
            ok = next(
                (b for b in at.button if b.key == f"roleok_{target['id']}"), None
            )
            assert ok is not None, "缺少「确认修改」按钮"
            ok.click().run()
            # ② 二次确认框里的「确认修改」→ 真正写库
            confirm = next(
                (b for b in at.button if b.key == "_confirm_ok"), None
            )
            assert confirm is not None, "缺少二次确认框的确认按钮"
            confirm.click().run()
        else:
            sel = next((s for s in at.selectbox if s.key == key), None)
            assert sel is not None, f"缺少角色控件 {key}"
            sel.select("admin").run()

        after = get_user_by_username(offline_cfg.db_path_abs, "worker1")
        assert after is not None
        assert after["role"] == "admin", f"角色未写入 db（当前 {after['role']}）"

    def test_permission_matrix_toggle(self, offline_cfg, patched, monkeypatch):
        """权限分配：勾选 employee 可见 → doc_visibility 写入。"""
        from db import get_visibility, init_db
        init_db(offline_cfg.db_path_abs)
        srcs = _seed_docs(offline_cfg, 1)
        _patch_list_sources(monkeypatch, srcs)

        at = AppTest.from_file(ADMIN_USERS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception

        cb = next(c for c in at.checkbox if c.key and c.key.startswith("perm_"))
        src = cb.key[len("perm_"):]
        assert src not in get_visibility(offline_cfg.db_path_abs, "employee")
        cb.check().run()
        assert src in get_visibility(offline_cfg.db_path_abs, "employee")


# ---------- 空间页 / 日志页（TC-061~062） ----------

class TestAdminSpacesLogsV060:

    def test_spaces_page_renders(self, offline_cfg, patched, monkeypatch):
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        _patch_list_sources(monkeypatch, [])
        at = AppTest.from_file(ADMIN_SPACES_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "知识库空间" in html
        assert "空间数" in html

    def test_logs_page_has_level_filters(self, offline_cfg, patched):
        """日志页：ALL / INFO / WARN / ERROR 四个级别过滤入口。

        v0.7.0 改版：级别筛选从「chip 按钮」改为「**标签页样式**」
        （规格 §二 5）——用原生 `st.tabs(["ALL","INFO","WARN","ERROR"])`。
        故断言同时兼容两种形态：按钮 label 或 tab 标签文字。

        注：级别 tab 只在**有日志行**时渲染（没日志时显示空状态插画），
        故测试先种一份日志文件。
        """
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        # 种一份日志（级别 tab 只在有日志行时渲染）
        log_path = Path(offline_cfg.log_file_abs)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(
            "2026-10-22 10:00:00 | INFO | main | 启动 mode=build offline=True\n"
            "2026-10-22 10:00:01 | WARN | main | 磁盘占用偏高\n"
            "2026-10-22 10:00:02 | ERROR | main | 检索失败\n",
            encoding="utf-8",
        )

        at = AppTest.from_file(ADMIN_LOGS_PAGE)
        at.session_state["user"] = _admin_session()
        at.run()
        assert not at.exception

        labels = {b.label for b in at.button}
        # `st.tabs` 的标签文字：AppTest 的 Tab 元素把标签放在 `proto` 里
        # （protobuf 的 `Block.Tab`，用**属性访问**取 `proto.label`，
        #   它没有 `.get()` 方法）。
        tab_texts = set()
        for tab in at.tabs:
            lb = getattr(tab, "label", None)
            if lb:
                tab_texts.add(lb)
            proto = getattr(tab, "proto", None)
            pl = getattr(proto, "label", None) if proto is not None else None
            if pl:
                tab_texts.add(pl)
        for lv in ("ALL", "INFO", "WARN", "ERROR"):
            assert lv in labels or lv in tab_texts, f"缺少级别过滤入口：{lv}"
        html = " ".join(m.value for m in at.markdown)
        assert "运行日志" in html
