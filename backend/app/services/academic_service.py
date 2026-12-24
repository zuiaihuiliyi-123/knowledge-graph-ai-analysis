"""教学管理与教务业务（成员 C）。

覆盖：学期管理与课程归档、班级/分班/学生名单（Excel 导入导出）、学生分组、
课程章节与教学进度、教学资源、学生请假/补交/特殊截止时间、题库 Excel 导入、
试卷组卷、课堂签到、课堂互动。

约定：业务失败统一抛 `AcademicError(code, message)`，由 `api/academic.py` 包装为
`error(code, message)`；权限判定统一复用 `core/permissions.Permissions`。
"""

import io
import json
import os
import random
import re
import secrets
import time
import uuid

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

from ..core.config import settings
from ..core.permissions import Permissions
from ..core.security import hash_password
from ..core.sql_database import sql_db
from .question_service import TYPE_LABELS, _normalize_text, validate_question_payload

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_RESOURCE_BYTES = 50 * 1024 * 1024


class AcademicError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _fail(code: int, message: str):
    raise AcademicError(code, message)


# ---------- 权限 / 基础校验 ----------

def _manage(course_id: int, user: dict) -> dict:
    perm = Permissions.require_course_manage(course_id, user)
    if not perm["ok"]:
        _fail(perm["code"], perm["message"])
    return perm["data"]


def _content(course_id: int, user: dict) -> dict:
    perm = Permissions.require_course_content(course_id, user)
    if not perm["ok"]:
        _fail(perm["code"], perm["message"])
    return perm["data"]


def _active(course: dict):
    if course.get("teaching_archived_at"):
        _fail(4009, "课程已归档（只读），如需操作请先取消归档")


def _tenant(user: dict):
    tid = user.get("tenant_id")
    if tid is None:
        _fail(4003, "仅校内教师账号可进行学期管理")
    return tid


def _int_list(values) -> list[int]:
    result = []
    for v in values or []:
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n not in result:
            result.append(n)
    return result


# ==================== 学期管理与课程归档 ====================

def list_terms(user: dict) -> dict:
    terms = sql_db.list_terms(_tenant(user))
    for t in terms:
        t["is_current"] = bool(t["is_current"])
    return {"terms": terms}


def create_term(user: dict, body) -> dict:
    tid = _tenant(user)
    name = (body.name or "").strip()
    if not (1 <= len(name) <= 50):
        _fail(4001, "学期名称长度需在 1-50 个字符之间")
    if sql_db.get_term_by_name(tid, name):
        _fail(4009, f"学期「{name}」已存在")
    term_id = sql_db.create_term(tid, name, (body.start_date or "").strip() or None,
                                 (body.end_date or "").strip() or None, user["user_id"])
    return {"term_id": term_id}


def update_term(user: dict, term_id: int, body) -> dict:
    term = sql_db.get_term(term_id)
    if not term or term["tenant_id"] != _tenant(user):
        _fail(2002, "学期不存在")
    fields = {}
    if getattr(body, "name", None) is not None:
        name = body.name.strip()
        if not (1 <= len(name) <= 50):
            _fail(4001, "学期名称长度需在 1-50 个字符之间")
        dup = sql_db.get_term_by_name(term["tenant_id"], name)
        if dup and dup["term_id"] != term_id:
            _fail(4009, f"学期「{name}」已存在")
        fields["name"] = name
    for key in ("start_date", "end_date"):
        if getattr(body, key, None) is not None:
            fields[key] = getattr(body, key).strip() or None
    sql_db.update_term(term_id, **fields)
    return {"term_id": term_id}


def set_current_term(user: dict, term_id: int) -> dict:
    term = sql_db.get_term(term_id)
    if not term or term["tenant_id"] != _tenant(user):
        _fail(2002, "学期不存在")
    sql_db.set_current_term(term["tenant_id"], term_id)
    return {"term_id": term_id, "is_current": True}


def delete_term(user: dict, term_id: int) -> dict:
    term = sql_db.get_term(term_id)
    if not term or term["tenant_id"] != _tenant(user):
        _fail(2002, "学期不存在")
    count = sql_db.count_term_courses(term_id)
    if count:
        _fail(4009, f"该学期下仍有 {count} 门课程，请先调整课程所属学期后再删除")
    sql_db.delete_term(term_id)
    return {"deleted": True}


def set_course_term(user: dict, course_id: int, term_id) -> dict:
    perm = _manage(course_id, user)
    course = perm["course"]
    if term_id is not None:
        term = sql_db.get_term(int(term_id))
        if not term or term["tenant_id"] != course.get("tenant_id"):
            _fail(2002, "学期不存在或不属于当前学校")
    sql_db.set_course_term(course_id, int(term_id) if term_id is not None else None)
    return {"course_id": course_id, "term_id": term_id}


def archive_course(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    sql_db.set_course_teaching_archive(course_id, user["user_id"], True)
    return {"course_id": course_id, "archived": True}


def unarchive_course(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    sql_db.set_course_teaching_archive(course_id, user["user_id"], False)
    return {"course_id": course_id, "archived": False}


def course_overview(user: dict, course_id: int) -> dict:
    perm = _manage(course_id, user)
    course = perm["course"]
    term = sql_db.get_term(course["term_id"]) if course.get("term_id") else None
    archive_at = course.get("teaching_archived_at")
    exams = sql_db.exam_tasks(course_id)
    resources = sql_db.list_resources(course_id)
    return {
        "course": {
            "course_id": course_id,
            "course_name": course.get("course_name"),
            "term_id": course.get("term_id"),
            "teaching_archived_at": archive_at,
        },
        "term": term,
        "archived": bool(archive_at),
        "counts": {
            "students": len(sql_db.roster_user_ids(course_id)),
            "classes": len(sql_db.list_classes(course_id)),
            "groups": len(sql_db.list_groups(course_id)),
            "chapters": len(sql_db.list_chapters(course_id)),
            "resources": len(resources),
            "exams": len(exams),
        },
    }


# ==================== 班级 / 名单 / 分班 ====================

def list_classes(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    return {"classes": sql_db.list_classes(course_id)}


def _class_guard(user: dict, class_id: int):
    row = sql_db.get_class(class_id)
    if not row:
        _fail(2002, "班级不存在")
    perm = _manage(row["course_id"], user)
    _active(perm["course"])
    return row


def create_class(user: dict, course_id: int, body) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    name = (body.name or "").strip()
    if not (1 <= len(name) <= 30):
        _fail(4001, "班级名称长度需在 1-30 个字符之间")
    if sql_db.get_class_by_name(course_id, name):
        _fail(4009, f"班级「{name}」已存在")
    class_id = sql_db.create_class(course_id, name, (body.description or "").strip() or None)
    return {"class_id": class_id}


def update_class(user: dict, class_id: int, body) -> dict:
    row = _class_guard(user, class_id)
    fields = {}
    if getattr(body, "name", None) is not None:
        name = body.name.strip()
        if not (1 <= len(name) <= 30):
            _fail(4001, "班级名称长度需在 1-30 个字符之间")
        dup = sql_db.get_class_by_name(row["course_id"], name)
        if dup and dup["class_id"] != class_id:
            _fail(4009, f"班级「{name}」已存在")
        fields["name"] = name
    if getattr(body, "description", None) is not None:
        fields["description"] = body.description.strip() or None
    sql_db.update_class(class_id, **fields)
    return {"class_id": class_id}


def delete_class(user: dict, class_id: int) -> dict:
    _class_guard(user, class_id)
    sql_db.delete_class(class_id)
    return {"deleted": True}


def assign_class_members(user: dict, class_id: int, user_ids: list) -> dict:
    row = _class_guard(user, class_id)
    ids = _int_list(user_ids)
    if not ids:
        _fail(4001, "请选择要分班的学生")
    roster = sql_db.roster_user_ids(row["course_id"])
    invalid = [uid for uid in ids if uid not in roster]
    if invalid:
        _fail(4001, "所选学生不在本课程的已通过名单中")
    count = sql_db.assign_class_members(class_id, row["course_id"], ids)
    return {"assigned": count}


def remove_class_member(user: dict, class_id: int, user_id: int) -> dict:
    _class_guard(user, class_id)
    removed = sql_db.remove_class_member(class_id, user_id)
    return {"removed": bool(removed)}


def roster(user: dict, course_id: int, keyword: str = None, class_id=None,
           unassigned: bool = False) -> dict:
    _manage(course_id, user)
    return {"students": sql_db.list_roster(course_id, keyword=keyword, class_id=class_id,
                                            unassigned=unassigned)}


# ---------- 学生名单 Excel 导入 / 导出 ----------

_ROSTER_HEADERS = ("学号", "姓名", "用户名（可选）", "班级（可选）", "邮箱（可选）")

_ROSTER_HEADER_MAP = {
    "学号": "student_no", "student_no": "student_no", "studentno": "student_no",
    "姓名": "name", "name": "name", "真实姓名": "name",
    "用户名": "username", "username": "username", "账号": "username", "登录名": "username",
    "班级": "class_name", "班级名称": "class_name", "class_name": "class_name", "classname": "class_name",
    "邮箱": "email", "email": "email", "e-mail": "email",
}


def _norm_header(value) -> str:
    text = re.sub(r"[（(].*?[)）]", "", str(value or ""))
    return re.sub(r"[\s*]", "", text).lower()


def _cell_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _xlsx_bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _workbook(headers: tuple, rows: list, instructions: list = None) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "名单" if headers == _ROSTER_HEADERS else "数据"
    bold = Font(bold=True)
    fill = PatternFill("solid", fgColor="EAF1FB")
    for col, title in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=title)
        cell.font = bold
        cell.fill = fill
        cell.alignment = Alignment(horizontal="center")
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = max(14, len(title) * 2 + 4)
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            ws.cell(row=r, column=c, value=value)
    if instructions:
        sheet = wb.create_sheet("填写说明")
        for i, line in enumerate(instructions, start=1):
            sheet.cell(row=i, column=1, value=line)
        sheet.column_dimensions["A"].width = 90
    return wb


def roster_template() -> bytes:
    wb = _workbook(
        _ROSTER_HEADERS,
        [["20260001", "张三", "zhangsan", "计科1班", "zhangsan@example.com"]],
        instructions=[
            "填写说明：",
            "1. 第一行为表头，请勿修改列名；从第二行开始填写学生信息，每行一名学生。",
            "2. 学号、姓名建议填写；学号或用户名至少填写一项用于识别学生。",
            "3. 用户名已存在时直接复用该账号；用户名不填时系统按学号自动生成。",
            "4. 新创建的学生账号使用系统生成的初始密码，首次登录需修改密码；导入结果会列出初始账号与密码。",
            "5. 班级不填则只加入课程名单；填写的班级不存在时会自动创建并完成分班。",
        ],
    )
    return _xlsx_bytes(wb)


def export_roster(user: dict, course_id: int) -> bytes:
    _manage(course_id, user)
    rows = sql_db.list_roster(course_id)
    data = [
        [r.get("student_no") or "", r.get("display_name") or "", r.get("username") or "",
         r.get("class_name") or "", r.get("email") or ""]
        for r in rows
    ]
    return _xlsx_bytes(_workbook(_ROSTER_HEADERS, data))


def _unique_username(base: str) -> str:
    raw = re.sub(r"[^A-Za-z0-9_]", "", base or "") or "stu"
    candidate = raw[:20]
    if len(candidate) < 3:
        candidate = (candidate + "_" + secrets.token_hex(2))[:20]
    index = 0
    while sql_db.get_user_by_username(candidate):
        index += 1
        suffix = f"_{index}"
        candidate = (raw[:20 - len(suffix)] + suffix)[:20]
    return candidate


def import_roster(user: dict, course_id: int, data: bytes) -> dict:
    perm = _manage(course_id, user)
    course = perm["course"]
    _active(course)
    if not data:
        _fail(4001, "名单文件为空，请选择 .xlsx 文件")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        _fail(4001, "无法解析 Excel 文件，请使用模板 (.xlsx) 填写")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        _fail(4001, "Excel 文件中没有数据")
    header = [_norm_header(c) for c in rows[0]]
    col = {}
    for idx, name in enumerate(header):
        field = _ROSTER_HEADER_MAP.get(name)
        if field and field not in col:
            col[field] = idx
    if "student_no" not in col and "username" not in col:
        _fail(4001, "表头需包含「学号」或「用户名」列，请使用下载的模板")

    tenant_id = course.get("tenant_id") or 1
    roster_ids = sql_db.roster_user_ids(course_id)
    classes = {c["name"]: c["class_id"] for c in sql_db.list_classes(course_id)}
    created_users, initial_accounts, skipped = [], [], []
    class_assignments: dict[int, list[int]] = {}
    seen = set()
    added = 0

    for line_no, values in enumerate(rows[1:], start=2):
        if not values or all(v is None or str(v).strip() == "" for v in values):
            continue

        def get(field):
            idx = col.get(field)
            return _cell_str(values[idx]) if idx is not None and idx < len(values) else ""

        student_no, name = get("student_no"), get("name")
        username, class_name, email = get("username"), get("class_name"), get("email")
        if not student_no and not username:
            skipped.append({"row": line_no, "reason": "缺少学号或用户名"})
            continue
        if username and not (3 <= len(username) <= 20):
            skipped.append({"row": line_no, "reason": "用户名长度需在 3-20 个字符之间"})
            continue
        dedupe_key = (username or "", student_no or "")
        if dedupe_key in seen:
            skipped.append({"row": line_no, "reason": "名单内重复的学生"})
            continue
        seen.add(dedupe_key)

        account = sql_db.get_user_by_username(username) if username else None
        if account is not None and account.get("role") != "student":
            skipped.append({"row": line_no, "reason": "该用户名已被教师或管理员账号占用"})
            continue
        if account is not None and not account.get("is_active"):
            skipped.append({"row": line_no, "reason": "该账号已停用，请先在管理后台启用"})
            continue
        if account is not None and student_no:
            existing_no = ((sql_db.get_user_profile(account["user_id"]) or {}).get("student_no") or "").strip()
            if existing_no and existing_no != student_no:
                skipped.append({"row": line_no, "reason": "用户名与学号不一致"})
                continue
        if account is None and student_no:
            matched = sql_db.find_user_by_student_no(student_no)
            if matched:
                if username and matched.get("username") != username:
                    skipped.append({"row": line_no, "reason": "该学号已关联其他账号，请核对用户名"})
                    continue
                account = matched

        if account is not None:
            uid = account["user_id"]
            sql_db.upsert_membership(course_id, uid, role="student", status="approved",
                                     join_source="import")
            profile = sql_db.get_user_profile(uid) or {}
            patch = {}
            if student_no and not profile.get("student_no"):
                patch["student_no"] = student_no
            if name and not profile.get("real_name"):
                patch["real_name"] = name
            if patch:
                sql_db.upsert_user_profile(uid, **patch)
            added += 1
        else:
            login = username or _unique_username(f"s{student_no}" if student_no else "stu")
            temp_password = secrets.token_urlsafe(6)
            uid = sql_db.create_user_releasing_inactive(
                username=login,
                password_hash=hash_password(temp_password),
                role="student",
                display_name=name or login,
                email=email or None,
                tenant_id=tenant_id,
            )
            if uid is None:
                skipped.append({"row": line_no, "reason": f"用户名 {login} 已存在"})
                continue
            sql_db.set_must_change_password(uid, True)
            sql_db.upsert_user_profile(
                uid, student_no=student_no or None,
                real_name=name or None, email=email or None,
            )
            sql_db.upsert_membership(course_id, uid, role="student", status="approved",
                                     join_source="import")
            created_users.append(uid)
            initial_accounts.append({
                "username": login, "password": temp_password,
                "student_no": student_no, "display_name": name or login,
            })
            added += 1

        roster_ids.add(uid)
        if class_name:
            if class_name not in classes:
                classes[class_name] = sql_db.create_class(course_id, class_name[:30])
            class_assignments.setdefault(classes[class_name], []).append(uid)

    for class_id, uids in class_assignments.items():
        sql_db.assign_class_members(class_id, course_id, uids)

    return {
        "total": added + len(skipped),
        "added": added,
        "created_users": len(created_users),
        "skipped": skipped,
        "initial_accounts": initial_accounts,
    }


# ==================== 学生分组 ====================

def list_groups(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    groups = sql_db.list_groups(course_id)
    members = sql_db.group_members(course_id)
    for g in groups:
        g["members"] = members.get(g["group_id"], [])
    return {"groups": groups}


def create_group(user: dict, course_id: int, body) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    name = (body.name or "").strip()
    if not (1 <= len(name) <= 30):
        _fail(4001, "分组名称长度需在 1-30 个字符之间")
    if sql_db.get_group_by_name(course_id, name):
        _fail(4009, f"分组「{name}」已存在")
    ids = _int_list(getattr(body, "user_ids", None))
    if ids:
        roster = sql_db.roster_user_ids(course_id)
        if any(uid not in roster for uid in ids):
            _fail(4001, "所选学生不在本课程的已通过名单中")
    group_id = sql_db.create_group(course_id, name, user["user_id"])
    if ids:
        sql_db.set_group_members(group_id, ids)
    return {"group_id": group_id}


def _group_guard(user: dict, group_id: int):
    row = sql_db.get_group(group_id)
    if not row:
        _fail(2002, "分组不存在")
    perm = _manage(row["course_id"], user)
    _active(perm["course"])
    return row


def update_group(user: dict, group_id: int, body) -> dict:
    row = _group_guard(user, group_id)
    name = (body.name or "").strip()
    if not (1 <= len(name) <= 30):
        _fail(4001, "分组名称长度需在 1-30 个字符之间")
    dup = sql_db.get_group_by_name(row["course_id"], name)
    if dup and dup["group_id"] != group_id:
        _fail(4009, f"分组「{name}」已存在")
    sql_db.rename_group(group_id, name)
    return {"group_id": group_id}


def delete_group(user: dict, group_id: int) -> dict:
    _group_guard(user, group_id)
    sql_db.delete_group(group_id)
    return {"deleted": True}


def set_group_members(user: dict, group_id: int, user_ids: list) -> dict:
    row = _group_guard(user, group_id)
    ids = _int_list(user_ids)
    roster = sql_db.roster_user_ids(row["course_id"])
    if any(uid not in roster for uid in ids):
        _fail(4001, "所选学生不在本课程的已通过名单中")
    sql_db.set_group_members(group_id, ids)
    return {"group_id": group_id, "count": len(ids)}


# ==================== 课程章节与教学进度 ====================

def list_chapters(user: dict, course_id: int) -> dict:
    _content(course_id, user)
    return {
        "chapters": sql_db.list_chapters(course_id),
        "statuses": ("NOT_STARTED", "IN_PROGRESS", "COMPLETED"),
    }


def create_chapter(user: dict, course_id: int, body) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    title = (body.title or "").strip()
    if not (1 <= len(title) <= 100):
        _fail(4001, "章节标题长度需在 1-100 个字符之间")
    sort_no = body.sort_no if getattr(body, "sort_no", None) else sql_db.next_chapter_sort(course_id)
    chapter_id = sql_db.create_chapter(
        course_id, title, (body.description or "").strip() or None,
        int(sort_no), (getattr(body, "planned_date", None) or "").strip() or None,
    )
    return {"chapter_id": chapter_id}


def _chapter_guard(user: dict, chapter_id: int):
    row = sql_db.get_chapter(chapter_id)
    if not row:
        _fail(2002, "章节不存在")
    perm = _manage(row["course_id"], user)
    _active(perm["course"])
    return row


def update_chapter(user: dict, chapter_id: int, body) -> dict:
    row = _chapter_guard(user, chapter_id)
    fields = {}
    if getattr(body, "title", None) is not None:
        title = body.title.strip()
        if not (1 <= len(title) <= 100):
            _fail(4001, "章节标题长度需在 1-100 个字符之间")
        fields["title"] = title
    if getattr(body, "description", None) is not None:
        fields["description"] = body.description.strip() or None
    if getattr(body, "planned_date", None) is not None:
        fields["planned_date"] = body.planned_date.strip() or None

    status = getattr(body, "status", None)
    progress = getattr(body, "progress", None)
    if status is not None and status not in ("NOT_STARTED", "IN_PROGRESS", "COMPLETED"):
        _fail(4001, "章节状态不合法")
    if progress is not None:
        try:
            progress = int(progress)
        except (TypeError, ValueError):
            _fail(4001, "进度必须为 0-100 的整数")
        if not (0 <= progress <= 100):
            _fail(4001, "进度必须为 0-100 的整数")

    new_status = status if status is not None else row["status"]
    new_progress = progress if progress is not None else row["progress"]
    completed_at = row.get("completed_at")
    if status == "NOT_STARTED":
        new_progress = 0
        completed_at = None
    if new_progress >= 100 or new_status == "COMPLETED":
        new_progress, new_status = 100, "COMPLETED"
        completed_at = completed_at or time.strftime("%Y-%m-%d %H:%M:%S")
    elif new_progress > 0 and new_status == "NOT_STARTED":
        new_status = "IN_PROGRESS"
        completed_at = None
    elif new_status != "COMPLETED":
        completed_at = None
    fields.update(status=new_status, progress=new_progress, completed_at=completed_at)
    sql_db.update_chapter(chapter_id, **fields)
    return {"chapter_id": chapter_id}


def delete_chapter(user: dict, chapter_id: int) -> dict:
    _chapter_guard(user, chapter_id)
    sql_db.delete_chapter(chapter_id)
    return {"deleted": True}


def reorder_chapters(user: dict, course_id: int, chapter_ids: list) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    existing = {c["chapter_id"] for c in sql_db.list_chapters(course_id)}
    ids = _int_list(chapter_ids)
    if set(ids) != existing:
        _fail(4001, "章节顺序列表与当前章节不一致，请刷新后重试")
    sql_db.reorder_chapters(course_id, ids)
    return {"reordered": len(ids)}


# ==================== 教学资源管理 ====================

def _resource_guard(user: dict, resource_id: int, write: bool = True):
    row = sql_db.get_resource(resource_id)
    if not row:
        _fail(2002, "教学资源不存在")
    perm = _manage(row["course_id"], user)
    if write:
        _active(perm["course"])
    return row


def _resource_path(row: dict) -> str:
    raw = row.get("file_path") or ""
    if os.path.isabs(raw) and os.path.exists(raw):
        return raw
    candidate = os.path.normpath(os.path.join(str(settings.UPLOAD_DIR), raw.replace("\\", "/")))
    return candidate


def list_resources(user: dict, course_id: int, chapter_id=None) -> dict:
    _content(course_id, user)
    rows = sql_db.list_resources(course_id, chapter_id=int(chapter_id) if chapter_id not in (None, "") else None)
    for r in rows:
        r.pop("file_path", None)
    return {"resources": rows}


def create_link_resource(user: dict, course_id: int, body) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    title = (body.title or "").strip()
    url = (body.url or "").strip()
    if not (1 <= len(title) <= 100):
        _fail(4001, "资源标题长度需在 1-100 个字符之间")
    if not re.match(r"^https?://", url):
        _fail(4001, "资源链接需以 http:// 或 https:// 开头")
    chapter_id = getattr(body, "chapter_id", None)
    if chapter_id is not None:
        _chapter_guard(user, int(chapter_id))
    rid = sql_db.create_resource(
        course_id, int(chapter_id) if chapter_id is not None else None,
        title, (getattr(body, "category", None) or "其他").strip() or "其他", "LINK",
        None, None, 0, url, (getattr(body, "description", None) or "").strip() or None,
        user["user_id"],
    )
    return {"resource_id": rid}


def upload_resource(user: dict, course_id: int, filename: str, data: bytes, title: str = None,
                    category: str = None, chapter_id=None, description: str = None) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    if not filename:
        _fail(4001, "请选择要上传的文件")
    if not data:
        _fail(4001, "文件内容为空")
    if len(data) > MAX_RESOURCE_BYTES:
        _fail(4001, "单个教学资源大小不能超过 50 MB")
    safe_name = os.path.basename(filename.replace("\\", "/")) or f"resource_{uuid.uuid4().hex[:8]}"
    if chapter_id not in (None, "", 0, "0"):
        _chapter_guard(user, int(chapter_id))
        chapter_id = int(chapter_id)
    else:
        chapter_id = None
    folder = os.path.join(str(settings.UPLOAD_DIR), "teaching_resources", str(course_id))
    os.makedirs(folder, exist_ok=True)
    stored = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    with open(os.path.join(folder, stored), "wb") as fh:
        fh.write(data)
    rel_path = f"teaching_resources/{course_id}/{stored}"
    rid = sql_db.create_resource(
        course_id, chapter_id, (title or "").strip()[:100] or safe_name,
        (category or "其他").strip() or "其他", "FILE", safe_name, rel_path, len(data),
        None, (description or "").strip() or None, user["user_id"],
    )
    return {"resource_id": rid}


def delete_resource(user: dict, resource_id: int) -> dict:
    row = _resource_guard(user, resource_id)
    if row.get("kind") == "FILE" and row.get("file_path"):
        path = _resource_path(row)
        try:
            if path and os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass
    sql_db.delete_resource(resource_id)
    return {"deleted": True}


def download_resource(user: dict, resource_id: int):
    """下载教学资源：课程成员（教师或已通过学生）可读，与列表同一权限口径。"""
    row = sql_db.get_resource(resource_id)
    if not row:
        _fail(2002, "教学资源不存在")
    _content(row["course_id"], user)
    if row.get("kind") != "FILE":
        _fail(4001, "链接类资源请直接访问对应网址")
    path = _resource_path(row)
    if not path or not os.path.isfile(path):
        _fail(2002, "资源文件不存在或已被移除")
    return path, row.get("file_name") or row.get("title") or "resource"


# ==================== 作业发布范围 / 补交 / 请假 / 特殊截止时间 ====================

def resolve_targets(course_id: int, scope: str, target_ids) -> tuple:
    """把发布范围解析为接收学生集合。

    返回 (recipients, scope, ids)：ALL 时 recipients=None（下发全体已通过学生）；
    其它范围返回去重后的 user_id 集合；若范围内无有效学生则报错。
    """
    scope = (scope or "ALL").strip().upper()
    roster = sql_db.roster_user_ids(course_id)
    if scope == "ALL":
        return None, "ALL", []
    if scope not in ("CLASS", "GROUP", "STUDENTS"):
        _fail(4001, "发布范围不合法，仅支持 ALL / CLASS / GROUP / STUDENTS")
    ids = _int_list(target_ids)
    if not ids:
        _fail(4001, "请选择要发布的班级、分组或学生")
    recipients = set()
    if scope == "CLASS":
        valid = {c["class_id"] for c in sql_db.list_classes(course_id)}
        if any(i not in valid for i in ids):
            _fail(4001, "所选班级不存在或不属于本课程")
        for cid in ids:
            rows = sql_db._query(
                "SELECT user_id FROM t_class_member WHERE class_id = ?", (cid,))
            recipients |= {r["user_id"] for r in rows}
    elif scope == "GROUP":
        valid = {g["group_id"] for g in sql_db.list_groups(course_id)}
        if any(i not in valid for i in ids):
            _fail(4001, "所选分组不存在或不属于本课程")
        for gid in ids:
            recipients |= set(sql_db.group_member_ids(gid))
    else:  # STUDENTS
        recipients = set(ids)
    recipients &= roster
    if not recipients:
        _fail(4001, "所选范围内没有已通过审核的学生")
    return recipients, scope, ids


def task_guard_homework(course_id: int, task_id: int, user: dict, active: bool = True) -> dict:
    """教师视角校验一份普通作业存在且属于本课程，并返回任务行。"""
    perm = _manage(course_id, user)
    if active:
        _active(perm["course"])
    tasks = sql_db.study_tasks([course_id], None, task_id, kinds=("HOMEWORK",))
    if not tasks:
        _fail(4009, "作业不存在或已撤回")
    return tasks[0]


def set_late_policy(user: dict, course_id: int, task_id: int, allow_late: bool,
                    late_due_ts) -> dict:
    task = task_guard_homework(course_id, task_id, user)
    if late_due_ts is not None:
        try:
            late_due_ts = int(late_due_ts)
        except (TypeError, ValueError):
            _fail(4001, "补交截止时间不合法")
        if late_due_ts <= 0:
            _fail(4001, "补交截止时间不合法")
        if late_due_ts <= task["due_ts"]:
            _fail(4001, "补交截止时间必须晚于作业截止时间")
    if not allow_late:
        late_due_ts = None
    sql_db.set_task_late_policy(task_id, course_id, 1 if allow_late else 0, late_due_ts)
    return {"task_id": task_id, "allow_late": bool(allow_late), "late_due_ts": late_due_ts}


def set_task_deadlines(user: dict, course_id: int, task_id: int, user_ids: list,
                       due_ts) -> dict:
    task_guard_homework(course_id, task_id, user)
    ids = _int_list(user_ids)
    if not ids:
        _fail(4001, "请选择学生")
    assigned = {s["user_id"] for s in sql_db.task_students_with_deadline(task_id)}
    if any(uid not in assigned for uid in ids):
        _fail(4001, "所选学生不在该作业的发布名单中")
    if due_ts is not None:
        try:
            due_ts = int(due_ts)
        except (TypeError, ValueError):
            _fail(4001, "截止时间不合法")
        if due_ts <= 0:
            _fail(4001, "截止时间不合法")
    updated = sql_db.set_task_student_deadline(task_id, ids, due_ts)
    return {"task_id": task_id, "updated": updated, "due_ts": due_ts}


def apply_leave(user: dict, course_id: int, task_id: int, reason: str,
                requested_due_ts=None) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可提交请假申请")
    _content(course_id, user)
    tasks = sql_db.study_tasks([course_id], user["user_id"], task_id, kinds=("HOMEWORK",))
    if not tasks:
        _fail(4009, "作业不存在、已撤回或未发布给您")
    reason = (reason or "").strip()
    if not (1 <= len(reason) <= 300):
        _fail(4001, "请假理由长度需在 1-300 个字符之间")
    if requested_due_ts is not None:
        try:
            requested_due_ts = int(requested_due_ts)
        except (TypeError, ValueError):
            _fail(4001, "期望截止时间不合法")
        if requested_due_ts <= 0:
            _fail(4001, "期望截止时间不合法")
    if sql_db.pending_leave(task_id, user["user_id"]):
        _fail(4009, "该作业已有待审批的请假申请，请等待教师处理")
    leave_id = sql_db.create_leave(task_id, course_id, user["user_id"], reason, requested_due_ts)
    return {"leave_id": leave_id}


def list_leaves(user: dict, course_id: int, task_id=None, status: str = None) -> dict:
    _manage(course_id, user)
    return {"leaves": sql_db.list_leaves(course_id, task_id=task_id, status=status)}


def my_leaves(user: dict, course_id=None) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可查看请假记录")
    return {"leaves": sql_db.my_leaves(user["user_id"], course_id=course_id)}


def review_leave(user: dict, leave_id: int, approve: bool, due_ts=None, note: str = None) -> dict:
    leave = sql_db.get_leave(leave_id)
    if not leave:
        _fail(2002, "请假申请不存在")
    perm = _manage(leave["course_id"], user)
    _active(perm["course"])
    if leave["status"] != "PENDING":
        _fail(4009, "该请假申请已处理，不能重复审批")
    note = (note or "").strip()[:300] or None
    if approve:
        tasks = sql_db.study_tasks([leave["course_id"]], None, leave["task_id"])
        if not tasks:
            _fail(4009, "该作业已撤回，无法批准请假")
        task = tasks[0]
        now = int(time.time())
        if due_ts is not None:
            try:
                due_ts = int(due_ts)
            except (TypeError, ValueError):
                _fail(4001, "截止时间不合法")
            if due_ts <= now:
                _fail(4001, "批准后的截止时间必须晚于当前时间")
        else:
            base = max(int(time.time()), int(task["due_ts"]))
            due_ts = base + 3 * 86400
        sql_db.review_leave(leave_id, "APPROVED", due_ts, user["user_id"], note)
        sql_db.set_task_student_deadline(leave["task_id"], [leave["user_id"]], due_ts)
        return {"leave_id": leave_id, "status": "APPROVED", "approved_due_ts": due_ts}
    sql_db.review_leave(leave_id, "REJECTED", None, user["user_id"], note)
    return {"leave_id": leave_id, "status": "REJECTED"}


# ==================== 试卷组卷 ====================

_TYPE_ALIASES = {
    "SINGLE": "SINGLE", "单选": "SINGLE", "单选题": "SINGLE",
    "MULTI": "MULTI", "多选": "MULTI", "多选题": "MULTI",
    "JUDGE": "JUDGE", "判断": "JUDGE", "判断题": "JUDGE",
    "FILL": "FILL", "填空": "FILL", "填空题": "FILL",
    "ESSAY": "ESSAY", "解答": "ESSAY", "解答题": "ESSAY", "简答": "ESSAY", "简答题": "ESSAY",
}


def _norm_qtype(value) -> str:
    text = str(value or "").strip()
    return _TYPE_ALIASES.get(text.upper()) or _TYPE_ALIASES.get(text) or ""


def _public_question(row: dict) -> dict:
    return {
        "question_id": row["question_id"],
        "q_type": row["q_type"],
        "q_type_label": TYPE_LABELS.get(row["q_type"], row["q_type"]),
        "stem": row["stem"],
        "difficulty": row.get("difficulty", 3),
        "kp_id": row.get("kp_id"),
        "document_id": row.get("document_id"),
    }


def generate_paper(user: dict, course_id: int, body) -> dict:
    """按题型/难度/知识点组卷：从启用题库随机抽题，返回题目列表与统计。

    规则：type_counts 指定的各题型配额先抽取，剩余名额从全部候选中随机补足；
    候选不足时如实返回 shortfall（不报错），便于教师调整后重试。
    """
    _manage(course_id, user)
    try:
        total = int(body.total)
    except (TypeError, ValueError):
        _fail(4001, "题目总数必须为正整数")
    if not (1 <= total <= 100):
        _fail(4001, "组卷题目总数需在 1-100 之间")
    type_counts = {}
    for key, val in (getattr(body, "type_counts", None) or {}).items():
        q_type = _norm_qtype(key)
        if not q_type:
            _fail(4001, f"未知题型：{key}")
        try:
            cnt = int(val)
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            type_counts[q_type] = type_counts.get(q_type, 0) + cnt
    if sum(type_counts.values()) > total:
        _fail(4001, "各题型数量之和不能超过题目总数")
    dmin = getattr(body, "difficulty_min", None)
    dmax = getattr(body, "difficulty_max", None)
    for bound in (dmin, dmax):
        if bound is not None and not (1 <= int(bound) <= 5):
            _fail(4001, "难度范围需在 1-5 之间")
    if dmin is not None and dmax is not None and int(dmin) > int(dmax):
        _fail(4001, "最低难度不能大于最高难度")
    kp_ids = [str(k).strip() for k in (getattr(body, "kp_ids", None) or []) if str(k).strip()]

    pool = sql_db.paper_candidates(
        course_id, q_types=list(type_counts) or None,
        difficulty_min=int(dmin) if dmin is not None else None,
        difficulty_max=int(dmax) if dmax is not None else None,
        kp_ids=kp_ids or None,
    )
    # 指定题型配额抽取
    rng = random.Random(getattr(body, "seed", None)) if getattr(body, "seed", None) is not None else random
    chosen, chosen_ids = [], set()
    by_type = {}
    for q in pool:
        by_type.setdefault(q["q_type"], []).append(q)
    for q_type, cnt in type_counts.items():
        bucket = by_type.get(q_type, [])
        rng.shuffle(bucket)
        picked = bucket[:cnt]
        for q in picked:
            chosen.append(q)
            chosen_ids.add(q["question_id"])
    remaining = total - len(chosen)
    if remaining > 0:
        # 补足名额：当指定了题型时用全部候选（含未指定题型）补足
        full_pool = pool if not type_counts else sql_db.paper_candidates(
            course_id, q_types=None,
            difficulty_min=int(dmin) if dmin is not None else None,
            difficulty_max=int(dmax) if dmax is not None else None,
            kp_ids=kp_ids or None,
        )
        rest = [q for q in full_pool if q["question_id"] not in chosen_ids]
        rng.shuffle(rest)
        for q in rest[:remaining]:
            chosen.append(q)
            chosen_ids.add(q["question_id"])
    stats_by_type, stats_by_difficulty = {}, {}
    for q in chosen:
        stats_by_type[q["q_type"]] = stats_by_type.get(q["q_type"], 0) + 1
        key = str(q.get("difficulty", 3))
        stats_by_difficulty[key] = stats_by_difficulty.get(key, 0) + 1
    return {
        "items": [_public_question(q) for q in chosen],
        "selected_ids": [q["question_id"] for q in chosen],
        "stats": {
            "requested": total,
            "selected": len(chosen),
            "shortfall": total - len(chosen),
            "by_type": stats_by_type,
            "by_difficulty": stats_by_difficulty,
        },
    }


# ==================== 题库 Excel 批量导入 ====================

_QUESTION_HEADERS = ("题型", "题干", "选项A", "选项B", "选项C", "选项D", "选项E", "选项F",
                     "答案", "解析", "难度", "知识点ID")

_QUESTION_INSTRUCTIONS = [
    "填写说明：",
    "1. 题型支持：单选 / 多选 / 判断 / 填空 / 简答（或 SINGLE / MULTI / JUDGE / FILL / ESSAY）。",
    "2. 单选题、多选题：选项按 A-F 填写到对应列；答案填选项字母（如 A 或 AB / A,B）。",
    "3. 判断题：答案填 对 / 错（或 true / false）。",
    "4. 填空题：答案列用 | 分隔多个空的参考答案（如：栈|队列），每空对应一个空位。",
    "5. 简答题：答案列填写参考答案。",
    "6. 难度 1-5（不填默认 3）；知识点ID 可留空；相同题干在同一课程内会去重跳过。",
]


def question_template() -> bytes:
    rows = [
        ["单选", "栈的最主要特点是？", "先进先出", "后进先出", "随机存取", "双端进出", "", "",
         "B", "栈是 LIFO 结构", 2, ""],
        ["判断", "队列是先进先出的数据结构。", "", "", "", "", "", "", "对", "", 1, ""],
        ["填空", "栈的英文名称是____。", "", "", "", "", "", "", "stack", "", 2, ""],
    ]
    headers = ("题型", "题干", "选项A", "选项B", "选项C", "选项D", "选项E", "选项F",
               "答案", "解析", "难度", "知识点ID")
    wb = _workbook(headers, rows, instructions=_QUESTION_INSTRUCTIONS)
    wb.active.title = "题目"
    return _xlsx_bytes(wb)


def _split_choice_keys(raw: str, keys: list[str]) -> list[str]:
    text = _normalize_text(raw).upper().replace(",", "").replace("，", "").replace("、", "") \
        .replace(";", "").replace("；", "").replace(" ", "").replace("/", "")
    if text and all(ch in keys for ch in text) and len(set(text)) == len(text):
        return list(text)
    # 兼容直接填写选项内容（如 "后进先出"）
    return []


def import_questions(user: dict, course_id: int, filename: str, data: bytes,
                     activate: bool = True) -> dict:
    _manage(course_id, user)
    if not data:
        _fail(4001, "文件内容为空，请选择 .xlsx 文件")
    if filename and not filename.lower().endswith((".xlsx", ".xlsm")):
        _fail(4001, "仅支持 .xlsx 格式（可下载模板）")
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        _fail(4001, "无法解析 Excel 文件，请使用模板 (.xlsx) 填写")
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        _fail(4001, "Excel 文件中没有数据")
    header = [_norm_header(c) for c in rows[0]]
    col = {}
    for idx, raw_name in enumerate(header):
        if raw_name in ("题型", "q_type", "type"):
            col.setdefault("q_type", idx)
        elif raw_name in ("题干", "stem", "题目"):
            col.setdefault("stem", idx)
        elif raw_name in ("答案", "answer"):
            col.setdefault("answer", idx)
        elif raw_name in ("解析", "analysis"):
            col.setdefault("analysis", idx)
        elif raw_name in ("难度", "difficulty"):
            col.setdefault("difficulty", idx)
        elif raw_name in ("知识点id", "知识点", "kp_id", "kpid"):
            col.setdefault("kp_id", idx)
        elif re.match(r"^选项[a-f]$", raw_name) or re.match(r"^option[a-f]$", raw_name):
            col[raw_name[-1]] = idx
    if "q_type" not in col or "stem" not in col or "answer" not in col:
        _fail(4001, "表头需包含「题型」「题干」「答案」列，请使用下载的模板")

    existing_stems = sql_db.existing_question_stems(course_id)
    imported, skipped = 0, []
    for line_no, values in enumerate(rows[1:], start=2):
        if not values or all(v is None or str(v).strip() == "" for v in values):
            continue

        def cell(field):
            idx = col.get(field)
            return _cell_str(values[idx]) if idx is not None and idx < len(values) else ""

        q_type = _norm_qtype(cell("q_type"))
        stem = cell("stem")
        raw_answer = cell("answer")
        analysis = cell("analysis")
        diff_raw = cell("difficulty")
        kp_id = cell("kp_id") or None
        try:
            difficulty = int(float(diff_raw)) if diff_raw else 3
        except ValueError:
            difficulty = 3

        if not q_type:
            skipped.append({"row": line_no, "reason": f"不支持的题型：{cell('q_type') or '(空)'}"})
            continue
        if not stem:
            skipped.append({"row": line_no, "reason": "题干不能为空"})
            continue
        if not raw_answer:
            skipped.append({"row": line_no, "reason": "答案不能为空"})
            continue

        payload = {"q_type": q_type, "stem": stem, "analysis": analysis,
                   "difficulty": difficulty, "kp_id": kp_id}
        if q_type in ("SINGLE", "MULTI"):
            options = []
            for letter in "abcdef":
                text = cell(letter)
                if text:
                    options.append({"key": letter.upper(), "text": text})
            keys = [o["key"] for o in options]
            picked = _split_choice_keys(raw_answer, keys)
            if not picked and len(options) == 1 and raw_answer == options[0]["text"]:
                picked = [options[0]["key"]]
            if not picked:
                # 兼容答案直接填选项内容
                match = next((o["key"] for o in options if o["text"] == raw_answer), None)
                if match:
                    picked = [match]
            if not picked:
                skipped.append({"row": line_no, "reason": "答案不在选项中（请填写选项字母）"})
                continue
            payload["options"] = options
            payload["answer"] = picked[0] if q_type == "SINGLE" else picked
        elif q_type == "JUDGE":
            payload["options"] = []
            payload["answer"] = raw_answer
        elif q_type == "FILL":
            parts = [p.strip() for p in re.split(r"[|｜]", raw_answer) if p.strip()]
            if not parts:
                skipped.append({"row": line_no, "reason": "填空题答案不能为空"})
                continue
            payload["options"] = [{"key": i + 1, "label": f"第{i + 1}空", "answer": p}
                                  for i, p in enumerate(parts)]
            payload["answer"] = parts
        else:  # ESSAY
            payload["options"] = []
            payload["answer"] = raw_answer

        ok, message, normalized = validate_question_payload(payload)
        if not ok:
            skipped.append({"row": line_no, "reason": message})
            continue
        stem_key = normalized["stem"].strip()
        if stem_key in existing_stems:
            skipped.append({"row": line_no, "reason": "重复题目：该课程已存在相同题干"})
            continue
        existing_stems.add(stem_key)
        sql_db.create_question(
            course_id=course_id, document_id=None, kp_id=normalized["kp_id"],
            q_type=normalized["q_type"], stem=normalized["stem"],
            options=normalized["options"], answer=normalized["answer"],
            analysis=normalized.get("analysis") or "", difficulty=normalized["difficulty"],
            created_by=user["user_id"], source="IMPORT",
            is_active=1 if activate else 0,
        )
        imported += 1
    return {"total": imported + len(skipped), "imported": imported, "skipped": skipped}


# ==================== 课堂签到 ====================

def create_attendance(user: dict, course_id: int, title: str, duration_min=None) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    title = (title or "").strip()
    if not (1 <= len(title) <= 80):
        _fail(4001, "签到标题长度需在 1-80 个字符之间")
    try:
        duration = int(duration_min) if duration_min is not None else 10
    except (TypeError, ValueError):
        _fail(4001, "签到时长不合法")
    if not (1 <= duration <= 180):
        _fail(4001, "签到时长需在 1-180 分钟之间")
    code = None
    for _ in range(20):
        candidate = f"{random.randint(0, 999999):06d}"
        if not sql_db.attendance_code_taken(candidate):
            code = candidate
            break
    if code is None:
        code = secrets.token_hex(3).upper()[:6]
    now = int(time.time())
    session_id = sql_db.create_attendance_session(
        course_id, title, code, user["user_id"], now, now + duration * 60)
    return {"session_id": session_id, "code": code, "start_ts": now, "end_ts": now + duration * 60}


def list_attendance(user: dict, course_id: int) -> dict:
    _manage(course_id, user)
    sessions = sql_db.list_attendance_sessions(course_id)
    roster_count = len(sql_db.roster_user_ids(course_id))
    now = int(time.time())
    for s in sessions:
        s["roster_count"] = roster_count
        s["state"] = "closed" if s["closed_at"] else ("active" if s["end_ts"] > now else "ended")
    return {"sessions": sessions}


def attendance_detail(user: dict, session_id: int) -> dict:
    session = sql_db.get_attendance_session(session_id)
    if not session:
        _fail(2002, "签到活动不存在")
    _manage(session["course_id"], user)
    students = sql_db.attendance_roster(session_id, session["course_id"])
    now = int(time.time())
    session["state"] = "closed" if session["closed_at"] else ("active" if session["end_ts"] > now else "ended")
    return {"session": session, "students": students, "roster_count": len(students)}


def close_attendance(user: dict, session_id: int) -> dict:
    session = sql_db.get_attendance_session(session_id)
    if not session:
        _fail(2002, "签到活动不存在")
    _manage(session["course_id"], user)
    sql_db.close_attendance_session(session_id, int(time.time()))
    return {"session_id": session_id, "closed": True}


def mark_attendance(user: dict, session_id: int, user_id: int, status: str, note: str = None) -> dict:
    session = sql_db.get_attendance_session(session_id)
    if not session:
        _fail(2002, "签到活动不存在")
    perm = _manage(session["course_id"], user)
    _active(perm["course"])
    if status not in ("PRESENT", "LATE", "LEAVE", "ABSENT"):
        _fail(4001, "签到状态不合法")
    if user_id not in sql_db.roster_user_ids(session["course_id"]):
        _fail(4001, "该学生不在本课程名单中")
    signed_at = int(time.time()) if status in ("PRESENT", "LATE") else None
    sql_db.mark_attendance(session_id, user_id, status, signed_at=signed_at,
                           note=(note or "").strip()[:200] or None)
    return {"session_id": session_id, "user_id": user_id, "status": status}


def sign_attendance(user: dict, session_id=None, code=None) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可签到")
    session = None
    if session_id is not None:
        session = sql_db.get_attendance_session(int(session_id))
    elif code:
        session = sql_db.get_open_session_by_code(str(code).strip())
    else:
        _fail(4001, "请提供签到码或选择签到活动")
    if not session:
        _fail(4009, "签到活动不存在或已结束")
    _content(session["course_id"], user)
    now = int(time.time())
    if session.get("closed_at") or session["end_ts"] <= now:
        _fail(4009, "签到已结束")
    existing = sql_db.get_attendance_record(session["session_id"], user["user_id"])
    if existing:
        return {"session_id": session["session_id"], "signed": False, "already": True,
                "status": existing["status"]}
    sql_db.sign_attendance(session["session_id"], user["user_id"], "PRESENT", now)
    return {"session_id": session["session_id"], "signed": True, "status": "PRESENT"}


def my_attendance(user: dict) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可查看课堂签到")
    ids = Permissions.allowed_course_ids(user)
    return {"sessions": sql_db.my_attendance_sessions(user["user_id"], ids)}


# ==================== 课堂互动 ====================

def create_interaction(user: dict, course_id: int, kind: str, title: str, options=None) -> dict:
    perm = _manage(course_id, user)
    _active(perm["course"])
    kind = (kind or "POLL").strip().upper()
    if kind not in ("POLL", "SHORT"):
        _fail(4001, "互动类型仅支持 POLL（投票）或 SHORT（简答）")
    title = (title or "").strip()
    if not (1 <= len(title) <= 200):
        _fail(4001, "互动题目长度需在 1-200 个字符之间")
    cleaned = None
    if kind == "POLL":
        cleaned = [str(o).strip() for o in (options or []) if str(o).strip()]
        if not (2 <= len(cleaned) <= 8):
            _fail(4001, "投票选项需在 2-8 个之间")
    interaction_id = sql_db.create_interaction(
        course_id, kind, title, json.dumps(cleaned, ensure_ascii=False) if cleaned else None,
        user["user_id"],
    )
    return {"interaction_id": interaction_id}


def _interaction_out(row: dict, user: dict, can_manage: bool) -> dict:
    item = dict(row)
    item["options"] = json.loads(item["options"]) if item.get("options") else []
    item["closed"] = bool(item.get("closed_at"))
    mine = sql_db.get_interaction_response(item["interaction_id"], user["user_id"])
    item["my_answer"] = mine["answer"] if mine else None
    if not can_manage:
        item.pop("response_count", None)
        item.pop("creator_name", None)
    return item


def list_interactions(user: dict, course_id: int) -> dict:
    data = _content(course_id, user)
    can_manage = bool(data.get("can_manage"))
    rows = sql_db.list_interactions(course_id)
    return {"interactions": [_interaction_out(r, user, can_manage) for r in rows],
            "can_manage": can_manage}


def respond_interaction(user: dict, interaction_id: int, answer) -> dict:
    if user.get("role") != "student":
        _fail(4003, "仅学生可参与课堂互动")
    row = sql_db.get_interaction(interaction_id)
    if not row:
        _fail(2002, "互动不存在")
    _content(row["course_id"], user)
    if row.get("closed_at"):
        _fail(4009, "该互动已结束")
    text = "" if answer is None else str(answer).strip()
    if row["kind"] == "POLL":
        options = json.loads(row["options"]) if row.get("options") else []
        if text not in options:
            _fail(4001, "请从投票选项中选择一项")
    else:
        if not (1 <= len(text) <= 500):
            _fail(4001, "回答内容长度需在 1-500 个字符之间")
    sql_db.respond_interaction(interaction_id, user["user_id"], text)
    return {"interaction_id": interaction_id, "answer": text}


def close_interaction(user: dict, interaction_id: int) -> dict:
    row = sql_db.get_interaction(interaction_id)
    if not row:
        _fail(2002, "互动不存在")
    _manage(row["course_id"], user)
    sql_db.close_interaction(interaction_id, int(time.time()))
    return {"interaction_id": interaction_id, "closed": True}


def interaction_results(user: dict, interaction_id: int) -> dict:
    row = sql_db.get_interaction(interaction_id)
    if not row:
        _fail(2002, "互动不存在")
    _manage(row["course_id"], user)
    options = json.loads(row["options"]) if row.get("options") else []
    responses = sql_db.interaction_responses(interaction_id)
    counts = {r["answer"]: r["cnt"] for r in sql_db.interaction_counts(interaction_id)}
    total = sum(counts.values())
    if row["kind"] == "POLL":
        stats = [{"option": opt, "count": counts.get(opt, 0),
                  "percent": round(counts.get(opt, 0) / total * 100, 1) if total else 0}
                 for opt in options]
    else:
        stats = []
    return {"interaction": _interaction_out(row, user, True),
            "responses": responses, "stats": stats, "total": total}
