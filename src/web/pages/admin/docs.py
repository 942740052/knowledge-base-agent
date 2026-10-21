"""管理端 · 文档管理（FR-031，v0.7.0 管理端改版，LLD §1.10.3）。

**v0.7.0 改版要点**（规格 §二 3）：
- **上传区**：标准拖拽上传框——虚线边框 + hover 背景变浅绿 + 居中上传图标 +
  格式限制用灰色小字标注在下方（`.upload-zone` / `.uz-icon` / `.uz-title` /
  `.uz-sub`）；
- **统计卡片**：4 张数据卡片**横向等高**排列，**左侧配对应图标**
  （`design.stat_card(..., icon=...)`），数字加粗放大（24px/600），
  说明文字灰色下沉；
- **文档列表**：从松散布局改为**标准表格**，列定义严格为
  **文件名 | 类型 | 向量块数 | 授权范围 | 上传时间 | 操作**：
  - 「类型」列用 `design.file_icon(ext)` 图标（不再把图标塞在文件名里）；
  - 「授权范围」用 `design.file_permission_tag(vis)` 文字标签；
  - 「向量块数」保留悬浮提示（`<span title="...">`）；
  - 「上传时间」保留倒序；
  - 「操作」列 **hover 才显示**「下载 / 删除 / 权限设置」三个图标钮；
- **表头 / 数据列像素对齐**：用**同一套 `st.columns` 权重**（表头
  `st.columns(W)` + 每行 `st.columns(W)`），不与 HTML `<table>` 混排。

**批量选中的位置说明**：规格把表格列严格限定为 6 列，故**批量勾选框内嵌在
「文件名」列左侧**（不额外占一列），批量操作栏在有选中项时才出现。

**危险操作二次确认**（规格 §三 1）：删除单份 / 批量删除 → 先弹 `st.dialog`
确认框，确认后才真正执行删除。

**关键约定**（沿用 v0.6.0）：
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

from web import bootstrap, design, feedback, shell  # noqa: E402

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

# 页面级局部样式。颜色一律引用 theme.py 的 CSS 变量（AGENTS.md 铁律 §1.10）。
# 注意：Streamlit 把 `st-key-*` 类挂在容器上、button 是其后代（非直接子元素），
# 故选择器一律用后代组合器（AGENTS.md §3.1 纪律 1）。
_ROW_CSS = f"""
<style>
/* ---- 上传区：标准拖拽框（虚线 + hover 变浅绿） ---- */
.st-key-upload_zone_box {{
  border: 1.5px dashed var(--border2);
  border-radius: var(--radius-card);
  padding: 28px 20px 18px;
  background: var(--panel);
  text-align: center;
  margin-bottom: 16px;
  transition: background {design.DUR} {design.EASE}, border-color {design.DUR} {design.EASE};
}}
.st-key-upload_zone_box:hover {{
  border-color: var(--green);
  background: var(--green-dim);
}}
.st-key-upload_zone_box [data-testid="stFileUploaderDropzone"] {{
  background: transparent !important; border: none !important; padding-top: 10px;
}}
.st-key-upload_zone_box [data-testid="stFileUploaderDropzone"] button {{
  background: var(--panel) !important; color: var(--green) !important;
  border: 1px solid var(--green-b) !important;
  border-radius: var(--radius-comp) !important;
  font-size: 13px !important; min-height: 34px !important; padding: 0 18px !important;
  transition: all {design.DUR} {design.EASE} !important;
}}
.st-key-upload_zone_box [data-testid="stFileUploaderDropzone"] button:hover {{
  background: var(--green-dim) !important;
}}
/* 图标块（上传图标） */
.st-key-upload_zone_box .uz-icon {{
  width: 44px; height: 44px; border-radius: var(--radius-card);
  background: var(--green-dim); color: var(--green);
  display: flex; align-items: center; justify-content: center;
  font-size: 22px; margin: 0 auto 10px;
}}
/* 居中：Streamlit 的 markdown 容器默认左对齐 → 显式居中 */
.st-key-upload_zone_box [data-testid="stMarkdownContainer"] {{
  text-align: center !important;
}}
.st-key-upload_zone_box .uz-title {{
  font-size: 14px; font-weight: 500; color: var(--text); line-height: 20px;
  text-align: center;
}}
.st-key-upload_zone_box .uz-sub {{
  font-size: 12px; color: var(--text3); line-height: 18px; margin-top: 2px;
  text-align: center;
}}
/* 上传按钮也居中 */
.st-key-upload_zone_box [data-testid="stFileUploaderDropzone"] {{
  display: flex !important; flex-direction: column !important;
  align-items: center !important; justify-content: center !important;
}}

/* ---- 操作列：图标钮 + hover 才显示 ----
   行容器挂 st-key-docrow_ 前缀的 key，操作区挂 st-key-docact_ 前缀的 key；
   父行 hover 时把操作区淡入（设计系统用 .list-actions 的 opacity 过渡语义，
   但 Streamlit 的 widget 无法被 HTML 标签包裹，故按容器 key 定位）。 */
[class*="st-key-docact_"] {{
  opacity: 0;
  transition: opacity {design.DUR} {design.EASE};
}}
[class*="st-key-docrow_"]:hover [class*="st-key-docact_"],
[class*="st-key-docrow_"]:focus-within [class*="st-key-docact_"] {{
  opacity: 1;
}}
/* 注：按钮选择器必须覆盖 .stButton 与 .stDownloadButton 两种形态，
   且用后代组合器（AGENTS.md §3.1 纪律 1）；比 design.py 的通用规则多一级
   类选择器，保证特异性更高、不会被通用规则盖掉。 */
[class*="st-key-docact_"] .stButton button,
[class*="st-key-docact_"] .stDownloadButton button {{
  width: 28px !important; min-width: 28px !important; height: 28px !important;
  min-height: 28px !important; padding: 0 !important;
  border-radius: var(--radius-tag) !important;
  border: 1px solid transparent !important; background: transparent !important;
  color: var(--text3) !important;
  transition: all {design.DUR} {design.EASE} !important;
}}
[class*="st-key-docact_"] .stButton button:hover,
[class*="st-key-docact_"] .stDownloadButton button:hover {{
  background: var(--panel2) !important; color: var(--text) !important;
  border-color: var(--border2) !important;
}}
[class*="st-key-docact_del_"] .stButton button:hover {{
  background: rgba(239,68,68,.09) !important; color: #EF4444 !important;
  border-color: rgba(239,68,68,.24) !important;
}}

/* ---- 文件名列内的勾选框 ---- */
[class*="st-key-docsel_"] label {{ padding-left: 0 !important; margin-bottom: 0 !important; }}

/* ---- 卡片式模块（筛选 / 批量操作栏） ---- */
.mod-card {{
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 12px 16px; margin-bottom: 16px;
  box-shadow: var(--shadow-1);
}}
</style>
"""

embedder = get_embedder(cfg)

# 表格列权重（表头与每行共用 → 像素级对齐）
# 顺序：文件名 | 类型 | 向量块数 | 授权范围 | 上传时间 | 操作
W = [3.2, 0.7, 1.0, 1.4, 1.5, 1.2]
_COLS = ("文件名", "类型", "向量块数", "授权范围", "上传时间", "操作")


# =============================================================================
# 危险操作二次确认（规格 §三 1）
# =============================================================================
# 确认框本身由 `web/feedback.py` 提供（`request_confirm` → `st.dialog` 弹窗
# → `consume_confirm` 消费结果）。feedback 的确认框只带文案不带**载荷**，
# 故本页把「要删哪些文档」另存到 `_delete_target`，确认后再取用。


def _ask_delete(title: str, detail: str, payload: dict) -> None:
    """登记待删除目标并请求二次确认（确认后才真正删）。"""
    st.session_state["_delete_target"] = payload
    feedback.request_confirm(title, detail, "确认删除", danger=True)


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
            bar = (
                '<div class="progress-track">'
                '<div class="progress-bar" style="width:100%;background:#EF4444"></div></div>'
            )
        else:
            tag_html = design.tag(stage, "warning")
            bar = '<div class="progress-track"><div class="progress-bar" style="width:40%"></div></div>'
        reason = (
            f'<div class="pg-aux" style="color:#EF4444">'
            f'{design.esc(t.get("reason", ""))}</div>'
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
# 概览卡（规格 §二 3：4 张带图标统计卡）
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
    """顶部数据概览卡（4 张等高卡，左侧图标 + 加粗数字 + 灰色说明）。"""
    total_docs = len(rows)
    total_chunks = sum(r["chunks"] for r in rows)
    today_qa = _today_qa_count()
    st.markdown(
        '<div class="stat-grid">'
        + design.stat_card(
            "总文档数", total_docs, "份", "当前知识库空间", icon="📄"
        )
        + design.stat_card(
            "总向量块数", total_chunks, "块", "切片后的可检索单元", icon="🧩"
        )
        + design.stat_card(
            "今日问答次数", "—" if today_qa is None else today_qa, "次",
            "暂无埋点" if today_qa is None else "来自 qa_record 统计",
            icon="💬",
        )
        + design.stat_card("检索平均耗时", "—", "", "暂无埋点", icon="⚡")
        + "</div><div style='height:8px'></div>",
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


def _file_bytes(src: str) -> bytes | None:
    """读源文件内容（供「下载」按钮用）。文件不存在返回 None。"""
    try:
        return Path(src).read_bytes()
    except OSError:
        return None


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

        # ---- 上传区（标准拖拽框：虚线 + 图标 + 格式说明） ----
        with st.container(key="upload_zone_box"):
            st.markdown(
                '<div class="uz-icon">⬆</div>'
                '<div class="uz-title">拖入文件，或点击选择上传</div>'
                '<div class="uz-sub">支持 md / txt / pdf / docx</div>'
                '<div class="uz-sub">入库后自动切分并向量化 · 同名文件去重幂等</div>',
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
            st.markdown(
                '<div class="empty-state">'
                f'<div class="es-art">{design.empty_art("doc")}</div>'
                '<div class="es-title">知识库暂无文档</div>'
                '<div class="es-sub">上传文档或运行 CLI <code>build</code> 入库后，'
                "文档会出现在下方列表</div></div>",
                unsafe_allow_html=True,
            )
        else:
            employee_visible = set(get_visibility(cfg.db_path_abs, "employee"))

            # ---- 筛选器 + 批量操作栏（规格 §三 P1-1） ----
            with st.container(key="filter_bar"):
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
                        "权限", ["全部", "employee 可见", "仅管理员"],
                        key="filter_perm",
                    )
                with f3:
                    st.markdown(
                        "<div style='height:30px'></div>", unsafe_allow_html=True
                    )

            # 依筛选条件过滤
            def _keep(r) -> bool:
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

            # ---- 批量操作栏（有选中项才出现） ----
            if selected:
                b1, b2, b3, b4 = st.columns([1.3, 1.4, 1.2, 3])
                with b1:
                    if st.button(
                        f"批量删除 ({len(selected)})", key="bulk_del",
                        icon=":material/delete:",
                    ):
                        # 危险操作二次确认（规格 §三 1）
                        names = "、".join(
                            Path(s).name for s in list(selected)[:3]
                        )
                        more = (
                            f" 等 {len(selected)} 份" if len(selected) > 3 else ""
                        )
                        _ask_delete(
                            "批量删除文档",
                            f"即将删除 {names}{more}，"
                            "删除后向量库中的对应片段一并移除，且不可恢复。",
                            {"kind": "many", "srcs": list(selected)},
                        )
                with b2:
                    if st.button(
                        "批量授权 employee", key="bulk_vis",
                        icon=":material/visibility:",
                    ):
                        for src in list(selected):
                            set_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        feedback.notify(f"已授权 {len(selected)} 份文档", "success")
                        st.rerun()
                with b3:
                    if st.button(
                        "批量移出", key="bulk_unvis",
                        icon=":material/visibility_off:",
                    ):
                        for src in list(selected):
                            remove_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        feedback.notify(f"已移出 {len(selected)} 份文档", "success")
                        st.rerun()
                with b4:
                    st.markdown(
                        f'<div class="pg-aux">已选 {len(selected)} 项</div>',
                        unsafe_allow_html=True,
                    )

            # =================================================================
            # 文档表格
            # 注：表头与数据行用**同一套 st.columns 权重**（`W`）——Streamlit
            # 两侧按同一个 flex 公式算列宽（`1 1 calc(占比% - 16px)`），
            # 故天然严格对齐；不要用 HTML <table> 混排（那样数据列与表头
            # 必然错位——v0.5.2 的已知缺陷）。
            # =================================================================
            head = st.columns(W)
            for c, label in zip(head, _COLS):
                c.markdown(
                    f'<div class="tbl-th">{design.esc(label)}</div>',
                    unsafe_allow_html=True,
                )

            for i, r in enumerate(shown):
                src = r["source"]
                name = Path(src).name or src
                vis = src in employee_visible
                # 行容器挂 st-key 钩子 → hover 时淡入操作按钮
                with st.container(key=f"docrow_{i}"):
                    c1, c2, c3, c4, c5, c6 = st.columns(W)
                    with c1:
                        # 文件名列：左侧内嵌批量勾选框 + 文件名
                        s1, s2 = st.columns([0.5, 8.0], vertical_alignment="center")
                        with s1:
                            with st.container(key=f"docsel_{i}"):
                                st.checkbox(
                                    "选中", key=f"sel_{src}",
                                    value=src in selected,
                                    label_visibility="collapsed",
                                    on_change=_toggle_selected,
                                    args=(src,),
                                    help="勾选以批量操作",
                                )
                        with s2:
                            st.markdown(
                                f'<div class="cell-main">'
                                f'<span class="cell-name" title="{design.esc(src)}">'
                                f"{design.esc(name)}</span></div>",
                                unsafe_allow_html=True,
                            )
                    with c2:
                        # 「类型」列：独立图标（图标不再塞在文件名里）
                        st.markdown(
                            f'<div class="cell-main">'
                            f'{design.file_icon(Path(src).suffix)}</div>',
                            unsafe_allow_html=True,
                        )
                    with c3:
                        st.markdown(
                            f'<span class="cell-aux" title="文档切片后的向量块数量，'
                            f'数量越多检索粒度越细">{r["chunks"]} 块</span>',
                            unsafe_allow_html=True,
                        )
                    with c4:
                        st.markdown(
                            f'<div>{design.file_permission_tag(vis)}</div>',
                            unsafe_allow_html=True,
                        )
                    with c5:
                        st.markdown(
                            f'<span class="cell-aux">'
                            f'{design.esc(_mtime_str(src))}</span>',
                            unsafe_allow_html=True,
                        )
                    with c6:
                        # 操作列：hover 才淡入（三个图标钮）
                        with st.container(key=f"docact_{i}"):
                            a1, a2, a3 = st.columns(3, vertical_alignment="center")
                            with a1:
                                data = _file_bytes(src)
                                if data is not None:
                                    st.download_button(
                                        "", data=data, file_name=name,
                                        key=f"docact_dl_{i}",
                                        icon=":material/download:",
                                        help="下载原始文件",
                                        width="content",
                                    )
                            with a2:
                                if st.button(
                                    "", key=f"docact_perm_{i}",
                                    icon=":material/manage_accounts:",
                                    help="权限设置（切换 employee 是否可见）",
                                    width="content",
                                ):
                                    if vis:
                                        remove_visibility(
                                            cfg.db_path_abs, src, "employee"
                                        )
                                        feedback.notify(
                                            f"「{name}」已改为仅管理员可见", "success"
                                        )
                                    else:
                                        set_visibility(
                                            cfg.db_path_abs, src, "employee"
                                        )
                                        feedback.notify(
                                            f"「{name}」已授权给 employee 角色", "success"
                                        )
                                    bootstrap.clear_graph_cache()
                                    st.rerun()
                            with a3:
                                if st.button(
                                    "", key=f"docact_del_{i}",
                                    icon=":material/delete:",
                                    help="删除文档", width="content",
                                ):
                                    # 危险操作二次确认（规格 §三 1）
                                    _ask_delete(
                                        "删除文档",
                                        f"即将删除「{name}」，"
                                        "向量库中的对应片段一并移除，且不可恢复。",
                                        {"kind": "one", "src": src},
                                    )

            total_chunks = sum(r["chunks"] for r in rows)
            st.markdown(
                f'<div class="pg-aux" style="margin-top:12px">'
                f"共 <b>{len(rows)}</b> 份文档 · <b>{total_chunks}</b> 块 · "
                f"空间 <b>{design.esc(space)}</b> · 当前显示 {len(shown)} 份"
                "</div>",
                unsafe_allow_html=True,
            )

        # =====================================================================
        # 危险操作的执行段：用户已在确认框点「确认删除」→ 真正执行删除
        # =====================================================================
        if feedback.consume_confirm():
            payload = st.session_state.pop("_delete_target", None) or {}
            if payload.get("kind") == "one":
                src = payload.get("src", "")
                if src:
                    delete_by_source(
                        src, space, cfg.persist_dir_abs, embedder
                    )
                    st.session_state.setdefault("doc_selected", set()).discard(src)
                    feedback.notify(f"已删除「{Path(src).name}」", "success")
            elif payload.get("kind") == "many":
                srcs = list(payload.get("srcs") or [])
                for src in srcs:
                    delete_by_source(
                        src, space, cfg.persist_dir_abs, embedder
                    )
                st.session_state.setdefault("doc_selected", set()).clear()
                feedback.notify(f"已删除 {len(srcs)} 份文档", "success")
            bootstrap.clear_graph_cache()
            st.rerun()
