"""教学工作台和单份课后作业分析。只使用任务绑定的作答。"""

import time
from collections import defaultdict

from ..core.permissions import Permissions
from ..core.sql_database import sql_db
from .question_service import _loads, _parse_blanks


def _summary(task, total, rows):
    n = task["question_count"]
    task.pop("completed", None)
    submitted = sum(r["answered"] == n for r in rows)
    task.update(
        total=total,
        submitted=submitted,
        missing=total - submitted,
        latest_pending=max((r["latest_pending"] for r in rows), default=0),
        pending=sum(r["pending"] for r in rows),
        pending_students=sum(r["pending"] > 0 for r in rows),
    )
    return task


def teaching_home(user):
    courses = {}
    for row in sql_db.teaching_courses(user["user_id"], user.get("tenant_id")):
        if Permissions.can_manage_course(row, row, user):
            cid = row["course_id"]
            courses[cid] = {"course_id": cid, "course_name": row["course_name"], "students": row["students"]}
    result = {"courses": list(courses.values()), "tasks": [], "now": int(time.time())}
    if courses:
        progress = defaultdict(list)
        for row in sql_db.teaching_progress(list(courses)):
            progress[row["task_id"]].append(row)
        for task in sql_db.study_tasks(list(courses), None, kinds=("HOMEWORK",)):
            result["tasks"].append(_summary(task, task["roster_count"], progress[task["task_id"]]))
    return result


def _question_stats(questions, answers):
    # 同一知识点有多道题时按学生去重。至少一道已判题出错即计入错答人数。
    by_id = {}
    groups = {}
    for q in questions:
        qid = q["question_id"]
        group = (q["document_id"], q["kp_id"] or qid)
        if group not in groups:
            groups[group] = {"name": q["kp_name"] or q["stem"], "graded": set(), "wrong": set(), "questions": []}
        groups[group]["questions"].append(qid)
        by_id[qid] = (q, groups[group])
        q.update(pending=0, wrong=0, graded=0)
        for field in ("options", "answer", "analysis"):
            q.pop(field)
    for a in answers:
        if a["question_id"] not in by_id:
            continue
        q, g = by_id[a["question_id"]]
        if a["grade_status"] == "PENDING":
            q["pending"] += 1
            continue
        q["graded"] += 1
        g["graded"].add(a["user_id"])
        if not a["is_correct"]:
            q["wrong"] += 1
            g["wrong"].add(a["user_id"])
    weak = []
    for g in groups.values():
        if g["wrong"]:
            g.update(wrong=len(g["wrong"]), graded=len(g["graded"]))
            weak.append(g)
    return sorted(weak, key=lambda g: (g["wrong"] / g["graded"], g["graded"]), reverse=True)


def assignment_report(cid, task_id):
    tasks = sql_db.study_tasks([cid], None, task_id)
    if not tasks:
        return None
    students = sql_db.teaching_roster(cid, task_id)
    rows = {r["user_id"]: r for r in sql_db.teaching_progress([cid], task_id)}
    task = _summary(tasks[0], len(students), rows.values())
    for s in students:
        row = rows.get(s["user_id"], {})
        complete = row.get("answered", 0) == task["question_count"]
        s.update(
            answered=row.get("answered", 0),
            pending=row.get("pending", 0),
            last_answer=row.get("last_answer"),
            score=None,
        )
        if complete and not s["pending"]:
            s["score"] = round(float(row["mean_score"]), 1)
    questions = sql_db.teaching_questions(cid, task_id)
    weak = _question_stats(questions, sql_db.teaching_answers(cid, task_id))
    return {
        "task": task,
        "students": students,
        "questions": questions,
        "weak": weak,
        "course_name": sql_db.get_course(cid)["course_name"],
        "now": int(time.time()),
    }


def question_report(cid, task_id, question_id):
    if not sql_db.study_tasks([cid], None, task_id):
        return None
    q = next((q for q in sql_db.teaching_questions(cid, task_id) if q["question_id"] == question_id), None)
    if not q:
        return None
    if q["q_type"] == "FILL":
        q["blanks"] = _parse_blanks(q)
    q["answer"] = _loads(q["answer"], q["answer"])
    q["options"] = _loads(q["options"], [])
    rows = sql_db.teaching_answers(cid, task_id, question_id)
    for r in rows:
        r["user_answer"] = _loads(r["user_answer"], r["user_answer"])
        if r["grade_status"] == "PENDING":
            r["score"] = r["is_correct"] = None
    return {"question": q, "records": rows}
