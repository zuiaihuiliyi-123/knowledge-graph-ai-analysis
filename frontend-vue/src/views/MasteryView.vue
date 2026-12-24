<template>
  <main class="hub">
    <header>
      <div><h1>掌握度与路径</h1><p>根据已判分作答和自评更新 · 未评估不计入平均值</p></div>
      <div class="tools">
        <el-select v-model="cid" :disabled="loading" aria-label="切换课程" @change="change">
          <el-option v-for="c in courses" :key="c.course_id" :value="c.course_id" :label="c.course_name" />
        </el-select>
        <el-button :loading="loading" @click="init">刷新</el-button>
      </div>
    </header>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-skeleton v-if="loading" animated :rows="7" />
    <el-empty v-else-if="!points.length" :description="cid ? '课程暂无知识点，请联系老师完成图谱抽取' : '加入课程后即可查看画像'" />
    <template v-else>
      <div class="summary">
        <div><span>平均掌握度</span><b>{{ mean }}</b></div>
        <div><span>已评估</span><b>{{ assessed.length }} / {{ points.length }}</b></div>
        <div><span>需要补弱</span><b>{{ points.filter(p => p.level==='薄弱').length }}</b></div>
        <div><span>已掌握</span><b>{{ points.filter(p => p.level==='已掌握').length }}</b></div>
      </div>
      <div class="columns">
        <section class="card">
          <div class="head">
            <h2>学习趋势与周报</h2>
            <p>按 ISO 周（周一开始）聚合本人学习记录与已判分作答；不做时长估算。</p>
            <el-select v-if="weeklyWeeks.length" v-model="week" size="small"
              aria-label="选择周报周次" @change="loadWeekly">
              <el-option v-for="w in weeklyWeeks" :key="w" :value="w" :label="w" />
            </el-select>
          </div>
          <template v-if="weekly">
            <div class="summary">
              <div><span>本周新增掌握</span><b>{{ weekly.overview.new_mastered }}</b></div>
              <div><span>本周作答</span><b>{{ weekly.overview.answers }}</b></div>
              <div><span>本周正确率</span><b>{{ weekly.overview.accuracy == null ? '—' : weekly.overview.accuracy + '%' }}</b></div>
              <div><span>本周活跃天数</span><b>{{ weekly.overview.active_days }}</b></div>
            </div>
            <ul class="suggestions">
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
          <el-empty v-else description="暂无学习趋势数据" :image-size="70" />
        </section>
        <section class="card">
          <div class="head">
            <h2>个人学习路径</h2>
            <p>{{ profile.has_edges ? '先满足先修关系，再结合薄弱程度、复习间隔和后续依赖排序。' : '暂无可用先修关系，按薄弱程度和复习间隔排序。' }}</p>
            <p>已掌握的知识点距上次作答满 14 天后，会重新安排复习。</p>
            <el-select v-model="goal" :empty-values="[null,undefined]" placeholder="自动推荐 · 先补弱" filterable aria-label="设置学习目标" @change="load">
              <el-option label="自动推荐 · 先补弱" value="" />
              <el-option v-for="p in points" :key="p.kp_id" :value="p.kp_id" :label="p.name" />
            </el-select>
          </div>
          <article v-for="(p,i) in path.slice(0,limit)" :key="p.kp_id">
            <div class="meta"><el-tag :type="i?'info':'primary'">{{ i ? '第 '+(i+1)+' 步' : '下一步' }}</el-tag>{{ p.reason }} · {{ p.level }}</div>
            <h3>{{ p.name }}</h3><p>{{ p.description }}</p>
            <div class="tools">
              <el-button v-if="p.question_id" :type="i?'default':'primary'" @click="practice(p)">开始练习</el-button>
              <el-button v-if="p.document_id" plain @click="read(p)">阅读讲义</el-button>
              <span v-if="!p.question_id && !p.document_id">暂无关联资料或练习</span>
            </div>
          </article>
          <div class="head" v-if="path.length>limit"><el-button @click="limit+=8">更多步骤</el-button></div>
          <el-empty v-if="!path.length" description="全部达到 80%，可选择目标继续巩固" />
        </section>
        <section class="card">
          <div class="head">
            <h2>知识点画像</h2>
            <p>作答得分按时间加权，每 14 天权重减半。有自评时二者各占一半。≤60% 为薄弱，≥80% 为已掌握。</p>
            <el-input v-model="search" clearable placeholder="查找知识点" />
          </div>
          <article v-for="p in filtered" :key="p.kp_id">
            <div class="line"><strong>{{ p.name }}</strong><el-button link type="primary" @click="target(p)">设为目标</el-button></div>
            <el-progress v-if="p.mastery!=null" :percentage="p.mastery" :color="p.mastery<=60?'#c67025':p.mastery>=80?'#138679':'#3971c9'" />
            <p>{{ p.level }} · 已判分 {{ p.attempts }} 次
              <span v-if="p.accuracy!=null"> · 加权得分 {{ p.accuracy }}</span>
              <span v-if="p.manual!=null"> · 自评 {{ p.manual*100 }}%</span>
            </p>
          </article>
          <el-empty v-if="!filtered.length" description="没有匹配的知识点" />
        </section>
      </div>
    </template>
    <StudySessionDialog v-if="session" :session="session" @close="session=null;load()" />
  </main>
</template>
<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import StudySessionDialog from '../components/student/StudySessionDialog.vue'
const router = useRouter()
const courses = ref([]), cid = ref(), goal = ref(router.currentRoute.value.query.goal || ''), search = ref(''), limit = ref(5)
const profile = ref(null), error = ref(''), session = ref(null), loading = ref(true)
const points = computed(() => profile.value?.points || [])
const assessed = computed(() => points.value.filter(p => p.mastery!=null))
const mean = computed(() => assessed.value.length ?
  Math.round(assessed.value.reduce((n,p)=>n+p.mastery,0)/assessed.value.length)+'%' : '—')
const filtered = computed(() => points.value.filter(p => p.name.toLowerCase().includes(search.value.trim().toLowerCase())))
const trend = ref(null), weekly = ref(null), week = ref('')
const trendWeeks = computed(() => [...(trend.value?.weekly || [])].reverse())
const weeklyWeeks = computed(() => weekly.value?.available_weeks || [])
const path = computed(() => {
  const map = new Map(points.value.map(p => [p.kp_id,p]))
  return (profile.value?.path || []).map(step => ({...map.get(step.kp_id),...step}))
})
let seq = 0
async function load() {
  const id = ++seq
  loading.value = true
  error.value = ''
  limit.value = 5
  try {
    const result = await api.mastery(cid.value, goal.value)
    if (seq === id) {
      profile.value = result
      if (!result.points.some(p => p.kp_id === goal.value)) goal.value = ''
    }
  } catch(e) {
    if (seq === id) { error.value=e.message; profile.value=null }
  } finally { if (seq === id) loading.value=false }
}
function change() {
  goal.value = search.value = ''
  week.value = ''
  load()
  loadTrend()
}
let trendSeq = 0
async function loadWeekly() {
  const id = ++trendSeq
  if (!cid.value) { weekly.value = null; return }
  try {
    const result = await api.getWeeklyReport(cid.value, week.value)
    if (id === trendSeq) { weekly.value = result; week.value = result.week }
  } catch (e) {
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
  } catch (e) {
    if (id === trendSeq) { trend.value = null; weekly.value = null }
  }
}
async function init() {
  loading.value = true
  try {
    const home = await api.studyHome()
    courses.value = home.courses
    if (!courses.value.some(c => c.course_id === cid.value)) {
      cid.value = courses.value.find(c => c.course_id === Number(router.currentRoute.value.query.course_id))?.course_id || home.tasks.find(t => t.state === 'open')?.course_id || courses.value[0]?.course_id
      if (cid.value !== Number(router.currentRoute.value.query.course_id)) goal.value = ''
    }
    if (cid.value) await load()
    else { profile.value=null; loading.value=false }
    await loadTrend()
  } catch(e) { error.value=e.message; loading.value=false; profile.value=null }
}
function target(p) {
  goal.value = p.kp_id
  document.querySelector('.hub')?.scrollIntoView({behavior:'smooth'})
  load()
}
function read(p) {
  router.push({name:'reader',params:{docId:p.document_id},query:{course_id:cid.value,from:'mastery',goal:goal.value}})
}
function practice(p) {
  session.value = {returnLabel:'返回学习路径',course_id:cid.value,question_id:p.question_id,title:p.name,
    course:courses.value.find(c=>c.course_id===cid.value).course_name}
}
onMounted(init)
</script>
<style scoped src="./learningHub.css"></style>
