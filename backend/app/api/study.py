"""学生工作台与教师布置的课后练习。"""

import json
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..core.ai_gateway import AIRequestError
from ..core.usage import UsageLimitExceeded
from ..core.dependencies import get_current_user, require_teacher
from ..core.permissions import Permissions
from ..core.response import error, success
from ..core.sql_database import sql_db
from ..services import academic_service, coursework, learning_hub
from ..services.academic_service import AcademicError
from ..services.teaching_service import assignment_report, question_report, teaching_home
from ..services.study_service import open_task, review_question, study_home

router = APIRouter(prefix="/api/v1/study", tags=["学习工作台"])


class StudyTaskRequest(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    due_ts: int = Field(gt=0, le=253402300799)
    question_ids: list[int] = Field(min_length=1, max_length=50)
    # 教学管理扩展：发布范围（本课程全体/分组/指定学生）、补交策略与关联章节
    target_scope: str = "ALL"
    target_ids: list[int] = []
    allow_late: bool = False
    late_due_ts: int | None = None
    chapter_id: int | None = None


def student(user: dict = Depends(get_current_user)):
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="仅学生可访问学习工作台")
    return user


def course_teacher(course_id: int, user: dict = Depends(require_teacher)):
    if not Permissions.require_course_manage(course_id, user)["ok"]:
        raise HTTPException(status_code=403, detail="仅本课程教师可管理练习")
    return user


@router.get("/home")
def home(user: dict = Depends(student)):
    result = study_home(user)
    result["messages"] = learning_hub.message_feed(user, result)["messages"]
    return success(result)


@router.post("/courses/{course_id}/tasks")
def publish(course_id: int, body: StudyTaskRequest, user: dict = Depends(course_teacher)):
    if not body.title.strip() or body.due_ts <= time.time():
        return error(4001, "请填写标题并选择未来的截止时间")
    course = sql_db.get_course(course_id)
    if course and course.get("teaching_archived_at"):
        return error(4009, "课程已归档（只读），请先取消归档后再发布作业")
    if body.allow_late and body.late_due_ts is not None and body.late_due_ts <= body.due_ts:
        return error(4001, "补交截止时间必须晚于作业截止时间")
    if body.chapter_id is not None:
        chapter = sql_db.get_chapter(int(body.chapter_id))
        if not chapter or chapter["course_id"] != course_id:
            return error(4001, "所选章节不属于本课程")
    try:
        recipients, scope, ids = academic_service.resolve_targets(
            course_id, body.target_scope, body.target_ids)
    except AcademicError as exc:
        return error(exc.code, exc.message)
    task_id = sql_db.publish_study_task(
        course_id, user["user_id"], body.title.strip(), body.due_ts, body.question_ids,
        recipients=recipients, allow_late=body.allow_late, late_due_ts=body.late_due_ts,
        target_scope=scope, target_ids=json.dumps(ids) if ids else None,
        chapter_id=int(body.chapter_id) if body.chapter_id is not None else None,
    )
    if not task_id:
        return error(4001, "请选取本课程已启用且不重复的题目")
    return success({"task_id": task_id})


@router.get("/courses/{course_id}/tasks")
def published(course_id: int, user: dict = Depends(course_teacher)):
    return success(sql_db.study_tasks([course_id], None))


@router.post("/courses/{course_id}/tasks/{task_id}/withdraw")
def withdraw(course_id: int, task_id: int, user: dict = Depends(course_teacher)):
    if not sql_db.withdraw_study_task(course_id, task_id):
        return error(4009, "练习不存在或已撤回")
    return success({"withdrawn": True})


@router.get("/courses/{course_id}/tasks/{task_id}")
def remaining(course_id: int, task_id: int, user: dict = Depends(student)):
    if not Permissions.require_course_content(course_id, user)["ok"]:
        return error(4003, "无权查看本课程练习")
    data = open_task(user["user_id"], course_id, task_id)
    return success(data) if data else error(4009, "练习已结束或题目已变动，请刷新工作台")


@router.get("/courses/{course_id}/reviews/{question_id}")
def review(course_id: int, question_id: int, user: dict = Depends(student)):
    if not Permissions.require_course_content(course_id, user)["ok"]:
        return error(4003, "无权查看本课程练习")
    item = review_question(course_id, question_id)
    return success(item) if item else error(2002, "题目已停用或不存在")


@router.get("/teaching")
def teaching(user: dict = Depends(require_teacher)):
    result = teaching_home(user)
    result["messages"] = learning_hub.message_feed(user, result)["messages"]
    return success(result)


@router.get("/courses/{course_id}/tasks/{task_id}/report")
def report(course_id: int, task_id: int, user: dict = Depends(course_teacher)):
    data = assignment_report(course_id, task_id)
    return success(data) if data else error(4009, "作业不存在或已撤回")


@router.get("/courses/{course_id}/tasks/{task_id}/questions/{question_id}")
def responses(course_id: int, task_id: int, question_id: int, user: dict = Depends(course_teacher)):
    data = question_report(course_id, task_id, question_id)
    return success(data) if data else error(4009, "题目不属于该作业或作业已撤回")


class ExtensionRequest(BaseModel):
    due_ts: int = Field(gt=0, le=253402300799)


@router.post("/courses/{course_id}/tasks/{task_id}/extend")
def extend(course_id: int, task_id: int, body: ExtensionRequest, user: dict = Depends(course_teacher)):
    course = sql_db.get_course(course_id)
    if course and course.get("teaching_archived_at"):
        return error(4009, "课程已归档（只读），请先取消归档")
    if body.due_ts <= time.time() or not sql_db.extend_study_task(course_id, task_id, body.due_ts):
        return error(4009, "请选择晚于原截止时间和当前时间的新期限，并确认作业仍有效")
    return success({"due_ts": body.due_ts})


class Plan(BaseModel):
    term: str = Field(min_length=1, max_length=50)
    weights: dict[str, int]


class ReturnRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class PracticePlan(BaseModel):
    due_ts: int = Field(gt=0, le=253402300799)
    question_ids: list[int]
    recipients: list[int]


@router.get("/courses/{course_id}/gradebook")
def book(course_id: int, term: str = "", user: dict = Depends(course_teacher)):
    return success(coursework.gradebook(course_id, term.strip()))


@router.post("/courses/{course_id}/gradebook")
def save_plan(course_id: int, body: Plan, user: dict = Depends(course_teacher)):
    if not body.term.strip():
        return error(4001, "请输入学期")
    try:
        return success(coursework.gradebook(course_id, body.term.strip(), body.weights))
    except ValueError as e:
        return error(4001, str(e))


@router.post("/courses/{course_id}/tasks/{task_id}/remind")
def notify(course_id: int, task_id: int, user: dict = Depends(course_teacher)):
    return success({"count": coursework.remind(course_id, task_id)})


@router.post("/tasks/{task_id}/read")
def read_notice(task_id: int, user: dict = Depends(student)):
    sql_db._execute("UPDATE t_task_student SET seen=1 WHERE task_id=? AND user_id=?", (task_id, user["user_id"]))
    return success({})


@router.get("/courses/{course_id}/tasks/{task_id}/history")
def history(course_id: int, task_id: int, user: dict = Depends(course_teacher)):
    return success(coursework.history(course_id, task_id))


@router.post("/courses/{course_id}/tasks/{task_id}/return/{record_id}")
def send_back(course_id: int, task_id: int, record_id: int, body: ReturnRequest, user: dict = Depends(course_teacher)):
    if body.reason.strip() and coursework.send_back(
        course_id, task_id, record_id, user["user_id"], body.reason.strip()
    ):
        return success({})
    return error(4009, "请核对订正要求与作答状态，已截止请先延期")


@router.get("/courses/{course_id}/tasks/{task_id}/practice/{qid}")
def preview(course_id: int, task_id: int, qid: int, user: dict = Depends(course_teacher)):
    items, users = coursework.targeted(course_id, task_id, qid)
    return success({"items": items, "recipients": sorted(users)})


@router.post("/courses/{course_id}/tasks/{task_id}/practice/{qid}")
def assign(course_id: int, task_id: int, qid: int, body: PracticePlan, user: dict = Depends(course_teacher)):
    items, users = coursework.targeted(course_id, task_id, qid)
    tasks = sql_db.study_tasks([course_id], None, task_id)
    if (
        not tasks
        or not users
        or not items
        or body.due_ts <= time.time()
        or sorted(users) != body.recipients
        or [i["question_id"] for i in items] != body.question_ids
    ):
        return error(4009, "请检查截止时间，重新预览补练名单和题目")
    tid = sql_db.publish_study_task(
        course_id, user["user_id"], ("针对性补练 · " + tasks[0]["title"])[:80], body.due_ts, body.question_ids, users
    )
    return success({"task_id": tid}) if tid else error(4009, "题库已变化，请刷新")


@router.post("/courses/{course_id}/tasks/{task_id}/suggest/{qid}/{rid}")
def ai_suggestion(course_id: int, task_id: int, qid: int, rid: int, user: dict = Depends(course_teacher)):
    data = question_report(course_id, task_id, qid)
    record = (
        next((r for r in data["records"] if r["record_id"] == rid and r["grade_status"] == "PENDING"), None)
        if data
        else None
    )
    if not record:
        return error(4009, "该题暂无待批记录")
    try:
        return success(coursework.suggest({**data["question"], "course_id": course_id}, record["user_answer"], user))
    except (AIRequestError, UsageLimitExceeded):
        raise
    except Exception:
        return error(5001, "AI 建议暂不可用，请检查模型配置或继续人工批改")


class Announcement(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=4000)


class ReadRequest(BaseModel):
    keys: list[str] = Field(min_length=1, max_length=500)


def participant(user: dict = Depends(get_current_user)):
    if user["role"] not in ("teacher", "student"):
        raise HTTPException(403, "请使用教师或学生账号")
    return user


@router.get("/messages")
def messages(user: dict = Depends(participant)):
    return success(learning_hub.message_feed(user))


@router.post("/messages/read")
def mark_read(body: ReadRequest, user: dict = Depends(participant)):
    learning_hub.read_messages(user, set(body.keys))
    return success(True)


@router.post("/courses/{course_id}/announcements")
def announce(course_id: int, body: Announcement, user: dict = Depends(course_teacher)):
    if not body.title.strip() or not body.content.strip():
        return error(4001, "请填写公告标题和正文")
    aid = sql_db._execute("""INSERT INTO t_announcement(course_id,author_id,title,content,created_ts)
                          VALUES(?,?,?,?,?)""",
                          (course_id, user["user_id"], body.title.strip(), body.content.strip(), int(time.time())))
    return success({"announcement_id": aid})


@router.post("/courses/{course_id}/announcements/{aid}/withdraw")
def withdraw_announcement(course_id: int, aid: int, user: dict = Depends(course_teacher)):
    with sql_db._connect() as conn:
        changed = conn.execute("""UPDATE t_announcement SET withdrawn=1
            WHERE course_id=? AND announcement_id=? AND withdrawn=0""", (course_id, aid)).rowcount
    return success(True) if changed else error(4009, "公告不存在或已撤回")


def edge_provider():
    return learning_hub.prerequisite_edges


@router.get("/courses/{course_id}/mastery")
def mastery(course_id: int, goal: str = "", user: dict = Depends(student), provider=Depends(edge_provider)):
    if course_id not in Permissions.allowed_course_ids(user):
        raise HTTPException(403, "不可访问此课程")
    return success(learning_hub.profile(user["user_id"], course_id, goal, provider(course_id)))
