"""问号占位（乱码）会话标题清洗测试（v1.20.2，TC-046）。

覆盖：
- dry-run 只读：候选字段正确，库里标题不变
- apply 生效 + 幂等：改后标题为固定文案，第二次跑 0 条待处理
- 空壳（无 qa_record）：只标 manual，会话不删
- 非目标标题（含问号的正常问句 / 正常标题 / NULL）不被动
"""

from db import (
    GARBLED_TITLE_FIX,
    cleanup_garbled_sessions,
    create_session,
    get_conn,
    init_db,
    save_qa_record,
    scan_garbled_sessions,
)


def _title(db, session_id):
    conn = get_conn(db)
    try:
        row = conn.execute(
            "SELECT title FROM session WHERE id = ?", (session_id,)).fetchone()
        return row["title"] if row else "<已删除>"
    finally:
        conn.close()


def _count_sessions(db):
    conn = get_conn(db)
    try:
        return conn.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    finally:
        conn.close()


# ---------- 1. dry-run 不写库 ----------

def test_dry_run_reports_without_writing(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "garbled-1", title="????")
    save_qa_record(db, "garbled-1", "????", "回答", False, None)

    res = cleanup_garbled_sessions(db)  # 默认 dry-run
    assert res["apply"] is False
    assert res["updated"] == 0
    assert len(res["candidates"]) == 1
    it = res["candidates"][0]
    assert it["id"] == "garbled-1"
    assert it["owner"] == "cli_user"
    assert it["old_title"] == "????"
    assert it["messages"] == 1
    assert it["action"] == "rename"
    assert it["new_title"] == GARBLED_TITLE_FIX
    # 库内标题保持原样
    assert _title(db, "garbled-1") == "????"


# ---------- 2. apply 生效 + 幂等 ----------

def test_apply_renames_and_is_idempotent(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "garbled-1", title="？？？？")  # 全角问号同形态
    save_qa_record(db, "garbled-1", "？？？？", "回答", False, None)

    applied = cleanup_garbled_sessions(db, apply=True)
    assert applied["updated"] == 1
    assert _title(db, "garbled-1") == GARBLED_TITLE_FIX

    # 第二次执行：改后标题不再匹配问号占位 → 0 条待处理、0 条更新
    again = cleanup_garbled_sessions(db, apply=True)
    assert again["candidates"] == []
    assert again["updated"] == 0


# ---------- 3. 无消息空壳不删 ----------

def test_empty_session_listed_but_not_deleted(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "empty-1", title="????", user_id=1)

    res = cleanup_garbled_sessions(db, apply=True)
    assert res["updated"] == 0
    assert len(res["candidates"]) == 1
    assert res["candidates"][0]["action"] == "manual"
    assert res["candidates"][0]["messages"] == 0
    assert res["candidates"][0]["new_title"] is None
    # 空壳会话仍存在、标题未被改
    assert _count_sessions(db) == 1
    assert _title(db, "empty-1") == "????"


# ---------- 4. 非目标标题不受影响 ----------

def test_non_target_titles_untouched(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "normal-1", title="这是什么？？？")  # 正常问句，含问号
    create_session(db, "normal-2", title="知识库问答")
    create_session(db, "normal-3", title=None)
    create_session(db, "pinned-1", title="📌????")  # 置顶前缀，保守不命中
    save_qa_record(db, "normal-1", "这是什么？？？", "回答", False, None)

    assert scan_garbled_sessions(db) == []
    cleanup_garbled_sessions(db, apply=True)
    for sid, expected in (("normal-1", "这是什么？？？"), ("normal-2", "知识库问答"),
                          ("normal-3", None), ("pinned-1", "📌????")):
        assert _title(db, sid) == expected, f"{sid} 标题不应被改动"
