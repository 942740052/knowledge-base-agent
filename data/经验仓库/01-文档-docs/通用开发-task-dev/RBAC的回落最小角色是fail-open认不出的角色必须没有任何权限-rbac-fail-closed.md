# RBAC 的「回落最小角色」是 fail-open：认不出的角色必须没有任何权限

> 沉淀日期：2026-10-22
> 适用场景：任何做角色权限判定的系统（Web 后台 / 多租户 / 内部工具）
> 关联模块：认证授权
> 源头：深度研究 Agent · 第三阶段「编排完整」实现期

---

## 一、问题：一句「最小权限原则」写成了越权漏洞

RBAC 判定函数最初这样写：

```python
def _role_of(user: dict) -> str:
    role = user.get("role")
    if isinstance(role, str) and role in ROLES:   # ROLES = ("researcher", "admin")
        return role
    return "researcher"      # ❌ 缺失 / 非法 → 回落 researcher

def has_permission(user, action) -> bool:
    row = PERMISSION_MATRIX.get(action)
    if row is None:
        return False          # 未知 action → 拒绝（这一半是对的）
    return bool(row.get(_role_of(user), False))
```

**看起来很安全**：未知 action 明确拒绝、角色表单一来源、判定是纯函数。
**注释还写着「最小权限原则」**——听起来无懈可击。

但它有个洞：

```python
has_permission({"role": "root"}, "task.create")   # → True ❌
```

一个**被篡改的** `role` 字段（`"root"` / `"Admin"` / `"admin "`），
会**静默拿到 `researcher` 的全部权限**——能建任务、能读自己的任务、能导出报告。

**为什么这是真漏洞**：角色字段来自**客户端可控**的输入时（JWT 里、旧库里、
管理员误操作写入的），「认不出 → 当成最小的那个」意味着**任何拼错的角色
都自动获得一个合法账号的能力**。攻击者不需要提权到 admin，
只要让角色**不被识别**就够了。

---

## 二、正确口径：认不出的角色 = 没有任何权限

RBAC 的第一原则是**默认拒绝（fail-closed）**，不是「默认最小」：

| 场景 | ❌ fail-open（回落 researcher） | ✅ fail-closed（空角色） |
|---|---|---|
| `role` 缺失 | 获得 researcher 全部权限 | **无任何权限** |
| `role="root"`（未定义） | 获得 researcher 全部权限 | **无任何权限** |
| `role="admin "`（带空格） | 获得 researcher 全部权限 | **无任何权限** |
| `role="admin"` | 获得 admin 权限 | 获得 admin 权限 ✅ |

改法只有一行：

```python
def _role_of(user: dict) -> str:
    if not isinstance(user, dict):
        return ""                       # 认不出 → 空串
    role = user.get("role")
    if isinstance(role, str) and role in ROLES:
        return role
    return ""                           # 认不出 → 空串（不是 researcher）
```

`row.get("", False)` 恒为 `False` → **没有任何权限**。

**注意区分两个概念**：
- **「回落 researcher」**——把未知身份**等同于**一个已定义的身份 → **授予了权限** ❌
- **「回落匿名」**——把未知身份**等同于**无身份 → **不授予任何权限** ✅

「最小权限」说的是「在**已识别的**角色里选权限最少的那个」，
不是「识别不出来就当最小的那个」。**这是两个不同的动作。**

---

## 三、配套做法

1. **角色取值单点定义**（`ROLES` 常量）——判定层与数据层共用一份，
   杜绝「数据里出现了表里没有的角色」
2. **判定是纯函数**（`has_permission(user, action) -> bool`），
   「能不能做」与「能对谁做」**分开**：
   数据范围（只能看自己的）由**另一个函数**（`assert_task_access`）管
3. **越权一律返回 404 而不是 403**——403 等于告诉攻击者「这个 id 真的存在」；
   404 + **完全相同的响应体**（连 detail 措辞都一样）才不泄露存在性
4. **门禁要断言「未知角色无权限」**——不然这类回归会静默溜过去

---

## 四、测试怎么写

```python
def test_missing_role_falls_back_to_researcher() -> None:
    """角色缺失 / 非法 → **无任何权限**（fail-closed）。

    ⚠️ 原先「回落 researcher」是 fail-open：被篡改的 role 会静默拿到
    researcher 权限。RBAC 第一原则是默认拒绝：认不出的角色 = 没有任何权限。
    """
    assert has_permission({}, "user.manage") is False
    assert has_permission({}, "task.create") is False
    assert has_permission({"role": "root"}, "task.create") is False
    assert has_permission({"role": "Admin"}, "task.create") is False
    assert has_permission({"role": "admin "}, "task.create") is False
    # 合法角色照常
    assert has_permission({"role": "researcher"}, "task.create") is True
    assert has_permission({"role": "admin"}, "user.manage") is True
```

> ⚠️ **用例名要一起改**：留着「falls_back_to_researcher」这个名字，
> 后来的人会以为「回落 researcher」仍是正确行为——**名字本身就是文档**。

---

## 五、关联沉淀

- 《TypedDict 状态在 Agent 编排里的陷阱》——同一次实现期发现的另一个「看起来对」的错误
- 本项目的《框架规约》§7.4 错误码表 · 《接口设计说明书》§5 端点详表

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 第三阶段，RBAC 的 `_role_of()` 把「缺失/非法角色」回落 `researcher`（注释写「最小权限原则」），被篡改的 role 字段会静默获得 researcher 权限。改为回落空串——认不出的角色没有任何权限 |
