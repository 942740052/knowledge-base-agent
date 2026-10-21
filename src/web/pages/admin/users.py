"""管理端 · 用户与权限（FR-028 角色权限 / FR-029 文档可见性，v0.5.2）。

Trae 风格（demo `mp-users` 节）：顶部条 + IDE 风格用户表 + 可见性矩阵
（文档 × 角色）。

**角色口径（重要）**：demo 原型矩阵画了 admin / manager / employee 三列，
但数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许 `('admin','employee')`，
全仓无 manager。本页按**两列**落地（LLD §1.10.1 已定稿）：admin 恒亮
（检索不过滤 = 全可见），employee 按 `doc_visibility` 授权亮起。**不改数据
模型**，demo 的 manager 列视为原型稿遗留。

本页**只读**：矩阵的 ● 不做可点击切换——授权写路径本期不开，变更一律走
CLI `python src/main.py user --grant / --revoke`（Web 端并发写易与 CLI
互相覆盖，且权限边界由 FR-028 收口在 admin 侧）。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/users.py → 上溯四层即 src/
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
from db import get_visibility, list_users  # noqa: E402
from document.indexer import list_sources  # noqa: E402

with shell.open_layout("users", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：管理端「知识库空间」页切换后生效（矩阵按当前空间列文档）
        space = st.session_state.get("collection_name") or cfg.collection_name

        bootstrap.admin_topbar("用户与权限", replace(cfg, collection_name=space))

        users = list_users(cfg.db_path_abs)
        employee_visible = get_visibility(cfg.db_path_abs, "employee")

        # 文档清单（矩阵的行）：当前空间向量库里已入库的来源
        # embedder 必须走 config.get_embedder(cfg)——离线模式下是
        # HashEmbeddings，不能硬编码在线模型（否则离线自检直接报错）。
        try:
            sources = [
                r["source"]
                for r in list_sources(space, cfg.persist_dir_abs, get_embedder(cfg))
            ]
        except Exception:
            # 向量库尚未建过（首次启动）→ 矩阵为空，不阻断页面
            sources = []
        total_docs = len(sources)

        # ---- 用户表（Demo `.tbl` 首表） ----
        # 表头与表体同属一个 <table>（demo 的 .tbl 结构：thead + tbody），
        # 列宽由同一张表决定 → 表头与数据列天然严格对齐。
        if users:
            st.markdown(
                '<table class="tbl"><thead><tr>'
                '<th>用户 USER</th><th>角色</th><th>可见文档</th><th>注册时间</th>'
                "</tr></thead><tbody>"
                + bootstrap.user_table_html(users, employee_visible, total_docs)
                + "</tbody></table>",
                unsafe_allow_html=True,
            )
        else:
            st.info("暂无用户，请先注册或运行 CLI `user --register`。")

        # ---- 可见性矩阵（Demo `.tbl matrix`：文档 × 角色，两列） ----
        st.markdown(
            '<div class="sub-ttl">可见性矩阵 '
            "<span>doc_visibility · (source, role) 唯一索引</span></div>",
            unsafe_allow_html=True,
        )
        if sources:
            st.markdown(
                '<table class="tbl matrix"><thead><tr>'
                "<th>文档 \\ 角色</th><th>admin</th><th>employee</th>"
                "</tr></thead><tbody>"
                + bootstrap.visibility_matrix_html(sources, employee_visible)
                + "</tbody></table>",
                unsafe_allow_html=True,
            )
        else:
            st.info("知识库暂无文档，可见性矩阵为空。")

        st.markdown(
            '<div class="stat-bar"><span>admin 列固定全可见（None 不过滤）</span>'
            '<span class="mono dim">— 授权变更走 CLI：user --grant / --revoke</span></div>',
            unsafe_allow_html=True,
        )
