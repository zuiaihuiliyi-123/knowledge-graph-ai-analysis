# 教学管理与教务业务演化报告（成员 C）

> 本轮演化把系统从「课程 + 成员 + 题库 + 课后练习」推进为覆盖高校日常教学全流程的学习管理平台。
> 起点为 `c959f63`（完善高校教学工作台、作业管理与个性化学习），本轮完成后 Alembic 处于 `0007_academic`。
> 功能与接口速查见 [docs/教学管理与教务业务.md](docs/教学管理与教务业务.md)；本文为独立文档，记录演化过程、设计取舍、验证结果与边界。
>
> **修订（v1.1）**：按产品调整，教师端不提供班级管理能力——`/api/v1/academic/classes*` 接口与教师端班级管理界面已移除，发布/考试范围仅保留 `ALL / GROUP / STUDENTS`；教学管理已并入「课程管理」（`/teacher?tab=academic&course_id=…`，课程卡片「进入课程」直接进入教学管理），仅针对单门课程的课程班（本课程名单与分组）运作；原「课程文档」上传与「上传文件资源」合并——统一在「教学管理 → 教学资源」上传课程文档（同时作为教学资源与图谱来源），旧 `tab=documents` 链接重定向到教学管理。`t_class` / `t_class_member` 表仅保留兼容旧库，不再有接口读写。下文涉及班级管理与分离上传的原始设计描述保留作演化记录，实际能力以本次修订为准。

## 1. 演化起点与缺口

`c959f63` 时系统已具备：用户与多租户、课程与成员审批、协作教师、五类题型题库、发布快照、改分审计、催交、订正、学期成绩册（仅 `t_grade_plan` 的学期文本与权重）、消息中心、公告、知识点掌握度与先修路径、Alembic 迁移与 MySQL/SQLite 双后端。

对照成员 C 任务清单，缺口集中在「教务语义」：

| 维度 | 演化前 | 缺口 |
|---|---|---|
| 组织 | 课程只有一份泛化名单（已通过审核的学生） | 无班级、无分班、无学生分组；名单只能逐个通过加课码/邀请加入 |
| 名单流转 | 无批量导入导出 | 学期初录入 30–60 名学生只能手工操作 |
| 发布时间 | 作业只发全体已通过学生（定向补练只按个人） | 不能按班级/分组发布 |
| 时间维 | 无学期实体；平台管理员有治理归档，但教师无法按学期归档课程 | 无「当前学期」概念，课程不能进入只读冻结态 |
| 教学组织 | 文档按知识图谱组织，无教学章节 | 无章节与教学进度 |
| 截止规则 | 只能整份作业延长截止时间 | 无补交、无请假、无学生级特殊截止时间 |
| 考试 | 只有不限时课后练习 | 无限时考试/测验，无作答计时与超时交卷 |
| 题库 | 仅支持从文档解析生成题目候选后导入 | 无 Excel 批量导入、无按条件组卷 |
| 资源 | 文档用于图谱抽取，不算教学资源 | 无课件/教案/外链等教学资源管理 |
| 课堂 | 无 | 无签到、无课堂互动 |

演化路线：**新增独立「教务/教学管理」域（`/api/v1/academic`），复用既有任务、快照、作答、批改内核，而不是另造一套平行系统。**

## 2. 任务完成对照

| 优先级 | 任务 | 演化后能力 | 落点 |
|---|---|---|---|
| P0 | 学生名单管理与分组（仅本课程课程班） | 名单按姓名/学号/用户名搜索（只含本课程已通过学生）；学生分组管理（复用为发布对象）。v1.1 起教师无班级管理权限，班级 CRUD/分班已移除 | `t_study_group` / `t_study_group_member` |
| P0 | Excel 学生名单批量导入、导出 | 模板下载；按用户名/学号识别学生：已存在则复用账号，不存在则自动建号（随机初始密码仅返回一次、强制首次改密）；逐行回报跳过原因；导出 xlsx（模板与导出均不含班级列） | `/roster/import`、`/roster/export`、`/roster/template` |
| P0 | 作业按学生分组发布 | 发布作业/考试时选择 `ALL / GROUP / STUDENTS` 范围（v1.1 移除 `CLASS`），发布时解析为名单冻结进 `t_task_student`；详情页/学生端沿用既有收交与作答体系 | `t_study_task.target_scope / target_ids` |
| P0 | 学期管理与课程归档 | 租户内学期 CRUD、设为当前学期；课程归属学期；课程归档后教师侧新增/修改类操作（发布、补交策略、特殊截止、章节、资源、签到、互动、班级/分组等）返回 4009（只读），仍可调整学期归属与取消归档 | `t_term`、`t_course.term_id / teaching_archived_at` |
| P0 | 课程章节及教学进度管理 | 章节增删改、排序、计划完成日期、状态（未开始/进行中/已完成）、进度 0–100；完成自动记完成时间 | `t_chapter` |
| P1 | 学生补交、请假及特殊截止时间设置 | 作业级补交策略（开关 + 最晚补交时间，缺省截止后 7 天）；学生级特殊截止时间优先于任务统一截止；学生提交请假、教师批准/拒绝，批准即写入该生特殊截止时间；补交记录标记 `late=1` | `t_task_leave`、`t_task_student.due_ts`、`t_study_task.allow_late / late_due_ts`、`t_study_task_answer.late` |
| P1 | 在线考试与限时测验 | 考试（EXAM）/限时测验（QUIZ）独立于普通作业：开放起止时间 + 限时；从开始作答起计时，`deadline_ts = min(开始 + 限时, 任务截止)`；服务端校验截止，超时自动交卷（TIMEOUT）；客观题即判、主观题走既有批改台；成绩随批改实时更新 | `t_exam_attempt`、`exam_service.py` |
| P1 | 题库批量导入与试卷组卷 | Excel 模板 + 批量导入（单选/多选/判断/填空/简答，校验后跳过并回报，课程内按题干去重）；按题型配额 + 难度区间 + 知识点随机组卷，返回缺口统计，可直接发布为作业或考试 | `/papers/generate`、`/questions/template|import` |
| P1 | 教学资源管理 | 文件上传（≤50 MB，落 `UPLOAD_DIR/teaching_resources/{course_id}`）与外链；可按章节、分类管理；课程成员可读可下载，上传/删除仅课程教师 | `t_teaching_resource` |
| P2 | 课堂签到与课堂互动 | 6 位签到码限时签到（可直接输入码或点名单），教师可补签/请假/缺勤、结束签到；投票（2–8 选项）与简答互动，学生可提交/改答，教师查看实时统计（结果按需刷新） | `t_attendance_session` / `t_attendance_record` / `t_interaction` / `t_interaction_response` |

## 3. 数据模型演化

### 3.1 新增表（13 张，迁移 `0007_academic`）

```
学期：t_term
分组：t_study_group、t_study_group_member
（已废弃：t_class、t_class_member —— v1.1 起保留兼容表、无接口读写）
章节：t_chapter
资源：t_teaching_resource
请假：t_task_leave
考试：t_exam_attempt
签到：t_attendance_session、t_attendance_record
互动：t_interaction、t_interaction_response
```

全部写入 `_SCHEMA_SQL` 并复用 `_ensure_schema_tables`，不复制第二份 DDL；SQLite / MySQL 由 `dialect` 层统一翻译。

### 3.2 既有表补列（4 张表，13 列，全部可空或带默认值）

| 表 | 新增列 | 语义 |
|---|---|---|
| `t_study_task` | `kind`、`start_ts`、`duration_min`、`allow_late`、`late_due_ts`、`target_scope`、`target_ids`、`chapter_id` | 作业类型、考试窗口与限时、补交策略、发布范围、关联章节 |
| `t_task_student` | `due_ts` | 学生级特殊截止时间（优先于任务截止） |
| `t_study_task_answer` | `late` | 补交提交标记 |
| `t_course` | `term_id`、`teaching_archived_at`、`teaching_archived_by` | 学期归属、教师级归档（与平台治理 `governance_status` 分开） |

迁移路径：
- `SQLDatabase._migrate_academic()` 幂等：新表走 `_ensure_schema_tables`，旧列缺才 `ALTER TABLE`（SQLite 查 `PRAGMA`，MySQL 查 `information_schema`），补 `idx_study_task_kind` / `idx_course_term`。
- 旧库（无 `alembic_version`）在 `_legacy_migrate_steps` 中同样调用；新库经 `0001_baseline` 后顺序执行到 `0007_academic`。
- `backend/scripts/migrate_sqlite_to_mysql.py` 已登记 13 张新表的复制顺序与自增主键。
- 在本地真实 `app.db` 副本上验证迁移：revision 升到 `0007_academic`，13 张新表与 `t_study_task` 新列均已就位，原有 2 门课程数据保留。

## 4. 关键设计与取舍

**4.1 复用任务内核，考试只加计时层。** 考试/测验仍写入 `t_study_task`（`kind=EXAM/QUIZ`），复用发布快照 `t_task_paper`、作答表 `t_study_task_answer`、订正/批改/易错分析；新增的只有 `t_exam_attempt`（一人一次尝试、`started_at`、`deadline_ts`、状态、成绩）。这样考试不产生第二套题库/作答/批改链路，原有教师批改台、作业报告、错题本可继续工作。

**4.2 普通作业与考试隔离。** 学生工作台的「今日学习」只列 `HOMEWORK`；普通提交接口 `practice/submit` 拒绝 `EXAM/QUIZ` 任务，必须经 `/exams/{id}/start → submit → finish` 并在作答截止前提交，避免用普通交作业接口绕过限时。

**4.3 截止时间规则。** 有效截止 = 学生特殊截止（`t_task_student.due_ts`，若设置）> 任务统一截止；开启补交后，超过有效截止但未超 `late_due_ts`（缺省 = 有效截止 + 7 天）仍可提交并记 `late=1`；请假批准直接写回该生特殊截止时间，不改变其他学生。普通任务的提交校验从「SQL 固定比 `t.due_ts`」下移到 `add_answer_record` 内按上述规则判定，仍与原作答写入同事务，防重复提交的约束不变。

**4.4 归档语义分开。** 平台治理的 `governance_status='archived'` 继续只服务管理员；教师级「学期归档」使用独立列 `teaching_archived_at`。归档后课程对教师侧新增/修改保持只读（发布作业/考试、补交策略、特殊截止、请假审批、章节、资源、分组、签到、互动均被拦截），已有作业/考试的学生作答与历史数据访问保留；调整学期归属与取消归档仍可用。取消归档即恢复，不修改课程可见性（`status` / `is_public` / 治理状态不受影响）。

**4.5 权限与租户复用。** 教务接口不新增权限体系：管理类统一 `Permissions.require_course_manage`（创建者/协作教师），内容类统一 `require_course_content`（创建者/协作教师/已通过学生）；按 id 访问的分组、章节、资源、请假、考试、签到、互动均先回查所属课程再判权限；学期按 `tenant_id` 隔离；归档拦截统一由 `academic_service._active()` 抛出 4009。

**4.6 Excel 名单导入的安全取舍。** 识别顺序：用户名 → 学号（`t_user_profile.student_no`）；同名/同学号冲突、非学生账号、停用账号、用户名与学号不一致均跳过并回报行号与原因，不静默合并。新建学生账号使用随机初始密码（`secrets.token_urlsafe(6)`），仅在本次响应返回一次，置 `must_change_password=1`；口令哈希沿用现有 `hash_password`。导入成员来源记为 `join_source='import'`（枚举中已有）。所有行默认进入「已通过」名单，与教务导入语义一致。

**4.7 组卷不落库模板。** 组卷按题型配额先抽、剩余名额从全池补足，候选不足如实返回 `shortfall`；结果只用于预览与一键发布为作业/考试，不新增试卷模板表，避免与「发布时冻结快照」的既有口径重复存储。

**4.8 资源存储口径。** 文件落在 `UPLOAD_DIR/teaching_resources/{course_id}/{uuid}_{原文件名}`，数据库存相对路径（换机器/换盘符可用），下载经 `FileResponse` 并沿用课程内容权限；列表响应剔除 `file_path`，单文件上限 50 MB。

## 5. 变化规模

- 后端新增：`api/academic.py`（56 个路由，统一 `/api/v1/academic`；v1.1 移除 6 个班级接口后）、`services/academic_service.py`、`services/exam_service.py`、`db/repositories/academic.py`、迁移 `0007_academic.py`、测试 `tests/test_academic.py`。
- 后端修改：`study.py`（发布范围/补交/章节/归档拦截）、`practice.py`（截止与补交判定、考试尝试校验、`late` 标记）、`study.py` 仓储（`study_tasks` 新增 kind/范围/特殊截止字段与过滤）、`study_service.py`（有效截止、补交窗口、状态计算）、`coursework.py` / `teaching_service.py`（成绩册与工作台只统计 `HOMEWORK`）、`schema.py`、`migrations.py`、`database.py`、`main.py`、`requirements.txt`（`openpyxl==3.1.5`、`et-xmlfile==2.0.0`）、`migrate_sqlite_to_mysql.py`。
- 前端新增：`views/AcademicView.vue`（嵌入课程管理的教学管理：7 个标签页：学期与归档 / 名单与分组 / 章节进度 / 作业与考试 / 组卷与题库导入 / 教学资源 / 课堂签到与互动）、`views/StudentAcademicView.vue`（学生端：我的考试（倒计时作答/交卷）、课堂签到与互动、作业请假）。
- 前端修改：`App.vue`（移除独立「教学管理」菜单，学生「考试与课堂」保留）、`views/TeacherView.vue`（新增 `academic` 标签，接收 `course_id`，课程卡片与课程上下文栏提供「教学管理」跳转）/ `MyCourseGrid.vue` / `TeacherDocumentsTab.vue`、`router/index.js`（旧 `/teacher/academic` 重定向到 `/teacher?tab=academic`）、`api/index.js`（教务 API 封装）。
- 文档：新增 [docs/教学管理与教务业务.md](docs/教学管理与教务业务.md)（表结构 / 接口 / 入口 / 测试）；本报告为仓库根目录下的独立演化报告，未纳入 `docs/` 文档索引。

## 6. 验证结果

| 项目 | 结果 |
|---|---|
| 后端完整 pytest 套件 | **359 passed**（合并远程提交后含远程新增用例；其中本模块 `test_academic.py` 14 个集成用例），零外部依赖、临时 SQLite |
| 新增用例覆盖 | 学期 CRUD/课程归属/归档拦截与恢复；名单与分组（班级接口已移除断言）；名单 Excel 导入（新建账号可登录、冲突跳过）与导出；章节进度/排序/非法值；按分组/指定学生发布与名单隔离、按班级发布被拒绝；补交与特殊截止时间；请假申请/审批/拒绝/重申；在线考试全流程（开始、提交、重复提交拒绝、交卷、超时自动交卷、权限隔离）、批改后成绩实时更新；组卷配额/缺口/非法参数；题库 Excel 导入及去重/跳过；教学资源上传/下载/链接/越权；签到码/补签/结束；投票与简答互动；角色越权边界 |
| 真实数据迁移验证 | 复制本地 `app.db` 后执行 `init_tables()`：revision 为 `0007_academic`，新表与新列齐全，原 2 门课程保留 |
| 静态检查 | 后端 `ruff check .` 通过；前端 `npm run lint` 0 error（3 条既有未使用变量警告，非本次文件） |
| 前端构建 | `npm run build` 成功（含两个新页面 chunk；保留既有大分包体积提示） |
| 未覆盖项 | 未在真实 MySQL / Neo4j / 在线模型环境联调；两个新页面未做 Playwright 浏览器端到端与真机/大班压测；未做截图走查 |

## 7. 已知边界与后续演化方向

1. **考试防作弊**：当前仅服务端计时与作答截止校验，未做题目乱序、切屏检测、摄像头监考、断线续时策略；`duration_min` 上限 600 分钟。
2. **成绩口径**：考试总分为「已判分作答得分之和 ÷ 题目数」（每题百分制、等权），待批主观题在批改前按 0 计入，批改后实时重算；考试暂不进入既有学期加权成绩册（`gradebook` 仍只统计 `HOMEWORK` 任务）。
3. **通知链路**：请假、考试发布、签到、互动暂未接入 `learning_hub` 消息流/公告/截止提醒；学生端通过手动刷新或进入页面看到最新状态。
4. **实时性**：课堂互动与签到无 WebSocket/轮询推送，结果需刷新查看；签到为 6 位数字码，无定位/二维码/防代签。
5. **学期粒度**：学期为租户级共享，未做学年/学院层级与权限分级；课程只能归属一个学期；课程归档不等同于平台治理归档，不改变发现页/加课可见性。
6. **资源与题库导入**：教学资源无版本、回收站与容量配额；题库导入仅支持 `.xlsx`（模板列固定），组卷结果为即时生成、不保存为可复用的试卷模板。
7. **组织粒度（v1.1）**：教师端不提供行政班级管理；教学管理只作用于单门课程的课程班（本课程已通过名单 + 课程内分组），不影响其他课程或行政班。若后续确需行政班级管理，应由教务管理员角色独立实现，不再下放给任课教师。
8. **下一步建议**：① 将考试/作业事件接入消息中心与学期加权成绩册；② 新页面补齐 Playwright 端到端与真实 MySQL 联调；③ 按需增加签到二维码/防代签、互动实时推送；④ 试卷模板保存与复用；⑤ 教师在课程管理内直接完成教学管理与布置作业的路径已打通，可继续优化移动端体验。
