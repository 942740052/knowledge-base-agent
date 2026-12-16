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
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path

# 阶段3修复：init_db 并发保护（同路径只建一次表，见 init_db docstring）
_INIT_LOCK = threading.Lock()
_INIT_DONE: set[str] = set()

# CLI 无登录态时的默认归属用户（init_db 种子数据）
DEFAULT_USER_ID = 1
SESSION_TITLE_LEN = 20  # 会话标题截断长度（取首轮问题前 N 字）
# 置顶标记（v0.6.0）：存 title 前缀，避免改表结构
PIN_PREFIX = "📌"
# v1.20.2 乱码会话标题清洗：仅命中「整体由问号/空白构成」的标题
GARBLED_TITLE_FIX = "乱码输入测试（编码残留，原问题不可还原）"
_Q_MARK_TITLE = re.compile(r"^[\s?？]+$")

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
    -- v1.38.0：意图路由（kb/web/fallback/casual/tools/direct/refuse/clarify），
    -- 供历史回放还原真实来源徽标；旧记录为 NULL（前端回退到引用反推）
    route      TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_qa_session ON qa_record(session_id);
CREATE INDEX IF NOT EXISTS idx_vis_source ON doc_visibility(source);
-- (source, role) 唯一索引：INSERT OR IGNORE 幂等依赖唯一约束（v0.4.6 修复——
-- 无约束时每次授权都插新行，rowcount 恒 1、重复映射堆积，幂等失效）
CREATE UNIQUE INDEX IF NOT EXISTS idx_vis_source_role ON doc_visibility(source, role);
-- ===== v1.7 知识库管理四表（对齐 WeKnora：文件夹 / 文档元数据 / 切片真身 / 入库任务）=====
CREATE TABLE IF NOT EXISTS folder (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    parent_id  INTEGER REFERENCES folder(id),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS doc_meta (
    source      TEXT PRIMARY KEY,
    folder_id   INTEGER REFERENCES folder(id),
    status      TEXT NOT NULL DEFAULT 'indexed' CHECK(status IN ('pending','indexing','indexed','failed')),
    error       TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    indexed_at  TEXT
);
CREATE TABLE IF NOT EXISTS chunk (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_source   TEXT NOT NULL REFERENCES doc_meta(source),
    chunk_index  INTEGER NOT NULL,
    content      TEXT NOT NULL,
    section      TEXT,
    content_hash TEXT,
    chroma_id    TEXT,
    updated_at   TEXT NOT NULL,
    UNIQUE(doc_source, chunk_index)
);
CREATE TABLE IF NOT EXISTS ingest_task (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT NOT NULL,
    action      TEXT NOT NULL CHECK(action IN ('upload','reindex','delete')),
    status      TEXT NOT NULL DEFAULT 'running' CHECK(status IN ('running','done','failed')),
    stages      TEXT,
    error       TEXT,
    created_at  TEXT NOT NULL,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_chunk_doc ON chunk(doc_source);
CREATE INDEX IF NOT EXISTS idx_task_created ON ingest_task(created_at);
-- ===== v1.7 平台能力：用户长期记忆（WeKnora 记忆确认流）=====
CREATE TABLE IF NOT EXISTS memory (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES user(id),
    content           TEXT NOT NULL,
    source_session_id TEXT,
    status            TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','confirmed','rejected')),
    created_at        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memory_user ON memory(user_id, status);
-- ===== v1.7 Stage4：Wiki 页面与关联边（对齐 WeKnora 知识库 Wiki + 图谱）=====
CREATE TABLE IF NOT EXISTS wiki_page (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    title      TEXT NOT NULL,
    slug       TEXT NOT NULL UNIQUE,
    content_md TEXT,
    status     TEXT NOT NULL DEFAULT 'generating' CHECK(status IN ('generating','ready','failed')),
    sources    TEXT,
    error      TEXT,
    created_at TEXT NOT NULL,
    generation_mode TEXT NOT NULL DEFAULT 'unknown'
);
CREATE TABLE IF NOT EXISTS wiki_edge (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    src_page_id INTEGER NOT NULL REFERENCES wiki_page(id),
    dst_page_id INTEGER NOT NULL REFERENCES wiki_page(id),
    label       TEXT,
    UNIQUE(src_page_id, dst_page_id)
);
CREATE INDEX IF NOT EXISTS idx_edge_src ON wiki_edge(src_page_id);
-- ===== v1.8 StageA：模型配置（连接第三方 OpenAI 兼容模型，对齐 WeKnora 模型设置）=====
-- v1.8 约定变更：第三方模型的 base_url / api_key / model_name 存本表
-- （本地 SQLite，取代 FR-034「密钥只走环境变量」的对话模型范围）；
-- 列表接口永不回显 api_key 明文，只回 key_configured 布尔。
CREATE TABLE IF NOT EXISTS model_config (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    provider    TEXT NOT NULL DEFAULT 'openai-compatible',
    -- v1.47.0 API 协议格式：openai-chat / openai-responses / anthropic
    api_format  TEXT NOT NULL DEFAULT 'openai-chat',
    base_url    TEXT NOT NULL,
    api_key     TEXT NOT NULL DEFAULT '',
    model_name  TEXT NOT NULL,
    temperature REAL,
    is_default  INTEGER NOT NULL DEFAULT 0,
    -- v1.43.0 员工端模型归属：NULL=公共（全员可见），非 NULL=仅本人与 admin 可见
    owner_id    INTEGER REFERENCES user(id),
    creator_id  INTEGER REFERENCES user(id),
    created_at  TEXT NOT NULL
);
-- description 用全称避免 SQL 关键字 DESC；bindings 存 JSON 数组
-- （文档 source 列表，非空时对话检索限定在该范围内）；is_builtin=1
-- 为内置行（启动种子，禁止删除、允许改 prompt）。
CREATE TABLE IF NOT EXISTS agent (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    icon        TEXT NOT NULL DEFAULT 'bot',
    prompt      TEXT NOT NULL DEFAULT '',
    bindings    TEXT NOT NULL DEFAULT '[]',
    is_builtin  INTEGER NOT NULL DEFAULT 0,
    creator_id  INTEGER REFERENCES user(id),
    created_at  TEXT NOT NULL
);
-- ===== v1.8.2 智能体企业级配置（对齐 WeKnora 创建智能体全项）=====
-- ALTER 追加列在 init_db 内幂等执行（老库缺列补齐，见 _migrate_agent）。
-- mode：运行模式 fast（单轮直答）/ reasoning（改写 + 分步推理）
-- agent_type：rag（知识库）/ web（全网）/ hybrid（先库后网）
-- model_config_id：专属模型配置（NULL = 跟随全局默认）
-- tools / skills / mcp_servers / recommended_questions 均为 JSON 数组
-- ===== v1.10.0 消息用量统计（对齐 WeKnora 迁移 v12 message_usage）=====
-- 每轮问答一条：route / 生效模型名 / token 用量 / 全程耗时。
-- token 三列在上游未上报（离线假模型 / 部分 OpenAI 兼容实现）时存 NULL——
-- 宁可缺数不伪造，聚合口径 with_tokens 单列区分。
CREATE TABLE IF NOT EXISTS message_usage (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id        TEXT    NOT NULL REFERENCES session(id),
    user_id           INTEGER NOT NULL,
    route             TEXT,
    model_name        TEXT,
    prompt_tokens     INTEGER,
    completion_tokens INTEGER,
    total_tokens      INTEGER,
    duration_ms       INTEGER NOT NULL,
    created_at        TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_usage_session ON message_usage(session_id);
CREATE INDEX IF NOT EXISTS idx_usage_created ON message_usage(created_at);
-- ===== v1.12.0 自动化任务（对齐 WeKnora 迁移 v45–50 automations）=====
-- schedule_type：daily（每天 daily_time 'HH:MM' 本地时区）/ interval（每 interval_minutes 分钟）
CREATE TABLE IF NOT EXISTS automation (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    agent_id         INTEGER REFERENCES agent(id),
    question         TEXT    NOT NULL,
    schedule_type    TEXT    NOT NULL DEFAULT 'daily' CHECK(schedule_type IN ('daily','interval')),
    daily_time       TEXT,
    interval_minutes INTEGER NOT NULL DEFAULT 60,
    enabled          INTEGER NOT NULL DEFAULT 1,
    last_run_at      TEXT,
    last_status      TEXT,
    creator_id       INTEGER NOT NULL REFERENCES user(id),
    created_at       TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS automation_run (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    automation_id  INTEGER NOT NULL REFERENCES automation(id),
    status         TEXT NOT NULL CHECK(status IN ('running','done','failed')),
    session_id     TEXT,
    route          TEXT,
    answer_preview TEXT,
    error          TEXT,
    duration_ms    INTEGER,
    started_at     TEXT NOT NULL,
    finished_at    TEXT
);
CREATE INDEX IF NOT EXISTS idx_auto_run ON automation_run(automation_id);
-- ===== v1.12.0 通知中心（对齐 WeKnora notifications）=====
-- 逐用户落行（无广播歧义）：生产方为自动化执行与入库任务收口
CREATE TABLE IF NOT EXISTS notification (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    type       TEXT NOT NULL,
    title      TEXT NOT NULL,
    body       TEXT,
    read       INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notification(user_id, read);
-- ===== v1.12.0 会话收藏（对齐 WeKnora user/favorites）=====
-- target_type 预留扩展（v1.12 仅 session）；UNIQUE 幂等收藏
CREATE TABLE IF NOT EXISTS favorite (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES user(id),
    target_type TEXT NOT NULL DEFAULT 'session' CHECK(target_type IN ('session')),
    target_id   TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    UNIQUE(user_id, target_type, target_id)
);
-- ===== v1.13.0 MCP 服务注册中心（对齐 WeKnora mcp-services / 迁移 v22/v34）=====
-- 全局注册表：智能体通过 service_id 引用；连接测试落 tool_names/status
CREATE TABLE IF NOT EXISTS mcp_service (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    NOT NULL DEFAULT '',
    transport   TEXT    NOT NULL DEFAULT 'stdio' CHECK(transport IN ('stdio','sse','streamable_http','http')),
    command     TEXT    NOT NULL DEFAULT '',
    args        TEXT    NOT NULL DEFAULT '[]',
    url         TEXT    NOT NULL DEFAULT '',
    env_vars    TEXT    NOT NULL DEFAULT '{}',
    enabled     INTEGER NOT NULL DEFAULT 1,
    last_status TEXT,
    last_error  TEXT,
    tool_names  TEXT,
    checked_at  TEXT,
    creator_id  INTEGER REFERENCES user(id),
    created_at  TEXT    NOT NULL
);
-- ===== v1.13.0 联网搜索提供商（对齐 WeKnora web-search-providers）=====
-- is_default 全局唯一（set_default 事务内保证）；api_key 永不回显
CREATE TABLE IF NOT EXISTS search_provider (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    provider    TEXT    NOT NULL DEFAULT 'tavily' CHECK(provider IN ('tavily','serpapi','bing')),
    api_key     TEXT    NOT NULL DEFAULT '',
    base_url    TEXT    NOT NULL DEFAULT 'https://api.tavily.com',
    enabled     INTEGER NOT NULL DEFAULT 1,
    is_default  INTEGER NOT NULL DEFAULT 0,
    last_status TEXT,
    last_error  TEXT,
    checked_at  TEXT,
    creator_id  INTEGER REFERENCES user(id),
    created_at  TEXT    NOT NULL
);
-- ===== v1.17.0 多知识库注册表（对齐 WeKnora 多 KB 架构）=====
-- 每库独立 Chroma collection + 类型 + 分块参数；doc_meta.kb_id 归属
CREATE TABLE IF NOT EXISTS knowledge_base (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    description     TEXT    NOT NULL DEFAULT '',
    kb_type         TEXT    NOT NULL DEFAULT 'document' CHECK(kb_type IN ('document','faq')),
    collection_name TEXT    NOT NULL UNIQUE,
    chunk_size      INTEGER NOT NULL DEFAULT 600,
    chunk_overlap   INTEGER NOT NULL DEFAULT 100,
    enabled         INTEGER NOT NULL DEFAULT 1,
    creator_id      INTEGER REFERENCES user(id),
    created_at      TEXT    NOT NULL
);
-- ===== v1.22.0 评测集管理（FR-039）=====
-- 条目整体存 items_json（与 data/eval_dataset.json 元素结构一致），名称全局唯一
CREATE TABLE IF NOT EXISTS eval_set (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    NOT NULL DEFAULT '',
    items_json  TEXT    NOT NULL DEFAULT '[]',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);
-- ===== v1.23.3 员工花名册（工具真实化：query_employee 从静态演示表迁库）=====
CREATE TABLE IF NOT EXISTS employee (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    department  TEXT    NOT NULL DEFAULT '',
    title       TEXT    NOT NULL DEFAULT '',
    extension   TEXT    NOT NULL DEFAULT '',
    mobile      TEXT    NOT NULL DEFAULT '',
    email       TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL
);
-- ===== 阶段3 生产化：审计日志（append-only：触发器禁 UPDATE / DELETE）=====
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts_utc      TEXT NOT NULL,
    user_id     INTEGER,
    username    TEXT,
    ip          TEXT,
    ua          TEXT,
    action      TEXT NOT NULL,
    resource    TEXT,
    before_json TEXT,
    after_json  TEXT
);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_log(username, id);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log(action);
-- 触发器 DROP IF EXISTS 再 CREATE（幂等；防篡改：审计行只许追加）
DROP TRIGGER IF EXISTS audit_no_update;
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
DROP TRIGGER IF EXISTS audit_no_delete;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
-- ===== 阶段3 生产化：登录失败锁定计数（连续 5 次失败锁 15 分钟）=====
CREATE TABLE IF NOT EXISTS login_attempt (
    username     TEXT PRIMARY KEY,
    fail_count   INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT
);
"""


def get_conn(db_path: str) -> sqlite3.Connection:
    """连接 SQLite 业务库，行以 sqlite3.Row 取值（字段名访问）。

    注意：调用方负责 close（每函数短连接，见模块 docstring）。
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    # v1.50.0（上线前评审修复）：busy timeout 3s——多线程并发短写
    # （qa_record / usage / checkpoint）不再立刻抛 database is locked，
    # 避免叠加 audit 静默降级导致并发下静默丢数据
    conn = sqlite3.connect(db_path, timeout=3.0)
    conn.row_factory = sqlite3.Row
    return conn


# v1.8.2 智能体企业级配置列（(列名, 列定义)）：老库 ALTER 补齐，幂等
_AGENT_EXTRA_COLUMNS: list[tuple[str, str]] = [
    ("mode", "TEXT NOT NULL DEFAULT 'fast'"),
    ("agent_type", "TEXT NOT NULL DEFAULT 'rag'"),
    ("model_config_id", "INTEGER"),
    ("temperature", "REAL"),
    ("top_p", "REAL"),
    ("max_tokens", "INTEGER"),
    ("history_rounds", "INTEGER NOT NULL DEFAULT 6"),
    ("welcome_message", "TEXT NOT NULL DEFAULT ''"),
    ("recommended_questions", "TEXT NOT NULL DEFAULT '[]'"),
    ("kb_enabled", "INTEGER NOT NULL DEFAULT 1"),
    ("strict_kb", "INTEGER NOT NULL DEFAULT 0"),
    ("web_search", "INTEGER NOT NULL DEFAULT 0"),
    ("attachment_enabled", "INTEGER NOT NULL DEFAULT 1"),
    ("tools", "TEXT NOT NULL DEFAULT '[]'"),
    ("mcp_servers", "TEXT NOT NULL DEFAULT '[]'"),
    ("skills", "TEXT NOT NULL DEFAULT '[]'"),
    ("long_term_memory", "INTEGER NOT NULL DEFAULT 1"),
    ("enabled", "INTEGER NOT NULL DEFAULT 1"),
    ("sort_order", "INTEGER NOT NULL DEFAULT 0"),
    ("seed_version", "INTEGER NOT NULL DEFAULT 0"),
]


def _ensure_columns(conn: sqlite3.Connection, table: str,
                    cols: list[tuple[str, str]]) -> None:
    """通用幂等列补齐（v1.11.0，抽取自 _migrate_agent）：PRAGMA 读现有列，
    缺哪列 ALTER 加哪列。表结构变更统一走这里，避免逐表手写迁移。"""
    have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    for name, ddl in cols:
        if name not in have:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def _migrate_agent(conn: sqlite3.Connection) -> None:
    """老库 agent 表配置列补齐（v1.8.2，幂等）。

    项目纪律「表结构变更需在所有访问入口幂等初始化」：老库升级后
    agent 表没有 v1.8.2 的配置列，直接 SELECT 会 KeyError / 建表失败。
    """
    _ensure_columns(conn, "agent", _AGENT_EXTRA_COLUMNS)


# v1.11.0 入库增强列：chunk.questions（切片生成的问题 JSON）/ 
# doc_meta.summary + tags（文档摘要与标签）。幂等 ALTER 同 _migrate_agent。
_ENRICH_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "chunk": [("questions", "TEXT")],
    # v1.17.0：文档归属知识库（默认库 id=1，存量数据零迁移）
    "doc_meta": [("summary", "TEXT"), ("tags", "TEXT"), ("kb_id", "INTEGER DEFAULT 1")],
    # v1.18.1：回答反馈（👍1 / 👎-1 / NULL 未评；对齐 WeKnora 点赞/踩）
    # v1.38.0：意图路由列（可空；旧记录 NULL，前端按 citations 反推兜底）
    "qa_record": [("feedback", "INTEGER"), ("route", "TEXT")],
    # v1.48.0：folder.rules 分类规则（逗号分隔关键词，auto-classify 按此自动归类）
    "folder": [("rules", "TEXT")],
}


def init_db(db_path: str) -> None:
    """建表（幂等，IF NOT EXISTS）+ 种子用户（user 表为空时）。

    SqliteSaver 的 checkpoints 表由 LangGraph 首次运行自动创建，不在此建。

    阶段3修复：进程内锁 + 一次性缓存。此前每个请求都会重跑整段 DDL，
    并发请求同时执行「DROP TRIGGER → CREATE TRIGGER」会撞车
    （sqlite3.OperationalError: trigger audit_no_update already exists → 接口 500）。
    现同一路径只初始化一次；库文件被删（如演示重置）则自动重跑。
    """
    key = str(Path(db_path).resolve())
    if key in _INIT_DONE and Path(db_path).exists():
        return
    with _INIT_LOCK:
        if key in _INIT_DONE and Path(db_path).exists():
            return
        _init_db_once(db_path)
        _INIT_DONE.add(key)


def _init_db_once(db_path: str) -> None:
    """init_db 的实际建表体（串行执行，不做并发保护）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.executescript(_DDL)
            _migrate_agent(conn)  # v1.8.2：老库 agent 表配置列补齐（幂等）
            # v1.47.0：老库补 api_format 列（内置服务商按协议预填 base_url）
            _ensure_columns(conn, "model_config", [
                ("owner_id", "INTEGER"),  # v1.43.0
                ("api_format", "TEXT NOT NULL DEFAULT 'openai-chat'"),
            ])
            _ensure_columns(conn, "wiki_page", [("generation_mode", "TEXT NOT NULL DEFAULT 'unknown'")])
            for table, cols in _ENRICH_COLUMNS.items():  # v1.11.0：入库增强列
                _ensure_columns(conn, table, cols)
            if conn.execute("SELECT COUNT(*) FROM user").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO user (username, password_hash, role, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    ("cli_user", "(seed)", "admin", now),
                )
            # v1.17.0：默认知识库种子（幂等）——存量 collection 与文档归属于此
            if conn.execute("SELECT COUNT(*) FROM knowledge_base").fetchone()[0] == 0:
                conn.execute(
                    "INSERT INTO knowledge_base"
                    " (name, description, kb_type, collection_name, creator_id, created_at)"
                    " VALUES (?, ?, 'document', ?, 1, ?)",
                    ("默认知识库", "存量文档所在库（自动创建）",
                     "kb_collection", now),
                )
            # v1.22.0：评测集表为空时播种默认评测集（文件缺失/解析失败则跳过）
            if conn.execute("SELECT COUNT(*) FROM eval_set").fetchone()[0] == 0:
                _seed_default_eval_set(conn, now)
            # v1.23.3：员工表为空时播种花名册（query_employee 真实化，幂等）
            if conn.execute("SELECT COUNT(*) FROM employee").fetchone()[0] == 0:
                _SEED_EMPLOYEES = [
                    ("张伟", "算法部", "算法工程师", "8021"),
                    ("李娜", "产品部", "产品经理", "8032"),
                    ("王强", "运维部", "运维工程师", "8045"),
                    ("赵敏", "人力资源部", "HRBP", "8018"),
                ]
                for name, dept, title, ext in _SEED_EMPLOYEES:
                    conn.execute(
                        "INSERT INTO employee"
                        " (name, department, title, extension, created_at)"
                        " VALUES (?,?,?,?,?)", (name, dept, title, ext, now),
                    )
    finally:
        conn.close()


# 默认评测集文件（相对项目根）：data/eval_dataset.json
DEFAULT_EVAL_DATASET = "data/eval_dataset.json"
DEFAULT_EVAL_SET_NAME = "默认评测集（可编辑）"


def _seed_default_eval_set(conn: sqlite3.Connection, now: str) -> int | None:
    """把 data/eval_dataset.json 播种为默认评测集（FR-039，幂等）。

    仅在 eval_set 表为空时由 init_db 调用；文件缺失或解析失败返回 None，
    不阻断启动。播种结果可被管理员编辑/删除，删除后不会自动重建。
    """
    source = Path(__file__).resolve().parent.parent / DEFAULT_EVAL_DATASET
    if not source.exists():
        return None
    try:
        rows = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(rows, list):
        return None
    cur = conn.execute(
        "INSERT INTO eval_set (name, description, items_json, created_at, updated_at)"
        " VALUES (?, ?, ?, ?, ?)",
        (DEFAULT_EVAL_SET_NAME, "随项目内置的默认评测集（10 题），可编辑或删除",
         json.dumps(rows, ensure_ascii=False), now, now),
    )
    return cur.lastrowid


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


def get_session_user(db_path: str, session_id: str) -> int | None:
    """会话归属（v1.9.7）：返回 user_id；会话不存在返回 None。

    history 接口用它做归属校验，避免员工按 thread_id 读到他人问答历史。
    """
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT user_id FROM session WHERE id = ?", (session_id,)
        ).fetchone()
        return row["user_id"] if row else None
    finally:
        conn.close()


def get_session_title_raw(db_path: str, session_id: str) -> str | None:
    """会话原始标题（v1.10.0）：含置顶前缀原样返回；不存在返回 None。

    分叉端点取源标题派生「（分支）」标题用——rename/session 展示口径
    都会剥前缀，这里需要原始值。
    """
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT title FROM session WHERE id = ?", (session_id,)
        ).fetchone()
        return row["title"] if row else None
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


def _is_qmark_placeholder(title: str | None) -> bool:
    """标题是否「问号占位」（v1.20.2）：整体只由半角/全角问号与空白构成。

    保守匹配——「这是什么？？？」这类正常问句不命中，避免全表模糊替换。
    带置顶前缀（📌????）的标题不命中，需人工确认后再处置。
    """
    return bool(title) and bool(_Q_MARK_TITLE.fullmatch(title))


def scan_garbled_sessions(db_path: str) -> list[dict]:
    """扫描问号占位标题的会话（v1.20.2，只读）。

    SQL 先粗筛含问号的标题（收窄范围），再用 `_is_qmark_placeholder`
    精确判定；附带归属用户名与问答条数（LEFT JOIN，零消息也会列出）。
    """
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT s.id, s.title, s.user_id, u.username,
                      COUNT(q.id) AS messages
               FROM session s
               LEFT JOIN qa_record q ON q.session_id = s.id
               LEFT JOIN user u ON u.id = s.user_id
               WHERE s.title IS NOT NULL
                 AND (s.title LIKE '%?%' OR s.title LIKE '%？%')
               GROUP BY s.id
               ORDER BY s.updated_at DESC""",
        ).fetchall()
        return [dict(r) for r in rows if _is_qmark_placeholder(r["title"])]
    finally:
        conn.close()


def cleanup_garbled_sessions(db_path: str, apply: bool = False) -> dict:
    """清洗问号占位标题（v1.20.2）：默认 dry-run，`apply=True` 才写库。

    处置口径：
    - 有问答记录 → 标题改为 GARBLED_TITLE_FIX（说明原问题不可还原）；
    - 无问答记录的空壳 → 仅标记 manual（只列出，提示人工确认，不自动删）。
    写库按 id + 旧标题双条件精确更新（同一会话重复执行幂等，第二次 0 条）。

    Returns:
        {"db", "apply", "candidates": [...], "updated": 实际更新行数}
    """
    rows = scan_garbled_sessions(db_path)
    items = []
    for r in rows:
        has_msg = int(r["messages"] or 0) > 0
        items.append({
            "id": r["id"],
            "owner": r["username"] or f"user#{r['user_id']}",
            "user_id": r["user_id"],
            "old_title": r["title"],
            "messages": int(r["messages"] or 0),
            "action": "rename" if has_msg else "manual",
            "new_title": GARBLED_TITLE_FIX if has_msg else None,
        })

    updated = 0
    if apply:
        conn = get_conn(db_path)
        try:
            with conn:
                for it in items:
                    if it["action"] != "rename":
                        continue
                    cur = conn.execute(
                        "UPDATE session SET title = ? WHERE id = ? AND title = ?",
                        (it["new_title"], it["id"], it["old_title"]),
                    )
                    updated += cur.rowcount
        finally:
            conn.close()
    return {"db": db_path, "apply": apply, "candidates": items, "updated": updated}


def save_qa_record(
    db_path: str,
    session_id: str,
    question: str,
    answer: str,
    refused: bool,
    citations: list[dict] | None,
    route: str | None = None,
) -> None:
    """问答审计落库（FR-021）：每轮问答（含拒答/闲聊）一条记录。

    citations：引用明细 [{"no":1,"source":"...","section":"..."}]，
    非 None 时 json.dumps 序列化存储，None 存 NULL。
    route（v1.38.0）：意图路由原值（kb/web/fallback/casual/tools/direct/
    refuse/clarify），供历史回放还原来源徽标；None 表示旧调用方未传，
    落 NULL，前端按引用反推兜底。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO qa_record
                   (session_id, question, answer, refused, citations, route, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id,
                    question,
                    answer,
                    int(bool(refused)),
                    json.dumps(citations, ensure_ascii=False) if citations else None,
                    route,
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


def session_trend_stats(db_path: str, days: int = 14) -> dict:
    """会话趋势统计（v1.49.0，管理总览）：近 N 天按 updated_at 落日的每日
    活跃会话数 + 会话总数，服务端聚合。

    替代总览页 `GET /sessions?limit=500` 全量拉取 + 前端遍历聚合的旧实现：
    响应从 O(500 行) 降到 N 个数字，且消除 500 行截断失真（14 天会话总数
    超过 500 时旧实现更早的天数被截断，柱状图呈假性下降）。日期口径用
    Python 本地时间计算 since，与 updated_at 的落库时区（本地 now）一致，
    避免 SQLite date('now')（UTC）在 0-8 点产生跨日偏移。
    """
    days = max(1, min(days, 90))
    since = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT date(updated_at) AS day, COUNT(*) AS n
               FROM session
               WHERE date(updated_at) >= ?
               GROUP BY day""",
            (since,),
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM session").fetchone()[0]
    finally:
        conn.close()
    by_day = {r["day"]: r["n"] for r in rows}
    out = []
    for i in range(days - 1, -1, -1):
        dt = datetime.now() - timedelta(days=i)
        day = dt.strftime("%Y-%m-%d")
        out.append({"day": day, "label": dt.strftime("%m-%d"),
                    "n": by_day.get(day, 0)})
    return {"total": total, "days": out}


def route_stats(db_path: str, hours: int = 24) -> dict:
    """路由分布统计（v1.52.0，管理端网关拓扑页）：近 N 小时 qa_record
    按 route 聚合的次数 / 占比 / 拒答子计数，服务端聚合。

    口径（LLD §21.1）：覆盖全部落库问答（与 timing.jsonl 只覆盖计时样本
    分离，不双计）；v1.38.0 之前旧记录 route 为 NULL，归入 "unknown" 保留
    透明度；时间比较用本地时间 ISO 字符串（与 created_at 落库格式一致，
    同 session_trend_stats 的本地时区口径）。items 按 count 降序。
    """
    hours = max(1, min(hours, 720))
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT route, COUNT(*) AS n, COALESCE(SUM(refused), 0) AS refused
               FROM qa_record
               WHERE created_at >= ?
               GROUP BY route""",
            (since,),
        ).fetchall()
        total = conn.execute(
            "SELECT COUNT(*) FROM qa_record WHERE created_at >= ?", (since,)
        ).fetchone()[0]
    finally:
        conn.close()
    refused_total = 0
    items = []
    for r in sorted(rows, key=lambda r: r["n"], reverse=True):
        route = r["route"] if r["route"] else "unknown"
        n, refused = int(r["n"]), int(r["refused"])
        refused_total += refused
        items.append({
            "route": route,
            "count": n,
            "ratio": round(n / total, 4) if total else 0.0,
            "refused": refused,
            "refuse_rate": round(refused / n, 4) if n else 0.0,
        })
    return {
        "total": total,
        "refuse_rate": round(refused_total / total, 4) if total else 0.0,
        "items": items,
    }


def get_history(db_path: str, session_id: str) -> list[dict]:
    """单会话历史（FR-014）：按提问顺序（id 升序），citations 反序列化。

    v1.10.0：增加 `turn_id`（qa_record.id）——会话分叉按轮选择 / 前端定位。
    """
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT id AS turn_id, question, answer, refused, citations, route,
                      feedback, created_at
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


def count_turns(db_path: str, session_id: str) -> int:
    """会话问答轮数（v1.10.0）：标题自动生成的「首轮」判定依据。"""
    conn = get_conn(db_path)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM qa_record WHERE session_id = ?", (session_id,)
        ).fetchone()[0]
    finally:
        conn.close()


# ===== v1.10.0 消息用量统计（对齐 WeKnora message_usage）=====

def save_message_usage(
    db_path: str,
    session_id: str,
    user_id: int,
    route: str | None,
    model_name: str | None,
    usage: dict | None,
    duration_ms: int,
) -> None:
    """一轮问答一条用量记录（v1.10.0，v1.19.5 修复口径）。

    usage 兼容两种上游键名：LangChain `usage_metadata`
    （`input_tokens` / `output_tokens` / `total_tokens`）与 OpenAI 原生
    （`prompt_tokens` / `completion_tokens` / `total_tokens`）。v1.10–v1.19.4
    只读 prompt/completion，导致 LangChain 流式场景细分列恒为 NULL。
    任一键缺失或值为 None 时对应列存 NULL（上游未上报 ≠ 0，聚合口径
    with_tokens 区分）；total 缺失但 input/output 均上报时按和补齐。
    """
    from obs.usage import normalize_usage

    reported = normalize_usage(usage)

    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO message_usage
                   (session_id, user_id, route, model_name,
                    prompt_tokens, completion_tokens, total_tokens,
                    duration_ms, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    session_id, user_id, route, model_name,
                    reported.get("input_tokens"), reported.get("output_tokens"),
                    reported.get("total_tokens"), int(duration_ms), now,
                ),
            )
    finally:
        conn.close()


def usage_summary(
    db_path: str,
    user_id: int | None = None,
    days: int = 30,
) -> dict:
    """用量聚合：总量、路由和日期序列使用同一个本地日历区间。

    user_id 为 None 时不过滤（admin 全量口径，同 list_sessions）。
    token 三列 NULL（上游未上报）不计入 token 合计，轮次照计。
    """
    today = datetime.now().date()
    days = max(1, int(days))
    start = today - timedelta(days=days - 1)
    end = today + timedelta(days=1)
    user_filter = "AND user_id = ?" if user_id is not None else ""
    params = (start.isoformat(), end.isoformat())
    if user_id is not None:
        params += (user_id,)
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            f"""SELECT substr(created_at, 1, 10) AS day,
                       COALESCE(NULLIF(route, ''), 'unknown') AS route,
                       COUNT(*) AS turns, COUNT(total_tokens) AS with_tokens,
                       COALESCE(SUM(CASE WHEN total_tokens IS NOT NULL THEN prompt_tokens END), 0)
                           AS prompt_tokens,
                       COALESCE(SUM(CASE WHEN total_tokens IS NOT NULL THEN completion_tokens END), 0)
                           AS completion_tokens,
                       COALESCE(SUM(total_tokens), 0) AS total_tokens,
                       COALESCE(SUM(duration_ms), 0) AS duration_ms_total
                FROM message_usage
                WHERE created_at >= ? AND created_at < ? {user_filter}
                GROUP BY day, COALESCE(NULLIF(route, ''), 'unknown')""",
            params,
        ).fetchall()
    finally:
        conn.close()

    by_day = {}
    for offset in range(days):
        day = (start + timedelta(days=offset)).isoformat()
        by_day[day] = {"day": day, "turns": 0, "with_tokens": 0, "total_tokens": 0}
    totals = dict.fromkeys(("turns", "with_tokens", "prompt_tokens", "completion_tokens",
                            "total_tokens", "duration_ms_total"), 0)
    by_route = {}
    for row in rows:
        for key in totals:
            totals[key] += row[key]
        day_bucket = by_day[row["day"]]
        route = row["route"]
        route_bucket = by_route.setdefault(route, {"route": route, "turns": 0, "total_tokens": 0})
        for key in ("turns", "total_tokens"):
            day_bucket[key] += row[key]
            route_bucket[key] += row[key]
        day_bucket["with_tokens"] += row["with_tokens"]

    totals["avg_duration_ms"] = (
        round(totals["duration_ms_total"] / totals["turns"]) if totals["turns"] else 0
    )
    return {
        "window": {"start_day": start.isoformat(), "end_day": today.isoformat()},
        "totals": totals,
        "by_route": sorted(by_route.values(), key=lambda item: (-item["turns"], item["route"])),
        "by_day": list(by_day.values()),
    }


# ===== v1.10.0 会话分叉（对齐 WeKnora session_fork）=====

def fork_session(
    db_path: str,
    session_id: str,
    upto_turns: int | None,
    new_title: str,
    owner_user_id: int | None = None,
) -> tuple[str, int] | None:
    """复制源会话前 upto_turns 轮问答到新会话（v1.10.0）。

    - 新会话 id = 新 uuid（thread_id 语义不变）；归属 = 分叉者
      （owner_user_id，缺省沿用源会话 user_id）——admin 分叉他人会话时
      副本归 admin，续聊才可见；
    - upto_turns=None 复制全部；按 qa_record.id 升序取前 N 轮；
    - 会话不存在返回 None；返回 (新会话id, 复制轮数)。
    多轮上下文由调用方以图输入播种（见 api/chat.py 分叉检测）。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            src = conn.execute(
                "SELECT user_id FROM session WHERE id = ?", (session_id,)
            ).fetchone()
            if src is None:
                return None
            rows = conn.execute(
                """SELECT question, answer, refused, citations, created_at
                   FROM qa_record WHERE session_id = ? ORDER BY id""",
                (session_id,),
            ).fetchall()
            if upto_turns is not None:
                rows = rows[: max(0, int(upto_turns))]
            new_id = uuid.uuid4().hex
            now = datetime.now().isoformat(timespec="seconds")
            conn.execute(
                """INSERT INTO session (id, user_id, title, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (new_id, owner_user_id or src["user_id"], new_title, now, now),
            )
            conn.executemany(
                """INSERT INTO qa_record
                   (session_id, question, answer, refused, citations, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                [
                    (new_id, r["question"], r["answer"], r["refused"],
                     r["citations"], r["created_at"])
                    for r in rows
                ],
            )
        return new_id, len(rows)
    finally:
        conn.close()


# ===== v1.10.0 问答内容搜索（对齐 WeKnora messages/search）=====

SEARCH_SNIPPET_LEN = 80  # 回答摘要长度（搜索结果卡展示用）


def search_qa_records(
    db_path: str,
    user_id: int | None,
    query: str,
    limit: int = 20,
) -> list[dict]:
    """问答内容搜索（v1.10.0）：question/answer LIKE 匹配，按时间倒序。

    user_id 为 None 时不过滤（admin 全量）；返回条目携带
    session_id/session_title 供前端跳转会话，answer 截
    SEARCH_SNIPPET_LEN 字摘要（命中词附近不保证，全量预览走历史接口）。
    """
    query = (query or "").strip()
    if not query:
        return []
    conn = get_conn(db_path)
    try:
        where = "WHERE s.user_id = ?" if user_id is not None else ""
        params: tuple = (user_id,) if user_id is not None else ()
        like = f"%{query}%"
        rows = conn.execute(
            f"""SELECT q.id AS turn_id, q.session_id, s.title AS session_title,
                       q.question, q.answer, q.refused, q.created_at
                FROM qa_record q JOIN session s ON q.session_id = s.id
                {where}
                {"AND" if where else "WHERE"} (q.question LIKE ? OR q.answer LIKE ?)
                ORDER BY q.created_at DESC, q.id DESC
                LIMIT ?""",
            (*params, like, like, max(1, min(limit, 100))),
        ).fetchall()
        results = []
        for r in rows:
            item = dict(r)
            item["refused"] = bool(item["refused"])
            answer = item["answer"] or ""
            item["snippet"] = answer[:SEARCH_SNIPPET_LEN]
            results.append(item)
        return results
    finally:
        conn.close()


def set_qa_feedback(
    db_path: str, session_id: str, question: str, value: int,
) -> bool:
    """回答反馈（v1.18.1，对齐 WeKnora 点赞/踩）：按 (session_id, question)
    定位本轮记录（final 事件不含 qa_record id；问题文本在会话内天然唯一）。

    value：1 有用 / -1 无效 / 0 取消（置 NULL）。返回是否更新。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE qa_record SET feedback = ? WHERE session_id = ? AND question = ?",
                (value if value else None, session_id, question),
            )
        return cur.rowcount > 0
    finally:
        conn.close()



_ARTIFACT_TYPE_BY_EXT = {
    ".md": "文档", ".txt": "文档", ".doc": "文档", ".docx": "文档", ".pdf": "文档",
    ".xls": "表格", ".xlsx": "表格",
    ".csv": "数据", ".json": "数据", ".jsonl": "数据", ".xml": "数据", ".yaml": "数据", ".yml": "数据",
    ".ppt": "演示文稿", ".pptx": "演示文稿",
    ".png": "图片", ".jpg": "图片", ".jpeg": "图片", ".gif": "图片", ".svg": "图片", ".webp": "图片",
    ".html": "网页", ".htm": "网页",
}


def _artifact_type(source: str) -> str:
    """按来源推断产物类型：URL → 网页（联网检索引用）；扩展名映射；兜底「文档」。"""
    s = (source or "").strip()
    if s.startswith(("http://", "https://")):
        return "网页"
    ext = s.rsplit(".", 1)[-1].lower() if "." in s else ""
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
            # v1.19.4：网页类产物（URL 来源）的可读名称用页面标题——
            # URL 尾段（watch?v=… / 哈希文件名）不可读，标题存在 section 集合里
            if a["type"] == "网页":
                title = next((t for t in sorted(a["sections"]) if t), "")
                if title:
                    a["name"] = title[:60]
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


def get_user_by_id(db_path: str, user_id: int) -> dict | None:
    """按 id 取用户（v1.19.4 用户与权限管理用）。"""
    conn = get_conn(db_path)
    try:
        r = conn.execute(
            "SELECT id, username, role, created_at FROM user WHERE id = ?",
            (user_id,),
        ).fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


def update_user_role(db_path: str, user_id: int, role: str) -> dict | None:
    """角色变更（v1.19.4）：员工↔管理员升降级。目标不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE user SET role = ? WHERE id = ?", (role, user_id)
            )
            if cur.rowcount == 0:
                return None
        return get_user_by_id(db_path, user_id)
    finally:
        conn.close()


def update_user_password(db_path: str, user_id: int, password_hash: str) -> bool:
    """密码重置（v1.19.4）：管理员在用户与权限页重置任意账号密码。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE user SET password_hash = ? WHERE id = ?",
                (password_hash, user_id),
            )
            return cur.rowcount > 0
    finally:
        conn.close()


# ===== v1.19.4 自定义技能（skill 表）：内置技能仍在 agent/skills.py 代码注册，
# 自定义技能入库存放，注册表 = 内置 + 自定义合并（list_custom_skills）=====
def _ensure_skill_table(conn) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS skill (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            skill_id TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            desc TEXT NOT NULL DEFAULT '',
            prompt TEXT NOT NULL,
            created_at TEXT NOT NULL)"""
    )


def list_custom_skills(db_path: str) -> list[dict]:
    conn = get_conn(db_path)
    try:
        with conn:
            _ensure_skill_table(conn)
        rows = conn.execute(
            "SELECT skill_id, name, desc, prompt FROM skill ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def create_custom_skill(db_path: str, skill_id: str, name: str,
                        desc: str, prompt: str) -> dict:
    """新增自定义技能（skill_id UNIQUE 冲突抛 sqlite3.IntegrityError）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            _ensure_skill_table(conn)
            conn.execute(
                "INSERT INTO skill (skill_id, name, desc, prompt, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (skill_id, name, desc, prompt, now),
            )
        return {"skill_id": skill_id, "name": name, "desc": desc, "prompt": prompt}
    finally:
        conn.close()


def delete_custom_skill(db_path: str, skill_id: str) -> bool:
    conn = get_conn(db_path)
    try:
        with conn:
            _ensure_skill_table(conn)
            cur = conn.execute("DELETE FROM skill WHERE skill_id = ?", (skill_id,))
            return cur.rowcount > 0
    finally:
        conn.close()


def update_custom_skill(db_path: str, skill_id: str, new_skill_id: str,
                        name: str, desc: str, prompt: str) -> dict | None:
    """更新自定义技能（含 skill_id 改名；目标不存在返回 None）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            _ensure_skill_table(conn)
            cur = conn.execute(
                "UPDATE skill SET skill_id = ?, name = ?, desc = ?, prompt = ? "
                "WHERE skill_id = ?",
                (new_skill_id, name, desc, prompt, skill_id),
            )
            if cur.rowcount == 0:
                return None
        row = conn.execute(
            "SELECT skill_id, name, desc, prompt FROM skill WHERE skill_id = ?",
            (new_skill_id,),
        ).fetchone()
        return dict(row) if row else None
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


# ===== v1.7 知识库管理（folder / doc_meta / chunk / ingest_task）=====


def upsert_doc_meta(
    db_path: str,
    source: str,
    status: str,
    error: str | None = None,
    chunk_count: int | None = None,
) -> None:
    """文档元数据登记 / 刷新（v1.7）：首次插入、后续按 status 更新。

    status='indexed' 时刷新 indexed_at；chunk_count 传 None 不覆盖
    （failed 时保留上次成功值，避免列表清零闪烁）。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO doc_meta (source, status, error, chunk_count, created_at, indexed_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(source) DO UPDATE SET
                     status = excluded.status,
                     error = excluded.error,
                     chunk_count = COALESCE(excluded.chunk_count, doc_meta.chunk_count),
                     indexed_at = CASE WHEN excluded.status = 'indexed'
                                       THEN excluded.indexed_at ELSE doc_meta.indexed_at END""",
                (source, status, error, chunk_count if chunk_count is not None else 0,
                 now, now if status == "indexed" else None),
            )
    finally:
        conn.close()


def list_doc_meta(db_path: str) -> dict[str, dict]:
    """全部文档元数据（v1.7）：source → 行 dict，供文档列表合并展示。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute("SELECT * FROM doc_meta").fetchall()
        return {r["source"]: dict(r) for r in rows}
    finally:
        conn.close()


def delete_doc_meta(db_path: str, source: str) -> None:
    """删除文档元数据与切片真身（v1.7）：删除向量后同步调用（手动级联）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute("DELETE FROM chunk WHERE doc_source = ?", (source,))
            conn.execute("DELETE FROM doc_meta WHERE source = ?", (source,))
    finally:
        conn.close()


def set_doc_folder(db_path: str, source: str, folder_id: int | None) -> bool:
    """文档归类（v1.7）：设置 / 清除所属文件夹。返回是否更新成功。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE doc_meta SET folder_id = ? WHERE source = ?",
                (folder_id, source),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def folder_exists(db_path: str, folder_id: int) -> bool:
    """文件夹是否存在（v1.9.7）：文档归类前校验，防止悬空 folder_id。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT 1 FROM folder WHERE id = ?", (folder_id,)).fetchone()
        return row is not None
    finally:
        conn.close()


def create_folder(db_path: str, name: str, parent_id: int | None = None,
                  rules: str | None = None) -> dict:
    """创建文件夹（v1.7；v1.48.0 支持 rules 分类规则）→ 返回含 id 的完整行。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO folder (name, parent_id, rules, created_at) VALUES (?, ?, ?, ?)",
                (name, parent_id, rules, now),
            )
        return {"id": cur.lastrowid, "name": name, "parent_id": parent_id,
                "rules": rules, "created_at": now}
    finally:
        conn.close()


def list_folders(db_path: str) -> list[dict]:
    """文件夹列表（v1.7）：附带各文件夹直接挂载的文档数；v1.48.0 附 rules。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT f.id, f.name, f.parent_id, f.rules, f.created_at,
                      COUNT(m.source) AS doc_count
               FROM folder f
               LEFT JOIN doc_meta m ON m.folder_id = f.id
               GROUP BY f.id
               ORDER BY f.created_at"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def rename_folder(db_path: str, folder_id: int, name: str) -> bool:
    """重命名文件夹（v1.7）。返回是否更新成功。"""
    name = (name or "").strip()
    if not name:
        return False
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE folder SET name = ? WHERE id = ?", (name, folder_id)
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def set_folder_rules(db_path: str, folder_id: int, rules: str | None) -> bool:
    """设置文件夹分类规则（v1.48.0）：逗号分隔关键词；None/空串 = 清除规则。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE folder SET rules = ? WHERE id = ?", (rules, folder_id)
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_folder(db_path: str, folder_id: int) -> bool:
    """删除文件夹（v1.7）：子文件夹上提为同级父节点，文档归位「未分类」。

    SQLite 默认不开外键级联（每连接 PRAGMA 才生效），此处手动处理，
    语义与 UI 预期一致——删目录不连带删文档。
    """
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT parent_id FROM folder WHERE id = ?", (folder_id,)
        ).fetchone()
        if row is None:
            return False
        with conn:
            conn.execute(
                "UPDATE folder SET parent_id = ? WHERE parent_id = ?",
                (row["parent_id"], folder_id),
            )
            conn.execute(
                "UPDATE doc_meta SET folder_id = NULL WHERE folder_id = ?",
                (folder_id,),
            )
            conn.execute("DELETE FROM folder WHERE id = ?", (folder_id,))
        return True
    finally:
        conn.close()


def replace_chunks(db_path: str, source: str, rows: list[dict]) -> int:
    """切片真身双写（v1.7）：整文档替换（先删后插，与向量库先删后入对齐）。

    rows: [{"chunk_index", "content", "section", "content_hash", "chroma_id"}]。
    doc_meta 不存在时自动补建（indexed）——兼容 build 首库等旁路入口。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """INSERT INTO doc_meta (source, status, created_at, indexed_at, chunk_count)
                   VALUES (?, 'indexed', ?, ?, ?)
                   ON CONFLICT(source) DO NOTHING""",
                (source, now, now, len(rows)),
            )
            conn.execute("DELETE FROM chunk WHERE doc_source = ?", (source,))
            conn.executemany(
                """INSERT INTO chunk
                   (doc_source, chunk_index, content, section, content_hash, chroma_id,
                    questions, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (source, r["chunk_index"], r["content"], r.get("section") or "",
                     r.get("content_hash"), r.get("chroma_id"),
                     json.dumps(r["questions"], ensure_ascii=False)
                     if r.get("questions") else None, now)
                    for r in rows
                ],
            )
            conn.execute(
                "UPDATE doc_meta SET chunk_count = ?, indexed_at = ? WHERE source = ?",
                (len(rows), now, source),
            )
        return len(rows)
    finally:
        conn.close()


def get_chunks(db_path: str, source: str) -> list[dict]:
    """切片真身列表（v1.7）：按 chunk_index 升序，供切片抽屉浏览。

    v1.11.0：questions 反序列化为 list（NULL/旧索引 → []）。
    """
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT id, chunk_index, section, content, content_hash, questions, updated_at
               FROM chunk WHERE doc_source = ? ORDER BY chunk_index""",
            (source,),
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            try:
                item["questions"] = json.loads(item["questions"]) if item["questions"] else []
            except (json.JSONDecodeError, TypeError):
                item["questions"] = []
            out.append(item)
        return out
    finally:
        conn.close()


def get_chunk(db_path: str, chunk_id: int) -> dict | None:
    """按 id 查切片（v1.7）：切片编辑前取旧行（content_hash 对比 / 重嵌入定位）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT * FROM chunk WHERE id = ?", (chunk_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_chunk_content(db_path: str, chunk_id: int, content: str, content_hash: str) -> dict | None:
    """切片编辑落库（v1.7）：更新内容 / 哈希 / 时间，返回定位信息供重嵌入。

    v1.11.0：内容已变 → 生成的问题失效，questions 置 NULL（重索引重新
    生成；重嵌入走原文，问题增强不适用于手工改写的切片）。

    Returns:
        {"doc_source", "chunk_index", "section", "chroma_id"}；切片不存在返回 None。
        Chroma 侧同 chroma_id 覆盖由调用方（api/docs.py）执行。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE chunk SET content = ?, content_hash = ?, questions = NULL, "
                "updated_at = ? WHERE id = ?",
                (content, content_hash, now, chunk_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT doc_source, chunk_index, section, chroma_id FROM chunk WHERE id = ?",
                (chunk_id,),
            ).fetchone()
        return dict(row)
    finally:
        conn.close()


def set_doc_enrich(db_path: str, source: str, summary: str, tags: list[str]) -> bool:
    """写入文档摘要与标签（v1.11.0，对齐 WeKnora knowledge_profiles）。

    doc_meta 无此行（CLI 老文档未重索引）返回 False，调用方自行降级。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE doc_meta SET summary = ?, tags = ? WHERE source = ?",
                (summary, json.dumps(tags, ensure_ascii=False), source),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def clear_doc_enrich(db_path: str, source: str) -> None:
    """清空文档摘要与标签（v1.11.0）：refresh-meta 重生成前置 / 失败回退。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                "UPDATE doc_meta SET summary = NULL, tags = NULL WHERE source = ?",
                (source,),
            )
    finally:
        conn.close()


def create_task(db_path: str, source: str, action: str) -> int:
    """登记入库任务（v1.7）：action ∈ upload/reindex/delete。返回任务 id。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO ingest_task (source, action, status, created_at) "
                "VALUES (?, ?, 'running', ?)",
                (source, action, now),
            )
        return cur.lastrowid
    finally:
        conn.close()


def finish_task(
    db_path: str,
    task_id: int,
    status: str,
    stages: list[dict] | None = None,
    error: str | None = None,
) -> None:
    """任务收口（v1.7）：status ∈ done/failed，stages 为阶段时间线 JSON。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """UPDATE ingest_task
                   SET status = ?, stages = ?, error = ?, finished_at = ?
                   WHERE id = ?""",
                (status,
                 json.dumps(stages, ensure_ascii=False) if stages else None,
                 error, now, task_id),
            )
    finally:
        conn.close()


def list_tasks(db_path: str, limit: int = 50) -> list[dict]:
    """入库任务列表（v1.7）：最近优先，stages 反序列化为列表。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM ingest_task ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            try:
                item["stages"] = json.loads(item["stages"]) if item["stages"] else []
            except (json.JSONDecodeError, TypeError):
                item["stages"] = []
            items.append(item)
        return items
    finally:
        conn.close()


# ===== v1.7 用户长期记忆（memory 表）=====


def create_memory(db_path: str, user_id: int, content: str,
                  source_session_id: str | None = None) -> int:
    """登记待确认记忆（v1.7）：Agent 抽取产出，status=pending。返回记忆 id。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO memory (user_id, content, source_session_id, status, created_at) "
                "VALUES (?, ?, ?, 'pending', ?)",
                (user_id, content, source_session_id, now),
            )
        return cur.lastrowid
    finally:
        conn.close()


def list_memories(db_path: str, user_id: int, status: str | None = None) -> list[dict]:
    """用户记忆列表（v1.7）：status 过滤可选，新→旧排序。"""
    conn = get_conn(db_path)
    try:
        if status:
            rows = conn.execute(
                "SELECT * FROM memory WHERE user_id = ? AND status = ? ORDER BY id DESC",
                (user_id, status),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memory WHERE user_id = ? ORDER BY id DESC", (user_id,)
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_memory(db_path: str, memory_id: int, user_id: int,
                  content: str | None = None, status: str | None = None) -> bool:
    """更新记忆（v1.7）：内容编辑与状态流转（confirm/reject）共用。

    user_id 限定归属——用户只能操作自己的记忆。返回是否更新成功。
    """
    sets, args = [], []
    if content is not None:
        content = content.strip()
        if not content:
            return False
        sets.append("content = ?")
        args.append(content)
    if status is not None:
        if status not in ("pending", "confirmed", "rejected"):
            return False
        sets.append("status = ?")
        args.append(status)
    if not sets:
        return False
    args += [memory_id, user_id]
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE memory SET {', '.join(sets)} WHERE id = ? AND user_id = ?", args
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_memory(db_path: str, memory_id: int, user_id: int) -> bool:
    """删除记忆（v1.7）：user_id 限定归属。返回是否删除成功。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM memory WHERE id = ? AND user_id = ?", (memory_id, user_id)
            )
        return cur.rowcount > 0
    finally:
        conn.close()


# ===== v1.7 Wiki 页面（wiki_page / wiki_edge）=====


def create_wiki_page(db_path: str, title: str, sources: list[str]) -> dict:
    """登记 Wiki 页（v1.7）：status=generating，slug 取 wiki-{id}（建行后回填）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO wiki_page (title, slug, status, sources, created_at) "
                "VALUES (?, '', 'generating', ?, ?)",
                (title, json.dumps(sources, ensure_ascii=False), now),
            )
            pid = cur.lastrowid
            conn.execute("UPDATE wiki_page SET slug = ? WHERE id = ?", (f"wiki-{pid}", pid))
        return {"id": pid, "title": title, "slug": f"wiki-{pid}",
                "status": "generating", "sources": sources, "created_at": now}
    finally:
        conn.close()


def list_wiki_pages(db_path: str) -> list[dict]:
    """Wiki 页列表（v1.7）：新→旧，sources 反序列化，附出链数。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT p.id, p.title, p.slug, p.status, p.sources, p.error, p.created_at,
                      p.generation_mode,
                      (SELECT COUNT(*) FROM wiki_edge e WHERE e.src_page_id = p.id) AS links
               FROM wiki_page p ORDER BY p.id DESC"""
        ).fetchall()
        items = []
        for r in rows:
            item = dict(r)
            try:
                item["sources"] = json.loads(item["sources"]) if item["sources"] else []
            except (json.JSONDecodeError, TypeError):
                item["sources"] = []
            items.append(item)
        return items
    finally:
        conn.close()


def get_wiki_page(db_path: str, page_id: int) -> dict | None:
    """Wiki 页详情（v1.7）：含 content_md 全文与 sources 列表。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT * FROM wiki_page WHERE id = ?", (page_id,)).fetchone()
        if row is None:
            return None
        item = dict(row)
        try:
            item["sources"] = json.loads(item["sources"]) if item["sources"] else []
        except (json.JSONDecodeError, TypeError):
            item["sources"] = []
        return item
    finally:
        conn.close()


def update_wiki_page(db_path: str, page_id: int, status: str,
                     content_md: str | None = None, error: str | None = None) -> bool:
    """Wiki 页状态流转（v1.7）：generating → ready / failed（generator 收口用）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE wiki_page SET status = ?, "
                "content_md = COALESCE(?, content_md), error = ? WHERE id = ?",
                (status, content_md, error, page_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_wiki_page(db_path: str, page_id: int) -> bool:
    """删除 Wiki 页（v1.7）：手动级联清理双向关联边。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                "DELETE FROM wiki_edge WHERE src_page_id = ? OR dst_page_id = ?",
                (page_id, page_id),
            )
            cur = conn.execute("DELETE FROM wiki_page WHERE id = ?", (page_id,))
        return cur.rowcount > 0
    finally:
        conn.close()


def claim_wiki_retry(db_path: str, page_id: int) -> bool:
    """只允许一个后台任务接手同一页面。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """UPDATE wiki_page SET status = 'generating', error = NULL
                   WHERE id = ? AND status != 'generating'""",
                (page_id,),
            )
            return cursor.rowcount > 0
    finally:
        conn.close()


def complete_wiki_page(db_path: str, page_id: int, content_md: str, generation_mode: str,
                      edges: list[tuple[int, str | None]]) -> bool:
    """一起写入正文和仍有效的关联，页面删除后丢弃任务结果。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cursor = conn.execute(
                """UPDATE wiki_page SET status = 'ready', content_md = ?, generation_mode = ?,
                                        error = NULL
                   WHERE id = ? AND status = 'generating'""",
                (content_md, generation_mode, page_id),
            )
            if not cursor.rowcount:
                return False
            conn.execute("DELETE FROM wiki_edge WHERE src_page_id = ?", (page_id,))
            conn.executemany(
                """INSERT OR IGNORE INTO wiki_edge (src_page_id, dst_page_id, label)
                   SELECT ?, id, ? FROM wiki_page WHERE id = ? AND status = 'ready'""",
                [(page_id, label, dst) for dst, label in edges if dst != page_id],
            )
            return True
    finally:
        conn.close()


def replace_wiki_edges(db_path: str, src_page_id: int,
                       edges: list[tuple[int, str | None]]) -> int:
    """重建页面出链（v1.7）：先删后插（与切片整文档替换口径一致）。

    edges: [(dst_page_id, label)]；自环与不存在的目标由调用方过滤，
    此处 UNIQUE 冲突用 OR IGNORE 兜底。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute("DELETE FROM wiki_edge WHERE src_page_id = ?", (src_page_id,))
            conn.executemany(
                "INSERT OR IGNORE INTO wiki_edge (src_page_id, dst_page_id, label) "
                "VALUES (?, ?, ?)",
                [(src_page_id, dst, label) for dst, label in edges],
            )
        return conn.execute(
            "SELECT COUNT(*) FROM wiki_edge WHERE src_page_id = ?", (src_page_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def list_wiki_edges(db_path: str) -> list[dict]:
    """全部关联边（v1.7）：图谱端点用，附两端标题。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT e.id, e.src_page_id, e.dst_page_id, e.label,
                      sp.title AS src_title, dp.title AS dst_title
               FROM wiki_edge e
               JOIN wiki_page sp ON sp.id = e.src_page_id
               JOIN wiki_page dp ON dp.id = e.dst_page_id
               ORDER BY e.id"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ===== v1.8 StageA 模型配置（model_config 表）=====

def _sanitize_model_config(row: sqlite3.Row) -> dict:
    """脱敏转换：api_key 永不回显，只回 key_configured 布尔。"""
    d = dict(row)
    d.pop("api_key", None)
    d["key_configured"] = bool(d.pop("_has_key", 0))
    d["is_default"] = bool(d.get("is_default", 0))
    return d


def create_model_config(db_path: str, name: str, base_url: str, model_name: str,
                        api_key: str = "", provider: str = "openai-compatible",
                        temperature: float | None = None,
                        is_default: bool = False,
                        creator_id: int | None = None,
                        owner_id: int | None = None,
                        api_format: str = "openai-chat") -> dict:
    """新建模型配置；is_default=True 时清掉其他行的默认标记。

    v1.43.0：owner_id=NULL 为公共模型（全员可见），int 为仅本人与 admin 可见
    （调用方——API 层——负责按角色决定归属，db 层只落库）。
    v1.47.0：api_format 记录该配置的 API 协议格式（对话链路按此分发实例构建）。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        if is_default:
            conn.execute("UPDATE model_config SET is_default = 0")
        cur = conn.execute(
            """INSERT INTO model_config
               (name, provider, api_format, base_url, api_key, model_name,
                temperature, is_default, owner_id, creator_id, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (name, provider, api_format, base_url, api_key, model_name,
             temperature, int(is_default), owner_id, creator_id, now),
        )
        conn.commit()
        row = conn.execute(
            """SELECT id, name, provider, api_format, base_url, model_name,
                      temperature, is_default, owner_id, created_at,
                      (api_key != '') AS _has_key
               FROM model_config WHERE id = ?""", (cur.lastrowid,)
        ).fetchone()
        return _sanitize_model_config(row)
    finally:
        conn.close()


def list_model_configs(db_path: str, owner_id: int | None = None) -> list[dict]:
    """模型配置列表（脱敏）：默认行排最前，其余按创建倒序。

    v1.43.0 视角过滤：owner_id=None 返回全量（admin 视角）；传入 int 时
    只返回公共行（owner_id IS NULL）与本人行（owner_id = ?）。
    """
    conn = get_conn(db_path)
    try:
        where = ""
        params: tuple = ()
        if owner_id is not None:
            where = "WHERE (owner_id IS NULL OR owner_id = ?)"
            params = (owner_id,)
        rows = conn.execute(
            f"""SELECT id, name, provider, api_format, base_url, model_name,
                      temperature, is_default, owner_id, created_at,
                      (api_key != '') AS _has_key
               FROM model_config
               {where}
               ORDER BY is_default DESC, id DESC""",
            params,
        ).fetchall()
        return [_sanitize_model_config(r) for r in rows]
    finally:
        conn.close()


def get_model_config(db_path: str, config_id: int) -> dict | None:
    """单条配置（含 api_key，仅供服务端构建模型实例，禁止直出接口）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM model_config WHERE id = ?", (config_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_default_model_config(db_path: str, owner_id: int | None = None) -> dict | None:
    """默认模型配置（is_default=1）；用于 chat 未显式选模型时的缺省。

    v1.43.0 视角过滤：owner_id=int 时若默认行是他人私有（owner_id 非空且
    非本人），视为「无默认行」返回 None——调用方回退 .env 配置。
    """
    conn = get_conn(db_path)
    try:
        where = "WHERE is_default = 1"
        params: tuple = ()
        if owner_id is not None:
            where += " AND (owner_id IS NULL OR owner_id = ?)"
            params = (owner_id,)
        row = conn.execute(
            f"SELECT * FROM model_config {where} LIMIT 1", params
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_model_config(db_path: str, config_id: int,
                        name: str | None = None,
                        base_url: str | None = None,
                        model_name: str | None = None,
                        api_key: str | None = None,
                        temperature: float | None = None,
                        is_default: bool | None = None,
                        api_format: str | None = None,
                        provider: str | None = None) -> bool:
    """更新模型配置；api_key=None 表示不改（编辑时留空=保留旧 key）。

    v1.47.0：api_format 可随编辑更新（自定义模型的协议格式可修正）。
    v1.47.1：provider 可随编辑更新（用户切换服务商时同步落库，
    避免出现 provider 与 base_url 不一致的数据错位）。
    """
    fields: list[str] = []
    values: list = []
    if name is not None:
        fields.append("name = ?"); values.append(name)
    if provider is not None:
        fields.append("provider = ?"); values.append(provider)
    if base_url is not None:
        fields.append("base_url = ?"); values.append(base_url)
    if model_name is not None:
        fields.append("model_name = ?"); values.append(model_name)
    if api_key is not None and api_key != "":
        fields.append("api_key = ?"); values.append(api_key)
    if temperature is not None:
        fields.append("temperature = ?"); values.append(temperature)
    if api_format is not None:
        fields.append("api_format = ?"); values.append(api_format)
    conn = get_conn(db_path)
    try:
        if is_default is True:
            conn.execute("UPDATE model_config SET is_default = 0")
            fields.append("is_default = 1")
        elif is_default is False:
            fields.append("is_default = 0")
        if not fields:
            return False
        values.append(config_id)
        cur = conn.execute(
            f"UPDATE model_config SET {', '.join(fields)} WHERE id = ?", values
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_model_config(db_path: str, config_id: int) -> bool:
    conn = get_conn(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM model_config WHERE id = ?", (config_id,)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# ===== v1.8 StageB 自定义智能体（agent 表）=====

def _agent_row(row: sqlite3.Row) -> dict:
    """行 → dict：JSON 列还原为列表，整型布尔列转 bool。

    v1.8.2 起新增 tools / skills / mcp_servers / recommended_questions
    四个 JSON 列与 6 个布尔列，统一在此规整，前端无需二次解析。
    """
    d = dict(row)
    for key in ("bindings", "tools", "skills", "mcp_servers",
                "recommended_questions"):
        try:
            d[key] = json.loads(d.get(key) or "[]")
        except (TypeError, ValueError):
            d[key] = []
    for key in ("is_builtin", "kb_enabled", "strict_kb", "web_search",
                "attachment_enabled", "long_term_memory", "enabled"):
        d[key] = bool(d.get(key))
    return d


# 内置智能体种子（对齐 WeKnora 预设：运行模式 / 类型 / 工具 / 问题推荐全配齐）
# seed_version=4（v1.9.1）：用户实测「知识库里没有的东西它不会联网，很笨」——
# 「快速问答」「深度推理」改为 hybrid（先库后网）：知识库未命中自动转联网搜索，
# 不再用通用知识硬答；「知识库问答」保持 strict_kb 严格库（连联网都不转），
# 「数据分析师」保持 rag（依赖本地取数工具）。
# 老行只覆盖类型 / 联网开关 / 行为列，不动用户改过的 name / description / prompt / bindings。
_BUILTIN_AGENTS = [
    {
        "name": "快速问答", "icon": "zap", "mode": "fast", "agent_type": "hybrid",
        "web_search": True,
        "description": "直连知识库检索，秒级返回带引用的回答，适合事实型问题。",
        "prompt": ("回答风格：简明扼要，先给结论再列 2~4 条要点，不做冗长铺垫；"
                   "总长度控制在 150 字以内。"),
        "welcome_message": "我是快速问答，直接检索知识库给你最简洁的答案。问吧。",
        "recommended_questions": ["公司年假有几天？", "报销流程是什么样的？"],
        "tools": [], "skills": [], "max_tokens": 512,
    },
    {
        "name": "深度推理", "icon": "brain", "mode": "reasoning", "agent_type": "hybrid",
        "web_search": True,
        "description": "多步规划与反思的 Agentic 流程，适合需要拆解分析的复杂问题。",
        "prompt": ("回答风格：你是资深分析师。先拆解问题（目标 / 约束 / 子问题），"
                   "再逐步推理并说明每一步依据，最后给出结构化结论与风险提示；"
                   "不要只给一句结论。"),
        "welcome_message": "我是深度推理，擅长拆解复杂问题。告诉我你想分析什么。",
        "recommended_questions": ["总结这份制度文档的核心变化", "对比两份方案的优劣势"],
        "tools": [], "skills": ["summarize", "outline"],
        "temperature": 0.3, "max_tokens": 2048,
    },
    {
        "name": "知识库问答", "icon": "library", "mode": "fast", "agent_type": "rag",
        "description": "锁定知识库范围作答，严格基于库内文档，超出范围明确拒答。",
        "prompt": ("回答风格：严格限定在企业知识库资料范围内作答，资料不足时明确说明"
                   "「知识库中无相关内容」，不做任何拓展。"),
        "welcome_message": "我只回答知识库里有据可查的问题，超出范围会直接告诉你。",
        "recommended_questions": ["知识库都收录了哪些文档？", "帮我概括一下核心制度"],
        "tools": ["list_docs"], "skills": [], "strict_kb": True, "max_tokens": 512,
    },
    {
        "name": "数据分析师", "icon": "bar-chart-3", "mode": "reasoning",
        "agent_type": "rag",
        "description": "面向结构化数据的查询与统计，联动工具完成取数与解读。",
        "prompt": ("回答风格：面向数据统计与分析，先说明口径与取数步骤，"
                   "再给出结构化的数字结论（表格或列表），最后点出异常与结论。"),
        "welcome_message": "我是数据分析师，可以帮你查数据、做统计、给结论。",
        "recommended_questions": ["统计一下知识库里各类文档的数量", "把结果整理成表格"],
        "tools": ["get_current_time", "get_weather", "query_employee",
                  "get_doc_stats", "query_db",
                  "date_calc", "exchange_rate", "unit_convert"],
        "mcp_servers": [{"service_id": 3}],
        "skills": ["table"], "temperature": 0.1, "max_tokens": 2048,
    },
]


def seed_builtin_agents(db_path: str) -> None:
    """内置智能体种子（幂等）：按 name 存在即跳过插入。

    v1.8.3（seed_version=3）：老内置行补写行为配置列（运行模式 / 模型上限 /
    严格库模式 / 工具技能 / 开场白等），让四个预设在真实对话中产生可感知差异。
    v1.9.1（seed_version=4）：快速问答 / 深度推理改为 hybrid + 开启联网——
    知识库未命中时自动转联网搜索（此前 rag 类型只会用通用知识兜底）。
    v1.9.4（seed_version=5）：数据分析师补 get_doc_stats 工具——推荐问题
    「统计知识库里各类文档的数量」此前无对应取数工具，必然落兜底。
    v1.9.5（seed_version=6）：数据分析师补 query_db 只读 SQL 工具，并把
    文档统计升级为按维度输出分块数；同样只补「预设有 tools」的智能体。
    v1.20.1（seed_version=7）：知识库问答补 list_docs 文档清单工具——推荐
    问题「知识库都收录了哪些文档？」此前无对应工具（会被统计规则刻意排除），
    现按真实向量库 + 权限/库范围过滤列举；仅追加该工具，不清空用户自选。
    所有升级分支都只动行为列，不动用户已编辑的 name / description / prompt / bindings。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            for a in _BUILTIN_AGENTS:
                row = conn.execute(
                    "SELECT id, seed_version, tools, mcp_servers FROM agent "
                    "WHERE name = ? AND is_builtin = 1", (a["name"],),
                ).fetchone()
                if row is None:
                    conn.execute(
                        """INSERT INTO agent
                           (name, description, icon, prompt, bindings,
                            mode, agent_type, temperature, max_tokens,
                            welcome_message, recommended_questions, tools,
                            skills, strict_kb, web_search, mcp_servers, is_builtin,
                            seed_version, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,8,?)""",
                        (a["name"], a["description"], a["icon"], a["prompt"],
                         "[]", a.get("mode", "fast"), a.get("agent_type", "rag"),
                         a.get("temperature"), a.get("max_tokens"),
                         a.get("welcome_message", ""),
                         json.dumps(a.get("recommended_questions") or [],
                                    ensure_ascii=False),
                         json.dumps(a.get("tools") or [], ensure_ascii=False),
                         json.dumps(a.get("skills") or [], ensure_ascii=False),
                         1 if a.get("strict_kb") else 0,
                         1 if a.get("web_search") else 0,
                         json.dumps(a.get("mcp_servers") or [], ensure_ascii=False),
                         now),
                    )
                elif (row["seed_version"] or 0) < 3:
                    conn.execute(
                        """UPDATE agent SET mode = ?, agent_type = ?,
                               temperature = ?, max_tokens = ?,
                               welcome_message = ?, recommended_questions = ?,
                               tools = ?, skills = ?, strict_kb = ?,
                               web_search = ?, mcp_servers = ?, seed_version = 8
                           WHERE id = ?""",
                        (a.get("mode", "fast"), a.get("agent_type", "rag"),
                         a.get("temperature"), a.get("max_tokens"),
                         a.get("welcome_message", ""),
                         json.dumps(a.get("recommended_questions") or [],
                                    ensure_ascii=False),
                         json.dumps(a.get("tools") or [], ensure_ascii=False),
                         json.dumps(a.get("skills") or [], ensure_ascii=False),
                         1 if a.get("strict_kb") else 0,
                         1 if a.get("web_search") else 0,
                         json.dumps(a.get("mcp_servers") or [], ensure_ascii=False),
                         row["id"]),
                    )
                elif (row["seed_version"] or 0) < 4:
                    # v1.8.3 已升过行为列的行：改「类型 + 联网开关」；
                    # v1.9.5：同一分支顺带补预设有工具的智能体清单，
                    # 避免从 v1.8.3 跨版本升级时漏掉新增工具
                    if a.get("tools"):
                        conn.execute(
                            """UPDATE agent SET agent_type = ?, web_search = ?,
                                   tools = ?, seed_version = 7 WHERE id = ?""",
                            (a.get("agent_type", "rag"),
                             1 if a.get("web_search") else 0,
                             json.dumps(a["tools"], ensure_ascii=False),
                             row["id"]),
                        )
                    else:
                        conn.execute(
                            """UPDATE agent SET agent_type = ?, web_search = ?,
                                   seed_version = 7 WHERE id = ?""",
                            (a.get("agent_type", "rag"),
                             1 if a.get("web_search") else 0,
                             row["id"]),
                        )
                elif (row["seed_version"] or 0) < 6:
                    # v1.9.4/v1.9.5：只给「预设有工具」的内置智能体补工具清单
                    # （数据分析师）；其余智能体仅推进版本号，避免清空
                    # 用户给它们自选的工具
                    if a.get("tools"):
                        conn.execute(
                            "UPDATE agent SET tools = ?, seed_version = 7 "
                            "WHERE id = ?",
                            (json.dumps(a["tools"], ensure_ascii=False), row["id"]),
                        )
                    else:
                        conn.execute(
                            "UPDATE agent SET seed_version = 7 WHERE id = ?",
                            (row["id"],),
                        )
                elif (row["seed_version"] or 0) < 7:
                    # v1.20.1：仅给知识库问答追加 list_docs（推荐问题需要真实工具），
                    # 保留用户已自选的其他工具；其余智能体只推进版本号
                    if a["name"] == "知识库问答":
                        current = json.loads(row["tools"] or "[]")
                        if "list_docs" not in current:
                            current.append("list_docs")
                            conn.execute(
                                "UPDATE agent SET tools = ?, seed_version = 7 "
                                "WHERE id = ?",
                                (json.dumps(current, ensure_ascii=False), row["id"]),
                            )
                        else:
                            conn.execute(
                                "UPDATE agent SET seed_version = 7 WHERE id = ?",
                                (row["id"],),
                            )
                    else:
                        conn.execute(
                            "UPDATE agent SET seed_version = 7 WHERE id = ?",
                            (row["id"],),
                        )
                elif (row["seed_version"] or 0) < 8:
                    # v1.23.3：数据分析师追加三新工具（date_calc / exchange_rate /
                    # unit_convert）+ 计算器 MCP（service_id=3）；只追加不清空；
                    # 其余智能体只推进版本号
                    if a["name"] == "数据分析师":
                        current = json.loads(row["tools"] or "[]")
                        added = False
                        for t in ("date_calc", "exchange_rate", "unit_convert"):
                            if t not in current:
                                current.append(t)
                                added = True
                        current_mcp = json.loads(row["mcp_servers"] or "[]")
                        if not any(m.get("service_id") == 3 for m in current_mcp):
                            current_mcp.append({"service_id": 3})
                            added = True
                        if added:
                            conn.execute(
                                """UPDATE agent SET tools = ?, mcp_servers = ?,
                                       seed_version = 8 WHERE id = ?""",
                                (json.dumps(current, ensure_ascii=False),
                                 json.dumps(current_mcp, ensure_ascii=False),
                                 row["id"]),
                            )
                        else:
                            conn.execute(
                                "UPDATE agent SET seed_version = 8 WHERE id = ?",
                                (row["id"],),
                            )
                    else:
                        conn.execute(
                            "UPDATE agent SET seed_version = 8 WHERE id = ?",
                            (row["id"],),
                        )
    finally:
        conn.close()


def create_agent(db_path: str, name: str, description: str = "",
                 icon: str = "bot", prompt: str = "",
                 bindings: list[str] | None = None,
                 creator_id: int | None = None) -> dict:
    """新建自定义智能体（is_builtin=0）。基础字段见 AgentBody。

    v1.8.2 全量配置走 _apply_agent_config（创建时用默认值，随后
    路由层以 update_agent 写入其余列）——保持单一写入路径。
    """
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        cur = conn.execute(
            """INSERT INTO agent
               (name, description, icon, prompt, bindings,
                is_builtin, creator_id, created_at)
               VALUES (?,?,?,?,?,0,?,?)""",
            (name, description, icon, prompt,
             json.dumps(bindings or [], ensure_ascii=False),
             creator_id, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM agent WHERE id = ?",
                           (cur.lastrowid,)).fetchone()
        return _agent_row(row)
    finally:
        conn.close()


def list_agents(db_path: str) -> list[dict]:
    """全部智能体：内置行排最前（按种子顺序），自定义按创建倒序。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM agent ORDER BY is_builtin DESC, id ASC"
        ).fetchall()
        return [_agent_row(r) for r in rows]
    finally:
        conn.close()


def get_agent(db_path: str, agent_id: int) -> dict | None:
    """单条智能体（含全部字段，供对话链路注入 prompt / bindings）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute("SELECT * FROM agent WHERE id = ?",
                           (agent_id,)).fetchone()
        return _agent_row(row) if row else None
    finally:
        conn.close()


# v1.8.2 可写配置列：列名 → 是否 JSON 数组（update_agent 统一处理）
_AGENT_JSON_COLS = {"bindings", "tools", "skills", "mcp_servers",
                    "recommended_questions"}
_AGENT_PLAIN_COLS = {"name", "description", "icon", "prompt", "mode",
                     "agent_type", "model_config_id", "temperature", "top_p",
                     "max_tokens", "history_rounds", "welcome_message",
                     "kb_enabled", "strict_kb", "web_search",
                     "attachment_enabled", "long_term_memory", "enabled",
                     "sort_order"}


def update_agent(db_path: str, agent_id: int, name: str | None = None,
                 description: str | None = None, icon: str | None = None,
                 prompt: str | None = None,
                 bindings: list[str] | None = None,
                 config: dict | None = None) -> bool:
    """更新智能体；内置行允许改（WeKnora 口径：内置可编辑不可删）。

    config：v1.8.2 企业级配置字典（键取 _AGENT_JSON_COLS /
    _AGENT_PLAIN_COLS 白名单，未传键不动，None 值表示清空）。白名单
    过滤避免任意键拼进 SQL。
    """
    fields: list[str] = []
    values: list = []
    if name is not None:
        fields.append("name = ?"); values.append(name)
    if description is not None:
        fields.append("description = ?"); values.append(description)
    if icon is not None:
        fields.append("icon = ?"); values.append(icon)
    if prompt is not None:
        fields.append("prompt = ?"); values.append(prompt)
    if bindings is not None:
        fields.append("bindings = ?")
        values.append(json.dumps(bindings, ensure_ascii=False))
    for key, val in (config or {}).items():
        if key in _AGENT_JSON_COLS:
            fields.append(f"{key} = ?")
            values.append(json.dumps(val or [], ensure_ascii=False))
        elif key in _AGENT_PLAIN_COLS:
            fields.append(f"{key} = ?")
            values.append(val)
    if not fields:
        return False
    conn = get_conn(db_path)
    try:
        values.append(agent_id)
        cur = conn.execute(
            f"UPDATE agent SET {', '.join(fields)} WHERE id = ?", values
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_agent(db_path: str, agent_id: int) -> bool:
    """删除智能体；内置行返回 False（保护逻辑内聚数据层，路由层转 400）。"""
    conn = get_conn(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM agent WHERE id = ? AND is_builtin = 0", (agent_id,)
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


# =====================================================================
# v1.12.0 平台能力：自动化任务 / 通知中心 / 会话收藏（对齐 WeKnora
# automations / notifications / favorites）。调度数学在
# src/automation/scheduler.py（纯函数可离线测试）。
# =====================================================================

def list_automations(db_path: str) -> list[dict]:
    """自动化列表：created_at 倒序，附执行计数 runs。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT a.*, COUNT(r.id) AS runs
               FROM automation a
               LEFT JOIN automation_run r ON r.automation_id = a.id
               GROUP BY a.id
               ORDER BY a.created_at DESC, a.id DESC"""
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_automation(db_path: str, automation_id: int) -> dict | None:
    """单条自动化；不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM automation WHERE id = ?", (automation_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_automation(
    db_path: str, name: str, agent_id: int | None, question: str,
    schedule_type: str, daily_time: str | None, interval_minutes: int,
    creator_id: int,
) -> dict:
    """新建自动化（API 层已校验字段合法性，db 层原样落库）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO automation
                   (name, agent_id, question, schedule_type, daily_time,
                    interval_minutes, creator_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, agent_id, question, schedule_type, daily_time,
                 int(interval_minutes), creator_id, now),
            )
            row = conn.execute(
                "SELECT * FROM automation WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)
    finally:
        conn.close()


_AUTO_UPDATE_KEYS = ("name", "agent_id", "question", "schedule_type",
                     "daily_time", "interval_minutes", "enabled")


def update_automation(db_path: str, automation_id: int, config: dict) -> bool:
    """部分更新自动化（白名单键动态 SET）；不存在返回 False。"""
    sets = {k: config[k] for k in _AUTO_UPDATE_KEYS if k in config}
    if not sets:
        return False
    clause = ", ".join(f"{k} = ?" for k in sets)
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE automation SET {clause} WHERE id = ?",
                (*sets.values(), automation_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_automation(db_path: str, automation_id: int) -> int:
    """删除自动化并级联删运行记录。返回删除数（0 = 不存在）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                "DELETE FROM automation_run WHERE automation_id = ?",
                (automation_id,),
            )
            cur = conn.execute(
                "DELETE FROM automation WHERE id = ?", (automation_id,)
            )
        return cur.rowcount
    finally:
        conn.close()


def set_automation_run_state(
    db_path: str, automation_id: int, last_run_at: str, last_status: str,
) -> None:
    """调度器执行后刷新最近运行状态。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                "UPDATE automation SET last_run_at = ?, last_status = ? WHERE id = ?",
                (last_run_at, last_status, automation_id),
            )
    finally:
        conn.close()


def create_automation_run(db_path: str, automation_id: int) -> int:
    """开一条 running 运行记录，返回 run id。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO automation_run (automation_id, status, started_at)
                   VALUES (?, 'running', ?)""",
                (automation_id, now),
            )
        return cur.lastrowid
    finally:
        conn.close()


def finish_automation_run(
    db_path: str, run_id: int, status: str, session_id: str | None,
    route: str | None, answer_preview: str | None, error: str | None,
    duration_ms: int,
) -> None:
    """收口运行记录。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """UPDATE automation_run
                   SET status = ?, session_id = ?, route = ?, answer_preview = ?,
                       error = ?, duration_ms = ?, finished_at = ?
                   WHERE id = ?""",
                (status, session_id, route, answer_preview, error,
                 int(duration_ms), now, run_id),
            )
    finally:
        conn.close()


def list_automation_runs(db_path: str, automation_id: int, limit: int = 50) -> list[dict]:
    """运行历史（最近优先）。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT * FROM automation_run WHERE automation_id = ?
               ORDER BY id DESC LIMIT ?""",
            (automation_id, max(1, min(limit, 200))),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ----- 通知中心 -----

def create_notification(
    db_path: str, user_id: int, type: str, title: str, body: str | None = None,
) -> int:
    """落一条站内通知（逐用户）。返回通知 id。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO notification (user_id, type, title, body, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (user_id, type, title, body, now),
            )
        return cur.lastrowid
    finally:
        conn.close()


def list_notifications(db_path: str, user_id: int, limit: int = 50) -> list[dict]:
    """本人通知：未读优先 → 时间倒序；read 布尔化。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            """SELECT * FROM notification WHERE user_id = ?
               ORDER BY read ASC, id DESC LIMIT ?""",
            (user_id, max(1, min(limit, 200))),
        ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["read"] = bool(item["read"])
            out.append(item)
        return out
    finally:
        conn.close()


def unread_notification_count(db_path: str, user_id: int) -> int:
    """未读角标数。"""
    conn = get_conn(db_path)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM notification WHERE user_id = ? AND read = 0",
            (user_id,),
        ).fetchone()[0]
    finally:
        conn.close()


def mark_notification_read(db_path: str, notification_id: int, user_id: int) -> bool:
    """单条置读（归属校验：非本人 False，防越权置读）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE notification SET read = 1 WHERE id = ? AND user_id = ?",
                (notification_id, user_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def mark_all_notifications_read(db_path: str, user_id: int) -> int:
    """全部置读，返回置读条数。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE notification SET read = 1 WHERE user_id = ? AND read = 0",
                (user_id,),
            )
        return cur.rowcount
    finally:
        conn.close()


# ----- 会话收藏 -----


def add_favorite(db_path: str, user_id: int, target_id: str) -> tuple[int, bool]:
    """收藏会话（UNIQUE 幂等）。返回 (favorite_id, 是否新建)。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            row = conn.execute(
                """SELECT id FROM favorite
                   WHERE user_id = ? AND target_type = 'session' AND target_id = ?""",
                (user_id, target_id),
            ).fetchone()
            if row:
                return row["id"], False
            cur = conn.execute(
                """INSERT INTO favorite (user_id, target_type, target_id, created_at)
                   VALUES (?, 'session', ?, ?)""",
                (user_id, target_id, now),
            )
        return cur.lastrowid, True
    finally:
        conn.close()


def remove_favorite(db_path: str, user_id: int, favorite_id: int) -> bool:
    """取消收藏（归属校验）。返回是否删除成功。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM favorite WHERE id = ? AND user_id = ?",
                (favorite_id, user_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def list_favorites(db_path: str, user_id: int) -> list[dict]:
    """本人会话收藏（JOIN 会话信息，按收藏时间倒序）。

    孤儿清理：会话已删除的收藏行先删再列——收藏列表永远干净。
    """
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """DELETE FROM favorite
                   WHERE user_id = ? AND target_type = 'session'
                     AND target_id NOT IN (SELECT id FROM session)""",
                (user_id,),
            )
            rows = conn.execute(
                """SELECT f.id, f.target_id AS session_id, f.created_at AS favorited_at,
                          s.title, s.turns, s.updated_at
                   FROM favorite f
                   LEFT JOIN (
                       SELECT session.id, session.title, session.updated_at,
                              COUNT(qa_record.id) AS turns
                       FROM session LEFT JOIN qa_record ON qa_record.session_id = session.id
                       GROUP BY session.id
                   ) s ON s.id = f.target_id
                   WHERE f.user_id = ? AND f.target_type = 'session'
                   ORDER BY f.id DESC""",
                (user_id,),
            ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["title"] = strip_pin(item["title"] or "") or "（无标题）"
            out.append(item)
        return out
    finally:
        conn.close()


def list_admin_ids(db_path: str) -> list[int]:
    """全部管理员用户 id（v1.12.0：入库任务收口逐管理员发通知）。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT id FROM user WHERE role = 'admin' ORDER BY id"
        ).fetchall()
        return [r["id"] for r in rows]
    finally:
        conn.close()


# =====================================================================
# v1.13.0 集成中心：MCP 服务注册中心 / 联网搜索提供商
# （对齐 WeKnora mcp-services / web-search-providers）
# =====================================================================

def list_mcp_services(db_path: str, enabled_only: bool = False) -> list[dict]:
    """MCP 服务列表（created_at 倒序）；enabled_only 供智能体编辑选择。"""
    conn = get_conn(db_path)
    try:
        where = "WHERE enabled = 1" if enabled_only else ""
        rows = conn.execute(
            f"SELECT * FROM mcp_service {where} ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_mcp_service(db_path: str, service_id: int) -> dict | None:
    """单条 MCP 服务；不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM mcp_service WHERE id = ?", (service_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_mcp_service_by_name(db_path: str, name: str) -> dict | None:
    """按名称查（UNIQUE 校验用）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM mcp_service WHERE name = ?", (name,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_mcp_service(
    db_path: str, name: str, description: str, transport: str,
    command: str, args: list, url: str, env_vars: dict, creator_id: int,
) -> dict:
    """新建 MCP 服务（API 层已校验语义，db 层原样落库）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO mcp_service
                   (name, description, transport, command, args, url, env_vars,
                    creator_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, description, transport, command,
                 json.dumps(args, ensure_ascii=False), url,
                 json.dumps(env_vars, ensure_ascii=False), creator_id, now),
            )
            row = conn.execute(
                "SELECT * FROM mcp_service WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)
    finally:
        conn.close()


_MCP_UPDATE_KEYS = ("name", "description", "transport", "command", "args",
                    "url", "env_vars", "enabled")


def update_mcp_service(db_path: str, service_id: int, config: dict) -> bool:
    """部分更新 MCP 服务（白名单键；args/env_vars 传 list/dict 时序列化）。"""
    sets: dict = {}
    for k in _MCP_UPDATE_KEYS:
        if k not in config:
            continue
        v = config[k]
        if k in ("args", "env_vars") and not isinstance(v, str):
            v = json.dumps(v, ensure_ascii=False)
        if k == "enabled":
            v = int(bool(v))
        sets[k] = v
    if not sets:
        return False
    clause = ", ".join(f"{k} = ?" for k in sets)
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE mcp_service SET {clause} WHERE id = ?",
                (*sets.values(), service_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_mcp_service(db_path: str, service_id: int) -> int:
    """删除 MCP 服务。返回删除数（0 = 不存在）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM mcp_service WHERE id = ?", (service_id,)
            )
        return cur.rowcount
    finally:
        conn.close()


def set_mcp_service_check(
    db_path: str, service_id: int, status: str, error: str | None,
    tool_names: list[str] | None,
) -> None:
    """连接测试结果落库（status ∈ ok/failed）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """UPDATE mcp_service
                   SET last_status = ?, last_error = ?, tool_names = ?, checked_at = ?
                   WHERE id = ?""",
                (status, error,
                 json.dumps(tool_names, ensure_ascii=False) if tool_names else None,
                 now, service_id),
            )
    finally:
        conn.close()


def count_mcp_service_references(db_path: str, service_id: int) -> int:
    """统计引用该服务的智能体数（删除闸：>0 拒删）。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute("SELECT mcp_servers FROM agent").fetchall()
        count = 0
        for r in rows:
            try:
                items = json.loads(r["mcp_servers"] or "[]")
            except (json.JSONDecodeError, TypeError):
                continue
            if any(isinstance(it, dict) and it.get("service_id") == service_id
                   for it in items):
                count += 1
        return count
    finally:
        conn.close()


# ----- 联网搜索提供商 -----

def list_search_providers(db_path: str) -> list[dict]:
    """搜索提供商列表（created_at 倒序）。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM search_provider ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_search_provider(db_path: str, provider_id: int) -> dict | None:
    """单条提供商；不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM search_provider WHERE id = ?", (provider_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_default_search_provider(db_path: str) -> dict | None:
    """enabled 的默认提供商（web_search 工具优先级链第一环）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM search_provider WHERE is_default = 1 AND enabled = 1"
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_search_provider(
    db_path: str, name: str, provider: str, api_key: str, base_url: str,
    creator_id: int,
) -> dict:
    """新建搜索提供商（API 层已校验）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO search_provider
                   (name, provider, api_key, base_url, creator_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (name, provider, api_key, base_url, creator_id, now),
            )
            row = conn.execute(
                "SELECT * FROM search_provider WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)
    finally:
        conn.close()


_SEARCH_UPDATE_KEYS = ("name", "provider", "api_key", "base_url", "enabled")


def update_search_provider(db_path: str, provider_id: int, config: dict) -> bool:
    """部分更新（白名单键；api_key 为 None/'' 表示保留旧 Key）。"""
    sets: dict = {}
    for k in _SEARCH_UPDATE_KEYS:
        if k not in config:
            continue
        v = config[k]
        if k == "enabled":
            v = int(bool(v))
        if k == "api_key" and (v is None or v == ""):
            continue  # 空 = 保留
        sets[k] = v
    if not sets:
        return False
    clause = ", ".join(f"{k} = ?" for k in sets)
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE search_provider SET {clause} WHERE id = ?",
                (*sets.values(), provider_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def set_default_search_provider(db_path: str, provider_id: int) -> bool:
    """设为默认（事务内清其他 is_default，保证全局唯一）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute("UPDATE search_provider SET is_default = 0")
            cur = conn.execute(
                "UPDATE search_provider SET is_default = 1, enabled = 1 WHERE id = ?",
                (provider_id,),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def delete_search_provider(db_path: str, provider_id: int) -> int:
    """删除提供商。返回删除数。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM search_provider WHERE id = ?", (provider_id,)
            )
        return cur.rowcount
    finally:
        conn.close()


def set_search_provider_check(
    db_path: str, provider_id: int, status: str, error: str | None,
) -> None:
    """连通性测试结果落库（status ∈ ok/failed）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                """UPDATE search_provider
                   SET last_status = ?, last_error = ?, checked_at = ?
                   WHERE id = ?""",
                (status, error, now, provider_id),
            )
    finally:
        conn.close()


# =====================================================================
# v1.17.0 多知识库注册表（对齐 WeKnora 多 KB 架构）
# =====================================================================

def list_kbs(db_path: str, enabled_only: bool = False) -> list[dict]:
    """知识库列表（created_at 升序——默认库恒在最前）。"""
    conn = get_conn(db_path)
    try:
        where = "WHERE enabled = 1" if enabled_only else ""
        rows = conn.execute(
            f"SELECT * FROM knowledge_base {where} ORDER BY id ASC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_kb(db_path: str, kb_id: int) -> dict | None:
    """单条知识库；不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM knowledge_base WHERE id = ?", (kb_id,)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_kb_by_collection(db_path: str, collection_name: str) -> dict | None:
    """按 collection_name 查（唯一性校验用）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM knowledge_base WHERE collection_name = ?",
            (collection_name,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_kb(
    db_path: str, name: str, description: str, kb_type: str,
    collection_name: str, chunk_size: int, chunk_overlap: int, creator_id: int,
) -> dict:
    """新建知识库（API 层已校验唯一性/语义）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                """INSERT INTO knowledge_base
                   (name, description, kb_type, collection_name,
                    chunk_size, chunk_overlap, creator_id, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, description, kb_type, collection_name,
                 int(chunk_size), int(chunk_overlap), creator_id, now),
            )
            row = conn.execute(
                "SELECT * FROM knowledge_base WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)
    finally:
        conn.close()


_KB_UPDATE_KEYS = ("name", "description", "kb_type", "chunk_size",
                   "chunk_overlap", "enabled")


def update_kb(db_path: str, kb_id: int, config: dict) -> bool:
    """部分更新（白名单键；collection_name 建后不可改——向量库路径绑定）。"""
    sets: dict = {}
    for k in _KB_UPDATE_KEYS:
        if k not in config:
            continue
        v = config[k]
        if k in ("chunk_size", "chunk_overlap", "enabled"):
            v = int(v)
        sets[k] = v
    if not sets:
        return False
    clause = ", ".join(f"{k} = ?" for k in sets)
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE knowledge_base SET {clause} WHERE id = ?",
                (*sets.values(), kb_id),
            )
        return cur.rowcount > 0
    finally:
        conn.close()


def count_kb_docs(db_path: str, kb_id: int) -> int:
    """库内文档数（删除闸：>0 拒删）。doc_meta.kb_id 缺失视为默认库。"""
    conn = get_conn(db_path)
    try:
        return conn.execute(
            "SELECT COUNT(*) FROM doc_meta WHERE COALESCE(kb_id, 1) = ?",
            (kb_id,),
        ).fetchone()[0]
    finally:
        conn.close()


def delete_kb(db_path: str, kb_id: int) -> int:
    """删除知识库注册行（不删 Chroma 数据——拒删闸在 API 层）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "DELETE FROM knowledge_base WHERE id = ?", (kb_id,)
            )
        return cur.rowcount
    finally:
        conn.close()


def set_doc_kb(db_path: str, source: str, kb_id: int) -> bool:
    """设置文档归属知识库（v1.17.0）。doc_meta 无此行返回 False。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "UPDATE doc_meta SET kb_id = ? WHERE source = ?", (kb_id, source)
            )
        return cur.rowcount > 0
    finally:
        conn.close()


# =====================================================================
# v1.22.0 评测集管理（FR-039）：条目整体以 JSON 数组存 items_json
# =====================================================================

def _eval_set_meta(row: sqlite3.Row) -> dict:
    """列表行：不含条目明细，只给条目数。"""
    try:
        item_count = len(json.loads(row["items_json"] or "[]"))
    except ValueError:
        item_count = 0
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "item_count": item_count,
        "updated_at": row["updated_at"],
    }


def _eval_set_detail(row: sqlite3.Row) -> dict:
    """详情行：追加 items 与 created_at。"""
    try:
        items = json.loads(row["items_json"] or "[]")
    except ValueError:
        items = []
    return {**_eval_set_meta(row), "items": items, "created_at": row["created_at"]}


def list_eval_sets(db_path: str) -> list[dict]:
    """评测集列表（名称升序），只返回元信息。"""
    conn = get_conn(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM eval_set ORDER BY name ASC"
        ).fetchall()
        return [_eval_set_meta(r) for r in rows]
    finally:
        conn.close()


def get_eval_set(db_path: str, eval_set_id: int) -> dict | None:
    """评测集详情（含条目）；不存在返回 None。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM eval_set WHERE id = ?", (eval_set_id,)
        ).fetchone()
        return _eval_set_detail(row) if row else None
    finally:
        conn.close()


def create_eval_set(db_path: str, name: str, description: str,
                    items: list[dict]) -> dict:
    """新建评测集（唯一性冲突抛 sqlite3.IntegrityError，由 API 转 400）。"""
    now = datetime.now().isoformat(timespec="seconds")
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO eval_set (name, description, items_json, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (name, description, json.dumps(items, ensure_ascii=False), now, now),
            )
            row = conn.execute(
                "SELECT * FROM eval_set WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return _eval_set_detail(row)
    finally:
        conn.close()


def update_eval_set(db_path: str, eval_set_id: int, name: str | None = None,
                    description: str | None = None,
                    items: list[dict] | None = None) -> dict | None:
    """部分更新；传入 items 即整体替换。不存在返回 None。"""
    sets: dict = {}
    if name is not None:
        sets["name"] = name
    if description is not None:
        sets["description"] = description
    if items is not None:
        sets["items_json"] = json.dumps(items, ensure_ascii=False)
    if not sets:
        return get_eval_set(db_path, eval_set_id)
    sets["updated_at"] = datetime.now().isoformat(timespec="seconds")
    clause = ", ".join(f"{k} = ?" for k in sets)
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute(
                f"UPDATE eval_set SET {clause} WHERE id = ?",
                (*sets.values(), eval_set_id),
            )
        if cur.rowcount == 0:
            return None
        row = conn.execute(
            "SELECT * FROM eval_set WHERE id = ?", (eval_set_id,)
        ).fetchone()
        return _eval_set_detail(row) if row else None
    finally:
        conn.close()


def delete_eval_set(db_path: str, eval_set_id: int) -> bool:
    """删除评测集，返回是否命中。"""
    conn = get_conn(db_path)
    try:
        with conn:
            cur = conn.execute("DELETE FROM eval_set WHERE id = ?", (eval_set_id,))
        return cur.rowcount > 0
    finally:
        conn.close()


# ===== v1.40.0 F-05：app.db 增长治理（冻结期例外，用户授权）=====
# 背景（v1.39.0 浸泡实测 38.4 KB/请求，v1.40.0 逐表归因）：
#   70.1% = LangGraph checkpoints（每轮 8 个，每行 3.7 KB），
#   25.2% = LangGraph writes（每轮 14 行），qa_record 仅 2.8%。
# 因此写入侧减负只裁「图执行态」旧检查点（每个 thread 只留最新 N 个），
# 不动用户可见的 qa_record；业务表保留策略默认关闭，需显式配置。

def _busy_conn(db_path: str) -> sqlite3.Connection:
    """增长治理专用连接：默认等锁 5 s（避免清理与在线写入互撞时立刻报错）。"""
    conn = get_conn(db_path)
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def prune_thread_checkpoints(db_path: str, thread_id: str, keep: int = 2) -> int:
    """裁剪单个 thread 的 LangGraph 检查点，只保留最新 keep 个。

    只删 checkpoints / writes 两张执行态表（用户可见历史在 qa_record，
    多轮上下文由「最新检查点」携带完整 messages，最新检查点保留即可续聊）。
    分批删除（每批 200 个检查点）控制事务粒度；任何异常由调用方降级。

    Args:
        db_path: SQLite 路径。
        thread_id: 会话 id（= LangGraph thread_id）。
        keep: 保留的检查点数；<=0 视为不裁剪。

    Returns:
        实际删除的检查点行数（0 = 无需裁剪或表未创建）。
    """
    if keep <= 0 or not thread_id:
        return 0
    try:
        conn = _busy_conn(db_path)
    except sqlite3.Error:
        return 0
    try:
        rows = conn.execute(
            "SELECT checkpoint_id FROM checkpoints WHERE thread_id = ? "
            "ORDER BY rowid DESC", (thread_id,),
        ).fetchall()
        drop = [r["checkpoint_id"] for r in rows[keep:]]
        deleted = 0
        for i in range(0, len(drop), 200):
            batch = drop[i:i + 200]
            marks = ",".join("?" * len(batch))
            with conn:
                conn.execute(
                    f"DELETE FROM writes WHERE thread_id = ? "
                    f"AND checkpoint_id IN ({marks})", (thread_id, *batch),
                )
                cur = conn.execute(
                    f"DELETE FROM checkpoints WHERE thread_id = ? "
                    f"AND checkpoint_id IN ({marks})", (thread_id, *batch),
                )
                deleted += cur.rowcount
        return deleted
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def cleanup_old_records(
    db_path: str,
    days: int = 0,
    max_rows: int = 0,
    batch: int = 500,
    max_batches: int = 200,
) -> dict:
    """按时间/条数清理业务历史（默认关闭；分批 + 每批独立事务）。

    作用范围只包含「可再生的观测/审计数据」：
      - qa_record：超过 days 天 或 超出 max_rows 条的最旧记录；
      - message_usage：同口径；
      - memory：只清 pending/rejected 且超过 days 天的抽取候选，
        confirmed（用户确认过的长期记忆）永不删除。
    session 不删（qa_record/message_usage 仍可能引用，且删除会话会改变
    用户可见列表），空会话保留。

    Args:
        days: 保留天数；<=0 表示不按时间清理。
        max_rows: qa_record/message_usage 各表保留的最大行数；<=0 不限。
        batch: 单事务删除行数上限。
        max_batches: 单表本轮最多执行批次数（防止启动被长清理拖住）。

    Returns:
        {"qa_record": n, "message_usage": n, "memory": n}
    """
    result = {"qa_record": 0, "message_usage": 0, "memory": 0}
    if days <= 0 and max_rows <= 0:
        return result
    batch = max(1, int(batch))
    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    conn = _busy_conn(db_path)
    try:
        for table in ("qa_record", "message_usage"):
            if days > 0:
                sql = (f"DELETE FROM {table} WHERE id IN ("
                       f"SELECT id FROM {table} WHERE created_at < ? "
                       f"ORDER BY id LIMIT ?)")
                for _ in range(max_batches):
                    with conn:
                        cur = conn.execute(sql, (cutoff, batch))
                    result[table] += cur.rowcount
                    if cur.rowcount < batch:
                        break
            if max_rows > 0:
                total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for _ in range(max_batches):
                    excess = total - max_rows
                    if excess <= 0:
                        break
                    n = min(batch, excess)
                    with conn:
                        cur = conn.execute(
                            f"DELETE FROM {table} WHERE id IN ("
                            f"SELECT id FROM {table} ORDER BY id LIMIT ?)", (n,),
                        )
                    result[table] += cur.rowcount
                    total -= cur.rowcount
                    if cur.rowcount == 0:
                        break
        if days > 0:
            sql = ("DELETE FROM memory WHERE id IN ("
                   "SELECT id FROM memory WHERE status IN ('pending','rejected') "
                   "AND created_at < ? ORDER BY id LIMIT ?)")
            for _ in range(max_batches):
                with conn:
                    cur = conn.execute(sql, (cutoff, batch))
                result["memory"] += cur.rowcount
                if cur.rowcount < batch:
                    break
        return result
    finally:
        conn.close()


def optimize_db(db_path: str) -> None:
    """启动期轻量维护：PRAGMA optimize（毫秒级，刷新查询计划统计）。"""
    conn = _busy_conn(db_path)
    try:
        conn.execute("PRAGMA optimize")
    finally:
        conn.close()


def vacuum_db(db_path: str) -> dict:
    """全库 VACUUM（显式调用；默认不在启动时执行）。

    代价（务必知晓）：VACUUM 期间持有写锁（其他写入阻塞），且需要约
    等于库大小的临时空间；WAL 模式下先 TRUNCATE checkpoint 再压缩。
    Returns: {"before_bytes", "after_bytes", "seconds"}。
    """
    import time
    before = Path(db_path).stat().st_size
    t0 = time.perf_counter()
    conn = _busy_conn(db_path)
    try:
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conn.execute("VACUUM")
        # VACUUM 的重写结果先落在 WAL，再 checkpoint 一次主库才会真正缩小
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    return {
        "before_bytes": before,
        "after_bytes": Path(db_path).stat().st_size,
        "seconds": round(time.perf_counter() - t0, 2),
    }

