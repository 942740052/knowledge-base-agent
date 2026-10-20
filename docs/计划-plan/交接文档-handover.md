# 交接文档（Handover）

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现（毕业设计 A 项目）
> 交接版本：v0.5.0（2026-10-21）
> 仓库：Gitee paper-kite-stone/knowledge-base-agent（master 最新 + backup/vX.Y.Z 快照 + tag 三重保障）
> 用途：任何新会话 / 新协作者接手开发时的**唯一权威入口**，读完即可继续开发

---

## 1. 项目当前状态一览

| 维度 | 状态 |
|---|---|
| 功能进度 | **42 项功能清单已实现 40 项**（16 项高优先级 MVP + Web 前端四页全部完成） |
| 当前版本 | v0.5.0（Streamlit Web 前端四页收口） |
| 测试 | pytest **85/85 全绿**（全离线可跑，无网络无密钥可复现）+ CLI/Web 实跑验证 |
| 检索质量 | 评测 10/10 全 PASS；rerank 分数分隔带宽 0.9986（纯向量口径 72 倍），域外底噪根治 |
| 幻觉治理 | 对比实验 8 题：裸调编造率 25% vs RAG+拒答闸 **0%** |
| 认证权限 | bcrypt 注册登录（种子不可登录）+ RBAC 矩阵 + 文档可见性三通道过滤（FR-027/028/029） |
| 系统管理 | 参数三级优先级（CLI > JSON > 默认值，密钥不可注入）+ `--collection` 多空间隔离 + 日志全链路落文件可追踪（FR-035/036/037） |
| 前端 | **已实现**（FR-030~033：Streamlit 四页，Trae 风格主题，登录注册/问答流式+引用跳转/文档管理/会话列表续聊） |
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

## 3. 已实现功能（40 项，按版本）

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

未实现 2 项：FR-013（追问澄清，可选独立小功能）/ FR-039（评测集管理，已随评测流程使用，仅缺独立管理界面）。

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

1. **论文（等学校模板，用户会提供）**：正文等模板到位后再写；素材已备齐（测试用例说明书 §10 执行记录 + 幻觉实验 §5.3 + 调优留痕 §4.3）。
2. **可选补齐 FR-013 追问与澄清**：LLM 提示词层独立小功能（纯规则模糊判定 + LLM 生成澄清话术，离线模板兜底），非答辩必需。

> a7（v0.4.6）、a8（v0.4.7）、a9（v0.5.0 Web 前端）均已收口完成：CLI 层 + Web 层功能全部落地，pytest 85/85。

## 7. 本轮（v0.5.0）新增/修改文件清单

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

## 9. 相关文档地图

- 设计文档链（docs/设计-design/）：9 份说明书 + 功能清单 xlsx，**LLD 是开发直接依据**
- 计划（docs/计划-plan/）：长期计划 / 毕设周期 / TodoList / Git 工作流规范 / 本文
- 仓库规范：AGENTS.md（项目根，AI 会话必读）
