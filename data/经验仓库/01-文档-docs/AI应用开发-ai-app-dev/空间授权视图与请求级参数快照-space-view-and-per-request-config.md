# 空间授权视图与请求级参数快照

> 创建日期：2026-10-24
> 最后更新：2026-10-24
> 关联模块：AI应用开发 / RAG 知识库管理

---

## 一、背景

企业知识库产品里常有两个看似独立的需求：

1. **知识库空间**——「全员共享空间 / 管理员专用空间」，每个空间有自己的文档列表、统计、上传与移交；
2. **检索参数面板**——用户可调 `top_k`、召回候选数、拒答阈值、温度、检索模式。

天真的做法分别是「每个空间建一个独立向量集合」和「修改全局 Config」。前者会带来同名文档双份索引、检索链路分叉、迁移成本；后者会让**一个请求改坏所有会话**。本项目（企业知识库 Agent v1.9）用两个模式解决：**空间 = 授权口径视图**、**参数 = 请求级 Config 快照**。

---

## 二、核心经验

### 2.1 空间是「授权口径的视图」，不是独立存储

```
物理层：一个 Chroma collection + 一张 doc_visibility(source, role) 表
视图层：shared  = get_visibility('employee') 命中的 source 集合
        private = 其余全部 source
```

好处：

- **检索内核零改动**——既有可见性过滤（员工只看 shared）原样生效；
- 不会出现「同一篇文档在两个空间各存一份、改一处另一处不同步」；
- 空间统计只是对同一份索引做聚合，不需要数据迁移。

实现要点：先 `list_sources()` 拿全量，再 `list_doc_meta()` 补状态，再逐条 `get_visibility(source,'employee')` 判定归属；`doc_meta` 缺 `indexed_at` 的存量数据用**源文件 mtime 兜底**，否则统计面板会出现空时间。

**验收口径**：删掉空间接口，检索行为应当完全不变——这证明空间只是视图。

### 2.2 空间内上传必须「上传即授权」

只把文件写进索引、不写 `doc_visibility`，会出现两种口径漂移：

- 传进 shared，员工却看不到（漏授权）；
- 传进 private，却因为历史默认全员可见（错授权）。

所以上传成功后**立即**按空间落授权：shared → `set_visibility(source,'employee')`；private → `remove_visibility(source,'employee')`。移交（移入/移出）走同一个函数，保证只有一处授权规则。

### 2.3 请求级参数用 `dataclasses.replace` 生成快照

```python
cfg = get_cfg()                    # 全局配置（只读）
params = _clean_params(body.params)  # 白名单 + 类型 + 范围
if params:
    cfg = dataclasses.replace(cfg, **params)   # 请求级副本
graph = build_graph(cfg, user, ...)            # 每请求重建图
```

- Config 是 dataclass → `replace` 生成新实例，**全局对象零污染**；
- 图本来每请求就 `build_graph`，**没有额外成本**；
- 温度这类不只在 Config 里生效的参数，要显式并入模型 `overrides`，并明确优先级：**请求级 > 智能体 > 模型行 > 全局**。

### 2.4 参数校验必须三层，缺一层就有脏值进链路

1. **白名单键**：非白名单键直接 400（防止 `params` 变成任意字段注入通道）；
2. **类型**：`bool` 不算 `int`（Python 里 `True == 1`，不显式排除会把开关当数字）；
3. **范围**：`top_k 0/11`、`refuse_threshold 1.5`、`retrieval_mode='bm25'` 全部 400。

默认值与范围由后端 `GET /api/retrieval/defaults` **直接读 Config 字段下发**，前端不维护第二份清单——否则 Config 改了默认值、前端仍显示旧值。

### 2.5 下载鉴权不能用 `<a>` 直链

浏览器 `<a href>` 不会带 `Authorization: Bearer`，受保护文件必须：

```js
const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } })
const blob = await res.blob()
```

后端同时做路径安全校验：`resolved.is_file()` 且 `data_dir in resolved.parents`，否则 404——**只校验登录态不校验路径会变成任意文件读取**。

### 2.6 涉及真实数据变更的 E2E，测后必须回滚

本轮浏览器实测点了「移入共享 / 移回专用」，直接改掉真实授权：shared 0 / private 4，员工端全部看不到文档。处置：用脚本逐篇 POST 恢复，最终 shared 4 / private 0。

**规则**：凡是 E2E 会写库的功能（移交、删除、上传、改配置），要么在独立测试库执行，要么用例末尾自动回滚，不能只依赖「我记得改回来」。

### 2.7 路由前缀看 `include_router`，不要凭模块名猜

`chat.router` 在 `app.py` 里是 `include_router(chat.router, prefix="/api")`，所以模块内 `@router.get("/retrieval/defaults")` 的实际路径就是 `/api/retrieval/defaults`，不需要为此拆新 router。判断依据是 **OpenAPI 文档实际列出路径**，不是模块文件名。

---

## 三、落地清单（可复用）

| 事项 | 做法 |
|---|---|
| 空间统计 | `list_sources` + `list_doc_meta` + `get_visibility` 聚合，缺失时间用文件 mtime |
| 空间上传 | `_split_and_add → _sync_chunks → upsert_doc_meta(indexed) → finish_task(done) → _apply_visibility` |
| 移交接口 | `POST/DELETE /api/spaces/{key}/docs/{source}/visibility`，先 `_source_exists` 再改授权 |
| 参数面板 | 默认值/范围由后端同源下发，前端 localStorage 记忆 + 改动标记 + 恢复默认 |
| 测试 | 断言「请求级 cfg 变了、全局 cfg 没变」+ 非法值全部 400 |

---

## 四、适用范围

- 任何「同一份索引按业务域划分视图」的知识库 / 文档系统；
- 任何「用户可调检索或生成参数」的 RAG / Agent 产品；
- 需要同时保证「灵活可调」与「全局不污染」的配置系统。
