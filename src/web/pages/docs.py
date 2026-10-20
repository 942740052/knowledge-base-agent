"""文档管理页（FR-031，仅 admin，v0.5.0，LLD §1.10）。

上传（增量入库）/ 删除 / 列表 + employee 可见性授权（FR-029 Web 化）。
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent.parent
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import streamlit as st  # noqa: E402

from web import bootstrap  # noqa: E402

cfg = bootstrap.ensure_app()
user = bootstrap.require_login()

if not bootstrap.require_admin(user):
    st.error("权限不足：文档管理仅 admin 可访问（FR-028）")
    st.stop()

from config import get_embedder  # noqa: E402
from db import get_visibility, remove_visibility, set_visibility  # noqa: E402
from document.indexer import add_documents, delete_by_source, list_sources  # noqa: E402
from document.loader import load_document  # noqa: E402
from document.splitter import build_splitter, split_documents  # noqa: E402

st.title("文档管理")
st.caption("上传 / 删除 / 授权（仅 admin 可见）")

embedder = get_embedder(cfg)


def _toggle_visibility(src: str) -> None:
    """授权切换回调（FR-029）：读 checkbox 新值写 doc_visibility，清图缓存。"""
    if st.session_state.get(f"vis_{src}"):
        set_visibility(cfg.db_path_abs, src, "employee")
    else:
        remove_visibility(cfg.db_path_abs, src, "employee")
    bootstrap.clear_graph_cache()


# ---- 上传（FR-031 / FR-006 增量入库） ----
uploaded = st.file_uploader(
    "上传文档（md / txt / pdf / docx）",
    type=["md", "txt", "pdf", "docx"],
    key="uploader",
)
if uploaded is not None:
    if "uploaded_names" not in st.session_state:
        st.session_state["uploaded_names"] = set()
    if uploaded.name not in st.session_state["uploaded_names"]:
        st.session_state["uploaded_names"].add(uploaded.name)
        dest = Path(cfg.data_dir_abs) / uploaded.name
        dest.write_bytes(uploaded.getvalue())
        docs = load_document(str(dest))
        chunks = split_documents(docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap))
        result = add_documents(chunks, embedder, cfg.collection_name, cfg.persist_dir_abs)
        bootstrap.clear_graph_cache()
        st.success(
            f"入库完成：新增 {result['added']} 块"
            f"（更新 {len(result['updated'])} 份 / 新文档 {len(result['created'])} 份）"
        )
        st.rerun()

# ---- 列表 + 删除 + 授权 ----
rows = list_sources(cfg.collection_name, cfg.persist_dir_abs, embedder)
if not rows:
    st.info("知识库暂无文档，请先上传或运行 `build` 入库。")
else:
    employee_visible = set(get_visibility(cfg.db_path_abs, "employee"))
    for r in rows:
        src = r["source"]
        name = Path(src).name or src
        c1, c2, c3 = st.columns([3, 1, 1])
        c1.markdown(f"**{name}** · `{r['chunks']}` 块")
        c2.checkbox(
            "employee 可见",
            value=src in employee_visible,
            key=f"vis_{src}",
            on_change=_toggle_visibility,
            args=(src,),
        )
        if c3.button("删除", key=f"del_{src}"):
            delete_by_source(src, cfg.collection_name, cfg.persist_dir_abs, embedder)
            bootstrap.clear_graph_cache()
            st.rerun()
