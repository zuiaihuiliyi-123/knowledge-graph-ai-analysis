"""多租户 MVP 集成：跨租户的发现、详情、加课与申请必须被拒绝。"""
from app.core.user_state import invalidate_user_state
from app.db.database import sql_db
from tests.conftest import uniq


def _create_public_course(client, teacher):
    r = client.post("/api/v1/courses", headers=teacher["headers"], json={
        "course_name": f"租户隔离课-{uniq('c')}",
        "description": "tenancy",
        "join_mode": "auto",
        "is_public": 1,
    })
    assert r.status_code == 200 and r.json()["code"] == 0, r.text
    cid = r.json()["data"]["course_id"]
    jc = client.get(f"/api/v1/courses/{cid}/join-code", headers=teacher["headers"])
    return cid, jc.json()["data"]["join_code"]


def test_cross_tenant_student_is_isolated(client, auth_helpers):
    teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    cid, join_code = _create_public_course(client, teacher)

    student = auth_helpers.make_user(role="student")
    sql_db._execute(
        "INSERT OR IGNORE INTO tenants (tenant_id, code, name, status) "
        "VALUES (2, 'tenant2', '租户二', 1)")
    sql_db._execute("UPDATE t_user SET tenant_id = 2 WHERE user_id = ?",
                    (student["user_id"],))
    invalidate_user_state(student["user_id"])

    # 详情：按「课程不存在」处理，避免枚举
    detail = client.get(f"/api/v1/courses/{cid}", headers=student["headers"])
    assert detail.status_code == 200
    assert detail.json()["code"] == 2001

    # 发现课程：跨租户公开课不出现
    discover = client.get("/api/v1/courses/discover?page_size=100",
                          headers=student["headers"])
    ids = [i["course_id"] for i in discover.json()["data"]["items"]]
    assert cid not in ids

    # 加课码：视为无效
    join = client.post("/api/v1/courses/join-by-code",
                       headers=student["headers"],
                       json={"join_code": join_code})
    assert join.json()["code"] == 4005

    # 申请加入：视为课程不存在
    apply = client.post(f"/api/v1/courses/{cid}/apply",
                        headers=student["headers"], json={})
    assert apply.json()["code"] == 2001


def test_platform_admin_is_not_tenant_blocked(client, auth_helpers):
    """平台管理员 tenant_id=NULL 不应被租户判定拦截（仍受课程关系权限约束）。"""
    teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    cid, _ = _create_public_course(client, teacher)
    admin = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    sql_db._execute("UPDATE t_user SET role = 'admin', tenant_id = NULL "
                    "WHERE user_id = ?", (admin["user_id"],))
    invalidate_user_state(admin["user_id"])

    r = client.get(f"/api/v1/courses/{cid}", headers=admin["headers"])
    # 管理员不属于该课程：应被课程关系权限拒绝（4003），而不是租户判定返回 2001
    assert r.json()["code"] == 4003
