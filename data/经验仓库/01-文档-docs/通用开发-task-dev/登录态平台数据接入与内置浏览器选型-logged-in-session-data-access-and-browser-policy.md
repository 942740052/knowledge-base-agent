# 登录态平台数据接入与内置浏览器选型

> 创建日期：2026-10-17
> 最后更新：2026-10-17
> 关联模块：通用开发

---

## 一、背景

在做「Token Plan 余量看板」时，需要把多家 AI 平台（Codex / MiniMax / 火山方舟 / Kimi / 超算互联网 SCNet 等）的**真实额度余量**接入自建看板。这类平台的用量接口几乎都是**登录态鉴权**（Cookie 会话或 OAuth），不是 API Key，于是连续踩了两类坑：

1. **浏览器 Agent 拿不到 HttpOnly Cookie**：会话 Cookie 对 `document.cookie` 不可见，Agent 的浏览器工具也读不到明文。
2. **让 Agent 操作 UI 粘贴长文本不可靠**：把 cURL 粘进抽屉里的文本框，两次都失败（按钮坐标超出可视视口、文本框实际未写入）。

上述两点导致「自动导入」失败，最终沉淀出一套可靠做法，并确定了浏览器工具的选用原则。

---

## 二、核心经验

### 2.1 浏览器工具选型：内置优先，不启用外部浏览器

- **默认一律使用内置浏览器**（内置浏览器自动化 / `browser_use` 子 Agent）。
- **不启用外部浏览器**（Chrome DevTools MCP、外部 Chrome 实例），除非用户明确提出。
- 原因：内置浏览器与当前会话共享上下文，用户可**就地接手登录**；外部浏览器需要额外拉起实例与调试端口，登录态还要单独维护，协作成本高、易出错。
- 需要用户登录时，正确做法是让 Agent 调用「移交浏览器控制权」把浏览器交给用户，登录完成后再交还，而不是换用外部浏览器。

### 2.2 登录态平台取数：走「页面同源请求」，不要尝试导出 Cookie

**核心准则：不要在浏览器之外复刻登录态，而是在已登录页面自己的上下文里取数。**

- 在已登录页面的同源上下文发起接口请求 → **Cookie 由浏览器自动携带**，完全不需要拿到 Cookie 值。
- 拿到接口返回的 JSON 后，通过「**payload 导入**」通道交给后端自己的解析器入库。
- 后端为此提供一个只接收数据的端点，例如：
  `POST /api/import-payload  body: { source, label, payload }`
  服务端把它注册成一个「**快照账号**」：刷新时直接归一化本地已存 JSON，**不发网络请求、不需要任何凭证**。
- 安全收益：脱敏视图（账号列表接口）只返回来源/主机/备注，**绝不回显 payload、curl、cookie、authorization**。

### 2.3 反面教训：不要试图把 Cookie 塞进 Agent 构造的 cURL

- 让 Agent「自己拼一个带 Cookie 的 cURL」必然失败：它读不到 HttpOnly 值，会塞占位符（实测塞了 `<已省略>`，5 个字符、含中文），请求必然 401，还容易被误判成「代码有 bug」。
- 判断信号：导入接口返回成功、但记录变成「授权异常」，且请求头值长度明显不对（如 Cookie 只有 5 个字符）→ 基本就是占位符。

---

## 三、实践示例

### 3.1 后端：新增 payload 快照通道（Python 标准库）

```python
def add_payload(self, source: str, label: str, payload) -> dict:
    """注册「手动快照」账号：保存接口返回 JSON，刷新时直接归一化，无需 Cookie。"""
    if source not in NORMALIZERS:                 # 来源必须是已实现的解析器
        raise ValueError(f"不支持的来源：{source or '（空）'}")
    aid = f"{source}_{int(time.time()*1000) % 10**10}_snap"
    with self.lock:
        self._accounts[aid] = {
            "id": aid, "source": source, "label": label.strip(), "payload": payload,
            "host": "（手动导入）", "method": "SNAPSHOT",
            "createdAt": iso(now_cst()), "updatedAt": iso(now_cst()),
        }
        self._persist()
    return {...}
```

数据源在遍历账号时优先消费快照：

```python
for acc in accounts:
    if acc.get("payload") is not None:            # 快照账号：零网络、零凭证
        items = normalize_payload(acc["source"], acc["payload"])
        records += build_records(acc["id"], acc["source"], label, items)
        continue
    parsed = parse_curl(acc["curl"])              # 常规账号：白名单校验后重放
    ...
```

### 3.2 让内置浏览器在页面上下文取数（交给 Agent 的指令要点）

不要向子 Agent 内嵌 JS 代码块，而是**描述目标**，由它自选工具：

> 「你现在在这个平台已登录的页面上。请在**当前页面上下文**里请求 `<接口路径>` 拿到返回 JSON（同源请求会自动带 Cookie，不需要导出 Cookie），把 JSON **原文完整**贴回来，不要改写、不要省略字段、不要把 Cookie 或令牌贴出来。」

拿到 JSON 后，再由控制侧调用 `POST /api/import-payload` 入库，全程凭证不出浏览器。

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| Agent 拿不到会话 Cookie | 会话 Cookie 是 HttpOnly，JS 与浏览器工具均不可见 | 改为在**已登录页面的同源上下文**请求接口，Cookie 由浏览器自动携带 |
| Agent 构造的 cURL 请求 401 | Agent 用占位符（`<已省略>`）顶替了 Cookie 值 | 禁止让 Agent 拼凭据；改用 payload 导入通道；发现「头值长度异常」即可判定为占位符 |
| Agent 在抽屉/弹层里粘贴长文本失败 | 目标元素可滚动、超出可视视口，点击坐标失效 | 不依赖 UI 粘贴：改由控制侧直接调用后端导入接口（同源或本地直连） |
| 接口返回 200 但记录显示「授权异常」 | HTTP 200 + 业务错误码（如 `code:"401"`），或请求头非 latin-1 触发 `UnicodeEncodeError` | ① 识别业务错误码（尤其**字符串码**）；② 请求头按 RFC 7230 需 latin-1 可编码，非 ASCII 值按 UTF-8 字节透传 |
| 卡片显示「异常」且不显示数字 | 平台状态词表不是 `active`（如 SCNet 用 `enable`/`disable`） | 建立状态映射表：`enable/enabled/active/valid/effective/in_effect` → 正常；`expired/disable/disabled/invalid/inactive` → 已过期 |
| 算不出余量 | 接口只给了「总额」和「已用」，**没有剩余字段** | 由 `总额 − 已用` 推导，并与页面显示数值交叉核对（本项目实测 60000−1150.09=58849.91，与页面一致） |
| 金额解析失败 | 接口把数值格式化成带千分位逗号的字符串（如 `"58,849.91"`） | 数值解析器同时支持数字与字符串，且按 `^\\d{1,3}(,\\d{3})+(\\.\\d+)?$` 形态剥掉千分位逗号 |

---

## 五、关联资源

- 相关脚本：`03-脚本-scripts\py\`（数值/契约解析类工具可复用）
- 相关文档：`01-文档-docs\通用开发-task-dev\管理后台重构方法论-admin-refactor-playbook.md`
- 项目实证：Token Plan 余量看板（`g:\open\tokenplan余量看板`），含 `DataSource` 适配器层、`CredentialStore`/`ResultCache`/`HistoryStore`、47 项自动化测试

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-17 | 初始创建：沉淀浏览器选型偏好 + 登录态平台取数的 payload 通道与踩坑记录 |
