<template>
  <el-dialog :model-value="true" :title="session.title" width="min(580px, 94vw)" top="8vh"
    append-to-body :close-on-click-modal="false" :close-on-press-escape="!saving" :show-close="!saving"
    @close="emit('close')">
    <div v-if="loading" v-loading="true" class="loading" />
    <el-result v-else-if="error" icon="warning" :title="error">
      <template #extra><el-button @click="load">重试</el-button></template>
    </el-result>
    <div v-else-if="question" class="exercise">
      <div class="meta">
        {{ session.course }} · {{ question.q_type_label }}
        <span v-if="session.task_id">第 {{ question.number || offset + index + 1 }} / {{ total }} 题</span>
      </div>
      <h3>{{ question.stem }}</h3>
      <div v-if="question.reason" class="result" style="margin:0 0 14px">
        <strong>订正要求 · {{ question.reason }}</strong>
        <p>上次答案 · {{ formatAnswer(question.previous) }}</p>
        <p v-if="question.previous_comment">教师评语 · {{ question.previous_comment }}</p>
      </div>
      <QuestionAnswerFields :key="question.question_id" v-model="answer" :question="question" :disabled="saving || !!result" />
      <div v-if="result" role="status" class="result" :class="{ wrong: !result.pending && !result.is_correct }">
        <strong>{{ result.pending ? '已提交，等待教师批改' : result.is_correct ? '回答正确' : '回答有误' }}</strong>
        <template v-if="!result.pending">
          <p>正确答案为 {{ formatAnswer(result.correct_answer) }}</p>
          <p v-if="result.analysis">{{ result.analysis }}</p>
        </template>
        <p v-if="session.task_id && last">本次练习已全部提交。</p>
      </div>
      <p v-else-if="session.task_id" class="hint">每轮每题仅可提交一次。退出后保留已提交的进度。</p>
      <p v-if="submitError" role="alert">{{ submitError }}</p>
    </div>
    <template #footer>
      <div v-if="question" class="buttons">
        <el-button v-if="!result || !last" :disabled="saving" @click="emit('close')">稍后再做</el-button>
        <el-button v-if="!result" type="primary" :loading="saving" @click="submit">提交答案</el-button>
        <el-button v-else-if="!last" type="primary" @click="select(index + 1)">下一题</el-button>
        <el-button v-else type="primary" @click="emit('close')">{{ session.returnLabel || '返回今日学习' }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../../api'
import { useLatestRequest } from '../../composables/useLatestRequest'
import { emptyAnswerFor, formatAnswer } from '../../utils/question'
import QuestionAnswerFields from './QuestionAnswerFields.vue'

const props = defineProps({ session: { type: Object, required: true } })
const emit = defineEmits(['close'])
const request = useLatestRequest()
const items = ref([])
const offset = ref(0)
const index = ref(0)
const question = computed(() => items.value[index.value])
const last = computed(() => index.value === items.value.length - 1)
const total = computed(() => offset.value + items.value.length)
const answer = ref('')
const result = ref(null)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const submitError = ref('')

function select(i) {
  index.value = i
  answer.value = emptyAnswerFor(question.value)
  result.value = null
  submitError.value = ''
}

async function load() {
  const { token, signal } = request.beginRead()
  const { course_id: cid, task_id: task, question_id: qid } = props.session
  loading.value = true
  error.value = ''
  try {
    const data = task
      ? await api.remainingStudyItems(cid, task, { signal })
      : { items: [await api.reviewQuestion(cid, qid, { signal })] }
    if (!request.isLatest(token)) return
    items.value = data.items
    offset.value = data.task?.completed || 0
    select(0)
  } catch (e) {
    if (request.isLatest(token)) error.value = e.message
  } finally {
    if (request.isLatest(token)) loading.value = false
  }
}

async function submit() {
  if (saving.value || result.value) return
  const values = typeof answer.value === 'object' ? Object.values(answer.value) : [answer.value]
  if (!values.some(v => String(v).trim())) return ElMessage.warning('请先填写答案')
  const token = request.begin()
  saving.value = true
  submitError.value = ''
  try {
    const data = await api.submitAnswer(question.value.question_id, answer.value, props.session.task_id)
    if (!request.isLatest(token)) return
    result.value = data
  } catch (e) {
    submitError.value = e.message
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.buttons button { min-height: 44px; }
.loading { min-height: 140px; }
.exercise { max-height: 60vh; overflow: auto; overflow-wrap: anywhere; padding: 0 3px; }
.meta { display: flex; justify-content: space-between; gap: 8px; color: #54628a; }
h3 { font-size: 17px; line-height: 1.65; margin: 18px 0; white-space: pre-wrap; }
p { margin: 6px 0 0; white-space: pre-wrap; }
.hint { font-size: 13px; color: #56647c; margin-top: 16px; }
.result { margin-top: 18px; padding: 14px; border-radius: 12px; line-height: 1.6; background: #ebf8f3; color: #11644e; }
.wrong, [role="alert"] { color: #a33a20; background: #fff5ec; }

/* 深色模式 */
html.dark .meta,
html.dark .hint { color: var(--text-secondary); }
html.dark .result { background: rgba(61, 220, 151, .12); color: var(--color-success); }
html.dark .wrong,
html.dark [role="alert"] { color: var(--color-danger); background: rgba(255, 138, 152, .12); }
</style>
