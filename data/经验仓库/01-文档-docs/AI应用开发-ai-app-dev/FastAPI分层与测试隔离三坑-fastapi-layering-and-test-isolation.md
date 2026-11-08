# FastAPI 分层与测试隔离三坑（api 依赖方向 / app.state 配置注入 / Depends 触发 B008）

> 来源：项目 C「数据分析 Agent（Text2SQL）」P6（2026-10-24）
> 适用：FastAPI + 分层依赖机检 + pytest 多环境隔离的中小型项目
> 一句话：**接口层要不要依赖评测层**、**测试注入的配置为什么没生效**、**Depends 为什么要豁免 lint**——三个都踩过。

---

## 坑 1：`api` 到底能不能 import `eval`？

### 现象

分层机检直接报红：

```
FAIL: 发现 1 处依赖方向违规
  - api\routers\eval_api.py:20: api 不得 import eval（import module=eval）
```

但 `/api/eval` 端点必须调评测，不 import 根本写不出来。

### 根因

框架文档早期把 `api` 与 `eval` 画成**并列的两个末端**（`… ─► chart / report ─► api / eval`），
这条规则在两者都还是占位骨架时成立；一旦 API 要暴露评测能力，就变成"要么违规、要么把编排硬塞进路由层"。

### 做法

把 `api` 明确定性为**边界适配层**（只做协议转换 + 参数校验 + 调用领域服务），允许依赖 `graph` / `eval` / `auth`：

```python
"api": {"errors", "utils", "schemas", "config", "db", "graph", "auth", "eval"},
"eval": {"errors", "utils", "schemas", "config", "db", "graph", "text2sql", "executor"},
```

关键点：
1. **只改一处方向**（api → eval），`eval` 仍不得 import `api`，不是"全放开"；
2. 在规约文档里写明这次修订与理由，并在 ADR 记一条（D11-1），避免下一个人又改回去；
3. 机检脚本的注释里写清"为什么允许"，否则后人只会看到一行白名单。

### 判据

> 边界层依赖服务层是分层**正常方向**；服务层反向依赖边界层才是违规。
> 判断标准不是"两者是否并列"，而是"谁是叶子、谁负责对外协议"。

---

## 坑 2：测试里换了配置，路由却还在读旧缓存

### 现象

测试构造 `create_app(settings_with_tmp_db)`，请求却打到了真实库；或者两个测试互相污染。
看起来像"依赖注入没生效"，实际是**模块级缓存**在作祟：

```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:      # 第一次调用就冻结了
    return load_settings()
```

`create_app(settings)` 传了参数，但路由里 `Depends(get_settings)` 仍返回缓存的第一份。

### 做法

把配置与模型对象挂到 `app.state`，依赖从 `request` 读：

```python
def get_settings(request: Request) -> Settings:
    settings = getattr(request.app.state, "settings", None)
    if settings is None:
        raise ApiError("internal_error", "应用未完成配置装配")
    return settings

def get_llm(request: Request) -> Any:
    cached = getattr(request.app.state, "llm", None)
    if cached is not None:
        return cached
    llm = build_llm(get_settings(request))   # 首次使用时装配，缓存在 app 实例上
    request.app.state.llm = llm
    return llm
```

```python
def create_app(settings: Settings | None = None) -> FastAPI:
    current = settings or load_settings()
    app = FastAPI(...)
    app.state.settings = current
    app.state.llm = None
    ...
```

收益：
- 一个进程内可创建**多套完全隔离**的 app（测试 / 生产 / 演示各一套）；
- 并发下不共享可变状态（配合"每请求新连接 + 新图实例"）；
- `lru_cache` 只保留给真正无状态、与环境无关的东西。

### 连带坑：sqlite 连接与图实例不能共享

- `sqlite3.Connection` 默认 `check_same_thread=True`，FastAPI 同步端点跑在线程池 → **每请求新建、用完关闭**；
- 图编排器内部缓存了 schema 上下文 → 共享实例在并发下会串数据 → **每请求 `build_graph(deps)`**（成本约 1ms）。

---

## 坑 3：`Depends(...)` 写在默认参数里，被 ruff B008 判死

### 现象

```python
def ask(payload: AskRequest, settings: Settings = Depends(get_settings)) -> ...:
```

`ruff check` 报 `B008 Do not perform function call 'Depends' in argument defaults`。
但这就是 FastAPI 的官方写法（`Annotated[T, Depends(...)]` 才是新写法，旧代码一大片默认值写法）。

### 做法

两种方案，按项目规模选：

| 方案 | 写法 | 适合 |
|---|---|---|
| A. 局部豁免（快） | `pyproject.toml` 里 `"src/api/**" = ["B008"]`，注释写清是框架惯用法 | 端点多、团队熟悉 FastAPI |
| B. 统一改 `Annotated` | `settings: Annotated[Settings, Depends(get_settings)]` | 想彻底不豁免 lint |

项目 C 选了 A（并同步在 `src/main.py` 的 Typer 参数上已有同样豁免，风格一致）：

```toml
[tool.ruff.lint.per-file-ignores]
# Typer 的 Option/Argument 必须写在默认值里，属框架惯用法
"src/main.py" = ["B008"]
# FastAPI 的 Depends 同理：依赖注入必须写在默认值里（官方推荐写法）
"src/api/**" = ["B008"]
```

### 教训

> 工具规则与框架惯用法冲突时，**在最小范围豁免 + 写清理由**，不要为了过 lint 把框架写法改成别扭形状。

---

## 附带：SSE 事件别在节点里手写

若在业务节点里直接推事件，CLI 与 API 会各维护一套进度逻辑。更稳的做法是
**图流式产出节点增量**（`stream_mode="updates"`），接口层只做映射：

```python
for node, update in graph.stream(payload, stream_mode="updates"):
    for event, data in map_events(node, update):   # 纯映射表
        yield sse(event, data)
```

好处：事件顺序天然等于执行顺序；新增节点只改映射表；`repair` 这类"契约里没有对应事件"的节点直接不映射即可。

---

## 复用清单（换项目直接照做）

1. 分层机检脚本里，**边界层单向依赖服务层**是允许项，写进白名单并在文档记修订；
2. FastAPI 配置一律走 `app.state`，**禁止模块级 `lru_cache` 装配置**；连接与编排实例每请求新建；
3. `pyproject.toml` 里给 `src/api/**` 豁免 `B008`，并写注释；
4. SSE 用 `stream_mode="updates"` + 映射表，不在业务节点里推事件；
5. 每个坑都在 ADR 落一条，否则下一个人会"修回去"。
