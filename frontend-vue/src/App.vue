<template>
  <el-config-provider :locale="zhCn">
  <!-- 独立整页路由（登录 / 注册 / 邀请落地 / 文档阅读器）不套主框架，做到真正全屏 -->
  <router-view v-if="isStandalone" v-slot="{ Component }">
    <transition name="page" mode="out-in">
      <component :is="Component" />
    </transition>
  </router-view>

  <el-container v-else class="app-shell" :class="{ 'nav-open': mobileNavOpen }">
    <!-- 无障碍：键盘用户第一个 Tab 即可跳到主要内容，避免逐个穿过整条侧栏导航 -->
    <a class="skip-link" href="#main-content" @click.prevent="focusMain">跳到主要内容</a>

    <!-- 移动端抽屉遮罩：点击关闭；桌面端不渲染 -->
    <div v-if="isMobile && mobileNavOpen" class="nav-scrim" aria-hidden="true" @click="closeMobileNav()" />

    <el-aside
      id="app-sidebar"
      ref="sidebarRef"
      :class="{
        collapsed: !isMobile && store.sidebarCollapsed,
        'is-mobile': isMobile,
        'is-open': isMobile && mobileNavOpen,
      }"
      :width="asideWidth"
      :role="isMobile ? 'dialog' : undefined"
      :aria-modal="isMobile ? 'true' : undefined"
      :aria-label="isMobile ? '主导航菜单' : undefined"
      :inert="isMobile && !mobileNavOpen"
      class="app-sidebar"
      @keydown="onSidebarKeydown"
    >
      <!-- 移动端抽屉关闭按钮 -->
      <button v-if="isMobile" type="button" class="sidebar-close-btn" aria-label="关闭导航菜单" @click="closeMobileNav()">
        <el-icon><Close /></el-icon>
      </button>

      <!-- 品牌区（点击回到当前角色的首页：管理员→工作台，其余→课程中心） -->
      <router-link :to="homePath" class="brand" aria-label="智育数据 首页">
        <div class="brand-logo"><BrandMark :size="30" /></div>
        <div v-show="!store.sidebarCollapsed" class="brand-text">
          <div class="brand-name">智育数据</div>
          <div class="brand-sub">课程知识图谱智能系统</div>
        </div>
      </router-link>

      <!-- 用户信息：点头像/姓名展开账号菜单（个人中心 / 退出登录），符合常见账号交互习惯 -->
      <el-dropdown
        v-show="!store.sidebarCollapsed"
        class="sidebar-user-menu"
        trigger="click"
        placement="bottom-start"
        popper-class="user-menu-popper"
        @command="onUserCommand"
      >
        <button type="button" class="sidebar-user" :class="{ 'is-menu': store.isLoggedIn }" :aria-label="`账号菜单：${store.displayName}`">
          <div class="user-avatar" :class="store.role">
            <img
              v-if="showAvatar"
              :src="store.avatarUrl"
              class="user-avatar-img"
              alt=""
              @error="avatarFailed = true"
            />
            <template v-else>{{ avatarText }}</template>
          </div>
          <div class="user-meta">
            <div class="user-name" :title="store.displayName">{{ store.displayName }}</div>
            <div class="user-role" :class="store.role">{{ roleText }}</div>
          </div>
          <el-icon v-if="store.isLoggedIn" class="user-caret"><ArrowDown /></el-icon>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="profile" :icon="User">个人中心</el-dropdown-item>
            <el-dropdown-item command="password" :icon="Lock">修改密码</el-dropdown-item>
            <el-dropdown-item
              v-if="store.isLoggedIn"
              command="logout"
              :icon="SwitchButton"
              divided
            >
              退出登录
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
      <!-- 折叠态：只剩头像，同样点击展开同一套账号菜单 -->
      <el-dropdown
        v-show="store.sidebarCollapsed"
        class="sidebar-user-menu"
        trigger="click"
        placement="right-start"
        popper-class="user-menu-popper"
        @command="onUserCommand"
      >
        <div class="sidebar-user-collapsed">
          <div class="user-avatar small" :class="store.role">
            <img
              v-if="showAvatar"
              :src="store.avatarUrl"
              class="user-avatar-img"
              alt=""
              @error="avatarFailed = true"
            />
            <template v-else>{{ avatarText }}</template>
          </div>
        </div>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item command="profile" :icon="User">个人中心</el-dropdown-item>
            <el-dropdown-item command="password" :icon="Lock">修改密码</el-dropdown-item>
            <el-dropdown-item
              v-if="store.isLoggedIn"
              command="logout"
              :icon="SwitchButton"
              divided
            >
              退出登录
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>

      <!-- 导航菜单 -->
      <el-menu
        :default-active="activeMenu"
        :collapse="!isMobile && store.sidebarCollapsed"
        :collapse-transition="false"
        class="sidebar-menu"
        aria-label="主菜单"
        router
        @select="onMenuSelect"
      >
        <template v-for="item in menuItems" :key="item.path">
          <el-sub-menu v-if="item.children" :index="item.path">
            <template #title>
              <el-icon><component :is="item.icon" /></el-icon>
              <span>{{ item.title }}</span>
            </template>
            <el-menu-item
              v-for="child in item.children"
              :key="child.path"
              :index="child.path"
              class="sidebar-menu-item"
            >
              <el-icon><component :is="child.icon" /></el-icon>
              <template #title>{{ child.title }}</template>
            </el-menu-item>
          </el-sub-menu>
          <el-menu-item v-else :index="item.path" class="sidebar-menu-item">
            <el-icon><component :is="item.icon" /></el-icon>
            <template #title>{{ item.title }}</template>
          </el-menu-item>
        </template>
      </el-menu>

      <!-- 侧栏底部：后端健康状态 + 折叠按钮 -->
      <div class="sidebar-footer">
        <div v-show="!store.sidebarCollapsed" class="health-line">
          <span class="health-dot" :class="healthClass" />
          <span class="health-text">{{ healthText }}</span>
        </div>
        <el-button
          v-if="!isMobile"
          text
          class="collapse-btn"
          :title="store.sidebarCollapsed ? '展开侧栏' : '收起侧栏'"
          :aria-label="store.sidebarCollapsed ? '展开侧栏' : '收起侧栏'"
          :aria-expanded="store.sidebarCollapsed ? 'false' : 'true'"
          aria-controls="app-sidebar"
          @click="store.toggleSidebar()"
        >
          <el-icon>
            <Expand v-if="store.sidebarCollapsed" />
            <Fold v-else />
          </el-icon>
        </el-button>
      </div>
    </el-aside>

    <el-container class="main-container" :inert="isMobile && mobileNavOpen">
      <el-header class="app-header kg-glass" height="58px">
        <div class="header-left">
          <button
            v-if="isMobile"
            ref="menuBtnRef"
            type="button"
            class="mobile-menu-btn"
            aria-label="打开导航菜单"
            aria-controls="app-sidebar"
            :aria-expanded="mobileNavOpen ? 'true' : 'false'"
            @click="openMobileNav"
          >
            <el-icon><Menu /></el-icon>
          </button>
          <el-button v-if="!store.isAdmin" class="mobile-menu" text :icon="Menu"
            :aria-label="store.role === 'teacher' ? '打开教学导航' : '打开学习导航'" @click="navOpen = true" />
          <el-drawer v-model="navOpen" :title="store.role === 'teacher' ? '教学导航' : '学习导航'" direction="ltr" size="min(82vw, 320px)" append-to-body>
            <nav class="drawer-links">
              <router-link v-for="item in mobileLinks" :key="item.path" :to="item.path" @click="navOpen = false">
                <el-icon><component :is="item.icon" /></el-icon>{{ item.title }}
              </router-link>
            </nav>
          </el-drawer>
          <el-breadcrumb separator="/" class="app-breadcrumb">
            <el-breadcrumb-item :to="{ path: homePath }">{{ homeLabel }}</el-breadcrumb-item>
            <el-breadcrumb-item v-for="(c, i) in breadcrumbs" :key="i">{{ c }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="header-right">
          <span v-if="route.name !== 'study-home'" class="header-greet">
            <span class="greet-hi">{{ greetText }}</span>
            <b>{{ store.displayName }}</b>
          </span>
          <ThemeToggle class="header-theme" />
          <el-dropdown trigger="click" placement="bottom-end" popper-class="user-menu-popper" @command="onUserCommand">
            <button
              type="button"
              class="header-avatar user-avatar"
              :class="store.role"
              :title="store.displayName"
              :aria-label="`账号菜单：${store.displayName}`"
            >
              <img
                v-if="showAvatar"
                :src="store.avatarUrl"
                class="user-avatar-img"
                alt=""
                @error="avatarFailed = true"
              />
              <template v-else>{{ avatarText }}</template>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile" :icon="User">个人中心</el-dropdown-item>
                <el-dropdown-item
                  v-if="store.isLoggedIn"
                  command="logout"
                  :icon="SwitchButton"
                  divided
                >
                  退出登录
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>
      </el-header>

      <el-main id="main-content" class="app-main" tabindex="-1">
        <el-alert v-if="store.learningDemo" type="warning" :closable="false" show-icon
          title="独立演示版 · 可体验课程、练习与掌握度。图谱和智能问答请使用完整版。" />
        <router-view v-slot="{ Component }">
          <transition name="page" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
      </el-main>
    </el-container>

    <!-- 跨课工作台从资料直达对应问答，避免悬浮球遮挡和沿用上一门课。其余页面按课程上下文显示，
         教师端的选中态由 TeacherView 同步写入。 -->
    <AIChatWidget v-if="!store.learningDemo && store.isLoggedIn && !['study-home','mastery','messages'].includes(route.name) && !route.meta.teaching" />
  </el-container>
  </el-config-provider>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import {
  HomeFilled, DataAnalysis, Reading, User, UserFilled, EditPen, Notebook, Compass, Fold, Expand, SwitchButton, Share,
  Lock, Folder, Monitor, Document, Guide, Star, Connection, ChatDotRound, ArrowDown,
  Menu, Close,
  OfficeBuilding, Bell, Aim, School, Calendar,
} from '@element-plus/icons-vue'
import { useMediaQuery } from './composables/useMediaQuery'
import { useAppStore } from './stores/app'
import { api } from './api'
import BrandMark from './components/BrandMark.vue'
import ThemeToggle from './components/ThemeToggle.vue'
import { useTheme } from './composables/useTheme'

const store = useAppStore()
const route = useRoute()
const router = useRouter()
const AIChatWidget = defineAsyncComponent(() => import('./components/AIChatWidget.vue'))
useTheme()

/* ============ 响应式布局：手机/窄屏使用抽屉式导航 ============ */
// ≤900px 视为移动端：侧栏脱离文档流，改为可开合的抽屉。
const isMobile = useMediaQuery('(max-width: 900px)')
const mobileNavOpen = ref(false)
const sidebarRef = ref(null)
const menuBtnRef = ref(null)

const asideWidth = computed(() => {
  if (isMobile.value) return 'min(84vw, 288px)'
  return store.sidebarCollapsed ? '64px' : '232px'
})

function sidebarEl() {
  return sidebarRef.value?.$el || sidebarRef.value || null
}

function focusMain() {
  document.getElementById('main-content')?.focus()
}

function openMobileNav() {
  if (!isMobile.value) return
  mobileNavOpen.value = true
  nextTick(() => {
    const root = sidebarEl()
    const first = root?.querySelector('.sidebar-close-btn, .sidebar-menu a, .sidebar-menu button')
    if (first) first.focus()
    else root?.focus?.()
  })
}

/**
 * 关闭移动端抽屉。restoreFocus=true 时把焦点还给顶栏的菜单按钮，
 * 避免关闭后焦点落在 body 上、键盘用户丢失位置。
 */
function closeMobileNav(restoreFocus = true) {
  if (!mobileNavOpen.value) return
  mobileNavOpen.value = false
  if (restoreFocus && isMobile.value) nextTick(() => menuBtnRef.value?.focus())
}

/** 移动端选中菜单项后收起抽屉，并把焦点交给主内容（路由跳转由 el-menu 的 router 模式完成） */
function onMenuSelect() {
  if (!isMobile.value || !mobileNavOpen.value) return
  closeMobileNav(false)
  nextTick(() => document.getElementById('main-content')?.focus())
}

/** 抽屉打开时：Esc 关闭；Tab 在抽屉内循环（简易焦点陷阱） */
function onSidebarKeydown(event) {
  if (!isMobile.value || !mobileNavOpen.value) return
  if (event.key === 'Escape') {
    event.stopPropagation()
    closeMobileNav()
    return
  }
  if (event.key !== 'Tab') return
  const root = sidebarEl()
  if (!root) return
  const items = Array.from(
    root.querySelectorAll('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'),
  ).filter((el) => el.offsetParent !== null)
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  if (event.shiftKey && (document.activeElement === first || !root.contains(document.activeElement))) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

// 路由切换后自动收起抽屉（不抢焦点，让页面本身接管焦点）
watch(() => route.fullPath, () => closeMobileNav(false))
// 视口回到桌面尺寸时重置抽屉状态，防止残留遮罩
watch(isMobile, (mobile) => {
  if (!mobile) mobileNavOpen.value = false
})

// 这些路由自带整页布局，不显示侧边栏 / 顶栏 / 全局 AI 悬浮球
const STANDALONE_ROUTES = new Set(['login', 'register', 'invite', 'reader', 'not-found'])
const isStandalone = computed(() => STANDALONE_ROUTES.has(route.name))

const teacherMenu = [
  { path: '/course-center/teaching', title: '教学工作台', icon: HomeFilled },
  { path: '/messages', title: '消息中心', icon: Bell },
  { path: '/teacher/assignments', title: '作业管理', icon: Reading },
  { path: '/teacher/academic', title: '教学管理', icon: School },
  { path: '/course-center', title: '课程中心', icon: Folder },
  { path: '/dashboard', title: '数据总览', icon: DataAnalysis },
  { path: '/teacher', title: '课程管理', icon: EditPen },
  { path: '/teacher?tab=preview', title: '图谱管理', icon: Share },
  { path: '/teacher?tab=questions', title: '题库管理', icon: Notebook },
  { path: '/teacher?tab=grading', title: '主观题批改', icon: EditPen },
  { path: '/profile', title: '个人中心', icon: User },
]
const navOpen = ref(false)
const studentMenu = [
  { path: '/course-center/today', title: '今日学习', icon: HomeFilled },
  { path: '/course-center/academic', title: '考试与课堂', icon: Calendar },
  { path: '/messages', title: '消息中心', icon: Bell },
  { path: '/mastery', title: '掌握度与路径', icon: Aim },
  { path: '/course-center', title: '课程中心', icon: Folder },
  { path: '/student', title: '学习总览', icon: DataAnalysis },
  {
    // 学习空间分组：课程文档/图谱浏览/做题练习是学习空间内的 Tab，
    // 收进子菜单避免与「学习总览」平铺混淆（index 仅作唯一标识，不参与跳转）
    path: '/student-space',
    title: '学习空间',
    icon: Compass,
    children: [
      { path: '/student?tab=documents', title: '课程文档', icon: Reading },
      { path: '/student?tab=browse', title: '图谱浏览', icon: Compass },
      { path: '/student?tab=qa', title: '智能问答', icon: ChatDotRound },
      { path: '/student?tab=path', title: '学习路径推荐', icon: Guide },
      { path: '/student?tab=favorites', title: '收藏夹', icon: Star },
      { path: '/student?tab=practice', title: '做题练习', icon: Notebook },
    ],
  },
  { path: '/profile', title: '个人中心', icon: User },
]
const mobileLinks = computed(() => menuItems.value.flatMap((item) => item.children || [item]))
// 管理员导航：平台治理 / 用户管理 / 课程管理 / 资源管理 / 课程治理 / 系统监控 / 审计日志
// 刻意不含「课程中心」——管理员不参与教学，其课程视图是 /admin/courses（全平台课程）
const adminMenu = [
  { path: '/admin', title: '工作台', icon: HomeFilled },
  { path: '/admin/users', title: '用户管理', icon: UserFilled },
  { path: '/admin/tenants', title: '租户管理', icon: OfficeBuilding },
  { path: '/admin/courses', title: '课程管理', icon: Reading },
  { path: '/admin/resources', title: '资源管理', icon: Folder },
  { path: '/admin/fusion', title: '知识融合', icon: Connection },
  { path: '/admin/governance', title: '课程治理', icon: Compass },
  { path: '/admin/system', title: '系统监控', icon: Monitor },
  { path: '/admin/audit-logs', title: '审计日志', icon: Document },
  { path: '/profile', title: '个人中心', icon: User },
]
const menuItems = computed(() => {
  if (store.role === 'admin') return adminMenu
  const menu = store.role === 'teacher' ? teacherMenu : studentMenu
  if (!store.learningDemo) return menu
  const available = item => !['/teacher?tab=preview', '/student?tab=browse', '/student?tab=qa', '/student?tab=path'].includes(item.path)
  return menu.filter(available).map(item => item.children
    ? { ...item, children: item.children.filter(available) } : item)
})

// 收藏的旧链接也应回到可用页面，避免演示版停留在隐藏的标签页。
watch(() => [store.learningDemo, route.path, route.query.tab], ([demo, path, tab]) => {
  if (!demo) return
  if (path === '/student' && ['qa', 'browse', 'path'].includes(tab)) {
    router.replace({ path, query: { ...route.query, tab: 'documents' } })
  } else if (path === '/teacher' && ['preview', 'edit'].includes(tab)) {
    router.replace({ path, query: { ...route.query, tab: 'courses' } })
  }
}, { immediate: true })

const activeMenu = computed(() => {
  if (route.name === 'assignment') return '/teacher/assignments'
  if (route.path === '/teacher') {
    if (route.query.tab === 'questions') return '/teacher?tab=questions'
    if (route.query.tab === 'grading') return '/teacher?tab=grading'
    if (route.query.tab === 'preview' || route.query.tab === 'edit') return '/teacher?tab=preview'
    return '/teacher'
  }
  if (route.path === '/student') {
    const map = {
      documents: '/student?tab=documents', browse: '/student?tab=browse', qa: '/student?tab=qa',
      path: '/student?tab=path', favorites: '/student?tab=favorites', practice: '/student?tab=practice',
    }
    return map[route.query.tab] || '/student'
  }
  return route.path
})

// 面包屑与品牌区/首页链接的目标都随角色变化：管理员的"首页"是 /admin 而不是课程中心
const homePath = computed(() => store.role === 'student' ? '/course-center/today' : store.isAdmin ? '/admin' : '/course-center/teaching')
const homeLabel = computed(() => (store.role === 'admin' ? '工作台' : '首页'))

const breadcrumbs = computed(() => {
  if (route.name === 'assignment') return ['作业管理', '作业详情']
  const map = {
    '/messages': ['消息中心'],
    '/mastery': ['掌握度与路径'],
    '/teacher/assignments': ['作业管理'],
    '/teacher/academic': ['教学管理'],
    '/course-center/teaching': ['教学工作台'],
    '/course-center/today': ['今日学习'],
    '/course-center/academic': ['考试与课堂'],
    '/dashboard': ['数据总览'],
    '/teacher': ['课程管理', route.query.tab ? tabTitle(route.query.tab) : '我的课程'],
    '/student': ['学习空间', route.query.tab ? studentTabTitle(route.query.tab) : '学习总览'],
    '/course-center': ['课程中心'],
    '/profile': ['个人中心'],
    '/reader': ['文档阅读'],
    '/403': ['无权限'],
    '/admin': ['管理工作台'],
    '/admin/users': ['用户管理'],
    '/admin/tenants': ['租户管理'],
    '/admin/courses': ['课程管理'],
    '/admin/resources': ['资源管理'],
    '/admin/fusion': ['知识融合'],
    '/admin/governance': ['课程治理'],
    '/admin/system': ['系统监控'],
    '/admin/audit-logs': ['审计日志'],
  }
  return map[route.path] || []
})
function tabTitle(t) {
  return { courses: '我的课程', documents: '课程文档', preview: '图谱管理', edit: '图谱管理', monitor: '教学监测', questions: '题库管理', grading: '主观题批改', members: '学生管理' }[t] || ''
}
function studentTabTitle(t) {
  return { overview: '学习总览', documents: '课程文档', browse: '图谱浏览', qa: '智能问答', path: '学习路径推荐', favorites: '收藏夹', practice: '做题练习' }[t] || ''
}

// 无头像时回退的首字母：取自侧栏展示的同一个名字（昵称 > 真实姓名 > 用户名），
// 与 ProfileView 的 initial 保持一致，避免「显示小智、字母却是 E」的错位
const avatarText = computed(() => (store.displayName || 'U').slice(0, 1).toUpperCase())
// 真实头像优先，无头像或图片加载失败时回退到上面的首字母色块
const avatarFailed = ref(false)
const showAvatar = computed(() => !!store.avatarUrl && !avatarFailed.value)
// 更换头像后 avatarUrl 会带新的版本号（?v=时间戳），此时重置失败标记再试一次
watch(() => store.avatarUrl, () => { avatarFailed.value = false })
const roleText = computed(() => ({ teacher: '教师', student: '学生', admin: '管理员' }[store.role] || '学生'))
const greetText = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 12) return '早上好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
})

const healthClass = computed(() => {
  if (store.healthChecking) return 'checking'
  if (store.learningDemo && store.backendOnline) return 'limited'
  return store.backendOnline ? 'online' : 'offline'
})
const healthText = computed(() => {
  if (store.healthChecking) return '服务检测中…'
  if (store.learningDemo && store.backendOnline) return '独立演示 · 功能受限'
  return store.backendOnline ? '后端服务在线' : '后端服务未连接'
})

async function handleLogout() {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', { type: 'warning' })
    // 服务端吊销：递增 token_version，即使 token 被复制也无法继续使用。
    // 网络失败也继续本地登出，不能把用户困在已登录状态。
    try { await api.logout() } catch { /* token 已失效或网络不可用时忽略 */ }
    store.logout()
    await router.replace('/login')
  } catch { /* 取消 */ }
}

// 账号菜单：侧栏用户块与顶栏头像共用同一套命令，退出登录不再是一个没有文字的图标按钮
function onUserCommand(command) {
  if (command === 'profile') router.push('/profile')
  else if (command === 'password') router.push('/profile?tab=password')
  else if (command === 'logout') handleLogout()
}

onMounted(() => {
  // 平板横屏（901–1200px）：用户没保存过侧栏偏好时自动收起为图标栏，给内容让出宽度。
  // 不写 localStorage，避免覆盖用户在桌面端的折叠偏好。
  if (!isMobile.value && window.innerWidth <= 1200 && localStorage.getItem('kg_sidebar_collapsed') === null) {
    store.setSidebarCollapsed(true, false)
  }
  if (store.isLoggedIn) {
    store.fetchProfile().catch(() => {})
    store.checkHealth().catch(() => {})
  }
})
</script>

<style scoped>
.app-shell {
  height: 100vh;
  height: 100dvh;
}

/* 跳到主要内容：默认移出视口，键盘聚焦时出现在左上角 */
.skip-link {
  position: fixed;
  top: -100px;
  left: 12px;
  z-index: 3000;
  padding: 10px 16px;
  border-radius: 10px;
  background: #fff;
  color: var(--brand-700);
  font-size: 14px;
  font-weight: 600;
  text-decoration: none;
  box-shadow: var(--shadow-float);
  transition: top .15s ease;
}
.skip-link:focus {
  top: 12px;
}

/* 移动端抽屉关闭按钮（选择器需压过下方的 .app-sidebar > * 定位规则） */
.app-sidebar > .sidebar-close-btn {
  position: absolute;
  top: 20px;
  right: 12px;
  z-index: 2;
  width: 36px;
  height: 36px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  border-radius: 10px;
  background: rgba(255,255,255,.08);
  color: #dfe6ff;
  cursor: pointer;
  font-size: 16px;
}
.sidebar-close-btn:hover {
  background: rgba(255,255,255,.18);
  color: #fff;
}

/* ============ 侧边栏 ============ */
.app-sidebar {
  position: relative;
  background:
    radial-gradient(120% 60% at 20% 0%, rgba(91, 141, 239, .22) 0%, transparent 55%),
    radial-gradient(120% 80% at 100% 100%, rgba(139, 92, 246, .16) 0%, transparent 50%),
    linear-gradient(180deg, #121a3d 0%, #0c1230 100%);
  transition: width .28s cubic-bezier(.22,.8,.36,1);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-right: 1px solid rgba(255,255,255,.05);
  z-index: 20;
}
.app-sidebar::before {
  /* 细网格纹理 */
  content: '';
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255,255,255,.025) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255,255,255,.025) 1px, transparent 1px);
  background-size: 26px 26px;
  pointer-events: none;
}
.app-sidebar > * { position: relative; z-index: 1; }

/* 品牌 */
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 18px 18px 14px;
  cursor: pointer;
  text-decoration: none;
  border-radius: 12px;
}
.brand:focus-visible {
  outline: 2px solid #8fb0ff;
  outline-offset: -2px;
}
.brand-logo {
  width: 38px;
  height: 38px;
  border-radius: 11px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #5b8def, #8b5cf6);
  box-shadow: 0 6px 16px -4px rgba(91, 141, 239, .6), inset 0 1px 0 rgba(255,255,255,.25);
  flex-shrink: 0;
}
.brand-text { min-width: 0; }
.brand-name {
  color: #fff;
  font-size: 16px;
  font-weight: 700;
  letter-spacing: 1px;
  line-height: 1.2;
}
.brand-sub {
  color: rgba(200, 208, 238, .55);
  font-size: 10px;
  margin-top: 2px;
  white-space: nowrap;
}

/* 用户块：整体作为账号菜单触发器 */
.sidebar-user-menu { display: block; }
.sidebar-user {
  margin: 4px 12px 12px;
  padding: 10px;
  width: calc(100% - 24px);
  display: flex;
  align-items: center;
  gap: 9px;
  border-radius: 12px;
  background: rgba(255,255,255,.05);
  border: 1px solid rgba(255,255,255,.07);
  font-family: inherit;
  text-align: left;
  color: inherit;
  transition: background .2s ease, border-color .2s ease;
}
.sidebar-user.is-menu { cursor: pointer; }
.sidebar-user.is-menu:hover {
  background: rgba(255,255,255,.1);
  border-color: rgba(255,255,255,.16);
}
.sidebar-user-collapsed {
  display: flex;
  justify-content: center;
  margin: 4px 0 12px;
}
.user-avatar {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-weight: 700;
  font-size: 15px;
  background: linear-gradient(135deg, #5b8def, #6a5cf6);
  box-shadow: 0 4px 10px -3px rgba(91,141,239,.6);
}
.user-avatar.small { width: 32px; height: 32px; font-size: 14px; }
/* 真实头像图片：铺满色块并跟随圆角，非正方形图用 cover 裁切不变形 */
.user-avatar-img { width: 100%; height: 100%; object-fit: cover; border-radius: inherit; }
.user-avatar.teacher { background: linear-gradient(135deg, #f5a623, #f4794d); box-shadow: 0 4px 10px -3px rgba(245,166,35,.55); }
/* 管理员：沿用品牌紫，与教师橙 / 学生蓝在同一套色系里区分开 */
.user-avatar.admin { background: linear-gradient(135deg, #8b5cf6, #5b8def); box-shadow: 0 4px 10px -3px rgba(139,92,246,.6); }
.user-meta { flex: 1; min-width: 0; }
.user-name {
  color: #e8ecfb;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.user-role {
  display: inline-block;
  margin-top: 3px;
  font-size: 10px;
  line-height: 1;
  padding: 3px 7px;
  border-radius: 5px;
  font-weight: 600;
  background: rgba(34,192,138,.18);
  color: #4fe0ac;
}
.user-role.teacher { background: rgba(245,166,35,.18); color: #ffc266; }
.user-role.admin { background: rgba(139,92,246,.2); color: #c4b0ff; }
/* 账号菜单展开箭头（替代原来的纯图标退出按钮） */
.user-caret {
  color: rgba(200,208,238,.55);
  font-size: 13px;
  flex-shrink: 0;
}

/* 菜单 */
.sidebar-menu {
  flex: 1;
  border-right: none;
  background: transparent;
  padding: 2px 10px;
  overflow-y: auto;
  overflow-x: hidden;
}
.sidebar-menu::-webkit-scrollbar { width: 0; }
.sidebar-menu:not(.el-menu--collapse) { width: 100%; }
.sidebar-menu :deep(.el-menu-item) {
  height: 44px;
  line-height: 44px;
  margin-bottom: 4px;
  border-radius: 11px;
  color: #aab3d4;
  font-size: 14px;
  font-weight: 500;
  padding-left: 14px !important;
  position: relative;
  transition: all .22s ease;
}
.sidebar-menu :deep(.el-menu-item .el-icon) {
  font-size: 17px;
  color: inherit;
}
.sidebar-menu :deep(.el-menu-item:hover) {
  background: rgba(255,255,255,.07);
  color: #fff;
}
/* 子菜单分组（学习空间）：分组标题与内联面板跟随侧边栏深色主题 */
.sidebar-menu :deep(.el-sub-menu__title) {
  height: 44px;
  line-height: 44px;
  margin-bottom: 4px;
  border-radius: 11px;
  color: #aab3d4;
  font-size: 14px;
  font-weight: 500;
  padding-left: 14px !important;
  transition: all .22s ease;
}
.sidebar-menu :deep(.el-sub-menu__title:hover) {
  background: rgba(255,255,255,.07);
  color: #fff;
}
/* 分组展开态：标题渐变高亮 */
.sidebar-menu :deep(.el-sub-menu.is-opened > .el-sub-menu__title) {
  background: linear-gradient(90deg, rgba(91,141,239,.18), rgba(106,92,246,.10));
  color: #fff;
  box-shadow: inset 0 0 0 1px rgba(143,176,255,.14);
}
.sidebar-menu :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
  color: #fff;
}
/* 展开箭头：平滑旋转 + 配色 */
.sidebar-menu :deep(.el-sub-menu__icon-arrow) {
  right: 14px;
  width: 13px;
  height: 13px;
  color: #8a93b8;
  transition: transform .25s ease, color .25s ease;
}
.sidebar-menu :deep(.el-sub-menu.is-opened > .el-sub-menu__title .el-sub-menu__icon-arrow) {
  color: #cdd6ff;
}
/* 分组内联面板：磨砂底 + 左侧渐变引导线 */
.sidebar-menu :deep(.el-sub-menu .el-menu) {
  position: relative;
  background: rgba(255,255,255,.05);
  border-radius: 11px;
  padding: 6px;
  margin: 0 0 8px;
  box-shadow: inset 0 0 0 1px rgba(255,255,255,.04);
}
.sidebar-menu :deep(.el-sub-menu .el-menu::before) {
  content: '';
  position: absolute;
  left: 15px;
  top: 13px;
  bottom: 13px;
  width: 2px;
  border-radius: 2px;
  background: linear-gradient(180deg, rgba(91,141,239,.55), rgba(106,92,246,.16));
  pointer-events: none;
}
/* 分组子项：内嵌胶囊 */
.sidebar-menu :deep(.el-sub-menu .el-menu .el-menu-item) {
  padding-left: 30px !important;
  height: 38px;
  line-height: 38px;
  font-size: 13px;
  border-radius: 9px;
  color: #9aa4c8;
  margin: 2px 0;
}
.sidebar-menu :deep(.el-sub-menu .el-menu .el-menu-item .el-icon) {
  font-size: 15px;
}
.sidebar-menu :deep(.el-sub-menu .el-menu .el-menu-item:hover) {
  background: rgba(255,255,255,.09);
  color: #fff;
}
/* 激活子项：渐变胶囊（覆盖全局外溢强调条，避免错位） */
.sidebar-menu :deep(.el-sub-menu .el-menu .el-menu-item.is-active) {
  background: linear-gradient(90deg, rgba(91,141,239,.95), rgba(106,92,246,.85));
  color: #fff;
  font-weight: 600;
  box-shadow: 0 6px 14px -8px rgba(91,141,239,.85), inset 0 1px 0 rgba(255,255,255,.16);
}
.sidebar-menu :deep(.el-sub-menu .el-menu .el-menu-item.is-active::before) {
  display: none;
}
.sidebar-menu :deep(.el-menu-item.is-active) {
  color: #fff;
  font-weight: 600;
  background: linear-gradient(90deg, rgba(91,141,239,.95), rgba(106,92,246,.85));
  box-shadow: 0 8px 18px -8px rgba(91,141,239,.8), inset 0 1px 0 rgba(255,255,255,.18);
}
.sidebar-menu :deep(.el-menu-item.is-active::before) {
  content: '';
  position: absolute;
  left: -10px;
  top: 50%;
  transform: translateY(-50%);
  width: 4px;
  height: 20px;
  border-radius: 0 4px 4px 0;
  background: #8fb0ff;
  box-shadow: 0 0 10px #8fb0ff;
}
/* 折叠态菜单项居中 */
.app-sidebar.collapsed .sidebar-menu { padding: 2px 8px; }
.app-sidebar.collapsed .sidebar-menu :deep(.el-menu-item) {
  padding-left: 0 !important;
  justify-content: center;
  border-radius: 11px;
}

/* 侧栏底部 */
.sidebar-footer {
  padding: 10px 14px 12px;
  display: flex;
  align-items: center;
  gap: 8px;
  border-top: 1px solid rgba(255,255,255,.06);
}
.health-line {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  color: rgba(200,208,238,.6);
  white-space: nowrap;
}
.health-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  flex-shrink: 0;
}
.health-dot.limited { background: #ffc266; }
.health-dot.online { background: #3ddc97; box-shadow: 0 0 8px #3ddc97; }
.health-dot.offline { background: #ff6b81; box-shadow: 0 0 8px #ff6b81; }
.health-dot.checking { background: #ffc266; box-shadow: 0 0 8px #ffc266; animation: kg-spin-glow 1.4s linear infinite; }
.collapse-btn {
  color: rgba(200,208,238,.6) !important;
  margin-left: auto;
  padding: 5px;
  min-height: auto;
  height: auto;
}
.collapse-btn:hover { color: #fff !important; background: rgba(255,255,255,.08) !important; }

/* ============ 主区域 ============ */
.main-container {
  min-width: 0;
  background: var(--bg-page);
  background-image:
    radial-gradient(60% 40% at 85% -5%, rgba(91,141,239,.06), transparent 70%),
    radial-gradient(50% 35% at 10% -5%, rgba(139,92,246,.05), transparent 70%);
}
.app-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: rgba(255,255,255,.82);
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  border-bottom: 1px solid var(--border-light);
  padding: 0 22px;
  position: sticky;
  top: 0;
  z-index: 10;
}
.header-theme {
  height: 32px;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.mobile-menu-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  width: 40px;
  height: 40px;
  border: 1px solid var(--border-light);
  border-radius: 10px;
  background: #fff;
  color: var(--text-primary);
  font-size: 18px;
  cursor: pointer;
}
.mobile-menu-btn:hover { background: var(--bg-soft); }
.app-breadcrumb { font-size: 13px; }
.app-breadcrumb :deep(.el-breadcrumb__inner) { color: var(--text-secondary); font-weight: 500; }
.app-breadcrumb :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
  color: var(--text-primary);
  font-weight: 600;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.header-greet {
  font-size: 13px;
  color: var(--text-secondary);
}
.header-greet b { color: var(--text-primary); font-weight: 600; }

/* 深色主题：只覆写顶栏等浅色固定值，侧栏深色导航本身保持不变 */
:global(html.dark) .app-header {
  background: rgba(17, 25, 46, .82);
  border-bottom-color: var(--border-light);
}
:global(html.dark) .skip-link {
  background: var(--bg-card);
  color: var(--brand-700);
}
:global(html.dark) .mobile-menu-btn {
  background: var(--bg-card);
  border-color: var(--border-color);
}
.header-avatar {
  width: 34px;
  height: 34px;
  cursor: pointer;
  transition: transform .2s ease;
  border: 0;
  padding: 0;
  font-family: inherit;
}
.header-avatar:hover { transform: scale(1.08); }

.app-main {
  padding: 20px 22px 28px;
  overflow-y: auto;
}

/* 路由切换动效 */
.page-enter-active { transition: all .3s cubic-bezier(.22,.8,.36,1); }
.page-leave-active { transition: all .18s ease; }
.page-enter-from { opacity: 0; transform: translateY(10px); }
.page-leave-to { opacity: 0; transform: translateY(-6px); }

.mobile-menu { display: none; }
.drawer-links { display: grid; gap: 4px; }
.drawer-links a {
  display: flex;
  align-items: center;
  gap: 12px;
  color: var(--text-primary);
  padding: 14px;
  text-decoration: none;
  border-radius: 10px;
}
.drawer-links a:hover { background: var(--color-bg-hover); }

@media (max-width: 768px) {
  .compact-shell .app-sidebar { display: none; }
  .compact-shell .mobile-menu { display: inline-flex; width: 42px; height: 44px; font-size: 19px; }
  .compact-shell .app-header { padding: 0 14px 0 4px; }
  .compact-shell .header-left { display: flex; align-items: center; gap: 4px; }
  .compact-shell .app-breadcrumb { font-size: 12px; }
  .header-greet { display: none; }
  .app-main { padding: 14px; }
}

/* ===== 移动端 / 窄屏：侧栏改为可开合抽屉，主区域占满宽度 ===== */
@media (max-width: 900px) {
  .app-sidebar.is-mobile {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    width: min(84vw, 288px) !important;
    max-width: 288px;
    z-index: 2200;
    transform: translateX(-102%);
    visibility: hidden;
    /* 关闭时等滑出动画结束再隐藏；打开时由 .is-open 立即切换为 visible，保证焦点能移入抽屉 */
    transition: transform .26s cubic-bezier(.22,.8,.36,1), visibility 0s linear .26s;
    box-shadow: 12px 0 40px rgba(6, 10, 25, .35);
  }
  .app-sidebar.is-mobile.is-open {
    transform: translateX(0);
    visibility: visible;
    transition: transform .26s cubic-bezier(.22,.8,.36,1), visibility 0s;
  }
  .nav-scrim {
    position: fixed;
    inset: 0;
    z-index: 2100;
    background: rgba(9, 13, 28, .5);
    backdrop-filter: blur(2px);
    -webkit-backdrop-filter: blur(2px);
  }
  .app-header {
    padding: 0 12px;
    gap: 8px;
  }
  .app-main {
    padding: 12px 12px 20px;
  }
  .app-breadcrumb {
    min-width: 0;
    overflow: hidden;
    white-space: nowrap;
  }
  /* 移动端只保留当前页标题，避免多级面包屑挤占顶栏 */
  .app-breadcrumb :deep(.el-breadcrumb__item:not(:last-child)),
  .app-breadcrumb :deep(.el-breadcrumb__separator) {
    display: none;
  }
  .header-right {
    gap: 6px;
  }
}
</style>
