<template>
  <div class="publisher">
    <el-button type="primary" plain :disabled="!rows.length" @click="showForm = true">布置练习</el-button>
    <el-button text @click="openHistory">已布置的练习</el-button>
    <span>勾选下方题目，发布到学生的「今日学习」</span>
    <el-dialog v-model="showForm" title="布置课后练习" width="min(480px, 94vw)" append-to-body
      :close-on-click-modal="false" :show-close="!saving" :close-on-press-escape="!saving">
      <p>{{ courseName }} · 发布时在课学生 · {{ rows.length }} 题</p>
      <el-form label-position="top" @submit.prevent="publish">
        <el-form-item label="练习名称">
          <el-input v-model="title" maxlength="80" placeholder="例如 第三章 栈与队列" />
        </el-form-item>
        <el-form-item label="截止时间">
          <el-date-picker v-model="due" type="datetime" format="YYYY-MM-DD HH:mm"
            placeholder="请选择本地日期与时间" />
        </el-form-item>
      </el-form>
      <p>每题提交一次，逐题保存。客观题即时反馈，主观题进入批改列表。发布时固定题目和学生名单，之后加课的学生不会自动加入本次作业。</p>
      <template #footer>
        <el-button :disabled="saving" @click="showForm = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="publish">确认发布</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="showHistory" title="已布置的练习" width="min(560px, 94vw)" append-to-body>
      <div v-loading="loading">
        <p v-if="!loading && !tasks.length">暂无已发布练习</p>
        <div v-for="task in tasks" :key="task.task_id" class="published">
          <div>
            <strong>{{ task.title }}</strong>
            <p>{{ task.question_count }} 题 · {{ new Date(task.due_ts * 1000).toLocaleString() }} 截止</p>
            <span v-if="task.available !== task.question_count">有题目已停用或删除，学生暂时无法继续</span>
          </div>
          <router-link :to="{ name: 'assignment', params: { cid: courseId, tid: task.task_id } }">作业详情</router-link>
          <el-button type="danger" text :disabled="saving" @click="withdraw(task)">撤回</el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '../../api'
import { useLatestRequest } from '../../composables/useLatestRequest'

const props = defineProps({
  courseId: { type: [Number, String], required: true },
  courseName: String,
  rows: { type: Array, required: true },
})
const emit = defineEmits(['published'])
const showForm = ref(false)
const showHistory = ref(false)
const title = ref('')
const due = ref(null)
const tasks = ref([])
const saving = ref(false)
const loading = ref(false)
const request = useLatestRequest()

async function publish() {
  if (saving.value) return
  if (!title.value.trim() || !due.value || due.value.getTime() <= Date.now()) {
    return ElMessage.warning('请填写练习名称，并选择未来的截止时间')
  }
  if (!props.rows.length || props.rows.length > 50 || props.rows.some(q => !q.is_active)) {
    return ElMessage.warning('请选择 1 至 50 道已启用的题目')
  }
  saving.value = true
  const token = request.begin()
  try {
    await api.publishStudyTask(props.courseId, {
      title: title.value.trim(),
      due_ts: Math.floor(due.value.getTime() / 1000),
      question_ids: props.rows.map(q => q.question_id),
    })
    if (!request.isLatest(token)) return
    ElMessage.success('已发布到学生的今日学习')
    showForm.value = false
    title.value = ''
    due.value = null
    emit('published')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

async function openHistory() {
  const { token, signal } = request.beginRead()
  showHistory.value = true
  loading.value = true
  try {
    const data = await api.studyTasks(props.courseId, { signal })
    if (request.isLatest(token)) tasks.value = data
  } catch (e) {
    if (request.isLatest(token)) {
      showHistory.value = false
      ElMessage.error(e.message)
    }
  } finally {
    if (request.isLatest(token)) loading.value = false
  }
}

async function withdraw(task) {
  const ok = await ElMessageBox.confirm('撤回后学生无法继续作答，已有作答和批改记录保留。', '撤回练习')
    .then(() => true).catch(() => false)
  if (!ok) return
  saving.value = true
  try {
    await api.withdrawStudyTask(props.courseId, task.task_id)
    tasks.value = tasks.value.filter(t => t.task_id !== task.task_id)
    ElMessage.success('已撤回练习')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.publisher, .published { display: flex; align-items: center; gap: 8px; padding: 12px 0; }
.publisher { flex-wrap: wrap; font-size: 13px; color: var(--color-text-regular); }
.published { justify-content: space-between; border-bottom: 1px solid var(--border-light); overflow-wrap: anywhere; }
p { line-height: 1.65; margin: 8px 0; }
</style>
