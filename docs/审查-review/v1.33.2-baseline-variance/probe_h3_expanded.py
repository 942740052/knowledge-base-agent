"""v1.33.2 补充测量：H3 走「拒答合议 → 改写兜底 → 可答性判定」后同一证据 5 次判定。

背景：H3 基础检索最高分 0.2137 < 0.39，eval 链路会先合议拒答、再用文档式问法
改写重检索（分数 0.4891）后判定。probe_judge_stability.py 只测了基础证据，
与 eval 的决定性证据不同，故单独补测，口径与 metrics._judge 一致。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from config import get_embedder, load_config  # noqa: E402
from document.indexer import get_collection  # noqa: E402
from qa.answerability import is_high_confidence_answerable, judge_answerability  # noqa: E402
from retrieval import hybrid as H  # noqa: E402
from guard.refuse import should_refuse_multi  # noqa: E402
from qa.query_expand import expand_and_retrieve  # noqa: E402

CALLS = 5
OUT = ROOT / "logs" / "_judge_stability_h3_expanded.json"

QUESTION = "简历写作规范文档一共有多少字？"


def main():
    cfg = load_config()
    coll = get_collection(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    corpus, retriever = H.build_hybrid_ctx(coll, cfg)
    scored, metric = H.hybrid_retrieve(QUESTION, coll, cfg, corpus, retriever)
    base_top = max((float(s) for _, s in scored), default=0.0)
    thr = (cfg.rerank_refuse_threshold if metric == "rerank"
           else cfg.effective_refuse_threshold)
    refused, signal = should_refuse_multi(QUESTION, scored, thr, cfg)
    print(f"base top={base_top:.4f} metric={metric} refused={refused} signal={signal}")
    stage = "base"
    if refused and cfg.query_expand_enabled:
        hit = expand_and_retrieve(
            QUESTION,
            lambda q: H.hybrid_retrieve(q, coll, cfg, corpus, retriever),
            cfg,
        )
        if hit:
            q_x, scored_x, metric_x = hit
            thr_x = (cfg.rerank_refuse_threshold if metric_x == "rerank"
                     else cfg.effective_refuse_threshold)
            refused_x, signal_x = should_refuse_multi(QUESTION, scored_x, thr_x, cfg)
            print(f"expand q={q_x} top={max(s for _, s in scored_x):.4f} "
                  f"refused={refused_x} signal={signal_x}")
            if not refused_x:
                scored, metric, thr = scored_x, metric_x, thr_x
                stage = "expanded"
    top = max((float(s) for _, s in scored), default=0.0)
    skip = is_high_confidence_answerable(QUESTION, scored, cfg)
    verdicts = []
    for _ in range(CALLS):
        v = judge_answerability(QUESTION, scored, cfg)
        verdicts.append(None if v is None else bool(v["answerable"]))
    out = {
        "question": QUESTION,
        "stage": stage,
        "metric": metric,
        "top_score": round(top, 6),
        "threshold": float(thr),
        "margin": round(top - float(thr), 6),
        "skip_high_confidence": skip,
        "items": len(scored),
        "verdicts": verdicts,
        "true_count": sum(1 for x in verdicts if x is True),
        "true_ratio": round(sum(1 for x in verdicts if x is True) / CALLS, 2),
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
