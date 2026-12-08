"""多租户 MVP 的统一判定。

语义：
- 用户 tenant_id 为 NULL = 平台管理员，可跨租户治理；
- 其余用户只能访问 tenant_id 相同的课程；
- 课程 tenant_id 为 NULL 视为异常数据，不放行（迁移已回填默认租户）。
"""

DEFAULT_TENANT_ID = 1
DEFAULT_TENANT_CODE = "default"


def tenant_allows(user: dict, course: dict) -> bool:
    """当前用户是否允许访问该课程（租户维度）。"""
    tid = (user or {}).get("tenant_id")
    if tid is None:
        return True                       # 平台管理员
    ctid = (course or {}).get("tenant_id")
    if ctid is None:
        return False
    try:
        return int(ctid) == int(tid)
    except (TypeError, ValueError):
        return False
