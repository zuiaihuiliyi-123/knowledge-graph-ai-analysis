"""跨课学习工作台。无需调用图库或外部模型。"""
import time

from ..core.permissions import Permissions
from ..core.sql_database import sql_db
from .coursework import inbox
from .question_service import _loads, _public_view


def task_state(task, now):
    if task["completed"] == task["question_count"]:
        return "done"
    if task["due_ts"] <= now:
        return "expired"
    if task["available"] != task["question_count"]:
        return "unavailable"
    return "open"


def study_home(user):
    ids = Permissions.allowed_course_ids(user)
    now = int(time.time())
    home = {"courses": [], "materials": [], "tasks": [], "feedback": [], "reviews": [], "now": now}
    if not ids:
        return home
    home["notifications"] = inbox(user["user_id"], ids)
    courses = {}
    for row in sql_db.study_materials(ids):
        courses[row["course_id"]] = row.pop("course_name")
        if row["doc_id"] is not None:
            home["materials"].append(row)
    home["courses"] = [{"course_id": cid, "course_name": name} for cid, name in courses.items()]
    for task in sql_db.study_tasks(ids, user["user_id"]):
        task["state"] = task_state(task, now)
        home["tasks"].append(task)
    for row in sql_db.study_feedback(user["user_id"], ids):
        row["user_answer"] = _loads(row["user_answer"], row["user_answer"])
        if row["grade_status"] == "PENDING":
            row["score"] = row["comment"] = None
        home["feedback"].append(row)
    home["reviews"] = sql_db.study_reviews(user["user_id"], ids)
    return home


def open_task(user_id, course_id, task_id):
    tasks = sql_db.study_tasks([course_id], user_id)
    task = next((t for t in tasks if t["task_id"] == task_id), None)
    if not task or task_state(task, int(time.time())) != "open":
        return None
    rows = sql_db.unanswered_study_items(course_id, task_id, user_id)
    corrections = {r["question_id"]: r for r in sql_db.returned_items(task_id, user_id)}
    items = []
    for q in rows:
        item = {**_public_view(q), "number": q["sort_no"] + 1}
        if old := corrections.get(q["question_id"]):
            item.update(reason=old["reason"], previous=_loads(old["user_answer"], old["user_answer"]),
                        previous_comment=old["comment"])
        items.append(item)
    return {"task": task, "items": items} if items else None


def review_question(course_id, question_id):
    question = sql_db.get_question(question_id)
    if not question or question["course_id"] != course_id or not question["is_active"]:
        return None
    return _public_view(question)
