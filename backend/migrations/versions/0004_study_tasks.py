"""学生学习工作台与课后练习。"""
from alembic import context

revision = "0004_study_tasks"
down_revision = "0003_tenants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_study_tasks()


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
