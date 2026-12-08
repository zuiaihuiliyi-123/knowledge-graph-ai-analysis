"""基线：用现有 schema 定义建出当前完整结构。

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-29

设计取舍：
- **不复制第二份 24 表 DDL**：SQLite 直接执行 schema._SCHEMA_SQL，
  MySQL 执行 dialect.mysql_schema_statements() 的方言翻译结果。
- 基础 DDL 刻意不含「后续新增列」（join_code / governance_* / embedding_blob / model …），
  这些只由 migrations._legacy_migrate_steps() 补齐。基线必须调用它，
  否则全新库会缺列（Unknown column）。
- 已有库不会执行本 revision：init_tables() 判定 legacy 后先跑旧迁移再 stamp。
- downgrade 不提供：回滚请恢复备份；本基线的价值是“把当前结构固化为版本 0”。
"""
from alembic import context, op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.db import dialect
    from app.db.schema import _SCHEMA_SQL

    bind = op.get_bind()
    if bind.dialect.name == "mysql":
        stmts = dialect.mysql_schema_statements()
    else:
        stmts = _SCHEMA_SQL

    # 用底层 DBAPI 游标执行原生 DDL：
    # - exec_driver_sql 会把空 parameters 传给 PyMySQL，后者仍执行 `query % ()`，
    #   遇到 DATE_FORMAT 的 '%Y-%m-%d' 会抛 unsupported format character；
    # - DBAPI cursor.execute(stmt) 的 args 为 None，不做任何 % 格式化。
    raw_conn = bind.connection
    cursor = raw_conn.cursor()
    try:
        for stmt in stmts:
            cursor.execute(stmt)
    finally:
        cursor.close()
    bind.commit()          # 先落盘，再让应用连接补增量列（SQLite 避免锁等待）

    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._legacy_migrate_steps()


def downgrade() -> None:
    raise NotImplementedError("基线不支持 downgrade；请从备份恢复或删库后重新 upgrade")
