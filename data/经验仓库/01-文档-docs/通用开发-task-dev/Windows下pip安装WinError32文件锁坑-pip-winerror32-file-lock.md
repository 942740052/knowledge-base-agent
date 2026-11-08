# Windows 下 pip 安装报 WinError 32 文件锁：重试即可，但要知道为什么

> 沉淀日期：2026-10-22
> 适用场景：Windows + PowerShell 5.1，本地新建 venv 后 `pip install -e ".[dev]"` 安装依赖时
> 关联模块：通用开发

---

## 一、背景

「深度研究 Agent」项目第一阶段「地基与骨架」开工：新建 `.venv` 后执行 `pip install -e ".[dev]"`，安装在**最后阶段**失败：

```
ERROR: Could not install packages due to an OSError: [WinError 32]
另一个程序正在使用此文件，进程无法访问此文件:
'.venv\Lib\site-packages\langsmith\types\annotation_queues\item_retrieve_placement_response.py'
```

关键观察：**报错发生在「Installing collected packages」阶段末尾**，而不是下载阶段——
也就是说**包全都下载完了**，是最后写盘时某个 `.py` 文件被占住了。

---

## 二、根因

Windows 的文件锁语义与 Unix 不同：**被打开的文件不能被删除或覆盖**。

pip 安装 `.py` 文件的实际动作是「写临时文件 → 替换原文件」，替换本质是 **rename / delete + create**。
如果此刻有另一个进程正持有该 `.py` 文件的句柄（哪怕只是 import 过一次、字节码缓存还没写完、
或者杀毒软件 / 文件索引服务正在扫描它），rename 就会抛 `WinError 32`。

本项目的具体触发场景：

| 因素 | 说明 |
|---|---|
| **editable 安装 + 包数量多** | `pip install -e` 会在最后阶段做 editable wheel 构建 + 大量文件写入，触碰的文件多，撞锁概率高 |
| **Windows Defender 实时扫描** | 新写入的 `.py` 会被立即扫描，扫描期间文件句柄被独占 |
| **字节码缓存竞争** | `langchain` / `langsmith` / `pydantic` 体积大，`__pycache__` 写入与安装写入重叠 |
| **同一 venv 被两个进程碰** | 例如一个后台任务还在跑 `pip list` / `python -c "import langsmith"` |

**这不是「安装失败」，是「写到最后一个文件时被抢了一下」** —— 前面的包其实已经装进去了。

---

## 三、解法（按优先级）

### 解法 1：直接重试（最有效，90% 一次过）

```powershell
& '.venv\Scripts\python.exe' -m pip install -e ".[dev]" --no-cache-dir
```

- **`--no-cache-dir`**：绕开 pip 的 wheel 缓存目录（缓存目录里也可能有被占用的文件）
- **什么都不用改** —— 报错文件 `langsmith/.../item_retrieve_placement_response.py` 不会残留半截状态
- 本项目实测：第一次失败 → **原命令重试，退出码 0，全部装好**

### 解法 2：先关掉占用进程

重试前确认没有别的进程在用这个 venv：

```powershell
Get-Process python* | Select-Object Id, Path
# 确认路径指向本项目 .venv 的可以结束
Stop-Process -Id <pid> -Force
```

### 解法 3：换安装顺序（仍失败时）

```powershell
# ③ 先装第三方依赖（避开 editable 构建），最后再装本项目
& '.venv\Scripts\python.exe' -m pip install langgraph langchain-core langchain-openai fastapi uvicorn pydantic typer httpx bcrypt jinja2
& '.venv\Scripts\python.exe' -m pip install pytest pytest-asyncio ruff mypy
& '.venv\Scripts\python.exe' -m pip install -e . --no-deps
```

`--no-deps` 跳过依赖解析（依赖已单独装好），editable 构建只处理本项目自己的几个文件，撞锁面极小。

### 解法 4：最暴力（仅在解法 1~3 都失败时）

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
& '.venv\Scripts\python.exe' -m pip install -e ".[dev]" --no-cache-dir
```

---

## 四、验证（安装后必做）

**不要只看 pip 的退出码**——pip 可能在部分失败后仍留下「看起来能 import」的环境。逐个 import 关键包：

```powershell
& '.venv\Scripts\python.exe' -c @"
import importlib
mods = ['langgraph','langchain_core','langchain_openai','fastapi','uvicorn',
        'pydantic','typer','httpx','bcrypt','jinja2','pytest','pytest_asyncio']
ok = 0
for m in mods:
    try:
        importlib.import_module(m); print(f'  {m:20} OK'); ok += 1
    except Exception as e:
        print(f'  {m:20} FAIL {e}')
print(f'{ok}/{len(mods)} OK')
"@
```

> 常见的后遗症：`pip install` 报「成功」，但 `import langgraph` 报
> `ModuleNotFoundError: No module named 'langgraph.checkpoint'`——
> 这是**依赖装了一半**（langgraph 装了、langgraph-checkpoint 没装成），
> **必须靠上面的逐个 import 才发现**。装完依赖一定要跑这个检查。

---

## 五、通用教训

1. **Windows 的文件锁让「重装」天然不稳定**——pip 在 Unix 上几乎不会遇到这个问题。
   遇到 `WinError 32` **先重试，别急着重建 venv**（重建要几分钟，重试几秒）。
2. **`--no-cache-dir` 是 Windows 上的好习惯**——缓存目录里的文件也可能被占，
   而且缓存能掩盖「这个包到底装没装上」。
3. **「pip 成功」≠「环境可用」**——Windows 上尤其如此。**逐个 import 验证**是唯一可靠做法。
4. **editable 安装（`-e`）在 Windows 上更容易撞锁**——因为它要在最后阶段做一次
   大范围文件写入（editable wheel 的 `.pth` + `__editable__` finder）。

---

## 六、关联沉淀

- 《PowerShell5编码坑全集-ps5-encoding-pitfalls》——同属 Windows 环境约束（编码 vs 文件锁）
- 《Python日志logging模块级初始化不落文件坑》——同属「以为装好了其实没生效」的排查思路

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-22 | 初始创建：深度研究 Agent 建 venv 装依赖时实测踩到 `WinError 32` 文件锁；沉淀 4 级解法 + 逐个 import 验证法 + 「pip 成功≠环境可用」的教训 |
