"""管理端 · 知识库空间（FR-036，v0.5.2）。

Trae 风格（demo `mp-spaces` 节）：顶部条 + 空间卡网格（Demo `.space-card`：
状态点 + 名称 + 徽标 + 文档/块数 + 落盘目录说明）+ `stat-bar`。

空间语义：空间 = **同一 persist_dir 下的独立 Chroma collection**，数据完全
隔离、互不影响。本页只做**切换**（写 `st.session_state["collection_name"]`
让当前空间生效），**不新建空间**——新建 = 指定 `--collection` 名称后入库，
collection 由 Chroma 按需创建。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/spaces.py → 上溯四层即 src/
SRC = Path(__file__).resolve().parent.parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap, shell  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

if not bootstrap.require_admin(user):
    st.error("权限不足：管理端仅 admin 可访问（FR-028）")
    st.stop()

from config import get_embedder  # noqa: E402
from document.indexer import list_sources  # noqa: E402

# 默认空间名（Config.collection_name 默认值）——demo 的「默认」徽标
DEFAULT_SPACE = "kb_collection"

# 空间切换按钮：贴 demo `.op` 风格（文字链，非整宽块按钮）
# 注意：Streamlit 把 `st-key-*` 类挂在 stElementContainer 上、button 是其
# 后代（非直接子元素），故选择器必须用后代组合器。
_SWITCH_CSS = """
<style>
[class*="st-key-switchsp_"] button {
  width: auto !important; min-width: 0 !important; height: 24px !important;
  min-height: 24px !important; padding: 3px 10px !important;
  border-radius: 5px !important; border: 1px solid var(--border2) !important;
  background: transparent !important; color: var(--text3) !important;
  font-size: 11.5px !important; font-weight: 400 !important; text-align: left !important;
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


with shell.open_layout("spaces", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：session 覆盖优先（管理端切换后生效），否则取配置
        current = st.session_state.get("collection_name") or cfg.collection_name

        # 顶部条空间胶囊跟随当前空间（demo pickSpace 同步改 mSpace 文本）。
        # admin_topbar 只认 cfg.collection_name，故用 dataclasses.replace 造
        # 一份**副本**传进去——不改原 cfg，也不改全局配置语义。
        bootstrap.admin_topbar("知识库空间", replace(cfg, collection_name=current))
        st.markdown(_SWITCH_CSS, unsafe_allow_html=True)

        embedder = get_embedder(cfg)
        names = _list_collections()
        # 默认空间始终占位展示（即使尚未建库），与 demo 的「默认」徽标一致
        if DEFAULT_SPACE not in names:
            names = [DEFAULT_SPACE] + names

        # 卡片网格（Demo .space-grid 自适应；此处每行两张）
        cols = st.columns(2)
        for idx, name in enumerate(names):
            docs, chunks = _space_stats(name, embedder)
            with cols[idx % 2]:
                st.markdown(
                    bootstrap.space_card(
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

        # 新建空间占位卡（Demo .space-card.ghost：虚线 + ＋）
        with cols[len(names) % 2]:
            st.markdown(
                '<div class="space-card ghost"><div class="sc-head"><b>＋ 新建空间</b></div>'
                '<div class="sc-meta">指定名称即创建</div></div>',
                unsafe_allow_html=True,
            )
            if st.button("查看创建方式", key="new_space_hint"):
                st.info(
                    "新建空间：指定 --collection 名称即创建（FR-036）——"
                    "例如 `python src/main.py build --collection space_new`。"
                )

        st.markdown(
            '<div class="stat-bar"><span>空间 = 同一持久目录下的独立 Chroma collection，'
            "数据互不影响</span>"
            '<span class="mono dim">— --collection / config.collection_name</span></div>',
            unsafe_allow_html=True,
        )
