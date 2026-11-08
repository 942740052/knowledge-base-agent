# isinstance 守卫漏 import → 字段静默丢失：被 try/except 吞掉的 NameError

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发
> 源头：深度研究 Agent · `src/search/mock.py` 的 `_coerce_date` 漏 import `date` / `datetime`

---

## 一、背景

深度研究 Agent 的离线 Mock 检索源要读 `data/corpus/` 里的 Markdown 语料，
frontmatter 里 `published_at: 2026-03-12` 会被 YAML **自动解析成 `datetime.date` 对象**（不是字符串）。

于是写了个归一化函数处理三种形态：

```python
def _coerce_date(raw: object) -> str:
    if isinstance(raw, str):
        return raw.strip()
    if isinstance(raw, datetime):     # ← 这里用了 datetime
        return raw.date().isoformat()
    if isinstance(raw, date):         # ← 这里用了 date
        return raw.isoformat()
    return ""
```

**但文件顶部只 import 了 `from pathlib import Path`，没 import `date` / `datetime`。**

---

## 二、坑：NameError 被上层 try/except 吞掉，字段变成 None 而非报错

### 症状

测试报的是**语义错误**，不是语法错误：

```
AssertionError: assert None is not None
  SearchHit(url='https://example-official.org/rag/001', ..., published_at=None, provider='mock')
```

**全部 24 篇语料的 `published_at` 都是 `None`**——但**没有任何一条报错**。

### 根因链路

1. `isinstance(raw, datetime)` 求值时，Python 要去查全局名字 `datetime`；
2. 该名字**不存在** → 抛 `NameError`；
3. `NameError` 被**上层**的 `try/except Exception` 捕获（那段代码本意是「这个文件解析失败就跳过 + 记 WARN」）；
4. 于是 `published_at` 被当成「解析不出来」→ 走 `return ""` 分支 → 最终 `published_at=None`。

**为什么没被静态检查发现**：

- `ruff` / `mypy` **本该**能报「未定义名」，但这段代码在写的时候用了 `from __future__ import annotations`，
  且 `datetime` / `date` 恰好**在同文件的其他位置被 import 过**（或被 type-only import 覆盖），
  导致检查器认为名字是存在的；
- 更根本的是：**这是运行时动态语义**——`isinstance` 的第二个参数必须是**对象**，但 linter 只能按「名字是否绑定过」判断。

### 为什么这个 bug 特别危险

- **FR-014 的时间衰减完全失效**——可靠性分按 `published_at` 新旧加权，
  日期全丢 → 所有证据都按「最新」算 → 可靠性分集体虚高；
- **不报错**——任何「必须抛异常」的断言都测不到它；
- **影响面是全量**——不是某个边界 case，是**全部 24 篇语料**。

---

## 三、解法与预防

### 3.1 直接修法

```python
from datetime import date, datetime   # ← 补上
```

### 3.2 预防：让「静默降级」变成「响亮降级」

这类「捕获一切异常然后降级」的代码，是**字段静默丢失的最大温床**。
两个具体手法：

**手法 A：捕获时把异常写进结果，不要只丢**

```python
try:
    published_at = _coerce_date(data.get("published_at"))
except Exception as exc:
    _logger.warning("语料 %s 的 published_at 解析失败：%s", doc_id, exc)
    raise            # ← 关键：解析失败不该静默产出空值
```

**手法 B：给「关键字段缺失」加显式断言，而不是靠 try/except 兜着**

```python
if not published_at:
    raise ValueError(f"语料 {doc_id} 缺少 published_at（语料规格要求字段齐全）")
```

> 语料规格明确要求「24 篇字段一律齐全」时，**缺字段就是数据错误**，
> 不该被降级成「空字符串 + 继续跑」——那正是 FR-014 失真的源头。

### 3.3 通用检查清单（写解析层时逐条过）

| 检查项 | 说明 |
|---|---|
| `isinstance` / `issubclass` 的**第二个参数**是名字还是对象？ | 名字 → 必须确保 import 存在 |
| 上层的 `except Exception` 捕获范围 | 是不是把「代码 bug（NameError/TypeError/AttributeError）」也一起吞了？ |
| 关键字段解析失败时的行为 | 降级成空值继续，还是**响亮失败**？ |
| 解析结果有没有**独立断言**？ | 「全部 24 篇都有 `published_at`」这种**批量断言**比逐篇单测更容易抓 |
| linter 是否真能报出来？ | `ruff` 的 F821 只能报「完全没绑定过」的名字，**报不出「在别处绑过但本文件没 import」** |

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 全部语料 `published_at=None`，无报错 | `isinstance(raw, date)` 漏 import → `NameError` 被上层 `except Exception` 吞掉 → 走空串分支 | 补 `from datetime import date, datetime` |
| 静态检查没拦住 | 同文件其他位置绑定了同名对象，linter 误判为已定义 | 加**批量断言**（24 篇全有日期），别只靠逐条单测 |
| 下游指标静默失真 | FR-014 时间衰减拿不到日期 → 可靠性分集体虚高 | 关键字段解析失败改为**响亮失败**（`raise` + 日志），不静默降级 |
| 用例写了 `re.fullmatch` 但没 import | 同样问题，但被 `NameError` 掩盖，ruff 报了 F821 | 补 import；ruff 报告要**逐条清零**，不能只修「看起来相关的」 |

---

## 五、关联资源

- 相关 Agent：深度研究编排Agent（`src/agents/` 落地铁律：错误必留痕）
- 相关脚本：`scripts/校验语料-verify-corpus.py`（语料字段齐全性机检）
- 相关文档：`docs/设计-design/测试计划说明书-test-plan.md` §4.3（假时钟单点注入）
- 关联经验：《Python日志logging模块级初始化不落文件坑》——同属「静默失败比崩溃更难查」

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent Mock 源 `_coerce_date` 漏 import 导致 `published_at` 全量静默丢失；沉淀「捕获一切异常」的降级代码是字段丢失温床、关键字段应响亮失败、批量断言优于逐条单测三条预防手法 |
