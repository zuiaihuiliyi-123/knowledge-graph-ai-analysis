"""教学管理与教务业务 API（成员 C）。

路由前缀 `/api/v1/academic`，覆盖：
- 学期管理与课程归档（term / archive）
- 班级、分班与学生名单（含 Excel 导入导出）
- 学生分组（作业按班级/分组发布）
- 课程章节与教学进度
- 教学资源（文件上传 / 外链）
- 学生请假、补交策略与特殊截止时间
- 在线考试与限时测验（exam_service）
- 题库 Excel 批量导入、试卷组卷
- 课堂签到与课堂互动

权限：全部复用 core/permissions（manage = 课程创建者/协作教师；content = 已通过成员）。
"""

from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from ..core.dependencies import get_current_user, require_teacher
from ..core.response import error, success
from ..services import academic_service as svc
from ..services import exam_service as exams

router = APIRouter(prefix="/api/v1/academic", tags=["教学管理与教务"])


def _handle(fn, *args, **kwargs):
    try:
        return success(fn(*args, **kwargs))
    except svc.AcademicError as exc:
        return error(exc.code, exc.message)


def _xlsx(data: bytes, filename: str) -> Response:
    return Response(
        content=data,
        media_type=svc.XLSX_MIME,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


# ==================== 请求模型 ====================

class TermCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    start_date: str | None = None
    end_date: str | None = None


class TermUpdate(BaseModel):
    name: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class CourseTerm(BaseModel):
    term_id: int | None = None


class ClassCreate(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    description: str | None = None


class ClassUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class UserIds(BaseModel):
    user_ids: list[int] = []


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    user_ids: list[int] = []


class GroupUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=30)


class ChapterCreate(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    description: str | None = None
    planned_date: str | None = None
    sort_no: int | None = None


class ChapterUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    status: str | None = None
    progress: int | None = None
    planned_date: str | None = None


class Reorder(BaseModel):
    chapter_ids: list[int]


class LatePolicy(BaseModel):
    allow_late: bool = False
    late_due_ts: int | None = None


class TaskDeadlines(BaseModel):
    user_ids: list[int]
    due_ts: int | None = None


class LeaveCreate(BaseModel):
    reason: str = Field(min_length=1, max_length=300)
    requested_due_ts: int | None = None


class LeaveReview(BaseModel):
    approve: bool
    due_ts: int | None = None
    note: str | None = None


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    kind: str = "EXAM"
    start_ts: int
    due_ts: int
    duration_min: int
    question_ids: list[int]
    target_scope: str = "ALL"
    target_ids: list[int] = []
    chapter_id: int | None = None


class ExamAnswer(BaseModel):
    question_id: int
    user_answer: object = None


class PaperGen(BaseModel):
    total: int
    type_counts: dict[str, int] | None = None
    difficulty_min: int | None = None
    difficulty_max: int | None = None
    kp_ids: list[str] = []
    seed: int | None = None


class ResourceLink(BaseModel):
    title: str = Field(min_length=1, max_length=100)
    url: str
    category: str | None = None
    chapter_id: int | None = None
    description: str | None = None


class AttendanceCreate(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    duration_min: int | None = None


class AttendanceMark(BaseModel):
    user_id: int
    status: str
    note: str | None = None


class AttendanceSign(BaseModel):
    session_id: int | None = None
    code: str | None = None


class InteractionCreate(BaseModel):
    kind: str = "POLL"
    title: str = Field(min_length=1, max_length=200)
    options: list[str] = []


class InteractionRespond(BaseModel):
    answer: object = None


# ==================== 学期管理与课程归档 ====================

@router.get("/terms")
def list_terms(user: dict = Depends(require_teacher)):
    return _handle(svc.list_terms, user)


@router.post("/terms")
def create_term(body: TermCreate, user: dict = Depends(require_teacher)):
    return _handle(svc.create_term, user, body)


@router.put("/terms/{term_id}")
def update_term(term_id: int, body: TermUpdate, user: dict = Depends(require_teacher)):
    return _handle(svc.update_term, user, term_id, body)


@router.post("/terms/{term_id}/current")
def set_current_term(term_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.set_current_term, user, term_id)


@router.delete("/terms/{term_id}")
def delete_term(term_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.delete_term, user, term_id)


@router.put("/courses/{course_id}/term")
def set_course_term(course_id: int, body: CourseTerm, user: dict = Depends(require_teacher)):
    return _handle(svc.set_course_term, user, course_id, body.term_id)


@router.post("/courses/{course_id}/archive")
def archive_course(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.archive_course, user, course_id)


@router.post("/courses/{course_id}/unarchive")
def unarchive_course(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.unarchive_course, user, course_id)


@router.get("/courses/{course_id}/overview")
def course_overview(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.course_overview, user, course_id)


# ==================== 班级 / 名单 / 分班 ====================

@router.get("/courses/{course_id}/classes")
def list_classes(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.list_classes, user, course_id)


@router.post("/courses/{course_id}/classes")
def create_class(course_id: int, body: ClassCreate, user: dict = Depends(require_teacher)):
    return _handle(svc.create_class, user, course_id, body)


@router.put("/classes/{class_id}")
def update_class(class_id: int, body: ClassUpdate, user: dict = Depends(require_teacher)):
    return _handle(svc.update_class, user, class_id, body)


@router.delete("/classes/{class_id}")
def delete_class(class_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.delete_class, user, class_id)


@router.post("/classes/{class_id}/members")
def assign_class_members(class_id: int, body: UserIds, user: dict = Depends(require_teacher)):
    return _handle(svc.assign_class_members, user, class_id, body.user_ids)


@router.delete("/classes/{class_id}/members/{user_id}")
def remove_class_member(class_id: int, user_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.remove_class_member, user, class_id, user_id)


@router.get("/courses/{course_id}/roster")
def roster(course_id: int, keyword: str = Query(None), class_id: int = Query(None),
           unassigned: bool = Query(False), user: dict = Depends(require_teacher)):
    return _handle(svc.roster, user, course_id, keyword, class_id, unassigned)


@router.get("/courses/{course_id}/roster/template")
def roster_template(user: dict = Depends(require_teacher)):
    return _xlsx(svc.roster_template(), "学生名单导入模板.xlsx")


@router.get("/courses/{course_id}/roster/export")
def export_roster(course_id: int, user: dict = Depends(require_teacher)):
    try:
        data = svc.export_roster(user, course_id)
    except svc.AcademicError as exc:
        return error(exc.code, exc.message)
    return _xlsx(data, "课程学生名单.xlsx")


@router.post("/courses/{course_id}/roster/import")
def import_roster(course_id: int, file: UploadFile = File(...),
                  user: dict = Depends(require_teacher)):
    return _handle(svc.import_roster, user, course_id, file.file.read())


# ==================== 学生分组 ====================

@router.get("/courses/{course_id}/groups")
def list_groups(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.list_groups, user, course_id)


@router.post("/courses/{course_id}/groups")
def create_group(course_id: int, body: GroupCreate, user: dict = Depends(require_teacher)):
    return _handle(svc.create_group, user, course_id, body)


@router.put("/groups/{group_id}")
def update_group(group_id: int, body: GroupUpdate, user: dict = Depends(require_teacher)):
    return _handle(svc.update_group, user, group_id, body)


@router.delete("/groups/{group_id}")
def delete_group(group_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.delete_group, user, group_id)


@router.put("/groups/{group_id}/members")
def set_group_members(group_id: int, body: UserIds, user: dict = Depends(require_teacher)):
    return _handle(svc.set_group_members, user, group_id, body.user_ids)


# ==================== 课程章节与教学进度 ====================

@router.get("/courses/{course_id}/chapters")
def list_chapters(course_id: int, user: dict = Depends(get_current_user)):
    return _handle(svc.list_chapters, user, course_id)


@router.post("/courses/{course_id}/chapters")
def create_chapter(course_id: int, body: ChapterCreate, user: dict = Depends(require_teacher)):
    return _handle(svc.create_chapter, user, course_id, body)


@router.put("/chapters/{chapter_id}")
def update_chapter(chapter_id: int, body: ChapterUpdate, user: dict = Depends(require_teacher)):
    return _handle(svc.update_chapter, user, chapter_id, body)


@router.delete("/chapters/{chapter_id}")
def delete_chapter(chapter_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.delete_chapter, user, chapter_id)


@router.post("/courses/{course_id}/chapters/reorder")
def reorder_chapters(course_id: int, body: Reorder, user: dict = Depends(require_teacher)):
    return _handle(svc.reorder_chapters, user, course_id, body.chapter_ids)


# ==================== 请假 / 补交 / 特殊截止时间 ====================

@router.post("/courses/{course_id}/tasks/{task_id}/late-policy")
def set_late_policy(course_id: int, task_id: int, body: LatePolicy,
                    user: dict = Depends(require_teacher)):
    return _handle(svc.set_late_policy, user, course_id, task_id, body.allow_late, body.late_due_ts)


@router.post("/courses/{course_id}/tasks/{task_id}/deadlines")
def set_task_deadlines(course_id: int, task_id: int, body: TaskDeadlines,
                       user: dict = Depends(require_teacher)):
    return _handle(svc.set_task_deadlines, user, course_id, task_id, body.user_ids, body.due_ts)


@router.post("/courses/{course_id}/tasks/{task_id}/leave")
def apply_leave(course_id: int, task_id: int, body: LeaveCreate,
                user: dict = Depends(get_current_user)):
    return _handle(svc.apply_leave, user, course_id, task_id, body.reason, body.requested_due_ts)


@router.get("/courses/{course_id}/leaves")
def list_leaves(course_id: int, task_id: int = Query(None), status: str = Query(None),
                user: dict = Depends(require_teacher)):
    return _handle(svc.list_leaves, user, course_id, task_id, status)


@router.get("/my-leaves")
def my_leaves(course_id: int = Query(None), user: dict = Depends(get_current_user)):
    return _handle(svc.my_leaves, user, course_id)


@router.post("/leaves/{leave_id}/review")
def review_leave(leave_id: int, body: LeaveReview, user: dict = Depends(require_teacher)):
    return _handle(svc.review_leave, user, leave_id, body.approve, body.due_ts, body.note)


# ==================== 在线考试与限时测验 ====================

@router.post("/courses/{course_id}/exams")
def publish_exam(course_id: int, body: ExamCreate, user: dict = Depends(require_teacher)):
    return _handle(exams.publish_exam, user, course_id, body)


@router.get("/courses/{course_id}/exams")
def list_exams(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(exams.list_exams, user, course_id)


@router.get("/courses/{course_id}/exams/{task_id}")
def exam_detail(course_id: int, task_id: int, user: dict = Depends(require_teacher)):
    return _handle(exams.exam_detail, user, course_id, task_id)


@router.get("/my-exams")
def my_exams(user: dict = Depends(get_current_user)):
    return _handle(exams.my_exams, user)


@router.post("/courses/{course_id}/exams/{task_id}/start")
def start_exam(course_id: int, task_id: int, user: dict = Depends(get_current_user)):
    return _handle(exams.start_exam, user, course_id, task_id)


@router.post("/courses/{course_id}/exams/{task_id}/submit")
def submit_exam_answer(course_id: int, task_id: int, body: ExamAnswer,
                       user: dict = Depends(get_current_user)):
    return _handle(exams.submit_exam_answer, user, course_id, task_id,
                   body.question_id, body.user_answer)


@router.post("/courses/{course_id}/exams/{task_id}/finish")
def finish_exam(course_id: int, task_id: int, user: dict = Depends(get_current_user)):
    return _handle(exams.finish_exam, user, course_id, task_id)


# ==================== 试卷组卷 / 题库批量导入 ====================

@router.post("/courses/{course_id}/papers/generate")
def generate_paper(course_id: int, body: PaperGen, user: dict = Depends(require_teacher)):
    return _handle(svc.generate_paper, user, course_id, body)


@router.get("/courses/{course_id}/questions/template")
def question_template(user: dict = Depends(require_teacher)):
    return _xlsx(svc.question_template(), "题库批量导入模板.xlsx")


@router.post("/courses/{course_id}/questions/import")
def import_questions(course_id: int, file: UploadFile = File(...),
                     activate: bool = Form(True), user: dict = Depends(require_teacher)):
    return _handle(svc.import_questions, user, course_id, file.filename, file.file.read(), activate)


# ==================== 教学资源 ====================

@router.get("/courses/{course_id}/resources")
def list_resources(course_id: int, chapter_id: int = Query(None),
                   user: dict = Depends(get_current_user)):
    return _handle(svc.list_resources, user, course_id, chapter_id)


@router.post("/courses/{course_id}/resources/link")
def create_link_resource(course_id: int, body: ResourceLink,
                         user: dict = Depends(require_teacher)):
    return _handle(svc.create_link_resource, user, course_id, body)


@router.post("/courses/{course_id}/resources/upload")
def upload_resource(course_id: int, file: UploadFile = File(...),
                    title: str = Form(None), category: str = Form(None),
                    chapter_id: str = Form(None), description: str = Form(None),
                    user: dict = Depends(require_teacher)):
    return _handle(svc.upload_resource, user, course_id, file.filename, file.file.read(),
                   title, category, chapter_id, description)


@router.delete("/resources/{resource_id}")
def delete_resource(resource_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.delete_resource, user, resource_id)


@router.get("/resources/{resource_id}/download")
def download_resource(resource_id: int, user: dict = Depends(get_current_user)):
    try:
        path, name = svc.download_resource(user, resource_id)
    except svc.AcademicError as exc:
        return error(exc.code, exc.message)
    return FileResponse(path, filename=name)


# ==================== 课堂签到 ====================

@router.post("/courses/{course_id}/attendance")
def create_attendance(course_id: int, body: AttendanceCreate,
                      user: dict = Depends(require_teacher)):
    return _handle(svc.create_attendance, user, course_id, body.title, body.duration_min)


@router.get("/courses/{course_id}/attendance")
def list_attendance(course_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.list_attendance, user, course_id)


@router.get("/attendance/{session_id}")
def attendance_detail(session_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.attendance_detail, user, session_id)


@router.post("/attendance/{session_id}/close")
def close_attendance(session_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.close_attendance, user, session_id)


@router.post("/attendance/{session_id}/mark")
def mark_attendance(session_id: int, body: AttendanceMark,
                    user: dict = Depends(require_teacher)):
    return _handle(svc.mark_attendance, user, session_id, body.user_id, body.status, body.note)


@router.post("/attendance/sign")
def sign_attendance(body: AttendanceSign, user: dict = Depends(get_current_user)):
    return _handle(svc.sign_attendance, user, body.session_id, body.code)


@router.get("/my-attendance")
def my_attendance(user: dict = Depends(get_current_user)):
    return _handle(svc.my_attendance, user)


# ==================== 课堂互动 ====================

@router.post("/courses/{course_id}/interactions")
def create_interaction(course_id: int, body: InteractionCreate,
                       user: dict = Depends(require_teacher)):
    return _handle(svc.create_interaction, user, course_id, body.kind, body.title, body.options)


@router.get("/courses/{course_id}/interactions")
def list_interactions(course_id: int, user: dict = Depends(get_current_user)):
    return _handle(svc.list_interactions, user, course_id)


@router.post("/interactions/{interaction_id}/respond")
def respond_interaction(interaction_id: int, body: InteractionRespond,
                        user: dict = Depends(get_current_user)):
    return _handle(svc.respond_interaction, user, interaction_id, body.answer)


@router.post("/interactions/{interaction_id}/close")
def close_interaction(interaction_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.close_interaction, user, interaction_id)


@router.get("/interactions/{interaction_id}/results")
def interaction_results(interaction_id: int, user: dict = Depends(require_teacher)):
    return _handle(svc.interaction_results, user, interaction_id)
