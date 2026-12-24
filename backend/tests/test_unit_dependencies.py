"""单元测试：core/dependencies.py JWT 鉴权依赖（分支覆盖）

只构造最小 Request 与 credentials，数据库访问（load_user_state /
sql_db.get_user_by_id）全部 monkeypatch 替身——纯单元测试，不碰真实库。
"""
import datetime

import jwt as pyjwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from app.core import dependencies as dep
from app.core.config import settings
from app.services.auth_service import AuthService


def _request(path="/api/v1/courses"):
    return dep.Request({"type": "http", "method": "GET", "scheme": "http",
                        "server": ("test", 80), "path": path,
                        "query_string": b"", "headers": []}) \
        if hasattr(dep, "Request") else Request({"type": "http", "method": "GET",
                                                 "scheme": "http",
                                                 "server": ("test", 80),
                                                 "path": path,
                                                 "query_string": b"",
                                                 "headers": []})


def _creds(token):
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _state(**over):
    base = {"is_active": 1, "username": "u42", "role": "teacher",
            "token_version": 0, "must_change_password": 0, "tenant_id": 1,
            "tenant_active": True}
    base.update(over)
    return base


def _token(user=None, exp_delta_hours=24, key=None, sub=None):
    user = user or {"user_id": 42, "username": "u42", "role": "teacher",
                    "token_version": 0}
    if exp_delta_hours == 24 and key is None and sub is None:
        return AuthService.issue_token(user)
    payload = {
        "sub": sub if sub is not None else str(user["user_id"]),
        "username": user["username"], "role": user["role"],
        "ver": int(user.get("token_version") or 0),
        "exp": datetime.datetime.now(datetime.timezone.utc)
               + datetime.timedelta(hours=exp_delta_hours),
    }
    return pyjwt.encode(payload, key or settings.SECRET_KEY, algorithm="HS256")


def _patch_state(monkeypatch, state):
    monkeypatch.setattr(dep, "load_user_state", lambda uid: state)


class TestGetCurrentUser:
    def test_valid_token_returns_user(self, monkeypatch):
        _patch_state(monkeypatch, _state())
        user = dep.get_current_user(_request(), _creds(_token()))
        assert user == {"user_id": 42, "username": "u42", "role": "teacher",
                        "tenant_id": 1}

    def test_no_credentials_401(self):
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), None)
        assert e.value.status_code == 401

    def test_expired_token_401(self, monkeypatch):
        _patch_state(monkeypatch, _state())
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token(exp_delta_hours=-1)))
        assert e.value.status_code == 401
        assert "过期" in e.value.detail

    def test_wrong_signature_401(self, monkeypatch):
        _patch_state(monkeypatch, _state())
        bad = _token(key="a-totally-different-secret-key-0123456789abcdef")
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(bad))
        assert e.value.status_code == 401

    def test_non_int_sub_401(self, monkeypatch):
        _patch_state(monkeypatch, _state())
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token(sub="not-an-int")))
        assert e.value.status_code == 401

    def test_account_deleted_401(self, monkeypatch):
        _patch_state(monkeypatch, None)
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token()))
        assert e.value.status_code == 401
        assert "不存在" in e.value.detail

    def test_account_disabled_401(self, monkeypatch):
        _patch_state(monkeypatch, _state(is_active=0))
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token()))
        assert e.value.status_code == 401
        assert "停用" in e.value.detail

    def test_tenant_disabled_401(self, monkeypatch):
        """租户停用后，该租户的旧 token 也必须立即失效（等同组织下线）"""
        _patch_state(monkeypatch, _state(tenant_active=False))
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token()))
        assert e.value.status_code == 401
        assert "组织已停用" in e.value.detail

    def test_token_version_mismatch_401(self, monkeypatch):
        """改密/登出后 token_version+1，旧 token 立即失效"""
        _patch_state(monkeypatch, _state(token_version=1))
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request(), _creds(_token()))
        assert e.value.status_code == 401

    def test_must_change_password_blocks_other_endpoints(self, monkeypatch):
        _patch_state(monkeypatch, _state(must_change_password=1))
        with pytest.raises(HTTPException) as e:
            dep.get_current_user(_request("/api/v1/courses"), _creds(_token()))
        assert e.value.status_code == 403
        assert "修改初始密码" in e.value.detail

    @pytest.mark.parametrize("path", [
        "/api/v1/auth/change-password",
        "/api/auth/change-password",          # legacy 别名仍应放行
    ])
    def test_must_change_password_allows_whitelist(self, monkeypatch, path):
        _patch_state(monkeypatch, _state(must_change_password=1))
        user = dep.get_current_user(_request(path), _creds(_token()))
        assert user["user_id"] == 42

    def test_role_comes_from_db_not_jwt(self, monkeypatch):
        """账号降级随缓存 TTL 收敛：角色以库内值为准，不信 JWT 载荷"""
        _patch_state(monkeypatch, _state(role="student"))
        user = dep.get_current_user(_request(), _creds(_token()))
        assert user["role"] == "student"


class TestRequireTeacher:
    def test_student_rejected_403(self, monkeypatch):
        _patch_state(monkeypatch, _state(role="student"))
        user = dep.get_current_user(_request(), _creds(_token()))
        with pytest.raises(HTTPException) as e:
            dep.require_teacher(user)
        assert e.value.status_code == 403

    def test_teacher_passes(self, monkeypatch):
        _patch_state(monkeypatch, _state())
        user = dep.get_current_user(_request(), _creds(_token()))
        assert dep.require_teacher(user) is user


class TestRequireAdmin:
    def _patch_db_user(self, monkeypatch, row):
        monkeypatch.setattr(dep.sql_db, "get_user_by_id", lambda uid: row)
        monkeypatch.setattr(dep, "load_user_state", lambda uid: _state(role="admin"))

    def test_admin_passes(self, monkeypatch):
        self._patch_db_user(monkeypatch, {"user_id": 42, "username": "root",
                                          "is_active": 1, "role": "admin",
                                          "tenant_id": None})
        user = dep.get_current_user(_request(), _creds(_token()))
        admin = dep.require_admin(user)
        assert admin["role"] == "admin" and admin["username"] == "root"
        assert admin["tenant_id"] is None

    @pytest.mark.parametrize("row", [
        None,                                                   # 账号不存在
        {"user_id": 42, "is_active": 0, "role": "admin"},       # 已停用
        {"user_id": 42, "is_active": 1, "role": "teacher"},     # 已被降级
    ])
    def test_admin_denied_403(self, monkeypatch, row):
        self._patch_db_user(monkeypatch, row)
        user = dep.get_current_user(_request(), _creds(_token()))
        with pytest.raises(HTTPException) as e:
            dep.require_admin(user)
        assert e.value.status_code == 403


class TestRequirePlatformAdmin:
    def _admin(self, tenant_id):
        return {"user_id": 42, "username": "root", "role": "admin",
                "tenant_id": tenant_id}

    def test_platform_admin_passes(self):
        admin = self._admin(None)
        assert dep.require_platform_admin(admin) is admin

    def test_tenant_admin_rejected_403(self):
        """非平台管理员（tenant_id 非空）不能管理租户/用户/课程归属"""
        with pytest.raises(HTTPException) as e:
            dep.require_platform_admin(self._admin(2))
        assert e.value.status_code == 403
        assert "平台管理员" in e.value.detail
