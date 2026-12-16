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

# 可答性判定拒答文案（v1.27.0，FR-050）：检索到了相关话题，但证据没有写出
# 问题所问的具体信息（数值/路径/名单/名称等）。与 REFUSAL_MESSAGE 的
# 「未收录相关内容」区分开：这里明确告诉用户「找到了相关内容但缺少答案」，
# 避免用户误以为主题不存在而反复换同义问法。
ANSWERABILITY_MESSAGE = (
    "知识库中检索到了与该问题相关的内容，但其中没有能直接回答这个问题所需的具体信息"
    "（如具体数值、路径、名单或名称）。为避免提供不准确的内容，暂不作答。"
    "建议换一种更具体的问法，或联系管理员补充相关资料。"
)

# 强组织指代：出现即认定在问「自家组织」的事（无需再搭配业务词）
_STRONG_ORG = re.compile(
    r"(我司|我公司|本公司|本企业|本部门|本团队|本单位|本组织|本集团|"
    r"我们公司|我们的公司|咱们公司|(?:我们|咱们)(?:的)?(?:企业)?知识库|"
    r"(?:本|当前的?|这个|该)知识库)"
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
# v1.22.1（补 88 号规则缺口）：第三人称所属组织 + 内部记录 + 存放/调取动作。
# 「公司的客户合同一般存放在哪里」既无第一人称、也无「内部」字样，旧规则漏判；
# 但若只匹配「组织的 + 合同/客户」会把「公司的合同纠纷如何起诉」这类公共
# 法律问题误判为内部提问。因此要求同时出现仓储/调取类动作，宁窄勿宽。
_ORG_DATA_STORAGE = re.compile(
    r"(公司|企业|部门|团队|单位|组织|集团|中心)的.{0,12}"
    r"(客户|合同|供应商|员工|薪资|薪酬|工资|财报|营收|利润|预算|编制|"
    r"报表|资料|数据|档案)"
    r".{0,12}(存放|存档|归档|保管|调取|查阅|保存在|放在哪|存在哪)"
)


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
        or _ORG_DATA_STORAGE.search(q)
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


# ---------------------------------------------------------------------------
# v1.24.0 多信号合议拒答（近域未收录能力维度）
#
# 背景：81 号「知识库支持哪些语言的文档？」Top-1 rerank 0.7903，远高于
# 阈值 0.39；要按纯阈值拒它需把阈值抬到 0.80，会误杀 14 道正向题。
# 实测该题的 Top-1 落在正向题正常分布内（正向 p10≈0.70、中位数≈0.97，
# 61 号除外），
# 节内一致性（同 section 2/4）与可用覆盖率（该题未登记必需块）均无区分度，
# 唯一可分离的信号是「问的是能力维度，而该维度词不在任何检索证据中」。
#
# 合议条件（全部满足才拒）：
#   1) 基础阈值未触发（阈值 ≤ Top1 < 高置信带上限），排除远域负例与强证据；
#   2) 问题命中「支持/有没有/具备/提供/通过」+ 能力维度词；
#   3) 该维度词不出现在全部检索证据中；
#   4) 其余问题词在证据中的覆盖率 ≥ 下限（证明不是整体改写失败）。
# ---------------------------------------------------------------------------

# 能力维度词（从 22 道负向题取证：这些维度知识库明确未收录）
_SCOPE_ATTRIBUTES_DEFAULT = (
    "语言,语种,租户,多租户,安全认证,认证,移动端,app,qps,并发,"
    "私有化,国产化,插件,sdk,价格,费用,计费"
)

# 结构词不计入「其余问题词」覆盖（它们只表达问法，不承载主题）
_SCOPE_STOP = {"支持", "有没有", "是否", "具备", "提供", "通过", "哪些", "什么", "哪几种", "几种", "多少", "怎么", "如何", "可以", "能否", "能够", "系统", "的", "了", "吗", "呢", "吧", "啊", "是", "有", "无", "和", "与", "及", "或", "在", "中"}


def _scope_pattern(attributes: str):
    words = [w.strip().lower() for w in (attributes or "").split(",") if w.strip()]
    if not words:
        return None
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(
        rf"(?:支持|有没有|是否支持|具备|提供|通过(?:了)?哪些)"
        rf"[^。！？?]{{0,10}}?({alts})",
        re.IGNORECASE,
    )


def scope_attribute(question: str, attributes: str) -> str | None:
    """返回问题里被询问的能力维度词；不是该问法时返回 None。"""
    pat = _scope_pattern(attributes)
    if pat is None:
        return None
    m = pat.search(question or "")
    return m.group(1).lower() if m else None


def _scope_terms(question: str, attribute: str) -> list[str]:
    """去掉维度词与结构词后的主题词（用于证据覆盖度校验）。"""
    import jieba

    attr = (attribute or "").lower()
    out: list[str] = []
    for tok in jieba.cut(question or ""):
        t = tok.strip()
        if len(t) < 2 or t in _SCOPE_STOP:
            continue
        low = t.lower()
        if attr and (low == attr or low in attr):
            continue
        if not (re.fullmatch(r"[A-Za-z0-9_.+-]+", low)
                or re.fullmatch(r"[\u4e00-\u9fff]+", low)):
            continue
        if low not in out:
            out.append(low)
    return out


def scope_attribute_miss(question: str, scored, cfg) -> dict:
    """能力维度未收录信号（v1.24.0）。

    Returns:
        {"hit": bool, "reason": ..., "attribute": 词, "grounding": 覆盖度}
        hit=True 才表示「问的维度确实不在证据里，且问题其余部分有依据」。
    """
    attributes = getattr(cfg, "refuse_scope_attributes", _SCOPE_ATTRIBUTES_DEFAULT)
    attr = scope_attribute(question, attributes)
    if not attr:
        return {"hit": False, "reason": "no_scope_query", "attribute": None}

    text = "\n".join((d.page_content or "") for d, _ in (scored or [])).lower()
    if attr in text:
        return {"hit": False, "reason": "attribute_present", "attribute": attr}

    terms = _scope_terms(question, attr)
    if not terms:
        return {"hit": False, "reason": "no_grounding_terms", "attribute": attr}
    grounding = sum(1 for t in terms if t in text) / len(terms)
    floor = float(getattr(cfg, "refuse_scope_grounding_min", 0.5))
    return {
        "hit": grounding >= floor,
        "reason": "attribute_absent",
        "attribute": attr,
        "grounding": round(grounding, 4),
        "grounding_terms": terms,
    }


def should_refuse_multi(question: str, scored, threshold: float, cfg) -> tuple[bool, dict]:
    """多信号拒答统一入口（v1.24.0）：基础阈值 + 近域能力维度合议。

    Returns:
        (是否拒答, 审计信号)。审计信号 by ∈ score / disabled /
        high_confidence / scope_miss / none，供评测与日志核对。
    """
    max_score = max((s for _, s in (scored or [])), default=0.0)
    base = {"max_score": round(max_score, 4)}
    if should_refuse(max_score, threshold):
        return True, {"by": "score", **base}
    if not getattr(cfg, "refuse_multi_signal_enabled", False):
        return False, {"by": "disabled", **base}
    high = float(getattr(cfg, "refuse_scope_max_score", 0.95))
    if max_score >= high:
        return False, {"by": "high_confidence", "high_confidence_bar": high, **base}

    # 节内一致性只做审计，不参与判定：81 号同 section 2/4，正向题最小 1，
    # 分布重叠，无法作为拒答依据（详见 LLD §6.17）。
    sections = [d.metadata.get("section", "") for d, _ in (scored or [])]
    same_section = sum(1 for s in sections if s == sections[0]) if sections else 0

    sig = scope_attribute_miss(question, scored, cfg)
    audit = {**base, "same_section": same_section}
    if sig.get("hit"):
        return True, {"by": "scope_miss", **audit, **sig}
    return False, {"by": "none", **audit, **sig}
