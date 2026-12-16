"""工具调用与 MCP 集成（FR-024 工具调用 / FR-025 MCP 集成 / FR-026 降级策略）。

设计依据：详细设计说明书 §1.5 tools.py、§2.8；接口设计说明书 §3。

三层能力：
1. 本地演示工具（get_current_time / get_weather / query_employee）——静态数据，
   不调外部 API，离线可测（FR-038 口径），联机/离线行为一致；
   v1.9.4 新增 get_doc_stats（读 doc_meta 真实统计），v1.9.5 新增 query_db
   （只读 SQL，四层安全闸）——两者也注册在 TOOL_REGISTRY，按智能体装载生效；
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

# v1.23.1：城市 → (纬度, 经度)——get_weather 在线实况的数据锚点（Open-Meteo）。
# 覆盖演示 5 城 + 重庆 + 两江新区（qa_record id=365 取证的用户实际问法）。
_WEATHER_GEO: dict[str, tuple[float, float]] = {
    "北京": (39.90, 116.41),
    "上海": (31.23, 121.47),
    "广州": (23.13, 113.26),
    "深圳": (22.54, 114.06),
    "杭州": (30.27, 120.16),
    "重庆": (29.56, 106.55),
    "重庆两江新区": (29.71, 106.55),
    "两江新区": (29.71, 106.55),
}

# WMO weather interpretation codes（Open-Meteo 文档口径）→ 中文现象
_WMO_TEXT: dict[int, str] = {
    0: "晴", 1: "大致晴朗", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨（轻）", 53: "毛毛雨（中）", 55: "毛毛雨（密）",
    56: "冻毛毛雨（轻）", 57: "冻毛毛雨（密）",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨（轻）", 67: "冻雨（密）",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨（轻）", 81: "阵雨（中）", 82: "阵雨（强）",
    85: "阵雪（轻）", 86: "阵雪（密）",
    95: "雷阵雨", 96: "雷阵雨伴冰雹（轻）", 99: "雷阵雨伴冰雹（强）",
}


def _fetch_open_meteo(lat: float, lon: float, timeout: float = 5.0) -> str | None:
    """调用 Open-Meteo 当前天气接口；成功返回中文实况串，失败返回 None。

    无密钥、无鉴权（https://api.open-meteo.com/v1/forecast）。任何异常
    （网络 / 超时 / 字段缺失 / JSON 解析）都按 FR-026 降级口径返回 None，
    由调用方回落演示表，不阻断问答主流程。
    """
    import json as _json
    import urllib.parse
    import urllib.request

    qs = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon,
        "current": "temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m",
        "timezone": "auto",
    })
    try:
        req = urllib.request.Request(f"https://api.open-meteo.com/v1/forecast?{qs}")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        cur = data.get("current") or {}
        code = cur.get("weather_code")
        temp = cur.get("temperature_2m")
        if code is None or temp is None:
            logger.warning("Open-Meteo 响应缺关键字段（weather_code/temperature_2m）")
            return None
        sky = _WMO_TEXT.get(int(code), f"天气代码 {code}")
        wind = cur.get("wind_speed_10m")
        humidity = cur.get("relative_humidity_2m")
        parts = [f"{sky}，气温 {temp}℃"]
        if wind is not None:
            parts.append(f"风速 {wind}km/h")
        if humidity is not None:
            parts.append(f"湿度 {humidity}%")
        return "，".join(parts)
    except Exception as e:  # noqa: BLE001 —— FR-026 降级：工具故障不崩溃不阻断
        logger.warning("Open-Meteo 请求失败（降级演示表）：%s", e)
        return None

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
        r"(文件类型|索引状态|文件夹).*(统计|数量|多少|几篇)|"
        r"(分块|切片).*(数量|多少|几个|统计)|"
        r"(markdown|md|docx|pdf|txt|word).*(分块|切片))",
        re.IGNORECASE,
    ),
    # v1.20.1 文档清单（列举型）：与上面的统计型严格分工——统计看「数量 /
    # 多少 / 几篇」，清单看「哪些 / 列出 / 清单」；推荐问题「知识库都收录了
    # 哪些文档？」由此命中，不再落兜底
    "list_docs": re.compile(
        r"(收录(了|的)?(哪些|什么)|有哪些(文档|资料|文件)|"
        r"有(什么|哪些)(文档|资料|文件)|文档清单|文档列表|"
        r"列出?(一下|所有|全部)?(知识库|库)?(里|中)?(的)?(文档|资料|文件)|"
        r"(文档|资料|文件).*(清单|列表))",
    ),
    "query_db": re.compile(
        r"(数据库|\bSQL\b|数据表|表里|表内|张表|多少行|行数|记录数|条记录|几张表)",
        re.IGNORECASE,
    ),
    "get_notice": re.compile(r"(公告|通知)"),
    # v1.19.1：外接计算器（mcp_calc_server.py，SSE 远程服务）——四则运算诉求
    "calc": re.compile(r"(计算|算一下|帮我算)"),
    # v1.8.2 网络搜索：显式搜索诉求（资讯/新闻/最新），与知识库检索区分
    "web_search": re.compile(r"(搜索|搜一下|搜搜|联网|网上|新闻|最新|实时资讯)"),
    # v1.23.3 日期运算：日期差 / 加减天数 / 星期几（「今天几号」由 get_current_time
    # 承接；`\d+\s*天(后|前)` 承接「1000天后是哪天」类数字形态）
    "date_calc": re.compile(
        r"(相差|间隔|\d+\s*天(后|前)|几天后|多少天后|多少天前|几天前|"
        r"加\s*\d+\s*天|减\s*\d+\s*天|还剩多少天|多少天)"),
    # v1.23.3 汇率：换汇诉求（「换算」与单位换算重叠，故配币种词限定）
    "exchange_rate": re.compile(
        r"(汇率|美元|人民币|欧元|日元|港币|英镑|外汇)", re.IGNORECASE),
    # v1.23.3 单位换算：单位词出现即指向换算（「换算」单独出现可能问汇率，
    # 故必须带单位词或「等于多少」）
    "unit_convert": re.compile(
        r"((公斤|千克|磅|盎司|斤|克|吨|英寸|英尺|英里|公里|千米|亩|公顷|华氏|摄氏|"
        r"MB|GB|TB|KB)\s*(是|等于|换算|合)?\s*(多少|几)?|"
        r"(多少|几)\s*(公斤|磅|斤|英寸|英尺|英里|亩|公顷|华氏度|摄氏度)|"
        r"(换算|换算成|转化为).{0,6}(公斤|磅|斤|英寸|英尺|英里|公里|亩|公顷|华氏|摄氏))",
        re.IGNORECASE),
    # v1.23.4 代码执行：显式写代码/跑代码诉求 + 常见编程计算题
    "python_repl": re.compile(
        r"(写.{0,6}(代码|脚本|程序)|运行.{0,6}(代码|脚本|python)|"
        r"执行.{0,6}(代码|python)|用\s*python|python\s*(代码|脚本)|"
        r"算.{0,12}(次方|阶乘|斐波那契|素数|质数|圆周率)|"
        r"(次方|阶乘|斐波那契|素数|质数)|"
        r"编写.{0,6}(函数|算法|代码)|一段python|代码实现)",
        re.IGNORECASE),
}

# v1.53.0 MCP 通用工具意图（FR-025 补口）：MCP 工具经 langchain-mcp-adapters
# 动态装载，不在 TOOL_REGISTRY，无法按名匹配 _TOOL_PATTERNS——此前 MCP-only
# 工具集的智能体永远进不了 tools 路由（外接实测发现的缺口）。此处用一组与
# 具体工具解耦的通用动作正则判定，保持纯规则、离线可测（与 FR-022 路由
# 哲学一致，不引入 LLM 判定）。
# 反例保护：问句主体是知识库/文档/检索时不算工具意图（应走 kb 检索路由），
# 避免与 list_docs / get_doc_stats 等本地工具的列举型问法混淆。
_MCP_NO_INTENT = re.compile(r"知识库|文档|资料|检索")
_MCP_TOOL_PATTERNS: list[re.Pattern] = [
    re.compile(p, re.IGNORECASE) for p in (
        # 文件/目录操作（filesystem 类 MCP 工具典型动作）
        (r"列出?.{0,6}(目录|文件夹|文件)|目录(树|结构|列表|清单)|"
         r"(创建|新建|删除|移动|复制|重命名).{0,8}(目录|文件夹|文件)|"
         r"(文件夹|目录)(里|中|下).{0,8}(有什么|哪些|啥)"),
        # 读取/查找类
        (r"(读取|打开|搜索|查找).{0,16}(文件|内容|目录|路径)|"
         r"(文件|目录).{0,4}(在哪|路径|位置)"),
        # 网页/发送/转换/执行类（fetch 等通用 MCP 工具）
        (r"(抓取|爬取).{0,20}(网页|页面|网址|url)|网页.{0,2}(内容|正文)|"
         r"(发送|转换).{0,6}(消息|邮件|格式|文件)|执行.{0,10}(命令|指令|脚本)"),
    )
]


@tool
def get_current_time() -> str:
    """获取当前的日期和时间（演示工具）。"""
    weekdays = "一二三四五六日"
    now = datetime.now()
    return now.strftime(f"%Y-%m-%d %H:%M:%S 星期{weekdays[now.weekday()]}")


@tool
def get_weather(city: str) -> str:
    """查询中国任意省/市/区县当前天气（Open-Meteo 实况，离线降级演示数据）。"""
    from config import load_config
    # v1.23.2：离线模式（FR-038 口径）直接走演示表，不发起网络请求
    try:
        if load_config().offline:
            return _weather_demo_text(city)
    except Exception:  # noqa: BLE001, S110 —— 配置读取失败按在线处理，交由后续降级兜底
        pass
    resolved = _resolve_region(city)
    if resolved is None:
        return (
            f"暂未找到「{city}」的坐标（港澳台地区暂未收录）。"
            "可尝试：省/市/区县全名（如「四川省成都市」「深圳市南山区」"
            "「重庆两江新区」），或示例：北京、上海、广州、深圳、杭州、成都、武汉。"
        )
    region, lat, lon = resolved
    live = _fetch_open_meteo(lat, lon)
    if live:
        return f"{region}今日天气：{live}（数据源：Open-Meteo 实况）。"
    # 降级链：演示表有该城市则回演示串，否则如实说明服务不可用
    # （「北京市北京市」按路径末段剥「市/区/县」后缀匹配演示表键）
    base = region.split("省")[-1].split("市")[-1] or region
    stripped = _REGION_SUFFIX_RE.sub("", base) or base
    demo_key = next((k for k in _WEATHER_DEMO
                     if base == k or stripped == k or stripped.startswith(k)), None)
    if demo_key:
        return _weather_demo_text(demo_key)
    return f"{region}的天气服务暂时不可用，请稍后重试。"


def _weather_demo_text(city: str) -> str:
    """演示表输出（降级口径，与 v1.23.1 之前版本逐字一致）。"""
    if city in _WEATHER_DEMO:
        return f"{city}今日天气：{_WEATHER_DEMO[city]}。"
    cities = "、".join(_WEATHER_DEMO)
    return f"暂无「{city}」的天气数据，目前支持的城市：{cities}。"


# v1.23.2：全国省市区坐标表（懒加载缓存）——来源 data/cn_geo.json（LLD §6.16）
_GEO_TABLE: list[dict] | None = None


def _load_geo_table() -> list[dict] | None:
    """加载 data/cn_geo.json（路径限定 cfg.data_dir_abs，缺失/损坏返回 None）。"""
    global _GEO_TABLE
    if _GEO_TABLE is not None:
        return _GEO_TABLE
    try:
        import json as _json

        from config import load_config
        path = os.path.join(load_config().data_dir_abs, "cn_geo.json")
        with open(path, encoding="utf-8") as f:
            table = _json.load(f)
        if not isinstance(table, list) or not table:
            logger.warning("cn_geo.json 格式异常（非空列表预期），天气全国表未启用")
            return None
        _GEO_TABLE = [row for row in table
                      if isinstance(row, dict) and "n" in row and "lat" in row]
        return _GEO_TABLE
    except Exception as e:  # noqa: BLE001 —— 文件缺失/损坏降级 7 键表，不阻断
        logger.warning("读取 cn_geo.json 失败（get_weather 退回演示城市表）：%s", e)
        return None


_REGION_SUFFIX_RE = re.compile(r"(特别行政区|自治区|自治州|地区|盟|市辖区|[省市县区旗镇])$")

# v1.23.2 同名消歧：命中多条时按「显著性」排序——直辖市/大城市在路径中
# 出现优先（「南山区」默认深圳不是鹤岗），其次地级市（d=1）优先于区县。
_MAJOR_CITIES = (
    "北京", "上海", "天津", "重庆", "深圳", "广州", "杭州", "成都",
    "武汉", "南京", "西安", "苏州", "郑州", "长沙", "青岛", "沈阳",
    "大连", "厦门", "宁波", "无锡", "济南", "合肥", "福州", "昆明",
)


def _region_significance(row: dict) -> tuple:
    path = row.get("p") or ""
    major = 0 if any(c in path for c in _MAJOR_CITIES) else 1
    return (major, 0 if row.get("d") == 1 else 1)


def _normalize_region_name(city: str) -> list[str]:
    """地区名归一化候选序列：「重庆市」→ [重庆市, 重庆]；「深圳」→ [深圳, 深圳市]。"""
    name = (city or "").strip()
    if not name:
        return []
    out = [name]
    stripped = _REGION_SUFFIX_RE.sub("", name)
    if stripped and stripped != name:
        out.append(stripped)          # 剥后缀：「重庆市」→「重庆」
    else:
        out.extend(name + suf for suf in ("市", "县", "区"))  # 补后缀：「深圳」→「深圳市」
    return out


def _resolve_region(city: str) -> tuple[str, float, float] | None:
    """地区名 → (全路径, 纬度, 经度)。

    查找顺序：精确名（含剥后缀重试）→ 全路径包含 → 名称前缀。
    同名消歧：地级市（d=1）优先于区县（d=2），同层级取首条；
    返回全路径（如「广东省深圳市南山区」）让用户可辨别。
    """
    table = _load_geo_table()
    if not table:
        # 表不可用：退回 v1.23.1 固定 7 键
        name = (city or "").strip()
        if name in _WEATHER_GEO:
            lat, lon = _WEATHER_GEO[name]
            return name, lat, lon
        return None
    candidates = _normalize_region_name(city)
    if not candidates:
        return None
    # ① 精确名匹配（同名时 d=1 地级市优先，其次保持数据序）
    for cand in candidates:
        hits = [row for row in table if row.get("n") == cand]
        if hits:
            hits.sort(key=_region_significance)
            top = hits[0]
            return top["p"], float(top["lat"]), float(top["lon"])
    # ② 全路径包含（「重庆市南岸区」）
    for cand in candidates:
        hits = [row for row in table
                if len(cand) >= 2 and cand in (row.get("p") or "")]
        if hits:
            hits.sort(key=_region_significance)
            top = hits[0]
            return top["p"], float(top["lat"]), float(top["lon"])
    # ②b 组合拆分：「深圳南山区」「上海浦东新区」（市名+区名粘连，中间隔着
    # 源数据的「市/县」后缀）——先解析前缀为地级市（含「市」后缀与剥后缀
    # 两种形态），再用剩余部分在该市的下级里找
    for cand in candidates:
        if len(cand) < 3:
            continue
        for cut in range(2, len(cand) - 1):
            head, tail = cand[:cut], cand[cut:]
            for h in ({head} | set(_normalize_region_name(head))):
                head_hits = [row for row in table
                             if row.get("n") == h and row.get("d") in (0, 1)]
                if not head_hits:
                    continue
                tail_hits = [row for row in table
                             if row.get("n") == tail and h in (row.get("p") or "")]
                if tail_hits:
                    top = tail_hits[0]
                    return top["p"], float(top["lat"]), float(top["lon"])
    # ③ 名称前缀（用户少打字：「两江」→ 两江新区）
    for cand in candidates:
        if len(cand) < 2:
            continue
        hits = [row for row in table
                if (row.get("n") or "").startswith(cand)]
        if hits:
            hits.sort(key=_region_significance)
            top = hits[0]
            return top["p"], float(top["lat"]), float(top["lon"])
    return None


@tool
def query_employee(name: str) -> str:
    """按姓名查询员工信息（部门、职务、分机、手机、邮箱，读 employee 表）。"""
    rows = _load_employee_rows()
    hit = next((r for r in rows if r.get("name") == name), None)
    if hit:
        parts = [f"{name}：{hit.get('department', '')} {hit.get('title', '')}"]
        if hit.get("extension"):
            parts.append(f"分机 {hit['extension']}")
        if hit.get("mobile"):
            parts.append(f"手机 {hit['mobile']}")
        if hit.get("email"):
            parts.append(f"邮箱 {hit['email']}")
        return "，".join(parts) + "。"
    roster = "、".join(r.get("name", "") for r in rows)
    return f"花名册中未找到「{name}」，现有成员：{roster}。"


def _load_employee_rows() -> list[dict]:
    """读 employee 表（cfg.db_path_abs）；表空/库异常回退静态演示表（FR-026）。"""
    try:
        import sqlite3

        import config as config_mod
        conn = sqlite3.connect(config_mod.load_config().db_path_abs)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                "SELECT name, department, title, extension, mobile, email"
                " FROM employee ORDER BY name"
            ).fetchall()
            if rows:
                return [dict(r) for r in rows]
        finally:
            conn.close()
    except Exception as e:  # noqa: BLE001 —— 库不可达降级静态表，不阻断
        logger.warning("读取 employee 表失败（回退演示花名册）：%s", e)
    return [{"name": n, "department": v["部门"], "title": v["职务"],
             "extension": v["分机"], "mobile": "", "email": ""}
            for n, v in _EMPLOYEES.items()]


def _doc_stats_db_path() -> str:
    """文档统计读取的 SQLite 路径（延迟导入 config，避免模块级循环依赖）。"""
    from config import load_config
    return load_config().db_path_abs


def _merge_doc_rows(sources: list[dict], metas: dict[str, dict]) -> list[dict]:
    """向量库文档清单 + doc_meta 元数据 → 统计行（v1.9.6）。

    CLI 批量入库的文档、v1.7 以前入库的老文档都不会写 doc_meta，
    只读元数据表会漏计；故以向量库为主表，元数据仅补状态与归属文件夹。
    """
    rows = []
    for r in sources:
        m = metas.get(r["source"]) or {}
        rows.append({
            "source": r["source"],
            "chunks": int(r.get("chunks") or 0),
            "status": m.get("status") or "indexed",
            "folder_id": m.get("folder_id"),
        })
    return rows


def _doc_stats_rows() -> list[dict]:
    """知识库全量文档统计行（v1.9.6）：向量库为准，口径与 /api/docs、/api/spaces 一致。"""
    from config import get_embedder, load_config
    from db import list_doc_meta
    from document.indexer import list_sources
    cfg = load_config()
    sources = list_sources(cfg.collection_name, cfg.persist_dir_abs,
                           get_embedder(cfg))
    return _merge_doc_rows(sources, list_doc_meta(cfg.db_path_abs))


@tool
def get_doc_stats(group_by: str = "all") -> str:
    """统计知识库文档数量与分块数（数据来自向量库，doc_meta 仅补状态/文件夹）。

    Args:
        group_by: all（默认，三个维度全出）/ folder（按文件夹）/
            type（按文件类型）/ status（按索引状态）
    """
    import sqlite3
    from pathlib import Path as _Path

    db_path = _doc_stats_db_path()
    if not _Path(db_path).exists():
        return "知识库暂无文档：数据库文件不存在，请先入库文档。"
    try:
        rows = _doc_stats_rows()
    except Exception as e:  # noqa: BLE001 —— 向量库不可用时降级为文本提示
        logger.warning("文档统计失败（降级提示）：%s", e)
        return f"文档统计失败：{e}"
    if not rows:
        return "知识库暂无文档：向量库为空，请先入库文档。"
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        folders = {r["id"]: r["name"] for r in
                   conn.execute("SELECT id, name FROM folder").fetchall()}
    except sqlite3.Error as e:
        logger.warning("文件夹表读取失败（降级为未归类）：%s", e)
        folders = {}
    finally:
        conn.close()

    total = len(rows)
    chunks = sum(int(r["chunks"] or 0) for r in rows)
    # v1.9.5：每个维度同时累计「篇数 + 分块数」，支持按类型看分块明细
    dims: dict[str, dict[str, dict[str, int]]] = {
        "folder": {}, "type": {}, "status": {},
    }
    for r in rows:
        folder = folders.get(r["folder_id"]) or "未归类"
        ext = (_Path(r["source"]).suffix or "无扩展名").lower()
        status = r["status"] or "unknown"
        n = int(r["chunks"] or 0)
        for key, group in (("folder", folder), ("type", ext), ("status", status)):
            bucket = dims[key].setdefault(group, {"docs": 0, "chunks": 0})
            bucket["docs"] += 1
            bucket["chunks"] += n

    labels = {"folder": "按文件夹", "type": "按文件类型", "status": "按索引状态"}
    wanted = list(labels) if (group_by or "all") == "all" else [group_by]
    lines = [f"知识库文档统计：共 {total} 个文档，{chunks} 个分块。"]
    for key in wanted:
        if key not in dims:
            continue
        items = "；".join(
            f"{k} {v['docs']} 篇 / {v['chunks']} 分块" for k, v in
            sorted(dims[key].items(), key=lambda x: (-x[1]["docs"], x[0]))
        )
        lines.append(f"{labels[key]}：{items}" if items else f"{labels[key]}：无")
    if len(lines) == 1:
        lines.append("（group_by 仅支持 all / folder / type / status）")
    return "\n".join(lines)


# ---------------- v1.20.1：知识库文档清单（列举型诉求） ----------------

def format_doc_list(rows: list[dict], visible: list[str] | None = None,
                    kb_id: int | None = None, limit: int = 50) -> str:
    """渲染文档清单（纯函数，便于用例）：先权限过滤，再按库分组。

    rows: [{kb_id, kb_name, source, chunks}]；visible=None 表示全可见（admin），
    否则仅保留 source 在授权集合内的文档（employee 口径）。
    """
    if kb_id:
        rows = [r for r in rows if int(r["kb_id"]) == int(kb_id)]
    if visible is not None:
        allowed = set(visible)
        rows = [r for r in rows if r["source"] in allowed]
    if not rows:
        return ("当前账号暂无可见文档；如需授权请联系管理员。"
                if visible is not None else "知识库暂无文档，请先入库。")
    groups: dict[tuple[int, str], list[dict]] = {}
    for r in rows:
        groups.setdefault((int(r["kb_id"]), r["kb_name"]), []).append(r)
    lines = [f"知识库收录文档：共 {len(rows)} 篇。"]
    shown = 0
    for (_, name), items in sorted(groups.items(), key=lambda x: x[0][0]):
        if shown >= limit:
            break
        items.sort(key=lambda r: r["source"])
        lines.append(f"【{name}】{len(items)} 篇")
        for r in items[:limit - shown]:
            lines.append(f"- {r['source']}（{r['chunks']} 分块）")
            shown += 1
    if shown < len(rows):
        lines.append(f"…（其余 {len(rows) - shown} 篇已省略）")
    return "\n".join(lines)


def _kb_list_rows(kb_rows: list[dict] | None = None, *, cfg=None) -> list[dict]:
    """逐库读取向量库来源清单（v1.20.1）。

    kb_rows=None → 读取全部已启用知识库（无注册表时回退默认 collection）；
    显式传 [] → 表示本次请求范围为空，返回空清单（不越权回退全量）。
    """
    from config import get_embedder, load_config
    from db import list_kbs
    from document.indexer import list_sources

    if cfg is None:
        cfg = load_config()
    if kb_rows is None:
        kb_rows = list_kbs(cfg.db_path_abs, enabled_only=True)
        if not kb_rows:
            kb_rows = [{"id": 0, "name": "默认知识库",
                        "collection_name": cfg.collection_name}]
    if not kb_rows:
        return []
    embedder = get_embedder(cfg)
    out = []
    for kb in kb_rows:
        try:
            sources = list_sources(kb["collection_name"], cfg.persist_dir_abs,
                                   embedder)
        except Exception as e:  # noqa: BLE001 —— 单库异常不影响其余库
            logger.warning("文档清单读取失败（%s）：%s", kb.get("name"), e)
            continue
        for r in sources:
            out.append({
                "kb_id": int(kb.get("id") or 0),
                "kb_name": kb.get("name") or "默认知识库",
                "source": r["source"],
                "chunks": int(r.get("chunks") or 0),
            })
    return out


@tool
def list_docs(kb_id: int = 0) -> str:
    """列出知识库收录的文档清单（按知识库分组，含分块数）。

    Args:
        kb_id: 可选知识库 id；0（默认）表示全部已启用知识库
    """
    try:
        rows = _kb_list_rows()
    except Exception as e:  # noqa: BLE001 —— 向量库不可用降级提示
        logger.warning("文档清单失败（降级提示）：%s", e)
        return f"文档清单读取失败：{e}"
    return format_doc_list(rows, None, kb_id or None)


def build_list_docs_tool(kb_rows: list[dict] | None,
                         visible: list[str] | None, *, cfg=None) -> BaseTool:
    """按请求上下文生成受限的文档清单工具（v1.20.1，graph 装载时替换注册表版本）。"""
    from langchain_core.tools import StructuredTool

    def _run(kb_id: int = 0) -> str:
        rows = _kb_list_rows(kb_rows, cfg=cfg)
        return format_doc_list(rows, visible, kb_id or None)

    return StructuredTool.from_function(
        func=_run,
        name="list_docs",
        description=("列出知识库收录的文档清单（按知识库分组，含分块数）；"
                     "kb_id 可选，0 表示全部已启用知识库。"),
    )


# ---------------- v1.9.5 Text2SQL：只读 SQL 查询 ----------------
# 四层安全闸：① 只读连接（SQLite mode=ro，写操作由引擎直接拒绝）；
# ② 语句白名单（仅单条 SELECT/WITH，禁多语句 / 注释 / DDL / DML）；
# ③ 表白名单（只允许查询下列业务表与表清单，其他库/系统表不可见）；
# ④ 敏感列脱敏（结果集中 password / api_key / token 等列不输出）。
_SQL_ALLOWED_TABLES = (
    "user", "doc_visibility", "session", "qa_record", "folder", "doc_meta",
    "chunk", "ingest_task", "memory", "wiki_page", "wiki_edge",
    "agent", "model_config", "sqlite_master",
)
_SQL_WRITE_WORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|"
    r"PRAGMA|VACUUM|TRUNCATE|EXEC|GRANT|REVOKE)\b", re.IGNORECASE)
_SQL_SENSITIVE = re.compile(
    r"(password|passwd|api_key|secret|token)", re.IGNORECASE)
_SQL_TABLE_REF = re.compile(
    r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_.]*)", re.IGNORECASE)


def _sqlite_ro_uri(db_path: str) -> str:
    """SQLite 只读 URI（Windows/POSIX 通用，写操作由引擎拒绝）。"""
    from pathlib import Path as _Path
    posix = _Path(db_path).resolve().as_posix()
    return f"file:///{posix.lstrip('/')}?mode=ro"


def _sql_table_hint() -> str:
    return "、".join(t for t in _SQL_ALLOWED_TABLES if t != "sqlite_master")


def _validate_readonly_sql(sql: str) -> str | None:
    """只读 SQL 预校验（返回错误文案；None = 通过）。"""
    text = (sql or "").strip()
    if not text:
        return "SQL 为空"
    if len(text) > 2000:
        return "SQL 过长（上限 2000 字符）"
    body = text.rstrip(";").strip()
    if ";" in body:
        return "不允许多条语句"
    if "--" in body or "/*" in body or "*/" in body:
        return "不允许 SQL 注释"
    if not re.match(r"^(SELECT|WITH)\b", body, re.IGNORECASE):
        return "仅允许 SELECT / WITH 查询"
    bad_word = _SQL_WRITE_WORDS.search(body)
    if bad_word:
        return f"包含禁止的写操作关键字：{bad_word.group(1).upper()}"
    refs = {m.group(1).split(".")[-1].lower()
            for m in _SQL_TABLE_REF.finditer(body)}
    if re.search(r"\bFROM\b", body, re.IGNORECASE) and not refs:
        return "无法解析查询表名"
    bad_tables = sorted(r for r in refs if r not in _SQL_ALLOWED_TABLES)
    if bad_tables:
        return f"表不在白名单：{'、'.join(bad_tables)}"
    if _SQL_SENSITIVE.search(body):
        return "不允许直接引用敏感列（password / api_key / token 等）"
    return None


@tool
def query_db(sql: str) -> str:
    """执行只读 SQL 查询企业数据库（SQLite；仅 SELECT/WITH，自动补 LIMIT 100）。

    可查表：user(id,username,role,created_at)、doc_meta(source,folder_id,status,
    chunk_count,created_at)、chunk(doc_source,chunk_index,content,section)、
    folder(id,name,parent_id)、session(id,user_id,title,created_at,updated_at)、
    qa_record(session_id,question,answer,refused,created_at)、agent(name,mode,
    agent_type)、model_config(name,provider,model_name)、memory、wiki_page、
    wiki_edge、ingest_task、doc_visibility；sqlite_master 可用来列现有表名。
    禁止写操作 / 多语句 / 注释 / 敏感列。

    Args:
        sql: 单条 SELECT 查询语句
    """
    import sqlite3
    from pathlib import Path as _Path

    err = _validate_readonly_sql(sql)
    if err:
        return f"SQL 未执行（安全校验）：{err}。可查表：{_sql_table_hint()}。"
    db_path = _doc_stats_db_path()
    if not _Path(db_path).exists():
        return "数据库文件不存在，无法执行查询。"
    stmt = sql.strip().rstrip(";").strip()
    if not re.search(r"\bLIMIT\b", stmt, re.IGNORECASE):
        stmt += " LIMIT 100"
    try:
        conn = sqlite3.connect(_sqlite_ro_uri(db_path), uri=True)
    except sqlite3.Error as e:
        logger.warning("只读查询连接失败（降级提示）：%s", e)
        return f"数据库连接失败：{e}"
    try:
        cur = conn.execute(stmt)
        cols = [d[0] for d in (cur.description or [])]
        visible = [(i, c) for i, c in enumerate(cols)
                   if not _SQL_SENSITIVE.search(c)]
        rows = cur.fetchmany(101)
    except sqlite3.Error as e:
        logger.warning("只读查询失败（降级提示）：%s", e)
        return f"SQL 执行失败：{e}。可查表：{_sql_table_hint()}。"
    finally:
        conn.close()

    if not visible:
        return "查询成功，但结果列均为敏感字段，已按安全策略隐藏。"
    truncated = len(rows) > 100
    lines = [f"查询结果：{min(len(rows), 100)} 行"
             + ("（已截断，最多展示 100 行）" if truncated else "")]
    lines.append(" | ".join(c for _, c in visible))
    for r in rows[:100]:
        lines.append(" | ".join(
            "NULL" if r[i] is None else str(r[i])[:200] for i, _ in visible))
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


def _resolve_search_provider() -> tuple[str, str] | None:
    """联网搜索密钥解析（v1.13.0 提供商优先级链，对齐 WeKnora web-search-providers）。

    1. DB 默认行（enabled + api_key 非空，集成中心配置）→ (key, base_url)；
    2. 兜底 `.env` / 环境变量 TAVILY_API_KEY（向后兼容）→ (key, 官方地址)；
    两者皆无 → None（调用方给可读提示）。DB 读取失败视同无默认行。
    """
    key = os.getenv("TAVILY_API_KEY", "").strip()
    fallback = (key, "https://api.tavily.com") if key else None
    try:
        from config import load_config
        from db import get_default_search_provider
        cfg = load_config(offline=False)
        row = get_default_search_provider(cfg.db_path_abs)
        if row and (row.get("api_key") or "").strip():
            return (row["api_key"].strip(), row.get("base_url") or "https://api.tavily.com")
    except Exception as e:  # noqa: BLE001 —— DB 不可达时回退 env
        logger.warning("读取搜索提供商配置失败，回退 env：%s", e)
    return fallback


# v1.19.0：时效类问法识别——命中即对 Tavily 启用 news 主题 + 时间窗
_RECENCY_QUERY_RE = re.compile(
    r"(今天|今日|最新|最近|现在|实时|比分|战报|赛果|结果|新闻|资讯|直播|赛事)"
)


# v1.19.1：时效召回强化：
# - 凌晨结束的赛事，中文战报稿滞后几小时才上索引，宏观问法（如「今天赛事结果」）
#   召回的多为前瞻/抽签/旧文。对无结果锚词的问法补「赛果 比分 战报」锚记，
#   让新闻排序倾向已完赛报道而非赛程预测；
# - 前瞻稿（「开赛/赛程公布/前瞻预测」）SEO 权重高，占满 news 贴空，用
#   exclude_terms 将其从结果集里排除；
# - 对 LLM 注入时间戳说明：同一窗口内同时存在「已完赛战报」与「赛事官网 0:0
#   未开赛壳页」两类快照，此前「未开赛」误判的根源即把壳页当成了现实结果。
# v1.23.1：赛果类话题识别——锚词「赛果 比分 战报」只为赛事问法服务；
# 天气/新闻等一般时效问法（如「今天重庆天气怎么样」）被锚词锚到体育新闻
# 属误伤（qa_record id=365 取证），故只有命中本式才追加锚词与赛果排除词。
_SCORE_TOPIC_RE = re.compile(
    r"(赛果|比分|战报|联赛|杯赛|锦标赛|小组赛|淘汰赛|决赛|半决赛|瑞士轮|"
    r"赛事|比赛|对阵|球队|电竞|S赛|世界杯|NBA|英超|西甲|中超)"
)


def _is_score_topic(query: str) -> bool:
    """赛果类话题判定（纯函数、离线可测）：命中才做赛果锚词增强。"""
    return bool(_SCORE_TOPIC_RE.search(query or ""))


def _expand_recency_query(query: str) -> str:
    if not _is_score_topic(query):
        return query  # v1.23.1：非赛果话题不追加锚词
    if re.search(r"(赛果|比分|战报|结果)", query):
        return query
    return query + " 赛果 比分 战报"


def _inject_recency_hint(lines: list[str]) -> list[str]:
    hint = (
        "【时效说明】以下是近 2 天的新闻与战报结果。注意：由搜索引擎索引进度,"
        "本列表可能覆盖多个日历日的比赛结果——请优先汇报索引中最新的那一天的"
        "完赛结果并注明日期（例如「瑞士轮第三日赛果」「10月26日比赛结果」）；"
        "单独一个日历日不在本索引列表中的结果不要报。遇到「赛事官网」「赛程表」"
        "类的「0:0」快照，那只是未开赛时的站位快照，不代表最终现实结果。"
    )
    return [hint] + lines





@tool
def web_search(query: str) -> str:
    """联网搜索最新信息（网络搜索工具，密钥来自集成中心默认提供商或 TAVILY_API_KEY）。"""
    resolved = _resolve_search_provider()
    if resolved is None:
        return ("网络搜索未启用：集成中心未配置联网搜索提供商，"
                "服务端也未配置 TAVILY_API_KEY。请在「集成中心 → 联网搜索」新增提供商。")
    key, base_url = resolved
    import json as _json
    import urllib.request

    # v1.9.2：日期口语写法先规范化，再送 Tavily（召回口径修复）
    query = normalize_web_query(query)
    # v1.9.3：basic/5 召回的是赛程前瞻稿，answer 里只有对阵没有结果（实测
    # 「四队全败」的比分完全不在结果集内）；advanced/8 能召回战报稿，且
    # Tavily 自生成的 answer 会给出完整赛果（AL lost to KC、BLG to MKOI…）。
    # v1.19.0：时效类问法启用 news 主题 + 近 2 天窗口——赛事官网是 JS 渲染站，
    # 爬虫只能拿到「0:0 未开赛」赛程壳快照，前瞻稿 SEO 权重又高，不加时间窗时
    # 凌晨刚发布的战报会被挤出结果集（实测 S16 瑞士轮 10/27 凌晨赛果召回修复）。
    recency = bool(_RECENCY_QUERY_RE.search(query))
    if recency:
        query = _expand_recency_query(query)
    body: dict = {
        "api_key": key, "query": query,
        # v1.19.0：时效问法提到 12 条——瑞士轮多场同日凌晨结束，8 条会被
        # 前瞻/抽签稿占满，单场 BO1 战报（如 CFO 0-1 T1）挤不进结果集
        "max_results": 12 if recency else 8,
        "search_depth": "advanced", "include_answer": True,
    }
    if recency:
        body["topic"] = "news"
        body["days"] = 2
        # v1.19.1：前瞻/赛程/抽签稿 SEO 权重高且从未包含完赛结果，
        # 直接按终端词过滤，为战报腾位；不动稳定召回路径
        # v1.23.1：赛果排除词是赛果语境专用——非赛果话题（天气/新闻等）
        # 只排除前瞻/预测，不再排除「对阵公布/抽签结果/赛程公布」
        body["exclude_terms"] = (
            ["前瞻", "预测", "对阵公布", "抽签结果", "赛程公布"]
            if _is_score_topic(query)
            else ["前瞻", "预测"]
        )
    payload = _json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/search", data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001 —— 网络故障降级为文本提示
        logger.warning("网络搜索失败（降级提示）：%s", e)
        return f"网络搜索请求失败：{e}"
    # v1.20.4：提示词组装前剔除错误页/黑名单/死链，保证结果编号连续，
    # 正文 [n] ↔ web_sources ↔ 引用卡不错位（取证与口径见 guard/web_sources.py）
    from config import load_config
    from guard.web_sources import WEB_NO_SOURCE_MESSAGE, filter_web_results

    cfg = load_config(offline=False)
    raw_results = list(data.get("results") or [])
    if cfg.web_source_filter_enabled and raw_results:
        kept, rejected = filter_web_results(
            raw_results,
            blocked_domains=cfg.web_source_blocked_domains,
            check_urls=cfg.web_url_check_enabled,
            timeout=cfg.web_url_check_timeout,
            workers=cfg.web_url_check_workers,
            dead_status_codes=cfg.web_dead_status_codes,
        )
        if rejected:
            logger.info(
                "联网来源过滤：保留 %d / 剔除 %d（%s）",
                len(kept), len(rejected),
                "; ".join(f"{u or '<空>'}={why}" for u, why in rejected[:6]),
            )
        raw_results = kept
    if raw_results == [] and (data.get("results") or []):
        # 全部候选都被判为失效/错误页：显式降级，不把死链写进引用
        return WEB_NO_SOURCE_MESSAGE

    lines: list[str] = []
    if recency and _is_score_topic(query):
        # v1.23.1：赛果时效提示只对赛果话题注入（天气/新闻不需要「完赛
        # 优先、0:0 壳页」口径）
        lines = _inject_recency_hint(lines)
    if data.get("answer"):
        # 摘要已整合多来源、信息密度最高（含逐场结果），单独标注让模型优先采用
        lines.append(f"【联网搜索摘要（多来源整合）】{data['answer']}")
    for i, r in enumerate(raw_results, 1):
        lines.append(
            f"{i}. {r.get('title', '')}（{r.get('url', '')}）\n"
            f"   {(r.get('content') or '')[:1000]}"
        )
    return "\n".join(lines) or "网络搜索没有返回结果。"


# ---------------- v1.23.3 工具完整性补齐：日期运算 / 汇率 / 单位换算 ----------------

_DATE_INPUT_RE = re.compile(r"(\d{4})[-/年.]?(\d{1,2})[-/月.]?(\d{1,2})日?")
_WEEKDAY_NAMES = "一二三四五六日"


def _parse_date(date: str) -> datetime:
    """解析 YYYY-MM-DD / YYYYMMDD / YYYY年M月D日；非法抛 ValueError。"""
    s = (date or "").strip()
    if not s:
        raise ValueError("日期为空")
    m = _DATE_INPUT_RE.search(s)
    if not m:
        raise ValueError(f"无法解析日期「{date}」（支持 YYYY-MM-DD / YYYYMMDD / YYYY年M月D日）")
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return datetime(y, mo, d)  # 越界抛 ValueError，由调用方捕获


@tool
def date_calc(op: str, date: str = "", days: int = 0) -> str:
    """日期运算：op=today（今天）/ diff（相差天数，需 date）/ add（加 days 天，需 date）/ weekday（星期几，需 date）。"""
    op = (op or "").strip().lower()
    if op == "today":
        now = datetime.now()
        return now.strftime(f"%Y-%m-%d 星期{_WEEKDAY_NAMES[now.weekday()]}")
    try:
        base = _parse_date(date)
    except ValueError as e:
        return str(e)
    if op == "weekday":
        return f"{base.strftime('%Y-%m-%d')} 是星期{_WEEKDAY_NAMES[base.weekday()]}"
    if op == "diff":
        delta = base - datetime.now()
        return f"{base.strftime('%Y-%m-%d')} 距今相差 {delta.days} 天。"
    if op == "add":
        target = base.toordinal() + int(days)
        t = datetime.fromordinal(target)
        return (f"{base.strftime('%Y-%m-%d')} 加 {days} 天是 "
                f"{t.strftime('%Y-%m-%d')} 星期{_WEEKDAY_NAMES[t.weekday()]}。")
    return f"不支持的操作「{op}」，可用：today / diff / add / weekday。"


@tool
def exchange_rate(base: str = "USD", target: str = "CNY", amount: float = 1.0) -> str:
    """查询实时汇率并换算（open.er-api.com 免费接口，每日更新，支持 160+ 币种代码如 USD/CNY/EUR/JPY/HKP）。"""
    import json as _json
    import urllib.request

    base = (base or "USD").strip().upper()
    target = (target or "CNY").strip().upper()
    url = f"https://open.er-api.com/v6/latest/{base}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = _json.loads(resp.read().decode("utf-8"))
        if data.get("result") != "success":
            return f"汇率服务返回异常：{data.get('error-type', 'unknown')}"
        rate = (data.get("rates") or {}).get(target)
        if rate is None:
            supported = "、".join(sorted((data.get("rates") or {}).keys())[:20])
            return f"不支持的币种「{target}」（基准 {base}）。常见币种：{supported}…"
        value = float(amount) * rate
        return (f"{amount:g} {base} = {value:.4f} {target}"
                f"（1 {base} = {rate:.4f} {target}，"
                f"数据更新于 {data.get('time_last_update_utc', '')}，来源 exchangerate-api.com）。")
    except Exception as e:  # noqa: BLE001 —— 汇率失败如实报错，不编数不降级演示
        logger.warning("汇率查询失败：%s", e)
        return f"汇率查询失败：{e}。请稍后重试。"


# 单位换算表（纯离线）：值均为「1 单位 = 多少基准单位」
_UNIT_FAMILIES: dict[str, dict[str, float]] = {
    "长度": {"毫米": 0.001, "厘米": 0.01, "米": 1.0, "千米": 1000.0, "公里": 1000.0,
             "英寸": 0.0254, "英尺": 0.3048, "英里": 1609.344, "里": 500.0},
    "重量": {"毫克": 1e-6, "克": 0.001, "千克": 1.0, "公斤": 1.0, "吨": 1000.0,
             "盎司": 0.0283495, "磅": 0.453592, "斤": 0.5},
    "面积": {"平方米": 1.0, "平方千米": 1e6, "平方公里": 1e6, "公顷": 10000.0, "亩": 666.667},
    "数据": {"B": 1.0, "KB": 1024.0, "MB": 1024.0 ** 2, "GB": 1024.0 ** 3, "TB": 1024.0 ** 4},
}


def _temp_convert(value: float, from_u: str, to_u: str) -> float | None:
    """温度三向公式换算（C/F/K）；非法组合返回 None。"""
    f, t = from_u.upper(), to_u.upper()
    if f == t:
        return value
    c = {"C": value, "F": (value - 32) * 5 / 9, "K": value - 273.15}.get(f)
    if c is None:
        return None
    return {"C": c, "F": c * 9 / 5 + 32, "K": c + 273.15}.get(t)


@tool
def unit_convert(value: float, from_unit: str, to_unit: str) -> str:
    """单位换算：长度（米/公里/英寸/英尺/英里/里…）、重量（公斤/磅/斤/盎司…）、面积（平方米/亩/公顷）、数据（KB/MB/GB）、温度（C/F/K）。"""
    f, t = (from_unit or "").strip(), (to_unit or "").strip()
    if not f or not t:
        return "请提供 from_unit 与 to_unit。"
    # 温度特殊处理（非比例单位，无公共基准）
    if {f.upper(), t.upper()} & {"C", "F", "K"}:
        out = _temp_convert(float(value), f, t)
        if out is None:
            return f"不支持的温度单位组合 {f}→{t}（支持 C / F / K）。"
        return f"{value:g} {f} = {out:g} {t}。"
    for family, table in _UNIT_FAMILIES.items():
        if f in table and t in table:
            out = float(value) * table[f] / table[t]
            return f"{value:g} {f} = {out:g} {t}（{family}）。"
    known = "、".join(sorted({u for tab in _UNIT_FAMILIES.values() for u in tab}))
    return (f"暂不支持 {f}→{t} 的换算。支持的单位：{known}，"
            "温度支持 C / F / K。")


# ---------------- v1.23.4 python_repl 代码执行（沙箱子进程，LLD §6.18） ----------------

PY_SANDBOX_WHITELIST: tuple[str, ...] = (
    "math", "statistics", "datetime", "json", "re", "random", "decimal",
    "fractions", "itertools", "functools", "collections", "string",
    "textwrap", "unicodedata",
)

_PY_BANNED_CALLS: tuple[str, ...] = (
    "open", "eval", "exec", "compile", "__import__", "input", "breakpoint",
)

_PY_BANNED_NAMES: tuple[str, ...] = (
    "os", "sys", "subprocess", "socket", "urllib", "requests", "http",
    "pathlib", "shutil", "glob", "ctypes", "pickle", "threading",
    "multiprocessing", "signal", "builtins",
)

_PY_TIMEOUT_SECONDS = 5
_PY_OUTPUT_LIMIT = 4000


def _static_check(code: str) -> str | None:
    """AST 静态安全闸：违规返回原因，通过返回 None。"""
    import ast

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return f"语法错误：{e}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in PY_SANDBOX_WHITELIST:
                    return (f"不允许导入模块「{alias.name}」。"
                            f"白名单：{'、'.join(PY_SANDBOX_WHITELIST)}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root and root not in PY_SANDBOX_WHITELIST:
                return (f"不允许从模块「{node.module}」导入。"
                        f"白名单：{'、'.join(PY_SANDBOX_WHITELIST)}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in _PY_BANNED_CALLS:
                return f"不允许调用「{node.func.id}()」。"
        elif isinstance(node, ast.Name) and node.id in _PY_BANNED_NAMES:
            return f"代码中不允许出现「{node.id}」（安全限制）。"
        elif (isinstance(node, ast.Attribute)
              and isinstance(node.value, ast.Name)
              and node.value.id in _PY_BANNED_NAMES):
            return f"代码中不允许使用「{node.value.id}」（安全限制）。"
    return None


@tool
def python_repl(code: str) -> str:
    """执行一段 Python 代码并返回 print 输出（沙箱：白名单标准库 math/statistics/json/re/datetime 等，5 秒超时，无文件与网络访问）。"""
    import ast
    import subprocess
    import sys

    code = (code or "").strip()
    if not code:
        return "请提供要执行的 Python 代码。"
    reason = _static_check(code)
    if reason:
        return f"代码被安全检查拒绝：{reason}"
    # 单表达式无 print → 自动补 print（REPL 语义兜底）
    if "print" not in code:
        try:
            ast.parse(code)
            if all(isinstance(n, ast.Expr) for n in ast.parse(code).body):
                code = "\n".join(f"print({ln.strip()})" if ln.strip() else ln
                                 for ln in code.splitlines())
        except SyntaxError:
            pass
    try:
        # -I 隔离模式（无 site-packages 用户路径）；-X utf8 强制子进程 UTF-8 输出
        #（Windows 控制台默认 GBK，中文 print 会乱码；-I 会忽略 PYTHONIOENCODING）
        r = subprocess.run(  # check=False：returncode 由下方分支显式检查
            [sys.executable, "-I", "-X", "utf8", "-c", code],
            capture_output=True, text=True, timeout=_PY_TIMEOUT_SECONDS,
            encoding="utf-8", errors="replace", check=False,
        )
    except subprocess.TimeoutExpired:
        return f"代码执行超时（>{_PY_TIMEOUT_SECONDS} 秒），已终止。"
    except Exception as e:  # noqa: BLE001 —— 执行器故障不阻断主流程
        logger.warning("python_repl 执行器异常：%s", e)
        return f"代码执行环境异常：{e}"
    output = ((r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")).strip()
    if not output:
        return "代码执行完成，但没有输出（请用 print() 打印结果）。"
    if r.returncode != 0:
        tail = "\n".join(output.splitlines()[-5:])
        return f"代码运行出错（exit {r.returncode}）：\n{tail}"
    if len(output) > _PY_OUTPUT_LIMIT:
        output = output[:_PY_OUTPUT_LIMIT] + "\n…（输出过长已截断）"
    return f"【代码执行结果】\n{output}"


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
    "list_docs": list_docs,
    "query_db": query_db,
    "web_search": web_search,
    "date_calc": date_calc,
    "exchange_rate": exchange_rate,
    "unit_convert": unit_convert,
    "python_repl": python_repl,
}

TOOL_CATALOG = [
    {"id": "get_current_time", "name": "当前时间", "desc": "查询日期、时间与星期"},
    {"id": "get_weather", "name": "城市天气", "desc": "查询全国任意省市/区县当前天气（Open-Meteo 实况）"},
    {"id": "query_employee", "name": "员工查询", "desc": "按姓名查部门、职务、分机"},
    {"id": "get_doc_stats", "name": "文档统计",
     "desc": "统计知识库文档数量与分块数（按文件夹 / 类型 / 索引状态）"},
    {"id": "list_docs", "name": "文档清单",
     "desc": "列出知识库收录的文档（按库分组，含分块数；受权限与库范围过滤）"},
    {"id": "query_db", "name": "数据库查询",
     "desc": "执行只读 SQL（SELECT-only + 表白名单 + 自动 LIMIT 100）"},
    {"id": "web_search", "name": "网络搜索", "desc": "联网检索最新资讯（需 TAVILY_API_KEY）"},
    {"id": "date_calc", "name": "日期运算",
     "desc": "今天日期 / 两日期相差天数 / 日期加减天数 / 星期几（离线计算）"},
    {"id": "exchange_rate", "name": "汇率换算",
     "desc": "实时汇率查询与换算（exchangerate-api 免费接口，160+ 币种）"},
    {"id": "unit_convert", "name": "单位换算",
     "desc": "长度 / 重量 / 面积 / 数据大小 / 温度五族单位换算（离线）"},
    {"id": "python_repl", "name": "代码执行",
     "desc": "执行 Python 代码并返回输出（沙箱白名单标准库，5 秒超时，无文件/网络访问）"},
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
    v1.53.0：工具集含 MCP 外接工具（不在 TOOL_REGISTRY）时追加通用动作
    意图判定（_MCP_TOOL_PATTERNS），知识库主体问句除外（应走 kb 路由）。
    """
    if tools is None:
        return any(p.search(question) for p in _TOOL_PATTERNS.values())
    names = {t.name for t in tools}
    if any(p.search(question)
           for name, p in _TOOL_PATTERNS.items() if name in names):
        return True
    if any(t.name not in TOOL_REGISTRY for t in tools):
        return (not _MCP_NO_INTENT.search(question)
                and any(p.search(question) for p in _MCP_TOOL_PATTERNS))
    return False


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
    # 文档清单（v1.20.1）：无参，kb_id 默认 0（全部已启用库）
    if by_name.get("list_docs") and _TOOL_PATTERNS["list_docs"].search(question):
        return by_name["list_docs"], {"kb_id": 0}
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


def expand_mcp_services(db_path: str, servers: list[dict]) -> list[dict]:
    """展开智能体 mcp_servers 中的注册表引用（v1.13.0 集成中心）。

    - 含 `service_id` 的项：读 `mcp_service` 注册表展开为内联形态；
      服务不存在或 enabled=0 → 丢弃并 WARN（停用即生效）；
    - 无 service_id 的旧内联项（v1.8.2 配置）原样保留（向后兼容）。
    """
    if not servers:
        return servers
    from db import get_mcp_service
    out: list[dict] = []
    for s in servers:
        sid = s.get("service_id") if isinstance(s, dict) else None
        if sid is None:
            out.append(s)  # 旧内联配置
            continue
        row = get_mcp_service(db_path, int(sid))
        if row is None:
            logger.warning("MCP 服务注册项不存在（service_id=%s），跳过", sid)
            continue
        if not row.get("enabled"):
            logger.warning("MCP 服务「%s」已在集成中心停用，跳过", row["name"])
            continue
        import json as _json
        try:
            args = _json.loads(row.get("args") or "[]")
            env = _json.loads(row.get("env_vars") or "{}")
        except (_json.JSONDecodeError, TypeError):
            args, env = [], {}
        out.append({
            "name": row["name"],
            "transport": row["transport"],
            "command": row.get("command") or "",
            "args": args,
            "url": row.get("url") or "",
            "env": env,
            "enabled": True,
        })
    return out


def load_mcp_servers(servers: list[dict]) -> list[BaseTool]:
    """按智能体 mcp_servers 配置装载 MCP 工具（v1.8.2，对齐 WeKnora MCP 服务）。

    servers：智能体 mcp_servers 字段（JSON 数组），每项形如
      {"name": "demo", "transport": "stdio", "command": "python",
       "args": ["server.py"], "url": "", "enabled": true}
    - stdio：command + args 拉起本地进程；
    - sse / streamable_http：url 远程接入；
    - v1.13.0：含 service_id 的注册表引用须先经 expand_mcp_services 展开。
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
            conn: dict = {"transport": "stdio", "command": cmd,
                          "args": list(s.get("args") or [])}
            env = s.get("env") or {}
            if env:
                conn["env"] = {k: str(v) for k, v in env.items()}
            conns[name] = conn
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
        # v1.19.2 修复（FR-026 真实现）：原实现整批一次连接，单个服务不可达
        # 会令 get_tools() 整体抛异常 → 全部 MCP 工具降级为空集，健康服务被
        # 无辜牵连。改为逐服务独立连接：失败的服务跳过并 WARN 留痕，其余
        # 服务与本地工具照常装载（多一次建连开销，换取故障隔离）。
        tools: list = []
        failed: list[str] = []
        for name, conn in conns.items():
            try:
                client = MultiServerMCPClient({name: conn})
                tools.extend(await client.get_tools())
            except Exception as e:  # noqa: BLE001 —— 单服务故障跳过，不中断其余
                failed.append(name)
                logger.warning("MCP 服务「%s」连接失败，已跳过：%s", name, e)
        if failed:
            logger.warning("MCP 部分服务不可达已隔离：%s（其余 %d 个工具正常装载）",
                           failed, len(tools))
        return tools

    try:
        tools = asyncio.run(_load())
        logger.info("MCP 服务工具装载：%d 个（%s）", len(tools), list(conns))
        return tools
    except Exception as e:  # noqa: BLE001 —— 兜底：装载器自身异常才降级空集
        logger.warning("MCP 服务装载异常（降级：空工具集）：%s", e)
        return []
