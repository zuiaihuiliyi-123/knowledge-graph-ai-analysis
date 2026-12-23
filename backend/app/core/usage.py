"""AI 用量记账：用 ContextVar 携带请求级 user/course/tenant，调用点只读 response.usage。

默认只记录；配置 token/请求频率上限后在调用前强制拦截。
写账失败只告警，但限额查询失败必须拒绝新调用，避免失控。
QAService 等是模块级单例，请求级信息绝不能挂在实例上。
"""
from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from .config import settings

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UsageContext:
    operation: str
    user_id: int | None = None
    course_id: int | None = None
    document_id: int | None = None
    tenant_id: int | None = None
    source: str = "script"


_ctx: contextvars.ContextVar[UsageContext | None] = contextvars.ContextVar(
    "ai_usage_ctx", default=None)


def _lookup_tenant(user_id, course_id):
    if course_id is not None or user_id is not None:
        try:
            from ..db.database import sql_db
            if course_id is not None:
                course = sql_db.get_course(course_id)
                if course and course.get("tenant_id") is not None:
                    return course["tenant_id"]
            if user_id is not None:
                user = sql_db.get_user_by_id(user_id)
                if user:
                    return user.get("tenant_id")
        except Exception as exc:
            if _limit("AI_TENANT_DAILY_TOKEN_LIMIT") or _limit("AI_TENANT_REQUESTS_PER_MINUTE"):
                raise RuntimeError("AI 用量控制不可用，请稍后重试") from exc
            _logger.warning("AI 用量租户归属查询失败（不影响业务）", exc_info=True)
    return None


@contextmanager
def track_usage(operation: str, *, user_id=None, course_id=None,
                document_id=None, tenant_id=None, source="api"):
    """在端点/后台任务外层绑定记账上下文；内层调用自动携带。"""
    if tenant_id is None:
        tenant_id = _lookup_tenant(user_id, course_id)
    usage_ctx = UsageContext(
        operation=operation, user_id=user_id, course_id=course_id,
        document_id=document_id, tenant_id=tenant_id, source=source,
    )
    token = _ctx.set(usage_ctx)
    try:
        yield usage_ctx
    finally:
        _ctx.reset(token)


def current_usage() -> UsageContext | None:
    return _ctx.get()


class UsageLimitExceeded(RuntimeError):
    """请求尚未发给供应商，因当前作用域预算不足而被拒绝。"""

    _LABELS = {"global": "平台", "tenant": "租户", "course": "课程", "user": "用户"}

    def __init__(self, scope: str, limit: int, used: int, requested: int,
                 *, window: str = "day"):
        self.scope = scope
        self.limit = int(limit)
        self.used = int(used)
        self.requested = int(requested)
        self.window = window
        unit = "token" if window == "day" else "次请求"
        period = "今日" if window == "day" else "本分钟"
        super().__init__(
            f"{self._LABELS[scope]}{period} AI 用量已达上限"
            f"（{used}/{limit} {unit}），请稍后再试或联系管理员调整额度"
        )


def _usage_since(scope: str, scope_id, since: str) -> dict:
    from ..db.database import sql_db
    return sql_db.usage_since(scope, scope_id, since)


def _limit(name: str) -> int:
    try:
        return max(0, int(getattr(settings, name, 0) or 0))
    except (TypeError, ValueError):
        return 0


def _check_scope(scope: str, scope_id, token_name: str, request_name: str,
                 estimated_tokens: int, now: datetime) -> None:
    token_limit = _limit(token_name)
    request_limit = _limit(request_name)
    if not token_limit and not request_limit:
        return
    try:
        if token_limit:
            day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            used = _usage_since(scope, scope_id, day_start.strftime("%Y-%m-%d %H:%M:%S"))
            if int(used["tokens"]) + estimated_tokens > token_limit:
                raise UsageLimitExceeded(
                    scope, token_limit, int(used["tokens"]), estimated_tokens)
        if request_limit:
            minute_start = (now - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S")
            used = _usage_since(scope, scope_id, minute_start)
            if int(used["requests"]) >= request_limit:
                raise UsageLimitExceeded(
                    scope, request_limit, int(used["requests"]), 1, window="minute")
    except UsageLimitExceeded:
        raise
    except Exception as exc:
        raise RuntimeError("AI 用量控制不可用，请稍后重试") from exc


def enforce_usage_limits(estimated_tokens: int = 1, *, ctx: UsageContext = None) -> None:
    """在外部调用前检查全局/租户/课程/用户预算；0 表示该维度不限额。"""
    ctx = ctx or current_usage()
    limit_names = [
        f"AI_{scope}_{suffix}"
        for scope in ("GLOBAL", "TENANT", "COURSE", "USER")
        for suffix in ("DAILY_TOKEN_LIMIT", "REQUESTS_PER_MINUTE")
    ]
    if any(_limit(name) for name in limit_names) and not _enabled():
        raise RuntimeError("启用 AI 限额时必须开启 USAGE_RECORDING")
    now = datetime.now()
    _check_scope("global", None, "AI_GLOBAL_DAILY_TOKEN_LIMIT",
                 "AI_GLOBAL_REQUESTS_PER_MINUTE", estimated_tokens, now)
    if ctx is None:
        return
    for scope, scope_id in (
        ("tenant", ctx.tenant_id),
        ("course", ctx.course_id),
        ("user", ctx.user_id),
    ):
        if scope_id is not None:
            prefix = scope.upper()
            _check_scope(scope, scope_id, f"AI_{prefix}_DAILY_TOKEN_LIMIT",
                         f"AI_{prefix}_REQUESTS_PER_MINUTE", estimated_tokens, now)


def usage_from_response(resp) -> tuple[int, int, int] | None:
    """解析 OpenAI 兼容响应的 usage；缺失返回 None（不等于 0 token）。"""
    usage = getattr(resp, "usage", None)
    if usage is None and isinstance(resp, dict):
        usage = resp.get("usage")
    if usage is None and (hasattr(resp, "prompt_tokens")
                          or (isinstance(resp, dict) and "prompt_tokens" in resp)):
        usage = resp          # 允许直接传 chunk.usage / usage dict
    if usage is None:
        return None

    def get(key):
        if isinstance(usage, dict):
            return int(usage.get(key) or 0)
        return int(getattr(usage, key, 0) or 0)

    return get("prompt_tokens"), get("completion_tokens"), get("total_tokens")


def _enabled() -> bool:
    return bool(getattr(settings, "USAGE_RECORDING", True))


def record_usage(provider: str, resp=None, *, operation: str = None,
                 model: str = None, request_count: int = 1, reported: int = 1,
                 ctx: UsageContext = None) -> None:
    """记录一次真实外部调用。resp 为 None 时按 reported 传入值记账。"""
    if not _enabled():
        return
    ctx = ctx or current_usage()
    prompt = completion = total = 0
    if resp is not None:
        parsed = usage_from_response(resp)
        if parsed is None:
            reported = 0
        else:
            prompt, completion, total = parsed

    try:
        from ..db.database import sql_db      # 延迟导入，避免 core ↔ db 循环
        sql_db.insert_ai_usage(
            tenant_id=ctx.tenant_id if ctx else None,
            user_id=ctx.user_id if ctx else None,
            course_id=ctx.course_id if ctx else None,
            document_id=ctx.document_id if ctx else None,
            operation=operation or (ctx.operation if ctx else "unknown"),
            provider=provider,
            model=model,
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
            request_count=request_count,
            reported=reported,
            source=ctx.source if ctx else "script",
        )
    except Exception:  # noqa: BLE001 - 记账失败绝不影响业务
        _logger.warning("AI 用量记账失败（不影响业务）", exc_info=True)
