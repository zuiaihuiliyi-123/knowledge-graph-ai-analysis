"""教师端学情分析接口集成测试（临时 SQLite；Neo4j 不可达 → 走 t_kp_text 降级）。

覆盖：
- 班级知识点掌握度：口径（自评 + 练习融合、无数据为 None 不是 0 分）、
  待批主观题不计、被退回订正不计、文档筛选、权限；
- 学习困难预警：五条信号在三类学生上的真实结果、等级筛选、阈值透出、权限；
- 空课程（无知识点 / 无学生）不报 500。
"""
import time
from datetime import datetime, timedelta

import pytest

BASE = "/api/v1/teacher/analytics"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _days_ago(days):
    return (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")


def _kps(db, cid):
    """注入知识点文本缓存（测试环境无 Neo4j，学情接口读它降级）。"""
    db.upsert_kp_text_batch(cid, [
        {"kp_id": "kp_a", "name": "牛顿第二定律", "category": "定理", "description": "F=ma",
         "document_id": 11},
        {"kp_id": "kp_b", "name": "惯性", "category": "概念", "description": "", "document_id": 11},
        {"kp_id": "kp_c", "name": "动量守恒", "category": "概念", "description": "", "document_id": 12},
    ])


@pytest.fixture
def mastery_class(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    uid = teacher["user_id"]
    cid = db.create_course("学情掌握度测试", uid, tenant_id=1)
    s_ok = auth_helpers.make_user()
    s_lazy = auth_helpers.make_user()
    s_never = auth_helpers.make_user()
    for s in (s_ok, s_lazy, s_never):
        db.upsert_membership(cid, s["user_id"], status="approved")
    _kps(db, cid)

    q_a = db.create_question(cid, 11, "kp_a", "JUDGE", "牛顿第二定律表达式为 F=ma", [], "true",
                             created_by=uid)
    q_b = db.create_question(cid, 11, "kp_b", "JUDGE", "惯性是物体保持运动状态的性质", [], "true",
                             created_by=uid)
    q_b_pending = db.create_question(cid, 11, "kp_b", "ESSAY", "举例说明惯性", [], "参考解答",
                                     created_by=uid)
    q_ret = db.create_question(cid, 11, "kp_a", "JUDGE", "被退回订正的题", [], "true", created_by=uid)

    # 学生1：kp_a 自评已掌握 + 练习答对；kp_b 练习答错；另有一条待批、一条被退回订正
    db.upsert_learning_record(s_ok["user_id"], cid, 11, "kp_a", status="MASTERED",
                              mastery_level=100, source="MANUAL", last_learned_at=_now(),
                              kp_name="牛顿第二定律")
    db.add_answer_record(s_ok["user_id"], cid, 11, q_a, "true", True, 100)
    db.add_answer_record(s_ok["user_id"], cid, 11, q_b, "false", False, 0)
    # 待批主观题：即便库里 is_correct 被写成 1，也不得进入正确率 / 掌握度
    db.add_answer_record(s_ok["user_id"], cid, 11, q_b_pending, "提交了", True, 0,
                         grade_status="PENDING")
    ret_rid = db.add_answer_record(s_ok["user_id"], cid, 11, q_ret, "false", False, 0)
    task_id = db._execute(
        "INSERT INTO t_study_task (course_id, title, due_ts, created_by, question_count) "
        "VALUES (?, ?, ?, ?, ?)",
        (cid, "订正作业", int(time.time()) + 3600, uid, 1),
    )
    db._execute(
        "INSERT INTO t_task_return (record_id, task_id, teacher_id, reason, returned_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (ret_rid, task_id, uid, "请订正", _now()),
    )
    # 学生2：kp_b 自评「学习中」（0.5 → 50 分）
    db.upsert_learning_record(s_lazy["user_id"], cid, 11, "kp_b", status="LEARNING",
                              mastery_level=50, source="MANUAL", last_learned_at=_now(),
                              kp_name="惯性")
    # 学生3（s_never）：已通过但没有任何学习 / 作答记录
    return {"db": db, "cid": cid, "s_ok": s_ok, "s_lazy": s_lazy, "s_never": s_never}


def test_class_kp_mastery(client, teacher, mastery_class):
    cid = mastery_class["cid"]
    r = client.get(f"{BASE}/kp-mastery", params={"course_id": cid}, headers=teacher["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0, body
    data = body["data"]

    assert data["kp_source"] == "fallback"       # 无 Neo4j → 必须走缓存降级而不是 500
    assert data["total_knowledge"] == 3
    assert data["student_count"] == 3            # 教师/非学生不计入
    items = {it["kp_id"]: it for it in data["items"]}
    assert set(items) == {"kp_a", "kp_b", "kp_c"}

    a = items["kp_a"]
    # 自评 100 + 练习 100 → 100；被退回的错答不计入，否则正确率会掉到 50
    assert a["mastery"] == 100.0
    assert a["level"] == "良好"
    assert a["exercise_accuracy"] == 100.0
    assert a["self_mastery"] == 100.0
    assert (a["mastered_count"], a["learning_count"], a["untouched_count"]) == (1, 0, 2)
    assert a["evidence_count"] == 1

    b = items["kp_b"]
    # 学生1 练习 0 分（待批主观题不算）；学生2 自评 50 分 → 均值 25 分 → 薄弱
    assert b["mastery"] == 25.0
    assert b["level"] == "薄弱"
    assert b["exercise_accuracy"] == 0.0
    assert b["self_mastery"] == 50.0
    assert b["learning_count"] == 1
    # 未学习数按「无学习记录」计：学生1 只做过题没点过「已掌握」，也算未学习；学生3 完全无记录
    assert b["untouched_count"] == 2
    assert b["evidence_count"] == 2

    c = items["kp_c"]
    assert c["mastery"] is None                  # 无证据 → None，绝不填 0
    assert c["level"] == "无数据"
    assert c["self_mastery"] is None
    assert c["exercise_accuracy"] is None
    assert c["untouched_count"] == 3
    assert c["evidence_count"] == 0

    # 排序：薄弱在前（掌握度升序），无数据排最后
    assert [it["kp_id"] for it in data["items"]] == ["kp_b", "kp_a", "kp_c"]
    assert data["avg_mastery"] == 62.5
    assert data["weak_count"] == 1
    assert data["no_data_count"] == 1
    # 无数据的 kp_c 不进薄弱榜
    assert [w["kp_id"] for w in data["weak_top"]] == ["kp_b", "kp_a"]


def test_class_kp_mastery_document_filter(client, teacher, mastery_class):
    cid = mastery_class["cid"]
    r = client.get(f"{BASE}/kp-mastery",
                   params={"course_id": cid, "document_id": 12},
                   headers=teacher["headers"])
    assert r.json()["code"] == 0
    data = r.json()["data"]
    assert data["document_id"] == 12
    assert [it["kp_id"] for it in data["items"]] == ["kp_c"]
    assert data["total_knowledge"] == 1
    assert data["avg_mastery"] is None
    assert data["no_data_count"] == 1
    assert data["weak_top"] == []

    bad = client.get(f"{BASE}/kp-mastery",
                     params={"course_id": cid, "document_id": "not-a-number"},
                     headers=teacher["headers"])
    assert bad.json()["code"] == 4001


def test_analytics_permissions(client, teacher, mastery_class, auth_helpers):
    cid = mastery_class["cid"]
    other = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    student = mastery_class["s_ok"]
    for path in ("kp-mastery", "at-risk"):
        r = client.get(f"{BASE}/{path}", params={"course_id": cid}, headers=other["headers"])
        assert r.status_code == 200 and r.json()["code"] == 4003
        r = client.get(f"{BASE}/{path}", params={"course_id": cid}, headers=student["headers"])
        assert r.status_code == 403
        r = client.get(f"{BASE}/{path}", params={"course_id": 99999999},
                       headers=teacher["headers"])
        assert r.json()["code"] == 2001
        r = client.get(f"{BASE}/{path}", params={"course_id": "abc"}, headers=teacher["headers"])
        assert r.json()["code"] == 4001


@pytest.fixture
def risk_class(sql_db_ready, teacher, auth_helpers):
    db = sql_db_ready
    uid = teacher["user_id"]
    cid = db.create_course("学情预警测试", uid, tenant_id=1)
    _kps(db, cid)
    s_high = auth_helpers.make_user()
    s_never = auth_helpers.make_user()
    s_lowacc = auth_helpers.make_user()
    s_normal = auth_helpers.make_user()
    for s in (s_high, s_never, s_lowacc, s_normal):
        db.upsert_membership(cid, s["user_id"], status="approved")

    # 高风险（进度低 + 长期不活跃）：只标记「学习中」→ 进度 0%，最近学习在 10 天前
    db.upsert_learning_record(s_high["user_id"], cid, 11, "kp_a", status="LEARNING",
                              mastery_level=50, source="MANUAL", last_learned_at=_days_ago(10),
                              kp_name="牛顿第二定律")
    # 从未开始（进度低 + 从未开始）：5 天前加入且零活动（加入时间用 SQL 回拨）
    db._execute("UPDATE t_course_member SET joined_at = ? WHERE course_id = ? AND user_id = ?",
                (_days_ago(5), cid, s_never["user_id"]))
    # 正常 + 反复错 / 正确率低：全部已掌握且刚刚学习
    for kp in ("kp_a", "kp_b", "kp_c"):
        for s in (s_normal, s_lowacc):
            db.upsert_learning_record(s["user_id"], cid, 11, kp, status="MASTERED",
                                      mastery_level=100, source="MANUAL",
                                      last_learned_at=_now(), kp_name=kp)
    q = db.create_question(cid, 11, "kp_a", "JUDGE", "用于反复做错的题", [], "true",
                           created_by=uid)
    # 正确率低（5 题对 2 题 = 40%）+ 反复错同一题（错 3 次）
    for correct in (True, True, False, False, False):
        db.add_answer_record(s_lowacc["user_id"], cid, 11, q,
                             "true" if correct else "false", correct,
                             100 if correct else 0)
    return {"cid": cid, "s_high": s_high, "s_never": s_never,
            "s_lowacc": s_lowacc, "s_normal": s_normal}


def test_at_risk_classification(client, teacher, risk_class):
    cid = risk_class["cid"]
    r = client.get(f"{BASE}/at-risk", params={"course_id": cid}, headers=teacher["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0, body
    data = body["data"]

    assert data["student_count"] == 4
    assert data["total_knowledge"] == 3
    assert data["summary"] == {"high": 2, "medium": 1, "normal": 1}
    assert data["thresholds"] == {
        "low_progress": 25.0, "inactive_days": 7.0, "not_started_days": 3.0,
        "min_answers": 5, "low_accuracy": 50.0, "repeat_wrong": 2,
    }
    assert data["level"] == "all"
    assert len(data["students"]) == 4

    # 高风险排最前，正常排最后
    levels = [row["risk_level"] for row in data["students"]]
    assert levels == ["high", "high", "medium", "normal"]

    rows = {row["student_id"]: row for row in data["students"]}
    high = rows[risk_class["s_high"]["user_id"]]
    assert high["progress"] == 0.0
    assert high["last_active_days"] >= 9.9
    assert {s["key"] for s in high["signals"]} == {"low_progress", "inactive"}
    assert all(s["detail"] for s in high["signals"])     # 每条信号都带可读证据

    never = rows[risk_class["s_never"]["user_id"]]
    assert never["last_active_at"] is None
    assert {s["key"] for s in never["signals"]} == {"low_progress", "never_started"}
    assert never["joined_days"] >= 4.9

    lowacc = rows[risk_class["s_lowacc"]["user_id"]]
    assert lowacc["risk_level"] == "medium"
    assert lowacc["progress"] == 100.0
    assert lowacc["graded_count"] == 5
    assert lowacc["accuracy"] == 40.0
    assert lowacc["repeat_wrong"] == 3
    assert {s["key"] for s in lowacc["signals"]} == {"low_accuracy", "repeat_wrong"}

    normal = rows[risk_class["s_normal"]["user_id"]]
    assert normal["risk_level"] == "normal"
    assert normal["risk_score"] == 0
    assert normal["signals"] == []


def test_at_risk_level_filter_and_validation(client, teacher, risk_class):
    cid = risk_class["cid"]
    high = client.get(f"{BASE}/at-risk", params={"course_id": cid, "level": "high"},
                      headers=teacher["headers"]).json()["data"]
    assert high["level"] == "high"
    assert len(high["students"]) == 2
    assert {row["student_id"] for row in high["students"]} == {
        risk_class["s_high"]["user_id"], risk_class["s_never"]["user_id"],
    }
    # summary 始终是全班口径，不随筛选变化
    assert high["summary"] == {"high": 2, "medium": 1, "normal": 1}

    bad = client.get(f"{BASE}/at-risk", params={"course_id": cid, "level": "urgent"},
                     headers=teacher["headers"]).json()
    assert bad["code"] == 4001 and bad["data"] is None


def test_analytics_empty_course(sql_db_ready, client, teacher):
    db = sql_db_ready
    cid = db.create_course("空课程学情", teacher["user_id"], tenant_id=1)

    m = client.get(f"{BASE}/kp-mastery", params={"course_id": cid},
                   headers=teacher["headers"]).json()
    assert m["code"] == 0, m
    md = m["data"]
    assert md["kp_source"] == "empty"
    assert (md["total_knowledge"], md["student_count"]) == (0, 0)
    assert md["avg_mastery"] is None
    assert md["items"] == [] and md["weak_top"] == []
    assert md["distribution"] == [
        {"label": "0–20%", "count": 0}, {"label": "20–40%", "count": 0},
        {"label": "40–60%", "count": 0}, {"label": "60–80%", "count": 0},
        {"label": "80–100%", "count": 0},
    ]

    r = client.get(f"{BASE}/at-risk", params={"course_id": cid},
                   headers=teacher["headers"]).json()
    assert r["code"] == 0, r
    rd = r["data"]
    assert rd["student_count"] == 0
    assert rd["students"] == []
    assert rd["summary"] == {"high": 0, "medium": 0, "normal": 0}
