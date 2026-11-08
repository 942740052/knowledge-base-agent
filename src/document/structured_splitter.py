"""结构化切分与父子块（FR-043 / FR-044）。

与 `splitter.py` 的固定字数递归切分互补：
- 标题是硬边界，禁止跨标题合并；
- 表格 / 列表 / 代码块整块保留，不按字数硬断；
- 只有超长段落才按句号/分号语义边界细切；
- 每个 section 生成父块（喂模型），原子块生成子块（检索）。

原始 `data/` 文档不改：父块正文取自原文，表格另存 `raw_content` 供核对。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from langchain_core.documents import Document

_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*$")
_FENCE = re.compile(r"^\s*```")
_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_HR = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
_SENTENCE_END = re.compile(r"(?<=[。！？；])")
_CLAUSE_END = re.compile(r"(?<=[，,])")

PREAMBLE_SECTION = "正文"


@dataclass
class Block:
    kind: str            # heading / paragraph / list / code / table / hr
    text: str
    line_start: int      # 1-based，闭区间
    line_end: int        # 1-based，闭区间
    level: int = 0       # heading 层级


@dataclass
class Section:
    title: str
    path: list[str]
    blocks: list[Block] = field(default_factory=list)


def _parse_blocks(text: str) -> list[Block]:
    """按行扫描 Markdown，产出原子块（标题 / 表格 / 列表 / 代码 / 段落 / 分隔线）。"""
    lines = text.splitlines()
    n = len(lines)
    blocks: list[Block] = []
    i = 0
    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        # 围栏代码块：整块保留，未闭合则延伸到文末
        if _FENCE.match(line):
            start = i
            j = i + 1
            while j < n and not lines[j].strip().startswith("```"):
                j += 1
            end = min(j, n - 1)
            blocks.append(Block("code", "\n".join(lines[start:end + 1]),
                                start + 1, end + 1))
            i = end + 1
            continue

        m = _HEADING.match(line)
        if m:
            blocks.append(Block("heading", m.group(2).strip(), i + 1, i + 1,
                                level=len(m.group(1))))
            i += 1
            continue

        if _HR.match(line):
            blocks.append(Block("hr", "", i + 1, i + 1))
            i += 1
            continue

        # 表格：连续 | 行，且第二行是分隔行；整块保留
        if line.lstrip().startswith("|") and i + 1 < n and _TABLE_SEP.match(lines[i + 1]):
            start = i
            j = i
            while j < n and lines[j].lstrip().startswith("|"):
                j += 1
            blocks.append(Block("table", "\n".join(lines[start:j]), start + 1, j))
            i = j
            continue

        # 列表：连续列表项 + 缩进续行（允许列表项之间空行）
        if _LIST_ITEM.match(line):
            start = i
            j = i
            while j < n:
                cur = lines[j]
                if not cur.strip():
                    k = j + 1
                    while k < n and not lines[k].strip():
                        k += 1
                    if k < n and (_LIST_ITEM.match(lines[k])
                                  or lines[k].startswith(("  ", "\t"))):
                        j = k
                        continue
                    break
                if (_LIST_ITEM.match(cur) or cur.startswith(("  ", "\t"))
                        or cur.strip().startswith("```")):
                    j += 1
                    continue
                break
            blocks.append(Block("list", "\n".join(lines[start:j]).strip(),
                                start + 1, j))
            i = j
            continue

        # 段落：直到空行、标题、表格、列表、代码围栏或分隔线
        start = i
        j = i
        while (j < n and lines[j].strip()
               and not _HEADING.match(lines[j])
               and not _FENCE.match(lines[j])
               and not _HR.match(lines[j])
               and not lines[j].lstrip().startswith("|")
               and not _LIST_ITEM.match(lines[j])):
            j += 1
        if j == start:
            # 孤立「|」开头行（不在表格内，如表行续行）会同时命中上面所有排除
            # 条件，导致 j 不前进、while 外层死循环。此处兜底消费该行，保证
            # 解析必然前进；内容按段落保留，不丢原文、不改切分参数。
            j = start + 1
        blocks.append(Block("paragraph", "\n".join(lines[start:j]).strip(),
                            start + 1, j))
        i = j
    return blocks


def _build_sections(blocks: list[Block]) -> list[Section]:
    """按标题层级构建 section；标题是硬边界，不跨标题合并。"""
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    current: Section | None = None
    for block in blocks:
        if block.kind == "heading":
            while stack and stack[-1][0] >= block.level:
                stack.pop()
            stack.append((block.level, block.text))
            current = Section(block.text, [title for _, title in stack])
            sections.append(current)
            continue
        if block.kind == "hr":
            continue
        if current is None:
            current = Section(PREAMBLE_SECTION, [PREAMBLE_SECTION])
            sections.append(current)
        current.blocks.append(block)
    return sections


def _table_to_text(raw: str) -> str:
    """Markdown 表 → 结构化文本：保留表头与逐行键值，不拆成竖线碎片。"""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")]
            for line in raw.strip().splitlines() if line.strip()]
    if len(rows) < 2:
        return raw
    header = rows[0]
    out = [f"表格：{' | '.join(header)}"]
    two_col = len(header) == 2
    for row in rows[2:]:  # 第 2 行是分隔行
        if two_col and row and row[0]:
            # 两列表：首列是要素名，直接作为键，检索更贴近自然语言提问
            value = row[1] if len(row) > 1 else ""
            if value:
                out.append(f"- {row[0]}：{value}")
            continue
        pairs = [f"{h}：{v}" for h, v in zip(header, row) if v]
        if pairs:
            out.append("- " + "；".join(pairs))
    return "\n".join(out)


def _split_long_text(text: str, target: int, max_chars: int) -> list[str]:
    """超长段落按语义边界细切：句号/问号/叹号/分号 → 逗号 → 硬切（最后手段）。"""
    sentences = [s.strip() for s in _SENTENCE_END.split(text) if s.strip()]
    units: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            units.append(sentence)
            continue
        clauses = [c.strip() for c in _CLAUSE_END.split(sentence) if c.strip()]
        for clause in clauses:
            if len(clause) <= max_chars:
                units.append(clause)
            else:
                units.extend(clause[k:k + max_chars]
                             for k in range(0, len(clause), max_chars))

    pieces: list[str] = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) > target:
            pieces.append(current)
            current = unit
        else:
            current += unit
    if current:
        pieces.append(current)
    return [p.strip() for p in pieces if p.strip()]


def _child_units(section: Section, target: int, min_child: int) -> list[Block]:
    """section 内的原子块 → 子块单元；只合并“过短且相邻”的段落。"""
    units: list[Block] = []
    blocks = section.blocks
    i = 0
    while i < len(blocks):
        block = blocks[i]
        if block.kind == "paragraph":
            merged = [block]
            total = len(block.text)
            i += 1
            while (total < min_child and i < len(blocks)
                   and blocks[i].kind == "paragraph"
                   and total + len(blocks[i].text) <= target):
                merged.append(blocks[i])
                total += len(blocks[i].text)
                i += 1
            units.append(Block("paragraph",
                               "\n\n".join(b.text for b in merged),
                               merged[0].line_start, merged[-1].line_end))
            continue
        units.append(block)
        i += 1
    return units


def split_documents_structured(
    docs: list[Document],
    *,
    target_chars: int,
    max_chars: int,
    overlap_chars: int = 0,
    min_child_chars: int = 100,
    table_as_text: bool = True,
) -> list[Document]:
    """结构化切分：子块用于检索，父块随子块元数据携带（FR-043/044）。

    Returns:
        Document 列表；每块 metadata 含 source/section/section_path/
        chunk_index/parent_id/parent_index/parent_content/block_type/
        line_start/line_end；表格另含 raw_content。
    """
    chunks: list[Document] = []
    chunk_counters: dict[str, int] = {}
    parent_counters: dict[str, int] = {}

    for doc in docs:
        base_meta = dict(doc.metadata)
        source = str(base_meta.get("source", ""))
        chunk_index = chunk_counters.get(source, 0)
        parent_index = parent_counters.get(source, 0)

        for section in _build_sections(_parse_blocks(doc.page_content)):
            if not section.blocks:
                continue
            parent_content = "\n\n".join(b.text for b in section.blocks).strip()
            if not parent_content:
                continue
            parent_id = f"{source}::{parent_index}"
            for unit in _child_units(section, target_chars, min_child_chars):
                raw = unit.text
                if unit.kind == "table" and table_as_text:
                    raw = _table_to_text(unit.text)
                pieces = (
                    _split_long_text(raw, target_chars, max_chars)
                    if unit.kind == "paragraph" and len(raw) > max_chars
                    else [raw]
                )
                if overlap_chars > 0 and len(pieces) > 1:
                    pieces = [pieces[0]] + [
                        pieces[k - 1][-overlap_chars:] + pieces[k]
                        for k in range(1, len(pieces))
                    ]
                for piece in pieces:
                    if not piece.strip():
                        continue
                    meta = dict(base_meta)
                    meta.update({
                        "section": section.title,
                        "section_path": " > ".join(section.path),
                        "chunk_index": chunk_index,
                        "parent_id": parent_id,
                        "parent_index": parent_index,
                        "parent_content": parent_content,
                        "block_type": unit.kind,
                        "line_start": unit.line_start,
                        "line_end": unit.line_end,
                    })
                    if unit.kind == "table":
                        meta["raw_content"] = unit.text
                    content = (piece.strip() if section.title == PREAMBLE_SECTION
                               else f"【{section.title}】\n{piece.strip()}")
                    chunks.append(Document(page_content=content, metadata=meta))
                    chunk_index += 1
            parent_index += 1

        chunk_counters[source] = chunk_index
        parent_counters[source] = parent_index
    return chunks


def structured_split_from_config(docs: list[Document], cfg) -> list[Document]:
    """按 Config 参数执行结构化切分（生产入口统一走这里）。"""
    return split_documents_structured(
        docs,
        target_chars=cfg.split_child_target_chars,
        max_chars=cfg.split_child_max_chars,
        overlap_chars=cfg.split_child_overlap_chars,
        min_child_chars=cfg.split_min_child_chars,
        table_as_text=cfg.split_table_as_text,
    )


def structured_params(cfg) -> dict:
    """切分参数快照（日志 / 预览接口用）。"""
    return {
        "mode": "structured" if cfg.structured_split_enabled else "recursive",
        "target_chars": cfg.split_child_target_chars,
        "max_chars": cfg.split_child_max_chars,
        "overlap_chars": cfg.split_child_overlap_chars,
        "min_child_chars": cfg.split_min_child_chars,
        "table_as_text": cfg.split_table_as_text,
        "parent_expansion": cfg.parent_expansion_enabled,
    }


def expand_to_parent(doc: Document, enabled: bool = True) -> Document:
    """生成侧父块扩展：用 section 全文替换子块正文，metadata 保持不变。"""
    if not enabled:
        return doc
    parent = (doc.metadata or {}).get("parent_content")
    if not parent or len(parent) <= len(doc.page_content):
        return doc
    return Document(page_content=parent, metadata=dict(doc.metadata))
