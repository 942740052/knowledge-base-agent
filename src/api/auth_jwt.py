"""JWT 签发/校验——API 网关侧权威实现（v1.1 引入，v1.2 起 web 侧随 Streamlit 移除后归一于此）。

职责：登录态无状态化——登录成功签发 HS256 签名 JWT（含用户信息 + 24h 过期），
前端存 localStorage，每次请求经 `Authorization: Bearer <token>` 头携带，
deps.get_current_user 调 verify_token 校验还原登录态（过期 / 篡改自动 401）。

密钥：环境变量 `JWT_SECRET`（生产必须配置，不入 Git）；开发默认值仅
供离线自检 / 本地体验——在线模式启动期由 config.validate_config 强制
要求 JWT_SECRET（v1.50.1 安全专项），缺失即启动失败，不再静默回退。
"""

import os
from datetime import UTC, datetime, timedelta

import jwt

JWT_ALG = "HS256"          # 签名算法
TOKEN_TTL_HOURS = 24       # 令牌有效期（小时）
DEFAULT_SECRET = "zhiku-jwt-dev-secret-0123456789abcdef"  # 32 字节；仅离线自检兜底（在线模式启动校验强制 JWT_SECRET）


def _secret(secret: str | None) -> str:
    """解析签名密钥：显式传参 > 环境变量 JWT_SECRET > 离线自检默认值。"""
    return secret or os.getenv("JWT_SECRET") or DEFAULT_SECRET


def create_token(user: dict, secret: str | None = None) -> str:
    """签发 JWT（HS256）：payload 含用户标识 + 签发/过期时间。

    Args:
        user: 登录用户 dict（须含 id / username / role，来自 auth.login/register）。
        secret: 签名密钥，缺省取环境变量或开发默认值。

    Returns:
        可 URL 安全的 JWT 字符串。
    """
    now = datetime.now(UTC)
    payload = {
        "sub": str(user["id"]),       # subject：用户 ID
        "username": user["username"],
        "role": user["role"],
        "iat": int(now.timestamp()),  # 签发时间
        "exp": now + timedelta(hours=TOKEN_TTL_HOURS),  # 过期时间
    }
    return jwt.encode(payload, _secret(secret), algorithm=JWT_ALG)


def verify_token(token: str, secret: str | None = None) -> dict | None:
    """校验 JWT：签名 + 过期时间。

    Returns:
        成功还原 `{id, username, role}`；过期 / 篡改 / 格式错误 / 密钥不符
        任一异常统一返回 None（调用方视为未登录）。
    """
    try:
        payload = jwt.decode(
            token,
            _secret(secret),
            algorithms=[JWT_ALG],
            options={"verify_exp": True},
        )
    except Exception:  # noqa: BLE001 —— 任何校验失败一律视为未登录
        return None
    return {
        "id": int(payload.get("sub")),
        "username": payload.get("username"),
        "role": payload.get("role"),
    }
