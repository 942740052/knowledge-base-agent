# 交接文档（Handover）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计 A 项目）
> 当前版本：v1.55.2（2026-12-18），Wiki 迁移与阅读见 §88，默认模型见 §86–87。
> 历史交接版本：v1.44.0（2026-11-13，**员工端快速添加模型**——对话页模型弹层新增「添加模型」入口：新组件 ModelQuickAddDialog 两层单弹窗（服务商卡片 DeepSeek / 硅基流动 / 自定义 → 表单：请求地址 + 模型 ID + 显示名称 + API 密钥 + 连通性测试），保存即刷新列表并选中；`provider` 服务商展示标识入库（`_clean_provider` 宽松校验：strip / 超 32 截断 / 空白缺省回落 `openai-compatible`），/models 带 provider 徽标；pytest **533 passed / 29 skipped**，详见 §82）。上一版 v1.43.0（2026-11-13，**员工端模型归属**——`model_config` 加 `owner_id`（NULL=公共），员工可建私有模型并在对话中使用，列表视角过滤 / 改删仅 admin 或 owner / 设默认仅 admin / chat `model_id` 越权 403，前端 /models 对员工开放并带归属徽标；pytest **532 passed / 29 skipped**，详见 §81）。前序 v1.42.1（2026-11-13，**删除文档同步撤销发布授权**——`DELETE /api/docs/{source}`、CLI `build --remove`、`build --rebuild` 三路删文档入口全部先撤 `doc_visibility` 再删向量/文件，修复删除已发布文档残留孤儿授权行，详见 §80）。前序 v1.42.0（2026-11-12，**模板短文档重排补充文档身份**——`_rerank_text` 在「source 位于 `经验仓库/04-模板-templates/` 且问句含『模板』」时前置 `文档：<文件名主干>`；员工 138 正向 **125→127**（+2 / 0 掉分）、负向 16/16，v2 67/67 + 22/22、H 10/10、L 15/15，**风险：Agent 模板题 rerank 余量仅 +0.0129**，详见 §79）。前序 v1.41.0（2026-11-11，**发布授权统一 + 授权层对账**——发布态收敛到唯一写入点 `document/visibility.py`，见 §78.8）。前序 v1.40.1（2026-11-10，**`app.db` 增长治理 F-05（冻结期例外 / 用户授权）**——同口径实测 40,857.6 → **13,619.2 B/请求（−66.7%）**，但**默认配置仍是无限增长**、**检查点裁剪对长对话的影响未验证**，两条硬边界见顶部 **§0 接手必读**，实现细节见 §78）。前序 v1.39.0（2026-11-09，**压测/测量轮：多 worker · 真实并发 · 长时间稳定性**——纯测量、`git diff -- src` 为空；多 worker 在 Windows 能跑（N=1/2/4 → 总 RSS 382.2/736.3/1448.2 MB，≈+354 MB/worker）；并发 8 开始劣化、16 明显（TTFT p99 4587/3873/5945/10038 ms，错误 0）；30.08 分钟浸泡 RSS +11.5 MB（+1.9%）、错误率 0.1%，不足以判定泄漏；见 §75。前序 v1.38.0 徽标四类 + `qa_record.route` 见 §74，v1.37.0 联网兜底总开关见 §73，v1.36.0 联网兜底审计见 §72，v1.35.0 移除 Docker 见 §71，v1.34.1 窄规则默认开启见 §69/§70）
> 主仓库：[GitHub 942740052/knowledge-base-agent](https://github.com/942740052/knowledge-base-agent)（`origin`，master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）。原 Gitee 仓库保留为 `gitee`。
> 运行形态：FastAPI（`:8000`）+ Vue 3 SPA（`frontend/dist` 静态托管），Streamlit 已于 v1.2 彻底移除
> 用途：任何新会话 / 新协作者接手开发时的**唯一权威入口**，读完即可继续开发

---

## 0 接手必读：两条硬边界（v1.40.0 起，先看这两条再看别的）

> 这两条是**已知未解决项**，不是「顺手注意一下」。任何人接手——尤其是**要上云 / 要长期跑**——必须先读完本节。逐条证据见 §78。

### 0.1 默认配置下 `app.db` 仍然无限增长（13.6 KB/请求，**没有上限**）

- v1.40.0 把增长从 **40,857.6 → 13,619.2 B/请求（−66.7%）**，但**这只是降速，不是封顶**。
- `DB_RETENTION_DAYS=0` / `DB_RETENTION_MAX_ROWS=0` 是**「不删数据」的安全默认**，含义是**清理功能关闭**——**不等于「增长已解决」**。默认配置下 `qa_record` / `message_usage` 与每会话保留的 2 个检查点**一条都不会被删**。
- 换算（13.6 KB/请求，按「每个请求都是新会话」的上限口径；同会话续聊稳态远低于此，但只要有新会话就单调增长）：

  | 频率 | 每天 | 每月 | 每年 |
  |---|---:|---:|---:|
  | 1,000 次/天 | ≈ 13 MB/天 | ≈ 400 MB/月 | ≈ **4.8 GB/年** |

- **上云（阿里云）前必须显式设置 `DB_RETENTION_DAYS`（建议 90）**，并把 `scripts/db_maintenance.py --cleanup` + `--vacuum` 排进低峰定时任务；否则磁盘终将写满。磁盘写满后 SQLite 写入失败会连带**会话落库、用量统计、LangGraph 检查点**全部失败，问答链路不可用，且**重启也恢复不了**（磁盘满不是进程内状态）。
- 启用清理会**删历史数据**：超期的 `qa_record` / `message_usage`、`pending`/`rejected` 记忆候选；`confirmed` 长期记忆与 `session` 会话本身**永不删**。
- **本机库已开启 `auto_vacuum=INCREMENTAL`（值 2，2026-11-10 执行）**：文件 93,069,312 → 92,606,464 B（−0.50%，`VACUUM` 2.63 s），`integrity_check=ok`、`freelist` 3→0、各表行数逐表一致。**但 INCREMENTAL 不是「删了就缩文件」**——空闲页只进 freelist，要 `PRAGMA incremental_vacuum` 或定时任务才会真正回收，**当前没有配置任何定时触发**；历史碎片也只被那一次 `VACUUM` 清掉。执行记录与快照见 §78.7。

### 0.2 检查点裁剪对长对话的影响**未验证**（残留风险，不是已验证安全）

- **已证**：E2E（dist/dev 各 29 passed）与四条基线（89/89、10/10、L 14–15/15 区间）通过；多轮对话不报错；`get_history` 历史回放正常；`SqliteSaver.get_tuple` 能取回最新状态（新测试覆盖）。
- **未证**：连续多轮（**≥10 轮**）长对话中，**早期轮次的信息是否仍被正确带入**。`DB_CHECKPOINT_KEEP=2` 只保留最近 2 个检查点，LangGraph **状态回溯的可用深度相应缩短**——被裁掉的中间态不可恢复。
- 口径：**这是残留风险，不是已验证安全**。若后续出现「聊久了忘记前面说过的话」，**优先怀疑此项**；回退方式是把 `DB_CHECKPOINT_KEEP` 调大（4 / 8），代价是每请求字节线性增加（估算见 `.env.example` 注释）。
- 该限制同时登记在《功能规格说明书》**已知限制 L-03** 与 v1.40.0 报告 §9。

---

## 1. 项目当前状态一览

| 维度 | 状态 |
|---|---|
| 功能进度 | **42 项功能清单已实现 41 项**（16 项高优先级 MVP + Web 前端全部完成）；v1.8.x 另交付 4 项平台能力（模型管理 / 自定义智能体 / @知识库 / 对话附件），不占 FR 编号 |
| 当前版本 | **v1.44.0（员工端快速添加模型，见 §82）** ← v1.43.0（员工端模型归属，见 §81） ← v1.42.1（删除文档同步撤销发布授权，见 §80） ← v1.42.0（模板短文档重排补充文档身份 + 评测双口径，见 §79） ← v1.41.0（发布授权统一 + 授权层对账，见 §78.8）← **v1.23.0（结构化切分重建 + 父子块溯源，见 §52）** ← v1.22.1（标签取证 + 必需块覆盖率 + V-01 补词，见 §51）← v1.22.0（评测集管理界面化，见 §50）← v1.21.0（FR-013 追问澄清·方案 B，见 §49）← v1.20.4（检索脏源过滤，见 §48）← v1.20.2（乱码会话清洗脚本化 + 三条口径留痕，见 §45） ← v1.20.1（收尾项：3 条乱码会话归置 / `list_docs` 真实列举工具 / requirements 上下界 / uploads 结论 / <960px 窄视口，见 §44）← v1.20.0（管理端 UI 可用性修复，见 §43）← v1.19.9 P2 浏览器 E2E 补齐（见 §42）← v1.19.8 P1 单测（见 §41）← v1.19.7 P0 单测（见 §40）← v1.18.3（全量对齐 WeKnora·会话管理收尾 + 引用细节：重命名/置顶/删除 + 检索过程行/相似度徽章，见 §37） ← v1.18.2 引用 UI 复刻（见 §36）← v1.18.1 对话细节四件（见 §35）← v1.18.0 FAQ 直答 + KB 选择（见 §34）← v1.17.0 多知识库（见 §33）← v1.16.0 知识搜索（见 §32）← v1.15.0 UI 二期（见 §31）← v1.14.0 UI 一期（见 §30）← v1.13.0 集成中心一期（见 §29）← v1.12.0 复刻五期（平台能力与对话闭环，见 §28）← v1.11.0 复刻四期（检索与入库增强，见 §27）← v1.10.0 复刻三期（对话体验增强，见 §26）← v1.9.9 附件低分噪声丢弃 ← v1.9.8 无效 @ 显式 400 ← v1.9（知识库空间文档管理 + 问答检索参数面板）← v1.8.5 模型配置字段校验 + 生效来源可观测 ← v1.8.4 智能体类型 × 联网联动校验 ← v1.8.3 智能体行为差异化 ← v1.8.2 智能体 19 项配置全量落地 ← v1.8.1 用户实测四项修复 ← v1.8 对齐 WeKnora 二期（模型管理 / 智能体 / @知识库 / 附件）；逐版本明细见 §16 / §17 |
| 测试 | pytest **533 passed / 29 skipped**（v1.44.0 全量实跑，2026-11-13；v1.42.0 基线 528/29 见 `docs/审查-review/v1.42.0-metrics/pytest_all_dual_v142.log`；未设 `E2E_BASE_URL` 时 29 条 skip）+ `npm run build` 通过 + 浏览器 E2E **dist/dev 各 29 passed**（2026-11-10 实测） |
| 检索质量 | 2026-11-12 v1.42.0 双口径实跑：`data/eval_dataset_v2.json` 89 题（67 正 + 22 负）宽松判据命中 **67/67**、拒答 **22/22**，严格判据 **NA**（题集无 `source` 标注）；员工题集 138 正 + 16 负：宽松判据 **127/138（92.03%）**、严格判据 **126/138（91.30%）**、负向 **16/16**；H **10/10**、L **15/15**（L 历史有 14–15/15 抖动，不宣称稳定满分）。历史（v1.23.0，45 块）Top-1 **0.985075**、MRR@10 **0.992537**、必需块覆盖率 **0.666667**；`rerank_refuse_threshold=0.39` 未变 |
| 幻觉治理 | 对比实验 8 题：裸调编造率 25% vs RAG+拒答闸 **0%** |
| 认证权限 | bcrypt 注册登录（种子不可登录）+ RBAC 矩阵 + 文档可见性三通道过滤（FR-027/028/029）；**v0.6.0 修复注册页提权漏洞，v0.7.0 改版未回归（TC-070 守住）**；v1.8.2 起认证响应白名单脱敏（id / username / role / created_at），不再返回 `password_hash` |
| 系统管理 | 参数三级优先级（CLI > JSON > 默认值，密钥不可注入）+ `--collection` 多空间隔离 + 日志全链路落文件可追踪（FR-035/036/037） |
| 模型配置（v1.8） | `model_config` 表 + `/api/model-configs` CRUD（admin 写 / 全员读 / Key 只回 `key_configured` 布尔）；对话按「显式 `model_id` → 智能体专属 → DB 默认行 → `.env`」四级回落；v1.8.5 起写入侧字段校验 + `GET /api/model-configs/effective` 暴露当前生效来源（db/env/none/offline） |
| 自定义智能体（v1.8.2） | `agent` 表 19 项扩展列（运行模式 / 类型 / 专属模型 / 采样参数 / 历史上限 / 欢迎语 / 推荐问题 / 检索绑定 / 严格库 / 联网 / 附件 / 工具 / MCP / 技能 / 长期记忆 / 启停），均被对话链路真实消费；`GET /api/agents/catalog` 能力目录同源下发 |
| 知识库空间（v1.9） | 空间 = **授权口径的业务域视图**（物理共用同一 Chroma collection，检索内核零改动）：`shared` = 已授权 employee 的 source，`private` = 其余；`GET /api/spaces` 返回文档数 / 内容块 / 内容节 / 最近索引；空间内列表与上传（上传即按空间自动授权）+ 移入移出 + 文档详情 + 原文下载（路径限定 `data_dir`） |
| 检索参数面板（v1.9） | 问答页可调 `top_k` / `hybrid_candidate_k` / 双拒答阈值 / `chat_temperature` / `retrieval_mode`；`dataclasses.replace` 生成**请求级 Config 快照**（每请求重建图，全局零污染）；`GET /api/retrieval/defaults` 与 Config 同源下发默认值与范围；非法键 / 越界值 400；localStorage 记忆 + 恢复默认 |
| 前端 | **Vue 3 + TypeScript + Vite + Element Plus**（`frontend/`）：纯侧栏应用壳（260px，可收起 72px）+ 登录注册 / 问答（SSE 流式 + stage 指示条 + 引用切片浮层 + @知识库 + 附件 + 智能体/模型弹层）/ 会话 / 知识库（文件夹树 + 切片抽屉 + 任务中心）/ 智能体（双栏 19 项配置）/ 产物 / 工具箱 / Wiki 图谱 / 管理（模型管理 + 用户权限 + 运行日志）/ 个人中心；`npm run build` 产物由 FastAPI 静态托管（HTML `no-cache` + assets `immutable`） |
| 论文 | 素材已备齐，**等学校模板**（用户后续提供后再启动） |

## 2. 技术栈与架构要点

- **链路**：文档加载（md/txt/pdf/docx，支持 `.kbignore`）→ **结构化切分**（v1.23.0：标题建 section / 表格整块转结构化文本 / 列表与代码块整块保留 / 超长段语义细切；子块 `parent_content` 存父块正文）→ bge-m3 向量化 → Chroma 入库；生成前 `expand_to_parent` 用父块正文替换子块正文（条数、顺序、引用不变）
- **检索**：混合检索（BM25/jieba + 向量双通道 → RRF 融合）→ bge-reranker-v2-m3 Cross-Encoder 重排 → 双口径拒答阈值（rerank **0.39**（v1.23.0 重标）/ cosine 联动）
- **编排**：LangGraph 状态图 `rewrite_node → classify_node → route_decision → {kb / casual / fallback / refuse / tools / clarify} → audit_node → END`；SqliteSaver 检查点持久化多轮记忆（thread_id 隔离会话）
- **工具**：本地演示工具（时间/天气/花名册，静态数据离线可测）+ MCP stdio 外部工具（mcp_demo_server.py，FastMCP 公告查询）；在线 bind_tools 单轮 ReAct，离线规则选工具降级
- **降级**：8 处故障点全覆盖（见接口设计说明书 §4.2 与 LLD §2.8 降级链路全景表），全部 WARN 留痕不崩溃；两类拒答文案分离：`REFUSAL_MESSAGE`（未收录）vs `UNAVAILABLE_MESSAGE`（暂不可用）
- **认证与权限（v0.4.6）**：bcrypt 哈希（密码单向加密）/ 种子 cli_user 占位哈希不可登录 / `has_permission` 动作矩阵（upload/delete/config 仅 admin）/ `--user` 登录态注入（会话归属 + 检索过滤）
- **文档可见性（v0.4.6）**：`doc_visibility` (source, role) 唯一索引映射 + 检索三通道过滤（向量 filter / BM25 语料预过滤 / rerank 继承）；admin/免登录 → None（不过滤 = 全可见）；employee 空可见 → 检索恒空 → 统一拒答（不泄露未授权文档存在性）
- **持久化**：SQLite（user 用户 / doc_visibility 授权映射 / session 会话登记 / qa_record 审计明细 / LangGraph checkpoints），CLI 免登录归属种子用户 `cli_user`

## 3. 已实现功能（41 项，按版本）

| 版本 | 功能 |
|---|---|
| v0.3.0 | FR-001~005 文档链路 / FR-009~012 问答 / FR-018~020 拒答引用 / FR-022~023 编排记忆 / FR-034 密钥 / FR-038 离线自检 |
| v0.4.0 | FR-016 混合检索 / FR-017 重排 / FR-041 幻觉对比实验 |
| v0.4.3 | FR-006/007/008 增量更新 / 删除 / 列表 |
| v0.4.4 | FR-021 审计落库 / FR-014 会话历史 / FR-015 查询改写 |
| v0.4.5 | FR-024 工具调用 / FR-025 MCP 集成 / FR-026 完整降级链路 |
| v0.4.6 | FR-027 用户认证 / FR-028 角色权限 / FR-029 文档可见性 |
| v0.4.7 | FR-035 配置管理 / FR-036 知识库空间 / FR-037 日志管理 |
| **v0.5.0** | **FR-030 Web 问答界面 / FR-031 文档管理界面 / FR-032 引用高亮 / FR-033 会话列表** |
| v0.5.2 | 管理端四节 + 活动栏 + 深浅双主题 + 三栏外壳（**v0.6.0 已作废活动栏与默认深色口径**） |
| **v0.6.0** | **前端企业级改版**：统一设计系统 `design.py` / 统一侧边栏 `nav.py`（删活动栏）/ 浅色默认主题 / **【安全】注册页角色自选移除** / 登录注册卡片化 / 问答页布局重构 + 引用来源 + 反馈 + 导出 / 会话管理（重命名·删除·置顶）/ 管理端 RBAC 三级页 |
| **v0.7.0** | **前端第二轮精修**：**设计令牌真正统一**（`theme._STRUCT` 结构令牌 + `design.py` 重写 + 翡翠绿 `#10B981` 主色深浅统一）/ **48px 全局顶部栏** `nav.topbar()` / **240px 侧边栏 + 流体内容区**（问答 900 / 管理 1200）/ **左右分栏登录页**（密码强度提示）/ **操作反馈 `feedback.py`**（Toast + 危险操作二次确认）/ 逐页精修（面包屑状态栏 + 可折叠引用 + 消息 hover 操作条 + 卡片分区）/ **空状态插画** / **暗黑模式适配** |
| **v0.8.0** | **前端第三轮精修**：**登录页单卡片 3D 翻转**（45:55 分栏 + ≥80px 安全边距）/ **组件风格统一**（设计系统 v3：分段控件 / 绿色文字按钮 / 四级文字体系 / 文件类型标签 / 统计卡 tone / 空间卡角标 / 危险红按钮通用态 / 输入框外壳浅色化 / 自定义复选框）/ **信息层级分层**（问答页顶部分层 / 2×2 引导卡 / 输入框 48px / 会话条目状态）/ **卡片化** + **文字可读性治理** / **JWT 无状态登录态 `auth_jwt.py`** |

未实现 2 项：FR-013（追问澄清，可选独立小功能）/ FR-039（评测集管理，已随评测流程使用，仅缺独立管理界面）。

> **v0.6.0 / v0.7.0 均未新增功能编号**——42 项功能清单与「已实现 40 项」口径不变；v0.7.0 是 FR-027 / FR-028 / FR-030 / FR-031 / FR-033 的**能力扩充与口径修订**（详见功能规格说明书 §6）。
> **v1.1 起进入「前后端分离 + 平台形态演进」，同样不新增 FR 编号**；v1.8.x 的平台能力（模型管理 / 自定义智能体 / @知识库 / 对话附件）见 §16。

## 4. 开发铁律（违反即返工）

1. **文档驱动开发顺序**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**；每轮开发先补 LLD 签名（表格形式），再写代码。
2. **文档-代码联动**：每次优化必须同步更新受影响文档（LLD / 测试用例执行记录 / 功能规格 / README / TodoList / 功能清单 xlsx / 架构或接口说明书），**漏更新曾在 v0.4.0 发生并引发全量审计返工**。**README 只写「当前状态」，版本历史一律写 `CHANGELOG.md`；每次迭代必须「README 当前状态 + CHANGELOG 顶部一条」同时改。**
3. **Git 双备份**：每次推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交新版本 → `git tag vX.Y.Z` → 推送三分支（master + backup + tag）。
4. **经验仓库**（`d:\学习\经验仓库\经验仓库\`）：开发中踩的新坑 / 沉淀的模板**必须**写入对应分类目录并手动更新索引-index.md（rebuild 脚本有失效 E 盘路径，勿用）。
5. **术语首现加白话**：文档与回复中术语第一次出现用（）解释。
6. **【安全】RBAC 前端不得自选角色**（v0.6.0 新增）：注册链路一律 `employee`，前端不提供角色选择控件——角色分配能力**完全收归管理端「用户与权限」页**。改注册页时不得新增 `st.selectbox("角色", ...)` 或读 `reg_role`。
7. **【视觉口径】默认浅色主题**（v0.6.0 新增）：`web/theme.py` 的 `DEFAULT_THEME = "light"`，深色降为可切换备选。历史归档件 `前端UI方案-demo-trae.html` 是**深色 IDE 风格**（保留不改，作为深色主题取值来源）——与当前默认口径不同属预期，非笔误。
8. **【视觉口径】v0.7.0 设计令牌**（v0.7.0 新增）：改样式**必须走令牌，不得写死色值**——主色 `#10B981`（**深浅两主题共用**，登录页与内页绿色不得有色差）；灰阶五色 `#F8FAFC` / `#F1F5F9` / `#CBD5E1` / `#64748B` / `#1E293B`（弃纯黑纯白）；圆角 8/6/4px；阴影三级；字体栈 `Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`；字号四级（16/14/14/12px + 行高 24/22/20/18）；动效 150–200ms ease-out。结构令牌登记在 `theme._STRUCT`，颜色令牌在 `theme.THEMES`。
9. **【布局】Streamlit 自绘布局三条纪律**（v0.7.0 新增，详见 AGENTS.md §3.2）：① 组件不可被 HTML 标签包裹 → 用 `st.container(key=...)` 拿 `.st-key-*` 钩子；② 自绘 fixed 顶栏要处理 `stHeader` 遮挡（`pointer-events: none` + 压低 z-index）；③ 表格列对齐必须表头与数据行**同权重 `st.columns`**。
10. **【交互】Streamlit 交互与状态驱动三条纪律**（v0.8.0 新增，详见 AGENTS.md §3.3）：① **`st.markdown` 里的 `<script>` 不执行** → 交互入口必须原生 widget，视觉状态由**server 端 class**（`st.container(key=...)`）驱动；② 组件不可被 HTML 包裹 → 3D 翻转用 CSS 定位**兄弟节点**；③ 隐藏面 `visibility: hidden` 必须**同时** `pointer-events: none`。
11. **【视觉口径】v0.8.0 组件规范**（v0.8.0 新增，详见 AGENTS.md §1.11）：**五态交互**（默认/hover/选中/聚焦/禁用）+ **四级文字体系**（`.t-l1` ~ `.t-l4`）+ **承载信息的辅助文案不得用 `--text3`**（一律 `--text2`）+ **组件色系走 tone 类**（`stat_card(..., tone=)`，不靠 `:nth-of-type` 顺序兜底）。

## 5. 环境与命令速查

- **解释器**：项目 venv `d:\学习\企业知识库Agent-knowledge-base-agent\.venv\Scripts\python.exe`（手敲命令必须用它或先激活，系统 Python 缺依赖）
- **密钥（v1.8.5 口径）**：代码读 `DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY`（必需）+ `TAVILY_API_KEY`（联网搜索，可选）+ `JWT_SECRET`（令牌签名，可选）。来源二选一：① **系统环境变量**（本机现状——两个 Key 均在 Windows 用户环境变量，进程直接继承）；② 项目根 `.env`——**复制模板再改**：`Copy-Item .env.example .env`，把 `sk-xxxx` 换成真实 Key；**模板本身严禁填真实 Key**（会随 Git 提交）。`load_dotenv` 不覆盖同名系统变量，两边填不同值以系统变量为准。
- **模型优先级链（v1.8 起）**：请求显式 `model_id` → 智能体 `model_config_id` → DB `model_config.is_default=1` → `.env` 全局配置；`GET /api/model-configs/effective` 可查实际生效来源（`db` / `env` / `none` / `offline`）与告警。
- **PowerShell 5.1 坑**：不支持 `&&`；中文管道输入需 `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false` + 文件中转；配置文件读取统一 `utf-8-sig`（详见经验仓库 PowerShell5编码坑全集）
- **常用命令**（详见 README §五）：`build --rebuild` / `chat --thread-id x` / `sessions [--thread-id x]` / `eval` / `experiment` / `pytest tests -q`
- **用户与权限（v0.4.6）**：`user --register 用户名 [--role]` / `user --list-users` / `user --grant 来源 --role` / `user --revoke 来源 --role`；登录态注入 `chat/sessions/build --user 用户名`（getpass 输密码）
- **知识库空间（v0.4.7）**：`build/chat/eval --collection 空间名`（默认 kb_collection，多空间完全隔离；显式指定优先于 --config JSON）
- **MCP 演示**：`--config` JSON 传 `{"mcp_command": "python mcp_demo_server.py"}`（路径正斜杠）
- **运行方式（v1.2 起唯一形态：FastAPI + Vue 3 SPA；Streamlit 已删除）**：
  - 后端：`uvicorn src.api.app:app --port 8000`（项目根目录、项目 venv）→ `http://localhost:8000`（同时静态托管 `frontend/dist`，生产单端口即可用）
  - 前端开发：`cd frontend && npm run dev` → `http://localhost:5173`（`/api` 代理到 8000）；**改完前端必须 `npm run build`**，8000 托管的才是新产物
  - 缓存策略（v1.5.1）：HTML 入口 `Cache-Control: no-cache`、`/assets/` 长 hash 资源 `immutable` 一年；若仍见旧界面先 Ctrl+F5
  - 路由：登录 / 问答 / 会话 / 知识库 / 智能体 / 产物 / 工具箱 / Wiki / 管理（总览·用户·模型·日志）/ 个人中心；admin 路由由 `meta:{admin:true}` 守卫
  - 测试账号：`boss/admin123456`（admin）、`demo/demo123456`（employee）
  - **勿加 `--reload` 跑验证**：后台任务里 WatchFiles 的重载事件会把整个 job 杀掉（exit -1 / ERR_CONNECTION_REFUSED），改动后手动重启即可

## 6. 下一步开发路线（按序执行）

1. **论文（等学校模板，用户会提供）**：正文等模板到位后再写；素材已备齐（测试用例说明书执行记录最新为 v1.8.5，历史见 §14 / §13 / §12 + 幻觉实验 §5.3 + 调优留痕 §4.3）。
2. **前后端分离演进（v1.1，✅ 已完成，以下仅作历史存档）**：框架文档已全部入框（架构说明书 v1.1 双端形态 / HLD §1.11~1.12 / LLD §1.10.4 / 接口说明书 §8 / README），蓝本见《前后端分离演进方案-architecture-evolution.md》。按阶段推进：**阶段 1 后端 API 化 ✅ 已完成**（`src/api/` FastAPI 网关：auth/chat SSE/sessions/docs/admin + JWT `Authorization` 头鉴权中间件，Streamlit 双轨并存、令牌互认；pytest 197/197 含 `tests/test_api.py` 10 条）→ **阶段 2 前端 SPA ✅ 已完成**（`frontend/` **Vue 3 + Vite + Element Plus**（用户拍板）：登录注册 / SSE 流式问答 + 引用卡 / 会话列表 / 管理端四页；axios 拦截器 + 路由守卫；`npm run build` 产出 dist 由 FastAPI 静态托管；Playwright 浏览器全链路验证通过）→ **阶段 3 收尾 ✅ 已完成**（CORS：dev 经 Vite 代理同源、生产静态托管无需 CORS；**静态托管** `frontend/dist` 实测 `:8000/` 返回 SPA；**Playwright 前后端联调**：SPA 登录 → SSE 流式问答 + 引用卡 → 会话列表全链路打通；Streamlit 保留 SSR 兼容形态，JWT 令牌互认）。铁律：签名先行 → 代码 → 测试 → 文档联动。
3. **v1.8.x 收尾与可选项**：① 清理 3 条标题/问题为 `????` 的测试会话（v1.8.5 排查发现的 PowerShell 编码残留，回答内容正常）；② 可选——按 `.env.example` 生成一份本机 `.env` 兜底（当前无 `.env`，两个 Key 全在系统环境变量）；③ ~~暂缓方案「知识库空间文档管理 + 检索参数面板」~~ **已于 v1.9 落地（见 §17）**。
4. **可选补齐 FR-013 追问与澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。

> a7（v0.4.6）、a8（v0.4.7）、a9（v0.5.0 Web 前端）均已收口完成：CLI 层 + Web 层功能全部落地，pytest 85/85。
> a10（v0.5.2 双端拆分）收口完成：管理端四节 + 活动栏 + 深浅双主题落地，pytest 105/105 + Playwright 逐页验证。
> **a11（v0.6.0 企业级改版）收口完成**——详见 §10。
> **a12（v0.7.0 前端第二轮精修）收口完成**——详见 §11。
> **a13（v0.8.0 前端第三轮精修）收口完成**——详见 §12。

## 7. 上一轮（v0.5.2）新增/修改文件清单

> v0.6.0 的文件清单见 **§10.2**；本节保留 v0.5.2 记录以供追溯。

| 文件 | 变更 |
|---|---|
| `src/web/theme.py` | **新增**：深/浅双调色板（THEMES 令牌表 / current_theme / set_theme / toggle_theme / palette_css / streamlit_theme） |
| `src/web/rail.py` | **新增**：活动栏（52px 竖条，rail 渲染 + `_link` 用 `st.page_link` 真实跳转，未注册页退化为禁用按钮） |
| `src/web/shell.py` | **新增**：三栏外壳 `open_layout(active, user, cfg, side_kind)` + `hide_native_sidebar` |
| `src/web/pages/admin/docs.py` | **新增**（由旧 `pages/docs.py` 迁入）：管理端文档管理（上传 / IDE 表格 / 授权 / 删除 / stat-bar） |
| `src/web/pages/admin/users.py` | **新增**：用户与权限（用户表 + 可见性矩阵，**只读**，矩阵两列 admin/employee） |
| `src/web/pages/admin/spaces.py` | **新增**：知识库空间（collection 卡网格 + 切换当前空间 + ghost 新建卡只提示不真建） |
| `src/web/pages/admin/logs.py` | **新增**：运行日志（终端样式 + ALL/INFO/WARN 过滤 chip） |
| `src/web/pages/docs.py` | **删除**：迁移至 `pages/admin/docs.py`（避免两份文档管理页） |
| `src/web/bootstrap.py` | **修改**：CSS 变量化（颜色全部走 CSS 变量，结构与调色板分离）+ 管理端原语（admin_sidebar / admin_topbar / space_card / log_lines / user_table_html / visibility_matrix_html / _session_date_label）+ `inject_theme(theme)` 参数化并同步 `st.context.theme` |
| `src/web/app.py` | **修改**：注册管理端四页（`/admin_docs` `/admin_users` `/admin_spaces` `/admin_logs`） |
| `src/web/pages/chat.py` | **修改**：接入三栏外壳 + 深浅主题切换按钮 + 输入区状态行（模型/检索/可见性） |
| `src/web/pages/sessions.py` | **修改**：接入三栏外壳 |
| `tests/test_web_admin.py` | **新增**：20 项（theme / 管理端原语 / 四页 AppTest / 两端独立 / 权限守卫，全离线） |
| `tests/test_web.py` | **修改**：DOCS_PAGE 路径改为 `pages/admin/docs.py` |
| 文档联动 | LLD §1.10.1（新增小节：theme / rail / shell / 管理端四页签名）+ 接口说明书 §5 + 功能规格 + 测试用例 §1.9 TC-039~045 + §10 执行记录 + README + TodoList + 本文 |

## 7.1 上一轮（v0.5.0）新增/修改文件清单

| 文件 | 变更 |
|---|---|
| `.streamlit/config.toml` | **新增**：Trae 风格主题（智能绿 #00D68F + 深色画布 + 等宽字体） |
| `src/web/__init__.py` | **新增**：Web 表示层包说明 |
| `src/web/bootstrap.py` | **新增**：共享基础设施——load_config（缺密钥自动降级离线，测试注入点）/ ensure_app / switch_or_stop / current_user / require_login / require_admin / get_graph / clear_graph_cache / stream_answer（双通道流式）/ citeify / refcard_html + Trae CSS |
| `src/web/app.py` | **新增**：主入口 st.navigation 角色路由 + 登录态守卫 |
| `src/web/pages/login.py` | **新增**：登录/注册页（FR-027 Web 化，普通 widget 非 st.form） |
| `src/web/pages/chat.py` | **新增**：问答页（FR-030/011/032 双通道流式 + 引用跳转 + 侧栏会话列表） |
| `src/web/pages/docs.py` | **新增**：文档管理页（FR-031 上传/删除/列表 + employee 授权，仅 admin） |
| `src/web/pages/sessions.py` | **新增**：会话列表页（FR-033/014 列表/历史/续聊） |
| `docs/设计-design/前端UI方案-demo-trae.html` | **新增**：Trae 风格高保真可交互 Demo（UI 方案归档） |
| `tests/test_web.py` | **新增**：9 项测试（citeify/refcard_html/stream_answer + 登录/注册/守卫 AppTest，全离线） |
| 文档联动 9 处 | LLD §1.10（web 模块签名）+ 测试用例 §1.8 TC-035~038 + §10 执行记录 + 功能规格 FR-030~033 + 接口说明书 §5.4 + README + TodoList + AGENTS + 功能清单 xlsx（40 项已实现）+ 本文 |
| 经验仓库 | Streamlit AppTest 三坑（st.form 不可交互 / switch_page 未注册异常 / 相对路径解析）——此前已沉淀，本轮 Web 前端落地正是该坑的印证 |

## 8. 关键坑位速查（全部已沉淀经验仓库）

| 坑 | 一句话解法 |
|---|---|
| **logging 模块级初始化不落文件**（v0.4.7 修复） | get_logger 把「首配」与「补挂」分离（baseFilename 幂等）；_init_logs 名单必须 = grep 实际 logger 名，不能想当然写模块名 |
| **langchain-chroma 过滤参数名**（v0.4.6） | similarity_search_with_score 用 `filter` 传 Chroma where 语法 `{source:{$in:[...]}}`（传 where 与底层冲突 multiple values） |
| **INSERT OR IGNORE 幂等失效**（v0.4.6） | OR IGNORE 依赖唯一约束——doc_visibility 先建 (source, role) UNIQUE INDEX，否则重复映射堆积 rowcount 恒 1 |
| LangGraph 节点 config 不注入 | 第二参数必须字面命名 `config` + 注解 `RunnableConfig`；闭包遮蔽用预取变量 |
| MCP 工具 async-only | invoke 判别 coroutine → `asyncio.run(ainvoke)` + content blocks 提取 text；0.3.2 无 async with |
| PS5.1 配置文件 BOM | 读配置统一 `utf-8-sig`；Set-Content -Encoding UTF8 必带 BOM |
| OpenAI 兼容接口取值 | 响应结构固定「答案块+计费块+元数据块」，键名必须逐字一致，打印原始 JSON 最可靠 |
| 域外底噪致拒答失效 | 节标题块头 + 混合检索 + Cross-Encoder 重排（已根治） |
| **Streamlit url_path 不支持嵌套**（v0.5.2） | `admin/docs` 抛 `StreamlitAPIException` 且整页白屏（GitHub #8971）→ 用单段前缀 `admin_docs` |
| **st.page_link 无 key 参数 / 渲染为 `<a>`**（v0.5.2） | key 只在退化分支用；图标在 `[data-testid="stIconMaterial"]`；文字标签用 CSS 隐藏只留图标（否则撑破 52px 窄列） |
| **CSS 位置选择器误伤嵌套 columns**（v0.5.2） | `:first-child` / `:nth-child` 会命中页面内嵌套的 columns（实测主列被压成 44px）→ 改用标记类 `.rail-brand` / `.sb-brand` |
| **浅色主题原生组件残留深色**（v0.5.2） | 同步 `st.context.theme`（base + primary + 背景色）；聊天输入两层容器都要覆写；icon 用 `color: inherit` |
| **st.context.theme 在裸模式不可用** | `inject_theme` 里 try/except 兜底——AppTest 无 ScriptRunContext 时跳过，不影响其余注入 |
| **Streamlit button 嵌在 tooltip 容器内**（v0.6.0） | DOM 实测 `.stElementContainer > .stButton > div > span.stTooltipHoverTarget > button`——`.stButton > button` **选不中**；改用后代选择器 `.stButton button` |
| **Streamlit button 自带深色底**（v0.6.0） | 浅色主题下只覆写默认态会渲染成**黑方块**——必须显式覆写**默认 / hover / disabled** 三态（primary 再单独覆写） |
| **图标与文字硬编码浅色在浅色主题下隐形**（v0.6.0） | Streamlit 给 `page_link` 图标 span 写内联 `color`、给文字 `stMarkdownContainer > p` 写 `rgba(237,239,241,.4)`（深色主题遗留）→ 用 `* { color: inherit !important }` 覆盖**每一层**后代（`inherit` 取父元素计算值，父层硬编码则无效） |
| **HTML 标签包不住 Streamlit 组件**（v0.6.0） | `st.markdown("<div>…")` 里的 widget **不会**被包进 div（标签丢弃、内容错位）——markdown 只画纯装饰，组件样式用 CSS 选择器作用于其所在容器（登录页卡片用 `.block-container > .stVerticalBlock` 命中） |
| **流式生成与 rerun 顺序颠倒**（v0.6.0） | 生成逻辑必须在布局渲染**之前**跑完一轮——否则「生成中」态先渲染、真流式跑到本轮末尾，用户看到永远停不下来的「生成中」 |
| **st.page_link 的 disabled 选中态**（v0.6.0） | 当前页传 `disabled=True` → CSS 用 `a[data-testid="stPageLink-NavLink"][disabled]` 命中 → 绿底 + 绿字 + 加粗 + 左侧 3px 绿竖条（选中态**不靠 JS**，纯 CSS 伪类） |
| **按钮 DOM 嵌套过深**（v0.6.0） | 行内小按钮（置顶/重命名/删除、表格删除）用 `[class*="st-key-xxx_"] button` 定位——Streamlit 把 `st-key-*` 类挂在 `stElementContainer` 上，button 是其**后代**（非直接子元素），故选择器必须用后代组合器 |

## 9. 相关文档地图

- 设计文档链（docs/设计-design/）：9 份说明书 + 功能清单 xlsx，**LLD 是开发直接依据**
- 计划（docs/计划-plan/）：长期计划 / 毕设周期 / TodoList / Git 工作流规范 / 本文
- 仓库规范：AGENTS.md（项目根，AI 会话必读）

---

## 10 本轮（v0.6.0）交接章节：前端企业级改版

### 10.1 改了什么 & 为什么

| 项 | v0.5.2（改前） | v0.6.0（改后） | 为什么 |
|---|---|---|---|
| **视觉方向** | 深色 IDE 风格（`#0D0E10` 深画布 / IDE 块式消息 / 非气泡） | **浅色**（底 `#F5F7FA` + 白卡片 + 8px 圆角 + **气泡左问右答**），深色降为**可切换备选** | 产品规格要求「统一采用浅色主题 + 背景 #f5f7fa + 白色卡片 + 8px 圆角 + 消息气泡左问右答」；原视觉标准是「按高保真 Demo 还原」的原型级实现，需升级为规范的企业级体验。**原 demo 文件保留不改**（作为深色主题取值来源 + 历史归档） |
| **导航结构** | 活动栏（rail 52px）+ 侧边栏（248px）**双导航并存** | **删除活动栏**，问答端与管理端**共用同一套侧边栏**（问答区 / 管理区分组），回到「原生 sidebar + 主区」两栏 | 双导航并存正是规格所指「**导航分组混乱**」的根因；统一后用户不必在两套布局间切换心智，导航位置稳定 |
| **注册安全** | 注册页有 `st.selectbox("角色", ["employee","admin"])` | **移除下拉框**，新注册用户一律 `employee`，角色分配**完全收归管理端** | **任何人可自助注册 admin 直通后台** = RBAC（基于角色的访问控制）**前端失控**，属严重安全设计缺陷 |
| **设计系统** | 样式散落在 `bootstrap._TRAE_CSS` 一大段，各页面各写各的 | 新建 `src/web/design.py`：**令牌 + 组件 CSS + 通用 HTML 片段**收敛到单一模块 | 配色/圆角/间距不统一，登录页与主界面割裂、组件形态各异 |
| **会话管理** | 只能看列表 + 续聊 | **重命名 / 删除（级联删问答记录）/ 置顶（排序置顶优先）** + 时间分组 + 搜索 | 补齐核心交互能力 |
| **问答页** | IDE 块式消息流 + 顶部 crumb 面包屑 | **顶部状态栏（知识库 + 检索模式 + 模型胶囊）→ 气泡左问右答 → 底部居中输入区**；引用来源卡 + 👍/👎 反馈 + 导出 Markdown + 快捷键 | 规格 §二 P0-1 / P0-2 / P1-1 / P1-2 / P2-1 / P2-2。**注**：规格中的「输入区宽 80%」「最高 5 行」「引用 2~3 条」「点击展开原文」「单轮导出」等细节**未全部落地**，逐条落地状态见功能规格说明书 §5.3 与 §10.4 |
| **管理端** | 文档页 IDE 表格 + 只读可见性矩阵 + 终端式日志 | 文档页**信息可视化**（文件类型图标 / 权限文字标签 / 块数悬浮提示 / 上传时间列 / 上传进度阶段状态 / 批量操作 / 筛选器 / 数据概览卡）；权限页 **RBAC 三级结构**（可给用户分配角色）；日志页**沿用终端样式 + 级别筛选** | 规格 §三 P0-1 / P0-2 / P1-1 / P2（其中**日志的时间筛选与成功失败筛选本轮暂缓**，见 §10.4） |
| **测试** | pytest 105/105 | pytest **139/139**（新增 `tests/test_web_v060.py` 22 条 + 既有测试 3 条） | 全离线可测，回归护栏 |

### 10.2 代码结构变化

| 文件 | 变更 |
|---|---|
| `src/web/design.py` | **新增**（v0.6.0）：企业级设计系统——设计令牌（`RADIUS` / `FONT_*` / `GAP_MODULE` / `PAD_CONTENT` / `ROW_H` / `LEVEL_COLORS` / `FILE_TYPES`）+ `COMPONENT_CSS` + `file_type_meta` / `file_icon` / `pill` / `tag` / `alert` / `stat_card` / `file_permission_tag` / `esc` / `inject_design` |
| `src/web/nav.py` | **新增**（v0.6.0）：统一侧边栏——`NAV_ITEMS`（六项，两组）/ `ADMIN_KEYS` / `sidebar` / `_nav_link` / `_session_list`（搜索 + 时间分组 + 置顶/重命名/删除） |
| `src/web/rail.py` | **删除**（v0.6.0）：活动栏整体移除，导航统一到 `nav.py` |
| `src/web/shell.py` | **修改**（v0.6.0）：三栏 → **两栏**（原生 sidebar + 主区），去掉 rail 依赖；`side_kind` 仅决定是否显示最近会话列表 |
| `src/web/theme.py` | **修改**（v0.6.0）：`DEFAULT_THEME` 改 `"light"`；浅色令牌底色改 `#F5F7FA`、面板 `#FFFFFF`、次面板 `#F0F2F5`、主色 `#00A16F` |
| `src/web/bootstrap.py` | **修改**（v0.6.0）：`ensure_app` 注入设计系统；`sidebar` / `admin_sidebar` 改为**委托 `nav.py`**；新增 `session_group_label`（今天/昨天/更早） |
| `src/web/pages/login.py` | **修改**（v0.6.0）：卡片化布局 + 校验 + 错误提示条 + 记住用户名 + **移除角色自选** |
| `src/web/pages/chat.py` | **修改**（v0.6.0）：布局重构（状态栏 / 气泡 / 底部输入区 / 空状态 / 停止生成）+ 引用来源卡 + 👍👎 反馈 + 导出 Markdown + 快捷键 |
| `src/web/pages/sessions.py` | **修改**（v0.6.0）：面板化会话列表 + 时间分组 |
| `src/web/pages/admin/*.py` | **修改**（v0.6.0，另一 teammate 负责）：文档管理可视化（页面侧私有函数 `_file_mtime` / `_fmt_ts` / `_doc_rows` / `_upload_state` / `_run_upload`，**复用 `design.py` 已有片段，不改 design 签名**）+ RBAC 三级页（角色变更走页面侧 `db.get_conn` 直连 UPDATE，**db.py 零改动**）+ 日志页沿用终端样式与级别筛选 |
| `src/db.py` | **修改**（v0.6.0）：新增 `rename_session` / `delete_session` / `set_session_pinned` / `is_pinned` / `strip_pin`；`list_sessions` 排序改置顶优先 |
| `tests/test_web_v060.py` | **新增**（v0.6.0）：22 条（设计系统 7 + 统一导航 3 + 注册安全 3 + 登录交互 4 + 会话管理 5） |
| `tests/test_web.py` / `tests/test_web_admin.py` | **修改**：随 v0.6.0 口径同步（注册确认密码 + 角色固定 employee；默认主题断言改浅色） |
| 文档联动 | LLD §1.10.2（Lead 改）/ 测试用例 §1.10 + §12 / 功能规格 §5 + FR 行改写 / 接口说明书 §6 / README / AGENTS / TodoList / 本文 / demo 归档注释 |

### 10.3 踩过的坑清单（v0.6.0，全部已沉淀经验仓库）

#### 10.3.1 Streamlit CSS 作用域三条纪律（最重要）

1. **button 必须用后代选择器 + 显式覆写三态**
   Streamlit 1.66 的 button **不是** `.stButton > button`——实际嵌在 `span.stTooltipHoverTarget` 里：
   `.stElementContainer > .stButton > div > span.stTooltipHoverTarget > button`。
   故写 **`.stButton button`**。且 Streamlit 自带深色底 `rgb(28,30,34)` + 浅色文字，**浅色主题下必须显式覆写默认 / hover / disabled 三态**——只覆写默认态会渲染成黑方块。
2. **图标与文字硬编码色必须 `* { color: inherit !important }`**
   Streamlit 给 `page_link` 图标 span 写了浅色内联 `color`、给文字的 `stMarkdownContainer > p` 写了 `rgba(237,239,241,.4)`（深色主题遗留）——浅色主题下撞色甚至隐形。
   ⚠️ `color: inherit` 取**父元素计算值**——父层若仍是硬编码浅色则无效，故必须让**每一层后代**都 inherit，最终落到锚点自身的 `var(--text2)` / `var(--green)`。
3. **不得用 HTML 标签包裹 Streamlit 组件**
   `st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div（标签被丢弃、内容错位跑出容器）。
   正确做法：markdown **只画纯装饰**，组件样式用 CSS 选择器作用于其所在容器（登录页卡片用 `.block-container > .stVerticalBlock` 命中——DOM 实测这是内容的唯一容器）。

> 补充：CSS 作用域定位**不得用 `:first-child` / `:nth-child`**（会误伤页面内嵌套 `st.columns`，实测主列被压成 44px）——用**标记类**；行内小按钮用 `[class*="st-key-xxx_"] button`（`st-key-*` 挂在 `stElementContainer` 上，button 是后代）。

#### 10.3.2 HTML 包裹组件（已在 10.3.1 第 3 条展开）

登录页最初想让整张卡片包在一个 `<div class="login-card">` 里——**实测标签被丢弃**，输入框跑出卡片。
最终改为：**CSS 作用于 `.block-container > .stVerticalBlock`**（DOM 实测唯一内容容器）实现卡片外观，markdown 只保留品牌区与合规小字等纯装饰。

#### 10.3.3 流式与 rerun 的先后顺序

生成逻辑必须**在布局渲染之前**跑完这一轮。错误顺序的后果：「generating=True」态先渲染出「生成中」，而真正的流式跑到本轮**末尾**才跑——用户看到的是**永远停不下来的「生成中」**。
正确顺序：① 若上一轮标记了生成 → **先**跑流式拿答案 → ② 渲染布局（此时已有最终答案）→ ③ 若本轮有新输入 → 标记生成并 `st.rerun()`。

#### 10.3.4 `st.page_link` 的 disabled 选中态用法

- `st.page_link` **不接受 `key` 参数**（Streamlit 1.66 签名为 page / label / icon / icon_position / help / disabled / use_container_width / width / query_params）→ 仅「页面未注册进 navigation 表」的**退化分支**用 key（退化为禁用按钮）。
- 渲染为 **`<a>` 而非 `<button>`**：结构 `<a data-testid="stPageLink-NavLink">`，Material 图标在 `<span data-testid="stIconMaterial">` 内。
- **选中态靠 `disabled=True`**：当前页传 `disabled=True` → CSS 用 `a[data-testid="stPageLink-NavLink"][disabled]` 命中 → 绿底 + 绿字 + 加粗 + 左侧 3px 绿竖条（**纯 CSS**，无 JS）。
- 副作用：`disabled` 也让该链接不可点击（正是当前页所需）。

#### 10.3.5 按钮 DOM 嵌套过深

行内小按钮（会话的置顶/重命名/删除、表格的删除）不能用 `.stButton > button` 定位（见 10.3.1 第 1 条）。
解法：按 widget key 生成的 `st-key-*` 类定位——`[class*="st-key-delbtn_"] button` / `[class*="st-key-lfchip_"] button`。
⚠️ `st-key-*` 类挂在 `stElementContainer` 上，button 是其**后代**（非直接子元素），故选择器必须用**后代组合器**。
另：Streamlit 的 `st.button(icon=...)` 渲染为 `<span role="img" aria-label="… icon">`，与 `page_link` 的 `stIconMaterial` **标记不同**，需分别用 `[role="img"]` 与 `[data-testid="stIconMaterial"]` 命中。

#### 10.3.6 其他

- **置顶不改表结构**：会话置顶状态存 `session.title` 的 `📌` 前缀标记（`is_pinned` / `strip_pin` 读写），`list_sessions` 用 SQL 表达式 `CASE WHEN title LIKE '📌%' THEN 1 ELSE 0 END` 排序——纯展示需求不值得改 schema。
- **删除会话级联删审计**：`qa_record` 随会话走（会话是聚合根）；LangGraph 检查点不在本库职责内，同 id 重建会复用旧检查点 → 删除后建议不复用同 id。
- **原生 sidebar 回归**：v0.5.2 为还原 demo 的「rail 在最左」把导航自绘到主区（隐藏原生 sidebar）；v0.6.0 删活动栏后**回到原生 sidebar**——原生 sidebar 永远在最左，正好匹配「侧栏 + 主区」两栏，且天然支持折叠（小屏收起导航扩大内容区）。

### 10.4 暂缓项（明确记录，不要误认为已实现）

| 项 | 状态 | 原因 | 下一步建议 |
|---|---|---|---|
| 上传文件的**精确百分比进度** | **暂缓** | Streamlit 的 `st.file_uploader` **无逐文件进度回调**——只能做**阶段状态**（上传中 / 向量化中 / 完成 / 失败），**不伪造百分比** | 已实现**阶段状态机**（上传中 → 向量化中 → 完成 / 失败）+ 每文件独立行 + 失败原因 + **重试按钮**，**不显示百分比数字**。要真实百分比需绕开 Streamlit 上传组件（自建端点 + 前端 XHR 进度事件） |
| **检索平均耗时** | **暂缓** | 当前**无埋点数据**来源 | 概览卡该项显示「—」并标注「暂无埋点」；总文档数 / 总向量块数走 `list_sources`，今日问答次数走 `qa_record` 查询。在 `retrieval.hybrid_retrieve` / `agent.graph` 的 kb_node 加耗时打点（写日志或落库）后接入概览卡——**这是 v0.6.0 唯一的功能缺口** |
| 日志页的**时间区间筛选** | **暂缓** | 日志行时间戳是纯文本，未实现区间解析 | 本轮只做**级别**筛选（ALL / INFO / WARN 胶囊 chip，页面侧过滤 `bootstrap.log_lines` 的结果） |
| 日志页的**成功 / 失败筛选** | **暂缓** | 日志格式「时间 \| 级别 \| 模块 \| 消息」**无「成功 / 失败」字段** | 同上；级别着色（INFO 绿 / WARN 橙 / ERROR 红）已提供等价的可读性区分 |
| 真正的**全局键盘监听** | **部分实现** | Streamlit **无全局键盘 API** | `Ctrl+N` 走「页面级 JS 监听器 → `query_params` 通知服务端」（Streamlit 唯一的前端→服务端通道）；`Ctrl+F` 直接聚焦侧栏搜索框 |
| 「忘记密码」**真实找回流程** | **暂缓（仅占位）** | 需邮件/短信外部服务，与「全离线可测」约束冲突 | 如需实现需引入邮件服务 + 新配置项 + 降级策略 |
| 上传**拖拽**交互 | **暂缓** | `st.file_uploader` 本身支持拖放，但无法自定义「拖入即显示待传列表」的交互 | 样式已在 `design.py` 的 `.upload-zone` / `[data-testid="stFileUploaderDropzone"]` 美化；自建组件才能做待传列表 |
| 登录页**品牌 Logo 放大 20%** | **暂缓** | `.pixel-pal` 是 5×7 像素点阵（5px/格），未做整体放大 | 给 `.pixel-pal` 加 `transform: scale(1.2)` 即可 |
| 登录页 Tab **底部绿色下划线** | **暂缓** | `design.py` **显式隐藏**了 Streamlit 自带的 `tab-highlight` / `tab-border` | 当前选中态靠**绿字 + 加粗**；要底部绿线需自绘伪元素（`::after`） |
| 登录表单**输入框标红** | **部分实现** | `design.py` 备好了 `.input-error` 规则，但登录页**未给容器加该 class** | 红色小字提示（`.field-error`）已生效；补一个 `class="input-error"` 即可启用标红 |
| 登录/注册**提交加载态** | **暂缓** | 按钮未实现提交中态 | `design.py` 已有 `.spinner` / `.spinner.dark`，但登录页未使用、无「登录中...」文案 |
| 「忘记密码」占位入口 | **暂缓** | 本期不做真实找回流程 | 当前登录页**无此入口**；如需实现需引入邮件服务 + 新配置项 + 降级策略 |
| 引用来源**「2~3 条」上限** | **部分实现** | 当前渲染**全部**引用，未截断 | 在 `chat.py` 的 `_msg_html` 引用卡片循环上加 `[:3]` |
| 引用卡片**点击展开原文** | **暂缓** | 当前只展示**片段摘要**（截断至 120 字），无就地展开全文的交互 | 可用纯 HTML `<details>` 实现（消息气泡是自绘 HTML，嵌不进原生 widget） |
| 输入区**80% 宽度 / 最高 5 行** | **部分实现** | `st.chat_input` 实际是**固定 760px 居中**，**未设行数上限** | Streamlit 原生输入框不支持百分比宽度与行数上限；要精确控制需自绘 textarea + 按钮（但会失去 Enter/Shift+Enter 原生语义） |

### 10.5 下一步建议（按优先级）

1. **论文**（等学校模板，用户会提供）：素材已备齐——测试用例说明书 §12 执行记录（v0.6.0）、§10.3 调优留痕、§5.3 幻觉实验。**这是最高优先级**。
2. **检索耗时埋点**（补 FR-031 概览卡的「检索平均耗时」空缺）：在 kb_node 加耗时打点 → 落库或写日志 → 概览卡读真实值。这是 v0.6.0 唯一的**功能缺口**。
3. **上传精确进度**：评估「自建上传端点 + XHR 进度事件」的可行性；若成本过高，**在 UI 上明示「阶段状态」**（当前已如此，不伪造百分比）。
4. **Toast 提示统一**：`design.alert` 已有四种语义样式，但页面里仍混用 `st.error` / `st.success` / `st.info`（原生组件样式与设计系统不完全一致）——下一步把管理端与登录页的提示统一走 `design.alert`。
5. **拖拽上传**：`st.file_uploader` 的 dropzone 已做样式美化；如需「拖入即预览 + 待传列表」，需自建组件（可考虑用 `st.components.v1` 包一层）。
6. **消息内联引用展开**：当前引用来源卡在回答气泡**下方**独立区（文件名 + 片段摘要，截断至 120 字），规格提到「点击展开原文」——下一步做成点击卡片就地展开完整片段（自绘 HTML `<details>`，因气泡是纯 HTML 嵌不进原生 widget）。
7. **登录页细节补齐**：Logo 放大 20% / Tab 底部绿下划线 / 输入框标红（补 `.input-error` class）/ 提交加载态（`.spinner` + 「登录中...」）/ 「忘记密码」占位入口——五项均为**小改动**，可一并做掉（详见 §10.4）。
8. **可选补齐 FR-013 追问澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。

> a10（v0.5.2 双端拆分）收口完成：管理端四节 + 活动栏 + 深浅双主题落地，pytest 105/105 + Playwright 逐页验证。
> **a11（v0.6.0 企业级改版）收口完成**：统一设计系统 + 统一侧边栏（删活动栏）+ 浅色默认主题 + 注册安全修复 + 会话管理 + 管理端 RBAC 三级页落地，pytest **139/139** 全绿（`tests/test_web_v060.py` 新增 22 条），文档全联动完成。

---

## 11 本轮（v0.7.0）交接章节：前端第二轮精修

> **定位**：v0.6.0 建立了「有设计系统」这件事（`design.py` 令牌 + `nav.py` 统一导航 + 浅色默认主题），但**令牌没有真正统一**（颜色在 `theme.THEMES`、圆角在 `design.RADIUS*`、字号在 `design.FONT_*`、间距在 `design.GAP_*`，**各写各的**），且**没有全局顶部栏**。v0.7.0 是**前端第二轮精修**，规格核心「**统一设计语言 + 重建布局框架 + 逐页精修**」。
>
> **一句话**：把**令牌真正统一**（色彩 / 圆角 / 阴影 / 字体字号 / 动效全部收敛到一处）→ **重建全局布局框架**（48px 顶部栏 + 240px 侧边栏 + 流体内容区）→ **逐页按新规格重做**。

### 11.1 改了什么 & 为什么

| 项 | v0.6.0（改前） | v0.7.0（改后） | 为什么 |
|---|---|---|---|
| **设计令牌** | 颜色在 `theme.THEMES`、圆角 `design.RADIUS/RADIUS_LG/RADIUS_PILL`（8/12/20px）、字号 `design.FONT_*`（正文 13px）、间距 `design.GAP_*`——**各写各的** | **结构令牌**（圆角 8/6/4px / 三级阴影 / 字体栈 / 顶栏 48px / 侧栏 240px）统一登记在 `theme._STRUCT`，`palette_css()` **同时渲染颜色令牌 + 结构令牌**；`design.py` 只留**排版与尺寸常量**（`FONT_H1/H2/BODY/AUX` + `LINE_*` + `DUR`/`EASE`） | 「有设计系统」不等于「令牌统一」——各页各写各的值，登录页与主界面仍会割裂。**收敛到一处后，页面只引用 `var(--xxx)`** |
| **主色** | 浅色 `#00A16F` / 深色 `#00D68F`（**两套不同**） | **翡翠绿 `#10B981`，深浅两主题共用** | v0.7.0 P3「统一全站主色色值」——**登录页与内页绿色不得有色差**。切换主题的视觉差异改由底色 / 面板色 / 文字色承担。⚠️ 这是对 v0.6.0「两套主色必须不同」口径的**有意反转**（`tests/test_web_admin.py` 的断言同步反转） |
| **色彩体系** | 底 `#F5F7FA`、次面板 `#F0F2F5`、正文 `#1B1E21`… | **新灰阶五色**（页面底 `#F8FAFC` / 次级面 `#F1F5F9` / 描边 `#CBD5E1` / 次级文字 `#64748B` / 正文 `#1E293B`）——**弃纯黑纯白** | 纯黑纯白在长时间使用下疲劳感强；新灰阶降低对比疲劳，同时保持可读性 |
| **圆角** | 统一 8px + 卡片 12px + 胶囊 20px | **三级**：卡片/弹窗 **8px** / 基础组件（按钮·输入框）**6px** / 标签 **4px** | 「拒绝圆润卡通感」——大圆角显得消费级；分级后层级更清楚 |
| **阴影** | 单一厚重模糊阴影 | **三级分层**：`--shadow-1`（默认 0 1px 3px / .08）/ `--shadow-2`（悬浮 0 4px 12px / .10）/ `--shadow-3`（模态 0 20px 48px / .18） | **用阴影区分层级**，替代旧的重厚模糊 |
| **字体栈** | 无统一字体栈 | `Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif`（**自绘与原生组件两处同步**） | 中英混排下字重与字形不统一会明显掉档；`streamlit_theme` 的 `font` 字段同步才能让原生组件（聊天输入框、滚动条）跟得上 |
| **字号** | 三级（16/14/13/12/11） | **四级**（一级标题 16/500、二级 14/500、正文 14/400、辅助 12/400）+ **配套行高**（24/22/20/18） | 补齐「正文」档与行高——**字号与行高成对使用**，避免只写 `font-size` 导致行距失控 |
| **全局顶部栏** | **无**（用户信息在侧边栏底部） | **48px 固定顶栏**贯穿全站：Logo + 产品名 → 全局搜索 → 空间切换 / 主题切换 / 用户头像；**用户信息由侧边栏底部迁至顶部栏** | 用户信息是「全局身份」，放侧边栏底部易被忽略；顶部栏是 B 端产品的标准位置，也让**空间切换**有了常驻入口 |
| **侧边栏** | ~280px，选中态**全宽实心绿底** | **240px**（B 端标准），选中态改「**左侧 2px 绿条 + 浅绿背景**」，支持**一键收起** | 全宽实心绿底过于抢眼——v0.6.0 已改过一次，本轮继续收敛到**克制专业**；收窄到 240px 让内容区更宽 |
| **内容区** | 无宽度限制（大屏下空旷） | **流体 + 最大宽度限制**：问答 **900px**（阅读视线）/ 管理 **1200px**，左右边距 24px | 问答是**阅读场景**，超宽行会破坏阅读视线；管理是**表格场景**，需要更多横向空间 |
| **登录页** | 单栏居中卡片（420px / 12px 圆角） | **左右分栏**：左 40% 品牌价值区（渐变底 + 知识图谱 SVG + slogan + 三条能力点），右 60% 垂直居中 **360px / 32px 内边距**卡片 | 旧版「大白屏空洞感」+「像外包系统」——品牌区把**产品价值**讲清楚（企业知识库 + 可溯源 + 细粒度权限） |
| **注册反馈** | 提交后才报错 | **实时密码强度提示**（弱/中/强三档进度条）+ **确认密码实时校验** | 提交前就能看到问题，减少一次失败往返 |
| **问答页状态栏** | 调试感标签（`kb_collection` / `检索 vector` 全描边） | **面包屑**（知识库名 / 问答）+ 右侧**浅底深字标签**，**去掉描边绿** | 旧的像调试面板；新的像产品界面 |
| **问答页引用** | 引用卡平铺展开 | **可折叠 `<details>` 灰卡** + 「**查看原文 ›**」入口 | 长回答的引用区很占版面；折叠后焦点回到答案本身 |
| **消息操作** | 无 | 每条消息 **hover 显示操作条**（复制 / 👍 / 👎 / 重新生成） | 补齐现代聊天产品的基本动作入口 |
| **操作反馈** | 混用 `st.error` / `st.success` / `design.alert` | **新增 `src/web/feedback.py`**：右上角 **Toast** 浮层 + **危险操作二次确认**（`st.dialog`） | 原生组件样式与设计系统不一致；Toast **不打断操作流**，二次确认防误删 |
| **空状态** | 白屏 / 一句提示 | **插画 + 引导文案 + 操作按钮**（`design.empty_art`） | 杜绝空白页 |
| **测试** | pytest 139/139 | pytest **158/158**（新增 `tests/test_web_v070.py` 18 条 + `tests/test_web_v060.py` 1 条结构令牌用例） | 全离线可测，回归护栏 |

### 11.2 代码结构变化

| 文件 | 变更 |
|---|---|
| `src/web/feedback.py` | **新增**（v0.7.0）：操作反馈与确认模块——`notify(message, kind)`（登记 Toast，写 session 队列）/ `render_toasts()`（渲染右上角浮层**并清空队列**）/ `request_confirm(title, detail, label, danger)`（写 `_confirm_req` 标记 + rerun）/ `confirm_dialog(...)`（`@st.dialog("请确认操作", width="small")`）/ `consume_confirm()`（**消费即清零**）/ `maybe_dialog()`。**118 行，纯前端无业务依赖** |
| `src/web/design.py` | **重写**（v0.7.0）：`COMPONENT_CSS` 大幅扩写（新增布局框架 / 顶栏 / 侧边栏 / 消息 / 引用 / 输入区 / 上传区 / 登录页等分区）；排版常量重命名为 `FONT_H1`/`FONT_H2`/`FONT_BODY`/`FONT_AUX` + 新增 `LINE_*`；新增 `TOPBAR_H`/`SIDEBAR_W`/`CONTENT_W`/`CONTENT_W_CHAT`/`DUR`/`EASE`；**删除** `RADIUS`/`RADIUS_LG`/`RADIUS_PILL`；`LEVEL_COLORS` 键名改 `success`→`info`/`warning`→`warn`/`danger`→`error` + **新增 `blue`**；**新增 API** `toast(message, kind)` / `empty_art(kind)`；`stat_card` **末尾追加第 5 参 `icon`**（向后兼容） |
| `src/web/theme.py` | **扩展**（v0.7.0）：新增 `_STRUCT` 结构令牌表（9 项）+ `_VAR_MAP` 扩展 9 个结构变量；`palette_css()` 改为**同时渲染颜色令牌与结构令牌**；浅色令牌改新灰阶 + 翡翠绿；**深色令牌改 `#0F172A` 底 / `#1E293B` 面板**；深浅**主色统一为 `#10B981`**；`streamlit_theme()` 的 `font` 字段与 `--font` 同步 |
| `src/web/nav.py` | **扩展**（v0.7.0）：新增 **`topbar(user, cfg, space)`**（48px 顶部栏）+ **`CONTENT_W` / `CONTENT_W_CHAT`** 常量；`sidebar` 选中态改「2px 绿条 + 浅绿背景」+ 新增**折叠开关**（`side_collapse`） |
| `src/web/shell.py` | **扩展**（v0.7.0）：`open_layout` **签名不变**，职责 +4 项——渲染顶部栏 / Toast / 危险操作确认框 / 按页覆写 `--content-w`；另用 `<script>` 写侧边栏 `data-collapsed` 属性 |
| `src/web/pages/login.py` | **重做**（v0.7.0）：左右分栏（`_BRAND_GRAPH` SVG 插画 + 渐变品牌区 + 360px 卡片 + `st.container(key="login_card")`）；`_pw_strength()` / `_strength_html()` 密码强度条；确认密码实时校验；提交加载态（`login_submitting`）；「记住我」/「忘记密码」左右分布；**【安全】角色下拉框仍不存在** |
| `src/web/pages/chat.py` | **精修**（v0.7.0）：`_status_bar()` 改面包屑 + 浅底标签；`_msg_html()` 加 `<details class="cite-block">` 可折叠引用 + `.msg-actions` hover 操作条；`_render()` 空状态加 `design.empty_art("search")` + 引导文案 + 白色小卡片式快捷提问；`_toolbar()` 接 `feedback.notify` Toast |
| `src/web/pages/sessions.py` | **精修**（v0.7.0）：空状态加 `design.empty_art("chat")` + 引导文案 + 「去问答页」按钮 |
| `src/web/pages/admin/docs.py` | **精修**（v0.7.0）：标准拖拽上传框（`⬆` 图标 + 灰色格式说明）；4 张统计卡**启用左侧图标**（📄 / 🧩 / 💬 / ⚡）；文档列表改**同权重 `st.columns` 标准表格**，操作列**三个图标钮**（**下载**读源文件 / **删除**走二次确认 / **权限设置**就地翻转 employee 可见性），**hover 才显示**；**接入 `feedback`**（删除单份 / 批量删除走 `request_confirm` + `consume_confirm`，授权 / 移出 / 删除结果走 `notify` Toast） |
| `src/web/pages/admin/users.py` / `spaces.py` / `logs.py` | **本轮未改代码**——沿用 v0.6.0 实现。**新规格尚未落地**：权限树（`st.expander` 折叠）/ 全选反选 / 角色下拉框移除 / 空间卡左上角对勾 / 日志关键词搜索与分页 / 这三页的 Toast 与二次确认 |
| `tests/test_web_v070.py` | **新增**（v0.7.0）：**18 条**（设计令牌 v2 6 + `design` 新增 API 4 + `feedback` 模块 2 + 布局框架 3 + 登录页 v0.7.0 3，含 **【安全】注册页仍无角色下拉框**的回归防护） |
| `tests/test_web_v060.py` / `tests/test_web_admin.py` | **修改**：随 v0.7.0 口径同步（断言值更新 + 深浅主色由「必须不同」**反转为「必须相同」**） |
| 文档联动 | LLD §1.10.3（**仅新增一节**，未动 §1.10 / §1.10.2）/ 测试用例 §1.11 + §13 / 功能规格 §6 + §5 旧口径修订 / 接口说明书 §7 / README / AGENTS / TodoList / 本文 |

### 11.3 踩过的坑清单（v0.7.0）

#### 11.3.1 Streamlit 组件不可被 HTML 包裹 → 用 container key 拿钩子（**新坑**）

`st.markdown("<div>…</div>")` 里的 widget **不会**被包进 div——**标签被丢弃、widget 掉出容器**。这是 v0.6.0 就踩过的坑，v0.7.0 重建顶栏与登录页左右分栏时**再遇一次**。

**v0.7.0 的新解法**：需要「一整块」定位时，用 **container key** 拿稳定的钩子——

```python
with st.container(key="topbar"):      # → CSS 钩子 .st-key-topbar
    ...
with st.container(key="login_card"):  # → CSS 钩子 .st-key-login_card
    ...
```

再用 CSS 把整块定位为 `position: fixed` 顶栏 / 推到右侧。**原则不变**：markdown **只画纯装饰**，组件样式用 CSS 选择器作用于其所在容器。

#### 11.3.2 `stHeader` 遮挡自绘顶栏 → 按钮点不动（**新坑**）

Streamlit 自带的 `[data-testid="stHeader"]` 是 **fixed 顶层元素**，会**盖住**自绘顶部栏——点击主题钮时 `elementFromPoint` 命中 header，**按钮收不到事件**（表现为「按钮点不动」，且不报错，极难定位）。

**解法**（写在 `design.py` 的 `COMPONENT_CSS`）：

```css
[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }
[data-testid="stHeader"] * { pointer-events: none !important; }
.st-key-topbar { z-index: 9999 !important; }
```

#### 11.3.3 表格列对齐必须用同权重 `st.columns`（**新坑**）

表头与数据行**必须用同一套列权重**（如 `W = [0.5, 3.4, 0.9, 1.4, 1.5, 0.8]`）——Streamlit 两侧按**同一个 flex 公式**算列宽（`1 1 calc(占比% - 16px)`），故**天然严格对齐**。

**不得**用 HTML `<table>` 与 `st.columns` 混排——那样数据列与表头**必然错位**（v0.5.2 的已知缺陷）。v0.6.0 的文档管理页已改回 `st.columns` 同权重方案，v0.7.0 沿用。

#### 11.3.4 其他

- **Toast 没有全局组件 → session 暂存 + 页面顶部渲染**：Streamlit 无全局 Toast 组件。做法是业务侧 `notify()` 写 session 队列 → 页面侧 `render_toasts()` 画浮层**并清空队列**（渲染即清空，否则同一条提示会反复弹出）。
- **二次确认的三步协议**：`request_confirm`（写标记 + rerun）→ `maybe_dialog`（弹 `st.dialog`）→ `consume_confirm()`（消费即清零，返回 `True` 才执行真正的操作）。`consume_confirm()` **必须清零**，否则同一条确认会被消费两次。
- **`--content-w` 用变量覆写而不是给容器加类名**：Streamlit 一次只渲染一个页面，按页注入 `:root{--content-w:...}` 即可；**加类名无法命中** `.stMainBlockContainer`（它不是我们的后代）。
- **主色深浅同值后的切换观感**：P3 让深浅主色相同后，切换主题的**视觉差异只体现在底色 / 面板色 / 文字色**——切换按钮本身靠图标（☀/🌙）表达当前态，不要指望主色变化。

### 11.4 暂缓项（明确记录，不要误认为已实现）

| 项 | 状态 | 原因 | 下一步建议 |
|---|---|---|---|
| 顶部栏「**全局搜索**」 | **暂缓** | 未接真实搜索——需跨会话 / 文档 / 用户的统一检索后端 | `div.tb-search` 纯装饰。可先做「仅搜会话标题」（侧栏已有搜索逻辑可复用） |
| 顶部栏「**通知**」入口 | **暂缓** | 无通知中心数据源 | 顶栏未渲染该入口（结构位预留）。可先接「未读消息数」这类已有数据 |
| 消息「**复制**」按钮 | **暂缓** | 消息区是自绘 HTML，HTML 按钮**无法触发 Streamlit rerun** | 按钮已渲染（`data-copy`）但**无逻辑**。可考虑用 `st.components.v1` 或剪贴板 JS |
| 消息「**重新生成**」按钮 | **暂缓** | 需**保留上一轮问题与检索上下文**并重走编排图 | `messages` 结构未保留这些字段。需扩结构 + 补「重跑上一问」的编排入口 |
| 输入框「**附件 / 图片上传**」 | **暂缓** | `st.chat_input` **不支持附件**（无上传参数） | `::before` 伪元素画了 📎 但 `pointer-events: none`，**无任何上传逻辑**。需自建输入组件 |
| 权限「**树形结构**」 | **部分实现** | Streamlit **无真正的树控件**（`st.tree` 不存在） | 用 `st.expander` 折叠实现；**「全选 / 反选」也未实现** |
| **完整 ARIA 标注 / 屏幕阅读器适配** | **暂缓** | 原生组件的 ARIA 由框架负责，自绘部分需逐个补 | 键盘 Tab 焦点态**已做**（`:focus-visible` 2px 主色描边） |
| 管理端四页的 **Toast / 二次确认** | **部分实现** | v0.7.0 优先做基础层与问答页；管理端只升级了**文档管理页** | `feedback.py` 与 `shell.open_layout` 挂载已就绪，**文档管理页已接入**（删除 / 批量删除 / 授权 / 移出）；**用户与权限页（改角色）/ 知识库空间页 / 运行日志页尚未调用**——**改角色仍无二次确认**（**安全缺口，优先补**） |
| 文档列表操作列「**下载 / 权限设置**」 | ✅ **已实现** | — | `pages/admin/docs.py` 已实现三个图标钮（下载读源文件 / 删除走二次确认 / 权限设置就地翻转 employee 可见性），**hover 才显示** |
| 统计卡图标 / 上传区图标 | ✅ **已实现** | — | `stat_card(..., icon=)` 已启用（📄 / 🧩 / 💬 / ⚡）；上传区已渲染 `⬆`（`.uz-icon`） |
| 空间卡「**左上角对勾**」 | **部分实现** | `pages/admin/spaces.py` 本轮未升级 | `.sp-check` 样式**已备好**，但**页面未输出该节点**（选中态绿边框已实现） |
| 角色「**彩色标签替代表格内下拉框**」 | **部分实现** | 下拉框承担写路径，标签只承担展示 | 标签已实现（admin 绿 / employee 蓝），**下拉框仍保留**（并存） |
| 日志「**关键词搜索 + 高亮 + 分页**」 | **暂缓** | 需搜索框 + 分页状态 + 高亮逻辑 | `.term mark` 高亮样式已备好，页面无搜索框与分页 |
| 管理端四页的**空状态插画** | **部分实现** | v0.7.0 空状态优先做问答页与会话列表页 | 插画能力已就绪，管理端空态仍是原生 `st.info` |
| ⚠️ **动效令牌漏登记**（**已修复**） | `design.py` 大量引用 `var(--dur)` / `var(--ease)`，但初版 `theme._STRUCT` **只登记 9 项、漏了动效两项**——浏览器中变量**无定义**会导致**整条 `transition` 声明失效**、过渡动画不生效（**不报错，极难定位**） | **现已补登**（`_STRUCT` **11 项** / `_VAR_MAP` **29 项**），并由 `tests/test_web_v070.py::test_motion_tokens_registered` 守护（断言 `_STRUCT["dur"] == design.DUR` / `_STRUCT["ease"] == design.EASE`） |

### 11.5 下一步建议（按优先级）

1. **论文**（等学校模板，用户会提供）：素材已备齐——测试用例说明书 §13（v0.7.0 执行记录）、§12（v0.6.0）、§10.3 调优留痕、§5.3 幻觉实验。**这是最高优先级**。
2. **管理端「改角色」接二次确认**：`web/feedback.py` 与 `shell.open_layout` **已就绪**，**文档管理页已接入**——但**用户与权限页的「改角色」尚未接入**（同样是不可逆的权限变更，**建议优先补**）。
3. **补齐「样式已备好但页面未启用」的小缺口**：空间卡左上角对勾（`.sp-check`）——**改动量极小，视觉提升明显**。
4. **检索耗时埋点**（补 FR-031 概览卡的「检索平均耗时」空缺）：在 kb_node 加耗时打点 → 落库或写日志 → 概览卡读真实值。**这是 v0.6.0 以来的唯一功能缺口**。
5. **顶栏全局搜索**：先做「仅搜会话标题」（侧栏已有搜索逻辑可复用），再考虑跨文档 / 用户的统一检索。
6. **消息操作条接实际逻辑**：复制（剪贴板 JS）/ 重新生成（扩 `messages` 结构保留上一轮问题与检索上下文，重走编排图）。
7. **管理端剩余三页精修**（用户与权限 / 知识库空间 / 运行日志）：权限树 `st.expander` + 全选反选、角色下拉框移除、空间卡对勾、日志关键词搜索与分页、三页的 Toast 与二次确认接入。
8. **可选补齐 FR-013 追问澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。

> a11（v0.6.0 企业级改版）收口完成：统一设计系统 + 统一侧边栏（删活动栏）+ 浅色默认主题 + 注册安全修复 + 会话管理 + 管理端 RBAC 三级页落地，pytest **139/139** 全绿。
> **a12（v0.7.0 前端第二轮精修）收口完成**：设计令牌真正统一（`theme._STRUCT` 11 项 + `design.py` 重写）+ 全局布局框架重建（48px 顶栏 + 240px 侧栏 + 流体内容区）+ 逐页精修（登录左右分栏 / 问答面包屑与可折叠引用 / 文档管理页标准表格 + 三图标操作 + 二次确认）+ 操作反馈（**新增 `feedback.py`**：Toast + 二次确认）+ 空状态插画 + 暗黑模式适配落地，pytest **159/159** 全绿（`tests/test_web_v070.py` 新增 **20 条** + `test_web_v060.py` +1 条），文档全联动完成。

---

## 12 本轮（v0.8.0）交接章节：前端第三轮精修

> **定位**：v0.6.0 建立了「有设计系统」这件事，v0.7.0 把**令牌真正统一**并**重建全局布局框架**（48px 顶栏 + 240px 侧栏 + 流体内容区）。v0.8.0 是**前端第三轮精修**，规格核心（用户诉求原文「**后台管理系统全页面优化方案**」）：**组件风格统一 + 信息层级清晰 + 交互反馈完整 + 卡片化布局 + 文字可读性**。
>
> **一句话**：把**各页面的组件形态统一**（同一个组件全站长得一样）→ **信息层级理清**（顶部分层 / 引导卡 / 表格 / 权限树）→ **文字可读性治理**（辅助文案统一收敛到次级灰）→ **登录页重做**（单卡片 3D 翻转）。

### 12.1 改了什么 & 为什么

| 项 | v0.7.0（改前） | v0.8.0（改后） | 为什么 |
|---|---|---|---|
| **登录页形态** | **左右分栏 + Tab 切换**登录/注册；左 40% 品牌区 + 右 60% 垂直居中 360px 卡片 | **单卡片 3D 翻转**——一张卡、正反两面（正面登录 / 背面注册），**取消 Tab**；**45:55 分栏**（左 45% 品牌区 + 右 55% 垂直+水平双居中）+ **上下 ≥80px 安全边距** | ① Tab 切换让人「先找入口」，而「点一下卡片翻过去」更符合直觉；② **注册表单比登录长**，v0.7.0 的固定高度会让底部「角色说明 / 用户协议」**被视口遮挡**——80px 安全边距 + 620px 统一卡高解决 |
| **翻转实现** | — | 沿 **Y 轴 180°**；外层 `perspective: 1200px`；`backface-visibility: hidden` 防透显；**0.6s** `cubic-bezier(0.4, 0, 0.2, 1)`；卡片内边距上下 40 / 左右 36 + `--shadow-2` | 3D 卡片是「一张纸翻面」的直觉；`perspective` 给出纵深，`backface-visibility` 避免两面文字叠显 |
| **输入框** | 浅色主题下**外壳自带黑底** `rgb(22,24,27)`，密码框「眼睛」周围是黑块 | 外壳显式覆写为 `var(--panel)`；眼睛按钮改**内嵌透明**；聚焦**品牌绿外发光** | Streamlit 原生外壳是深色的，浅色主题下必须显式覆写——否则「黑块」直接破坏页面质感 |
| **复选框** | Streamlit 原生勾选框 | **自定义**：品牌绿填充 + 白勾（`[data-testid="stCheckbox"] label > div`） | 原生勾选框与整体设计语言不一致 |
| **文字层级** | 字号有四级，但**辅助文案灰度深浅不一**，多处用了过浅的第三级灰 `--text3` | 确立**四级文字体系**（`.t-l1` ~ `.t-l4`）+ **可点击文字** `.t-link`；**承载信息的辅助文案统一收敛到 `--text2`** | `--text3` 在浅色主题下是 `#94A3B8`，长文本读不清——「可读性」是硬指标，已加回归测试守护 |
| **问答主界面顶部** | 一行状态栏（面包屑 + 标签） | **分层**：第一行面包屑 + 状态标签，**第二行**新建 / 清空次按钮 | 状态信息与操作按钮混在一行会互相干扰；分层后「看状态」与「做操作」分区 |
| **空态引导** | 白色小卡片式快捷提问 | **放大插画（88px）+ 加粗加大主文案**；4 个引导问题改**浅灰圆角卡 2×2 居中、hover 变浅绿底** | 空白页的「引导」要一眼被看到；2×2 网格比一排按钮更整齐 |
| **输入框高度** | 44px | **48px** | 输入区是高频操作区，48px 更舒适 |
| **侧边会话区** | 搜索框无图标；会话条目**只有 hover 态** | 搜索框**加放大镜图标**；会话条目加**选中态**（左侧 3px 绿边 + 浅绿底） | 「当前在哪个会话」必须一眼可见 |
| **日志级别筛选** | `st.tabs`（选中底部绿条） | **胶囊式分段控件**：ALL 绿 / INFO 蓝 / WARN 橙 / ERROR 红（选中实心底白字）、未选中浅灰底；**一个胶囊壳 + 若干药丸项** | 日志级别是「筛选器」不是「页面导航」，Tab 语义不对；分段控件更紧凑，且颜色直接对应级别语义 |
| **文档表格** | 表头无底色；操作列是**图标钮** | 表头**浅灰底 + 加粗**；行 **hover 浅灰背景**；「类型」列改**不同底色的圆角标签**（MD/TXT/DOCX）；操作列改**绿色文字按钮**（删除**危险红**） | 文字比图标更易识别点击目标；不同底色的类型标签让长列表可扫读 |
| **上传区** | 虚线框 + 图标 + 灰色格式说明 | **加大内边距** + 图标**放大配浅绿底色块** + 主文案**加粗**；格式与入库说明**分两行次级灰**；Upload 升级为**全局主按钮** | 「可拖入文件」需要更强的视觉暗示 |
| **用户与权限页** | 三模块白卡 + 标题栏带**数字序号**；权限分配是**平铺勾选** | 三模块独立白卡、**去掉数字序号**；用户名列加宽；「改角色」统一为**全局次按钮**；**管理员角色卡默认选中**（绿边框 + 浅绿底）；**权限树层级缩进**（父节点 `st.expander` 带箭头 + 文件夹图标 + 计数徽标；子节点左缩进 26px + 导引竖线 + 连接短线） | 数字序号是「表单思维」不是「产品思维」；权限分配平铺看不出**层级**，缩进 + 导引线一眼看清从属关系 |
| **知识库空间页** | 当前空间 = 绿边框 + 左上对勾 | 当前空间 = **绿边框 + 浅绿底色 + 右上角「当前」绿色角标**（与左上对勾并存）；普通卡白卡 + 浅阴影、**hover 上浮 + 边框变绿**；新建空间卡**与实体卡同尺寸**；**留白平衡** | 「位置标」（对勾）与「状态标」（角标）分工；加号卡与实体卡同尺寸才不显廉价 |
| **统计卡** | 4 张白卡 + 左侧图标（绿） | 白卡统一 + **左侧图标四色系浅底色块** + 数字加粗放大；`stat_card(..., tone=)` 提供**显式色系** | 4 张卡全是同一个绿色 → 视觉无差别 |
| **登录态** | `session_state["user"]`（**有状态**） | **JWT 无状态**：新增 `src/web/auth_jwt.py`，登录/注册签发 HS256 令牌（**24h 过期**），`bootstrap.current_user()` **双路径**（JWT 优先 + 无令牌回退） | 登录态与服务端会话解耦，过期/篡改自动登出；同时与 v1.1「前后端分离」的 `Authorization: Bearer` 演进共用同一套签发/校验实现 |
| **历史遗留 `<script>`**（快捷键 / 查看原文 / 侧栏折叠） | 三处都靠**页面级 JS**（`keydown` 监听 / `click` 监听 / 写 `data-collapsed` 属性） | **全部核实并处置**：**「查看原文」→ ✅ 改真实 `<a href="?src=...">`**（原生导航，真能点了）；**侧栏折叠 → ✅ 改服务端输出 `<style>`**（240px → 1px，真生效了）；**快捷键 → ⏸️ 明确暂缓**（Streamlit 无键盘 API，不可能实现，改空实现 + 标注，待 v1.1 SPA 提供） | 这些 JS **从来没执行过**（浏览器实测 `window.__zhiku_cite` / `__zhiku_shortcuts` 均为 `undefined`）——**用户以为能用、实际点了没反应，且不报错**。**能用原生 widget / 原生 `<a>` 就用；不能用的明确标注暂缓，不装成可用功能** |
| **测试** | pytest 160/160 | pytest **187/187** | 新建 `tests/test_web_v080.py`（23 条）+ `tests/test_web.py` +4 条（JWT） |

### 12.2 代码结构变化

| 文件 | 变更 |
|---|---|
| `src/web/auth_jwt.py` | **新增**（v0.8.0）：JWT 令牌认证模块——`create_token(user, secret=None)`（签发 HS256，payload `{sub, username, role, iat, exp}`，**24h 过期**）/ `verify_token(token, secret=None)`（校验签名 + 过期，**失败统一返回 `None` 不抛异常**）/ `_secret(secret=None)`（显式传参 > 环境变量 `JWT_SECRET` > 开发默认值）。**67 行**，依赖 `pyjwt` |
| `src/web/design.py` | **扩展**（v0.8.0，设计系统 v3）：新增 **`.seg` 分段控件**族（`.seg` / `.seg-item` / `.seg-item.on` + `.seg-green/.blue/.orange/.red/.gray` + `[class*="st-key-seg_xxx_on"]` **server 端 class 驱动** + `.st-key-segbar` 胶囊外壳）；**`.act-link` 绿色文字按钮**（+ `.danger` 与 `[class*="_danger"]` 通用危险红态）；**四级文字体系 `.t-l1` ~ `.t-l4`** + **`.t-link`**；**`.ftag` 文件类型标签族**；**`.sc-tone-*` 统计卡色系**；**`.sp-flag` 空间卡「当前」角标**；**`[data-testid="stTextInputRootElement"]` 输入框外壳浅色化**；**`[data-testid="stCheckbox"]` 自定义复选框**；**`[class*="st-key-sessitem_cur"]` 会话条目状态**；**`.tbl-th` 表头样式**；**`.suggest-grid` / `.suggest-item` 引导卡**；**`.st-key-flip_card_*` / `.st-key-flip_*` 3D 翻转卡**（`perspective` / `rotateY` / `backface-visibility` / 绝对定位叠放 / `pointer-events` 处理）；**`@keyframes flip-hint` 呼吸光晕**（翻转后给当前朝向的第一个输入框作视觉引导——**真正的自动聚焦仍不可实现**）。**新 API**：`stat_card(..., tone=)`（**第 6 个参数**）+ **`file_tag(ext)`** |
| `src/web/pages/login.py` | **重做**（v0.8.0）：**45:55 分栏** + **单卡片 3D 翻转**（`st.container(key=f"flip_card_{face}")` + `flip_front` / `flip_back`）；朝向存 `st.session_state["login_face"]`；切换入口为**原生 `st.button`**（`to_register` / `to_login`）；【安全】**角色下拉框仍不存在** |
| `src/web/pages/chat.py` | **精修**（v0.8.0）：顶部分层（面包屑+标签 / 工具条独立成行）；空态放大插画 + 2×2 引导卡；输入框 48px；提示 12px 次级灰。**v0.8.0 追加清理死代码**：`_cite_jump()` 的页面级 JS → 改为**真实 `<a href="?src=...">` 链接**（浏览器原生导航，服务端 `_handle_cite_jump()` 照常读取 → **「查看原文」现在真的能点了**）；`_shortcuts()` 的 JS keydown 监听 → **不可能实现**（Streamlit 无键盘 API + `<script>` 不执行）→ 改为**空实现 + 明确标注暂缓**，待 v1.1 SPA 提供 |
| `src/web/shell.py` | **变更**（v0.8.0）：侧栏收起态由「JS 写 `data-collapsed` 属性」（**死代码**，侧栏从未真正收起）→ 改为**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px，折叠真的生效了** |
| `src/web/pages/admin/docs.py` | **精修**（v0.8.0）：上传区加内边距 + 图标放大 + 两行次级灰说明；「类型」列改 `design.file_tag`；操作列改**绿色文字按钮**（容器 `key=f"docact_{i}"`）+ 删除危险红；表头 `.tbl-th` |
| `src/web/pages/admin/users.py` | **精修**（v0.8.0）：三模块独立白卡（`mod_users` / `mod_roles` / `mod_perm`）+ **去掉数字序号**；管理员角色卡**默认选中**（`.role-card.on`）；「改角色」改**全局次按钮**；权限树**层级缩进**（`.tree-group` + `.tree-leaf`，缩进 26px + 导引竖线 + 连接短线） |
| `src/web/pages/admin/spaces.py` | **精修**（v0.8.0）：当前空间卡**绿边框 + 浅绿底 + 右上角「当前」角标 `.sp-flag`**（与左上 `.sp-check` 并存，用 `:has(.sp-check)` 判定当前列）；普通卡 hover 上浮 + 边框变绿；加号卡与实体卡同尺寸 |
| `src/web/pages/admin/logs.py` | **重做级别筛选**（v0.8.0）：`st.tabs` → **胶囊式分段控件**（`st.container(key="segbar")` + 每段 `key=f"seg_{name}_on|off"` → `.st-key-seg_xxx_on`）；日志列表行高 + 分隔线 + 三列对齐 + **ERROR 行浅红底**；分页当前页绿底白字 |
| `src/web/nav.py` | **扩展**（v0.8.0）：会话搜索框加**放大镜图标**；会话条目 `key=f"sessitem_{'cur' if is_cur else sid}"` → **选中态（3px 绿边 + 浅绿底）/ hover 态（浅灰底）** |
| `src/web/bootstrap.py` | **变更**（v0.8.0）：`current_user()` 改为**双路径**——**JWT 优先**（`verify_token` 还原；无效即清登录态返回 `None`）+ **无令牌时回退**读 `session_state["user"]` |
| `src/web/theme.py` | **不变**（v0.8.0 未改令牌表，只复用既有 `--text2` 等变量） |
| `tests/test_web_v080.py` | **新增**（v0.8.0）：**23 条**——设计系统 v3 6（分段控件 / 文字按钮 / 四级文字 / 文件类型标签 / 输入框外壳 / 自定义复选框）+ 文字可读性 2 + 登录页 3D 翻转 5（含**无真实 `<script>` 标签**回归防护）+ **历史遗留 `<script>` 死代码回归 2**（问答页 / `shell.py`）+ 问答页 4 + 布局与框架 4 |
| `tests/test_web.py` | **修改**：新增 `TestJwtAuth` **4 条**（签发验签 / 过期拒绝 / 篡改拒绝 / 错密钥拒绝）；登录/注册用例断言随登录态口径修订（写 `jwt_token` 而非 `user` dict） |
| 文档联动 | LLD **§1.10.5**（**仅新增一节**；§1.10 / §1.10.2 未动，只更新 §1.10.3.6 落地状态表）/ 测试用例 **§1.12 + §14** / 功能规格 **§7** + 旧口径修订 / 接口说明书 **§9**（注：§8 已被 v1.1 演进占用）/ README / AGENTS / TodoList / 本文 |

### 12.3 踩过的坑清单（v0.8.0）

#### 12.3.1 `st.markdown` / `st.html` 里的 `<script>` 不会被浏览器执行（**本轮最关键的坑**）

Streamlit 用 **`innerHTML`** 插入 markdown 内容，而 **`innerHTML` 插入的 `<script>` 不执行**。

**实测现象**：DOM 里**能看到**脚本文本，但 `window.__x` 是 **`undefined`**；页面**点了没反应**——**且不报错**，极难定位。

**v0.8.0 的实际翻车过程**：3D 翻转最初用 `<script>` 绑定点击事件 → **点了没反应**。

**正解（两条同时满足）**：

```python
# ① 交互入口必须是原生 st.button（能触发 rerun）
if st.button("立即注册", key="to_register"):
    st.session_state["login_face"] = "back"
    st.rerun()

# ② 视觉状态由 server 端 class 驱动
with st.container(key=f"flip_card_{face}"):   # → .st-key-flip_card_front / _back
    ...
```

再由 CSS 命中 `.st-key-flip_card_back` 完成翻转。**分段控件**同理：`st.container(key=f"seg_{name}_{'on' if cur else 'off'}")` → `.st-key-seg_xxx_on`。

**回归防护**：`tests/test_web_v080.py::test_no_script_tags`（排除注入的 `<style>` 块后，断言页面不含成对 `<script>` 标签）、`::test_chat_has_no_dead_scripts`（问答页）、`::test_shell_has_no_dead_scripts`（`shell.py` 源码剔除注释后检查）。

#### 12.3.2 【静默失效】历史遗留的三处 `<script>` 从来没执行过（**新坑，最隐蔽**）

§12.3.1 的结论**不是 v0.8.0 才有的现象**——**v0.6.0 / v0.7.0 期间写的 `<script>` 同样不可信**。

**浏览器实测确认**：`window.__zhiku_cite` 与 `window.__zhiku_shortcuts` **均为 `undefined`** —— 三处 v0.6.0/v0.7.0 期间写的 `<script>` **全是死代码**：

| 位置 | 原实现（**失效**） | v0.8.0 处置 |
|---|---|---|
| `pages/chat.py` `_cite_jump()` | 页面级 JS 监听 `.cite-go` 点击 → 写 `query_params["src"]` | ✅ **已修**——改为**真实 `<a href="?src=...">` 链接**（浏览器原生导航），服务端 `_handle_cite_jump()` 照常读取 → **「查看原文」现在真的能点了** |
| `pages/chat.py` `_shortcuts()` | 页面级 JS `keydown` 监听 Ctrl+N / Ctrl+F | ⏸️ **明确暂缓**——Streamlit **无键盘 API** + `<script>` 不执行 → **不可能实现**；改为**空实现 + 明确标注暂缓**，待 v1.1 前后端分离后由前端 SPA 提供 |
| `shell.py` 侧栏收起 | JS 写 `data-collapsed` 属性 | ✅ **已修**——改为**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px，折叠现在真的生效了**（此前从未生效） |

**为什么这个坑特别隐蔽**：**不报错、不告警、界面完全正常**——用户以为功能可用、实际点了没反应；开发者看代码也看不出问题（JS 写得完全正确，只是 Streamlit 不执行它）。

**教训**：**能用原生 widget / 原生 `<a>` 就用；不能用的就明确标注暂缓，不装成可用功能。** 新写 `<script>` 前先问一句「它真的会被执行吗」。

**回归防护**：`tests/test_web_v080.py::test_no_script_tags`（登录页）+ `::test_chat_has_no_dead_scripts`（问答页）+ `::test_shell_has_no_dead_scripts`（`shell.py` 源码剔除注释后检查）——**三条齐上**。

#### 12.3.3 隐藏面拦截点击（**新坑**）

CSS 把正反两面**绝对定位叠放**时，隐藏的那个虽 `visibility: hidden`，但它的**父容器仍占满整卡**，会**拦截点击**——表现为「另一面的按钮点不动」。

**解法**：隐藏面**同时**设 `pointer-events: none`，并用 `:has()` 选中对应 wrapper 一并禁用：

```css
.st-key-flip_card_front .st-key-flip_back,
.st-key-flip_card_front .st-key-flip_back * {
  visibility: hidden !important; pointer-events: none !important;
}
.st-key-flip_card_back > [data-testid="stLayoutWrapper"]:has(.st-key-flip_front) {
  pointer-events: none !important;
}
```

#### 12.3.4 3D 翻转的 DOM 层级与 wrapper 定位（**新坑**）

**DOM 实测**：正反两面**各自在一个 `stLayoutWrapper` 里**——`flip_card` 的两个子节点**都是** `stLayoutWrapper`，各自包一个 `stVerticalBlock.st-key-flip_front` / `_back`。

**因此**：不能用「一个 `<div>` 里放正反两面」（组件不可被 HTML 包裹，AGENTS.md §3.1 纪律 3）→ 只能**绝对定位叠放**两个 wrapper（`position: absolute; inset: 0`），再各自转正 / 反转。

**另一个细节**：`.st-key-flip_card_*` 是 `stVerticalBlock`，Streamlit 用 **flex** 布局，直接写 `height` 会被 flex 拉伸规则抵消 → 改用 `min-height` + `flex: none`。

#### 12.3.5 输入框外壳自带黑底（**新坑**）

Streamlit 的输入框外壳 `stTextInputRootElement` **自带深色底 `rgb(22,24,27)`**——浅色主题下表现为「**密码框的眼睛按钮周围是黑块**」。

**解法**：对 `[data-testid="stTextInputRootElement"]` 显式覆写为 `var(--panel)`，并把眼睛按钮改为**内嵌透明**样式。

#### 12.3.6 其他

- **`st.container(key=)` 与 `st.button(key=)` 共用同一个 key 命名空间**：同页内 key **不得重复**（重复会抛 `StreamlitAPIException`）。分段控件的「容器 key」与「按钮 key」必须错开命名（容器 `seg_all_on` / 按钮 `log_seg_ALL`）。
- **`current_user()` 的双路径不是「随便写」**：JWT 存在时**必须以 JWT 为唯一权威**（无效即自动登出），**只有在完全没有令牌时**才回退读 `session_state["user"]`——否则一个过期令牌会被旧 `user` dict「绕过」，登录态就永远不过期。
- **统计卡 `tone` 的顺序兜底有语义代价**：`.sc-icon:nth-of-type(n)` 的兜底配色（绿→蓝→橙→灰）**不随语义固定**——「错误数」不会自动变红。需要语义固定时**必须显式传 `tone`**。
- **「自动聚焦首个输入框」用呼吸光晕替代**：Streamlit 的 `st.text_input` **没有 `autofocus` 参数**（1.66 的 protobuf `TextInput` 也没这个字段），且 `<script>` 不执行 → **真正的自动聚焦不可实现**。折中：翻转后给**当前朝向的第一个输入框**加一圈**呼吸光晕**（`design.py` 的 `@keyframes flip-hint`，`animation: flip-hint 1.8s ease-in-out 0.35s 2`）作视觉引导——**聚焦态仍需用户点击获得**。

### 12.4 暂缓项（明确记录，不要误认为已实现）

| 项 | 状态 | 原因 | 下一步建议 |
|---|---|---|---|
| 顶部栏「**全局搜索**」 | **暂缓** | 未接真实搜索——需跨会话 / 文档 / 用户的统一检索后端 | `div.tb-search` 纯装饰。可先做「仅搜会话标题」（侧栏已有搜索逻辑可复用） |
| 顶部栏「**通知**」入口 | **暂缓** | 无通知中心数据源 | 顶栏未渲染该入口（结构位预留）。可先接「未读消息数」这类已有数据 |
| 消息「**复制**」按钮 | **暂缓** | 消息区是自绘 HTML，HTML 按钮**无法触发 Streamlit rerun**（且 `<script>` 不执行） | 按钮已渲染（`data-copy`）但**无逻辑**。需另想跨进程通信方案（如 `st.components.v1` 或剪贴板 JS 通道） |
| 消息「**重新生成**」按钮 | **暂缓** | 需**保留上一轮问题与检索上下文**并重走编排图 | `messages` 结构未保留这些字段。需扩结构 + 补「重跑上一问」的编排入口 |
| 输入框「**附件 / 图片上传**」 | **暂缓** | `st.chat_input` **不支持附件**（无上传参数） | `::before` 伪元素画了 📎 但 `pointer-events: none`，**无任何上传逻辑**。需自建输入组件 |
| 权限「**真正树控件**」 | **暂缓** | Streamlit **无真正的树控件**（`st.tree` 不存在） | 本轮用 `st.expander` **折叠近似**——**层级视觉已做足**（父节点箭头 + 文件夹图标；子节点缩进 26px + 导引竖线 + 连接短线），但**控件语义仍是 expander** |
| **完整 ARIA 标注 / 屏幕阅读器适配** | **暂缓** | 原生组件的 ARIA 由框架负责，自绘部分需逐个补 | 本轮只做了 `:focus-visible` **键盘焦点态**（2px 主色描边），**完整 ARIA 未做** |
| 翻转后「**自动聚焦首个输入框**」 | **暂缓（用呼吸光晕替代，但真正的自动聚焦未实现）** | Streamlit 的 `st.text_input` **没有 `autofocus` 参数**（1.66 的 protobuf `TextInput` 也没这个字段），且 `<script>` 不执行 → **真正的自动聚焦不可实现** | **折中**：翻转后给**当前朝向的第一个输入框**加一圈**呼吸光晕**（`design.py` 的 `@keyframes flip-hint`，`animation: flip-hint 1.8s ease-in-out 0.35s 2`）作「请在此输入」的**视觉引导**——**聚焦态仍需用户点击获得** |
| **快捷键 Ctrl+N / Ctrl+F** | **暂缓（明确标注）** | Streamlit **无全局键盘监听 API** + `<script>` 不执行 → **不可能实现**（原实现是**死代码**，快捷键从来按不响） | 已改为**空实现 + 明确标注暂缓**（`_shortcuts()` 只作占位说明），**待 v1.1 前后端分离后由前端 SPA 统一提供** |
| 3D 翻转在「**极低宽度**」下的降级 | **暂缓** | 本轮窄屏只做了「隐藏品牌区」 | `@media (max-width: 900px)` **只隐藏左侧品牌区**，**翻转动画仍在**——小屏上可能两面叠放不理想 |
| 统计卡**显式 `tone` 色系** | **部分实现** | API 与五套色系类**已就绪**，但页面**未显式传参** | 当前走 `.sc-icon:nth-of-type(n)` **顺序兜底**——**色系不随语义固定**。后续按语义补传 `tone` |
| 上传**精确百分比进度** | **暂缓** | `st.file_uploader` **无逐文件进度回调** | 只呈现**阶段状态**（上传中 / 向量化中 / 完成 / 失败），**不伪造百分比** |
| **检索平均耗时** | **暂缓** | 当前**无埋点数据**来源 | 概览卡该项显示「**—**」+「暂无埋点」——**这是 v0.6.0 以来的唯一功能缺口** |
| 「**查看原文**」跳转 | ✅ **已修** | 原实现靠页面级 JS 监听 `.cite-go` 点击 → **死代码**（从来点不动） | 已改为**真实 `<a href="?src=...">` 链接**（浏览器原生导航），服务端 `_handle_cite_jump()` 照常读取 → **现在真的能点了** |
| **侧边栏折叠** | ✅ **已修** | 原实现靠 JS 写 `data-collapsed` 属性 → **死代码**（侧栏从未真正收起） | 已改为**服务端直接输出 `<style>`** 收窄侧栏 → **实测 240px → 1px，折叠真的生效了** |

### 12.5 下一步建议（按优先级）

1. **论文**（等学校模板，用户会提供）：素材已备齐——测试用例说明书 §14（v0.8.0 执行记录）、§13（v0.7.0）、§12（v0.6.0）+ 幻觉实验 §5.3 + 调优留痕 §4.3。**这是最高优先级**。
2. **统计卡补传 `tone`**：按语义给 4 张统计卡指定色系（如「今日问答次数」蓝、「检索平均耗时」橙），让色系**不随顺序漂移**——改动量极小。
3. **检索耗时埋点**（补 FR-031 概览卡的「检索平均耗时」空缺）：在 kb_node 加耗时打点 → 落库或写日志 → 概览卡读真实值。**这是 v0.6.0 以来的唯一功能缺口**。
4. **消息操作条接实际逻辑**：复制（剪贴板通道）/ 重新生成（扩 `messages` 结构保留上一轮问题与检索上下文，重走编排图）。
5. **顶栏全局搜索**：先做「仅搜会话标题」（侧栏已有搜索逻辑可复用），再考虑跨文档 / 用户的统一检索。
6. **输入框附件上传**：需自建输入组件（`st.chat_input` 不支持附件），是本轮遗留的**交互硬缺口**。
7. **完整 ARIA 与屏幕阅读器适配**：若要做，按「自绘 HTML 部分优先」的顺序补（分段控件 / 引导卡 / 翻转卡 / 统计卡图标 / 文件标签）。
8. **可选补齐 FR-013 追问澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。
9. **快捷键**：**不必在 Streamlit 形态下再试**——Streamlit 无键盘 API，已明确暂缓；**待 v1.1 前后端分离后由前端 SPA 统一提供**（Ctrl+N 新建会话 / Ctrl+F 聚焦搜索）。

> **a13（v0.8.0 前端第三轮精修）收口完成**：登录页单卡片 3D 翻转（45:55 + ≥80px 安全边距）+ 组件风格统一（设计系统 v3：分段控件 / 绿色文字按钮 / 四级文字体系 / 文件类型标签 / 统计卡 tone / 空间卡角标 / 危险红按钮通用态 / 输入框外壳浅色化 / 自定义复选框 / 会话条目状态）+ 信息层级分层（问答页顶部分层 / 2×2 引导卡 / 输入框 48px）+ 卡片化（白卡 + 柔和阴影 + 8px 栅格）+ 文字可读性治理（辅助文案统一收敛到次级灰）+ **JWT 无状态登录态**（**新增 `src/web/auth_jwt.py`**）+ **历史遗留三处 `<script>` 死代码清理**（「查看原文」改原生 `<a>` ✅ / 侧栏折叠改服务端 `<style>` ✅ / 快捷键明确暂缓 ⏸️）落地，pytest **187/187** 全绿（新建 `tests/test_web_v080.py` **23 条** + `tests/test_web.py` **+4 条**），文档全联动完成。

## 13 本轮（v1.1.1 + v1.2）交接章节：Vue 登录页改版 + Streamlit 移除

> **定位**：v1.1 前后端分离落地后的两轮收尾——v1.1.1 把 Vue SPA 登录页升级为企业级左右分栏；v1.2 依用户拍板「之前的 Streamlit 端不要了」，**彻底移除 Streamlit 表示层**，主入口唯一为 FastAPI :8000。

### 13.1 v1.1.1（Vue 登录页企业级改版）

- `frontend/src/views/LoginView.vue` 完全重写：左 44% 品牌区（深色渐变 + 知识图谱 SVG + slogan「让每一次提问都有出处」+ 三条能力点）+ 右 360px 表单区 `margin:auto` 弹性居中；
- **视口锁定**：`100dvh` + `overflow:hidden`，消除右侧上下滚动；内容超高才内部滚动；
- 完整功能：el-form rules 校验 / 密码强度三档 / 记住用户名 / 401 错误反馈补齐（`showError` 读 `err.response.data.detail`）/ 第三方登录占位（企业微信/钉钉/GitHub）/ `:focus-visible` / <880px 响应式；
- `frontend/src/styles/tokens.css` 增补 Element Plus 主色阶变量对齐翡翠绿 #10B981。

### 13.2 v1.2（Streamlit 表示层移除）

| 步骤 | 内容 | 结果 |
|---|---|---|
| ① 依赖内聚 | `web/auth_jwt.py` 权威实现上移 `src/api/auth_jwt.py`（替换 re-export，HS256 签发/校验行为不变）；`web.bootstrap.stream_answer` 内聚进 `api/chat.py`（纯 LangGraph 双通道实现，零框架依赖） | `src/api/` 不再引用 `web` 包 |
| ② 删除 | `src/web/` 全目录 + `.streamlit/config.toml` + `requirements.txt` streamlit 行 + 6 个 web 测试文件（test_web / v060 / v070 / v080 / admin / admin_v060，共 111 条用例） | 仓库无 streamlit 触点 |
| ③ 回归 | 全量 pytest | **86/86 全绿**（197 − 111 = 86） |
| ④ 文档 | README（版本行/目录/运行方式/成果）/ TodoList（第九阶段勾选）/ 本文档 / 演进方案 / AGENTS 目录口径 | 论文提纲待学校模板 |

**当前形态**：业务内核（agent/retrieval/document/auth/db/config）+ FastAPI 网关（`src/api/`）+ Vue 3 SPA（`frontend/`）——CLI 六模式（`src/main.py`）保留不变。

---

## 14 v1.3 → v1.6 交接速览（详细记录见 README §六版本链 + 对应版本 LLD 变更记录）

| 版本 | 交付内容 | 关键落点 |
|---|---|---|
| v1.3 | 登录页极简重构 + **密码策略统一**（前后端口径一致：需同时包含字母和数字，≥10 位混合判定强档；后端 `auth.py` register 增加混合校验 + 测试用例） | `frontend/src/views/LoginView.vue`、`src/api/auth.py` |
| v1.4 | **知识库未命中兜底闲聊**：低分域外题不再硬拒答，诚实声明未命中并标注「不来自知识库」，审计仍按未覆盖归档；`REFUSAL_MESSAGE` 与 `UNAVAILABLE_MESSAGE` 两类拒答文案分离 | `src/agent/graph.py`（classify/route 分支）、`src/config.py`（`offline_refuse_threshold=0.10`） |
| v1.5 | **主界面全站重构**：`docs/设计-design/主界面重构-design/` 10 页高保真驱动，9 页改版 + 3 新页（管理总览/知识库概览/个人中心）；`tokens.css` 升级 `--zhiku-*` 全语义令牌；后端 `GET /api/sessions` + SPA history 回退 | `MainLayout.vue`、各 View、`src/api/app.py` |
| v1.5.1 | **缓存策略根治**：`app.py` 新增 `cache_control` 中间件（HTML 入口 `no-cache` + `/assets/` hash 资源 `immutable` 一年），发新版免手动 Ctrl+F5 | `src/api/app.py` |
| v1.5.2 | **来源卡聚合 + 正文加粗**：同文件多片段合并单卡（文件名 + 「N 处」徽标 + 节标题 chips），`renderAnswer` 升级 `esc → bold → citeify` | `frontend/src/views/ChatView.vue` |
| v1.6 | **对齐 WeKnora 企业级形态**：应用壳重写为无顶栏纯侧栏 260px（可收起 72px、<960px 自适应；品牌行 + 主导航 5 项 + 管理分组 + 侧栏会话区 + 底部用户卡）；登录页改左右分栏 + 纯 CSS 品牌轮播（右表单原生校验）；**新增智能体页**（4 预设 `?agent=` 预填）/ **产物页**（`GET /api/artifacts` 按 `qa_record.citations` 聚合派生，不建新表；`db.list_artifacts` 新增 `_artifact_type` 扩展名类型推断）/ **工具箱页**（`GET /api/tools` 注册表 + MCP 状态只读）；PageHeader 统一页头接入 8 存量页；设计稿在 `docs/设计-design/v1.6对齐WeKnora-design/` | 壳 `MainLayout.vue`、三新 View、`src/api/artifacts.py`/`tools.py`、Git：backup/v1.5.2 快照 + master 61873f8 + tag v1.6 已推 Gitee |
| v1.7 | **全面对齐 WeKnora 第二期（四 Stage）**：① 问答体验——SSE `event: stage` 三步指示条（改写/检索/生成）+ 引用角标点击弹切片原文浮层（`chunk_index` 定位）+ 重新生成 + 问题大纲锚点；② 知识库管理——文件夹树（CRUD+归类）+ 切片抽屉（浏览/编辑重嵌入，SQLite chunk 双写 + Chroma 同 chroma_id 覆盖）+ 重索引队列 + 任务中心；③ 平台能力——长期记忆（抽取 pending→确认→注入 prompt）+ 模型目录只读 + ⌘K 命令面板；④ Wiki 与知识图谱——LLM 生成 `[[]]` 互链 Wiki 页 + 自绘 SVG 力导向图谱 | 后端 `api/chat.py` 三通道 stage / `document/indexer.py` `_with_chunk_index` / `api/docs.py` 三路由组（docs/chunks/tasks/folders）/ `api/memories.py`、`api/models.py`、`api/wiki.py` / 新模块 `src/wiki/` / `db.py` 七新表（folder/doc_meta/chunk/ingest_task/memory/wiki_page/wiki_edge）；前端 `ChatView.vue` / `FolderTree.vue` + `DocsView.vue` / `TasksView.vue` / `ProfileView.vue` / `ModelsView.vue` / `CommandPalette.vue` / `WikiView.vue` + `WikiGraph.vue`；Git：backup/v1.6 快照 + 四 Stage 独立提交 + tag v1.7 推 Gitee |

**v1.6 实测修复两 bug**：产物页后端缺 `type` 字段（`db.py`）与「来自」文本溢出卡片（`ArtifactsView.vue` 加 `min-width:0/max-width:100%/overflow:hidden`）。

---

## 15 v1.7 交付记录 +「空间文档管理 + 检索参数面板」暂缓方案存档

> **⚠️ 状态变更（v1.7 收尾时更新；v1.9 已转正）**：本轮 v1.7 实际执行的是用户批准的**「全面对齐 WeKnora 第二期」四 Stage 迭代**（计划文件 `.trae/documents/v1.7全面对齐WeKnora迭代计划.md`），本节原定的「空间文档管理 + 检索参数面板」方案**暂缓未实施**；**v1.9 已按 §15.1 定稿方案全部落地**（交接记录见 §17，本节保留为方案存档与调研结论）。

### 15.0 v1.7 实际交付（四 Stage，全部完成并实测）

| Stage | 交付内容 | 关键落点 |
|---|---|---|
| ① 问答体验深化 | SSE `event: stage` 三步指示条（改写/检索/生成，运行脉冲/完成打勾）+ 引用角标点击弹切片原文浮层（`chunk_index` 定位，旧索引降级提示）+ 重新生成 + 问题大纲锚点条 | `api/chat.py` 三通道 / `document/indexer.py` `_with_chunk_index` / `GET /api/docs/chunk` / `ChatView.vue` |
| ② 知识库管理深化 | 文件夹树（CRUD + 文档归类）+ 切片抽屉（浏览/编辑重嵌入，SQLite chunk 双写 + Chroma 同 chroma_id 覆盖）+ 重索引队列 + 任务中心（阶段时间线） | `db.py` 四新表 / `api/docs.py` 三路由组 / `FolderTree.vue` / `DocsView.vue` / `TasksView.vue` |
| ③ 平台能力补齐 | 长期记忆（kb/casual 轮次抽取 pending → 个人中心确认 → confirmed 注入 prompt「与资料冲突以资料为准」）+ 模型目录只读 + ⌘K 命令面板 | `memory` 表 + `memory_node` / `api/memories.py`、`api/models.py` / `ProfileView.vue` / `ModelsView.vue` / `CommandPalette.vue` |
| ④ Wiki 与知识图谱 | LLM 按资料生成 `[[页面标题]]` 互链 Wiki 页（admin 异步任务 generating→ready/failed）+ 自绘 SVG 力导向图谱（斥力/弹簧/向心 200 步收敛） | 新模块 `src/wiki/` + `api/wiki.py` / `WikiView.vue` / `WikiGraph.vue` / mainNav 加 Wiki |

**验证口径**：pytest **99/99** 全绿（新增 9 条：TestStageAndChunk / TestKBManage / TestPlatform / TestWiki）+ vue-tsc 0 错误 + 构建通过 + 浏览器实测全项 PASS（记忆卡确认流 / Wiki 生成 + 图谱节点点击 / 问答 stage 指示条 + 引用来源聚合卡 + 角标点击 380px 切片浮层 + 会话区新条目）。

**原方案（暂缓存档）的定位**：v1.6 交付说明中列出的可选方向，用户曾拍板选前两项（① 知识库空间内文档管理 ② 检索参数可调面板），流程原定沿用 v1.6 模式：**设计稿 → 用户批准 → 落地 → 实测 → 文档 + Git**。**暂缓时状态**：方案定稿 + 代码调研完成 + 设计稿工作流准备完成（lane 上下文已读、写入锚点已定位），骨架节点尚未写入 .design、子代理尚未派发——后续接续从 15.4 清单开始。

### 15.1 定稿方案（勿再重调研）

**空间域模型**（物理上仍是同一 Chroma collection，检索内核不动，FR-029 过滤不变）：
- 现有 `doc_visibility(source, role)` 是真实可见性载体。定义两个空间域：**全员共享空间** = `get_visibility('employee')` 命中的 sources；**管理员专用空间** = 其余 sources。

**后端新增端点**：
- `GET /api/spaces`（两空间带 doc_count/chunk_count 统计）
- `GET /api/spaces/{key}/docs`（空间内文档列表，key∈`shared`|`private`）
- `POST /api/spaces/{key}/docs`（上传；key=shared 自动 `set_visibility(source,'employee')`）
- `POST/DELETE /api/spaces/{key}/docs/{source}/visibility`（移入/移出空间授权）
- `GET /api/docs/{source}/detail`（节标题 + 块数，`list_sources` 已返回 sections）
- `GET /api/docs/{source}/file`（下载原文，FileResponse from data_dir，仅 admin）
- `GET /api/retrieval/defaults`（返回检索参数默认值 + 范围）

**检索参数 per-request**：`ChatBody` 加 `params: dict|None`，白名单过滤后 `dataclasses.replace(cfg, **params)`（config 是 dataclass，`chat.py` 每请求本就 `build_graph(cfg,user)`，零额外成本）。可调参数：`retrieval_mode(hybrid|vector)`、`top_k 1-10`、`hybrid_candidate_k 4-32`（v1.9.6 由 4-16 放宽）、拒答阈值（`rerank_refuse_threshold` 与 `refuse_threshold`，0-1，按口径展示）、`chat_temperature 0-1`。全员可用，`localStorage zhiku_retrieval_params` 记忆，params≠默认时按钮显状态点。

**默认值基准**（`src/config.py`）：`top_k=4`、`refuse_threshold=0.39`、`retrieval_mode='hybrid'`、`hybrid_candidate_k=16`（v1.9.6 由 8 上调）、`rerank_refuse_threshold=0.50`、`chat_temperature=0.1`。

### 15.2 关键代码调研结论（文件:行为，已核实）

- `src/api/admin.py:38` `/admin/spaces` 现返回 chroma collection 名单（假空间，只有默认库）——v1.7 用 `/api/spaces` 替代其数据源
- `src/api/docs.py`：`GET /api/docs`（可见性过滤）、`POST /api/docs`（admin 上传 → load_document → split → add_documents）、`DELETE /api/docs/{source}`
- `src/db.py:414-453`：`set_visibility/remove_visibility/get_visibility(db_path, role)`
- `src/agent/graph.py:119` `build_graph(config, user)`；classify_node 闭包捕获 `config.top_k` 等
- `src/api/chat.py:51` `ChatBody{question, thread_id}`；`:57` chat() 每请求 build_graph
- `src/document/indexer.py:134` `list_sources → [{source, chunks, sections}]`
- `frontend/src/views/ChatView.vue`：欢迎态工具行 `pw-toolbar`（:18-33）/ 对话态 `pgt-toolbar`（:99-114），结构=模型按钮+attach+send；`send()`（:229）调 `chatStream(q, threadId, onDelta, onFinal)`；`chat.ts` body 只发 `{question, thread_id}`
- `frontend/src/views/admin/SpacesView.vue`：静态空间卡链 `/admin/docs`；router admin 路由均 `meta:{admin:true}`

### 15.3 设计稿工作流状态（solo-design 技能，lane=existing_edit_add_comparison）

**目标 .design 改为 `docs/设计-design/v1.6对齐WeKnora-design/v1.6对齐WeKnora.design`**（画布当前打开的就是它；v1.7 页面是 v1.6 视觉的延续，挂进 v1.6 项目保证风格一致 + 派生/连线闭环。~~原定挂进旧 v1.5 的主界面重构.design~~ 已废弃——会混 v1.5/v1.6 两套壳）。

**v1.6 项目现状**：`.design` 内 7 页（login/chat-welcome/chat-thread/agents/artifacts/toolbox/kb，id 前缀 `page-page-`），**全部 interactions=[]（该项目约定不连线）**；`runtime-orchestration-summary.json`（77KB，project.resolvedLane=complex_html_page，brandPrefix=zhiku，cssPath=colors_and_type.css，fillHtmlHeadCommand 模板在 project.fillHtmlHeadCommand）；`generation-tree.json` 与 summary 内嵌树并存（紧凑单行格式）；校验基线 validation-report.json success。

**已完成的技能纪律步骤**：lane 上下文 6 文件 + mutation workflow 5 文件已 body-read（lane-runtime-contracts / lane-dispatch-index / shared-page-rendering-kernel / page-rendering-quality-gate / design-artifact-validation / delivery-evidence-contract / INTENT_WORKFLOW / edit-existing-project / existing-edit-dispatch-contract / existing-edit-page-runtime / orchestration-summary-fields / comparison-page-contract）。

**两个新页面规格**：

1. `page-page-space-detail`「知识库空间 · 空间详情」→ `pages/page-space-detail.html`
   - 派生自 `page-page-kb`（sourcePageId），canvasData x:2880 y:373 group:1
   - 内容：v1.6 壳（侧栏 active=知识库）+ PageHeader「全员共享空间」带面包屑（←知识库空间）+ 统计带（文档数/内容块/内容节/最近更新）+ 工具行（搜索框 + 类型筛选 chip + 「上传文档」翡翠主按钮）+ 文档表格（文件名+类型图标/大小/内容节/切块/可见空间/更新时间/操作：详情·下载·移出空间）+ **右侧常驻文档详情面板**（320px，非浮层——避免 overlay 连线义务：文件名+元信息行+节标题 chips+块数+可见空间徽标+下载原文/删除文档按钮）；8 行真实感示例数据（产品说明书.pdf、员工手册v2.docx〔选中态〕、常见问题FAQ.md、报销制度2026.pdf、入职指南.pptx、技术方案评审.md、客户案例集.docx、数据安全规范.pdf）
   - pageType: information-dense
2. `page-page-chat-params`「问答 · 检索参数面板」→ `pages/page-chat-params.html`
   - 派生自 `page-page-chat-thread`（stateGroup:chat / stateRole:derived / derivedFromPageId），canvasData x:3360 y:373 group:1
   - 内容：**复制** v1.6 `pages/page-chat-thread.html` 为基（derivedFromHtmlSrc 证据），工具行新增「参数」按钮（sliders-horizontal 图标，激活态 + 翡翠状态点），按钮上方弹参数面板浮层（~360px 右对齐、radius 14、shadow-2、细边框）：面板头「检索参数」+「恢复默认」文字按钮；5 行参数——检索模式分段控件（混合检索〔active〕/纯向量）、top_k 滑杆（4，1-10）、召回候选滑杆（8，4-16）、拒答阈值滑杆（0.50，0-1，注「rerank 口径」）、回答温度滑杆（0.1，0-1）；每行 label+值徽标+CSS 滑杆（track+fill+thumb，纯 CSS 非 input range）；值=默认的行带「默认」小 chip；脚注「调整自动记忆在本机」
   - pageType: task-driven；子代理必须先 Read `pages/page-chat-thread.html` 全文再复制修改

### 15.4 下一步操作清单（按序执行，接续点）

1. **预注册 2 骨架节点**进 `v1.6对齐WeKnora.design`：Edit 锚点 = 文件末尾 page-page-kb 节点收尾（`"htmlSrc": "pages/page-kb.html",\n        "interactions": []\n      }\n    }\n  ],`），在其后追加两节点（结构仿现有节点：id/title/type/version/createdAt≈1792755000000/canvasData/devMetadata.htmlSrc+interactions[]；chat-params 节点 devMetadata 加 stateGroup/stateRole/derivedFromPageId，space-detail 节点加 derivedFromPageId）；interactions 保持 `[]`（项目约定）
2. **更新 `runtime-orchestration-summary.json`**（4 处 Edit，锚点已核实）：
   - a. pages 数组末尾（page-page-kb 记录结束于 :193 `}` + :194 `],`）追加 2 页记录（含 sourcePageId/sourceHtmlSrc/derivationType:"comparison-from-source"/inPlaceEditAllowed:false）
   - b. `project.resolvedLane`: `"complex_html_page"` → `"existing_edit_add_comparison"`（:201），并在 project 下加 `comparisonEdit` 块（derivationType/inPlaceEditAllowed:false/sourceProjectLaneHeritage:继承 complex_html_page 建轮的 sharedProjectShellContract 与 styleContinuityAnchors）+ 把新 lane 的 contextRequirementsLoaded 覆盖 :206 起的数组（15.3 所列 12 文件）
   - c. summary 内嵌 generationTree 的 gen-project-shell children（gen-page-kb 叶止于 :530）追加 2 个 page-leaf（status:"planned"）
   - d. `dispatchPreflightManifest[]`（止于 :1427）追加 2 行（packetType:"ExistingEditPagePacket"，toolPolicy 四 false + allowedWritePaths）与 `expectedDispatches[]`（止于 :1577）追加 2 行（status 先 "planned"，子代理完成后改 "completed"+changedFiles+toolCallLedger）；`designRead.pagesRegistered`: 7→9（:338）
3. **并行派发 2 个 general-purpose 子代理**（同一消息两个 Agent 调用），packet 要点：laneContract(existing_edit_add_comparison/ExistingEditPagePacket/existing-edit-page-runtime.md/existing-edit-dispatch-contract.md)、nodeId/htmlSrc/title/deviceType:desktop/viewportMode:app-shell/cssPath:colors_and_type.css/brandPrefix:zhiku/fillHtmlHeadCommand（`node "<SKILL_DIR>/shared-runtime/deterministic-tooling/apply-html-head-contract.mjs" "<design项目绝对路径>/colors_and_type.css" "<design项目绝对路径>/<htmlSrc>" --title="<页标题>" --lang="zh-CN" --prefix="zhiku"`，SKILL_DIR=`c:\Users\ASUS\.trae-cn\plugins\trae-remote-official\trae-design\0.1.3\skills\solo-design`）/pageType/qualityRisks/assets:[]/domIdsRequired/allowedWritePaths(仅各自 html)/forbiddenWriteRoots(.design、summary、验证报告)；**必须包含「Historical style continuity anchors」字面块**（brandHue #10B981 唯一品牌色相/typography Inter+Noto Sans SC 14px 基准标题 600 数字 tabular-nums/theme stone 暖白 #FAFAF9 底+白卡细边框 #E7E5E4+圆角 4/8/14/shadow 两档克制/图标全 Lucide data-lucide 禁 emoji/existingVocabulary 知库 ZHIKU·新对话·知识库·智能体·产物·工具箱·会话）；子代理需读：colors_and_type.css（token 名）、partials/project-shell.html（壳）、page-kb.html（页头模式参照）〔页 1〕或 page-chat-thread.html（复制基）〔页 2〕+ 质量门 page-rendering-quality-gate.md；完成 JSON 含 qualityGate/domIds/staticRenderingEvidence/viewportIntegrityEvidence/toolDisciplineEvidence
4. **完成后回填** expectedDispatches status=completed；interactions 保持 []（不连线）
5. **验证三连**（SKILL_DIR 同上）：`validate-lane-runtime-contract.mjs <design项目路径>` → `validate-design-workspace.mjs <design项目路径> --expected-pages=9 --report-json=<design项目路径>/validation-report.json` → `validate-finish-readiness.mjs <design项目路径> --check=all`；失败按 repairActionTable 处置（head-infrastructure 类用 apply-html-head-contract.mjs --replace-head 批修）
6. **NotifyUser 请用户批准设计稿**（v7-4）→ 批准后进 15.5

### 15.5 批准后的落地任务（v7-5~v7-8）

- **v7-5 后端**：15.1 全部端点 + ChatBody params 白名单 + pytest 新用例（spaces 统计/列表/上传自动授权/visibility 移移/retrieval defaults/params 生效与白名单拒外部键）
- **v7-6 前端**：`SpacesView.vue` 改造（两空间卡接真数据）+ 新 `SpaceDetailView.vue`（路由 `/admin/spaces/:key`）+ `ChatView.vue` 参数面板（欢迎态+对话态同款入口，localStorage `zhiku_retrieval_params`，chat.ts body 加 params）
- **v7-7 实测**：`npm run build` + 重启 uvicorn（cwd=src：`& "d:\学习\企业知识库Agent-knowledge-base-agent\.venv\Scripts\python.exe" -m uvicorn api.app:app --port 8000`）+ Puppeteer 全链路 + pytest 90+ 回归
- **v7-8 文档+Git**：LLD/接口设计说明书/README 升 v1.7 + TodoList.md 追加 v7 任务链 + 本文档 §15 转正为已交付口径；Git：backup/v1.6 快照分支 → master 提交 → tag v1.7 → 推 Gitee（commit 用 `git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`；PowerShell 用 here-string 非 heredoc）
- 测试账号：boss/admin123456（admin）、demo/demo123456（employee）；pytest 基线 90 例

---

## 16 v1.8 → v1.8.5 交接章节：对齐 WeKnora 二期 + 五轮收尾（当前版本）

> 状态：**全部完成并实测**，master 最新为 v1.8.5（另有一条仅文档的 `.env.example` 完善提交 `7b9a0ce`）。本节是接手入口，逐版本细节见 README §六版本链与 LLD 各版本小节。

### 16.1 版本交付一览

| 版本 | 交付内容 | 关键落点 | pytest |
|---|---|---|---|
| v1.8 | **对齐 WeKnora 二期四能力**：A 模型管理（`model_config` 表 + `/api/model-configs` CRUD，Key 只回 `key_configured` 布尔）/ B 自定义智能体（`agent` 表 + 4 内置种子 + CRUD，`agent_id` 注入人设、`bindings` 收窄检索）/ C @知识库（`mention_sources` 与可见性、绑定取交集后限定检索）/ D 对话附件（`POST /api/chat/attachments`，md/txt/pdf/docx，内存态 1 小时） | `src/api/model_configs.py`、`src/api/agents.py`、`src/api/chat.py`、`db.py` 两新表、`ModelsView.vue` / `AgentsView.vue` / `ChatView.vue` | 113 |
| v1.8.1 | **用户实测四项修复**：@ 限定低分仍强制作答 / 智能体·模型弹层向上展开（坐标在 `await` 前提取）/ `POST /api/model-configs/test` 真实连通性测试（404 自动补 `/v1` 重试）/ 侧栏拖拽 200–420px + localStorage 持久化 | 同上 + `MainLayout.vue` | 113 |
| v1.8.2 | **智能体企业级配置 19 项全量落库且逐项被对话链路消费**（模式 / 类型 / 专属模型 / temperature / top_p / max_tokens / history_rounds / 欢迎语 / 推荐问题 / bindings / kb_enabled / web_search / 附件闸 / tools / MCP / skills / 长期记忆 / enabled / strict_kb）+ `GET /api/agents/catalog` 能力目录同源下发 + 非法工具/技能/MCP 400 + 前端双栏配置对话框 + **全功能 E2E**（同轮修复登录响应泄露 `password_hash`、删除文档 `data/` 源文件残留等 5 处） | `db.py` `_AGENT_EXTRA_COLUMNS`、`api/agents.py`、`agent/graph.py`、`AgentsView.vue` | 119 |
| v1.8.3 | **智能体行为真正差异化**：`strict_kb` 严格库模式（未达重排阈值即拒答，不兜底、不转网）+ 推理脚手架 `_REASONING_DIRECTIVE` 注入 kb / fallback / web / direct / tools 全部作答节点 + 兜底分支 reasoning 专用展开提示词 + 内置 4 种子按行为重写（`seed_version=3` 只补行为列）+ 生成空响应重试护栏 + 默认模型由 `kimi-k3-free` 换 `deepseek-chat`；同题实测 121 / 1624 / 70（严格拒答）/ 1903 字 | `agent/graph.py`、`agent/seed_agents.py`、`db.py` | 126 |
| v1.8.4 | **`agent_type` × `web_search` 联动校验**：以 `agent_type` 为唯一事实来源——`web` / `hybrid` 未开联网时 POST/PATCH 直接 400（库中现值 + 本次改动合并判定）+ 运行时 `web_enabled = web_search or agent_type in (web, hybrid)` 归一化兼容旧脏数据 + 前端类型切换自动置开并锁定开关（`webForced`） | `api/agents.py` `_validate_config`、`agent/graph.py` `build_graph`、`AgentsView.vue` | 128 |
| v1.8.5 | **模型配置字段校验 + 生效来源可观测**：`_clean_text / _clean_base_url / _clean_api_key`（名称、模型名含 `?`＝编码损坏特征 / 控制字符 / 超长 400；URL 必须 `http(s)://` 且无空白；Key 内部空白 400；POST 与 PATCH 同口径）+ `GET /api/model-configs/effective` 返回 `{source: db/env/none/offline, config, env, warnings}` + 模型管理页「当前生效」条（来源 + base_url + 告警变色）+ 表单预校验并回显后端 400 文案 + 对话页「默认（内置）」副标题显示实际落点 | `api/model_configs.py`、`ModelsView.vue`、`ChatView.vue` `builtinMeta` | 129 |

### 16.2 关键机制（接手必读）

1. **模型四级回落**：请求显式 `model_id` → 智能体 `model_config_id` → DB `model_config.is_default=1` → `.env`；改完模型先查 `GET /api/model-configs/effective` 的 `source` 是否符合预期，别直接猜。
2. **智能体配置消费点**：19 项配置均在 `build_graph` / `chat.py` 运行时真实读取；新增字段必须同时落「存储 → 消费点 → 行为断言」三处，并同步 `GET /api/agents/catalog`——**前端选项只能来自该接口，禁止硬编码第二份清单**。
3. **`agent_type` 是联网唯一事实来源**：`web` / `hybrid` 必须 `web_search=1`；读侧归一化只为兼容历史脏数据，不作为绕过校验的理由。
4. **密钥来源**：本机**无 `.env`**，`DEEPSEEK_API_KEY`（35 位）/ `SILICONFLOW_API_KEY`（51 位）在 Windows 用户环境变量；交接方按 `.env.example` 复制为 `.env` 再填，**模板内严禁填真实 Key**（`.gitignore` 已排除 `.env`、`.env.*`，放行 `.env.example`）。
5. **建表幂等**：所有访问 `model_config` / `agent` 的接口入口都调 `init_db()`；老库缺列由 `_migrate_agent` 用 `PRAGMA table_info` 幂等补齐——新增列必须登记进 `_AGENT_EXTRA_COLUMNS`。

### 16.3 本轮坑位（均已沉淀经验仓库）

| 坑 | 现象 | 根因与解法 |
|---|---|---|
| PowerShell POST 中文变 `?` | 模型名显示 `DeepSeek ??` | `Invoke-RestMethod` 字符串体未声明 charset，汉字被不可逆替换成 `?`；改用 UTF-8 字节 + `charset=utf-8`，或 `curl.exe --data-binary @body.json`；v1.8.5 服务端「含 `?` 即 400」兜底（详见《PowerShell5编码坑全集》坑五） |
| 免费模型间歇空响应 | 智能体偶发空答 / 断流 | 免费 `kimi-k3-free` 不稳定；v1.8.3 默认切 `deepseek-chat` + 生成空响应自动重试一次 |
| 弹层首次点不开 | @知识库 / 智能体 / 模型弹层第一次点击无反应 | 浏览器在 `await` 后 `currentTarget` 置空；定位坐标必须在 `await` 之前提取 |
| 旧库缺表 500 | 线上旧 DB 调新接口直接 500 | 访问新表的接口入口统一 `init_db()` 幂等建表 |
| 删除文档源文件残留 | 删后又被 CLI 批量入库扫回 | 删库记录时同步清理 `data_dir` 内源文件（范围严格限定 `data_dir`，防误删） |

### 16.4 当前运行与验证

- 后端：`python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000`（项目根目录，用 `.venv\Scripts\python.exe`）
- 前端：`cd frontend && npm run build`（产物由 8000 托管）；开发态 `npm run dev`
- 回归：`pytest tests -q` → **134 passed**；`npm run build` 通过（chunk >500kB 警告为既有，不影响交付）
- 端口清理（Windows）：`Get-NetTCPConnection -LocalPort 8000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`
- 测试账号：`boss/admin123456`（admin）、`demo/demo123456`（employee）

### 16.5 下一步建议

1. **论文**（等学校模板）：素材见测试用例说明书执行记录（最新 v1.9 §15）+ 幻觉实验 §5.3 + 调优留痕 §4.3。
2. **可选清理**：3 条标题 / 问题为 `????` 的测试会话（v1.8.5 排查时发现的 PowerShell 编码残留，回答内容正常）。
3. **可选兜底**：基于当前系统环境变量生成一份本机 `.env`（`.gitignore` 已排除，不会入库）。
4. **暂缓方案**：「知识库空间文档管理 + 检索参数面板」**已于 v1.9 落地**（见 §17），§15.1 保留为方案存档。

### 16.6 Git 落点

- v1.8 系列：每版均 `backup/vX.Y.Z` 快照分支 + master 提交 + `vX.Y.Z` tag 三重备份，最新 tag 为 **v1.8.5**（代码提交 `3bb071c`）
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 当前工作区应保持干净；`master` 永远保留最新版本

---

## 17 本轮（v1.9）交接章节：知识库空间文档管理 + 问答检索参数面板

> 状态：**全部完成并实测**，master 最新为 v1.9。本节是 v1.9 接手入口；方案来源见 §15.1（已转正），评分与实测记录见测试用例说明书 §15。

### 17.1 交付一览

| 模块 | 交付内容 | 关键落点 |
|---|---|---|
| 空间统计 | `GET /api/spaces` 返回 shared / private 两空间 `{key, name, desc, is_default, doc_count, chunk_count, section_count, updated_at}`；`_doc_items` 由 `list_sources` + `list_doc_meta` + `get_visibility` 聚合，旧索引缺 `indexed_at` 用文件 mtime 兜底 | `src/api/spaces.py` |
| 空间文档管理 | `GET|POST /api/spaces/{key}/docs` 列表 / 上传；上传成功 `_sync_chunks` + `upsert_doc_meta(indexed)` + `finish_task(done)` 后按空间 `_apply_visibility`（shared → `set_visibility(source,'employee')` 返回 True；private → `remove_visibility` 返回 False） | `src/api/spaces.py` |
| 移入 / 移出 | `POST|DELETE /api/spaces/{key}/docs/{source}/visibility`；source 不在索引 404、非法 key 400、`_source_exists` 先校验 | `src/api/spaces.py` |
| 文档详情 / 下载 | `GET /api/docs/{source}/detail` 返回 `{source,name,ext,size,chunks,section_count,section_titles,visible,status,folder_id,indexed_at,error}`；`GET /api/docs/{source}/file` 仅 admin，`resolved.is_file()` 且 `data_dir in resolved.parents` 才返回 `FileResponse` | `src/api/docs.py` |
| 检索参数 | `ChatBody.params` 白名单 `top_k` / `hybrid_candidate_k` / `refuse_threshold` / `rerank_refuse_threshold` / `chat_temperature` / `retrieval_mode`；`_clean_params` 做类型 + 范围校验（违规 400）；`dataclasses.replace(cfg, **params)` 请求级快照；温度并入模型 `overrides["temperature"]`（请求级 > 智能体 > 模型行 > 全局） | `src/api/chat.py` |
| 默认值同源 | `GET /api/retrieval/defaults` → `{defaults, ranges, offline, mode_locked}`，直接读 `Config` 字段；离线 `mode_locked=True` | `src/api/chat.py` |
| 前端 | `SpacesView.vue` 接真数据；新增 `SpaceDetailView.vue`（统计带 + 搜索 / 类型筛选 + 上传 + 文档表 + 详情面板 + 移入移出 + fetch blob 下载）；`ChatView.vue` 检索参数面板（向上展开 / 5 滑杆 + 模式分段 / localStorage `zhiku_retrieval_params` / 改动标记点 / 恢复默认） | `frontend/src/views/admin/SpacesView.vue`、`SpaceDetailView.vue`、`ChatView.vue`、`api/chat.ts`、`router/index.ts` |

### 17.2 关键机制（接手必读）

1. **空间不是独立向量集合**：物理共用同一 Chroma collection，`shared` = `get_visibility('employee')` 命中的 source，`private` = 其余全部 source。改空间逻辑只动授权，别动检索内核。
2. **上传即授权**：空间内上传必须调 `_apply_visibility`，否则会出现「传了员工看不到 / 该私有却全员可见」。
3. **参数校验三层**：白名单键 → 类型（`bool` 不算 int）→ 范围；新增参数必须同时改 `_INT_RANGES` / `_FLOAT_RANGES` / `_RETRIEVAL_MODES` 与 LLD、接口说明书、前端面板。
4. **下载走 fetch + blob**：`<a>` 直链不带 `Authorization` 头；后端路径校验是安全边界，不能放宽到 `data_dir` 之外。
5. **E2E 会改真实数据**：空间「移入 / 移出」直接落库，实测后必须逐条恢复（本轮已恢复 shared 4 / private 0）。

### 17.3 本节坑位

| 坑 | 现象 | 根因与解法 |
|---|---|---|
| 误判路由前缀 | 以为 `/api/retrieval/defaults` 要单独 router | `chat.router` 挂载前缀是 `/api` 而非 `/api/chat`，`@router.get("/retrieval/defaults")` 实际就是目标路径；OpenAPI 可实证 |
| 测试温度参数无法证明生效 | `retrieval_mode="vector"` 断言无意义 | 离线默认也是 vector；改用 `hybrid` 并断言全局 cfg 不等于 hybrid |
| PowerShell 相对路径调 Python | `module .venv could not be loaded` | 必须绝对路径 + `&` 调用；多行 `-c` 双引号会被吞，改临时 `.py` 文件执行后删除 |
| E2E 误改真实空间授权 | shared 0 / private 4，员工全部不可见 | 用 httpx + `quote(source, safe="")` 逐篇 POST 恢复；后续 E2E 用独立测试库或末尾回滚 |

### 17.4 当前运行与验证

- 后端当前后台运行：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（不带 `--reload`，避免被 WatchFiles 杀进程）
- 回归：`pytest tests -q` → **134 passed**
- 前端：`npm run build` 通过；浏览器 E2E 全 PASS（空间卡统计 / 详情搜索与移交 / 下载 / 参数面板记忆与恢复默认）

### 17.5 Git 落点

- 三重备份：`backup/v1.8.5` 快照分支（已存在）+ master 提交推送 + tag **v1.9**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链）/ TodoList（第十阶段）/ 测试用例说明书 §15 / LLD §1.10.4 / 接口设计说明书 §8.2.1 / 本节 / 经验仓库

---

## 18. v1.9.1 接手章节：知识库未命中自动联网 + 回答来源可辨（2026-10-24）

### 18.1 本轮解决的问题

用户实测：问「LPL 比赛 / 10.24 凌晨一点开始的」这类**知识库外问题**时，系统只回「知识库中暂无相关内容 + 以下内容不由企业知识库，仅供参考」，完全不联网，体感「很笨」。

**根因（三重叠加，缺一不可）**：

| # | 根因 | 证据 |
|---|---|---|
| 1 | 四个内置智能体全是 `agent_type='rag'`、`web_search=0` | `db.py` 中 `_BUILTIN_AGENTS`（v1.8.3 口径）从未改为 hybrid |
| 2 | 图路由只在 `agent_type == "hybrid" and web_enabled` 时转 `web_node` | `agent/graph.py::classify_node` 分支顺序 |
| 3 | `TAVILY_API_KEY` 未配置 | `agent/tools.py::web_search` 首行判空即返回「未启用」 |

即：**代码能力早已具备（v1.8.2 引入 hybrid 类型），只是默认数据没打开**。

### 18.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/db.py` | 种子 `seed_version` 3 → **4**；「快速问答」「深度推理」改 `hybrid` + `web_search=True`；INSERT 增 `web_search` 列；升级分支两条（`<3` 补全部行为列、`==3` 只改类型与联网），**均不覆盖用户改过的 name/description/prompt/bindings** |
| `frontend/src/views/ChatView.vue` | 新增回答来源徽标 `SOURCE_META` + `sourceMeta()` + `.ma-source` 样式（kb / web / fallback / refuse / direct / tools / casual 七态分色） |
| `tests/test_api.py` | `test_builtin_agents_differ_in_behavior` 追加类型与联网断言；新增 `test_builtin_seed_upgrade_to_hybrid_keeps_user_edits` |
| `app.db`（运行库，不入 Git） | 已跑 `seed_builtin_agents` 幂等迁移，四行逐键核对：快速问答 hybrid/True、深度推理 hybrid/True、知识库问答 rag/True(strict)、数据分析师 rag/False |

### 18.3 接手必读约束

1. **`agent_type` 是唯一事实来源**：`web_enabled = web_search or agent_type in ("web","hybrid")`（v1.8.4 口径）；新增类型必须同时改 `_validate_config`、`build_graph` 归一化、前端 `webForced` 三处。
2. **种子升级只碰行为列**：新增第 N 版种子时，必须写「`seed_version < N` 只 UPDATE 行为列」的分支，绝不能用 INSERT OR REPLACE 洗掉用户人设。
3. **`TAVILY_API_KEY` 只走环境变量**：用户环境变量已配置；换机器 / 交付演示前必须重配并**重启后端进程**（环境变量仅在启动时读取）。未配置时 `web_search` 返回「请在 .env 配置该密钥后重启服务」，这是预期行为，不是 bug。
4. **离线口径不受影响**：`config.offline` 时 `web_node` 返回离线演示文案，不触网；pytest 全离线可跑（135 条）。
5. **前端徽标数据源是 `final.route`**：若后续新增路由值（如 `graph`），必须在 `SOURCE_META` 补一项，否则回落到 `direct`（通用对话）文案——会误标来源。

### 18.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**），`GET /api/health` → `{"status":"ok","offline":false}`
- 回归：`pytest tests -q` → **135 passed**；`npm run build` 通过
- 真实联网实测（已执行）：深度推理 `route=web`（带 `[1][2][3]`，主动指出年份不符）；快速问答 `route=web`（要点式）；知识库问答 `route=refuse`（严格库未被影响）

### 18.5 Git 落点

- 三重备份：`backup/v1.9` 快照分支 + master 提交推送 + tag **v1.9.1**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链 v1.9.1）/ TodoList（第十一阶段）/ 测试用例说明书 §16 / LLD §1.10.4 内 v1.9.1 小节 / 本节 / 经验仓库

### 18.6 遗留与下一步（可选）

- `agent_type=web` 与 `web_search` 仍为两套开关（v1.8.4 已做联动校验，行为一致但概念冗余）；如需收敛为单开关，建议在 v1.10 一并处理。
- 联网结果未落 `citations`（`citations` 仅 `route == "kb"` 计算），当前只靠正文 `[1][2]` 标注来源；若论文需要「联网来源卡片」，需扩展 `final` 事件返回 `web_results` 结构化列表。
- 搜索结果未入库、未做二次重排，长问题可能带噪声；如演示需要，可加「Tavily `search_depth=advanced` + 结果截断」开关。

---

## 19. v1.9.2 接手章节：口语日期检索规范化 + 默认链路联网（2026-10-24）

### 19.1 本轮解决的问题

用户实测同一句**「英雄联盟202610月24号的S赛第一轮瑞士轮赛果」**在三个入口得到三种结果，质疑「明明结果已经出来了，难道没有联网」：

| 入口 | 修复前 | 修复后 |
|---|---|---|
| 深度推理 | `route=web`，但只答「仅公布赛程、未检索到赛果」 | `route=web`，答出 **BLG 0:1 MKOI** + 推理脚手架 |
| 快速问答 | `route=web`，同样只答赛程 | `route=web`，要点式答出 BLG 0:1 MKOI |
| 默认（不用智能体） | `route=fallback`，**完全不联网** | `route=web`，答出 BLG 0:1 MKOI |

**根因（两条独立原因，均不是「没联网」）**：

| # | 根因 | 证据 |
|---|---|---|
| 1 | 查询词 `202610月24号` 年月日连写且缺「年」，搜索引擎按普通字符串处理，召回**赛前预告稿**，赛后战报稿未被召回 | 同一问题加「年」即召回 BLG 0:1 MKOI；两次检索结果长度不同（2954 vs 2902 字） |
| 2 | `agent=None`（默认）→ `agent_type="rag"` / `web_enabled=False` → 低分走 `fallback` | 日志 `意图路由 → 兜底闲聊（最高分 0.0013 < 阈值 0.5000）` |

### 19.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/agent/tools.py` | 新增纯函数 `normalize_web_query(query)`（`202610月24号` → `2026年10月24日`，`10月24号` → `10月24日`；月份/日越界原样保留防误改编号）；`web_search` 构造 Tavily payload 前先调用 |
| `src/agent/graph.py` | `agent=None` 且**非离线**时 `agent_type="hybrid"`（先库后网、未命中自动联网）；离线仍 `rag`；`web_enabled` 去掉 `has_agent` 短路 |
| `frontend/src/views/ChatView.vue` | 智能体弹层首项文案「默认（不用智能体）」→「默认 / 先库后网」+ title 说明 |
| `tests/test_agent_tools.py` | 新增 `test_normalize_web_query_date_colloquialism`（规范化 / 越界不误改 / 空串），pytest **136/136** |
| `README.md` / `TodoList.md` / 测试用例说明书 / LLD / 本节 / 经验仓库 | v1.9.2 文档联动 |

### 19.3 接手必读约束

1. **查询规范化在工具内部**：CLI / API / 智能体三条路径共用一个入口，新增联网入口（如 MCP 搜索工具）也要走同一规范化，否则召回偏差会复现。
2. **在线 / 离线口径必须分开**：`agent=None` 在在线按 `hybrid`、离线按 `rag`；改这个三元表达式会同时影响离线演示与 136 条离线用例。
3. **行为变更必须同步前端文案**：用户是通过「默认（不用智能体）」这个名字理解行为的，改后端不改文案会持续制造「没联网」的误解。
4. **联网召回非确定性**：同一查询不同时间召回集可能不同（Tavily 结果随索引更新），排障时先看检索结果长度与是否含目标关键词，再怀疑模型。
5. **`agent_type` 仍是唯一事实来源**（v1.8.4 口径）：`web_enabled = web_search or agent_type in ("web","hybrid")`。

### 19.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**），`GET /api/health` → `{"status":"ok","offline":false}`
- 回归：`pytest tests -q` → **136 passed**；`npm run build` 通过
- 真实联网实测（用**用户原句**）：三入口全部 `route=web` 且均答出 BLG 0:1 MKOI（检索 2857 字，含 BLG / MKOI），三者回答形态明显不同（默认简洁 / 深度推理拆解 / 快速问答要点）

### 19.5 Git 落点

- 三重备份：`backup/v1.9.1` 快照分支 + master 提交推送 + tag **v1.9.2**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链 v1.9.2）/ TodoList（第十二阶段）/ 测试用例说明书 §17 / LLD §1.10.4 内 v1.9.2 小节 / 本节 / 经验仓库

### 19.6 遗留与下一步（可选）

- 「默认」链路联网后，`fallback` 仅在离线或检索异常时出现；如需保留「不联网」入口，建议新增显式选项而非复用默认项。
- 日期规范化为通用规则，暂未覆盖「下周三」「明天」等相对时间表达；如需可扩展为「相对日期 → 绝对日期」（需注入当前日期）。
- 联网结果仍未落 `citations`（沿 v1.9.1 遗留），来源仍靠正文 `[1][2]` 标注。

---

## 20. v1.9.3 接手章节：联网召回质量升级（2026-10-24）

### 20.1 本轮解决的问题

用户反馈**「快速的可以，为什么深度的反而不行了」**：同一 thread 内同一句「英雄联盟202610.24日年S赛瑞士轮LPL的成绩都是什么」——

| 入口 | 修复前 | 修复后 |
|---|---|---|
| 快速问答 | `route=web`，答出 IG / TES / BLG / AL 四队全败及对手 | `route=web`，四队对手齐全 |
| 深度推理 | `route=web`，答「只确认赛程、比分查不到」并**撤回上一轮结论** | `route=web`，四队对手齐全，输出「一句话结论 + 关键要点 + 依据说明」，不再撤回 |

**根因（三条独立原因，全部是「喂进模型的资料不够」）**：

| # | 根因 | 证据 |
|---|---|---|
| 1 | v1.9.2 日期正则只认「月」字，`202610.24日年` 混写漏过规范化 | 规范化前后查询词相同，召回集未变 |
| 2 | `search_depth=basic` + `max_results=5` 只召回赛程前瞻稿 | `basic/5` 全部 content 不含 `0:1`，`answer` 只有对阵表 |
| 3 | content 截断 300 字 + 摘要未标优先级 | `advanced/8` 结果 15537 字，含 `0:1` 的第 6 条在 1927 字处——300 字截断必然丢失 |

### 20.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/agent/tools.py` | `_DATE_FORMS` 扩为四条正则（点/斜杠/短横/年份粘连/尾巴「日号年」）；Tavily `search_depth: basic→advanced`、`max_results: 5→8`；content 截断 `300→1000`；摘要前缀改「【联网搜索摘要（多来源整合）】」 |
| `src/agent/graph.py` | `_WEB_SYSTEM` 新增「【优先级】摘要优先采信、冲突以摘要为准」+「数据口径」（比分/胜负/名次/金额只能照抄，未给写「资料未给出」）；`_REASONING_DIRECTIVE` 第 4 条同步强化 |
| `tests/test_agent_tools.py` | 新增 `test_normalize_web_query_mixed_separators`（用户原句 + 9 组形态），pytest **137/137** |
| `README.md` / `TodoList.md` / 测试用例说明书 / LLD / 本节 / 经验仓库 | v1.9.3 文档联动 |

### 20.3 接手必读约束

1. **先怀疑输入、再怀疑模型**：同路由同模型下「快速能答、深度不能答」，几乎一定是检索资料不同。排查顺序固定为「检索参数（depth / max_results）→ 截断长度 → 提示词」。
2. **摘要字段优先**：Tavily `include_answer=True` 的 `answer` 是多来源整合结果，逐场比分常只出现在这里；条目 content 用于补充细节与出处。改动 `web_search` 格式时必须保留「【联网搜索摘要（多来源整合）】」这个前缀，`_WEB_SYSTEM` 依赖它判断优先级。
3. **数据口径是可执行约束而非礼貌用语**：笼统的「不要编造」压不住模型用赛制推算；必须保留「只能照抄原文 / 未给写『资料未给出』/ 禁止推算」三件套，否则会复现「把赛程表补成四队全败 0:1 再撤回」。
4. **检索成本有上限**：`advanced/8` 会带来更长的结果（本次 15537 字）与更高延迟；不要为了「更全」继续加 `max_results`，超过 8 条噪声递增且 token 成本明显上升。
5. **日期正则顺序敏感**：`_DATE_FORMS` 必须按「先严后宽」排列（完整分隔符 → 年份粘连 → 月字连写 → 年字规范），顺序打乱会出现误吞或漏改；越界（`2026.13.45`）必须原样返回。

### 20.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**），`GET /api/health` → `{"status":"ok","offline":false}`
- 回归：`pytest tests -q` → **137 passed**；`npm run build` 通过
- 实测：同 thread 先快速后深度，两轮均 `route=web` 且四队对手齐全（GEN / HLE / MKOI / KC）

### 20.5 Git 落点

- 三重备份：`backup/v1.9.2` 快照分支 + master 提交推送 + tag **v1.9.3**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链 v1.9.3）/ TodoList（第十三阶段）/ 测试用例说明书 §18 / LLD §1.10.4 内 v1.9.3 小节 / 本节 / 经验仓库

### 20.6 遗留与下一步（可选）

- `advanced` 检索延迟高于 `basic`；若后续接入更多联网场景，建议把 depth / max_results 提为 Config 可配项（需同步 `GET /api/retrieval/defaults` 口径）。
- 联网结果仍未落 `citations`（沿 v1.9.1 / v1.9.2 遗留），来源仍靠正文 `[1][2]` 标注。
- 相对时间表达（「昨天」「下周三」）仍未规范化，如需可注入当前日期做绝对化转换。

## 21. v1.9.4 接手章节：修复覆盖面专项验证 + 数据分析师真实取数（2026-10-24）

### 21.1 本轮解决的问题

v1.9.3 收口后用户要求「测试一下其他的，看修复的是片面还是全面，并测试一下数据分析」。本轮做两件事：

1. **覆盖面验证（20 个跨场景用例）**——换一批问题而非重跑 TC-110：5 种日期写法（点 / 斜杠 / 短横 / 年份粘连混写 / 无年份）× 快速与深度、汇率 / 天气 / 菜谱 / 概念、知识库命中、严格库拒答、闲聊、员工查询、双城对比、纯计算。**结论：v1.9.3 修复覆盖全面成立**，不是只对英雄联盟赛果生效。
2. **数据分析师专项 → 查出唯一真缺陷**——智能体自带的推荐问题「统计一下知识库里各类文档的数量」**没有对应取数工具**（只有时间 / 天气 / 员工 / 联网），必落 `fallback` 并输出通用统计框架，属对用户的空壳承诺。本轮补齐真实取数能力。

另用**同题对照实验**澄清一次误判（见 21.3 第 1 条）。

### 21.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/agent/tools.py` | 新增 `get_doc_stats(group_by)` 工具：读 `doc_meta` 统计文档数与分块数，按 folder / type / status 三维分组；异常与空库降级为可读文本。`_doc_stats_db_path()` 延迟导入 `config.load_config` 避免循环依赖。`_TOOL_PATTERNS["get_doc_stats"]` 三分支正则（主体词+数量词双向 / 维度词+统计词承接多轮追问）。`TOOL_REGISTRY` / `TOOL_CATALOG` 各补一项。`select_tool_by_rule` 补文档统计分支（默认 `group_by=all`） |
| `src/db.py` | 数据分析师 `tools` 补 `get_doc_stats`（三项 → 四项）；种子 `seed_version` 4→5，新增一级迁移分支（**只给预设有 tools 的智能体补清单**，其余仅推版本号） |
| `src/api/tools.py` | local 组改从 `TOOL_CATALOG` 同源下发 `{id, name, desc}`（此前取 `description` 首段，新增工具需改文案才可见） |
| `tests/test_agent_tools.py` | 新增 7 条：意图 2 条、规则选择 1 条、真实取数 1 条（含 `group_by` 过滤与空库降级）、目录同源 1 条、种子 v5 回填 1 条；pytest **144/144** |
| `README.md` / `TodoList.md` / 测试用例说明书 §19 / LLD v1.9.4 小节 / 本节 / 经验仓库 | v1.9.4 文档联动 |

### 21.3 接手必读约束

1. **多入口结果不一致先做同题对照，再判定缺陷**：本轮初测误判「数据分析师有独立缺陷」——问「把简历写作规范里的简历结构整理成表格」时默认走 `web`、严格库走 `refuse`、数据分析师走 `fallback`。但换成普通提问「简历写作规范里对项目经历有什么要求」，**三个入口都能 `kb` 命中**。差异根源是指令型提问（「整理成表格」）与切片的语义相似度天然偏低，各智能体按低分策略分化，属设计口径。**判定缺陷必须用「同一入口 × 普通提问」对照组排除。**
2. **推荐问题必须有对应工具**：智能体自带推荐问题等于对用户的承诺，能力没到位就是空壳。修法是补真实取数工具，不是改文案掩盖。
3. **能力目录与注册表必须同源且可断言**：`TOOL_CATALOG` 与 `TOOL_REGISTRY` 双向一致 + 内置智能体勾选的工具全部可装载，已固化为 `test_tool_catalog_matches_registry`。新增工具时**三处同步**：`@tool` 定义、`TOOL_REGISTRY`、`TOOL_CATALOG`。
4. **种子迁移按「是否预设」分流**：`seed_version` 4→5 的一级只补 `a.get("tools")` 非空的内置智能体，其余仅推版本号——直接覆盖会清空用户给它们自选的工具。前两级（<3 全量重写、<4 仅类型与联网开关）不要动。
5. **统计工具必须走真实数据源**：`get_doc_stats` 读 `doc_meta` 表而非演示常量；且必须保留降级口径（库缺失 / 表空 / `sqlite3.Error` 返回可读提示），工具抛异常会中断对话（FR-026）。
6. **意图正则要防列举型误判**：文档统计要求「主体词 + 数量词同时出现」，故「知识库都收录了哪些文档？」（列举）不触发；只有「文件类型 / 索引状态 / 文件夹 + 统计词」才走宽松分支。

### 21.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**）
- 回归：`pytest tests -q` → **144 passed**
- 实测（数据分析师 id=4）：推荐问题 / 换语序 / 多轮追问（模型自选 `group_by=type`）三条均 `route=tools`，输出真实统计表格（2 篇 / 17 分块）；`GET /api/tools` local 组五项含「文档统计」；`GET /api/agents` 中数据分析师 `tools` 四项、`seed_version=5`

### 21.5 Git 落点

- 三重备份：`backup/v1.9.3` 快照分支 + master 提交推送 + tag **v1.9.4**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链 v1.9.4）/ TodoList（第十四阶段）/ 测试用例说明书 §19 / LLD §1.10.4 内 v1.9.4 小节 + §1.5 工具表 / 本节 / 经验仓库

### 21.6 遗留与下一步（可选）

- **缺 Text2SQL / 数据表工具**：销售额统计、跨表聚合类需求仍只能给模板。若要补，需同时设计 SQL 安全闸（只读、表白名单、行数上限、超时），并注意 `Text2SQL安全闸与预校验四坑` 经验条目已列相关坑。
- `get_doc_stats` 只统计文档数与分块数，不含各类型的分块数拆分（实测模型会如实标注「资料未给出」）；如需可按 type 再聚合一次。
- 建议后续把「智能体推荐问题 ↔ 工具装载」做成启动期校验（推荐问题命中不到任何工具时 WARN 留痕），从机制上防空壳，而不只靠单测。

## 22. v1.9.5 接手章节：Text2SQL 只读查询 + 按类型拆分块数（2026-10-25）

### 22.1 本轮解决的问题

v1.9.4 收口后用户要求「测试一下刚才提到的遗留项：Text2SQL 和按类型拆分块数」。本轮先做**实测判定**，再按用户选择「两项都补」补齐：

1. **Text2SQL 实测（3 题）**——`route=fallback`，输出 1055~1669 字通用 SQL 教程，无任何真实数字。优点是「不编数据」守卫生效，但确实是**真实未实现**，不是隐藏 Bug。
2. **按类型分块数实测（2 题）**——B1 `route=tools` 但只给篇数，分块数写「资料未给出」；B2 追问「那 markdown 文件一共有多少个分块」`route=fallback`（意图正则缺主体词）。同为**真实未实现**。
3. 顺带确认：员工信息是硬编码字典 `_EMPLOYEES`，**不是数据库表**，Text2SQL 查不到员工属预期。

### 22.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/agent/tools.py` | 新增 `query_db(sql)` 只读 SQL 工具，四层安全闸：① `_sqlite_ro_uri()` 以 `mode=ro` URI 连接（写操作引擎级拒绝）；② `_validate_readonly_sql()` 语句白名单（仅单条 SELECT/WITH，禁多语句 / 注释 / DDL / DML / 长度 >2000）；③ `_SQL_ALLOWED_TABLES` 13 张业务表 + `sqlite_master`；④ `_SQL_SENSITIVE` 敏感列脱敏（结果列过滤 + 语句直接引用拦截）。无 LIMIT 自动补 `LIMIT 100`。**校验顺序：先表白名单、后敏感列**（否则 `secret_table` 的文案会错位到「敏感列」）。`get_doc_stats` 三维改双计数桶（篇数 + 分块数）。`_TOOL_PATTERNS["get_doc_stats"]` 补「分块/切片 + 数量词」「markdown/md/docx/pdf/txt/word + 分块」；新增 `_TOOL_PATTERNS["query_db"]`（表里 / 表内 / 张表 / 数据表 / SQL / 记录数）。`TOOL_REGISTRY` / `TOOL_CATALOG` 各补 `query_db` |
| `src/agent/graph.py` | 新增模块级 `_react_with_tools(bound_model, msgs, tool_set, max_rounds=3)`：有界多轮 ReAct，工具结果回填后允许模型继续决策，超限即停；`tools_node` 在线分支改用它，终答为空时给可读兜底文案，并记录调用工具名 |
| `src/db.py` | 数据分析师 `tools` 补 `query_db`（四项 → 五项）；种子 `seed_version` 5→6；`<4` 分支顺带补「预设有 tools」的智能体清单（修复 v1.8.3 跨版本升级漏工具） |
| `src/api/tools.py` | local 组 desc 补「文档统计 / 数据库查询」；工具列表仍从 `TOOL_CATALOG` 同源下发（现 6 项） |
| `tests/test_agent_tools.py` | 新增 13 条：意图 3 条、`get_doc_stats` 双桶断言、SQL 安全闸参数化 5 例、只读执行 1 条、规则降级分块追问 1 条、多轮 ReAct 2 条、种子 v6 + 跨版本 2 条；pytest **157/157** |
| `README.md` / `TodoList.md` / 测试用例说明书 §20 / LLD §1.5 + §1.10.4 / 本节 / 经验仓库 | v1.9.5 文档联动 |

### 22.3 接手必读约束

1. **安全闸顺序不能颠倒**：必须先检查表白名单、再检查敏感列。`_SQL_SENSITIVE` 含 `secret` 等词，若先跑敏感列检查，`secret_table` 会被报成「敏感列」而非「表不在白名单」，测试与用户提示都会误导。
2. **Text2SQL 必须多轮 ReAct**：单轮 ReAct 只能执行一轮工具调用，「先查表清单、再逐表计数」必然断在半截（首轮实测终答停在「第二步：我用 UNION ALL…」）。多轮**必须有上限**（本项目 3 轮），否则模型可能无限索要工具。
3. **只读闸是四层叠加，不是单层**：`mode=ro` 只挡写；语句白名单挡 DDL/多语句/注释；表白名单挡系统表与跨库；敏感列脱敏挡结果泄露。任何一层都不能省。`sqlite_master` 放开是为了让模型能自发现表清单，但它也受语句白名单约束。
4. **自动 LIMIT 100 是防爆而不是分页**：模型没写 LIMIT 时追加；已有 LIMIT 不覆盖。超过 100 行明确告知「已截断」，不要静默截断。
5. **`get_doc_stats` 双计数桶**：folder / type / status 每个分组都要同时给 `docs` 与 `chunks`。只给篇数会让模型如实写「资料未给出」，用户体感仍是能力缺失。
6. **`query_db` 意图正则要带数据库限定词**：「整理成表格」与「表里」只差一字，必须用「表里 / 表内 / 张表 / 数据表 / SQL / 记录数」等词，否则会把普通制表诉求误路由到 SQL。
7. **种子 v6 迁移两处都已补**：`<4` 分支顺带补预设有 tools 的清单（v1.8.3 跨版本升级场景），`<6` 分支只补预设有 tools 的智能体、其余仅推版本号（不覆盖用户自选工具）。

### 22.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**）
- 回归：`pytest tests -q` → **157 passed**（全离线）
- 主库 `app.db`：`seed_version=6`，数据分析师 `tools` 五项；`GET /api/tools` local 组六项
- 实测 7 例（数据分析师 id=4）：qa_record 106 条 / user 角色 4+2 / 13 张表行数清单 / 写操作 `fallback` 不进工具链 / 显式删库被模型只读拒绝 / `.docx 1 篇·1 分块` + `.md 1 篇·16 分块` / 追问 markdown 16 分块

### 22.5 Git 落点

- 三重备份：`backup/v1.9.4` 快照分支 + master 提交推送 + tag **v1.9.5**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- 文档联动：README（版本链 v1.9.5 + 工具调用行）/ TodoList（第十五阶段）/ 测试用例说明书 §20 / LLD §1.5 工具表 + §1.10.4 v1.9.5 小节 / 本节 / 经验仓库 Text2SQL 条目补充

### 22.6 遗留与下一步（可选）

- **`checkpoints` / `writes` 两张 LangGraph 内部表仍未开放**：实测模型会如实写「资料未给出」；如需开放，应只暴露行数计数（文案字段可能含完整对话与工具回填内容，直接输出会绕过脱敏）。
- **仅支持 SQLite 单库**：`query_db` 固定读 `config.db_path_abs`，不跨库 / 不连 MySQL。若后续接 MySQL，需另设连接串白名单与超时控制，不能复用 `mode=ro` URI 方案。
- **无查询超时**：当前只靠「单条 SELECT + 自动 LIMIT 100 + 2000 字符」控成本，若后续开放复杂聚合，建议补 `sqlite3` progress handler 或线程超时。
- 建议后续把「智能体推荐问题 ↔ 工具装载」做成启动期校验（推荐问题命中不到任何工具时 WARN 留痕），从机制上防空壳。

## 23. v1.9.6 接手章节：检索召回宽度修正 + 文档统计口径对齐（2026-10-25）

### 23.1 本轮解决的问题

v1.9.5 收口后用户要求「先不提交，继续测试其他功能」。回归扫描用知识库真实题目作对照，挖出两处**真实缺陷**（非环境问题、非设计口径），用户选择「修检索召回参数 + 修文档统计口径」：

1. **召回固定截断（答案缺章漏节）**——「简历写作规范里推荐的简历结构是什么？」只答出第 6、7 部分，score 0.8087；同题在深度推理下直接 `web` 回落「资料未给出」。定位：`hybrid_retrieve` 把 RRF 融合结果**硬编码取前 10**，而正确切片在向量通道排第 10、融合后排第 18（`rrf_k=60` 下双通道名次差异被放大），根本没进重排。
2. **文档统计口径漂移**——数据分析师答「2 篇 / 17 分块」，实际 `/api/spaces` 是 4 篇 / 28 分块。根因：`get_doc_stats` 只读 `doc_meta`，而 CLI 入库（`main.py`）不写该表；把 `AI产品知识库.md` 经 API 重新入库后数字变 3/27，进一步坐实。

### 23.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/config.py` | `hybrid_candidate_k` 默认 **8 → 16**（单通道召回数，RRF 融合后取 2 倍进重排） |
| `src/retrieval/hybrid.py` | 新增 `RERANK_CANDIDATE_FACTOR = 2`，融合后切片改为 `[:cfg.hybrid_candidate_k * RERANK_CANDIDATE_FACTOR]`，删除硬编码 `[:10]`；注释留痕实测现象（结构题只答 6/7 部分） |
| `src/agent/tools.py` | 拆出 `_merge_doc_rows(sources, metas)` 纯函数 + `_doc_stats_rows()`：**以向量库 `list_sources` 为主表**，`doc_meta` 仅补 `status` / `folder_id`（缺失回退 `indexed` / `None`）；`get_doc_stats` 循环体字段 `chunk_count` → `chunks` |
| `src/api/chat.py` | `_INT_RANGES["hybrid_candidate_k"]` **4–16 → 4–32** |
| `tests/test_agent_tools.py` | `test_doc_stats_reads_doc_meta` 重写为 `test_doc_stats_reads_vector_sources`（patch `_doc_stats_rows`，避免打到真实 Chroma）；新增 `test_doc_stats_counts_cli_docs_without_meta`（无 `doc_meta` 的 CLI 文档仍计入、状态回退 `indexed`） |
| `tests/test_api.py` | `/api/retrieval/defaults` 范围断言改 `[4, 32]` |
| `README.md` / `TodoList.md` / LLD §1.5 + §1.10.6 / 接口设计说明书 / 测试用例说明书 §21 / 本节 / 经验仓库 | v1.9.6 文档联动 |

### 23.3 接手必读约束

1. **进重排的候选上限必须 ≥ 单通道召回数**：固定 10 会在「向量排第 10、BM25 未中」这类单通道命中场景直接丢块。当前口径是「双通道各 `k` 条 → RRF → 取 `2k`」，改动时三处必须同步：`config.py` 默认值、`hybrid.py` 的 `RERANK_CANDIDATE_FACTOR`、`api/chat.py` 的 `_INT_RANGES` 上限（否则前端调到 32 会被 400 拦）。
2. **文档统计口径以向量库为准**：`doc_meta` 只是**索引元数据补充表**，CLI 入库 / 旧版本入库都可能没有行。任何「知识库有多少文档 / 多少分块」的口径都必须先 `list_sources`，再合并 `doc_meta`，才能与 `/api/docs`、`/api/spaces` 对齐。
3. **`get_doc_stats` 测试不要 patch DB 路径**：旧测试 patch `_doc_stats_db_path` 的前提是「只读 SQLite」；改实现后会打通真实 Chroma，导致测试变慢且受本地库状态影响。应 patch `_doc_stats_rows` 或用 `_merge_doc_rows` 做纯函数单测。
4. **参数面板默认值仍与 Config 同源**：`GET /api/retrieval/defaults` 直接读 `Config`，本轮只改了默认值与上限，没有新增前端硬编码。

### 23.4 当前运行与验证

- 后端：`uvicorn src.api.app:app --host 127.0.0.1 --port 8000`（**不带 `--reload`**，工具宿主后台任务会被 WatchFiles 重载事件杀掉）
- 回归：`pytest tests -q` → **158 passed**（全离线）
- 实测 8 例：结构题 **0.9214**（1–7 完整，引用 4）/ 同题严格库 0.9214（含占比）/ 对照题 `web`→**`kb` 0.9584** / 统计 **4 篇 28 分块** / 严格库「今天天气」仍 `refuse` / 数据分析师「现在几点」`tools` / 「你好」`casual` / `/api/tools` 六项齐全 / `/api/retrieval/defaults` 候选 16、范围 `[4,32]`

### 23.5 Git 落点

**v1.9.6 与 v1.9.7 合并为一次发布提交**：master `7f740ea`「v1.9.7: 会话明细归属校验 + 文档归类目标校验（并入 v1.9.6 检索召回与统计口径修复）」，共 15 files / +479 / −50。两版改动交织在同一批文件（README、TodoList、test_api.py、LLD 等），无法按版本干净拆分，故 **v1.9.6 不单独建 tag**，统一打 `v1.9.7` 标签。上一版本快照分支 `backup/v1.9.5` 指向 `3b50392`，master 与快照分支均已推送 Gitee。

### 23.6 遗留与下一步

- ~~**TAVILY_API_KEY 仍缺**~~ → **v1.9.7 已解决**：用户提供 key 后写入项目根 `.env`（已被 `.gitignore` 排除），重启后端生效，联网实测通过（见 §24.4）。
- **内置推荐问题空壳（未修）**：快速问答的「知识库都收录了哪些文档？」「帮我概括一下核心制度」加宽候选后仍拒答/无法兑现；「公司年假有几天？」「报销流程是什么样的」需联网但 key 缺失。属 v1.9.4 已记录的「推荐问题 ↔ 工具装载」机制缺陷延伸。
- **附件采信对措辞敏感**：「附件里的咖啡机第一步」拒答，「根据我上传的附件内容…」正常，后续可统一附件在场时的分类置信度。
- **无效 `mention_sources` 静默转联网**：传一个不存在的文件名时未返回 400，而是过滤为空后转 `web`，建议改为显式 400 或提示「引用文档不存在」。
- 用户原意「继续测试其他功能」尚未走完：会话历史 / 长期记忆 / 文件夹 / Wiki / 产物 / 任务中心等模块待覆盖。
  → **v1.9.7 已走完**（见 §24），并顺带修掉两处鉴权/约束缺陷、补齐 Tavily 联网验证。

## 24. v1.9.7 接手章节：会话明细归属校验 + 文档归类目标校验（2026-10-25）

### 24.1 本轮解决的问题

延续「先不提交，继续测试其他功能」。在回归**会话历史 / 长期记忆 / 文件夹 / Wiki / 产物 / 空间 / 任务中心 / 附件 / 联网**时，对鉴权边界做越权探针，挖出两处**数据层约束缺失**（路由层有鉴权，数据层没兜住），用户选择「修会话越权 + 修文件夹校验」：

1. **会话明细 IDOR**——`GET /api/sessions/{id}/history` 只按 `session_id` 查 `qa_record`，不校验归属；employee 拿到/猜到 admin 的 `thread_id` 即可读出完整问答原文（修复前实测 200 + 原文）。列表接口 `GET /api/sessions` 已按 `user_id` 过滤，故问题只在明细侧。
2. **文档归类可写悬空引用**——`POST /api/docs/move` 接受任意 `folder_id`，传 `999999` 修复前 200 落库；前端匹配不到文件夹显示「未归类」，但 `doc_meta.folder_id` 已脏，后续按文件夹统计/筛选口径失真。

### 24.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/db.py` | 新增 `get_session_user(db_path, session_id) -> int \| None`（会话归属，不存在返回 None）；新增 `folder_exists(db_path, folder_id) -> bool`（目标文件夹存在性） |
| `src/api/sessions.py` | history 前置归属校验：`owner is None` 或（`role != "admin"` 且 `owner != user["id"]`）→ 404「会话不存在或无问答记录」（不泄露存在性）；admin 保留全量 |
| `src/api/docs.py` | `move_doc` 前置校验：`folder_id` 非空且 `folder_exists` 为假 → **400「目标文件夹不存在」**；`folder_id=None`（移出）不受影响 |
| `tests/test_api.py` | `TestSessions.test_list_and_history` 扩充（注册 peer 读 admin 会话 → 404；admin 读自己 → 200）；`TestKBManage.test_folder_crud_and_admin_gate` 扩充（先 `upsert_doc_meta(chunk_count=1)`，move 999999 → 400，move 真实 fid → 200，删文件夹后 `folder_id=None`） |
| `.env`（本地新建，**不入 Git**） | 写入用户提供的 `TAVILY_API_KEY`，联网链路启用 |
| `README.md` / `TodoList.md` / LLD §1.10.6 / 接口设计说明书 §8.1+§8.3 / 测试用例说明书 §22 / 本节 / 经验仓库 | v1.9.7 文档联动 |

### 24.3 接手必读约束

1. **权限校验要下沉到 db 层函数**：`get_session_user` / `folder_exists` 是可复用原语；新增「按 id 取明细」的接口必须先取归属再判权，禁止只按主键查。
2. **越权统一 404，不用 403**：与 `_visible_source_or_404` 同口径——不区分「不存在」与「无权限」，防止通过状态码差异探测资源存在性。
3. **外键列写入前必须校验目标存在**：SQLite 默认不启用 `PRAGMA foreign_keys`，`REFERENCES` 仅是声明；任何可写 `folder_id` / `user_id` 等引用列的入口都要显式 `*_exists` 校验。
4. **`.env` 已存在且被忽略**：`.gitignore` 第 13–15 行（`.env` / `.env.*` / `!.env.example`）；换机器需重建 `.env` 并**重启后端**（环境变量仅启动时读取），`GET /api/models` 的 `key_configured` 可核对。
5. **测试夹具补元数据**：move 依赖 `doc_meta` 行存在，纯向量库文档（CLI 入库）没有该行；用例需先 `upsert_doc_meta`，否则误报 404。

### 24.4 当前运行与验证

- 后端：`uvicorn src.api.app:app --host 127.0.0.1 --port 8000`（**不带 `--reload`**）；前端 `http://127.0.0.1:5173`（改版后需 Ctrl+F5）
- 回归：`pytest tests -q` → **158 passed**（全离线；无新增条数，扩充既有用例）
- 实测：demo 读 admin 会话 → **404** / admin 读同会话 200 / move 999999 → **400** 且库中 `folder_id=None` / move 真实文件夹 200 / 深度推理「今天上海天气」→ **`route=web`**（Tavily 真实检索，带 [1][5] 引用）/ 快速问答「最近 AI 行业新闻」→ **`route=tools`** / 会话多轮、记忆确认编辑删除、Wiki 生成 1796 字与删除、附件上传与非法 id 400、空间 4 篇 28 块、任务中心 13 条 done、`/api/tasks` demo 403 全部正常

### 24.5 Git 落点

**已提交并推送**：

- master 提交 `7f740ea`（15 files / +479 / −50），含 v1.9.6 + v1.9.7 全部代码、测试与文档改动
- 快照分支 `backup/v1.9.5` → `3b50392`（v1.9.5 发布点），已推送
- 版本 tag **`v1.9.7`**（v1.9.6 未单独 tag，原因见 §23.5）
- 提交身份 `git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- `docs/设计-design/登录页美化-design/登录页美化.design` 及其 `assets/` 按用户此前要求**仍留在工作区未提交**，需单独处理

### 24.6 遗留与下一步

- **附件措辞遗留（未修，用户选择仅记录）**：附件能正确作答，但模型在回答里声明「内容并非来自附件」——附件伪造成 Document 后与知识库引用共用编号体系，提示词未区分来源；后续可在 `format_docs` 为附件段加「（用户附件）」标记并同步引用卡标签。
- **内置推荐问题空壳（未修）**：「知识库都收录了哪些文档？」「帮我概括一下核心制度」仍不可兑现；「公司年假 / 报销流程」现在 Tavily 可用，需复测。
- **无效 `mention_sources` 静默转联网**：传不存在的文件名未 400，而是过滤为空后转 `web`，建议显式 400 或提示「引用文档不存在」。
- **`checkpoints` / `writes` 不在 SQL 白名单**：LangGraph 内部表含序列化状态，默认不开放，属设计取舍。




## 25. v1.9.8 接手章节：无效 @ 引用显式 400 + 附件来源标注（2026-10-25）

### 25.1 本轮解决的问题

按 §24.6 遗留清单继续开发，落地两项遗留修复 + 一项配套缺口：

1. **无效 `mention_sources` 静默转联网（v1.9.6 记录、v1.9.7 复确认）**——传不存在的文件名时静默过滤、交集空后默认（hybrid）链路转 `web` 联网，与「只依据 @ 文档回答」的显式意图相悖。
2. **附件措辞（v1.9.7 用户选择仅记录，本轮转正修复）**——附件伪文档与知识库切片共用编号体系、提示词未区分来源，模型答对附件内容却声明「内容并非来自附件」。
3. **附带发现：`chatStream` 错误悬空（既有前端缺口）**——fire-and-forget async 体内 throw（含既有 400：智能体停用 / 附件过期 / 参数非法 / 本轮新增 mention 400）从未被接住 = 未处理 rejection + `streaming` 永远停在「生成中」、无任何错误提示。

### 25.2 本轮改动

| 文件 | 改动 |
|---|---|
| `src/api/chat.py` | 新增 `_validate_mentions(cfg, user, mentions)`：向量库 `list_sources`（权威口径）+ `auth.visible_sources` 双重校验，不存在 / 不可见一律 **400「引用文档不存在或不可见」**（统一文案不回显具体 source，防探测；仅 mentions 非空时才读向量库，常规请求零开销）；chat 端点在 `build_graph` 前调用 |
| `src/qa/prompt.py` | 新增常量 `ATTACHMENT_SECTION = "用户附件"`；`format_docs` 对附件片段输出 `[n] （用户附件）内容`；`build_prompt` 新增第 5 参 `has_attachment=False`——True 时追加来源辨析条款，**附加条款改为 extras 列表从 5 起动态连续编号**（原「5. 记忆 / 6. 智能体设定」写死序号废除） |
| `src/guard/citation.py` | `citation_details` 每条新增 `attachment: bool`（section 等于 `ATTACHMENT_SECTION`；函数内惰性导入避免环） |
| `src/agent/graph.py` | 附件伪文档 metadata `section` 改用 `ATTACHMENT_SECTION` 常量（原字面量废除）；`kb_node` 调 `build_prompt` 传入 `has_attachment=bool(attachment_docs)` |
| `frontend/src/api/chat.ts` | `Citation` 接口新增 `attachment?: boolean`；`chatStream` 新增第 7 参 `onError?: (message: string) => void`——**非 2xx 与流中异常改为回调上抛并终止，不再 throw**（fire-and-forget async 体内 throw 无人接）；`Citation` |
| `frontend/src/views/ChatView.vue` | `groupCites` 透传 attachment 标记（组内任一引用为附件即整卡标记）；引用卡文件名旁渲染蓝色「用户附件」徽标 `.mar-att`；接入 `onError`（复位 streaming/stages + `ElMessage.error` 弹后端文案） |
| `tests/test_api.py` | `test_mention_overreach_filtered` **改写**为 `test_mention_invalid_rejected`（不存在 / `remove_visibility` 越权 / 合法混提三分类 400 + admin 分支）；新增 `test_mention_valid_unchanged`（防误伤）、`test_attachment_marked_in_prompt`（纯函数）、`test_citation_details_attachment_flag`（纯函数） |
| `README.md` / `TodoList.md` / 测试用例说明书 §23 / LLD §1.10.4 / 接口设计说明书 §8.1+§8.2 / 本节 / 经验仓库 | v1.9.8 文档联动 |

### 25.3 接手必读约束

1. **mention 校验口径是「存在 + 可见」双闸、统一文案**：新增类似「按 source 引用」的入参必须复用 `_validate_mentions`（或同构校验），文案不得区分「不存在」与「越权」、不得回显具体失败 source——与 v1.9.7「越权统一 404」同口径，防存在性探测。
2. **`ATTACHMENT_SECTION` 是附件身份的唯一事实来源**：附件伪文档 metadata、资料编号前缀、引用明细布尔、提示词条款四处共用；新增消费附件来源的代码一律 import 该常量，禁止再写字面量。
3. **`build_prompt` 附加条款用 extras 动态编号**：新增条款（记忆 / 智能体设定 / 附件之后）追加进 extras 列表即可，编号自动连续——不要再写死「5.」「6.」。
4. **fire-and-forget async 函数的错误必须经回调上抛**：`chatStream` 形如 `void (async () => …)()`，调用方拿不到 Promise，体内 throw = 未处理 rejection + UI 状态机不恢复。同类「异步消费型」函数新增时一律提供 onError 回调，不得依赖调用方 catch。
5. ** OfflineChatModel 摘录兼容附件标记**：`_SNIPPET` 正则取 `[n] ` 后全文，附件片段带「（用户附件）」前缀会进入摘录正文——既有断言「Phoenix in answer」不受影响，但新增离线附件用例时注意前缀会出现。

### 25.4 当前运行与验证

- 后端：`uvicorn api.app:app --host 127.0.0.1 --port 8000`（cwd = `src`，**不带 `--reload`**），`GET /api/health` → `{"status":"ok","offline":false}`
- 回归：`pytest tests -q` → **161 passed**（158 基线 + 3 新增）；`npm run build` 通过（vue-tsc 0 错误）
- 在线实测：无效 mention 400 / 附件回答声明「来自您上传的附件」+ citations `attachment=True` / 浏览器 E2E 引用卡「用户附件」徽标（DataTransfer 注入附件实测，截图确认）/ 「公司年假有几天？」「报销流程是什么样的？」`route=web` 真实作答（v1.9.6 遗留「空壳推荐问题」随 Tavily key 就位兑现）

### 25.5 Git 落点

- 三重备份：`backup/v1.9.7` 快照分支 + master 提交推送 + tag **v1.9.8**
- 提交身份固定：`git -c user.name="纸鹞石" -c user.email="942740052@qq.com"`
- `docs/设计-design/登录页美化-design/` 仍按用户此前要求留在工作区未提交

### 25.6 遗留与下一步

- **会话管理 Web 端无入口（本轮核实，未修）**：`PATCH/DELETE /api/sessions/{id}`、置顶接口不存在（实测 405），`db.rename_session` / `delete_session` / `set_session_pinned` 为 CLI 时代遗留无调用方；`SessionsView.vue` 也无对应按钮——v0.6.0 Streamlit 时代的会话管理（重命名/删除/置顶）**未随 Vue SPA 迁移**。如需补齐：三个路由 + SessionsView 操作列 + 测试。
- **内置推荐问题「知识库都收录了哪些文档？」仍空壳**：列举型提问无对应工具（`get_doc_stats` 是统计口径，非列举）；「帮我概括一下核心制度」依赖知识库内容覆盖。可选补 `list_docs` 工具或把推荐问题改为与能力匹配的问法（注意 v1.9.4 约束：修法是补真实工具，不是改文案掩盖）。
- **无效 `mention_sources` 已修**（本轮）；`checkpoints` / `writes` 不在 SQL 白名单维持设计取舍。
- **附件与知识库低分片段同轮编号**：附件在场时检索低分片段也进编号资料（本轮实测同轮 5 条引用里 4 条是低分知识库片段）——可考虑附件在场时收紧知识库片段数量，让来源更聚焦。


---

## 26. v1.9.9 + v1.10.0 接手章节：附件低分噪声丢弃 + 复刻 WeKnora 三期（2026-10-25）

### 26.1 v1.9.9（小版本，已提交 tag v1.9.9）

用户实测发现附件提问的引用来源卡混入 4 条无关知识库来源（最高分 0.0002 << 阈值 0.50）。修复口径「**显式圈定保留，隐式噪声丢弃**」：`graph.py` 附件分支强制 kb 作答时 `context: []`（丢弃低分噪声）；@ 限定在场保留（v1.8.1 口径）。pytest 162/162。**§25.6 末条遗留随之闭环**。

### 26.2 v1.10.0：复刻 WeKnora 三期（对话体验增强）

**前置调研**：用 REA 工具链取证本机 WeKnora 桌面版 0.8.3（Electron 壳 + Go 后端 + Vue Web UI；28 条路由 / ~120 API 端点 / 51 个 SQLite 迁移 / agent_type_presets），产出《WeKnora复刻路线-roadmap.md》——**后续「对齐 WeKnora」迭代先读它**（v1.11 建议：切分预览 / 切片问题生成 / 文档摘要标签 / 智能体类型预设；v1.12 建议：自动化任务 / 收藏 / 通知 / 推荐问题生成）。

**四项能力**：

| 能力 | 对齐 WeKnora | 要点 |
|---|---|---|
| 会话标题自动生成 | `generate_session_title` | `_auto_title`（4–10 字意图标题 + 清洗）；首轮 SSE 终态后触发；`event: meta` 下发；离线/失败静默保持截断口径 |
| 消息用量统计 | `message_usage`（迁移 v12） | `message_usage` 表（token 未上报存 NULL 不伪造 0）+ `GET /api/usage/summary`（本人 / admin `all=true`）+ 管理总览用量卡 |
| 会话分叉 | `session_fork`（迁移 v18/19） | `POST /api/sessions/{id}/fork` 复制前 N 轮 qa_record（归属=分叉者）；**上下文播种**见 26.3 |
| 问答内容搜索 | `messages/search` | `GET /api/sessions/search?q=`（LIKE 双通道 / 80 字摘要 / 空 400 / 本人隔离）；会话页回车出结果卡 |

### 26.3 接手必读约束

1. **分叉上下文 = 续聊时检测播种，不是 fork 时预写**：检查点与 thread_id 绑定无法跨 thread 复制；chat 链路每次检测「检查点 messages 空 + qa_record 有轮次」→ 图输入 `messages`（`add_messages` reducer）播种。**新增任何「无检查点但 qa_record 有历史」的入口自动获得该语义**，不要另造机制。播种失败只 WARN（退化无上下文续聊）。
2. **token 三列 NULL 口径**：上游 `usage_metadata` 未上报时存 NULL；聚合 `with_tokens` 区分——**不要把 NULL 改成 0**（实测 DeepSeek 流式只可靠上报 total_tokens）。
3. **meta 事件纯增益**：`_auto_title` 任一环节失败不触发 meta；前端不依赖它（侧栏刷新即见）。新增 SSE 事件类型时同步 `chat.ts` 分发与接口设计说明书 §8.2。
4. **`GET /api/sessions/search` 在 `/{session_id}/history` 之前注册**（FastAPI 按声明顺序匹配，虽然路径形状不冲突，保持顺序防御）。
5. **`get_history` 返回新增 `turn_id`**（qa_record.id）：前端/分叉按轮定位用——消费历史时不要假设字段集固定。
6. **管理总览用量卡传 `all=true`**：admin 缺省是本人口径；employee 传 `all` 一律 403（RBAC）。

### 26.4 当前运行与验证

- pytest **179/179** 全绿（162 基线 + 17 新增 `test_weknora_v110.py`）；`npm run build` 通过
- 在线 E2E：标题「公司年假天数」生成 ✅ / DeepSeek 4475 token 落库 ✅ / 分叉复制 + 播种续聊模型复述分叉前问题 ✅ / 搜索命中 + 空词 400 ✅（E2E 会话已清理）

### 26.5 Git 落点

- v1.9.9：`backup/v1.9.8` 分支 + tag **v1.9.9**（3ee4426，本地提交；**推送待用户执行**）
- v1.10.0：master 提交 + tag **v1.10.0**（本地；**推送待用户执行**）
- `docs/设计-design/登录页美化-design/` 仍按用户此前要求留在工作区未提交

### 26.6 遗留与下一步

- **会话管理 Web 端无入口**（§25.6 遗留，未修）：重命名/删除/置顶仍无路由与前端入口。
- **列举型推荐问题仍空壳**（§25.6 遗留，未修）。
- **用量观测口径**：`prompt/completion_tokens` 部分上游只报 total——如需细分，需在请求侧带 `stream_options.include_usage` 或切换聚合口径（见测试用例说明书 §24.3）。
- **分叉不随带的临时态**：附件临时态（进程内存）/ Wiki 引用不随分叉复制（roadmap v1.11 建议范畴）。


---

## 27. v1.11.0 接手章节：复刻 WeKnora 四期——检索与入库增强（2026-10-25）

### 27.1 本轮四能力（签名级依据 LLD §1.10.4 v1.11.0 小节）

| 能力 | 对齐 WeKnora | 要点 |
|---|---|---|
| 切分预览 | `chunker/preview` | `POST /api/docs/preview-split`（不入库不向量化）+ 文档管理页「预览切分」对话框 |
| 切片问题生成增强召回 | `generate_questions` | 新模块 `document/enrich.py`：入库时逐切片生成 3 问题 → 「原文+问题」联合向量化（存储 content 保持原文，**检索内核零改动**）；`chunk.questions` 落库 + 切片抽屉展示；编辑置 NULL；失败整批降级普通嵌入 |
| 文档自动摘要与标签 | `knowledge_profiles` / `auto_tag` | `doc_meta.summary/tags` + 入库后台 `_enrich_doc_meta` + `POST /api/docs/{source}/refresh-meta` 再生 + 列表/详情/空间详情展示 |
| 智能体类型预设 | `agent_type_presets` | `AGENT_TYPE_PRESETS`（5 预设）+ `GET /api/agents/type-presets` + 创建态「从预设开始」播种（config 键 ⊆ `_CONFIG_KEYS` 测试防漂移）；kb_filter 不适配单 collection 架构由 bindings 承担 |

### 27.2 接手必读约束

1. **检索内核零改动是本批红线**：问题增强只作用于「入库时嵌入的文本」（`augmented_vectors` 预计算 → `add_documents(embeddings=)` 原生 upsert），`hybrid_retrieve` / rerank / 阈值一字未动——改检索路径前先跑评测对照。
2. **langchain-chroma 不支持 `embeddings` 透传**：`Chroma.from_documents(..., embeddings=)` 报 `TypeError`（kwargs 被转给 `__init__`）——预计算向量必须走 `collection._collection.upsert(ids, embeddings, documents, metadatas)`。
3. **所有入库端点必须 `init_db` 幂等兜底**：upload / reindex / doc_chunks / refresh-meta / `_enrich_doc_meta` / 空间上传——离线测试库是新建全列库，真实 app.db 是老 schema，缺 init_db 会在真实库 `OperationalError: no column named questions`（本轮实测踩坑）。新增表列时同查所有访问入口。
4. **问题生成整批降级**：任一切片失败 → 整批 None 回落普通嵌入（半增强向量空间不一致，比不增强更不可控）；任务 stage 记录 `questions.enhanced` 便于观测。
5. **切片编辑（PUT /api/chunks/{id}）后 questions 置 NULL**：内容已变旧问题失效；重索引重新生成。
6. **预设只播种表单**：`AGENT_TYPE_PRESETS.config` 键新增时必须同步测试 `test_presets_shape_and_key_whitelist` 的 `_CONFIG_KEYS` 白名单断言（防漂移红灯）。
7. **入库增强三开关**（`config.py`，JSON 可覆盖）：`chunk_questions`（默认 True）/ `chunk_question_count`（3，1–5）/ `doc_meta_enrich`（True）——离线一律跳过。

### 27.3 当前运行与验证

- pytest **192/192** 全绿（179 + 13 新增 `test_weknora_v111.py`）；`npm run build` 通过
- 在线 E2E：预览 10 块 ✅ / 上传 3 块每片 3 问题 ✅ / 摘要+5 标签 ✅ / **召回增强实证**：「哪种深海鱼靠细菌发光？」原文无此措辞仍 `route=kb` 命中 ✅（E2E 文档与会话已清理）

### 27.4 Git 落点

- v1.10.0：`backup/v1.9.9` 分支 + tag **v1.10.0**（e6b7617）
- v1.11.0：master 提交 + tag **v1.11.0** + `backup/v1.10.0` 快照（本地；**推送待用户执行**）
- `docs/设计-design/登录页美化-design/` 仍按用户此前要求留在工作区未提交

### 27.5 遗留与下一步

- **会话管理 Web 端无入口**（§25.6 遗留，未修）。
- **列举型推荐问题仍空壳**（§25.6 遗留，未修）。
- **存量文档未获问题增强**：增强只对新入库/重索引文档生效——如需全量增强，管理端批量重索引即可（注意产生逐切片 LLM 调用成本）。
- **问题生成为逐切片串行 LLM 调用**：大文档入库变慢（后台任务可承受）；如需提速可改并发或批量 prompt（roadmap v1.12 建议）。
- **下一批 v1.12（roadmap）**：自动化任务 / 收藏 / 通知 / 推荐问题生成 / 队列运行时观测。


---

## 28. v1.12.0 接手章节：复刻 WeKnora 五期——平台能力与对话闭环（2026-10-25）

### 28.1 本轮四能力（签名级依据 LLD §1.10.4 v1.12.0 小节）

| 能力 | 对齐 WeKnora | 要点 |
|---|---|---|
| 自动化任务 | automations（迁移 v45–50） | `automation`/`automation_run` 两表 + `automation/scheduler.py`（调度数学纯函数 + run_one 复用对话内核 + 守护线程 60s 轮询）；`/api/automations` 六端点 + AutomationsView 管理页；**产物即普通会话** |
| 通知中心 | notifications | `notification` 表逐用户落行 + 三端点 + 生产方（自动化 + 入库任务收口）+ 铃铛角标/下拉面板 |
| 会话收藏 | user/favorites | `favorite` 表 UNIQUE 幂等 + 三端点 + 会话列表星标/「只看收藏」 |
| 追问推荐 | message_suggestion_sets（精简） | SSE `event: suggest` 瞬时事件（3 个自包含追问，不落库）+ 前端 chips 点击即问 |

**roadmap 缩减**：「队列运行时观测」由 v1.7 任务中心（stages 时间线）+ 本批任务失败通知覆盖，不再单独建页。

### 28.2 接手必读约束

1. **调度器单 worker 口径**：`app.py` lifespan 启动守护线程（离线 / `automations_enabled=False` 不启动）——多 uvicorn worker 会重复调度；部署保持单 worker 或改分布式锁后再扩。
2. **产物即会话**：自动化运行结果 = 普通会话（thread_id=`auto-{id}-{ts}`，标题 `⏰ 名称 MM-DD HH:MM`）——qa_record/引用/产物/收藏全兼容；**不要**给自动化另造结果存储。
3. **错过窗口不补偿**：错过的 daily 到下一个窗口执行（`is_due` 只判 now ≥ next_run_at）——改补偿逻辑前先想清楚重启风暴。
4. **通知逐用户落行**：不做广播行 + 已读分离；新通知生产方一律 `create_notification(db, user_id, type, title, body)` 逐人写行。
5. **suggest 瞬时事件**：不落库、刷新即失；route ∈ (kb/casual/web/tools/direct) 才发（拒答/兜底无追问价值）；新增 SSE 事件同步 `chat.ts` 分发 + 接口设计说明书 §8.2。
6. **Pydantic 422 vs 业务 400**：`AutomationBody.interval_minutes` 用 `Field(ge=5, le=1440)`——范围违约 422，HH:MM 合法性业务校验才是 400；前端/测试对范围类错误接受 422。
7. **通知生产方挂钩位置**：`docs.py::_notify_admins`（上传/重索引收口逐管理员）与 `scheduler.run_one`（自动化收口给 creator）——新任务类型收口时同样接 `_notify_admins`。
8. **favorite 孤儿清理**：`list_favorites` 先删后列（target 不在 session 表）——收藏列表永远干净；若扩展 target_type 需按类型分别清理。

### 28.3 当前运行与验证

- pytest **204/204** 全绿（192 + 12 新增 `test_weknora_v112.py`）；`npm run build` 通过
- 在线 E2E：自动化真实执行 15.5s route=web 沉淀会话 ✅ / 通知 unread=1 + 置读 ✅ / 收藏 ⏰ 会话 ✅ / suggest 3 个年假追问 ✅ / 调度器线程启动日志 ✅（E2E 数据已清理）

### 28.4 Git 落点

- v1.11.0：`backup/v1.10.0` 分支 + tag **v1.11.0**（d063ef5）
- v1.12.0：master 提交 + tag **v1.12.0** + `backup/v1.11.0` 快照（本地；**推送待用户执行**）
- `docs/设计-design/登录页美化-design/` 仍按用户此前要求留在工作区未提交

### 28.5 遗留与下一步

- **会话管理 Web 端无入口**（§25.6 遗留，未修）；**列举型推荐问题仍空壳**（§25.6 遗留，未修）。
- **suggest 不落库**：刷新会话后追问推荐消失（WeKnora 的 message_suggestion_sets 持久化 + status 是后续增强方向）。
- **自动化执行无用量统计**：run_one 直调图不经 chat SSE 链路，message_usage 无记录（如需观测可在 run_one 里补采集）。
- **daily 计划时区**：按服务器本地时区（Asia/Shanghai）；跨时区部署需显式处理。
- **下一批方向（roadmap 远期）**：智能体协作与共享 / 记忆巩固与向量检索 / 数据分析智能体强化 / Langfuse 可观测；或按用户实测反馈优先。


---

## 29. v1.13.0 接手章节：全量对齐 WeKnora·集成中心一期（2026-10-25）

### 29.1 口径变更（重要）

**用户指示：放弃毕业设计口径限制，全量对齐 WeKnora 桌面版所有功能**（点名「插件、MCP 服务」缺口）。roadmap 已重排：
- **v1.13（本批）**：MCP 服务注册中心 + 联网搜索提供商 ✅
- **v1.14**：数据源集成（Notion/飞书/ima，需外部账号）+ IM 渠道（企业微信/钉钉/飞书机器人）+ MCP OAuth 托管端点
- **v1.15**：沙箱代码执行 + OIDC + 多租户/组织/邀请 + system admin 增强
- **v1.16**：可插拔 vector-stores/storage-backends + image-pipelines（VLM OCR）+ Langfuse + KB 能力面

### 29.2 本批能力（签名级依据 LLD §1.10.4 v1.13.0 小节）

| 能力 | 对齐 WeKnora | 要点 |
|---|---|---|
| MCP 服务注册中心 | mcp-services + 迁移 v22/v34 | `mcp_service` 全局注册表 + **真实连接测试**（MultiServerMCPClient 拉工具清单落库）+ 智能体**引用制**（`{service_id}`，停用即生效）+ env_vars 脱敏 + 被引用拒删 |
| 联网搜索提供商 | web-search-providers | `search_provider` 表（tavily 先行/serpapi·bing 预留）+ **真实连通性测试** + is_default 唯一 + web_search 密钥优先级链（DB 默认行 → env 兜底）+ api_key 永不回显 |
| 集成中心页 | integrations | IntegrationsView 双 Tab（MCP 服务/联网搜索）+ AgentsView MCP 注册表多选 |

### 29.3 接手必读约束

1. **引用制是 MCP 的唯一新形态**：智能体 mcp_servers 两形态并存——`{service_id}`（新，注册表引用）与旧内联（v1.8.2，零迁移兼容）；运行时 **必须先 `expand_mcp_services` 再 `load_mcp_servers`**（graph.py 装载点已 hook，新增装载点同查）。
2. **Pydantic 新线格式字段必须显式声明**：`McpServerBody.service_id` 曾因未声明被静默丢弃——给 Body 模型加字段时同步检查 roundtrip 测试。
3. **连接测试/连通性测试必须真实**：发真实子进程/网络调用并落库（last_status/checked_at）——不要做成 mock 展示。
4. **api_key/env_vars 永不回显**：env_vars 值脱敏 `***`、api_key 只回 key_configured；PATCH 空 = 保留旧值（update_search_provider 已实现该语义）。
5. **DELETE 引用闸**：`count_mcp_service_references` 扫描所有 agent 的 mcp_servers——被引用 400 并提示解绑。
6. **web_search 密钥链**：`_resolve_search_provider()` = DB 默认行 → env TAVILY_API_KEY；测试注入用 monkeypatch `config.load_config`。
7. **新 API 模块 init_db 兜底**：mcp-services/search-providers 的 GET 也 init_db（老库缺新表幂等补齐——v1.11 老库坑的既定纪律）。

### 29.4 当前运行与验证

- pytest **212/212** 全绿（204 + 8 新增）；`npm run build` 通过
- 在线 E2E：MCP 真实连接测试（get_notice）✅ / 智能体多选 + 对话日志「工具装载 1 个」✅ / Tavily 连通性真实通过（密钥服务端注入）✅
- 演示样例保留：「公告查询服务」MCP 服务 + 「Tavily 主账号」提供商（长期配置非垃圾数据）

### 29.5 Git 落点

- v1.12.0：`backup/v1.11.0` 分支 + tag **v1.12.0**（a72e75c）
- v1.13.0：master 提交 + tag **v1.13.0** + `backup/v1.12.0` 快照（本地；**推送待用户执行**）
- `docs/设计-design/登录页美化-design/` 仍按用户此前要求留在工作区未提交

### 29.6 遗留与下一步

- **v1.14（数据源 + IM 渠道）需要外部账号**：Notion/飞书开放平台应用、企业微信/钉钉机器人 webhook——开工前需用户提供或注册。
- **MCP OAuth 托管端点**（mcp-endpoints + tool risk）是 WeKnora 更深的一层：本服务作为 MCP Server 对外暴露工具——架构方向待定（对齐 WeKnora 的 endpoints 表）。
- **suggest 推荐持久化**、**会话管理 Web 入口**、**列举型工具** 等旧遗留不变。
- 服务运行中：`http://localhost:8000`（演示用；生产部署口径不变）。


---

## 30. v1.14.0 接手章节：全量对齐 WeKnora·UI 复刻一期（2026-10-25）

### 30.1 本批内容（签名级依据 LLD §1.10.4 v1.14.0 小节）

**取证方式**（UI 复刻的方法论，后续批次沿用）：
1. **实机运行 WeKnora**：`WeKnora-lite.exe` + env（DB_DRIVER=sqlite / SYSTEM_AES_KEY / JWT_SECRET 等，见 runtime/.env.lite 模板）起 :8080 → 注册账号（DISABLE_REGISTRATION 默认开）→ 逐页截图；
2. **运行时令牌提取**：IAB `playwright.evaluate` 读 computed style（`--td-brand-color` 等真实注入值）；
3. TDesign 静态令牌表（main-*.css :root）。

**落地三件**：① tokens.css 令牌 WeKnora 化（品牌绿 #07c05f 系全站生效 + Element Plus 色阶重算 + #EEE 底/#E7E7E7 描边/系统字体栈）② LoginView 全复刻（绿渐变 + 左品牌区轮播特性卡 + 右白卡；逻辑/API 零改动）③ ChatView 欢迎态 + MainLayout 品牌行对齐。

### 30.2 接手必读约束

1. **复刻基准 = WeKnora 实机截图 + 运行时令牌**，不是目测——改 UI 前先起 WeKnora（§30.1 方法）对照。
2. **WeKnora 实测令牌是权威口径**：品牌绿 `#07c05f`（hover #08dd6e / active #06b04d / 深 #038626 / 浅底 #e9f8ec）——不要再写翡翠绿 #10B981 旧值。
3. **登录页逻辑零改动**：LoginView 仅视觉重写，doLogin/doRegister/校验/remember 全部原样——回归用例不动。
4. **改动面收敛**：ChatView 只动欢迎态样式层（thread 态样式未动）；后续 UI 二期再扩。
5. **WeKnora 本地实例管理**：`WeKnora-lite.exe` 用完可杀（taskkill /PID）；其数据在 `runtime/data/weknora.db`（独立于本项目 app.db）。

### 30.3 当前运行与验证

- pytest **212/212**（纯前端改动后端零变更）；`npm run build` 通过
- 截图对比：登录页/对话欢迎态与 WeKnora 实机同构
- 服务：本项目 :8000 运行中；WeKnora 实机 :8080 运行中（复刻对照用）

### 30.4 Git 落点

- v1.13.0：`backup/v1.12.0` 分支 + tag **v1.13.0**（bdb4b5b）
- v1.14.0：master 提交 + tag **v1.14.0** + `backup/v1.13.0` 快照（本地；**推送待用户执行**）

### 30.5 遗留与下一步

- **UI 复刻二期（v1.15 建议批）**：知识库卡片墙（WeKnora 的 KB 卡片 + 类型徽章）、智能体卡片网格、管理页表格、新手引导流（Onboarding 7 步）、文档型/问答型知识库类型区分。
- **v1.14 原排的数据源/IM 渠道顺延**至 UI 复刻批次之后（仍需外部账号）。
- 旧遗留不变（会话管理入口 / 列举型工具 / suggest 持久化）。


---

## 31. v1.15.0 接手章节：全量对齐 WeKnora·UI 复刻二期（2026-10-25）

### 31.1 本批三件（签名级依据 LLD §1.10.4 v1.15.0 小节）

| 件 | 要点 |
|---|---|
| 知识库页重构 | KbOverviewView 重写：WeKnora 式大标题行（搜索真实过滤/排序三模式真实生效/上传绿钮）+ 文档卡片网格（auto-fill + 图标块 + 两行截断 + meta + 进度条 + hover 上浮）+ WeKnora 式空态（admin/employee 双 CTA） |
| 智能体页 WeKnora 化 | AgentsView 列表区：大标题行 + 搜索 + 「全部/内置/自定义」计数过滤段 + 三列卡片网格 + 空态；配置对话框零改动 |
| Onboarding 引导流 | components/OnboardingGuide.vue：4 步白卡 + 进度点 + 上一步/下一步/跳过；localStorage `zhiku_onboarding_done_v1`；MainLayout 挂载首登弹出 |

### 31.2 接手必读约束

1. **UI 二期仍是纯视觉层**：两个页面的 API 消费/业务逻辑零改动——回归后端用例不受影响；后续改逻辑时保持该分离。
2. **过滤/排序必须真实生效**（agentFilter 计数、sortBy 三模式）——不要做装饰性控件（空壳纪律）。
3. **Onboarding 标记 key 是 `zhiku_onboarding_done_v1`**：引导内容改版时升 v2 让老用户重看；测试走查用 localStorage 清 key。
4. **WeKnora 的 KB 多区配置对话框**（类型 document/faq、索引策略、分块、图谱、存储引擎）是 v1.16 能力面批次——本批未复刻其功能，只复刻了列表/空态视觉。
5. **PageHeader 组件在 KbOverview/AgentsView 已不再使用**（页头 WeKnora 化）——其余页面仍用；若全站统一需 UI 三期。

### 31.3 当前运行与验证

- pytest **212/212**（纯前端零后端变更）；`npm run build` 通过
- 截图：知识库页/智能体页与 WeKnora 实机同构；Onboarding 首登弹出与走完消失实测 ✅
- 服务：本项目 :8000 与 WeKnora 实机 :8080 均运行中

### 31.4 Git 落点

- v1.14.0：`backup/v1.13.0` 分支 + tag **v1.14.0**（32aea92）
- v1.15.0：master 提交 + tag **v1.15.0** + `backup/v1.14.0` 快照（本地；**推送待用户执行**）

### 31.5 遗留与下一步

- **UI 三期（可选）**：管理页表格（文档管理/用户/任务）WeKnora 化、KB 类型（document/faq 后端能力面）、多区 KB 配置对话框、ArtifactsView/ToolboxView 卡片化。
- **v1.16 功能批次**（roadmap）：KB 类型能力面 / 沙箱 / OIDC / 多租户 / 可插拔向量库（部分需外部依赖）。
- 旧遗留不变（会话管理入口 / 列举型工具 / suggest 持久化）。


---

## 32. v1.16.0 接手章节：全量对齐 WeKnora·知识库语义搜索（2026-10-25）

### 32.1 本批内容（签名级依据 LLD §1.10.4 v1.16.0 小节）

补齐 WeKnora `knowledge-search` 独立路由缺口：对知识库切片做**语义检索**（非问答、非问答记录搜索）。

| 层 | 要点 |
|---|---|
| 后端 `api/knowledge.py` | `POST /api/knowledge/search {query, top_k<=20}`：复用 `search_with_score`（检索内核零新增）+ `visible_sources` FR-029 可见性 + `distance_to_similarity` 换算；`GET /hint` 文档计数；**chromadb KeyError 重试兜底** |
| 前端 KnowledgeSearchView | `/knowledge-search` 主导航入口；搜索卡 + 结果卡（来源/节/相似度徽章三档着色 ≥0.8 绿 ≥0.5 橙/全文折叠展开）+ 空库/无结果引导（admin/employee 分叉） |

### 32.2 接手必读约束

1. **可见性口径与问答检索完全一致**：`visible_sources`（admin None / employee 授权列表，空列表恒空不泄露存在性）——修改可见性逻辑时同步检查本端点。
2. **chromadb KeyError 竞争**：同进程首次并发建 PersistentClient 偶发 `KeyError: '<chroma路径>'`（缓存竞争）——knowledge.search 已重试一次兜底；**其他新增 Chroma 入口如遇同错同法处理**，不要改成全局单例（风险更大）。
3. **content 返回切片全文**（非摘要）——前端折叠展示；若加数据量管控先改 top_k 而非截断 content（引用溯源需要全文）。
4. **路由注册在 chat 之后的 `/api/knowledge` 前缀**（app.py v1.16 注释锚点）。

### 32.3 当前运行与验证

- pytest **215/215** 全绿（212 + 3）；`npm run build` 通过
- E2E：「大模型幻觉」命中 10 切片（相似度 58.3%/48.4%…徽章分档）；employee 撤权后结果空 ✅
- 服务：本项目 :8000 / WeKnora 实机 :8080 运行中

### 32.4 Git 落点

- v1.15.0：`backup/v1.14.0` 分支 + tag **v1.15.0**（65f4005）
- v1.16.0：master 提交 + tag **v1.16.0** + `backup/v1.15.0` 快照（本地；**推送待用户执行**）

### 32.5 遗留与下一步

- **v1.17（roadmap）**：KB 类型（document/faq）+ 多区配置对话框 / 沙箱 / OIDC / 多租户 / 可插拔向量库（数据源与 IM 渠道需外部账号）。
- **知识搜索增强（可选）**：BM25 混合通道（当前纯向量）、搜索历史、结果内高亮关键词。
- 旧遗留不变（会话管理入口 / 列举型工具 / suggest 持久化）。


---

## 33. v1.17.0 接手章节：全量对齐 WeKnora·多知识库注册表 + KB 类型（2026-10-25）

### 33.1 架构与能力（签名级依据 LLD §1.10.4 v1.17.0 小节）

**架构决策**：每库独立 Chroma collection + 类型（document/faq）+ 分块参数（chunk_size/overlap per-KB）；检索多库融合（向量逐库归并 + BM25 语料跨库拼接），**重排/拒答阈值内核零改动**；空间授权（doc_visibility 按 source）跨库通用。

| 层 | 要点 |
|---|---|
| db | `knowledge_base` 表（默认种子幂等，存量零迁移）+ `doc_meta.kb_id`（缺失归 1）+ CRUD/删除闸 |
| 检索 | `vector_search_multi`（跨库相似度归并去重）/ `build_hybrid_ctx_multi` / `hybrid_retrieve(collections=)` |
| API | `/api/kbs` CRUD；upload/reindex `Form(kb_id)`；chat `kb_ids`；knowledge/search 跨库+kb_id 过滤 |
| 前端 | KB 卡片行 + 新建对话框（类型 radio+分块）+ 上传目标库下拉 |

### 33.2 接手必读约束（三个实测坑）

1. **FastAPI multipart 表单参数必须 `Form()`**：upload 端点的 `kb_id: int = 0` 收不到 POST data（标量参数默认 query 绑定）——实测静默丢弃、doc_meta.kb_id 落默认库。**任何上传表单新增标量字段一律 `Form(default=...)`**。
2. **多库后 list/detail/delete 必须跨库聚合**：`_list_sources_all(cfg)` 聚合全部启用库；delete 按归属库删向量（`_resolve_collection_name`）——新增消费 list_sources 的入口时改用聚合版，否则只见默认库文档。
3. **build_graph 读注册表前必须 init_db**：老测试临时库不先建表（v1.11 老库坑的多库版）——`list_kbs` 前幂等 init_db。
4. **重排/阈值内核零改动红线**：多库融合只动召回与语料（collections 参数），rerank/RRF/should_refuse 不动——检索调优口径（v1.9.6）不受影响。
5. **单库行为完全兼容**：`kb_ids=None`/未传 collections 时全部走原单库路径（219 存量用例零改动通过）。
6. **删除闸在 API 层**（count_kb_docs >0 → 400）；Chroma 数据不随注册行删除（空库重建同名 collection 即复用）。

### 33.3 当前运行与验证

- pytest **219/219** 全绿（215 + 4 新增）；`npm run build` 通过
- E2E：FAQ 库创建/上传/归属/跨库搜索/**chat kb_ids 限定生效**（答案正是 FAQ 内容）全过
- 演示样例保留：「FAQ 常见问题库」（空库，可续传）；服务 :8000 运行中

### 33.4 Git 落点

- v1.16.0：`backup/v1.15.0` 分支 + tag **v1.16.0**（a244060）
- v1.17.0：master 提交 + tag **v1.17.0** + `backup/v1.16.0` 快照（本地；**推送待用户执行**）

### 33.5 遗留与下一步

- **对话页 @ 弹层 KB 多选**（chat kb_ids 后端已通，前端选择器未接——下批 UI 增强）。
- **智能体 bindings 与 kb_ids 的组合语义**（当前各自独立过滤，取交集行为未定义——需求出现时定）。
- **KB 类型 faq 的差异化行为**（faq_direct_answer_threshold 直答等 WeKnora 参数——类型已落数据面，行为面待做）。
- **多租户/沙箱/OIDC**（v1.18 候选，需外部依赖或大架构变更）。


---

## 34. v1.18.0 接手章节：FAQ 直答 + 对话 KB 选择收尾（2026-10-26）

### 34.1 本批两件（签名级依据 LLD §1.10.4 v1.18.0 小节）

| 件 | 要点 |
|---|---|
| FAQ 优先直答 | config 三字段（对齐 WeKnora faq_priority）+ graph `faq_sources` 预解析（doc_meta.kb_id → kb_type）+ classify_node cosine 加权（×boost 封顶 1.0）重排 + **加权分 ≥ 0.9 直接 route kb 跳过拒答**；rerank 口径不加权 |
| @ 弹层 KB 多选 | 弹层顶部知识库 chips + 输入卡「已限定 N 库」徽标（随会话持续）+ `ChatExtras.kb_ids`；employee 403 隐藏选择区 |

### 34.2 接手必读约束

1. **加权只在 classify_node 节点层**——hybrid_retrieve/rerank/should_refuse 内核零改动（调优口径不受影响）；改 FAQ 行为先读该红线。
2. **rerank 口径不加权**：Cross-Encoder 分已可判（对齐 WeKnora boost 主要作用于召回相似度的语义）；直答判定在两口径下都做（top 是 FAQ 块且分 ≥ 阈值）。
3. **faq_sources 空集零开销**：无 FAQ 库时预解析得空 set，classify 分支短路。
4. **kb_ids 前端随会话持续**（不随发送清空，与 mention 文档单发生效不同）——调整语义时同步「已限定」徽标逻辑。
5. **loadKbOptions 挂载点教训**：弹层相关异步加载挂 toggleMentionPop 主路径（点击按钮），onInputKey（@ 键）也要挂——只挂一处会出现「按钮开有数据、@ 键开没数据」。

### 34.3 当前运行与验证

- pytest **223/223** 全绿（219 + 4）；`npm run build` 通过
- E2E：@ 弹层 KB chips ✅ / 「FAQ 直答（加权分 0.9984 ≥ 0.90）→ kb」日志实证 ✅
- 服务 :8000 运行中

### 34.4 Git 落点

- v1.17.0：`backup/v1.16.0` 分支 + tag **v1.17.0**（b652525）
- v1.18.0：master 提交 + tag **v1.18.0** + `backup/v1.17.0` 快照（本地；**推送待用户执行**）

### 34.5 遗留与下一步

- **WeKnora 复刻主体收官**：核心五域 + 多 KB + FAQ + 集成中心 + UI 全对齐；剩余为外部依赖项（数据源/IM 渠道需账号凭证、沙箱需容器方案、OIDC/多租户为架构级）与可选增强（KB 多区配置对话框其余区 / suggest 持久化 / 会话管理入口 / Langfuse）。
- 旧遗留不变：会话管理 Web 入口 / 列举型工具 / suggest 持久化。


---

## 35. v1.18.1 接手章节：对话细节四件（REA 对照审计）（2026-10-26）

### 35.1 方法与本批（签名级依据 LLD §1.10.4 v1.18.1 小节）

**取证方法**：REA 聚焦 chunk 分析（`analyze-javascript-application --source-path AgentStreamDisplay…`，Evidence `detail-chunks.evidence.json`）+ 全 chunk 关键词扫描（分叉/复制/点赞/思考/工具调用/高亮/定位…）。后续细节审计沿用此法。

| 件 | 要点 |
|---|---|
| 敏感掩码 | `utils/secrets.ts` 展示层打码（前缀令牌/键值对/Bearer/长哈希；前4后2）；renderAnswer 统一；**存储/审计保留原文** |
| 消息操作条 | 复制 / 👍👎（`qa_record.feedback` 列 + `POST /api/sessions/{id}/feedback {question, value}` 按问题文本定位）/ 从这里分叉（fork turns=floor(i/2)+1）/ 重新生成（末条） |
| 工具阶段 | `tools_node → ("tools", None)` 独立 stage；前端第三步动态；**onStage 收 tools 同步置 generate=done**（classify 预发 running 的状态机闭合） |

### 35.2 接手必读约束

1. **反馈按问题文本定位**（final 事件不含 qa_record id）——同会话重复问题会命中首条；若要精确需在 audit 落库后回传 id（改造点已记录）。
2. **掩码只在展示层**：renderAnswer 入口统一走 maskSecrets——新增渲染路径（如导出/分享）自行决定是否掩码；**不要**在存储侧掩码（引用溯源需原文）。
3. **stage 状态机**：classify 无条件预发 generate running——新增作答节点映射独立阶段时，前端必须同步闭合 generate（照 v1.18.1 onStage 桥接写法）。
4. **前端验证前必 rebuild**（assets immutable + hash 变更才生效——E2E 曾被旧构建误导一轮）。
5. LONG_HASH 规则（40+ 位 base62）较激进——若误伤正常长词（如 base64 图片段），收窄阈值在 `utils/secrets.ts` 单点调整。

### 35.3 当前运行与验证

- pytest **228/228** 全绿（223 + 5）；`npm run build` 通过
- E2E：掩码（sk-AbCd…Kl）✅ / 操作条 ✅ / 反馈 API ✅ / tools SSE ✅
- 服务 :8000 运行中

### 35.4 Git 落点

- v1.18.0：`backup/v1.17.0` 分支 + tag **v1.18.0**（5f88b47）
- v1.18.1：master 提交 + tag **v1.18.1** + `backup/v1.18.0` 快照（本地；**推送待用户执行**）

### 35.5 遗留与下一步

- WeKnora 细节面剩余（可选项）：引用 PDF 定位高亮（PdfSourceViewer）、深度思考折叠区（deepThink chunk）、RAG 管线进度细化（RagPipelineProgress）、问题推荐持久化（message_suggestion_sets）、消息级 artifacts 卡。
- 外部依赖项不变（数据源/IM/沙箱/OIDC/多租户）。


---

## 36. v1.18.2 接手章节：引用 UI 复刻（REA 提取语义）（2026-10-26）

### 36.1 本批内容（签名级依据 LLD §1.10.4 v1.18.2 小节）

用户反馈「引用太丑」→ REA 提取 WeKnora embed chunk 引用域文案（引用了 N 个相关资料 / 参考来源 / 片段 / 展开原文·收起原文 / N 个片段）→ 引用区整体重写：汇总行收纳 + 文档卡（图标块/计数/附件徽标）+ 片段级原文（3 行渐隐 + 展开原文切换，按需 `/api/docs/chunk`）+ 逐消息三级折叠态。

### 36.2 接手必读约束

1. **引用 UI 文案与 WeKnora 对齐**：汇总行/展开原文/收起原文/N 个片段——改文案前先对 WeKnora 原文（embed chunk 提取，见 LLD 小节）。
2. **片段原文按需拉取 + 缓存**（chunkTexts 以 `mi:no` 为键）——历史加载/分叉跳转后**必须重置**三级态与缓存（loadHistory 已做），否则串号显示错片段。
3. **旧索引（无 chunk_index）与用户附件降级提示**，不发请求——保持该语义。
4. **IAB E2E 经验**：Playwright click 在本项目页面对 actionability 反复超时（fill 正常）——交互链验证改用 `evaluate` 页面内 `el.click()`（Vue handler 可靠触发）；`dom_cua`/CUA 坐标点击不可靠。
5. **图标按钮必须带 aria-label**（发送钮此前无障碍名为空，测试与读屏双输）——新增图标钮时同查。

### 36.3 当前运行与验证

- pytest **228/228**（纯前端不变）；`npm run build` 通过
- E2E 交互链：汇总行 → 参考来源 + 文档卡（4 个片段）→ 片段原文预览/展开切换 ✅
- 服务 :8000 运行中

### 36.4 Git 落点

- v1.18.1：`backup/v1.18.0` 分支 + tag **v1.18.1**（e1b1ddc）
- v1.18.2：master 提交 + tag **v1.18.2** + `backup/v1.18.1` 快照（本地；**推送待用户执行**）

### 36.5 遗留与下一步

- 引用细节可选项：相似度徽章（WeKnora 片段卡带分数）、「找到 N 个匹配片段来自 M 个文档」检索过程行、引用跳 PDF 高亮（PdfSourceViewer 域）。
- 外部依赖项与旧遗留不变。


---

## 37. v1.18.3 接手章节：会话管理收尾 + 引用细节（2026-10-26）

### 37.1 本批（签名级依据 LLD §1.10.4 v1.18.3 小节）

| 件 | 要点 |
|---|---|
| 会话管理 | `PATCH /{id}/title` / `POST /{id}/pin?pinned=` / `DELETE /{id}`（db v0.6.0 函数复用；归属闸同 history）；SessionsView 置顶（橙态）/重命名（prompt）/删除（红字确认） |
| 引用细节 | 检索过程行「找到 N 个匹配片段，来自 M 个文档」；`citation_details(scored=)` 全链 score（SSE/审计/历史回填）；徽章三档 |

### 37.2 接手必读约束

1. **多步 patch 脚本必须每步独立写盘**：中途断言失败时后续步骤静默丢失（本轮检索行/徽章两步落空，E2E proc:false 才定位）——写完即 io.write 或用 Edit 工具逐处改。
2. **score 映射按 page_content**（同内容多片保最优）——改 chunk 内容（切片编辑）后引用分数不回溯，仅影响新回答。
3. **置顶存 📌 标题前缀**（db v0.6.0 设计）——前端展示统一 `strip_pin` 口径剥前缀，不要在第二处手写剥除逻辑。
4. **删除会话残留 LangGraph checkpoints**（delete_session docstring 说明）——同 id 重建会话复用旧检查点；前端删除后跳转新会话即避开。

### 37.3 当前运行与验证

- pytest **232/232** 全绿（228 + 4）；`npm run build` 通过
- E2E：检索过程行 + 徽章三档（100.0%/52.4%/0.4%/0.1%）+ 历史回填带分 ✅
- 服务 :8000 运行中

### 37.4 Git 落点

- v1.18.2：`backup/v1.18.1` 分支 + tag **v1.18.2**（556d6af）
- v1.18.3：master 提交 + tag **v1.18.3** + `backup/v1.18.2` 快照（本地；**推送待用户执行**）

### 37.5 遗留与下一步

- **本项目对 WeKnora 的免外部依赖复刻全部收官**（v1.10–v1.18.3 十一批）。剩余：外部依赖项（数据源/IM/沙箱/OIDC/多租户）与可选增强（suggest 持久化 / 引用 PDF 高亮 / RAG 管线进度细化 / Langfuse）。
- 建议：① 推送 Gitee（14 tag + 11 backup 分支待推）；② 论文素材整理（测试用例说明书执行记录已 27 章）。

---

## 38. v1.19.5 接手章节：用量细分口径 + 连接测试判定修复（2026-11-03）

### 38.1 版本背景（先读这段再动手）

- master 上一提交为 **v1.18.4**；工作区已累积 **v1.19.0–v1.19.4** 未提交改动（3D Trae 办公室 / 时效检索与 MCP 计算器 / MCP 服务独立连接 / 思考过程与用户权限 / 自定义技能注册），README 仅写到 v1.19.0，设计/测试文档停在 v1.13。本轮**不重做**上述功能，只修两个实证缺陷，并把这些未提交改动与本轮修复合并为 **v1.19.5** 一次发布提交（与 v1.9.7 的交织发布策略同口径）。
- 默认模型保持 **id=4 `deepseek-chat`**；**id=6 `moonshotai/kimi-k3.1-pro`** 保留为可选配置项，未改动库内配置。

### 38.2 缺陷与签名级修复

| 缺陷 | 根因 | 修复 |
|---|---|---|
| `message_usage` 细分列恒 NULL | `src/db.py::save_message_usage` 只读 `prompt_tokens/completion_tokens`；LangChain 流式 `usage_metadata` 上报 `input_tokens/output_tokens` | 入口同义键归一：prompt←`prompt_tokens`\|`input_tokens`，completion←`completion_tokens`\|`output_tokens`，total←`total_tokens`\|`total`（缺失且细分齐全按和补齐）；NULL 语义不变，历史不回溯 |
| 连接测试假通过 | `src/api/model_configs.py::test_connection` 硬编码 `max_tokens=32` 且不校验 `reply` | 预算改 `cfg.model_test_max_tokens`（默认 512，`MODEL_TEST_MAX_TOKENS` 可覆盖，配置层 + 入口双夹紧 ≥512）；`_result()` 统一校验 `reply.strip()==""` → **502**（含 `finish_reason`/`max_tokens`）；响应新增 `finish_reason`/`max_tokens`；`/v1` 补全分支同校验 |

### 38.3 验证与测试

- 新增 `tests/test_weknora_v1195.py`：usage 双键名 / total 补齐 / 空正文失败 / 推理模型足额预算 / 小预算夹紧，**6/6 PASS**。
- 全量 **pytest 238/238 PASS**（在项目根目录运行；在 `d:\学习` 根运行会让 MCP 子进程用例因 cwd 找不到 `mcp_demo_server.py` 假失败）。
- 真实链路（后端**无 `--reload`** 启动，:8000）：`GET /api/health` 200；`config_id=6` 512 预算下 200 `ok=true`、正文「连接成功」（旧实现同配置为 200 + 空正文 + `finish_reason=length`）；`config_id=4` 对照 200 `ok=true` 正文非空。临时探针管理员已删除。

### 38.4 文档落点

- README 版本头 + 演进履历追加 v1.19.0–v1.19.5；
- TodoList 最后更新与当前状态追加；
- LLD 参数表新增 `model_test_max_tokens` + 新增 §5「用量口径与连接测试判定（v1.19.5 修订）」；
- API 文档补 `/api/model-configs/test` 行（此前 v1.8.1 只实现未登记）；
- 数据库文档 `message_usage` 行补键名归一语义；
- 测试计划 §6 + 测试用例 §28 新增回归记录。

### 38.5 Git 落点

- v1.19.5：master 提交 + `backup/v1.18.4` 快照（提交前 HEAD）+ tag **v1.19.5**；随 master 一并推送 Gitee。说明：v1.19.0–v1.19.4 此前只在工作区、未形成提交，因此无法以 v1.19.4 为基点建快照分支；本轮按「上一已提交版本」口径取 v1.18.4，并把 v1.19.0–v1.19.5 合并为一次发布提交（与 v1.9.7 交织发布策略同口径）。

### 38.6 遗留与下一步

- **历史 `message_usage` NULL 不回溯**：旧记录未留存上游原始 usage，无法可靠回填；如需历史分析，只能标注「字段缺失」。
- **文档积压**：v1.14–v1.19.4 的功能章节（详细设计/测试用例）尚未补齐，本轮只补 v1.19.5 相关章节；后续需按版本补写，避免论文引用断层。
- **前端无需改动**：连接测试失败沿用现有 502 错误提示；如需展示 `finish_reason`，可在模型管理页做后续增强。
- 外部依赖项与 v1.18.3 遗留不变（数据源/IM/沙箱/OIDC/多租户、suggest 持久化、引用 PDF 高亮、RAG 管线进度、Langfuse）。

---

## 39. v1.14–v1.19.4 文档追补 + 临时脚本清理（v1.19.6，2026-11-03）

### 39.1 本批范围

1. **清理一次性补丁脚本**：删除工作区根 `.patch10.py`（移除 3D 场景悬浮标签）与 `.patch13.py`（修正手臂旋转方向/落座坐标）。
2. **补齐 v1.14–v1.19.4 文档积压**：README 演进履历、LLD、API、数据库、测试计划与用例、本交接文档；经验仓库补条目。
3. 不触碰其它未跟踪文件，不改业务代码。

### 39.2 版本事实表（Git 提交/tag 为准）

| 版本 | 提交 | 日期 | 主题 |
|---|---|---|---|
| v1.14.0 | `32aea92` | 2026-10-25 | 全量对齐 WeKnora · UI 复刻一期（令牌/登录页/欢迎态） |
| v1.15.0 | `65f4005` | 2026-10-25 | UI 复刻二期（知识库卡片墙/智能体网格/Onboarding） |
| v1.16.0 | `a244060` | 2026-10-25 | 知识库语义搜索（`/api/knowledge/search` + `/hint`） |
| v1.17.0 | `b652525` | 2026-10-25 | 多知识库注册表 + KB 类型（`/api/kbs` + `knowledge_base` 表） |
| v1.18.0 | `5f88b47` | 2026-10-26 | FAQ 直答 + 对话 KB 多选 |
| v1.18.1 | `e1b1ddc` | 2026-10-26 | 对话细节四件（反馈/脱敏/工具阶段） |
| v1.18.2 | `556d6af` | 2026-10-26 | 引用 UI 复刻（引用分数透传） |
| v1.18.3 | `823e642` | 2026-10-26 | 会话管理收尾（改名/置顶/删除 + 归属闸） |
| v1.18.4 | `4b36ed9` | 2026-10-26 | 侧栏收起死局修复（`.zk-toggle` 白名单） |
| v1.19.0–v1.19.4 | 无独立提交 | 2026-10-26 → 2026-11-03 | 3D 办公室 / 时效检索 / MCP 计算器 / MCP 独立连接 / 思考过程 / 用户权限 / 自定义技能；已合并进 v1.19.5 提交 `3ebd6cc` |

### 39.3 脚本清理取证与结果

- **删除对象**：`.patch10.py`（约 170 行，改 `officeScene.ts` 与 `TraeOfficeView.vue`）、`.patch13.py`（约 90 行，改 `TraeOfficeView.vue` 手臂/坐标）。
- **无引用证据**：
  - 全项目检索 `patch10|patch13|\.patch1`（忽略大小写，含代码/文档/配置）→ **0 匹配**；
  - 检索 `import.*patch|from.*patch|subprocess.*patch|python.*patch` → 仅命中第三方包/插件与 `dispatch` 文本，与两者无关；
  - 检索目标符号 `rackNames|RACK_PROFILES|openRackProfile` → 仅存在于被改的 Vue 文件与（删除前的）`.patch10.py`；`label(` / `function label` 在 `officeScene.ts` **0 匹配**（说明补丁已应用且标签函数已被移除）。
- **一次性补丁性质**：两脚本所有替换均带 `assert old in t`，且目标旧文本已不存在（如 `aL = -1.0`、`-1.42`、`-2.92`、`label(rackNames[i]`），重跑必然断言失败；脚本无 `if __name__` 入口、无被调度痕迹。
- **结论**：均为历史一次性补丁，非运行时依赖；已删除，仅删这两个文件。删除后全量 pytest **238/238 PASS**。

### 39.4 文档补齐清单（本轮新增章节）

| 文档 | 新增/修改内容 | 覆盖版本 |
|---|---|---|
| `README.md` | 演进履历补 v1.14.0–v1.18.4，并细化 v1.19.0–v1.19.4 交付项；版本头指向交接 §39 | v1.14.0–v1.19.4 |
| `docs/设计-design/详细设计说明书-lld.md` | 新增 **§6 补充设计：v1.14–v1.19.4 追溯补齐**（6.1 侧栏死局 / 6.2 3D 办公室 + 时效检索 / 6.3 MCP 计算器 + 召回强化 / 6.4 MCP 独立连接 / 6.5 界面与权限细节 / 6.6 思考过程 + 用户权限 + 自定义技能 / 6.7 回归与未决） | v1.18.4、v1.19.0–v1.19.4（v1.14–v1.18.3 原有 §1.10.4 已覆盖） |
| `docs/设计-design/接口设计说明书-api.md` | 新增 **§10 REST 接口补充**（10.1 语义搜索 / 10.2 多知识库 / 10.3 对话与会话 / 10.4 v1.19.4 新增） | v1.16.0–v1.19.4 |
| `docs/设计-design/数据库设计说明书-database.md` | 新增 **§3.5 v1.14–v1.19.4 增量表与列**（`knowledge_base` / `doc_meta.kb_id` / `qa_record.feedback` / `skill`） | v1.17.0、v1.18.1、v1.19.4 |
| `docs/设计-design/测试计划说明书-test-plan.md` | 新增 **§7 回归补充：v1.14–v1.19.4**（策略/用例分布/关键回归点/执行记录） | v1.14.0–v1.19.4 |
| `docs/设计-design/测试用例说明书-test-cases.md` | 新增 **§29 v1.14–v1.15**、**§30 v1.16–v1.18.4**（20 条 pytest + 人工）、**§31 v1.19.0–v1.19.4**（E2E/走查） | v1.14.0–v1.19.4 |
| 本交接文档 | 新增 **§39**（本节） | v1.14–v1.19.4 |
| 经验仓库 | 补「已推送 tag 不改写、用新版本承载修正」相关条目并更新索引/统计 | 通用 |

### 39.5 仍标注「待确认」的点

1. **v1.19.0–v1.19.4 的子版本归属**：无独立提交/tag，只能按代码注释标注；个别项（MCP 计算器与 AgentsView `service_id` 修复）归属存在并版可能。
2. ~~**v1.14/v1.15/v1.18.4/v1.19.x 无 pytest 覆盖**：仅前端 build + 人工 E2E；是否补自动化待定。~~ **已结项（v1.19.7–v1.20.0）**：P0 13 条（§40）+ P1 18 条（§41）+ P2 浏览器 E2E 13 条（§42，v1.20.0 增至 14 条），全量 269 passed；v1.14/v1.15/v1.18.4 仍以 build + E2E 验收。
3. **`/api/skills` 对内建技能 PATCH/DELETE 的具体状态码**：文档写「400 或 404」，未固化，以实际返回为准。
4. **历史 `message_usage` NULL**：不回溯（沿用 §38.6 口径）。

### 39.6 Git 落点（本批）

- 版本口径：当前已发布 **v1.19.5**，本批为文档追补 + 清理，按既有口径递增为 **v1.19.6**。
- master 提交 + `backup/v1.19.5` 快照（提交前 HEAD `3ebd6cc`）+ tag **v1.19.6**，随 master 推送 Gitee。

## 40. v1.19.x P0 自动化覆盖补齐（v1.19.7，2026-11-03）

### 40.1 背景与口径

§39.5 遗留「v1.14/v1.15/v1.18.4/v1.19.x 无 pytest 覆盖」立项补齐。按用户口径先做缺口清单、再只落地 P0：

- **P0**：越界 / 权限 / 计费口径 / 数据一致性；
- **P1**：检索质量、可靠性与非关键接口字段；
- **P2**：纯展示与交互细节（需浏览器 E2E）。

### 40.2 缺口结论（详见测试计划 §8.1）

- **P0（已落地）**：v1.19.1 MCP 计算器白名单；v1.19.4 管理员新增账号、角色变更、重置密码、技能注册表、自定义技能真实消费。
- **P1（未落地）**：v1.18.4 侧栏收起（源码级 CSS 断言可行）、v1.19.0/1 时效检索参数、v1.19.2 MCP 逐服务故障隔离、v1.19.4 SSE `detail`/`web_sources`/改写提示词。
- **P2（未落地）**：v1.14/v1.15 设计令牌与页面、v1.19.0 3D 办公室、v1.19.3 工具箱归位/会话草稿/产物页签。

### 40.3 本轮落地

- 新增 `tests/test_weknora_v119x_p0.py`，13 条用例、76 处断言，全部离线：
  - 管理员账号：403 越权、角色白名单、自锁 400、目标 404、`cli_user` 保护、重置后旧密码 401/新密码 200、升降级重登即时生效；
  - 技能注册表：员工只读、内置不可改删（PATCH 404 / DELETE 400）、ID 格式与唯一、改名后旧 ID 消失、`build_skill_prompt` 与 `/api/agents` 真实消费、未知技能仍 400；
  - 计算器：只放行 `[0-9+\-*/().\s]`，`__import__`/字母/分号/引号/列表一律拒绝，异常表达式返回「表达式错误」。
- 全量回归：**251/251 PASS**（既有 238 + 新增 13），无业务代码改动。

### 40.4 重要发现（不留假通过）

- `PATCH /api/admin/users/{id}` 的「不能降级最后一名管理员」在接口层**不可达**：唯一管理员即操作者本人，先被「不能变更自己」400 拦截。该护栏保留为代码级防线，不为其构造伪用例。
- v1.19.4 `PATCH /api/skills/{内置 id}` 实测为 **404**、`DELETE` 为 **400**，§39.5 第 3 点「400 或 404 未固化」至此固化。

### 40.5 版本与 Git 落点

- 版本口径：**v1.19.7**（测试补齐，不改业务代码）。
- master 提交 + `backup/v1.19.6` 快照（提交前 HEAD `f6ce60f`）+ tag **v1.19.7**，随 master 推送 Gitee。

## 41. v1.19.x P1 自动化覆盖补齐（v1.19.8，2026-11-03）

### 41.1 背景与范围

§40.2 留下六项 P1 未落地，本轮按用户要求**只做 P1，P2 浏览器 E2E 留到下一轮**：

1. v1.18.4 侧栏收起态（源码级）；
2. v1.19.0 时效检索参数；
3. v1.19.1 时效扩词/排除词/提示注入；
4. v1.19.2 MCP 逐服务独立连接与故障隔离；
5. v1.19.4 SSE `stage.detail`；
6. v1.19.4 `web_sources` 与改写提示词「话题切换」。

### 41.2 本轮落地（`tests/test_weknora_v119x_p1.py`，18 条，全离线）

- **侧栏 4 条**：直接读 `frontend/src/layouts/MainLayout.vue` 原文，断言 `is-collapsed` 类绑定、收起态/窄视口 72px、`zk-toggle` 是唯一保留的顶部图标、文案隐藏与三块居中、拖拽 `<=200px` 收起与右拖展开、`localStorage` 持久化。
- **时效参数 4 条**：mock `_resolve_search_provider` + `urllib.request.urlopen` 捕获真实请求体——时效问法 `topic=news` / `days=2` / `max_results=12` / `advanced` / `exclude_terms`；非时效 8 条且无时效字段；锚词不扩词仍走 news；无 provider / 网络异常两条降级文案。
- **扩词/提示 3 条**：`_RECENCY_QUERY_RE` 正反例、`_expand_recency_query` 仅在无 `赛果/比分/战报/结果` 锚词时追加、`_inject_recency_hint` 首行含「近 2 天 / 注明日期 / 0:0 未开赛」且正文不变。
- **MCP 隔离 3 条**：mock `MultiServerMCPClient`——`good/bad/good` 后健康工具齐全、坏服务不出现、独立 client=3；每个 client 只含 1 个服务；非法配置 0 client，仅坏服务返回空且不抛出（只 WARN）。
- **SSE detail 2 条**：offline 夹具走真实 `/api/chat`——空库 `retrieve done` 为「知识库未命中片段」；建库后为 `命中 N 个片段 · *.md`；`running` 与离线 `rewrite done` 不带 `detail`；`final` 字段不回归。
- **web_sources + 提示词 2 条**：`build_graph(agent_type=web)` + fake 工具/fake 模型，断言 state 与审计 `citations` 两处 URL/标题一致；`_REWRITE_SYSTEM` 含话题切换四句关键指令。

### 41.3 口径校正与不留假通过

- 用户口径「`days=12`」实为 `max_results=12`：代码为 `days=2` + 12 条。用例断言 `days == 2`、`max_results == 12` 并加 `days != 12` 反向断言，未为了迎合口径放宽。
- 六项 P1 均可离线，**无降级**。
- 明确保留 P2：v1.14/v1.15 设计令牌与页面、v1.18.4 渲染效果、v1.19.0 3D 办公室、v1.19.3 工具箱/会话草稿/产物页签（需浏览器 E2E）。
- 改写提示词的「模型实际是否遵守话题切换」不可离线证伪，只做文本静态断言，语义效果留人工/在线抽检。

### 41.4 接手必读约束

- 新增用例只依赖 `offline_cfg` / `client`，不触网、不启浏览器；`TestWebSourcesStructure` 用 `dataclasses.replace(offline_cfg, offline=False)` 但向量器与模型均打桩，不会真实调用外部 API。
- 侧栏断言绑定 `MainLayout.vue` 的具体文本，**改该文件样式/类名时需同步更新用例**，否则会红灯——这是有意为之的回归护栏。
- 时效相关断言绑定 `agent/tools.py` 的请求体键名（`topic/days/max_results/exclude_terms`），改 Tavily 调用参数需同步用例。

### 41.5 当前运行与验证

- 单文件：`pytest tests/test_weknora_v119x_p1.py -q` → **18 passed**。
- 全量：`pytest tests -q` → **269 passed**（新增 18，既有 251 零回归）。
- 无业务代码改动。

### 41.6 Git 落点

- 版本口径：**v1.19.8**（测试与文档补齐，不改业务代码）。
- master 提交 + `backup/v1.19.7` 快照（提交前 HEAD）+ tag **v1.19.8**，随 master 推送 Gitee。

### 41.7 遗留与下一步（P2）

- v1.14/v1.15 设计令牌、登录页、欢迎态、知识库页、智能体页、Onboarding 的浏览器 E2E；
- v1.18.4 侧栏收起后的实际渲染与交互；
- v1.19.0 3D Trae 办公室路由与机柜卡；
- v1.19.3 工具箱归位、员工端不请求 `/api/kbs`、会话草稿、产物页签。

## 42. P2 浏览器 E2E 覆盖补齐（v1.19.9，2026-11-03）

### 42.1 背景与范围

- 承接 §41.7 的四组 P2：v1.14/v1.15 设计令牌与页面、v1.18.4 侧栏真实收起/拖拽、v1.19.0 3D 办公室与机柜卡、v1.19.3 工具箱/员工端/草稿/产物页签。
- 只用真实浏览器（Playwright Chromium headless），**未用 jsdom 或静态断言冒充**；不修改任何业务代码。
- 新增目录 `tests/e2e/`：`conftest.py`（夹具/证据）、`e2e_helpers.py`（登录等）、`test_frontend_p2.py`（13 条）、`run_e2e.ps1`（一键执行）、`artifacts/`（证据）。

### 42.2 环境与运行（实测）

- 后端：FastAPI `127.0.0.1:8000`，**不带 `--reload`**；`/api/health` 返回 `offline:false`（在线 `app.db`）。本轮前已有实例占用 8000，故直接复用，未再起第二个。
- 前端：Vite 开发服务 `127.0.0.1:5173`，`vite.config.ts` 将 `/api` 代理到 8000；入口 `http://127.0.0.1:5173/login`。
- 账号：`e2e_admin` / `e2e_emp`，密码 `e2e123456`（注册于在线 `app.db`）；员工用于守卫与网络断言。
- 运行：`.\tests\e2e\run_e2e.ps1`；常规 `pytest tests` 在未设置 `E2E_BASE_URL` 时整体跳过（本次全量结果 `269 passed, 13 skipped`）。

### 42.3 13 条落地（全部 PASS）

| 组 | 用例 | 核心断言 |
|---|---|---|
| 1 | 登录页与令牌 | 品牌区/4 徽章/4 轮播卡；`--zhiku-primary=#07c05f`、`--zhiku-radius-lg=14px`、`--sidebar-w=260px`；按钮 `rgb(7,192,95)`、卡片 16px；登录/注册互切 |
| 1 | 登录 + 欢迎态 | 侧栏/品牌；欢迎区标题副标题；推荐问题≥1；placeholder「向知识库提问」；`@` 按钮 |
| 1 | 知识库页 | 标题/搜索/排序；2 个 KB 卡；文档卡；主 CTA「上传…」 |
| 1 | 智能体页 | 6 卡；3 过滤按钮；内置过滤全部带徽标；「全部」数量复原 |
| 1 | Onboarding | `role=dialog`；1/4→2/4 标题切换；跳过写 `zhiku_onboarding_done_v1=1`；刷新不再出现 |
| 2 | 侧栏点击收起 | 72px + `is-collapsed`；标签/用户列隐藏；toggle 保留、其余顶部图标隐藏；再点 260px |
| 2 | 侧栏拖拽 | 手柄左内侧拖 -80px → 72px 且 `zhiku_sidebar_w=200`；收起态右拖 +60px → 260px |
| 3 | 办公室路由/HUD | canvas 取到 WebGL 上下文；标题/`v6`/`is-live`；HUD 3 卡、小队≥5、视角 3 个；HUD 角色卡简介 |
| 3 | 机柜简介卡 | 用应用既有 `window.__traeOffice` 投影 `Rack_0x` 屏幕坐标 → 真实 `mouse.click`；机柜名/`.bp-intro`/`.bp-chip`/`.bp-fault`；「模拟故障」→ HUD「模块告警」 |
| 4 | 工具箱归位/页签 | 主导航无「工具箱」、管理区有；2 页签；`is-on` 与卡片内容随切换更新 |
| 4 | 员工端重定向 | 落回 `/`、无 `.tbv-root`、管理区导航不存在；网络监听 `/api/kbs` 为 0 |
| 4 | 会话草稿 | 切会话写 `sessionStorage.zhiku_drafts.__new__`；「新对话」后 welcome 输入框恢复 |
| 4 | 产物页签 | 7 页签；图片过滤徽标一致或空态；「全部」数量复原 |

### 42.4 自动化难点与处理

- **侧栏拖拽手柄热区**：手柄 `right:-3px`，中心点落在主内容区导致首次点不中；用例改为从手柄左内侧 1px 起拖，稳定复现。
- **机柜拾取**：源码点击走 Three.js raycast，且无 DOM 列表入口；应用已暴露 `window.__traeOffice`（`racks/camera/renderer/THREE`），用例据此把机柜世界坐标投影到屏幕坐标再真实点 canvas，并用 `bot 优先 80px / 机柜 90px` 容差多偏移重试；未新增任何测试专用钩子。
- **员工端 `/api/kbs`**：`loadKbOptions` 仅在打开 `@` 弹层时触发，正常浏览不请求；用例以 `page.on("request")` 监听 1.5s 实测为 0，而非源码推断。
- **草稿恢复**：仅在 `route.query.thread` 变化时 `stashDraft`；用例走「输入 → 切历史会话 → 新对话」真实链路，不用直接写 storage 造假。

### 42.5 数据前置与重置

- 在线库现状：KB=2、智能体=6、产物=30、管理员可见会话≥1；用例对数量做「≥1 / 数量复原」断言，避免绑定精确值。
- 若换库或清库：需先造出上述最小数据，否则对应断言属「前置不满足」；用例会自动落 `FAIL__` 截图与日志，便于定位。
- 测试不写入业务数据：登录仅读，点击会话只读历史，不发送消息、不触发模型调用。

### 42.6 验证结果与证据

- E2E：**13 passed / 37.44s**。
- 全量离线：`pytest tests -q` → **269 passed, 13 skipped**（既有 269 零回归）。
- 证据：`tests/e2e/artifacts/` 每例 `<测试名>.png` + `.log`；`junit.xml`；失败自动 `FAIL__` 前缀。

### 42.7 接手约束

- E2E 依赖在线后端与 Vite dev；CI/离线环境不设置 `E2E_BASE_URL` 即跳过，禁止把跳过当通过。
- 选择器全部取自真实 DOM 类名（`.zk-*` / `.lg-*` / `.pgt-*` / `.kb-*` / `.agv-*` / `.office-*` / `.tbv-*` / `.afv-*`），改前端类名需同步用例。
- 断言绑定在线数据下限（KB/智能体/产物/会话）；改种子数据需复核。
- 仍未自动化：<960px 窄视口视觉、轮播动画观感、3D 光影材质、真实模型答复质量。

### 42.8 Git 落点

- 版本：**v1.19.9**（测试与文档补齐，不改业务代码）。
- master 提交 + `backup/v1.19.8` 快照（提交前 HEAD）+ tag **v1.19.9**，随 master 推送 Gitee。

## 43. 管理端 UI 可用性修复（v1.20.0，2026-11-04）

### 43.1 本批范围

UI 实机走查确认的 11 条，严格按清单修复，未扩大改动；纯前端 + 1 条 E2E + 文档，不含后端接口/数据变更。

### 43.2 逐条处置

| # | 问题 | 处置 | 落点 |
|---|---|---|---|
| P1-1 | 侧栏会话区被 17 项导航压到 56px，50 条会话只露出首条且被裁切，右缘出现异常竖条 | 新增 `.zk-nav-scroll` 包住主导航 + 管理区导航（独立滚动）；`.zk-sess-area` 改 `flex:1 1 0` + `min-height:180px` + 独立滚动 | `layouts/MainLayout.vue` 模板与样式 |
| P1-2 | 文档卡 `63%` + 进度条被误读为「入库未完成」 | **未接真实索引进度**（`GET /api/docs` 无进度字段，入库同步完成无中间态）；改「切片占比 63%」+ tooltip「非索引进度」，进度条 3px、40% 透明弱化 | `views/KbOverviewView.vue` |
| P1-3 | 数据带「100% 引用可溯源」为硬编码假指标 | 无真实统计来源，**整卡删除**（连同分隔符），保留文档/切块/内容节三项真实值 | 同上 |
| P1-4 | 产物时间显示原始 ISO | 新增 `fmtTime()` 统一 `MM-DD HH:mm`（本地时区，兼容 `YYYY-MM-DD HH:mm:ss` / ISO） | `views/ArtifactsView.vue` |
| P1-5 | 技能卡状态徽标挤压标题 | `.tbv-state` 加 `flex-shrink:0; white-space:nowrap`，`.tbv-name` 加 `min-width:0`（标题可换行完整显示） | `views/ToolboxView.vue` |
| P1-6 | 知识库卡 `600 / 100` 无标签 | 改「分块 600 / 重叠 100」+ tooltip | `views/KbOverviewView.vue` |
| P2-7 | 「上传文档」实际跳到文档管理页，名不副实 | 改为**就地弹框**（`el-upload` + `POST /api/docs`，可选目标知识库），入库成功刷新列表；原跳转删除 | 同上 |
| P2-8 | 智能体「编辑/删除」悬浮在卡片外 | 白底/描边/圆角收敛到 `.agv-card-wrap`，`.agv-card` 透明化，`.agv-acts` 加工分隔线后落卡片底部 | `views/AgentsView.vue` |
| P2-9 | 「新建知识库」与「上传文档」双主按钮竞争 | 新建降为次按钮（`.kb-cta.is-ghost`：白底描边，hover 转品牌色） | `views/KbOverviewView.vue` |
| P2-10 | 1920 视口 6 列导致标题截断 | 网格下限 250→268px：1440 保持 4 列，1920 由 6 列降为 5 列（单卡约 315px） | `views/ArtifactsView.vue` |
| P2-11 | 「注入故障」红色主按钮过抢眼 | 降为灰描边次按钮，文案改「模拟故障」（功能不变，E2E 仍验证 HUD 告警） | `views/TraeOfficeView.vue` |

### 43.3 侧栏修复的关键点（防止回归）

- 会话区 `flex-basis` 必须为 `0`：若用 `auto`，其内容高度（2758px）会参与 flex 收缩分配，反而把导航压到 156px。
- 导航区必须有 `min-height:0 + overflow-y:auto`，否则导航溢出会压住会话区并产生右缘竖条。
- 收起态（72px）会话区 `display:none`，导航区自然撑开；260px 常规态布局与既有 4 条侧栏断言不变。

### 43.4 验证

- `npm run build`：PASS。
- 浏览器 E2E：**14 passed**（新增 `test_sidebar_session_area_scrollable_across_heights`：1440×{889,768,900} 三高度会话区 ≥170px 且独立滚动、首条不裁切、收起态无横向溢出、常规态 260px）。
- 断言调整：**无**（既有 13 条全部沿用）。
- `pytest tests -q`：**269 passed, 14 skipped**（零回归）。
- 截图人工复验：`/kb-overview`、上传弹框、`/artifacts`（1440/1920）、`/agents`、`/toolbox`（MCP + 技能管理）、`/office`。

### 43.5 仍需产品拍板

1. **文档卡「切片占比」口径**：当前为「该文档切片数 / 本页最大切片数」的相对量，非质量或进度指标。若要展示真实索引进度，需后端新增 `index_status/indexed_chunks/total_chunks` 字段并改造入库为异步（本轮不做）。
2. **「引用可溯源」指标**：已按「无真数据即删除」处理；若产品仍需要该叙事，应由后端统计 `citation 覆盖率` 后再上卡片，不能再用常量。
3. **上传弹框**：结构已可用，但未在在线库执行真实入库（避免污染数据）；首次真实上传建议在测试库/新库验证后再放开。

### 43.6 Git 落点

- 版本：**v1.20.0**（UI 可用性修复）。
- master 提交 + `backup/v1.19.9` 快照（提交前 HEAD）+ tag **v1.20.0**，随 master 推送 Gitee。

## 44. 收尾项清理（v1.20.1，2026-11-04）

### 44.1 范围与前置

用户已拍板 v1.20.0 的 4 个待定项（文档卡保持切片占比 / 删「100% 引用可溯源」/ 上传弹框不做真实入库 / 产物 1920 保持 5 列），本轮**不再触碰**。仅处理 5 条不需要产品决策的收尾项。

### 44.2 逐条处置

| # | 事项 | 查证过程 | 处置 | 结果 |
|---|---|---|---|---|
| 1 | 3 条 `????` 会话标题脏数据 | 逐条查 `session` + `qa_record` + checkpoint：3 条均属 **boss（user id 14）**，各 **1 条** `qa_record`；首条提问本身即为 `????`，checkpoint 无可用原文 | 非空壳（有 1 条消息）→ 不删；按 id + 旧标题精确 UPDATE 为「乱码输入测试（编码残留，原问题不可还原）」 | 3 updated；`title LIKE '%?%'` 剩余 0；未动其它会话 |
| 2 | 推荐问题「知识库都收录了哪些文档？」无对应工具 | `get_doc_stats` 只有汇总口径，无具体清单；按「推荐问题必须有真实实现工具」硬约束选**方案 ①** | 新增 `list_docs` + 意图正则 + 规则选择 + 注册表/目录 + 种子 v7；graph 按请求替换为 `visible` + `kb_rows` 受限实例 | 4 条新增/收紧用例 PASS |
| 3 | `requirements.txt` 只写下界 | 读取 `.venv` 实际已装版本 23 项 | 全部改 `>=实测,<上界`（大版本或下一小版本）；本地 23/23 满足 + `pip install --dry-run` exit 0 | 未改动环境 |
| 4 | `uploads/` 目录是否还需要 | 全仓库（排除 `node_modules`）与 `docs/` 检索 `uploads` / `UPLOAD_DIR` / 上传目录 → **0 命中**；代码走查：文档上传落 `data_dir`，对话附件用临时目录 | **无引用 → 待办作废，不新建目录** | 结论已记录 |
| 5 | <960px 窄视口响应式未验 | 实跑发现 CSS 强制 72px 但 `collapsed` 未同步 → 文字仍渲染被裁切 | 新增 `isNarrow` resize 监听 + `collapsed \|\| isNarrow`；窄视口隐藏收起按钮与拖拽手柄；通知面板锚点 82px | E2E 新增 2 条 PASS |

### 44.3 会话处置明细（任务 1 要求留档）

| session id | owner | user id | 消息数 | 旧标题 | 新标题 |
|---|---|---|---|---|---|
| `08978a78-970f-46cf-831f-367535441176` | boss | 14 | 1 | `????` | 乱码输入测试（编码残留，原问题不可还原） |
| `70630abe-d397-486d-9711-677c9e3bca77` | boss | 14 | 1 | `????` | 同上 |
| `1cc1d3d1-cbf6-4169-87a3-ad7c70dd1b85` | boss | 14 | 1 | `????` | 同上 |

处置原则：有消息即保留并补可读标题；因**原问题本身即乱码**，不臆造具体问题，采用描述性标题。删除分支未触发。

**v1.20.2 更新（固化）**：该一次性处置已固化为可重复脚本 —— `python src/main.py cleanup-sessions`（默认 dry-run，只打印候选）/ `python src/main.py cleanup-sessions --apply`（实际写库）；核心逻辑 `db.scan_garbled_sessions` / `db.cleanup_garbled_sessions`，复用 `get_conn` + `with conn:` 事务、路径取 `cfg.db_path_abs`。上表保留为 v1.20.1 当时的执行留档；脚本用法与验证见 §45。

### 44.4 `list_docs` 关键实现（防回归）

- `format_doc_list` 先按 `kb_id` 库范围过滤、再按 `visible` 权限过滤，两类空结果文案分离且不出现具体文档名（防泄露存在性）。
- `_kb_list_rows(kb_rows=None)`：`None` 才读全量注册表；显式 `[]` 必须返回空——**不能**因过滤后为空而回退全量。
- `graph.py` 替换点必须在 `tool_set` 构造之后、绑定模型之前；替换按 `t.name == "list_docs"` 匹配，`build_list_docs_tool` 固定 name 为 `list_docs`。
- 种子迁移只追加不覆盖：`<7` 分支仅「知识库问答」读原 `tools` 后 append，其它智能体仅推进 `seed_version=7`。

### 44.5 验证

- 改动前基线：`pytest tests -q` → **269 passed / 14 skipped / 2 warnings（224.57s）**。
- 完成后：`npm run build` PASS；`tests/e2e/run_e2e.ps1` → **16 passed（30.87s）**；`pytest tests -q` → **274 passed / 16 skipped / 2 warnings（214.30s）**。
- 断言调整：2 条 `seed_version` 6→7；1 条侧栏类绑定断言改 `collapsed || isNarrow`（均为本轮产品行为变更，非回归）。
- 服务重启：改动涉及后端 `tools.py` / `graph.py` / `db.py`，E2E 前已无 `--reload` 手动重启后端加载新代码。

### 44.6 原待产品拍板 → 已于 v1.20.2 拍板（不再复议）

1. **`list_docs` 的 `limit` 口径**：**保持**每库最多展示 50 篇，超出显示「还有 N 篇未列出」；**不做**分页/搜索。
2. **窄视口阈值**：**保持 960px**；1024px 平板横屏**不收**侧栏。
3. **`uploads/` 保留与否**：**不建**，保持当前零引用状态（上传落 `data_dir`、附件用临时目录）。

以上三条已写入 README / 交接 §45，后续不再讨论。

### 44.7 Git 落点

- 版本：**v1.20.1**（收尾项清理）。
- master 提交 + `backup/v1.20.0` 快照（提交前 HEAD）+ tag **v1.20.1**，随 master 推送 Gitee。

## 45. 乱码会话清洗脚本化 + 三条口径留痕（v1.20.2，2026-11-04）

### 45.1 范围

用户已拍板三条口径（写入本文档后**不再复议**），本轮只需把 v1.20.1 的一次性 `????` 标题处置固化为可重复脚本，不扩大范围、不改前端、不改检索/工具行为。

| # | 已定口径（留痕，不再复议） |
|---|---|
| 1 | `list_docs` 每库 **50 篇上限保持**，超出仍显示「还有 N 篇未列出」，不做分页/搜索 |
| 2 | 窄视口阈值 **保持 960px**，1024px 平板横屏不收侧栏 |
| 3 | `uploads/` **不建**，保持当前零引用状态 |

### 45.2 脚本落点与用法

| 项 | 内容 |
|---|---|
| CLI 入口 | `python src/main.py cleanup-sessions [--apply]`（`src/main.py` 第七个模式） |
| 核心逻辑 | `src/db.py`：`GARBLED_TITLE_FIX` / `_is_qmark_placeholder` / `scan_garbled_sessions` / `cleanup_garbled_sessions` |
| 连接与事务 | 复用 `get_conn(db_path)` + `with conn:`；库路径取 `cfg.db_path_abs`，**不硬编码** |
| 默认行为 | **dry-run**：只打印 id / owner / 旧标题 / 消息数 / 拟改标题，不写库 |
| 写库 | 显式 `--apply`；`UPDATE session SET title=? WHERE id=? AND title=?` 按 id + 旧标题精确更新 |
| 输出 | 每候选一行 + 末尾「已更新 N 个」/「dry-run 结束：未写库」，便于 stdout 留档 |

示例输出（无候选时）：

```
[cleanup-sessions] 库：D:\学习\企业知识库Agent-knowledge-base-agent\app.db | 模式：dry-run（只打印，不写库）
[cleanup-sessions] 未发现问号占位标题的会话（0 条待处理）
```

### 45.3 匹配与处置口径（防误伤 / 防重复）

- **保守匹配**：SQL 先粗筛 `title LIKE '%?%' OR title LIKE '%？%'`，Python 再以正则 `^[\s?？]+$` **全匹配**——只命中「整体由半角/全角问号与空白构成」的占位标题。
- **不命中**：「这是什么？？？」等正常问句、常规标题、`NULL`、带置顶前缀 `📌????`（需人工确认）。
- **有问答记录** → 改 `乱码输入测试（编码残留，原问题不可还原）`（不臆造原问题）。
- **无消息空壳** → 只输出 `action=manual` + 「需人工确认，不自动删除」，**不删会话**。
- **幂等**：改后标题不再匹配问号占位；同一会话重复执行第二次报 0 条待处理。

### 45.4 测试

- 新增 `tests/test_session_cleanup.py` 4 条：dry-run 不写库（候选字段完整）/ `apply` 生效且二次执行 0 条 / 空壳列出但不删 / 非目标标题（正常问句、普通标题、`NULL`、置顶前缀）不受影响；另用全角 `？？？？` 验证同形态命中。
- 真实库 dry-run：`python src/main.py cleanup-sessions` → **0 条待处理**（v1.20.1 已改过那 3 条，符合预期；**未执行 `--apply`**，库未被写入）。
- 全量 pytest：`pytest tests -q` → **278 passed, 16 skipped, 2 warnings（232.41s）**（v1.20.1 基线 274 passed / 16 skipped，本轮 +4 条全绿）。
- 本轮不涉前端，按约定**不跑** `npm run build`。

### 45.6 Git 落点

- 版本：**v1.20.2**（乱码会话清洗脚本化 + 三条口径留痕）。
- master 提交 + `backup/v1.20.1` 快照（提交前 HEAD）+ tag **v1.20.2**，随 master 推送 Gitee。

## 46. 人工走查「机器代验」（v1.20.2 审查轮，2026-11-05）

### 46.1 背景与边界

用户在 v1.20.2 审查轮排定顺序：**先人工走查，再做功能活（FR-013 / FR-039）**。本轮只做走查，功能活未动。

- **只观测**：不改产品代码、不改提示词、不改配置；发现真缺陷只记录 + 给最小修复建议（未落地）。
- **不污染在线库**：抽检问答会留痕（5 条一次性会话），未上传文件、未批量建会话。
- **不推 Git**：本轮为审查，文档改动等用户确认报告后再决定是否提交。

### 46.2 环境与执行方式

| 项 | 实际值 |
|---|---|
| 后端 | FastAPI `127.0.0.1:8000`，**不带 `--reload`** |
| 前端 | Vite `127.0.0.1:5173`（`/api` 代理 8000） |
| 账号 | `e2e_admin` |
| 工具 | Playwright Python 1.64.0 + Chromium headless；指标用 `requestAnimationFrame` / DOM 几何量采集 |
| 截图 | **80 张**，落 `docs/审查-review/v1.20.2-manual-audit/`（命名 `A1-1440x900-新对话.png`） |
| 中间脚本 | `d:\学习\_tmp_audit\`（一次性，未纳入仓库） |

### 46.3 代验结论（详见走查报告）

- **阻断 0**；**影响使用 3**：V-01 归属类问题（「我们公司 2026 Q4 营收目标」）未拒答且主体错配（把博通指引当本公司目标，同段自相矛盾）／V-02 切页首帧渲染「暂无文档 0 篇 0 块 0 节」假空态（≤50ms 被真实数据替换）+ 导航高亮滞后 1 帧／V-03 `web` 路由 `final.citations=[]`，正文 `[n]` 无引用卡可核对。
- **观感 3**：V-04 引用卡混入 `score≈0.0001` 无关片段（D2 4 条中 3 条噪声）／V-05 侧栏收起首帧标签瞬隐、图标先跳到居中再随面板左移（约 100–150ms 完成，轻微顿挫）／V-06 3D 默认构图主体偏下、顶部留白大、最右侧桌体贴画布右缘。
- **待确认 1**：V-07 智能体页自定义智能体标题色比内置浅。
- **已知未实现**：`Ctrl+K` 生效；`Ctrl+N` / `Ctrl+F` / 拖拽上传实测未生效（`frontend/src` 全库无 drop 监听、仅 `Ctrl+K`），与 TodoList「暂缓 / 仅样式」一致，不计为本轮缺陷。
- **量化证据**：4 视口 × 5 页 `scrollWidth == clientWidth`、`clipped=0`、`navOverlaps=[]`、输入区 `bottomGap` 302–430px；页面切换 FPS 60.2–60.8、登录页 60.3；3D 空闲 21.5 / 问答后 20.9（**SwiftShader 软件渲染，不可外推真机**）；轮播 4 卡 / 4s / ~1s 交叉淡入 / 16s 循环。

### 46.4 证据路径

- 报告：`docs/审查-review/v1.20.2-manual-audit/走查报告-manual-audit-v1.20.2.md`
- 截图：同目录 80 张（A 组 20 / B 组 49 / C 组 7 / E 组 4）
- 测试计划同步：§10.4 状态由「仍需人工」改为「已代验 / 待人工」，并补快捷键与拖拽口径。

### 46.5 局限（不得当作验收结论）

截图只证明某一时刻的静态像素；帧率只代表本机 headless 环境；抽检 5 条不足以外推整体答复质量；触屏手势、真实网络时延、<768px 手机竖屏、长时间浸泡均**未覆盖**。因此**不得转写为「视觉已验收通过」**。

### 46.6 后续

- 等用户勾选 §7 清单（走查报告）后，再决定：① 是否本轮修 V-01/V-02/V-03；② 是否进入下一轮功能活（FR-013 追问澄清 / FR-039 评测集管理界面）。
- 本轮**未跑 Git 推送**，文档改动待确认后再提交。

## 47. 人工走查四条修复（v1.20.3，2026-11-05）

### 47.1 范围

用户确认只修 **V-01 / V-02 / V-03 / V-04**；**V-05（侧栏收起顿挫）/ V-06（3D 构图）/ V-07（标题颜色待判断）不动**；FR-013 / FR-039 继续留后。

### 47.2 根因与改动

| 项 | 根因 | 改动（文件 + 关键逻辑） |
|---|---|---|
| **V-01** 主体错配 | classify 只看分数；hybrid 无命中即转 web，外部公司数据被当成本组织内部事实，且同段自相矛盾 | `guard/refuse.py`：新增 `is_internal_org_question()`（强组织指代 / 组织+内部 / 第一人称+内部业务词三选一；单独「内部」「大模型内部机理」不命中）+ `INTERNAL_ORG_MESSAGE`；`agent/graph.py`：低分分支在附件/mentions 之后、strict_kb 之前判内部组织问题 → `route=refuse, internal_refuse=True`；`refuse_node` 走专属文案。**选择明确拒答，不做「标注外部来源」兜底** |
| **V-03** 联网无引用卡 | `api/chat.py` 仅 `route=="kb"` 调 `cite_sources`，web 恒 `[]`；`web_sources` 也未随 final 下发 | `guard/citation.py`：`citation_details` 加 `kind="kb"`；新增 `web_citations(sources, answer)`——解析正文 `[n]`，只导出被引用来源，`no` 从 1 重排，`kind="web"`、`chunk_index=None`、`score=None`；`graph.export_citations(state)` 统一 kb/web 出口，`audit_node` 与 `api/chat.py` 共用；前端 `ChatView.vue` 按 `kind` 分组（`kb:` / `web:` 前缀）、网页显示域名与「网页」徽标、展开见 URL 并可 `window.open` |
| **V-04** 引用噪声 | 阈值只参与**路由判定**（`max_score`），未对同批 `top_n` 片段做过滤 | `config.py` 新增 `citation_min_score_ratio`（默认 1.0，`≤0` 关闭）；`citation.prune_low_score(scored, threshold, ratio)` 按 `threshold×ratio` 逐条卡下限并**保底最高分 1 条**；`graph.py` 正常 kb 与 FAQ 直答分支均应用（@mention 分支保持不过滤） |
| **V-02** 首帧假空态 | 列表初值 `[]` 直接渲染空态与 0 统计；导航选中态 150ms 渐变 | `KbOverviewView.vue`：`loading` 请求状态（进入 true / `finally` false）、骨架 `.kb-skel-card`（**独立类名**，避免 E2E 把骨架当数据）、统计显示「—」；`MainLayout.vue`：`.zk-nav[data-active="true"] { transition: none; }` |

### 47.3 真实链路复测（新 thread_id `manual-audit-fix-20261105-*`）

| 用例 | 修复前 | 修复后 |
|---|---|---|
| D5「我们公司 2026 Q4 营收目标」 | `web`，把博通指引当归本公司，未拒答，14.62s | **`refuse`**，明确「知识库无相关内容，无法回答内部数据」，**3.92s / 0 token** |
| D2「差旅报销标准」 | `kb`，citations 4 条（3 条 `score≈0.0001` 噪声） | **`kb`，citations 1 条（faq.md，score≈0.96）** |
| D3（联网题） | `web`，citations `[]` | **`web`，citations 3 条（`kind=web`，编号对齐）** |
| D4（联网题） | `web`，citations `[]` | **`web`，citations 4 条（正文 `[1][3][4][5]` 一一对应）** |
| D1（公共知识对照） | `kb`，4.84s | `kb`，6.84s，未误拒 |

UI 实测：登录 → 提问 D4 → 展开引用汇总，**4 个「网页」徽标**，`data-href` = `https://zh.wikipedia.org/zh-hans/2026年國際足協世界盃`，可展开并打开原链接。截图 `docs/审查-review/v1.20.2-manual-audit/after-v1203-web-citation.png`。

### 47.4 验证与文档落点

- `pytest tests -q` → **291 passed / 16 skipped**（203.54s）；新增 `tests/test_v1203_audit_fixes.py` 14 条（V-01 正/负例、V-03 三类路由导出、V-04 过滤/关闭/保底/边界、`export_citations`）。
- `npm run build` → **通过**（vue-tsc + vite，901ms）；E2E → **16 passed / 29.39s**。
- 文档：LLD §6.10 / 接口设计 citations（`kind` + web 字段）/ 测试计划 §13 / 走查报告 §7 checkbox / README / TodoList（本节产品口径：内部组织问题无依据一律拒答，不联网兜底；引用过滤下限 = 拒答阈值 × ratio；web 引用与知识库引用以 `kind` 区分）。
- 经验仓库：新增「阈值判定与片段过滤是两件事（引用噪声与联网引用分流）」，索引 77 篇 / 总计 118。
- 未处理（记录不扩大改动）：D3 检索结果含 `fao.org` 404 页面被模型引用，属搜索源质量问题，非引用结构问题。**→ 已在 §48（v1.20.4）处理。**

---

## 48. 检索脏源过滤（v1.20.4，2026-11-05）

### 48.1 本轮范围（用户拍板）

只修 `fao.org` 404 死链被当引用（D-01）。**不动**：V-01「明确拒答」口径、`citation_min_score_ratio=1.0` 默认值、FR-013、FR-039、V-05 / V-06 / V-07。

### 48.2 事实（真实返回体，非推测）

| 环节 | 实测证据 |
|---|---|
| Tavily 返回 | D3 该批 8 条结果里首条：`url=https://www.fao.org/faostat/en`、`title="404 Error Page"`、`score=0.98557`（最高分）、`content` 为 404 页面正文；**响应无 HTTP 状态字段**，Tavily 把抓取失败页当正常结果 |
| 我方组装 | `agent/tools.py::web_search` 原样遍历 `results` 拼提示词并编号；`graph.web_node` 把同一列表写入 `web_sources`；`guard/citation.py::web_citations` 只按正文 `[n]` 重排、**从不校验 URL**。三处零校验 |
| 该 URL 状态 | HEAD/GET 均 **200**（302 到 `/faostat/en/` 渲染 404 文案）——**软 404**，故「拿状态码」这条防线对本案无效 |

### 48.3 改动

| 文件 | 改动 |
|---|---|
| `src/guard/web_sources.py`（新增） | `filter_web_results()`：静态过滤（非法 URL / 域名黑名单 / 错误页特征 / 重复）+ 可选在线校验；`looks_like_error_page()` 标题优先、教程类词不误杀、正文前 200 字兜底；`is_blocked_domain()` 精确/子域；`check_url_status()` HEAD→405/501 回退 GET、异常返回 None；`WEB_NO_SOURCE_MESSAGE` / `WEB_NO_SOURCE_ANSWER` |
| `src/agent/tools.py` | `web_search` 在**提示词组包之前**过滤，保留项**从 1 重编号**；全被过滤返回哨兵；剔除明细 INFO 留痕 |
| `src/agent/graph.py` | `web_node` 识别哨兵 → 直接 `WEB_NO_SOURCE_ANSWER` + `web_sources=[]`，不调模型 |
| `src/config.py` | 6 字段：`web_source_filter_enabled` / `web_source_blocked_domains` / `web_url_check_enabled` / `web_url_check_timeout` / `web_url_check_workers` / `web_dead_status_codes`；env 覆盖 `WEB_SOURCE_BLOCKED_DOMAINS` / `WEB_URL_CHECK_ENABLED` |

### 48.4 口径（写死，不再复议）

1. **静态过滤默认开**，在线状态校验**默认关**（软 404 拦不住 + 403/超时会误杀正常站点）；需要时 `web_url_check_enabled=true`，死码可配，403 与异常一律放行。
2. **全部被过滤 → 明确说明无来源、不给结论、零引用**（`WEB_NO_SOURCE_ANSWER`）。不保留死链做「保底」：死链引用比无引用更伤可信度，保留等于把缺陷原样放回。
3. 过滤**必须在编号前**：`[n]` ↔ 提示词 ↔ `web_sources` ↔ 引用卡 恒定一致；否则引用卡会指向错误来源。
4. 黑名单走配置，不写死域名魔数。

### 48.5 真实链路复测（新 thread_id `dirty-source-fix-20261105-*`）

| 题 | 过滤前候选 → 保留 | 引用数（前 → 后） | 引用 URL 实测（HEAD→GET，跟随重定向） |
|---|---|---|---|
| D3 LangGraph checkpointer | 8 → 7（剔除 `fao.org/faostat/en`，`error_page`） | 3 → 2 | 2/2 **200**（`docs.langchain.com/.../persistence`、`reference.langchain.com/.../checkpoints`） |
| D4 2026 世界杯冠军 | 8 → 8 | 4 → 5 | 2/5 直连 200（`sputniknews.cn`）；百科 **403**（反爬）；维基/RFI/VOA **本机网络超时**（WinError 10060） |

- D1 / D2 仍 `kb`（各 1 条引用）；D5 仍 `refuse`（0 引用）。
- D4 的 3 条超时是**本机网络不可达**，不是页面缺失（Tavily 服务端能抓到正文即旁证）；403 是反爬。按口径都不剔除，如实记录。
- 过滤直连证据：同问题直接调 `web_search` 并包装 `filter_web_results` 截获 → D3 候选 8 / 保留 7 / 剔除 `[('https://www.fao.org/faostat/en', 'error_page')]`；D4 候选 8 / 保留 8 / 剔除 0。

### 48.6 验证与文档落点

- 新增 `tests/test_web_source_filter.py` **18 条**：错误页特征（D3 真实标题、常见错误标题、教程标题不误杀、正文兜底）、域名黑名单（精确/子域/多域名/子串不误伤）、状态码（404/503 剔除、403/None 放行、死码可配、关闭全保留）、组合（fao 剔除 + 正常保留 + 去重）、工具集成（哨兵/重编号/env 黑名单/空结果不误报）、图节点降级（全过滤 → 无来源文案 + 零引用）。
- 本轮未改前端 → `npm run build` 与 E2E 沿用 v1.20.3（build 通过 / E2E 16 passed）。
- 文档：LLD §6.11（含 guard 函数表）/ 接口设计 §8.2（响应结构不变 + 过滤口径）/ 测试计划 §14 / README 版本历史 / TodoList / 本节。
- 经验仓库：新增「搜索源不可信：软 404 与『过滤前必须重编号』」，并更新索引。

### 48.7 遗留风险

- 错误页特征靠启发式：非英文/非中文的错误页（如纯图片 404、SPA 白屏 200）识别不到。
- 在线校验默关闭，软 404 仍只能靠特征识别；开启后仍有 403/超时放行带来的误留。
- 检索**相关性**不在本轮范围（D3/D4 同批仍有 Fed/存储芯片等无关条目）——那是检索排序问题，另开。

---

## 49. v1.21.0 FR-013 追问澄清（方案 B，2026-11-06）

### 49.1 决策与口径（用户拍板，不再复议）

1. **触发面**：多值冲突为主 + 极窄缺参数白名单（`标准/额度/上限/目标/比例/期限`），白名单宁窄勿宽；
2. **命中即阻断当前轮**：只发一条模板反问，不发答案、零引用、不调模型、零 token；
3. **话术纯模板**；LLM 润色是 config 项（`clarify_llm_polish`）默认关；
4. **独立枚举 `route=clarify`**，不复用 `refuse` 挂标记位。

### 49.2 实现落点

| 文件 | 改动 |
|---|---|
| `src/guard/clarify.py`（新增） | `CLARIFY_ROUTE` / `PARAM_SLOTS` / `QUALIFIER_VALUES`；`detect_clarify`（先冲突后缺参）、`detect_multi_value_conflict`、`detect_missing_param`、`build_clarify_question`、`build_clarify_note` / `append_clarify_note`、`polish_clarify_question`、`is_instruction_question`、`parse_slot_whitelist` |
| `src/config.py` | 7 个 `clarify_*` 配置项（见 LLD §4），无写死魔数 |
| `src/agent/graph.py` | `State.route` / `State.clarify`；`classify_node` 内 `_clarify_action`；`clarify_node`（不调模型）；`route_decision` 六分支；kb/fallback 节点追加附注 |
| `src/api/chat.py` | `clarify_node` 映射 SSE 阶段 `generate`；final 组装保持不变（context 空 → `citations=[]`、`score=null`） |
| `frontend/src/views/ChatView.vue` | 新增 `clarify` 来源徽标「待补充信息 · 已暂停作答」 |
| `tests/test_clarify.py`（新增） | 15 条：判定器正反例、模板、附注开关、离线/异常降级、开关关闭 |

### 49.3 插入点与豁免（硬约束）

- 插入点在 V-01 `is_internal_org_question` 判定**之后**——内部组织问题仍走原拒答口径；
- `@mention` 与附件分支**显式豁免**（`mentions` / `attachment_docs` 非空直接返回 None）；
- 指令型提问（整理成表格/汇总/翻译/润色等）不反问；
- 赛事比分等实时信息经工具/联网分支，不触发澄清；
- 未动：V-01 拒答文案、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤与「过滤前重编号」。

### 49.4 降级路径（本轮修过的缺陷）

- 离线 / `clarify_mode="note"`：正常作答 + 末尾附注；`detect` 未命中时 `clarify` 为空 → 附注不出现；
- **判定器异常**：初版在 blocking 模式下仍会返回 `route=clarify`（自测发现）；已修为 `degraded=True` 强制走附注分支，不阻断作答；新增单测 `test_blocking_mode_degrades_to_note_on_detector_error` 守住；
- 代价（如实记录）：判定器持续异常期间，每条有检索结果的回答都会带一条通用附注。

### 49.5 演示库（构造样本·非真实业务数据，务必保留标注）

| 项 | 内容 |
|---|---|
| 样本 | `tests/fixtures/clarify/北京住宿标准-构造样本.md`（650 元/晚）、`上海住宿标准-构造样本.md`（900 元/晚）；首行「【构造样本·非真实业务数据】」 |
| 构建/清理 | `python tests/fixtures/clarify/build_demo_kb.py` / `... --cleanup`；离线模式拒绝构建 |
| 注册表 | 「演示库-FR013澄清（构造样本）」，collection `kb_clarify_demo`，4 片段，`enabled=1`，E2E/前端可选中 |
| 默认库 | `kb_collection` **28 片段**、`kb_FAQ_hezk` **2 片段**，验证前后计数一致 |
| 验证残留清理 | 已删 `memory` id 50–59 与 `fr013-*` 会话/审计/检查点行；演示库保留以便复现 |

### 49.6 验证结果（2026-11-06，已验证）

- `pytest tests -q`：**324 passed, 16 skipped**；
- `npm run build`：成功；
- `tests/e2e/run_e2e.ps1`：**16 passed**；
- 真实链路：演示库冲突问句 → `route=clarify`、0 片段、单条反问、0.9s；已限定城市 → `kb`；D1/D2 → `kb`；D5 → `refuse`；@mention/附件 → `kb`；比分 → `web`；判定器异常 → `kb` + 附注；
- API 级：`final.route=clarify`、`score=null`、`citations=[]`；`message_usage.route=clarify` 且 token 为空；`qa_record.refused=0`。

### 49.7 已知风险 / 遗留

- 判定器为启发式（维度词表 + 分数同档 + 片段取值抽取），非同义改写/多语言场景可能漏判；漏判只损失「追问」体验，不会误答；
- 缺参数白名单刻意极窄，覆盖面有限，扩充需按真实问题样本评估误触发；
- @mention 验证时发现「source 大小写不一致会导致 `$in` 过滤为空」——这是调用方传参问题（Windows 路径大小写敏感于 Chroma 字符串比较），非本轮改动引入；`_build_bm25` 在空语料时会打印降级 WARN，属既有 FR-026 降级路径，未改。

## 50 v1.22.0 FR-039 评测集管理界面化（2026-11-06）

### 50.1 变更清单

| 文件 | 变更 |
|---|---|
| `src/db.py` | `_DDL` 增 `eval_set` 表；`init_db` 空表时调 `_seed_default_eval_set`；新增 `list_eval_sets` / `get_eval_set` / `create_eval_set` / `update_eval_set` / `delete_eval_set` |
| `src/config.py` | `eval_set_max_items=200` / `eval_set_name_max_len=64` / `eval_question_max_len=500` / `eval_import_max_bytes=1048576` |
| `src/api/eval_sets.py`（新增） | 8 个 `/api/eval-sets` 接口，全部 `require_admin`；触发评测复用 `eval.metrics.run_eval` |
| `src/api/app.py` | 挂载 `eval_sets.router`（`prefix="/api/eval-sets"`，`tags=["eval"]`） |
| `frontend/src/views/ToolboxView.vue` | 第三页签「评测集」：列表 / 新建 / 编辑条目 / 删除 / 导入 / 导出 / 触发评测与逐题明细 |
| `tests/test_eval_sets.py`（新增） | 20 条：db 播种与 CRUD、401/403/404、CRUD、7 类 400、重名、导入导出互通、超限、坏 JSON、评测端到端、未知 kb |
| `tests/e2e/test_frontend_eval_sets.py`（新增） | 2 条：管理员新建→删除；员工 `/toolbox` 重定向且无页签 |
| `tests/e2e/test_frontend_p2.py` | 工具箱页签断言 2 → 3，并补「评测集」切换断言 |

### 50.2 数据与接口口径

- `eval_set`：`id` / `name` UNIQUE / `description` / `items_json` / `created_at` / `updated_at`；条目整体 JSON 存取，元素结构 = `data/eval_dataset.json`。
- 播种：仅当表为空且 `data/eval_dataset.json` 可解析时插入「默认评测集（可编辑）」10 题；文件缺失/解析失败跳过；删除后不自动重建。
- 8 接口：`GET/POST /api/eval-sets`、`GET/PATCH/DELETE /api/eval-sets/{id}`、`POST /api/eval-sets/import`、`GET /api/eval-sets/{id}/export`、`POST /api/eval-sets/{id}/run`。
- `run`：`kb_id` 可选（缺省 `cfg.collection_name`；不存在 404）；返回 `{hit_rate, refusal_accuracy, total, details[]}`，**不落库**。
- 校验：名称 1–64 且唯一、描述 ≤200、正向题必须有 `expected_section`（≤100）、拒答题该字段必须为空、条目/问题长度/导入体积上限走 `Config`。

### 50.3 前端

- 路由不变（`/toolbox`，`meta.admin`）；第三页签「评测集」员工端不可见，直连被守卫重定向 `/`。
- 视觉沿用主色 `#07c05f`、圆角 14/16px、白卡底与既有 `--zhiku-*` 令牌，无新增装饰语言。

### 50.4 验证结果（已验证）

- `pytest tests -q`：**344 passed, 16 skipped, 2 warnings in 193.19s**（新增 20 条）；
- `npm run build`：退出码 0；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed**（新增 2 条）；
- CLI `eval --offline --dataset data/eval_dataset.json`：10/10 PASS；
- 触发评测（离线夹具默认集）：`total=10`、`details` 长度 10。

### 50.5 未动 / 风险

- 未动：V-01 拒答口径、`citation_min_score_ratio=1.0`、v1.20.4 脏源过滤、v1.21.0 clarify 路由；`eval.dataset.load_dataset/save_dataset` 未改。
- 风险：`PATCH` 传空 `items` 数组视为「不改条目」（避免误清空）；如需支持清空到 0 题需另定口径。评测为同步执行，大库/多题会占用请求线程，后续如需可改异步任务。

## 51 v1.22.1 标签取证 + 必需块覆盖率 + V-01 补词（2026-11-06）

> 执行口径：**标签对不对由语料决定，不由指标决定**；指标变化只作观测，不表述为系统提升。

### 51.1 变更清单

| 文件 | 变更 |
|---|---|
| `data/eval_dataset_v2.json` | 66 号 `expected_section`：`Embedding 向量化` → `RAG 检索增强生成`（语料取证）；61 / 81 未改 |
| `src/eval/completeness.py`（新增） | `REQUIRED_BLOCKS`（4 题）/ `required_blocks` / `block_coverage` / `coverage_rate` |
| `src/eval/metrics.py` | `EvalReport.coverage / coverage_items`；`_judge` 写入逐题 coverage；`summary()` 与 `print_report` 输出 |
| `src/guard/refuse.py` | 新增 `_ORG_DATA_STORAGE`（组织 + 内部记录 + 仓储动作），补 88 号；原三分支未改 |
| `tests/test_eval_completeness.py`（新增） | 7 条：未登记、全中、缺块、Top-N 截断、chunk_index 退化、宏平均、登记表有效性 |
| `tests/test_v1203_audit_fixes.py` | 新增 2 条：V-01 新规则正反例；v2 全部正向题零误伤 |

### 51.2 标签取证结论

| 题号 | 处理 | 证据 | 结果 |
|---|---|---|---|
| 66 | **改** `Embedding 向量化` → `RAG 检索增强生成` | `data/AI产品知识库.md` chunk 2："RAG 的标准流程为：文档加载与切分、向量化入库……" | 最高分 0.4933–0.4950，**仍 < 0.50 仍 FAIL**；**标签修正不改变该题结果** |
| 61 | **保留** `2.3 ATS（ applicant tracking system ）优化` | `data/简历写作规范-resume-writing-standard.md` chunk 7："避免表格、图表、页眉页脚（ATS 可能无法正确解析）"；格式规范块 chunk 6 未进 Top-10 | 属**跨节完整性缺口 + 链路低分**，不硬改标签 |
| 81 | **保留** 拒答 | 28 块中**无"文档语言"内容**，最接近的是"支持 PDF、Markdown、TXT、Word 四种文档格式" | 原标签正确；记为**硬负例 + 能力边界** |

**81 的量化代价**：其最高分 0.7456 高于 21 条正向题；要拒掉它阈值至少提到 0.80，将**误杀 14 道正向题**（94.0% → 79.1%）。

### 51.3 必需块覆盖率口径

- 只登记**经语料取证**的同节多块 / 跨节题（42 / 61 / 67 / 68）；
- `coverage = found / required`；未登记题返回 `None`，**不计入分母**（单块题不参与）；
- `chunk_index` 缺失时按 section 退化匹配，避免加载器差异造成假性下跌；
- 实测 **87.50%（4 题）**：42 = 2/2、61 = 1/2（缺「格式规范」）、67 = 3/3、68 = 2/2。

### 51.4 短文本诊断（推翻旧假设，不改代码）

- Pearson r（块长度 vs rerank 分）= **-0.117**；rank1 块 <120 字均分 0.941，≥120 字 0.866 → **不存在「短文本系统性偏低」**；
- 28 号：同批次完整块 0.1756 → 短语 + 一句解释 **0.8735** → 块内多主题稀释；
- 47 号：完整块 0.0132 → 改写陈述句 **0.9112**；62 号完整块 0.0647 → 仅表格行 0.4317 → 表格竖线碎片化；
- 方案 A–E（问答对切分 / 块内二次切片 / 表格转陈述句 / 父子块 / 不改）只列在实验报告 §10.3，**待用户拍板**。

### 51.5 验证结果

- `pytest tests/test_eval_completeness.py tests/test_v1203_audit_fixes.py -q`：**22 passed**；
- `pytest tests -q`：**353 passed, 18 skipped, 2 warnings in 176.02s**；
- `npm run build`：退出码 0（`✓ built in 1.04s`，仅既有 chunk 体积告警）；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 38.93s**（真实前后端起服）。

### 51.6 未动 / 风险

- 未动：V-01 原有三分支与拒答文案、v1.20.4 脏源过滤、v1.21.0 clarify、v1.22.0 评测集接口、全部默认检索参数；
- 风险：`REQUIRED_BLOCKS` 依赖题面精确匹配，题面改写会使登记静默失效——已用单测 `test_registry_matches_real_questions` 守住；
- 覆盖率只覆盖 4 题，**不能**外推为全题集完整性。


---

## 52. v1.23.0 结构化切分重建（2026-11-06）

> 口径：根因修复，不为过测试改数据；`data/` 源文件一个字不动；指标下降如实报。

### 52.1 改动清单

| 文件 | 改动 |
|---|---|
| `src/document/structured_splitter.py`（新增） | `Block` / `Section` dataclass；`_parse_blocks`（标题 / 段落 / 列表 / 代码 / 表格识别）；`_build_sections`（标题栈建 section，不跨标题合并）；`_table_to_text`（2 列 → `- 首列：次列`，多列 → `- 列名：值；…`）；`_split_long_text`（仅超长段按句末 / 分号 / 逗号语义边界细切）；`_child_units`（短段合并到 `split_min_child_chars`）；`split_documents_structured`；`structured_split_from_config`；`structured_params`；`expand_to_parent` |
| `src/config.py` | 新增 `structured_split_enabled=True`、`split_child_target_chars=150`、`split_child_max_chars=200`、`split_child_overlap_chars=0`、`split_min_child_chars=100`、`split_table_as_text=True`、`parent_expansion_enabled=True`；`rerank_refuse_threshold` 0.50 → **0.39**（附实测依据注释） |
| `src/document/loader.py` | 新增 `.kbignore` 支持（glob + `#` 注释），`load_directory` 跳过匹配文件 |
| `data/.kbignore`（新增） | 排除 `_test_seed_*.md` 与 `faq.md`，保证默认库语料可复现 |
| `src/document/indexer.py` | `_with_chunk_index` 保留结构化切分自带的源内 `chunk_index`；缺省按 source 分组补号；ID 仍 `source::chunk_index` |
| `src/main.py` | `cmd_build` 按 `structured_split_enabled` 走结构化切分，日志输出 `structured_params` |
| `src/api/docs.py` | `_split_and_add` / `preview_split` 走结构化切分；`stages` / `params` 增加参数快照；预览 `chunk_index` 用 metadata 真值 |
| `src/agent/graph.py` | kb 节点在 `format_docs` 前 `expand_to_parent(doc, config.parent_expansion_enabled)` |
| `tests/fixtures/clarify/build_demo_kb.py` | 演示库按开关走结构化切分（4 → 6 块） |
| `src/eval/completeness.py` / `tests/test_eval_completeness.py` | 登记块随新切分调整：42 单块、61 `ATS#10`+`格式规范#8`、67 由 #1 改 #2 并保留 14/12、68 `ATS#12`+`格式规范#8`；测试同步 |
| `tests/test_structured_splitter.py`（新增） | 11 条：标题分节、表格、列表、代码、长段细切、父子块、`.kbignore` 等 |

### 52.2 切分规则（全部来自 Config，无写死魔数）

1. 标题（`#` ~ `######`）作为 section 边界，子标题归并到父 section 的 `section_path`，**不跨标题合并**；
2. 表格整块保留，转结构化文本后入库；`raw_content` 另存原表，便于核对；
3. 列表、代码块整块保留，不按字数硬断；
4. 仅当段落超过 `split_child_max_chars` 时按句末 / 分号 / 逗号语义边界细切，目标 `split_child_target_chars`；
5. 过短单元（< `split_min_child_chars`）与同 section 相邻单元合并，减少碎片；
6. 每个子块元数据：`source` / `section` / `section_path` / `chunk_index` / `parent_id` / `parent_index` / `parent_content` / `block_type` / `line_start` / `line_end`（表格另有 `raw_content`）。

### 52.3 父子块与引用溯源

- **子块检索**：向量 / BM25 / rerank 全部在子块上执行，定位细；
- **父块喂模型**：`expand_to_parent` 命中后把正文替换为 `parent_content`（= section 原文），**不改变条数、顺序、编号**；
- **引用不失真**：引用仍取子块的 `source + section + chunk_index`，用户可回到原文核对；父块只影响模型看到的上下文，不影响引用卡片定位。

### 52.4 重建结果

| 库 | 改前 | 改后 | 构成 |
|---|---|---|---|
| `kb_collection` | 28 | **45** | AI产品知识库.md 10→18；产品发布说明.txt 1→2；产品发布说明.docx 1→1；简历写作规范 16→24（paragraph 8 / code 3 / table 4 / list 9） |
| `kb_FAQ_hezk` | 2 | **2** | faq.md 两个 section 各 1 块 |
| `kb_clarify_demo` | 4 | **6** | 构造样本每份 2→3 块 |

45 块 block_type：paragraph 29 / list 9 / table 4 / code 3；表格 4 块全部整块，无竖线碎片。

### 52.5 评测对照（89 题，同一模型）

| 指标 | 基线（28 块 / 0.50） | 改后（45 块 / 0.50） | 改后（45 块 / 0.39） |
|---|---|---|---|
| 命中率 | 0.940299（63/67） | 0.940299 | **0.970149（65/67）** |
| 拒答准确率 | 0.954545（21/22） | 0.954545 | 0.954545 |
| Top-1 | 0.985075 | 0.985075 | 0.985075 |
| MRR@10 | 0.992537 | 0.992537 | 0.992537 |
| 必需块覆盖率 | 0.875 | 0.666667 | 0.666667 |

关键题：

| 题号 | 基线 Top-1 / 分数 | 改后 Top-1 / 分数（0.39） | 结论 |
|---|---|---|---|
| 28 | `拒答机制#7` 0.290307 | `拒答机制#14` **0.457678** | FAIL → **PASS** |
| 47 | `格式规范#6` 0.224686 | `格式规范#8` 0.276363 | 仍 FAIL |
| 61 | `踩坑记录#13` 0.162863 | `ATS#10` **0.082355** | Top-1 已到正确节，仍 FAIL；覆盖率 0.5 |
| 62 | `格式规范#6` 0.588279 | `格式规范#8` **0.435615** | PASS（0.50 下 FAIL） |

其余变化：66 FAIL → PASS（0.495039 → 0.706069；Top-1 由 `RAG#2` 变 `Embedding#6`）。

### 52.6 阈值重标

| 参数 | 结论 | 依据 |
|---|---|---|
| `rerank_refuse_threshold` | **0.50 → 0.39** | 负样本主体上界 0.3335（77 号），硬负例 0.7924（81 号无法拒）；正样本低尾 61=0.0824、47=0.2764、62=0.4356、28=0.4577；取分隔带中点 ≈0.385。区间 (0.3335, 0.4356) 内结果等价，0.50 与 0.39 拒答正确率同为 21/22，但 0.50 多误伤 28/62 |
| `citation_min_score_ratio` | 维持 1.0 | 正向 67/67 保留正确 section，平均 1.37 条引用；放宽不增覆盖率 |
| `hybrid_candidate_k` | 维持 16 | 8 时 pool_recall 0.9851，12 起 1.0 饱和；24/32 无增益 |
| `rrf_k` | 维持 60 | 16 候选档位下实测无影响 |

### 52.7 诚实失败项

1. **47 仍 FAIL**：Top-1 已正确（`格式规范#8`），分数 0.276363 仍低于 0.39——切分解决定位，不解决短文本打分；
2. **61 仍 FAIL 且分数下降**：Top-1 由错→对（`ATS#10`），但 0.082355 < 改前 0.162863，rerank 对简历类列表块系统性偏低；
3. **覆盖率 0.875 → 0.666667**：67 缺 `引用与溯源#12`、68 缺 `格式规范#8`（细粒度后 top4 容纳不下多节证据），42 仍 1.0、61 仍 0.5；未调整分母掩盖；
4. **62 分数余量变小**：0.588279 → 0.435615，0.50 下会 FAIL；
5. **66 Top-1 由对变错**：`RAG#2` → `Embedding#6`，靠节排名 2 + 阈值 0.39 通过；Top-1 总数不变（66/67）。

### 52.8 验证

- `pytest tests -q`：**366 passed, 18 skipped, 2 warnings in 273.90s**；
- `npm run build`：退出码 0，`✓ built in 11.18s`；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 53.62s**（`/api/health` → `{"status":"ok","offline":false}`，前端 5173 → 200）。

### 52.9 未动 / 风险

- 未动：V-01 口径、v1.20.4 脏源过滤、v1.21.0 clarify 行为、v1.22.0 评测集接口口径；
- 仅调 `rerank_refuse_threshold`，其余检索参数保持并附扫描依据；
- 风险：块数增加带来更多干扰项，覆盖率已实测下降；61/47 的低分属 rerank 能力边界，建议下一步做拒答多信号重构（Top-1 分数 + 节内一致性 + 覆盖率 + 负样本特征），本轮不实施。

## 53. v1.23.1 时效锚词分话题 + get_weather 真实数据源（2026-11-06）

### 53.1 背景与取证

用户实测提问「今天重庆两江新区天龙石路气怎么样」（笔误漏「天」）答非所问，输出围绕一场两江新区足球赛报道。三段取证链（qa_record id=365 + serve 日志 08:58:42–08:58:54）：

1. **笔误** → 工具意图正则 `(天气|气温|下雨)`（`tools.py` `_TOOL_PATTERNS.get_weather`）未命中 → 走知识库检索；
2. 知识库未命中 → 混合类型转全网（日志 `意图路由 → 全网搜索`，**实际联网拿到 10 来源 7489 字，不是没联网**）；
3. `web_search` 的 v1.19.0 时效增强把「今天」判为时效问法后**无条件追加「赛果 比分 战报」锚词 + news 主题 + 赛果排除词**——天气页不是新闻，唯一召回为搜狐足球赛报道；模型如实标注「未查到天气，仅有比赛报道」。

另用正确问法「重庆两江新区今天天气怎么样」复测：正确路由 `get_weather`，但该工具是静态演示表（5 城，无重庆）——第二层缺陷：演示数据不含用户所在城市。

### 53.2 方案与拍板

三方案交用户拍板：A 锚词分话题（**采纳**）+ B 天气演示表补重庆（升级为 **真实数据源 Open-Meteo**，用户明确「我要真实可用」）+ C 笔误正则（**拒绝**，过拟合）。概念澄清：ChatGPT/Kimi 等一切实时信息均来自函数调用（Function Calling），本项目 `web_search`（Tavily）本就真实；`get_weather` 演示表是 FR-038 离线可测的取舍，本次升级为「在线实况 + 离线/失败降级演示表」。

### 53.3 代码变更（`src/agent/tools.py`）

| 项 | 内容 |
|---|---|
| `_SCORE_TOPIC_RE` / `_is_score_topic` | 赛果类话题识别（赛事/联赛/比分/电竞…纯函数）；仅命中才做 v1.19.0 全量增强 |
| `_expand_recency_query` | 仅赛果话题追加「赛果 比分 战报」；天气/新闻原样返回 |
| `exclude_terms` | 赛果话题 5 词全量；非赛果收窄 `[前瞻, 预测]` |
| `_inject_recency_hint` | 仅赛果话题注入（「完赛优先 / 0:0 壳页」是赛果语境口径） |
| `_RECENCY_QUERY_RE` | **不变**——时效判定与 news+days=2+12 条召回窗口对天气/新闻仍生效 |
| `_WEATHER_GEO` | 城市 → (纬度, 经度) 7 键：演示 5 城 + 重庆 + 重庆两江新区 + 两江新区 |
| `_WMO_TEXT` | WMO weather code 22 档中文映射（0 晴 / 61-67 雨 / 95-99 雷阵雨…） |
| `_fetch_open_meteo` | Open-Meteo current 接口（免密钥）；任何异常/缺字段 → warning 留痕返回 None |
| `get_weather` | 未知城市引导（城市表 7 键）→ 离线（`cfg.offline`）不发请求直接演示表（FR-038）→ 在线 `_fetch_open_meteo` 实况 → 失败回落 `_weather_demo_text`（输出与旧版逐字一致，FR-026） |

### 53.4 测试

- 新增 `tests/test_v1231_weather_anchor.py` **15 条**（锚词分话题 6 / get_weather 实况与降级 5 / Open-Meteo 客户端 4）；
- 更新 `tests/test_weknora_v119x_p1.py` 时效用例 1 条（新闻话题断言反转：无锚词 / 排除词收窄 / 无时效提示；旧断言「一切时效问法都有锚词」正是本次修掉的行为）；
- 影响面 `87 passed`；全量 `pytest tests --ignore=tests/e2e` = **383 passed, 2 warnings in 193.56s**；
- `npm run build` / E2E 沿用 v1.23.0（本轮未改前端）；
- 实跑：`get_weather('重庆两江新区')` = 「阴，气温 16.8℃，风速 4.4km/h，湿度 94%（数据源：Open-Meteo 实况）」。

### 53.5 文档

LLD §6.15（签名 + 口径 + 拍板记录）/ 测试计划 §19 / 测试用例 §43（TC-042-01~15）/ README 版本头与版本历史。

### 53.6 未动 / 风险

- 未动：`_RECENCY_QUERY_RE`、`_WEATHER_DEMO` 5 城与输出文案、检索阈值、V-01 / clarify / 评测接口口径；
- 风险 1：Open-Meteo 为第三方免费服务，无 SLA——已有降级演示表兜底，但极端情况在线天气会静默回演示数据（输出带「数据源」标注可辨别，降级输出无标注）；
- 风险 2：`_SCORE_TOPIC_RE` 词表覆盖不了的新赛事叫法会走「非赛果」分支（少锚词，宁窄勿宽，与 clarify 同哲学）；
- 后续可选：工具意图正则对「气怎么样/温如何」类笔误的容错（本轮已拒绝，过拟合）；get_current_time / query_employee 同款真实化不在本轮范围。

## 54. v1.24.0 双覆盖率 + 表格重排补偿 + 拒答多信号合议（2026-11-06）

### 54.1 背景

用户一次性提出三项工程正确性改造，明确「不接受为指标好看的做法」：①旧 `block_coverage` 统计 topN 是否含必需块，但真正喂模型的是 `prune_low_score` 之后的结果，指标失真（本轮 66.67%→100% 是假象）；②重排输入只有孤立子块，表格块丢章节语义；③81 号硬负例 Top-1 0.79，单阈值拒它必误杀正向题。

### 54.2 代码变更

| 文件 | 变更 |
|---|---|
| `src/eval/completeness.py` | 新增 `usable_block_coverage(scored, required, threshold, ratio=1.0, refused=False)`：先按 `prune_low_score` 过滤，再复用 `block_coverage`；返回附 `kept` / `candidates`；`coverage_rate` 支持口径字段名 |
| `src/eval/metrics.py` | `EvalReport` 增加 `usable_coverage` / `usable_coverage_items`，保留 `coverage` 为候选口径；`_judge` 同时产出 `candidate_coverage` / `usable_coverage` / `refuse_signal`；`summary()` 与 `print_report` 并列输出两口径 |
| `src/retrieval/hybrid.py` | 新增 `_rerank_text(doc, cfg)`：仅 `block_type=table` 拼 `路径：<section_path>\n`；`rerank` payload 用拼后文本，返回仍映射原始 `Document` |
| `src/guard/refuse.py` | 保留 `should_refuse`；新增 `scope_attribute` / `_scope_terms` / `scope_attribute_miss` / `should_refuse_multi`；审计 `by ∈ score/disabled/high_confidence/scope_miss/none` |
| `src/agent/graph.py` | `State.scope_refuse`；kb 分支在 V-01 之后、`prune_low_score` 之前做合议，命中 `route=refuse` / `context=[]`；附件与 `@` 限定时跳过 |
| `src/config.py` | `rerank_section_prefix_enabled=True`、`refuse_multi_signal_enabled=True`、`refuse_scope_max_score=0.95`、`refuse_scope_grounding_min=0.5`、`refuse_scope_attributes` |

### 54.3 双覆盖率实测

| 口径 | 数值 |
|---|---|
| 候选覆盖率（旧） | **79.17%（19/24 块，4 题登记）** |
| 可用覆盖率（新） | **54.17%（13/24 块）** |

逐题：42 1/1 → 1/1；61 1/2 → **0/2**（整题被拒答，旧口径仍算覆盖）；67 2/3 → 2/3（缺失块从未进候选）；68 2/2 → **1/2**（`格式规范#8` 0.3852 被过滤）。表格前缀落地前候选为 66.67%，可用同为 54.17%。

### 54.4 重排补偿实验与落地

- 实验前判据：目标题跨阈 + ≥10 道对照变化 ≤0.004 + 负样本不越阈。
- **全块拼路径：否决**（77 0.3327→0.4019 越阈；14 0.6674→0.5775）。
- **仅表格拼路径：落地**。47 0.2764→**0.8362**、62 0.4356→**0.9061**、68 目标块 0.1788→**0.3852**（差 0.0048 仍不过）、61 0.0824→0.0841（仍拒）、77 0.3365 仍拒、81 不变；对照最大变化 -0.0019。
- 全量：命中率 97.01%→**98.51%**，拒答正确率不变，候选覆盖率 66.67%→**79.17%**，可用覆盖率不变。

### 54.5 多信号拒答

- 门槛：基础 0.39（最高优先）→ 开关 → 0.95 高置信豁免 → 「支持类问法 + 维度词缺失 + 其余主题词覆盖 ≥0.5」→ `scope_miss`。
- 依据：67 正向中 42 道 Top-1 ≥0.95；81 为 0.7903 在带外；81 主题词覆盖 0.75；正向 0 道含维度词；覆盖 <0.5 的 7 道均不含维度词。
- 否决信号：`same_section`（81=2/4、正向最小 1）、`gap`（81=0.0747、正向有 0.0001）、可用覆盖率（拒答前未计算，循环论证）——只入审计。
- 验收：81 `by=scope_miss`；拒答 **100%（22/22）**；正向 **98.51%（66/67）**、**零新增误伤**；V-01 / clarify 不变；开关回退单测通过。

### 54.6 验证

- `pytest tests -q`：**400 passed, 18 skipped, 2 warnings**（383 + 17）；
- `npm run build`（frontend）：退出码 0，`✓ built in 995ms`；
- `tests/e2e/run_e2e.ps1 -q`：**18 passed in 41.10s**（首次因前端未启动 18 skipped，启动 5173 后补跑）。

### 54.7 诚实失败项

1. **61 号仍误拒**（0.0843，`by=score`），既有问题，本轮未修复；
2. **68 号可用覆盖率仍 1/2**（`格式规范#8` 0.3852 < 0.39），未通过降阈值硬修；
3. **全块拼路径方案被否决**，不保留为暗开关；
4. **维度词表是覆盖面边界**：词表外的近域负例（如「支持哪些数据源」）不会触发合议，需扩充配置而非抬阈值；
5. **Top-1 绝对值跨设置不稳**（81：0.7110 @ top_n=32 vs 0.7903/0.7856 @ top_k=4），规则只用 0.39/0.95 两条边界，不依赖绝对值比较。

### 54.8 未动 / 风险

- 未动：`data/` 源文件、v1.20.4 脏源过滤、v1.21.0 clarify、v1.22.0 评测集接口口径、`rerank_refuse_threshold=0.39`；
- 风险：表格前缀对表格块普遍加分（48 号对照也 +0.2213），若未来出现「表格块与问题措辞高度相似但主题不符」的负例，前缀可能推高其分数；本轮 77 号仍拒，但样本有限；
- 临时脚本 `_tmp_dual_cov.py` / `_tmp_rerank_prefix.py` / `_tmp_signals.py` / `_tmp_stats.py` / `_tmp_pos_table.py` 已清理，原始数据保留在 `docs/审查-review/v1.24.0-*/`。

## 55. v1.23.2 get_weather 全国地区支持（2026-11-06）

> 注：并行会话的 v1.24.0 已占 §54；本节顺延 §55。版本线：v1.23.2 基于 v1.23.1，与 v1.24.0 为同日并行交付，master 合流后以 commit 历史为准。

### 55.1 背景

用户反馈 v1.23.1 天气工具仅 7 键，「不能查询中国所有地区的天气，请优化」。

### 55.2 地理编码选型取证（写码前实测）

| 候选 | 实测 | 结论 |
|---|---|---|
| Open-Meteo Geocoding 中文 | 地级市命中（成都/乌鲁木齐）；**区县缺失**（两江新区/垫江县/九龙坡区无结果）；拼音同名误配（九龙坡→云南镇、腾冲→广东、香格里拉→河北社区） | 不可作唯一源 |
| Nominatim (OSM) | 5 连超时 | 不可用 |
| 高德/百度 | 需 API key | 违背零密钥口径 |
| **AreaCity ok_geo.csv** | 省市区 3635 行、坐标齐全（台港澳区县 EMPTY） | **采纳：离线内置** |

产物：`data/cn_geo.json`（**3257 条**：34 省级 + 392 地级 + 2831 区县级，289 KB；源 release 2025.251231.260403）。

### 55.3 实现要点（`src/agent/tools.py`）

- `_load_geo_table`：懒加载 + 路径限定 `cfg.data_dir_abs`（对齐 `/api/docs/{source}/file` 口径）+ 缺失/损坏 WARN 降级 7 键；
- `_normalize_region_name`：剥「特别行政区/自治区/…/省市区县旗」后缀重试；无后缀名补「市/县/区」变体（「深圳」→「深圳市」）；
- `_region_significance`：同名消歧——`_MAJOR_CITIES`（24 城）出现在路径优先 + d=1 优先；「南山区」→ 广东省深圳市（非鹤岗）；
- `_resolve_region` 四层：精确名（含候选变体）→ 全路径包含 → **组合拆分**（「深圳南山区」= head 市 + tail 区；直辖市 d=0 亦作 head：「重庆两江新区」）→ 名称前缀；
- `get_weather`：未知地区示例引导；Open-Meteo 失败 → 演示表城市（路径末段剥后缀基名匹配）回演示串，其余**如实「暂时不可用」**；离线零请求（FR-038）；回答带全路径供辨别。

### 55.4 测试与文档

新增 `tests/test_v1232_weather_nationwide.py` 22 条；按全国口径更新 v1.23.1/test_agent_tools 断言 6 条；全量 pytest **421 passed**（221.19s）；LLD §6.16 / 测试计划 §21 / 测试用例 §45 / README 版本历史。

### 55.5 风险与未动

- `cn_geo.json` 静态快照——行政区划变更（撤县设区等）需重新生成（生成过程脚本未入库，如需固化为 CLI 再拍板）；
- Open-Meteo 免费限流（~10k 次/日）演示场景足够；
- 未动：`_WEATHER_DEMO` 5 城与文案、v1.23.1 锚词分话题口径、检索/评测全链路（v1.24.0 并行会话域）。

---

## 56. v1.25.0 61 号根因诊断 + 拒答判据去词表化可行性（2026-11-06）

### 56.1 61 号诊断：判定 (d)，不修

问句「简历排版和 ATS 兼容之间要注意哪些冲突？」（期望节 2.3 ATS 优化）逐层取证：

| 段 | 实测 |
|---|---|
| 向量 | `ATS#10` 未进 top16（`vec_rank=None`） |
| BM25 | 第 8 名（3.2508） |
| RRF | 第 14 名进 rerank（27 候选） |
| rerank | **全候选第 1 名，但只有 0.0824**；同节 #9=0.0069、#11=0.0010、#12=0.0067 |
| 同节整节最高 | 0.0824（全部 < 0.39） |
| 换问法（同块） | 「ATS 优化有哪些注意事项？」0.9784；「简历中应避免哪些格式以免 ATS 解析失败？」0.9495 |
| 父块全文 | 0.2477（仍 < 0.39） |
| 拼接引导句 | 0.0249（反而降分） |

逐词对照：「排版/兼容/冲突/注意/之间」在目标块与整节均**不存在**；答案事实（避免表格/图表/页眉页脚/两栏布局）在块内。
判定：(a) 排除（标签正确）、(b) 排除（内容在）、(c) 排除为根因（拼引导句降分、父块仍低分）、**(d) 成立**——reranker 对该查询措辞的绝对分校准失效，属模型能力边界。
非根因缺陷登记：`ATS#9`/`#11` 是悬空引导句块（切分形态问题），本轮不修。

### 56.2 拒答去词表化：结论「无法完全去词表化」，不改代码

测试面：67 正向 + 22 原负向 + 12 词表外远域（N1–N12，Top1 0.0006–0.2396，基础阈值已拒）+ 10 词表外近域（H1–H10，Top1 0.4285–0.9606，现状 **0/10 拒答**）。

| 方案 | FP（新增误伤） | NEG | EASY | HARD |
|---|---|---|---|---|
| A 现状（阈值 + 词表） | 0 | 22/22 | 12/12 | 0/10 |
| B 纯覆盖率 τ=0.40 | 0 | 0/22 | 0/12 | 0/10 |
| B 纯覆盖率 τ=0.80 | 14 | 1/22 | 0/12 | 7/10 |
| C 词表∪（cov≥0.67 & 缺名词） | 3 | 0/22 | 0/12 | 2/10 |
| C 严格判据 g=0.67 | 2 | 0/22 | 0/12 | 1/10 |

零误伤点最多 0/10，**硬门槛不达标**；覆盖率只判断「词是否出现」，H5/H6/H8 覆盖率 1.00 仍无答案（关系缺失），H10 0.9606 被高置信带豁免。故**不替换词表、不改 `src/guard/refuse.py` 与 `refuse_scope_attributes`、不调阈值**，边界写入 README「能力边界」小节。

### 56.3 本轮改动文件

- 新增 `docs/审查-review/v1.25.0-issue61/report.md`
- 新增 `docs/审查-review/v1.25.0-refuse-generic/report.md`（数据：`raw.json` / `raw_near.json` / `corpus.json`）
- 修改 `README.md`（新增「能力边界（v1.25.0 实测记录）」）
- 修改 `docs/计划-plan/TodoList.md`（v1.25.0 版本记录）
- 修改本文件（§56）
- **无 src/ 与 tests/ 改动**

### 56.4 回归实测

- `pytest tests -q`：**421 passed, 18 skipped**（198.65s）
- `npm run build`：**✓ built in 1.15s**（chunk 体积警告为既有）
- `tests/e2e/run_e2e.ps1`（前端 5173 + 后端 8000）：**18 passed**（38.06s）

### 56.5 风险与未动

- 词表外近域问题仍会作答（能力边界，非缺陷修复项）；
- 未动 `data/`、v1.20.4 脏源过滤、v1.21.0 clarify、v1.22.0 评测集接口；
- 未动并行会话域：`src/agent/tools.py`、`data/cn_geo.json`、weather 测试、LLD、开题报告。

## 56. v1.23.3 工具完整性补齐（2026-11-06）

### 56.1 背景与拍板

工具清点（§55 后）确认两处不完整：`query_employee` 静态演示表、计算器 MCP 未被默认智能体装载；对照主流 AI 产品缺日期运算/汇率/单位换算。用户四项全选拍板（修复现有 + 三新工具）。

### 56.2 变更明细

| 项 | 内容 |
|---|---|
| `employee` 表 | v1.23.3 建表（name UNIQUE + 部门/职务/分机/手机/邮箱）+ 空表播种 4 人；工具读库、库异常回退静态 `_EMPLOYEES`（FR-026）；管理端 CRUD 留待拍板 |
| 种子 v8 | 数据分析师：tools 追加 date_calc/exchange_rate/unit_convert + mcp_servers 追加 {"service_id":3}（SSE 计算器）；INSERT 直接落 v8（含 mcp_servers 列）；只追加不清空；`SELECT` 补 mcp_servers 列（曾漏致 IndexError，已修） |
| `date_calc` | today/diff/add/weekday；`_DATE_INPUT_RE` 兼容 YYYY-MM-DD / YYYYMMDD / 中文日期（分隔符可选，曾漏紧凑形态，已修）；纯离线 |
| `exchange_rate` | open.er-api.com 免密钥；失败**如实报错不编数**（汇率错答比不答更糟，无演示降级） |
| `unit_convert` | 五族换算表 + 温度三向公式（-40C=-40F 边界）；未知单位列支持清单 |
| 意图正则 | date_calc 含 `\d+天(后|前)` 数字形态（「1000天后是哪天」，曾漏，已修）；exchange_rate 配币种词防「换算」误吞；unit_convert 需单位词或「等于多少」 |
| 工具描述 | get_weather 目录描述同步全国口径（上轮遗留） |

### 56.3 测试与实跑

新增 23 条全过；全量 **458 passed**（257.68s）。实跑：李娜（分机 8032）、+100 天=2027-02-14 星期日、100 USD=668.2525 CNY、100 磅=45.3592 公斤。

### 56.4 风险与未动

- 计算器 MCP 需手动 `python mcp_calc_server.py`（README 运行方式已补）；未启动时该智能体 MCP 装载失败自动降级（v1.19.2 隔离口径）；
- 汇率数据为每日更新免费源（非实时分钟级），如实标注更新时间；
- 未动：检索/评测链路（v1.24.0 并行会话域）、employee 管理端界面（待拍板）。

## 57. v1.26.0 知识库查询改写门禁（FR-048，2026-11-06）

### 57.1 背景与目标

61 号同一块语料换措辞：原问法 0.0824 拒答、「ATS 优化有哪些注意事项？」0.9784 作答。根因是 Cross-Encoder 对「口语评价性框架 ↔ 条目式规范文本」的低估，属措辞敏感的系统性风险。目标：不调阈值、不改 V-01 与 clarify，仅对已判定拒答的知识库问题补一次文档式改写重检索。

### 57.2 实验与选型（判据先写死）

四组：A 不改写 / B 单次改写 / C 多查询扩展（RRF）/ D 关键词扩展。门禁策略实测：

| 组 | 正向 | 负向 | H1–H10 被作答 | 同义跨阈 | 61 号 | 结论 |
|---|---|---|---|---|---|---|
| A | 66/67 | 22/22 | 0/10 | 4/10 | 0.0843 | 基线 |
| B | **67/67** | **22/22** | 0/10 | **8/10** | **0.8198** | **采纳** |
| C | 67/67 | 22/22 | 0/10 | 8/10 | 0.5101 | 不采纳（p95 +293%） |
| D | 67/67 | 17/22 | 0/10 | 10/10 | 0.6167 | 淘汰（5 条负向放行） |

D 放行明细：N72 0.0008→0.9804、N77 0.3343→0.8349、N78 0.0138→0.9009、N79 0.0331→0.8795、N81 0.7924→0.9618。B 统一策略误伤 P33（0.9698→0.3420）、P56（0.9322→0.0443）；门禁策略下二者不触发扩展，误伤归零。

### 57.3 变更明细

| 文件 | 内容 |
|---|---|
| `src/qa/query_expand.py`（新） | `EXPAND_SYSTEM_PROMPT`（三条可验证改写依据）、`_clean`（去前缀/引号/取首行）、`expand_query`、`expand_and_retrieve` |
| `src/agent/graph.py` | `classify_node` 在 clarify 之后、兜底之前插入扩展分支；仅 `refused` 且无附件/无 `@mention` 时触发；改写后二次 `should_refuse_multi`，未拒才改走 kb |
| `src/eval/metrics.py` | `_judge` 同口径接入：仅拒答后扩展，改写未拒才替换 `scored/metric/threshold/refused/refuse_signal` |
| `src/config.py` | `query_expand_enabled=True`、`query_expand_timeout_s=8.0`、`query_expand_max_chars=120`；`get_chat_model` 支持 `timeout` 覆盖 |
| `tests/test_v1260_query_expand.py`（新） | 14 条：开关/离线/空问/异常降级、清洗、超长、等价、参数透传、图路由抬升、关闭回退 |

### 57.4 成本与边界

- 单条扩展请求 p50 1.00s→2.03s（+103%）、p95 1.31s→2.32s、+230 LLM tokens；仅作用于被拒请求（89 题中 23 道），折算整体约 +0.27s / +26%；
- 同义问法 S6（0.0385）、S8（0.2816）仍未跨阈；C 能修 S8 但延迟不可接受；
- H1–H10 仍 0/10 被作答，未制造伪匹配；v1.25.0 词表外近域边界不变；
- 关闭 `query_expand_enabled` 完全回退。

### 57.5 回归实测

- `pytest tests -q --ignore=tests/e2e`：**458 passed, 0 failed**（256.07s）
- `npm run build`：**✓ built in 1.13s**（仅既有 chunk 体积告警）
- `tests/e2e/run_e2e.ps1`：**18 passed**（41.14s）

### 57.6 未动

`data/`、v1.20.4 脏源过滤、v1.21.0 clarify、v1.22.0 评测集接口口径、V-01 判据均未改动；未下调任何阈值。

## 57. v1.23.4 python_repl 代码执行（2026-11-06）

### 57.1 背景与拍板

§56 工具全景清点后用户追问「代码解释器/执行呢」。三方案征询（AskUserQuestion 超时未响应）→ 按预置推荐 **方案 A：本地沙箱子进程** 实施（纯离线可测、零外部依赖、毕设演示够用）；方案 B（并入计算器 MCP Server）/ C（论文展望）记录 LLD §6.18 备查。

### 57.2 实现与踩坑

- **双层安全**：① AST 静态闸——import 白名单 14 标准库（math/statistics/datetime/json/re/random/decimal/fractions/itertools/functools/collections/string/textwrap/unicodedata）、禁 open/eval/exec/compile/`__import__`/input、禁 os/sys/subprocess/socket/urllib/requests/http/pathlib/shutil/glob/ctypes/pickle/threading/multiprocessing/signal/builtins 出现于任何 Name/Attribute；② 执行隔离——`subprocess.run([python, -I, -X, utf8, -c, code], timeout=5)`，`-I` 隔离无用户 site-packages；
- **踩坑 1**：Windows 子进程 print 中文乱码（GBK 控制台）——`-I` 模式**忽略 PYTHONIOENCODING**，env 注入无效；解法 `-X utf8` 标志；
- **踩坑 2**：「算一下 2 的 100 次方」正则 `算.{0,8}次方` 未命中（含数字 6 字+空格）——扩为 `{0,12}` 并追加裸词表 `(次方|阶乘|斐波那契|素数|质数)` 兜底；
- **安全边界（如实）**：白名单模块的未知子属性（math.os 不存在但 AST 无法判定）由运行时 AttributeError 兜底；逃逸面 = 白名单模块恰好内含危险属性，实测不存在；
- 输出截断 4000 字符；无 print 单表达式自动补 print（REPL 语义）；超时/错误/无输出友好提示。

### 57.3 测试与文档

新增 `tests/test_v1234_python_repl.py` 16 条；全量 **483 passed**（227.53s）；LLD §6.18 / 测试计划 §23 / 测试用例 §47 / README。装载方式：智能体管理勾选 `python_repl`（种子 v8 已发布，不动）。

## 58. v1.27.0 可答性判定 + 延迟治理（FR-050，2026-11-06）

### 58.1 背景与目标

v1.25.0 留下的 10 条词表外近域题（H1–H10）**覆盖率 1.00、Top-1 全部高于阈值、证据里没有答案槽，却 0/10 拒答**——这是会给出错误信息的高危缺口，优先于任何指标优化。目标：在 V-01 / clarify / 拒答合议 / 查询改写**之后**、生成**之前**加一道「证据是否真的包含答案」的闸门。

### 58.2 判据（先写死再跑）

**可答 ⇔ 证据 E 中存在至少一处显式陈述，直接支撑问题所问的「答案槽」。**

- 答案槽 = 问题真正要的那一个事实（数值 / 路径 / 名单 / 名称 / 格式 / 步骤 / 主体 / 原因），不是「话题」；
- 显式陈述 = 从原文可直接读出，允许一步不引入外部知识的等价改写；
- 三类不算可答：槽缺失（只覆盖话题）、槽错位（给的是别的对象的值）、只能靠常识补全。
- **不用词覆盖/分数**：H1–H10 的分数已饱和在 0.43–0.96，H10 更在 0.95 高置信带；唯一有区分度的信号就是「证据是否陈述了答案槽」，且与引用真实性是同一件事。
- **不用规则词表**：答案槽是开放集合，规则必然越补越长。

### 58.3 模型选型（数据说话）

| 模型 | 正向误拒 | H 拒答 | p50 | p95 | 结论 |
|---|---|---|---|---|---|
| **Qwen2.5-14B-Instruct** | **0/67**（补规则后） | **9/10** | **489ms** | **663ms** | **采纳** |
| Qwen2.5-32B-Instruct | 2/67 | 9/10 | — | 1521ms | 淘汰（无收益 + 慢） |
| Qwen2.5-7B-Instruct | 5/67 | — | — | 2104ms | 淘汰（误拒） |
| deepseek-chat | 0/67 | 10/10 | 754–770ms | — | 淘汰（p50 超门槛） |

采样 `temperature=0`、`max_tokens=48`、`timeout=3s`，只输出一行 JSON `{"answerable":…,"missing":"…"}`；**进程内按 (model, base_url, key, max_tokens, timeout) 缓存 ChatOpenAI 实例**（复用 httpx 客户端，省掉每请求 TLS 握手，实测省 100–200ms）。

### 58.4 触发位置与豁免

`classify_node` 判 `route == kb` 之后、`kb_node` 之前插入 `answerability_node`。

| 分支 | 判定 | 理由 |
|---|---|---|
| 附件在场 | **豁免** | 用户已显式指定答案来源，判定不得越过用户资料 |
| `@mention` | **不豁免** | @ 只限定检索范围，不保证范围内有答案 |
| V-01 / 严格库 / clarify / 拒答 / 兜底 | 不执行 | 前序已有结论 |
| 查询改写命中 | 执行 | 改写只改检索请求，不改「证据是否有答案」 |

### 58.5 误拒取舍与降级

- **边界偏可答（fail-open）**：硬门槛是 67/67 不许掉，拒答对用户是多一次操作，误答被引用约束兜住；H 的验收本就是 ≥7/10，已留漏拒余量。
- **判定不可用 → 不拒**：关闭开关 / 离线 / 超时 / 异常 / JSON 解析失败，一律回退 v1.26.0 已验收行为（67/67、22/22）。若降级为拒答，一次模型抖动会把全站问答变成全量拒答，属可用性事故。

### 58.6 实测结果（123 题 = 67 正 + 22 负 + 10 H + 24 留出）

| 指标 | A0（关） | A2（开） | 门槛 | 结论 |
|---|---|---|---|---|
| 正向作答 | 67/67 | **67/67** | 不许掉 | 达标 |
| 原负向拒答 | 22/22 | **22/22** | 全部拒 | 达标 |
| H1–H10 拒答 | 0/10 | **9/10** | ≥7 | 达标 |
| 留出集（基线可答 15） | 0/15 拒 | **13/15 = 86.7%** | 报告 | 达标 |
| 判定延迟 | — | p50 **489ms** / p95 **663ms**（max 1504ms） | p50 增量 ≤600ms | 达标 |
| 端到端 | p50 944ms | p50 1511ms（**+567ms**；配对增量 p50 **430ms**） | ≤600ms | 达标 |
| token | — | 输入合计 71,548（均 778）、输出 903（均 9.8），92 次判定 | — | — |
| 引用真实性 | — | 66/66 通过 | 0 例错配 | 达标 |

**H6 判可答属正确**：语料踩坑记录确有「导出 PDF 后多设备检查」，PDF 是真实导出格式，不是漏拒。
**留出集 2 条漏拒**：①「每块保留的元数据字段名是什么」（语料写了来源文件与节标题、没写字段名）；②「块大小 800→600 依据的指标是什么」（语料写了经评测调优、没写指标）。按既定 fail-open 取舍放行，**不改判据凑数**。

### 58.7 并行度分析（结论：无可并行对象）

- 与 `prune_low_score` / 引用编号 / 记忆读取并行：这些合计 <10ms，收益可忽略；
- 与生成并行：不可行（必须先于生成，否则先给答案再撤回）；
- 与 rerank 并行：不可行（判定需要 rerank 之后的证据）；
- 与「拒答带改写重试」并行：无意义（该路径最终 fallback/拒答，不判定）。
- 结论：kb 路径上判定是**新增串行依赖**，只能靠「小模型 + 短 prompt + 小 max_tokens + 硬超时 + 客户端复用」压。

### 58.8 变更明细

| 文件 | 内容 |
|---|---|
| `src/qa/answerability.py`（新） | `JUDGE_SYSTEM_PROMPT`（类型判定 + A/B/C 三类规则 + 计数题逐字数 + 指认题同义表述 + 边界偏可答）、`build_evidence(k=3, cap=650)`、`parse_verdict`、`judge_answerability`、`_MODEL_CACHE` |
| `src/config.py` | `answerability_enabled=True`、`answerability_model="Qwen/Qwen2.5-14B-Instruct"`、`_timeout_s=3.0`、`_max_tokens=48`、`_evidence_k=3`、`_evidence_chars=650` |
| `src/guard/refuse.py` | `ANSWERABILITY_MESSAGE`（检索到相关内容但缺具体信息 + 建议更具体问法） |
| `src/agent/graph.py` | `State.answerability_refuse`；`answerability_node`；`refuse_node` 分支；`route_decision` kb → `answerability_node`；条件边 `answerability_node → refuse_node \| kb_node` |
| `src/eval/metrics.py` | `_judge` 同口径接入；`refuse_signal={"by":"answerability","missing":…,"judge_ms":…}`；返回增加 `answerability` |
| `tests/test_v1270_answerability.py`（新） | 9 条 |

### 58.9 回归实测

- `pytest tests -q`：**483 passed / 18 skipped**（189.16s）
- `npm run build`：**退出码 0**（895ms）
- `tests/e2e/run_e2e.ps1`：**18 passed**（36.38s）
- 关闭 `answerability_enabled` 实测回到 A0（H 0/10、正向 67/67）

### 58.10 未做 / 已知边界

- **查询改写 +103% 未用同样手段复测**：本轮只对判定链路做了客户端复用与 token 压缩，改写链路（v1.26.0）未复测，不宣称已降。
- 判定不解决**检索召回**问题（只解决「话题相关但答案槽缺失」）。
- 「引用真实」只核验编号范围 + 引用句与正文重合，不覆盖「选错片段但引用合法」的语义错误。
- 判定长尾 max 1504ms，由 3s 硬超时兜底（超时即不拒）。

## 59. v1.28.0 全链路分段计时 + 工程完备性（2026-11-06）

### 59.1 本轮定位

**基建轮，不是算法轮**。先观测、后建设：没有分段数据就做容器化和 CI，等于给黑盒加包装。硬约束：四项行为指标（67/67、22/22、9/10、13/15）一条不许变；不改检索/判定参数与判据；不动 V-01 / clarify / 脏源过滤 / 评测集口径；`data/` 源文件不动。

### 59.2 观测：七段计时

| 项 | 实现 |
|---|---|
| 模块 | `src/obs/timing.py`：`SEGMENTS=("rewrite","expand","retrieve","fuse","rerank","answerability","generate")` |
| API | `start_trace(request_id, question, kind, path, config)` / `current()` / `activated(trace)` / `finish(trace, route, config)` / `recent(limit)` / `find(rid)` / `stats(records)` |
| 语义 | `Trace.count(name)` 返回 stop 函数；`Trace.add(name, ms)` **累加**（同一段多次调用求和，如扩展路径的两次检索） |
| 落盘 | `logs/timing.jsonl`，一行一请求：`ts/request_id/kind/question/route/path/total_ms/segments/calls/tokens` |
| 查询 | `GET /api/timings?limit=50`、`GET /api/timings/stats?limit=500`、`GET /api/timings/{request_id}`（全部 `require_admin`） |
| 开关 | `timing_enabled`（默认 true）；关闭时 `start_trace` 返回 None，所有埋点空操作 |

**埋点位置**：`src/retrieval/hybrid.py`（retrieve/fuse/rerank，仅 `current()` 非空时）、`src/agent/graph.py`（rewrite/expand/answerability/generate）、`src/eval/metrics.py`（评测口径同一套 trace）。

**实测剖面（宿主，89 题评测口径）**：plain(n=66) rerank **745.77ms / 54.1%** 为最大段；total p50 1378.47ms；expand(n=23) expand 1778.15ms、rerank 1442.07ms、total 2762.96ms（**+100.5%**）。真实问答口径（kb n=8）generate **1618ms / 34.6%** 为最大段，total p50 4678.70ms，未归段约 1412ms（30.2%）。完整表见 `docs/审查-review/v1.28.0-timing/profile.md`。

### 59.3 交付中发现的问题：SSE 路径 segments 为空

- 现象：容器首跑 `/api/chat`，`timing.jsonl` 的 `total_ms` 有值、`segments={}`；评测口径正常。
- 根因：`/api/chat` 是同步生成器，Starlette `iterate_in_threadpool` **逐次 `next()` 在不同工作线程执行**，contextvar 不能跨 `next()` 保留；`start_trace` 只在第一次 `next()` 的上下文生效，之后节点内 `current()` 为 None；`finish(trace)` 用对象本身，所以 total 仍落盘。
- 修复：`timing.activated(trace)` + `chat.py` 改为逐 `next(gen)` 并在每步 `with activated(trace)`。**流式事件顺序与内容不变**。
- 回归保护：`tests/test_v1280_timing.py` 3 条（跨线程挂载、关闭开关、分位数）。
- 修复后容器内实测：total 4292.5ms，segments 六段齐全（rewrite 0.01 / retrieve 587.06 / fuse 0.03 / rerank 478.11 / answerability 789.04 / generate 1326.96）。

### 59.4 查询扩展延迟复测（补 v1.27.0 欠项）

| 方案 | p50 | p95 | max | 相对旧实现 |
|---|---|---|---|---|
| 旧（每请求新建客户端） | 959.4ms | 1970.9ms | 2252.9ms | — |
| 新（客户端复用 + `query_expand_max_tokens=128`） | 954.6ms | 1985.4ms | 2255.4ms | 配对差值均值 **−11.0ms** |

**结论：压不动**。① 耗时由上游模型解码主导（与多轮改写 p50 894.7ms 同量级），复用客户端只省握手，占比小；② `max_tokens` 上限从未生效（实际输出 <40 字）；③ `expand_and_retrieve` 内含第二次完整检索+重排（约 819ms），是固定成本。`same_outputs=8/10`（差异为同义改写，不影响判定）。

### 59.5 评测异步化

| 项 | 实现 |
|---|---|
| 提交 | `POST /api/eval-sets/{eval_set_id}/run-async` → 立即返回 `task_id` |
| 查询 | `GET /api/eval-tasks`（列表）、`GET /api/eval-tasks/{task_id}`（`status`/`progress{completed,total,percent}`/`result`/`error`） |
| 执行 | `ThreadPoolExecutor(max_workers=eval_task_max_workers=2)`；任务注册表 `_TASKS` + `_LOCK`；TTL `eval_task_ttl_hours=24` 惰性清理 |
| 一致性 | 任务结果**直接塞 `run_eval` 返回值**，不二次加工；三跑对照见 `async.md` |

**一致性结论**：题数/分数/passed/refused 全同；`max_score` 第 3–4 位小数抖动来自 rerank，与异步无关。决策层唯一差异 1 条（`usable_coverage.kept` 3→2，required/found/coverage/missing/refused/passed 全同），6 次重复探针显示 kept 3/2 交替、第 3 名分数 0.3852~0.3968 跨 floor 0.39 —— **上游边界抖动**，非异步引入。对照组自身的 `score_max_jitter` 0.0778 反而大于异步组 0.0069。

### 59.6 容器化

| 文件 | 内容 |
|---|---|
| `Dockerfile` | `python:3.11-slim` + libgomp1/curl + `pip install -r requirements.txt -i $PIP_INDEX_URL` + `COPY src data`；`CMD uvicorn api.app:app --app-dir src --host 0.0.0.0 --port 8000` |
| `frontend/Dockerfile` | 多阶段 `node:20-alpine` → `nginx:1.27-alpine`；`ARG NPM_REGISTRY=https://registry.npmmirror.com` |
| `frontend/nginx.conf` | SPA 回退 + `/api/chat` 关闭 `proxy_buffering` + `/api/` 反代 `http://backend:8000` |
| `docker-compose.yml` | backend `18000:8000` + healthcheck（python urllib 打 `/api/health`）；挂载 `chroma_db/app.db/logs`，`data:ro`；frontend `8080:80` 依赖 backend healthy；密钥经 `env_file` + environment 注入 |
| `.dockerignore` / `frontend/.dockerignore` | 排除 `.venv/node_modules/logs/chroma_db` 等 |

**实测**：两镜像均构建成功；`docker compose up -d` 后 `docker compose ps` 两服务 healthy；`GET :18000/api/health` 200；`GET :8080/` 200；容器内真实问答（登录 `e2e_admin` → `/api/chat`「RAG 的工作流程包括哪些步骤？」）返回带 [1][2] 引用的答案；镜像内无 `.env`、无密钥环境变量、`grep sk-*` 零命中。证据：`docs/审查-review/v1.28.0-timing/docker-evidence.txt`。

**构建踩坑（可复用）**：
1. Docker Desktop 需在会话外启动（`Invoke-CimMethod -ClassName Win32_Process -MethodName Create`），终端 `Start-Process` 会随工具调用结束被回收。
2. 国内网络下 `FROM node:20-alpine` 的 digest 解析可能卡在 Docker Hub；**先 `docker pull node:20-alpine` / `nginx:1.27-alpine`（走已配置的 registry mirror）**，再 build 即可命中本地层。
3. 容器内 npm 默认走 `registry.npmjs.org`（可能极慢），用 `ARG NPM_REGISTRY` 覆盖为 npmmirror。

### 59.7 CI 与启动期配置校验

- `.github/workflows/ci.yml`：backend（py3.11 + `pip install -r requirements.txt` + 空密钥 `pytest -q`）、frontend（node20 + `npm ci` + `npm run build`）。
- `scripts/ci.ps1`：本地等价模拟，实际输出 `== CI OK ==`（pytest 全绿 + build 退出码 0）。
- **配置校验**：`Config.validate_config(cfg, require_keys=True)` 在 `api/app.py` lifespan 与 `src/main.py` CLI 启动时执行，覆盖密钥缺失、枚举非法、区间越界、必填为空；失败抛 `ConfigError`，Web 启动失败、CLI `sys.exit`。离线模式（`offline=true`）不要求密钥。
- **坑（本轮踩到并修复）**：`get_cfg()` 缺密钥时会**静默降级为离线**，若 lifespan 只 `validate_config(get_cfg())`，缺密钥永远不会报错。正解是校验 `load_config(offline=False)`；仅显式 `KB_ALLOW_OFFLINE=1`（`tests/conftest.py` 统一设置，pytest/纯离线演示）跳过密钥必填，数值/枚举校验仍执行。实测：无 `.env` 启动 → `ConfigError: DEEPSEEK_API_KEY 未配置...` + `Application startup failed`；容器内不带密钥 `docker run` 同样启动即退出。

### 59.8 变更明细

| 文件 | 内容 |
|---|---|
| `src/obs/timing.py` / `__init__.py`（新） | 七段 trace、JSONL 落盘、`activated()`、`stats()` |
| `src/api/timings.py`（新） | 三个观测接口（admin） |
| `src/api/eval_tasks.py`（新） | 异步评测提交/列表/详情 |
| `src/retrieval/hybrid.py`、`src/agent/graph.py`、`src/eval/metrics.py` | 埋点（不改业务逻辑） |
| `src/api/chat.py` | SSE 逐 `next()` 挂载 trace |
| `src/config.py` | `timing_*`、`eval_task_*`、`query_expand_max_tokens`、`ConfigError` + `validate_config` |
| `src/qa/query_expand.py` | `_MODEL_CACHE` 客户端复用 |
| `src/api/app.py`、`src/main.py` | 启动期校验 |
| `Dockerfile`、`frontend/Dockerfile`、`frontend/nginx.conf`、`docker-compose.yml`、两个 `.dockerignore`（新） | 容器化 |
| `.github/workflows/ci.yml`、`scripts/ci.ps1`（新） | CI |
| `tests/test_v1280_timing.py`（新） | 3 条 |

### 59.9 回归实测

- 全量 pytest（不含 E2E）：**486 passed / 18 skipped**
- `npm run build`：退出码 0
- E2E（后端 8000 + Vite 5173）：**18 passed**（43.09s）
- 行为指标（埋点收口后重跑）：67/67、22/22、9/10、13/15，与 v1.27.0 一致

### 59.10 未做 / 已知边界

- 异步任务**进程内存储**：重启丢失、多副本不共享；要持久化需落表 + 分布式队列（本轮不做）。
- 未归段仍占真实问答 30.2%、评测 2.7%（记忆抽取 / 审计 / 引用组装），本轮不细拆。
- 容器内检索/重排比宿主慢（热态 retrieve 587ms / rerank 478ms），属 Docker Desktop 绑定挂载环境差异。
- 优化清单（rerank 缓存、expand 换小模型、answerability 预热）**只列不做**，改它们会动行为指标。

---

## 60. v1.28.1 用户视角延迟口径 + 消灭 1412ms 观测盲区（2026-11-06）

### 60.1 一句话结论

那 1412ms **不在首 token 之前，而在最后一个 token 之后**：用户已看到完整答案，拖尾里 97.0% 是图内记忆抽取（p50 1077.5ms）。它曾表现为「答案已结束但流不收尾」，**体感轻微但真实**（final 晚 0.7–1.8s）；v1.28.1 后拖尾 p50 降到 35.4ms。

### 60.2 为什么上一轮会误判

`graph.stream(stream_mode="messages")` 会捕获图内**所有**模型调用。`memory_node` 的抽取模型输出被当作答案增量推给前端：
- 答案尾部混入记忆提炼文本；
- 「末 token」被推迟到抽取结束——客户端 `last_token` 与 `mem_end` 仅差约 8ms。

于是 1412ms 看起来像「流式期间/未归段」，实为**流尾被伪装成流式**。

### 60.3 代码改动

| 文件 | 改动 |
|---|---|
| `src/api/chat.py` | 新增 `_ANSWER_NODES` 白名单过滤 messages 通道与 usage；`_stream_body` 增加 marks/phase 埋点；记忆抽取改到 `suggest` 之后执行；`defer_memory=True` |
| `src/agent/graph.py` | 模块级 `extract_memory()`；`build_graph(defer_memory=False)`；`defer_memory=True` 时 `memory_node` 返回 `{}` 并挂载 `compiled.deferred_memory`；`audit_node` 增 `phase("audit")` |
| `src/obs/timing.py` | `marks` / `phases` / `mark()` / `phase()`；`derived()` 输出 ttft/stream/tail/post_final/stream_total；`total_ms` 取 `graph_end` + `total_note`；`stats()` 增 `_user` / `_phases` |
| `tests/test_v1280_timing.py` | 扩至 6 条（三段计算、缺省不补 0、stats 扩展、token 过滤） |

### 60.4 口径定义（交接必读）

```
ttft_ms       请求 → 首 token            用户白屏等待
stream_ms     首 token → 末 token        用户边看边出
tail_ms       末 token → final           答案已完整，等「结束」
post_final_ms final → SSE 结束           用量/标题/追问/记忆抽取
stream_total  请求 → SSE 结束            完整连接时长
total_ms      请求 → graph_end           含拖尾，与体感不等价（仅内部对照）
```

### 60.5 实测数据

| 组 | tail p50 | tail p95 | TTFT p50 | stream p50 | post_final p50 |
|---|---|---|---|---|---|
| A（图内记忆） | 1111.3 | 1338.3 | 3259.2 | 853.4 | 2017.5 |
| B2（final 后记忆） | **35.4** | **37.6** | 2795.6 | 755.9 | 2943.1 |

拖尾下降 p50 **−1075.9ms（−96.8%）**、p95 −1300.7ms。TTFT/流式无系统性变化 → 砍掉的确实只是拖尾。

拖尾拆解（A 组，n=5）：memory 1077.5ms（97.0%）、audit 29.0ms（2.6%）、citations 0.0ms、其余约 4.8ms（图收尾/检查点）。**注意**：citations 0.0ms 是因为 `export_citations` 是纯内存组装，不调模型。

### 60.6 异步化边界

| 项 | 能否异步 | 处理 |
|---|---|---|
| 引用组装 `export_citations` | **不能**（决定 `final.citations`） | 保持同步 |
| 审计落库 `audit_node` | 能，但**不挪**（图内位置稳定，改动风险大于收益） | 保持图内 |
| 记忆抽取 | 能（不写 State、不影响 final） | **已挪到 final/meta/suggest 之后** |
| 用量落库 | 能 | 保持同步（14ms，挪动收益小） |
| 标题 / 追问推荐 | 能 | 保持同步（各自已有 SSE 事件，前端可增量渲染） |

### 60.7 一致性证据

- 同轮 `final.citations` vs `qa_record.citations` 逐字节：A 9/10、B 9/10；唯一差异是 clarify 的 `[]` vs `NULL`（`export_citations` 空结果落库为 None），**两轮相同，属既有语义**。
- 跨轮 route 10/10、refused 10/10、citations 结构 9/10；唯一差异是一道 **web** 题的实时搜索来源变化（外部不确定性）。
- `memory_node` 在两种模式下均返回 `{}`，不写状态——`final` 不受影响的代码级依据。

### 60.8 回归实测

- 全量 pytest：**489 passed / 18 skipped / 2 warnings**（202.22s）
- 前端 build：成功（`✓ built in 1.13s`）
- E2E：**18 passed**（42.82s）
- 行为指标：正向 67/67、原负向 22/22、H1–H10 9/10、留出集 13/15（全部持平）

### 60.9 未做 / 观察项

- **记忆落库条数**：B 组 kb 题 4/5 有条目，1 题（切分策略）为 0 条——本次模型返回「无」或超长丢弃，**未证实为缺陷**；同步路径此前曾写入该题。列为观察项，不改抽取逻辑。
- TTFT 仍是最大体感项（p50 2.8s），但本轮不改检索/判定参数，故不动。
- clarify 无 token，`ttft/stream/tail` 均为 `None`，这是预期（不补 0）。
- 证据目录：`docs/审查-review/v1.28.1-user-timing/`。

---

## 61. v1.29.0 角色信息架构分离 + 侧栏会话刷新修复（2026-11-06）

### 61.1 一句话结论

新会话答完不出现的根因**不在后端**，而在前端两处状态没落位：① `final` 后没有把 `session_id` 回写 URL，侧栏选中态读的是 `route.query.thread`；② 在空白会话页再点「新建会话」是重复导航，`watch` 不触发导致后续提问续写旧会话。修复后 `final` 到达即回写 URL、派发刷新事件，新会话立刻入列并选中。

### 61.2 缺陷根因（代码位置级）

| # | 位置 | 事实 |
|---|---|---|
| 1 | `frontend/src/views/ChatView.vue` `onFinal` | 旧代码只 `dispatchEvent('zhiku:sessions-updated')`，`threadId` 仅存于组件内 ref；URL 始终是 `/` |
| 2 | `frontend/src/layouts/MainLayout.vue` 会话项 | `:data-active="route.query.thread === s.id"`，URL 无 `thread` → 恒 false，新会话永不高亮 |
| 3 | `frontend/src/layouts/MainLayout.vue` `newChat()` | 旧实现恒 `router.push({name:'chat'})`；已在 `/` 时是重复导航，`watch(route.query.thread)` 不触发，`threadId`/`messages` 不复位 |

复现证据（Playwright，修复前）：首答后侧栏 +1 但 `active=0`、URL `/`；点新建后 welcome 不出现、messages 仍为 1；再问侧栏数量不增（续写同一 thread）。修复后：Q1 后 URL `?thread=089ad7…`、`active=1`、count+1；点新建 → `/`、welcome=True、messages=0；Q2 新 thread `d53766…`、count 再 +1。

### 61.3 改动文件

| 文件 | 改动 |
|---|---|
| `frontend/src/views/ChatView.vue` | `onFinal` 增加 `router.replace({ name:'chat', query:{ thread: threadId } })`；新增 `startNewChat()` 与 `zhiku:new-chat` 监听，显式复位 thread/消息/流式态/阶段/建议 |
| `frontend/src/layouts/MainLayout.vue` | `newChat()` 空白页分支改广播事件；员工导航/会话区/下拉会话列表/引导 `v-if="!isAdmin"`；`loadSessions()` 首行 `if (isAdmin) return`；`.zk-sess-area` 加 `data-ready` 供 E2E 取稳定基线 |
| `frontend/src/router/index.ts` | 新增 `export const ADMIN_HOME = '/admin/docs'`；员工侧 8 条路由加 `meta.employee`；守卫新增 `to.meta.employee && role==='admin' → ADMIN_HOME` |
| `frontend/src/views/LoginView.vue` | 登录成功按角色跳 `ADMIN_HOME` 或 `/` |
| `frontend/src/components/CommandPalette.vue` | 命令列表按角色分流（管理员只出管理命令） |
| `tests/e2e/test_frontend_roles.py` | 新增 11 条：管理员落地页、8 条员工路由拦截、员工导航与管理项互斥、新会话答完入列并选中 |
| `tests/e2e/test_frontend_p2.py`、`test_frontend_responsive.py` | 聊天/知识库/智能体/引导/侧栏/办公室/产物/响应式用例由 `admin` 改 `emp`；断言随角色收敛（员工 CTA「去提问」、产物仅本人） |
| `docker-compose.yml` / `Dockerfile` / `frontend/Dockerfile` | 镜像 tag 升 1.29.0 |

### 61.4 角色矩阵（接手必读）

| 角色 | 落地页 | 导航 | 会话区 / 引导 | 被拦截 |
|---|---|---|---|---|
| employee | `/` | 7 项员工导航 | 有 / 会弹 | 访问 `/admin/*`、`/toolbox` → `/` |
| admin | `/admin/docs` | 10 项管理导航 | 无 / 不弹 | 访问 8 条员工路由 → `/admin/docs` |

- 员工路由集合：`/`、`/agents`、`/artifacts`、`/kb-overview`、`/knowledge-search`、`/wiki`、`/office`、`/sessions`。
- 管理员导航：工具箱、管理总览、文档管理、任务中心、用户与权限、知识库空间、运行日志、自动化、集成中心、模型目录。
- **无后门**：不做「去员工端」入口、不做预览式聊天。

### 61.5 副作用（如实记录）

只有管理员账号的人无法在 Web 端体验问答——这是「管理台只留管理」的直接代价；需要体验问答时另建 employee 账号，本轮按要求不加后门。

### 61.6 回归实测

- 全量 pytest：**489 passed / 29 skipped**（252.14s）
- 前端 build：`vue-tsc -b && vite build` 成功（无类型错误，仅既有 chunk >500kB 警告）
- E2E：**29 passed**（57.29s）
- 行为指标：未改检索/判定/参数/判据，67/67、22/22、9/10、13/15 不受影响（本轮未重跑，依据是改动文件清单不含后端链路）

### 61.7 E2E 账号

- `e2e_emp`（employee）：员工侧全部用例
- `e2e_admin`（admin）：管理员落地页 1、员工路由拦截 8、工具箱归位 1、评测集管理页 1

### 61.8 运行与验证命令

```powershell
# 本地 E2E：需后端 8000 + 前端 5173
$env:E2E_BASE_URL='http://127.0.0.1:5173'
& '.\.venv\Scripts\python.exe' -m pytest tests/e2e -v

# 容器：先 build 再 up，勿 down（数据卷在宿主目录）
docker compose build; docker compose up -d; docker compose ps
```

## 62. v1.30.0 登录态迁至 sessionStorage（2026-11-07）

### 62.1 一句话结论

v1.29.0 的双开互斥不是路由/权限问题，而是**存储设计**问题：`zhiku_token`/`zhiku_user` 存在同源共享的 localStorage，且 axios 拦截器每次请求都从 localStorage 取 token。迁到 `sessionStorage` 后，同配置双标签可各持一个身份：员工登录不再顶掉管理员，管理员刷新仍是 `/admin/docs` + 管理 10 项 + 会话区 0。

### 62.2 改动文件（前端存储层 + 既有 token/user 直读点）

| 文件 | 改动 |
|---|---|
| `frontend/src/stores/auth.ts` | state 初始化 / `setAuth` / `logout` 改 `sessionStorage`；模块顶层幂等清理 `localStorage.zhiku_token`、`localStorage.zhiku_user` |
| `frontend/src/api/client.ts` | 请求拦截器读 `sessionStorage`；401 清 `sessionStorage` 并跳 `/login` |
| `frontend/src/router/index.ts` | `beforeEach` 读 `sessionStorage`（token/user 一处不落） |
| `frontend/src/api/chat.ts` | 附件上传、流式请求两处 token 改 `sessionStorage` |
| `frontend/src/views/TraeOfficeView.vue` | token 读取改 `sessionStorage` |
| `frontend/src/views/admin/SpaceDetailView.vue` | token 读取改 `sessionStorage` |
| `frontend/src/views/admin/UsersView.vue` | 当前用户 id 读取改 `sessionStorage` |
| `frontend/src/views/ModelsView.vue`、`AgentsView.vue` | 角色判断改读 `sessionStorage.zhiku_user` |
| `docker-compose.yml`、`Dockerfile`、`frontend/Dockerfile` | 镜像 tag 升 1.30.0 |
| `README.md`、LLD、功能规格、测试用例、本文件 | 同步说明与用例 |

> 排查方式：全仓 `grep zhiku_token|zhiku_user`，确认再无 localStorage 读写点；`zhiku_onboarding_done_v1`、`zhiku_sidebar_w`、`zhiku_thread` 等非认证键保持原存储不动。

### 62.3 失效与清理口径

1. 迁移后首次访问：`sessionStorage` 无 token → 守卫回 `/login`，登录表单正常渲染（不白屏）。
2. 无效/过期 token：401 → 拦截器清 sessionStorage → `/login`。
3. 旧 localStorage 键：启动即清（幂等），实测访问后 `localStorage.zhiku_token` / `zhiku_user` 均为 `null`。

### 62.4 实测（真实 Playwright，dev 5173 与生产构建 8080 各一遍）

| 场景 | 结果 |
|---|---|
| 同 context 双标签：admin 登录 → emp 登录 → admin 刷新 | `/admin/docs`、管理 10 项、员工 0 项、会话区 0、引导 0；`/admin/users` 可访问 |
| 同标签刷新保持 | emp 仍 `/` + 7 项；admin 仍 `/admin/docs` |
| 隔离 context 并发 | admin reload/切页与 emp 提问互不影响；emp 答完侧栏 13→14、active=1、URL 带 `thread` |
| 越权 | admin 8 条员工路由全 → `/admin/docs`；emp 3 条管理路由全 → `/`；同时越权无放行/错判 |
| 遗留 localStorage 假 token | 落 `/login`，两旧键被清空 |
| 无效 session token | 落 `/login`，sessionStorage 被清空 |
| 员工新会话 | 5173：12→13；8080：13→14；`data-active` 唯一 |

### 62.5 Docker 状态（如实记录；v1.35.0 已移除容器部署形态）

> 本节与后续 v1.28–v1.31 的镜像/容器记录均为历史留痕；v1.35.0 起部署形态为 `scripts/start-local.ps1`，根 `Dockerfile`、`docker-compose.yml`、`.dockerignore` 与 `frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf` 已删除。

- `docker ps` 连不上 `dockerDesktopLinuxEngine`；`com.docker.service` 为 Stopped，`Start-Service` 报权限不足（当前 shell 非管理员）。
- 尝试 `Start-Process Docker Desktop`、`docker desktop start`：进程未驻留、引擎未起。
- **容器未起，镜像未重建**。替代：`npm run build` 产物 `frontend/dist` 由临时静态服务器托管在 **8080**，`/api` 反代到 **18000**（uvicorn），双开脚本在该套环境全量复测通过；验证后服务保持运行。

### 62.6 回归数字

- pytest：**488 passed / 1 failed / 29 skipped**（234.21s）。失败项 `tests/test_agent_tools.py::test_local_tools_execute` — 实况天气断言 `"晴" in weather`，当日 Open-Meteo 返回「小雨」，属环境依赖、与本次改动无关（未放宽断言）。
- 前端 build：`vue-tsc -b && vite build` 成功。
- E2E：**29 passed**（56.63s）。
- 行为硬指标：未改检索/判定/参数/判据，67/67、22/22、9/10、13/15 不受影响。

### 62.7 已知边界

- 复制标签页会继承 sessionStorage，两个复制页仍是同一身份；两个不同身份请在新标签分别登录，或用独立上下文/隐身窗口。
- 关闭标签页即丢失登录态，需重新登录（换取双开不互斥）。
- 登出只清当前标签页，不做跨标签同步登出。
- 既有登录态迁移后全部失效，用户需重新登录一次。

---

## 63. v1.31.0 语料切换（方案 C）+ 索引路径相对化 + 全量重建（2026-11-08）

### 63.1 变更范围

- `src/document/structured_splitter.py`：修复 `_parse_blocks` 对「孤立 `|` 开头且不在表格内」的行 `j == start` 不前进导致的死循环，兜底消费该行；切分参数未改。
- `src/document/loader.py`：`load_document(path, rel_base)` 产出相对路径 `source`；新增 `resolve_source(source, data_dir)`。
- `src/api/docs.py` / `src/api/spaces.py`：`_source_key(cfg, path)` 统一键口径，上传/重索引/详情/下载改走相对路径解析。
- `tests/fixtures/clarify/build_demo_kb.py`：演示库 `rel_base=ROOT`（项目根）。
- `tests/test_agent_tools.py`：天气用例改结构性断言（含城市名、温度、数据源标识）。
- `data/.kbignore`：忽略测试种子、`faq.md`、与根目录 SHA256 相同的重复文件。
- 版本号：`Dockerfile` / `docker-compose.yml` / `frontend/Dockerfile` → 1.31.0。

### 63.2 语料与入库统计

- 入库 **124 份** = 原有 4 份 + `data/经验仓库/` 120 份。
- 忽略 5 份：2 个测试种子、`faq.md`、2 个与根目录 SHA256 相同的重复文件。
- 非文档后缀跳过 9 个。

### 63.3 引用 source 口径

- 默认库 `kb_collection` 基准 `data/`，演示库 `kb_clarify_demo` 基准项目根，均为 posix 相对路径。
- 改前样例：`D:\学习\企业知识库Agent-knowledge-base-agent\data\AI产品知识库.md` / `/app/data/...`。
- 改后样例：`AI产品知识库.md`、`经验仓库/README.md`、`tests/fixtures/clarify/sample.md`。
- 实测全集合绝对路径残留 **0**；容器内与宿主机引用卡 source 一致。

### 63.4 全量重建块数

| 集合 | 块数 | sources | 绝对路径残留 |
| --- | --- | --- | --- |
| `kb_collection` | 2532 | 124 | 0 |
| `kb_FAQ_hezk` | 2 | 1（`faq.md`） | 0 |
| `kb_clarify_demo` | 6 | 演示夹具 | 0 |

### 63.5 四条基线（容器内同一代码 + 同一索引，未调参）

| 基线 | 切换前 | 切换后 | 未通过题号与原因 |
| --- | --- | --- | --- |
| 正向（67） | 67/67 | **65/67** | #33「简历文件应该怎么命名？」0.4695，被新增 `经验仓库/README.md#命名规范` 抢占；#47「Agent 是什么？」0.5343，未过 kb 路由阈值 → web |
| 原负向（22） | 22/22 | **22/22** | — |
| 近域 H（10） | 9/10 | **9/10** | H「简历写作规范文档一共有多少字？」0.4815 未拒答（与切换前同题） |
| 留出 L（15） | 13/15 | **14/15** | L「知识库切分时块大小从 800 收敛到 600，依据的指标是什么？」0.9874 未拒答，属标注边界 |

### 63.6 回归与证据

- 切分单测 **19 passed**（`pytest -k split`）；切分 124 份毫秒级完成。本轮未重跑全量 pytest（见 63.7）。
- 证据：`logs/rebuild_v1310_fix3.log`、`logs/eval_v2_v1310.log`、`logs/eval_h_v1310.log`、`logs/eval_l_v1310.log`、`logs/chat_host_v1310.txt`、`docs/审查-review/v1.31.0-corpus-switch/report.md`。
- 备份：`chroma_db.bak_v130/`（改前 45 块，不纳入 Git）。

### 63.7 已知边界 / 未验证项

- 「方案 C」口径为推断（现有 `data/` ∪ 经验仓库），仓库内无书面定义，待拍板。
- 宿主机直接调 graph 间歇报 `chromadb.errors.InternalError: Error creating hnsw segment reader`，未定位；宿主侧验证改走真实 API 完成。
- 本轮未跑全量 pytest / build / E2E；数字口径仅覆盖切分单测与四条基线。

## 64. v1.31.1 语料口径定稿 + 检索双通道 + HNSW 索引回放（2026-11-08）

### 64.1 本轮改了什么

| 文件 | 改动 | 目的 |
| --- | --- | --- |
| `src/retrieval/hybrid.py` | 短问法（≤12 字）标题通道 + 术语对照通道；`rrf_fuse` 支持 `*extra_channels` | 修 #33 / #47 召回丢失，正向 65/67 → 67/67 |
| `src/document/indexer.py` | `HNSW_METADATA`（cosine + `sync_threshold/batch_size=1e8`），三处 Chroma 构造统一传入 | 绕开 chromadb 1.5.9 Windows HNSW 持久化缺陷 |
| `tests/test_weknora_v111.py` | 两处 source 断言改为相对路径 `d["source"] == md.name` | 与新语料路径口径一致 |
| `requirements.txt` | `chromadb==1.5.9` + 升级重测注释 | 锁死缺陷版本，防误升级 |

### 64.2 关键结论

- hnsw 报错根因：`index_metadata.pickle` 的 `max_seq_id=None`、`id_to_seq_id` 为空（二进制齐全），新进程无法回放；**非并发、非旧索引残留、非 embedder 时序**。
- 修复后坏段无损重建 2532 块，新进程冷启动回放约 1 s。
- 四条基线：正向 **67/67**、负向 **22/22**、H 9/10、L 14/15；后两项为既有未过题，本轮未改判据。
- 语料口径书面化为 **124 sources / 2532 blocks**，不凑 133；路径级排除清单见数据库设计 §6。

### 64.3 接手注意

1. **不要删除 `HNSW_METADATA`**，也不要把 `chromadb` 改成 `>=` 区间；升级前必须重跑「重建 + 四条基线 + 新进程重开」。
2. 短问法通道只在 `len(query) <= 12` 生效，改阈值会改变召回行为，需重跑四条基线。
3. 重建索引步骤见《数据库设计说明书》§6.4（含备份、`build --rebuild`、来源核对）。
4. 证据与未验证项见 `docs/审查-review/v1.31.1-hnsw-replay/report.md` §8。

## 65. v1.32.0 TTFT 优化：可答性判定跳过保留、重排候选与并行缓存撤回（2026-11-08）

### 65.1 交付

- **保留**：高置信 B 类题跳过可答性判定（`src/qa/answerability.py::is_high_confidence_answerable`，`src/agent/graph.py` 在 clarify 之后调用，`src/eval/metrics.py` 同口径镜像）。
- **撤回**：`RERANK_CANDIDATE_FACTOR` 2 → 1（省约 175 ms，但正向 64/67、L 13/15）；「向量化与 BM25 并行 + 查询向量缓存」（收益为噪声级）。撤回后代码回到 v1.31.1 等价路径，只留注释记录实测依据。
- **新增配置**：`answerability_skip_high_confidence`（默认 True）、`answerability_skip_min_score`（0.80）、`answerability_skip_max_chars`（40）。关开关即回到「每题都调判定」的旧行为。

### 65.2 数字

| 项 | 结果 |
| --- | --- |
| TTFT（交错 A/B，每变体 n=22） | skip p50/p95 **4353.9/4898.1 ms**；noskip **4449.2/5780.1 ms**（p50 −95.3、p95 −882.0） |
| 判定调用 | 22 → 14（跳过 8 次）；被跳过题预生成段 Δ −525 ms（均值）/ −742 ms（中位） |
| 四条基线 | v2 正向 67/67、负向 22/22、H 9/10、L 14/15（与 v1.31.1 一致） |
| 全量 pytest | 492 passed / 29 skipped（281.91 s） |
| 前端构建 | 通过（built in 11.00 s） |
| E2E | 29 passed（60.71 s），临时服务已停（8000/5173 监听为 0） |

### 65.3 接手注意

1. **不要为了提高跳过率放宽 A/C 类槽位**：H/L 硬负例零跳过是这版的安全边界；改 `_A_SLOT_RE` 或 `answerability_skip_min_score` 必须重跑四条基线。
2. **改判定提示词或 A/B/C 分类时**要同步 `_B_TYPE_PATTERNS` / `_A_SLOT_RE`，否则跳过规则会与判据脱节。
3. **重排候选 32 → 16 不要直接改**：实测掉 3 题（`RAG 的中文全称是什么？`、`不同经验年限的简历页数上限分别是多少？`、`投递时建议准备几个版本的简历？`），重试前先看 `src/retrieval/hybrid.py` 的注释门槛。
4. **已知未优化**：每请求 `build_graph` → `build_hybrid_ctx` 约 1.19 s（`load_corpus` 143 ms + `_build_bm25` 1043 ms），计入生产 TTFT，本轮未改。
5. 证据与未验证项见 `docs/审查-review/v1.32.0-ttft/report.md`。

## 66 v1.33.0 BM25 索引缓存（2026-11-08）

### 66.1 交付

- **新增**：`src/retrieval/hybrid.py` 进程内 BM25 缓存（主索引 `bm25_main` / 标题索引 `bm25_title` / 术语表 `glossary`），LRU 上限默认 6。
- **缓存键**：`(kind, collection 名, 文档数, sorted(visible), top_k, 分词签名, blake2b-128 语料指纹)`；**不再使用 `id()`**。
- **失效**：`src/document/indexer.py` 的 `build_index` / `add_documents` / `delete_by_source` / `reset_collection`，以及 `src/api/docs.py` 的 `update_chunk` 主动调用 `invalidate_bm25_cache(reason)`；切库 / visible / 跨进程写入靠键天然变化。
- **新增测试**：`tests/test_bm25_cache.py`（6 条）。
- **配置**：`BM25_CACHE_ENABLED`（默认 1，`0/false/off/no` 关闭 → 与 v1.32.0 行为逐字节等价）、`BM25_CACHE_MAX_ENTRIES`（默认 6，最小 1）。
- **未做**：`load_corpus` 复用、图实例复用、`embed_query` LRU、rerank 候选数调参。

### 66.2 数字

| 项 | 结果 |
| --- | --- |
| 短问法 TTFT（HTTP/SSE，n=12） | p50 **3794.6 ms**（开）vs **8131.8 ms**（关），**−4337.2 ms** |
| 长问法 TTFT（HTTP/SSE，n=12） | p50 **3660.6 ms**（开）vs **5249.1 ms**（关），**−1588.5 ms** |
| 重建 → 命中 | 主 2742.3 → 53.5 ms；标题 2818.1 → 54.9 ms；术语表 104.3 → 55.6 ms |
| 四条基线（开/关一致） | 67/67、22/22、9/10、14/15（**v1.33.2 口径修正**：L 的 14/15 为单次观测，三轮复测区间 **13–14/15**，均值 13.67，不构成稳定基线） |
| 新增缓存测试 | 6 passed |
| 内存 | heap 主 12.6 MB + 标题 17.0 MB；RSS 525.0 vs 452.4 MB（+72.6） |
| 全量 pytest | 498 passed / 29 skipped（401.27 s） |
| 前端构建 / E2E | build 退出码 0；E2E 29 passed（81.53 s），服务已停 |

### 66.3 接手注意

1. **新增任何重建索引的写路径**（新的入库 / 删除 / 切片编辑 API）必须调用 `invalidate_bm25_cache(...)`；只靠指纹兜底会让本进程多付一次重建成本。
2. **不要改回 `id()` 作键**：它既不命中（每请求新建 list），又可能因地址复用误命中旧语料。
3. **缓存是进程内的**：多 worker / 多副本各自一份，内存按副本数线性增长；多租户场景下调 `BM25_CACHE_MAX_ENTRIES`。**v1.39.0 实测**：Windows `--workers 1/2/4` 预热后总 RSS **382.2 / 736.3 / 1448.2 MB**，单 worker 稳态 350–380 MB、每加 1 个约 **+354 MB**（部署按 ≈360 MB × N 预留）；**命中率/驱逐次数远程读不到**（`bm25_cache_stats()` 无 HTTP 端点、无日志），见 §75。
4. **空语料**：`_build_bm25([])` 报错为既有行为，删到 0 文档仍可能触发，本轮未处理。
5. **指纹成本**：单次 52–61 ms；非 admin（visible 非空）每请求算 1 次，属已知代价。
6. 证据与未验证项见 `docs/审查-review/v1.33.0-bm25-cache/report.md`。

## 67 v1.33.1 尾巴修复：空语料可用性 + E2E 颜色断言（2026-11-08）

### 67.1 交付

- **空语料不再崩溃**：`src/retrieval/hybrid.py` 新增 `_EmptyBM25Retriever`；`_build_bm25([])` 早返回占位检索器（`invoke` 恒 `[]`），知识库删到 0 块时**不抛异常、不 500**。
- **空库拒答链路（已确认）**：`load_corpus==[]` → 检索空 → `rerank([])==[]` → `hybrid_retrieve` 返回 `([], "rerank")` → `classify_node` 重试一次仍空 → `refuse`（标准 `REFUSAL_MESSAGE`、无引用）；**不进入** `judge_answerability`，不存在静默「能答」分支。
- **E2E 颜色断言（测试侧）**：`tests/e2e/test_frontend_p2.py` 新增 `_hex6()`，`#RGB` 展开为 `#RRGGBB`、大小写不敏感；产品前端零改动。
- **新增测试**：`tests/test_bm25_cache.py` 追加 2 条——空语料 + 缓存开启、删到 0 文档后提问（该文件共 8 条）。

### 67.2 数字

| 项 | 结果 |
| --- | --- |
| 全量 pytest | **500 passed / 29 skipped / 0 failed**（418.97 s） |
| 前端构建 | **退出码 0** |
| E2E dist（8000 静态托管） | **29 passed**（81.45 s） |
| E2E dev（Vite 5173） | **29 passed**（93.28 s） |
| 四条基线（开 / 关一致） | 67/67、22/22、9/10、**13–14/15**（3 轮：14/14/13，均值 13.67） |
| 缓存测试 | 8 passed（11.82 s） |
| 冒烟对话 | 开/关 route、rerank 分、引用来源一致（kb 0.9903035759925842；web） |

### 67.3 接手注意

1. **L 基线不是「13/15 或 14/15」，而是区间 13–14/15**：v1.33.2 三轮实测 14/14/13，跨轮唯一翻转题是 **L9「知识库切分后每个块保留的元数据字段名是什么？」**（P/P/F，rerank 0.7461）。同一证据连跑判定 5 次为 **T/T/F/T/F（3/5 可答）**；其余 24 题 5 次全一致。另有 2 道**确定性误判**（不是抖动）：L11「块大小 800→600 依据指标」0.9872 **5/5 判可答**、H3「简历写作规范文档一共多少字」改写后 0.4816–0.4891 **5/5 判可答**。**不要**为它调 `rerank_refuse_threshold`、加投票或改提示词——抖动只涉及 1/25 题，且改判据修不掉那 2 道固定误判。
2. **空语料路径依赖占位检索器**：新增检索器实现（换 BM25 库 / 换分词）时，空语料分支必须保持「返回空结果而不抛异常」。
3. **颜色断言只做规范化，不要放宽为模糊比较**：`_hex6()` 只覆盖三位/六位与大小写，不允许改成「包含即通过」。
4. 本轮**未**动 Docker / 部署；多副本下的空语料路径仍未验证（v1.39.0 已实测多 worker **正常语料**链路，但未构造空语料 + 多 worker 组合场景）。
5. 证据见 `docs/审查-review/v1.33.1-fixup/report.md`。

## 68 v1.33.2 基线抖动测量：把「稳定 14/15」换成实测区间（2026-11-09）

### 68.1 交付

- **纯测量、零代码改动**：`git diff -- src` 为空；未改 `refuse_threshold=0.39` / `rerank_refuse_threshold=0.39`、未加投票、未改提示词、未改题集与数据集。
- **四条基线 8 轮复跑**（全量数据集、同配置、串行）：v2 正向 2 轮、v2 负向 2 轮、H 3 轮、L 3 轮，exit code 全部 0。
- **判定稳定性探针**：H+L 全 25 题，各取一次检索证据后连续调用 `judge_answerability` 5 次（`temperature=0.0`）；H3 另按 eval 实际口径（合议拒答 → 文档式改写重检索）补测一次。
- **新增脚本（测量用，不进产品路径）**：`docs/审查-review/v1.33.2-baseline-variance/probe_judge_stability.py`、`probe_h3_expanded.py`。

### 68.2 数字

| 项 | 结果 |
| --- | --- |
| v2 正向（67） | 67、67（2 轮）→ **67/67**，均值 67.0 |
| v2 负向（22） | 22、22（2 轮）→ **22/22**，均值 22.0 |
| H（10，硬负例） | 9、9、9（3 轮）→ **9/10**，均值 9.0 |
| L（15，留出集） | 14、14、13（3 轮）→ **13–14/15**，均值 **13.67** |
| 跨轮翻转题 | **仅 1 道**：L9（P/P/F）；v2 与 H 零翻转 |
| 25 题判定一致性 | **24/25 题 5 次全一致**；唯一边界题 L9 = **0.60（T/T/F/T/F）** |
| L9 分数余量 | 0.7461 − 0.39 = **+0.3561**；三轮分差 **0.0011** |
| 分数最贴边题 | L13 余量 **+0.0452**，5/5 稳定拒答（无翻转） |
| 确定性误判 | L11 0.9872（5/5 可答）、H3 改写后 0.4816–0.4891（5/5 可答） |
| 轮次耗时 | H 41/40/42 s；L 47/45/55 s；v2 240/237 s |

### 68.3 接手注意

1. **对外只报区间**：L 写 **13–14/15（3 轮实测，均值 13.67）**，不得写成「稳定 14/15」或「稳定 13/15」；这是 3 次观测的实测区间，**不是统计置信区间**。v2 与 H 区间已退化为单点，可报单值。
2. **抖动来源已分离**：L 的轮间波动 100% 由判定模型非确定性（仅 L9 一题）承担；本轮**零例**「检索分数贴边 → 翻转」。不要基于「阈值贴边」去调 0.39。
3. **5 次调用不能给抖动率定上界**：24 道 5/5 一致的题仍可能存在 <20% 的低概率抖动，仅两套硬负例集（H/L）被测，v2 负向 22 题未做 5 次探针。
4. **H3 有两段证据**：基础证据 0.2137（5/5 判不可答，被合议拦下），改写后 0.4816–0.4891（5/5 判可答）。讨论 H3 时必须说明是哪一段，否则会得出互相矛盾的结论。
5. 证据与未验证项见 `docs/审查-review/v1.33.2-baseline-variance/report.md`。

---

## 69 v1.34.0 判据收紧实验：H3 / L11 窄规则（2026-11-09）

### 69.1 交付

| 项 | 内容 |
| --- | --- |
| 代码 | `src/qa/answerability.py`：`NARROW_RULES` + `judge_system_prompt(cfg)`；`judge_answerability()` 取提示词改 1 行 |
| 配置 | `src/config.py`：`answerability_narrow_rules`（**v1.34.1 起默认 `True`**），env `ANSWERABILITY_NARROW_RULES` |
| 开关名 | **`ANSWERABILITY_NARROW_RULES`**（`1/true/yes/on` 开启；**默认开启**；`0/false/no/off` 关闭 = v1.33.2 逐字节等价） |
| 报告 | `docs/审查-review/v1.34.0-answerability-narrow/report.md` |
| 探针 | 同目录 `probe_v1340_narrow.py`（L11/H3/L12 + H3 三问法，开/关各 5 次判定） |
| 未改 | `rerank_refuse_threshold=0.39`、投票、题面/标注、检索参数、高置信跳过分支、降级语义 |

### 69.2 数字（开/关逐题比对）

| 数据集 | 关闭 | 开启 | 变化 |
| --- | --- | --- | --- |
| v2 正向 | 67/67 | 67/67 | 0 |
| v2 负向 | 22/22 | 22/22 | 0 |
| H | 9/10 | **10/10** | H3 FAIL→PASS |
| L | 14/15 | **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）** | L11 FAIL→PASS |

- 全 114 题只有 2 道变化，且都是 FAIL→PASS。
- L11：关闭 5/5 可答 → 开启 5/5 不可答（missing=具体指标名称）。
- H3：关闭 5/5 可答 → 开启 5/5 不可答（missing=字数总量陈述）；三种问法开启后全部拒答。
- 回归：pytest 500 passed / 29 skipped；build 0；E2E dist 29 / dev 29 passed。

### 69.3 接手注意

1. **v1.34.1 起默认开启**：不设任何环境变量时即使用窄规则；关闭需显式 `ANSWERABILITY_NARROW_RULES=0`（关闭态与 v1.33.2 逐字节等价）。
2. **L 对外一律报区间**：**14–15/15（区间，受 L9 判定抖动影响）**；单轮 15/15 不代表稳定，不得对外写「稳定 15/15」。
3. **提示词高度敏感**：初版规则「指标名称或数值」曾把 L12 从 5/5 拒答翻成 5/5 放行；后来补「问取值必须有明确数值」才恢复。任何提示词微调都必须重跑四条基线并逐题比对，不能只看总数。
4. **不要用本规则去修 L9**：L9 是同一证据的随机翻转，加规则只会改变 24 道稳定题的分布。
5. **H3 的语料侧问题仍在**：`简历写作规范` 全文无字数自述，正确行为就是拒答；若要真正回答字数，需要新增字数元数据，不在本轮范围。


## 70 v1.34.1 窄规则默认开启：默认态取证与四条基线（2026-11-09）

### 70.1 交付

| 项 | 内容 |
| --- | --- |
| 默认值 | `Config.answerability_narrow_rules` **`False → True`**；env 解析逻辑未改 |
| 关闭方式 | `ANSWERABILITY_NARROW_RULES=0`（`0/false/no/off`），关闭态判定提示词与 v1.33.2 逐字节等价（`is` 同一对象验证复跑为 True） |
| 代码 | `src/config.py`（默认值 + 注释）、`.env.example`（说明块）、`src/qa/answerability.py`（新增短日志 `判定提示词：N 字符（narrow_rules=…）`） |
| 未改 | `rerank_refuse_threshold=0.39`、投票、题面/标注、检索参数、规则文本、高置信跳过分支 |
| 报告 | `docs/审查-review/v1.34.1-default-on/report.md` |

### 70.2 默认生效证据（不设任何环境变量，默认启动）

| 证据 | 内容 |
| --- | --- |
| 配置读取 | `cfg.answerability_narrow_rules=True`；开启态提示词 1069 字符、关闭态 672 字符；`off_is_identity=True` |
| 真实服务日志 | `判定提示词：1069 字符（narrow_rules=True）`；设 `ANSWERABILITY_NARROW_RULES=0` 启动为 `672 字符（narrow_rules=False）` |
| 真实 HTTP/SSE 冒烟 | L11 `route=refuse`（2 次、0 引用）；H3 `route=web`（1–2 引用，正文「资料未给出字数」）；POS1/POS4 `kb`（0.9999 / 0.9002，未误拒）；POS2 `clarify`（开关前后一致）；POS3 弱检索边界（两态均未给出答案） |

> H3 真实链路为 `web` 而非 `refuse`：知识库判定不可答后仍有 v1.9.1 联网兜底；eval 只测「检索 → 拒答判定」链。

### 70.3 默认态四条基线（对比 v1.33.2 关闭态逐题 diff）

| 数据集 | 默认态（v1.34.1） | v1.33.2 关闭态 | 变化 |
| --- | --- | --- | --- |
| v2 正向 | **67/67** | 67/67 | 0 |
| v2 负向 | **22/22** | 22/22 | 0 |
| H | **10/10** | 9/10 | H3 FAIL→PASS |
| L | **14–15/15（区间，受 L9 判定抖动影响；单轮 15/15）** | 14/15 | L11 FAIL→PASS |

- 全 114 题只有 2 道变化，且都是 FAIL→PASS。
- 代价（默认态 25 次判定）：延迟均值 **678.5 ms**（关闭 467.4、上一轮开启态 573，+18.4%）、input token **1177.6**（关闭 901.6、上一轮开启态 1121，+5.0%）；含 1 次 4372 ms 离群。

### 70.4 接手注意

1. **默认已开**：新环境无需任何配置即生效；排查「为什么现在会拒答」先看日志 `narrow_rules=True`。
2. **L 对外一律报 14–15/15（区间，受 L9 判定抖动影响）**，不得写「稳定 15/15」。
3. **回退方式**：`ANSWERABILITY_NARROW_RULES=0` 重启即可，回退后判定提示词 672 字符、与 v1.33.2 一致。
4. **真实链路 H3 不是 `refuse`**：联网兜底未被关闭；若要求产品侧也「拒答」，需另评估兜底策略，不属本轮授权。
5. **全量回归**：pytest 500 passed / 29 skipped、build 0、E2E dist 29 / dev 29 passed；跑完端口已释放。

## 71 v1.35.0 移除 Docker 部署形态：本地一键启动替代（2026-11-09）

### 71.1 为什么删

Docker 从来不是可验证的主路径：v1.28.0 构建过镜像、v1.30.0 起 `docker ps` 连不上引擎（§62.5）、v1.31.0 的「容器内」实测实为宿主进程。文档却持续把容器当作部署方式引用，形成「文档说有、实际没跑」的失真。v1.35.0 先做出**可实测的本地替代**，再把部署形态移出项目。

### 71.2 替代路径怎么用

```powershell
# 前置：Python 3.11+ / Node 18+；.env 或系统环境变量提供 DEEPSEEK_API_KEY / SILICONFLOW_API_KEY
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1          # 构建 dist + 起后端 :8000
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Port 8010
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -SkipBuild
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Logs     # 日志尾部
powershell -ExecutionPolicy Bypass -File scripts\start-local.ps1 -Stop     # 停止并释放端口
```

- 脚本职责：密钥检查（`.env` 或系统环境变量，模板占位值视为未配置）→ 端口占用检查 → `npm run build` → `Start-Process` 起 `.venv\Scripts\python.exe -m uvicorn api.app:app --app-dir src --host 127.0.0.1 --port <Port>` → 轮询 `/api/health`（上限 60s）
- 前端由后端**同源托管**（`SPAStaticFiles` 提供 `frontend/dist` + history 回退），`/api` 同端口，无 nginx、无反代
- 日志 `logs/local-server.out.log` / `.err.log`；PID `logs/local-server.pid`（`logs/` 已 gitignore）

### 71.3 删改清单

| 类别 | 内容 |
| --- | --- |
| 删除（6） | 根 `Dockerfile`、`docker-compose.yml`、`.dockerignore`；`frontend/Dockerfile`、`frontend/.dockerignore`、`frontend/nginx.conf` |
| 新增（1） | `scripts/start-local.ps1`（UTF-8 with BOM，PowerShell 5.1 中文解析必需） |
| 文档 | README（快速开始 8c + 顶部版本 + 版本历史）、SRS §1.2/FR-052、架构 §4.1、功能规格 §15.2 验收 + §15.4、LLD §7.4 实测 + §7.5、测试计划 §25.3/§25.5、测试用例 TC-051-12/13/16/15、TC-054-12、交接 §62.5 + §71、TodoList |
| 未改 | `src/`、`tests/`、`data/`、`.github/workflows/ci.yml`、`scripts/ci.ps1`、`.gitignore`（本就无 docker 条目） |
| 历史留痕 | `docs/审查-review/**` 全部保留原文；v1.28–v1.31 的容器记录在交接/README 中保留并注明「仅作历史留痕」 |

### 71.4 验证证据

| 项 | 结果 |
| --- | --- |
| 删除后冷启动 | `scripts\start-local.ps1` → 首页 `GET /` **200**、`/api/health` **200**（`offline:false`） |
| 真实问答 | `e2e_admin` 登录 → `POST /api/chat`「什么是大模型幻觉？为什么会产生幻觉？」→ SSE **187 token** + `final`（route=kb、2 引用、score 0.99986） |
| 停止 | `-Stop` 输出「已停止服务（PID …）」；`Get-NetTCPConnection -LocalPort 8000` 计数 0 |
| pytest / build | 见报告 §验证（全量 pytest + `npm run build` 退出码 0） |
| E2E | dist（8000）与 dev（5173）各一遍，全通过（未删任何用例） |
| 四条基线 | `git diff -- src` 为空 → 按规则免于重跑；口径沿用 v1.34.1 默认态 67/67、22/22、10/10、14–15/15 |
| grep 残留 | `src/`、`tests/`、CI、配置中 **0** 命中；剩余命中仅为知识库语料 `data/经验仓库/**`（Docker 技术文档，属检索数据）与 `docs/审查-review/**`（历史留痕） |

### 71.5 接手注意

1. **部署只有一条脚本路径**：`scripts\start-local.ps1`；它必须从仓库根执行（内部用相对路径）。
2. **改脚本后必须补 UTF-8 BOM**：PowerShell 5.1 按 GBK 解析含中文的 `.ps1`，无 BOM 会报 `Missing expression`。校验：`[System.IO.File]::ReadAllBytes($p)[0..2]` 应为 `239,187,191`。
3. **无容器隔离**：服务直接跑在宿主 venv，端口/进程/依赖与宿主共享；不要用「容器内」措辞描述任何实测。
4. **历史报告不要改**：`docs/审查-review/**` 的容器记录是当时留痕；如需追溯文件内容，用 `git show v1.34.1:Dockerfile` / `git show v1.34.1:docker-compose.yml`。
5. **语料里的 Docker 文档不是部署配置**：`data/经验仓库/**` 含大量 Docker 技术文档，改动会改变检索语料与四条基线，禁止清理。
6. **CI 无 docker 步骤**：`.github/workflows/ci.yml` / `scripts/ci.ps1` 只做 pytest + build，删文件后无需改动，仍有效。

## 72 v1.36.0 联网兜底行为审计：结论「设计预期」+ 历史回放来源标注修复（2026-11-09）

### 72.1 一句话结论

知识库最高分低于拒答阈值 `0.39` 时自动转联网是**设计预期，不是缺陷**；但历史会话回放拿不到 `route`、无引用时一律反推成「知识库依据」，实测「闲聊」刷新后错标——已只改前端修复。

### 72.2 触发链（默认链路，在线）

1. 默认 `agent_type="hybrid"`（离线强制 `rag`）、`kb_enabled=True`、`strict_kb=False`。
2. `web_enabled = web_search 勾选 or agent_type ∈ {web, hybrid}`；离线不装载 `web_search`。
3. `classify_node`：工具意图 → 闲聊 → `agent_type=web`（无条件 web）→ `not kb_enabled`（web/direct）→ FAQ → 阈值判定。
4. 低于阈值（`should_refuse`）依次：附件→kb / `@`→kb / **V-01 内部组织问题→拒答** / `strict_kb`→拒答 / **`hybrid and web_enabled`→web** / 检索恒空→拒答 / clarify / 查询改写 / fallback。
5. `kb` 之后还有 `answerability_node`（v1.27.0）可答性判定，判不可答→拒答。
6. **默认在线链路没有配置项可关闭「失败即联网」**，只能改用 `rag` 智能体、关 `web_search` 或整体离线。

### 72.3 取证（真实 HTTP/SSE，8 题）

| 题 | 身份 | route | 来源 |
|---|---|---|---|
| H3 简历写作规范文档多少字 | admin | web（4 引用） | 外部域名；正文「资料未给出总字数」 |
| H3 同题 | emp | refuse（answerability） | — |
| C1 太阳系最大行星 | admin | web（4 引用） | cnsa.gov.cn / wikipedia 等 |
| C2 2024 诺贝尔物理学奖 | admin | web（3 引用） | news.cn / 上海科技等 |
| P1 大模型幻觉 | admin | kb | 库内 3 条 |
| P2 RAG 标准流程 | admin | clarify | 「标准」缺限定（既有 FR-013，未动） |
| P2b Embedding 模型/维度 | admin | kb | 库内 2 条 |
| P3 切分块大小/重叠 | admin | kb | 库内 2 条 |
| I1 我们公司今年营收目标 | admin | refuse | V-01 生效，零 token |

前端 DOM：`route=web` 是蓝色「联网检索」徽标（`is-web`）+「网页」引用卡 + 外链域名；`route=kb` 是品牌绿「知识库依据」。实时问答**不误导**。

### 72.4 已修（仅前端）

[`frontend/src/views/ChatView.vue#L1065-L1069`](file:///d:/学习/企业知识库Agent-knowledge-base-agent/frontend/src/views/ChatView.vue#L1065-L1069)：历史回放反推 route 时，**无引用不再默认 `kb`**，改为不显示来源徽标。修复前后：casual「你好」实时「闲聊」→ 刷新后由「知识库依据」变为**无徽标**。

### 72.5 未修（须先问）

1. 是否允许默认自动联网（产品策略）。
2. `qa_record` 增加 `route` 列并让历史接口返回（彻底修法，动 `src` + DB schema，需重跑四条基线）。
3. H3 同题因权限不同路由不同（检索可见范围/阈值口径，禁改）。
4. clarify 误拦正向题（FR-013 既有行为）。
5. 非第一人称的内部事实问题不在 V-01 覆盖内。

### 72.6 验证

`git diff -- src` 为空；前端 build 退出码 0；E2E dist **29 passed** / dev **29 passed**；四条基线按规则免跑（默认态口径沿用 v1.35.0：67/67、22/22、10/10、L 14–15/15）；8000/5173 已释放。详见 `docs/审查-review/v1.36.0-web-fallback-audit/report.md`。

## 73 v1.37.0 联网兜底总开关：可配置关闭与代价实测（2026-11-09）

### 73.1 做了什么

给 v1.36.0 审计过的「知识库低分 → 自动转全网搜索」兜底加**总开关**，默认保持原行为：

| 项 | 内容 |
|---|---|
| 配置 | `web_fallback_enabled: bool = True`（`src/config.py`） |
| 环境变量 | `WEB_FALLBACK_ENABLED`：`1/true/yes/on` 开，`0/false/no/off` 关 |
| 接入点 | `classify_node` 的 `agent_type == "hybrid" and web_enabled` 分支，追加 `and config.web_fallback_enabled` |
| 关闭语义 | 跳过 `web` 分支，继续按优先级：V-01 拒答 → `strict_kb` 拒答 → 检索恒空拒答 → clarify → 查询改写 → fallback；**全程不调用 `web_search`** |
| 不受影响 | 显式「联网」智能体（`agent_type=web`）、`kb_enabled=False`、离线模式 |
| 文档 | `.env.example` 新增说明块（含关闭方式与代价） |

### 73.2 实测结论（两态）

- **默认态四条基线**：v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **15/15**；与 v1.36.0 口径一致。
- **关闭态四条基线**：**89/89（67+22）、10/10、15/15，逐题 diff 0 变化**——因为评测 CLI 走「检索 + 判据」链路，本来就不消费 web 分支；H3 在评测集里是硬负例（本就应拒答）。
- **产品链路（真实 HTTP/SSE）才是开关生效的地方**：
  - H3「简历写作规范文档一共有多少字？」：默认 `web`（8 条网页引用）→ 关闭 `refuse`（可答性判定：有相关内容但无具体字数）。
  - C1 太阳系最大行星 / C2 2024 诺贝尔物理学奖：默认 `web` → 关闭 `fallback`（通用知识回答 + 「不来自企业知识库」声明，零引用）。
  - P1 大模型幻觉：两态均 `kb`（3 条知识库引用，不受影响）。
  - I1「我们公司今年的营收目标」：两态均 `refuse`（V-01 文案一致，开关不改变优先级）。
- 关闭态全程 **无 500、服务日志零联网调用**。

### 73.3 接手注意（重要）

> **关闭联网兜底会破 H3**：H3 在默认产品链路依赖 `web` 分支才有输出；关闭后变 `refuse`。公共常识/时效题也从 `web`（带网页引用）降为 `fallback`（无引用）。企业内网/合规禁外发场景才建议关闭，默认保持 `True`。
> 另外：本机当前系统代理会让 Tavily 请求 SSL EOF；本次实测通过 `NO_PROXY=api.tavily.com` 直连恢复（环境问题，非代码问题）。企业网络需要出网代理时，应把 `api.tavily.com` 加入直连白名单或正确配置代理。

### 73.4 验证

新增 `tests/test_v1370_web_fallback_switch.py`（默认转 web / 关闭不转且 `web_search` 零调用 / V-01 两态拒答）+ `tests/test_api.py::TestTokenChannelMatchesFinal::test_closed_web_fallback_no_500`；全量 pytest、前端 build、E2E dev/dist 见报告。证据：`docs/审查-review/v1.37.0-web-fallback-switch/report.md`、`logs/{_v137_probe.py,_v137_default*.json,_v137_closed.json,_v137_server_{default,closed}.log,eval_*_v137_{default,closed}.log,_diff_v137.out.txt}`。

## 74 v1.38.0 回答来源徽标四类可辨 + `qa_record.route` 持久化（2026-11-09）

### 74.1 做了什么

| 层 | 改动 |
|---|---|
| 数据库 | `qa_record` 增 `route TEXT`（**可空、无默认、无索引**）；`_ENRICH_COLUMNS` 走 `_ensure_columns` 幂等补列；`save_qa_record(..., route=None)`；`get_history` 原样返回 `route` |
| 后端图 | `audit_node` 落库时写入**已算好的** `state["route"]`，不参与判定、不改分支 |
| 前端 | `ChatView.vue` 用 `badgeFor(route, citations)` 统一实时与历史回放；`MainLayout.vue` 会话按钮加 `data-sid` 便于定位 |
| 测试 | 新增 `tests/test_v1380_qa_route.py`；E2E `test_new_session_appears_selected_after_answer` 改断言 |

### 74.2 徽标判定（引用优先，四类一眼可辨）

```
引用含 web        → 联网检索
引用非空          → 知识库依据
route=casual      → 闲聊
route=clarify     → 待补充信息 · 已暂停作答
route=refuse      → 未作答 · 知识库无相关内容
route=kb  (零引用) → 未作答 · 知识库暂不可用
route=web (零引用) → 未作答 · 联网未获可核验来源
route=tools       → 工具调用 · 无知识库依据
其余 fallback/direct → 无知识库依据（模型通用知识）
```

**纠错 4 处**：`kb` 空 context（知识库依据→知识库暂不可用）、`web` 零来源（联网检索→联网未获可核验来源）、`fallback/direct`（通用对话→无知识库依据）、`tools`（工具调用→工具调用 · 无知识库依据）。

### 74.3 迁移实测（既有 `app.db`）

- 迁移前 8 列 → 迁移后 9 列（尾部 `route`），行数不变，**666 条既有记录全 NULL**。
- 迁移中发现该库索引条目损坏（`idx_qa_session` 等，历史强杀进程遗留），`PRAGMA integrity_check` 确认非本次迁移引起；`REINDEX` 后 `integrity_check = ok`。
- 旧记录（NULL）前端走「引用反推」回退；**旧 `fallback` 与旧 `refuse` 无法精确区分**，属不可恢复的遗留限制——新记录不再有该问题。

### 74.4 验证与基线

- pytest **510 passed / 29 skipped**；build 退出码 0；E2E **dev 29 / dist 29** 全过；跑完 8000/5173 已停、端口释放。
- `src/db.py`、`src/agent/graph.py` 均在 `src` 下 → **`git diff -- src` 非空**，按纪律四条基线全部重跑：v2 **89/89**、H **10/10**、L **15/15**，与 v1.37.0 默认态逐题 diff **0 / 0 / 0**。
- 评测 CLI 不消费 `route`、不渲染徽标、不覆盖 `web` 兜底 → 基线 0 变化**不能**证明徽标正确；徽标由 HTTP/SSE 四题 + Playwright DOM（四题、8 路径、混排、实时/刷新）单独取证。

### 74.5 接手注意

> 新增 `route` 为**可空**，任何按 `route` 分支的统计都要显式处理 `NULL`（v1.38.0 之前的历史数据）。若要做「历史数据补 route」只能靠反推，且旧 `fallback` 与 `refuse` 不可区分。
> E2E 那条断言已不再依赖会话总数（旧会话 >50 截断时 `before+1` 必挂），改为「当前 thread 在列表 + `data-active` 唯一命中」，已用 56 条会话真实验证。

### 74.6 文档与证据

功能规格 §25、LLD §17、测试用例 §61（TC-063）、数据库设计 §3.6 + `qa_record` 表结构/DDL、README 版本历史、报告 `docs/审查-review/v1.38.0-no-citation-label/report.md`、TodoList。证据：`logs/{v138_migrate.txt,v138_sse.txt,v138_dom_four.txt,v138_dom.txt,v138_e2e_capacity_dom.txt,v138_e2e_capacity_test.txt,v138_pytest_full.txt,v138_build.txt,v138_dist_check.txt,eval_*_v138.log,diff_v138.txt,v138_e2e_dev.txt,v138_e2e_dist.txt}`。

## 75 v1.39.0 压测 / 测量轮：多 worker · 真实并发 · 长时间稳定性（2026-11-09）

### 75.1 交付与纪律

- **纯测量轮**：`git diff -- src` 为空；未改判定 / 拒答阈值 0.39 / 检索参数 / 题面 / 标注 / 分支顺序。所有结论来自真实 HTTP/SSE 与真实进程采样，测不到的项在 §75.7 明列，**不用推断冒充实测**。
- **新增可复用脚本** `scripts/loadtest.py`，子命令：`probe`（登录 + 单题冒烟）/ `concurrent`（并发梯度）/ `soak`（定时浸泡）/ `workers`（自起 uvicorn 多 worker + 进程树 RSS）/ `crosstalk`（多会话串号）。原始日志 `logs/v139_*`（已 gitignore）。
- **口径**：TTFT = 首个 `token` 事件；`t_final` = `final` 事件；`t_end` = 流关闭（final 后还有 usage / 标题 / 追问 / 记忆抽取，必须读完整流）；分位用**最近秩不插值**；错误分类 `http_<code> / client_timeout / connection_error / no_final_event / empty_route / final_parse:* / exc:*`。

### 75.2 多 worker（Windows 本地，无 Docker）

| N | OS 进程 | 业务 worker | 唯一监听 | 预热后总 RSS (MB) | 各 worker RSS (MB) | 健康就绪 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2（launcher + worker） | 1 | worker | **382.2** | 378.1 | 7–8 s |
| 2 | 4（launcher + supervisor + 2） | 2 | supervisor | **736.3** | 365.9 / 333.7 | 7–8 s |
| 4 | 6（launcher + supervisor + 4） | 4 | supervisor | **1448.2** | 368.3 / 352.0 / 355.6 / 335.7 | 7–8 s |

- **能跑**，spawn 模式正常、端口只监听一次、N 个 worker 真实存在且有业务请求（预热 `max(4*N,8)` 后各进程均有 RSS 增长）。
- **内存线性**：每加 1 worker ≈ **+354 MB**；BM25 缓存（进程内 LRU）与 Chroma PersistentClient 均不共享 → 部署按 **≈360 MB × N** 预留。
- **命中率测不出来**：`bm25_cache_stats()` 只有进程内实现，无 HTTP 端点、无日志，远程读不到，**不报稀释比例**。

### 75.3 真实并发（HTTP/SSE `/api/chat`，每档 40 请求，单位 ms）

| 并发 | 成功/失败 | 吞吐 req/s | TTFT p50/p95/**p99** | final p99 | end p50/p95/**p99** |
| --- | --- | --- | --- | --- | --- |
| 1 | 40/0 | 0.158 | 2790 / 3377 / **4587** | 5148 | 6302 / 7924 / **8334** |
| 4 | 40/0 | 0.615 | 2897 / 3686 / **3873** | 5227 | 6193 / 7801 / **8134** |
| 8 | 40/0 | **1.081** | 3328 / 5716 / **5945** | 7041 | 6764 / 9438 / **9891** |
| 16 | 40/0 | 0.966 | 4744 / 9989 / **10038** | 10834 | 8625 / 13698 / **21435** |

- **劣化点**：**8 并发开始**（TTFT p95 +55%、p99 +30%），**16 并发明显**（TTFT p99 翻倍、end p99 21.4 s）且吞吐较 8 并发 **−10.6%**（不再增长）。错误数四档全 0，无 5xx。
- **正确性**：160 条并发请求 `route=kb` 160/160、引用 section 命中 160/160；`crosstalk` 8 会话 × 2 轮 = 16 行，**foreign 0 / cite_miss 0**，未出现 A 的答案进 B 的会话。

### 75.4 三个已知风险点（逐条实测）

| 风险点 | 实测结论 | 证据 |
| --- | --- | --- |
| SQLite 并发写 `database is locked` | **0 次**；`qa_record` / `message_usage` 新增行数 == 成功数（四档 40/40、浸泡 1012/1012）；WAL 3.93→4.01 MB；`integrity_check=ok` | 日志全文检索 + 逐档前后计数 |
| BM25 缓存锁 | 临界区仅 dict 读写、索引构建在锁外；1→8 并发吞吐 ×6.8，**未见锁塌陷**；160 并发 route/引用无串库错配 | 并发梯度 + crosstalk |
| chromadb / hnsw 并发读 | `hnsw` / `Error creating hnsw segment reader` **0 次**、无 500、段未损坏；但**冷启动初始化竞争 4/4 复现**（P1） | 全新进程首请求日志 |

### 75.5 长时间稳定性（固定并发 4，实跑 30.08 分钟）

| 项 | 实测 |
| --- | --- |
| 时长 / 请求 / 吞吐 | **1805.06 s（30.08 min）/ 1012 / 0.561 req/s** |
| 成功 / 失败 | **1011 / 1**（`Read timed out`；final/meta/suggest 均已到达）；另 1 次上游 `Connection error` 致降级 `refuse`（非判定误拒） |
| 错误率 | **0.1%**，不随时间上升（10 等分桶无单调趋势） |
| RSS | 三口径（**不可互换**，v1.39.1 复核更正）：首末样本差 **372.7 → 597.6 MB（+224.9 MB，+60.3%，含冷启动爬坡）**、全程回归 **+2.88 MB/min**、末段 20–30 min 回归 **−5.22 MB/min**；原「594.6→606.1（+11.5 MB，+1.9%）」是 5 分钟桶均值差、「+2.9 MB/min」是全程回归，混用致矛盾 → **未观察到泄漏特征，30 分钟不足以判定「无泄漏」**（更正见 §76.5） |
| handles / threads / TCP | 619.5→648.4、85.3→88.1（停机回 74）、32.4→40.4（峰值 55），均非单调 |
| TTFT 漂移（首 10% vs 末 10%） | p50 **3000.4 → 3383.0 ms（+12.8%）**、p95 **4924.3 → 4558.4 ms（−7.4%）**，无单调退化 |
| 缓存条目数 | **测不出**（无端点/日志） |
| `app.db` | 43.46 → 82.32 MB（**+38.86 MB / 1012 ≈ 38.4 KB/请求**） |

### 75.6 问题清单（只报不修，等定）

| 编号 | 问题 | 是否需要修 |
| --- | --- | --- |
| **P1** | 冷启动 chroma 初始化竞争：全新进程首请求报 `Could not connect to tenant default_tenant…` / `'RustBindingsAPI' object has no attribute 'bindings'`，主库被静默跳过（`向量库不可达`），前 ~9 s 内 kb 题被路由到 `web`。4/4 次复现（含单 worker） | **v1.39.1 已修**（`chroma_init_guard` 串行化 + 降级日志升 error），见 §76 |
| **P2** | SSE 流 final 后偶发不关闭：1/1012（`Read timed out`，307.6 s），final/meta/suggest 已到达 | 观察；可加服务端 `finally` 关流 |
| **P3** | `app.db` 每请求 +38.4 KB（qa_record + usage + checkpoints） | 观察；长跑需留存策略 |
| **P4** | 多 worker 内存线性 +354 MB/worker | 设计约束，非缺陷；部署按 ≈360 MB × N 预留 |
| **P5** | 单 worker 8→16 并发只增延迟不增吞吐 | 观察；提吞吐应加 worker，而非继续加并发 |

### 75.7 本轮无法测的项

1. **BM25 缓存命中率 / 驱逐次数 / 多 worker 稀释比例**：无 HTTP 端点、无日志（需先加可观测端点，属代码改动，本轮不做）。
2. **Docker / 多副本 / 多机**：v1.35.0 已移除 Docker 形态，不在本轮范围。
3. **16 并发以上长跑**：按「不许把机器打崩」纪律未做（16 GB 机器、空闲约 4.27 GB）。
4. **真正的内存泄漏判定**：需 ≥2 h 同负载；本轮 30.08 min 只能报「未观察到单调增长」，不能报「无泄漏」。
5. **HNSW 段级内部完整性**：无独立校验工具；只能报「无报错、无 500、integrity_check ok」。
6. **多 worker × 空语料 / 多 worker × 写路径**：未构造，仍属未验证。

### 75.8 复现命令

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py scripts/loadtest.py probe --port 8000
& $py scripts/loadtest.py concurrent --port 8000 --levels 1,4,8,16 --requests 40 --cool-down 5
& $py scripts/loadtest.py workers --port 8010 --workers 1,2,4 --requests-per-worker 4 --start-timeout 300
& $py scripts/loadtest.py soak --port 8000 --concurrency 4 --minutes 30 --sample-interval 5
& $py scripts/loadtest.py crosstalk --port 8000 --threads 8 --rounds 2
```

### 75.9 收尾状态

- 8000 / 8010 监听 **0**、python 进程 **0**；`app.db` `integrity_check=ok`、`qa_record` 1933 行、82.32 MB。
- README 顶部与版本历史已更新为 v1.39.0；本轮**未提交 Git**，待确认。报告：`docs/审查-review/v1.39.0-load-test/report.md`。

## 76 v1.39.1 P1 冷启动竞态修复 + RSS 口径重核（2026-11-10）

### 76.1 根因（一句话）

**主库 `kb_collection` 的首次 `get_collection` 并发初始化 chromadb 全局 System**：chromadb 1.5.9 的 `SharedSystemClient._create_system_if_not_exists`（`shared_system_client.py:29-49`）无锁 check-then-act——先写 `_identifier_to_system`（`:34`）再 `start()`（`:39`），而 `bindings` 到 `rust.py:122` 才赋值；后到线程拿到半成品 → `'RustBindingsAPI' object has no attribute 'bindings'`；失败路径 `client.py:113-115 _release_system()` 又把共享 System pop 掉 → 后续 `KeyError(persist_dir)` / `Could not connect to tenant default_tenant`；`agent/graph.py::build_graph` 逐库 `except Exception` 只 WARNING 跳过 → 主库 2532 块整库消失、只剩旁路 2 库 8 块 → kb 题落 `web`。

### 76.2 修法（串行化，不是重试）

- `src/document/indexer.py` 新增 `chroma_init_guard(persist_dir)`：`threading.RLock` + `_CHROMA_READY_DIRS` 就绪集合；同一 `persist_dir` **首次初始化串行**，后来者**阻塞等待**；仅构造成功才登记 ready（失败不登记，异常向上抛）。
- 覆盖 4 个构造点：`get_collection` / `build_index` / `reset_collection` / `src/api/admin.py::spaces`。
- `src/agent/graph.py`、`src/api/knowledge.py` 的降级日志 `warning` → `error(exc_info=True)`，失败**显式可见**；FR-026 单库降级语义与判定/路由未改。

### 76.3 冷启动矩阵

| 形态 | 修前 | 修后 | 首问延迟（健康后） | `route=kb` | 主库块数 |
| --- | --- | --- | --- | --- | --- |
| N=1 | `v139_worker_n1.log` L8-10 复现 | **6/6 通过** | 211–235 ms | 48/48 | 2532 ×6 |
| N=2 | `v139_worker_n2.log` L13-14 复现 | **3/3 通过** | 228–258 ms | 24/24 | 2532 ×3 |
| N=4 | `v139_worker_n4.log` L21-22 复现 | **3/3 通过** | 220–262 ms | 24/24 | 2532 ×3 |
| N=1 浸泡 | `v139_soak_server.log` L15 复现 | — | — | — | — |

- 修前 **4/4**（其中 `v139_worker_n1` 与 `v139_soak_server` 均为**单 worker**）→ **竞态与 worker 数无关**，只要求同一进程内 ≥2 个并发首请求（v1.39.0 首屏 8 条并发预热满足）。
- 修后 **12/12 次冷启动 0 复现**，`route=kb` **96/96 (100%)**，`向量库不可达` / Traceback / ERROR 均 **0**，每次跑完端口 0 监听、0 残留进程。采集脚本 `scripts/coldstart.py`（50 ms 轮询健康 + 健康后立即 8 并发）。

### 76.4 回归测试（证明修复前会红）

`tests/test_chroma_init_race.py` 4 条：串行化生效 / 并发首建不抛错 / 冷启动后首问不降级 / **注入回退**（`chroma_init_guard` 置 no-op + `System.start` 内 sleep 0.6 s）。注入回退实测（`logs/v1391_race_probe.txt`）：`graphs_built=1`、3 条异常（`AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'`、2 条 `KeyError(...chroma_db)`），与 v1.39.0 生产日志同型 → 修复前必红。

### 76.5 RSS 口径更正

| 口径 | 数值 | 原报告问题 |
| --- | --- | --- |
| 首末样本差（raw 358） | 372.7 → 597.6 MB = **+224.9 MB（+60.3%）** | 原报告未给，含冷启动爬坡 |
| **全程回归**（clean 340） | **+2.88 MB/min**（raw +4.41） | 「+2.9 MB/min」即此，算对但**未标口径** |
| 首/末 5 分钟**桶均值**差 | 594.6 → 606.1 = **+11.5 MB（+1.9%）** | **误标为「30 分钟涨幅」**（首桶含爬坡、且是桶均值非首末样本） |
| 末段 20–30 min 回归 | **−5.22 MB/min** | 原报告未给 |
| 分段斜率（0/5/10/15/20 min 起） | +2.88 / +6.20 / +5.76 / +2.17 / −5.22 | 非稳态，单斜率不可外推 |

- **原表述错在哪**：桶均值差 ↔ 全程回归斜率混排，导致 2.9×30≈87 MB 与 +11.5 MB 表面矛盾；两个数字各自算术无误，错在标签。已在 v1.39.0 报告新增 §4.3 并保留该段记录。
- **无法复原**：18/358 采样点 `proc_count==2` 但 RSS 仅 56–288 MB（采样线程未枚举到 worker），真实分布**重建不了**；原始未存逐进程 RSS，**不推算**。

### 76.6 回归与验证

| 项 | 结果 |
| --- | --- |
| 四条基线 | v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **15/15**（区间 14–15） |
| 逐题 diff（v1.38.0 → v1.39.1） | **changed questions = 0**（`logs/diff_v1391.txt`） |
| 全量 pytest | **514 passed / 29 skipped**（v1.39.0 为 510，+4 为新增） |
| 前端 build | 退出码 0（vite 5.4.21，1671 modules，10.95 s） |
| E2E dev / dist | **29 passed / 29 passed** |
| 收尾 | 8000 / 5173 / 4173 监听 **0**、无残留项目进程 |

### 76.7 接手注意

1. `chroma_init_guard` 的 ready 集合是**进程内**的；多 worker 各自初始化自己的 System，跨进程不构成竞态，无需分布式锁。
2. 该 guard 只包**构造函数**，`from_documents` 等重活在锁外，不拖慢入库。
3. 若将来升级 chromadb，务必重跑 `tests/test_chroma_init_race.py` 与冷启动矩阵（`scripts/coldstart.py`）——上游可能修掉该竞态，也可能改变 `bindings` 时序。
4. P2（SSE final 后偶发不关流，1/1012）仍未修。

### 76.8 文档与证据

README 顶部 + 版本历史、本交接 §75.5/§75.6/§76、v1.39.0 报告 §4.3、v1.39.1 报告 `docs/审查-review/v1.39.1-p1-fix/report.md`。证据：`logs/v1391_coldstart_{165936,170027,170303,170442}.jsonl`、`logs/v1391_cold_*.log`、`logs/v1391_race_probe.txt`、`logs/v1391_rss_recheck.txt`、`logs/eval_*_v1391.log`、`logs/diff_v1391.txt`、`logs/v1391_pytest_full.txt`、`logs/v1391_vite_build.log`、`logs/v1391_e2e_{dev,dist}.txt`。

## 77 功能冻结规矩（v1.39.1 起，长期有效）

> 本节是**纪律条款**，不是建议。v1.39.1 之后进入功能冻结期，任何人（含 AI）改代码前先对照本节。

### 77.1 只允许三类改动

1. **崩溃**：HTTP 500、服务起不来、进程挂掉（含启动失败、端口被占导致不可用）。
2. **用户看到错误结果**：不是「不够好」，而是**明确错误**——答非所问、来源标错、数据算错。
3. **基线掉分**：四条基线（v2 正向 **67/67**、负向 **22/22**、H **10/10**、L **14–15 区间**）任一低于当前实测值。

### 77.2 除此之外一律不实施

性能再优化、体验打磨、新功能、新开关、新指标 —— 全部记入 `docs/计划-plan/TodoList.md` 的**「冻结期候选」**清单，只登记、不写代码。

### 77.3 理由（简短）

- 单次改动需重跑**四条基线 + 全量 pytest + E2E**，成本约 **30–40 分钟**；
- 四条基线自 **v1.34.1** 起稳定未抖（v2 67/67、22/22、H 10/10、L 14–15），继续改动的**边际收益已低于风险**。

### 77.4 本轮登记的两条已知边界（不构成本轮修复义务）

1. **库降级对用户仍不可见**：v1.39.1 只把「向量库不可达」日志从 WARNING 升到 ERROR（`src/agent/graph.py`、`src/api/knowledge.py`），**若某个库真的坏掉，系统仍会在少一个库的状态下继续跑**，用户端表现是「知识库没命中 → 联网」，没有任何显式提示。彻底解决需动 **FR-026 单库降级语义 + 前端文案**，本轮不做。
2. **内存泄漏未证伪**：v1.39.0 的 30 分钟浸泡 RSS 分段斜率为 **+2.88 / +6.20 / +5.76 / +2.17 / −5.22 MB/min**，**非稳态**、末段为负；只能表述为「**未观测到单调增长**」，**不能宣称无泄漏**。定性判定需 **≥2 小时**浸泡复测，本轮未做。

## 78 v1.40.0 `app.db` 增长治理（F-05，冻结期例外 / 用户授权）

> **冻结期例外第一例，用户已显式授权**。够格理由：`app.db` 单调增长属「最终会崩」——按 38.4 KB/请求外推，10 万请求约 +3.8 GB；磁盘写满后 SQLite 写入失败会连带会话落库、用量统计、LangGraph 检查点全部失败，问答链路不可用且**重启不可恢复**。本版本**不改**判定、阈值 0.39、检索参数、题面标注、生成内容。

### 78.1 诊断结论（先拆数字）

- `page_size=4096`、`freelist_count=3`（≈12 KB）、`auto_vacuum=0`、`journal_mode=wal` → **不是空闲页/碎片/索引膨胀**。
- 静态归因（93,069,312 B 快照，DROP+VACUUM 差值法）：`checkpoints` **65.39 MB（70.72%）**、`writes` **23.91 MB（25.86%）**、`qa_record` 2.19 MB（2.37%）、`session` 0.27 MB、`memory` 0.24 MB、`message_usage` 0.23 MB，其余 <0.05%；归因合计 92.46 MB vs 文件 93.07 MB（差 0.65%）。
- 动态归因（真实 SSE 40 请求 + 2 预热）：`checkpoints` **1,228,800 B（70.1%）**、`writes` **442,368 B（25.2%）**、`qa_record` 49,152 B（2.8%）、`message_usage` 12,288、`memory` 4,096、`session` 4,096；归因合计 1,740,800 vs 文件增量 1,753,088（差 3 页）。
- **每轮写 8 个检查点 + 14 条 writes**，且 `context` 文本同时存在于两类 BLOB、历史轮次在每个新检查点中整份重复 —— 这才是「一条问答 1–2 KB 却涨 40 KB」的根因。
- **口径核对：38.4 KB 正确**。它只算 `app.db` 主文件（十进制 MB），WAL 单列 3.93→4.01 MB（≈79 B/请求），**未混算**。本轮同口径实测 40.45–40.86 KB/请求（+5%–6%，浸泡样本含拒答/失败轮与记忆条数波动）。

### 78.2 修复（默认保守）

| 变量 | 默认 | 行为 |
|---|---|---|
| `DB_CHECKPOINT_KEEP` | **2** | 每 thread 只留最新 2 个检查点，SSE `finally` 中裁剪（失败降级）；`0` = 关闭 |
| `DB_RETENTION_DAYS` | **0** | 审计/用量/未确认记忆保留天数；**0 = 一条不删** |
| `DB_RETENTION_MAX_ROWS` | **0** | `qa_record`/`message_usage` 最多保留行数；0 = 不限 |
| `DB_RETENTION_BATCH` | 500 | 清理单事务行数（分批 + `busy_timeout=5000`） |
| `DB_OPTIMIZE_ON_STARTUP` | 1 | 启动 `PRAGMA optimize`（毫秒级） |
| `DB_VACUUM_ON_STARTUP` | **0** | 启动 `VACUUM`（锁库 + 1× 临时空间，实测 2.23 s / 并发写阻塞 1.73 s） |
| `KB_DB_PATH` | `app.db` | 库路径覆盖（测试/运维） |

- `memory` 只删 `pending`/`rejected` 超期项，`confirmed` 永不删；`session` 一行不删。
- `auto_vacuum` **默认不启用**，仅在 `scripts/db_maintenance.py --enable-auto-vacuum` 显式开启（需整库 VACUUM 一次）。**本机库已于 2026-11-10 开启（`INCREMENTAL`=2），见 §78.7；换库/新环境仍需重跑一次**。
- 维护脚本 `scripts/db_maintenance.py`：`--stats` / `--cleanup` / `--prune-checkpoints` / `--vacuum` / `--enable-auto-vacuum`。

### 78.3 实测

| 组 | 配置 | 请求 | 文件增长 | B/请求 |
|---|---|---:|---:|---:|
| 改前（旧代码） | 无裁剪 | 40 | 1,634,304 | 40,857.6 |
| 对照（新代码） | keep=0 | 40 | 1,617,920 | 40,448.0 |
| **改后默认** | keep=2 | 40 | 544,768 | **13,619.2（−66.7%）** |
| 改后激进 | keep=1 | 20 | 139,264 | **6,963.2（−83.0%）** |

- 清理（`days=30`）：`qa_record` 5,083→100、`message_usage` 1,689→100、`memory` 1,525→2，0.1 s；文件**不缩**、freelist 972 页（≈3.98 MB）；`VACUUM` **94,904,320→90,349,568（−4.55 MB，2.23 s）**，并发写最长阻塞 1.731 s、锁错误 0。
- 完整性：窗口内 100 条可读、`get_history` 回放 10/10、`confirmed` 记忆保留、`session` 未删、`PRAGMA integrity_check=ok`。
- 启动期接线实测（`DB_RETENTION_DAYS=7`、`DB_VACUUM_ON_STARTUP=1`）：删 194/51/43 行，`VACUUM` 93,069,312→92,225,536（1.91 s），窗口外残留 0。

### 78.4 回归

四条基线 **89/89（67+22）、10/10、L 14–15/15（区间，受 L9 判定抖动影响；单轮实测 15/15）**，逐题 diff **0**；pytest **520 passed / 29 skipped**（+6 新增）；build 退出码 0；E2E **dist 29 / dev 29 passed**。

### 78.5 接手注意

> **先读 §0**：本轮有两条硬边界——① 默认配置下仍是无限增长（`DB_RETENTION_DAYS=0` 是「不删数据」的安全默认，**不是「增长已解决」**，上云前必须设 90）；② `DB_CHECKPOINT_KEEP=2` 对 **≥10 轮长对话**的早期信息带入**未验证**（残留风险，非已验证安全；回退=调大 KEEP）。

1. 裁剪只留最新检查点，LangGraph 续聊依赖最新状态 —— 新测试用 `SqliteSaver.get_tuple` 守住；若升级 langgraph 需重跑。
2. 「13.6 KB/请求」是**每请求新会话**的上限口径；同会话续聊增量更小但**不为 0**（每轮仍写 `qa_record` + 2 个检查点，且检查点随历史变长而变大），**未做 1000 轮同会话实测**，不要拿任一口径做容量承诺。
3. 生产如要压体积，先 `--cleanup --days N` 再 `--vacuum`（低峰执行）；**不要**在启动期打开 `DB_VACUUM_ON_STARTUP`（会拖慢启动并阻塞首屏写入）。
4. 既有孤儿数据（`qa_record` 12 条、`message_usage` 74 条，`session_id` 缺失，2026-10-21～11-09）未清理，非本版本引入。

### 78.6 文档与证据

报告 `docs/审查-review/v1.40.0-appdb/report.md`；日志 `logs/v140_*`、`logs/eval_*_v140.log`、`logs/_diff_v140.out.txt`、`logs/_diag/*`（均 gitignore）。

### 78.7 本机运维记录：开启 `auto_vacuum` 并执行 `VACUUM`（2026-11-10，随 v1.40.1 提交）

> 定性：**运维操作**，只切 SQLite header 开关 + 一次文件级 `VACUUM`；未改判定/阈值/检索参数/生成内容，未动 `checkpoints` / `writes` 数据，未删表清数据。唯一代码改动是维护脚本文案与 WAL 截断（`scripts/db_maintenance.py`，非业务代码）。

**模式选择**：`INCREMENTAL`（`PRAGMA auto_vacuum=2`）而非 `FULL`（1）。`FULL` 每次提交都要搬页并截断文件，写放大与提交延迟高，在线服务不适合；`INCREMENTAL` 只把空闲页记入 freelist 指针，由 `PRAGMA incremental_vacuum(N)` 按需回收，可控且不长锁库。**代价：必须有人触发**（见下「后续影响②」）。

**前置**：服务已停（8000/8010/8011/8012/5173 无监听、`python` 进程 0、库目录无 `-wal`/`-shm`）；备份 = 先 `wal_checkpoint(TRUNCATE)`（返回 `(0,0,0)`）再整库复制到 `logs/db_backup_20261110/app.db`（93,069,312 B）。该备份已于 2026-11-12 按用户确认清理删除；下表所有数字为**清理前实测**，已完整记录于此，不再依赖备份文件存在。

| 项 | 改前 | 改后（VACUUM 完） | 最终（冒烟 + 二次 VACUUM 后） |
|---|---:|---:|---:|
| 文件字节 | 93,069,312 | **92,606,464（−462,848，−0.50%）** | 92,643,328 |
| WAL 字节 | 0 | 0 | 0 |
| `page_size` | 4096 | 4096 | 4096 |
| `page_count` | 22,722 | 22,609（−113 页 = −462,848 B） | 22,618 |
| `freelist_count` | 3 | **0** | 0 |
| `auto_vacuum` | 0（NONE） | **2（INCREMENTAL）** | 2 |
| `journal_mode` | wal | wal | wal |
| `integrity_check` | ok | ok | ok |
| `foreign_key_check` | 90 条既有孤儿 | 90 条（逐行相同，无新增） | 90 条 |
| 各表行数合计 | 53,285 | 53,285（**逐表全一致**） | 53,285 + 冒烟正常写入 |

- 耗时：`scripts/db_maintenance.py --enable-auto-vacuum` 整条命令 2.63 s（含解释器启动 + 两次 `wal_checkpoint` + `VACUUM`）；修正脚本后复跑（mode 已是 2）`VACUUM` 本体 1.93 s，文件 92,692,480 → 92,643,328 B（回收冒烟产生的 12 个空闲页）。
- **`auto_vacuum` 只写 header 标志，必须紧跟一次 `VACUUM` 才生效**——脚本已内置该顺序；只执行 PRAGMA 不 VACUUM 等于没开。
- 冒烟（`:8020`，真实链路）：`/api/health` 200 → 登录 200 → `POST /api/chat` SSE **288 帧 / 279 token 帧 / `event: final` 命中**（`route=web`、`citations=2`、`answer_len=475`，返回四档差旅标准表）→ `GET /api/sessions/{id}/history` 200、1 条记录可回放（`turn_id=2263`）；停服后 `python` 进程 0、8020 无监听、无 `-wal`/`-shm`。
- 冒烟的正常写入（非清理）：`session` +2、`qa_record` +2、`message_usage` +2、`checkpoints` +4、`writes` +2，合计 +12 行；其余表逐表不变。

**后续影响（务必如实告知）**：

1. 开启后**新删除**产生的空闲页会由 auto_vacuum 机制管理，但**历史已产生的碎片只被本次这一次 `VACUUM` 清掉**（`freelist 3→0` 就是这 3 页）——不是「以后永远自动瘦身」。
2. `INCREMENTAL` 模式下回收要靠 `PRAGMA incremental_vacuum(N)` 或脚本/定时任务触发。**当前服务与脚本都没有任何定时触发**，所以**不配置定时就不会自动回收**：删除后文件不会自己变小，只是空闲页记进 freelist 供下次复用。
3. 开关存在库文件 header 里，不读环境变量；**换库 / 新建库 / 换机器要重新执行一次** `--enable-auto-vacuum`。默认配置下 `app.db` 仍是无限增长的（见 §0.1），auto_vacuum 只解决「空间复用/回收」，不解决「数据量增长」。

### 78.8 发布授权统一与授权层对账（2026-11-11，随 v1.41.0 提交）

> 定性：**根因修复 + 授权层对账**，不改判定 / 阈值 0.39 / 检索参数 / 题面 / 标注 / 生成内容，不删语料、不删测试。

**问题**：发布态（员工是否可见）此前散落在三条写入路径各自实现——上传接口、CLI `build`、空间移入移出——判据不一致，导致「索引里有的文档未必有授权、有授权的未必在索引里」，员工侧可见范围无法解释。

**修法（唯一写入点）**：

1. 新增 `src/document/visibility.py` 作为**唯一授权写入点**：`apply_visibility`（True → `set_visibility`，False → `remove_visibility`）、`publish_on_ingest`（`published=None` 时跟随策略清单）、`publish_sources`、`should_publish`（精确匹配或 `目录/` 前缀）、`load_policy`（读 `data/visibility-policy.json`）。
2. `data/visibility-policy.json`：`default: published` + 20 条 `unpublished`；求职目录以**前缀**形式登记 `经验仓库/01-文档-docs/求职-job-hunting/`（覆盖未入索引的同名副本，防止 `build --rebuild` 重复入库）。
3. `src/api/docs.py`：上传入库后统一 `publish_on_ingest`，返回体含 `visible`；`published` 表单参数改为 `str | None`（`bool | None = Form(None)` 缺失时会被 pydantic 变成 `False`）。
4. `src/api/spaces.py`：移入 / 移出统一走 `_apply_visibility` → `publish_on_ingest`；空间文案改为「企业共享库」/「草稿区」。
5. `src/main.py`：CLI `build` 的 `--add` 与全量分支均调用 `_publish_after_build`（先 `init_db`），新增 `--draft`（`published=False`）。
6. 前端 `SpaceDetailView.vue` 的 `toggleVisibility` 修复：草稿区「发布到共享库」原先请求 `/spaces/private/docs/{source}/visibility`，后端按 private 落成**未发布**（实测 `200 {"visible": false}` 且 `doc_visibility` 无记录）；改为统一请求 `/spaces/shared/docs/{source}/visibility`，`POST` = 发布、`DELETE` = 撤回。

**对账结果（实测）**：

- 索引共 **127 篇 / 2,540 块**（`kb_collection` 2,532 + `kb_FAQ_hezk` 2 + `kb_clarify_demo` 6）。
- 发布态：**已发布 107 篇 / 2,164 块**；**未发布 20 篇 / 376 块**。
- `doc_visibility` 清理幽灵后 **109 → 107 行**，与索引 source **完全对齐**：缺授权 0 篇、幽灵 0 条、重复 0 条、非 employee 角色 0 条。
- 开关闭环实测（真实路由 + 真实库/索引，样本 `简历写作规范-resume-writing-standard.md`）：旧 private 路径 `visible: false` 且 DB 无记录（Bug 复现）→ `POST shared` → `visible: true` 且员工检索 top5 命中该文档 2 条 → `DELETE shared` → `visible: false` 且 top5 立即消失 → 结束恢复原状。
- 员工侧基线（进程内 monkeypatch 注入 `visible`）：**v2 44/67 正 + 22/22 负**、H 10/10、L 15/15；**23 道失败全部与简历规范相关，1:1 对应 24 道失效题**（其中「五、关联资源」为假通过——命中另一文档同名节）；非简历题 43/43；H06 为口径冲突题，剔除后 9/9。管理员口径 v2 仍 67/67 + 22/22。

**回归**：`tests/test_visibility_unified.py` 5 passed；全量 pytest **525 passed / 29 skipped**（465.55 s）；前端 `npm run build` 通过（仅 chunk 体积告警）。

**证据**：`logs/_diag/`（`reconcile.json`、`reconcile*.log`、`live_toggle.json`、`visibility_backup_20261111_162011.json` 等，均 gitignore，未提交）。

### 79 模板短文档重排补充文档身份（v1.42.0，2026-11-12）

> 定性：只改**重排送评文本**，不改阈值（`rerank_refuse_threshold=0.39` 未动）、不改判定判据、不改题集、不重建索引、不动授权表。

**79.1 根因**

- 两道员工题集失败题的目标文档都在 `经验仓库/04-模板-templates/`：
  - `Agent 定义模板头部要求填写的「Agent 类型」有哪几个可选值？` → `Agent定义-模板-agent-definition-template.md` :: `Agent 定义 - [Agent 名称]`
  - `项目 TodoList 模板的「任务书」里，每个步骤条目下必须写哪两个属性？…` → `项目TodoList-模板-project-todolist-template.md` :: `任务书`
- 模板正文只有占位符（如「Agent 类型：[评审 / 审查 / 验证]」），**区分词「模板」「TodoList」「项目」只存在于文件名与父目录，不进 `page_content`**；送进 Cross-Encoder 的文本因此没有文档身份，相关性分被压到 **0.17~0.24**，低于 0.39 被 `by='score'` 拒答（不是可答性判定拦的）。
- 通道名次同样靠后：Agent 题向量 **310/2154**、BM25 **16/2164**（正好卡 16 名门槛）、RRF 32/32；TodoList 题向量 **710/2154**、BM25 **6/2164**、RRF 12/32。模板块本身极短（31 块字符 min/中位/max = 18/39/145），短块绝对分天然偏低。

**79.2 做法与门控**

- `src/retrieval/hybrid.py`：新增常量 `TEMPLATE_RERANK_DIR = "经验仓库/04-模板-templates/"`、`TEMPLATE_RERANK_QUERY_KEYWORD = "模板"`，以及具名门控 `_template_rerank_prefix(doc, query)`（返回空前缀 = 不命中）。
- `_rerank_text` 在原有「表格块拼 `路径：<section_path>`」之后追加：`文档：<文件名主干>\n`（`<文件名主干>` = source 去目录去扩展名）。**没有加 `section_path`**，表格逻辑一字未动。
- 门控两条同时满足才生效：① `metadata.source` 以模板目录开头；② 问句含「模板」。要求②的原因：实测无门控时，20 道含模板块的非模板题里有 2 道由通过变失败（employee thread_id、graph 节点 import）——模板块被抬分后挤掉原本正确的块；门控后这 3 道含「模板」但候选池无模板块的题（LangChain / Vue / P0 用例模板）也不受影响。
- 可观测点：`rerank()` 统计命中块数，命中时打 `rerank 命中模板前置分支：N/M 块（问句含「模板」）`（logger `retrieval.hybrid`，INFO），未命中不打印。
- 单测：`tests/test_hybrid.py` 新增 3 条（命中加前缀 / 问句不含「模板」不加 / 非模板目录不加），全离线。

**79.3 实测数字（2026-11-12 实跑）**

- 稳定性（两道模板题各连跑 3 次，目标块均 top1）：

  | 题 | 第 1 次 | 第 2 次 | 第 3 次 |
  |---|---|---|---|
  | Agent 模板 | 0.4035 | 0.4029 | 0.4052 |
  | TodoList 模板 | 0.5756 | 0.5725 | 0.5756 |

- 员工题集（visible = 107 篇已发布）：正向 **127/138 = 92.03%**（改动前 125/138），负向 **16/16 = 100%**；逐题 **+2 变过 / 0 变挂**，新过的就是上面两道模板题。
- 管理员 v2：**67/67 正 + 22/22 负**；H **10/10**；L **15/15**。
- pytest 全量：**528 passed / 29 skipped**（281.89 s；双口径改动后复跑 282.68 s，同为 528/29）。

**79.4 风险点（必须如实交接）**

- **Agent 模板题 rerank 余量只剩 +0.0129**：三次最低 0.4029，阈值 0.39，比诊断时的 0.4066 更薄。任何影响候选池 / 重排模型的改动都要重跑这道题，0.39 附近抖动一次就会掉回拒答。
- 方案 1 **不改善向量与 BM25 名次**（310/2154、16/2164 原样），只动重排送评文本；若以后有人调 `hybrid_candidate_k` 或 `RERANK_CANDIDATE_FACTOR`，Agent 题可能直接掉出候选池。
- 经验文档模板的「五、关联资源」仍是**宽松判据假通过**（命中其他文档同名节），本轮未修。

**79.5 方案 2（未采纳，进候选）**

- 方案 2 = 入库侧根治：切分时把「文档：<文件名>」写进块头（或写进 `page_content`），让文档身份进入向量与 BM25 的建库文本。
- 放弃原因：需**重建全量索引**（本轮硬约束禁止），会改动全部块的送评/向量文本，影响面覆盖 2,164 块，无法在本轮用两条基线闭环验证；收益是能同时修向量通道 310/710 的名次，比方案 1 更彻底。列为后续候选，重启前须先完成全量索引重建与四条基线复跑。

**79.6 双口径指标（同批交付，宽松判据未动）**

- `src/eval/metrics.py`：`_judge` 新增并列字段 `strict_hit`（topK 是否含「item.source 同节」块）与 `strict_passed`（未拒答 且 strict_hit）；`EvalReport` 新增 `strict_hit_rate` / `strict_items`；`print_report` 每行改为 `[宽松判据 PASS/FAIL | 严格判据 PASS/FAIL/NA]`，文末单列「宽松判据过/严格判据挂」「宽松判据挂/严格判据中」。**宽松判据 `passed` 的计算逻辑一个字未改**。
- `src/eval/dataset.py`：`EvalItem` 增 `source` 字段（`row.get("source", "")`）；题集无该字段时严格判据记 `None`（NA），不计入分母。
- 实测（2026-11-12，同一天重跑）：员工宽松判据 **127/138**、严格判据 **126/138**（差 1 道：经验文档模板「五、关联资源」跨文档同名节假通过）；口径不一致还有 5 道「宽松判据挂/严格判据中」，均被 `by='answerability'` 拦下（检索已含本 source 同节）。v2 正向 **67/67**，但题集无 `source` 标注 → 严格判据 **67 题 NA**，不可判定；H **10/10**、L **15/15**，两口径等价。
- **后续（2026-11-12，补标注后）**：`data/eval_dataset_v2.json` 的 **67 道正向题**已按索引真实字符串回填 `source`（未改题干 / `expected_section` / 阈值 / 判据；22 道负向题不动）。校验 67/67 的 `(source, expected_section)` 对均存在于 `kb_collection`，0 个 source 不存在。复跑：宽松判据 **67/67 + 22/22**（与补标注前一致，证明标注未影响宽松判据）、严格 **67/67**、口径不一致 **0** 道；负向题无 `source` 语义，不进入严格分母。证据：`docs/审查-review/v1.42.0-metrics/eval_v2_after_source.log`、`docs/审查-review/v1.42.0-metrics/v2_fill_source.txt`。
- 指标卡见 `docs/计划-plan/指标卡-metrics-card.md`（所有数字带来源）。

**证据**：`docs/审查-review/v1.42.0-metrics/` 下的 `template_recall_diag.txt`、`template_rank_diag.txt`、`template_fix_sim.txt`、`stability_template_prefix.txt`、`emp_baseline_result.json`（改动前备份 `emp_baseline_result_before_v142.json`）、`emp_baseline_dual_v142.log`、`eval_v2_dual_v142.log`、`eval_h_dual_v142.log`、`eval_l_dual_v142.log`、`pytest_all_dual_v142.log`（**已入库**，同目录 `README.md` 有说明）。

### 80 删除文档同步撤销发布授权（v1.42.1，2026-11-13）

> 定性：只补「删文档 → 撤授权」的收口；不改检索、判定、阈值、题集、索引与授权语义，本版不重建索引、不重跑检索基线。

**80.1 缺陷**

- `DELETE /api/docs/{source}` 依次删向量 → `chunk` → `doc_meta` → 源文件，全程没有撤销 `doc_visibility`。该表只有 `(source, role)` 唯一索引、没有外键级联，删一篇已发布文档就会留下 1 条孤儿授权行（员工侧检索靠向量不会命中，但授权层对账会多一行）。
- 修复前库内暂无此类脏数据：`doc_visibility` 107 条与 Chroma source 集合 **107/107 全命中**，属「代码有缺口、数据暂时干净」的潜在缺陷，本次属兜底修复。

**80.2 改动**

| 入口 | 位置 | 处理 |
|---|---|---|
| API 删除 | `src/api/docs.py` `delete()` | 在 `delete_by_source` 之前调用 `apply_visibility(cfg.db_path_abs, source, False)`；顺序 = 先撤授权再删数据，中途失败最坏是「文档还在、已转未发布」 |
| CLI `build --remove` | `src/main.py` | 定位到唯一 source 后先 `init_db` + `apply_visibility(..., False)`，再 `delete_by_source` |
| CLI `build --rebuild` | `src/main.py` | 重建前记录该 collection 的来源集合，重建后由新增的 `_revoke_removed_auth` 对「已从 `data/` 消失」的来源撤授权 |

- 其余删除入口已逐条核对，**无需补**：
  - `DELETE /api/docs/folders/{folder_id}` → `db.delete_folder` 只删文件夹、文档归位「未分类」，不删文档，授权仍对应真实文档；
  - `DELETE /api/kb/{kb_id}` → 有 `count_kb_docs` 守卫，库内还有文档直接 400 拒删；
  - `DELETE /spaces/{key}/docs/{source}/visibility` → 本身就是撤授权动作；
  - `DELETE /api/wiki/pages/{page_id}` → 只删 Wiki 页面，不涉知识文档。
- 边界：`apply_visibility` 只删 `employee` 角色行，与 v1.41.0「发布态 = employee 行」口径一致；非 employee 行仅可能由 CLI `user --grant --role` 手工写入，当前库 0 条。

**80.3 回归**

- `tests/test_visibility_unified.py` 新增 3 条：`test_docs_delete_revokes_visibility`（上传即发布 → API 删除 → 授权行与员工可见性同时消失）、`test_cli_build_remove_revokes_visibility`、`test_cli_rebuild_revokes_removed_source`。
- 全量 pytest：**531 passed / 29 skipped**（296.41 s；改动前 528 passed / 29 skipped，新增 3 条全部通过）。

### 81 员工端模型归属（v1.43.0，2026-11-13）

> 定性：只给 `model_config` 补归属（`owner_id`，NULL=公共）并把「建/用」开放到员工端；检索、判定、阈值、题集、索引零改动，不重跑四条基线。

**81.1 背景**

- 此前模型配置是「admin 写 / 全员读」：员工只能用 admin 配的公共模型，无法接入自己的模型服务（自己的 Key / 自己的 base_url）。
- 口径：`model_config` 加 `owner_id`（NULL=公共，admin 管理）；admin 见全部，employee 只见公共行 + 本人私有行；employee 建模强制归属本人且 `is_default=False`；改/删仅 admin 或 owner；「设为默认」仅 admin；chat 显式 `model_id` 越权 403。

**81.2 改动**

| 位置 | 改动 |
|---|---|
| `src/db.py` | DDL 加 `owner_id INTEGER NULL`；`init_db` 幂等 `ALTER TABLE` 迁移；`create_model_config` / `list_model_configs` / `get_default_model_config` / `update_model_config` 带 `owner_id` 参数（视角过滤 / 视角默认行解析） |
| `src/api/model_configs.py` | `_view_owner_id` / `_can_view` 助手；list / create / test_connection / patch / remove 全路由视角过滤：employee 建模强制 `owner_id=本人` 且 `is_default=False`；改/删仅 admin 或 owner（403「无权修改/删除该模型配置」）；「设为默认」仅 admin；`/effective` 按视角解析默认行 |
| `src/api/chat.py` | 显式 `model_id` 解析前校验可见性，越权 403「无权使用该模型配置」 |
| `src/api/models.py` | `/models` 按 owner 过滤 |
| `frontend/src/router/index.ts` | `/models` 路由去掉 admin guard（员工可进入） |
| `frontend/src/views/ModelsView.vue` | 归属徽标（公共 / 我的 / 他人）；操作区仅 owner 或 admin 可见；「设为默认」仅 admin；`npm run build` 通过 |

**81.3 回归**

- 旧用例断言变更：`tests/test_api.py::test_crud_admin_gate_and_sanitization` 中 employee POST 由 403 改为 **200 + `owner_id=本人` + `is_default=False`**。
- 新增 `test_ownership_visibility_and_default` 六类场景：视角过滤 / 越权改删 403 / 员工 PATCH 自己 / admin 可设他人私有行默认 / peer chat 403 / `get_default_model_config` 视角直测。
- 全量 pytest：**532 passed / 29 skipped**（改动前 531 passed / 29 skipped，净增 1）。

### 82 员工端快速添加模型（v1.44.0，2026-11-13）

> 定性：只加「对话页弹层入口 + 快速添加弹窗组件 + provider 展示标识与宽松校验」；检索、判定、阈值、题集、索引零改动，不重跑四条基线。

**82.1 背景**

- v1.43.0 已把「建模型」开放给员工（/models 页），但对话页的模型弹层只是只读列表——员工想加模型必须跳出对话去模型管理页，链路断在对话内。
- 交互对齐 Trae 参照：模型弹层底部「添加模型」→ 服务商卡片（预设自动预填）或自定义表单（请求地址 + 模型 ID + 显示名称 + API 密钥 + 连通性测试）→ 保存即选中使用。

**82.2 改动**

| 位置 | 改动 |
|---|---|
| `frontend/src/components/ModelQuickAddDialog.vue`（新增） | 两层单弹窗：① 服务商卡片网格（DeepSeek → `https://api.deepseek.com` + `deepseek-chat`；硅基流动 → `https://api.siliconflow.cn/v1` + `deepseek-ai/DeepSeek-V3`；自定义 → 空表单；预设仅前端预填、均可再编辑，不入库）② 表单 + 「测试连接」（POST `/model-configs/test`，`config_id=null` 临时字段不落库，成功可回填规范化 base_url）+「保存并使用」（POST `/model-configs`，显示名称留空默认取模型 ID；前端预校验拒「?」编码损坏与非 http(s) 地址） |
| `frontend/src/views/ChatView.vue` | 模型弹层底部加「添加模型」按钮；无可用模型时空态整块可点直达快速添加；保存回调先刷新模型列表再自动选中新模型 |
| `frontend/src/views/ModelsView.vue` | 列表行展示 provider 服务商徽标 |
| `src/api/model_configs.py` | 新增 `_clean_provider`（v1.44.0）：strip + 超 32 字符截断 + 空白串/缺省回落 `openai-compatible`；仅 create 端点生效（编辑端点不更新 provider）。宽松策略不做硬拒绝——provider 只作前端展示/分组标识，不入对话链路（LLD §19.7） |
| `tests/test_api.py` | 新增 `test_provider_lenient_sanitization`（TC-068-01~04）：strip / 超长截断 32 / 空白串回落 / 缺省回落，四分支直接断言 POST 响应 `provider` |

**82.3 回归**

- 全量 pytest：**533 passed / 29 skipped**（改动前 532 passed / 29 skipped，净增 1，359.30 s）。
- `npm run build` 通过（✓ built in 11.51s，仅既有 chunk 体积 warning）。
- 四条基线不涉及：本轮未触碰检索 / 判定 / 生成链路。

### 83 会话搜索与续聊（v1.53.1，2026-12-16）

会话列表取 `id`，正文搜索命中取 `session_id`，两处链接均通过地址中的 `thread` 打开原会话。输入框变更、重新提交及返回列表都会使先前请求失效。

命令行 `sessions` 在查询前初始化数据库，默认与离线模式均允许无模型密钥查看本地历史。浏览器回归可在前端构建后设置 `RUN_SESSION_UI=1` 并执行 `pytest tests/test_session_search_ui.py -q`。首次查询覆盖见 `tests/test_cli_sessions.py`。

### 84 Web 交互与窄屏布局（v1.53.2，2026-12-16）

应用壳直接将当前角色的导航传给命令面板。面板使用浏览器原生模态框管理焦点，员工和管理员各自通过可用命令进入页面。图标栏保留通知、命令面板与账号菜单。

问答输入先识别中文选词再处理发送。知识搜索和会话正文搜索显示提交进度与失败，知识搜索可展开长片段，会话页保留标题筛选并增加触屏正文搜索按钮。共享页头、输入区和文档页使用可换行布局，文档切片抽屉适应手机宽度。

前端构建后可用项目虚拟环境设置 `RUN_SESSION_UI=1` 并运行 `pytest tests/test_web_interactions.py tests/test_session_search_ui.py -q`。

### 85 对话、Wiki 与管理用量（v1.54.0，2026-12-17）

- 助手自我介绍与当前目录从路由中直接回答。目录读取已索引的文档清单，使用员工发布权限、本轮选择的库和智能体绑定。
- 继续保留业务检索的评分和可答性判断。失效的选库请求显式报错，已限定范围的低分结果留在该范围内。浏览器按会话隔离流式事件和历史加载，断流后把问题恢复到输入框。
- Wiki 页面继承全部源文档的发布权限。数据目录下的老绝对路径按相对索引键校验。旧页面保留生成方式未知状态，管理员重新生成即可记录生成方式。
- `message_usage` 保存作答模型返回的 Token（模型处理文本的计量单位）及问答耗时。总量、每日、路由均用同一日期范围，辅助模型调用和未上报的用量不进入合计。
- 启用本地浏览器回归的全量 pytest 为 **627 通过、29 跳过**。前端构建和离线命令行已验证，真实在线模型调用需要配置上游密钥。

### 86 外部免费模型（v1.55.0，2026-12-17）

- 默认 `KB_CHAT_PROVIDER=free`。优先使用魔搭 API-Inference 的 `deepseek-ai/DeepSeek-V4.1-Flash`。只提供 OpenRouter 密钥时使用 `openrouter/free`，请求设置零单价上限。
- 免费模式仍使用硅基流动的 `BAAI/bge-m3` 与 `BAAI/bge-reranker-v2-m3`。改写、证据检查和默认生成共用免费对话配置。旧模型记录继续用于显式选择或显式云模式。
- 魔搭用量由账号免费额度决定。配额耗尽后可以切换至 OpenRouter 免费入口。`KB_CHAT_PROVIDER=deepseek` 单独启用官方计费接口。
- 全量回归 630 项通过、29 项跳过。真实硅基流动向量与重排均验证通过。魔搭在线对话等访问令牌配置后实测。

### 87 魔搭推理实测（v1.55.1，2026-12-18）

- 魔搭令牌入口为「账号设置 → 访问令牌」，使用权限仅限 API-Inference 的细粒度令牌。
- 阿里云实测未标日期版本返回 HTTP 400 和无推理提供方。日期后缀 `-1214` 受限流影响，`-1017` 流式问答成功并上报 66 个 Token。默认模型使用 `deepseek-ai/DeepSeek-V4.1-Flash-1017`。
- 阿里云先更新演示站，用公网问答确认作答用量落库，再更新生产站。两个站点沿用已挂载的知识库数据，切换前保留旧镜像、配置与 SQLite 备份。

### 88 Wiki 阅读与 Windows 来源迁移（v1.55.2，2026-12-18）

- 生产库有 3 篇历史就绪文章，均使用旧 Windows 源路径。按完整路径核对，有 2 篇的全部来源已发布，另 1 篇仍有未发布来源。
- 在服务器私有配置中设置 `KB_WIKI_LEGACY_WINDOWS_DATA_DIR` 为迁移前同一语料的数据根。前缀匹配按目录组件执行，保留完整相对路径供发布授权校验。
- 员工空页提供「浏览知识库」「搜索资料」。管理员在 Wiki 中选择已入库文档生成文章，现有页面显示能否被员工阅读。页面正文、来源、关联页与图谱可互相核对。
