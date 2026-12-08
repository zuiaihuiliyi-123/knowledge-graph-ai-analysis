"""路由收口回归：canonical /api/v1 与 legacy 旧路径双注册。

旧路径保留一个版本周期（deprecated，不进 OpenAPI），避免外部脚本立即 404；
canonical 必须是 /api/v1，且两边指向同一批 handler。
"""


def _paths():
    from app.main import app
    return {route.path for route in app.routes}


class TestAuthRoutes:
    def test_both_prefixes_registered(self):
        paths = _paths()
        assert "/api/v1/auth/login" in paths
        assert "/api/auth/login" in paths
        assert "/api/v1/auth/register" in paths
        assert "/api/auth/register" in paths

    def test_legacy_hidden_from_openapi(self):
        from app.main import app
        schema = app.openapi()["paths"]
        assert "/api/v1/auth/login" in schema
        assert "/api/auth/login" not in schema


class TestKgRoutes:
    def test_both_prefixes_registered(self):
        paths = _paths()
        assert "/api/v1/kg/all" in paths
        assert "/api/kg/all" in paths

    def test_legacy_hidden_from_openapi(self):
        from app.main import app
        schema = app.openapi()["paths"]
        assert "/api/v1/kg/stats" in schema
        assert "/api/kg/stats" not in schema
