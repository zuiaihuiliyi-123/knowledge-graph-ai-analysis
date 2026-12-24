"""个性化路径、跨文档只读预览和教师辅助功能的隔离回归。"""
import pytest

from app.services.learning_hub import plan_path
from app.services.fusion.cross_document import preview
from app.services.coursework import _grade_result
from app.services.question_draft import parse_draft
from app.schemas.questions import QuestionDraft


def point(k, score=None, days=0):
    level = "未评估" if score is None else "薄弱" if score <= 60 else "已掌握"
    return dict(name=k, level=level, mastery=score, days_since=days)


def test_path():
    points = {"a": point("a"), "b": point("b", 10), "c": point("c", 95),
              "d": point("d", 90, 25), "e": point("e", 0), "other": point("other", 0)}
    deps = {"e": {"a", "c", "d"}, "c": {"b"}, "a": {"b"}}
    path = plan_path(points, deps, "e")
    assert [x["kp_id"] for x in path] == ["b", "a", "d", "e"]
    assert "25 天未练" in path[2]["reason"]
    assert plan_path({"c": points["c"]}, {}) == []


def test_long_cycle():
    points = {str(i): point(str(i)) for i in range(1800)}
    deps = {str(i): {str((i + 1) % 1800)} for i in range(1800)}
    path = plan_path(points, deps, "0")
    assert len({x["kp_id"] for x in path}) == len(path) == 1800
    assert path[-1]["kp_id"] == "0"


def graph(*names):
    nodes = [dict(id=k, label=name, description="使用队列逐层访问图中节点", properties={"category": "方法"})
             for k, name in names]
    return dict(nodes=nodes, edges=[], total_nodes=len(nodes))


def test_alias_rewire():
    a, b = graph(("a", "广度优先搜索（BFS）")), graph(("b", "BFS"), ("c", "队列"))
    b["edges"].append(dict(source="c", target="b", type="PRECEDES"))
    view = preview(a, b, 1, 2)
    assert view["merged"] == 1 and view["edges"][0]["target"] == "a"
    assert view["nodes"][0]["properties"]["fused_from"][0]["document_id"] == 2
    assert "fused_from" not in a["nodes"][0]["properties"]
    assert b["edges"][0]["target"] == "b"


@pytest.mark.parametrize("conflict", ["category", "description", "manual", "ambiguous", "partial"])
def test_keep_separate(conflict):
    a, b = graph(("a", "栈")), graph(("b", "栈"))
    n = b["nodes"][0]
    if conflict == "category":
        n["properties"]["category"] = "概念"
    elif conflict == "description":
        n["description"] = "古代供旅客休息的场所"
    elif conflict == "manual":
        n["properties"]["is_manual"] = True
    elif conflict == "ambiguous":
        b["nodes"].append(dict(n, id="c"))
    else:
        a["truncated"] = True
    assert preview(a, b, 1, 2)["merged"] == 0


@pytest.mark.parametrize("kind,options,answer", [
    ("SINGLE", ["甲", "乙", "丙", "丁"], "A"),
    ("MULTI", ["甲", "乙", "丙", "丁"], ["A", "B"]),
    ("JUDGE", [], False), ("ESSAY", [], "示例"), ("FILL", ["先进先出"], None),
])
def test_draft(kind, options, answer):
    body = QuestionDraft(course_id=1, kp_id="x", q_type=kind, difficulty=2)
    raw = dict(stem="队列的特性___", options=options, answer=answer, quote="先进先出", analysis="队首先出")
    draft = parse_draft(raw, body, "队列先进先出")
    assert draft["kp_id"] == "x" and draft["answer"]
    with pytest.raises(ValueError):
        parse_draft(raw, body, "无依据")
    if kind in ("SINGLE", "MULTI"):
        with pytest.raises(ValueError):
            parse_draft(dict(raw, options=["甲"] * 4), body, "先进先出")
        with pytest.raises(ValueError):
            parse_draft(dict(raw, answer=["E"]), body, "先进先出")


def test_rubric():
    blanks = [dict(key=1, label="甲", score=30), dict(key=2, label="乙", score=70)]
    items = [dict(key=1, credit=1, reason="正确"), dict(key=2, credit=0.5, reason="少单位")]
    raw = dict(items=items, score=100, comment="检查单位")
    assert _grade_result(raw, blanks)["score"] == 65
    with pytest.raises(ValueError):
        _grade_result(raw, blanks[::-1])
    with pytest.raises(ValueError):
        _grade_result(dict(score=True, comment="正确"), [])
    essay = dict(items=[dict(label="定义", weight=100, credit=0.8, reason="缺条件")], comment="补全条件")
    assert _grade_result(essay, [])["score"] == 80
    essay["items"][0]["weight"] = 0
    with pytest.raises(ValueError):
        _grade_result(essay, [])


def test_scope(client, teacher, sql_db_ready, monkeypatch):
    from app.services import question_draft
    from app.services.kg_manager import KnowledgeGraphManager

    db, uid = sql_db_ready, teacher["user_id"]
    h = teacher["headers"]
    a, b = [db.create_course(n, uid, tenant_id=1) for n in ("主课", "其他课程")]
    x, y, z = [db.create_document(cid, uid, "教材.pdf", "PDF", 123) for cid in (a, a, b)]
    calls = []

    def read(cid, did, limit):
        calls.append(did)
        return graph((str(did), "队列"))

    monkeypatch.setattr(KnowledgeGraphManager, "get_graph_v1", read)
    url = f"/api/v1/graph/{a}/fusion-preview?document_id={x}&other_id="
    assert client.get(url + str(z), headers=h).json()["code"] == 4003
    assert not calls
    assert client.get(url + str(y), headers=h).json()["data"]["merged"] == 1
    monkeypatch.setattr(question_draft.settings, "LLM_API_KEY", "mock")
    monkeypatch.setattr(question_draft, "generate", lambda body, user: {"kp_id": body.kp_id})
    body = dict(course_id=a, kp_id="x", difficulty=3, q_type="ESSAY")
    assert client.post("/api/v1/questions/draft", headers=h, json=body).json()["data"]["kp_id"] == "x"
    assert not db._query("SELECT question_id FROM t_question WHERE course_id=?", (a,))


def test_shared_alias_is_not_identity():
    view = preview(graph(("a", "动态规划（DP）")), graph(("b", "数据处理（DP）")), 1, 2)
    assert view["merged"] == 0
    assert view["decisions"][0]["reason"] == "仅共享别名"


def test_draft_gateway(client, teacher, sql_db_ready, monkeypatch):
    from types import SimpleNamespace
    from app.core.usage import current_usage
    from app.services import question_draft

    uid = teacher["user_id"]
    cid = sql_db_ready.create_course("模型草稿", uid, tenant_id=1)

    def query(cypher, params):
        assert params == {"cid": cid, "kid": "queue"}
        return [{"name": "队列", "description": "队列具有先进先出的特性"}]

    def chat(self, **kwargs):
        assert current_usage().course_id == cid and current_usage().user_id == uid
        assert self.operation == "question_draft"
        assert "先进先出" in kwargs["messages"][1]["content"]
        msg = SimpleNamespace(content='{"stem":"队列有什么特性？","options":["先进先出","后进先出","随机","无序"],'
                                      '"answer":"A","analysis":"最早入队的元素先出队","quote":"先进先出"}')
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    monkeypatch.setattr(question_draft.db, "query", query)
    monkeypatch.setattr(question_draft.settings, "LLM_API_KEY", "mock")
    monkeypatch.setattr(question_draft.AIGateway, "chat", chat)
    body = dict(course_id=str(cid), kp_id="queue", difficulty=2, q_type="SINGLE")
    response = client.post("/api/v1/questions/draft", headers=teacher["headers"], json=body).json()
    assert response["code"] == 0
    draft = response["data"]
    assert draft["answer"] == "A" and draft["options"][0] == {"key": "A", "text": "先进先出"}
    assert draft["quote"] == "先进先出"


def test_review_lifecycle(client, teacher, sql_db_ready, monkeypatch, auth_helpers):
    from app.services.kg_manager import KnowledgeGraphManager
    db, uid = sql_db_ready, teacher["user_id"]
    cid = db.create_course("跨文档审核", uid, tenant_id=1)
    a, b = [db.create_document(cid, uid, f"{i}.pdf", "PDF", 100) for i in range(2)]
    graphs = {a: graph(("a", "队列"), ("x", "广搜")), b: graph(("b", "队列"), ("y", "遍历"))}
    monkeypatch.setattr(KnowledgeGraphManager, "get_graph_v1", lambda cid, did, limit: graphs[did])
    url = f"/api/v1/graph/{cid}/fusion-"
    h = teacher["headers"]

    def view(left=a, right=b):
        return client.get(url + f"preview?document_id={left}&other_id={right}&confirmed_only=true",
                          headers=h).json()["data"]

    def review(revision, decision, x="a", y="b", headers=h):
        return client.post(url + "review", headers=headers, json={
            "revision": revision, "decision": decision, "left_id": x, "right_id": y,
            "document_id": a, "other_id": b,
        })

    assert view()["merged"] == 0
    assert review(0, "ACCEPT", headers=auth_helpers.make_user()["headers"]).status_code == 403
    assert review(0, "ACCEPT", "b", "a").json()["code"] == 4009
    assert review(0, "ACCEPT").json()["code"] == 0
    assert view(b, a)["merged"] == 1
    assert review(0, "RESET").json()["code"] == 4009
    assert review(1, "ACCEPT", "x", "b").json()["code"] == 4009
    assert review(1, "RESET").json()["code"] == 0
    assert review(2, "REJECT").json()["code"] == 0
    assert view()["decisions"][0]["status"] == "REJECT"
    assert review(3, "ACCEPT", "x", "y").json()["code"] == 0
    assert view()["merged"] == 1
    db.delete_fusion_by_document(cid, b)
    assert not db.cross_reviews(cid, a, b)


def test_material_retry_and_save(client, teacher, sql_db_ready, monkeypatch):
    from types import SimpleNamespace
    from app.services import question_draft
    import json
    db, uid = sql_db_ready, teacher["user_id"]
    cid = db.create_course("出题审核", uid, tenant_id=1)
    did = db.create_document(cid, uid, "讲义.pdf", "PDF", 12)
    calls = []

    def chat(self, **kwargs):
        calls.append(kwargs["messages"])
        obj = dict(stem="队列遵循______原则。", options=["先进先出"], analysis="先到先出", quote="先进先出")
        msg = SimpleNamespace(content=json.dumps(obj) if len(calls) == 2 else "非法 JSON")
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    monkeypatch.setattr(question_draft.settings, "LLM_API_KEY", "mock")
    monkeypatch.setattr(question_draft.AIGateway, "chat", chat)
    h = teacher["headers"]
    base = dict(course_id=str(cid), document_id=str(did))
    body = dict(**base, q_type="FILL", difficulty=2, material="队列先进先出")
    draft = client.post("/api/v1/questions/draft", headers=h, json=body).json()["data"]
    assert len(calls) == 2 and draft["options"][0]["answer"] == "先进先出"
    assert not db._query("SELECT * FROM t_question WHERE course_id=?", (cid,))
    result = client.post("/api/v1/questions/import/commit", headers=h,
                         json=dict(**base, items=[draft, draft], activate=True, source="LLM")).json()["data"]
    assert db._query_one("SELECT source FROM t_question_import_batch WHERE batch_id=?", (result["batch_id"],))["source"] == "LLM"
    assert result["imported"] == 1 and result["skipped"][0]["index"] == 1
    assert client.post("/api/v1/questions/draft", headers=h, json=body).json()["code"] == 4009
    assert len(calls) == 4
