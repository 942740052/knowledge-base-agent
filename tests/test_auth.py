"""认证与权限测试（FR-027 认证 / FR-028 角色权限 / FR-029 可见性，v0.4.6，全离线）。

覆盖（测试用例说明书 §1.4）：
- 注册：bcrypt 哈希 / 唯一 / 角色白名单 / 空值校验
- 登录：成功 / 错误密码 / 不存在 / 种子 cli_user 不可登录
- 权限矩阵：has_permission（upload/delete/config 仅 admin；chat/history 两角色允许）
- 可见性：visible_sources（admin→None / 免登录→None / employee→授权列表 / 无授权→空）
"""

import pytest

from auth import has_permission, login, register, visible_sources
from db import get_visibility, init_db, set_visibility


@pytest.fixture
def db(offline_cfg):
    """临时库：建表 + 种子用户 cli_user（admin）。"""
    init_db(offline_cfg.db_path_abs)
    return offline_cfg.db_path_abs


class TestRegister:

    def test_register_creates_user(self, db):
        u = register(db, "zhangsan", "pw123456")
        assert u["username"] == "zhangsan"
        assert u["role"] == "employee"
        assert u["id"] == 2  # 种子 cli_user 占 id=1

    def test_register_bcrypt_hash(self, db):
        u = register(db, "lisi", "pw123456")
        assert u["password_hash"].startswith("$2")          # bcrypt 前缀
        assert u["password_hash"] != "pw123456"             # 非明文存储

    def test_register_duplicate_raises(self, db):
        register(db, "dup", "pw123456")
        with pytest.raises(ValueError, match="已存在"):
            register(db, "dup", "pw123456")

    def test_register_invalid_role(self, db):
        with pytest.raises(ValueError, match="非法角色"):
            register(db, "x", "pw123456", role="superuser")

    def test_register_empty_username(self, db):
        with pytest.raises(ValueError, match="用户名不能为空"):
            register(db, "  ", "pw123456")

    def test_register_empty_password(self, db):
        with pytest.raises(ValueError, match="密码不能为空"):
            register(db, "x", "")

    def test_register_pure_letters_rejected(self, db):
        with pytest.raises(ValueError, match="密码需同时包含字母和数字"):
            register(db, "x", "abcdefgh")

    def test_register_pure_digits_rejected(self, db):
        with pytest.raises(ValueError, match="密码需同时包含字母和数字"):
            register(db, "x", "12345678")

    def test_register_mixed_password_ok(self, db):
        u = register(db, "x", "ab12cd34")
        assert u["username"] == "x"

    def test_register_admin(self, db):
        u = register(db, "boss", "pw123456", role="admin")
        assert u["role"] == "admin"


class TestLogin:

    def test_login_success(self, db):
        register(db, "zhangsan", "pw123456")
        u = login(db, "zhangsan", "pw123456")
        assert u is not None and u["username"] == "zhangsan"

    def test_login_wrong_password(self, db):
        register(db, "zhangsan", "pw123456")
        assert login(db, "zhangsan", "wrong-password") is None

    def test_login_nonexistent(self, db):
        assert login(db, "nobody", "pw123456") is None

    def test_seed_cli_user_cannot_login(self, db):
        """种子用户占位哈希 "(seed)" 非合法 bcrypt → checkpw 抛 ValueError → None。"""
        assert login(db, "cli_user", "any-password") is None


class TestPermission:

    def test_has_permission_matrix(self, db):
        admin = {"id": 1, "username": "cli_user", "role": "admin"}
        emp = {"id": 2, "username": "zhangsan", "role": "employee"}
        # upload / delete / config 仅 admin
        assert has_permission(admin, "upload") is True
        assert has_permission(emp, "upload") is False
        assert has_permission(emp, "delete") is False
        assert has_permission(emp, "config") is False
        # chat / history 两角色均允许
        assert has_permission(emp, "chat") is True
        assert has_permission(emp, "history") is True
        # 未登录（None）仅非管理动作允许
        assert has_permission(None, "upload") is False
        assert has_permission(None, "chat") is True


class TestVisibleSources:

    def test_admin_returns_none(self, db):
        admin = {"id": 1, "role": "admin"}
        assert visible_sources(db, admin) is None  # None = 不过滤 = 全可见

    def test_no_user_returns_none(self, db):
        assert visible_sources(db, None) is None

    def test_employee_returns_grants(self, db):
        set_visibility(db, "docA.md", "employee")
        set_visibility(db, "docB.md", "employee")
        emp = {"id": 2, "role": "employee"}
        assert sorted(visible_sources(db, emp)) == ["docA.md", "docB.md"]

    def test_employee_no_grants_empty(self, db):
        emp = {"id": 2, "role": "employee"}
        assert visible_sources(db, emp) == []  # 空 = 无可见文档

    def test_visibility_idempotent(self, db):
        """授权幂等：同 (source, role) 重复写入只存一条（唯一索引）。"""
        assert set_visibility(db, "doc.md", "employee") is True   # 首次新增
        assert set_visibility(db, "doc.md", "employee") is False  # 重复跳过
        assert get_visibility(db, "employee") == ["doc.md"]       # 仅一条
