"""管理端 · 知识库空间（FR-036，v0.7.0 管理端改版）。

**v0.7.0 改版要点**（规格 §二 5）：
- **空间卡改网格布局**（`.space-grid`），统一样式（卡片 / 阴影 / 圆角一致）；
- **选中态**：绿色边框 + **左上角对勾**（`.sp-check`），一眼看清「当前正在
  操作哪个空间」；
- **「新建空间」做成加号卡片**（`.space-card.ghost` 视觉），和业务卡片
  视觉统一（不再是一个孤零零的文字按钮）；
- **保留底部概览卡**（用 `design.stat_card(..., icon=...)`，左侧带图标）。

**网格实现说明（v0.7.0 实测坑）**：
Streamlit 没有「网格」组件，且 **HTML 标签无法包裹 widget**
（AGENTS.md §3.1 纪律 3），故不能把 `.space-card` 的 HTML 与「切换到此
空间」按钮塞进同一个 div。解法：**让 `st.columns` 的列本身就是卡片**——
把 `st.columns` 的 horizontal block 覆写成 CSS grid，列即 grid item，
卡片外观由 CSS 画在列上；按钮留在列内（卡片内部），选中态用
`:has(.sp-check)` 判定（列里有对勾 = 当前空间）。

**空间语义**：空间 = **同一 persist_dir 下的独立 Chroma collection**，
数据完全隔离、互不影响。本页只做**切换**（写
`st.session_state["collection_name"]` 让当前空间生效），**不新建空间**
——新建 = 指定 `--collection` 名称后入库，collection 由 Chroma 按需创建。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/spaces.py → 上溯四层即 src/
SRC = Path(__file__).resolve().parent.parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, design, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

if not bootstrap.require_admin(user):
    st.error("权限不足：管理端仅 admin 可访问（FR-028）")
    st.stop()

from config import get_embedder  # noqa: E402
from document.indexer import list_sources  # noqa: E402

# 默认空间名（Config.collection_name 默认值）——「默认」徽标
DEFAULT_SPACE = "kb_collection"

# 页面级局部样式（颜色一律引用 theme.py 的 CSS 变量，AGENTS.md 铁律 §1.10）
# 注意：Streamlit 把 `st-key-*` 类挂在容器上、button 是其后代（非直接子元素），
# 故选择器一律用后代组合器（AGENTS.md §3.1 纪律 1）。
_PAGE_CSS = """
<style>
/* ---- 空间网格：把 columns 的横排改成 CSS grid（列即卡片） ---- */
.st-key-spacegrid [data-testid="stHorizontalBlock"] {
  display: grid !important;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 16px !important;
}
/* grid item 不再吃 flex 尺寸 → 强制铺满轨道 */
.st-key-spacegrid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; flex: none !important;
}
/* ---- 卡片本体：画在列上（与设计系统 .space-card 同形） ---- */
.st-key-spacegrid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
  background: var(--panel);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  padding: 16px !important;
  box-shadow: var(--shadow-1);
  position: relative;
  transition: border-color var(--dur) var(--ease),
              box-shadow var(--dur) var(--ease),
              transform var(--dur) var(--ease);
}
.st-key-spacegrid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:hover {
  border-color: var(--green);
  box-shadow: var(--shadow-2);
  transform: translateY(-2px);
}
/* 选中态：绿边框 + 外发光（列里有对勾 = 当前空间） */
.st-key-spacegrid [data-testid="stColumn"]:has(.sp-check) {
  border-color: var(--green) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
}
.st-key-spacegrid [data-testid="stColumn"] > div,
.st-key-spacegrid [data-testid="stColumn"] [data-testid="stVerticalBlock"] {
  width: 100% !important; min-width: 0 !important; height: 100% !important;
}
/* ---- 左上角对勾（规格要求在左上，design 默认在右上 → 这里覆盖定位） ---- */
.st-key-spacegrid .sp-check {
  position: absolute; top: 12px; right: auto !important; left: 14px !important;
  width: 20px; height: 20px; border-radius: 50%;
  background: var(--green); color: var(--green-ink);
  display: flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 700; line-height: 1;
}
/* 选中时给标题让位，避免对勾压住空间名 */
.st-key-spacegrid [data-testid="stColumn"]:has(.sp-check) .sc-head {
  padding-left: 26px;
}
/* 卡内 markdown 块与「切换到此空间」按钮之间留白，避免 .sc-foot 的
   上边框与按钮贴死（实测二者会重叠）。 */
.st-key-spacegrid [data-testid="stColumn"] [data-testid="stMarkdown"] {
  margin-bottom: 10px !important;
}
.st-key-spacegrid .sc-foot { margin-bottom: 2px; }
/* ---- 加号卡片（新建空间）：与业务卡同构，虚线描边 ---- */
.st-key-spacegrid [data-testid="stColumn"]:has(.gp-plus) {
  border-style: dashed !important;
  border-color: var(--border2) !important;
  background: transparent !important;
  box-shadow: none !important;
  align-items: center; justify-content: center;
}
.st-key-spacegrid [data-testid="stColumn"]:has(.gp-plus):hover {
  border-color: var(--green) !important;
  background: var(--green-dim) !important;
}
.st-key-spacegrid .gp-plus {
  width: 40px; height: 40px; border-radius: var(--radius-card);
  background: var(--green-dim); color: var(--green);
  display: flex; align-items: center; justify-content: center;
  font-size: 22px; margin: 0 auto 8px;
}
.st-key-spacegrid .gp-title {
  font-size: 14px; font-weight: 500; color: var(--text); text-align: center;
}
.st-key-spacegrid .gp-sub {
  font-size: 12px; color: var(--text3); text-align: center; margin-top: 2px;
}
/* ---- 切换按钮：贴在卡片底部 ---- */
[class*="st-key-switchsp_"] button {
  width: auto !important; min-width: 0 !important; height: 26px !important;
  min-height: 26px !important; padding: 0 12px !important;
  border-radius: var(--radius-tag) !important;
  border: 1px solid var(--border2) !important; background: transparent !important;
  color: var(--text3) !important; font-size: 12px !important; font-weight: 400 !important;
  transition: all var(--dur) var(--ease) !important;
}
[class*="st-key-switchsp_"] button:hover {
  color: var(--green) !important; border-color: var(--green-b) !important;
  background: var(--green-dim) !important;
}
</style>
"""


def _list_collections() -> list[str]:
    """列出 persist_dir 下全部 Chroma collection 名（FR-036）。

    chromadb.PersistentClient.list_collections() 返回 collection 对象列表
    （取 .name）。目录不存在时 Chroma 会自建空库，故正常不会抛错；仍用
    try/except 兜底，避免异常页面。
    """
    try:
        import chromadb

        client = chromadb.PersistentClient(path=cfg.persist_dir_abs)
        return sorted(c.name for c in client.list_collections())
    except Exception:
        return []


def _space_stats(name: str, embedder) -> tuple[int, int]:
    """统计某空间的文档份数与块数。

    单个空间失败（未建过 / collection 异常）不影响其他空间——返回 (0, 0)。
    """
    try:
        rows = list_sources(name, cfg.persist_dir_abs, embedder)
        return len(rows), sum(r["chunks"] for r in rows)
    except Exception:
        return 0, 0


def _space_body_html(name: str, active: bool, docs: int, chunks: int,
                     is_default: bool, note: str) -> str:
    """空间卡内容 HTML（标题 + 状态点 + 徽标 + 统计 + 说明）。

    选中态的对勾（`.sp-check`）画在这里——列的 CSS 用 `:has(.sp-check)`
    判定「当前空间」。
    """
    badge = design.tag("默认", "primary") if is_default else ""
    cur = design.tag("当前", "success") if active else ""
    dot = "" if active else " dim"
    check = '<span class="sp-check">✓</span>' if active else ""
    return (
        f"{check}"
        f'<div class="sc-head"><span class="dot{dot}"></span>'
        f"<b>{design.esc(name)}</b>{badge}{cur}</div>"
        f'<div class="sc-meta">{docs} 份文档 · {chunks} 个向量块</div>'
        f'<div class="sc-foot">{design.esc(note)}</div>'
    )


with shell.open_layout("spaces", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：session 覆盖优先（管理端切换后生效），否则取配置
        current = st.session_state.get("collection_name") or cfg.collection_name

        # 顶部条空间胶囊跟随当前空间。admin_topbar 只认 cfg.collection_name，
        # 故用 dataclasses.replace 造**副本**传进去——不改原 cfg。
        bootstrap.admin_topbar("知识库空间", replace(cfg, collection_name=current))
        st.markdown(_PAGE_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">知识库空间</div>'
            '<div class="pg-sub">空间 = 同一持久目录下的独立 Chroma collection，'
            "数据互不影响；切换后管理端的文档 / 权限矩阵随之切换</div>"
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        embedder = get_embedder(cfg)
        names = _list_collections()
        # 默认空间始终占位展示（即使尚未建库），与「默认」徽标一致
        if DEFAULT_SPACE not in names:
            names = [DEFAULT_SPACE] + names

        # ---- 空间卡网格（统一样式 + 选中态 + 加号卡片） ----
        # 列数 = 空间数 + 1（最后一个是「新建空间」加号卡）。
        # CSS grid 覆写后，列数不再决定每行几个——由容器宽度自适应。
        with st.container(key="spacegrid"):
            cols = st.columns(len(names) + 1)
            for idx, name in enumerate(names):
                docs, chunks = _space_stats(name, embedder)
                with cols[idx]:
                    st.markdown(
                        _space_body_html(
                            name,
                            active=(name == current),
                            docs=docs,
                            chunks=chunks,
                            is_default=(name == DEFAULT_SPACE),
                            note=f"chroma persist: {cfg.persist_dir}",
                        ),
                        unsafe_allow_html=True,
                    )
                    if name != current and st.button(
                        "切换到此空间", key=f"switchsp_{idx}"
                    ):
                        st.session_state["collection_name"] = name
                        st.rerun()

            # 加号卡片（新建空间）：与业务卡视觉统一
            with cols[len(names)]:
                st.markdown(
                    '<div class="gp-plus">＋</div>'
                    '<div class="gp-title">新建空间</div>'
                    '<div class="gp-sub">指定名称即创建</div>',
                    unsafe_allow_html=True,
                )
                if st.button("查看创建方式", key="new_space_hint"):
                    st.info(
                        "新建空间：指定 --collection 名称即创建（FR-036）——"
                        "例如 `python src/main.py build --collection space_new`。"
                    )

        # ---- 底部概览卡（带图标统计卡） ----
        total_docs = 0
        total_chunks = 0
        for nm in names:
            d, c = _space_stats(nm, embedder)
            total_docs += d
            total_chunks += c
        st.markdown(
            '<div style="height:24px"></div>'
            '<div class="stat-grid">'
            + design.stat_card(
                "空间数", len(names), "个", "含默认空间", icon="🗂️"
            )
            + design.stat_card(
                "文档总数", total_docs, "份", "全部空间合计", icon="📄"
            )
            + design.stat_card(
                "向量块总数", total_chunks, "块", "全部空间合计", icon="🧩"
            )
            + design.stat_card(
                "当前空间", current, "", "管理端当前操作对象", icon="🎯"
            )
            + "</div>",
            unsafe_allow_html=True,
        )
