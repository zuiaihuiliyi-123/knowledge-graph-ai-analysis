"""关系型数据库初始化与 Alembic 迁移调度。

职责：
- 确保 MySQL 数据库存在（不带 database 连接 + CREATE DATABASE IF NOT EXISTS）；
- 判定当前库处于 fresh / legacy / versioned 哪种状态；
- 调用 Alembic upgrade/stamp，并给多 worker 的 MySQL 首次迁移加分布式锁。

刻意不 import .migrations（避免循环依赖）：migrations.MigrationMixin.init_tables
在函数内惰性 import 本模块。
"""
from __future__ import annotations

import contextlib
import os
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import URL

from ..core.config import settings
from . import dialect

# backend/ 目录：alembic.ini 与 migrations/ 都相对它定位
BACKEND_DIR = Path(__file__).resolve().parents[2]

# 数据库名会拼进 CREATE DATABASE 的标识符位置（无法参数化），必须白名单校验
_DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
_MIGRATION_LOCK = "kgqa:alembic"


# ---------- 连接信息 ----------

def _sqlite_path(db=None) -> str:
    """取值优先级：显式实例 db_path → settings.SQLITE_DB_PATH。"""
    path = getattr(db, "db_path", None) or settings.SQLITE_DB_PATH
    return os.path.abspath(path)


def _sqlalchemy_url(db=None) -> URL:
    """构造 SQLAlchemy URL（env.py 复用）。

    用 URL.create 而不是拼字符串：密码里的 % @ : / 不会被 configparser 或
    URL 解析环节改写。
    """
    if dialect.is_mysql():
        return URL.create(
            "mysql+pymysql",
            username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            database=settings.MYSQL_DATABASE,
            query={"charset": "utf8mb4"},
        )
    return URL.create("sqlite", database=_sqlite_path(db))


def _alembic_config(db=None) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", (BACKEND_DIR / "migrations").as_posix())
    cfg.attributes["sqlalchemy_url"] = _sqlalchemy_url(db)
    cfg.attributes["database_instance"] = db
    return cfg


# ---------- 建库 ----------

def ensure_database_exists(db=None) -> None:
    """SQLite 建父目录；MySQL 建库（库已存在则 no-op）。"""
    if not dialect.is_mysql():
        parent = os.path.dirname(_sqlite_path(db))
        if parent:
            os.makedirs(parent, exist_ok=True)
        return

    name = settings.MYSQL_DATABASE
    if not _DB_NAME_RE.match(name or ""):
        raise RuntimeError(
            f"MYSQL_DATABASE 不是合法库名：{name!r}"
            "（只允许字母、数字、下划线，长度 1-64）"
        )

    import pymysql

    try:
        # 刻意不带 database：库不存在时带库名连接会直接报 1049
        conn = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            charset="utf8mb4",
            autocommit=True,
        )
    except pymysql.err.OperationalError as exc:
        raise RuntimeError(
            f"无法连接 MySQL {settings.MYSQL_HOST}:{settings.MYSQL_PORT}：{exc}。"
            "请确认服务已启动、MYSQL_USER / MYSQL_PASSWORD 正确"
        ) from exc

    try:
        with conn.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{name}` "
                "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    except pymysql.err.MySQLError as exc:
        raise RuntimeError(
            f"无法创建数据库 `{name}`：{exc}。"
            "请确认 MYSQL_USER 拥有 CREATE 权限，或手动建库后重试"
        ) from exc
    finally:
        conn.close()


# ---------- 状态判定 ----------

def _table_exists(conn, name: str) -> bool:
    if dialect.is_mysql():
        row = conn.execute(
            "SELECT 1 AS ok FROM information_schema.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? LIMIT 1",
            (name,),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT 1 AS ok FROM sqlite_master "
            "WHERE type = 'table' AND name = ? LIMIT 1",
            (name,),
        ).fetchone()
    return row is not None


def detect_state(db) -> str:
    """返回 versioned（已纳管）| legacy（旧库未纳管）| fresh（空库）。"""
    with db._connect() as conn:
        if _table_exists(conn, "alembic_version"):
            return "versioned"
        if _table_exists(conn, "t_user"):
            return "legacy"
    return "fresh"


def current_revision(db) -> str | None:
    """当前 Alembic 版本号；未纳管/空库返回 None。"""
    with db._connect() as conn:
        if not _table_exists(conn, "alembic_version"):
            return None
        row = conn.execute(
            "SELECT version_num FROM alembic_version LIMIT 1"
        ).fetchone()
    if row is None:
        return None
    return row["version_num"] if isinstance(row, dict) else row[0]


# ---------- Alembic 调用 ----------

def upgrade_to_head(db=None) -> None:
    command.upgrade(_alembic_config(db), "head")


def stamp_head(db=None) -> None:
    command.stamp(_alembic_config(db), "head")


# ---------- 并发保护 ----------

@contextlib.contextmanager
def migration_lock(db=None, timeout: int = 30):
    """多进程首次迁移的互斥。

    MySQL 用 GET_LOCK（连接级，不依赖表）；SQLite 依赖 busy_timeout，
    单进程部署（uvicorn 默认 1 worker）下不会并发迁移。
    """
    if not dialect.is_mysql():
        yield
        return

    import pymysql

    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        charset="utf8mb4",
        autocommit=True,
    )
    acquired = False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, %s)", (_MIGRATION_LOCK, int(timeout)))
            row = cur.fetchone()
            acquired = bool(row and row[0] == 1)
        if not acquired:
            raise RuntimeError(
                "另一个进程正在执行数据库迁移（30s 内未拿到迁移锁）。"
                "首次迁移请用单 worker 启动，或稍后重试"
            )
        yield
    finally:
        if acquired:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", (_MIGRATION_LOCK,))
            except pymysql.err.MySQLError:
                pass                      # 连接级锁会在断连时自动释放
        conn.close()
