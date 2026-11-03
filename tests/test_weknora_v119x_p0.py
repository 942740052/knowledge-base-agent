"""v1.19.x P0 自动化补齐：账号护栏 / 技能注册表 / MCP 计算器安全边界。

覆盖缺口清单见测试计划说明书 §7.1；本文件只覆盖 P0（越权、权限、数据一致性、
安全边界），不修改业务逻辑，沿用 conftest 的离线夹具，全部无外部依赖可复现：

1) 管理员新增账号：仅 admin 可调用，角色白名单、密码规则、用户名唯一；
2) 管理员角色变更：非 admin 403、不能改自己、非法角色 400、目标不存在 404，
   升降级后重新登录立刻生效；
3) 管理员重置密码：非 admin 403、弱密码 400、cli_user 保护、目标不存在 404，
   重置后旧密码失效 / 新密码可登录；
4) 技能注册表：读全员、写仅 admin，内置技能不可改删，ID 唯一与格式校验；
5) 自定义技能真实消费：agents 配置校验 / catalog / build_skill_prompt 同源；
6) MCP 计算器白名单：只放行四则运算字符，拒绝任意代码执行。
"""

import importlib
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def api_cfg(offline_cfg, monkeypatch):
    """monkeypatch 各 api 子模块的 get_cfg → 离线 + 临时路径。"""
    import api.deps as api_deps
    monkeypatch.setattr(api_deps, "get_cfg", lambda: offline_cfg)
    for mod in ("api.auth", "api.chat", "api.sessions", "api.docs", "api.admin",
                "api.memories", "api.models", "api.wiki", "api.model_configs",
                "api.agents", "api.spaces", "api.skills"):
        m = importlib.import_module(mod)
        monkeypatch.setattr(m, "get_cfg", lambda: offline_cfg)
    return offline_cfg


@pytest.fixture()
def client(api_cfg):
    from api.app import app
    with TestClient(app) as c:
        yield c


def _login(client, username, password):
    resp = client.post("/api/auth/login",
                       json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def _admin_headers(client, cfg):
    from auth import register
    from db import init_db

    init_db(cfg.db_path_abs)
    register(cfg.db_path_abs, "p0_admin", "admin123456", role="admin")
    return _login(client, "p0_admin", "admin123456")


def _employee_headers(client, cfg, username="p0_emp", password="employee123"):
    from db import init_db

    init_db(cfg.db_path_abs)  # 老库兼容：空库先建 user 表（幂等）
    resp = client.post("/api/auth/register",
                       json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return _login(client, username, password)


def _user_id(client, admin_headers, username):
    rows = client.get("/api/admin/users", headers=admin_headers).json()
    return next(u["id"] for u in rows if u["username"] == username)


class TestAdminCreateUser:
    """P0-#10：POST /api/admin/users 越权与账号数据一致性。"""

    def test_employee_cannot_create_user(self, client, offline_cfg):
        emp = _employee_headers(client, offline_cfg)
        resp = client.post("/api/admin/users", headers=emp, json={
            "username": "evil", "password": "evil12345", "role": "admin",
        })
        assert resp.status_code == 403

    def test_create_roles_and_validation(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)

        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "staff_one", "password": "staff12345", "role": "employee",
        })
        assert resp.status_code == 200
        assert resp.json()["role"] == "employee"

        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "boss_two", "password": "boss12345", "role": "admin",
        })
        assert resp.status_code == 200
        assert resp.json()["role"] == "admin"

        # 密码不含数字 → 400（沿用 auth.register 口径）
        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "weak", "password": "abcdefgh", "role": "employee",
        })
        assert resp.status_code == 400
        assert "字母和数字" in resp.json()["detail"]

        # 用户名唯一
        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "staff_one", "password": "staff12345", "role": "employee",
        })
        assert resp.status_code == 400
        assert "已存在" in resp.json()["detail"]

        # 角色白名单
        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "root", "password": "root12345", "role": "root",
        })
        assert resp.status_code == 400
        assert "非法角色" in resp.json()["detail"]

        # 用户名不能为空
        resp = client.post("/api/admin/users", headers=admin, json={
            "username": "   ", "password": "blank12345", "role": "employee",
        })
        assert resp.status_code == 400
        assert "用户名不能为空" in resp.json()["detail"]


class TestAdminRoleChange:
    """P0-#11：PATCH /api/admin/users/{id} 权限护栏与即时生效。"""

    def test_employee_cannot_change_role(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        emp = _employee_headers(client, offline_cfg)
        emp_id = _user_id(client, admin, "p0_emp")
        resp = client.patch(f"/api/admin/users/{emp_id}", headers=emp,
                            json={"role": "admin"})
        assert resp.status_code == 403

    def test_guards_and_immediate_effect(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        _employee_headers(client, offline_cfg)
        emp_id = _user_id(client, admin, "p0_emp")
        admin_id = _user_id(client, admin, "p0_admin")

        # 不能改自己（防自锁）
        resp = client.patch(f"/api/admin/users/{admin_id}", headers=admin,
                            json={"role": "employee"})
        assert resp.status_code == 400
        assert "不能变更自己" in resp.json()["detail"]

        # 非法角色
        resp = client.patch(f"/api/admin/users/{emp_id}", headers=admin,
                            json={"role": "root"})
        assert resp.status_code == 400
        assert "非法角色" in resp.json()["detail"]

        # 目标不存在
        resp = client.patch("/api/admin/users/99999", headers=admin,
                            json={"role": "employee"})
        assert resp.status_code == 404

        # 升管理员 → 重新登录后管理接口立即放行（JWT 角色随数据库口径）
        resp = client.patch(f"/api/admin/users/{emp_id}", headers=admin,
                            json={"role": "admin"})
        assert resp.status_code == 200
        assert resp.json()["role"] == "admin"
        promoted = _login(client, "p0_emp", "employee123")
        assert client.get("/api/admin/users", headers=promoted).status_code == 200

        # 降回员工 → 重新登录后 403，数据与令牌口径一致
        resp = client.patch(f"/api/admin/users/{emp_id}", headers=admin,
                            json={"role": "employee"})
        assert resp.status_code == 200
        demoted = _login(client, "p0_emp", "employee123")
        assert client.get("/api/admin/users", headers=demoted).status_code == 403


class TestAdminResetPassword:
    """P0-#12：密码重置权限、种子账号保护与凭据一致性。"""

    def test_employee_cannot_reset(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        emp = _employee_headers(client, offline_cfg)
        emp_id = _user_id(client, admin, "p0_emp")
        resp = client.post(f"/api/admin/users/{emp_id}/reset-password",
                           headers=emp, json={"new_password": "hacked123"})
        assert resp.status_code == 403

    def test_reset_guards_and_login_effect(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        _employee_headers(client, offline_cfg)
        emp_id = _user_id(client, admin, "p0_emp")
        cli_id = _user_id(client, admin, "cli_user")

        # 弱密码
        resp = client.post(f"/api/admin/users/{emp_id}/reset-password",
                           headers=admin, json={"new_password": "abcdef"})
        assert resp.status_code == 400
        assert "字母和数字" in resp.json()["detail"]

        # 目标不存在
        resp = client.post("/api/admin/users/99999/reset-password",
                           headers=admin, json={"new_password": "none12345"})
        assert resp.status_code == 404

        # 种子账号不可重置（占位哈希，不可登录）
        resp = client.post(f"/api/admin/users/{cli_id}/reset-password",
                           headers=admin, json={"new_password": "cli12345"})
        assert resp.status_code == 400
        assert "cli_user" in resp.json()["detail"]

        # 正常重置 → 旧密码失效、新密码可登录
        resp = client.post(f"/api/admin/users/{emp_id}/reset-password",
                           headers=admin, json={"new_password": "newpass123"})
        assert resp.status_code == 200
        old = client.post("/api/auth/login",
                          json={"username": "p0_emp", "password": "employee123"})
        assert old.status_code == 401
        new = client.post("/api/auth/login",
                          json={"username": "p0_emp", "password": "newpass123"})
        assert new.status_code == 200
        assert new.json()["user"]["username"] == "p0_emp"


class TestSkillsRegistry:
    """P0-#13/#14：技能注册表越权、内置保护、自定义技能真实消费。"""

    def test_read_all_write_admin_only(self, client, offline_cfg):
        emp = _employee_headers(client, offline_cfg)
        admin = _admin_headers(client, offline_cfg)

        assert client.get("/api/skills").status_code == 401

        resp = client.get("/api/skills", headers=emp)
        assert resp.status_code == 200
        by_id = {s["id"]: s for s in resp.json()}
        assert "summarize" in by_id and by_id["summarize"]["builtin"] is True
        assert "table" in by_id and "translate" in by_id

        body = {"skill_id": "p0_style", "name": "P0 风格", "desc": "测试",
                "prompt": "【技能·P0 风格】先结论后要点。"}
        assert client.post("/api/skills", headers=emp, json=body).status_code == 403
        assert client.patch("/api/skills/summarize", headers=emp,
                            json=body).status_code == 403
        assert client.delete("/api/skills/summarize", headers=emp).status_code == 403

    def test_validation_and_builtin_protection(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        body = {"skill_id": "p0_style", "name": "P0 风格", "desc": "测试",
                "prompt": "【技能·P0 风格】先结论后要点。"}

        # ID 格式：必须小写字母开头、2~32 位
        for bad_id in ("X", "P0Style", "p"):
            resp = client.post("/api/skills", headers=admin,
                               json={**body, "skill_id": bad_id})
            assert resp.status_code == 400
            assert "技能标识" in resp.json()["detail"]

        # 名称 / 提示词非空
        resp = client.post("/api/skills", headers=admin,
                           json={**body, "name": "  "})
        assert resp.status_code == 400
        assert "名称不能为空" in resp.json()["detail"]
        resp = client.post("/api/skills", headers=admin,
                           json={**body, "prompt": ""})
        assert resp.status_code == 400
        assert "提示词不能为空" in resp.json()["detail"]

        # 与内置技能重名 → 400
        resp = client.post("/api/skills", headers=admin,
                           json={**body, "skill_id": "summarize"})
        assert resp.status_code == 400
        assert "已存在" in resp.json()["detail"]

        # 内置技能不可改、不可删
        assert client.patch("/api/skills/summarize", headers=admin,
                            json=body).status_code == 404
        resp = client.delete("/api/skills/summarize", headers=admin)
        assert resp.status_code == 400
        assert "内置技能不可删除" in resp.json()["detail"]

    def test_custom_crud_and_uniqueness(self, client, offline_cfg):
        admin = _admin_headers(client, offline_cfg)
        body = {"skill_id": "p0_style", "name": "P0 风格", "desc": "测试",
                "prompt": "【技能·P0 风格】先结论后要点。"}

        assert client.post("/api/skills", headers=admin, json=body).status_code == 200
        # 重复创建 → 400
        resp = client.post("/api/skills", headers=admin, json=body)
        assert resp.status_code == 400
        assert "已存在" in resp.json()["detail"]

        # 改名 + 改提示词，旧 ID 消失、新 ID 生效
        renamed = {"skill_id": "p0_doc_style", "name": "P0 文档风格", "desc": "测试",
                   "prompt": "【技能·P0 文档风格】结论 + 依据出处。"}
        resp = client.patch("/api/skills/p0_style", headers=admin, json=renamed)
        assert resp.status_code == 200
        ids = {s["id"] for s in client.get("/api/skills", headers=admin).json()}
        assert "p0_doc_style" in ids and "p0_style" not in ids

        # 删除自定义 → 再删 404
        assert client.delete("/api/skills/p0_doc_style", headers=admin).status_code == 200
        assert "p0_doc_style" not in {s["id"] for s in
                                      client.get("/api/skills", headers=admin).json()}
        assert client.delete("/api/skills/p0_doc_style", headers=admin).status_code == 404

    def test_custom_skill_consumed_by_agents(self, client, offline_cfg):
        from agent.skills import build_skill_prompt

        admin = _admin_headers(client, offline_cfg)
        prompt = "【技能·P0 KPI】回答必须给出指标口径与统计周期。"
        resp = client.post("/api/skills", headers=admin, json={
            "skill_id": "p0_kpi", "name": "P0 KPI", "desc": "测试", "prompt": prompt,
        })
        assert resp.status_code == 200

        # 1) 能力目录同源
        catalog = client.get("/api/agents/catalog", headers=admin)
        assert catalog.status_code == 200
        assert "p0_kpi" in {s["id"] for s in catalog.json()["skills"]}

        # 2) 智能体配置校验接受该技能（旧实现只认内置 5 个 → 400）
        resp = client.post("/api/agents", headers=admin, json={
            "name": "P0 技能验证智能体", "skills": ["p0_kpi"],
        })
        assert resp.status_code == 200, resp.text
        assert resp.json()["skills"] == ["p0_kpi"]

        # 3) 提示词构建真实注入（注册了就必须生效）
        merged = build_skill_prompt(["p0_kpi"], offline_cfg.db_path_abs)
        assert merged == prompt

        # 4) 未知技能仍严格拒绝，防止校验被放宽
        resp = client.post("/api/agents", headers=admin, json={
            "name": "P0 非法技能", "skills": ["not_exist_skill"],
        })
        assert resp.status_code == 400
        assert "未知技能" in resp.json()["detail"]


class TestMcpCalcWhitelist:
    """P0-#7：MCP 计算器只解析四则运算，拒绝任意代码执行。"""

    def test_arithmetic_allowed(self):
        from mcp_calc_server import calc

        assert calc("2+3*4") == "2+3*4 = 14"
        assert "= 8" in calc("(1+3)*2")
        assert "= 3.5" in calc("7/2")

    def test_non_arithmetic_blocked(self):
        from mcp_calc_server import calc

        # 字母 / 引号 / 下划线 / 分号 / 方括号一律拒绝，不进 eval
        for expr in ("__import__('os').system('dir')", "abc", "1;2",
                     "open('x')", "[1,2]"):
            out = calc(expr)
            assert "仅支持" in out, expr

    def test_bad_expression_returns_reason_not_crash(self):
        from mcp_calc_server import calc

        assert "表达式错误" in calc("1/0")
        assert "表达式错误" in calc("1+")
