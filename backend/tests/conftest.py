"""pytest 公共夹具与隔离运行环境。

关键约束：config.py 在**导入时**定型（路径/密钥读环境变量），因此环境变量必须
在任何 `app.*` 导入之前设置——本文件由 pytest 最先导入，正好承担这个职责。

隔离目标：
- SQLite 指向临时目录（绝不触碰 backend/data/app.db）；
- 上传/缓存/备份/任务目录全部指向临时目录；
- Neo4j 指向不可达地址（本机无 Neo4j 时验证降级路径）；
- SECRET_KEY 固定（JWT 断言需要可预期密钥）；
- AUTO_BACKUP / 启动恢复关闭，避免测试噪音。
"""
import os
import tempfile
import uuid
from pathlib import Path

# 注意：极简 Git Bash 环境（TEMP=/tmp 这类 POSIX 路径）下 tempfile 会回落到当前目录，
# 把临时库写进仓库——故在测试会话结束时显式清理，并顺手清掉历史残留。
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="kgqa_test_"))


def _cleanup_stale_test_dirs():
    """清掉仓库目录下历史测试运行遗留的临时目录（本函数创建的与 pytest basetemp）。

    极简 Git Bash 环境（TEMP=/tmp 这类 POSIX 路径）下 tempfile 会回落到当前目录，
    把临时库写进仓库——故必须在会话结束时显式清理。
    """
    import shutil
    backend_dir = Path(__file__).resolve().parent.parent
    for p in backend_dir.glob("kgqa_test_*"):
        if p.resolve() != _TEST_ROOT:          # 排除本次会话的临时根目录
            shutil.rmtree(p, ignore_errors=True)
    for p in backend_dir.glob("pytest-of-*"):
        shutil.rmtree(p, ignore_errors=True)
# 测试套件始终跑隔离的临时 SQLite（强制覆盖 shell/.env）。本地 .env 若配置
# DB_BACKEND=mysql，会被 config.load_dotenv 继承，导致单测连真实 MySQL、
# 集成测试往线上库写数据。这里必须在任何 app.* 导入之前钉死。
os.environ["DB_BACKEND"] = "sqlite"
os.environ.setdefault("SQLITE_DB_PATH", str(_TEST_ROOT / "app.db"))
os.environ.setdefault("BACKUP_DIR", str(_TEST_ROOT / "backup"))
os.environ.setdefault("EXTRACT_CACHE_DIR", str(_TEST_ROOT / "extract_cache"))
os.environ.setdefault("TASK_STATE_DIR", str(_TEST_ROOT / "task_state"))
os.environ.setdefault("UPLOAD_DIR", str(_TEST_ROOT / "uploads"))
os.environ.setdefault("AVATAR_DIR", str(_TEST_ROOT / "avatars"))
os.environ.setdefault("AUTO_BACKUP", "0")
os.environ.setdefault("RECONCILE_ON_STARTUP", "0")
os.environ.setdefault("RESUME_ON_STARTUP", "0")
os.environ.setdefault("SECRET_KEY", "pytest-fixed-secret-key-0123456789abcdef-32b")
os.environ.setdefault("TEACHER_INVITE_CODE", "TESTTEACHERCODE1")
os.environ.setdefault("NEO4J_URI", "bolt://127.0.0.1:7687")
os.environ.setdefault("NEO4J_PASSWORD", "unused-for-tests")
# 定时备份调度与日志文件：测试不启动后台任务、不往仓库目录写日志
os.environ.setdefault("BACKUP_SCHEDULE_ENABLED", "0")
os.environ.setdefault("LOG_TO_FILE", "0")
os.environ.setdefault("LOG_DIR", str(_TEST_ROOT / "logs"))

import pytest  # noqa: E402


def uniq(prefix: str = "u") -> str:
    """生成唯一用户名（session 级共享库下的测试数据隔离）"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="session", autouse=True)
def _session_cleanup():
    """会话级：开始前清历史残留，结束后清本次临时根目录"""
    import shutil
    _cleanup_stale_test_dirs()
    yield
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)


@pytest.fixture(scope="session")
def sql_db_ready():
    """会话级：初始化临时库表结构（幂等）"""
    from app.core.sql_database import sql_db
    sql_db.init_tables()
    return sql_db


@pytest.fixture(scope="session")
def client(sql_db_ready):
    """会话级 TestClient：走完整 lifespan（含默认账号 bootstrap）"""
    from app.main import app
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth_helpers(client):
    """注册 / 登录 / 造用户的辅助封装"""
    class H:
        @staticmethod
        def register(username, password="pass1234", role="student", invite=None):
            body = {"username": username, "password": password, "role": role}
            if invite is not None:
                body["teacher_invite_code"] = invite
            return client.post("/api/v1/auth/register", json=body)

        @staticmethod
        def login(username, password="pass1234"):
            return client.post("/api/v1/auth/login",
                               json={"username": username, "password": password})

        @staticmethod
        def make_user(role="student", invite=None):
            name = uniq(role)
            r = H.register(name, role=role, invite=invite)
            assert r.status_code == 200 and r.json()["code"] == 0, r.text
            t = H.login(name)
            assert t.status_code == 200 and t.json()["code"] == 0, t.text
            data = t.json()["data"]
            return {"username": name,
                    "token": data["access_token"],
                    "user_id": data["user"]["user_id"],
                    "role": role,
                    "headers": {"Authorization": f"Bearer {data['access_token']}"}}
    return H


@pytest.fixture(scope="session")
def teacher(auth_helpers):
    return auth_helpers.make_user(role="teacher", invite="TESTTEACHERCODE1")


@pytest.fixture(scope="session")
def student(auth_helpers):
    return auth_helpers.make_user(role="student")


@pytest.fixture(scope="session")
def course(client, teacher):
    """教师创建一门「公开 + 自动加入」的课程，返回 course_id 与 join_code"""
    r = client.post("/api/v1/courses", headers=teacher["headers"], json={
        "course_name": f"测试课程-{uniq('c')}",
        "description": "集成测试创建",
        "join_mode": "auto",
        "is_public": 1,
    })
    assert r.status_code == 200 and r.json()["code"] == 0, r.text
    cid = r.json()["data"]["course_id"]
    jc = client.get(f"/api/v1/courses/{cid}/join-code", headers=teacher["headers"])
    assert jc.status_code == 200 and jc.json()["code"] == 0, jc.text
    return {"course_id": cid, "join_code": jc.json()["data"]["join_code"]}
