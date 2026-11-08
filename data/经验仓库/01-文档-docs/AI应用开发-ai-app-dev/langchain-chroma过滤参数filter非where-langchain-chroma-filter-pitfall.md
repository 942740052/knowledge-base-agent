# langchain-chroma 过滤参数坑：是 filter 不是 where

> 沉淀日期：2026-10-21（毕设知识库 Agent v0.4.6 文档可见性 FR-029 开发时踩坑）
> 适用场景：用 langchain-chroma 的 `similarity_search_with_score` 做 metadata 过滤（如文档可见性白名单）

## 一、现象

给向量检索加「只查授权文档」的 metadata 过滤，写成：

```python
# 错误写法
collection.similarity_search_with_score(query, k=top_k, where={"source": {"$in": visible}})
```

结果报错：

```
TypeError: langchain_chroma.vectorstores.Chroma.__query_collection()
got multiple values for keyword argument 'where'
```

## 二、根因

langchain-chroma 的 `similarity_search_with_score` 签名（1.x 版本）是：

```python
similarity_search_with_score(query, k=4, filter=None, where_document=None, **kwargs)
```

过滤参数名是 **`filter`**（对应 Chroma 的 where 语法），不是 `where`。而它内部会调用底层 `__query_collection(..., where=filter, **kwargs)`——我把 `where` 塞进 `**kwargs` 后，底层 `where` 关键字收到两个值（一个来自 `filter` 转发、一个来自我的 kwargs），直接冲突。

## 三、解决

用 `filter` 传 Chroma 的 where 语法：

```python
def search_with_score(query, collection, top_k, visible=None):
    if visible is not None and not visible:
        return []  # 空白名单 = 无可见文档，直接短路（不调 Chroma）
    kwargs = {"filter": {"source": {"$in": visible}}} if visible is not None else {}
    return collection.similarity_search_with_score(query, k=top_k, **kwargs)
```

要点：
1. **参数名 `filter`**，值用 Chroma 语法 `{"source": {"$in": [...]}}`；
2. **空列表提前短路**：`visible=[]` 时直接返回 `[]`，语义是「无可见文档 → 检索恒空 → 上层拒答」，比传 `$in: []` 更清晰（也避免 Chroma 对空 $in 的行为差异）。

## 四、通用教训

1. **langchain 封装层的参数名 ≠ 底层原生名**——langchain-chroma 把 Chroma 的 `where` 改叫 `filter`（`where_document` 对应文档级过滤），直接套用原生库参数名会踩坑。
2. **先 `inspect.signature` 再传参**：第三方库参数名不确定时，一行 `inspect.signature(Class.method)` 比背文档/猜更可靠。
3. **错误信息里的 `__query_collection` 是线索**：看到「multiple values for keyword argument」且方法名带双下划线，基本就是 kwargs 与显式参数重名——查签名即破案。
