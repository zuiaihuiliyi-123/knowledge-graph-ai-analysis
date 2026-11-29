"""集成测试：API 端到端流程（TestClient + 隔离临时库 + Neo4j 不可达降级）

覆盖链路：
- 认证：注册（学生/教师邀请码）→ 登录 → JWT 访问受保护接口；
- 登录限流：连续失败 8 次锁定；
- 课程中心：建课 → 加课码 → 学生加入 → 三档权限（成员/公开课非成员/越权写）；
- 图谱降级：Neo4j 不可达时返回业务错误而非 500/超时；
- 问答权限前置：非成员提问在进入检索/LLM 之前被拒（不产生外部 API 调用）。
"""
from tests.conftest import uniq


class TestAuthFlow:
    def test_register_student_success(self, auth_helpers):
        r = auth_helpers.register(uniq("reg"))
        assert r.status_code == 200
        body = r.json()
        assert body["code"] == 0
        assert body["data"]["role"] == "student"

    def test_register_duplicate_username(self, auth_helpers):
        name = uniq("dup")
        assert auth_helpers.register(name).json()["code"] == 0
        r = auth_helpers.register(name)
        assert r.json()["code"] == 2006

    def test_register_short_username_rejected(self, auth_helpers):
        r = auth_helpers.register("ab")
        assert r.json()["code"] == 1001

    def test_register_short_password_rejected(self, auth_helpers):
        r = auth_helpers.register(uniq("pw"), password="123")
        assert r.json()["code"] == 1001

    def test_teacher_register_without_invite_closed(self, auth_helpers):
        r = auth_helpers.register(uniq("t0"), role="teacher")
        assert r.json()["code"] == 4003

    def test_teacher_register_wrong_invite(self, auth_helpers):
        r = auth_helpers.register(uniq("t1"), role="teacher", invite="WRONGCODE")
        assert r.json()["code"] == 4003

    def test_teacher_register_with_invite(self, auth_helpers):
        r = auth_helpers.register(uniq("t2"), role="teacher",
                                  invite="TESTTEACHERCODE1")
        assert r.json()["code"] == 0
        assert r.json()["data"]["role"] == "teacher"

    def test_login_success_returns_token(self, auth_helpers):
        user = auth_helpers.make_user()
        assert user["token"]
        assert len(user["token"].split(".")) == 3      # JWT 三段式

    def test_login_wrong_password(self, auth_helpers):
        user = auth_helpers.make_user()
        r = auth_helpers.login(user["username"], "wrong-password")
        body = r.json()
        assert body["code"] == 2002
        assert "还可尝试" in body["message"]

    def test_login_unknown_user_same_error(self, auth_helpers):
        """用户名不存在与密码错误返回同一文案（防账号枚举）"""
        r = auth_helpers.login(uniq("ghost"), "whatever")
        assert r.json()["code"] == 2002
        assert "用户名或密码错误" in r.json()["message"]

    def test_login_rate_limit_locks_after_8_failures(self, auth_helpers):
        """连续失败 8 次锁定：第 9 次返回 HTTP 429 / code 4290"""
        name = uniq("rl")
        for _ in range(8):
            r = auth_helpers.login(name, "bad")
            assert r.status_code == 200
        r = auth_helpers.login(name, "bad")
        assert r.status_code == 429
        assert r.json()["code"] == 4290

    def test_protected_endpoint_requires_token(self, client):
        assert client.get("/api/v1/courses").status_code == 401

    def test_protected_endpoint_garbage_token(self, client):
        r = client.get("/api/v1/courses",
                       headers={"Authorization": "Bearer garbage.token.here"})
        assert r.status_code == 401


class TestCourseFlow:
    def test_create_course_and_get_join_code(self, client, teacher, course):
        assert course["course_id"] > 0
        assert len(course["join_code"]) == 8

    def test_student_join_by_code_auto_mode(self, client, course, student):
        r = client.post("/api/v1/courses/join-by-code", headers=student["headers"],
                        json={"join_code": course["join_code"]})
        assert r.json()["code"] == 0
        detail = client.get(f"/api/v1/courses/{course['course_id']}",
                            headers=student["headers"]).json()
        assert detail["code"] == 0
        assert detail["data"]["my_relation"] == "MEMBER"
        assert detail["data"]["can_manage"] is False

    def test_non_member_student_sees_public_metadata_only(self, client, course,
                                                          auth_helpers):
        outsider = auth_helpers.make_user()
        r = client.get(f"/api/v1/courses/{course['course_id']}",
                       headers=outsider["headers"])
        assert r.json()["code"] == 0
        assert r.json()["data"]["my_relation"] == "PUBLIC"

    def test_non_member_cannot_read_documents(self, client, course, auth_helpers):
        outsider = auth_helpers.make_user()
        r = client.get("/api/v1/documents",
                       params={"course_id": course["course_id"]},
                       headers=outsider["headers"])
        assert r.json()["code"] == 4003

    def test_member_student_cannot_update_course(self, client, course, student):
        """学生成员改课被 require_teacher 拦在依赖层：HTTP 403（不走业务信封）"""
        r = client.put(f"/api/v1/courses/{course['course_id']}",
                       headers=student["headers"],
                       json={"course_name": "越权改名"})
        assert r.status_code == 403

    def test_other_teacher_cannot_update_course(self, client, course, auth_helpers):
        other = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
        r = client.put(f"/api/v1/courses/{course['course_id']}",
                       headers=other["headers"],
                       json={"course_name": "别人的课"})
        assert r.json()["code"] == 4003

    def test_owner_can_update_course(self, client, course, teacher):
        r = client.put(f"/api/v1/courses/{course['course_id']}",
                       headers=teacher["headers"],
                       json={"description": "更新简介"})
        assert r.json()["code"] == 0

    def test_student_cannot_create_course(self, client, student):
        r = client.post("/api/v1/courses", headers=student["headers"],
                        json={"course_name": "学生建的课"})
        assert r.status_code == 403

    def test_nonexistent_course_404_code(self, client, teacher):
        r = client.get("/api/v1/courses/99999999", headers=teacher["headers"])
        assert r.json()["code"] == 2001


class TestQaPermissionGuard:
    def test_non_member_ask_denied_before_retrieval(self, client, course,
                                                    auth_helpers):
        """非成员提问在进入检索/LLM 前被拒（不消耗外部 API 配额）"""
        outsider = auth_helpers.make_user()
        r = client.post("/api/v1/qa/ask", headers=outsider["headers"], json={
            "course_id": course["course_id"],
            "question": "什么是链表？",
        })
        assert r.json()["code"] == 4003

    def test_ask_with_invalid_course_id(self, client, student):
        r = client.post("/api/v1/qa/ask", headers=student["headers"], json={
            "course_id": "not-a-number",
            "question": "测试",
        })
        assert r.json()["code"] == 1001


class TestGraphDegradation:
    def test_graph_query_degrades_gracefully_when_neo4j_down(
            self, client, course, teacher):
        """Neo4j 不可达：返回业务错误码而非 500 或长时间阻塞（熔断 + 降级）"""
        import time
        start = time.monotonic()
        r = client.get(f"/api/v1/graph/{course['course_id']}",
                       params={"document_id": 1}, headers=teacher["headers"],
                       timeout=20)
        elapsed = time.monotonic() - start
        assert r.status_code == 200
        # 图库宕机时要么降级返回空图谱，要么返回业务错误码 3000，绝不能 500
        assert r.json()["code"] in (0, 3000)
        assert elapsed < 20, f"降级路径过慢：{elapsed:.1f}s（熔断可能失效）"


class TestHealthAndDocs:
    def test_health_endpoint(self, client):
        r = client.get("/health")
        assert r.status_code == 200

    def test_openapi_available(self, client):
        assert client.get("/openapi.json").status_code == 200
