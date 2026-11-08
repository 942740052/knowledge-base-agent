# 浏览器 E2E 分层与真实类名枚举模板（browser-e2e-layering-and-selector-enumeration）

> 来源项目：企业知识库 Agent（knowledge-base-agent）v1.19.9 P2 浏览器 E2E 补齐
> 沉淀日期：2026-11-03
> 适用场景：Vue/React 等 SPA 需要「真实浏览器」验证渲染与交互，但项目原本只有离线 pytest + 人工走查

---

## 1 一句话结论

浏览器 E2E 不是「多写几条断言」，而是三件事：**环境门控**（不污染离线回归）、**真实类名枚举**（不靠组件库默认类名猜）、**证据落盘**（失败可复查）。三者齐了才算可重复执行。

---

## 2 环境门控：用环境变量开关整目录

离线 pytest 是项目的回归基线，E2E 需要起前端服务、起后端、有数据。两者必须有明确边界。

```python
# tests/e2e/conftest.py
import os, pytest

if not os.environ.get("E2E_BASE_URL"):
    pytest.skip("未设置 E2E_BASE_URL，跳过浏览器 E2E（见 tests/e2e/run_e2e.ps1）",
                allow_module_level=True)
```

配套：模块级再兜一层 `pytestmark`，保证单文件直跑也不会误触发。

```python
pytestmark = pytest.mark.skipif(
    not os.environ.get("E2E_BASE_URL"),
    reason="未设置 E2E_BASE_URL，跳过浏览器 E2E",
)
```

**效果**：`pytest tests -q` → `269 passed, 13 skipped`，零回归；`run_e2e.ps1` 设默认 `E2E_BASE_URL=http://127.0.0.1:5173` 后 13 条真跑。

### 2.1 前置健康检查（别把环境故障当用例失败）

```python
def _require_env(page):
    page.goto("/login")
    page.wait_for_selector("#login-username", timeout=15000)
    # 后端在线库校验：offline 为真说明连的是离线库，数据口径不对
    r = page.request.get("http://127.0.0.1:8000/api/health")
    assert r.ok
    assert r.json().get("offline") is False
```

失败时输出「环境未就绪」而不是「登录页渲染失败」，省掉一轮误判。

---

## 3 真实类名枚举：先看，再写选择器

**反面做法**：`page.click(".el-button--primary")`、`page.text_content(".ant-modal")`——组件库默认类名会被主题覆盖或根本没渲染。

**正面流程**：

1. 先在前端源码里检索该视图的模板段（`Vue` 看 `<template>`，`React` 看 JSX），把 `class=` 全量列出；
2. 用这些类名（项目自定义前缀，如 `.zk-`、`.kb-`、`.lgf-`、`.afv-`）写选择器；
3. 对列表/卡片类断言用数量 + 首个元素属性，不写索引硬编码。

本项目实测可用选择器来源：

| 视图 | 真实类名（节选） |
|---|---|
| 登录页 | `.lg-root` / `.lg-brand` / `.lgb-pill` / `.lgbc-card` / `.lgf-card` / `#login-username` / `.lgf-submit` / `.lgf-outline` |
| 应用壳 | `.zk-sidebar` / `.zk-drag-bar` / `.zk-toggle` / `.zk-nav-label` / `.zk-user-col` / `.zk-navgroup-admin` / `.zk-sess` / `.zk-sess-add` |
| 问答欢迎态 | `.pgt-welcome-zone` / `.pw-title` / `.pw-sub` / `.pw-chip` / `.pw-field` / `.pw-mention` |
| 知识库页 | `.kb-title` / `.kb-search input` / `.kb-sort-select` / `.kb-kb-card` / `.kb-card-name` / `.kb-cta` |
| 智能体页 | `.agv-card-wrap` / `.agv-filter-btn` / `.agv-builtin` |
| Onboarding | `.ob-mask[role=dialog]` / `.ob-step-no` / `.ob-dot` / `.ob-title` / `.ob-skip` |
| 3D 办公室 | `.office-title` / `.ver-badge` / `.src-tag.is-live` / `.view-presets button` / `.hud-card` / `.hud-bot` / `.bot-profile` / `.bp-fault` |
| 工具箱 | `.tbv-root` / `.tbv-tab` / `.tbv-card` / `.tbv-name` |
| 产物页 | `.afv-tab` / `.afv-tab.is-on` / `.afv-badge` / `.afv-empty` |

> 设计令牌也走真实计算值断言，不比对源码字符串：
> `getComputedStyle(document.documentElement).getPropertyValue("--zhiku-primary")`、
> `getComputedStyle(card).borderRadius`、`getComputedStyle(btn).backgroundColor`。

---

## 4 三类高频坑与修法

### 4.1 异步列表：先等数量，再断言

侧栏会话是 `loadSessions()` 异步拉 `/api/sessions?limit=50`，首帧 `.zk-sess` 数量为 0。

```python
page.wait_for_function(
    "() => document.querySelectorAll('.zk-sess').length > 0", timeout=10000)
```

**不要**用固定 `page.wait_for_timeout(1000)` 赌时序。

### 4.2 拖拽手柄：取点要落在手柄热区内

`.zk-drag-bar` 是 `position:absolute; right:-3px; width:6px` 的窄条。用 boundingBox 中心点 `x + width/2` 会落到主内容区，mousedown 不命中手柄，拖拽静默失败。

```python
bar = page.locator(".zk-drag-bar").bounding_box()
start = (bar["x"] + 1, bar["y"] + bar["height"] / 2)  # 左内侧，稳定命中
page.mouse.move(*start)
page.mouse.down()
page.mouse.move(start[0] - 80, start[1], steps=8)
page.mouse.up()
```

断言同时看**三处**：`getComputedStyle(.zk-sidebar).width`、`.is-collapsed` 类、`localStorage.zhiku_sidebar_w`。

### 4.3 Canvas / WebGL：应用暴露句柄 + 世界坐标投影 + 偏移重试

3D 场景没有 DOM 入口，元素点击走 Three.js raycast。两条路：

- ❌ 加测试专用钩子（改业务代码，违反「不改业务逻辑」）；
- ✅ 复用应用已暴露的 `window.__traeOffice`（`bots, racks, camera, scene, THREE`）。

```python
screen = page.evaluate("""() => {
  const api = window.__traeOffice;
  const t = api.THREE;
  const obj = api.racks['Rack_01'].obj;   // racks 是对象不是数组
  obj.updateMatrixWorld(true);
  const v = new t.Vector3();
  obj.getWorldPosition(v);
  v.project(api.camera);
  const c = api.renderer.domElement.getBoundingClientRect();
  return { x: c.left + (v.x + 1) * c.width / 2,
           y: c.top + (-v.y + 1) * c.height / 2 };
}""")
```

再以 `(0,0)` / `(±24,0)` / `(0,±24)` 多偏移重试真实 `mouse.click`，命中 `.bot-profile` 后断言卡片字段。拾取容差本身（bot 80px / 机柜 90px）决定了必须允许小偏移。

**判定口径**：WebGL 上下文取到（`canvas.getContext("webgl2") || getContext("webgl")` 非空）→ 可自动化；取不到才记「不可自动化 + 原因 + 替代验证（截图 + 人工观感）」，**不标通过**。

---

## 5 证据采集：每例自动截图 + 日志 + junit

```python
@pytest.fixture(autouse=True)
def evidence(request, page):
    page._e2e_logs = []
    page.on("console", lambda m: page._e2e_logs.append(f"console[{m.type}] {m.text}"))
    page.on("pageerror", lambda e: page._e2e_logs.append(f"pageerror {e}"))
    yield
    failed = getattr(request.node, "rep_call", None) and request.node.rep_call.failed
    name = ("FAIL__" if failed else "") + request.node.name
    page.screenshot(path=f"{ARTIFACTS}/{name}.png", full_page=True)
    write_text(f"{ARTIFACTS}/{name}.log", "\n".join(page._e2e_logs))
```

配合 `pytest_runtest_makereport` 把 `rep_call` 挂到 `request.node`，失败时按 `FAIL__` 前缀截图，跑完先清历史失败证据再交付，避免旧红图冒充本轮结果。

---

## 6 可复用清单

- [ ] 环境变量门控 + 模块级 skipif 双层
- [ ] 前置 `/api/health` + `offline` 口径校验
- [ ] 选择器全部来自源码类名枚举表（附在测试文件头部注释）
- [ ] 异步列表用 `wait_for_function` 等数量
- [ ] 窄热区元素取内侧点拖拽
- [ ] Canvas 场景复用应用暴露句柄做世界→屏幕投影 + 多偏移重试
- [ ] autouse 证据夹具 + `rep_call` + `FAIL__` 前缀
- [ ] 一键脚本 `run_e2e.ps1`（默认 base URL / artifacts 路径 / junitxml）

---

## 7 本次落地的实际数字

- 用例：13 条（4 组场景），首轮 10 PASS / 3 FAIL，修 3 处后 13/13 PASS，耗时 37.44s。
- 全量回归：`pytest tests -q` → 269 passed / 13 skipped。
- 业务代码改动：0。
