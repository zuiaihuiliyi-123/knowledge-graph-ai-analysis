"""演示回归，所有写入均使用临时库。"""

import pytest

from app.services import qa_service as qa
from app.core.ai_gateway import AIRequestError
from app.core.config import settings
from scripts import demo_vectors as maintenance


@pytest.mark.parametrize("q", ["什么是时域离散信号？", "请问时域离散信号是什么？", "时域离散信号"])
def test_course_exact_first(monkeypatch, q):
    service = qa.QAService()

    def query(cypher, params):
        assert params["course_id"] == 118
        assert params["keyword"] == "时域离散信号"
        return [{"n": dict(kp_id="exact", name=params["keyword"], course_id=118, document_id=185)}]

    monkeypatch.setattr(qa.db, "query", query)
    monkeypatch.setattr(service, "_vector_search", lambda *a: [{"kp_id": "other"}])
    nodes, _ = service.search_related_nodes_with_mode(q, 118, top_k=1)
    assert [n["kp_id"] for n in nodes] == ["exact"]
    monkeypatch.setattr(service, "_vector_search", lambda *a: [])
    assert service.search_related_nodes_with_mode(q, 118)[1] == "keyword"
    assert service.search_related_nodes_with_mode(q, allowed_ids=[])[0] == []


def test_timeout_safe():
    message = qa._ai_message(AIRequestError("timeout", retryable=True, detail="private"))
    assert "超时" in message and "private" not in message


def test_graph_failure(client, student, monkeypatch):
    from app.api.qa import qa_service

    def broken(*args, **kwargs):
        raise RuntimeError("secret-host")

    monkeypatch.setattr(qa_service, "search_related_nodes_with_mode", broken)
    for path in ("ask", "ask/stream"):
        response = client.post("/api/v1/qa/" + path, headers=student["headers"], json={"question": "什么是栈？"})
        assert "secret-host" not in response.text and "知识检索暂时不可用" in response.text


def test_warm_and_delete(sql_db_ready, course, teacher, monkeypatch):
    sql = sql_db_ready
    cid = course["course_id"]
    did = sql.create_document(cid, teacher["user_id"], "索引测试.txt", "TXT", 5)
    service = maintenance.KnowledgeEmbedder()
    monkeypatch.setattr(service, "_current_kp_ids", lambda *a: {"k"})
    monkeypatch.setattr(service, "_load_kp_records", lambda *a: [{"kp_id": "k", "name": "栈"}])
    monkeypatch.setattr(service.embedding, "client", object())
    monkeypatch.setattr(service.embedding, "embed", lambda texts: [[1.0, 0.0]])
    assert maintenance.inspect_index(service, cid, did) == "待构建"
    service.ensure_index(cid, did)
    assert maintenance.inspect_index(service, cid, did) == "就绪"
    with pytest.raises(ValueError):
        maintenance.clean(cid, did)
    assert sql.delete_document(did) == 1
    assert not sql.get_embedding_kp_ids(cid, did)
    with pytest.raises(ValueError):
        sql.save_document_vectors(cid, did, [("k", [1.0])], settings.EMBEDDING_MODEL)


def test_orphan(sql_db_ready, tmp_path, monkeypatch):
    sql = sql_db_ready
    monkeypatch.setattr(settings, "BACKUP_DIR", str(tmp_path))
    sql.upsert_kp_embedding(90001, 90002, "old", [1.0])
    monkeypatch.setattr(qa.db, "query", lambda *a: [1])
    with pytest.raises(ValueError):
        maintenance.clean(90001, 90002)
    monkeypatch.setattr(qa.db, "query", lambda *a: [])
    assert maintenance.clean(90001, 90002) == 1
    assert len(list(tmp_path.glob("*.json"))) == 1
    assert maintenance.clean(90001, 90002) == 0


def test_no_vectors_skip_api(monkeypatch):
    service = qa.QAService()
    monkeypatch.setattr(qa.sql_db, "indexed_document_ids", lambda cid: [])
    monkeypatch.setattr(service.embedder, "embed", lambda *a: pytest.fail("不应调用向量接口"))
    assert service._vector_search("请求是什么？", 118, None, 5) == []
    assert qa._concept("请求是什么？") == "请求"


def test_preserve_vectors_on_timeout(sql_db_ready, course, teacher, monkeypatch):
    cid = course["course_id"]
    did = sql_db_ready.create_document(cid, teacher["user_id"], "重建.txt", "TXT", 3)
    sql_db_ready.upsert_kp_embedding(cid, did, "old", [0.5], model="旧模型")
    service = maintenance.KnowledgeEmbedder()
    monkeypatch.setattr(service.embedding, "client", object())
    monkeypatch.setattr(service, "_load_kp_records", lambda *a: [{"kp_id": "new"}])

    def timeout(texts):
        raise TimeoutError()

    monkeypatch.setattr(service.embedding, "embed", timeout)
    with pytest.raises(TimeoutError):
        service.build_index(cid, did)
    assert sql_db_ready.get_embedding_kp_ids(cid, did) == {"old"}
    sql_db_ready.delete_document(did)
