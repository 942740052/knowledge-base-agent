"""P2 浏览器 E2E（v1.19.9，2026-11-03）。

覆盖上一轮 P2 缺口四组：
1. v1.14 / v1.15：设计令牌、登录页、欢迎态、知识库页、智能体页、Onboarding；
2. v1.18.4：侧栏收起与拖拽展开（真实渲染，非源码断言）；
3. v1.19.0：3D Trae 办公室路由、HUD 与机柜简介卡（真实 canvas 拾取）；
4. v1.19.3：工具箱归位、员工端不请求 /api/kbs、会话草稿、产物页签。

前置：后端 127.0.0.1:8000（在线库，不带 --reload）+ 前端 127.0.0.1:5173（Vite dev）。
运行：tests/e2e/run_e2e.ps1；证据落在 tests/e2e/artifacts/。
"""

import os
import re

import pytest

from e2e_helpers import (
    disable_onboarding,
    dismiss_onboarding_if_present,
    login,
    storage_json,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("E2E_BASE_URL"),
    reason="未设置 E2E_BASE_URL，跳过浏览器 E2E（见 tests/e2e/run_e2e.ps1）",
)


def _sidebar_width(page):
    box = page.locator(".zk-sidebar").bounding_box()
    assert box, "侧栏不可见"
    return box["width"]


def _wait_data(page, selector, minimum=1, timeout=8000):
    page.wait_for_function(
        "([sel, n]) => document.querySelectorAll(sel).length >= n",
        arg=[selector, minimum],
        timeout=timeout,
    )


def _hex6(value):
    """颜色规范化（v1.33.1）：三位/六位等价、大小写不敏感。

    Vite 构建会把 `#FFFFFF` 压缩成 `#FFF`，直接比对 `.upper() == "#FFFFFF"`
    会让 dist 产物假红；这里只改测试侧口径，不改产品代码。
    """
    text = (value or "").strip().upper()
    m = re.fullmatch(r"#([0-9A-F]{3})", text)
    return "#" + "".join(ch * 2 for ch in m.group(1)) if m else text


# ============================================================
# 组 1：v1.14 / v1.15 渲染与交互
# ============================================================


def test_login_page_render_and_mode_switch(page):
    """前置：未登录（新上下文）；断言登录页真实渲染、令牌生效、登录/注册切换。"""
    page.goto("/login")
    page.wait_for_selector(".lg-root")

    assert page.locator(".lg-brand").is_visible()
    assert "企业级知识库" in page.locator(".lgb-title").inner_text()
    assert page.locator(".lgb-pill").count() == 4
    assert page.locator(".lgbc-card").count() == 4
    assert page.locator("#login-username").is_visible()
    assert page.locator("#login-password").is_visible()
    assert page.locator(".lgf-submit").inner_text().strip() == "登 录"

    tokens = page.evaluate(
        """() => {
            const cs = getComputedStyle(document.documentElement);
            return {
                primary: cs.getPropertyValue('--zhiku-primary').trim(),
                radiusLg: cs.getPropertyValue('--zhiku-radius-lg').trim(),
                sidebarW: cs.getPropertyValue('--sidebar-w').trim(),
                cardBg: cs.getPropertyValue('--zhiku-card').trim(),
            };
        }"""
    )
    assert tokens["primary"] == "#07c05f"
    assert tokens["radiusLg"] == "14px"
    assert tokens["sidebarW"] == "260px"
    assert _hex6(tokens["cardBg"]) == "#FFFFFF"

    submit_bg = page.locator(".lgf-submit").evaluate(
        "el => getComputedStyle(el).backgroundColor"
    )
    card_radius = page.locator(".lgf-card").evaluate(
        "el => getComputedStyle(el).borderRadius"
    )
    assert submit_bg == "rgb(7, 192, 95)"
    assert card_radius == "16px"

    page.click(".lgf-outline")
    page.wait_for_selector("#reg-username")
    assert page.locator("#reg-password").is_visible()
    assert page.locator("#reg-password2").is_visible()
    assert page.locator(".lgf-submit").inner_text().strip() == "注 册"
    page.click(".lgf-outline")
    page.wait_for_selector("#login-username")
    assert page.locator(".lgf-submit").inner_text().strip() == "登 录"


def test_employee_login_and_welcome_state(page):
    """前置：员工；断言登录成功、侧栏出现、欢迎态真实渲染与推荐问题。

    v1.29.0：原用例用 e2e_admin 跑员工欢迎页，角色分离后管理员会被守卫
    重定向到管理台，故改用 e2e_emp；断言内容与原先一致。
    """
    login(page, "emp")
    dismiss_onboarding_if_present(page)

    assert page.locator(".zk-sidebar").is_visible()
    assert page.locator(".zk-brand-name").inner_text().strip() == "知库"
    assert page.locator(".zk-nav-label").first.inner_text().strip() == "新对话"
    main_labels = page.locator(".zk-navgroup:not(.zk-navgroup-admin) .zk-nav-label").all_inner_texts()
    assert "工具箱" not in [s.strip() for s in main_labels]
    assert page.locator(".zk-navgroup-admin").count() == 0, "员工端不应出现管理区导航"

    page.wait_for_selector(".pgt-welcome-zone")
    assert page.locator(".pw-title").inner_text().strip()
    assert page.locator(".pw-sub").inner_text().strip()
    assert page.locator(".pw-chip").count() >= 1
    placeholder = page.locator("textarea.pw-field").get_attribute("placeholder")
    assert "向知识库提问" in placeholder
    assert page.locator(".pw-mention").count() == 1


def test_kb_overview_render(page):
    """前置：员工；断言知识库页真实数据卡片（文档卡；库注册表仅管理员可见）。"""
    login(page, "emp")
    page.goto("/kb-overview")
    page.wait_for_selector(".kb-page")
    _wait_data(page, ".kb-card", 1)

    assert "知识库" in page.locator(".kb-title").inner_text()
    assert page.locator(".kb-search input").is_visible()
    assert page.locator(".kb-sort-select").is_visible()
    assert page.locator(".kb-card-name").count() >= 1
    # 员工顶部 CTA 是「去提问」，上传/建库入口仅管理员可见
    cta = page.locator(".kb-cta").first.inner_text().strip()
    assert cta.endswith("去提问"), cta
    assert "上传文档" not in page.locator(".kb-cta").all_inner_texts()


def test_agents_page_render_and_filter(page):
    """前置：员工；断言智能体卡片与内置/自定义过滤真实生效。"""
    login(page, "emp")
    page.goto("/agents")
    page.wait_for_selector(".agv-root")
    _wait_data(page, ".agv-card-wrap", 1)

    assert "智能体" in page.locator(".agv-title").inner_text()
    assert page.locator(".agv-filter-btn").count() == 3
    total = page.locator(".agv-card-wrap").count()
    assert total >= 2

    page.locator(".agv-filter-btn", has_text="内置").click()
    page.wait_for_timeout(200)
    builtin = page.locator(".agv-card-wrap").count()
    assert builtin >= 1
    assert page.locator(".agv-card-wrap .agv-builtin").count() == builtin

    page.locator(".agv-filter-btn", has_text="全部").click()
    page.wait_for_timeout(200)
    assert page.locator(".agv-card-wrap").count() == total


def test_onboarding_flow_and_persistence(page):
    """前置：员工且 localStorage 无完成标记；断言首登引导、步骤推进、跳过并持久化。

    v1.29.0：引导只对员工弹（管理员落地管理台不弹），故账号由 admin 改为 emp。
    """
    login(page, "emp", skip_guide=False)
    page.wait_for_selector(".ob-mask")

    assert page.locator(".ob-mask").get_attribute("role") == "dialog"
    assert page.locator(".ob-step-no").inner_text().strip() == "1 / 4"
    assert page.locator(".ob-dot").count() == 4
    assert page.locator(".ob-title").inner_text().strip() == "欢迎使用知库"
    assert page.locator(".ob-skip").is_visible()

    page.click(".ob-btn.is-primary")
    page.wait_for_timeout(150)
    assert page.locator(".ob-step-no").inner_text().strip() == "2 / 4"
    assert page.locator(".ob-title").inner_text().strip() == "知识库：上传与管理"
    assert page.locator(".ob-btn", has_text="上一步").is_visible()

    page.click(".ob-skip")
    page.locator(".ob-mask").wait_for(state="detached")
    assert storage_json(page, "local", "zhiku_onboarding_done_v1") == 1

    page.reload()
    page.wait_for_selector(".zk-sidebar")
    page.wait_for_timeout(500)
    assert page.locator(".ob-mask").count() == 0


# ============================================================
# 组 2：v1.18.4 侧栏真实收起 / 展开
# ============================================================


def test_sidebar_collapse_by_toggle(page):
    """前置：员工，侧栏默认 260px；断言点击收起为 72px、文案隐藏、再点展开。"""
    login(page, "emp")
    assert abs(_sidebar_width(page) - 260) <= 2
    assert page.locator(".zk-nav-label").first.is_visible()

    page.click(".zk-toggle")
    page.wait_for_function(
        "() => document.querySelector('.zk-sidebar').classList.contains('is-collapsed')"
    )
    page.wait_for_timeout(350)
    assert abs(_sidebar_width(page) - 72) <= 2
    assert not page.locator(".zk-nav-label").first.is_visible()
    assert not page.locator(".zk-user-col").is_visible()
    assert page.locator(".zk-toggle").is_visible()
    assert page.locator(".zk-brand-actions .zk-icon-btn:not(.zk-toggle)").first.is_hidden()

    page.click(".zk-toggle")
    page.wait_for_function(
        "() => !document.querySelector('.zk-sidebar').classList.contains('is-collapsed')"
    )
    page.wait_for_timeout(350)
    assert abs(_sidebar_width(page) - 260) <= 2
    assert page.locator(".zk-nav-label").first.is_visible()


def test_sidebar_drag_collapse_then_drag_expand(page):
    """前置：员工，侧栏 260px；断言拖拽收窄自动收起、收起态右拖立即展开。"""
    login(page, "emp")
    assert abs(_sidebar_width(page) - 260) <= 2

    bar = page.locator(".zk-drag-bar").bounding_box()
    assert bar, "拖拽手柄不可见"
    # 手柄贴右缘（right:-3px），中心点会落到主内容区；取手柄左内侧 1px 才是真实热区
    start_x = bar["x"] + 1
    start_y = bar["y"] + bar["height"] / 2

    page.mouse.move(start_x, start_y)
    page.wait_for_timeout(100)
    page.mouse.down()
    page.mouse.move(start_x - 80, start_y, steps=8)
    page.mouse.up()
    page.wait_for_timeout(350)
    assert "is-collapsed" in page.locator(".zk-sidebar").get_attribute("class")
    assert abs(_sidebar_width(page) - 72) <= 2
    assert page.evaluate("() => localStorage.getItem('zhiku_sidebar_w')") == "200"

    bar = page.locator(".zk-drag-bar").bounding_box()
    start_x = bar["x"] + 1
    start_y = bar["y"] + bar["height"] / 2
    page.mouse.move(start_x, start_y)
    page.wait_for_timeout(100)
    page.mouse.down()
    page.mouse.move(start_x + 60, start_y, steps=8)
    page.mouse.up()
    page.wait_for_timeout(350)
    assert "is-collapsed" not in page.locator(".zk-sidebar").get_attribute("class")
    assert abs(_sidebar_width(page) - 260) <= 2
    assert page.evaluate("() => localStorage.getItem('zhiku_sidebar_w')") == "260"


def test_sidebar_session_area_scrollable_across_heights(page):
    """v1.20 回归：员工 7 项导航 + 会话区保底 180px 可滚；889/768/900 三高度均可用，
    收起态 72px 无横向溢出，常规态宽度仍 260px。

    v1.29.0：管理员侧栏不再渲染员工导航/会话区，改用员工账号验证同一布局。
    """
    login(page, "emp")
    page.wait_for_selector(".zk-sess-area")
    _wait_data(page, ".zk-sess", 1)

    for h in (889, 768, 900):
        page.set_viewport_size({"width": 1440, "height": h})
        page.wait_for_timeout(300)
        box = page.locator(".zk-sess-area").bounding_box()
        assert box, f"视口 {h} 下会话区不可见"
        assert box["height"] >= 170, f"视口 {h} 下会话区高度仅 {box['height']}"
        metrics = page.evaluate(
            """() => {
              const el = document.querySelector('.zk-sess-area');
              return { ch: el.clientHeight, sh: el.scrollHeight };
            }"""
        )
        assert metrics["sh"] >= metrics["ch"] >= 170, f"视口 {h} 下会话区未独立滚动：{metrics}"
        # 首条会话顶部不被裁切（落在会话区可视范围内）
        first = page.locator(".zk-sess").first.bounding_box()
        assert first and first["y"] >= box["y"] - 1, f"视口 {h} 下首条会话被裁切"
        # 导航区同样有独立滚动容器，未把溢出推给会话区/整栏
        assert page.locator(".zk-nav-scroll").count() == 1

    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(200)
    assert abs(_sidebar_width(page) - 260) <= 2

    page.click(".zk-toggle")
    page.wait_for_function(
        "() => document.querySelector('.zk-sidebar').classList.contains('is-collapsed')"
    )
    page.wait_for_timeout(350)
    assert abs(_sidebar_width(page) - 72) <= 2
    assert not page.locator(".zk-sess-area").is_visible()
    overflow_x = page.evaluate(
        "() => { const n = document.querySelector('.zk-nav-scroll');"
        " return n.scrollWidth - n.clientWidth; }"
    )
    assert overflow_x <= 0, f"收起态导航区出现横向溢出 {overflow_x}px"

    page.click(".zk-toggle")
    page.wait_for_function(
        "() => !document.querySelector('.zk-sidebar').classList.contains('is-collapsed')"
    )
    page.wait_for_timeout(350)
    assert abs(_sidebar_width(page) - 260) <= 2


# ============================================================
# 组 3：v1.19.0 3D 办公室
# ============================================================


def test_office_route_render_and_hud(page):
    """前置：员工；断言 /office 路由、WebGL canvas、HUD 三卡与小队状态。"""
    login(page, "emp")
    page.goto("/office")
    page.wait_for_selector(".office-page")
    page.wait_for_function("() => !!window.__traeOffice", timeout=30000)

    canvas = page.locator(".office-stage canvas")
    assert canvas.count() == 1
    box = canvas.bounding_box()
    assert box and box["width"] > 300 and box["height"] > 300
    gl = page.evaluate("() => !!document.querySelector('.office-stage canvas').getContext('webgl2')"
                       " || !!document.querySelector('.office-stage canvas').getContext('webgl')")
    assert gl, "canvas 未取得 WebGL 上下文"

    assert page.locator(".office-title").inner_text().startswith("Trae宝知识库办公室")
    assert page.locator(".ver-badge").inner_text().strip() == "v6"
    assert page.locator(".src-tag.is-live").count() == 1
    assert page.locator(".hud-card").count() == 3
    assert page.locator(".hud-bot").count() >= 5
    assert page.locator(".view-presets button").count() == 3

    # HUD 中的角色入口是 DOM 按钮，可直接真实点击
    page.locator(".hud-bot").first.click()
    page.wait_for_selector(".bot-profile")
    assert "主控宝" in page.locator(".bot-profile .bp-title").inner_text()
    assert page.locator(".bot-profile .bp-intro").inner_text().strip()
    assert page.locator(".bot-profile .bp-fault").count() == 0
    page.click(".bp-close")
    page.locator(".bot-profile").wait_for(state="detached")


def test_office_rack_profile_card_by_canvas_click(page):
    """前置：员工进入 /office，3D 场景就绪；断言 canvas 点击机柜弹出简介卡（含机柜专属按钮）。"""
    login(page, "emp")
    page.goto("/office")
    page.wait_for_selector(".office-page")
    page.wait_for_function("() => !!window.__traeOffice", timeout=30000)
    page.wait_for_timeout(800)
    page.evaluate("() => window.scrollTo(0, 0)")

    coords = page.evaluate(
        """() => {
            const o = window.__traeOffice;
            if (!o) return null;
            const rect = o.renderer.domElement.getBoundingClientRect();
            const out = [];
            for (const [key, r] of Object.entries(o.racks)) {
                if (!r || !r.obj) continue;
                const v = new o.THREE.Vector3();
                r.obj.getWorldPosition(v);
                v.y += 0.8;
                v.project(o.camera);
                out.push({
                    key,
                    x: rect.left + (v.x * 0.5 + 0.5) * rect.width,
                    y: rect.top + (-v.y * 0.5 + 0.5) * rect.height,
                });
            }
            return {rect: {left: rect.left, top: rect.top, width: rect.width, height: rect.height}, racks: out};
        }"""
    )
    assert coords and coords["racks"], "未取得机柜投影坐标"

    hit = None
    for rack in coords["racks"]:
        for dx, dy in ((0, 0), (24, 0), (-24, 0), (0, 24), (0, -24)):
            x, y = rack["x"] + dx, rack["y"] + dy
            rect = coords["rect"]
            if not (rect["left"] + 2 < x < rect["left"] + rect["width"] - 2
                    and rect["top"] + 2 < y < rect["top"] + rect["height"] - 2):
                continue
            page.mouse.click(x, y)
            page.wait_for_timeout(300)
            if page.locator(".bot-profile .bp-fault").count():
                hit = (rack["key"], page.locator(".bot-profile .bp-title").inner_text())
                break
            if page.locator(".bot-profile").count():
                page.click(".bp-close")
                page.wait_for_timeout(100)
        if hit:
            break

    assert hit, (
        "canvas 点击未命中任何机柜简介卡；投影坐标="
        + str([(r["key"], round(r["x"]), round(r["y"])) for r in coords["racks"]])
    )
    key, title = hit
    assert key in ("Rack_01", "Rack_02", "Rack_03", "Rack_04", "Rack_05")
    assert "A1" in title or "A2" in title or "A3" in title or "B1" in title or "B2" in title
    assert page.locator(".bot-profile .bp-intro").inner_text().strip()
    assert page.locator(".bot-profile .bp-chip").count() >= 1

    # 机柜专属「模拟故障」按钮真实生效：事件动态出现告警
    page.click(".bot-profile .bp-fault")
    page.wait_for_function(
        "() => [...document.querySelectorAll('.hud-ev')].some(e => e.textContent.includes('模块告警'))",
        timeout=5000,
    )


# ============================================================
# 组 4：v1.19.3 工具箱 / 员工端 / 草稿 / 产物
# ============================================================


def test_toolbox_admin_placement_and_tabs(page):
    """前置：管理员；断言工具箱只在管理区导航、页面三页签真实切换（v1.22.0 增「评测集」）。"""
    login(page, "admin")
    # v1.29.0：管理员的员工导航整体不渲染，只剩管理区导航
    assert page.locator(".zk-navgroup:not(.zk-navgroup-admin)").count() == 0
    labels_admin = page.locator(".zk-navgroup-admin .zk-nav-label").all_inner_texts()
    assert "工具箱" in [s.strip() for s in labels_admin]

    page.goto("/toolbox")
    page.wait_for_selector(".tbv-root")
    assert page.locator(".tbv-tab").count() == 3
    assert page.locator(".tbv-tab").first.inner_text().strip() == "MCP 服务"
    assert page.locator(".tbv-tab.is-on").inner_text().strip() == "MCP 服务"
    _wait_data(page, ".tbv-card", 1)

    page.locator(".tbv-tab", has_text="技能管理").click()
    page.wait_for_timeout(300)
    assert page.locator(".tbv-tab.is-on").inner_text().strip() == "技能管理"
    _wait_data(page, ".tbv-card", 1)
    assert "技能注册表" in page.locator(".tbv-name").first.inner_text()

    page.locator(".tbv-tab", has_text="评测集").click()
    page.wait_for_timeout(300)
    assert page.locator(".tbv-tab.is-on").inner_text().strip() == "评测集"
    page.wait_for_selector("text=新建评测集")


def test_employee_toolbox_redirect_and_no_kbs_request(page):
    """前置：员工；断言 /toolbox 被守卫重定向、管理区导航不可见、全程不请求 /api/kbs。"""
    login(page, "emp")
    assert page.locator(".zk-navgroup-admin").count() == 0
    emp_labels = [s.strip() for s in page.locator(".zk-nav-label").all_inner_texts()]
    assert "工具箱" not in emp_labels

    requests = []
    page.on("request", lambda req: requests.append(req.url) if "/api/kbs" in req.url else None)
    page.goto("/toolbox")
    page.wait_for_timeout(1500)

    assert page.evaluate("() => location.pathname") == "/"
    assert page.locator(".tbv-root").count() == 0
    assert requests == [], f"员工端出现 /api/kbs 请求：{requests}"

    # 员工端常规问答页正常渲染（未被重定向破坏）
    assert page.locator(".zk-sidebar").is_visible()
    assert page.locator(".pgt-welcome-zone").count() == 1


def test_chat_session_draft_persisted_and_restored(page):
    """前置：员工新会话；断言输入草稿在切换会话时写入 sessionStorage，新建会话后恢复。"""
    login(page, "emp")
    page.wait_for_selector(".pgt-welcome-zone")
    page.wait_for_function(
        "() => document.querySelectorAll('.zk-sess').length > 0", timeout=10000
    )
    assert page.locator(".zk-sess").count() >= 1, "会话列表为空，无法验证草稿切换"

    draft = "跨会话草稿-请勿发送"
    page.fill("textarea.pw-field", draft)
    assert page.locator("textarea.pw-field").input_value() == draft

    page.locator(".zk-sess").first.click()
    page.wait_for_function(
        "() => location.search.includes('thread=')", timeout=10000
    )
    page.wait_for_timeout(500)
    store = storage_json(page, "session", "zhiku_drafts")
    assert store and store.get("__new__") == draft, f"sessionStorage zhiku_drafts={store}"

    page.click(".zk-sess-add")
    page.wait_for_selector(".pgt-welcome-zone", timeout=10000)
    page.wait_for_function(
        "([d]) => document.querySelector('textarea.pw-field')?.value === d",
        arg=[draft],
        timeout=5000,
    )
    assert page.locator("textarea.pw-field").input_value() == draft


def test_artifacts_tabs_and_empty_or_cards(page):
    """前置：员工；断言产物页 7 个页签、按类型过滤与「全部」回退。"""
    login(page, "emp")
    page.goto("/artifacts")
    page.wait_for_selector(".afv-root")
    _wait_data(page, ".afv-card", 1)

    tabs = page.locator(".afv-tab")
    assert tabs.count() == 7
    assert tabs.first.inner_text().strip() == "全部"
    assert page.locator(".afv-tab.is-on").inner_text().strip() == "全部"
    total = page.locator(".afv-card").count()
    # 产物按用户隔离：员工账号数量与管理员不同，这里只要求有数据可过滤
    assert total >= 1

    page.locator(".afv-tab", has_text="图片").click()
    page.wait_for_timeout(300)
    assert page.locator(".afv-tab.is-on").inner_text().strip() == "图片"
    if page.locator(".afv-card").count():
        badges = [s.strip() for s in page.locator(".afv-card .afv-badge").all_inner_texts()]
        assert badges and all(b == "图片" for b in badges), badges
    else:
        assert page.locator(".afv-empty").is_visible()

    page.locator(".afv-tab", has_text="全部").click()
    page.wait_for_timeout(300)
    assert page.locator(".afv-card").count() == total
