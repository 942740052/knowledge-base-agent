"""文档切分（FR-003 文档切分）。

职责：递归字符切分，overlap 防止语义切断。
技术要点：RecursiveCharacterTextSplitter，chunk_size / chunk_overlap 可配，
中文分隔符层级降级：段落（\\n\\n）→ 换行（\\n）→ 句号 → 逗号 → 字符。

节标题传播：markdown 的 # 标题行决定每块所属 section（metadata.section），
供 FR-019 引用编号、FR-020 出处定位与 FR-040 评测命中判定使用。
"""

import re

from langchain_core.documents import Document

# markdown 标题行（# / ## / ###）
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)

# 中文分隔符层级：段落 → 换行 → 句号 → 逗号（递归降级，块内已无分隔符时按长度硬切）
_SEPARATORS = ["\n\n", "\n", "。", "！", "？", "；", "，", " ", ""]


def build_splitter(chunk_size: int, chunk_overlap: int):
    """构造递归切分器（详细设计说明书 §2.1 算法）。"""
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=_SEPARATORS,
        keep_separator="end",  # 句号留在块尾，读起来完整
    )


def _split_by_section(text: str) -> list[tuple[str, str]]:
    """按 markdown 标题切段：[(节标题, 段正文), ...]。

    首个标题之前的内容归入「正文」段；标题层级不分级，一律视为
    该节标题（如 "## 大模型幻觉" → section = "大模型幻觉"）。
    """
    matches = list(_HEADING.finditer(text))
    if not matches:
        return [("正文", text)]

    sections: list[tuple[str, str]] = []
    # 标题前的引言
    preamble = text[: matches[0].start()].strip()
    if preamble:
        sections.append(("正文", preamble))
    for i, m in enumerate(matches):
        section = m.group(2).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end() : end]
        if body.strip():
            sections.append((section, body))
    return sections


def split_documents(docs: list[Document], splitter) -> list[Document]:
    """切分并保留 metadata（FR-003 验收：块数合理、无语义截断）。

    对每个源文档：先按节标题分段，再逐段递归切分；
    每块 metadata 携带 source / section / chunk_index（数据库设计说明书 §2），
    chunk_index 为该源文档内的全局块序号。

    上下文块头（contextual chunk header）：每块正文前拼接
    「【节标题】」前缀，为向量提供主题锚点——短问题与节标题的
    字面重合可显著提升目标节的检索区分度（FR-042 调优实测：
    未加前缀时 bge-m3 因节间内容交叉导致 topK 混入无关节）。
    """
    chunks: list[Document] = []
    for doc in docs:
        base_meta = dict(doc.metadata)
        chunk_index = 0
        for section, body in _split_by_section(doc.page_content):
            for piece in splitter.split_text(body):
                if not piece.strip():
                    continue
                meta = dict(base_meta)
                meta["section"] = section
                meta["chunk_index"] = chunk_index
                content = f"【{section}】\n{piece.strip()}" if section != "正文" else piece.strip()
                chunks.append(Document(page_content=content, metadata=meta))
                chunk_index += 1
    return chunks
