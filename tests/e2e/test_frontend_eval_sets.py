"""评测集管理页 E2E（v1.22.0，FR-039）。

覆盖：
1. 管理端「工具箱」第三页签「评测集」真实渲染；
2. 新建评测集（名称 + 1 道正向题）→ 卡片出现 → 删除后消失；
3. 员工端不渲染评测集页签（管理端专属）。

前置与既有 E2E 一致：后端 127.0.0.1:8000（在线）+ 前端 127.0.0.1:5173。
"""

import os
import time

import pytest

from e2e_helpers import login

pytestmark = pytest.mark.skipif(
    not os.environ.get("E2E_BASE_URL"),
    reason="未设置 E2E_BASE_URL，跳过浏览器 E2E（见 tests/e2e/run_e2e.ps1）",
)


def _open_eval_tab(page):
    page.goto("/toolbox")
    page.wait_for_selector(".tbv-tabs")
    page.locator(".tbv-tab", has_text="评测集").click()
    page.wait_for_selector("text=新建评测集")


def test_admin_eval_set_crud(page):
    login(page, "admin")
    _open_eval_tab(page)

    name = f"E2E评测集-{int(time.time())}"
    page.click("text=新建评测集")
    page.wait_for_selector(".tbv-dlg-wide")
    inputs = page.locator(".tbv-dlg-wide input[type=text]")
    inputs.nth(0).fill(name)                     # 名称
    inputs.nth(1).fill("E2E 自动化创建")          # 描述
    item_inputs = page.locator(".tbv-eval-item input[type=text]")
    item_inputs.nth(0).fill("加班餐补标准是多少？")  # 问题
    item_inputs.nth(1).fill("福利制度")            # 预期节标题
    page.locator(".tbv-dlg-foot .is-primary").click()

    card = page.locator(".tbv-card", has_text=name)
    card.first.wait_for(state="visible", timeout=8000)
    assert "1 题" in card.first.inner_text()

    page.once("dialog", lambda d: d.accept())
    card.first.locator("text=删除").click()
    page.wait_for_function(
        "(n) => ![...document.querySelectorAll('.tbv-card')].some(c => c.innerText.includes(n))",
        arg=name,
        timeout=8000,
    )


def test_employee_cannot_see_eval_tab(page):
    """员工端不可见也不可访问：/toolbox 被守卫重定向回首页。"""
    login(page, "emp")
    page.goto("/toolbox")
    page.wait_for_timeout(1200)
    assert page.evaluate("() => location.pathname") == "/"
    assert page.locator(".tbv-tabs").count() == 0
    assert page.locator(".tbv-tab", has_text="评测集").count() == 0
