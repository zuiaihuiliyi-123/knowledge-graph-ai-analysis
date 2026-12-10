"""集成测试：管理端租户管理 + 停用租户的访问拦截。

覆盖：平台管理员守卫、租户新建/重复/默认租户保护、用户迁租户后的缓存与登录拦截、
教师有课守卫、课程负责人租户一致性、列表租户字段与筛选。
"""
import pytest

from app.core.user_state import invalidate_user_state
from tests.conftest import uniq


@pytest.fixture(scope="session")
def platform_admin(client, sql_db_ready, auth_helpers):
    """注册教师 -> 直接提权为平台管理员（tenant_id=NULL）-> 重新登录拿 token。"""
    user = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    sql_db_ready.set_user_role(user["user_id"], "admin")
    sql_db_ready.set_user_tenant(user["user_id"], None)
    invalidate_user_state(user["user_id"])
    t = auth_helpers.login(user["username"])
    assert t.status_code == 200 and t.json()["code"] == 0, t.text
    data = t.json()["data"]
    return {"user_id": data["user"]["user_id"], "username": user["username"],
            "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture
def tenant2(client, platform_admin):
    """每个用例一个独立租户；结束后确保恢复启用（不污染后续用例）。"""
    code = uniq("t")
    r = client.post("/api/v1/admin/tenants", headers=platform_admin["headers"],
                    json={"code": code, "name": "测试租户"})
    assert r.status_code == 200 and r.json()["code"] == 0, r.text
    tid = r.json()["data"]["tenant_id"]
    yield {"tenant_id": tid, "code": code}
    client.post(f"/api/v1/admin/tenants/{tid}/enable",
                headers=platform_admin["headers"])


def _code(resp):
    return resp.json()["code"]


class TestTenantCrud:
    def test_create_list_and_duplicate(self, client, platform_admin, tenant2):
        r = client.get("/api/v1/admin/tenants", headers=platform_admin["headers"],
                       params={"keyword": tenant2["code"]})
        assert r.status_code == 200 and _code(r) == 0
        items = r.json()["data"]["items"]
        assert any(t["tenant_id"] == tenant2["tenant_id"] for t in items)
        row = next(t for t in items if t["tenant_id"] == tenant2["tenant_id"])
        assert row["code"] == tenant2["code"] and row["status"] == 1

        dup = client.post("/api/v1/admin/tenants", headers=platform_admin["headers"],
                          json={"code": tenant2["code"], "name": "重复"})
        assert _code(dup) == 2002

    def test_invalid_code_rejected(self, client, platform_admin):
        r = client.post("/api/v1/admin/tenants", headers=platform_admin["headers"],
                        json={"code": "Bad Code!", "name": "x"})
        # 请求体校验由 Pydantic 完成（422），非法编码不会进入服务层
        assert r.status_code == 422

    def test_non_admin_forbidden(self, client, teacher):
        r = client.get("/api/v1/admin/tenants", headers=teacher["headers"])
        assert r.status_code == 403

    def test_default_tenant_cannot_disable(self, client, platform_admin):
        r = client.post("/api/v1/admin/tenants/1/disable",
                        headers=platform_admin["headers"])
        assert _code(r) == 2002
        assert "默认租户" in r.json()["message"]


class TestTenantDisableEnforcement:
    def _register_student(self, auth_helpers):
        return auth_helpers.make_user(role="student")

    def test_disable_blocks_session_and_login(self, client, platform_admin,
                                              tenant2, auth_helpers):
        student = self._register_student(auth_helpers)
        # 迁入新租户（此时租户启用）
        mv = client.put(f"/api/v1/admin/users/{student['user_id']}/tenant",
                        headers=platform_admin["headers"],
                        json={"tenant_id": tenant2["tenant_id"]})
        assert _code(mv) == 0, mv.text
        # 先成功请求一次，填充 user_state 缓存
        ok = client.get("/api/v1/courses", headers=student["headers"])
        assert ok.status_code == 200

        dis = client.post(f"/api/v1/admin/tenants/{tenant2['tenant_id']}/disable",
                          headers=platform_admin["headers"])
        assert _code(dis) == 0

        # 已登录旧 token 必须在下一次请求即被拒绝（缓存已按租户清理）
        blocked = client.get("/api/v1/courses", headers=student["headers"])
        assert blocked.status_code == 401
        assert "组织已停用" in blocked.json()["detail"]

        # 重新登录返回 2007（HTTP 200 + 业务错误码，与其它登录错误一致）
        relogin = auth_helpers.login(student["username"])
        assert relogin.status_code == 200 and _code(relogin) == 2007

        # 启用后恢复
        en = client.post(f"/api/v1/admin/tenants/{tenant2['tenant_id']}/enable",
                         headers=platform_admin["headers"])
        assert _code(en) == 0
        again = auth_helpers.login(student["username"])
        assert again.status_code == 200 and _code(again) == 0
        headers = {"Authorization": f"Bearer {again.json()['data']['access_token']}"}
        assert client.get("/api/v1/courses", headers=headers).status_code == 200

    def test_admin_account_has_no_tenant(self, client, platform_admin, tenant2):
        r = client.put(f"/api/v1/admin/users/{platform_admin['user_id']}/tenant",
                       headers=platform_admin["headers"],
                       json={"tenant_id": tenant2["tenant_id"]})
        assert _code(r) == 2002 and "平台管理员" in r.json()["message"]


class TestTenantGuards:
    def test_teacher_with_courses_cannot_move(self, client, platform_admin,
                                              teacher, course, tenant2):
        r = client.put(f"/api/v1/admin/users/{teacher['user_id']}/tenant",
                       headers=platform_admin["headers"],
                       json={"tenant_id": tenant2["tenant_id"]})
        assert _code(r) == 2002 and "课程" in r.json()["message"]

    def test_course_owner_tenant_must_match(self, client, platform_admin,
                                            course, tenant2):
        r = client.put(f"/api/v1/admin/courses/{course['course_id']}/tenant",
                       headers=platform_admin["headers"],
                       json={"tenant_id": tenant2["tenant_id"]})
        assert _code(r) == 2002 and "负责人" in r.json()["message"]

    def test_inactive_tenant_rejects_move_in(self, client, platform_admin,
                                             tenant2, auth_helpers):
        student = auth_helpers.make_user(role="student")
        client.post(f"/api/v1/admin/tenants/{tenant2['tenant_id']}/disable",
                    headers=platform_admin["headers"])
        r = client.put(f"/api/v1/admin/users/{student['user_id']}/tenant",
                       headers=platform_admin["headers"],
                       json={"tenant_id": tenant2["tenant_id"]})
        assert _code(r) == 2002 and "停用" in r.json()["message"]


class TestTenantColumns:
    def test_user_list_exposes_tenant_and_filters(self, client, platform_admin,
                                                  auth_helpers, tenant2):
        student = auth_helpers.make_user(role="student")
        mv = client.put(f"/api/v1/admin/users/{student['user_id']}/tenant",
                        headers=platform_admin["headers"],
                        json={"tenant_id": tenant2["tenant_id"]})
        assert _code(mv) == 0

        r = client.get("/api/v1/admin/users", headers=platform_admin["headers"],
                       params={"tenant_id": tenant2["tenant_id"]})
        assert _code(r) == 0
        items = r.json()["data"]["items"]
        assert items and all(t["tenant_id"] == tenant2["tenant_id"] for t in items)
        row = next(t for t in items if t["user_id"] == student["user_id"])
        assert row["tenant_name"] == "测试租户"
        assert row["tenant_status"] == 1

    def test_course_list_exposes_tenant(self, client, platform_admin, course):
        r = client.get("/api/v1/admin/courses", headers=platform_admin["headers"],
                       params={"tenant_id": 1})
        assert _code(r) == 0
        row = next(c for c in r.json()["data"]["items"]
                   if c["course_id"] == course["course_id"])
        assert row["tenant_id"] == 1
        assert row["tenant_name"] == "默认租户"
        assert row["teacher_tenant_id"] == 1
