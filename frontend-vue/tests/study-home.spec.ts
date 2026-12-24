import { expect, test } from '@playwright/test'
import { BASE } from './helpers'

/** 工作台界面回归。模拟全部业务接口，不读写真实课程。 */
const student = { role: 'student', user_id: 8, username: '张同学' }
const now = Math.floor(Date.now() / 1000)
const task = {
  task_id: 11, course_id: 2, title: '栈与队列', due_ts: now + 3600,
  question_count: 5, completed: 4, state: 'open',
}
const home = {
  courses: [{ course_id: 2, course_name: '数据结构' }, { course_id: 3, course_name: '大学物理' }],
  materials: [{ course_id: 3, doc_id: 7, file_name: '第三章.pdf', graph_status: 'COMPLETED' }],
  tasks: [task], now,
  feedback: [{
    course_id: 2, record_id: 20, grade_status: 'GRADED', score: 85, comment: '注意边界条件',
    stem: '说明循环队列的判满条件', user_answer: '预留一个空位', graded_at: '2026-12-17 18:00:00',
  }],
  reviews: [{ course_id: 2, question_id: 32, attempts: 3, wrong: 2, kp_name: '循环队列' }],
}
const question = { question_id: 32, q_type: 'JUDGE', stem: '栈是后进先出。', q_type_label: '判断题' }

test.beforeEach(async ({ page }) => {
  await page.addInitScript(user => {
    localStorage.setItem('kg_user', JSON.stringify(user))
    localStorage.setItem('kg_token', 'test-token')
    localStorage.setItem('kg_reader_progress_v1', JSON.stringify({
      8: {
        7: { courseId: 3, docId: 7, page: 12, totalPages: 24, percent: 50 },
        9: { courseId: 9, docId: 9, docName: '已退课资料' },
      },
    }))
  }, student)
  await page.route('**/health', route => route.fulfill({ json: { status: 'ok' } }))
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url())
    const routes: Record<string, unknown> = {
      '/api/v1/profile': student,
      '/api/v1/study/home': home,
      '/api/v1/study/courses/2/tasks/11': { task, items: [question] },
      '/api/v1/study/courses/2/reviews/32': question,
      '/api/v1/practice/submit': { is_correct: true, correct_answer: 'true' },
    }
    return route.fulfill({ json: { code: 0, data: routes[url.pathname] || {} } })
  })
})

test('学生默认进入工作台，续读和图谱深链保留课程与资料', async ({ page }) => {
  await page.goto(BASE)
  await expect(page).toHaveURL(/course-center\/today/)
  await expect(page.getByText(/第 12 页/)).toBeVisible()
  await expect(page.getByText('已退课资料')).toHaveCount(0)
  await expect(page.getByRole('link', { name: '继续阅读' })).toHaveAttribute('href', '/reader/7?course_id=3&from=study-home')
  await expect(page.getByRole('link', { name: '知识图谱' })).toHaveAttribute('href', /tab=browse&course_id=3&document_id=7/)
  await expect(page.getByRole('link', { name: '问助教' })).toHaveAttribute('href', /tab=qa&course_id=3&document_id=7/)
})

test('深色模式：学习工作台与消息中心使用深色语义背景', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('kg_theme', 'dark'))
  await page.goto(BASE)
  await expect(page.locator('html')).toHaveClass(/\bdark\b/)
  await expect(page.locator('.study-home h1')).toHaveCSS('color', 'rgb(237, 241, 251)')
  await expect(page.locator('.study-home .panel').first()).toHaveCSS('background-color', 'rgb(20, 27, 48)')
  await expect(page.locator('.study-home .quiet').first()).toHaveCSS('background-color', 'rgb(20, 27, 48)')
  // 消息中心与掌握度画像共用 learningHub.css，这里抽查消息中心的卡片与标题。
  await page.route('**/api/v1/study/messages', route => route.fulfill({ json: { code: 0, data: {
    courses: home.courses, messages: [],
  } } }))
  await page.goto(BASE + '/messages')
  await expect(page.locator('.hub .card').first()).toHaveCSS('background-color', 'rgb(20, 27, 48)')
  await expect(page.locator('.hub h1')).toHaveCSS('color', 'rgb(237, 241, 251)')
})

test('任务续答只提交当前题，补练独立计入自由练习', async ({ page }) => {
  await page.goto(BASE)
  for (const isTask of [true, false]) {
    await page.getByRole('button', { name: isTask ? '继续第 5 题' : '补练' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByText('正确', { exact: true }).click()
    const response = page.waitForResponse('**/practice/submit')
    await dialog.getByRole('button', { name: '提交答案' }).click()
    const body = (await response).request().postDataJSON()
    expect(body.question_id).toBe(32)
    expect(body.task_id).toBe(isTask ? 11 : undefined)
    await expect(dialog).toContainText('回答正确')
    await dialog.getByRole('button', { name: '返回今日学习' }).click()
    await expect(dialog).toBeHidden()
  }
})

test('查看及格题评语，刷新后保留已读标记', async ({ page }) => {
  await page.goto(BASE)
  const messages = page.getByRole('button', { name: '查看反馈消息' })
  await expect(messages).toContainText('1')
  await messages.click()
  await expect(page.getByRole('dialog')).toContainText('预留一个空位')
  await expect(page.getByRole('dialog')).toContainText('85 分')
  await expect(page.getByRole('dialog')).toContainText('注意边界条件')
  await page.reload()
  await expect(page.getByText('教师反馈', { exact: true })).toBeVisible()
  await expect(messages).toHaveText('消息')
})

test('小屏隐藏常驻侧栏，内容和答题区无横向裁切', async ({ page }) => {
  await page.goto(BASE)
  for (const width of [360, 390, 430]) {
    await page.setViewportSize({ width, height: 844 })
    await expect(page.getByRole('button', { name: '继续第 5 题' })).toBeVisible()
    await expect(page.locator('.app-sidebar')).toBeHidden()
    const main = page.getByRole('main')
    expect(await main.evaluate(el => el.scrollWidth)).toBeLessThanOrEqual(width)
    await page.getByRole('button', { name: '继续第 5 题' }).click()
    await expect(page.getByRole('dialog').getByText('栈是后进先出。')).toBeVisible()
    await expect(page.getByRole('button', { name: '提交答案' })).toBeInViewport()
    await page.getByRole('button', { name: '稍后再做' }).click()
    await expect(page.getByRole('dialog')).toBeHidden()
  }
  // 合并作业改用侧栏抽屉承载移动端导航：只保留一个菜单按钮，不出现双汉堡。
  await expect(page.locator('.mobile-menu-btn')).toHaveCount(1)
  await page.locator('.mobile-menu-btn').click()
  const sidebar = page.locator('#app-sidebar')
  await expect(sidebar).toHaveClass(/is-open/)
  await expect(sidebar.getByText('课程中心', { exact: true })).toBeVisible()
})

test('加载失败可重试，新生无课程时可直接进入加课页', async ({ page }) => {
  let fail = true
  await page.route('**/study/home', route => {
    if (fail) {
      fail = false
      return route.abort()
    }
    return route.fulfill({ json: { ...home, courses: [], materials: [], tasks: [], feedback: [], reviews: [] } })
  })
  await page.goto(BASE)
  await page.getByRole('button', { name: '重新加载' }).click()
  await expect(page.getByRole('link', { name: '加入课程' })).toHaveAttribute('href', '/course-center?tab=join')
})

test('完成待办后优先看未读反馈，然后补练、续读或回到课程', async ({ page }) => {
  let state = { ...home, tasks: [{ ...task, state: 'done', completed: 5 }] }
  await page.route('**/study/home', route => route.fulfill({ json: { code: 0, data: state } }))
  await page.goto(BASE)
  await expect(page.getByText('暂无待交练习')).toBeVisible()
  await page.getByRole('button', { name: '查看反馈', exact: true }).click()
  await expect(page.getByRole('dialog')).toContainText('85 分')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(page.getByRole('button', { name: '开始补练' })).toBeVisible()
  state = { ...state, reviews: [] }
  await page.getByRole('button', { name: '刷新工作台' }).click()
  await expect(page.getByRole('button', { name: '接着读' })).toBeVisible()
  state = { ...state, materials: [] }
  await page.getByRole('button', { name: '刷新工作台' }).click()
  await expect(page.getByRole('button', { name: '进入课程中心' })).toBeVisible()
})

test('截止和题目失效的练习只出现在全部练习列表', async ({ page }) => {
  const tasks = [
    { ...task, due_ts: now - 1 },
    { ...task, task_id: 12, title: '二叉树', state: 'unavailable' },
  ]
  await page.route('**/study/home', route => route.fulfill({ json: { code: 0, data: { ...home, tasks } } }))
  await page.goto(BASE)
  await expect(page.getByText('暂无待交练习')).toBeVisible()
  await page.getByRole('button', { name: '全部练习' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText('已截止', { exact: true })).toBeVisible()
  await expect(dialog.getByText('暂不可用', { exact: true })).toBeVisible()
  await expect(dialog.getByRole('button', { name: '进入练习' })).toHaveCount(0)
})

test('消息中心可批量标记已读，并直接进入未交题目', async ({ page }) => {
  let seen = false
  await page.route('**/study/messages/read', route => {
    seen = route.request().postDataJSON().keys.includes('deadline/11')
    return route.fulfill({ json: { code: 0, data: true } })
  })
  await page.route('**/study/messages', route => route.fulfill({ json: { code: 0, data: {
    courses: home.courses, messages: [{ ...task, kind: 'deadline', key: 'deadline/11', seen }],
  } } }))
  await page.goto(BASE + '/messages')
  await page.getByRole('button', { name: '全部已读' }).click()
  await expect(page.getByText(/0 条未读/)).toBeVisible()
  await page.getByRole('button', { name: '继续作业' }).click()
  await expect(page.getByRole('dialog')).toContainText(question.stem)
})

test('手机画像能设定目标并进入练习', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 })
  await page.route('**/study/courses/2/mastery*', route => {
    const goal = new URL(route.request().url()).searchParams.get('goal')
    return route.fulfill({ json: { code: 0, data: {
      points: [{ kp_id: 'kp1', name: '栈', mastery: 50, level: '薄弱', attempts: 2, question_id: 32 }],
      path: [{ kp_id: 'kp1', reason: goal === 'kp1' ? '目标知识点' : '优先补弱' }],
    } } })
  })
  await page.goto(BASE + '/mastery')
  await page.getByRole('button', { name: '设为目标' }).click()
  await expect(page.getByText(/目标知识点/)).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await page.getByRole('button', { name: '开始练习' }).click()
  await expect(page.getByRole('dialog')).toContainText(question.stem)
})

test('独立演示版保留阅读，提示功能限制并隐藏图谱和问答', async ({ page }) => {
  await page.route('**/health', route => route.fulfill({ json: { status: 'ok', mode: 'learning_demo' } }))
  await page.goto(BASE)
  await expect(page.getByText(/独立演示版 · 可体验课程/)).toBeVisible()
  await expect(page.getByRole('link', { name: '继续阅读' })).toBeVisible()
  await expect(page.getByRole('link', { name: '知识图谱' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: '问助教' })).toHaveCount(0)
  await expect(page.getByText('后端服务在线')).toHaveCount(0)
  // 新会话没有选课，学习空间按现有规则退回总览并提示选课。
  await page.goto(BASE + '/student?tab=qa')
  await expect(page).toHaveURL(/tab=overview/)
  await expect(page.getByRole('tab', { name: '智能问答' })).toHaveCount(0)
})
