<template>
  <div class="teaching">
    <header class="top">
      <router-link to="/teacher/assignments"><el-icon><Back /></el-icon>返回作业管理</router-link>
      <button class="soft" :disabled="loading" @click="load"><el-icon><Refresh /></el-icon>刷新</button>
    </header>
    <el-alert v-if="error" :title="error" :closable="false" type="error"><button @click="load">重试</button></el-alert>
    <el-skeleton v-else-if="!data" animated :rows="7" />
    <template v-else>
      <section class="paper intro">
        <div class="bar">
          <div class="grow">
            <p class="course">{{ data.course_name }} · {{ state(task) }}</p>
            <h1>{{ task.title }}</h1>
            <p class="sub">{{ dueLabel(task.due_ts) }} 截止 · 共 {{ task.question_count }} 题</p>
          </div>
          <div class="actions">
            <button class="soft" @click="newDate = null; extending = true">延长截止</button>
            <button class="danger" :disabled="busy" @click="withdraw">撤回作业</button>
          </div>
        </div>
        <el-alert v-if="state(task)==='题目异常'" type="warning" :closable="false"
          title="部分题目已停用或删除，学生暂时无法继续作答。请核对题库后恢复题目或重新布置。" />
        <CourseworkTools :questions="data.questions" ref="tools" :task="task" :students="data.students" :course-name="data.course_name" />
        <div class="summary">
          <button @click="switchTo('all')">应交人数<b>{{ task.total }}</b></button>
          <button @click="switchTo('submitted')">已交齐<b>{{ task.submitted }}</b></button>
          <button @click="switchTo('missing')">未交齐<b>{{ task.missing }}</b></button>
          <button @click="switchTo('grading')">待批改<b class="warn">{{ task.pending }} 题</b></button>
        </div>
      </section>
      <section class="paper">
        <nav class="tabs">
          <button :aria-pressed="rosterTab" @click="switchTo('all')">收交名单</button>
          <button :aria-pressed="tab==='grading'" @click="switchTo('grading')">按题批改</button>
          <button :aria-pressed="tab==='weak'" @click="switchTo('weak')">易错分析</button>
        </nav>
        <template v-if="rosterTab">
          <div class="bar tools">
            <div class="segments">
              <button v-for="(name,key) in labels" :key="key" :aria-pressed="tab===key" @click="switchTo(key)">{{ name }}</button>
            </div>
            <el-input v-model="keyword" placeholder="搜索姓名、学号或账号" clearable :prefix-icon="Search" />
            <button class="soft" :disabled="!rows.length" @click="download"><el-icon><Download /></el-icon>导出当前名单</button>
          </div>
          <p>按发布时的学生名单统计。全部提交且批完后，各题等权计算百分制均分。</p>
          <div v-for="s in rows" :key="s.user_id" class="student">
            <div class="grow"><strong>{{ s.display_name || s.username }}</strong><p>{{ s.student_no || s.username }}</p></div>
            <div><span>{{ status(s) }}</span><p>已交 {{ s.answered }}/{{ task.question_count }} 题</p></div>
            <div><span>{{ s.pending ? s.pending+' 题待批' : s.score == null ? '—' : s.score+' 分' }}</span><p>{{ s.last_answer || '暂无提交' }}</p></div>
            <button v-if="s.answered" class="soft" @click="student = s; switchTo('grading', true)">查看作答</button>
          </div>
          <p v-if="!rows.length" class="empty">{{ task.total ? '当前筛选下没有学生' : '当前课程没有已加入的学生' }}</p>
        </template>
        <template v-else-if="tab==='grading'">
          <div v-if="student" class="bar">
            <strong>正在查看 {{ student.display_name || student.username }} 的作答</strong>
            <button class="soft" @click="student = null">查看全班</button>
          </div>
          <p v-else>{{ task.pending_students }} 名学生有待批作答。选择题目后可连续批改，保存后学生即可看到反馈。</p>
          <div v-for="q in data.questions" :key="q.question_id" class="line">
            <span class="icon blue">{{ q.sort_no + 1 }}</span>
            <div class="grow"><strong>{{ q.stem }}</strong>
              <p>{{ questionTypeLabel(q.q_type) }} · {{ q.kp_name || '未标注知识点' }} · 已判 {{ q.graded }} 人</p>
            </div>
            <button class="soft" @click="question = q">{{ student ? '查看' : q.pending ? '批改 · '+q.pending+' 份' : '查看作答' }}</button>
          </div>
        </template>
        <template v-else>
          <p>同一资料与主知识点下，至少错一道的学生数 ÷ 已有判分的学生数。未标注知识点的题目单独统计。</p>
          <div v-for="w in data.weak" :key="w.questions[0]" class="line">
            <div class="grow"><strong>{{ w.name }}</strong><div class="progress-line errors">
                <progress :value="w.wrong" :max="w.graded" aria-label="错答比例" />
                <span>{{ w.wrong }} / {{ w.graded }} 人答错</span>
              </div>
              <div class="actions">
                <button v-for="q in data.questions.filter(item => w.questions.includes(item.question_id))"
                  :key="q.question_id" class="soft" @click="question=q">第 {{ q.sort_no + 1 }} 题 · {{ q.graded ? q.wrong + '/' + q.graded + ' 人错' : '暂无判分' }}</button>
              </div>
            </div>
            <button class="soft" @click="tools.preview(w.questions[0])">生成补练</button>
            <b class="warn rate">{{ percent(w.wrong,w.graded) }}</b>
          </div>
          <p v-if="!data.weak.length" class="empty">已判分的作答中暂无错题</p>
        </template>
      </section>
      <AssignmentAnswers v-if="question" :key="question.question_id" :task="task" :qid="question.question_id"
        :students="data.students" :student="student" @close="question=null; load()" />
      <el-dialog v-model="extending" title="延长截止时间" width="min(420px,94vw)" append-to-body>
        <p>原截止时间为 {{ dueLabel(task.due_ts) }}。延期后未交齐的学生可继续提交，已提交的答案保持不变。</p>
        <el-date-picker v-model="newDate" type="datetime" placeholder="请选择新的截止时间" format="YYYY-MM-DD HH:mm" />
        <template #footer><el-button @click="extending=false">取消</el-button><el-button type="primary" :loading="busy" @click="extend">确认延期</el-button></template>
      </el-dialog>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Back, Download, Refresh, Search } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../api'
import { useTeaching, dueLabel, percent } from '../composables/useTeaching'
import { questionTypeLabel } from '../utils/question'
import CourseworkTools from '../components/teacher/CourseworkTools.vue'
import AssignmentAnswers from '../components/teacher/AssignmentAnswers.vue'
import '../styles/teaching.css'

const route = useRoute()
const router = useRouter()
const { data, error, loading, load, state, now } = useTeaching(opts => api.assignmentReport(route.params.cid, route.params.tid, opts))
const task = computed(() => data.value?.task)
const tools = ref(null)
const keyword = ref('')
const extending = ref(false)
const busy = ref(false)
const question = ref(null)
const student = ref(null)
const newDate = ref(null)
const labels = { all:'全部', missing:'未交齐', submitted:'已交齐', pending:'待批改' }
const tab = ref('all')
const rosterTab = computed(() => Object.hasOwn(labels, tab.value))
function switchTo(name, keepStudent = false) {
  if (!keepStudent) student.value = null
  keyword.value = ''
  tab.value = name
}
watch(() => route.fullPath, () => {
  if (route.name !== 'assignment') return
  data.value = null
  question.value = null
  extending.value = false
  const name = route.query.tab
  switchTo([...Object.keys(labels),'grading','weak'].includes(name) ? name : 'all')
  load()
}, { immediate:true })

const complete = s => s.answered === task.value.question_count
const status = s => complete(s) ? '已交齐' : s.answered ? '部分提交' : '未提交'
const rows = computed(() => data.value.students.filter(s => {
  if (tab.value === 'missing' && complete(s) || tab.value === 'submitted' && !complete(s) || tab.value === 'pending' && !s.pending) return false
  return [s.display_name, s.username, s.student_no].some(v => v?.toLowerCase().includes(keyword.value.trim().toLowerCase()))
}))
function download() {
  const lines = [['姓名','账号','学号','状态','已交题数','总题数','待批题数','均分','最近提交时间'],
    ...rows.value.map(s => [s.display_name, s.username, s.student_no, status(s), s.answered, task.value.question_count, s.pending, s.score, s.last_answer])]
  function cell(value) {
    const str = String(value ?? '').replace(/[\r\n\t]/g, ' ')
    return '"' + (/^\s*[=+@-]/.test(str) ? "'" : '') + str.replaceAll('"','""') + '"'
  }
  const csv = lines.map(line => line.map(cell).join(',')).join('\r\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\ufeff', csv], { type:'text/csv;charset=utf-8' }))
  a.download = task.value.title + '-' + labels[tab.value] + '.csv'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
async function extend() {
  const due = Math.floor(newDate.value?.getTime() / 1000)
  const t = task.value
  if (!due || due <= Math.max(t.due_ts, now.value)) return ElMessage.warning('请选择更晚的截止时间')
  busy.value = true
  try {
    await api.extendTask(t.course_id, t.task_id, due)
    extending.value = false
    ElMessage.success('已延长截止时间')
    await load()
  } catch (e) { ElMessage.error(e.message) }
  finally { busy.value = false }
}
async function withdraw() {
  const t = task.value
  if (!await ElMessageBox.confirm('撤回后师生的作业列表将移除此项，学生不能继续提交。已有作答仍保留在原练习记录中。', '撤回「'+t.title+'」', { confirmButtonText:'确认撤回', type:'warning' }).then(() => true).catch(() => false)) return
  busy.value = true
  try {
    await api.withdrawStudyTask(t.course_id, t.task_id)
    ElMessage.success('已撤回')
    router.replace({ name:'assignments' })
  } catch (e) { ElMessage.error(e.message) }
  finally { busy.value = false }
}
</script>
