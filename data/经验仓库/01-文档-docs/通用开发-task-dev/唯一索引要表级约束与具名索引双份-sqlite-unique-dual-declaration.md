# 唯一索引要「表级约束 + 具名索引」双份：SQLite 的匿名自动索引不可见

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发
> 源头：深度研究 Agent · `src/db.py` 的 13 张表唯一索引落地
> 关联经验：《SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引》（同一主题的前半段）

---

## 一、背景

《SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引》已经讲清了**前半段**：
`INSERT OR IGNORE` 的幂等语义**完全依赖唯一约束**，没有唯一索引它会退化成普通 INSERT，
重复行无限堆积，且「靠 rowcount 判断是否已存在」的校验**全部失真**。

这条经验讲**后半段**：唯一索引**该怎么声明**，才能既保证语义、又能被机检验证。

---

## 二、问题：SQLite 的表级 UNIQUE 约束是「匿名自动索引」

```sql
CREATE TABLE evidence (
    id           TEXT PRIMARY KEY,
    task_id      TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    CONSTRAINT uq_evidence_task_hash UNIQUE (task_id, content_hash)
);
```

这条约束**确实生效**（重复插入会报 `IntegrityError`），但它在本库里的索引名是：

```
sqlite_autoindex_evidence_1
```

**匿名**。后果：

1. `sqlite_master` 里查不到**有意义的索引名**——只有 `sqlite_autoindex_*`；
2. `PRAGMA index_list('evidence')` 只能看到 `origin = 'u'`（UNIQUE 约束来源），
   拿不到业务可读的索引名；
3. **机检脚本没法按名字断言**「`uq_evidence_task_hash` 在位」——
   只能靠「列组合」去反推，断言变得又脆又啰嗦。

反过来，只用具名索引也有个坑：

```sql
CREATE UNIQUE INDEX IF NOT EXISTS uq_evidence_task_hash ON evidence(task_id, content_hash);
```

这个**可按名核验**，但**表的 DDL 文本里不含 `UNIQUE` 字样**——
若有人（或某个脚本）只读 `sqlite_master` 里 `type='table'` 的 `sql` 字段，
会得出「这个表没有唯一约束」的错误结论。

---

## 三、解法：两者并存

```python
_DDL_TABLES = (
    # 建表语句内写**表级 UNIQUE 约束**
    """CREATE TABLE IF NOT EXISTS evidence (
        id           TEXT NOT NULL PRIMARY KEY,
        task_id      TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        CONSTRAINT uq_evidence_task_hash UNIQUE (task_id, content_hash)
    )""",
)

_UNIQUE_INDEXES = (
    # 紧随其后建**具名唯一索引**
    "CREATE UNIQUE INDEX IF NOT EXISTS uq_evidence_task_hash "
    "ON evidence(task_id, content_hash)",
)
```

**两个各自解决一半的问题**：

| 形式 | 解决的问题 | 单独用的缺陷 |
|---|---|---|
| 表级 `CONSTRAINT … UNIQUE` | 「建表即成立」，DDL 文本可见 `UNIQUE` | 索引名是 `sqlite_autoindex_*`，**匿名不可见** |
| 具名 `CREATE UNIQUE INDEX` | **按名字可核验**（`PRAGMA index_list` / `sqlite_master`） | 表 DDL 文本**不含** `UNIQUE` |

> **会不会重复占空间？** 不会。SQLite 内部会去重——同列组合的表级约束与具名索引
> 实际是同一个索引结构。`PRAGMA index_list` 会列出两条，但**语义完全一致**，
> 不存在「两个索引约束不同列」的语义分叉风险。

---

## 四、机检怎么写（这才是双份的价值）

```python
# ① 按名字核验：具名索引必须全部在位
EXPECTED = {
    "uq_user_username", "uq_workspace_name_owner", "uq_task_id",
    "uq_task_workspace_id", "uq_evidence_task_hash", "uq_claim_task_key",
    "uq_conflict_task_key", "uq_gap_task_sub_type", "uq_citation_report_marker",
    # ...
}
rows = conn.execute(
    "SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"
).fetchall()
assert EXPECTED <= {r["name"] for r in rows}

# ② 按 DDL 文本核验：表级约束必须写在建表语句里
ddl = conn.execute(
    "SELECT sql FROM sqlite_master WHERE type='table' AND name='evidence'"
).fetchone()["sql"]
assert "UNIQUE" in ddl.upper()
```

**两条断言分别覆盖两种核验方式**——这正是双份形式的收益：
任何一种写法被误删，断言都会红。

---

## 五、必须配套的「真实重复插入」实证

静态断言只能证明「索引条目存在」，**证明不了「重复插入真的被拒」**。

**而且这里有个陷阱**（项目 A 踩过）：如果测试数据用了**恒定/固定 UUID**，
**主键唯一索引会先拦下重复插入**——你会看到 `IntegrityError`，
于是**误以为目标唯一索引生效了**，实际上它可能压根没建。

### 正确做法

```python
# 用**真实随机 UUID4**做主键，只让**目标列**重复
import uuid

e1 = Evidence(id=str(uuid.uuid4()), task_id=task_id, content_hash="a" * 16, ...)
e2 = Evidence(id=str(uuid.uuid4()), task_id=task_id, content_hash="a" * 16, ...)  # 同 hash，不同 id
db.upsert_evidence(db_path, task_id, [e1, e2])
# 断言：表内只有 1 行，且第二次写入「新增 0 条」
assert count_rows("evidence", task_id) == 1
```

**同时**：断言要查 **COUNT 行数不膨胀**，不能只看 `rowcount`——
`rowcount` 在某些路径下会骗人（详见《SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引》）。

---

## 六、通用检查清单

| 检查项 | 判据 |
|---|---|
| 每个 `INSERT OR IGNORE` 写入点 | 都有**对应的**唯一约束（逐个对照，不能只看主键） |
| 唯一约束的声明形式 | **表级 CONSTRAINT + 具名 CREATE UNIQUE INDEX** 双份 |
| 机检断言 | **同时**断言「具名索引在位」与「表 DDL 含 UNIQUE」 |
| 实证验证 | 用**真实随机 UUID4** + 重复的目标列 → 必须抛 `IntegrityError` |
| 幂等断言 | 查 **COUNT 行数**，不只看 `rowcount` |
| 匿名索引 | 出现 `sqlite_autoindex_*` 时**不要**直接断言它的名字——那不可靠 |

---

## 七、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 表 DDL 里查不到 `UNIQUE`，机检以为没建唯一索引 | 唯一索引用具名 `CREATE UNIQUE INDEX` 建，DDL 文本不含该字 | **双份声明**：表级 CONSTRAINT + 具名索引 |
| 具名索引「存在但看不见」 | 表级 UNIQUE 约束生成 `sqlite_autoindex_*` 匿名索引 | 补具名 `CREATE UNIQUE INDEX`，`PRAGMA index_list` 可按名查 |
| 幂等测试假绿 | 固定 UUID 让**主键**索引先拦下重复，掩盖了目标索引缺失 | 测试用**真实随机 UUID4**，只让目标列重复 |
| 幂等断言失真 | 只看 `rowcount` | 断言 **COUNT 行数**不膨胀 |

---

## 八、关联资源

- 相关 Agent：深度研究编排Agent
- 相关脚本：`scripts/校验G1地基门禁-check-g1-gate.py`（唯一索引在位 + 幂等实测机检）
- 相关文档：`docs/设计-design/数据库设计说明书-database.md` §1.4 索引铁律 · §3 表结构详表
- 关联经验：《SQLite-INSERT-OR-IGNORE-幂等依赖唯一索引》——**本条是它的续篇**，务必连读
- 关联经验：《假时钟假UUID必须运行时查找才能被monkeypatch替换》——同属「测试替身与机检」主题

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 地基层落地 13 张表时，为解决「表级 UNIQUE 匿名索引不可见」与「具名索引 DDL 文本无 UNIQUE」两个问题，采用**双份声明**；沉淀「双份形式 + 两条机检断言 + 真实随机 UUID4 实证 + COUNT 行数断言」完整做法 |
