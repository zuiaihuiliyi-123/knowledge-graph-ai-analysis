"""
教师教学监测 API（对齐「教师端数据总览」增强）

- GET /api/v1/teacher/students/progress?course_id={course_id}
  查看自己课程下的学生学习进度（仅教师角色；校验课程归属，防止越权查看他人课程）。
- GET /api/v1/teacher/analytics/kp-mastery?course_id=&document_id=
  班级知识点掌握度分析（按知识点聚合全班自评 + 练习证据；口径见
  services/analytics/class_mastery.py）。
- GET /api/v1/teacher/analytics/at-risk?course_id=&level=
  学习困难学生识别与预警（规则式、可解释；口径见 services/analytics/at_risk.py）。

三个接口同一道闸门：仅教师 + `Permissions.require_course_manage`
（本课创建者 / 已通过审核的协作教师）；别的老师一律 4003，课程不存在 2001。
"""
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response

from ..core.dependencies import require_teacher
from ..core.permissions import Permissions
from ..core.response import success, error
from ..services.analytics.at_risk import VALID_LEVELS, build_at_risk
from ..services.analytics.class_mastery import class_mastery
from ..services.analytics.report_service import (
    build_teaching_report, render_csv, render_docx, render_html,
)
from ..services.teacher_service import TeacherService

router = APIRouter(prefix="/api/v1/teacher", tags=["教师教学监测"])


def _coerce_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@router.get("/students/progress")
def get_students_progress(
    course_id: str = Query(..., description="课程 ID"),
    current_user: dict = Depends(require_teacher),
):
    """查看自己课程下的学生学习进度（仅教师，权限统一走 Permissions）"""
    cid = _coerce_int(course_id)
    if cid is None:
        return error(4001, "参数错误：course_id 必须为整数")

    perm = Permissions.require_course_manage(cid, current_user)
    if not perm["ok"]:
        # 保持原有文案：教学监测是课程管理动作，非本课程教师一律拒绝
        message = ("无权限：仅该课程所属教师可查看班级学习情况"
                   if perm["code"] == 4003 else perm["message"])
        return error(perm["code"], message)

    return success(TeacherService.get_students_progress(cid))


def _manage_guard(cid: int, current_user: dict, denied_message: str):
    """学情分析接口统一闸门：非本课教师 4003、课程不存在 2001。放行返回 None。"""
    perm = Permissions.require_course_manage(cid, current_user)
    if perm["ok"]:
        return None
    message = denied_message if perm["code"] == 4003 else perm["message"]
    return error(perm["code"], message)


@router.get("/analytics/kp-mastery")
def get_class_kp_mastery(
    course_id: str = Query(..., description="课程 ID"),
    document_id: str = Query(None, description="文档 ID（可选，只统计该文档的知识点）"),
    current_user: dict = Depends(require_teacher),
):
    """班级知识点掌握度：按知识点聚合全班自评 + 练习证据（只读实时计算）。

    掌握度为 None 表示「暂无学习证据」（不是 0 分），前端显示「无数据」。
    """
    cid = _coerce_int(course_id)
    if cid is None:
        return error(4001, "参数错误：course_id 必须为整数")
    did = None
    if document_id not in (None, ""):
        did = _coerce_int(document_id)
        if did is None:
            return error(4001, "参数错误：document_id 必须为整数")
    denied = _manage_guard(cid, current_user, "无权限：仅该课程教师可查看班级知识点掌握度")
    if denied is not None:
        return denied
    return success(class_mastery(cid, did))


@router.get("/analytics/at-risk")
def get_at_risk_students(
    course_id: str = Query(..., description="课程 ID"),
    level: str = Query("all", description="筛选等级：all / high / medium / normal"),
    current_user: dict = Depends(require_teacher),
):
    """学习困难学生识别与预警：五条可解释信号 + 高/中/正常三档（只读实时计算）。"""
    cid = _coerce_int(course_id)
    if cid is None:
        return error(4001, "参数错误：course_id 必须为整数")
    wanted = (level or "all").strip().lower()
    if wanted != "all" and wanted not in VALID_LEVELS:
        return error(4001, f"参数错误：level 取值应为 all / {' / '.join(VALID_LEVELS)}")
    denied = _manage_guard(cid, current_user, "无权限：仅该课程教师可查看学习预警")
    if denied is not None:
        return denied
    return success(build_at_risk(cid, wanted))


REPORT_FORMATS = {
    "csv": ("text/csv; charset=utf-8", "csv"),
    "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
    "html": ("text/html; charset=utf-8", "html"),
}


@router.get("/analytics/report")
def get_teaching_report(
    course_id: str = Query(..., description="课程 ID"),
    format: str = Query("json", description="导出格式：json（预览）/ csv / docx / html"),
    current_user: dict = Depends(require_teacher),
):
    """教师教学分析报告：json 预览，或导出 CSV / DOCX / HTML（可打印为 PDF）。

    内容复用学情分析与学习困难预警的同一份计算（不调大模型、口径与页面一致）；
    导出文件带 `Content-Disposition: attachment`，并同时提供 ASCII 与 UTF-8 文件名。
    """
    cid = _coerce_int(course_id)
    if cid is None:
        return error(4001, "参数错误：course_id 必须为整数")
    fmt = (format or "json").strip().lower()
    if fmt not in ("json", *REPORT_FORMATS):
        return error(4001, "参数错误：format 取值应为 json / csv / docx / html")
    denied = _manage_guard(cid, current_user, "无权限：仅该课程教师可导出教学分析报告")
    if denied is not None:
        return denied

    report = build_teaching_report(cid)
    if fmt == "json":
        return success(report)

    media_type, ext = REPORT_FORMATS[fmt]
    try:
        if fmt == "csv":
            content = render_csv(report)
        elif fmt == "docx":
            content = render_docx(report)
        else:
            content = render_html(report).encode("utf-8")
    except RuntimeError as exc:
        return error(5001, str(exc))
    filename = f"教学分析报告_{cid}_{report['generated_at'].replace(':', '').replace(' ', '_')}.{ext}"
    headers = {
        "Content-Disposition": (
            f"attachment; filename=\"teaching-report-{cid}.{ext}\"; "
            f"filename*=UTF-8''{quote(filename)}"
        )
    }
    return Response(content=content, media_type=media_type, headers=headers)

