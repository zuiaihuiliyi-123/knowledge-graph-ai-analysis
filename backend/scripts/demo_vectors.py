"""演示前检查。默认只读，--warm 限定指定文档，--clean 仅处理已核实的孤儿。"""

import argparse
import base64
import json
from datetime import datetime
from pathlib import Path

from app.core.config import settings
from app.core.database import db
from app.core.sql_database import sql_db
from app.core.usage import track_usage
from app.db import dialect
from app.services.embedding import KnowledgeEmbedder
from app.services.vector_index import vector_index


def inspect_index(indexer, cid, did):
    ids = indexer._current_kp_ids(cid, did)
    stored = sql_db.get_embedding_kp_ids(cid, did)
    if not ids:
        return "图谱为空"
    if not stored:
        return "待构建"
    if sql_db.get_embedding_models(cid, did) != {settings.EMBEDDING_MODEL}:
        return "模型过期"
    if ids != stored or indexer._fusion_epoch_changed(cid, did):
        return "待同步"
    return "就绪"


def orphans():
    return sql_db._query("""
        SELECT e.course_id, e.document_id, COUNT(*) AS cnt
        FROM t_kp_embedding e LEFT JOIN t_document d ON d.doc_id=e.document_id
        WHERE e.document_id IS NOT NULL AND d.doc_id IS NULL
        GROUP BY e.course_id, e.document_id""")


def clean(cid, did):
    """仅处理关系库和图库均已不存在的文档。备份落盘失败则不删除。"""
    if sql_db.get_document(did):
        raise ValueError("文档仍存在")
    if db.query("MATCH (n:KnowledgePoint {document_id:$did}) RETURN n LIMIT 1", {"did": did}):
        raise ValueError("图谱仍存在")
    with sql_db._connect() as conn:
        lock = " FOR UPDATE" if dialect.is_mysql() else ""
        if not lock:
            conn.execute("BEGIN IMMEDIATE")
        if conn.execute("SELECT doc_id FROM t_document WHERE doc_id=?" + lock, (did,)).fetchone():
            raise ValueError("文档已恢复")
        rows = conn.execute(
            "SELECT * FROM t_kp_embedding WHERE course_id=? AND document_id=?" + lock, (cid, did)
        ).fetchall()
        if not rows:
            return 0
        backup = Path(settings.BACKUP_DIR) / f"orphan_{cid}_{did}_{datetime.now():%Y%m%d_%H%M%S_%f}.json"
        backup.parent.mkdir(parents=True, exist_ok=True)
        with backup.open("x", encoding="utf8") as out:
            json.dump(
                [dict(r) for r in rows],
                out,
                ensure_ascii=False,
                default=lambda v: base64.b64encode(v).decode() if isinstance(v, bytes) else str(v),
            )
        print("备份", backup)
        count = sql_db.delete_embeddings_by_document(cid, did, conn=conn)
        if count != len(rows):
            raise RuntimeError("行数发生变化，撤销清理")
        conn.commit()
    vector_index.invalidate(kind="kp", course_id=cid)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--clean", type=int, nargs=2, metavar=("课程", "文档"))
    actions.add_argument(
        "--warm", type=int, nargs="+", metavar="文档号", help="按文档号同步持久化向量，可能产生接口费用"
    )
    parser.add_argument("--course", type=int, help="限制检查或预热范围")
    args = parser.parse_args()
    if args.clean:
        if args.course is not None:
            parser.error("清理时直接指定课程和文档")
        print("已清理向量", clean(*args.clean))
        return 0
    docs = [d for d in sql_db.list_all_documents() if args.course is None or d["course_id"] == args.course]
    if args.warm:
        if set(args.warm) - {d["doc_id"] for d in docs}:
            parser.error("指定文档不存在或不在所选课程中")
        docs = [d for d in docs if d["doc_id"] in args.warm]
    if not docs:
        parser.error("没有可检查的文档")
    indexer = KnowledgeEmbedder()
    failed = 0
    for doc in docs:
        cid, did = doc["course_id"], doc["doc_id"]
        try:
            state = inspect_index(indexer, cid, did)
            if args.warm and state not in ("就绪", "图谱为空"):
                if not indexer.embedding.available:
                    raise ValueError("未配置向量服务")
                print(f"预热课程 {cid} 文档 {did} …", flush=True)
                with track_usage("demo_warm", course_id=cid, document_id=did, source="cli"):
                    indexer.ensure_index(cid, did)
                state = inspect_index(indexer, cid, did)
            print(f"课程 {cid} 文档 {did} {state}")
            failed += state != "就绪"
        except Exception as exc:
            print(f"课程 {cid} 文档 {did} 检查或预热失败 {type(exc).__name__}")
            failed += 1
    print(f"就绪 {len(docs) - failed}/{len(docs)}")
    for row in orphans():
        print("疑似残留", row)
    return int(bool(failed and args.warm))


if __name__ == "__main__":
    raise SystemExit(main())
