"""SQLite 持久化（FR-014 会话历史 / FR-021 溯源审计落库）。

职责：
- 建表（init_db）：user / doc_visibility / session / qa_record（数据库设计说明书 §4 DDL）
- 会话登记（create_session）：session.id == LangGraph thread_id，UPSERT 幂等
- 问答审计（save_qa_record）：问题 / 回答 / 拒答标记 / 引用明细 JSON 落库
- 历史查询（list_sessions / get_history）：会话列表与单会话明细（FR-033/014）

设计要点：
- 每函数短连接（get_conn 后用毕即关），避免跨线程共享连接；
- 种子用户 cli_user：CLI 模式无登录态，会话统一归属该用户（FR-027 认证
  实现后注册用户 ID 依次递增，届时按登录用户归属）；
- citations 落库时 json.dumps、读取时 loads，对调用方始终是 list[dict]。
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

# CLI 无登录态时的默认归属用户（init_db 种子数据）
DEFAULT_USER_ID = 1
SESSION_TITLE_LEN = 20  # 会话标题截断长度（取首轮问题前 N 字）

_DDL = """
CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK(role IN ('admin','employee')),
    created_at    TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS doc_visibility (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    role   TEXT NOT NULL CHECK(role IN ('admin','employee'))
);
CREATE TABLE IF NOT EXISTS session (
    id         TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    title      TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS qa_record (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT    NOT NULL REFERENCES session(id),
    question   TEXT    NOT NULL,
    answer     TEXT,
    refused    INTEGER NOT NULL DEFAULT 0,
    citations  TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_qa_session ON qa_record(session_id);
CREATE INDEX IF NOT EXISTS idx_vis_source ON doc_visibility(source);
"""


def get_conn(db_path: str) -> sqlite3.Connection:
    """连接 SQLite 业务库，行以 sqlite3.Row 取值（字段名访问）。

    注意：调用方负责 close（每函数短连接，见模块 docstring）。
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str) -> None:
    """建表（幂等，IF NOT EXISTS）+ 种子用户（user 表为空时）。

    SqliteSaver 的 checkpoints 表由 LangGraph 首次运行自动创建，不在此建。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.executescript(_DDL)
            if conn.execute("SELECT COUNT(*) FROM user").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO user (username, password_hash, role, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    ("cli_user", "(seed)", "admin", now),
                )
    finally:
        conn.close()


def create_session(
    db_path: str,
    thread_id: str,
    user_id: int = DEFAULT_USER_ID,
    title: str | None = None,
) -> None:
    """会话登记（FR-014/023）：首次插入、后续只刷新活跃时间（UPSERT）。

    title 仅首轮生效（插入时定格），upsert 分支不覆盖标题。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO session (id, user_id, title, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at""",
                (thread_id, user_id, title, now, now),
            )
    finally:
        conn.close()


def save_qa_record(
    db_path: str,
    session_id: str,
    question: str,
    answer: str,
    refused: bool,
    citations: list[dict] | None,
) -> None:
    """问答审计落库（FR-021）：每轮问答（含拒答/闲聊）一条记录。

    citations：引用明细 [{"no":1,"source":"...","section":"..."}]，
    非 None 时 json.dumps 序列化存储，None 存 NULL。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO qa_record
                   (session_id, question, answer, refused, citations, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    question,
                    answer,
                    int(bool(refused)),
                    json.dumps(citations, ensure_ascii=False) if citations else None,
                    now,
                ),
            )
    finally:
        conn.close()


def list_sessions(
    db_path: str,
    user_id: int | None = None,
    limit: int = 20,
) -> list[dict]:
    """会话列表（FR-033/014）：按最近活跃倒序，附带问答轮数。

    user_id 为 None 时不过滤（CLI 全量展示；Web 端按登录用户过滤）。
    """
    conn = get_conn(db_path)
    try:
        sql = """SELECT s.id, s.title, s.created_at, s.updated_at,
                       COUNT(q.id) AS turns
                FROM session s
                LEFT JOIN qa_record q ON q.session_id = s.id
                {where}
                GROUP BY s.id
                ORDER BY s.updated_at DESC
                LIMIT ?"""
        where = "WHERE s.user_id = ?" if user_id is not None else ""
        params = (user_id, limit) if user_id is not None else (limit,)
        rows = conn.execute(sql.format(where=where), params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_history(db_path: str, session_id: str) -> list[dict]:
    """单会话历史（FR-014）：按提问顺序（id 升序），citations 反序列化。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT question, answer, refused, citations, created_at
               FROM qa_record WHERE session_id = ? ORDER BY id""",
            (session_id,),
        ).fetchall()
        history = []
        for r in rows:
            item = dict(r)
            item["refused"] = bool(item["refused"])
            item["citations"] = (
                json.loads(item["citations"]) if item["citations"] else []
            )
            history.append(item)
        return history
    finally:
        conn.close()
