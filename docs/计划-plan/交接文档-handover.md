# 交接文档（Handover）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计 A 项目）
> 交接版本：v0.4.7（2026-10-21）
> 仓库：Gitee paper-kite-stone/knowledge-base-agent（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 用途：任何新会话 / 新协作者接手开发时的**唯一权威入口**，读完即可继续开发

---

## 1. 项目当前状态一览

| 维度 | 状态 |
|---|---|
| 功能进度 | **42 项功能清单已实现 36 项**（16 项高优先级 MVP 全部完成） |
| 当前版本 | v0.4.7（配置管理 + 知识库空间 + 日志管理收口） |
| 测试 | pytest **76/76 全绿**（全离线可跑，无网络无密钥可复现）+ CLI 实跑验证 |
| 检索质量 | 评测 10/10 全 PASS；rerank 分数分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治 |
| 幻觉治理 | 对比实验 8 题：裸调编造率 25% vs RAG+拒答闸 **0%** |
| 认证权限 | bcrypt 注册登录（种子不可登录）+ RBAC 矩阵 + 文档可见性三通道过滤（FR-027/028/029） |
| 系统管理 | 参数三级优先级（CLI > JSON > 默认值，密钥不可注入）+ `--collection` 多空间隔离 + 日志全链路落文件可追踪（FR-035/036/037） |
| 前端 | **未开发**（FR-030~033，开工前必须先出 UI 方案交用户拍板，见 §6 卡点） |
| 论文 | 素材已备齐，**等学校模板**（用户后续提供后再启动） |

## 2. 技术栈与架构要点

- **链路**：文档加载（md/txt/pdf/docx）→ 递归切分（中文分隔符 + 节标题块头）→ bge-m3 向量化 → Chroma 入库
- **检索**：混合检索（BM25/jieba + 向量双通道 → RRF 融合）→ bge-reranker-v2-m3 Cross-Encoder 重排 → 双口径拒答阈值（rerank 0.50 / cosine 联动）
- **编排**：LangGraph 状态图 `rewrite_node → classify_node → route_decision → {kb / casual / refuse / tools} → audit_node → END`；SqliteSaver 检查点持久化多轮记忆（thread_id 隔离会话）
- **工具**：本地演示工具（时间/天气/花名册，静态数据离线可测）+ MCP stdio 外部工具（mcp_demo_server.py，FastMCP 公告查询）；在线 bind_tools 单轮 ReAct，离线规则选工具降级
- **降级**：8 处故障点全覆盖（见接口设计说明书 §4.2 与 LLD §2.8 降级链路全景表），全部 WARN 留痕不崩溃；两类拒答文案分离：`REFUSAL_MESSAGE`（未收录）vs `UNAVAILABLE_MESSAGE`（暂不可用）
- **认证与权限（v0.4.6）**：bcrypt 哈希（密码单向加密）/ 种子 cli_user 占位哈希不可登录 / `has_permission` 动作矩阵（upload/delete/config 仅 admin）/ `--user` 登录态注入（会话归属 + 检索过滤）
- **文档可见性（v0.4.6）**：`doc_visibility` (source, role) 唯一索引映射 + 检索三通道过滤（向量 filter / BM25 语料预过滤 / rerank 继承）；admin/免登录 → None（不过滤 = 全可见）；employee 空可见 → 检索恒空 → 统一拒答（不泄露未授权文档存在性）
- **持久化**：SQLite（user 用户 / doc_visibility 授权映射 / session 会话登记 / qa_record 审计明细 / LangGraph checkpoints），CLI 免登录归属种子用户 `cli_user`

## 3. 已实现功能（36 项，按版本）

| 版本 | 功能 |
|---|---|
| v0.3.0 | FR-001~005 文档链路 / FR-009~012 问答 / FR-018~020 拒答引用 / FR-022~023 编排记忆 / FR-034 密钥 / FR-038 离线自检 |
| v0.4.0 | FR-016 混合检索 / FR-017 重排 / FR-041 幻觉对比实验 |
| v0.4.3 | FR-006/007/008 增量更新 / 删除 / 列表 |
| v0.4.4 | FR-021 审计落库 / FR-014 会话历史 / FR-015 查询改写 |
| v0.4.5 | FR-024 工具调用 / FR-025 MCP 集成 / FR-026 完整降级链路 |
| v0.4.6 | FR-027 用户认证 / FR-028 角色权限 / FR-029 文档可见性 |
| **v0.4.7** | **FR-035 配置管理 / FR-036 知识库空间 / FR-037 日志管理** |

未实现 6 项：FR-013/030~033/039（040/042 已随评测完成，xlsx 已标）。

## 4. 开发铁律（违反即返工）

1. **文档驱动开发顺序**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**；每轮开发先补 LLD 签名（表格形式），再写代码。
2. **文档-代码联动**：每次优化必须同步更新受影响文档（LLD / 测试用例执行记录 / 功能规格 / README / TodoList / 功能清单 xlsx / 架构或接口说明书），**漏更新曾在 v0.4.0 发生并引发全量审计返工**。
3. **Git 双备份**：每次推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交新版本 → `git tag vX.Y.Z` → 推送三分支（master + backup + tag）。
4. **经验仓库**（`d:\学习\经验仓库\经验仓库\`）：开发中踩的新坑 / 沉淀的模板**必须**写入对应分类目录并手动更新索引-index.md（rebuild 脚本有失效 E 盘路径，勿用）。
5. **术语首现加白话**：文档与回复中术语第一次出现用（）解释。

## 5. 环境与命令速查

- **解释器**：项目 venv `d:\学习\企业知识库Agent-knowledge-base-agent\.venv\Scripts\python.exe`（手敲命令必须用它或先激活，系统 Python 缺依赖）
- **密钥**：项目根 `.env`（DEEPSEEK_API_KEY / SILICONFLOW_API_KEY，不入 Git）；在线启动密钥缺失会被启动前检查拦截并引导 `--offline`（user 模式纯 db 操作，跳过检查）
- **PowerShell 5.1 坑**：不支持 `&&`；中文管道输入需 `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false` + 文件中转；配置文件读取统一 `utf-8-sig`（详见经验仓库 PowerShell5编码坑全集）
- **常用命令**（详见 README §五）：`build --rebuild` / `chat --thread-id x` / `sessions [--thread-id x]` / `eval` / `experiment` / `pytest tests -q`
- **用户与权限（v0.4.6）**：`user --register 用户名 [--role]` / `user --list-users` / `user --grant 来源 --role` / `user --revoke 来源 --role`；登录态注入 `chat/sessions/build --user 用户名`（getpass 输密码）
- **知识库空间（v0.4.7）**：`build/chat/eval --collection 空间名`（默认 kb_collection，多空间完全隔离；显式指定优先于 --config JSON）
- **MCP 演示**：`--config` JSON 传 `{"mcp_command": "python mcp_demo_server.py"}`（路径正斜杠）

## 6. 下一步开发路线（按序执行）

1. **a9（卡点，必须停下）：前端 UI 方案设计**
   - **以设计师身份产出非 AI 风的 UI 方案（多套）交用户拍板，拍板前禁止开发 FR-030~033**
   - FR-030~033：Streamlit 问答界面 / 文档管理界面 / 引用高亮跳转 / 会话列表
   - 后端登录态已就绪（auth.py + build_graph(user)），Web 层只需 st.session_state 绑定 + 页面路由（接口设计说明书 §5.1/§5.2 签名已对齐）
   - 可选补齐：FR-013 追问与澄清（LLM 提示词层，独立小功能）
2. **论文**：等学校模板（用户会提供），素材在测试用例说明书执行记录 + 幻觉实验 + 调优留痕

> a7（v0.4.6：FR-027/028/029）与 a8（v0.4.7：FR-035/036/037）均已收口完成：CLI 层功能全部落地，pytest 76/76。

## 7. 本轮（v0.4.7）新增/修改文件清单

| 文件 | 变更 |
|---|---|
| `src/utils/logger.py` | **修改**：get_logger 语义增强——「控制台首配」与「文件 handler 补挂」分离，补挂按 baseFilename 幂等（修复路由/降级日志只进控制台不落 run.log 的缺口） |
| `src/main.py` | **修改**：_init_logs 名单对齐实际 8 个 logger 名 + 新增 `--collection` CLI 参数（FR-036，显式指定优先于 --config JSON） |
| `src/qa/generator.py` | 生成中断降级 WARN 改走统一 get_logger（原生日志只进控制台） |
| `src/utils/retry.py` | 同上：原生 logging.getLogger 改 get_logger |
| `tests/test_config_space_log.py` | **新增**：10 项测试（TC-032 配置×4 / TC-033 空间隔离×3 / TC-034 日志×3，全离线） |
| 文档联动 8 处 | LLD §1.7（FR-037 口径）/§1.11（FR-035 优先级）/§1.12（--collection + user 模式补全）+ 测试用例 §1.7 TC-032~034 + §9 执行记录 + 功能规格 FR-035/036/037 + README + TodoList + xlsx（36 项已实现）+ 本文 |
| 经验仓库 | logging 模块级初始化不落文件坑（此前已沉淀，本轮 FR-037 修复正是该坑的落地印证，索引已含） |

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

## 9. 相关文档地图

- 设计文档链（docs/设计-design/）：9 份说明书 + 功能清单 xlsx，**LLD 是开发直接依据**
- 计划（docs/计划-plan/）：长期计划 / 毕设周期 / TodoList / Git 工作流规范 / 本文
- 仓库规范：AGENTS.md（项目根，AI 会话必读）
