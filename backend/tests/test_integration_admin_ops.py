"""管理端运维接口集成测试：备份列表/立即备份、运维诊断、日志尾部（仅管理员）。"""
import pytest

from app.core.user_state import invalidate_user_state


@pytest.fixture(scope="module")
def admin_ops(client, sql_db_ready, auth_helpers):
    """注册教师 → 提权为平台管理员 → 重新登录（与租户测试同一套做法）。"""
    user = auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")
    sql_db_ready.set_user_role(user["user_id"], "admin")
    sql_db_ready.set_user_tenant(user["user_id"], None)
    invalidate_user_state(user["user_id"])
    login = auth_helpers.login(user["username"])
    assert login.status_code == 200 and login.json()["code"] == 0, login.text
    data = login.json()["data"]
    return {"user_id": data["user"]["user_id"], "username": user["username"],
            "headers": {"Authorization": f"Bearer {data['access_token']}"}}


def test_ops_endpoints_require_admin(client, teacher):
    for method, path in (("get", "/api/v1/admin/backups"),
                         ("post", "/api/v1/admin/backups"),
                         ("get", "/api/v1/admin/system/diagnostics"),
                         ("get", "/api/v1/admin/system/logs")):
        r = getattr(client, method)(path, headers=teacher["headers"])
        assert r.status_code == 403, (method, path, r.status_code)


def test_backup_list_and_create(client, admin_ops):
    listed = client.get("/api/v1/admin/backups", headers=admin_ops["headers"])
    assert listed.status_code == 200
    body = listed.json()
    assert body["code"] == 0, body
    data = body["data"]
    assert data["dialect"] == "sqlite"
    assert "backup_dir" in data and "schedule_enabled" in data
    assert isinstance(data["backups"], list)

    created = client.post("/api/v1/admin/backups", headers=admin_ops["headers"])
    assert created.status_code == 200
    created_body = created.json()
    assert created_body["code"] == 0, created_body
    manifest = created_body["data"]
    assert manifest["file"].endswith(".bak") and manifest["kind"] == "manual"
    assert manifest["tables"].get("t_user", 0) >= 1

    after = client.get("/api/v1/admin/backups", headers=admin_ops["headers"]).json()["data"]
    assert any(b["file"] == manifest["file"] for b in after["backups"])
    assert after["latest"] is not None


def test_diagnostics_and_log_tail(client, admin_ops):
    r = client.get("/api/v1/admin/system/diagnostics", headers=admin_ops["headers"])
    assert r.status_code == 200 and r.json()["code"] == 0, r.text
    data = r.json()["data"]
    assert {"log", "recent_errors", "slow_requests", "metrics", "slow_request_ms"} <= set(data)
    assert isinstance(data["log"]["files"], list)
    # 指标是真实累计：走到这里至少已有若干请求
    assert data["metrics"]["requests"]["total"] >= 1

    # 测试环境不写日志文件（LOG_TO_FILE=0）：读取返回业务错误 2002 而不是 500
    tail = client.get("/api/v1/admin/system/logs", params={"name": "app.log", "lines": 5},
                      headers=admin_ops["headers"])
    assert tail.status_code == 200 and tail.json()["code"] in (0, 2002)
    # 目录穿越请求被拒绝
    bad = client.get("/api/v1/admin/system/logs", params={"name": "../app.log"},
                     headers=admin_ops["headers"])
    assert bad.status_code == 200 and bad.json()["code"] == 2002


def test_health_deps_reports_latency_and_database(client):
    r = client.get("/health/deps")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("ok", "degraded")
    assert set(data["dependencies"]) == {"sqlite", "neo4j"}
    assert "sqlite_ms" in data["latency_ms"] and "neo4j_ms" in data["latency_ms"]
    assert data["database"]["backend"] == "sqlite"
    assert "disk" in data and "uploads" in data["disk"]
    # 请求带 X-Request-ID（中间件写入）
    assert r.headers.get("X-Request-ID")
