"""
图谱查询与手动编辑 API（对齐规划文档 6.3.2 查询 + 6.3.3/6.3.4 手动编辑）
"""
import logging

from fastapi import APIRouter, Query, Depends

from ..core.response import success, error
from ..core.dependencies import get_current_user, require_teacher
from ..core.permissions import Permissions
from ..core.sql_database import sql_db
from ..services.fusion.cross_document import preview
from ..services.kg_manager import KnowledgeGraphManager
from ..schemas.graph import (
    FusionReview,
    NodeCreate,
    NodeUpdate,
    EdgeCreate,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/graph", tags=["知识图谱"])


def _coerce_course_id(course_id: str) -> int:
    """course_id 统一为整数；非法则抛 ValueError"""
    try:
        return int(course_id)
    except (TypeError, ValueError):
        raise ValueError(f"course_id 必须为整数，收到: {course_id}")


def _coerce_document_id(document_id: str) -> int:
    """document_id 统一为整数；非法则抛 ValueError"""
    try:
        return int(document_id)
    except (TypeError, ValueError):
        raise ValueError(f"document_id 必须为整数，收到: {document_id}")


def _guard_document(cid: int, document_id, strict: bool = True):
    """校验 document_id 确实属于该课程，返回 (did, 错误响应)。

    仅校验课程权限不够：图谱按 (course_id, document_id) 双键隔离，允许课程成员
    拿「本课程 + 其他课程的 document_id」组合，会在本课程下写入孤立节点/关系，
    污染课程统计。题库接口已有同类校验（question_service._check_document）。

    strict=False 只用于读：历史库里可能存在「图谱节点还在、t_document 行已丢失」
    的孤儿数据（旧版本删除路径不完整），读接口若强制要求文档行存在，会让这些
    课程图谱直接打不开。文档行存在时仍严格校验课程归属，避免跨课程读取。
    """
    try:
        did = _coerce_document_id(document_id)
    except ValueError as e:
        return None, error(1001, str(e))
    doc = sql_db.get_document(did)
    if doc is None:
        if strict:
            return None, error(2002, f"文档不存在: document_id={did}")
        return did, None
    if int(doc["course_id"]) != int(cid):
        return None, error(4003, "无权限：该文档不属于此课程")
    return did, None


def _guard(course_id: str, current_user: dict, manage: bool = False):
    """课程权限闸门：返回 (cid, None) 或 (None, 错误响应)。

    课程中心改造：图谱读写原先完全不校验归属（任何登录用户猜 course_id 即可读写
    别人课程的图谱）。判定统一走 Permissions：
    - 读（get_graph）：课程成员（创建者 / 协作教师 / 已加入学生）
    - 写（节点与关系的增删改）：课程教师
    判定刻意放在任何 Neo4j 调用之前——这样即使图数据库没启动，
    无权限请求也会稳定返回 4003 而不是 3000。
    """
    try:
        cid = _coerce_course_id(course_id)
    except ValueError as e:
        return None, error(1001, str(e))
    perm = (Permissions.require_course_manage(cid, current_user) if manage
            else Permissions.require_course_content(cid, current_user))
    if not perm["ok"]:
        return None, error(perm["code"], perm["message"])
    return cid, None


# 请求体见 app/schemas/graph.py。


# ---------------- 查询 ----------------

@router.get("/{course_id}")
def get_graph(
    course_id: str,
    document_id: str = Query(..., description="文档 ID（图谱按文档隔离，必填）"),
    limit: int = Query(500, ge=1, le=2000, description="节点数量上限"),
    node_type: str = Query(None, description="按类别过滤：概念/定理/公式/方法"),
    current_user: dict = Depends(get_current_user),
):
    """获取指定文档的知识图谱数据（节点 + 关系；仅课程成员可读）"""
    course_id_int, denied = _guard(course_id, current_user)
    if denied is not None:
        return denied
    # 读接口放宽「文档行必须存在」（兼容历史孤儿图谱），但仍拒绝跨课程文档 id
    did, denied = _guard_document(course_id_int, document_id, strict=False)
    if denied is not None:
        return denied
    try:
        graph = KnowledgeGraphManager.get_graph_v1(course_id_int, did, limit=limit, node_type=node_type)
    except Exception:
        logger.exception("图谱查询失败 course_id=%s document_id=%s", course_id_int, did)
        return error(3000, "图谱查询失败，请稍后重试")
    return success(graph)


@router.get("/{course_id}/fusion-preview")
def fusion_preview(course_id: str, document_id: int, other_id: int, confirmed_only: bool = False,
                   user: dict = Depends(require_teacher)):
    return _cross_view(course_id, document_id, other_id, user, confirmed_only)


@router.post("/{course_id}/fusion-review")
def fusion_review(course_id: str, body: FusionReview, user: dict = Depends(require_teacher)):
    return _cross_view(course_id, body.document_id, body.other_id, user, True, body)


def _cross_view(course_id, document_id, other_id, user, confirmed_only, body=None):
    cid, denied = _guard(course_id, user, manage=True)
    if denied is not None:
        return denied
    if document_id == other_id:
        return error(1001, "请选择两份不同的文档")
    for did in (document_id, other_id):
        _, denied = _guard_document(cid, did)
        if denied is not None:
            return denied
    try:
        left, right = (KnowledgeGraphManager.get_graph_v1(cid, did, limit=500) for did in (document_id, other_id))
        reviews = sql_db.cross_reviews(cid, document_id, other_id)
        view = preview(left, right, document_id, other_id, reviews, confirmed_only)
        if body is None:
            return success(view)
        if body.revision != view["revision"]:
            return error(4009, "审核记录已变化，请刷新后再操作")
        if not any(n["id"] == body.left_id for n in left["nodes"]) or not any(
                n["id"] == body.right_id for n in right["nodes"]):
            return error(4009, "知识点已变化或不属于所选文档，请刷新")
        for row in view["decisions"]:
            if row["status"] != "ACCEPT":
                continue
            same_left = row["left_id"] == body.left_id
            same_right = row["right_id"] == body.right_id
            if body.decision == "ACCEPT" and same_left != same_right:
                return error(4009, "该知识点已有融合对象，请先撤销原配对")
        if not sql_db.append_cross_review(cid, body, user["user_id"]):
            return error(4009, "文档或审核记录已变化，请刷新")
        return success({"revision": body.revision + 1})
    except Exception:
        logger.exception("跨文档融合预览失败 course_id=%s", cid)
        return error(3000, "融合预览失败，请检查图谱和知识点标识")


# ---------------- 手动编辑：节点 ----------------

@router.post("/{course_id}/nodes")
def create_node(course_id: str, body: NodeCreate,
                      document_id: str = Query(..., description="文档 ID（必填）"),
                      current_user: dict = Depends(require_teacher)):
    """教师手动新增知识点（is_manual=True；仅该课程教师）"""
    cid, denied = _guard(course_id, current_user, manage=True)
    if denied is not None:
        return denied
    did, denied = _guard_document(cid, document_id)
    if denied is not None:
        return denied
    try:
        node = KnowledgeGraphManager.create_node(cid, did, body.name, body.category, body.description)
    except ValueError as e:
        return error(1001, str(e))
    return success(node)


@router.put("/{course_id}/nodes/{node_id}")
def update_node(course_id: str, node_id: str, body: NodeUpdate,
                      document_id: str = Query(..., description="文档 ID（必填）"),
                      current_user: dict = Depends(require_teacher)):
    """教师手动更新知识点（按 kp_id 定位；仅该课程教师）"""
    cid, denied = _guard(course_id, current_user, manage=True)
    if denied is not None:
        return denied
    did, denied = _guard_document(cid, document_id)
    if denied is not None:
        return denied
    try:
        node = KnowledgeGraphManager.update_node(
            cid, did, node_id, name=body.name, category=body.category, description=body.description,
        )
    except ValueError as e:
        return error(1001, str(e))
    return success(node)


@router.delete("/{course_id}/nodes/{node_id}")
def delete_node(course_id: str, node_id: str,
                      document_id: str = Query(..., description="文档 ID（必填）"),
                      current_user: dict = Depends(require_teacher)):
    """教师手动删除知识点及其关系（按 kp_id 定位；仅该课程教师）"""
    cid, denied = _guard(course_id, current_user, manage=True)
    if denied is not None:
        return denied
    did, denied = _guard_document(cid, document_id)
    if denied is not None:
        return denied
    try:
        result = KnowledgeGraphManager.delete_node(cid, did, node_id)
    except ValueError as e:
        return error(1001, str(e))
    return success(result)


# ---------------- 手动编辑：关系 ----------------

@router.post("/{course_id}/edges")
def create_edge(course_id: str, body: EdgeCreate,
                      document_id: str = Query(..., description="文档 ID（必填）"),
                      current_user: dict = Depends(require_teacher)):
    """教师手动新增关系（source/target 为 kp_id；仅该课程教师）"""
    cid, denied = _guard(course_id, current_user, manage=True)
    if denied is not None:
        return denied
    did, denied = _guard_document(cid, document_id)
    if denied is not None:
        return denied
    try:
        edge = KnowledgeGraphManager.create_relationship(cid, did, body.source, body.target, body.type)
    except ValueError as e:
        return error(1001, str(e))
    return success(edge)


@router.delete("/{course_id}/edges/{edge_id}")
def delete_edge(course_id: str, edge_id: str,
                      document_id: str = Query(..., description="文档 ID（必填）"),
                      current_user: dict = Depends(require_teacher)):
    """教师手动删除关系（按 edge_id = elementId(r)；仅该课程教师）"""
    cid, denied = _guard(course_id, current_user, manage=True)
    if denied is not None:
        return denied
    did, denied = _guard_document(cid, document_id)
    if denied is not None:
        return denied
    try:
        result = KnowledgeGraphManager.delete_relationship(cid, did, edge_id)
    except ValueError as e:
        return error(1001, str(e))
    return success(result)
