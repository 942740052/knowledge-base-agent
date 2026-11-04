"""阈值拒答（FR-018 阈值拒答）。

职责：检索最高相似度低于阈值时拒绝回答，防幻觉（系统核心卖点）。
技术要点：similarity_search_with_score + 阈值判断。

分数语义（详细设计说明书 §2.3）：collection 配置 cosine 距离度量，
返回值为余弦距离（0~2，越小越相似），统一换算为相似度后再比较，
消除「距离大 / 相似度大」的方向歧义。

v1.20.3（V-01）：新增「第一人称组织指代」识别。知识库无依据时，这类
问题不得把外部公开信息当作本组织内部事实——直接拒答并说明边界。
"""

import re

# 统一拒答文案（接口设计说明书 §4.2：降级行为与用户可见结果）
REFUSAL_MESSAGE = (
    "抱歉，知识库中暂无与该问题相关的内容，我无法为您作答。"
    "请尝试换一种问法，或联系管理员补充相关资料。"
)

# 检索失败降级文案（FR-026，v0.4.5）：服务侧异常（检索服务不可用），
# 与 REFUSAL_MESSAGE（内容侧未收录）语义不同——前者引导稍后重试，后者引导补充资料。
UNAVAILABLE_MESSAGE = "知识库服务暂时不可用，请稍后再试。"

# 严格库模式拒答文案（v1.8.3）：智能体开启 strict_kb 时，未命中不走通用知识
# 兜底，但要明确告知用户「这是该智能体的设计边界」而非系统故障
STRICT_KB_MESSAGE = (
    "抱歉，该智能体设置为仅依据企业知识库作答，当前知识库未收录与该问题相关的内容。"
    "如需通用知识解答，请切换其它智能体或关闭「仅使用知识库作答」。"
)

# 第一人称组织问题拒答文案（v1.20.3，V-01）：知识库无依据时不把外部
# 公开信息冒充「我们公司」的内部事实；明说边界，不暴露检索细节
INTERNAL_ORG_MESSAGE = (
    "抱歉，知识库中没有与「我们公司/本组织」相关的内部资料，"
    "无法据此回答内部数据。请补充相关资料，或改为询问公开信息。"
)

# 强组织指代：出现即认定在问「自家组织」的事（无需再搭配业务词）
_STRONG_ORG = re.compile(
    r"(我司|我公司|本公司|本企业|本部门|本团队|本单位|本组织|本集团|"
    r"我们公司|我们的公司|咱们公司)"
)
# 第一人称 + 内部业务词：覆盖「我们 2026 Q4 营收目标」这类省略「公司」的问法
_FIRST_PERSON = re.compile(r"(我们|咱们)")
_INTERNAL_SCOPE = re.compile(
    r"(公司|企业|部门|团队|单位|组织|集团|中心|"
    r"营收|收入|业绩|目标|预算|KPI|OKR|战略|规划|薪酬|工资|绩效|"
    r"人员|编制|客户|合同|项目|产品|数据|报表|利润|成本|销量|"
    r"市场份额|制度|规定|流程|标准|政策|内部)"
)
# 组织 + 内部：如「公司内部数据」「部门内部流程」
_ORG_INTERNAL = re.compile(r"(公司|企业|部门|单位|组织|集团|中心)内部")


def is_internal_org_question(question: str) -> bool:
    """问题是否在问「本组织内部」的事实（v1.20.3，V-01）。

    只做意图识别，不判断知识库是否有依据（由调用方结合检索分数决定）。
    刻意收紧：单独的「内部」（如「大模型内部机理」）不构成内部问题，
    避免把纯公共知识误判为内部提问。
    """
    q = question or ""
    return bool(
        _STRONG_ORG.search(q)
        or _ORG_INTERNAL.search(q)
        or (_FIRST_PERSON.search(q) and _INTERNAL_SCOPE.search(q))
    )


def distance_to_similarity(distance: float) -> float:
    """余弦距离 → 余弦相似度（cosine 空间：相似度 = 1 - 距离）。"""
    return 1.0 - distance


def should_refuse(max_score: float, threshold: float) -> bool:
    """拒答判定（FR-018 验收：无关问题被拒答）。

    Args:
        max_score: 检索结果中的最高相似度（已换算，越大越相关）。
        threshold: 拒答阈值（config.refuse_threshold，默认 0.30）。
    Returns:
        True = 知识库未覆盖 → 拒答。
    """
    return max_score < threshold
