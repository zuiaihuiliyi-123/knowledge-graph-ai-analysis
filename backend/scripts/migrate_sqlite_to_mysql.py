"""
SQLite → MySQL 数据迁移脚本（一次性搬迁）。

职责：
1. 在 MySQL 上建库（不存在才建）并按 `app/db/dialect.mysql_schema_statements()` 建表；
2. 按外键拓扑顺序逐表复制数据（批量 executemany）；
3. 校准各表 AUTO_INCREMENT 续号（取 max(id)+1，避免复用已删除主键）；
4. 逐表行数核对，输出迁移报告；任何一步失败即停止，不留下"看似成功"的半成品。

用法（在 backend/ 目录下）：
    python scripts/migrate_sqlite_to_mysql.py --yes
    python scripts/migrate_sqlite_to_mysql.py --source ./data/app.db --yes

- 连接参数读环境变量：MYSQL_HOST / MYSQL_PORT / MYSQL_USER / MYSQL_PASSWORD / MYSQL_DATABASE
  （与 app 运行同一套配置，见 backend/.env.example）。
- `--yes` 为显式确认：本脚本会向目标库写数据（目标表非空时默认拒绝，
  --force 可清库重来，包含 Alembic 的 alembic_version 版本表）。
- 源库只读（immutable URI），不会改动 SQLite 数据。
"""
import argparse
import os
import sqlite3
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)

from app.core.config import settings  # noqa: E402

# 复制顺序 = 外键拓扑序（父表在前）。与 schema.py 的建表顺序一致并补全融合表。
TABLES_IN_FK_ORDER = [
    "t_user",
    "t_user_profile",
    "t_course",
    "t_course_member",
    "t_course_invite",
    "t_teacher_invite_code",
    "t_document",
    "t_document_task",
    "t_learning_record",
    "t_student_favorite",
    "t_kp_embedding",
    "t_kp_text",
    "t_question",
    "t_question_kp",
    "t_question_embedding",
    "t_answer_record",
    "t_announcement", "t_message_read",
    "t_study_task",
    "t_study_task_item",
    "t_study_task_answer",
    "t_task_paper", "t_task_student", "t_task_return", "t_grade_event", "t_grade_plan",
    # 教学管理与教务业务（成员 C）
    "t_term",
    "t_class", "t_class_member",
    "t_study_group", "t_study_group_member",
    "t_chapter",
    "t_teaching_resource",
    "t_task_leave",
    "t_exam_attempt",
    "t_attendance_session", "t_attendance_record",
    "t_interaction", "t_interaction_response",
    "t_question_favorite",
    "t_question_import_batch",
    "t_admin_audit_log",
    "t_kp_fusion_run",
    "t_kp_fusion_candidate",
    "t_kp_fusion_map",
    "t_kp_fusion_conflict",
    "t_kp_fusion_scope",
]

# 自增主键列（迁移后校准续号用）
AUTO_INCREMENT_KEYS = {
    "t_user": "user_id",
    "t_course": "course_id",
    "t_document": "doc_id",
    "t_learning_record": "record_id",
    "t_student_favorite": "id",
    "t_course_member": "member_id",
    "t_course_invite": "invite_id",
    "t_question": "question_id",
    "t_answer_record": "record_id",
    "t_announcement": "announcement_id",
    "t_study_task": "task_id",
    "t_grade_event": "event_id",
    "t_question_favorite": "id",
    "t_admin_audit_log": "log_id",
    "t_kp_fusion_candidate": "candidate_id",
    "t_kp_fusion_map": "fusion_id",
    "t_kp_fusion_conflict": "conflict_id",
    "t_teacher_invite_code": "invite_id",
    # 教学管理与教务业务（成员 C）
    "t_term": "term_id",
    "t_class": "class_id",
    "t_study_group": "group_id",
    "t_chapter": "chapter_id",
    "t_teaching_resource": "resource_id",
    "t_task_leave": "leave_id",
    "t_exam_attempt": "attempt_id",
    "t_attendance_session": "session_id",
    "t_interaction": "interaction_id",
}

BATCH_SIZE = 500


def connect_mysql(database=None):
    import pymysql
    from pymysql.cursors import DictCursor
    return pymysql.connect(
        host=settings.MYSQL_HOST, port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER, password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE if settings.MYSQL_DATABASE else None,
        charset="utf8mb4", autocommit=False, cursorclass=DictCursor,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="SQLite → MySQL 数据迁移")
    parser.add_argument("--source", default=settings.SQLITE_DB_PATH,
                        help="SQLite 源库路径（默认 settings.SQLITE_DB_PATH）")
    parser.add_argument("--yes", action="store_true", help="确认执行写入")
    parser.add_argument("--force", action="store_true",
                        help="目标库已有表时先 DROP 再重建（危险：清掉目标库全部业务表）")
    args = parser.parse_args()

    if not args.yes:
        print("该脚本会向 MySQL 目标库写入数据，请加 --yes 显式确认。")
        return 2

    # 源库只读打开（immutable：连 WAL 都不触碰）
    src = sqlite3.connect(f"file:{args.source}?immutable=1", uri=True)
    src.row_factory = sqlite3.Row
    src_tables = {r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 't_%'")}
    missing = [t for t in TABLES_IN_FK_ORDER if t not in src_tables]
    if missing:
        print(f"提示：源库缺少这些表（将跳过）：{missing}")

    dst = connect_mysql()
    try:
        with dst.cursor() as cur:
            cur.execute(
                f"CREATE DATABASE IF NOT EXISTS `{settings.MYSQL_DATABASE}` "
                f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cur.execute(f"USE `{settings.MYSQL_DATABASE}`")

        # 目标表非空时拒绝（除非 --force）：否则会在已有数据上重复插入，
        # 轻则主键冲突中断、重则留下半成品。与文件头注释的承诺一致。
        if not args.force:
            with dst.cursor() as cur:
                existing = []
                for t in TABLES_IN_FK_ORDER:
                    cur.execute(
                        "SELECT 1 FROM information_schema.TABLES "
                        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s LIMIT 1", (t,))
                    if not cur.fetchone():
                        continue
                    cur.execute(f"SELECT COUNT(*) AS c FROM `{t}`")
                    n = cur.fetchone()["c"]
                    if n:
                        existing.append((t, n))
            if existing:
                print("[FAIL] 目标库已有数据，拒绝覆盖（可加 --force 清库重来）：")
                for t, n in existing:
                    print(f"  {t}: {n} 行")
                return 1

        if args.force:
            with dst.cursor() as cur:
                cur.execute("SET FOREIGN_KEY_CHECKS = 0")
                for t in TABLES_IN_FK_ORDER:
                    cur.execute(f"DROP TABLE IF EXISTS `{t}`")
                # 版本表必须一起清掉：否则 init_tables 会判为 versioned，
                # 误以为表结构已建好而跳过基线，随后拷数据报 Unknown column。
                cur.execute("DROP TABLE IF EXISTS `alembic_version`")
                cur.execute("SET FOREIGN_KEY_CHECKS = 1")
            dst.commit()
            print("已清空目标库业务表（--force）")

        # 建表 + 幂等迁移：必须走应用自身的 init_tables()，而不是只执行
        # mysql_schema_statements()。_SCHEMA_SQL 刻意不含「后续新增列」
        # （join_code / grade_status / import_status / governance_status …），
        # 它们只由 _migrate() 的 ALTER TABLE 补齐；只建基础表就拷数据会报
        # Unknown column 'join_code'。init_tables 幂等，重复执行安全。
        from app.db.database import sql_db
        sql_db.init_tables()

        report = {}
        started = time.monotonic()
        with dst.cursor() as cur:
            for table in TABLES_IN_FK_ORDER:
                if table not in src_tables:
                    continue
                rows = src.execute(f"SELECT * FROM {table}").fetchall()
                if not rows:
                    report[table] = 0
                    continue
                columns = rows[0].keys()
                col_list = ", ".join(f"`{c}`" for c in columns)
                placeholders = ", ".join(["%s"] * len(columns))
                insert_sql = f"INSERT INTO `{table}` ({col_list}) VALUES ({placeholders})"
                data = [tuple(r[c] for c in columns) for r in rows]
                for i in range(0, len(data), BATCH_SIZE):
                    cur.executemany(insert_sql, data[i:i + BATCH_SIZE])
                report[table] = len(rows)
                print(f"  {table}: {len(rows)} 行")

            # 校准 AUTO_INCREMENT 续号：取 max(id)+1，避免复用历史上已删除的主键
            for table, key in AUTO_INCREMENT_KEYS.items():
                if table not in src_tables:
                    continue
                cur.execute(f"SELECT COALESCE(MAX(`{key}`), 0) + 1 AS n FROM `{table}`")
                cur.execute(f"ALTER TABLE `{table}` AUTO_INCREMENT = {cur.fetchone()['n']}")
        dst.commit()

        # 逐表行数核对（源 vs 目标）
        mismatches = []
        with dst.cursor() as cur:
            for table, n_src in report.items():
                cur.execute(f"SELECT COUNT(*) AS c FROM `{table}`")
                n_dst = cur.fetchone()["c"]
                if n_dst != n_src:
                    mismatches.append((table, n_src, n_dst))
        elapsed = time.monotonic() - started
        print(f"\n迁移完成：{len(report)} 张表 / {sum(report.values())} 行 / {elapsed:.1f}s")
        if mismatches:
            print("[FAIL] 行数不一致（需人工核对）：")
            for t, a, b in mismatches:
                print(f"  {t}: 源 {a} 行 / 目标 {b} 行")
            return 1
        # 不用 emoji：Windows GBK 控制台 encode 不了，会在成功路径上抛 UnicodeEncodeError
        print("[OK] 逐表行数核对一致")
        return 0
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    sys.exit(main())
