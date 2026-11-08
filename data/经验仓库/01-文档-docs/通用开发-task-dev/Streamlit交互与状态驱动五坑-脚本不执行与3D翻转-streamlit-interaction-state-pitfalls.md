# Streamlit 交互与状态驱动五坑 — 脚本不执行 / 3D 翻转 / 隐藏面拦截

> **来源项目**：企业知识库 Agent（`D:\学习\企业知识库Agent-knowledge-base-agent`），v0.8.0 前端第三轮精修
> **技术栈**：Python 3.14 + Streamlit 1.66 + Playwright（浏览器实测）
> **一句话结论**：Streamlit 做交互，**别写 JS**——交互入口用原生 widget，视觉状态用 **server 端 class** 驱动；3D 翻转这类「纯视觉」效果靠 CSS 定位兄弟节点实现。

---

## 背景

v0.8.0 的需求里有两条特别棘手：

1. **登录页 3D 翻转卡片**——正面登录、背面注册，点击底部入口沿 Y 轴 180° 翻转，
   带 `perspective: 1200px` 与 0.6s 缓动；
2. **胶囊式分段控件**（日志级别筛选）——选中态要实心色底白字。

两条都需要「点击后改变视觉状态」。第一版我用了 `<script>` 绑定事件——**点了没反应**。
这一轮踩出 5 个坑，其中 3 个是「静默失败」型（不报错、但功能不工作）。

---

## 坑 1：`<script>` 不会被执行——**静默失败**

**症状**：DOM 里能看到脚本文本，但 `window.__zhiku_flip` 是 `undefined`；
点按钮毫无反应，**控制台无报错**。

**根因**：Streamlit 用 `innerHTML` 插入 markdown 内容，而 **`innerHTML` 插入的
`<script>` 标签不会执行**（这是浏览器安全规范，不是 Streamlit 的 bug）。

```python
# ❌ 无效：DOM 里有，但永远不执行
st.markdown("<script>document.querySelector('#x').onclick = fn;</script>",
            unsafe_allow_html=True)
st.html("<script>...</script>")   # 同样无效
```

**正解：交互入口用原生 widget，视觉状态用 server 端 class。**

```python
# ① 交互入口：原生 st.button（能触发 rerun）
if st.button("立即注册", key="to_register"):
    st.session_state["login_face"] = "back"
    st.rerun()

# ② 视觉状态：把状态编进 container key → 拿到稳定 class 钩子
with st.container(key=f"flip_card_{st.session_state['login_face']}"):
    ...
```

```css
/* ③ CSS 按 class 命中 → 背面态旋转 */
.st-key-flip_card_back > [data-testid="stLayoutWrapper"] { transform: rotateY(180deg); }
```

**推广**：任何「点了之后视觉要变」的需求，在 Streamlit 里都是
「**按钮改 session → session 编进 container key → CSS 命中 class**」三步。
分段控件的选中态同理：

```python
with st.container(key=f"seg_{name}_{'on' if cur else 'off'}"):
    st.button(level, key=f"log_seg_{level}")
```

> **如何快速证伪**：`page.evaluate("typeof window.__yourFlag")`
> —— 返回 `undefined` 就说明 script 没执行。别在 CSS 里瞎调。

---

## 坑 2：隐藏的那一面会**拦截点击**

**症状**：两面叠放，视觉上只看到正面（背面 `visibility: hidden`），
但正面的按钮**点不动**；`document.elementFromPoint(按钮中心)` 命中的是
**隐藏面的父容器**。

**根因**：`visibility: hidden` 只让元素**不显示**，但它的盒子**仍参与命中测试**。
叠放场景下，隐藏面铺满整卡 → 把下面的正面全挡住了。

**正解**：`visibility` 与 `pointer-events` **必须成对**。

```css
.st-key-flip_card_front .st-key-flip_back,
.st-key-flip_card_front .st-key-flip_back * {
  visibility: hidden !important;
  pointer-events: none !important;   /* ← 少了这行就点不动 */
}
```

**还要注意**：隐藏面的**父容器**（`stLayoutWrapper`）也要禁：

```css
.st-key-flip_card_front > [data-testid="stLayoutWrapper"]:has(.st-key-flip_back) {
  pointer-events: none !important;
}
```

（`:has()` 是现代 CSS，Chrome 105+ / Edge 105+ 支持，Streamlit 1.66 的目标浏览器没问题。）

---

## 坑 3：3D 翻转的 DOM 层级不是「一个 div 两个子 div」

**症状**：按「一个容器 + 两个子 div」的常规写法，CSS 选择器全部不命中——
`getComputedStyle` 显示 `position: static`，`elementFromPoint` 命中错误的元素。

**根因**：Streamlit 的 `st.container(key=...)` 渲染出来是
`stVerticalBlock`，而**每个** container 在 DOM 里是**独立的 `stLayoutWrapper`**。
所以 `st.container` 嵌套出来的是：

```
div.st-key-flip_card_front
├── div[data-testid="stLayoutWrapper"]   ← 正面这一面
│   └── div.stVerticalBlock.st-key-flip_front
└── div[data-testid="stLayoutWrapper"]   ← 背面那一面
    └── div.stVerticalBlock.st-key-flip_back
```

**正解**：把两个 wrapper 绝对定位叠放，再各自转正/反转。

```css
.st-key-flip_card_front > [data-testid="stLayoutWrapper"] {
  position: absolute !important; inset: 0;
  transform-style: preserve-3d;
  transition: transform .6s cubic-bezier(0.4, 0, 0.2, 1);
}
.st-key-flip_card_front .st-key-flip_front,
.st-key-flip_card_front .st-key-flip_back {
  position: absolute !important; inset: 0;
  backface-visibility: hidden;
}
```

**调试心法**：动手写 CSS 前，先把 DOM 树打出来——

```javascript
const walk = (el, d) => { for (const k of el.children) {
  console.log(d, k.tagName, k.getAttribute('data-testid'),
              (k.className||'').toString().slice(0,50));
  walk(k, d+1); } };
```

比猜选择器快十倍。

---

## 坑 4：背面要**自身再转 180°**才能把镜像文字转正

**症状**：背面渲染出来了，但**文字是镜像的**（左右反了）。

**根因**：父容器 `rotateY(180deg)` 会把整个子树**沿 Y 轴翻转**（含文字）。
`backface-visibility: hidden` 只让「背对镜头」的那一面消失，不会把文字转正。

**正解**：背面自身再转 180°，两次旋转抵消。

```css
.st-key-flip_card_back .st-key-flip_back { transform: rotateY(180deg); }
```

另外 `backface-visibility` 要**同时给子元素**——子元素独立成层时父级的不生效：

```css
.st-key-flip_card_front .st-key-flip_front *,
.st-key-flip_card_front .st-key-flip_back * {
  backface-visibility: hidden;
}
```

---

## 坑 5：输入框外壳自带**黑底**（不是按钮，是外壳）

**症状**：密码框右侧的「眼睛」按钮周围是一块突兀的**黑色方块**，
浅色主题下非常刺眼。改按钮的样式**没用**。

**根因**：Streamlit 1.66 的输入框结构是：

```
div[data-testid="stTextInput"]
└── div.react-aria-TextField
    └── div[data-testid="stTextInputRootElement"]   ← 这个自带 rgb(22,24,27) 深色底
        ├── input[data-testid="stTextInputField"]
        └── (眼睛图标)
```

黑底在 **`stTextInputRootElement`** 上，不在按钮上。

**正解**：把外壳底色改成面板色，眼睛图标改成内嵌透明。

```css
[data-testid="stTextInputRootElement"] {
  background: var(--panel) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-comp) !important;
  overflow: hidden !important;
}
[data-testid="stTextInputRootElement"] input {
  background: transparent !important; border: none !important;
}
[data-testid="stTextInputRootElement"] [data-testid="stIconMaterial"] {
  background: transparent !important; color: var(--text3) !important;
}
```

**通用规律**：Streamlit 1.66 的「黑块」有**三处**来源，排查顺序固定：

| 黑块位置 | 选择器 | 修法 |
|---|---|---|
| 按钮 | `.stButton button` | 覆写 background |
| popover 触发钮 | `.stPopover button` | 覆写 background |
| **输入框外壳** | `[data-testid="stTextInputRootElement"]` | 覆写 background |
| expander 摘要条 | `.stExpander summary` | 覆写 background |
| 复选框 | `label > div`（React Aria） | 自绘 |

---

## 附：v0.8.0 沉淀的「状态驱动」配方

```
用户点击
   ↓
原生 st.button（唯一能触发 rerun 的东西）
   ↓
改 st.session_state
   ↓
st.rerun()
   ↓
把状态编进 st.container(key=f"..._{'on' if cond else 'off'}")
   ↓
拿到 .st-key-xxx_on / .st-key-xxx_off 钩子
   ↓
CSS 按 class 命中 → 视觉状态
```

**全程零 JS**。这个配方能覆盖绝大多数「点击后样式要变」的需求：
分段控件选中态、卡片选中态、Tab 替代、展开/折叠、3D 翻转方向。

---

## 关联

- 前置经验：[Streamlit前端精修十一坑-设计令牌与自绘布局](./Streamlit前端精修十一坑-设计令牌与自绘布局-streamlit-frontend-refinement-pitfalls.md)（按钮 DOM 嵌套 / `color: inherit` 断链 / CSS 变量静默失效 / AppTest 元素 API）
- 关联经验：[StreamlitAppTest单测三坑](./StreamlitAppTest单测三坑-streamlit-apptest-pitfalls.md)（AppTest 基础坑）
