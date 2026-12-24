"""学生趋势与周报：ISO 周聚合口径单元测试（纯函数，不访问数据库）。"""
from datetime import datetime, timedelta

from app.services.analytics.student_trend import _week_label, _week_start, weekly_buckets

NOW = datetime(2026, 12, 24, 12, 0, 0)   # 周四


def _ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def test_week_buckets_aggregate_and_dedupe():
    this_monday = _week_start(NOW.date())
    last_monday = this_monday - timedelta(days=7)

    learning = [
        # 同一知识点两条历史记录：只按最新时间归入本周一次
        {"kp_id": "kp1", "status": "MASTERED",
         "last_learned_at": _ts(this_monday + timedelta(days=1))},
        {"kp_id": "kp1", "status": "MASTERED",
         "last_learned_at": _ts(last_monday + timedelta(days=2))},
        {"kp_id": "kp2", "status": "LEARNING",
         "last_learned_at": _ts(this_monday + timedelta(days=2))},
    ]
    answers = [
        {"is_correct": True, "answered_at": _ts(this_monday + timedelta(days=1))},
        {"is_correct": False, "answered_at": _ts(this_monday + timedelta(days=3))},
        {"is_correct": True, "answered_at": _ts(last_monday + timedelta(days=1))},
        # 窗口之外的旧作答：不计入任何桶
        {"is_correct": True, "answered_at": _ts(this_monday - timedelta(days=400))},
    ]

    buckets = weekly_buckets(learning, answers, weeks=4, now=NOW)
    assert len(buckets) == 4
    assert buckets[-1]["week"] == _week_label(this_monday)
    assert buckets[-2]["week"] == _week_label(last_monday)

    current, prev = buckets[-1], buckets[-2]
    assert current["new_mastered"] == 1
    assert (current["answers"], current["correct"], current["accuracy"]) == (2, 1, 50.0)
    assert current["active_days"] == 3          # 本周周二（学习+作答）/ 周三（学习）/ 周四（作答）

    assert prev["new_mastered"] == 0            # kp1 已归入最新一周
    assert (prev["answers"], prev["correct"], prev["accuracy"]) == (1, 1, 100.0)
    assert prev["active_days"] == 2             # 学习标记一天 + 作答一天

    oldest = buckets[0]
    assert oldest["answers"] == 0 and oldest["accuracy"] is None and oldest["new_mastered"] == 0


def test_week_buckets_empty():
    buckets = weekly_buckets([], [], weeks=3, now=NOW)
    assert len(buckets) == 3
    assert all(b["answers"] == 0 and b["accuracy"] is None and b["new_mastered"] == 0
               and b["active_days"] == 0 for b in buckets)
    # 桶按旧→新排列，日期首尾相接（每周 7 天）
    for earlier, later in zip(buckets, buckets[1:]):
        assert later["start_date"] > earlier["end_date"]
