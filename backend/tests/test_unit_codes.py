"""单元测试：core/codes.py 加课码 / 邀请令牌 / 教师邀请码生成与归一化"""
import re

import pytest

from app.core.codes import (JOIN_CODE_ALPHABET, format_teacher_invite_code,
                            gen_invite_token, gen_join_code,
                            gen_teacher_invite_code, normalize_join_code,
                            normalize_teacher_invite_code)


class TestJoinCode:
    def test_default_length_8(self):
        assert len(gen_join_code()) == 8

    @pytest.mark.parametrize("given,expected", [(1, 6), (5, 6), (6, 6),
                                                (7, 7), (8, 8), (9, 8), (100, 8)])
    def test_length_clamped_6_to_8(self, given, expected):
        assert len(gen_join_code(given)) == expected

    def test_alphabet_excludes_confusing_chars(self):
        """字母表剔除 0/O/1/I/L 等手抄易混字符"""
        for ch in "0O1IL":
            assert ch not in JOIN_CODE_ALPHABET
        for _ in range(50):
            code = gen_join_code()
            assert re.fullmatch(rf"[{JOIN_CODE_ALPHABET}]+", code)

    def test_randomness(self):
        assert len({gen_join_code() for _ in range(100)}) > 90

    def test_normalize_strips_whitespace_and_uppercases(self):
        assert normalize_join_code(" ab c d ") == "ABCD"
        assert normalize_join_code(None) == ""
        assert normalize_join_code("") == ""


class TestInviteToken:
    def test_min_length_16(self):
        assert len(gen_invite_token(1)) >= 16
        assert len(gen_invite_token(32)) >= 16

    def test_url_safe(self):
        token = gen_invite_token(48)
        assert re.fullmatch(r"[A-Za-z0-9_-]+", token)


class TestTeacherInviteCode:
    def test_grouped_format(self):
        code = gen_teacher_invite_code(12)
        assert re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}", code)

    def test_min_length_8(self):
        code = gen_teacher_invite_code(4)     # 小于 8 会被抬到 8
        raw = code.replace("-", "")
        assert len(raw) == 8

    def test_normalize_and_format_roundtrip(self):
        code = gen_teacher_invite_code(12)
        norm = normalize_teacher_invite_code(code)
        assert "-" not in norm
        assert format_teacher_invite_code(norm) == code

    def test_normalize_tolerates_fullwidth_dash_and_spaces(self):
        """归一化要能容忍从聊天软件复制来的空格与全角横线"""
        norm = normalize_teacher_invite_code("ab cd－ef gh")
        assert norm == "ABCDEFGH"
        assert normalize_teacher_invite_code(None) == ""
