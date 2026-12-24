"""部署前配置体检（F 批：生产环境配置）。

    cd backend
    python scripts/preflight.py            # 打印清单；存在 FAIL 时退出码为 1

检查项：密钥来源与长度、APP_ENV 与 CORS 通配符、依赖（Neo4j / LLM / Embedding）、
关系库后端与目录可写性、备份与日志目录、定时备份配置、接口文档开关、客户端工具。
只读环境与目录权限，不改任何配置/数据。
"""
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core import config as app_config  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db import dialect  # noqa: E402

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
_results = []


def _add(level: str, name: str, detail: str) -> None:
    _results.append((level, name, detail))


def _writable_dir(path: str, name: str) -> None:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, ".preflight_probe")
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        os.remove(probe)
        _add(PASS, name, f"可写：{path}")
    except OSError as exc:
        _add(FAIL, name, f"不可写：{path}（{exc}）")


def run_checks() -> list:
    prod = app_config.APP_ENV in ("prod", "production")
    _add(PASS if (not prod or settings.SECRET_KEY_SOURCE == "env") else FAIL,
         "APP_ENV 与 SECRET_KEY",
         f"APP_ENV={app_config.APP_ENV}；密钥来源={settings.SECRET_KEY_SOURCE}"
         + ("；生产要求来自环境变量" if prod else ""))

    origins = settings.cors_origins
    if "*" in origins:
        _add(FAIL if prod else WARN, "CORS_ORIGINS",
             f"包含通配符 *：{origins}（生产环境禁止）")
    else:
        _add(PASS, "CORS_ORIGINS", ", ".join(origins))

    _add(PASS if settings.NEO4J_PASSWORD else WARN, "Neo4j 口令",
         "已配置" if settings.NEO4J_PASSWORD else "未配置 NEO4J_PASSWORD：图谱功能降级")
    llm_ok = bool(settings.LLM_API_KEY) and settings.LLM_API_KEY != "your-api-key-here"
    _add(PASS if llm_ok else WARN, "LLM 配置",
         f"{settings.LLM_MODEL} @ {settings.LLM_API_BASE}" if llm_ok else "未配置 LLM_API_KEY：抽取/问答不可用")
    _add(PASS if settings.EMBEDDING_API_KEY else WARN, "Embedding 配置",
         f"{settings.EMBEDDING_MODEL}" if settings.EMBEDDING_API_KEY
         else "未配置 EMBEDDING_API_KEY：RAG 退回关键词检索")

    backend = "mysql" if dialect.is_mysql() else "sqlite"
    if dialect.is_mysql():
        from shutil import which
        dump_ok = which(settings.MYSQLDUMP_PATH) is not None
        client_ok = which(settings.MYSQL_CLIENT_PATH) is not None
        _add(PASS if dump_ok else WARN, "MySQL 备份工具",
             f"mysqldump={settings.MYSQLDUMP_PATH}（{'可用' if dump_ok else '未找到'}）")
        _add(PASS if client_ok else WARN, "MySQL 恢复工具",
             f"mysql={settings.MYSQL_CLIENT_PATH}（{'可用' if client_ok else '未找到'}）")
    else:
        _writable_dir(os.path.dirname(os.path.abspath(settings.SQLITE_DB_PATH)) or ".", "SQLite 目录")
        if not settings.AUTO_BACKUP:
            _add(WARN, "启动前自动备份", "AUTO_BACKUP=0：启动前不留快照")
        else:
            _add(PASS, "启动前自动备份", f"保留最近 {settings.AUTO_BACKUP_KEEP} 份")
    _add(PASS, "关系库后端", backend)

    _writable_dir(settings.UPLOAD_DIR, "上传目录")
    _writable_dir(settings.BACKUP_DIR, "备份目录")
    _add(PASS if settings.BACKUP_SCHEDULE_ENABLED else WARN, "定时备份",
         f"每 {settings.BACKUP_INTERVAL_HOURS} 小时" if settings.BACKUP_SCHEDULE_ENABLED
         else "已关闭（请确保有外部定时任务调用 backup.create_backup）")
    if settings.LOG_TO_FILE:
        _writable_dir(settings.LOG_DIR, "日志目录")
        _add(PASS, "日志",
             f"{os.path.join(settings.LOG_DIR, settings.LOG_FILE)}"
             f"（轮转 {settings.LOG_MAX_BYTES // (1024 * 1024)}MB × {settings.LOG_BACKUP_COUNT}；"
             f"{'JSON' if settings.LOG_JSON else '文本'}）")
    else:
        _add(WARN, "日志", "LOG_TO_FILE=0：仅输出到控制台")

    if prod and settings.DOCS_ENABLED:
        _add(WARN, "接口文档", "生产环境建议 DOCS_ENABLED=0（当前开启 /docs）")
    else:
        _add(PASS, "接口文档", "开启" if settings.DOCS_ENABLED else "已关闭")
    return _results


def main() -> int:
    print("部署前配置体检（只读，不改任何配置）\n" + "=" * 64)
    results = run_checks()
    for level, name, detail in results:
        print(f"[{level}] {name}: {detail}")
    fails = sum(1 for r in results if r[0] == FAIL)
    warns = sum(1 for r in results if r[0] == WARN)
    print("=" * 64)
    print(f"共 {len(results)} 项：PASS {len(results) - fails - warns} / WARN {warns} / FAIL {fails}")
    if fails:
        print("存在 FAIL 项：请修正后再部署。")
        return 1
    print("无 FAIL 项，可以部署。" + ("（WARN 项请结合环境确认）" if warns else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
