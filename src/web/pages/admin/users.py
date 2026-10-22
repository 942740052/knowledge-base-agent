"""管理端 · 用户与权限（FR-028 角色权限 / FR-029 文档可见性，v0.7.0）。

**v0.8.0 改版要点**（第三轮精修：模块区块化 / 列宽 / 角色卡 / 权限树层级）：
- **模块区块化**：三张独立白卡（`st.container(key="mod_users"/"mod_roles"/"mod_perm")`，
  卡片外观由 design.py 的 `[class*="st-key-mod_"]` 统一提供）；**去掉数字序号**
  （`.mh-idx` 不再渲染，只留标题 + 右侧辅助信息）；卡片之间用留白分隔；
- **用户列表表格**：**加宽用户名列**（权重 2.4 → 3.2）；角色标签 admin 绿 /
  employee 蓝（`design.tag(role, "success"/"info")`）；「改角色」按钮统一为
  **全局次按钮样式**（仍走 `st.popover`，key 保持 `rolebtn_{uid}` 不变——
  测试依赖它）；
- **角色列表卡片**：两张卡尺寸统一（`.role-card` 同 padding / 同高度）、
  内边距充足；**管理员卡片默认选中**（绿色边框 + 浅绿背景 `.role-card.on`）；
  角色名加粗、人数突出（20px/600）、权限说明次级灰色；
- **权限分配区**：「全选」「反选」统一次按钮样式；**权限树增加层级缩进与
  展开/折叠图标**（父 = expander 摘要条 + 文件夹层级图标 + `.tree-group`
  标题行；子 = `.tree-leaf` 左缩进 26px + 导引竖线 + 连接短线）；右侧授权
  统计文字统一到规范次级灰（text2）。

**v0.7.0 改版要点**（规格 §二 4）：
- **三个模块物理分区**：用户列表 / 角色列表 / 权限分配各用一张白色卡片
  （`.card` + `.card-head`），视觉上不再堆在一起；
- **用户列表**：角色改用**彩色标签**区分（admin 绿 / employee 蓝）——
  `design.tag("admin", "success")` / `design.tag("employee", "info")`，
  **替换掉表格里的下拉框**（更整洁）；
  - 但 v0.6.0 的角色切换**写路径不能丢**：行尾加一个小的「改角色」按钮，
    点击后弹 `st.popover`（原生浮层，比 dialog 轻量）选 admin ↔ employee，
    **确认后写库**（沿用 `_set_role` 的 `db.get_conn` 直连 UPDATE）；
  - **防自降级**：当前登录用户自己的那一行按钮禁用
    （不能把自己降成 employee 锁在门外）；
  - 成功 / 失败均有 Toast 提示（`feedback.notify`）；
- **权限分配**：改**树形结构**——按源文件所在目录分组（无目录的归「根目录」），
  用 `st.expander` 折叠（原生、可交互），顶部提供「全选 / 反选」按钮，
  两者都**真写库**（`doc_visibility`）+ `bootstrap.clear_graph_cache()`。

**角色口径（重要）**：数据库设计说明书 §4 与 `db.py` 的 CHECK 约束只允许
`('admin','employee')`，全仓无 manager。故本页按**两角色**落地：admin 恒亮
（检索不过滤 = 全可见），employee 按 `doc_visibility` 授权亮起。**不改数据模型**。

**安全约定**：角色分配能力**完全收归本管理端**（注册页无角色自选，
见 AGENTS.md 铁律 §1.8）。
"""

import sys
from dataclasses import replace
from pathlib import Path

# src/web/pages/admin/users.py → 上溯四层即 src/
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
        "info",
    ),
]

# 角色可选值（数据库 CHECK 约束仅允许这两个）
ROLE_VALUES = ("employee", "admin")

# 页面级局部样式（颜色一律引用 theme.py 的 CSS 变量，AGENTS.md 铁律 §1.10）
#
# 【重要】Streamlit 的 **HTML 标签无法包裹 widget**（AGENTS.md §3.1 纪律 3），
# 故三个模块的「白色卡片」不能用 `st.markdown("<div class='mod-card'>…")`，
# 那样卡片 div 只会包住装饰文字，表格 / 按钮会掉出卡片（实测确认）。
# 正解：用 `st.container(key="mod_users")` 拿 `.st-key-mod_users` 钩子，
# **整块容器**由 CSS 画成卡片；`.card-head` 仍用 markdown 画（纯装饰）。
#
# 注：卡片外观（白底 + 圆角 + 阴影 + 标题栏）已在 **design.py 统一**
# （`[class*="st-key-mod_"]` 通用规则），本页只保留细粒度差异。
_PAGE_CSS = """
<style>
/* ---- 本页专有：模块标题（v0.8.0 去掉数字序号，只留标题） ---- */
.mod-head .mh-title { font-size: 14px; font-weight: 500; color: var(--text); }
.mod-head .mh-aux { font-size: 12px; color: var(--text2); margin-left: auto; }

/* ---- 角色切换按钮（行尾「改角色」）：全局次按钮形态 ----
   注：Streamlit 的 popover 触发钮默认渲染成**深色底**按钮（浅色主题下是
   黑方块），design.py 已统一覆写为普通次级按钮；这里只把尺寸收到「次级
   小钮」规格，并保留品牌绿 hover。 */
[class*="st-key-rolebox_"] button,
[class*="st-key-rolebtn_"] button {
  width: auto !important; min-width: 0 !important; height: 30px !important;
  min-height: 30px !important; padding: 0 12px !important;
  border-radius: var(--radius-comp) !important;
  border: 1px solid var(--border2) !important; background: var(--panel) !important;
  color: var(--text2) !important; font-size: 13px !important; font-weight: 500 !important;
  transition: all var(--dur) var(--ease) !important;
}
[class*="st-key-rolebox_"] button:hover,
[class*="st-key-rolebtn_"] button:hover {
  color: var(--green) !important; border-color: var(--green) !important;
  background: var(--green-dim) !important;
}
[class*="st-key-rolebox_"] button:disabled,
[class*="st-key-rolebtn_"] button:disabled,
[class*="st-key-rolebox_"] button[disabled],
[class*="st-key-rolebtn_"] button[disabled] {
  opacity: 1 !important; color: var(--text3) !important;
  background: var(--panel2) !important; border-color: var(--border) !important;
  cursor: not-allowed !important;
}

/* ---- 角色卡（两张卡同尺寸，管理员卡默认选中） ----
   规格：管理员卡片默认选中 = 绿色边框 + 浅绿背景。 */
.role-card {
  background: var(--panel); border: 1px solid var(--border);
  border-radius: var(--radius-card); padding: 18px 20px;
  box-shadow: var(--shadow-1); height: 100%;
  transition: all var(--dur) var(--ease);
}
.role-card.on {
  border-color: var(--green) !important;
  background: var(--green-dim) !important;
  box-shadow: var(--shadow-1) !important;
}
.role-card .rc-name {
  font-size: 14px; font-weight: 600; color: var(--text); line-height: 22px;
}
.role-card .rc-count {
  font-size: 20px; font-weight: 600; color: var(--text); line-height: 28px;
}
.role-card .rc-count small {
  font-size: 12px; font-weight: 400; color: var(--text2); margin-left: 4px;
}
.role-card .rc-desc {
  font-size: 12px; color: var(--text2); line-height: 18px; margin-top: 6px;
}

/* ---- 权限树：层级缩进 + 父子节点视觉区分 ----
   组（父）标题带层级图标 + 加粗；组内文档（子）整体左缩进一格，
   并用左侧竖线（树形导引线）标出从属关系。 */
.tree-group {
  display: flex; align-items: center; gap: 8px;
  font-size: 13px; font-weight: 600; color: var(--text);
  padding: 2px 0;
}
.tree-group .tg-ico {
  display: inline-flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: var(--radius-tag);
  background: var(--green-dim); color: var(--green);
  font-size: 10px; font-weight: 600; flex-shrink: 0;
}
.tree-group .tg-count {
  font-size: 12px; color: var(--text2); font-weight: 400;
  padding: 1px 7px; border-radius: var(--radius-tag);
  background: var(--panel2);
}
/* 子节点（组内文档）：缩进 + 左侧导引竖线 */
.tree-leaf {
  display: flex; align-items: center; gap: 8px;
  padding-left: 26px; position: relative;
}
/* 导引竖线：父子层级从属关系 */
.tree-leaf::before {
  content: ""; position: absolute; left: 12px; top: 0; bottom: 0;
  width: 1px; background: var(--border);
}
/* 子节点连接符（横向短线） */
.tree-leaf::after {
  content: ""; position: absolute; left: 12px; top: 50%;
  width: 8px; height: 1px; background: var(--border);
}

/* ---- 权限树里的折叠区块（父节点）：层级感增强 ----
   展开/折叠箭头由 Streamlit 自带（`stExpanderIcon`），这里只做：
   ① 摘要条左内边距让出层级图标位置；② 文件夹图标与箭头同色系。 */
.st-key-mod_perm .stExpander {
  margin-bottom: 8px !important;
}
.st-key-mod_perm .stExpander summary,
.st-key-mod_perm .stExpander [data-testid="stExpanderHeader"] {
  padding-left: 12px !important;
}
.st-key-mod_perm .stExpander [data-testid="stExpanderIcon"] {
  color: var(--text2) !important;
}
.st-key-mod_perm .stExpander [data-testid="stExpanderDetails"] {
  padding-left: 4px !important;
}

/* ---- 折叠区块（st.expander）的浅色样式已在 design.py 统一 ----
   （Streamlit 默认深色摘要条，浅色主题下突兀），
   本页只保留该页特有的细粒度规则。 */
</style>
"""


def _set_role(user_id: int, role: str) -> tuple[bool, str]:
    """改用户角色（v0.6.0 写路径，v0.7.0 保留）。

    实现说明：不改 `db.py`（新增方法会牵动 LLD 与其它调用方），
    这里用 `db.get_conn` 直连执行 UPDATE——`user.role` 有 CHECK 约束
    ('admin','employee')，非法值会被数据库拒绝。

    Returns:
        (是否成功, 提示文案)
    """
    if role not in ROLE_VALUES:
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


def _group_of(src: str) -> str:
    """按源文件所在目录分组（树形结构的分组规则）。

    - 取 `source` 的父目录名（相对 `data/` 的路径取最后一段）；
    - 无目录（文件直接躺在根下 / 路径不可解析）→ 归入「根目录」组；
    - 分组名保持**稳定排序**（按目录名字典序），便于管理员扫读。
    """
    try:
        parent = Path(src).parent
        name = parent.name
    except (OSError, ValueError):
        name = ""
    return name or "根目录"


def _set_group_auth(group: str, srcs: list[str], granted: bool) -> None:
    """整组授权 / 反授权：写 doc_visibility + 清 BM25 图缓存。"""
    for src in srcs:
        if granted:
            set_visibility(cfg.db_path_abs, src, "employee")
        else:
            remove_visibility(cfg.db_path_abs, src, "employee")
    bootstrap.clear_graph_cache()


# =============================================================================
# 改角色的二次确认（规格 §三 1：改角色属危险操作）
# =============================================================================
# 确认框由 `web/feedback.py` 提供（`request_confirm` → `st.dialog` 弹窗 →
# `consume_confirm` 消费结果）。feedback 的确认框只带文案不带**载荷**，
# 故本页把「改谁、改成什么」另存到 `_role_req`，确认后再取用。


def _ask_role_change(uname: str, old: str, new: str) -> None:
    """登记待改的角色并请求二次确认（确认后才真正写库）。"""
    detail = (
        f"角色将由 {old} 变更为 {new}。"
        + (
            "降级为 employee 后，该用户将只能看到被授权的文档。"
            if new == "employee"
            else "升级为 admin 后，该用户将能访问全部文档与全部管理功能。"
        )
    )
    st.session_state["_role_req"] = {
        "uid": st.session_state.get("_role_uid", 0),
        "uname": uname,
        "old": old,
        "new": new,
    }
    feedback.request_confirm("修改角色", detail, "确认修改", danger=True)


with shell.open_layout("users", user, cfg, side_kind="admin") as main_col:
    with main_col:
        # 当前空间：管理端「知识库空间」页切换后生效（矩阵按当前空间列文档）
        space = st.session_state.get("collection_name") or cfg.collection_name

        bootstrap.admin_topbar("用户与权限", replace(cfg, collection_name=space))
        st.markdown(_PAGE_CSS, unsafe_allow_html=True)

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
        # ① 用户列表（白色卡片 + 标题栏）
        # =====================================================================
        with st.container(key="mod_users"):
            # v0.8.0：去掉数字序号（`.mh-idx`），只留标题 + 右侧辅助信息
            st.markdown(
                '<div class="mod-head">'
                '<span class="mh-title">用户列表</span>'
                f'<span class="mh-aux">共 {len(users)} 个账号</span>'
                "</div>",
                unsafe_allow_html=True,
            )

            if users:
                # 表头与数据行共用同一套列权重 → 像素级对齐
                # v0.8.0：**加宽用户名列**（原 2.4 偏窄，长用户名被截断）
                W = [3.2, 1.2, 1.2, 1.5, 1.3]
                head = st.columns(W)
                for c, label in zip(head, ("用户", "角色", "可见文档", "注册时间", "操作")):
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
                    is_self = uid == user["id"]
                    c1, c2, c3, c4, c5 = st.columns(W)
                    with c1:
                        st.markdown(
                            f'<div class="cell-main">'
                            f'<span class="avatar-sm u">'
                            f'{design.esc(uname[:1].upper())}</span>'
                            f'<span class="cell-name">{design.esc(uname)}</span></div>',
                            unsafe_allow_html=True,
                        )
                    with c2:
                        # 角色用彩色标签区分（admin 绿 / employee 蓝）
                        tag_kind = "success" if role == "admin" else "info"
                        st.markdown(
                            f'<div>{design.tag(role, tag_kind)}</div>',
                            unsafe_allow_html=True,
                        )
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
                        # 行尾「改角色」→ popover 浮层里选 admin ↔ employee。
                        # 注 1：popover 的 key 用 `rolebtn_{uid}`（Lead 按此找），
                        #      其内部 radio 用 `role_{uid}`。
                        # 注 2：`st.container(key=)` 与 `st.button(key=)` **共用同一
                        #      个 key 命名空间**，故容器 key 另起 `rolebox_` 前缀，
                        #      避免 StreamlitDuplicateElementKey。
                        with st.container(key=f"rolebox_{uid}"):
                            with st.popover(
                                "改角色",
                                key=f"rolebtn_{uid}",
                                width="content",
                                disabled=is_self,
                                help=(
                                    "不能修改自己的角色（避免把自己锁在门外）"
                                    if is_self
                                    else "切换该用户的角色"
                                ),
                            ):
                                picked = st.radio(
                                    "角色",
                                    list(ROLE_VALUES),
                                    index=(
                                        list(ROLE_VALUES).index(role)
                                        if role in ROLE_VALUES else 0
                                    ),
                                    key=f"role_{uid}",
                                    label_visibility="collapsed",
                                )
                                st.markdown(
                                    '<div class="pg-aux" style="margin:4px 0 8px">'
                                    "admin 全库可见 · employee 按授权文档可见"
                                    "</div>",
                                    unsafe_allow_html=True,
                                )
                                if st.button(
                                    "确认修改", key=f"roleok_{uid}",
                                    type="primary", width="stretch",
                                ):
                                    if picked == role:
                                        feedback.notify("角色未变更", "info")
                                        st.rerun()
                                    # 危险操作二次确认（规格 §三 1）：改角色前弹确认框
                                    st.session_state["_role_uid"] = uid
                                    _ask_role_change(uname, role, picked)
            else:
                st.info("暂无用户，请先注册或运行 CLI `user --register`。")

        # =====================================================================
        # ② 角色列表（白色卡片 + 标题栏）
        # =====================================================================
        with st.container(key="mod_roles"):
            st.markdown(
                '<div class="mod-head">'
                '<span class="mh-title">角色列表</span>'
                '<span class="mh-aux">数据库 CHECK 约束仅允许 admin / employee</span>'
                "</div>",
                unsafe_allow_html=True,
            )
            r1, r2 = st.columns(2)
            for col, (rkey, rname, rdesc, rkind) in zip((r1, r2), ROLES):
                with col:
                    cnt = sum(1 for u in users if u["role"] == rkey)
                    # v0.8.0：**管理员卡片默认选中**（绿色边框 + 浅绿背景）；
                    # 角色名加粗、人数突出、权限说明次级灰。
                    on = " on" if rkey == "admin" else ""
                    st.markdown(
                        f'<div class="role-card{on}">'
                        f'<div class="sc-head" style="margin-bottom:10px">'
                        f"{design.tag(rname, rkind)}"
                        f'<span class="pg-aux" style="margin-left:auto">'
                        f"角色键 {rkey}</span></div>"
                        f'<div class="rc-name">{design.esc(rname)}'
                        f'<span class="rc-count">{cnt}<small>人</small></span></div>'
                        f'<div class="rc-desc">{design.esc(rdesc)}</div>'
                        f"</div>",
                        unsafe_allow_html=True,
                    )


        # =====================================================================
        # ③ 权限分配（白色卡片 + 标题栏 + 树形结构）
        # =====================================================================
        with st.container(key="mod_perm"):
            st.markdown(
                '<div class="mod-head">'
                '<span class="mh-title">权限分配</span>'
                '<span class="mh-aux">admin 恒全可见（不过滤）· employee 按勾选授权</span>'
                "</div>",
                unsafe_allow_html=True,
            )

            if not sources:
                st.info("知识库暂无文档，权限分配为空。")
            else:
                # ---- 树形分组：按源文件所在目录分组（无目录 → 根目录） ----
                groups: dict[str, list[str]] = {}
                for src in sources:
                    groups.setdefault(_group_of(src), []).append(src)
                ordered = sorted(groups.items(), key=lambda kv: kv[0])

                n_granted = sum(1 for s in sources if s in employee_visible)

                # ---- 顶部工具条：全选 / 反选（全局次按钮样式） ----
                t1, t2, t3 = st.columns([1.2, 1.2, 4])
                with t1:
                    if st.button(
                        "全选", key="perm_all", icon=":material/check:",
                        disabled=n_granted == len(sources),
                    ):
                        for src in sources:
                            set_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        feedback.notify(f"已授权全部 {len(sources)} 份文档", "success")
                        st.rerun()
                with t2:
                    if st.button(
                        "反选", key="perm_invert", icon=":material/swap_horiz:",
                        disabled=n_granted == 0,
                    ):
                        # 反选：已授权的收回，未授权的授上
                        for src in sources:
                            if src in employee_visible:
                                remove_visibility(cfg.db_path_abs, src, "employee")
                            else:
                                set_visibility(cfg.db_path_abs, src, "employee")
                        bootstrap.clear_graph_cache()
                        feedback.notify("已反选全部授权", "success")
                        st.rerun()
                with t3:
                    st.markdown(
                        f'<div class="pg-aux" style="text-align:right">'
                        f"已授权 <b>{n_granted}</b> / {len(sources)} 份</div>",
                        unsafe_allow_html=True,
                    )

                # ---- 树：每组一个可折叠区块（父节点）----
                # 层级方案（v0.8.0）：
                #   父 = expander 摘要条（自带**展开/折叠箭头** + 文件夹层级图标）
                #        + 内部 `.tree-group` 标题行（层级图标块 + 加粗组名 + 计数）；
                #   子 = 组内文档行（`.tree-leaf`：左缩进 26px + 左侧导引竖线
                #        + 横向连接短线），父子从属关系一眼可辨。
                for gname, gsrcs in ordered:
                    granted_here = sum(1 for s in gsrcs if s in employee_visible)
                    with st.expander(
                        f"{gname} · {len(gsrcs)} 份",
                        expanded=granted_here < len(gsrcs),
                        icon=":material/folder:",
                        key=f"permgrp_{gname}",
                    ):
                        # 父节点标题行：层级图标块 + 加粗组名 + 计数徽标
                        st.markdown(
                            f'<div class="tree-group">'
                            f'<span class="tg-ico">▤</span>'
                            f'<span>{design.esc(gname)}</span>'
                            f'<span class="tg-count">已授权 {granted_here} / '
                            f"{len(gsrcs)}</span></div>",
                            unsafe_allow_html=True,
                        )
                        # 组级操作：整组授权 / 整组取消（全局次按钮样式）
                        g1, g2, _g3 = st.columns([1.4, 1.4, 4])
                        with g1:
                            if st.button(
                                "全选本组", key=f"grp_all_{gname}",
                                icon=":material/check:",
                                disabled=granted_here == len(gsrcs),
                            ):
                                _set_group_auth(gname, gsrcs, True)
                                feedback.notify(
                                    f"已授权「{gname}」组 {len(gsrcs)} 份文档", "success"
                                )
                                st.rerun()
                        with g2:
                            if st.button(
                                "取消本组", key=f"grp_none_{gname}",
                                icon=":material/close:",
                                disabled=granted_here == 0,
                            ):
                                _set_group_auth(gname, gsrcs, False)
                                feedback.notify(
                                    f"已取消「{gname}」组授权", "success"
                                )
                                st.rerun()
                        # 子节点：组内文档（缩进 + 导引线 = 树形层级）
                        for src in gsrcs:
                            name = Path(src).name or src
                            d1, d2 = st.columns([4, 1])
                            with d1:
                                st.markdown(
                                    f'<div class="tree-leaf cell-main">'
                                    f'{design.file_icon(Path(src).suffix)}'
                                    f'<span class="cell-name" title="{design.esc(src)}">'
                                    f"{design.esc(name)}</span></div>",
                                    unsafe_allow_html=True,
                                )
                            with d2:
                                st.checkbox(
                                    "employee 可见",
                                    key=f"perm_{src}",
                                    value=src in employee_visible,
                                    on_change=_toggle_doc_auth,
                                    args=(src,),
                                    label_visibility="collapsed",
                                    help="勾选后 employee 角色可见该文档",
                                )

                st.markdown(
                    '<div class="pg-aux" style="margin:12px 0 8px">'
                    "勾选变更即时写入 doc_visibility（(source, role) 唯一索引保证幂等）"
                    "，并重建 BM25 语料缓存——否则检索仍按旧语料命中。</div>",
                    unsafe_allow_html=True,
                )

        # =====================================================================
        # 改角色的执行段：用户已在确认框点「确认修改」→ 真正写库
        # =====================================================================
        if feedback.consume_confirm():
            req = st.session_state.pop("_role_req", None) or {}
            if req:
                ok, msg = _set_role(req.get("uid", 0), req.get("new", ""))
                if ok:
                    feedback.notify(
                        f"已将「{req.get('uname', '')}」的角色改为 "
                        f"{req.get('new', '')}", "success",
                    )
                else:
                    feedback.notify(msg, "error")
                st.rerun()
