"""合并教学管理（0007_academic）与跨文档融合（0007_cross_fusion）两条迁移分支。

两条迁移都基于 0006_learning_hub 且互不依赖：本 revision 只做分支汇合，
不重复执行建表；两条 0007 的 upgrade 仍会各自运行。
"""
revision = "0008_merge_heads"
down_revision = ("0007_academic", "0007_cross_fusion")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    raise NotImplementedError("不支持降级，请从备份恢复")
