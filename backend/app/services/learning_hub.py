"""由当前课程权限和实时任务状态生成消息，已读凭据按用户和事件版本保存。"""

import logging
import heapq
from collections import defaultdict

from ..core.database import db as graph
from ..core.sql_database import sql_db as db
from .question_recommender import kp_mastery, WEAK_THRESHOLD, HALF_LIFE_DAYS
from .study_service import study_home
from .teaching_service import teaching_home

log = logging.getLogger(__name__)


def message_feed(user, home=None):
    uid = user["user_id"]
    teacher = user["role"] == "teacher"
    if home is None:
        home = teaching_home(user) if teacher else study_home(user)
    courses = home["courses"]
    ids = [c["course_id"] for c in courses]
    messages = []
    if not ids:
        return {"courses": courses, "messages": messages}
    marks = ",".join("?" for _ in ids)
    read = {
        (r["course_id"], r["message_key"])
        for r in db._query(
            f"SELECT course_id,message_key FROM t_message_read WHERE user_id=? AND course_id IN ({marks})", (uid, *ids)
        )
    }

    def add(row, kind, key, title, body, **extra):
        cid = row["course_id"]
        messages.append(
            dict(course_id=cid, kind=kind, key=key, title=title, body=body, seen=(cid, key) in read, **extra)
        )

    for t in home["tasks"]:
        tid = t["task_id"]
        if teacher and t["pending"]:
            add(
                t,
                "grading",
                f"grading/{tid}/{t['latest_pending']}",
                t["title"],
                f"还有 {t['pending']} 份作答待批改",
                task_id=tid,
            )
        elif not teacher and t["state"] == "open" and 0 < t["due_ts"] - home["now"] <= 86400:
            add(
                t,
                "deadline",
                f"deadline/{tid}/{t['due_ts']}",
                t["title"],
                f"已完成 {t['completed']}/{t['question_count']} 题",
                task_id=tid,
                due_ts=t["due_ts"],
            )
    for n in home.get("notifications", []):
        add(
            n,
            "return" if n["reason"] else "remind",
            f"notice/{n['task_id']}/{n['reminded']}",
            n["title"],
            n["reason"] or "老师提醒你尽快提交作业。",
            task_id=n["task_id"],
            due_ts=n["due_ts"],
            reminded=n["reminded"],
        )
        messages[-1]["seen"] = bool(n["seen"])
    for row in db._query(
        f"""SELECT a.*,u.display_name FROM t_announcement a
            LEFT JOIN t_user u ON u.user_id=a.author_id
            WHERE a.withdrawn=0 AND a.course_id IN ({marks}) ORDER BY a.announcement_id DESC""",
        tuple(ids),
    ):
        aid = row["announcement_id"]
        add(
            row,
            "announcement",
            f"announcement/{aid}",
            row["title"],
            row["content"],
            announcement_id=aid,
            author=row["display_name"],
            created_ts=row["created_ts"],
        )
        if uid == row["author_id"]:
            messages[-1]["seen"] = True
    for r in home.get("feedback", []):
        if r["grade_status"] == "GRADED":
            key = f"feedback/{r['record_id']}/{r['graded_at']}/{r['grade_version']}"
            add(
                r,
                "feedback",
                key,
                r["task_title"] or r["stem"],
                f"{r['score']} 分 · {r['comment'] or '已完成批改'}",
                record_id=r["record_id"],
                graded_at=r["graded_at"],
            )
            r.update(seen=messages[-1]["seen"], message_key=key)
    messages.sort(key=lambda m: m["seen"])
    return {"courses": courses, "messages": messages}


def read_messages(user, keys):
    uid = user["user_id"]
    current = message_feed(user)["messages"]
    with db._connect() as conn:
        for m in current:
            if m["key"] not in keys or m["seen"]:
                continue
            if "reminded" in m:
                conn.execute(
                    "UPDATE t_task_student SET seen=1 WHERE user_id=? AND task_id=? AND reminded=?",
                    (uid, m["task_id"], m["reminded"]),
                )
            else:
                conn.execute(
                    "INSERT OR IGNORE INTO t_message_read(user_id,course_id,message_key) VALUES(?,?,?)",
                    (uid, m["course_id"], m["key"]),
                )


def prerequisite_edges(cid):
    try:
        return graph.query(
            """MATCH (a:KnowledgePoint {course_id:$cid})
               OPTIONAL MATCH (a)-[:PRECEDES]->(b:KnowledgePoint {course_id:$cid})
               RETURN a.kp_id AS src, a.name AS name, a.document_id AS document_id,
                      a.description AS description, b.kp_id AS dst ORDER BY name,src""",
            {"cid": cid},
        )
    except Exception as exc:
        log.warning("课程 %s 无法读取先修边，按掌握度排序：%s", cid, exc)
        return []


def profile(uid, cid, goal, edges):
    records = db._query(
        """SELECT r.question_id,r.answered_at,r.score,r.is_correct,
            CASE WHEN p.task_id IS NULL THEN q.kp_id ELSE p.kp_id END AS kp_id
        FROM t_answer_record r JOIN t_question q ON q.question_id=r.question_id AND q.course_id=r.course_id
        LEFT JOIN t_study_task_answer a ON a.record_id=r.record_id
        LEFT JOIN t_task_paper p ON p.task_id=a.task_id AND p.question_id=r.question_id
        WHERE r.user_id=? AND r.course_id=? AND r.grade_status='GRADED'
        AND NOT EXISTS (SELECT 1 FROM t_task_return x WHERE x.record_id=r.record_id)
        ORDER BY r.record_id""",
        (uid, cid),
    )
    scores = kp_mastery(records, db.list_records_by_user_course(uid, cid))
    points = {
        r["kp_id"]: r
        for r in db._query(
            "SELECT kp_id,name,document_id,description FROM t_kp_text WHERE course_id=? ORDER BY name,kp_id", (cid,)
        )
    }
    # 尚未标注题库的课程可能没有文本缓存。在线时以图谱节点为准，保留孤立知识点。
    live = {
        e["src"]: dict(
            kp_id=e["src"], name=e["name"], document_id=e.get("document_id"), description=e.get("description")
        )
        for e in edges
        if e.get("name") and e["src"]
    }
    points = live or points
    attempted = {r["question_id"]: i for i, r in enumerate(records)}
    questions = db._query(
        """SELECT question_id,kp_id FROM t_question
        WHERE course_id=? AND is_active=1 AND kp_id IS NOT NULL ORDER BY question_id""",
        (cid,),
    )
    for q in sorted(questions, key=lambda q: attempted.get(q["question_id"], -1)):
        if q["kp_id"] in points:
            points[q["kp_id"]].setdefault("question_id", q["question_id"])
    for kid, p in points.items():
        p.update(scores.get(kid, {"mastery": None, "attempts": 0}))
        v = p["mastery"]
        p["level"] = "未评估" if v is None else "薄弱" if v <= WEAK_THRESHOLD else "巩固" if v < 80 else "已掌握"
    parents = defaultdict(set)
    for e in edges:
        if e["src"] in points and e["dst"] in points:
            parents[e["dst"]].add(e["src"])
    ordered = sorted(
        points.values(), key=lambda p: (["薄弱", "未评估", "巩固", "已掌握"].index(p["level"]), p["mastery"] or 0)
    )
    return {"points": ordered, "path": plan_path(points, parents, goal), "has_edges": bool(parents)}


def plan_path(points, parents, goal=None):
    """只在先修已满足的集合中动态选课。先切断回边，避免环阻塞其他分支。"""
    def due(p):
        return (p.get("days_since") or 0) >= HALF_LIFE_DAYS

    def needed(k):
        return k == goal or points[k]["level"] != "已掌握" or due(points[k])

    # 指定目标时只取其依赖闭包。已经掌握的中间节点仍可能有薄弱的基础。
    roots = [goal] if goal in points else sorted(points)
    children = defaultdict(set)
    pending, active = {}, set()
    for root in roots:
        stack = [(root, False)]
        while stack:
            k, leaving = stack.pop()
            if leaving:
                active.remove(k)
                continue
            if k in pending:
                continue
            active.add(k)
            deps = set(parents.get(k, ())) - active
            pending[k] = len(deps)
            for parent in deps:
                children[parent].add(k)
            stack.append((k, True))
            stack.extend((parent, False) for parent in sorted(deps, reverse=True))

    def priority(k):
        p = points[k]
        # 未评估按中性起点处理，久未练习和能解锁多个后续节点的基础适当前移。
        gap = 100 - WEAK_THRESHOLD - 1 if p["mastery"] is None else 100 - p["mastery"]
        review = min(20, max(0, p.get("days_since") or 0) * 10 / HALF_LIFE_DAYS)
        unlock = min(12, 4 * len(children[k]))
        return (0 if not needed(k) else 1, -(gap + review + unlock), p["name"], k)

    queue = [priority(k) for k, count in pending.items() if not count]
    heapq.heapify(queue)
    path = []
    while queue:
        k = heapq.heappop(queue)[-1]
        p = points[k]
        if needed(k):
            if k == goal:
                reason = "目标知识点"
            else:
                reason = {"薄弱": "优先补弱", "未评估": "首次学习", "巩固": "复习巩固", "已掌握": "到期复习"}[p["level"]]
                if children[k]:
                    reason = "先修基础 · " + reason
                if due(p):
                    reason += f" · {int(p['days_since'])} 天未练"
            path.append({"kp_id": k, "reason": reason})
        for child in children[k]:
            pending[child] -= 1
            if not pending[child]:
                heapq.heappush(queue, priority(child))
    return path
