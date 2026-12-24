"""
学习记录 API（对齐规划文档 6.6 学习记录持久化）

mark：标记知识点掌握状态（学生点击"掌握"按钮 / 图谱节点勾选）
progress：查询学生在某课程下的学习进度（已掌握知识点 + 总进度百分比）
"""
from fastapi import APIRouter, Depends

from ..core.dependencies import get_current_user
from ..core.permissions import Permissions
from ..core.response import success, error
from ..services.analytics.student_trend import build_student_trend, weekly_report
from ..services.learning_service import LearningService
from ..schemas.learning import MarkRequest

router = APIRouter(prefix="/api/v1/learning", tags=["学习记录"])


def _reply(result: dict) -> dict:
    """把 service 的统一结果信封转换为接口响应。"""
    if result["ok"]:
        return success(result["data"], result.get("message", "success"))
    return error(result["code"], result["message"])


@router.post("/mark")
def mark_knowledge(request: MarkRequest, current_user: dict = Depends(get_current_user)):
    """标记/更新知识点掌握状态（默认 MASTERED 表示已掌握；需为课程成员）"""
    return _reply(LearningService.mark(
        current_user, request.course_id, request.document_id, request.kp_id,
        request.status, request.mastery_level))


@router.delete("/mark")
def unmark_knowledge(course_id: str, document_id: str, kp_id: str,
                           current_user: dict = Depends(get_current_user)):
    """取消知识点掌握标记（删除对应学习记录）。

    两条刻意保持的口径（与 POST /mark 对齐，也与 DELETE /favorites 对齐）：

    - **不校验课程成员身份**：退出/被移除课程后，学生仍须能清理自己的记录；
    - **幂等**：记录本来就不存在时返回 `deleted=0` 而不是报错——重复点击「取消掌握」
      不该弹红条（POST 是 upsert，二者合起来才是「设置/取消」的完整语义）。

    但参数校验必须和 POST 一致：`kp_id` 为空串/空白时直接 4001。
    以前这里会把空串一路带进 SQL（`WHERE kp_id = ''`），删掉 0 行却返回 success，
    调用方看不出「什么都没发生」。
    """
    return _reply(LearningService.unmark(
        current_user["user_id"], course_id, document_id, kp_id))


@router.get("/progress")
def get_progress(course_id: str = None, document_id: str = None,
                       current_user: dict = Depends(get_current_user)):
    """查询学生学习进度；指定 course_id + document_id 返回该文档进度，否则返回全部学习记录（按课程分组）。

    课程中心改造：指定课程时校验成员身份；「全部学习记录」分支保持原样——
    那是学生自己的历史数据，退出课程后学习总览仍要能展示。
    """
    return _reply(LearningService.progress(current_user, course_id, document_id))


def _coerce_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _personal_course_guard(course_id, current_user: dict):
    """个人趋势/周报的课程参数：可省略；给了就必须是本人可访问的课程。返回 (cid, error)。"""
    if course_id in (None, ""):
        return None, None
    cid = _coerce_int(course_id)
    if cid is None:
        return None, error(4001, "参数错误：course_id 必须为整数")
    perm = Permissions.require_course_content(cid, current_user)
    if not perm["ok"]:
        return None, error(perm["code"], perm["message"])
    return cid, None


@router.get("/trends")
def get_learning_trends(course_id: str = None, weeks: int = 8,
                        current_user: dict = Depends(get_current_user)):
    """个人学习趋势：近 N 周（默认 8）新增掌握 / 作答 / 正确率 / 活跃天数（只读本人数据）。"""
    cid, denied = _personal_course_guard(course_id, current_user)
    if denied is not None:
        return denied
    return success(build_student_trend(current_user["user_id"], cid, weeks))


@router.get("/weekly-report")
def get_weekly_report(course_id: str = None, week: str = None,
                      current_user: dict = Depends(get_current_user)):
    """个人学习周报：缺省为最近一周；可指定近 8 周内的 YYYY-Www（如 2026-W52）。"""
    cid, denied = _personal_course_guard(course_id, current_user)
    if denied is not None:
        return denied
    data = weekly_report(current_user["user_id"], cid, (week or "").strip() or None)
    if data is None:
        return error(4001, "参数错误：week 应为 YYYY-Www（如 2026-W52），且需在最近 8 周内")
    return success(data)
