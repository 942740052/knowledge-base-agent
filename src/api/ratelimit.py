"""演示模式额度熔断（阶段3 演示环境）：KB_DEMO_MODE=1 时对 POST /api/chat 按 IP 限流。

每分钟 10 次、每日（UTC 日）50 次，超限返回 429 + Retry-After。
计数落系统临时目录 SQLite（kb_demo_rate.db，可用 KB_DEMO_RATE_DB 覆盖，
测试隔离用），不进业务数据卷；过期桶惰性清理。非 demo 模式 register()
直接返回、不注册中间件，零运行时开销。审计失败不阻断请求，限流同理：
SQLite 异常时放行（降级纪律，额度熔断不能反过来打挂演示服务）。
"""

import os
import sqlite3
import tempfile
import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

RATE_PER_MINUTE = 10
RATE_PER_DAY = 50


def _db_path() -> str:
    return os.environ.get("KB_DEMO_RATE_DB") or os.path.join(
        tempfile.gettempdir(), "kb_demo_rate.db")


def register(app: FastAPI) -> None:
    """在 create_app 里注册（审计中间件之后，仅 demo 生效）。"""
    if os.environ.get("KB_DEMO_MODE", "") != "1":
        return
    db_path = _db_path()

    @app.middleware("http")
    async def demo_ratelimit(request: Request, call_next):
        # 只熔断问答入口（SSE 与普通 chat 同为 POST /api/chat 一条路径）
        if request.method != "POST" or request.url.path != "/api/chat":
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        now = int(time.time())
        minute_bucket = now // 60
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        try:
            conn = sqlite3.connect(db_path)
            try:
                conn.executescript(
                    "CREATE TABLE IF NOT EXISTS demo_rate_minute"
                    " (ip TEXT, bucket INTEGER, cnt INTEGER,"
                    "  PRIMARY KEY (ip, bucket));"
                    "CREATE TABLE IF NOT EXISTS demo_rate_day"
                    " (ip TEXT, day TEXT, cnt INTEGER,"
                    "  PRIMARY KEY (ip, day));"
                )
                # 惰性清理过期桶（上上分钟之前的分钟桶 / 非今天的日桶）
                conn.execute("DELETE FROM demo_rate_minute WHERE bucket < ?",
                             (minute_bucket - 2,))
                conn.execute("DELETE FROM demo_rate_day WHERE day != ?", (day,))
                m_cnt = conn.execute(
                    "SELECT cnt FROM demo_rate_minute WHERE ip=? AND bucket=?",
                    (ip, minute_bucket)).fetchone()
                d_cnt = conn.execute(
                    "SELECT cnt FROM demo_rate_day WHERE ip=? AND day=?",
                    (ip, day)).fetchone()
                m_cnt = m_cnt[0] if m_cnt else 0
                d_cnt = d_cnt[0] if d_cnt else 0
                if m_cnt >= RATE_PER_MINUTE:
                    retry = 60 - (now % 60) + 1
                    return JSONResponse(
                        {"detail": "演示模式请求过于频繁，请稍后再试"},
                        status_code=429, headers={"Retry-After": str(retry)})
                if d_cnt >= RATE_PER_DAY:
                    retry = 86400 - (now % 86400) + 1
                    return JSONResponse(
                        {"detail": "演示模式当日额度已用尽，请明天再试"},
                        status_code=429, headers={"Retry-After": str(retry)})
                with conn:
                    conn.execute(
                        "INSERT INTO demo_rate_minute (ip, bucket, cnt)"
                        " VALUES (?,?,1) ON CONFLICT(ip, bucket)"
                        " DO UPDATE SET cnt = cnt + 1", (ip, minute_bucket))
                    conn.execute(
                        "INSERT INTO demo_rate_day (ip, day, cnt)"
                        " VALUES (?,?,1) ON CONFLICT(ip, day)"
                        " DO UPDATE SET cnt = cnt + 1", (ip, day))
            finally:
                conn.close()
        except Exception as e:  # noqa: BLE001 —— 限流存储异常放行，不阻断演示
            print(f"[ratelimit] 限流计数失败（降级放行）：{e}")
        return await call_next(request)
