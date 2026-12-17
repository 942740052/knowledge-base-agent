# 数据库设计说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.4（对齐项目 v1.52.0：26 表口径；v1.29–v1.40 未逐项核对。历史差异见 CHANGELOG.md 与 TodoList 版本记录）
> 状态：撰写中（待评审）
> 前置：详细设计说明书-lld.md

---

## 1 向量库设计（Chroma）

| 项 | 设计 |
|---|---|
| collection 名称 | `kb_collection`（可按知识库空间拆分，FR-036） |
| 向量维度 | 1024（bge-m3） |
| 距离度量 | cosine（余弦相似度） |
| 索引结构 | HNSW（分层小世界图，近邻检索加速） |
| 持久化目录 | `chroma_db/`（本地持久化，幂等保护） |

### 数据存储形态

```
chroma_db/
├── chroma.sqlite3      # 原文块 + metadata + collection 信息
└── <uuid>/             # 向量数据 + HNSW 索引
    ├── data_level0.bin # 向量
    ├── header.bin      # 索引头
    └── length.bin      # 索引长度
```

## 2 元数据设计（metadata）

每条向量记录携带的元数据字段：

| 字段 | 说明 | 用途 |
|---|---|---|
| `source` | 来源文件路径 | 出处展示（FR-020）、文档删除（FR-007） |
| `section` | 节标题 | 出处定位、评测标注 |
| `chunk_index` | 块序号 | 引用编号映射 |

### 引用编号映射（FR-019）

检索返回的片段按顺序编号 [1][2][3]，编号 → metadata（source + section）构成映射，供出处展示与溯源审计使用。

---

## 3 关系型存储设计（SQLite）

> 承载功能清单中向量库无法覆盖的持久化需求：会话历史（FR-014）、溯源审计（FR-021）、用户认证（FR-027）、角色权限（FR-028）、文档可见性控制（FR-029）。技术选型 SQLite（嵌入式、零运维，与项目体量匹配），库文件 `app.db`。

### 3.1 表清单

| 表 | 用途 | 关联功能 |
|---|---|---|
| `user` | 用户与角色 | FR-027 / FR-028 |
| `doc_visibility` | 文档-角色可见性映射 | FR-029 |
| `session` | 会话历史 | FR-014 / FR-023 |
| `qa_record` | 问答与引用审计记录 | FR-021 |
| `checkpoints` | LangGraph 会话检查点（由 langgraph-checkpoint-sqlite 自动建表管理，此处仅声明归属） | FR-023 |
| `folder` | 知识库文件夹树（v1.7） | FR-031 |
| `doc_meta` | 文档元数据（状态/切片数/所属文件夹，v1.7） | FR-031 |
| `chunk` | 切片真身（SQLite 双写，与 Chroma 同 chroma_id，v1.7） | FR-031 |
| `ingest_task` | 入库任务中心（阶段时间线，v1.7） | FR-031 |
| `memory` | 用户长期记忆（pending→confirmed，v1.7） | FR-023 |
| `wiki_page` / `wiki_edge` | Wiki 页面与关联边（知识图谱，v1.7） | FR-031 |
| `model_config` | 第三方 OpenAI 兼容模型配置（v1.8 StageA） | FR-034 |
| `agent` | 自定义智能体（v1.8.3 扩至 19 个扩展列 / 20 项配置） | FR-030 |
| `message_usage` | 每轮问答用量（route/模型/token/耗时，v1.10.0） | v1.10 复刻 WeKnora 三期 |
| `eval_set` | 评测集（条目整体存 `items_json`，名称唯一，v1.22.0） | FR-039 |

### 3.2 表结构

#### user（用户）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | INTEGER | PK AUTOINCREMENT | 用户 ID |
| `username` | TEXT | UNIQUE NOT NULL | 用户名 |
| `password_hash` | TEXT | NOT NULL | bcrypt 哈希，**不存明文** |
| `role` | TEXT | NOT NULL CHECK(role IN ('admin','employee')) | 角色（FR-028） |
| `created_at` | TEXT | NOT NULL | 创建时间（ISO 8601） |

#### doc_visibility（文档可见性）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | INTEGER | PK AUTOINCREMENT | — |
| `source` | TEXT | NOT NULL | 文档路径（与 Chroma metadata.source 对齐） |
| `role` | TEXT | NOT NULL CHECK(role IN ('admin','employee')) | 可见角色（FR-029） |

> 检索入口按当前用户角色过滤 source 集合（`WHERE source IN (可见集合)` 或 Chroma where 条件），管理员默认全可见。
>
> **v1.41.0 语义补充（对齐实际表结构）**：本表**无 `published` 列**（实际列仅 `id` / `source` / `role`），**发布态 = 存在 `role='employee'` 行**——写入 employee 行即发布，删除即撤回（回到草稿区）。**发布态**写入统一经 `src/document/visibility.py`（`publish_on_ingest` / `apply_visibility`），API 层不直接写本表；角色授权 CLI（`user --grant/--revoke`）仍走 `db.set_visibility` / `db.remove_visibility`，属授权矩阵路径，与发布语义共用同一张表。**策略清单不入库**，存于文件 `data/visibility-policy.json` 的 `unpublished` 列表（`POLICY_FILENAME = "visibility-policy.json"`），入库时据此判断是否自动发布。

#### session（会话）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | TEXT | PK | 会话 ID，即 LangGraph `thread_id`（UUID） |
| `user_id` | INTEGER | FK → user.id | 归属用户 |
| `title` | TEXT | — | 会话标题（取首轮问题前 N 字） |
| `created_at` | TEXT | NOT NULL | 创建时间 |
| `updated_at` | TEXT | NOT NULL | 最近活跃时间 |

#### qa_record（问答审计）

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | INTEGER | PK AUTOINCREMENT | — |
| `session_id` | TEXT | FK → session.id | 所属会话 |
| `question` | TEXT | NOT NULL | 用户问题 |
| `answer` | TEXT | — | 回答全文（拒答时为拒答提示） |
| `refused` | INTEGER | NOT NULL DEFAULT 0 | 是否拒答（0/1） |
| `citations` | TEXT | — | 引用明细 JSON：`[{"no":1,"source":"...","section":"..."}]`（FR-021 溯源审计） |
| `feedback` | INTEGER | 可空 | 回答反馈：`1` 有用 / `-1` 无效 / `NULL` 未评（v1.18.1） |
| `route` | TEXT | 可空，无默认值 | 本轮最终路由（v1.38.0）：`kb` / `web` / `fallback` / `direct` / `tools` / `casual` / `clarify` / `refuse`。由 `audit_node` 在落库时写入**已算好的** `state["route"]`，不参与判定；旧记录迁移后为 `NULL`（历史记录无法反推，前端按引用反推回退） |
| `created_at` | TEXT | NOT NULL | 回答时间 |

> **`route` 写入时机（v1.38.0）**：图执行到 `audit_node`（回答生成/拒答之后、落库唯一出口）时，
> 把当轮已定稿的 `state["route"]` 一并写入；`save_qa_record(..., route=None)` 缺省不写，
> 供 CLI/旧调用方兼容。迁移走 `init_db` 的 `_ensure_columns`（`ALTER TABLE ... ADD COLUMN`，幂等），
> 不新增索引、不改既有列。

> **种子用户（v0.4.4）**：`init_db` 幂等建表后，若 `user` 表为空则插入种子用户
> `cli_user`（id=1，占位密码哈希 `"(seed)"`，角色 admin）。CLI 模式无登录态，
> `session.user_id` 统一归属该用户；FR-027 认证实现后，注册用户 ID 自 2 起递增，
> 届时会话按登录用户归属。种子仅首建时插入，重复 `init_db` 不会堆积。

### 3.3 与 LangGraph checkpointer 的关系（设计决策）

多轮记忆（FR-023）原方案 `MemorySaver` 为**内存态，进程退出即丢失**，与 FR-014「保存并展示历史会话」矛盾。本设计统一改为 **`SqliteSaver`（langgraph-checkpoint-sqlite）**：

- 检查点写入 `app.db` 的 `checkpoints` 表，与会话/审计同库，备份一份 `app.db` 即全量备份；
- `session.id` 与 LangGraph `thread_id` 使用同一值，会话历史（session 表）与多轮记忆（checkpoints 表）天然关联；
- CLI 模式与 Web 模式共享同一持久化，行为一致。

### 3.4 v1.7 / v1.8 增量表（后补，DDL 权威以 `src/db.py` 为准）

v1.7 起新增的表全部采用 `CREATE TABLE IF NOT EXISTS` 幂等建表，并在 `init_db` 内执行，老库升级无需手工迁移。字段要点：

| 表 | 关键字段 | 说明 |
|---|---|---|
| `folder` | `id, name, parent_id, created_at` | 自引用树；DELETE 时子文件夹 parent_id 上提、文档 folder_id 归 NULL |
| `doc_meta` | `source(PK), folder_id, status, error, chunk_count, created_at, indexed_at` | `status ∈ pending/indexing/indexed/failed`；source 为绝对路径（与 Chroma metadata.source 对齐） |
| `chunk` | `id, doc_source, chunk_index, content, section, content_hash, chroma_id, updated_at`，`UNIQUE(doc_source, chunk_index)` | 切片抽屉数据源；编辑走 SQLite 更新 + Chroma 同 chroma_id 覆盖 |
| `ingest_task` | `id, source, action, status, stages(JSON), error, created_at, finished_at` | action ∈ upload/reindex/delete；stages 为阶段时间线数组 |
| `memory` | `id, user_id, content, source_session_id, status, created_at` | status ∈ pending/confirmed/rejected；仅本人可见可改 |
| `wiki_page` | `id, title, slug(UNIQUE), content_md, status, sources, error, created_at` | status ∈ generating/ready/failed；`sources` 存来源文档 JSON |
| `wiki_edge` | `id, src_page_id, dst_page_id, label`，`UNIQUE(src,dst)` | 图谱边；生成前注入既有标题列表避免悬空引用（v1.7.1） |
| `model_config` | `id, name, provider, base_url, api_key, model_name, temperature, is_default, creator_id, created_at` | **api_key 只在服务端使用，列表接口永不回显**；is_default 唯一默认行 |
| `agent` | `id, name, description, icon, prompt, bindings, is_builtin, creator_id, created_at` + 19 个扩展列 | 扩展列见下表；`is_builtin=1` 内置种子禁删可改 |
| `message_usage` | `id, session_id, user_id, route, model_name, prompt_tokens, completion_tokens, total_tokens, duration_ms, created_at`（v1.10.0；v1.19.5 修复写入口径） | 每轮问答一条；**写入前同义键名归一**：`prompt_tokens←input_tokens`、`completion_tokens←output_tokens`、`total_tokens←total`（total 缺失且细分齐全时按和补齐）；上游未上报存 NULL（不伪造 0，聚合 `with_tokens` 区分）；历史 NULL 记录不回溯；索引 `(session_id)` / `(created_at)` |
| `chunk.questions`（列，v1.11.0） | TEXT，该切片生成的「可能的问题」JSON 数组 | 问题增强召回：与原文联合向量化（存储 content 保持原文）；切片编辑置 NULL（内容已变旧问题失效）；幂等 ALTER（`_ensure_columns`） |
| `doc_meta.summary` / `doc_meta.tags`（列，v1.11.0） | TEXT / TEXT(JSON 数组) | 文档摘要（≤120 字）与 3–5 个标签，入库后台 LLM 生成（`document/enrich.py`）；未生成为 NULL |
| `automation`（v1.12.0） | `id, name, agent_id→agent(id), question, schedule_type ∈ daily/interval, daily_time, interval_minutes(>=5), enabled, last_run_at, last_status, creator_id→user(id), created_at` | 自动化任务（对齐 WeKnora automations）；调度数学在 `automation/scheduler.py` |
| `automation_run`（v1.12.0） | `id, automation_id, status ∈ running/done/failed, session_id(产出会话), route, answer_preview(前120字), error, duration_ms, started_at, finished_at` | 运行历史；产物即普通会话（thread_id=`auto-{id}-{ts}`），不另造结果存储 |
| `notification`（v1.12.0） | `id, user_id→user(id), type(automation/task), title, body, read(默认0), created_at` | 站内通知（逐用户落行）；生产方：自动化执行 + 入库任务收口 |
| `favorite`（v1.12.0） | `id, user_id, target_type ∈ session, target_id, created_at, UNIQUE(user_id,target_type,target_id)` | 会话收藏（幂等）；孤儿行在 list 时自动清理 |
| `mcp_service`（v1.13.0） | `id, name(UNIQUE), description, transport ∈ stdio/sse/streamable_http/http, command, args(JSON), url, env_vars(JSON), enabled, last_status, last_error, tool_names(JSON), checked_at, creator_id, created_at` | MCP 服务全局注册表（对齐 WeKnora mcp-services）；智能体经 service_id 引用，运行时 `expand_mcp_services` 展开；连接测试落工具清单 |
| `search_provider`（v1.13.0） | `id, name, provider ∈ tavily/serpapi/bing, api_key, base_url, enabled, is_default(全局唯一), last_status, last_error, checked_at, creator_id, created_at` | 联网搜索提供商（对齐 WeKnora web-search-providers）；web_search 工具优先级链第一环；api_key 永不回显 |

`agent` 表 v1.8.2/v1.8.3 扩展列（`_AGENT_EXTRA_COLUMNS`，`init_db` 内 `_migrate_agent` 按 `PRAGMA table_info` 幂等 `ALTER ADD COLUMN` 补齐老库）：

| 列 | 类型/默认 | 含义 |
|---|---|---|
| `mode` | TEXT DEFAULT 'fast' | 运行模式 fast（单轮） / reasoning（改写 + 推理） |
| `agent_type` | TEXT DEFAULT 'rag' | rag 知识库 / web 全网 / hybrid 先库后网 |
| `model_config_id` | INTEGER | 专属模型配置（NULL 跟随全局默认） |
| `temperature` / `top_p` | REAL | 采样参数覆盖（NULL 用模型/全局值） |
| `max_tokens` | INTEGER | 生成上限 |
| `history_rounds` | INTEGER DEFAULT 6 | 多轮对话历史上限 |
| `welcome_message` | TEXT DEFAULT '' | 欢迎语（问答页空态展示） |
| `recommended_questions` | TEXT DEFAULT '[]' | 推荐问题 JSON 数组（空态展示） |
| `kb_enabled` | INTEGER DEFAULT 1 | 知识库检索开关（0 纯对话） |
| `strict_kb` | INTEGER NOT NULL DEFAULT 0 | 严格库模式（v1.8.3）：未达重排阈值直接拒答并说明设计边界，不做通用知识兜底、也不转全网搜索 |
| `web_search` | INTEGER DEFAULT 0 | 网络搜索工具装载 |
| `attachment_enabled` | INTEGER DEFAULT 1 | 对话附件开关（0 时上传/引用 400） |
| `tools` | TEXT DEFAULT '[]' | 工具 id JSON 数组（按 `TOOL_CATALOG` 过滤） |
| `mcp_servers` | TEXT DEFAULT '[]' | MCP 服务 JSON 数组（stdio/sse/streamable_http） |
| `skills` | TEXT DEFAULT '[]' | 技能 id JSON 数组（`build_skill_prompt` 合并进 system） |
| `long_term_memory` | INTEGER DEFAULT 1 | 长期记忆注入开关 |
| `enabled` | INTEGER DEFAULT 1 | 停用后对话 400 |
| `sort_order` | INTEGER DEFAULT 0 | 列表排序 |
| `seed_version` | INTEGER DEFAULT 0 | 内置种子版本（升级补齐新默认配置用） |

### 3.5 v1.14–v1.19.4 增量表与列（追溯补齐，2026-11-03）

> 事实来源：`src/db.py` 建表/迁移语句与 `tests/test_weknora_v117.py` / `v118b.py`。v1.14.0–v1.16.0 无库表变更（纯前端/检索接口）；v1.18.2/v1.18.4/v1.19.0–v1.19.3 无库表变更。

| 表/列 | 版本 | 关键字段 | 说明 |
|---|---|---|---|
| `knowledge_base` | v1.17.0 | `id, name, description, kb_type ∈ document/faq, collection_name(UNIQUE), chunk_size(600), chunk_overlap(100), enabled(1), creator_id→user(id), created_at` | 多知识库注册表；每库独立 Chroma collection；默认库种子 id=1；`collection_name` 建后不可改（向量库路径绑定） |
| `doc_meta.kb_id` | v1.17.0 | INTEGER DEFAULT 1 | 文档归属知识库；存量数据零迁移（默认落 id=1）；幂等 `ALTER ADD COLUMN` |
| `qa_record.feedback` | v1.18.1 | INTEGER，`1` 有用 / `-1` 无效 / `NULL` 未评 | 回答反馈；`0` 表示取消，落库时归 NULL；按（`session_id`, `question`）定位 |
| `skill` | v1.19.4 | `id, skill_id(UNIQUE), name, desc, prompt, created_at` | 自定义技能注册表；`skill_id` 2–32 位小写字母/数字/下划线；与内置 `SKILLS` 合并成技能目录，内置不可删改 |

**无新列的版本**：v1.18.3 会话改名/置顶/删除复用 `session` 表——置顶仍写 `title` 的 `📌` 前缀（`PIN_PREFIX`，v0.6.0 口径），删除同时清理该会话 `qa_record`；v1.19.5 的 `message_usage` 口径修复已并入 §3.4 该行，不新增列。

**索引与幂等**：新表均 `CREATE TABLE IF NOT EXISTS`，`init_db` 内执行；`knowledge_base` 依赖 `collection_name UNIQUE`，`skill` 依赖 `skill_id UNIQUE`。旧库升级无需手工迁移，仅 v1.17.0 的 `doc_meta.kb_id` 通过 `_ensure_columns` 补列。

**待确认**：v1.19.0–v1.19.4 合并提交、无独立迁移记录；上表版本号以代码注释为准。

### 3.6 v1.38.0 增量列（qa_record.route）

> 事实来源：`src/db.py`（`_DDL` / `_ENRICH_COLUMNS` / `save_qa_record` / `get_history`）+ `src/agent/graph.py`（`audit_node`）。

| 表/列 | 版本 | 类型与约束 | 写入时机 | 说明 |
|---|---|---|---|---|
| `qa_record.route` | v1.38.0 | `TEXT`，**可空**，无默认值，不建索引 | `audit_node` 落库时（每轮问答唯一写入口） | 本轮最终路由，取值 `kb/web/fallback/direct/tools/casual/clarify/refuse`；只写已算好的 `state["route"]`，不参与任何判定 |

- **迁移方式**：`init_db` 内 `_ensure_columns` 幂等补列（`ALTER TABLE qa_record ADD COLUMN route TEXT`），
  老库启动即自动升级；重复启动不重复加列。
- **旧记录**：迁移后既有行该列为 `NULL`。历史记录没有路由快照，**无法反推**旧 `fallback`（有答案零引用）
  与旧 `refuse`（拒答）的差别，前端对 `NULL` 走「引用反推」回退（有 web 引用→联网检索 / 有引用→知识库依据 /
  refused→未作答），新记录一律按 `route` 精确着色。
- **实测（既有 `app.db`，2026-11-09）**：迁移前 8 列（`id,session_id,question,answer,refused,citations,created_at,feedback`），
  迁移后 9 列（尾部追加 `route`）；666 条既有记录 `route` 全为 `NULL`；迁移仅补列，不改数据。
  迁移过程中同时发现该库 `idx_qa_session` 等索引条目损坏（历史强杀进程遗留），
  经 `PRAGMA integrity_check` 确认为索引问题、非本次迁移引起，`REINDEX` 后 `integrity_check = ok`。

---

## 4 DDL 参考（建表语句）

```sql
CREATE TABLE IF NOT EXISTS user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK(role IN ('admin','employee')),
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS doc_visibility (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    role   TEXT NOT NULL CHECK(role IN ('admin','employee'))
);

CREATE TABLE IF NOT EXISTS session (
    id         TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES user(id),
    title      TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS qa_record (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT    NOT NULL REFERENCES session(id),
    question   TEXT    NOT NULL,
    answer     TEXT,
    refused    INTEGER NOT NULL DEFAULT 0,
    citations  TEXT,   -- JSON 数组
    -- feedback INTEGER：v1.18.1 由 _ensure_columns 补列，可空
    -- route    TEXT   ：v1.38.0 由 _ensure_columns 补列，可空（旧记录 NULL）
    created_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qa_session ON qa_record(session_id);
-- v1.10.0：message_usage 表 DDL 见 src/db.py _DDL（对齐 WeKnora message_usage）
CREATE INDEX IF NOT EXISTS idx_vis_source ON doc_visibility(source);
-- (source, role) 唯一索引（v0.4.6）：授权幂等依赖唯一约束（INSERT OR IGNORE）
CREATE UNIQUE INDEX IF NOT EXISTS idx_vis_source_role ON doc_visibility(source, role);

-- v1.22.0 评测集管理（FR-039）：条目整体 JSON 存取，name 全局唯一
CREATE TABLE IF NOT EXISTS eval_set (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE,
    description TEXT    NOT NULL DEFAULT '',
    items_json  TEXT    NOT NULL DEFAULT '[]',
    created_at  TEXT    NOT NULL,
    updated_at  TEXT    NOT NULL
);
```

> `checkpoints` 相关表由 SqliteSaver 首次运行时自动创建，不手写 DDL。


## 5 v1.20–v1.28 存储说明（2026-11-06 核对）

v1.20.0 之后至 v1.28.1 **无新增数据库表或列**——该阶段的可答性判定、查询改写、分段计时（FR-049/053）均为内存态/日志态观测，评测异步任务（FR-051）为进程内存储。现状核对（`app.db` 实际表清单，v1.42.0 复核 `sqlite_master`）：**共 28 个 table 条目 = 业务表 23 张 + 框架表 3 张（即「26 张含框架表」）+ SQLite 内部表 2 张**（`sqlite_sequence` / `sqlite_stat1`，由 AUTOINCREMENT 与 `PRAGMA optimize` 自动产生，不计入业务表数）。

- **业务表**：`user` / `doc_visibility` / `session` / `qa_record` / `folder` / `doc_meta` / `chunk` / `ingest_task` / `memory` / `wiki_page` / `wiki_edge` / `model_config` / `agent` / `message_usage` / `eval_set` / `knowledge_base` / `skill` / `automation` / `automation_run` / `notification` / `favorite` / `mcp_service` / `search_provider`（与 §3.1 清单一致）
- **框架表**：`checkpoints` / `writes`（LangGraph SqliteSaver 自动管理；**实际表名是 `writes`，不是 `checkpoint_writes`**）、`employee`（第三方依赖残留表，非业务表）
- **观测数据不进库**：分段计时写 `logs/timing.jsonl`（一行一请求，含七段耗时、marks 关键时刻、phases 流尾阶段）；运行日志写 `logs/run.log`。二者均不落 SQLite，重启后日志保留、聚合由查询接口实时计算
- **评测任务为进程内存储**（FR-051 已知边界）：`eval_task_max_workers=2` 线程池、TTL 24h 惰性清理、重启即丢失；评测集本体（`eval_set` 表）持久化不受影响

> DDL 权威仍以 `src/db.py` 为准；本文档 §3/§4 的表结构与建表语句覆盖全部业务表。

---

## 6 语料口径与索引重建（v1.31.1 书面定稿）

> 本节把默认知识库 `kb_collection` 的**语料范围**从「按文件数推断」改为**书面定义**：哪些文件入库、哪些不入库、依据是什么，并给出可复核的路径级排除清单与可复制的重建步骤。口径结论：**124 个来源 / 2532 个分块**，不为凑「133 篇」而加入任何不该入库的文件。

> **口径说明（勿改）**：本节 124 篇 / 2,532 块是 **`kb_collection` 主库单库**口径；三库合计为 **127 篇 / 2,540 块**（`kb_FAQ_hezk` 2 块 + `kb_clarify_demo` 6 块）。两套数字分别对应「主库语料范围」与「全量索引」，**不要互相替换**——把本节改成 127 / 2,540 会与 `kb_collection` 实际条数不符。

### 6.1 语料范围定义

**纳入范围**：`data/` 目录下**递归**扫描，且满足以下全部条件——

1. 文件后缀属于 loader 支持的文档类型：`.md` / `.txt` / `.pdf` / `.docx`（当前语料实际出现 `.md` / `.txt` / `.docx`）；
2. 未被 `data/.kbignore` 的 glob 规则命中（见 6.2）；
3. 不属于独立知识库的专用源（`faq.md` 归 `kb_FAQ_hezk`）。

**排除范围**：

1. 非文档后缀（`.json` / `.db` / `.kbignore` / `.gitkeep`）——loader 本就不解析；
2. 测试夹具 `_test_seed_*.md`——仅用于离线 / 单测，不是业务语料；
3. FAQ 专用源 `faq.md`——由独立知识库 `kb_FAQ_hezk` 管理，避免默认库重复收录；
4. 与已收录文件 **SHA256 完全相同**的重复文件——同内容双份会造成重复召回与融合计票偏差。

**元数据口径**：`source` 统一为相对 `data/` 根目录的 posix 路径（如 `经验仓库/01-文档-docs/...md`），容器内 `/app/data` 与宿主机 `data/` 解析同一逻辑路径；FAQ 库相对 `data/` 根，演示库相对项目根（夹具不在 `data/` 下）。

### 6.2 排除清单（路径级，可复核）

统计基准：`data/` 当前共 138 个文件 = 129 个文档后缀文件 + 9 个非文档后缀文件；文档后缀文件再排除 5 个（2 测试种子 + 1 FAQ + 2 重复）= **124 个来源**。

**A. 非文档后缀（9 个，loader 不解析）**

| 文件路径 | 后缀 | 说明 |
|---|---|---|
| `data/.gitkeep` | —（无后缀） | 目录占位 |
| `data/.kbignore` | `.kbignore` | 收录排除规则本身 |
| `data/app_offline.db` | `.db` | 离线自检 SQLite |
| `data/cn_geo.json` | `.json` | 地图 / 地区静态数据 |
| `data/eval_dataset.json` | `.json` | 评测集 |
| `data/eval_dataset_v2.json` | `.json` | 评测集（89 题口径） |
| `data/eval_dataset_h_v1.json` | `.json` | H1–H10 近域集 |
| `data/eval_dataset_l_v1.json` | `.json` | L1–L15 留出集 |
| `data/hallucination_dataset.json` | `.json` | 幻觉治理实验集 |

**B. 测试种子（2 个，`data/.kbignore` 第 3 行 `_test_seed_*.md`）**

| 文件路径 | 依据 |
|---|---|
| `data/_test_seed_0.md` | 单测 / 离线夹具，不属业务语料 |
| `data/_test_seed_1.md` | 同上 |

**C. FAQ 单独立集（1 个，`data/.kbignore` 第 5 行 `faq.md`）**

| 文件路径 | 依据 |
|---|---|
| `data/faq.md` | 由独立 collection `kb_FAQ_hezk` 收录（2 块），默认库重复收录会破坏 FAQ 直答的分数口径 |

**D. 重复文件（2 个，SHA256 实测相同，只保留一份）**

| 被排除文件 | 保留文件 | SHA256（两者一致） |
|---|---|---|
| `data/经验仓库/01-文档-docs/求职-job-hunting/简历写作规范-resume-writing-standard.md` | `data/简历写作规范-resume-writing-standard.md` | `1AAA7347A8430A84CAE837B67BD939B9F6A2EC3C886B549CE0BC8F7575F65B7B` |
| `data/经验仓库/开发提示词经验总结文档.txt` | `data/经验仓库/开发提示词经验总结文档.md` | `F8304EA3E6A3A58945B5FEA4FF10B675CE15BC45A03F7F029E9434088A0638C7` |

> 反例（**未排除**）：`data/产品发布说明.txt` 与 `data/产品发布说明.docx` 内容相近但 SHA256 不同（`F3C4CA56…` vs `21074B96…`），属两种格式的真实交付件，**两份都入库**。

### 6.3 口径结论：不凑 133

- **写实口径**：`kb_collection` = **124 个来源 / 2532 个分块**（2026-11-08 用 `get_collection().get(include=["metadatas"])` 实测：`blocks 2532 / sources 124`）。
- **「133 篇」不可复现的原因**：该数字来自经验仓库目录的 `md120 + py10 + mjs3`；`.py` / `.mjs` 不在 loader 支持范围，且这 133 未计入 `data/` 根目录的 4 份文档与已排除的重复 / 测试 / FAQ 文件。按当前规则逐文件复核后只能得到 124，**不为数字好看而把 `.py` / `.mjs` 或重复文件加进库**。
- **如后续判断某文件应入库**：先改 `data/.kbignore`（或补 loader 支持），再按 6.4 重建，并在本节与审查报告中记录「收进来 + 依据」，保持口径可追溯。

### 6.4 如何重建索引（可复制步骤）

前置：项目根有 `.env`（`DEEPSEEK_API_KEY` / `SILICONFLOW_API_KEY`）；使用项目 venv；PowerShell 5.1 用 `;` 不用 `&&`。

```powershell
# 0) 进入项目根，设置模块路径（src 布局，必须）
cd d:\学习\企业知识库Agent-knowledge-base-agent
$env:PYTHONPATH='src'

# 1)（可选）备份现有索引，便于回滚
Copy-Item chroma_db chroma_db.bak_before_rebuild -Recurse

# 2) 全量重建默认库（会先删 collection 再按 data/ 重新切分入库）
.\.venv\Scripts\python.exe src\main.py build --rebuild 2>&1 | Tee-Object logs\rebuild.log

# 3) 核对块数与来源数（应输出 blocks 2532 / sources 124）
.\.venv\Scripts\python.exe src\main.py build --list-sources | Out-File -Encoding utf8 logs\sources.log

# 4) FAQ 库（kb_FAQ_hezk，源 data/faq.md）与演示库（kb_clarify_demo，源 tests/fixtures/clarify/）
#    分别用各自入口重建；三处 Chroma 构造统一传 HNSW_METADATA（见下）
```

**`HNSW_METADATA` 绕坑设置（必须保留）**

`src/document/indexer.py` 顶部的 `HNSW_METADATA` 向 collection 传入：

```python
HNSW_METADATA = {
    "hnsw:space": "cosine",
    "hnsw:sync_threshold": 100000000,
    "hnsw:batch_size": 100000000,
}
```

- `hnsw:space=cosine`：拒答阈值公式依赖余弦距离，**不可改**（见 §1）。
- `sync_threshold` / `batch_size` 抬到 `1e8`：chromadb **1.5.9** 在 Windows 上存在持久化缺陷——写入量越过默认同步阈值后，`index_metadata.pickle` 落成 `max_seq_id=None`、`id_to_seq_id` 为空（而 `total_elements_added` 与 HNSW 二进制仍为 2532），新进程构造 segment reader 时无法回放/校验，即报 `chromadb.errors.InternalError: Error creating hnsw segment reader: Error loading hnsw index`。抬阈值后索引始终保留在 `embeddings_queue` 日志中，进程启动时回放重建（2532 块约 1 s），读写均正常。
- **版本约束**：`requirements.txt` 已将 `chromadb` 锁死为 `==1.5.9`；**升级 chromadb 前必须重跑重建 + 四条基线 + HNSW 冷启动重开**，全部通过后再改版本号，不得直接放开为 `>=` 区间。证据链见 `docs/审查-review/v1.31.1-hnsw-replay/report.md` 与 `logs/v1311_progress.md` 段 3。

### 6.5 v1.32.0 存储侧变化：无

v1.32.0（TTFT 优化验证）**未触碰任何存储结构**，核对结论如下：

| 项 | 变化 |
|---|---|
| Chroma 集合 | 无。仍为 `kb_collection`（2532 块 / 124 来源）+ `kb_FAQ_hezk`（2）+ `kb_clarify_demo`（6），本轮未重建、未增删文档 |
| 集合元数据 | 无。三处 `HNSW_METADATA`（`hnsw:space=cosine`、`sync_threshold=1e8`、`batch_size=1e8`）与 v1.31.1 完全一致 |
| 索引参数 / 距离度量 | 无。拒答阈值、`top_k`、`hybrid_candidate_k`、`rrf_k`、`citation_min_score_ratio` 均未改 |
| 文档元数据字段 | 无。`source` / `section_path` / `block_type` / `parent_id` 等口径不变 |
| SQLite（`app.db`） | 无。会话 / 审计 / 检查点表结构未动 |

唯一新增的是 **3 个 `Config` 配置项**（非数据库项，落在 `src/config.py`）：`answerability_skip_high_confidence`、`answerability_skip_min_score`、`answerability_skip_max_chars`。它们只决定「何时调用可答性判定」，不写库、不改索引，关掉即完全回退 v1.31.1 行为。详见 `docs/审查-review/v1.32.0-ttft/report.md` §2。

### Wiki 与问答用量（v1.54.0）

`wiki_page.generation_mode` 存储 `online` 或 `offline`。旧行保留 `unknown`，兼容旧的来源路径。正文与关联边在同一事务内更新。`message_usage` 保留旧记录，聚合按 `created_at` 限定本地日历日期，未上报的 Token 值保留 NULL。
### 免费模型默认项（v1.55.0）

运行配置默认使用免费提供方，原 `model_config` 的管理员设定可在显式 DeepSeek 模式下再次生效。文档向量模型与维数维持兼容，无需重建索引。
