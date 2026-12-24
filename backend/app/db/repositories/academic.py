"""教学管理与教务业务（成员 C）：学期 / 班级 / 分组 / 章节 / 资源 / 请假 / 考试 / 签到 / 互动。

只做数据访问，业务校验与权限判定在 services/academic_service.py。
SQL 全部使用 `?` 占位符与 SQLite 方言，MySQL 后端由 dialect 层自动翻译。
"""

import time

from ..connection import _now


def _marks(ids) -> str:
    return ", ".join("?" for _ in ids)


class AcademicMixin:
    """教学管理与教务业务数据访问。"""

    # ==================== 学期 ====================

    def list_terms(self, tenant_id: int) -> list:
        return self._query(
            """SELECT t.*,
                      (SELECT COUNT(*) FROM t_course c WHERE c.term_id = t.term_id) AS course_count
               FROM t_term t WHERE t.tenant_id = ?
               ORDER BY t.is_current DESC, COALESCE(t.start_date, '') DESC, t.term_id DESC""",
            (tenant_id,),
        )

    def get_term(self, term_id: int) -> dict:
        return self._query_one("SELECT * FROM t_term WHERE term_id = ?", (term_id,))

    def get_term_by_name(self, tenant_id: int, name: str) -> dict:
        return self._query_one(
            "SELECT * FROM t_term WHERE tenant_id = ? AND name = ?", (tenant_id, name))

    def create_term(self, tenant_id: int, name: str, start_date, end_date,
                    created_by: int) -> int:
        return self._execute(
            "INSERT INTO t_term (tenant_id, name, start_date, end_date, is_current, created_by) "
            "VALUES (?, ?, ?, ?, 0, ?)",
            (tenant_id, name, start_date, end_date, created_by),
        )

    def update_term(self, term_id: int, **fields) -> None:
        cols = [k for k in ("name", "start_date", "end_date") if k in fields]
        if not cols:
            return
        sets = ", ".join(f"{c} = ?" for c in cols)
        self._execute(
            f"UPDATE t_term SET {sets} WHERE term_id = ?",
            tuple(fields[c] for c in cols) + (term_id,),
        )

    def set_current_term(self, tenant_id: int, term_id: int) -> bool:
        with self._connect() as conn:
            conn.execute("UPDATE t_term SET is_current = 0 WHERE tenant_id = ?", (tenant_id,))
            changed = conn.execute(
                "UPDATE t_term SET is_current = 1 WHERE tenant_id = ? AND term_id = ?",
                (tenant_id, term_id),
            ).rowcount
            conn.commit()
            return changed == 1

    def delete_term(self, term_id: int) -> int:
        with self._connect() as conn:
            conn.execute("UPDATE t_course SET term_id = NULL WHERE term_id = ?", (term_id,))
            cur = conn.execute("DELETE FROM t_term WHERE term_id = ?", (term_id,))
            conn.commit()
            return cur.rowcount

    def count_term_courses(self, term_id: int) -> int:
        row = self._query_one("SELECT COUNT(*) AS cnt FROM t_course WHERE term_id = ?", (term_id,))
        return row["cnt"] if row else 0

    def set_course_term(self, course_id: int, term_id) -> None:
        self._execute(
            "UPDATE t_course SET term_id = ?, updated_at = ? WHERE course_id = ?",
            (term_id, _now(), course_id),
        )

    def set_course_teaching_archive(self, course_id: int, archived_by: int, archived: bool) -> None:
        self._execute(
            "UPDATE t_course SET teaching_archived_at = ?, teaching_archived_by = ? WHERE course_id = ?",
            (_now() if archived else None, archived_by if archived else None, course_id),
        )

    # ==================== 班级与名单 ====================

    def list_classes(self, course_id: int) -> list:
        return self._query(
            """SELECT c.*,
                      (SELECT COUNT(*) FROM t_class_member m WHERE m.class_id = c.class_id) AS member_count
               FROM t_class c WHERE c.course_id = ? ORDER BY c.class_id""",
            (course_id,),
        )

    def get_class(self, class_id: int) -> dict:
        return self._query_one("SELECT * FROM t_class WHERE class_id = ?", (class_id,))

    def get_class_by_name(self, course_id: int, name: str) -> dict:
        return self._query_one(
            "SELECT * FROM t_class WHERE course_id = ? AND name = ?", (course_id, name))

    def create_class(self, course_id: int, name: str, description: str = None) -> int:
        now = _now()
        return self._execute(
            "INSERT INTO t_class (course_id, name, description, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (course_id, name, description, now, now),
        )

    def update_class(self, class_id: int, **fields) -> None:
        cols = [k for k in ("name", "description") if k in fields]
        if not cols:
            return
        sets = ", ".join(f"{c} = ?" for c in cols)
        self._execute(
            f"UPDATE t_class SET {sets}, updated_at = ? WHERE class_id = ?",
            tuple(fields[c] for c in cols) + (_now(), class_id),
        )

    def delete_class(self, class_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM t_class WHERE class_id = ?", (class_id,))
            conn.commit()
            return cur.rowcount

    def assign_class_members(self, class_id: int, course_id: int, user_ids: list) -> int:
        """把学生调整到指定班级：同一课程内一人只保留一个班级（先清后插）。"""
        now = _now()
        count = 0
        with self._connect() as conn:
            for uid in user_ids:
                conn.execute(
                    """DELETE FROM t_class_member WHERE user_id = ? AND class_id IN
                       (SELECT k.class_id FROM t_class k WHERE k.course_id = ?)""",
                    (uid, course_id),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO t_class_member (class_id, user_id, added_at) VALUES (?, ?, ?)",
                    (class_id, uid, now),
                )
                count += 1
            conn.commit()
        return count

    def remove_class_member(self, class_id: int, user_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM t_class_member WHERE class_id = ? AND user_id = ?",
                (class_id, user_id),
            )
            conn.commit()
            return cur.rowcount

    def list_roster(self, course_id: int, keyword: str = None, class_id=None,
                    unassigned: bool = False) -> list:
        """课程已通过审核的学生名单（附学号、班级）。"""
        where = ["m.course_id = ?", "m.status = 'approved'",
                 "u.role = 'student'", "u.is_active = 1"]
        params = [course_id]
        if keyword:
            like = f"%{keyword.strip()}%"
            where.append("(u.username LIKE ? OR COALESCE(p.real_name, u.display_name, '') LIKE ? "
                         "OR COALESCE(p.student_no, '') LIKE ?)")
            params.extend([like, like, like])
        if unassigned:
            where.append("cl.class_id IS NULL")
        elif class_id is not None:
            where.append("cl.class_id = ?")
            params.append(class_id)
        return self._query(
            f"""
            SELECT m.user_id, u.username,
                   COALESCE(p.real_name, u.display_name, u.username) AS display_name,
                   p.student_no, u.email,
                   cl.class_id, cl.name AS class_name
            FROM t_course_member m
            JOIN t_user u ON u.user_id = m.user_id
            LEFT JOIN t_user_profile p ON p.user_id = m.user_id
            LEFT JOIN t_class cl ON cl.class_id = (
                SELECT cm.class_id FROM t_class_member cm
                JOIN t_class k ON k.class_id = cm.class_id
                WHERE cm.user_id = m.user_id AND k.course_id = m.course_id
                ORDER BY cm.class_id LIMIT 1)
            WHERE {' AND '.join(where)}
            ORDER BY COALESCE(p.student_no, u.username)
            """,
            tuple(params),
        )

    def roster_user_ids(self, course_id: int) -> set:
        rows = self._query(
            """SELECT m.user_id FROM t_course_member m
               JOIN t_user u ON u.user_id = m.user_id
               JOIN t_course c ON c.course_id = m.course_id AND c.tenant_id = u.tenant_id
               WHERE m.course_id = ? AND m.status = 'approved' AND u.role = 'student' AND u.is_active = 1""",
            (course_id,),
        )
        return {r["user_id"] for r in rows}

    def find_user_by_student_no(self, student_no: str) -> dict:
        return self._query_one(
            """SELECT u.*, p.student_no, p.real_name FROM t_user u
               JOIN t_user_profile p ON p.user_id = u.user_id
               WHERE p.student_no = ?
               ORDER BY CASE WHEN u.role = 'student' THEN 0 ELSE 1 END, u.is_active DESC, u.user_id
               LIMIT 1""",
            (student_no,),
        )

    # ==================== 学生分组 ====================

    def list_groups(self, course_id: int) -> list:
        return self._query(
            """SELECT g.*,
                      (SELECT COUNT(*) FROM t_study_group_member m WHERE m.group_id = g.group_id) AS member_count
               FROM t_study_group g WHERE g.course_id = ? ORDER BY g.group_id""",
            (course_id,),
        )

    def get_group(self, group_id: int) -> dict:
        return self._query_one("SELECT * FROM t_study_group WHERE group_id = ?", (group_id,))

    def get_group_by_name(self, course_id: int, name: str) -> dict:
        return self._query_one(
            "SELECT * FROM t_study_group WHERE course_id = ? AND name = ?", (course_id, name))

    def create_group(self, course_id: int, name: str, created_by: int) -> int:
        return self._execute(
            "INSERT INTO t_study_group (course_id, name, created_by, created_at) VALUES (?, ?, ?, ?)",
            (course_id, name, created_by, _now()),
        )

    def rename_group(self, group_id: int, name: str) -> None:
        self._execute("UPDATE t_study_group SET name = ? WHERE group_id = ?", (name, group_id))

    def delete_group(self, group_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM t_study_group WHERE group_id = ?", (group_id,))
            conn.commit()
            return cur.rowcount

    def group_member_ids(self, group_id: int) -> list:
        rows = self._query(
            "SELECT user_id FROM t_study_group_member WHERE group_id = ?", (group_id,))
        return [r["user_id"] for r in rows]

    def set_group_members(self, group_id: int, user_ids: list) -> None:
        now = _now()
        with self._connect() as conn:
            conn.execute("DELETE FROM t_study_group_member WHERE group_id = ?", (group_id,))
            if user_ids:
                conn.executemany(
                    "INSERT OR IGNORE INTO t_study_group_member (group_id, user_id, added_at) VALUES (?, ?, ?)",
                    [(group_id, uid, now) for uid in user_ids],
                )
            conn.commit()

    def group_members(self, course_id: int) -> dict:
        """课程全部分组的成员明细：{group_id: [ {user_id, username, display_name, student_no} ]}"""
        rows = self._query(
            """SELECT gm.group_id, u.user_id, u.username,
                      COALESCE(p.real_name, u.display_name, u.username) AS display_name,
                      p.student_no
               FROM t_study_group_member gm
               JOIN t_study_group g ON g.group_id = gm.group_id
               JOIN t_user u ON u.user_id = gm.user_id
               LEFT JOIN t_user_profile p ON p.user_id = u.user_id
               WHERE g.course_id = ?
               ORDER BY gm.group_id, COALESCE(p.student_no, u.username)""",
            (course_id,),
        )
        result = {}
        for r in rows:
            result.setdefault(r.pop("group_id"), []).append(r)
        return result

    # ==================== 课程章节与教学进度 ====================

    def list_chapters(self, course_id: int) -> list:
        return self._query(
            """SELECT * FROM t_chapter WHERE course_id = ?
               ORDER BY sort_no, chapter_id""",
            (course_id,),
        )

    def get_chapter(self, chapter_id: int) -> dict:
        return self._query_one("SELECT * FROM t_chapter WHERE chapter_id = ?", (chapter_id,))

    def next_chapter_sort(self, course_id: int) -> int:
        row = self._query_one(
            "SELECT COALESCE(MAX(sort_no), 0) AS n FROM t_chapter WHERE course_id = ?",
            (course_id,),
        )
        return (row["n"] if row else 0) + 1

    def create_chapter(self, course_id: int, title: str, description: str,
                       sort_no: int, planned_date: str) -> int:
        now = _now()
        return self._execute(
            "INSERT INTO t_chapter (course_id, title, description, sort_no, status, progress, "
            "planned_date, created_at, updated_at) VALUES (?, ?, ?, ?, 'NOT_STARTED', 0, ?, ?, ?)",
            (course_id, title, description, sort_no, planned_date, now, now),
        )

    def update_chapter(self, chapter_id: int, **fields) -> None:
        allowed = ("title", "description", "sort_no", "status", "progress",
                   "planned_date", "completed_at")
        cols = [k for k in allowed if k in fields]
        if not cols:
            return
        sets = ", ".join(f"{c} = ?" for c in cols)
        self._execute(
            f"UPDATE t_chapter SET {sets}, updated_at = ? WHERE chapter_id = ?",
            tuple(fields[c] for c in cols) + (_now(), chapter_id),
        )

    def delete_chapter(self, chapter_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM t_chapter WHERE chapter_id = ?", (chapter_id,))
            conn.commit()
            return cur.rowcount

    def reorder_chapters(self, course_id: int, chapter_ids: list) -> None:
        with self._connect() as conn:
            for index, cid in enumerate(chapter_ids, start=1):
                conn.execute(
                    "UPDATE t_chapter SET sort_no = ?, updated_at = ? WHERE chapter_id = ? AND course_id = ?",
                    (index, _now(), cid, course_id),
                )
            conn.commit()

    # ==================== 教学资源 ====================

    def list_resources(self, course_id: int, chapter_id=None) -> list:
        where = ["r.course_id = ?"]
        params = [course_id]
        if chapter_id is not None:
            where.append("r.chapter_id = ?")
            params.append(chapter_id)
        return self._query(
            f"""SELECT r.*, ch.title AS chapter_title,
                       COALESCE(u.display_name, u.username) AS uploader_name
                FROM t_teaching_resource r
                LEFT JOIN t_chapter ch ON ch.chapter_id = r.chapter_id
                LEFT JOIN t_user u ON u.user_id = r.uploader_id
                WHERE {' AND '.join(where)}
                ORDER BY r.chapter_id IS NULL, r.chapter_id, r.resource_id DESC""",
            tuple(params),
        )

    def get_resource(self, resource_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_teaching_resource WHERE resource_id = ?", (resource_id,))

    def create_resource(self, course_id: int, chapter_id, title: str, category: str,
                        kind: str, file_name, file_path, file_size: int, url,
                        description, uploader_id: int) -> int:
        return self._execute(
            """INSERT INTO t_teaching_resource
               (course_id, chapter_id, title, category, kind, file_name, file_path, file_size,
                url, description, uploader_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (course_id, chapter_id, title, category, kind, file_name, file_path, file_size,
             url, description, uploader_id, _now()),
        )

    def delete_resource(self, resource_id: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM t_teaching_resource WHERE resource_id = ?", (resource_id,))
            conn.commit()
            return cur.rowcount

    # ==================== 请假、补交与特殊截止时间 ====================

    def create_leave(self, task_id: int, course_id: int, user_id: int,
                     reason: str, requested_due_ts) -> int:
        return self._execute(
            """INSERT INTO t_task_leave
               (task_id, course_id, user_id, reason, requested_due_ts, status, created_at)
               VALUES (?, ?, ?, ?, ?, 'PENDING', ?)""",
            (task_id, course_id, user_id, reason, requested_due_ts, _now()),
        )

    def get_leave(self, leave_id: int) -> dict:
        return self._query_one("SELECT * FROM t_task_leave WHERE leave_id = ?", (leave_id,))

    def pending_leave(self, task_id: int, user_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_task_leave WHERE task_id = ? AND user_id = ? AND status = 'PENDING'",
            (task_id, user_id),
        )

    def list_leaves(self, course_id: int, task_id=None, status: str = None) -> list:
        where = ["l.course_id = ?"]
        params = [course_id]
        if task_id is not None:
            where.append("l.task_id = ?")
            params.append(task_id)
        if status:
            where.append("l.status = ?")
            params.append(status)
        return self._query(
            f"""SELECT l.*, t.title AS task_title, t.due_ts AS task_due_ts,
                       u.username, COALESCE(p.real_name, u.display_name, u.username) AS display_name,
                       p.student_no, s.due_ts AS student_due_ts
                FROM t_task_leave l
                JOIN t_study_task t ON t.task_id = l.task_id
                JOIN t_user u ON u.user_id = l.user_id
                LEFT JOIN t_user_profile p ON p.user_id = l.user_id
                LEFT JOIN t_task_student s ON s.task_id = l.task_id AND s.user_id = l.user_id
                WHERE {' AND '.join(where)}
                ORDER BY CASE WHEN l.status = 'PENDING' THEN 0 ELSE 1 END, l.leave_id DESC""",
            tuple(params),
        )

    def my_leaves(self, user_id: int, course_id=None) -> list:
        where = ["l.user_id = ?"]
        params = [user_id]
        if course_id is not None:
            where.append("l.course_id = ?")
            params.append(course_id)
        return self._query(
            f"""SELECT l.*, t.title AS task_title, t.due_ts AS task_due_ts
                FROM t_task_leave l JOIN t_study_task t ON t.task_id = l.task_id
                WHERE {' AND '.join(where)}
                ORDER BY l.leave_id DESC LIMIT 50""",
            tuple(params),
        )

    def review_leave(self, leave_id: int, status: str, approved_due_ts,
                     reviewer_id: int, note: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE t_task_leave SET status = ?, approved_due_ts = ?, reviewer_id = ?,
                          review_note = ?, reviewed_at = ?
                   WHERE leave_id = ? AND status = 'PENDING'""",
                (status, approved_due_ts, reviewer_id, note, _now(), leave_id),
            )
            conn.commit()
            return cur.rowcount

    def set_task_student_deadline(self, task_id: int, user_ids: list, due_ts) -> int:
        if not user_ids:
            return 0
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE t_task_student SET due_ts = ? WHERE task_id = ? AND user_id IN ({_marks(user_ids)})",
                (due_ts, task_id, *user_ids),
            )
            conn.commit()
            return cur.rowcount

    def set_task_late_policy(self, task_id: int, course_id: int, allow_late: int,
                             late_due_ts) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE t_study_task SET allow_late = ?, late_due_ts = ?
                   WHERE task_id = ? AND course_id = ? AND withdrawn = 0""",
                (1 if allow_late else 0, late_due_ts, task_id, course_id),
            )
            conn.commit()
            return cur.rowcount

    def task_students_with_deadline(self, task_id: int) -> list:
        return self._query(
            """SELECT s.task_id, s.user_id, s.username, s.display_name, s.student_no,
                      s.due_ts AS custom_due_ts, s.reminded, s.seen
               FROM t_task_student s WHERE s.task_id = ? ORDER BY s.username""",
            (task_id,),
        )

    # ==================== 考试与限时测验 ====================

    def get_attempt(self, task_id: int, user_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_exam_attempt WHERE task_id = ? AND user_id = ?", (task_id, user_id))

    def get_attempt_by_id(self, attempt_id: int) -> dict:
        return self._query_one("SELECT * FROM t_exam_attempt WHERE attempt_id = ?", (attempt_id,))

    def create_attempt(self, task_id: int, course_id: int, user_id: int,
                       started_at: int, deadline_ts: int) -> dict:
        """开始作答：已有尝试直接返回（幂等），否则新建 IN_PROGRESS 记录。"""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM t_exam_attempt WHERE task_id = ? AND user_id = ?",
                (task_id, user_id),
            ).fetchone()
            if existing:
                return dict(existing)
            conn.execute(
                """INSERT INTO t_exam_attempt
                   (task_id, course_id, user_id, started_at, deadline_ts, status)
                   VALUES (?, ?, ?, ?, ?, 'IN_PROGRESS')""",
                (task_id, course_id, user_id, started_at, deadline_ts),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM t_exam_attempt WHERE task_id = ? AND user_id = ?",
                (task_id, user_id),
            ).fetchone()
            return dict(row) if row else None

    def update_attempt(self, attempt_id: int, status: str, submitted_at=None, score=None) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE t_exam_attempt SET status = ?, submitted_at = ?, score = ? WHERE attempt_id = ?",
                (status, submitted_at, score, attempt_id),
            )
            conn.commit()
            return cur.rowcount

    def expire_attempts(self, task_id: int, now: int) -> int:
        """把已超过作答截止时间仍处 IN_PROGRESS 的尝试置为 TIMEOUT（返回影响行数）。"""
        with self._connect() as conn:
            cur = conn.execute(
                """UPDATE t_exam_attempt SET status = 'TIMEOUT', submitted_at = deadline_ts
                   WHERE task_id = ? AND status = 'IN_PROGRESS' AND deadline_ts <= ?""",
                (task_id, now),
            )
            conn.commit()
            return cur.rowcount

    def attempt_roster(self, task_id: int) -> list:
        return self._query(
            """SELECT s.user_id, s.username, s.display_name, s.student_no, s.due_ts,
                      a.attempt_id, a.started_at, a.deadline_ts, a.submitted_at,
                      a.status AS attempt_status, a.score
               FROM t_task_student s
               LEFT JOIN t_exam_attempt a ON a.task_id = s.task_id AND a.user_id = s.user_id
               WHERE s.task_id = ?
               ORDER BY s.username""",
            (task_id,),
        )

    def attempt_summary(self, task_id: int, user_id: int) -> dict:
        """单个尝试的作答统计：已答题数、已判分总分、待批改数。"""
        row = self._query_one(
            """SELECT COUNT(a.record_id) AS answered,
                      COALESCE(SUM(CASE WHEN r.grade_status = 'GRADED' THEN r.score ELSE 0 END), 0) AS graded_total,
                      COUNT(CASE WHEN r.grade_status = 'PENDING' THEN 1 END) AS pending
               FROM t_study_task_answer a
               JOIN t_answer_record r ON r.record_id = a.record_id
               WHERE a.task_id = ? AND a.user_id = ?""",
            (task_id, user_id),
        )
        return row or {"answered": 0, "graded_total": 0, "pending": 0}

    def exam_tasks(self, course_id: int) -> list:
        return self._query(
            """SELECT t.task_id, t.course_id, t.title, t.kind, t.start_ts, t.due_ts,
                      t.duration_min, t.question_count, t.created_by, t.chapter_id,
                      t.target_scope, t.target_ids,
                      (SELECT COUNT(*) FROM t_task_student s WHERE s.task_id = t.task_id) AS assigned,
                      (SELECT COUNT(*) FROM t_exam_attempt a WHERE a.task_id = t.task_id
                          AND a.status <> 'IN_PROGRESS') AS submitted,
                      (SELECT COUNT(*) FROM t_exam_attempt a WHERE a.task_id = t.task_id
                          AND a.status = 'IN_PROGRESS') AS in_progress,
                      (SELECT AVG(a.score) FROM t_exam_attempt a WHERE a.task_id = t.task_id
                          AND a.score IS NOT NULL) AS avg_score
               FROM t_study_task t
               WHERE t.course_id = ? AND t.kind IN ('EXAM', 'QUIZ') AND t.withdrawn = 0
               ORDER BY COALESCE(t.start_ts, 0) DESC, t.task_id DESC""",
            (course_id,),
        )

    def my_exams(self, user_id: int, course_ids: list) -> list:
        if not course_ids:
            return []
        return self._query(
            f"""SELECT t.task_id, t.course_id, c.course_name, t.title, t.kind,
                       t.start_ts, t.due_ts, t.duration_min, t.question_count,
                       a.attempt_id, a.status AS attempt_status, a.started_at,
                       a.deadline_ts, a.submitted_at, a.score
                FROM t_study_task t
                JOIN t_course c ON c.course_id = t.course_id
                JOIN t_task_student s ON s.task_id = t.task_id AND s.user_id = ?
                LEFT JOIN t_exam_attempt a ON a.task_id = t.task_id AND a.user_id = ?
                WHERE t.course_id IN ({_marks(course_ids)})
                  AND t.withdrawn = 0 AND t.kind IN ('EXAM', 'QUIZ')
                ORDER BY COALESCE(t.start_ts, 0) DESC, t.task_id DESC""",
            (user_id, user_id, *course_ids),
        )

    def exam_question_ids(self, task_id: int) -> list:
        rows = self._query(
            "SELECT question_id FROM t_study_task_item WHERE task_id = ? ORDER BY sort_no",
            (task_id,),
        )
        return [r["question_id"] for r in rows]

    # ==================== 组卷 / 题库导入辅助 ====================

    def paper_candidates(self, course_id: int, q_types=None, difficulty_min=None,
                         difficulty_max=None, kp_ids=None) -> list:
        where = ["q.course_id = ?", "q.is_active = 1"]
        params = [course_id]
        if q_types:
            where.append(f"q.q_type IN ({_marks(q_types)})")
            params.extend(q_types)
        if difficulty_min is not None:
            where.append("q.difficulty >= ?")
            params.append(difficulty_min)
        if difficulty_max is not None:
            where.append("q.difficulty <= ?")
            params.append(difficulty_max)
        if kp_ids:
            where.append(
                f"EXISTS (SELECT 1 FROM t_question_kp qk WHERE qk.question_id = q.question_id "
                f"AND qk.kp_id IN ({_marks(kp_ids)}))")
            params.extend(kp_ids)
        return self._query(
            f"SELECT q.* FROM t_question q WHERE {' AND '.join(where)} ORDER BY q.question_id",
            tuple(params),
        )

    def existing_question_stems(self, course_id: int) -> set:
        rows = self._query("SELECT stem FROM t_question WHERE course_id = ?", (course_id,))
        return {(r.get("stem") or "").strip() for r in rows}

    # ==================== 课堂签到 ====================

    def create_attendance_session(self, course_id: int, title: str, code: str,
                                  opened_by: int, start_ts: int, end_ts: int) -> int:
        return self._execute(
            """INSERT INTO t_attendance_session
               (course_id, title, code, opened_by, start_ts, end_ts, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (course_id, title, code, opened_by, start_ts, end_ts, _now()),
        )

    def get_attendance_session(self, session_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_attendance_session WHERE session_id = ?", (session_id,))

    def get_open_session_by_code(self, code: str) -> dict:
        return self._query_one(
            """SELECT * FROM t_attendance_session
               WHERE code = ? AND closed_at IS NULL ORDER BY session_id DESC LIMIT 1""",
            (code,),
        )

    def attendance_code_taken(self, code: str) -> bool:
        row = self._query_one(
            "SELECT 1 AS x FROM t_attendance_session WHERE code = ? AND closed_at IS NULL LIMIT 1",
            (code,),
        )
        return row is not None

    def list_attendance_sessions(self, course_id: int) -> list:
        return self._query(
            """SELECT s.*, u.display_name AS opened_by_name,
                      (SELECT COUNT(*) FROM t_attendance_record r
                        WHERE r.session_id = s.session_id AND r.status IN ('PRESENT', 'LATE')) AS signed_count,
                      (SELECT COUNT(*) FROM t_attendance_record r
                        WHERE r.session_id = s.session_id AND r.status = 'LEAVE') AS leave_count
               FROM t_attendance_session s LEFT JOIN t_user u ON u.user_id = s.opened_by
               WHERE s.course_id = ?
               ORDER BY s.start_ts DESC, s.session_id DESC LIMIT 50""",
            (course_id,),
        )

    def close_attendance_session(self, session_id: int, closed_at: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE t_attendance_session SET closed_at = ? WHERE session_id = ? AND closed_at IS NULL",
                (closed_at, session_id),
            )
            conn.commit()
            return cur.rowcount

    def get_attendance_record(self, session_id: int, user_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_attendance_record WHERE session_id = ? AND user_id = ?",
            (session_id, user_id),
        )

    def sign_attendance(self, session_id: int, user_id: int, status: str,
                        signed_at: int, note: str = None) -> bool:
        """学生签到：已有记录时不覆盖（返回 False）。"""
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT OR IGNORE INTO t_attendance_record
                   (session_id, user_id, status, signed_at, note) VALUES (?, ?, ?, ?, ?)""",
                (session_id, user_id, status, signed_at, note),
            )
            conn.commit()
            return cur.rowcount == 1

    def mark_attendance(self, session_id: int, user_id: int, status: str,
                        signed_at=None, note: str = None) -> None:
        """教师手工标记（补签 / 请假 / 缺勤）。"""
        self._execute(
            """INSERT INTO t_attendance_record (session_id, user_id, status, signed_at, note)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(session_id, user_id) DO UPDATE SET
                   status = excluded.status,
                   signed_at = COALESCE(excluded.signed_at, t_attendance_record.signed_at),
                   note = excluded.note""",
            (session_id, user_id, status, signed_at, note),
        )

    def attendance_roster(self, session_id: int, course_id: int) -> list:
        return self._query(
            """SELECT u.user_id, u.username,
                      COALESCE(p.real_name, u.display_name, u.username) AS display_name,
                      p.student_no, r.status, r.signed_at, r.note
               FROM t_course_member m
               JOIN t_user u ON u.user_id = m.user_id
               JOIN t_course c ON c.course_id = m.course_id AND c.tenant_id = u.tenant_id
               LEFT JOIN t_user_profile p ON p.user_id = u.user_id
               LEFT JOIN t_attendance_record r ON r.session_id = ? AND r.user_id = u.user_id
               WHERE m.course_id = ? AND m.status = 'approved'
                 AND u.role = 'student' AND u.is_active = 1
               ORDER BY COALESCE(p.student_no, u.username)""",
            (session_id, course_id),
        )

    def my_attendance_sessions(self, user_id: int, course_ids: list) -> list:
        if not course_ids:
            return []
        return self._query(
            f"""SELECT s.*, c.course_name, r.status, r.signed_at,
                       CASE WHEN s.closed_at IS NULL AND s.end_ts > ? THEN 1 ELSE 0 END AS active
                FROM t_attendance_session s
                JOIN t_course c ON c.course_id = s.course_id
                LEFT JOIN t_attendance_record r ON r.session_id = s.session_id AND r.user_id = ?
                WHERE s.course_id IN ({_marks(course_ids)})
                  AND EXISTS (SELECT 1 FROM t_course_member m
                              WHERE m.course_id = s.course_id AND m.user_id = ? AND m.status = 'approved')
                ORDER BY s.start_ts DESC, s.session_id DESC LIMIT 30""",
            (int(time.time()), user_id, *course_ids, user_id),
        )

    # ==================== 课堂互动 ====================

    def create_interaction(self, course_id: int, kind: str, title: str,
                           options_json, created_by: int) -> int:
        return self._execute(
            """INSERT INTO t_interaction (course_id, kind, title, options, created_by, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (course_id, kind, title, options_json, created_by, _now()),
        )

    def get_interaction(self, interaction_id: int) -> dict:
        return self._query_one("SELECT * FROM t_interaction WHERE interaction_id = ?", (interaction_id,))

    def list_interactions(self, course_id: int) -> list:
        return self._query(
            """SELECT i.*, u.display_name AS creator_name,
                      (SELECT COUNT(*) FROM t_interaction_response r
                        WHERE r.interaction_id = i.interaction_id) AS response_count
               FROM t_interaction i LEFT JOIN t_user u ON u.user_id = i.created_by
               WHERE i.course_id = ?
               ORDER BY i.created_at DESC, i.interaction_id DESC LIMIT 50""",
            (course_id,),
        )

    def close_interaction(self, interaction_id: int, closed_at: int) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE t_interaction SET closed_at = ? WHERE interaction_id = ? AND closed_at IS NULL",
                (closed_at, interaction_id),
            )
            conn.commit()
            return cur.rowcount

    def get_interaction_response(self, interaction_id: int, user_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM t_interaction_response WHERE interaction_id = ? AND user_id = ?",
            (interaction_id, user_id),
        )

    def respond_interaction(self, interaction_id: int, user_id: int, answer: str) -> None:
        self._execute(
            """INSERT INTO t_interaction_response (interaction_id, user_id, answer, created_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(interaction_id, user_id) DO UPDATE SET
                   answer = excluded.answer, created_at = excluded.created_at""",
            (interaction_id, user_id, answer, _now()),
        )

    def interaction_responses(self, interaction_id: int) -> list:
        return self._query(
            """SELECT r.*, u.username,
                      COALESCE(p.real_name, u.display_name, u.username) AS display_name,
                      p.student_no
               FROM t_interaction_response r
               JOIN t_user u ON u.user_id = r.user_id
               LEFT JOIN t_user_profile p ON p.user_id = r.user_id
               WHERE r.interaction_id = ?
               ORDER BY r.created_at, r.user_id""",
            (interaction_id,),
        )

    def interaction_counts(self, interaction_id: int) -> list:
        return self._query(
            """SELECT answer, COUNT(*) AS cnt FROM t_interaction_response
               WHERE interaction_id = ? GROUP BY answer""",
            (interaction_id,),
        )
