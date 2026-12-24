<template>
  <div class="sa-page">
    <header class="sa-head">
      <div>
        <p class="sa-kicker">考试 · 签到 · 课堂互动 · 请假</p>
        <h1>考试与课堂</h1>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="refreshAll">刷新</el-button>
    </header>

    <!-- ============ 考试作答视图 ============ -->
    <template v-if="taking">
      <section class="card exam-taking">
        <div class="exam-bar">
          <div>
            <h2>{{ taking.task.title }}</h2>
            <p class="muted">
              {{ taking.task.kind === 'EXAM' ? '考试' : '限时测验' }} · 共 {{ taking.questions.length }} 题
            </p>
          </div>
          <div class="countdown" :class="{ danger: remaining <= 60 }">
            <el-icon><Timer /></el-icon> {{ fmtRemaining(remaining) }}
          </div>
        </div>
        <article v-for="q in taking.questions" :key="q.question_id" class="question">
          <div class="q-head">
            <b>{{ q.number }}.</b>
            <el-tag size="small">{{ q.q_type_label }}</el-tag>
            <span class="q-stem">{{ q.stem }}</span>
            <el-tag v-if="taking.answeredIds.includes(q.question_id)" type="info" size="small">已作答</el-tag>
          </div>
          <div v-if="!taking.answeredIds.includes(q.question_id) && !submitted[q.question_id]" class="q-body">
            <template v-if="q.q_type === 'SINGLE'">
              <el-radio-group v-model="answers[q.question_id]">
                <el-radio v-for="o in q.options" :key="o.key" :value="o.key">{{ o.key }}. {{ o.text }}</el-radio>
              </el-radio-group>
            </template>
            <template v-else-if="q.q_type === 'MULTI'">
              <el-checkbox-group v-model="answers[q.question_id]">
                <el-checkbox v-for="o in q.options" :key="o.key" :value="o.key">{{ o.key }}. {{ o.text }}</el-checkbox>
              </el-checkbox-group>
            </template>
            <template v-else-if="q.q_type === 'JUDGE'">
              <el-radio-group v-model="answers[q.question_id]">
                <el-radio value="true">正确</el-radio>
                <el-radio value="false">错误</el-radio>
              </el-radio-group>
            </template>
            <template v-else-if="q.q_type === 'FILL'">
              <div v-for="b in q.options" :key="b.key" class="fill-row">
                <span>{{ b.label || ('第' + b.key + '空') }}：</span>
                <el-input v-model="answers[q.question_id][b.key]" size="small" style="max-width: 260px" />
              </div>
            </template>
            <template v-else>
              <el-input v-model="answers[q.question_id]" type="textarea" :rows="3" placeholder="请填写解答" />
            </template>
            <el-button type="primary" size="small" class="mt" :loading="submitting === q.question_id"
                       @click="submitQuestion(q)">提交本题</el-button>
          </div>
          <div v-if="submitted[q.question_id]" class="q-result" :class="resultClass(submitted[q.question_id])">
            <template v-if="submitted[q.question_id].pending">已提交，待教师批改</template>
            <template v-else>
              {{ submitted[q.question_id].is_correct ? '回答正确' : '回答错误' }} · 得分 {{ submitted[q.question_id].score }}
              <span v-if="!submitted[q.question_id].is_correct" class="muted">
                · 正确答案：{{ formatAnswer(submitted[q.question_id].correct_answer) }}
              </span>
              <div v-if="submitted[q.question_id].analysis" class="muted">解析：{{ submitted[q.question_id].analysis }}</div>
            </template>
          </div>
        </article>
        <div class="exam-foot">
          <el-button type="primary" :loading="finishing" @click="finishExam">交卷</el-button>
        </div>
      </section>
    </template>

    <template v-else>
      <el-tabs v-model="activeTab" class="sa-tabs">
        <!-- ============ 我的考试 ============ -->
        <el-tab-pane label="我的考试" name="exams">
          <section class="card">
            <div class="card-head">
              <h2>考试与限时测验</h2>
              <span class="muted">共 {{ exams.length }} 场</span>
            </div>
            <el-table :data="exams" size="small" empty-text="暂无考试安排">
              <el-table-column prop="title" label="名称" min-width="150" />
              <el-table-column prop="course_name" label="课程" min-width="120" />
              <el-table-column label="类型" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.kind === 'EXAM' ? 'danger' : 'warning'">{{ row.kind === 'EXAM' ? '考试' : '限时测验' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="开放时间" min-width="210">
                <template #default="{ row }">{{ fmtTs(row.start_ts) }} ~ {{ fmtTs(row.due_ts) }}</template>
              </el-table-column>
              <el-table-column label="限时" width="80">
                <template #default="{ row }">{{ row.duration_min }} 分钟</template>
              </el-table-column>
              <el-table-column label="状态" width="100">
                <template #default="{ row }">
                  <el-tag size="small" :type="stateTagType(row)">
                    {{ stateText(row) }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="成绩" width="80">
                <template #default="{ row }">{{ row.score ?? '—' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="130">
                <template #default="{ row }">
                  <el-button v-if="row.state === 'ongoing'" type="primary" size="small" @click="enterExam(row)">
                    {{ row.attempt_status === 'IN_PROGRESS' ? '继续作答' : '开始作答' }}
                  </el-button>
                  <span v-else-if="row.state === 'finished'" class="muted">{{ row.attempt_status === 'TIMEOUT' ? '超时交卷' : '已交卷' }}</span>
                  <span v-else class="muted">{{ row.state === 'upcoming' ? '未开始' : '已结束' }}</span>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>

        <!-- ============ 课堂签到与互动 ============ -->
        <el-tab-pane label="课堂签到与互动" name="classroom">
          <section class="card">
            <div class="card-head"><h2>课堂签到</h2></div>
            <div class="tools">
              <el-input v-model="signCode" placeholder="输入 6 位签到码" style="width: 200px" maxlength="6" />
              <el-button type="primary" :loading="signing" @click="signByCode">输入签到码签到</el-button>
            </div>
            <el-table :data="myAttendance" size="small" class="mt" empty-text="暂无签到记录">
              <el-table-column prop="title" label="签到活动" min-width="150" />
              <el-table-column prop="course_name" label="课程" min-width="120" />
              <el-table-column prop="code" label="签到码" width="90" />
              <el-table-column label="时间" min-width="180">
                <template #default="{ row }">{{ fmtTs(row.start_ts) }} ~ {{ fmtTs(row.end_ts) }}</template>
              </el-table-column>
              <el-table-column label="我的状态" width="100">
                <template #default="{ row }">
                  <el-tag v-if="row.status" size="small" :type="row.status === 'PRESENT' ? 'success' : 'info'">{{ attendLabel(row.status) }}</el-tag>
                  <span v-else class="muted">未签到</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="110">
                <template #default="{ row }">
                  <el-button v-if="row.active && !row.status" type="primary" size="small" @click="signBySession(row)">立即签到</el-button>
                  <span v-else class="muted">{{ row.active ? '已签' : '已结束' }}</span>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head">
              <h2>课堂互动</h2>
              <el-select v-model="interactionCourseId" placeholder="选择课程" size="small" style="width: 220px" @change="loadInteractions">
                <el-option v-for="c in myCourses" :key="c.course_id" :label="c.course_name" :value="c.course_id" />
              </el-select>
            </div>
            <div v-if="!interactions.length" class="muted">该课程暂无课堂互动</div>
            <article v-for="it in interactions" :key="it.interaction_id" class="interaction">
              <div class="q-head">
                <el-tag size="small" :type="it.kind === 'POLL' ? 'success' : 'info'">{{ it.kind === 'POLL' ? '投票' : '简答' }}</el-tag>
                <b>{{ it.title }}</b>
                <el-tag v-if="it.closed" size="small" type="info">已结束</el-tag>
              </div>
              <template v-if="it.kind === 'POLL'">
                <el-radio-group v-model="answersByInteraction[it.interaction_id]" :disabled="it.closed">
                  <el-radio v-for="opt in it.options" :key="opt" :value="opt">{{ opt }}</el-radio>
                </el-radio-group>
              </template>
              <template v-else>
                <el-input v-model="answersByInteraction[it.interaction_id]" type="textarea" :rows="2"
                          :disabled="it.closed" placeholder="填写你的回答" />
              </template>
              <div class="tools mt">
                <el-button v-if="!it.closed" type="primary" size="small" @click="respond(it)">提交回答</el-button>
                <el-tag v-if="it.my_answer" size="small" type="success">我的回答：{{ it.my_answer }}</el-tag>
              </div>
            </article>
          </section>
        </el-tab-pane>

        <!-- ============ 作业请假 ============ -->
        <el-tab-pane label="作业请假" name="leaves">
          <section class="card">
            <div class="card-head"><h2>我的作业</h2><span class="muted">如遇特殊情况可向教师申请请假延期</span></div>
            <el-table :data="homeTasks" size="small" empty-text="暂无待完成作业">
              <el-table-column prop="title" label="作业" min-width="150" />
              <el-table-column prop="course_name" label="课程" min-width="120" />
              <el-table-column label="截止时间" width="160">
                <template #default="{ row }">{{ fmtTs(row.effective_due_ts || row.due_ts) }}</template>
              </el-table-column>
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.state === 'open' ? 'success' : 'info'">{{ taskStateLabel(row.state) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="我的请假" width="110">
                <template #default="{ row }">
                  <el-tag v-if="latestLeave(row.task_id)" size="small" :type="leaveTagType(latestLeave(row.task_id).status)">
                    {{ leaveLabel(latestLeave(row.task_id).status) }}
                  </el-tag>
                  <span v-else class="muted">—</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="100">
                <template #default="{ row }">
                  <el-button link type="primary" :disabled="latestLeave(row.task_id)?.status === 'PENDING'" @click="openLeave(row)">申请请假</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>
          <section class="card">
            <div class="card-head"><h2>我的请假记录</h2></div>
            <el-table :data="myLeaves" size="small" empty-text="暂无请假记录">
              <el-table-column prop="task_title" label="作业" min-width="150" />
              <el-table-column prop="reason" label="请假理由" min-width="160" />
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="leaveTagType(row.status)">{{ leaveLabel(row.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="批准后截止" width="160">
                <template #default="{ row }">{{ row.approved_due_ts ? fmtTs(row.approved_due_ts) : '—' }}</template>
              </el-table-column>
              <el-table-column label="审批说明" min-width="140">
                <template #default="{ row }">{{ row.review_note || '—' }}</template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>
      </el-tabs>
    </template>

    <!-- 请假申请对话框 -->
    <el-dialog v-model="leaveDialog.visible" :title="`申请请假 · ${leaveDialog.task?.title || ''}`" width="480px">
      <el-form label-width="110px" size="small">
        <el-form-item label="请假理由">
          <el-input v-model="leaveDialog.reason" type="textarea" :rows="3" maxlength="300" show-word-limit placeholder="请说明请假原因" />
        </el-form-item>
        <el-form-item label="期望截止时间">
          <el-date-picker v-model="leaveDialog.requestedDue" type="datetime" value-format="x"
                          placeholder="可选：期望延长的截止时间" style="width: 100%" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="leaveDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="submitLeave">提交申请</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Refresh, Timer } from '@element-plus/icons-vue'
import { api } from '../api'

const loading = ref(false)
const activeTab = ref('exams')
const exams = ref([])
const myCourses = ref([])
const myAttendance = ref([])
const interactionCourseId = ref(null)
const interactions = ref([])
const answersByInteraction = reactive({})
const signCode = ref('')
const signing = ref(false)
const homeTasks = ref([])
const myLeaves = ref([])
const leaveDialog = reactive({ visible: false, task: null, reason: '', requestedDue: null })

const taking = ref(null)
const answers = reactive({})
const submitted = reactive({})
const submitting = ref(null)
const finishing = ref(false)
const remaining = ref(0)
let timerId = null

const fmtTs = (ts) => {
  if (!ts) return '—'
  const d = new Date(Number(ts) * 1000)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
const fmtRemaining = (sec) => {
  const s = Math.max(0, Math.floor(sec))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}`
}
const stateText = (row) => {
  if (row.state === 'finished') return row.attempt_status === 'TIMEOUT' ? '超时交卷' : '已交卷'
  return { upcoming: '未开始', ongoing: '进行中', ended: '已结束' }[row.state] || row.state
}
const stateTagType = (row) => {
  if (row.state === 'finished') return 'success'
  return { upcoming: 'info', ongoing: 'success', ended: 'info' }[row.state] || 'info'
}
const taskStateLabel = (s) => ({ open: '进行中', done: '已完成', expired: '已截止', unavailable: '题目异常' }[s] || s)
const leaveLabel = (s) => ({ PENDING: '待审批', APPROVED: '已批准', REJECTED: '已拒绝' }[s] || s)
const leaveTagType = (s) => ({ PENDING: 'warning', APPROVED: 'success', REJECTED: 'danger' }[s] || 'info')
const attendLabel = (s) => ({ PRESENT: '已签到', LATE: '迟到', LEAVE: '请假', ABSENT: '缺勤' }[s] || s)
const formatAnswer = (ans) => {
  if (ans === null || ans === undefined) return ''
  if (Array.isArray(ans)) return ans.join('、')
  if (typeof ans === 'object') return Object.values(ans).join('、')
  return String(ans)
}
const resultClass = (r) => (r.pending ? 'pending' : r.is_correct ? 'correct' : 'wrong')

async function refreshAll() {
  loading.value = true
  try {
    const [examsData, attData, homeData, leavesData, courseData] = await Promise.all([
      api.myExams(),
      api.myAttendance(),
      api.studyHome(),
      api.myLeaves(),
      api.getMyCourses({ status: 'approved', page_size: 100 }),
    ])
    exams.value = examsData.exams || []
    myAttendance.value = attData.sessions || []
    myLeaves.value = leavesData.leaves || []
    myCourses.value = courseData.items || []
    const courseNames = new Map((homeData.courses || []).map(c => [c.course_id, c.course_name]))
    homeTasks.value = (homeData.tasks || []).map(t => ({
      ...t, course_name: courseNames.get(t.course_id) || '',
    }))
    if (!interactionCourseId.value && myCourses.value.length) {
      interactionCourseId.value = myCourses.value[0].course_id
    }
    if (interactionCourseId.value) await loadInteractions()
  } catch (e) {
    ElMessage.error(e?.message || '加载失败')
  } finally {
    loading.value = false
  }
}

async function loadInteractions() {
  if (!interactionCourseId.value) return
  try {
    const data = await api.listInteractions(interactionCourseId.value)
    interactions.value = data.interactions || []
    for (const it of interactions.value) {
      if (answersByInteraction[it.interaction_id] === undefined) {
        answersByInteraction[it.interaction_id] = it.my_answer || (it.kind === 'POLL' ? '' : '')
      }
    }
  } catch (e) { ElMessage.error(e?.message || '加载课堂互动失败') }
}

/* ---------- 考试 ---------- */
function initAnswer(q) {
  if (answers[q.question_id] !== undefined) return
  if (q.q_type === 'MULTI') answers[q.question_id] = []
  else if (q.q_type === 'FILL') {
    const obj = {}
    ;(q.options || []).forEach(b => { obj[b.key] = '' })
    answers[q.question_id] = obj
  } else answers[q.question_id] = ''
}

async function enterExam(row) {
  try {
    const data = await api.startExam(row.course_id, row.task_id)
    taking.value = { ...data, course_id: row.course_id }
    Object.keys(answers).forEach(k => delete answers[k])
    Object.keys(submitted).forEach(k => delete submitted[k])
    data.questions.forEach(initAnswer)
    remaining.value = data.remaining_sec
    startTimer()
  } catch (e) { ElMessage.error(e?.message || '进入考试失败') }
}

function startTimer() {
  stopTimer()
  timerId = setInterval(() => {
    remaining.value -= 1
    if (remaining.value <= 0) {
      remaining.value = 0
      stopTimer()
      autoFinish()
    }
  }, 1000)
}
function stopTimer() {
  if (timerId) { clearInterval(timerId); timerId = null }
}

async function submitQuestion(q) {
  const ans = answers[q.question_id]
  if (q.q_type === 'MULTI' && (!Array.isArray(ans) || !ans.length)) { ElMessage.warning('请选择答案'); return }
  if (q.q_type === 'FILL' && (!ans || !Object.values(ans).some(v => String(v).trim()))) { ElMessage.warning('请填写答案'); return }
  if (!['MULTI', 'FILL'].includes(q.q_type) && (ans === '' || ans === null || ans === undefined)) {
    ElMessage.warning('请填写答案'); return
  }
  try {
    submitting.value = q.question_id
    const res = await api.submitExamAnswer(taking.value.course_id, taking.value.task.task_id, {
      question_id: q.question_id, user_answer: ans,
    })
    submitted[q.question_id] = res
    if (!taking.value.answeredIds.includes(q.question_id)) taking.value.answeredIds.push(q.question_id)
    if (res.remaining_sec !== undefined) remaining.value = res.remaining_sec
  } catch (e) { ElMessage.error(e?.message || '提交失败') }
  finally { submitting.value = null }
}

async function finishExam(auto = false) {
  if (!taking.value || finishing.value) return
  try {
    finishing.value = true
    const res = await api.finishExam(taking.value.course_id, taking.value.task.task_id)
    stopTimer()
    ElMessage.success(auto ? '作答时间到，已自动交卷' : '交卷成功')
    await refreshAll()
    ElMessage.info(`成绩：${res.score} 分（已答 ${res.answered}/${res.question_count} 题）`)
    taking.value = null
  } catch (e) { ElMessage.error(e?.message || '交卷失败') }
  finally { finishing.value = false }
}
async function autoFinish() {
  if (!taking.value) return
  try {
    await api.finishExam(taking.value.course_id, taking.value.task.task_id)
    ElMessage.warning('作答时间已到，系统已自动交卷')
  } catch (e) { ElMessage.error(e?.message || '自动交卷失败') }
  taking.value = null
  await refreshAll()
}

/* ---------- 签到 ---------- */
async function signByCode() {
  const code = signCode.value.trim()
  if (!code) { ElMessage.warning('请输入签到码'); return }
  try {
    signing.value = true
    const res = await api.signAttendance({ code })
    ElMessage.success(res.already ? '你已经签到过了' : '签到成功')
    signCode.value = ''
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '签到失败') }
  finally { signing.value = false }
}
async function signBySession(row) {
  try {
    const res = await api.signAttendance({ session_id: row.session_id })
    ElMessage.success(res.already ? '你已经签到过了' : '签到成功')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '签到失败') }
}

/* ---------- 课堂互动 ---------- */
async function respond(it) {
  const answer = answersByInteraction[it.interaction_id]
  if (it.kind === 'SHORT' && !String(answer || '').trim()) { ElMessage.warning('请填写回答'); return }
  if (it.kind === 'POLL' && !answer) { ElMessage.warning('请选择一个选项'); return }
  try {
    await api.respondInteraction(it.interaction_id, answer)
    ElMessage.success('已提交')
    await loadInteractions()
  } catch (e) { ElMessage.error(e?.message || '提交失败') }
}

/* ---------- 请假 ---------- */
function latestLeave(taskId) {
  return myLeaves.value.find(l => l.task_id === taskId)
}
function openLeave(task) {
  leaveDialog.task = task
  leaveDialog.reason = ''
  leaveDialog.requestedDue = null
  leaveDialog.visible = true
}
async function submitLeave() {
  try {
    if (!leaveDialog.reason.trim()) { ElMessage.warning('请填写请假理由'); return }
    await api.applyLeave(leaveDialog.task.course_id, leaveDialog.task.task_id, {
      reason: leaveDialog.reason.trim(),
      requested_due_ts: leaveDialog.requestedDue ? Math.floor(Number(leaveDialog.requestedDue) / 1000) : null,
    })
    leaveDialog.visible = false
    ElMessage.success('请假申请已提交，等待教师审批')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '提交失败') }
}

onMounted(refreshAll)
onBeforeUnmount(stopTimer)
</script>

<style scoped>
.sa-page { max-width: 1100px; margin: 0 auto; padding-bottom: 40px; }
.sa-head { display: flex; justify-content: space-between; align-items: flex-end; margin-bottom: 12px; }
.sa-kicker { margin: 0 0 4px; font-size: 12px; color: #6b7280; }
.sa-head h1 { margin: 0; font-size: 24px; }
.sa-tabs { background: #fff; border: 1px solid #e5e7eb; border-radius: 12px; padding: 6px 16px 16px; }
.card { border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px; margin-top: 12px; background: #fff; }
.card-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; gap: 10px; flex-wrap: wrap; }
.card-head h2 { margin: 0; font-size: 15px; }
.tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.muted { color: #6b7280; font-size: 12px; }
.mb { margin-bottom: 10px; }
.mt { margin-top: 8px; }
.exam-bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.exam-bar h2 { margin: 0 0 4px; font-size: 18px; }
.exam-bar p { margin: 0; }
.countdown { display: flex; align-items: center; gap: 6px; font-size: 22px; font-weight: 700; color: #2563eb; font-variant-numeric: tabular-nums; }
.countdown.danger { color: #dc2626; }
.question { border-top: 1px solid #f0f2f5; padding: 12px 0; }
.q-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.q-stem { font-size: 14px; line-height: 1.6; }
.q-body { padding-left: 4px; display: flex; flex-direction: column; gap: 6px; }
.fill-row { display: flex; align-items: center; gap: 6px; }
.q-result { padding: 8px 10px; border-radius: 8px; font-size: 13px; }
.q-result.correct { background: #ecfdf5; color: #047857; }
.q-result.wrong { background: #fef2f2; color: #b91c1c; }
.q-result.pending { background: #fffbeb; color: #b45309; }
.exam-foot { margin-top: 14px; display: flex; justify-content: flex-end; }
.interaction { border-top: 1px solid #f0f2f5; padding: 10px 0; }

/* 深色模式：沿用全局语义色，避免白色卡片和暗色正文 */
html.dark .sa-kicker { color: var(--text-secondary); }
html.dark .sa-tabs { background: var(--bg-card); border-color: var(--border-light); }
html.dark .card { background: var(--bg-card); border-color: var(--border-light); }
html.dark .muted { color: var(--text-secondary); }
html.dark .countdown { color: var(--color-primary); }
html.dark .countdown.danger { color: var(--color-danger); }
html.dark .question,
html.dark .interaction { border-top-color: var(--border-light); }
html.dark .q-result.correct { background: rgba(61, 220, 151, .12); color: var(--color-success); }
html.dark .q-result.wrong { background: rgba(255, 138, 152, .12); color: var(--color-danger); }
html.dark .q-result.pending { background: rgba(251, 191, 36, .12); color: var(--color-warning); }
</style>
