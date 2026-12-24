import { test, expect } from '@playwright/test'
import { BASE } from './helpers'

for (const failed of ['usage', 'system']) {
  test(`系统监控在 ${failed} 请求失败时仍显示其余数据，重新检测可恢复`, async ({ page }) => {
    // 可直接测试生产构建，所有接口均由本用例模拟。
    if (process.env.KGU_TEST_DIST === '1') {
      await page.route('**/admin/system', route => route.fulfill({ path: 'dist/index.html' }))
      await page.route('**/assets/*', route => {
        const file = new URL(route.request().url()).pathname.split('/').pop()
        return route.fulfill({ path: 'dist/assets/' + file })
      })
    }
    await page.addInitScript(() => {
      localStorage.setItem('kg_token', 'test-token')
      localStorage.setItem('kg_user', JSON.stringify({ user_id: 1, role: 'admin', username: '测试管理员' }))
    })
    await page.route('**/health', route => route.fulfill({ json: { status: 'ok' } }))
    let broken = true
    await page.route('**/api/**', route => {
      const path = new URL(route.request().url()).pathname
      if (broken && path.endsWith('/admin/' + failed)) {
        return route.fulfill({ status: 500, json: { detail: '服务器内部错误' } })
      }
      const data = path.endsWith('/admin/system')
        ? { components: [{ key: 'mysql', label: '关系库 (MySQL)', available: true }] }
        : path.endsWith('/admin/usage')
          ? { totals: { calls: 7 }, groups: [{ label: '测试问答', calls: 7, tokens: 88 }] }
          : {}
      return route.fulfill({ json: { code: 0, data } })
    })
    await page.goto(BASE + '/admin/system')
    const db = page.getByText('关系库 (MySQL)', { exact: true })
    const usage = page.getByText('测试问答', { exact: true })
    await expect(failed === 'usage' ? db : usage).toBeVisible()
    const warning = page.getByText(failed === 'usage' ? 'AI 用量加载失败' : '系统状态加载失败', { exact: false })
    await expect(warning).toBeVisible()
    await expect(page.getByText(failed === 'usage' ? '总 token' : '平台数据规模', { exact: true })).toHaveCount(0)
    broken = false
    await page.getByRole('button', { name: '重新检测' }).click()
    await expect(db).toBeVisible()
    await expect(usage).toBeVisible()
    await expect(warning).toHaveCount(0)
  })
}
