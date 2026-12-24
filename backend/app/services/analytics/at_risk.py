"""学习困难学生识别与预警（规则式、可解释、无黑箱）。

每条信号都带**证据数值**（例如「学习进度 6.7% 低于 25%」），教师能看到为什么把
某个学生判成高风险；不调用大模型、不训练模型，结果可复现。阈值全部走
`core/config.py` 环境变量（默认值见 `warning_thresholds`），调整不需要改代码。

五条信号：
1. `low_progress`   进度低：学习进度 < WARNING_LOW_PROGRESS（默认 25%）；
2. `inactive`       长期不活跃：最近一次学习标记/作答距今 > WARNING_INACTIVE_DAYS（默认 7 天）；
3. `never_started`  从未开始：加入课程 >= WARNING_NOT_STARTED_DAYS（默认 3 天）且零学习/作答记录；
4. `low_accuracy`   正确率低：已判分作答 >= WARNING_MIN_ANSWERS（默认 5 题）且正确率 < WARNING_LOW_ACCURACY（默认 50%）；
5. `repeat_wrong`   反复错同一题：同一题答错 >= WARNING_REPEAT_WRONG（默认 2 次）。

等级：
- 高风险（high）：命中「进度低 / 长期不活跃 / 从未开始」之一，**且**总命中 >= 2 条；
- 中风险（medium）：命中 1 条（或只命中正确率/反复错但不足高风险条件）；
- 正常（normal）：一条不命中。

同样只做读时计算、不落库：预警反映的是当前数据，不会出现「上周的旧预警」。
"""
from collections import Counter
from datetime import datetime

from ...core.config import settings
from ...core.sql_database import sql_db
from .common import class_student_ids, load_course_kps, parse_ts, student_labels

HIGH, MEDIUM, NORMAL = "high", "medium", "normal"
LEVEL_LABELS = {HIGH: "高风险", MEDIUM: "中风险", NORMAL: "正常"}
VALID_LEVELS = (HIGH, MEDIUM, NORMAL)

# 风险分权重（仅用于同等级内排序，满分封顶 100）：等级判定看命中数与锚点信号，不看分数
SIGNAL_WEIGHTS = {
    "low_progress": 35,
    "never_started": 35,
    "inactive": 30,
    "low_accuracy": 20,
    "repeat_wrong": 15,
}
# 锚点信号：命中其一且总命中 >= 2 才是「高风险」（单条信号不足以定性为学习困难）
ANCHOR_SIGNALS = ("low_progress", "inactive", "never_started")


def warning_thresholds() -> dict:
    """当前生效的预警阈值（来自 core/config.py，环境变量可覆盖）。"""
    return {
        "low_progress": float(settings.WARNING_LOW_PROGRESS),
        "inactive_days": float(settings.WARNING_INACTIVE_DAYS),
        "not_started_days": float(settings.WARNING_NOT_STARTED_DAYS),
        "min_answers": int(settings.WARNING_MIN_ANSWERS),
        "low_accuracy": float(settings.WARNING_LOW_ACCURACY),
        "repeat_wrong": int(settings.WARNING_REPEAT_WRONG),
    }


def score_student(progress, last_active_days, joined_days, graded_count, accuracy,
                  repeat_wrong, has_activity, thresholds: dict = None) -> dict:
    """纯函数：算一名学生的预警结果 `{risk_level, risk_score, signals}`。

    入参允许 None 表示「无数据」（例如课程还没有知识点 → progress=None；
    从未有过任何活动 → last_active_days=None），无数据的信号一律不触发，
    绝不把「没数据」当成「表现差」。
    """
    th = thresholds or warning_thresholds()
    signals = []

    if progress is not None and progress < th["low_progress"]:
        signals.append({
            "key": "low_progress",
            "label": "进度低",
            "detail": f"学习进度 {progress}% 低于 {th['low_progress']:g}%",
        })
    if last_active_days is not None and last_active_days > th["inactive_days"]:
        signals.append({
            "key": "inactive",
            "label": "长期不活跃",
            "detail": f"最近学习距今 {last_active_days:g} 天（超过 {th['inactive_days']:g} 天）",
        })
    if (not has_activity) and joined_days is not None and joined_days >= th["not_started_days"]:
        signals.append({
            "key": "never_started",
            "label": "从未开始",
            "detail": f"加入 {joined_days:g} 天仍无学习与作答记录",
        })
    if (graded_count or 0) >= th["min_answers"] and accuracy is not None \
            and accuracy < th["low_accuracy"]:
        signals.append({
            "key": "low_accuracy",
            "label": "正确率低",
            "detail": f"已判分 {graded_count} 题，正确率 {accuracy:g}% 低于 {th['low_accuracy']:g}%",
        })
    if (repeat_wrong or 0) >= th["repeat_wrong"]:
        signals.append({
            "key": "repeat_wrong",
            "label": "反复错同一题",
            "detail": f"同一道题最多答错 {repeat_wrong} 次（阈值 {th['repeat_wrong']} 次）",
        })

    keys = {s["key"] for s in signals}
    if len(keys) >= 2 and keys & set(ANCHOR_SIGNALS):
        level = HIGH
    elif keys:
        level = MEDIUM
    else:
        level = NORMAL
    score = min(100, sum(SIGNAL_WEIGHTS[k] for k in keys))
    return {"risk_level": level, "risk_score": score, "signals": signals}


def _activity_bounds(records: list, answers: list):
    """返回 `(最近活跃时间, 最早活动时间)`；两处都没有记录时均为 None。"""
    stamps = []
    for r in records:
        t = (parse_ts(r.get("last_learned_at")) or parse_ts(r.get("updated_at"))
             or parse_ts(r.get("created_at")))
        if t:
            stamps.append(t)
    for a in answers:
        t = parse_ts(a.get("answered_at"))
        if t:
            stamps.append(t)
    if not stamps:
        return None, None
    return max(stamps), min(stamps)


def build_at_risk(course_id: int, level: str = "all", now: datetime = None) -> dict:
    """读取课程数据并逐学生计算预警结果（只读，不写库）。

    `level` 只影响返回的学生列表（high / medium / normal / all），`summary` 始终是全班口径。
    """
    now = now or datetime.now()
    th = warning_thresholds()
    kps, kp_source = load_course_kps(course_id)
    kp_ids = {kp["kp_id"] for kp in kps}
    records = sql_db.list_records_by_course(course_id)
    answers = sql_db.list_course_answers_for_analytics(course_id)
    student_ids = class_student_ids(course_id, records, answers)
    labels = student_labels(student_ids)

    rec_by_user, ans_by_user = {}, {}
    for r in records:
        rec_by_user.setdefault(r["user_id"], []).append(r)
    for a in answers:
        ans_by_user.setdefault(a["user_id"], []).append(a)

    total_knowledge = len(kp_ids)
    rows = []
    for uid in student_ids:
        recs = rec_by_user.get(uid, [])
        ans = ans_by_user.get(uid, [])

        # 已掌握集合按当前知识点清单求交：重新抽取换过 kp_id 的旧记录不能虚增进度
        mastered = {r["kp_id"] for r in recs if r.get("status") == "MASTERED"}
        if kp_ids:
            mastered &= kp_ids
        progress = (round(min(1.0, len(mastered) / total_knowledge) * 100, 1)
                    if total_knowledge else None)

        # 正确率只统计已判分记录（待批主观题的对错未知）；正确率与练习信号同一口径
        graded = [a for a in ans if a.get("grade_status") == "GRADED"]
        accuracy = (round(sum(1 for a in graded if a.get("is_correct")) / len(graded) * 100, 1)
                    if graded else None)
        wrong_by_question = Counter(a["question_id"] for a in graded if not a.get("is_correct"))
        repeat_wrong = max(wrong_by_question.values(), default=0)

        last_active, first_activity = _activity_bounds(recs, ans)
        last_active_days = (round((now - last_active).total_seconds() / 86400, 1)
                            if last_active else None)

        membership = sql_db.get_membership(course_id, uid) or {}
        joined = (parse_ts(membership.get("joined_at")) or parse_ts(membership.get("created_at"))
                  or first_activity)
        joined_days = round((now - joined).total_seconds() / 86400, 1) if joined else None

        verdict = score_student(
            progress=progress,
            last_active_days=last_active_days,
            joined_days=joined_days,
            graded_count=len(graded),
            accuracy=accuracy,
            repeat_wrong=repeat_wrong,
            has_activity=bool(recs or ans),
            thresholds=th,
        )
        rows.append({
            "student_id": uid,
            "student_name": labels[uid]["name"],
            "username": labels[uid]["username"],
            "total_knowledge": total_knowledge,
            "mastered_count": len(mastered),
            "progress": progress,
            "graded_count": len(graded),
            "accuracy": accuracy,
            "repeat_wrong": repeat_wrong,
            "last_active_at": last_active.strftime("%Y-%m-%d %H:%M:%S") if last_active else None,
            "last_active_days": last_active_days,
            "joined_days": joined_days,
            **verdict,
        })

    order = {HIGH: 0, MEDIUM: 1, NORMAL: 2}
    rows.sort(key=lambda r: (
        order[r["risk_level"]],
        -r["risk_score"],
        r["progress"] if r["progress"] is not None else 101.0,
        r["student_id"],
    ))
    summary = {
        "high": sum(1 for r in rows if r["risk_level"] == HIGH),
        "medium": sum(1 for r in rows if r["risk_level"] == MEDIUM),
        "normal": sum(1 for r in rows if r["risk_level"] == NORMAL),
    }
    wanted = level if level in VALID_LEVELS else "all"
    students = [r for r in rows if wanted == "all" or r["risk_level"] == wanted]
    return {
        "course_id": course_id,
        "level": wanted,
        "level_labels": LEVEL_LABELS,
        "student_count": len(student_ids),
        "total_knowledge": total_knowledge,
        "kp_source": kp_source,
        "thresholds": th,
        "summary": summary,
        "students": students,
    }
