"""单元测试：core/permissions.py 权限判定（决策表 + 降级账号场景）

数据库访问（sql_db.get_course_with_membership）用 monkeypatch 替身，
保证这是纯单元测试——不依赖真实库数据。
"""
import pytest

from app.core import permissions as perm_mod
from app.core.permissions import (REL_MEMBER, REL_NONE, REL_OWNER, REL_PENDING,
                                  REL_PUBLIC, REL_REJECTED, REL_REMOVED,
                                  REL_TEACHER_MEMBER, Permissions)


def _course_row(**over):
    row = {"teacher_id": 999, "is_public": 1, "status": 1,
           "governance_status": "normal",
           "member_status": None, "member_role": None,
           "member_join_source": None, "member_joined_at": None}
    row.update(over)
    return row


class TestRelationDecisionTable:
    """_relation 决策表：成员状态 × 公开课可见性"""

    @pytest.mark.parametrize("member,expected", [
        ({"status": "approved", "role": "teacher"}, REL_TEACHER_MEMBER),
        ({"status": "approved", "role": "student"}, REL_MEMBER),
        ({"status": "pending"}, REL_PENDING),
        ({"status": "rejected"}, REL_REJECTED),
        ({"status": "removed"}, REL_REMOVED),
    ])
    def test_member_statuses(self, member, expected):
        assert Permissions._relation(_course_row(), member) == expected

    def test_removed_beats_public(self):
        """被移除的学生排在 PUBLIC 之前：课程公开也不能自动复活"""
        row = _course_row(is_public=1)
        member = {"status": "removed"}
        assert Permissions._relation(row, member) == REL_REMOVED

    def test_public_course_visible(self):
        row = _course_row(is_public=1, status=1, governance_status="normal")
        assert Permissions._relation(row, None) == REL_PUBLIC

    @pytest.mark.parametrize("over", [
        {"is_public": 0},
        {"status": 0},                            # 业务状态未开放
        {"governance_status": "archived"},        # 平台下架/归档
    ])
    def test_public_course_not_visible(self, over):
        row = _course_row(**over)
        assert Permissions._relation(row, None) == REL_NONE


class TestCanManageCourse:
    def test_owner_teacher(self):
        assert Permissions.can_manage_course(
            _course_row(), None, {"user_id": 999, "role": "teacher"}) is True

    def test_collab_teacher(self):
        member = {"role": "teacher", "status": "approved"}
        assert Permissions.can_manage_course(
            _course_row(), member, {"user_id": 1, "role": "teacher"}) is True

    def test_demoted_account_loses_manage(self):
        """成员行是加入时的快照（teacher/approved），账号已被降级为学生 → 无管理权"""
        member = {"role": "teacher", "status": "approved"}
        assert Permissions.can_manage_course(
            _course_row(), member, {"user_id": 1, "role": "student"}) is False

    def test_demoted_owner_loses_manage(self):
        """创建者账号被降级为学生后，不再能管理自己创建的课程"""
        assert Permissions.can_manage_course(
            _course_row(), None, {"user_id": 999, "role": "student"}) is False

    def test_student_member_no_manage(self):
        member = {"role": "student", "status": "approved"}
        assert Permissions.can_manage_course(
            _course_row(), member, {"user_id": 1, "role": "student"}) is False


class TestResolve:
    def _patch_row(self, monkeypatch, row):
        monkeypatch.setattr(perm_mod.sql_db, "get_course_with_membership",
                            lambda cid, uid: row)

    def test_invalid_course_id(self):
        r = Permissions.resolve("abc", {"user_id": 1, "role": "student"})
        assert r["ok"] is False and r["code"] == 4001

    def test_course_not_found(self, monkeypatch):
        self._patch_row(monkeypatch, None)
        r = Permissions.resolve(123, {"user_id": 1, "role": "student"})
        assert r["ok"] is False and r["code"] == 2001

    def test_student_on_public_course(self, monkeypatch):
        """学生对公开课：可读元数据（申请加入），不可读内容"""
        self._patch_row(monkeypatch, _course_row())
        r = Permissions.resolve(1, {"user_id": 1, "role": "student"})
        d = r["data"]
        assert d["relation"] == REL_PUBLIC
        assert d["can_read_metadata"] is True
        assert d["can_read_content"] is False
        assert d["can_manage"] is False

    def test_teacher_on_public_course_not_visible(self, monkeypatch):
        """教师对别人公开课：连元数据都不可见（验收要求：教师访问别人课程必须拒绝）"""
        self._patch_row(monkeypatch, _course_row())
        r = Permissions.resolve(1, {"user_id": 2, "role": "teacher"})
        d = r["data"]
        assert d["relation"] == REL_PUBLIC
        assert d["can_read_metadata"] is False

    def test_owner_all_permissions(self, monkeypatch):
        self._patch_row(monkeypatch, _course_row())
        r = Permissions.resolve(1, {"user_id": 999, "role": "teacher"})
        d = r["data"]
        assert d["relation"] == REL_OWNER
        assert d["can_read_metadata"] and d["can_read_content"] and d["can_manage"]

    def test_member_student(self, monkeypatch):
        row = _course_row(member_status="approved", member_role="student")
        self._patch_row(monkeypatch, row)
        r = Permissions.resolve(1, {"user_id": 7, "role": "student"})
        d = r["data"]
        assert d["relation"] == REL_MEMBER
        assert d["is_member"] is True
        assert d["can_read_content"] is True
        assert d["can_manage"] is False


class TestRequireGuards:
    def _patch_row(self, monkeypatch, row):
        monkeypatch.setattr(perm_mod.sql_db, "get_course_with_membership",
                            lambda cid, uid: row)

    def test_require_content_denies_public_student(self, monkeypatch):
        self._patch_row(monkeypatch, _course_row())
        r = Permissions.require_course_content(1, {"user_id": 1, "role": "student"})
        assert r["ok"] is False and r["code"] == 4003

    def test_require_manage_denies_member(self, monkeypatch):
        row = _course_row(member_status="approved", member_role="student")
        self._patch_row(monkeypatch, row)
        r = Permissions.require_course_manage(1, {"user_id": 7, "role": "student"})
        assert r["ok"] is False and r["code"] == 4003

    def test_require_owner_denies_collab_teacher(self, monkeypatch):
        """协作教师可管理但不可删课（删除仅创建者）"""
        row = _course_row(member_status="approved", member_role="teacher")
        self._patch_row(monkeypatch, row)
        r = Permissions.require_course_owner(1, {"user_id": 8, "role": "teacher"})
        assert r["ok"] is False and r["code"] == 4003
