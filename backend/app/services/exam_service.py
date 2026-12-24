"""在线考试与限时测验（成员 C · P1）。

复用课后练习的任务/快照/作答体系（t_study_task + t_task_paper + t_study_task_answer）：
- 任务 kind=EXAM/QUIZ，带开放时间 start_ts 与限时 duration_min；
- 学生「开始作答」生成 t_exam_attempt（deadline_ts = min(开始 + 限时, 任务截止)）；
- 作答受服务端 deadline 约束，超时自动交卷（status=TIMEOUT），客观题即时判分、
  主观题沿用现有批改台；交卷后计入 t_exam_attempt.score。
"""

import json
import time

from ..core.permissions import Permissions
from ..core.sql_database import sql_db
from .academic_service import _active, _content, _fail, _manage, resolve_targets
from .question_service import _loads, _public_view, _valid_task_answer, grade


def _exam_task(course_id: int, task_id: int) -> dict | None:
    rows = sql_db.study_tasks([course_id], None, task_id, kinds=("EXAM", "QUIZ"))
    return rows[0] if rows else None


def _task_state(task: dict, now: int) -> str:
    start = task.get("start_ts") or 0
    if now < start:
        return "upcoming"
    if now >= task["due_ts"]:
        return "ended"
    return "ongoing"


def _finalize(task: dict, attempt: dict) -> tuple:
    summary = sql_db.attempt_summary(task["task_id"], attempt["user_id"])
    qcount = int(task["question_count"] or 0)
    graded_total = float(summary.get("graded_total") or 0)
    score = round(graded_total / qcount, 1) if qcount else 0.0
    clean = {
        "answered": int(summary.get("answered") or 0),
        "pending": int(summary.get("pending") or 0),
        "graded_total": graded_total,
    }
    return score, clean


def _expire_all(task_id: int, question_count: int, now: int) -> None:
    """把已超时的作答尝试统一置为 TIMEOUT，并补算这些尝试的成绩。"""
    if not sql_db.expire_attempts(task_id, now):
        return
    task = {"task_id": task_id, "question_count": question_count}
    for attempt in sql_db._query(
        "SELECT * FROM t_exam_attempt WHERE task_id = ? AND status = 'TIMEOUT' AND score IS NULL",
        (task_id,),
    ):
        score, _ = _finalize(task, attempt)
        sql_db.update_attempt(attempt["attempt_id"], "TIMEOUT", attempt.get("submitted_at"), score)


def _expire_if_needed(task: dict, attempt: dict, now: int) -> dict:
    """若作答已超时则自动交卷并落库，返回更新后的 attempt。"""
    if attempt and attempt["status"] == "IN_PROGRESS" and now >= int(attempt["deadline_ts"]):
        score, _ = _finalize(task, attempt)
        sql_db.update_attempt(attempt["attempt_id"], "TIMEOUT",
                              int(attempt["deadline_ts"]), score)
        attempt = dict(attempt)
        attempt.update(status="TIMEOUT", submitted_at=int(attempt["deadline_ts"]), score=score)
    return attempt


# ==================== 教师端 ====================

def publish_exam(user: dict, course_id: int, body) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    kind = (getattr(body, "kind", None) or "EXAM").strip().upper()
    if kind not in ("EXAM", "QUIZ"):
        _fail(4001, "考试类型仅支持 EXAM（考试）或 QUIZ（限时测验）")
    title = (getattr(body, "title", None) or "").strip()
    if not (1 <= len(title) <= 80):
        _fail(4001, "考试名称长度需在 1-80 个字符之间")
    now = int(time.time())
    try:
        start_ts = int(body.start_ts)
        due_ts = int(body.due_ts)
        duration_min = int(body.duration_min)
    except (TypeError, ValueError, AttributeError):
        _fail(4001, "请正确填写开放时间、截止时间和限时时长")
    if duration_min < 1 or duration_min > 600:
        _fail(4001, "限时时长需在 1-600 分钟之间")
    if due_ts <= start_ts:
        _fail(4001, "截止时间必须晚于开始时间")
    if due_ts <= now:
        _fail(4001, "截止时间必须晚于当前时间")
    if start_ts < 0 or due_ts > 253402300799:
        _fail(4001, "时间戳不合法")
    question_ids = []
    for qid in getattr(body, "question_ids", None) or []:
        try:
            qid = int(qid)
        except (TypeError, ValueError):
            continue
        if qid not in question_ids:
            question_ids.append(qid)
    if not (1 <= len(question_ids) <= 100):
        _fail(4001, "考试题目数量需在 1-100 之间")

    recipients, scope, ids = resolve_targets(
        course_id, getattr(body, "target_scope", None) or "ALL",
        getattr(body, "target_ids", None) or [],
    )
    task_id = sql_db.publish_study_task(
        course_id, user["user_id"], title, due_ts, question_ids,
        recipients=recipients, kind=kind, start_ts=start_ts, duration_min=duration_min,
        target_scope=scope, target_ids=json.dumps(ids) if ids else None,
        chapter_id=getattr(body, "chapter_id", None),
    )
    if not task_id:
        _fail(4001, "请选取本课程已启用且不重复的题目")
    return {"task_id": task_id, "kind": kind}


def list_exams(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    now = int(time.time())
    for row in sql_db.exam_tasks(course_id):
        _expire_all(row["task_id"], int(row.get("question_count") or 0), now)
    rows = sql_db.exam_tasks(course_id)
    for row in rows:
        row["state"] = _task_state(row, now)
        if row.get("avg_score") is not None:
            row["avg_score"] = round(float(row["avg_score"]), 1)
    return {"exams": rows, "now": now}


def exam_detail(user: dict, course_id: int, task_id: int) -> dict:
    _manage(course_id, user)
    task = _exam_task(course_id, task_id)
    if not task:
        _fail(4009, "考试不存在或已撤回")
    now = int(time.time())
    _expire_all(task_id, int(task.get("question_count") or 0), now)
    students = sql_db.attempt_roster(task_id)
    qcount = int(task["question_count"] or 0)
    for s in students:
        if s.get("attempt_id"):
            summary = sql_db.attempt_summary(task_id, s["user_id"])
            s["answered"] = int(summary.get("answered") or 0)
            s["pending"] = int(summary.get("pending") or 0)
            if s.get("attempt_status") in ("SUBMITTED", "TIMEOUT"):
                # 实时按已判分作答重算：教师批改完主观题后成绩无需重新交卷即可更新
                graded = float(summary.get("graded_total") or 0)
                s["score"] = round(graded / qcount, 1) if qcount else 0.0
            elif s.get("score") is not None:
                s["score"] = round(float(s["score"]), 1)
        else:
            s.update(answered=0, pending=0)
    questions = sql_db.teaching_questions(course_id, task_id)
    for q in questions:
        q["options"] = _loads(q.get("options"), [])
        q["answer"] = _loads(q.get("answer"), q.get("answer"))
    submitted = sum(1 for s in students if s.get("attempt_status") in ("SUBMITTED", "TIMEOUT"))
    in_progress = sum(1 for s in students if s.get("attempt_status") == "IN_PROGRESS")
    scores = [float(s["score"]) for s in students if s.get("score") is not None]
    return {
        "task": task,
        "students": students,
        "questions": questions,
        "stats": {
            "assigned": len(students),
            "submitted": submitted,
            "in_progress": in_progress,
            "not_started": len(students) - submitted - in_progress,
            "avg_score": round(sum(scores) / len(scores), 1) if scores else None,
        },
        "now": now,
    }


# ==================== 学生端 ====================

def my_exams(user: dict) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可参加考试")
    ids = Permissions.allowed_course_ids(user)
    now = int(time.time())
    rows = sql_db.my_exams(user["user_id"], ids)
    need_expire = {r["task_id"]: int(r.get("question_count") or 0) for r in rows
                   if r.get("attempt_status") == "IN_PROGRESS"
                   and r.get("deadline_ts") is not None and int(r["deadline_ts"]) <= now}
    if need_expire:
        for tid, qcount in need_expire.items():
            _expire_all(tid, qcount, now)
        rows = sql_db.my_exams(user["user_id"], ids)
    for r in rows:
        if r.get("attempt_id") and r.get("attempt_status") in ("SUBMITTED", "TIMEOUT"):
            r["state"] = "finished"
            # 与教师端/成绩口径一致：按已判分作答实时重算（批改主观题后自动更新）
            summary = sql_db.attempt_summary(r["task_id"], user["user_id"])
            qcount = int(r.get("question_count") or 0)
            r["score"] = round(float(summary.get("graded_total") or 0) / qcount, 1) if qcount else 0.0
        else:
            r["state"] = _task_state(r, now)
            if r.get("score") is not None:
                r["score"] = round(float(r["score"]), 1)
        if r["state"] == "ongoing":
            if (r.get("attempt_status") == "IN_PROGRESS"
                    and r.get("deadline_ts") is not None):
                r["remaining_sec"] = max(0, int(r["deadline_ts"]) - now)
            else:
                r["remaining_sec"] = max(0, int(r["due_ts"]) - now)
        else:
            r["remaining_sec"] = 0
    return {"exams": rows, "now": now}


def start_exam(user: dict, course_id: int, task_id: int) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可参加考试")
    _content(course_id, user)
    task = _exam_task(course_id, task_id)
    if not task:
        _fail(4009, "考试不存在或已撤回")
    assigned = sql_db.study_tasks([course_id], user["user_id"], task_id, kinds=("EXAM", "QUIZ"))
    if not assigned:
        _fail(4003, "该考试未发布给您")
    now = int(time.time())
    start_ts = int(task.get("start_ts") or 0)
    due_ts = int(task["due_ts"])
    if now < start_ts:
        _fail(4009, "考试尚未开始")
    if now >= due_ts:
        _fail(4009, "考试已结束")

    attempt = sql_db.get_attempt(task_id, user["user_id"])
    if attempt:
        if attempt["status"] != "IN_PROGRESS":
            _fail(4009, "您已交卷，不能再次进入")
        attempt = _expire_if_needed(task, attempt, now)
        if attempt["status"] != "IN_PROGRESS":
            _fail(4009, "作答时间已结束，已自动交卷")
    else:
        duration = int(task.get("duration_min") or 0)
        deadline = min(now + duration * 60, due_ts) if duration > 0 else due_ts
        if deadline <= now:
            _fail(4009, "考试时间不足，无法开始作答")
        attempt = sql_db.create_attempt(task_id, course_id, user["user_id"], now, deadline)
        if not attempt:
            _fail(4009, "创建作答记录失败，请重试")

    rows = sql_db.teaching_questions(course_id, task_id)
    items = []
    for index, q in enumerate(rows):
        public = _public_view({**q, "course_id": course_id})
        public["number"] = index + 1
        items.append(public)
    answered_rows = sql_db._query(
        "SELECT question_id FROM t_study_task_answer WHERE task_id = ? AND user_id = ?",
        (task_id, user["user_id"]),
    )
    remaining = max(0, int(attempt["deadline_ts"]) - now)
    return {
        "attempt_id": attempt["attempt_id"],
        "task": {
            "task_id": task["task_id"],
            "course_id": course_id,
            "title": task["title"],
            "kind": task["kind"],
            "start_ts": task.get("start_ts"),
            "due_ts": task["due_ts"],
            "duration_min": task.get("duration_min"),
            "question_count": task["question_count"],
        },
        "questions": items,
        "answered_ids": [r["question_id"] for r in answered_rows],
        "remaining_sec": remaining,
        "deadline_ts": int(attempt["deadline_ts"]),
        "server_now": now,
    }


def submit_exam_answer(user: dict, course_id: int, task_id: int, question_id: int,
                       user_answer) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可参加考试")
    _content(course_id, user)
    task = _exam_task(course_id, task_id)
    if not task:
        _fail(4009, "考试不存在或已撤回")
    attempt = sql_db.get_attempt(task_id, user["user_id"])
    if not attempt:
        _fail(4009, "请先开始作答")
    if attempt["status"] != "IN_PROGRESS":
        _fail(4009, "您已交卷或作答已超时，不能继续作答")
    now = int(time.time())
    attempt = _expire_if_needed(task, attempt, now)
    if attempt["status"] != "IN_PROGRESS":
        _fail(4009, "作答时间已结束，已自动交卷")

    question = sql_db.paper_question(task_id, question_id)
    if not question or int(question["course_id"]) != int(course_id):
        _fail(2002, "题目不属于该考试")
    if not _valid_task_answer(question, user_answer):
        _fail(4001, "请按题目要求填写答案")
    result = grade(question, user_answer)
    pending = bool(result.get("pending"))
    record_id = sql_db.add_answer_record(
        user_id=user["user_id"], course_id=course_id,
        document_id=question.get("document_id"), question_id=question_id,
        user_answer=user_answer, is_correct=result["is_correct"], score=result["score"],
        grade_source="AUTO", grade_status=result.get("grade_status", "GRADED"),
        task_id=task_id, exam_attempt_id=attempt["attempt_id"],
    )
    if record_id is None:
        _fail(4009, "该题已提交或作答已超时，请刷新试卷")
    return {
        "record_id": record_id,
        "question_id": question_id,
        "course_id": course_id,
        "document_id": question.get("document_id"),
        "kp_id": question.get("kp_id"),
        "user_answer": user_answer,
        "is_correct": None if pending else result["is_correct"],
        "score": None if pending else result["score"],
        "grade_status": result.get("grade_status", "GRADED"),
        "pending": pending,
        "correct_answer": result["correct_answer"],
        "analysis": result["analysis"] or "",
        "remaining_sec": max(0, int(attempt["deadline_ts"]) - now),
    }


def finish_exam(user: dict, course_id: int, task_id: int) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可参加考试")
    _content(course_id, user)
    task = _exam_task(course_id, task_id)
    if not task:
        _fail(4009, "考试不存在或已撤回")
    attempt = sql_db.get_attempt(task_id, user["user_id"])
    if not attempt:
        _fail(4009, "尚未开始作答")
    now = int(time.time())
    if attempt["status"] == "IN_PROGRESS":
        score, summary = _finalize(task, attempt)
        status = "SUBMITTED" if now < int(attempt["deadline_ts"]) else "TIMEOUT"
        submitted_at = now if status == "SUBMITTED" else int(attempt["deadline_ts"])
        sql_db.update_attempt(attempt["attempt_id"], status, submitted_at, score)
    else:
        score, summary = _finalize(task, attempt)
        status = attempt["status"]
    return {
        "attempt_id": attempt["attempt_id"],
        "status": status,
        "score": round(float(score), 1),
        "answered": int(summary.get("answered") or 0),
        "pending": int(summary.get("pending") or 0),
        "question_count": int(task["question_count"]),
    }
