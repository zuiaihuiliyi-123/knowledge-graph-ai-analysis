"""
向量检索层（L2 阶段 E）

把「纯 Python 逐条余弦」换成「**numpy 矩阵 + 进程内缓存**」，numpy 不可用时回落纯 Python。

**为什么这一步比"上 HNSW"更值**（实测，见 docs/题库与推荐系统设计.md §13.7）：

| 实现 | N=1,000 | N=5,000 | N=20,000 |
|------|--------:|--------:|---------:|
| 纯 Python 逐条余弦 | 51.4 ms | 259.8 ms | — |
| **numpy 矩阵乘法** | 0.161 ms | **0.42 ms** | 2.13 ms |
| （对照）HNSW | 0.174 ms | 0.34 ms | 0.63 ms |

→ N ≤ 5,000 时 numpy 与 HNSW 同级，却**零新依赖**；HNSW 留到 N 过万再谈（§11 明确不做）。

**缓存纪律**
- 键 = `(kind, course_id, document_id)`，进程内缓存，避免每次检索重读库、重建矩阵；
- **TTL 兜底**（`VECTOR_CACHE_TTL`，默认 60s）：多进程部署下写入方的 `invalidate()` 只作用于
  本进程，其他 worker 靠 TTL 收敛；
- **Redis 版本失效**（`CACHE_BACKEND=redis` 时）：`invalidate()` 对每个
  `(kind, course_id)` 的版本键 INCR（全局 flush 再 INCR 全局键），检索方每次 `_load`
  用一次 GET 比对版本号——版本变了**立即**重建本地缓存，不再等 TTL。
  Redis 宕机自动退回上面的 TTL 收敛（见 core/cache.py 的降级纪律）；
- 写侧（`embedding.build_index` / `kp_labeler.ensure_question_vectors`）写完后调 `invalidate()`，
  同进程立即生效。

**回落与开关**
- `numpy` 不可用 → 纯 Python 余弦（复用 `qa_service._cosine`，延迟导入避免成环）；
- `VECTOR_FORCE_BRUTE=1` → 强制纯 Python 路径（A/B 对照用）。
"""
import os
import threading
import time
from collections import Counter

from ..core import cache as _cache
from ..core.config import settings
from ..core.sql_database import _blob_to_vec, sql_db

try:
    import numpy as _np
    _HAS_NUMPY = True
except ImportError:                                   # pragma: no cover - 环境相关
    _np = None
    _HAS_NUMPY = False

CACHE_TTL = float(os.getenv("VECTOR_CACHE_TTL", "60"))   # 0 = 不缓存（调试/对照）
FORCE_BRUTE = os.getenv("VECTOR_FORCE_BRUTE", "0") == "1"
# `question_max_similarity` 的矩阵规模上限：超过则跳过（矩阵内存 ≈ N×d×4 字节；
# 5 万 × 1024 维 ≈ 200MB）。该上限只影响「精排第 7 信号」，不影响向量检索本身。
MAX_SIM_VECTORS = int(os.getenv("VECTOR_MAX_SIM_VECTORS", "50000"))

_KP = "kp"
_QUESTION = "question"

_VER_GLOBAL = "vi:ver:all"


def _ver_key(kind: str, course_id) -> str:
    return f"vi:ver:{kind}:{course_id}"


def _read_versions(kind: str, course_id):
    """读取（全局版本, 作用域版本）；Redis 不可用时返回 None（退回 TTL 判定）。

    键缺失按 0 处理（INCR 会从无键直接产生 1，语义一致）。
    """
    r = _cache.get_redis()
    if r is None:
        return None
    try:
        gver, ver = r.mget(_VER_GLOBAL, _ver_key(kind, course_id))
        return int(gver or 0), int(ver or 0)
    except Exception:  # noqa: BLE001 - Redis 抖动时退回 TTL，不影响检索正确性
        return None


def _bump_versions(pairs) -> None:
    """对一组 (kind, course_id) 版本键 INCR；pairs 含 kind/course_id=None 时代表全局 flush。

    Redis 不可用时静默跳过——本地缓存已经清了，其他进程继续靠 TTL 收敛。
    """
    r = _cache.get_redis()
    if r is None:
        return
    global_flush = any(kind is None or cid is None for kind, cid in pairs)
    keys = {_ver_key(kind, cid) for kind, cid in pairs
            if kind is not None and cid is not None}
    if global_flush:
        keys.add(_VER_GLOBAL)
    if not keys:
        return
    try:
        pipe = r.pipeline()
        for k in keys:
            pipe.incr(k)
        pipe.execute()
    except Exception:  # noqa: BLE001 - 失效通知失败只影响其他进程的收敛速度
        pass


def cosine_pairs(q_vec, ids, vecs) -> list:
    """批量余弦相似度 → `[(id, cosine)]`，**与入参顺序一致**。

    numpy 可用时向量化（N=5,000 时比逐条纯 Python 快 100× 以上），否则回落纯 Python。
    专供「调用方已经自己拿到向量」的场景（如 `kp_labeler` 的注入式向量路：向量由调用方
    提供或一次性从库里读好），与 `VectorIndex` 的区别是**不读库、不缓存、不做 top-k**。
    """
    ids = list(ids)
    if not q_vec or not ids:
        return []
    if _HAS_NUMPY and not FORCE_BRUTE:
        # ragged（行宽不一致）等输入会让 np.asarray 直接抛 ValueError，
        # 必须在这里接住并回落纯 Python——docstring 承诺「不抛异常」，
        # 此前异常发生在维度检查之前，防御分支永远到不了（缺陷 D1）。
        try:
            mat = _np.asarray(vecs, dtype=_np.float32)
            q = _np.asarray(q_vec, dtype=_np.float32)
        except (ValueError, TypeError):
            return _cosine_pairs_py(q_vec, ids, vecs)
        # 维度不一致 / 非二维输入（历史脏数据、注入的假向量）→ 回到纯 Python，保证不抛异常
        if mat.ndim == 2 and mat.shape[0] == len(ids) and mat.shape[1] == q.shape[0]:
            nq = float(_np.linalg.norm(q))
            if nq == 0.0:
                return []
            norms = _np.linalg.norm(mat, axis=1)
            norms[norms == 0] = 1.0
            sims = (mat @ q) / (norms * nq)
            return [(ids[i], round(float(sims[i]), 6)) for i in range(len(ids))]
    return _cosine_pairs_py(q_vec, ids, vecs)


def _cosine_pairs_py(q_vec, ids, vecs) -> list:
    from .qa_service import _cosine                  # 延迟导入：避免与 qa_service 成环
    return [(ids[i], _cosine(q_vec, v)) for i, v in enumerate(vecs)]


class VectorIndex:
    """向量检索统一入口（全局单例见文件末尾 `vector_index`）。"""

    def __init__(self):
        self._cache = {}          # (kind, course_id, document_id) -> {ids, mat|vecs, loaded_at}
        self._hits = 0
        self._misses = 0
        # 自动标注等同步服务现在通过 asyncio.to_thread 执行，会与问答线程并发访问缓存。
        # 单纯 get/set 有 GIL 保护，但 invalidate 的「先遍历再 pop」与 _load 的写入
        # 交错时可能触发 dictionary changed size during iteration；统一加锁。
        self._lock = threading.RLock()

    @property
    def backend(self) -> str:
        """当前实际后端：`numpy` / `brute_py`"""
        return "brute_py" if (FORCE_BRUTE or not _HAS_NUMPY) else "numpy"

    def stats(self) -> dict:
        with self._lock:
            return {"backend": self.backend, "cached": len(self._cache),
                    "hits": self._hits, "misses": self._misses, "ttl": CACHE_TTL,
                    # redis = 版本失效即时生效；ttl = 进程内缓存靠 TTL 收敛
                    "invalidation": "redis" if _cache.get_redis() is not None else "ttl"}

    def invalidate(self, kind=None, course_id=None) -> int:
        """失效缓存（写侧在数据变更后调用）。可按 kind / course_id 收窄，返回清掉的条数。

        Redis 可用时同时对版本键 INCR——即使本进程没有对应缓存条目也必须通知，
        因为其他进程可能正持有这些数据。
        """
        with self._lock:
            keys = [k for k in self._cache
                    if (kind is None or k[0] == kind) and (course_id is None or k[1] == course_id)]
            for k in keys:
                self._cache.pop(k, None)
        pairs = {(k[0], k[1]) for k in keys} or {(kind, course_id)}
        _bump_versions(pairs)
        return len(keys)

    def kp_search(self, course_id, document_id, q_vec, top_k: int = 10) -> list:
        """知识点向量检索，返回 `[(kp_id, cosine)]` 按余弦降序。`document_id=None` 为课程级。"""
        return self._search(_KP, course_id, document_id, q_vec, top_k)

    def question_search(self, course_id, document_id, q_vec, top_k: int = 10) -> list:
        """题目向量检索，返回 `[(question_id, cosine)]` 按余弦降序。"""
        return self._search(_QUESTION, course_id, document_id, q_vec, top_k)

    def question_max_similarity(self, course_id, document_id, query_vecs,
                                query_ids=None, max_vectors: int = MAX_SIM_VECTORS) -> dict:
        """`{question_id: 与任一查询向量的最大余弦}`（查询向量已 L2 归一化 → 内积即余弦）。

        用途：精排**第 7 信号「语义相关度」**——查询向量取「学生最近的错题向量」，
        则与错题语义相近的题得分更高。这条信号能区分**同一知识点下的不同题目**
        （其余 6 个信号在同 kp 内完全相同，见文档 §1.2 缺口 7）。

        `query_ids` 与 `query_vecs` 一一对应；给了就**排除自匹配**——候选若就是某道错题本身，
        其余弦必然是 1.0，会拿满分。但"这道错题本身"已由 `wrong_flag` 信号与 `review` 桶
        表达，语义信号再计一次等于**重复计分**；排除后 ⑦ 只度量「与**其他**错题的相似度」，
        才是真正的新信息。

        numpy 可用时一次矩阵乘算完；反之回落逐条余弦。
        库内无题目向量 / 题目矩阵超过 `max_vectors` 时返回 `{}`（调用方按「无证据」处理）。
        """
        if not query_vecs:
            return {}
        ids, mat = self._load(_QUESTION, course_id, document_id)
        if not ids:
            return {}
        if len(ids) > max_vectors:
            return {}
        qid_list = list(query_ids) if query_ids else None
        if self.backend == "brute_py":
            from .qa_service import _cosine
            out = {}
            for j, qv in enumerate(query_vecs):
                for i, v in enumerate(mat):
                    if qid_list and ids[i] == qid_list[j]:
                        continue                          # 自匹配：跳过
                    c = _cosine(qv, v)
                    if c > out.get(ids[i], -2.0):
                        out[ids[i]] = c
            return out
        q = _np.asarray(query_vecs, dtype=_np.float32)           # (n, d)
        # 查询向量与库内矩阵维度不一致（换了模型但缓存行尚未重建）时，
        # 矩阵乘法会直接抛异常。返回空 = 「无证据」，由调用方跳过该信号，
        # 绝不能把一次精排降级变成 500。
        if mat is None or getattr(mat, "ndim", 0) != 2 or mat.shape[1] != q.shape[1]:
            return {}
        norms = _np.linalg.norm(q, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        sims = mat @ (q / norms).T                              # (m, n)
        if qid_list:
            pos = {str(qid): j for j, qid in enumerate(qid_list)}
            for i, qid in enumerate(ids):
                j = pos.get(str(qid))
                if j is not None:
                    sims[i, j] = -1.0                           # 屏蔽「自己与自己」
        best = sims.max(axis=1)
        # 只有单个查询且命中自匹配时，该行可能整行为 -1 → 视为无证据
        return {ids[i]: round(float(best[i]), 6) for i in range(len(ids)) if best[i] > -0.5}

    # ---------- 缓存加载 ----------

    def _load(self, kind: str, course_id, document_id):
        """返回 `(ids, container)`；container = numpy 矩阵（已 L2 归一化）或 list[list[float]]。

        整个「判缓存 → 读库 → 建矩阵 → 回填」过程持锁：既避免并发失效时
        `invalidate` 与写入交错，也避免多个线程对同一作用域重复读库/建矩阵。
        锁外只使用返回的不可变矩阵，不会阻塞检索本身。
        """
        with self._lock:
            key = (kind, course_id, document_id)
            now = time.monotonic()
            ent = self._cache.get(key)
            # Redis 版本模式：版本一致即新鲜，不等 TTL；版本在**读库之前**捕获，
            # 若加载期间发生失效（版本被 INCR），下次比对会立即发现不一致而重载——
            # 宁可多加载一次，也不能把旧数据标成新版本。
            versions = _read_versions(kind, course_id)
            if ent is not None:
                if versions is not None:
                    if ent.get("versions") == versions:
                        self._hits += 1
                        return ent["ids"], (ent["mat"] if "mat" in ent else ent["vecs"])
                elif CACHE_TTL > 0 and now - ent["loaded_at"] < CACHE_TTL:
                    self._hits += 1
                    return ent["ids"], (ent["mat"] if "mat" in ent else ent["vecs"])
            self._misses += 1

            # 只取当前 embedding 模型生成的行：换模型后旧行的维度/语义空间都不同，
            # 混入矩阵会让检索结果不可信，维度不同时矩阵乘法还会直接抛异常。
            if kind == _KP:
                rows = sql_db.get_kp_embedding_blobs(
                    course_id, document_id, model=settings.EMBEDDING_MODEL)
                key_field = "kp_id"
            else:
                rows = sql_db.get_question_embedding_blobs(
                    course_id, document_id, model=settings.EMBEDDING_MODEL)
                key_field = "question_id"

            # 宽度取**众数**而不是首行：历史/外部写入可能混进少数异宽脏行，
            # 以首行为准会把「大多数正确向量」误判成异宽而整批丢掉。
            widths = [len(r["blob"]) for r in rows if r.get("blob")]
            width = Counter(widths).most_common(1)[0][0] if widths else None
            ids, blobs = [], []
            for r in rows:
                blob = r["blob"]
                if not blob or len(blob) != width:
                    continue
                ids.append(r[key_field])
                blobs.append(blob)

            if self.backend == "brute_py":
                container = [_blob_to_vec(b) for b in blobs]
                ent = {"ids": ids, "vecs": container, "loaded_at": now}
            else:
                container = None
                if blobs:
                    mat = _np.vstack(
                        [_np.frombuffer(b, dtype="<f4") for b in blobs]).astype(_np.float32)
                    # 载入时一次性 L2 归一化：之后「点积 == 余弦」，检索路径只剩一次矩阵乘法
                    norms = _np.linalg.norm(mat, axis=1, keepdims=True)
                    norms[norms == 0] = 1.0
                    container = mat / norms
                ent = {"ids": ids, "mat": container, "loaded_at": now}
            if versions is not None:
                ent["versions"] = versions
            self._cache[key] = ent
            return ids, container

    # ---------- 实际检索 ----------

    def _search(self, kind: str, course_id, document_id, q_vec, top_k: int) -> list:
        if not q_vec or top_k <= 0:
            return []
        ids, container = self._load(kind, course_id, document_id)
        n = len(ids)
        if n == 0:
            return []
        k = min(top_k, n)

        if self.backend == "brute_py":
            from .qa_service import _cosine       # 延迟导入：避免与 qa_service 成环
            scored = [(_cosine(q_vec, v), i) for i, v in enumerate(container)]
            scored.sort(key=lambda x: (-x[0], str(ids[x[1]])))
            return [(ids[i], round(s, 6)) for s, i in scored[:k]]

        q = _np.asarray(q_vec, dtype=_np.float32)
        # 维度不一致（模型切换后旧索引未重建）：返回空让上层降级关键词检索，
        # 而不是让 `container @ q` 抛 ValueError 变成 500。
        if container is None or getattr(container, "ndim", 0) != 2 \
                or container.shape[1] != q.shape[0]:
            return []
        norm = float(_np.linalg.norm(q))
        if norm == 0.0:
            return []
        sims = container @ (q / norm)
        if k >= n:
            order = _np.argsort(-sims)
        else:
            part = _np.argpartition(-sims, k - 1)[:k]
            order = part[_np.argsort(-sims[part])]
        return [(ids[int(i)], round(float(sims[int(i)]), 6)) for i in order]


# 全局单例（与 core/database.py 的 db、core/sql_database.py 的 sql_db 同一约定）
vector_index = VectorIndex()
