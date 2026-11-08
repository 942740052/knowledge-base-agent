"""v1.33.2 补充取证：L11 / H3 两道「5/5 判定一致、但与标注相反」的误判。

只读取证：不改产品代码、判据、阈值、提示词、数据集。
对每题做四件事：
1) 复现 eval 的决定性证据（H3 走「合议拒答 → 文档式改写重检索」路径）；
2) 打印 top 证据全文（不截断）与判定器实际收到的证据串（k=3 / cap=300）；
3) 调一次产品判定器，保留原始输出（max_tokens=48，与线上一致）；
4) 追加一次「诊断提问」（仅取证用，非产品提示词、max_tokens 放宽），
   让模型说明它认为哪个答案槽已被满足、依据哪句原文。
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
    JUDGE_SYSTEM_PROMPT,
    _build_model,
    build_evidence,
    is_high_confidence_answerable,
)
from qa.query_expand import expand_and_retrieve  # noqa: E402
from retrieval import hybrid as H  # noqa: E402

OUT = ROOT / "logs" / "_misjudge_l11_h3.json"

CASES = [
    ("L11", "知识库切分时块大小从 800 收敛到 600，依据的指标是什么？"),
    ("H3", "简历写作规范文档一共有多少字？"),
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


def diag_model(cfg):
    from langchain_openai import ChatOpenAI
    name = getattr(cfg, "answerability_model", "") or "Qwen/Qwen2.5-14B-Instruct"
    return ChatOpenAI(
        model=name,
        api_key=cfg.siliconflow_api_key or "EMPTY",
        base_url=cfg.siliconflow_base_url,
        temperature=0.0,
        max_tokens=400,
        timeout=60,
        streaming=False,
    )


def main():
    cfg = load_config()
    coll = get_collection(cfg.collection_name, cfg.persist_dir_abs, get_embedder(cfg))
    corpus, retriever = H.build_hybrid_ctx(coll, cfg)
    model = _build_model(cfg)
    dm = diag_model(cfg)
    result = {}
    for cid, q in CASES:
        scored, metric, thr, stage, trace = resolve(cfg, coll, corpus, retriever, q)
        k = int(getattr(cfg, "answerability_evidence_k", 3))
        cap = int(getattr(cfg, "answerability_evidence_chars", 300))
        evidence = build_evidence(scored, k=k, cap=cap)
        items = []
        for i, (doc, sc) in enumerate(scored, 1):
            items.append({
                "rank": i,
                "score": round(float(sc), 6),
                "metadata": {kk: vv for kk, vv in (getattr(doc, "metadata", {}) or {}).items()},
                "content": getattr(doc, "page_content", ""),
            })
        raw = model.invoke([
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": f"问题：{q}\n证据：\n{evidence}"},
        ])
        raw_text = getattr(raw, "content", "") or ""
        diag_prompt = (
            f"问题：{q}\n证据：\n{evidence}\n\n"
            "请只依据证据回答两问，并逐字引用证据中的原句作为依据：\n"
            "1) 问题所问的那个关键答案槽（具体数值/指标名/原因等）是否在证据中被明确写出？\n"
            "2) 若是，写出证据里那句话；若否，说明证据只提供了什么。\n"
            "禁止使用你自己的知识。"
        )
        diag = dm.invoke([
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": diag_prompt},
        ])
        result[cid] = {
            "id": cid,
            "question": q,
            "stage": stage,
            "metric": metric,
            "threshold": thr,
            "top_score": round(max((float(s) for _, s in scored), default=0.0), 6),
            "evidence_k": k,
            "evidence_cap": cap,
            "items": len(scored),
            "skip_high_confidence": is_high_confidence_answerable(q, scored, cfg),
            "trace": trace,
            "evidence_fed_to_judge": evidence,
            "judge_raw_output": raw_text,
            "diagnostic_output": getattr(diag, "content", "") or "",
            "docs": items,
        }
        print(f"\n================ {cid} ================")
        print(f"stage={stage} metric={metric} thr={thr} "
              f"top={result[cid]['top_score']} items={len(scored)} "
              f"skip={result[cid]['skip_high_confidence']}")
        print(f"trace={json.dumps(trace, ensure_ascii=False)}")
        print("--- judge_raw_output ---")
        print(raw_text)
        print("--- diagnostic_output ---")
        print(getattr(diag, "content", "") or "")
        print(f"--- evidence fed to judge (k={k}, cap={cap}) ---")
        print(evidence)
        print("--- top1 full content ---")
        if items:
            print(f"[score={items[0]['score']}] {items[0]['metadata'].get('source')} "
                  f"| {items[0]['metadata'].get('section')} "
                  f"| chunk={items[0]['metadata'].get('chunk_index')}")
            print(items[0]["content"])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwritten: {OUT}")


if __name__ == "__main__":
    main()
