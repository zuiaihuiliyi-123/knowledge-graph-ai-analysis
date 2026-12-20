"""课程公告和个人消息已读状态。"""
from alembic import context

revision = "0006_learning_hub"
down_revision = "0005_coursework"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_hub()


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
