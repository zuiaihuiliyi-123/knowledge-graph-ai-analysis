import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/LoginView.vue'

function readUser() {
  try {
    return JSON.parse(localStorage.getItem('kg_user') || 'null')
  } catch {
    return null
  }
}

function readRole() {
  return readUser()?.role
}

/** 按角色决定登录后的落点（学生进入今日学习，教师进入教学工作台，管理员进入管理工作台） */
function homeFor(role) {
  if (!role) return { name: 'login' }
  if (role === 'admin') return { path: '/admin' }
  if (role === 'student') return { name: 'study-home' }
  if (role === 'teacher') return { name: 'teaching-home' }
  return { path: '/course-center', query: { tab: 'mine' } }
}

// 管理员与教师/学生共用的页面：个人中心与修改密码对三种角色都成立
const SHARED_AUTHED_ROUTES = new Set(['profile', 'change-password'])

// 旧「学习路径推荐」链接：/student?tab=path，统一收敛到 /mastery。
// 只搬运新页面能够识别的上下文（课程、资料、目标知识点），不保留会造成歧义的 tab。
const LEGACY_PATH_QUERY_KEYS = ['course_id', 'document_id', 'goal', 'kp_id']
function legacyPathQuery(query) {
  const preserved = {}
  for (const key of LEGACY_PATH_QUERY_KEYS) {
    const value = query[key]
    if (value == null || value === '') continue
    preserved[key] = String(Array.isArray(value) ? value[0] : value)
  }
  return preserved
}

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'login',
      component: LoginView,
      meta: { title: '登录', public: true },
    },
    {
      // 注册：独立整页（与登录页同样的左右分栏布局），未登录可访问
      path: '/register',
      name: 'register',
      component: () => import('../views/RegisterView.vue'),
      meta: { title: '注册', public: true },
    },
    {
      // 无权限页：学生/教师误入管理员端时落到这里（不静默跳回首页，否则用户会以为自己点错了）
      path: '/403',
      name: 'forbidden',
      component: () => import('../views/ForbiddenView.vue'),
      meta: { title: '无权限' },
    },
    {
      // 根路径按角色分流（函数式 redirect 在导航时才求值，能读到最新角色）
      path: '/',
      redirect: () => homeFor(readRole()),
    },
    {
      path: '/messages', name: 'messages', meta: { title: '消息中心' },
      component: () => import('../views/MessagesView.vue'),
    },
    {
      path: '/mastery', name: 'mastery', meta: { title: '掌握度与路径' },
      component: () => import('../views/MasteryView.vue'),
    },
    {
      path: '/course-center/teaching',
      name: 'teaching-home',
      component: () => import('../views/TeachingHomeView.vue'),
      meta: { title: '教学工作台', teaching: true },
    },
    {
      path: '/teacher/assignments',
      name: 'assignments',
      component: () => import('../views/TeachingHomeView.vue'),
      meta: { title: '作业管理', teaching: true },
    },
    {
      path: '/teacher/assignments/:cid(\\d+)/:tid(\\d+)',
      name: 'assignment',
      component: () => import('../views/AssignmentView.vue'),
      meta: { title: '作业详情', teaching: true },
    },
    {
      // 教学管理已并入课程管理（/teacher?tab=academic&course_id=…），保留旧链接重定向
      path: '/teacher/academic',
      redirect: (to) => ({
        path: '/teacher',
        query: {
          tab: 'academic',
          course_id: to.query.course_id || to.query.course || undefined,
        },
      }),
    },
    {
      path: '/course-center/today',
      name: 'study-home',
      component: () => import('../views/StudyHomeView.vue'),
      meta: { title: '今日学习' },
    },
    {
      // 学生端：在线考试与限时测验、课堂签到与互动、作业请假
      path: '/course-center/academic',
      name: 'student-academic',
      component: () => import('../views/StudentAcademicView.vue'),
      meta: { title: '考试与课堂' },
    },
    {
      // 课程中心：教师 / 学生共用（我的课程 / 发现课程 / 加入课程）
      path: '/course-center',
      name: 'course-center',
      component: () => import('../views/CourseCenterView.vue'),
      meta: { title: '课程中心' },
    },
    {
      // 课程邀请落地页：独立整页（未加入前不应看到侧边栏与其它课程入口）
      // public: true —— 受邀用户大多尚未登录，必须先能打开邀请页看到课程信息，
      // 再引导登录/注册并回到本页；否则「点链接 → 被送去登录 → token 丢失」。
      path: '/invite/:token',
      name: 'invite',
      component: () => import('../views/InviteLandingView.vue'),
      meta: { title: '课程邀请', public: true },
    },
    {
      // 登录页「加课码 / 邀请链接」入口的兜底：没有 token 时去课程中心的加入页
      path: '/invite',
      redirect: { path: '/course-center', query: { tab: 'join' } },
    },
    {
      // 修改密码：独立整页（从个人中心跳转）
      path: '/change-password',
      name: 'change-password',
      component: () => import('../views/ChangePasswordView.vue'),
      meta: { title: '修改密码' },
    },
    {
      // 个人中心：教师 / 学生 / 管理员共用（管理员复用同一个页面，不另做一份）
      path: '/profile',
      name: 'profile',
      component: () => import('../views/ProfileView.vue'),
      meta: { title: '个人中心' },
    },
    {
      path: '/dashboard',
      name: 'dashboard',
      component: () => import('../views/DashboardView.vue'),
      meta: { title: '数据总览' },
    },
    // 教师/学生工作台体积很大（且会静态依赖 G6、ECharts），必须按路由懒加载；
    // 若在此静态导入，登录页首屏会连同这些重型依赖一起下载。
    {
      path: '/teacher',
      name: 'teacher',
      component: () => import('../views/TeacherView.vue'),
      meta: { title: '课程管理' },
    },
    {
      path: '/student',
      name: 'student',
      component: () => import('../views/StudentView.vue'),
      meta: { title: '学习空间' },
      // 历史书签 / 旧侧栏链接：学习路径推荐已并入「掌握度与路径」，跳转时保留课程等上下文。
      beforeEnter: (to) => (to.query.tab === 'path'
        ? { name: 'mastery', query: legacyPathQuery(to.query) }
        : true),
    },
    {
      // 文档在线阅读器：独立整页（不走主框架布局），需要高度占满屏幕
      // query: course_id（用于文档信息与知识点）
      //        from（teacher / teacher-graph / student，决定「返回」去向，
      //              见 DocumentReaderView 的 goBack：分别为课程文档列表 / 图谱管理 / 学生文档列表）
      path: '/reader/:docId',
      name: 'reader',
      component: () => import('../views/DocumentReaderView.vue'),
      meta: { title: '文档阅读' },
    },

    // ---- 管理员端（meta.admin 是路由守卫唯一依据；真正的权限判定在后端 require_admin） ----
    {
      path: '/admin',
      name: 'admin',
      component: () => import('../views/admin/AdminDashboardView.vue'),
      meta: { title: '管理工作台', admin: true },
    },
    {
      path: '/admin/users',
      name: 'admin-users',
      component: () => import('../views/admin/AdminUsersView.vue'),
      meta: { title: '用户管理', admin: true },
    },
    {
      path: '/admin/courses',
      name: 'admin-courses',
      component: () => import('../views/admin/AdminCoursesView.vue'),
      meta: { title: '课程管理', admin: true },
    },
    {
      // 租户管理：组织/学校级隔离，仅平台管理员可操作
      path: '/admin/tenants',
      name: 'admin-tenants',
      component: () => import('../views/admin/AdminTenantsView.vue'),
      meta: { title: '租户管理', admin: true },
    },
    {
      path: '/admin/resources',
      name: 'admin-resources',
      component: () => import('../views/admin/AdminResourcesView.vue'),
      meta: { title: '资源管理', admin: true },
    },
    {
      path: '/admin/governance',
      name: 'admin-governance',
      component: () => import('../views/admin/AdminGovernanceView.vue'),
      meta: { title: '课程治理', admin: true },
    },
    {
      path: '/admin/system',
      name: 'admin-system',
      component: () => import('../views/admin/AdminSystemView.vue'),
      meta: { title: '系统监控', admin: true },
    },
    {
      path: '/admin/audit-logs',
      name: 'admin-audit-logs',
      component: () => import('../views/admin/AdminAuditLogsView.vue'),
      meta: { title: '审计日志', admin: true },
    },
    {
      // 文档级知识融合：候选审核 / 应用 / 撤销，全部按 document_id 隔离
      path: '/admin/fusion',
      name: 'admin-fusion',
      component: () => import('../views/admin/AdminFusionView.vue'),
      meta: { title: '知识融合', admin: true },
    },
    {
      // 404 兜底：手误地址不再得到空白页
      path: '/:pathMatch(.*)*',
      name: 'not-found',
      component: () => import('../views/NotFoundView.vue'),
      meta: { title: '页面不存在', public: true },
    },
  ],
})

// 路由守卫：未登录访问受保护页 → 跳登录并携带回跳地址；已登录访问登录页 → 按角色回首页
router.beforeEach((to) => {
  const token = localStorage.getItem('kg_token')
  const user = readUser()
  const role = user?.role
  if (!to.meta?.public && !token) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  // 已登录用户不应再看到登录 / 注册页
  if ((to.name === 'login' || to.name === 'register') && token && role) {
    return homeFor(role)
  }

  // 首次登录强制改密：引导账号的随机密码、以及被管理员重置过密码的账号，
  // 在改密之前只能停留在「修改密码」页。前端守卫负责把人引导到正确页面，
  // 后端 get_current_user 同时会拦截其他业务接口（403），两层都生效。
  if (token && user?.must_change_password && to.name !== 'change-password'
      && !to.meta?.public) {
    return { name: 'change-password', query: { forced: '1' } }
  }

  if (to.meta.teaching && role !== 'teacher') return homeFor(role)
  if (to.name === 'messages' && role === 'admin') return homeFor(role)
  if (['study-home','mastery','student-academic'].includes(to.name) && role !== 'student') return homeFor(role)

  // 管理员端：仅 admin 可进；学生 / 教师落到 /403（不是静默跳回自己首页，
  // 否则用户点了管理员链接却"什么都没发生"，无法判断是权限问题还是页面出错）
  if (to.meta?.admin && role !== 'admin') {
    return { name: 'forbidden' }
  }
  // 反向：管理员不该进教师 / 学生学习界面（管理员不属于任何课程，进去只会看到空列表）
  if (role === 'admin' && !to.meta?.admin && !to.meta?.public
      && !SHARED_AUTHED_ROUTES.has(to.name)) {
    return { name: 'admin' }
  }

  // 学生访问教师专属页（数据总览 / 教师端课程管理）→ 转「学习总览」驾驶舱，
  // 避免学生误入教师界面看到「新建课程」等按钮后触发「仅教师可操作」权限报错。
  //
  // 注意：这里按【路由 name】精确匹配，因此课程中心 / 个人中心 / 邀请落地页
  // 这三个教师与学生共用的页面不会被拦截，无需额外的 meta.roles 机制。
  if (role === 'student' && (to.name === 'dashboard' || to.name === 'teacher')) {
    return { path: '/student', query: { tab: 'overview' } }
  }
})

router.afterEach((to) => {
  if (to.meta?.title) {
    document.title = `${to.meta.title} - 智育数据 · 课程知识图谱系统`
  }
})

export default router
