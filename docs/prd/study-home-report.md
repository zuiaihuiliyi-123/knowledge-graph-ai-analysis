# 学生个人学习工作台开发完成报告

> 本文记录上一阶段。发布范围、题库快照、通知、订正与计分以[高校作业管理功能升级报告](coursework-report.md)为准。

学生登录后默认进入「今日学习」。临近截止的练习放在首位，学生能从下一道未提交的题开始。首页继续保留课程中心、学习总览和学习空间入口，教师和管理员的默认首页保持原样。

[桌面端实测截图](pilot-evidence/study-home.png) · [手机端实测截图](pilot-evidence/study-home-mobile.png) · [手机答题实测截图](pilot-evidence/study-home-question.png)

截图使用独立测试库的虚构师生、课程和成绩，生产界面按登录账号加载。

## 一、师生如何使用

1. 教师在「题库管理」选课，勾选 1 至 50 道已启用的题目，点「布置练习」，填写名称和截止时间并发布。若需撤回，进入「已布置的练习」。撤回后保留已有作答和批改记录。
2. 学生登录或点击「今日学习」，从跨课程待办中选择「开始练习」或「继续第 N 题」。每题提交后保存，客观题即时反馈，填空题和解答题进入原有教师批改流程。
3. 教师完成批改后，学生回到工作台或点击刷新即可看到未读标记。点开反馈能核对原题、自己的作答、单题得分和评语。
4. 学生用「补练」直接重做近期错题，或从「继续学习」回到上次的阅读位置。对已建图的资料，可以进入对应文档的知识图谱和助教问答。

## 二、首页决策与边界

| 场景 | 系统行为 |
|---|---|
| 首次登录、尚未加课 | 引导输入加课码或查看申请，避免显示虚构的任务和进度。 |
| 多门课有练习 | 所有可交练习按截止时间升序排列。首项突出显示，24 小时内截止的时间加以强调。已完成、已截止或题目不可用的练习保留在「全部练习」。 |
| 没有待交练习 | 依次推荐查看未读反馈、补练、继续阅读或打开资料、进入课程中心。 |
| 继续学习 | 优先展示本机最近读过、当前仍有权限访问的最多 3 份资料。无阅读记录时展示最近 3 份已解析资料。按阅读器已有记录显示页码或百分比。 |
| 教师反馈 | 展示最近 50 条待批改或教师已批改的单题记录。「消息」只统计其中未读的已批改反馈。 |
| 建议复习 | 按课程、资料及主知识点取最近 3 次已判分作答，未关联知识点时按题统计。最近一次答错或这几次中至少错 2 次才推荐，最多 6 项。补练重做该组最近的错题，按自主练习记录。 |
| 外部服务异常 | 工作台从关系库读取。图库离线时阅读器仍能取回已有的知识点学习记录，无法计算的图谱总量和掌握比例返回空值。图谱内容与生成式问答仍依赖相应服务。 |

本次按高校日常课后练习设计。所有当前有课程内容权限的学生都能看到该课发布的练习，包括后来获批加课的学生。每名学生每题限提交一次，只有已提交内容保存在服务端，未提交草稿不会跨页面保存。截止由服务端校验。自由练习和补练不会改变课后练习完成数。

练习引用现有题库，修改题目会影响后续作答。停用或删除题目会让尚未完成的练习暂不可作答，教师可以撤回并重新发布。现阶段未冻结试卷版本，也未生成整份作业的总评成绩，不宜直接用于正式考试。阅读位置和反馈已读状态按账号保存在本机浏览器，换浏览器后不会同步。

## 三、代码变更清单

| 区域 | 主要文件与改动 |
|---|---|
| 学生入口与导航 | [App.vue](../../frontend-vue/src/App.vue)、[router/index.js](../../frontend-vue/src/router/index.js) 及 LoginView、RegisterView、ChangePasswordView 统一学生首页路由 `/course-center/today`。手机端采用抽屉导航。首页按资料提供助教入口，去掉遮挡按钮的悬浮球。 |
| 工作台 | [StudyHomeView.vue](../../frontend-vue/src/views/StudyHomeView.vue)、[useStudyHome.js](../../frontend-vue/src/composables/student/useStudyHome.js)、StudyArtwork.vue、study-home.css 实现跨课待办、续读、反馈、补练、失败重试、无课程引导及响应式排版。DocumentReaderView 支持直接返回工作台。 |
| 练习与发布 | [StudySessionDialog.vue](../../frontend-vue/src/components/student/StudySessionDialog.vue) 与 StudentPracticeTab 复用 QuestionAnswerFields 的五种题型控件。[StudyTaskPublisher.vue](../../frontend-vue/src/components/teacher/StudyTaskPublisher.vue) 接入 TeacherQuestionsTab，支持发布、查看与撤回。前端 api/index.js 新增对应请求。 |
| 接口与权限 | [api/study.py](../../backend/app/api/study.py)、[study_service.py](../../backend/app/services/study_service.py)、[repositories/study.py](../../backend/app/db/repositories/study.py) 通过 main.py 和 db/database.py 注册。按角色、租户、课程成员及本人身份限定数据范围。 |
| 作答与进度 | api/practice.py、schemas/practice.py、[question_service.py](../../backend/app/services/question_service.py)、[repositories/practice.py](../../backend/app/db/repositories/practice.py) 为原提交接口增加可选 `task_id`，作答和进度关联在同一事务中写入。拒绝重复、超时、撤回后提交和不属于该练习的题目。[learning_service.py](../../backend/app/services/learning_service.py) 处理图库不可用时的阅读进度查询。 |
| 数据库 | [0004_study_tasks.py](../../backend/migrations/versions/0004_study_tasks.py)、db/schema.py、db/migrations.py 及 scripts/migrate_sqlite_to_mysql.py 增加练习、题目顺序和提交关联三张表，沿用外键级联清理。 |
| 验证 | 新增 [test_study_home.py](../../backend/tests/test_study_home.py) 和 [study-home.spec.ts](../../frontend-vue/tests/study-home.spec.ts)。更新 test_unit_tenancy.py 的迁移版本断言，以及 course-center.spec.ts 的学生落点、弹窗按钮和标题定位，并限定测试清理范围。 |

## 四、验证结果

| 项目 | 结果 | 覆盖范围 |
|---|---|---|
| 后端 pytest | 299 项通过，1 条依赖弃用警告 | 包括 5 项新增集成测试，覆盖续答、评分、重复提交、截止、撤回、权限隔离、删除级联、迁移和图库离线。 |
| 工作台 Playwright | 7 项通过 | 模拟业务接口，验证角色首页、图谱及助教链接、续答与补练分离、反馈已读、空状态与重试、推荐顺序、截止和失效状态，以及 360、390、430 像素宽度。 |
| 注册及课程中心 Playwright | 3 项注册相关、8 项课程中心测试通过 | 在隔离服务上验证注册和登录入口、教师建课、加课、审核、进入课程与退课。 |
| 本地前后端联调 | 通过 | 用 Chromium 与临时 SQLite 服务验证教师发布及撤回、五种题型、刷新续答、查看待批和 85 分评语、独立补练、原有自由练习以及跨课程 TXT 续读。 |
| 静态检查与打包 | Ruff 通过，ESLint 0 错误、4 条警告，Vite 生产构建通过 | 仍有存量代码警告和构建体积提示。 |

浏览器与接口联调使用临时 SQLite 库及测试账号。未迁移现有业务库，未连接真实 MySQL、Neo4j 或外部模型。MySQL 仅检查建表语句生成，知识图谱和助教覆盖入口与上下文传递，未验证线上图谱内容及回答质量。手机测试采用 Chromium 模拟视口，尚未覆盖实体设备。

## 五、试点部署注意事项

部署前备份关系库。后端初始化按现有迁移机制升级至 `0004_study_tasks`，再使用配套前端构建。迁移只支持升级，如需回退应恢复备份。既有自由练习不会自动转成教师布置的任务，需由教师发布第一份练习。首轮建议用一门测试课走完发布、分段提交、批改、查看反馈和补练，再开放给班级。
