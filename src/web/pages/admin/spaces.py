"""管理端 · 知识库空间（FR-036，v0.7.0 管理端改版）。

**v0.8.0 改版要点**（第三轮精修：卡片状态统一 / 层级清晰 / 重心平衡）：
- **当前空间卡**：绿色边框 + **浅绿底色** + **右上角「当前」绿色角标**
  （`.sp-flag`）——与 v0.7.0 的**左上角对勾**并存（对勾标位置、角标标状态）；
- **普通空间卡**：白卡 + 浅阴影，**hover 时轻微上浮（-3px）+ 边框变绿**；
- **新建空间卡**：虚线边框 + 图标文字居中，**尺寸与实体卡完全一致**
  （同 padding / 同栅格轨道 / 同 hover 反馈）；
- **统计卡片**：与文档管理页**完全一致**的设计规范，4 张等宽，左侧图标配
  对应色系浅底色块（绿 / 蓝 / 橙 / 中性）；
- **留白平衡**：加大卡片行间距（32px）与上下留白，避免内容过度靠上、
  页面头重脚轻。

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
  padding: 18px !important;
  box-shadow: var(--shadow-1);
  position: relative;
  transition: border-color var(--dur) var(--ease),
              box-shadow var(--dur) var(--ease),
              transform var(--dur) var(--ease);
}
/* 普通空间卡：hover 时轻微上浮 + 边框变绿（规格 §二 5） */
.st-key-spacegrid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:hover {
  border-color: var(--green);
  box-shadow: var(--shadow-2);
  transform: translateY(-3px);
}
/* 选中态（当前空间）：绿色边框 + **浅绿底色** + 外发光
   （列里有对勾 = 当前空间，v0.8.0 用 `:has(.sp-check)` 判定） */
.st-key-spacegrid [data-testid="stColumn"]:has(.sp-check) {
  border-color: var(--green) !important;
  background: var(--green-dim) !important;
  box-shadow: 0 0 0 3px var(--green-dim) !important;
  transform: none !important;
}
.st-key-spacegrid [data-testid="stColumn"] > div,
.st-key-spacegrid [data-testid="stColumn"] [data-testid="stVerticalBlock"] {
  width: 100% !important; min-width: 0 !important; height: 100% !important;
}
/* ---- 左上角对勾（规格 §二 5）----
   定位已在 design.py 统一（.space-card .sp-check → top/left），
   这里只做本页的细节微调（对勾配色 + 字重）。 */
.st-key-spacegrid .sp-check {
  top: 12px !important; left: 14px !important;
  background: var(--green) !important; color: var(--green-ink) !important;
  font-weight: 700 !important; line-height: 1 !important;
}
/* ---- 右上角「当前」角标（v0.8.0：绿色角标）----
   与左上角对勾并存——对勾标位置，角标标状态。 */
.st-key-spacegrid .sp-flag {
  position: absolute; top: 12px; right: 12px;
  padding: 2px 9px; border-radius: var(--radius-tag);
  background: var(--green); color: var(--green-ink);
  font-size: 11px; font-weight: 600; line-height: 16px;
  letter-spacing: .3px;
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
/* ---- 加号卡片（新建空间）：与业务卡**同尺寸**，虚线描边 ----
   关键：min-height 与业务卡一致 → 尺寸与实体卡完全相同（规格 §二 5）。 */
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
  transform: translateY(-3px) !important;
}
.st-key-spacegrid .gp-plus {
  width: 44px; height: 44px; border-radius: var(--radius-card);
  background: var(--green-dim); color: var(--green);
  display: flex; align-items: center; justify-content: center;
  font-size: 24px; margin: 0 auto 10px;
}
.st-key-spacegrid .gp-title {
  font-size: 14px; font-weight: 500; color: var(--text); text-align: center;
}
.st-key-spacegrid .gp-sub {
  font-size: 12px; color: var(--text2); text-align: center; margin-top: 2px;
}
/* ---- 统计卡：与文档管理页**完全一致**的规范 ----
   4 张等宽白卡 + 浅阴影；左侧图标配对应色系浅底色块（绿 / 蓝 / 橙 / 中性）。 */
.stat-grid .stat-card:nth-child(1) .sc-icon {
  background: var(--green-dim); color: var(--green);
}
.stat-grid .stat-card:nth-child(2) .sc-icon {
  background: var(--adm-blue-dim); color: var(--adm-blue);
}
.stat-grid .stat-card:nth-child(3) .sc-icon {
  background: var(--adm-warn-dim); color: var(--warn);
}
.stat-grid .stat-card:nth-child(4) .sc-icon {
  background: var(--adm-muted-dim); color: var(--text2);
}
/* ---- 切换按钮：贴在卡片底部（次按钮形态） ---- */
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


# 页面局部色板（注入为 CSS 变量）：颜色源头是 design.LEVEL_COLORS 语义色表，
# 浅底色由同一色值派生（8 位 hex = RGB + alpha）——页面不写死色值。
_TINT_CSS = (
    "<style>:root{"
    f"--adm-blue:{design.LEVEL_COLORS['blue']};"
    f"--adm-blue-dim:{design.LEVEL_COLORS['blue']}1A;"
    f"--adm-warn-dim:{design.LEVEL_COLORS['warn']}1E;"
    f"--adm-muted-dim:{design.LEVEL_COLORS['muted']}1A;"
    "}</style>"
)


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

    选中态双重标识（v0.8.0 规格 §二 5）：
    - **左上角对勾**（`.sp-check`）——位置标；
    - **右上角「当前」绿色角标**（`.sp-flag`）——状态标。
    列的 CSS 用 `:has(.sp-check)` 判定「当前空间」（浅绿底 + 绿边框）。
    """
    badge = design.tag("默认", "primary") if is_default else ""
    dot = "" if active else " dim"
    check = '<span class="sp-check">✓</span>' if active else ""
    flag = '<span class="sp-flag">当前</span>' if active else ""
    return (
        f"{check}{flag}"
        f'<div class="sc-head"><span class="dot{dot}"></span>'
        f"<b>{design.esc(name)}</b>{badge}</div>"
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
        st.markdown(_TINT_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">知识库空间</div>'
            '<div class="pg-sub">空间 = 同一持久目录下的独立 Chroma collection，'
            "数据互不影响；切换后管理端的文档 / 权限矩阵随之切换</div>"
            # v0.8.0：加大上方留白 + 下方留白，平衡视觉重心（避免内容过度靠上）
            '<div style="height:24px"></div>',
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

        # ---- 底部概览卡（与文档管理页**完全一致**的统计卡规范，4 张等宽） ----
        total_docs = 0
        total_chunks = 0
        for nm in names:
            d, c = _space_stats(nm, embedder)
            total_docs += d
            total_chunks += c
        st.markdown(
            # v0.8.0：加大卡片行间距 + 上下留白，平衡页面视觉重心
            '<div style="height:32px"></div>'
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
            + "</div>"
            '<div style="height:32px"></div>',
            unsafe_allow_html=True,
        )
