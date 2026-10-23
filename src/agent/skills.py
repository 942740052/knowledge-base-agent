"""智能体技能（v1.8.2，对齐 WeKnora 创建智能体的「技能」分区）。

技能 = 可复用的回答风格/流程模块。与工具（调外部能力）不同，技能不改
检索链路，只把约定好的行为规范追加进 system 提示词——配置后真实生效
（agent/graph.py 组装提示词时调用 build_skill_prompt）。

新增技能只需在 SKILLS 追加一项：id 为智能体 skills 字段的存储值。
"""

SKILLS: list[dict] = [
    {
        "id": "summarize",
        "name": "摘要提炼",
        "desc": "长文档压缩为「一句话结论 + 分点要点」",
        "prompt": ("【技能·摘要提炼】回答时先给一句话结论，再分点列出关键要点；"
                   "每条要点控制在 20 字以内，不重复原文冗余表述。"),
    },
    {
        "id": "table",
        "name": "结构化表格",
        "desc": "数据类回答优先用 Markdown 表格呈现",
        "prompt": ("【技能·结构化表格】涉及多条数据对比或统计时，"
                   "优先用 Markdown 表格输出（表头 + 行），表后补充一句口径说明。"),
    },
    {
        "id": "translate",
        "name": "中英互译",
        "desc": "按需输出中英对照译文",
        "prompt": ("【技能·中英互译】涉及外文资料或用户要求翻译时，"
                   "先给译文，再给原文对照；专有名词保留原词并括注中文。"),
    },
    {
        "id": "outline",
        "name": "大纲梳理",
        "desc": "把零散资料整理成多层大纲",
        "prompt": ("【技能·大纲梳理】回答以多层大纲呈现（一级要点 → 二级子项），"
                   "层级不超过三级，每个要点注明依据的资料出处。"),
    },
    {
        "id": "code",
        "name": "代码解读",
        "desc": "代码片段按「作用 → 关键行 → 风险」解读",
        "prompt": ("【技能·代码解读】遇到代码类问题时按「整体作用 → 关键行说明 → "
                   "潜在风险」三段式回答，代码用 Markdown 代码块包裹。"),
    },
]


def build_skill_prompt(ids: list[str] | None) -> str | None:
    """技能 id 列表 → 合并提示词段落；空/未知 id 返回 None（不注入）。"""
    by_id = {s["id"]: s for s in SKILLS}
    parts = [by_id[i]["prompt"] for i in (ids or []) if i in by_id]
    return "\n".join(parts) or None
