# 企业级全功能 E2E 检验七坑

> 创建日期：2026-10-24
> 最后更新：2026-10-24
> 关联模块：通用开发

---

## 一、背景

单元测试全绿不等于产品可用。本轮用浏览器 + 真实数据做全功能 E2E，暴露出 7 个单测完全覆盖不到的问题。结论：**E2E 必须真登录、真上传、真删除、真调用第三方接口，并在结束后清理测试数据**。

---

## 二、核心经验

### 2.1 认证接口必须显式脱敏，不能返回整行用户对象

登录成功把 `password_hash` 一起返回（bcrypt 字符串）是典型的企业级安全缺陷。正确做法：统一 `_public_user()` 白名单投影，只返回 `id/username/role/created_at`，登录与注册两条路径都走它。

### 2.2 删除业务对象必须级联清理「可再生来源」

删除文档只清向量 + 元数据，`data/` 下的源文件还在 → 下次 CLI 批量入库会把已删文档重新扫回来，用户看到「删了又出现」。删除接口要同步 `unlink`，但必须限定在 `data_dir` 内，避免误删外部目录文件。

### 2.3 带路径的接口参数要做 URI 转义，且要知道 source 是绝对路径

`GET /api/docs/{source}/chunks` 里的 `source` 是绝对路径（`D:\...\data\x.md`），直接拼进 URL 会 404。前端/脚本必须 `encodeURIComponent` / `[uri]::EscapeDataString`。排查时先打印真实 source 值，而不是猜文件名。

### 2.4 dev server 的自动重载在工具宿主后台会被杀

`uvicorn --reload` 依赖 WatchFiles，在 Agent 工具宿主里改文件触发重载后，整个后台 job 以 exit -1 消失，浏览器直接 `ERR_CONNECTION_REFUSED`。验证后端改动时应**不带 `--reload`** 启动，改完手动重启。

### 2.5 PowerShell 5 不支持 `Invoke-RestMethod -Form`

文件上传测试改用 `curl.exe -s -X POST -H "Authorization: Bearer $t" -F "file=@path"`，否则报参数不存在。

### 2.6 UI 自动化不要猜组件类名

Element Plus 弹窗不一定是 `.el-dialog`，业务自绘列表也不是 `tbody tr`。先枚举 `[class*=dialog]` / 行容器类，再定位；否则 `evaluate_script` 报 `Cannot read properties of null`，浪费大量轮次。

### 2.7 「测试连接」必须真调一次第三方接口，并去重错误前缀

只校验字段格式无法证明配置可用。实现应真实发起一次 `chat/completions`，404 时自动补 `/v1` 重试并提示规范格式；前端展示错误时先剥掉后端已带的「连接失败：」前缀，避免出现「连接失败：连接失败：…」。

---

## 三、实践示例

```powershell
# 上传测试（PS5 无 -Form）
curl.exe -s -X POST -H "Authorization: Bearer $t" -F "file=@D:\tmp\e2e-doc.md" http://localhost:8000/api/docs

# 带绝对路径的 source 参数
$src = [uri]::EscapeDataString("D:\学习\...\data\e2e-doc.md")
Invoke-RestMethod "http://localhost:8000/api/docs/$src/chunks" -Headers @{Authorization="Bearer $t"}
```

```python
def _public_user(user: dict) -> dict:
    """脱敏用户对象：绝不把 password_hash 返回给客户端。"""
    return {k: user.get(k) for k in ("id", "username", "role", "created_at")}
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 登录响应泄露 `password_hash` | 直接返回 DB 行 | `_public_user` 白名单投影 |
| 删除文档后源文件残留、被重新入库 | 只清向量与元数据 | 删除时在 `data_dir` 范围内 `unlink` 源文件 |
| `/api/docs/{source}/chunks` 404 | source 实为绝对路径，未转义 | 取真实 source + URI 转义 |
| 后端改完接口仍返回旧结构 | 后台 job 未重启；`--reload` 又会被宿主杀掉 | 不带 reload 启动，手动重启验证 |
| PS5 上传测试失败 | `Invoke-RestMethod -Form` 不存在 | 用 `curl.exe -F` |
| 浏览器选择器全落空 | 猜错组件类名 | 先枚举类名再操作 |
| 错误提示重复前缀 | 后端已带前缀，前端又拼一次 | 前端 `replace(/^连接失败：/, '')` |

---

## 五、关联资源

- 相关项目：`d:\学习\企业知识库Agent-knowledge-base-agent`
- 相关文档：`docs/设计-design/详细设计说明书-lld.md`（v1.8.2 本轮实测修复表）
- 相关经验：[智能体配置必须全链路有消费点](./智能体配置必须全链路有消费点-agent-config-runtime-consumption.md)

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-24 | 初始创建（v1.8.2 全功能 E2E 沉淀） |
