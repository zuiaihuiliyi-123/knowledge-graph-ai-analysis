"""学情分析公共取数与口径。

「班级知识点掌握度」与「学习困难预警」共用本模块，保证两个视角对下面三件事
只有一个答案，不会各算各的：

1. **谁是本课学生**：已通过审核的学生成员 ∪ 有学习记录/作答记录的学生，
   并排除非学生账号（教师试做题目不应出现在学生名单里）；
2. **知识点清单从哪来**：优先读 Neo4j 实时图谱，图库不可用 / 为空时退到
   `t_kp_text` 缓存（与 `TeacherService` 同一取舍：图谱挂了也不整页 500）；
3. **时间怎么解析**：库里统一存 `YYYY-MM-DD HH:MM:SS` 本地时间字符串。
"""
from datetime import datetime

from ...core.database import db as graph
from ...core.sql_database import sql_db
from ..profile_service import ProfileService


def parse_ts(value):
    """解析库内时间字符串；无法解析（空值/格式异常）返回 None。"""
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def load_course_kps(course_id: int, document_id=None):
    """课程知识点清单，返回 `(列表, 来源)`。

    列表元素：`{kp_id, name, category, document_id}`；来源 ∈ {"graph", "fallback", "empty"}。
    图库不可用（没装 Neo4j / 连接失败）时不抛异常，退回 `t_kp_text` 缓存；
    两者都为空时返回空列表，调用方按「暂无知识点」渲染空态而不是报错。
    """
    kps = {}
    try:
        cypher = (
            "MATCH (n:KnowledgePoint {course_id: $cid"
            + (", document_id: $did" if document_id is not None else "")
            + "}) "
            "RETURN n.kp_id AS kp_id, n.name AS name, n.category AS category, "
            "n.document_id AS document_id"
        )
        params = {"cid": course_id}
        if document_id is not None:
            params["did"] = document_id
        rows = graph.query(cypher, params)
    except Exception:  # noqa: BLE001 - 图库不可用走缓存降级，不阻断学情页
        rows = []
    for r in rows or []:
        kp_id = r.get("kp_id")
        if not kp_id:
            continue
        kps[kp_id] = {
            "kp_id": kp_id,
            "name": r.get("name") or kp_id,
            "category": r.get("category") or "其他",
            "document_id": r.get("document_id"),
        }
    if kps:
        return list(kps.values()), "graph"

    for r in sql_db.list_kp_text(course_id, document_id):
        kp_id = r.get("kp_id")
        if not kp_id:
            continue
        kps[kp_id] = {
            "kp_id": kp_id,
            "name": r.get("name") or kp_id,
            "category": r.get("category") or "其他",
            "document_id": r.get("document_id"),
        }
    return list(kps.values()), ("fallback" if kps else "empty")


def class_student_ids(course_id: int, learning_rows=(), answer_rows=()) -> list:
    """本课「班级学生」user_id 列表（升序）。

    口径 = 已通过审核的学生成员 ∪ 有学习记录的学生 ∪ 有作答记录的学生；
    只保留账号角色仍为 student 的用户——教师/管理员自己试做的答卷不计入班级学情。
    """
    ids = set(sql_db.list_member_user_ids(course_id, "approved", role="student"))
    ids |= {r["user_id"] for r in learning_rows if r.get("user_id") is not None}
    ids |= {r["user_id"] for r in answer_rows if r.get("user_id") is not None}
    students = []
    for uid in sorted(ids):
        user = sql_db.get_user_by_id(uid)
        if user and user.get("role") == "student":
            students.append(uid)
    return students


def student_labels(user_ids) -> dict:
    """`{user_id: {"name": 展示名, "username": 用户名}}`（与教学监测同一套展示名口径）。"""
    ids = list(user_ids or [])
    if not ids:
        return {}
    names = ProfileService.batch_display_names(ids)
    out = {}
    for uid in ids:
        user = sql_db.get_user_by_id(uid) or {}
        username = user.get("username") or ""
        out[uid] = {"name": names.get(uid) or username or str(uid), "username": username}
    return out
