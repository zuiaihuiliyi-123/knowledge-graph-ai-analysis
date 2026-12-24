"""多租户 MVP：tenants 表 + t_user/t_course.tenant_id。

Revision ID: 0003_tenants
Revises: 0002_ai_usage
Create Date: 2026-11-29

legacy 库不会执行本 revision（启动时 stamp head），
同一份幂等逻辑也挂在 _legacy_migrate_steps() 的 _migrate_tenancy() 中。
"""
from alembic import context

revision = "0003_tenants"
down_revision = "0002_ai_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_tenancy()


def downgrade() -> None:
    raise NotImplementedError("不支持 downgrade；请从备份恢复")
