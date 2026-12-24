<template>
  <div class="actions">
    <button class="primary" :disabled="busy || !task.missing" @click="remind">一键催交 · {{ task.missing }} 人</button>
    <button class="soft" @click="history">成绩记录</button>
    <button class="soft" @click="openBook">学期成绩册</button>
  </div>
  <el-dialog v-model="visible" :title="mode" width="min(850px,95vw)" top="6vh" append-to-body>
    <div class="cw" v-loading="busy">
      <template v-if="mode==='成绩记录'">
        <el-input v-model="search" placeholder="搜索姓名、账号或学号" clearable />
        <article v-for="r in filtered" :key="r.record_id">
          <b>{{ names.get(r.user_id) }} · 第 {{ numberOf(r) }} 题 · 作答 #{{ r.record_id }}</b>
          <p>{{ r.answered_at }} 提交 · {{ answerText(r.user_answer) }}</p>
          <div v-for="e in r.events" :key="e.event_id" class="event">
            <b>{{ e.old_score ?? '待批' }} → {{ e.new_score }} 分</b> · {{ e.reason }}
            <p>{{ e.changed_at }} · 教师 #{{ e.teacher_id }}</p>
            <p v-if="e.old_comment">原评语 · {{ e.old_comment }}</p>
            <p v-if="e.new_comment">评语 · {{ e.new_comment }}</p>
          </div>
          <p v-if="!r.events.length">{{ r.grade_status==='GRADED' ? r.score+' 分' : '待批改' }}</p>
          <p v-if="r.return_reason">{{ r.returned_at }} · 教师 #{{ r.returned_by }} 退回订正 · {{ r.return_reason }}</p>
        </article>
        <p v-if="!filtered.length">暂无记录</p>
      </template>
      <template v-if="mode==='学期成绩册' && book">
        <b>{{ courseName }}</b>
        <div class="controls">
          <el-select v-if="book.terms.length" v-model="term" placeholder="选择学期" @change="loadBook">
            <el-option v-for="name in book.terms" :key="name" :label="name" :value="name" />
          </el-select>
          <el-input v-model="newTerm" maxlength="50" style="width:165px" placeholder="新学期名称" @keyup.enter="createTerm" />
          <el-button :disabled="!newTerm.trim() || busy" @click="createTerm">新建学期</el-button>
          <span>合计 {{ sum }} / 100%</span>
          <el-button type="primary" :disabled="!term || sum!==100 || busy" @click="save">保存权重并计算</el-button>
        </div>
        <p>{{ term ? "当前学期 · "+term : "请先新建学期" }}。权重为 0 的作业不计入该学期。缺交、待批或不在任一计分作业名单中时暂不出总分。</p>
        <el-alert v-if="book.invalid" title="原方案包含已撤回作业，请重新分配权重。" type="warning" :closable="false" />
        <div class="weight" v-for="t in book.tasks" :key="t.task_id">
          <span>{{ t.title }} · #{{ t.task_id }}</span>
          <el-input-number v-model="weights[t.task_id]" :min="0" :max="100" :precision="0" :aria-label="t.title+'权重'" /> %
        </div>
        <div v-if="book.students.length" class="controls">
          <b>已保存的成绩 · {{ term }}</b><el-button :disabled="book.invalid" @click="download">导出成绩 CSV</el-button>
        </div>
        <div class="table">
          <table v-if="book.students.length">
            <thead><tr><th v-for="name in columns" :key="name">{{ name }}</th></tr></thead>
            <tbody><tr v-for="s in book.students" :key="s.user_id"><td v-for="(v,i) in cells(s)" :key="i">{{ v ?? '—' }}</td></tr></tbody>
          </table>
        </div>
      </template>
      <template v-if="mode==='针对性补练' && plan">
        <b>接收学生 · {{ plan.recipients.length }} 人</b>
        <p>{{ plan.recipients.map(id=>names.get(id)).join('、') }}</p>
        <p>优先从同一知识点选取其他启用题，缺少替代题时复用题库中的原题。请核对当前题面后发布。</p>
        <article v-for="(q,i) in plan.items" :key="q.question_id">{{ i+1 }}. {{ q.stem }}</article>
        <div class="controls">
          <el-date-picker v-model="due" type="datetime" placeholder="补练截止时间" />
          <el-button type="primary" :disabled="busy || !due || !plan.items.length || !plan.recipients.length" @click="publish">发布补练</el-button>
        </div>
      </template>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../../api'
import { formatAnswer } from '../../utils/question'
const props = defineProps({task:Object, students:Array, questions:Array, courseName:String})
function numberOf(row) {
  const q = props.questions.find(item => item.question_id === row.question_id)
  return q ? q.sort_no+1 : row.question_id
}
function answerText(value) {
  try { return formatAnswer(JSON.parse(value)) } catch { return formatAnswer(value) }
}
const names = computed(()=>new Map(props.students.map(s=>[s.user_id,(s.display_name || s.username)+' · '+(s.student_no || s.username)])))
const visible=ref(false), mode=ref(''), busy=ref(false), search=ref(''), events=ref([])
const newTerm=ref(''), term=ref(''), weights=ref({}), book=ref(null), plan=ref(null), due=ref(null)
const filtered=computed(()=>events.value.filter(r=>!search.value || names.value.get(r.user_id)?.includes(search.value)))
const sum=computed(()=>Object.values(weights.value).reduce((a,b)=>a+(b||0),0))
const selected=computed(()=>book.value.tasks.filter(t=>book.value.weights[t.task_id]))
const columns=computed(()=>['姓名','账号','学号',...selected.value.map(t=>t.title+' #'+t.task_id+' ('+book.value.weights[t.task_id]+'%)'),'总分'])
const cells=s=>[s.display_name,s.username,s.student_no,...selected.value.map(t=>s.scores[t.task_id]),s.total]
async function run(fn) {
  if (busy.value) return
  busy.value=true
  try { await fn() } catch(e) { ElMessage.error(e.message) } finally { busy.value=false }
}
function open(name) { mode.value=name; visible.value=true }
function remind() {
  run(async()=>{
    if (!await ElMessageBox.confirm('给仍在课且未交齐的学生发送站内提醒。每份作业对同一学生每小时最多提醒一次。','确认催交').then(()=>true).catch(()=>false)) return
    const result=await api.remind(props.task)
    ElMessage.success('已发送 '+result.count+' 条提醒。已截止或近期提醒过的学生会跳过。')
  })
}
function history() {
  run(async()=>{
    const groups = new Map()
    for (const row of await api.gradeHistory(props.task)) {
      if (!groups.has(row.record_id)) groups.set(row.record_id, {...row, events:[]})
      if (row.event_id) groups.get(row.record_id).events.unshift(row)
    }
    events.value = [...groups.values()]
    search.value=''
    open('成绩记录')
  })
}
function setBook(data) {
  book.value=data
  weights.value=Object.fromEntries(data.tasks.map(t=>[t.task_id,data.weights[t.task_id]||0]))
}
function loadBook() {
  run(async()=>{
    const data=await api.gradebook(props.task.course_id,term.value)
    if (!term.value && data.terms.length) {
      term.value=data.terms[0]
      setBook(await api.gradebook(props.task.course_id,term.value))
    } else setBook(data)
    open('学期成绩册')
  })
}
function createTerm() {
  if (!newTerm.value.trim() || busy.value) return
  term.value=newTerm.value.trim()
  newTerm.value=''
  loadBook()
}
function openBook() {term.value='';loadBook()}
function save() {
  run(async()=>{
    setBook(await api.saveGradebook(props.task.course_id,{term:term.value,weights:weights.value}))
    ElMessage.success('学期成绩已更新')
  })
}
function download() {
  const quote=v=>{
    const str=String(v??'').replace(/[\r\n\t]/g,' ')
    return '"'+(/^\s*[=+@-]/.test(str)?"'":'')+str.replaceAll('"','""')+'"'
  }
  const csv=[columns.value,...book.value.students.map(cells)].map(row=>row.map(quote).join(',')).join('\r\n')
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}))
  a.download=props.courseName+'-'+term.value+'成绩.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
function preview(qid) {
  run(async()=>{plan.value={...await api.practicePlan(props.task,qid),qid};due.value=null;open('针对性补练')})
}
function publish() {
  run(async()=>{
    await api.publishPractice(props.task,plan.value.qid,{due_ts:Math.floor(due.value.getTime()/1000),
      recipients:plan.value.recipients,question_ids:plan.value.items.map(q=>q.question_id)})
    visible.value=false
    ElMessage.success('已发布到错答学生的今日学习')
  })
}
defineExpose({preview})
</script>

<style scoped>
.cw { max-height:70vh; overflow:auto; line-height:1.7; overflow-wrap:anywhere; padding:4px; }
.event { background:#f4f7ff; border-left:3px solid #6575de; padding:8px 14px; margin:8px 0; }
article,.weight { border-bottom:1px solid #e4eafa; padding:12px 0; }
p { margin:5px 0; color:#516483; }
.weight,.controls { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.weight span { flex:1; min-width:95px; }
.controls { margin:14px 0; }
.controls .el-select { width:230px; }
.table { overflow:auto; }
table { width:100%; border-collapse:collapse; white-space:nowrap; }
th,td { padding:9px; border-bottom:1px solid #dae4f7; text-align:left; }
th { background:#eff4ff; }

/* 深色模式 */
html.dark .event { background: var(--primary-light); border-left-color: var(--color-primary); }
html.dark article,
html.dark .weight { border-bottom-color: var(--border-light); }
html.dark p { color: var(--text-secondary); }
html.dark th,
html.dark td { border-bottom-color: var(--border-light); }
html.dark th { background: var(--bg-soft); }
</style>
