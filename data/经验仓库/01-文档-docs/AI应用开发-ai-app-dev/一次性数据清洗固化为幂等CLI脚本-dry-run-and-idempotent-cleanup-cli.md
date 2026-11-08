# 一次性数据清洗要固化为幂等 CLI 脚本（默认 dry-run）

> 沉淀日期：2026-11-04 ｜ 来源项目：企业知识库 Agent（v1.20.1 → v1.20.2）
> 关键词：数据清洗、dry-run、幂等、精确更新、CLI 复用、可留档

## 1. 问题：一次性 SQL 处置不可复用、不可复核

上一版遇到 3 条 `????` 会话标题（用户输入编码残留），当时直接在库里改标题、在交接文档里记一张处置表。
问题有三：

1. **不可复用**——同类脏数据再出现（新用户、新环境、同事拉库），没人知道该怎么改、改到什么值；
2. **不可复核**——只有"当时改了 3 条"的结论，没有脚本可重跑，无法证明"现在是干净的"；
3. **易误伤**——直接 `LIKE '%?%'` 全表替换会把「这是什么？？？」这类正常问句也改掉。

结论：**一次性数据处置应当当场固化成脚本，而不是留在文档里的操作记录。**

## 2. 三条硬规则

### 规则一：默认 dry-run，显式 `--apply` 才写

```python
def cleanup_garbled_sessions(db_path: str, apply: bool = False) -> dict:
    rows = scan_garbled_sessions(db_path)      # 只读扫描
    items = [...]                              # 候选明细
    updated = 0
    if apply:                                  # 只有显式开关才进写分支
        conn = get_conn(db_path)
        try:
            with conn:                         # 事务：全成功或全回滚
                for it in items:
                    if it["action"] != "rename":
                        continue
                    cur = conn.execute(
                        "UPDATE session SET title = ? WHERE id = ? AND title = ?",
                        (it["new_title"], it["id"], it["old_title"]),
                    )
                    updated += cur.rowcount
        finally:
            conn.close()
    return {"db": db_path, "apply": apply, "candidates": items, "updated": updated}
```

- 函数签名带 `apply=False` 默认值，CLI 侧只加一个 `--apply` 布尔开关；
- 返回结构里保留 `apply` 与 `updated`，让调用方（CLI / 测试）能直接断言"到底写没写"；
- dry-run 打印的字段要够复核：`id / owner / 旧标题 / 消息数 / 拟改标题`。

### 规则二：匹配要保守——粗筛 + 精确全匹配，不做全模糊替换

```python
# SQL 只做粗筛，收窄扫描范围
WHERE s.title IS NOT NULL AND (s.title LIKE '%?%' OR s.title LIKE '%？%')

# Python 再判「整体是否只有问号/空白」
_Q_MARK_TITLE = re.compile(r"^[\s?？]+$")
return bool(title) and bool(_Q_MARK_TITLE.fullmatch(title))
```

这样：

- `????`、`？？？？`、`? ?` 命中（历史脏数据本形态）；
- `这是什么？？？` **不**命中（有实义文字）；
- `📌????`（带置顶前缀）**不**命中——宁可漏，不可误伤，留给人工；
- 全角/半角都要覆盖（用户输入法可能两种都产生）。

### 规则三：幂等靠「精确更新」，不是靠"跑一次就没人再跑"

```python
UPDATE session SET title = ? WHERE id = ? AND title = ?
```

- 双条件 = 目标 id + **旧标题**；旧标题已变则 `rowcount = 0`，不会覆盖别人后来的合法修改；
- 改后标题不再符合匹配规则 → 第二次执行候选为空、`updated = 0`；
- 幂等性可以直接写成测试断言，而不是口头保证。

## 3. 空壳数据：只列出，不自动删

脏数据里常混着"没有业务内容"的空壳（本例：`session` 有行、`qa_record` 零条）。
自动删除看起来省事，实际不可逆且无法判断是否为"用户刚建还没聊"。

处置约定：

| 情况 | 动作 | 输出 |
|---|---|---|
| 有业务记录 | `action="rename"`，改可读标题 | 打印旧标题 / 拟改标题 |
| 零记录空壳 | `action="manual"`，不改不删 | 打印「空壳：需人工确认，不自动删除」 |

标题文案也不要臆造：原问题本身是乱码、无法还原，就用描述性文案
（本例「乱码输入测试（编码残留，原问题不可还原）」），并在文案里写明不可还原，
避免后人误以为这是原始问题。

## 4. 落点：复用既有 CLI，不新建体系

判断脚本该放哪，先看仓库既有约定：

- 仓库已有 `src/main.py` 单一 CLI（argparse 多模式）+ 根目录独立脚本先例；
- 没有 `scripts/`、`tools/` 目录 → **不要为一次性运维新建目录体系**；
- 连接与事务已有 `db.get_conn()` + `with conn:` → 直接复用，不新写一套 sqlite 封装；
- DB 路径已有 `cfg.db_path_abs` → 取配置，不硬编码 `app.db`。

于是落点：

```
python src/main.py cleanup-sessions            # dry-run（默认）
python src/main.py cleanup-sessions --apply    # 实际写库
```

核心逻辑放 `db.py`（`scan_garbled_sessions` / `cleanup_garbled_sessions`），
CLI 只做参数解析 + 打印，纯函数可被 pytest 直接调用。

## 5. 验收清单（可直接抄）

- [ ] 默认 dry-run：不写库，`updated == 0`；显式开关才写
- [ ] 匹配保守：正常问句 / NULL / 带前缀标题不进候选
- [ ] 有记录改可读标题，文案注明"原文不可还原"
- [ ] 零记录空壳只列 `manual`，会话数不变
- [ ] `WHERE id = ? AND title = ?` 精确更新
- [ ] 二次执行候选 `[]`、`updated == 0`（幂等用例）
- [ ] 真实库只跑 dry-run，验证历史脏数据已清 → 报 0 条
- [ ] 全量 pytest 数字回填文档；不涉前端就不跑 build

## 6. 本例实测

- 新增 `tests/test_session_cleanup.py` 4 条（dry-run 不写库 / apply 生效且幂等 / 空壳不删 / 非目标标题不受影响）；
- 全量 pytest：**278 passed / 16 skipped / 2 warnings（232.41s）**（v1.20.1 为 274 passed / 16 skipped）；
- 真实库 `python src/main.py cleanup-sessions` → **0 条待处理**（上一版已手工改过 3 条，正好反向验证脚本判定与历史处置一致）；
- 本轮不涉前端，故未跑 `npm run build`。
