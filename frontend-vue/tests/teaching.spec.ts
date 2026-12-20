import { test, expect } from '@playwright/test'
import { BASE } from './helpers'

// 所有请求均使用虚构数据。真实师生权限和统计由后端集成测试覆盖。
const teacher = { user_id: 42, username: '陈老师', role: 'teacher' }
const now = Math.floor(Date.now() / 1000)
const task = { course_id: 2, task_id: 3, title: '栈和队列', due_ts: now+8000, question_count: 1,
  available: 1, submitted: 2, total: 3, missing: 1, pending: 2, pending_students: 2 }
const question = { question_id: 7, q_type: 'ESSAY', stem:'请举例说明队列的应用', pending: 2, graded: 0, sort_no: 0 }
const root = '/api/v1/study/courses/2/tasks/3'

test.beforeEach(async ({page}) => {
  await page.addInitScript(user => {
    localStorage.setItem('kg_user', JSON.stringify(user))
    localStorage.setItem('kg_token', 'fake-token')
  }, teacher)
  await page.route('**/health', route => route.fulfill({json:{status:'ok'}}))
  await page.route('**/api/**', route => {
    const responses: Record<string,unknown> = {
      '/api/v1/profile': teacher,
      '/api/v1/study/teaching': { now, tasks:[task], courses:[{course_id:2, course_name:'数据结构',students:3}] },
      [root+'/report']: {now,task, course_name:'数据结构', questions:[question], weak:[],
        students:[{user_id:1,username:'张同学',answered:1,pending:1},{user_id:2,username:'李同学',answered:1,pending:1},
          {user_id:3,username:'王同学',answered:0,pending:0}]},
      [root+'/questions/7']: {question:{...question,answer:'排队'},records:[
        {record_id:12, user_id:1, grade_status:'PENDING',user_answer:'银行取号'},
        {record_id:13, user_id:2, grade_status:'PENDING',user_answer:'食堂排队'},
      ]},
      '/api/v1/grading/12': {grade_status:'GRADED',score:82,comment:'注意顺序'},
    }
    return route.fulfill({json:{code:0,data: responses[new URL(route.request().url()).pathname] || {}}})
  })
})

test('教师首页可进入未交齐名单，搜索并导出当前结果', async ({page}) => {
  await page.goto(BASE)
  await expect(page).toHaveURL(/course-center\/teaching/)
  await page.getByRole('link',{name:'未交齐 1 人',exact:true}).click()
  await expect(page.locator('.student')).toHaveCount(1)
  await expect(page.locator('.student')).toContainText('王同学')
  await page.getByRole('button',{name:'全部',exact:true}).click()
  await expect(page.locator('.student')).toHaveCount(3)
  await page.getByPlaceholder('搜索姓名、学号或账号').fill('张')
  await expect(page.locator('.student')).toHaveCount(1)
  const download = page.waitForEvent('download')
  await page.getByRole('button',{name:'导出当前名单'}).click()
  expect((await download).suggestedFilename()).toContain('栈和队列')
})

test('按题保存评分时携带任务编号，并切换到下一份待批答案', async ({page}) => {
  await page.goto(BASE)
  await page.getByRole('link',{name:/去批改/}).click()
  await page.getByRole('button',{name:'批改 · 2 份'}).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('银行取号')
  await dialog.getByRole('spinbutton').fill('82')
  await dialog.getByPlaceholder(/写下给学生/).fill('注意顺序')
  const save = page.waitForRequest('**/grading/12')
  await dialog.getByText('保存并批下一份').click()
  expect((await save).postDataJSON()).toEqual({task_id:3,score:82,comment:'注意顺序'})
  await expect(dialog).toContainText('食堂排队')
  await expect(dialog.getByRole('spinbutton')).toHaveValue('')
  await expect(dialog.getByPlaceholder(/写下给学生/)).toHaveValue('')
})

test('作业中心按进度筛选，手机上可直接打开易错分析', async ({page}) => {
  await page.setViewportSize({width:360,height:800})
  await page.goto(BASE)
  await page.getByRole('link',{name:/待批改作答/}).click()
  await expect(page.locator('.task')).toHaveCount(1)
  await page.getByRole('button',{name:'已截止'}).click()
  await expect(page.locator('.task')).toHaveCount(0)
  await page.getByRole('button',{name:'全部',exact:true}).click()
  await page.getByRole('link',{name:'易错分析'}).click()
  await expect(page.getByText('已判分的作答中暂无错题')).toBeVisible()
  expect(await page.locator('.app-main').evaluate(el=>el.scrollWidth)).toBeLessThanOrEqual(360)
})

test('错误后重试，无课程时提示先创建课程', async ({page}) => {
  let first = true
  await page.route('**/study/teaching', route => {
    if (first) {
      first=false
      return route.abort()
    }
    return route.fulfill({json:{code:0,data:{courses:[],tasks:[],now}}})
  })
  await page.goto(BASE)
  await page.getByRole('button',{name:'重试'}).click()
  await expect(page.getByRole('link',{name:'前往课程管理'})).toHaveAttribute('href','/teacher')
})
