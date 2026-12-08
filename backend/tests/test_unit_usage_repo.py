"""t_ai_usage 写入与聚合统计。"""
from app.db.database import SQLDatabase


def _db(tmp_path):
    db = SQLDatabase(db_path=str(tmp_path / "usage.db"))
    db.init_tables()
    return db


class TestUsageRepo:
    def test_summary_and_grouping(self, tmp_path):
        db = _db(tmp_path)
        uid = db._execute(
            "INSERT INTO t_user (username, password_hash, role) VALUES (?, ?, ?)",
            ("usage_u", "x", "teacher"),
        )
        db._execute(
            "INSERT INTO t_course (course_name, teacher_id, course_code) VALUES (?, ?, ?)",
            ("用量课程", uid, "USAGE1"),
        )
        cid = db.get_course_by_name("用量课程")["course_id"]

        db.insert_ai_usage(operation="qa", provider="llm", user_id=uid,
                           course_id=cid, total_tokens=10, prompt_tokens=6,
                           completion_tokens=4)
        db.insert_ai_usage(operation="qa", provider="llm", user_id=uid,
                           course_id=cid, total_tokens=20, reported=0)
        db.insert_ai_usage(operation="extraction", provider="llm",
                           total_tokens=30, request_count=2)

        summary = db.usage_summary(days=14)
        assert summary["calls"] == 3
        assert summary["total_tokens"] == 60
        assert summary["unreported"] == 1

        by_op = {r["key"]: r for r in db.usage_grouped(days=14, group_by="operation")}
        assert by_op["qa"]["tokens"] == 30
        assert by_op["extraction"]["tokens"] == 30

        by_user = db.usage_grouped(days=14, group_by="user")
        assert any(r["label"] == "usage_u" and r["tokens"] == 30 for r in by_user)

        by_course = db.usage_grouped(days=14, group_by="course")
        assert any(r["label"] == "用量课程" and r["tokens"] == 30 for r in by_course)

        recent = db.usage_recent(10)
        assert len(recent) == 3
        assert recent[0]["operation"] == "extraction"

    def test_group_by_rejects_unknown(self, tmp_path):
        db = _db(tmp_path)
        db.insert_ai_usage(operation="qa", provider="llm", total_tokens=1)
        rows = db.usage_grouped(days=14, group_by="drop table t_user")
        assert rows and rows[0]["key"] == "qa"    # 回退到 operation，不拼任意 SQL
