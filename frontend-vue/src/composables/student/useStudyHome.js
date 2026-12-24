import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../../api'
import { useAppStore } from '../../stores/app'
import { listReadingProgress } from '../../utils/readingProgress'
import { useLatestRequest } from '../useLatestRequest'

export function useStudyHome() {
  const store = useAppStore()
  const request = useLatestRequest()
  const data = ref(null)
  const error = ref('')
  const loading = ref(false)
  const now = ref(Date.now())
  const session = ref(null)
  const feedback = ref([])
  const seen = ref([])
  const readings = ref([])
  const seenKey = 'kg_feedback_seen_' + store.user.user_id
  let clockOffset = 0
  let timer

  const courses = computed(() => new Map(data.value?.courses.map(c => [c.course_id, c.course_name])))
  function courseName(row) {
    return courses.value.get(row.course_id) || '课程'
  }

  // 只把当前账号在本机的阅读位置附加到服务端仍然允许访问的文档上。
  function syncReadings(materials) {
    const valid = new Map(materials.map(d => [String(d.doc_id), d]))
    const recent = []
    for (const position of listReadingProgress(100)) {
      const doc = valid.get(String(position.docId))
      if (!doc || String(doc.course_id) !== String(position.courseId)) continue
      recent.push({ ...doc, position })
      if (recent.length === 3) break
    }
    readings.value = recent.length ? recent : materials.slice(0, 3)
  }

  function syncFeedback(rows) {
    feedback.value = rows
    try {
      const saved = JSON.parse(localStorage.getItem(seenKey) || '[]')
      seen.value = Array.isArray(saved) ? saved : []
    } catch { /* 本地记录不可用时仍可查看全部评语 */ }
  }
  const feedbackKey = row => row.record_id + '/' + row.graded_at
  const isUnread = row => row.grade_status === 'GRADED' && !(row.seen ?? seen.value.includes(feedbackKey(row)))
  const unread = computed(() => feedback.value.filter(isUnread))
  function markRead(row) {
    if (!isUnread(row)) return
    if (row.message_key) {
      const msg = data.value.messages.find(m => m.key === row.message_key)
      row.seen = true
      if (msg) msg.seen = true
      api.readMessages([row.message_key]).catch(() => {
        row.seen = false
        if (msg) msg.seen = false
        ElMessage.warning('未能同步已读状态')
      })
      return
    }
    seen.value = [feedbackKey(row), ...seen.value].slice(0, 100)
    try { localStorage.setItem(seenKey, JSON.stringify(seen.value)) } catch { /* 本次访问仍生效 */ }
  }

  const tasks = computed(() => (data.value?.tasks || []).map(t => ({
    ...t,
    state: t.state === 'open' && t.due_ts * 1000 <= now.value ? 'expired' : t.state,
  })))
  const openTasks = computed(() => tasks.value.filter(t => t.state === 'open'))
  const history = computed(() => tasks.value.filter(t => t.state !== 'open').reverse())

  async function load() {
    const { token, signal } = request.beginRead()
    loading.value = true
    error.value = ''
    try {
      const home = await api.studyHome({ signal })
      if (!request.isLatest(token)) return
      data.value = home
      clockOffset = home.now * 1000 - Date.now()
      now.value = Date.now() + clockOffset
      syncReadings(home.materials)
      syncFeedback(home.feedback)
    } catch (e) {
      if (request.isLatest(token)) error.value = e.message || '加载失败'
    } finally {
      if (request.isLatest(token)) loading.value = false
    }
  }

  function start(row) {
    session.value = { ...row, title: row.title || '错题补练', course: courseName(row) }
  }
  function closeSession() {
    session.value = null
    load()
  }
  function visible() {
    if (!document.hidden && !session.value) load()
  }
  onMounted(() => {
    load()
    timer = window.setInterval(() => { now.value = Date.now() + clockOffset }, 1000)
    document.addEventListener('visibilitychange', visible)
  })
  onBeforeUnmount(() => {
    clearInterval(timer)
    document.removeEventListener('visibilitychange', visible)
  })
  return {
    store, data, now, loading, error, courseName, readings, feedback, isUnread, unread,
    markRead, openTasks, history, session, start, closeSession, load,
  }
}
