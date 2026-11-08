# Streamlit 前端精修十一坑 — 设计令牌统一与自绘全局布局

> **来源项目**：企业知识库 Agent（`D:\学习\企业知识库Agent-knowledge-base-agent`），v0.7.0 前端第二轮精修
> **技术栈**：Python 3.14 + Streamlit 1.66 + Playwright（浏览器实测）
> **一句话结论**：Streamlit 做企业级前端，「令牌统一」比「写 CSS」重要；自绘全局布局的真正成本不在样式，而在**拿到稳定的 DOM 钩子**。

---

## 背景：为什么第二轮还要再改

v0.6.0 已经做过「企业级前端改版」（设计系统 + 统一导航 + 浅色默认主题），
v0.7.0 收到的是一份更细的重设计规格（统一设计语言 / 重建布局框架 / 逐页精修）。
回头看，v0.6.0 留下三个真问题，正好对应本轮八坑的根因：

1. **令牌没有真正统一** —— 登录页与内页的绿色**有色差**（两套主题各写各的主色）；
2. **全局布局没有框架** —— 没有顶部栏，用户信息塞在侧边栏底部；
3. **视觉调试感重** —— 顶栏是一堆描边 chip，像日志不像界面。

**教训**：设计系统只写「有 CSS 变量的地方」不够，**令牌必须是一张表**（颜色 + 结构 + 动效），
页面一律引用变量；两套主题共用同一份「结构令牌」，颜色令牌才分深浅。

---

## 十一坑详解

### 坑 1：HTML 标签包不住 Streamlit 组件

`st.markdown("<div class='x'>…</div>")` 里的 widget **不会**被包进 div——
标签被丢弃、widget 掉出容器、布局错位。这是 v0.6.0 就踩过的老坑，v0.7.0 又踩一次。

**正解：用 `st.container(key=...)` 拿稳定钩子。**

```python
with st.container(key="topbar"):      # → DOM 上得到 class="st-key-topbar"
    ...                                # 再用 CSS 定位整块
```

```css
.st-key-topbar {
  position: fixed !important; top: 0; left: 0; right: 0; z-index: 9999;
  height: 48px !important; display: flex !important; align-items: center !important;
}
```

**原则不变**：markdown 只画**纯装饰**（图标、色块、装饰文字），
组件样式用 CSS 选择器作用于**其所在容器**。

> 附：Streamlit 1.66 的 `st.container(key=...)` 与 `st.button(key=...)` **共用同一个 key 命名空间**，
> 同名会抛 `StreamlitDuplicateElementKey`——容器和按钮的 key 要错开前缀。

---

### 坑 2：自绘 fixed 顶栏被 Streamlit 自带的 `stHeader` 盖住

表现极隐蔽：**按钮完全点不动**（点了没反应，但 DOM 元素在、样式也对）。
用 `elementFromPoint` 一查，命中的是 `<header data-testid="stHeader">`——
它是 fixed 顶层元素，z-index 比自绘顶栏高。

```css
[data-testid="stHeader"] { z-index: 10 !important; pointer-events: none !important; }
[data-testid="stHeader"] * { pointer-events: none !important; }
.st-key-topbar { z-index: 9999 !important; }
```

**排查心法**：「元素可见、样式正确、但点不动」→ 优先怀疑 **遮挡**，
用 `document.elementFromPoint(按钮中心x, 按钮中心y)` 看命中谁，比读 CSS 更快。

---

### 坑 3：`st.popover` 触发钮在浅色主题下是**黑方块**

`st.popover("改角色", key=...)` 渲染的触发钮带 Streamlit 自己的深色底
（`rgb(28,30,34)`），浅色主题下就是一个突兀的黑块。

```css
.stPopover button, [data-testid="stPopover"] button {
  background: var(--panel) !important;
  color: var(--text2) !important;
  border: 1px solid var(--border2) !important;
  border-radius: var(--radius-comp) !important;
}
```

**规律**：Streamlit 1.66 里**所有**自带的按钮族（`stButton` / `stDownloadButton` /
`stPopover` / `st.form_submit_button`）都要单独覆写，
且必须显式写**三态**（默认 / hover / disabled）——只覆写默认态会渲染成黑块。

---

### 坑 4：CSS 变量没登记 → 整条 `transition` 静默失效

页面里到处写 `transition: all var(--dur) var(--ease)`，
但 `theme.py` 的结构令牌表**漏登记了 `--dur` / `--ease`** →
变量未定义 → **整条 transition 声明被丢弃**（不是报错，是静默失效）→
hover 显隐变成"瞬间出现"而不是"淡入"。

**排查心法**：CSS 里 `var(--x)` 拼错**不会报错**，只会让那条声明消失。
凡是用了变量的地方，变量必须在令牌表里**登记**，并写一条单测锁住：

```python
def test_motion_tokens_registered(self):
    from web import design
    from web.theme import _STRUCT
    assert _STRUCT["dur"] == design.DUR      # 两边必须一致
    assert _STRUCT["ease"] == design.EASE
```

**建议**：Python 侧的常量（`design.DUR`）与 CSS 侧登记的值（`theme._STRUCT`）
**双向断言**，否则改一边忘了另一边就是静默 bug。

---

### 坑 5：`st.dialog` 里的 `st.rerun()` 不生效 → 取消按钮点了没反应

二次确认弹窗里写：

```python
if st.button("取消"):
    st.session_state.pop("_confirm_req", None)
    st.rerun()          # ← 在 dialog 场景下不生效，弹窗纹丝不动
```

而且 `_confirm_req` 还留在 session 里 → **下次任意 rerun 弹窗又弹回来**。

**正解：用 `on_click` 回调，不要 `if button + rerun`。**

```python
def _on_cancel():
    st.session_state.pop("_confirm_req", None)
    st.session_state["_confirm_result"] = False

st.button("取消", key="_confirm_cancel", on_click=_on_cancel)
```

回调在脚本重跑**之前**执行，不需要手动 rerun，dialog 场景下行为稳定。

---

### 坑 6：session key 撞 Streamlit 的 widget key → 写值被拒

```python
st.button("确认", key="_confirm_ok")            # 按钮的 widget key
st.session_state["_confirm_ok"] = True          # ← StreamlitValueAssignmentNotAllowedError
```

Streamlit **禁止**往 widget key 对应的 session_state 槽位写值。

**正解**：结果写另一个 key（`_confirm_result`），与 widget key 错开。

---

### 坑 7：`st.rerun()` 无条件调用 → 死循环

`request_confirm()` 内部 `st.rerun()`，如果它在**每轮都无条件执行**的路径上
（如 fragment 局部重跑），会陷入 rerun 死循环（AppTest 直接抛 `RuntimeError`）。

**正解：幂等保护**——已有待处理请求就不再 rerun。

```python
if st.session_state.get("_confirm_req"):
    return                      # 等用户处理，别再 rerun
st.session_state["_confirm_req"] = {...}
st.rerun()
```

---

### 坑 8：AppTest 的元素 API 与直觉差很多

写单测时踩了一串：

| 直觉写法 | 实际 | 说明 |
|---|---|---|
| `at.radio[0].select("admin")` | `at.radio[0].set_value("admin")` | Radio **没有** `select` 方法 |
| `at.tabs[0].label` | `at.tabs[0].proto.label` | `Tab.label` 为空；`proto` 是 protobuf `Block.Tab`，**用属性访问**，没有 `.get()` |
| popover 触发钮能取到 | 取不到 | `st.popover` 的触发钮**不暴露**为 `at.button` 元素；要用 `at.get_by_key("rolebtn_1")` 拿，`.proto.popover.disabled` 读禁用态 |
| `st.tabs` 一定有 tab 元素 | 条件渲染 | 内容为空时 tab 根本不渲染（要先造数据） |
| `st.container(key=X)` 与 `st.button(key=X)` | **会撞** | 两者**共用同一个 key 命名空间** → `StreamlitDuplicateElementKey`；容器与按钮要用不同前缀（如 `rolebox_` / `rolebtn_`） |

**正解：写测试前先探针。** 拿一段 20 行的脚本把 `dir(element)` /
`dataclasses.fields(element)` 打出来，比猜快十倍：

```python
import dataclasses
print([f.name for f in dataclasses.fields(radio)])
print(getattr(tab.proto, "label", None))
```

**对「不可取的控件」的降级断言**：防自锁（不能改自己的角色）这类断言，
不要去抠 DOM 属性，改用**端到端结果**判定——
「试着改自己的角色 → 走完整确认链路 → 查 db，role 没变」。

### 坑 9（补充）：`st.dialog` 里的按钮要用 `on_click` 回调

补记（初版记成了「`st.rerun()` 不生效」，更准确的根因是**回调 vs 手动 rerun**）：

```python
def _on_cancel():
    st.session_state.pop("_confirm_req", None)

st.button("取消", key="_confirm_cancel", on_click=_on_cancel)
```

回调在脚本重跑**之前**执行，不需要手动 `st.rerun()`，dialog 场景下行为稳定。
若写成 `if st.button(...): ...; st.rerun()`，在 dialog 里点击后弹窗会**纹丝不动**。

### 坑 10（补充）：`st.container(key=)` 与 `st.button(key=)` 共用 key 命名空间

同一页面里给容器和按钮起**相同**的 key → `StreamlitDuplicateElementKey`。
约定**不同前缀**：容器 `docrow_{i}` / `rolebox_{uid}`，按钮 `docact_{i}` / `rolebtn_{uid}`。

### 坑 11（补充）：`st.expander` 摘要条自带深色底

浅色主题下权限树的折叠区是**突兀黑块**。`design.py` 统一覆写：

```css
.stExpander { border: 1px solid var(--border) !important;
              background: var(--panel) !important; }
.stExpander summary, .stExpander [data-testid="stExpanderHeader"] {
  background: var(--panel2) !important; color: var(--text) !important; }
```

**同族需单独覆写的还有** `st.popover` 的触发钮（黑方块）——见坑 3。

---

## 附：v0.7.0 沉淀的令牌表（可直接抄）

```python
# 颜色（深浅两主题共用主色；颜色令牌分深浅）
green = "#10B981"      # 翡翠绿，hover #059669，禁用 #6EE7B7
bg     = "#F8FAFC"     # 页面底
panel  = "#FFFFFF"     # 卡片
panel2 = "#F1F5F9"     # 次级面
border2= "#CBD5E1"     # 描边
text2  = "#64748B"     # 次级文字
text   = "#1E293B"     # 正文
warn   = "#F59E0B"     # 仅用于状态提示
err    = "#EF4444"     # 仅用于状态提示

# 结构（两主题同值）
radius_card = "8px"    # 卡片/弹窗
radius_comp = "6px"    # 按钮/输入框
radius_tag  = "4px"    # 标签
shadow_1 = "0 1px 3px 0 rgba(0,0,0,.08)"    # 默认
shadow_2 = "0 4px 12px 0 rgba(0,0,0,.10)"   # 悬浮
shadow_3 = "0 20px 48px 0 rgba(0,0,0,.18)"  # 模态
font = 'Inter, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif'
dur  = "180ms"
ease = "cubic-bezier(0.16, 1, 0.3, 1)"     # ease-out 变体
```

字号四级：`16px/500`（H1，行高 24）· `14px/500`（H2，行高 22）·
`14px/400`（正文，行高 20）· `12px/400`（辅助，行高 18）。

---

## 三条可复用的纪律

1. **令牌是一张表，不是一堆 CSS**——颜色 + 结构 + 动效全登记，页面只引用变量；
   两套主题共用结构令牌，**主色也共用**（避免登录页与内页色差）。
2. **自绘全局布局的成本在「钩子」不在「样式」**——
   `st.container(key=...)` 拿 `.st-key-*`，再用 CSS 定位；先解决遮挡再谈好看。
3. **「点不动」先查遮挡，「不生效」先查变量，「点了没反应」先查回调**——
   三类症状对应三个根因，排查顺序固定，别一上来就改样式。

---

## 关联

- 前置经验：[Streamlit企业级UI改造七坑-浅色主题与统一导航](./Streamlit企业级UI改造七坑-浅色主题与统一导航-streamlit-enterprise-ui-light-theme.md)（按钮 DOM 嵌套 / `color: inherit` 断链 / 复选框与下拉框的 React Aria 结构）
- 关联经验：[StreamlitAppTest单测三坑](./StreamlitAppTest单测三坑-streamlit-apptest-pitfalls.md)（AppTest 基础坑）
