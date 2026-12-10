"""租户（SaaS 隔离单位）的 CRUD 与管理端统计。

表结构与默认租户由 `migrations.py::_migrate_tenancy()` 保证；本模块只做 DML，
不负责建表。租户状态 1=启用、0=停用，停用会经 `user_state` 拦截该租户全部账号。
"""

from ..connection import _now

class TenantsMixin:
    """租户 CRUD 与管理端列表。"""


    def get_tenant(self, tenant_id: int) -> dict:
        return self._query_one(
            "SELECT * FROM tenants WHERE tenant_id = ?", (int(tenant_id),))


    def get_tenant_by_code(self, code: str) -> dict:
        return self._query_one(
            "SELECT * FROM tenants WHERE code = ?",
            ((code or "").strip().lower(),),
        )


    def list_all_tenants(self) -> list:
        """下拉选项用：全部租户按 id 升序（含停用，前端按 status 自行处理）。"""
        return self._query(
            "SELECT tenant_id, code, name, status FROM tenants ORDER BY tenant_id ASC")


    def create_tenant(self, code: str, name: str) -> int:
        """新建租户，返回 tenant_id；code 冲突时由 UNIQUE 约束抛出。"""
        return self._execute(
            "INSERT INTO tenants (code, name, status) VALUES (?, ?, 1)",
            ((code or "").strip().lower(), (name or "").strip()),
        )


    def set_tenant_status(self, tenant_id: int, status: int) -> int:
        return self._execute(
            "UPDATE tenants SET status = ?, updated_at = ? WHERE tenant_id = ?",
            (int(status), _now(), int(tenant_id)),
        )


    def list_tenants(self, keyword: str = None, status: int = None,
                     page: int = 1, page_size: int = 20):
        """管理端分页列表，返回 `(total, rows)`。

        用户/课程数用相关子查询统计；`t_user.tenant_id`、`t_course.tenant_id`
        已有 `idx_user_tenant` / `idx_course_tenant`，租户数量级下开销可接受。
        """
        where, params = [], []
        if keyword:
            like = f"%{keyword.strip()}%"
            where.append("(t.code LIKE ? OR t.name LIKE ?)")
            params += [like, like]
        if status in (0, 1):
            where.append("t.status = ?")
            params.append(int(status))
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""

        total = self._query_one(
            f"SELECT count(*) AS cnt FROM tenants t {where_sql}", tuple(params))["cnt"]
        page = max(1, int(page))
        page_size = max(1, int(page_size))
        offset = (page - 1) * page_size
        rows = self._query(
            f"""
            SELECT t.tenant_id, t.code, t.name, t.status,
                   t.created_at, t.updated_at,
                   (SELECT count(*) FROM t_user u
                     WHERE u.tenant_id = t.tenant_id) AS user_count,
                   (SELECT count(*) FROM t_user u
                     WHERE u.tenant_id = t.tenant_id AND u.is_active = 1) AS active_user_count,
                   (SELECT count(*) FROM t_course c
                     WHERE c.tenant_id = t.tenant_id) AS course_count
            FROM tenants t
            {where_sql}
            ORDER BY t.tenant_id ASC
            LIMIT ? OFFSET ?
            """,
            tuple(params + [page_size, offset]),
        )
        return total, rows
