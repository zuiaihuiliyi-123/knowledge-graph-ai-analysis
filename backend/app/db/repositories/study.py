"""学习工作台只读取学生有权访问的课程；同一份课后练习按学生逐题记录进度。"""


class StudyMixin:
    def study_materials(self, course_ids):
        marks = ",".join("?" for _ in course_ids)
        return self._query(
            f"""
            SELECT c.course_id, c.course_name, d.doc_id, d.file_name,
                   d.graph_status, d.entity_count
            FROM t_course c LEFT JOIN t_document d
              ON d.course_id = c.course_id AND d.parse_status = 'PARSED'
            WHERE c.course_id IN ({marks})
            ORDER BY d.doc_id DESC, c.course_id DESC
        """,
            tuple(course_ids),
        )

    def study_feedback(self, user_id, course_ids):
        marks = ",".join("?" for _ in course_ids)
        return self._query(
            f"""
            SELECT r.record_id, r.course_id, r.document_id, r.user_answer, r.comment,
                   r.score, r.grade_status, r.graded_at, r.answered_at, COALESCE(p.stem,q.stem) AS stem,
                   (SELECT COUNT(*) FROM t_grade_event ge WHERE ge.record_id=r.record_id) AS grade_version,
                   t.title AS task_title
            FROM t_answer_record r
            JOIN t_question q ON q.question_id = r.question_id AND q.course_id = r.course_id
            LEFT JOIN t_study_task_answer a ON a.record_id = r.record_id
            LEFT JOIN t_study_task t ON t.task_id = a.task_id
            LEFT JOIN t_task_paper p ON p.task_id=a.task_id AND p.question_id=r.question_id
            LEFT JOIN t_task_return x ON x.record_id=r.record_id
            WHERE r.user_id = ? AND r.course_id IN ({marks})
              AND x.record_id IS NULL AND (r.grade_source = 'TEACHER' OR r.grade_status = 'PENDING')
            ORDER BY COALESCE(r.graded_at, r.answered_at) DESC, r.record_id DESC
            LIMIT 50
        """,
            (user_id, *course_ids),
        )

    def study_reviews(self, user_id, course_ids):
        """同资料、同主知识点最近三次已判分作答；无知识点时按单题分组。"""
        marks = ",".join("?" for _ in course_ids)
        return self._query(
            f"""
            WITH recent AS (
                SELECT q.course_id, q.document_id, q.question_id, q.kp_id,
                       r.is_correct, r.record_id,
                       ROW_NUMBER() OVER (
                         PARTITION BY q.course_id, q.document_id, q.kp_id,
                           CASE WHEN q.kp_id IS NULL OR q.kp_id = '' THEN q.question_id END
                         ORDER BY r.record_id DESC
                       ) AS seq_no
                FROM t_answer_record r
                JOIN t_question q ON q.question_id = r.question_id AND q.course_id = r.course_id
                WHERE r.user_id = ? AND r.course_id IN ({marks})
                  AND r.grade_status = 'GRADED' AND q.is_active = 1
            ), weak AS (
                SELECT course_id, document_id, kp_id,
                       COUNT(*) AS attempts, SUM(1 - is_correct) AS wrong,
                       MAX(CASE WHEN is_correct = 0 THEN record_id END) AS last_wrong,
                       MAX(record_id) AS latest
                FROM recent WHERE seq_no <= 3
                GROUP BY course_id, document_id, kp_id,
                         CASE WHEN kp_id IS NULL OR kp_id = '' THEN question_id END
                HAVING SUM(1 - is_correct) > 0
            )
            SELECT w.course_id, w.document_id, w.kp_id, w.attempts, w.wrong,
                   q.question_id, SUBSTR(q.stem, 1, 100) AS stem, k.name AS kp_name
            FROM weak w JOIN t_answer_record r ON r.record_id = w.last_wrong
            JOIN t_question q ON q.question_id = r.question_id
            LEFT JOIN t_kp_text k ON k.course_id = w.course_id AND k.kp_id = w.kp_id
            WHERE w.last_wrong = w.latest OR w.wrong >= 2
            ORDER BY w.wrong DESC, w.latest DESC LIMIT 6
        """,
            (user_id, *course_ids),
        )

    def publish_study_task(self, course_id, teacher_id, title, due_ts, ids, recipients=None,
                           kind="HOMEWORK", start_ts=None, duration_min=None,
                           allow_late=0, late_due_ts=None, target_scope="ALL",
                           target_ids=None, chapter_id=None):
        """发布作业 / 考试 / 测验。

        `kind=EXAM/QUIZ` 时带 `start_ts`（开放时间）与 `duration_min`（限时分钟），
        学生作答走考试计时流程；`target_scope/target_ids` 记录发布范围用于展示与审计，
        实际下发对象由 `recipients` 解析后冻结进 t_task_student。
        """
        marks = ",".join("?" for _ in ids)
        with self._connect() as conn:
            count = conn.execute(
                f"SELECT COUNT(*) AS n FROM t_question WHERE course_id = ? "
                f"AND is_active = 1 AND question_id IN ({marks})",
                (course_id, *ids),
            ).fetchone()["n"]
            if count != len(ids):
                return None
            task_id = conn.execute(
                "INSERT INTO t_study_task (course_id, created_by, title, due_ts, question_count, "
                "kind, start_ts, duration_min, allow_late, late_due_ts, target_scope, target_ids, chapter_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (course_id, teacher_id, title, due_ts, count, kind, start_ts, duration_min,
                 1 if allow_late else 0, late_due_ts, target_scope, target_ids, chapter_id),
            ).lastrowid
            conn.executemany(
                "INSERT INTO t_study_task_item (task_id, question_id, sort_no) VALUES (?, ?, ?)",
                [(task_id, qid, pos) for pos, qid in enumerate(ids)],
            )
            self.freeze_assignment(conn, task_id, course_id, recipients)
            return task_id

    def freeze_assignment(self, conn, tid, cid, recipients=None, legacy=False):
        conn.execute(
            """
            INSERT INTO t_task_paper(task_id,question_id,course_id,document_id,kp_id,stem,q_type,difficulty,options,answer,analysis)
            SELECT i.task_id,q.question_id,q.course_id,q.document_id,q.kp_id,q.stem,q.q_type,q.difficulty,q.options,q.answer,q.analysis
            FROM t_study_task_item i JOIN t_question q ON q.question_id=i.question_id
            WHERE i.task_id=? AND q.course_id=?
        """,
            (tid, cid),
        )
        roster = self._roster
        if legacy:
            roster += """ UNION SELECT DISTINCT t.course_id,u.user_id,u.username,u.display_name
                FROM t_study_task_answer a JOIN t_study_task t ON t.task_id=a.task_id
                JOIN t_user u ON u.user_id=a.user_id JOIN t_course c ON c.course_id=t.course_id
                WHERE u.tenant_id=c.tenant_id AND t.task_id=?"""
        rows = conn.execute(
            f"""SELECT s.*,p.student_no FROM ({roster}) s
            LEFT JOIN t_user_profile p ON p.user_id=s.user_id WHERE s.course_id=?""",
            (tid, cid) if legacy else (cid,),
        ).fetchall()
        selected = [
            (tid, r["user_id"], r["username"], r["display_name"], r["student_no"])
            for r in rows
            if recipients is None or r["user_id"] in recipients
        ]
        if selected:
            conn.executemany(
                """INSERT INTO t_task_student(task_id,user_id,username,display_name,student_no)
                VALUES(?,?,?,?,?)""",
                selected,
            )

    def paper_question(self, tid, qid):
        return self._query_one(
            "SELECT *,1 AS is_active FROM t_task_paper WHERE task_id=? AND question_id=?", (tid, qid)
        )

    def withdraw_study_task(self, course_id, task_id):
        with self._connect() as conn:
            return (
                conn.execute(
                    "UPDATE t_study_task SET withdrawn = 1 WHERE course_id = ? AND task_id = ? AND withdrawn = 0",
                    (course_id, task_id),
                ).rowcount
                == 1
            )

    def study_tasks(self, course_ids, user_id, task_id=None, kinds=None):
        if not course_ids:
            return []
        condition = ""
        # 占位符顺序：s.user_id=?（LEFT JOIN）、a.user_id=?（LEFT JOIN）、IN marks、
        # 然后才是 condition 里的 kinds / EXISTS / task_id
        args = [user_id, user_id, *course_ids]
        if kinds:
            condition += f" AND t.kind IN ({','.join('?' for _ in kinds)})"
            args += list(kinds)
        if user_id is not None:
            condition += (
                " AND EXISTS (SELECT 1 FROM t_task_student z WHERE z.task_id=t.task_id AND z.user_id=?)"
            )
            args.append(user_id)
        if task_id is not None:
            condition += " AND t.task_id = ?"
            args.append(task_id)
        marks = ",".join("?" for _ in course_ids)
        return self._query(
            f"""
            SELECT t.task_id, t.course_id, t.title, t.due_ts, t.question_count,
                   t.kind, t.start_ts, t.duration_min, t.allow_late, t.late_due_ts,
                   t.target_scope, t.target_ids, t.chapter_id,
                   s.due_ts AS student_due_ts,
                   (SELECT COUNT(*) FROM t_task_student z WHERE z.task_id=t.task_id) AS roster_count,
                   COUNT(q.question_id) AS available, COUNT(a.record_id) AS completed,
                     MIN(CASE WHEN a.record_id IS NULL THEN i.sort_no+1 END) AS next_no
            FROM t_study_task t
            LEFT JOIN t_task_student s ON s.task_id = t.task_id AND s.user_id = ?
            LEFT JOIN t_study_task_item i ON i.task_id = t.task_id
            LEFT JOIN t_task_paper q ON q.question_id = i.question_id AND q.task_id=i.task_id
                 AND q.course_id = t.course_id
            LEFT JOIN t_study_task_answer a ON a.task_id = t.task_id
                 AND a.question_id = i.question_id AND a.user_id = ?
            WHERE t.course_id IN ({marks}) AND t.withdrawn = 0 {condition}
            GROUP BY t.task_id, t.course_id, t.title, t.due_ts, t.question_count,
                     t.kind, t.start_ts, t.duration_min, t.allow_late, t.late_due_ts,
                     t.target_scope, t.target_ids, t.chapter_id, s.due_ts
            ORDER BY t.due_ts, t.task_id
        """,
            tuple(args),
        )

    def returned_items(self, tid, uid):
        return self._query("""
            SELECT r.question_id,r.user_answer,r.comment,x.reason
            FROM t_task_return x JOIN t_answer_record r ON r.record_id=x.record_id
            WHERE x.task_id=? AND r.user_id=? ORDER BY r.record_id
        """,(tid,uid))

    def unanswered_study_items(self, course_id, task_id, user_id):
        return self._query(
            """
            SELECT q.*,i.sort_no FROM t_study_task_item i
            JOIN t_task_paper q ON q.question_id = i.question_id AND q.task_id=i.task_id
            LEFT JOIN t_study_task_answer a ON a.task_id = i.task_id
               AND a.question_id = i.question_id AND a.user_id = ?
            WHERE i.task_id = ? AND q.course_id = ?
              AND a.record_id IS NULL ORDER BY i.sort_no
        """,
            (user_id, task_id, course_id),
        )

    # 名册与作业进度共用同一口径。排除待审核、退课、教师、停用和跨租户账号。
    _roster = """
        SELECT m.course_id, u.user_id, u.username, u.display_name
        FROM t_course_member m
        JOIN t_user u ON u.user_id = m.user_id
        JOIN t_course c ON c.course_id = m.course_id AND c.tenant_id = u.tenant_id
        WHERE m.status = 'approved' AND u.role = 'student' AND u.is_active = 1
    """

    def teaching_courses(self, teacher_id, tenant_id):
        return self._query(
            f"""
            SELECT c.course_id, c.course_name, c.teacher_id, m.role, m.status,
                   (SELECT COUNT(*) FROM ({self._roster}) s WHERE s.course_id = c.course_id) AS students
            FROM t_course c LEFT JOIN t_course_member m
              ON m.course_id = c.course_id AND m.user_id = ?
            WHERE c.tenant_id = ? AND (c.teacher_id = ? OR m.user_id IS NOT NULL)
            ORDER BY c.course_id DESC
        """,
            (teacher_id, tenant_id, teacher_id),
        )

    def teaching_progress(self, ids, task_id=None):
        """按学生聚合，首页不查询题干、答案、评语。没有学生的任务也保留。"""
        marks = ",".join("?" for _ in ids)
        condition = "AND t.task_id = ?" if task_id is not None else ""
        return self._query(
            f"""
            SELECT t.task_id, s.user_id, COUNT(r.record_id) AS answered,
                   COUNT(CASE WHEN r.grade_status = 'PENDING' THEN 1 END) AS pending,
                   AVG(CASE WHEN r.grade_status = 'GRADED' THEN r.score END) AS mean_score,
                   MAX(CASE WHEN r.grade_status = 'PENDING' THEN r.record_id ELSE 0 END) AS latest_pending,
                   MAX(r.answered_at) AS last_answer
            FROM t_study_task t
            JOIN t_task_student s ON s.task_id=t.task_id
            JOIN t_study_task_answer a ON a.task_id = t.task_id AND a.user_id = s.user_id
            JOIN t_answer_record r ON r.record_id = a.record_id AND r.course_id = t.course_id
            WHERE t.course_id IN ({marks}) AND t.withdrawn = 0 {condition}
            GROUP BY t.task_id, s.user_id
        """,
            (*ids, task_id) if task_id is not None else tuple(ids),
        )

    def teaching_roster(self, cid, tid):
        return self._query(
            """SELECT s.user_id, s.username,
                      COALESCE(p.real_name, s.display_name, s.username) AS display_name,
                      COALESCE(p.student_no, s.student_no) AS student_no, s.due_ts
               FROM t_task_student s JOIN t_study_task t ON t.task_id=s.task_id
               LEFT JOIN t_user_profile p ON p.user_id = s.user_id
               WHERE t.course_id=? AND s.task_id=? ORDER BY s.username""",
            (cid, tid),
        )

    def teaching_questions(self, cid, task_id):
        return self._query(
            """
            SELECT i.question_id, i.sort_no, q.stem, q.q_type, q.kp_id,
                   q.document_id, k.name AS kp_name, q.options, q.answer, q.analysis
            FROM t_study_task_item i JOIN t_task_paper q ON q.question_id = i.question_id AND q.task_id=i.task_id
            LEFT JOIN t_kp_text k ON k.course_id = q.course_id AND k.kp_id = q.kp_id
            WHERE i.task_id = ? AND q.course_id = ? ORDER BY i.sort_no
        """,
            (task_id, cid),
        )

    def teaching_answers(self, cid, task_id, question_id=None):
        # 只在打开单题批改时读取作答正文。
        fields = ", r.user_answer, r.comment, r.answered_at" if question_id is not None else ""
        condition = "AND a.question_id = ?" if question_id is not None else ""
        return self._query(
            f"""
            SELECT a.question_id, a.user_id, r.record_id, r.is_correct,
                   r.grade_status, r.score, a.late {fields}
            FROM t_study_task_answer a
            JOIN t_study_task t ON a.task_id = t.task_id
            JOIN t_task_student s ON s.task_id=t.task_id AND s.user_id=a.user_id
            JOIN t_answer_record r ON r.record_id = a.record_id AND r.course_id = t.course_id
            WHERE t.course_id = ? AND t.task_id = ? AND t.withdrawn = 0 {condition}
            ORDER BY r.record_id
        """,
            (cid, task_id, question_id) if question_id is not None else (cid, task_id),
        )

    def extend_study_task(self, cid, task_id, due_ts):
        with self._connect() as conn:
            return (
                conn.execute(
                    """
                UPDATE t_study_task SET due_ts = ?
                WHERE course_id = ? AND task_id = ? AND withdrawn = 0 AND due_ts < ?
            """,
                    (due_ts, cid, task_id, due_ts),
                ).rowcount
                == 1
            )
