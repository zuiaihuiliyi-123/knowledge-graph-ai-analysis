<template>
  <div class="teaching">
    <header class="top">
      <div>
        <p>{{ home ? dateText : '教学工作台 / 课后练习' }}</p>
        <h1>{{ home ? '教学工作台' : '作业管理' }}</h1>
      </div>
      <div class="actions">
        <router-link v-if="home" class="soft" to="/messages">消息中心 · {{ data?.messages?.filter(m => !m.seen).length || 0 }}</router-link>
        <button class="soft" aria-label="刷新数据" :disabled="loading" @click="load"><el-icon><Refresh /></el-icon></button>
        <router-link v-if="data?.courses.length" class="primary" :to="bankLink(course)">
          <el-icon><Plus /></el-icon>布置作业
        </router-link>
        <router-link v-else class="primary" to="/teacher">课程管理</router-link>
      </div>
    </header>
    <el-alert v-if="error" type="error" :closable="false" :title="error"><button @click="load">重试</button></el-alert>
    <el-skeleton v-else-if="!data" animated :rows="8" />
    <template v-else-if="!data.courses.length">
      <section class="paper empty"><h2>从第一门课程开始</h2><p>创建课程并邀请学生，之后可以从题库选题发布作业。</p>
        <router-link class="primary" to="/teacher">前往课程管理</router-link>
      </section>
    </template>
    <template v-else>
      <div v-if="home" class="metrics">
        <router-link v-for="m in metrics" :key="m.label" :to="{ name: 'assignments', query: { filter: m.filter } }" class="metric">
          <span class="icon" :class="m.color"><el-icon><component :is="m.icon" /></el-icon></span>
          <div><p>{{ m.label }}</p><b>{{ m.value }}</b> {{ m.unit }}</div>
          <el-icon><ArrowRight /></el-icon>
        </router-link>
      </div>
      <div :class="{ board: home }">
        <section class="paper">
          <header class="bar">
            <h2>{{ home ? '优先处理' : '全部作业' }}</h2>
            <router-link v-if="home" :to="{name: 'assignments'}">全部作业 <el-icon><ArrowRight /></el-icon></router-link>
            <span v-else>共 {{ filtered.length }} 项</span>
          </header>
          <div v-if="!home" class="filters">
            <el-select v-model="course" aria-label="筛选课程" placeholder="全部课程" clearable>
              <el-option v-for="c in data.courses" :key="c.course_id" :label="c.course_name" :value="c.course_id" />
            </el-select>
            <el-input v-model="keyword" placeholder="搜索作业名称" clearable :prefix-icon="Search" />
            <div class="segments">
              <button v-for="name in filters" :key="name" :aria-pressed="filter === name" @click="filter = name">{{ name }}</button>
            </div>
          </div>
          <article v-for="t in displayed" :key="t.task_id" class="task">
            <div class="bar">
              <div class="grow">
                <p class="course">{{ courseNames.get(t.course_id) }}</p>
                <router-link class="title" :to="assignmentLink(t)">{{ t.title }}</router-link>
              </div>
              <span class="label" :class="{ muted: state(t) === '已截止', orange: state(t) === '题目异常' }">{{ state(t) }}</span>
            </div>
            <p class="sub" :class="{ warn: urgent(t) }">
              <el-icon><Clock /></el-icon>{{ dueLabel(t.due_ts) }} 截止 · {{ t.question_count }} 题
            </p>
            <div class="progress-line">
              <progress :value="t.submitted" :max="t.total || 1" aria-label="交齐人数" />
              <span>交齐 <b>{{ t.submitted }}/{{ t.total }}</b> 人</span>
            </div>
            <div class="bar">
              <div class="actions">
                <router-link :to="assignmentLink(t,'missing')">未交齐 {{ t.missing }} 人</router-link>
                <router-link :to="assignmentLink(t,'weak')">易错分析</router-link>
              </div>
              <router-link v-if="t.pending" class="soft" :to="assignmentLink(t,'grading')">去批改 · {{ t.pending }} 题 <el-icon><Right /></el-icon></router-link>
              <router-link v-else class="soft" :to="assignmentLink(t)">查看详情 <el-icon><Right /></el-icon></router-link>
            </div>
          </article>
          <div v-if="!displayed.length" class="empty">
            <h3>{{ data.tasks.length ? '没有符合条件的作业' : '还没有布置作业' }}</h3>
            <p>从题库勾选题目，填写名称和截止时间，发布后即可查看收交进度。</p>
            <router-link :to="bankLink(course)">前往题库选题</router-link>
          </div>
        </section>
        <aside v-if="home">
          <section class="paper">
            <header class="bar"><h2><el-icon><Timer /></el-icon>即将截止</h2><span>未来 7 天</span></header>
            <router-link v-for="t in upcoming" :key="t.task_id" :to="assignmentLink(t,'missing')" class="line">
              <div class="date"><b>{{ new Date(t.due_ts*1000).getDate() }}</b>{{ new Date(t.due_ts*1000).getMonth()+1 }} 月</div>
              <div class="grow"><strong>{{ t.title }}</strong><p>{{ courseNames.get(t.course_id) }} · {{ dueLabel(t.due_ts).slice(-5) }}</p></div>
              <span :class="{warn:t.missing}">{{ !t.total ? '暂无学生' : t.missing ? t.missing+' 人未齐' : '已收齐' }}</span>
            </router-link>
            <p v-if="!upcoming.length" class="empty">近期没有即将截止的作业</p>
          </section>
          <section class="paper">
            <header class="bar"><h2><el-icon><Collection /></el-icon>我的教学课程</h2><router-link to="/teacher">管理课程</router-link></header>
            <div v-for="(c,i) in data.courses" :key="c.course_id" class="line">
              <span class="icon" :class="['blue','mint','orange'][i%3]">{{ c.course_name.slice(0,1) }}</span>
              <router-link class="grow" :to="{ name:'assignments', query:{ course:c.course_id } }">
                <strong>{{ c.course_name }}</strong><p>{{ c.students }} 名学生 · {{ counts.get(c.course_id) || 0 }} 项作业</p>
              </router-link>
              <router-link :to="bankLink(c.course_id)">布置作业</router-link>
            </div>
          </section>
        </aside>
      </div>
    </template>
  </div>
</template>

<script setup>
import { ref, computed, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowRight, Clock, Collection, EditPen, Files, Plus, Refresh, Right, Search, Timer, User } from '@element-plus/icons-vue'
import { api } from '../api'
import { useTeaching, bankLink, assignmentLink, dueLabel } from '../composables/useTeaching'
import '../styles/teaching.css'

const route = useRoute()
const home = computed(() => route.name === 'teaching-home')
const { data, loading, load, error, now, state } = useTeaching(api.teachingHome)
const filters = ['全部', '进行中', '待批改', '未交齐', '已截止', '题目异常']
const course = ref()
const keyword = ref('')
const filter = ref('全部')
watch(() => route.fullPath, () => {
  if (!['teaching-home','assignments'].includes(route.name)) return
  keyword.value = ''
  course.value = Number(route.query.course) || undefined
  filter.value = filters.includes(route.query.filter) ? route.query.filter : '全部'
  load()
}, { immediate: true })
const dateText = computed(() => new Date(now.value * 1000).toLocaleDateString('zh-CN', { month:'long', day:'numeric', weekday:'long' }))
const tasks = computed(() => data.value?.tasks || [])
const courseNames = computed(() => new Map(data.value.courses.map(c => [c.course_id, c.course_name])))
const counts = computed(() => {
  const map = new Map()
  for (const t of tasks.value) map.set(t.course_id, (map.get(t.course_id) || 0) + 1)
  return map
})
const metrics = computed(() => [
  { label: '进行中的作业', value: tasks.value.filter(t => state(t) === '进行中').length, unit:'项', icon: Files, color:'blue', filter:'进行中' },
  { label: '待批改作答', value: tasks.value.reduce((n,t) => n+t.pending,0), unit:'题', icon: EditPen, color:'orange', filter:'待批改' },
  { label: '未交齐作业', value: tasks.value.reduce((n,t) => n+t.missing,0), unit:'人次', icon: User, color:'mint', filter:'未交齐' },
])
const upcoming = computed(() => tasks.value.filter(t => state(t) === '进行中' && t.due_ts - now.value < 7*86400).slice(0,4))
const urgent = t => state(t) === '进行中' && t.due_ts - now.value < 86400
const priority = t => t.pending ? 0 : state(t) === '题目异常' ? 1 : state(t) === '进行中' ? 2 : 3
const filtered = computed(() => tasks.value.filter(t => {
  if (course.value && t.course_id !== course.value || !t.title.toLowerCase().includes(keyword.value.trim().toLowerCase())) return false
  return filter.value === '全部' || filter.value === state(t) || (filter.value === '待批改' && t.pending) || (filter.value === '未交齐' && t.missing)
}).sort((a,b) => priority(a) - priority(b) || (priority(a) === 3 ? b.due_ts-a.due_ts : a.due_ts-b.due_ts)))
const displayed = computed(() => home.value ? filtered.value.slice(0,4) : filtered.value)
</script>
