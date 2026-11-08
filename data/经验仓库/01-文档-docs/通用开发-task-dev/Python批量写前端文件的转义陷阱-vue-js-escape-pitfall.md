# 用 Python 批量写 `.vue` / `.js` 文件：`\r` `\n` `\t` 会被吃掉

> 沉淀于 2026-10-24 · 来源：深度研究 Agent（ADR-017）· 分类：通用开发 / 工具坑

## 现象

用 Python 脚本一次性生成 10 个 Vue SFC，随后 `npm run build` 报：

```
[vite:vue] ... Error parsing JavaScript expression: Invalid regular expression: missing /
```

定位到 `ReportBody.vue` 第 46 行——本应是：

```js
md.split(/\r?\n/)
```

实际落盘成了两行：

```js
md.split(/
?/
)
```

## 根因

Python 的**普通三引号字符串**会解释转义序列：

```python
content = """... split(/\r?\n/) ..."""    # \r → 真实回车, \n → 真实换行
```

于是源码里的**字面量反斜杠 + r + 问号**变成了**一个 CR 字符 + 一个 LF 字符**，
JavaScript 正则被物理换行截断 → 解析到 `/` 后发现换行 → 语法错误。

同类受害者：

| 源码里想写 | Python 普通字符串实际写入 | 后果 |
|---|---|---|
| `\n`（正则/字符串里的转义） | 真实换行 | 语法错误 / 逻辑改变 |
| `\t`（缩进字符转义） | 真实制表符 | 制表符混进代码 |
| `\r?\n` | CR + LF + 换行 | 正则被截断 |
| `\\` | 单个 `\` | 路径 / 正则被改写 |

## 正确做法

### ① 生成代码一律用 raw string

```python
content = r"""<script setup>
const lines = md.split(/\r?\n/)
</script>"""
```

`r"""..."""` 不解释转义，`\r` `\n` `\t` 原样保留。

### ② raw string 也有边界：正文里出现三引号会提前终止

本次就踩到了二次坑：经验文档里要引用上面那段 `content = """..."""` 作为示例，
而外层本身就是 `r"""..."""` —— 内层的 `"""` **直接终止了外层字符串**，
Python 报 `SyntaxError: invalid syntax`，指向的正是那行示例代码。

**规避**：外层定界符与内层要用的引号**错开**。

```python
# ❌ 外层 r""" 与正文里的 """ 冲突
doc = r"""示例：content = """...""" 到此为止"""

# ✅ 外层改用 r''' ，正文里可以自由写 """
doc = r'''示例：content = """...""" 到此为止'''
```

### ③ 必须做正则替换时，注意替换串也吃转义

`re.sub` 的**替换串**同样解释转义：

```python
# ❌ 想插入字面量 \r\n，实际插入的是真实换行
text = re.sub(r"X", "\\r\\n", text)

# ✅ 明确转义：替换串里要写四层反斜杠才能得到字面量 \r\n
text = re.sub(r"X", "\\\\r\\\\n", text)
```

**更好的办法**：不用正则替换拼代码。要么 `str.replace` 传 raw string，
要么从模板文件 `read_text()` 后做替换（两端都是纯文本，没有转义层）。

### ④ 落盘后立刻做「语法可信」校验

```powershell
# 前端：构建是唯一能发现 SFC 解析错误的手段
cd frontend; npm run build

# Python：字节编译能发现字符串/缩进级错误
.venv\Scripts\python.exe -m py_compile src\*.py
```

## 判据

> **凡是用脚本「生成代码」，一律 raw string；落盘后必须跑一次真正的编译器/构建器。**
> 静态正则检查（比如查有没有 `v-html`）查不出「正则被换行截断」这类问题——只有构建能查出来。

## 检查清单

- [ ] 生成代码的 Python 字符串用 `r"""..."""`，且正文里不出现同样的三引号
- [ ] 需要同时在正文里演示三引号时，外层改用 `r'''...'''` 错开
- [ ] 生成后跑 `npm run build`（前端）/ `py_compile`（后端）
- [ ] 抽查一段含 `\` 的代码，确认落盘后仍是单行
- [ ] `.vue` 文件按 `encoding="utf-8"` 写（**不要** `utf-8-sig`，BOM 会进模板首行）
