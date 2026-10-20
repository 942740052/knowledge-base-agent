# 交接文档（Handover）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计 A 项目）
> 交接版本：v0.4.5（2026-10-20）
> 仓库：Gitee paper-kite-stone/knowledge-base-agent（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 用途：任何新会话 / 新协作者接手开发时的**唯一权威入口**，读完即可继续开发

---

## 1. 项目当前状态一览

| 维度 | 状态 |
|---|---|
| 功能进度 | **42 项功能清单已实现 30 项**（16 项高优先级 MVP 全部完成） |
| 当前版本 | v0.4.5（工具调用 + MCP 集成 + 完整降级链路） |
| 测试 | pytest **42/42 全绿**（全离线可跑，无网络无密钥可复现）+ CLI 实跑验证 |
| 检索质量 | 评测 10/10 全 PASS；rerank 分数分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治 |
| 幻觉治理 | 对比实验 8 题：裸调编造率 25% vs RAG+拒答闸 **0%** |
| 前端 | **未开发**（FR-030~033，开工前必须先出 UI 方案交用户拍板，见 §6 卡点） |
| 论文 | 素材已备齐，**等学校模板**（用户后续提供后再启动） |

## 2. 技术栈与架构要点

- **链路**：文档加载（md/txt/pdf/docx）→ 递归切分（中文分隔符 + 节标题块头）→ bge-m3 向量化 → Chroma 入库
- **检索**：混合检索（BM25/jieba + 向量双通道 → RRF 融合）→ bge-reranker-v2-m3 Cross-Encoder 重排 → 双口径拒答阈值（rerank 0.50 / cosine 联动）
- **编排**：LangGraph 状态图 `rewrite_node → classify_node → route_decision → {kb / casual / refuse / tools} → audit_node → END`；SqliteSaver 检查点持久化多轮记忆（thread_id 隔离会话）
- **工具**：本地演示工具（时间/天气/花名册，静态数据离线可测）+ MCP stdio 外部工具（mcp_demo_server.py，FastMCP 公告查询）；在线 bind_tools 单轮 ReAct，离线规则选工具降级
- **降级**：8 处故障点全覆盖（见接口设计说明书 §4.2 与 LLD §2.8 降级链路全景表），全部 WARN 留痕不崩溃；两类拒答文案分离：`REFUSAL_MESSAGE`（未收录）vs `UNAVAILABLE_MESSAGE`（暂不可用）
- **持久化**：SQLite（session 会话登记 / qa_record 审计明细 / LangGraph checkpoints），CLI 无登录态归属种子用户 `cli_user`

## 3. 已实现功能（30 项，按版本）

| 版本 | 功能 |
|---|---|
| v0.3.0 | FR-001~005 文档链路 / FR-009~012 问答 / FR-018~020 拒答引用 / FR-022~023 编排记忆 / FR-034 密钥 / FR-038 离线自检 |
| v0.4.0 | FR-016 混合检索 / FR-017 重排 / FR-041 幻觉对比实验 |
| v0.4.3 | FR-006/007/008 增量更新 / 删除 / 列表 |
| v0.4.4 | FR-021 审计落库 / FR-014 会话历史 / FR-015 查询改写 |
| **v0.4.5** | **FR-024 工具调用 / FR-025 MCP 集成 / FR-026 完整降级链路** |

未实现 12 项：FR-013/027/028/029/030~033/035/036/037/039（040/042 已随评测完成，xlsx 已标）。

## 4. 开发铁律（违反即返工）

1. **文档驱动开发顺序**：功能清单 → 需求规格 → 功能规格 → 架构 → 概要 → 详细（LLD）→ 数据库/接口 → 测试计划/用例 → 代码实现，**禁止跳步**；每轮开发先补 LLD 签名（表格形式），再写代码。
2. **文档-代码联动**：每次优化必须同步更新受影响文档（LLD / 测试用例执行记录 / 功能规格 / README / TodoList / 功能清单 xlsx / 架构或接口说明书），**漏更新曾在 v0.4.0 发生并引发全量审计返工**。
3. **Git 双备份**：每次推送前 `git branch backup/vX.Y.(Z-1)` 快照上一版本 → master 提交新版本 → `git tag vX.Y.Z` → 推送三分支（master + backup + tag）。
4. **经验仓库**（`d:\学习\经验仓库\经验仓库\`）：开发中踩的新坑 / 沉淀的模板**必须**写入对应分类目录并手动更新索引-index.md（rebuild 脚本有失效 E 盘路径，勿用）。
5. **术语首现加白话**：文档与回复中术语第一次出现用（）解释。

## 5. 环境与命令速查

- **解释器**：项目 venv `d:\学习\企业知识库Agent-knowledge-base-agent\.venv\Scripts\python.exe`（手敲命令必须用它或先激活，系统 Python 缺依赖）
- **密钥**：项目根 `.env`（DEEPSEEK_API_KEY / SILICONFLOW_API_KEY，不入 Git）；在线启动密钥缺失会被启动前检查拦截并引导 `--offline`
- **PowerShell 5.1 坑**：不支持 `&&`；中文管道输入需 `$env:PYTHONIOENCODING='utf-8'` + `$OutputEncoding = New-Object System.Text.UTF8Encoding $false` + 文件中转；配置文件读取统一 `utf-8-sig`（详见经验仓库 PowerShell5编码坑全集）
- **常用命令**（详见 README §五）：`build --rebuild` / `chat --thread-id x` / `sessions [--thread-id x]` / `eval` / `experiment` / `pytest tests -q`
- **MCP 演示**：`--config` JSON 传 `{"mcp_command": "python mcp_demo_server.py"}`（路径正斜杠）

## 6. 下一步开发路线（按序执行）

1. **a7（v0.4.6）：FR-027 用户认证 / FR-028 RBAC / FR-029 文档可见性**
   - 设计已在 LLD §1.9 auth 模块（register/login/visible_sources/has_permission）与接口设计说明书 §5；session 方案（st.session_state + Cookie），JWT 不引入；数据库说明书有 user/doc_visibility 表
   - 注意：CLI 模式与前端登录态的兼容（cli_user 种子用户已预留）
2. **a8（v0.4.7）：FR-035 配置管理 / FR-036 知识库空间 / FR-037 日志管理**
   - FR-035 config 已是数据类（基本达成，需收口验收）；FR-036 多 collection 隔离；FR-037 logger 已有，需查可追踪验收
3. **a9（卡点，必须停下）：前端 UI 方案设计**
   - **以设计师身份产出非 AI 风的 UI 方案（多套）交用户拍板，拍板前禁止开发 FR-030~033**
   - FR-030~033：Streamlit 问答界面 / 文档管理界面 / 引用高亮跳转 / 会话列表
4. **论文**：等学校模板（用户会提供），素材在测试用例说明书执行记录 + 幻觉实验 + 调优留痕

## 7. 本轮（v0.4.5）新增/修改文件清单

| 文件 | 变更 |
|---|---|
| `src/agent/tools.py` | **重写**：本地三工具 + is_tool_intent + select_tool_by_rule + bind_tools + run_tool_calls + invoke_tool + load_mcp_tools |
| `src/agent/graph.py` | tools_node 新分支（四路由）、classify 工具优先、degraded 标记、双拒答文案、kb 空兜底 |
| `src/qa/generator.py` | stream_answer_safe + INTERRUPTED_SUFFIX（生成中断降级） |
| `src/guard/refuse.py` | UNAVAILABLE_MESSAGE 常量 |
| `src/config.py` | tools_enabled / mcp_command 参数 + utf-8-sig 配置读取 |
| `src/main.py` | 启动前密钥检查 |
| `mcp_demo_server.py` | **新增**：FastMCP stdio 演示 Server（get_notice 公告查询） |
| `tests/test_agent_tools.py` | **新增**：20 项测试（工具/降级/MCP 全离线） |
| 文档联动 8 处 | LLD §1.5/§2.8/§4 + 接口 §3/§4.2 + 测试用例 TC-026~028 + §7 执行记录 + 功能规格 FR-024/025/026 + README + TodoList + xlsx（30 项已实现） |
| 经验仓库 +2 | MCP工具调用三坑 / PowerShell5编码坑全集（索引已更新） |

## 8. 关键坑位速查（全部已沉淀经验仓库）

| 坑 | 一句话解法 |
|---|---|
| LangGraph 节点 config 不注入 | 第二参数必须字面命名 `config` + 注解 `RunnableConfig`；闭包遮蔽用预取变量 |
| MCP 工具 async-only | invoke 判别 coroutine → `asyncio.run(ainvoke)` + content blocks 提取 text；0.3.2 无 async with |
| PS5.1 配置文件 BOM | 读配置统一 `utf-8-sig`；Set-Content -Encoding UTF8 必带 BOM |
| OpenAI 兼容接口取值 | 响应结构固定「答案块+计费块+元数据块」，键名必须逐字一致，打印原始 JSON 最可靠 |
| 域外底噪致拒答失效 | 节标题块头 + 混合检索 + Cross-Encoder 重排（已根治） |

## 9. 相关文档地图

- 设计文档链（docs/设计-design/）：9 份说明书 + 功能清单 xlsx，**LLD 是开发直接依据**
- 计划（docs/计划-plan/）：长期计划 / 毕设周期 / TodoList / Git 工作流规范 / 本文
- 仓库规范：AGENTS.md（项目根，AI 会话必读）
