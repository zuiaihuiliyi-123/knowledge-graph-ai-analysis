#!/usr/bin/env python3
"""手动初始化关系型数据库：建库 + Alembic 迁移 + 引导账号。

正常启动时后端 lifespan 会自动完成同样的步骤（先备份再迁移）；
本脚本用于 CI、排障，或想在启动前确认/显式初始化数据库的场景。

用法（在 backend/ 目录下）：
    python scripts/init_db.py            # 备份(SQLite) -> 建库 -> 迁移 -> 引导账号
    python scripts/init_db.py --check    # 只读：报告后端类型/库是否存在/当前版本
"""
import argparse
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:  # noqa: BLE001 - 老终端不支持 reconfigure 时保持默认编码
    pass

from app.core.config import settings  # noqa: E402
from app.core.sql_database import sql_db  # noqa: E402
from app.db import dialect, migrate  # noqa: E402


def _target_desc() -> str:
    if dialect.is_mysql():
        return (f"{settings.MYSQL_USER}@{settings.MYSQL_HOST}:{settings.MYSQL_PORT}"
                f"/{settings.MYSQL_DATABASE}")
    return migrate._sqlite_path(sql_db)


def _probe_exists() -> bool:
    """只读探测目标库是否已存在，不建库。"""
    if dialect.is_mysql():
        import pymysql

        conn = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            charset="utf8mb4",
            autocommit=True,
        )
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.execute(
                    "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA "
                    "WHERE SCHEMA_NAME = %s",
                    (settings.MYSQL_DATABASE,),
                )
                return cur.fetchone() is not None
        finally:
            conn.close()
    return os.path.exists(migrate._sqlite_path(sql_db))


def check_only() -> int:
    print(f"后端: {settings.DB_BACKEND}")
    print(f"目标: {_target_desc()}")
    try:
        exists = _probe_exists()
    except Exception as exc:  # noqa: BLE001 - 检查命令要把错误打印出来而不是抛栈
        print(f"连接失败: {exc}")
        return 1
    if not exists:
        print("状态: fresh（库/文件不存在；后端正常启动时会自动创建）")
        return 0
    state = migrate.detect_state(sql_db)
    revision = migrate.current_revision(sql_db)
    print(f"状态: {state}；当前版本: {revision or '未纳管（启动时会自动 stamp）'}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="初始化关系型数据库（建库 + Alembic 迁移）")
    parser.add_argument("--check", action="store_true", help="只读检查，不建库不迁移")
    args = parser.parse_args()

    if args.check:
        return check_only()

    print("[1/3] 备份（SQLite 生效；MySQL 请使用 mysqldump）")
    sql_db.auto_backup()

    print("[2/3] 建库 + Alembic 迁移")
    sql_db.init_tables()
    print(f"      当前版本: {migrate.current_revision(sql_db)}")

    print("[3/3] 引导账号（已存在则跳过，不覆盖密码）")
    sql_db.ensure_default_teacher()
    sql_db.ensure_default_admin()

    print("完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
