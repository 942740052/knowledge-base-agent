# 列举型与统计型意图分工 + 按请求构造受限工具实例

> 场景：RAG 智能问答里「知识库都收录了哪些文档？」这类**列举型**问题始终答不出具体清单，而系统已有 `get_doc_stats`（统计型）工具。
> 结论：统计 ≠ 列举，必须补真实列举工具；工具实例不要用全局注册表，应在**每次请求内**按权限与库范围构造受限实例。
> 适用：多租户 / 带文档可见性过滤的 RAG、Agent 工具注册表、推荐问题（引导问题）与工具能力对齐。

---

## 1. 问题：推荐问题有承诺，工具没能力

推荐问题（FAQ 引导卡）写了「知识库都收录了哪些文档？」，但工具链只有：

- `get_doc_stats(group_by=all)` —— 输出「共 N 篇 / 分块、按文件夹/类型/状态分组」；
- 没有「逐个文档名」的清单能力。

模型只能用统计结果拼凑，答不出「有哪些」。这类**空壳承诺**在大模型场景里会被幻觉填空，比不写推荐问题更糟。

### 判据：列举型 vs 统计型

| 用户问法 | 意图 | 正确工具 | 典型输出 |
|---|---|---|---|
| 知识库**都有哪些**文档？ / 列一下资料 | 列举 | `list_docs` | 按库分组的文件名 + 分块数 |
| 一共**多少**篇？ / 各类占多少？ | 统计 | `get_doc_stats` | 总数 + 维度分布 |
| 某文档**讲了什么**？ | 检索问答 | RAG 检索链 | 引用切片 + 答案 |

> 关键：列举要「实体集合」，统计要「聚合数字」。两者不能互相顶替。

---

## 2. 方案：先补工具，再谈权限

### 2.1 三件套拆分（纯函数 / 取数 / 工具包装）

```python
def format_doc_list(rows, visible=None, kb_id=None, limit=50) -> str:
    """纯函数：先库范围过滤，再权限过滤，最后分组渲染。"""
    if kb_id:
        rows = [r for r in rows if r["kb_id"] == kb_id]
    if visible is not None:          # None = admin 全可见；[] = 无授权
        rows = [r for r in rows if r["source"] in visible]
    ...
```

要点：

1. **过滤顺序固定**：库范围 → 权限 → 渲染。先权限后库范围也行，但必须都在渲染前，避免「先拼文本再删行」。
2. **空结果分角色文案**：employee「暂无可见文档，如需授权请联系管理员。」；admin「知识库暂无文档，请先入库。」。
3. **空授权不泄露存在性**：`visible=[]` 时连文档名都不能出现，否则等于告诉对方「有这些文档但你没权限」。

### 2.2 注册表版本 vs 请求受限版本

工具注册表（`TOOL_REGISTRY`）是**无状态全局单例**，它不知道当前请求的用户和库范围。若直接用它执行 `list_docs`，会把全量库暴露给 employee。

正确做法：注册表只负责「有哪些工具 / 能力目录同源」，实际执行时替换为受限实例。

```python
# 每次请求构图时（graph 内）：
if tool_set and any(t.name == "list_docs" for t in tool_set):
    scoped = build_list_docs_tool(kb_rows, visible)   # 绑定本次请求的可见范围
    tool_set = [scoped if t.name == "list_docs" else t for t in tool_set]
```

`build_list_docs_tool` 用 `StructuredTool.from_function` 构造，并**强制固定 name**（否则按名替换会失效）：

```python
def build_list_docs_tool(kb_rows, visible):
    def _run(kb_id: int = 0) -> str:
        return format_doc_list(_kb_list_rows(kb_rows), visible, kb_id or None)
    return StructuredTool.from_function(_run, name="list_docs", description=...)
```

### 2.3 「空集合」不能回退全量（最容易踩的越权坑）

```python
def _kb_list_rows(kb_rows=None):
    if kb_rows is None:            # 仅“未指定”才读全量注册表
        return list_kbs(..., enabled_only=True)
    return kb_rows                 # 显式 [] 必须返回空
```

反例：写完「为空就回退全量」后，employee 的 `kb_ids` 过滤结果为空 → 回退全量 → 直接越权。**空就是空**，把「未指定」和「指定为空」区分开。

---

## 3. 意图与规则选择要同源

- `_TOOL_PATTERNS["list_docs"]` 覆盖「收录(了|的)?(哪些|什么)」「有哪些(文档|资料|文件)」「文档清单/列表」「列出…文档」；
- 规则选择返回默认参数 `{"kb_id": 0}`；
- `TOOL_REGISTRY` 与 `TOOL_CATALOG`（前端能力目录）必须同一份 id，否则前端能勾、后端装载失败（空壳工具）。

给内置智能体补工具走**种子版本迁移**：只对目标智能体「读原 tools → append → 写回」，其它智能体只推进版本号，绝不覆盖用户自选。

```python
if current < 7:
    if name == "知识库问答":
        tools = json.loads(row["tools"] or "[]")
        if "list_docs" not in tools:
            tools.append("list_docs")
        conn.execute("UPDATE agent SET tools=?, seed_version=7 WHERE id=?", (json.dumps(tools), aid))
    else:
        conn.execute("UPDATE agent SET seed_version=7 WHERE id=?", (aid,))
```

---

## 4. 验收清单

- [ ] 列举问法命中 `list_docs`、统计问法仍命中 `get_doc_stats`（参数化意图用例正反例齐全）
- [ ] `visible=["a.md"]` 只出 a.md；`kb_id=2` 只出 2 号库；`visible=[]` 只出通用提示、不含任何文档名
- [ ] 显式空库不回退全量（单测覆盖 `kb_rows=[]`）
- [ ] 注册表与能力目录 id 集合相等；内置智能体勾选工具全部可装载
- [ ] 种子迁移后：目标智能体追加成功、其它智能体自选不被覆盖、版本号统一推进
- [ ] 真实对话链路 E2E 或浏览器手测：推荐问题点进去能列出具体文档

---

## 5. 何时不要这样做

- 文档量极大（万级）且需要分页/搜索：别把清单塞进一次工具返回，应给独立列表页或分页工具，`limit` 只作兜底。
- 工具结果要参与多步推理：清单文本过长会挤占上下文，改为「先给分组计数，再按需列某库」。
- 纯单用户、无权限模型：可直接用注册表实例，不必引入请求级构造（但保留 `format_doc_list` 纯函数便于测试）。
