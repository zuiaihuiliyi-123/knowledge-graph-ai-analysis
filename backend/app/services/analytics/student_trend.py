"""学生学习趋势与个人学习周报（P1：学生学习趋势及个人学习周报）。

只做「读时计算」：取该学生自己的学习记录与已判分作答，按 ISO 周（周一开始）聚合：

- 新增掌握：该周内有学习记录且状态为 MASTERED 的知识点数（同一知识点只归入最新一周）；
- 作答 / 正确 / 正确率：该周内已判分（`GRADE_STATUS='GRADED'`）的作答；
- 活跃天数：该周内有学习标记或作答的不同日期数。

**不编造「学习时长」**：系统没有记录停留时长，就不展示这类指标。
周报里的薄弱知识点复用 `question_recommender.kp_mastery`（与学情分析同一口径），
建议文案由真实数字按规则生成，不调用大模型。
"""
import re
from datetime import date, datetime, timedelta

from ...core.sql_database import sql_db
from ..question_recommender import kp_mastery
from .class_mastery import expand_answers
from .common import load_course_kps, parse_ts

WEEK_PATTERN = re.compile(r"^\d{4}-W\d{2}$")
DEFAULT_WEEKS = 8
MAX_WEEKS = 26


def _week_start(day: date) -> date:
    """所在 ISO 周的周一（date.weekday(): 周一=0）。"""
    return day - timedelta(days=day.weekday())


def _week_label(start: date) -> str:
    iso = start.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def weekly_buckets(learning_rows: list, answer_rows: list, weeks: int = DEFAULT_WEEKS,
                   now: datetime = None) -> list:
    """纯函数：把学习记录与已判分作答按最近 `weeks` 个 ISO 周聚合（旧→新排列）。"""
    now = now or datetime.now()
    this_week = _week_start(now.date())
    starts = [this_week - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]
    buckets = {
        s: {
            "week": _week_label(s),
            "start_date": s.isoformat(),
            "end_date": (s + timedelta(days=6)).isoformat(),
            "new_mastered": 0,
            "answers": 0,
            "correct": 0,
            "accuracy": None,
            "active_days": 0,
            "_days": set(),
        }
        for s in starts
    }

    def bucket_for(ts):
        if ts is None:
            return None
        return buckets.get(_week_start(ts.date()))

    # 同一知识点可能有多条历史状态：按「最近一次学习时间」归周，每个知识点只计一次；
    # 与列表顺序无关（先收集每个 kp 的最新时间，再归周），避免同一知识点被重复计数或落到旧周。
    mastered_latest = {}
    for r in learning_rows or []:
        ts = (parse_ts(r.get("last_learned_at")) or parse_ts(r.get("updated_at"))
              or parse_ts(r.get("created_at")))
        if ts is None:
            continue
        bucket = bucket_for(ts)
        if bucket is not None:
            bucket["_days"].add(ts.date().isoformat())
        if r.get("status") == "MASTERED":
            kp = r.get("kp_id") or f"record-{r.get('record_id')}"
            if kp not in mastered_latest or ts > mastered_latest[kp]:
                mastered_latest[kp] = ts
    for ts in mastered_latest.values():
        bucket = bucket_for(ts)
        if bucket is not None:
            bucket["new_mastered"] += 1

    for a in answer_rows or []:
        ts = parse_ts(a.get("answered_at"))
        bucket = bucket_for(ts)
        if bucket is None:
            continue
        bucket["_days"].add(ts.date().isoformat())
        bucket["answers"] += 1
        if a.get("is_correct"):
            bucket["correct"] += 1

    result = []
    for s in starts:
        b = buckets[s]
        b["active_days"] = len(b.pop("_days"))
        b["accuracy"] = round(b["correct"] / b["answers"] * 100, 1) if b["answers"] else None
        result.append(b)
    return result


def _totals(buckets: list) -> dict:
    answers = sum(b["answers"] for b in buckets)
    correct = sum(b["correct"] for b in buckets)
    return {
        "new_mastered": sum(b["new_mastered"] for b in buckets),
        "answers": answers,
        "correct": correct,
        "accuracy": round(correct / answers * 100, 1) if answers else None,
        "active_days": sum(b["active_days"] for b in buckets),
    }


def _suggestions(buckets: list, totals: dict, weak_kps: list, has_activity: bool) -> list:
    if not has_activity:
        return ["本周暂无学习记录：可以先从老师布置的练习或推荐学习路径开始。"]
    out = []
    if weak_kps:
        names = "、".join(w["name"] for w in weak_kps[:3])
        out.append(f"优先补弱：{names}（掌握度最低的知识点）。")
    if totals["answers"] and totals["accuracy"] is not None and totals["accuracy"] < 60:
        out.append(f"练习正确率 {totals['accuracy']}% 偏低，建议先回顾错题再做一轮。")
    if len(buckets) >= 2:
        last, prev = buckets[-1], buckets[-2]
        if last["active_days"] > prev["active_days"]:
            out.append(f"本周活跃 {last['active_days']} 天，多于上周（{prev['active_days']} 天），保持节奏。")
        elif last["active_days"] < prev["active_days"]:
            out.append(f"本周活跃 {last['active_days']} 天，少于上周（{prev['active_days']} 天），注意保持连续性。")
    if not out:
        out.append("学习节奏稳定，可继续按推荐路径推进新知识点。")
    return out


def build_student_trend(user_id: int, course_id: int = None,
                        weeks: int = DEFAULT_WEEKS, now: datetime = None) -> dict:
    """个人学习趋势（只读本人数据）。`course_id` 为空时聚合本人全部课程。"""
    try:
        weeks = max(1, min(int(weeks or DEFAULT_WEEKS), MAX_WEEKS))
    except (TypeError, ValueError):
        weeks = DEFAULT_WEEKS
    now = now or datetime.now()

    weak_kps = []
    if course_id:
        records = sql_db.list_records_by_user_course(user_id, course_id)
        raw_answers = [a for a in sql_db.list_course_answers_for_analytics(course_id)
                       if a.get("user_id") == user_id]
        graded = [a for a in raw_answers if a.get("grade_status") == "GRADED"]
        expanded = [r for r in expand_answers(raw_answers) if r.get("user_id") == user_id]
        kps, _ = load_course_kps(course_id)
        meta = {k["kp_id"]: k for k in kps}
        scores = kp_mastery(expanded, records, now=now)
        rows = []
        for kp_id, rec in scores.items():
            if rec.get("mastery") is None:
                continue
            info = meta.get(kp_id) or {"name": kp_id, "category": ""}
            rows.append({
                "kp_id": kp_id,
                "name": info.get("name") or kp_id,
                "category": info.get("category") or "",
                "mastery": rec["mastery"],
                "accuracy": rec.get("accuracy"),
                "attempts": rec.get("attempts", 0),
            })
        rows.sort(key=lambda r: (r["mastery"], r["name"]))
        weak_kps = rows[:5]
    else:
        records = sql_db.list_records_by_user(user_id)
        raw_answers = sql_db.list_answer_records(user_id, include_pending=False)
        graded = raw_answers

    buckets = weekly_buckets(records, graded, weeks=weeks, now=now)
    totals = _totals(buckets)
    return {
        "user_id": user_id,
        "course_id": course_id,
        "weeks": weeks,
        "weekly": buckets,
        "totals": totals,
        "weak_kps": weak_kps,
        "suggestions": _suggestions(buckets, totals, weak_kps, bool(records or graded)),
        "note": "趋势按 ISO 周（周一开始）聚合；仅统计本人学习记录与已判分作答，不做时长估算。",
    }


def weekly_report(user_id: int, course_id: int = None, week: str = None,
                  now: datetime = None) -> dict | None:
    """个人学习周报：指定周（缺省为最近一周）的概览 + 与上一周的对比。

    `week` 非法或不在近 8 周内返回 None（由接口层转 4001）。
    """
    if week and not WEEK_PATTERN.match(str(week)):
        return None
    trend = build_student_trend(user_id, course_id, weeks=DEFAULT_WEEKS, now=now)
    buckets = trend["weekly"]
    index = len(buckets) - 1
    if week:
        index = next((i for i, b in enumerate(buckets) if b["week"] == week), -1)
        if index < 0:
            return None
    current = buckets[index]
    prev = buckets[index - 1] if index > 0 else None

    def delta(key, rounding=1):
        if prev is None or current.get(key) is None or prev.get(key) is None:
            return None
        return round(current[key] - prev[key], rounding)

    return {
        "course_id": course_id,
        "week": current["week"],
        "start_date": current["start_date"],
        "end_date": current["end_date"],
        "overview": current,
        "comparison": {
            "previous_week": prev["week"] if prev else None,
            "new_mastered_delta": (current["new_mastered"] - prev["new_mastered"]) if prev else None,
            "answers_delta": (current["answers"] - prev["answers"]) if prev else None,
            "accuracy_delta": delta("accuracy"),
            "active_days_delta": (current["active_days"] - prev["active_days"]) if prev else None,
        },
        "weak_kps": trend["weak_kps"],
        "suggestions": trend["suggestions"],
        "available_weeks": [b["week"] for b in buckets],
        "note": trend["note"],
    }
