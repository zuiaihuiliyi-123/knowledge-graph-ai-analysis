"""AI 用量记账：用 ContextVar 携带请求级 user/course/tenant，调用点只读 response.usage。

只记录、不拦截（当前策略）。写库失败只告警：账本不能成为业务请求的新故障点。
QAService 等是模块级单例，请求级信息绝不能挂在实例上。
"""
from __future__ import annotations

import contextvars
import logging
from contextlib import contextmanager
from dataclasses import dataclass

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


@contextmanager
def track_usage(operation: str, *, user_id=None, course_id=None,
                document_id=None, tenant_id=None, source="api"):
    """在端点/后台任务外层绑定记账上下文；内层调用自动携带。"""
    token = _ctx.set(UsageContext(
        operation=operation, user_id=user_id, course_id=course_id,
        document_id=document_id, tenant_id=tenant_id, source=source,
    ))
    try:
        yield
    finally:
        _ctx.reset(token)


def current_usage() -> UsageContext | None:
    return _ctx.get()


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
