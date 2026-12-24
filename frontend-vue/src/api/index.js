import request from './request'

/**
 * 后端 API 封装
 * 教师端图谱编辑（新增/更新/删除节点、新增/删除关系）对齐后端 /api/v1/graph 编辑端点。
 *
 * 读接口统一接受可选的末位 `options`（原样透传给 axios config），用于传 `signal` 做真正的取消：
 *   const { token, signal } = req.beginRead()
 *   const list = await api.getDocuments(courseId, { signal })
 * 不传 `options` 时行为与之前完全一致。
 */
const workPath = t => '/api/v1/study/courses/' + t.course_id + '/tasks/' + t.task_id
export const api = {
  messages: () => request.get('/api/v1/study/messages'),
  readMessages: keys => request.post('/api/v1/study/messages/read', { keys }),
  announce: (cid, body) => request.post('/api/v1/study/courses/'+cid+'/announcements', body),
  withdrawAnnouncement: m => request.post('/api/v1/study/courses/'+m.course_id+'/announcements/'+m.announcement_id+'/withdraw'),
  mastery: (cid, goal, options = {}) => request.get('/api/v1/study/courses/'+cid+'/mastery', { params: { goal }, ...options }),
  gradebook: (cid, term) => request.get('/api/v1/study/courses/'+cid+'/gradebook',{ params:{term} }),
  saveGradebook: (cid, data) => request.post('/api/v1/study/courses/'+cid+'/gradebook',data),
  remind: t => request.post(workPath(t)+'/remind'),
  readNotice: tid => request.post('/api/v1/study/tasks/'+tid+'/read'),
  gradeHistory: t => request.get(workPath(t)+'/history'),
  returnAnswer: (t,id,reason) => request.post(workPath(t)+'/return/'+id,{reason}),
  suggestGrade: (t,q,id) => request.post(workPath(t)+'/suggest/'+q+'/'+id,{}, {timeout:35000}),
  practicePlan: (t,q) => request.get(workPath(t)+'/practice/'+q),
  publishPractice: (t,q,data) => request.post(workPath(t)+'/practice/'+q,data),
  // 学生工作台与教师布置的课后练习
  teachingHome: (options = {}) => request.get('/api/v1/study/teaching', options),
  assignmentReport: (cid, tid, options) => request.get(`/api/v1/study/courses/${cid}/tasks/${tid}/report`, options),
  assignmentAnswers: (cid, tid, qid, options) =>
    request.get(`/api/v1/study/courses/${cid}/tasks/${tid}/questions/${qid}`, options),
  extendTask: (cid, tid, due_ts) => request.post(`/api/v1/study/courses/${cid}/tasks/${tid}/extend`, { due_ts }),
  studyHome: (options = {}) => request.get('/api/v1/study/home', options),
  studyTasks: (cid, options = {}) => request.get(`/api/v1/study/courses/${cid}/tasks`, options),
  publishStudyTask: (cid, data) => request.post(`/api/v1/study/courses/${cid}/tasks`, data),
  withdrawStudyTask: (cid, id) => request.post(`/api/v1/study/courses/${cid}/tasks/${id}/withdraw`),
  remainingStudyItems: (cid, id, options = {}) => request.get(`/api/v1/study/courses/${cid}/tasks/${id}`, options),
  reviewQuestion: (cid, id, options = {}) => request.get(`/api/v1/study/courses/${cid}/reviews/${id}`, options),

  // ---- 用户认证（后端 canonical：/api/v1/auth；旧 /api/auth 仅保留兼容别名） ----
  login: (data) => request.post('/api/v1/auth/login', data),
  register: (data) => request.post('/api/v1/auth/register', data),
  changePassword: (data) => request.post('/api/v1/auth/change-password', data),
  /** 登出：后端递增 token_version，使已签发 token 全部失效 */
  logout: () => request.post('/api/v1/auth/logout'),
  /** 注销账号（软停用：置 is_active=0，需校验当前密码） */
  deactivateAccount: (data) => request.post('/api/v1/auth/deactivate', data),

  // ---- 健康检查 ----
  health: () => request.get('/health'),

  // ---- 文档 / 课程 ----
  /**
   * 上传单个文档到已有课程。
   *
   * **走后台模式**（`?background=1`）：后端落库后立即返回 `document_id` 与 `status=processing`，
   * 解析/抽取/建图在后台执行 —— 调用方拿到 id 后轮询文档列表取进度（教师端目前统一走
   * `uploadDocumentsBatch`，本函数保留给「单文件入口」复用）。
   *
   * 为什么不再用同步模式：同步模式要把整条流水线（含 LLM 抽取）跑完才返回，几十页 PDF
   * 要几十秒到几分钟；一旦浏览器/网关先超时，服务端仍在跑而前端拿不到 id，用户会重复上传。
   * 因此超时只按「传输 + 落盘」量级设置，不再留 10 分钟的长等待。
   */
  uploadCourse: (formData, courseId) => {
    if (courseId != null && courseId !== '') formData.append('course_id', courseId)
    return request.post('/api/v1/documents/upload?background=1', formData, { timeout: 120000 })
  },
  /** 批量上传文档：后端立即返回每个文件的 document_id，解析/抽取/建图后台执行 */
  uploadDocumentsBatch: (formData, courseId) => {
    if (courseId != null && courseId !== '') formData.append('course_id', courseId)
    // 后端只做校验/落盘/入队，但多文件上传本身的传输时间取决于网络，超时放宽到 10 分钟；
    // 前端另有「超时后回读文档列表按文件名+大小认领」的兜底。
    return request.post('/api/v1/documents/batch-upload', formData, { timeout: 600000 })
  },
  /** 重试单篇失败文档（复用已保存文件，不重复上传） */
  retryDocument: (docId) => request.post(`/api/v1/documents/${docId}/retry`),

  // ---- 文档管理（对齐后端 /api/v1/documents CRUD） ----
  /** 某课程文档列表（options 可传 { signal } 以支持取消） */
  getDocuments: (courseId, options = {}) =>
    request.get('/api/v1/documents', { params: { course_id: courseId }, ...options }),
  /** 文档详情 */
  getDocumentDetail: (docId, options = {}) =>
    request.get(`/api/v1/documents/${docId}`, { ...options }),
  /** 删除文档（Phase 5 后端仅删记录+文件，图谱级清理留待 Phase 8/9） */
  deleteDocument: (docId) => request.delete(`/api/v1/documents/${docId}`),

  // ---- 课程管理（对齐后端 /api/v1/courses CRUD） ----
  /** 课程列表（后端已收敛为「我可访问的课程」，teacher_id 传参不再能扩大范围） */
  listCourses: (params = {}) => request.get('/api/v1/courses', { params }),
  getCourse: (courseId) => request.get(`/api/v1/courses/${courseId}`),
  createCourse: (data) => request.post('/api/v1/courses', data),
  updateCourse: (courseId, data) => request.put(`/api/v1/courses/${courseId}`, data),
  deleteCourse: (courseId, confirm = true) =>
    request.delete(`/api/v1/courses/${courseId}`, { params: { confirm } }),

  // ---- 课程中心（我的课程 / 发现课程 / 加入课程） ----
  /** 我的课程：teacher=自己创建+协作的；student=已通过审核的 */
  getMyCourses: (params = {}) => request.get('/api/v1/courses/my', { params }),
  /** 发现课程：公开且启用中的课程，自动排除已加入/已申请的 */
  discoverCourses: (params = {}) => request.get('/api/v1/courses/discover', { params }),
  /** 用加课码加入（是否需要审核由课程加入方式决定） */
  joinByCode: (joinCode, reason = null) =>
    request.post('/api/v1/courses/join-by-code', { join_code: joinCode, reason }),
  /** 从发现课程申请加入公开课 */
  applyToCourse: (courseId, reason = null) =>
    request.post(`/api/v1/courses/${courseId}/apply`, { reason }),
  /** 撤回自己的加入申请（仅待审核状态；撤回后可重新申请） */
  cancelApplication: (courseId) =>
    request.delete(`/api/v1/courses/${courseId}/apply`),
  /** 查看加课码（仅该课程教师） */
  getJoinCode: (courseId) => request.get(`/api/v1/courses/${courseId}/join-code`),
  /** 刷新加课码（旧码立即失效） */
  refreshJoinCode: (courseId) => request.post(`/api/v1/courses/${courseId}/join-code/refresh`),
  /** 设置加入方式与是否公开 */
  setJoinMode: (courseId, data) => request.put(`/api/v1/courses/${courseId}/join-mode`, data),

  // ---- 课程成员管理（对齐后端 /api/v1/courses/{id}/members） ----
  /** 成员列表（status: pending/approved/rejected/removed） */
  getCourseMembers: (courseId, params = {}) =>
    request.get(`/api/v1/courses/${courseId}/members`, { params }),
  /** 成员统计（总人数/已通过/待审核/已移除/平均进度） */
  getMemberStats: (courseId) => request.get(`/api/v1/courses/${courseId}/members/stats`),
  /** 同意加入申请 */
  approveMember: (courseId, userId) =>
    request.post(`/api/v1/courses/${courseId}/members/${userId}/approve`),
  /** 拒绝加入申请（可填理由） */
  rejectMember: (courseId, userId, comment = null) =>
    request.post(`/api/v1/courses/${courseId}/members/${userId}/reject`, { comment }),
  /** 移除成员（软移除，保留其学习记录）；学生传自己的 userId 即「退出课程」 */
  removeMember: (courseId, userId, confirm = true) =>
    request.delete(`/api/v1/courses/${courseId}/members/${userId}`, { params: { confirm } }),

  // ---- 课程邀请 ----
  /** 生成邀请链接（role: student/teacher；expires_in_days 默认 7 天） */
  createInvite: (courseId, data = {}) =>
    request.post(`/api/v1/courses/${courseId}/invites`, data),
  /** 邀请列表（含折算过期后的 effective_status） */
  listInvites: (courseId) => request.get(`/api/v1/courses/${courseId}/invites`),
  /** 撤销邀请 */
  revokeInvite: (courseId, inviteId) =>
    request.delete(`/api/v1/courses/${courseId}/invites/${inviteId}`),
  /** 邀请落地页预览（未接受前先展示课程信息） */
  previewInvite: (token) => request.get(`/api/v1/invites/${encodeURIComponent(token)}`),
  /** 接受邀请（幂等） */
  acceptInvite: (token) => request.post('/api/v1/invites/accept', { token }),

  // ---- 个人中心（对齐后端 /api/v1/profile） ----
  /** 获取当前登录用户的资料（身份 + 个人资料） */
  getProfile: () => request.get('/api/v1/profile'),
  /** 更新资料（只传需要改的字段；传空串表示清空） */
  updateProfile: (data) => request.put('/api/v1/profile', data),
  /** 上传头像（jpg/jpeg/png/webp，≤2MB） */
  deleteAvatar: () => request.delete('/api/v1/profile/avatar'),
  uploadAvatar: (formData) =>
    request.post('/api/v1/profile/avatar', formData, { headers: { 'Content-Type': 'multipart/form-data' } }),

  // ---- 知识图谱（G6 格式） ----
  /** 图谱接口（Phase 8：按 course_id + document_id 隔离）：
   *  { nodes: [{id,label,type,description,properties}], edges: [...] } */
  reviewFusion: (courseId, body) => request.post(`/api/v1/graph/${courseId}/fusion-review`, body),
  compareGraph: (courseId, documentId, otherId, confirmed = false) =>
    request.get(`/api/v1/graph/${courseId}/fusion-preview`, {
      params: { document_id: documentId, other_id: otherId, confirmed_only: confirmed },
    }),
  getGraphV1: (courseId, documentId, params = {}, options = {}) =>
    request.get(`/api/v1/graph/${courseId}`, {
      params: { document_id: documentId, ...params },
      ...options,
    }),

  // ---- 教师编辑（对齐后端 /api/v1/graph 编辑端点 6.3.3/6.3.4；Phase 8 全部带 document_id） ----
  createNode: (courseId, documentId, data) =>
    request.post(`/api/v1/graph/${courseId}/nodes`, data, { params: { document_id: documentId } }),
  updateNode: (courseId, documentId, nodeId, data) =>
    request.put(`/api/v1/graph/${courseId}/nodes/${nodeId}`, data, {
      params: { document_id: documentId },
    }),
  deleteNode: (courseId, documentId, nodeId) =>
    request.delete(`/api/v1/graph/${courseId}/nodes/${nodeId}`, {
      params: { document_id: documentId },
    }),
  createEdge: (courseId, documentId, data) =>
    request.post(`/api/v1/graph/${courseId}/edges`, data, { params: { document_id: documentId } }),
  deleteEdge: (courseId, documentId, edgeId) =>
    request.delete(`/api/v1/graph/${courseId}/edges/${edgeId}`, {
      params: { document_id: documentId },
    }),

  // ---- 图谱统计 ----
  getStats: () => request.get('/api/v1/kg/stats'),
  getAllGraphs: () => request.get('/api/v1/kg/all'),

  // ---- 数据总览 ----
  /** 全局统计：课程/用户/文档/知识点/关系 + 每课程概览 + 类别/关系分布 */
  getDashboardStats: () => request.get('/api/v1/dashboard/stats'),

  // ---- 教师教学监测 ----
  /** 查看自己课程下的学生学习进度（课程归属校验） */
  getTeacherStudentsProgress: (courseId, options = {}) =>
    request.get('/api/v1/teacher/students/progress', {
      params: { course_id: courseId },
      ...options,
    }),

  // ---- 教师学情分析（只读实时计算：不调大模型、不落库） ----
  /** 班级知识点掌握度：按知识点聚合全班自评 + 练习证据（无证据的知识点 mastery 为 null） */
  getClassKpMastery: (courseId, options = {}) =>
    request.get('/api/v1/teacher/analytics/kp-mastery', {
      params: { course_id: courseId },
      ...options,
    }),
  /** 学习困难学生识别与预警：五条可解释信号 + high/medium/normal 三档 */
  getAtRiskStudents: (courseId, options = {}) =>
    request.get('/api/v1/teacher/analytics/at-risk', {
      params: { course_id: courseId },
      ...options,
    }),
  /** 教学分析报告导出（format: csv / docx / html；返回 Blob 供下载） */
  exportTeachingReport: (courseId, format = 'csv') =>
    request.get('/api/v1/teacher/analytics/report', {
      params: { course_id: courseId, format },
      responseType: 'blob',
    }),

  // ---- 智能问答（Phase 8C：course_id + document_id） ----
  // options.signal：可选 AbortController.signal，用于「停止生成」或切换上下文时中断等待
  // （流式入口见 api/qaStream.js；这是非流式/降级通道）
  ask: (question, courseId, documentId, options = {}) =>
    request.post('/api/v1/qa/ask', {
      question,
      course_id: courseId || null,
      document_id: documentId || null,
    }, { ...options }),

  // ---- 学习路径推荐（Phase 8B：course_id + document_id） ----
  recommendNext: (mastered, courseId, documentId, options = {}) =>
    request.post('/api/v1/learning-path/recommend', {
      mastered,
      course_id: courseId || null,
      document_id: documentId || null,
    }, { ...options }),
  // kp_id 用于跨文档同名知识点精确定位；不传时保持原有按名称查询的兼容行为。
  pathToTarget: (target, courseId, documentId, options = {}, kpId = null) =>
    request.post('/api/v1/learning-path/path-to-target', {
      target,
      // 后端 schema 的 id 字段是字符串；课程列表返回的 course_id 是数字，这里统一转换。
      course_id: courseId ? String(courseId) : null,
      document_id: documentId ? String(documentId) : null,
      kp_id: kpId ? String(kpId) : null,
    }, { ...options }),
  getPrerequisites: (name, courseId, documentId, options = {}, kpId = null) =>
    request.get(`/api/v1/learning-path/prerequisites/${encodeURIComponent(name)}`, {
      params: {
        course_id: courseId || undefined,
        document_id: documentId || undefined,
        kp_id: kpId || undefined,
      },
      ...options,
    }),

  // ---- 学习记录（标记掌握 / 查询进度；Phase 8B：document_id） ----
  markMastered: (courseId, documentId, kpId, status = 'MASTERED', masteryLevel = 100) =>
    request.post('/api/v1/learning/mark', {
      course_id: courseId,
      document_id: documentId,
      kp_id: kpId,
      status,
      mastery_level: masteryLevel,
    }),
  unmarkMastered: (courseId, documentId, kpId) =>
    request.delete('/api/v1/learning/mark', {
      params: { course_id: courseId, document_id: documentId, kp_id: kpId },
    }),
  getProgress: (courseId, documentId, options = {}) =>
    request.get('/api/v1/learning/progress', {
      params: { course_id: courseId || undefined, document_id: documentId || undefined },
      ...options,
    }),
  /** 个人学习趋势：近 N 周（默认 8）新增掌握 / 作答 / 正确率 / 活跃天数（只统计本人） */
  getLearningTrends: (courseId, weeks = 8, options = {}) =>
    request.get('/api/v1/learning/trends', {
      params: { course_id: courseId || undefined, weeks },
      ...options,
    }),
  /** 个人学习周报：week 缺省为最近一周（YYYY-Www） */
  getWeeklyReport: (courseId, week = '', options = {}) =>
    request.get('/api/v1/learning/weekly-report', {
      params: { course_id: courseId || undefined, week: week || undefined },
      ...options,
    }),

  // ---- 收藏夹（学生个人知识点书签，独立于学习状态；Phase 8B：document_id） ----
  getFavorites: (courseId, documentId, options = {}) =>
    request.get('/api/v1/favorites', {
      params: { course_id: courseId || undefined, document_id: documentId || undefined },
      ...options,
    }),
  addFavorite: (courseId, documentId, kpId) =>
    request.post('/api/v1/favorites', { course_id: courseId, document_id: documentId, kp_id: kpId }),
  removeFavorite: (courseId, documentId, kpId) =>
    request.delete(`/api/v1/favorites/${encodeURIComponent(kpId)}`, {
      params: { course_id: courseId, document_id: documentId },
    }),

  // ---- 题库管理（教师端；Scope B：单选/多选/判断自动判分 + 填空/解答由教师批改） ----
  /** 题库列表（含答案/解析/作答正确率/收藏数） */
  listQuestions: (params = {}, options = {}) =>
    request.get('/api/v1/questions', { params, ...options }),
  /** 题库总览：题量/题型分布/作答正确率/收藏数 */
  getQuestionStats: (courseId, options = {}) =>
    request.get('/api/v1/questions/stats', { params: { course_id: courseId }, ...options }),
  /** 知识点题目覆盖率：无题知识点清单 + 悬空 kp_id（教师补题指引） */
  getQuestionCoverage: (courseId, documentId, options = {}) =>
    request.get('/api/v1/questions/coverage', {
      params: { course_id: courseId, document_id: documentId || undefined },
      ...options,
    }),
  /** 题目收藏情况（哪些学生收藏了哪道题） */
  getQuestionFavorites: (courseId, questionId) =>
    request.get('/api/v1/questions/favorites', {
      params: { course_id: courseId, question_id: questionId || undefined },
    }),
  getQuestionDetail: (questionId) => request.get(`/api/v1/questions/${questionId}`),
  draftQuestion: (data) => request.post('/api/v1/questions/draft', data, { timeout: 240000 }),
  createQuestion: (data) => request.post('/api/v1/questions', data),
  /** 修改题目（未传字段沿用原值） */
  updateQuestion: (questionId, data) => request.put(`/api/v1/questions/${questionId}`, data),
  /** 删除题目（已被学生作答过则后端自动改为停用） */
  deleteQuestion: (questionId) => request.delete(`/api/v1/questions/${questionId}`),
  /** 启用/停用题目 */
  setQuestionActive: (questionId, isActive) =>
    request.patch(`/api/v1/questions/${questionId}/active`, { is_active: isActive }),
  /** 单题知识点候选（Scope C：字面匹配 + 向量召回 + 图谱扩展，融合打分） */
  getKpCandidates: (questionId, topK = 5) =>
    request.post(`/api/v1/questions/${questionId}/kp-candidates`, { top_k: topK }),
  /** 批量知识点自动标注（默认只出建议；apply=true 才写入达阈值的题） */
  autoLabelQuestions: (payload = {}) => request.post('/api/v1/questions/auto-label', payload),
  /** 从课程文档解析题目候选（预览，不写库）—— 试题文档导入 P2 */
  previewImportQuestions: (payload = {}) =>
    request.post('/api/v1/questions/import/preview', payload),
  /** 提交导入：入库为暂存题（activate=true 才直接启用） */
  commitImportQuestions: (payload = {}) =>
    request.post('/api/v1/questions/import/commit', payload),
  /** 导入批次明细 */
  getImportBatch: (batchId) => request.get(`/api/v1/questions/import/batch/${batchId}`),

  // ---- 主观题批改（教师端；Scope B：填空/解答提交只落库，教师批改后才给分） ----
  /** 待批改列表（只返回待批改的主观题作答，按提交先后排序） */
  getPendingGrades: (params = {}, options = {}) =>
    request.get('/api/v1/grading/pending', { params, ...options }),
  /** 批改进度汇总（待批改 / 已批改 / 主观题作答量 / 平均分） */
  getGradingSummary: (courseId, options = {}) =>
    request.get('/api/v1/grading/summary', { params: { course_id: courseId }, ...options }),
  /** 单题批改（score 0~100，>=60 记为答对；允许重批覆盖） */
  gradeAnswer: (recordId, score, comment, task_id, reason) =>
    request.post(`/api/v1/grading/${recordId}`, { score, comment, task_id, reason }),
  /** 批量批改（同一分数与评语） */
  gradeAnswersBatch: (recordIds, score, comment) =>
    request.post('/api/v1/grading/batch', { record_ids: recordIds, score, comment }),

  // ---- 做题练习（学生端；出题接口不含答案，提交后才下发） ----
  /** 出题（course_id 必填；可指定文档/知识点/题型/数量） */
  getPracticeQuestions: (params = {}, options = {}) =>
    request.get('/api/v1/practice/questions', { params, ...options }),
  /** 智能推荐出题（按学情选卷；返回体含 reason/bucket_label，同样不含答案） */
  recommendQuestions: (payload = {}) => request.post('/api/v1/practice/recommend', payload),
  /** 提交作答：服务端判分并返回正确答案与解析 */
  submitAnswer: (questionId, userAnswer, taskId) =>
    request.post('/api/v1/practice/submit', { question_id: questionId, user_answer: userAnswer, task_id: taskId }),
  /** 我的答题记录（onlyWrong=true 仅错误记录） */
  getAnswerRecords: (params = {}, options = {}) =>
    request.get('/api/v1/practice/records', { params, ...options }),
  /** 错题本（每题最近一次错误 + 关联知识点） */
  getWrongBook: (params = {}, options = {}) =>
    request.get('/api/v1/practice/wrong-book', { params, ...options }),
  /** 我的练习统计 */
  getPracticeStats: (params = {}, options = {}) =>
    request.get('/api/v1/practice/stats', { params, ...options }),
  /** 我的题目收藏 */
  getQuestionFavList: (courseId, options = {}) =>
    request.get('/api/v1/practice/favorites', { params: { course_id: courseId }, ...options }),
  favoriteQuestion: (courseId, questionId) =>
    request.post('/api/v1/practice/favorites', { course_id: courseId, question_id: questionId }),
  unfavoriteQuestion: (courseId, questionId) =>
    request.delete(`/api/v1/practice/favorites/${questionId}`, { params: { course_id: courseId } }),

  // ---- 管理员端（对齐后端 /api/v1/admin/*；后端每个端点都挂 require_admin） ----
  /** 工作台总览：平台计数 / 角色分布 / 治理概览 / 最近活动 */
  adminDashboard: (params = {}) => request.get('/api/v1/admin/dashboard', { params }),
  /** 筛选下拉可选项（教师列表 + 全平台课程 + 租户列表） */
  adminOptions: () => request.get('/api/v1/admin/options'),

  // ---- 租户管理（仅平台管理员：tenant_id 为 NULL） ----
  /** 租户列表（keyword/status + 分页；含用户数/课程数统计） */
  adminListTenants: (params = {}) => request.get('/api/v1/admin/tenants', { params }),
  /** 新建租户（code 全局唯一，小写字母/数字/下划线/短横线） */
  adminCreateTenant: (code, name) =>
    request.post('/api/v1/admin/tenants', { code, name }),
  /** 启用租户（该租户账号恢复登录与访问） */
  adminEnableTenant: (tenantId) =>
    request.post(`/api/v1/admin/tenants/${tenantId}/enable`),
  /** 停用租户（该租户全部账号的已登录会话在下一次请求即被拒绝） */
  adminDisableTenant: (tenantId) =>
    request.post(`/api/v1/admin/tenants/${tenantId}/disable`),
  /** 调整用户所属租户（平台管理员不属于任何租户） */
  adminSetUserTenant: (userId, tenantId) =>
    request.put(`/api/v1/admin/users/${userId}/tenant`, { tenant_id: tenantId }),
  /** 调整课程所属租户（负责人已有租户时必须与目标租户一致） */
  adminSetCourseTenant: (courseId, tenantId) =>
    request.put(`/api/v1/admin/courses/${courseId}/tenant`, { tenant_id: tenantId }),

  /** 用户列表（keyword/role/status + 分页 + 排序） */
  adminListUsers: (params = {}) => request.get('/api/v1/admin/users', { params }),
  /** 用户详情（资料 + 统计 + 所在课程 + 相关操作记录；不含密码哈希） */
  adminGetUser: (userId) => request.get(`/api/v1/admin/users/${userId}`),
  /** 编辑用户资料（不含角色与状态） */
  adminUpdateUser: (userId, data) => request.put(`/api/v1/admin/users/${userId}`, data),
  adminEnableUser: (userId) => request.post(`/api/v1/admin/users/${userId}/enable`),
  adminDisableUser: (userId) => request.post(`/api/v1/admin/users/${userId}/disable`),
  adminSetUserRole: (userId, role) =>
    request.put(`/api/v1/admin/users/${userId}/role`, { role }),
  /** 重置密码：newPassword 省略时由后端生成随机初始密码，仅在响应里返回一次 */
  adminResetPassword: (userId, newPassword = null) =>
    request.post(`/api/v1/admin/users/${userId}/reset-password`,
      { new_password: newPassword }),
  adminDeleteUser: (userId) => request.delete(`/api/v1/admin/users/${userId}`),

  /** 教师注册邀请码列表（含已使用 / 已过期 / 已作废，用于追溯邀请来源） */
  adminListInviteCodes: () => request.get('/api/v1/admin/invite-codes'),
  /** 签发教师注册邀请码：validDays=0 表示永久有效 */
  adminCreateInviteCode: (note = null, validDays = 0) =>
    request.post('/api/v1/admin/invite-codes', { note, valid_days: validDays }),
  /** 作废未使用的邀请码（已使用的不可作废，保留使用人追溯） */
  adminRevokeInviteCode: (inviteId) =>
    request.delete(`/api/v1/admin/invite-codes/${inviteId}`),

  /** 全平台课程列表 */
  adminListCourses: (params = {}) => request.get('/api/v1/admin/courses', { params }),
  /** 课程详情（只读）：概览 + 成员 + 文档 + 图谱统计 */
  adminGetCourse: (courseId) => request.get(`/api/v1/admin/courses/${courseId}`),
  /** 课程治理：action = hide/restore/archive/unarchive/close/reopen */
  adminCourseGovernance: (courseId, action, note = null) =>
    request.post(`/api/v1/admin/courses/${courseId}/governance`, { action, note }),
  /** 转移课程负责人 */
  adminTransferCourse: (courseId, teacherId) =>
    request.post(`/api/v1/admin/courses/${courseId}/transfer`, { teacher_id: teacherId }),
  /** 删除课程（必须显式 confirm=true） */
  adminDeleteCourse: (courseId) =>
    request.delete(`/api/v1/admin/courses/${courseId}`, { params: { confirm: true } }),
  /** 课程治理工作台：需要管理员介入的课程分组 */
  adminGovernance: () => request.get('/api/v1/admin/governance'),

  /** 全平台文档资源列表 */
  adminListDocuments: (params = {}) => request.get('/api/v1/admin/resources/documents', { params }),
  /** 删除文档资源（与教师端同一套完整性清理） */
  adminDeleteDocument: (docId) => request.delete(`/api/v1/admin/resources/documents/${docId}`),
  /** 知识抽取任务监控 */
  adminExtractionTasks: (params = {}) =>
    request.get('/api/v1/admin/resources/extraction-tasks', { params }),

  // ---------- 管理员端 · 文档级知识融合 ----------
  // 全部按 (course_id, document_id) 隔离；文档下拉请用 adminListDocuments（管理员的
  // 非成员身份拿不到 /api/v1/documents，那条路径要求课程成员）。
  /** 融合概览（统计卡；同时返回原始 / 折叠后两个口径的图规模） */
  adminFusionOverview: (courseId, documentId) =>
    request.get('/api/v1/admin/fusion/overview', { params: { course_id: courseId, document_id: documentId } }),
  /** 管理员专用只读图谱（folded=false 可看未折叠的原始图） */
  adminFusionGraph: (courseId, documentId, folded = true, limit = 800) =>
    request.get('/api/v1/admin/fusion/graph', {
      params: { course_id: courseId, document_id: documentId, folded, limit },
    }),
  /** 候选列表 */
  adminFusionCandidates: (params = {}) => request.get('/api/v1/admin/fusion/candidates', { params }),
  /** 候选详情（双方上下文 + 评分明细 + 重建的文本命中上下文） */
  adminFusionCandidate: (candidateId) => request.get(`/api/v1/admin/fusion/candidates/${candidateId}`),
  /** 扫描候选；persist=false 时零写入 */
  adminFusionScan: (body) => request.post('/api/v1/admin/fusion/candidates/scan', body),
  /** 人工审核：accept / reject / defer */
  adminFusionReview: (candidateId, body) =>
    request.post(`/api/v1/admin/fusion/candidates/${candidateId}/review`, body),
  /** 应用融合；dry_run=true（默认）零写入 */
  adminFusionApply: (body) => request.post('/api/v1/admin/fusion/apply', body),
  /** 已应用映射 */
  adminFusionMaps: (params = {}) => request.get('/api/v1/admin/fusion/maps', { params }),
  /** 撤销单条融合 */
  adminFusionRevoke: (fusionId, body) =>
    request.post(`/api/v1/admin/fusion/maps/${fusionId}/revoke`, body),
  /** 整批撤销 */
  adminFusionUndoRun: (runId, body) =>
    request.post(`/api/v1/admin/fusion/runs/${runId}/undo`, body),
  /** 融合批次历史 */
  adminFusionRuns: (params = {}) => request.get('/api/v1/admin/fusion/runs', { params }),
  /** 冲突列表 */
  adminFusionConflicts: (params = {}) => request.get('/api/v1/admin/fusion/conflicts', { params }),

  /** 系统监控：组件真实状态 + 运行指标 + 库表行数 */
  adminSystem: () => request.get('/api/v1/admin/system'),
  /** 运维诊断：日志配置/文件、最近异常、慢请求、运行指标（内存记录） */
  adminDiagnostics: () => request.get('/api/v1/admin/system/diagnostics'),
  /** 读取日志文件末尾若干行（仅 LOG_DIR 内文件） */
  adminLogTail: (name = '', lines = 100) =>
    request.get('/api/v1/admin/system/logs', { params: { name: name || undefined, lines } }),
  /** 数据库备份：列表/配置（只读） */
  adminBackups: () => request.get('/api/v1/admin/backups'),
  /** 数据库备份：立即备份一次（SQLite 官方 backup API / MySQL mysqldump） */
  adminCreateBackup: () => request.post('/api/v1/admin/backups'),
  /** AI token 用量（只记录，不限额；可按 operation/user/course 分组） */
  adminUsage: (params = {}) => request.get('/api/v1/admin/usage', { params }),
  /** 审计日志查询 */
  adminAuditLogs: (params = {}) => request.get('/api/v1/admin/audit-logs', { params }),

  // ---- 教学管理与教务（成员 C）----
  academicOverview: (cid) => request.get(`/api/v1/academic/courses/${cid}/overview`),
  listTerms: () => request.get('/api/v1/academic/terms'),
  createTerm: (data) => request.post('/api/v1/academic/terms', data),
  updateTerm: (id, data) => request.put(`/api/v1/academic/terms/${id}`, data),
  setCurrentTerm: (id) => request.post(`/api/v1/academic/terms/${id}/current`),
  deleteTerm: (id) => request.delete(`/api/v1/academic/terms/${id}`),
  setCourseTerm: (cid, termId) =>
    request.put(`/api/v1/academic/courses/${cid}/term`, { term_id: termId }),
  archiveCourse: (cid) => request.post(`/api/v1/academic/courses/${cid}/archive`),
  unarchiveCourse: (cid) => request.post(`/api/v1/academic/courses/${cid}/unarchive`),

  // 班级 / 名单 / 分组
  listClasses: (cid) => request.get(`/api/v1/academic/courses/${cid}/classes`),
  createClass: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/classes`, data),
  updateClass: (id, data) => request.put(`/api/v1/academic/classes/${id}`, data),
  deleteClass: (id) => request.delete(`/api/v1/academic/classes/${id}`),
  assignClassMembers: (id, userIds) =>
    request.post(`/api/v1/academic/classes/${id}/members`, { user_ids: userIds }),
  removeClassMember: (id, userId) =>
    request.delete(`/api/v1/academic/classes/${id}/members/${userId}`),
  getRoster: (cid, params = {}) =>
    request.get(`/api/v1/academic/courses/${cid}/roster`, { params }),
  rosterTemplate: (cid) =>
    request.get(`/api/v1/academic/courses/${cid}/roster/template`, { responseType: 'blob' }),
  exportRoster: (cid) =>
    request.get(`/api/v1/academic/courses/${cid}/roster/export`, { responseType: 'blob' }),
  importRoster: (cid, formData) =>
    request.post(`/api/v1/academic/courses/${cid}/roster/import`, formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }),
  listGroups: (cid) => request.get(`/api/v1/academic/courses/${cid}/groups`),
  createGroup: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/groups`, data),
  renameGroup: (id, name) => request.put(`/api/v1/academic/groups/${id}`, { name }),
  deleteGroup: (id) => request.delete(`/api/v1/academic/groups/${id}`),
  setGroupMembers: (id, userIds) =>
    request.put(`/api/v1/academic/groups/${id}/members`, { user_ids: userIds }),

  // 章节与教学进度
  listChapters: (cid) => request.get(`/api/v1/academic/courses/${cid}/chapters`),
  createChapter: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/chapters`, data),
  updateChapter: (id, data) => request.put(`/api/v1/academic/chapters/${id}`, data),
  deleteChapter: (id) => request.delete(`/api/v1/academic/chapters/${id}`),
  reorderChapters: (cid, ids) =>
    request.post(`/api/v1/academic/courses/${cid}/chapters/reorder`, { chapter_ids: ids }),

  // 补交 / 请假 / 特殊截止时间
  setLatePolicy: (cid, tid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/tasks/${tid}/late-policy`, data),
  setTaskDeadlines: (cid, tid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/tasks/${tid}/deadlines`, data),
  applyLeave: (cid, tid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/tasks/${tid}/leave`, data),
  listLeaves: (cid, params = {}) =>
    request.get(`/api/v1/academic/courses/${cid}/leaves`, { params }),
  myLeaves: (courseId) =>
    request.get('/api/v1/academic/my-leaves', { params: { course_id: courseId || undefined } }),
  reviewLeave: (id, data) => request.post(`/api/v1/academic/leaves/${id}/review`, data),

  // 在线考试与限时测验
  publishExam: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/exams`, data),
  listExams: (cid) => request.get(`/api/v1/academic/courses/${cid}/exams`),
  examDetail: (cid, tid) => request.get(`/api/v1/academic/courses/${cid}/exams/${tid}`),
  myExams: () => request.get('/api/v1/academic/my-exams'),
  startExam: (cid, tid) => request.post(`/api/v1/academic/courses/${cid}/exams/${tid}/start`),
  submitExamAnswer: (cid, tid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/exams/${tid}/submit`, data),
  finishExam: (cid, tid) => request.post(`/api/v1/academic/courses/${cid}/exams/${tid}/finish`),

  // 组卷与题库 Excel 批量导入
  generatePaper: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/papers/generate`, data),
  questionTemplate: (cid) =>
    request.get(`/api/v1/academic/courses/${cid}/questions/template`, { responseType: 'blob' }),
  importQuestionsExcel: (cid, formData) =>
    request.post(`/api/v1/academic/courses/${cid}/questions/import`, formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }),

  // 教学资源
  listResources: (cid, params = {}) =>
    request.get(`/api/v1/academic/courses/${cid}/resources`, { params }),
  addResourceLink: (cid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/resources/link`, data),
  uploadResource: (cid, formData) =>
    request.post(`/api/v1/academic/courses/${cid}/resources/upload`, formData,
      { headers: { 'Content-Type': 'multipart/form-data' } }),
  deleteResource: (id) => request.delete(`/api/v1/academic/resources/${id}`),
  downloadResource: (id) =>
    request.get(`/api/v1/academic/resources/${id}/download`, { responseType: 'blob' }),

  // 课堂签到与课堂互动
  createAttendance: (cid, data) => request.post(`/api/v1/academic/courses/${cid}/attendance`, data),
  listAttendance: (cid) => request.get(`/api/v1/academic/courses/${cid}/attendance`),
  attendanceDetail: (id) => request.get(`/api/v1/academic/attendance/${id}`),
  closeAttendance: (id) => request.post(`/api/v1/academic/attendance/${id}/close`),
  markAttendance: (id, data) => request.post(`/api/v1/academic/attendance/${id}/mark`, data),
  signAttendance: (data) => request.post('/api/v1/academic/attendance/sign', data),
  myAttendance: () => request.get('/api/v1/academic/my-attendance'),
  createInteraction: (cid, data) =>
    request.post(`/api/v1/academic/courses/${cid}/interactions`, data),
  listInteractions: (cid) => request.get(`/api/v1/academic/courses/${cid}/interactions`),
  respondInteraction: (id, answer) =>
    request.post(`/api/v1/academic/interactions/${id}/respond`, { answer }),
  closeInteraction: (id) => request.post(`/api/v1/academic/interactions/${id}/close`),
  interactionResults: (id) => request.get(`/api/v1/academic/interactions/${id}/results`),
}

/**
 * 头像直链（用于 <img src>，不走 axios）。
 * 后端该端点刻意不鉴权：<img> 无法携带 Authorization 头，且头像本身是要展示在成员列表里的公开信息。
 * 未设置头像时后端返回 404，调用方应以 @error 回退为姓名首字母色块。
 */
export const avatarUrl = (userId) =>
  userId ? `/api/v1/profile/avatar/${userId}` : ''
