"""单元测试：db/connection.py 向量 BLOB 编解码 + SQLDatabase 临时库建表"""
import numpy as np
import pytest

from app.db.connection import _blob_to_vec, _vec_to_blob
from app.db.database import SQLDatabase


class TestBlobCodec:
    def test_roundtrip(self):
        vec = [0.1, -2.5, 3.14159, 0.0]
        blob = _vec_to_blob(vec)
        back = _blob_to_vec(blob)
        assert back == pytest.approx(vec, abs=1e-6)

    def test_blob_is_float32_little_endian(self):
        """与 numpy `np.frombuffer(blob, "<f4")` 的读法对齐（双写列的一致性保障）"""
        vec = [1.0, 2.0, 3.0]
        blob = _vec_to_blob(vec)
        arr = np.frombuffer(blob, dtype="<f4")
        assert arr.tolist() == pytest.approx(vec)
        assert len(blob) == 3 * 4            # 3 维 × float32 4 字节

    def test_empty_vector(self):
        assert _blob_to_vec(_vec_to_blob([])) == []


class TestTempDatabase:
    def test_init_tables_idempotent(self, tmp_path):
        """建表迁移幂等：跑两次不报错，核心表存在"""
        db = SQLDatabase(db_path=str(tmp_path / "t.db"))
        db.init_tables()
        db.init_tables()                     # 第二次执行不应抛异常
        conn = db._connect()
        try:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            names = {r["name"] for r in rows}
            assert "t_user" in names
            assert "t_course" in names
            assert "t_kp_embedding" in names
            assert "alembic_version" in names      # 新库由 Alembic 基线建表并纳管
        finally:
            conn.close()

    def test_wal_mode_enabled(self, tmp_path):
        """WAL 是持久属性：新库建表后 journal_mode 应为 wal"""
        db = SQLDatabase(db_path=str(tmp_path / "wal.db"))
        db.init_tables()
        conn = db._connect()
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            assert mode.lower() == "wal"
        finally:
            conn.close()
