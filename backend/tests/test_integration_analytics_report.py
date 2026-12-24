"""教学分析报告导出 + 学生趋势/周报 集成测试（临时 SQLite；Neo4j 不可达走缓存降级）。"""
from datetime import datetime, timedelta

import pytest

REPORT_URL = "/api/v1/teacher/analytics/report"
TREND_URL = "/api/v1/learning/trends"
WEEKLY_URL = "/api/v1/learning/weekly-report"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _days_ago(days):
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def report_class(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    uid = teacher["user_id"]
    cid = db.create_course("报告导出测试课程", uid, tenant_id=1)
    db.upsert_kp_text_batch(cid, [
        {"kp_id": "kp_a", "name": "牛顿第二定律", "category": "定理", "description": "F=ma",
         "document_id": 11},
        {"kp_id": "kp_b", "name": "惯性", "category": "概念", "description": "", "document_id": 11},
    ])
    student = auth_helpers.make_user()
    other_student = auth_helpers.make_user()
    other_teacher = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    db.upsert_membership(cid, student["user_id"], status="approved")

    q = db.create_question(cid, 11, "kp_a", "JUDGE", "牛顿第二定律表达式为 F=ma", [], "true",
                           created_by=uid)
    db.upsert_learning_record(student["user_id"], cid, 11, "kp_a", status="MASTERED",
                              mastery_level=100, source="MANUAL", last_learned_at=_now(),
                              kp_name="牛顿第二定律")
    db.upsert_learning_record(student["user_id"], cid, 11, "kp_b", status="LEARNING",
                              mastery_level=50, source="MANUAL", last_learned_at=_days_ago(9),
                              kp_name="惯性")
    # 本周一次答对 + 10 天前一次答错（用于趋势/周报对比）
    db.add_answer_record(student["user_id"], cid, 11, q, "true", True, 100)
    old_record_id = db.add_answer_record(student["user_id"], cid, 11, q, "false", False, 0)
    db._execute("UPDATE t_answer_record SET answered_at = ? WHERE record_id = ?",
                (_days_ago(10), old_record_id))
    return {"db": db, "cid": cid, "teacher": teacher, "student": student,
            "other_student": other_student, "other_teacher": other_teacher, "qid": q}


def test_report_json_preview(client, report_class):
    cid = report_class["cid"]
    r = client.get(REPORT_URL, params={"course_id": cid},
                   headers=report_class["teacher"]["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0, body
    data = body["data"]
    assert data["title"] == "教师教学分析报告"
    assert data["course"]["course_id"] == cid
    assert data["course"]["course_name"] == "报告导出测试课程"
    assert data["summary"]["student_count"] == 1
    assert data["summary"]["total_knowledge"] == 2
    assert len(data["mastery_items"]) == 2
    assert len(data["risk_students"]) == 1
    assert data["thresholds"]["low_progress"] == 25.0
    assert data["notes"]


def test_report_export_formats(client, report_class):
    cid = report_class["cid"]
    headers = report_class["teacher"]["headers"]

    csv_resp = client.get(REPORT_URL, params={"course_id": cid, "format": "csv"}, headers=headers)
    assert csv_resp.status_code == 200
    assert csv_resp.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv_resp.headers["content-disposition"]
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert "教师教学分析报告" in csv_text and "知识点掌握度" in csv_text and "学习困难预警" in csv_text
    assert "牛顿第二定律" in csv_text

    html_resp = client.get(REPORT_URL, params={"course_id": cid, "format": "html"}, headers=headers)
    assert html_resp.status_code == 200
    html_text = html_resp.content.decode("utf-8")
    assert "<!DOCTYPE html>" in html_text and "报告导出测试课程" in html_text
    assert "牛顿第二定律" in html_text

    docx_resp = client.get(REPORT_URL, params={"course_id": cid, "format": "docx"}, headers=headers)
    assert docx_resp.status_code == 200
    assert "wordprocessingml" in docx_resp.headers["content-type"]
    assert docx_resp.content[:2] == b"PK"          # docx 是 zip 容器
    assert len(docx_resp.content) > 5000

    bad = client.get(REPORT_URL, params={"course_id": cid, "format": "pdf"}, headers=headers).json()
    assert bad["code"] == 4001


def test_report_permissions(client, report_class):
    cid = report_class["cid"]
    other = client.get(REPORT_URL, params={"course_id": cid},
                       headers=report_class["other_teacher"]["headers"]).json()
    assert other["code"] == 4003, other
    student = client.get(REPORT_URL, params={"course_id": cid},
                         headers=report_class["student"]["headers"])
    assert student.status_code == 403
    missing = client.get(REPORT_URL, params={"course_id": 99999999},
                         headers=report_class["teacher"]["headers"]).json()
    assert missing["code"] == 2001
    invalid = client.get(REPORT_URL, params={"course_id": "abc"},
                         headers=report_class["teacher"]["headers"]).json()
    assert invalid["code"] == 4001


def test_student_trends_and_weekly_report(client, report_class):
    cid = report_class["cid"]
    student_headers = report_class["student"]["headers"]

    trends = client.get(TREND_URL, params={"course_id": cid, "weeks": 4},
                        headers=student_headers)
    assert trends.status_code == 200
    body = trends.json()
    assert body["code"] == 0, body
    data = body["data"]
    assert data["course_id"] == cid and data["weeks"] == 4
    assert len(data["weekly"]) == 4
    assert data["totals"]["new_mastered"] >= 1
    assert data["totals"]["answers"] == 2
    # 仅统计本人：其他学生没有学习记录 → totals 全 0
    other = client.get(TREND_URL, params={"course_id": cid},
                       headers=report_class["other_student"]["headers"]).json()
    if other["code"] == 0:                       # 非成员无权限读内容 → 4003；若放行则数据必须为 0
        assert other["data"]["totals"]["answers"] == 0
    # 薄弱知识点来自本人 kp_mastery（kp_b 只有自评 50 → 掌握度 50，最低）
    weak_ids = [w["kp_id"] for w in data["weak_kps"]]
    assert "kp_b" in weak_ids and "kp_a" in weak_ids
    assert data["suggestions"]

    weekly = client.get(WEEKLY_URL, params={"course_id": cid}, headers=student_headers).json()
    assert weekly["code"] == 0, weekly
    w = weekly["data"]
    assert w["week"].startswith(tuple(str(y) for y in range(2000, 2100))) and "-W" in w["week"]
    assert w["overview"]["answers"] >= 1
    assert set(w["comparison"]) >= {"previous_week", "answers_delta", "active_days_delta"}
    assert w["available_weeks"] and w["week"] in w["available_weeks"]
    assert w["weak_kps"] and w["suggestions"]

    # 指定可用周
    picked = client.get(WEEKLY_URL, params={"course_id": cid, "week": w["week"]},
                        headers=student_headers).json()
    assert picked["code"] == 0 and picked["data"]["week"] == w["week"]


def test_trend_permissions_and_validation(client, report_class):
    cid = report_class["cid"]
    student_headers = report_class["student"]["headers"]

    # 非成员学生带 course_id → 4003
    denied = client.get(TREND_URL, params={"course_id": cid},
                        headers=report_class["other_student"]["headers"]).json()
    assert denied["code"] == 4003, denied
    denied_weekly = client.get(WEEKLY_URL, params={"course_id": cid},
                               headers=report_class["other_student"]["headers"]).json()
    assert denied_weekly["code"] == 4003

    # 参数非法
    assert client.get(TREND_URL, params={"course_id": "abc"},
                      headers=student_headers).json()["code"] == 4001
    bad_week = client.get(WEEKLY_URL, params={"course_id": cid, "week": "2026-99"},
                          headers=student_headers).json()
    assert bad_week["code"] == 4001
    out_of_window = client.get(WEEKLY_URL, params={"course_id": cid, "week": "2020-W01"},
                               headers=student_headers).json()
    assert out_of_window["code"] == 4001

    # 不带 course_id：聚合本人全部课程，同样可用
    all_courses = client.get(TREND_URL, headers=student_headers).json()
    assert all_courses["code"] == 0, all_courses
    assert "weekly" in all_courses["data"]
