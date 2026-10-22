"""FastAPI 网关包（v1.1 演进，阶段 1，LLD §1.10.4）。

业务内核（agent/retrieval/qa/document/auth/db）原样复用，本包只做：
REST + SSE 路由、JWT 鉴权中间件、CORS、静态托管。

注意：不导出 FastAPI 实例（`from .app import app` 会遮蔽 `api.app` 子模块名，
导致 `import api.app` 解析到实例而非模块——测试/导入均受影响）。
启动：`uvicorn src.api.app:app`。
"""
