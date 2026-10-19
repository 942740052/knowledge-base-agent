"""检索模块（FR-009 语义检索）。

职责：问题向量化 + topK 相似度检索，返回相关文档片段。
技术要点：Chroma similarity_search / similarity_search_with_score。

分数语义（详细设计说明书 §2.3 + 数据库设计说明书 §1）：
collection 距离度量配置为 cosine，similarity_search_with_score 返回
「余弦距离」（0~2，越小越相似），调用方经 guard.distance_to_similarity
换算成相似度分数后使用。
"""

from langchain_core.documents import Document


def search(query: str, collection, top_k: int) -> list[Document]:
    """topK 语义检索（FR-009）：返回最相关的 top_k 个片段。"""
    return collection.similarity_search(query, k=top_k)


def search_with_score(query: str, collection, top_k: int) -> list[tuple[Document, float]]:
    """带分数检索：拒答判定（FR-018）与评测（FR-040）的统一入口。

    Returns:
        [(Document, 余弦距离)]，按距离升序（最相似在前）。
    """
    return collection.similarity_search_with_score(query, k=top_k)
