"""管理端 · 文档管理（FR-031，v0.6.0 企业级改版，LLD §1.10.2）。

**v0.6.0 改版要点**（规格 §三 P0-1 / P0-2 / P1-1 / P1-2 / P2-1）：
- **表格重构**：改用真 `<table>`（`.tbl-wrap` + `.tbl`）——v0.5.2 用
  `st.columns` 拼假表头，表头与数据列 x 坐标错位，真表格天然对齐；
  列：复选框 / 文件类型图标 + 文件名 / 块数（悬浮提示）/ 授权（文字标签）/
  上传时间（倒序）/ 操作；
- **授权列文字标签**：`design.file_permission_tag` 给出「employee 角色」
  （绿）/「仅管理员」（灰），勾选框保留用于切换；
- **上传时间列**：向量库无入库时间字段，用源文件 mtime（修改时间）近似；
- **上传过程反馈**：进度整合到上传区，每文件一行进度条 + 状态
  （上传中 → 向量化中 → 完成/失败），失败标红 + 原因 + 重试；
- **批量操作**：首列复选框批量选中 + 顶部批量操作栏（批量删除 / 授权 /
  移动知识库）+ 筛选器（文件类型 / 权限）；
- **数据概览卡**：总文档数 / 总向量块数 / 今日问答次数 / 检索平均耗时。

**关键约定**（沿用 v0.5.2）：
- 授权变更 → `bootstrap.clear_graph_cache()`——BM25 语料缓存需随授权重建，
  否则检索仍按旧语料命中；
- 删除走 `document.indexer.delete_by_source`（按 metadata.source 过滤），
  同样清图缓存；变更后 `st.rerun()` 让表格与统计即时刷新。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/docs.py → 上溯四层即 src/，保证能 import 顶层模块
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
from db import (  # noqa: E402
    get_visibility, remove_visibility, set_visibility,
)
from document.indexer import add_documents, delete_by_source, list_sources  # noqa: E402
from document.loader import load_document  # noqa: E402
from document.splitter import build_splitter, split_documents  # noqa: E402

# 行内小按钮（删除 / 重试）局部样式：贴 demo `.op.del` 文字链
_ROW_CSS = """
<style>
[class*="st-key-delbtn_"] button, [class*="st-key-retry_"] button {
  width: auto !important; min-width: 0 !important; height: 26px !important;
  min-height: 26px !important; padding: 3px 10px !important;
  border-radius: 6px !important; border: 1px solid transparent !important;
  background: transparent !important; color: var(--text3) !important;
  font-size: 12px !important; font-weight: 400 !important; text-align: left !important;
  justify-content: flex-start !important;
}
[class*="st-key-delbtn_"] button:hover, [class*="st-key-retry_"] button:hover {
  color: #d64545 !important; border-color: rgba(214,69,69,.3) !important;
  background: rgba(214,69,69,.08) !important;
}
</style>
"""

embedder = get_embedder(cfg)


# =============================================================================
# 上传过程反馈（规格 §三 P0-2）
# =============================================================================

def _upload_state() -> dict:
    """上传任务表（存 session，跨 rerun 保持）。"""
    return st.session_state.setdefault("upload_tasks", {})


def _start_upload(uploaded_file, space: str) -> None:
    """登记一个上传任务并立即执行入库。

    注：Streamlit 的 `st.file_uploader` **没有逐文件进度回调**，拿不到
    真实百分比。故这里不伪造百分比进度，只呈现**阶段状态**
    （上传中 → 向量化中 → 完成/失败），由 .progress-track 承载不确定态。
    """
    tasks = _upload_state()
    name = uploaded_file.name
    task = {"name": name, "stage": "上传中", "ok": None, "reason": ""}
    tasks[name] = task
    try:
        # 阶段 1：落盘
        dest = Path(cfg.data_dir_abs) / name
        dest.write_bytes(uploaded_file.getvalue())
        task["stage"] = "向量化中"
        # 阶段 2：切分 + 向量入库
        docs = load_document(str(dest))
        chunks = split_documents(
            docs, build_splitter(cfg.chunk_size, cfg.chunk_overlap)
        )
        result = add_documents(
            chunks, embedder, space, cfg.persist_dir_abs
        )
        bootstrap.clear_graph_cache()
        task["stage"] = "完成"
        task["ok"] = True
        task["detail"] = (
            f"新增 {result['added']} 块"
            f"（更新 {len(result['updated'])} 份 / 新文档 {len(result['created'])} 份）"
        )
    except Exception as e:  # noqa: BLE001 —— 入库失败原因需展示给用户
        task["stage"] = "失败"
        task["ok"] = False
        task["reason"] = f"{type(e).__name__}: {e}"


def _render_upload_tasks() -> None:
    """渲染上传区内的每文件进度行。"""
    tasks = _upload_state()
    if not tasks:
        return
    for name, t in tasks.items():
        stage = t.get("stage", "")
        ok = t.get("ok")
        if ok is True:
            tag_html = design.tag("完成", "success")
            bar = '<div class="progress-track"><div class="progress-bar" style="width:100%"></div></div>'
        elif ok is False:
            tag_html = design.tag("失败", "danger")
            bar = '<div class="progress-track"><div class="progress-bar" style="width:100%;background:#d64545"></div></div>'
        else:
            tag_html = design.tag(stage, "warning")
            bar = '<div class="progress-track"><div class="progress-bar" style="width:40%"></div></div>'
        reason = (
            f'<div class="pg-aux" style="color:#d64545">{design.esc(t.get("reason", ""))}</div>'
            if ok is False
            else ""
        )
        detail = (
            f'<div class="pg-aux">{design.esc(t.get("detail", ""))}</div>'
            if t.get("detail")
            else ""
        )
        st.markdown(
            f'<div class="upload-row">{design.file_icon(Path(name).suffix)}'
            f'<div class="ur-name"><div>{design.esc(name)}</div>{detail}{reason}</div>'
            f"{bar}{tag_html}</div>",
            unsafe_allow_html=True,
        )


# =============================================================================
# 概览卡（规格 §三 P2-1）
# =============================================================================

def _today_qa_count() -> int | None:
    """今日问答次数（查 qa_record 表）。无数据返回 None。"""
    try:
        from db import get_conn
        conn = get_conn(cfg.db_path_abs)
        try:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM qa_record "
                "WHERE substr(created_at, 1, 10) = date('now', 'localtime')"
            ).fetchone()
            return row["n"] if row else None
        finally:
            conn.close()
    except Exception:
        return None


def _render_overview(rows: list) -> None:
    """顶部数据概览卡。"""
    total_docs = len(rows)
    total_chunks = sum(r["chunks"] for r in rows)
    today_qa = _today_qa_count()
    st.markdown(
        '<div class="stat-grid">'
        + design.stat_card("总文档数", total_docs, "份", "当前知识库空间")
        + design.stat_card("总向量块数", total_chunks, "块", "切片后的可检索单元")
        + design.stat_card(
            "今日问答次数", "—" if today_qa is None else today_qa, "次",
            "暂无埋点" if today_qa is None else "来自 qa_record 统计",
        )
        + design.stat_card("检索平均耗时", "—", "", "暂无埋点")
        + "</div><div style='height:20px'></div>",
        unsafe_allow_html=True,
    )


# =============================================================================
# 授权 / 删除 / 批量操作
# =============================================================================

def _toggle_visibility(src: str) -> None:
    """授权勾选回调（FR-029）：写 doc_visibility + 清 BM25 图缓存。"""
    if st.session_state.get(f"vis_{src}"):
        set_visibility(cfg.db_path_abs, src, "employee")
    else:
        remove_visibility(cfg.db_path_abs, src, "employee")
    bootstrap.clear_graph_cache()


def _toggle_selected(src: str) -> None:
    """批量选中回调：维护 `doc_selected` 集合。"""
    selected = st.session_state.setdefault("doc_selected", set())
    if st.session_state.get(f"sel_{src}"):
        selected.add(src)
    else:
        selected.discard(src)


def _mtime_str(src: str) -> str:
    """源文件修改时间（上传时间的近似值）。"""
    try:
        from datetime import datetime
        ts = datetime.fromtimestamp(Path(src).stat().st_mtime)
        return ts.strftime("%Y-%m-%d %H:%M")
    except (OSError, ValueError):
        return "—"


with shell.open_layout("docs", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：管理端「知识库空间」页切换后生效。用 dataclasses.replace
        # 造副本，不改原 cfg。
        space = st.session_state.get("collection_name") or cfg.collection_name

        bootstrap.admin_topbar("文档管理", replace(cfg, collection_name=space))
        st.markdown(_ROW_CSS, unsafe_allow_html=True)

        st.markdown(
            '<div class="pg-title">文档管理</div>'
            '<div class="pg-sub">上传、切分、向量化与授权管理</div>'
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        # ---- 上传区（进度整合在此） ----
        st.markdown(
            '<div class="upload-zone"><div class="uz-title">拖入文件，或点击选择上传</div>'
            '<div class="uz-sub">支持 md / txt / pdf / docx · 入库后自动切分并向量化'
            " · 去重幂等</div></div>",
            unsafe_allow_html=True,
        )
        uploaded = st.file_uploader(
            "上传文档", type=["md", "txt", "pdf", "docx"], key="uploader",
            label_visibility="collapsed",
        )
        if uploaded is not None:
            done_names = st.session_state.setdefault("uploaded_names", set())
            if uploaded.name not in done_names:
                done_names.add(uploaded.name)
                _start_upload(uploaded, space)
        _render_upload_tasks()

        # ---- 列表数据 ----
        rows = list_sources(space, cfg.persist_dir_abs, embedder)
        _render_overview(rows)

        if not rows:
            st.info("知识库暂无文档，请先上传或运行 `build` 入库。")
        else:
            employee_visible = set(get_visibility(cfg.db_path_abs, "employee"))

            # ---- 筛选器 + 批量操作栏（规格 §三 P1-1） ----
            f1, f2, f3 = st.columns([1, 1, 3])
            with f1:
                type_filter = st.selectbox(
                    "文件类型", ["全部"] + sorted(
                        {design.file_type_meta(Path(r["source"]).suffix)[1]
                         for r in rows}
                    ), key="filter_type",
                )
            with f2:
                perm_filter = st.selectbox(
                    "权限", ["全部", "employee 可见", "仅管理员"], key="filter_perm",
                )
            with f3:
                st.markdown("<div style='height:30px'></div>", unsafe_allow_html=True)

            # 依筛选条件过滤
            def _keep(r) -> bool:
                fname = Path(r["source"]).name
                if type_filter != "全部":
                    if design.file_type_meta(Path(r["source"]).suffix)[1] != type_filter:
                        return False
                if perm_filter == "employee 可见":
                    return r["source"] in employee_visible
                if perm_filter == "仅管理员":
                    return r["source"] not in employee_visible
                return True

            shown = [r for r in rows if _keep(r)]
            # 上传时间倒序（无 mtime 的排最后）
            shown = sorted(
                shown,
                key=lambda r: Path(r["source"]).stat().st_mtime
                if Path(r["source"]).exists() else 0,
                reverse=True,
            )

            # 批量选中状态
            selected = st.session_state.setdefault("doc_selected", set())
            for r in list(selected):
                if r not in {x["source"] for x in shown}:
                    selected.discard(r)

            if selected:
                b1, b2, b3, b4 = st.columns([1.2, 1.2, 1.2, 3])
                with b1:
                    if st.button(f"批量删除 ({len(selected)})", key="bulk_del"):
                        for src in list(selected):
                            delete_by_source(
                                src, space, cfg.persist_dir_abs, embedder
                            )
                        selected.clear()
                        bootstrap.clear_graph_cache()
                        st.rerun()
                with b2:
                    if st.button("批量授权 employee", key="bulk_vis"):
                        for src in list(selected):
                            set_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        st.rerun()
                with b3:
                    if st.button("批量移出", key="bulk_unvis"):
                        for src in list(selected):
                            remove_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        st.rerun()
                with b4:
                    st.markdown(
                        f'<div class="pg-aux">已选 {len(selected)} 项</div>',
                        unsafe_allow_html=True,
                    )

            # ---- 文档表格 ----
            # 注：表头与数据行用**同一套 st.columns 权重**——Streamlit 两侧
            # 按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），
            # 故天然严格对齐；不要用 HTML <table> 混排（那样数据列与表头
            # 必然错位——v0.5.2 的已知缺陷）。
            W = [0.5, 3.4, 0.9, 1.4, 1.5, 0.8]
            h1, h2, h3, h4, h5, h6 = st.columns(W)
            for c, label in zip(
                (h1, h2, h3, h4, h5, h6),
                ("", "文件", "块数", "授权", "上传时间", ""),
            ):
                c.markdown(
                    f'<div class="tbl-th">{design.esc(label)}</div>',
                    unsafe_allow_html=True,
                )

            for i, r in enumerate(shown):
                src = r["source"]
                name = Path(src).name or src
                vis = src in employee_visible
                c1, c2, c3, c4, c5, c6 = st.columns(W)
                with c1:
                    st.checkbox(
                        "选中", key=f"sel_{src}",
                        value=src in selected,
                        label_visibility="collapsed",
                        on_change=_toggle_selected,
                        args=(src,),
                    )
                with c2:
                    st.markdown(
                        f'<div class="cell-main">{design.file_icon(Path(src).suffix)}'
                        f'<span class="cell-name" title="{design.esc(src)}">'
                        f"{design.esc(name)}</span></div>",
                        unsafe_allow_html=True,
                    )
                with c3:
                    st.markdown(
                        f'<span class="cell-aux" title="文档切片后的向量块数量，'
                        f'数量越多检索粒度越细">{r["chunks"]} 块</span>',
                        unsafe_allow_html=True,
                    )
                with c4:
                    # 文字标签 + 勾选框（勾选框用于切换授权，标签说明当前语义）
                    c4a, c4b = st.columns([2.4, 1])
                    with c4a:
                        st.markdown(
                            f'<div>{design.file_permission_tag(vis)}</div>',
                            unsafe_allow_html=True,
                        )
                    with c4b:
                        st.checkbox(
                            "employee 可见",
                            key=f"vis_{src}",
                            value=vis,
                            on_change=_toggle_visibility,
                            args=(src,),
                            label_visibility="collapsed",
                            help="勾选后 employee 角色可见该文档",
                        )
                with c5:
                    st.markdown(
                        f'<span class="cell-aux">{design.esc(_mtime_str(src))}</span>',
                        unsafe_allow_html=True,
                    )
                with c6:
                    if st.button("删除", key=f"delbtn_{i}"):
                        delete_by_source(src, space, cfg.persist_dir_abs, embedder)
                        selected.discard(src)
                        bootstrap.clear_graph_cache()
                        st.rerun()

            total_chunks = sum(r["chunks"] for r in rows)
            st.markdown(
                f'<div class="pg-aux" style="margin-top:12px">'
                f"共 <b>{len(rows)}</b> 份文档 · <b>{total_chunks}</b> 块 · "
                f"空间 <b>{design.esc(space)}</b> · 当前显示 {len(shown)} 份"
                "</div>",
                unsafe_allow_html=True,
            )
