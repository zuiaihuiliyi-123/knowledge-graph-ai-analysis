<template>
  <el-dialog :model-value="true" title="跨文档知识点融合" width="min(1050px, 94vw)" top="5vh"
    @close="emit('close')">
    <p>以「{{ documentName }}」为主图，选择同课程的另一份文档。确认后保存到这两份文档的联合视图，保留原图和学习记录。</p>
    <el-select v-model="other" :disabled="saving" placeholder="选择对照文档" filterable style="width: min(420px, 100%)"
      @change="load">
      <el-option v-for="d in documents" :key="d.doc_id" :disabled="String(d.doc_id) === documentId"
        :label="d.file_name" :value="String(d.doc_id)" />
    </el-select>
    <el-switch v-model="suggestions" active-text="叠加未确认的算法建议" :disabled="!other || saving" @change="load" />
    <el-button v-if="other" :disabled="saving" @click="load">刷新</el-button>
    <el-skeleton v-if="loading" animated :rows="4" />
    <el-alert v-else-if="failure" type="error" :title="failure" :closable="false">
      <el-button @click="load">重试</el-button>
    </el-alert>
    <template v-else-if="data">
      <p>已确认 {{ data.decisions.filter(r => r.status === 'ACCEPT').length }} 对 · 当前显示合并 {{ data.merged }} 对 ·
        预览共 {{ data.nodes.length }} 个节点和 {{ data.edges.length }} 条关系</p>
      <el-alert v-if="data.truncated" type="warning" :closable="false"
        title="单文档取前 500 个节点及其邻居，图谱不完整，已暂停自动融合。" />
      <div class="pair">
        <el-select v-for="(list, i) in [data.left_nodes, data.right_nodes]" :key="i"
          v-model="pair[i]" :placeholder="i ? '对照知识点' : '主图知识点'" filterable clearable>
          <el-option v-for="n in list" :key="n.id" :value="n.id" :label="n.label" />
        </el-select>
        <el-button type="primary" plain :disabled="saving || !pair[0] || !pair[1]"
          @click="review({ left_id: pair[0], right_id: pair[1] }, 'ACCEPT')">手动融合</el-button>
      </div>
      <el-table :data="data.decisions" max-height="300" empty-text="未找到同名或显式别名候选">
        <el-table-column prop="left" label="主图知识点" />
        <el-table-column prop="right" label="对照知识点" />
        <el-table-column label="描述相似度" width="110">
          <template #default="{ row }">{{ row.similarity }}%</template>
        </el-table-column>
        <el-table-column prop="common" label="共同邻居" width="100" />
        <el-table-column label="判断依据" min-width="190">
          <template #default="{ row }">{{ row.suggested ? '建议融合' : '建议分开' }} · {{ row.reason }}</template>
        </el-table-column>
        <el-table-column label="教师决定" width="125">
          <template #default="{ row }">
            <el-tag :type="row.status === 'ACCEPT' ? 'success' : 'info'" :title="row.reviewed_at || ''">
              {{ row.status === 'ACCEPT' ? '已融合' : row.status === 'REJECT' ? '已拒绝' : '待审核' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" fixed="right" width="132">
          <template #default="{ row }">
            <template v-if="row.status === 'RESET'">
              <el-button link type="primary" :disabled="saving || row.blocked" @click="review(row, 'ACCEPT')">确认融合</el-button>
              <el-button link :disabled="saving" @click="review(row, 'REJECT')">拒绝</el-button>
            </template>
            <el-button v-else link type="warning" :disabled="saving" @click="review(row, 'RESET')">撤销决定</el-button>
          </template>
        </el-table-column>
      </el-table>
      <GraphCanvas :course-id="courseId" :document-id="documentId" :preview-data="data"
        @node-click="selected = $event" />
      <p v-if="selected">{{ selected.label }} · {{ selected.description }}</p>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, shallowRef } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import GraphCanvas from '../GraphCanvas.vue'
import { api } from '../../api'

const props = defineProps({
  courseId: String, documentId: String, documents: Array, documentName: String,
})
const emit = defineEmits(['close'])
const other = ref('')
const loading = ref(false)
const failure = ref('')
const selected = ref(null)
const data = shallowRef(null)
const pair = ref(['', ''])
const saving = ref(false)
const suggestions = ref(false)
let version = 0

async function review(row, decision) {
  if (saving.value) return
  const left = data.value.left_nodes.find(n => n.id === row.left_id)
  const right = data.value.right_nodes.find(n => n.id === row.right_id)
  const action = { ACCEPT: '确认融合', REJECT: '拒绝融合', RESET: '撤销决定' }[decision]
  saving.value = true
  try {
    const details = [left, right].map(n => n.label + ' · ' + (n.description || '暂无描述').slice(0, 220)).join(' ／ ')
    if (!await ElMessageBox.confirm(details, action, { confirmButtonText: action })
      .then(() => true).catch(() => false)) return
    await api.reviewFusion(props.courseId, {
      document_id: props.documentId, other_id: other.value, left_id: left.id, right_id: right.id,
      revision: data.value.revision, decision,
    })
    suggestions.value = false
    ElMessage.success('已保存，当前显示教师确认的融合结果')
    await load()
  } catch (e) { ElMessage.error(e.message) } finally { saving.value = false }
}

async function load() {
  pair.value = ['', '']
  const token = ++version
  data.value = selected.value = null
  failure.value = ''
  loading.value = true
  try {
    const result = await api.compareGraph(props.courseId, props.documentId, other.value, !suggestions.value)
    if (version === token) data.value = result
  } catch (e) {
    if (version === token) failure.value = e.message
  } finally {
    if (version === token) loading.value = false
  }
}
</script>

<style scoped>
.pair { display:flex; gap:10px; margin:12px 0 }
.el-switch { margin:0 12px }
</style>
