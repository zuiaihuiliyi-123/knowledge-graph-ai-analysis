"""掌握度与路径合并后的跨文档前置查询范围回归（隔离临时库）。"""

from app.services import path_recommender
from app.services.path_recommender import PathRecommender


def test_prerequisites_filter_by_kp_and_document(monkeypatch):
    calls = []

    def fake_query(cypher, params):
        calls.append((cypher, params))
        return [{"name": "先修基础", "category": "概念", "description": "说明", "depth": 1}]

    monkeypatch.setattr(path_recommender.db, "query", fake_query)

    rows = PathRecommender.get_prerequisites("栈", course_id=7, document_id=11, kp_id="kp-doc-a")
    assert rows == [{
        "name": "先修基础",
        "category": "概念",
        "description": "说明",
        "depth": 1,
        "reason": "第 1 级前置",
    }]
    cypher, params = calls[0]
    assert params == {"course_id": 7, "document_id": 11, "kp_id": "kp-doc-a"}
    assert "document_id: $document_id" in cypher
    assert "kp_id: $kp_id" in cypher
    assert "name: $name" not in cypher

    # 同名知识点来自另一份资料：查询必须落在另一个 document_id + kp_id 组合上。
    calls.clear()
    PathRecommender.get_prerequisites("栈", course_id=7, document_id=22, kp_id="kp-doc-b")
    assert calls[0][1] == {"course_id": 7, "document_id": 22, "kp_id": "kp-doc-b"}


def test_prerequisites_without_kp_id_keeps_name_compatibility(monkeypatch):
    calls = []

    def fake_query(cypher, params):
        calls.append((cypher, params))
        return []

    monkeypatch.setattr(path_recommender.db, "query", fake_query)
    PathRecommender.get_prerequisites("栈", course_id=7, document_id=11)
    cypher, params = calls[0]
    assert params == {"course_id": 7, "document_id": 11, "name": "栈"}
    assert "name: $name" in cypher
    assert "kp_id" not in params


def test_target_path_filter_by_kp_and_document(monkeypatch):
    calls = []

    def fake_query(cypher, params):
        calls.append((cypher, params))
        return [{
            "steps": [{"name": "线性结构", "category": "概念"}, {"name": "栈", "category": "概念"}],
            "path_length": 1,
        }]

    monkeypatch.setattr(path_recommender.db, "query", fake_query)
    result = PathRecommender.get_learning_path("栈", course_id=7, document_id=22, kp_id="kp-doc-b")
    assert [step["name"] for step in result["paths"][0]] == ["线性结构", "栈"]
    cypher, params = calls[0]
    assert params["course_id"] == 7
    assert params["document_id"] == 22
    assert params["kp_id"] == "kp-doc-b"
    assert "target.kp_id" in cypher or "kp_id: $kp_id" in cypher


def test_learning_path_api_forwards_kp_scope(client, teacher, student, auth_helpers, sql_db_ready, monkeypatch):
    db = sql_db_ready
    cid = db.create_course("路径范围接口测试", teacher["user_id"], tenant_id=1)
    db.upsert_membership(cid, student["user_id"], status="approved")
    captured = {}

    def fake_prereqs(name, course_id=None, document_id=None, allowed_ids=None, kp_id=None):
        captured["prereq"] = {
            "name": name,
            "course_id": course_id,
            "document_id": document_id,
            "kp_id": kp_id,
        }
        return [{"name": "先修基础", "category": "", "description": "", "depth": 1, "reason": "第 1 级前置"}]

    def fake_target(target_knowledge, course_id=None, document_id=None, allowed_ids=None, kp_id=None):
        captured["target"] = {
            "name": target_knowledge,
            "course_id": course_id,
            "document_id": document_id,
            "kp_id": kp_id,
        }
        return {"paths": [], "fallback": False, "target": None, "related": [], "reason": None}

    monkeypatch.setattr(PathRecommender, "get_prerequisites", staticmethod(fake_prereqs))
    monkeypatch.setattr(PathRecommender, "get_learning_path", staticmethod(fake_target))

    url = f"/api/v1/learning-path/prerequisites/栈?course_id={cid}&document_id=12&kp_id=kp-1"
    response = client.get(url, headers=student["headers"]).json()
    assert response["code"] == 0
    assert response["data"]["count"] == 1
    assert captured["prereq"] == {
        "name": "栈",
        "course_id": str(cid),
        "document_id": "12",
        "kp_id": "kp-1",
    }

    body = {"target": "栈", "course_id": str(cid), "document_id": "12", "kp_id": "kp-1"}
    response = client.post("/api/v1/learning-path/path-to-target", headers=student["headers"], json=body).json()
    assert response["code"] == 0
    assert captured["target"]["kp_id"] == "kp-1"
    assert captured["target"]["document_id"] == "12"

    # 课程访问范围不变：非成员不能借 kp_id / document_id 读取别人的课程内容。
    outsider = auth_helpers.make_user()
    denied = client.get(url, headers=outsider["headers"]).json()
    assert denied["code"] != 0
    denied_target = client.post(
        "/api/v1/learning-path/path-to-target", headers=outsider["headers"], json=body,
    ).json()
    assert denied_target["code"] != 0
