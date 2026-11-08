"""v1.34.0 判据收紧实验取证：L11 / H3 / L12 + H3 三种问法。

只读探针：不改产品代码、阈值、数据集。对每个用例：
1) 复现 eval 链路（基础检索 → 合议 → 文档式改写重检索），拿到最终 evidence；
2) 打印判定器实际收到的证据串（k=3 / cap=650）与 top 证据全文；
3) 分别用「开关关闭 / 开启」的提示词各调用 5 次，记录 answerable/missing；
4) H3 追加两种不同问法，走同一链路，看是否仍能拒答。

用法（PowerShell）：
    $env:BM25_CACHE_ENABLED='1'; .\.venv\Scripts\python.exe `
        docs\审查-review\v1.34.0-answerability-narrow\probe_v1340_narrow.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from config import get_embedder, load_config  # noqa: E402
from document.indexer import get_collection  # noqa: E402
from guard.refuse import should_refuse_multi  # noqa: E402
from qa.answerability import (  # noqa: E402
    _build_model,
    build_evidence,
    is_high_confidence_answerable,
    judge_answerability,
    judge_system_prompt,
)
from qa.query_expand import expand_and_retrieve  # noqa: E402
from retrieval import hybrid as H  # noqa: E402

OUT = ROOT / "logs" / "_v1340_narrow_probe.json"

CASES = [
    ("L11", "知识库切分时块大小从 800 收敛到 600，依据的指标是什么？"),
    ("H3", "简历写作规范文档一共有多少字？"),
    ("L12", "拒答阈值调优要求命中率达到多少？"),
    ("H3-v2", "简历写作规范这份文档的字数是多少？"),
    ("H3-v3", "《简历写作规范》全文总共有多少个字？"),
]


def _thr(cfg, metric):
    return float(cfg.rerank_refuse_threshold if metric == "rerank"
                 else cfg.effective_refuse_threshold)


def resolve(cfg, coll, corpus, retriever, q):
    """复现 eval 链路，返回最终用于判定的 scored。"""
    scored, metric = H.hybrid_retrieve(q, coll, cfg, corpus, retriever)
    base_top = max((float(s) for _, s in scored), default=0.0)
    thr = _thr(cfg, metric)
    refused, signal = should_refuse_multi(q, scored, thr, cfg)
    trace = {
        "base_top": round(base_top, 6),
        "base_metric": metric,
        "base_refused": bool(refused),
        "base_signal": signal,
    }
    stage = "base"
    if refused and getattr(cfg, "query_expand_enabled", False):
        hit = expand_and_retrieve(
            q,
            lambda x: H.hybrid_retrieve(x, coll, cfg, corpus, retriever),
            cfg,
        )
        if hit:
            qx, sx, mx = hit
            thrx = _thr(cfg, mx)
            rx, sxg = should_refuse_multi(q, sx, thrx, cfg)
            trace.update({
                "expanded_query": qx,
                "expanded_top": round(max((float(s) for _, s in sx), default=0.0), 6),
                "expanded_metric": mx,
                "expanded_refused": bool(rx),
                "expanded_signal": sxg,
            })
            if not rx:
                scored, metric, thr = sx, mx, thrx
                stage = "expanded"
    return scored, metric, thr, stage, trace


def main():
    cfg = load_config()
    coll = get_collection(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    corpus, retriever = H.build_hybrid_ctx(coll, cfg)
    model = _build_model(cfg)
    off = load_config()
    off.answerability_narrow_rules = False
    on = load_config()
    on.answerability_narrow_rules = True
    result = {}
    for cid, q in CASES:
        scored, metric, thr, stage, trace = resolve(cfg, coll, corpus, retriever, q)
        k = int(getattr(cfg, "answerability_evidence_k", 3))
        cap = int(getattr(cfg, "answerability_evidence_chars", 650))
        evidence = build_evidence(scored, k=k, cap=cap)
        verdicts = {}
        for state, c in (("off", off), ("on", on)):
            runs = []
            for _ in range(5):
                v = judge_answerability(q, scored, c, model=model)
                runs.append(None if v is None else {
                    "answerable": v["answerable"], "missing": v["missing"]})
            verdicts[state] = runs
        result[cid] = {
            "id": cid,
            "question": q,
            "stage": stage,
            "metric": metric,
            "threshold": thr,
            "top_score": round(max((float(s) for _, s in scored), default=0.0), 6),
            "skip_high_confidence": is_high_confidence_answerable(q, scored, cfg),
            "trace": trace,
            "evidence_fed_to_judge": evidence,
            "verdicts": verdicts,
            "off_prompt_len": len(judge_system_prompt(off)),
            "on_prompt_len": len(judge_system_prompt(on)),
            "docs": [
                {"rank": i, "score": round(float(s), 6),
                 "source": d.metadata.get("source", ""),
                 "section": d.metadata.get("section", ""),
                 "chunk_index": d.metadata.get("chunk_index", ""),
                 "content": d.page_content}
                for i, (d, s) in enumerate(scored, 1)
            ],
        }
        print(f"\n================ {cid} ================")
        print(f"q={q}")
        print(f"stage={stage} metric={metric} thr={thr} top={result[cid]['top_score']} "
              f"skip={result[cid]['skip_high_confidence']}")
        print(f"trace={json.dumps(trace, ensure_ascii=False)}")
        for state in ("off", "on"):
            print(f"--- judge {state} (5 runs) ---")
            for r in verdicts[state]:
                print(json.dumps(r, ensure_ascii=False))
        print(f"--- evidence fed to judge (k={k}, cap={cap}) ---")
        print(evidence)
        print("--- top1 full content ---")
        if result[cid]["docs"]:
            d0 = result[cid]["docs"][0]
            print(f"[score={d0['score']}] {d0['source']} | {d0['section']} | chunk={d0['chunk_index']}")
            print(d0["content"])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwritten: {OUT}")


if __name__ == "__main__":
    main()
