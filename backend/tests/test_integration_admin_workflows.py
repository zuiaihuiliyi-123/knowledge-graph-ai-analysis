"""管理端操作回归，使用 conftest 的临时库与独立账号。"""

from tests.test_integration_admin_tenants import platform_admin  # noqa: F401


def test_admin_course_cycle(client, platform_admin, course, student):
    path = f"/api/v1/admin/courses/{course['course_id']}"
    headers = platform_admin["headers"]
    assert client.get(path, headers=student["headers"]).status_code == 403
    for action, state, status in [
        ("close", "normal", 0),
        ("hide", "hidden", 0),
        ("restore", "normal", 0),
        ("archive", "archived", 0),
        ("unarchive", "normal", 0),
        ("reopen", "normal", 1),
    ]:
        reply = client.post(path + "/governance", headers=headers, json={"action": action}).json()
        assert reply["code"] == 0, reply["message"]
        detail = client.get(path, headers=headers).json()["data"]["course"]
        assert (detail["governance_status"], detail["status"]) == (state, status)


def test_admin_invite_cycle(client, platform_admin):
    path = "/api/v1/admin/invite-codes"
    headers = platform_admin["headers"]
    issued = client.post(path, headers=headers, json={"note": "回归测试", "valid_days": 1}).json()
    assert issued["code"] == 0
    url = f"{path}/{issued['data']['invite_id']}"
    assert client.delete(url, headers=headers).json()["code"] == 0
    assert client.delete(url, headers=headers).json()["code"] != 0


def test_admin_user_cycle(client, platform_admin, auth_helpers):
    user = auth_helpers.make_user()
    path = f"/api/v1/admin/users/{user['user_id']}"
    headers = platform_admin["headers"]
    assert client.put(path, headers=headers, json={"display_name": "回归用户"}).json()["code"] == 0
    for action, state in [("disable", 0), ("enable", 1)]:
        assert client.post(f"{path}/{action}", headers=headers).json()["code"] == 0
        detail = client.get(path, headers=headers).json()["data"]["user"]
        assert detail["is_active"] == state and detail["display_name"] == "回归用户"
    for role in ["teacher", "student"]:
        assert client.put(path + "/role", headers=headers, json={"role": role}).json()["code"] == 0
        assert client.get(path, headers=headers).json()["data"]["user"]["role"] == role
    password = "DemoRegression_6827"
    assert client.post(path + "/reset-password", headers=headers, json={"new_password": password}).json()["code"] == 0
    assert auth_helpers.login(user["username"], password).json()["code"] == 0
    assert client.delete(path, headers=headers).json()["code"] == 0
    assert client.get(path, headers=headers).json()["code"] != 0
