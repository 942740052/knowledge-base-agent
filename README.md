# 企业知识库 Agent

一个基于 LLM + RAG + Agent 编排的企业内部知识库智能问答系统，当前版本 **v1.55.2**（2026-12-18）。

## 这是什么

员工用自然语言问制度、流程、模板和踩坑记录，系统在已发布的知识库里检索并给出**带出处、可溯源**的回答；知识库未覆盖时**主动拒答**而非编造——实测把裸调大模型的幻觉编造率从 25% 压至 0%。后端是 LangGraph Agent + FastAPI，前端是 Vue 3 SPA（v1.2 起唯一 Web 形态）。

当前规模（出处：[指标卡-metrics-card.md](docs/计划-plan/指标卡-metrics-card.md)）：

- 员工可见 **107 篇 / 2,164 块**，未发布 **20 篇 / 376 块**；全量 **127 篇 / 2,540 块**；默认库语料 **124 来源 / 2532 块**。
- 评测集 **138 道正向 + 16 道负向**，正向覆盖全部 107 篇已发布文档；另有 v2 题集 **67 正 + 22 负**、H **10 题**、L **15 题**。

## 能力概览

- 默认通过魔搭 API-Inference（外部推理接口）使用免费额度内的 DeepSeek V4.1 Flash 1017。只配置 OpenRouter 时使用它的免费入口。知识库保留硅基流动的免费 BGE-M3 向量与重排，可沿用现有索引。
- 会话历史支持按标题筛选和搜索问答正文。用“搜正文”按钮或回车提交，从结果打开原对话后，刷新页面仍可查看历史。命令行 `sessions` 可以直接查询本地历史。
- 询问助手身份时直接说明能力。询问当前知识库收录范围时，按账号授权和本轮选库返回真实文档清单。会话切换会隔离历史和流式响应，断流后可继续编辑原问题。
- Wiki（从文档生成的知识页面）提供可筛选的目录、来源和可点击的关联页面。员工可查看全部来源已发布的就绪页面，管理员可生成、重试并核对员工可见性。管理总览按统一日期区间汇总已上报的作答 Token（模型处理文本的计量单位）。
- 窄屏保留通知和命令面板入口，会话与文档列表的操作自动换行。命令面板支持 Ctrl / ⌘ + K、方向键、回车和 Esc。知识搜索可重试失败请求，并展开命中文档的完整片段。
- **文档处理**：md / txt / pdf / docx 加载、中文分隔符 + 节标题块头切分、幂等入库、增量更新、按来源删除（同步撤销发布授权）。
- **检索增强**：BM25（jieba 分词）+ bge-m3 向量双通道，RRF 融合后由 bge-reranker-v2-m3 重排，双分数口径联动拒答。
- **智能问答**：查询改写（指代消解）、提示词构建、带引用 SSE 流式生成、多轮对话（SqliteSaver 检查点）。
- **Agent 编排**：LangGraph StateGraph 意图路由（知识库 / 闲聊 / 兜底 / 拒答 / 工具），自动审计落库。
- **工具调用**：时间 / 天气 / 花名册演示工具、文档统计与只读 SQL 取数、MCP（stdio）外部工具、有界 **3 轮** ReAct、离线规则降级。
- **容错降级**：检索 / 分类 / 改写 / 工具执行 / MCP / 生成中断 / rerank / 密钥检查 **8 处**全部 WARN 留痕不崩溃。
- **幻觉治理**：拒答闸 + 引用约束 + 溯源，裸调 **25%** → RAG + 拒答闸 **0%**。
- **权限与空间**：JWT 登录、RBAC 三级、文档可见性三通道、多知识库空间隔离；员工 **7 项**导航 / 管理员 **10 项**导航，路由与请求双向隔离；员工可配置**本人私有**模型并在对话中使用（admin 管公共模型），对话页模型弹层可直接「添加模型」（服务商预设 / 自定义 OpenAI 兼容）。
- **前端**：Vue 3 SPA，**9 页**统一设计令牌；SSE 三通道流式、引用角标 / 切片浮层、会话管理、Wiki 图谱、集成中心；管理端「网关路由」可视化页（v1.52.0：SVG 四层拓扑 + 路由分布 + 七段耗时 + KPI，零图表库依赖）。
- **离线自检**：无 API 密钥时用哈希向量器 + 模板假模型跑通全链路（与真实库空间隔离）。

## 快速开始

在项目根目录 `.env` 配置 `MODELSCOPE_API_KEY`、`SILICONFLOW_API_KEY` 与 `JWT_SECRET`。在魔搭的「账号设置 → 访问令牌」创建仅限推理的 [细粒度令牌](https://www.modelscope.cn/my/settings/token)。也可只配 [OpenRouter API 密钥](https://openrouter.ai/keys) 作为对话入口，模型会随免费池变化。定量使用按服务商当期免费额度执行。密钥保存在私有部署配置中。

```powershell
# 0. 安装依赖
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt

# 1. 首次初始化配置。已有 .env 时直接编辑
if (-not (Test-Path .env)) { Copy-Item .env.example .env }

# 2. 文档入库 / 增量 / 来源列表
python src/main.py build --rebuild
python src/main.py build --add
python src/main.py build --list-sources

# 3. CLI 问答 / 评测 / 幻觉对比实验 / 全量离线测试
python src/main.py chat
python src/main.py eval
python src/main.py experiment
python -m pytest tests/ -v

# 4. HTTP + SSE 服务（FastAPI 同源托管前端 dist）
uvicorn src.api.app:app --port 8000
#    前端：cd frontend; npm install; npm run dev（:5173）/ npm run build（→ frontend/dist）

# 5. 一键本地启动（开发直连模式，uvicorn :8000 直跑不经网关）
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1

# 6. 网关模式（v1.51.0：nginx :8080 → app :8000 双容器，需 Docker 运行时）
docker compose up -d --build
#    验证：curl http://127.0.0.1:8080/api/health → 200；访问 http://127.0.0.1:8080
```

同时配置两种对话密钥时优先魔搭 DeepSeek。配额耗尽时可以清空魔搭令牌并启用 OpenRouter 免费入口。默认配置不把请求切到付费模型。需要使用 DeepSeek 官方付费接口时，显式设置 `KB_CHAT_PROVIDER=deepseek` 并提供其密钥。离线命令行自检使用 `--offline`。

**登录**：浏览器打开 `http://127.0.0.1:8000`。注册默认 `employee`；管理员用 `python src/main.py user --register boss --role admin` 创建。CLI 加 `--user 用户名` 注入登录态，检索按可见性过滤。

## 架构

| 层 | 职责 | 主要模块 |
|------|------|---------|
| 接入层网关 | nginx :8080——两级限流（auth 5r/m + api 20r/s）/ SSE 免缓冲 / 真实转发头 / 访问日志 / TLS 终结位（v1.51.0，docker compose 网关模式） | `docker/nginx.conf`、`docker-compose.yml` |
| API 层 | FastAPI 应用层网关 + Vue SPA，JWT 鉴权 / CORS / 缓存头 / 静态托管 | `src/api/`、`frontend/` |
| 编排层 | LangGraph 意图路由 / 多轮记忆 / 工具调度 | `src/agent/` |
| 检索层 | BM25 + 向量 + RRF + 重排 + 双口径拒答判定 | `src/retrieval/`、`src/guard/` |
| 生成层 | 查询改写 / Prompt / 流式生成 / 引用溯源 | `src/qa/` |
| 存储层 | Chroma 向量库 + SQLite（会话 / 审计 / 检查点） | `src/document/`、`src/db.py` |
| 工具层 | 本地工具 + 只读 SQL + MCP（stdio） | `src/agent/tools.py`、`mcp_demo_server.py` |

### 技术栈

- **模型服务**：魔搭 `deepseek-ai/DeepSeek-V4.1-Flash-1017`（OpenAI 兼容）；硅基流动 `BAAI/bge-m3`（1024 维向量）+ `BAAI/bge-reranker-v2-m3`（Cross-Encoder，`/v1/rerank`）
- **检索组件**：rank-bm25 + jieba 中文分词；Chroma（嵌入式，cosine 距离）
- **存储**：SQLite（会话 / 审计 / LangGraph 检查点）
- **编排框架**：LangChain + LangGraph
- **工具协议**：MCP（Model Context Protocol）—— langchain-mcp-adapters + FastMCP（stdio）
- **后端网关**：FastAPI（REST + SSE 流式问答 / JWT 鉴权中间件 `Authorization: Bearer` / CORS / 静态托管）
- **前端 SPA**：Vue 3 + Vite + TypeScript + Element Plus + Pinia（v1.5 起 `--zhiku-*` 暖白石灰 + 翡翠令牌，9 页统一）
- **认证与运行时**：JWT（pyjwt，HS256 无状态令牌，24h 过期）；Python 3.11+

### 目录结构

```text
企业知识库Agent-knowledge-base-agent/
├── README.md / CHANGELOG.md / .gitignore / requirements.txt / .env.example
├── docs/
│   ├── 论文-thesis/                 # 提纲/开题/任务书/正文（正文待学校模板）
│   ├── 设计-design/                 # 企业级设计文档链（9 份说明书 + 功能清单 xlsx）
│   ├── 计划-plan/                   # 长期计划/毕设周期/TodoList/Git 工作流规范/指标卡/交接文档
│   └── 审查-review/                 # 按版本归档的审查报告
├── src/                             # 源代码
│   ├── config.py / main.py / db.py   # 配置中枢 / CLI 七模式（build·chat·sessions·eval·experiment·user·cleanup-sessions）/ SQLite 持久化
│   ├── document/ · retrieval/       # loader / splitter / indexer · retriever（向量）/ hybrid（BM25+RRF+重排+降级）
│   ├── qa/ · guard/                 # prompt / generator / rewrite（指代消解）· refuse（拒答+暂不可用双文案）/ citation（引用溯源）
│   ├── agent/                       # graph（LangGraph 编排）/ tools（工具+MCP+降级）
│   ├── eval/                        # dataset / metrics / hallucination（幻觉实验）
│   ├── wiki/                        # Wiki 生成（prompt [[]] 互链协议 / generator 采集→生成→建边）
│   ├── api/                         # FastAPI 网关（app / auth_jwt / chat SSE / docs / memories / models / wiki / admin / artifacts / tools）
│   └── utils/                       # logger / retry / offline（离线假实现）
├── frontend/                        # Vue 3 SPA（Vite + Element Plus + Pinia）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio，公告查询）
├── data/                            # 知识库素材 + 评测集 + 诱导幻觉评测集
└── tests/                           # pytest（631 passed / 29 skipped）
```

## 当前指标

题集成绩记录的是既有模型配置的历史基线。魔搭 DeepSeek 的同口径成绩需配置令牌后重新测量。

| 指标 | 当前值 | 出处 |
|------|--------|------|
| 员工 138 正向 · 宽松判据 | **127/138（92.03%）** | `logs/_diag/emp_baseline_dual_v142.log` |
| 员工 138 正向 · 严格判据 | **126/138（91.30%）** | 同上 |
| 员工负向 | **16/16** | 同上 |
| v2 题集 | **67/67 正 + 22/22 负**（无 source 标注，严格判据 NA） | `logs/_diag/eval_v2_dual_v142.log` |
| H 小测集 | **10/10** | [指标卡](docs/计划-plan/指标卡-metrics-card.md) §3.1 |
| L 小测集 | **15/15**（历史区间 **14–15/15**） | [指标卡](docs/计划-plan/指标卡-metrics-card.md) §3.2 |
| pytest | **630 passed / 29 skipped** | 前端构建后设置 `RUN_SESSION_UI=1`，执行 `python -m pytest tests -q` |
| 幻觉编造率 | 裸调 **25%** → RAG + 拒答闸 **0%**（8 题） | `python src/main.py experiment` |
| 员工可见 / 未发布 | **107 篇 / 2,164 块**、**20 篇 / 376 块** | 指标卡 §6 |
| 全量 / 默认库语料 | **127 篇 / 2,540 块**、**124 来源 / 2532 块** | 指标卡 §6 |

> ⚠️ **口径警告**：`src/main.py eval` 走**单库 + 不过滤可见性**，与基线链路（**3 库 + 107 篇可见**）**不等价**——同一题集实测 125 vs 127，差异来自库范围与可见集，不是代码回归。员工口径与管理口径也不同（员工 v2 **44/67 正 + 22/22 负**，管理员 **67/67 + 22/22**）。引用数字时必须写明入口。

## 文档索引

- 指标与口径：[指标卡-metrics-card.md](docs/计划-plan/指标卡-metrics-card.md)
- 版本与交接：[交接文档-handover.md](docs/计划-plan/交接文档-handover.md)
- 面试叙事：[面试叙事-interview-story.md](docs/计划-plan/面试叙事-interview-story.md)
- 前后端架构：[前后端分离演进方案-architecture-evolution.md](docs/设计-design/前后端分离演进方案-architecture-evolution.md)
- UI 方案：[前端UI方案-demo-trae.html](docs/设计-design/前端UI方案-demo-trae.html)
- 设计说明书（LLD / 接口 / 功能规格 / 测试用例等 9 份）：`docs/设计-design/`
- 论文材料 / 审查报告（按版本）：`docs/论文-thesis/`、`docs/审查-review/`（最近：v1.42.0-metrics/README.md、v1.40.0-appdb/report.md、v1.39.1-p1-fix/report.md、v1.35.0-remove-docker/report.md、v1.31.1-hnsw-replay/report.md）
- 历史版本：[CHANGELOG.md](CHANGELOG.md)

## 已知边界

### 功能冻结规矩（v1.39.1 起，长期有效）

> 纪律条款，不是建议。改代码前先对照本节。

#### 只允许三类改动

1. **崩溃**：HTTP 500、服务起不来、进程挂掉（含启动失败、端口被占导致不可用）。
2. **用户看到错误结果**：不是「不够好」，而是明确错误——答非所问、来源标错、数据算错。
3. **基线掉分**：四条基线（v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15 区间**）任一低于当前实测值。

#### 除此之外一律不实施

性能再优化、体验打磨、新功能、新开关、新指标 —— 全部记入 [`docs/计划-plan/TodoList.md`](docs/计划-plan/TodoList.md) 的**「冻结期候选」**清单，只登记、不写代码。

**理由**：单次改动需重跑四条基线 + 全量 pytest + E2E，成本约 30–40 分钟；四条基线自 v1.34.1 起无回归，继续改动的边际收益已低于风险。**注意 L 为 14–15/15 区间**（受 L9 判定抖动影响），单轮 15/15 不作为稳定值。

### 已知边界（v1.39.1 登记）

1. **库降级对用户仍不可见**：v1.39.1 只把「向量库不可达」日志从 WARNING 升到 ERROR；**若某个库真的坏掉，系统仍会在少一个库的状态下继续跑**，用户端表现为「知识库没命中 → 联网」，无显式提示。彻底解决需动 FR-026 单库降级语义 + 前端文案，本轮不做。
2. **内存泄漏未证伪**：30 分钟浸泡 RSS 分段斜率为 `+2.88 / +6.20 / +5.76 / +2.17 / −5.22 MB/min`，非稳态、末段为负；只能说**未观测到单调增长**，**不能宣称无泄漏**。定性判定需 ≥2 小时浸泡。

### 已知边界（v1.40.0 登记）

1. **⚠️ 默认配置下仍是无限增长（未解决项，不是「注意」）**：`DB_RETENTION_DAYS=0` / `DB_RETENTION_MAX_ROWS=0` 是「不删数据」的**安全默认**，含义是**清理关闭**，**不等于「增长已解决」**——13.6 KB/请求**仍无上限**。按 1,000 次/天换算 ≈ **13 MB/天 ≈ 400 MB/月 ≈ 4.8 GB/年**。**上云（阿里云）前必须显式设置 `DB_RETENTION_DAYS`（建议 90）**，并把 `scripts/db_maintenance.py --cleanup` + `--vacuum` 排进低峰定时任务；否则磁盘终将写满，写满后会话落库/用量统计/检查点全部失败且重启不可恢复。
2. **⚠️ 检查点裁剪对长对话的影响未验证（残留风险，不是已验证安全）**：`DB_CHECKPOINT_KEEP=2` 只保留最近 2 个检查点，LangGraph 状态回溯深度相应缩短。已证 E2E/四条基线/多轮不报错/`get_history` 回放正常；**未证 ≥10 轮长对话中早期轮次信息是否仍被正确带入**。若出现「聊久了忘记前面说过的话」，优先怀疑此项，回退=调大 `DB_CHECKPOINT_KEEP`（4 / 8）。详见功能规格 **L-03** 与交接文档 §0。
3. **`VACUUM` 锁窗口未在大库验证**：93 MB 库实测 2.23 s、并发写最长阻塞 1.73 s；按线性外推 1 GB 库约 25–30 s，期间若写入超 `busy_timeout=5000` 可能报 `database is locked`。因此 `DB_VACUUM_ON_STARTUP` 默认 **0**，建议低峰用 `scripts/db_maintenance.py --vacuum` 手动执行。
4. **「13.6 KB/请求」是上限口径**：实测按「每请求新建独立会话」跑，每 thread 留 2 个检查点；同一会话续聊增量更小但**不为 0**（每轮仍写 `qa_record` + 2 个检查点，且检查点随历史变长而变大），**未做 1000 轮同会话实测**。容量外推不要拿任一口径做承诺。
5. **孤儿数据未清理**：历史遗留 `qa_record` 12 条、`message_usage` 74 条、`memory` 4 条（合计 90 条 `foreign_key_check` 输出，`session_id` 缺失，2026-10-21～11-09），非本轮引入；清理涉及删用户数据，未做（本次 `VACUUM` 前后逐行相同）。
6. **WAL 峰值未治理**：只确认 WAL 不在 38.4 KB 内；高并发长连接下 WAL 仍可能涨到数 MB（`wal_autocheckpoint=1000`），本轮未调参。
7. **`KEEP=4 / 8` 增长为估算**：仅 KEEP=1（6,963.2 B/请求）、KEEP=2（13,619.2）实测；4 / 8 按每多留 1 个检查点 +6,656 B 线性外推（≈26.9 KB / ≈40 KB），未实跑。
8. **L9 判定抖动未治理**：L 基线里「切分后每块保留的元数据字段名是什么」是唯一边界题（同证据 5 次判定 `T/T/F/T/F`，True 比例 0.60），抖动来自判定模型非确定性（rerank 0.7461、距阈值 0.39 余量 +0.3561、三轮分差仅 0.0011），**不是分数贴边**。因此 L 对外只报 **14–15/15 区间**，不写「稳定 15/15」。
9. **单 worker 8 并发是性能起点**：压测实测 8 并发起 TTFT p95 +55%，16 并发吞吐不再增长（−10.6%），错误数全程 0；瓶颈是上游 LLM 排队 + 单进程 GIL，提吞吐应加 worker（多 worker 内存线性 +354 MB/worker，未在本机验证）。
10. **评测不覆盖 `web` / `fallback` 分支**：评测 CLI 只走「检索 + 拒答/可答性判据」，**不消费 `route`、不渲染徽标、不覆盖联网/兜底分支**；「四条基线 0 变化」只证明判定链未被改动，徽标与联网行为由 HTTP/SSE + Playwright DOM 单独取证。

### 已知边界（v1.42.0 登记）

- **严格判据仍剩 1 道假通过**：跨文档同名节（宽松判据过、严格判据挂），清单在 `logs/_diag/emp_baseline_dual_v142.log` 文末。
- **Agent 模板题 rerank 余量仅 +0.0129**：三次最低 0.4029，阈值 0.39；候选池或重排模型一动就必须重跑。

## 变更记录

历史版本与逐版改动全部在 [CHANGELOG.md](CHANGELOG.md)（最新 v1.50.2，向下追溯至 v0.1.0）。
每次迭代同时改两处：本文件「当前状态」+ `CHANGELOG.md` 顶部一条。
