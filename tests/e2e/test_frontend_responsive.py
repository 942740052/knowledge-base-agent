"""窄视口响应式 E2E（v1.20.1，2026-11-04）。

覆盖测试计划 §10.4 原「仍需人工：<960px 窄视口」未验项：
1. 889 / 768 两个视口高度（宽度 900 < 960）：侧栏自动收为 72px 图标栏，
   文字/会话区/拖拽手柄/收起按钮隐藏，主导航图标可点击且路由可达；
2. 知识库（/kb-overview）、产物（/artifacts）、智能体（/agents）三页：
   文档级与主内容区无横向溢出，卡片两两不重叠。

沿用 tests/e2e 既有夹具（E2E_BASE_URL 门控、真实 Chromium、证据截图），
不另起体系。运行：tests/e2e/run_e2e.ps1。
"""

import os

import pytest

from e2e_helpers import login

pytestmark = pytest.mark.skipif(
    not os.environ.get("E2E_BASE_URL"),
    reason="未设置 E2E_BASE_URL，跳过浏览器 E2E（见 tests/e2e/run_e2e.ps1）",
)

NARROW_W = 900  # < 960 断点


def _assert_no_h_overflow(page, label, root_selector=None):
    """文档级、主内容区（可选页面根）横向溢出 <= 1px。"""
    metrics = page.evaluate(
        """(sel) => {
          const de = document.documentElement;
          const main = document.querySelector('.zk-page-main');
          const root = sel ? document.querySelector(sel) : null;
          const diff = (el) => el ? el.scrollWidth - el.clientWidth : 0;
          return {
            doc: diff(de),
            main: diff(main),
            root: diff(root),
            vw: de.clientWidth,
            mainW: main ? main.clientWidth : 0,
          };
        }""",
        root_selector,
    )
    assert metrics["doc"] <= 1, f"{label} 文档横向溢出：{metrics}"
    assert metrics["main"] <= 1, f"{label} 主内容区横向溢出：{metrics}"
    if root_selector:
        assert metrics["root"] <= 1, f"{label} 页面横向溢出：{metrics}"


def _assert_cards_no_overlap(page, selector, label):
    """同选择器卡片两两不相交（1px 容差，容忍边框/像素取整）。"""
    rects = page.evaluate(
        """(sel) => [...document.querySelectorAll(sel)]
            .filter(el => el.offsetParent !== null)
            .map(el => { const r = el.getBoundingClientRect();
              return {x: r.x, y: r.y, w: r.width, h: r.height}; })
            .filter(r => r.w > 0 && r.h > 0)""",
        selector,
    )
    assert rects, f"{label} 未渲染卡片：{selector}"
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            a, b = rects[i], rects[j]
            if (
                a["x"] < b["x"] + b["w"] - 1
                and b["x"] < a["x"] + a["w"] - 1
                and a["y"] < b["y"] + b["h"] - 1
                and b["y"] < a["y"] + a["h"] - 1
            ):
                raise AssertionError(f"{label} 卡片重叠：{a} vs {b}")


def _assert_narrow_sidebar(page, height):
    """72px 图标栏：宽度/收起类/文字隐藏/拖拽与收起按钮隐藏/导航纵向可用。"""
    page.wait_for_function(
        "() => document.querySelector('.zk-sidebar')?.classList.contains('is-collapsed')",
        timeout=5000,
    )
    box = page.locator(".zk-sidebar").bounding_box()
    assert box, f"{height} 高度下侧栏不可见"
    assert abs(box["width"] - 72) <= 2, f"{height} 高度下侧栏宽度 {box['width']}"
    assert abs(box["height"] - height) <= 2, f"{height} 高度下侧栏未撑满视口"

    assert page.locator(".zk-nav-label").first.is_hidden(), f"{height} 高度下导航文字未隐藏"
    assert page.locator(".zk-brand-name").is_hidden(), f"{height} 高度下品牌名未隐藏"
    assert page.locator(".zk-sess-area").is_hidden(), f"{height} 高度下会话区未隐藏"
    assert page.locator(".zk-toggle").count() == 0, f"{height} 高度下收起按钮未隐藏"
    assert page.locator(".zk-drag-bar").count() == 0, f"{height} 高度下拖拽手柄未隐藏"

    nav = page.evaluate(
        """() => {
          const n = document.querySelector('.zk-nav-scroll');
          return { ch: n.clientHeight, sh: n.scrollHeight,
                   ox: n.scrollWidth - n.clientWidth };
        }"""
    )
    assert nav["ch"] > 100, f"{height} 高度下导航区高度仅 {nav['ch']}px"
    assert nav["sh"] >= nav["ch"], f"{height} 高度下导航区滚动容器异常：{nav}"
    assert nav["ox"] <= 1, f"{height} 高度下导航区横向溢出 {nav['ox']}px"

    # 图标不被 72px 宽度裁切：每项水平方向落在侧栏内
    sbox = box
    count = page.locator(".zk-nav").count()
    # v1.29.0：管理员不再渲染员工导航，管理员 10 项；员工为 7 项
    assert count >= 7, f"导航项仅 {count} 条"
    for i in range(count):
        b = page.locator(".zk-nav").nth(i).bounding_box()
        assert b, f"{height} 高度下第 {i} 项导航不可见"
        assert b["x"] >= sbox["x"] - 1, f"{height} 高度下第 {i} 项左侧越界"
        assert b["x"] + b["width"] <= sbox["x"] + sbox["width"] + 1, (
            f"{height} 高度下第 {i} 项右侧越界："
            f"{b['x'] + b['width']} > {sbox['x'] + sbox['width']}"
        )


@pytest.mark.parametrize("height", [889, 768])
def test_narrow_viewport_sidebar_and_pages(page, height):
    """<960px 宽 × 889/768 高：侧栏收起态可用 + 三页无横向溢出/卡片重叠。"""
    login(page, "emp")
    page.set_viewport_size({"width": NARROW_W, "height": height})
    page.wait_for_timeout(400)  # 等 resize 监听与宽度过渡（0.18s）

    _assert_narrow_sidebar(page, height)

    # 导航可用：点击图标进入知识库（路由真实变化）
    page.locator('.zk-nav[href="/kb-overview"]').click()
    page.wait_for_function("() => location.pathname === '/kb-overview'", timeout=10000)
    page.wait_for_selector(".kb-page")
    page.wait_for_function(
        "() => document.querySelectorAll('.kb-card').length >= 1", timeout=10000
    )
    _assert_no_h_overflow(page, f"{height}/知识库", ".kb-page")
    # 员工看不到「知识库注册表」卡（仅管理员），只校验文档卡布局
    _assert_cards_no_overlap(page, ".kb-card", f"{height}/知识库-文档卡")

    # 导航可用：点击图标进入产物（768 高度下需在导航区滚动后命中）
    page.locator('.zk-nav[href="/artifacts"]').click()
    page.wait_for_function("() => location.pathname === '/artifacts'", timeout=10000)
    page.wait_for_selector(".afv-root")
    page.wait_for_function(
        "() => document.querySelectorAll('.afv-card').length >= 1", timeout=10000
    )
    _assert_no_h_overflow(page, f"{height}/产物", ".afv-root")
    _assert_cards_no_overlap(page, ".afv-card", f"{height}/产物卡")

    # 导航可用：点击图标进入智能体
    page.locator('.zk-nav[href="/agents"]').click()
    page.wait_for_function("() => location.pathname === '/agents'", timeout=10000)
    page.wait_for_selector(".agv-root")
    page.wait_for_function(
        "() => document.querySelectorAll('.agv-card-wrap').length >= 1", timeout=10000
    )
    _assert_no_h_overflow(page, f"{height}/智能体", ".agv-root")
    _assert_cards_no_overlap(page, ".agv-card-wrap", f"{height}/智能体卡")

    # 页面切换后侧栏仍保持收起态
    box = page.locator(".zk-sidebar").bounding_box()
    assert box and abs(box["width"] - 72) <= 2
