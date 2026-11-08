# v1.35.0 移除 Docker 部署形态（本地一键启动替代）审查报告

> 日期：2026-11-09
> 版本：v1.35.0
> 范围：删除容器部署文件 + 新增本地一键启动脚本 + 文档同步
> 结论：**Docker 部署文件已删净（代码/配置/CI/脚本 grep 残留 0）；替代路径实测跑通（首页 200 / health 200 / 真实登录 SSE 问答 187→201 token + final）**

---

## 1 为什么删

Docker 从未成为可验证的主路径：

- v1.28.0 构建过镜像并记录 `docker compose up -d`，但 v1.30.0 起 `docker ps` 连不上 `dockerDesktopLinuxEngine`，`com.docker.service` 为 Stopped、启动报权限不足（交接 §62.5）；
- v1.31.0 文档中的「容器内」实测实为宿主进程；
- 文档却持续把容器当作部署方式引用，形成「文档说有、实际没跑」的失真。

v1.35.0 的处理顺序是用户要求的：**先做出可实测的本地替代，再移除部署形态**，避免「删了但没替代」。

---

## 2 替代路径怎么用

脚本：`scripts/start-local.ps1`（UTF-8 with BOM，PowerShell 5.1 中文解析必需）。

```powershell
# 前置：Python 3.11+ / Node 18+；.env 或系统环境变量提供 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1              # 默认 :8000
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Port 8010   # 端口可配置
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -SkipBuild   # dist 已就绪
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Logs        # 日志尾部
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Stop        # 停止并释放端口
```

职责链：

1. 密钥检查：`.env` 或系统环境变量中的 `DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY`（`x{6,}` 模板占位值视为未配置，缺则报错退出）；
2. 端口占用检查；
3. `npm run build`（`-SkipBuild` 跳过）；
4. `Start-Process .venv\Scripts\python.exe -m uvicorn api.app:app --app-dir src --host 127.0.0.1 --port <Port>`，stdout/stderr → `logs/local-server.out.log` / `.err.log`，PID → `logs/local-server.pid`；
5. 轮询 `/api/health` 至就绪（上限 60s）。

前端由后端 `SPAStaticFiles` **同源托管**（`frontend/dist` + history 回退），`/api` 同端口，无 nginx、无反向代理。

---

## 3 删改清单

### 3.1 删除文件（6）

| 文件 | 说明 |
| --- | --- |
| `Dockerfile` | 后端镜像定义 |
| `docker-compose.yml` | backend + frontend 编排 |
| `.dockerignore` | 构建上下文排除 |
| `frontend/Dockerfile` | 前端两阶段构建 |
| `frontend/.dockerignore` | 前端构建上下文排除 |
| `frontend/nginx.conf` | 仅服务容器（SPA 回退 + `/api` 反代 + SSE 不缓冲），本地路径未复用 |

### 3.2 新增文件（1）

| 文件 | 说明 |
| --- | --- |
| `scripts/start-local.ps1` | 本地一键启动/停止/日志/端口配置 |

### 3.3 未改动

- `src/**`、`tests/**`、`data/**`：零改动（`git diff -- src` 为 0 行）；
- `.github/workflows/ci.yml`、`scripts/ci.ps1`：本就无 docker build/push 步骤，无需改动；
- `.gitignore`：无 docker 相关条目；
- `docs/审查-review/**`：全部保留原文（历史留痕）。

### 3.4 文档改动（9 个文件）

| 文档 | 改动 |
| --- | --- |
| `README.md` | 顶部当前版本 v1.35.0；快速开始 8c 由 Docker Compose 改为 `scripts/start-local.ps1`；版本历史新增 v1.35.0 |
| `docs/设计-design/需求规格说明书-srs.md` | §1.2 部署描述；FR-052 由「容器化部署与 CI」改为「本地一键启动与 CI」 |
| `docs/设计-design/系统架构说明书-architecture.md` | 头部版本口径；「容器化部署」段改为「本地一键启动」，注明无容器隔离 |
| `docs/设计-design/功能规格说明书-functional-spec.md` | §15.2 缺密钥验收改为 venv 直启（容器证据标注历史留痕）；§15.4 整节改写为本地一键启动 + CI |
| `docs/设计-design/详细设计说明书-lld.md` | §7.4 `docker run` 实测改为 venv 直启；§7.5「容器拓扑与 CI」改为「本地部署拓扑与 CI」 |
| `docs/设计-design/测试计划说明书-test-plan.md` | 容器验收/容器内耗时两行追加「v1.35.0 已移除容器部署形态，仅作历史留痕」 |
| `docs/设计-design/测试用例说明书-test-cases.md` | TC-051-12/13/16 改用本地构建 + 脚本口径；TC-051-15 换为可复现问句；TC-054-12 改为 8000 同源托管；执行汇总标注历史留痕 |
| `docs/计划-plan/交接文档-handover.md` | 交接版本 v1.35.0；§62.5 加移除说明；新增 §71（为什么删/怎么用/清单/证据/接手注意） |
| `docs/计划-plan/TodoList.md` | 最后更新 v1.35.0；新增版本记录 v1.35.0 |

> 历史留痕声明：`docs/审查-review/**` 与 v1.28–v1.31 的容器记录保留原文；README 与交接已注明「历史报告中的容器部署记录已随 v1.35.0 移除部署形态，仅作历史留痕」。

### 3.5 grep 残留证据

统计范围：`src/`、`tests/`、`scripts/`、`.github/`、`.gitignore`、`.env.example`、`frontend/src/`、`frontend/vite.config.js`、`frontend/package.json`（排除 `node_modules` / `dist`），模式 `docker|nginx|compose`（不区分大小写）：

```
scoped_hits=0
```

- `frontend/nginx.conf` 等 6 个文件已从工作区删除（`git status` 显示 `D`）；
- 剩余命中仅两类，均按用户要求保留：
  1. `data/经验仓库/**`：Docker 技术文档，属**知识库检索语料**，改动会改变检索结果与四条基线，禁止清理；
  2. `docs/审查-review/**` 与历史版本条目：当时留痕，不改。

---

## 4 验证证据

### 4.1 删除后从零启动（第一次即为最终形态）

日志：`logs/_v135_start2.out.txt`

```
✓ built in 949ms
== [2/3] 启动后端 uvicorn（127.0.0.1:8000）==
== [3/3] 等待 /api/health ==
启动完成：
  健康检查 http://127.0.0.1:8000/api/health → status=ok offline=False
  PID 2676
```

### 4.2 冒烟（首页 / 健康 / 真实登录问答）

日志：`logs/_v135_smoke_after.out.txt`

```
home_status 200 has_app_div True len 710
health 200 {"status":"ok","offline":false}
login 200
chat_status 200
sse_token_events 201
final_route kb
final_citations 3
final_answer_len 352
final_score 0.9998617172241211
```

问句：`什么是大模型幻觉？为什么会产生幻觉？`（`POST /api/chat`，`{"question":..., "thread_id":"v135smoke-1"}`，Bearer 令牌来自 `e2e_admin` 真实登录）。

### 4.3 停止与端口释放

```
已停止服务（PID 2676）
port8000=0
port5173=0
```

### 4.4 pytest / build / E2E

| 项 | 结果 | 日志 |
| --- | --- | --- |
| pytest 全量 | **500 passed / 29 skipped**（288.98s） | `logs/_v135_pytest.out.txt` |
| 前端 build | 退出码 **0**（仅 chunk >500 kB 警告） | `logs/_v135_build.out.txt` |
| E2E dist（:8000） | **29 passed**（50.89s） | `logs/_v135_e2e_dist.out.txt` |
| E2E dev（:5173） | **29 passed**（58.56s） | `logs/_v135_e2e_dev.out.txt` |

- 未删除任何 E2E/单测用例；TC-051-12/13/16 仅把「容器构建/容器启动/镜像密钥」改为「本地构建/脚本启动/产物密钥」的等价断言；
- E2E dev 首次运行时 Vite 子进程随父 shell 退出被回收，导致 29 skipped（`前端入口不可达`）；改用后台常驻方式重启 Vite 后 29 passed，非用例问题。

### 4.5 CI 有效性

- `.github/workflows/ci.yml` 用 PyYAML 解析通过，jobs = `['backend', 'frontend']`；
- `scripts/ci.ps1` 与 workflow 内均无 docker build/push（grep 0 命中），删除部署文件不影响 CI。

### 4.6 四条基线

`git diff -- src` = **0 行**（staged 也为 0）→ 按用户规则「若 `git diff -- src` 为空，说明为何可以跳过四条基线」：

- 本轮未触碰任何检索/拒答/判定/生成代码与配置默认值；
- 未改 `rerank_refuse_threshold=0.39`、投票策略、题面/标注、检索参数、判定规则文本；
- 语料 `data/经验仓库/**` 未改动，索引与默认态口径不变。

因此四条基线免于重跑，结论沿用 v1.34.1 默认态：正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15/15（区间，受 L9 判定抖动影响）**。

---

## 5 风险与未验证项

### 5.1 风险

1. **唯一部署路径变成脚本，无容器隔离**：服务直接跑在宿主 venv，端口/进程/依赖与宿主共享；多环境一致性不再由镜像保证。
2. **Windows 优先**：仅提供 `start-local.ps1`；Linux/macOS 需手工执行等价命令（检查密钥 → `npm run build` → `uvicorn api.app:app --app-dir src`），未提供 `.sh`。
3. **脚本编码约束**：PowerShell 5.1 按 GBK 解析含中文的 `.ps1`，必须保持 UTF-8 BOM（`239,187,191`）；后续编辑若丢失 BOM 会解析失败。
4. **无 systemd / 守护进程**：脚本用 PID 文件管理，异常退出后可能残留 PID 文件（`-Stop` 会提示进程不存在）。
5. **`frontend/dist` 与源码同仓**：构建产物由后端直接托管，部署前必须确认 dist 为最新（脚本默认会重建）。

### 5.2 未验证项

- 未在 Linux/macOS 实测（无 `.sh`）；
- 未做并发/长时间运行压测（与 v1.34.1 一致）；
- 未提供 HTTPS / 反向代理 / 域名部署方案（本轮移除了唯一的容器部署形态，生产化部署需另行设计）；
- 未验证 Windows 服务注册、开机自启等运维能力。

---

## 6 Git 三重备份与找回

删除是**提交内容**，历史仍可恢复：

```powershell
# 查看删除前版本里的容器文件
git show v1.34.1:Dockerfile
git show v1.34.1:docker-compose.yml
git show v1.34.1:frontend/nginx.conf

# 完整找回（工作区恢复这 6 个文件）
git checkout v1.34.1 -- Dockerfile docker-compose.yml .dockerignore frontend/Dockerfile frontend/.dockerignore frontend/nginx.conf
```

提交 / 分支 / 标签：

- commit：见 `git log -1 --format=%H`
- backup 分支：`backup/v1.35.0`
- annotated tag：`v1.35.0`

以上三个 ref 均已推送 Gitee（`origin`），并用 `git ls-remote` 核对。

---

## 7 结论

- Docker 部署形态已从项目移除：6 个部署文件删除，代码/配置/CI/脚本 grep 残留 **0**；
- 替代路径 `scripts/start-local.ps1` 在删除后从零冷启动实测通过：首页 **200**、`/api/health` **200**（`offline:false`）、真实登录 SSE 问答 **201 token + final**（route=kb、3 引用）；
- pytest **500 passed / 29 skipped**、build 退出码 **0**、E2E dist **29 passed** / dev **29 passed**；
- `src` 零改动，四条基线按规则免跑，口径沿用 v1.34.1；
- 代价是失去容器隔离与跨平台一键部署，已写入风险与接手注意。
