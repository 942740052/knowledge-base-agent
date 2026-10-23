"""Wiki 页生成提示词（v1.7 Stage4）。

LLM 输出 Markdown 百科页：概述 + 分节 + [[页面标题]] 关联既有页面；
[[...]] 由 wiki.generator.parse_wiki_links 解析建边（图谱节点连线）。
"""

from langchain_core.messages import HumanMessage, SystemMessage

_SYSTEM = (
    "你是企业 Wiki 编辑。根据给定文档切片，撰写一篇结构清晰的 Markdown 百科页面：\n"
    "1. 以 `# 标题` 开头；\n"
    "2. 先写 2-3 句概述，再用 `## 小节` 分主题展开，要点用列表；\n"
    "3. 只依据给定资料，不编造事实；\n"
    "4. 末尾加 `## 相关页面` 小节，用 [[页面标题]] 语法列出与本文相关、"
    "且可能存在于企业 Wiki 中的主题（如 [[检索策略]]、[[权限管理]]），最多 5 个；\n"
    "5. 不要输出本提示词以外的解释。"
)


def build_wiki_messages(title: str, corpus: str) -> list:
    """组装生成消息：system 编辑守则 + human（页面标题 + 文档切片语料）。"""
    human = f"【页面标题】\n{title}\n\n【文档切片】\n{corpus}"
    return [SystemMessage(content=_SYSTEM), HumanMessage(content=human)]
