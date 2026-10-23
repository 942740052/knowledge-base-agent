"""工具注册表路由（v1.6 新增，对齐 WeKnora「MCP 服务」）。

`GET /api/tools`：返回工具注册状态（本地演示工具 + MCP 服务）。
只读展示，不改运行时；工具装载逻辑见 agent/tools.py 与 agent/graph.py。
"""

from fastapi import APIRouter, Depends

from agent.skills import SKILLS
from agent.tools import get_local_tools
from api.deps import get_cfg, get_current_user

router = APIRouter()


@router.get("")
def tool_registry(user: dict = Depends(get_current_user)):
    cfg = get_cfg()
    local_enabled = bool(cfg.tools_enabled)
    mcp_enabled = bool(cfg.tools_enabled and cfg.mcp_command)
    groups = [
        {
            "key": "local",
            "name": "本地演示工具",
            "desc": "时间 / 天气 / 员工查询，静态数据离线可测（agent/tools.py 注册）",
            "enabled": local_enabled,
            "tools": [
                {"name": t.name, "desc": (t.description or "").split("（")[0].strip()}
                for t in (get_local_tools() if local_enabled else [])
            ],
        },
        {
            "key": "mcp",
            "name": "MCP Server",
            "desc": (
                f"stdio 拉起外部 Server：{cfg.mcp_command}（连接失败自动降级为本地工具兜底）"
                if mcp_enabled
                else "未配置 MCP 启动命令（config.mcp_command 为空），仅本地工具可用"
            ),
            "enabled": mcp_enabled,
            "tools": [],
        },
        # 技能模块（v1.8.2）：提示词级能力，随智能体「技能」勾选注入 system，
        # 与 GET /api/agents/catalog 的 skills 同源（agent/skills.py SKILLS）
        {
            "key": "skills",
            "name": "技能模块",
            "desc": "回答风格 / 流程模块，随智能体勾选注入系统提示词（不改检索链路）",
            "enabled": True,
            "tools": [
                {"name": s["name"], "desc": f"{s['id']}：{s['desc']}"}
                for s in SKILLS
            ],
        },
    ]
    return {"groups": groups}
