# flex 列布局里长列表把兄弟区压扁：`flex-basis:auto` 是元凶

> 沉淀于 2026-11-04 · 来源：企业知识库 Agent v1.20.0 管理端侧栏修复 · 分类：AI 应用开发 / 前端 CSS

## 一句话

在 `display:flex; flex-direction:column` 的容器里，**子项默认 `flex: 0 1 auto`**——
它的 `flex-basis` 是**内容高度**。滚动列表内容一旦很长（实测 50 条会话 = 2758px），
它会带着这个「基准高度」参与收缩分配，把**不该滚动的兄弟区一起压扁**。
解法不是调 `min-height` 补丁，而是给滚动区 **`flex: 1 1 0`**（基准 0）+ `min-height:0` + `overflow-y:auto`。

## 现象（可复现）

侧栏为 flex 列：品牌 → 导航（17 项）→ 会话标题 → 会话列表（50 条）。

| 度量 | 修复前 | 修复后 |
|---|---|---|
| `.zk-sess-area` clientHeight | **56px** | **179px**（保底 180） |
| `.zk-sess-area` scrollHeight | 2758px | 2758px（区内自滚） |
| 导航区高度 | 被反向压到 156px | 592px（889 高视口） |

表征还有两个：**列表首条被裁切**（因为容器比一条还矮）、**右缘出现异常竖条**（溢出被父容器裁切后的残影）。

## 根因

```css
/* ❌ 修复前 */
.zk-sess-area { flex: 1 1 auto; overflow-y: auto; }
```

`flex-basis:auto` ⇒ 基准 = 内容高度 2758px。
可用高度不足时，浏览器按 `flex-shrink` 分配**负空间**——
这个 2758px 的巨物按比例吃掉了几乎全部收缩量，**导航区反被挤到 156px**；
而会话区自身又因为 `overflow:auto` 只分到 56px 的可视高度。
**列表越长，兄弟区越惨**——和直觉相反。

```css
/* ✅ 修复后 */
.zk-nav-scroll {
  flex: 0 1 auto;      /* 导航按需自滚，不参与优先收缩 */
  min-height: 0;
  overflow-y: auto;
}
.zk-sess-area {
  flex: 1 1 0;         /* 基准 0：先按比例分剩余空间，再让内容在区内滚 */
  min-height: 180px;   /* 保底：至少看到约 3 条会话 */
  overflow-y: auto;
}
```

## 三个必须同时满足的条件

| 条件 | 不加会怎样 |
|---|---|
| `flex-basis: 0`（`flex: 1 1 0`） | 内容高度继续参与收缩，兄弟区被压 |
| `min-height: 0` | flex 项默认 `min-height:auto`，内容撑住不缩，滚动条不出现 |
| `overflow-y: auto` | 内容真正在**本区**滚动，而不是溢出到父容器 |

> `min-height: 180px` 是**产品层保底**（保证可用条数），不是布局修复本身。
> 只加 `min-height` 不加 `flex:1 1 0`，等于用「不许再压缩」掩盖分配失衡——列表再长会直接顶穿整栏。

## 验收方式（别只看一张截图）

1. **多视口高度**：889 / 768 / 900 三档量 `clientHeight / scrollHeight`，断言 `scrollHeight >= clientHeight >= 保底值`；
2. **首条完整性**：首条元素 `boundingBox.y >= 容器 y`，防「容器在但内容被裁」；
3. **收起态**：72px 下滚动区隐藏、无横向溢出（注意既有装饰性 `right:-3px` 拖拽条会造成 3px 假溢出，断言对象要选**内容区**而非整栏）；
4. **常规态**：260px 宽度不变，避免修高度把宽度搞坏。

## 什么时候不该这么做

- 列表**本身不该滚**、而是整页滚（如文章流）→ 用页面级滚动，不要套 `overflow:auto`；
- 需要「导航优先占位、会话区吃剩余」→ 反过来：导航 `flex:0 0 auto`，会话 `flex:1 1 0`，同样给 `min-height:0`。

**结论**：flex 列布局出现「某个区被莫名压扁」，先查该区的 `flex-basis` 是不是 `auto` 且内容超长，
再看 `min-height` 是否被默认 `auto` 卡住。**修分配，不修像素。**
