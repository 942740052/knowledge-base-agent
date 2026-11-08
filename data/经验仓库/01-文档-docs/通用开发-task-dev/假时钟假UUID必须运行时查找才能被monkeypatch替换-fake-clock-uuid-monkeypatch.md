# 假时钟 / 假 UUID 必须「运行时查找」才能被 monkeypatch 替换

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发
> 源头：深度研究 Agent · `src/db.py` 的时间戳与 ID 生成

---

## 一、背景

离线可测（FR-043）要求：**无密钥、无网络时全链路可跑通且结果一致**。
要做到「结果一致」，必须能把**时间**和**随机 ID**固定住。

测试计划 §4.3 / §4.4 规定了两个**注入单点**：

- 假时钟：`monkeypatch.setattr("src.utils.text.now_iso", lambda: "2026-10-21T22:30:00+08:00")`
- 假 UUID：`monkeypatch.setattr("src.utils.hashing.new_uuid", lambda: "00000000-0000-4000-8000-000000000001")`

**「单点」的意思是：改这一处，全项目所有用到时间/ID 的地方都跟着变。**

---

## 二、坑：`from X import f` 绑定了函数对象，monkeypatch 改不动

### 错误写法

```python
# src/db.py
from src.utils.text import now_iso          # ❌ 绑定了函数对象
from src.utils.hashing import new_uuid      # ❌ 绑定了函数对象

def create_task(...):
    created_at = now_iso()                 # ❌ 调的是「绑定时那个对象」
    task_id = new_uuid()
```

测试里：

```python
monkeypatch.setattr("src.utils.text.now_iso", lambda: "2026-10-21T22:30:00+08:00")
# → db 模块里的 now_iso 仍然指向旧函数 ❌
```

**为什么**：`from X import f` 在**导入时**把 `f` 的**函数对象**复制到当前模块的命名空间。
之后 monkeypatch 改的是 `src.utils.text` 模块的属性，**`src.db` 里的那个副本不受影响**。

### 正确写法：运行时查找

```python
# src/db.py
from src.utils import text as _utils_text
from src.utils import hashing as _utils_hashing

def create_task(...):
    created_at = _utils_text.now_iso()     # ✅ 每次调用都去模块上取
    task_id = _utils_hashing.new_uuid()     # ✅
```

或者用 `import` + 全名调用：

```python
import src.utils.text
src.utils.text.now_iso()                   # ✅
```

> **注意**：`import src.utils.text` 后写 `src.utils.text.now_iso()` 与
> `from src.utils import text` 后写 `text.now_iso()` **效果相同**——
> 关键都在于**「属性访问」发生在调用时**，而不是「对象绑定」发生在导入时。

---

## 三、连带的第二个坑：`from X import f` 还会**骗过 monkeypatch 的存在性检查**

Python 3.10+ 的 `monkeypatch.setattr` 带 `raising=True` 时，
如果目标路径**不存在**会抛 `AttributeError`。
但**如果**目标存在、只是「当前模块没用到它」，
`monkeypatch.setattr` **照样成功**——**测试不报错，但注入完全无效**。

**后果**：测试「绿灯」了，但断言时间戳时如果只断言「是个合法 ISO 串」，
就**根本测不出注入没生效**。

### 对策：断言要**精确等于**注入值

```python
# ❌ 弱断言：注入无效也能过
assert isinstance(task["created_at"], str)

# ✅ 强断言：注入无效必挂
assert task["created_at"] == "2026-10-21T22:30:00+08:00"
```

**凡是假时钟/假 UUID 的用例，一律用「精确等于」而不是「格式正确」。**

---

## 四、第三个坑：UUID 的 version 位

种子派生的 UUID（如 `uuid.UUID(hashlib.md5(seed).hexdigest())`）
**version 位不一定是 4**——实测出现过 `ae2adb55-5a93-5f38-...`（**version=5**）。

而本项目的契约要求 **ID 一律 UUID4**（`uuid.UUID(v).version == 4`），
于是「派生的确定性 UUID」被契约校验器**拒绝**。

### 解法：派生后强制修正 version 与 variant

```python
def new_uuid(*, seed: str | None = None) -> str:
    if seed is None:
        return str(uuid.uuid4())
    raw = uuid.UUID(bytes=hashlib.md5(seed.encode("utf-8")).digest())
    # 强制 version = 4
    forced = uuid.UUID(int=(raw.int & ~(0xF000 << 64)) | (0x4000 << 64))
    # 强制 variant = RFC_4122
    if forced.variant != uuid.RFC_4122:
        forced = uuid.UUID(int=forced.int | (0x8000 << 64))
    return str(forced)
```

> **要点**：**确定性**与**格式合规**是两个正交的要求。
> 派生出确定性很容易，但别忘了它还得**满足契约里的格式约束**。

---

## 五、通用检查清单

| 检查项 | 判据 |
|---|---|
| 跨模块调用某个可替换的函数 | 用 `模块.函数()` **运行时查找**，不用 `from 模块 import 函数` |
| 假时钟/假 UUID 的断言 | **精确等于**注入值，不用「格式正确」 |
| 派生 ID 是否满足契约 | `uuid.UUID(s).version == 4` **且** `variant == RFC_4122` |
| 注入是否真的生效 | 跑一次断言精确值的用例——**不能只看 monkeypatch 不报错** |
| 有没有「时间黑洞」 | 全仓搜 `datetime.now(` / `time.time()`——**必须全部走注入单点** |

> 最后一条尤其重要：`datetime.now()` 这种**直接调用**是假时钟的天然敌人——
> 它不经过任何模块属性，monkeypatch 永远够不着。
> 本项目的做法是：**全仓禁止直接调 `datetime.now()`，一律走 `now_iso()` 单点**。

---

## 六、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| monkeypatch 成功但不生效 | `from X import f` 绑定了函数对象副本 | 改用 `模块.f()` 运行时查找 |
| 断言太弱，注入无效也绿灯 | 只断言「是字符串」 | 改断言「精确等于注入值」 |
| 种子派生 UUID 被契约拒绝 | version 位不是 4 | 派生后强制置 version=4 + RFC_4122 variant |
| 落库时间戳不受控 | 某处直接调 `datetime.now()` | 全仓禁用直接调用，统一走 `now_iso()` 单点 |

---

## 七、关联资源

- 相关 Agent：深度研究编排Agent
- 相关脚本：`scripts/校验G1地基门禁-check-g1-gate.py`（G1 门禁机检）
- 相关文档：`docs/设计-design/测试计划说明书-test-plan.md` §4.3 / §4.4 / §4.5
- 关联经验：《Python日志logging模块级初始化不落文件坑》——同属「单点注入/单点初始化」主题
- 关联经验：《isinstance守卫漏import导致字段静默丢失》——同属「静默失败比崩溃更难查」

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 地基层实现时发现 `from X import f` 使 monkeypatch 注入失效；沉淀「运行时查找」「精确等于断言」「派生 UUID 需强制 version=4」「全仓禁用 `datetime.now()` 直调」四条规则 |
