"""管理员端 API（平台治理 / 用户管理 / 课程治理 / 资源管理 / 系统监控 / 审计日志）

权限边界：本模块**每一个**端点都挂 Depends(require_admin)。
不是在路由前缀上挂一次就完事——每个处理函数都显式声明依赖，这样新增端点时
漏挂权限会立刻表现为「没有 admin 变量可用」而不是静默变成公开接口。

设计取舍：
- 管理员**不做**教学工作：这里没有「改知识点」「改学习记录」「替学生完成任务」的接口。
  管理员看得到全平台数据，但课程内容的变更一律留给课程教师（见 admin_service 的模块注释）；
- 需要 IP / User-Agent 的写操作统一接收 Request，交给 AdminService.write_audit 落审计表。
"""
from fastapi import APIRouter, Depends, Request

from ..core import backup, observability
from ..core.dependencies import require_admin, require_platform_admin
from ..core.response import success, error
from ..services.admin_service import AdminService
from ..schemas.admin import (
    UserUpdate,
    RoleUpdate,
    ResetPassword,
    GovernanceAction,
    TransferCourse,
    InviteCodeCreate,
    TenantCreate,
    TenantAssign,
)

router = APIRouter(prefix="/api/v1/admin", tags=["管理员端"])


def _reply(result: dict, message: str = None) -> dict:
    """service 契约 -> 统一响应（失败时保留 service 给的错误码）"""
    if result["ok"]:
        return success(result["data"], message or result.get("message", "success"))
    return error(result["code"], result["message"])


# 请求体见 app/schemas/admin.py。


# ---------- 工作台 ----------


@router.get("/dashboard")
def admin_dashboard(days: int = 14, admin: dict = Depends(require_admin)):
    """管理员工作台总览：平台计数、角色分布、治理概览、系统状态摘要、最近活动"""
    return _reply(AdminService.dashboard(days=days))


@router.get("/usage")
def admin_usage(days: int = 14, group_by: str = "operation",
                admin: dict = Depends(require_admin)):
    """AI token 用量：总量 + 按场景/用户/课程分组 + 最近调用（只记录，不限额）"""
    return _reply(AdminService.usage_stats(days=days, group_by=group_by))


@router.get("/options")
def admin_options(admin: dict = Depends(require_admin)):
    """筛选下拉的可选项（教师列表 + 全平台课程）。

    单独一个接口的原因：用户管理 / 课程管理 / 资源管理三个页面的筛选器都要它，
    各自去拉一次全量列表既慢又会让筛选器依赖分页结果。
    """
    return _reply(AdminService.options())


# ---------- 租户管理 ----------
# 仅平台管理员（tenant_id 为 NULL）可管理租户与用户/课程的租户归属。


@router.get("/tenants")
def list_tenants(keyword: str = None, status: int = None,
                 page: int = 1, page_size: int = 20,
                 admin: dict = Depends(require_platform_admin)):
    """租户列表（关键词 / 状态筛选 / 分页 + 用户数/课程数统计）"""
    return _reply(AdminService.list_tenants(
        keyword=keyword, status=status, page=page, page_size=page_size))


@router.post("/tenants")
def create_tenant(body: TenantCreate, request: Request,
                  admin: dict = Depends(require_platform_admin)):
    """新建租户"""
    return _reply(AdminService.create_tenant(admin, body.code, body.name, request))


@router.post("/tenants/{tenant_id}/enable")
def enable_tenant(tenant_id: int, request: Request,
                  admin: dict = Depends(require_platform_admin)):
    """启用租户（该租户账号恢复登录与访问）"""
    return _reply(AdminService.set_tenant_status(admin, tenant_id, True, request))


@router.post("/tenants/{tenant_id}/disable")
def disable_tenant(tenant_id: int, request: Request,
                   admin: dict = Depends(require_platform_admin)):
    """停用租户（该租户全部账号的已登录会话在下一次请求即被拒绝）"""
    return _reply(AdminService.set_tenant_status(admin, tenant_id, False, request))


# ---------- 用户管理 ----------


@router.get("/users")
def list_users(keyword: str = None, role: str = None, status: str = None,
                     tenant_id: int = None,
                     page: int = 1, page_size: int = 20,
                     sort_by: str = None, sort_order: str = None,
                     admin: dict = Depends(require_admin)):
    """用户列表（搜索 / 角色 / 状态 / 租户筛选 / 排序 / 分页）"""
    return _reply(AdminService.list_users(
        keyword=keyword, role=role, status=status, tenant_id=tenant_id,
        page=page, page_size=page_size, sort_by=sort_by, sort_order=sort_order))


@router.put("/users/{user_id}/tenant")
def set_user_tenant(user_id: int, body: TenantAssign, request: Request,
                    admin: dict = Depends(require_platform_admin)):
    """调整用户所属租户（平台管理员不属于任何租户）"""
    return _reply(AdminService.set_user_tenant(
        admin, user_id, body.tenant_id, request))


@router.get("/users/{user_id}")
def get_user(user_id: int, admin: dict = Depends(require_admin)):
    """用户详情（资料 + 统计 + 所在课程 + 相关操作记录）。响应中不含密码哈希。"""
    return _reply(AdminService.get_user(user_id))


@router.put("/users/{user_id}")
def update_user(user_id: int, body: UserUpdate, request: Request,
                      admin: dict = Depends(require_admin)):
    """编辑用户资料（不含角色与状态）"""
    return _reply(AdminService.update_user(
        admin, user_id, body.model_dump(exclude_unset=True), request))


@router.post("/users/{user_id}/enable")
def enable_user(user_id: int, request: Request, admin: dict = Depends(require_admin)):
    """启用账号"""
    return _reply(AdminService.set_user_active(admin, user_id, True, request))


@router.post("/users/{user_id}/disable")
def disable_user(user_id: int, request: Request, admin: dict = Depends(require_admin)):
    """禁用账号（不删除其历史学习数据，仅拒绝登录）"""
    return _reply(AdminService.set_user_active(admin, user_id, False, request))


@router.put("/users/{user_id}/role")
def change_role(user_id: int, body: RoleUpdate, request: Request,
                      admin: dict = Depends(require_admin)):
    """修改用户角色（student / teacher / admin）"""
    return _reply(AdminService.set_user_role(admin, user_id, body.role, request))


@router.post("/users/{user_id}/reset-password")
def reset_password(user_id: int, request: Request,
                         body: ResetPassword = ResetPassword(),
                         admin: dict = Depends(require_admin)):
    """重置用户密码。

    安全约定：不读取也不展示任何原有密码；未指定新密码时服务端生成随机初始密码，
    **只在本次响应中返回一次**；审计日志只记录"重置了谁的密码"，绝不记录密码内容。
    """
    return _reply(AdminService.reset_password(admin, user_id, body.new_password, request))


@router.delete("/users/{user_id}")
def delete_user(user_id: int, request: Request, admin: dict = Depends(require_admin)):
    """删除用户（仅限无任何关联业务数据的账号；其余情况引导使用禁用）"""
    return _reply(AdminService.delete_user(admin, user_id, request))


# ---------- 教师注册邀请码 ----------


@router.get("/invite-codes")
def list_invite_codes(admin: dict = Depends(require_admin)):
    """教师注册邀请码列表（含已使用 / 已过期 / 已作废）。

    已使用的码不删：它是「谁是谁邀请进来的」的唯一凭据，删了教师来源就断了。
    """
    return _reply(AdminService.list_invite_codes())


@router.post("/invite-codes")
def create_invite_code(body: InviteCodeCreate, request: Request,
                             admin: dict = Depends(require_admin)):
    """签发一条教师注册邀请码（单次使用；valid_days=0 表示永久）"""
    return _reply(AdminService.create_invite_code(
        admin, body.note, body.valid_days, request))


@router.delete("/invite-codes/{invite_id}")
def revoke_invite_code(invite_id: int, request: Request,
                             admin: dict = Depends(require_admin)):
    """作废未使用的邀请码（已使用的不允许作废，否则丢失使用人追溯）"""
    return _reply(AdminService.revoke_invite_code(admin, invite_id, request))


# ---------- 课程管理 ----------


@router.get("/courses")
def list_courses(keyword: str = None, teacher_id: int = None, category: str = None,
                       is_public: int = None, status: int = None,
                       governance_status: str = None, tenant_id: int = None,
                       only_without_teacher: bool = False,
                       inactive_days: int = None, page: int = 1, page_size: int = 20,
                       sort_by: str = None, sort_order: str = None,
                       admin: dict = Depends(require_admin)):
    """全平台课程列表（对比教师端的「我的课程」）"""
    return _reply(AdminService.list_courses(
        keyword=keyword, teacher_id=teacher_id, category=category,
        is_public=is_public, status=status, governance_status=governance_status,
        tenant_id=tenant_id, only_without_teacher=only_without_teacher,
        inactive_days=inactive_days, page=page, page_size=page_size,
        sort_by=sort_by, sort_order=sort_order))


@router.put("/courses/{course_id}/tenant")
def set_course_tenant(course_id: int, body: TenantAssign, request: Request,
                      admin: dict = Depends(require_platform_admin)):
    """调整课程所属租户（负责人已有租户时必须与目标租户一致）"""
    return _reply(AdminService.set_course_tenant(
        admin, course_id, body.tenant_id, request))


@router.get("/courses/{course_id}")
def get_course(course_id: int, admin: dict = Depends(require_admin)):
    """课程详情（只读）：概览 + 成员 + 文档 + 图谱统计"""
    return _reply(AdminService.get_course(course_id))


@router.post("/courses/{course_id}/governance")
def course_governance(course_id: int, body: GovernanceAction, request: Request,
                            admin: dict = Depends(require_admin)):
    """课程治理：下架 / 恢复 / 归档 / 取消归档 / 关闭 / 重新开放"""
    return _reply(AdminService.set_course_governance(
        admin, course_id, body.action, body.note, request))


@router.post("/courses/{course_id}/transfer")
def transfer_course(course_id: int, body: TransferCourse, request: Request,
                          admin: dict = Depends(require_admin)):
    """转移课程负责人（原负责人保留为协作教师，不会连带失去课程访问权）"""
    return _reply(AdminService.transfer_course(admin, course_id, body.teacher_id, request))


@router.delete("/courses/{course_id}")
def delete_course(course_id: int, request: Request, confirm: bool = False,
                        admin: dict = Depends(require_admin)):
    """删除课程（级联清理图谱 / 文档 / 学习记录 / 收藏 / 题库 / 本地文件）。

    必须显式 confirm=true：删除课程的连带影响最大，不能因为「管理员点了删除」就跳过确认。
    """
    return _reply(AdminService.delete_course(admin, course_id, confirm, request))


# ---------- 课程治理工作台 ----------


@router.get("/governance")
def governance_overview(admin: dict = Depends(require_admin)):
    """治理工作台：自动挑出需要管理员介入的课程（已下架/已归档/无负责人/负责人被禁用/长期无活动/空课程）"""
    return _reply(AdminService.governance_overview())


# ---------- 资源管理 ----------


@router.get("/resources/documents")
def list_documents(keyword: str = None, course_id: int = None, file_type: str = None,
                         parse_status: str = None, extract_status: str = None,
                         uploader_id: int = None, page: int = 1, page_size: int = 20,
                         sort_by: str = None, sort_order: str = None,
                         admin: dict = Depends(require_admin)):
    """全平台文档资源列表（课程 → 文档 → 抽取状态）"""
    return _reply(AdminService.list_documents(
        keyword, course_id, file_type, parse_status, extract_status, uploader_id,
        page, page_size, sort_by, sort_order))


@router.delete("/resources/documents/{doc_id}")
def delete_document(doc_id: int, request: Request,
                          admin: dict = Depends(require_admin)):
    """删除文档资源（与教师端同一套完整性清理：图谱 → 向量 → 学习记录 → 收藏 → 题库 → 文件 → 记录）"""
    return _reply(AdminService.delete_document(admin, doc_id, request))


@router.get("/resources/extraction-tasks")
def list_extraction_tasks(course_id: int = None, status: str = None,
                                keyword: str = None, page: int = 1, page_size: int = 20,
                                admin: dict = Depends(require_admin)):
    """知识抽取任务监控（以文档的解析/抽取状态派生，不新建异步任务表）"""
    return _reply(AdminService.list_extraction_tasks(course_id, status, keyword,
                                                    page, page_size))


# ---------- 系统监控 ----------


@router.get("/system")
def system_status(admin: dict = Depends(require_admin)):
    """系统状态：各组件真实探测结果 + 运行指标 + 库表行数。

    探测不到的组件返回 available=false 并说明原因，不伪造「正常」。
    """
    return _reply(AdminService.system_status())


@router.get("/system/diagnostics")
def system_diagnostics(admin: dict = Depends(require_admin)):
    """运维诊断：日志配置与文件列表、最近异常、慢请求、当前运行指标（均为内存记录）。"""
    return success(observability.diagnostics())


@router.get("/system/logs")
def system_log_tail(name: str = None, lines: int = 100, admin: dict = Depends(require_admin)):
    """读取日志文件末尾若干行（只允许 LOG_DIR 内的日志文件，防目录穿越）。"""
    data = observability.read_log_tail(name, lines)
    if not data["ok"]:
        return error(2002, data["message"])
    return success(data)


# ---------- 数据库备份（P0：自动备份与恢复机制） ----------


@router.get("/backups")
def list_backups(admin: dict = Depends(require_admin)):
    """备份列表与配置（只读，不触发任何备份动作）。"""
    return success(backup.backup_status())


@router.post("/backups")
def create_backup(request: Request, admin: dict = Depends(require_admin)):
    """立即备份一次（SQLite 官方 backup API；MySQL 走 mysqldump），并写审计日志。"""
    result = backup.create_backup("manual")
    data = result.get("data") or {}
    AdminService.write_audit(
        admin, "backup.create", "backup", data.get("file"),
        result="success" if result["ok"] else "failure",
        detail=(data.get("file") or result.get("message") or "")[:500], request=request,
    )
    if result["ok"]:
        return success(data)
    return error(result["code"], result["message"])


# ---------- 审计日志 ----------


@router.get("/audit-logs")
def list_audit_logs(operator_id: int = None, action: str = None,
                          target_type: str = None, result: str = None,
                          keyword: str = None, start_time: str = None,
                          end_time: str = None, page: int = 1, page_size: int = 20,
                          admin: dict = Depends(require_admin)):
    """审计日志查询（时间 / 操作人 / 操作类型 / 目标类型 / 结果 / 关键词 + 分页）"""
    return _reply(AdminService.list_audit_logs(
        operator_id, action, target_type, result, keyword, start_time, end_time,
        page, page_size))
