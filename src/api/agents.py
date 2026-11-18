"""智能体路由（v1.8 StageB 创建/管理，v1.8.2 企业级全量配置）。

内置 4 个种子智能体（快速问答/深度推理/知识库问答/数据分析师，db.py
seed_builtin_agents 启动时幂等落库）+ 自定义智能体 CRUD：
GET 全员可读（智能体页与对话内选择器共用数据源）；POST / PATCH /
DELETE 仅 admin；内置行禁止删除（数据层 is_builtin 保护，转 400）、
允许改配置。对话请求按 agent_id 取行注入 prompt 并收窄 bindings 检索
范围（agent/graph.py build_graph）。

v1.8.2 对齐 WeKnora「创建智能体」全部分区：
- 基础：基本信息（运行模式/类型/名称/描述/长期记忆）/ 提示词 /
  模型配置（专属模型 + 采样参数）/ 多轮对话（历史轮数）/ 问题推荐
- 知识检索：知识库（开关 + 绑定文档）/ 网络搜索（开关）
- 能力扩展：附件上传 / 工具配置 / MCP 服务 / 技能
所有字段均落库并由对话链路真实消费（不只存储不生效）。
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.deps import get_cfg, get_current_user, require_admin
from db import (
    create_agent,
    delete_agent,
    get_agent,
    get_model_config,
    init_db,
    list_agents,
    seed_builtin_agents,
    update_agent,
)

router = APIRouter()

# 基础字段（创建必填 name；其余有默认值）
_BASIC_KEYS = ("name", "description", "icon", "prompt", "bindings")
# v1.8.2 配置字段（走 update_agent(config=...)）
_CONFIG_KEYS = ("mode", "agent_type", "model_config_id", "temperature",
                "top_p", "max_tokens", "history_rounds", "welcome_message",
                "recommended_questions", "kb_enabled", "strict_kb", "web_search",
                "attachment_enabled", "tools", "mcp_servers", "skills",
                "long_term_memory", "enabled", "sort_order")
# 数据库 NOT NULL 配置列：PATCH 显式传 null 时拒绝（否则 SQLite 约束 500）
_NON_NULL_KEYS = {"mode", "agent_type", "history_rounds", "welcome_message",
                  "recommended_questions", "kb_enabled", "strict_kb",
                  "web_search", "attachment_enabled", "tools", "mcp_servers",
                  "skills", "long_term_memory", "enabled", "sort_order"}

# ===== v1.11.0 智能体类型预设（对齐 WeKnora agent_type_presets）=====
# 只播种创建/编辑表单：config 键 ⊆ _CONFIG_KEYS（测试断言防漂移）。
# WeKnora 的 kb_filter 不适配单 collection 架构，范围限定走 bindings。
AGENT_TYPE_PRESETS: list[dict] = [
    {
        "id": "fast-qa", "name": "快速问答",
        "desc": "单轮直答知识库检索，秒级返回，适合高频简单咨询",
        "config": {"mode": "fast", "agent_type": "rag", "kb_enabled": True,
                   "strict_kb": False, "web_search": False, "temperature": 0.7,
                   "max_tokens": 512, "history_rounds": 4},
    },
    {
        "id": "deep-reasoning", "name": "深度推理",
        "desc": "先库后网 + 多步推理脚手架，适合复杂分析与对比类问题",
        "config": {"mode": "reasoning", "agent_type": "hybrid", "kb_enabled": True,
                   "strict_kb": False, "web_search": True, "temperature": 0.7,
                   "max_tokens": 2048, "history_rounds": 6},
    },
    {
        "id": "strict-kb", "name": "严格知识库",
        "desc": "只依据企业知识库作答，未达阈值直接拒答（合规场景）",
        "config": {"mode": "reasoning", "agent_type": "rag", "kb_enabled": True,
                   "strict_kb": True, "web_search": False, "max_tokens": 1024,
                   "history_rounds": 6},
    },
    {
        "id": "data-analyst", "name": "数据分析师",
        "desc": "文档统计 + 只读 SQL 真实取数，适合知识库盘点与数据问询",
        "config": {"mode": "reasoning", "agent_type": "rag", "kb_enabled": True,
                   "strict_kb": False, "web_search": False, "temperature": 0.1,
                   "max_tokens": 2048, "history_rounds": 6,
                   "tools": ["get_doc_stats", "query_db"]},
    },
    {
        "id": "web-assistant", "name": "联网助手",
        "desc": "跳过知识库直接联网检索，适合资讯 / 行情 / 时效类问题",
        "config": {"mode": "fast", "agent_type": "web", "kb_enabled": False,
                   "strict_kb": False, "web_search": True, "max_tokens": 1024,
                   "history_rounds": 4},
    },
]


class McpServerBody(BaseModel):
    """MCP 服务项（对齐 WeKnora：stdio 启动命令或远程 URL）。

    v1.13.0：支持注册表引用形态 `{service_id}`（集成中心配置，运行时
    expand_mcp_services 展开）；旧内联形态（name/transport/command…）兼容保留。
    """

    service_id: int | None = None      # 注册表引用（集成中心）
    name: str = ""
    transport: Literal["stdio", "sse", "streamable_http", "http"] = "stdio"
    command: str = ""                 # stdio：可执行命令（如 python）
    args: list[str] = []              # stdio：启动参数
    url: str = ""                     # sse / streamable_http：服务地址
    enabled: bool = True


class AgentConfigBody(BaseModel):
    """智能体企业级配置（v1.8.2）：默认值即「开箱可用」的 RAG 问答形态。"""

    # —— 基本信息 ——
    mode: Literal["fast", "reasoning"] = "fast"          # 运行模式
    agent_type: Literal["rag", "web", "hybrid"] = "rag"  # 智能体类型
    # —— 模型配置 ——
    model_config_id: int | None = None   # None = 跟随全局默认
    temperature: float | None = Field(None, ge=0, le=2)
    top_p: float | None = Field(None, gt=0, le=1)
    max_tokens: int | None = Field(None, ge=1, le=32768)
    # —— 多轮对话 ——
    history_rounds: int = Field(6, ge=0, le=20)
    # —— 问题推荐 ——
    welcome_message: str = ""
    recommended_questions: list[str] = []
    # —— 知识检索 ——
    kb_enabled: bool = True
    strict_kb: bool = False     # 严格库模式：未命中直接拒答，不做通用知识兜底
    web_search: bool = False
    # —— 能力扩展 ——
    attachment_enabled: bool = True
    tools: list[str] = []
    mcp_servers: list[McpServerBody] = []
    skills: list[str] = []
    # —— 基础信息（长期记忆）——
    long_term_memory: bool = True
    enabled: bool = True
    sort_order: int = 0


class AgentBody(AgentConfigBody):
    """创建智能体请求：基础字段 + 全量配置。"""

    name: str
    description: str = ""
    icon: str = "bot"
    prompt: str = ""
    bindings: list[str] = []


class AgentPatchBody(AgentConfigBody):
    """更新请求：全字段可选，未传字段不覆盖（PATCH 语义）。"""

    name: str | None = None
    description: str | None = None
    icon: str | None = None
    prompt: str | None = None
    bindings: list[str] | None = None
    mode: Literal["fast", "reasoning"] | None = None
    agent_type: Literal["rag", "web", "hybrid"] | None = None
    history_rounds: int | None = Field(None, ge=0, le=20)
    welcome_message: str | None = None
    recommended_questions: list[str] | None = None
    kb_enabled: bool | None = None
    strict_kb: bool | None = None
    web_search: bool | None = None
    attachment_enabled: bool | None = None
    tools: list[str] | None = None
    mcp_servers: list[McpServerBody] | None = None
    skills: list[str] | None = None
    long_term_memory: bool | None = None
    enabled: bool | None = None
    sort_order: int | None = None


def _validate_config(cfg, data: dict, current: dict | None = None) -> None:
    """配置校验（v1.8.2）：模型配置存在性 / 工具与技能 id 合法性。

    400 直接返回可读原因——避免前端勾了不存在的工具却「静默无效」。
    v1.8.4：类型与网络搜索联动校验。PATCH 时用 current（库中现值）合并
    生效值再判定，避免「只改 web_search=false」绕过校验。
    """
    effective = {**(current or {}), **data}
    agent_type = effective.get("agent_type")
    if agent_type in ("web", "hybrid") and not effective.get("web_search"):
        raise HTTPException(
            400,
            "智能体类型为「全网搜索 / 混合检索」时必须启用网络搜索"
            "（web_search=true），否则混合检索行为等同知识库问答、全网搜索无法检索",
        )
    mid = data.get("model_config_id")
    if mid is not None and get_model_config(cfg.db_path_abs, mid) is None:
        raise HTTPException(400, "模型配置不存在")
    from agent.skills import list_all_skills
    from agent.tools import TOOL_REGISTRY

    bad_tools = [t for t in (data.get("tools") or []) if t not in TOOL_REGISTRY]
    if bad_tools:
        raise HTTPException(400, f"未知工具：{'、'.join(bad_tools)}")
    known_skills = {s["id"] for s in list_all_skills(cfg.db_path_abs)}
    bad_skills = [s for s in (data.get("skills") or []) if s not in known_skills]
    if bad_skills:
        raise HTTPException(400, f"未知技能：{'、'.join(bad_skills)}")
    for s in data.get("mcp_servers") or []:
        item = s if isinstance(s, dict) else s.model_dump()
        # v1.13.0：注册表引用形态（{service_id}）→ 校验服务存在且启用；
        # 旧内联形态（v1.8.2）维持原校验
        sid = item.get("service_id")
        if sid is not None:
            from db import get_mcp_service
            svc = get_mcp_service(cfg.db_path_abs, int(sid))
            if svc is None:
                raise HTTPException(400, f"MCP 服务不存在（service_id={sid}）")
            continue
        transport = item.get("transport") or "stdio"
        if transport == "stdio" and not (item.get("command") or "").strip():
            raise HTTPException(400, "MCP 服务（stdio）必须填写启动命令")
        if transport != "stdio" and not (item.get("url") or "").strip():
            raise HTTPException(400, "MCP 服务（远程）必须填写 URL")


@router.get("/catalog")
def catalog(user: dict = Depends(get_current_user)):
    """能力目录（v1.8.2）：前端配置面板的数据源，与后端注册表同源。"""
    from agent.skills import list_all_skills
    from agent.tools import TOOL_CATALOG

    cfg = get_cfg()
    return {
        "modes": [
            {"id": "fast", "name": "快速问答", "desc": "单轮直答，秒级返回"},
            {"id": "reasoning", "name": "智能推理", "desc": "多步思考，深度分析复杂问题"},
        ],
        "agent_types": [
            {"id": "rag", "name": "知识库问答",
             "desc": "基于文档分块的检索式问答，适合未启用 Wiki 的文档 / FAQ 知识库"},
            {"id": "web", "name": "全网搜索",
             "desc": "跳过知识库，直接联网检索最新信息（需配置 TAVILY_API_KEY）"},
            {"id": "hybrid", "name": "混合检索",
             "desc": "先查知识库，未命中时自动转全网搜索"},
        ],
        "tools": TOOL_CATALOG,
        "skills": list_all_skills(cfg.db_path_abs),
        "mcp_transports": ["stdio", "sse", "streamable_http"],
    }


@router.get("/type-presets")
def type_presets(user: dict = Depends(get_current_user)):
    """智能体类型预设（v1.11.0，对齐 WeKnora agent_type_presets + GET /agents/type-presets）。

    前端新建/编辑智能体时「从预设填充」：config 键全部是 POST /api/agents
    已有字段（只播种表单，不引入第二套校验路径；测试断言键 ⊆ _CONFIG_KEYS
    防漂移）。WeKnora 的 kb_filter（按知识库能力过滤可选库）不适配本项目
    单 collection 架构，限定知识范围由 bindings 承担——见 roadmap §2.4。
    """
    return {"presets": AGENT_TYPE_PRESETS}


@router.get("")
def list_all(user: dict = Depends(get_current_user)):
    """智能体列表（内置在前）：智能体页与对话内选择器共用数据源。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)  # 老库兼容：agent 表可能尚未建（幂等）
    seed_builtin_agents(cfg.db_path_abs)  # 幂等：保证空库/升级后也有内置行
    return list_agents(cfg.db_path_abs)


@router.post("")
def create(body: AgentBody, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    if not body.name.strip():
        raise HTTPException(400, "name 不能为空")
    data = body.model_dump()
    _validate_config(cfg, data)
    row = create_agent(
        cfg.db_path_abs, name=body.name.strip(),
        description=body.description.strip(), icon=body.icon,
        prompt=body.prompt, bindings=body.bindings, creator_id=user["id"],
    )
    # 全量配置走同一写入路径（update_agent 白名单），esp. 新列默认值
    update_agent(cfg.db_path_abs, row["id"],
                 config={k: data[k] for k in _CONFIG_KEYS})
    return get_agent(cfg.db_path_abs, row["id"])


@router.patch("/{agent_id}")
def patch(agent_id: int, body: AgentPatchBody,
          user: dict = Depends(require_admin)):
    """更新智能体：未传字段保持原值；内置行允许改（可编辑不可删）。"""
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    existing = get_agent(cfg.db_path_abs, agent_id)
    if existing is None:
        raise HTTPException(404, "智能体不存在")
    data = body.model_dump(exclude_unset=True)
    if "name" in data and not (data["name"] or "").strip():
        raise HTTPException(400, "name 不能为空")
    null_keys = [k for k in _NON_NULL_KEYS if k in data and data[k] is None]
    if null_keys:
        raise HTTPException(400, f"字段不可置空：{'、'.join(null_keys)}")
    _validate_config(cfg, data, current=existing)
    basic = {k: data[k] for k in _BASIC_KEYS if k in data}
    if "name" in basic:
        basic["name"] = basic["name"].strip()
    config = {k: data[k] for k in _CONFIG_KEYS if k in data}
    if not update_agent(cfg.db_path_abs, agent_id, config=config, **basic):
        raise HTTPException(400, "没有可更新的字段")
    return get_agent(cfg.db_path_abs, agent_id)


@router.delete("/{agent_id}")
def remove(agent_id: int, user: dict = Depends(require_admin)):
    cfg = get_cfg()
    init_db(cfg.db_path_abs)
    row = get_agent(cfg.db_path_abs, agent_id)
    if row is None:
        raise HTTPException(404, "智能体不存在")
    if row["is_builtin"]:
        raise HTTPException(400, "内置智能体不可删除")
    delete_agent(cfg.db_path_abs, agent_id)
    return {"deleted": True}
