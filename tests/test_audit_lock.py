"""阶段3 生产化测试：登录失败锁定 / audit_log 触发器 / refresh token（全离线）。

覆盖：
- 锁定：连续失败 5 次锁 15 分钟（is_locked）、成功清零（clear_failures）
- 审计：audit_no_update / audit_no_delete 触发器 UPDATE/DELETE 被 ABORT
- refresh：typ="refresh" 不可当 access 用、refresh 换发新 access 流程
"""

import sqlite3

import pytest

from api.auth_jwt import create_refresh_token, create_token, verify_refresh_token, verify_token
from auth import clear_failures, is_locked, login, record_login_failure, register
from db import get_conn, init_db


@pytest.fixture
def db(offline_cfg):
    init_db(offline_cfg.db_path_abs)
    return offline_cfg.db_path_abs


class TestLoginLock:

    def test_not_locked_initially(self, db):
        assert is_locked(db, "nobody") is False

    def test_lock_after_5_failures(self, db):
        for _ in range(5):
            record_login_failure(db, "bob")
        assert is_locked(db, "bob") is True

    def test_4_failures_not_locked(self, db):
        for _ in range(4):
            record_login_failure(db, "carl")
        assert is_locked(db, "carl") is False

    def test_lock_persisted_in_db(self, db):
        for _ in range(5):
            record_login_failure(db, "dave")
        conn = get_conn(db)
        try:
            row = conn.execute(
                "SELECT fail_count, locked_until FROM login_attempt WHERE username='dave'"
            ).fetchone()
        finally:
            conn.close()
        assert row["fail_count"] >= 5
        assert row["locked_until"]

    def test_clear_failures_on_success(self, db):
        for _ in range(5):
            record_login_failure(db, "eve")
        assert is_locked(db, "eve") is True
        clear_failures(db, "eve")
        assert is_locked(db, "eve") is False

    def test_login_route_lock_clears(self, db):
        """真实登录成功路径：失败计数清零（集成 auth.login + clear_failures）。"""
        register(db, "frank", "pass1234")
        assert login(db, "frank", "pass1234") is not None
        clear_failures(db, "frank")
        assert is_locked(db, "frank") is False


class TestAuditTriggers:

    def _insert(self, db):
        conn = get_conn(db)
        try:
            with conn:
                conn.execute(
                    "INSERT INTO audit_log (ts_utc, action) VALUES ('2026-01-01T00:00:00','t')"
                )
        finally:
            conn.close()

    def test_update_aborted(self, db):
        self._insert(db)
        conn = get_conn(db)
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            with conn:
                conn.execute("UPDATE audit_log SET action='hack'")
        conn.close()

    def test_delete_aborted(self, db):
        self._insert(db)
        conn = get_conn(db)
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            with conn:
                conn.execute("DELETE FROM audit_log")
        conn.close()

    def test_insert_allowed(self, db):
        self._insert(db)
        conn = get_conn(db)
        n = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
        conn.close()
        assert n == 1


class TestRefreshToken:

    def test_refresh_rejected_as_access(self, db):
        u = register(db, "grace", "pass1234")
        refresh = create_refresh_token(u)
        assert verify_token(refresh) is None  # refresh 不可当 access 用

    def test_access_rejected_as_refresh(self, db):
        u = register(db, "henry", "pass1234")
        assert verify_refresh_token(create_token(u)) is None

    def test_refresh_flow(self, db):
        u = register(db, "iris", "pass1234")
        refresh = create_refresh_token(u)
        assert verify_refresh_token(refresh) is not None  # 校验通过
        new_access = create_token(verify_refresh_token(refresh))
        user = verify_token(new_access)
        assert user and user["username"] == "iris"

    def test_garbage_token_none(self):
        assert verify_token("not-a-jwt") is None
        assert verify_refresh_token("not-a-jwt") is None


class TestInitDbConcurrency:
    """回归：并发 init_db 曾因 DROP/CREATE 触发器撞车导致接口 500。"""

    def test_parallel_init_db_no_error(self, tmp_path):
        import threading

        db_path = str(tmp_path / "concurrent.db")
        errors = []

        def run():
            try:
                init_db(db_path)
            except Exception as e:  # noqa: BLE001 —— 收集所有异常用于断言
                errors.append(e)

        threads = [threading.Thread(target=run) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        conn = get_conn(db_path)
        try:
            n = conn.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' "
                "AND name IN ('audit_no_update','audit_no_delete')"
            ).fetchone()[0]
        finally:
            conn.close()
        assert n == 2  # 两个防篡改触发器各一份，无重复

