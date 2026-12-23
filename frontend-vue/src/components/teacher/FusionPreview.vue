<template>
  <el-dialog :model-value="true" title="跨文档融合预览" width="min(1050px, 94vw)" top="5vh"
    @close="emit('close')">
    <p>以「{{ documentName }}」为主图，选择同课程的另一份文档。预览只合并证据充分的节点，不修改原图。</p>
    <el-select v-model="other" placeholder="选择对照文档" filterable style="width: min(420px, 100%)"
      @change="load">
      <el-option v-for="d in documents" :key="d.doc_id" :disabled="String(d.doc_id) === documentId"
        :label="d.file_name" :value="String(d.doc_id)" />
    </el-select>
    <el-skeleton v-if="loading" animated :rows="4" />
    <el-alert v-else-if="failure" type="error" :title="failure" :closable="false">
      <el-button @click="load">重试</el-button>
    </el-alert>
    <template v-else-if="data">
      <p>已融合 {{ data.merged }} 对 · 保留独立 {{ data.decisions.length - data.merged }} 对 ·
        预览共 {{ data.nodes.length }} 个节点和 {{ data.edges.length }} 条关系</p>
      <el-alert v-if="data.truncated" type="warning" :closable="false"
        title="单文档取前 500 个节点及其邻居，图谱不完整，已暂停自动融合。" />
      <el-table :data="data.decisions" max-height="200" empty-text="未找到同名或显式别名候选">
        <el-table-column prop="left" label="主图知识点" />
        <el-table-column prop="right" label="对照知识点" />
        <el-table-column label="描述相似度" width="110">
          <template #default="{ row }">{{ row.similarity }}%</template>
        </el-table-column>
        <el-table-column prop="common" label="共同邻居" width="100" />
        <el-table-column label="判断依据" min-width="190">
          <template #default="{ row }">{{ row.merged ? '融合' : '分开' }} · {{ row.reason }}</template>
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
let version = 0

async function load() {
  const token = ++version
  data.value = selected.value = null
  failure.value = ''
  loading.value = true
  try {
    const result = await api.compareGraph(props.courseId, props.documentId, other.value)
    if (version === token) data.value = result
  } catch (e) {
    if (version === token) failure.value = e.message
  } finally {
    if (version === token) loading.value = false
  }
}
</script>
