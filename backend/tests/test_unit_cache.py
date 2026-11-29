"""单元测试：Redis 协作层 core/cache.py 与 vector_index 版本失效、任务调度。

覆盖点：
- get_redis：未启用返回 None；启用但不可达时降级为 None（不抛异常）；
- RunningRegistry：心跳存活判定、失联条目剔除、本地集合兜底；
- acquire_once_lock：互斥语义与降级语义；
- vector_index 版本失效：版本比对命中/失效重载、全局 flush；
- document_service._schedule_processing：arq 模式入队与失败回收。
"""
import time

import fakeredis
import pytest

from app.core import cache
from app.core.cache import RunningRegistry, acquire_once_lock
from app.services import vector_index as vi
from app.services.document_service import DocumentService, _registry


@pytest.fixture
def fake_redis(monkeypatch):
    """启用 Redis 后端并注入 fakeredis（替代真实 Redis 服务）。"""
    client = fakeredis.FakeStrictRedis(decode_responses=True)
    monkeypatch.setattr(cache, "_client", client)
    monkeypatch.setattr(cache, "_warned", False)
    monkeypatch.setattr(cache.settings, "CACHE_BACKEND", "redis")
    yield client
    cache._reset()


class TestGetRedis:
    def test_disabled_by_default(self, monkeypatch):
        monkeypatch.setattr(cache, "_client", None)
        assert cache.get_redis() is None

    def test_unreachable_degrades_to_none(self, monkeypatch):
        """启用但不可达：返回 None 并降级，不抛异常（启动纪律）。"""
        monkeypatch.setattr(cache, "_client", None)
        monkeypatch.setattr(cache, "_warned", False)
        monkeypatch.setattr(cache.settings, "CACHE_BACKEND", "redis")
        monkeypatch.setattr(cache.settings, "REDIS_URL", "redis://127.0.0.1:6399/0")
        try:
            assert cache.get_redis() is None
        finally:
            cache._reset()

    def test_returns_client_when_enabled(self, fake_redis):
        assert cache.get_redis() is fake_redis


class TestRunningRegistry:
    def test_add_discard_roundtrip(self, fake_redis):
        reg = RunningRegistry()
        reg.add(1)
        assert 1 in reg.active_ids()
        reg.discard(1)
        assert 1 not in reg.active_ids()

    def test_heartbeat_keeps_alive_and_stale_pruned(self, fake_redis):
        reg = RunningRegistry()
        reg.add(1)
        # 手工写入一个"失联"条目（心跳时间戳远超阈值）
        fake_redis.hset(reg._KEY, "2", str(time.time() - reg._STALE_SECONDS - 10))
        active = reg.active_ids()
        assert 1 in active
        assert 2 not in active
        # 失联条目应被顺手清掉，不让 hash 无限膨胀
        assert fake_redis.hget(reg._KEY, "2") is None

    def test_local_fallback_without_redis(self, monkeypatch):
        monkeypatch.setattr(cache, "_client", None)
        reg = RunningRegistry()
        reg.add(7)
        assert reg.active_ids() == {7}
        reg.heartbeat(7)  # 本地模式下 no-op，不应抛异常
        reg.discard(7)
        assert reg.active_ids() == set()


class TestAcquireOnceLock:
    def test_mutex(self, fake_redis):
        assert acquire_once_lock("reconcile", ttl_seconds=60) is True
        assert acquire_once_lock("reconcile", ttl_seconds=60) is False

    def test_fallback_true_without_redis(self, monkeypatch):
        monkeypatch.setattr(cache, "_client", None)
        assert acquire_once_lock("reconcile") is True


class TestVectorIndexVersionInvalidation:
    """版本失效：Redis 模式下 invalidate 立即生效，不等 TTL。"""

    def _stub_rows(self, monkeypatch):
        """让 _load 从假数据源读一行向量，并记录读取次数。"""
        calls = {"n": 0}

        def fake_blobs(course_id, document_id, model=None):
            calls["n"] += 1
            return [{"kp_id": "kp1", "blob": b"\x00\x01"}]
        monkeypatch.setattr(vi.sql_db, "get_kp_embedding_blobs", fake_blobs)
        monkeypatch.setattr(vi.settings, "EMBEDDING_MODEL", "m")
        # FORCE_BRUTE 路径避免 numpy 对 blob 宽度的真实校验
        monkeypatch.setattr(vi, "FORCE_BRUTE", True)
        monkeypatch.setattr(vi, "_blob_to_vec", lambda b: [1.0, 0.0])
        return calls

    def test_invalidate_bumps_version_and_forces_reload(self, fake_redis, monkeypatch):
        calls = self._stub_rows(monkeypatch)
        idx = vi.VectorIndex()
        idx._load("kp", 1, 1)
        assert calls["n"] == 1
        # 版本一致时命中缓存（Redis 模式下不等 TTL）
        idx._load("kp", 1, 1)
        assert calls["n"] == 1
        # 写侧失效 → 版本 INCR → 下次加载立即重建（不再等 60s TTL）
        idx.invalidate(kind="kp", course_id=1)
        idx._load("kp", 1, 1)
        assert calls["n"] == 2

    def test_global_flush_invalidates_all_scopes(self, fake_redis, monkeypatch):
        calls = self._stub_rows(monkeypatch)
        idx = vi.VectorIndex()
        idx._load("kp", 1, 1)
        assert calls["n"] == 1
        idx.invalidate()  # kind=None, course_id=None → 全局 flush
        idx._load("kp", 1, 1)
        assert calls["n"] == 2

    def test_stats_reports_redis_mode(self, fake_redis):
        assert vi.VectorIndex().stats()["invalidation"] == "redis"

    def test_stats_reports_ttl_without_redis(self, monkeypatch):
        monkeypatch.setattr(cache, "_client", None)
        assert vi.VectorIndex().stats()["invalidation"] == "ttl"


class TestArqScheduling:
    @pytest.mark.anyio
    async def test_arq_mode_enqueues(self, fake_redis, monkeypatch):
        """arq 模式：调度 = 入队，注册表记录「正在处理」，重复调度被拒。"""
        monkeypatch.setattr(cache.settings, "TASK_QUEUE", "arq")
        monkeypatch.setattr(DocumentService, "_get_arq_pool", _fake_pool_factory())
        assert await DocumentService._schedule_processing(11) is True
        assert 11 in _registry.active_ids()
        # 同一文档重复调度被拒
        assert await DocumentService._schedule_processing(11) is False

    @pytest.mark.anyio
    async def test_arq_enqueue_failure_recycles_registry(self, fake_redis, monkeypatch):
        """入队失败：注册表条目必须回收（否则文档永远被挡在重试/删除之外）。"""
        monkeypatch.setattr(cache.settings, "TASK_QUEUE", "arq")

        class _BadPool:
            async def enqueue_job(self, *a, **k):
                raise ConnectionError("redis down")

        async def _get_bad():
            return _BadPool()
        monkeypatch.setattr(DocumentService, "_get_arq_pool", _get_bad)
        assert await DocumentService._schedule_processing(12) is False
        assert 12 not in _registry.active_ids()


def _fake_pool_factory():
    """返回一个 async 的 _get_arq_pool 替身：每次调用返回记录入队参数的假池。"""
    class _Pool:
        jobs = []

        async def enqueue_job(self, name, *args, **kwargs):
            self.jobs.append((name, args, kwargs))
            return "job-id"

    pool = _Pool()

    async def _get():
        return pool
    return _get
