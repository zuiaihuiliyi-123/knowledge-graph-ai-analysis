"""用量记账上下文与响应解析。"""
from app.core import usage as usage_mod
from app.core.usage import (
    current_usage,
    record_usage,
    track_usage,
    usage_from_response,
)


class _Usage:
    prompt_tokens = 11
    completion_tokens = 7
    total_tokens = 18


class _Resp:
    def __init__(self, usage):
        self.usage = usage


class TestUsageParsing:
    def test_dict_usage(self):
        assert usage_from_response(_Resp({"prompt_tokens": 1, "completion_tokens": 2,
                                          "total_tokens": 3})) == (1, 2, 3)

    def test_object_usage(self):
        assert usage_from_response(_Resp(_Usage())) == (11, 7, 18)

    def test_missing_usage_is_none(self):
        assert usage_from_response(_Resp(None)) is None
        assert usage_from_response(object()) is None


class TestContext:
    def test_nested_context_restored(self):
        assert current_usage() is None
        with track_usage("qa", user_id=1, course_id=2, source="api"):
            assert current_usage().operation == "qa"
            with track_usage("extraction", user_id=3, source="background"):
                assert current_usage().operation == "extraction"
            assert current_usage().operation == "qa"
        assert current_usage() is None

    def test_record_usage_carries_context(self, monkeypatch):
        captured = {}

        def fake_insert(**kw):
            captured.update(kw)
            return 1

        monkeypatch.setattr(usage_mod, "_enabled", lambda: True)
        monkeypatch.setattr("app.db.database.sql_db.insert_ai_usage", fake_insert)

        with track_usage("qa", user_id=1, course_id=2, document_id=3,
                         tenant_id=4, source="api"):
            record_usage("llm", _Resp(_Usage()), model="deepseek-chat")

        assert captured["user_id"] == 1
        assert captured["course_id"] == 2
        assert captured["document_id"] == 3
        assert captured["tenant_id"] == 4
        assert captured["operation"] == "qa"
        assert captured["provider"] == "llm"
        assert captured["total_tokens"] == 18
        assert captured["reported"] == 1

    def test_missing_usage_marked_unreported(self, monkeypatch):
        captured = {}
        monkeypatch.setattr(usage_mod, "_enabled", lambda: True)
        monkeypatch.setattr(
            "app.db.database.sql_db.insert_ai_usage",
            lambda **kw: captured.update(kw) or 1,
        )
        record_usage("llm", _Resp(None), operation="qa")
        assert captured["reported"] == 0
        assert captured["total_tokens"] == 0

    def test_insert_failure_is_swallowed(self, monkeypatch):
        monkeypatch.setattr(usage_mod, "_enabled", lambda: True)

        def boom(**kw):
            raise RuntimeError("db down")

        monkeypatch.setattr("app.db.database.sql_db.insert_ai_usage", boom)
        record_usage("llm", _Resp(_Usage()), operation="qa")   # 不应抛异常

    def test_disabled_recording_skips(self, monkeypatch):
        monkeypatch.setattr(usage_mod, "_enabled", lambda: False)

        def must_not_write(**kw):
            raise AssertionError("关闭记账后不应写库")

        monkeypatch.setattr("app.db.database.sql_db.insert_ai_usage", must_not_write)
        record_usage("llm", _Resp(_Usage()), operation="qa")
