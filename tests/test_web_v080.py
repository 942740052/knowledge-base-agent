"""v0.8.0 前端第三轮精修测试（组件风格统一 / 信息层级 / 交互反馈 / 卡片化）。

覆盖（测试用例说明书 §1.12 TC-073~TC-078）：
- 设计系统 v3：分段控件 / 绿色文字按钮 / 四级文字体系 / 文件类型标签
- 组件风格统一：输入框外壳浅色化 / 自定义复选框 / 表格表头样式
- 登录页 3D 翻转：结构与朝向切换
- 文字可读性：辅助文案色值收敛（不再用 text3）
- 布局：内容区宽度 / 顶栏 / 侧栏

全离线，不依赖网络与外部 API。
"""

import re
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


# ---------- 设计系统 v3（TC-073） ----------

class TestDesignSystemV080:

    def test_segmented_control_css(self):
        """分段控件（胶囊式）样式就位：四种级别配色 + 未选中浅灰底。"""
        from web.design import COMPONENT_CSS
        # 胶囊外壳
        assert ".seg {" in COMPONENT_CSS
        assert ".seg-item {" in COMPONENT_CSS
        # 四种级别配色（实心色底白字）
        for cls in ("seg-green", "seg-blue", "seg-orange", "seg-red"):
            assert f".seg-item.on.{cls}" in COMPONENT_CSS, f"缺少 {cls} 配色"
        # server 端 class 驱动的选中态（不能用 JS——见 v0.8.0 实测）
        assert '[class*="st-key-seg_"]' in COMPONENT_CSS
        assert '[class*="st-key-seg_all_on"]' in COMPONENT_CSS
        assert '[class*="st-key-seg_error_on"]' in COMPONENT_CSS

    def test_act_link_css(self):
        """操作列绿色文字按钮（规格 §二 2「操作列改为绿色文字按钮」）。"""
        from web.design import COMPONENT_CSS
        assert ".act-link {" in COMPONENT_CSS
        assert ".act-link.danger" in COMPONENT_CSS
        # 原生 st.button 的操作列也要有同样视觉
        assert ".list-actions .stButton button" in COMPONENT_CSS

    def test_text_hierarchy_css(self):
        """四级文字体系（规格 §二「建立四级文字体系与对应色阶」）。"""
        from web.design import COMPONENT_CSS
        for cls in (".t-l1", ".t-l2", ".t-l3", ".t-l4"):
            assert cls + " {" in COMPONENT_CSS, f"缺少 {cls}"
        # 协议文字：品牌色 + 下划线
        assert ".t-link {" in COMPONENT_CSS
        assert "text-decoration: underline" in COMPONENT_CSS

    def test_file_tag_api(self):
        """文件类型标签：按扩展名给不同底色的圆角标签。"""
        from web.design import file_tag
        md = file_tag(".md")
        assert "ftag" in md and "MD" in md
        assert "ftag-md" in md
        # 不同类型不同色系
        assert "ftag-txt" in file_tag("txt")
        assert "ftag-pdf" in file_tag("PDF")
        assert "ftag-docx" in file_tag(".docx")
        # 未知类型回落
        assert "ftag-other" in file_tag(".xyz")

    def test_input_shell_is_light(self):
        """输入框外壳浅色化——原来自带黑底 rgb(22,24,27)（v0.8.0 实测）。"""
        from web.design import COMPONENT_CSS
        assert "[data-testid=\"stTextInputRootElement\"]" in COMPONENT_CSS
        # 外壳用面板色（不能用硬编码深色）
        seg = COMPONENT_CSS.split('[data-testid="stTextInputRootElement"]')[1][:400]
        assert "var(--panel)" in seg

    def test_custom_checkbox_css(self):
        """自定义复选框：品牌绿填充 + 白勾（规格 §一 3）。"""
        from web.design import COMPONENT_CSS
        assert "[data-testid=\"stCheckbox\"] label > div" in COMPONENT_CSS
        assert 'aria-checked="true"' in COMPONENT_CSS


# ---------- 文字可读性（TC-074） ----------

class TestTextReadability:

    def test_aux_text_not_too_light(self):
        """【回归】承载信息的辅助文案不得用 text3（过浅）——收敛到 text2。

        规格 §二：「所有辅助文案统一使用规范次级灰色，保证可读性」。
        只检查**承载信息**的类；装饰性（图标、占位符）仍可用 text3。
        """
        from web.design import COMPONENT_CSS
        # 这些是正文性辅助文案 → 必须用 text2
        for cls, frag in [
            (".pg-aux", "color: var(--text2)"),
            (".stat-card .sc-label", "color: var(--text2)"),
            (".stat-card .sc-hint", "color: var(--text2)"),
            (".upload-zone .uz-sub", "color: var(--text2)"),
            (".sc-foot", "color: var(--text2)"),
            (".login-compliance", "color: var(--text2)"),
        ]:
            assert cls in COMPONENT_CSS, f"缺少 {cls}"
            block = COMPONENT_CSS.split(cls)[1][:220]
            assert frag in block, f"{cls} 仍在用 text3（可读性不足）"

    def test_secondary_color_defined(self):
        """次级灰 text2 必须在两个主题里都有定义。"""
        from web.theme import THEMES
        for theme in ("light", "dark"):
            assert THEMES[theme]["text2"], f"{theme} 缺 text2"


# ---------- 登录页 3D 翻转（TC-075） ----------

class TestLoginFlip:

    def test_flip_structure_in_dom(self, offline_cfg, patched):
        """登录页：正反两面 + 底部切换入口（原生按钮）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        assert not at.exception
        # 正面 / 背面容器都在
        html = " ".join(m.value for m in at.markdown)
        assert "欢迎回来" in html          # 正面标题
        assert "创建账号" in html          # 背面标题
        # 底部切换入口是**原生按钮**（HTML 按钮无法触发 rerun——v0.8.0 实测）
        assert any(b.key == "to_register" for b in at.button)
        assert any(b.key == "to_login" for b in at.button)

    def test_flip_switch_works(self, offline_cfg, patched):
        """点「立即注册」→ 切到背面（session 记录朝向）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        assert not at.exception
        assert at.session_state.get("login_face", "front") == "front"
        at.button(key="to_register").click().run()
        assert not at.exception
        assert at.session_state["login_face"] == "back"
        # 背面出现「立即登录」入口
        assert any(b.key == "to_login" for b in at.button)

    def test_flip_css_present(self):
        """3D 翻转的 CSS 就位：perspective + rotateY + backface-visibility。"""
        from web.design import COMPONENT_CSS
        assert "perspective: 1200px" in COMPONENT_CSS
        assert "rotateY(180deg)" in COMPONENT_CSS
        assert "backface-visibility: hidden" in COMPONENT_CSS
        assert "cubic-bezier(0.4, 0, 0.2, 1)" in COMPONENT_CSS
        # 45:55 分栏 + 80px 安全边距
        assert "width: 45%" in COMPONENT_CSS
        assert "padding: 80px 24px" in COMPONENT_CSS

    def test_no_script_tags(self, offline_cfg, patched):
        """【回归】页面里不应有**真实的** `<script>` 标签。

        Streamlit 用 `innerHTML` 插入 markdown，**其中的 `<script>` 不会被
        浏览器执行**（v0.8.0 实测：DOM 里有脚本文本但 `window.__x` 是
        `undefined`）。曾经的 bug：登录页用 `<script>` 绑定翻转点击
        → 点了没反应。

        注：① CSS 注释里提到 `<script>` 字样不算（只匹配**成对标签**）；
        ② 注入的 `<style>` 块是设计系统，**排除掉**再查。
        """
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        html = " ".join(m.value for m in at.markdown)
        # 排除注入的 <style>…</style>（设计系统 CSS，含说明性注释）
        body = re.sub(r"<style>.*?</style>", "", html, flags=re.S | re.I)
        assert "<script>" not in body.lower(), (
            "登录页出现真实 <script> 标签——Streamlit 不会执行它（v0.8.0 实测）"
        )
        assert "</script>" not in body.lower(), (
            "登录页出现真实 </script> 结束标签——同上"
        )

    def test_chat_has_no_dead_scripts(self, offline_cfg, patched):
        """【回归】问答页不得有真实 `<script>`——历史遗留的三处是**死代码**。

        v0.8.0 实测发现：`_shortcuts()`（Ctrl+N/Ctrl+F）、`_cite_jump()`
        （查看原文跳转）都靠页面级 JS 监听 → **`<script>` 不执行 → 从来没生效**。
        v0.8.0 已改为：查看原文用**真实 `<a href="?src=...">`**（浏览器原生导航），
        快捷键**明确标注为暂缓**（Streamlit 无键盘 API，待 v1.1 SPA 改造）。
        """
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {"id": 1, "username": "boss", "role": "admin"}
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        body = re.sub(r"<style>.*?</style>", "", html, flags=re.S | re.I)
        assert "<script>" not in body.lower(), (
            "问答页出现真实 <script> 标签——Streamlit 不会执行它（v0.8.0 实测）"
        )

    def test_shell_has_no_dead_scripts(self):
        """【回归】`shell.py` 不得有真实 `<script>`。

        历史：侧栏收起态靠 JS 写 `data-collapsed` 属性 → **死代码**
        （侧栏从未真正收起）。v0.8.0 改为服务端输出 `<style>` 直接收窄侧栏。
        """
        import web.shell as shell_mod
        src = Path(shell_mod.__file__).read_text(encoding="utf-8")
        # 排除注释与 docstring 里的说明性字样
        code = re.sub(r'""".*?"""', "", src, flags=re.S)
        code = re.sub(r"#.*", "", code)
        assert "<script>" not in code, (
            "shell.py 出现真实 <script> 标签——Streamlit 不会执行它（v0.8.0 实测）"
        )

    def test_still_no_role_selector(self, offline_cfg, patched):
        """【安全】v0.8.0 改版**不得**把角色下拉框加回来（AGENTS.md 铁律 §1.8）。"""
        from db import init_db
        init_db(offline_cfg.db_path_abs)
        at = AppTest.from_file(LOGIN_PAGE)
        at.run()
        assert len(at.selectbox) == 0, "注册页出现角色选择下拉框（安全漏洞回归）"


# ---------- 问答页（TC-076） ----------

class TestChatV080:

    def test_header_layered(self, offline_cfg, patched):
        """顶部区域分层：第一行面包屑 + 状态标签。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {"id": 1, "username": "boss", "role": "admin"}
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "sb-crumb" in html
        assert "sb-tags" in html
        # 状态标签：向量检索 / 离线模式
        assert "向量检索" in html

    def test_toolbar_second_row(self, offline_cfg, patched):
        """工具条独立成行（第二行）：新建 / 清空。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {"id": 1, "username": "boss", "role": "admin"}
        at.run()
        assert not at.exception
        assert any(b.key == "new_chat" for b in at.button)
        assert any(b.key == "clear_chat" for b in at.button)

    def test_suggestion_cards(self, offline_cfg, patched):
        """空态：放大插画 + 4 个引导问题卡（2×2 浅灰圆角卡）。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {"id": 1, "username": "boss", "role": "admin"}
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "suggest-item" in html
        assert "suggest-grid" in html
        # 插画
        assert "es-art" in html and "<svg" in html

    def test_suggestion_card_hover_style(self):
        """引导卡 hover 变浅绿底（规格 §二 1）。"""
        from web.design import COMPONENT_CSS
        block = COMPONENT_CSS.split(".suggest-item:hover")[1][:200]
        assert "green-dim" in block


# ---------- 布局与框架（TC-077） ----------

class TestLayoutV080:

    def test_content_widths_unchanged(self):
        """内容区最大宽度：问答 900 / 管理 1200（v0.8.0 不变）。"""
        from web import nav
        assert nav.CONTENT_W == "1200px"
        assert nav.CONTENT_W_CHAT == "900px"

    def test_topbar_and_sidebar_present(self, offline_cfg, patched):
        """48px 顶部栏 + 240px 侧边栏 + 折叠开关。"""
        at = AppTest.from_file(CHAT_PAGE)
        at.session_state["user"] = {"id": 1, "username": "boss", "role": "admin"}
        at.run()
        assert not at.exception
        html = " ".join(m.value for m in at.markdown)
        assert "tb-logo" in html and "tb-search" in html
        assert any(b.key == "theme_toggle" for b in at.button)
        assert any(b.key == "side_collapse" for b in at.button)

    def test_session_item_states_css(self):
        """会话条目：选中态（3px 绿边 + 浅绿底）+ hover 态（浅灰底）。"""
        from web.design import COMPONENT_CSS
        assert '[class*="st-key-sessitem_cur"]' in COMPONENT_CSS
        assert "border-left: 3px solid var(--green)" in COMPONENT_CSS
        assert "green-dim" in COMPONENT_CSS

    def test_table_header_style(self):
        """表头浅灰底 + 加粗（规格 §二 2）。"""
        from web.design import COMPONENT_CSS
        block = COMPONENT_CSS.split(".tbl-th")[1][:260]
        assert "font-weight: 600" in block
        assert "var(--panel2)" in block
