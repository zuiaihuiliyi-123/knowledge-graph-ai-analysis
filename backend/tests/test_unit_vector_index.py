"""单元测试：向量检索层 —— qa_service._cosine 与 services/vector_index.py

覆盖点：
- 纯 Python 余弦的边界（空向量 / 维度不齐 / 零范数）；
- numpy 与 FORCE_BRUTE 两条检索路径结果一致性；
- 缓存注入下的 _search 排序、top_k、维度防御；
- question_max_similarity 的自匹配屏蔽与阈值过滤；
- invalidate 的按 kind / course_id 收窄。
"""
import time

import numpy as np
import pytest

from app.services import vector_index as vi
from app.services.qa_service import _cosine
from app.services.vector_index import VectorIndex, cosine_pairs


def _norm_rows(rows):
    mat = np.asarray(rows, dtype=np.float32)
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return mat / norms


def _inject(idx, kind, cid, did, ids, mat=None, vecs=None):
    ent = {"ids": list(ids), "loaded_at": time.monotonic()}
    if mat is not None:
        ent["mat"] = mat
    if vecs is not None:
        ent["vecs"] = vecs
    idx._cache[(kind, cid, did)] = ent


class TestCosine:
    def test_identical_vectors_one(self):
        assert _cosine([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(1.0)

    def test_orthogonal_zero(self):
        assert _cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    def test_opposite_minus_one(self):
        assert _cosine([1.0, 0.0], [-1.0, 0.0]) == pytest.approx(-1.0)

    @pytest.mark.parametrize("a,b", [([], []), ([], [1.0]), ([1.0], []),
                                     ([1.0, 2.0], [1.0, 2.0, 3.0])])
    def test_empty_or_mismatched_returns_zero(self, a, b):
        assert _cosine(a, b) == 0.0

    def test_zero_vector_returns_zero(self):
        assert _cosine([0.0, 0.0], [1.0, 0.0]) == 0.0
        assert _cosine([1.0, 0.0], [0.0, 0.0]) == 0.0

    def test_norm_a_parameter_matches(self):
        """传入预算好的 norm_a 与自动计算结果一致（批量路径优化正确性）"""
        a, b = [1.0, 2.0], [2.0, 1.0]
        na = (1.0**2 + 2.0**2) ** 0.5
        assert _cosine(a, b, norm_a=na) == pytest.approx(_cosine(a, b))


class TestCosinePairs:
    def test_numpy_path_order_preserved(self):
        """结果顺序与入参 ids 一致（不是相似度排序）"""
        res = cosine_pairs([1.0, 0.0], ["x", "y"], [[1.0, 0.0], [0.0, 1.0]])
        assert [r[0] for r in res] == ["x", "y"]
        assert res[0][1] == pytest.approx(1.0, abs=1e-6)
        assert res[1][1] == pytest.approx(0.0, abs=1e-6)

    def test_brute_path_matches_numpy(self, monkeypatch):
        monkeypatch.setattr(vi, "FORCE_BRUTE", True)
        q = [1.0, 2.0, 3.0]
        ids = ["a", "b", "c"]
        vecs = [[3.0, 2.0, 1.0], [0.0, 1.0, 0.0], [1.0, 1.0, 1.0]]
        brute = cosine_pairs(q, ids, vecs)
        monkeypatch.setattr(vi, "FORCE_BRUTE", False)
        numpy_res = cosine_pairs(q, ids, vecs)
        # numpy 路径按 float32 计算并 round(6)，纯 Python 是 float64 不 round；
        # 比较内容一致而非比特一致
        assert [r[0] for r in brute] == [r[0] for r in numpy_res]
        for (_, sb), (_, sn) in zip(brute, numpy_res):
            assert sb == pytest.approx(sn, abs=1e-6)

    @pytest.mark.parametrize("q,ids,vecs", [
        ([], ["a"], [[1.0]]),          # 空查询向量
        ([1.0], [], []),               # 空候选集
    ])
    def test_empty_inputs_return_empty(self, q, ids, vecs):
        assert cosine_pairs(q, ids, vecs) == []

    def test_dim_mismatch_matrix_falls_back_to_python(self):
        """矩阵列数与查询维度不一致（行宽一致）→ 防御分支回落纯 Python，不抛异常"""
        res = cosine_pairs([1.0, 0.0], ["a", "b"],
                           [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        # 矩阵是 (2,3)、q 是 2 维：numpy 分支主动放弃，回落 _cosine（维度不齐得 0）
        assert res == [("a", 0.0), ("b", 0.0)]

    def test_ragged_vectors_fall_back_gracefully(self):
        """回归（缺陷 D1）：行宽不一致时回落纯 Python（b 因维度不齐得 0 分），不抛异常"""
        res = cosine_pairs([1.0, 0.0], ["a", "b"],
                           [[1.0, 0.0], [1.0, 0.0, 9.0]])
        assert res[0][0] == "a" and res[0][1] == pytest.approx(1.0)
        assert res[1][0] == "b" and res[1][1] == 0.0


class TestVectorIndexSearch:
    def test_numpy_search_ordering_and_topk(self):
        idx = VectorIndex()
        _inject(idx, "kp", 1, 1, ["a", "b", "c"],
                mat=_norm_rows([[1, 0], [0.6, 0.8], [0, 1]]))
        res = idx.kp_search(1, 1, [1.0, 0.0], top_k=2)
        assert [r[0] for r in res] == ["a", "b"]
        assert res[1][1] == pytest.approx(0.6, abs=1e-4)

    def test_topk_larger_than_n_returns_all_sorted(self):
        idx = VectorIndex()
        _inject(idx, "kp", 2, 2, ["a", "b", "c"],
                mat=_norm_rows([[1, 0], [0.6, 0.8], [0, 1]]))
        res = idx.kp_search(2, 2, [1.0, 0.0], top_k=10)
        assert [r[0] for r in res] == ["a", "b", "c"]

    def test_zero_norm_query_returns_empty(self):
        idx = VectorIndex()
        _inject(idx, "kp", 3, 3, ["a"], mat=_norm_rows([[1, 0]]))
        assert idx.kp_search(3, 3, [0.0, 0.0]) == []

    def test_query_dim_mismatch_returns_empty(self):
        """模型切换后维度不一致：返回空让上层降级，而不是抛异常变 500"""
        idx = VectorIndex()
        _inject(idx, "kp", 4, 4, ["a"], mat=_norm_rows([[1, 0]]))
        assert idx.kp_search(4, 4, [1.0, 0.0, 0.0]) == []

    @pytest.mark.parametrize("q,top_k", [([], 5), (None, 5), ([1.0], 0), ([1.0], -1)])
    def test_guard_clauses(self, q, top_k):
        idx = VectorIndex()
        assert idx.kp_search(9, 9, q, top_k) == []

    def test_brute_search_matches_numpy(self, monkeypatch):
        monkeypatch.setattr(vi, "FORCE_BRUTE", True)
        idx = VectorIndex()
        _inject(idx, "kp", 5, 5, ["a", "b", "c"],
                vecs=[[1.0, 0.0], [0.6, 0.8], [0.0, 1.0]])
        res = idx.kp_search(5, 5, [1.0, 0.0], top_k=3)
        assert [r[0] for r in res] == ["a", "b", "c"]
        assert res[1][1] == pytest.approx(0.6, abs=1e-6)

    def test_cache_stats_and_invalidate_scoped(self):
        idx = VectorIndex()
        _inject(idx, "kp", 6, 1, ["a"], mat=_norm_rows([[1, 0]]))
        _inject(idx, "kp", 7, 1, ["a"], mat=_norm_rows([[1, 0]]))
        _inject(idx, "question", 6, 1, ["q"], mat=_norm_rows([[1, 0]]))
        assert idx.stats()["cached"] == 3
        # 按 course_id 收窄：只清 course 6 的两个条目
        n = idx.invalidate(course_id=6)
        assert n == 2
        assert idx.stats()["cached"] == 1
        # 按 kind 收窄
        n = idx.invalidate(kind="kp")
        assert n == 1
        assert idx.stats()["cached"] == 0

    def test_ttl_zero_disables_cache(self, monkeypatch, sql_db_ready):
        """CACHE_TTL=0 时每次检索都应 miss（对照/调试开关）"""
        monkeypatch.setattr(vi, "CACHE_TTL", 0)
        idx = VectorIndex()
        # 注入的缓存条目不生效 → _load 会读库。本测试用空库环境，读库返回空。
        ids, _ = idx._load("kp", 999999, 999999)
        assert ids == []
        assert idx.stats()["misses"] == 1


class TestQuestionMaxSimilarity:
    def test_self_match_masked(self):
        """错题向量与候选重合时屏蔽自匹配，只保留「与其他错题」的相似度"""
        idx = VectorIndex()
        _inject(idx, "question", 10, 10, ["q1", "q2", "q3"],
                mat=_norm_rows([[1, 0], [0.6, 0.8], [0, 1]]))
        res = idx.question_max_similarity(10, 10, [[1.0, 0.0]], query_ids=["q1"])
        assert "q1" not in res                       # 自匹配被屏蔽（-1 < -0.5 阈值）
        assert res["q2"] == pytest.approx(0.6, abs=1e-4)
        assert res["q3"] == pytest.approx(0.0, abs=1e-6)

    def test_empty_query_returns_empty(self):
        idx = VectorIndex()
        assert idx.question_max_similarity(10, 10, []) == {}

    def test_over_max_vectors_returns_empty(self):
        idx = VectorIndex()
        _inject(idx, "question", 11, 11, ["a", "b"], mat=_norm_rows([[1, 0], [0, 1]]))
        res = idx.question_max_similarity(11, 11, [[1.0, 0.0]], max_vectors=1)
        assert res == {}

    def test_dim_mismatch_returns_empty(self):
        idx = VectorIndex()
        _inject(idx, "question", 12, 12, ["a"], mat=_norm_rows([[1, 0]]))
        assert idx.question_max_similarity(12, 12, [[1.0, 0.0, 0.0]]) == {}

    def test_brute_path_self_match_masked(self, monkeypatch):
        monkeypatch.setattr(vi, "FORCE_BRUTE", True)
        idx = VectorIndex()
        _inject(idx, "question", 13, 13, ["q1", "q2"],
                vecs=[[1.0, 0.0], [0.6, 0.8]])
        res = idx.question_max_similarity(13, 13, [[1.0, 0.0]], query_ids=["q1"])
        assert "q1" not in res
        assert res["q2"] == pytest.approx(0.6, abs=1e-6)
