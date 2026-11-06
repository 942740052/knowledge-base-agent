"""v1.19.x P1 自动化补齐（v1.19.8，2026-11-03）。

覆盖上一轮缺口清单中六项 P1（全离线，不触网、不启浏览器）：
1. v1.18.4 侧栏收起态：源码级 CSS / 类名 / 可见性逻辑断言；
2. v1.19.0 时效检索参数：news / days=2 / max_results=12 的取值与生效路径；
3. v1.19.1 时效扩词、排除词、时间提示注入；
4. v1.19.2 MCP 逐服务独立连接与故障隔离（mock client）；
5. v1.19.4 SSE stage.detail（offline 夹具接口测试）；
6. v1.19.4 web_sources 结构与改写提示词「话题切换」静态断言。
"""

import importlib
import json
import re
import sys
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
PROJECT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def api_cfg(offline_cfg, monkeypatch):
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.skills"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture()
def client(api_cfg):
    from api.app import app
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


# ---------- 通用 helper ----------

def _login(client, username, password):
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _admin_headers(client, cfg, username="p1_admin", password="admin123456"):
    from auth import register
    from db import init_db
    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, username, password, role="admin")
    return _login(client, username, password)


def _build_kb(cfg, sample_data_dir):
    from config import get_embedder
    from document.indexer import build_index
    from document.loader import load_document
    from document.splitter import build_splitter, split_documents

    docs = load_document(str(next(Path(sample_data_dir).glob("*.md"))))
    chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
    build_index(chunks, get_embedder(cfg), cfg.collection_name, cfg.persist_dir)


def _sse_events(body: str):
    events = []
    name = None
    for line in body.splitlines():
        if line.startswith("event: "):
            name = line[7:].strip()
        elif line.startswith("data: "):
            events.append((name, json.loads(line[6:])))
    return events


# ---------- 1. v1.18.4 侧栏收起态（源码级断言） ----------

class TestSidebarCollapsedSource:
    """不依赖浏览器：直接断言 MainLayout 的类绑定、CSS 与交互分支。"""

    @pytest.fixture()
    def source(self):
        return (PROJECT / "frontend" / "src" / "layouts" / "MainLayout.vue").read_text(
            encoding="utf-8")

    def test_collapsed_class_binding_and_72px_width(self, source):
        # v1.20.1：收起态 = 手动 collapsed 或窄视口 isNarrow；两者均走 72px 图标栏
        assert "class=\"zk-sidebar\"" in source
        assert (":class=\"{ 'is-collapsed': collapsed || isNarrow, "
                "'is-dragging': dragging }\"") in source
        assert ".zk-sidebar.is-collapsed { width: 72px; }" in source
        assert "@media (max-width: 959.98px)" in source
        assert ".zk-sidebar { width: 72px; }" in source
        # 窄视口监听与按钮/拖拽手柄隐藏（宽度不可交互时不给误导入口）
        assert "const isNarrow = ref(false)" in source
        assert "isNarrow.value = window.innerWidth < 960" in source
        assert "window.addEventListener('resize', syncNarrow)" in source
        assert "window.removeEventListener('resize', syncNarrow)" in source
        assert '<div v-if="!isNarrow" class="zk-drag-bar"' in source

    def test_toggle_is_the_only_top_icon_left_visible(self, source):
        # 收起态只隐藏「非 toggle」的图标按钮，toggle 自身必须保留（否则无法展开）
        assert "class=\"zk-icon-btn zk-toggle\"" in source
        assert "@click=\"collapsed = !collapsed\"" in source
        assert ".zk-sidebar.is-collapsed .zk-brand-actions .zk-icon-btn:not(.zk-toggle)" in source
        assert "display: none;" in source

    def test_labels_hidden_icons_kept_and_centered(self, source):
        # 文案/会话区/用户列隐藏，图标按钮仍以 inline-flex 显示；品牌/导航/用户三块居中
        assert ".zk-sidebar.is-collapsed .zk-brand-name," in source
        assert ".zk-sidebar.is-collapsed .zk-nav-label," in source
        assert ".zk-sidebar.is-collapsed .zk-user-col { display: none; }" in source
        assert ".zk-sidebar.is-collapsed .zk-brand-row { justify-content: center;" in source
        assert ".zk-sidebar.is-collapsed .zk-nav { justify-content: center;" in source
        assert ".zk-sidebar.is-collapsed .zk-user { justify-content: center;" in source
        assert ".zk-icon-btn {" in source
        assert "display: inline-flex;" in source

    def test_drag_collapse_and_expand_branches(self, source):
        # 拖拽到 <=200px 收起；已收起时右拖立即展开；宽度持久化 localStorage
        assert "if (w <= 200) collapsed.value = true" in source
        assert "collapsed.value = true" in source
        assert "else if (collapsed.value && ev.clientX - startX > 0) collapsed.value = false" in source
        assert "collapsed.value = false" in source
        assert "localStorage.setItem" in source


# ---------- 2/3. v1.19.0 时效参数与 v1.19.1 扩词/排除/提示 ----------

class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _install_fake_web(monkeypatch):
    """把 Tavily 端点替换为本地假响应，并捕获真实请求体（真实反映被测分支）。"""
    import urllib.request
    import agent.tools as tools

    captured: list[dict] = []
    monkeypatch.setattr(tools, "_resolve_search_provider",
                        lambda: ("tvly-p1", "https://tavily.p1.local"))

    def fake_urlopen(req, timeout=None):
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse({
            "answer": "整合摘要：瑞士轮第三日 CFO 0-1 T1。",
            "results": [{"title": "瑞士轮第三日赛果", "url": "https://news.example/a",
                         "content": "战报正文"}],
        })

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return tools.web_search, captured


class TestWebSearchRecencyParams:
    def test_recency_uses_news_topic_days_and_12_results(self, monkeypatch):
        tool, captured = _install_fake_web(monkeypatch)
        # v1.23.1：赛果锚词只对赛果类话题追加——新闻话题走时效窗口但无锚词
        out = tool.invoke({"query": "今天 AI 行业有什么新闻"})
        body = captured[0]
        assert body["topic"] == "news"
        assert body["days"] == 2
        assert body["max_results"] == 12   # 用户口径里的「12」是条数，不是 days
        assert body["days"] != 12
        assert body["search_depth"] == "advanced"
        assert body["include_answer"] is True
        assert "赛果 比分 战报" not in body["query"]
        assert body["exclude_terms"] == ["前瞻", "预测"]
        assert "【时效说明】" not in out

    def test_non_recency_keeps_default_shape(self, monkeypatch):
        tool, captured = _install_fake_web(monkeypatch)
        out = tool.invoke({"query": "如何配置知识库空间"})
        body = captured[0]
        assert body["max_results"] == 8
        assert "topic" not in body and "days" not in body and "exclude_terms" not in body
        assert body["query"] == "如何配置知识库空间"
        assert "赛果 比分 战报" not in body["query"]
        assert "【时效说明】" not in out
        assert "【联网搜索摘要（多来源整合）】" in out

    def test_anchor_query_is_not_expanded_but_still_news(self, monkeypatch):
        tool, captured = _install_fake_web(monkeypatch)
        tool.invoke({"query": "今天的比分是多少"})
        body = captured[0]
        assert body["query"] == "今天的比分是多少"
        assert body["topic"] == "news" and body["days"] == 2
        assert body["max_results"] == 12

    def test_missing_provider_and_network_failure_degrade(self, monkeypatch):
        import urllib.request
        import agent.tools as tools

        monkeypatch.setattr(tools, "_resolve_search_provider", lambda: None)
        assert "未启用" in tools.web_search.invoke({"query": "今天的新闻"})

        monkeypatch.setattr(tools, "_resolve_search_provider",
                            lambda: ("tvly-p1", "https://tavily.p1.local"))

        def boom(req, timeout=None):
            raise OSError("network down")

        monkeypatch.setattr(urllib.request, "urlopen", boom)
        assert "网络搜索请求失败" in tools.web_search.invoke({"query": "今天的新闻"})


class TestRecencyExpansionAndHint:
    def test_recency_regex_matches_keywords_only(self):
        from agent.tools import _RECENCY_QUERY_RE
        for q in ("今天有什么新闻", "最新战报", "最近赛事结果", "现在的直播比分"):
            assert _RECENCY_QUERY_RE.search(q), q
        assert not _RECENCY_QUERY_RE.search("公司年假政策是什么")
        assert not _RECENCY_QUERY_RE.search("知识库切分策略")

    def test_expand_only_when_no_result_anchor(self):
        from agent.tools import _expand_recency_query
        assert _expand_recency_query("今天赛事") == "今天赛事 赛果 比分 战报"
        for anchored in ("今天的赛果", "现在的比分", "最新战报", "比赛结果"):
            assert _expand_recency_query(anchored) == anchored

    def test_hint_is_first_line_and_keeps_payload(self):
        from agent.tools import _inject_recency_hint
        lines = ["1. 战报（https://a）", "   正文"]
        out = _inject_recency_hint(lines)
        assert out[0].startswith("【时效说明】")
        assert "近 2 天" in out[0]
        assert "注明日期" in out[0]
        assert "0:0" in out[0] and "未开赛" in out[0]
        assert out[1:] == lines


# ---------- 4. v1.19.2 MCP 逐服务独立连接与故障隔离 ----------

class _FakeMCPClient:
    created: list[dict] = []

    def __init__(self, servers):
        self.servers = servers
        type(self).created.append(servers)

    async def get_tools(self):
        name = next(iter(self.servers))
        if "bad" in name:
            raise RuntimeError("connection refused")
        return [f"{name}-tool-1", f"{name}-tool-2"]


def _patch_mcp(monkeypatch):
    import langchain_mcp_adapters.client as client_mod
    _FakeMCPClient.created = []
    monkeypatch.setattr(client_mod, "MultiServerMCPClient", _FakeMCPClient)


class TestMcpPerServiceIsolation:
    def test_one_bad_service_does_not_block_healthy_ones(self, monkeypatch):
        from agent.tools import load_mcp_servers
        _patch_mcp(monkeypatch)
        tools = load_mcp_servers([
            {"name": "good-a", "transport": "stdio", "command": "python", "args": []},
            {"name": "bad", "transport": "stdio", "command": "python", "args": []},
            {"name": "good-b", "transport": "sse", "url": "http://127.0.0.1:8327/sse"},
        ])
        names = [getattr(t, "name", str(t)) for t in tools]
        assert "good-a-tool-1" in names and "good-b-tool-2" in names
        assert not any("bad" in n for n in names)
        assert len(_FakeMCPClient.created) == 3  # 三个服务各建独立 client

    def test_each_client_carries_exactly_one_service(self, monkeypatch):
        from agent.tools import load_mcp_servers
        _patch_mcp(monkeypatch)
        load_mcp_servers([
            {"name": "good-a", "transport": "stdio", "command": "python", "args": []},
            {"name": "good-b", "transport": "sse", "url": "http://127.0.0.1:8327/sse"},
        ])
        assert len(_FakeMCPClient.created) == 2
        assert [len(s) for s in _FakeMCPClient.created] == [1, 1]
        assert [next(iter(s)) for s in _FakeMCPClient.created] == ["good-a", "good-b"]

    def test_invalid_entries_skipped_and_all_bad_returns_empty(self, monkeypatch):
        from agent.tools import load_mcp_servers
        _patch_mcp(monkeypatch)
        tools = load_mcp_servers([
            {"name": "off", "enabled": False, "transport": "stdio",
             "command": "python", "args": []},
            {"name": "no-cmd", "transport": "stdio", "args": []},
            {"name": "no-url", "transport": "sse"},
            {"name": "weird", "transport": "unknown"},
        ])
        assert tools == []
        assert _FakeMCPClient.created == []  # 非法配置在连接前被挡下

        # 仅剩坏服务：建连并抛错，但只 WARN 跳过，不向上抛出、不返回工具
        assert load_mcp_servers([
            {"name": "bad", "transport": "stdio", "command": "python", "args": []},
        ]) == []
        assert len(_FakeMCPClient.created) == 1  # 确实尝试过一次连接


# ---------- 5. v1.19.4 SSE stage.detail（接口测试，offline 夹具） ----------

class TestSseStageDetail:
    def test_miss_detail_and_optional_field_contract(self, client, api_cfg):
        headers = _admin_headers(client, api_cfg)
        resp = client.post(
            "/api/chat",
            json={"question": "公司年假政策是什么？", "thread_id": "p1-sse-miss"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        stages = [d for e, d in _sse_events(resp.text) if e == "stage"]
        assert stages, resp.text

        retrieve_done = [d for d in stages if d["stage"] == "retrieve" and d["status"] == "done"]
        assert retrieve_done, stages
        assert retrieve_done[0]["detail"] == "知识库未命中片段"

        # detail 只在非空时下发：running 事件与离线首轮 rewrite 不得带该键
        for d in stages:
            if d["status"] == "running":
                assert "detail" not in d
        rewrite_done = [d for d in stages if d["stage"] == "rewrite" and d["status"] == "done"]
        assert rewrite_done and "detail" not in rewrite_done[0]

        final = [d for e, d in _sse_events(resp.text) if e == "final"]
        assert final and {"route", "answer", "citations"} <= set(final[0])

    def test_hit_detail_contains_count_and_source_name(self, client, api_cfg, sample_data_dir):
        _build_kb(api_cfg, sample_data_dir)
        headers = _admin_headers(client, api_cfg)
        resp = client.post(
            "/api/chat",
            json={"question": "什么是大模型幻觉？", "thread_id": "p1-sse-hit"},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text
        stages = [d for e, d in _sse_events(resp.text) if e == "stage"]
        detail = next(d["detail"] for d in stages
                      if d["stage"] == "retrieve" and d["status"] == "done")
        assert re.match(r"命中 \d+ 个片段 · .+\.md", detail), detail
        assert int(re.search(r"命中 (\d+) 个片段", detail).group(1)) > 0


# ---------- 6. v1.19.4 web_sources 与改写提示词 ----------

class _FakeWebTool:
    name = "web_search"

    def invoke(self, kwargs):
        return (
            "1. 瑞士轮第三日赛果（https://news.example/a）\n   战报正文\n"
            "2. 赛程公布（https://news.example/b）\n   赛程壳页"
        )


class _FakeChunk:
    def __init__(self, content):
        self.content = content


class _FakeChatModel:
    def invoke(self, messages, **kwargs):
        return AIMessage(content="根据检索结果作答。")

    def stream(self, messages, **kwargs):
        yield _FakeChunk("根据检索结果作答。")


class TestWebSourcesStructure:
    def test_web_state_and_audit_citations_keep_url(self, offline_cfg, monkeypatch):
        import dataclasses
        import config as config_mod
        import agent.graph as graph_mod
        from db import get_history, init_db

        cfg2 = dataclasses.replace(
            offline_cfg, offline=False, tools_enabled=False,
            deepseek_api_key="p1-dummy", siliconflow_api_key="p1-dummy",
        )
        init_db(cfg2.db_path_abs)
        real_embedder = config_mod.get_embedder(offline_cfg)
        monkeypatch.setattr(config_mod, "get_embedder", lambda cfg: real_embedder)
        monkeypatch.setattr(graph_mod, "web_search", _FakeWebTool())

        graph = graph_mod.build_graph(
            cfg2, user={"id": 1, "username": "p1_admin", "role": "admin"},
            chat_model=_FakeChatModel(),
            agent={"agent_type": "web", "name": "P1 Web", "tools": [], "skills": []},
        )
        state = graph.invoke(
            {"question": "公司差旅报销标准是什么？"},
            {"configurable": {"thread_id": "p1-web"}},
        )
        assert state["route"] == "web"
        assert state["web_sources"] == [
            {"source": "https://news.example/a", "section": "瑞士轮第三日赛果"},
            {"source": "https://news.example/b", "section": "赛程公布"},
        ]
        history = get_history(cfg2.db_path_abs, "p1-web")
        assert history
        # v1.20.3（V-03）：联网引用升级为结构化明细（kind 区分来源类型，
        # no 与正文 [n] / 检索结果序号一致），不再直接落 web_sources 原结构
        cites = history[0]["citations"]
        assert cites == [
            {"no": 1, "source": "https://news.example/a", "section": "瑞士轮第三日赛果",
             "kind": "web", "chunk_index": None, "attachment": False, "score": None},
            {"no": 2, "source": "https://news.example/b", "section": "赛程公布",
             "kind": "web", "chunk_index": None, "attachment": False, "score": None},
        ]


class TestRewritePromptTopicSwitch:
    def test_prompt_contains_topic_switch_instruction(self):
        from qa.rewrite import _REWRITE_SYSTEM
        assert "话题切换判定" in _REWRITE_SYSTEM
        assert "完全忽略历史" in _REWRITE_SYSTEM
        assert "原样返回当前问题" in _REWRITE_SYSTEM
        assert "历史主题绝不允许渗入" in _REWRITE_SYSTEM
        assert "体育赛事的分组策略" in _REWRITE_SYSTEM
