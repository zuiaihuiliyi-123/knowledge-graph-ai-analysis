"""教学管理与教务业务（学期/班级/分组/章节/资源/请假/考试/考勤/互动）。"""
from alembic import context

revision = "0007_academic"
down_revision = "0006_learning_hub"
branch_labels = None
depends_on = None


def upgrade() -> None:
    db = context.config.attributes.get("database_instance")
    if db is None:
        from app.core.sql_database import sql_db as db
    db._migrate_academic()


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
