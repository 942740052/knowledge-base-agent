"""v1.53.0 MCP-only 工具集路由回归（is_tool_intent MCP 通用意图分支）。

背景：MCP 工具经 langchain-mcp-adapters 动态装载，不在 TOOL_REGISTRY，
此前 MCP-only 工具集的智能体永远进不了 tools 路由（外接实测缺口）。
修复：is_tool_intent 对含 MCP 工具的工具集追加 _MCP_TOOL_PATTERNS
通用动作判定，知识库主体问句除外（反例保护）。

全离线：仅测规则函数本身，不拉起 MCP Server / 模型（FR-038 口径）。
"""

from types import SimpleNamespace

from agent.tools import TOOL_REGISTRY, is_tool_intent


def _mcp_tool(name: str):
    """MCP 形态的伪工具（is_tool_intent 只消费 .name，形态与真实一致）。"""
    return SimpleNamespace(name=name)


# ---------- MCP-only 工具集（修复目标场景） ----------

def test_mcp_only_filesystem_intent():
    """MCP-only + 文件/目录问句 → True（修复前恒 False 的缺口）。"""
    tools = [_mcp_tool("list_directory"), _mcp_tool("read_file")]
    assert is_tool_intent("列出 data 目录的文件", tools)
    assert is_tool_intent("帮我看看 data 文件夹里有什么", tools)
    assert is_tool_intent("读取 config.json 文件内容", tools)


def test_mcp_only_kb_question_still_kb_route():
    """反例保护：MCP-only + 知识库主体问句 → False（应走 kb 检索）。"""
    tools = [_mcp_tool("list_directory")]
    assert not is_tool_intent("知识库都收录了哪些文档", tools)
    assert not is_tool_intent("帮我检索一下公司的考勤制度", tools)
    assert not is_tool_intent("知识库里有多少份资料", tools)


def test_mcp_only_unrelated_question():
    """MCP-only + 无关问句 → False（不误入 tools 路由）。"""
    tools = [_mcp_tool("list_directory")]
    assert not is_tool_intent("你好，你是谁", tools)
    assert not is_tool_intent("什么是机器学习", tools)


def test_mcp_only_web_and_action_intent():
    """fetch / 动作类 MCP 工具意图（网页/发送/执行分支）。"""
    tools = [_mcp_tool("fetch")]
    assert is_tool_intent("抓取 https://example.com 这个网页的内容", tools)
    assert is_tool_intent("执行 ls -la 命令", tools)


# ---------- 混合工具集（本地 + MCP） ----------

def test_mixed_toolset_local_pattern_wins():
    """混合工具集：本地工具 pattern 照常命中。"""
    tools = [TOOL_REGISTRY["get_weather"], _mcp_tool("list_directory")]
    assert is_tool_intent("北京今天天气怎么样", tools)


def test_mixed_toolset_mcp_pattern_hits():
    """混合工具集：MCP 通用意图命中（本地 pattern 未命中时）。"""
    tools = [TOOL_REGISTRY["get_weather"], _mcp_tool("list_directory")]
    assert is_tool_intent("列出 data 目录的文件", tools)
    # 勾选了本地 list_docs 时，知识库列举问句按本地工具意图命中（原有语义）
    assert is_tool_intent("知识库都收录了哪些文档",
                          [TOOL_REGISTRY["list_docs"], _mcp_tool("read_file")])
    # 未勾选 list_docs 而挂 MCP 工具时，知识库问句仍走 kb 检索（反例保护）
    assert not is_tool_intent("知识库都收录了哪些文档",
                              [TOOL_REGISTRY["get_weather"], _mcp_tool("read_file")])


# ---------- 纯本地工具集回归（行为不变） ----------

def test_local_only_toolset_unchanged():
    """纯本地工具集：v1.53.0 前后行为一致。"""
    assert is_tool_intent("北京今天天气怎么样", [TOOL_REGISTRY["get_weather"]])
    assert is_tool_intent("现在几点了", [TOOL_REGISTRY["get_current_time"]])
    # 本地工具集 + 目录问句：无对应工具 → False（不因 MCP 正则误判）
    assert not is_tool_intent("列出 data 目录的文件",
                              [TOOL_REGISTRY["get_weather"]])


# ---------- None 全量与空集边界 ----------

def test_tools_none_full_local_match():
    """tools=None 保持全量本地判定（None 语义不变）。"""
    assert is_tool_intent("北京今天天气怎么样")
    assert is_tool_intent("现在几点了")


def test_empty_toolset_false():
    """空工具集 → False（classify_node 上游已挡，此处兜底）。"""
    assert not is_tool_intent("列出 data 目录的文件", [])
