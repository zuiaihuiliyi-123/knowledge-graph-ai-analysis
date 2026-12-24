"""学习记录服务（标记掌握 / 取消掌握 / 学习进度）。

Phase 2 从 api/learning.py 下沉：权限校验、Neo4j 知识点存在性校验与 SQLite
读写统一放在服务层，路由只做参数解析与响应包装。
"""
import logging
from datetime import datetime

from neo4j.exceptions import ServiceUnavailable, SessionExpired

from ..core.database import db
from ..core.permissions import Permissions
from ..core.sql_database import sql_db

logger = logging.getLogger(__name__)

# 状态取值（对齐 sql_database 的 RECORD_STATUS）
VALID_STATUS = {"MASTERED", "LEARNING", "RECOMMENDED"}


def _coerce_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class LearningService:
    """学生知识点掌握状态与学习进度。"""

    @staticmethod
    def _ok(data=None) -> dict:
        return {"ok": True, "code": 0, "message": "success", "data": data}

    @staticmethod
    def _fail(code: int, message: str) -> dict:
        return {"ok": False, "code": code, "message": message, "data": None}

    @staticmethod
    def mark(current_user: dict, course_id, document_id, kp_id: str,
             status: str = "MASTERED", mastery_level: int = 100) -> dict:
        """标记/更新知识点掌握状态（需为课程成员，且知识点必须存在于该文档图谱）。"""
        cid = _coerce_int(course_id)
        if cid is None:
            return LearningService._fail(4001, "参数错误：course_id 必须为整数")
        perm = Permissions.require_course_content(cid, current_user)
        if not perm["ok"]:
            return LearningService._fail(perm["code"], perm["message"])

        did = _coerce_int(document_id)
        if did is None:
            return LearningService._fail(4001, "参数错误：document_id 必须为整数")
        kp_id = (kp_id or "").strip()
        if not kp_id:
            return LearningService._fail(4001, "参数错误：kp_id 不能为空")
        if status not in VALID_STATUS:
            return LearningService._fail(
                4001, f"参数错误：status 取值应为 {sorted(VALID_STATUS)}")
        if not (0 <= mastery_level <= 100):
            return LearningService._fail(4001, "参数错误：mastery_level 应在 0-100 之间")

        # 校验知识点存在（文档级），避免写入孤立学习记录；顺便存名字快照，
        # 重新抽取导致 kp_id 全换时还能按同名映射回新节点
        recs = db.query(
            "MATCH (n:KnowledgePoint {course_id: $cid, document_id: $did, kp_id: $kp_id}) "
            "RETURN n.kp_id AS kp_id, n.name AS kp_name",
            {"cid": cid, "did": did, "kp_id": kp_id},
        )
        if not recs:
            return LearningService._fail(
                4002, f"知识点不存在：course_id={cid}, document_id={did}, kp_id={kp_id}")
        kp_name = recs[0].get("kp_name")

        record_id = sql_db.upsert_learning_record(
            user_id=current_user["user_id"], course_id=cid, document_id=did,
            kp_id=kp_id, status=status, mastery_level=mastery_level,
            source="MANUAL", last_learned_at=_now(), kp_name=kp_name,
        )
        return LearningService._ok({
            "record_id": record_id,
            "course_id": cid,
            "document_id": did,
            "kp_id": kp_id,
            "status": status,
            "mastery_level": mastery_level,
        })

    @staticmethod
    def unmark(user_id: int, course_id, document_id, kp_id: str) -> dict:
        """取消掌握标记。

        刻意不校验课程成员身份：退出/被移除课程后仍须能清理自己的记录。
        幂等：记录不存在时返回 deleted=0，不报错。
        """
        cid = _coerce_int(course_id)
        if cid is None:
            return LearningService._fail(4001, "参数错误：course_id 必须为整数")
        did = _coerce_int(document_id)
        if did is None:
            return LearningService._fail(4001, "参数错误：document_id 必须为整数")
        kp_id = (kp_id or "").strip()
        if not kp_id:
            return LearningService._fail(4001, "参数错误：kp_id 不能为空")

        deleted = sql_db.delete_learning_record(user_id, cid, did, kp_id)
        if not deleted:
            # 重新抽取会换掉 kp_id，前端是按「名字快照」显示为已掌握的：
            # 学生点击取消掌握时带来的是新 kp_id，按名补删才不会「看起来成功、刷新又回来」。
            # 这里只做兜底，Neo4j 不可用时保持原有 deleted=0 语义，不影响正常取消。
            try:
                recs = db.query(
                    "MATCH (n:KnowledgePoint {course_id: $cid, document_id: $did, kp_id: $kp_id}) "
                    "RETURN n.name AS kp_name",
                    {"cid": cid, "did": did, "kp_id": kp_id},
                )
            except Exception:
                recs = []
            if recs:
                deleted = sql_db.delete_learning_records_by_name(
                    user_id, cid, did, recs[0].get("kp_name"))
        return LearningService._ok({"course_id": cid, "document_id": did,
                                    "kp_id": kp_id, "deleted": deleted})

    @staticmethod
    def progress(current_user: dict, course_id=None, document_id=None) -> dict:
        """学习进度；指定 course_id + document_id 返回该文档进度，否则返回全部记录。"""
        user_id = current_user["user_id"]

        if course_id is not None and course_id != "":
            cid = _coerce_int(course_id)
            if cid is None:
                return LearningService._fail(4001, "参数错误：course_id 必须为整数")
            perm = Permissions.require_course_content(cid, current_user)
            if not perm["ok"]:
                return LearningService._fail(perm["code"], perm["message"])

            did = None
            query = "MATCH (n:KnowledgePoint {course_id: $cid}) RETURN count(n) AS cnt"
            params = {"cid": cid}
            if document_id not in (None, ""):
                did = _coerce_int(document_id)
                if did is None:
                    return LearningService._fail(4001, "参数错误：document_id 必须为整数")
                query = ("MATCH (n:KnowledgePoint {course_id: $cid, document_id: $did}) "
                         "RETURN count(n) AS cnt")
                params["did"] = did

            records = sql_db.list_records_by_user_course(user_id, cid, did)
            mastered = [r for r in records if r["status"] == "MASTERED"]
            # 续读只需要已标记的知识点。图库离线仍可查记录，未知的分母和进度不能当成零。
            try:
                total = db.query(query, params)
                total_nodes = total[0]["cnt"] if total else 0
                progress = round(len(mastered) / total_nodes * 100, 1) if total_nodes else 0.0
            except (ServiceUnavailable, SessionExpired, RuntimeError) as exc:
                if isinstance(exc, RuntimeError) and not db.circuit_open():
                    raise
                logger.warning("图库暂不可用，仅返回学习记录 course_id=%s document_id=%s", cid, did)
                total_nodes = progress = None
            return LearningService._ok({
                "course_id": cid,
                "document_id": did,
                "graph_available": total_nodes is not None,
                "total_nodes": total_nodes,
                "mastered_count": len(mastered),
                "mastered_kp_ids": [r["kp_id"] for r in mastered],
                "progress": progress,
                "records": records,
            })

        # 不指定课程：返回该用户全部学习记录（按课程分组）。
        all_records = sql_db.list_records_by_user(user_id)
        by_course = {}
        for r in all_records:
            by_course.setdefault(r["course_id"], []).append(r)
        return LearningService._ok({
            "courses": [
                {
                    "course_id": cid,
                    "mastered_kp_ids": [r["kp_id"] for r in rs if r["status"] == "MASTERED"],
                    "record_count": len(rs),
                }
                for cid, rs in by_course.items()
            ],
        })
