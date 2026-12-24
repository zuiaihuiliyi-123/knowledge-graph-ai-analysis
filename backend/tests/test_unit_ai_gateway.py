"""AI 网关：异常分类、有限重试、真实调用记账与硬限额。"""
import asyncio
from datetime import datetime, timedelta

import pytest

from app.core import usage as usage_mod
from app.core.ai_gateway import AIGateway, AIRequestError
from app.core.config import settings
from app.core.usage import UsageLimitExceeded, enforce_usage_limits, track_usage
from app.db.database import sql_db


class _HttpError(Exception):
    def __init__(self, status_code, message="upstream error", headers=None):
        super().__init__(message)
        self.status_code = status_code
        self.response = type("Response", (), {"headers": headers or {}})()


class _Usage:
    prompt_tokens = 5
    completion_tokens = 7
    total_tokens = 12


class _Response:
    usage = _Usage()


class _Completions:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class _Client:
    def __init__(self, outcomes):
        self.chat = type("Chat", (), {})()
        self.chat.completions = _Completions(outcomes)


@pytest.fixture
def gateway_settings(monkeypatch):
    monkeypatch.setattr(settings, "AI_MAX_RETRIES", 2, raising=False)
    monkeypatch.setattr(settings, "AI_RETRY_BASE_DELAY", 0.25, raising=False)
    monkeypatch.setattr(settings, "AI_RETRY_MAX_DELAY", 2.0, raising=False)
    monkeypatch.setattr(settings, "AI_RETRY_JITTER", 0.0, raising=False)
    monkeypatch.setattr(settings, "AI_USER_DAILY_TOKEN_LIMIT", 0, raising=False)
    monkeypatch.setattr(settings, "AI_COURSE_DAILY_TOKEN_LIMIT", 0, raising=False)
    monkeypatch.setattr(settings, "AI_TENANT_DAILY_TOKEN_LIMIT", 0, raising=False)
    monkeypatch.setattr(settings, "AI_GLOBAL_DAILY_TOKEN_LIMIT", 0, raising=False)
    monkeypatch.setattr(settings, "AI_USER_REQUESTS_PER_MINUTE", 0, raising=False)
    monkeypatch.setattr(settings, "AI_COURSE_REQUESTS_PER_MINUTE", 0, raising=False)
    monkeypatch.setattr(settings, "AI_TENANT_REQUESTS_PER_MINUTE", 0, raising=False)
    monkeypatch.setattr(settings, "AI_GLOBAL_REQUESTS_PER_MINUTE", 0, raising=False)


def _gateway(client):
    return AIGateway(client, provider="llm", model="test-model", operation="qa")


@pytest.mark.parametrize("module_name,class_name", [
    ("app.services.knowledge_extractor", "KnowledgeExtractor"),
    ("app.services.qa_service", "QAService"),
    ("app.services.question_extractor", "QuestionExtractor"),
    ("app.services.relation_completion", "RelationCompleter"),
])
def test_openai_builtin_retries_disabled_to_avoid_nested_retry(
        module_name, class_name, monkeypatch):
    import importlib
    module = importlib.import_module(module_name)
    captured = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(module, "OpenAI", FakeOpenAI)
    getattr(module, class_name)()
    assert captured["max_retries"] == 0


def test_embedding_builtin_retries_disabled(monkeypatch):
    from app.services import embedding
    captured = {}

    class FakeOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(embedding, "OpenAI", FakeOpenAI)
    monkeypatch.setattr(settings, "EMBEDDING_API_KEY", "test-key")
    embedding.EmbeddingClient()
    assert captured["max_retries"] == 0


def test_transient_error_retries_then_succeeds(gateway_settings, monkeypatch):
    client = _Client([_HttpError(429), _Response()])
    sleeps = []
    records = []
    monkeypatch.setattr("app.core.ai_gateway.time.sleep", sleeps.append)
    monkeypatch.setattr("app.core.ai_gateway.record_usage",
                        lambda *args, **kwargs: records.append((args, kwargs)))

    result = _gateway(client).chat(messages=[{"role": "user", "content": "问题"}],
                                   max_tokens=20)

    assert result is not None
    assert client.chat.completions.calls == 2
    assert sleeps == [0.25]
    assert len(records) == 2
    assert records[0][1]["reported"] == 0
    assert records[1][1]["reported"] == 1


def test_auth_error_is_not_retried_and_keeps_safe_message(gateway_settings, monkeypatch):
    client = _Client([_HttpError(401, "secret upstream detail")])
    monkeypatch.setattr("app.core.ai_gateway.record_usage", lambda *a, **k: None)

    with pytest.raises(AIRequestError) as caught:
        _gateway(client).chat(messages=[], max_tokens=20)

    assert client.chat.completions.calls == 1
    assert caught.value.kind == "auth"
    assert caught.value.retryable is False
    assert "secret upstream detail" not in str(caught.value)


def test_server_errors_stop_after_configured_retries(gateway_settings, monkeypatch):
    client = _Client([_HttpError(500), _HttpError(502), _HttpError(503)])
    monkeypatch.setattr("app.core.ai_gateway.time.sleep", lambda _: None)
    monkeypatch.setattr("app.core.ai_gateway.record_usage", lambda *a, **k: None)

    with pytest.raises(AIRequestError) as caught:
        _gateway(client).chat(messages=[], max_tokens=20)

    assert client.chat.completions.calls == 3
    assert caught.value.kind == "service_unavailable"
    assert caught.value.retryable is True


def test_retry_after_header_controls_backoff(gateway_settings, monkeypatch):
    client = _Client([
        _HttpError(429, headers={"Retry-After": "1.5"}),
        _Response(),
    ])
    sleeps = []
    monkeypatch.setattr("app.core.ai_gateway.time.sleep", sleeps.append)
    monkeypatch.setattr("app.core.ai_gateway.record_usage", lambda *a, **k: None)

    _gateway(client).chat(messages=[], max_tokens=20)

    assert sleeps == [1.5]


def test_usage_limit_rejects_before_external_call(gateway_settings, monkeypatch):
    client = _Client([_Response()])

    def reject(*args, **kwargs):
        raise UsageLimitExceeded("user", 100, 100, 1)

    monkeypatch.setattr("app.core.ai_gateway.enforce_usage_limits", reject)

    with pytest.raises(UsageLimitExceeded):
        _gateway(client).chat(messages=[], max_tokens=20)
    assert client.chat.completions.calls == 0


def test_ai_error_maps_to_http_503_without_upstream_detail():
    from app.main import ai_request_exception_handler
    response = asyncio.run(ai_request_exception_handler(
        None, AIRequestError("auth", retryable=False, detail="secret")))
    assert response.status_code == 503
    assert b"secret" not in response.body


def test_quota_error_maps_to_http_429():
    from app.main import usage_limit_exception_handler
    response = asyncio.run(usage_limit_exception_handler(
        None, UsageLimitExceeded("user", 100, 100, 1)))
    assert response.status_code == 429


def test_stream_creation_defers_success_usage_and_keeps_request_context(
        gateway_settings, monkeypatch):
    stream = object()
    client = _Client([stream])
    checks = []
    records = []
    ctx = usage_mod.UsageContext("qa_stream", user_id=7, course_id=8)
    monkeypatch.setattr("app.core.ai_gateway.enforce_usage_limits",
                        lambda tokens, ctx=None: checks.append((tokens, ctx)))
    monkeypatch.setattr("app.core.ai_gateway.record_usage",
                        lambda *args, **kwargs: records.append((args, kwargs)))

    result = _gateway(client).stream_chat(
        usage_ctx=ctx, messages=[], max_tokens=20, stream=True)

    assert result is stream
    assert checks[0][1] is ctx
    assert records == []


def test_chat_estimate_includes_prompt_and_completion_budget():
    kwargs = {
        "messages": [{"role": "user", "content": "abcdefghij"}],
        "max_tokens": 20,
    }
    assert AIGateway.estimate_chat_tokens(kwargs) >= 20


def _insert_usage(*, user_id=None, course_id=None, tenant_id=None,
                  total_tokens=0, request_count=1, created_at=None):
    sql_db._execute(
        "INSERT INTO t_ai_usage (tenant_id, user_id, course_id, operation, provider, "
        "total_tokens, request_count, reported, created_at) "
        "VALUES (?, ?, ?, 'qa', 'llm', ?, ?, 1, ?)",
        (tenant_id, user_id, course_id, total_tokens, request_count,
         created_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )


def test_usage_context_backfills_tenant_from_course(monkeypatch):
    monkeypatch.setattr(usage_mod, "_lookup_tenant",
                        lambda user_id, course_id: 88, raising=False)
    with track_usage("qa", user_id=1, course_id=2) as ctx:
        assert ctx.tenant_id == 88


def test_user_daily_token_limit_uses_reported_usage(sql_db_ready, gateway_settings):
    user_id = 990001
    _insert_usage(user_id=user_id, total_tokens=90)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "AI_USER_DAILY_TOKEN_LIMIT", 100, raising=False)
    try:
        with track_usage("qa", user_id=user_id):
            enforce_usage_limits(10)
            with pytest.raises(UsageLimitExceeded) as caught:
                enforce_usage_limits(11)
        assert caught.value.scope == "user"
    finally:
        monkeypatch.undo()


def test_old_usage_does_not_consume_current_minute(sql_db_ready, gateway_settings):
    user_id = 990002
    old = (datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
    _insert_usage(user_id=user_id, request_count=3, created_at=old)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "AI_USER_REQUESTS_PER_MINUTE", 3, raising=False)
    try:
        with track_usage("qa", user_id=user_id):
            enforce_usage_limits(1)
    finally:
        monkeypatch.undo()


def test_course_limit_is_independent_from_other_courses(sql_db_ready, gateway_settings):
    _insert_usage(course_id=990003, total_tokens=50)
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "AI_COURSE_DAILY_TOKEN_LIMIT", 50, raising=False)
    try:
        with track_usage("qa", course_id=990004):
            enforce_usage_limits(1)
        with track_usage("qa", course_id=990003), pytest.raises(UsageLimitExceeded):
            enforce_usage_limits(1)
    finally:
        monkeypatch.undo()


def test_limits_require_usage_recording(sql_db_ready, gateway_settings, monkeypatch):
    monkeypatch.setattr(settings, "USAGE_RECORDING", False)
    monkeypatch.setattr(settings, "AI_USER_DAILY_TOKEN_LIMIT", 100, raising=False)
    with track_usage("qa", user_id=990006), pytest.raises(RuntimeError, match="USAGE_RECORDING"):
        enforce_usage_limits(1)


def test_usage_query_failure_fails_closed_when_limit_enabled(sql_db_ready, gateway_settings, monkeypatch):
    monkeypatch.setattr(settings, "AI_USER_DAILY_TOKEN_LIMIT", 100, raising=False)
    monkeypatch.setattr(usage_mod, "_usage_since",
                        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("db down")))
    with track_usage("qa", user_id=990005), pytest.raises(RuntimeError, match="用量控制不可用"):
        enforce_usage_limits(1)
