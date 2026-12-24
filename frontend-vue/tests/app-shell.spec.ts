import { test, expect, type Page } from '@playwright/test'
import { BASE } from './helpers'

/**
 * 应用外壳（App.vue）的响应式与无障碍回归。
 *
 * 本文件不连接真实后端：所有 /api 请求与 /health 都用 page.route 返回空列表/演示资料，
 * 因此可在只有 preview 服务的情况下独立运行（CI 前置：npm run build && npm run preview）。
 *
 * 覆盖：
 * - 桌面端：侧栏常驻、可折叠并持久化；跳过导航链接可用键盘聚焦；主内容可编程聚焦
 * - 移动端（≤900px）：侧栏变为抽屉，开合 / Esc / 焦点回还 / 选中菜单后收起；
 *   打开时主区域 inert，背景不可交互
 * - 平板（901–1200px）：无偏好时首次进入自动收起为图标栏且不写 localStorage
 * - 手机 390px 宽度下无横向滚动
 */

const STUDENT = {
  user_id: 9001,
  username: 'demo_student',
  role: 'student',
  must_change_password: false,
}

const TEACHER = {
  user_id: 9002,
  username: 'demo_teacher',
  role: 'teacher',
  must_change_password: false,
}

async function mockApi(page: Page, user = STUDENT) {
  await page.route('**/health', (route) =>
    route.fulfill({ status: 200, contentType: 'application/json', body: '{"status":"ok"}' }),
  )
  await page.route('**/api/**', (route) => {
    const url = route.request().url()
    if (url.includes('/api/v1/profile')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          data: { ...user, nickname: '测试同学' },
        }),
      })
    }
    // 列表类接口统一返回空分页对象，足以让课程中心等页面渲染空态
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ code: 0, data: { items: [], total: 0, page: 1, page_size: 100 } }),
    })
  })
}

async function seedStudent(page: Page) {
  await page.addInitScript((user) => {
    localStorage.setItem('kg_token', 'e2e-mock-token')
    localStorage.setItem('kg_user', JSON.stringify(user))
  }, STUDENT)
}

async function seedTeacher(page: Page) {
  await page.addInitScript((user) => {
    localStorage.setItem('kg_token', 'e2e-mock-token')
    localStorage.setItem('kg_user', JSON.stringify(user))
  }, TEACHER)
}

test.describe('应用外壳：响应式导航与无障碍', () => {
  test('桌面端：侧栏可折叠并持久化，跳过导航链接可键盘到达', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await mockApi(page)
    await seedStudent(page)
    await page.goto(`${BASE}/course-center`)

    const aside = page.locator('#app-sidebar')
    await expect(aside).toBeVisible()
    await expect(aside).not.toHaveClass(/is-mobile/)
    await expect(page.locator('.mobile-menu-btn')).toHaveCount(0)
    await expect(page.locator('.brand')).toBeVisible()
    await expect(aside).toHaveCSS('width', '232px')

    // 跳转链接：键盘 Tab 的第一站；回车后焦点落到主内容，且地址不残留 hash
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
    await page.keyboard.press('Tab')
    await expect(page.locator('.skip-link')).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(page.locator('#main-content')).toBeFocused()
    expect(page.url()).not.toContain('#main-content')

    // 折叠：aria-expanded 与视觉状态同步，并写入偏好
    const toggle = page.locator('.collapse-btn')
    await expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await toggle.click()
    await expect(aside).toHaveClass(/collapsed/)
    await expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await expect.poll(async () => (await aside.boundingBox())?.width).toBe(64)
    expect(await page.evaluate(() => localStorage.getItem('kg_sidebar_collapsed'))).toBe('1')
  })

  test('移动端：抽屉开合、Esc 关闭、焦点回还，选中菜单后收起', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await mockApi(page)
    await seedStudent(page)
    await page.goto(`${BASE}/course-center`)

    const aside = page.locator('#app-sidebar')
    const menuBtn = page.locator('.mobile-menu-btn')
    await expect(aside).toHaveClass(/is-mobile/)
    await expect(aside).not.toHaveClass(/is-open/)
    await expect(aside).toBeHidden()
    await expect(menuBtn).toBeVisible()
    await expect(menuBtn).toHaveAttribute('aria-expanded', 'false')

    // 390px 下页面不得横向溢出
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
    ).toBe(true)

    // 打开抽屉：遮罩出现、主区域 inert、焦点进入抽屉
    await menuBtn.click()
    await expect(aside).toHaveClass(/is-open/)
    await expect(aside).toBeVisible()
    await expect(menuBtn).toHaveAttribute('aria-expanded', 'true')
    await expect(page.locator('.nav-scrim')).toBeVisible()
    await expect(page.locator('.sidebar-close-btn')).toBeFocused()
    expect(await page.locator('.main-container').evaluate((el) => (el as HTMLElement).inert)).toBe(
      true,
    )

    // 焦点陷阱：连续 Tab 不应跑出抽屉
    for (let i = 0; i < 10; i += 1) {
      await page.keyboard.press('Tab')
      const inside = await page.evaluate(() =>
        Boolean(document.activeElement?.closest('#app-sidebar')),
      )
      expect(inside, `第 ${i + 1} 次 Tab 后焦点仍在抽屉内`).toBe(true)
    }

    // Esc 关闭并归还焦点
    await page.keyboard.press('Escape')
    await expect(aside).not.toHaveClass(/is-open/)
    await expect(aside).toBeHidden()
    await expect(menuBtn).toHaveAttribute('aria-expanded', 'false')
    await expect(menuBtn).toBeFocused()
    await expect(page.locator('.nav-scrim')).toHaveCount(0)
    expect(await page.locator('.main-container').evaluate((el) => (el as HTMLElement).inert)).toBe(
      false,
    )

    // 重新打开并点击当前页的菜单项：即使路由不变，抽屉也应收起
    await menuBtn.click()
    await aside.getByText('课程中心', { exact: true }).click()
    await expect(aside).not.toHaveClass(/is-open/)
    await expect(aside).toBeHidden()

    // 再打开并跳转到其他页面：路由切换后抽屉自动关闭
    await menuBtn.click()
    await aside.getByText('学习总览', { exact: true }).click()
    await page.waitForURL(/\/student/)
    await expect(aside).not.toHaveClass(/is-open/)
    await expect(aside).toBeHidden()
  })

  test('平板：无偏好时首次进入自动收起侧栏且不写 localStorage，仍可手动展开', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1024, height: 768 })
    await mockApi(page)
    await seedStudent(page)
    await page.goto(`${BASE}/course-center`)

    const aside = page.locator('#app-sidebar')
    await expect(aside).toHaveClass(/collapsed/)
    await expect(aside).not.toHaveClass(/is-mobile/)
    await expect.poll(async () => (await aside.boundingBox())?.width).toBe(64)
    expect(await page.evaluate(() => localStorage.getItem('kg_sidebar_collapsed'))).toBeNull()

    // 手动展开：宽度恢复 232px，并持久化用户选择
    await page.locator('.collapse-btn').click()
    await expect(aside).not.toHaveClass(/collapsed/)
    await expect.poll(async () => (await aside.boundingBox())?.width).toBe(232)
    expect(await page.evaluate(() => localStorage.getItem('kg_sidebar_collapsed'))).toBe('0')
  })

  test('移动端：写死宽度的弹窗、消息框和抽屉都会被收敛到视口内', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 })
    await mockApi(page)
    await seedStudent(page)
    await page.goto(`${BASE}/course-center`)

    // 组件里大量弹窗/抽屉写死了 420px~1000px 的宽度；这里用真实样式表验证全局兜底规则。
    const widths = await page.evaluate(() => {
      const measure = (className: string, width: string) => {
        const el = document.createElement('div')
        el.className = className
        el.style.width = width
        el.textContent = '宽度测量'
        document.body.appendChild(el)
        const actual = Math.round(el.getBoundingClientRect().width)
        el.remove()
        return actual
      }
      return {
        dialog: measure('el-dialog', '720px'),
        messageBox: measure('el-message-box', '460px'),
        drawer: measure('el-drawer', '980px'),
      }
    })

    expect(widths.dialog).toBeLessThanOrEqual(390 - 24)
    expect(widths.dialog).toBeGreaterThan(300)
    expect(widths.messageBox).toBeLessThanOrEqual(390 - 24)
    expect(widths.drawer).toBeLessThanOrEqual(390)
    expect(widths.drawer).toBeGreaterThan(300)
  })

  test('深色模式：仪表盘课程条和图表文字都使用深色语义色', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.addInitScript(() => localStorage.setItem('kg_theme', 'dark'))
    await mockApi(page, TEACHER)
    await page.route('**/api/v1/dashboard/stats', (route) =>
      route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({
          code: 0,
          data: {
            course_count: 1,
            teacher_count: 1,
            student_count: 1,
            document_count: 1,
            node_count: 24,
            edge_count: 37,
            concept_node_count: 12,
            relation_distribution: { 前置知识: 21, 包含: 8 },
            per_course: [
              { course_id: 1, course_name: '数据结构 · 树与二叉树', node_count: 24, edge_count: 37, avg_degree: 1.54 },
            ],
          },
        }),
      }),
    )
    await seedTeacher(page)
    await page.goto(`${BASE}/dashboard`)

    const row = page.locator('.course-row').first()
    await expect(row).toBeVisible()
    await expect(row).toHaveCSS('background-color', 'rgb(17, 24, 43)')
    await expect(row.locator('.course-name')).toHaveCSS('color', 'rgb(237, 241, 251)')
    await expect(row.locator('.cm').first()).toHaveCSS('color', 'rgb(166, 179, 205)')
    await expect(row.locator('.cm b').first()).toHaveCSS('color', 'rgb(237, 241, 251)')
    await expect(page.locator('.chart-extra').first()).toHaveCSS('color', 'rgb(162, 181, 255)')
    await expect(page.locator('.chart-body canvas')).toHaveCount(2)
  })

  test('个人中心：宽屏两栏铺满内容区，窄屏堆叠且不再重复显示分区导航', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 })
    // 关掉卡片入场动画，避免在动画途中量到的 y 差几像素
    await page.emulateMedia({ reducedMotion: 'reduce' })
    // 用教师身份（与反馈截图的角色一致）验证单屏；学生字段更多、允许正常滚动
    await mockApi(page, TEACHER)
    await seedTeacher(page)
    await page.goto(`${BASE}/profile`)
    await expect(page.getByRole('heading', { name: '个人中心' })).toBeVisible()
    await page.evaluate(() => document.fonts.ready)

    const formCard = page.locator('.profile-form-card')
    const securityCard = page.locator('.security-card')
    const view = page.locator('.profile-view')
    await expect(formCard).toBeVisible()
    await expect(securityCard).toBeVisible()
    await expect(view).toHaveCSS('max-width', '1440px')
    // 页内 3 个分区按钮和侧栏子菜单已合并，只保留侧栏一个「个人中心」入口
    await expect(page.locator('.profile-nav')).toHaveCount(0)
    const sidebar = page.locator('#app-sidebar')
    await expect(sidebar.getByText('个人中心', { exact: true })).toBeVisible()
    await expect(sidebar.getByText('密码管理', { exact: true })).toHaveCount(0)
    await expect(sidebar.locator('.el-sub-menu')).toHaveCount(0)

    const [formBox, securityBox, viewBox] = await Promise.all([
      formCard.boundingBox(),
      securityCard.boundingBox(),
      view.boundingBox(),
    ])
    // 旧版内容集中在 760px 窄栏里；现在两列用满内容区
    expect(viewBox!.width).toBeGreaterThan(1000)
    expect(Math.abs(formBox!.y - securityBox!.y)).toBeLessThanOrEqual(1)
    expect(securityBox!.x).toBeGreaterThanOrEqual(formBox!.x + formBox!.width)
    expect(securityBox!.x + securityBox!.width).toBeGreaterThan(viewBox!.x + viewBox!.width - 2)

    // 1440×900 下合并后的信息可以在一屏内看全，主内容区不需要纵向滚动
    const desktopFit = await page.evaluate(() => {
      const main = document.querySelector('.app-main')
      return !!main && main.scrollHeight <= main.clientHeight
    })
    expect(desktopFit).toBe(true)

    // 手机：右栏移到下方；无横向滚动
    await page.setViewportSize({ width: 390, height: 844 })
    await expect.poll(async () => {
      const box = await securityCard.boundingBox()
      const form = await formCard.boundingBox()
      return box && form ? box.y >= form.y + form.height : false
    }).toBe(true)
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
    ).toBe(true)

    // 旧链接 / 账号菜单的 ?tab=password 仍会在加载后定位到密码分区
    await page.goto(`${BASE}/profile?tab=password`)
    await expect(page.getByRole('heading', { name: '个人中心' })).toBeVisible()
    await expect
      .poll(async () =>
        page.evaluate(() => document.querySelector<HTMLElement>('.app-main')?.scrollTop || 0),
      )
      .toBeGreaterThan(200)
    expect(page.url()).toContain('tab=password')
  })
})
