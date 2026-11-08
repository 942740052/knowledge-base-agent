# langchain-mcp-adapters 工具调用三坑（async with 移除 / async-only invoke / content blocks）

> 沉淀时间：2026-10-20
> 项目：企业知识库 Agent（毕设）
> 版本：langchain-mcp-adapters 0.3.2 + mcp 1.30.0（langchain 1.x 生态）

---

## 适用场景

用 langchain-mcp-adapters 把 MCP（Model Context Protocol，连接 AI 应用与外部工具/数据源的开放标准协议）Server 的工具转成 LangChain 工具，在同步代码（LangGraph 节点 / CLI）里调用。

## 坑一：MultiServerMCPClient 不再支持 `async with`

0.1.0 之前的写法（网上教程大量存在）：

```python
client = MultiServerMCPClient({...})
async with client:                      # ❌ 0.3.2 报 __aenter__ 不存在
    tools = await client.get_tools()
```

正确写法（0.3.2 验证通过）：

```python
client = MultiServerMCPClient({...})
tools = await client.get_tools()        # ✅ 内部自行建连/断开
```

## 坑二：MCP 转换工具是 async-only，直接 `invoke` 抛 NotImplementedError

`get_tools()` 返回的 `StructuredTool` 满足 `func=None、coroutine 非空`。同步代码直接 `tool.invoke(...)` 会抛 `NotImplementedError: Coroutine is not callable`。

统一同步驱动方案（判别式 + asyncio.run）：

```python
def invoke_tool(fn, kwargs):
    if getattr(fn, "coroutine", None) is not None and getattr(fn, "func", None) is None:
        import asyncio
        result = asyncio.run(fn.ainvoke(kwargs))   # async-only 工具
    else:
        result = fn.invoke(kwargs)                 # 普通同步工具
    ...
```

注意：`asyncio.run` 在已有事件循环的线程里会炸（`RuntimeError: This event loop is already running`）——纯同步上下文（pytest / CLI / LangGraph 同步节点）安全；async 环境（Jupyter、Streamlit async 回调）须改用 `await ainvoke`。

## 坑三：工具结果不是字符串，是 content blocks 列表

MCP 工具的返回结构是 `[{'type': 'text', 'text': '...', 'id': '...'}]`，直接 `str()` 会把整个 dict 列表打进 prompt/答案，用户看到原始结构体。规整：

```python
if isinstance(result, list):
    texts = [b.get("text", "") for b in result if isinstance(b, dict)]
    if texts:
        return "\n".join(t for t in texts if t)
return str(result)
```

## 连接失败降级（FR-026 模式）

MCP Server 是独立子进程，随时可能不可达。装载必须 try-except 降级为空工具集 + WARN 留痕，主流程不崩溃：

```python
try:
    tools = asyncio.run(_load())
except Exception as e:
    logger.warning("MCP 连接失败（降级：空工具集，本地工具兜底）：%s", e)
    return []
```

## 验证方式（离线可测）

- 演示 Server：FastMCP stdio（`mcp.run(transport="stdio")`），无网络依赖，pytest 直接拉起子进程全链路测试；
- 配置注入：`mcp_command`（shlex 切分）→ `MultiServerMCPClient({"transport": "stdio", "command": ..., "args": ...})`。

## 关联沉淀

- PowerShell 5.1 BOM 三连坑（配置文件版）——见本仓库同目录
- LangGraph config 注入坑 —— 见本仓库同目录
