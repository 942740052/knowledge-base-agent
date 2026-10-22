"""认证路由（v1.1 演进，LLD §1.10.4）。

`POST /api/auth/login` / `register`：bcrypt 校验 → 签发 JWT（与 Streamlit
双形态共用 `web.auth_jwt`，令牌互认）。注册角色固定 employee（对齐现策略）。
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.deps import get_cfg
from api.auth_jwt import create_token

router = APIRouter()


class LoginBody(BaseModel):
    username: str
    password: str


class RegisterBody(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginBody):
    from auth import login as auth_login
    user = auth_login(get_cfg().db_path_abs, body.username.strip(), body.password)
    if user is None:
        # 统一文案（防枚举），对齐接口设计说明书 §8.3
        raise HTTPException(401, "用户名不存在或密码错误")
    return {"token": create_token(user), "user": user}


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
    return {"token": create_token(user), "user": user}
