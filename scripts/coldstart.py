"""冷启动矩阵（v1.39.1 P1 验收）：启动后立刻并发打 kb 题，验证不再降级。

每次运行：
1. 起 uvicorn（--workers N，N=1/2/4）；
2. 50ms 轮询 /api/health，一旦 200 立刻登录并发起 C 条 kb 题（不等「稳定」）；
3. 断言每条 final.route == kb、无错误；
4. 统计主库块数、扫描服务日志中的「向量库不可达」/Traceback；
5. 杀进程树，核对端口与残留进程。

用法（PowerShell）：
  .\\.venv\\Scripts\\python.exe scripts\\coldstart.py --workers 1 --runs 6
  .\\.venv\\Scripts\\python.exe scripts\\coldstart.py --workers 2 --runs 3
  .\\.venv\\Scripts\\python.exe scripts\\coldstart.py --workers 4 --runs 3
"""

import argparse
import json
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import loadtest as lt  # noqa: E402

QUESTION = "文档切分的块大小和重叠参数是多少？为什么要重叠？"


def wait_health_fast(base: str, timeout: float = 180.0) -> bool:
    """50ms 轮询健康检查：尽量贴近首个请求时点，不被 2s 间隔钝化。"""
    import requests
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        try:
            if requests.get(f"{base}/api/health", timeout=1).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(0.05)
    return False


def main_count() -> int:
    import chromadb
    client = chromadb.PersistentClient(path=str(lt.ROOT / "chroma_db"))
    return client.get_collection("kb_collection").count()


def run_once(workers: int, run_idx: int, concurrency: int, port: int) -> dict:
    base = f"http://127.0.0.1:{port}"
    log_path = lt.LOGS / f"v1391_cold_w{workers}_r{run_idx}.log"
    proc = lt.start_server(port, workers, log_path)
    rec = {"workers": workers, "run": run_idx, "log": log_path.name}
    try:
        t_start = time.perf_counter()
        if not wait_health_fast(base, timeout=180):
            rec.update(started=False, error="health_timeout")
            return rec
        rec["startup_s"] = round(time.perf_counter() - t_start, 2)
        t_health = time.perf_counter()
        token = lt.login(base, "e2e_emp", "e2e123456")
        cli = lt.Client(base, token, timeout=180)

        t_fire = time.perf_counter()
        rec["start_offset_ms"] = round((t_fire - t_start) * 1000)
        rec["fire_after_health_ms"] = round((t_fire - t_health) * 1000)
        barrier = threading.Barrier(concurrency)

        def one(_i: int) -> dict:
            barrier.wait()
            return cli.chat(QUESTION, str(uuid.uuid4()))

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            results = list(pool.map(one, range(concurrency)))
        rec["wall_s"] = round(time.perf_counter() - t0, 2)

        rec["n"] = len(results)
        rec["ok"] = sum(1 for r in results if r["status"] == 200 and not r["error"])
        rec["routes"] = [r["route"] for r in results]
        rec["errors"] = [r["error"] for r in results if r["error"]]
        rec["answer_lens"] = [r["answer_len"] for r in results]
        rec["kb_hit"] = sum(1 for r in results if r["route"] == "kb")
        rec["pass"] = (
            rec["ok"] == rec["n"]
            and rec["kb_hit"] == rec["n"]
            and all(r["route"] == "kb" for r in results)
        )
    finally:
        lt.kill_tree(proc)
        time.sleep(2)
        rec["port_listeners"] = lt.listening_pids(port)
        rec["residual_pids"] = [
            p for p in lt.descendants(proc.pid) if lt.psutil.pid_exists(p)
        ]
        time.sleep(1)

    text = log_path.read_text(encoding="utf-8", errors="replace")
    rec["degrade_logs"] = text.count("向量库不可达")
    rec["tracebacks"] = text.count("Traceback (most recent call last)")
    rec["error_logs"] = text.count(" | ERROR ")
    rec["main_chunks"] = main_count()
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", default="1")
    ap.add_argument("--runs", type=int, default=6)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()

    out = lt.LOGS / f"v1391_coldstart_{datetime.now().strftime('%H%M%S')}.jsonl"
    rows = []
    for n in lt.parse_int_list(args.workers):
        for i in range(1, args.runs + 1):
            rec = run_once(n, i, args.concurrency, args.port)
            rows.append(rec)
            flags = [
                f"pass={rec.get('pass')}",
                f"routes={rec.get('routes')}",
                f"offset={rec.get('start_offset_ms')}ms",
                f"chunks={rec.get('main_chunks')}",
                f"degrade={rec.get('degrade_logs')}",
                f"err={rec.get('errors')}",
                f"port={rec.get('port_listeners')}",
                f"left={rec.get('residual_pids')}",
            ]
            print(f"[w{n} r{i}] " + " ".join(flags), flush=True)
            out.write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                encoding="utf-8",
            )
    print(f"报告：{out}")
    all_pass = all(r.get("pass") for r in rows)
    print(f"总计 {len(rows)} 次冷启动，全部通过={all_pass}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
