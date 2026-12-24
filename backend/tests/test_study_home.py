"""学生工作台集成测试。全部使用临时库。"""

import time

import pytest
from alembic import command
from app.db import migrate, dialect
from app.db.database import SQLDatabase

BASE = "/api/v1/study"


@pytest.fixture
def lesson(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    uid = teacher["user_id"]
    student = auth_helpers.make_user()
    cid = db.create_course("工作台测试", uid, tenant_id=1)
    db.upsert_membership(cid, student["user_id"], status="approved")
    doc = db.create_document(cid, uid, "第三章.pdf", "PDF", 123)
    db.update_document(doc, parse_status="PARSED")
    q1 = db.create_question(cid, doc, "kp1", "JUDGE", "栈是后进先出", [], "true", created_by=uid)
    q2 = db.create_question(cid, doc, None, "ESSAY", "举例说明", [], "参考解答", created_by=uid)
    return db, student, cid, q1, q2


def publish(client, teacher, cid, ids, due=None):
    return client.post(
        f"{BASE}/courses/{cid}/tasks",
        headers=teacher["headers"],
        json={
            "title": "第 3 章练习",
            "due_ts": due or int(time.time()) + 3600,
            "question_ids": ids,
        },
    ).json()


def submit(client, user, qid, answer, task=None):
    return client.post(
        "/api/v1/practice/submit",
        headers=user["headers"],
        json={
            "task_id": task,
            "question_id": qid,
            "user_answer": answer,
        },
    ).json()


def home(client, user):
    result = client.get(f"{BASE}/home", headers=user["headers"]).json()
    assert result["code"] == 0
    return result["data"]


def test_continue_feedback_and_retry(client, teacher, lesson):
    db, s, cid, q1, q2 = lesson
    task = publish(client, teacher, cid, [q1, q2])["data"]["task_id"]
    url = f"{BASE}/courses/{cid}/tasks/{task}"
    assert submit(client, s, q1, "false")["code"] == 0
    assert home(client, s)["tasks"][0]["completed"] == 0
    assert submit(client, s, q1, "false", task)["code"] == 0
    assert submit(client, s, q1, "false", task)["code"] == 4009
    assert db.count_answers_by_course(cid) == 2
    resume = client.get(url, headers=s["headers"]).json()["data"]
    assert [x["question_id"] for x in resume["items"]] == [q2]
    assert "answer" not in resume["items"][0]
    assert submit(client, s, q2, " ", task)["code"] != 0
    r = submit(client, s, q2, "举例", task)["data"]
    assert r["pending"] and r["correct_answer"] is None
    data = home(client, s)
    assert data["tasks"][0]["state"] == "done"
    assert data["feedback"][0]["score"] is None
    assert data["reviews"][0]["wrong"] == 2
    assert data["materials"][0]["file_name"] == "第三章.pdf"
    db.grade_answer_record(r["record_id"], 85, True, teacher["user_id"], "思路正确")
    row = home(client, s)["feedback"][0]
    assert (row["score"], row["comment"], row["task_title"]) == (85, "思路正确", "第 3 章练习")
    assert client.get(url, headers=s["headers"]).json()["code"] != 0
    assert client.get(f"{BASE}/courses/{cid}/reviews/{q1}", headers=s["headers"]).json()["data"]["question_id"] == q1
    for _ in range(2):
        submit(client, s, q1, "true")
    assert home(client, s)["reviews"] == []


def test_isolation_and_withdraw(client, teacher, lesson, auth_helpers):
    db, s, cid, q1, q2 = lesson
    other = auth_helpers.make_user()
    task = publish(client, teacher, cid, [q1])["data"]["task_id"]
    url = f"{BASE}/courses/{cid}/tasks/{task}"
    assert client.get(f"{BASE}/home", headers=teacher["headers"]).status_code == 403
    assert client.post(url + "/withdraw", headers=s["headers"]).status_code == 403
    assert not home(client, other)["courses"]
    assert client.get(url, headers=other["headers"]).json()["code"] != 0
    assert submit(client, other, q1, "true", task)["code"] != 0
    assert submit(client, s, q2, "abc", task)["code"] != 0
    db.upsert_membership(cid, other["user_id"], status="approved")
    assert submit(client, other, q1, "true", task)["code"] != 0
    assert not home(client, other)["tasks"]
    assert home(client, s)["tasks"][0]["completed"] == 0
    client.post(url + "/withdraw", headers=teacher["headers"])
    assert submit(client, s, q1, "true", task)["code"] == 4009
    assert not home(client, s)["tasks"]
    assert db.count_answers_by_course(cid) == 0
    db.update_course_tenant(cid, 2)
    assert not home(client, other)["courses"]


def test_due_and_deletion(client, teacher, lesson):
    db, s, cid, q1, q2 = lesson
    assert publish(client, teacher, cid, [q1, q1])["code"] != 0
    assert publish(client, teacher, cid, [q1], 1)["code"] != 0
    task = publish(client, teacher, cid, [q1, q2])["data"]["task_id"]
    db.set_question_active(q2, False)
    assert home(client, s)["tasks"][0]["state"] == "open"
    db.set_question_active(q2, True)
    assert submit(client, s, q1, "true", task)["code"] == 0
    db._execute("UPDATE t_study_task SET due_ts = 1 WHERE task_id = ?", (task,))
    assert home(client, s)["tasks"][0]["state"] == "expired"
    assert submit(client, s, q2, "abc", task)["code"] != 0
    db.delete_course(cid)
    for table in ("t_study_task", "t_study_task_item", "t_study_task_answer"):
        assert not db._query(f"SELECT * FROM {table} WHERE task_id = ?", (task,))


def test_upgrade_and_mysql_schema(tmp_path):
    db = SQLDatabase(db_path=str(tmp_path / "upgrade.db"))
    db.init_tables()
    for name in ("t_study_task_answer", "t_study_task_item", "t_study_task"):
        db._execute(f"DROP TABLE {name}")
    command.stamp(migrate._alembic_config(db), "0003_tenants")
    db.init_tables()
    assert not db._query("SELECT * FROM t_study_task_answer")
    assert any("CREATE TABLE IF NOT EXISTS t_study_task_answer" in sql for sql in dialect.mysql_schema_statements())


def test_offline_reading_progress(lesson, client, monkeypatch):
    from neo4j.exceptions import ServiceUnavailable
    from app.services import learning_service

    db, student, cid, q1, _ = lesson
    did = db.get_question(q1)["document_id"]
    db.upsert_learning_record(student["user_id"], cid, did, "kp1")

    def offline(*args):
        raise ServiceUnavailable("测试图库离线")

    monkeypatch.setattr(learning_service.db, "query", offline)
    for params in ({"course_id": cid}, {"course_id": cid, "document_id": did}):
        response = client.get("/api/v1/learning/progress", params=params, headers=student["headers"])
        data = response.json()["data"]
        assert data["mastered_kp_ids"] == ["kp1"]
        assert data["progress"] is None and data["graph_available"] is False


def test_teaching_report_and_grading(client, teacher, lesson, auth_helpers):
    db, s, cid, q1, q2 = lesson
    peer = auth_helpers.make_user()
    db.upsert_membership(cid, peer["user_id"], status="approved")
    task = publish(client, teacher, cid, [q1, q2])["data"]["task_id"]
    base = f"{BASE}/courses/{cid}/tasks/{task}"
    headers = teacher["headers"]

    def report():
        return client.get(base + "/report", headers=headers).json()["data"]

    submit(client, peer, q1, "false")
    submit(client, s, q1, "false", task)
    rid = submit(client, s, q2, "举例", task)["data"]["record_id"]
    submit(client, peer, q1, "true", task)
    summary = client.get(BASE + "/teaching", headers=headers).json()["data"]
    row = next(t for t in summary["tasks"] if t["task_id"] == task)
    assert (row["total"], row["submitted"], row["pending"], row["missing"]) == (2, 1, 1, 1)
    data = report()
    assert all(r["score"] is None for r in data["students"])
    assert data["weak"][0]["graded"] == 2 and data["weak"][0]["wrong"] == 1
    assert data["questions"][1]["graded"] == 0
    detail = client.get(f"{base}/questions/{q2}", headers=headers).json()["data"]
    assert detail["records"][0]["user_answer"] == "举例" and detail["records"][0]["score"] is None
    assert (
        client.post(
            f"/api/v1/grading/{rid}", headers=headers, json={"score": 85, "comment": "有进步", "task_id": task}
        ).json()["code"]
        == 0
    )
    assert (
        client.post(f"/api/v1/grading/{rid}", headers=headers, json={"score": 90, "task_id": task}).json()["code"] != 0
    )
    data = report()
    assert data["task"]["pending"] == 0
    assert next(r for r in data["students"] if r["user_id"] == s["user_id"])["score"] == 42.5
    assert home(client, s)["feedback"][0]["comment"] == "有进步"
    db.upsert_membership(cid, peer["user_id"], status="removed")
    assert report()["task"]["total"] == 2


def test_teaching_scope_and_extension(client, teacher, lesson, auth_helpers):
    db, s, cid, q1, q2 = lesson
    co = auth_helpers.make_user("teacher", invite="TESTTEACHERCODE1")
    task = publish(client, teacher, cid, [q1])["data"]["task_id"]
    base = f"{BASE}/courses/{cid}/tasks/{task}"
    headers = co["headers"]
    db.upsert_membership(cid, co["user_id"], role="student", status="approved")
    assert client.get(BASE + "/teaching", headers=headers).json()["data"]["tasks"] == []
    for user in (s, co):
        for url in ("/report", f"/questions/{q1}"):
            assert client.get(base + url, headers=user["headers"]).status_code == 403
    db.upsert_membership(cid, co["user_id"], role="teacher", status="approved")
    assert client.get(base + "/report", headers=headers).json()["data"]["task"]["total"] == 1
    assert client.get(f"{base}/questions/{q2}", headers=headers).json()["code"] != 0
    due = int(time.time()) + 7200
    assert client.post(base + "/extend", headers=headers, json={"due_ts": due}).json()["code"] == 0
    assert client.post(base + "/extend", headers=headers, json={"due_ts": due - 1}).json()["code"] != 0
    assert home(client, s)["tasks"][0]["due_ts"] == due
    db.update_course_tenant(cid, 2)
    assert client.get(base + "/report", headers=headers).status_code == 403
    assert client.get(BASE + "/teaching", headers=headers).json()["data"]["tasks"] == []
    db.update_course_tenant(cid, 1)
    client.post(base + "/withdraw", headers=headers)
    assert client.get(base + "/report", headers=headers).json()["code"] != 0
    assert client.post(base + "/extend", headers=headers, json={"due_ts": due + 1}).json()["code"] != 0


def test_teaching_weak_points_count_people_once(client, teacher, lesson, auth_helpers):
    db, s, cid, first, _ = lesson
    peer = auth_helpers.make_user()
    db.upsert_membership(cid, peer["user_id"], status="approved")
    doc = db.get_question(first)["document_id"]
    second = db.create_question(cid, doc, "kp1", "JUDGE", "栈只能在栈顶操作", [], "true", created_by=teacher["user_id"])
    task = publish(client, teacher, cid, [first, second])["data"]["task_id"]
    for q in (first, second):
        submit(client, s, q, "false", task)
        submit(client, peer, q, "true", task)
    report = client.get(f"{BASE}/courses/{cid}/tasks/{task}/report", headers=teacher["headers"]).json()["data"]
    (group,) = report["weak"]
    assert (group["graded"], group["wrong"]) == (2, 1)
    assert group["questions"] == [first, second]
    assert [q["wrong"] for q in report["questions"]] == [1, 1]


def test_full_coursework(client, lesson, teacher, monkeypatch):
    db, s, cid, q1, q2 = lesson
    h = teacher["headers"]
    root = f"{BASE}/courses/{cid}"
    tid = publish(client, teacher, cid, [q1, q2])["data"]["task_id"]
    path = f"{root}/tasks/{tid}"
    db.update_question(q1, stem="新题", answer="false")
    assert client.get(path, headers=s["headers"]).json()["data"]["items"][0]["stem"] == "栈是后进先出"
    assert client.post(path + "/remind", headers=h).json()["data"]["count"] == 1
    assert client.post(path + "/remind", headers=h).json()["data"]["count"] == 0
    assert home(client, s)["notifications"][0]["task_id"] == tid
    assert submit(client, s, q1, "false", tid)["data"]["is_correct"] is False
    rid = submit(client, s, q2, "排队", tid)["data"]["record_id"]
    assert not home(client, s)["notifications"]
    for suffix in ("/history", f"/practice/{q1}"):
        assert client.get(path + suffix, headers=s["headers"]).status_code == 403
    from app.services import coursework

    def check_suggestion(question, answer, user):
        assert question["course_id"] == cid
        assert answer == "排队"
        return {"score": 78, "comment": "可改进"}

    monkeypatch.setattr(coursework, "suggest", check_suggestion)
    assert client.post(f"{path}/suggest/{q2}/{rid}", headers=h).json()["data"]["score"] == 78
    assert home(client, s)["feedback"][0]["score"] is None
    for score, reason in [(80, None), (90, "补充分值")]:
        assert (
            client.post(
                f"/api/v1/grading/{rid}", headers=h, json={"task_id": tid, "score": score, "reason": reason}
            ).json()["code"]
            == 0
        )
    events = client.get(path + "/history", headers=h).json()["data"]
    assert events[0]["old_score"] == 80 and events[0]["new_score"] == 90
    plan = {"term": "秋季", "weights": {str(tid): 100}}
    assert client.post(root + "/gradebook", headers=h, json=plan).json()["data"]["students"][0]["total"] == 45
    assert client.post(f"{path}/return/{rid}", headers=h, json={"reason": "补充例子"}).json()["code"] == 0
    assert home(client, s)["notifications"][0]["reason"] == "补充例子"
    item = client.get(path,headers=s["headers"]).json()["data"]["items"][0]
    assert item["number"] == 2 and item["reason"] == "补充例子" and item["previous"] == "排队"
    assert client.get(root + "/gradebook?term=秋季", headers=h).json()["data"]["students"][0]["total"] is None
    assert submit(client, s, q2, "再答", tid)["data"]["record_id"] != rid
    practice = f"{path}/practice/{q1}"
    preview = client.get(practice, headers=h).json()["data"]
    assert preview["recipients"] == [s["user_id"]]
    assert (
        client.post(
            practice,
            headers=h,
            json={
                "due_ts": int(time.time()) + 3600,
                "recipients": preview["recipients"],
                "question_ids": [i["question_id"] for i in preview["items"]],
            },
        ).json()["code"]
        == 0
    )


def test_weighted_terms_and_upgrade(client, lesson, teacher):
    db, s, cid, q1, q2 = lesson
    first = publish(client, teacher, cid, [q1])["data"]["task_id"]
    second = publish(client, teacher, cid, [q2])["data"]["task_id"]
    submit(client, s, q1, "true", first)
    rid = submit(client, s, q2, "作答", second)["data"]["record_id"]
    db.update_question(q2, stem="修改后的解答题", q_type="JUDGE")
    pending = db.list_pending_answer_records(cid)
    assert pending[0]["q_type"] == "ESSAY" and pending[0]["stem"] == "举例说明"
    assert client.post(f"/api/v1/grading/{rid}", headers=teacher["headers"], json={"score": 70}).json()["code"] == 0
    url = f"{BASE}/courses/{cid}/gradebook"

    def save(w):
        return client.post(
            url, headers=teacher["headers"], json={"term": "学期一", "weights": {str(first): 40, str(second): w}}
        ).json()

    assert save(50)["code"] != 0
    assert save(60)["data"]["students"][0]["total"] == 82
    assert client.get(url, headers=s["headers"]).status_code == 403
    assert not client.get(url + "?term=other", headers=teacher["headers"]).json()["data"]["students"]
    db._execute("DELETE FROM t_task_paper WHERE task_id=?", (first,))
    db._execute("DELETE FROM t_task_student WHERE task_id=?", (first,))
    db.upsert_membership(cid, s["user_id"], status="removed")
    db._migrate_coursework()
    assert db.teaching_roster(cid, first)[0]["user_id"] == s["user_id"]
    assert db.paper_question(first, q1)["stem"] == "栈是后进先出"


def test_model_suggestion_is_advisory(monkeypatch):
    from types import SimpleNamespace
    from app.services import coursework

    class Model:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=self)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def create(self, **kwargs):
            assert "学生作答" in kwargs["messages"][1]["content"]
            msg = SimpleNamespace(content='{"score":81,"comment":"补充边界条件"}')
            return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    monkeypatch.setattr(coursework, "OpenAI", Model)
    monkeypatch.setattr(coursework.settings, "LLM_API_KEY", "mock-key")
    result = coursework.suggest({"course_id": 1, "stem": "题目", "answer": "示例"}, "回答", {"user_id": 2})
    assert result == {"score": 81, "comment": "补充边界条件"}


def test_message_lifecycle(client, teacher, lesson, auth_helpers):
    db, s, cid, q, _ = lesson
    other = auth_helpers.make_user()
    url = f"{BASE}/courses/{cid}/announcements"
    body = {"title": "实验课调整", "content": "改到周三"}
    assert client.post(url, headers=s["headers"], json=body).status_code == 403
    aid = client.post(url, headers=teacher["headers"], json=body).json()["data"]["announcement_id"]
    tid = publish(client, teacher, cid, [q])["data"]["task_id"]
    publish(client, teacher, cid, [q], int(time.time()) + 90000)
    messages = home(client, s)["messages"]
    assert [m["kind"] for m in messages] == ["deadline", "announcement"]
    assert home(client, other)["messages"] == []
    for _ in range(2):
        client.post(f"{BASE}/messages/read", headers=s["headers"],
                    json={"keys": [m["key"] for m in messages] + ["fake"]})
    assert all(m["seen"] for m in home(client, s)["messages"])
    assert len(db._query("SELECT * FROM t_message_read")) == 2
    db.upsert_membership(cid, other["user_id"], status="approved")
    assert [m["seen"] for m in home(client, other)["messages"]] == [False]
    submit(client, s, q, "true", tid)
    client.post(f"{url}/{aid}/withdraw", headers=teacher["headers"])
    assert home(client, s)["messages"] == []
    db.delete_course(cid)
    assert not db._query("SELECT * FROM t_message_read")


def test_personal_path(client, teacher, lesson, auth_helpers, monkeypatch):
    from app.services import learning_hub
    db, s, cid, q, _ = lesson
    url = f"{BASE}/courses/{cid}/mastery?goal=kp1"
    for kid in ["kp1", "kp2", "kp3"]:
        db._execute("INSERT INTO t_kp_text(course_id,kp_id,name) VALUES(?,?,?)", (cid, kid, kid))
    monkeypatch.setattr(learning_hub, "prerequisite_edges", lambda cid: [
        {"src": "kp2", "dst": "kp1"}, {"src": "kp1", "dst": "kp2"}])
    assert client.get(url, headers=auth_helpers.make_user()["headers"]).status_code == 403
    submit(client, s, q, "false")
    data = client.get(url, headers=s["headers"]).json()["data"]
    assert [p["kp_id"] for p in data["path"]] == ["kp2", "kp1"]
    assert data["points"][0]["mastery"] == 0
    assert data["points"][1]["mastery"] is None
    assert data["points"][0]["question_id"] == q
    submit(client, s, q, "true")
    assert client.get(url, headers=s["headers"]).json()["data"]["points"][0]["mastery"] == 50
