"""追问澄清判定（v1.21.0，FR-013 方案 B）。

纯规则实现，不调用模型、不产生 token 延迟。只在两种极窄场景触发：
1. 多值冲突：同一限定维度（城市 / 职级 / 年度 / 口径）在多个达标片段中
   取值不同，且问句未给出该限定；
2. 缺参数白名单：问句命中「标准 / 额度 / 上限 / 目标 / 比例 / 期限」之一，
   检索片段同档且没有任何具体取值，无法给出单一答案。

命中后由 `classify_node` 路由到 `clarify`（阻断当前轮，只发一条模板反问）；
判定器异常或离线模式由调用方降级为「正常作答 + 末尾附注」。
宁窄勿宽：问句没有参数线索、已给出限定、或属指令型提问时一律不触发。
"""

import re

CLARIFY_ROUTE = "clarify"

# 缺参数触发词白名单（宁窄勿宽；新增词必须先补反例用例）
PARAM_SLOTS: tuple[str, ...] = ("标准", "额度", "上限", "目标", "比例", "期限")

# 限定维度取值词表：用于识别「片段给出了哪个维度的不同取值」以及
# 「问句是否已经自行限定」。不在词表里的取值不参与冲突判定（宁可漏问）。
QUALIFIER_VALUES: dict[str, tuple[str, ...]] = {
    "城市": (
        "北京", "上海", "广州", "深圳", "杭州", "南京", "成都", "武汉",
        "西安", "苏州", "天津", "重庆", "长沙", "郑州", "青岛", "厦门",
        "合肥", "宁波", "东莞", "佛山", "珠海", "香港", "澳门",
    ),
    "职级": (
        "实习生", "专员", "主管", "经理", "总监", "副总裁", "总裁",
        "初级", "中级", "高级", "P4", "P5", "P6", "P7", "P8",
        "M1", "M2", "M3", "M4",
    ),
    "口径": (
        "含税", "不含税", "税前", "税后", "按人天", "按人次",
        "按月", "按季度", "按年度", "月度", "季度", "年度", "全年", "累计",
    ),
}

# 年度用正则单独识别，避免把普通数字当成年份
_YEAR_RE = re.compile(r"(20\d{2})\s*年?")

# 具体取值（金额 / 比例 / 时长）——有具体值的片段说明能给出答案，
# 缺参数判定不再触发。单位限定在知识库常见口径，避免把普通编号当金额。
_VALUE_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:元|万元|亿元|万|亿|%|％|天|日|晚|个月|年|人次|人天)"
)

# 指令型提问：要求对既有内容做加工，不是求知识，不能反问「你要问哪个」。
# 低分时维持原有 fallback 行为。
_INSTRUCTION_RE = re.compile(
    r"(整理成|整理为|汇总成|汇总为|总结一下|总结成|概括一下|列出|列成|"
    r"生成(?:一份|一个)?表格|做成表格|变成表格|翻译|改写成|润色|"
    r"写一份|起草|扩写|缩写|精简)"
)

# 冲突判定的问句线索：没有参数词也没有维度词时，即使片段里有多个年份
# 也不触发（防止普通知识题被无关年份误伤）。
_QUESTION_CUES: tuple[str, ...] = PARAM_SLOTS + (
    "城市", "地区", "职级", "级别", "年度", "年份", "口径", "分别", "各",
)


def parse_slot_whitelist(raw: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """把 config 的逗号分隔白名单解析为去空、保序元组。"""
    if isinstance(raw, str):
        items = raw.split(",")
    else:
        items = list(raw or ())
    return tuple(x.strip() for x in items if str(x).strip())


def is_instruction_question(question: str) -> bool:
    """指令型提问（整理成表格 / 总结 / 翻译…）不参与澄清。"""
    return bool(_INSTRUCTION_RE.search(question or ""))


def _doc_text(doc) -> str:
    return str(getattr(doc, "page_content", "") or "")


def _doc_source(doc) -> str:
    meta = getattr(doc, "metadata", None) or {}
    return str(meta.get("source") or "")


def _normalize_scored(scored) -> list[tuple[object, float]]:
    """兼容 [(Document, score)] 与 [[Document, score]]。"""
    out: list[tuple[object, float]] = []
    for item in scored or []:
        try:
            doc, score = item[0], item[1]
            out.append((doc, float(score)))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _values_in_text(text: str, dim: str) -> set[str]:
    """片段文本中出现的某维度取值集合。"""
    found: set[str] = set()
    if dim == "年度":
        found.update(f"{y}年" for y in _YEAR_RE.findall(text))
        return found
    for value in QUALIFIER_VALUES.get(dim, ()):
        if value in text:
            found.add(value)
    return found


def _question_mentions_qualifier(question: str, dim: str) -> bool:
    """问句是否已给出该维度的限定（已给则不该再问）。"""
    return bool(_values_in_text(question or "", dim))


def _has_question_cue(question: str) -> bool:
    return any(cue in (question or "") for cue in _QUESTION_CUES)


def _has_concrete_value(text: str) -> bool:
    return bool(_VALUE_RE.search(text or ""))


def detect_multi_value_conflict(
    question: str,
    scored,
    threshold: float,
    *,
    min_score_ratio: float = 0.9,
    min_chunks: int = 2,
) -> dict | None:
    """多值冲突判定。

    达标片段（分数 ≥ 阈值 × min_score_ratio）中，同一维度出现 ≥2 个不同
    取值，且问句没有给出该维度限定 → 命中。片段必须含参数槽位词，避免
    把无关的年份 / 地名罗列误判为冲突。
    """
    floor = threshold * min_score_ratio
    band = [(d, s) for d, s in _normalize_scored(scored) if s >= floor]
    if len(band) < min_chunks:
        return None
    if is_instruction_question(question) or not _has_question_cue(question):
        return None

    for dim in ("城市", "职级", "年度", "口径"):
        if _question_mentions_qualifier(question, dim):
            continue  # 用户已自行限定，直接答
        values: dict[str, set[str]] = {}
        for doc, _score in band:
            text = _doc_text(doc)
            if not any(slot in text for slot in PARAM_SLOTS):
                continue  # 片段未讨论参数，不参与取值冲突
            for value in _values_in_text(text, dim):
                values.setdefault(value, set()).add(_doc_source(doc))
        if len(values) >= 2:
            matched = next((s for s in PARAM_SLOTS if s in question), "")
            return {
                "kind": "conflict",
                "slot": dim,
                "matched_slot": matched,
                "values": sorted(values),
                "sources": sorted({src for srcs in values.values() for src in srcs if src}),
            }
    return None


def detect_missing_param(
    question: str,
    scored,
    threshold: float,
    *,
    min_score_ratio: float = 0.9,
    min_chunks: int = 2,
    tier_ratio: float = 0.9,
    slot_whitelist: tuple[str, ...] = PARAM_SLOTS,
) -> dict | None:
    """极窄缺参数判定。

    条件全部满足才触发：问句命中白名单词、未给任何限定、达标片段同档、
    且没有任何片段给出具体取值。命中后反问「具体范围」。
    """
    if is_instruction_question(question):
        return None
    matched = next((s for s in slot_whitelist if s in (question or "")), "")
    if not matched:
        return None
    # 问句已给限定（城市/职级/年度/口径）→ 不缺参数
    if any(_question_mentions_qualifier(question, dim) for dim in QUALIFIER_VALUES):
        return None
    floor = threshold * min_score_ratio
    band = [(d, s) for d, s in _normalize_scored(scored) if s >= floor]
    if len(band) < min_chunks:
        return None
    scores = sorted((s for _, s in band), reverse=True)
    if scores[1] < scores[0] * tier_ratio:
        return None  # 次高分明显更低，说明存在单一高置信片段
    if not any(matched in _doc_text(d) for d, _ in band):
        return None  # 检索片段根本没讨论该参数，交给 fallback
    if any(matched in _doc_text(d) and _has_concrete_value(_doc_text(d))
           for d, _ in band):
        return None  # 已有具体取值，可直接作答
    return {
        "kind": "missing_param",
        "slot": "",
        "matched_slot": matched,
        "values": [],
        "sources": sorted({_doc_source(d) for d, _ in band if _doc_source(d)}),
    }


def detect_clarify(
    question: str,
    scored,
    threshold: float,
    *,
    min_score_ratio: float = 0.9,
    min_chunks: int = 2,
    tier_ratio: float = 0.9,
    slot_whitelist: tuple[str, ...] = PARAM_SLOTS,
) -> dict | None:
    """统一入口：多值冲突优先，其次缺参数白名单；未命中返回 None。"""
    hit = detect_multi_value_conflict(
        question, scored, threshold,
        min_score_ratio=min_score_ratio, min_chunks=min_chunks,
    )
    if hit:
        return hit
    return detect_missing_param(
        question, scored, threshold,
        min_score_ratio=min_score_ratio, min_chunks=min_chunks,
        tier_ratio=tier_ratio, slot_whitelist=slot_whitelist,
    )


def build_clarify_question(detected: dict) -> str:
    """生成一条模板反问（不含答案、不列引用）。"""
    kind = (detected or {}).get("kind")
    if kind == "conflict":
        slot = detected.get("slot") or "条件"
        values = "、".join(detected.get("values") or [])
        return (
            f"请问你问的是哪个{slot}？知识库中该口径有多个取值：{values}。"
            "补充后我再按对应口径回答。"
        )
    matched = (detected or {}).get("matched_slot") or "这个问题"
    return (
        f"请问你要问的具体范围是什么？「{matched}」缺少限定条件"
        "（如城市 / 职级 / 年度 / 口径），补充后我再按知识库中的对应口径回答。"
    )


def build_clarify_note(detected: dict) -> str:
    """生成非阻断附注；未命中返回空串（保证附注只在触发时出现）。"""
    if not detected:
        return ""
    kind = detected.get("kind")
    if kind == "conflict":
        slot = detected.get("slot") or "条件"
        values = "、".join(detected.get("values") or [])
        return (
            f"注：知识库中该口径按{slot}有多个取值（{values}），"
            f"以上回答未区分具体{slot}；如需精确结论请补充。"
        )
    if kind == "missing_param":
        return (
            "注：该问题缺少限定条件（城市 / 职级 / 年度 / 口径），"
            "以上回答基于知识库现有内容；如需精确结论请补充具体范围。"
        )
    # 判定器异常：仍给出可操作的补充提示，不阻断正常答案
    return (
        "注：本轮追问判定暂不可用，以上回答按知识库现有内容给出；"
        "如涉及多个口径，请补充城市 / 职级 / 年度 / 口径。"
    )


def append_clarify_note(answer: str, detected: dict) -> str:
    """把附注追加到答案末尾；未命中时原样返回。"""
    note = build_clarify_note(detected)
    if not note:
        return answer or ""
    body = (answer or "").rstrip()
    return f"{body}\n\n{note}" if body else note


def polish_clarify_question(chat_model, template: str) -> str:
    """可选 LLM 润色（config.clarify_llm_polish，默认关闭）。

    只允许改写问句本身；任何异常或空结果都回落模板，保证不阻断链路。
    """
    try:
        resp = chat_model.invoke(
            "把下面这句澄清反问改写得更自然简洁，只输出一句问句，"
            "不要回答原问题，不要添加事实：\n" + template
        )
        text = str(getattr(resp, "content", "") or "").strip()
        text = text.splitlines()[0].strip() if text else ""
        return text[:120] if text else template
    except Exception:  # noqa: BLE001 —— 润色失败一律回落模板
        return template
