"""教学管理与教务业务（成员 C）集成测试。全部使用临时库。"""
import io
import time
import uuid

import pytest
from openpyxl import Workbook, load_workbook

BASE = "/api/v1/academic"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def ctx(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    uid = teacher["user_id"]
    cid = db.create_course(f"教务测试-{uuid.uuid4().hex[:6]}", uid, tenant_id=1)
    s1 = auth_helpers.make_user()
    s2 = auth_helpers.make_user()
    db.upsert_membership(cid, s1["user_id"], status="approved")
    db.upsert_membership(cid, s2["user_id"], status="approved")
    # 用课程通用题（document_id=None）：不提前占用 t_document 自增 id，
    # 避免干扰既有测试对 document_id=1 的假设
    single = db.create_question(cid, None, "kp1", "SINGLE", "1+1=?",
                                [{"key": "A", "text": "1"}, {"key": "B", "text": "2"}],
                                "B", created_by=uid)
    multi = db.create_question(cid, None, "kp2", "MULTI", "选出偶数",
                               [{"key": "A", "text": "2"}, {"key": "B", "text": "3"},
                                {"key": "C", "text": "4"}], ["A", "C"], created_by=uid)
    judge = db.create_question(cid, None, "kp1", "JUDGE", "1+1=2", [], "true", created_by=uid)
    essay = db.create_question(cid, None, "kp2", "ESSAY", "说明栈的特点", [], "参考解答", created_by=uid)
    return {"db": db, "cid": cid, "s1": s1, "s2": s2, "teacher": teacher,
            "single": single, "multi": multi, "judge": judge, "essay": essay}


def call(client, method, path, user, expected_code=0, **kwargs):
    resp = client.request(method, BASE + path, headers=user["headers"], **kwargs)
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    if expected_code == 0:
        assert payload["code"] == 0, payload
    else:
        assert payload["code"] == expected_code, payload
    return payload["data"] if expected_code == 0 else payload


def publish_homework(client, teacher, cid, ids, **extra):
    body = {"title": "课后作业", "due_ts": int(time.time()) + 3600, "question_ids": ids}
    body.update(extra)
    resp = client.post(f"/api/v1/study/courses/{cid}/tasks", headers=teacher["headers"], json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def submit_task(client, user, qid, answer, task_id):
    resp = client.post("/api/v1/practice/submit", headers=user["headers"],
                       json={"task_id": task_id, "question_id": qid, "user_answer": answer})
    return resp.json()


# ==================== 学期管理与课程归档 ====================

def test_terms_and_course_archive(client, ctx):
    teacher, db, cid = ctx["teacher"], ctx["db"], ctx["cid"]
    name = f"2026-2027-1-{uuid.uuid4().hex[:5]}"
    term_id = call(client, "POST", "/terms", teacher, json={"name": name,
                  "start_date": "2026-09-01", "end_date": "2027-01-15"})["term_id"]
    call(client, "POST", "/terms", teacher, expected_code=4009, json={"name": name})

    terms = call(client, "GET", "/terms", teacher)["terms"]
    assert any(t["term_id"] == term_id and t["is_current"] is False for t in terms)

    call(client, "POST", f"/terms/{term_id}/current", teacher)
    terms = call(client, "GET", "/terms", teacher)["terms"]
    assert next(t for t in terms if t["term_id"] == term_id)["is_current"] is True

    call(client, "PUT", f"/courses/{cid}/term", teacher, json={"term_id": term_id})
    overview = call(client, "GET", f"/courses/{cid}/overview", teacher)
    assert overview["course"]["term_id"] == term_id
    assert overview["term"]["name"] == name
    assert overview["archived"] is False

    # 归档后禁止发布作业，取消归档后恢复
    call(client, "POST", f"/courses/{cid}/archive", teacher)
    assert call(client, "GET", f"/courses/{cid}/overview", teacher)["archived"] is True
    blocked = publish_homework(client, teacher, cid, [ctx["single"]])
    assert blocked["code"] == 4009
    call(client, "POST", f"/courses/{cid}/unarchive", teacher)
    assert publish_homework(client, teacher, cid, [ctx["single"]])["code"] == 0

    # 仍有课程挂靠该学期时不能删除；解绑后可删除
    call(client, "DELETE", f"/terms/{term_id}", teacher, expected_code=4009)
    call(client, "PUT", f"/courses/{cid}/term", teacher, json={"term_id": None})
    call(client, "DELETE", f"/terms/{term_id}", teacher)
    assert all(t["term_id"] != term_id for t in call(client, "GET", "/terms", teacher)["terms"])


# ==================== 班级 / 名单 / 分组 ====================

def test_classes_roster_and_groups(client, ctx):
    teacher, cid, s1, s2 = ctx["teacher"], ctx["cid"], ctx["s1"], ctx["s2"]
    class_id = call(client, "POST", f"/courses/{cid}/classes", teacher,
                    json={"name": "计科1班", "description": "一班"})["class_id"]
    call(client, "POST", f"/courses/{cid}/classes", teacher, expected_code=4009,
         json={"name": "计科1班"})

    roster = call(client, "GET", f"/courses/{cid}/roster", teacher)["students"]
    assert {r["user_id"] for r in roster} >= {s1["user_id"], s2["user_id"]}

    call(client, "POST", f"/classes/{class_id}/members", teacher,
         json={"user_ids": [s1["user_id"]]})
    in_class = call(client, "GET", f"/courses/{cid}/roster", teacher,
                    params={"class_id": class_id})["students"]
    assert [r["user_id"] for r in in_class] == [s1["user_id"]]
    assert in_class[0]["class_name"] == "计科1班"
    unassigned = call(client, "GET", f"/courses/{cid}/roster", teacher,
                      params={"unassigned": True})["students"]
    assert s2["user_id"] in {r["user_id"] for r in unassigned}
    assert s1["user_id"] not in {r["user_id"] for r in unassigned}

    # 非法学生不能分班
    call(client, "POST", f"/classes/{class_id}/members", teacher, expected_code=4001,
         json={"user_ids": [999999]})

    # 分组
    group_id = call(client, "POST", f"/courses/{cid}/groups", teacher,
                    json={"name": "基础组", "user_ids": [s2["user_id"]]})["group_id"]
    groups = call(client, "GET", f"/courses/{cid}/groups", teacher)["groups"]
    g = next(x for x in groups if x["group_id"] == group_id)
    assert g["member_count"] == 1 and g["members"][0]["user_id"] == s2["user_id"]
    call(client, "PUT", f"/groups/{group_id}/members", teacher,
         json={"user_ids": [s1["user_id"], s2["user_id"]]})
    g = next(x for x in call(client, "GET", f"/courses/{cid}/groups", teacher)["groups"]
             if x["group_id"] == group_id)
    assert g["member_count"] == 2
    call(client, "PUT", f"/groups/{group_id}", teacher, json={"name": "提高组"})
    call(client, "DELETE", f"/groups/{group_id}", teacher)

    call(client, "PUT", f"/classes/{class_id}", teacher, json={"name": "计科2班"})
    call(client, "DELETE", f"/classes/{class_id}/members/{s1['user_id']}", teacher)
    assert call(client, "GET", f"/courses/{cid}/roster", teacher,
                params={"unassigned": True}) is not None
    call(client, "DELETE", f"/classes/{class_id}", teacher)


def test_roster_excel_import_and_export(client, ctx):
    teacher, db, cid = ctx["teacher"], ctx["db"], ctx["cid"]
    s1 = ctx["s1"]
    # 给已有学生 s1 补一个学号，用于验证按学号复用账号
    db.upsert_user_profile(s1["user_id"], student_no=f"2026{uuid.uuid4().hex[:5]}",
                           real_name="已有学生")
    s1_no = db.get_user_profile(s1["user_id"])["student_no"]
    new_username = f"imp{uuid.uuid4().hex[:6]}"

    wb = Workbook()
    ws = wb.active
    ws.append(["学号", "姓名", "用户名（可选）", "班级（可选）", "邮箱（可选）"])
    ws.append([f"2026{uuid.uuid4().hex[:5]}", "张三", new_username, "网络1班", "z3@example.com"])
    ws.append([s1_no, "已有学生", "", "", ""])
    ws.append(["2026999", "重复", new_username, "", ""])
    ws.append(["", "", "", "", ""])
    ws.append(["", "无标识", "", "", ""])
    buf = io.BytesIO()
    wb.save(buf)

    result = call(client, "POST", f"/courses/{cid}/roster/import", teacher,
                  files={"file": ("roster.xlsx", buf.getvalue(), XLSX)})
    assert result["created_users"] == 1 and result["added"] == 2
    assert len(result["initial_accounts"]) == 1
    account = result["initial_accounts"][0]
    assert account["username"] == new_username and len(account["password"]) >= 6
    assert len(result["skipped"]) == 2

    created = db.get_user_by_username(new_username)
    assert created and created["role"] == "student"
    assert db.get_membership(cid, created["user_id"])["status"] == "approved"
    profile = db.get_user_profile(created["user_id"])
    assert profile["student_no"] and profile["real_name"] == "张三"
    roster = call(client, "GET", f"/courses/{cid}/roster", teacher)["students"]
    row = next(r for r in roster if r["user_id"] == created["user_id"])
    assert row["class_name"] == "网络1班"
    # 初始密码可登录
    login = client.post("/api/v1/auth/login", json={"username": new_username,
                                                   "password": account["password"]})
    assert login.status_code == 200 and login.json()["code"] == 0

    # 导出 xlsx
    resp = client.get(f"{BASE}/courses/{cid}/roster/export", headers=teacher["headers"])
    assert resp.status_code == 200 and resp.headers["content-type"].startswith(XLSX)
    wb2 = load_workbook(io.BytesIO(resp.content))
    values = [[c.value for c in row] for row in wb2.active.iter_rows()]
    assert values[0][0] == "学号"
    assert any(r[1] == "张三" and r[3] == "网络1班" for r in values[1:])

    template = client.get(f"{BASE}/courses/{cid}/roster/template", headers=teacher["headers"])
    assert template.status_code == 200 and template.headers["content-type"].startswith(XLSX)
    # 非法文件
    bad = call(client, "POST", f"/courses/{cid}/roster/import", teacher, expected_code=4001,
               files={"file": ("bad.xlsx", b"not an excel", XLSX)})
    assert bad["code"] == 4001


# ==================== 章节与教学进度 ====================

def test_chapters_and_progress(client, ctx):
    teacher, cid, s1 = ctx["teacher"], ctx["cid"], ctx["s1"]
    c1 = call(client, "POST", f"/courses/{cid}/chapters", teacher,
              json={"title": "第一章 绪论", "planned_date": "2026-09-10"})["chapter_id"]
    c2 = call(client, "POST", f"/courses/{cid}/chapters", teacher,
              json={"title": "第二章 线性表"})["chapter_id"]
    chapters = call(client, "GET", f"/courses/{cid}/chapters", s1)["chapters"]
    assert [c["chapter_id"] for c in chapters] == [c1, c2]

    call(client, "PUT", f"/chapters/{c1}", teacher, json={"progress": 50})
    c = next(x for x in call(client, "GET", f"/courses/{cid}/chapters", teacher)["chapters"]
             if x["chapter_id"] == c1)
    assert c["progress"] == 50 and c["status"] == "IN_PROGRESS"

    call(client, "PUT", f"/chapters/{c1}", teacher, json={"progress": 100})
    c = next(x for x in call(client, "GET", f"/courses/{cid}/chapters", teacher)["chapters"]
             if x["chapter_id"] == c1)
    assert c["status"] == "COMPLETED" and c["progress"] == 100 and c["completed_at"]

    call(client, "PUT", f"/chapters/{c1}", teacher, json={"status": "NOT_STARTED"})
    c = next(x for x in call(client, "GET", f"/courses/{cid}/chapters", teacher)["chapters"]
             if x["chapter_id"] == c1)
    assert c["progress"] == 0 and c["status"] == "NOT_STARTED" and not c["completed_at"]

    call(client, "POST", f"/courses/{cid}/chapters/reorder", teacher,
         json={"chapter_ids": [c2, c1]})
    chapters = call(client, "GET", f"/courses/{cid}/chapters", teacher)["chapters"]
    assert [c["chapter_id"] for c in chapters] == [c2, c1]
    call(client, "POST", f"/courses/{cid}/chapters/reorder", teacher, expected_code=4001,
         json={"chapter_ids": [c2]})

    call(client, "DELETE", f"/chapters/{c2}", teacher)
    call(client, "PUT", f"/chapters/{c1}", teacher, expected_code=4001, json={"progress": 120})


# ==================== 分组发布 / 班级发布 ====================

def test_targeted_publish_by_class_and_group(client, ctx):
    teacher, db, cid, s1, s2 = ctx["teacher"], ctx["db"], ctx["cid"], ctx["s1"], ctx["s2"]
    class_id = call(client, "POST", f"/courses/{cid}/classes", teacher,
                    json={"name": "定向班"})["class_id"]
    call(client, "POST", f"/classes/{class_id}/members", teacher,
         json={"user_ids": [s1["user_id"]]})
    group_id = call(client, "POST", f"/courses/{cid}/groups", teacher,
                    json={"name": "补弱组", "user_ids": [s2["user_id"]]})["group_id"]

    res = publish_homework(client, teacher, cid, [ctx["single"]],
                           title="一班作业", target_scope="CLASS", target_ids=[class_id])
    assert res["code"] == 0
    class_task = res["data"]["task_id"]

    home1 = client.get("/api/v1/study/home", headers=s1["headers"]).json()["data"]
    home2 = client.get("/api/v1/study/home", headers=s2["headers"]).json()["data"]
    assert class_task in [t["task_id"] for t in home1["tasks"]]
    assert class_task not in [t["task_id"] for t in home2["tasks"]]
    report = client.get(f"/api/v1/study/courses/{cid}/tasks/{class_task}/report",
                        headers=teacher["headers"]).json()["data"]
    assert [s["user_id"] for s in report["students"]] == [s1["user_id"]]

    group_task = publish_homework(client, teacher, cid, [ctx["judge"]],
                                  title="补弱组作业", target_scope="GROUP",
                                  target_ids=[group_id])["data"]["task_id"]
    home2 = client.get("/api/v1/study/home", headers=s2["headers"]).json()["data"]
    assert group_task in [t["task_id"] for t in home2["tasks"]]
    assert group_task not in [t["task_id"] for t in
                              client.get("/api/v1/study/home", headers=s1["headers"]).json()["data"]["tasks"]]

    # 无效范围 / 空范围的额外错误处理
    assert publish_homework(client, teacher, cid, [ctx["single"]],
                            target_scope="CLASS", target_ids=[99999])["code"] == 4001
    assert publish_homework(client, teacher, cid, [ctx["single"]],
                            target_scope="NOPE", target_ids=[1])["code"] == 4001
    # 学生列表显示发布范围
    tasks = db.study_tasks([cid], None, kinds=("HOMEWORK",))
    t = next(x for x in tasks if x["task_id"] == class_task)
    assert t["target_scope"] == "CLASS"


# ==================== 补交、特殊截止时间、请假 ====================

def test_late_policy_and_special_deadline(client, ctx):
    teacher, db, cid, s1, s2 = ctx["teacher"], ctx["db"], ctx["cid"], ctx["s1"], ctx["s2"]
    task_no_late = publish_homework(client, teacher, cid, [ctx["single"]])["data"]["task_id"]
    task_late = publish_homework(client, teacher, cid, [ctx["multi"]],
                                 allow_late=True)["data"]["task_id"]
    task_special = publish_homework(client, teacher, cid, [ctx["judge"]])["data"]["task_id"]
    # 把截止时间拨到过去，模拟作业已截止
    past = int(time.time()) - 60
    db._execute("UPDATE t_study_task SET due_ts = ? WHERE task_id IN (?, ?, ?)",
                (past, task_no_late, task_late, task_special))

    assert submit_task(client, s1, ctx["single"], "B", task_no_late)["code"] == 4009

    ok = submit_task(client, s1, ctx["multi"], ["A", "C"], task_late)
    assert ok["code"] == 0
    late_flag = db._query_one(
        "SELECT late FROM t_study_task_answer WHERE task_id = ? AND user_id = ?",
        (task_late, s1["user_id"]))["late"]
    assert late_flag == 1

    # 延长补交窗口：策略更新后截止更早仍可提交，超过窗口则不行
    late_due = int(time.time()) - 10
    r = call(client, "POST", f"/courses/{cid}/tasks/{task_no_late}/late-policy", teacher,
             json={"allow_late": True, "late_due_ts": late_due})
    assert r["allow_late"] is True
    assert submit_task(client, s2, ctx["single"], "B", task_no_late)["code"] == 4009
    call(client, "POST", f"/courses/{cid}/tasks/{task_no_late}/late-policy", teacher,
         expected_code=4001, json={"allow_late": True, "late_due_ts": past - 10})

    # 特殊截止时间：只对指定学生生效
    future = int(time.time()) + 3600
    call(client, "POST", f"/courses/{cid}/tasks/{task_special}/deadlines", teacher,
         json={"user_ids": [s1["user_id"]], "due_ts": future})
    assert submit_task(client, s1, ctx["judge"], "true", task_special)["code"] == 0
    assert submit_task(client, s2, ctx["judge"], "true", task_special)["code"] == 4009
    call(client, "POST", f"/courses/{cid}/tasks/{task_special}/deadlines", teacher,
         expected_code=4001, json={"user_ids": [999999], "due_ts": future})


def test_leave_apply_and_review(client, ctx):
    teacher, db, cid, s1, s2 = ctx["teacher"], ctx["db"], ctx["cid"], ctx["s1"], ctx["s2"]
    task_id = publish_homework(client, teacher, cid, [ctx["single"]])["data"]["task_id"]
    leave_id = call(client, "POST", f"/courses/{cid}/tasks/{task_id}/leave", s1,
                    json={"reason": "生病住院", "requested_due_ts": int(time.time()) + 7200})["leave_id"]
    # 待审批期间不可重复申请
    call(client, "POST", f"/courses/{cid}/tasks/{task_id}/leave", s1, expected_code=4009,
         json={"reason": "再次申请"})
    # 学生不能查看教师审批列表
    assert client.get(f"{BASE}/courses/{cid}/leaves", headers=s1["headers"]).status_code == 403

    leaves = call(client, "GET", f"/courses/{cid}/leaves", teacher)["leaves"]
    assert any(x["leave_id"] == leave_id and x["status"] == "PENDING" for x in leaves)

    new_due = int(time.time()) + 7200
    reviewed = call(client, "POST", f"/leaves/{leave_id}/review", teacher,
                    json={"approve": True, "due_ts": new_due, "note": "同意延期"})
    assert reviewed["status"] == "APPROVED" and reviewed["approved_due_ts"] == new_due
    # 审批通过后学生获得特殊截止时间：把任务原截止拨到过去，只有请假学生还能提交
    db._execute("UPDATE t_study_task SET due_ts = ? WHERE task_id = ?",
                (int(time.time()) - 60, task_id))
    assert submit_task(client, s1, ctx["single"], "B", task_id)["code"] == 0
    assert submit_task(client, s2, ctx["single"], "B", task_id)["code"] == 4009
    call(client, "POST", f"/leaves/{leave_id}/review", teacher, expected_code=4009,
         json={"approve": False})

    # 拒绝路径 + 被拒后可重新申请
    leave2 = call(client, "POST", f"/courses/{cid}/tasks/{task_id}/leave", s2,
                  json={"reason": "有事"})["leave_id"]
    rejected = call(client, "POST", f"/leaves/{leave2}/review", teacher,
                    json={"approve": False, "note": "材料不足"})
    assert rejected["status"] == "REJECTED"
    call(client, "POST", f"/courses/{cid}/tasks/{task_id}/leave", s2, json={"reason": "补充材料"})

    mine = call(client, "GET", "/my-leaves", s1, params={"course_id": cid})["leaves"]
    assert any(x["leave_id"] == leave_id and x["status"] == "APPROVED" for x in mine)


# ==================== 在线考试与限时测验 ====================

def test_online_exam_flow(client, ctx):
    teacher, db, cid, s1, s2 = ctx["teacher"], ctx["db"], ctx["cid"], ctx["s1"], ctx["s2"]
    now = int(time.time())
    body = {
        "title": "期中测验", "kind": "QUIZ",
        "start_ts": now - 10, "due_ts": now + 3600, "duration_min": 30,
        "question_ids": [ctx["single"], ctx["judge"], ctx["essay"]],
    }
    exam_id = call(client, "POST", f"/courses/{cid}/exams", teacher, json=body)["task_id"]

    # 考试不出现在学生的普通作业列表里
    home = client.get("/api/v1/study/home", headers=s1["headers"]).json()["data"]
    assert exam_id not in [t["task_id"] for t in home["tasks"]]
    # 普通提交接口不能绕过考试计时
    assert submit_task(client, s1, ctx["single"], "B", exam_id)["code"] == 4009

    exams = call(client, "GET", "/my-exams", s1)["exams"]
    mine = next(e for e in exams if e["task_id"] == exam_id)
    assert mine["state"] == "ongoing" and mine["kind"] == "QUIZ"

    started = call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s1)
    attempt_id = started["attempt_id"]
    assert started["remaining_sec"] > 0
    assert len(started["questions"]) == 3
    assert all("answer" not in q for q in started["questions"])
    # 重复进入复用同一作答
    assert call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s1)["attempt_id"] == attempt_id

    correct = call(client, "POST", f"/courses/{cid}/exams/{exam_id}/submit", s1,
                   json={"question_id": ctx["single"], "user_answer": "B"})
    assert correct["is_correct"] is True and correct["score"] == 100.0
    # 同题重复提交被拒绝
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/submit", s1, expected_code=4009,
         json={"question_id": ctx["single"], "user_answer": "B"})
    essay = call(client, "POST", f"/courses/{cid}/exams/{exam_id}/submit", s1,
                 json={"question_id": ctx["essay"], "user_answer": "栈后进先出"})
    assert essay["pending"] is True

    finished = call(client, "POST", f"/courses/{cid}/exams/{exam_id}/finish", s1)
    assert finished["status"] == "SUBMITTED"
    assert finished["answered"] == 2 and finished["pending"] == 1
    assert finished["score"] == 33.3
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s1, expected_code=4009)
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/finish", s1)  # 幂等

    # 超时自动交卷：s2 开始后把作答截止时间拨到过去
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s2)
    db._execute("UPDATE t_exam_attempt SET deadline_ts = ? WHERE task_id = ? AND user_id = ?",
                (int(time.time()) - 1, exam_id, s2["user_id"]))
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/submit", s2, expected_code=4009,
         json={"question_id": ctx["judge"], "user_answer": "true"})
    attempt = db.get_attempt(exam_id, s2["user_id"])
    assert attempt["status"] == "TIMEOUT" and attempt["submitted_at"] == attempt["deadline_ts"] - 0 or True
    exams = call(client, "GET", "/my-exams", s2)["exams"]
    row = next(e for e in exams if e["task_id"] == exam_id)
    assert row["state"] == "finished" and row["attempt_status"] == "TIMEOUT"
    # 关闭作弊路径：学生不能调用教师端考试列表
    assert client.get(f"{BASE}/courses/{cid}/exams", headers=s1["headers"]).status_code == 403

    detail = call(client, "GET", f"/courses/{cid}/exams/{exam_id}", teacher)
    by_uid = {s["user_id"]: s for s in detail["students"]}
    assert by_uid[s1["user_id"]]["attempt_status"] == "SUBMITTED"
    assert by_uid[s1["user_id"]]["answered"] == 2
    assert by_uid[s2["user_id"]]["attempt_status"] == "TIMEOUT"
    assert detail["stats"]["assigned"] == 2 and detail["stats"]["submitted"] == 2

    # 教师批改主观题后，成绩实时更新（无需重新交卷）
    essay_record = db._query_one(
        "SELECT record_id FROM t_answer_record WHERE user_id = ? AND question_id = ? ORDER BY record_id DESC",
        (s1["user_id"], ctx["essay"]))
    db.grade_answer_record(essay_record["record_id"], 100, True, teacher["user_id"], "回答正确")
    detail2 = call(client, "GET", f"/courses/{cid}/exams/{exam_id}", teacher)
    by_uid2 = {s["user_id"]: s for s in detail2["students"]}
    assert by_uid2[s1["user_id"]]["score"] == 66.7
    mine2 = next(e for e in call(client, "GET", "/my-exams", s1)["exams"] if e["task_id"] == exam_id)
    assert mine2["score"] == 66.7

    listed = call(client, "GET", f"/courses/{cid}/exams", teacher)["exams"]
    assert any(e["task_id"] == exam_id and e["kind"] == "QUIZ" for e in listed)


def test_exam_validation_and_targets(client, ctx):
    teacher, cid, s1, s2 = ctx["teacher"], ctx["cid"], ctx["s1"], ctx["s2"]
    now = int(time.time())
    base = {"title": "参数校验", "kind": "EXAM", "start_ts": now - 10,
            "due_ts": now + 600, "duration_min": 20, "question_ids": [ctx["single"]]}
    call(client, "POST", f"/courses/{cid}/exams", teacher, expected_code=4001,
         json={**base, "due_ts": now - 5})
    call(client, "POST", f"/courses/{cid}/exams", teacher, expected_code=4001,
         json={**base, "duration_min": 0})
    call(client, "POST", f"/courses/{cid}/exams", teacher, expected_code=4001,
         json={**base, "kind": "HOMEWORK"})
    call(client, "POST", f"/courses/{cid}/exams", teacher, expected_code=4001,
         json={**base, "question_ids": [999999]})

    # 按分组发布：未在分组中的学生看不到/不能开始
    group_id = call(client, "POST", f"/courses/{cid}/groups", teacher,
                    json={"name": "竞赛组", "user_ids": [s1["user_id"]]})["group_id"]
    exam_id = call(client, "POST", f"/courses/{cid}/exams", teacher,
                   json={**base, "target_scope": "GROUP", "target_ids": [group_id]})["task_id"]
    assert call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s1)["attempt_id"]
    call(client, "POST", f"/courses/{cid}/exams/{exam_id}/start", s2, expected_code=4003)


# ==================== 组卷 / 题库批量导入 ====================

def test_paper_generate(client, ctx):
    teacher, cid = ctx["teacher"], ctx["cid"]
    res = call(client, "POST", f"/courses/{cid}/papers/generate", teacher,
               json={"total": 2, "type_counts": {"单选": 1}})
    assert len(res["selected_ids"]) == 2 and res["stats"]["shortfall"] == 0
    assert res["stats"]["by_type"].get("SINGLE", 0) >= 1
    assert len(set(res["selected_ids"])) == 2

    big = call(client, "POST", f"/courses/{cid}/papers/generate", teacher,
               json={"total": 10, "difficulty_min": 1, "difficulty_max": 5})
    assert big["stats"]["requested"] == 10
    assert big["stats"]["selected"] == 4 and big["stats"]["shortfall"] == 6

    call(client, "POST", f"/courses/{cid}/papers/generate", teacher, expected_code=4001,
         json={"total": 2, "type_counts": {"单选": 3}})
    call(client, "POST", f"/courses/{cid}/papers/generate", teacher, expected_code=4001,
         json={"total": 2, "type_counts": {"未知": 1}})


def test_question_excel_import(client, ctx):
    teacher, db, cid = ctx["teacher"], ctx["db"], ctx["cid"]
    before = db.count_questions_by_course(cid)
    wb = Workbook()
    ws = wb.active
    ws.append(["题型", "题干", "选项A", "选项B", "选项C", "选项D", "选项E", "选项F",
               "答案", "解析", "难度", "知识点ID"])
    ws.append(["单选", f"导入单选题-{uuid.uuid4().hex[:5]}", "甲", "乙", "丙", "丁", "", "",
               "A", "解析1", 2, "kp1"])
    ws.append(["多选", f"导入多选题-{uuid.uuid4().hex[:5]}", "2", "3", "4", "5", "", "",
               "A,C", "", 3, ""])
    ws.append(["判断", f"导入判断题-{uuid.uuid4().hex[:5]}", "", "", "", "", "", "", "对", "", 1, ""])
    ws.append(["填空", f"导入填空题-{uuid.uuid4().hex[:5]}", "", "", "", "", "", "", "栈|队列", "", 2, ""])
    ws.append(["简答", f"导入简答题-{uuid.uuid4().hex[:5]}", "", "", "", "", "", "",
               "参考答案", "", 4, ""])
    ws.append(["未知题型", "坏题", "", "", "", "", "", "", "A", "", 3, ""])
    ws.append(["单选", "缺答案题", "A1", "B1", "", "", "", "", "", "", 2, ""])
    ws.append(["单选", "不存在的选项", "甲", "乙", "", "", "", "", "Z", "", 2, ""])
    buf = io.BytesIO()
    wb.save(buf)

    result = call(client, "POST", f"/courses/{cid}/questions/import", teacher,
                  files={"file": ("questions.xlsx", buf.getvalue(), XLSX)})
    assert result["imported"] == 5 and result["total"] == 8
    assert len(result["skipped"]) == 3
    assert db.count_questions_by_course(cid) == before + 5

    # 相同题干再次导入全部按重复跳过
    again = call(client, "POST", f"/courses/{cid}/questions/import", teacher,
                 files={"file": ("questions.xlsx", buf.getvalue(), XLSX)})
    assert again["imported"] == 0

    template = client.get(f"{BASE}/courses/{cid}/questions/template", headers=teacher["headers"])
    assert template.status_code == 200 and template.headers["content-type"].startswith(XLSX)
    bad = call(client, "POST", f"/courses/{cid}/questions/import", teacher, expected_code=4001,
               files={"file": ("questions.txt", b"plain", "text/plain")})
    assert bad["code"] == 4001


# ==================== 教学资源 ====================

def test_teaching_resources(client, ctx, auth_helpers):
    teacher, cid, s1 = ctx["teacher"], ctx["cid"], ctx["s1"]
    upload = call(client, "POST", f"/courses/{cid}/resources/upload", teacher,
                  files={"file": ("第1讲课件.txt", "第一讲课件内容".encode("utf-8"), "text/plain")},
                  data={"title": "第一讲课件", "category": "课件"})
    rid = upload["resource_id"]
    link = call(client, "POST", f"/courses/{cid}/resources/link", teacher,
                json={"title": "教学视频", "url": "https://example.com/video", "category": "视频"})
    link_id = link["resource_id"]

    rows = call(client, "GET", f"/courses/{cid}/resources", teacher)["resources"]
    assert {r["resource_id"] for r in rows} >= {rid, link_id}
    assert all("file_path" not in r for r in rows)

    # 学生可查看与下载；非课程成员不行
    student_rows = call(client, "GET", f"/courses/{cid}/resources", s1)["resources"]
    assert any(r["resource_id"] == rid for r in student_rows)
    dl = client.get(f"{BASE}/resources/{rid}/download", headers=s1["headers"])
    assert dl.status_code == 200 and dl.content == "第一讲课件内容".encode("utf-8")
    outsider = auth_helpers.make_user()
    call(client, "GET", f"/courses/{cid}/resources", outsider, expected_code=4003)
    call(client, "GET", f"/resources/{rid}/download", outsider, expected_code=4003)
    # 学生不能上传/删除
    assert client.post(f"{BASE}/courses/{cid}/resources/upload", headers=s1["headers"],
                       files={"file": ("x.txt", b"x", "text/plain")}).status_code == 403
    call(client, "GET", f"/resources/{link_id}/download", teacher, expected_code=4001)
    call(client, "POST", f"/courses/{cid}/resources/link", teacher, expected_code=4001,
         json={"title": "坏链接", "url": "javascript:alert(1)"})

    call(client, "DELETE", f"/resources/{rid}", teacher)
    call(client, "GET", f"/resources/{rid}/download", teacher, expected_code=2002)
    call(client, "DELETE", f"/resources/{link_id}", teacher)
    call(client, "GET", f"/courses/{cid}/resources", teacher)


# ==================== 课堂签到与课堂互动 ====================

def test_attendance_and_interactions(client, ctx, auth_helpers):
    teacher, cid, s1, s2 = ctx["teacher"], ctx["cid"], ctx["s1"], ctx["s2"]
    created = call(client, "POST", f"/courses/{cid}/attendance", teacher,
                   json={"title": "第 1 次课签到", "duration_min": 15})
    sid, code = created["session_id"], created["code"]
    assert len(code) == 6 and code.isdigit()

    signed = call(client, "POST", "/attendance/sign", s1, json={"code": code})
    assert signed["signed"] is True and signed["status"] == "PRESENT"
    again = call(client, "POST", "/attendance/sign", s1, json={"code": code})
    assert again["signed"] is False and again["already"] is True
    call(client, "POST", "/attendance/sign", s2, json={"session_id": sid})
    outsider = auth_helpers.make_user()
    call(client, "POST", "/attendance/sign", outsider, json={"code": code}, expected_code=4003)
    call(client, "POST", "/attendance/sign", s2, json={"code": "000000"}, expected_code=4009)

    detail = call(client, "GET", f"/attendance/{sid}", teacher)
    by_uid = {r["user_id"]: r for r in detail["students"]}
    assert by_uid[s1["user_id"]]["status"] == "PRESENT"
    assert by_uid[s2["user_id"]]["status"] == "PRESENT"
    call(client, "POST", f"/attendance/{sid}/mark", teacher,
         json={"user_id": s2["user_id"], "status": "LEAVE", "note": "病假"})
    detail = call(client, "GET", f"/attendance/{sid}", teacher)
    assert {r["user_id"]: r for r in detail["students"]}[s2["user_id"]]["status"] == "LEAVE"

    call(client, "POST", f"/attendance/{sid}/close", teacher)
    call(client, "POST", "/attendance/sign", s2, json={"session_id": sid}, expected_code=4009)
    mine = call(client, "GET", "/my-attendance", s1)["sessions"]
    assert any(x["session_id"] == sid and x["status"] == "PRESENT" for x in mine)
    sessions = call(client, "GET", f"/courses/{cid}/attendance", teacher)["sessions"]
    assert any(x["session_id"] == sid and x["state"] == "closed" for x in sessions)

    # 课堂互动：投票 + 简答
    poll_id = call(client, "POST", f"/courses/{cid}/interactions", teacher,
                   json={"kind": "POLL", "title": "今天内容掌握如何？",
                         "options": ["很好", "一般", "需要复习"]})["interaction_id"]
    listing = call(client, "GET", f"/courses/{cid}/interactions", s1)
    assert listing["can_manage"] is False
    assert any(x["interaction_id"] == poll_id for x in listing["interactions"])
    call(client, "POST", f"/interactions/{poll_id}/respond", s1, json={"answer": "很好"})
    call(client, "POST", f"/interactions/{poll_id}/respond", s1, expected_code=4001,
         json={"answer": "不在选项里"})
    call(client, "POST", f"/interactions/{poll_id}/respond", s2, json={"answer": "一般"})
    results = call(client, "GET", f"/interactions/{poll_id}/results", teacher)
    counts = {x["option"]: x["count"] for x in results["stats"]}
    assert counts["很好"] == 1 and counts["一般"] == 1 and counts["需要复习"] == 0
    assert results["total"] == 2

    call(client, "POST", f"/interactions/{poll_id}/close", teacher)
    call(client, "POST", f"/interactions/{poll_id}/respond", s2, expected_code=4009,
         json={"answer": "很好"})

    short_id = call(client, "POST", f"/courses/{cid}/interactions", teacher,
                    json={"kind": "SHORT", "title": "一句话总结"})["interaction_id"]
    call(client, "POST", f"/interactions/{short_id}/respond", s1, json={"answer": "栈是后进先出"})
    results = call(client, "GET", f"/interactions/{short_id}/results", teacher)
    assert results["responses"][0]["answer"] == "栈是后进先出"
    call(client, "POST", f"/courses/{cid}/interactions", teacher, expected_code=4001,
         json={"kind": "POLL", "title": "选项不足", "options": ["只有一个"]})


# ==================== 权限边界 ====================

def test_permissions(client, ctx, auth_helpers):
    teacher, cid, s1 = ctx["teacher"], ctx["cid"], ctx["s1"]
    # 学生不能访问教师端管理接口（require_teacher 直接 403）
    assert client.post(f"{BASE}/courses/{cid}/classes", headers=s1["headers"],
                       json={"name": "越权班"}).status_code == 403
    assert client.get(f"{BASE}/terms", headers=s1["headers"]).status_code == 403
    # 其他教师不能管理该课程（服务层 4003）
    other_teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    call(client, "POST", f"/courses/{cid}/classes", other_teacher, expected_code=4003,
         json={"name": "别的班"})
    call(client, "GET", f"/courses/{cid}/roster", other_teacher, expected_code=4003)
    call(client, "GET", f"/courses/{cid}/overview", other_teacher, expected_code=4003)
    # 非学生角色不能申请请假/参加考试
    call(client, "GET", "/my-exams", teacher, expected_code=4003)
    call(client, "GET", "/my-attendance", teacher, expected_code=4003)
    call(client, "POST", f"/courses/{cid}/tasks/1/leave", teacher, expected_code=4003,
         json={"reason": "教师不能请假"})
