<template>
  <div class="academic-page">
    <header class="ac-head">
      <div>
        <p class="ac-kicker">教学管理与教务业务</p>
        <h1>教学管理</h1>
      </div>
      <div class="ac-head-right">
        <el-select v-model="courseId" placeholder="选择课程" filterable style="width: 240px" @change="onCourseChange">
          <el-option v-for="c in courses" :key="c.course_id" :label="c.course_name" :value="c.course_id" />
        </el-select>
        <el-button :icon="Refresh" :loading="loading" @click="refreshAll">刷新</el-button>
      </div>
    </header>

    <el-empty v-if="!loading && !courses.length" description="还没有可管理的课程，请先到课程管理中心创建课程">
      <el-button type="primary" @click="$router.push('/teacher')">前往课程管理</el-button>
    </el-empty>

    <template v-else>
      <el-alert
        v-if="overview?.archived"
        type="warning" :closable="false" show-icon class="mb"
        title="课程已归档（只读）：历史数据仍可查看；如需继续操作，请在「学期与归档」中取消归档。"
      />

      <div v-if="overview" class="ac-summary">
        <div class="sum-item"><span>当前学期</span><b>{{ overview.term?.name || '未设置' }}</b></div>
        <div class="sum-item"><span>名单学生</span><b>{{ overview.counts.students }}</b></div>
        <div class="sum-item"><span>班级</span><b>{{ overview.counts.classes }}</b></div>
        <div class="sum-item"><span>分组</span><b>{{ overview.counts.groups }}</b></div>
        <div class="sum-item"><span>章节</span><b>{{ overview.counts.chapters }}</b></div>
        <div class="sum-item"><span>教学资源</span><b>{{ overview.counts.resources }}</b></div>
        <div class="sum-item"><span>考试/测验</span><b>{{ overview.counts.exams }}</b></div>
      </div>

      <el-tabs v-model="activeTab" class="ac-tabs">
        <!-- ==================== 学期与归档 ==================== -->
        <el-tab-pane label="学期与归档" name="terms">
          <div class="cols">
            <section class="card">
              <div class="card-head">
                <h2>学期列表</h2>
                <el-button type="primary" size="small" :icon="Plus" @click="openTermDialog()">新建学期</el-button>
              </div>
              <el-table :data="terms" size="small" empty-text="暂无学期，先新建一个学期">
                <el-table-column prop="name" label="学期" min-width="130" />
                <el-table-column label="起止日期" min-width="150">
                  <template #default="{ row }">{{ row.start_date || '—' }} ~ {{ row.end_date || '—' }}</template>
                </el-table-column>
                <el-table-column label="状态" width="100">
                  <template #default="{ row }">
                    <el-tag v-if="row.is_current" type="success" size="small">当前学期</el-tag>
                    <span v-else class="muted">—</span>
                  </template>
                </el-table-column>
                <el-table-column prop="course_count" label="课程数" width="70" />
                <el-table-column label="操作" width="190">
                  <template #default="{ row }">
                    <el-button link type="primary" :disabled="row.is_current" @click="makeCurrent(row)">设为当前</el-button>
                    <el-button link @click="openTermDialog(row)">编辑</el-button>
                    <el-button link type="danger" @click="removeTerm(row)">删除</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </section>
            <section class="card">
              <div class="card-head"><h2>课程归属与归档</h2></div>
              <el-form label-width="92px" @submit.prevent>
                <el-form-item label="所属学期">
                  <el-select v-model="courseTermId" clearable placeholder="未设置" style="width: 100%">
                    <el-option v-for="t in terms" :key="t.term_id"
                               :label="t.name + (t.is_current ? '（当前学期）' : '')" :value="t.term_id" />
                  </el-select>
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" :disabled="!!overview?.archived" @click="saveCourseTerm">保存学期归属</el-button>
                </el-form-item>
              </el-form>
              <div class="archive-box">
                <div>
                  <b>课程归档</b>
                  <p class="muted">归档后课程进入只读状态：不可发布作业/考试、上传资源或修改章节；历史数据仍可查看。</p>
                </div>
                <el-button v-if="!overview?.archived" type="warning" :icon="Lock" @click="doArchive(true)">归档课程</el-button>
                <el-button v-else type="success" @click="doArchive(false)">取消归档</el-button>
              </div>
            </section>
          </div>
        </el-tab-pane>

        <!-- ==================== 班级与名单 ==================== -->
        <el-tab-pane label="班级与名单" name="classes">
          <section class="card">
            <div class="card-head">
              <h2>班级管理</h2>
              <el-button type="primary" size="small" :icon="Plus" :disabled="!!overview?.archived" @click="openClassDialog()">新建班级</el-button>
            </div>
            <div class="class-tags">
              <div v-for="c in classes" :key="c.class_id" class="class-tag">
                <b>{{ c.name }}</b>
                <span class="muted">{{ c.member_count }} 人</span>
                <el-button link size="small" @click="openClassDialog(c)">编辑</el-button>
                <el-button link size="small" type="danger" @click="removeClass(c)">删除</el-button>
              </div>
              <span v-if="!classes.length" class="muted">暂无班级，可新建班级后把学生分班</span>
            </div>
          </section>

          <section class="card">
            <div class="card-head">
              <h2>学生名单</h2>
              <div class="tools">
                <el-input v-model="rosterKeyword" size="small" clearable placeholder="搜索姓名/学号/用户名" style="width: 180px" :prefix-icon="Search" />
                <el-select v-model="rosterClassFilter" size="small" style="width: 140px">
                  <el-option label="全部班级" value="all" />
                  <el-option label="未分班" value="none" />
                  <el-option v-for="c in classes" :key="c.class_id" :label="c.name" :value="c.class_id" />
                </el-select>
                <el-button size="small" :icon="Download" @click="downloadTemplate">下载模板</el-button>
                <el-button size="small" :icon="Upload" :disabled="!!overview?.archived" @click="rosterInput?.click()">导入名单</el-button>
                <el-button size="small" type="primary" :icon="Download" @click="exportRoster">导出名单</el-button>
                <input ref="rosterInput" type="file" accept=".xlsx,.xlsm" hidden @change="onRosterFile" />
              </div>
            </div>
            <div class="bulk-bar">
              <span class="muted">已选 {{ rosterSelected.length }} 人</span>
              <el-select v-model="assignClassId" size="small" placeholder="选择目标班级" style="width: 160px" :disabled="!!overview?.archived">
                <el-option v-for="c in classes" :key="c.class_id" :label="c.name" :value="c.class_id" />
              </el-select>
              <el-button size="small" type="primary" :disabled="!rosterSelected.length || !assignClassId || !!overview?.archived" @click="assignSelectedToClass">
                分配到班级
              </el-button>
              <span class="muted">（一名学生在一门课内只属于一个班级，重复分配会移动）</span>
            </div>
            <el-table :data="filteredRoster" size="small" max-height="420" row-key="user_id"
                      @selection-change="rows => (rosterSelected = rows)">
              <el-table-column type="selection" width="42" />
              <el-table-column label="学号" min-width="110">
                <template #default="{ row }">{{ row.student_no || '—' }}</template>
              </el-table-column>
              <el-table-column prop="display_name" label="姓名" min-width="110" />
              <el-table-column prop="username" label="用户名" min-width="120" />
              <el-table-column label="班级" min-width="110">
                <template #default="{ row }">
                  <el-tag v-if="row.class_name" size="small">{{ row.class_name }}</el-tag>
                  <span v-else class="muted">未分班</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="100">
                <template #default="{ row }">
                  <el-button v-if="row.class_id" link type="danger" :disabled="!!overview?.archived" @click="removeFromClass(row)">移出班级</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head">
              <h2>学生分组（作业/考试按分组发布）</h2>
              <el-button type="primary" size="small" :icon="Plus" :disabled="!!overview?.archived" @click="openGroupDialog()">新建分组</el-button>
            </div>
            <div class="group-grid">
              <div v-for="g in groups" :key="g.group_id" class="group-card">
                <div class="card-head">
                  <b>{{ g.name }}</b>
                  <span class="muted">{{ g.member_count }} 人</span>
                  <div>
                    <el-button link size="small" @click="openGroupDialog(g)">编辑成员</el-button>
                    <el-button link size="small" type="danger" @click="removeGroup(g)">删除</el-button>
                  </div>
                </div>
                <div class="member-list">
                  <el-tag v-for="m in g.members" :key="m.user_id" size="small" type="info">
                    {{ m.display_name }}{{ m.student_no ? ' · ' + m.student_no : '' }}
                  </el-tag>
                  <span v-if="!g.members?.length" class="muted">暂无成员</span>
                </div>
              </div>
              <span v-if="!groups.length" class="muted">暂无分组</span>
            </div>
          </section>
        </el-tab-pane>

        <!-- ==================== 章节进度 ==================== -->
        <el-tab-pane label="章节进度" name="chapters">
          <section class="card">
            <div class="card-head"><h2>新增章节</h2></div>
            <div class="tools">
              <el-input v-model="newChapter.title" placeholder="章节标题（如：第一章 绪论）" style="width: 260px" />
              <el-date-picker v-model="newChapter.planned_date" type="date" value-format="YYYY-MM-DD"
                              placeholder="计划完成日期" style="width: 170px" />
              <el-button type="primary" :icon="Plus" :disabled="!!overview?.archived" @click="addChapter">添加章节</el-button>
            </div>
          </section>
          <section class="card">
            <div class="card-head"><h2>课程章节与教学进度</h2><span class="muted">共 {{ chapters.length }} 个章节</span></div>
            <el-table :data="chapters" size="small" empty-text="还没有章节">
              <el-table-column label="顺序" width="60">
                <template #default="{ $index }">{{ $index + 1 }}</template>
              </el-table-column>
              <el-table-column label="章节标题" min-width="200">
                <template #default="{ row }">
                  <el-input v-model="row.title" size="small" :disabled="!!overview?.archived" />
                </template>
              </el-table-column>
              <el-table-column label="计划完成" width="160">
                <template #default="{ row }">
                  <el-date-picker v-model="row.planned_date" type="date" value-format="YYYY-MM-DD" size="small"
                                  style="width: 140px" :disabled="!!overview?.archived" />
                </template>
              </el-table-column>
              <el-table-column label="状态" width="140">
                <template #default="{ row }">
                  <el-select v-model="row.status" size="small" :disabled="!!overview?.archived">
                    <el-option label="未开始" value="NOT_STARTED" />
                    <el-option label="进行中" value="IN_PROGRESS" />
                    <el-option label="已完成" value="COMPLETED" />
                  </el-select>
                </template>
              </el-table-column>
              <el-table-column label="进度" width="150">
                <template #default="{ row }">
                  <el-input-number v-model="row.progress" :min="0" :max="100" size="small" controls-position="right"
                                   style="width: 100px" :disabled="!!overview?.archived" />
                </template>
              </el-table-column>
              <el-table-column label="操作" width="200">
                <template #default="{ row, $index }">
                  <el-button link type="primary" :disabled="!!overview?.archived" @click="saveChapter(row)">保存</el-button>
                  <el-button link :disabled="$index === 0 || !!overview?.archived" @click="moveChapter($index, -1)">上移</el-button>
                  <el-button link :disabled="$index === chapters.length - 1 || !!overview?.archived" @click="moveChapter($index, 1)">下移</el-button>
                  <el-button link type="danger" :disabled="!!overview?.archived" @click="removeChapter(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>

        <!-- ==================== 作业与考试 ==================== -->
        <el-tab-pane label="作业与考试" name="tasks">
          <section class="card">
            <div class="card-head">
              <h2>作业（含补交与特殊截止时间）</h2>
              <div class="tools">
                <el-button size="small" type="primary" :icon="Plus" :disabled="!!overview?.archived" @click="openPublish('homework')">布置作业</el-button>
                <el-button size="small" type="warning" :icon="Plus" :disabled="!!overview?.archived" @click="openPublish('exam')">新建考试/测验</el-button>
              </div>
            </div>
            <el-table :data="homeworkTasks" size="small" empty-text="还没有布置作业">
              <el-table-column prop="title" label="作业名称" min-width="160" />
              <el-table-column label="截止时间" width="160">
                <template #default="{ row }">{{ fmtTs(row.due_ts) }}</template>
              </el-table-column>
              <el-table-column label="发布范围" width="120">
                <template #default="{ row }">{{ scopeLabel(row.target_scope) }}</template>
              </el-table-column>
              <el-table-column label="题数" width="60">
                <template #default="{ row }">{{ row.question_count }}</template>
              </el-table-column>
              <el-table-column label="补交" width="130">
                <template #default="{ row }">
                  <el-tag v-if="row.allow_late" type="warning" size="small">允许至 {{ fmtTs(row.late_due_ts || row.due_ts + 7 * 86400) }}</el-tag>
                  <span v-else class="muted">不允许</span>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="250">
                <template #default="{ row }">
                  <el-button link type="primary" :disabled="!!overview?.archived" @click="openLatePolicy(row)">补交设置</el-button>
                  <el-button link type="primary" :disabled="!!overview?.archived" @click="openDeadlines(row)">特殊截止时间</el-button>
                  <router-link class="link-btn" :to="{ name: 'assignment', params: { cid: courseId, tid: row.task_id } }">详情</router-link>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head"><h2>在线考试与限时测验</h2><span class="muted">共 {{ exams.length }} 场</span></div>
            <el-table :data="exams" size="small" empty-text="还没有考试或测验">
              <el-table-column prop="title" label="名称" min-width="150" />
              <el-table-column label="类型" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.kind === 'EXAM' ? 'danger' : 'warning'">{{ row.kind === 'EXAM' ? '考试' : '限时测验' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="开放时间" min-width="220">
                <template #default="{ row }">{{ fmtTs(row.start_ts) }} ~ {{ fmtTs(row.due_ts) }}</template>
              </el-table-column>
              <el-table-column label="限时" width="80">
                <template #default="{ row }">{{ row.duration_min }} 分钟</template>
              </el-table-column>
              <el-table-column label="状态" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="examStateType(row.state)">{{ examStateLabel(row.state) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="交卷/分配" width="100">
                <template #default="{ row }">{{ row.submitted }}/{{ row.assigned }}</template>
              </el-table-column>
              <el-table-column label="平均分" width="80">
                <template #default="{ row }">{{ row.avg_score ?? '—' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="120">
                <template #default="{ row }">
                  <el-button link type="primary" @click="openExamDetail(row)">成绩详情</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head"><h2>学生请假审批</h2><span class="muted">待审批 {{ pendingLeaves.length }} 条</span></div>
            <el-table :data="leaves" size="small" empty-text="暂无请假申请">
              <el-table-column label="学生" min-width="130">
                <template #default="{ row }">{{ row.display_name }}<span class="muted"> {{ row.username }}</span></template>
              </el-table-column>
              <el-table-column prop="task_title" label="作业" min-width="150" />
              <el-table-column prop="reason" label="请假理由" min-width="180" />
              <el-table-column label="期望截止" width="150">
                <template #default="{ row }">{{ row.requested_due_ts ? fmtTs(row.requested_due_ts) : '—' }}</template>
              </el-table-column>
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="leaveTagType(row.status)">{{ leaveLabel(row.status) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="140">
                <template #default="{ row }">
                  <el-button v-if="row.status === 'PENDING'" link type="primary" :disabled="!!overview?.archived" @click="openReview(row)">审批</el-button>
                  <span v-else class="muted">{{ row.review_note || '已处理' }}</span>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>

        <!-- ==================== 组卷与题库导入 ==================== -->
        <el-tab-pane label="组卷与题库导入" name="papers">
          <section class="card">
            <div class="card-head">
              <h2>智能组卷</h2>
              <router-link class="link-btn" :to="{ path: '/teacher', query: { tab: 'questions', course_id: courseId } }">前往题库管理</router-link>
            </div>
            <div class="paper-form">
              <label>题目总数 <el-input-number v-model="paperForm.total" :min="1" :max="100" size="small" /></label>
              <label v-for="t in paperTypes" :key="t.value">{{ t.label }}
                <el-input-number v-model="paperForm.typeCounts[t.value]" :min="0" :max="100" size="small" />
              </label>
              <label>难度下限 <el-input-number v-model="paperForm.difficulty_min" :min="1" :max="5" size="small" /></label>
              <label>难度上限 <el-input-number v-model="paperForm.difficulty_max" :min="1" :max="5" size="small" /></label>
              <el-button type="primary" :loading="paperLoading" :disabled="!!overview?.archived" @click="generatePaper">生成试卷</el-button>
            </div>
            <template v-if="paperResult">
              <el-alert type="info" :closable="false" class="mb"
                        :title="`已选 ${paperResult.stats.selected}/${paperResult.stats.requested} 题，缺口 ${paperResult.stats.shortfall} 题；题型分布：${typeStatText(paperResult.stats.by_type)}`" />
              <el-table :data="paperResult.items" size="small" max-height="300">
                <el-table-column prop="question_id" label="ID" width="70" />
                <el-table-column label="题型" width="90">
                  <template #default="{ row }"><el-tag size="small">{{ row.q_type_label }}</el-tag></template>
                </el-table-column>
                <el-table-column prop="stem" label="题干" min-width="300" show-overflow-tooltip />
                <el-table-column prop="difficulty" label="难度" width="60" />
              </el-table>
              <div class="tools mt">
                <el-button type="primary" :disabled="!paperResult.selected_ids.length || !!overview?.archived"
                           @click="openPublish('homework', paperResult.selected_ids, paperResult.items)">布置为作业</el-button>
                <el-button type="warning" :disabled="!paperResult.selected_ids.length || !!overview?.archived"
                           @click="openPublish('exam', paperResult.selected_ids, paperResult.items)">发布为考试/测验</el-button>
              </div>
            </template>
          </section>

          <section class="card">
            <div class="card-head"><h2>题库 Excel 批量导入</h2></div>
            <div class="tools">
              <el-button size="small" :icon="Download" @click="downloadQuestionTemplate">下载导入模板</el-button>
              <el-checkbox v-model="questionImportActivate">导入后直接启用（不勾选则进入暂存区）</el-checkbox>
              <el-button size="small" type="primary" :icon="Upload" :disabled="!!overview?.archived" @click="questionInput?.click()">选择 Excel 导入</el-button>
              <input ref="questionInput" type="file" accept=".xlsx,.xlsm" hidden @change="onQuestionFile" />
            </div>
            <p class="muted">模板列：题型 / 题干 / 选项A-F / 答案 / 解析 / 难度 / 知识点ID；相同题干会自动去重跳过。</p>
            <el-alert v-if="questionImportResult" type="success" :closable="false" class="mb"
                      :title="`共 ${questionImportResult.total} 行：成功导入 ${questionImportResult.imported} 题，跳过 ${questionImportResult.skipped.length} 行`" />
            <el-table v-if="questionImportResult?.skipped?.length" :data="questionImportResult.skipped" size="small" max-height="200">
              <el-table-column prop="row" label="行号" width="70" />
              <el-table-column prop="reason" label="跳过原因" />
            </el-table>
          </section>
        </el-tab-pane>

        <!-- ==================== 教学资源 ==================== -->
        <el-tab-pane label="教学资源" name="resources">
          <div class="cols">
            <section class="card">
              <div class="card-head"><h2>上传文件资源</h2></div>
              <el-form label-width="76px" size="small">
                <el-form-item label="所属章节">
                  <el-select v-model="resourceUpload.chapter_id" clearable placeholder="不关联章节" style="width: 100%">
                    <el-option v-for="c in chapters" :key="c.chapter_id" :label="c.title" :value="c.chapter_id" />
                  </el-select>
                </el-form-item>
                <el-form-item label="分类">
                  <el-select v-model="resourceUpload.category" style="width: 100%">
                    <el-option v-for="c in resourceCategories" :key="c" :label="c" :value="c" />
                  </el-select>
                </el-form-item>
                <el-form-item label="标题">
                  <el-input v-model="resourceUpload.title" placeholder="留空则使用文件名" />
                </el-form-item>
                <el-form-item label="文件">
                  <input ref="resourceInput" type="file" @change="onResourceFile" />
                </el-form-item>
                <el-form-item>
                  <el-button type="primary" :disabled="!resourceUpload.file || !!overview?.archived" :loading="resourceUploading"
                             @click="submitResourceUpload">上传资源</el-button>
                </el-form-item>
              </el-form>
            </section>
            <section class="card">
              <div class="card-head"><h2>添加外部链接</h2></div>
              <el-form label-width="76px" size="small">
                <el-form-item label="所属章节">
                  <el-select v-model="resourceLink.chapter_id" clearable placeholder="不关联章节" style="width: 100%">
                    <el-option v-for="c in chapters" :key="c.chapter_id" :label="c.title" :value="c.chapter_id" />
                  </el-select>
                </el-form-item>
                <el-form-item label="标题"><el-input v-model="resourceLink.title" /></el-form-item>
                <el-form-item label="链接"><el-input v-model="resourceLink.url" placeholder="https://..." /></el-form-item>
                <el-form-item label="说明"><el-input v-model="resourceLink.description" /></el-form-item>
                <el-form-item>
                  <el-button type="primary" :disabled="!!overview?.archived" @click="submitResourceLink">添加链接</el-button>
                </el-form-item>
              </el-form>
            </section>
          </div>
          <section class="card">
            <div class="card-head"><h2>教学资源列表</h2><span class="muted">共 {{ resources.length }} 项</span></div>
            <el-table :data="resources" size="small" empty-text="还没有教学资源">
              <el-table-column prop="title" label="标题" min-width="160" />
              <el-table-column label="类型" width="80">
                <template #default="{ row }"><el-tag size="small" :type="row.kind === 'LINK' ? 'success' : ''">{{ row.kind === 'LINK' ? '链接' : '文件' }}</el-tag></template>
              </el-table-column>
              <el-table-column prop="category" label="分类" width="90" />
              <el-table-column label="章节" min-width="130">
                <template #default="{ row }">{{ row.chapter_title || '—' }}</template>
              </el-table-column>
              <el-table-column label="大小" width="90">
                <template #default="{ row }">{{ row.kind === 'FILE' ? fmtSize(row.file_size) : '—' }}</template>
              </el-table-column>
              <el-table-column prop="uploader_name" label="上传人" width="100" />
              <el-table-column label="操作" width="160">
                <template #default="{ row }">
                  <el-button v-if="row.kind === 'FILE'" link type="primary" @click="downloadResource(row)">下载</el-button>
                  <el-button v-else link type="primary" @click="openResourceLink(row)">打开</el-button>
                  <el-button link type="danger" :disabled="!!overview?.archived" @click="removeResource(row)">删除</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>

        <!-- ==================== 课堂签到与互动 ==================== -->
        <el-tab-pane label="课堂签到与互动" name="classroom">
          <section class="card">
            <div class="card-head"><h2>课堂签到</h2></div>
            <div class="tools">
              <el-input v-model="attendanceForm.title" placeholder="签到标题（如：第 3 次课签到）" style="width: 240px" />
              <span>时长</span>
              <el-input-number v-model="attendanceForm.duration_min" :min="1" :max="180" size="small" />
              <span>分钟</span>
              <el-button type="primary" :disabled="!!overview?.archived" @click="createAttendance">发起签到</el-button>
            </div>
            <el-alert v-if="activeAttendance" type="success" :closable="false" class="mb"
                      :title="`签到已发起：签到码 ${activeAttendance.code}（${fmtTs(activeAttendance.start_ts)} ~ ${fmtTs(activeAttendance.end_ts)}）`" />
            <el-table :data="attendance" size="small" empty-text="还没有签到记录">
              <el-table-column prop="title" label="标题" min-width="150" />
              <el-table-column prop="code" label="签到码" width="90" />
              <el-table-column label="开始时间" width="160">
                <template #default="{ row }">{{ fmtTs(row.start_ts) }}</template>
              </el-table-column>
              <el-table-column label="已签/名单" width="100">
                <template #default="{ row }">{{ row.signed_count }}/{{ row.roster_count }}</template>
              </el-table-column>
              <el-table-column label="状态" width="90">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.state === 'active' ? 'success' : 'info'">{{ attendanceStateLabel(row.state) }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="150">
                <template #default="{ row }">
                  <el-button link type="primary" @click="openAttendanceDetail(row)">查看名单</el-button>
                  <el-button v-if="row.state === 'active'" link type="warning" @click="closeAttendance(row)">结束</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>

          <section class="card">
            <div class="card-head"><h2>课堂互动（投票 / 简答）</h2></div>
            <div class="tools">
              <el-select v-model="interactionForm.kind" size="small" style="width: 110px">
                <el-option label="投票" value="POLL" />
                <el-option label="简答" value="SHORT" />
              </el-select>
              <el-input v-model="interactionForm.title" placeholder="互动题目" style="width: 260px" />
              <el-input v-if="interactionForm.kind === 'POLL'" v-model="interactionForm.optionsText"
                        type="textarea" :rows="2" placeholder="投票选项，每行一个（至少 2 个）" style="width: 300px" />
              <el-button type="primary" :disabled="!!overview?.archived" @click="createInteraction">发起互动</el-button>
            </div>
            <el-table :data="interactions" size="small" empty-text="还没有课堂互动">
              <el-table-column label="类型" width="80">
                <template #default="{ row }"><el-tag size="small" :type="row.kind === 'POLL' ? 'success' : 'info'">{{ row.kind === 'POLL' ? '投票' : '简答' }}</el-tag></template>
              </el-table-column>
              <el-table-column prop="title" label="题目" min-width="200" />
              <el-table-column prop="response_count" label="参与" width="70" />
              <el-table-column label="状态" width="80">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.closed ? 'info' : 'success'">{{ row.closed ? '已结束' : '进行中' }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="操作" width="150">
                <template #default="{ row }">
                  <el-button link type="primary" @click="openInteractionResults(row)">查看结果</el-button>
                  <el-button v-if="!row.closed" link type="warning" @click="closeInteraction(row)">结束</el-button>
                </template>
              </el-table-column>
            </el-table>
          </section>
        </el-tab-pane>
      </el-tabs>
    </template>

    <!-- ============ 对话框：学期 ============ -->
    <el-dialog v-model="termDialog.visible" :title="termDialog.editing ? '编辑学期' : '新建学期'" width="420px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="termDialog.form.name" placeholder="如：2026-2027 学年第一学期" /></el-form-item>
        <el-form-item label="开始日期"><el-date-picker v-model="termDialog.form.start_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" /></el-form-item>
        <el-form-item label="结束日期"><el-date-picker v-model="termDialog.form.end_date" type="date" value-format="YYYY-MM-DD" style="width: 100%" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="termDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="saveTerm">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：班级 ============ -->
    <el-dialog v-model="classDialog.visible" :title="classDialog.editing ? '编辑班级' : '新建班级'" width="420px">
      <el-form label-width="70px">
        <el-form-item label="班级名称"><el-input v-model="classDialog.form.name" placeholder="如：计科 2026-1 班" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="classDialog.form.description" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="classDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="saveClass">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：分组 ============ -->
    <el-dialog v-model="groupDialog.visible" :title="groupDialog.editing ? '编辑分组' : '新建分组'" width="520px">
      <el-form label-width="70px">
        <el-form-item label="分组名称"><el-input v-model="groupDialog.form.name" placeholder="如：基础强化组" /></el-form-item>
        <el-form-item label="成员">
          <el-select v-model="groupDialog.form.user_ids" multiple filterable placeholder="选择学生" style="width: 100%">
            <el-option v-for="s in rosterAll" :key="s.user_id" :label="studentLabel(s)" :value="s.user_id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="groupDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="saveGroup">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：导入结果 ============ -->
    <el-dialog v-model="importDialog.visible" title="名单导入结果" width="620px">
      <template v-if="importDialog.result">
        <el-alert type="success" :closable="false" class="mb"
                  :title="`共处理 ${importDialog.result.total} 行：成功 ${importDialog.result.added} 人，新创建账号 ${importDialog.result.created_users} 个，跳过 ${importDialog.result.skipped.length} 行`" />
        <template v-if="importDialog.result.initial_accounts?.length">
          <h4>新创建账号（初始密码仅显示一次，首次登录需修改密码）</h4>
          <el-table :data="importDialog.result.initial_accounts" size="small" max-height="200">
            <el-table-column prop="student_no" label="学号" width="110" />
            <el-table-column prop="display_name" label="姓名" width="100" />
            <el-table-column prop="username" label="用户名" />
            <el-table-column prop="password" label="初始密码" />
          </el-table>
        </template>
        <template v-if="importDialog.result.skipped?.length">
          <h4>跳过明细</h4>
          <el-table :data="importDialog.result.skipped" size="small" max-height="200">
            <el-table-column prop="row" label="行号" width="70" />
            <el-table-column prop="reason" label="原因" />
          </el-table>
        </template>
      </template>
      <template #footer><el-button type="primary" @click="importDialog.visible = false">知道了</el-button></template>
    </el-dialog>

    <!-- ============ 对话框：布置作业 / 考试 ============ -->
    <el-dialog v-model="publishDialog.visible" :title="publishDialog.mode === 'exam' ? '新建考试 / 限时测验' : '布置作业'" width="620px">
      <el-form label-width="92px" size="small">
        <el-form-item label="名称"><el-input v-model="publishDialog.form.title" maxlength="80" /></el-form-item>
        <template v-if="publishDialog.mode === 'exam'">
          <el-form-item label="类型">
            <el-radio-group v-model="publishDialog.form.kind">
              <el-radio-button value="EXAM">考试</el-radio-button>
              <el-radio-button value="QUIZ">限时测验</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="开放时间">
            <el-date-picker v-model="publishDialog.form.start" type="datetime" value-format="x" placeholder="开始时间" style="width: 190px" />
            <span style="margin: 0 6px">~</span>
            <el-date-picker v-model="publishDialog.form.due" type="datetime" value-format="x" placeholder="结束时间" style="width: 190px" />
          </el-form-item>
          <el-form-item label="限时（分钟）">
            <el-input-number v-model="publishDialog.form.duration_min" :min="1" :max="600" /> <span class="muted">（从学生开始作答起计时）</span>
          </el-form-item>
        </template>
        <template v-else>
          <el-form-item label="截止时间">
            <el-date-picker v-model="publishDialog.form.due" type="datetime" value-format="x" placeholder="截止时间" style="width: 190px" />
          </el-form-item>
          <el-form-item label="允许补交">
            <el-switch v-model="publishDialog.form.allow_late" />
            <el-date-picker v-if="publishDialog.form.allow_late" v-model="publishDialog.form.late_due" type="datetime"
                            value-format="x" placeholder="补交最晚截止（留空=截止后7天）" style="width: 240px; margin-left: 10px" />
          </el-form-item>
        </template>
        <el-form-item label="发布范围">
          <el-select v-model="publishDialog.form.target_scope" style="width: 130px">
            <el-option label="全体学生" value="ALL" />
            <el-option label="按班级" value="CLASS" />
            <el-option label="按分组" value="GROUP" />
            <el-option label="指定学生" value="STUDENTS" />
          </el-select>
          <el-select v-if="publishDialog.form.target_scope !== 'ALL'" v-model="publishDialog.form.target_ids" multiple filterable
                     placeholder="选择发布对象" style="flex: 1; margin-left: 8px">
            <el-option v-for="o in publishTargetOptions" :key="o.value" :label="o.label" :value="o.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="选择题目">
          <el-select v-model="publishDialog.form.question_ids" multiple filterable collapse-tags collapse-tags-tooltip
                     placeholder="从题库选择题目（或先在组卷页生成）" style="width: 100%">
            <el-option v-for="q in publishDialog.questionOptions" :key="q.question_id"
                       :label="`#${q.question_id} [${q.q_type_label || q.q_type}] ${q.stem}`" :value="q.question_id" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="publishDialog.visible = false">取消</el-button>
        <el-button type="primary" :loading="publishDialog.saving" @click="submitPublish">发布</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：补交设置 ============ -->
    <el-dialog v-model="lateDialog.visible" :title="`补交设置 · ${lateDialog.task?.title || ''}`" width="460px">
      <el-form label-width="100px" size="small">
        <el-form-item label="允许补交"><el-switch v-model="lateDialog.allow_late" /></el-form-item>
        <el-form-item label="补交最晚截止">
          <el-date-picker v-model="lateDialog.late_due" type="datetime" value-format="x"
                          placeholder="留空=作业截止后 7 天" style="width: 100%" :disabled="!lateDialog.allow_late" />
        </el-form-item>
        <p class="muted">开启后，学生在截止时间之后、补交最晚截止时间之前仍可提交，提交记录会标记为「补交」。</p>
      </el-form>
      <template #footer>
        <el-button @click="lateDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="saveLatePolicy">保存</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：特殊截止时间 ============ -->
    <el-dialog v-model="deadlineDialog.visible" :title="`特殊截止时间 · ${deadlineDialog.task?.title || ''}`" width="620px">
      <el-alert type="info" :closable="false" class="mb" title="为个别学生单独设置截止时间（优先级高于作业统一截止时间；留空保存即恢复默认）。" />
      <el-table :data="deadlineDialog.students" size="small" max-height="360">
        <el-table-column label="学生" min-width="140">
          <template #default="{ row }">{{ row.display_name }}<span class="muted"> {{ row.username }}</span></template>
        </el-table-column>
        <el-table-column label="当前特殊截止" width="150">
          <template #default="{ row }">{{ row.due_ts ? fmtTs(row.due_ts) : '未设置' }}</template>
        </el-table-column>
        <el-table-column label="新截止时间" width="220">
          <template #default="{ row }">
            <el-date-picker v-model="deadlineEdits[row.user_id]" type="datetime" value-format="x" size="small"
                            placeholder="选择时间" style="width: 190px" />
          </template>
        </el-table-column>
        <el-table-column label="操作" width="80">
          <template #default="{ row }">
            <el-button link type="primary" @click="saveStudentDeadline(row)">保存</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- ============ 对话框：请假审批 ============ -->
    <el-dialog v-model="reviewDialog.visible" title="审批请假申请" width="480px">
      <template v-if="reviewDialog.leave">
        <p><b>{{ reviewDialog.leave.display_name }}</b> 申请作业「{{ reviewDialog.leave.task_title }}」请假：</p>
        <p class="muted">理由：{{ reviewDialog.leave.reason }}</p>
        <el-form label-width="110px" size="small">
          <el-form-item label="批准后截止时间">
            <el-date-picker v-model="reviewDialog.due" type="datetime" value-format="x"
                            placeholder="留空=当前截止后 3 天" style="width: 100%" />
          </el-form-item>
          <el-form-item label="审批备注"><el-input v-model="reviewDialog.note" /></el-form-item>
        </el-form>
      </template>
      <template #footer>
        <el-button @click="reviewDialog.visible = false">取消</el-button>
        <el-button type="danger" @click="submitReview(false)">拒绝</el-button>
        <el-button type="primary" @click="submitReview(true)">批准并设置截止时间</el-button>
      </template>
    </el-dialog>

    <!-- ============ 对话框：考试详情 ============ -->
    <el-dialog v-model="examDetailDialog.visible" :title="`考试详情 · ${examDetailDialog.data?.task?.title || ''}`" width="760px">
      <template v-if="examDetailDialog.data">
        <div class="ac-summary small">
          <div class="sum-item"><span>分配</span><b>{{ examDetailDialog.data.stats.assigned }}</b></div>
          <div class="sum-item"><span>已交卷</span><b>{{ examDetailDialog.data.stats.submitted }}</b></div>
          <div class="sum-item"><span>作答中</span><b>{{ examDetailDialog.data.stats.in_progress }}</b></div>
          <div class="sum-item"><span>未开始</span><b>{{ examDetailDialog.data.stats.not_started }}</b></div>
          <div class="sum-item"><span>平均分</span><b>{{ examDetailDialog.data.stats.avg_score ?? '—' }}</b></div>
        </div>
        <el-table :data="examDetailDialog.data.students" size="small" max-height="260">
          <el-table-column label="学生" min-width="140">
            <template #default="{ row }">{{ row.display_name || row.username }}<span class="muted"> {{ row.username }}</span></template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag size="small" :type="attemptTagType(row.attempt_status)">{{ attemptLabel(row.attempt_status) }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="answered" label="已答" width="60" />
          <el-table-column label="得分" width="70">
            <template #default="{ row }">{{ row.score ?? '—' }}</template>
          </el-table-column>
          <el-table-column label="开始/交卷" min-width="200">
            <template #default="{ row }">
              <span v-if="row.started_at">{{ fmtTs(row.started_at) }}</span>
              <span v-if="row.submitted_at"> ~ {{ fmtTs(row.submitted_at) }}</span>
              <span v-if="!row.started_at" class="muted">未作答</span>
            </template>
          </el-table-column>
        </el-table>
        <h4>试卷题目（{{ examDetailDialog.data.questions.length }} 题）</h4>
        <el-table :data="examDetailDialog.data.questions" size="small" max-height="200">
          <el-table-column prop="question_id" label="ID" width="60" />
          <el-table-column label="题型" width="80">
            <template #default="{ row }">{{ qTypeLabel(row.q_type) }}</template>
          </el-table-column>
          <el-table-column prop="stem" label="题干" show-overflow-tooltip />
        </el-table>
      </template>
    </el-dialog>

    <!-- ============ 对话框：签到名单 ============ -->
    <el-dialog v-model="attendanceDetailDialog.visible" :title="`签到名单 · ${attendanceDetailDialog.data?.session?.title || ''}`" width="680px">
      <template v-if="attendanceDetailDialog.data">
        <p class="muted">签到码：<b>{{ attendanceDetailDialog.data.session.code }}</b> · 已签 {{ signedCount(attendanceDetailDialog.data) }}/{{ attendanceDetailDialog.data.roster_count }}</p>
        <el-table :data="attendanceDetailDialog.data.students" size="small" max-height="360">
          <el-table-column label="学生" min-width="140">
            <template #default="{ row }">{{ row.display_name }}<span class="muted"> {{ row.username }}</span></template>
          </el-table-column>
          <el-table-column prop="student_no" label="学号" width="110" />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.status" size="small" :type="attendTagType(row.status)">{{ attendLabel(row.status) }}</el-tag>
              <span v-else class="muted">未签到</span>
            </template>
          </el-table-column>
          <el-table-column label="签到时间" width="150">
            <template #default="{ row }">{{ row.signed_at ? fmtTs(row.signed_at) : '—' }}</template>
          </el-table-column>
          <el-table-column label="教师标记" width="220">
            <template #default="{ row }">
              <el-button link type="primary" size="small" :disabled="!!overview?.archived" @click="markStudent(row, 'PRESENT')">补签</el-button>
              <el-button link size="small" :disabled="!!overview?.archived" @click="markStudent(row, 'LEAVE')">请假</el-button>
              <el-button link type="danger" size="small" :disabled="!!overview?.archived" @click="markStudent(row, 'ABSENT')">缺勤</el-button>
            </template>
          </el-table-column>
        </el-table>
      </template>
    </el-dialog>

    <!-- ============ 对话框：互动结果 ============ -->
    <el-dialog v-model="interactionDialog.visible" :title="`互动结果 · ${interactionDialog.data?.interaction?.title || ''}`" width="560px">
      <template v-if="interactionDialog.data">
        <template v-if="interactionDialog.data.interaction.kind === 'POLL'">
          <div v-for="s in interactionDialog.data.stats" :key="s.option" class="poll-row">
            <span class="poll-opt">{{ s.option }}</span>
            <el-progress :percentage="s.percent" :stroke-width="14" style="flex: 1" />
            <span class="poll-count">{{ s.count }} 票</span>
          </div>
          <p class="muted">共 {{ interactionDialog.data.total }} 人参与</p>
        </template>
        <el-table v-else :data="interactionDialog.data.responses" size="small" max-height="300">
          <el-table-column label="学生" width="140">
            <template #default="{ row }">{{ row.display_name }}<span class="muted"> {{ row.username }}</span></template>
          </el-table-column>
          <el-table-column prop="answer" label="回答" />
        </el-table>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Download, Lock, Plus, Refresh, Search, Upload } from '@element-plus/icons-vue'
import { api } from '../api'

const loading = ref(false)
const courses = ref([])
const courseId = ref(null)
const activeTab = ref('terms')
const overview = ref(null)

const terms = ref([])
const courseTermId = ref(null)
const classes = ref([])
const rosterAll = ref([])
const rosterKeyword = ref('')
const rosterClassFilter = ref('all')
const rosterSelected = ref([])
const assignClassId = ref(null)
const rosterInput = ref(null)
const groups = ref([])
const chapters = ref([])
const newChapter = ref({ title: '', planned_date: '' })
const tasks = ref([])
const leaves = ref([])
const exams = ref([])
const resources = ref([])
const attendance = ref([])
const interactions = ref([])
const activeAttendance = ref(null)
const questionInput = ref(null)
const questionImportActivate = ref(true)
const questionImportResult = ref(null)
const resourceInput = ref(null)
const resourceUploading = ref(false)

const homeworkTasks = computed(() => tasks.value.filter(t => (t.kind || 'HOMEWORK') === 'HOMEWORK'))
const pendingLeaves = computed(() => leaves.value.filter(l => l.status === 'PENDING'))
const filteredRoster = computed(() => {
  const kw = rosterKeyword.value.trim().toLowerCase()
  return rosterAll.value.filter(s => {
    if (rosterClassFilter.value === 'none' && s.class_id) return false
    if (rosterClassFilter.value !== 'all' && rosterClassFilter.value !== 'none' && s.class_id !== rosterClassFilter.value) return false
    if (!kw) return true
    return [s.display_name, s.username, s.student_no].some(v => (v || '').toLowerCase().includes(kw))
  })
})

/* ---------- 通用 ---------- */
const fmtTs = (ts) => {
  if (!ts) return '—'
  const d = new Date(Number(ts) * 1000)
  const pad = n => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
const toTs = (ms) => (ms ? Math.floor(Number(ms) / 1000) : null)
const fmtSize = (n) => {
  if (!n) return '0 B'
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}
const studentLabel = (s) => `${s.display_name || s.username}${s.student_no ? ' · ' + s.student_no : ''}`
const scopeLabel = (scope) => ({ ALL: '全体学生', CLASS: '按班级', GROUP: '按分组', STUDENTS: '指定学生' }[scope] || '全体学生')
const examStateLabel = (s) => ({ upcoming: '未开始', ongoing: '进行中', ended: '已结束' }[s] || s)
const examStateType = (s) => ({ upcoming: 'info', ongoing: 'success', ended: 'info' }[s] || 'info')
const leaveLabel = (s) => ({ PENDING: '待审批', APPROVED: '已批准', REJECTED: '已拒绝' }[s] || s)
const leaveTagType = (s) => ({ PENDING: 'warning', APPROVED: 'success', REJECTED: 'danger' }[s] || 'info')
const attendanceStateLabel = (s) => ({ active: '进行中', closed: '已结束', ended: '已过期' }[s] || s)
const attendLabel = (s) => ({ PRESENT: '已签到', LATE: '迟到', LEAVE: '请假', ABSENT: '缺勤' }[s] || s)
const attendTagType = (s) => ({ PRESENT: 'success', LATE: 'warning', LEAVE: 'info', ABSENT: 'danger' }[s] || 'info')
const attemptLabel = (s) => ({ IN_PROGRESS: '作答中', SUBMITTED: '已交卷', TIMEOUT: '超时交卷' }[s] || '未开始')
const attemptTagType = (s) => ({ IN_PROGRESS: 'warning', SUBMITTED: 'success', TIMEOUT: 'info' }[s] || 'info')
const qTypeLabel = (t) => ({ SINGLE: '单选题', MULTI: '多选题', JUDGE: '判断题', FILL: '填空题', ESSAY: '解答题' }[t] || t)
const typeStatText = (byType) => Object.entries(byType || {}).map(([k, v]) => `${qTypeLabel(k)} ${v}`).join('，') || '—'
const signedCount = (data) => (data?.students || []).filter(s => ['PRESENT', 'LATE'].includes(s.status)).length

async function blobToDownload(promise, filename) {
  try {
    const blob = await promise
    if (blob?.type?.includes('application/json')) {
      const text = await blob.text()
      let message = '下载失败'
      try { const body = JSON.parse(text); if (body?.message) message = body.message } catch { /* ignore */ }
      throw new Error(message)
    }
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  } catch (e) {
    ElMessage.error(e?.message || '下载失败')
  }
}

/* ---------- 加载 ---------- */
async function loadCourses() {
  try {
    const data = await api.getMyCourses({ status: 'approved', page_size: 100 })
    courses.value = data.items || []
    if (!courseId.value && courses.value.length) {
      courseId.value = courses.value[0].course_id
    }
  } catch (e) {
    ElMessage.error(e?.message || '加载课程列表失败')
  }
}

async function refreshAll() {
  if (!courseId.value) return
  loading.value = true
  try {
    const cid = courseId.value
    const [ov, tm, cl, gr, rl, ch, tk, lv, ex, rs, at, it] = await Promise.all([
      api.academicOverview(cid),
      api.listTerms(),
      api.listClasses(cid),
      api.listGroups(cid),
      api.getRoster(cid),
      api.listChapters(cid),
      api.studyTasks(cid),
      api.listLeaves(cid),
      api.listExams(cid),
      api.listResources(cid),
      api.listAttendance(cid),
      api.listInteractions(cid),
    ])
    overview.value = ov
    terms.value = tm.terms || []
    courseTermId.value = ov.course?.term_id || null
    classes.value = cl.classes || []
    groups.value = gr.groups || []
    rosterAll.value = rl.students || []
    chapters.value = (ch.chapters || []).map(c => ({ ...c }))
    tasks.value = Array.isArray(tk) ? tk : []
    leaves.value = lv.leaves || []
    exams.value = ex.exams || []
    resources.value = rs.resources || []
    attendance.value = at.sessions || []
    interactions.value = it.interactions || []
  } catch (e) {
    ElMessage.error(e?.message || '加载教学管理数据失败')
  } finally {
    loading.value = false
  }
}

watch(courseId, (val) => {
  if (val) {
    activeAttendance.value = null
    questionImportResult.value = null
    paperResult.value = null
    refreshAll()
  }
})

/* ---------- 学期与归档 ---------- */
const termDialog = reactive({ visible: false, editing: null, form: { name: '', start_date: '', end_date: '' } })
function openTermDialog(term) {
  termDialog.editing = term || null
  termDialog.form = term
    ? { name: term.name, start_date: term.start_date, end_date: term.end_date }
    : { name: '', start_date: '', end_date: '' }
  termDialog.visible = true
}
async function saveTerm() {
  try {
    if (termDialog.editing) await api.updateTerm(termDialog.editing.term_id, termDialog.form)
    else await api.createTerm(termDialog.form)
    termDialog.visible = false
    ElMessage.success('学期已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}
async function makeCurrent(term) {
  try { await api.setCurrentTerm(term.term_id); ElMessage.success('已设为当前学期'); await refreshAll() }
  catch (e) { ElMessage.error(e?.message || '操作失败') }
}
async function removeTerm(term) {
  try {
    await ElMessageBox.confirm(`确定删除学期「${term.name}」吗？`, '删除学期', { type: 'warning' })
    await api.deleteTerm(term.term_id)
    ElMessage.success('已删除')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '删除失败') }
}
async function saveCourseTerm() {
  try {
    await api.setCourseTerm(courseId.value, courseTermId.value || null)
    ElMessage.success('课程学期归属已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}
async function doArchive(archive) {
  try {
    const tip = archive ? '归档后课程进入只读状态，确定归档吗？' : '确定取消归档并恢复可编辑状态吗？'
    await ElMessageBox.confirm(tip, archive ? '归档课程' : '取消归档', { type: 'warning' })
    if (archive) await api.archiveCourse(courseId.value)
    else await api.unarchiveCourse(courseId.value)
    ElMessage.success(archive ? '课程已归档' : '已取消归档')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '操作失败') }
}

/* ---------- 班级 / 名单 / 分组 ---------- */
const classDialog = reactive({ visible: false, editing: null, form: { name: '', description: '' } })
function openClassDialog(item) {
  classDialog.editing = item || null
  classDialog.form = item ? { name: item.name, description: item.description || '' } : { name: '', description: '' }
  classDialog.visible = true
}
async function saveClass() {
  try {
    if (classDialog.editing) await api.updateClass(classDialog.editing.class_id, classDialog.form)
    else await api.createClass(courseId.value, classDialog.form)
    classDialog.visible = false
    ElMessage.success('班级已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}
async function removeClass(item) {
  try {
    await ElMessageBox.confirm(`删除班级「${item.name}」后，班内学生将变为未分班，确定吗？`, '删除班级', { type: 'warning' })
    await api.deleteClass(item.class_id)
    ElMessage.success('已删除')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '删除失败') }
}
async function assignSelectedToClass() {
  try {
    const res = await api.assignClassMembers(assignClassId.value, rosterSelected.value.map(s => s.user_id))
    ElMessage.success(`已分配 ${res.assigned} 名学生`)
    rosterSelected.value = []
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '分配失败') }
}
async function removeFromClass(row) {
  try {
    await api.removeClassMember(row.class_id, row.user_id)
    ElMessage.success('已移出班级')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '操作失败') }
}
const importDialog = reactive({ visible: false, result: null })
function downloadTemplate() {
  blobToDownload(api.rosterTemplate(courseId.value), '学生名单导入模板.xlsx')
}
function exportRoster() {
  blobToDownload(api.exportRoster(courseId.value), '课程学生名单.xlsx')
}
async function onRosterFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  try {
    const fd = new FormData()
    fd.append('file', file)
    const res = await api.importRoster(courseId.value, fd)
    importDialog.result = res
    importDialog.visible = true
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '导入失败') }
}

const groupDialog = reactive({ visible: false, editing: null, form: { name: '', user_ids: [] } })
function openGroupDialog(group) {
  groupDialog.editing = group || null
  groupDialog.form = group
    ? { name: group.name, user_ids: (group.members || []).map(m => m.user_id) }
    : { name: '', user_ids: [] }
  groupDialog.visible = true
}
async function saveGroup() {
  try {
    const ids = groupDialog.form.user_ids || []
    if (groupDialog.editing) {
      await api.renameGroup(groupDialog.editing.group_id, groupDialog.form.name)
      await api.setGroupMembers(groupDialog.editing.group_id, ids)
    } else {
      await api.createGroup(courseId.value, { name: groupDialog.form.name, user_ids: ids })
    }
    groupDialog.visible = false
    ElMessage.success('分组已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}
async function removeGroup(group) {
  try {
    await ElMessageBox.confirm(`确定删除分组「${group.name}」吗？`, '删除分组', { type: 'warning' })
    await api.deleteGroup(group.group_id)
    ElMessage.success('已删除')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '删除失败') }
}

/* ---------- 章节进度 ---------- */
async function addChapter() {
  try {
    if (!newChapter.value.title.trim()) { ElMessage.warning('请填写章节标题'); return }
    await api.createChapter(courseId.value, { title: newChapter.value.title.trim(), planned_date: newChapter.value.planned_date || null })
    newChapter.value = { title: '', planned_date: '' }
    ElMessage.success('章节已添加')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '添加失败') }
}
async function saveChapter(row) {
  try {
    await api.updateChapter(row.chapter_id, {
      title: row.title, planned_date: row.planned_date || null,
      status: row.status, progress: row.progress,
    })
    ElMessage.success('章节已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}
async function removeChapter(row) {
  try {
    await ElMessageBox.confirm(`确定删除章节「${row.title}」吗？`, '删除章节', { type: 'warning' })
    await api.deleteChapter(row.chapter_id)
    ElMessage.success('已删除')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '删除失败') }
}
async function moveChapter(index, delta) {
  const ids = chapters.value.map(c => c.chapter_id)
  const target = index + delta
  if (target < 0 || target >= ids.length) return
  ;[ids[index], ids[target]] = [ids[target], ids[index]]
  try {
    await api.reorderChapters(courseId.value, ids)
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '排序失败') }
}

/* ---------- 发布作业 / 考试 ---------- */
const publishDialog = reactive({
  visible: false, mode: 'homework', saving: false,
  form: {
    title: '', kind: 'EXAM', start: null, due: null, duration_min: 30,
    allow_late: false, late_due: null, target_scope: 'ALL', target_ids: [], question_ids: [],
  },
  questionOptions: [],
})
const publishTargetOptions = computed(() => {
  const scope = publishDialog.form.target_scope
  if (scope === 'CLASS') return classes.value.map(c => ({ value: c.class_id, label: `${c.name}（${c.member_count} 人）` }))
  if (scope === 'GROUP') return groups.value.map(g => ({ value: g.group_id, label: `${g.name}（${g.member_count} 人）` }))
  if (scope === 'STUDENTS') return rosterAll.value.map(s => ({ value: s.user_id, label: studentLabel(s) }))
  return []
})
watch(() => publishDialog.form.target_scope, () => { publishDialog.form.target_ids = [] })

async function openPublish(mode, presetIds = [], presetItems = []) {
  publishDialog.mode = mode
  const now = Date.now()
  publishDialog.form = {
    title: '', kind: 'EXAM',
    start: (Math.floor(now / 1000) + 300) * 1000,
    due: (Math.floor(now / 1000) + 86400) * 1000,
    duration_min: 30, allow_late: false, late_due: null,
    target_scope: 'ALL', target_ids: [], question_ids: [...presetIds],
  }
  const options = new Map()
  presetItems.forEach(q => options.set(q.question_id, {
    question_id: q.question_id, q_type: q.q_type, q_type_label: q.q_type_label, stem: q.stem,
  }))
  try {
    const data = await api.listQuestions({ course_id: courseId.value, is_active: true, page: 1, page_size: 100 })
    for (const q of data.items || []) {
      if (!options.has(q.question_id)) {
        options.set(q.question_id, { question_id: q.question_id, q_type: q.q_type, q_type_label: qTypeLabel(q.q_type), stem: q.stem })
      }
    }
  } catch (e) { ElMessage.warning(e?.message || '题库加载失败，仍可使用组卷结果发布') }
  publishDialog.questionOptions = [...options.values()]
  publishDialog.visible = true
}

async function submitPublish() {
  const form = publishDialog.form
  try {
    if (!form.title.trim()) { ElMessage.warning('请填写名称'); return }
    if (!form.question_ids.length) { ElMessage.warning('请至少选择一道题目'); return }
    if (form.target_scope !== 'ALL' && !form.target_ids.length) { ElMessage.warning('请选择发布对象'); return }
    publishDialog.saving = true
    const common = { target_scope: form.target_scope, target_ids: form.target_ids }
    if (publishDialog.mode === 'exam') {
      if (!form.start || !form.due) { ElMessage.warning('请选择开放起止时间'); return }
      await api.publishExam(courseId.value, {
        title: form.title.trim(), kind: form.kind,
        start_ts: toTs(form.start), due_ts: toTs(form.due),
        duration_min: form.duration_min, question_ids: form.question_ids, ...common,
      })
      ElMessage.success('考试/测验已发布')
    } else {
      if (!form.due) { ElMessage.warning('请选择截止时间'); return }
      const payload = {
        title: form.title.trim(), due_ts: toTs(form.due), question_ids: form.question_ids,
        allow_late: form.allow_late, late_due_ts: form.allow_late ? toTs(form.late_due) : null, ...common,
      }
      await api.publishStudyTask(courseId.value, payload)
      ElMessage.success('作业已发布')
    }
    publishDialog.visible = false
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '发布失败') }
  finally { publishDialog.saving = false }
}

/* ---------- 补交设置 / 特殊截止时间 ---------- */
const lateDialog = reactive({ visible: false, task: null, allow_late: false, late_due: null })
function openLatePolicy(task) {
  lateDialog.task = task
  lateDialog.allow_late = !!task.allow_late
  lateDialog.late_due = task.allow_late && task.late_due_ts ? task.late_due_ts * 1000 : null
  lateDialog.visible = true
}
async function saveLatePolicy() {
  try {
    await api.setLatePolicy(courseId.value, lateDialog.task.task_id, {
      allow_late: lateDialog.allow_late,
      late_due_ts: lateDialog.allow_late ? toTs(lateDialog.late_due) : null,
    })
    lateDialog.visible = false
    ElMessage.success('补交策略已保存')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}

const deadlineDialog = reactive({ visible: false, task: null, students: [] })
const deadlineEdits = reactive({})
async function openDeadlines(task) {
  try {
    const data = await api.assignmentReport(courseId.value, task.task_id)
    deadlineDialog.task = task
    deadlineDialog.students = data.students || []
    deadlineDialog.students.forEach(s => { deadlineEdits[s.user_id] = s.due_ts ? s.due_ts * 1000 : null })
    deadlineDialog.visible = true
  } catch (e) { ElMessage.error(e?.message || '加载学生名单失败') }
}
async function saveStudentDeadline(student) {
  try {
    await api.setTaskDeadlines(courseId.value, deadlineDialog.task.task_id, {
      user_ids: [student.user_id],
      due_ts: toTs(deadlineEdits[student.user_id]),
    })
    ElMessage.success('特殊截止时间已保存')
    await openDeadlines(deadlineDialog.task)
  } catch (e) { ElMessage.error(e?.message || '保存失败') }
}

/* ---------- 请假审批 ---------- */
const reviewDialog = reactive({ visible: false, leave: null, due: null, note: '' })
function openReview(leave) {
  reviewDialog.leave = leave
  reviewDialog.due = null
  reviewDialog.note = ''
  reviewDialog.visible = true
}
async function submitReview(approve) {
  try {
    await api.reviewLeave(reviewDialog.leave.leave_id, {
      approve, due_ts: approve ? toTs(reviewDialog.due) : null, note: reviewDialog.note || null,
    })
    reviewDialog.visible = false
    ElMessage.success(approve ? '已批准请假并设置特殊截止时间' : '已拒绝请假')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '审批失败') }
}

/* ---------- 考试详情 ---------- */
const examDetailDialog = reactive({ visible: false, data: null })
async function openExamDetail(exam) {
  try {
    examDetailDialog.data = await api.examDetail(courseId.value, exam.task_id)
    examDetailDialog.visible = true
  } catch (e) { ElMessage.error(e?.message || '加载考试详情失败') }
}

/* ---------- 组卷 / 题库导入 ---------- */
const paperTypes = [
  { value: 'SINGLE', label: '单选题' }, { value: 'MULTI', label: '多选题' },
  { value: 'JUDGE', label: '判断题' }, { value: 'FILL', label: '填空题' }, { value: 'ESSAY', label: '解答题' },
]
const paperForm = reactive({
  total: 20, typeCounts: { SINGLE: 10, MULTI: 4, JUDGE: 4, FILL: 1, ESSAY: 1 },
  difficulty_min: 1, difficulty_max: 5,
})
const paperResult = ref(null)
const paperLoading = ref(false)
async function generatePaper() {
  try {
    paperLoading.value = true
    const counts = {}
    for (const [k, v] of Object.entries(paperForm.typeCounts || {})) if (v > 0) counts[k] = v
    paperResult.value = await api.generatePaper(courseId.value, {
      total: paperForm.total, type_counts: counts,
      difficulty_min: paperForm.difficulty_min, difficulty_max: paperForm.difficulty_max,
    })
  } catch (e) { ElMessage.error(e?.message || '组卷失败') }
  finally { paperLoading.value = false }
}
function downloadQuestionTemplate() {
  blobToDownload(api.questionTemplate(courseId.value), '题库批量导入模板.xlsx')
}
async function onQuestionFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  try {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('activate', questionImportActivate.value ? 'true' : 'false')
    questionImportResult.value = await api.importQuestionsExcel(courseId.value, fd)
    ElMessage.success(`已导入 ${questionImportResult.value.imported} 题`)
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '导入失败') }
}

/* ---------- 教学资源 ---------- */
const resourceCategories = ['课件', '教案', '视频', '习题', '参考资料', '其他']
const resourceUpload = reactive({ chapter_id: null, category: '课件', title: '', file: null })
const resourceLink = reactive({ chapter_id: null, title: '', url: '', description: '' })
function onResourceFile(event) {
  resourceUpload.file = event.target.files?.[0] || null
}
async function submitResourceUpload() {
  if (!resourceUpload.file) { ElMessage.warning('请选择文件'); return }
  try {
    resourceUploading.value = true
    const fd = new FormData()
    fd.append('file', resourceUpload.file)
    if (resourceUpload.chapter_id) fd.append('chapter_id', resourceUpload.chapter_id)
    fd.append('category', resourceUpload.category)
    if (resourceUpload.title.trim()) fd.append('title', resourceUpload.title.trim())
    await api.uploadResource(courseId.value, fd)
    ElMessage.success('资源已上传')
    resourceUpload.file = null
    resourceUpload.title = ''
    if (resourceInput.value) resourceInput.value.value = ''
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '上传失败') }
  finally { resourceUploading.value = false }
}
async function submitResourceLink() {
  try {
    if (!resourceLink.title.trim() || !resourceLink.url.trim()) { ElMessage.warning('请填写标题和链接'); return }
    await api.addResourceLink(courseId.value, { ...resourceLink, chapter_id: resourceLink.chapter_id || null })
    ElMessage.success('链接已添加')
    resourceLink.title = ''
    resourceLink.url = ''
    resourceLink.description = ''
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '添加失败') }
}
function downloadResource(row) {
  blobToDownload(api.downloadResource(row.resource_id), row.file_name || row.title || 'resource')
}
function openResourceLink(row) {
  if (row.url) window.open(row.url, '_blank', 'noopener,noreferrer')
}
async function removeResource(row) {
  try {
    await ElMessageBox.confirm(`确定删除教学资源「${row.title}」吗？`, '删除资源', { type: 'warning' })
    await api.deleteResource(row.resource_id)
    ElMessage.success('已删除')
    await refreshAll()
  } catch (e) { if (e !== 'cancel') ElMessage.error(e?.message || '删除失败') }
}

/* ---------- 课堂签到 ---------- */
const attendanceForm = reactive({ title: '', duration_min: 10 })
async function createAttendance() {
  try {
    if (!attendanceForm.title.trim()) { ElMessage.warning('请填写签到标题'); return }
    const res = await api.createAttendance(courseId.value, { title: attendanceForm.title.trim(), duration_min: attendanceForm.duration_min })
    activeAttendance.value = res
    attendanceForm.title = ''
    ElMessage.success('签到已发起')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '发起失败') }
}
const attendanceDetailDialog = reactive({ visible: false, data: null })
async function openAttendanceDetail(row) {
  try {
    attendanceDetailDialog.data = await api.attendanceDetail(row.session_id)
    attendanceDetailDialog.visible = true
  } catch (e) { ElMessage.error(e?.message || '加载签到名单失败') }
}
async function markStudent(student, status) {
  try {
    await api.markAttendance(attendanceDetailDialog.data.session.session_id, { user_id: student.user_id, status })
    ElMessage.success('已标记')
    attendanceDetailDialog.data = await api.attendanceDetail(attendanceDetailDialog.data.session.session_id)
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '标记失败') }
}
async function closeAttendance(row) {
  try {
    await api.closeAttendance(row.session_id)
    ElMessage.success('签到已结束')
    await refreshAll()
    if (attendanceDetailDialog.visible && attendanceDetailDialog.data?.session?.session_id === row.session_id) {
      attendanceDetailDialog.data = await api.attendanceDetail(row.session_id)
    }
  } catch (e) { ElMessage.error(e?.message || '操作失败') }
}

/* ---------- 课堂互动 ---------- */
const interactionForm = reactive({ kind: 'POLL', title: '', optionsText: '' })
async function createInteraction() {
  try {
    if (!interactionForm.title.trim()) { ElMessage.warning('请填写互动题目'); return }
    const payload = { kind: interactionForm.kind, title: interactionForm.title.trim() }
    if (interactionForm.kind === 'POLL') {
      payload.options = interactionForm.optionsText.split('\n').map(x => x.trim()).filter(Boolean)
    }
    await api.createInteraction(courseId.value, payload)
    ElMessage.success('互动已发起')
    interactionForm.title = ''
    interactionForm.optionsText = ''
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '发起失败') }
}
const interactionDialog = reactive({ visible: false, data: null })
async function openInteractionResults(row) {
  try {
    interactionDialog.data = await api.interactionResults(row.interaction_id)
    interactionDialog.visible = true
  } catch (e) { ElMessage.error(e?.message || '加载结果失败') }
}
async function closeInteraction(row) {
  try {
    await api.closeInteraction(row.interaction_id)
    ElMessage.success('互动已结束')
    await refreshAll()
  } catch (e) { ElMessage.error(e?.message || '操作失败') }
}

/* ---------- 页面初始化（courseId 变化时由 watch 触发 refreshAll） ---------- */
loadCourses()
</script>

<style scoped>
.academic-page { max-width: 1280px; margin: 0 auto; padding-bottom: 40px; }
.ac-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; margin-bottom: 14px; flex-wrap: wrap; }
.ac-kicker { margin: 0 0 4px; font-size: 12px; color: #6b7280; }
.ac-head h1 { margin: 0; font-size: 24px; }
.ac-head-right { display: flex; gap: 8px; align-items: center; }
.ac-summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr)); gap: 10px; margin-bottom: 14px; }
.ac-summary.small { grid-template-columns: repeat(auto-fit, minmax(90px, 1fr)); margin: 0 0 10px; }
.sum-item { background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 10px 14px; display: flex; flex-direction: column; gap: 2px; }
.sum-item span { font-size: 12px; color: #6b7280; }
.sum-item b { font-size: 18px; color: #111827; }
.ac-tabs { background: #fff; border: 1px solid #e5e7eb; border-radius: 12px; padding: 6px 16px 16px; }
.card { border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px; margin-top: 12px; background: #fff; }
.card-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.card-head h2 { margin: 0; font-size: 15px; }
.tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
@media (max-width: 900px) { .cols { grid-template-columns: 1fr; } }
.muted { color: #6b7280; font-size: 12px; }
.mb { margin-bottom: 10px; }
.mt { margin-top: 10px; }
.class-tags { display: flex; flex-wrap: wrap; gap: 8px; }
.class-tag { border: 1px solid #e5e7eb; border-radius: 8px; padding: 6px 10px; display: flex; align-items: center; gap: 6px; }
.bulk-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px; }
.group-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 10px; }
.group-card { border: 1px solid #e5e7eb; border-radius: 8px; padding: 8px 10px; }
.member-list { display: flex; flex-wrap: wrap; gap: 6px; }
.archive-box { display: flex; justify-content: space-between; align-items: center; gap: 12px; border-top: 1px dashed #e5e7eb; padding-top: 12px; }
.archive-box p { margin: 4px 0 0; }
.paper-form { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.paper-form label { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.link-btn { color: #2563eb; font-size: 13px; text-decoration: none; }
.poll-row { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.poll-opt { width: 110px; font-size: 13px; }
.poll-count { width: 60px; text-align: right; font-size: 13px; color: #6b7280; }

/* 深色模式：沿用全局语义色，避免白色卡片和暗色正文 */
html.dark .ac-kicker,
html.dark .muted,
html.dark .poll-count { color: var(--text-secondary); }
html.dark .sum-item { background: var(--bg-card); border-color: var(--border-light); }
html.dark .sum-item span { color: var(--text-secondary); }
html.dark .sum-item b { color: var(--text-primary); }
html.dark .ac-tabs,
html.dark .card { background: var(--bg-card); border-color: var(--border-light); }
html.dark .class-tag,
html.dark .group-card { border-color: var(--border-light); }
html.dark .archive-box { border-top-color: var(--border-light); }
html.dark .link-btn { color: var(--color-primary); }
</style>
