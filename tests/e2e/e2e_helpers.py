"""E2E 公共操作：登录、跳过引导、读取 storage。"""

USERS = {
    "admin": ("e2e_admin", "e2e123456"),
    "emp": ("e2e_emp", "e2e123456"),
}


def disable_onboarding(page):
    """在下次导航前写入引导完成标记，避免其它用例被弹层遮挡。

    注意：必须在本用例第一次 page.goto 之前调用（add_init_script 对后续导航生效）。
    """
    page.add_init_script(
        "try{localStorage.setItem('zhiku_onboarding_done_v1','1')}catch(e){}"
    )


def login(page, role="admin", skip_guide=True, timeout=20000):
    """走真实登录表单（不注入 token），等待应用壳出现。"""
    username, password = USERS[role]
    if skip_guide:
        disable_onboarding(page)
    page.goto("/login")
    page.wait_for_selector("#login-username", timeout=timeout)
    page.fill("#login-username", username)
    page.fill("#login-password", password)
    page.click(".lgf-submit")
    page.wait_for_function("() => location.pathname !== '/login'", timeout=timeout)
    page.wait_for_selector(".zk-sidebar", timeout=timeout)


def dismiss_onboarding_if_present(page):
    """兜底关闭可能存在的引导弹层。"""
    mask = page.locator(".ob-mask")
    try:
        if mask.count() and mask.first.is_visible():
            page.click(".ob-skip")
            mask.first.wait_for(state="detached", timeout=3000)
    except Exception:  # noqa: BLE001
        pass


def storage_json(page, storage, key):
    raw = page.evaluate(
        "([s, k]) => (s === 'session' ? sessionStorage : localStorage).getItem(k)",
        [storage, key],
    )
    return None if raw is None else __import__("json").loads(raw)
