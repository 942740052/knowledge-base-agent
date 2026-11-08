"""工具调用与 MCP 集成测试（FR-024/025/026，测试用例说明书 TC-026/027/028）。

全部离线可测（FR-038 口径）：
- 本地工具为静态演示数据，无外部 API；
- MCP 走本地 stdio 子进程（拉起 mcp_demo_server.py），无网络依赖；
- 降级路径用假模型 / 假命令触发（FR-026）。
"""

import sys
import uuid
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from agent.graph import build_graph
from agent.tools import (
    TOOL_CATALOG,
    TOOL_REGISTRY,
    bind_tools,
    get_current_time,
    get_doc_stats,
    get_local_tools,
    get_tools_by_ids,
    get_weather,
    invoke_tool,
    is_tool_intent,
    load_mcp_tools,
    query_employee,
    query_db,
    run_tool_calls,
    select_tool_by_rule,
)
from config import get_embedder
from document.indexer import build_index, get_collection
from document.loader import load_document
from document.splitter import build_splitter, split_documents
from guard.refuse import UNAVAILABLE_MESSAGE
from utils.offline import OfflineChatModel

PROJECT_ROOT = Path(__file__).resolve().parent.parent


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


# ---------- TC-026：本地工具与意图路由（FR-024） ----------

def test_local_tools_execute(monkeypatch):
    # v1.31.0：天气只断言结构（城市名/温度/数据源），不依赖实况天气
    # （原断言「晴」会随真实天气变化而偶发失败）。固定在线返回串，
    # 避免离线演示分支（演示串不含数据源）与网络波动影响用例。
    monkeypatch.setattr("agent.tools._fetch_open_meteo", lambda lat, lon: "晴，气温 12~22℃")
    assert "星期" in get_current_time.invoke({})
    weather = get_weather.invoke({"city": "北京"})
    assert "北京" in weather
    assert "℃" in weather
    assert "数据源" in weather
    assert "算法部" in query_employee.invoke({"name": "张伟"})


def test_local_tools_unknown_input_guidance():
    # v1.23.2：全国坐标表后未知地名引导改为示例清单口径
    assert "暂未找到" in get_weather.invoke({"city": "火星"})
    assert "花名册" in query_employee.invoke({"name": "不存在的人"})


def test_get_local_tools_registry():
    names = {t.name for t in get_local_tools()}
    assert names == {"get_current_time", "get_weather", "query_employee"}


@pytest.mark.parametrize("question,expected", [
    ("现在几点了？", True),
    ("北京今天天气怎么样", True),
    ("帮我查一下员工李娜的电话", True),
    ("国庆放假公告是什么", True),
    ("统计一下知识库里各类文档的数量", True),
    ("按文件类型分别统计一下", True),
    ("那 markdown 文件一共有多少个分块", True),
    ("用 SQL 查一下 qa_record 表有多少条记录", True),
    ("知识库都收录了哪些文档？", True),
    ("列一下知识库里的文档", True),
    ("知识库里有哪些资料", True),
    ("把简历结构整理成表格", False),
    ("系统的拒答阈值是多少？", False),
    ("什么是大模型幻觉？", False),
])
def test_is_tool_intent(question, expected):
    assert is_tool_intent(question) is expected


def test_select_tool_by_rule():
    tools = get_local_tools()
    fn, kwargs = select_tool_by_rule("现在几点了", tools)
    assert fn.name == "get_current_time" and kwargs == {}
    fn, kwargs = select_tool_by_rule("上海天气怎么样", tools)
    assert fn.name == "get_weather" and kwargs == {"city": "上海"}
    fn, kwargs = select_tool_by_rule("帮我查员工张伟的电话", tools)
    assert fn.name == "query_employee" and kwargs == {"name": "张伟"}
    fn, kwargs = select_tool_by_rule("幻觉是什么", tools)
    assert fn is None and kwargs == {}


def test_select_tool_by_rule_doc_stats():
    """v1.9.4：文档统计意图命中（规则路径无参默认 all）。"""
    tools = get_tools_by_ids(["get_doc_stats"])
    fn, kwargs = select_tool_by_rule("统计一下知识库里各类文档的数量", tools)
    assert fn.name == "get_doc_stats" and kwargs == {"group_by": "all"}


def test_select_tool_by_rule_list_docs():
    """v1.20.1：文档清单意图命中（推荐问题「知识库都收录了哪些文档？」）。"""
    tools = get_tools_by_ids(["list_docs"])
    fn, kwargs = select_tool_by_rule("知识库都收录了哪些文档？", tools)
    assert fn.name == "list_docs" and kwargs == {"kb_id": 0}


def test_format_doc_list_permission_and_scope():
    """v1.20.1：清单先权限过滤、再按 kb 范围过滤；空授权不泄露存在性。"""
    from agent.tools import format_doc_list

    rows = [
        {"kb_id": 1, "kb_name": "公共库", "source": "a.md", "chunks": 12},
        {"kb_id": 1, "kb_name": "公共库", "source": "b.md", "chunks": 8},
        {"kb_id": 2, "kb_name": "财务库", "source": "c.md", "chunks": 5},
    ]
    text = format_doc_list(rows)
    assert "共 3 篇" in text and "公共库" in text and "财务库" in text
    # employee 口径：仅可见 a.md
    emp = format_doc_list(rows, visible=["a.md"])
    assert "共 1 篇" in emp and "b.md" not in emp and "c.md" not in emp
    # 库范围：仅 kb_id=2
    scoped = format_doc_list(rows, kb_id=2)
    assert "c.md" in scoped and "a.md" not in scoped
    # 无可见文档：通用提示，不列具体文档（不泄露存在性）
    none = format_doc_list(rows, visible=[])
    assert "暂无可见文档" in none and "a.md" not in none


def test_doc_stats_reads_vector_sources(tmp_path, monkeypatch):
    """v1.9.6：统计以向量库为主表（三口径分组 + group_by 过滤 + 空库）。"""
    from agent import tools as tools_mod
    from db import get_conn, init_db

    db = str(tmp_path / "stats.db")
    init_db(db)
    conn = get_conn(db)
    with conn:
        conn.execute(
            "INSERT INTO folder(name, created_at) VALUES('制度规范', '2026-01-01')")
        fid = conn.execute(
            "SELECT id FROM folder WHERE name = '制度规范'").fetchone()["id"]
    conn.close()
    monkeypatch.setattr(tools_mod, "_doc_stats_db_path", lambda: db)
    monkeypatch.setattr(tools_mod, "_doc_stats_rows", lambda: [
        {"source": "data/a.md", "chunks": 3, "status": "indexed", "folder_id": fid},
        {"source": "data/b.docx", "chunks": 0, "status": "failed", "folder_id": None},
        {"source": "data/c.txt", "chunks": 2, "status": "indexed", "folder_id": fid},
    ])

    out = tools_mod.get_doc_stats.invoke({})
    assert "共 3 个文档" in out and "5 个分块" in out
    # v1.9.5：每个维度同时给篇数与分块数（制度规范 = a.md 3 + c.txt 2 = 5）
    assert "制度规范 2 篇 / 5 分块" in out and "未归类 1 篇 / 0 分块" in out
    assert ".md 1 篇 / 3 分块" in out and ".docx 1 篇 / 0 分块" in out
    assert ".txt 1 篇 / 2 分块" in out
    assert "indexed 2 篇 / 5 分块" in out and "failed 1 篇 / 0 分块" in out

    only_type = tools_mod.get_doc_stats.invoke({"group_by": "type"})
    assert "按文件类型" in only_type and "按文件夹" not in only_type

    empty = str(tmp_path / "empty.db")
    init_db(empty)
    monkeypatch.setattr(tools_mod, "_doc_stats_db_path", lambda: empty)
    monkeypatch.setattr(tools_mod, "_doc_stats_rows", lambda: [])
    assert "暂无文档" in tools_mod.get_doc_stats.invoke({})


def test_doc_stats_counts_cli_docs_without_meta():
    """v1.9.6：CLI 入库（无 doc_meta 行）的文档仍计入统计，状态回退 indexed。"""
    from agent.tools import _merge_doc_rows

    rows = _merge_doc_rows(
        [{"source": "data/cli.md", "chunks": 9}],
        {"data/other.md": {"status": "indexed", "folder_id": 1}},
    )
    assert rows == [{"source": "data/cli.md", "chunks": 9,
                     "status": "indexed", "folder_id": None}]


def test_tool_catalog_matches_registry():
    """能力目录与注册表同源；内置智能体勾选的工具必须都能装载（防空壳）。"""
    from db import _BUILTIN_AGENTS

    assert {t["id"] for t in TOOL_CATALOG} == set(TOOL_REGISTRY)
    for agent in _BUILTIN_AGENTS:
        for tool_id in agent.get("tools") or []:
            assert tool_id in TOOL_REGISTRY, f"{agent['name']} -> {tool_id}"


def test_seed_v6_backfills_query_db_tool(tmp_path):
    """v1.9.5：老库（seed_version=4）升到 7 时补入 get_doc_stats + query_db。"""
    import json as _json

    from db import get_conn, init_db, seed_builtin_agents

    db = str(tmp_path / "seed.db")
    init_db(db)
    seed_builtin_agents(db)
    conn = get_conn(db)
    with conn:
        conn.execute(
            "UPDATE agent SET seed_version = 4, tools = ? "
            "WHERE name = '数据分析师'",
            (_json.dumps(["get_current_time"]),),
        )
    conn.close()

    seed_builtin_agents(db)
    conn = get_conn(db)
    row = conn.execute(
        "SELECT tools, seed_version FROM agent WHERE name = '数据分析师'"
    ).fetchone()
    conn.close()
    assert row["seed_version"] == 7
    tools = _json.loads(row["tools"])
    assert "get_doc_stats" in tools and "query_db" in tools


def test_seed_v7_appends_list_docs(tmp_path):
    """v1.20.1：seed_version=6 升 7 时仅给知识库问答追加 list_docs，不覆盖自选工具。"""
    import json as _json

    from db import get_conn, init_db, seed_builtin_agents

    db = str(tmp_path / "seed7.db")
    init_db(db)
    seed_builtin_agents(db)
    conn = get_conn(db)
    with conn:
        conn.execute(
            "UPDATE agent SET seed_version = 6, tools = ? "
            "WHERE name = '知识库问答'",
            (_json.dumps(["get_current_time"]),),
        )
        conn.execute(
            "UPDATE agent SET seed_version = 6, tools = ? "
            "WHERE name = '数据分析师'",
            (_json.dumps(["query_db"]),),
        )
    conn.close()

    seed_builtin_agents(db)
    conn = get_conn(db)
    kb_agent = conn.execute(
        "SELECT tools, seed_version FROM agent WHERE name = '知识库问答'"
    ).fetchone()
    analyst = conn.execute(
        "SELECT tools FROM agent WHERE name = '数据分析师'"
    ).fetchone()
    conn.close()
    assert kb_agent["seed_version"] == 7
    kb_tools = _json.loads(kb_agent["tools"])
    assert "list_docs" in kb_tools and "get_current_time" in kb_tools
    # 其它智能体不追加（保留用户自选）
    assert "list_docs" not in _json.loads(analyst["tools"])


def test_seed_v3_jump_backfills_tools(tmp_path):
    """v1.9.5：从 v1.8.3（seed_version=3）跨版本升级也不丢新增工具。"""
    import json as _json

    from db import get_conn, init_db, seed_builtin_agents

    db = str(tmp_path / "seed3.db")
    init_db(db)
    seed_builtin_agents(db)
    conn = get_conn(db)
    with conn:
        conn.execute(
            "UPDATE agent SET seed_version = 3, tools = ? "
            "WHERE name = '数据分析师'",
            (_json.dumps(["get_current_time"]),),
        )
    conn.close()

    seed_builtin_agents(db)
    conn = get_conn(db)
    row = conn.execute(
        "SELECT tools, seed_version FROM agent WHERE name = '数据分析师'"
    ).fetchone()
    conn.close()
    assert row["seed_version"] == 7
    assert "query_db" in _json.loads(row["tools"])


@pytest.mark.parametrize("sql,keyword", [
    ("DELETE FROM user", "仅允许 SELECT"),
    ("SELECT * FROM user; DROP TABLE user", "不允许多条"),
    ("SELECT * FROM user -- 注释", "不允许 SQL 注释"),
    ("SELECT password_hash FROM user", "敏感列"),
    ("SELECT * FROM secret_table", "白名单"),
])
def test_query_db_rejects_unsafe_sql(sql, keyword):
    """v1.9.5：只读 SQL 四层安全闸（写操作 / 多语句 / 注释 / 敏感列 / 表白名单）。"""
    out = query_db.invoke({"sql": sql})
    assert "未执行" in out and keyword in out


def test_query_db_readonly_execution(tmp_path, monkeypatch):
    """v1.9.5：只读查询真实执行 + 自动补 LIMIT + 敏感列不输出。"""
    from agent import tools as tools_mod
    from db import get_conn, init_db, seed_builtin_agents

    db = str(tmp_path / "sql.db")
    init_db(db)
    seed_builtin_agents(db)
    conn = get_conn(db)
    with conn:
        for i in range(3):
            conn.execute(
                "INSERT INTO user(username, password_hash, role, created_at) "
                "VALUES(?,?,?, '2026-01-01')",
                (f"probe{i}", "hash", "employee"),
            )
    conn.close()
    monkeypatch.setattr(tools_mod, "_doc_stats_db_path", lambda: db)

    out = tools_mod.query_db.invoke(
        {"sql": "SELECT role, COUNT(*) AS n FROM user GROUP BY role"})
    assert "查询结果" in out and "employee" in out

    no_limit = tools_mod.query_db.invoke({"sql": "SELECT id FROM user"})
    assert "查询结果" in no_limit

    bad = tools_mod.query_db.invoke({"sql": "SELECT nope FROM user"})
    assert "执行失败" in bad and "可查表" in bad


def test_select_tool_by_rule_chunk_followup():
    """v1.9.5：多轮追问「markdown 文件多少个分块」命中文档统计。"""
    tools = get_tools_by_ids(["get_doc_stats"])
    fn, kwargs = select_tool_by_rule("那 markdown 文件一共有多少个分块", tools)
    assert fn.name == "get_doc_stats"


def test_react_with_tools_multiround():
    """v1.9.5：有界多轮 ReAct——两步取数（查表清单 → 逐表计数）可完成。"""
    from agent.graph import _react_with_tools

    class FakeBound:
        def __init__(self, replies):
            self.replies = list(replies)

        def invoke(self, _msgs):
            return self.replies.pop(0)

    replies = [
        AIMessage(content="先查表清单", tool_calls=[
            {"name": "get_current_time", "args": {}, "id": "r1"}]),
        AIMessage(content="再逐表计数", tool_calls=[
            {"name": "get_weather", "args": {"city": "北京"}, "id": "r2"}]),
        AIMessage(content="最终清单：共 2 张表"),
    ]
    ai, called = _react_with_tools(FakeBound(replies), [], get_local_tools())
    assert ai.content == "最终清单：共 2 张表"
    assert called == ["get_current_time", "get_weather"]


def test_react_with_tools_caps_rounds():
    """v1.9.5：轮次上限生效，模型持续要工具也不会无限循环。"""
    from agent.graph import _react_with_tools

    class LoopBound:
        def invoke(self, _msgs):
            return AIMessage(content="", tool_calls=[
                {"name": "get_current_time", "args": {}, "id": uuid.uuid4().hex}])

    ai, called = _react_with_tools(LoopBound(), [], get_local_tools(), max_rounds=2)
    assert len(called) == 2 and ai.content == ""


# ---------- TC-026：工具调用执行与降级（FR-024/026） ----------

def test_run_tool_calls_success():
    ai = AIMessage(content="", tool_calls=[
        {"name": "get_weather", "args": {"city": "深圳"}, "id": "call-1"},
    ])
    msgs = run_tool_calls(ai.tool_calls, get_local_tools())
    assert len(msgs) == 1
    assert msgs[0].tool_call_id == "call-1"
    assert "深圳" in msgs[0].content


def test_run_tool_calls_degrades_on_error():
    """FR-026：执行异常 / 未知工具 → 错误回填，循环不中断。"""
    calls = [
        {"name": "get_weather", "args": {"city": None}, "id": "c1"},  # 校验失败
        {"name": "不存在的工具", "args": {}, "id": "c2"},
        {"name": "get_current_time", "args": {}, "id": "c3"},          # 正常执行
    ]
    msgs = run_tool_calls(calls, get_local_tools())
    assert len(msgs) == 3, "单次失败不应中断循环"
    assert "执行失败" in msgs[0].content
    assert "未找到工具" in msgs[1].content
    assert "星期" in msgs[2].content


def test_bind_tools_degrades_for_offline_model():
    """FR-026：假模型不支持工具协议 → 绑定失败降级 (原模型, False)。"""
    model = OfflineChatModel()
    bound, ok = bind_tools(model, get_local_tools())
    assert ok is False and bound is model


def test_stream_answer_safe_keeps_partial():
    """FR-026：流式中断 → 保留已生成部分 + 中断标记。"""
    from langchain_core.messages import AIMessageChunk

    from qa.generator import INTERRUPTED_SUFFIX, stream_answer_safe

    class FlakyModel:
        def stream(self, messages):
            yield AIMessageChunk(content="已生成的部分内容。")
            raise RuntimeError("模拟生成中断")

    answer = stream_answer_safe(FlakyModel(), [HumanMessage(content="q")])
    assert answer.startswith("已生成的部分内容。")
    assert answer.endswith(INTERRUPTED_SUFFIX)


def test_stream_answer_safe_retries_empty_response():
    """v1.8.3：上游空响应（0 token）→ 重试一次拿到正常回答。"""
    from langchain_core.messages import AIMessageChunk

    from qa.generator import stream_answer_safe

    class OnceEmpty:
        def __init__(self):
            self.calls = 0

        def stream(self, messages):
            self.calls += 1
            if self.calls == 1:
                return iter(())            # 第一次：空响应
            yield AIMessageChunk(content="重试后的回答。")

    model = OnceEmpty()
    answer = stream_answer_safe(model, [HumanMessage(content="q")])
    assert answer == "重试后的回答。"
    assert model.calls == 2


def test_stream_answer_safe_empty_message_when_always_empty():
    """v1.8.3：连续空响应 → 返回可感知的空响应提示，而非空串。"""
    from qa.generator import EMPTY_ANSWER_MESSAGE, stream_answer_safe

    class AlwaysEmpty:
        def stream(self, messages):
            return iter(())

    answer = stream_answer_safe(AlwaysEmpty(), [HumanMessage(content="q")])
    assert answer == EMPTY_ANSWER_MESSAGE and answer


# ---------- TC-026：编排图工具分支（离线降级链路） ----------

def test_graph_tools_route_offline(offline_cfg, sample_data_dir):
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}

    state = graph.invoke({"question": "现在几点了？"}, cfg)
    assert state["route"] == "tools"
    assert "get_current_time" in state["answer"] and "星期" in state["answer"]

    state = graph.invoke({"question": "上海天气怎么样？"}, cfg)
    assert state["route"] == "tools"
    assert "get_weather" in state["answer"] and "上海" in state["answer"]

    state = graph.invoke({"question": "帮我查一下员工李娜的电话"}, cfg)
    assert state["route"] == "tools"
    assert "query_employee" in state["answer"] and "产品部" in state["answer"]


def test_graph_tools_disabled(offline_cfg, sample_data_dir):
    """tools_enabled=False → 工具问题不再进工具分支，走检索/拒答链路。"""
    offline_cfg.tools_enabled = False
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)
    state = graph.invoke(
        {"question": "现在几点了？"}, {"configurable": {"thread_id": str(uuid.uuid4())}}
    )
    assert state["route"] != "tools"


def test_graph_refuse_degraded_message(offline_cfg, sample_data_dir, monkeypatch):
    """FR-026：检索失败 → 拒答分支 + degraded 标记 → 「暂不可用」文案。"""
    _build_kb(offline_cfg, sample_data_dir)
    import agent.graph as graph_mod

    def boom(*args, **kwargs):
        raise RuntimeError("模拟检索服务故障")

    monkeypatch.setattr(graph_mod, "hybrid_retrieve", boom)
    graph = build_graph(offline_cfg)
    state = graph.invoke(
        {"question": "什么是大模型幻觉？"},
        {"configurable": {"thread_id": str(uuid.uuid4())}},
    )
    assert state["route"] == "refuse"
    assert state["answer"] == UNAVAILABLE_MESSAGE


def test_graph_fallback_for_offtopic(offline_cfg, sample_data_dir):
    """v1.4：知识库未命中（有检索结果但低分）→ fallback 兜底闲聊。

    与 refuse 的边界：权限恒空/降级仍拒答（test_visibility / 上一用例）；
    本用例验证低分域外题走 fallback，且审计 refused=True（知识库未覆盖）。
    """
    import sqlite3

    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg)
    tid = str(uuid.uuid4())
    state = graph.invoke(
        {"question": "红烧肉怎么做才好吃？"},
        {"configurable": {"thread_id": tid}},
    )
    assert state["route"] == "fallback"
    assert state["answer"]
    conn = sqlite3.connect(offline_cfg.db_path_abs)
    row = conn.execute(
        "SELECT refused FROM qa_record WHERE session_id = ?", (tid,)
    ).fetchone()
    conn.close()
    assert row is not None and row[0] == 1


def test_graph_hybrid_agent_without_web_switch_still_web(offline_cfg, sample_data_dir):
    """v1.8.4：类型是唯一事实来源——hybrid/web 即便库里 web_search=0（历史脏数据），
    运行时也按联网处理，未命中转 web 而不是 fallback。"""
    _build_kb(offline_cfg, sample_data_dir)
    graph = build_graph(offline_cfg, agent={
        "mode": "fast", "agent_type": "hybrid", "kb_enabled": True,
        "web_search": False,
    })
    state = graph.invoke(
        {"question": "红烧肉怎么做才好吃？"},
        {"configurable": {"thread_id": str(uuid.uuid4())}},
    )
    assert state["route"] == "web"


def test_normalize_web_query_date_colloquialism():
    """v1.9.2：口语日期连写规范化——避免搜索引擎把「202610月24号」当普通
    字符串，召回到赛前预告稿而非赛后结果稿（纯函数，离线可测）。"""
    from agent.tools import normalize_web_query

    assert (normalize_web_query("英雄联盟202610月24号的S赛第一轮瑞士轮赛果")
            == "英雄联盟2026年10月24日的S赛第一轮瑞士轮赛果")
    assert normalize_web_query("10月24号赛果") == "10月24日赛果"
    # 已规范表述、无日期、越界值均不误改
    assert normalize_web_query("2026年10月24日赛果") == "2026年10月24日赛果"
    assert normalize_web_query("红烧肉怎么做") == "红烧肉怎么做"
    assert normalize_web_query("型号202613月45号") == "型号202613月45号"
    assert normalize_web_query("") == ""


def test_normalize_web_query_mixed_separators():
    """v1.9.2 补：用户实测写法「202610.24日年」（年份粘连 + 点分隔 + 尾巴
    年份错位）——首版正则只认「月」字，这类写法漏过规范化，导致深度推理
    与快速问答召回集不同（快速答出赛果、深度只答赛程）。"""
    from agent.tools import normalize_web_query

    # 用户原句（截图里的写法）
    assert (normalize_web_query("英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么")
            == "英雄联盟2026年10月24日S赛瑞士轮LPL的成绩都是什么")
    # 标准点/斜杠/短横分隔
    assert normalize_web_query("2026.10.24赛果") == "2026年10月24日赛果"
    assert normalize_web_query("2026/10/24赛果") == "2026年10月24日赛果"
    assert normalize_web_query("2026-10-24赛果") == "2026年10月24日赛果"
    # 年份与月份粘连 + 单分隔符
    assert normalize_web_query("2026-10.24赛果") == "2026年10月24日赛果"
    # 结尾口语「号」与错位「年」
    assert normalize_web_query("2026.10.24号赛果") == "2026年10月24日赛果"
    assert normalize_web_query("2026.10.24年赛果") == "2026年10月24日赛果"
    # 越界仍不误改（13 月 / 45 日）
    assert normalize_web_query("2026.13.45赛果") == "2026.13.45赛果"
    assert normalize_web_query("版本2026.10.24发布") == "版本2026年10月24日发布"


# ---------- TC-027：MCP 集成（FR-025，本地 stdio 无网络） ----------

def test_load_mcp_tools_degrades_on_bogus_command():
    """FR-026：MCP 不可达 → WARN 留痕 + 空工具集。"""
    assert load_mcp_tools(["no_such_command_xyz_123"]) == []


def test_load_mcp_tools_stdio_roundtrip():
    """真实 stdio 链路：拉起 mcp_demo_server.py → 装载 get_notice → 调用。"""
    tools = load_mcp_tools([sys.executable, str(PROJECT_ROOT / "mcp_demo_server.py")])
    names = {t.name for t in tools}
    assert "get_notice" in names
    notice = next(t for t in tools if t.name == "get_notice")
    # MCP 转换工具为 async-only，统一经 invoke_tool 同步驱动
    assert "放假" in invoke_tool(notice, {"keyword": "国庆"})


def test_graph_mcp_tool_offline_stdio(offline_cfg, sample_data_dir):
    """离线全链路：公告问题 → tools 路由 → 规则选择 → MCP get_notice 调用。"""
    _build_kb(offline_cfg, sample_data_dir)
    offline_cfg.mcp_command = f'"{sys.executable}" "{PROJECT_ROOT / "mcp_demo_server.py"}"'
    graph = build_graph(offline_cfg)
    state = graph.invoke(
        {"question": "国庆放假公告是什么？"},
        {"configurable": {"thread_id": str(uuid.uuid4())}},
    )
    assert state["route"] == "tools"
    assert "放假" in state["answer"], "MCP 工具未被调用或未返回公告内容"
