"""外接 MCP 计算器 Server（SSE 网络传输演示，v1.19.1）。

与 mcp_demo_server.py（stdio 本地进程）互补：演示「远程网络服务经 SSE
传输接入」——任意机器上符合 MCP 协议的服务都能挂进集成中心。

用法：
    python mcp_calc_server.py          # 监听 http://127.0.0.1:8327/sse

集成中心配置（管理端 → 工具箱 → MCP 服务）：
    transport = sse
    url       = http://127.0.0.1:8327/sse
"""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("calc-server", host="127.0.0.1", port=8327)

_EXPR_RE = None  # 延迟编译（模块底部）


@mcp.tool()
def calc(expression: str) -> str:
    """计算四则运算表达式，仅支持数字与 + - * / ( ) . 及空格。"""
    import re
    expr = (expression or "").strip()
    if not re.fullmatch(r"[0-9+\-*/().\s]+", expr):
        return "仅支持数字与 + - * / ( ) 的四则运算表达式。"
    try:
        value = eval(expr, {"__builtins__": {}}, {})  # noqa: S307 —— 白名单正则已限死字符集
        return f"{expr} = {value}"
    except Exception as e:  # noqa: BLE001 —— 非法表达式返回原因，不抛断连
        return f"表达式错误：{e}"


if __name__ == "__main__":
    mcp.run(transport="sse")
