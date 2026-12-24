"""答题记录、判分与题目收藏。"""

import time

from ..schema import (ANSWER_GRADE_STATUS, MANUAL_GRADE_TYPES)
from ..connection import _now

class PracticeMixin:
    """答题记录、判分与题目收藏。"""

    def list_practice_questions(self, course_id: int, document_id=None, kp_id: str = None,
                                kp_ids=None,
                                q_type: str = None, limit: int = 10,
                                exclude_ids=None, auto_grade_only: bool = True) -> list:
        """出题查询：仅取启用题目，随机排序；document_id 传入时含「该文档题 + 课程通用题」。

        auto_grade_only=True（默认）：主观题（FILL/ESSAY）不进随机出题池——它们要教师批改、
        作答耗时长，混进随机卷会拉垮体验；只有显式指定 q_type 时才取（"不硬插入"策略）。
        """
        where, params = ["course_id = ?", "is_active = 1"], [course_id]
        if document_id is not None:
            where.append("(document_id = ? OR document_id IS NULL)")
            params.append(document_id)
        # 知识点过滤（关联表口径；本查询 FROM 无别名，qualifier 传表名）
        self._kp_filter(where, params, kp_id, kp_ids, qualifier="t_question")
        if q_type:
            where.append("q_type = ?")
            params.append(q_type)
        elif auto_grade_only:
            marks = ", ".join("?" for _ in MANUAL_GRADE_TYPES)
            where.append(f"q_type NOT IN ({marks})")
            params.extend(MANUAL_GRADE_TYPES)
        if exclude_ids:
            placeholders = ",".join("?" for _ in exclude_ids)
            where.append(f"question_id NOT IN ({placeholders})")
            params.extend(list(exclude_ids))
        params.append(limit)
        return self._query(
            f"SELECT * FROM t_question WHERE {' AND '.join(where)} "
            f"ORDER BY RANDOM() LIMIT ?",
            tuple(params),
        )


    # ---------- 题库：学生答题记录 ----------

    def add_answer_record(self, user_id: int, course_id: int, document_id, question_id: int,
                          user_answer, is_correct: bool, score: float = 0,
                          grade_source: str = "AUTO", grade_status: str = "GRADED",
                          task_id: int | None = None, exam_attempt_id: int | None = None) -> int | None:
        """追加一条答题记录（不覆盖历史，同一题可多次作答）。

        grade_status 默认 'GRADED'（客观题提交即判分，与历史行为一致）；
        主观题（FILL/ESSAY）由上层显式传 'PENDING'——提交只落库、不判分，等待教师批改。

        教学管理扩展（截止 / 补交 / 考试）：
        - 截止口径：t_task_student.due_ts（特殊截止时间）优先于 t_study_task.due_ts；
        - 补交：allow_late=1 且未超过 late_due_ts（缺省 = 有效截止 + 7 天）仍可提交，记 late=1；
        - 考试：传 exam_attempt_id 按作答尝试的 deadline_ts 判定；普通补交路径不允许绕过考试计时。
        """
        if grade_status not in ANSWER_GRADE_STATUS:
            grade_status = "GRADED"
        with self._connect() as conn:
            late = 0
            now = int(time.time())
            if task_id is not None:
                task = conn.execute(
                    """SELECT t.task_id, t.withdrawn, t.due_ts, t.question_count,
                              t.kind, t.allow_late, t.late_due_ts,
                              s.user_id AS assigned, s.due_ts AS student_due_ts
                       FROM t_study_task t
                       LEFT JOIN t_task_student s ON s.task_id = t.task_id AND s.user_id = ?
                       WHERE t.task_id = ? AND t.course_id = ?""",
                    (user_id, task_id, course_id),
                ).fetchone()
                if task is None or task["withdrawn"] or task["assigned"] is None:
                    return None
                if not conn.execute(
                    "SELECT 1 AS x FROM t_study_task_item WHERE task_id = ? AND question_id = ?",
                    (task_id, question_id),
                ).fetchone():
                    return None
                paper_count = conn.execute(
                    """SELECT COUNT(*) AS n FROM t_study_task_item i
                       JOIN t_task_paper q ON q.question_id = i.question_id AND q.task_id = i.task_id
                       WHERE i.task_id = ? AND q.course_id = ?""",
                    (task_id, course_id),
                ).fetchone()["n"]
                if paper_count != task["question_count"]:
                    return None
                if task["kind"] != "HOMEWORK" and exam_attempt_id is None:
                    return None
                if exam_attempt_id is not None:
                    attempt = conn.execute(
                        """SELECT attempt_id, status, deadline_ts FROM t_exam_attempt
                           WHERE attempt_id = ? AND task_id = ? AND user_id = ?""",
                        (exam_attempt_id, task_id, user_id),
                    ).fetchone()
                    if (attempt is None or attempt["status"] != "IN_PROGRESS"
                            or now >= attempt["deadline_ts"]):
                        return None
                else:
                    due = task["student_due_ts"] if task["student_due_ts"] is not None else task["due_ts"]
                    if now >= due:
                        if not task["allow_late"]:
                            return None
                        late_due = task["late_due_ts"] if task["late_due_ts"] is not None else due + 7 * 86400
                        if now >= late_due:
                            return None
                        late = 1
            record_id = conn.execute(
                "INSERT INTO t_answer_record "
                "(user_id, course_id, document_id, question_id, user_answer, is_correct, "
                " score, grade_source, grade_status, answered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, course_id, document_id, question_id, self._json_text(user_answer),
                 1 if is_correct else 0, score, grade_source, grade_status, _now()),
            ).lastrowid
            if task_id is not None:
                # 与原作答同事务。重复提交、撤回、过期或错题号都不能留下多余的作答记录。
                saved = conn.execute("""
                    INSERT OR IGNORE INTO t_study_task_answer
                        (task_id, question_id, user_id, record_id, late)
                    SELECT t.task_id, i.question_id, ?, ?, ?
                    FROM t_study_task t JOIN t_study_task_item i ON t.task_id = i.task_id
                    WHERE t.task_id = ? AND t.course_id = ? AND i.question_id = ?
                      AND t.withdrawn = 0
                      AND EXISTS (SELECT 1 FROM t_task_student s WHERE s.task_id=t.task_id AND s.user_id=?)
                      AND t.question_count = (
                          SELECT COUNT(*) FROM t_study_task_item j
                          JOIN t_task_paper q ON q.question_id = j.question_id AND q.task_id=j.task_id
                          WHERE j.task_id = t.task_id AND q.course_id = t.course_id
                      )
                """, (user_id, record_id, late, task_id, course_id, question_id, user_id))
                if saved.rowcount != 1:
                    conn.rollback()
                    return None
            return record_id


    def list_answer_records(self, user_id: int, course_id: int = None, document_id=None,
                            only_wrong: bool = False, include_pending: bool = True) -> list:
        """查询答题记录（时间倒序）；only_wrong=True 仅返回答错的记录（错题本原始数据）。

        include_pending=False 时排除「待批改」的主观题记录——错题本、正确率、掌握度
        都必须用这个口径，否则"交了但老师还没批"会被当成答错。
        """
        where, params = ["user_id = ?"], [user_id]
        if course_id is not None:
            where.append("course_id = ?")
            params.append(course_id)
        if document_id is not None:
            where.append("document_id = ?")
            params.append(document_id)
        if only_wrong:
            where.append("is_correct = 0")
        if not include_pending:
            where.append("grade_status = 'GRADED'")
        return self._query(
            f"SELECT * FROM t_answer_record WHERE {' AND '.join(where)} ORDER BY record_id DESC",
            tuple(params),
        )


    def list_answer_records_by_course(self, course_id: int) -> list:
        """某课程全部答题记录（教师端统计学生练习情况）"""
        return self._query(
            "SELECT * FROM t_answer_record WHERE course_id = ? ORDER BY user_id, record_id",
            (course_id,),
        )


    def count_answers_by_course(self, course_id: int) -> int:
        return self._query_one(
            "SELECT count(*) AS cnt FROM t_answer_record WHERE course_id = ?", (course_id,),
        )["cnt"]


    def list_course_answers_for_analytics(self, course_id: int) -> list:
        """课程全部作答记录（学情分析用）：带出归属知识点与「试卷快照」口径。

        - **排除已退回订正**的作答（t_task_return）：退回的作答不计入正确率/掌握度，
          与 `learning_hub.profile` 的统计口径一致；
        - 知识点优先取试卷快照 `t_task_paper.kp_id`（作业发布后题目被改，快照不漂移），
          没有快照时退回题目主知识点 `t_question.kp_id`；一题多知识点由服务层按
          `t_question_kp` 展开（KP_ATTRIBUTION_MODE=all/primary）；
        - `grade_status` 原样返回：待批（PENDING）记录只用于「最近活跃时间」，
          不进正确率与掌握度（对错未知）。
        """
        return self._query(
            """
            SELECT r.record_id, r.user_id, r.course_id, r.document_id, r.question_id,
                   r.is_correct, r.score, r.grade_status, r.answered_at,
                   COALESCE(p.kp_id, q.kp_id) AS kp_id
            FROM t_answer_record r
            JOIN t_question q ON q.question_id = r.question_id AND q.course_id = r.course_id
            LEFT JOIN t_study_task_answer a ON a.record_id = r.record_id
            LEFT JOIN t_task_paper p ON p.task_id = a.task_id AND p.question_id = r.question_id
            WHERE r.course_id = ?
              AND NOT EXISTS (SELECT 1 FROM t_task_return x WHERE x.record_id = r.record_id)
            ORDER BY r.record_id
            """,
            (course_id,),
        )


    def count_answers_by_question(self, question_id: int) -> int:
        """某题被作答次数（题目是否可物理删除的判据：已作答过则只允许软删）"""
        return self._query_one(
            "SELECT count(*) AS cnt FROM t_answer_record WHERE question_id = ?", (question_id,),
        )["cnt"]


    def get_answer_record(self, record_id: int) -> dict:
        """取单条作答记录（批改前校验归属与题型用）"""
        return self._query_one(
            "SELECT * FROM t_answer_record WHERE record_id = ?", (record_id,)
        )


    # ---------- 题库：主观题批改（Scope B，就地更新 t_answer_record） ----------

    def grade_answer_record(self, record_id: int, score: float, is_correct: bool,
                            graded_by: int, comment: str = None, task_id: int | None = None, reason=None) -> int:
        """教师批改单条作答：就地更新（分数/对错/评语/批改痕迹），返回影响行数。

        - grade_status 置 GRADED、grade_source 置 TEACHER：与客观题（AUTO）可区分；
        - 允许重批（覆盖旧分与旧评语）——这是「就地更新」方案的既定语义（不留痕）。
        """
        # 作业连续批改只接受当前名册内的待批题，避免协作教师同时提交时覆盖已保存的分数。
        with self._connect() as conn:
            return self._save_grade(conn, record_id, score, is_correct, graded_by, comment, task_id, reason)

    def _save_grade(self, conn, rid, score, correct, teacher, comment, tid=None, reason=None):
        # 写锁覆盖读取旧分、改分及审计，避免并发覆盖初批。
        conn.execute("UPDATE t_answer_record SET record_id=record_id WHERE record_id=?", (rid,))
        old = conn.execute("""SELECT r.*,a.task_id,t.withdrawn,x.returned_at FROM t_answer_record r
            LEFT JOIN t_study_task_answer a ON a.record_id=r.record_id
            LEFT JOIN t_study_task t ON t.task_id=a.task_id
            LEFT JOIN t_task_return x ON x.record_id=r.record_id WHERE r.record_id=?""",(rid,)).fetchone()
        if not old or old["returned_at"]:
            return 0
        graded = old["grade_status"] == "GRADED"
        if tid is not None and (old["task_id"] != tid or old["withdrawn"] or (graded and not reason)):
            return 0
        stamp = _now()
        conn.execute("""UPDATE t_answer_record SET score=?,is_correct=?,grade_status='GRADED',
            grade_source='TEACHER',graded_by=?,graded_at=?,comment=? WHERE record_id=?""",
            (score,int(correct),teacher,stamp,comment,rid))
        conn.execute("""INSERT INTO t_grade_event(record_id,teacher_id,old_score,new_score,
            old_comment,new_comment,reason,changed_at) VALUES(?,?,?,?,?,?,?,?)""",
            (rid,teacher,old["score"] if graded else None,score,old["comment"],comment,
             reason or ("原批改台改判" if graded else "首次批改"),stamp))
        return 1

    def grade_answer_records_batch(self, record_ids: list, score: float, is_correct: bool,
                                   graded_by: int, comment: str = None) -> int:
        with self._connect() as conn:
            return sum(self._save_grade(conn, rid, score, is_correct, graded_by, comment)
                       for rid in sorted(set(record_ids)))

    def grading_question(self, record):
        row = self._query_one("""SELECT p.* FROM t_study_task_answer a
            JOIN t_task_paper p ON a.task_id=p.task_id AND a.question_id=p.question_id
            WHERE a.record_id=?""", (record["record_id"],))
        return row or self.get_question(record["question_id"])

    def list_pending_answer_records(self, course_id: int, document_id=None, kp_id: str = None,
                                    kp_ids=None,
                                    student_id: int = None, limit: int = 50,
                                    offset: int = 0, status: str = "PENDING") -> list:
        """批改台列表（教师视角，联表带出题面 / 参考答案 / 学生信息）。

        - status='PENDING'（默认）：只取待批改，排序按 record_id 升序 = 先交先批；
        - status='GRADED'：取已批改（**限定主观题**，客观题由系统判分不属于人工批改台），
          排序按 graded_at 倒序 = 最近批改在前，供教师复查与改判；
        - status='ALL'：不过滤状态（仍按 record_id 升序）。
        document_id 口径与题目列表一致（含课程通用题）。
        参考答案随该接口下发给教师，学生端绝不可复用本方法。
        """
        where, params = ["r.course_id = ?", "NOT EXISTS (SELECT 1 FROM t_task_return tr WHERE tr.record_id=r.record_id)"], [course_id]
        if status == "GRADED":
            where.append("r.grade_status = 'GRADED'")
            where.append(f"CASE WHEN fp.task_id IS NULL THEN q.q_type ELSE fp.q_type END IN ({', '.join('?' for _ in MANUAL_GRADE_TYPES)})")
            params.extend(MANUAL_GRADE_TYPES)
        elif status == "ALL":
            pass
        else:
            where.append("r.grade_status = 'PENDING'")
        if document_id is not None:
            where.append("(r.document_id = ? OR r.document_id IS NULL)")
            params.append(document_id)
        self._kp_filter(where, params, kp_id, kp_ids)
        if student_id is not None:
            where.append("r.user_id = ?")
            params.append(student_id)
        order_by = "r.graded_at DESC, r.record_id DESC" if status == "GRADED" else "r.record_id ASC"
        params.extend([limit, offset])
        return self._query(
            f"""
            SELECT r.*, CASE WHEN fp.task_id IS NULL THEN q.stem ELSE fp.stem END AS stem, CASE WHEN fp.task_id IS NULL THEN q.q_type ELSE fp.q_type END AS q_type, CASE WHEN fp.task_id IS NULL THEN q.kp_id ELSE fp.kp_id END AS kp_id,
                   CASE WHEN fp.task_id IS NULL THEN q.options ELSE fp.options END AS question_options,
                   CASE WHEN fp.task_id IS NULL THEN q.answer ELSE fp.answer END AS reference_answer, CASE WHEN fp.task_id IS NULL THEN q.analysis ELSE fp.analysis END AS analysis,
                   CASE WHEN fp.task_id IS NULL THEN q.difficulty ELSE fp.difficulty END AS difficulty, CASE WHEN fp.task_id IS NULL THEN q.document_id ELSE fp.document_id END AS question_document_id,
                   COALESCE(u.display_name, u.username, '') AS student_name,
                   u.username AS student_username
            FROM t_answer_record r
            JOIN t_question q ON q.question_id = r.question_id LEFT JOIN t_study_task_answer ta ON ta.record_id=r.record_id LEFT JOIN t_task_paper fp ON fp.task_id=ta.task_id AND fp.question_id=r.question_id
            LEFT JOIN t_user u ON u.user_id = r.user_id
            WHERE {' AND '.join(where)}
            ORDER BY {order_by}
            LIMIT ? OFFSET ?
            """,
            tuple(params),
        )


    def count_pending_answer_records(self, course_id: int, document_id=None, kp_id: str = None,
                                     kp_ids=None,
                                     student_id: int = None, status: str = "PENDING") -> int:
        """批改台条数（与 list_pending_answer_records 同一口径，含 status 筛选）"""
        where, params = ["r.course_id = ?", "NOT EXISTS (SELECT 1 FROM t_task_return tr WHERE tr.record_id=r.record_id)"], [course_id]
        if status == "GRADED":
            where.append("r.grade_status = 'GRADED'")
            where.append(f"CASE WHEN fp.task_id IS NULL THEN q.q_type ELSE fp.q_type END IN ({', '.join('?' for _ in MANUAL_GRADE_TYPES)})")
            params.extend(MANUAL_GRADE_TYPES)
        elif status == "ALL":
            pass
        else:
            where.append("r.grade_status = 'PENDING'")
        if document_id is not None:
            where.append("(r.document_id = ? OR r.document_id IS NULL)")
            params.append(document_id)
        self._kp_filter(where, params, kp_id, kp_ids)
        if student_id is not None:
            where.append("r.user_id = ?")
            params.append(student_id)
        return self._query_one(
            f"SELECT count(*) AS cnt FROM t_answer_record r "
            f"JOIN t_question q ON q.question_id = r.question_id LEFT JOIN t_study_task_answer ta ON ta.record_id=r.record_id LEFT JOIN t_task_paper fp ON fp.task_id=ta.task_id AND fp.question_id=r.question_id "
            f"WHERE {' AND '.join(where)}",
            tuple(params),
        )["cnt"]


    def answer_grading_summary(self, course_id: int) -> dict:
        """批改进度汇总：{pending, graded, manual_total, auto_total, avg_score}

        - manual_total = 主观题（FILL/ESSAY）作答总数，auto_total = 客观题作答总数；
        - avg_score 只统计已批改记录：未批改记录的 0 分是占位值，不能拉低平均分。
        """
        rows = self._query(
            """
            SELECT CASE WHEN fp.task_id IS NULL THEN q.q_type ELSE fp.q_type END AS q_type, r.grade_status AS grade_status,
                   count(*) AS cnt, AVG(r.score) AS avg_score
            FROM t_answer_record r
            JOIN t_question q ON q.question_id = r.question_id LEFT JOIN t_study_task_answer ta ON ta.record_id=r.record_id LEFT JOIN t_task_paper fp ON fp.task_id=ta.task_id AND fp.question_id=r.question_id
            WHERE r.course_id = ? AND NOT EXISTS (SELECT 1 FROM t_task_return tr WHERE tr.record_id=r.record_id)
            GROUP BY CASE WHEN fp.task_id IS NULL THEN q.q_type ELSE fp.q_type END, r.grade_status
            """,
            (course_id,),
        )
        summary = {"pending": 0, "graded": 0, "manual_total": 0, "auto_total": 0,
                   "avg_score": 0.0}
        weighted, scored = 0.0, 0
        for r in rows:
            if r["grade_status"] == "PENDING":
                summary["pending"] += r["cnt"]
            else:
                summary["graded"] += r["cnt"]
                if r["avg_score"] is not None:
                    weighted += r["avg_score"] * r["cnt"]
                    scored += r["cnt"]
            if r["q_type"] in MANUAL_GRADE_TYPES:
                summary["manual_total"] += r["cnt"]
            else:
                summary["auto_total"] += r["cnt"]
        summary["avg_score"] = round(weighted / scored, 1) if scored else 0.0
        return summary


    def count_answers_grouped_by_course(self) -> dict:
        """按课程统计答题总数，返回 {course_id: count}"""
        rows = self._query(
            "SELECT course_id, count(*) AS cnt FROM t_answer_record GROUP BY course_id",
        )
        return {r["course_id"]: r["cnt"] for r in rows}


    # ---------- 题库：学生题目收藏（独立于知识点收藏 t_student_favorite） ----------

    def add_question_favorite(self, user_id: int, course_id: int, question_id: int) -> bool:
        """新增题目收藏（INSERT OR IGNORE 幂等）；返回是否新插入（True=新增，False=已存在）"""
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO t_question_favorite (user_id, course_id, question_id) "
                "VALUES (?, ?, ?)",
                (user_id, course_id, question_id),
            )
            conn.commit()
            return cur.rowcount > 0


    def remove_question_favorite(self, user_id: int, course_id: int, question_id: int) -> int:
        """取消题目收藏，返回删除条数"""
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM t_question_favorite "
                "WHERE user_id = ? AND course_id = ? AND question_id = ?",
                (user_id, course_id, question_id),
            )
            conn.commit()
            return cur.rowcount


    def list_question_favorites(self, user_id: int, course_id: int) -> list:
        """查询某用户某课程的题目收藏（按收藏时间倒序）"""
        return self._query(
            "SELECT question_id, course_id, created_at FROM t_question_favorite "
            "WHERE user_id = ? AND course_id = ? ORDER BY id DESC",
            (user_id, course_id),
        )


    def list_question_favorite_ids(self, user_id: int, course_id: int) -> set:
        """某用户某课程已收藏的 question_id 集合（出题时回填 is_favorited 标记）"""
        rows = self._query(
            "SELECT question_id FROM t_question_favorite WHERE user_id = ? AND course_id = ?",
            (user_id, course_id),
        )
        return {r["question_id"] for r in rows}


    def count_question_favorites_grouped(self, course_id: int) -> dict:
        """按题统计某课程的收藏数，返回 {question_id: count}（教师端「题目收藏情况」）"""
        rows = self._query(
            "SELECT question_id, count(*) AS cnt FROM t_question_favorite "
            "WHERE course_id = ? GROUP BY question_id",
            (course_id,),
        )
        return {r["question_id"]: r["cnt"] for r in rows}


    def list_question_favorite_users(self, course_id: int, question_id: int = None) -> list:
        """某课程（或某题）的收藏明细：谁收藏了哪道题，[{user_id, question_id, created_at}]"""
        if question_id is not None:
            return self._query(
                "SELECT user_id, question_id, created_at FROM t_question_favorite "
                "WHERE course_id = ? AND question_id = ? ORDER BY id DESC",
                (course_id, question_id),
            )
        return self._query(
            "SELECT user_id, question_id, created_at FROM t_question_favorite "
            "WHERE course_id = ? ORDER BY id DESC",
            (course_id,),
        )
