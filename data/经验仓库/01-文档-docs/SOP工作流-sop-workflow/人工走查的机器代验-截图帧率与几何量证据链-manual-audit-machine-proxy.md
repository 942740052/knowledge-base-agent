# 人工走查的「机器代验」：截图 / 帧率 / 几何量三类证据链（manual-audit-machine-proxy）

> 来源：企业知识库 Agent v1.20.2 审查轮（2026-11-05）。用户把测试计划里「只能人眼验」的项交给 AI 代做，产出 80 张截图 + 走查报告 + 待勾选清单。
> 适用：任何「视觉/动效/观感类验收」被排进审查轮、但排期不够人眼逐项看的场景。

---

## 1 核心结论：能代验什么，不能代验什么

| 可机器代验（有客观量） | 不能代验（只能人眼/真机） |
|---|---|
| 横向滚动条（`scrollWidth == clientWidth`） | 「好不好看」「顺不顺」「挤不挤」的主观感受 |
| 元素硬裁切（`getBoundingClientRect` 与容器求交） | 真实 GPU 渲染下的光影/材质（headless 多为 SwiftShader 软件渲染） |
| 元素重叠（导航矩形两两求交） | 触屏手势（滑动、长按、双指） |
| 底部输入区遮挡（`bottomGap`） | 真机屏幕刷新率下的流畅度 |
| 布局列数（卡片 `left` 去重计数） | 弱网/公网时延体感 |
| 动效宽度时间序列（逐帧采样） | 长时间浸泡（内存增长、显存回收） |
| 轮播透明度/位移时间序列 | 文案语义是否「得体」 |
| 帧率（`requestAnimationFrame` 计数） | —— |
| 快捷键/拖拽是否生效（行为前后状态 + 源码有无监听） | —— |

**铁律**：报告里**不得**因为「截了图、测了帧率」就写「视觉已验收通过」。必须单列局限声明。

---

## 2 做法：四类采集器

### 2.1 几何量采集（一次 evaluate，一次结论）

```js
// 在页面上下文中执行，返回 JSON
const de = document.documentElement;
const main = document.querySelector('.zk-page-main') || document.body;
const rects = [...document.querySelectorAll('.zk-nav > *')].map(el => {
  const r = el.getBoundingClientRect();
  return { cls: el.className, x: r.x, y: r.y, w: r.width, h: r.height };
});
// 两两求交 → 重叠即缺陷
const navOverlaps = [];
for (let i = 0; i < rects.length; i++)
  for (let j = i + 1; j < rects.length; j++) {
    const a = rects[i], b = rects[j];
    if (a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h)
      navOverlaps.push([a.cls, b.cls]);
  }
// 硬裁切：元素 scrollHeight 超出 clientHeight 且 overflow 不是 visible
const clipped = [...document.querySelectorAll('*')]
  .filter(el => {
    const cs = getComputedStyle(el);
    if (cs.overflow === 'visible' || cs.display === 'none') return false;
    return el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
  })
  .map(el => ({ cls: el.className, tag: el.tagName, sw: el.scrollWidth, cw: el.clientWidth }))
  .slice(0, 50);
return {
  vw: innerWidth, vh: innerHeight,
  docScrollW: de.scrollWidth, docClientW: de.clientWidth,
  mainScrollW: main.scrollWidth, mainClientW: main.clientWidth,
  overflowX: de.scrollWidth - de.clientWidth,
  rightOverflow: [...document.querySelectorAll('*')].filter(el => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.right > innerWidth + 1;
  }).map(el => el.className).slice(0, 20),
  ellipsis: [...document.querySelectorAll('*')].filter(el =>
    getComputedStyle(el).textOverflow === 'ellipsis').length,
  clipped, navOverlaps, navRects: rects,
};
```

**判读口径**：
- `docScrollW == docClientW` → 无横向滚动条（20 个页面全过才可写「无」）。
- `ellipsis` 非 0 **不等于缺陷**：单行省略是设计内行为，要区分「设计内省略」与「硬裁切」。
- `clipped` 为 0 才算无裁切；注意排除 `overflow: visible`。

### 2.2 逐帧截屏（动效观感）

```python
page.click(".zk-toggle")
for i in range(12):
    page.screenshot(path=f"B1-侧栏收起-{i+1:02d}.png")
    page.wait_for_timeout(50)
```

- 12 帧 × 50ms ≈ 600ms 窗口，足够覆盖 100–200ms 的 CSS 过渡。
- 同时每帧采一次宽度：得到「171.9 → 75.1 → 72」这类**时间序列**，比单张截图更能说明「有没有跳变」。
- 轮播这类周期动效，**先测周期**（透明度每 500ms 采一次，36 次 ≈ 18s），再截关键相位，别只在 600ms 里瞎截。

### 2.3 帧率采样（rAF）

```js
await new Promise(resolve => {
  let frames = 0;
  const t0 = performance.now();
  const tick = () => {
    frames++;
    if (performance.now() - t0 >= 10000) resolve();
    else requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
});
```

**必须记录渲染器**，否则数值会误导：

```js
const gl = canvas.getContext('webgl');
const ext = gl.getExtension('WEBGL_debug_renderer_info');
const renderer = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
// headless 常为 "ANGLE (...) SwiftShader driver" → 软件渲染，不能外推真机
```

### 2.4 行为验证（快捷键 / 拖拽）

- **快捷键**：操作前后各取一次「可观测状态」（`location.pathname`、导航项数、消息数、`document.activeElement.className`），有差异才算生效。
- **拖拽**：合成 `DragEvent` + `DataTransfer` + `File` 可以覆盖大部分场景；但若「无反应」，**必须回源码确认有没有 `drop/dragover/dataTransfer` 监听**，否则可能是合成事件的假阴性。源码全库无监听 → 可下定论「未实现」。

---

## 3 报告结构（用户真正要的形态）

1. **结论先行**：分级计数（阻断 / 影响使用 / 观感 / 待确认 / 已知未实现）+ 「必须你亲眼看」条数。
2. **每条三栏**：`已代验结论`（贴截图相对路径 + 具体数值）/ `仍需你人眼`（写明为什么机器判断不了）/ `建议动作`（最小修复一句话）。
3. **明细表**（抽检类）：问题 / 路由 / 耗时 / 是否对上原文 / 结论。
4. **局限声明**：用「能证明的 / 不能证明的」两栏写，结尾明确「不得转写为验收通过」。
5. **待勾选清单**：拆成「必须你亲眼看（你打勾）」「需要你拍板（是否修）」两节，每条一句话。

## 4 证据命名与落盘

```
docs/审查-review/vX.Y.Z-manual-audit/
  A1-1440x900-新对话.png      # 组-视口-页面
  B1-侧栏收起-01..12.png      # 组-动作-帧号
  C6-office-机柜简介卡.png
  E1-CtrlN-结果.png
  走查报告-manual-audit-vX.Y.Z.md
```

- 脚本与原始指标 JSON 放**仓库外**的临时目录（如 `_tmp_audit/`），不进 Git。
- Chrome MCP 的截图写不进项目目录，需要落盘时用 Playwright 直接写 `path`。

## 5 踩过的坑

1. **600ms 采样窗口看不出 16s 周期**：轮播必须先测周期，否则四张卡都显示 opacity 0，误判「轮播不工作」。
2. **首帧假空态**：切页后立刻截图会截到「暂无文档 0 篇 0 块 0 节」，真实数据 50ms 内替换——要按帧标注时间，不能当稳定态结论。
3. **合成拖拽的假阴性**：要先读源码确认有没有监听，再写「未生效」。
4. **截图目录里的旧图会骗人**：重截后必须覆盖同名文件，并在报告里写「第 N 帧」对应的行为，不然看图像对不上表。
5. **PowerShell 5.1 不能以引号字符串开头执行命令**：`"C:\path\python.exe" x.py` 会报「意外的标记」，要用 `& "C:\path\python.exe" x.py`。
