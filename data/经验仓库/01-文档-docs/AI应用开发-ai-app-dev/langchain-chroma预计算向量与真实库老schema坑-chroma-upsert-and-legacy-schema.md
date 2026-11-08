# langchain-chroma 预计算向量与真实库老 schema 坑（v1.11 入库增强三则）

> 来源：企业知识库Agent v1.11.0（复刻 WeKnora 四期：切片问题生成增强召回）开发实战，2026-10-25
> 关联：`LangGraph会话分叉图输入播种与E2E中文编码坑` / `FastAPI分层与测试隔离三坑`

## 坑一：langchain-chroma 的 `from_documents` 不支持 `embeddings` 透传

**现象**：给切片做「原文 + 生成问题」联合向量化时，`Chroma.from_documents(documents=docs, embedding=embedder, ids=ids, embeddings=vecs)` 直接炸：
`TypeError: Chroma.__init__() got an unexpected keyword argument 'embeddings'`。

**根因**：该版本 `from_texts` 的签名把未知 kwargs 原样转发给 `Chroma.__init__`，而 `__init__` 不收 `embeddings`——`from_texts(texts, embedding, embeddings=…)` 的老记忆来自 langchain-chroma 早期版本，1.x 已不兼容。

**正解**：预计算向量走**原生 chromadb API**（项目里已有 `collection._collection.count()` 同层实践）：

```python
collection._collection.upsert(
    ids=ids,                          # 稳定 ID（f"{source}::{index}"）
    embeddings=vecs,                  # 预计算向量（与 ids 一一对应）
    documents=[d.page_content for d in docs],
    metadatas=[d.metadata for d in docs],
)
```

**价值**：嵌入文本可以是「原文 + 问题」（向量空间对齐用户问法），而存储的 `documents` 保持原文干净——引用 / 切片展示 / BM25 语料全不受污染。升级 langchain-chroma 后应优先复查此调用点。

## 坑二：离线测试库「新建全列」掩盖真实老库缺列——表变更必须全入口 init_db

**现象**：pytest 全绿，真实环境上传文档却炸 `sqlite3.OperationalError: table chunk has no column named questions`。

**根因**：测试夹具每次建**全新临时库**（`init_db` 建出全列新 schema），而真实 `app.db` 是**老 schema**——新增列依赖 `init_db` 幂等 ALTER 补齐，但 upload 端点此前不需要 init_db（建表原本只在图构建时跑），没兜底。

**纪律**（本次强化）：**每张表的新列，逐一检查所有访问入口是否都先跑 `init_db`**——不只写入口，**读入口也算**（`get_chunks` 显式 SELECT 新列，老库直接报错；`SELECT *` 则要小心 `row["new_col"]` 的 KeyError/IndexError）。v1.11 在 upload / reindex / doc_chunks / refresh-meta / 后台 enrich / 空间上传六处补齐。

**测试设计启示**：可以加一条「老库升级」用例——用旧 DDL 建库再 init_db 断言补列（当前离线用例新建库测不出这类回归）。

## 坑三：增强型流水线的降级粒度——「整批降级」优于「半增强」

切片问题生成逐切片调 LLM，任一片失败怎么办？**整批返回 None 回落普通嵌入**，而不是跳过失败片只增强成功片：

- 同一文档内一部分切片的向量含问题、一部分不含 → **向量空间不一致**，检索分数分布不可控，拒答阈值语义被破坏；
- 增强是增益不是依赖（FR-026 精神）：降级路径 = v1.10 原行为，任务 stage 记录 `questions.enhanced` 供观测；
- 同理「部分成功」的诱惑还包括：只对短切片生成（省 token）——同样制造不一致，统一口径要么全做要么全不做。
