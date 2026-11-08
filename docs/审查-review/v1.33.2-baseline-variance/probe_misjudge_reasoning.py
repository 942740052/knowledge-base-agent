"""取证补测：用「自由文本诊断提示词」（非产品判据提示词）问模型为何判可答。

仅为取证，不参与产品链路、不改 answerability 的提示词。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from config import load_config  # noqa: E402

SRC = json.loads((ROOT / "logs" / "_misjudge_l11_h3.json").read_text(encoding="utf-8"))
OUT = ROOT / "logs" / "_misjudge_reasoning.json"

SYS = (
    "你是检索证据审核员。只能依据给出的证据作答，禁止使用你自己的知识或常识补全。"
)
TPL = (
    "问题：{q}\n\n证据：\n{ev}\n\n"
    "请回答三点，逐字引用证据原句作为依据：\n"
    "1) 证据里是否明确写出了这个问题所问的那个答案？\n"
    "2) 如果是，请引用那句话；如果不是，请指出证据里缺的是什么，或证据里最接近但不对题的内容是什么。\n"
    "3) 如果用一句话总结，这道题应该判「可答」还是「不可答」？"
)


def build_model(cfg):
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=getattr(cfg, "answerability_model", "") or "Qwen/Qwen2.5-14B-Instruct",
        api_key=cfg.siliconflow_api_key or "EMPTY",
        base_url=cfg.siliconflow_base_url,
        temperature=0.0,
        max_tokens=500,
        timeout=90,
        streaming=False,
    )


def main():
    cfg = load_config()
    m = build_model(cfg)
    out = {}
    for cid, r in SRC.items():
        msg = TPL.format(q=r["question"], ev=r["evidence_fed_to_judge"])
        resp = m.invoke([{"role": "system", "content": SYS},
                         {"role": "user", "content": msg}])
        text = getattr(resp, "content", "") or ""
        out[cid] = {"question": r["question"], "reasoning": text}
        print(f"\n===== {cid} =====")
        print(text)
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwritten {OUT}")


if __name__ == "__main__":
    main()
