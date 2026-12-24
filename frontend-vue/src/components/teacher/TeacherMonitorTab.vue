<template>
  <div>
    <TeacherCoursePicker
      v-if="!courseId"
      description="请先选择要查看教学监测的课程"
      :courses="courses"
      :model-value="courseId"
      @update:model-value="emit('update:courseId', $event)"
      @go-courses="emit('go-courses')"
    />

    <template v-else>
      <TeacherContextBar
        back-text="返回文档列表"
        :course-name="courseName"
        :document-name="documentName"
        @back="emit('back')"
      />

      <!-- 第一层：班级学习情况（真实学生数据） -->
      <el-card class="page-card">
        <div class="chart-title-line">
          <el-icon><UserFilled /></el-icon> 班级学习情况
          <span class="class-note">（无选课关系表，班级学生 = 在该课程有学习记录的学生）</span>
        </div>

        <div v-loading="monitorLoading" class="class-summary">
          <div v-for="k in monitorKpis" :key="k.label" class="class-kpi">
            <div class="class-kpi-value" :style="{ color: k.color }">{{ k.value }}</div>
            <div class="class-kpi-label">{{ k.label }}</div>
          </div>
        </div>

        <el-empty
          v-if="!monitorLoading && monitorData && !monitorData.student_count"
          description="暂无学生学习记录（尚未有学生开始学习该课程）"
          :image-size="80"
        />
        <div v-else ref="progressDistRef" class="dist-chart"></div>
      </el-card>

      <!-- 知识点掌握度：按知识点聚合全班自评 + 练习证据（只读实时计算） -->
      <el-card class="page-card">
        <div class="chart-title-line">
          <el-icon><DataAnalysis /></el-icon> 班级知识点掌握度
          <span class="class-note">掌握度 = 0.5×练习(14 天半衰期) + 0.5×自评；无证据显示「—」，不当作 0 分</span>
          <el-dropdown trigger="click" class="report-export" @command="exportReport">
            <el-button size="small" type="primary" plain>导出报告</el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="csv">CSV（Excel 直接打开）</el-dropdown-item>
                <el-dropdown-item command="docx">Word（DOCX）</el-dropdown-item>
                <el-dropdown-item command="html">HTML（可打印为 PDF）</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </div>

        <div v-loading="masteryLoading" class="class-summary">
          <div v-for="k in masteryKpis" :key="k.label" class="class-kpi">
            <div class="class-kpi-value" :style="{ color: k.color }">{{ k.value }}</div>
            <div class="class-kpi-label">{{ k.label }}</div>
          </div>
        </div>

        <el-empty
          v-if="!masteryLoading && masteryData && !masteryItems.length"
          description="暂无知识点（请先上传课程文档并完成知识抽取）"
          :image-size="80"
        />
        <template v-else>
          <div
            v-show="masteryChartItems.length"
            ref="masteryChartRef"
            class="dist-chart mastery-chart"
          ></div>
          <el-table :data="masteryItems" v-loading="masteryLoading" size="small" max-height="360">
            <el-table-column prop="name" label="知识点" min-width="160" show-overflow-tooltip />
            <el-table-column prop="category" label="类别" width="80" align="center" />
            <el-table-column label="已掌握 / 学习中 / 未学习" width="180" align="center">
              <template #default="{ row }">
                {{ row.mastered_count }} / {{ row.learning_count }} / {{ row.untouched_count }}
              </template>
            </el-table-column>
            <el-table-column label="练习正确率" width="110" align="center">
              <template #default="{ row }">
                {{ row.exercise_accuracy == null ? '—' : row.exercise_accuracy + '%' }}
              </template>
            </el-table-column>
            <el-table-column label="自评" width="90" align="center">
              <template #default="{ row }">
                {{ row.self_mastery == null ? '—' : row.self_mastery }}
              </template>
            </el-table-column>
            <el-table-column label="掌握度" width="150" align="center">
              <template #default="{ row }">
                <el-progress
                  v-if="row.mastery != null"
                  :percentage="row.mastery"
                  :color="masteryColor(row.mastery)"
                  :stroke-width="10"
                />
                <span v-else class="cell-empty">—</span>
              </template>
            </el-table-column>
            <el-table-column label="分档" width="90" align="center">
              <template #default="{ row }">
                <el-tag :type="levelTagType(row.level)" size="small" effect="plain">
                  {{ row.level }}
                </el-tag>
              </template>
            </el-table-column>
            <template #empty>
              <el-empty description="暂无知识点掌握数据" :image-size="80" />
            </template>
          </el-table>
        </template>
      </el-card>

      <!-- 学情预警：五条可解释信号 + 高/中/正常三档（规则实时计算，不调模型） -->
      <el-card class="page-card">
        <div class="chart-title-line">
          <el-icon><WarningFilled /></el-icon> 学情预警
          <span class="class-note">{{ thresholdNote }}</span>
        </div>

        <div class="risk-summary">
          <div
            v-for="s in riskSummary"
            :key="s.key"
            class="risk-chip"
            :class="{ active: riskLevelFilter === s.key }"
            @click="riskLevelFilter = riskLevelFilter === s.key ? 'all' : s.key"
          >
            <span class="risk-chip-count" :style="{ color: s.color }">{{ s.count }}</span>
            <span class="risk-chip-label">{{ s.label }}</span>
          </div>
        </div>

        <div class="table-toolbar">
          <el-radio-group v-model="riskLevelFilter" size="small">
            <el-radio-button v-for="lv in riskLevels" :key="lv.value" :value="lv.value">
              {{ lv.label }}
            </el-radio-button>
          </el-radio-group>
        </div>

        <el-table :data="riskStudents" v-loading="riskLoading" size="small">
          <el-table-column prop="student_name" label="学生" min-width="140" />
          <el-table-column label="风险等级" width="100" align="center">
            <template #default="{ row }">
              <el-tag :type="riskTagType(row.risk_level)" size="small" effect="plain">
                {{ riskLevelLabel(row.risk_level) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="学习进度" width="100" align="center">
            <template #default="{ row }">
              {{ row.progress == null ? '—' : row.progress + '%' }}
            </template>
          </el-table-column>
          <el-table-column label="正确率" width="90" align="center">
            <template #default="{ row }">
              {{ row.accuracy == null ? '—' : row.accuracy + '%' }}
            </template>
          </el-table-column>
          <el-table-column label="最近活跃" width="120" align="center">
            <template #default="{ row }">
              {{ row.last_active_days == null ? '无记录' : row.last_active_days + ' 天前' }}
            </template>
          </el-table-column>
          <el-table-column label="触发原因" min-width="260">
            <template #default="{ row }">
              <template v-if="row.signals && row.signals.length">
                <el-tooltip
                  v-for="sig in row.signals"
                  :key="sig.key"
                  :content="sig.detail"
                  placement="top"
                >
                  <el-tag size="small" type="warning" effect="plain" class="rec-tag">
                    {{ sig.label }}
                  </el-tag>
                </el-tooltip>
              </template>
              <span v-else class="cell-empty">—</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" align="center">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openRiskStudent(row)">查看</el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无学生（或该等级下没有学生）" :image-size="80" />
          </template>
        </el-table>
      </el-card>

      <!-- 学生学习情况表格 -->
      <el-card class="page-card">
        <div class="chart-title-line"><el-icon><User /></el-icon> 学生学习情况</div>

        <div class="table-toolbar">
          <el-input
            v-model="monitorSearch"
            placeholder="搜索学生姓名 / 用户名"
            clearable
            :prefix-icon="Search"
            style="width: 240px"
          />
          <el-select v-model="monitorProgressFilter" placeholder="进度筛选" clearable style="width: 150px">
            <el-option
              v-for="b in progressBins"
              :key="b.value"
              :label="b.label"
              :value="b.value"
            />
          </el-select>
        </div>

        <el-table
          :data="pagedMonitorStudents"
          v-loading="monitorLoading"
          :default-sort="{ prop: 'progress', order: 'ascending' }"
          @sort-change="onMonitorSortChange"
        >
          <el-table-column prop="student_name" label="学生" sortable="custom" min-width="140">
            <template #default="{ row }">
              <span class="student-cell">
                {{ row.student_name }}
                <span v-if="row.username && row.username !== row.student_name" class="student-username">
                  @{{ row.username }}
                </span>
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="total_knowledge" label="知识点总数" width="110" align="center" />
          <el-table-column prop="mastered_count" label="已掌握" width="90" align="center" />
          <el-table-column prop="progress" label="学习进度" sortable="custom" min-width="150">
            <template #default="{ row }">
              <el-progress
                :percentage="row.progress"
                :color="progressColor(row.progress)"
                :stroke-width="10"
              />
            </template>
          </el-table-column>
          <el-table-column label="当前学习" min-width="160">
            <template #default="{ row }">
              <span v-if="row.current_name" class="current-name">{{ row.current_name }}</span>
              <span v-else class="cell-empty">—</span>
            </template>
          </el-table-column>
          <el-table-column label="推荐学习" min-width="180">
            <template #default="{ row }">
              <template v-if="row.recommended && row.recommended.length">
                <el-tag
                  v-for="r in row.recommended.slice(0, 3)"
                  :key="r.kp_id || r.name"
                  size="small"
                  class="rec-tag"
                >{{ r.name }}</el-tag>
              </template>
              <span v-else class="cell-empty">—</span>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="90" align="center">
            <template #default="{ row }">
              <el-tag :type="statusType(row.progress)" size="small" effect="plain">
                {{ statusText(row.progress) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="90" align="center" fixed="right">
            <template #default="{ row }">
              <el-button size="small" type="primary" link @click="openMonitorStudentDetail(row)">
                查看
              </el-button>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty description="暂无学生学习记录" :image-size="80" />
          </template>
        </el-table>

        <el-pagination
          v-if="filteredMonitorStudents.length > monitorPageSize"
          class="table-pagination"
          v-model:current-page="monitorPage"
          v-model:page-size="monitorPageSize"
          :page-sizes="[10, 20, 50]"
          :total="filteredMonitorStudents.length"
          layout="total, sizes, prev, pager, next"
        />
      </el-card>
    </template>

    <!-- 学生详情抽屉 -->
    <el-drawer v-model="monitorDetailVisible" title="学生学习详情" direction="rtl" size="480px">
      <template v-if="monitorDetailStudent">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="学生">
            {{ monitorDetailStudent.student_name }}
            <span
              v-if="monitorDetailStudent.username && monitorDetailStudent.username !== monitorDetailStudent.student_name"
              class="detail-username"
            >@{{ monitorDetailStudent.username }}</span>
          </el-descriptions-item>
          <el-descriptions-item label="当前课程">{{ courseName }}</el-descriptions-item>
          <el-descriptions-item label="学习进度">
            <el-progress
              :percentage="monitorDetailStudent.progress"
              :color="progressColor(monitorDetailStudent.progress)"
              :stroke-width="10"
            />
          </el-descriptions-item>
          <el-descriptions-item label="已掌握数量">
            {{ monitorDetailStudent.mastered_count }} / {{ monitorDetailStudent.total_knowledge }}
          </el-descriptions-item>
          <el-descriptions-item label="未学习数量">{{ monitorDetailStudent.unmastered_count }}</el-descriptions-item>
          <el-descriptions-item label="当前学习知识点">
            {{ monitorDetailStudent.current_name || '—' }}
          </el-descriptions-item>
          <el-descriptions-item label="收藏数量">{{ monitorDetailStudent.favorite_count }}</el-descriptions-item>
        </el-descriptions>

        <el-divider content-position="left">推荐学习知识点</el-divider>
        <ul v-if="monitorDetailStudent.recommended && monitorDetailStudent.recommended.length" class="rec-list">
          <li v-for="r in monitorDetailStudent.recommended" :key="r.kp_id || r.name">
            <el-tag size="small" effect="plain">{{ r.category || '知识点' }}</el-tag>
            <span class="rec-name">{{ r.name }}</span>
            <div class="rec-reason">{{ r.reason }}</div>
          </li>
        </ul>
        <el-empty v-else description="暂无推荐" :image-size="60" />

        <div class="drawer-actions">
          <el-button type="primary" :disabled="!currentDocumentId" @click="emit('view-graph')">查看知识图谱</el-button>
        </div>
      </template>
    </el-drawer>
  </div>
</template>

<script setup>
import { nextTick, onMounted, toRef, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { User, UserFilled, Search, DataAnalysis, WarningFilled } from '@element-plus/icons-vue'
import TeacherCoursePicker from './TeacherCoursePicker.vue'
import TeacherContextBar from './TeacherContextBar.vue'
import { PROGRESS_BINS, useTeacherMonitor } from '../../composables/teacher/useTeacherMonitor'
import { useClassAnalytics } from '../../composables/teacher/useClassAnalytics'
import { useEChart } from '../../composables/useEChart'
import { api } from '../../api'
import { ref } from 'vue'

const props = defineProps({
  active: { type: Boolean, default: false },
  courses: { type: Array, default: () => [] },
  courseId: { type: [String, Number], default: '' },
  courseName: { type: String, default: '' },
  documentName: { type: String, default: '' },
  currentDocumentId: { type: [String, Number], default: '' },
})

const emit = defineEmits(['update:courseId', 'back', 'go-courses', 'view-graph'])

const {
  monitorData,
  monitorLoading,
  monitorSearch,
  monitorProgressFilter,
  monitorPage,
  monitorPageSize,
  monitorDetailVisible,
  monitorDetailStudent,
  progressBins,
  monitorKpis,
  filteredMonitorStudents,
  pagedMonitorStudents,
  onMonitorSortChange,
  openMonitorStudentDetail,
  progressColor,
  statusText,
  statusType,
} = useTeacherMonitor({
  courseId: toRef(props, 'courseId'),
  active: toRef(props, 'active'),
})

const progressDistRef = ref(null)
const chart = useEChart(progressDistRef)

// ---- 学情分析（知识点掌握度 + 学习困难预警）----
const {
  masteryData,
  masteryLoading,
  masteryKpis,
  masteryItems,
  masteryChartItems,
  riskLoading,
  riskLevelFilter,
  riskLevels,
  riskStudents,
  riskSummary,
  thresholdNote,
  riskTagType,
  riskLevelLabel,
  masteryColor,
  levelTagType,
} = useClassAnalytics({
  courseId: toRef(props, 'courseId'),
  active: toRef(props, 'active'),
})

const masteryChartRef = ref(null)
const masteryChart = useEChart(masteryChartRef)

function renderMasteryChart() {
  if (!masteryChartRef.value) {
    masteryChart.dispose()
    return
  }
  const items = masteryChartItems.value
  const option = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '6%', bottom: '6%', top: '6%', containLabel: true },
    xAxis: {
      type: 'value',
      min: 0,
      max: 100,
      name: '掌握度',
      nameTextStyle: { color: '#909399', fontSize: 11 },
      axisLabel: { color: '#909399' },
      splitLine: { lineStyle: { color: '#f0f0f0', type: 'dashed' } },
    },
    yAxis: {
      type: 'category',
      data: items.map((it) => it.name),
      axisLabel: { color: '#606266', fontSize: 11, width: 110, overflow: 'truncate' },
      axisLine: { lineStyle: { color: '#dcdfe6' } },
    },
    series: [{
      type: 'bar',
      barWidth: '55%',
      data: items.map((it) => ({
        value: it.mastery,
        itemStyle: { color: masteryColor(it.mastery), borderRadius: [0, 6, 6, 0] },
      })),
    }],
  }
  masteryChart.setOption(option)
}

watch([masteryData, () => props.active], async ([data, isActive]) => {
  if (!isActive) return
  await nextTick()
  // 数据还没回来时保持空白，避免先闪一张空图；无证据的知识点不画柱
  if (!data) {
    masteryChart.dispose()
    return
  }
  if (!masteryChartItems.value.length) return
  renderMasteryChart()
}, { immediate: true })

/** 导出教学分析报告：后端按当前数据实时生成；用 blob 下载（避免把 token 放进 URL） */
async function exportReport(format) {
  const cid = String(props.courseId || '')
  if (!cid) return
  try {
    const blob = await api.exportTeachingReport(cid, format)
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `教学分析报告_${cid}.${format}`
    document.body.appendChild(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
  } catch (e) {
    ElMessage.warning(`导出失败：${e.message || '请稍后重试'}`)
  }
}

/** 预警名单的「查看」：复用既有学生详情抽屉（监测列表里找不到时用预警行数据兜底） */
function openRiskStudent(row) {
  const full = (monitorData.value?.students || []).find((s) => s.student_id === row.student_id)
  openMonitorStudentDetail(full || {
    student_name: row.student_name,
    username: row.username,
    progress: row.progress ?? 0,
    mastered_count: row.mastered_count,
    total_knowledge: row.total_knowledge,
    unmastered_count: Math.max(0, (row.total_knowledge || 0) - (row.mastered_count || 0)),
    current_name: null,
    favorite_count: 0,
    recommended: [],
  })
}

function renderProgressDist() {
  if (!progressDistRef.value) {
    chart.dispose()
    return
  }
  const students = monitorData.value?.students || []
  const labels = PROGRESS_BINS.map((b) => b.label)
  const counts = PROGRESS_BINS.map((b) => {
    const min = Number(b.value)
    return students.filter((s) => (min === 80 ? s.progress >= 80 : s.progress >= min && s.progress < min + 20)).length
  })
  const option = {
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: '3%', right: '4%', bottom: '8%', top: '10%', containLabel: true },
    xAxis: {
      type: 'category',
      data: labels,
      name: '学习进度',
      nameTextStyle: { color: '#909399', fontSize: 11 },
      axisLabel: { color: '#606266', fontSize: 11 },
      axisLine: { lineStyle: { color: '#dcdfe6' } },
    },
    yAxis: {
      type: 'value',
      name: '学生数',
      nameTextStyle: { color: '#909399', fontSize: 11 },
      minInterval: 1,
      axisLabel: { color: '#909399' },
      splitLine: { lineStyle: { color: '#f0f0f0', type: 'dashed' } },
    },
    series: [{
      type: 'bar',
      barWidth: '50%',
      itemStyle: {
        borderRadius: [6, 6, 0, 0],
        color: {
          type: 'linear',
          x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [
            { offset: 0, color: '#4f6ef7' },
            { offset: 1, color: '#8aa3f9' },
          ],
        },
      },
      data: counts,
    }],
  }
  if (counts.every((v) => v === 0)) {
    option.graphic = {
      type: 'text', left: 'center', top: 'middle',
      style: { text: '暂无数据', fill: '#909399', fontSize: 14 },
    }
  }
  chart.setOption(option)
}

watch([monitorData, () => props.active], async ([data, isActive]) => {
  if (!isActive) return
  await nextTick()
  // 数据还没回来时保持空白，避免先闪一张“暂无数据”的图；错误时清掉旧图
  if (!data) {
    chart.dispose()
    return
  }
  renderProgressDist()
}, { immediate: true })

onMounted(() => {
  chart.bindResize()
  masteryChart.bindResize()
})
</script>

<style scoped>
.chart-title-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
  margin-bottom: 12px;
}
.class-note {
  margin-left: auto;
  font-size: 12px;
  font-weight: 400;
  color: #c0c4cc;
}
.class-summary {
  display: flex;
  gap: 16px;
  margin-bottom: 8px;
}
.class-kpi {
  flex: 1;
  padding: 14px 16px;
  border-radius: 10px;
  background: var(--bg-card, #fafbfc);
  border: 1px solid #f0f2f5;
}
.class-kpi-value {
  font-size: 24px;
  font-weight: 700;
  font-family: 'DIN Alternate', 'Helvetica Neue', sans-serif;
}
.class-kpi-label {
  font-size: 12px;
  color: #909399;
  margin-top: 4px;
}
.dist-chart {
  height: 220px;
}
.table-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}
.student-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-weight: 600;
}
.student-username {
  font-size: 12px;
  color: #909399;
  font-weight: 400;
}
.current-name {
  color: #4f6ef7;
}
.cell-empty {
  color: #c0c4cc;
}
.rec-tag {
  margin: 2px 4px 2px 0;
}
.table-pagination {
  margin-top: 12px;
  justify-content: flex-end;
}
.detail-username {
  font-size: 12px;
  color: #909399;
  margin-left: 6px;
}
.rec-list {
  list-style: none;
  padding: 0;
  margin: 12px 0 0;
}
.rec-list li {
  padding: 8px 0;
  border-bottom: 1px dashed #e4e7ed;
}
.rec-name {
  font-weight: 600;
  margin-left: 8px;
}
.rec-reason {
  color: #909399;
  font-size: 12px;
  margin-top: 4px;
}
.drawer-actions {
  margin-top: 16px;
}
.mastery-chart {
  height: 260px;
  margin-bottom: 12px;
}
.report-export {
  margin-left: 8px;
}
.risk-summary {
  display: flex;
  gap: 16px;
  margin-bottom: 12px;
}
.risk-chip {
  flex: 1;
  padding: 12px 16px;
  border-radius: 10px;
  background: #fff;
  border: 1px solid var(--border-light, #f0f2f5);
  cursor: pointer;
  transition: transform .2s, border-color .2s;
}
.risk-chip:hover { transform: translateY(-2px); }
.risk-chip.active { border-color: var(--brand-600, #4f6ef7); }
.risk-chip-count {
  font-size: 24px;
  font-weight: 700;
  font-family: var(--font-family-number, 'DIN Alternate', sans-serif);
}
.risk-chip-label {
  font-size: 12px;
  color: #909399;
  margin-left: 6px;
}

/* v2 视觉增强 */
.chart-title-line { color: var(--text-primary); }
.chart-title-line::before {
  content: '';
  width: 4px;
  height: 15px;
  border-radius: 2px;
  background: var(--gradient-brand);
  margin-right: 2px;
}
.class-kpi {
  background: var(--bg-card, #fff);
  border: 1px solid var(--border-light);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-card);
  transition: transform .22s;
}
.class-kpi:hover { transform: translateY(-2px); }
.class-kpi-value { color: var(--brand-600); font-family: var(--font-family-number); }
.current-name { color: var(--brand-600); }
.rec-tag { border-radius: 999px; }
.rec-list li:last-child { border-bottom: none; }
</style>
