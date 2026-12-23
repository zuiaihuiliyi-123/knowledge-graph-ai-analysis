"""单元测试：services/knowledge_extractor.py 的纯函数辅助逻辑

覆盖点：实体名规范化、全角转半角、置信度解析边界、异常分类、
JSON 模式拒绝判定、抽取结果结构校验、LLM 输出 JSON 解析兜底。
"""
import asyncio

import pytest

from app.core.ai_gateway import AIRequestError

from app.services.knowledge_extractor import (
    ExtractionSchemaError, KnowledgeExtractor, _classify_extraction_error,
    _fullwidth_to_halfwidth, _is_code_symbol, _is_json_mode_rejection,
    _normalize_entity_name, _parse_confidence, _validate_extraction_payload)


class TestFullwidthToHalfwidth:
    def test_fullwidth_ascii(self):
        assert _fullwidth_to_halfwidth("ＣＮＮ") == "CNN"
        assert _fullwidth_to_halfwidth("１２３") == "123"

    def test_fullwidth_space(self):
        assert _fullwidth_to_halfwidth("Ａ　Ｂ") == "A B"

    def test_non_fullwidth_unchanged(self):
        assert _fullwidth_to_halfwidth("神经网络") == "神经网络"
        assert _fullwidth_to_halfwidth("ABC") == "ABC"


class TestNormalizeEntityName:
    def test_fullwidth_english_uppercased(self):
        assert _normalize_entity_name("ＣＮＮ") == "CNN"

    def test_pure_english_uppercased(self):
        """纯英文缩写统一大写，合并 cnn/CNN/ＣＮＮ"""
        assert _normalize_entity_name("cnn") == "CNN"
        assert _normalize_entity_name("Cnn") == "CNN"

    def test_chinese_not_uppercased(self):
        assert _normalize_entity_name("卷积神经网络") == "卷积神经网络"

    def test_english_with_spaces_preserved(self):
        """含空格的英文名（如 Python 编程）不整体大写"""
        assert _normalize_entity_name("Python 基础") == "Python 基础"

    def test_whitespace_collapsed(self):
        assert _normalize_entity_name("  深度   学习  ") == "深度 学习"

    def test_empty_input(self):
        assert _normalize_entity_name("") == ""
        assert _normalize_entity_name(None) == ""


class TestIsCodeSymbol:
    @pytest.mark.parametrize("name", [
        "equals()",           # 纯 ASCII 函数调用
        "BUILD_TREE()",       # 全大写函数调用
        "UPDATE_HEIGHT",      # 全大写下划线标识符
        "==",                 # 纯运算符
        "",                   # 空名
        None,
    ])
    def test_code_symbols_detected(self, name):
        assert _is_code_symbol(name) is True

    @pytest.mark.parametrize("name", [
        "时间复杂度 O(n)",      # 含中文，括号是正常表达
        "CNN",
        "卷积神经网络",
        "a+b",                 # 含运算符但不是纯运算符
    ])
    def test_knowledge_points_kept(self, name):
        assert _is_code_symbol(name) is False

    def test_formula_category_skips_paren_rule(self):
        """category=公式 时不走函数调用判定"""
        assert _is_code_symbol("f(x)", category="公式") is False

    @pytest.mark.parametrize("name", [
        "O(n)",                # 回归（缺陷 D2）：数学记号不是代码符号
        "f(x)",                # 同上：单字母函数记号
    ])
    def test_math_notation_not_code_symbol(self, name):
        assert _is_code_symbol(name) is False


class TestParseConfidence:
    @pytest.mark.parametrize("value,expected", [
        (0.5, 0.5), ("0.8", 0.8), (0, 0.0), (1, 1.0),
    ])
    def test_valid_values(self, value, expected):
        assert _parse_confidence(value) == expected

    @pytest.mark.parametrize("value", [
        None, "abc", {}, -0.1, 1.1, 2.0,  # 缺失 / 非法类型 / 越界
    ])
    def test_invalid_values_return_none(self, value):
        assert _parse_confidence(value) is None

    def test_boundary_zero_and_one_kept(self):
        """[0,1] 闭区间边界必须保留（边界值测试）"""
        assert _parse_confidence(0.0) == 0.0
        assert _parse_confidence(1.0) == 1.0


class FakeHttpError(Exception):
    def __init__(self, status_code, msg=""):
        super().__init__(msg)
        self.status_code = status_code


class TestClassifyExtractionError:
    def test_auth_error_not_retryable(self):
        etype, _, retryable = _classify_extraction_error(FakeHttpError(401, "invalid api key"))
        assert etype == "auth" and retryable is False

    def test_rate_limit_retryable(self):
        etype, _, retryable = _classify_extraction_error(FakeHttpError(429))
        assert etype == "rate_limit" and retryable is True

    def test_timeout_retryable(self):
        etype, _, retryable = _classify_extraction_error(TimeoutError("timed out"))
        assert etype == "timeout" and retryable is True

    def test_connection_retryable(self):
        etype, _, retryable = _classify_extraction_error(ConnectionError("connection refused"))
        assert etype == "network" and retryable is True

    def test_bad_request_not_retryable(self):
        etype, _, retryable = _classify_extraction_error(FakeHttpError(400, "bad request"))
        assert etype == "bad_request" and retryable is False

    def test_generic_api_error_retryable(self):
        etype, _, retryable = _classify_extraction_error(RuntimeError("something broke"))
        assert etype == "api_error" and retryable is True


def test_transport_failure_does_not_enter_semantic_retry_loop(monkeypatch):
    extractor = KnowledgeExtractor()
    calls = []

    def fail(_text, _json_mode):
        calls.append(1)
        raise AIRequestError("rate_limit", retryable=True)

    monkeypatch.setattr(extractor, "_request_completion", fail)
    result = asyncio.run(extractor.extract("一段用于验证重试层级的课程文本"))

    assert result["entities"] == []
    assert len(calls) == 1


class TestIsJsonModeRejection:
    def test_response_format_rejected(self):
        assert _is_json_mode_rejection(FakeHttpError(400, "unknown parameter response_format")) is True

    def test_json_object_rejected_typeerror(self):
        assert _is_json_mode_rejection(TypeError("json_object not supported")) is True

    def test_other_400_not_rejection(self):
        """其他 400（如提示词过长）不能误判成兼容性问题"""
        assert _is_json_mode_rejection(FakeHttpError(400, "prompt too long")) is False

    def test_500_not_rejection(self):
        assert _is_json_mode_rejection(FakeHttpError(500, "response_format error")) is False


class TestValidateExtractionPayload:
    def test_root_not_dict_raises(self):
        with pytest.raises(ExtractionSchemaError):
            _validate_extraction_payload(["not", "a", "dict"])

    def test_missing_both_fields_raises(self):
        with pytest.raises(ExtractionSchemaError):
            _validate_extraction_payload({"foo": []})

    def test_entities_not_list_raises(self):
        with pytest.raises(ExtractionSchemaError):
            _validate_extraction_payload({"entities": "oops", "relations": []})

    def test_dirty_items_dropped_individually(self):
        """单条脏数据逐条丢弃，可用的保留，统计 dropped 数"""
        payload = {
            "entities": [
                {"name": "链表", "category": "概念"},
                None,                                    # 非 dict → 丢
                {"name": ""},                            # 空名 → 丢
                {"name": "队列", "category": 123,        # category 非 str → 归一为「概念」
                 "description": None},
            ],
            "relations": [
                {"source": "链表", "target": "队列", "type": "前置知识"},
                {"source": "链表", "type": "前置知识"},   # 缺 target → 丢
                "garbage",                               # 非 dict → 丢
            ],
        }
        clean, dropped = _validate_extraction_payload(payload)
        assert dropped == 4
        assert [e["name"] for e in clean["entities"]] == ["链表", "队列"]
        assert clean["entities"][1]["category"] == "概念"
        assert clean["entities"][1]["description"] == ""
        assert len(clean["relations"]) == 1
        assert clean["relations"][0]["type"] == "前置知识"

    def test_non_str_evidence_normalized(self):
        payload = {"entities": [{"name": "栈", "evidence": 42}], "relations": []}
        clean, _ = _validate_extraction_payload(payload)
        assert clean["entities"][0]["evidence"] == ""


class TestParseJson:
    def test_plain_json(self):
        assert KnowledgeExtractor._parse_json('{"entities": [], "relations": []}') == \
            {"entities": [], "relations": []}

    def test_markdown_fenced(self):
        content = '```json\n{"entities": [{"name": "数组"}], "relations": []}\n```'
        assert KnowledgeExtractor._parse_json(content)["entities"][0]["name"] == "数组"

    def test_prose_wrapped_fallback(self):
        """兜底：剥离说明文字，提取首尾大括号之间的内容"""
        content = '好的，抽取结果如下：{"entities": [], "relations": []} 请查收'
        assert KnowledgeExtractor._parse_json(content) == {"entities": [], "relations": []}

    def test_empty_content_returns_empty_result(self):
        assert KnowledgeExtractor._parse_json("") == {"entities": [], "relations": []}
        assert KnowledgeExtractor._parse_json(None) == {"entities": [], "relations": []}

    def test_unparseable_raises(self):
        with pytest.raises(ValueError):
            KnowledgeExtractor._parse_json("这不是 JSON，也没有任何大括号")
