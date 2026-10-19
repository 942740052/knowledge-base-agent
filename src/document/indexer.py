"""向量化与入库（FR-004~008）。

职责：
- 向量化（FR-004）：bge-m3 生成 1024 维向量
- 入库（FR-005）：Chroma 写入 + 幂等保护
- 增量更新（FR-006）/ 删除（FR-007）/ 列表查询（FR-008）

技术要点：OpenAIEmbeddings(bge-m3) + Chroma.from_documents。

TODO（第三阶段实现）：
- 入库前 count 检查（幂等保护）
- 按 metadata.source 删除 / 查询
"""
