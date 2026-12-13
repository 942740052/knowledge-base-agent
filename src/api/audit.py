"""审计日志中间件（阶段3 生产化）：所有非 GET 的 /api/* 请求落 audit_log。

who / when / where / what 四要素：
- who：Authorization 头还原（verify_token，middleware 里拿不到 Depends）；
- when：UTC ISO 时间戳；
- where：客户端 IP + User-Agent；
- what：method+path 为 action（登录接口特化为 "login"），resource 记请求路径；
- before/after 本阶段占位留 null（diff 级审计后续阶段补）。

append-only：audit_log 由触发器禁 UPDATE/DELETE（db.init_db 建）。
静默失败：审计写入异常只打日志，绝不阻断业务请求。
"""

from datetime import UTC, datetime

from fastapi import FastAPI, Request

from api.auth_jwt import verify_token
from api.deps import get_cfg
from db import get_conn

# 登录接口 action 特化（语义化，便于按 action 检索）
_SPECIAL_ACTIONS = {
    "/api/auth/login": "login",
    "/api/auth/register": "register",
    "/api/auth/refresh": "refresh",
}


def register(app: FastAPI) -> None:
    """在 create_app 里注册审计中间件（紧随缓存中间件的风格）。"""
    db_path = get_cfg().db_path_abs  # 注册期取一次（业务库路径静态）

    @app.middleware("http")
    async def audit_middleware(request: Request, call_next):
        try:
            path = request.url.path
            if (
                request.method != "GET"
                and path.startswith("/api")
                and path != "/api/health"
            ):
                # who：能还原登录态就记，否则 null（匿名 / 登录本身）
                authz = request.headers.get("authorization", "")
                user = None
                if authz.lower().startswith("bearer "):
                    user = verify_token(authz[7:].strip())
                conn = get_conn(db_path)
                try:
                    with conn:
                        conn.execute(
                            "INSERT INTO audit_log"
                            " (ts_utc, user_id, username, ip, ua, action, resource,"
                            "  before_json, after_json)"
                            " VALUES (?,?,?,?,?,?,?,?,?)",
                            (
                                datetime.now(UTC).isoformat(timespec="seconds"),
                                user["id"] if user else None,
                                user["username"] if user else None,
                                request.client.host if request.client else None,
                                request.headers.get("user-agent"),
                                _SPECIAL_ACTIONS.get(path, f"{request.method} {path}"),
                                path,
                                None,
                                None,
                            ),
                        )
                finally:
                    conn.close()
        except Exception as e:  # noqa: BLE001 —— 审计失败不阻断请求
            print(f"[audit] 审计写入失败（降级跳过）：{e}")
        return await call_next(request)
