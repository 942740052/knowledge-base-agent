"""JWT 签发/校验——API 网关侧（v1.1 演进，LLD §1.10.4）。

与 `web/auth_jwt.py` 共用同一实现（权威定义在 web 侧）：双端共用 `JWT_SECRET`，
Streamlit（SSR）与 API 签发的令牌**跨形态互认**——共存期两套登录态等价。

此处仅 re-export，避免重复实现（演进方案 §6.2 方案②）。
"""

from web.auth_jwt import DEFAULT_SECRET, TOKEN_TTL_HOURS, create_token, verify_token  # noqa: F401
