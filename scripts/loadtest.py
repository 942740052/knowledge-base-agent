"""可复用压测/测量脚本（v1.39.0 压测轮）。

用途：对本地 FastAPI 服务做真实 HTTP/SSE 压力测量，覆盖三件事——
多 worker 进程与内存、并发梯度尾延迟与错误、长时间稳定性时间序列。
只测不改：脚本不修改业务代码、不调阈值、不改题面。

子命令
------
  probe       健康检查 + 登录 + 单题问答，打印 route / TTFT / 引用，用于冒烟。
  concurrent  并发梯度：给定并发档位，每档跑固定请求数，输出 TTFT / 端到端
              的 p50/p95/p99、错误分类、qa_record 落库增量、资源采样。
  soak        长时间稳定性：固定并发持续压测，按时间分桶输出错误率与 TTFT
              漂移，并持续采样 RSS / CPU / 句柄 / 线程 / DB 大小 / 连接数。
  workers     多 worker 实测：自行拉起 `uvicorn --workers N`，等待健康后采样
              进程树（父 + N 子）各自 RSS，预热后再次采样，最后清理进程树。
  crosstalk   串会话取证：K 个固定 thread_id 各自并发提固定问题若干轮，随后
              回读 `GET /api/sessions/{id}/history`，逐会话核对入库问题是否只
              属于本会话，以及每条引用的 section 是否命中本题 expected_section。

约定
----
- 所有请求读完整个 SSE 流（与真实前端一致），终点是流关闭，不是 final 事件。
- 错误分类不是"猜"：HTTP 状态、网络异常、缺少 final、route 为空分别归类；
  SQLite 写失败是否发生，用 qa_record 增量对比成功请求数来判定（服务端
  audit_node 吞异常只记日志，仅看 HTTP 状态会漏报）。
- 资源通过 psutil 采样本机进程树，不依赖服务端埋点。
- 原始输出写 logs/（已 gitignore），文件名前缀 v139_。

示例（PowerShell 5.1）
----
  .\\.venv\\Scripts\\python.exe scripts\\loadtest.py probe --port 8000
  .\\.venv\\Scripts\\python.exe scripts\\loadtest.py concurrent --port 8000 `
      --levels 1,4,8,16 --requests 40
  .\\.venv\\Scripts\\python.exe scripts\\loadtest.py soak --port 8000 `
      --concurrency 4 --minutes 30
  .\\.venv\\Scripts\\python.exe scripts\\loadtest.py workers --workers 1,2,4 `
      --requests-per-worker 4
"""

from __future__ import annotations

import argparse
import json
import math
import os
import signal
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import psutil
import requests

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "logs"
PY = os.environ.get("KB_LOADTEST_PY", "").strip() or sys.executable
DB_PATH = ROOT / "app.db"

# 预检通过的一组正向题：均稳定 route=kb，且引用命中评测集 expected_section。
# 用于并发/长时间压测时同步校验「答案是否串题」——不参与任何判定口径。
DEFAULT_QUESTIONS = [
    "文档切分的块大小和重叠参数是多少？为什么要重叠？",
    "系统为什么需要拒答机制？拒答阈值是多少？",
    "块大小和块重叠的默认值分别是多少？",
    "拒答机制遵循哪八个字的原则？",
    "系统用了什么向量库和什么业务数据库？",
    "系统支持哪四种文档格式的解析？",
    "向量相似度通常用什么指标衡量，取值范围是多少？",
    "bge-m3 生成的向量是多少维？",
]

_LOCK = threading.Lock()


def ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


def percentile(values: list[float], p: float) -> float | None:
    """最近秩百分位（nearest-rank），不做插值——尾延迟取真实观测值。"""
    if not values:
        return None
    vs = sorted(values)
    k = max(1, math.ceil(p / 100.0 * len(vs)))
    return vs[min(k, len(vs)) - 1]


def fmt_ms(v: float | None) -> str:
    return "-" if v is None else f"{v:.1f}"


def parse_int_list(text: str) -> list[int]:
    return [int(x) for x in text.replace(" ", "").split(",") if x]


# ---------------------------------------------------------------- HTTP / SSE

class Client:
    def __init__(self, base_url: str, token: str, timeout: float = 300.0):
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._local = threading.local()

    def _session(self) -> requests.Session:
        s = getattr(self._local, "s", None)
        if s is None:
            s = requests.Session()
            s.headers.update({"Authorization": f"Bearer {self.token}"})
            self._local.s = s
        return s

    def health(self) -> dict:
        r = requests.get(f"{self.base_url}/api/health", timeout=10)
        r.raise_for_status()
        return r.json()

    def chat(self, question: str, thread_id: str) -> dict:
        """发一条 /api/chat 并读完整个 SSE 流，返回计时与终态。"""
        t0 = time.perf_counter()
        rec = {
            "thread_id": thread_id,
            "question": question,
            "status": None,
            "error": None,
            "http_body": None,
            "route": None,
            "answer_len": 0,
            "citations": [],
            "score": None,
            "ttft_ms": None,
            "t_final_ms": None,
            "t_end_ms": None,
            "token_events": 0,
            "stage_events": 0,
            "final_seen": False,
            "meta_seen": False,
            "suggest_seen": False,
        }
        try:
            resp = self._session().post(
                f"{self.base_url}/api/chat",
                json={"question": question, "thread_id": thread_id},
                stream=True,
                timeout=(15, self.timeout),
            )
            rec["status"] = resp.status_code
            if resp.status_code != 200:
                rec["http_body"] = (resp.text or "")[:300]
                rec["error"] = f"http_{resp.status_code}"
                rec["t_end_ms"] = (time.perf_counter() - t0) * 1000
                return rec
            event = None
            for raw in resp.iter_lines(decode_unicode=True):
                if raw is None:
                    continue
                line = raw.rstrip("\r")
                if not line:
                    event = None
                    continue
                if line.startswith("event:"):
                    event = line[6:].strip()
                    continue
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if event == "token":
                    rec["token_events"] += 1
                    if rec["ttft_ms"] is None:
                        rec["ttft_ms"] = (time.perf_counter() - t0) * 1000
                    try:
                        rec["answer_len"] += len(json.loads(data).get("delta") or "")
                    except Exception:  # noqa: BLE001 —— 增量解析失败不计长度
                        pass
                elif event == "stage":
                    rec["stage_events"] += 1
                elif event == "final":
                    rec["final_seen"] = True
                    rec["t_final_ms"] = (time.perf_counter() - t0) * 1000
                    try:
                        payload = json.loads(data)
                        rec["route"] = payload.get("route") or ""
                        rec["score"] = payload.get("score")
                        rec["citations"] = payload.get("citations") or []
                        rec["answer_len"] = max(
                            rec["answer_len"], len(payload.get("answer") or ""))
                    except Exception as e:  # noqa: BLE001
                        rec["error"] = f"final_parse:{type(e).__name__}"
                elif event == "meta":
                    rec["meta_seen"] = True
                elif event == "suggest":
                    rec["suggest_seen"] = True
            rec["t_end_ms"] = (time.perf_counter() - t0) * 1000
            resp.close()
            if rec["error"] is None:
                if not rec["final_seen"]:
                    rec["error"] = "no_final_event"
                elif not rec["route"]:
                    rec["error"] = "empty_route"
        except requests.exceptions.Timeout:
            rec["error"] = "client_timeout"
            rec["t_end_ms"] = (time.perf_counter() - t0) * 1000
        except requests.exceptions.ConnectionError as e:
            rec["error"] = "connection_error"
            rec["http_body"] = str(e)[:200]
            rec["t_end_ms"] = (time.perf_counter() - t0) * 1000
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"exc:{type(e).__name__}"
            rec["http_body"] = str(e)[:200]
            rec["t_end_ms"] = (time.perf_counter() - t0) * 1000
        return rec


def login(base_url: str, username: str, password: str) -> str:
    r = requests.post(
        f"{base_url}/api/auth/login",
        json={"username": username, "password": password},
        timeout=15,
    )
    if r.status_code != 200:
        raise SystemExit(f"登录失败 {r.status_code}: {r.text[:200]}")
    return r.json()["token"]


# ---------------------------------------------------------------- 资源采样

def descendants(root_pid: int) -> list[int]:
    try:
        proc = psutil.Process(root_pid)
    except psutil.Error:
        return []
    out = [root_pid]
    try:
        out.extend([c.pid for c in proc.children(recursive=True)])
    except psutil.Error:
        pass
    return out


def _proc_snapshot(pid: int) -> dict | None:
    try:
        p = psutil.Process(pid)
        with p.oneshot():
            mem = p.memory_info()
            cpu = p.cpu_times()
            try:
                handles = p.num_handles()  # Windows 专用
            except Exception:  # noqa: BLE001
                handles = None
            try:
                conns = len(p.net_connections())
            except Exception:  # noqa: BLE001
                conns = None
            return {
                "pid": pid,
                "name": p.name(),
                "rss_mb": round(mem.rss / 1048576, 1),
                "cpu_user_s": round(cpu.user, 3),
                "cpu_sys_s": round(cpu.system, 3),
                "threads": p.num_threads(),
                "handles": handles,
                "connections": conns,
            }
    except psutil.Error:
        return None


def db_snapshot() -> dict:
    out = {"db_mb": None, "wal_mb": None, "qa_rows": None, "usage_rows": None,
           "sessions": None}
    try:
        out["db_mb"] = round(DB_PATH.stat().st_size / 1048576, 2)
        wal = Path(str(DB_PATH) + "-wal")
        out["wal_mb"] = round(wal.stat().st_size / 1048576, 2) if wal.exists() else 0.0
    except OSError:
        pass
    try:
        conn = sqlite3.connect(str(DB_PATH), timeout=3)
        try:
            out["qa_rows"] = conn.execute("SELECT COUNT(*) FROM qa_record").fetchone()[0]
            out["sessions"] = conn.execute("SELECT COUNT(*) FROM session").fetchone()[0]
            try:
                out["usage_rows"] = conn.execute(
                    "SELECT COUNT(*) FROM message_usage").fetchone()[0]
            except sqlite3.Error:
                out["usage_rows"] = None
        finally:
            conn.close()
    except sqlite3.Error:
        pass
    return out


class ResourceSampler(threading.Thread):
    """周期采样服务进程树 + DB 文件；写 JSONL，同时留最新快照。"""

    def __init__(self, root_pid: int, name: str, interval: float = 2.0):
        super().__init__(daemon=True)
        self.root_pid = root_pid
        self.interval = interval
        self.stop_evt = threading.Event()
        self.samples: list[dict] = []
        self.path = LOGS / f"v139_res_{name}.jsonl"
        self._last_cpu: dict[int, float] = {}
        self._last_t = time.perf_counter()

    def run(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            while not self.stop_evt.is_set():
                snap = self.sample()
                self.samples.append(snap)
                f.write(json.dumps(snap, ensure_ascii=False) + "\n")
                f.flush()
                self.stop_evt.wait(self.interval)

    def sample(self) -> dict:
        now = time.perf_counter()
        dt = max(now - self._last_t, 1e-6)
        self._last_t = now
        procs = []
        total_rss = 0.0
        cpu_delta = 0.0
        for pid in descendants(self.root_pid):
            info = _proc_snapshot(pid)
            if info is None:
                continue
            key_cpu = info["cpu_user_s"] + info["cpu_sys_s"]
            prev = self._last_cpu.get(pid)
            if prev is not None:
                cpu_delta += max(key_cpu - prev, 0.0)
                info["cpu_pct"] = round(max(key_cpu - prev, 0.0) / dt * 100, 1)
            else:
                info["cpu_pct"] = None
            self._last_cpu[pid] = key_cpu
            total_rss += info["rss_mb"]
            procs.append(info)
        snap = {
            "t": round(time.time(), 3),
            "elapsed_s": None,
            "procs": procs,
            "proc_count": len(procs),
            "total_rss_mb": round(total_rss, 1),
            "total_cpu_pct": round(cpu_delta / dt * 100, 1),
            "total_handles": sum(p["handles"] or 0 for p in procs),
            "total_threads": sum(p["threads"] or 0 for p in procs),
            "total_connections": sum(p["connections"] or 0 for p in procs),
            "db": db_snapshot(),
        }
        return snap

    def stop(self) -> None:
        self.stop_evt.set()
        self.join(timeout=10)


def summarize_resources(samples: list[dict]) -> dict:
    if not samples:
        return {}
    rss = [s["total_rss_mb"] for s in samples]
    cpu = [s["total_cpu_pct"] for s in samples]
    handles = [s["total_handles"] for s in samples]
    threads = [s["total_threads"] for s in samples]
    conns = [s["total_connections"] for s in samples]
    db = [s["db"]["db_mb"] for s in samples if s["db"].get("db_mb") is not None]
    qa = [s["db"]["qa_rows"] for s in samples if s["db"].get("qa_rows") is not None]
    return {
        "samples": len(samples),
        "rss_first_mb": rss[0],
        "rss_last_mb": rss[-1],
        "rss_min_mb": min(rss),
        "rss_max_mb": max(rss),
        "rss_delta_mb": round(rss[-1] - rss[0], 1),
        "cpu_pct_p50": percentile(cpu[1:], 50),
        "cpu_pct_p95": percentile(cpu[1:], 95),
        "cpu_pct_max": max(cpu[1:]) if len(cpu) > 1 else cpu[0],
        "handles_first": handles[0],
        "handles_last": handles[-1],
        "handles_delta": handles[-1] - handles[0],
        "threads_first": threads[0],
        "threads_last": threads[-1],
        "threads_delta": threads[-1] - threads[0],
        "connections_first": conns[0],
        "connections_last": conns[-1],
        "connections_max": max(conns),
        "db_first_mb": db[0] if db else None,
        "db_last_mb": db[-1] if db else None,
        "qa_first": qa[0] if qa else None,
        "qa_last": qa[-1] if qa else None,
    }


# ---------------------------------------------------------------- 请求执行

def run_batch(client: Client, questions: list[str], total: int, level: int,
              tag: str) -> list[dict]:
    """以 level 并发跑 total 条请求；每条独立 thread_id（避免会话串扰）。"""
    results: list[dict] = []
    run_id = datetime.now().strftime("%H%M%S")

    def one(i: int) -> dict:
        q = questions[i % len(questions)]
        tid = f"lt_{tag}_{run_id}_{i}"
        rec = client.chat(q, tid)
        rec["i"] = i
        with _LOCK:
            results.append(rec)
        return rec

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=level) as ex:
        list(ex.map(one, range(total)))
    wall = time.perf_counter() - t0
    for rec in results:
        rec["wall_s"] = round(wall, 2)
    return results


def summarize_run(results: list[dict], wall_s: float) -> dict:
    ok = [r for r in results if r["error"] is None]
    errs: dict[str, int] = {}
    for r in results:
        if r["error"]:
            errs[r["error"]] = errs.get(r["error"], 0) + 1
    routes: dict[str, int] = {}
    for r in ok:
        routes[r["route"] or "?"] = routes.get(r["route"] or "?", 0) + 1
    ttft = [r["ttft_ms"] for r in ok if r["ttft_ms"] is not None]
    tfinal = [r["t_final_ms"] for r in ok if r["t_final_ms"] is not None]
    tend = [r["t_end_ms"] for r in results if r["t_end_ms"] is not None]
    return {
        "n": len(results),
        "ok": len(ok),
        "failed": len(results) - len(ok),
        "errors": errs,
        "routes": routes,
        "wall_s": round(wall_s, 2),
        "rps": round(len(results) / wall_s, 3) if wall_s else None,
        "ttft_p50": percentile(ttft, 50),
        "ttft_p95": percentile(ttft, 95),
        "ttft_p99": percentile(ttft, 99),
        "ttft_max": max(ttft) if ttft else None,
        "tfinal_p50": percentile(tfinal, 50),
        "tfinal_p95": percentile(tfinal, 95),
        "tfinal_p99": percentile(tfinal, 99),
        "tfinal_max": max(tfinal) if tfinal else None,
        "tend_p50": percentile(tend, 50),
        "tend_p95": percentile(tend, 95),
        "tend_p99": percentile(tend, 99),
        "tend_max": max(tend) if tend else None,
    }


def check_correctness(results: list[dict], expected: dict[str, str]) -> dict:
    """答案正确性：route=kb + 引用 section 命中本题 expected_section。"""
    ok = [r for r in results if r["error"] is None]
    route_bad = []
    cite_bad = []
    for r in ok:
        exp = expected.get(r["question"])
        if r["route"] != "kb":
            route_bad.append({"q": r["question"], "route": r["route"]})
            continue
        if exp:
            sections = [(c.get("section") or "") for c in r["citations"]]
            if not any(exp in s for s in sections):
                cite_bad.append({"q": r["question"], "exp": exp,
                                 "sections": sections[:4]})
    return {
        "checked": len(ok),
        "route_not_kb": len(route_bad),
        "route_not_kb_examples": route_bad[:5],
        "citation_miss": len(cite_bad),
        "citation_miss_examples": cite_bad[:5],
    }


def load_expected() -> dict[str, str]:
    """从评测集取正向题的期望小节，仅用于引用命中校验。"""
    path = ROOT / "data" / "eval_dataset_v2.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    return {
        it["question"]: it.get("expected_section") or ""
        for it in items
        if isinstance(it, dict) and not it.get("expect_refusal")
        and it.get("question") in DEFAULT_QUESTIONS
    }


# ---------------------------------------------------------------- 服务进程

def start_server(port: int, workers: int, log_path: Path) -> subprocess.Popen:
    """拉起 uvicorn（workers>1 时 Windows 走 spawn 多进程 supervisor）。"""
    cmd = [
        PY, "-m", "uvicorn", "api.app:app", "--app-dir", "src",
        "--host", "127.0.0.1", "--port", str(port),
    ]
    if workers > 1:
        cmd += ["--workers", str(workers)]
    logf = open(log_path, "w", encoding="utf-8")
    kwargs = {"cwd": str(ROOT), "stdout": logf, "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(cmd, **kwargs)
    log(f"启动 uvicorn --workers {workers} pid={proc.pid} port={port} log={log_path.name}")
    return proc


def wait_health(base_url: str, timeout: float = 240.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            r = requests.get(f"{base_url}/api/health", timeout=3)
            if r.status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(2)
    return False


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None and os.name != "nt":
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=30)
        else:
            proc.terminate()
    except Exception:  # noqa: BLE001
        pass
    try:
        proc.wait(timeout=20)
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def listening_pids(port: int) -> list[int]:
    pids = []
    try:
        for c in psutil.net_connections(kind="tcp"):
            if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.port == port:
                if c.pid:
                    pids.append(c.pid)
    except psutil.Error:
        pass
    return sorted(set(pids))


# ---------------------------------------------------------------- 子命令

def cmd_probe(args: argparse.Namespace) -> int:
    base = f"http://127.0.0.1:{args.port}"
    cli = Client(base, login(base, args.username, args.password), args.timeout)
    log(f"健康检查：{cli.health()}")
    q = args.question or DEFAULT_QUESTIONS[0]
    rec = cli.chat(q, f"lt_probe_{int(time.time())}")
    print(json.dumps(rec, ensure_ascii=False, indent=2))
    return 0 if rec["error"] is None and rec["route"] else 1


def cmd_concurrent(args: argparse.Namespace) -> int:
    base = f"http://127.0.0.1:{args.port}"
    token = login(base, args.username, args.password)
    cli = Client(base, token, args.timeout)
    log(f"健康检查：{cli.health()}")
    expected = load_expected()
    questions = args.questions or DEFAULT_QUESTIONS
    root_pid = args.pid or find_server_pid(args.port)
    if root_pid is None:
        log("警告：未定位到服务进程，资源采样跳过（用 --pid 指定）")

    report = {"port": args.port, "levels": [], "questions": questions}
    for level in parse_int_list(args.levels):
        log(f"===== 并发 {level}：{args.requests} 条 =====")
        # 预热：每次换档先打 2 条，避免把首次建索引算进该档
        run_batch(cli, questions[:2], 2, min(level, 2), f"warm{level}")
        sampler = None
        if root_pid:
            sampler = ResourceSampler(root_pid, f"conc{level}", args.sample_interval)
            sampler.start()
        before = db_snapshot()
        results = run_batch(cli, questions, args.requests, level, f"c{level}")
        after = db_snapshot()
        if sampler:
            sampler.stop()
        wall = results[0]["wall_s"] if results else 0
        summary = summarize_run(results, wall)
        summary["level"] = level
        summary["db_qa_delta"] = (
            (after["qa_rows"] - before["qa_rows"])
            if before["qa_rows"] is not None and after["qa_rows"] is not None
            else None)
        summary["db_usage_delta"] = (
            (after["usage_rows"] - before["usage_rows"])
            if before["usage_rows"] is not None and after["usage_rows"] is not None
            else None)
        summary["db_wal_mb"] = after["wal_mb"]
        summary["db_mb"] = after["db_mb"]
        summary["correctness"] = check_correctness(results, expected)
        if sampler:
            summary["resources"] = summarize_resources(sampler.samples)
        report["levels"].append(summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        # 原始明细：便于回查单条失败原因
        detail = LOGS / f"v139_conc_{level}.jsonl"
        with open(detail, "w", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        if args.cool_down:
            time.sleep(args.cool_down)
    out = LOGS / f"v139_concurrent_{datetime.now().strftime('%H%M%S')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"并发报告：{out}")
    return 0


def cmd_soak(args: argparse.Namespace) -> int:
    base = f"http://127.0.0.1:{args.port}"
    token = login(base, args.username, args.password)
    cli = Client(base, token, args.timeout)
    log(f"健康检查：{cli.health()}")
    questions = args.questions or DEFAULT_QUESTIONS
    root_pid = args.pid or find_server_pid(args.port)
    if root_pid is None:
        log("警告：未定位到服务进程，资源采样跳过（用 --pid 指定）")
    deadline = time.time() + args.minutes * 60
    results: list[dict] = []
    detail_path = LOGS / f"v139_soak_{datetime.now().strftime('%H%M%S')}.jsonl"
    sampler = ResourceSampler(root_pid, "soak", args.sample_interval) if root_pid else None
    if sampler:
        sampler.start()
    before = db_snapshot()
    t_start = time.time()
    counter = {"n": 0}

    def worker(_wid: int) -> None:
        while time.time() < deadline:
            with _LOCK:
                i = counter["n"]
                counter["n"] += 1
            q = questions[i % len(questions)]
            tid = f"lt_soak_{i}"
            rec = cli.chat(q, tid)
            rec["i"] = i
            rec["offset_s"] = round(time.time() - t_start, 2)
            with _LOCK:
                results.append(rec)
                with open(detail_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if args.think_time:
                time.sleep(args.think_time)

    log(f"开始长时间压测：并发 {args.concurrency}，计划 {args.minutes} 分钟")
    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        futs = [ex.submit(worker, w) for w in range(args.concurrency)]
        for f in futs:
            f.result()
    wall = time.time() - t_start
    after = db_snapshot()
    if sampler:
        sampler.stop()
    summary = summarize_run(results, wall)
    ok = [r for r in results if r["error"] is None]
    # 时间分桶（等宽 10 桶）看错误率是否随时间上升、TTFT 是否漂移
    span = max(wall, 1e-6)
    buckets: list[dict] = []
    for b in range(10):
        lo, hi = b * span / 10, (b + 1) * span / 10
        sub = [r for r in results if lo <= r.get("offset_s", -1) < hi]
        sub_ok = [r for r in sub if r["error"] is None]
        tt = [r["ttft_ms"] for r in sub_ok if r["ttft_ms"] is not None]
        buckets.append({
            "bucket": b + 1,
            "n": len(sub),
            "failed": len(sub) - len(sub_ok),
            "err_rate": round((len(sub) - len(sub_ok)) / len(sub), 4) if sub else None,
            "ttft_p50": percentile(tt, 50),
            "ttft_p95": percentile(tt, 95),
        })
    first10 = [r for r in ok if r.get("offset_s", 0) < span * 0.1]
    last10 = [r for r in ok if r.get("offset_s", 0) >= span * 0.9]
    ttft_drift = {
        "first10_n": len(first10),
        "first10_p50": percentile([r["ttft_ms"] for r in first10
                                   if r["ttft_ms"] is not None], 50),
        "first10_p95": percentile([r["ttft_ms"] for r in first10
                                   if r["ttft_ms"] is not None], 95),
        "last10_n": len(last10),
        "last10_p50": percentile([r["ttft_ms"] for r in last10
                                  if r["ttft_ms"] is not None], 50),
        "last10_p95": percentile([r["ttft_ms"] for r in last10
                                  if r["ttft_ms"] is not None], 95),
    }
    summary.update({
        "concurrency": args.concurrency,
        "minutes_planned": args.minutes,
        "minutes_actual": round(wall / 60, 2),
        "buckets": buckets,
        "ttft_drift": ttft_drift,
        "db_qa_delta": ((after["qa_rows"] - before["qa_rows"])
                        if before["qa_rows"] is not None else None),
        "db_usage_delta": ((after["usage_rows"] - before["usage_rows"])
                           if before["usage_rows"] is not None else None),
        "db_first_mb": before["db_mb"],
        "db_last_mb": after["db_mb"],
        "wal_last_mb": after["wal_mb"],
        "resources": summarize_resources(sampler.samples) if sampler else {},
    })
    out = LOGS / f"v139_soak_summary_{datetime.now().strftime('%H%M%S')}.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    log(f"长时间压测报告：{out}；明细：{detail_path}")
    return 0


def cmd_crosstalk(args: argparse.Namespace) -> int:
    """并发下「A 的答案是否跑到 B 的会话」取证：直读服务端 history 逐条核对。"""
    base = f"http://127.0.0.1:{args.port}"
    token = login(base, args.username, args.password)
    cli = Client(base, token, args.timeout)
    log(f"健康检查：{cli.health()}")
    questions = args.questions or DEFAULT_QUESTIONS
    expected = load_expected()
    nthreads = min(args.threads, len(questions))
    run_id = datetime.now().strftime("%H%M%S")
    plan = [(f"lt_xt_{run_id}_{k}", questions[k % len(questions)])
            for k in range(nthreads)]
    results: list[dict] = []

    def worker(k: int) -> None:
        tid, q = plan[k]
        for r in range(args.rounds):
            rec = cli.chat(q, tid)
            rec.update({"k": k, "round": r})
            with _LOCK:
                results.append(rec)

    with ThreadPoolExecutor(max_workers=nthreads) as ex:
        list(ex.map(worker, range(nthreads)))

    # 回读服务端入库结果：逐会话核对问题归属与引用命中
    session_report = []
    for k, (tid, q) in enumerate(plan):
        try:
            r = cli._session().get(f"{base}/api/sessions/{tid}/history", timeout=30)
            rows = r.json() if r.status_code == 200 else []
            status = r.status_code
        except Exception as e:  # noqa: BLE001
            rows, status = [], f"exc:{type(e).__name__}"
        got_questions = [row.get("question") for row in rows]
        foreign = [x for x in got_questions if x != q]
        exp = expected.get(q, "")
        cite_miss = 0
        for row in rows:
            sections = [(c.get("section") or "") for c in (row.get("citations") or [])]
            if exp and not any(exp in s for s in sections):
                cite_miss += 1
        session_report.append({
            "k": k,
            "thread_id": tid,
            "question": q,
            "http_status": status,
            "rows": len(rows),
            "foreign_questions": foreign[:3],
            "foreign_count": len(foreign),
            "cite_miss": cite_miss,
        })

    ok = [r for r in results if r["error"] is None]
    payload = {
        "threads": nthreads,
        "rounds": args.rounds,
        "requests": len(results),
        "ok": len(ok),
        "failed": len(results) - len(ok),
        "errors": summarize_run(results, 0)["errors"],
        "routes": summarize_run(results, 0)["routes"],
        "sessions": session_report,
        "foreign_total": sum(x["foreign_count"] for x in session_report),
        "cite_miss_total": sum(x["cite_miss"] for x in session_report),
        "rows_total": sum(x["rows"] for x in session_report),
    }
    out = LOGS / f"v139_crosstalk_{run_id}.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    log(f"串会话取证报告：{out}")
    return 0 if payload["foreign_total"] == 0 and payload["cite_miss_total"] == 0 else 2


def cmd_workers(args: argparse.Namespace) -> int:
    base = f"http://127.0.0.1:{args.port}"
    questions = args.questions or DEFAULT_QUESTIONS
    report = {"levels": []}
    for n in parse_int_list(args.workers):
        tag = f"n{n}"
        log_path = LOGS / f"v139_worker_{tag}.log"
        proc = start_server(args.port, n, log_path)
        try:
            if not wait_health(base, args.start_timeout):
                log(f"worker={n} 启动超时，见 {log_path.name}")
                report["levels"].append({"workers": n, "started": False,
                                         "log": log_path.name})
                continue
            time.sleep(3)  # 等子进程稳定
            pids = descendants(proc.pid)
            snap0 = {"pids": pids, "listen": listening_pids(args.port),
                     "procs": [p for p in (_proc_snapshot(x) for x in pids) if p]}
            token = login(base, args.username, args.password)
            cli = Client(base, token, args.timeout)
            total = max(args.requests_per_worker * n, 8)
            log(f"worker={n} 预热：{total} 条（并发 {min(n * 2, 8)}）")
            results = run_batch(cli, questions, total, min(n * 2, 8), f"w{n}")
            warmed = summarize_run(results, results[0]["wall_s"] if results else 0)
            time.sleep(1)
            pids2 = descendants(proc.pid)
            snap1 = {"pids": pids2, "listen": listening_pids(args.port),
                     "procs": [p for p in (_proc_snapshot(x) for x in pids2) if p]}
            level = {
                "workers": n,
                "started": True,
                "log": log_path.name,
                "pid_tree_before": snap0,
                "pid_tree_after": snap1,
                "process_count_before": len(snap0["procs"]),
                "process_count_after": len(snap1["procs"]),
                "listen_pids_before": snap0["listen"],
                "listen_pids_after": snap1["listen"],
                "total_rss_before_mb": round(sum(p["rss_mb"] for p in snap0["procs"]), 1),
                "total_rss_after_mb": round(sum(p["rss_mb"] for p in snap1["procs"]), 1),
                "warm_run": warmed,
            }
            report["levels"].append(level)
            print(json.dumps(level, ensure_ascii=False, indent=2))
        finally:
            kill_tree(proc)
            time.sleep(2)
            alive = [p for p in descendants(proc.pid) if psutil.pid_exists(p)]
            log(f"worker={n} 进程清理：残留 {len(alive)} 个，端口监听 {listening_pids(args.port)}")
            time.sleep(3)
    out = LOGS / f"v139_workers_{datetime.now().strftime('%H%M%S')}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"多 worker 报告：{out}")
    return 0


def find_server_pid(port: int) -> int | None:
    """按监听端口找服务进程；多 worker 时取共同父进程（supervisor）。"""
    pids = listening_pids(port)
    if not pids:
        return None
    try:
        parents = {psutil.Process(p).ppid() for p in pids}
    except psutil.Error:
        return pids[0]
    if len(parents) == 1:
        parent = parents.pop()
        if parent and parent > 0:
            return parent
    return pids[0]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="v1.39.0 压测/测量脚本")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--port", type=int, default=8000)
        p.add_argument("--username", default="e2e_emp")
        p.add_argument("--password", default="e2e123456")
        p.add_argument("--timeout", type=float, default=300.0)
        p.add_argument("--pid", type=int, default=None,
                       help="服务根进程 PID（默认按端口自动定位）")

    p = sub.add_parser("probe")
    common(p)
    p.add_argument("--question", default=None)
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("concurrent")
    common(p)
    p.add_argument("--levels", default="1,4,8,16")
    p.add_argument("--requests", type=int, default=40)
    p.add_argument("--sample-interval", type=float, default=2.0)
    p.add_argument("--cool-down", type=float, default=3.0)
    p.add_argument("--questions", nargs="*", default=None)
    p.set_defaults(func=cmd_concurrent)

    p = sub.add_parser("soak")
    common(p)
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--minutes", type=float, default=30.0)
    p.add_argument("--think-time", type=float, default=0.0)
    p.add_argument("--sample-interval", type=float, default=5.0)
    p.add_argument("--questions", nargs="*", default=None)
    p.set_defaults(func=cmd_soak)

    p = sub.add_parser("crosstalk")
    common(p)
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--rounds", type=int, default=2)
    p.add_argument("--questions", nargs="*", default=None)
    p.set_defaults(func=cmd_crosstalk)

    p = sub.add_parser("workers")
    common(p)
    p.add_argument("--workers", default="1,2,4")
    p.add_argument("--requests-per-worker", type=int, default=4)
    p.add_argument("--start-timeout", type=float, default=300.0)
    p.add_argument("--questions", nargs="*", default=None)
    p.set_defaults(func=cmd_workers)

    args = ap.parse_args(argv)
    LOGS.mkdir(parents=True, exist_ok=True)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        log("收到中断，退出")
        return 130
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
