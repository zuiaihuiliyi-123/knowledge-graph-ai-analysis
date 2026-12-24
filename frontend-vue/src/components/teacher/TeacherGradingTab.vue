<template>
  <div>
    <TeacherCoursePicker
      v-if="!courseId"
      description="请先选择要批改的课程"
      :courses="courses"
      :model-value="courseId"
      :show-go-courses="false"
      @update:model-value="emit('update:courseId', $event)"
    />

    <template v-else>
      <!-- 与课程文档/图谱管理/题库管理保持一致：当前课程 + 可切换课程 -->
      <TeacherContextBar
        back-text="返回课程列表"
        :course-name="courseName"
        :courses="courses"
        :course-id="courseId"
        show-switcher
        @back="emit('go-courses')"
        @update:course-id="emit('update:courseId', $event)"
      />

      <el-card class="page-card">
        <div class="chart-title-line">
          <el-icon><EditPen /></el-icon> 批改进度
          <span class="class-note">（主观题提交后不判分，批改后才给出分数；≥60 分记为答对）</span>
          <el-button size="small" text type="primary" @click="loadGrading">刷新</el-button>
        </div>
        <div v-loading="gradingLoading" class="class-summary">
          <div class="class-kpi" :class="{ highlight: (gradingSummary?.pending ?? 0) > 0 }">
            <div class="class-kpi-value">{{ gradingSummary?.pending ?? 0 }}</div>
            <div class="class-kpi-label">待批改</div>
          </div>
          <div class="class-kpi">
            <div class="class-kpi-value">{{ gradingSummary?.graded ?? 0 }}</div>
            <div class="class-kpi-label">已批改</div>
          </div>
          <div class="class-kpi">
            <div class="class-kpi-value">{{ gradingSummary?.manual_total ?? 0 }}</div>
            <div class="class-kpi-label">主观题作答</div>
          </div>
          <div class="class-kpi">
            <div class="class-kpi-value">{{ gradingSummary?.avg_score ?? 0 }}</div>
            <div class="class-kpi-label">已批改平均分</div>
          </div>
        </div>
      </el-card>

      <el-card class="page-card">
        <div class="chart-title-line">
          <el-icon><DocumentChecked /></el-icon> {{ gradingStatus === 'GRADED' ? '已批改作答（可复查与改判）' : '待批改作答' }}
          <span class="class-note">
            {{ gradingStatus === 'GRADED'
              ? '（按批改时间倒序；改分数或评语后点「改判」即覆盖旧结果）'
              : '（先交先批；分数与评语在同一行填写，点「批改」即保存）' }}
          </span>
        </div>

        <div class="question-toolbar grading-toolbar">
          <el-radio-group v-model="gradingStatus" @change="onGradingStatusChange">
            <el-radio-button value="PENDING">待批改</el-radio-button>
            <el-radio-button value="GRADED">已批改</el-radio-button>
          </el-radio-group>
          <el-select v-model="gradingDocFilter" placeholder="全部学习资料" clearable style="width: 200px" @change="changeDocumentFilter">
            <el-option v-for="d in documents" :key="d.doc_id" :label="d.file_name" :value="String(d.doc_id)" />
          </el-select>
          <!-- 按学生筛选（选项来自批改台已加载的记录，无需额外请求） -->
          <el-select v-model="gradingStudentFilter" placeholder="全部学生" clearable filterable style="width: 160px" @change="changeStudentFilter">
            <el-option v-for="s in gradingStudentOptions" :key="s.value" :label="s.label" :value="s.value" />
          </el-select>
          <el-input-number v-model="gradingBatchScore" :min="0" :max="100" :step="10" controls-position="right" style="width: 130px" />
          <el-input v-model="gradingBatchComment" placeholder="批量评语（可选）" style="width: 200px" />
          <el-button :disabled="!gradingSelection.length" type="primary" plain @click="batchGrade">
            批量{{ gradingStatus === 'GRADED' ? '改判' : '给分' }}（已选 {{ gradingSelection.length }}）
          </el-button>
        </div>
        <div class="grading-table-wrap">
        <el-table
          :data="gradingList"
          v-loading="gradingLoading"
          row-key="record_id"
          max-height="560"
          @selection-change="onGradingSelection"
        >
          <el-table-column type="selection" width="46" />
          <el-table-column label="学生" width="120">
            <template #default="{ row }">{{ row.student_name }}</template>
          </el-table-column>
          <el-table-column label="题型" width="90">
            <template #default="{ row }"><el-tag size="small" effect="plain">{{ row.q_type_label }}</el-tag></template>
          </el-table-column>
          <el-table-column label="题干" min-width="180" show-overflow-tooltip>
            <template #default="{ row }">{{ row.stem }}</template>
          </el-table-column>
          <el-table-column label="学生解答 / 参考答案" min-width="260">
            <template #default="{ row }">
              <div v-if="row.q_type === 'FILL'">
                <div v-for="b in row.blanks" :key="b.key" class="grade-blank-row">
                  <span class="grade-blank-label">{{ b.label }}</span>
                  <span class="grade-blank-user">{{ blankAnswerOf(row, b.key) || '（未填）' }}</span>
                  <span class="grade-blank-ref">参考：{{ b.answer }}</span>
                </div>
              </div>
              <div v-else>
                <div class="grade-essay-user">{{ row.user_answer || '（未作答）' }}</div>
                <div class="grade-blank-ref">参考答案：{{ row.reference_answer }}</div>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="answered_at" label="提交时间" width="150" />
          <!-- 已批改视图：复查用（当前得分、评语、批改时间），改动后可再次提交改判 -->
          <el-table-column v-if="gradingStatus === 'GRADED'" label="批改结果" min-width="200">
            <template #default="{ row }">
              <el-tag size="small" :type="row.is_correct ? 'success' : 'danger'" effect="plain">
                {{ row.score ?? 0 }} 分 · {{ row.is_correct ? '通过' : '未通过' }}
              </el-tag>
              <div class="class-note">{{ row.comment || '（无评语）' }}</div>
            </template>
          </el-table-column>
          <el-table-column v-if="gradingStatus === 'GRADED'" prop="graded_at" label="批改时间" width="150" />
          <el-table-column :label="gradingStatus === 'GRADED' ? '改判' : '给分'" width="240" fixed="right">
            <template #default="{ row }">
              <div class="grade-action">
                <div class="opt-row">
                  <el-input-number
                    v-model="gradingScore[row.record_id]"
                    :min="0"
                    :max="100"
                    :step="10"
                    controls-position="right"
                    size="small"
                    aria-label="分数"
                    style="width: 110px"
                  />
                  <el-button
                    size="small"
                    type="primary"
                    :loading="gradingSavingId === row.record_id"
                    :disabled="gradingSavingId !== null && gradingSavingId !== row.record_id"
                    @click="submitGrade(row)"
                  >
                    {{ gradingStatus === 'GRADED' ? '改判' : '批改' }}
                  </el-button>
                </div>
                <el-input
                  v-model="gradingComment[row.record_id]"
                  placeholder="评语（可选，学生可见）"
                  maxlength="500"
                  size="small"
                  aria-label="评语（可选，学生可见）"
                />
              </div>
            </template>
          </el-table-column>
          <template #empty>
            <el-empty
              :description="gradingStatus === 'GRADED'
                ? '还没有已批改的主观题作答（批改后会出现在这里，可随时改判）'
                : '没有待批改的作答（学生提交填空/解答题后会出现在这里）'"
              :image-size="80"
            />
          </template>
        </el-table>
        </div>

        <!-- 移动端/窄屏：每条作答一张卡片，避免宽表把题干、解答与打分拆到不同列 -->
        <div class="grading-cards">
          <el-empty
            v-if="!gradingLoading && !gradingList.length"
            :description="gradingStatus === 'GRADED'
              ? '还没有已批改的主观题作答（批改后会出现在这里，可随时改判）'
              : '没有待批改的作答（学生提交填空/解答题后会出现在这里）'"
            :image-size="80"
          />
          <article
            v-for="row in gradingList"
            :key="`card-${row.record_id}`"
            class="grade-card"
            :class="{ 'is-selected': gradingSelection.includes(row.record_id) }"
          >
            <header class="grade-card-head">
              <el-checkbox
                :model-value="gradingSelection.includes(row.record_id)"
                :aria-label="`选择 ${row.student_name} 的作答`"
                @change="toggleGradingSelection(row, $event)"
              />
              <span class="grade-card-student">{{ row.student_name }}</span>
              <el-tag size="small" effect="plain">{{ row.q_type_label }}</el-tag>
              <span class="grade-card-time">{{ row.answered_at }}</span>
            </header>

            <div class="grade-card-stem">{{ row.stem }}</div>

            <div class="grade-card-block">
              <div class="grade-card-label">学生解答</div>
              <template v-if="row.q_type === 'FILL'">
                <div v-for="b in row.blanks" :key="b.key" class="grade-blank-row">
                  <span class="grade-blank-label">{{ b.label }}</span>
                  <span class="grade-blank-user">{{ blankAnswerOf(row, b.key) || '（未填）' }}</span>
                  <span class="grade-blank-ref">参考：{{ b.answer }}</span>
                </div>
              </template>
              <template v-else>
                <div class="grade-essay-user">{{ row.user_answer || '（未作答）' }}</div>
                <div class="grade-blank-ref">参考答案：{{ row.reference_answer }}</div>
              </template>
            </div>

            <div v-if="gradingStatus === 'GRADED'" class="grade-card-result">
              <el-tag size="small" :type="row.is_correct ? 'success' : 'danger'" effect="plain">
                {{ row.score ?? 0 }} 分 · {{ row.is_correct ? '通过' : '未通过' }}
              </el-tag>
              <span class="grade-card-comment">{{ row.comment || '（无评语）' }}</span>
              <span class="grade-card-time">批改于 {{ row.graded_at }}</span>
            </div>

            <div class="grade-action">
              <div class="opt-row">
                <el-input-number
                  v-model="gradingScore[row.record_id]"
                  :min="0"
                  :max="100"
                  :step="10"
                  controls-position="right"
                  aria-label="分数"
                  style="flex: 1; min-width: 0"
                />
                <el-button
                  type="primary"
                  :loading="gradingSavingId === row.record_id"
                  :disabled="gradingSavingId !== null && gradingSavingId !== row.record_id"
                  @click="submitGrade(row)"
                >
                  {{ gradingStatus === 'GRADED' ? '改判' : '批改' }}
                </el-button>
              </div>
              <el-input
                v-model="gradingComment[row.record_id]"
                placeholder="评语（可选，学生可见）"
                maxlength="500"
                aria-label="评语（可选，学生可见）"
              />
            </div>
          </article>
        </div>

        <el-pagination
          v-if="gradingTotal > gradingPageSize"
          class="table-pagination"
          v-model:current-page="gradingPage"
          :page-size="gradingPageSize"
          :total="gradingTotal"
          layout="total, prev, pager, next"
          @current-change="loadGrading"
        />
      </el-card>
    </template>
  </div>
</template>

<script setup>
import { toRef } from 'vue'
import { EditPen, DocumentChecked } from '@element-plus/icons-vue'
import TeacherCoursePicker from './TeacherCoursePicker.vue'
import TeacherContextBar from './TeacherContextBar.vue'
import { useTeacherGrading } from '../../composables/teacher/useTeacherGrading'

const props = defineProps({
  active: { type: Boolean, default: false },
  courses: { type: Array, default: () => [] },
  courseId: { type: [String, Number], default: '' },
  courseName: { type: String, default: '' },
  documents: { type: Array, default: () => [] },
})

const emit = defineEmits(['update:courseId', 'pending-change', 'go-courses'])

const {
  gradingSummary,
  gradingList,
  gradingLoading,
  gradingTotal,
  gradingPage,
  gradingPageSize,
  gradingDocFilter,
  gradingStatus,
  gradingStudentFilter,
  gradingStudentOptions,
  gradingSelection,
  gradingScore,
  gradingComment,
  gradingSavingId,
  gradingBatchScore,
  gradingBatchComment,
  loadGrading,
  onGradingSelection,
  toggleGradingSelection,
  onGradingStatusChange,
  changeDocumentFilter,
  changeStudentFilter,
  submitGrade,
  batchGrade,
  blankAnswerOf,
} = useTeacherGrading({
  courseId: toRef(props, 'courseId'),
  active: toRef(props, 'active'),
  onSummary: (pending) => emit('pending-change', pending),
})

/** 题库「待批改」卡片直达时复位页码（原版 gotoGrading 的行为） */
function resetForDirectEntry() {
  gradingPage.value = 1
}

defineExpose({ resetForDirectEntry })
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
.class-kpi.highlight {
  border-color: rgba(245, 71, 93, .35);
  background: linear-gradient(135deg, rgba(245, 71, 93, .08), rgba(245, 71, 93, .02));
}
.class-kpi.highlight .class-kpi-value { color: #f5475d; }
.grade-blank-row { display: flex; gap: 8px; align-items: baseline; line-height: 1.7; font-size: 12.5px; }
.grade-blank-label { color: var(--text-secondary); flex: 0 0 auto; }
.grade-blank-user { color: var(--text-primary); font-weight: 600; flex: 0 0 auto; }
.grade-blank-ref { color: var(--text-secondary); }
.grade-essay-user { color: var(--text-primary); line-height: 1.6; margin-bottom: 4px; white-space: pre-wrap; }
.opt-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
}
.grade-action {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
}
.grading-cards { display: none; }
.table-pagination {
  margin-top: 12px;
  justify-content: flex-end;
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

/* ===== 移动端 / 窄屏适配 ===== */
@media (max-width: 900px) {
  .chart-title-line { flex-wrap: wrap; }
  .chart-title-line .class-note {
    flex-basis: 100%;
    margin-left: 0;
    line-height: 1.6;
  }
  .class-summary {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
  .class-kpi { padding: 12px 14px; }
  .grading-toolbar { display: flex; flex-wrap: wrap; gap: 10px; }
  .grading-toolbar > .el-radio-group { width: 100%; }
  .grading-toolbar > .el-select,
  .grading-toolbar > .el-input,
  .grading-toolbar > .el-input-number {
    width: calc(50% - 5px) !important;
    min-width: 0;
  }
  .grading-toolbar > .el-button {
    flex: 1 1 100%;
    margin-left: 0 !important;
  }
  .grading-table-wrap { display: none; }
  .grading-cards {
    display: flex;
    flex-direction: column;
    gap: 12px;
  }
  .grade-card {
    border: 1px solid var(--border-light, #ebeef5);
    border-radius: 10px;
    padding: 12px;
    background: var(--bg-card, #fff);
    transition: border-color .18s, box-shadow .18s;
  }
  .grade-card.is-selected {
    border-color: var(--brand-500, #4f6ef7);
    box-shadow: 0 0 0 2px rgba(79, 110, 247, .12);
  }
  .grade-card-head {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 8px;
  }
  .grade-card-student {
    font-weight: 600;
    color: var(--text-primary);
  }
  .grade-card-time {
    margin-left: auto;
    font-size: 12px;
    color: var(--text-secondary);
  }
  .grade-card-stem {
    font-size: 14px;
    font-weight: 600;
    line-height: 1.7;
    margin-bottom: 10px;
    white-space: pre-wrap;
    word-break: break-word;
  }
  .grade-card-block {
    padding: 10px 12px;
    border-radius: 8px;
    background: var(--bg-page, #f5f7fa);
    font-size: 13px;
    line-height: 1.7;
    margin-bottom: 10px;
  }
  .grade-card-label {
    font-size: 12px;
    color: var(--text-secondary);
    margin-bottom: 4px;
  }
  .grade-card-block .grade-blank-row { flex-wrap: wrap; }
  .grade-card-block .grade-blank-ref {
    flex-basis: 100%;
    margin-left: 0;
  }
  .grade-card-block .grade-essay-user { white-space: pre-wrap; word-break: break-word; }
  .grade-card-block .grade-blank-ref { white-space: pre-wrap; word-break: break-word; }
  .grade-card-result {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-bottom: 10px;
    font-size: 12.5px;
  }
  .grade-card-comment { color: var(--text-secondary); }
  .grade-card-result .grade-card-time { margin-left: 0; flex-basis: 100%; }
  .grade-action .opt-row { gap: 10px; }
  .grade-action .el-button { min-width: 76px; min-height: 38px; }
  .grade-action > .el-input { margin-top: 2px; }
  .table-pagination { justify-content: center; flex-wrap: wrap; }
}
</style>
