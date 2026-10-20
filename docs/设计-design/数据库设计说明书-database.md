# 数据库设计说明书

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.0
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
| `created_at` | TEXT | NOT NULL | 回答时间 |

> **种子用户（v0.4.4）**：`init_db` 幂等建表后，若 `user` 表为空则插入种子用户
> `cli_user`（id=1，占位密码哈希 `"(seed)"`，角色 admin）。CLI 模式无登录态，
> `session.user_id` 统一归属该用户；FR-027 认证实现后，注册用户 ID 自 2 起递增，
> 届时会话按登录用户归属。种子仅首建时插入，重复 `init_db` 不会堆积。

### 3.3 与 LangGraph checkpointer 的关系（设计决策）

多轮记忆（FR-023）原方案 `MemorySaver` 为**内存态，进程退出即丢失**，与 FR-014「保存并展示历史会话」矛盾。本设计统一改为 **`SqliteSaver`（langgraph-checkpoint-sqlite）**：

- 检查点写入 `app.db` 的 `checkpoints` 表，与会话/审计同库，备份一份 `app.db` 即全量备份；
- `session.id` 与 LangGraph `thread_id` 使用同一值，会话历史（session 表）与多轮记忆（checkpoints 表）天然关联；
- CLI 模式与 Web 模式共享同一持久化，行为一致。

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
    created_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qa_session ON qa_record(session_id);
CREATE INDEX IF NOT EXISTS idx_vis_source ON doc_visibility(source);
-- (source, role) 唯一索引（v0.4.6）：授权幂等依赖唯一约束（INSERT OR IGNORE）
CREATE UNIQUE INDEX IF NOT EXISTS idx_vis_source_role ON doc_visibility(source, role);
```

> `checkpoints` 相关表由 SqliteSaver 首次运行时自动创建，不手写 DDL。
