"""用户认证与权限模块（FR-027 认证 / FR-028 角色权限 / FR-029 文档可见性）。

职责（详细设计说明书 §1.9 / §2.9）：
- register：注册（bcrypt 哈希（密码单向加密存储，不可反查明文）/ 用户名唯一 / 角色白名单）
- login：登录校验（bcrypt checkpw 比对；种子用户占位哈希不可登录）
- visible_sources：按角色返回文档可见范围（admin → None 约定「不过滤 = 全可见」；
  employee → doc_visibility 表映射列表，空列表 = 无可见文档 → 检索恒空 → 拒答）
- has_permission：动作权限矩阵（upload / delete / config 仅 admin；chat / history
  两角色均允许——employee 的数据范围由调用方按 user_id 过滤收窄）

设计要点：
- 显式首参 db_path（与 db.py 风格一致，便于多库 / 测试目录隔离）；
- login 为纯校验函数，会话状态绑定（CLI 登录态 / Streamlit session）由调用方负责；
- 种子用户 cli_user 的占位哈希 "(seed)" 不是合法 bcrypt 串，checkpw 对其抛
  ValueError → 捕获转 None（种子用户不可登录，仅作 CLI 免登录时的会话归属）。
"""

import re
import sqlite3
from datetime import datetime, timedelta

import bcrypt

from db import create_user, get_conn, get_user_by_username, get_visibility

# 角色白名单（与 user 表 CHECK 约束一致）
VALID_ROLES = ("admin", "employee")

# 登录失败锁定：同用户名连续失败 5 次 → 锁 15 分钟（阶段3 生产化）
LOCK_THRESHOLD = 5
LOCK_MINUTES = 15

# 密码复杂度：须同时包含字母和数字（与前端强度门槛一致）
_MIXED_RE = re.compile(r"[a-zA-Z]")
_DIGIT_RE = re.compile(r"\d")


def register(db_path: str, username: str, password: str, role: str = "employee") -> dict:
    """注册（FR-027）：用户名唯一校验 → bcrypt 哈希 → 入库 → 返回完整用户 dict。

    默认角色 employee：种子用户 cli_user 已占 admin 位（init_db），注册 ID
    自 2 递增（LLD §1.9 调整说明）；显式 role="admin" 可注册管理员。
    Raises:
        ValueError：用户名或密码为空 / 密码未同时包含字母和数字 / 角色非法 / 用户名已存在（UNIQUE 冲突转换）。
    """
    if not username or not username.strip():
        raise ValueError("用户名不能为空")
    if not password:
        raise ValueError("密码不能为空")
    if not (_MIXED_RE.search(password) and _DIGIT_RE.search(password)):
        raise ValueError("密码需同时包含字母和数字")
    if role not in VALID_ROLES:
        raise ValueError(f"非法角色「{role}」：必须为 admin 或 employee")
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    try:
        return create_user(db_path, username.strip(), password_hash, role)
    except sqlite3.IntegrityError as e:
        raise ValueError(f"用户名「{username}」已存在") from e


def login(db_path: str, username: str, password: str) -> dict | None:
    """登录校验（FR-027）：通过返回用户 dict，失败 / 不存在返回 None。

    bcrypt checkpw 对非法哈希（种子用户占位串 "(seed)"）抛 ValueError，
    捕获转 None——种子用户不可登录（仅作会话归属），语义为「校验不通过」。
    """
    user = get_user_by_username(db_path, username)
    if user is None:
        return None
    try:
        if bcrypt.checkpw(password.encode("utf-8"), user["password_hash"].encode("utf-8")):
            return user
    except ValueError:
        return None
    return None


def is_locked(db_path: str, username: str) -> bool:
    """账号是否处于锁定窗口内（login_attempt.locked_until 未到期）。"""
    conn = get_conn(db_path)
    try:
        row = conn.execute(
            "SELECT locked_until FROM login_attempt WHERE username = ?", (username,)
        ).fetchone()
    finally:
        conn.close()
    if row is None or not row["locked_until"]:
        return False
    try:
        return datetime.fromisoformat(row["locked_until"]) > datetime.now()
    except ValueError:
        return False


def record_login_failure(db_path: str, username: str) -> None:
    """登录失败计数 +1（落库持久，阶段3）；达到阈值即写入 15 分钟锁定窗口。

    已在锁定窗口内时不再累加（避免反复刷失败无限延长锁定期）。
    """
    if is_locked(db_path, username):
        return
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute(
                "INSERT INTO login_attempt (username, fail_count, locked_until) "
                "VALUES (?, 1, NULL) "
                "ON CONFLICT(username) DO UPDATE SET fail_count = fail_count + 1",
                (username,),
            )
            row = conn.execute(
                "SELECT fail_count FROM login_attempt WHERE username = ?", (username,)
            ).fetchone()
            if row and row["fail_count"] >= LOCK_THRESHOLD:
                locked_until = (datetime.now() + timedelta(minutes=LOCK_MINUTES)).isoformat(
                    timespec="seconds"
                )
                conn.execute(
                    "UPDATE login_attempt SET locked_until = ? WHERE username = ?",
                    (locked_until, username),
                )
    finally:
        conn.close()


def clear_failures(db_path: str, username: str) -> None:
    """登录成功清零失败计数（删除计行，幂等）。"""
    conn = get_conn(db_path)
    try:
        with conn:
            conn.execute("DELETE FROM login_attempt WHERE username = ?", (username,))
    finally:
        conn.close()


def visible_sources(db_path: str, user: dict | None) -> list[str] | None:
    """按角色返回可见文档来源（FR-029，LLD §2.9）。

    Returns:
        None：admin（或未登录 user=None）——约定「不过滤 = 全可见」；
        list[str]：employee 的授权来源列表，可为空（无可见文档 → 检索恒空 → 拒答，
        不泄露未授权文档的存在性）。
    """
    if user is None or user.get("role") == "admin":
        return None
    return get_visibility(db_path, user.get("role", "employee"))


def has_permission(user: dict | None, action: str) -> bool:
    """动作权限判定（FR-028，纯函数无 IO；权限边界矩阵见接口设计说明书 §5.3）。

    upload / delete / config 仅 admin；其余动作（chat / history）两角色均允许
    （employee 的会话数据范围由调用方按 user_id 过滤收窄）。
    """
    if action in ("upload", "delete", "config"):
        return bool(user) and user.get("role") == "admin"
    return True
