"""Alembic 运行环境。

URL 优先级：
1. `config.attributes["sqlalchemy_url"]`（程序化调用时由 app/db/migrate.py 注入，
   用于 `SQLDatabase(db_path=临时库)` 的测试/脚本隔离）；
2. 否则按 `settings.DB_BACKEND` 从应用配置构造。

刻意不读 alembic.ini 的 `sqlalchemy.url`，也不调用 fileConfig：
- configparser 的 % 插值会破坏含特殊字符的 MySQL 密码；
- 日志交给应用自身的 logging 配置，避免重复 handler。

不改用 `context.begin_transaction()`：基线 revision 需要在 DDL 落盘后、
用应用自己的连接执行增量列迁移；SQLite 下若 Alembic 事务尚未结束会锁库。
这里按 “commit as you go” 处理，run_migrations 结束后统一 commit。
"""
from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine, pool


def _database_url():
    """返回 SQLAlchemy URL 对象（URL 不做字符串插值，密码原样保留）。"""
    overridden = context.config.attributes.get("sqlalchemy_url")
    if overridden is not None:
        return overridden
    from app.db.migrate import _sqlalchemy_url
    return _sqlalchemy_url(context.config.attributes.get("database_instance"))


def run_migrations_online() -> None:
    url = _database_url()
    engine_kwargs = {"poolclass": pool.NullPool}
    if url.get_backend_name() == "sqlite":
        # 与 SQLDatabase 的 busy_timeout 对齐，缓解多连接下的锁等待
        engine_kwargs["connect_args"] = {"timeout": 30}
    engine = create_engine(url, **engine_kwargs)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=None,          # 无 ORM，不支持 autogenerate
                version_table="alembic_version",
                render_as_batch=(connection.dialect.name == "sqlite"),
            )
            context.run_migrations()
            connection.commit()
    finally:
        engine.dispose()


def run_migrations_offline() -> None:
    context.configure(
        url=str(_database_url()),
        target_metadata=None,
        version_table="alembic_version",
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
