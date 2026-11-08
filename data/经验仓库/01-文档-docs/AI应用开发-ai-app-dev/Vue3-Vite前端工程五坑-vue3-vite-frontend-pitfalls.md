# Vue 3 + Vite 前端工程五坑（含"构建通过但线上 404"）

> 场景：给一个已有 FastAPI 后端加 Vue 3 SPA（无组件库、无 UI 框架、手写 CSS 令牌 + ECharts 图表）。
> 结论先写：**`npm run build` 成功 ≠ 产物可用**；必须再起静态服务实测每个资源。本次 5 个坑里有 2 个是"构建全绿但页面白屏/样式丢失"级别。

---

## 坑 1（最坑）：`index.html` 里写 `/css/x.css` → 构建后 404，样式整站丢失

**现象**：`vite build` 零报错，`dist/index.html` 里 `<link rel="stylesheet" href="/css/tokens.css">` 原样保留；用 `vite preview` 打开页面全无样式，`/css/tokens.css` 返回的是 **index.html 本身**（SPA fallback，200 + `text/html`）。

**原因**：Vite 只处理**入口引用链**里的资源（`<script type="module" src="/main.js">` 及其 `import`）。以 `/` 开头的 `link href` 会被当作 **public 目录**资源（默认 `public/`），而你的 CSS 在项目根 `css/` 下 → 既不打包也不复制，直接失联。

**错法**：
```html
<!-- index.html -->
<link rel="stylesheet" href="/css/tokens.css" />
<link rel="stylesheet" href="/css/base.css" />
```

**正法**：全部挪进入口 JS，由打包器接管（顺序即层叠顺序）：
```js
// main.js
import './css/tokens.css'
import './css/base.css'
import './css/layout.css'
import './css/components.css'
import './css/charts.css'
```
**验收方法（关键，别只看 build 成功）**：
```python
# 起静态服务后逐资源实探，校验 content-type
assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
for a in assets:  # 必须 200 且 content-type 与后缀一致
```
本次实测：`/assets/index-*.css → text/css 38 KB`，内含 `--brand` 令牌与 `@font-face`，才算过。

---

## 坑 2：字体"本地打包"的正确姿势是 `@fontsource`，不是 `@import` 外链

需求写着"离线可用、无 CDN 请求"。手写 `@font-face { src: url(https://fonts.gstatic.com/...) }` 直接违反离线纪律，`@import url('https://fonts.googleapis.com/...')` 还多一次阻塞请求。

**做法**：
```powershell
npm i @fontsource/fira-sans @fontsource/fira-code
```
```js
// main.js —— 按字重按需引，别整包引
import '@fontsource/fira-sans/400.css'
import '@fontsource/fira-sans/500.css'
import '@fontsource/fira-code/400.css'
```
`@fontsource` 会把 woff2 复制进 `dist/assets/`，CSS 里自动生成 `@font-face`（含 `font-display: swap`）。本项目两族五字重约 5 片 × 46–50 KB，全本地。

**注意**：`@fontsource` 默认只含 latin/latin-ext 子集，**中文字形永远回退系统字体** —— 所以 `font-family` 必须写成 `"Fira Sans", "PingFang SC", "Microsoft YaHei", sans-serif`，否则中文会掉进浏览器默认 serif。

---

## 坑 3：ECharts 静态 import 与动态 import 混用 → 拆包失效 + 构建告警

按需注册是标准做法：
```js
import { init, use } from 'echarts/core'
import { BarChart, LineChart, PieChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
use([CanvasRenderer, BarChart, LineChart, PieChart, GridComponent, TooltipComponent, LegendComponent])
```
但我又在渲染函数里写了 `import('echarts/core')` 想"首屏不加载图表库"，Vite 直接告警：
> `echarts/core.js is dynamically imported but also statically imported, dynamic import will not move module into another chunk`

结果：图表库仍被塞进路由 chunk（`AskView-*.js` 547 KB），动态 import 白写。

**正法（二选一，别混）**：
1. 全静态 + `manualChunks` 单独包（本项目选这个，缓存友好、无瀑布请求）：
```js
// vite.config.js
build: { rollupOptions: { output: { manualChunks: {
  echarts: ['echarts/core', 'echarts/charts', 'echarts/components', 'echarts/renderers'],
} } } }
```
2. 全动态（`defineAsyncComponent` 包住图表组件），模块内不再有静态 import。

**效果对比（实测）**：`AskView` 547 KB → **26.85 KB**，`echarts` 独立 **519 KB（gzip 175 KB）**。

---

## 坑 4：SPA 静态托管下的资源校验盲区

`vite preview` 对**不存在的路径**返回 `index.html`（200 + `text/html`）而不是 404 —— 于是"探测脚本里 `status == 200` 就通过"会骗过你（坑 1 就是这么暴露的）。

**校验三件套**：状态码 + `content-type` + 字节数/内容特征。
```python
assert resp.headers['content-type'].startswith('text/css')
assert '--brand' in body      # 令牌确实进来了
assert '@font-face' in body   # 字体声明确实进来了
```

---

## 坑 5：JWT 密钥缺失是"静默 401"，用户会以为密码错了

后端 `token_secret` 为 `None` 时，签发函数抛 `AuthError` → `/api/auth/token` 返回 **401**。前端提示"用户名或密码错误"，实际密钥压根没配。

**fail-closed 是对的（绝不给默认密钥，否则可伪造令牌）**，但必须**大声**：
```python
def _warn_missing_secret(settings):
    if settings.token_secret:
        return
    logger.warning("DT_TOKEN_SECRET 未设置：/api/auth/token 将一律返回 401。请设置 ≥32 字节随机密钥后重启（见 .env.example）。")
```
配套：`.env.example` 里把它从「可选注释」提到**必填**位置，并给生成命令；README/交接文档的启动命令必须带上它 —— 否则接手人照着文档起服务，第一步登录就失败。

**CORS 白名单同批验证**（也是"看起来对其实没验"的典型）：
```python
# 允许的源
OPTIONS /api/ask  Origin: http://localhost:5173  → 200 + access-control-allow-origin: http://localhost:5173
# 不允许的源（必须拒绝，且不带 allow-origin 头）
OPTIONS /api/ask  Origin: http://evil.example    → 400 + 无 allow-origin
```
只测"允许的源能过"不够——很多配置错误的表现是**放行了所有人**（`allow_origins=["*"]` 或正则过宽），只测正向永远发现不了。

---

## 附带：一次"端口被占"的诊断顺序

起 `uvicorn --port 8000` 报 `[Errno 10048]`，但 `curl localhost:8000/api/health` 又有响应 → 说明**有旧进程占着端口**，你的探针其实打到了旧代码，结论全错。

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen |
  ForEach-Object { "$($_.OwningProcess) " + (Get-Process -Id $_.OwningProcess).ProcessName }
```
排查到端口被占 → **换端口重建实例**（`--port 8010`）再验证，不要 kill 不认识的进程。判断新旧实例的一个巧办法：让 health 返回 `__version__`，版本号对不上就是旧进程。

---

## 检查清单（下次直接照抄）

- [ ] `index.html` 里除入口 `<script type="module">` 外**不留任何 `/` 开头的资源引用**
- [ ] 字体走 `@fontsource`，`font-family` 带中文字体回退
- [ ] ECharts 要么全静态 + `manualChunks`，要么全动态，**不混用**
- [ ] build 后用静态服务逐资源探：状态码 + content-type + 内容特征
- [ ] 密钥类配置缺失 → 启动日志 warn + 文档必填，不放默认值
- [ ] CORS 同时验"允许的源 200"和"陌生源 400 且无 allow-origin"
- [ ] 端口冲突先查 PID，换端口验证，别 kill 陌生进程

---

**项目来源**：数据分析 Agent（Text2SQL）P7 前端落地，2026-10-25。
**适用**：任何 Vite + Vue SPA 配 Python 后端的组合（Next/Nuxt 的 `public` 语义不同，坑 1 不适用）。
