"""构建前端后设置 RUN_SESSION_UI=1，通过本地 Chromium 验证常用交互。"""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_SESSION_UI") != "1", reason="需构建前端并安装 Chromium"
)


@pytest.fixture()
def browser_page():
    from playwright.sync_api import sync_playwright

    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.add_init_script("""{
            if (!location.hostname.startsWith('demo.')) {
                sessionStorage.setItem('zhiku_token', 'test');
                const role = location.hostname.startsWith('admin.') ? 'admin' : 'employee';
                sessionStorage.setItem('zhiku_user', JSON.stringify({id: 1, role}));
            }
            localStorage.setItem('zhiku_onboarding_done_v1', '1');
        }""")

        def respond(route):
            path = urlsplit(route.request.url).path
            if path == "/api/sessions":
                route.fulfill(json=[{"id": "sample", "title": "欢迎使用", "turns": 2}])
            elif path == "/api/docs":
                route.fulfill(json=[{
                    "source": "guide.md", "name": "入职指南.md", "sections": 1, "chunks": 2,
                    "status": "indexed",
                }])
            elif path.startswith("/api/"):
                route.fulfill(json=[])
            elif path.startswith("/assets/"):
                route.fulfill(path=dist / path.lstrip("/"))
            else:
                route.fulfill(path=dist / "index.html")

        page.route("**/*", respond)
        yield page
        browser.close()


@pytest.mark.parametrize(("host", "command", "destination"), [
    ("workspace.test", "知识搜索", "/knowledge-search"),
    ("demo.workspace.test", "知识搜索", "/knowledge-search"),
    ("admin.workspace.test", "文档管理", "/admin/docs"),
])
def test_narrow_palette_role_and_focus(browser_page, host, command, destination):
    from playwright.sync_api import expect

    page = browser_page
    page.goto(f"http://{host}/")
    if not host.startswith("demo."):
        bell = page.get_by_role("button", name="通知")
        bell.click()
        expect(page.locator(".zk-notif-panel")).to_be_in_viewport(ratio=1)
        bell.click()
    opener = page.get_by_role("button", name="命令面板", exact=False)
    opener.click()
    dialog = page.get_by_role("dialog", name="命令面板")
    expect(dialog.get_by_role("button", name="工具箱")).to_have_count(int(host.startswith("admin.")))
    expect(dialog.get_by_role("button", name="会话列表")).to_have_count(
        int(host == "workspace.test")
    )
    field = dialog.get_by_role("textbox")
    expect(field).to_be_focused()
    field.press("Escape")
    expect(dialog).to_be_hidden()
    expect(opener).to_be_focused()
    opener.click()
    field.fill(command)
    field.press("Enter")
    expect(page).to_have_url(f"http://{host}{destination}")


def test_chat_enter_during_ime_does_not_send(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    page.goto("http://localhost/")
    composer = page.locator("textarea").first
    composer.fill("入职")
    expect(page.get_by_role("button", name="发送")).to_be_in_viewport(ratio=1)
    delivered_to_ime = composer.evaluate("""element => element.dispatchEvent(
        new KeyboardEvent('keydown', {
            key: 'Enter', isComposing: true, bubbles: true, cancelable: true,
        })
    )""")
    assert delivered_to_ime
    expect(composer).to_have_value("入职")
    with page.expect_request(lambda req: req.method == "POST" and "/api/chat" in req.url, timeout=5000):
        composer.press("Enter")


def test_search_retry_and_expand(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    attempts = []

    def search(route):
        attempts.append(route.request.post_data_json["query"])
        if len(attempts) == 1:
            route.fulfill(status=503, json={"detail": "暂时不可用"})
        else:
            route.fulfill(json={"results": [{
                "source": "guide.md", "name": "入职指南", "section": "第一章",
                "similarity": 0.9, "content": "制度指引" * 60 + "最后一行",
            }]})

    page.route("**/api/knowledge/search", search)
    page.goto("http://workspace.test/knowledge-search")
    field = page.get_by_role("textbox", name="搜索知识库内容")
    field.fill("工牌")
    field.press("Enter")
    expect(page.get_by_text("搜索「工牌」失败")).to_be_visible()
    field.fill("假期")
    page.get_by_role("button", name="重试搜索").click()
    expect(page.get_by_text("「工牌」找到 1 个相关切片")).to_be_visible()
    assert attempts == ["工牌", "工牌"]
    expect(page.get_by_text("最后一行", exact=False)).to_have_count(0)
    page.get_by_role("button", name="展开全文").click()
    expect(page.get_by_text("最后一行", exact=False)).to_be_visible()


@pytest.mark.parametrize("width", [390, 1440])
def test_session_actions_fit(browser_page, width):
    from playwright.sync_api import expect

    page = browser_page
    page.set_viewport_size({"width": width, "height": 844})
    page.goto("http://workspace.test/sessions")
    expect(page.get_by_role("button", name="搜正文")).to_be_visible()
    delete_link = page.get_by_role("link", name="删除", exact=True)
    expect(delete_link).to_be_in_viewport()
    assert page.locator("main").evaluate("element => element.scrollWidth <= element.clientWidth")


def test_document_controls_fit_on_phone_and_small_desktop(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    page.goto("http://admin.workspace.test/admin/docs")
    for width in (390, 980):
        page.set_viewport_size({"width": width, "height": 844})
        expect(page.get_by_role("textbox", name="搜索文件名")).to_be_in_viewport(ratio=1)
        action = page.get_by_role("link", name="删除", exact=True)
        expect(action).to_be_in_viewport(ratio=1)
        assert page.locator("main").evaluate("element => element.scrollWidth <= element.clientWidth")


@pytest.mark.parametrize("body", [
    'event: error\r\ndata: {"message":"连接中断"}\r\n\r\n',
    'event: token\ndata: {"delta":"尚未完成的文字"}\n\n',
])
def test_chat_interruption_restores_prompt(browser_page, body):
    from playwright.sync_api import expect

    page = browser_page
    page.route("**/api/chat", lambda route: route.fulfill(content_type="text/event-stream", body=body))
    page.goto("http://localhost/")
    composer = page.locator("textarea")
    composer.fill("我的问题")
    composer.press("Enter")
    expect(page.locator(".pgt-request-notice")).to_be_visible()
    expect(composer).to_have_value("我的问题")
    expect(page.get_by_role("button", name="发送")).to_be_enabled()
    expect(page.get_by_text("尚未完成的文字")).to_have_count(0)


def test_chat_ignores_late_history(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    page.set_viewport_size({"width": 1200, "height": 844})
    page.route("**/api/sessions?*", lambda route: route.fulfill(json=[
        {"id": "first", "title": "先打开", "turns": 1},
        {"id": "second", "title": "后打开", "turns": 1},
    ]))
    pending = []
    page.route("**/api/sessions/first/history", lambda route: pending.append(route))
    page.route("**/api/sessions/second/history", lambda route: route.fulfill(json=[
        {"question": "当前问题", "answer": "当前回答"},
    ]))
    page.goto("http://localhost/")
    with page.expect_request("**/api/sessions/first/history"):
        page.locator('[data-sid="first"]').click()
    expect(page.locator("textarea")).to_be_disabled()
    page.locator('[data-sid="second"]').click()
    expect(page.get_by_text("当前回答")).to_be_visible()
    with page.expect_event("requestfinished", predicate=lambda req: req == pending[0].request):
        pending[0].fulfill(json=[{"question": "旧问题", "answer": "迟到回答"}])
    expect(page.get_by_text("当前回答")).to_be_visible()
    expect(page.get_by_text("迟到回答")).to_have_count(0)


def test_wiki_links_only_existing_edges_and_admin_entry(browser_page):
    from playwright.sync_api import expect

    page = browser_page
    one = {"id": 1, "title": "入职指南", "status": "ready", "sources": ["指南.md"], "created_at": "",
           "generation_mode": "online", "employee_visible": True}
    two = {**one, "id": 2, "title": "办工牌", "employee_visible": False}
    page.route("**/api/wiki/pages", lambda route: route.fulfill(json=[one, two]))
    page.route("**/api/wiki/graph", lambda route: route.fulfill(json={
        "nodes": [one, two], "edges": [{"id": 1, "src_page_id": 1, "dst_page_id": 2}],
    }))
    page.route("**/api/wiki/pages/1", lambda route: route.fulfill(json={
        **one, "content_md": "# 入职指南\n\n查看 [[办工牌]] 和 [[未生成页面]]",
    }))
    page.route("**/api/wiki/pages/2", lambda route: route.fulfill(json={**two, "content_md": "前台领取"}))
    page.goto("http://admin.workspace.test/wiki")
    expect(page.get_by_role("button", name="生成页面")).to_be_visible()
    expect(page.get_by_text("模型根据源文档生成")).to_be_visible()
    expect(page.get_by_text("员工可阅读", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="未生成页面")).to_have_count(0)
    expect(page.get_by_role("region", name="关联页面").get_by_role("link", name="办工牌")).to_be_visible()
    page.get_by_role("article").get_by_role("link", name="办工牌").click()
    expect(page).to_have_url("http://admin.workspace.test/wiki?page=2")
    expect(page.get_by_text("前台领取")).to_be_visible()
    expect(page.get_by_text("仅管理员可阅读")).to_be_visible()
    page.reload()
    expect(page.get_by_text("前台领取")).to_be_visible()


def test_usage_period_and_reported_zero(browser_page):
    from playwright.sync_api import expect

    page = browser_page

    def summary(route):
        days = int(parse_qs(urlsplit(route.request.url).query)["days"][0])
        count = int(days == 7)
        route.fulfill(json={
            "window": {"start_day": "2026-12-11" if count else "2026-11-18", "end_day": "2026-12-17"},
            "totals": {"turns": 2, "with_tokens": count, "total_tokens": 0, "avg_duration_ms": 41},
            "by_day": [{"day": "2026-12-17", "turns": 2, "with_tokens": count, "total_tokens": 0}],
            "by_route": [{"route": "catalog", "turns": 2}],
        })

    page.route("**/api/usage/summary?*", summary)
    page.goto("http://admin.workspace.test/admin/dashboard")
    expect(page.get_by_text("该区间暂无 Token 上报记录。")).to_be_visible()
    page.get_by_role("combobox", name="用量统计区间").select_option("7")
    expect(page.get_by_text("2026-12-11 至 2026-12-17", exact=False)).to_be_visible()
    expect(page.locator(".pg-usage-day-num")).to_have_text("0")
