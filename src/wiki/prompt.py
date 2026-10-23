"""Wiki 页生成提示词（v1.7 Stage4；v1.7.1 注入既有页面标题修复建边命中率）。

LLM 输出 Markdown 百科页：概述 + 分节 + [[页面标题]] 关联既有页面；
[[...]] 由 wiki.generator.parse_wiki_links 解析建边（图谱节点连线）。
关键：把真实存在的页面标题列表注入 prompt，[[关联]] 只允许从中选择，
否则模型凭空猜标题（如 [[检索策略]]）在建边时匹配不上任何页面 → 图谱 0 边。
"""

from langchain_core.messages import HumanMessage, SystemMessage

_SYSTEM = (
    "你是企业 Wiki 编辑。根据给定文档切片，撰写一篇结构清晰的 Markdown 百科页面：\n"
    "1. 以 `# 标题` 开头；\n"
    "2. 先写 2-3 句概述，再用 `## 小节` 分主题展开，要点用列表；\n"
    "3. 只依据给定资料，不编造事实；\n"
    "4. 末尾加 `## 相关页面` 小节：从【既有 Wiki 页面】列表中选出与本文"
    "确实相关的主题，用 [[页面标题]] 语法引用，最多 5 个；列表为空或确无相关"
    "页面时省略该小节；严禁引用列表之外的标题；\n"
    "5. 不要输出本提示词以外的解释。"
)


def build_wiki_messages(title: str, corpus: str,
                        existing_titles: list[str] | None = None) -> list:
    """组装生成消息：system 编辑守则 + human（标题 + 切片语料 + 既有页面列表）。

    existing_titles：当前已存在的 Wiki 页面标题（不含本页），注入 prompt
    供 [[相关页面]] 精准关联——图谱边即来自这些引用的标题匹配。
    """
    titles_block = "\n".join(f"- {t}" for t in (existing_titles or []))
    if not titles_block:
        titles_block = "（暂无其他页面）"
    human = (
        f"【页面标题】\n{title}\n\n【文档切片】\n{corpus}\n\n"
        f"【既有 Wiki 页面】\n{titles_block}"
    )
    return [SystemMessage(content=_SYSTEM), HumanMessage(content=human)]
