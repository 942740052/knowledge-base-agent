# Streamlit AppTest 单测三坑：form 不可交互 / switch_page 未注册异常 / 相对路径解析

> 沉淀日期：2026-10-21（毕设知识库 Agent v0.5.0 Web 前端测试时发现）
> 适用场景：用 `streamlit.testing.v1.AppTest` 给 Streamlit 应用写自动化测试（`AppTest.from_file`）

## 一、坑 1：st.form 内的 widget 在 AppTest 中不可交互

### 现象

登录页用 `st.form` 包裹用户名/密码输入框 + `st.form_submit_button`，测试里：

```python
at = AppTest.from_file("login.py")
at.text_input(key="name").set_value("zhangsan")   # 看起来设上了
at.run()
at.button(key="login_submit").click().run()        # 点击提交
# 结果：读到的 name 是空串 → 报「用户名不能为空」
```

### 根因

Streamlit 的 `st.form` 语义是「表单内所有 widget 的修改**只在点击提交按钮那一刻才生效**」（批量提交）。AppTest 的 `set_value` 只是改 widget 内部状态，**不触发 form 的提交**，所以 `click(submit_button)` 时表单读到的仍是初始值（空）。

### 解决

**页面侧**：不用 `st.form`，改用普通 widget + 按钮，或用 `on_change` 回调。测试与体验等价（按钮/回车都能触发）：

```python
# 登录页改造（v0.5.0 实际方案）
st.text_input("用户名", key="login_name")
st.text_input("密码", key="login_pwd", type="password", on_change=_try_login)  # 密码框回车即登录
if st.button("登 录", key="login_submit"):
    _try_login()
```

**测试侧**：`set_value` 后 `run()`，再断言 `session_state` 或 `error/success` 元素。

## 二、坑 2：switch_page 未注册页抛 StreamlitPageNotFoundError

### 现象

页面里有登录守卫 `if not user: st.switch_page("login")`。AppTest **单页跑**（只 `from_file("chat.py")`，没有 `st.navigation` 上下文）时，目标页从未被 `st.Page` 注册，直接抛：

```
StreamlitPageNotFoundError: Could not find page: `pages/chat.py`.
Only pages previously defined by st.Page and passed to st.navigation are allowed.
```

### 根因

`st.switch_page` 只能跳到「当前 app 已注册的页面」。AppTest 单页加载时没有主入口 `app.py` 的 `st.navigation` 注册表，任何 `switch_page` 都无目标可跳。

### 解决

守卫统一走**容错跳转**（正常运行时跳页，AppTest 时兜底 stop）：

```python
def switch_or_stop(page: str) -> None:
    try:
        st.switch_page(page)
    except Exception:  # 未注册页面仅存在于 AppTest/单页直跑形态
        st.stop()
```

页面顶部已登录重定向、未登录守卫、admin 守卫全部改走它。

## 三、坑 3：AppTest.from_file 的相对路径按「调用文件」解析

### 现象

```python
# tests/test_web.py 里
AppTest.from_file("src/web/pages/login.py")   # 报 FileNotFoundError
# 实际报错路径：D:\...\tests\src\web\pages\login.py
```

### 根因

`AppTest.from_file` 的相对路径**不是按测试进程 cwd 解析，而是按「调用 from_file 的那个 Python 文件所在目录」解析**（即 tests/ 目录），所以拼成了 `tests/src/...`。

### 解决

传**绝对路径**（或按 `__file__` 推导）：

```python
LOGIN_PAGE = str(Path(__file__).resolve().parents[1] / "src" / "web" / "pages" / "login.py")
AppTest.from_file(LOGIN_PAGE)
```

## 四、配套要点（同批踩坑，一并记录）

| 要点 | 说明 |
|---|---|
| `toggle` 无 `.check()/.uncheck()` | 用 `.set_value(True/False)`（radio 用 `.set_value`，selectbox 用 `.select`） |
| widget 定位用 `key=` 关键字 | `at.text_input(key="x")` / `at.button(key="x")`，**不是** `at.text_input["x"]`（那是 dict 下标，会 SyntaxError） |
| 动态 key 需先查真实值 | users 页 `role_{uid}` 的 uid 从 DB 查（种子 cli_user=1，第一个注册=2），不要硬编码 3 |
| `on_change` 会在 `set_value` 时触发 | 登录页密码框 set_value 即走 `_try_login`（成功则 rerun + 守卫 stop）——断言 `session_state["user"]` 而非继续找按钮 |
| fixture 隔离 | monkeypatch `web.bootstrap.load_config` 返回离线 + 临时 db/chroma 的 cfg，页面 `ensure_app` 兜底走 patched 版本，不污染项目数据 |

## 五、通用教训

1. **Streamlit 测试要「能测」优先于「代码优雅」**——st.form 体验好但测不了，就该用普通 widget；别为了表单外观牺牲可测性（或给 form 单独留后门）。
2. **页面路由守卫必须容错**——`switch_page` 是环境敏感的（依赖 navigation 注册表），守卫要 try/except 兜底，否则单页测试、单页直跑全炸。
3. **AppTest 的 API 与直觉有出入**——先跑一遍、`print` 出 widget 列表和真实 key 再写断言，比背 API 快。
