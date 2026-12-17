"""API 依赖共享（v1.1 演进，阶段 1，LLD §1.10.4）。

get_cfg / get_current_user / require_admin 集中在此，避免 `api/app.py` 与
各路由模块互相 import 造成循环导入。测试 monkeypatch 点也在此。
"""

import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent  # api/ 的父目录 = src/
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from api.auth_jwt import verify_token
from config import load_config as _load_config

_security = HTTPBearer(auto_error=False)


def get_cfg():
    """API 配置（在线/离线自动降级，语义与 config.load_config 一致）。"""
    if os.getenv("KB_ALLOW_OFFLINE") == "1":
        return _load_config(offline=True)
    online = _load_config(offline=False)
    if online.chat_credential and online.siliconflow_api_key:
        return online
    return _load_config(offline=True)


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(_security),
) -> dict:
    """JWT 鉴权依赖：解析 `Authorization: Bearer <token>` → 还原 {id, username, role}。"""
    if cred is None:
        raise HTTPException(401, "未提供认证令牌")
    user = verify_token(cred.credentials)
    if user is None:
        raise HTTPException(401, "登录已过期或令牌无效")
    return user


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    """RBAC 依赖：非 admin 访问管理接口 → 403（对齐 auth.has_permission 矩阵）。"""
    from auth import has_permission
    if not has_permission(user, "upload"):
        raise HTTPException(403, "权限不足：需要管理员")
    return user
