"""MCP 演示 Server（FR-025 MCP 集成，stdio 传输，v0.4.5）。

以 FastMCP（mcp 官方 Python SDK 的快速搭建框架）实现，经标准输入输出
与客户端通信（无需网络端口）。暴露 get_notice（公司公告查询，静态演示
数据）——与 src/agent/tools.py 的三个本地工具刻意不同名不同职，演示
「外部工具服务经 MCP 协议接入」这一独立能力（接口设计说明书 §3.2）。

用法（项目 venv 解释器）：
    python mcp_demo_server.py            # 前台启动（stdio 阻塞等待客户端）

配置接入（JSON 配置文件或 config.mcp_command）：
    "mcp_command": "python mcp_demo_server.py"

chat 启动（build_graph）时按该命令拉起本进程并装载 get_notice 工具
（langchain-mcp-adapters 转 LangChain 工具）；连接失败自动降级空工具集，
本地工具兜底（FR-026）。
"""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("demo-notice-server")

# 公告演示表（静态数据，离线可测）
_NOTICES: dict[str, str] = {
    "国庆": "国庆放假通知：10 月 1 日至 7 日放假调休，10 月 8 日（周三）正常上班。",
    "年会": "公司年会定于 12 月 20 日在总部多功能厅举行，届时全员参加。",
    "维护": "知识库系统例行维护：本周六 22:00-24:00，期间问答服务暂停。",
}


@mcp.tool()
def get_notice(keyword: str) -> str:
    """按关键词查询公司公告（演示数据）。"""
    for key, text in _NOTICES.items():
        if key in keyword:
            return text
    return f"未找到与「{keyword}」相关的公告，现有关键词：{'、'.join(_NOTICES)}。"


if __name__ == "__main__":
    mcp.run(transport="stdio")
