<template>
  <el-dialog :model-value="true" title="AI 智能出题" width="min(920px, 96vw)" top="5vh"
    :close-on-click-modal="false" :before-close="close">
    <el-form label-position="top" :disabled="busy || !!rows.length">
      <div class="layout">
        <el-form-item label="入库文档">
          <el-select v-model="did" filterable placeholder="选择课程文档">
            <el-option v-for="d in documents" :key="d.doc_id" :value="String(d.doc_id)" :label="d.file_name" />
          </el-select>
        </el-form-item>
        <el-form-item label="出题依据">
          <el-radio-group v-model="custom">
            <el-radio-button :value="false">图谱知识点</el-radio-button>
            <el-radio-button :value="true">自定义材料</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </div>
      <el-alert v-if="!documents.length" title="请先在课程文档中上传资料，题目将归入所选文档。" :closable="false" />
      <el-input v-if="custom" v-model="material" type="textarea" :rows="3" maxlength="3000" show-word-limit
        placeholder="粘贴用于命题的课程原文，至少 4 字" />
      <template v-else>
        <el-select v-model="kids" multiple filterable collapse-tags :max-collapse-tags="4" :loading="loading"
          placeholder="选择知识点，多选时轮流出题">
          <el-option v-for="n in nodes" :key="n.id" :value="n.id" :disabled="!n.valid"
            :label="n.label + (n.valid ? '' : '（描述不足）')" />
        </el-select>
        <el-alert v-if="notice" :title="notice" type="warning" :closable="false">
          <el-button link @click="load">重新加载</el-button>
        </el-alert>
      </template>
      <div class="types">
        <label v-for="t in QUESTION_TYPES" :key="t.value">{{ t.label }}
          <el-input-number v-model="counts[t.value]" size="small" :min="0" :max="20" :precision="0" />
        </label>
      </div>
      <div class="layout">
        <el-input v-model="instruction" placeholder="可选要求，例如侧重实际应用" maxlength="300" />
        <div>难度 <el-rate v-model="difficulty" /></div>
      </div>
    </el-form>
    <p>每批 1–20 题。生成会将所选知识点描述或材料、命题要求和本批避重题干发送至配置的模型。请确认有权使用，且不含个人信息。每题格式错误最多重试一次。</p>
    <el-alert v-if="!rows.length && (total < 1 || total > 20)" type="warning" title="请将题目总数调整为 1 至 20 道" :closable="false" />
    <el-button v-if="!rows.length" type="primary" :disabled="!ready" @click="start">生成 {{ total }} 道草稿</el-button>
    <template v-else>
      <div class="actions">
        <strong>已入库 {{ saved }} · 待审核 {{ drafts.length }} · 失败 {{ failed.length }}</strong>
        <el-button v-if="running" @click="stop = true" :disabled="stop">完成当前题后停止</el-button>
        <template v-else>
          <el-button v-if="failed.length" :disabled="busy" @click="run(failed)">重试未完成项</el-button>
          <el-button :disabled="busy" @click="reset">重新配置</el-button>
        </template>
      </div>
      <article v-for="(r, i) in rows" :key="i" v-loading="r.pending">
        <div class="actions">
          <el-checkbox v-model="r.checked" :disabled="busy || !r.draft || r.saved">
            {{ i+1 }} · {{ questionTypeLabel(r.kind) }} · {{ r.label }}
          </el-checkbox>
          <el-tag v-if="r.saved" type="success">已入库</el-tag>
          <template v-else>
            <el-button link type="primary" :disabled="busy" v-if="r.draft" @click="edit(r)">编辑</el-button>
            <el-button link type="primary" :disabled="busy" @click="run([r])">重新生成</el-button>
          </template>
        </div>
        <p v-if="r.error" class="error">{{ r.error }}</p>
        <template v-if="r.draft">
          <strong>{{ r.draft.stem }}</strong>
          <div v-for="o in r.draft.options" :key="o.key">{{ o.label || o.key }}. {{ o.text || o.answer }}</div>
          <p>参考答案 · {{ formatAnswer(r.draft.answer) }}</p>
          <p>解析 · {{ r.draft.analysis }}</p>
          <small>生成依据 · {{ r.draft.quote }}</small>
        </template>
      </article>
    </template>
    <template #footer>
      <el-button :disabled="busy" @click="close">关闭</el-button>
      <el-button type="primary" :loading="saving" :disabled="busy || !selected.length" @click="save">
        确认入库并启用（{{ selected.length }}）
      </el-button>
    </template>
    <QuestionFormDialog v-model="editing" draft-mode :course-id="courseId" :question="current?.draft" @submit="update" />
  </el-dialog>
</template>

<script setup>
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../../api'
import { QUESTION_TYPES, questionTypeLabel, formatAnswer } from '../../utils/question'
import QuestionFormDialog from './QuestionFormDialog.vue'

const props = defineProps({ courseId: String, documents: Array, initialDoc: String })
const emit = defineEmits(['saved', 'close'])
const did = ref(props.initialDoc || String(props.documents[0]?.doc_id || ''))
const kids = ref([]), nodes = ref([]), loading = ref(false), notice = ref('')
const material = ref(''), custom = ref(false), instruction = ref(''), difficulty = ref(3)
const counts = reactive({ SINGLE: 1, MULTI: 0, FILL: 0, JUDGE: 0, ESSAY: 0 })
const total = computed(() => Object.values(counts).reduce((sum, n) => sum + (n || 0), 0))
const rows = ref([]), running = ref(false), saving = ref(false), stop = ref(false)
const busy = computed(() => running.value || saving.value)
const ready = computed(() => did.value && total.value > 0 && total.value <= 20 &&
  (custom.value ? material.value.trim().length >= 4 : kids.value.length > 0))
const drafts = computed(() => rows.value.filter(r => r.draft && !r.saved))
const saved = computed(() => rows.value.filter(r => r.saved).length)
const failed = computed(() => rows.value.filter(r => !r.draft))
const selected = computed(() => drafts.value.filter(r => r.checked))
const current = ref(null), editing = ref(false)
let version = 0
onBeforeUnmount(() => { stop.value = true; version++ })
watch(() => props.documents, docs => {
  if (!did.value && docs.length) did.value = String(docs[0].doc_id)
})
watch(did, load, { immediate: true })
async function load() {
  const token = ++version
  nodes.value = []
  kids.value = []
  notice.value = ''
  if (!did.value) return
  loading.value = true
  try {
    const g = await api.getGraphV1(props.courseId, did.value, { limit: 2000 })
    if (token !== version) return
    nodes.value = g.nodes.map(n => ({ ...n, valid: (n.description || '').trim().length >= 4 }))
    if (!nodes.value.some(n => n.valid)) notice.value = '没有可用的知识点描述，可改用自定义材料。'
    else if (g.truncated) notice.value = '当前仅载入部分知识点。'
  } catch (e) {
    if (token === version) notice.value = '加载图谱失败，可改用自定义材料。' + e.message
  } finally {
    if (token === version) loading.value = false
  }
}
function start() {
  const points = nodes.value.filter(n => kids.value.includes(n.id))
  if (!ready.value || (!custom.value && !points.length)) return
  for (const { value: kind } of QUESTION_TYPES) {
    for (let i = 0; i < counts[kind]; i++) {
      const kp = custom.value ? null : points[rows.value.length % points.length]
      rows.value.push({ kind, kid: kp?.id, label: kp?.label || '自定义材料', checked: false })
    }
  }
  run(rows.value)
}
async function run(batch) {
  running.value = true
  stop.value = false
  try {
    for (const r of batch) {
      if (stop.value) break
      r.pending = true
      r.error = ''
      try {
        const draft = await api.draftQuestion({
          course_id: props.courseId, document_id: did.value, kp_id: r.kid, q_type: r.kind,
          difficulty: difficulty.value, material: custom.value ? material.value : '',
          instruction: instruction.value, avoid: rows.value.filter(x => x.draft).map(x => x.draft.stem),
        })
        r.draft = { ...draft, document_id: did.value }
        r.checked = false
      } catch (e) {
        r.error = (r.draft ? '换题失败，保留原稿。' : '') + e.message
      } finally { r.pending = false }
    }
  } finally { running.value = false }
}
function edit(r) { current.value = r; editing.value = true }
function update(payload) {
  if (payload.q_type === 'FILL') payload.answer = payload.options.map(o => o.answer)
  Object.assign(current.value.draft, payload)
  current.value.error = ''
  current.value.checked = false
  editing.value = false
}
async function save() {
  const batch = selected.value
  saving.value = true
  try {
    const result = await api.commitImportQuestions({
      course_id: props.courseId, document_id: did.value, activate: true, source: 'LLM', items: batch.map(r => r.draft),
    })
    batch.forEach((r, i) => {
      const skip = result.skipped.find(x => x.index === i)
      r.error = skip?.reason || ''
      r.saved = !skip
      r.checked = false
    })
    ElMessage.info('已入库 ' + result.imported + ' 题，跳过 ' + result.skipped.length + ' 题')
    emit('saved')
  } catch (e) { ElMessage.error(e.message) } finally { saving.value = false }
}
async function reset() {
  if (busy.value) return false
  if (drafts.value.length && !await ElMessageBox.confirm('未入库的草稿将丢失，确定继续吗？', '放弃草稿')
    .then(() => true).catch(() => false)) return false
  rows.value = []
  return true
}
async function close() { if (await reset()) emit('close') }
</script>

<style scoped>
.layout,.types,.actions { display:flex; gap:12px; flex-wrap:wrap; align-items:center }
.layout > * { flex:1; min-width:220px }
.types { margin:18px 0 }
.types label { display:grid; gap:5px }
article { padding:14px 0; border-bottom:1px solid var(--el-border-color); overflow-wrap:anywhere; white-space:pre-wrap }
article p { margin:6px 0 }
small { color:var(--el-text-color-secondary) }
.error { color:var(--el-color-danger) }
</style>
