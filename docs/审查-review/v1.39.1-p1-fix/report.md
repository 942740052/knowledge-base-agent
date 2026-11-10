# v1.39.1 修复报告（P1 冷启动竞态）+ RSS 口径复核

> 轮次定位：**修复轮**。只改「初始化 / 错误处理」路径，不动判定、阈值 0.39、检索参数、题面标注、生成内容。
> 改动文件：`src/document/indexer.py`、`src/api/admin.py`、`src/agent/graph.py`、`src/api/knowledge.py`、新增 `tests/test_chroma_init_race.py`、新增 `scripts/coldstart.py`。
> 原始数据：`logs/v1391_coldstart_*.jsonl`、`logs/v1391_cold_*.log`、`logs/v1391_rss_recheck.txt`、`logs/eval_*_v1391.log`（均 gitignore）。

---

## 0. 结论速览

| 事项 | 一句话结论 |
| --- | --- |
| P1 根因 | **主库 `kb_collection` 的首次 `get_collection` 并发初始化 chromadb 全局 System**：chromadb 1.5.9 在 `shared_system_client.py` 用无锁 check-then-act 先写字典再 `start()`，后到线程拿到「未 start 完」的 System → `AttributeError`；失败路径又 `_release_system()` 把共享 System pop 掉 → 后续 `KeyError(persist_dir)`；`graph.py` 单库 `except Exception` 只 WARNING 跳过，主库整库消失但旁路 2 库仍在 → `route=web` |
| 修后冷启动 | **单 worker 6/6、N=2 3/3、N=4 3/3，共 12/12 次冷启动 0 复现**：健康检查通过后 **211–262 ms** 即并发 8 条 kb 题，`route=kb` **96/96 (100%)**，主库块数 **2532**（3 库合计 2540），`向量库不可达` 日志 **0** |
| RSS 两个数字 | **+11.5 MB 的口径标签错了**：它不是「30 分钟首末差」，而是「首 5 分钟桶均值 594.6 → 末 5 分钟桶均值 606.1」；**+2.9 MB/min 本身算对**，但它是全程回归斜率（含冷启动爬坡），不能与桶均值差并列；30 分钟真实首末样本差是 **+224.9 MB（+60.3%）** |

---

## 1. P1 根因（代码位置级）

### 1.1 涉及的集合与调用路径

- 集合：**`kb_collection`（默认知识库，主库，2532 块）**。旁路库 `kb_FAQ_hezk`（2 块）、`kb_clarify_demo`（6 块）不受影响，因此主库缺失时检索仍能「正常」返回，只是语料只剩 8 块。
- 路径：`agent.graph.build_graph` → `document.indexer.get_collection` → `langchain_chroma.Chroma(...)` → `chromadb.PersistentClient` → `chromadb.api.client.Client.__init__` → `SharedSystemClient.__init__` → `SharedSystemClient._create_system_if_not_exists`。

### 1.2 抢跑顺序（chromadb 1.5.9 安装包原文）

`chromadb/api/shared_system_client.py`：

```python
25:  self._create_system_if_not_exists(self._identifier, settings)
29:  if identifier not in cls._identifier_to_system:          # ← 无锁 check
30:      ...
32:      new_system = System(settings)
34:      cls._identifier_to_system[identifier] = new_system   # ← 先写字典（System 还没 start）
39:      new_system.start()                                   # ← 再 start（rust bindings 在此才赋值）
```

`chromadb/api/rust.py`：

```python
122:  self.bindings = chromadb_rust_bindings.Bindings(...)     # start() 末尾才就绪
131:  del self.bindings                                      # stop() 释放
```

`chromadb/api/client.py`：

```python
105:  self._validate_tenant_database(tenant=self.tenant, database=self.database)
...
113:  if hasattr(self, "_admin_client"):
114:      SharedSystemClient._release_system(self._admin_client._identifier)
115:  SharedSystemClient._release_system(self._identifier)     # ← 初始化失败把共享 System pop 掉
```

`_validate_tenant_database` 内部 `self._admin_client.get_tenant()` → `rust.py:175 tenant = self.bindings.get_tenant(name)`，在 `bindings` 未就绪时抛 `AttributeError`，被 `client.py:650` 转成 `ValueError: Could not connect to tenant default_tenant. Are you sure it exists?`。

并发时间线（同一进程内两个首请求）：

1. 线程 A 进入 `:29`，identifier 不在字典 → `:34` 写入新 System → 进入 `:39` `start()`；
2. 线程 B 在 A 尚未 `start()` 完成时进入 `:29`，看到 identifier **已存在** → 直接返回这个 System；
3. B 走 `Client.__init__` 的 `self._system.instance(ServerAPI)` 拿到 `RustBindingsAPI`，但 `bindings` 还没赋值 → **`'RustBindingsAPI' object has no attribute 'bindings'`**；
4. B 的 `Client.__init__` 失败 → `client.py:115` `_release_system()` 把共享 System pop 掉；
5. 之后 C/D… 再进来 → `cls._identifier_to_system[identifier]` 直接 **`KeyError('D:\...\chroma_db')`**；或撞到 A 的未完成状态 → **`Could not connect to tenant default_tenant`**。

### 1.3 为什么是「静默跳过」而不是报错/阻塞

`src/agent/graph.py` 建图时按知识库注册表逐库 `get_collection`，单库异常被 `except Exception` 捕获后只记一条 WARNING 并 `continue`（FR-026 单库降级语义），随后：

- `collections` 里只剩旁路 2 库；
- `build_hybrid_ctx` 正常返回 **`BM25 语料 8 块（2 库）`**；
- 主库该命中的 kb 题检索分数不足 → `route=web`。

整个过程**没有初始化锁、没有 readiness 状态、没有启动预热**，所以既不阻塞也不抛到用户，表现为「服务已健康、答题来源错」。

### 1.4 生产日志原文（v1.39.0，修前）

`logs/v139_worker_n1.log`（**单 worker**）：

```
L8: WARNING | agent.graph | 知识库「默认知识库」向量库不可达，跳过：'RustBindingsAPI' object has no attribute 'bindings'
L9: WARNING | agent.graph | 知识库「默认知识库」向量库不可达，跳过：'D:\\学习\\企业知识库Agent-knowledge-base-agent\\chroma_db'
L10: INFO   | retrieval.hybrid | 多库混合检索上下文就绪：BM25 语料 8 块（2 库）
```

`logs/v139_worker_n2.log` L13-14、`logs/v139_worker_n4.log` L21-22、`logs/v139_soak_server.log` L15 均为 `Could not connect to tenant default_tenant. Are you sure it exists?`。

**4/4 复现的形态**：`v139_worker_n1`（单 worker）+ `v139_worker_n2` + `v139_worker_n4` + `v139_soak_server`（单 worker 浸泡）。→ **单 worker 冷启动同样存在**；竞态与 worker 数无关，只要求**同一进程内 ≥2 个并发首请求**。v1.39.0 的 4/4 压测首屏是 8 条并发预热，满足条件。

---

## 2. 修法（串行化，不是重试）

`src/document/indexer.py` 新增：

```python
_CHROMA_INIT_LOCK = threading.RLock()
_CHROMA_READY_DIRS: set[str] = set()

@contextmanager
def chroma_init_guard(persist_dir: str):
    """串行化同一 persist_dir 的首次 chromadb 全局初始化。"""
    if persist_dir in _CHROMA_READY_DIRS:   # 快路径：已就绪，无锁
        yield
        return
    with _CHROMA_INIT_LOCK:                  # 首次：全局串行
        if persist_dir in _CHROMA_READY_DIRS:
            yield
            return
        yield
        _CHROMA_READY_DIRS.add(persist_dir)  # 只有构造成功才标记就绪
```

覆盖全部 4 个 chromadb 构造点：

| 位置 | 说明 |
| --- | --- |
| `src/document/indexer.py::get_collection` | 问答每请求建图的主路径 |
| `src/document/indexer.py::build_index` | 入库建库（`from_documents` 在锁外） |
| `src/document/indexer.py::reset_collection` | 重建库 |
| `src/api/admin.py::spaces` | 知识库空间列举的 `PersistentClient` |

**为什么这不是「加重试盖住」：**

- 没有重试。并发首个构造函数在 `RLock` 上**等待**，等第一个线程把 System `start()` 完成并标记 ready 后，其余线程走快路径直接复用**同一个已就绪 System**；
- 失败路径**不标记 ready**：构造抛异常时 `_CHROMA_READY_DIRS.add` 不会执行，后续请求会重新尝试初始化，异常照常向上抛；
- 降级不再无声：`src/agent/graph.py` 与 `src/api/knowledge.py` 的「向量库不可达」由 `logger.warning` 升为 `logger.error(..., exc_info=True)`，保留堆栈。FR-026 的单库降级语义不变（未改判定/路由）。

---

## 3. 修前 / 修后冷启动矩阵

采集脚本：`scripts/coldstart.py`（50 ms 轮询 `/api/health`，健康后立即登录并并发 8 条 kb 题；题面为既有正向题「文档切分的块大小和重叠参数是多少？为什么要重叠？」）。

### 3.1 修前（v1.39.0，证据保留）

| 形态 | 证据 | 结果 |
| --- | --- | --- |
| N=1 | `logs/v139_worker_n1.log` L8-10 | 主库跳过（bindings / KeyError），`8 块（2 库）`，预热 2/8 条 `web` |
| N=2 | `logs/v139_worker_n2.log` L13-14 | tenant 连接失败 ×2，同样降级 |
| N=4 | `logs/v139_worker_n4.log` L21-22 | tenant 连接失败 ×2，同样降级 |
| N=1 浸泡 | `logs/v139_soak_server.log` L15 | tenant 连接失败，主库跳过 |

**合计 4/4 次全新进程启动复现**（其中 2 次为单 worker）。

### 3.2 修后（v1.39.1）

| 形态 | 次数 | 首问延迟（健康后） | `route=kb` | 主库块数 | `向量库不可达` | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| N=1 | 6 | 211 / 227 / 229 / 232 / 234 / 235 ms | 8/8 × 6 = **48/48** | 2532 × 6 | 0 | **6/6 通过** |
| N=2 | 3 | 228 / 234 / 258 ms | 8/8 × 3 = **24/24** | 2532 × 3 | 0 | **3/3 通过** |
| N=4 | 3 | 220 / 257 / 262 ms | 8/8 × 3 = **24/24** | 2532 × 3 | 0 | **3/3 通过** |

- 合计 **12/12 次冷启动 0 复现**，`route=kb` **96/96**；
- 全部在健康检查通过后 **<300 ms** 开始打题（满足「启动后第 1 秒」），未做任何预热等待；
- 主库块数 **2532** 与 v1.39.0 正常态一致（3 库合计 **2540**）；
- 每次服务日志 `Traceback` 0、`ERROR` 0、「向量库不可达」0；
- 每次运行后端口无监听、无残留进程（脚本内断言）。

原始记录：`logs/v1391_coldstart_165936.jsonl`（预跑 1 次）、`logs/v1391_coldstart_170027.jsonl`（N=1×6）、`logs/v1391_coldstart_170303.jsonl`（N=2×3）、`logs/v1391_coldstart_170442.jsonl`（N=4×3）。

---

## 4. 新增回归测试（含「修复前会红」证明）

`tests/test_chroma_init_race.py`，4 条：

| 用例 | 断言 | 结果 |
| --- | --- | --- |
| `test_concurrent_first_init_is_serialized` | 8 线程并发首次构造，`errors==[]`、8 个集合都可用、`persist_dir` 标记 ready | 绿 |
| `test_without_serialization_race_reproduces` | **注入回退**：`chroma_init_guard` 置为 no-op，同一并发场景必须报错，且异常含 `bindings`/`tenant`/`KeyError` | 绿（复现） |
| `test_first_question_after_cold_start_is_not_degraded` | 冷启动瞬间 4 线程同时 `build_graph`，之后逐图提问：`errors==[]`、`route` 全为 `kb`、主库块数 > 0 | **绿（修复后）** |
| `test_first_question_degrades_without_serialization` | **注入回退**：同一场景去掉串行化，必须出现建图异常或非 `kb` 路由 | 绿（复现） |

注入回退的实测输出（`logs/_race_probe.py` 探针，原文落 `logs/v1391_race_probe.txt`）：

```
graphs_built = 1
errors = [
  "AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'",
  "KeyError: 'C:\\\\Users\\\\ASUS\\\\AppData\\\\Local\\\\Temp\\\\...\\\\chroma_db'",
  "KeyError: '...\\\\chroma_db'",
]
routes = ['kb']   # 仅存活的 1 个线程建图成功
```

→ 去掉串行化后 4 个冷启动线程里 **3 个直接失败**，异常类型与 v1.39.0 生产日志完全一致，证明该回归用例在修复前必然红。

---

## 5. RSS 两个数字（口径复核）

完整更正表见 `docs/审查-review/v1.39.0-load-test/report.md` §4.3；这里只给结论：

| 口径 | 数值 | 说明 |
| --- | --- | --- |
| 首末样本差 | 372.7 → 597.6 MB = **+224.9 MB（+60.3%）** | 含 0–5 min 冷启动爬坡 |
| **全程回归斜率** | **+2.88 MB/min**（raw +4.41） | 原报告「+2.9」；×30 min ≈ +86 MB |
| 首 5 min 桶均值 → 末 5 min 桶均值 | 594.6 → 606.1 = **+11.5 MB（+1.9%）** | **原报告误标为「30 分钟涨幅」** |
| 末段回归（20–30 min 起） | **−5.22 MB/min** | 段内先冲高再回落 |
| 分段斜率（0/5/10/15/20 min 起） | +2.88 / +6.20 / +5.76 / +2.17 / −5.22 | 非稳态，不能单斜率外推 |

**原表述错在哪**：把「桶均值差」当「30 分钟累计涨幅」，同时把「全程回归斜率」当「末段速率」，两个口径混排，导致 2.9×30≈87 MB 与 +11.5 MB 表面矛盾。两个数字各自算术无误，错在标签。

**无法复原**：18/358 个采样点 `proc_count==2` 但 RSS 仅 56–288 MB，属采样线程未枚举到 worker 的噪声，其真实进程级分布**重建不了**；原始采样只存 `total_rss_mb` 聚合，**未存逐进程 RSS**，无法定位增长组件，本轮不推算。

---

## 6. 基线 / 测试 / 构建 / E2E（改 `src` 后全量重跑）

| 项 | 结果 |
| --- | --- |
| v2 正向 | **67/67** |
| v2 负向 | **22/22**（合计 89/89） |
| H 集 | **10/10** |
| L 集 | **15/15**（口径区间 14–15） |
| 逐题 diff（v1.38.0 → v1.39.1） | **changed questions = 0**（`logs/diff_v1391.txt`） |
| 全量 pytest | **514 passed, 29 skipped**（v1.39.0 为 510 passed；+4 为本次新增） |
| 前端 build | 成功（`vite v5.4.21`，1671 modules，10.95 s） |
| E2E dev（:5173 + :8000） | **29 passed** |
| E2E dist（`vite preview` + :8000） | **29 passed** |

采集文件：`logs/eval_{v2,h,l}_v1391.log`、`logs/v1391_pytest_full.txt`、`logs/v1391_vite_build.log`、`logs/v1391_e2e_{dev,dist}.txt`。

---

## 7. 改动清单与 Git 状态

| 文件 | 改动 |
| --- | --- |
| `src/document/indexer.py` | 新增 `chroma_init_guard`（RLock + ready set），包裹 `get_collection` / `build_index` / `reset_collection` 的 chromadb 构造 |
| `src/api/admin.py` | `/spaces` 的 `PersistentClient` 走同一 guard |
| `src/agent/graph.py` | 单库不可达日志 WARNING → ERROR + `exc_info=True` |
| `src/api/knowledge.py` | 同上 |
| `tests/test_chroma_init_race.py` | 新增 4 条回归（含 2 条注入回退） |
| `scripts/coldstart.py` | 新增冷启动矩阵采集 |
| `docs/审查-review/v1.39.1-p1-fix/report.md` | 本报告 |
| `docs/审查-review/v1.39.0-load-test/report.md` | §4.3 口径更正 + §2.4 单 worker 说明 + §6 P1 状态 |

Git：以上 `src/` 3 个改动文件 + 2 个文档 + 新增测试/脚本**均未提交**，等待确认。判定/阈值/检索参数/题面/标注**零改动**。

---

## 8. 遗留（本轮未动）

1. **P2 SSE 尾部偶发不关闭**：v1.39.0 记录 1/1012，本轮未修。
2. `chroma_init_guard` 的 ready 集合是**进程内**的；多 worker 各自初始化自己的 System（设计如此），互不共享，跨进程不构成竞态。
3. 冷启动矩阵的题面固定 1 条（8 并发），未覆盖多题混打；P1 与题面无关，未额外扩大。
