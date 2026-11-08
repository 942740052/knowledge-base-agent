# SQLite INSERT OR IGNORE 幂等失效坑：依赖唯一约束，无约束则重复堆积

> 沉淀日期：2026-10-21（毕设知识库 Agent v0.4.6 文档可见性 FR-029 开发时踩坑）
> 适用场景：用 `INSERT OR IGNORE` 做「已存在则跳过」的幂等写入（授权映射、去重表、多对多关联等）

## 一、现象

授权映射表（文档 × 角色）要做幂等写入：

```sql
CREATE TABLE doc_visibility (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    role   TEXT NOT NULL CHECK(role IN ('admin','employee'))
);
CREATE INDEX idx_vis_source ON doc_visibility(source);  -- 只有普通索引
```

写入代码：

```python
cur = conn.execute(
    "INSERT OR IGNORE INTO doc_visibility (source, role) VALUES (?, ?)",
    (source, role),
)
return cur.rowcount > 0  # 期望：首次 True，重复 False
```

结果：**每次授权都插一行新记录**，`rowcount` 恒等于 1，幂等判定永远返回 True——`doc_visibility` 里同一个 (source, role) 堆积大量重复行。

## 二、根因

`INSERT OR IGNORE` 的「IGNORE」语义是：**当且仅当违反某个唯一约束（UNIQUE / PRIMARY KEY）时才忽略该行**。如果表里没有任何能唯一标识 (source, role) 的约束，那么每一行都是「合法的新行」，OR IGNORE 从不触发——`rowcount` 恒 1，重复堆积。

换句话说：**OR IGNORE 依赖唯一索引/约束，不是靠「查重」实现的**。没有唯一约束，它就是普通的 INSERT。

## 三、解决

给 (source, role) 建唯一索引：

```sql
CREATE UNIQUE INDEX idx_vis_source_role ON doc_visibility(source, role);
```

之后 `INSERT OR IGNORE` 才对重复的 (source, role) 生效：首次插入 rowcount=1，重复 rowcount=0（忽略）。幂等判定 `rowcount > 0` 恢复正确语义。

## 四、通用教训

1. **`INSERT OR IGNORE`（以及 `ON CONFLICT DO NOTHING`）必须配唯一约束**——这是它的生效前提，不是可选项。建表时想清楚「幂等的键是什么」，先建 UNIQUE 再谈幂等。
2. **用 `rowcount` 做幂等判定的前提**：`rowcount` 反映的是「实际受影响的行数」，OR IGNORE 被忽略时是 0——但只有唯一约束存在时才会出现 0。
3. **验证幂等要看「行数不膨胀」**：写测试时断言「重复写入后 `SELECT COUNT(*)` 仍为 1」，而不是只看返回值——返回值会骗人（无约束时恒 1），行数不会。
