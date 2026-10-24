"""工具调用与 MCP 集成（FR-024 工具调用 / FR-025 MCP 集成 / FR-026 降级策略）。

设计依据：详细设计说明书 §1.5 tools.py、§2.8；接口设计说明书 §3。

三层能力：
1. 本地演示工具（get_current_time / get_weather / query_employee）——静态数据，
   不调外部 API，离线可测（FR-038 口径），联机/离线行为一致；
2. 工具调用循环（FR-024）：在线 bind_tools 单轮 ReAct（模型决策 tool_calls →
   执行 → 回填 → 二次 invoke 终答）；离线降级 select_tool_by_rule 规则选工具；
3. MCP 集成（FR-025）：langchain-mcp-adapters 经 stdio 拉起外部 Server，
   工具转 LangChain 工具；连接失败 → 空工具集降级（FR-026）。

降级原则（FR-026）：任何工具侧故障（绑定失败/执行异常/MCP 不可达）不崩溃、
不阻断问答主流程，WARN 级留痕（utils.logger，接口设计说明书 §4.3）。
"""

import os
import re
from datetime import datetime

from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseTool, tool

from utils.logger import get_logger

logger = get_logger("agent.tools")

# ---------------- 本地演示数据（静态，离线可测） ----------------

# 天气演示表（不调外部 API，保证 FR-038 离线口径可测；未知城市回退清单引导）
_WEATHER_DEMO: dict[str, str] = {
    "北京": "晴，气温 12~22℃，北风 3 级，空气质量良",
    "上海": "多云，气温 16~24℃，东南风 2 级",
    "广州": "阵雨转多云，气温 21~29℃，湿度较大",
    "深圳": "多云，气温 22~30℃，南风 2 级",
    "杭州": "晴转多云，气温 14~23℃，东风 2 级",
}

# 员工花名册（演示数据；姓名名单亦作为 select_tool_by_rule 的抽取依据）
_EMPLOYEES: dict[str, dict[str, str]] = {
    "张伟": {"部门": "算法部", "职务": "算法工程师", "分机": "8021"},
    "李娜": {"部门": "产品部", "职务": "产品经理", "分机": "8032"},
    "王强": {"部门": "运维部", "职务": "运维工程师", "分机": "8045"},
    "赵敏": {"部门": "人力资源部", "职务": "HRBP", "分机": "8018"},
}

# 工具意图关键词（classify_node 在闲聊规则之前判定，LLD §2.8：
# 「你能帮我查天气吗」会被泛化的「你能帮我」闲聊正则误吞，故工具优先）。
# 键为工具名：仅当该工具在本次可用工具集中时才参与意图判定（v1.8.2
# 智能体按 tools 勾选过滤工具集，未勾选的工具不应触发路由）。
_TOOL_PATTERNS: dict[str, re.Pattern] = {
    "get_current_time": re.compile(r"(几点|时间|日期|今天.*号|星期)"),
    "get_weather": re.compile(r"(天气|气温|下雨)"),
    "query_employee": re.compile(r"(员工|花名册|同事.*信息|查.*的电话|分机)"),
    # v1.9.4 文档统计：必须同时出现「文档/知识库」与数量词，避免
    # 「知识库都收录了哪些文档」这类列举型提问被误判为统计诉求；
    # 第三分支承接多轮追问「按文件类型分别统计一下」——维度词本身已
    # 唯一指向文档元数据，不再要求重复主体词
    "get_doc_stats": re.compile(
        r"((知识库|文档|资料).*(数量|统计|多少|几个|几篇|总数)|"
        r"(数量|统计|多少|几个|几篇|总数).*(知识库|文档|资料)|"
        r"(文件类型|索引状态|文件夹).*(统计|数量|多少|几篇))"
    ),
    "get_notice": re.compile(r"(公告|通知)"),
    # v1.8.2 网络搜索：显式搜索诉求（资讯/新闻/最新），与知识库检索区分
    "web_search": re.compile(r"(搜索|搜一下|搜搜|联网|网上|新闻|最新|实时资讯)"),
}


@tool
def get_current_time() -> str:
    """获取当前的日期和时间（演示工具）。"""
    weekdays = "一二三四五六日"
    now = datetime.now()
    return now.strftime(f"%Y-%m-%d %H:%M:%S 星期{weekdays[now.weekday()]}")


@tool
def get_weather(city: str) -> str:
    """查询指定城市的天气（演示数据，仅支持部分城市）。"""
    if city in _WEATHER_DEMO:
        return f"{city}今日天气：{_WEATHER_DEMO[city]}。"
    cities = "、".join(_WEATHER_DEMO)
    return f"暂无「{city}」的天气数据，目前支持的城市：{cities}。"


@tool
def query_employee(name: str) -> str:
    """按姓名查询员工信息（部门、职务、分机，演示花名册）。"""
    if name in _EMPLOYEES:
        info = _EMPLOYEES[name]
        return f"{name}：{info['部门']} {info['职务']}，分机 {info['分机']}。"
    roster = "、".join(_EMPLOYEES)
    return f"花名册中未找到「{name}」，现有成员：{roster}。"


def _doc_stats_db_path() -> str:
    """文档统计读取的 SQLite 路径（延迟导入 config，避免模块级循环依赖）。"""
    from config import load_config
    return load_config().db_path_abs


@tool
def get_doc_stats(group_by: str = "all") -> str:
    """统计知识库文档数量与分块数（数据来自 doc_meta 表，非演示数据）。

    Args:
        group_by: all（默认，三个维度全出）/ folder（按文件夹）/
            type（按文件类型）/ status（按索引状态）
    """
    import sqlite3
    from pathlib import Path as _Path

    db_path = _doc_stats_db_path()
    if not _Path(db_path).exists():
        return "知识库暂无文档：数据库文件不存在，请先入库文档。"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT source, folder_id, status, chunk_count FROM doc_meta"
        ).fetchall()
        if not rows:
            return "知识库暂无文档：文档元数据表为空，请先入库文档。"
        folders = {r["id"]: r["name"] for r in
                   conn.execute("SELECT id, name FROM folder").fetchall()}
    except sqlite3.Error as e:  # noqa: BLE001 —— 表未建/库损坏降级为文本提示
        logger.warning("文档统计失败（降级提示）：%s", e)
        return f"文档统计失败：{e}"
    finally:
        conn.close()

    total = len(rows)
    chunks = sum(int(r["chunk_count"] or 0) for r in rows)
    dims: dict[str, dict[str, int]] = {"folder": {}, "type": {}, "status": {}}
    for r in rows:
        folder = folders.get(r["folder_id"]) or "未归类"
        ext = (_Path(r["source"]).suffix or "无扩展名").lower()
        status = r["status"] or "unknown"
        dims["folder"][folder] = dims["folder"].get(folder, 0) + 1
        dims["type"][ext] = dims["type"].get(ext, 0) + 1
        dims["status"][status] = dims["status"].get(status, 0) + 1

    labels = {"folder": "按文件夹", "type": "按文件类型", "status": "按索引状态"}
    wanted = list(labels) if (group_by or "all") == "all" else [group_by]
    lines = [f"知识库文档统计：共 {total} 个文档，{chunks} 个分块。"]
    for key in wanted:
        if key not in dims:
            continue
        items = "；".join(f"{k} {v} 篇" for k, v in
                          sorted(dims[key].items(), key=lambda x: (-x[1], x[0])))
        lines.append(f"{labels[key]}：{items}")
    if len(lines) == 1:
        lines.append("（group_by 仅支持 all / folder / type / status）")
    return "\n".join(lines)


# v1.9.2 联网查询规范化：用户口语里「202610月24号」「202610.24日年」这类年月日
# 混写（缺「年」、分隔符乱、数字粘连）会让搜索引擎把它当普通字符串，召回到
# 赛前预告稿而非赛后结果稿，表现为「明明有赛果却答没有」。检索前统一收敛成
# 「2026年10月24日」。按「先严后宽」顺序匹配，越界月份/日原样保留。
_DATE_FORMS = (
    # 2026.10.24 / 2026-10-24 / 2026/10/24（可带尾巴「日/号/年」）
    re.compile(r"(\d{4})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[日号]?\s*年?"),
    # 202610.24日年 / 2026-10.24（年份与月份粘连，中间单分隔符）
    re.compile(r"(\d{4})(\d{1,2})\s*[.\-/]\s*(\d{1,2})\s*[日号]?\s*年?"),
    # 202610月24号 / 202610月24日（年月连写）
    re.compile(r"(\d{4})(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]"),
    # 2026年10月24号（年份正确但结尾口语「号」）
    re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]"),
)
_DATE_MD = re.compile(r"(?<!\d)(\d{1,2})月(\d{1,2})号")


def _norm_ymd(m: re.Match) -> str:
    month, day = int(m.group(2)), int(m.group(3))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return m.group(0)
    return f"{m.group(1)}年{month}月{day}日"


def _norm_md(m: re.Match) -> str:
    month, day = int(m.group(1)), int(m.group(2))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return m.group(0)
    return f"{month}月{day}日"


def normalize_web_query(query: str) -> str:
    """规范化联网检索查询词（v1.9.2，纯函数、离线可测）。

    覆盖常见口语/混写日期形态，统一成「YYYY年M月D日」：
    「英雄联盟202610月24号的赛果」/「202610.24日年」/「2026.10.24」/「2026/10/24」
    →「2026年10月24日」；「10月24号」→「10月24日」。
    月份/日越界时原样保留，避免把型号编号当日期改写。
    """
    q = (query or "").strip()
    for pattern in _DATE_FORMS:
        q = pattern.sub(_norm_ymd, q)
    return _DATE_MD.sub(_norm_md, q)


@tool
def web_search(query: str) -> str:
    """联网搜索最新信息（网络搜索工具，需服务端配置 TAVILY_API_KEY）。"""
    key = os.getenv("TAVILY_API_KEY", "").strip()
    if not key:
        return ("网络搜索未启用：服务端未配置 TAVILY_API_KEY。"
                "请在 .env 配置该密钥后重启服务。")
    import json as _json
    import urllib.request

    # v1.9.2：日期口语写法先规范化，再送 Tavily（召回口径修复）
    query = normalize_web_query(query)
    # v1.9.3：basic/5 召回的是赛程前瞻稿，answer 里只有对阵没有结果（实测
    # 「四队全败」的比分完全不在结果集内）；advanced/8 能召回战报稿，且
    # Tavily 自生成的 answer 会给出完整赛果（AL lost to KC、BLG to MKOI…）。
    payload = _json.dumps({
        "api_key": key, "query": query, "max_results": 8,
        "search_depth": "advanced", "include_answer": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.tavily.com/search", data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 —— 网络故障降级为文本提示
        logger.warning("网络搜索失败（降级提示）：%s", e)
        return f"网络搜索请求失败：{e}"
    lines: list[str] = []
    if data.get("answer"):
        # 摘要已整合多来源、信息密度最高（含逐场结果），单独标注让模型优先采用
        lines.append(f"【联网搜索摘要（多来源整合）】{data['answer']}")
    for i, r in enumerate(data.get("results") or [], 1):
        lines.append(
            f"{i}. {r.get('title', '')}（{r.get('url', '')}）\n"
            f"   {(r.get('content') or '')[:1000]}"
        )
    return "\n".join(lines) or "网络搜索没有返回结果。"


def get_local_tools() -> list[BaseTool]:
    """本地演示工具集（在线绑定与离线规则选择共用，FR-024）。"""
    return [get_current_time, get_weather, query_employee]


# 工具注册表（v1.8.2）：智能体 tools 字段存工具名列表，按名取对象；
# 前端能力目录（GET /api/agents/catalog）同源，避免两处清单漂移
TOOL_REGISTRY: dict[str, BaseTool] = {
    "get_current_time": get_current_time,
    "get_weather": get_weather,
    "query_employee": query_employee,
    "get_doc_stats": get_doc_stats,
    "web_search": web_search,
}

TOOL_CATALOG = [
    {"id": "get_current_time", "name": "当前时间", "desc": "查询日期、时间与星期"},
    {"id": "get_weather", "name": "城市天气", "desc": "查询内置演示城市的天气"},
    {"id": "query_employee", "name": "员工查询", "desc": "按姓名查部门、职务、分机"},
    {"id": "get_doc_stats", "name": "文档统计",
     "desc": "统计知识库文档数量与分块数（按文件夹 / 类型 / 索引状态）"},
    {"id": "web_search", "name": "网络搜索", "desc": "联网检索最新资讯（需 TAVILY_API_KEY）"},
]


def get_tools_by_ids(ids: list[str], with_web: bool = False) -> list[BaseTool]:
    """按智能体 tools 勾选返回工具对象（v1.8.2，未知 id 忽略）。

    with_web：网络搜索开关打开时并入 web_search（即使未勾选）。
    """
    names = [i for i in (ids or []) if i in TOOL_REGISTRY]
    if with_web and "web_search" not in names:
        names.append("web_search")
    return [TOOL_REGISTRY[n] for n in names]


def is_tool_intent(question: str, tools: list[BaseTool] | None = None) -> bool:
    """工具意图规则判定（classify_node 用）。

    tools 非空时只判定「当前可用工具集」对应关键词——智能体未勾选的
    工具即使问题命中词也不路由（v1.8.2 按配置生效）；None 保持全量判定。
    """
    if tools is None:
        return any(p.search(question) for p in _TOOL_PATTERNS.values())
    names = {t.name for t in tools}
    return any(p.search(question)
               for name, p in _TOOL_PATTERNS.items() if name in names)


def select_tool_by_rule(question: str, tools: list[BaseTool]) -> tuple:
    """离线/降级工具选择（FR-026，LLD §1.5）：正则抽参，返回 (tool, kwargs)。

    无命中返回 (None, {})，调用方据此走兜底话术。
    """
    by_name = {t.name: t for t in tools}
    # 时间：无参
    if by_name.get("get_current_time") and _TOOL_PATTERNS["get_current_time"].search(question):
        return by_name["get_current_time"], {}
    # 天气：城市白名单匹配（问题中的城市名直接作参数）
    if by_name.get("get_weather") and _TOOL_PATTERNS["get_weather"].search(question):
        for city in _WEATHER_DEMO:
            if city in question:
                return by_name["get_weather"], {"city": city}
        return by_name["get_weather"], {"city": ""}
    # 员工：花名册名单匹配（问题中出现的姓名作参数）
    if by_name.get("query_employee") and _TOOL_PATTERNS["query_employee"].search(question):
        for name in _EMPLOYEES:
            if name in question:
                return by_name["query_employee"], {"name": name}
        return by_name["query_employee"], {"name": ""}
    # 文档统计（v1.9.4）：无参，group_by 用默认 all
    if by_name.get("get_doc_stats") and _TOOL_PATTERNS["get_doc_stats"].search(question):
        return by_name["get_doc_stats"], {"group_by": "all"}
    # 公告：MCP get_notice（装载后）——整句作关键词交由 Server 端匹配
    if by_name.get("get_notice") and _TOOL_PATTERNS["get_notice"].search(question):
        return by_name["get_notice"], {"keyword": question}
    # 网络搜索（v1.8.2）：整句作检索词
    if by_name.get("web_search") and _TOOL_PATTERNS["web_search"].search(question):
        return by_name["web_search"], {"query": question}
    return None, {}


def bind_tools(model, tools: list[BaseTool]) -> tuple:
    """绑定工具到模型（FR-024）：返回 (bound_model, bound)。

    降级（FR-026）：模型不支持工具协议（无 bind_tools 或调用抛错，
    如离线假模型）→ WARN 留痕 + (原模型, False)，调用方转规则选择。
    """
    try:
        return model.bind_tools(tools), True
    except Exception as e:  # noqa: BLE001 —— 绑定失败降级
        logger.warning("工具绑定失败（降级：改用规则选择工具）：%s", e)
        return model, False


def invoke_tool(fn: BaseTool, kwargs: dict) -> str:
    """同步执行工具（run_tool_calls / 规则选择路径共用）。

    langchain-mcp-adapters 转换出的 MCP 工具为 async-only（func=None、
    coroutine 非空），直接 invoke 会抛 NotImplementedError——此类工具
    经 asyncio 驱动 ainvoke；普通同步工具直接 invoke。
    MCP 工具结果为 content blocks 列表（[{'type': 'text', 'text': ...}]），
    统一提取 text 字段规整为纯文本。
    """
    if getattr(fn, "coroutine", None) is not None and getattr(fn, "func", None) is None:
        import asyncio
        result = asyncio.run(fn.ainvoke(kwargs))
    else:
        result = fn.invoke(kwargs)
    if isinstance(result, list):  # MCP content blocks → 纯文本
        texts = [b.get("text", "") for b in result if isinstance(b, dict)]
        if texts:
            return "\n".join(t for t in texts if t)
    return str(result)


def run_tool_calls(tool_calls: list, tools: list[BaseTool]) -> list[ToolMessage]:
    """执行模型的工具调用请求（FR-024/026，LLD §1.5）。

    按名查找工具 → invoke → 结果回填 ToolMessage；单次执行异常捕获后
    以错误文本回填（不中断循环，模型可据此自然语言告知用户）。
    """
    by_name = {t.name: t for t in tools}
    results: list[ToolMessage] = []
    for call in tool_calls:
        name = call.get("name", "")
        fn = by_name.get(name)
        if fn is None:
            output = f"未找到工具「{name}」，可用工具：{'、'.join(by_name) or '无'}"
            logger.warning("工具调用失败：%s", output)
        else:
            try:
                output = invoke_tool(fn, call.get("args", {}))
                logger.info("工具执行成功：%s(%s)", name, call.get("args", {}))
            except Exception as e:  # noqa: BLE001 —— 执行失败回填错误，不崩溃
                output = f"工具「{name}」执行失败：{e}"
                logger.warning("工具执行失败（降级：错误回填模型）：%s", e)
        results.append(ToolMessage(content=output, tool_call_id=call.get("id", "")))
    return results


def load_mcp_tools(command: list[str]) -> list[BaseTool]:
    """加载 MCP Server 工具（FR-025，接口设计说明书 §3.2）。

    stdio 拉起外部 Server（langchain-mcp-adapters MultiServerMCPClient），
    get_tools() 拉取工具清单转 LangChain 工具。
    降级（FR-026）：启动失败/超时/无工具 → WARN 留痕 + []，
    本地工具兜底，问答主流程不受影响。
    """
    import asyncio

    from langchain_mcp_adapters.client import MultiServerMCPClient

    async def _load() -> list:
        # 注意：langchain-mcp-adapters 0.1.0 起 MultiServerMCPClient 不再支持
        # async with 上下文管理器，直接 await get_tools()（内部自行建连/断开）
        client = MultiServerMCPClient({
            "mcp_demo": {
                "transport": "stdio",
                "command": command[0],
                "args": command[1:],
            }
        })
        return await client.get_tools()

    try:
        tools = asyncio.run(_load())
        logger.info("MCP 工具装载：%d 个（%s）", len(tools), command)
        return tools
    except Exception as e:  # noqa: BLE001 —— MCP 不可达降级为空工具集
        logger.warning("MCP Server 连接失败（降级：空工具集，本地工具兜底）：%s", e)
        return []


def load_mcp_servers(servers: list[dict]) -> list[BaseTool]:
    """按智能体 mcp_servers 配置装载 MCP 工具（v1.8.2，对齐 WeKnora MCP 服务）。

    servers：智能体 mcp_servers 字段（JSON 数组），每项形如
      {"name": "demo", "transport": "stdio", "command": "python",
       "args": ["server.py"], "url": "", "enabled": true}
    - stdio：command + args 拉起本地进程；
    - sse / streamable_http：url 远程接入。
    多个 server 一次连接；单个非法/不可达在内部跳过（FR-026 降级：
    失败不影响其余 server 与本地工具）。
    """
    import asyncio

    from langchain_mcp_adapters.client import MultiServerMCPClient

    conns: dict[str, dict] = {}
    for s in servers or []:
        if not s.get("enabled", True):
            continue
        name = (s.get("name") or "").strip() or f"mcp_{len(conns) + 1}"
        transport = (s.get("transport") or "stdio").strip()
        if transport == "stdio":
            cmd = (s.get("command") or "").strip()
            if not cmd:
                logger.warning("MCP 服务「%s」缺少启动命令，跳过", name)
                continue
            conns[name] = {"transport": "stdio", "command": cmd,
                           "args": list(s.get("args") or [])}
        elif transport in ("sse", "streamable_http", "http"):
            url = (s.get("url") or "").strip()
            if not url:
                logger.warning("MCP 服务「%s」缺少 URL，跳过", name)
                continue
            conns[name] = {
                "transport": "sse" if transport == "sse" else "streamable_http",
                "url": url,
            }
        else:
            logger.warning("MCP 服务「%s」transport 不支持：%s", name, transport)
    if not conns:
        return []

    async def _load() -> list:
        client = MultiServerMCPClient(conns)
        return await client.get_tools()

    try:
        tools = asyncio.run(_load())
        logger.info("MCP 服务工具装载：%d 个（%s）", len(tools), list(conns))
        return tools
    except Exception as e:  # noqa: BLE001 —— 整体失败降级空集
        logger.warning("MCP 服务连接失败（降级：空工具集）：%s", e)
        return []
