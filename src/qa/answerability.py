"""检索证据可答性判定（v1.27.0，FR-050）。

背景（v1.25.0 诊断，H1–H10）：
    10 条词表外近域题的覆盖率均为 1.00、Top-1 全部高于拒答阈值（0.43–0.96），
    但证据里并没有回答该问题所需的具体信息，系统照常作答（0/10 拒答）。
    例如「简历支持哪些导出格式」——语料只说「文件格式 PDF」，并没有导出功能；
    「知识库支持哪些文档解析器」——语料只列了四种文档格式。
    这类问题的共性是：**话题高度相关，答案槽缺失**。

判据（D1，先写死再跑，见 docs/审查-review/v1.27.0-answerability/design.md）：
    可答 ⇔ 证据中存在至少一处显式陈述，直接支撑问题所询问的那个
    「答案槽」（数值/路径/名单/名称/格式/步骤/主体/原因等）。
    - 只覆盖话题但没写出该槽 → 不可答；
    - 写的是相近但不同的对象（问「解析器」证据只说「文档格式」）→ 不可答；
    - 只能靠模型自身常识补全 → 不可答；
    - 同一事物的不同表述（10-11pt 回答「字号是多少」）→ 可答。

为什么不用词覆盖/分数：
    H1–H10 覆盖率和分数已经饱和，用它们判定等于没有判定；唯一有区分度的信号
    是「证据是否陈述了答案槽」，这也正是引用真实性要求的那件事。

定位与触发位置：
    只对「已有检索结果、准备作答」的 kb 请求执行，位置在 V-01、clarify、
    拒答合议、查询改写之后；附件分支显式豁免（用户已指定答案来源），
    @mention 不豁免（只限定范围，不保证范围内有答案）。

失败语义（降级为不拒）：
    关闭开关 / 离线 / 超时 / 异常 / 输出不可解析 → 返回 None，调用方维持现状作答。
    理由：判定是新增兜底闸门，失败时回退到已验收的 v1.26.0 行为；若降级为拒答，
    一次模型抖动会把全站问答变成全量拒答，属可用性事故（与 FR-026 相悖）。
"""

import re
import time

from utils.logger import get_logger

logger = get_logger("qa.answerability")

# 判定提示词：把「为什么这样写」写进提示词，便于评审与后续调优。
# - 明确「只依据证据」：防止模型用自身知识把不可答判成可答（H 类的关键）；
# - 给出「相近但不同对象」的对照：H10 首次实测被误判可答即此类；
# - 明确「不同表述算可答」：防止正向题因措辞差异被误拒（硬门槛 67/67）。
JUDGE_SYSTEM_PROMPT = """你是检索证据的可答性判定器。只依据证据判断，禁止使用你自己的知识。

先判断问题类型：
A 事实型：问具体数值、路径、文件名、名单、名称、作者/制定者、格式、步骤、算法名、参数值。
B 解释/归纳型：问是什么、为什么、有哪些注意事项、具备什么特征、包含什么内容。
C 指认型：问「哪个/谁/哪一份」，答案是一个在证据中出现过的名称或主体。

判定规则：
- C 类：证据中出现了被问的名称/主体 → 可答。
- A 类：证据明确写出该事实 → 可答；只谈话题但没写出、或写的是相近但不同的对象
  （问「解析器」证据只给「文档格式」；问「目录在哪里」证据只说「本地持久化」）→ 不可答。
- B 类：证据有相关论述 → 可答（允许归纳、同义改写与跨片段整合）；完全无关 → 不可答。
- 计数题：先在证据里定位候选内容并逐字/逐项数出数量，数得出即算写出
  （如问「哪八个字」，证据写出「宁可少答、不可错答」，逐字数正好八个 → 可答）。
- 指认题：问「关联了哪个 Agent」而证据写「相关 Agent：X」属同义表述 → 可答。
- 计数、同义改写、合并多句才能得到答案，都算「写出」。

取舍（先写死）：边界模糊时偏「可答」。只有证据确实缺少回答问题所需的关键信息时
才判不可答，能答则答——误拒会让用户丢掉本可得到的答案，误答仍受引用约束兜底。

只输出一行 JSON：{"answerable":true,"missing":""}
不可答时 answerable 为 false，missing 用不超过 12 字说明缺少什么。"""

_JSON_RE = re.compile(r"\{[^{}]*\}")


def build_evidence(scored, k: int = 3, cap: int = 650) -> str:
    """把检索片段压成判定用证据文本（按相关度取前 k 条，单条截断）。

    只用于判定，不进最终上下文；与真正喂给生成模型的片段同源，
    保证「判为可答」时引用能对得上正文。
    """
    lines = []
    for i, item in enumerate(list(scored)[:max(1, k)], 1):
        doc = item[0] if isinstance(item, (tuple, list)) else item
        text = getattr(doc, "page_content", str(doc))
        lines.append(f"[{i}] {text[:max(1, cap)]}")
    return "\n".join(lines)


def parse_verdict(text: str):
    """解析模型输出 → (answerable, missing)；不可解析返回 None（触发降级不拒）。"""
    m = _JSON_RE.search(text or "")
    if not m:
        return None
    try:
        import json
        data = json.loads(m.group(0))
    except Exception:  # noqa: BLE001 —— 输出异常一律降级
        return None
    if not isinstance(data, dict) or "answerable" not in data:
        return None
    answerable = data.get("answerable")
    if isinstance(answerable, str):
        answerable = answerable.strip().lower() in ("true", "yes", "1", "可答")
    if not isinstance(answerable, bool):
        return None
    missing = str(data.get("missing", "") or "").strip()[:40]
    return answerable, missing


_MODEL_CACHE: dict = {}


def _build_model(cfg):
    """构建判定模型：默认 SiliconFlow 小模型，可配 deepseek-* 走既有工厂。

    进程内复用同一模型实例：ChatOpenAI 每次新建都会重建 httpx 客户端，
    等于每次判定重新做一次 TLS 握手（实测多出约 100–200ms）。
    判定是高频短请求，复用连接是最直接有效的延迟治理手段。
    """
    model_name = getattr(cfg, "answerability_model", "") or "Qwen/Qwen2.5-14B-Instruct"
    max_tokens = int(cfg.answerability_max_tokens)
    timeout = float(cfg.answerability_timeout_s)
    if "/" in model_name:
        key = (model_name, cfg.siliconflow_base_url,
               cfg.siliconflow_api_key, max_tokens, timeout)
        cached = _MODEL_CACHE.get(key)
        if cached is not None:
            return cached
        from langchain_openai import ChatOpenAI
        model = ChatOpenAI(
            model=model_name,
            api_key=cfg.siliconflow_api_key or "EMPTY",
            base_url=cfg.siliconflow_base_url,
            temperature=0.0,
            max_tokens=max_tokens,
            timeout=timeout,
            streaming=False,
        )
        _MODEL_CACHE[key] = model
        return model
    key = (model_name, max_tokens, timeout)
    cached = _MODEL_CACHE.get(key)
    if cached is not None:
        return cached
    from config import get_chat_model
    model = get_chat_model(
        cfg, {"temperature": 0.0, "max_tokens": max_tokens, "timeout": timeout})
    _MODEL_CACHE[key] = model
    return model


def judge_answerability(question: str, scored, cfg, model=None) -> dict | None:
    """判定证据能否回答问题（D1）。

    Args:
        question: 用户原始问题。
        scored: [(Document, score)]，本次准备送入上下文的检索片段（降序）。
        cfg: Config（answerability_* 系列开关与预算）。
        model: 可选注入模型（测试用）。

    Returns:
        {"answerable": bool, "missing": str, "latency_ms": int,
         "input_tokens": int, "output_tokens": int}；
        关闭 / 离线 / 无证据 / 超时 / 异常 / 解析失败 → None（调用方按「不拒」处理）。
    """
    if not getattr(cfg, "answerability_enabled", False) or getattr(cfg, "offline", False):
        return None
    text = (question or "").strip()
    if not text or not scored:
        return None
    evidence = build_evidence(
        scored,
        k=int(getattr(cfg, "answerability_evidence_k", 3)),
        cap=int(getattr(cfg, "answerability_evidence_chars", 300)),
    )
    t0 = time.perf_counter()
    try:
        if model is None:
            model = _build_model(cfg)
        resp = model.invoke([
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": f"问题：{text}\n证据：\n{evidence}"},
        ])
        dt_ms = int((time.perf_counter() - t0) * 1000)
        parsed = parse_verdict(getattr(resp, "content", "") or "")
        if parsed is None:
            logger.info("可答性判定输出不可解析（降级不拒，%dms）", dt_ms)
            return None
        answerable, missing = parsed
        usage = getattr(resp, "usage_metadata", None) or {}
        verdict = {
            "answerable": answerable,
            "missing": missing,
            "latency_ms": dt_ms,
            "input_tokens": int(usage.get("input_tokens") or 0),
            "output_tokens": int(usage.get("output_tokens") or 0),
        }
        logger.info(
            "可答性判定：answerable=%s missing=%s（%dms，token in/out=%d/%d）",
            answerable, missing or "-", dt_ms,
            verdict["input_tokens"], verdict["output_tokens"])
        return verdict
    except Exception as e:  # noqa: BLE001 —— 增强路径失败一律降级为不拒
        logger.warning("可答性判定失败（降级不拒）：%s", e)
        return None
