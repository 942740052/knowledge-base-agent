"""引用与出处（FR-019 引用编号 / FR-020 出处展示 / FR-021 溯源审计）。

职责：
- 引用编号：答案标注 [1][2][3]，编号与检索片段一一对应
- 出处展示：来源文件名 + 节标题，随答案返回、可核对（TC-012）
- 溯源审计：引用明细 JSON 落库（FR-021 落库部分第四阶段 db 模块实现，
  本模块负责产出明细结构 [{"no","source","section"}]）
"""

from langchain_core.documents import Document


def number_docs(docs: list[Document]) -> list[tuple[int, Document]]:
    """给检索片段编号（FR-019）：[(1, doc1), (2, doc2), ...]。

    编号从 1 开始，与提示词 format_docs 的 [1][2][3] 严格对应，
    是答案引用编号 → 原文的唯一映射依据。
    """
    return [(i + 1, doc) for i, doc in enumerate(docs)]


def extract_source(doc: Document) -> str:
    """提取出处（FR-020）：「文件名#节标题」格式，缺失字段自动降级。

    例：AI产品知识库.md#大模型幻觉 —— 文件名取 basename 更可读，
    完整路径保留在 metadata.source 供删除 / 审计使用。
    """
    source = doc.metadata.get("source", "未知来源")
    try:
        from pathlib import Path
        source = Path(source).name
    except Exception:  # noqa: BLE001 —— source 非路径形态时原样展示
        pass
    section = doc.metadata.get("section", "")
    return f"{source}#{section}" if section else source


def citation_details(
    numbered: list[tuple[int, Document]],
    scored: list[tuple[Document, float]] | None = None,
) -> list[dict]:
    """引用明细（FR-021 溯源审计）：编号 + 来源 + 节标题 结构化输出。

    与 qa_record.citations 字段（数据库设计说明书 §3.2，JSON 数组）对齐。
    v1.7 增加 chunk_index：引用 popover 按此定位切片原文；旧索引文档
    （v1.7 前入库）缺失时为 None，前端降级为不可预览。
    v1.9.8 增加 attachment：附件伪文档（section == 用户附件）标记为
    True，前端引用卡据此渲染「用户附件」徽标，来源可辨。
    """
    from qa.prompt import ATTACHMENT_SECTION
    # v1.18.3 相似度徽章：scored（context 原始 (doc, score)）非空时按
    # page_content 映射分数（同内容多片保最优）；旧调用不传则缺省 None
    score_map: dict[str, float] = {}
    if scored:
        for doc, sc in scored:
            key = doc.page_content
            if key not in score_map or sc > score_map[key]:
                score_map[key] = sc
    return [
        {
            "no": no,
            "source": doc.metadata.get("source", ""),
            "section": doc.metadata.get("section", ""),
            "chunk_index": doc.metadata.get("chunk_index"),
            "attachment": doc.metadata.get("section") == ATTACHMENT_SECTION,
            "score": score_map.get(doc.page_content),
        }
        for no, doc in numbered
    ]
