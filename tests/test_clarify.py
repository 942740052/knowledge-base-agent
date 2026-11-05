"""FR-013 追问澄清判定单测（v1.21.0，内存级构造样本）。

样本均为内存构造（非真实业务数据），覆盖「不该问的时候不问」的反例，
以及多值冲突 / 缺参数白名单的正例与附注开关。
"""

from langchain_core.documents import Document

from guard.clarify import (append_clarify_note, build_clarify_note,
                           build_clarify_question, detect_clarify,
                           detect_missing_param,
                           detect_multi_value_conflict,
                           is_instruction_question, parse_slot_whitelist)

THRESHOLD = 0.5


def _doc(text: str, source: str) -> Document:
    return Document(page_content=text, metadata={"source": source})


# 离线哈希向量器按字符 2-gram 计算；重复关键词保证检索分数稳定高于
# 离线拒答阈值（0.10），只用于图路由降级路径测试，不代表真实语料分布。
BEIJING = _doc(
    "【构造样本·非真实业务数据】北京差旅住宿标准。住宿标准 住宿标准 "
    "住宿标准：每晚 650 元，凭发票报销。",
    "北京住宿标准-构造样本.md",
)
SHANGHAI = _doc(
    "【构造样本·非真实业务数据】上海差旅住宿标准。住宿标准 住宿标准 "
    "住宿标准：每晚 900 元，凭发票报销。",
    "上海住宿标准-构造样本.md",
)
SAME_VALUE = _doc(
    "【构造样本·非真实业务数据】北京差旅住宿标准。住宿标准 住宿标准 "
    "住宿标准：每晚 650 元，凭发票报销。",
    "北京住宿标准副本-构造样本.md",
)


def test_conflict_hits_when_question_lacks_city():
    hit = detect_clarify("差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.94)],
                         THRESHOLD)
    assert hit and hit["kind"] == "conflict"
    assert hit["slot"] == "城市"
    assert hit["values"] == ["上海", "北京"]


def test_no_clarify_when_question_already_qualified():
    assert detect_multi_value_conflict(
        "上海差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.94)], THRESHOLD
    ) is None
    assert detect_clarify(
        "上海差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.94)], THRESHOLD
    ) is None


def test_no_clarify_when_single_value():
    assert detect_clarify("差旅住宿标准是多少？", [(BEIJING, 0.96), (SAME_VALUE, 0.94)],
                          THRESHOLD) is None


def test_no_clarify_when_scores_not_same_tier():
    # 次高分 0.40 < 最高分 0.96 × 0.9 → 视为单一高置信片段，不问
    assert detect_clarify("差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.40)],
                          THRESHOLD) is None


def test_no_clarify_without_whitelist_or_qualifier_cue():
    docs = [
        _doc("2024 年产品发布说明。", "a.md"),
        _doc("2025 年产品发布说明。", "b.md"),
    ]
    assert detect_multi_value_conflict("产品发布说明有哪些？", docs, THRESHOLD) is None


def test_no_clarify_for_instruction_question():
    assert is_instruction_question("把住宿标准整理成表格")
    assert detect_clarify("差旅住宿标准整理成表格", [(BEIJING, 0.96), (SHANGHAI, 0.94)],
                          THRESHOLD) is None


def test_missing_param_hits_when_no_concrete_value():
    docs = [
        _doc("差旅住宿标准按公司制度执行，具体以审批为准。", "制度一.md"),
        _doc("差旅住宿标准参照年度差旅管理办法执行。", "制度二.md"),
    ]
    hit = detect_missing_param(
        "差旅住宿标准是什么？", [(docs[0], 0.96), (docs[1], 0.94)], THRESHOLD
    )
    assert hit and hit["kind"] == "missing_param"
    assert hit["matched_slot"] == "标准"


def test_no_missing_param_when_concrete_value_exists():
    assert detect_missing_param(
        "差旅住宿标准是什么？", [(BEIJING, 0.96), (SAME_VALUE, 0.94)], THRESHOLD
    ) is None


def test_clarify_question_is_single_question_without_answer():
    hit = detect_clarify("差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.94)],
                         THRESHOLD)
    question = build_clarify_question(hit)
    assert question.count("？") == 1
    assert "650" not in question and "900" not in question
    assert "北京" in question and "上海" in question


def test_note_only_when_triggered():
    assert build_clarify_note(None) == ""
    assert append_clarify_note("正常答案", None) == "正常答案"
    hit = detect_clarify("差旅住宿标准是多少？", [(BEIJING, 0.96), (SHANGHAI, 0.94)],
                         THRESHOLD)
    noted = append_clarify_note("正常答案", hit)
    assert noted.startswith("正常答案")
    assert "注：" in noted


def test_degraded_note_is_generic():
    note = build_clarify_note({"kind": "degraded"})
    assert "追问判定暂不可用" in note


def test_parse_slot_whitelist():
    assert parse_slot_whitelist("标准, 额度,,上限") == ("标准", "额度", "上限")


def _offline_graph(tmp_path, enabled: bool = True):
    from agent.graph import build_graph
    from config import Config
    from document.indexer import build_index
    from utils.offline import HashEmbeddings

    cfg = Config(
        offline=True,
        persist_dir=str(tmp_path),
        db_path=str(tmp_path / "app.db"),
        collection_name="clarify_test",
        retrieval_mode="vector",
        clarify_enabled=enabled,
    )
    # 与生产建库一致：cosine 空间（build_index 会写入 collection_metadata）
    build_index(
        [BEIJING, SHANGHAI], HashEmbeddings(dim=1024),
        "clarify_test", str(tmp_path),
    )
    # init_db 会种入「默认知识库」行（kb_collection）；测试改指向本次临时库，
    # 避免读到空的默认 collection。
    from db import get_conn, init_db
    init_db(cfg.db_path_abs)
    conn = get_conn(cfg.db_path_abs)
    try:
        with conn:
            conn.execute(
                "UPDATE knowledge_base SET collection_name = 'clarify_test'"
            )
    finally:
        conn.close()
    return build_graph(cfg)


def _ask(graph, question: str, thread: str) -> dict:
    return graph.invoke(
        {"question": question}, {"configurable": {"thread_id": thread}}
    )


def test_offline_degrades_to_note_only_when_triggered(tmp_path):
    graph = _offline_graph(tmp_path)

    hit = _ask(graph, "差旅住宿标准是多少？", "clarify-note-hit")
    assert hit["route"] != "clarify"  # 离线不阻断
    assert "注：" in hit["answer"]

    qualified = _ask(graph, "上海差旅住宿标准是多少？", "clarify-note-qualified")
    assert "注：" not in qualified["answer"]

    instruction = _ask(graph, "把住宿标准整理成表格", "clarify-note-instruction")
    assert "注：" not in instruction["answer"]


def test_switch_off_restores_previous_behavior(tmp_path):
    graph = _offline_graph(tmp_path, enabled=False)
    out = _ask(graph, "差旅住宿标准是多少？", "clarify-disabled")
    assert out["route"] != "clarify"
    assert "注：" not in out["answer"]


def _blocking_graph(tmp_path, monkeypatch):
    """非离线 + blocking 模式（假向量器/假模型），用于判定器异常降级。"""
    import config as config_mod
    from agent.graph import build_graph
    from config import Config
    from document.indexer import build_index
    from utils.offline import HashEmbeddings, OfflineChatModel

    monkeypatch.setattr(
        config_mod, "get_embedder", lambda cfg: HashEmbeddings(dim=1024))
    cfg = Config(
        offline=False,
        persist_dir=str(tmp_path),
        db_path=str(tmp_path / "app.db"),
        collection_name="clarify_test",
        retrieval_mode="vector",
        clarify_mode="blocking",
    )
    build_index([BEIJING, SHANGHAI], HashEmbeddings(dim=1024),
                "clarify_test", str(tmp_path))
    from db import get_conn, init_db
    init_db(cfg.db_path_abs)
    conn = get_conn(cfg.db_path_abs)
    try:
        with conn:
            conn.execute("UPDATE knowledge_base SET collection_name = 'clarify_test'")
    finally:
        conn.close()
    return build_graph(cfg, chat_model=OfflineChatModel())


def test_blocking_mode_degrades_to_note_on_detector_error(tmp_path, monkeypatch):
    """判定器异常：blocking 模式也不得阻断作答，只追加附注。"""
    import agent.graph as graph_mod

    def _boom(*args, **kwargs):
        raise RuntimeError("判定器离线")

    monkeypatch.setattr(graph_mod, "detect_clarify", _boom)
    graph = _blocking_graph(tmp_path, monkeypatch)
    out = _ask(graph, "差旅住宿标准是多少？", "clarify-degraded-blocking")
    assert out["route"] != "clarify"
    assert out["answer"]
    assert "注：" in out["answer"]
    assert "追问判定暂不可用" in out["answer"]
