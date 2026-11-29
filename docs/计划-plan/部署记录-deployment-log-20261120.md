# 部署操作记录（阿里云 ECS，2026-11-20）

> 依据：[部署规范-deployment-spec.md](部署规范-deployment-spec.md) · 项目版本 v1.50.2 · 服务器 Ubuntu-waab（106.15.227.145，Ubuntu 22.04.5，2 vCPU / 2 GiB / 40 GiB）

## 0. 结论

部署完成，六项验收全部通过，遗留事项（防火墙放行 8000）已于 2026-11-21 处理完毕（见 §6）。服务以 systemd 托管常驻运行，外网可访问。

## 1. Docker 卸载检查（任务 1）

实测逐项检查：`dpkg/snap/apt` 包查询、systemd 单元、运行进程、`/var/lib/docker`、`/var/lib/containerd`、`/etc/docker`、docker 用户组、apt 第三方 docker 源、`/usr/local/bin` 内 docker/compose、crontab —— **全部为空，服务器零 docker 残留**，无需卸载动作。规范 §2 已登记禁装条款。

## 2. 环境准备

- swap：新建 2 GiB `/swapfile`（600 权限），写入 fstab 持久化，`free -h` 确认生效。
- Python：Ubuntu 自带源只有 3.11.0rc1（候选版），加装 deadsnakes PPA 升至 **3.11.18**；`python3.11-venv` 一度处于 iU 未配置状态，`dpkg --configure -a` + `apt --fix-broken install` 修复为 ii。
- 运行时：`/opt/kbagent/.venv`（3.11），`pip install -r requirements.txt`（清华镜像）成功，导入 fastapi/chromadb/langgraph/jwt/bcrypt 验证通过；补装 `psutil`（loadtest 依赖）。

## 3. 部署过程（任务 4）

1. 本地构建前端（Node 25.8.2，`npm run build` → `frontend/dist`，10.2s）。
2. 打包白名单文件（tar.gz 33.4 MB：src/scripts/frontend/dist/data/app.db/chroma_db/requirements/mcp server ×2，排除全部文档与测试）→ SFTP 上传 → 解包 `/opt/kbagent`（154 MB）。
3. 生成服务器 `.env`（DEEPSEEK/SILICONFLOW 必需密钥 + TAVILY 可选 + **新随机 JWT_SECRET**（token_urlsafe 48）+ **DB_RETENTION_DAYS=90**），chmod 600。
4. systemd 单元 `kbagent.service`（单 worker / Restart=always / MemoryMax=1200M），enable + start。
5. cron `/etc/cron.d/kbagent-maintenance`：每日 03:30 `db_maintenance.py --cleanup --vacuum`。
6. 重跑 `--enable-auto-vacuum`：INCREMENTAL 生效，VACUUM 1.55 s，库文件 95,387,648 → 94,728,192 B。
7. `boss` 管理员账号已随 app.db 迁移（role=admin，沿用本地密码），未重建。

## 4. 验收结果（任务 5 / 规范 §6）

| 项 | 结果 | 证据 |
|----|------|------|
| C1 health | ✅ 200 `{"status":"ok","offline":false}`（本机 curl） | journald + curl |
| 前端页面 | ✅ `GET /` 200（FastAPI 同源托管） | curl |
| C2 冷启动冒烟 | ✅ **3/3 全过**：routes 全 kb、chunks=2532、degrade=0、offset 351–389ms、无端口残留 | `logs/v1391_coldstart_180630.jsonl`（验收后已清理） |
| C5 双角色登录+SSE | ✅ employee/admin 两账号登录 200，SSE 流式问答均正常返回，回答带 `[1]` 引用角标 | 临时验证脚本（验收后已删） |
| 服务自愈 | ✅ systemd `is-active=active`，原进程 111583 冒烟测试后仍稳定占 8000 | `ss -ltnp` |
| 资源水位 | ✅ 空闲态内存 used≈307Mi / available≈1.1Gi；磁盘 6.4G/40G（18%） | free / df |

C3 全量 pytest / C4 四条基线未在云上重跑（验收口径按部署清单为上云前已完成 555 passed / 29 skipped；如需云上复跑另计）。

## 5. 部署后清理（任务 6）

- 删除 `/root/kbagent-deploy.tar.gz`、冷启动冒烟日志（`v1391_cold_w1_r*.log` / `v1391_coldstart_*.jsonl`）。
- 删除验证用临时账号 `admin_deploy` / `emp_deploy` 及其 2 个会话与全部关联数据，`PRAGMA foreign_key_check` 为空，随后 VACUUM；清理后重启服务 health 200。
- 本地：打包 tar.gz 与 SSH/SFTP 辅助脚本（%TEMP%）已删。
- 清理后水位：磁盘 6.4G/40G，内存 available≈1.1Gi。

## 6. 遗留事项（已全部闭环）

1. ~~安全组放行 TCP 8000~~ → **已于 2026-11-21 完成**。核实结论：该服务器是**轻量应用服务器**（swasnext 控制台），不存在 ECS 概念的"安全组"，对应功能为实例详情 → **防火墙** 页签。已通过控制台添加规则：协议 TCP、端口 8000、来源 0.0.0.0/0、已启用（现规则共 5 条：80/443/22/ICMP/8000，上限 50 条）。复测：本机 `Invoke-WebRequest http://106.15.227.145:8000/api/health` → **200**，返回 `{"status":"ok","offline":false}`。访问入口 `http://106.15.227.145:8000`，管理员账号 boss（沿用本地密码）。
2. boss 密码沿用本地库原密码；如遗忘可在服务器上用 `python src/main.py user --register` 另建管理员。
3. cron 日志 `logs/cron_maintenance.log` 首次产出时间为明日 03:30 后，建议届时查看确认定时清理生效。
