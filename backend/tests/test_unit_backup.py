"""备份与恢复单元测试（临时 SQLite；不触碰真实库）。

覆盖：备份清单（sha256 / 逐表行数）、列表、恢复演练（dry-run 不改数据、恢复前快照、
逐表一致）、损坏文件拒绝、轮转、MySQL 缺 mysqldump 时明确报错。
"""
import os

import pytest

from app.core import backup
from app.core.config import settings


def _manual_dir() -> str:
    return os.path.join(settings.BACKUP_DIR, "manual")


def test_create_backup_writes_manifest_and_lists(sql_db_ready):
    result = backup.create_backup("manual")
    assert result["ok"], result
    manifest = result["data"]
    assert os.path.isfile(manifest["path"]) and manifest["bytes"] > 0
    assert len(manifest["sha256"]) == 64
    assert manifest["dialect"] == "sqlite" and manifest["kind"] == "manual"
    # 逐表行数来自真实备份文件（表齐全；本用例可能早于 bootstrap 账号，故只断言表存在与总行数）
    assert "t_user" in manifest["tables"] and "t_course" in manifest["tables"]
    assert manifest["total_rows"] >= 1
    assert os.path.isfile(manifest["path"] + ".manifest.json")

    items = backup.list_backups(kind="manual", limit=50)
    assert any(i["file"] == manifest["file"] and i["manifest"] for i in items)

    verified = backup.verify_backup(manifest["path"])
    assert verified["ok"], verified
    assert verified["data"]["integrity"] == "ok"
    assert verified["data"]["tables"] == manifest["tables"]


def test_restore_roundtrip_dry_run_then_restore(sql_db_ready, teacher):
    db = sql_db_ready
    keep_course = db.create_course("恢复演练-备份前", teacher["user_id"], tenant_id=1)
    result = backup.create_backup("manual")
    assert result["ok"], result
    backup_path = result["data"]["path"]
    before = db._query_one("SELECT count(*) AS c FROM t_course")["c"]

    # 备份之后新增的课程：恢复后应消失
    extra_course = db.create_course("恢复演练-备份后", teacher["user_id"], tenant_id=1)
    assert db.get_course(extra_course) is not None

    # dry-run：只校验，不改数据
    dry = backup.restore_sqlite(backup_path, dry_run=True)
    assert dry["ok"] and dry["data"]["changed"] is False
    assert db.get_course(extra_course) is not None

    # 真正恢复：恢复前先快照当前库，逐表行数与备份一致
    restored = backup.restore_sqlite(backup_path, dry_run=False)
    assert restored["ok"], restored
    assert restored["data"]["changed"] is True
    assert restored["data"]["snapshot"] and os.path.isfile(restored["data"]["snapshot"])
    assert db._query_one("SELECT count(*) AS c FROM t_course")["c"] == before
    assert db.get_course(extra_course) is None
    assert db.get_course(keep_course) is not None


def test_verify_rejects_corrupt_and_missing(tmp_path):
    broken = tmp_path / "broken.bak"
    broken.write_bytes(b"this is not a sqlite database")
    r = backup.verify_backup(str(broken))
    assert r["ok"] is False and r["code"] == 2002

    empty = tmp_path / "empty.bak"
    empty.write_bytes(b"")
    assert backup.verify_backup(str(empty))["ok"] is False

    assert backup.verify_backup(str(tmp_path / "missing.bak"))["ok"] is False


def test_prune_keeps_latest(sql_db_ready, monkeypatch):
    stamps = iter(["20990101_000001_001", "20990101_000002_002", "20990101_000003_003"])
    monkeypatch.setattr(backup, "_stamp", lambda: next(stamps))
    for _ in range(3):
        assert backup.create_backup("manual")["ok"]

    backup.prune_kind("manual", 2)
    directory = _manual_dir()
    files = [n for n in os.listdir(directory) if n.endswith(".bak")]
    assert len(files) == 2
    assert all(os.path.isfile(os.path.join(directory, n + ".manifest.json")) for n in files)


def test_mysql_backup_without_tool_reports_clearly(monkeypatch):
    monkeypatch.setattr(backup.dialect, "is_mysql", lambda: True)
    monkeypatch.setattr(backup.settings, "MYSQLDUMP_PATH", "definitely-not-a-real-tool-xyz")
    result = backup.create_backup("manual")
    assert result["ok"] is False
    assert result["code"] == 5002
    assert "mysqldump" in result["message"]


def test_restore_script_dry_run_and_list(sql_db_ready, capsys):
    from scripts import restore_db

    result = backup.create_backup("manual")
    assert result["ok"]
    path = result["data"]["path"]

    assert restore_db.main(["--list"]) == 0
    assert result["data"]["file"] in capsys.readouterr().out

    # 不带 --confirm → 等同 dry-run，提示但不改数据
    assert restore_db.main(["--from", path]) == 0
    out = capsys.readouterr().out
    assert "dry-run" in out and "未修改任何数据" in out
