<template>
  <main class="hub mastery-page">
    <header class="page-head">
      <div>
        <h1>掌握度与路径</h1>
        <p>
          当前课程：<b class="current-course">{{ currentCourse?.course_name || '未选择' }}</b>
          · 根据已判分作答和自评更新 · 未评估不计入平均值
        </p>
      </div>
      <div class="tools">
        <el-select v-model="cid" :disabled="loading" aria-label="切换课程" @change="change">
          <el-option v-for="c in courses" :key="c.course_id" :value="c.course_id" :label="c.course_name" />
        </el-select>
        <el-button :loading="loading" @click="init">刷新</el-button>
      </div>
    </header>

    <el-alert v-if="error" :title="error" type="error" :closable="false" show-icon />

    <el-skeleton v-if="loading" animated :rows="7" />
    <el-empty v-else-if="!courses.length" description="加入课程后即可查看掌握度与学习路径" />
    <el-empty
      v-else-if="!points.length"
      :description="error ? '加载掌握度失败，请点击刷新重试' : (cid ? '课程暂无知识点，请联系老师完成图谱抽取' : '加入课程后即可查看画像')"
    />
    <template v-else>
      <!-- 1. 掌握概况：沿用综合掌握度口径，只统计已评估知识点 -->
      <section class="summary" aria-label="掌握概况">
        <div>
          <span>综合掌握度</span>
          <b>{{ mean }}</b>
          <small>已评估知识点平均</small>
        </div>
        <div>
          <span>已评估</span>
          <b>{{ assessed.length }} / {{ points.length }}</b>
          <small>有已判分作答或自评</small>
        </div>
        <div>
          <span>薄弱知识点</span>
          <b>{{ weak.length }}</b>
          <small>≤ 60%</small>
        </div>
        <div>
          <span>已掌握知识点</span>
          <b>{{ mastered.length }}</b>
          <small>≥ 80%</small>
        </div>
        <div>
          <span>未评估</span>
          <b>{{ unassessed.length }}</b>
          <small>暂无作答与自评</small>
        </div>
      </section>

      <!-- 1.5 学习趋势与周报：按 ISO 周聚合本人学习记录与已判分作答 -->
      <section class="card trend-section" aria-labelledby="trend-title">
        <div class="head trend-head">
          <div>
            <h2 id="trend-title">学习趋势与周报</h2>
            <p>按 ISO 周（周一开始）聚合本人学习记录与已判分作答；不做时长估算。</p>
          </div>
          <el-select
            v-if="weeklyWeeks.length"
            v-model="week"
            size="small"
            aria-label="选择周报周次"
            @change="loadWeekly"
          >
            <el-option v-for="w in weeklyWeeks" :key="w" :value="w" :label="w" />
          </el-select>
        </div>
        <template v-if="weekly">
          <div class="trend-kpis">
            <div><span>本周新增掌握</span><b>{{ weekly.overview.new_mastered }}</b></div>
            <div><span>本周作答</span><b>{{ weekly.overview.answers }}</b></div>
            <div><span>本周正确率</span><b>{{ weekly.overview.accuracy == null ? '—' : weekly.overview.accuracy + '%' }}</b></div>
            <div><span>本周活跃天数</span><b>{{ weekly.overview.active_days }}</b></div>
          </div>
          <ul class="trend-suggestions">
            <li v-for="(s, i) in weekly.suggestions" :key="i">{{ s }}</li>
          </ul>
        </template>
        <el-table v-if="trendWeeks.length" :data="trendWeeks" size="small">
          <el-table-column prop="week" label="周次" width="110" />
          <el-table-column prop="new_mastered" label="新增掌握" width="90" align="center" />
          <el-table-column prop="answers" label="作答" width="80" align="center" />
          <el-table-column label="正确率" width="90" align="center">
            <template #default="{ row }">{{ row.accuracy == null ? '—' : row.accuracy + '%' }}</template>
          </el-table-column>
          <el-table-column prop="active_days" label="活跃天数" align="center" />
        </el-table>
        <p v-else class="trend-empty">暂无学习趋势数据</p>
      </section>

      <!-- 2. 个人学习路径：页面主要区域，只展示掌握度接口给出的这一份主推荐 -->
      <section class="card path-section" aria-labelledby="path-title">
        <div class="head path-head">
          <div class="path-intro">
            <h2 id="path-title">个人学习路径</h2>
            <p v-if="goalPoint">
              目标：<b>{{ goalPoint.name }}</b>
              <span v-if="goalPoint.document_id"> · {{ docName(goalPoint.document_id) }}</span>
              · 当前路径只包含达成该目标所需的知识点。
            </p>
            <p>
              {{ profile?.has_edges
                ? '先满足先修关系，再结合薄弱程度、复习间隔和后续依赖排序。'
                : '暂无可用先修关系，按薄弱程度和复习间隔排序。' }}
            </p>
            <p>已掌握的知识点距上次作答满 14 天后，会重新安排复习。</p>
          </div>
          <div class="goal-picker">
            <label for="mastery-goal-select">学习目标</label>
            <el-select
              id="mastery-goal-select"
              v-model="goal"
              :empty-values="[null, undefined]"
              placeholder="自动推荐 · 先补弱"
              filterable
              aria-label="设置学习目标"
              @change="changeGoal"
            >
              <el-option label="自动推荐 · 先补弱" value="" />
              <el-option v-for="p in points" :key="p.kp_id" :value="p.kp_id" :label="pointOptionLabel(p)" />
            </el-select>
          </div>
        </div>

        <!-- 目标详情：保留旧「目标路径」面板独有的结构性先修链，不再放第二个目标选择器 -->
        <div v-if="goalPoint" class="goal-detail">
          <div class="goal-detail-head">
            <div class="goal-detail-title">
              <span class="goal-label">目标详情</span>
              <b>{{ goalPoint.name }}</b>
              <el-tag size="small" :type="levelTagType(levelOf(goalPoint))">{{ levelOf(goalPoint) }}</el-tag>
              <span v-if="goalPoint.document_id" class="goal-doc">{{ docName(goalPoint.document_id) }}</span>
            </div>
            <el-button link type="primary" @click="clearGoal">改回自动推荐</el-button>
          </div>
          <div v-if="targetPathLoading" class="goal-chain-loading">正在查询该目标的先修链…</div>
          <template v-else-if="targetPaths.length">
            <p class="goal-tip">图谱中的先修链（从入门到目标，按最短路径）：</p>
            <div v-for="(targetPath, pi) in targetPaths" :key="pi" class="target-path-row">
              <span class="target-path-index">路径 {{ pi + 1 }}</span>
              <template v-for="(step, si) in targetPath" :key="`${pi}-${si}-${step.name}`">
                <span class="target-step">{{ step.name }}</span>
                <span v-if="si < targetPath.length - 1" class="target-arrow" aria-hidden="true">→</span>
              </template>
            </div>
          </template>
          <template v-else-if="targetFallback">
            <p class="goal-tip">{{ targetReason || '该知识点未抽取到先修路径，以下为相关概念，可先了解' }}</p>
            <div v-if="targetRelated.length" class="target-related">
              <el-tag v-for="(r, i) in targetRelated" :key="`${r.name}-${i}`" type="info" effect="plain">
                {{ r.name }}
              </el-tag>
            </div>
          </template>
          <p v-else-if="targetError" class="goal-tip target-error">先修链暂不可用：{{ targetError }}</p>
          <p v-else-if="targetChecked" class="goal-tip">
            该知识点暂无先修链信息，可直接按上方个人学习路径学习。
          </p>
          <p v-else class="goal-tip">正在准备目标先修链…</p>
        </div>

        <div class="path-body">
          <MasteryPathChain
            v-if="visiblePathSteps.length"
            :steps="visiblePathSteps"
            @practice="practice"
            @read="read"
            @prereq="openPrereq"
          />
          <el-empty
            v-else
            description="暂无学习步骤，可选择其他目标或稍后刷新"
            :image-size="72"
          />
        </div>
        <div v-if="path.length > limit" class="path-footer">
          <el-button plain @click="limit += 8">
            显示更多步骤（还有 {{ path.length - limit }} 步）
          </el-button>
        </div>
        <p v-if="path.length" class="path-note">
          点击路径节点上的「查前置知识」可定位到下方查询面板；练习提交后关闭弹窗会重新加载掌握度与路径。
        </p>
      </section>

      <!-- 3. 知识点掌握详情 + 4. 前置知识查询（辅助） -->
      <div class="detail-grid">
        <section class="card detail-section" aria-labelledby="detail-title">
          <div class="head">
            <h2 id="detail-title">知识点掌握详情</h2>
            <p>作答得分按时间加权，每 14 天权重减半。有自评时二者各占一半。≤60% 为薄弱，≥80% 为已掌握。</p>
            <div class="detail-filters">
              <el-input v-model="search" clearable placeholder="查找知识点" aria-label="查找知识点" />
              <div class="level-filters" role="group" aria-label="按掌握状态筛选">
                <button
                  v-for="f in levelFilters"
                  :key="f.key"
                  type="button"
                  class="level-chip"
                  :class="{ active: levelFilter === f.key }"
                  :aria-pressed="levelFilter === f.key"
                  @click="levelFilter = f.key"
                >
                  {{ f.label }} <span>{{ f.count }}</span>
                </button>
              </div>
            </div>
          </div>

          <div v-if="filtered.length" class="detail-list">
            <article v-for="p in filtered" :key="p.kp_id" class="point-item">
              <div class="point-top">
                <div class="point-title">
                  <strong>{{ p.name }}</strong>
                  <el-tag size="small" :type="levelTagType(levelOf(p))">{{ levelOf(p) }}</el-tag>
                  <span v-if="p.document_id" class="point-doc">{{ docName(p.document_id) }}</span>
                </div>
                <div class="tools point-actions">
                  <el-button v-if="p.question_id" size="small" plain @click="practice(p)">去练习</el-button>
                  <el-button v-if="p.document_id" size="small" plain @click="read(p)">阅读讲义</el-button>
                  <el-button size="small" link type="primary" @click="target(p)">设为目标</el-button>
                  <el-button size="small" link type="primary" @click="openPrereq(p)">查前置</el-button>
                </div>
              </div>
              <p v-if="p.description" class="point-desc">{{ p.description }}</p>
              <el-progress
                v-if="p.mastery != null"
                :percentage="Math.max(0, Math.min(100, p.mastery))"
                :color="masteryColor(p.mastery)"
                :stroke-width="10"
              />
              <div v-else class="no-evidence">尚未评估 · 暂无已判分作答或自评，可先查看前置知识或开始练习</div>
              <p class="point-meta">
                <span>已判分 {{ p.attempts || 0 }} 次</span>
                <span v-if="p.accuracy != null">加权得分 {{ p.accuracy }}%</span>
                <span v-if="p.manual != null">自评 {{ Math.round((p.manual || 0) * 100) }}%</span>
                <span v-if="p.days_since != null">距上次作答 {{ Math.round(p.days_since) }} 天</span>
                <span v-if="!p.question_id && !p.document_id">暂无关联练习或资料，可先查看前置知识</span>
              </p>
            </article>
          </div>
          <el-empty
            v-else
            :description="search || levelFilter !== 'all' ? '没有符合筛选条件的知识点' : '课程暂无知识点'"
            :image-size="70"
          />
        </section>

        <aside ref="prereqEl" class="prereq-card" aria-label="前置知识查询">
          <PathPrereqPanel
            v-model="prereqKpId"
            :course-id="cid"
            :knowledge-options="knowledgeOptions"
          />
        </aside>
      </div>
    </template>

    <StudySessionDialog v-if="session" :session="session" @close="closeSession" />
  </main>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import StudySessionDialog from '../components/student/StudySessionDialog.vue'
import MasteryPathChain from '../components/student/MasteryPathChain.vue'
import PathPrereqPanel from '../components/student/PathPrereqPanel.vue'
import { useLatestRequest, isAbortError } from '../composables/useLatestRequest'

const route = useRoute()
const router = useRouter()

function queryString(value) {
  if (Array.isArray(value)) return value.length ? String(value[0] ?? '') : ''
  return value == null ? '' : String(value)
}

const LEVELS = ['薄弱', '未评估', '巩固', '已掌握']
const courses = ref([])
const cid = ref(null)
const goal = ref(queryString(route.query.goal))
const search = ref('')
const levelFilter = ref('all')
const limit = ref(5)
const profile = ref(null)
const documents = ref([])
const error = ref('')
const session = ref(null)
const loading = ref(true)
const prereqKpId = ref('')
const prereqEl = ref(null)

// 学习趋势与个人周报（只统计本人；接口失败不影响掌握度主视图）
const trend = ref(null)
const weekly = ref(null)
const week = ref('')
const trendWeeks = computed(() => [...(trend.value?.weekly || [])].reverse())
const weeklyWeeks = computed(() => weekly.value?.available_weeks || [])
let trendSeq = 0
async function loadWeekly() {
  const id = ++trendSeq
  if (!cid.value) { weekly.value = null; return }
  try {
    const result = await api.getWeeklyReport(cid.value, week.value)
    if (id === trendSeq) { weekly.value = result; week.value = result.week }
  } catch {
    if (id === trendSeq) weekly.value = null
  }
}
async function loadTrend() {
  const id = ++trendSeq
  trend.value = null
  weekly.value = null
  if (!cid.value) return
  try {
    const result = await api.getLearningTrends(cid.value, 8)
    if (id !== trendSeq) return
    trend.value = result
    await loadWeekly()
  } catch {
    if (id === trendSeq) { trend.value = null; weekly.value = null }
  }
}

const profileRequest = useLatestRequest()
const targetRequest = useLatestRequest()
// 从旧链接 / 阅读器返回时携带的资料与知识点上下文；切换课程后清空，避免把旧课上下文带到新课。
const legacyDocumentId = ref(queryString(route.query.document_id))
const legacyKpId = ref(queryString(route.query.kp_id))
let docSeq = 0
let appliedInitialContext = false

const points = computed(() => profile.value?.points || [])
const currentCourse = computed(() => courses.value.find((c) => c.course_id === cid.value) || null)
const documentMap = computed(() => {
  const map = new Map()
  for (const d of documents.value) {
    const id = d.doc_id ?? d.document_id ?? d.id
    if (id != null) map.set(String(id), d.file_name || d.filename || d.document_name || `资料 #${id}`)
  }
  return map
})

function docName(id) {
  if (id == null || id === '') return ''
  return documentMap.value.get(String(id)) || `资料 #${id}`
}

function levelOf(p) {
  if (p?.level) return p.level
  if (p?.mastery == null) return '未评估'
  return p.mastery <= 60 ? '薄弱' : p.mastery < 80 ? '巩固' : '已掌握'
}

function levelTagType(level) {
  if (level === '已掌握') return 'success'
  if (level === '薄弱') return 'warning'
  if (level === '巩固') return 'primary'
  return 'info'
}

function masteryColor(value) {
  return value <= 60 ? '#c67025' : value >= 80 ? '#138679' : '#3971c9'
}

function pointOptionLabel(p) {
  const doc = docName(p.document_id)
  return doc ? `${p.name} · ${doc}` : p.name
}

const assessed = computed(() => points.value.filter((p) => p.mastery != null))
const unassessed = computed(() => points.value.filter((p) => levelOf(p) === '未评估'))
const weak = computed(() => points.value.filter((p) => levelOf(p) === '薄弱'))
const mastered = computed(() => points.value.filter((p) => levelOf(p) === '已掌握'))
const mean = computed(() => (
  assessed.value.length
    ? `${Math.round(assessed.value.reduce((sum, p) => sum + p.mastery, 0) / assessed.value.length)}%`
    : '—'
))

const levelFilters = computed(() => [
  { key: 'all', label: '全部', count: points.value.length },
  ...LEVELS.map((level) => ({
    key: level,
    label: level,
    count: points.value.filter((p) => levelOf(p) === level).length,
  })),
])

const filtered = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  return points.value.filter((p) => {
    if (levelFilter.value !== 'all' && levelOf(p) !== levelFilter.value) return false
    return !keyword || String(p.name || '').toLowerCase().includes(keyword)
  })
})

const goalPoint = computed(() => (
  points.value.find((p) => String(p.kp_id) === String(goal.value)) || null
))

const knowledgeOptions = computed(() => points.value.map((p) => ({
  id: p.kp_id,
  label: p.name,
  documentId: p.document_id,
  documentName: p.document_id ? docName(p.document_id) : '',
})))

// 掌握度接口返回的 path 顺序即主推荐顺序；这里只补充知识点详情与状态，不重新排序。
const path = computed(() => {
  const byId = new Map(points.value.map((p) => [String(p.kp_id), p]))
  return (profile.value?.path || []).map((step) => {
    const point = byId.get(String(step.kp_id)) || {
      kp_id: step.kp_id,
      name: step.kp_id,
      level: '未评估',
      mastery: null,
    }
    return {
      ...point,
      ...step,
      level: levelOf(point),
      documentName: point.document_id ? docName(point.document_id) : '',
    }
  })
})
const visiblePathSteps = computed(() => path.value.slice(0, limit.value))

// ---- 目标详情中的结构性先修链（旧「目标路径」面板的独有信息） ----
const targetPathLoading = ref(false)
const targetPaths = ref([])
const targetFallback = ref(false)
const targetRelated = ref([])
const targetReason = ref('')
const targetChecked = ref(false)
const targetError = ref('')

function resetTargetState() {
  targetRequest.invalidate()
  targetPathLoading.value = false
  targetPaths.value = []
  targetFallback.value = false
  targetRelated.value = []
  targetReason.value = ''
  targetChecked.value = false
  targetError.value = ''
}

async function loadTargetPath() {
  const target = goalPoint.value
  if (!target) return
  const { token, signal } = targetRequest.beginRead()
  targetPathLoading.value = true
  targetError.value = ''
  targetChecked.value = false
  try {
    const result = await api.pathToTarget(
      target.name, cid.value, target.document_id, { signal }, target.kp_id,
    )
    if (!targetRequest.isLatest(token)) return
    targetPaths.value = result?.paths || []
    targetFallback.value = !!result?.fallback
    targetRelated.value = result?.related || []
    targetReason.value = result?.reason || ''
    targetChecked.value = true
  } catch (e) {
    if (isAbortError(e)) return
    if (!targetRequest.isLatest(token)) return
    targetPaths.value = []
    targetFallback.value = false
    targetRelated.value = []
    targetChecked.value = true
    targetError.value = e.message || '查询失败'
  } finally {
    if (targetRequest.isLatest(token)) targetPathLoading.value = false
  }
}

async function loadDocuments(courseId) {
  const seq = ++docSeq
  try {
    const list = await api.getDocuments(courseId)
    if (seq !== docSeq || cid.value !== courseId) return
    documents.value = Array.isArray(list) ? list : []
  } catch {
    if (seq === docSeq && cid.value === courseId) documents.value = []
  }
}

async function load() {
  if (!cid.value) {
    profileRequest.invalidate()
    resetTargetState()
    profile.value = null
    loading.value = false
    return
  }
  const requestedCid = cid.value
  const requestedGoal = goal.value
  const { token, signal } = profileRequest.beginRead()
  // 切换课程/目标时先作废旧的目标先修链请求，避免晚到的旧响应写回新页面。
  resetTargetState()
  loading.value = true
  error.value = ''
  limit.value = 5
  try {
    const result = await api.mastery(requestedCid, requestedGoal, { signal })
    if (!profileRequest.isLatest(token)) return
    profile.value = result || { points: [], path: [], has_edges: false }
    if (goal.value && !points.value.some((p) => String(p.kp_id) === String(goal.value))) {
      goal.value = ''
      syncUrl()
    }
    if (goal.value) loadTargetPath()
    applyInitialContext()
  } catch (e) {
    if (isAbortError(e)) return
    if (!profileRequest.isLatest(token)) return
    error.value = e.message || '加载掌握度失败'
    profile.value = null
  } finally {
    if (profileRequest.isLatest(token)) loading.value = false
  }
}

/** 兼容旧学习路径链接携带的 kp_id / document_id：作为前置查询的初始范围线索。 */
function applyInitialContext() {
  if (appliedInitialContext) return
  appliedInitialContext = true
  if (legacyKpId.value && points.value.some((p) => String(p.kp_id) === legacyKpId.value)) {
    prereqKpId.value = legacyKpId.value
    return
  }
  if (!legacyDocumentId.value) return
  const preferred = path.value.find((p) => String(p.document_id ?? '') === legacyDocumentId.value)
    || points.value.find((p) => String(p.document_id ?? '') === legacyDocumentId.value)
  if (preferred) prereqKpId.value = String(preferred.kp_id)
}

function syncUrl() {
  const query = {}
  if (cid.value) query.course_id = String(cid.value)
  if (goal.value) query.goal = String(goal.value)
  if (legacyDocumentId.value) query.document_id = legacyDocumentId.value
  if (legacyKpId.value) query.kp_id = legacyKpId.value
  router.replace({ name: 'mastery', query }).catch(() => {})
}

async function init() {
  loading.value = true
  error.value = ''
  try {
    const home = await api.studyHome()
    courses.value = home.courses || []
    const requestedCid = Number(queryString(route.query.course_id))
    if (!courses.value.some((c) => c.course_id === cid.value)) {
      cid.value = courses.value.find((c) => c.course_id === requestedCid)?.course_id
        || home.tasks?.find((t) => t.state === 'open')?.course_id
        || courses.value[0]?.course_id
      if (requestedCid && cid.value !== requestedCid) {
        goal.value = ''
        legacyDocumentId.value = ''
        legacyKpId.value = ''
      }
      if (!goal.value) goal.value = queryString(route.query.goal)
    }
    // 把实际定位到的课程写回地址栏：旧链接课程失效/无权时不会继续显示错位上下文。
    if (cid.value) syncUrl()
    if (cid.value) {
      documents.value = []
      await Promise.all([load(), loadDocuments(cid.value)])
    } else {
      profile.value = null
      loading.value = false
    }
    await loadTrend()
  } catch (e) {
    error.value = e.message || '加载课程失败'
    loading.value = false
    profile.value = null
  }
}

function change() {
  goal.value = ''
  search.value = ''
  levelFilter.value = 'all'
  prereqKpId.value = ''
  documents.value = []
  legacyDocumentId.value = ''
  legacyKpId.value = ''
  appliedInitialContext = true
  week.value = ''
  syncUrl()
  load()
  loadTrend()
  if (cid.value) loadDocuments(cid.value)
}

function changeGoal() {
  limit.value = 5
  syncUrl()
  load()
}

function clearGoal() {
  goal.value = ''
  limit.value = 5
  syncUrl()
  load()
}

function target(p) {
  if (!p || p.kp_id == null) return
  goal.value = String(p.kp_id)
  limit.value = 5
  syncUrl()
  load()
  nextTick(() => {
    document.querySelector('.path-section')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}

function openPrereq(p) {
  if (!p || p.kp_id == null) return
  prereqKpId.value = String(p.kp_id)
  nextTick(() => {
    prereqEl.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  })
}

function read(p) {
  if (!p?.document_id) return
  const query = { course_id: cid.value, from: 'mastery' }
  if (goal.value) query.goal = goal.value
  if (p.kp_id != null) query.kp_id = String(p.kp_id)
  if (legacyDocumentId.value) query.document_id = legacyDocumentId.value
  router.push({ name: 'reader', params: { docId: p.document_id }, query })
}

function practice(p) {
  if (!p?.question_id) return
  session.value = {
    returnLabel: '返回学习路径',
    course_id: cid.value,
    question_id: p.question_id,
    title: p.name,
    course: currentCourse.value?.course_name || '',
  }
}

function closeSession() {
  session.value = null
  // 练习返回后重新读取掌握度与路径，使分数变化立即反映在主推荐上。
  load()
}

onMounted(init)
</script>

<style scoped src="./learningHub.css"></style>
<style scoped>
.mastery-page {
  max-width: 1180px;
}
.page-head {
  align-items: flex-start;
}
.page-head > div:first-child {
  flex: 1;
  min-width: 220px;
}
.current-course {
  color: var(--brand-700, #143e57);
}
.mastery-page .summary {
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
}
.mastery-page .summary small {
  display: block;
  margin-top: 6px;
  font-size: 12px;
  color: #a9c8d8;
  line-height: 1.4;
}

/* ===== 个人学习路径 ===== */
.path-section {
  margin-bottom: 18px;
}
.path-head {
  align-items: flex-start;
  gap: 18px;
}
.path-intro {
  flex: 1;
  min-width: 240px;
}
.path-intro p {
  margin-top: 6px;
}
.goal-picker {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 270px;
  max-width: 100%;
}
.goal-picker label {
  font-size: 13px;
  color: var(--text-secondary, #586d84);
}
.goal-picker .el-select {
  width: 100%;
}
.goal-detail {
  margin: 0 24px 16px;
  padding: 12px 14px;
  border: 1px solid var(--border-color, #dfe7ef);
  border-radius: 12px;
  background: var(--bg-soft, #f7faff);
}
.goal-detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.goal-detail-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 14px;
}
.goal-label {
  color: var(--text-secondary, #586d84);
  font-size: 13px;
}
.goal-doc {
  color: var(--text-secondary, #586d84);
  font-size: 12px;
}
.goal-tip {
  margin-top: 8px;
  font-size: 13px;
  color: var(--text-secondary, #586d84);
}
.goal-tip.target-error {
  color: var(--color-danger, #a33a20);
}
.goal-chain-loading {
  margin-top: 8px;
  font-size: 13px;
  color: var(--text-secondary, #586d84);
}
.target-path-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.target-path-index {
  font-size: 12px;
  color: var(--text-secondary, #586d84);
  margin-right: 2px;
}
.target-step {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary, #20334a);
  padding: 2px 8px;
  border-radius: 6px;
  background: var(--brand-50, #eef3ff);
  border: 1px solid var(--brand-200, #d7e2fb);
}
.target-arrow {
  color: var(--brand-500, #7c95f5);
  font-weight: 700;
}
.target-related {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.path-body {
  padding: 4px 24px 8px;
}
.path-footer {
  display: flex;
  justify-content: center;
  padding: 0 24px 14px;
}
.path-note {
  margin: 0 24px 18px;
  font-size: 12px;
  color: var(--text-secondary, #7a8da2);
  line-height: 1.6;
}

/* ===== 掌握详情 + 前置查询 ===== */
.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(300px, 0.7fr);
  gap: 18px;
  align-items: start;
}
.detail-section {
  min-width: 0;
}
.detail-filters {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-top: 12px;
}
.detail-filters .el-input {
  width: 200px;
  max-width: 100%;
}
.level-filters {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.level-chip {
  border: 1px solid var(--border-color, #dfe7ef);
  border-radius: 999px;
  background: var(--bg-card, #fff);
  color: var(--text-secondary, #586d84);
  padding: 4px 10px;
  font-size: 12px;
  line-height: 1.5;
  cursor: pointer;
  transition: background 0.15s, border-color 0.15s, color 0.15s;
}
.level-chip:hover {
  border-color: var(--brand-300, #b7c9f8);
  color: var(--brand-700, #2f54c7);
}
.level-chip.active {
  background: var(--brand-50, #eef3ff);
  border-color: var(--brand-500, #7c95f5);
  color: var(--brand-700, #2f54c7);
  font-weight: 600;
}
.level-chip:focus-visible {
  outline: 2px solid var(--color-primary, #4f6ef7);
  outline-offset: 2px;
}
.level-chip span {
  opacity: 0.75;
  margin-left: 2px;
}
.detail-list {
  max-height: 760px;
  overflow: auto;
}
.point-item + .point-item {
  border-top: 1px solid var(--border-light, #e5ebf2);
}
.point-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.point-title {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  min-width: 0;
}
.point-title strong {
  font-size: 15px;
  color: var(--text-primary, #20334a);
}
.point-doc {
  font-size: 12px;
  color: var(--text-secondary, #7a8da2);
}
.point-actions {
  gap: 4px;
  justify-content: flex-end;
}
.point-actions .el-button {
  padding-left: 4px;
  padding-right: 4px;
}
.point-desc {
  margin: 8px 0 0;
  font-size: 13px;
  color: var(--text-regular, #586d84);
  line-height: 1.65;
}
.point-item .el-progress {
  margin-top: 10px;
}
.no-evidence {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  background: var(--bg-soft, #f5f7fa);
  color: var(--text-secondary, #64748b);
  font-size: 13px;
  line-height: 1.6;
}
.point-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-secondary, #586d84);
  line-height: 1.6;
}
.point-meta span + span::before {
  content: '·';
  margin-right: 12px;
  color: var(--text-muted, #b5c2d2);
}
.prereq-card {
  min-width: 0;
  position: sticky;
  top: 16px;
}

@media (max-width: 960px) {
  .detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .prereq-card {
    position: static;
  }
  .mastery-page .summary {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .detail-list {
    max-height: none;
  }
}

@media (max-width: 780px) {
  .mastery-page {
    padding: 12px 12px 36px;
  }
  .mastery-page .summary {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .goal-picker {
    width: 100%;
  }
  .goal-detail {
    margin: 0 16px 14px;
  }
  .path-body {
    padding: 4px 16px 8px;
  }
  .path-footer,
  .path-note {
    padding-left: 16px;
    padding-right: 16px;
    margin-left: 0;
    margin-right: 0;
  }
  .detail-filters .el-input {
    width: 100%;
  }
  .point-actions {
    justify-content: flex-start;
  }
}
.trend-section { margin-bottom: 16px; }
.trend-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.trend-kpis { display: flex; flex-wrap: wrap; gap: 12px; margin: 8px 0; }
.trend-kpis div { border: 1px solid var(--border-light, #ebeef5); border-radius: 8px; padding: 8px 14px; min-width: 120px; }
.trend-kpis span { display: block; font-size: 12px; color: #909399; }
.trend-kpis b { font-size: 20px; color: var(--brand-600, #4f6ef7); }
.trend-suggestions { margin: 6px 0 10px; padding-left: 18px; color: #606266; font-size: 13px; }
.trend-empty { color: #909399; font-size: 13px; margin: 8px 0 0; }
</style>
