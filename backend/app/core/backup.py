"""数据库备份与恢复（P0：数据库自动备份与恢复机制）。

与启动前自动备份（`SQLDatabase.auto_backup`）的分工：

- `auto`：每次启动、`init_tables()` 之前留一份快照，防止迁移写坏数据（既有行为，不动）；
- `manual`：管理员在「系统监控」页点「立即备份」；
- `scheduled`：进程内定时任务（`BACKUP_SCHEDULE_ENABLED` / `BACKUP_INTERVAL_HOURS`）。

SQLite 一律复用 `SQLDatabase.backup_to()` 的官方 backup API（WAL 安全、一致快照），
每次备份同时写一份 `<文件>.manifest.json`（sha256 / 字节数 / 逐表行数 / schema 版本），
用于事后核对与恢复前校验。**MySQL** 走 `mysqldump`（`MYSQLDUMP_PATH`，缺失时明确报错，
不静默跳过）；`mysql` 客户端用于恢复。

恢复入口是脚本 `backend/scripts/restore_db.py`（带 `--dry-run` / `--confirm` 与恢复前快照），
本模块提供 `verify_backup()` / `restore_sqlite()` 供脚本与测试调用。
"""
import asyncio
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime

from ..db import dialect
from .config import settings
from .sql_database import sql_db

BACKUP_KINDS = ("auto", "manual", "scheduled")
_PRE_RESTORE_SUBDIR = "pre_restore"


def _stamp() -> str:
    """带毫秒的文件名时间戳（同一秒内连续备份不互相覆盖）。"""
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]


def _ok(data: dict) -> dict:
    return {"ok": True, "code": 0, "message": "success", "data": data}


def _fail(code: int, message: str) -> dict:
    return {"ok": False, "code": code, "message": message, "data": None}


def backup_root() -> str:
    return settings.BACKUP_DIR


def _kind_dir(kind: str) -> str:
    return os.path.join(backup_root(), kind if kind in BACKUP_KINDS else "manual")


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_manifest(backup_path: str, manifest: dict) -> str:
    manifest_path = backup_path + ".manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    return manifest_path


def _schema_revision() -> str | None:
    """当前 Alembic 版本号（取不到返回 None，不影响备份本身）。"""
    try:
        from ..db import migrate
        return migrate.current_revision(sql_db)
    except Exception:  # noqa: BLE001 - 仅供清单核对，失败不阻断
        return None


def _create_sqlite_backup(kind: str, note: str = None) -> dict:
    db_path = settings.SQLITE_DB_PATH
    if not os.path.exists(db_path) or os.path.getsize(db_path) == 0:
        return _fail(5002, "关系库文件不存在或为空，无可备份内容")
    out_dir = _kind_dir(kind)
    os.makedirs(out_dir, exist_ok=True)
    stamp = _stamp()
    dst = os.path.join(out_dir, f"app.db.{stamp}.bak")
    fact = sql_db.backup_to(dst)
    manifest = {
        "file": os.path.basename(dst),
        "path": dst,
        "kind": kind,
        "dialect": "sqlite",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bytes": fact["bytes"],
        "sha256": sha256_file(dst),
        "tables": fact["tables"],
        "total_rows": fact["rows"],
        "schema_revision": _schema_revision(),
        "note": note or "",
    }
    manifest["manifest_path"] = _write_manifest(dst, manifest)
    prune_kind(kind, settings.AUTO_BACKUP_KEEP)
    return _ok(manifest)


def _create_mysql_backup(kind: str, note: str = None) -> dict:
    tool = shutil.which(settings.MYSQLDUMP_PATH)
    if not tool:
        return _fail(
            5002,
            f"未找到 mysqldump（MYSQLDUMP_PATH={settings.MYSQLDUMP_PATH}）："
            "MySQL 备份需要服务器安装客户端工具，或改用云数据库快照/定时任务",
        )
    out_dir = _kind_dir(kind)
    os.makedirs(out_dir, exist_ok=True)
    stamp = _stamp()
    dst = os.path.join(out_dir, f"{settings.MYSQL_DATABASE}.{stamp}.sql.gz")
    env = os.environ.copy()
    env["MYSQL_PWD"] = settings.MYSQL_PASSWORD or ""
    cmd = [
        tool, "-h", settings.MYSQL_HOST, "-P", str(settings.MYSQL_PORT),
        "-u", settings.MYSQL_USER, "--single-transaction", "--routines",
        "--default-character-set=utf8mb4", settings.MYSQL_DATABASE,
    ]
    try:
        with gzip.open(dst, "wb") as out:
            proc = subprocess.run(cmd, stdout=out, stderr=subprocess.PIPE, env=env,
                                  timeout=600, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return _fail(5002, f"执行 mysqldump 失败：{exc}")
    if proc.returncode != 0:
        try:
            os.remove(dst)
        except OSError:
            pass
        err = (proc.stderr or b"").decode("utf-8", errors="ignore").strip()[:300]
        return _fail(5002, f"mysqldump 退出码 {proc.returncode}：{err}")
    manifest = {
        "file": os.path.basename(dst),
        "path": dst,
        "kind": kind,
        "dialect": "mysql",
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "bytes": os.path.getsize(dst),
        "sha256": sha256_file(dst),
        "tables": None,          # MySQL 侧不做逐表行数（恢复时由 mysql 客户端导入）
        "total_rows": None,
        "schema_revision": _schema_revision(),
        "note": note or "",
    }
    manifest["manifest_path"] = _write_manifest(dst, manifest)
    prune_kind(kind, settings.AUTO_BACKUP_KEEP)
    return _ok(manifest)


def create_backup(kind: str = "manual", note: str = None) -> dict:
    """创建一次备份；返回 `{ok, code, message, data: manifest}`。"""
    kind = kind if kind in BACKUP_KINDS else "manual"
    try:
        if dialect.is_mysql():
            return _create_mysql_backup(kind, note)
        return _create_sqlite_backup(kind, note)
    except Exception as exc:  # noqa: BLE001 - 备份失败要给调用方明确原因
        return _fail(5002, f"备份失败：{exc}")


def _read_manifest(path: str) -> dict | None:
    manifest_path = path + ".manifest.json"
    if not os.path.exists(manifest_path):
        return None
    try:
        with open(manifest_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def prune_kind(kind: str, keep: int) -> int:
    """只保留最近 `keep` 份指定类型备份（同时删 manifest）；返回删除份数。"""
    if keep <= 0:
        return 0
    directory = _kind_dir(kind)
    if not os.path.isdir(directory):
        return 0
    files = [
        os.path.join(directory, name) for name in os.listdir(directory)
        if name.endswith((".bak", ".sql.gz")) and os.path.isfile(os.path.join(directory, name))
    ]
    files.sort(key=os.path.getmtime, reverse=True)
    removed = 0
    for old in files[keep:]:
        for target in (old, old + ".manifest.json"):
            try:
                os.remove(target)
                if target == old:
                    removed += 1
            except OSError:
                pass
    return removed


def prune_backups(keep: int = None) -> int:
    """对所有类型统一轮转（保留份数缺省取 AUTO_BACKUP_KEEP）。"""
    keep = settings.AUTO_BACKUP_KEEP if keep is None else keep
    return sum(prune_kind(kind, keep) for kind in BACKUP_KINDS)


def list_backups(kind: str = None, limit: int = 50) -> list:
    """列出备份（新→旧）。缺 manifest 的历史文件也给一条记录（标注 manifest 缺失）。"""
    kinds = [kind] if kind in BACKUP_KINDS else list(BACKUP_KINDS)
    items = []
    for k in kinds:
        directory = _kind_dir(k)
        if not os.path.isdir(directory):
            continue
        for name in os.listdir(directory):
            if not name.endswith((".bak", ".sql.gz")):
                continue
            path = os.path.join(directory, name)
            if not os.path.isfile(path):
                continue
            manifest = _read_manifest(path)
            if manifest is None:
                mtime = datetime.fromtimestamp(os.path.getmtime(path))
                manifest = {
                    "file": name,
                    "path": path,
                    "kind": k,
                    "dialect": "sqlite" if name.endswith(".bak") else "mysql",
                    "created_at": mtime.strftime("%Y-%m-%d %H:%M:%S"),
                    "bytes": os.path.getsize(path),
                    "sha256": None,
                    "tables": None,
                    "total_rows": None,
                    "schema_revision": None,
                    "manifest": False,
                }
            else:
                manifest["manifest"] = True
            items.append(manifest)
    items.sort(key=lambda m: m.get("created_at") or "", reverse=True)
    return items[:limit]


def verify_backup(path: str) -> dict:
    """恢复前校验：SQLite 做 integrity_check 并统计逐表行数；gzip SQL 只校验可读与非空。"""
    if not path or not os.path.isfile(path):
        return _fail(2002, f"备份文件不存在：{path}")
    if os.path.getsize(path) == 0:
        return _fail(2002, "备份文件为空")
    if path.endswith(".sql.gz"):
        try:
            with gzip.open(path, "rb") as fh:
                head = fh.read(64)
            if not head.strip():
                return _fail(2002, "备份文件解压后为空")
            return _ok({"dialect": "mysql", "path": path, "bytes": os.path.getsize(path),
                        "integrity": "ok", "tables": None, "total_rows": None})
        except (OSError, EOFError) as exc:
            return _fail(2002, f"无法读取备份文件：{exc}")
    try:
        conn = sqlite3.connect(path)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            names = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
            ).fetchall()]
            tables = {n: conn.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for n in names}
        finally:
            conn.close()
    except sqlite3.Error as exc:
        return _fail(2002, f"不是有效的 SQLite 备份文件：{exc}")
    if integrity != "ok":
        return _fail(2002, f"备份文件完整性校验失败：{integrity}")
    return _ok({
        "dialect": "sqlite", "path": path, "bytes": os.path.getsize(path),
        "integrity": integrity, "tables": tables, "total_rows": sum(tables.values()),
    })


def _snapshot_file(src_path: str, dst_path: str, self_contained: bool = True) -> None:
    """用 SQLite 官方 backup API 把 src 复制到 dst（不裸拷，WAL 安全）。

    `self_contained=True`（给备份快照用）时把目标复位为 rollback journal，让快照单文件自包含；
    恢复到线上库时传 False——线上库通常已是 WAL，切 journal_mode 需要独占锁，
    在其他连接存在时会报 "database is locked"，而恢复并不需要改变目标库的 journal 模式。
    """
    os.makedirs(os.path.dirname(os.path.abspath(dst_path)), exist_ok=True)
    src = sqlite3.connect(src_path, timeout=15)
    try:
        dst = sqlite3.connect(dst_path, timeout=15)
        try:
            src.backup(dst)
            if self_contained:
                dst.execute("PRAGMA journal_mode = DELETE")
            dst.commit()
        finally:
            dst.close()
    finally:
        src.close()


def restore_sqlite(backup_path: str, target_path: str = None, dry_run: bool = False) -> dict:
    """把 SQLite 备份恢复到目标库（目标库默认 `SQLITE_DB_PATH`）。

    - 先 `verify_backup()` 校验备份；不通过直接拒绝；
    - `dry_run=True` 只校验并返回将要做的事，不改任何文件；
    - 恢复前先把当前目标库快照到 `backup/pre_restore/`（可回滚「恢复」本身）；
    - 用 SQLite backup API 写入目标库（而不是覆盖文件），完成后逐表核对行数。
    """
    target = target_path or settings.SQLITE_DB_PATH
    verified = verify_backup(backup_path)
    if not verified["ok"]:
        return verified
    source_tables = verified["data"]["tables"] or {}
    plan = {
        "backup": backup_path,
        "target": target,
        "dry_run": dry_run,
        "source_tables": source_tables,
        "source_total_rows": sum(source_tables.values()),
    }
    if dry_run:
        return _ok({**plan, "changed": False, "snapshot": None})

    snapshot_path = None
    if os.path.exists(target) and os.path.getsize(target) > 0:
        snapshot_dir = os.path.join(backup_root(), _PRE_RESTORE_SUBDIR)
        snapshot_path = os.path.join(snapshot_dir, f"app.db.pre_restore_{_stamp()}.bak")
        try:
            _snapshot_file(target, snapshot_path)
        except sqlite3.Error as exc:
            return _fail(5003, f"恢复前快照失败（已中止恢复）：{exc}")

    try:
        _snapshot_file(backup_path, target, self_contained=False)
    except sqlite3.Error as exc:
        return _fail(5003, f"恢复失败：{exc}")

    after = verify_backup(target)
    if not after["ok"]:
        return _fail(5003, f"恢复后校验失败：{after['message']}")
    after_tables = after["data"]["tables"] or {}
    mismatch = {
        k: {"expected": v, "actual": after_tables.get(k)}
        for k, v in source_tables.items() if after_tables.get(k) != v
    }
    if mismatch:
        return _fail(5003, f"恢复后逐表行数与备份不一致：{mismatch}")
    return _ok({**plan, "changed": True, "snapshot": snapshot_path,
                "restored_tables": after_tables, "restored_total_rows": after["data"]["total_rows"]})


def backup_status(limit: int = 20) -> dict:
    """管理端展示用：配置、上次备份与最近列表（不触发任何备份动作）。"""
    backups = list_backups(limit=limit)
    return {
        "dialect": "mysql" if dialect.is_mysql() else "sqlite",
        "backup_dir": backup_root(),
        "database": None if dialect.is_mysql() else settings.SQLITE_DB_PATH,
        "mysql_database": settings.MYSQL_DATABASE if dialect.is_mysql() else None,
        "auto_backup_on_start": bool(settings.AUTO_BACKUP),
        "keep": settings.AUTO_BACKUP_KEEP,
        "schedule_enabled": bool(settings.BACKUP_SCHEDULE_ENABLED),
        "interval_hours": float(settings.BACKUP_INTERVAL_HOURS),
        "mysql_tool": ("mysqldump" if shutil.which(settings.MYSQLDUMP_PATH)
                       else None) if dialect.is_mysql() else None,
        "latest": backups[0] if backups else None,
        "backups": backups,
        "note": "SQLite 使用官方 backup API 生成一致快照；MySQL 使用 mysqldump。"
                "恢复请使用 backend/scripts/restore_db.py（先 --dry-run 核对）。",
    }


async def scheduler_loop(logger=None) -> None:
    """进程内定时备份循环（由 lifespan 创建；多 worker 部署请只在一个进程开启）。

    第一次执行在启动后经过一个完整间隔才发生（启动瞬间已有 `auto_backup` 快照，
    不重复备份）。任何异常只记日志，不终止循环、不影响服务。
    """
    interval = max(0.01, float(settings.BACKUP_INTERVAL_HOURS)) * 3600
    while True:
        await asyncio.sleep(interval)
        try:
            result = await asyncio.to_thread(create_backup, "scheduled")
            if logger is not None:
                if result["ok"]:
                    logger.info("定时备份完成：%s", result["data"]["file"])
                else:
                    logger.warning("定时备份失败：%s", result["message"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 定时任务不能因单次异常退出
            if logger is not None:
                logger.warning("定时备份异常（不影响服务）：%s", exc)
