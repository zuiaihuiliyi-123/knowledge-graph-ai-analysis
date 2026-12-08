"""多租户迁移：默认租户、回填规则与幂等性。"""
from alembic import command

from app.core.tenancy import tenant_allows
from app.db import migrate
from app.db.database import SQLDatabase


class TestTenantAllows:
    def test_matrix(self):
        assert tenant_allows({"tenant_id": 1}, {"tenant_id": 1})
        assert not tenant_allows({"tenant_id": 1}, {"tenant_id": 2})
        assert not tenant_allows({"tenant_id": 1}, {"tenant_id": None})
        assert tenant_allows({"tenant_id": None}, {"tenant_id": 2})   # 平台管理员
        assert not tenant_allows({"tenant_id": 1}, None)


class TestTenancyMigration:
    def test_default_tenant_and_columns(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "tenancy.db"))
        db.init_tables()
        row = db._query_one("SELECT * FROM tenants WHERE tenant_id = 1")
        assert row["code"] == "default" and row["status"] == 1
        assert db._query_one(
            "SELECT COUNT(*) AS c FROM pragma_table_info('t_user') "
            "WHERE name = 'tenant_id'")["c"] == 1
        assert db._query_one(
            "SELECT COUNT(*) AS c FROM pragma_table_info('t_course') "
            "WHERE name = 'tenant_id'")["c"] == 1

    def test_backfill_rules_and_idempotency(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "backfill.db"))
        db.init_tables()
        teacher = db._execute(
            "INSERT INTO t_user (username, password_hash, role) VALUES (?, ?, 'teacher')",
            ("t_tenant", "x"),
        )
        admin = db._execute(
            "INSERT INTO t_user (username, password_hash, role) VALUES (?, ?, 'admin')",
            ("a_tenant", "x"),
        )
        db._execute(
            "INSERT INTO t_course (course_name, teacher_id, course_code) VALUES (?, ?, ?)",
            ("租户课程", teacher, "TENANT1"),
        )

        db._migrate_tenancy()
        db._migrate_tenancy()
        db._migrate_tenancy()

        assert db._query_one(
            "SELECT tenant_id FROM t_user WHERE user_id = ?", (teacher,))["tenant_id"] == 1
        assert db._query_one(
            "SELECT tenant_id FROM t_user WHERE user_id = ?", (admin,))["tenant_id"] is None
        assert db._query_one(
            "SELECT tenant_id FROM t_course WHERE course_name = '租户课程'")["tenant_id"] == 1
        assert db._query_one("SELECT COUNT(*) AS c FROM tenants")["c"] == 1

    def test_upgrade_from_baseline_stamp_reaches_head(self, tmp_path):
        db = SQLDatabase(db_path=str(tmp_path / "upgrade.db"))
        db._legacy_init_tables()
        cfg = migrate._alembic_config(db)
        command.stamp(cfg, "0001_baseline")

        db.init_tables()                     # versioned：0001 -> 0002 -> 0003

        assert migrate.current_revision(db) == "0003_tenants"
