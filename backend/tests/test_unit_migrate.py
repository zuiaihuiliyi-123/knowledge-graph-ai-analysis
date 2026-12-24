"""单元测试：Alembic 迁移调度（app/db/migrate.py）与 init_tables 三态分派。

全部使用临时 SQLite（conftest.py 已强制 DB_BACKEND=sqlite），不连真实 MySQL。
"""
from unittest import mock

from app.core.config import settings
from app.db import migrate
from app.db.database import SQLDatabase


def _columns(db, table: str) -> set:
    return {r["name"] for r in db._query(f"PRAGMA table_info({table})")}


def _head() -> str:
    """当前迁移目录的 head，避免每加一个 revision 就改测试常量。"""
    from alembic.script import ScriptDirectory
    return ScriptDirectory.from_config(
        migrate._alembic_config()).get_current_head()


class TestUrls:
    def test_sqlite_url_uses_instance_path(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "中文 空格.db"))
        url = migrate._sqlalchemy_url(db)
        assert url.get_backend_name() == "sqlite"
        assert url.database == db.db_path

    def test_mysql_url_preserves_special_password(self, monkeypatch):
        monkeypatch.setattr(settings, "DB_BACKEND", "mysql")
        monkeypatch.setattr(settings, "MYSQL_PASSWORD", "p%40ss:/@")
        monkeypatch.setattr(settings, "MYSQL_DATABASE", "kgqa")
        url = migrate._sqlalchemy_url()
        assert url.get_backend_name() == "mysql"
        assert url.password == "p%40ss:/@"     # URL.create 不解析/改写特殊字符
        assert url.database == "kgqa"

    def test_sqlite_ensure_creates_parent_dir(self, tmp_path):
        class _FakeDB:
            db_path = str(tmp_path / "nested" / "dir" / "a.db")

        migrate.ensure_database_exists(_FakeDB())
        assert (tmp_path / "nested" / "dir").is_dir()


class TestStates:
    def test_fresh_legacy_versioned(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "state.db"))
        assert migrate.detect_state(db) == "fresh"

        db._legacy_init_tables()               # 模拟未纳管旧库
        assert migrate.detect_state(db) == "legacy"
        assert migrate.current_revision(db) is None

        db.init_tables()                       # legacy -> 旧迁移 + stamp
        assert migrate.detect_state(db) == "versioned"
        assert migrate.current_revision(db) == _head()


class TestFreshBuild:
    def test_fresh_creates_full_schema_and_is_idempotent(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "fresh.db"))
        db.init_tables()

        assert migrate.current_revision(db) == _head()
        # 基线基础 DDL 不含、必须由 _legacy_migrate_steps 补的列
        assert "join_code" in _columns(db, "t_course")
        assert "governance_status" in _columns(db, "t_course")
        assert "embedding_blob" in _columns(db, "t_kp_embedding")
        assert "model" in _columns(db, "t_kp_embedding")
        assert "tenant_id" in _columns(db, "t_user")
        assert "tenant_id" in _columns(db, "t_course")
        assert db._query_one(
            "SELECT name FROM tenants WHERE tenant_id = 1")["name"] == "默认租户"
        assert db._query_one(
            "SELECT COUNT(*) AS c FROM sqlite_master "
            "WHERE type = 'table' AND name = 't_ai_usage'")["c"] == 1
        assert db._query_one("PRAGMA journal_mode")["journal_mode"] == "wal"

        db.init_tables()                       # versioned 路径：无异常、版本不变
        assert migrate.current_revision(db) == _head()


class TestLegacyAdoption:
    def test_legacy_stamps_without_changing_rows(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "legacy.db"))
        db._legacy_init_tables()
        db._execute(
            "INSERT INTO t_user (username, password_hash, role, created_at, updated_at) "
            "VALUES (?, ?, 'student', datetime('now','localtime'), datetime('now','localtime'))",
            ("legacy_u1", "x"),
        )
        before = db._query_one("SELECT COUNT(*) AS c FROM t_user")["c"]

        db.init_tables()

        assert migrate.current_revision(db) == _head()
        assert db._query_one("SELECT COUNT(*) AS c FROM t_user")["c"] == before

    def test_versioned_skips_legacy_path(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "versioned.db"))
        db.init_tables()
        with mock.patch.object(SQLDatabase, "_legacy_init_tables",
                               side_effect=AssertionError("已纳管库不应再跑旧迁移")):
            db.init_tables()
        assert migrate.current_revision(db) == _head()


class TestIsolation:
    def test_instance_path_does_not_touch_settings_db(self, tmp_path, monkeypatch):
        sentinel = tmp_path / "settings_sentinel.db"
        monkeypatch.setattr(settings, "SQLITE_DB_PATH", str(sentinel))
        db = SQLDatabase(db_path=str(tmp_path / "instance.db"))
        db.init_tables()

        assert (tmp_path / "instance.db").exists()
        assert not sentinel.exists()
