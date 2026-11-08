# FastAPI 兜底错误吞掉原因、500 响应缺 CORS 头（前端误报"后端没启动"）

> 沉淀时间：2026-10-25
> 项目：数据分析 Agent（Text2SQL · 项目 C）
> 版本：FastAPI + Starlette（uvicorn），前端 Vue 3 + 原生 fetch 读 SSE

---

## 适用场景

前后端**跨源**部署（前端 :5174，后端 :8010，刻意不配 dev 代理来验证 CORS），
后端有全局异常处理器，前端用 `fetch` 读 `text/event-stream`。

## 现象

点"开始提问"→ 前端弹"**流式连接失败，请确认后端已启动**"，而后端：

- `GET /api/health` 返回 200，登录也成功 —— 后端明明活着；
- 后端日志有 `POST /api/ask/stream 500` + `ConfigError: 在线模式需要环境变量 DT_DEEPSEEK_API_KEY`。

也就是：**后端返回了 500 且带可读原因，但浏览器一个字节都没读到。**

## 坑一（根因）：`Exception` 兜底处理器在 CORS 中间件之外

Starlette 的中间件顺序是固定的，`app.add_exception_handler(Exception, ...)` 会被挂到
**最外层**的 `ServerErrorMiddleware`，而 `CORSMiddleware` 在它**里面**：

```
ServerErrorMiddleware        ← Exception 处理器在这层
  └─ CORSMiddleware          ← 正常响应经过这里加 ACAO
       └─ ExceptionMiddleware ← ApiError / HTTPException 处理器在这层
            └─ 你的路由
```

所以**未捕获异常**（500）的响应**不经过** CORSMiddleware → 缺
`Access-Control-Allow-Origin` → 浏览器按 CORS 规则**直接拒收响应体** →
`fetch` 抛 `TypeError: Failed to fetch` → 前端只能归为"网络层失败"。

### 30 秒判定实验

同一个后端，对比两类错误响应的头：

```powershell
# 401：走 ApiError 处理器（在 CORS 内）
curl.exe -s -i -X POST 'http://127.0.0.1:8010/api/ask' `
  -H 'Origin: http://127.0.0.1:5174' -H 'Content-Type: application/json' -d '{}'
# → access-control-allow-origin: http://127.0.0.1:5174   ✅

# 500：走 Exception 兜底（在 CORS 外）
# → 没有任何 access-control-* 头                        ❌
```

**"状态码对了、头缺了"就是同一个病**。同理，`StreamingResponse` 的 500 也一样。

## 坑二：兜底处理器把可解释的配置错误统一吞成"服务内部错误"

```python
@application.exception_handler(Exception)
async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled api error: %s", exc)
    return JSONResponse(status_code=500, content={"code": "internal_error",
                                                  "message": "服务内部错误，请稍后重试"})
```

`ConfigError`（缺 key、缺密钥、路径越界这类**可解释、可操作**的失败）被一律降级成
"服务内部错误"，用户拿不到"缺哪个环境变量"这条最关键的信息。

## 坑三：前端把 HTTP 层失败一律说成"后端没启动"

```js
} catch (error) {
  if (error instanceof ApiError) throw error
  throw new ApiError('network_error', '流式连接失败，请确认后端已启动')  // ❌ 断言过头
}
```

`catch` 走到这里的原因至少有三种（进程没起、连接被掐断、**错误响应被浏览器拦掉**），
文案却只指名第一种，把排查方向带偏（本项目里我先去查了 CORS 和端口，其实后端一直好好的）。

## 修法（三处，缺一不可）

**① 兜底 500 手动补 CORS 头**（按 Origin 白名单回显，别用 `*`，因为有 credentials）：

```python
def _cors_headers(request: Request) -> dict[str, str]:
    origin = request.headers.get("origin")
    settings = getattr(request.app.state, "settings", None)
    allowed = tuple(getattr(settings, "cors_origins", ()) or ())
    if origin and origin in allowed:
        return {"Access-Control-Allow-Origin": origin,
                "Access-Control-Allow-Credentials": "true",
                "Vary": "Origin"}
    return {}

@application.exception_handler(Exception)
async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled api error: %s", exc)
    return JSONResponse(status_code=500,
                        content=error_body("internal_error", "服务内部错误，请稍后重试"),
                        headers=_cors_headers(request))
```

**② 把可解释的失败从"依赖注入期裸抛"改成 ApiError**（走 CORS 内的处理器，且能带具体 message）：

```python
def get_llm(request: Request) -> Any:
    cached = getattr(request.app.state, "llm", None)
    if cached is not None:
        return cached
    try:
        llm = build_llm(get_settings(request))
    except AppError as exc:                       # ConfigError 等
        raise ApiError("internal_error", str(exc),
                       detail="后端配置缺失，请检查环境变量后重启服务") from exc
    request.app.state.llm = llm
    return llm
```

结果：前端能读到 `{"message":"在线模式需要环境变量 DT_DEEPSEEK_API_KEY",
"detail":"后端配置缺失，请检查环境变量后重启服务"}`。

**③ 前端文案只描述"事实"，不猜原因**：

```js
throw new ApiError('network_error',
  '没有收到服务端响应（连接中断或后端异常），请查看后端日志后重试')
```

并把后端 `detail` 单独渲染在 message 下面（一行小字），用户一眼知道下一步做什么。

## 回归测试（必须锁住，否则下次又改回去）

```python
def test_llm_config_error_is_readable_and_cors_friendly(settings):
    online = replace(settings, offline=False, deepseek_api_key=None,
                     cors_origins=["http://127.0.0.1:5174"])
    client = TestClient(create_app(online))
    token = _login(client, "admin")
    r = client.post("/api/ask", json={"question": "已完成的订单有多少单"},
                    headers={**token, "Origin": "http://127.0.0.1:5174"})
    assert r.status_code == 500
    assert "DT_DEEPSEEK_API_KEY" in r.json()["message"]        # 原因具体
    assert r.json()["detail"]                                   # 有操作提示
    assert r.headers["access-control-allow-origin"] == "http://127.0.0.1:5174"  # 头在
```

## 通用原则

1. **错误响应也是响应**：CORS、认证头、缓存头在错误路径上同样要成立 —— 只测 happy path 必漏。
2. **异常处理器的位置决定它能看见什么**：框架把 `Exception` 处理器放在最外层是有原因的，
   那就得自己补齐过滤链本该做的事（补 CORS 头）。
3. **错误文案不要替用户下结论**：写"我没收到响应"，不写"你没开服务"。前者让人查日志，
   后者让人白折腾半小时。
4. **能定位到根因的信息（环境变量名、缺的配置项）必须透出**，笼统的"服务内部错误"只在
   真的未知异常时用。

## 相关

- 项目内决策记录：`数据分析Agent-text2sql-agent/docs/框架-framework/决策记录-decisions.md` ADR-D14
- 接口契约：`docs/设计-design/接口设计说明书-api.md` §3.3（500 的两条硬约束）
- 姊妹坑：[FastAPI分层与测试隔离三坑](./FastAPI分层与测试隔离三坑-fastapi-layering-and-test-isolation.md)