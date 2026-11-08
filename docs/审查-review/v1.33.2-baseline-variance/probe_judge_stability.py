"""v1.33.2 判定稳定性测量（纯测量，不改判定实现）。

对 H(10) + L(15) 共 25 题：同一份检索证据，连续调用 judge_answerability 5 次，
统计 True 比例；同时记录 rerank 最高分与距拒答阈值 0.39 的余量。

用法（仓库根、项目 venv）：
    .venv\\Scripts\\python.exe docs\\审查-review\\v1.33.2-baseline-variance\\probe_judge_stability.py
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from config import get_embedder, load_config  # noqa: E402
from document.indexer import get_collection  # noqa: E402
from qa.answerability import judge_answerability  # noqa: E402
from retrieval import hybrid as H  # noqa: E402

CALLS = 5
OUT = ROOT / "logs" / "_judge_stability_v1332.json"


def main():
    cfg = load_config()
    coll = get_collection(cfg.collection_name, cfg.persist_dir_abs,
                          get_embedder(cfg))
    corpus, retriever = H.build_hybrid_ctx(coll, cfg)
    rows = []
    for ds in ("h", "l"):
        path = ROOT / "data" / f"eval_dataset_{ds}_v1.json"
        items = json.loads(path.read_text(encoding="utf-8"))
        for idx, item in enumerate(items, 1):
            q = item["question"]
            scored, metric = H.hybrid_retrieve(q, coll, cfg, corpus, retriever)
            top = max((float(s) for _, s in scored), default=0.0)
            joined = "\n".join(d.page_content for d, _ in scored)
            verdicts = []
            for _ in range(CALLS):
                v = judge_answerability(q, scored, cfg)
                verdicts.append(None if v is None else bool(v["answerable"]))
            true_n = sum(1 for x in verdicts if x is True)
            rows.append({
                "id": f"{ds.upper()}{idx}",
                "dataset": ds,
                "index": idx,
                "question": q,
                "items": len(scored),
                "metric": metric,
                "top_score": round(top, 6),
                "threshold": float(cfg.rerank_refuse_threshold),
                "margin": round(top - float(cfg.rerank_refuse_threshold), 6),
                "evidence_sha256": hashlib.sha256(
                    joined.encode("utf-8")).hexdigest()[:16],
                "verdicts": verdicts,
                "true_count": true_n,
                "true_ratio": round(true_n / CALLS, 2),
            })
            print(f"{rows[-1]['id']:<4} top={top:.4f} margin={rows[-1]['margin']:+.4f} "
                  f"verdicts={verdicts} ratio={rows[-1]['true_ratio']:.2f} "
                  f"{q[:28]}")
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    print(f"\nraw -> {OUT}")


if __name__ == "__main__":
    main()
