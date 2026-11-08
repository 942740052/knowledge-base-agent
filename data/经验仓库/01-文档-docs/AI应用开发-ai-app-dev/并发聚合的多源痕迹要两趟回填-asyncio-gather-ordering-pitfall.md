# 并发聚合的「多源痕迹」要两趟回填：asyncio.gather 按完成顺序返回

> 沉淀日期：2026-10-22
> 适用场景：任何用 `asyncio.gather` 并发调用多个来源，再把结果**按 key 合并**的场景
> 关联模块：AI应用开发
> 源头：深度研究 Agent · `src/search/registry.py` 的 `search_all` 跨源去重

---

## 一、背景

深度研究 Agent 的检索层要并发查多个源（Mock / Tavily / …），并把**命中同一个 URL** 的多条结果**合并成一条**，
同时记录「这条 URL 被哪些源命中过」——这个「多源痕迹」是 FR-013（近重复合并）的关键输入：
**同一个 URL 被 3 个源命中 = 多源印证，比单源更可信。**

实现时踩了一个坑，测试直接变红。

---

## 二、坑：在聚合循环内就地写入多源痕迹

**错误写法**（直觉上很自然）：

```python
results = await asyncio.gather(*(p.search(query, limit=limit) for p in providers))
hits: dict[str, SearchHit] = {}
for provider, provider_hits in zip(providers, results):   # ❌
    for hit in provider_hits:
        key = hit.url
        if key in hits:
            hits[key].providers.append(provider.name)      # ❌ 就地追加
        else:
            hits[key] = hit
```

**症状**：测试断言「URL U 被 mock_a 与 mock_b 命中 → `providers == ['mock_a', 'mock_b']`」，
实际得到 `['mock_a']`——**mock_b 丢了**。

**根因**：`asyncio.gather` **按完成顺序**返回结果，不是按传入顺序。

- 假设 `mock_a` 先完成、`mock_b` 后完成；
- 循环处理到 `mock_a` 时，它**根本不知道**后面还有 `mock_b` 也会命中同一个 URL；
- 于是 `hit.providers` 在那一刻就被**冻结**成 `['mock_a']`；
- 后来的 `mock_b` 走到 `if key in hits` 分支时，若实现是「若已存在就跳过」，`mock_b` 直接被丢弃。

**更隐蔽的变体**：如果实现是「已存在就 append」，那 `providers` 的**顺序**会依赖各源的完成快慢——
**同样的输入，两次运行可能得到不同的 `providers` 顺序** → 破坏「离线可复现」（FR-043）。

---

## 三、解法：两趟（先聚合收集，最后统一回填）

```python
# ── 第一趟：并发执行 + 收集 url → [源名] 映射（不做任何合并写入）──
results = await asyncio.gather(*(p.search(query, limit=limit) for p in providers))
url_sources: dict[str, list[str]] = {}
for provider, provider_hits in zip(providers, results):
    for hit in provider_hits:
        url_sources.setdefault(hit.url, []).append(provider.name)

# ── 第二趟：按 url 去重（保留主源），再统一回填多源痕迹 ──
hits: dict[str, SearchHit] = {}
for provider, provider_hits in zip(providers, results):   # 顺序 = providers 顺序，确定
    for hit in provider_hits:
        if hit.url not in hits:
            hits[hit.url] = hit
for url, hit in hits.items():
    hit.providers = list(url_sources.get(url, [hit.provider]))
```

**关键点**：

1. **合并与回填分离**——回填发生在**所有源都跑完之后**，此时 `url_sources` 已是完整的
2. **主源仍然确定**——按 `providers` 列表顺序遍历取第一个，**不依赖完成顺序**
3. **`providers` 顺序确定**——按 `providers` 列表顺序追加，**不受完成快慢影响**

---

## 四、通用教训

### 4.1 「并发结果按完成顺序返回」是 asyncio 的既定语义

`asyncio.gather` 内部用 `asyncio.wait` 收集结果，返回顺序是**完成顺序**。
若你依赖「结果数组的第 i 项对应第 i 个任务」——**这在 gather 里不成立**。

> 需要**顺序对应**时，两种做法：
> - 传**包装对象**（如 `[(provider, await p.search(...)) for p in providers]`）而不是裸结果
> - 或用 `asyncio.as_completed` 并**显式**把来源和结果绑在一起
>
> 本例中我们用 `zip(providers, results)` 其实**也有这个隐患**——`results` 的顺序是完成顺序，
> 而 `providers` 是注册顺序，两者**不一定对齐**！
> **正确写法**是让每个任务返回 `(provider_name, hits)` 配对：
> ```python
> async def _one(p):
>     return p.name, await p.search(query, limit=limit)
> results = await asyncio.gather(*(_one(p) for p in providers))
> for name, provider_hits in results:   # ✅ 名字与结果永远配对
>     ...
> ```

### 4.2 「合并类」操作要放在并发之后

**通用模式**：

```
并发执行 → 收集到中间结构（不合并）→ 合并 → 补充派生信息
```

凡是需要「全局信息」（如「还有谁命中了同一 key」）的字段，**都必须在并发结束后统一计算**。

### 4.3 派生字段的顺序也要确定

不只「值」要对，**顺序**也要对——否则序列化后的输出会在两次运行间抖动，
破坏快照测试与可复现性。**遍历顺序一律用「注册顺序」，不用「完成顺序」。**

### 4.4 测试要断言「集合」而不是「单个元素」

这个 bug 能被测出来，是因为测试断言了**完整的 `providers` 列表**。
如果只断言 `assert 'mock_b' in hit.providers`，在「append 而非跳过」的实现下反而会通过——
**断言要覆盖「不该丢的都没丢」和「顺序确定」两件事**。

---

## 五、验证方式

- 单测：3 个源，其中 1 个 URL 被 2 个源命中 → 断言 `providers == ['mock_a', 'mock_b']`（**完整列表相等**，不是 `in`）
- 单测：单源命中 → 断言 `providers == ['mock_a']`（**不串味**）
- 确定性：连跑 3 次，断言 `providers` 列表**顺序完全一致**

---

## 六、关联沉淀

- 《LangGraph流式输出与CLI自动化坑三则》——同属「异步/流式语义的反直觉之处」
- 《MCP工具调用三坑》——同属「异步调用返回结构与直觉不符」

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 检索层聚合多源痕迹时踩到 `asyncio.gather` 完成顺序坑；沉淀「两趟回填」模式 + `gather` 结果与来源配对的三种正确写法 + 派生字段顺序确定性要求 |
