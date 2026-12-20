"""发布快照、成绩审计、订正与学期成绩册。"""
from alembic import context

revision = "0005_coursework"
down_revision = "0004_study_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_coursework()


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
