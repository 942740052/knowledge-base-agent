"""P2 浏览器 E2E 夹具（Playwright，真实 Chromium）。

仅在设置 E2E_BASE_URL 时启用；未设置时本目录用例整体跳过，
不会影响常规 pytest（离线、无浏览器）。

常用方式：
    .\\tests\\e2e\\run_e2e.ps1
或：
    $env:E2E_BASE_URL='http://127.0.0.1:5173'
    .\\.venv\\Scripts\\python.exe -m pytest tests/e2e -v
"""

import json
import os
import urllib.request
from pathlib import Path

import pytest

E2E_BASE_URL = os.environ.get("E2E_BASE_URL", "").rstrip("/")
ARTIFACTS = Path(os.environ.get("E2E_ARTIFACTS", Path(__file__).resolve().parent / "artifacts"))


def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: 真实浏览器端到端用例")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)


@pytest.fixture(scope="session")
def e2e_env():
    if not E2E_BASE_URL:
        pytest.skip("未设置 E2E_BASE_URL，跳过浏览器 E2E")
    try:
        with urllib.request.urlopen(E2E_BASE_URL + "/", timeout=10) as resp:
            resp.read(1)
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"前端入口不可达：{E2E_BASE_URL} ({exc})")
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/api/health", timeout=10) as resp:
            health = json.loads(resp.read().decode("utf-8"))
        if health.get("offline"):
            pytest.skip("后端处于离线模式，E2E 数据断言不可靠")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"后端健康检查失败：{exc}")
    return E2E_BASE_URL


@pytest.fixture(scope="session")
def browser(e2e_env):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture()
def context(browser, e2e_env):
    ctx = browser.new_context(
        base_url=e2e_env,
        viewport={"width": 1440, "height": 900},
        locale="zh-CN",
    )
    yield ctx
    ctx.close()


@pytest.fixture()
def page(context):
    pg = context.new_page()
    logs: list[str] = []
    pg.on("console", lambda m: logs.append(f"[console.{m.type}] {m.text}"))
    pg.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
    pg._e2e_logs = logs  # noqa: SLF001 - 证据采集
    yield pg
    pg.close()


@pytest.fixture(autouse=True)
def evidence(request, page):
    """每个用例结束都留全页截图；失败额外写控制台日志。"""
    yield
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    rep = getattr(request.node, "rep_call", None)
    prefix = "FAIL__" if (rep is not None and rep.failed) else ""
    name = f"{prefix}{request.node.name}"
    try:
        page.screenshot(path=str(ARTIFACTS / f"{name}.png"), full_page=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[evidence] screenshot failed: {exc}")
        return
    logs = getattr(page, "_e2e_logs", [])
    if logs:
        (ARTIFACTS / f"{name}.log").write_text("\n".join(logs), encoding="utf-8")
