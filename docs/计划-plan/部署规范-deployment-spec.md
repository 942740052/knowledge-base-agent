# 阿里云 ECS 部署规范（deployment-spec，v1.0，2026-11-20）

> 适用项目：企业知识库 Agent v1.50.2 · 适用服务器：阿里云 ECS Ubuntu 22.04（2 vCPU / 2 GiB / 40 GiB ESSD，实例 Ubuntu-waab，IP 106.15.227.145）
> 上游依据：[上云部署清单-cloud-deploy-checklist.md](上云部署清单-cloud-deploy-checklist.md)（v1.50.2 口径）。本规范是其落地执行版；两者冲突时以部署清单为准。

## 1. 服务器环境依赖清单及版本要求

| 依赖 | 版本要求 | 安装方式 | 说明 |
|------|---------|---------|------|
| OS | Ubuntu 22.04 LTS | 阿里云镜像 | — |
| Python | **3.11 稳定版**（服务器实测 3.11.18） | deadsnakes PPA `apt install python3.11 python3.11-venv` | ⚠️ Ubuntu 22.04 自带 universe 源里是 3.11.0rc1（候选版），必须先加 deadsnakes PPA 覆盖 |
| pip 依赖 | 以 `requirements.txt` 为准（版本锁口径见该文件） | venv 内 `pip install -r requirements.txt`（清华镜像） | 唯一例外：`psutil`（`scripts/loadtest.py` 压测/冒烟依赖，requirements 未含，冷启动前补装） |
| Node.js | **仅在本地构建机需要**（服务器不装） | 本地 `npm run build` 产出 `frontend/dist` 后随包上传 | 2 GiB 内存服务器不跑 npm build |
| Nginx | **v1.51.0 网关模式必需**（仅 docker compose 网关模式；直连 systemd 模式不装） | 随 `nginx:1.27-alpine` 容器镜像提供，宿主机不单独安装 | 见 §8 接入层网关（限流 / 转发头 / SSE 免缓冲 / TLS 终结位） |
| Docker | **v1.51.0 网关模式必需**（docker-ce + docker-compose-plugin，阿里云源安装）；直连 systemd 模式**禁止安装** | `apt` 阿里云源 `docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin` | 2026-11-25 云机实测：Docker 29.10.1 + Compose v5.8.0；直连模式的禁装与残留清理见 §2 |
| swap | 2 GiB swapfile | `fallocate -l 2G /swapfile` + fstab 持久化 | 2 GiB 物理内存防构建/压测 OOM 的硬要求 |
| cron | 系统 cron.d | `/etc/cron.d/kbagent-maintenance` | 见 §4.4 |

环境变量（`.env`，权限 600，不入 Git）：`DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY` 必需；`TAVILY_API_KEY` 可选；`JWT_SECRET` 必须随机长串（≥48 字节）；**`DB_RETENTION_DAYS=90` 硬要求**（不设 = 无限增长，磁盘写满不可恢复）。优先级：系统环境变量 > `.env`（FR-034）。

## 2. Docker 安装口径（v1.51.0 起按模式区分）

v1.51.0 引入网关模式（docker compose 双容器）后，Docker 按部署模式二选一：

- **网关模式（当前云端标准）**：必须安装 docker-ce + compose 插件（阿里云源命令沉淀于经验仓库《云服务器Docker化部署标准》，2026-11-25 云机实测通过）。
- **直连 systemd 模式（本地/轻量直跑）**：沿用 v1.35.0 起的禁装规则，服务器上：

1. **禁止安装** docker / docker-desktop / containerd 及相关组件。
2. 每次部署前执行残留检查，以下全部为空才算干净（2026-11-20 实测结论：**全项为空，零残留**）：
   - `dpkg -l | grep -i docker`、`snap list | grep -i docker`、`apt list --installed | grep -iE 'docker|containerd'`
   - `systemctl list-unit-files | grep -iE 'docker|containerd'`、`ps aux | grep -i docker`
   - 文件级：`/var/lib/docker`、`/var/lib/containerd`、`/etc/docker`、`/opt/docker*`
   - `getent group docker`、`/etc/apt/sources.list.d/` 内 docker 源、`/usr/local/bin` 内 docker/compose
3. 若发现残留，按 `apt purge` → 删目录 → 删 systemd 单元 → 删组 → 删 apt 源的顺序清除后重查。

## 3. 项目文件过滤规则（打包白名单）

**只打包运行必需项**；论文/设计/计划文档、测试、日志、历史文件一律不进包：

| 包含（白名单） | 排除（黑名单） |
|---------------|---------------|
| `src/`（排除 `__pycache__`）、`scripts/`（同排除）、`frontend/dist/`（仅构建产物，不含源码/node_modules）、`data/`（语料+评测集）、`app.db`、`chroma_db/`、`requirements.txt`、`mcp_demo_server.py`、`mcp_calc_server.py`；**v1.51.0 网关模式追加**：`Dockerfile`、`docker/`（nginx.conf + entrypoint.sh）、`docker-compose.yml`、`tests/`（Dockerfile COPY tests） | `docs/`（论文/设计/计划/审查全部文档）、`logs/`、`.git/`、`.venv/`、`frontend/`（除 dist 外全部）、`__pycache__`、`.pytest_cache`、`.env.docker`、`.dockerignore`、`管理端优化方案.md` 等杂项 |

⚠️ `app.db` 与 `chroma_db/` 必须**成套迁移**，半套会导致检索空转（架构-存储层约束）。密钥不进包，`.env` 由部署脚本在服务器端单独生成上传（权限 600）。

## 4. 部署目录结构、权限与服务管理

### 4.1 目录结构

```text
/opt/kbagent/            # 部署根目录（root 属主，755）
├── .venv/               # Python 3.11 venv（隔离，不用系统解释器）
├── src/ · scripts/ · frontend/dist/ · data/ · chroma_db/ · app.db
├── .env                 # 600，部署脚本生成
└── logs/                # 运行日志 + cron 维护日志
/etc/systemd/system/kbagent.service   # 服务单元
/etc/cron.d/kbagent-maintenance       # 定时清理
```

### 4.2 服务单元（systemd 托管，禁止照搬 Windows 的 start-local.ps1）

> **2026-11-25 起云端 systemd 直连模式已退役**：`systemctl disable --now kbagent` 收口，公网入口由 §8 网关模式（compose 双容器 :8080）接管。本节参数保留作为直连模式的运行参考。同日磁盘清理：`.venv`（752M）/ logs / 宿主机 `__pycache__` / apt 缓存已删除，`/opt/kbagent` 由 941M 降至 189M（40G 盘占用 23%→20%）；**注意回退代价变化**——直连回退需先重建 venv（约 10 分钟），不再是秒级。旧生产库 `/opt/kbagent/app.db`（91M）与 `chroma_db/`（58M）、`releases/` 部署包、`kbagent.service` 单元文件（disabled）原位保留备查。

关键参数：`WorkingDirectory=/opt/kbagent`；`ExecStart=.venv/bin/uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --workers 1`（**单 worker 硬要求**，加 worker 前必须先在云上重跑压测）；`Restart=always`（崩溃自愈）；`RestartSec=3`；`MemoryMax=1200M`（OOM 保护，留给系统+swap 余量）。

### 4.3 自配置与健康检查

- 自配置：`.env` 由 python-dotenv 启动时加载；数据库路径、库初始化均为项目自愈逻辑，无需人工干预。
- 健康检查：`GET /api/health` 返回 200 且 `{"status":"ok","offline":false}` 为健康；部署/重启后必须轮询确认。
- 日志：stdout/stderr 由 journald 收集（`journalctl -u kbagent`）；业务日志在 `/opt/kbagent/logs/`；cron 维护输出重定向到 `logs/cron_maintenance.log`。

### 4.4 定时清理（硬要求，A1+A2 联动）

`/etc/cron.d/kbagent-maintenance`：每日 03:30 低峰执行 `scripts/db_maintenance.py --cleanup --vacuum`（`DB_RETENTION_DAYS=90` 只负责标记可删，不排定时任务不算完成——清理后空闲页靠 VACUUM 真正回收）。

### 4.5 换库/换机必做

库文件 header 里的 `auto_vacuum=INCREMENTAL` 不随环境走，换机器必须重跑 `scripts/db_maintenance.py --enable-auto-vacuum`（脚本内置紧跟 VACUUM）。

## 5. 部署前 / 部署后清理规则

**部署前**：
1. §2 docker 残留检查（全空）；2. 清理 `/root` 与 `/tmp` 下的历史部署包、安装缓存（`apt clean`）；3. `find /opt/kbagent -name __pycache__ -type d` 排除在包外。

**部署后**（本次已全部执行）：
1. 删除服务器上的部署包（`/root/kbagent-deploy.tar.gz`）；2. 删除冷启动冒烟临时日志（`logs/v1391_cold_*.log`、`v1391_coldstart_*.jsonl`）与验证用临时账号及其会话数据（删除后 `PRAGMA foreign_key_check` 必须为空）+ 跟一次 VACUUM；3. 本地删除打包 tar.gz 与部署辅助脚本；4. `apt clean` 清安装缓存；5. 复查 `df -h` / `free -h` / `systemctl is-active`。

## 6. 验收标准（缺一不算上线）

按部署清单 C1–C5 执行：health 200；冷启动冒烟 `scripts/coldstart.py --workers 1 --runs 3` 六项断言全过；双角色登录 + SSE 流式问答带引用角标。本次实测结果见 [部署记录-deployment-log-20261120.md](部署记录-deployment-log-20261120.md)。

## 7. 外部访问前置条件（需人工操作控制台）

网络放行：本部署机为**轻量应用服务器**（swasnext 控制台，无 ECS"安全组"概念），须在实例详情 → 防火墙页签添加规则放行 TCP **8080** 入方向（0.0.0.0/0 或限定源）——v1.51.0 起公网入口统一为接入层 nginx 网关（:8080），**8000 不再直接对公网放行**；直连 systemd 模式（无网关）才退回放行 8000。若日后迁移至 ECS，则对应为安全组入方向规则。部署机内验证与外网验证均通过后才能宣布可访问。

## 8. 接入层网关（v1.51.0 新增，docker compose 网关模式）

架构两级：**nginx 网关容器（宿主 :8080）→ FastAPI 应用容器（内网 :8000）**。应用层网关职责（JWT / CORS / 缓存头 / SPA 静态托管）仍在 FastAPI 内不变，nginx 只承担接入层职责：

| 职责 | 配置（docker/nginx.conf） |
|---|---|
| 限流 | 两级 `limit_req_zone`：auth 区 5r/m（/api/auth/login、/api/auth/register，防字典爆破）+ api 区 20r/s（/api/），超限 429 |
| SSE 免缓冲 | `location = /api/chat`：`proxy_buffering off` + `proxy_read_timeout 300s` + HTTP/1.1 长连接，流式回答不被缓冲成整块 |
| 转发头 | `X-Real-IP / X-Forwarded-For / X-Forwarded-Proto / Host`；uvicorn 侧 `--proxy-headers --forwarded-allow-ips="*"`（compose 内网可信）使应用拿到真实客户端 IP |
| 上传体积 | `client_max_body_size 50m`（文档上传） |
| 压缩 | `gzip on`（文本类 MIME） |
| 探活 | `/nginx-health` 200 空响应（供 LB / 探活）；app 健康检查走 compose healthcheck（python stdlib 探 /api/health） |
| 日志 | access/error 日志落 /var/log/nginx/ |
| TLS 终结位 | nginx.conf 保留 `listen 443 ssl` 注释位，上云配证书时启用，本机不开 |

启动：`docker compose up -d --build`（app 容器不绑宿主端口，仅 gateway 8080:80 对外）。直连开发/部署模式（`scripts/start-local.ps1` / systemd）不受影响。

### 8.1 2026-11-25 云机实测结果（2C2G 轻量服务器 106.15.227.145）

- 环境：Ubuntu 22.04 / Docker 29.10.1 + Compose v5.8.0（阿里云源安装）；基础镜像经 `docker.m.daocloud.io` 加速拉取
- 构建：`DOCKER_BUILDKIT=0` classic builder（2C 内存友好），`kbagent-app` 镜像构建成功；容器 `kb-agent-app`（内网 8000，healthcheck healthy）+ `kb-agent-gateway`（8080:80）
- 踩坑 1 处：compose 初版漏配 `env_file: .env`，app 因缺 `DEEPSEEK_API_KEY` 等密钥反复重启——已修复（密钥沿用服务器 `/opt/kbagent/.env`，600 权限，不进镜像不进 git）
- 冒烟六项全过：`/api/health` 200（在线模式）；SPA 首页 200；auth 限流第 7 次请求起 429（5r/m burst 5 生效）；SSE 无 token 401/422 路由可达；**SSE 真实流式验证通过**（注册临时账号→带 token 问答，`event: token` 逐块到达，无缓冲）；gzip/转发头配置随 nginx.conf 生效
- 数据：命名卷 `kbagent_kb-data`（entrypoint 检测到卷已有 app.db 跳过播种）；systemd 直连服务仍在 :8000 运行，与 compose 双容器互不影响（应用容器不绑宿主端口）
- 遗留：~~注册了 2 个 SSE 冒烟临时账号（smoke*）待清理~~（已清）；~~8080 公网放行需控制台防火墙操作（§7）~~（已放行）
- **收尾记录（2026-11-25）**：防火墙禁用 TCP 8000 入方向规则（公网入口唯一为网关 :8080，外网复验 8000 连接拒绝、8080 health/SPA 均 200）；删除云端库 3 个 smoke* 冒烟账号（id 52/53/54）及其关联数据（qa_record 1 行、session 1 行），`pragma foreign_key_check` 为空，已跟 VACUUM。注意删除顺序坑：session 被 message_usage **和 qa_record** 两表引用，必须先删 qa_record/message_usage 再删 session（首次按关联表清单删除触发 FOREIGN KEY constraint failed）。该删除为容器内直连数据库操作（非管理端 UI）。
- **收口记录（2026-11-25）**：稳定性观察达标（双容器 RestartCount=0 / 无 OOM / 网关 0 错误 / 内存余 571Mi）后执行 `systemctl disable --now kbagent`，8000 直连退役，公网入口唯一为网关 :8080；旧生产库原位保留备查

### 9 Windows Wiki 数据迁移

如果从 Windows 部署迁入旧 Wiki，先核实旧来源与目标库属于同一份语料，再在目标服务的私有环境配置中填写 `KB_WIKI_LEGACY_WINDOWS_DATA_DIR`。值为旧机器原始 `data` 目录的绝对路径，例如 `D:/your-project/data`。重启后，历史路径按完整相对来源匹配现有索引和发布授权。分别以员工和管理员身份核对名单、正文及关联，确认包含未发布来源的页面仍只对管理员可见。
