"""评测集管理（FR-039 评测集管理，第三阶段落实基础件）。

职责：评测集的加载与保存（JSON），供离线自检（FR-038）与检索
效果评测（FR-040）使用；完整管理功能第四阶段完善。

评测集结构（测试用例说明书 §2）：10 题 = 8 正向（标注预期命中节标题）
+ 2 拒答（知识库未覆盖）。默认文件：data/eval_dataset.json。
"""

import json
from dataclasses import asdict, dataclass


@dataclass
class EvalItem:
    """单条评测题。

    Attributes:
        question: 评测问题。
        expected_section: 正向题预期命中的节标题（metadata.section）。
        expect_refusal: 拒答题标记（True = 系统应当拒答）。
        source: 正向题预期命中的文档来源（metadata.source，v1.42.0 严格判据用；
            题集未标注时为空串，严格判据对该题记为「不可判定」）。
    """

    question: str
    expected_section: str = ""
    expect_refusal: bool = False
    source: str = ""


def load_dataset(path: str) -> list[EvalItem]:
    """加载评测集（JSON 数组，字段同 EvalItem）。"""
    with open(path, "r", encoding="utf-8") as f:
        rows = json.load(f)
    return [
        EvalItem(
            question=row["question"],
            expected_section=row.get("expected_section", ""),
            expect_refusal=row.get("expect_refusal", False),
            source=row.get("source", ""),
        )
        for row in rows
    ]


def save_dataset(items: list[EvalItem], path: str) -> None:
    """评测集写盘（版本留痕 / 迭代修改）。"""
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(it) for it in items], f, ensure_ascii=False, indent=2)
