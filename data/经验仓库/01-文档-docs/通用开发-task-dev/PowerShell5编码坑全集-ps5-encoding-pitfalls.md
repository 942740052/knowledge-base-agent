# PowerShell 5.1 编码坑全集（管道 BOM / 输出编码 / 配置文件 BOM / Python stdout GBK）

> 沉淀时间：2026-10-20
> 适用：Windows PowerShell 5.1（`$PSVersionTable.PSVersion.Major -eq 5`；PowerShell 7 默认 UTF-8 无 BOM，以下坑多数不存在）
> 源头：企业知识库 Agent（毕设）v0.4.5 开发实跑，三坑全在真实链路复现

---

## 核心认知：PowerShell 5.1 的「编码」分三个层面，各炸各的

| 层面 | 默认行为 | 炸点 |
|---|---|---|
| **读取文件**（Get-Content） | 无 BOM 文件按 ANSI/GBK 读 | 中文脚本/数据被读成乱码 |
| **写文件**（Set-Content / Out-File） | `-Encoding UTF8` **必带 BOM** | `json.load(utf-8)`、无 BOM 校验的解析器直接报错 |
| **管道传给子进程**（a | python） | `$OutputEncoding` 决定（默认 ASCII） | 中文管道输入变 `????` 或带 BOM 头字符 |

## 坑一：中文管道输入（CLI 交互测试）

`"问题" | python cli.py` 中文变问号 / 首字符多出 `\ufeff`。

```powershell
$env:PYTHONIOENCODING = 'utf-8'                                   # 子进程侧 stdin/stdout 编码
$OutputEncoding = New-Object System.Text.UTF8Encoding $false       # 管道写出侧：UTF-8 无 BOM
```

> 两条都要设。前者管 python 怎么读，后者管 PowerShell 怎么写。`[Console]::OutputEncoding` 只影响控制台显示，不影响管道。

长输入用文件中转更稳：`Set-Content in.txt` 写文件（注意坑二），再 `Get-Content in.txt | python cli.py`。

## 坑二：Set-Content -Encoding UTF8 必写 BOM

PowerShell 5.1 的 `UTF8` = **UTF-8 with BOM**（无 `utf8NoBOM` 选项，7 才有）。后果：

- `json.load(open(path, encoding="utf-8"))` → `JSONDecodeError: Unexpected UTF-8 BOM`
- 部分严格解析器（yaml、某些 CSV 消费方）同样炸

**修复（Python 侧，推荐）**：读配置统一 `encoding="utf-8-sig"`——带不带 BOM 都能读，一处修改永久免疫：

```python
with open(path, "r", encoding="utf-8-sig") as f:   # BOM 有无通吃
    overrides = json.load(f)
```

**规避（PowerShell 侧）**：真要写无 BOM UTF-8 用 .NET 直写：

```powershell
[IO.File]::WriteAllText($path, $content, (New-Object System.Text.UTF8Encoding $false))
```

## 坑三：脚本文件自身的读取编码

无 BOM UTF-8 的 .ps1 / 数据文件被 PowerShell 5 按 GBK 读 → 中文语法错误。两种解法按场景选：

- 要被 PowerShell 5 执行/读取的文件：**保留 BOM**（这解释了为何「脚本带 BOM」反而是 Windows 上的正确姿势）
- 只被 Python/现代工具消费的文件：无 BOM + 消费侧 `utf-8-sig` 兜底

## 坑四：Python 脚本打印 ✓ / ✗ / emoji → UnicodeEncodeError

**现象**：脚本逻辑全对、断言全过，但在 Windows 控制台跑时中途抛：

```
UnicodeEncodeError: 'gbk' codec can't encode character '\u2713' in position 0
```

**根因**：坑一~三讲的是 **PowerShell 怎么读写文件与管道**；这一条是**第四个层面**——
**Python 进程自己的 stdout 编码**。Windows 控制台默认代码页是 **GBK（cp936）**，
Python 启动时 `sys.stdout.encoding` 会被设成 `gbk`，而 GBK **没有** `✓`(U+2713)、
`✗`(U+2717)、`→`(U+2192)、`⚠`、`📂` 等符号的字形，
一 print 就崩——而且崩在**打印语句本身**，看起来像「脚本莫名其妙中断」。

**解法（Python 侧，三选一）**：

```python
# ① 脚本入口统一重配（推荐：一次解决，Windows/Linux 都能跑）
import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
```

```python
# ② 环境变量（不改代码，适合 CI / 批量跑）
# PowerShell: $env:PYTHONIOENCODING='utf-8'
```

```python
# ③ 兜底：不用符号，用纯 ASCII
print("[OK]" if ok else "[FAIL]")   # 最稳，但牺牲可读性
```

> `sys.stdout.reconfigure` 是 **Python 3.7+** 才有的 API，老版本用
> `io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")` 包一层。
> 用 `hasattr` 判断可同时兼容 3.6。

**配套坑：Windows Terminal / PowerShell 7 的 `PYTHONUTF8=1`**

Python 3.7+ 提供 **UTF-8 模式**开关 `PYTHONUTF8=1`（等价 `-X utf8`），
它一次性把**整个进程**的默认编码切到 UTF-8（文件读写 + stdout + locale），
比逐个 `reconfigure` 更彻底：

```powershell
$env:PYTHONUTF8 = '1'     # 建议写进项目 .env / 启动脚本
```

**取舍**：`PYTHONUTF8=1` 改变了**全部**默认编码行为，个别依赖「系统 locale 编码」
的第三方库可能不适；而 `sys.stdout.reconfigure` 只改输出流，副作用更小。
**脚本类工具推荐后者**，需要整进程 UTF-8 的服务推荐前者。

**教训**：**校验脚本 / 进度条 / CLI 工具的输出里不要放非 ASCII 符号**——
除非显式处理了 stdout 编码。测试类脚本尤其危险：断言结果明明全对，
却因为最后一个 `print("✓")` 抛异常而**退出码非 0**，让 CI 误判为失败。

## 坑五：Invoke-RestMethod POST JSON 含中文 → 服务端落库成 `?`

**现象**：用 PowerShell 调 `POST /api/model-configs` 创建名为「DeepSeek 对话」的模型配置，页面上显示成 `DeepSeek ??`。查库确认**字面量就是两个问号**，不是前端渲染问题。

**根因**：`Invoke-RestMethod -Body $jsonString` 在未声明 charset 时，字符串体按系统 ANSI/ASCII 发送；服务端按 UTF-8 解码，每个无法映射的汉字被替换成 `?`。`?` 是**不可逆替换**——落库后无法还原，只能重新写入正确文本。

**规避（二选一）**：

```powershell
# ① 显式转 UTF-8 字节 + 声明 charset（推荐，PowerShell 5.1 可用）
$bytes = [Text.Encoding]::UTF8.GetBytes($json)
Invoke-RestMethod -Uri $u -Method Post -Headers $h `
  -ContentType 'application/json; charset=utf-8' -Body $bytes
```

```powershell
# ② curl.exe：请求体写文件 + --data-binary（文件用 .NET 以 UTF-8 无 BOM 写）
curl.exe -s -X POST $u -H "Authorization: Bearer $t" `
  -H "Content-Type: application/json; charset=utf-8" --data-binary "@body.json"
```

**服务端兜底（推荐一起做）**：对名称类字段加「含 `?` 即 400」校验——问号在正常的模型名/配置名里几乎没有合法用途，而「中文被替换」必然产生连续问号，作为编码损坏的特征值判据足够可靠。本项目 v1.8.5 已落地 `_clean_text`（含 `?` / 控制字符 / 超长 → 400）+ 前端同口径预校验。

**排查口诀**：**前端看到问号，先查库字面量再查渲染**。如果 DB 里就是 `?`，属于写入侧编码问题（坑五），不是 CSS/字体/编码声明问题，改前端无效。

## 排查口诀

1. 乱码先分层：控制台显示错（`[Console]::OutputEncoding`）/ 传参错（`$OutputEncoding`）/ 文件读错（BOM 有无）/ **Python stdout 编码错（坑四）**——四个开关互不替代
2. 打印原始字节定位：`Format-Hex` 看文件头（EF BB BF = BOM）；Python 侧 `repr(s[:5])` 看是否 `\ufeff`
3. 升级 PowerShell 7 是治本方案（`pwsh` 默认全链 UTF-8 无 BOM），5.1 只能靠上面几条开关打补丁
4. 看到 `UnicodeEncodeError: 'gbk' codec` 就想到坑四，**先查 stdout 编码再查代码逻辑**

## 关联沉淀

- 《LangChain1x迁移坑-langchain-migration.md》§六：PowerShell 内联 python 的引号/括号炸点
- 《Obsidian-CLI连接测试与配置-obsidian-cli-connection-setup.md》：GBK 误读无 BOM 脚本的复现
- 《MCP工具调用三坑-mcp-adapters-pitfalls.md》：本轮同项目姊妹坑

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-20 | 初始创建：三层面编码模型 + 中文管道双开关 + utf-8-sig 通吃法（源自企业知识库 Agent v0.4.5 MCP 配置文件实跑） |
| 2026-10-21 | 新增**坑四**：Python 脚本 stdout 默认 GBK，打印 ✓/✗/→ 等符号抛 `UnicodeEncodeError`（源自深度研究 Agent 的 UI 原型校验脚本）——补 `sys.stdout.reconfigure` / `PYTHONUTF8=1` / 纯 ASCII 三种解法与取舍 |
| 2026-10-24 | 新增**坑五**：`Invoke-RestMethod -Body` 字符串体未声明 charset，中文被替换成 `?` 后不可逆落库（企业知识库 Agent v1.8.5：模型名 `DeepSeek ??` 实案）——补 UTF-8 字节 + `charset=utf-8` / `curl --data-binary` 两种规避 + 服务端「含 `?` 即 400」兜底 |
