import { onBeforeUnmount, ref } from 'vue'
import { useLatestRequest } from './useLatestRequest'

export function useTeaching(fetchData) {
  const data = ref(null)
  const loading = ref(false)
  const error = ref('')
  const now = ref(Date.now() / 1000)
  const req = useLatestRequest()
  let offset = 0
  const timer = setInterval(() => { now.value = Date.now() / 1000 + offset }, 15000)
  onBeforeUnmount(() => clearInterval(timer))
  async function load() {
    const { token, signal } = req.beginRead()
    loading.value = true
    error.value = ''
    try {
      const payload = await fetchData({ signal })
      if (!req.isLatest(token)) return
      data.value = payload
      now.value = payload.now
      offset = payload.now - Date.now() / 1000
    } catch (e) {
      if (req.isLatest(token)) {
        data.value = null
        error.value = e.message || '加载失败'
      }
    } finally {
      if (req.isLatest(token)) loading.value = false
    }
  }
  function state(t) {
    return t.available !== t.question_count ? '题目异常' : t.due_ts <= now.value ? '已截止' : '进行中'
  }
  return { data, error, loading, load, state, now }
}

export const dueLabel = ts => new Date(ts * 1000).toLocaleString('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
})
export const percent = (n, total) => total ? Math.round(n / total * 100) + '%' : '—'
export const assignmentLink = (task, tab) => ({
  name: 'assignment', params: { cid: task.course_id, tid: task.task_id }, query: { tab },
})
export const bankLink = course_id => ({ path: '/teacher', query: { tab: 'questions', course_id: course_id || undefined } })
