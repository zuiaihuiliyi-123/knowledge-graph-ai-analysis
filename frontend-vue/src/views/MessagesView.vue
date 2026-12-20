<template>
  <main class="hub">
    <header>
      <div><h1>消息中心</h1><p>{{ unread.length }} 条未读 · {{ feed.courses.length }} 门课程</p></div>
      <div class="tools">
        <el-button @click="load" :loading="loading">刷新</el-button>
        <el-button :disabled="busy || !unread.length" @click="mark(unread)">全部已读</el-button>
        <el-button v-if="teacher" type="primary" :disabled="!feed.courses.length" @click="compose">发布公告</el-button>
      </div>
    </header>
    <div class="tools filters">
      <el-select v-model="cid" aria-label="筛选课程">
        <el-option label="全部课程" :value="0" />
        <el-option v-for="c in feed.courses" :key="c.course_id" :label="c.course_name" :value="c.course_id" />
      </el-select>
      <el-select v-model="kind" :empty-values="[null,undefined]" placeholder="全部类型" aria-label="筛选消息类型">
        <el-option label="全部类型" value="" />
        <el-option v-for="k in types" :key="k" :value="k" :label="labels[k]" />
      </el-select>
      <el-checkbox v-model="onlyUnread">只看未读</el-checkbox>
    </div>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <section v-loading="loading" class="card">
      <el-empty v-if="!visible.length && !loading" description="当前没有符合条件的消息" />
      <article v-for="m in visible" :key="m.key">
        <div class="meta">
          <el-tag :type="m.kind === 'deadline' ? 'warning' : m.kind === 'announcement' ? 'primary' : 'success'">{{ labels[m.kind] }}</el-tag>
          <strong v-if="!m.seen">未读</strong>{{ names[m.course_id] }}
          <span v-if="m.author">{{ m.author }}</span>
          <span v-if="m.due_ts" class="due">{{ date(m.due_ts) }} 截止</span>
          <span v-else>{{ m.created_ts ? date(m.created_ts) : m.graded_at }}</span>
        </div>
        <h3>{{ m.title }}</h3>
        <p class="body">{{ m.body }}</p>
        <div class="tools">
          <el-button v-if="!m.seen" link :disabled="busy" @click="mark([m])">标为已读</el-button>
          <el-button v-if="m.task_id || m.record_id" type="primary" plain @click="open(m)">
            {{ teacher ? '查看作业' : m.record_id ? '查看反馈' : m.kind === 'return' ? '去订正' : '继续作业' }}
          </el-button>
          <el-popconfirm v-if="teacher && m.announcement_id" title="撤回后全班将无法查看，确认撤回？" @confirm="withdraw(m)">
            <template #reference><el-button link type="danger" :disabled="busy">撤回公告</el-button></template>
          </el-popconfirm>
        </div>
      </article>
    </section>
    <el-dialog v-model="editing" title="发布课程公告" width="min(520px,94vw)" :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="接收课程">
          <el-select v-model="draft.cid"><el-option v-for="c in feed.courses" :key="c.course_id"
            :value="c.course_id" :label="c.course_name" /></el-select>
        </el-form-item>
        <el-form-item label="标题"><el-input v-model="draft.title" maxlength="80" show-word-limit /></el-form-item>
        <el-form-item label="公告正文"><el-input type="textarea" v-model="draft.content" :rows="6" maxlength="4000" show-word-limit /></el-form-item>
        <p>课程成员可在消息中心查看，新加入的学生也能看到。</p>
      </el-form>
      <template #footer>
        <el-button @click="editing=false">取消</el-button>
        <el-button type="primary" :loading="busy" :disabled="!draft.title.trim() || !draft.content.trim()" @click="publish">确认发布</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { useAppStore } from '../stores/app'
const teacher = useAppStore().role === 'teacher'
const router = useRouter()
const feed = ref({courses:[], messages:[]})
const loading = ref(false), busy = ref(false), editing = ref(false), error = ref('')
const draft = ref({title:'',content:''}), cid = ref(0), kind = ref(''), onlyUnread = ref(false)
const labels = {announcement:'课程公告',deadline:'即将截止',remind:'催交提醒',return:'作业订正',feedback:'教师反馈',grading:'待批改'}
const types = teacher ? ['announcement','grading'] : Object.keys(labels).filter(k => k !== 'grading')
const date = ts => new Date(ts*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'})
const names = computed(() => Object.fromEntries(feed.value.courses.map(c => [c.course_id,c.course_name])))
const unread = computed(() => feed.value.messages.filter(m => !m.seen))
const visible = computed(() => (onlyUnread.value ? unread.value : feed.value.messages)
  .filter(m => (!cid.value || cid.value === m.course_id) && (!kind.value || kind.value === m.kind)))
let seq = 0, timer
async function load() {
  const id = ++seq
  loading.value = true
  try {
    const result = await api.messages()
    if (seq === id) {
      feed.value = result
      error.value = ''
      if (!names.value[cid.value]) cid.value = 0
    }
  } catch(e) { if (seq === id) error.value = e.message }
  finally { if (seq === id) loading.value = false }
}
async function save(action) {
  if (busy.value) return
  busy.value = true
  try { await action(); await load() }
  catch(e) { ElMessage.error(e.message) }
  finally { busy.value = false }
}
function mark(items) {
  const keys = items.map(m => m.key)
  return save(async () => {
    while (keys.length) await api.readMessages(keys.splice(0,500))
  })
}
async function open(m) {
  if (!m.seen) await mark([m])
  if (teacher) router.push('/teacher/assignments/'+m.course_id+'/'+m.task_id)
  else router.push({name:'study-home',query:m.task_id ? {task_id:m.task_id} : {record_id:m.record_id}})
}
function compose() {
  draft.value = {cid:cid.value || feed.value.courses[0].course_id,title:'',content:''}
  editing.value = true
}
function publish() {
  save(async () => {
    const {cid:course,title,content} = draft.value
    await api.announce(course,{title,content})
    editing.value = false
    cid.value = course
    kind.value = 'announcement'
    onlyUnread.value = false
    ElMessage.success('已发布课程公告')
  })
}
function withdraw(m) { save(() => api.withdrawAnnouncement(m)) }
onMounted(() => {
  load()
  timer = setInterval(() => { if (!document.hidden && !busy.value && !editing.value && !loading.value) load() },60000)
})
onUnmounted(() => clearInterval(timer))
</script>
<style scoped src="./learningHub.css"></style>
