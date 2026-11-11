"""员工题集基线复现脚本（v1.42.0 口径，只读复现，不改阈值 / 判据 / 题集）。

用途
----
按员工基线的真实链路跑 `data/eval_dataset_employee_v1.json`，产出可逐题比对的
明细 JSON。基线条件硬编码如下（与 `docs/审查-review/v1.42.0-metrics/` 归档一致）：

- 多知识库：`kb_collection` + `kb_FAQ_hezk` + `kb_clarify_demo`（注册表 enabled 的 3 库）；
- visible：`doc_visibility` 中 `role='employee'` 的全部 source（当前 107 篇已发布文档）；
- 在线配置：沿用 `load_config()`（不强制 `--offline`）；
- 阈值与判据：一律走 `src/eval/metrics.py` 现值，本脚本不覆写任何判定逻辑
  （只在进程内替换取数入口：多库上下文 + 带 visible 的 hybrid_retrieve）。

预期输出
--------
员工题集 138 正向 + 16 负向：

- 宽松判据 **126–127 / 138**（92.03% 为 127 那次的取值）
- 严格判据 **125–126 / 138**（分母为 138 道正向题）
- 负向 **16 / 16**

区间来源：#28「侧栏 50 条会话…」走可答性判定（`refuse_signal.by='answerability'`），
6 次观测中 1 次通过——检索分数稳定（差 ≤0.0002），抖在 `judge_answerability`。
因此宽松/严格各留 1 题余量；若本次落在 126 而非 127，属该抖动，不算回归。

用法
----
    .venv\\Scripts\\python.exe scripts/run_emp_baseline.py [输出json路径]

默认写到 `logs/_diag/emp_baseline_result.json`（该目录被 `.gitignore` 忽略，不入库）。
"""

import json
import sys
from functools import partial
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from config import get_embedder, load_config  # noqa: E402
from db import get_visibility, list_kbs  # noqa: E402
from document.indexer import get_collection  # noqa: E402
from eval import metrics  # noqa: E402
from eval.dataset import load_dataset  # noqa: E402
from retrieval.hybrid import build_hybrid_ctx_multi, hybrid_retrieve  # noqa: E402

# 基线链路硬编码的 3 个知识库（顺序即注册顺序；首个库只作 run_eval 的占位入参）
KB_COLLECTIONS = ("kb_collection", "kb_FAQ_hezk", "kb_clarify_demo")
DATASET = ROOT / "data" / "eval_dataset_employee_v1.json"
DEFAULT_OUT = ROOT / "logs" / "_diag" / "emp_baseline_result.json"


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    cfg = load_config()
    items = load_dataset(str(DATASET))

    registered = {kb["collection_name"] for kb in
                  list_kbs(cfg.db_path_abs, enabled_only=True)}
    missing = [name for name in KB_COLLECTIONS if name not in registered]
    if missing:
        print(f"注册表缺少知识库：{missing}；当前 enabled：{sorted(registered)}")
        return 2

    embedder = get_embedder(cfg)
    collections = [
        get_collection(name, cfg.persist_dir_abs, embedder)
        for name in KB_COLLECTIONS
    ]
    visible = get_visibility(cfg.db_path_abs, "employee")

    print(f"offline: {cfg.offline} | mode: {cfg.retrieval_mode}")
    print(f"collections: {list(KB_COLLECTIONS)}")
    print(f"visible docs: {len(visible)}")
    if cfg.offline:
        print("警告：当前为离线配置，数字与在线基线不可比（预期需在线配置）")

    # 只替换取数入口（多库 + 107 篇可见）；run_eval / _judge 判据一行未改
    metrics.build_hybrid_ctx = lambda coll, c: build_hybrid_ctx_multi(collections, c)
    metrics.hybrid_retrieve = partial(
        hybrid_retrieve, collections=collections, visible=visible)

    report = metrics.run_eval(items, collections[0], cfg)

    details = []
    for row, item in zip(report.details, items):
        detail = dict(row)
        detail["source"] = item.source
        details.append(detail)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({"summary": report.summary(), "details": details},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )

    pos = [d for d in details if not d["expect_refusal"]]
    neg = [d for d in details if d["expect_refusal"]]
    strict = [d for d in pos if d.get("strict_passed") is not None]
    print(report.summary())
    print(f"正向 {sum(1 for d in pos if d['passed'])}/{len(pos)} | "
          f"严格 {sum(1 for d in strict if d['strict_passed'])}/{len(strict)} | "
          f"负向 {sum(1 for d in neg if d['passed'])}/{len(neg)}")
    print(f"已写出: {out}")
    print("提示：本脚本为「3 库 + 107 篇可见」口径，与 `src/main.py eval`"
          "（单库 + 不过滤可见性）口径不同，勿混用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
