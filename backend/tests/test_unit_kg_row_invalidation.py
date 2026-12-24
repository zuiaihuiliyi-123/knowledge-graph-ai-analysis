"""行级向量失效：编辑/删除单个知识点只影响该 kp，不做整文档重算。"""
import pytest

from app.db.database import SQLDatabase
from app.services import kg_manager as kg_mod
from app.services import vector_index as vi_mod
from app.services.kg_manager import KnowledgeGraphManager


@pytest.fixture
def graph_db(tmp_path, monkeypatch):
    db = SQLDatabase(db_path=str(tmp_path / "kg.db"))
    db.init_tables()
    cid = db._execute(
        "INSERT INTO t_user (username, password_hash, role) VALUES (?, ?, ?)",
        ("row_inv_u", "x", "teacher"),
    )
    db._execute(
        "INSERT INTO t_course (course_name, teacher_id, course_code) "
        "VALUES (?, ?, ?)",
        ("行级失效测试课", cid, "ROWINV1"),
    )
    course_id = db.get_course_by_name("行级失效测试课")["course_id"]
    document_id = 7
    for kp in ("kp_a", "kp_b", "kp_c"):
        db.upsert_kp_embedding(course_id, document_id, kp, [0.1, 0.2], model="m")
    db.upsert_kp_text_batch(course_id, [
        {"kp_id": kp, "document_id": document_id, "name": kp,
         "category": "概念", "description": f"{kp} 旧描述"}
        for kp in ("kp_a", "kp_b", "kp_c")
    ])
    monkeypatch.setattr(kg_mod, "sql_db", db)
    calls = []
    monkeypatch.setattr(vi_mod.vector_index, "invalidate",
                        lambda **kw: calls.append(kw) or 0)
    return db, course_id, document_id, calls


def _embedding_ids(db, course_id, document_id):
    return set(db.get_embedding_kp_ids(course_id, document_id))


def _text_map(db, course_id):
    return {r["kp_id"]: r for r in db.list_kp_text(course_id)}


class TestRowInvalidation:
    def test_update_node_only_invalidates_target(self, graph_db, monkeypatch):
        db, cid, did, calls = graph_db
        seen = {"n": {"name": "kp_b", "category": "概念",
                      "description": "kp_b 旧描述", "kp_id": "kp_b"}}

        def fake_query(cypher, params=None):
            if "SET n +=" in cypher or "name: $name" in cypher:
                return []                   # 更新语句 / 重名校验未命中
            return [seen]                   # 初始存在性查询

        monkeypatch.setattr(kg_mod.db, "query", fake_query)
        KnowledgeGraphManager.update_node(
            str(cid), did, "kp_b", name="kp_b 新名", description="新描述")

        assert _embedding_ids(db, cid, did) == {"kp_a", "kp_c"}
        text = _text_map(db, cid)["kp_b"]
        assert text["name"] == "kp_b 新名"
        assert text["description"] == "新描述"
        assert calls and calls[-1] == {"kind": "kp", "course_id": cid}

    def test_delete_node_only_invalidates_target(self, graph_db, monkeypatch):
        db, cid, did, _ = graph_db
        monkeypatch.setattr(kg_mod.db, "query",
                            lambda cypher, params=None: [{"cnt": 1}])
        KnowledgeGraphManager.delete_node(str(cid), did, "kp_b")

        assert _embedding_ids(db, cid, did) == {"kp_a", "kp_c"}
        assert "kp_b" not in _text_map(db, cid)

    def test_create_node_writes_only_new_text(self, graph_db, monkeypatch):
        db, cid, did, _ = graph_db

        def fake_query(cypher, params=None):
            return []                       # 重名校验未命中

        monkeypatch.setattr(kg_mod.db, "query", fake_query)
        monkeypatch.setattr(kg_mod.db, "create_knowledge_node",
                            lambda **kw: [{"kp_id": "kp_new"}])
        result = KnowledgeGraphManager.create_node(
            str(cid), did, "新知识点", description="新描述")

        assert result["kp_id"] == "kp_new"
        assert result["description"] == "新描述"
        assert _embedding_ids(db, cid, did) == {"kp_a", "kp_b", "kp_c"}
        assert _text_map(db, cid)["kp_new"]["description"] == "新描述"
