# 上云部署清单（v1.50.2 口径，2026-11-18）

> 依据：README「已知边界（v1.40.0 / v1.39.1 登记）」、`.env.example` 注释、`src/config.py` v1.50.1 强校验、实测数据（本机单 worker 压测 / 冷启动冒烟 / pytest 555 passed / 29 skipped）。所有命令均已在本机验证过，云上 Linux 路径按实际调整。

## A. 上云前（必须在部署前完成）

| # | 事项 | 具体操作 | 依据 |
|---|------|---------|------|
| A1 | **显式设置数据保留** | 生产 `.env` 写 `DB_RETENTION_DAYS=90`。默认 0 = 清理关闭 = 无限增长（13.6 KB/请求 ≈ 13 MB/天 ≈ **4.8 GB/年**），磁盘写满后会话落库/用量统计/检查点全部失败且重启不可恢复 | README 已知边界 v1.40.0 #1（硬要求） |
| A2 | **低峰定时清理任务** | `scripts/db_maintenance.py --cleanup` + `--vacuum` 排进 cron（低峰），只设置 A1 不排定时任务不算完成 | 同上 |
| A3 | **JWT_SECRET** | 生产 `.env` 必须配置随机长串。v1.50.1 起在线模式启动即强校验，缺失直接起不来（本机体检时已实际踩过一次：冷启动第一轮全挂） | `src/config.py` L394-398 |
| A4 | **API 密钥** | `DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY` 必需；`TAVILY_API_KEY` 可选（不填则联网兜底不可用，混合智能体降级走通用兜底） | `.env.example` |
| A5 | **环境变量优先级** | 系统环境变量 > `.env`（FR-034）。云平台上若已注入同名变量，`.env` 中的值不生效——排查配置问题时先查这一条 | `.env.example` 头部说明 |
| A6 | **前端构建** | `cd frontend && npm install && npm run build` → `frontend/dist`，FastAPI 同源托管（v1.51.0 网关模式下由 nginx :8080 反代到 app :8000 托管，仍无需单独起前端服务器） | README 快速开始 |

## B. 部署时

| # | 事项 | 具体操作 | 依据 |
|---|------|---------|------|
| B1 | 运行时 | Python 3.11+，`pip install -r requirements.txt`，用 venv 隔离 | README |
| B2 | **启动方式** | `uvicorn src.api.app:app --port 8000`（直连模式，systemd 托管）；**v1.51.0 网关模式**：`docker compose up -d --build` 双容器（gateway nginx :8080 → app :8000，仅 8080 对外）。⚠️ `scripts/start-local.ps1` 是 Windows 专用，Linux 云机不要照搬 | README / scripts/ / 部署规范 §8 |
| B3 | **worker 数** | 起始 1 worker。实测：单 worker 8 并发起 TTFT p95 +55%，16 并发吞吐不再增长（瓶颈 = 上游 LLM 排队 + GIL）；多 worker 内存 +354 MB/worker（未在本机验证）。加 worker 前先在云上重跑压测，不要直接开 4 | README 已知边界 #9 |
| B4 | **数据迁移** | 随代码迁移的运行数据：`app.db`（会话/审计/检查点）、`chroma_db/`（向量库）、`data/`（语料+评测集）、`logs/` 可不迁。⚠️ chroma_db 与 app.db 必须成套迁移，半套会导致检索空转 | 架构-存储层 |
| B5 | **auto_vacuum 重建** | 库文件 header 里的 `auto_vacuum=INCREMENTAL` 开关不随 `.env` 走——换机器/换库必须重新执行 `scripts/db_maintenance.py --enable-auto-vacuum`（脚本已内置紧跟 VACUUM） | `.env.example` app_db 增长治理段 |
| B6 | **管理员账号** | 云上首启后 `python src/main.py user --register boss --role admin` 创建管理员（注册默认 employee） | README |
| B7 | 文件权限 | Linux 上 `.env` 设 600，密钥不入 Git（已由 .gitignore 保证） | 惯例 |

## C. 部署后验收（缺一不算上线）

| # | 事项 | 具体操作 | 通过标准 |
|---|------|---------|---------|
| C1 | 服务健康 | 轮询 `GET /api/health` | 200 |
| C2 | **冷启动冒烟** | `python scripts/coldstart.py --workers 1 --runs 3` | 6 项断言全过：route==kb、无降级日志、无端口残留 |
| C3 | 全量测试 | `python -m pytest tests -q`（项目根为 cwd） | 555 passed / 29 skipped（版本升级后按 CHANGELOG 更新口径） |
| C4 | 四条基线 | v2 正向 67/67、负向 22/22、H 10/10、L 14–15/15 | 任一低于当前实测值即回滚 |
| C5 | 登录链路 | 员工/管理员双角色登录、SSE 流式问答带引用 | 有出处角标、无 500 |

## D. 上云后持续项

1. **备份策略**：Git 侧已有 backup 分支 + tag 双备份；数据侧需给 `app.db` + `chroma_db/` 定时快照（SQLite 用 `sqlite3 .backup` 热备，避免直接拷贝运行中的库文件）。
2. **磁盘水位告警**：A1+A2 落地后仍有检查点与日志增长，建议磁盘 80% 告警。
3. **检查点长对话风险观察**：`DB_CHECKPOINT_KEEP=2` 未验证 ≥10 轮长对话；若用户反馈「聊久了忘记前面说的」，调大 KEEP（4/8）再复测。
4. **评测口径警告**：跑基线必须写明入口——`src/main.py eval` 走单库不过滤可见性，与线上员工口径不等价（同一题集实测 125 vs 127）；引用数字必须标注链路。
5. **升级流程**：改代码 → 全量 pytest + 冷启动 → 单次提交 → backup 分支 + tag + 推送 → 云上拉取重启 → C1–C5 复验。

## 遗留风险（上云不解决，只是换环境存在）

- 库降级对用户不可见（v1.39.1 登记）：某向量库真坏时系统少一库继续跑，前端无显式提示。
- WAL 峰值未治理；孤儿数据 90 条未清理（涉及删用户数据）。
- L9 判定抖动（判定模型非确定性），L 基线对外只报 14–15/15 区间。
