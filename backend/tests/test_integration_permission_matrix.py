"""权限与租户隔离矩阵（P0：持续完善系统权限及租户隔离测试）。

用一张声明式矩阵把「谁 / 什么接口 / 期望怎么被拒绝」写清楚，跨模块统一验证：

- **非本课教师**：课程管理、文档、图谱、问答、路径、学习记录、练习、题库、批改、
  教学监测、学情分析、作业工作台、教务 → 一律拒绝（4003 或 HTTP 403）；
- **非成员学生**：内容级接口一律 4003；教师专属接口 HTTP 403；
- **已通过学生成员**：能读内容（非 4003/2001），不能管理（HTTP 403）；
- **跨租户**：租户 2 的教师/学生访问租户 1 的课程 → 2001（按课程不存在处理，避免枚举），
  发现/加课码/申请链路同样隔离；
- **管理端**：教师/学生访问管理员接口 HTTP 403。

新增带 `course_id` 的接口时，把它加进 `TEACHER_DENIED_CASES` / `OUTSIDER_DENIED_CASES`
并在本文件跑通；漏挂权限会立刻在这里失败。
"""
import pytest

from app.core.user_state import invalidate_user_state

# (method, url 模板, 请求参数, 期望)
# 期望为整数 = 业务码（HTTP 200 信封）；"http403" = FastAPI HTTPException 403
TEACHER_DENIED_CASES = [
    ("get", "/api/v1/courses/{cid}", None, 4003),
    ("put", "/api/v1/courses/{cid}", {"json": {"course_name": "越权改名"}}, 4003),
    ("delete", "/api/v1/courses/{cid}?confirm=true", None, 4003),
    ("get", "/api/v1/courses/{cid}/join-code", None, 4003),
    ("get", "/api/v1/courses/{cid}/members", None, 4003),
    ("get", "/api/v1/courses/{cid}/members/stats", None, 4003),
    ("get", "/api/v1/graph/{cid}?document_id={did}", None, 4003),
    ("post", "/api/v1/graph/{cid}/nodes?document_id={did}", {"json": {"name": "越权节点", "category": "概念", "document_id": "{did}"}}, 4003),
    ("get", "/api/v1/documents?course_id={cid}", None, 4003),
    ("get", "/api/v1/documents/{did}", None, 4003),
    ("get", "/api/v1/documents/{did}/content", None, "http403"),
    ("post", "/api/v1/qa/ask", {"json": {"question": "越权提问", "course_id": "{cid}"}}, 4003),
    ("post", "/api/v1/learning-path/recommend", {"json": {"mastered": [], "course_id": "{cid}"}}, 4003),
    ("get", "/api/v1/learning/progress?course_id={cid}", None, 4003),
    ("post", "/api/v1/learning/mark", {"json": {"course_id": "{cid}", "document_id": "{did}", "kp_id": "kp_x"}}, 4003),
    ("post", "/api/v1/favorites", {"json": {"course_id": "{cid}", "document_id": "{did}", "kp_id": "kp_x"}}, 4003),
    ("get", "/api/v1/practice/stats?course_id={cid}", None, 4003),
    ("post", "/api/v1/practice/submit", {"json": {"question_id": "{qid}", "user_answer": "true"}}, 4003),
    ("get", "/api/v1/questions?course_id={cid}", None, 4003),
    ("get", "/api/v1/questions/{qid}", None, 4003),
    ("get", "/api/v1/grading/summary?course_id={cid}", None, 4003),
    ("get", "/api/v1/grading/pending?course_id={cid}", None, 4003),
    ("get", "/api/v1/teacher/students/progress?course_id={cid}", None, 4003),
    ("get", "/api/v1/teacher/analytics/kp-mastery?course_id={cid}", None, 4003),
    ("get", "/api/v1/teacher/analytics/at-risk?course_id={cid}", None, 4003),
    ("get", "/api/v1/study/courses/{cid}/tasks", None, "http403"),
    ("get", "/api/v1/study/courses/{cid}/gradebook", None, "http403"),
    ("get", "/api/v1/academic/courses/{cid}/overview", None, 4003),
]

OUTSIDER_DENIED_CASES = [
    ("get", "/api/v1/courses/{cid}", None, 4003),
    ("get", "/api/v1/graph/{cid}?document_id={did}", None, 4003),
    ("get", "/api/v1/documents?course_id={cid}", None, 4003),
    ("get", "/api/v1/documents/{did}", None, 4003),
    ("get", "/api/v1/documents/{did}/content", None, "http403"),
    ("post", "/api/v1/qa/ask", {"json": {"question": "越权提问", "course_id": "{cid}"}}, 4003),
    ("post", "/api/v1/learning-path/recommend", {"json": {"mastered": [], "course_id": "{cid}"}}, 4003),
    ("get", "/api/v1/learning/progress?course_id={cid}", None, 4003),
    ("get", "/api/v1/practice/questions?course_id={cid}", None, 4003),
    ("post", "/api/v1/practice/recommend", {"json": {"course_id": "{cid}"}}, 4003),
    ("post", "/api/v1/practice/submit", {"json": {"question_id": "{qid}", "user_answer": "true"}}, 4003),
    ("get", "/api/v1/favorites?course_id={cid}", None, 4003),
    ("post", "/api/v1/favorites", {"json": {"course_id": "{cid}", "document_id": "{did}", "kp_id": "kp_x"}}, 4003),
    # 教师专属接口：HTTP 403
    ("get", "/api/v1/teacher/students/progress?course_id={cid}", None, "http403"),
    ("get", "/api/v1/teacher/analytics/kp-mastery?course_id={cid}", None, "http403"),
    ("get", "/api/v1/teacher/analytics/at-risk?course_id={cid}", None, "http403"),
    ("get", "/api/v1/questions?course_id={cid}", None, "http403"),
    ("get", "/api/v1/grading/summary?course_id={cid}", None, "http403"),
    ("post", "/api/v1/graph/{cid}/nodes?document_id={did}", {"json": {"name": "越权节点", "category": "概念", "document_id": "{did}"}}, "http403"),
    ("post", "/api/v1/study/courses/{cid}/tasks",
     {"json": {"title": "越权", "due_ts": 4102444800, "question_ids": ["{qid}"]}}, "http403"),
    ("get", "/api/v1/academic/courses/{cid}/overview", None, "http403"),
]


@pytest.fixture
def matrix(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    owner = teacher
    cid = db.create_course("权限矩阵课程", owner["user_id"], tenant_id=1,
                           is_public=0, join_mode="approval")
    doc_id = db.create_document(cid, owner["user_id"], "矩阵.pdf", "PDF", 10)
    qid = db.create_question(cid, doc_id, None, "JUDGE", "权限矩阵题", [], "true",
                             created_by=owner["user_id"])
    member = auth_helpers.make_user()
    db.upsert_membership(cid, member["user_id"], status="approved")
    other_teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    outsider = auth_helpers.make_user()
    return {"cid": cid, "doc_id": doc_id, "did": doc_id, "qid": qid, "owner": owner,
            "member": member, "other_teacher": other_teacher, "outsider": outsider}


def _fill(value, ctx):
    if isinstance(value, str):
        return value.format(**ctx)
    if isinstance(value, dict):
        return {k: _fill(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill(v, ctx) for v in value]
    return value


def _run_cases(client, headers, cases, ctx):
    failures = []
    for method, url, kwargs, expected in cases:
        path = url.format(**{k: v for k, v in ctx.items() if isinstance(v, (int, str))})
        kw = _fill(kwargs or {}, ctx)
        r = getattr(client, method)(path, headers=headers, **kw)
        if expected == "http403":
            ok = r.status_code == 403
            actual = f"HTTP {r.status_code} {r.text[:120]}"
        else:
            body = r.json()
            ok = body.get("code") == expected
            actual = f"code={body.get('code')} msg={str(body.get('message'))[:80]}"
        if not ok:
            failures.append(f"{method.upper()} {path}: 期望 {expected}，实际 {actual}")
    assert not failures, "权限矩阵失败：\n" + "\n".join(failures)


def test_other_teacher_denied_across_modules(client, matrix):
    _run_cases(client, matrix["other_teacher"]["headers"], TEACHER_DENIED_CASES, matrix)


def test_outsider_student_denied_across_modules(client, matrix):
    _run_cases(client, matrix["outsider"]["headers"], OUTSIDER_DENIED_CASES, matrix)


def test_member_student_reads_but_cannot_manage(client, matrix):
    member_headers = matrix["member"]["headers"]
    cid, doc_id, qid = matrix["cid"], matrix["doc_id"], matrix["qid"]

    detail = client.get(f"/api/v1/courses/{cid}", headers=member_headers).json()
    assert detail["code"] == 0, detail
    # 图谱读放行（测试环境无 Neo4j → 可能返回 3000 降级码，但绝不能是 4003/2001）
    graph = client.get(f"/api/v1/graph/{cid}?document_id={doc_id}",
                       headers=member_headers).json()
    assert graph["code"] not in (4003, 2001), graph

    # 课程成员列表走「业务码拒绝」（get_current_user + require_course_manage → 4003，HTTP 200）
    members = client.get(f"/api/v1/courses/{cid}/members", headers=member_headers).json()
    assert members["code"] == 4003, members

    # 管理动作与教师专属接口：一律 HTTP 403
    for method, path, kw in (
        ("put", f"/api/v1/courses/{cid}", {"json": {"course_name": "学生改名"}}),
        ("post", f"/api/v1/graph/{cid}/nodes?document_id={doc_id}",
         {"json": {"name": "学生节点", "category": "概念", "document_id": doc_id}}),
        ("get", f"/api/v1/questions?course_id={cid}", None),
        ("get", f"/api/v1/grading/summary?course_id={cid}", None),
        ("get", f"/api/v1/teacher/students/progress?course_id={cid}", None),
        ("get", f"/api/v1/teacher/analytics/kp-mastery?course_id={cid}", None),
        ("get", f"/api/v1/teacher/analytics/at-risk?course_id={cid}", None),
    ):
        r = getattr(client, method)(path, headers=member_headers, **(kw or {}))
        assert r.status_code == 403, (method, path, r.status_code)

    # 学生自己的内容接口可访问（成员放行）
    stats = client.get(f"/api/v1/practice/stats?course_id={cid}", headers=member_headers).json()
    assert stats["code"] == 0, stats
    assert qid  # 题目已创建（用掉变量）


def test_tenant_isolation_matrix(client, sql_db_ready, matrix, auth_helpers):
    db = sql_db_ready
    cid = matrix["cid"]
    db._execute("INSERT OR IGNORE INTO tenants (tenant_id, code, name, status) "
                "VALUES (2, 'tenant2', '租户二', 1)")
    # 公开课：用于验证跨租户发现 / 加课码 / 申请三条链路
    public_cid = db.create_course("跨租户公开课", matrix["owner"]["user_id"], tenant_id=1,
                                  is_public=1, join_mode="auto", join_code="TENANT_TEST_1")

    tenant_teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    tenant_student = auth_helpers.make_user()
    for user in (tenant_teacher, tenant_student):
        db.set_user_tenant(user["user_id"], 2)
        invalidate_user_state(user["user_id"])

    # 跨租户教师：课程管理/内容/学情全部按「课程不存在(2001)」处理
    for path in (f"/api/v1/courses/{cid}",
                 f"/api/v1/graph/{cid}?document_id={matrix['did']}",
                 f"/api/v1/teacher/analytics/kp-mastery?course_id={cid}",
                 f"/api/v1/teacher/students/progress?course_id={cid}"):
        body = client.get(path, headers=tenant_teacher["headers"]).json()
        assert body["code"] == 2001, (path, body)
    study = client.get(f"/api/v1/study/courses/{cid}/tasks",
                       headers=tenant_teacher["headers"])
    assert study.status_code == 403            # course_teacher 统一 HTTP 403

    # 跨租户学生：详情 2001、发现列表不含、加课码视为无效、申请按课程不存在
    detail = client.get(f"/api/v1/courses/{public_cid}",
                        headers=tenant_student["headers"]).json()
    assert detail["code"] == 2001, detail
    discover = client.get("/api/v1/courses/discover?page_size=100",
                          headers=tenant_student["headers"]).json()
    if discover["code"] == 0:
        ids = [i["course_id"] for i in discover["data"]["items"]]
        assert public_cid not in ids
    join = client.post("/api/v1/courses/join-by-code", headers=tenant_student["headers"],
                       json={"join_code": "TENANT_TEST_1"}).json()
    assert join["code"] == 4005, join
    apply = client.post(f"/api/v1/courses/{public_cid}/apply",
                        headers=tenant_student["headers"], json={}).json()
    assert apply["code"] == 2001, apply


def test_admin_endpoints_require_admin(client, matrix):
    for headers in (matrix["owner"]["headers"], matrix["member"]["headers"],
                    matrix["outsider"]["headers"]):
        for path in ("/api/v1/admin/users", "/api/v1/admin/system",
                     "/api/v1/admin/backups", "/api/v1/admin/system/diagnostics"):
            r = client.get(path, headers=headers)
            assert r.status_code == 403, (path, r.status_code)
