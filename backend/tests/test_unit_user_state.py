"""单元测试：core/user_state.py 账号态缓存与租户可用性。

数据库访问通过 monkeypatch `sql_db.get_user_auth_state` 替身，纯单元测试。
"""
import pytest

from app.core import user_state as us


@pytest.fixture(autouse=True)
def _clean_cache():
    us.invalidate_user_state()
    yield
    us.invalidate_user_state()


def _row(**over):
    base = {"user_id": 1, "username": "u", "role": "student", "is_active": 1,
            "must_change_password": 0, "token_version": 0,
            "tenant_id": 1, "tenant_status": 1}
    base.update(over)
    return base


class TestTenantActive:
    def test_platform_admin_always_active(self, monkeypatch):
        """tenant_id 为 NULL 的平台管理员不受租户状态限制"""
        monkeypatch.setattr(us.sql_db, "get_user_auth_state",
                            lambda uid: _row(tenant_id=None, tenant_status=None))
        state = us.load_user_state(1)
        assert state["tenant_id"] is None
        assert state["tenant_active"] is True

    def test_enabled_tenant_active(self, monkeypatch):
        monkeypatch.setattr(us.sql_db, "get_user_auth_state", lambda uid: _row())
        assert us.load_user_state(1)["tenant_active"] is True

    def test_disabled_tenant_inactive(self, monkeypatch):
        monkeypatch.setattr(us.sql_db, "get_user_auth_state",
                            lambda uid: _row(tenant_status=0))
        assert us.load_user_state(1)["tenant_active"] is False

    def test_missing_tenant_row_inactive(self, monkeypatch):
        """LEFT JOIN 未命中时 tenant_status 为 None，但 tenant_id 非空 → fail-safe 停用"""
        monkeypatch.setattr(us.sql_db, "get_user_auth_state",
                            lambda uid: _row(tenant_id=9, tenant_status=None))
        assert us.load_user_state(1)["tenant_active"] is False

    def test_missing_user_returns_none(self, monkeypatch):
        monkeypatch.setattr(us.sql_db, "get_user_auth_state", lambda uid: None)
        assert us.load_user_state(1) is None


class TestCache:
    def test_cache_hit_avoids_db(self, monkeypatch):
        calls = []

        def fake(uid):
            calls.append(uid)
            return _row(user_id=uid)

        monkeypatch.setattr(us.sql_db, "get_user_auth_state", fake)
        us.load_user_state(1)
        us.load_user_state(1)
        assert calls == [1]

    def test_invalidate_tenant_only_clears_matching_users(self, monkeypatch):
        calls = []

        def fake(uid):
            calls.append(uid)
            if uid == 1:
                return _row(user_id=1, tenant_id=1)
            return _row(user_id=2, tenant_id=2)

        monkeypatch.setattr(us.sql_db, "get_user_auth_state", fake)
        us.load_user_state(1)
        us.load_user_state(2)
        calls.clear()

        removed = us.invalidate_tenant_state(2)
        assert removed == 1
        us.load_user_state(1)      # 租户 1 仍命中缓存
        assert calls == []
        us.load_user_state(2)      # 租户 2 已失效，重新查库
        assert calls == [2]

    def test_invalidate_tenant_none_is_noop(self):
        assert us.invalidate_tenant_state(None) == 0
