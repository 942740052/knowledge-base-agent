"""离线验证对话分流、Wiki 来源与用量口径。"""

from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from langchain_core.documents import Document
from langchain_core.messages import AIMessageChunk

import api.chat as chat_api
import api.knowledge as knowledge_api
import api.wiki as wiki_api
from agent.graph import build_graph
from agent.intent import assistant_intent
from api.deps import get_current_user
from config import get_embedder
from db import (
    complete_wiki_page,
    create_kb,
    create_wiki_page,
    get_conn,
    init_db,
    remove_visibility,
    replace_wiki_edges,
    set_visibility,
    usage_summary,
)
from document.indexer import add_documents


@pytest.fixture()
def indexed_scope(offline_cfg, tmp_path):
    cfg = offline_cfg
    cfg.data_dir = str(tmp_path / "data")
    init_db(cfg.db_path_abs)
    kb = create_kb(cfg.db_path_abs, "入职资料库", "", "document", "onboarding", 400, 50, 1)
    for collection, source, text in [
        (cfg.collection_name, "日常安排.md", "办公室开放时间为周一至周五。"),
        (kb["collection_name"], "入职指南.md", "工牌在一楼前台领取。"),
        (kb["collection_name"], "未发布草稿.md", "暂定内容，仅供管理员确认。"),
    ]:
        chunks = [Document(page_content=text, metadata={"source": source, "chunk_index": 0})]
        add_documents(chunks, get_embedder(cfg), collection, cfg.persist_dir_abs)
        if source != "未发布草稿.md":
            set_visibility(cfg.db_path_abs, source, "employee")
    return cfg, kb


@pytest.mark.parametrize(("question", "intent"), [
    ("介绍下自己", "identity"),
    ("咱们知识库内容有什么可以查询", "catalog"),
    ("介绍下我们的知识库", "catalog"),
    ("你能帮我查询员工入职流程吗", ""),
    ("企业知识库通常怎么设计？", ""),
])
def test_intents(question, intent):
    assert assistant_intent(question) == intent


def test_catalog_respects_scope_and_web_isolation(indexed_scope):
    cfg, kb = indexed_scope
    graph = build_graph(cfg, {"id": 1, "role": "employee"}, kb_ids=[kb["id"]],
                        agent={"mode": "fast", "agent_type": "hybrid"})
    opts = {"configurable": {"thread_id": "catalog"}}
    intro = graph.invoke({"question": "介绍下自己"}, opts)
    assert intro["route"] == "casual" and intro["local_answer"]
    assert "知库" in intro["answer"]
    result = graph.invoke({"question": "咱们知识库内容有什么可以查询"}, opts)
    assert result["route"] == "catalog"
    assert "入职指南.md" in result["answer"]
    assert "未发布草稿" not in result["answer"] and "日常安排" not in result["answer"]
    assert not result["context"] and not result["web_sources"]
    cfg.refuse_threshold = 1.0
    scoped = build_graph(cfg, {"id": 1, "role": "employee"}, kb_ids=[kb["id"]],
                         agent={"mode": "fast", "agent_type": "hybrid"})
    assert scoped.invoke({"question": "红烧肉怎么做"}, opts)["route"] == "refuse"


def test_usage_uses_one_date_range(offline_cfg):
    path = offline_cfg.db_path_abs
    init_db(path)
    today = date.today()
    start = today - timedelta(days=1)
    with get_conn(path) as conn:
        conn.executemany(
            """INSERT INTO message_usage
               (session_id, user_id, route, total_tokens, duration_ms, created_at)
               VALUES ('t', 1, ?, ?, ?, ?)""",
            [
                ("kb", 500, 10, (start - timedelta(days=1)).isoformat() + "T23:59:59"),
                ("kb", 12, 200, start.isoformat() + "T00:00:00"),
                ("catalog", None, 30, today.isoformat() + "T01:00:00"),
                ("web", 0, 100, today.isoformat() + "T01:01:00"),
                ("web", 60, 100, (today + timedelta(days=1)).isoformat() + "T00:00:00"),
            ],
        )
    summary = usage_summary(path, user_id=1, days=2)
    assert summary["window"] == {"start_day": start.isoformat(), "end_day": today.isoformat()}
    assert summary["totals"]["turns"] == 3
    assert summary["totals"]["total_tokens"] == 12
    assert summary["totals"]["with_tokens"] == 2
    assert summary["totals"]["avg_duration_ms"] == 110
    assert sum(row["turns"] for row in summary["by_route"]) == 3
    assert summary["by_day"][-1]["with_tokens"] == 1


def test_usage_deduplicates_model_chunks_and_excludes_rewrite():
    class Graph:
        def stream(self, *_args, **_kwargs):
            for node, reply, counts in [
                ("rewrite_node", "rewrite", (50, 3)),
                ("tools_node", "answer-one", (10, 2)),
                ("tools_node", "answer-one", (10, 2)),
                ("tools_node", "answer-two", (20, 3)),
            ]:
                prompt, answer = counts
                chunk = AIMessageChunk(id=reply, content="text", usage_metadata={
                    "input_tokens": prompt, "output_tokens": answer, "total_tokens": prompt + answer,
                })
                yield "messages", (chunk, {"langgraph_node": node})

    events, _, usage = chat_api.stream_answer(Graph(), "问句", "thread")
    assert all(event[0] != "token" for event in events)
    assert usage == {"input_tokens": 30, "output_tokens": 5, "total_tokens": 35}


@pytest.fixture()
def role_client(indexed_scope, monkeypatch):
    cfg, _ = indexed_scope
    role = {"id": 1, "role": "admin"}
    app = FastAPI()
    app.dependency_overrides[get_current_user] = lambda: role
    for module, prefix in [(chat_api, "/api"), (wiki_api, "/api/wiki"), (knowledge_api, "/api/knowledge")]:
        monkeypatch.setattr(module, "get_cfg", lambda: cfg)
        app.include_router(module.router, prefix=prefix)
    return TestClient(app), role


def test_wiki_multi_collection_generation_and_source_permissions(indexed_scope, role_client):
    cfg, _ = indexed_scope
    client, role = role_client
    one = create_wiki_page(cfg.db_path_abs, "归档旧页", [str(Path(cfg.data_dir) / "日常安排.md")])["id"]
    private = create_wiki_page(cfg.db_path_abs, "草稿页面", ["未发布草稿.md"])["id"]
    complete_wiki_page(cfg.db_path_abs, private, "内部内容", "online", [])
    complete_wiki_page(cfg.db_path_abs, one, "可见文章 [[草稿页面]]", "online", [(private, None)])
    made = client.post("/api/wiki/generate", json={
        "title": "新员工指南", "sources": ["入职指南.md", "日常安排.md"],
    })
    assert made.status_code == 200
    made_id = made.json()["id"]
    detail = client.get(f"/api/wiki/pages/{made_id}").json()
    assert detail["status"] == "ready" and detail["generation_mode"] == "offline"
    assert "一楼前台" in detail["content_md"] and "办公室开放" in detail["content_md"]
    replace_wiki_edges(cfg.db_path_abs, made_id, [(one, None)])
    role["role"] = "employee"
    rows = client.get("/api/wiki/pages").json()
    assert {page["id"] for page in rows} == {one, made_id}
    assert next(page for page in rows if page["id"] == one)["sources"] == ["日常安排.md"]
    assert "草稿页面" not in client.get(f"/api/wiki/pages/{one}").json()["content_md"]
    assert client.get(f"/api/wiki/pages/{private}").status_code == 404
    assert {edge["dst_page_id"] for edge in client.get("/api/wiki/graph").json()["edges"]} == {one}
    remove_visibility(cfg.db_path_abs, "入职指南.md", "employee")
    assert client.get(f"/api/wiki/pages/{made_id}").status_code == 404
    assert not client.get("/api/wiki/graph").json()["edges"]


def test_wiki_windows_migration_respects_the_registered_root_and_all_grants(
    indexed_scope, role_client,
):
    cfg, _ = indexed_scope
    client, role = role_client
    root = r"D:\old-project\data"
    cfg.wiki_legacy_windows_data_dir = root
    archived = [
        ("已发布旧页", [root + r"\日常安排.md"]),
        ("相邻目录", [root + r"-other\日常安排.md"]),
        ("上级目录跳转", [root + r"\child\..\日常安排.md"]),
        ("混合来源", [root + r"\日常安排.md", root + r"\未发布草稿.md"]),
    ]
    ids = []
    for title, sources in archived:
        page_id = create_wiki_page(cfg.db_path_abs, title, sources)["id"]
        complete_wiki_page(cfg.db_path_abs, page_id, "正文", "offline", [])
        ids.append(page_id)

    response = client.post(f"/api/wiki/pages/{ids[0]}/retry")
    assert response.status_code == 200
    detail = client.get(f"/api/wiki/pages/{ids[0]}").json()
    assert detail["employee_visible"] is True
    assert detail["sources"] == ["日常安排.md"]
    assert "办公室开放" in detail["content_md"]
    pages = client.get("/api/wiki/pages").json()
    assert {p["id"]: p["employee_visible"] for p in pages} == dict(
        zip(ids, [True, False, False, False], strict=True)
    )

    role["role"] = "employee"
    rows = client.get("/api/wiki/pages").json()
    assert [p["id"] for p in rows] == ids[:1]
    assert "employee_visible" not in rows[0]
    assert [n["id"] for n in client.get("/api/wiki/graph").json()["nodes"]] == ids[:1]
    for page_id in ids[1:]:
        assert client.get(f"/api/wiki/pages/{page_id}").status_code == 404

    cfg.wiki_legacy_windows_data_dir = ""
    assert client.get("/api/wiki/pages").json() == []


def test_scoped_requests_reject_unavailable_kb_and_allow_cross_kb_mention(indexed_scope, role_client):
    _, kb = indexed_scope
    client, role = role_client
    role["role"] = "employee"
    assert client.post("/api/chat", json={"question": "名单", "kb_ids": [99999]}).status_code == 400
    assert client.post("/api/knowledge/search", json={"query": "工牌", "kb_id": 99999}).status_code == 404
    response = client.post("/api/chat", json={
        "question": "工牌在哪里领取", "mention_sources": ["入职指南.md"], "kb_ids": [kb["id"]],
    })
    assert response.status_code == 200 and "event: final" in response.text
    assert "一楼前台" in response.text


def test_broken_chat_stream_has_no_final_or_usage(indexed_scope, role_client, monkeypatch):
    cfg, _ = indexed_scope
    client, _ = role_client

    class BrokenGraph:
        def get_state(self, *_args):
            return SimpleNamespace(values={})

        def stream(self, *_args, **_kwargs):
            yield "values", {"route": "kb", "answer": "上一轮残留"}
            raise RuntimeError("connection interrupted")

    monkeypatch.setattr(chat_api, "build_graph", lambda *_args, **_kwargs: BrokenGraph())
    response = client.post("/api/chat", json={"question": "测试断流"})
    assert response.status_code == 200
    assert "event: error" in response.text and "event: final" not in response.text
    assert usage_summary(cfg.db_path_abs)["totals"]["turns"] == 0
