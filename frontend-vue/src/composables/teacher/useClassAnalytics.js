import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../../api'
import { useLatestRequest } from '../useLatestRequest'

export const RISK_LEVELS = [
  { value: 'all', label: '全部' },
  { value: 'high', label: '高风险' },
  { value: 'medium', label: '中风险' },
  { value: 'normal', label: '正常' },
]

const RISK_COLORS = { high: '#f56c6c', medium: '#e6a23c', normal: '#67c23a' }
const RISK_TAG_TYPES = { high: 'danger', medium: 'warning', normal: 'success' }
const LEVEL_TAG_TYPES = { 薄弱: 'danger', 一般: 'warning', 良好: 'success', 无数据: 'info' }

/**
 * 教师端学情分析：班级知识点掌握度 + 学习困难预警。
 *
 * 两个接口都是后端「读时计算」（不落库、不调模型），所以与教学监测一样：
 * 切课/切 Tab 时重新拉取，并用 useLatestRequest 保证旧响应不会覆盖新状态。
 * 掌握度/正确率/进度为 null 表示「暂无证据」，页面显示「—」，不能当成 0。
 */
export function useClassAnalytics({ courseId, active }) {
  const masteryData = ref(null)
  const masteryLoading = ref(false)
  const riskData = ref(null)
  const riskLoading = ref(false)
  const riskLevelFilter = ref('all')
  const masteryRequest = useLatestRequest()
  const riskRequest = useLatestRequest()

  async function loadMastery() {
    const cid = String(courseId.value || '')
    if (!cid) {
      masteryRequest.invalidate()
      masteryData.value = null
      masteryLoading.value = false
      return
    }
    const { token, signal } = masteryRequest.beginRead()
    masteryLoading.value = true
    try {
      const data = await api.getClassKpMastery(cid, { signal })
      if (!masteryRequest.isLatest(token) || String(courseId.value) !== cid) return
      masteryData.value = data
    } catch (e) {
      if (masteryRequest.isLatest(token) && String(courseId.value) === cid) {
        ElMessage.warning(`知识点掌握度加载失败：${e.message}`)
        masteryData.value = null
      }
    } finally {
      if (masteryRequest.isLatest(token)) masteryLoading.value = false
    }
  }

  async function loadRisk() {
    const cid = String(courseId.value || '')
    if (!cid) {
      riskRequest.invalidate()
      riskData.value = null
      riskLoading.value = false
      return
    }
    const { token, signal } = riskRequest.beginRead()
    riskLoading.value = true
    try {
      const data = await api.getAtRiskStudents(cid, { signal })
      if (!riskRequest.isLatest(token) || String(courseId.value) !== cid) return
      riskData.value = data
    } catch (e) {
      if (riskRequest.isLatest(token) && String(courseId.value) === cid) {
        ElMessage.warning(`学情预警加载失败：${e.message}`)
        riskData.value = null
      }
    } finally {
      if (riskRequest.isLatest(token)) riskLoading.value = false
    }
  }

  function loadAll() {
    loadMastery()
    loadRisk()
  }

  const masteryKpis = computed(() => {
    const d = masteryData.value
    return [
      { label: '平均掌握度', value: d?.avg_mastery == null ? '—' : d.avg_mastery, color: '#4f6ef7' },
      { label: '薄弱知识点', value: d?.weak_count ?? 0, color: '#f56c6c' },
      { label: '无数据知识点', value: d?.no_data_count ?? 0, color: '#909399' },
      { label: '统计学生数', value: d?.student_count ?? 0, color: '#67c23a' },
    ]
  })

  const masteryItems = computed(() => masteryData.value?.items || [])

  // 图表只画「有证据」的知识点（最多 12 个薄弱项；reverse 后最薄弱在最上方）
  const masteryChartItems = computed(() =>
    masteryItems.value.filter((it) => it.mastery != null).slice(0, 12).reverse(),
  )

  const riskStudents = computed(() => {
    const list = riskData.value?.students || []
    if (riskLevelFilter.value === 'all') return list
    return list.filter((s) => s.risk_level === riskLevelFilter.value)
  })

  const riskSummary = computed(() => {
    const s = riskData.value?.summary || {}
    return [
      { key: 'high', label: '高风险', count: s.high ?? 0, color: RISK_COLORS.high },
      { key: 'medium', label: '中风险', count: s.medium ?? 0, color: RISK_COLORS.medium },
      { key: 'normal', label: '正常', count: s.normal ?? 0, color: RISK_COLORS.normal },
    ]
  })

  // 把后端实际生效的阈值展示出来，教师能核对「为什么算风险」
  const thresholdNote = computed(() => {
    const th = riskData.value?.thresholds
    if (!th) return ''
    return `判定阈值：进度 < ${th.low_progress}% ｜ 不活跃 > ${th.inactive_days} 天 ｜ 加入 ≥ ${th.not_started_days} 天无记录 ｜ 作答 ≥ ${th.min_answers} 题且正确率 < ${th.low_accuracy}% ｜ 同题答错 ≥ ${th.repeat_wrong} 次`
  })

  function riskColor(level) {
    return RISK_COLORS[level] || '#909399'
  }

  function riskTagType(level) {
    return RISK_TAG_TYPES[level] || 'info'
  }

  function riskLevelLabel(level) {
    return riskData.value?.level_labels?.[level] || level
  }

  function masteryColor(value) {
    if (value == null) return '#c0c4cc'
    if (value >= 80) return '#67c23a'
    if (value >= 60) return '#e6a23c'
    return '#f56c6c'
  }

  /** 掌握度分档 → el-tag type（薄弱 danger / 一般 warning / 良好 success / 无数据 info） */
  function levelTagType(level) {
    return LEVEL_TAG_TYPES[level] || 'info'
  }

  watch(courseId, (cid) => {
    masteryRequest.invalidate()
    riskRequest.invalidate()
    if (!cid) {
      masteryData.value = null
      riskData.value = null
      masteryLoading.value = false
      riskLoading.value = false
      return
    }
    if (active.value) loadAll()
  }, { immediate: true })

  watch(active, (isActive) => {
    if (isActive && courseId.value) loadAll()
  })

  return {
    masteryData,
    masteryLoading,
    masteryKpis,
    masteryItems,
    masteryChartItems,
    riskData,
    riskLoading,
    riskLevelFilter,
    riskLevels: RISK_LEVELS,
    riskStudents,
    riskSummary,
    thresholdNote,
    riskColor,
    riskTagType,
    riskLevelLabel,
    masteryColor,
    levelTagType,
    loadMastery,
    loadRisk,
  }
}
