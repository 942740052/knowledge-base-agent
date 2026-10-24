"""阈值拒答（FR-018 阈值拒答）。

职责：检索最高相似度低于阈值时拒绝回答，防幻觉（系统核心卖点）。
技术要点：similarity_search_with_score + 阈值判断。

分数语义（详细设计说明书 §2.3）：collection 配置 cosine 距离度量，
返回值为余弦距离（0~2，越小越相似），统一换算为相似度后再比较，
消除「距离大 / 相似度大」的方向歧义。
"""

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
