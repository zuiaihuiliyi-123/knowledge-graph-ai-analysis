"""OpenAI 兼容接口的统一异常、重试、记账与用量控制。"""
from __future__ import annotations

import logging
import random
import time

from .config import settings
from .usage import current_usage, enforce_usage_limits, record_usage

_logger = logging.getLogger(__name__)

_SAFE_MESSAGES = {
    "auth": "AI 服务鉴权失败，请检查接口密钥",
    "bad_request": "AI 请求参数不被上游服务接受",
    "not_found": "AI 模型或接口不存在，请检查配置",
    "rate_limit": "AI 服务请求过于频繁，请稍后重试",
    "timeout": "AI 服务响应超时",
    "network": "AI 服务网络连接失败",
    "service_unavailable": "AI 服务暂时不可用",
    "api_error": "AI 接口调用失败",
}


class AIRequestError(RuntimeError):
    """保留内部归因，同时对终端用户隐藏上游地址、密钥与响应细节。"""

    def __init__(self, kind: str, *, retryable: bool, status_code=None,
                 detail: str = "", retry_after: float = None):
        super().__init__(_SAFE_MESSAGES.get(kind, _SAFE_MESSAGES["api_error"]))
        self.kind = kind
        self.retryable = retryable
        self.status_code = status_code
        self.detail = detail
        self.retry_after = retry_after


def _retry_after(exc: Exception) -> float | None:
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None) or getattr(exc, "headers", None) or {}
    try:
        value = headers.get("Retry-After") or headers.get("retry-after")
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


def classify_ai_error(exc: Exception) -> AIRequestError:
    if isinstance(exc, AIRequestError):
        return exc
    status = getattr(exc, "status_code", None)
    name = type(exc).__name__.lower()
    text = str(exc)
    lower = text.lower()
    detail = f"{type(exc).__name__}: {text}"

    if status in (401, 403) or "authentication" in lower or "invalid api key" in lower:
        kind, retryable = "auth", False
    elif status == 429 or "rate limit" in lower:
        kind, retryable = "rate_limit", True
    elif status == 408 or "timeout" in name or "timed out" in lower or "timeout" in lower:
        kind, retryable = "timeout", True
    elif "connection" in name or "connection" in lower:
        kind, retryable = "network", True
    elif status in (400, 422):
        kind, retryable = "bad_request", False
    elif status == 404:
        kind, retryable = "not_found", False
    elif status is not None and 500 <= int(status) <= 599:
        kind, retryable = "service_unavailable", True
    else:
        kind, retryable = "api_error", True
    return AIRequestError(
        kind, retryable=retryable, status_code=status, detail=detail,
        retry_after=_retry_after(exc))


class AIGateway:
    """每次外部请求都经过限额、有限重试和逐次记账。"""

    def __init__(self, client, *, provider: str, model: str, operation: str):
        self.client = client
        self.provider = provider
        self.model = model
        self.operation = operation

    @staticmethod
    def estimate_chat_tokens(kwargs: dict) -> int:
        messages = kwargs.get("messages") or []
        prompt_chars = sum(len(str(m.get("content") or "")) for m in messages)
        return max(1, (prompt_chars + 1) // 2) + max(0, int(kwargs.get("max_tokens") or 0))

    def _operation(self, ctx=None) -> str:
        ctx = ctx or current_usage()
        return ctx.operation if ctx else self.operation

    def call(self, invoke, *, estimated_tokens: int = 1, record_response: bool = True,
             usage_ctx=None):
        estimated_tokens = max(1, int(estimated_tokens or 1))
        max_retries = max(0, int(getattr(settings, "AI_MAX_RETRIES", 2)))
        base_delay = max(0.0, float(getattr(settings, "AI_RETRY_BASE_DELAY", 0.5)))
        max_delay = max(base_delay, float(getattr(settings, "AI_RETRY_MAX_DELAY", 8.0)))
        jitter = max(0.0, float(getattr(settings, "AI_RETRY_JITTER", 0.2)))

        for attempt in range(max_retries + 1):
            enforce_usage_limits(estimated_tokens, ctx=usage_ctx)
            try:
                response = invoke()
            except Exception as exc:  # noqa: BLE001 - 在供应商边界统一分类
                error = classify_ai_error(exc)
                record_usage(
                    self.provider, None, operation=self._operation(usage_ctx),
                    model=self.model, reported=0, ctx=usage_ctx,
                )
                if not error.retryable or attempt >= max_retries:
                    _logger.warning(
                        "AI 请求最终失败 operation=%s kind=%s attempt=%d/%d: %s",
                        self._operation(usage_ctx), error.kind, attempt + 1, max_retries + 1,
                        error.detail,
                    )
                    raise error from exc
                delay = error.retry_after
                if delay is None:
                    delay = min(max_delay, base_delay * (2 ** attempt))
                    if jitter:
                        delay += random.uniform(0, delay * jitter)
                delay = min(max_delay, max(0.0, delay))
                _logger.warning(
                    "AI 请求失败，将重试 operation=%s kind=%s attempt=%d/%d delay=%.2fs",
                    self._operation(usage_ctx), error.kind, attempt + 1, max_retries + 1, delay,
                )
                if delay:
                    time.sleep(delay)
            else:
                if record_response:
                    record_usage(
                        self.provider, response, operation=self._operation(usage_ctx),
                        model=self.model, reported=1, ctx=usage_ctx,
                    )
                return response
        raise RuntimeError("AI 重试状态异常")

    def chat(self, **kwargs):
        return self.call(
            lambda: self.client.chat.completions.create(**kwargs),
            estimated_tokens=self.estimate_chat_tokens(kwargs),
        )

    def stream_chat(self, *, usage_ctx=None, **kwargs):
        """只负责建立流；真实 token 由消费方在流结束后统一记账。"""
        return self.call(
            lambda: self.client.chat.completions.create(**kwargs),
            estimated_tokens=self.estimate_chat_tokens(kwargs),
            record_response=False,
            usage_ctx=usage_ctx,
        )

    def embed(self, texts: list[str]):
        estimated = max(1, sum(len(str(text)) for text in texts) // 2)
        return self.call(
            lambda: self.client.embeddings.create(model=self.model, input=texts),
            estimated_tokens=estimated,
        )
