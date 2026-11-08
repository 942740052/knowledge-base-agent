> 创建日期：2026-10-25
> 最后更新：2026-10-25
> 关联模块：AI应用开发 / FastAPI 鉴权 / SQLite 数据完整性
> 关键词：IDOR（越权访问）、归属校验、404 不泄露存在性、悬空外键、引用完整性、SQLite PRAGMA foreign_keys

---

## 一、背景

企业知识库 Agent v1.9.7 在回归「会话历史 / 文件夹 / 记忆 / Wiki / 附件 / 空间 / 任务中心」时，对鉴权边界做了一轮越权探针。结果挖出两处**路由层有鉴权、数据层没兜住**的缺陷：

| 缺陷 | 修复前实测 | 本质 |
|---|---|---|
| `GET /api/sessions/{id}/history` | employee 拿到 admin 的 thread_id → **200 + 完整问答原文** | IDOR：列表按 user_id 过滤，明细只按主键查 |
| `POST /api/docs/move` | 传 `folder_id=999999` → **200 落库** | 悬空外键：SQLite 的 `REFERENCES` 只是声明，默认不校验 |

两者都不是「有没有加 Depends」的问题——接口都挂了 `get_current_user` / `require_admin`。问题在于**鉴权只回答了「你是谁」，没有回答「这条数据是不是你的 / 这个引用目标存不存在」**。

---

## 二、核心经验

### 2.1 列表过滤 ≠ 明细鉴权（IDOR 的典型形态）

常见的权限实现是「列表接口按 `user_id` 过滤」，看起来员工只能看到自己的数据。但明细接口往往是 `WHERE id = ?`：

```python
# 列表：看起来安全
rows = conn.execute("SELECT ... FROM session WHERE user_id = ?", (user["id"],))

# 明细：只按主键查 —— 员工猜到 id 就能读
rows = conn.execute("SELECT ... FROM qa_record WHERE session_id = ?", (session_id,))
```

`thread_id` / `session_id` 通常不是秘密：它存在前端 localStorage、出现在 URL、还会被复制分享。于是「列表看不到」并不妨碍「直接构造请求读到」。

**修复模式：先取归属，再判权**

```python
owner = get_session_user(db_path, session_id)      # None = 会话不存在
if owner is None or (user["role"] != "admin" and owner != user["id"]):
    raise HTTPException(404, "会话不存在或无问答记录")
```

三个要点：

1. **归属查询做成 db 层可复用函数**（`get_session_user`），而不是路由里临时拼 SQL——后续新增「按 id 取明细」的接口直接复用，不会漏。
2. **越权统一返回 404，不用 403**：与项目既有的 `_visible_source_or_404` 同口径——不区分「不存在」与「无权限」，避免攻击者通过 403/404 差异探测资源是否存在。
3. **admin 保留全量**：管理端审计需要，不能一刀切按本人过滤。

### 2.2 SQLite 的 `REFERENCES` 不等于外键约束

```sql
CREATE TABLE doc_meta (
    source    TEXT PRIMARY KEY,
    folder_id INTEGER REFERENCES folder(id),   -- 只是声明
    ...
);
```

SQLite **默认 `PRAGMA foreign_keys = OFF`**，所以写入 `folder_id=999999` 不会报错，库里就留下一条悬空引用。表现是「前端显示未归类，但数据已脏」：

- 按文件夹统计 / 筛选时该文档凭空消失；
- 删除文件夹的清理逻辑（`delete_folder` 把文档归 NULL）也扫不到它；
- 后续若开启外键约束或做数据迁移，会直接报错。

**修复模式：写入前显式校验目标存在**

```python
if body.folder_id is not None and not folder_exists(db_path, body.folder_id):
    raise HTTPException(400, "目标文件夹不存在")
```

注意 `folder_id=None`（移出）不校验——它是合法语义，不是「不存在的目标」。

### 2.3 校验顺序体现语义分层

`move` 接口有两个失败可能，顺序不能反：

| 顺序 | 检查 | 状态码 | 语义 |
|---|---|---|---|
| ① | `folder_id` 非空但文件夹不存在 | **400** | 请求参数错误（你给的目标不合法） |
| ② | `source` 在 `doc_meta` 无行 | **404** | 资源不存在（要操作的对象找不到） |

先 400 后 404：参数错误优先于资源不存在，前端能据此区分「改参数重试」还是「刷新列表」。

---

## 三、排查清单（可直接套用）

给任何「按 id 取明细 / 按 id 写入引用列」的接口过一遍：

- [ ] 明细接口是否只 `WHERE 主键`？是否校验了归属（`user_id` / `owner_id`）？
- [ ] 越权与不存在是否统一 404（不泄露存在性）？
- [ ] admin 是否保留了必要的全量查看？
- [ ] 归属查询是否抽成 db 层函数，供后续接口复用？
- [ ] 写入引用列（`folder_id` / `parent_id` / `user_id`）前是否校验目标存在？
- [ ] `None` / `null` 是否作为「清除引用」的合法语义被正确放行？
- [ ] 校验顺序是否「参数错误 400 → 资源不存在 404」？
- [ ] 测试是否覆盖「越权读 → 404」「写入不存在目标 → 400」两条断言？

---

## 四、测试落地

| 用例 | 关键点 |
|---|---|
| `TestSessions.test_list_and_history` | 注册 peer 账号读 admin 会话 → 404；admin 读自己 → 200 且 rows 非空 |
| `TestKBManage.test_folder_crud_and_admin_gate` | **先 `upsert_doc_meta(chunk_count=1)`** 再 move（否则 source 无元数据会先撞 404，掩盖 400 断言）；move 999999 → 400；move 真实 fid → 200；删文件夹后 `folder_id is None` |

**坑**：move 的校验依赖 `doc_meta` 行存在，而 CLI 批量入库的文档（`main.py`）从不写该表——测试夹具若只把文档塞进向量库，会误报 404，让人误以为「校验写错了」。

---

## 五、一句话总结

**鉴权只解决「你是谁」，数据层约束才解决「这条数据归不归你、这个引用目标在不在」。列表过滤不能替代明细归属校验，`REFERENCES` 也不能替代存在性校验。**
