"""v1.38.0：qa_record.route 持久化与老库迁移（零引用作答显式标注）。

背景：此前 qa_record 不存 route，fallback（有答案）与 refuse（未作答）
都是 refused=1 且 citations 为空，历史回放无法区分，刷新后把兜底作答
误标成「未作答」。本文件只验证「落库 + 读回 + 老库幂等迁移」，
不触碰生成内容、路由判定与阈值。
"""

import sqlite3

from db import create_session, get_conn, get_history, init_db, save_qa_record


def _legacy_db(path: str) -> None:
    """构造 v1.38.0 之前的老库：qa_record 无 route 列，且已有一条旧记录。"""
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            """
            CREATE TABLE user (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT    NOT NULL UNIQUE,
                password_hash TEXT    NOT NULL,
                role          TEXT    NOT NULL,
                created_at    TEXT    NOT NULL
            );
            CREATE TABLE session (
                id         TEXT PRIMARY KEY,
                user_id    INTEGER NOT NULL,
                title      TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE qa_record (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT    NOT NULL,
                question   TEXT    NOT NULL,
                answer     TEXT,
                refused    INTEGER NOT NULL DEFAULT 0,
                citations  TEXT,
                created_at TEXT    NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT INTO user VALUES (1,'cli_user','(seed)','admin','2026-01-01T00:00:00')"
        )
        conn.execute(
            "INSERT INTO session VALUES "
            "('legacy-1',1,'旧会话','2026-01-01T00:00:00','2026-01-01T00:00:00')"
        )
        # 旧 fallback 记录的真实特征：refused=1、citations=NULL、无 route
        conn.execute(
            "INSERT INTO qa_record "
            "(session_id, question, answer, refused, citations, created_at) "
            "VALUES ('legacy-1','红烧肉怎么做？','知识库中暂无相关内容……',1,NULL,"
            "'2026-01-01T00:00:00')"
        )
        conn.commit()
    finally:
        conn.close()


def _columns(db_path: str, table: str) -> list[str]:
    conn = get_conn(db_path)
    try:
        return [r["name"] for r in conn.execute(f"PRAGMA table_info({table})")]
    finally:
        conn.close()


def test_route_roundtrip(offline_cfg):
    """新记录按 route 原值往返：fallback / kb / web / casual 均可区分。"""
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "t-route", title="路由往返")

    routes = ["fallback", "kb", "web", "casual", "refuse", "clarify", "tools", "direct"]
    for i, route in enumerate(routes):
        save_qa_record(
            db, "t-route", f"q{i}", f"a{i}", route in ("refuse",), None, route=route
        )

    history = get_history(db, "t-route")
    assert [h["route"] for h in history] == routes, "route 应原样落库并原样读回"


def test_route_defaults_to_none(offline_cfg):
    """未传 route 的旧调用方落 NULL，行为向后兼容。"""
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "t-none", title="未传 route")
    save_qa_record(db, "t-none", "q", "a", False, None)
    assert get_history(db, "t-none")[0]["route"] is None


def test_legacy_db_migration_adds_route_and_keeps_old_null(offline_cfg):
    """老库 init_db：qa_record 补出可空 route 列，旧记录保持 NULL，新记录可写。"""
    db = offline_cfg.db_path_abs
    _legacy_db(db)
    assert "route" not in _columns(db, "qa_record"), "前置：老库确实没有 route 列"

    init_db(db)  # 幂等迁移入口

    assert "route" in _columns(db, "qa_record"), "init_db 应为老库补出 route 列"
    old = get_history(db, "legacy-1")[0]
    assert old["route"] is None, "旧记录 route 必须为 NULL（前端据此回退反推）"

    save_qa_record(db, "legacy-1", "新问题", "新回答", False, None, route="fallback")
    mixed = get_history(db, "legacy-1")
    assert [h["route"] for h in mixed] == [None, "fallback"], "新旧记录应可混排"


def test_init_db_idempotent_twice(offline_cfg):
    """重复 init_db 不重复加列、不报错（迁移幂等）。"""
    db = offline_cfg.db_path_abs
    _legacy_db(db)
    init_db(db)
    init_db(db)
    cols = _columns(db, "qa_record")
    assert cols.count("route") == 1, "route 列只能有一份"
