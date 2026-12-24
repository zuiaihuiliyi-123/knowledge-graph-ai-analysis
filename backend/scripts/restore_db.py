"""数据库恢复脚本（P0：数据库自动备份与恢复机制）。

用法（在 backend/ 目录下）：

    python scripts/restore_db.py --list                       # 列出可用备份
    python scripts/restore_db.py --from <备份文件> --dry-run   # 只校验并核对行数
    python scripts/restore_db.py --from <备份文件> --confirm   # 真正执行恢复

行为（SQLite）：
1. 恢复前先用 `PRAGMA integrity_check` 校验备份文件，不通过直接拒绝；
2. 先把当前目标库快照到 `backup/pre_restore/`（恢复本身也能回滚）；
3. 用 SQLite 官方 backup API 写入目标库，完成后逐表核对行数与备份一致；
4. 不传 `--confirm` 时等同 `--dry-run`，避免误操作。

MySQL 模式：本脚本调用 `mysql` 客户端导入 `.sql.gz`（需要 `MYSQL_CLIENT_PATH` 可用，
同样必须显式 `--confirm`）；其余备份请配合 `mysqldump` 快照使用。
恢复完成后建议重启后端，确认 `/health/deps` 与 `alembic current` 正常。
"""
import argparse
import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import backup  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import dialect  # noqa: E402


def _print_list() -> int:
    items = backup.list_backups(limit=50)
    if not items:
        print(f"暂无备份（备份目录：{backup.backup_root()}）")
        return 0
    print(f"备份目录：{backup.backup_root()}（共 {len(items)} 份）")
    for m in items:
        rows = m.get("total_rows")
        rows_text = "未知" if rows is None else f"{rows} 行"
        print(f"  [{m.get('kind')}] {m.get('created_at')}  {m.get('file')}  "
              f"{m.get('bytes')} bytes  {rows_text}  {m.get('path')}")
    return 0


def _mysql_restore(source: str, confirm: bool, dry_run: bool) -> int:
    tool = shutil.which(settings.MYSQL_CLIENT_PATH)
    if not tool:
        print(f"[失败] 未找到 mysql 客户端（MYSQL_CLIENT_PATH={settings.MYSQL_CLIENT_PATH}）")
        return 1
    verified = backup.verify_backup(source)
    if not verified["ok"]:
        print(f"[失败] {verified['message']}")
        return 1
    print(f"[核对] 备份可读：{source}（{verified['data']['bytes']} bytes）")
    if dry_run or not confirm:
        print("[提示] 未传入 --confirm，仅做校验，不写入数据库。")
        return 0
    env = os.environ.copy()
    env["MYSQL_PWD"] = settings.MYSQL_PASSWORD or ""
    cmd = [tool, "-h", settings.MYSQL_HOST, "-P", str(settings.MYSQL_PORT),
           "-u", settings.MYSQL_USER, "--default-character-set=utf8mb4",
           settings.MYSQL_DATABASE]
    with gzip.open(source, "rb") as fh:
        proc = subprocess.run(cmd, stdin=fh, env=env, capture_output=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()[:400]
        print(f"[失败] mysql 导入退出码 {proc.returncode}：{err}")
        return 1
    print("[完成] MySQL 数据已导入。请重启后端并核对 /health/deps 与关键表行数。")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="从备份恢复关系型数据库（SQLite / MySQL）")
    parser.add_argument("--list", action="store_true", help="列出可用备份")
    parser.add_argument("--from", dest="source", default=None, help="备份文件路径")
    parser.add_argument("--target", default=None, help="SQLite 目标库路径（默认 SQLITE_DB_PATH）")
    parser.add_argument("--dry-run", action="store_true", help="只校验备份并列出行数，不修改数据")
    parser.add_argument("--confirm", action="store_true", help="显式确认执行恢复")
    args = parser.parse_args(argv)

    if args.list:
        return _print_list()
    if not args.source:
        parser.print_help()
        print("\n[提示] 请用 --from 指定备份文件，或先 --list 查看可用备份。")
        return 2

    source = os.path.abspath(args.source)
    if dialect.is_mysql():
        return _mysql_restore(source, args.confirm, args.dry_run)

    dry_run = args.dry_run or not args.confirm
    result = backup.restore_sqlite(source, target_path=args.target, dry_run=dry_run)
    if not result["ok"]:
        print(f"[失败] {result['message']}")
        return 1
    data = result["data"]
    print(f"[核对] 备份：{data['backup']}")
    print(f"[核对] 目标：{data['target']}")
    print(f"[核对] 备份内 {len(data['source_tables'])} 张表 / {data['source_total_rows']} 行")
    if dry_run:
        print("[提示] dry-run：未修改任何数据；确认无误后加 --confirm 执行恢复。")
        return 0
    if data.get("snapshot"):
        print(f"[快照] 恢复前目标库已快照到：{data['snapshot']}")
    print(f"[完成] 已恢复 {len(data['restored_tables'])} 张表 / {data['restored_total_rows']} 行，"
          "逐表行数与备份一致。建议重启后端并访问 /health/deps 确认。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
