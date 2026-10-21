# AGENTS.md — AI 会话开发规范（本仓库）

> 面向对象：任何在本仓库工作的 AI 助手（含新会话接手开发）
> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计，论文 + 系统双交付）
> 权威交接入口：[docs/计划-plan/交接文档-handover.md](docs/计划-plan/交接文档-handover.md) —— 接手先读它

---

## 1. 必守铁律（违反即返工）

1. **文档驱动开发**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**。开发任何功能前，先在《详细设计说明书-lld.md》补签名/表格（签名先行），再动代码。
2. **文档-代码联动**：每次优化/功能落地必须同步更新受影响文档——LLD、测试用例说明书（用例表 + 执行记录新章节）、功能规格说明书、接口/架构说明书（如涉及）、README（版本 + 功能 + 成果）、TodoList、功能清单 xlsx。**v0.4.0 曾因漏更新引发全量审计返工，勿重蹈**。
3. **Git 双备份推送**：推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交 → `git tag vX.Y.Z` → 推送 master + backup 分支 + tag 三者。master 永远最新。
4. **经验仓库回写**（`d:\学习\经验仓库\经验仓库\`）：踩坑与模板沉淀写入对应分类目录 + **手动**更新其索引-index.md（rebuild 脚本含失效 E 盘路径，勿运行）。
5. **前端卡点**：FR-030~033 开工前，必须先以设计师身份产出**非 AI 风** UI 方案（多套）交用户拍板，**拍板前禁止写前端代码**。
6. **术语白话**：文档/回复中术语首次出现用（）加白话解释。
7. **论文**：正文等学校模板到位后再写，勿提前开工。

## 2. 环境事实（踩过的坑，直接照做）

| 事项 | 规则 |
|---|---|
| 解释器 | 一律用项目 venv：`.venv\Scripts\python.exe`（系统 Python 缺依赖）；pytest / CLI 同理 |
| Shell | Windows PowerShell 5.1：不支持 `&&`（用 `;`）；不支持 tail；`python -c` 超一行逻辑写临时 .py |
| 中文管道输入 | `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false`，长输入用 UTF8 文件中转 |
| 配置文件读取 | 统一 `encoding="utf-8-sig"`（PS5.1 的 UTF8 必带 BOM） |
| Git 身份 | `git -c "user.name=纸鹞石" -c "user.email=942740052@qq.com"` |
| Commit message | 写入 `.git/COMMIT_MSG_TMP` 文件再 `git commit -F`（避开 PS5.1 引号转义坑） |
| 离线验证 | 全链路离线可测（`--offline` + 假模型 + 静态数据），**测试不允许依赖网络** |
| MCP 坑 | adapters 0.3.2 无 `async with`；工具 async-only（invoke 判 `coroutine` 后 `asyncio.run(ainvoke)`）；结果为 content blocks 需提取 text |

## 3. 验证流程（每个功能收口必做）

1. LLD 签名补全 → 2. 代码实现 → 3. pytest 新增用例（离线可测）→ 4. 全量 `pytest tests -q` 全绿 → 5. CLI 实跑真实链路（在线 + 离线）→ 6. 文档全联动（§1.2 清单）→ 7. 经验仓库回写（如有坑）→ 8. Git 双备份推送（§1.3）

## 4. 目录结构速览

```
├── AGENTS.md / README.md            # 本规范 / 项目门面（版本、能力、命令）
├── mcp_demo_server.py               # MCP 演示 Server（FastMCP stdio）
├── docs/
│   ├── 设计-design/                  # 9 份说明书 + 功能清单 xlsx（LLD 为开发直接依据）
│   ├── 计划-plan/                    # 长期计划 / 周期 / TodoList / 交接文档
│   └── 论文-thesis/                  # 提纲 / 开题（正文等模板）
├── src/                              # config / main(CLI 六模式) / db / auth / document / retrieval / qa / guard / agent / eval / web(Streamlit 前端：问答端 + 管理端) / utils
├── data/                             # 知识库素材 + 评测集
└── tests/                            # pytest 105 项全离线
```

## 5. 当前版本与下一步（详见交接文档 §6）

- 当前 **v0.5.2**：42 项功能已实现 40 项，pytest 105/105，CLI 层 + Web 层功能全部收口（认证/RBAC/可见性 + 配置/空间/日志 + Streamlit **双端拆分前端**：问答端三页 + 管理端四页 + 活动栏 + 深浅双主题）
- 下一步顺序：**论文（等学校模板，素材已备齐）**；可选补 FR-013 追问澄清（LLM 提示词层独立小功能）
