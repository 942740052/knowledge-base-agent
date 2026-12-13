"""FastAPI 网关入口（v1.1 演进，阶段 1，LLD §1.10.4）。

组装：CORS 中间件 + 路由注册（auth/chat/sessions/docs/admin）+ 健康检查 +
静态托管 `frontend/dist`（存在时）。JWT 鉴权中间件（get_current_user /
require_admin）在此定义，业务内核（agent/auth/db/document 等）原样复用。
启动：`uvicorn src.api.app:app --port 8000`。

阶段3 演示环境：`KB_DEMO_MODE=1` 时路由级裁剪——只注册白名单路由
（health / chat / knowledge / kb 列表 + models / agents / docs 的 **GET 只读**），
其余写/管理路由（含 auth）不注册、访问自然 404；并对 POST /api/chat
启用按 IP 额度熔断（api/ratelimit.py：每分钟 10 次 / 每日 50 次）。
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent  # api/ 的父目录 = src/
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.deps import get_cfg


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期（v1.12.0）：启动自动化调度器守护线程（在线且开启时）。

    v1.28.0：启动前做配置校验——关键配置缺失/非法直接抛错，进程起不来，
    避免运行到第一次问答才炸。

    说明：`get_cfg()` 在缺密钥时会**静默降级为离线模式**（v1.x 既有行为），
    因此这里必须校验「在线配置」本身，否则缺密钥永远发现不了。
    仅当显式设置 `KB_ALLOW_OFFLINE=1`（测试/纯离线演示）时跳过密钥必填，
    数值/枚举类校验始终执行。
    """
    import os

    from config import load_config, validate_config

    allow_offline = os.environ.get("KB_ALLOW_OFFLINE", "") == "1"
    validate_config(load_config(offline=False), require_keys=not allow_offline)

    cfg = get_cfg()

    # v1.40.0（F-05，冻结期例外/用户授权）：app.db 启动期维护。
    # 默认只做 PRAGMA optimize（毫秒级）；业务历史保留与 VACUUM 均默认关闭。
    from db import cleanup_old_records, init_db, optimize_db, vacuum_db
    init_db(cfg.db_path_abs)
    if cfg.db_optimize_on_startup:
        try:
            optimize_db(cfg.db_path_abs)
        except Exception as e:  # noqa: BLE001 —— 维护失败不阻断启动
            print(f"[db] PRAGMA optimize 跳过：{e}")
    if cfg.db_retention_days > 0 or cfg.db_retention_max_rows > 0:
        try:
            cleaned = cleanup_old_records(
                cfg.db_path_abs, days=cfg.db_retention_days,
                max_rows=cfg.db_retention_max_rows, batch=cfg.db_retention_batch)
            print(f"[db] 保留策略清理：{cleaned}")
        except Exception as e:  # noqa: BLE001
            print(f"[db] 保留策略清理跳过：{e}")
    if cfg.db_vacuum_on_startup:
        try:
            info = vacuum_db(cfg.db_path_abs)
            print(f"[db] VACUUM：{info}")
        except Exception as e:  # noqa: BLE001
            print(f"[db] VACUUM 跳过：{e}")

    from automation.scheduler import start_scheduler
    start_scheduler(cfg)
    yield
    # 调度器为 daemon 线程，进程退出自动结束，无需显式停止


class SPAStaticFiles(StaticFiles):
    """history 路由回退：静态文件未命中时回退 index.html（/api 前缀除外，保持 API 404 语义）"""

    async def get_response(self, path: str, scope):
        try:
            resp = await super().get_response(path, scope)
        except StarletteHTTPException as e:
            if e.status_code != 404:
                raise
            resp = None
        if (resp is None or resp.status_code == 404) and not scope.get("path", "").startswith("/api"):
            return await super().get_response("index.html", scope)
        if resp is None:
            raise StarletteHTTPException(404)
        return resp


def include_readonly(app: FastAPI, router: APIRouter, prefix: str, tags: list[str]) -> None:
    """只挂载源 router 的**只读**路由（演示环境用）。

    遍历 `router.routes`，仅收录「含 GET 且不含任何写方法」的路由——HEAD /
    OPTIONS 与 GET 同路由一并保留；POST / PUT / PATCH / DELETE 一律不重建，
    因此写接口在演示环境仍然 404/405（不是 403 拦截，攻击面直接消失）。
    重建到新 APIRouter 后再统一 include，避免把写路由挂进全局路由表。
    """
    write_methods = {"POST", "PUT", "PATCH", "DELETE"}
    readonly = APIRouter()
    for route in router.routes:
        methods = getattr(route, "methods", None) or set()
        if "GET" not in methods or methods & write_methods:
            continue
        readonly.add_api_route(
            route.path,
            route.endpoint,
            methods=["GET"],
            name=route.name,
            tags=tags,
            response_model=getattr(route, "response_model", None),
            dependencies=getattr(route, "dependencies", None),
        )
    app.include_router(readonly, prefix=prefix, tags=tags)


def create_app() -> FastAPI:
    app = FastAPI(
        title="知库 · 企业知识库 Agent API",
        version="1.1.0",
        description="前后端分离演进（v1.1）——REST + SSE 网关，业务内核复用",
        lifespan=lifespan,
    )

    # 缓存策略（v1.5.1 根治浏览器缓存旧版入口）：HTML 入口禁强缓存（每次协商校验，
    # 发新版立即生效）；/assets/ 文件名含内容 hash，可安全长缓存一年
    @app.middleware("http")
    async def cache_control(request: Request, call_next):
        resp = await call_next(request)
        ct = resp.headers.get("content-type", "")
        if ct.startswith("text/html"):
            resp.headers["Cache-Control"] = "no-cache"
        elif request.url.path.startswith("/assets/"):
            resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp

    # 审计日志（阶段3 生产化）：非 GET /api/* 请求落 audit_log（append-only）
    from api.audit import register as register_audit
    register_audit(app)

    # 演示模式额度熔断（阶段3 演示环境）：仅 KB_DEMO_MODE=1 生效，
    # 非 demo 零开销；注册在审计之后 → 被熔断的请求不会再落审计
    from api.ratelimit import register as register_ratelimit
    register_ratelimit(app)

    # CORS（v1.50.1 安全专项收紧）：默认同源（前端由本服务静态托管，无需跨域）；
    # 需要跨域部署时通过环境变量 CORS_ORIGINS 配置逗号分隔白名单。
    # "*" 与 allow_credentials=True 组合本就无效（浏览器规范禁止），
    # 全放行只会误导配置者，改为显式白名单口径。
    _cors_origins = [
        o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 阶段3 演示环境：KB_DEMO_MODE=1 时路由级裁剪——只注册白名单路由，
    # 未注册的写/管理路由自然 404（不是 403 拦截，攻击面直接消失）。
    # 白名单：/api/health（下方无条件注册）、chat 问答（含检索参数默认值 /
    # 用量等 chat 辅助只读接口）、知识检索只读（knowledge GET、kb 列表），
    # 以及前端首屏依赖的元数据只读路由——models / agents / docs 的 GET
    # （经 include_readonly 挂载，上传 / 删除 / 改配置等写接口仍不注册）。
    # sessions / admin / auth 等全部不注册；演示无需登录，
    # get_current_user 经 dependency_overrides 注入匿名演示用户
    # （admin 角色，保证库列表 / 默认模型行可见，最小改动）。
    demo_mode = os.environ.get("KB_DEMO_MODE", "") == "1"
    from api import chat, knowledge
    from api import kb as kb_registry
    from api.deps import get_current_user
    if demo_mode:
        from api import agents, docs, models
        app.include_router(chat.router, prefix="/api", tags=["chat"])
        app.include_router(knowledge.router, prefix="/api/knowledge", tags=["knowledge"])
        app.include_router(kb_registry.router, prefix="/api/kbs", tags=["knowledge"])
        # 前端 ChatView 首屏要读模型目录 / 智能体列表 / 文档列表，
        # 演示环境只放行 GET，写入口（上传文档、智能体 CRUD）保持未注册
        include_readonly(app, models.router, "/api/models", ["models"])
        include_readonly(app, agents.router, "/api/agents", ["agents"])
        include_readonly(app, docs.router, "/api/docs", ["docs"])
        app.dependency_overrides[get_current_user] = lambda: {
            "id": 0, "username": "demo", "role": "admin"}
    else:
        from api import (
            admin,
            agents,
            artifacts,
            auth,
            automations,
            docs,
            eval_sets,
            eval_tasks,
            favorites,
            mcp_services,
            memories,
            model_configs,
            models,
            notifications,
            search_providers,
            sessions,
            skills,
            spaces,
            timings,
            wiki,
        )
        from api import (
            tools as toolsreg,
        )
        app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
        app.include_router(chat.router, prefix="/api", tags=["chat"])
        app.include_router(sessions.router, prefix="/api/sessions", tags=["sessions"])
        app.include_router(docs.router, prefix="/api/docs", tags=["docs"])
        app.include_router(docs.chunk_router, prefix="/api/chunks", tags=["docs"])
        app.include_router(docs.task_router, prefix="/api/tasks", tags=["docs"])
        app.include_router(spaces.router, prefix="/api/spaces", tags=["docs"])
        app.include_router(memories.router, prefix="/api/memories", tags=["memories"])
        app.include_router(agents.router, prefix="/api/agents", tags=["agents"])
        app.include_router(models.router, prefix="/api/models", tags=["models"])
        app.include_router(model_configs.router, prefix="/api/model-configs", tags=["models"])
        app.include_router(wiki.router, prefix="/api/wiki", tags=["wiki"])
        app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
        app.include_router(artifacts.router, prefix="/api/artifacts", tags=["artifacts"])
        app.include_router(toolsreg.router, prefix="/api/tools", tags=["tools"])
        # v1.12.0：自动化任务 / 通知中心 / 会话收藏
        app.include_router(automations.router, prefix="/api/automations", tags=["automations"])
        app.include_router(notifications.router, prefix="/api/notifications", tags=["notifications"])
        app.include_router(favorites.router, prefix="/api/favorites", tags=["favorites"])
        # v1.13.0：集成中心（MCP 服务注册中心 / 联网搜索提供商）
        app.include_router(mcp_services.router, prefix="/api/mcp-services", tags=["integrations"])
        app.include_router(search_providers.router, prefix="/api/search-providers", tags=["integrations"])
        # v1.19.4：技能注册（内置 + 管理员自定义）
        app.include_router(skills.router, prefix="/api/skills", tags=["skills"])
        # v1.16.0：知识库语义搜索（对齐 WeKnora knowledge-search）
        app.include_router(knowledge.router, prefix="/api/knowledge", tags=["knowledge"])
        # v1.17.0：多知识库注册中心
        app.include_router(kb_registry.router, prefix="/api/kbs", tags=["knowledge"])
        # v1.22.0：评测集管理（FR-039 界面化）
        app.include_router(eval_sets.router, prefix="/api/eval-sets", tags=["eval"])
        # v1.28.0：评测异步任务（提交返回 task_id + 轮询进度/结果）
        app.include_router(eval_tasks.router, prefix="/api", tags=["eval"])
        app.include_router(timings.router, prefix="/api/timings", tags=["observability"])

    @app.get("/api/health")
    def health():
        return {"status": "ok", "offline": get_cfg().offline}

    # 静态托管前端 SPA 构建产物（阶段 2 落地后启用）；SPAStaticFiles 支持 history 路由刷新
    dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
    if dist.exists():
        app.mount("/", SPAStaticFiles(directory=str(dist), html=True), name="spa")

    return app


app = create_app()
