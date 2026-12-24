"""Redis 协作层（可选，按需启用）。

两个独立开关共用一个连接：

| 配置 | 默认 | 作用 |
|---|---|---|
| `CACHE_BACKEND` | `memory` | `redis` 时开启 vector_index 的**跨进程版本失效**（写侧 INCR 版本键，各实例检索时一次 GET 比对，版本变了立即重建本地缓存，不再等 TTL 收敛） |
| `TASK_QUEUE` | `local` | `arq` 时文档处理任务进 ARQ 队列（独立 worker 进程执行），同时「正在处理」注册表与启动恢复锁改为 Redis 共享，多副本不再互相误标 FAILED |

设计纪律：
- **默认行为零变化**：两个开关都不开时本模块不建立任何连接，行为与改造前逐字节一致；
- **Redis 宕机自动降级**：`get_redis()` 失败返回 None 并告警一次，vector_index 退回
  进程内 TTL 收敛、任务注册表退回进程内集合——功能可用，只是失去跨进程一致性；
- 连接是**惰性**的：首次使用时才 connect + ping，避免「没装 Redis 就启动失败」。
"""
import logging
import threading

from .config import settings

_logger = logging.getLogger(__name__)

_client = None
_lock = threading.Lock()
_warned = False


def redis_enabled() -> bool:
    """是否配置了任一需要 Redis 的特性。"""
    return (settings.CACHE_BACKEND == "redis") or (settings.TASK_QUEUE == "arq")


def get_redis():
    """返回可用的 redis.Redis 客户端；未启用或不可用时返回 None。

    惰性连接：第一次调用才建连并 ping 验证。失败后**不再重试**（避免每次缓存操作
    都付出一次超时），需要重连时重启进程或测试里 `_reset()`。
    """
    global _client, _warned
    if not redis_enabled():
        return None
    if _client is not None:
        return _client
    with _lock:
        if _client is not None:
            return _client
        try:
            import redis
            client = redis.Redis.from_url(
                settings.REDIS_URL, decode_responses=True,
                socket_timeout=2, socket_connect_timeout=2)
            client.ping()
            _client = client
            _logger.info("Redis 已连接（%s）", settings.REDIS_URL)
        except Exception as e:  # noqa: BLE001 - 任何连接失败都走降级
            if not _warned:
                _logger.warning(
                    "Redis 不可用（%s）：缓存失效退回进程内 TTL，任务注册表退回进程内集合", e)
                _warned = True
            return None
        return _client


def _reset() -> None:
    """断开并清空缓存客户端（测试与 fakeredis 注入用）。"""
    global _client, _warned
    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:  # noqa: BLE001
                pass
        _client = None
        _warned = False


# ---------- 通用小工具（注册表 / 分布式锁共用） ----------

def _now_ts() -> float:
    import time
    return time.time()


class RunningRegistry:
    """「正在处理的文档」注册表：Redis 可用时跨进程共享，否则进程内集合。

    Redis 形态用 hash `docproc:running`（field=doc_id, value=最近心跳时间戳）：
    任务在跑时每 _HEARTBEAT_SECONDS 刷新一次；读取时剔除超过 _STALE_SECONDS
    没有心跳的条目（进程被杀 → 心跳停 → 条目自动失效，文档可重试/可被恢复收敛）。
    """

    _KEY = "docproc:running"
    _STALE_SECONDS = 120

    def __init__(self):
        self._local = set()

    def add(self, doc_id) -> None:
        doc_id = int(doc_id)
        r = get_redis()
        if r is not None:
            try:
                r.hset(self._KEY, str(doc_id), str(_now_ts()))
                return
            except Exception:  # noqa: BLE001
                _logger.warning("注册表写入失败（退回进程内）doc_id=%s", doc_id, exc_info=True)
        self._local.add(doc_id)

    def heartbeat(self, doc_id) -> None:
        """刷新心跳；本地模式下集合本就表示「活着」，无需操作。"""
        r = get_redis()
        if r is None:
            return
        try:
            r.hset(self._KEY, str(int(doc_id)), str(_now_ts()))
        except Exception:  # noqa: BLE001
            _logger.warning("注册表心跳失败 doc_id=%s", doc_id, exc_info=True)

    def discard(self, doc_id) -> None:
        doc_id = int(doc_id)
        self._local.discard(doc_id)
        r = get_redis()
        if r is not None:
            try:
                r.hdel(self._KEY, str(doc_id))
            except Exception:  # noqa: BLE001
                _logger.warning("注册表移除失败 doc_id=%s", doc_id, exc_info=True)

    def active_ids(self) -> set:
        """当前活跃（未失联）的 doc_id 集合：本地集合 ∪ Redis 未过期条目。"""
        ids = set(self._local)
        r = get_redis()
        if r is None:
            return ids
        try:
            entries = r.hgetall(self._KEY)
            now = _now_ts()
            stale = []
            for field, ts in entries.items():
                try:
                    if now - float(ts) <= self._STALE_SECONDS:
                        ids.add(int(field))
                    else:
                        stale.append(field)
                except (TypeError, ValueError):
                    stale.append(field)
            if stale:
                r.hdel(self._KEY, *stale)
        except Exception:  # noqa: BLE001
            _logger.warning("注册表读取失败（只用进程内集合）", exc_info=True)
        return ids


def acquire_once_lock(name: str, ttl_seconds: int = 60) -> bool:
    """「只有一个实例应该做这件事」的分布式锁（如启动恢复扫描）。

    Redis 不可用时返回 True：退回单进程语义（原来的行为就是由本进程做）。
    """
    r = get_redis()
    if r is None:
        return True
    try:
        return bool(r.set(f"lock:{name}", "1", nx=True, ex=ttl_seconds))
    except Exception:  # noqa: BLE001
        return True


def arq_redis_settings():
    """把 REDIS_URL 解析为 arq 的 RedisSettings（worker 与 Web 入队共用）。"""
    from urllib.parse import urlparse

    from arq.connections import RedisSettings

    u = urlparse(settings.REDIS_URL)
    return RedisSettings(
        host=u.hostname or "127.0.0.1",
        port=u.port or 6379,
        database=int((u.path or "/0").lstrip("/") or "0"),
        password=u.password or None,
    )
