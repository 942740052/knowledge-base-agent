# 纯无状态 JWT 的「吊销全部令牌」要靠版本号而非时间戳

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发

---

## 一、背景

用了 JWT 之后，「**登出**」「**改密**」「**停用用户**」这三件事需要**立即让存量令牌失效**。

但 **JWT 一经签发就收不回来**——它是无状态的，服务端不存「谁持有哪些令牌」。

常见解法是 `revoked_token` 黑名单（存 `jti`），能解决**单个令牌**吊销。
但**「吊销某用户的全部令牌」**做不到——**你无法枚举**他手里有哪些令牌（令牌不在库里）。

于是有了 **token epoch**（时间戳）与 **token version**（整数）两种方案。

---

## 二、核心经验

### 2.1 时间戳方案（epoch）有两个都不可接受的边界

JWT 的 `iat` 是**整秒**时间戳。于是：

| epoch 取值 | 问题 |
|---|---|
| **改密时刻**（当前秒） | **同一秒内**签发的存量令牌 `iat == epoch` →「严格小于」不成立 → **改密不生效**（漏杀） |
| **改密时刻 + 1 秒** | **推进后 1 秒内**新签发的令牌 `iat <= epoch` → **被误杀**（用户刚改完密码立刻登录，登录态莫名其妙失效） |

**两个都错。** 而且它们的错误**依赖时钟精度**——意味着**测试会 flaky**：
同一秒内跑 sometimes 过、sometimes 不过。

### 2.2 正解：**整数版本号**（token version）

在用户表上加一列 `token_version INTEGER`：

```sql
-- user 表
token_version INTEGER NOT NULL DEFAULT 0
```

- **签发时**：把用户当前的 `token_version` 写进令牌载荷（`ver` 声明）；
- **校验时**：令牌的 `ver` **小于**用户当前的 `token_version` → 视为已吊销；
- **改密 / 停用时**：`UPDATE user SET token_version = token_version + 1 WHERE id = ?`。

```python
def verify_token(token, *, secret, db_path=None):
    payload = jwt.decode(token, secret, algorithms=["HS256"])
    if db_path:
        jti = str(payload.get("jti", ""))
        if jti and is_revoked(db_path, jti):
            return None
        current = db.get_token_version(db_path, str(payload.get("sub", "")))
        if current:
            if int(payload.get("ver", 0) or 0) < current:
                return None          # ← 版本号落后 = 存量令牌 = 已吊销
    return payload
```

### 2.3 为什么版本号没有歧义

| 场景 | 时间戳方案 | **版本号方案** |
|---|---|---|
| 改密前签发的令牌 | 边界上可能漏杀 | `ver = 0 < current = 1` → **必杀** |
| 改密后新签发的令牌 | 边界上可能误杀 | `ver = 1 == current = 1` → **必活** |
| 同一秒内改密 + 登录 | **不确定**（flaky） | **确定**（自增即失效，签发即取当前值） |
| 依赖时钟精度 | 是 | **否** |

**核心洞察**：版本号是**单调递增的计数器**，不依赖任何外部时钟——
「自增」与「取当前值」两个操作**天然不重叠**。

### 2.4 两个必须配套的设计

1. **签发时必须实时读库取版本号**，不能信调用方传进来的 `user` dict：
   ```python
   version = db.get_token_version(db_path, sub) if db_path else user.get("token_version", 0)
   ```
   否则调用方传了**旧 dict** → 签出**已失效的版本号** → 用户刚登录就被踢。

2. **版本号自增 ≠ 吊销单个令牌**——两套机制**互补**：
   - `revoked_token` 黑名单 → 吊销**单个** `jti`（登出）
   - `token_version` 自增 → 吊销**该用户全部存量**（改密 / 停用）

---

## 三、实践示例

```sql
-- 建表
CREATE TABLE IF NOT EXISTS revoked_token (
    jti        TEXT    PRIMARY KEY,
    user_id    TEXT    NOT NULL DEFAULT '',
    reason     TEXT    NOT NULL DEFAULT '',
    expires_at TEXT    NOT NULL,
    revoked_at TEXT    NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_revoked_token_jti ON revoked_token(jti);
```

```python
def bump_token_version(db_path: str, user_id: str) -> int:
    """自增令牌版本号 = 吊销该用户全部存量令牌。"""
    with _connect(db_path) as conn, conn:
        conn.execute('UPDATE "user" SET token_version = token_version + 1 WHERE id = ?',
                     (user_id,))
        row = conn.execute('SELECT token_version FROM "user" WHERE id = ?', (user_id,)).fetchone()
        return int(row["token_version"] or 0)
```

⚠️ **别忘了旧库的迁移**：`CREATE TABLE IF NOT EXISTS` 对**已存在的表不会补新列**！
必须有一步幂等的 `ALTER TABLE ADD COLUMN`（先查 `PRAGMA table_info` 再决定加不加）。

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 改密后令牌**仍然有效** | epoch 用整秒 → 同秒签发的令牌 `iat == epoch` → 严格小于不成立 | 改用**整数版本号**（无时钟依赖） |
| 改密后**新令牌立刻失效** | epoch 取「+1 秒」→ 1 秒内新签发的被误杀 | 同上 |
| 测试**时好时坏**（flaky） | 行为依赖「是否同一秒」 | 同上——版本号让行为**确定** |
| 旧库缺 `token_version` 列 → `no such column` | `CREATE TABLE IF NOT EXISTS` 不补列 | 加**幂等迁移**（`PRAGMA table_info` + `ALTER TABLE ADD COLUMN`） |
| 签出的令牌**版本号是旧的** | 用了调用方传入的 `user` dict（可能已过期） | 签发时**实时读库**取版本号 |

---

## 五、关联资源

- 相关经验：《FastAPI 返回 dict 会丢弃 set-cookie》
- 相关经验：《防御机制存在不等于生效——校验点必须改变行为》
- 相关文档：本项目 `src/db.py`（`bump_token_version`）· `src/auth/service.py`（`verify_token`）

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建 |
