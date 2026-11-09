"""v1.29.0 回归：管理员/员工信息架构分离 + 新会话侧栏可见。

覆盖：
1. 管理员登录落地 /admin/docs，侧栏只剩管理区导航，员工导航/会话区不渲染；
2. 管理员直接访问员工路由（/、/agents、/artifacts、/kb-overview、/knowledge-search、
   /wiki、/office、/sessions）被守卫重定向到 /admin/docs，页面内容不渲染；
3. 员工导航与默认页不变（7 项），管理路由仍对员工拦截；
4. 新会话答完后侧栏立即出现该会话并被选中；再点「新建会话」能真正开新会话。

第 4 条是 v1.29.0 会话列表 Bug 的回归用例——修复前新会话 id 只存在组件内，
URL 始终是 /，侧栏既不选中；再次「新建会话」路由不变、thread 不复位，
后续提问续写同一会话，侧栏自然不会新增条目。该缺陷只发生在前端路由/状态层，
后端 pytest 无法触达，故选择 E2E 层级。
"""

import os

import pytest

from e2e_helpers import login

pytestmark = pytest.mark.skipif(
    not os.environ.get("E2E_BASE_URL"),
    reason="未设置 E2E_BASE_URL，跳过浏览器 E2E（见 tests/e2e/run_e2e.ps1）",
)

ADMIN_HOME = "/admin/docs"
EMPLOYEE_NAV = ["新对话", "知识库", "知识搜索", "Wiki", "智能体", "Trae办公室", "产物"]
ADMIN_NAV = [
    "工具箱", "管理总览", "文档管理", "任务中心", "用户与权限",
    "知识库空间", "运行日志", "自动化", "集成中心", "模型目录",
]
EMPLOYEE_PATHS = [
    "/", "/agents", "/artifacts", "/kb-overview",
    "/knowledge-search", "/wiki", "/office", "/sessions",
]


def _path(page):
    return page.evaluate("() => location.pathname")


def test_admin_login_lands_on_admin_docs(page):
    """管理员登录直接进入管理台首页（文档管理），不再看到员工欢迎/聊天页。"""
    login(page, "admin")
    page.wait_for_function(
        f"() => location.pathname === '{ADMIN_HOME}'", timeout=10000
    )
    page.wait_for_selector(".docs-page")

    assert page.locator(".zk-navgroup-admin").is_visible()
    assert page.locator(".zk-navgroup:not(.zk-navgroup-admin)").count() == 0
    assert page.locator(".zk-sess-area").count() == 0, "管理员侧栏不应出现会话列表"
    assert page.locator(".pgt-welcome-zone").count() == 0
    assert page.locator(".pw-field").count() == 0

    labels = [s.strip() for s in page.locator(".zk-navgroup-admin .zk-nav-label").all_inner_texts()]
    assert labels == ADMIN_NAV, f"管理员导航清单不符：{labels}"


@pytest.mark.parametrize("path", EMPLOYEE_PATHS)
def test_admin_blocked_from_employee_routes(page, path):
    """管理员直接敲员工路由 URL：显式拦截并重定向到管理台首页。"""
    login(page, "admin")
    page.goto(path)
    page.wait_for_function(
        f"() => location.pathname === '{ADMIN_HOME}'", timeout=10000
    )
    assert page.locator(".docs-page").is_visible()
    # 员工页面根节点均不应渲染
    for sel in (".pgt-welcome-zone", ".agv-root", ".afv-root", ".kb-page",
                ".ks-page", ".wiki-page", ".office-page"):
        assert page.locator(sel).count() == 0, f"{path} 泄漏员工页面节点 {sel}"


def test_employee_navigation_unchanged_and_admin_blocked(page):
    """员工端导航/默认页与改造前一致，管理路由仍被拦截。"""
    login(page, "emp")
    page.wait_for_selector(".pgt-welcome-zone")
    assert _path(page) == "/"

    labels = [s.strip() for s in page.locator(".zk-nav-label").all_inner_texts()]
    assert labels == EMPLOYEE_NAV, f"员工导航被改动：{labels}"
    assert page.locator(".zk-navgroup-admin").count() == 0
    assert page.locator(".zk-sess-area").count() == 1

    for path in ("/admin/docs", "/admin/users", "/toolbox"):
        page.goto(path)
        page.wait_for_function("() => location.pathname === '/'", timeout=10000)
        assert page.locator(".docs-page").count() == 0
        assert page.locator(".tbv-root").count() == 0


def _ask(page, question):
    page.fill("textarea.pw-field", question)
    page.click(".pw-send")
    page.wait_for_selector(".ma-ans", timeout=90000)


def test_new_session_appears_selected_after_answer(page):
    """新会话答完：侧栏出现当前会话且唯一选中；再点新建会话能真正开新会话。

    回归 v1.29.0：新会话 id 未回写 URL → 侧栏无选中；空白页点「新建会话」
    router.push 为重复导航 → thread 不复位 → 下一问答续写旧会话，侧栏无新条目。

    v1.38.0：断言不再依赖「会话总数 +1」。e2e_emp 会话累积超过 50 条后，
    侧栏按 limit=50 截断，新增会话只会挤掉最旧一条、总数不变（旧断言必挂）。
    改为断言「当前 thread 出现在列表中，且 data-active 唯一命中它」，
    与列表容量、历史会话数量无关。
    """
    login(page, "emp")
    page.wait_for_selector(".pgt-welcome-zone")
    # 会话列表异步拉取：等首轮 ready，确保后续事件刷新有基线
    page.wait_for_selector(".zk-sess-area[data-ready='1']", timeout=15000)

    # 第一次：从空白页提问，答完当前 thread 必须出现在侧栏且唯一选中
    _ask(page, "什么是大模型幻觉？")
    page.wait_for_function(
        "() => !!new URLSearchParams(location.search).get('thread')", timeout=15000
    )
    thread_1 = page.evaluate("() => new URLSearchParams(location.search).get('thread')")
    assert thread_1, "答完后 URL 未回写 thread，侧栏无法高亮当前会话"
    page.wait_for_selector(f".zk-sess[data-sid='{thread_1}']", timeout=30000)
    active = page.locator(".zk-sess[data-active='true']")
    assert active.count() == 1, "新会话未处于唯一选中态"
    assert active.get_attribute("data-sid") == thread_1, "选中态未命中当前 thread"

    # 第二次：点「新建会话」必须真正复位（回到欢迎态），再答应开新会话
    page.click(".zk-sess-add")
    page.wait_for_selector(".pgt-welcome-zone", timeout=10000)
    assert page.evaluate(
        "() => new URLSearchParams(location.search).get('thread')"
    ) in (None, ""), "新建会话后 URL 仍带旧 thread"
    assert page.locator(".ma-ans").count() == 0

    _ask(page, "RAG 的检索流程是什么？")
    page.wait_for_function(
        "() => !!new URLSearchParams(location.search).get('thread')", timeout=15000
    )
    thread_2 = page.evaluate("() => new URLSearchParams(location.search).get('thread')")
    assert thread_2 and thread_2 != thread_1, "第二次提问仍写入旧会话"
    page.wait_for_selector(f".zk-sess[data-sid='{thread_2}']", timeout=30000)
    active2 = page.locator(".zk-sess[data-active='true']")
    assert active2.count() == 1, "第二个新会话未处于唯一选中态"
    assert active2.get_attribute("data-sid") == thread_2, "选中态未命中第二个 thread"
