<template>
  <el-dialog :model-value="true" title="分题作答" width="min(760px,94vw)" top="5vh" append-to-body
    :show-close="!saving" :close-on-press-escape="!saving" :close-on-click-modal="false" @close="emit('close')">
    <el-alert v-if="error" type="error" :title="error" :closable="false"><el-button @click="load">重试</el-button></el-alert>
    <el-skeleton v-else-if="!q" :rows="4" animated />
    <div v-else class="answers">
      <div class="meta">第 {{ q.sort_no + 1 }} 题 · {{ questionTypeLabel(q.q_type) }} · {{ q.kp_name || '未标注知识点' }}</div>
      <h3>{{ q.stem }}</h3>
      <template v-if="['SINGLE','MULTI'].includes(q.q_type)">
        <p v-for="option in q.options" :key="option.key">{{ option.key }}. {{ option.text }}</p>
      </template>
      <div class="reference">
        <b>参考答案</b>
        <p v-for="blank in q.blanks" :key="blank.key">{{ blank.label }}（{{ blank.score }} 分） · {{ blank.answer }}</p>
        <p v-if="!q.blanks?.length">{{ formatAnswer(q.answer) }}</p>
        <p v-if="q.analysis">{{ q.analysis }}</p>
      </div>
      <template v-if="record">
        <el-select v-model="recordId" aria-label="选择学生作答" :disabled="saving" filterable style="width:100%">
          <el-option v-for="r in rows" :key="r.record_id" :value="r.record_id"
            :label="names.get(r.user_id) + ' · ' + (r.score == null ? '待批改' : r.score+' 分')" />
        </el-select>
        <div class="meta">{{ record.answered_at }} 提交 · 剩余 {{ pending.length }} 份待批</div>
        <p class="answer">{{ formatAnswer(record.user_answer) }}</p>
        <template v-if="record.grade_status === 'PENDING' || revising">
          <el-button v-if="!revising" :loading="saving" @click="suggest">AI 辅助批改</el-button>
          <p v-if="advice" class="reference">建议 {{ advice.score }} 分 · {{ advice.comment }}
            <el-button size="small" @click="score=advice.score; comment=advice.comment">填入建议</el-button>
          </p>
          <ul v-if="advice?.items?.length">
            <li v-for="(item, i) in advice.items" :key="i">
              {{ item.label }}（权重 {{ item.weight }}，得分率 {{ Math.round(item.credit * 100) }}%）{{ item.reason }}
            </li>
          </ul>
          <el-input v-if="revising" v-model="reason" placeholder="请填写改分理由" maxlength="300" />
          <br />
          <label>本题得分
            <el-input-number aria-label="本题得分" v-model="score" :step="1" :precision="1" :min="0" :max="100" :disabled="saving" />
            / 100
          </label>
          <el-input v-model="comment" maxlength="500" type="textarea" :rows="3" show-word-limit :disabled="saving"
            placeholder="写下给学生的建议（选填）" />
          <el-button type="primary" :loading="saving" :disabled="score == null" @click="grade">
            {{ revising ? '确认改分' : pending.length > 1 ? '保存并批下一份' : '保存并反馈' }}
          </el-button>
        </template>
        <p v-else>得分 {{ record.score }} 分 · {{ record.is_correct ? '正确' : '错误' }}<template v-if="record.comment"> · {{ record.comment }}</template></p>
        <div v-if="record.grade_status==='GRADED' && !revising">
          <el-button v-if="['FILL','ESSAY'].includes(q.q_type)" @click="revising=true; score=record.score; comment=record.comment || ''">修改成绩</el-button>
          <el-button :disabled="saving" @click="sendBack">退回订正</el-button>
        </div>
        <el-alert v-if="saveError" type="error" :title="saveError" :closable="false" />
      </template>
      <p v-else>暂无作答</p>
    </div>
  </el-dialog>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../../api'
import { formatAnswer, questionTypeLabel } from '../../utils/question'
import { useLatestRequest } from '../../composables/useLatestRequest'

const props = defineProps({ task: Object, students: Array, student: Object, qid: Number })
const emit = defineEmits(['close'])
const request = useLatestRequest()
const names = computed(() => new Map(props.students.map(s => [s.user_id, (s.display_name || s.username)+' · '+(s.student_no || s.username)])))
const q = ref(null)
const rows = ref([])
const pending = computed(() => rows.value.filter(r => r.grade_status === 'PENDING'))
const recordId = ref(null)
const record = computed(() => rows.value.find(r => r.record_id === recordId.value))
const score = ref(null)
const comment = ref('')
const error = ref('')
const saveError = ref('')
const saving = ref(false)
const revising = ref(false)
const advice = ref(null)
const reason = ref('')
async function suggest() {
  const id = recordId.value
  if (!await ElMessageBox.confirm('将题面、参考答案和作答正文发送至已配置的模型服务。请确认材料允许外发且不含个人信息。建议需人工核对，不会自动评分。','获取 AI 建议').then(()=>true).catch(()=>false)) return
  saving.value = true
  try {
    const result = await api.suggestGrade(props.task, props.qid, id)
    if (recordId.value === id) advice.value = result
  }
  catch (e) { ElMessage.error(e.message) }
  finally { saving.value = false }
}
async function sendBack() {
  const id = recordId.value
  const result = await ElMessageBox.prompt('该题将恢复为未提交，旧答案和评分保留在历史记录中。请输入订正要求。','退回订正',{inputPattern:/\S/,inputErrorMessage:'请输入要求'}).catch(()=>null)
  if (!result) return
  saving.value = true
  try {
    await api.returnAnswer(props.task,id,result.value)
    ElMessage.success('已通知学生重新提交')
    emit('close')
  } catch(e) { ElMessage.error(e.message) }
  finally { saving.value = false }
}
watch(recordId, () => { revising.value=false; advice.value=null; reason.value=''; score.value = null; comment.value = ''; saveError.value = '' })

async function load() {
  error.value = ''
  const { token, signal } = request.beginRead()
  try {
    const data = await api.assignmentAnswers(props.task.course_id, props.task.task_id, props.qid, { signal })
    if (!request.isLatest(token)) return
    q.value = data.question
    rows.value = data.records.filter(r => !props.student || props.student.user_id === r.user_id)
    recordId.value = (pending.value[0] || rows.value[0])?.record_id
  } catch (e) {
    if (request.isLatest(token)) error.value = e.message
  }
}
async function grade() {
  if (saving.value || score.value == null) return
  if (revising.value && !reason.value.trim()) return ElMessage.warning('请填写改分理由')
  const current = record.value
  saving.value = true
  saveError.value = ''
  const token = request.begin()
  try {
    const saved = await api.gradeAnswer(current.record_id, score.value, comment.value, props.task.task_id, revising.value ? reason.value : undefined)
    revising.value = false
    reason.value = ""
    if (!request.isLatest(token)) return
    Object.assign(current, saved)
    if (pending.value.length) recordId.value = pending.value[0].record_id
    ElMessage.success('已保存，学生可查看反馈')
  } catch (e) { saveError.value = e.message }
  finally { saving.value = false }
}
onMounted(load)
</script>

<style scoped>
.answers { max-height: 74vh; overflow: auto; padding: 2px 6px 16px; overflow-wrap: anywhere; line-height: 1.6; }
h3, p { margin: 6px 0; white-space: pre-wrap; }
.meta { color: #62718e; font-size: 13px; margin-top: 6px; }
.answer, .reference { padding: 14px; margin: 12px 0 16px; background: #f1f5ff; border-radius: 10px; }
.reference { background: #eef8f5; color: #11654e; }
.el-textarea { margin: 12px 0; }

/* 深色模式 */
html.dark .meta { color: var(--text-secondary); }
html.dark .answer { background: var(--primary-light); }
html.dark .reference { background: rgba(61, 220, 151, .12); color: var(--color-success); }
</style>
