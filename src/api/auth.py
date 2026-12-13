"""认证路由（v1.1 演进，LLD §1.10.4）。

`POST /api/auth/login` / `register`：bcrypt 校验 → 签发 JWT（`api.auth_jwt`
权威实现，v1.2 起唯一形态）。注册角色固定 employee（对齐现策略）。

阶段3 生产化：
- 登录失败锁定：同用户名连续失败 5 次锁 15 分钟（SQLite login_attempt 持久）；
- 双令牌：access（2h）+ refresh（7d），POST /api/auth/refresh 换发新 access。
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.auth_jwt import create_refresh_token, create_token, verify_refresh_token
from api.deps import get_cfg

router = APIRouter()


def _public_user(user: dict) -> dict:
    """脱敏用户对象：绝不把 password_hash 返回给客户端（企业级接口口径）。"""
    return {k: user.get(k) for k in ("id", "username", "role", "created_at")}


class LoginBody(BaseModel):
    username: str
    password: str


class RegisterBody(BaseModel):
    username: str
    password: str


class RefreshBody(BaseModel):
    refresh: str


@router.post("/login")
def login(body: LoginBody):
    from auth import clear_failures, is_locked, login as auth_login, record_login_failure
    db_path = get_cfg().db_path_abs
    username = body.username.strip()
    if is_locked(db_path, username):
        # 锁定窗口内直接拒绝（阶段3 生产化：防暴力破解）
        raise HTTPException(423, "账号已锁定，请15分钟后再试")
    user = auth_login(db_path, username, body.password)
    if user is None:
        record_login_failure(db_path, username)
        # 统一文案（防枚举），对齐接口设计说明书 §8.3
        raise HTTPException(401, "用户名不存在或密码错误")
    clear_failures(db_path, username)
    return {
        "token": create_token(user),
        "refresh": create_refresh_token(user),
        "user": _public_user(user),
    }


@router.post("/register")
def register(body: RegisterBody):
    from auth import register as auth_register
    try:
        user = auth_register(
            get_cfg().db_path_abs, body.username.strip(), body.password, role="employee"
        )
    except ValueError as e:
        raise HTTPException(400, str(e))
    # 注册即登录：签发 JWT（对齐 Web 注册行为）
    return {
        "token": create_token(user),
        "refresh": create_refresh_token(user),
        "user": _public_user(user),
    }


@router.post("/refresh")
def refresh(body: RefreshBody):
    """refresh 令牌换发新 access（阶段3 生产化）：typ 必须为 "refresh"。"""
    user = verify_refresh_token(body.refresh)
    if user is None:
        raise HTTPException(401, "refresh 令牌无效或已过期")
    return {"token": create_token(user)}
