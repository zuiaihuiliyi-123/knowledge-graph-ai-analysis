<template>
  <div class="study-home">
    <header class="welcome">
      <div>
        <p>{{ dateLabel }}</p>
        <h1>{{ greeting }}，{{ store.displayName }}</h1>
      </div>
      <div class="tools">
        <button class="quiet" aria-label="刷新工作台" title="刷新" :disabled="loading" @click="load">
          <el-icon :class="{ 'is-loading': loading }"><Refresh /></el-icon>
        </button>
        <router-link v-if="data?.messages" class="quiet" to="/messages">消息中心 {{ data.messages.filter(m => !m.seen).length || '' }}</router-link>
        <button v-else class="quiet" aria-label="查看反馈消息" @click="showMessages">
          <el-icon><Bell /></el-icon>消息 <b v-if="messageCount">{{ messageCount }}</b>
        </button>
      </div>
    </header>
    <section v-if="notices.length" class="panel" style="margin-bottom:16px"><h2>作业提醒</h2><button v-for="n in notices" :key="n.task_id" class="row message" @click="openNotice(n)">
          <div class="text"><strong><i v-if="!n.seen" />{{ n.reason ? '请订正' : '催交提醒' }} · {{ n.title }}</strong>
            <p>{{ courseName(n) }} · {{ deadline(n) }}截止</p><p v-if="n.reason">{{ n.reason }}</p>
          </div><span class="soft">去提交</span>
        </button></section>
    <el-alert v-if="error" type="error" show-icon :closable="false" title="未能更新工作台">
      {{ error }} <button class="link" @click="load">重新加载</button>
    </el-alert>
    <el-skeleton v-if="!data && loading" :rows="8" animated class="panel" />
    <section v-else-if="data && !data.courses.length" class="focus">
      <div class="copy">
        <span class="eyebrow">开始学习</span>
        <h2>加入你的第一门课</h2>
        <p>输入老师提供的加课码，或在课程中心发现课程。</p>
        <router-link class="primary" to="/course-center?tab=join">加入课程 <el-icon><Right /></el-icon></router-link>
        <router-link class="link" to="/course-center?tab=mine">查看申请</router-link>
      </div>
      <StudyArtwork />
    </section>
    <div v-else-if="data" class="columns">
      <div class="stack">
        <section class="panel todo">
          <div class="heading">
            <h2><el-icon><Calendar /></el-icon>今日待办 <small>{{ openTasks.length }}</small></h2>
            <button class="link" @click="showHistory = true">全部练习 <el-icon><ArrowRight /></el-icon></button>
          </div>
          <div class="focus">
            <div v-if="first" class="copy">
              <span class="eyebrow" :class="{ urgent: urgent(first) }">
                <el-icon><Clock /></el-icon>{{ deadline(first) }}截止
              </span>
              <h3>{{ first.title }}</h3>
              <p>{{ courseName(first) }}</p>
              <div class="meter">
                <progress :value="first.completed" :max="first.question_count" aria-label="作答进度" />
                已完成 {{ first.completed }}/{{ first.question_count }}
              </div>
              <button class="primary" @click="start(first)">
                {{ first.completed ? '继续第 ' + (first.next_no || first.completed + 1) + ' 题' : '开始练习' }} <el-icon><Right /></el-icon>
              </button>
            </div>
            <div v-else class="copy">
              <span class="eyebrow"><el-icon><CircleCheck /></el-icon>暂无待交练习</span>
              <h3>{{ suggestion.title }}</h3>
              <p>{{ suggestion.description }}</p>
              <button class="primary" @click="suggestion.action">{{ suggestion.label }} <el-icon><Right /></el-icon></button>
            </div>
            <StudyArtwork />
          </div>
          <div v-for="task in openTasks.slice(1, 4)" :key="task.task_id" class="row">
            <div class="text">
              <strong>{{ task.title }}</strong>
              <p>{{ courseName(task) }} · <span :class="{ urgent: urgent(task) }">{{ deadline(task) }}截止</span></p>
            </div>
            <span class="fraction">{{ task.completed }}/{{ task.question_count }}</span>
            <button class="soft" @click="start(task)">{{ task.completed ? '继续' : '开始' }}</button>
          </div>
          <button v-if="openTasks.length > 4" class="link more" @click="showHistory = true">
            还有 {{ openTasks.length - 4 }} 项待办
          </button>
          <button v-if="unavailable" class="link more" @click="showHistory = true">有练习题目变动，查看详情</button>
        </section>
        <section class="panel">
          <div class="heading">
            <h2><el-icon><Reading /></el-icon>{{ readings[0]?.position ? '继续学习' : '课程资料' }}</h2>
            <router-link class="link" to="/course-center?tab=mine">我的课程 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div v-for="doc in readings" :key="doc.doc_id" class="row">
            <span class="tile"><el-icon><Document /></el-icon></span>
            <div class="text">
              <strong>{{ doc.file_name }}</strong>
              <p>{{ courseName(doc) }}<template v-if="doc.position"> · {{ positionLabel(doc.position) }}</template></p>
              <router-link v-if="!store.learningDemo && doc.graph_status === 'COMPLETED'" class="link graph"
                :to="{ name: 'student', query: { tab: 'browse', course_id: doc.course_id, document_id: doc.doc_id } }">
                <el-icon><Share /></el-icon>知识图谱
              </router-link>
              <router-link v-if="!store.learningDemo && doc.graph_status === 'COMPLETED'" class="link graph"
                :to="{ name: 'student', query: { tab: 'qa', course_id: doc.course_id, document_id: doc.doc_id } }">
                <el-icon><ChatDotRound /></el-icon>问助教
              </router-link>
            </div>
            <router-link class="soft" :to="reader(doc)">{{ doc.position ? '继续阅读' : '阅读' }}</router-link>
          </div>
          <p v-if="!readings.length" class="empty">暂时没有可阅读的资料。老师发布后会在这里显示。</p>
          <p v-if="readings[0]?.position" class="note">阅读位置保存在本设备的浏览器中</p>
        </section>
      </div>

      <div class="stack">
        <section class="panel">
          <div class="heading">
            <h2><el-icon class="green"><ChatDotRound /></el-icon>教师反馈</h2>
            <button class="link" @click="showFeedback = true">查看全部 <el-icon><ArrowRight /></el-icon></button>
          </div>
          <button v-for="item in feedback.slice(0, 3)" :key="item.record_id" class="row message" @click="readFeedback(item)">
            <div class="text">
              <strong><i v-if="isUnread(item)" aria-label="未读" />{{ item.stem }}</strong>
              <p>{{ item.task_title || courseName(item) }} · {{ shortDate(item.graded_at || item.answered_at) }}</p>
              <p v-if="item.comment" class="quote">{{ item.comment }}</p>
            </div>
            <span v-if="item.grade_status === 'PENDING'" class="pending">待批改</span>
            <b v-else class="score">{{ item.score }} 分</b>
            <el-icon><ArrowRight /></el-icon>
          </button>
          <p v-if="!feedback.length" class="empty">提交填空题或解答题后，在这里查看批改进度和评语。</p>
        </section>

        <section class="panel">
          <div class="heading"><h2><el-icon class="amber"><Aim /></el-icon>建议复习</h2>
            <router-link class="link" to="/mastery">个人路径 <el-icon><ArrowRight /></el-icon></router-link>
          </div>
          <div v-for="item in data.reviews" :key="item.question_id" class="row">
            <div class="text">
              <strong>{{ item.kp_name || item.stem }}</strong>
              <p>{{ courseName(item) }} · 近 {{ item.attempts }} 次答错 {{ item.wrong }} 次</p>
            </div>
            <button class="soft" @click="start(item)">补练</button>
          </div>
          <p v-if="!data.reviews.length" class="empty">暂无需要补练的错题。这里会根据最近已批改的作答推荐复习内容。</p>
          <p v-else class="note">按知识点或单题统计最近三次作答，补练最近一次错题。</p>
        </section>
      </div>
    </div>

    <el-dialog v-model="showHistory" title="全部课后练习" width="min(520px, 94vw)" append-to-body>
      <div class="scroll">
        <div v-for="task in [...openTasks, ...history]" :key="task.task_id" class="row">
          <div class="text">
            <strong>{{ task.title }}</strong>
            <p>{{ courseName(task) }} · {{ deadline(task) }}截止</p>
            <p>已提交 {{ task.completed }}/{{ task.question_count }} 题</p>
            <p v-if="task.state === 'unavailable'">部分题目已停用或删除，请联系老师。</p>
          </div>
          <button v-if="task.state === 'open'" class="soft" @click="showHistory = false; start(task)">进入练习</button>
          <span v-else class="status">{{ stateText[task.state] }}</span>
        </div>
        <p v-if="!data?.tasks.length" class="empty">还没有老师布置的课后练习</p>
      </div>
    </el-dialog>
    <el-dialog v-model="showFeedback" title="消息与教师反馈" width="min(560px, 94vw)" append-to-body>
      <div class="scroll">
        <button v-for="n in notices" :key="n.task_id" class="row message" @click="openNotice(n)">
          <div class="text"><strong><i v-if="!n.seen" />{{ n.reason ? '请订正' : '催交提醒' }} · {{ n.title }}</strong>
            <p>{{ courseName(n) }} · {{ deadline(n) }}截止</p><p v-if="n.reason">{{ n.reason }}</p>
          </div><span class="soft">去提交</span>
        </button>
        <p v-if="feedback.length" class="note">最近 50 条主观题作答及教师批改记录</p>
        <button v-for="item in feedback" :key="item.record_id" class="row message" @click="readFeedback(item)">
          <div class="text">
            <strong><i v-if="isUnread(item)" aria-label="未读" />{{ item.stem }}</strong>
            <p>{{ courseName(item) }} · {{ item.graded_at || item.answered_at }}</p>
          </div>
          <span class="status">{{ item.grade_status === 'PENDING' ? '待批改' : item.score + ' 分' }}</span>
          <el-icon><ArrowRight /></el-icon>
        </button>
        <p v-if="!feedback.length && !notices.length" class="empty">暂无反馈消息</p>
      </div>
    </el-dialog>
    <el-dialog v-if="detail" :model-value="true" title="作答详情" width="min(540px, 94vw)" append-to-body @close="detail = null">
      <article class="scroll detail">
        <p>{{ courseName(detail) }} · {{ detail.task_title || '自主练习' }}</p>
        <h3>{{ detail.stem }}</h3>
        <b>我的作答</b><p>{{ formatAnswer(detail.user_answer) }}</p>
        <template v-if="detail.grade_status === 'GRADED'">
          <b>本题得分 {{ detail.score }} 分</b><p>{{ detail.comment || '老师未填写评语' }}</p>
        </template>
        <b v-else>已提交，等待教师批改</b>
        <p class="note">{{ detail.graded_at ? '批改于 ' + detail.graded_at : '提交于 ' + detail.answered_at }}</p>
      </article>
    </el-dialog>
    <StudySessionDialog v-if="session" :session="session" @close="closeSession" />
  </div>
</template>

<script setup>
import { api } from '../api'
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Aim, ArrowRight, Bell, Calendar, ChatDotRound, CircleCheck, Clock, Document, Reading, Refresh, Right, Share,
} from '@element-plus/icons-vue'
import { useStudyHome } from '../composables/student/useStudyHome'
import { readingProgressLabel } from '../utils/readingProgress'
import { formatAnswer } from '../utils/question'
import StudyArtwork from '../components/student/StudyArtwork.vue'
import StudySessionDialog from '../components/student/StudySessionDialog.vue'

const {
  store, data, now, loading, error, courseName, readings, feedback, isUnread, unread,
  markRead, openTasks, history, session, start, closeSession, load,
} = useStudyHome()
const router = useRouter()
watch(data, value => {
  const { task_id, record_id } = router.currentRoute.value.query
  if (!value || (!task_id && !record_id)) return
  router.replace({ name: 'study-home' })
  const task = openTasks.value.find(t => t.task_id === Number(task_id))
  const row = feedback.value.find(r => r.record_id === Number(record_id))
  if (task) start(task)
  else if (row) readFeedback(row)
  else ElMessage.warning('消息对应的任务或反馈已更新')
})
const first = computed(() => openTasks.value[0])
const showHistory = ref(false)
const showFeedback = ref(false)
const detail = ref(null)
const stateText = { expired: '已截止', done: '已完成', unavailable: '暂不可用' }
const unavailable = computed(() => history.value.some(t => t.state === 'unavailable'))
const dateLabel = computed(() => new Date(now.value).toLocaleDateString('zh-CN', {
  month: 'long', day: 'numeric', weekday: 'long',
}))
const greeting = computed(() => {
  const h = new Date(now.value).getHours()
  return h < 6 ? '夜深了' : h < 12 ? '早上好' : h < 14 ? '中午好' : h < 18 ? '下午好' : '晚上好'
})

function urgent(task) {
  return task.due_ts * 1000 - now.value < 86400000
}
function deadline(task) {
  const due = new Date(task.due_ts * 1000)
  const today = new Date(now.value)
  const tomorrow = new Date(now.value)
  tomorrow.setDate(today.getDate() + 1)
  const day = due.toDateString() === today.toDateString() ? '今天'
    : due.toDateString() === tomorrow.toDateString() ? '明天'
      : due.toLocaleDateString('zh-CN')
  return day + ' ' + due.toTimeString().slice(0, 5) + ' '
}
function shortDate(time) {
  return time?.slice(5, 16).replace('-', '/')
}
function reader(doc) {
  return { name: 'reader', params: { docId: doc.doc_id }, query: { course_id: doc.course_id, from: 'study-home' } }
}
function positionLabel(p) {
  return (p.totalPages > 1 ? '第 ' + p.page + ' 页 · ' : '') + readingProgressLabel(p.percent)
}
function readFeedback(row) {
  markRead(row)
  detail.value = row
}
const notices = computed(() => (data.value?.notifications || []).filter(n => n.due_ts * 1000 > now.value))
const messageCount = computed(() => unread.value.length + notices.value.filter(n => !n.seen).length)
async function openNotice(n) {
  const task = openTasks.value.find(t => t.task_id === n.task_id)
  if (!task) return ElMessage.warning('作业状态已变化，请刷新')
  showFeedback.value = false
  start(task)
  try { await api.readNotice(n.task_id)
    n.seen = 1
    const msg = data.value.messages?.find(m => m.task_id === n.task_id && m.reminded === n.reminded)
    if (msg) msg.seen = true } catch { ElMessage.warning('未能同步已读状态') }
}
function showMessages() {
  if (notices.value.length) { showFeedback.value = true; return }
  if (unread.value.length === 1) readFeedback(unread.value[0])
  else showFeedback.value = true
}
const suggestion = computed(() => {
  const review = data.value.reviews[0]
  const doc = readings.value[0]
  if (unread.value.length) return {
    title: '老师有新反馈', description: '查看本次作答的得分与评语。', label: '查看反馈', action: showMessages,
  }
  if (review) return {
    title: '复习一下最近的错题', description: review.kp_name || review.stem, label: '开始补练', action: () => start(review),
  }
  if (doc) return {
    title: doc.position ? '接着上次的进度读' : '从课程资料开始', description: doc.file_name,
    label: doc.position ? '接着读' : '打开资料', action: () => router.push(reader(doc)),
  }
  return {
    title: '看看我的课程', description: '从课程中心进入学习空间。', label: '进入课程中心',
    action: () => router.push('/course-center?tab=mine'),
  }
})
</script>

<style scoped src="../styles/study-home.css"></style>
