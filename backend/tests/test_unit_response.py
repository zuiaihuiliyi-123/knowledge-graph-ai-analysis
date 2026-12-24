"""单元测试：core/response.py 统一响应信封"""
from datetime import datetime

from app.core.response import error, success


class TestEnvelope:
    def test_success_shape(self):
        r = success({"a": 1})
        assert r["code"] == 0
        assert r["message"] == "success"
        assert r["data"] == {"a": 1}
        # timestamp 可解析且含时区
        ts = datetime.fromisoformat(r["timestamp"])
        assert ts.tzinfo is not None

    def test_success_default_data_none(self):
        assert success()["data"] is None

    def test_error_shape(self):
        r = error(4003, "无权限")
        assert r["code"] == 4003
        assert r["message"] == "无权限"
        assert r["data"] is None
        datetime.fromisoformat(r["timestamp"])

    def test_success_and_error_code_partition(self):
        """成功恒为 0，失败码非 0 —— 前端靠 code 二分处理"""
        assert success()["code"] == 0
        assert error(2001, "x")["code"] != 0
