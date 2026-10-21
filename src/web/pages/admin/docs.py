"""管理端 · 文档管理（FR-031，v0.5.2，LLD §1.10.1）。

由 v0.5.0 的 `pages/docs.py` 迁移而来（路由 `/docs` → `/admin/docs`），
功能保持不变，唯一结构性变化是侧栏：问答端 `bootstrap.sidebar` →
管理端三栏外壳 `shell.open_layout(..., side_kind="admin")`（CONSOLE 四项
+ admin 用户卡，bootstrap.admin_sidebar）。

Trae 风格（demo `mp-docs` 节）：顶部条 `console/管理/文档管理` + 上传区
（file_uploader，CSS 已虚线框美化）+ IDE 风格文档表格（`.tbl-head` 表头 +
`.fico` 类型角标 + 来源 + 块数 + employee 授权勾选 + 删除）+ `stat-bar`。

关键约定：
- 授权勾选走 `db.set_visibility` / `remove_visibility`（(source, role) 唯一
  索引保证幂等），变更后必须 `bootstrap.clear_graph_cache()`——BM25 语料
  缓存需随授权重建，否则检索仍按旧语料命中；
- 删除走 `document.indexer.delete_by_source`（按 metadata.source 过滤），
  同样清图缓存；两者结束后都 `st.rerun()` 让表格与统计条即时刷新。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/docs.py → 上溯四层即 src/，保证能 import 顶层模块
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
from db import get_visibility, remove_visibility, set_visibility  # noqa: E402
from document.indexer import add_documents, delete_by_source, list_sources  # noqa: E402
from document.loader import load_document  # noqa: E402
from document.splitter import build_splitter, split_documents  # noqa: E402

# 行内「删除」：贴 demo `.op.del`（文字链）——bootstrap 默认按钮是整宽块，
# 表格末列需用文字链，故按 widget key（st-key-delbtn_*）局部覆写。
# 注意：Streamlit 把 `st-key-*` 类挂在 stElementContainer 上、button 是其
# 后代（非直接子元素），故选择器必须用后代组合器。
_ROW_CSS = """
<style>
[class*="st-key-delbtn_"] button {
  width: auto !important; min-width: 0 !important; height: 24px !important;
  min-height: 24px !important; padding: 3px 10px !important;
  border-radius: 5px !important; border: 1px solid transparent !important;
  background: transparent !important; color: var(--text3) !important;
  font-size: 11.5px !important; font-weight: 400 !important; text-align: left !important;
}
[class*="st-key-delbtn_"] button:hover {
  color: var(--err) !important; border-color: var(--err) !important;
  background: color-mix(in srgb, var(--err) 9%, transparent) !important;
}
/* 表头与列对齐：Streamlit 列容器 gap=16px、列宽公式为
   `flex: 1 1 calc(权重占比% - 16px)`；表头用同一套公式复刻，
   使「来源 / 块数 / 授权 / 删除」四列与下方 st.columns 行严格对齐。 */
.tbl-head.doc-head { padding: 7px 0; gap: 16px; }
.tbl-head.doc-head > span { min-width: 0; }
</style>
"""

embedder = get_embedder(cfg)


def _toggle_visibility(src: str) -> None:
    """授权勾选回调（FR-029）：写 doc_visibility + 清 BM25 图缓存。"""
    if st.session_state.get(f"vis_{src}"):
        set_visibility(cfg.db_path_abs, src, "employee")
    else:
        remove_visibility(cfg.db_path_abs, src, "employee")
    bootstrap.clear_graph_cache()


with shell.open_layout("docs", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：管理端「知识库空间」页切换后生效（demo 语义：检索/入库
        # /评测均在此空间）。用 dataclasses.replace 造副本，不改原 cfg。
        space = st.session_state.get("collection_name") or cfg.collection_name

        bootstrap.admin_topbar("文档管理", replace(cfg, collection_name=space))
        st.markdown(_ROW_CSS, unsafe_allow_html=True)

        # ---- 上传（FR-031 / FR-006 增量入库） ----
        uploaded = st.file_uploader(
            "拖入文件，或点击选择上传",
            type=["md", "txt", "pdf", "docx"],
            key="uploader",
        )
        st.markdown(
            '<div class="mono dim" style="font-size:10.5px;margin:-6px 0 14px">'
            "支持 md / txt / pdf / docx · 入库后自动切分并向量化 · 去重幂等</div>",
            unsafe_allow_html=True,
        )
        if uploaded is not None:
            if "uploaded_names" not in st.session_state:
                st.session_state["uploaded_names"] = set()
            if uploaded.name not in st.session_state["uploaded_names"]:
                st.session_state["uploaded_names"].add(uploaded.name)
                dest = Path(cfg.data_dir_abs) / uploaded.name
                dest.write_bytes(uploaded.getvalue())
                docs = load_document(str(dest))
                chunks = split_documents(
                    docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap)
                )
                result = add_documents(
                    chunks, embedder, space, cfg.persist_dir_abs
                )
                bootstrap.clear_graph_cache()
                st.success(
                    f"入库完成：新增 {result['added']} 块"
                    f"（更新 {len(result['updated'])} 份 / 新文档 {len(result['created'])} 份）"
                )
                st.rerun()

        # ---- 列表 + 删除 + 授权（IDE 风格表格） ----
        rows = list_sources(space, cfg.persist_dir_abs, embedder)
        if not rows:
            st.info("知识库暂无文档，请先上传或运行 `build` 入库。")
        else:
            employee_visible = set(get_visibility(cfg.db_path_abs, "employee"))
            # 表头用与 st.columns 相同的权重 [4, 1.2, 1.4, 0.8] 与 16px gap，
            # 复刻 Streamlit 的列宽公式 `1 1 calc(占比% - 16px)`，
            # 保证表头列与下方数据列严格对齐
            st.markdown(
                '<div class="tbl-head doc-head">'
                '<span style="flex:1 1 calc(54.0541% - 16px)">来源 SOURCE</span>'
                '<span style="flex:1 1 calc(16.2162% - 16px)">块数</span>'
                '<span style="flex:1 1 calc(18.9189% - 16px)">授权 employee</span>'
                '<span style="flex:1 1 calc(10.8108% - 16px)"></span></div>',
                unsafe_allow_html=True,
            )
            for i, r in enumerate(rows):
                src = r["source"]
                name = Path(src).name or src
                ext = (Path(src).suffix or "").lstrip(".").upper() or "?"
                c1, c2, c3, c4 = st.columns([4, 1.2, 1.4, 0.8])
                c1.markdown(
                    f'<span class="fico">{ext}</span><span class="src-name">{name}</span>',
                    unsafe_allow_html=True,
                )
                c2.markdown(
                    f'<span class="chunks mono">{r["chunks"]} 块</span>',
                    unsafe_allow_html=True,
                )
                with c3:
                    st.checkbox(
                        "employee",
                        value=src in employee_visible,
                        key=f"vis_{src}",
                        on_change=_toggle_visibility,
                        args=(src,),
                        label_visibility="collapsed",
                    )
                with c4:
                    if st.button("删除", key=f"delbtn_{i}"):
                        delete_by_source(
                            src, space, cfg.persist_dir_abs, embedder
                        )
                        bootstrap.clear_graph_cache()
                        st.rerun()

            total_chunks = sum(r["chunks"] for r in rows)
            st.markdown(
                f'<div class="stat-bar"><span>共 <b>{len(rows)}</b> 份文档 · '
                f'<b>{total_chunks}</b> 块 · 空间 <b>{space}</b></span>'
                f'<span class="mono dim">— delete-by-source 幂等 · 唯一索引防重</span></div>',
                unsafe_allow_html=True,
            )
