# Python logging 模块级初始化坑：自定义 get_logger 缓存短路导致日志不落文件

> 沉淀日期：2026-10-20（毕设知识库 Agent v0.4.7 收口 FR-037 时发现）
> 适用场景：任何用「自定义 get_logger 封装 + 模块级 logger = get_logger(name)」模式的项目（FastAPI / LangGraph / CLI 工具皆同）

## 一、现象

毕设项目 FR-037「日志可查可追踪」收口验收时发现：**`logs/run.log` 里只有 main 模块的启动/入库日志，agent 编排链路（意图路由、8 处降级 WARN、审计失败）的日志一行都没有**——而控制台上明明能看到这些日志在打。

即：**日志进了控制台，但没进文件**。看起来「有日志」，实际文件层面全是缺口。

## 二、根因（三个坑叠加）

### 坑 1：模块级初始化 + 配置缓存短路

封装函数常见写法（本项目的 v0.4.6 及之前版本）：

```python
_configured: set[str] = set()  # 已完成配置的日志名

def get_logger(name, log_file=None):
    logger = logging.getLogger(name)
    if name in _configured:
        return logger          # ← 短路：后续调用直接返回
    # ...挂 console handler、挂 file handler...
    if log_file:               # 挂文件 handler
        ...
    _configured.add(name)
    return logger
```

业务模块在**模块顶层**初始化：

```python
# agent/graph.py（import 时执行，此时拿不到配置里的 log_file）
logger = get_logger("agent.graph")   # 首次调用：只挂了控制台
```

main 启动后再统一补挂文件：

```python
# main.py 启动流程
for name in (...名单...):
    get_logger(name, cfg.log_file_abs)   # ← 被 _configured 短路，文件 handler 永远挂不上
```

**结论：模块级首次调用没有 log_file（import 时机早于配置加载）+ 缓存短路 → 这个 logger 终生只有控制台。**「首次定终身」的封装注定无法支持「先 import、后配置」的真实时序。

### 坑 2：初始化名单与实际 logger 名不一致

`_init_logs` 名单写的是想当然的模块名：

```python
for name in ("document", "retrieval", "qa", "guard", "agent", "eval", "main"):
```

而模块实际用的名字是 `agent.graph`、`agent.tools`、`qa.generator`、`retrieval.hybrid`……**名单里的名字一个都没被用过**——即使没有坑 1，文件 handler 也挂到了无人使用的 logger 上。

教训：**名单必须来自全量 grep `get_logger\(` 的实际调用，不能凭记忆写。**

### 坑 3：原生 logging.getLogger 的隐性兜底行为

部分模块绕过封装直接用原生：

```python
logging.getLogger("utils.retry").warning(...)
```

原生 getLogger 没挂自定义 handler、`propagate=True`（向上传播到父级）——最终落到 root logger 的 lastResort 兜底 handler：**只输出 WARNING 及以上到控制台，INFO 直接吞掉，文件层面更是没有**。

## 三、修复方案（本项目 v0.4.7 实际修复）

### 1. get_logger 语义分离「首配」与「补挂」

```python
def get_logger(name, log_file=None):
    logger = logging.getLogger(name)
    if name not in _configured:
        logger.setLevel(logging.INFO)
        logger.propagate = False
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter(_FORMAT))
        logger.addHandler(console)
        _configured.add(name)          # 只记录「控制台已配」

    if log_file:                        # 文件 handler 每次调用都可补挂
        already = any(
            isinstance(h, logging.FileHandler)
            and Path(h.baseFilename) == Path(log_file).resolve()
            for h in logger.handlers
        )
        if not already:                # 按 baseFilename 幂等（同路径不重复挂）
            Path(log_file).parent.mkdir(parents=True, exist_ok=True)
            fh = logging.FileHandler(log_file, encoding="utf-8")
            fh.setFormatter(logging.Formatter(_FORMAT))
            logger.addHandler(fh)
    return logger
```

要点：
- **控制台首配**只做一次（_configured 缓存继续防重复）
- **文件补挂**独立判断，且按 `baseFilename` 幂等——同一文件只挂一次，不同文件允许追加（多实例/测试场景）
- 两条时序都正确：先 import 后 init（补挂）、先 init 后 import（首配直接带文件）

### 2. 名单对齐实际名字（8 个）

```python
for name in ("main", "agent.graph", "agent.tools", "qa.generator",
             "qa.rewrite", "retrieval.hybrid", "eval.hallucination",
             "utils.retry"):
    get_logger(name, cfg.log_file_abs)
```

### 3. 原生 getLogger 全部统一改走封装

`logging.getLogger("utils.retry")` → `get_logger("utils.retry")`（propagate=False + 双输出 + 可被 _init_logs 补挂）。

## 四、验证方法

```python
# 单测：补挂幂等
logger = get_logger(name)                  # 模拟模块级：无文件
get_logger(name, f1); get_logger(name, f1) # 同路径二次 → 只挂一次
get_logger(name, f2)                        # 异路径 → 可补挂

# 链路测：跑一轮业务后文件能查到路由行
graph.invoke({"question": "你好"}, {"configurable": {"thread_id": "t"}})
assert "意图路由" in Path(log_file).read_text(encoding="utf-8")
```

CLI 实跑铁证：修复后 `logs/run.log` 尾部出现
`2026-10-20 19:55:06 | INFO | agent.graph | 意图路由 → 闲聊：你好`（修复前该行只存在于控制台）。

## 五、通用教训

1. **「首次调用定终身」的 logger 封装是反模式**——Python 模块级代码在 import 时机执行，那时往往还没有配置；封装必须支持后到配置的补挂。
2. **初始化名单用 grep 结果，不要凭印象写**——logger 名是字符串，没有静态检查兜底，名字错了不报错、只是静默丢失。
3. **验收「日志功能」必须打开日志文件看**——控制台有输出 ≠ 文件有留痕；只看控制台会漏掉整个文件层缺口。
4. **别混用原生 getLogger 与自定义封装**——两者 handler/propagate 语义不同，混用的模块日志行为不可预测。
