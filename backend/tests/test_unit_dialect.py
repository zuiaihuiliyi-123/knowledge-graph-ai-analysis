"""单元测试：db/dialect.py SQLite → MySQL 方言翻译层

dialect.is_mysql() 每次读 settings.DB_BACKEND，测试用 monkeypatch 切换后端。
SQLite 后端必须原样透传（零改动回归保障）。
"""
import pytest

from app.core.config import settings
from app.db import dialect


@pytest.fixture
def mysql_mode(monkeypatch):
    monkeypatch.setattr(settings, "DB_BACKEND", "mysql")
    yield
    monkeypatch.setattr(settings, "DB_BACKEND", "sqlite")


class TestBackendSwitch:
    def test_default_is_sqlite(self):
        assert dialect.is_mysql() is False

    def test_sqlite_passthrough(self):
        sql = "INSERT OR IGNORE INTO t VALUES (?, ?)"
        assert dialect.translate_dml(sql) is sql


@pytest.mark.usefixtures("mysql_mode")
class TestTranslateDml:
    def test_placeholder_translation(self):
        assert dialect.translate_dml("SELECT * FROM t WHERE a = ? AND b = ?") == \
            "SELECT * FROM t WHERE a = %s AND b = %s"

    def test_insert_or_ignore(self):
        assert dialect.translate_dml("INSERT OR IGNORE INTO t (a) VALUES (?)") == \
            "INSERT IGNORE INTO t (a) VALUES (%s)"

    def test_insert_or_replace(self):
        assert dialect.translate_dml("INSERT OR REPLACE INTO t (a) VALUES (?)") == \
            "REPLACE INTO t (a) VALUES (%s)"

    def test_on_conflict_upsert(self):
        sql = ("INSERT INTO t (a, b) VALUES (?, ?) "
               "ON CONFLICT(a) DO UPDATE SET b = excluded.b")
        assert dialect.translate_dml(sql) == (
            "INSERT INTO t (a, b) VALUES (%s, %s) "
            "ON DUPLICATE KEY UPDATE b = VALUES(b)")

    def test_on_conflict_multi_column_key(self):
        sql = ("INSERT INTO t_kp_embedding (course_id, kp_id, embedding) VALUES (?, ?, ?) "
               "ON CONFLICT(course_id, kp_id) DO UPDATE SET embedding = excluded.embedding, "
               "updated_at = excluded.updated_at")
        out = dialect.translate_dml(sql)
        assert "ON DUPLICATE KEY UPDATE" in out
        assert "VALUES(embedding)" in out and "VALUES(updated_at)" in out
        assert "excluded." not in out

    def test_random_function(self):
        """SQLite 的 RANDOM() 在 MySQL 是 RAND()：出题随机排序漏译会让 /practice/questions 报 1064。"""
        assert dialect.translate_dml(
            "SELECT * FROM t_question WHERE course_id = ? ORDER BY RANDOM() LIMIT ?"
        ) == "SELECT * FROM t_question WHERE course_id = %s ORDER BY RAND() LIMIT %s"

    def test_random_func_case_insensitive(self):
        assert dialect.translate_dml("SELECT * FROM t ORDER BY random()") == \
            "SELECT * FROM t ORDER BY RAND()"

    def test_now_function(self):
        out = dialect.translate_dml(
            "UPDATE t SET updated_at = datetime('now', 'localtime') WHERE id = ?")
        assert "DATE_FORMAT(NOW(), '%Y-%m-%d %H:%i:%S')" in out
        assert out.endswith("id = %s")

    def test_escape_percent_protects_date_format(self):
        """带参数时字面 % 必须转义，且 DATE_FORMAT 的秒用 %S 不与 %s 占位符撞名。"""
        out = dialect.translate_dml(
            "UPDATE t SET updated_at = datetime('now', 'localtime') WHERE id = ?")
        assert dialect.escape_percent(out) == (
            "UPDATE t SET updated_at = "
            "DATE_FORMAT(NOW(), '%%Y-%%m-%%d %%H:%%i:%%S') WHERE id = %s")

    def test_translate_column_decl(self):
        """TEXT + 字面量默认值 / 参与索引 → VARCHAR(191)；普通 TEXT 原样保留。"""
        assert dialect.translate_column_decl("TEXT NOT NULL DEFAULT 'PENDING'") == \
            "VARCHAR(191) NOT NULL DEFAULT 'PENDING'"
        assert dialect.translate_column_decl("TEXT", indexed=True) == "VARCHAR(191)"
        assert dialect.translate_column_decl("TEXT") == "TEXT"
        assert dialect.translate_column_decl("TEXT DEFAULT NULL") == "TEXT DEFAULT NULL"

    def test_now_with_day_modifier(self):
        """datetime('now','localtime', ?)（参数 '-7 days'）→ DATE_SUB 等价表达式"""
        out = dialect.translate_dml(
            "SELECT * FROM t WHERE updated_at < datetime('now', 'localtime', ?)")
        assert "DATE_SUB(NOW(), INTERVAL" in out
        assert "%s" in out and "?" not in out

    def test_create_index_if_not_exists_stripped(self):
        out = dialect.translate_dml(
            "CREATE INDEX IF NOT EXISTS idx_a ON t(a)")
        assert "IF NOT EXISTS" not in out
        assert out.startswith("CREATE INDEX idx_a")

    def test_create_unique_index_if_not_exists_stripped(self):
        out = dialect.translate_dml(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_a ON t(a)")
        assert out.startswith("CREATE UNIQUE INDEX uq_a")


@pytest.mark.usefixtures("mysql_mode")
class TestMysqlSchema:
    @pytest.fixture(scope="class")
    def stmts(self):
        return dialect.mysql_schema_statements()

    def _table_ddl(self, stmts, name):
        for s in stmts:
            if f"TABLE" in s and f"t_{name}" in s.split("(")[0]:
                return s
        raise AssertionError(f"table t_{name} not found")

    def test_statement_count_matches_schema(self, stmts):
        from app.db.schema import _SCHEMA_SQL
        assert len(stmts) == len(_SCHEMA_SQL)

    def test_autoincrement_translated(self, stmts):
        ddl = self._table_ddl(stmts, "user")
        assert "BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY" in ddl
        assert "AUTOINCREMENT" not in ddl

    def test_indexed_text_columns_become_varchar(self, stmts):
        ddl = self._table_ddl(stmts, "user")
        assert "username      VARCHAR(191)" in ddl.replace("username ", "username ")
        ddl = self._table_ddl(stmts, "kp_embedding")
        assert "kp_id        VARCHAR(191)" in ddl.replace("kp_id ", "kp_id ")

    def test_timestamp_columns_varchar32_with_expression_default(self, stmts):
        ddl = self._table_ddl(stmts, "user")
        assert "VARCHAR(32)" in ddl
        assert "DEFAULT (DATE_FORMAT(NOW(), '%Y-%m-%d %H:%i:%S'))" in ddl

    def test_text_with_literal_default_becomes_varchar(self, stmts):
        """MySQL 不允许 TEXT 字面量默认值：graph_status 必须翻成 VARCHAR。"""
        ddl = self._table_ddl(stmts, "document")
        assert "graph_status      VARCHAR(191) NOT NULL DEFAULT 'PENDING'" in ddl

    def test_unindexed_text_stays_text(self, stmts):
        ddl = self._table_ddl(stmts, "user")
        assert "password_hash TEXT" in ddl

    def test_engine_and_charset(self, stmts):
        for s in stmts:
            if "CREATE TABLE" in s:
                assert "ENGINE=InnoDB" in s and "utf8mb4" in s

    def test_no_if_not_exists_on_indexes(self, stmts):
        for s in stmts:
            if "INDEX" in s and "TABLE" not in s:
                assert "IF NOT EXISTS" not in s

    def test_partial_unique_index_becomes_functional(self, stmts):
        joined = "\n".join(stmts)
        assert "CASE WHEN is_primary = 1 THEN question_id ELSE NULL END" in joined

    def test_check_constraints_kept(self, stmts):
        ddl = self._table_ddl(stmts, "user")
        assert "CHECK (role IN ('admin', 'teacher', 'student'))" in ddl

    def test_no_sqlite_only_syntax_left(self, stmts):
        joined = "\n".join(stmts)
        assert "datetime('now'" not in joined
        assert "AUTOINCREMENT" not in joined


def test_admin_activity_derived_table_alias(mysql_mode):
    """MySQL 1248 回归：最近活动的 UNION 派生表必须有独立别名。"""
    import re
    from app.db.repositories.admin import AdminMixin

    sql = dialect.translate_dml(AdminMixin._LAST_ACTIVE_SQL)
    assert not re.search(r"\)\s*\)\s+AS\s+last_active\b", sql, re.I)


@pytest.mark.parametrize("group", ["operation", "provider", "model", "user", "course"])
def test_usage_group_key_mysql(mysql_mode, monkeypatch, group):
    """MySQL 1064 回归：分组结果保留前端 key 字段，同时避开保留字。"""
    from app.db.database import sql_db

    def check_query(sql, params):
        assert " AS `key`," in dialect.translate_dml(sql)
        return []

    monkeypatch.setattr(sql_db, "_query", check_query)
    sql_db.usage_grouped(14, group)
