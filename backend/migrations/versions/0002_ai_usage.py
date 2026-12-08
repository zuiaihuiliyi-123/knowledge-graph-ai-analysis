"""AI 用量账本 t_ai_usage。

Revision ID: 0002_ai_usage
Revises: 0001_baseline
Create Date: 2026-11-29

只新增一张表。legacy 库不会执行本 revision（启动时 stamp head），
因此同一份幂等建表逻辑也挂在 _legacy_migrate_steps() 的 _migrate_ai_usage() 中。
"""
from alembic import context

revision = "0002_ai_usage"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_ai_usage()


def downgrade() -> None:
    raise NotImplementedError("不支持 downgrade；请从备份恢复")
