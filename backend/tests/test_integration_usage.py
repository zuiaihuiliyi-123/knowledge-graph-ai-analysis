"""用量记账集成：真实调用点（QA / 抽取缓存 / Embedding）写入 t_ai_usage。"""
import uuid

import pytest

from app.core.usage import track_usage
from app.db.database import sql_db
from app.services import extraction_cache
from app.services.embedding import EmbeddingClient
from app.services.knowledge_extractor import KnowledgeExtractor
from app.services.qa_service import QAService


class _Usage:
    prompt_tokens = 5
    completion_tokens = 7
    total_tokens = 12


class _Message:
    content = '{"entities": [], "relations": []}'


class _Choice:
    message = _Message()
    finish_reason = "stop"


class _ChatResponse:
    choices = [_Choice()]
    usage = _Usage()


class _Completions:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        return self.response


class _Chat:
    def __init__(self, response):
        self.completions = _Completions(response)


class _Client:
    def __init__(self, response):
        self.chat = _Chat(response)


class _EmbData:
    def __init__(self, index, embedding):
        self.index = index
        self.embedding = embedding


class _EmbResponse:
    data = [_EmbData(0, [0.1, 0.2]), _EmbData(1, [0.3, 0.4])]
    usage = _Usage()


class _Embeddings:
    def create(self, **kwargs):
        return _EmbResponse()


class _EmbClient:
    embeddings = _Embeddings()


def _count(operation, provider):
    return sql_db._query_one(
        "SELECT COUNT(*) AS c FROM t_ai_usage WHERE operation = ? AND provider = ?",
        (operation, provider))["c"]


def test_qa_records_llm_usage(sql_db_ready, monkeypatch):
    svc = QAService()
    svc.client = _Client(_ChatResponse())
    monkeypatch.setattr(svc, "search_related_nodes_with_mode",
                        lambda *a, **k: ([], "empty"))
    before = _count("qa", "llm")

    with track_usage("qa", user_id=1, course_id=2, source="api"):
        out = svc._ask_blocking("测试问题", course_id=2)

    assert out["answer"]
    assert _count("qa", "llm") == before + 1
    row = sql_db._query_one(
        "SELECT * FROM t_ai_usage WHERE operation = 'qa' "
        "ORDER BY usage_id DESC LIMIT 1")
    assert row["user_id"] == 1 and row["course_id"] == 2
    assert row["total_tokens"] == 12 and row["reported"] == 1


def test_extraction_cache_hit_records_once(sql_db_ready):
    if not extraction_cache.enabled():
        pytest.skip("EXTRACT_CACHE 已关闭")
    extractor = KnowledgeExtractor()
    extractor.client = _Client(_ChatResponse())
    before = _count("extraction", "llm")
    text = f"缓存记账测试 {uuid.uuid4().hex}"

    extractor._extract_single(text)
    after_first = _count("extraction", "llm")
    extractor._extract_single(text)          # 第二次命中缓存，不请求 LLM
    after_second = _count("extraction", "llm")

    assert after_first == before + 1
    assert after_second == after_first


def test_embedding_records_usage(sql_db_ready):
    client = EmbeddingClient()
    client.client = _EmbClient()
    before = _count("question_labeling", "embedding")
    with track_usage("question_labeling", user_id=1, course_id=2, source="api"):
        vectors = client.embed(["甲", "乙"])
    assert len(vectors) == 2
    assert _count("question_labeling", "embedding") == before + 1
