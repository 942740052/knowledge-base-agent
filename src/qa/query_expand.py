"""知识库检索查询改写（v1.26.0，FR-048）。

背景（v1.25.0 诊断，61 号）：
    同一块语料「2.3 ATS 优化」，
    问「简历排版和 ATS 兼容之间要注意哪些冲突？」→ rerank 0.0824（被拒）；
    问「ATS 优化有哪些注意事项？」→ rerank 0.9784。
    块本身没问题、召回也正确，失分发生在 Cross-Encoder 的「问句措辞 ↔
    条目式规范文本」匹配上。属措辞敏感（系统性风险），可用改写检索请求缓解。

定位：
    只在「即将拒答的兜底带」内作为增强手段，不是主链路改写（主链路的
    指代消解在 agent.rewrite_node，二者职责不同：那里是补全多轮指代，
    这里是换一种与文档一致的表述再检索一次）。

为什么这样写 prompt（不是黑盒调参，三条都可验证）：
    1. 知识库文档是「条目式规范文本」——标题＝主题词＋对象，正文＝分点要求。
       用户口语问句常带「冲突 / 矛盾 / 注意什么 / 怎么办」这类评价性框架，
       与文档措辞不一致，Cross-Encoder 会低估相关性（61 号即此形态）。
       → 去掉口语疑问框架，改成「主题＋要求」的文档式问法。
    2. 改写必须保实体、保意图：只换表述，不换问题。否则会命中别的块，
       或把「库里没有的问题」改写成「库里有答案的问题」（伪匹配，严禁）。
    3. 只输出一行、限长：改写结果直接作为检索 query，多行/解释性文本会
       污染向量与重排输入。

设计约束（与实验结论一致）：
    - 实验（docs/审查-review/v1.26.0-query-rewrite/report.md）显示：
      单次改写 + 门禁策略：负向 22/22 仍拒答、正向 67/67 命中、
      61 号 0.0824→0.8195、同义问法跨阈 4/10→8/10；
      多查询扩展（C）准确率相同但耗时约 3 倍，不采纳；
      关键词扩展（D）放行 5 条负向题，直接淘汰。
    - 失败即降级：超时 / 异常 / 输出异常一律返回 None，调用方沿用原链路。
"""

from utils.logger import get_logger

logger = get_logger("qa.query_expand")

# 进程内复用同一模型实例（v1.28.0 延迟治理）：ChatOpenAI 每次新建都会重建
# httpx 客户端，等于每次改写重新做一次 TLS 握手；改写是兜底短请求，复用连接
# 是最直接的降延迟手段。键含模型/地址/密钥/输出上限/超时，配置变更自动失效。
_MODEL_CACHE: dict = {}


def _build_model(cfg):
    from config import get_chat_model
    key = (
        cfg.chat_model, cfg.deepseek_base_url, cfg.deepseek_api_key,
        int(getattr(cfg, "query_expand_max_tokens", 96)),
        float(cfg.query_expand_timeout_s),
    )
    cached = _MODEL_CACHE.get(key)
    if cached is not None:
        return cached
    model = get_chat_model(cfg, {
        "temperature": 0.0,
        "max_tokens": key[3],
        "timeout": key[4],
    })
    _MODEL_CACHE[key] = model
    return model

# 改写 prompt（system）：把「为什么这样写」写进提示词，便于评审与后续调优。
EXPAND_SYSTEM_PROMPT = """你是企业知识库检索的「查询改写器」。目标是让检索更容易命中知识库，而不是回答问题。

为什么这样写（改写原则，不是风格偏好）：
1. 知识库文档是条目式规范文本（标题＝主题词＋对象，正文＝分点要求）。用户口语问句
   常带「冲突 / 矛盾 / 注意什么 / 怎么办」这类评价性框架，与文档措辞不一致，
   重排模型会低估相关性。所以要去掉口语疑问框架，改成「主题＋要求」的文档式问法。
2. 必须保留原问题的实体与意图（如 ATS、简历、排版），不得引入原问题没有的新事实，
   不得把问题改成另一个问题。
3. 只输出一行改写后的问题：不加引号、不解释、不加序号。

示例：
输入：简历排版和 ATS 兼容之间要注意哪些冲突？
输出：简历中 ATS 兼容的排版要求与注意事项"""

# 输出清洗：模型偶尔带「改写：」「输出：」前缀或包裹引号
_PREFIXES = ("改写后的问题：", "改写后：", "改写：", "输出：", "回答：", "问题：")


def _clean(text: str) -> str:
    """规整模型输出：取首行、去前缀、去包裹引号与句末标点。"""
    line = (text or "").strip().splitlines()[0].strip() if (text or "").strip() else ""
    for p in _PREFIXES:
        if line.startswith(p):
            line = line[len(p):].strip()
    line = line.strip("「」\"'“”‘’ ")
    return line.strip()


def expand_query(question: str, cfg, model=None) -> str | None:
    """把用户问句改写成「文档式问法」，供检索使用（不改写上下文与引用）。

    Args:
        question: 用户原始问题（不含历史指代——指代已由 rewrite_node 处理）。
        cfg: Config（query_expand_enabled / query_expand_timeout_s /
            query_expand_max_chars）。
        model: 可选注入的模型（测试用）；缺省按 cfg 构建低温短超时模型。

    Returns:
        改写后的一行 query；关闭开关、离线、异常、输出为空/超长/与原问等价时
        返回 None，调用方必须按「无改写」继续原链路。
    """
    if not getattr(cfg, "query_expand_enabled", False) or cfg.offline:
        return None
    text = (question or "").strip()
    if not text:
        return None
    try:
        if model is None:
            model = _build_model(cfg)
        resp = model.invoke([
            {"role": "system", "content": EXPAND_SYSTEM_PROMPT},
            {"role": "user", "content": f"问题：{text}\n\n输出："},
        ])
        out = _clean(getattr(resp, "content", "") or "")
    except Exception as e:  # noqa: BLE001 —— 增强路径失败一律降级
        logger.warning("查询改写失败（降级原链路）：%s", e)
        return None
    if not out or len(out) > max(8, int(cfg.query_expand_max_chars)):
        logger.info("查询改写输出不可用（长度 %d），沿用原问句", len(out))
        return None
    if out == text:
        return None
    return out


def expand_and_retrieve(question: str, retrieve, cfg, model=None):
    """改写 + 用改写句检索一次（调用方负责阈值判定与降级）。

    retrieve: (query) -> (scored, metric)，由调用方绑定 collection /
        hybrid_ctx / visible / collections 等链路参数，保证改写只替换 query。

    Returns:
        (expanded_query, scored, metric) 或 None（未改写）。
    """
    expanded = expand_query(question, cfg, model=model)
    if not expanded:
        return None
    scored, metric = retrieve(expanded)
    return expanded, scored, metric
