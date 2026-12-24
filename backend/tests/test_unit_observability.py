"""观测模块单元测试：异常/慢请求环形缓冲、日志尾部读取与防穿越、JSON 日志、指标分位。"""
import json
import logging

from app.core import metrics, observability


def test_error_and_slow_request_buffers():
    observability.record_error("GET", "/api/v1/unit-test-error", 500, 12.5, error="boom")
    observability.record_slow_request("POST", "/api/v1/unit-test-slow", 200, 2500.0)

    errors = observability.recent_errors(10)
    assert errors[0]["path"] == "/api/v1/unit-test-error"
    assert errors[0]["status_code"] == 500 and errors[0]["error"] == "boom"
    assert errors[0]["duration_ms"] == 12.5

    slows = observability.recent_slow_requests(10)
    assert slows[0]["path"] == "/api/v1/unit-test-slow"
    assert slows[0]["duration_ms"] == 2500.0


def test_read_log_tail_and_path_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(observability.settings, "LOG_DIR", str(tmp_path))
    monkeypatch.setattr(observability.settings, "LOG_FILE", "app.log")
    log_file = tmp_path / "app.log"
    log_file.write_text("\n".join(f"line{i}" for i in range(1, 21)), encoding="utf-8")

    files = observability.list_log_files()
    assert files and files[0]["name"] == "app.log" and files[0]["bytes"] > 0

    tail = observability.read_log_tail("app.log", 5)
    assert tail["ok"] and tail["lines"] == ["line16", "line17", "line18", "line19", "line20"]

    # 空文件名视为「默认日志文件」（与接口不传 name 一致）
    default_tail = observability.read_log_tail("", 3)
    assert default_tail["ok"] and default_tail["file"] == "app.log"

    # 目录穿越 / 绝对路径 / 子目录：一律拒绝，不抛出异常
    for bad in ("../secret.log", "..\\secret.log", "sub/app.log", "/etc/passwd"):
        r = observability.read_log_tail(bad, 5)
        assert r["ok"] is False and r["lines"] == []
    missing = observability.read_log_tail("nope.log", 5)
    assert missing["ok"] is False


def test_json_formatter_and_diagnostics():
    formatter = observability.JsonFormatter()
    record = logging.LogRecord("app.test", logging.WARNING, __file__, 1, "hello %s", ("world",), None)
    payload = json.loads(formatter.format(record))
    assert payload["message"] == "hello world"
    assert payload["level"] == "WARNING"
    assert payload["logger"] == "app.test"
    assert "request_id" in payload and "ts" in payload

    diag = observability.diagnostics()
    for key in ("log", "slow_request_ms", "slow_query_ms", "recent_errors", "slow_requests", "metrics"):
        assert key in diag
    assert "files" in diag["log"] and "level" in diag["log"]


def test_metrics_percentiles_and_labels():
    # 分位算法本身（纯函数，精确断言）
    from app.core.metrics import _percentile
    assert _percentile([], 50) == 0.0
    assert _percentile([10.0], 95) == 10.0
    vals = [10.0, 20.0, 30.0, 40.0, 100.0]
    assert _percentile(vals, 50) == 30.0
    assert 10.0 <= _percentile(vals, 95) <= 100.0
    assert _percentile(vals, 100) == 100.0

    for value in vals:
        metrics.record_request("/api/v1/unit-test-pct", 200, value)
    # 全套测试里其它路径的请求量可能更高/路径桶可能落到 __other__：只断言全局样本与单调关系
    snap = metrics.snapshot(top_paths=200)
    req = snap["requests"]
    assert req["samples"] >= 5
    assert 0.0 <= req["p50_ms"] <= req["p95_ms"] <= req["p99_ms"]
    assert "latency_note" in snap
    assert all("p95_ms" in p for p in snap["top_paths"])
