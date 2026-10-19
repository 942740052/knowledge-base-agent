"""检索模块（FR-009 语义检索）。

职责：问题向量化 + topK 相似度检索，返回相关文档片段。
技术要点：Chroma similarity_search，topK 可配。

TODO（第三阶段实现）：
- as_retriever(topK) 封装
- similarity_search_with_score 供拒答判定使用
"""
