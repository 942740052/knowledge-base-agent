"""结构化切分与父子块单测（FR-043/044，TC-043~049）。

不依赖外部 API；只验证切分规则、元数据与父块扩展。
"""

from langchain_core.documents import Document

from document.indexer import _with_chunk_index
from document.loader import load_directory
from document.structured_splitter import (
    PREAMBLE_SECTION,
    expand_to_parent,
    split_documents_structured,
    structured_params,
)


def _split(text: str, *, target=150, max_chars=200, table_as_text=True):
    return split_documents_structured(
        [Document(page_content=text, metadata={"source": "demo.md"})],
        target_chars=target,
        max_chars=max_chars,
        overlap_chars=0,
        min_child_chars=100,
        table_as_text=table_as_text,
    )


def test_heading_is_hard_boundary_and_parent_is_section_only():
    text = (
        "# 规范\n\n总述一段。\n\n"
        "## 一、背景\n\n背景内容。\n\n"
        "## 二、格式\n\n格式内容。\n"
    )
    chunks = _split(text)
    sections = [c.metadata["section"] for c in chunks]
    assert sections == ["规范", "一、背景", "二、格式"]
    for chunk in chunks:
        assert chunk.metadata["parent_content"] == chunk.page_content.split("\n", 1)[-1]
        assert chunk.metadata["section_path"].endswith(chunk.metadata["section"])


def test_preamble_before_first_heading():
    chunks = _split("开头总述。\n\n## 小节\n\n内容。\n")
    assert chunks[0].metadata["section"] == PREAMBLE_SECTION
    assert not chunks[0].page_content.startswith("【")


def test_table_is_one_chunk_and_converted_to_structured_text():
    rows = "\n".join(f"| 字段{i} | 值{i} 的详细说明文字，用于拉长表格 |" for i in range(12))
    text = f"## 格式规范\n\n| 要素 | 规范 |\n|---|---|\n| 文件命名 | 姓名_岗位_年份.pdf |\n{rows}\n"
    chunks = _split(text, max_chars=200)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.metadata["block_type"] == "table"
    assert "- 文件命名：姓名_岗位_年份.pdf" in chunk.page_content
    assert chunk.page_content.count("\n") > 10  # 逐行展开，不是竖线碎片
    assert chunk.metadata["raw_content"].startswith("| 要素 | 规范 |")
    # 原始行号可回源核对
    assert chunk.metadata["line_start"] == 3
    assert chunk.metadata["line_end"] == 17


def test_table_kept_whole_even_if_long():
    rows = "\n".join(f"| 字段{i} | {'x' * 40} |" for i in range(20))
    text = f"## 表\n\n| 列 | 值 |\n|---|---|\n{rows}\n"
    chunks = _split(text, max_chars=200)
    assert len(chunks) == 1
    assert chunks[0].metadata["block_type"] == "table"


def test_list_and_code_are_kept_whole():
    code = "```python\n" + "\n".join(f"print('line {i}')" for i in range(60)) + "\n```"
    items = "\n".join(f"- 第 {i} 条说明文字，用于拉长列表" for i in range(20))
    text = f"## 代码\n\n{code}\n\n## 列表\n\n{items}\n"
    chunks = _split(text, max_chars=200)
    assert [c.metadata["block_type"] for c in chunks] == ["code", "list"]
    assert chunks[0].page_content.count("print(") == 60
    assert chunks[1].page_content.count("- 第 ") == 20


def test_long_paragraph_split_at_sentence_boundaries():
    text = (
        "## 拒答机制\n\n"
        "系统为什么需要拒答机制？拒答阈值是多少？"
        "拒答机制指当检索结果的最高相似度低于阈值时，系统拒绝回答并明确告知用户无相关内容，"
        "而非强行生成可能错误的答案——宁可少答、不可错答，这是幻觉治理的第一道闸门。"
        "本系统默认拒答阈值为 0.39，调优以命中率与拒答正确率双向达标为准。"
        "阈值过低会放无关问题进来，过高会误杀正常问题，需在评测集上网格调优平衡。"
        "此外，拒答与澄清是两套不同机制，不能互相替代，需在路由层分别判定。"
    )
    chunks = _split(text, target=150, max_chars=200)
    assert len(chunks) >= 2
    assert any("宁可少答、不可错答" in c.page_content for c in chunks)
    for chunk in chunks:
        body = chunk.page_content.split("\n", 1)[1]
        assert len(body) <= 200
        assert body[-1] in "。！？；"


def test_parent_child_metadata_and_line_range():
    para1 = "第一段" + "说明文字" * 30 + "。"
    para2 = "第二段" + "补充文字" * 30 + "。"
    text = f"# 文档\n\n## 节\n\n{para1}\n\n{para2}\n"
    chunks = _split(text)
    assert [c.metadata["chunk_index"] for c in chunks] == [0, 1]
    parent = chunks[0].metadata["parent_content"]
    assert "第一段" in parent and "第二段" in parent
    assert chunks[0].metadata["parent_id"] == chunks[1].metadata["parent_id"]
    assert chunks[0].metadata["line_start"] == 5
    assert chunks[1].metadata["line_end"] == 7


def test_expand_to_parent_replaces_content_but_keeps_metadata():
    text = "## 节\n\n" + "第一段" + "说明文字" * 30 + "。\n\n" + "第二段" + "补充文字" * 30 + "。\n"
    chunks = _split(text)
    expanded = expand_to_parent(chunks[0], True)
    assert "第一段" in expanded.page_content and "第二段" in expanded.page_content
    assert expanded.metadata["chunk_index"] == chunks[0].metadata["chunk_index"]
    assert expand_to_parent(chunks[0], False) is chunks[0]


def test_multiple_documents_same_source_continue_chunk_index():
    docs = [
        Document(page_content="## A\n\n内容 A。", metadata={"source": "same.pdf", "page": 1}),
        Document(page_content="## B\n\n内容 B。", metadata={"source": "same.pdf", "page": 2}),
    ]
    chunks = split_documents_structured(
        docs, target_chars=150, max_chars=200, overlap_chars=0,
        min_child_chars=100, table_as_text=True,
    )
    assert [c.metadata["chunk_index"] for c in chunks] == [0, 1]
    assert [c.metadata["parent_index"] for c in chunks] == [0, 1]
    assert chunks[0].metadata["page"] == 1


def test_indexer_preserves_structured_chunk_index():
    chunks = _split("## 节\n\n甲。\n\n乙。\n")
    _, ids = _with_chunk_index(chunks)
    assert ids == [f"demo.md::{c.metadata['chunk_index']}" for c in chunks]


def test_kbignore_excludes_fixtures_and_other_kb_sources(tmp_path):
    (tmp_path / "业务.md").write_text("业务正文。", encoding="utf-8")
    (tmp_path / "_seed.md").write_text("测试夹具。", encoding="utf-8")
    (tmp_path / "faq.md").write_text("FAQ。", encoding="utf-8")
    (tmp_path / ".kbignore").write_text(
        "# 注释\n_seed*.md\nfaq.md\n", encoding="utf-8"
    )
    docs = load_directory(str(tmp_path))
    assert [d.metadata["source"].split("\\")[-1] for d in docs] == ["业务.md"]


def test_kbignore_absent_keeps_all_supported_files(tmp_path):
    (tmp_path / "a.md").write_text("A。", encoding="utf-8")
    (tmp_path / "b.txt").write_text("B。", encoding="utf-8")
    assert len(load_directory(str(tmp_path))) == 2


def test_config_snapshot_reports_structured_mode():
    class Cfg:
        structured_split_enabled = True
        split_child_target_chars = 150
        split_child_max_chars = 200
        split_child_overlap_chars = 0
        split_min_child_chars = 100
        split_table_as_text = True
        parent_expansion_enabled = True

    assert structured_params(Cfg())["mode"] == "structured"
    assert structured_params(Cfg())["max_chars"] == 200
