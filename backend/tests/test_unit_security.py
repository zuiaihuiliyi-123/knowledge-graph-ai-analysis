"""单元测试：core/security.py 密码哈希与校验（PBKDF2-SHA256）"""
import pytest

from app.core.security import PBKDF2_ITERATIONS, hash_password, verify_password


class TestHashPassword:
    def test_roundtrip(self):
        """哈希-校验闭环：同一密码可验证通过"""
        stored = hash_password("S3cret!")
        assert verify_password("S3cret!", stored)

    def test_wrong_password_rejected(self):
        stored = hash_password("correct")
        assert not verify_password("wrong", stored)

    def test_random_salt_produces_different_hashes(self):
        """同一密码两次哈希结果必须不同（随机盐）"""
        assert hash_password("same") != hash_password("same")

    def test_hash_format_salt_dollar_hex(self):
        stored = hash_password("abc")
        salt, hash_hex = stored.split("$", 1)
        assert len(salt) == 32            # token_hex(16) -> 32 hex 字符
        assert len(hash_hex) == 64        # sha256 -> 32 字节 -> 64 hex
        int(hash_hex, 16)                 # 合法十六进制

    def test_unicode_password(self):
        stored = hash_password("密码测试123")
        assert verify_password("密码测试123", stored)


class TestVerifyPasswordMalformed:
    @pytest.mark.parametrize("stored", [
        "",                       # 空串
        "<not-implemented>",      # 旧版占位值
        "no-dollar-sign",         # 缺分隔符
        "salt$nothexzz",          # 非法 hex（compare_digest 不应抛异常）
    ])
    def test_malformed_stored_returns_false(self, stored):
        """格式非法的存储值一律返回 False，且不抛异常"""
        assert not verify_password("anything", stored)

    def test_none_stored_returns_false(self):
        assert not verify_password("pw", None)

    def test_iterations_constant_reasonable(self):
        """迭代次数下限保护：不得低于 10k（防降级攻击/误改）"""
        assert PBKDF2_ITERATIONS >= 10_000
