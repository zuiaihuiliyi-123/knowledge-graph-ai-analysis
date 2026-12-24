"""
知识图谱管理服务：构建、存储、查询、手动编辑
"""
import logging
from datetime import datetime, timezone
from typing import List
from ..core.database import db, VALID_RELATION_TYPES, RELATION_TYPE_LABELS
from ..core.sql_database import sql_db
from .fusion.fusion_map import load_active_mapping
from .fusion.graph_folder import fold_graph

_logger = logging.getLogger(__name__)


def _now_iso() -> str:
    """返回 ISO8601 UTC 时间字符串"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

# 类别中文 -> 英文类型映射（对齐规划文档 6.3 节点 type 字段）
CATEGORY_TYPE_MAP = {
    "概念": "concept",
    "定理": "theorem",
    "公式": "formula",
    "方法": "method",
}


class KnowledgeGraphManager:
    """知识图谱管理器"""

    @staticmethod
    def _sync_kp_edit(course_id, document_id, kp_ids, item=None, deleted=False) -> None:
        """单条知识点的向量/文本缓存同步（行级失效）。

        只删除/重建目标 kp 的行：其余知识点向量保留，下一次问答 `sync_index`
        只会对差集调用 embedding API，避免「改一个知识点 → 整文档重算」。

        失败时退化为整文档失效：宁可多嵌一次，也不能留下「图已更新、向量还是旧文本」
        且 kp_id 集合未变（sync_index 发现不了）的静默错误。
        """
        cid = int(course_id)
        ids = [str(k) for k in (kp_ids or []) if k]
        try:
            with sql_db._connect() as conn:
                if ids:
                    sql_db.delete_kp_embeddings(cid, document_id, ids, conn=conn)
                if deleted:
                    sql_db.delete_kp_text(cid, ids, conn=conn)
                elif item and item.get("kp_id"):
                    sql_db.upsert_kp_text_batch(cid, [item], conn=conn)
                conn.commit()
        except Exception:  # noqa: BLE001 - 行级失效失败必须兜底
            _logger.exception("知识点行级失效失败，退化为文档级失效")
            try:
                sql_db.delete_embeddings_by_document(cid, document_id)
            except Exception:  # noqa: BLE001
                _logger.exception("文档级失效也失败")

        # 进程内矩阵按文档整篇重载；这不会调用外部 embedding API
        try:
            from .vector_index import vector_index
            vector_index.invalidate(kind="kp", course_id=cid)
        except Exception:  # noqa: BLE001 - 缓存失效失败只影响下一次读取，不应阻断编辑
            _logger.warning("向量缓存失效失败（不影响写入）", exc_info=True)

    @staticmethod
    def build_graph(course_id, document_id, entities: List[dict], relations: List[dict]) -> dict:
        """
        根据提取的实体和关系构建文档级知识图谱（对齐规划文档：KnowledgePoint 节点 + 英文关系类型）。

        Phase 8A：所有节点/关系都携带 document_id，同一课程不同文档的图谱互相隔离。
        """
        # ---- 节点：单次 UNWIND 批量写入（此前逐条 = 每实体一次往返） ----
        node_rows = []
        for entity in entities:
            name = (entity.get("name") or "").strip()
            if not name:
                continue
            properties = {"confidence": 0.9, "is_manual": False}
            # 同名实体在抽取阶段被合并（图谱 MERGE 键是 name，同名无法并存）时，
            # 备选描述与冲突类别只能挂在这个节点上；不落库就等于永久丢弃。
            if entity.get("alt_descriptions"):
                properties["alt_descriptions"] = list(entity["alt_descriptions"])
            if entity.get("category_variants"):
                properties["category_variants"] = list(entity["category_variants"])
            node_rows.append({
                "name": name,
                "category": entity.get("category", "概念"),
                "description": entity.get("description", ""),
                "properties": properties,
            })
        node_count = db.create_knowledge_nodes_bulk(course_id, document_id, node_rows)

        # ---- 关系：按类型分组后每组一次 UNWIND ----
        rel_rows = []
        for rel in relations:
            source = (rel.get("source") or "").strip()
            target = (rel.get("target") or "").strip()
            rel_type = (rel.get("type") or "").strip().upper()
            # 应用层校验：类型白名单（非法**直接丢弃**，不静默降级为 RELATED_TO）、
            # 过滤空值与自环（对齐规划文档「表格4」）
            if rel_type not in VALID_RELATION_TYPES:
                continue
            if not source or not target or source == target:
                continue

            # 置信度取关系自带值（LLM 判断），缺失时保守默认；证据原文短句入图供教师审核
            confidence = rel.get("confidence")
            try:
                confidence = float(confidence)
            except (TypeError, ValueError):
                confidence = 0.8
            rel_rows.append({
                "source": source,
                "target": target,
                "type": rel_type,
                "properties": {
                    "confidence": confidence,
                    "evidence": (rel.get("evidence") or "").strip(),
                    "is_manual": False,
                },
            })
        relation_count = db.create_relationships_bulk(course_id, document_id, rel_rows)

        return {
            "course_id": course_id,
            "document_id": document_id,
            "node_count": node_count,
            "relation_count": relation_count
        }

    @staticmethod
    def get_graph_data(course_id: str = None, document_id=None, course_ids=None) -> dict:
        """
        获取知识图谱数据，转为 ECharts 格式
        返回 {"nodes": [...], "links": [...]}

        course_ids：course_id 缺省时的可访问课程白名单（legacy 全库入口的权限收敛）。
        传空列表即返回空图，绝不退化为整库查询。
        """
        records = db.get_full_graph(course_id, document_id, course_ids=course_ids)

        nodes = {}
        links = []

        for record in records:
            # 处理起始节点
            node_n = record.get("n")
            if node_n:
                node_id = node_n.get("name")
                if node_id not in nodes:
                    nodes[node_id] = {
                        "name": node_id,
                        "category": node_n.get("category", "其他"),
                        "description": node_n.get("description", ""),
                        "symbolSize": 40
                    }

            # 处理目标节点
            node_m = record.get("m")
            if node_m:
                node_id = node_m.get("name")
                if node_id not in nodes:
                    nodes[node_id] = {
                        "name": node_id,
                        "category": node_m.get("category", "其他"),
                        "description": node_m.get("description", ""),
                        "symbolSize": 40
                    }

            # 处理关系
            rel = record.get("r")
            if rel:
                links.append({
                    "source": record.get("n").get("name"),
                    "target": node_m.get("name"),
                    "type": rel.type if rel else "RELATED_TO"
                })

        return {
            "nodes": list(nodes.values()),
            "links": links
        }

    @staticmethod
    def get_graph_v1(course_id: str, document_id, limit: int = 500, node_type: str = None,
                     apply_fusion: bool = True) -> dict:
        """
        获取文档级图谱数据（对齐规划文档 6.3.2）
        返回 {"nodes": [...], "edges": [...]}，节点以 kp_id 为 id。

        Phase 8A：按 course_id + document_id 读取，不猜测 document。

        apply_fusion：默认 True，按融合映射把已融合的源节点折进目标节点（无映射时是纯 no-op）。
        只有融合模块自身需要 False —— 扫描候选时要看到**真实节点集合**，
        否则已折掉的源节点会从视野里消失，连核对都无从谈起。
        """
        params = {"course_id": course_id, "document_id": document_id, "limit": limit}

        if node_type:
            cypher = """
            MATCH (n:KnowledgePoint {course_id: $course_id, document_id: $document_id, category: $node_type})
            WITH n ORDER BY n.name LIMIT $limit
            OPTIONAL MATCH (n)-[r]->(m:KnowledgePoint {course_id: $course_id, document_id: $document_id})
            RETURN n, r, m, elementId(r) AS edge_id
            """
            params["node_type"] = node_type
        else:
            cypher = """
            MATCH (n:KnowledgePoint {course_id: $course_id, document_id: $document_id})
            WITH n ORDER BY n.name LIMIT $limit
            OPTIONAL MATCH (n)-[r]->(m:KnowledgePoint {course_id: $course_id, document_id: $document_id})
            RETURN n, r, m, elementId(r) AS edge_id
            """

        records = db.query(cypher, params)

        # 节点总数：LIMIT 只限制「取多少」，不说明「一共有多少」。
        # 前端据此判断是否被截断，避免用户把「前 N 个」误当成完整图谱。
        total_params = {"course_id": course_id, "document_id": document_id}
        if node_type:
            total_cypher = (
                "MATCH (n:KnowledgePoint {course_id: $course_id, document_id: $document_id, "
                "category: $node_type}) RETURN count(n) AS total"
            )
            total_params["node_type"] = node_type
        else:
            total_cypher = (
                "MATCH (n:KnowledgePoint {course_id: $course_id, document_id: $document_id}) "
                "RETURN count(n) AS total"
            )
        try:
            total_nodes = int((db.query(total_cypher, total_params) or [{}])[0].get("total") or 0)
        except Exception as e:  # noqa: BLE001 - 计数失败不应阻断读图，但必须留日志
            _logger.warning(
                "get_graph_v1 统计节点总数失败，本次按未截断处理 course_id=%s document_id=%s: %s",
                course_id, document_id, e,
            )
            total_nodes = 0

        nodes = {}
        edges = []

        def node_dict(node) -> dict:
            kp_id = node.get("kp_id") or node.get("name")
            return {
                "id": kp_id,
                "label": node.get("name", ""),
                "type": CATEGORY_TYPE_MAP.get(node.get("category"), "concept"),
                "description": node.get("description", ""),
                "properties": {
                    "category": node.get("category", ""),
                    "confidence": node.get("confidence"),
                    "is_manual": node.get("is_manual", False),
                    "created_at": node.get("created_at"),
                    "updated_at": node.get("updated_at"),
                    # 同名实体在抽取阶段被合并时留下的附加信息。
                    # 只在存在时出现，保证「没有发生同名合并」的节点读图结果与之前完全一致。
                    **({"alt_descriptions": node.get("alt_descriptions")}
                       if node.get("alt_descriptions") else {}),
                    **({"category_variants": node.get("category_variants")}
                       if node.get("category_variants") else {}),
                },
            }

        for record in records:
            n = record.get("n")
            m = record.get("m")
            r = record.get("r")
            if n:
                nodes.setdefault(n.get("kp_id") or n.get("name"), node_dict(n))
            if m:
                nodes.setdefault(m.get("kp_id") or m.get("name"), node_dict(m))
            if r and n and m:
                edges.append({
                    "id": record.get("edge_id") or "",
                    "source": n.get("kp_id") or n.get("name"),
                    "target": m.get("kp_id") or m.get("name"),
                    "type": r.type,
                    "label": r.get("relation_type") or r.type,
                    "properties": {
                        "confidence": r.get("confidence"),
                        "is_manual": r.get("is_manual", False),
                        "created_at": r.get("created_at"),
                        "updated_at": r.get("updated_at"),
                    },
                })

        # 文档级融合折叠：把「已融合的源节点」折进它的目标节点。
        #
        # 必须放在下面的「悬挂边不变量」**之前** —— 该不变量看到的应当是折叠后的 id 集合，
        # 折叠本身也正是在这一步把自环丢弃、把重复边去重。
        #
        # 无 ACTIVE 映射时 `fold_graph` 是纯 no-op（直接返回入参本身），
        # 所以没有融合记录的文档，读图结果与引入本模块之前逐字节相同。
        # 读取失败时降级为未融合图谱并记 WARNING（普通读图 tolerant；管理操作另走 strict 入口）。
        mapping = load_active_mapping(course_id, document_id) if apply_fusion else {}
        if mapping:
            fold_report = {}
            folded_nodes, edges = fold_graph(list(nodes.values()), edges, mapping,
                                            report=fold_report)
            nodes = {n["id"]: n for n in folded_nodes}
            if fold_report.get("cycles"):
                _logger.warning(
                    "融合映射存在环（已就地切断）course_id=%s document_id=%s: %s",
                    course_id, document_id, fold_report["cycles"],
                )
            if fold_report.get("stale"):
                _logger.warning(
                    "融合映射端点已不在图中（文档重新抽取后 kp_id 会整体更换），本次跳过 "
                    "course_id=%s document_id=%s 条数=%d",
                    course_id, document_id, len(fold_report["stale"]),
                )

        # 硬不变量：API 返回的每一条 edge，其 source/target 必须能在本次响应的 nodes 中找到对应 id。
        # 正常数据下恒成立；若历史/并发写入产生悬挂引用（如节点被删但关系残留），
        # 日志化丢弃而非让前端 G6 抛出 "Node not found for id: ..."。
        node_ids = set(nodes.keys())
        valid_edges = []
        for e in edges:
            if e["source"] in node_ids and e["target"] in node_ids:
                valid_edges.append(e)
            else:
                _logger.warning(
                    "get_graph_v1 丢弃悬挂边 course_id=%s document_id=%s source=%s target=%s type=%s",
                    course_id, document_id, e["source"], e["target"], e["type"],
                )
        edges = valid_edges

        return {
            "nodes": list(nodes.values()),
            "edges": edges,
            # total_nodes 是数据库里匹配该作用域的节点总数；truncated 表示本次因 LIMIT
            # 没能全部取回。前端据此提示「仅显示前 N 个」，而不是把截断后的图谱当完整的。
            "total_nodes": total_nodes,
            "truncated": bool(total_nodes > limit),
        }

    @staticmethod
    def get_raw_graph_v1(course_id: str, document_id, limit: int = 500,
                         node_type: str = None) -> dict:
        """未应用融合折叠的**原始**文档图。

        仅供融合模块自身使用（扫描候选、核对端点归属）。前端与其它模块一律走
        `get_graph_v1` —— 那条路径才反映"融合之后"的图谱。
        """
        return KnowledgeGraphManager.get_graph_v1(
            course_id, document_id, limit=limit, node_type=node_type, apply_fusion=False)

    # ---------- 教师手动编辑（按 kp_id / edge_id 定位，避免 name 跨课程重名误伤） ----------

    @staticmethod
    def create_node(course_id: str, document_id, name: str, category: str = "概念",
                    description: str = "", is_manual: bool = True) -> dict:
        """手动新增知识点（is_manual=True），返回 {kp_id, name, category}"""
        name = (name or "").strip()
        if not name:
            raise ValueError("知识点名称不能为空")
        if category not in CATEGORY_TYPE_MAP:
            category = "概念"
        # 同文档重名校验（MERGE 按 (course_id, document_id, name)，手动新增不应静默覆盖已有节点）
        dup = db.query(
            "MATCH (n:KnowledgePoint {course_id: $cid, document_id: $did, name: $name}) "
            "RETURN n.kp_id AS kp_id",
            {"cid": course_id, "did": document_id, "name": name},
        )
        if dup:
            raise ValueError(f"知识点「{name}」已存在")
        recs = db.create_knowledge_node(
            course_id=course_id, document_id=document_id, name=name, category=category,
            description=description,
            properties={"confidence": 1.0, "is_manual": bool(is_manual)},
        )
        kp_id = recs[0]["kp_id"] if recs else None
        # 只同步新增的这一条：其余知识点向量不受影响（下次问答补这一条即可）
        KnowledgeGraphManager._sync_kp_edit(
            course_id, document_id, [kp_id] if kp_id else [],
            item={
                "kp_id": kp_id, "document_id": document_id, "name": name,
                "category": category, "description": description,
            },
        )
        return {"kp_id": kp_id, "name": name, "category": category,
                "description": description}

    @staticmethod
    def update_node(course_id: str, document_id, kp_id: str, name: str = None,
                    category: str = None, description: str = None) -> dict:
        """按 kp_id 更新知识点属性；name 做同文档重名校验"""
        recs = db.query(
            "MATCH (n:KnowledgePoint {kp_id: $kp_id, course_id: $cid, document_id: $did}) RETURN n",
            {"kp_id": kp_id, "cid": course_id, "did": document_id},
        )
        if not recs:
            raise ValueError(f"知识点不存在: {kp_id}")
        old = recs[0]["n"]

        props = {}
        if name is not None:
            name = name.strip()
            if not name:
                raise ValueError("知识点名称不能为空")
            if name != old.get("name"):
                dup = db.query(
                    "MATCH (n:KnowledgePoint {course_id: $cid, document_id: $did, name: $name}) RETURN n",
                    {"cid": course_id, "did": document_id, "name": name},
                )
                if dup:
                    raise ValueError(f"知识点「{name}」已存在")
            props["name"] = name
        if category is not None:
            if category not in CATEGORY_TYPE_MAP:
                raise ValueError(f"非法类别: {category}")
            props["category"] = category
        if description is not None:
            props["description"] = description

        props["is_manual"] = True
        props["updated_at"] = _now_iso()

        db.query(
            "MATCH (n:KnowledgePoint {kp_id: $kp_id, course_id: $cid, document_id: $did}) "
            "SET n += $props RETURN n.name AS name, n.category AS category",
            {"kp_id": kp_id, "cid": course_id, "did": document_id, "props": props},
        )
        # 只失效这一个知识点的向量与文本缓存，其他知识点保留
        final_name = props.get("name", old.get("name") or "")
        final_category = props.get("category", old.get("category") or "")
        final_description = props.get("description", old.get("description") or "")
        KnowledgeGraphManager._sync_kp_edit(
            course_id, document_id, [kp_id],
            item={
                "kp_id": kp_id, "document_id": document_id, "name": final_name,
                "category": final_category, "description": final_description,
            },
        )
        return {"kp_id": kp_id, "updated": True, **props}

    @staticmethod
    def delete_node(course_id: str, document_id, kp_id: str) -> dict:
        """按 kp_id 删除节点及其所有关系（course_id + document_id 双重限定，防误删跨文档节点）"""
        recs = db.query(
            "MATCH (n:KnowledgePoint {kp_id: $kp_id, course_id: $cid, document_id: $did}) "
            "DETACH DELETE n RETURN count(n) AS cnt",
            {"kp_id": kp_id, "cid": course_id, "did": document_id},
        )
        cnt = recs[0]["cnt"] if recs else 0
        if cnt == 0:
            raise ValueError(f"知识点不存在: {kp_id}")
        # 只删除该 kp 的向量与文本缓存，保留同文档其他知识点
        KnowledgeGraphManager._sync_kp_edit(
            course_id, document_id, [kp_id], deleted=True)
        # 级联清理：节点删除后该 kp_id 失效，旧收藏/学习记录会成孤儿
        # （前端「共收藏 N 个」计数照算、列表却匹配不到节点）。按 kp_id 收口。
        sql_db.delete_favorites_by_kp(int(course_id), document_id, kp_id)
        sql_db.delete_learning_records_by_kp(int(course_id), document_id, kp_id)
        return {"kp_id": kp_id, "deleted": True}

    @staticmethod
    def create_relationship(course_id: str, document_id, source: str, target: str,
                            rel_type: str = "RELATED_TO") -> dict:
        """按 kp_id 手动新增关系（source/target 为 kp_id），返回 {edge_id, type, ...}"""
        if rel_type not in VALID_RELATION_TYPES:
            raise ValueError(f"非法关系类型: {rel_type}（可选 {sorted(VALID_RELATION_TYPES)}）")
        if source == target:
            raise ValueError("源和目标知识点不能相同")
        label = RELATION_TYPE_LABELS[rel_type]
        # 关系类型经白名单校验后拼接；Neo4j 不支持参数化关系类型，禁止写 [r:$rel_type]
        cypher = f"""
        MATCH (a:KnowledgePoint {{kp_id: $source, course_id: $cid, document_id: $did}})
        MATCH (b:KnowledgePoint {{kp_id: $target, course_id: $cid, document_id: $did}})
        MERGE (a)-[r:{rel_type}]->(b)
        ON CREATE SET r.created_at = $now
        SET r.relation_type = $label, r.course_id = $cid, r.document_id = $did,
            r.updated_at = $now, r.is_manual = true
        RETURN elementId(r) AS edge_id, type(r) AS type, a.name AS source_name, b.name AS target_name
        """
        recs = db.query(cypher, {
            "source": source, "target": target, "cid": course_id, "did": document_id,
            "label": label, "now": _now_iso(),
        })
        if not recs:
            raise ValueError("源或目标知识点不存在")
        r = recs[0]
        return {
            "edge_id": r["edge_id"], "type": r["type"],
            "source": source, "target": target,
            "source_name": r["source_name"], "target_name": r["target_name"],
        }

    @staticmethod
    def delete_relationship(course_id: str, document_id, edge_id: str) -> dict:
        """按 edge_id（elementId）删除关系（course_id + document_id 双重限定）"""
        recs = db.query(
            "MATCH (:KnowledgePoint {course_id: $cid, document_id: $did})-[r]->"
            "(:KnowledgePoint {course_id: $cid, document_id: $did}) "
            "WHERE elementId(r) = $edge_id DELETE r RETURN count(r) AS cnt",
            {"cid": course_id, "did": document_id, "edge_id": edge_id},
        )
        cnt = recs[0]["cnt"] if recs else 0
        if cnt == 0:
            raise ValueError("关系不存在或已删除")
        return {"edge_id": edge_id, "deleted": True}
