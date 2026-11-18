"""引用与出处（FR-019 引用编号 / FR-020 出处展示 / FR-021 溯源审计）。

职责：
- 引用编号：答案标注 [1][2][3]，编号与检索片段一一对应
- 出处展示：来源文件名 + 节标题，随答案返回、可核对（TC-012）
- 溯源审计：引用明细 JSON 落库（FR-021 落库部分第四阶段 db 模块实现，
  本模块负责产出明细结构 [{"no","source","section","kind"}]）

v1.20.3：
- V-03 网页来源也产出结构化引用（kind="web"），与知识库引用可区分；
- V-04 按拒答阈值过滤低分片段（阈值此前只用于路由、未用于引用明细）。
"""

import re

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
    except Exception:  # noqa: BLE001, S110 —— source 非路径形态时原样展示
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
            # v1.20.3（V-03）：来源类型显式标记，前端据此区分知识库引用与网页来源
            "kind": "kb",
        }
        for no, doc in numbered
    ]


def web_citations(sources: list[dict], answer: str) -> list[dict]:
    """网页来源 → 结构化引用明细（v1.20.3，V-03）。

    与知识库引用共用 no/source/section 字段，额外标记 kind="web"；
    正文引用编号 [n] 与检索结果序号一一对应。答案里出现过编号时只保留
    被引用的来源（减少无关卡片），未标注编号时保留全部来源供核对。
    """
    if not sources:
        return []
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", answer or "")}
    out: list[dict] = []
    for idx, src in enumerate(sources, start=1):
        if cited and idx not in cited:
            continue
        out.append({
            "no": idx,
            "source": src.get("source", ""),
            "section": src.get("section", ""),
            "kind": "web",
            "chunk_index": None,
            "attachment": False,
            "score": None,
        })
    return out


def prune_low_score(
    scored: list[tuple[Document, float]],
    threshold: float,
    ratio: float = 1.0,
) -> list[tuple[Document, float]]:
    """按拒答阈值过滤低分片段（v1.20.3，V-04）。

    阈值此前只参与路由判定（最高分低于阈值即拒答），未用于剔除同批
    低分噪声片段，导致引用卡混入 score≈1e-4 的无关内容。

    Args:
        scored: [(Document, 相似度)]，分数统一「越大越相关」。
        threshold: 当前检索口径的拒答阈值（rerank / cosine）。
        ratio: 过滤下限 = threshold * ratio（可配置）；<=0 表示关闭过滤。
    Returns:
        至少保留最高分 1 条——调用方进入 kb 分支时最高分本就在阈值之上，
        避免「过滤过狠 → 有依据的答案变成零引用」。
    """
    if not scored:
        return scored
    try:
        r = max(0.0, float(ratio))
    except (TypeError, ValueError):
        r = 1.0
    if r <= 0:
        return scored
    floor = float(threshold) * min(r, 1.0)
    kept = [(doc, sc) for doc, sc in scored if sc >= floor]
    return kept or scored[:1]
