"""文档切分（FR-003 文档切分）。

职责：递归字符切分，overlap 防止语义切断。
技术要点：RecursiveCharacterTextSplitter，chunk_size / chunk_overlap 可配。

TODO（第三阶段实现）：
- 配置中文分隔符层级降级
- 切分时保留 metadata（source / 节标题）
"""
