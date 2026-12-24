"""运行日志、异常与慢请求观测（P1：系统运行日志、异常监控与健康检查）。

三件事集中在本模块，避免散落在中间件与各处 service 里：

1. **日志**：`configure_logging()` 统一配置控制台 + 可选轮转文件
   （`LOG_TO_FILE` / `LOG_DIR` / `LOG_FILE` / `LOG_MAX_BYTES` / `LOG_BACKUP_COUNT`），
   `LOG_JSON=1` 时输出单行 JSON（便于容器/日志采集）；每条日志带 `request_id`；
2. **异常与慢请求**：进程内有界环形缓冲（各 200 条），只存最近发生的事实，
   重启归零——与 `core/metrics.py` 同一边界：**不写库、不落盘**；
3. **日志读取**：`list_log_files()` / `read_log_tail()` 只读取 `LOG_DIR` 内的
   日志文件，文件名必须是纯文件名（防目录穿越），供管理端诊断接口使用。
"""
import json
import logging
import os
import threading
import uuid
from collections import deque
from contextvars import ContextVar
from datetime import datetime
from logging.handlers import RotatingFileHandler

from . import metrics
from .config import settings

_request_id: ContextVar[str] = ContextVar("request_id", default="-")
_lock = threading.Lock()
_recent_errors: deque = deque(maxlen=200)
_slow_requests: deque = deque(maxlen=200)
_configured = False

_CONSOLE_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_MAX_TAIL_BYTES = 512 * 1024  # 读取日志尾部最多 512KB，避免大文件读入内存


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------- 请求 ID（中间件写入，日志与错误记录都带上） ----------


def new_request_id() -> str:
    rid = uuid.uuid4().hex[:16]
    _request_id.set(rid)
    return rid


def reset_request_id(token) -> None:
    try:
        _request_id.reset(token)
    except ValueError:
        _request_id.set("-")


def clear_request_id() -> None:
    """中间件结束时清理，避免线程复用把上一个请求的 id 带给下一个请求。"""
    _request_id.set("-")


def current_request_id() -> str:
    return _request_id.get()


# ---------- 日志配置 ----------


class JsonFormatter(logging.Formatter):
    """单行 JSON 日志：ts / level / logger / message / request_id / exc。"""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": _request_id.get(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class RequestIdFilter(logging.Filter):
    """把当前请求 id 注入日志记录（非 JSON 格式下由格式串展示）。"""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


def configure_logging() -> logging.Logger:
    """配置根日志（幂等）：控制台 + 可选轮转文件。返回应用 logger。"""
    global _configured
    root = logging.getLogger()
    root.setLevel(getattr(logging, settings.LOG_LEVEL, logging.INFO))
    if _configured:
        return logging.getLogger("app")
    formatter = (JsonFormatter() if settings.LOG_JSON
                 else logging.Formatter(_CONSOLE_FORMAT + " [rid=%(request_id)s]"))
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(RequestIdFilter())
    root.addHandler(console)
    if settings.LOG_TO_FILE:
        try:
            os.makedirs(settings.LOG_DIR, exist_ok=True)
            file_handler = RotatingFileHandler(
                os.path.join(settings.LOG_DIR, settings.LOG_FILE),
                maxBytes=settings.LOG_MAX_BYTES,
                backupCount=settings.LOG_BACKUP_COUNT,
                encoding="utf-8",
            )
            file_handler.setFormatter(formatter)
            file_handler.addFilter(RequestIdFilter())
            root.addHandler(file_handler)
        except OSError as exc:  # 日志文件不可写不应阻止服务启动
            root.warning("日志文件初始化失败（仅输出到控制台）：%s", exc)
    _configured = True
    return logging.getLogger("app")


# ---------- 异常 / 慢请求环形缓冲 ----------


def record_error(method: str, path: str, status_code: int, duration_ms: float,
                 error: str = None) -> None:
    """记录一次 5xx / 未捕获异常（方法、模板路径、状态码、耗时、摘要）。"""
    item = {
        "ts": _now_str(),
        "request_id": _request_id.get(),
        "method": method,
        "path": path,
        "status_code": status_code,
        "duration_ms": round(float(duration_ms), 1),
        "error": (str(error)[:500] if error else None),
    }
    with _lock:
        _recent_errors.append(item)


def record_slow_request(method: str, path: str, status_code: int, duration_ms: float) -> None:
    item = {
        "ts": _now_str(),
        "request_id": _request_id.get(),
        "method": method,
        "path": path,
        "status_code": status_code,
        "duration_ms": round(float(duration_ms), 1),
    }
    with _lock:
        _slow_requests.append(item)


def recent_errors(limit: int = 30) -> list:
    with _lock:
        return list(_recent_errors)[-max(1, limit):][::-1]


def recent_slow_requests(limit: int = 20) -> list:
    with _lock:
        return list(_slow_requests)[-max(1, limit):][::-1]


# ---------- 日志文件读取（管理端诊断） ----------


def _safe_log_name(name: str) -> str:
    """只允许 LOG_DIR 下的纯文件名（拒绝路径分隔符与 ..）。"""
    name = (name or settings.LOG_FILE).strip()
    if not name or os.path.basename(name) != name or name in (".", ".."):
        raise ValueError("非法日志文件名")
    return name


def list_log_files() -> list:
    """LOG_DIR 下的日志文件（按修改时间倒序）；目录不存在返回空。"""
    directory = settings.LOG_DIR
    if not os.path.isdir(directory):
        return []
    items = []
    for name in os.listdir(directory):
        if not (name.endswith(".log") or ".log." in name):
            continue
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        stat = os.stat(path)
        items.append({
            "name": name,
            "bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
        })
    items.sort(key=lambda i: i["modified_at"], reverse=True)
    return items


def read_log_tail(name: str = None, lines: int = 100) -> dict:
    """读取日志文件末尾 N 行（最多读尾部 512KB）；文件不存在/名非法返回错误信息。"""
    try:
        filename = _safe_log_name(name)
    except ValueError as exc:
        return {"ok": False, "message": str(exc), "file": None, "lines": []}
    path = os.path.join(settings.LOG_DIR, filename)
    if not os.path.isfile(path):
        return {"ok": False, "message": f"日志文件不存在：{filename}", "file": filename, "lines": []}
    n = max(1, min(int(lines or 100), 1000))
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        truncated = size > _MAX_TAIL_BYTES
        if truncated:
            fh.seek(size - _MAX_TAIL_BYTES)
        data = fh.read().decode("utf-8", errors="replace")
    all_lines = data.splitlines()
    if truncated and all_lines:
        all_lines = all_lines[1:]          # 首行可能被截断，丢弃
    return {"ok": True, "file": filename, "total_bytes": size, "truncated": truncated,
            "lines": all_lines[-n:]}


def diagnostics() -> dict:
    """管理端诊断数据：日志配置、最近异常、慢请求与当前运行指标（均为真实记录）。"""
    return {
        "log": {
            "to_file": bool(settings.LOG_TO_FILE),
            "dir": settings.LOG_DIR,
            "file": settings.LOG_FILE,
            "json": bool(settings.LOG_JSON),
            "level": settings.LOG_LEVEL,
            "files": list_log_files(),
        },
        "slow_request_ms": settings.SLOW_REQUEST_MS,
        "slow_query_ms": settings.SLOW_QUERY_MS,
        "recent_errors": recent_errors(30),
        "slow_requests": recent_slow_requests(20),
        "metrics": metrics.snapshot(),
    }
