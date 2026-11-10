"""v1.40.0（F-05，冻结期例外/用户授权）：app.db 增长治理测试。

覆盖四件事：
1) 配置开关默认值保守（保留策略默认关闭、VACUUM 默认关闭、检查点裁剪默认开）；
2) 保留策略只清窗口外，窗口内记录不误删，且清理后历史仍可读；
3) 行数上限（max_rows）按最旧优先删除；
4) 检查点裁剪只留最新 N 个，最新状态（多轮上下文）仍可读、旧 writes 一并清理。
"""

from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from config import load_config  # noqa: E402
from db import (  # noqa: E402
    cleanup_old_records,
    get_history,
    init_db,
    prune_thread_checkpoints,
)


def _iso(days_ago: int) -> str:
    return (datetime.now() - timedelta(days=days_ago)).isoformat(timespec="seconds")


def _seed(tmp_path) -> str:
    db = str(tmp_path / "app.db")
    init_db(db)
    conn = sqlite3.connect(db)
    with conn:
        conn.execute(
            "INSERT INTO session (id, user_id, title, created_at, updated_at)"
            " VALUES ('s-old', 1, 'old', ?, ?)", (_iso(90), _iso(90)))
        conn.execute(
            "INSERT INTO session (id, user_id, title, created_at, updated_at)"
            " VALUES ('s-new', 1, 'new', ?, ?)", (_iso(1), _iso(1)))
        conn.executemany(
            "INSERT INTO qa_record (session_id, question, answer, refused,"
            " citations, route, created_at) VALUES (?, ?, ?, 0, NULL, 'kb', ?)",
            [("s-old", "旧问题", "旧回答", _iso(90)),
             ("s-old", "旧问题2", "旧回答2", _iso(60)),
             ("s-new", "新问题", "新回答", _iso(1))])
        conn.executemany(
            "INSERT INTO message_usage (session_id, user_id, route, model_name,"
            " prompt_tokens, completion_tokens, total_tokens, duration_ms, created_at)"
            " VALUES (?, 1, 'kb', 'm', 1, 1, 2, 10, ?)",
            [("s-old", _iso(90)), ("s-new", _iso(1))])
        conn.executemany(
            "INSERT INTO memory (user_id, content, source_session_id, status, created_at)"
            " VALUES (1, ?, 's-old', ?, ?)",
            [("旧候选", "pending", _iso(90)),
             ("旧已确认", "confirmed", _iso(90)),
             ("旧被拒", "rejected", _iso(60)),
             ("新候选", "pending", _iso(1))])
    conn.close()
    return db


def test_growth_config_defaults_are_conservative():
    """默认不删任何用户数据：保留天数/行数=0，VACUUM 关；仅裁图执行态。"""
    cfg = load_config(offline=True)
    assert cfg.db_retention_days == 0
    assert cfg.db_retention_max_rows == 0
    assert cfg.db_vacuum_on_startup is False
    assert cfg.db_optimize_on_startup is True
    assert cfg.db_checkpoint_keep == 2
    assert cfg.db_retention_batch >= 1


def test_growth_config_env_override(monkeypatch):
    monkeypatch.setenv("DB_RETENTION_DAYS", "180")
    monkeypatch.setenv("DB_RETENTION_MAX_ROWS", "50000")
    monkeypatch.setenv("DB_CHECKPOINT_KEEP", "0")
    monkeypatch.setenv("DB_VACUUM_ON_STARTUP", "1")
    cfg = load_config(offline=True)
    assert cfg.db_retention_days == 180
    assert cfg.db_retention_max_rows == 50000
    assert cfg.db_checkpoint_keep == 0
    assert cfg.db_vacuum_on_startup is True


def test_cleanup_disabled_by_default_keeps_everything(tmp_path):
    db = _seed(tmp_path)
    result = cleanup_old_records(db, days=0, max_rows=0)
    assert result == {"qa_record": 0, "message_usage": 0, "memory": 0}
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM qa_record").fetchone()[0] == 3
    conn.close()


def test_cleanup_deletes_only_out_of_window(tmp_path):
    db = _seed(tmp_path)
    result = cleanup_old_records(db, days=30, batch=1)
    assert result["qa_record"] == 2
    assert result["message_usage"] == 1
    # 只删 pending/rejected 的旧候选；confirmed 永不删；窗口内 pending 保留
    assert result["memory"] == 2

    conn = sqlite3.connect(db)
    rows = conn.execute(
        "SELECT session_id, question FROM qa_record ORDER BY id").fetchall()
    assert rows == [("s-new", "新问题")]
    mem = conn.execute("SELECT content, status FROM memory ORDER BY id").fetchall()
    assert ("旧已确认", "confirmed") in mem
    assert ("新候选", "pending") in mem
    assert len([m for m in mem if m[0] in ("旧候选", "旧被拒")]) == 0
    conn.close()

    # 清理后窗口内历史仍可正常回放
    history = get_history(db, "s-new")
    assert len(history) == 1
    assert history[0]["question"] == "新问题"
    assert history[0]["answer"] == "新回答"
    assert get_history(db, "s-old") == []


def test_cleanup_max_rows_keeps_newest(tmp_path):
    db = _seed(tmp_path)
    result = cleanup_old_records(db, max_rows=1, batch=500)
    conn = sqlite3.connect(db)
    left = conn.execute("SELECT question FROM qa_record").fetchall()
    conn.close()
    # 3 条 → 只保留最新 1 条（时间窗未启用，按条数口径独立生效）
    assert result["qa_record"] == 2
    assert len(left) == 1
    assert left[0][0] == "新问题"


def test_prune_checkpoints_keeps_latest_state(tmp_path):
    """每个 thread 只留最新 keep 个检查点，最新状态仍可读（多轮续聊前提）。"""
    from langgraph.checkpoint.base import empty_checkpoint
    from langgraph.checkpoint.sqlite import SqliteSaver

    db = str(tmp_path / "cp.db")
    conn = sqlite3.connect(db, check_same_thread=False)
    saver = SqliteSaver(conn)
    saver.setup()
    tid = "t-1"
    made = []
    for i in range(4):
        cp = empty_checkpoint()
        cp["id"] = f"cp-{i}"
        cp["channel_values"] = {"messages": [f"q{i}"]}
        cfg = {"configurable": {"thread_id": tid, "checkpoint_ns": ""}}
        saver.put(cfg, cp, {"source": "loop", "step": i}, {})
        made.append(cp["id"])
    # 每个检查点挂一条 writes，验证裁剪时同步清理
    with conn:
        for i, cid in enumerate(made):
            conn.execute(
                "INSERT INTO writes (thread_id, checkpoint_ns, checkpoint_id,"
                " task_id, idx, channel, type, value) VALUES (?, '', ?, ?, 0,"
                " 'messages', 'json', ?)", (tid, cid, f"task-{i}", b'"ok"'))

    deleted = prune_thread_checkpoints(db, tid, keep=1)
    assert deleted == 3
    left = conn.execute(
        "SELECT checkpoint_id FROM checkpoints WHERE thread_id=?", (tid,)).fetchall()
    assert [r[0] for r in left] == ["cp-3"]
    wl = conn.execute(
        "SELECT checkpoint_id FROM writes WHERE thread_id=?", (tid,)).fetchall()
    assert [r[0] for r in wl] == ["cp-3"]

    got = saver.get_tuple({"configurable": {"thread_id": tid, "checkpoint_ns": ""}})
    assert got is not None
    assert got.checkpoint["id"] == "cp-3"
    assert got.checkpoint["channel_values"]["messages"] == ["q3"]
    conn.close()
