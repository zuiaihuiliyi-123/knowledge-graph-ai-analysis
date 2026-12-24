import { test, expect } from '@playwright/test'

/**
 * CI 冒烟测试（不依赖任何种子数据 / 演示账号）。
 *
 * 与仓库里其它 spec 的区别：其它 spec 依赖本机种子数据与演示账号，只能在专用环境手动跑；
 * 本文件只通过公开 API 自行注册一次性教师账号、建一门空课，再验证页面能打开：
 *   登录页 → 教师注册 → 建课 → 教学监测页（学情分析两块新面板）→ 接口返回 200 且空数据不报 500。
 * CI 中由「前端端到端冒烟」job 以单端口（后端托管 dist）方式运行，见 .github/workflows/ci.yml。
 */
const BASE = process.env.KGU_BASE || 'http://localhost:5173'
const INVITE = process.env.KGU_TEACHER_INVITE_CODE || ''
const RUN = `ci_${Date.now().toString(36)}`
const PASSWORD = 'CiSmoke123456'

test.describe('CI 冒烟', () => {
  test('登录页可打开', async ({ page }) => {
    await page.goto(`${BASE}/login`)
    await expect(page.getByPlaceholder('请输入用户名')).toBeVisible({ timeout: 20000 })
  })

  test('教师注册 → 建课 → 教学监测展示掌握度与预警', async ({ page, request }) => {
    test.skip(!INVITE, '未配置 KGU_TEACHER_INVITE_CODE，跳过教师注册冒烟')
    const username = `${RUN}_t`
    const reg = await request.post(`${BASE}/api/v1/auth/register`, {
      data: { username, password: PASSWORD, role: 'teacher', teacher_invite_code: INVITE },
    })
    const regBody = await reg.json()
    expect(regBody.code, JSON.stringify(regBody)).toBe(0)

    const login = await request.post(`${BASE}/api/v1/auth/login`, {
      data: { username, password: PASSWORD },
    })
    const loginBody = await login.json()
    expect(loginBody.code, JSON.stringify(loginBody)).toBe(0)
    const token = loginBody.data.access_token
    const user = loginBody.data.user
    const headers = { Authorization: `Bearer ${token}` }

    const created = await request.post(`${BASE}/api/v1/courses`, {
      headers,
      data: { course_name: `${RUN} 冒烟课程`, join_mode: 'approval', is_public: 0 },
    })
    const createdBody = await created.json()
    expect(createdBody.code, JSON.stringify(createdBody)).toBe(0)
    const cid = createdBody.data.course_id

    await page.addInitScript(([t, u]) => {
      localStorage.setItem('kg_token', t as string)
      localStorage.setItem('kg_user', JSON.stringify(u))
    }, [token, user] as const)
    await page.goto(`${BASE}/teacher?tab=monitor&course_id=${cid}`)
    await expect(page.getByText('班级知识点掌握度')).toBeVisible({ timeout: 25000 })
    await expect(page.getByText('学情预警')).toBeVisible()
    await expect(page.getByText('导出报告')).toBeVisible()

    // 接口层：空课程返回 200 且 total_knowledge=0（不是 500）
    const mastery = await request.get(
      `${BASE}/api/v1/teacher/analytics/kp-mastery?course_id=${cid}`, { headers })
    const masteryBody = await mastery.json()
    expect(masteryBody.code, JSON.stringify(masteryBody)).toBe(0)
    expect(masteryBody.data.kp_source).toBe('empty')
    expect(masteryBody.data.total_knowledge).toBe(0)
    expect(masteryBody.data.avg_mastery).toBeNull()
  })
})
