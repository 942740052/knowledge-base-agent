"""作答用量只接受上游上报的计数。"""

from collections.abc import Mapping

_FIELDS = {
    "input_tokens": ("input_tokens", "prompt_tokens"),
    "output_tokens": ("output_tokens", "completion_tokens"),
    "total_tokens": ("total_tokens", "total"),
}


def normalize_usage(report: Mapping | None) -> dict[str, int]:
    """兼容两种键名，保留缺失字段，输入输出均存在时允许合计。"""
    if not report:
        return {}
    counts = {}
    for field, aliases in _FIELDS.items():
        for alias in aliases:
            count = report.get(alias)
            if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                counts[field] = count
                break
    if "total_tokens" not in counts and {"input_tokens", "output_tokens"} <= counts.keys():
        counts["total_tokens"] = counts["input_tokens"] + counts["output_tokens"]
    return counts
