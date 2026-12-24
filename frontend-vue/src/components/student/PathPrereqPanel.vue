<template>
  <el-card class="page-card path-panel prereq-panel" shadow="never">
    <template #header>
      <b><el-icon class="icon-gap" color="var(--color-primary)"><Search /></el-icon>前置知识查询</b>
    </template>
    <p class="tip">
      选择一个知识点，查询它依赖的全部前置知识。查询范围由该知识点的来源资料决定，同名知识点不会串到其他资料。
    </p>
    <div class="btn-row">
      <el-select
        v-model="selectedId"
        filterable
        clearable
        placeholder="选择知识点（按名称或资料筛选）"
        aria-label="选择要查询前置知识的知识点"
        style="width: 100%"
        :no-data-text="knowledgeOptions.length ? '无匹配知识点' : '当前课程暂无知识点'"
      >
        <el-option
          v-for="o in knowledgeOptions"
          :key="o.id"
          :label="optionLabel(o)"
          :value="o.id"
        />
      </el-select>
      <el-button :loading="loading" :disabled="!selected" @click="doQueryPrereqs">
        查询前置知识
      </el-button>
    </div>

    <p v-if="selected" class="scope" data-testid="prereq-scope">
      <el-icon><Aim /></el-icon>
      <span>查询范围：{{ scopeText }}</span>
    </p>
    <p v-else class="scope muted">
      <el-icon><InfoFilled /></el-icon>
      <span>尚未选择知识点；可从上方路径节点或掌握详情点击「查前置」定位。</span>
    </p>

    <div v-loading="loading" class="prereq-result">
      <template v-if="result">
        <template v-if="result.count">
          <el-divider content-position="left">共 {{ result.count }} 个前置知识</el-divider>
          <div v-for="(p, i) in result.prerequisites" :key="`${p.name}-${i}`" class="rec-item">
            <div class="rec-name">
              <el-tag size="small" :type="p.depth ? 'primary' : 'info'">
                {{ p.reason || `${p.depth} 级前置` }}
              </el-tag>
              <b>{{ p.name }}</b>
            </div>
            <div v-if="p.description" class="rec-desc">{{ p.description }}</div>
          </div>
        </template>
        <el-empty
          v-else
          description="该知识点在当前范围内暂无前置知识，可直接学习"
          :image-size="60"
        />
      </template>
      <el-alert
        v-else-if="queryError"
        :title="`前置知识查询失败：${queryError}`"
        type="error"
        :closable="false"
        show-icon
      />
      <el-empty
        v-else-if="!loading && !selected"
        description="选择知识点后查看它的前置知识"
        :image-size="60"
      />
    </div>
  </el-card>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Aim, InfoFilled, Search } from '@element-plus/icons-vue'
import { api } from '../../api'
import { useLatestRequest, isAbortError } from '../../composables/useLatestRequest'
import '../../styles/path-panels.css'

const props = defineProps({
  courseId: { type: [String, Number], default: '' },
  /** 已选知识点的 kp_id；为空时不发起查询 */
  modelValue: { type: [String, Number], default: '' },
  /** 当前课程的全部知识点：[{ id, label, documentId, documentName }] */
  knowledgeOptions: { type: Array, default: () => [] },
})
const emit = defineEmits(['update:modelValue'])

const selectedId = computed({
  get: () => props.modelValue ?? '',
  set: (value) => emit('update:modelValue', value ?? ''),
})
const selected = computed(() => props.knowledgeOptions.find(
  (o) => String(o.id) === String(props.modelValue),
) || null)

function optionLabel(option) {
  return option.documentName ? `${option.label} · ${option.documentName}` : option.label
}

const scopeText = computed(() => {
  const option = selected.value
  if (!option) return ''
  if (option.documentName) return `资料《${option.documentName}》内的「${option.label}」`
  if (option.documentId) return `资料 #${option.documentId} 内的「${option.label}」`
  return `整门课程（该知识点未标注来源资料）·「${option.label}」`
})

const request = useLatestRequest()
const result = ref(null)
const loading = ref(false)
const queryError = ref('')

async function doQueryPrereqs() {
  const option = selected.value
  if (!option) return
  const { token, signal } = request.beginRead()
  loading.value = true
  queryError.value = ''
  result.value = null
  try {
    // 同时带 document_id 与 kp_id：后端在来源资料范围内按主键定位目标，避免同名串档。
    const data = await api.getPrerequisites(
      option.label, props.courseId, option.documentId, { signal }, option.id,
    )
    if (!request.isLatest(token)) return
    result.value = data || { count: 0, prerequisites: [] }
  } catch (e) {
    if (isAbortError(e)) return
    if (!request.isLatest(token)) return
    queryError.value = e.message || '查询失败'
    ElMessage.error(`前置知识查询失败：${e.message}`)
  } finally {
    if (request.isLatest(token)) loading.value = false
  }
}

// 切换课程 / 知识点 / 候选项（知识点刷新）时作废旧请求并清空旧结果；有选中项则自动查询。
watch(
  () => [props.courseId, props.modelValue, props.knowledgeOptions],
  () => {
    request.invalidate()
    loading.value = false
    result.value = null
    queryError.value = ''
    if (selected.value) doQueryPrereqs()
  },
  { immediate: true },
)
</script>

<style scoped>
.prereq-panel :deep(.el-card__body) {
  padding-top: 12px;
}
.btn-row .el-button {
  margin-left: 0;
}
.scope {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 12px 0 0;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--brand-50, #eef3ff);
  color: var(--color-text-regular, #334155);
  font-size: 13px;
  line-height: 1.6;
}
.scope .el-icon {
  flex-shrink: 0;
  margin-top: 3px;
  color: var(--brand-600, #4f6ef7);
}
.scope.muted {
  background: var(--color-bg-soft, #f5f7fa);
  color: var(--color-text-secondary, #64748b);
}
.prereq-result {
  min-height: 72px;
  margin-top: 10px;
}
</style>
