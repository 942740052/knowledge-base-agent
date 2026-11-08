# Obsidian CLI连接测试与配置

> 创建日期：2026-10-16
> 最后更新：2026-10-16
> 关联模块：[通用开发]

---

## 一、背景

通过 codex-obsidian 插件操作 Obsidian 知识库前，需先验证官方桌面 CLI 是否可用。本机（Windows 10 / Obsidian 1.14.4）首次测试时 CLI 未启用、命令未注册 PATH，经历多轮排查后打通连接。记录配置步骤与排查路径，供后续复用。

---

## 二、核心经验

### 2.1 连接测试三步走

1. **探测命令**：`obsidian version`，失败则说明命令未注册或 CLI 未启用。
2. **绕过 PATH 直测**：用完整路径 `& "D:\Program Files\Obsidian\Obsidian.exe" version`，可区分「CLI 未启用」与「PATH 未注册」两类问题。
3. **只读验证**：`obsidian folders` 列出 vault 结构，确认 CLI 真正连上知识库。

### 2.2 CLI 启用开关位置

Obsidian 桌面端 **Settings → General → Advanced → Command line interface**，开启后 `obsidian` 命令才会注册到系统 PATH。

### 2.3 shell 环境 PATH 缓存

新开的 cmd 能识别 `obsidian`，但已存在的 shell 进程仍持有旧 PATH，需手动刷新：

```powershell
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
```

---

## 三、实践示例

```powershell
# 刷新 PATH 后测试
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
obsidian version      # → 1.14.4 (installer 1.14.4)
obsidian folders      # → 列出 vault 根目录及子文件夹
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| `obsidian` 命令无法识别 | CLI 未开启，PATH 未注册 | 在 Settings → General → Advanced 开启 Command line interface |
| 新 cmd 可用但当前 shell 不可用 | shell 进程缓存旧 PATH | 手动刷新 `$env:Path` 环境变量 |
| `创建经验文档-create-experience.ps1` 报中文乱码解析错误 | 脚本为无 BOM UTF-8，PowerShell 5 按 GBK 读取 | 用 `Get-Content -Encoding UTF8` 读取后经 `[scriptblock]::Create` 执行 |
| 生成文件名英文部分含中文 | 脚本 `-replace '[^\w]'` 对中文按 `\w` 保留 | 创建后手动按「中文-英文」规范重命名 |

---

## 五、关联资源

- 相关 Agent：无
- 相关脚本：`05-工具-tools/创建经验文档-create-experience.ps1`
- 相关文档：无

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-16 | 初始创建（连接测试通过：version + folders 均成功） |
