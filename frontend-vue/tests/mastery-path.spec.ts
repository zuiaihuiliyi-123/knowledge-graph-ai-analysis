import { expect, test } from '@playwright/test'
import { BASE } from './helpers'

/** 「掌握度与路径」合并回归：模拟业务接口，不读写真实课程。 */
const student = { role: 'student', user_id: 8, username: '张同学' }

const points = [
  {
    kp_id: 'kp1', name: '线性结构', document_id: 11, description: '顺序表与链表',
    mastery: 50, accuracy: 60, manual: 0.5, attempts: 2, level: '薄弱', question_id: 31, days_since: 1,
  },
  {
    kp_id: 'kp2', name: '栈', document_id: 11, description: '后进先出',
    mastery: 85, accuracy: 90, manual: 1, attempts: 3, level: '已掌握', question_id: 32, days_since: 2,
  },
  {
    kp_id: 'kp3', name: '栈', document_id: 12, description: '另一份资料中的同名知识点',
    mastery: null, accuracy: null, manual: null, attempts: 0, level: '未评估', question_id: null, days_since: null,
  },
  {
    kp_id: 'kp4', name: '队列', document_id: 12, description: '先进先出',
    mastery: 70, accuracy: 70, manual: null, attempts: 1, level: '巩固', question_id: 33, days_since: 2,
  },
]
const docs = [
  { doc_id: 11, file_name: '数据结构讲义.pdf' },
  { doc_id: 12, file_name: '算法补充.pdf' },
]
const home = {
  courses: [{ course_id: 2, course_name: '数据结构与算法' }],
  tasks: [],
  materials: [],
}
const question = { question_id: 32, q_type: 'JUDGE', stem: '栈是后进先出。', q_type_label: '判断题' }

test.beforeEach(async ({ page }) => {
  await page.addInitScript(user => {
    localStorage.setItem('kg_user', JSON.stringify(user))
    localStorage.setItem('kg_token', 'test-token')
  }, student)
  await page.route('**/health', route => route.fulfill({ json: { status: 'ok' } }))
})

test('旧链接进入唯一入口，保留课程/资料/目标，路径链与目标先修链使用主推荐状态', async ({ page }) => {
  const masteryGoals: string[] = []
  const prereqRequests: URL[] = []
  const targetBodies: Array<Record<string, unknown>> = []

  // 只拦截 /api/v1 的真实接口，避免开发服务器下误拦 /src/api/index.js 模块请求。
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path === '/api/v1/study/home') return route.fulfill({ json: { code: 0, data: home } })
    if (path === '/api/v1/documents') return route.fulfill({ json: { code: 0, data: docs } })
    if (path === '/api/v1/profile') return route.fulfill({ json: { code: 0, data: student } })
    if (path === '/api/v1/study/courses/2/mastery') {
      const goal = url.searchParams.get('goal') || ''
      masteryGoals.push(goal)
      const pathByGoal: Record<string, Array<{ kp_id: string; reason: string }>> = {
        kp2: [
          { kp_id: 'kp1', reason: '先修基础 · 优先补弱' },
          { kp_id: 'kp2', reason: '目标知识点' },
        ],
        kp4: [{ kp_id: 'kp4', reason: '目标知识点' }],
        '': [
          { kp_id: 'kp1', reason: '优先补弱' },
          { kp_id: 'kp4', reason: '复习巩固' },
          { kp_id: 'kp2', reason: '复习巩固' },
        ],
      }
      return route.fulfill({
        json: {
          code: 0,
          data: { points, path: pathByGoal[goal] || pathByGoal[''], has_edges: true },
        },
      })
    }
    if (path.startsWith('/api/v1/learning-path/prerequisites/')) {
      prereqRequests.push(url)
      const kpId = url.searchParams.get('kp_id')
      if (kpId === 'kp3') {
        return route.fulfill({
          json: { code: 0, data: { knowledge: '栈', count: 0, prerequisites: [] } },
        })
      }
      const name = kpId === 'kp2' ? '线性结构' : '数组'
      return route.fulfill({
        json: {
          code: 0,
          data: {
            knowledge: '栈',
            count: 1,
            prerequisites: [{ name, category: '概念', description: '先修说明', depth: 1, reason: '第 1 级前置' }],
          },
        },
      })
    }
    if (path === '/api/v1/learning-path/path-to-target') {
      const body = route.request().postDataJSON()
      targetBodies.push(body)
      const steps = body.kp_id === 'kp2'
        ? [{ name: '线性结构', category: '概念' }, { name: '栈', category: '概念' }]
        : [{ name: '队列', category: '概念' }]
      return route.fulfill({
        json: {
          code: 0,
          data: { target: body.target, paths: [steps], path_count: 1, fallback: false, target_node: null, related: [], reason: null },
        },
      })
    }
    if (path.startsWith('/api/v1/study/courses/2/reviews/')) {
      return route.fulfill({
        json: { code: 0, data: { ...question, question_id: Number(path.split('/').pop()) } },
      })
    }
    if (path === '/api/v1/practice/submit') {
      return route.fulfill({ json: { code: 0, data: { is_correct: true, correct_answer: 'true', pending: false } } })
    }
    return route.fulfill({ json: { code: 0, data: {} } })
  })

  // 旧学习路径推荐链接携带课程、资料、目标；kp_id 用于区分另一份资料中的同名「栈」。
  await page.goto(`${BASE}/student?tab=path&course_id=2&document_id=11&goal=kp2&kp_id=kp3`)
  await expect(page).toHaveURL(/\/mastery\?/)
  const redirected = new URL(page.url())
  expect(redirected.searchParams.get('course_id')).toBe('2')
  expect(redirected.searchParams.get('document_id')).toBe('11')
  expect(redirected.searchParams.get('goal')).toBe('kp2')
  expect(redirected.searchParams.get('kp_id')).toBe('kp3')

  await expect(page.getByRole('heading', { name: '掌握度与路径' })).toBeVisible()
  await expect(page.locator('.current-course')).toContainText('数据结构与算法')
  await expect(page.getByText('学习路径推荐')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: '个人学习路径' })).toBeVisible()
  await expect(page.locator('.path-section')).toHaveCount(1)
  await expect(page.locator('.path-chain')).toHaveCount(1)

  // 目标路径按掌握度接口返回顺序展示，不重新按旧推荐器排序。
  await expect(page.locator('.path-chain .chain-name')).toHaveText(['线性结构', '栈'])
  await expect(page.locator('.path-chain .chain-node.is-next')).toContainText('线性结构')

  // 目标详情保留旧「目标路径」面板的结构性先修链，并带 kp_id/document_id 精确查询。
  await expect.poll(() => targetBodies.length).toBeGreaterThan(0)
  expect(targetBodies[0]).toMatchObject({
    target: '栈', course_id: '2', document_id: '11', kp_id: 'kp2',
  })
  await expect(page.locator('.goal-detail')).toContainText('图谱中的先修链')
  await expect(page.locator('.goal-detail')).toContainText('线性结构')
  await expect(page.locator('.goal-detail')).toContainText('栈')

  // 旧链接带来的 kp_id 指向资料 12 的同名「栈」：查询范围必须限定在资料 12。
  await expect.poll(() => prereqRequests.length).toBeGreaterThan(0)
  const legacyQuery = prereqRequests[0]
  expect(legacyQuery.searchParams.get('course_id')).toBe('2')
  expect(legacyQuery.searchParams.get('document_id')).toBe('12')
  expect(legacyQuery.searchParams.get('kp_id')).toBe('kp3')
  await expect(page.getByTestId('prereq-scope')).toContainText('算法补充.pdf')
  await expect(page.locator('.prereq-result')).toContainText('暂无前置知识')

  // 从路径节点进入前置查询：使用该节点的 kp_id + 来源资料 11，不会串到资料 12 的同名项。
  prereqRequests.length = 0
  await page.locator('.chain-node[data-kp-id="kp2"]').getByRole('button', { name: '查前置知识' }).click()
  await expect.poll(() => prereqRequests.length).toBeGreaterThan(0)
  const nodeQuery = prereqRequests[0]
  expect(nodeQuery.searchParams.get('document_id')).toBe('11')
  expect(nodeQuery.searchParams.get('kp_id')).toBe('kp2')
  await expect(page.getByTestId('prereq-scope')).toContainText('数据结构讲义.pdf')
  await expect(page.locator('.prereq-result')).toContainText('线性结构')

  // 掌握详情可按状态筛选，并保留作答/自评信息；未评估知识点明确标注。
  await page.getByRole('button', { name: /未评估/ }).click()
  await expect(page.locator('.detail-list .point-item')).toHaveCount(1)
  await expect(page.locator('.detail-list')).toContainText('另一份资料中的同名知识点')
  await expect(page.locator('.detail-list')).toContainText('尚未评估')
  await page.getByRole('button', { name: /全部/ }).click()

  // 从掌握详情设置另一个目标：只更新一个目标选择器对应的主路径与目标详情。
  await page.locator('.point-item').filter({ hasText: '队列' }).getByRole('button', { name: '设为目标' }).click()
  await expect.poll(() => masteryGoals[masteryGoals.length - 1]).toBe('kp4')
  await expect(page.locator('.path-chain .chain-name')).toHaveText(['队列'])
  await expect.poll(() => targetBodies[targetBodies.length - 1]?.kp_id).toBe('kp4')
  await expect(page.locator('.goal-detail')).toContainText('队列')

  // 从推荐节点开始练习，关闭弹窗后重新读取掌握度与路径（用于练习后的更新）。
  const masteryCallsBeforePractice = masteryGoals.length
  await page.locator('.chain-node[data-kp-id="kp4"]').getByRole('button', { name: '开始练习' }).click()
  await expect(page.getByRole('dialog')).toContainText(question.stem)
  await page.getByRole('dialog').getByText('正确', { exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: '提交答案' }).click()
  await expect(page.getByRole('dialog')).toContainText('回答正确')
  await page.getByRole('dialog').getByRole('button', { name: '返回学习路径' }).click()
  await expect.poll(() => masteryGoals.length).toBeGreaterThan(masteryCallsBeforePractice)
})

test('无先修关系、无练习资料时的空状态与可用操作', async ({ page }) => {
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    if (url.pathname === '/api/v1/study/home') return route.fulfill({ json: { code: 0, data: home } })
    if (url.pathname === '/api/v1/documents') return route.fulfill({ json: { code: 0, data: docs } })
    if (url.pathname === '/api/v1/profile') return route.fulfill({ json: { code: 0, data: student } })
    if (url.pathname === '/api/v1/study/courses/2/mastery') {
      return route.fulfill({
        json: {
          code: 0,
          data: {
            has_edges: false,
            points: [{
              kp_id: 'kp3', name: '栈', description: '',
              mastery: null, attempts: 0, level: '未评估', days_since: null,
            }],
            path: [],
          },
        },
      })
    }
    return route.fulfill({ json: { code: 0, data: {} } })
  })

  await page.goto(BASE + '/mastery?course_id=2')
  await expect(page.locator('.current-course')).toContainText('数据结构与算法')
  await expect(page.locator('.summary')).toContainText('未评估')
  await expect(page.locator('.summary')).toContainText('暂无作答与自评')
  await expect(page.getByText('暂无可用先修关系，按薄弱程度和复习间隔排序。')).toBeVisible()
  await expect(page.locator('.path-body')).toContainText('暂无学习步骤')
  await expect(page.locator('.detail-list')).toContainText('尚未评估')
  await expect(page.locator('.detail-list')).toContainText('暂无关联练习或资料，可先查看前置知识')
  await expect(page.getByRole('button', { name: '开始练习' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: '阅读讲义' })).toHaveCount(0)
})

test('深色主题与 390px 窄屏：新合并页面的表面、文字与边框都走语义 token', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.addInitScript(() => localStorage.setItem('kg_theme', 'dark'))
  await page.route('**/api/v1/**', async route => {
    const url = new URL(route.request().url())
    const path = url.pathname
    if (path === '/api/v1/study/home') {
      return route.fulfill({ json: { code: 0, data: { courses: [{ course_id: 2, course_name: '数据结构与算法' }], tasks: [], materials: [] } } })
    }
    if (path === '/api/v1/documents') return route.fulfill({ json: { code: 0, data: docs } })
    if (path === '/api/v1/profile') return route.fulfill({ json: { code: 0, data: student } })
    if (path === '/api/v1/study/courses/2/mastery') {
      return route.fulfill({
        json: {
          code: 0,
          data: {
            points,
            path: [
              { kp_id: 'kp1', reason: '先修基础 · 优先补弱' },
              { kp_id: 'kp2', reason: '目标知识点' },
            ],
            has_edges: true,
          },
        },
      })
    }
    if (path.startsWith('/api/v1/learning-path/prerequisites/')) {
      return route.fulfill({
        json: {
          code: 0,
          data: {
            knowledge: '栈',
            count: 1,
            prerequisites: [{ name: '线性结构', category: '概念', description: '先修说明', depth: 1, reason: '第 1 级前置' }],
          },
        },
      })
    }
    if (path === '/api/v1/learning-path/path-to-target') {
      return route.fulfill({
        json: {
          code: 0,
          data: {
            target: '栈',
            paths: [[{ name: '线性结构', category: '概念' }, { name: '栈', category: '概念' }]],
            fallback: false,
            related: [],
            reason: null,
          },
        },
      })
    }
    return route.fulfill({ json: { code: 0, data: {} } })
  })

  // 带目标、资料和同名知识点，确保目标详情/路径链/前置面板/掌握详情全部渲染。
  await page.goto(`${BASE}/mastery?course_id=2&goal=kp2&document_id=11&kp_id=kp3`)
  await expect(page.locator('html')).toHaveClass(/\bdark\b/)
  await expect(page.locator('.path-chain')).toBeVisible()
  await expect(page.locator('.goal-detail')).toContainText('图谱中的先修链')
  await expect(page.locator('.prereq-result')).toContainText('线性结构')
  await expect(page.locator('.detail-list')).toContainText('尚未评估')

  const layout = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }))
  expect(layout.scrollWidth).toBeLessThanOrEqual(layout.innerWidth)

  // 按《前端响应式与无障碍规范》：深色下不应残留大面积浅色表面。
  const brightSurfaces = await page.evaluate(() => {
    const bright = []
    for (const el of document.querySelectorAll('body *')) {
      const own = getComputedStyle(el)
      const rect = el.getBoundingClientRect()
      if (rect.width * rect.height <= 24 * 16 || own.visibility === 'hidden' || own.display === 'none') continue
      const match = own.backgroundColor.match(/rgba?\(([^)]+)\)/)
      if (!match) continue
      const [r, g, b, alpha = 1] = match[1].split(/[ ,/]+/).filter(Boolean).map(Number)
      if (alpha < 0.5 || (r * 0.299 + g * 0.587 + b * 0.114) <= 232) continue
      if (el.closest('.skip-link')) continue
      bright.push(`${el.tagName}.${String(el.className).slice(0, 60)} ${own.backgroundColor}`)
    }
    return bright
  })
  expect(brightSurfaces).toEqual([])
})
