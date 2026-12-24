"""同课程跨文档知识点审核记录。"""
from alembic import context

revision = "0007_cross_fusion"
down_revision = "0006_learning_hub"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_cross_fusion()


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
