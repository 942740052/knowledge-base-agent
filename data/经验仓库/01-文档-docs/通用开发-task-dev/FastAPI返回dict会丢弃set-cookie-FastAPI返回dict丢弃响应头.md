# FastAPI 返回 dict 会丢弃 set_cookie——Cookie 写不进去的隐性陷阱

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发

---

## 一、背景

FastAPI 端点里同时做了两件事：**返回业务数据** + **写响应头（Cookie）**：

```python
@router.post("/login")
def login(payload: dict, response: Response):
    token = issue_token(...)
    response.set_cookie("dr_token", token, httponly=True, ...)
    return {"user": user, "token": token}      # ← 这里
```

**Cookie 写不进去。** 响应里 `set-cookie` 头**完全不存在**。

而且：单测全绿、代码看着完全正确、**没有任何报错**。
它只是「安静地不生效」——直到某天有人发现「Cookie 兜底通道根本没建立」。

---

## 二、核心经验

### 2.1 根因：`return {...}` 时 FastAPI **重建响应**

FastAPI 的行为分两种：

| 端点返回 | FastAPI 做什么 | `response.set_cookie()` 是否生效 |
|---|---|---|
| 返回 **dict / Pydantic 模型** | **新建**一个 `JSONResponse` | ❌ **被丢弃** |
| 返回 **`Response` / `JSONResponse` 对象** | 直接用你返回的那个 | ✅ 生效 |
| `response: Response` 参数**且**返回 `Response` 子类 | 用你返回的 | ✅ 生效 |

也就是说：注入的 `response: Response` 参数**只在你把它当返回值用时才有效**。
返回 dict 时，FastAPI 认为「这个端点返回 JSON」，于是**自己造了一个新响应**——
你之前在 `response` 上设的头，全部丢失。

### 2.2 修法：显式构造 `JSONResponse`

```python
from fastapi.responses import JSONResponse

@router.post("/login")
def login(payload: dict) -> JSONResponse:
    token = issue_token(...)
    result = JSONResponse(content={"user": user, "token": token})
    result.set_cookie("dr_token", token, httponly=True, samesite="lax", path="/")
    return result
```

⚠️ 注意：此时**不再需要** `response: Response` 参数（留着也没用，但会误导后来人以为它生效）。

### 2.3 自检方法：断言响应头，**别只断言 body**

```python
def test_login_sets_cookie(client):
    r = client.post("/api/auth/login", json={"username": "u", "password": "p"})
    assert r.status_code == 200
    assert "dr_token=" in (r.headers.get("set-cookie") or "")   # ★ 关键断言
```

只断言 `r.json()["token"]` 存在的话，**这个 bug 永远测不出来**——
因为 body 是对的，丢的只是头。

---

## 三、实践示例

```python
# ❌ 反例：Cookie 静默丢失
@router.post("/login")
def login(payload: dict, response: Response) -> dict:
    response.set_cookie(COOKIE, token, httponly=True)
    return {"token": token}

# ✅ 正例：显式 JSONResponse
@router.post("/login")
def login(payload: dict) -> JSONResponse:
    result = JSONResponse(content={"token": token})
    result.set_cookie(COOKIE, token, httponly=True, samesite="lax", path="/")
    return result
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| `set-cookie` 响应头**不存在**，但无任何报错 | 端点返回 dict → FastAPI 重建响应 → 头被丢弃 | 显式返回 `JSONResponse` 并在其上 `set_cookie` |
| 单测全绿却测不出来 | 只断言了 body，没断言响应头 | **补一条断言 `set-cookie` 的用例** |
| 误以为「注入 `response` 参数就能设头」 | FastAPI 在返回 dict 时会**另造**响应 | 记住两条路径：**返回 dict = 头丢失**；**返回 Response = 头生效** |

---

## 五、关联资源

- 相关经验：《文档写了启动命令不代表跑得起来》
- 相关经验：《纯无状态 JWT 的吊销要靠版本号而非时间戳》
- 相关文档：本项目 `src/api/routers/auth.py`（登录 / 注册端点）

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建 |
