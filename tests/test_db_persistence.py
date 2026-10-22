"""SQLite 持久化测试（FR-014 会话历史 / FR-021 溯源审计落库 / FR-015 查询改写）。

覆盖（测试用例说明书）：
- TC-023 溯源审计落库：init_db 建表种子 / 集成两轮落库（kb 带引用、refuse 带标记）
- TC-024 会话历史：create_session UPSERT / 往返读写 / list_sessions 倒序轮数
- TC-025 查询改写：离线 / 首轮原样透传（在线 LLM 改写需真实 API，走手测 TC-025b）
"""

import uuid
from pathlib import Path

from langchain_core.messages import HumanMessage

from agent.graph import build_graph
from config import get_embedder
from db import (
    create_session,
    get_conn,
    get_history,
    init_db,
    list_sessions,
    save_qa_record,
)
from document.indexer import build_index, get_collection
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from qa.rewrite import rewrite_query


def _build_kb(offline_cfg, sample_data_dir):
    """把样例文档建入临时向量库（离线假 embedding，FR-038）。"""
    docs = load_document(str(next(p for p in Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(
        docs, build_splitter(offline_cfg.chunk_size, offline_cfg.chunk_overlap)
    )
    build_index(
        chunks, get_embedder(offline_cfg),
        offline_cfg.collection_name, offline_cfg.persist_dir,
    )
    return get_collection(
        offline_cfg.collection_name, offline_cfg.persist_dir, get_embedder(offline_cfg)
    )


# ---------- TC-023a：init_db 建表 + 种子用户 ----------

def test_init_db_tables_and_seed_user(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    conn = get_conn(db)
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"user", "doc_visibility", "session", "qa_record"} <= tables
        row = conn.execute(
            "SELECT role FROM user WHERE username = 'cli_user'").fetchone()
        assert row and row["role"] == "admin", "种子用户 cli_user 缺失"
    finally:
        conn.close()
    # 幂等：重复 init 不报错、不重复种用户
    init_db(db)
    conn = get_conn(db)
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM user WHERE username = 'cli_user'").fetchone()[0]
        assert n == 1, "重复 init_db 不应重复种用户"
    finally:
        conn.close()


# ---------- TC-024a：create_session UPSERT ----------

def test_create_session_upsert(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "t1", title="什么是大模型幻觉？——首轮标题")
    create_session(db, "t1", title="第二轮问题不应覆盖标题")  # upsert 只刷活跃时间
    rows = list_sessions(db)
    assert len(rows) == 1, "同 thread_id 应 UPSERT 为一行"
    assert rows[0]["title"] == "什么是大模型幻觉？——首轮标题", "标题应首轮定格不被覆盖"


# ---------- TC-024b：save_qa_record + get_history 往返 ----------

def test_qa_record_roundtrip(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "t1", title="往返测试")
    citations = [{"no": 1, "source": "data/AI产品知识库.md", "section": "什么是大模型幻觉"}]
    save_qa_record(db, "t1", "什么是大模型幻觉？", "幻觉是指……[1]", False, citations)
    save_qa_record(db, "t1", "红烧肉怎么做？", "暂无相关资料", True, None)

    history = get_history(db, "t1")
    assert len(history) == 2, "应按轮次保存两条记录"
    assert history[0]["refused"] is False
    assert history[0]["citations"] == citations, "citations JSON 序列化往返应一致"
    assert history[1]["refused"] is True
    assert history[1]["citations"] == [], "NULL 反序列化应为空列表"


# ---------- TC-024c：list_sessions 倒序 + 轮数 ----------

def test_list_sessions_order_and_turns(offline_cfg):
    db = offline_cfg.db_path_abs
    init_db(db)
    create_session(db, "s-old", title="旧会话")
    save_qa_record(db, "s-old", "q1", "a1", False, None)
    create_session(db, "s-new", title="新会话")
    save_qa_record(db, "s-new", "q1", "a1", False, None)
    save_qa_record(db, "s-new", "q2", "a2", False, None)
    # 同秒内创建时间字符串相同，倒序不稳定 → 把旧会话活跃时间回拨到过去
    conn = get_conn(db)
    try:
        with conn:
            conn.execute(
                "UPDATE session SET updated_at = '2000-01-01T00:00:00' WHERE id = 's-old'")
    finally:
        conn.close()

    rows = list_sessions(db)
    assert [r["id"] for r in rows] == ["s-new", "s-old"], "应按最近活跃倒序"
    turns = {r["id"]: r["turns"] for r in rows}
    assert turns["s-new"] == 2 and turns["s-old"] == 1, "LEFT JOIN 轮数统计错误"


# ---------- TC-025：查询改写透传规则 ----------

def test_rewrite_passthrough(offline_cfg):
    q = "它的阈值是多少？"
    # 离线模式：假模型不支持改写任务 → 原样透传（LLD §2.7）
    assert rewrite_query(q, [HumanMessage(content="你好")], None, True) == q
    # 首轮（history 为空）：无需消解 → 原样透传
    assert rewrite_query(q, [], None, False) == q


# ---------- TC-023b：集成——离线全链路落库 ----------

def test_graph_audit_persistence(offline_cfg, sample_data_dir):
    """离线两轮（kb + refuse）→ session 1 行、qa_record 2 条、字段正确。"""
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)  # build_graph 内部 init_db（LLD §1.8）
    tid = str(uuid.uuid4())
    invoke_cfg = {"configurable": {"thread_id": tid}}

    graph.invoke({"question": "什么是大模型幻觉？"}, invoke_cfg)
    graph.invoke({"question": "红烧肉怎么做才好吃？"}, invoke_cfg)

    sessions = list_sessions(offline_cfg.db_path_abs)
    assert len(sessions) == 1, "同 thread_id 两轮应只登记一个会话"
    assert sessions[0]["id"] == tid
    assert sessions[0]["turns"] == 2
    assert sessions[0]["title"].startswith("什么是大模型幻觉"), "标题应取首轮问题"

    history = get_history(offline_cfg.db_path_abs, tid)
    assert len(history) == 2
    assert history[0]["refused"] is False and history[0]["citations"], "kb 轮应带引用明细"
    # v1.4：域外低分轮走 fallback 兜底闲聊——审计仍按「知识库未覆盖」标 refused
    assert history[1]["refused"] is True and history[1]["citations"] == [], "未命中轮应带标记无引用"
    assert history[1]["answer"]  # 兜底闲聊有回答内容（离线为闲聊模板）
