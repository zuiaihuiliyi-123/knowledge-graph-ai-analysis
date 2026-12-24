"""AI 用量账本：LLM / Embedding 的真实 token 记录与统计。

写入失败由调用方吞掉（见 core/usage.py）；启用硬限额后，
查询失败会按 fail-closed 拒绝新调用，避免账单失控。
"""

from ..connection import _now

# 分组白名单：列名会拼进 SQL，禁止外部直接传入
_GROUP_COLUMNS = {
    "operation": ("operation", "operation", None),
    "provider": ("provider", "provider", None),
    "model": ("model", "model", None),
    "user": ("user_id", "COALESCE(u.username, '未知用户')", "user"),
    "course": ("course_id", "COALESCE(c.course_name, '未知课程')", "course"),
}


class UsageMixin:
    """t_ai_usage 的写入与聚合查询。"""

    def insert_ai_usage(self, *, operation: str, provider: str,
                        tenant_id=None, user_id=None, course_id=None,
                        document_id=None, model=None, prompt_tokens: int = 0,
                        completion_tokens: int = 0, total_tokens: int = 0,
                        request_count: int = 1, reported: int = 1,
                        source: str = None) -> int:
        return self._execute(
            "INSERT INTO t_ai_usage "
            "(tenant_id, user_id, course_id, document_id, operation, provider, model, "
            " prompt_tokens, completion_tokens, total_tokens, request_count, "
            " reported, source, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (tenant_id, user_id, course_id, document_id, operation, provider, model,
             int(prompt_tokens or 0), int(completion_tokens or 0),
             int(total_tokens or 0), int(request_count or 1),
             int(reported or 0), source, _now()),
        )

    def usage_since(self, scope: str, scope_id, since: str) -> dict:
        columns = {
            "global": None,
            "user": "user_id",
            "course": "course_id",
            "tenant": "tenant_id",
        }
        if scope not in columns:
            raise ValueError("未知 AI 用量维度")
        where = "created_at >= ?"
        params = [since]
        if columns[scope]:
            where += f" AND {columns[scope]} = ?"
            params.append(scope_id)
        return self._query_one(
            "SELECT COALESCE(SUM(total_tokens), 0) AS tokens, "
            "COALESCE(SUM(request_count), 0) AS requests "
            f"FROM t_ai_usage WHERE {where}", tuple(params)) or {"tokens": 0, "requests": 0}

    @staticmethod
    def _days_modifier(days) -> str:
        try:
            n = max(1, min(int(days), 365))
        except (TypeError, ValueError):
            n = 14
        return f"-{n} days"

    def usage_summary(self, days: int = 14) -> dict:
        row = self._query_one(
            "SELECT COUNT(*) AS calls, "
            "COALESCE(SUM(request_count), 0) AS requests, "
            "COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens, "
            "COALESCE(SUM(completion_tokens), 0) AS completion_tokens, "
            "COALESCE(SUM(total_tokens), 0) AS total_tokens, "
            "COALESCE(SUM(CASE WHEN reported = 0 THEN 1 ELSE 0 END), 0) AS unreported "
            "FROM t_ai_usage "
            "WHERE created_at >= datetime('now', 'localtime', ?)",
            (self._days_modifier(days),),
        )
        return row or {}

    def usage_grouped(self, days: int = 14, group_by: str = "operation") -> list:
        key_col, label_expr, join = _GROUP_COLUMNS.get(group_by, _GROUP_COLUMNS["operation"])
        join_sql = ""
        if join == "user":
            join_sql = "LEFT JOIN t_user u ON u.user_id = us.user_id "
        elif join == "course":
            join_sql = "LEFT JOIN t_course c ON c.course_id = us.course_id "
        return self._query(
            f"SELECT us.{key_col} AS `key`, {label_expr} AS label, "
            "COUNT(*) AS calls, "
            "COALESCE(SUM(us.request_count), 0) AS requests, "
            "COALESCE(SUM(us.total_tokens), 0) AS tokens "
            f"FROM t_ai_usage us {join_sql}"
            "WHERE us.created_at >= datetime('now', 'localtime', ?) "
            f"GROUP BY us.{key_col}, {label_expr} "
            "ORDER BY tokens DESC, calls DESC",
            (self._days_modifier(days),),
        )

    def usage_recent(self, limit: int = 20) -> list:
        try:
            n = max(1, min(int(limit), 200))
        except (TypeError, ValueError):
            n = 20
        return self._query(
            "SELECT usage_id, user_id, course_id, document_id, operation, provider, "
            "model, prompt_tokens, completion_tokens, total_tokens, request_count, "
            "reported, source, created_at "
            "FROM t_ai_usage ORDER BY usage_id DESC LIMIT ?",
            (n,),
        )
