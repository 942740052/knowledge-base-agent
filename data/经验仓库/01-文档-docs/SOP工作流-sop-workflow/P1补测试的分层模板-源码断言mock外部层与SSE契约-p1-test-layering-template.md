# P1 补测试的分层模板：源码断言 / mock 外部层 / SSE 契约 / 静态提示词

> 沉淀日期：2026-11-03
> 来源项目：企业知识库 Agent（知识库智能问答系统，v1.19.8）
> 适用场景：P0（权限/越权/计费/数据一致性）已补完，继续补 P1（检索可靠性、接口契约、UI 关键交互），且**不允许改业务逻辑、不允许必须真浏览器才算过**

---

## 1. 核心结论

P1 不等于"必须 E2E"。按被测对象选层级，能用**源码文本 + 真实请求体 + 契约字段**锁住的，就不开浏览器：

| 被测对象 | 首选层级 | 判据 |
|---|---|---|
| 前端收起态/可见性/样式分支 | 源码级断言（读 `.vue`/`.css` 原文） | 风险在"类名/选择器/分支被改掉"，不是像素 |
| 调外部 HTTP 的检索/工具 | 单测 + mock `urlopen`，捕获**真实请求体** | 能验证参数取值与生效路径，不必真联网 |
| 第三方客户端（MCP 等） | 单测 + mock client，记录**建连次数与每次入参** | 要证明"故障隔离"，不是证明对方可用 |
| SSE / 流式事件字段 | 接口测试（`TestClient` + offline 夹具） | 契约是 JSON 字段，跑真实端点最可信 |
| 提示词生效 | 静态断言关键指令存在 | 语义遵从度离线不可证伪，别硬造 |

**一句话**：P1 的"降级"只应出现在"必须真浏览器"或"必须真外部服务"；其余都能离线锁住。

---

## 2. 源码级断言：锁结构，不锁像素

### 2.1 写法

```python
PROJECT = Path(__file__).resolve().parent.parent

@pytest.fixture()
def source():
    return (PROJECT / "frontend" / "src" / "layouts" / "MainLayout.vue").read_text(
        encoding="utf-8")
```

断言必须用**文件里的原字符串**，不要凭印象写：

```python
assert ":class=\"{ 'is-collapsed': collapsed, 'is-dragging': dragging }\"" in source
assert ".zk-sidebar.is-collapsed { width: 72px; }" in source
assert "@media (max-width: 959.98px)" in source
assert ".zk-brand-actions .zk-icon-btn:not(.zk-toggle)" in source
```

### 2.2 三条纪律

1. **先读再写**：`Read` 拿到真实缩进/引号/换行，再落断言；猜字符串必然红。
2. **只锁风险点**：收起态锁「类绑定 / 72px / toggle 不被隐藏 / 文案隐藏 / 拖拽分支 / 持久化」六件事，不锁颜色与动画。
3. **接受维护成本**：这类断言会在改样式时红灯，这是**回归护栏**而非脆弱测试；在交接文档写明"改该文件需同步用例"。

### 2.3 判定边界

源码断言只能证明"分支与选择器在"，不能证明"渲染正确"。若缺陷属于布局塌陷/层级错乱，仍归 P2 浏览器 E2E，不要用源码断言冒充。

---

## 3. mock 外部 HTTP：捕获请求体，验证生效路径

### 3.1 双点打桩

```python
monkeypatch.setattr(tools, "_resolve_search_provider", lambda cfg: ("key", "tavily"))
captured = {}

class _Resp:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self): return b'{"answer": "ok", "results": []}'

def _fake_urlopen(req, timeout=30):
    captured["url"] = req.full_url
    captured["body"] = json.loads(req.data.decode())
    return _Resp()

monkeypatch.setattr(tools.urllib.request, "urlopen", _fake_urlopen)
```

### 3.2 断言要点

- **参数五项齐全**：`topic=news`、`days=2`、`max_results=12`、`advanced`、`exclude_terms`；
- **反向断言防口径漂移**：`body["days"] != 12`（12 是条数不是天数）；
- **分支对照**：非时效问法必须 `max_results=8` 且**没有** `topic/days/exclude_terms`；
- **降级两条**：无 provider →「未启用」；`urlopen` 抛异常 →「网络搜索请求失败」，且不向上抛。

### 3.3 常见坑

- 只 mock 返回值、不记录请求体，等于没验证"参数生效"。
- 把异常 mock 成返回空字符串，测不到真正的 try/except 分支。
- 断言"结果非空"而不校验键名，键名改了测试仍绿。

---

## 4. mock 第三方 client：用"建连次数"证明故障隔离

```python
class _FakeMCPClient:
    created = []
    def __init__(self, servers): self.servers = servers; self.created.append(servers)
    async def get_tools(self):
        name = next(iter(self.servers))
        if "bad" in name:
            raise RuntimeError("boom")
        return [fake_tool(f"{name}-tool-1"), fake_tool(f"{name}-tool-2")]
```

隔离类断言至少三条：

1. `good → bad → good`：健康服务工具**全部返回**，坏服务工具**一个不出现**，且函数**不抛出**；
2. `len(created) == 服务数`，且每个 client 的 `servers` **只含 1 个服务**（证明逐服务独立连接，不是打包一次）；
3. 非法配置（未启用 / 缺 command / 缺 url / 未知 transport）在**建连前**被挡下（`created == []`）。

补充：全坏时返回空工具、仅 WARN，不阻断主链路——"一个服务挂了不影响其它服务与主链路"就由第 1、2 条共同表达。

---

## 5. SSE 契约：字段名以真实实现为准

### 5.1 先确认序列化键

别按直觉写 `d["name"]`。先读端点 yield 与序列化处，确认实际键是 `stage` / `status` / `detail`：

```python
stages = [json.loads(l[6:]) for l in body.splitlines()
          if l.startswith("data: ") and '"stage"' in l]
```

### 5.2 契约三类断言

1. **有值分支**：命中时 `detail` 匹配 `命中 \d+ 个片段 · .+\.md`，且 N>0；
2. **空值分支**：空库时 `detail == "知识库未命中片段"`；
3. **可选字段契约**：`running` 事件与"离线首轮 rewrite"**不得出现** `detail` 键（`assert "detail" not in d`），防止可选字段被无条件写入。

再加一条终态回归：`final` 仍含 `route/answer/citations`，避免新字段挤掉旧字段。

---

## 6. 提示词：静态断言四句关键指令

```python
assert "话题切换判定" in prompt
assert "完全忽略历史" in prompt
assert "原样返回当前问题" in prompt
assert "历史主题绝不允许渗入" in prompt
```

- 只断言**指令存在**，不断言模型是否遵守；后者写进"人工/在线抽检"。
- 若提示词会拼接变量，断言要落在拼接前的模板常量上，避免变量为空时误绿。

---

## 7. 落地纪律

- 新文件按版本命名（`tests/test_weknora_v119x_p1.py`），沿用 `offline_cfg` / `client`，不另造框架。
- 一个用例锁一个风险点；同一功能的正例、反例、降级分开写。
- 口径与代码冲突时**以代码为准**并在文档里写明（例：`days=12` 实为 `max_results=12`），不为了迎合需求放宽断言。
- 跑两遍：单文件全绿 → 全量零回归（记录 251 → 269 这类基线变化）。
- 文档四处同步：测试计划（层级 + 降级原因）、测试用例（逐条 TC）、交接（约束 + 落点）、README/TodoList（版本与基线）。
- Git 三重备份：master 提交 + `backup/上一版本` 快照 + 新 tag。

---

## 8. 复用检查清单

- [ ] 每个 P1 项都先判"是否真的必须浏览器/真外部服务"，没有就降级？
- [ ] 源码断言用的是文件原字符串，且只锁风险点？
- [ ] mock 外部 HTTP 时记录了请求体，并做了正例/对照/反向断言？
- [ ] mock client 时断言了"建连次数 + 每次入参 + 坏服务不影响健康服务"？
- [ ] SSE 字段名来自真实序列化实现，且验证了"可选字段不下发"？
- [ ] 提示词只做静态断言，语义效果明确留给人工？
- [ ] 口径冲突已按代码事实写清，没有造假通过？
- [ ] 单文件 + 全量 pytest 均全绿，既有条数零回归？
