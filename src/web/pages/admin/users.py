"""管理端 · 用户与权限（FR-028 角色权限 / FR-029 文档可见性，v0.6.0）。

**v0.6.0 改版**：从「只读的两张平铺表」升级为**标准 RBAC（基于角色的访问
控制，把权限按角色分配给用户的一种做法）三级结构**：

1. **用户列表**——用户名 / 角色（**可切换**）/ 可见文档数 / 注册时间；
2. **角色列表**——admin / employee 两个角色的语义说明
   （数据库 CHECK 约束只允许这两个，全仓无 manager，**不引入**）；
3. **权限分配**——文档 × 角色矩阵，**可点击切换** employee 行的授权。

**角色口径（重要）**：demo 原型矩阵画了 admin / manager / employee 三列，
但数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许 `('admin','employee')`。
本页按**两列**落地：admin 恒亮（检索不过滤 = 全可见），
employee 按 `doc_visibility` 授权亮起。**不改数据模型**。

**v0.5.2 是只读的**（授权写路径走 CLI `user --grant / --revoke`），
v0.6.0 开放了 Web 端写路径——角色分配能力**完全收归本管理端**
（注册页已移除角色自选，见 AGENTS.md 铁律 §1.8）。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/users.py → 上溯四层即 src/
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
from db import get_visibility, list_users, remove_visibility, set_visibility  # noqa: E402
from document.indexer import list_sources  # noqa: E402

# 角色语义说明（角色列表卡片用）
ROLES = [
    (
        "admin",
        "管理员",
        "全库可见 · 可管理文档 / 用户 / 空间 / 日志；"
        "检索不过滤（可见性查询返回 None 表示不过滤）",
        "success",
    ),
    (
        "employee",
        "普通员工",
        "按授权文档可见（doc_visibility 表按 (source, role) 唯一索引记录）；"
        "可见文档由管理员在下方「权限分配」中逐项勾选",
        "primary",
    ),
]


def _set_role(user_id: int, role: str) -> tuple[bool, str]:
    """改用户角色（v0.6.0 新增写路径）。

    实现说明：不改 `db.py`（新增方法会牵动 LLD 与其它调用方），
    这里用 `db.get_conn` 直连执行 UPDATE——`user.role` 有 CHECK 约束
    ('admin','employee')，非法值会被数据库拒绝。

    Returns:
        (是否成功, 提示文案)
    """
    if role not in ("admin", "employee"):
        return False, f"非法角色：{role}"
    from db import get_conn

    conn = get_conn(cfg.db_path_abs)
    try:
        with conn:
            conn.execute("UPDATE user SET role = ? WHERE id = ?", (role, user_id))
    except Exception as e:  # noqa: BLE001 —— 需把失败原因回显给管理员
        return False, f"角色变更失败：{e}"
    finally:
        conn.close()
    return True, f"已将用户角色改为 {role}"


def _toggle_doc_auth(src: str) -> None:
    """文档授权勾选回调：写 doc_visibility + 清 BM25 图缓存。"""
    if st.session_state.get(f"perm_{src}"):
        set_visibility(cfg.db_path_abs, src, "employee")
    else:
        remove_visibility(cfg.db_path_abs, src, "employee")
    bootstrap.clear_graph_cache()


with shell.open_layout("users", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：管理端「知识库空间」页切换后生效（矩阵按当前空间列文档）
        space = st.session_state.get("collection_name") or cfg.collection_name

        bootstrap.admin_topbar("用户与权限", replace(cfg, collection_name=space))

        st.markdown(
            '<div class="pg-title">用户与权限</div>'
            '<div class="pg-sub">RBAC 三级管理：用户列表 → 角色列表 → 权限分配</div>'
            '<div style="height:16px"></div>',
            unsafe_allow_html=True,
        )

        users = list_users(cfg.db_path_abs)
        employee_visible = set(get_visibility(cfg.db_path_abs, "employee"))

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

        # =====================================================================
        # ① 用户列表
        # =====================================================================
        st.markdown(
            '<div class="card"><div class="card-head">'
            '<span class="pg-sub">① 用户列表</span>'
            f'<span class="pg-aux" style="margin-left:auto">共 {len(users)} 个账号</span>'
            "</div>",
            unsafe_allow_html=True,
        )

        if users:
            W = [2, 1.4, 1, 1.6, 1.2]
            h1, h2, h3, h4, h5 = st.columns(W)
            for c, label in zip(
                (h1, h2, h3, h4, h5),
                ("用户", "角色", "可见文档", "注册时间", ""),
            ):
                c.markdown(
                    f'<div class="tbl-th">{design.esc(label)}</div>',
                    unsafe_allow_html=True,
                )

            for u in users:
                uid = u["id"]
                uname = u["username"]
                role = u["role"]
                vis_count = total_docs if role == "admin" else sum(
                    1 for s in sources if s in employee_visible
                )
                c1, c2, c3, c4, c5 = st.columns(W)
                with c1:
                    st.markdown(
                        f'<div class="cell-main"><span class="avatar-sm u">'
                        f'{design.esc(uname[:1].upper())}</span>'
                        f'<span class="cell-name">{design.esc(uname)}</span></div>',
                        unsafe_allow_html=True,
                    )
                with c2:
                    # 角色切换：下拉改角色（防自降级——不能把自己降成 employee）
                    is_self = uid == user["id"]
                    options = ["employee", "admin"]
                    try:
                        picked = st.selectbox(
                            "角色",
                            options,
                            index=options.index(role) if role in options else 0,
                            key=f"role_{uid}",
                            disabled=is_self,
                            label_visibility="collapsed",
                            help=(
                                "不能修改自己的角色（避免把自己锁在门外）"
                                if is_self
                                else "切换该用户的角色"
                            ),
                        )
                    except Exception:
                        picked = role
                    if picked != role and not is_self:
                        ok, msg = _set_role(uid, picked)
                        if ok:
                            st.session_state["flash"] = ("success", msg)
                        else:
                            st.session_state["flash"] = ("error", msg)
                        st.rerun()
                with c3:
                    st.markdown(
                        f'<span class="cell-aux">{vis_count} 份</span>',
                        unsafe_allow_html=True,
                    )
                with c4:
                    st.markdown(
                        f'<span class="cell-aux">'
                        f'{design.esc(str(u.get("created_at", "—")))}</span>',
                        unsafe_allow_html=True,
                    )
                with c5:
                    tag_kind = "success" if role == "admin" else "primary"
                    st.markdown(
                        f'<div>{design.tag(role, tag_kind)}</div>',
                        unsafe_allow_html=True,
                    )
        else:
            st.info("暂无用户，请先注册或运行 CLI `user --register`。")

        st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

        # ---- 全局提示（角色变更结果） ----
        flash = st.session_state.pop("flash", None)
        if flash:
            kind, msg = flash
            st.markdown(design.alert(msg, kind), unsafe_allow_html=True)

        # =====================================================================
        # ② 角色列表
        # =====================================================================
        st.markdown(
            '<div class="card"><div class="card-head">'
            '<span class="pg-sub">② 角色列表</span>'
            '<span class="pg-aux" style="margin-left:auto">'
            "数据库 CHECK 约束仅允许 admin / employee</span>"
            "</div>",
            unsafe_allow_html=True,
        )
        r1, r2 = st.columns(2)
        for col, (rkey, rname, rdesc, rkind) in zip((r1, r2), ROLES):
            with col:
                cnt = sum(1 for u in users if u["role"] == rkey)
                st.markdown(
                    f'<div class="card card-tight" style="margin-bottom:8px">'
                    f'<div class="sc-head">{design.tag(rname, rkind)}'
                    f'<span class="pg-aux" style="margin-left:auto">{cnt} 人</span></div>'
                    f'<div class="pg-aux" style="line-height:1.8">{design.esc(rdesc)}</div>'
                    f"</div>",
                    unsafe_allow_html=True,
                )

        st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)

        # =====================================================================
        # ③ 权限分配（文档 × 角色矩阵，可点击切换）
        # =====================================================================
        st.markdown(
            '<div class="card"><div class="card-head">'
            '<span class="pg-sub">③ 权限分配</span>'
            '<span class="pg-aux" style="margin-left:auto">'
            "admin 恒全可见（不过滤）· employee 按勾选授权</span>"
            "</div>",
            unsafe_allow_html=True,
        )

        if not sources:
            st.info("知识库暂无文档，权限分配矩阵为空。")
        else:
            h1, h2 = st.columns([3, 1.2])
            h1.markdown(
                '<div class="tbl-th">文档</div>', unsafe_allow_html=True
            )
            h2.markdown(
                '<div class="tbl-th" style="text-align:center">employee 可见</div>',
                unsafe_allow_html=True,
            )
            for src in sources:
                name = Path(src).name or src
                c1, c2 = st.columns([3, 1.2])
                with c1:
                    st.markdown(
                        f'<div class="cell-main">{design.file_icon(Path(src).suffix)}'
                        f'<span class="cell-name" title="{design.esc(src)}">'
                        f"{design.esc(name)}</span></div>",
                        unsafe_allow_html=True,
                    )
                with c2:
                    st.checkbox(
                        "employee 可见",
                        key=f"perm_{src}",
                        value=src in employee_visible,
                        on_change=_toggle_doc_auth,
                        args=(src,),
                        label_visibility="collapsed",
                    )
            st.markdown(
                '<div class="pg-aux" style="margin-top:12px">'
                "勾选变更即时写入 doc_visibility（(source, role) 唯一索引保证幂等）"
                "，并重建 BM25 语料缓存——否则检索仍按旧语料命中。</div>",
                unsafe_allow_html=True,
            )
