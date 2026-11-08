# RAG 链路分段计时与容器化：可复用做法

> 来源：企业知识库 Agent v1.28.0（2026-11-06）。适用场景：多模型串行的 RAG/Agent 链路要先定位耗时，再做容器化/异步化等工程改造。

## 1. 先观测，后建设

没有分段数据就做容器化/CI，等于给黑盒加包装。正确的顺序：

```
埋点（分段计时） → 出剖面（两条路径 + 占比） → 优化/建设 → 回归（行为零差异）
```

剖面的价值不在于「总耗时多少」，而在于**能点名最大的一段**。本项目的结论就是靠剖面改写的：
- 评测口径（无生成）最大段是 **rerank 54.1%**，不是三次模型调用；
- 真实问答口径最大段是 **generate 34.6%**；
- 查询扩展的 +100% 增量里，**69% 是扩展段**（其中一半是上游解码、一半是第二次完整检索）。

## 2. 分段计时的实现要点

### 2.1 段名常量化 + 累加语义

```python
SEGMENTS = ("rewrite","expand","retrieve","fuse","rerank","answerability","generate")
# add(): 同名段累加，而不是覆盖
segments[name] = segments.get(name, 0.0) + ms
```

为什么必须累加：查询扩展会跑**两遍完整检索**（基础检索拒答 → 改写 → 再检索）。如果覆盖，第二遍会把第一遍的耗时吞掉，剖面直接失真。

### 2.2 contextvars 贯穿 + 关闭即空操作

- 每个请求 `start_trace()` 生成 `request_id`，`current()` 取，`reset()` 还原；
- 所有埋点先判断 `current() is None` 就直接 return——关闭开关时开销为 0，行为零差异；
- 线程池任务**不会自动继承** contextvars，必须在任务入口显式 `start_trace`。

### 2.3 落盘与查询

- JSONL 一行一请求（`ts/request_id/kind/question/route/path/total_ms/segments/calls/tokens`），追加写 + 锁；
- 写失败只告警不抛——观测绝不能影响主流程；
- 查询接口：最近 N 条 / 聚合 p50/p95/max / 按 request_id 精确取。

## 3. 读剖面的三个坑

1. **p50 不能相加**。复合段（如 expand 包住了第二次检索）与内部段（retrieve/rerank）重叠，各段 p50 相加会大于 total。要么把复合段拆开，要么在表里注明「不可相加」。
2. **占比要用同一分母**。段占比 = 段 p50 / total p50；跨路径比较时注意 n 不同（本项目的 answerability 在 expand 路径只有 1 条，不能当结论）。
3. **尾部尖刺单独看**。p95 正常但 max 异常（如 answerability p95 606ms、max 4082ms），往往是进程冷启动/连接建立，不是稳态开销。

## 4. 「优化压不动」如何给出可信结论

不要用「前后各跑一次」比较，时间漂移会把结论带偏。做法：

- **同题交替执行**：old→new→old→new，多轮（3 轮），再算**配对差值**；
- 给 p50/p95/max/mean 与配对差值均值，差值落在噪声内就下「压不动」结论；
- 必须给出**为什么**：本项目单次扩展 ≈959ms，与「另一次同模型调用」（多轮改写 895ms）同量级 → 耗时由上游解码主导；`max_tokens` 从默认降到 128 无收益，因为输出本就 <40 字，上限从未生效。

## 5. 异步一致性对照的正确姿势

只跑「同步一次 vs 异步一次」是**不可证伪**的——上游 rerank 本身有随机性（0.1~0.9 分数带第 3~4 位小数抖动）。正确做法：

```
sync-A  基线
sync-B  对照组（同代码再跑一次）→ 量化天然抖动
async   被测对象
```

判定分两层：
- **决策层**（refused/passed/coverage/refuse_signal.by）：必须逐题一致；
- **分数层**（max_score）：用 A/B 抖动做基准，只要 async 的抖动不超过 A/B，就不是异步引入的。

遇到字段级差异（如过滤后保留条数 `kept` 差 1），写**边界探针**：同一题、同代码、连跑 6 次，看该字段是否自己就来回跳。本项目实测 3/2 交替，第 3 名分数 0.3852~0.3968 正好压在过滤下限 0.39 上——一句话把差异归因到上游。

## 6. 容器化实操清单

- **端口**：宿主端口避开本机开发占用（本项目后端用 18000、前端 8080），容器内仍用标准 8000/80；
- **SSE**：nginx 反代 `/api/chat` 必须 `proxy_buffering off`，否则流式输出被攒成一次性响应；
- **SPA**：`try_files $uri $uri/ /index.html;`；
- **健康检查**：优先用运行时自带能力（`python -c urllib...`），少装一个 `curl` 就少一层 apt 慢网络；
- **密钥**：`.env` 走 `env_file` + 运行时 `environment`；`.dockerignore` 必须排除 `.env`，并在镜像里 grep 验证；
- **换源**：pip 用 `PIP_INDEX_URL` 构建参数（默认清华），npm 用 `ARG NPM_REGISTRY=https://registry.npmmirror.com` + `npm ci --registry=`；
- **base image 不进 `docker images`**：BuildKit 拉取的基础镜像在内容存储里，`docker images` 看不到，别误判成「没拉下来」；
- **宿主机数据挂载**：只读挂 `data/`，可写挂 `chroma_db/ app.db logs/`，保证容器重启数据不丢。

### Windows 上启动 Docker Desktop 的坑

- 从终端 `Start-Process Docker\ Desktop.exe` 启动的进程，会在**工具调用结束**时被作业对象回收（日志停在半截、`docker info` 永远连不上）；
- 用 WMI 在会话外启动可绕开：
  ```powershell
  Invoke-CimMethod -ClassName Win32_Process -MethodName Create `
    -Arguments @{CommandLine='"C:\Program Files\Docker\Docker\Docker Desktop.exe"'}
  ```
- `com.docker.service` 手动启动需要管理员；`net start` 报拒绝访问时，先确认 Docker Desktop 自带的后台服务是否已由 GUI 拉起。

## 7. 启动期配置校验的最小实现

```python
class ConfigError(RuntimeError): ...

def validate_config(cfg, require_keys=True):
    # 在线 + require_keys → 密钥非空
    # 枚举 / 区间 / 非空 三类检查，错误信息直接带「字段=值，期望 ...」
```

- API 在 `lifespan` 首行调用，失败直接拒绝启动；
- CLI 在 `main()` 解析参数后调用，失败 `sys.exit`；
- `offline` / 用户管理等不依赖模型的模式不要求密钥。

**好处**：把「运行时炸」提前到「启动时炸」，容器编排里表现为起不来 + 明确日志，而不是跑了几小时后某个请求 500。

## 8. 一句话总结

> 先让链路「可测量」，再让链路「可部署」；测量要防复合段重叠，对比要有 A/A 对照组，容器化要把密钥留在运行时。
