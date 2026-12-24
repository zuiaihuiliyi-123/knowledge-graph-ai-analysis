"""班级知识点掌握度：纯计算口径单元测试（不访问数据库、不连 Neo4j）。

锁住四条口径，防止后续改动悄悄漂移：
1. 无证据 → None（不是 0 分），单独归「无数据」；
2. 分档阈值 60 / 80；
3. 两路证据融合 0.5:0.5，只有一路时取该路；
4. 练习正确率按半衰期 14 天时间衰减。
"""
from datetime import datetime, timedelta

from app.core.sql_database import sql_db
from app.services.analytics.class_mastery import (
    LEVEL_AVERAGE,
    LEVEL_GOOD,
    LEVEL_NONE,
    LEVEL_WEAK,
    build_kp_stats,
    expand_answers,
    level_of,
    summarize,
)

NOW = datetime(2026, 12, 24, 12, 0, 0)


def _answer(user_id, question_id, kp_id=None, *, correct=True, score=100, days_ago=0,
            grade_status="GRADED"):
    return {
        "user_id": user_id,
        "question_id": question_id,
        "kp_id": kp_id,
        "is_correct": 1 if correct else 0,
        "score": score,
        "grade_status": grade_status,
        "answered_at": (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S"),
    }


def _kp(kp_id, name="知识点"):
    return {"kp_id": kp_id, "name": name, "category": "概念", "document_id": None}


def test_level_thresholds():
    assert level_of(None) == LEVEL_NONE
    assert level_of(0.0) == LEVEL_WEAK
    assert level_of(59.9) == LEVEL_WEAK
    assert level_of(60.0) == LEVEL_AVERAGE
    assert level_of(79.9) == LEVEL_AVERAGE
    assert level_of(80.0) == LEVEL_GOOD
    assert level_of(100.0) == LEVEL_GOOD


def test_expand_answers_filters_pending_and_expands_multi_kp(monkeypatch):
    """待批主观题不进掌握度；一题多知识点按 all 口径展开，primary 只取主知识点。"""
    monkeypatch.setattr(sql_db, "get_question_kps_map", lambda ids: {7: ["kp_a", "kp_b"]})
    rows = [
        _answer(1, 7, "kp_a", correct=True),
        _answer(1, 7, "kp_a", correct=True),                      # 重复题：两条都应展开
        _answer(1, 8, "kp_c", grade_status="PENDING", score=0),   # 待批：必须被过滤
        _answer(1, 9, None, correct=True),                        # 关联表无记录且无主知识点 → 丢弃
    ]
    all_mode = expand_answers(rows, attribution_mode="all")
    assert [(r["question_id"], r["kp_id"]) for r in all_mode] == [
        (7, "kp_a"), (7, "kp_b"), (7, "kp_a"), (7, "kp_b"),
    ]
    primary_mode = expand_answers(rows, attribution_mode="primary")
    assert [(r["question_id"], r["kp_id"]) for r in primary_mode] == [(7, "kp_a"), (7, "kp_a")]


def test_kp_stats_no_evidence_is_none_not_zero():
    """没有任何学习/作答证据的知识点：mastery=None、档位=无数据，不能被当成 0 分薄弱。"""
    kps = [_kp("kp_a", "有证据"), _kp("kp_b", "无证据")]
    records = [{"user_id": 1, "kp_id": "kp_a", "status": "MASTERED"}]
    items = build_kp_stats(kps, [1, 2], records, [], now=NOW)

    by_id = {it["kp_id"]: it for it in items}
    assert by_id["kp_a"]["mastery"] == 100.0
    assert by_id["kp_a"]["level"] == LEVEL_GOOD
    assert by_id["kp_a"]["mastered_count"] == 1
    assert by_id["kp_a"]["untouched_count"] == 1
    assert by_id["kp_b"]["mastery"] is None
    assert by_id["kp_b"]["level"] == LEVEL_NONE
    assert by_id["kp_b"]["untouched_count"] == 2
    assert by_id["kp_b"]["evidence_count"] == 0
    # 无数据的排最后（有证据的在前，便于教师先看薄弱）
    assert [it["kp_id"] for it in items] == ["kp_a", "kp_b"]


def test_kp_stats_fusion_and_precedence():
    """两路证据 0.5:0.5 融合；只有练习或只有自评时取可用的一路；学生等权平均。"""
    kps = [_kp("kp_a", "融合"), _kp("kp_b", "仅练习"), _kp("kp_c", "仅自评")]
    records = [
        {"user_id": 1, "kp_id": "kp_a", "status": "MASTERED"},   # 自评 1.0
        {"user_id": 2, "kp_id": "kp_c", "status": "LEARNING"},   # 自评 0.5
    ]
    answers = [
        # u1 在 kp_a：1 对 1 错（都在今天）→ 正确率 50%，与自评 100 融合 → 75
        _answer(1, 1, "kp_a", correct=True),
        _answer(1, 2, "kp_a", correct=False, score=0),
        # u1 在 kp_b：仅练习，1 对 1 错 → 50
        _answer(1, 3, "kp_b", correct=True),
        _answer(1, 4, "kp_b", correct=False, score=0),
    ]
    items = build_kp_stats(kps, [1, 2], records, answers, now=NOW)
    by_id = {it["kp_id"]: it for it in items}
    assert by_id["kp_a"]["mastery"] == 75.0
    assert by_id["kp_a"]["self_mastery"] == 100.0
    assert by_id["kp_a"]["exercise_accuracy"] == 50.0
    assert by_id["kp_a"]["level"] == LEVEL_AVERAGE
    assert by_id["kp_b"]["mastery"] == 50.0
    assert by_id["kp_b"]["level"] == LEVEL_WEAK
    assert by_id["kp_c"]["mastery"] == 50.0          # 只有自评 0.5 → 50 分
    assert by_id["kp_c"]["exercise_accuracy"] is None
    assert by_id["kp_c"]["self_mastery"] == 50.0


def test_kp_stats_time_decay_14_days():
    """14 天前的作答权重减半：久远答对（权重 0.5）不如最近答错（权重 1.0）影响大。"""
    kps = [_kp("kp_a")]
    answers = [
        _answer(1, 1, "kp_a", correct=True, days_ago=14),   # 权重 0.5
        _answer(1, 2, "kp_a", correct=False, score=0),      # 权重 1.0
    ]
    items = build_kp_stats(kps, [1], [], answers, now=NOW)
    assert items[0]["exercise_accuracy"] == 33.3          # 0.5 / 1.5 = 33.3%
    assert items[0]["mastery"] == 33.3
    assert items[0]["level"] == LEVEL_WEAK


def test_summarize_distribution():
    items = [
        {"mastery": None, "level": LEVEL_NONE},
        {"mastery": 10.0, "level": LEVEL_WEAK},
        {"mastery": 59.0, "level": LEVEL_WEAK},
        {"mastery": 60.0, "level": LEVEL_AVERAGE},
        {"mastery": 80.0, "level": LEVEL_GOOD},
        {"mastery": 100.0, "level": LEVEL_GOOD},
    ]
    s = summarize(items, student_count=4)
    assert s["total_knowledge"] == 6
    assert s["student_count"] == 4
    assert s["avg_mastery"] == 61.8
    assert s["weak_count"] == 2
    assert s["no_data_count"] == 1
    assert [b["count"] for b in s["distribution"]] == [1, 0, 1, 1, 2]

    empty = summarize([], 0)
    assert empty["avg_mastery"] is None
    assert empty["no_data_count"] == 0
    assert [b["count"] for b in empty["distribution"]] == [0, 0, 0, 0, 0]
