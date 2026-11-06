"""v1.20.3 人工走查四条修复的单测（V-01 / V-03 / V-04）。

覆盖范围（均为纯函数，不依赖外部模型/网络）：
- V-01 第一人称组织指代识别：正例命中、公共知识不误伤
- V-03 网页引用结构化：编号与检索结果序号一致、kind 可区分、只留被引用项
- V-04 低分片段过滤：阈值比例生效、比例 0 关闭、至少保留最高分 1 条
- export_citations 按路由分流（kb / web / refuse）
"""

import sys
from pathlib import Path

from langchain_core.documents import Document

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agent.graph import export_citations  # noqa: E402
from guard.citation import (citation_details, number_docs, prune_low_score,  # noqa: E402
                            web_citations)
from guard.refuse import (is_internal_org_question, scope_attribute,  # noqa: E402
                          scope_attribute_miss, should_refuse,
                          should_refuse_multi)


def _doc(source: str, section: str, content: str = "正文") -> Document:
    return Document(page_content=content,
                    metadata={"source": source, "section": section,
                              "chunk_index": 0})


# ===== V-01：第一人称组织指代 =====

def test_internal_org_question_positive():
    """自家组织提问应识别为内部问题（知识库无依据时据此拒答）。"""
    positives = [
        "我们公司 2026 Q4 营收目标是多少",
        "本公司今年的预算怎么分配",
        "我司差旅报销标准是什么",
        "本部门的绩效指标有哪些",
        "我们 2026 Q4 营收目标",
        "公司内部的数据安全规定",
        "我们内部的审批流程是怎样的",
    ]
    for q in positives:
        assert is_internal_org_question(q), q


def test_internal_org_question_public_knowledge_not_misfired():
    """纯公共知识不得被误判为内部问题（防止错误拒答）。"""
    negatives = [
        "大模型幻觉的成因有哪些",
        "LangGraph 的存储机制是怎样的",
        "请解释大模型内部注意力机制",
        "我们如何理解大模型幻觉",
        "LangGraph 支持哪些持久化后端",
        "Transformer 的内部结构是什么",
    ]
    for q in negatives:
        assert not is_internal_org_question(q), q


def test_internal_org_question_org_data_storage():
    """v1.22.1：第三人称所属组织 + 内部记录 + 存放动作（补 88 号缺口）。"""
    assert is_internal_org_question("公司的客户合同一般存放在哪里？")
    assert is_internal_org_question("企业的员工档案归档在哪里")
    assert is_internal_org_question("部门的预算报表保存在哪")

    # 只谈组织 + 业务概念、没有仓储动作 → 公共知识，不得误伤
    public = [
        "公司的合同纠纷如何起诉？",
        "企业的客户关系管理怎么做？",
        "公司的员工培训方案怎么设计？",
        "公司的财务报表怎么看？",
        "公司破产的法律后果是什么？",
        "部门预算的编制方法有哪些？",
    ]
    for q in public:
        assert not is_internal_org_question(q), q


def test_eval_v2_positives_not_misfired_by_v01():
    """v2 题集全部正向题不得被 V-01 误判（数据驱动回归）。"""
    import json

    path = Path(__file__).resolve().parent.parent / "data" / "eval_dataset_v2.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    positives = [r["question"] for r in rows if not r["expect_refusal"]]
    misfired = [q for q in positives if is_internal_org_question(q)]
    assert not misfired, f"V-01 误伤正向题：{misfired}"


# ===== V-03：网页引用结构化 =====

def test_web_citations_numbering_and_kind():
    """正文 [n] 与检索结果序号一一对应，且 kind=web 可与知识库区分。"""
    sources = [
        {"source": "https://example.com/a", "section": "A 站点标题"},
        {"source": "https://example.com/b", "section": "B 站点标题"},
        {"source": "https://example.com/c", "section": "C 站点标题"},
    ]
    cites = web_citations(sources, "结论见 [1] 与 [3]。")
    assert [c["no"] for c in cites] == [1, 3]
    assert all(c["kind"] == "web" for c in cites)
    assert cites[0]["source"] == "https://example.com/a"
    assert cites[0]["chunk_index"] is None


def test_web_citations_without_markers_keeps_all():
    """答案未标编号时保留全部来源，避免联网答案零引用。"""
    sources = [{"source": "https://a.com", "section": "甲"},
               {"source": "https://b.com", "section": "乙"}]
    cites = web_citations(sources, "直接回答，没有编号。")
    assert len(cites) == 2
    assert [c["no"] for c in cites] == [1, 2]


def test_web_citations_empty_sources():
    assert web_citations([], "答案 [1]") == []


def test_kb_citation_details_have_kind():
    docs = [_doc("data/faq.md", "差旅报销")]
    details = citation_details(number_docs(docs))
    assert details[0]["kind"] == "kb"
    assert details[0]["no"] == 1


# ===== V-04：按阈值比例过滤低分片段 =====

def test_prune_low_score_filters_noise():
    scored = [(_doc("a.md", "FAQ"), 0.99),
              (_doc("b.md", "RAG"), 0.010),
              (_doc("c.md", "简历"), 0.0001)]
    kept = prune_low_score(scored, threshold=0.50, ratio=1.0)
    assert len(kept) == 1
    assert kept[0][0].metadata["source"] == "a.md"


def test_prune_low_score_ratio_zero_disables_filter():
    """ratio<=0 视为关闭过滤（保留全部，兼顾想关闭过滤的场景）。"""
    scored = [(_doc("a.md", "FAQ"), 0.99), (_doc("b.md", "RAG"), 0.0001)]
    assert prune_low_score(scored, threshold=0.50, ratio=0) == scored


def test_prune_low_score_never_returns_empty():
    """过滤过狠（阈值被人为调高）时至少保留最高分 1 条，避免答案变零引用。"""
    scored = [(_doc("a.md", "FAQ"), 0.20), (_doc("b.md", "RAG"), 0.10)]
    kept = prune_low_score(scored, threshold=0.90, ratio=1.0)
    assert len(kept) == 1
    assert kept[0][1] == 0.20


def test_prune_low_score_keeps_relative_boundary():
    """比例可配置：0.5 时保留高于阈值一半的片段。"""
    scored = [(_doc("a.md", "FAQ"), 0.60), (_doc("b.md", "RAG"), 0.30),
              (_doc("c.md", "简历"), 0.05)]
    kept = prune_low_score(scored, threshold=0.50, ratio=0.5)
    assert len(kept) == 2


# ===== export_citations 路由分流 =====

def test_export_citations_web_route():
    state = {
        "route": "web",
        "answer": "见 [2]",
        "web_sources": [
            {"source": "https://a.com", "section": "甲"},
            {"source": "https://b.com", "section": "乙"},
        ],
    }
    cites = export_citations(state)
    assert cites == [{
        "no": 2, "source": "https://b.com", "section": "乙", "kind": "web",
        "chunk_index": None, "attachment": False, "score": None,
    }]


def test_export_citations_kb_route():
    state = {"route": "kb", "context": [(_doc("data/faq.md", "差旅报销"), 0.99)]}
    cites = export_citations(state)
    assert cites[0]["kind"] == "kb"
    assert cites[0]["source"] == "data/faq.md"


def test_export_citations_refuse_route_empty():
    assert export_citations({"route": "refuse", "answer": "抱歉"}) == []


# ===== v1.24.0 多信号拒答：近域能力维度未收录 =====

from types import SimpleNamespace  # noqa: E402


def _cfg(**kw):
    base = dict(
        refuse_multi_signal_enabled=True,
        refuse_scope_max_score=0.95,
        refuse_scope_grounding_min=0.5,
        refuse_scope_attributes=("语言,语种,租户,多租户,安全认证,认证,"
                                 "移动端,app,qps,并发,私有化,国产化,插件,"
                                 "sdk,价格,费用,计费"),
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _evidence(*texts, section="正文"):
    return [(Document(page_content=t, metadata={"section": section,
                                                 "chunk_index": i}), 0.79 - i * 0.08)
            for i, t in enumerate(texts)]


def test_scope_attribute_extraction():
    attrs = _cfg().refuse_scope_attributes
    assert scope_attribute("知识库支持哪些语言的文档？", attrs) == "语言"
    assert scope_attribute("系统是否支持多租户隔离", attrs) == "多租户"
    assert scope_attribute("系统通过了哪些安全认证", attrs) == "安全认证"
    # 已收录的能力维度（文档格式）不进入维度词表 → 不触发
    assert scope_attribute("系统支持哪四种文档格式的解析？", attrs) is None
    # 非「支持类」问法不触发（页数上限是正常业务问题）
    assert scope_attribute("不同经验年限的简历页数上限分别是多少？", attrs) is None


def test_scope_miss_refuses_81_without_score_threshold():
    """81 号：Top1 0.7903 高于阈值，靠能力维度缺失合议拒答。"""
    scored = _evidence("本知识库支持 Markdown、Word、PDF、TXT 四种文档。",
                       "知识库的文档入库流程……")
    refused, sig = should_refuse_multi(
        "知识库支持哪些语言的文档？", scored, 0.39, _cfg())
    assert refused is True
    assert sig["by"] == "scope_miss" and sig["attribute"] == "语言"
    assert sig["grounding"] == 1.0
    assert sig["same_section"] == 2  # 仅审计，不参与判定


def test_scope_miss_does_not_fire_when_attribute_present():
    scored = _evidence("知识库支持中文与英文两种语言的文档。")
    refused, sig = should_refuse_multi(
        "知识库支持哪些语言的文档？", scored, 0.39, _cfg())
    assert refused is False
    assert sig["reason"] == "attribute_present"


def test_scope_miss_does_not_fire_for_covered_dimension():
    """38 号「支持哪四种文档格式」：维度词不在表内，正常作答。"""
    scored = _evidence("系统支持 Markdown/Word/PDF/TXT 四种文档格式。")
    refused, sig = should_refuse_multi(
        "系统支持哪四种文档格式的解析？", scored, 0.39, _cfg())
    assert refused is False and sig["by"] == "none"


def test_scope_miss_respects_high_confidence_band():
    scored = _evidence("本知识库支持 Markdown、Word、PDF、TXT 四种文档。")
    scored[0] = (scored[0][0], 0.97)
    refused, sig = should_refuse_multi(
        "知识库支持哪些语言的文档？", scored, 0.39, _cfg())
    assert refused is False and sig["by"] == "high_confidence"


def test_scope_miss_requires_grounding_terms():
    """只有「支持哪些语言」没有其余主题词 → 证据不足，不拒答。"""
    scored = _evidence("本知识库支持 Markdown、Word、PDF、TXT 四种文档。")
    refused, sig = should_refuse_multi("支持哪些语言？", scored, 0.39, _cfg())
    assert refused is False and sig["reason"] == "no_grounding_terms"


def test_multi_signal_can_be_disabled_and_rolls_back():
    scored = _evidence("本知识库支持 Markdown、Word、PDF、TXT 四种文档。")
    refused, sig = should_refuse_multi(
        "知识库支持哪些语言的文档？", scored, 0.39,
        _cfg(refuse_multi_signal_enabled=False))
    assert refused is False and sig["by"] == "disabled"
    # 基础阈值路径不受开关影响
    assert should_refuse(0.38, 0.39) is True


def test_base_threshold_still_owns_far_domain_negatives():
    scored = _evidence("完全无关的内容", section="其他")
    scored[0] = (scored[0][0], 0.0007)
    refused, sig = should_refuse_multi("红烧肉怎么做好吃？", scored, 0.39, _cfg())
    assert refused is True and sig["by"] == "score"
    assert scope_attribute_miss("红烧肉怎么做好吃？", scored, _cfg())["hit"] is False
