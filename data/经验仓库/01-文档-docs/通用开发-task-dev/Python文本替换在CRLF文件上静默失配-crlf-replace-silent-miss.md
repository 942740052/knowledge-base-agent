# Python 文本替换在 CRLF 文件上静默失配——「改了但没改」

> 分类：通用开发 · 标签：Python / 文本处理 / CRLF / 静默失败
> 适用：用脚本批量改代码或文档（`str.replace` / 正则 / 行匹配）
> 记录日期：2026-10-24

---

## 一句话

**Python 的 `str.replace` 找不到目标时不会报错，只返回原字符串。**
在 CRLF（Windows 换行）文件上，任何跨行的匹配串只要用了 `\n`，就会**全部静默失配**——
你以为改了，验证也"看起来"改了，其实一个字没动。

---

## 现场

给 `tests/test_api.py` 的 `expected` 集合插入一行新端点：

```python
t = p.read_text(encoding="utf-8")
old = '          ("POST", "/api/tasks"),\n'          # ← 用了 \n
new = '          ("POST", "/api/tasks/clarify"),\n' + old
t = t.replace(old, new, 1)                          # ← 没命中，返回原串
p.write_text(t, encoding="utf-8")
print("OK 已插入")                                   # ← 谎报成功
```

跑测试：

```
E   Extra items in the left set:
E   ('POST', '/api/tasks/clarify')
```

**代码里确实没有那行**，但脚本打印了 "OK"。

### 根因

`read_text(encoding="utf-8")` **不做换行归一化**（`newline` 参数默认 `None` → 保留原样）。
文件在 Windows 上是 `\r\n`，所以内存中的字符串是：

```
'          ("POST", "/api/tasks"),\r\n'
```

而我找的是 `'... ),\n'` —— **`\r` 没被匹配**，`replace` 原地返回。

`replace` 的语义是「匹配不到就返回原串」，**没有任何异常**。

---

## 我的第二层错误：验证方式也没抓到

第一版脚本我写了 `assert old in t` 吗？——**没有**。只 `print("OK")`。

而后来我确实检查了（`if "/api/tasks/clarify" in t: print("SKIP 已存在")`），结果更糟：
**文件里别处（我的 clarify 测试用例）本来就有这个字符串**，于是脚本判定"已存在"直接跳过，
我在两个错误结论之间来回跳了三轮。

> **教训**：检查"改动是否生效"必须检查**改动所在的上下文**，
> 而不是检查"全文里出现过这个字符串"。

---

## 三种正确姿势

### ① 读的时候统一换行（最省事）

```python
from pathlib import Path

raw = p.read_text(encoding="utf-8")
nl = "\r\n" if "\r\n" in raw else "\n"
lines = raw.split(nl)
# …按行处理…
p.write_text(nl.join(lines), encoding="utf-8")
```

**按行操作天然免疫换行符问题**，还能精确控制插入位置。

### ② 显式声明换行处理

```python
text = p.read_text(encoding="utf-8", newline="")   # 保留原样（明确表示"我知道有 \r"）
# 或
text = p.read_text(encoding="utf-8").replace("\r\n", "\n")   # 归一化后再处理
```

用 `newline=""` 时，写回也得对应：`p.write_text(text, encoding="utf-8", newline="")`。

### ③ 不跨行匹配

只匹配**单行片段**（不含 `\n`）：

```python
old = '("POST", "/api/tasks"),'        # ← 不含换行，CRLF/LF 都能命中
```

---

## 必须加的两道保险

### 保险一：`assert old in text` —— 失配即炸

```python
assert old in text, f"锚点未找到：{old[:60]!r}"
text = text.replace(old, new, 1)
```

没有这一步，`replace` 就是个**沉默的 no-op**。
批量改 20 个文件时，你可能"成功"改了 6 个，剩下 14 个静默跳过。

### 保险二：改完立刻做**上下文断言**

```python
# ❌ 弱断言：全文出现过就算成功
assert "clarify" in text

# ✅ 强断言：改动落在预期位置
idx = text.index("expected = {")
assert '"/api/tasks/clarify"' in text[idx:idx + 900], "插入位置不对"
```

更彻底的验证是**跑一遍真正的检查器**（pytest / 构建 / 门禁）——
本次就是 pytest 的集合断言把问题挖出来的。

---

## 同类陷阱速查

| 陷阱 | 表现 | 修法 |
|---|---|---|
| CRLF vs `\n` 跨行匹配 | `replace` 静默 no-op | 按行处理 / `newline=""` / 只匹配单行 |
| 全文存在性检查当验证 | 「已存在」误判（别处有同名串） | 检查**上下文窗口**内是否存在 |
| `replace` 全量替换意外波及 | 同名片段在多处被改 | 传 `count=1` + 断言只改一处 |
| `re.sub` 的 `.` 不匹配换行 | 多行正则匹配不到 | `re.S` / `re.DOTALL` |
| BOM 前缀（`utf-8-sig`） | 首行锚点匹配不上 | 读取用 `utf-8-sig`，写回统一不带 BOM |
| 写回丢失末尾换行 | 后续 `git diff` 噪音 / 拼接错位 | 统一 `text.rstrip("\n") + "\n"` |
| 中文文件编码错配 | 写入后成乱码 / 写成问号 | 显式 `encoding="utf-8"`，PowerShell 侧配 `PYTHONIOENCODING` |

---

## 一条更硬的原则

> **脚本改文件时，"改了"必须由检查器证明，而不是由脚本自己宣布。**

脚本的 `print("OK")` 只能证明它执行到了那一行，**不能证明文件真的变了**。
三种可接受的"证明"：

1. `assert old in text`（改动前，锚点存在）；
2. 重新读回文件做**上下文断言**（改动后，落在预期位置）；
3. **跑真实检查器**（pytest / 构建 / 门禁脚本）——最强，也最容易漏。

本次三个都用上了才收口：锚点断言 + 读回定位 + pytest 集合比对。

---

## 附：本次最终可复用片段

```python
def patch_lines(path: Path, repl: dict[str, str]) -> int:
    """按整行替换（CRLF 安全）；返回命中行数。"""
    raw = path.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.split(nl)
    hit = 0
    for i, line in enumerate(lines):
        if line in repl:
            lines[i] = repl[line]
            hit += 1
    if hit != len(repl):
        missing = [k for k in repl if k not in lines]
        raise SystemExit(f"{path.name}: 未命中 {len(repl) - hit} 处：{missing}")
    path.write_text(nl.join(lines), encoding="utf-8")
    return hit
```

关键是最后那个 **`raise SystemExit`**：失配必须炸，不能"尽量改"。

---

## 相关

- 《门禁脚本会抓到自己写的代码》——本次的最终证明正是 pytest 集合断言
- 《Python 批量写前端文件的转义陷阱》——同一家族：脚本写文件时的转义/换行问题
