"""教师端「班级知识点掌握度分析」：按知识点聚合全班学生的掌握情况。

口径（**复用推荐器同一套公式** `question_recommender.kp_mastery`，不另造第二套
「掌握度」，否则同一学生在推荐和学情页会看到两个不同的分数）：

- 自评：`t_learning_record.status`，MASTERED=1 / LEARNING=0.5，无记录不参与；
- 练习：只取已判分（`grade_status='GRADED'`）且未退回订正的作答；一题多知识点
  按关联表展开（`KP_ATTRIBUTION_MODE=all` 全计入，`primary` 只取主知识点）；
  时间衰减半衰期 14 天，主观题按 `score/100` 计分；
- 单个学生单个知识点：两路都有 → 0.5·练习 + 0.5·自评；只有一路取该路；两路都无
  → **无数据（None），绝不填 0**——「还没学」不能显示成「掌握度 0 分 / 薄弱」；
- 班级知识点掌握度 = 有证据学生的均值（每个学生等权）；无证据 → None；
- 分档：≥80 良好 / 60–80 一般 / <60 薄弱 / None 无数据。
"""
from datetime import datetime

from ...core.sql_database import sql_db
from ..question_recommender import KP_ATTRIBUTION_MODE, kp_mastery
from .common import class_student_ids, load_course_kps

WEAK_BELOW = 60.0
GOOD_FROM = 80.0
LEVEL_WEAK = "薄弱"
LEVEL_AVERAGE = "一般"
LEVEL_GOOD = "良好"
LEVEL_NONE = "无数据"

# 班级掌握度分布桶（与教学监测页学习进度分布同一套 20% 一档）
DISTRIBUTION_BINS = (
    ("0–20%", 0.0, 20.0),
    ("20–40%", 20.0, 40.0),
    ("40–60%", 40.0, 60.0),
    ("60–80%", 60.0, 80.0),
    ("80–100%", 80.0, 100.01),
)


def level_of(mastery) -> str:
    """掌握度分档；None 表示无证据，单独成档而不是归入薄弱。"""
    if mastery is None:
        return LEVEL_NONE
    if mastery < WEAK_BELOW:
        return LEVEL_WEAK
    if mastery < GOOD_FROM:
        return LEVEL_AVERAGE
    return LEVEL_GOOD


def expand_answers(answer_rows, attribution_mode: str = None) -> list:
    """把作答展开为「作答 × 归属知识点」的行，供 `kp_mastery` 使用。

    - 只保留已判分记录（待批主观题对错未知，不计入练习信号）；
    - 知识点优先取 `t_question_kp` 关联表（多知识点按 all / primary 口径展开），
      关联表为空时退回作答上的主知识点（含试卷快照口径，见
      `PracticeMixin.list_course_answers_for_analytics`）。
    """
    mode = KP_ATTRIBUTION_MODE if attribution_mode is None else attribution_mode
    graded = [r for r in answer_rows if r.get("grade_status") == "GRADED"]
    qids = sorted({r["question_id"] for r in graded if r.get("question_id") is not None})
    kps_map = sql_db.get_question_kps_map(qids) if qids else {}
    out = []
    for r in graded:
        kp_ids = kps_map.get(r["question_id"]) or ([r["kp_id"]] if r.get("kp_id") else [])
        if mode == "primary":
            kp_ids = kp_ids[:1]
        for kp_id in kp_ids:
            row = dict(r)
            row["kp_id"] = kp_id
            out.append(row)
    return out


def build_kp_stats(kps: list, student_ids: list, learning_rows: list,
                   expanded_answers: list, now: datetime = None) -> list:
    """纯计算：每个知识点一条统计（不访问数据库，便于单测）。

    入参：
    - `kps`：`[{kp_id, name, category, document_id}]`；
    - `student_ids`：本班学生；
    - `learning_rows`：`t_learning_record` 行（自评）；
    - `expanded_answers`：已按知识点展开的**已判分**作答（`expand_answers` 的产物）。
    """
    now = now or datetime.now()
    student_set = set(student_ids)
    records_by_user = {}
    for r in learning_rows or []:
        if r.get("user_id") in student_set:
            records_by_user.setdefault(r["user_id"], []).append(r)
    answers_by_user = {}
    for r in expanded_answers or []:
        if r.get("user_id") in student_set:
            answers_by_user.setdefault(r["user_id"], []).append(r)

    # 每个学生一份掌握度：直接复用推荐器的 kp_mastery（同一公式，避免两处漂移）
    per_student = {
        uid: kp_mastery(answers_by_user.get(uid, []), records_by_user.get(uid, []), now=now)
        for uid in student_ids
    }

    # 自评状态按 (kp_id, user_id) 记录：同一学生同一知识点只有一条（UNIQUE 约束）
    status_by_kp = {}
    for uid, rows in records_by_user.items():
        for r in rows:
            kp_id = r.get("kp_id")
            if kp_id:
                status_by_kp.setdefault(kp_id, {})[uid] = r.get("status")

    total_students = len(student_ids)
    items = []
    for kp in kps:
        kp_id = kp["kp_id"]
        mastery_vals, acc_vals, manual_vals = [], [], []
        for uid in student_ids:
            rec = per_student[uid].get(kp_id)
            if not rec:
                continue
            if rec.get("mastery") is not None:
                mastery_vals.append(rec["mastery"])
            if rec.get("accuracy") is not None:
                acc_vals.append(rec["accuracy"])
            if rec.get("manual") is not None:
                manual_vals.append(rec["manual"] * 100)
        statuses = status_by_kp.get(kp_id, {})
        mastered = sum(1 for s in statuses.values() if s == "MASTERED")
        learning = sum(1 for s in statuses.values() if s == "LEARNING")
        mastery = round(sum(mastery_vals) / len(mastery_vals), 1) if mastery_vals else None
        items.append({
            "kp_id": kp_id,
            "name": kp.get("name") or kp_id,
            "category": kp.get("category") or "",
            "document_id": kp.get("document_id"),
            "mastered_count": mastered,
            "learning_count": learning,
            # 无学习记录的学生数（有记录但状态为其它值的学生不计入，语义写明避免误解）
            "untouched_count": max(0, total_students - len(statuses)),
            "self_mastery": round(sum(manual_vals) / len(manual_vals), 1) if manual_vals else None,
            "exercise_accuracy": round(sum(acc_vals) / len(acc_vals), 1) if acc_vals else None,
            "mastery": mastery,
            "level": level_of(mastery),
            "evidence_count": len(mastery_vals),
        })

    # 有数据的按掌握度升序（薄弱的排最前），无数据的排最后
    items.sort(key=lambda it: (
        it["mastery"] is None,
        it["mastery"] if it["mastery"] is not None else 0.0,
        it["name"],
        it["kp_id"],
    ))
    return items


def summarize(items: list, student_count: int) -> dict:
    """汇总信息：平均掌握度 / 薄弱数 / 无数据数 / 分布桶。无证据的统计一律 None。"""
    vals = [it["mastery"] for it in items if it["mastery"] is not None]
    distribution = [
        {"label": label, "count": sum(1 for v in vals if low <= v < high)}
        for label, low, high in DISTRIBUTION_BINS
    ]
    return {
        "total_knowledge": len(items),
        "student_count": student_count,
        "avg_mastery": round(sum(vals) / len(vals), 1) if vals else None,
        "weak_count": sum(1 for it in items if it["level"] == LEVEL_WEAK),
        "no_data_count": len(items) - len(vals),
        "distribution": distribution,
    }


def class_mastery(course_id: int, document_id=None, now: datetime = None) -> dict:
    """读取课程数据并计算班级知识点掌握度（只读，不写库）。"""
    kps, kp_source = load_course_kps(course_id, document_id)
    records = sql_db.list_records_by_course(course_id)
    raw_answers = sql_db.list_course_answers_for_analytics(course_id)
    student_ids = class_student_ids(course_id, records, raw_answers)

    expanded = expand_answers(raw_answers)
    items = build_kp_stats(kps, student_ids, records, expanded, now=now)
    summary = summarize(items, len(student_ids))

    # 薄弱知识点 Top5（仅有证据的；无数据的不进榜，避免把「没教过」当成「薄弱」）
    weak_top = [
        {"kp_id": it["kp_id"], "name": it["name"], "mastery": it["mastery"], "level": it["level"]}
        for it in items if it["mastery"] is not None
    ][:5]

    return {
        "course_id": course_id,
        "document_id": document_id,
        "kp_source": kp_source,
        **summary,
        "weak_top": weak_top,
        "items": items,
    }
