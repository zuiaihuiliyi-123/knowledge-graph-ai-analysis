"""
鉴权依赖（JWT Bearer Token）

认证端点（api/auth.py）登录后签发 HS256 JWT，载荷为 {sub=user_id, username, role, exp}。
受保护接口通过 Depends(get_current_user) 注入当前用户；教师专属接口用 Depends(require_teacher)，
管理员专属接口（/api/v1/admin/*）用 Depends(require_admin)。

关于 require_admin 的一次数据库访问：本模块其余部分刻意保持「零数据库访问」，
但管理员权限是本系统权限最高的一档，只信 JWT 里的 role 会留下两个真实缺口——
管理员被降级或禁用后，其旧 token 在 24 小时有效期内仍能通行全平台。
故 require_admin 额外回查一次 t_user，确认「用户仍存在 + 仍启用 + 角色仍是 admin」。

阶段 1A 起，**所有**鉴权都回查账号态（`core/user_state.py`，短 TTL 缓存）：
只信 JWT 会让「停用账号」「教师降级」的旧 token 在 24 小时内继续通行，
而 `require_teacher` 恰是题库/上传/管课这类写操作的唯一闸门。
"""
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from .config import settings
from .sql_database import sql_db
from .user_state import load_user_state

# auto_error=False：无 Authorization 头时由 get_current_user 统一返回 401，而非 FastAPI 默认的 403
security = HTTPBearer(auto_error=False)

# 首次登录强制改密期间仍允许访问的端点（改密本身、注销、个人资料、邀请预览/接受）。
# 路径按前缀匹配，覆盖 /api/v1/profile 及其子路径。
_MUST_CHANGE_ALLOWED_PREFIXES = (
    "/api/v1/auth/change-password",
    "/api/v1/auth/deactivate",
    # legacy 别名仍放行：旧前端/脚本在改密期间调用旧路径时不能被 403 卡死
    "/api/auth/change-password",
    "/api/auth/deactivate",
    "/api/v1/profile",
    "/api/v1/invites",
)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict:
    """校验 JWT + 账号态，返回当前用户 {user_id:int, username:str, role:str}；失败抛 401/403"""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或缺少凭证")

    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期，请重新登录")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的登录凭证")

    # sub 在签发时存的是 user_id 字符串
    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的登录凭证")

    # JWT 只证明「签发时身份有效」：账号被禁用、被降级后，旧 token 必须立刻失去相应权限。
    # 回查账号态走 user_state 的短 TTL 缓存（默认 30s），避免每个受保护请求都读一次 SQLite；
    # 管理员改角色/禁用时会主动 invalidate，故高危操作没有延迟窗口。
    # 账号不存在或被停用一律 401：让前端拦截器清 token 回登录页，而不是反复拿到 403。
    state = load_user_state(user_id)
    if state is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="登录凭证对应的账号不存在，请重新登录")
    if not state["is_active"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="该账号已被停用，请重新登录")
    # 租户被停用等同于「组织下线」：该租户所有账号的旧 token 也立即失效。
    # 用 `is False` 而非 `not`，兼容测试里缺少该字段的旧状态替身。
    if state.get("tenant_active") is False:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="所属组织已停用，请重新登录")

    # token_version 不一致 = 改密 / 禁用 / 角色变更 / 主动登出后签发的旧 token。
    # 旧 token 没有 ver 声明时按 0 处理，保证升级前的正常登录态不被误杀。
    try:
        token_version = int(payload.get("ver", 0))
    except (TypeError, ValueError):
        token_version = 0
    if token_version != int(state.get("token_version") or 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="登录状态已失效，请重新登录")

    # 后台强制改密：只看前端路由守卫是不够的——直接调用 API 就能绕过。
    # 改密 / 注销 / 个人资料 / 邀请预览属于改密期间的必要操作，放行。
    if state.get("must_change_password"):
        path = request.url.path
        if not any(path.startswith(p) for p in _MUST_CHANGE_ALLOWED_PREFIXES):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="请先修改初始密码后再使用其他功能",
            )

    return {
        "user_id": user_id,
        "username": state["username"] or payload.get("username", ""),
        # 角色取库内值而非 JWT 值：降级（teacher -> student）随缓存 TTL 收敛，
        # 避免「旧 token 仍是教师」继续通过 require_teacher。
        "role": state["role"] or payload.get("role", ""),
        # NULL = 平台管理员（跨租户）
        "tenant_id": state.get("tenant_id"),
    }


def require_teacher(current_user: dict = Depends(get_current_user)) -> dict:
    """要求教师角色；学生访问返回 403"""
    if current_user["role"] != "teacher":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限：仅教师可执行此操作")
    return current_user


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    """要求管理员角色（三档校验：JWT 有效 -> 用户仍存在且启用 -> 角色仍为 admin）。

    返回的 dict 额外带上 username：审计日志需要操作人姓名，避免每个端点再查一次。
    任一环节不满足均抛 403（而非 401）——身份是有效的，只是权限不足；
    401 由 get_current_user 负责，前端拦截器对 401 会清 token 跳登录，
    若这里复用 401，被降级的管理员会被误判为「登录过期」而反复跳登录页。
    """
    user_id = current_user["user_id"]
    db_user = sql_db.get_user_by_id(user_id)
    if not db_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限：账号不存在")
    if not db_user.get("is_active", 1):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限：账号已被停用")
    if db_user.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="无权限：仅管理员可执行此操作")
    return {
        "user_id": user_id,
        "username": db_user.get("username") or current_user.get("username", ""),
        "role": "admin",
        # 租户归属：NULL = 平台管理员（可跨租户管理）；非 NULL 表示仅限该租户。
        # 租户管理类端点统一用 require_platform_admin 再加一道闸。
        "tenant_id": db_user.get("tenant_id"),
    }


def require_platform_admin(current_user: dict = Depends(require_admin)) -> dict:
    """要求平台管理员（tenant_id 为 NULL）。

    当前所有 admin 由 `set_user_role` 提升时都会把 tenant_id 置 NULL，因此正常
    路径下等价于 require_admin；但直接写库或未来引入「租户管理员」后，这一层
    能防止租户级管理员跨租户管理租户/用户/课程。
    """
    if current_user.get("tenant_id") is not None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="无权限：仅平台管理员可管理租户")
    return current_user
