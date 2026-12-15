"""构建前端后设置 RUN_SESSION_UI=1 可在 Chromium 中离线验证会话搜索。"""

import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest


@pytest.mark.skipif(os.getenv("RUN_SESSION_UI") != "1", reason="需构建前端并安装 Chromium")
def test_search_latest_result_opens_original_history():
    from playwright.sync_api import expect, sync_playwright

    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.add_init_script("""{
            sessionStorage.setItem('zhiku_token', 'test');
            sessionStorage.setItem('zhiku_user', JSON.stringify({id: 1, role: 'employee'}));
            localStorage.setItem('zhiku_onboarding_done_v1', '1');
        }""")
        pending = []

        def respond(route):
            url = urlsplit(route.request.url)
            if url.path == "/api/sessions/search":
                query = parse_qs(url.query)["q"][0]
                if query == "旧词":
                    pending.append(route)
                    return
                route.fulfill(json=[{"turn_id": 17, "session_id": "original", "question": query}])
            elif url.path == "/api/sessions/original/history":
                route.fulfill(json=[{"question": "历史问题", "answer": "历史答复"}])
            elif url.path.startswith("/api/"):
                route.fulfill(json=[])
            elif url.path.startswith("/assets/"):
                route.fulfill(path=dist / url.path.lstrip("/"))
            else:
                route.fulfill(path=dist / "index.html")

        page.route("**/*", respond)
        page.goto("http://session.test/sessions")
        field = page.get_by_role("textbox", name="搜索会话标题或问答内容")
        field.fill("旧词")
        with page.expect_request("**/sessions/search?*"):
            field.press("Enter")
        field.fill("新词")
        field.press("Enter")
        expect(page.get_by_text("新词", exact=True)).to_be_visible()
        with page.expect_event("requestfinished", predicate=lambda req: req == pending[0].request):
            pending[0].fulfill(json=[{"turn_id": 42, "session_id": "wrong", "question": "旧词"}])
        expect(page.get_by_text("新词", exact=True)).to_be_visible()
        field.fill("制度")
        expect(page.get_by_role("link", name="查看会话")).to_have_count(0)
        field.press("Enter")
        page.get_by_role("link", name="查看会话").click()
        expect(page).to_have_url("http://session.test/?thread=original")
        expect(page.get_by_text("历史答复", exact=True)).to_be_visible()
        page.reload()
        expect(page.get_by_text("历史答复", exact=True)).to_be_visible()
        browser.close()
