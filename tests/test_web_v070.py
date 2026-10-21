"""v0.7.0 前端精修测试（设计令牌 v2 / 布局框架 / 操作反馈）。

覆盖（测试用例说明书 §1.11 TC-063~TC-070）：
- 设计令牌 v2：灰阶五色 + 翡翠绿主色 + 深浅同主色 + 圆角/阴影/字体/动效
- 结构令牌登记完整（palette_css 渲染）
- design.py 新增 API：stat_card(icon=) / toast / empty_art
- feedback.py：Toast 登记与渲染、二次确认两条路径
- 布局框架：顶栏 / 侧边栏宽度 / 内容区宽度覆写
- 登录页：密码强度提示 + 确认密码实时校验 + 【安全】仍无角色下拉框

全离线，不依赖网络与外部 API。
"""

import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from streamlit.testing.v1 import AppTest  # noqa: E402

WEB = SRC / "web"
LOGIN_PAGE = str(WEB / "pages" / "login.py")
CHAT_PAGE = str(WEB / "pages" / "chat.py")


@pytest.fixture
def patched(offline_cfg, monkeypatch):
    """monkeypatch bootstrap.load_config → 离线 + 临时路径。"""
    import web.bootstrap as bootstrap
    monkeypatch.setattr(bootstrap, "load_config", lambda: offline_cfg)
    return offline_cfg


# ---------- 设计令牌 v2（TC-063~065） ----------

class TestDesignTokensV070:

    def test_light_gray_scale(self):
        """浅色主题灰阶五色（v0.7.0：弃纯黑纯白）。"""
        from web.theme import THEMES
        t = THEMES["light"]
        assert t["bg"] == "#F8FAFC"
        assert t["panel2"] == "#F1F5F9"
        assert t["border2"] == "#CBD5E1"
        assert t["text2"] == "#64748B"
        assert t["text"] == "#1E293B"

    def test_brand_green_emergald(self):
        """主色 = 翡翠绿 #10B981（规格 §一 1）。"""
        from web.theme import THEMES
        assert THEMES["light"]["green"] == "#10B981"
        assert THEMES["dark"]["green"] == "#10B981"

    def test_same_green_both_themes(self):
        """【P3】深浅两主题主色相同——登录页与内页绿色不得有色差。"""
        from web.theme import THEMES
        assert THEMES["dark"]["green"] == THEMES["light"]["green"]

    def test_function_colors(self):
        """功能色：WARN 橙 / ERROR 红（严格只用于状态提示）。"""
        from web.theme import THEMES
        assert THEMES["light"]["warn"] == "#F59E0B"
        assert THEMES["light"]["err"] == "#EF4444"

    def test_struct_tokens_in_css(self):
        """结构令牌：圆角 8/6/4 + 三级阴影 + 字体栈 + 尺寸常量。"""
        from web.theme import palette_css
        css = palette_css("light")
        assert "--radius-card:8px" in css
        assert "--radius-comp:6px" in css
        assert "--radius-tag:4px" in css
        assert "--shadow-1:0 1px 3px 0 rgba(0,0,0,.08)" in css
        assert "--shadow-2:0 4px 12px 0 rgba(0,0,0,.10)" in css
        assert "--shadow-3:0 20px 48px 0 rgba(0,0,0,.18)" in css
        assert "Inter" in css and "PingFang SC" in css
        assert "--topbar-h:48px" in css
        assert "--sidebar-w:240px" in css

    def test_motion_tokens_registered(self):
        """动效令牌必须登记——否则 design.py 的 var(--dur)/var(--ease) 未定义，
        整条 transition 声明失效（过渡动画不生效，v0.7.0 实测坑）。"""
        from web import design
        from web.theme import palette_css
        css = palette_css("light")
        assert f"--dur:{design.DUR}" in css
        assert f"--ease:{design.EASE}" in css
        # design.py 的常量与 theme._STRUCT 登记的值必须一致
        from web.theme import _STRUCT
        assert _STRUCT["dur"] == design.DUR
        assert _STRUCT["ease"] == design.EASE

    def test_design_constants(self):
        """design.py 的排版与尺寸常量（规格 §一 1 字号四级 + 行高）。"""
        from web import design
        assert design.FONT_H1 == "16px"
        assert design.FONT_H2 == "14px"
        assert design.FONT_BODY == "14px"
        assert design.FONT_AUX == "12px"
        assert design.LINE_H1 == "24px"
        assert design.LINE_BODY == "20px"
        assert design.TOPBAR_H == "48px"
        assert design.SIDEBAR_W == "240px"
        assert design.CONTENT_W == "1200px"
        assert design.CONTENT_W_CHAT == "900px"
        assert "180ms" in design.DUR
        # 缓动用 ease-out 变体的 cubic-bezier（规格 §四 1）
        assert design.EASE.startswith("cubic-bezier")
        assert "0.16, 1, 0.3, 1" in design.EASE


# ---------- design.py 新增 API（TC-066） ----------

class TestDesignNewApis:

    def test_stat_card_with_icon(self):
        """统计卡支持左侧图标（规格 §二 3）。"""
        from web.design import stat_card
        html = stat_card("总文档数", 12, "份", "当前空间", icon="📄")
        assert "📄" in html
        assert "sc-icon" in html
        assert "总文档数" in html and "12" in html

    def test_toast_html(self):
        """Toast HTML（规格 §三 1）。"""
        from web.design import toast
        html = toast("已保存", "success")
        assert "toast" in html and "success" in html and "已保存" in html

    def test_empty_art_returns_svg(self):
        """空状态插画返回 SVG（规格 §三 3）。"""
        from web.design import empty_art
        for kind in ("doc", "chat", "search"):
            svg = empty_art(kind)
            assert svg.lstrip().startswith("<svg"), f"{kind} 插画不是 SVG"
            assert "</svg>" in svg

    def test_file_permission_tag_colors(self):
        """权限标签：employee 蓝 / 仅管理员 灰。"""
        from web.design import file_permission_tag
        assert "employee 角色" in file_permission_tag(True)
        assert "仅管理员" in file_permission_tag(False)


# ---------- feedback.py（TC-067~068） ----------

class TestFeedbackModule:

    def test_notify_and_render(self):
        """登记 Toast → 渲染并清空队列。"""
        from streamlit.testing.v1 import AppTest

        # 用一个最小页面驱动 feedback 模块
        import tempfile
        import textwrap

        page = Path(tempfile.mkdtemp()) / "fb_page.py"
        page.write_text(
            textwrap.dedent(
                """
                import sys
                from pathlib import Path
                SRC = Path(__file__).resolve().parent
                sys.path.insert(0, r"%s")
                import streamlit as st
                from web import feedback

                feedback.notify("操作成功", "success")
                feedback.notify("操作失败", "error")
                feedback.render_toasts()
                st.markdown("done")
                """
                % str(SRC)
            ),
            encoding="utf-8",
        )
        at = AppTest.from_file(str(page))
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "操作成功" in html and "操作失败" in html
        assert "toast" in html
        # 队列已清空
        assert at.session_state["toast_queue"] == []

    def test_request_confirm_sets_marker(self):
        """request_confirm 写标记 + rerun；consume_confirm 消费。"""
        from streamlit.testing.v1 import AppTest

        import tempfile
        import textwrap

        page = Path(tempfile.mkdtemp()) / "cf_page.py"
        page.write_text(
            textwrap.dedent(
                """
                import sys
                from pathlib import Path
                SRC = Path(__file__).resolve().parent
                sys.path.insert(0, r"%s")
                import streamlit as st
                from web import feedback

                if st.button("点我"):
                    feedback.request_confirm("删除", "确定吗？", "删除")

                if feedback.consume_confirm():
                    st.session_state["confirmed"] = True
                    st.markdown("CONFIRMED")
                else:
                    st.markdown("WAITING")
                """
                % str(SRC)
            ),
            encoding="utf-8",
        )
        at = AppTest.from_file(str(page))
        at.run()
        assert not at.exception
        assert "WAITING" in " ".join(m.value for m in at.markdown)

        at.button[0].click().run()
        assert not at.exception
        # 标记已写入
        assert at.session_state["_confirm_req"]["title"] == "删除"

        # 模拟用户点「确认」：写 `_confirm_result`（不能用 `_confirm_ok`——
        # 那是按钮的 widget key，往里写值 Streamlit 会抛
        # StreamlitValueAssignmentNotAllowedError）
        at.session_state["_confirm_result"] = True
        at.run()
        assert "CONFIRMED" in " ".join(m.value for m in at.markdown)

    def test_confirm_cancel_clears_request(self):
        """【回归】取消按钮必须清掉请求标记。

        v0.7.0 实测坑：取消按钮只画了不响应 → 弹窗纹丝不动，
        且 `_confirm_req` 留在 session 里 → 下次任意 rerun 弹窗又弹回来。
        """
        from streamlit.testing.v1 import AppTest

        import tempfile
        import textwrap

        page = Path(tempfile.mkdtemp()) / "cf2_page.py"
        page.write_text(
            textwrap.dedent(
                """
                import sys
                from pathlib import Path
                SRC = Path(__file__).resolve().parent
                sys.path.insert(0, r"%s")
                import streamlit as st
                from web import feedback

                # 预置待确认请求（不调 request_confirm，避免其内部 rerun）
                # 注：只写一次——用 _seeded 标记，脚本重跑时不要把它
                # 重新写回去（否则取消逻辑看起来不生效，是测试自身的问题）。
                if not st.session_state.get("_seeded"):
                    st.session_state["_seeded"] = True
                    st.session_state["_confirm_req"] = {
                        "title": "删除", "detail": "确定吗？",
                        "label": "删除", "danger": True,
                    }
                feedback.maybe_dialog()
                st.markdown("REQUESTED")
                """
                % str(SRC)
            ),
            encoding="utf-8",
        )
        at = AppTest.from_file(str(page))
        at.run()
        assert not at.exception
        assert at.session_state["_confirm_req"]["title"] == "删除"

        # 模拟用户点「取消」：feedback.confirm_dialog 的取消分支
        cancel = next((b for b in at.button if b.key == "_confirm_cancel"), None)
        assert cancel is not None, "确认框缺少「取消」按钮"
        cancel.click().run()
        assert not at.exception
        assert not at.session_state.get("_confirm_req"), (
            "取消后仍残留 _confirm_req —— 弹窗会在下次 rerun 弹回来"
        )


# ---------- 布局框架（TC-069） ----------

class TestLayoutFramework:

    def test_nav_content_widths(self):
        """内容区最大宽度：问答 900 / 管理 1200。"""
        from web import nav
        assert nav.CONTENT_W == "1200px"
        assert nav.CONTENT_W_CHAT == "900px"

    def test_topbar_renders(self, offline_cfg, patched):
        """48px 顶部栏存在（Logo + 搜索 + 用户菜单）。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {
            "id": 1, "username": "boss", "role": "admin"
        }
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "tb-logo" in html
        assert "tb-search" in html
        assert "tb-user" in html
        # 主题切换钮存在
        assert any(b.key == "theme_toggle" for b in at.button)

    def test_sidebar_collapse_switch(self, offline_cfg, patched):
        """侧边栏折叠开关存在（规格 §三 2）。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {
            "id": 1, "username": "boss", "role": "admin"
        }
        at.run()
        assert not at.exception
        assert any(b.key == "side_collapse" for b in at.button)


# ---------- 登录页 v0.7.0（TC-070） ----------

class TestLoginV070:

    def test_password_strength_hint(self, offline_cfg, patched):
        """注册页实时密码强度提示。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_pwd").set_value("abc")
        at.run()
        html = " ".join(m.value for m in at.markdown)
        assert "pw-strength" in html
        assert "强度" in html

    def test_confirm_password_live_hint(self, offline_cfg, patched):
        """确认密码实时校验提示（提交前就能看到问题）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        at.text_input(key="reg_pwd").set_value("pw123456")
        at.text_input(key="reg_pwd2").set_value("pw654321")
        at.run()
        html = " ".join(m.value for m in at.markdown)
        assert "两次输入的密码不一致" in html

    def test_still_no_role_selector(self, offline_cfg, patched):
        """【安全】v0.7.0 改版**不得**把角色下拉框加回来（AGENTS.md 铁律 §1.8）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        assert len(at.selectbox) == 0, "注册页出现角色选择下拉框（安全漏洞回归）"
