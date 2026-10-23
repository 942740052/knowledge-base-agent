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
# 置顶标记（v0.6.0）：存 title 前缀，避免改表结构
PIN_PREFIX = "📌"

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
-- (source, role) 唯一索引：INSERT OR IGNORE 幂等依赖唯一约束（v0.4.6 修复——
-- 无约束时每次授权都插新行，rowcount 恒 1、重复映射堆积，幂等失效）
CREATE UNIQUE INDEX IF NOT EXISTS idx_vis_source_role ON doc_visibility(source, role);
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


def rename_session(db_path: str, session_id: str, title: str) -> bool:
    """重命名会话（v0.6.0 会话管理，规格 §二 P0-3）。

    Args:
        db_path: SQLite 路径。
        session_id: 会话 id（= LangGraph thread_id）。
        title: 新标题（空串则忽略）。

    Returns:
        True = 已更新；False = 标题为空或会话不存在。
    """
    title = (title or "").strip()
    if not title:
        return False
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE session SET title = ? WHERE id = ?", (title, session_id)
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_session(db_path: str, session_id: str) -> int:
    """删除会话及其问答记录（v0.6.0 会话管理，规格 §二 P0-3）。

    级联删 qa_record（会话是聚合根，记录随会话走）。
    LangGraph 检查点（checkpoints 表）不在本库职责内，残留检查点不影响
    功能——同 id 重新建会话时会复用旧检查点，故删除后建议不再复用同 id。

    Returns:
        删除的会话数（0 = 不存在）。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute("DELETE FROM qa_record WHERE session_id = ?", (session_id,))
            cur = conn.execute("DELETE FROM session WHERE id = ?", (session_id,))
        return cur.rowcount
    finally:
        conn.close()


def set_session_pinned(db_path: str, session_id: str, pinned: bool) -> bool:
    """置顶 / 取消置顶会话（v0.6.0 会话管理，规格 §二 P0-3）。

    置顶状态存 session 表的 title 前缀标记（避免改表结构）——
    用 ``📌`` 前缀表示置顶，读取时剥离。
    """
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT title FROM session WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            return False
        raw = row["title"] or ""
        base = raw[1:].lstrip() if raw.startswith(PIN_PREFIX) else raw
        new_title = (PIN_PREFIX + base).strip() if pinned else base
        with conn:
            conn.execute(
                "UPDATE session SET title = ? WHERE id = ?", (new_title, session_id)
            )
        return True
    finally:
        conn.close()


def is_pinned(title: str) -> bool:
    """标题是否带置顶标记。"""
    return (title or "").startswith(PIN_PREFIX)


def strip_pin(title: str) -> str:
    """剥离标题的置顶标记（展示用）。"""
    raw = title or ""
    return raw[1:].lstrip() if raw.startswith(PIN_PREFIX) else raw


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
    v0.6.0：置顶会话排在最前（用 title 前缀标记，排序时用 SQL 表达式）。
    """
    conn = get_conn(db_path)
    try:
        sql = """SELECT s.id, s.title, s.created_at, s.updated_at,
                       COUNT(q.id) AS turns,
                       CASE WHEN s.title LIKE ? THEN 1 ELSE 0 END AS pinned
                FROM session s
                LEFT JOIN qa_record q ON q.session_id = s.id
                {where}
                GROUP BY s.id
                ORDER BY pinned DESC, s.updated_at DESC
                LIMIT ?"""
        where = "WHERE s.user_id = ?" if user_id is not None else ""
        params = (
            (f"{PIN_PREFIX}%", user_id, limit) if user_id is not None
            else (f"{PIN_PREFIX}%", limit)
        )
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


_ARTIFACT_TYPE_BY_EXT = {
    ".md": "文档", ".txt": "文档", ".doc": "文档", ".docx": "文档", ".pdf": "文档",
    ".xls": "表格", ".xlsx": "表格",
    ".csv": "数据",
    ".ppt": "演示文稿", ".pptx": "演示文稿",
    ".png": "图片", ".jpg": "图片", ".jpeg": "图片", ".gif": "图片", ".svg": "图片", ".webp": "图片",
    ".html": "网页", ".htm": "网页",
}


def _artifact_type(source: str) -> str:
    """按文件扩展名推断产物类型（无法识别时归为「文档」）。"""
    ext = source.rsplit(".", 1)[-1].lower() if "." in source else ""
    return _ARTIFACT_TYPE_BY_EXT.get(f".{ext}", "文档")


def list_artifacts(db_path: str, user_id: int | None = None) -> list[dict]:
    """产物聚合（v1.6 新增）：按 qa_record.citations 聚合知识产物，不建新表。

    以引用的 source（文档路径）为聚合键，统计引用次数 / 片段数 /
    最近引用时间 / 来源会话标题。user_id 为 None 时不过滤（admin 全量）。
    """
    conn = get_conn(db_path)
    try:
        sql = """SELECT q.citations, q.created_at, s.id AS sid, s.title
                 FROM qa_record q JOIN session s ON q.session_id = s.id
                 WHERE q.refused = 0 AND q.citations IS NOT NULL {where}
                 ORDER BY q.created_at"""
        where = "AND s.user_id = ?" if user_id is not None else ""
        params = (user_id,) if user_id is not None else ()
        rows = conn.execute(sql.format(where=where), params).fetchall()

        order: list[str] = []
        agg: dict[str, dict] = {}
        for r in rows:
            row = dict(r)
            try:
                cites = json.loads(row["citations"]) if row["citations"] else []
            except (json.JSONDecodeError, TypeError):
                cites = []
            seen: set[str] = set()  # 同一条回答内同一文件只计 1 次引用次数
            for c in cites:
                source = c.get("source") or ""
                if not source:
                    continue
                a = agg.get(source)
                if a is None:
                    a = {
                        "source": source,
                        "name": source.replace("\\", "/").rsplit("/", 1)[-1],
                        "type": _artifact_type(source),
                        "count": 0,
                        "sections": set(),
                        "last_time": row["created_at"],
                        "from_sessions": [],
                        "session_ids": [],
                    }
                    agg[source] = a
                    order.append(source)
                if source not in seen:
                    a["count"] += 1
                    seen.add(source)
                a["sections"].add(c.get("section") or "")
                # 最新时间覆盖（created_at 升序遍历，最后写入即最近）
                a["last_time"] = row["created_at"]
                if row["sid"] not in a["session_ids"]:
                    a["session_ids"].append(row["sid"])
                    a["from_sessions"].append(row["title"] or "（无标题）")

        result = []
        for src in order:
            a = agg[src]
            a["sections"] = len(a["sections"])
            result.append(a)
        # 最近引用的排前
        result.sort(key=lambda x: x["last_time"], reverse=True)
        return result
    finally:
        conn.close()


def get_user_by_username(db_path: str, username: str) -> dict | None:
    """按用户名查用户（FR-027，v0.4.6）：无则 None（login 供 bcrypt 校验用）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM user WHERE username = ?", (username,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_user(db_path: str, username: str, password_hash: str, role: str) -> dict:
    """创建用户（FR-027，v0.4.6）→ 返回含 id 的完整用户 dict。

    username UNIQUE 冲突抛 sqlite3.IntegrityError，由 auth.register 转
    ValueError（db 层保持原生异常语义，转换在业务层做）。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO user (username, password_hash, role, created_at) "
                "VALUES (?, ?, ?, ?)",
                (username, password_hash, role, now),
            )
        return {"id": cur.lastrowid, "username": username,
                "password_hash": password_hash, "role": role, "created_at": now}
    finally:
        conn.close()


def list_users(db_path: str) -> list[dict]:
    """全量用户列表（FR-027，v0.4.6）：id / 用户名 / 角色 / 创建时间。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT id, username, role, created_at FROM user ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def set_visibility(db_path: str, source: str, role: str) -> bool:
    """授权映射写入（FR-029，v0.4.6）：已存在返回 False（幂等），新增 True。

    幂等依赖 doc_visibility (source, role) 唯一索引（LLD §1.8，v0.4.6 修复）。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO doc_visibility (source, role) VALUES (?, ?)",
                (source, role),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def remove_visibility(db_path: str, source: str, role: str) -> int:
    """删除授权映射（FR-029，v0.4.6）：返回删除行数（0 = 本就不存在）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM doc_visibility WHERE source = ? AND role = ?",
                (source, role),
            )
        return cur.rowcount
    finally:
        conn.close()


def get_visibility(db_path: str, role: str) -> list[str]:
    """按角色查可见 source 列表（FR-029，v0.4.6）。

    admin 全可见由 auth.visible_sources 短路（返回 None 不过滤），不查本表。
    """
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT source FROM doc_visibility WHERE role = ? ORDER BY source",
            (role,),
        ).fetchall()
        return [r["source"] for r in rows]
    finally:
        conn.close()
