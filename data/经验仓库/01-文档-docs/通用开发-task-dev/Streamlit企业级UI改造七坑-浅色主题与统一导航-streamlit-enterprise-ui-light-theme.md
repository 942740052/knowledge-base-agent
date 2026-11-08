# Streamlit 企业级 UI 改造七坑：浅色主题 / 统一导航 / 按钮 CSS / 包裹组件 / 流式 rerun

> 创建日期：2026-10-22
> 最后更新：2026-10-22
> 关联模块：通用开发
> 沉淀来源：毕设「企业知识库 Agent」v0.6.0 企业级改版（原型级界面 → 规范企业级产品体验）
> 前置阅读：`Streamlit前端双端布局与主题切换坑-streamlit-two-end-layout-theming.md`（v0.5.2 的 5 坑，本文是其延续）

---

## 一、背景

原型级界面（深色 IDE 风格、拼凑的 CSS、各页面各写各的）要升级为**规范的企业级产品体验**：
统一浅色主题、统一设计语言、合并双导航、修权限安全缺陷、补核心交互。

这一轮踩了 7 个坑，**全部是 Streamlit 自身的渲染 / CSS 级联隐性约束**，不是 Python 逻辑问题：

1. 浅色主题下按钮渲染成**黑方块**；
2. 侧边栏导航文字**几乎隐形**；
3. 复选框渲染成**黑方块**（授权列整列看不见）；
4. 用 HTML 标签包裹 Streamlit 组件 → **卡片渲染成空白**；
5. CSS 选择器写 `> button` → **完全选不中**按钮；
6. 流式生成 + 「停止生成」按钮 → **永远停在"生成中"**；
7. `st.page_link` 选中态 → 靠 `disabled` 属性，**不是** `active` 类。

---

## 二、核心经验

### 2.1 坑 1：浅色主题下按钮变黑方块（CSS 选不中 + 主题色未覆写）

**现象**：切到浅色主题后，侧边栏的会话列表项、页面的「新建会话」按钮全部渲染成**纯黑方块**，
文字和图标都看不见。

**根因（两层叠加）**：

1. **选择器写错**。Streamlit 1.66 的按钮 DOM 实际是：

   ```
   .stElementContainer > .stButton > div > span.stTooltipHoverTarget > button
   ```

   `button` **不是** `.stButton` 的直接子元素，所以 `.stButton > button { ... }`
   **一条都选不中**（这是最隐蔽的部分——你写了 CSS 但它从没生效过，
   却看不到任何报错）。

2. **Streamlit 给 button 写了深色底**（`rgb(28,30,34)`）+ 浅色文字，
   这是 base 主题的值，跟你的 CSS 变量无关。浅色主题下不去覆写就是黑块。

**解法**：

```css
/* 注意：后代选择器，不是 > */
.stButton button, .stDownloadButton button {
  background: var(--panel) !important;
  color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
  border-radius: 8px !important;
}
/* 三态都要写：默认 / hover / disabled */
.stButton button:hover { background: var(--panel2) !important; color: var(--text) !important; }
.stButton button[kind="primary"] { background: var(--green) !important; color: #fff !important; border: none !important; }
.stButton button:disabled, .stButton button[disabled] { opacity: .55 !important; }
```

**通用铁律**：

> **Streamlit 的原生组件样式一律用「后代选择器 + `!important` + 三态覆写」**。
> 写 `>` 直连子选择器大概率选不中；只写默认态则 hover/disabled 会漏。

### 2.2 坑 2：侧边栏导航文字几乎隐形（硬编码浅色 + `color: inherit` 断链）

**现象**：导航项的图标和文字都是**极淡的灰白**，在浅色底上几乎看不见。

**根因**：Streamlit 给图标 span 写了**内联** `color="rgba(237,239,241,0.4)"`，
给文字的 `stMarkdownContainer > p` 也写了**硬编码**浅色——都是深色主题遗留。

**错误解法（先试了这个，没生效）**：

```css
a[data-testid="stPageLink-NavLink"] [data-testid="stMarkdownContainer"] p {
  color: inherit !important;   /* ← inherit 取的是父元素的计算值 */
}
```

`inherit` 取的是**父元素的计算值**。如果父元素自己还是硬编码浅色，
`inherit` 就会把那个浅色继承下来——**等于什么都没改**。

**正确解法**：让**每一层后代**都 `inherit`，最终落到锚点自身的颜色：

```css
a[data-testid="stPageLink-NavLink"] {
  color: var(--text2) !important;
}
a[data-testid="stPageLink-NavLink"] * {   /* ← 关键：全部后代 */
  color: inherit !important;
}
```

**通用铁律**：

> **改 Streamlit 组件的文字/图标颜色时，用 `父级选择器 * { color: inherit !important }`，
> 而不是逐层点名**。逐层点名会漏（实测漏了 `stMarkdownContainer > p` 那一层）。

### 2.3 坑 3：复选框 / 下拉框渲染成黑方块（Streamlit 1.66 改用 React Aria）

**现象**：文档管理页的「授权」列勾选框全是黑方块，整列语义完全丢失；
筛选器的下拉框是纯黑底，文字看不见。

**根因**：同坑 1——组件底色跟随 base 主题，浅色主题下没同步。

**额外难点**：**Streamlit 1.66 已经改用 React Aria 组件，不再是 baseweb**。
网上能找到的所有 `div[data-baseweb="checkbox"]` 选择器**全部失效**。

**实测 DOM（1.66）**：

```html
<!-- 复选框：可见方块是 label > div，隐藏 input 与之同级 -->
<div data-testid="stCheckbox"><label>
  <span style="clip:rect(0,0,0,0)"><input type="checkbox"></span>  <!-- 隐藏的真实 input -->
  <div class="st-emotion-..."></div>                              <!-- ← 可见方块，底色在这 -->
  <div data-testid="stWidgetLabel">…<p>选中</p></div>
</label></div>

<!-- 下拉框：React Aria ComboBox -->
<div data-testid="stSelectbox">
  <div class="react-aria-ComboBox"><div>…</div>   <!-- ← 触发器，底色在这 -->
</div>
```

**解法**：

```css
/* 复选框：可见方块 = label 下的非 label 容器 div */
[data-testid="stCheckbox"] label > div:not([data-testid="stWidgetLabel"]) {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
}
[data-testid="stCheckbox"] input[type="checkbox"] {
  accent-color: var(--green) !important;
}

/* 下拉框：React Aria ComboBox 触发器 */
[data-testid="stSelectbox"] .react-aria-ComboBox > div {
  background-color: var(--panel) !important;
  border-color: var(--border2) !important;
  color: var(--text) !important;
}
[data-testid="stSelectbox"] .react-aria-ComboBox svg { color: var(--text2) !important; }
```

> **通则**：Streamlit 大版本升级会换掉内部组件库，**别照抄旧版本的
> `[data-baseweb=...]` 选择器**。拿不准就 `outerHTML` 打出来看——
> 30 秒的事，比猜一小时值钱：

```python
page.evaluate("""() => {
  const cb = document.querySelector('[data-testid="stCheckbox"]');
  return cb ? cb.outerHTML.slice(0, 900) : 'none';
}""")
```

> **实测补充（1.66）**：
> - `st.pills` 渲染成 `stButtonGroup`，**选中态靠 `data-selected="true"`**——
>   **没有** `aria-pressed`，**也没有** `kind` 属性（按 `kind` 选选中态会失效）；
> - `st.button(type="primary")` 在 DOM 上确实是 `kind="primary"`，但 Streamlit
>   内置的 primary 是**红底** `rgb(255,75,75)`——被自己的品牌绿覆写时，
>   要连同 `:hover` 一起覆，否则 hover 时会闪回红色；
> - **`st.rerun()` 落在不收敛的条件分支里会让 AppTest 3 秒超时**
>   （`RuntimeError: AppTest script run timed out`）。写「检测到状态变化 →
>   改数据 → rerun」这类逻辑时，必须确认**改完之后条件会变假**，否则死循环。

> 排查这类问题的通用手法：**用 Playwright 读 `getComputedStyle`**，直接看
> 实际生效的 `background-color` / `color`，比肉眼猜快十倍：

```python
page.evaluate("""() => {
  const b = document.querySelector('[data-testid="stSidebar"] .stButton button');
  const cs = getComputedStyle(b);
  return {bg: cs.backgroundColor, color: cs.color};
}""")
```

### 2.3.1 附：表格列宽对齐的正解（量化依据）

**问题**：想用 HTML `<table>` 画表头 + `st.columns` 画数据行 → 列必然错位。

**正解**：**表头和数据行都用 `st.columns`，且权重完全相同**。
实测（1366px 视口，权重 `[0.5, 3.4, 0.9, 1.4, 1.5, 0.8]`）：
表头行与三行数据行的每列 x 坐标**逐列完全一致**（544 / 154 / 210 / 210 / 99）。
因为 Streamlit 两侧按同一套 flex 公式算列宽（`1 1 calc(占比% - 16px)`），
**天然对齐**。

> v0.5.2 曾手工复刻这个 flex 公式来对齐表头——**脆弱且易错**。
> v0.6.0 统一改成「表头 st.columns + 数据行 st.columns 同权重」，
> 删掉了手工公式，从此不会再错位。

### 2.4 坑 4：HTML 标签包裹 Streamlit 组件 → 内容被丢弃

**现象**：想做「登录卡片」，写成：

```python
st.markdown('<div class="login-card">', unsafe_allow_html=True)
st.text_input("用户名")
st.button("登录")
st.markdown("</div>", unsafe_allow_html=True)
```

结果**整张卡片渲染成空白**（只剩一个白框）。

**根因**：Streamlit 把每个 `st.markdown` 和每个 widget 渲染成**独立的块级元素**，
HTML 标签**不会跨块闭合**——开标签和闭标签分属两个 markdown 块，
浏览器把它们当兄弟节点，于是"卡片"里什么都没有。

**解法**：**markdown 只画纯装饰，组件样式用 CSS 选择器作用于它们所在的容器**。

```python
# 1) 页面级注入：作用于内容的唯一容器
st.markdown(
    "<style>"
    ".block-container > .stVerticalBlock {"
    "  background: var(--panel) !important;"
    "  border: 1px solid var(--border) !important;"
    "  border-radius: 12px !important;"
    "  padding: 32px !important;"
    "  box-shadow: 0 8px 32px rgba(16,24,40,.10) !important;"
    "}"
    "</style>",
    unsafe_allow_html=True,
)
```

> **怎么知道该选哪个容器？** 用 Playwright 探 DOM 层级，别猜：

```python
page.evaluate("""() => {
  const bc = document.querySelector('.block-container');
  const chain = []; let el = bc;
  for (let i = 0; i < 4 && el; i++) {
    chain.push({tag: el.tagName, testid: el.getAttribute('data-testid'),
                cls: (el.className||'').slice(0,50), children: el.children.length});
    el = el.parentElement;
  }
  return chain;
}""")
```

实测结果（可复用）：`.block-container`（`data-testid="stMainBlockContainer"`）
的**唯一子节点**是 `.stVerticalBlock`，所有内容都在它里面。

### 2.5 坑 5：`st.page_link` 的选中态靠 `disabled`

**现象**：想让当前页的导航项高亮，试了 `.active` 类、`aria-current`——都不生效。

**根因**：`st.page_link` 没有「当前页」参数。社区惯例是**给当前页传 `disabled=True`**，
再用 CSS 把 disabled 态画成高亮：

```python
st.page_link(page, label=label, icon=icon, disabled=(active == key), width="stretch")
```

```css
/* 当前页（disabled）→ 绿底 + 绿字 + 加粗 + 左侧绿竖条 */
a[data-testid="stPageLink-NavLink"][disabled] {
  background: var(--green-dim) !important;
  color: var(--green) !important;
  font-weight: 600 !important; opacity: 1 !important;
}
a[data-testid="stPageLink-NavLink"][disabled]::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px; width: 3px;
  background: var(--green); border-radius: 3px;
}
```

> 附：`st.page_link` **没有 `key` 参数**（传了直接 `TypeError`）；
> 它渲染成 `<a>`，而 `st.button` 渲染成 `<span role="img">`，两套 CSS 选择器不能混用。
> 页面没注册进 navigation 表时要 `try/except` 退化成禁用按钮。

### 2.6 坑 6：流式生成 + 「停止生成」按钮 → 永远停在"生成中"

**现象**：点击「停止生成」后，页面永远显示"正在生成回答…"，
要刷新才能看到结果。

**根因（两处）**：

1. **执行顺序错**。我最初把流式放在页面渲染**之后**：

   ```python
   with shell.open_layout(...):
       if st.session_state["generating"]:
           st.markdown("正在生成…")      # ← 先渲染"生成中"
       prompt = st.chat_input(...)
   # 下面才跑流式 —— 但这一轮已经渲染完了
   for chunk in gen: ...
   ```

   Streamlit 的一轮脚本里，**输出顺序 = 调用顺序**。先渲染"生成中"、
   后跑流式，用户这一轮看到的就是"生成中"；流式结果要到下一轮才显示，
   而下一轮又从"生成中"开始 → **死循环**。

2. **`st.rerun()` 在流式循环里**。我写了 `for chunk in gen: ...; st.rerun()`，
   想靠 rerun 刷新流式气泡。结果 rerun 会**丢弃整个生成器**，
   下一轮从满的生成器重新开始 → 永远转圈。

**解法：把生成逻辑放到布局渲染之前，并拆成两轮**：

```python
# ① 本轮开头：若上一轮标记了要生成，先把答案跑出来
_pending = st.session_state.get("pending_question")
if st.session_state.get("generating") and _pending:
    _run_generation(_pending)          # 同步跑完流式，结果写进 messages

# ② 再渲染布局（此时已有最终答案）
with shell.open_layout(...):
    flow = st.empty()
    _render(flow)
    prompt = st.chat_input(...)
    if prompt:
        st.session_state["messages"].append({...})
        st.session_state["pending_question"] = prompt
        st.session_state["generating"] = True
        st.rerun()                     # 下一轮跑生成
```

**「停止生成」怎么实现**：Streamlit 的按钮回调在**本轮脚本结束后**才触发，
所以「停止」不可能中断正在跑的同一个生成器。务实做法是：

```python
# 按钮回调里只置标记 + rerun
if st.button("停止生成"):
    st.session_state["stop_requested"] = True
    st.rerun()

# 生成循环里每步检查标记
for chunk in gen:
    full += chunk
    if st.session_state.get("stop_requested"):
        break                          # 下一轮进来时就能跳出
```

已生成的部分保留，并在末尾追加「（回答已被用户中断）」。

> **通用铁律**：
> ① Streamlit 的**输出顺序 = 代码调用顺序**，流式内容必须在**占位容器**里更新，
>    不能靠 rerun 刷；
> ② **绝不在 `for` 循环里调 `st.rerun()`**——会丢生成器；
> ③ 「中断长任务」只能做成「标记 + 下轮跳出」，做不到真正的抢占式中断。

### 2.7 坑 7：双导航并存是"导航分组混乱"的根因

**现象**：规格说「导航分组混乱」，但看代码每项都有分组、样式也对。

**根因**：不是分组**逻辑**错，是**两套导航并存**——
「活动栏（rail 52px，只放 3 个图标）」+「侧边栏（248px，放全部项）」。
用户要在两处找功能，视觉上又都是"导航"。

**解法**：**删掉活动栏，合并成单侧边栏**（问答区 / 管理区分组），
两端共用同一套导航：

```
问答区
  问答
  会话列表
──────────  (分割线)
管理区
  文档管理
  用户与权限
  知识库空间
  运行日志
──────────
[头像] boss        [主题切换]
       admin · 全库可见
[退出登录]
```

顺带的好处：回到「原生 sidebar + 主区」两栏结构后，**Streamlit 自带的侧边栏折叠**
（Collapse sidebar）直接可用，不用自己实现。

---

## 三、可直接复用的「浅色企业主题」令牌

```python
THEMES["light"] = {
    "bg":      "#F5F7FA",   # 页面底
    "panel":   "#FFFFFF",   # 卡片
    "panel2":  "#F0F2F5",   # 次级面 / hover
    "border":  "rgba(16,24,40,.08)",
    "border2": "rgba(16,24,40,.14)",
    "text":    "#1B1E21",   # 正文
    "text2":   "#5B6167",   # 次级
    "text3":   "#8A9199",   # 辅助
    "green":   "#00A16F",   # 品牌主色
    "green_dim": "rgba(0,161,111,.08)",
}
```

配套的三级字体 + 统一圆角 + 统一间距（企业级"设计令牌"思路）：

| 令牌 | 值 | 用途 |
|---|---|---|
| 页面标题 | 16px / 600 | 每页唯一主标题 |
| 次级标题 | 14px / 500 | 卡片标题、分组名 |
| 正文 | 13px | 表格、列表、表单值 |
| 辅助文字 | 12px / 灰 | 时间、说明、来源 |
| 圆角 | 8px（卡片 12px，胶囊 20px） | 统一 |
| 间距 | 模块 24px / 内边距 16px / 行高 40px | 统一 |
| 阴影 | `0 1px 3px rgba(16,24,40,.06)` | 卡片 |

---

## 四、清单（做 Streamlit 浅色主题改造时照着查）

- [ ] 按钮用**后代选择器** `.stButton button`（不是 `>`），并写齐**三态**
- [ ] 改文字/图标颜色用 `父级 * { color: inherit !important }`（不是逐层点名）
- [ ] checkbox / radio / switch 的各态底色显式覆写（**1.66 用 React Aria，
      不是 baseweb**——先打 `outerHTML` 确认结构再写选择器）
- [ ] selectbox 的 ComboBox 触发器底色 + 图标色显式覆写（浅色主题下默认是黑底）
- [ ] 侧边栏 `st.page_link` 选中态 = `disabled` 属性
- [ ] **不用 HTML 标签包裹 Streamlit 组件**；样式用 CSS 作用于容器
- [ ] 容器选择器**用 Playwright 探 DOM 确认**，别猜
- [ ] 流式内容在**占位容器**里更新；**不在循环里 `st.rerun()`**
- [ ] 「中断长任务」= 标记 + 下轮跳出
- [ ] `st.context.theme` 与 CSS 变量**同步**（原生组件底色才跟着变）
- [ ] 深色主题保留为可切换备选（`DEFAULT_THEME` 常量控制默认值）
- [ ] 验证手段：Playwright + `getComputedStyle` + `outerHTML` + 截图，别靠肉眼

> **做 Streamlit 浅色主题改造的通用排查姿势**：
> 1. 先把原生主题切过去（`st.context.theme = {"base": "light", ...}`）——
>    这解决**大部分**原生组件底色问题；
> 2. 剩下的黑块/撞色，逐个用 `outerHTML` + `getComputedStyle` 定位，
>    **确认 DOM 结构后再写选择器**（别照抄网上的 baseweb 写法）；
> 3. 每改一次就**重新截图**确认，不要攒着改。

---

## 五、关联

- 上一轮：《Streamlit 前端双端布局与主题切换五坑》——v0.5.2 的路由 / page_link 签名 /
  CSS 误伤 / 原生主题残留 / 窄列图标，本文是其延续
- 项目侧：`D:\学习\企业知识库Agent-knowledge-base-agent`
  - `src/web/design.py`（设计系统）、`src/web/nav.py`（统一导航）、`src/web/theme.py`（双主题）
  - LLD `docs/设计-design/详细设计说明书-lld.md` §1.10.2
