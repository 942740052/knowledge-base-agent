"""文档加载解析（FR-001 文档上传 / FR-002 文档加载解析）。

职责：按格式解析文档正文，支持 PDF / MD / TXT / Word。
技术要点：TextLoader(md/txt) / PyPDFLoader(pdf) / Docx2txtLoader(docx)。

TODO（第三阶段实现）：
- 根据文件后缀选择对应 Loader
- 返回 LangChain Document 对象（含 metadata.source）
"""
