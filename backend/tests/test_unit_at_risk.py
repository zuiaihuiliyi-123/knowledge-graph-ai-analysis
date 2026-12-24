"""学习困难预警：规则与分级单元测试（纯函数，不访问数据库）。

锁住五点：
1. 五条信号各自触发条件与证据文案（含数值）；
2. 边界是严格不等：进度 25% 不算低、不活跃 7 天不算久、正确率 50% 不算低；
3. 「无数据」信号不触发（进度/活跃/加入天数为 None 时不能把学生判成困难）；
4. 高风险 = 命中锚点信号之一且总命中 >= 2；否则命中 1 条为中风险；
5. 阈值可由入参覆盖（对应环境变量）。
"""
from app.services.analytics.at_risk import (
    HIGH,
    MEDIUM,
    NORMAL,
    SIGNAL_WEIGHTS,
    score_student,
    warning_thresholds,
)

DEFAULTS = {
    "low_progress": 25.0,
    "inactive_days": 7.0,
    "not_started_days": 3.0,
    "min_answers": 5,
    "low_accuracy": 50.0,
    "repeat_wrong": 2,
}


def _score(**kw):
    base = {
        "progress": 100.0,
        "last_active_days": 0.0,
        "joined_days": 30.0,
        "graded_count": 0,
        "accuracy": None,
        "repeat_wrong": 0,
        "has_activity": True,
        "thresholds": DEFAULTS,
    }
    base.update(kw)
    return score_student(**base)


def _keys(verdict):
    return [s["key"] for s in verdict["signals"]]


def test_default_thresholds_match_settings():
    th = warning_thresholds()
    assert th["low_progress"] == 25.0
    assert th["inactive_days"] == 7.0
    assert th["not_started_days"] == 3.0
    assert th["min_answers"] == 5
    assert th["low_accuracy"] == 50.0
    assert th["repeat_wrong"] == 2


def test_no_signal_is_normal():
    verdict = _score()
    assert verdict["risk_level"] == NORMAL
    assert verdict["risk_score"] == 0
    assert verdict["signals"] == []


def test_single_signal_is_medium_with_weight():
    verdict = _score(progress=10.0)
    assert verdict["risk_level"] == MEDIUM
    assert _keys(verdict) == ["low_progress"]
    assert verdict["risk_score"] == SIGNAL_WEIGHTS["low_progress"]
    assert "10.0%" in verdict["signals"][0]["detail"]
    assert "25%" in verdict["signals"][0]["detail"]


def test_two_anchor_signals_is_high():
    verdict = _score(progress=0.0, last_active_days=10.0)
    assert verdict["risk_level"] == HIGH
    assert set(_keys(verdict)) == {"low_progress", "inactive"}
    assert verdict["risk_score"] == SIGNAL_WEIGHTS["low_progress"] + SIGNAL_WEIGHTS["inactive"]
    details = {s["key"]: s["detail"] for s in verdict["signals"]}
    assert "10" in details["inactive"] and "7" in details["inactive"]


def test_never_started_is_anchor():
    alone = _score(has_activity=False, joined_days=5.0)
    assert alone["risk_level"] == MEDIUM
    assert _keys(alone) == ["never_started"]
    # 零活动 + 知识点存在（进度 0%）→ 进度低 + 从未开始 → 高风险
    both = _score(has_activity=False, joined_days=5.0, progress=0.0, last_active_days=None)
    assert both["risk_level"] == HIGH
    assert set(_keys(both)) == {"never_started", "low_progress"}


def test_non_anchor_signals_alone_are_medium():
    verdict = _score(progress=100.0, graded_count=5, accuracy=40.0)
    assert verdict["risk_level"] == MEDIUM
    assert _keys(verdict) == ["low_accuracy"]
    assert verdict["risk_score"] == SIGNAL_WEIGHTS["low_accuracy"]

    repeat = _score(progress=100.0, graded_count=5, accuracy=0.0, repeat_wrong=2)
    assert repeat["risk_level"] == MEDIUM
    assert _keys(repeat) == ["low_accuracy", "repeat_wrong"]
    assert repeat["risk_score"] == (
        SIGNAL_WEIGHTS["low_accuracy"] + SIGNAL_WEIGHTS["repeat_wrong"]
    )


def test_boundaries_are_strict():
    assert _score(progress=25.0)["signals"] == []          # 恰好 25% 不触发
    assert _score(last_active_days=7.0)["signals"] == []   # 恰好 7 天不触发
    assert _score(graded_count=4, accuracy=0.0)["signals"] == []         # 不足 5 题不评正确率
    assert _score(graded_count=5, accuracy=50.0)["signals"] == []        # 恰好 50% 不触发
    assert _score(repeat_wrong=1)["signals"] == []                       # 错 1 次不算反复错
    # 「从未开始」用 >=：加入满 3 天且零活动才触发，2.9 天不触发
    assert _score(joined_days=2.9, has_activity=False)["signals"] == []
    assert _keys(_score(joined_days=3.0, has_activity=False)) == ["never_started"]


def test_missing_evidence_never_triggers():
    """进度/活跃/加入时间未知时不得凭空判困难（例如课程还没知识点 → progress=None）。"""
    verdict = _score(progress=None, last_active_days=None, joined_days=None, has_activity=False)
    assert verdict["risk_level"] == NORMAL
    assert verdict["signals"] == []


def test_thresholds_can_be_overridden():
    strict = dict(DEFAULTS, low_progress=50.0, inactive_days=3.0, min_answers=2,
                  low_accuracy=80.0, repeat_wrong=3)
    verdict = _score(progress=40.0, last_active_days=4.0, graded_count=2, accuracy=70.0,
                     repeat_wrong=3, thresholds=strict)
    assert set(_keys(verdict)) == {"low_progress", "inactive", "low_accuracy", "repeat_wrong"}
    assert verdict["risk_level"] == HIGH
    assert verdict["risk_score"] == 100                   # 封顶 100


def test_risk_score_caps_at_100():
    verdict = _score(progress=0.0, last_active_days=30.0, graded_count=10, accuracy=0.0,
                     repeat_wrong=5)
    assert verdict["risk_level"] == HIGH
    assert verdict["risk_score"] == 100
