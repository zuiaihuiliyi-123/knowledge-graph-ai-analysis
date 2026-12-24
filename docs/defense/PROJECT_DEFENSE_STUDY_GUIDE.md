
# 软件项目答辩复习与问答应对指南

> **项目**：基于 AIGC 的课程知识图谱智能构建与学习导航系统（A10 服务外包大赛）
> **文档版本**：v1.0（2026-11-14）
> **适用对象**：需要独立应对软件项目答辩的参赛成员，尤其是**没有参与全部模块开发**的同学
> **事实依据**：当前工作区真实代码、`docs/` 文档、`backend/eval_data/` 评测结果、`materials/` 答辩材料
> **使用原则**：先理解，再记忆；先讲结论，再讲证据；不会就说不会，但要说清楚“它是什么、为什么存在、和谁交互”。

---

## 阅读前必读：本指南的证据标记与三条铁律

### 证据标记

本文所有关键结论都尽量标注来源。为了让你在答辩前快速判断“这句话能不能说”，全文使用以下标记：

| 标记 | 含义 | 答辩时怎么用 |
|---|---|---|
| ✅ **代码确认** | 已对照当前工作区代码 | 可以放心讲，最好能说出文件/函数名 |
| 📄 **文档口径** | 来自项目报告、讲稿、评测文档 | 可以讲，但要说明“报告里的口径” |
| ⚠️ **需确认/存在冲突** | 文档与代码不一致，或当前分支没有对应实现 | **答辩前必须找团队确认**；未确认前不要当既定事实讲 |
| 🧭 **规划/未实现** | 设计目标、待补实验、未来工作 | 必须用“计划/下一步/目前没做”表述，不能说成已实现 |
| 🔬 **第三方能力** | DeepSeek、bge-m3、Neo4j、G6、numpy 等 | 要明确是“调用/集成”，不要包装成自研算法 |

### 三条铁律

1. **不背不存在的东西。** 评委最常见的杀手问题是“这个功能在代码哪里？能演示吗？”。凡是本指南标 ⚠️ 或 🧭 的内容，先确认再讲。
2. **严格区分“自研”和“集成”。** 本项目的真实技术含量是：**LLM + Prompt 工程 + 工程规则 + 评测体系 + 业务闭环**。大模型、图数据库、向量模型、可视化库都是第三方能力。把第三方说成自研，是答辩大忌；把工程闭环讲透，反而更能得分。
3. **主动披露局限比掩盖更加分。** 本项目最难得的不是“F1 有多高”，而是团队自己发现并公开了“玩具数据 0.93 不可信、真实章节只有 0.16、封存集只有 0.30–0.56、六文档 D5/D6 不达标”。这套评测纪律本身就是亮点。

### 当前版本口径（非常重要）

当前工作区代码中的抽取 Prompt 版本是 **v1.8**（`backend/eval_config.py:26` `PROMPT_VERSION = "v1.8"`），`knowledge_extractor.py` 中没有任何 v1.9/v1.9.1 的化学规则代码。⚠️

`docs/知识抽取准确率测试报告_六文档答辩版.md` 中的 **v1.9.1 结果（六篇均值 0.8263）来自当时的一份 Prompt 变体**，当前工作区只在未跟踪目录 `.dsh_tmp/v19_prompt_backup/` 与 `backend/eval_data/report6/v19_prompt.patch` 中能找到痕迹。✅（已检索确认）

**答辩前必须做的一件事**：确认演示机/提交代码里到底是不是 v1.9.1。

- 如果是：把 v1.9.1 的 Prompt 合并回 `knowledge_extractor.py`，并重新跑一次小样本确认可复现。
- 如果不是：答辩口径统一用 **v1.8 六文档无偏复测**（均值 0.7168 / pooled 0.7635），把 v1.9.1 作为“改进实验”讲，**不能说成当前系统默认能力**。

同样需要注意，`materials/决赛答辩讲稿_v2.md` 和 `决赛答辩PPT_v2.pptx` 的部分数字已过时（讲稿仍写 22 张表、v1.5、41 秒、temperature=0），而当前代码/最新报告是 24 张表、v1.8、最新 4 文档最大 11.37 秒、评测温度 0.3。⚠️ 答辩前必须统一口径。

---

## 目录

- [第一章 项目整体认识](#第一章-项目整体认识)
- [第二章 软件架构与核心业务流程](#第二章-软件架构与核心业务流程)
- [第三章 技术栈与技术选型](#第三章-技术栈与技术选型)
- [第四章 各功能模块详解](#第四章-各功能模块详解)
- [第五章 不熟悉模块专项学习](#第五章-不熟悉模块专项学习)
- [第六章 核心算法与技术原理](#第六章-核心算法与技术原理)
- [第七章 数据库与数据流转](#第七章-数据库与数据流转)
- [第八章 前后端交互与接口机制](#第八章-前后端交互与接口机制)
- [第九章 项目亮点与创新点](#第九章-项目亮点与创新点)
- [第十章 项目不足与改进方向](#第十章-项目不足与改进方向)
- [第十一章 高频答辩问题与参考答案](#第十一章-高频答辩问题与参考答案)
- [第十二章 深入追问与挑战性问题](#第十二章-深入追问与挑战性问题)
- [第十三章 个人贡献与答辩表达](#第十三章-个人贡献与答辩表达)
- [第十四章 答辩前快速复习清单](#第十四章-答辩前快速复习清单)
- [附录](#附录)

---

# 第一章 项目整体认识

## 1.1 一句话定位

> **把课程文档自动变成可看、可问、可练、可导航的知识图谱。**

完整链路：

```
课程文档（PDF/DOCX/TXT/MD）
    → 文档解析
    → 按 6000 tokens 分块（400 tokens 重叠）
    → DeepSeek 抽取知识点与四类关系
    → Neo4j 知识图谱
    → 图谱可视化 / 人工校对
    → RAG 智能问答
    → 学习路径推荐
    → 题库练习与学情监测
```

这条链路的三个关键词是：**自动化构建**、**可追溯校验**、**学习闭环**。

## 1.2 项目解决了什么问题

### 三个真实痛点

1. **建图贵、建图慢。** 传统课程知识图谱依赖教师或领域专家逐章梳理实体和关系，一门课动辄上百个知识点，普通课程根本覆盖不了。
2. **建完用不上。** 很多知识图谱停留在“展示页”，没有和问答、学习路径、练习题打通，学生看完图还是不知道怎么学。
3. **课程内容是非结构化的。** 教材、课件、教案大多是 PDF/Word，知识点分散，学生只能线性阅读。

### 本项目的主张

把知识图谱的构建门槛从“**专家标注**”降低到“**上传一份文档**”，并且让图谱直接服务于三件事：

- 学生问问题 → 基于本课程图谱的 RAG 回答，带来源；
- 学生不知道下一步学什么 → 沿 `PRECEDES` 前置关系推荐；
- 教师想检验学习效果 → 题库、自动标注知识点、客观题自动判分、主观题教师批改。

## 1.3 目标用户与使用场景

| 角色 | 典型场景 | 系统提供什么 |
|---|---|---|
| **高校教师** | 上传教材/课件 → 自动生成图谱 → 人工校对 → 分享学生 → 看学情 | 课程管理、文档上传、图谱编辑、题库、批改、学情监测 |
| **高校学生** | 加入课程 → 读文档/看图谱 → 标记掌握 → 按路径学习 → 提问/练习 | 课程中心、阅读器、图谱浏览、RAG 问答、路径、练习、错题本 |
| **教学管理者/管理员** | 多课程治理、用户管理、资源清理、运行监控、知识融合审核 | 管理后台、审计日志、系统监控、融合工作台 |

### 明确的能力边界（答辩时主动说，能避免被追问）

- 只做**单门课程内**的知识组织，**不做跨课程知识融合**；不同课程的同名知识点相互独立。
- 扫描版 PDF（没有文本层）**无法解析**，系统会明确失败，不引入 OCR。
- 依赖外部大模型 API，**必须联网**；不做“完全离线”“数据不出校”的承诺。
- 主观题目前**教师人工批改**，不做 LLM 自动批改。
- 题库导入是**规则解析**，不是让 LLM 自由出题。

## 1.4 核心功能地图

### 教师端

| 功能 | 实现位置 | 说明 |
|---|---|---|
| 创建课程、加课码、邀请、成员审批 | `api/courses.py`、`api/course_members.py`、`services/member_service.py` | 8 位加课码，剔除易混淆字符 |
| 单/批量上传文档 | `api/documents.py`、`services/document_service.py` | PDF/DOCX/TXT/MD，≤50MB，批量≤20 |
| 解析 + 抽取 + 入图 | `services/document_parser.py`、`knowledge_extractor.py`、`kg_manager.py` | 后台上传 + 轮询进度 + 断点续跑 |
| 图谱查看与编辑 | `api/graph.py`、`services/kg_manager.py` | 节点/关系增删改，手动节点 `is_manual` |
| 题库 CRUD、文档导入、自动标注 | `api/questions.py`、`question_service.py`、`question_importer.py`、`kp_labeler.py` | 五种题型；导入先预览再提交 |
| 主观题批改 | `api/grading.py`、`services/grading_service.py` | 单题/批量，分数 0–100，≥60 记答对 |
| 学情监测 | `api/teacher.py`、`services/teacher_service.py` | 学生进度、掌握数、收藏数 |

### 学生端

| 功能 | 实现位置 | 说明 |
|---|---|---|
| 课程中心 | `CourseCenterView.vue`、`api/courses.py` | 我的课程、发现课程、加课码、邀请 |
| 文档阅读 | `DocumentReaderView.vue` + `components/reader/*` | PDF 用 pdfjs-dist，DOCX 用 docx-preview |
| 图谱浏览 | `GraphCanvas.vue` | G6 v5，树图/环图/网图/个性化 |
| RAG 问答 | `api/qa.py`、`services/qa_service.py` | 同步 + SSE 流式，返回 `sources` |
| 学习路径 | `api/learning_path.py`、`path_recommender.py` | 下一步、目标路径、前置查询 |
| 练习 | `api/practice.py`、`question_recommender.py`、`question_recall.py` | 随机/智能推荐/分层组卷 |
| 学习记录/收藏 | `api/learning.py`、`api/favorites.py` | 标记掌握、收藏知识点 |

### 管理端

| 功能 | 实现位置 | 说明 |
|---|---|---|
| 工作台 | `api/admin.py`、`admin_service.py` | 用户/课程/文档/节点/关系概览 |
| 用户管理 | 同上 | 启停、改角色、重置密码、删除 |
| 课程治理 | 同上 | 下架/恢复/归档/关闭/重开/转移 |
| 资源与任务监控 | 同上 | 文档删除、抽取任务状态 |
| 系统监控 + 审计日志 | 同上 | 内存指标、组件探测、只追加审计 |
| 知识融合 | `api/admin_fusion.py`、`services/fusion/*` | 候选扫描、人工审核、Dry Run、应用、撤销 |

## 1.5 赛题指标对照（诚实版）

| 赛题/计划要求 | 当前真实口径 | 证据 | 结论 |
|---|---|---|---|
| 支持 ≥2 种文档格式 | **PDF/DOCX/TXT/MD 4 种** | `document_parser.py`、`t_document.file_type` CHECK | 超过 |
| 单章 ≥20 个知识点 | 六文档 Gold 实体最少 38 | `docs/知识抽取准确率测试报告_六文档_v1.8.md` §1.1 | 超过 |
| ≥3 类关系 | **4 类**：CONTAINS / PRECEDES / RELATED_TO / APPLIES_TO | `core/database.py:26` | 超过 |
| 知识抽取准确率 ≥70% | **六文档 v1.8 无偏复测：均值 0.7168 / pooled 0.7635；人工抽样关系 94/100** | 六文档 v1.8 §3、§5 | **整体达标，但逐篇 D5/D6 只有 0.36–0.38，必须主动披露** |
| 图谱缩放/拖拽/点击 | 已实现 | `GraphCanvas.vue` | 达标 |
| 知识点详情 | 已实现名称/类别/描述/关系/证据；“原文可追溯”目前是**分块级证据 + 阅读器联动**，不是字符级定位 | `database.py` 节点属性、融合报告 §3.6 | 基本达标，表述要谨慎 |
| 学习路径推荐 | 已实现下一步/目标路径/前置查询；无 PRECEDES 时降级 CONTAINS | `path_recommender.py` | 功能达标；PRECEDES 质量评测仍薄弱 |
| 教师手动修正 | 已实现节点/关系增删改 | `api/graph.py` | 达标 |
| ≥2 门独立课程 | 六文档覆盖 3 门：数据结构、物理、化学 | 六文档 v1.8 §1.1 | 超过 |
| 智能问答 | 21 题：课内 20/20、边界 1/1 拒答；top-3 命中率 95%/90%（历史口径，依赖原始 doc 4 图谱） | `docs/问答测试集.md` §五 | 功能达标；**没有做纯 LLM / 关键词 / 向量 RAG 三组基线对比** 🧭 |
| 文档解析+抽取 ≤60 秒 | 最新 4 份文档均值 6.74–10.81s，最大 11.37s | `docs/系统使用说明文档.md` §5.4 | 达标；旧的“41 秒”是早期单样本，已过时 ⚠️ |
| 普通电脑运行 | 本地一键启动可用；**仓库没有 Dockerfile** | `scripts/start.py`、`docs/外网访问指南.md` | 本地达标；Docker 是规划 🧭 |

> ⚠️ **数据作用域提醒**：问答的 20/20、top-3 95%/90% 依赖原始 `course 5 / document 4` 图谱；当前 live 的 course 5 只有 doc 100/128，而 `test_qa_testset.py` 仍硬编码 doc 4，直接复跑会检索为空。答辩前需恢复原始图谱或改 doc_id，详见 5.4.8。

### 答辩时的推荐表述

> “我们的准确率口径分三层：第一层是开发集，第 7 章‘树’，关系 F1 0.8312；第二层是六文档无偏复测，用未针对 D5/D6 调过的 v1.8 Prompt，六篇均值 0.7168、pooled 0.7635，但逐篇看 D1–D4 都在 0.85–0.91，D5/D6 只有 0.36–0.38，暴露了跨章节泛化不足；第三层是人工抽样，v1.8 关系 94/100，95% 置信区间下界 87.5%。我们不会把 0.8312 说成‘换一章也这样’，也不会把六篇均值说成‘六篇都达标’。”

这段话的价值在于：**主动暴露问题，同时展示你知道问题的边界**。

## 1.6 项目当前真实状态

### 已实现且可演示 ✅

- 三角色登录、JWT、权限矩阵、教师邀请码、账号启停、审计日志。
- 课程创建、加课码、邀请、成员审批、协作教师。
- 文档上传（单/批量）、四格式解析、LLM 抽取、入图、失败重试、断点续跑。
- 图谱查询、G6 四布局、搜索、聚焦、路径高亮、节点/关系编辑。
- RAG 问答（向量 + 关键词降级 + SSE 流式 + sources）。
- 学习路径（下一步、目标路径、前置查询）。
- 题库五题型、文档导入、自动标注、推荐出题、客观题判分、主观题批改。
- 收藏、学习记录、进度、仪表盘、教师监测。
- 管理员用户/课程/资源/系统/审计。
- 文档级知识融合（候选扫描、审核、Dry Run、应用、撤销）。

### 简化实现（能讲清楚就不扣分）⚠️

- 学习路径不是显式队列 BFS，而是 Neo4j 变长路径 `[:PRECEDES*1..5]` / `*1..10` 加排序。
- 推荐是**规则/启发式打分**，不是机器学习模型；权重是手写常量。
- 仪表盘、教师监测是实时聚合查询，不是离线指标仓库。
- 问答评估是 21 题单课程，没有基线对照。
- 知识融合只做**单文档内**同义不同名，不做跨文档、跨课程。

### 孤岛/未挂载（评委看代码可能问）⚠️

| 模块 | 状态 | 证据 |
|---|---|---|
| `services/git_analyzer.py` + `git_kg_manager.py` | **已于 2026-11-29 删除**（原约 1000 行、零引用） | 全仓库无引用 |
| `services/question_extractor.py` | 已实现 LLM 抽题，但**没有调用方** | `question_service` 只 import `question_importer` |
| `services/relation_completion.py` | 只有 `python -m` CLI | 无路由 |
| `api/knowledge_graph.py` | canonical `/api/v1/kg/*`；旧 `/api/kg/*` 仅 deprecated 别名 | 前端已统一 `/api/v1` |
| `app/models/` | 空目录，无 ORM 模型 | 只有 `__init__.py` |
| `langchain` / `chromadb` | **已从 requirements 移除**，代码零 import | 不是当前技术栈 |

### 需要本人确认的事实 ⚠️

- 团队实际分工、你本人负责/参与/熟悉的模块。
- 演示机是否包含 v1.9.1 Prompt。
- 决赛前是否补齐了问答基线对比、用户验证、成本实测。
- 演示数据（课程/文档/kp_id）是否与演示机 Neo4j 一致。
- 是否有新的封存集、是否有第二人标注 / Cohen's κ。

## 1.7 1 分钟项目介绍（可直接背）

> 各位老师好，我们的项目是“基于 AIGC 的课程知识图谱智能构建与学习导航系统”。
>
> 它解决的问题是：传统课程知识图谱需要教师或专家逐章手工标注，建得贵、建得慢，而且很多图谱建完只用于展示，没有和学习过程打通。
>
> 我们的做法是：教师上传一份课程文档，系统自动完成解析、分块、调用大模型抽取知识点和四类关系，写入 Neo4j 图谱；教师在可视化界面校对，学生就可以在图谱上浏览、提问、按前置关系学习、做练习。
>
> 技术上，前端是 Vue 3 + AntV G6，后端是 FastAPI，图数据用 Neo4j，业务数据和向量用 SQLite；抽取和生成用 DeepSeek，向量化用 bge-m3，检索链路是我们自己实现的，没有用 LangChain 或 Chroma。
>
> 目前已经打通“构建—校验—学习”的完整闭环，六文档无偏复测的关系 F1 是 0.7168，人工抽样 94%，同时我们也明确披露了跨章节泛化不足的问题。谢谢。

## 1.8 3 分钟项目介绍（可直接背，按“问题—方案—实现—验证—局限”组织）

> **第一部分，问题。**
> 课程知识图谱对教学很有价值，但落地有三个难点：第一，构建成本高，需要领域专家逐章梳理实体和关系；第二，覆盖难，一门课有上百个知识点、多份资料，普通课程没有人力做；第三，建完用不上，很多图谱只是展示，没有和问答、路径、练习打通。
>
> **第二部分，方案。**
> 我们的目标是让教师“上传一份文档”就能得到一个可用的课程图谱。整条链路是：文档解析 → 按 6000 tokens 分块、400 tokens 重叠 → DeepSeek 抽取概念、定理、公式、方法四类实体，以及包含、前置、相关、应用四类关系 → 写入 Neo4j。教师在 G6 画布上校对，学生端则在图谱之上做四件事：看图谱、问问题、按路径学、做练习。
>
> **第三部分，实现。**
> 架构是前后端分离的四层：Vue 3 前端、FastAPI 后端、SQLite + Neo4j 双存储、外部模型服务。前端用 G6 做四种布局：树图看层级、环图看全貌、网图看关联、个性化图按掌握情况突出当前和推荐节点。后端按 api → services → core 分层，19 个路由模块。问答链路是我们自己写的：问题用 bge-m3 向量化，和知识点向量做余弦相似度取 top-5，回查 Neo4j 拿节点元数据，再交给 DeepSeek 生成；返回的 sources 就是真正喂给模型的上下文，保证回答和引用一致。向量存储用 SQLite 的 JSON + float32 BLOB 双写，检索用 numpy 矩阵乘法，5000 条向量约 0.42 毫秒，所以当前规模不需要 ANN 或向量数据库。
>
> **第四部分，验证。**
> 我们没有只报一个好看的数字。开发集第 7 章“树”的关系 F1 是 0.8312；但我们另外冻结了三章封存集，结果只有 0.30–0.56。后来扩充到六篇文档做无偏复测，v1.8 六篇均值 0.7168、pooled 0.7635，其中四篇在 0.85 以上，两篇化学新章节只有 0.36–0.38。人工抽样 100 条关系，正确 94 条。我们认为，主动披露这些差异，比只讲 0.83 更有价值。
>
> **第五部分，局限。**
> 目前最大的短板是关系抽取的跨章节泛化，尤其是化学的两章；第二是 PRECEDES 前置关系的评测样本仍然很少，而学习路径依赖它；第三是问答只有 21 题、单课程，还没有做纯 LLM、关键词检索、向量 RAG 的三组基线对比；第四是推荐只验证了“召回不丢题”，还没有验证“推荐能提升学习效果”。这些是我们下一步要补的。
>
> 以上就是我们的项目，谢谢各位老师。

---

# 第二章 软件架构与核心业务流程

## 2.1 整体架构

```mermaid
flowchart TB
    subgraph Client["客户端"]
        B["浏览器<br/>Vue 3 SPA"]
    end

    subgraph Frontend["前端 frontend-vue"]
        R["Vue Router<br/>角色守卫"]
        S["Pinia<br/>app / aiChat"]
        C["页面与组件<br/>Teacher / Student / Admin / Reader"]
        G["AntV G6<br/>图谱画布"]
        A["axios / fetch + SSE"]
    end

    subgraph Backend["后端 backend/app"]
        API["api 层<br/>19 个路由模块<br/>参数解析 + 鉴权 + 响应包装"]
        SVC["services 层<br/>抽取 / RAG / 路径 / 题库 / 推荐 / 融合"]
        CORE["core 层<br/>配置 / 安全 / 权限 / 存储 / 指标"]
        PARSER["文档解析<br/>pdfplumber / python-docx"]
    end

    subgraph Storage["存储"]
        SQL[("SQLite app.db<br/>24 张表<br/>用户/课程/文档/题库/向量/审计")]
        NEO[("Neo4j<br/>KnowledgePoint 节点<br/>四类关系")]
        FS[("本地文件<br/>uploads / backups / task_state")]
    end

    subgraph External["外部服务"]
        DS["DeepSeek API<br/>deepseek-chat<br/>抽取 + 生成"]
        SF["SiliconFlow API<br/>BAAI/bge-m3<br/>1024 维向量"]
    end

    B --> R --> C
    C --> S
    C --> G
    C --> A
    A -->|"/api/v1/*、/api/v1/auth/*"| API
    API --> SVC
    API --> CORE
    SVC --> PARSER
    SVC --> SQL
    SVC --> NEO
    SVC --> FS
    SVC -->|"抽取 / 问答"| DS
    SVC -->|"问题 / 知识点向量化"| SF
    CORE --> SQL
    CORE --> NEO
```

### 四层职责

| 层 | 职责 | 不该做什么 |
|---|---|---|
| 前端 | 页面、交互、状态、路由守卫、可视化 | 不承担最终权限判定；后端必须再校验 |
| api 层 | HTTP 参数解析、鉴权依赖、调用 service、包装响应 | 不写核心业务算法 |
| services 层 | 业务规则、抽取、检索、推荐、融合、级联清理 | 不直接处理 HTTP 细节 |
| core 层 | 配置、数据库单例、安全、权限、存储、监控 | 不放具体业务编排 |

### 两个全局单例

- `app.core.database.db`：Neo4j `Neo4jDB`，惰性驱动 + 熔断（连接超时 2s，失败后 30s 内不再重试）。
- `app.core.sql_database.sql_db`：SQLite `SQLDatabase`。`core/sql_database.py` 只是兼容 re-export，真实实现在 `app/db/database.py`，由多个 Mixin 组合。

### 响应契约

后端统一返回：

```json
{ "code": 0, "message": "ok", "data": { }, "timestamp": "..." }
```

- `code=0` 表示成功；非 0 表示业务错误。
- 前端 `src/api/request.js` 的响应拦截器：有 `code` 且 `code !== 0` 时 `Promise.reject(new Error(message))`；`code === 0` 时直接返回 `data`。
- 401 统一清除 token 并整页跳登录；403 由页面自行提示；422 参数错误取 FastAPI 第一条错误。

## 2.2 双存储架构：为什么不是“唯一 Neo4j”

这是答辩高频问题。答案不是“Neo4j 更好所以都用 Neo4j”，而是**按数据形态分工**：

| 数据 | 存哪里 | 为什么 |
|---|---|---|
| 用户、课程、成员、邀请、个人资料 | SQLite | 强事务、简单查询、单机部署零运维 |
| 文档元数据、解析/抽取状态、任务状态 | SQLite | 状态机更新频繁，需要事务和索引 |
| 题库、作答、批改、收藏、学习记录 | SQLite | 关系型结构、分页/统计/去重方便 |
| 知识点与关系（图谱本体） | Neo4j | 多跳关系、变长路径、图遍历是路径推荐的核心 |
| 知识点向量、题目向量 | SQLite | 当前规模小，避免引入 Chroma/FAISS；BLOB 读取快 |
| 文件 | 本地磁盘 | 课程文档、头像、备份；元数据在 SQLite |

**一句话**：SQLite 管“业务事实”，Neo4j 管“知识结构”，本地磁盘管“文件”。两者没有事务保证，所以级联删除必须两侧显式清理。

```mermaid
flowchart LR
    subgraph SQLite["SQLite：业务事实"]
        U[t_user]
        C[t_course]
        D[t_document]
        M[t_course_member]
        Q[t_question]
        AR[t_answer_record]
        LR[t_learning_record]
        F[t_student_favorite]
        E[t_kp_embedding]
        FUS[t_kp_fusion_*]
    end

    subgraph Neo4j["Neo4j：知识结构"]
        KP["KnowledgePoint<br/>kp_id / name / category / description"]
        R1["CONTAINS"]
        R2["PRECEDES"]
        R3["RELATED_TO"]
        R4["APPLIES_TO"]
    end

    D -->|"course_id + document_id"| KP
    LR -.->|"kp_id 逻辑外键"| KP
    F -.->|"kp_id 逻辑外键"| KP
    Q -.->|"kp_id 逻辑外键"| KP
    E -->|"kp_id 逻辑外键"| KP
    FUS -->|"source/target kp_id"| KP
    KP --- R1
    KP --- R2
    KP --- R3
    KP --- R4
```

## 2.3 核心数据模型：文档隔离

这是本项目最重要的设计决策之一。

- Neo4j 节点 MERGE 键：**`(course_id, document_id, name)`**。✅（`core/database.py`）
- 也就是说，同一门课的两份资料里都出现“数组”，会被建成**两个独立节点**，而不是合并成一个。
- `kp_id` 形如 `kp_{course_id}_{uuid8}`，全局唯一，但**不是** MERGE 键；重新抽取会整体更换。
- 所有图谱查询、向量、学习记录、收藏、题库关联、知识融合，全部以 `(course_id, document_id)` 为作用域。

**为什么这样设计？**

1. 不同资料对同一概念的表述和上下文不同，强行合并会丢信息。
2. 学生是按“当前阅读的文档”学习的，问答和阅读器联动需要文档级上下文。
3. 删除一份文档时，可以只清理这份文档的图谱和向量，不影响其他资料。
4. 跨文档同名知识点的合并，交给**知识融合**模块显式处理，而不是在建图时隐式做掉。

**代价**：同名知识点会重复；跨文档关系无法直接建立；融合模块只能在一个文档内做。答辩时要主动说这是**有意的取舍**，不是遗漏。

## 2.4 角色与权限模型

### 三种角色

- `admin`：管理员。**不能**直接调用教师端接口（`require_teacher` 会拒绝 admin），治理走 `/api/v1/admin/*`。
- `teacher`：教师。创建课程、上传文档、编辑图谱、题库、批改。
- `student`：学生。加入课程、读文档、看图谱、问答、练习。

### 课程内关系

`core/permissions.py` 定义了课程关系枚举：

| 关系 | 含义 |
|---|---|
| `OWNER` | 课程创建者（`t_course.teacher_id` 本人） |
| `TEACHER_MEMBER` | 被邀请为教师角色且已通过的成员 |
| `MEMBER` | 已通过的学生成员 |
| `PENDING` | 待审核 |
| `REJECTED` | 已拒绝 |
| `REMOVED` | 已移除 |
| `PUBLIC` | 公开课程（仅学生可见元数据） |
| `NONE` | 无关系 |

### 三档权限

| 关系 | 读元数据 | 读内容（文档/图谱/问答/题库） | 管理（成员/文档/图谱/题库） |
|---|---|---|---|
| OWNER / TEACHER_MEMBER | ✅ | ✅ | ✅ |
| MEMBER | ✅ | ✅ | ❌ |
| PENDING / REJECTED / REMOVED | 只能看到自己的状态 | ❌ | ❌ |
| PUBLIC（学生） | ✅ | ❌ | ❌ |
| PUBLIC（教师） | ❌ | ❌ | ❌ |
| NONE | ❌ | ❌ | ❌ |

三个核心函数：

- `require_course_read(course_id, user)`
- `require_course_content(course_id, user)`
- `require_course_manage(course_id, user)`

文档相关权限先由 `doc_id` 找到 `course_id`，再按课程权限判定：`require_document_content` / `require_document_manage`。

### 鉴权链路

```mermaid
sequenceDiagram
    participant FE as 前端
    participant API as FastAPI
    participant DEP as get_current_user
    participant CACHE as user_state (TTL 30s)
    participant DB as SQLite

    FE->>API: Authorization: Bearer <JWT>
    API->>DEP: 解析依赖
    DEP->>DEP: jwt.decode(HS256)
    DEP->>CACHE: load_user_state(user_id)
    CACHE->>DB: 查 t_user（TTL 未命中）
    DB-->>CACHE: role / is_active / token_version
    CACHE-->>DEP: 用户状态
    DEP->>DEP: 校验 token_version 与 must_change_password
    DEP-->>API: user
    API->>API: require_teacher / require_admin / 课程权限
```

关键点：

- 密码哈希：PBKDF2-SHA256，100,000 次迭代，盐 16 字节，存储 `salt$hash_hex`。✅
- JWT：HS256，24 小时有效，载荷含 `sub/username/role/ver`。✅
- `token_version`：登出、改密、禁用、改角色时 +1，旧 token 立即失效。✅
- 账号态缓存 TTL 30 秒；降级后最多延迟一个 TTL，但主动失效会立即清理。
- 登录限流：同一 `username + IP` 10 分钟最多 8 次失败。✅
- 强制改密：`must_change_password=1` 时，只允许改密、注销、个人资料、邀请等少数接口。

## 2.5 业务流程总览

```mermaid
flowchart LR
    A["教师上传文档"] --> B["解析"]
    B --> C["分块"]
    C --> D["LLM 抽取"]
    D --> E["合并/去重/过滤"]
    E --> F["写入 Neo4j"]
    F --> G["G6 可视化"]
    G --> H["教师校对"]
    F --> I["懒构建向量"]
    I --> J["RAG 问答"]
    F --> K["学习路径"]
    F --> L["题库自动标注"]
    L --> M["练习"]
    M --> N["客观题自动判分"]
    M --> O["主观题教师批改"]
    N --> P["错题本/推荐信号"]
    O --> P
```

## 2.6 流程一：注册、登录与鉴权

### 学生注册

1. 前端 `RegisterView.vue` 提交 `username/password/role=student`。
2. `POST /api/v1/auth/register` → `AuthService.register`。
3. 校验用户名、密码长度、角色；学生直接创建。
4. 密码经 PBKDF2 哈希后写入 `t_user`。
5. 返回 `access_token + user`，前端写入 `localStorage.kg_token` / `kg_user`。

### 教师注册

教师必须提供**管理员签发的单次邀请码**，或环境变量 `TEACHER_INVITE_CODE` 兜底。流程：

1. 归一化邀请码（去空格/分隔符、转大写）。
2. `secrets.compare_digest` 比较，不区分“不存在/已用/过期/错误”，避免枚举。
3. 先占用邀请码再建号；建号失败回退；并发下 `BEGIN IMMEDIATE` + UNIQUE 兜底。
4. 成功后邀请码标记 `used`。

**为什么教师不能自助注册？** 教师能创建课程、上传文档、看到学生数据，是一个高权限角色；开放注册会让任何人获得教师权限。这是 `docs/问题修复记录.md` §8 中修复过的问题。

### 登录后

1. 前端路由守卫检查 `kg_token`。
2. 如果 `user.must_change_password` 为真，强制跳 `/change-password?forced=1`；后端也会 403 拦截业务接口，前后端双层。
3. 管理员登录 → `/admin`；教师/学生 → `/course-center?tab=mine`。

## 2.7 流程二：建课、加课码、邀请与成员审批

### 创建课程

1. `POST /api/v1/courses` → `CourseService.create_course`。
2. 生成 8 位加课码，字母表剔除 `0/O/1/I/L`。
3. 写入 `t_course`，同时给创建者写一条 `t_course_member`，`role=teacher`、`status=approved`、`join_source=create`。
4. 返回课程信息 + 加课码。

### 加入方式

`join_mode` 有三个值：

- `auto`：学生凭加课码直接通过。
- `approval`：学生提交申请，教师审批。
- `closed`：加课码关闭，只能走邀请。

### 规则矩阵（`member_service.py`）

| 入口 | join_mode | 角色 | 结果 |
|---|---|---|---|
| 加课码 | auto | 学生 | 直接 approved（历史 pending/rejected/removed 也升 approved） |
| 加课码 | approval | 学生 | pending |
| 加课码 | closed | 学生 | 拒绝（4006） |
| 加课码 | 任意 | 教师 | **一律 pending**，防止加课码外泄直接获得管理权 |
| 邀请令牌 | 任意 | 匹配角色 | 一律 approved（不受 closed 影响） |
| 发现页申请 | auto | 学生 | approved；否则 pending |

### 邀请

- `POST /api/v1/courses/{id}/invites`：创建学生/教师邀请，设置有效期。
- `GET /api/v1/invites/{token}`：预览课程、邀请人、有效期。
- `POST /api/v1/invites/accept`：接受邀请，幂等；已是成员不消耗令牌。
- 教师邀请只能由**教师/管理员账号**接受，且校验在消费令牌之前。

### 容易出错的地方

- 课程创建者不能退出、不能被移除、不能被拒绝。
- 平台下架/归档的课程：发现、申请、加课码、邀请全部拒绝。
- `status=0` 的课程：邀请仍可加入（历史设计），加课码/申请不可。
- 移除成员是软删除 `status=removed`，保留学习记录和收藏。

## 2.8 流程三：文档上传 → 解析 → 抽取 → 入图

这是全项目最核心、最容易被追问的流程。

### 2.8.1 时序图

```mermaid
sequenceDiagram
    participant T as 教师前端
    participant API as documents.py
    participant DS as DocumentService
    participant FS as 磁盘
    participant DB as SQLite
    participant P as DocumentParser
    participant KE as KnowledgeExtractor
    participant KG as KnowledgeGraphManager
    participant NEO as Neo4j

    T->>API: POST /api/v1/documents/batch-upload
    API->>API: require_teacher + 文件校验
    API->>DS: process_batch(files, course_id, teacher_id)
    DS->>DS: 扩展名/大小/空文件校验
    DS->>DS: Permissions.require_course_manage
    DS->>DS: sha256 去重
    DS->>DB: 写 t_document（UPLOADED/PENDING/PENDING）
    DS->>FS: 落盘 uploads/{course_id}/{doc_id}_{filename}
    DS-->>API: 返回 document_id，立即响应
    Note over DS: 后台任务开始
    DS->>DB: parse_status=PARSING
    DS->>P: parse(path)
    P-->>DS: 纯文本
    DS->>FS: task_state/{doc_id}/parsed.txt + meta.json
    DS->>DB: parse_status=PARSED, extract_status=EXTRACTING
    DS->>KE: extract(text)
    KE->>KE: 分块 6000/400
    KE->>KE: 4 路并发调用 DeepSeek
    KE-->>DS: entities + relations + diagnostics
    DS->>FS: extracted.json
    DS->>DB: extract_status=COMPLETED, graph_status=BUILDING
    DS->>KG: build_graph(...)
    KG->>NEO: UNWIND 批量 MERGE 节点
    KG->>NEO: 按类型分组 UNWIND 写关系
    DS->>DB: graph_status=COMPLETED
    DS->>FS: 清理中间产物
```

### 2.8.2 每一步的输入、处理、输出

| 步骤 | 输入 | 处理 | 输出 | 代码 |
|---|---|---|---|---|
| 上传校验 | `UploadFile` + `course_id` | 扩展名白名单、非空、≤50MB、批量≤20；教师权限 | 校验结果 | `api/documents.py:37`、`document_service.py:544` |
| 去重 | 文件字节 | `sha256`，同课程查找可复用文档（排除 FAILED 和源文件丢失） | 复用或新建 | `_find_reusable_duplicate` |
| 落盘 | 文件字节 | 写 `UPLOAD_DIR/{course_id}/{doc_id}_{filename}`；库中存相对路径 | 文件路径 | `_persist_document`、`core/storage.py` |
| 解析 | 文件路径 | PDF 用 pdfplumber 逐页；TXT/MD 依次尝试 utf-8/gb18030；DOCX 用 python-docx | 纯文本 | `document_parser.py:18` |
| 清洗 | 文本 | `\r\n→\n`、压缩 3+ 空行、多空格/制表符 | 规范文本 | `clean_text` |
| 分块 | 文本 | 按行累加 token，超 6000 切块；从上一块末尾回溯约 400 tokens | `chunks[]` | `text_processor.chunk_text_for_llm` |
| 抽取 | 每个 chunk | Prompt + JSON mode + 4 并发 + 1 次重试 | 每块 JSON | `knowledge_extractor.py:589` |
| 合并 | 多块结果 | 实体名归一化、代码符号过滤、同名合并、关系白名单、自环/悬空/重复/低置信过滤 | 实体表 + 关系表 + 诊断 | `_merge_results:763` |
| 入图 | 实体/关系 | 单条 Cypher + UNWIND 批量 MERGE 节点；关系按类型分组批量写 | Neo4j 节点/边 | `kg_manager.py:32` |
| 收尾 | 结果 | 更新状态/计数、清中间产物、失败保留错误信息 | 可查询的文档状态 | `_process_document` |

### 2.8.3 状态机

```mermaid
stateDiagram-v2
    [*] --> UPLOADED
    UPLOADED --> PARSING
    PARSING --> PARSED
    PARSING --> FAILED
    PARSED --> EXTRACTING
    EXTRACTING --> COMPLETED
    EXTRACTING --> FAILED
    COMPLETED --> BUILDING
    BUILDING --> GRAPH_COMPLETED
    BUILDING --> FAILED
    GRAPH_COMPLETED --> [*]
    FAILED --> PARSING: 重试
```

实际上有三个字段：

- `parse_status`：UPLOADED → PARSING → PARSED / FAILED
- `extract_status`：PENDING → EXTRACTING → COMPLETED / FAILED
- `graph_status`：PENDING → BUILDING → COMPLETED / FAILED

前端 `utils/documentStatus.js` 把它们映射成“解析中/知识抽取中/入图中/已完成/失败”。

### 2.8.4 断点续跑

- 解析产物写 `TASK_STATE_DIR/{doc_id}/parsed.txt`，抽取产物写 `extracted.json`，均带 `sha256` 指纹。
- 服务重启时 `DocumentService.reconcile_interrupted()` 把残留的 PARSING/EXTRACTING/BUILDING 收敛为 FAILED，或按中间产物续跑。
- 续跑安全的前提是 **sha256 与当前文件一致**；文件被换掉就不会误用旧产物。
- `t_document_task` 记录阶段、状态、尝试次数、心跳、产物。

**为什么需要断点续跑？** LLM 调用慢且要花钱；一个大文档抽到一半进程崩了，重新全量抽取既慢又浪费 token。

### 2.8.5 最易出问题的地方

1. **扫描版 PDF 没有文本层** → 解析为空 → 直接失败。系统不引入 OCR。
2. **分块跨块关系丢失**：A 在前一块、B 在后一块，关系可能抽不到。这是六文档 D5/D6 低分的主要原因之一。
3. **同名实体合并**：同一文档内同名节点只能有一个；合并时保留多描述/类别变体，但信息仍有损失。
4. **部分分块失败**：当前策略是保留成功分块的结果，文档仍标记 COMPLETED，但 `error_message` 保留“部分分块失败”。这是有意的取舍。
5. **重新抽取换 kp_id**：旧的学习记录/收藏/题目关联可能悬空。系统有 `kp_name` 快照用于同名回挂，但没有完整的新旧 kp_id 迁移。⚠️ 这是答辩可主动讲的局限。
6. **并发删除**：入图前后检查 `_scope_exists`，防止向已删除文档写图。

## 2.9 流程四：图谱查询与编辑

### 查询

`GET /api/v1/graph/{course_id}?document_id=&limit=`

- 文档级查询：`course_id + document_id` 双重限定。
- 返回 `{nodes, edges, total_nodes, truncated}`。
- 节点：`id`(kp_id)、`label`(name)、`type`(concept/theorem/formula/method)、`properties`。
- 边：`id`(elementId)、`source`、`target`、`type`(英文关系类型)、`label`(中文)、`properties`。
- 前端 `NODE_LIMIT=800`；超出时显示“节点较多，已显示前 N 个”。

### 编辑

| 操作 | 端点 | 实现 |
|---|---|---|
| 新增节点 | `POST /graph/{course_id}/nodes?document_id=` | `KnowledgeGraphManager.create_node` |
| 修改节点 | `PUT /graph/{course_id}/nodes/{node_id}?document_id=` | 按 kp_id 更新 |
| 删除节点 | `DELETE /graph/{course_id}/nodes/{node_id}?document_id=` | 删除节点及关系，并清收藏/学习记录 |
| 新增关系 | `POST /graph/{course_id}/edges?document_id=` | `create_relationship`，白名单校验 |
| 删除关系 | `DELETE /graph/{course_id}/edges/{edge_id}?document_id=` | 按 `elementId(r)` 删除 |

**手动节点的特殊之处**：

- `is_manual=True`，知识融合默认不允许把它当作源节点折掉。
- 手动新增节点会做同文档重名校验，避免静默覆盖抽取节点。

## 2.10 流程五：RAG 智能问答

### 2.10.1 时序图

```mermaid
sequenceDiagram
    participant U as 学生
    participant FE as aiChat store
    participant API as qa.py
    participant QA as QAService
    participant EMB as EmbeddingClient
    participant IDX as KnowledgeEmbedder
    participant VI as VectorIndex
    participant NEO as Neo4j
    participant LLM as DeepSeek

    U->>FE: 输入问题
    FE->>API: POST /api/v1/qa/ask/stream
    API->>API: 校验课程内容权限
    API->>QA: stream_answer(question, course_id, document_id)
    QA->>EMB: embed([question])
    EMB-->>QA: 1024 维问题向量
    QA->>IDX: ensure_index(course_id, document_id)
    IDX->>NEO: 当前 kp_id 集合
    IDX->>IDX: 与 SQLite 已存 kp_id 比对
    alt 模型漂移/集合不一致/融合 epoch 变化
        IDX->>EMB: 批量 embed 缺失知识点
        IDX->>IDX: 写入 t_kp_embedding
    end
    IDX-->>QA: 该文档全部向量
    QA->>VI: kp_search(course_id, document_id, q_vec, top_k=5)
    VI-->>QA: [(kp_id, cosine)]
    QA->>NEO: 按 kp_id 回查节点元数据
    NEO-->>QA: name/category/description
    QA->>QA: 融合视图折叠 + 去重
    QA-->>FE: event: sources
    QA->>LLM: QA_SYSTEM_PROMPT + context
    LLM-->>QA: 流式 token
    QA-->>FE: event: delta × N
    QA-->>FE: event: done
```

### 2.10.2 关键设计

- **检索只跑一次**：`sources` 就是本次喂给 LLM 的上下文，保证“回答”和“引用”必然一致。不要改成“先 ask 再检索一次取 sources”。
- **向量检索失败静默降级关键词**：Cypher `CONTAINS`，返回 `retrieval_mode="keyword"`。
- **都为空**：`retrieval_mode="empty"`，LLM 被要求诚实说“知识库中没有相关内容”。
- **课程级检索只为已有向量的文档建索引**：避免一次课程级提问隐式触发整门课的 embedding 计费。
- **融合视图**：向量索引构建、关键词检索、sources 都排除融合源节点，并给规范节点附 `fused_aliases`，保证问答与图谱一致。

### 2.10.3 最易出问题的地方

1. **`EMBEDDING_API_KEY` 没配** → 静默降级关键词，回答变差但不报错。排查先看 `qa_service` warning。
2. **Neo4j 不可用** → 关键词 Cypher 抛错，问答可能失败；向量路径中 `ensure_index` 异常会被捕获并返回空。
3. **top_k=5 对前置知识问题不够**：问“学习 X 前要掌握什么”时，X 本身可能排第一，前置节点排 4–5 位。top-3 命中率 95%/90%（历史口径，依赖原始 doc 4 图谱），Q16/Q17 是典型。
4. **向量维度/模型漂移** → `ensure_index` 触发重建；维度不一致时返回空而不是 500。

## 2.11 流程六：学习路径推荐

`PathRecommender` 的关系方向约定：

```
A -[:PRECEDES]-> B   表示 A 是 B 的前置知识
B 的前置 = 入边来源
B 解锁的后继 = 出边目标
根节点 = 没有 PRECEDES 入边
```

### 三个接口

| 接口 | 作用 | 实现 |
|---|---|---|
| `POST /api/v1/learning-path/recommend` | 根据已掌握知识点推荐下一步 | `recommend_next` |
| `POST /api/v1/learning-path/path-to-target` | 到达目标知识点的路径 | `get_learning_path` |
| `GET /api/v1/learning-path/prerequisites/{name}` | 递归前置知识 | `get_prerequisites` |

### 算法

**前置查询**：

```cypher
MATCH path = (prereq)-[:PRECEDES*1..5]->(target)
WHERE prereq 与 target 同 course_id + document_id
RETURN path
ORDER BY length(path)
LIMIT ...
```

无 `PRECEDES` 前置时，降级返回 `CONTAINS` 上层概念，前端提示“建议先了解”。

**下一步推荐**：

- 没有已掌握：返回无 `PRECEDES` 入边的根节点，最多 10 个。
- 有已掌握：找“某前置已掌握”的后继，再检查它的**全部**前置是否都已掌握；按前置数量降序，最多 10 个。
- 没有推荐：回退入门根节点。

**目标路径**：

```cypher
MATCH path = (start)-[:PRECEDES*1..10]->(target)
WHERE start 无入边
RETURN path
ORDER BY length(path)
LIMIT 5
```

无路径时返回目标点 + `RELATED_TO` 相关概念，`fallback=True`。

### 为什么不是显式 BFS？

严格说，前端/服务层没有维护队列；路径由 Neo4j 的变长路径匹配完成，Python 只做排序、裁剪和降级。**答辩时应说“图遍历，由 Cypher 变长路径实现”，不要说“我手写了 BFS”**。

### 已知问题

- `PRECEDES` 的评测样本极少：早期四章 Gold 中为 0，六文档 v1.8 才有 7 条。
- 没有环检测/报告逻辑；限长路径避免死循环，但环仍然存在。
- 路径质量高度依赖抽取质量。

## 2.12 流程七：题库导入、自动标注、练习与批改

### 2.12.1 题库导入（规则解析）

`question_importer.parse_text` 是**确定性规则解析**，不是 LLM 出题：

1. 切“题目区/答案区”：找最后一个答案标记行，后续 30 行至少 2 条答案条目。
2. 按题号连续性切块，保护代码围栏。
3. 答案区支持文字型、单字母、多字母、压扁行。
4. 题型判定 + 质量标记：`READY / NEEDS_REVIEW / ANSWER_MISSING`。
5. 输出 `audit`：`missing_numbers`（漏题号）、`ghost_numbers`（幽灵题号）。
6. 教师预览、勾选、提交；`import_commit` 逐题复用 `validate_question_payload`，课程内题干去重，默认导入为**停用暂存题**。

**为什么不让 LLM 出题？** 避免模型编题、答案不一致、成本高；当前目标是“把已有试题文档结构化”，不是“自动命题”。

### 2.12.2 自动标注（三层证据）

`kp_labeler.py`：

1. **字面匹配**：知识点名出现在题干权重 1.0、选项 0.7；名称越长加分；单字名称不参与。
2. **向量召回**：题目向量与知识点向量的余弦；低于 0.35 记 0，线性拉伸到 [0,1]。
3. **图谱扩展**：首轮候选沿 `PRECEDES/CONTAINS` 一跳扩展，衰减 0.45；纯图扩展标记 `graph_only`，不允许自动写库。
4. **融合**：字面 0.45 / 向量 0.45 / 图谱 0.10；入候选阈值 0.30；自动写库阈值 0.60。
5. 默认 `only_missing=True`，`apply=False` 只给建议；写库是**合并**语义，不覆盖既有主知识点；单题最多 10 个。

**写库六道闸门**：`apply` 默认 False、`only_missing` 默认 True、分数 ≥0.60、`in_catalog` 且非 `graph_only`、合并不覆盖、单题 ≤10。

### 2.12.3 练习与判分

- `GET /api/v1/practice/questions`：随机出题，**不含答案/解析**。
- `POST /api/v1/practice/recommend`：智能推荐，返回 `items + meta`，仍不含答案。
- `POST /api/v1/practice/submit`：提交作答，**服务端判分**，这是唯一下发答案/解析的练习接口。

判分规则：

| 题型 | 规则 |
|---|---|
| SINGLE | 归一化后严格相等 |
| MULTI | 答案键集合严格相等，顺序无关 |
| JUDGE | 对/正确/是/true/T/1 → true；错/错误/否/false/F/0 → false |
| FILL / ESSAY | 不自动判分，`grade_status=PENDING`，不返回参考答案 |

### 2.12.4 主观题批改

- `GET /api/v1/grading/pending`：待批改/已批改列表。
- `POST /api/v1/grading/{record_id}`：单题批改，分数 0–100，≥60 记答对，可重批。
- `POST /api/v1/grading/batch`：批量给同一分数/评语，最多 200 条。
- `GET /api/v1/grading/summary`：待批改/已批改/平均分。

**没有 LLM 自动批改**，这是有意的：rubric 一致性、成本、可信度都不成熟。

## 2.13 流程八：文档级知识融合

这部分是管理员端的高级功能，答辩可能作为“亮点”被问，也可能作为“复杂系统”被追问。

### 目标

解决**同一文档内同义不同名**，例如“CNN / 卷积神经网络”。不做跨文档、跨课程。

### 流程

```mermaid
flowchart TD
    A["扫描候选"] --> B["硬负门<br/>有 CONTAINS/PRECEDES/APPLIES_TO 不判同义"]
    B --> C["词面/上下文/描述/语义评分"]
    C --> D{"分数"}
    D -->|">= 0.86"| E["SAME（自动候选）"]
    D -->|"0.62–0.86"| F["LLM 语义消歧"]
    D -->|"0.45–0.62"| G["UNCERTAIN 人工复核"]
    D -->|"< 0.45"| H["不建候选"]
    F --> I{"LLM 判断"}
    I -->|"同一概念"| J["SAME"]
    I -->|"不同概念"| K["DIFFERENT"]
    I -->|"异常/超时/非法 JSON"| G
    E --> L["管理员审核"]
    J --> L
    G --> L
    L --> M["Dry Run"]
    M --> N["正式应用"]
    N --> O["写 t_kp_fusion_map<br/>epoch+1<br/>删除该文档向量"]
    O --> P["读图时 fold_graph 折叠"]
```

### 关键设计

- **Neo4j 全程只读**：融合不修改图谱，只写 SQLite 映射；读图时在 Python 层折叠。
- **规范节点确定性选择**：人工节点 → confidence 高 → 定义非空 → 度数高 → 创建时间早 → kp_id 字典序。LLM 只判断“是否同一概念”，不决定谁是规范节点。
- **LLM 降级契约**：超时/非法 JSON/字段不合规/服务不可用 → 一律 UNCERTAIN，**绝不 SAME**。
- **可撤销**：映射置 `REVOKED`，不删行；epoch+1 使向量失效。
- **Dry Run 默认**：正式应用需要 `confirm=true`。

### 评测结果

- 93 对 Gold（SAME 20 / DIFFERENT 73）。
- 候选闸门 P 0.909 / R 1.000 / F1 0.952。
- 自动融合 P/R/F1 全 0（0 误融，所有 SAME 都进人工/LLM 复核）。
- 跨文档候选 0。
- 样本小，不能当系统整体准确率。

## 2.14 流程九：管理员治理

管理员端的设计要点：

- **每个端点都显式 `Depends(require_admin)`**，服务层再写审计日志。
- 用户管理：最后管理员保护（不能禁用/删除/降级最后一个启用 admin）。
- 课程治理：`governance_status`（normal/hidden/archived）与 `status`（1/0）两个正交维度；可见性统一 `status=1 AND governance_status='normal'`。
- 文档删除复用教师端的级联逻辑，避免两套清理代码。
- 抽取任务监控不新建任务表，由 `t_document` 状态派生。
- 系统监控：SQLite/Neo4j/文件可写性真实探测；LLM/Embedding 只校验配置，不真实调用。
- 审计日志只追加，失败也记录；不记录密码明文。

## 2.15 长任务、轮询与流式

### 文档处理

- 批量上传立即返回 `document_id`，后台任务处理。
- 前端每 3 秒轮询 `GET /api/v1/documents?course_id=`，比较三个状态字段。
- 无在途文档自动停止；连续失败 3 次提示一次；超过 30 分钟停止并提示。
- 批次记录存 `localStorage.kg_batch_upload_{courseId}`，刷新后可恢复；没有 `document_id` 的项标记“上传过程已中断”。
- 删除有 5 秒撤销窗口。

### RAG 流式

- `POST /api/v1/qa/ask/stream` 返回 SSE。
- 事件顺序：`sources` → `delta` × N → `done`；失败发 `error`（带 `partial`）。
- 后端检索放 `asyncio.to_thread`，每 10 秒无输出发 ping。
- 前端用 `fetch + ReadableStream`，不用 axios（XHR 无法边到边读增量）。
- 60 秒无事件主动中断；支持“停止生成”。
- 非 SSE 或失败时回落同步 `/api/v1/qa/ask`。

## 2.16 一次典型操作穿过哪些模块

**学生问“Python 中 input 函数的作用是什么？”**

1. `StudentQaTab` / `AIChatWidget` → `useAiChatStore.send()`
2. `api/qaStream.js` → `POST /api/v1/qa/ask/stream`
3. `api/qa.py` → `_resolve_scope` 校验课程成员 → `QAService.stream_answer`
4. `EmbeddingClient.embed([question])` → SiliconFlow bge-m3 → 1024 维
5. `KnowledgeEmbedder.ensure_index(course_id, document_id)` → 比对 Neo4j kp_id 与 SQLite 向量集合
6. `VectorIndex.kp_search` → numpy 矩阵乘 → top-5 kp_id
7. Neo4j 回查节点元数据 → `sources`
8. `QA_SYSTEM_PROMPT` + context → DeepSeek 流式生成
9. SSE `sources` → `delta` → `done`
10. 前端渲染回答 + 来源；来源可点击跳转知识点；消息持久化到 `localStorage.kg_ai_chat_v3`

这条链路涉及前端、API、Embedding、SQLite、Neo4j、LLM 六个部分，是答辩时展示“系统如何协作”的最佳例子。

---

# 第三章 技术栈与技术选型

## 3.1 技术栈总表

| 层次 | 技术 | 版本/规格 | 在项目中的用途 | 性质 |
|---|---|---|---|---|
| 前端框架 | Vue 3 | 3.5 | 单页应用、组合式 API | 框架 |
| 构建 | Vite | 7 | 开发服务器、生产构建、代理 | 工具 |
| 状态 | Pinia | 3 | 认证、课程、学习上下文、AI 会话 | 框架 |
| UI | Element Plus | 2.9 | 表格、表单、弹窗、消息 | 组件库 |
| 图谱可视化 | AntV G6 | 5 | 四布局、缩放拖拽、聚焦、编辑 | 可视化库 |
| 图表 | ECharts | 5 | 仪表盘、监测统计图 | 可视化库 |
| 后端框架 | FastAPI | 0.115.6 | 路由、依赖注入、Pydantic 校验 | 框架 |
| ASGI | Uvicorn | 0.34 | 运行服务 | 服务器 |
| 图数据库 | Neo4j | 5.x / 驱动 5.27 | 知识点与关系、路径遍历 | 数据库 |
| 关系数据库 | SQLite | 3 | 业务表、向量、审计 | 数据库 |
| LLM | DeepSeek `deepseek-chat` | OpenAI 兼容 | 抽取、问答生成 | 外部 API |
| Embedding | bge-m3 | 1024 维 | 问题/知识点/题目向量化 | 外部 API |
| 文档解析 | pdfplumber / python-docx | — | PDF / DOCX | 库 |
| 数值计算 | numpy | 1.26.4 / 2.5.3 | 向量矩阵检索 | 库 |
| 鉴权 | PyJWT + PBKDF2 | — | JWT、密码哈希 | 库/标准 |
| 测试 | 自断言脚本 + Playwright | — | 后端 80 个 test、13 个 eval、14 个 e2e | 自建 |
| 静态检查 | ruff + ESLint | — | CI | 工具 |

## 3.2 为什么前端用 Vue 3

### 理由

1. **组件化适合三角色多页面。** 教师端、学生端、管理端共 20 个页面、46 个组件，Vue 的单文件组件和 `<script setup>` 让页面逻辑与模板在一起。
2. **生态完整。** Vue Router 做角色守卫，Pinia 做全局状态，Element Plus 提供成熟表格/表单，G6/ECharts 都有 Vue 集成。
3. **上手成本低。** 团队成员对 Vue 更熟悉；项目周期只有 8 周，选熟悉的技术比选“最先进”的技术更稳。
4. **构建快。** Vite 7 冷启动和热更新快，适合频繁改 UI。

### 与 React 的对比（评委可能问）

| 维度 | Vue 3 | React |
|---|---|---|
| 模板/JSX | 模板 + 指令，业务页面更直观 | JSX，灵活性更高 |
| 状态 | Pinia，轻量 | Redux/Zustand，选择多 |
| 上手 | 较低 | 中等 |
| 生态 | Element Plus 等中文文档友好 | Ant Design 等更成熟 |
| 本项目选择 | ✅ 团队熟悉、开发快 | 不是技术优劣问题 |

**不要贬低 React**。正确说法是：“两者都能做，我们选 Vue 是因为团队熟悉、Element Plus 与中文文档降低交付风险，不是因为 React 不行。”

### 局限

- 没有 TypeScript，只有 JS + JSDoc；大型重构时类型保障弱。
- 巨型组件多（`GraphCanvas.vue` 约 50KB），维护成本高。
- 无移动端适配；侧栏固定 232px，窄屏体验差。

## 3.3 为什么用 AntV G6 做图谱可视化

### G6 在项目里的具体用法

- `@antv/g6` v5 的 `Graph` 实例。
- 四种布局：
  - `tree`：`dagre`，从左到右，适合看层级；
  - `ring`：`concentric`，按度数排序，适合看全貌；
  - `net`：`force`，力导向，适合看关联；
  - `personal`：`radial` 聚焦当前学习节点，适合个性化。
- 节点类型颜色：概念蓝、定理红、公式橙、方法绿。
- 状态不用颜色表达，避免与类型色冲突：已掌握加 ✓ badge，当前学习用菱形，推荐学习用星形。
- 交互：拖拽画布、缩放、拖拽节点、点击选中、搜索高亮、聚焦邻居、局部展开。
- 编辑模式：节点/关系增删改，写回后端后整体刷新。

### 为什么不用 ECharts Graph / d3 / vis-network

| 方案 | 优点 | 不足 | 本项目 |
|---|---|---|---|
| G6 | 图分析能力强、布局多、交互完整、中文文档 | 包大（约 1.4MB） | ✅ |
| ECharts Graph | 上手快、图表统一 | 复杂图交互和布局弱 | 只用于统计图 |
| d3 | 最灵活 | 开发成本高，8 周不现实 | 不用 |
| vis-network | 轻量 | 布局和扩展性一般 | 不用 |

**代价**：G6 包大，首屏慢。项目用路由懒加载 + `manualChunks` 把 G6 单独拆包，登录页不加载。

## 3.4 为什么后端用 FastAPI

### 理由

1. **Python 生态与 AI 调用天然契合。** openai SDK、pdfplumber、python-docx、numpy 都是 Python。
2. **Pydantic 自动校验。** 请求体用 Pydantic 模型定义，FastAPI 自动生成 422 错误和 OpenAPI 文档。
3. **依赖注入适合鉴权。** `Depends(get_current_user)`、`Depends(require_teacher)` 让权限校验声明式挂载。
4. **异步支持。** 上传、SSE 流式、后台任务都能用 async。
5. **自动文档。** `/docs` 方便演示和联调。

### 与 Django / Flask 的对比

| 维度 | FastAPI | Django | Flask |
|---|---|---|---|
| 类型校验 | Pydantic 原生 | 需 DRF Serializer | 需扩展 |
| 异步 | 原生 | 3.x 支持但生态偏同步 | 需扩展 |
| 重量 | 轻 | 重，自带 ORM/Admin | 最轻 |
| 适合 | API 服务 | 全栈 CMS | 小服务 |

**本项目不需要 Django 的 ORM/Admin**，因为数据库是 SQLite 手写 SQL + Neo4j，Django 的优势用不上。

### 局限（必须承认）

- **同步阻塞代码跑在 async 端点里**：openai 同步客户端、Neo4j 同步驱动、文件读写会阻塞事件循环。项目只在问答/抽取等关键路径用了 `asyncio.to_thread`，没有整体异步化。
- 没有 ORM，业务 SQL 全部手写；表结构自 2026-11-29 起由 **Alembic** 管理（基线复用原 `_SCHEMA_SQL`，旧库自动对齐并 stamp），此前的幂等 `_migrate` 保留为旧库一次性对齐路径。
- 多 worker 不安全：`_running_docs`、信号量、指标、限流、向量缓存都是进程内状态。

## 3.5 为什么用 SQLite

### 理由

1. **零运维。** 单文件数据库，不需要装 MySQL/PostgreSQL，适合课程项目和“一键启动”。
2. **事务可靠。** WAL 模式 + `busy_timeout=15000ms`，单机读写足够。
3. **部署简单。** 换机器只要拷 `app.db`（但注意 Neo4j 不随仓库走）。
4. **当前数据量小。** 课程、文档、题库都是千级；SQLite 完全够用。

### 局限

- 并发写入弱：单写者，写多读少时会排队。
- 没有网络访问：多实例部署不共享。
- 没有用户/权限体系：数据库文件权限就是全部安全边界。
- 迁移靠手写：schema 变更要写 `_migrate`，容易出错。

### 如果规模扩大

- 读写并发上来 → PostgreSQL/MySQL；
- 多实例 → 独立数据库服务 + 连接池；
- 向量规模上万 → 引入 pgvector/Milvus/HNSW，而不是继续用 SQLite BLOB。

## 3.6 为什么用 Neo4j

### 图数据库解决什么问题

学习路径需要回答“A 是不是 B 的前置”“从根到目标有哪些路径”“某个节点的前驱/后继是谁”。在关系型数据库里，这需要递归 CTE 或多表 JOIN，深度一深就难写且慢。Neo4j 的变长路径 `[:PRECEDES*1..10]` 是一等公民。

### 本项目的图模型

- 节点标签：`KnowledgePoint`
- MERGE 键：`(course_id, document_id, name)`
- `kp_id` 全局唯一但非 MERGE 键
- 关系类型：`PRECEDES` / `CONTAINS` / `RELATED_TO` / `APPLIES_TO`
- 中文名存 `relation_type` 属性
- 约束：`kp_id` 唯一；索引：`(course_id, name)`、`(course_id, category)`、`(course_id, document_id)`、`(course_id, document_id, name)`、`PRECEDES.course_id`

### 为什么关系类型用英文，中文放属性

- Neo4j 的关系类型不能参数化，只能字符串拼进 Cypher；英文类型更安全、可枚举、可白名单。
- 中文名是展示层需求，放属性里，前端直接读。
- `create_relationship` 和 `create_relationships_bulk` 都对 `rel_type` 做白名单校验，非法回退 `RELATED_TO`；抽取合并阶段则会先把非法类型记作 `invalid_relation_type` 丢弃，不进入入图。**不要移除白名单**。

### 与关系型存储图谱的对比

| 维度 | Neo4j | SQLite 递归 CTE |
|---|---|---|
| 多跳查询 | 原生、简洁 | 递归 SQL，深度受限、可读性差 |
| 变长路径 | `*1..10` | 需手写递归 |
| 图算法 | 内置/可扩展 | 需自己实现 |
| 事务/生态 | 独立服务、运维成本 | 单文件、零运维 |
| 本项目 | ✅ 路径推荐核心 | 只存业务事实 |

### 局限

- Neo4j 不在版本库里：换机器图谱为空，`kp_id` 大面积悬空。这是**演示最大风险**，必须固定演示机。
- 跨库无事务：删除文档/课程要手工两侧清理。
- 单机 Neo4j 没有备份策略；项目只做了 SQLite 自动备份。

## 3.7 为什么用 bge-m3 + SQLite 向量 + numpy，而不是 Chroma/FAISS/HNSW

### 向量化

- DeepSeek **没有 embedding 接口**，所以向量化必须另找供应商；项目选 SiliconFlow 的 `BAAI/bge-m3`，1024 维，中文和多语言效果稳定。
- bge-m3 支持多语言、长文本，适合中英文课程资料。
- 通过 OpenAI 兼容接口调用，和 DeepSeek 共用 `openai` SDK，减少依赖。

### 存储

- 向量存 `t_kp_embedding`，主键 `(course_id, kp_id)`，`document_id` 是普通列。
- 双写：`embedding`（JSON 文本，兼容/可读）+ `embedding_blob`（float32 BLOB，快读）。
- BLOB 比 JSON 体积缩小约 **5.55 倍**，读取不用解析 JSON。
- 检索走 `services/vector_index.py`：numpy `vstack` + L2 归一化 + 矩阵乘 + `argsort`；进程内缓存 TTL 60s。

### 为什么不用 Chroma / FAISS / HNSW

| 方案 | 优点 | 本项目为什么不用 |
|---|---|---|
| Chroma | 开箱即用、持久化 | 额外依赖、额外进程/存储；当前规模用不上 |
| FAISS | 高性能 ANN | 需要建索引、调参；当前 N 小，收益低 |
| HNSW | 万级以上快 | 建索引成本高；5000 条时 numpy 0.42ms 已够 |
| numpy 暴力检索 | 零新依赖、精确、易调试 | ✅ 当前选择 |

**实测依据**：

- N=5,000 时 numpy 约 0.42ms；纯 Python 约 259.8ms，约 620×。
- 论文复现实验中 HNSW 在 9,000 条时比树索引快 20–30×，但当前最大文档只有几十到几百条向量，用不上。
- 不引入 ANN 是**实测驱动的取舍**，不是“不会”。

### 局限

- 进程内缓存多 worker 不共享，靠 TTL 收敛。
- 课程级检索只为已有向量的文档建索引，首次课程级提问可能走关键词降级。
- 重新抽取会整体换 kp_id，旧向量失效，需要重建。

## 3.8 为什么用 DeepSeek

### 理由

1. **OpenAI 兼容接口**：`openai` SDK + `base_url` 即可，切换供应商成本低。
2. **中文能力强**：课程资料以中文为主。
3. **成本低**：相比 GPT-4 级别模型，适合学生项目反复评测。
4. **JSON mode**：支持 `response_format={"type":"json_object"}`，抽取结构化输出更稳定；不支持时自动回退普通模式。

### 参数

- 模型：`deepseek-chat`
- 抽取温度：默认 0.15；评测可传 0；六文档 v1.8 评测用 0.3（⚠️ 温度口径不统一，答辩要说明）
- 抽取 `max_tokens=8192`，超时 60s，单块重试 1 次，并发 4
- 问答温度 0.3，`max_tokens=1024`，超时 15s
- top_k=5

### 局限

- **非确定性**：temperature=0 也可能有波动；单轮 ±0.02 的 F1 差异不能归因于代码改动。
- **依赖网络和额度**：断网/欠费会静默降级或失败。
- **数据合规**：课程文本会发给外部 API，不能说“数据不出校”。
- **成本**：当前没有精确 token 统计；`question_extractor` 里的估算是粗估。
- **没有本地模型实测**：私有化只是接口兼容，未验证 Ollama/vLLM。

## 3.9 其他技术选择

### SSE 而不是 WebSocket

- 问答是**单向流式输出**，SSE 足够。
- SSE 基于 HTTP，穿透代理简单，断线重连逻辑简单。
- WebSocket 适合双向高频通信，本项目不需要。
- 代价：SSE 仍然是一问一答，不支持并发多路复用；`EventSource` 不能带自定义 header，所以前端用 `fetch + ReadableStream` 手动解析 SSE。

### JWT 而不是 Session

- 前后端分离、无状态，JWT 适合。
- 用 `token_version` 解决 JWT 无法主动失效的问题：登出/改密/禁用/改角色时 +1。
- 代价：token 一旦泄露，在有效期内仍可能被用；缓解是短有效期（24h）+ 服务端状态校验（30s TTL）。

### PBKDF2 而不是 bcrypt/argon2

- Python 标准库 `hashlib.pbkdf2_hmac` 即可，无需额外依赖。
- 100,000 次迭代，SHA-256，16 字节盐。
- bcrypt/argon2 更抗 GPU，但需要第三方库；对课程项目，PBKDF2 已足够。
- 答辩时不要说“最安全”，要说“在零额外依赖下的合理选择”。

### 没有 ORM

- 手写 SQL，表和查询完全可控，便于展示数据库设计。
- 代价：没有类型安全、迁移靠手写、重复代码多。
- 答辩时可以说：“我们知道 ORM 的好处，但本项目表结构稳定、查询以聚合为主，手写 SQL 更透明。我们没有引入 ORM，但为了避免手工改表，已经引入 SQLAlchemy + Alembic 中的 Alembic 做版本化迁移：基线复用原 DDL，旧库启动时自动对齐并 stamp。”

### 没有 Docker

- 仓库没有 Dockerfile；`docs/项目说明_v2.md` 里的 Docker Compose 是计划稿。
- 当前部署方式是 `python start.py` 本地一键启动，或 `--public` 单端口托管 + 内网穿透。
- 答辩时**不要说“支持 Docker 部署”**，除非现场能拿出 Dockerfile。

## 3.10 技术选型问答（简版）

**Q：为什么不用 LangChain？**
> LangChain 封装的是通用 RAG 流程，但我们的链路很短：embedding → 余弦 → 回查 Neo4j → prompt → 生成。自己写不到 200 行，反而能精确控制 sources 一致性、降级、缓存、融合视图和流式。引入框架会增加调试成本和依赖，当前规模不值得。

**Q：为什么不用 Chroma？**
> Chroma 适合快速做 RAG 原型，但我们只需要“存向量 + 余弦 top-k”。SQLite 已有事务和备份，加一张表就能存；numpy 5000 条 0.42ms，够用。多引入一个组件，部署和演示风险更高。

**Q：为什么不用 MySQL？**
> 单机、数据量小、零运维。SQLite 的 WAL + busy_timeout 足够支撑课程规模；换 MySQL 会增加安装和配置成本，对 8 周项目不划算。

**Q：为什么不用微服务？**
> 当前只有一个后端、一个前端、两个存储，拆微服务会增加网络调用、部署和一致性复杂度，收益为零。分层单体更适合这个规模。

**Q：前端为什么不用 TypeScript？**
> 团队更熟悉 JS，8 周周期优先交付；代价是类型保障弱，后期重构成本高。这是已知取舍。

---

# 第四章 各功能模块详解

> 本章按“这个模块是什么 → 为什么需要 → 代码在哪 → 数据怎么流 → 容易出什么问题”组织。答辩前至少把每个模块的**一句话职责**和**一个核心函数**记住。

## 4.1 认证与用户模块

### 职责

注册、登录、登出、改密、注销、个人资料、头像、账号启停。

### 核心代码

- `api/auth.py`：`/api/v1/auth/*`
- `services/auth_service.py`：登录、注册、改密、token 签发
- `core/security.py`：PBKDF2 哈希、JWT 编解码
- `core/dependencies.py`：`get_current_user`、`require_teacher`、`require_admin`
- `core/user_state.py`：账号态 30s 缓存
- `api/profile.py`、`services/profile_service.py`：资料与头像

### 数据流

```
登录请求 → AuthService.login
  → 查 t_user → 校验 PBKDF2
  → 签发 JWT（sub/username/role/ver/exp）
  → 返回 access_token + user
前端 → localStorage.kg_token
后续请求 → Authorization: Bearer
  → get_current_user → jwt.decode → load_user_state → 校验 token_version
```

### 易错点

- 教师注册必须有邀请码，否则任何人都能获得教师权限。
- 登出/改密后必须递增 `token_version`，否则旧 token 仍有效。
- `must_change_password` 的前后端双层拦截。
- 管理员不是“超级教师”，`require_teacher` 会拒绝 admin。
- 头像 GET 是公开的（`<img>` 不能带 Authorization），不要在这里返回敏感信息。

## 4.2 课程、成员与邀请模块

### 职责

课程 CRUD、加课码、发现课程、申请加入、成员审批/移除、协作教师、邀请链接。

### 核心代码

- `api/courses.py`、`api/course_members.py`、`api/invites.py`
- `services/course_service.py`、`services/member_service.py`
- `core/permissions.py`
- `core/codes.py`：加课码生成
- 表：`t_course`、`t_course_member`、`t_course_invite`

### 数据流

```
创建课程 → 生成 join_code → 写 t_course
        → 写创建者 t_course_member(role=teacher, status=approved, join_source=create)
学生加课 → join-by-code → 根据 join_mode 决定 approved/pending/拒绝
邀请 → t_course_invite(token, role, expires_at)
     → 接受时校验角色/有效期 → 写/更新 t_course_member → 标记 token used
```

### 易错点

- 加课码 + 教师账号一律 pending，防止加课码外泄获得管理权。
- 邀请令牌只能单次使用；并发接受要原子更新。
- 被移除的学生重新加入需要重新审核。
- 课程创建者不能退出/被移除。
- 公开课程的可见性还要看 `status=1 AND governance_status='normal'`。

## 4.3 文档管理与解析模块

### 职责

上传、去重、落盘、解析、状态管理、重试、删除、在线阅读。

### 核心代码

- `api/documents.py`
- `services/document_service.py`
- `services/document_parser.py`
- `core/storage.py`
- 表：`t_document`、`t_document_task`

### 解析细节

- PDF：`pdfplumber` 逐页 `extract_text()`，单页失败不影响整篇。
- TXT/MD：`utf-8 → gb18030 → utf-8 errors=ignore`。
- DOCX：`python-docx` 段落拼接。
- 统一清洗：`\r\n→\n`、压缩 3+ 空行、多空格/制表符。
- 解析为空 → 失败（扫描版 PDF 无文本层）。

### 上传安全

- 扩展名白名单：`.pdf/.docx/.txt/.md`
- 非空、≤50MB、批量≤20
- `_clean_filename` 防路径穿越
- 文件存 `UPLOAD_DIR/{course_id}/{doc_id}_{filename}`，库中存相对路径
- sha256 去重；FAILED 和源文件丢失不参与复用

### 易错点

- 上传先把整个文件读进内存再判断大小（`await file.read()`），大文件占内存；可改流式读取。
- 删除文档要级联清理 Neo4j、向量、学习记录、收藏、题目、融合表、任务产物、本地文件。
- 后台处理中删除文档有保护，否则会留下孤儿节点。

## 4.4 知识抽取模块

### 职责

把纯文本变成结构化的实体和关系。

### 核心代码

- `services/knowledge_extractor.py`
- `services/extraction_cache.py`
- `services/extraction_diagnostics.py`
- `utils/text_processor.py`

### 关键参数

| 参数 | 值 | 位置 |
|---|---|---|
| 分块上限 | 6000 tokens | `knowledge_extractor.py:340` |
| 重叠 | 400 tokens | `:341` |
| 并发 | 4 | `:333` |
| 单块重试 | 1 次 | `:337` |
| 输出上限 | 8192 tokens | `:344` |
| 默认温度 | 0.15 | `:581` |
| 关系置信度阈值 | PRECEDES/RELATED_TO 0.6；CONTAINS/APPLIES_TO 0.5 | `:348` |
| 默认置信度 | 0.8 | `:358` |

### 数据流

```
文本 → chunk_text_for_llm → chunks
     → asyncio.gather(Semaphore(4)) → _extract_single
     → OpenAI chat.completions.create(response_format=json_object)
     → _parse_json（剥 ```json / 截取第一个 { 到最后一个 }）
     → _validate_extraction_payload（逐条丢弃非法项）
     → _merge_results（归一化/去重/过滤）
     → {entities, relations, diagnostics}
```

### 易错点

- JSON 截断：`finish_reason=length` 时要能识别，不能当成功。
- 供应商不支持 JSON mode：自动回退普通模式一次。
- 同名实体合并：保留多描述/类别变体，但信息有损失。
- 关系悬空端点：端点不在实体表的关系会被丢弃。
- 代码符号过滤：`_is_code_symbol` 可能误杀“时间复杂度 O(n)”之类，需要白名单。
- 缓存键必须包含 Prompt 指纹 + 模型 + 温度 + 文本，否则改 Prompt 后命中旧缓存。

## 4.5 知识图谱管理与编辑模块

### 职责

节点/关系写入、查询、手动增删改、图统计。

### 核心代码

- `services/kg_manager.py`
- `core/database.py`：`Neo4jDB`
- `api/graph.py`

### 写入优化

- 节点：单条 Cypher + `UNWIND` 批量 MERGE，原来逐条是 N 次往返。
- 关系：按类型分组，每组一条 `UNWIND`，最多 4 次往返。
- `create_relationship` 的 `rel_type` 白名单校验；非法回退 `RELATED_TO`。
- 删除关系用 `elementId(r)`，不再传 `rel_type`。

### 易错点

- MERGE 键含 `document_id`，跨文档同名节点不合并。
- `kp_id` 只在 `ON CREATE` 生成，更新不会换 id。
- 删除节点要同时清收藏/学习记录，并使文档向量失效。
- 图谱读取默认 `limit=500/800`，大图会截断。

## 4.6 RAG 问答模块

### 职责

基于课程图谱回答问题，返回答案和来源，支持流式。

### 核心代码

- `api/qa.py`
- `services/qa_service.py`
- `services/embedding.py`
- `services/vector_index.py`

### 数据流

见 2.10。核心函数：`ask_with_sources`、`_ask_blocking`、`stream_answer`、`search_related_nodes_with_mode`、`_vector_search`、`_keyword_search`。

### 易错点

- `sources` 与上下文必须同源，不要检索两次。
- 没有 embedding key 时静默降级，日志要能看到。
- 课程级检索只为已有向量的文档建索引。
- 融合源节点要排除，否则问答会引用已折叠的旧节点。
- LLM 失败返回固定文案，不把堆栈暴露给用户。

## 4.7 学习路径模块

见 2.11。核心是 `PRECEDES` 入边、变长路径、降级 `CONTAINS`。

## 4.8 学习记录、收藏与进度模块

### 职责

学生标记掌握、取消掌握、收藏知识点、查询进度。

### 核心代码

- `api/learning.py`、`services/learning_service.py`
- `api/favorites.py`、`services/favorite_service.py`

### 设计

- `t_learning_record` 唯一键 `(user_id, course_id, kp_id)`。
- `kp_name` 快照：重新抽取换 kp_id 后，可按同名回挂。
- `t_student_favorite` 唯一键 `(user_id, course_id, kp_id)`，独立于学习状态。
- 标记掌握要求课程成员 + 图谱节点存在；取消掌握不校验成员、幂等（退出课程后仍可清理自己的数据）。

### 易错点

- kp_id 悬空：重新抽取后旧记录可能指向不存在的节点。
- 删除节点/文档要清对应记录。
- 收藏的 `kp_name` 缺失时从 Neo4j 回填。

## 4.9 题库模块

### 职责

五题型 CRUD、分页筛选、覆盖率、文档导入、批量启停、删除（有作答则软删）。

### 核心代码

- `api/questions.py`
- `services/question_service.py`
- `services/question_importer.py`
- 表：`t_question`、`t_question_kp`、`t_question_favorite`、`t_question_import_batch`

### 设计

- `q_type`：SINGLE / MULTI / JUDGE / FILL / ESSAY。
- 一题多知识点：`t_question_kp` + 部分唯一索引保证“最多一个主知识点”；`t_question.kp_id` 是主知识点的冗余投影。
- 导入默认停用暂存，教师确认后启用。
- 已作答的题删除时软删停用，保留作答记录。

## 4.10 自动标注模块

见 2.12.2。核心是三层证据 + 融合 + 六道写库闸门。

## 4.11 推荐与召回模块

### 职责

根据学情推荐题目，支持随机/薄弱强化/复习巩固/路径新知识/进阶/混合等模式。

### 核心代码

- `services/question_recommender.py`
- `services/question_recall.py`
- `api/practice.py`

### 七信号（权重和 = 1）

| 信号 | 权重 | 含义 |
|---|---:|---|
| 薄弱度 | 0.30 | 掌握度越低越优先 |
| 遗忘到期 | 0.20 | 越久没练越优先 |
| 难度适配 | 0.15 | 目标难度 = 1 + 4×掌握度/100 |
| 新颖度 | 0.10 | 没做过优先 |
| 最近答错 | 0.10 | 错题优先 |
| 图谱重要性 | 0.05 | 度数高优先 |
| 语义相关度 | 0.10 | 与最近错题向量的最大余弦 |

> ⚠️ 口径说明：有的文档写“8 信号”，是把“难度适配/分桶”另算了一个信号；当前代码 `question_recommender.py` 里实际是 **7 个权重项**，权重和 = 1.00。答辩时以代码为准，遇到文档口径不一致要主动说明。

### 召回层五通道

| 通道 | 配额 | 含义 |
|---|---:|---|
| outer | 0.35 | 路径下一步 |
| due | 0.25 | 到期复习 |
| weak | 0.20 | 掌握度低 |
| wrong | 0.10 | 错题 kp + 一跳邻居 |
| semantic | 0.10 | 最近错题向量检索知识点 |

- 默认 `RECALL_MODE=bias`：未命中召回的 kp 题目得分 ×0.7，**不丢题**。
- `filter` 模式只在题库 ≥2000 时才有意义；实测 Recall@K 均值 0.8267、最低 0.2，不满足 0.95 安全阀。
- Recall@K 只证明“不丢题”，不证明“推荐提升学习效果”。

### 题目 Recall@K 到底怎么算

定义：

```text
Recall@K = |OFF_topK ∩ ON_all| / K
```

- **OFF（基线）**：关闭召回层，候选池 = 全量题库；取打分最高的前 K 题作为“真值”。
- **ON（召回）**：开启召回层，候选池 = 召回后的题目集合；`debug_top=BIG` 取**全部**候选。
- 两者用同一学生、同一模式、同一 seed，**只切换召回开关**。
- K 默认 30（count=10 的 3 倍），避免只看最终返回的 10 题。

`backend/eval_question_recall.py` 的做法：

1. 取 course 65 有作答记录的学生（当前是 5 人）；
2. 每人 × 6 种模式（weak/review/new/advanced/mixed/random）= 30 个场景；
3. 每个场景跑 OFF（`RECALL_ENABLED=False`, `debug_top=30`）和 ON（`RECALL_ENABLED=True`, `debug_top=100000`）；
4. 真值 `T = OFF` 的前 30 题；候选 `C = ON` 的全部题；
5. `hit = |T ∩ C|`，`Recall@K = hit / K`；
6. 汇总均值、最小值、低于 0.95 的场景数。

当前结果要分两种配置说：

| 配置 | Recall@30 均值 | 最小值 | 低于 0.95 | 候选池 |
|---|---:|---:|---:|---:|
| `bias`（当前默认） | **1.0000** | 1.0000 | 0/30 | 120 → 120（不丢题） |
| `filter`（规模化，3121 题） | **0.8267** | **0.2000** | 6/30 | 3120 → 2673（−14.3%） |

> ⚠️ 口径说明：早期文档里的 **0.9867** 是历史一次评测的均值；当前 `eval_data/eval_report_question_recall.json` 在 bias 默认下是 **1.0000**。答辩时要说明配置，不能只报一个数。
>
> **bias 的 1.0 是设计保证，不是“推荐很准”**：bias 只给未命中召回的题降权，不删题，所以全量 top-K 一定还在候选池里。真正有信息量的是 `filter` 的 0.8267——它说明硬过滤会丢掉约 17% 的题，所以我们没有默认用 filter。
>
> 另外，这里的“真值”是**全量打分器的 top-K**，不是人工标注的“好题”。所以 Recall@K 衡量的是“召回层有没有漏掉全量打分本会推荐的题”，不是“推荐是否真的提升学习效果”。

## 4.12 练习与批改模块

见 2.12.3 / 2.12.4。核心是服务端判分、答案只在提交后下发、主观题教师批改。

## 4.13 仪表盘与学情监测

### 职责

仪表盘展示课程/用户/文档/节点/关系统计；教师端查看学生进度。

### 核心代码

- `services/dashboard_service.py`
- `services/teacher_service.py`
- `api/dashboard.py`、`api/teacher.py`

### 实现

- SQLite 计数 + Neo4j 节点/边/类别/关系分布。
- 按 `allowed_course_ids` 收敛，避免越权统计。
- 图库异常时整体退化为 0，不抛 500。
- 教师监测：学生集合 = approved 学生成员 ∪ 有学习记录的学生；进度 = 已掌握 / 课程知识点总数；“当前学习/推荐学习”现场调用 `PathRecommender.recommend_next`，不持久化。

### 局限

- 实时聚合，不是离线指标仓库；数据量大时会慢。
- 前端只写 `MASTERED`，`LEARNING/RECOMMENDED` 基本不用。
- 图库不可用时统计全是 0，容易误判。

## 4.14 管理员模块

见 2.14。核心是用户、课程治理、资源、系统监控、审计、融合。

## 4.15 知识融合模块

见 2.13。核心是候选生成、评分、LLM 消歧、审核、Dry Run、折叠、撤销。

## 4.16 文档阅读器与 AI 悬浮窗

### 阅读器

- PDF：pdfjs-dist 分页渲染、文本层、搜索、缩放、目录、阅读进度。
- TXT/MD：自研 TextViewer，可见行范围、搜索高亮、目录推导。
- DOCX：docx-preview 排版还原，不支持文内搜索。
- 右侧知识面板：全文知识点 + 当前阅读位置提到的知识点（按可见正文真实文本匹配）、AI 讲解、掌握/收藏。
- 阅读进度/笔记存 localStorage，按用户+文档隔离；换设备会丢。

### AI 悬浮窗

- 登录后全局挂载，教师/学生共用。
- 默认带当前课程和文档。
- 与 `StudentQaTab` 共享 `useAiChatStore`，历史按 `chat_{userId}_{courseId}` 分桶。
- 支持总结、出题、解释选中内容、总结选中内容、选中内容出题；复用 `/api/v1/qa/ask`，上下文最多 1500 字。

## 4.17 孤岛模块：答辩时怎么处理

### `git_analyzer.py` / `git_kg_manager.py`（已删除）

- 原约 1000 行（1015 行），实现 Git 历史分析、LLM commit 语义分析、Neo4j 建模、版本恢复影响评估。
- 无 API、无前端、计划书未提；2026-11-29 技术债清理时**已整体删除**。
- **答辩口径**：“这是早期探索的代码版本分析原型，没有纳入最终产品范围；当前产品聚焦课程文档图谱，相关代码已在技术债清理中删除。”

### `question_extractor.py`

- 已实现 LLM 抽题，但没有调用方；实际导入走规则解析。
- **口径**：“我们做过 LLM 抽题的实验，但最终选择规则解析，因为试题导入要求答案准确、可审计，规则解析更可控。LLM 抽题代码保留但未启用。”

### `relation_completion.py`

- 只有 CLI，没有路由。
- **口径**：“这是离线的关系补全实验脚本，用于尝试补 PRECEDES 边，没有接入产品流程。”

### `/api/v1/kg/*`

- 已收口到 `/api/v1/kg`（旧 `/api/kg` 仅 deprecated 别名，不进 OpenAPI），仅管理员可用；前端已改用 `/api/v1/graph`。
- **口径**：“这是早期全局图谱接口，没有文档隔离，已经不推荐使用；新接口按课程+文档隔离。”

---

# 第五章 不熟悉模块专项学习

> 本章是给“没有参与该模块开发”的同学准备的速成教程。每一节都按 **通俗解释 → 工作原理 → 项目代码 → 与其他模块的关系 → 可能被问什么** 组织。你不需要会写这些代码，但必须能讲清楚它们在做什么。

## 5.0 先建立一张“技术地图”

```mermaid
flowchart LR
    A["课程文档"] --> B["解析<br/>pdfplumber"]
    B --> C["分块<br/>6000/400"]
    C --> D["LLM 抽取<br/>DeepSeek"]
    D --> E["实体+关系 JSON"]
    E --> F["合并/过滤<br/>工程规则"]
    F --> G["Neo4j 图谱"]
    G --> H["G6 可视化"]
    G --> I["向量化<br/>bge-m3"]
    I --> J["SQLite 向量表"]
    J --> K["余弦检索<br/>numpy"]
    K --> L["RAG 问答"]
    G --> M["PRECEDES 路径"]
    G --> N["题库自动标注"]
    N --> O["推荐/练习"]
```

如果你只能记一句话，记这个：

> **LLM 负责“读懂文本”，工程规则负责“别让它乱来”，Neo4j 负责“存结构”，向量检索负责“找相关”，Prompt 负责“约束回答”。**

---

## 5.1 大模型 API 基础（LLM 是什么、怎么调用）

### 5.1.1 通俗解释

大模型（LLM）像一个“读过很多书的文字接龙机器”。你给它一段文字（Prompt），它根据概率一个词一个词地生成后续内容。

它**不是数据库**，不会“查询”你的课程；它只能根据你放进 Prompt 的内容回答。它也会**编造**（幻觉），所以工程上必须：

- 把课程内容放进上下文（RAG）；
- 用系统提示词约束“没有依据就说没有”；
- 用 JSON mode / 校验 / 重试降低格式错误；
- 用评测集衡量真实效果，而不是相信模型自评。

### 5.1.2 关键概念

| 概念 | 含义 | 在本项目中的体现 |
|---|---|---|
| Token | 模型处理文本的最小单位；中文约 1 字 ≈ 0.7–1 token | 分块 6000 tokens，输出上限 8192 |
| Context window | 一次请求能放多少 token | 决定分块大小和 RAG top_k |
| Temperature | 随机性；0 最确定，越高越发散 | 抽取 0.15/0/0.3；问答 0.3 |
| System prompt | 系统角色约束 | “你是一个精确的知识图谱构建助手，只输出 JSON” |
| JSON mode | 要求模型输出合法 JSON | `response_format={"type":"json_object"}` |
| Streaming | 边生成边返回 | SSE `delta` 事件 |
| max_tokens | 输出上限 | 抽取 8192；问答 1024 |
| finish_reason | 结束原因 | `length` 表示被截断，要提示 |
| usage | token 用量 | 当前未精确统计，是改进点 |

### 5.1.3 项目怎么调用

```python
from openai import OpenAI

client = OpenAI(
    api_key=settings.LLM_API_KEY,
    base_url=settings.LLM_API_BASE,   # https://api.deepseek.com/v1
)

resp = client.chat.completions.create(
    model=settings.LLM_MODEL,          # deepseek-chat
    messages=[
        {"role": "system", "content": "你是一个精确的知识图谱构建助手。请只输出JSON格式的结果。"},
        {"role": "user", "content": prompt},
    ],
    temperature=0.15,
    max_tokens=8192,
    timeout=60,
    response_format={"type": "json_object"},
)
text = resp.choices[0].message.content
```

### 5.1.4 为什么用 OpenAI SDK 调 DeepSeek

DeepSeek 提供 OpenAI 兼容接口，所以可以直接用 `openai` 包，只改 `base_url` 和 `model`。好处：

- 代码简单，不需要为每家供应商写适配；
- 将来换模型（如通义、智谱、本地 vLLM）只需改环境变量；
- 流式、重试、超时等能力复用。

**注意**：兼容不等于完全一致。JSON mode 不被支持时要回退；不同模型的 token 计费、上下文长度、稳定性都不同。

### 5.1.5 可能被问

- **Q：DeepSeek 会把我们的课程数据拿去训练吗？** 答：取决于供应商的数据政策，我们不能替供应商承诺；如果学校有合规要求，应切换到私有化模型。当前项目没有做本地模型实测。
- **Q：temperature=0 就完全确定吗？** 答：不保证。GPU 浮点、批处理、服务端实现都可能带来细微差异；我们实测单轮 F1 有 ±0.02 波动，所以评测取多轮均值。
- **Q：为什么抽取用 0.15，评测用 0.3？** 答：这是历史口径不统一，最新报告已披露；严格评测应固定温度。答辩时如实说，不要假装统一。

---

## 5.2 知识抽取：从一段文字到实体和关系

### 5.2.1 通俗解释

想象你给一个实习生一章教材，让他用荧光笔标出“概念、定理、公式、方法”，再用箭头画出“谁包含谁、谁先学、谁和谁相关、谁应用在哪”。

知识抽取就是让 LLM 做这件事，但要求它输出**固定 JSON 格式**，这样程序才能解析、校验、入库。

### 5.2.2 四类实体、四类关系

| 实体类别 | 例子 |
|---|---|
| 概念 | 二叉树、原子、加速度 |
| 定理 | 牛顿第二定律、中值定理 |
| 公式 | \(F=ma\)、\(O(n\log n)\) |
| 方法 | 前序遍历、滴定分析 |

| 关系 | 方向 | 例子 |
|---|---|---|
| `CONTAINS` | A 包含 B | 树 → 二叉树 |
| `PRECEDES` | A 是 B 的前置 | 数组 → 链表 |
| `RELATED_TO` | 相关 | 栈 ↔ 队列 |
| `APPLIES_TO` | A 应用于 B | 二分查找 → 有序数组 |

### 5.2.3 完整流水线（伪代码）

```python
async def extract(text):
    chunks = chunk_text_for_llm(text, max_tokens=6000, overlap_tokens=400)
    sem = asyncio.Semaphore(4)
    results = await asyncio.gather(*[
        limited_extract(chunk, sem) for chunk in chunks
    ])
    merged = merge_results(results)
    return merged
```

`limited_extract` 内部：

```python
def extract_one(chunk):
    for attempt in range(2):          # 首次 + 1 次重试
        try:
            resp = call_llm(chunk, json_mode=True)
            if finish_reason == "length":
                raise TruncatedError()
            payload = parse_json(resp)
            payload = validate(payload)   # 逐条校验，非法项丢弃
            return payload
        except RetryableError:
            continue
        except JsonModeNotSupported:
            json_mode = False         # 回退普通模式
    raise ExtractionFailed()
```

### 5.2.4 JSON 解析的三级容错

模型不一定老实输出纯 JSON，可能：

- 包在 ```` ```json ... ``` ```` 里；
- 前后有解释文字；
- 输出被截断。

`_parse_json` 的处理顺序：

1. 去掉 markdown 代码围栏；
2. 直接 `json.loads`；
3. 用正则截取第一个 `{` 到最后一个 `}` 再解析；
4. 都失败 → 标记 `json_invalid`。

### 5.2.5 校验与合并：工程规则在这里

`_validate_extraction_payload`：

- 顶层必须是对象，含 `entities` 或 `relations`；
- 单条非法**逐条丢弃**，不整块失败；
- `category/description/evidence` 规整为字符串；
- `unmatched_mentions` 清洗。

`_merge_results`：

- 实体名归一化：全角转半角、空白折叠、纯 ASCII 无空格转大写；
- 代码符号过滤：纯运算符、函数调用、全大写下划线标识符、关键字；
- 同名实体合并：首条为主，其余描述进 `alt_descriptions`，类别进 `category_variants`；
- 关系校验：
  - 类型白名单；
  - 端点非空；
  - 自环丢弃；
  - 端点不在实体表 → `dangling_endpoint` 丢弃；
  - 重复三元组 → `duplicate` 丢弃；
  - 低于置信度阈值 → `low_confidence` 丢弃。

### 5.2.6 为什么分块要重叠 400 tokens

一段话可能是：

> “上述方法的时间复杂度为 O(n log n)。该方法适用于有序数组。”

如果“上述方法”在上一块末尾、解释在下一块开头，不重叠就会丢上下文。400 tokens 的重叠让下一块能看到上一块结尾，解决跨块指代。

代价：token 浪费、可能重复抽取。所以合并阶段要按三元组去重。

### 5.2.7 为什么抽取结果不能直接信

- 模型会臆造关系；
- 关系方向会反（“X 是 Y 的一种”写成 `Y CONTAINS X` 还是反过来）；
- 同一实体在不同块名字不一致；
- JSON 会截断；
- 置信度是模型自评，不代表真实准确率。

所以需要：Prompt 约束 + JSON 校验 + 关系白名单 + 悬空端点过滤 + 置信度阈值 + 人工校对 + Gold 评测。

### 5.2.8 评测指标怎么理解

假设 Gold 有 100 条关系，模型输出 80 条，其中 60 条正确：

- Precision = 60 / 80 = 0.75（输出的有多少是对的）
- Recall = 60 / 100 = 0.60（该找的找回多少）
- F1 = 2PR/(P+R) = 0.667

本项目的“关系主指标”按 `(源, 类型, 目标)` 严格匹配，方向错算错；另外单独报告方向错误率。匹配前做全角/空白/大小写归一化，并有一张在看预测前冻结的别名表。

### 5.2.9 可能被问

- **Q：为什么用单阶段抽取，不先抽实体再抽关系？** 答：单阶段调用次数少、延迟低；但长文档跨块漏抽是主要问题，两阶段是下一步方向。我们做过 v3 两阶段对比，关系 F1 只有 0.3467，主要原因是实体过度抽取、evidence 硬门误杀、输出截断，所以没有切换。
- **Q：怎么保证模型不瞎编？** 答：不能 100% 保证。我们做了 Prompt 负例、JSON 校验、关系白名单、悬空端点过滤、置信度阈值、人工校对和 Gold 评测；但模型仍会臆造，六文档里“臆造”占错误的大头。
- **Q：F1 0.83 是怎么算的？** 答：见 5.2.8；并且要说明是开发集，不是泛化结果。

---

## 5.3 Embedding 与向量检索

### 5.3.1 通俗解释

Embedding 是把一段文字变成一串数字（向量），语义相近的文字，向量方向也相近。

例如：

- “二叉树” → `[0.12, -0.03, ...]`（1024 个数）
- “二叉树的定义” → 向量和上面很接近
- “牛顿第二定律” → 向量和上面差很远

有了向量，就可以用**余弦相似度**找“语义上最相关”的知识点，而不是只靠关键词匹配。

### 5.3.2 余弦相似度

```python
cosine(a, b) = dot(a, b) / (||a|| * ||b||)
```

- 1 表示方向完全相同；
- 0 表示无关；
- -1 表示相反。

本项目在加载向量时先做 L2 归一化，之后**点积就等于余弦**，可以用矩阵乘法一次算完。

### 5.3.3 项目实现

- 模型：`BAAI/bge-m3`，1024 维，SiliconFlow。
- 批量上限 32。
- 存储：`t_kp_embedding`，`embedding` JSON + `embedding_blob` float32 BLOB。
- 检索：`VectorIndex.kp_search(course_id, document_id, q_vec, top_k)`。
- 缓存：`(kind, course_id, document_id)` → numpy 矩阵，TTL 60 秒。
- numpy 不可用或 `VECTOR_FORCE_BRUTE=1` → 纯 Python 余弦。

### 5.3.4 索引新鲜度：`ensure_index` 在做什么

这是答辩最容易被追问的点之一。

每次问答前，`KnowledgeEmbedder.ensure_index(course_id, document_id)` 会：

1. 从 Neo4j 取当前所有 `kp_id`（扣除融合源节点）；
2. 从 SQLite 取已存向量的 `kp_id` 集合和 `model` 集合；
3. 如果模型变了（包括历史 NULL 行）→ `build_index` 全量重建；
4. 如果集合不一致或融合 epoch 变了 → `sync_index` 增量补缺失、删过期；
5. 返回该文档全部向量。

**为什么不能“有向量就跳过”？** 因为重新抽取会整体更换 `kp_id`，旧向量会指向不存在的节点；如果只看“表非空”，索引永远不会重建，问答就会检索到幽灵节点。

**为什么新鲜度只读 `kp_id` 列？** `get_embeddings_by_document` 会反序列化全部向量文本，实测占该步耗时 70%；只读 id 列快得多。

### 5.3.5 为什么索引失效粒度是整文档

教师改一个知识点描述 → 该文档全部向量删除 → 下次问答全量重算。这是有意的简化：增量更新单条向量需要判断描述变化、模型版本、融合映射，复杂且容易不一致；整文档失效更安全，代价是重新调用 embedding API（花钱、慢）。

`delete_embeddings_by_document` 是统一失效入口：文档删除、知识点增删改、融合 apply/revoke 等入口都会调用它。具体调用点数会随重构变化，答辩不必报死数字（代码注释写 7 个，当前实际 grep 到 9 处）。

### 5.3.6 可能被问

- **Q：为什么不用向量数据库？** 答：当前规模小，SQLite 一张表 + numpy 足够；5000 条约 0.42ms。引入 Chroma/FAISS 增加部署和调试成本，收益低。
- **Q：1024 维会不会太大？** 答：bge-m3 固定 1024 维；存储用 float32 BLOB，5000 条约 20MB，可接受。更大规模可以用半精度或降维。
- **Q：余弦和欧氏距离有什么区别？** 答：余弦看方向，欧氏看绝对距离；文本 embedding 通常用余弦，因为向量长度受文本长度影响。
- **Q：如果 embedding 服务挂了怎么办？** 答：问答降级关键词检索，返回 `retrieval_mode=keyword`；自动标注的向量层失效，只剩字面/图谱证据。不会 500。

---

## 5.4 RAG：检索增强生成

### 5.4.1 通俗解释

LLM 不知道你的课程内容。RAG 的做法是：

1. 先把课程知识点存成向量；
2. 用户提问时，把问题也变成向量；
3. 找出最相关的几个知识点；
4. 把这些知识点塞进 Prompt；
5. 让 LLM“根据这些资料回答”。

这样回答有依据，还能返回来源。

### 5.4.2 项目链路

```
问题
 → bge-m3 向量化
 → ensure_index（确保向量最新）
 → 余弦 top-5
 → 按 kp_id 回查 Neo4j
 → 拼成上下文
 → DeepSeek 生成
 → 返回 answer + sources + retrieval_mode
```

### 5.4.3 为什么 sources 必须和上下文同源

如果先 `ask()` 生成答案，再单独检索一遍拿 sources，会出现：

- 同一次提问跑两遍链路（两次 embedding、两次检索）；
- 两次检索结果可能不同（缓存/数据变化），导致“答案引用的来源”和“实际喂给模型的来源”不一致；
- 用户看到 sources 以为是依据，实际上不是。

所以 `ask_with_sources()` 只检索一次，`sources` 就是喂给 LLM 的上下文。

### 5.4.4 降级链

```mermaid
flowchart LR
    A["向量检索"] -->|成功| B["mode=vector"]
    A -->|无 key/异常/空| C["关键词检索"]
    C -->|有结果| D["mode=keyword"]
    C -->|无结果| E["mode=empty"]
    E --> F["LLM 诚实说没有相关内容"]
```

关键词检索：取问题前 20 字符，Cypher `n.name CONTAINS $keyword OR n.description CONTAINS $keyword`，按课程/文档限定。文档级命中不足 top_k 时，从同一文档补足；课程级/全库刻意不补，避免答非所问。

### 5.4.5 为什么 top_k=5

- 太少：上下文不足，前置知识问题容易漏；
- 太多：噪声大、token 成本高、模型容易被无关内容带偏。

5 是经验值，没有做系统性消融。问答测试中 top-3 命中率 95%/90%（历史口径），top-5 足够回答 20/20。改进方向是查询改写、沿 PRECEDES 图扩展召回。

### 5.4.6 可能被问

- **Q：RAG 和直接把整章文档塞给模型有什么区别？** 答：整章可能超过上下文窗口、成本高、噪声大；RAG 只取最相关的 5 个知识点，便宜且可控。但 RAG 依赖检索质量，检索错了回答就会错。
- **Q：怎么避免不同课程知识串用？** 答：所有检索都带 `course_id`，文档级还带 `document_id`；没有课程时用 `allowed_course_ids` 白名单，空列表直接返回空，避免全库扫描。权限层也会校验课程成员。
- **Q：检索不到相关内容怎么办？** 答：返回空上下文，Prompt 要求模型明确说“知识库中没有相关内容”，不拿通用知识冒充课程内容。边界题 1/1 正确拒答，但样本太少。
- **Q：怎么证明 RAG 比不检索好？** 答：诚实说：目前没有做三组基线对比，这是待补实验。现有证据是 20/20 回答正确、top-3 命中率 95%/90%（历史口径），但不能替代对照实验。

### 5.4.7 “top-3 召回”到底是什么（答辩易错点）

先说结论：**项目的“top-3 命中率 95%/90%”是检索命中率（Hit@3），不是回答正确率，也不是严格意义上的平均召回率；而且是依赖原始 `course 5/doc 4` 图谱的历史口径。**

#### 定义与公式

对每道题 \(q\)，人工标注一个预期知识点集合 \(E_q\)；系统检索返回前 3 个知识点 \(R_3\)。项目报告了两个问题级指标：

- **至少命中一个（any-hit）**：
  \[
  Hit@3(q) = \begin{cases}1, & R_3 \cap E_q \ne \varnothing\\0, & \text{否则}\end{cases}
  \]
  20 道课内题中 19 道为 1 → **19/20 = 95%**。
- **全部命中（all-hit）**：
  \[
  Full@3(q) = \begin{cases}1, & E_q \subseteq R_3\\0, & \text{否则}\end{cases}
  \]
  20 道中 18 道为 1 → **18/20 = 90%**。

如果按严格的平均召回率算：

\[
Recall@3 = \frac{1}{|Q|}\sum_q \frac{|R_3 \cap E_q|}{|E_q|}
\]

按报告表格推算（仅 Q16 缺 1 个、Q17 缺 1 个，其余题 top-3 全命中），大约是 **29/31 ≈ 93.5%**；项目没有单独报这个口径。答辩时如果评委追问“召回率怎么算”，要能说清你报的是 **问题级命中率**，不是平均召回率。

#### 项目实际是怎么测的

- `backend/test_qa_testset.py` 对 20 道课内题调用 `search_related_knowledge(..., top_k=3)`，把 top-3 上下文打印并落盘；第 21 道边界题 `expected=[]`，只判拒答，**不参与召回统计**。
- 注意：脚本本身**没有写自动断言**，也没有计算 19/20；`docs/问答测试集.md` 里的 95%/90% 是报告阶段按 `expected_kp` 人工统计的。复跑脚本只会得到 `retrieved_top3` 和回答，需要自己比对。
- 实际 RAG 生成调用 `ask()` 用的是 **top_k=5**，top-3 只是更严格的诊断口径。所以 Q16/Q17 虽然 top-3 没召回全，top-5 补足后回答仍然正确。
- 命中判定是**按知识点名称**看 top-3 里有没有出现；由于上下文字符串包含 description，若用简单字符串包含匹配，描述里出现同名也可能虚高。报告里的 ⚠️/❌ 是人工判的，不能直接拿 `expected in text` 当自动评测。

#### 纯 AI、关键词、向量 RAG 能不能比 top-3 召回

| 方案 | 有没有“检索 top-3 列表” | 能否算 top-3 召回 | 项目是否测过 |
|---|---|---|---|
| 纯 LLM，不检索 | 没有 | **不能**；没有候选列表，指标无定义 | 没测 |
| 纯 LLM + 人工塞“检索词/预期知识点” | 没有排序检索，且属于信息泄漏 | 不能算标准召回；回答正确率也会被抬高 | 没测，也不该这样测 |
| 关键词 `CONTAINS` 检索 | 有 | 能算 | 没测（只有定性描述） |
| 向量 RAG | 有 | 能算 | 测了：95% / 90% |

三个关键点：

1. **纯 AI 没有检索结果**，所以不存在 top-3 召回。你能测的是回答正确率、幻觉率、拒答率，不能测检索命中率。
2. 如果让纯 LLM“自己列 top-3 相关知识点”，那是模型的先验回忆，不是检索系统的候选列表；可以叫“LLM prior Hit@3”，但不能和 RAG 的检索召回直接比较。
3. “纯 AI 加上检索词”如果指把问题关键词拼进 Prompt，那不是检索，仍是纯生成；如果把预期知识点也塞进去，就是**测试泄漏**，数字没有意义。

#### 那“有区别吗”？

- **项目内没有两个可比的 top-3 召回数字**。95% 是单系统（向量 RAG）的诊断结果，不是“向量 vs 纯 AI”或“向量 vs 关键词”的对照结果。
- 从原理上预期：向量检索在**同义/改写/前置关系**问题上更有优势；关键词检索在**题干直接包含知识点名**时也很强。当前 20 道题里约 18 道题干直接包含至少一个预期知识点名（Q15/Q17 是例外，Q10 还有空格差异），所以这个题集天然**偏向关键词**，用它来证明“向量更好”说服力不足。
- 纯 LLM 对 Python OOP 这种常见主题可能也能答对不少，但可能缺少课程依据、引用和边界拒答；RAG 的价值不只是“答对”，还有**来源可追溯 + 课程内约束 + 拒答**。这些也不是 top-3 召回能衡量的。

#### 如果要做公平对比，怎么设计

1. 同一批题、同一套 `expected_kp`，至少四组：纯 LLM、关键词检索、向量 RAG、向量 + PRECEDES 图扩展。
2. 纯 LLM 只报回答正确率/幻觉率/拒答率，**不报 top-3 召回**。
3. 关键词组用同一 `top_k=3`，最好用 jieba 分词 + OR/AND 或 BM25，而不是当前“问题前 20 字符 + 单关键词 CONTAINS”的弱基线。
4. 题集要加入**改写题、不出现知识点名的题、跨知识点前置题、课外诱导题**，否则关键词会被题干里的原词“喂”得太容易。
5. 多轮重复（LLM 非确定性），报告均值、样本量和置信区间；回答正确性最好双人盲评。

#### 答辩口径

> “95% 是 20 道课内题里，向量检索 top-3 至少命中一个预期知识点的比例；90% 是 top-3 命中全部预期知识点的比例。它是检索指标，不是回答正确率。纯 LLM 没有检索列表，谈不上 top-3 召回；关键词基线我们补了一个离线对照（见 5.4.8），公平 jieba/BM25 的 any-hit 约 90%，向量 95%，但纯 LLM 组和完整的四组对照还没做。所以不能说‘RAG 的 top-3 召回比纯 AI 高多少’，只能说在这个题集上向量检索的命中情况，以及 RAG 回答 20/20。要证明 RAG 更好，需要补纯 LLM 与图扩展两组。”

### 5.4.8 实测补充：关键词检索到底多少（2026-11-14）

在 `backend/backup/neo4j_20260905_145113.json` 中找到了与问答测试集完全一致的原始图谱：**course 5、69 个节点、118 条关系（CONTAINS 45 / RELATED_TO 35 / APPLIES_TO 32 / PRECEDES 6）**。在该图谱上离线复现 20 道题，结果如下（只读，未改库）：

| 检索方式 | any-hit | all-hit | macro Recall@3 |
|---|---:|---:|---:|
| **当前 `_keyword_search` 兜底（不补位）** | 0/20 = 0% | 0/20 = 0% | 0% |
| **当前 `_keyword_search` 兜底（不足 3 条用同文档前几个节点补位）** | 1/20 = 5%（补位顺序相关） | 0/20 = 0% | 2.5% |
| **公平 jieba 关键词（名称命中×3 + 描述命中×1）** | 18/20 = 90% | 14/20 = 70% | 80% |
| **BM25 关键词基线** | 18/20 = 90% | 15/20 = 75% | 82.5% |
| **向量 RAG（项目报告口径）** | 19/20 = 95% | 18/20 = 90% | 约 93.5% |

结论：

1. **当前代码里的关键词兜底不是“关键词检索”，而是坏掉的降级路径。** `keyword = question[:20]` 把整句问题前 20 字当成一个 `CONTAINS` 子串，再要求 `n.name CONTAINS $keyword`；节点名“封装”当然不包含“什么是封装？”。实测 20/20 题真实匹配都是 0，补位分支只是返回同文档前 3 个节点：在当前 doc 100 上实测是“信息隐藏 / 成员访问运算符 / 圆点运算符”，在原始 69 节点备份上是按存储顺序的“可调用对象 / 属性字典 / 稀疏矩阵”。两者都和问题无关；具体是哪 3 个依赖存储顺序，所以表中 5% 只是该顺序下的结果。**不要拿 0% 或 5% 说“关键词检索不行”**，这是实现缺陷。
2. **公平关键词基线其实很强**：在这个题集上 any-hit 90%，只比向量 95% 低 5 个百分点；差距主要在 all-hit（70–75% vs 90%）和 macro（80–82.5% vs 93.5%），也就是“多知识点题全命中”和语义/前置关系。
3. **题集本身偏向关键词**：20 题里 18 题题干直接含至少一个预期知识点名，15 题含全部预期名，31 个预期名里 26 个直接出现在题干。所以“关键词 90%”并不奇怪，也不能据此说向量没价值；要拉开差距，需要加入改写题、不出现知识点名的题、跨知识点前置题。
4. **向量也不是碾压**：Q17“学习多态前要掌握什么”向量 top-3 也没召回“继承”，top-5 才补足；真正稳的改进是沿 `PRECEDES` 做图召回，而不是只换检索方式。
5. **⚠️ 数据作用域风险**：截至 2026-11-14，当前 live Neo4j 已经没有 course 5 / document 4，只剩 doc 100（`9_3类和对象.pdf`，51 节点）和 doc 128（`Maven高级.pdf`，27 节点）；而 `backend/test_qa_testset.py` 硬编码 `DOCUMENT_ID = "4"`。直接复跑会检索为空，95% 是历史结果。答辩前必须恢复原始图谱或把测试脚本改到当前有效 doc_id，并确认内容仍是同一份 Python OOP 材料。

**答辩口径**：
> “关键词检索我们补了离线对照：公平的 jieba/BM25 基线在原始 69 节点图谱上 any-hit 约 90%，向量是 95%；差距主要在 all-hit（70–75% vs 90%），也就是多知识点全命中。当前代码里的 `_keyword_search` 只是向量不可用时的兜底，实现很粗糙，实测真实字面匹配是 0，不能代表关键词检索能力。这个对照是离线复原的原始图谱，当前 live 数据已经换过 document_id，复跑前要先恢复。”

---

## 5.5 Neo4j 与 Cypher 基础

### 5.5.1 通俗解释

关系型数据库像 Excel 表格；图数据库像“节点 + 连线”的白板。

- 节点：知识点（`KnowledgePoint`）
- 关系：`PRECEDES`、`CONTAINS` 等
- 属性：节点/关系上的键值对

图数据库擅长回答“从 A 到 B 有没有路径”“B 的前置是谁”。

### 5.5.2 本项目用到的 Cypher

**建节点（批量）**：

```cypher
UNWIND $nodes AS n
MERGE (kp:KnowledgePoint {
  course_id: $course_id,
  document_id: $document_id,
  name: n.name
})
ON CREATE SET kp.kp_id = n.kp_id, kp.created_at = $now
SET kp.category = n.category,
    kp.description = n.description,
    kp.updated_at = $now
```

**建关系（按类型分组）**：

```cypher
UNWIND $rels AS r
MATCH (a:KnowledgePoint {
  course_id: $course_id, document_id: $document_id, name: r.source
})
MATCH (b:KnowledgePoint {
  course_id: $course_id, document_id: $document_id, name: r.target
})
MERGE (a)-[rel:PRECEDES]->(b)
SET rel.relation_type = '前置知识',
    rel.confidence = r.confidence,
    rel.evidence = r.evidence
```

**查前置（变长路径）**：

```cypher
MATCH path = (prereq:KnowledgePoint)-[:PRECEDES*1..5]->(target:KnowledgePoint)
WHERE prereq.course_id = $course_id
  AND target.course_id = $course_id
  AND prereq.document_id = $document_id
  AND target.document_id = $document_id
  AND target.name = $name
RETURN path
ORDER BY length(path)
LIMIT 50
```

### 5.5.3 MERGE 和 CREATE 的区别

- `CREATE` 每次都新建，会重复。
- `MERGE` 先匹配，存在就复用，不存在才创建。
- 本项目的 MERGE 键是 `(course_id, document_id, name)`，所以同一文档同名节点只会有一个。
- `kp_id` 只在 `ON CREATE` 生成，后续更新不会换 id。

### 5.5.4 为什么关系类型要白名单

Neo4j 不允许把关系类型参数化：

```python
# 错误：Cypher 不支持参数化关系类型
session.run("MATCH (a)-[r:$type]->(b)", type=rel_type)

# 实际：字符串拼接
cypher = f"MERGE (a)-[r:{rel_type}]->(b)"
```

如果 `rel_type` 来自用户输入或模型输出，就有 Cypher 注入风险。所以项目先校验 `VALID_RELATION_TYPES`，非法回退 `RELATED_TO`（批量写入也一样回退；抽取合并阶段会先把非法类型记作 `invalid_relation_type` 丢弃）。**这是安全设计，不能删。**

### 5.5.5 可能被问

- **Q：为什么不用 MySQL 存图？** 答：多跳/变长路径在关系型里要递归 CTE，复杂且慢；Neo4j 原生支持。
- **Q：Neo4j 数据丢了怎么办？** 答：当前没有自动备份，这是风险；SQLite 有启动自动备份。换机器必须重新抽取或恢复 Neo4j dump。
- **Q：图谱规模多大？** 答：课程/文档级，单文档通常几十到几百节点；前端一次最多显示 800 节点。
- **Q：怎么防止跨课程连边？** 答：所有 MATCH 都带 `course_id + document_id`，关系写入前检查两端同作用域。

---

## 5.6 SQLite、迁移与双库一致性

### 5.6.1 通俗解释

SQLite 是一个“文件就是数据库”的数据库。项目用它存所有业务事实：用户、课程、文档、题库、作答、收藏、学习记录、向量、审计。

### 5.6.2 表结构怎么组织

24 张表，按领域分：

- 用户与资料：`t_user`、`t_user_profile`
- 课程与成员：`t_course`、`t_course_member`、`t_course_invite`、`t_teacher_invite_code`
- 文档与任务：`t_document`、`t_document_task`
- 学习：`t_learning_record`、`t_student_favorite`
- 题库：`t_question`、`t_question_kp`、`t_question_favorite`、`t_question_embedding`、`t_question_import_batch`
- 向量：`t_kp_embedding`、`t_kp_text`
- 融合：`t_kp_fusion_run`、`t_kp_fusion_candidate`、`t_kp_fusion_map`、`t_kp_fusion_conflict`、`t_kp_fusion_scope`
- 审计：`t_admin_audit_log`

### 5.6.3 迁移机制

- `db/schema.py::_SCHEMA_SQL` 定义建表 SQL。
- `db/migrations.py::_migrate` 负责旧库补列、回填、重建表。
- 启动时 `sql_db.init_tables()` 先建表、再迁移、设 WAL。
- WAL + `busy_timeout=15000ms` 提升并发读写。
- 启动前 `auto_backup()` 用 SQLite backup API 做快照，保留 10 份。

**为什么迁移要小心顺序？** 例如 `idx_kp_emb_scope` 建在 `(course_id, document_id)`，而旧库的 `document_id` 列由 `_migrate` 的 ALTER 补齐；如果先建索引再补列，会因列不存在报错。这类顺序约束在 CLAUDE.md 里专门记过。

### 5.6.4 双库一致性

SQLite 和 Neo4j 没有分布式事务。项目策略：

1. **按固定顺序清理**，每一步幂等，失败返回错误可重试。
2. 删除文档：Neo4j 图谱 → 向量 → 学习记录 → 收藏 → 任务产物 → 作答 → 题目收藏 → 题目 → 导入批次 → 融合表 → 文件 → 文档行。
3. 删除课程：先在 SQLite 单事务清所有子表，再清 Neo4j 课程图谱和文件；图库/文件失败只写返回报告，不把已删课程变失败。
4. 删除用户：只有没有任何业务数据时才物理删除，否则引导禁用。
5. 没有补偿事务/消息队列；这是已知局限。

### 5.6.5 可能被问

- **Q：两套数据库怎么保证一致？** 答：不能保证强一致；我们用手工级联顺序 + 幂等 + 失败可重试 + 报告。这是当前架构的明确代价。
- **Q：为什么不用一个数据库？** 答：业务事实和图遍历的形态不同；SQLite 简单可靠，Neo4j 擅长多跳。强行统一会牺牲一边。
- **Q：迁移出错怎么办？** 答：启动前自动备份；迁移在 `init_tables()` 里执行；失败可回滚到备份。但历史库的列顺序约束需要人工注意。

---

## 5.7 认证与权限：JWT、PBKDF2、token_version

### 5.7.1 通俗解释

- **密码哈希**：数据库不存明文密码，存“加盐后的哈希”。登录时把输入的密码同样哈希，再比较。
- **JWT**：登录成功后服务器发一张“签名通行证”，后续请求带上它，服务器验签就知道你是谁。
- **token_version**：JWT 本身不能撤销；给每个用户一个版本号，改密/登出时 +1，旧 token 里的版本号对不上就失效。

### 5.7.2 项目实现

```python
# 密码哈希
salt = os.urandom(16)
hash_hex = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 100_000).hex()
stored = f"{salt.hex()}${hash_hex}"

# JWT 载荷
{
  "sub": str(user_id),
  "username": username,
  "role": role,
  "ver": token_version,
  "exp": now + 24h
}
```

### 5.7.3 权限模型

见 2.4。重点是：

- 前端守卫只是体验，**后端必须再校验**；
- 课程权限分“读元数据 / 读内容 / 管理”三档；
- 管理员不是超级教师；
- 公开课程只公开元数据，不公开内容。

### 5.7.4 可能被问

- **Q：JWT 泄露了怎么办？** 答：24 小时有效期 + 服务端 `token_version` 校验；用户可改密/登出使旧 token 失效。但不能做到立即吊销所有已泄露 token，除非引入黑名单。
- **Q：为什么不用 OAuth2？** 答：本项目是校内课程系统，没有第三方登录需求；JWT + 密码足够。OAuth2 适合对接学校统一身份认证，是未来方向。
- **Q：密码为什么不用 bcrypt？** 答：PBKDF2 是标准库，零额外依赖；100,000 次迭代对课程项目够用。bcrypt/argon2 更抗 GPU，但需要第三方库。
- **Q：怎么防越权？** 答：每个课程/文档/题目接口都做服务层权限校验；练习接口曾漏校验，已修复并有 14 条测试。

---

## 5.8 异步、并发、缓存、重试与幂等

### 5.8.1 通俗解释

- **同步**：一个人做完一件事再做下一件。
- **异步**：等网络时先去干别的，结果回来再处理。
- **并发**：同时处理多个任务。
- **缓存**：把常用结果放近处，避免重复计算。
- **重试**：失败后再试一次。
- **幂等**：同一个操作执行多次，结果和执行一次一样。

### 5.8.2 项目中的体现

| 机制 | 位置 | 作用 |
|---|---|---|
| `asyncio.to_thread` | QA、抽取、自动标注 | 把同步 OpenAI/Neo4j 调用丢到线程池，避免阻塞事件循环 |
| `asyncio.Semaphore(4)` | 抽取 | 限制同时调用 LLM 的块数 |
| `_running_docs` | 文档处理 | 防止同一文档被重复处理 |
| 进程内信号量 | 后台上传 | 限制并发处理文档数 |
| 抽取缓存 | `extraction_cache.py` | 相同文本+Prompt+模型+温度不重复调用 |
| 向量缓存 | `vector_index.py` | TTL 60s，避免每次问答重载矩阵 |
| 账号态缓存 | `user_state.py` | TTL 30s，减少 JWT 校验查库 |
| 登录限流 | `api/auth.py` | 8 次/10 分钟 |
| 重试 | 抽取单块 1 次 | 只重试限流/超时/网络/JSON/结构错误 |
| 幂等 | 邀请接受、收藏、取消掌握、融合撤销 | 重复调用不产生副作用 |

### 5.8.3 为什么同步代码跑在 async 端点里是个问题

FastAPI 的 `async def` 端点运行在事件循环上。如果里面直接调用同步 OpenAI/Neo4j：

- 整个事件循环被阻塞；
- 其他请求只能等；
- 高并发时表现为“服务卡住”。

项目在 QA 链路用 `asyncio.to_thread` 包住整段同步逻辑，抽取用 `to_thread` 包住单块调用；但很多其他端点仍是同步阻塞。这是已知技术债。

### 5.8.4 多 worker 的坑

以下状态都是**进程内**的：

- `DocumentService._running_docs`
- `_semaphore_state`
- `metrics`
- `user_state`
- 登录限流计数
- 向量缓存

多 worker 部署时：

- 同一个文档可能被两个 worker 同时处理；
- 缓存/限流/指标不共享；
- `RECONCILE_ON_STARTUP` 可能误标另一个 worker 的任务。

当前项目按单 worker 设计；如果要多 worker，需要把状态外置到 Redis/数据库。

### 5.8.5 可能被问

- **Q：上传大文件会不会卡住服务？** 答：批量上传是后台任务，立即返回；但 `await file.read()` 会把整个文件读进内存，50MB 上限下可接受，仍有优化空间。
- **Q：怎么防止重复点击创建重复数据？** 答：邀请/收藏/学习记录有唯一键和幂等逻辑；课程创建没有强幂等，靠前端禁用按钮，这是可改进点。
- **Q：缓存会不会脏？** 答：向量缓存 TTL 60s，多 worker 靠 TTL 收敛；索引失效会 `invalidate()` 本进程。极端情况下最多 60s 不一致。

---

## 5.9 知识融合与实体消歧

### 5.9.1 通俗解释

同一份文档里，模型可能把“CNN”和“卷积神经网络”抽成两个节点。融合就是判断它们是不是同一个概念；如果是，读图时折叠成一个。

### 5.9.2 为什么难

- 词面相似不等于同义：“原子”和“原子核”很像，但是上下位；
- 类别相同不代表同义：同一文档大部分都是“概念”；
- 上下文相同也不一定：同一段话可能讲两个相关概念；
- LLM 可能误判，所以不能让 LLM 单独决定。

### 5.9.3 项目做法

1. **硬负门**：两节点间有 `CONTAINS/PRECEDES/APPLIES_TO` 边 → 禁止自动融合（它们是上下位/依赖，不是同义）。
2. **评分**：词面 0.40 + 上下文 0.20 + 描述互含 0.30 + 语义 0.10；类别作乘性惩罚（同 1.0、近 0.85、冲突 0.60）；子串按长度比惩罚。
3. **分档**：≥0.86 SAME；0.62–0.86 送 LLM；0.45–0.62 UNCERTAIN；<0.45 不建候选。
4. **LLM 只判“是否同一概念”**，不决定谁是规范节点；规范节点由确定性规则选。
5. **异常必须 UNCERTAIN**，绝不 SAME。
6. **Dry Run 默认**，正式应用需 confirm。
7. **Neo4j 只读**，映射写 SQLite；读图时 `fold_graph` 折叠。
8. **可撤销**：映射置 REVOKED，epoch+1，向量失效。

### 5.9.4 可能被问

- **Q：为什么自动融合 F1 是 0？** 答：这是有意的保守策略：错误融合比漏融合代价高，所以自动融合闸门压到几乎不自动合并，其余都转人工/LLM。0 不是失败，是“0 误融”。
- **Q：为什么只做文档内？** 答：跨文档同名可能是同一概念，也可能是不同上下文；当前没有足够 Gold 数据支撑，且会破坏文档隔离。跨文档融合是未来工作。
- **Q：LLM 不可用怎么办？** 答：REVIEW 档直接落 UNCERTAIN，人工复核；不会自动判 SAME。

---

## 5.10 推荐与召回

### 5.10.1 通俗解释

推荐系统要回答：“这个学生现在最该做哪道题？”

项目不是深度学习，而是**规则打分**：

1. 先判断学生哪些知识点薄弱、哪些该复习、哪些错了；
2. 给每道候选题打 7 个分，加权求和；
3. 按分数排序，再做分桶/配额/题型均衡。

### 5.10.2 七信号

见 4.11 的表。核心思想是“最近发展区”：题不能太简单，也不能太难；目标难度随掌握度上升。

### 5.10.3 召回层

召回层先缩小“该关注哪些知识点”，避免全题库打分：

- outer：路径下一步；
- due：到期复习；
- weak：掌握度低；
- wrong：错题及邻居；
- semantic：最近错题向量检索。

默认 `bias` 模式：未命中的 kp 题目 ×0.7，**不丢题**。`filter` 模式会硬过滤，实测 Recall@K 最低 0.2，不满足安全阀。

### 5.10.4 可能被问

- **Q：推荐效果怎么证明？** 答：只证明了召回安全（bias 默认 Recall@K=1.0，filter 规模化 0.8267；0.9867 是早期口径），没有证明学习效果；需要回放评估或课堂试点。
- **Q：权重怎么来的？** 答：手写常量，只对第 7 个信号做过开关 A/B；没有完整消融。这是局限。
- **Q：为什么用规则不用机器学习？** 答：没有足够学生作答数据训练；规则可解释、可调、冷启动可用。等数据积累后再考虑学习排序。

---

## 5.11 G6 图谱可视化与 SSE 前端

### 5.11.1 G6 数据合同

后端返回：

```json
{
  "nodes": [
    {"id": "kp_5_ab12cd34", "label": "二叉树", "type": "concept",
     "properties": {"category": "概念", "confidence": 0.9, "is_manual": false}}
  ],
  "edges": [
    {"id": "e123", "source": "kp_5_ab12cd34", "target": "kp_5_ef56gh78",
     "type": "PRECEDES", "label": "前置知识", "properties": {"confidence": 0.8}}
  ],
  "total_nodes": 120,
  "truncated": false
}
```

前端 `buildGraphData` 转成 G6 格式，按类型上色，按状态加 badge/形状。

### 5.11.2 四种布局怎么选

| 布局 | 适合 | 实现 |
|---|---|---|
| 树图 | 看层级/包含关系 | dagre，LR |
| 环图 | 看全貌/度数分布 | concentric |
| 网图 | 看关联 | force |
| 个性化 | 看当前学习节点周围 | radial，焦点节点 |

### 5.11.3 SSE 前端

- 不用 axios，因为 XHR 不能边到边读增量。
- 用 `fetch` + `ReadableStream` + `TextDecoder({stream:true})`。
- 按 `\n\n` 分帧，解析 `event` / `data`。
- 处理中文跨 chunk、CRLF、注释心跳、残帧。
- 60 秒无事件主动 abort；支持用户停止。
- 非 SSE/失败回落同步接口。

### 5.11.4 可能被问

- **Q：G6 节点多了会不会卡？** 答：会。前端限制 800 节点，超出截断；更大规模需要后端分页/子图/聚类。
- **Q：为什么不用 Canvas 自己画？** 答：G6 已经封装布局、交互、事件、缩放，自己写成本高。
- **Q：SSE 和 WebSocket 区别？** 答：SSE 单向、基于 HTTP、简单；WebSocket 双向、需要握手和连接管理。问答只需要单向流，SSE 够用。

---

## 5.12 题库导入、判分与批改

### 5.12.1 导入为什么用规则而不是 LLM

- 试题有固定格式（题号、选项、答案区），规则解析准确、可审计；
- LLM 可能改题、编答案；
- 导入要求“原文抽取”，不是“自动命题”；
- 成本低、速度快。

### 5.12.2 判分归一化

```python
def normalize_judge(ans):
    true_set = {"对", "正确", "是", "true", "t", "1"}
    false_set = {"错", "错误", "否", "false", "f", "0"}
    ...
```

多选按集合比较，顺序无关；单选严格相等；填空/解答不自动判。

### 5.12.3 主观题批改

- 作答时 `grade_status=PENDING`，`score=0` 占位；
- 教师批改后 `GRADED`，`grade_source=TEACHER`，`is_correct=score>=60`；
- 支持重批；批量最多 200 条；
- 没有 LLM 自动批改，原因是 rubric 一致性、成本、可信度。

### 5.12.4 可能被问

- **Q：学生能不能在提交前拿到答案？** 答：不能。出题接口不返回答案/解析，只有 `/practice/submit` 返回；这是修复过越权问题后的设计。
- **Q：多选题少选算对吗？** 答：不算，必须集合完全相等；这是严格判分，教师可改。
- **Q：为什么不做自动批改主观题？** 答：主观题评分标准难统一，LLM 评分不可解释且可能偏差；当前选择教师人工批改，保证可信度。

---

# 第六章 核心算法与技术原理

> 本章的目标是让你能回答“哪些是你们自己做的、哪些是调库、算法到底怎么跑”。答辩时最忌讳把第三方能力说成自研。

## 6.1 先划清边界：自研 / 二次开发 / 第三方

| 能力 | 性质 | 说明 |
|---|---|---|
| 文档解析 | 第三方库集成 | pdfplumber、python-docx |
| 分块算法 | **自研工程实现** | 按行累加 token + 重叠窗口 |
| Prompt 设计 | **自研** | 决策树、方向自检、负例、领域规则 |
| LLM 抽取 | 第三方模型调用 + 自研工程约束 | DeepSeek + JSON 容错/校验/合并/过滤 |
| 实体/关系合并去重 | **自研规则** | 名称归一化、同名合并、悬空端点过滤、置信度阈值 |
| 图存储与查询 | 第三方数据库 | Neo4j + 手写 Cypher |
| 向量化 | 第三方模型 | bge-m3 |
| 向量存储 | **自研设计** | SQLite JSON + float32 BLOB 双写 |
| 向量检索 | **自研实现** | numpy 矩阵 + L2 归一化 + top-k + TTL 缓存 |
| 索引新鲜度 | **自研算法** | kp_id 集合比对 + 模型漂移 + 融合 epoch |
| RAG 编排 | **自研** | 检索 + 回查 + prompt + sources 一致性 + 降级 + 流式 |
| 图谱可视化 | 第三方库 + 自研配置 | AntV G6 + 四布局/样式/交互 |
| 学习路径 | 第三方图查询 + 自研规则 | Cypher 变长路径 + 排序/降级 |
| 自动标注 | **自研三层证据融合** | 字面/向量/图谱加权 |
| 推荐 | **自研启发式打分** | 七信号 + 召回 + 分桶/配额 |
| 知识融合 | **自研流程 + 第三方 LLM 辅助判断** | 候选/评分/分档/审核/折叠 |
| 判分 | **自研规则** | 题型归一化 |
| 论文算法复现 | 第三方库 + 自研实验 | sklearn/HNSW/Bloom 对照，不是产品算法 |

**一句话**：项目没有自研大模型、没有自研图数据库、没有自研 ANN 索引；真正的自研是“Prompt 工程 + 工程规则 + 检索编排 + 评测体系 + 业务闭环”。

## 6.2 分块算法

### 目标

把长文本切成 ≤6000 tokens 的块，并保留 400 tokens 重叠，解决跨块指代。

### 伪代码

```python
def chunk_text_for_llm(text, max_tokens=6000, overlap_tokens=400):
    lines = text.splitlines()
    chunks = []
    current = []
    current_tokens = 0

    for line in lines:
        line_tokens = estimate_tokens(line)
        if current_tokens + line_tokens > max_tokens and current:
            chunks.append("\n".join(current))
            current = take_tail(current, overlap_tokens)
            current_tokens = estimate_tokens(current)
        current.append(line)
        current_tokens += line_tokens

    if current:
        chunks.append("\n".join(current))
    return chunks
```

### token 估算

- 中文：字符数 / 1.5
- 其他：字符数 / 4

这是估算，不是 tiktoken 精确计数；目的是控制块大小，不要求精确。

### 为什么按行切，不按固定字符

按行切尽量不切断段落/句子，保留语义完整性；超长行才硬切。

### 复杂度

O(N)，N 为字符数；内存 O(max_tokens)。

## 6.3 抽取结果合并、去重与置信度

### 6.3.1 名称归一化

```python
def normalize_name(name):
    name = unicodedata.normalize("NFKC", name)  # 全角转半角
    name = re.sub(r"\s+", " ", name).strip()
    if name.isascii() and " " not in name:
        name = name.upper()
    return SYNONYM_MAP.get(name, name)
```

### 6.3.2 代码符号过滤

丢弃：

- 纯运算符（`+`、`==`）；
- 函数调用形式（`foo()`）；
- 全大写下划线标识符（`MAX_SIZE`）；
- 编程关键字（`public`、`class`）。

**为什么**：课程文档里出现代码符号很常见，但它们是代码元素，不是知识点。

**坑**：`O(n)` 这类复杂度表达式一度被误杀，后来通过白名单修正。

### 6.3.3 同名实体合并

```python
merged = {}
for ent in entities:
    key = normalize_name(ent["name"])
    if key not in merged:
        merged[key] = ent
    else:
        merged[key]["alt_descriptions"].append(ent["description"])
        merged[key]["category_variants"].append(ent["category"])
        merged[key]["alt_evidences"].extend(ent.get("evidences", []))
```

主记录保留第一条的 name/description/category；其他描述/类别作为变体保留，不丢信息。

### 6.3.4 关系过滤

按顺序：

1. 类型不在白名单 → `invalid_relation_type`
2. 端点为空 → `invalid_endpoint`
3. 归一化后自环 → `synonym_split`
4. 端点不在实体表 → `dangling_endpoint`
5. 重复三元组 → `duplicate`
6. 置信度低于阈值 → `low_confidence`

阈值：

| 关系 | 阈值 |
|---|---:|
| PRECEDES | 0.6 |
| CONTAINS | 0.5 |
| APPLIES_TO | 0.5 |
| RELATED_TO | 0.6 |

缺省置信度 0.8。

### 6.3.5 为什么置信度不是真实准确率

`confidence` 是模型自评，可能过高或过低；真实准确率只能通过 Gold 评测计算。答辩时不要说“置信度 0.9 所以准确率 90%”。

## 6.4 向量检索的数学

### 6.4.1 余弦相似度

\[
\cos(\mathbf{q}, \mathbf{v}) = \frac{\mathbf{q} \cdot \mathbf{v}}{\|\mathbf{q}\|_2 \|\mathbf{v}\|_2}
\]

### 6.4.2 项目优化

加载向量时先归一化：

\[
\hat{\mathbf{v}} = \frac{\mathbf{v}}{\|\mathbf{v}\|_2}
\]

之后：

\[
\cos(\mathbf{q}, \mathbf{v}) = \hat{\mathbf{q}} \cdot \hat{\mathbf{v}}
\]

所有向量组成矩阵 \(V \in \mathbb{R}^{N \times 1024}\)，查询向量 \(\hat{q}\)：

\[
s = V \hat{q}^T
\]

一次矩阵乘法得到 N 个分数，再 `argsort` 取 top-k。

### 6.4.3 复杂度

- 暴力检索：O(N × d)，d=1024。
- N=5,000：约 0.42ms（numpy）。
- N=100,000：约 8ms 级别，仍可用；但内存和加载成本上升，才考虑 ANN。

### 6.4.4 为什么不用近似最近邻

- ANN 有召回损失，需要调 `efSearch`；
- 当前 N 小，精确检索更快更简单；
- 引入 HNSW 需要新依赖和建索引时间；
- 论文复现实验证明 HNSW 在 9,000 条时快 20–30×，但当前规模用不上。

## 6.5 索引新鲜度算法

### 问题

重新抽取会整体更换 `kp_id`；如果只判断“表里有没有向量”，旧向量永远不重建。

### 算法

```python
def ensure_index(course_id, document_id):
    current = neo4j_current_kp_ids(course_id, document_id) - fused_sources
    stored = sqlite_stored_kp_ids(course_id, document_id)
    models = sqlite_embedding_models(course_id, document_id)

    if models != {EMBEDDING_MODEL}:
        return build_index(...)       # 模型漂移：全量重建

    if current != stored or fusion_epoch_changed(...):
        return sync_index(...)        # 集合差异：增量补删

    return load_vectors(...)
```

### 增量同步

- `current - stored`：新增 kp_id → embed 后插入；
- `stored - current`：过期 kp_id → 删除；
- 交集：保留。

### 为什么融合 epoch 也参与

知识融合后，读图会折叠源节点；如果向量索引还包含源节点，问答会检索到“已折叠”的节点。融合操作会 epoch+1，`ensure_index` 检测到后重建，保证问答与图谱一致。

## 6.6 学习路径的图遍历

### 方向约定

```
A -[:PRECEDES]-> B  => A 是 B 的前置
```

### 前置查询

Cypher 变长路径 `*1..5`：

- 深度限制防止无限递归；
- 结果按路径长度排序；
- 无 PRECEDES 时降级 CONTAINS。

### 下一步推荐

不是简单的“所有后继”，而是：

1. 找当前已掌握节点的后继；
2. 对每个后继，检查它的**全部**前置是否都已掌握；
3. 只有全部满足才推荐；
4. 按前置数量降序（越“基础”的后继越优先）；
5. 最多 10 个。

### 目标路径

`*1..10`，起点必须无入边，按长度排序，最多 5 条。

### 复杂度

由 Neo4j 图遍历决定，受深度和节点度数影响；限长 + LIMIT 控制最坏情况。

### 已知不足

- 无环检测；
- PRECEDES 质量未充分评测；
- 路径可能因抽取缺失而断裂，降级 RELATED_TO 只是提示，不是真正路径。

## 6.7 自动标注的三层证据融合

### 公式

\[
score = \frac{0.45 \cdot lex + 0.45 \cdot vec + 0.10 \cdot graph}{0.45 + 0.45 + 0.10}
\]

只在可用证据层上归一化；某层不可用（如没有向量）时，权重按比例分配。

### 各层

- `lex`：名称出现在题干 1.0、选项 0.7；名称越长加分；单字名称不参与。
- `vec`：余弦 <0.35 记 0，否则线性拉伸到 [0,1]。
- `graph`：首轮候选沿 PRECEDES/CONTAINS 一跳扩展，衰减 0.45；纯图扩展不能自动写库。

### 阈值

- 入候选：0.30
- 自动写库：0.60

### 为什么这样设计

- 字面匹配精确但召回低；
- 向量召回高但可能语义漂移；
- 图谱扩展补充“题目没提但相关”的知识点；
- 加权融合比单一信号稳。

### 评测

- 关向量：hit@1 0.4667、hit@3 0.8000、MRR 0.6549
- 开向量：hit@1 0.7000、hit@3 0.8833、MRR 0.7883
- 这是弱标签的真实留一评估，不是人工 Gold；hit@5 反而下降，说明候选网变宽。

## 6.8 推荐算法

### 掌握度

\[
mastery = 0.5 \cdot accuracy_{decayed} + 0.5 \cdot self\_report
\]

- 时间衰减半衰期 14 天；
- 自评：MASTERED=1、LEARNING=0.5；
- 没有练习数据时用自评；没有自评时默认 50。

### 七信号加权

\[
score = 0.30 \cdot need + 0.20 \cdot due + 0.15 \cdot diff + 0.10 \cdot novelty + 0.10 \cdot wrong + 0.05 \cdot importance + 0.10 \cdot semantic
\]

### 难度适配

\[
target\_difficulty = 1 + 4 \cdot \frac{mastery}{100}
\]

掌握度越高，推荐难度越高（1–5）。

### 质量惩罚

全班正确率 <0.2 或 >0.95 且作答 ≥3 次 → ×0.7（区分度差）。

### 分桶与配额

- `weak` / `review` / `new` / `advanced`
- `mixed`：40/25/20/15
- 同知识点题数上限：`ceil(count/3)`
- 题型均衡两轮挑选，不足回填

### 召回层

见 4.11。重点是 `bias` 模式不丢题，`filter` 模式有覆盖损失。

### 诚实边界

- 这是启发式排序，不是学习效果模型；
- 权重手写，没有完整消融；
- Recall@K 只证明召回安全。

## 6.9 知识融合评分

### 公式（简化）

\[
score = (0.40 \cdot lexical + 0.20 \cdot context + 0.30 \cdot desc + 0.10 \cdot semantic) \times type\_factor \times substring\_penalty
\]

- 只对有区分度的信号加权；
- 类别不作加项，作乘性惩罚，避免“类别相同”给所有实体对垫地板分；
- 子串按长度比惩罚，避免“原子/原子核”被误判同义；
- 显式等价式“甲（乙）”托底 0.70；
- 规范化同名托底 0.70。

### 分档

| 分数 | 决策 |
|---|---|
| ≥0.86 | SAME（自动候选） |
| 0.62–0.86 | LLM 消歧 |
| 0.45–0.62 | UNCERTAIN |
| <0.45 | 不建候选 |

### 硬负门

- 两节点间有 CONTAINS/PRECEDES/APPLIES_TO → 禁止自动融合；
- `is_manual` 节点默认不被当作源折掉。

### 规范节点选择

人工 → confidence 高 → 定义非空 → 度数高 → 创建早 → kp_id 字典序。LLM 不参与“谁是规范节点”。

### 为什么如此保守

错误融合会把两个不同概念合成一个，导致图谱、问答、路径全部出错；漏融合只是多一个节点，人工可补。所以宁可漏，不可错。

## 6.10 判分算法

### 单选

```python
normalize(answer) == normalize(user_answer)
```

### 多选

```python
set(normalize_each(answer)) == set(normalize_each(user_answer))
```

### 判断

```python
TRUE_SET = {"对", "正确", "是", "true", "t", "1"}
FALSE_SET = {"错", "错误", "否", "false", "f", "0"}
```

### 填空/解答

不自动判分，进入教师批改队列。

### 分数

- 客观题：100/0；
- 主观题：教师给 0–100，≥60 记答对；
- `grade_source`：AUTO / TEACHER / LLM（当前 LLM 未使用）。

## 6.11 性能数据与复杂度

| 指标 | 数值 | 出处 |
|---|---|---|
| 分数块 6000/400 | — | `knowledge_extractor.py:340` |
| 4 并发 | — | `:333` |
| 文档解析+抽取 | 4 份均值 6.74–10.81s，最大 11.37s | 系统使用说明 §5.4 |
| QA 21 题 | 均值 1.61s，最大 2.55s | 问答测试集 |
| 向量检索 N=5,000 | 0.42ms | 题库与推荐设计 §13.7 |
| 纯 Python N=5,000 | 259.8ms | 同上 |
| BLOB 体积 | 缩小 5.55× | 同上 |
| 抽取调用 | 12 次/171k tokens/58.8s（四章） | v3 对比报告 |
| 推荐 Recall@30 | bias 1.0（不丢题）；filter 0.8267（最低 0.2）；0.9867 为早期口径 | 题库与推荐设计 §13.8、`eval_report_question_recall.json` |
| 融合候选闸门 | P 0.909 / R 1.0 / F1 0.952 | 融合报告 §9 |

### 复杂度总结

- 分块：O(N)
- 抽取：O(chunks) 个并发请求，墙钟约 O(chunks/4)
- 合并去重：O(E + R)
- 向量检索：O(N×1024)
- 路径：受图遍历深度/度数影响
- 推荐：O(候选题数 × 信号数)
- 融合：小文档 O(n²)，大文档分桶

## 6.12 哪些不是“算法”

答辩时不要把以下内容说成自研算法：

- G6 的力导向/树/环布局：第三方库实现，项目只配置参数；
- Neo4j 的变长路径：数据库能力，项目写 Cypher；
- DeepSeek 的抽取/生成：第三方模型，项目设计 Prompt 和校验；
- bge-m3 的向量化：第三方模型；
- numpy 的矩阵乘法：第三方库；
- LLM 消歧：第三方模型，项目设计分档和降级契约。

正确表述：“我们**设计并实现了**检索编排、融合规则、标注融合、推荐打分、评测体系；底层模型和数据库使用成熟第三方能力。”

---

# 第七章 数据库与数据流转

## 7.1 存储分工

| 存储 | 内容 | 访问方式 |
|---|---|---|
| SQLite `backend/data/app.db` | 用户、课程、成员、文档、任务、题库、作答、收藏、学习记录、向量、融合、审计 | `sql_db` 单例，手写 SQL |
| Neo4j | `KnowledgePoint` 节点、四类关系 | `db` 单例，手写 Cypher |
| 本地文件 | 上传文档、头像、备份、任务中间产物 | `core/storage.py` |

**没有 ORM，没有分布式事务。**

## 7.2 SQLite 表清单（24 张）

> 以 `backend/app/db/schema.py` 当前 `CREATE TABLE` 为准。文档中“22/23 张”的说法已过时。⚠️

| # | 表 | 主键 | 关键字段/索引 | 作用 |
|---|---|---|---|---|
| 1 | `t_user` | `user_id` | `username UNIQUE`、`role`、`is_active`、`must_change_password`、`token_version` | 账号 |
| 2 | `t_user_profile` | `user_id` | 头像、真名、学校、学号/工号等 | 资料 1:1 |
| 3 | `t_course` | `course_id` | `course_code UNIQUE`、`join_code UNIQUE`、`teacher_id`、`status`、`join_mode`、`is_public`、`governance_status` | 课程 |
| 4 | `t_course_member` | `member_id` | `UNIQUE(course_id,user_id)`、`role`、`status`、`join_source` | 成员关系 |
| 5 | `t_course_invite` | `invite_id` | `token UNIQUE`、`role`、`status`、`expires_at` | 课程邀请 |
| 6 | `t_teacher_invite_code` | `invite_id` | `code UNIQUE`、`status`、`created_by` | 教师注册邀请码 |
| 7 | `t_document` | `doc_id` | `course_id`、`uploader_id`、`file_sha256`、三状态、计数、抽取起止时间 | 文档 |
| 8 | `t_document_task` | `doc_id` | `stage`、`status`、`attempts`、`artifacts`、`heartbeat_at` | 断点续跑任务 |
| 9 | `t_learning_record` | `record_id` | `UNIQUE(user_id,course_id,kp_id)`、`document_id`、`kp_name`、`status`、`mastery_level` | 学习记录 |
| 10 | `t_student_favorite` | `id` | `UNIQUE(user_id,course_id,kp_id)`、`document_id`、`kp_name` | 知识点收藏 |
| 11 | `t_kp_embedding` | `(course_id,kp_id)` | `document_id`、`embedding` JSON、`embedding_blob`、`model` | 知识点向量 |
| 12 | `t_kp_text` | `(course_id,kp_id)` | `document_id`、`name`、`category`、`description` | 图谱不可用时的降级缓存 |
| 13 | `t_question` | `question_id` | `q_type`、`stem`、`options`、`answer`、`analysis`、`difficulty`、`source`、`is_active`、`import_batch_id` | 题库 |
| 14 | `t_question_kp` | `(question_id,kp_id)` | `score`、`source`、`is_primary`；部分唯一索引保证每题最多一个主知识点 | 一题多知识点 |
| 15 | `t_question_favorite` | `id` | `UNIQUE(user_id,question_id)`、`course_id` | 题目收藏 |
| 16 | `t_question_embedding` | `question_id` | `text_hash`、`embedding`、`embedding_blob`、`model` | 题目向量（懒构建） |
| 17 | `t_question_import_batch` | `batch_id` | `course_id`、`document_id`、`source`、`total/imported/needs_review`、`status` | 导入批次 |
| 18 | `t_answer_record` | `record_id` | `user_id`、`question_id`、`user_answer`、`is_correct`、`score`、`grade_source`、`grade_status`、`comment` | 作答/批改 |
| 19 | `t_admin_audit_log` | `log_id` | `operator_*`、`action`、`target_*`、`result`、`detail`、`ip`、`user_agent` | 审计 |
| 20 | `t_kp_fusion_run` | `run_id` | `course_id`、`document_id`、`mode`、`status`、计数、`config_json` | 融合批次 |
| 21 | `t_kp_fusion_candidate` | `candidate_id` | 双方 kp_id/name/category、`score`、`score_detail`、`decision`、`status` | 融合候选 |
| 22 | `t_kp_fusion_map` | `fusion_id` | `UNIQUE(course_id,document_id,source_kp_id)`、`target_kp_id`、`status` | 融合映射 |
| 23 | `t_kp_fusion_conflict` | `conflict_id` | `conflict_type`、`status` | 融合冲突 |
| 24 | `t_kp_fusion_scope` | `(course_id,document_id)` | `epoch`、`indexed_epoch` | 融合/向量新鲜度 |

### 索引设计要点

- 所有高频查询都有索引：课程、文档状态、成员状态、题目课程/文档/知识点、作答用户/课程、收藏用户/课程、向量作用域。
- `t_question_kp` 有部分唯一索引：`uq_qkp_primary ON (question_id) WHERE is_primary=1`，保证一题最多一个主知识点。
- `t_kp_embedding` 的作用域索引建在 `_migrate`，不是 `_SCHEMA_SQL`，因为旧库要先补 `document_id` 列。

## 7.3 Neo4j 图模型

### 节点

```cypher
(:KnowledgePoint {
  kp_id: "kp_5_ab12cd34",
  course_id: 5,
  document_id: 101,
  name: "二叉树",
  category: "概念",
  description: "...",
  confidence: 0.9,
  is_manual: false,
  alt_descriptions: [...],
  category_variants: [...],
  created_at: "...",
  updated_at: "..."
})
```

### 关系

```cypher
(a:KnowledgePoint)-[:PRECEDES {
  relation_type: "前置知识",
  course_id: 5,
  document_id: 101,
  confidence: 0.8,
  evidence: "...",
  is_manual: false,
  is_inferred: false
}]->(b:KnowledgePoint)
```

### 四类关系

| 英文 | 中文 | 方向 |
|---|---|---|
| `PRECEDES` | 前置知识 | A 是 B 的前置 |
| `CONTAINS` | 包含 | A 包含 B |
| `RELATED_TO` | 相关概念 | 无方向语义 |
| `APPLIES_TO` | 应用 | A 应用于 B |

### 约束/索引

- `kp_id_unique`：`kp_id` 唯一。
- `kp_course_name`：`(course_id, name)`。
- `kp_course_category`：`(course_id, category)`。
- `precedes_course`：`PRECEDES.course_id`。
- `kp_course_doc`：`(course_id, document_id)`。
- `kp_course_doc_name`：`(course_id, document_id, name)`。

## 7.4 ID 体系与引用关系

| ID | 生成方式 | 作用域 | 是否稳定 |
|---|---|---|---|
| `user_id` | SQLite AUTOINCREMENT | 全局 | 稳定 |
| `course_id` | SQLite AUTOINCREMENT | 全局 | 稳定 |
| `doc_id` | SQLite AUTOINCREMENT | 全局 | 稳定 |
| `kp_id` | `kp_{course_id}_{uuid8}` | 全局唯一 | **重新抽取会变** |
| 节点 MERGE 键 | `(course_id, document_id, name)` | 文档内 | 名称不变则稳定 |
| `question_id` | SQLite AUTOINCREMENT | 全局 | 稳定 |
| 关系 id | Neo4j `elementId(r)` | 实例内 | 重建后变 |

### 逻辑外键

- `t_learning_record.kp_id`、`t_student_favorite.kp_id`、`t_question.kp_id`、`t_question_kp.kp_id`、`t_kp_embedding.kp_id` 都指向 Neo4j 节点，但**没有物理外键**。
- 重新抽取换 kp_id 后，这些记录可能悬空。
- 缓解：`kp_name` 快照，可按同名回挂；但没有完整迁移。
- 答辩时要主动说：“这是双存储架构的代价，我们预留了名称快照，完整的新旧 kp_id 映射是下一步。”

## 7.5 向量表设计

```sql
CREATE TABLE t_kp_embedding (
  course_id    INTEGER NOT NULL,
  document_id  INTEGER,
  kp_id        TEXT NOT NULL,
  embedding    TEXT NOT NULL,       -- JSON 数组，兼容/可读
  embedding_blob BLOB,              -- float32，快读
  model        TEXT,                -- 模型名，检测漂移
  updated_at   TEXT,
  PRIMARY KEY (course_id, kp_id)
);
```

### 为什么主键不含 document_id

因为 `kp_id` 全局唯一，`(course_id, kp_id)` 已足够；`document_id` 是普通列，用于作用域查询和删除。语义上依赖 kp_id 生成规则，这是一个隐含耦合。

### 为什么双写

- JSON 可读、兼容旧代码；
- BLOB 读取快、体积小；
- 读取优先 BLOB，缺失时回落 JSON。

### 题目向量

`t_question_embedding` 是懒构建缓存，只有自动标注才写；常年为空是正常的，不代表功能失效。

## 7.6 级联删除

### 删除文档（`DocumentService._delete_document_cascade`）

顺序：

1. Neo4j 删除该文档图谱；
2. `t_kp_embedding`；
3. `t_learning_record`；
4. `t_student_favorite`；
5. 任务中间产物 + `t_document_task`；
6. `t_answer_record` → `t_question_favorite` → `t_question`（先子表后父表；课程通用题 `document_id IS NULL` 保留）；
7. `t_question_import_batch`；
8. 融合 5 表；
9. 本地文件；
10. `t_document` 行。

### 删除课程（`CoursesMixin.delete_course`）

单事务内清 SQLite 子表，再清 Neo4j 和文件。顺序：

`t_kp_embedding` → `t_question_embedding` → `t_question_import_batch` → `t_kp_text` → 融合 5 表 → `t_student_favorite` → `t_learning_record` → `t_course_invite` → `t_course_member` → `t_question_favorite` → `t_answer_record` → `t_question_kp` → `t_question` → `t_document_task` → `t_document` → `t_course`。

### 删除节点

清该 kp_id 的收藏、学习记录，并使文档向量失效。

### 删除用户

只有 `count_user_references == 0` 才物理删除，否则引导禁用。

### 为什么顺序重要

- 子表先于父表，否则外键/逻辑悬空；
- 题目必须最后删，因为作答/收藏/知识点关联都引用它；
- Neo4j 和文件失败不回滚 SQLite，只写报告。

## 7.7 数据流全景

```mermaid
flowchart TB
    subgraph 文档
        F["文件"] --> D["t_document"]
        D --> P["parsed.txt"]
        P --> E["extracted.json"]
    end

    subgraph 图谱
        E --> KP["Neo4j KnowledgePoint"]
        KP --> REL["四类关系"]
    end

    subgraph 向量
        KP --> KPE["t_kp_embedding"]
        KPE --> VI["VectorIndex 缓存"]
    end

    subgraph 学习
        KP --> LR["t_learning_record"]
        KP --> FAV["t_student_favorite"]
        KPE --> RAG["RAG 问答"]
        REL --> PATH["学习路径"]
        KP --> LABEL["题目自动标注"]
        LABEL --> QKP["t_question_kp"]
    end

    subgraph 题库
        Q["t_question"] --> QKP
        Q --> AR["t_answer_record"]
        AR --> GRADE["批改"]
    end

    subgraph 融合
        KP --> FUS["t_kp_fusion_*"]
        FUS --> FOLD["读图折叠"]
    end
```

## 7.8 事务与一致性

- SQLite 单库事务可靠；WAL + busy_timeout。
- Neo4j 单库事务可靠。
- **跨库无事务**：不能保证“SQLite 删了、Neo4j 也删了”。
- 策略：固定顺序、幂等、失败可重试、报告残留。
- 风险：删除课程时 SQLite 已提交、Neo4j 失败 → 图谱残留；下次重试可能找不到课程行。当前用返回报告提示，没有自动补偿。

## 7.9 迁移、备份与恢复

### 启动顺序

1. `_audit_secrets()`：检查密钥配置，只告警。
2. `auto_backup()`：SQLite backup API 快照，保留 10 份。
3. `init_tables()`：建表 + 幂等迁移 + WAL。
4. `ensure_default_teacher()` / `ensure_default_admin()`。
5. `reconcile_interrupted()`：收敛残留任务。
6. `db.init_schema()`：Neo4j 约束/索引。

### 迁移的坑

- `ADD COLUMN` 不支持 CHECK，旧库的 CHECK 约束不会补。
- 重建表迁移（题型 CHECK、角色加 admin）需要关外键、事务、行数校验、AUTOINCREMENT 续号、`foreign_key_check`。
- 列顺序敏感（见 5.6.3）。

### 备份

- SQLite 有自动备份；Neo4j **没有**。
- 演示前必须备份/固定演示机图谱。
- 换机器后 Neo4j 为空 → 图谱、问答、路径全部退化。

## 7.10 数据规模与扩展

当前规模：

- 课程：个位数到几十。
- 文档：每课程几份到几十份。
- 单文档知识点：几十到几百。
- 向量：单文档几十到几百；最大课程可能几千。
- 题库：几百到几千。

10 倍规模会遇到：

- SQLite 写入竞争；
- 向量加载内存/时间；
- 图谱一次加载 800 节点不够；
- 抽取并发/成本；
- Neo4j 单机查询压力。

扩展方向：

- PostgreSQL + pgvector；
- Neo4j 集群/读写分离；
- 后台任务队列（Celery/RQ）；
- 图谱分页/子图/聚类；
- 多 worker + 外置缓存。

## 7.11 数据库问答

**Q：为什么不用外键约束所有关系？**
> 跨库（Neo4j）无法建外键；SQLite 内部对核心表有外键，但 kp_id 是逻辑外键，因为节点在 Neo4j。强行建物理外键做不到。

**Q：重新抽取后学习记录怎么办？**
> 会悬空。我们有 `kp_name` 快照，可以按同名回挂；但没有完整的新旧 kp_id 映射迁移。这是已知局限，答辩要主动说。

**Q：删除文档为什么这么复杂？**
> 因为数据分散在 Neo4j、SQLite 多张表、本地文件、任务目录。必须按依赖顺序清理，否则留下孤儿数据或外键错误。

**Q：数据库迁移怎么保证不丢数据？**
> 启动前自动备份；迁移在事务里；重建表做行数校验和 `foreign_key_check`。但历史列顺序约束需要人工注意，不能保证零风险。

---

# 第八章 前后端交互与接口机制

## 8.1 请求封装与响应解包

### axios 实例（`src/api/request.js`）

- `baseURL`：`VITE_API_BASE` 或空（开发由 Vite 代理）。
- `timeout`：120 秒。
- 请求拦截：从 `localStorage.kg_token` 注入 `Authorization: Bearer`。
- 响应拦截：
  - 有 `code` 且 `code === 0` → 返回 `data`；
  - 有 `code` 且非 0 → reject `Error(message)`；
  - 无 `code` → 原样返回；
  - 401 → 清 token/user，跳登录；
  - 422 → 取第一条错误；
  - 超时/网络错误 → 中文提示。

### 为什么后端返回 `{code,message,data,timestamp}`

- 业务错误和 HTTP 错误分离：HTTP 200 + `code=4003` 表示越权；
- 前端统一解包，页面只关心 `data`；
- `timestamp` 便于排查。

### 潜在问题

- 如果某个接口只返回 `{code,message}` 而没有 `data`，拦截器会原样返回 body，调用方可能把错误当成功。当前 `error()` 固定带 `data: null`，所以没问题。

## 8.2 路由与角色守卫

### 路由表

| 路径 | 组件 | 角色 |
|---|---|---|
| `/login`、`/register` | 登录/注册 | public |
| `/course-center` | 课程中心 | 登录 |
| `/teacher` | 教师工作台 | 教师；学生被重定向 |
| `/student` | 学生工作台 | 学生/教师；管理员被重定向 |
| `/reader/:docId` | 文档阅读器 | 登录；整页 |
| `/profile`、`/change-password` | 个人中心 | 登录 |
| `/admin/*` | 管理后台 8 页 | admin |
| `/403`、`/:pathMatch(.*)*` | 403/404 | — |

### 守卫逻辑

1. 无 token + 非 public → 登录页（带 redirect）。
2. 已登录访问 login/register → 按角色回首页。
3. `must_change_password` → 强制改密页。
4. `meta.admin` + 非 admin → 403。
5. admin 访问非 admin 页面 → 回 `/admin`。
6. student 访问 teacher/dashboard → 回 `/student`。
7. `afterEach` 设置标题。

**注意**：前端守卫只是体验，后端仍必须校验。学生即使手动改 URL，接口也会 403/4003。

## 8.3 Pinia 状态

### `useAppStore`

- 认证：`token`、`user`、`login/logout`。
- 健康：`backendOnline`、`checkHealth`。
- 课程：`courses`、`currentCourseId`、`fetchCourses`。
- 资料：`profile`、`fetchProfile`。
- 学习上下文：`learningContext`（课程/文档）、`setLearningContext`、`fetchDocuments`。
- 成员：`joinByCode`、`applyToCourse`、`leaveCourse`、`acceptInvite`。

### `useAiChatStore`

- 多会话：`sessions`、`activeId`、`newSession/selectSession/removeSession`。
- 流式：`send`、`stop`、`retry`。
- 持久化：`localStorage.kg_ai_chat_v3`，按 `chat_{userId}_{courseId}` 分桶。
- 限制：30 会话、80 消息、10 来源、20000 字符。
- 超时：60 秒无事件 abort。

### 为什么按用户+课程分桶

- 换账号不能看到上一个用户的对话；
- 不同课程的上下文不同，混在一起会答非所问；
- 本地存储容量有限，分桶便于清理。

## 8.4 API 映射（按域）

| 域 | 前端方法 | 后端端点 | 鉴权 |
|---|---|---|---|
| 认证 | `login/register/changePassword/logout` | `/api/v1/auth/*` | 部分公开 |
| 课程 | `listCourses/getMyCourses/createCourse/...` | `/api/v1/courses/*` | 登录/教师 |
| 成员 | `getCourseMembers/approveMember/...` | `/api/v1/courses/{id}/members/*` | 管理 |
| 邀请 | `createInvite/previewInvite/acceptInvite` | `/api/v1/invites/*` | 登录 |
| 文档 | `uploadDocumentsBatch/getDocuments/retryDocument/deleteDocument` | `/api/v1/documents/*` | 教师/成员 |
| 图谱 | `getGraphV1/createNode/updateNode/deleteNode/createEdge/deleteEdge` | `/api/v1/graph/*` | 成员/管理 |
| 问答 | `ask` / `askStream` | `/api/v1/qa/ask`、`/ask/stream` | 成员 |
| 路径 | `recommendNext/pathToTarget/getPrerequisites` | `/api/v1/learning-path/*` | 登录 |
| 学习 | `markMastered/unmarkMastered/getProgress` | `/api/v1/learning/*` | 登录 |
| 收藏 | `getFavorites/addFavorite/removeFavorite` | `/api/v1/favorites/*` | 登录 |
| 题库 | `listQuestions/createQuestion/...` | `/api/v1/questions/*` | 教师 |
| 练习 | `getPracticeQuestions/recommendQuestions/submitAnswer/...` | `/api/v1/practice/*` | 成员 |
| 批改 | `getPendingGrades/gradeAnswer/...` | `/api/v1/grading/*` | 教师 |
| 管理 | `adminDashboard/adminUsers/...` | `/api/v1/admin/*` | admin |
| 融合 | `adminFusion*` | `/api/v1/admin/fusion/*` | admin |

## 8.5 五个典型调用链

### 链一：登录

```
LoginView.handleLogin
 → store.login
 → api.login
 → POST /api/v1/auth/login
 → AuthService.login
 → t_user 校验
 → JWT
 → localStorage.kg_token
 → router.replace(/course-center)
```

### 链二：批量上传 + 轮询

```
TeacherDocumentsTab
 → useCourseDocuments.doBatchUpload
 → api.uploadDocumentsBatch
 → POST /api/v1/documents/batch-upload
 → DocumentService.process_batch
 → 立即返回 document_id 列表
 → reloadDocuments
 → GET /api/v1/documents?course_id=
 → hasInFlightDoc
 → setInterval 3000ms 轮询
 → 比较 parse/extract/graph 状态
 → 完成/失败提示
```

### 链三：图谱编辑

```
TeacherGraphTab 编辑模式
 → useGraphEditor.submitAddNode
 → api.createNode
 → POST /api/v1/graph/{course_id}/nodes?document_id=
 → KnowledgeGraphManager.create_node
 → Neo4j MERGE
 → loadEditNodes
 → GraphCanvas.refresh
 → G6 setData + render
```

### 链四：流式问答

```
AIChatWidget.send
 → aiChatStore.send
 → qaStream.askStream(fetch)
 → POST /api/v1/qa/ask/stream
 → QAService.stream_answer
 → SSE sources/delta/done
 → readSseEvents
 → 逐字渲染
 → localStorage 持久化
```

### 链五：练习提交

```
StudentPracticeTab.submitCurrent
 → api.submitAnswer
 → POST /api/v1/practice/submit
 → PracticeService.submit
 → 服务端判分
 → 客观题：score 100/0
 → 主观题：PENDING
 → 返回答案/解析（仅此接口）
 → 前端显示结果
```

## 8.6 SSE 细节

- `fetch` 而不是 axios：XHR 不支持流式读取。
- `TextDecoder({stream:true})` 处理中文跨 chunk。
- 统一 CRLF，按 `\n\n` 分帧。
- 跳过 `:` 注释心跳。
- JSON 解析失败时原样返回字符串。
- `finally` 释放 reader lock。
- 非 2xx 或非 `text/event-stream` → 转 Error；调用方决定是否回落同步。

## 8.7 轮询与长任务

| 任务 | 机制 |
|---|---|
| 文档解析/抽取/入图 | 3s 轮询；30 分钟超时；无在途自动停 |
| AI 问答 | SSE，60s 无事件 abort |
| 阅读器 PDF | IntersectionObserver 懒渲染 |
| 阅读进度 | localStorage，节流 1200ms |

## 8.8 竞态与错误处理

- `useLatestRequest`：只接受最后一次读请求；切换课程/文档时 abort 上一次。
- `GraphCanvas`：`loadToken`、`dataVersion`、`rendering/renderQueued`、`renderedVersion` 防止渲染竞态。
- 删除有 5 秒撤销；组件卸载时 flush。
- 401 全局跳登录；403 页面提示；422 显示参数错误。

## 8.9 G6 数据合同与刷新

- 后端节点 `id` 是 kp_id；边 `id` 是 elementId。
- 前端 `NODE_LIMIT=800`；`truncated=true` 显示提示。
- 编辑成功后整体刷新，不局部改 G6 数据，避免状态不一致。
- 换文档时清空画布并作废旧渲染。

## 8.10 前后端已知不一致（答辩可能被问）

| 问题 | 说明 | 影响 |
|---|---|---|
| `join_mode` 管理端映射错误 | 管理端把 `auto/approval/closed` 映射成 `open/approval/invite/code`，`auto`/`closed` 显示英文 | 展示问题，不影响功能 |
| `doc_id` / `document_id` 混用 | 文档接口用 `doc_id`，图谱/问答/学习用 `document_id` | 字段命名不统一，易漏传 |
| `ProfileView` 改密未写回新 token | 后端改密后递增 token_version，旧 token 失效；个人中心只提示成功，没存新 token | 下一次请求 401，是**真实潜在缺陷** ⚠️ |
| `is_placeholder` / `local_stage` | 后端已无这些字段，前端仍在判断 | 死逻辑，不影响主流程 |
| 管理端融合列表用 `list` 而非 `items` | 与其它列表不一致 | 当前匹配，但命名不统一 |
| 文档列表返回数组，课程列表返回分页对象 | 响应形状不同 | 前端需分别处理 |

## 8.11 前后端问答

**Q：为什么用 axios 又用 fetch？**
> 普通请求用 axios（拦截器、统一错误处理）；流式问答必须用 fetch + ReadableStream，因为 XHR 不能边到边读增量。

**Q：前端怎么保证切换课程后不显示旧数据？**
> `useLatestRequest` 给请求编号并 abort 上一次；`GraphCanvas` 用 loadToken/dataVersion 防竞态；store 的 `fetchDocuments` 只接受当前课程的最后一次响应。

**Q：前端权限够不够？**
> 不够，只是体验。后端每个接口都做鉴权；学生改 URL 也会被 403/4003。前端守卫的作用是减少误操作，不是安全边界。

**Q：为什么不用 WebSocket？**
> 问答是单向流，SSE 更简单；WebSocket 适合双向高频，当前不需要。

---

# 第九章 项目亮点与创新点

> 答辩讲创新点最容易翻车：把“用了大模型”说成创新，把“调了 API”说成自研。评委听过太多“我们用了 GPT”。本章帮你把亮点分成四层，并给出**不夸大**的说法。

## 9.1 创新的四个层次

| 层次 | 含义 | 本项目有没有 |
|---|---|---|
| **技术创新** | 新算法、新模型、新理论 | ❌ 没有。没有自研大模型/图算法/ANN |
| **工程创新** | 用工程手段解决真实问题，形成可复用方案 | ✅ 有，且是主要亮点 |
| **业务创新** | 新的业务流程/产品闭环 | ✅ 有 |
| **应用场景创新** | 把成熟技术用到新场景 | ✅ 有，但门槛不高 |

**答辩建议**：主打“工程创新 + 业务闭环”，技术创新如实说“没有自研算法，核心是 LLM + 工程约束 + 评测体系”。

## 9.2 工程创新（最值得讲）

### 亮点一：文档级图谱隔离

- 节点 MERGE 键 `(course_id, document_id, name)`，同名知识点跨文档不合并。
- 图谱、向量、学习记录、收藏、题目关联、融合全部按 `(course_id, document_id)` 隔离。
- 好处：不同资料互不串扰；删除文档只清自己的图；问答有明确上下文。
- 代价：同名节点重复；跨文档关系无法直接建。
- **为什么算亮点**：大部分课程图谱项目默认“一门课一个全局图”，同名合并会污染语义；我们明确选择了文档隔离，并在融合模块里显式处理同义，而不是隐式合并。

### 亮点二：评测纪律

- 开发集 / 封存集分离；
- Gold 在看预测前冻结，SHA256 记录；
- 五轮均值 ± 标准差；
- 不挑轮次；
- 同时报告 strict / core / loose 口径；
- 主动披露 D5/D6 不达标；
- 人工抽样 + 置信区间；
- PDF 独立验证。

**为什么算亮点**：这是很多学生项目缺失的“科研诚信”。从 708 字节玩具文本 0.93 的自我否定，到真实章节 0.1614，再到 0.8312，再到大文档 0.7168，这条曲线本身就是最好的答辩故事。

### 亮点三：抽取可靠性工程

- JSON mode + 不支持时自动回退；
- 错误分类 + 有限重试（只重试可恢复错误）；
- 逐条校验，不整块失败；
- 同名实体保留多描述/类别变体；
- 关系白名单 + 悬空端点 + 自环 + 重复 + 置信度过滤；
- 缓存键含 Prompt 指纹 + 模型 + 温度 + 文本；
- 断点续跑 + sha256 校验；
- 部分分块失败保留成功结果。

**为什么算亮点**：LLM 抽取不是“调一次 API”，真正的工程量在容错、校验、可观测和可恢复。

### 亮点四：RAG 的 sources 一致性

- 检索只跑一次，`sources` 就是喂给 LLM 的上下文；
- 返回 `retrieval_mode`，降级可见；
- 融合视图排除源节点，保证问答与图谱一致；
- 课程级检索只为已有向量的文档建索引，避免隐式计费。

**为什么算亮点**：很多 RAG demo 的“引用”是事后拼的，和答案不一致；我们把一致性作为硬约束。

### 亮点五：向量层工程化

- SQLite JSON + float32 BLOB 双写；
- numpy 矩阵 + L2 归一化 + 批量 top-k；
- 进程内 TTL 缓存；
- 模型漂移/维度不一致保护；
- kp_id 集合增量同步；
- 融合 epoch 联动；
- 不引入 ANN 的实测依据。

**为什么算亮点**：不是“上了向量数据库”，而是“用最小依赖把检索做对、做稳、可解释”。

### 亮点六：知识融合可审计、可撤销

- Neo4j 只读，映射写 SQLite；
- 规范节点确定性选择；
- LLM 只判同义，异常必 UNCERTAIN；
- Dry Run 默认；
- 映射只 REVOKED 不删行；
- epoch + 向量失效；
- 读图折叠纯函数。

**为什么算亮点**：知识融合很容易“改坏图谱且不可恢复”；我们把它做成可审计、可撤销的管理流程。

### 亮点七：降级链完整

- 无 Neo4j → 图谱功能降级，服务仍启动；
- 无 Embedding → 问答关键词检索；
- LLM 失败 → 固定文案，不泄堆栈；
- 融合 LLM 失败 → UNCERTAIN；
- 向量维度异常 → 空结果，不 500；
- 前端 SSE 失败 → 回落同步接口。

**为什么算亮点**：演示现场最容易出问题的是外部依赖；降级链让系统“坏得可见、坏得可控”。

### 亮点八：安全收口

- JWT + token_version 吊销；
- 教师邀请码；
- 最后管理员保护；
- 登录限流；
- 上传文件名清洗/扩展名白名单/大小限制；
- 路径穿越防护；
- 练习接口课程成员校验；
- 审计日志不记密码。

## 9.3 业务创新

### 亮点九：构建—校验—学习闭环

大多数“课程图谱”项目只做到“构建 + 展示”。本项目把图谱接到：

- 教师校对（编辑节点/关系）；
- 学生问答（RAG 带来源）；
- 学习路径（PRECEDES）；
- 题库自动标注（知识点与题关联）；
- 练习/错题本/推荐；
- 学情监测。

**一句话**：图谱不是终点，是学习功能的底座。

### 亮点十：教师“只做校验”

- 机器抽取 + 可视化编辑；
- 手动节点 `is_manual` 受保护，融合不折；
- 抽取失败可重试；
- 题库导入先预览再提交；
- 自动标注只给建议，教师确认后写库。

**价值**：把教师从“建图”变成“审图”，降低使用门槛。

### 亮点十一：可解释的推荐

- 每道推荐题返回分桶、原因、信号；
- 召回层返回通道来源；
- 不是黑盒“猜你喜欢”。

**注意**：可解释不等于有效；效果未验证。

## 9.4 集成创新

- DeepSeek + bge-m3 + Neo4j + SQLite + G6 的组合；
- 文档解析、抽取、图谱、向量、问答、路径、题库、批改、管理、融合十条链路打通；
- 三角色权限、审计、治理；
- 一键启动 + 单端口部署 + 内网穿透。

**这不是“技术突破”**，但它是实打实的系统集成能力。

## 9.5 应用场景创新

- 高校课程（最直接）；
- 在线教育；
- 企业内训；
- 职业培训。

**注意**：场景迁移是合理的，但没有实际客户验证；不要说“已经可用于 enterprise”。

## 9.6 不能声称的创新（红线）

| 不能说 | 为什么 |
|---|---|
| “我们自研了大模型/算法” | 没有；用的是 DeepSeek/bge-m3 |
| “零样本跨学科泛化” | 六文档 D5/D6 只有 0.36–0.38；v1.9.1 是开发集 |
| “数据不出校” | 课程文本发给外部 API |
| “推荐提升学习效果” | 只验证了 Recall@K，没有学习效果实验 |
| “PRECEDES 已充分评测” | Gold 样本极少，早期四章为 0 |
| “字符级原文定位” | 只有分块级证据 + 阅读器联动 |
| “支持 Docker 部署” | 仓库没有 Dockerfile |
| “LLM 自动批改” | 没有；主观题教师批改 |
| “跨课程知识融合” | 明确不做 |
| “7 项指标全部达成” | 抽取逐篇口径 D5/D6 未达标 |

## 9.7 30 秒创新点回答（可直接背）

> 我们的创新不在“训了一个新模型”，而在三件事：
> 第一，**工程闭环**：从文档解析、LLM 抽取、JSON 容错、关系校验、入图、向量、RAG、路径、题库到批改，整条链路打通，不是单点 demo。
> 第二，**文档级隔离 + 可审计融合**：同名知识点跨文档不隐式合并，需要合并时走候选扫描、人工审核、Dry Run、可撤销的融合流程，保证图谱不会被悄悄改坏。
> 第三，**评测纪律**：开发集、封存集、六文档无偏复测、人工抽样、置信区间，主动披露 D5/D6 不达标。我们认为，知道自己哪里不行，比只报一个 0.83 更有价值。

## 9.8 创新点证据表

| 亮点 | 证据文件 | 可展示内容 |
|---|---|---|
| 文档级隔离 | `core/database.py` MERGE 键、`database_design.md` | 两份文档同名节点互不覆盖 |
| 评测纪律 | `知识抽取准确率测试报告_六文档_v1.8.md` | 开发集/封存集/六文档/人工抽样 |
| 抽取可靠性 | `knowledge_extractor.py`、`问题修复记录.md` | JSON 回退、重试、断点续跑 |
| RAG 一致性 | `qa_service.py`、`问答测试集.md` | sources 与上下文同源 |
| 向量工程 | `vector_index.py`、`题库与推荐系统设计.md` | 0.42ms@5k、BLOB 5.55× |
| 融合可审计 | `services/fusion/*`、融合报告 | 93 对 Gold、0 误融、可撤销 |
| 降级链 | `qa_service.py`、`main.py` | embedding 缺失走关键词 |
| 业务闭环 | 前端教师/学生页 | 上传→校对→问答→路径→练习 |

---

# 第十章 项目不足与改进方向

> 答辩时“讲不足”不是扣分项，前提是：**说得具体、有证据、有改进思路，不甩锅**。

## 10.1 不足一：关系抽取的跨章节泛化不足

### 事实

- 六文档 v1.8 无偏复测：D1–D4 关系 F1 0.85–0.91；D5/D6 只有 0.3625 / 0.3769。
- 六篇均值 0.7168、pooled 0.7635，整体过 70%，但逐篇不是 6/6 达标。
- 错误归因：臆造 12.2%、方向颠倒 1.4%、完全漏抽 11.4% 等。
- 原因（待进一步归因，不要当结论）：
  - D5/D6 文本更长，跨块关系更容易漏；
  - Prompt 的决策树/负例主要来自“树”章节，化学表达不同；
  - 实体命名不一致，关系两端对不上；
  - 化学的同义/上下位更复杂。

### 改进

1. 对 D5/D6 做和 v1.2→v1.3 一样的错误归因。
2. 如果跨块丢失多 → 两阶段抽取：先全文抽实体并统一命名，再按共现窗口判关系。
3. 如果学科表达差异大 → 为物理/化学补领域少样本。
4. 加强文档级融合与消歧。
5. **评测纪律**：改进前另准备 1–2 章新封存集，金标准先冻结，改完只跑一次。

### 答辩话术

> “我们最大的不足是跨章节泛化。六文档无偏复测整体 0.7168，但 D5/D6 只有 0.36–0.38。我们没有把整体均值包装成‘每篇都过’。下一步先做错误归因，再决定是两阶段抽取还是领域 Prompt，同时另建新封存集，避免又在测试集上调参。”

## 10.2 不足二：PRECEDES 前置关系评测薄弱

### 事实

- 早期四章 Gold 中 `PRECEDES` 为 0。
- 六文档 v1.8 只有 7 条 Gold，样本极少。
- 学习路径完全依赖 `PRECEDES`。
- 没有环检测/报告；限长路径避免死循环，但环仍可能存在。

### 改进

- 至少在一章上补标 PRECEDES，单独报告 P/R/F1。
- 入图后做环检测，有环提示教师。
- 路径推荐增加“无前置/断链”提示。

### 答辩话术

> “学习路径依赖 PRECEDES，但我们早期 Gold 里 PRECEDES 是 0，六文档也只有 7 条，样本不足以支撑强结论。这是我们必须补的评测。当前路径算法本身能用，但路径质量的上限由抽取质量决定。”

## 10.3 不足三：RAG 评估没有基线对比

### 事实

- 21 题、单课程、单轮。
- 课内 20/20、边界 1/1、top-3 命中率 95%/90%（历史口径，依赖原始 doc 4 图谱）。
- 没有纯 LLM、关键词检索、向量 RAG 三组对照。
- 边界题只有 1 题，统计意义弱。
- 回答正确性人工判断，判分规则/人数未记录。

### 改进

- 扩到 50+ 题，课外/诱导题 ≥10。
- 三组同题对照，两人盲评 + 第三人仲裁。
- 把 top-3 召回作为回归基准。
- 增加查询改写/PRECEDES 图召回。

### 答辩话术

> “我们目前只能说‘在这个 21 题集上回答正确率 100%’，不能证明 RAG 比不检索更好。因为没有三组基线对比。这是待补实验，不是已完成结论。”

## 10.4 不足四：推荐效果未验证

### 事实

- bias 默认 Recall@K=1.0（不丢题）；filter 规模化 0.8267、最低 0.2；0.9867 是早期口径。这只证明“召回不丢题”。
- 权重是手写常量，没有完整消融。
- 没有课堂试点/回放评估。
- Recall@K 基于演示数据。

### 改进

- 回放评估：用历史作答按时间切分，看推荐与下次错题的重合率/NDCG。
- 消融：逐个去掉信号，看命中率变化。
- 课堂试点：随机组 vs 推荐组，前后测。

### 答辩话术

> “Recall@K 是安全性指标，不是学习效果。我们只证明了推荐不会把该推的题裁掉，没有证明它能提高成绩。下一步做回放评估，条件允许再做课堂试点。”

## 10.5 不足五：知识融合样本小

### 事实

- 93 对 Gold（SAME 20 / DIFFERENT 73）。
- 候选闸门 F1 0.952，但自动融合 F1 0（保守）。
- 在同一批样本上调过参数，不能当整体准确率。
- 只做单文档；同名不同义在抽取阶段已被合并，不可恢复。

### 改进

- 扩充 Gold，跨学科/跨文档。
- 参数扫描与独立测试集。
- 考虑跨文档融合（需要新的作用域设计）。

### 答辩话术

> “融合的 0.952 是候选闸门，不是自动融合准确率；自动融合我们故意压到 0，避免误融。样本只有 93 对，不能外推。这是‘高精度、低自动化’的取舍。”

## 10.6 不足六：双库一致性与 kp_id 悬空

### 事实

- SQLite 与 Neo4j 无事务。
- 删除顺序手工维护，失败留残留。
- 重新抽取换 kp_id，学习记录/收藏/题目关联可能悬空；只有 `kp_name` 快照。
- Neo4j 没有自动备份，换机器图谱为空。

### 改进

- 增加“删除中”状态 + 后台重试/补偿。
- 新旧 kp_id 映射迁移（按 course_id+document_id+name）。
- Neo4j 定期 dump/恢复脚本。
- 演示机固定 + 录屏备份。

### 答辩话术

> “双库一致性是我们架构的明确代价。当前靠固定顺序、幂等和失败可重试；没有分布式事务。kp_id 悬空我们预留了名称快照，但没有完整迁移，这是下一步。”

## 10.7 不足七：异步与并发

### 事实

- 同步 OpenAI/Neo4j/SQLite 调用跑在 async 端点里，阻塞事件循环。
- 只有问答/抽取等关键路径用了 `to_thread`。
- `_running_docs`、信号量、指标、限流、向量缓存都是进程内状态，多 worker 不安全。
- 上传先读整个文件进内存。

### 改进

- 全面迁移 `AsyncOpenAI` / `run_in_executor`。
- 后台任务队列（Celery/RQ）。
- 外置缓存/限流（Redis）。
- 流式读取上传。

### 答辩话术

> “当前是单 worker 设计，同步调用会阻塞事件循环；我们在问答和抽取上做了线程池隔离，但没有整体异步化。多 worker 部署需要把进程内状态外置，这是架构债。”

## 10.8 不足八：安全与合规

### 事实

- 课程文本发给 DeepSeek/SiliconFlow，不能承诺数据不出校。
- 头像 GET 公开。
- 演示账号弱口令（`demo_teacher/demo_student`，仅 DEV 显示）。
- 历史 `app.db` 曾含密码哈希；现已不入库。
- 没有 HTTPS/反向代理配置。
- `/docs` 默认开放（可用 `DOCS_ENABLED=0` 关闭）。

### 改进

- 私有化模型实测（Ollama/vLLM）。
- 数据脱敏/合规声明。
- 强制 HTTPS、关闭 docs、限制 CORS。
- 删除演示账号或改随机密码。

### 答辩话术

> “我们明确不做‘数据不出校’的承诺，因为课程文本会发给外部 API。如果学校要求私有化，接口是 OpenAI 兼容的，可以接本地模型，但我们还没有实测。”

## 10.9 不足九：部署与运维

### 事实

- 无 Dockerfile；Docker Compose 是计划稿。
- 无进程守护/监控告警。
- Neo4j 无备份。
- SQLite 单文件，多实例不共享。
- `start.py` 是本地一键启动，不是生产部署方案。

### 改进

- Dockerfile + Compose。
- Nginx 反向代理 + HTTPS。
- 健康检查/告警。
- Neo4j 备份脚本。

### 答辩话术

> “当前定位是课程项目和演示系统，部署是本地一键启动 + 内网穿透。生产化需要 Docker、反向代理、备份和监控，这些是规划，不是已完成。”

## 10.10 不足十：代码与文档债

| 问题 | 说明 |
|---|---|
| 巨型组件 | `GraphCanvas.vue` 约 50KB，`DocumentKnowledgePanel.vue` 约 45KB |
| `.bak` 文件 | 4 个历史备份文件残留在源码 |
| 未使用组件/接口 | `CourseSelector.vue`、`api.health`、`api.getStats` 等 |
| 多处裸 `except: pass`（CLAUDE 记 15 处，实际会随重构变化） | 功能静默失效难排查 |
| 文档数字过时 | README 写 74 test/29 docs；实际 80/40；PPT 写 22 表/v1.5/41s |
| v1.9.1 不在工作区 | 答辩版报告与当前代码不一致 |
| `ProfileView` 改密 token bug | 个人中心改密后旧 token 失效，未写回新 token |
| `join_mode` 管理端映射错误 | 展示英文 |
| 无 TypeScript | 类型保障弱 |
| 无移动端 | 窄屏体验差 |

### 答辩话术

> “代码层面我们有几处已知债：巨型组件、少量死代码、文档数字未同步、个人中心改密的 token 处理。这些不影响核心演示，但会影响长期维护；如果继续迭代，会先做模块拆分和文档校准。”

## 10.11 改进路线图

### 短期（1–2 周，答辩前）

1. 统一文档口径：v1.8/v1.9.1、表数量、测试数量、温度。
2. 确认演示机代码与 v1.9.1 是否一致。
3. 修复 `ProfileView` 改密 token。
4. 备份 Neo4j / 固定演示机 / 录屏。
5. 补一页“局限与下一步”，主动披露。

### 中期（1–2 个月）

1. 关系抽取错误归因 + 两阶段实验 + 新封存集。
2. 补 PRECEDES Gold + 环检测。
3. 问答扩题 + 三组基线对比。
4. 推荐回放评估 + 消融。
5. 新旧 kp_id 映射迁移。
6. Docker + Neo4j 备份。

### 长期（3–6 个月）

1. 私有化模型实测。
2. 多 worker + 任务队列 + 外置缓存。
3. 跨文档融合（如果业务需要）。
4. 真实课堂试点 / 用户验证。
5. 图谱分页/子图/聚类，支持大规模课程。

## 10.12 “如果重新设计”怎么答

> “如果重新设计，我会改三件事：
> 第一，**先做评测再扩功能**。我们一开始被玩具数据的 0.93 误导，后来才发现真实章节只有 0.16。应该第一天就冻结 Gold、做封存集。
> 第二，**把长任务从进程内搬到队列**。现在断点续跑和进程内状态能用，但多 worker 和可靠性都受限。
> 第三，**kp_id 生命周期设计**。重新抽取换 id 导致学习记录悬空，应该从第一天就有稳定业务键（course_id+document_id+name）和迁移策略。
> 另外，如果预算允许，会在开发早期就做私有化模型验证，避免答辩时被问数据合规只能回答‘没测’。”

---

# 第十一章 高频答辩问题与参考答案

> 本章共 **100 个问题**，按主题分组。每题给“简洁版”，重要题给“深入版”和证据。答辩时先说简洁版，评委追问再展开；不要一上来背长答案。

## A. 项目基础（12 题）

### Q1. 你们的项目主要解决什么问题？

**简洁版**：
> 传统课程知识图谱依赖专家手工标注，建得贵、建得慢，而且很多建完只用于展示。我们把“上传一份课程文档”变成“自动生成可用的知识图谱”，并让图谱直接服务于问答、学习路径和练习。

**深入版**：
> 三个痛点：构建成本、覆盖范围、建完用不上。我们的链路是文档解析 → 分块 → LLM 抽取实体和四类关系 → Neo4j → 教师校对 → 学生问答/路径/练习。目标不是做一个图谱展示页，而是让图谱成为学习功能的底座。

### Q2. 为什么选择这个选题？

**简洁版**：
> 我们观察到三个条件同时成熟：大模型能读懂教材、图数据库能存结构、RAG 能基于课程内容回答。把三者接起来，正好能解决课程知识图谱落地难的问题。

**深入版**：
> 另外，这个题目有明确的验收指标：文档格式、知识点数量、关系类型、抽取准确率、问答、路径、60 秒处理。它不是一个“讲故事”的题目，而是可以用数据和代码验证的题目，适合我们团队。

### Q3. 系统的主要用户有哪些？

**简洁版**：
> 三类：教师负责建课、上传、校对、题库和批改；学生负责读文档、看图谱、问答、路径和练习；管理员负责用户、课程治理、资源、监控和知识融合审核。

### Q4. 项目最核心的功能是什么？

**简洁版**：
> 最核心的是“文档 → 图谱”的自动构建链路，因为后面的问答、路径、题库都依赖它。图谱质量不行，上层功能都会打折。

**深入版**：
> 如果只选一个演示，我会演示上传一份文档，看它解析、抽取、入图、在 G6 上出现，然后问一个基于这份文档的问题，返回带 sources 的回答。这一条链路能同时证明抽取、图谱、向量、RAG 四件事。

### Q5. 项目与其他同类系统有什么区别？

**简洁版**：
> 三点：第一，文档级隔离，同名知识点跨文档不隐式合并；第二，图谱不是展示页，而是接到问答、路径、题库、批改；第三，评测纪律，主动披露封存集和 D5/D6 不达标。

**不要这样说**：
> “我们的模型更准”“我们的算法更先进”——没有依据，容易被追问。

### Q6. 请介绍一下核心业务流程。

**简洁版**：
> 教师上传文档 → 解析 → 6000 tokens 分块 → DeepSeek 抽取 → 合并去重 → 写 Neo4j → G6 可视化 → 教师校对 → 学生问答/路径/练习。问答是 bge-m3 向量化 + 余弦 top-5 + Neo4j 回查 + DeepSeek 生成。

### Q7. 你们的创新点是什么？

**简洁版**：
> 不是自研模型，而是工程闭环：文档级隔离、抽取可靠性工程、RAG sources 一致性、可审计可撤销的融合、完整评测纪律。

**深入版**：见 9.7 的 30 秒版本。

### Q8. 项目现在完成到什么程度？

**简洁版**：
> 核心链路全部可演示：三角色、文档上传、抽取、图谱、问答、路径、题库、练习、批改、管理、融合。也有明确的未完成项：问答基线对比、推荐效果验证、PRECEDES 评测、私有化模型实测、Docker 部署。

### Q9. 开发过程中最难的点是什么？

**简洁版**：
> 不是调通 API，而是让 LLM 的输出“可控”：JSON 截断、关系方向、同名实体、跨块漏抽、幻觉。我们花最多时间在 Prompt 迭代、校验规则、评测集和错误归因上。

**深入版**：
> 还有一个难点是双存储一致性：SQLite 和 Neo4j 没有事务，删除课程/文档要手工按顺序清理，漏一步就留孤儿数据。

### Q10. 项目最大的不足是什么？

**简洁版**：
> 关系抽取的跨章节泛化。六文档无偏复测整体 0.7168，但 D5/D6 只有 0.36–0.38。我们主动披露，没有把均值包装成“每篇都达标”。

### Q11. 如果只给评委看一个页面，你选哪个？

**简洁版**：
> 教师端的图谱编辑页。它同时展示抽取结果、可视化、人工校对和价值闭环：机器抽完，教师能改，改完学生就能用。

### Q12. 用一句话总结项目价值。

**简洁版**：
> 让教师上传一份文档就能得到一个可看、可问、可练、可导航的课程知识图谱。

---

## B. 技术架构与选型（15 题）

### Q13. 介绍一下系统整体架构。

**简洁版**：
> 前后端分离四层：Vue 3 前端、FastAPI 后端、SQLite + Neo4j 双存储、DeepSeek + bge-m3 外部模型。后端按 api → services → core 分层，19 个路由模块。

**深入版**：见 2.1 的架构图和四层职责。

### Q14. 为什么采用前后端分离？

**简洁版**：
> 前端要处理 G6 图谱、PDF 阅读、SSE 流式，交互复杂；后端要处理 LLM、图数据库、文件解析。分离后各自演进，前端可以独立构建、后端可以独立测试。部署时也可以由后端单端口托管前端产物。

### Q15. 为什么后端用 FastAPI？

**简洁版**：
> Python 生态和 AI 调用天然契合；Pydantic 自动校验；依赖注入适合鉴权；异步支持 SSE 和后台任务；自动生成 OpenAPI 文档。

**深入版**：
> 和 Django 比，我们不需要 ORM/Admin；和 Flask 比，FastAPI 的类型校验和异步更完整。代价是同步阻塞代码会卡事件循环，我们在问答/抽取上做了线程池隔离，但没有整体异步化。

### Q16. 为什么前端用 Vue 3？

**简洁版**：
> 团队熟悉、开发快；Vue Router + Pinia + Element Plus + G6 生态完整；Vite 构建快。不是 React 不行，是 8 周周期优先选熟悉的技术。

### Q17. 为什么同时用 SQLite 和 Neo4j？

**简洁版**：
> 按数据形态分工：业务事实（用户/课程/题库/作答）适合关系型；知识结构（多跳关系/变长路径）适合图数据库；向量规模小，放 SQLite 就够。

**深入版**：见 2.2 和 3.6。

### Q18. 为什么不用 MySQL？

**简洁版**：
> 单机、数据量小、零运维。SQLite 的 WAL + busy_timeout 足够；换 MySQL 增加安装和配置成本，对课程项目不划算。规模上来会换 PostgreSQL。

### Q19. 为什么不用微服务？

**简洁版**：
> 当前只有一个后端、一个前端、两个存储，拆微服务只会增加网络调用、部署和一致性复杂度，收益为零。分层单体更适合这个规模。

### Q20. 两套数据库怎么保证一致性？

**简洁版**：
> 不能保证强一致，没有分布式事务。我们按固定顺序级联清理、每一步幂等、失败可重试、返回残留报告。这是明确的架构代价。

**深入版**：见 5.6.4 和 7.6。

### Q21. 后端为什么按 api / services / core 分层？

**简洁版**：
> api 只做 HTTP 参数和鉴权，services 放业务算法，core 放配置/数据库/安全/权限。这样路由薄、业务可复用、权限收口统一。

### Q22. 一次文档上传会经过哪些模块？

**简洁版**：
> `documents.py` → `DocumentService` → 校验/去重/落盘 → `DocumentParser` → `KnowledgeExtractor` → `KnowledgeGraphManager` → Neo4j；状态写 SQLite，中间产物写任务目录。

**深入版**：见 2.8 的时序图。

### Q23. 为什么按文档隔离，而不是一门课一个全局图？

**简洁版**：
> 同一门课不同资料对同一概念的上下文不同，强行合并会丢信息；文档隔离还能让问答和阅读器联动、删除文档只清自己的图。跨文档同义交给融合模块显式处理。

**深入版**：
> 代价是同名节点重复、跨文档关系不能直接建。我们接受这个代价，因为“错合并”比“多一个节点”更难恢复。

### Q24. 为什么关系类型用英文，中文放属性？

**简洁版**：
> Neo4j 关系类型不能参数化，只能拼进 Cypher；英文类型可枚举、可白名单、更安全。中文是展示需求，放 `relation_type` 属性，前端直接读。

### Q25. 为什么不用 ORM？

**简洁版**：
> 表结构稳定、查询以聚合为主，手写 SQL 更透明，也便于展示数据库设计。代价是没有 ORM 的类型安全；迁移方面已单独引入 Alembic 做版本化管理（基线复用原 DDL，旧库自动 stamp）。

### Q26. 为什么没有 Docker？

**简洁版**：
> 当前部署是本地一键启动 + 内网穿透；Docker Compose 在计划书里是规划稿，仓库没有 Dockerfile。答辩不会说“支持 Docker 部署”。

### Q27. 如果数据量扩大十倍，系统会遇到什么问题？

**简洁版**：
> SQLite 写竞争、向量加载内存/时间、图谱 800 节点上限、抽取并发/成本、Neo4j 单机压力、进程内状态不适合多 worker。对应方案是 PostgreSQL/pgvector、任务队列、图谱分页/子图、外置缓存。

---

## C. 知识抽取（15 题）

### Q28. 知识抽取的完整流程是什么？

**简洁版**：
> 解析文本 → 按 6000 tokens 分块、400 重叠 → 4 路并发调 DeepSeek → JSON 解析 → 逐条校验 → 合并去重 → 关系白名单/悬空/自环/置信度过滤 → 写 Neo4j。

### Q29. 分块为什么是 6000 tokens、400 重叠？

**简洁版**：
> 6000 是上下文和成本的折中；400 重叠是为了让下一块看到上一块结尾，解决“上述方法/该算法”这类跨块指代。代价是 token 浪费和重复抽取，靠三元组去重解决。

### Q30. Prompt 是怎么设计的？

**简洁版**：
> 四类实体、四类关系，关系判定用固定顺序决策树：CONTAINS → PRECEDES → APPLIES_TO → RELATED_TO → 不输出；每个易错边界给反例；CONTAINS 输出前做方向自检；点名禁止历史高频错误；要求 evidence、confidence、direction_basis。

**深入版**：
> Prompt 从 v1.0 到 v1.8 迭代：v1.2 决策树重构后 F1 掉到 0.1614，v1.3 收紧 CONTAINS/方向自检到 0.5647，v1.4 类别细则/命名规则到 0.7742，v1.5 只加反例到 0.8312，v1.8 四章统一本体到 0.8663（树章）。这是一个“错误归因驱动”的迭代过程。

### Q31. 为什么用单阶段抽取，不用两阶段？

**简洁版**：
> 单阶段调用少、延迟低；我们做过 v3 两阶段对比，关系 F1 只有 0.3467，原因是实体过度抽取、evidence 硬门误杀、输出截断，所以没有切换。跨块漏抽仍是下一步要解决的问题。

### Q32. 模型输出 JSON 坏了怎么办？

**简洁版**：
> 三级容错：去 markdown 围栏 → 直接 json.loads → 正则截取第一个 `{` 到最后一个 `}`。还失败就标记 `json_invalid`；单条非法逐条丢弃，不整块失败。

### Q33. 关系方向反了怎么办？

**简洁版**：
> Prompt 里要求输出方向依据 `direction_basis`，CONTAINS 输出前做方向自检；评测单独报告方向错误率。v1.8 四章方向错误率 0–0.0085，比 v1.5 明显下降。

### Q34. 同名实体怎么处理？

**简洁版**：
> 名称归一化（全角/空白/大小写），同名合并为一条，主记录保留首条描述/类别，其余进 `alt_descriptions` / `category_variants`，不丢信息。

### Q35. 置信度能代表准确率吗？

**简洁版**：
> 不能。`confidence` 是模型自评，不是真实准确率。真实准确率只能用 Gold 的 P/R/F1 算。答辩不要说“置信度 0.9 所以准确率 90%”。

### Q36. 你们的抽取准确率到底是多少？

**简洁版**：
> 分三层：开发集树章 0.8312；六文档 v1.8 无偏复测均值 0.7168、pooled 0.7635，D1–D4 0.85–0.91，D5/D6 0.36–0.38；人工抽样关系 94/100。v1.9.1 六篇均值 0.8263，但 D5/D6 是开发集，且当前工作区代码未包含 v1.9.1，需要确认。

**深入版**：见 1.5 和文档冲突表。

### Q37. 之前说的 0.93 是怎么回事？

**简洁版**：
> 那是 708 字节、11 行、5 实体/4 关系的玩具文本，不代表真实章节。真实章节 v1.2 只有 0.1614。我们主动否定这个数字，这是评测纪律的一部分。

### Q38. 封存集为什么只有 0.30–0.56？

**简洁版**：
> 封存集文本是开发集的 2.5–6 倍，跨块关系更容易漏；Prompt 的决策树/负例主要来自树章，化学/物理表达不同；实体命名不一致导致关系两端对不上。宽松口径也只有 0.42–0.66，说明主要是漏抽关系对，不只是类型错。

### Q39. 怎么改进跨章节泛化？

**简洁版**：
> 先做错误归因；跨块丢失多就上两阶段，学科差异大就补领域少样本，命名不一致就加强融合；改进前另建新封存集，避免又在测试集上调参。

### Q40. 怎么防止模型瞎编？

**简洁版**：
> Prompt 负例、JSON 校验、关系白名单、悬空端点过滤、置信度阈值、人工校对、Gold 评测。但不能 100% 防止，六文档里“臆造”仍是主要错误类型之一。

### Q41. temperature 设多少？

**简洁版**：
> 代码默认 0.15，评测可传 0，六文档报告用 0.3。这是历史口径不统一，最新报告已披露；严格评测应固定温度并说明。

### Q42. 抽取成本是多少？

**简洁版**：
> 当前没有精确统计 token 成本，这是改进点。v3 对比里四章现行方案约 12 次调用/171k tokens/58.8s；成本会随文档长度和分块数线性增长。

### Q43. 评测集是怎么做的？

**简洁版**：
> Gold 人工标注、看预测前冻结、SHA256 记录；五轮均值±标准差；不挑轮次；同时报告 strict/core/loose；人工抽样 100 条关系 + 50 实体；PDF 独立验证。样本仍有局限：单人标注、无 Cohen's κ。

---

## D. 图谱与数据库（12 题）

### Q44. 介绍一下 Neo4j 图模型。

**简洁版**：
> 节点标签 `KnowledgePoint`，MERGE 键 `(course_id, document_id, name)`，属性有 kp_id/name/category/description/confidence/is_manual；关系四类：PRECEDES/CONTAINS/RELATED_TO/APPLIES_TO，中文名存 `relation_type`。

### Q45. 为什么 MERGE 键包含 document_id？

**简洁版**：
> 实现文档级隔离，同一门课两份资料的同名知识点是独立节点，互不覆盖。代价是同名重复，跨文档合并交给融合模块。

### Q46. kp_id 是怎么生成的？稳定吗？

**简洁版**：
> `kp_{course_id}_{uuid8}`，全局唯一，但只在 ON CREATE 生成；重新抽取会整体更换，学习记录/收藏/题目关联可能悬空。我们有 kp_name 快照，但没有完整迁移。

### Q47. 四类关系的方向分别是什么？

**简洁版**：
> PRECEDES：A 是 B 的前置；CONTAINS：A 包含 B；APPLIES_TO：A 应用于 B；RELATED_TO：相关，无方向语义。路径推荐依赖 PRECEDES 入边。

### Q48. 学习路径是怎么查的？

**简洁版**：
> Cypher 变长路径：前置 `[:PRECEDES*1..5]`，目标路径 `[:PRECEDES*1..10]`，按路径长度排序；无 PRECEDES 时降级 CONTAINS/RELATED_TO。不是 Python 显式队列 BFS。

### Q49. 删除文档/课程怎么清理？

**简洁版**：
> 按依赖顺序清 Neo4j、向量、学习记录、收藏、任务产物、作答、题目、导入批次、融合表、文件、文档行。课程先在 SQLite 单事务清子表，再清 Neo4j 和文件。每步幂等，失败返回错误可重试。

### Q50. 重新抽取后学生的学习记录还在吗？

**简洁版**：
> 可能悬空。kp_id 会换，记录里的旧 id 指向不存在的节点；我们存了 kp_name 快照，可以按同名回挂，但没有完整的新旧 id 映射迁移。这是已知局限，答辩主动说。

### Q51. 向量表为什么主键不含 document_id？

**简洁版**：
> 因为 kp_id 全局唯一，`(course_id, kp_id)` 已能唯一定位；document_id 是普通列，用于作用域查询和删除。语义上依赖 kp_id 生成规则，是隐含耦合。

### Q52. 数据库有多少张表？

**简洁版**：
> 24 张（以当前 `schema.py` 为准）。文档里写 22/23 是旧口径，答辩前要统一。主要分用户、课程、文档、学习、题库、向量、融合、审计八组。

### Q53. 两套数据库没有事务，怎么办？

**简洁版**：
> 没有强一致。固定顺序、幂等、失败可重试、残留报告；没有分布式事务/补偿队列。这是架构债，不是已解决问题。

### Q54. 数据库迁移和备份怎么做的？

**简洁版**：
> 启动前 SQLite 自动备份保留 10 份；`init_tables` 建表+幂等迁移+WAL；重建表迁移做行数校验和 foreign_key_check。Neo4j 没有自动备份，这是风险。

---

## E. RAG 与向量检索（15 题）

### Q55. 介绍一下 RAG 问答链路。

**简洁版**：
> 问题 → bge-m3 向量化 → ensure_index 确保向量最新 → 余弦 top-5 → 按 kp_id 回查 Neo4j → 拼上下文 → DeepSeek 生成 → 返回 answer + sources + retrieval_mode。

### Q56. 为什么用向量检索，不用关键词？

**简洁版**：
> 学生问法和教材表述往往不一致，关键词匹配召回低；向量能按语义找相关知识点。但向量也会漂移，所以保留关键词降级。

### Q57. 向量检索的基本原理是什么？

**简洁版**：
> 文本经 embedding 模型变成 1024 维向量，语义相近的向量方向接近；用余弦相似度算问题与每个知识点的相似度，取 top-k。

### Q58. 余弦相似度怎么算？

**简洁版**：
> `dot(a,b)/(||a||·||b||)`。我们在加载时先 L2 归一化，之后点积就是余弦，可以用矩阵乘法一次算完。

### Q59. 为什么选 bge-m3？

**简洁版**：
> 中文/多语言效果稳定、支持长文本；DeepSeek 没有 embedding 接口，所以另选 SiliconFlow 的 bge-m3；OpenAI 兼容接口，调用简单。没有做多模型对比，这是局限。

### Q60. 为什么不用 Chroma/FAISS/HNSW？

**简洁版**：
> 当前规模小，SQLite 一张表 + numpy 就够；5000 条约 0.42ms。Chroma/FAISS 增加依赖和部署风险，ANN 还有召回损失。实测 HNSW 要到 9000 条才明显快，我们用不上。

### Q61. 向量是怎么存的？

**简洁版**：
> `t_kp_embedding` 双写：JSON 文本兼容可读，float32 BLOB 快读；BLOB 体积缩小约 5.55 倍。读取优先 BLOB，缺失回落 JSON。

### Q62. 索引什么时候重建？

**简洁版**：
> 每次问答前 `ensure_index` 比对 Neo4j 当前 kp_id 与 SQLite 已存 kp_id；模型漂移/集合不一致/融合 epoch 变化就重建或增量同步。不能只看“表非空”。

### Q63. 为什么 sources 一定和上下文一致？

**简洁版**：
> 因为 `ask_with_sources` 只检索一次，sources 就是喂给 LLM 的上下文。如果先生成再检索，会跑两遍链路、结果可能不一致。

### Q64. 检索不到相关内容怎么办？

**简洁版**：
> 返回空上下文，Prompt 要求模型明确说“知识库中没有相关内容”，不拿通用知识冒充课程内容。边界题 1/1 正确拒答，但样本太少。

### Q65. 怎么避免不同课程知识串用？

**简洁版**：
> 所有检索带 course_id，文档级还带 document_id；没有课程时用 allowed_course_ids 白名单，空列表直接返回空；权限层校验课程成员。

### Q66. top_k 为什么是 5？

**简洁版**：
> 上下文和噪声的折中。太少会漏前置知识，太多会贵且分散注意力。5 是经验值，没有系统消融；前置知识类问题 top-3 召回只有 95%，是改进点。

### Q67. Embedding 服务挂了怎么办？

**简洁版**：
> 静默降级关键词检索，返回 `retrieval_mode=keyword`；不 500。缺点是回答变差但不报错，排查要看 warning 日志。

### Q68. 流式问答怎么实现的？

**简洁版**：
> 后端 SSE：sources → delta × N → done；检索在线程池，10 秒 ping；前端用 fetch + ReadableStream 解析，60 秒无事件 abort，失败回落同步接口。

### Q69. 问答准确率多少？

**简洁版**：
> 21 题：课内 20/20、边界 1/1 拒答；top-3 命中率 95%（至少命中一个预期知识点）、90%（全部命中，历史口径，依赖原始 doc 4 图谱）；平均 1.61 秒、最大 2.55 秒。但只有单课程、单轮、人工判分，样本小。

> ⚠️ 口径提醒：top-3 召回是**检索命中率**，不是回答正确率；纯 LLM 没有检索列表，不能算这个指标；关键词基线项目还没测。详见 5.4.7。

### Q70. 怎么证明 RAG 比不检索好？

**简洁版**：
> 目前不能完全证明。项目内没有完整的纯 LLM / 关键词 / 向量 RAG 三组基线；我们离线补了关键词对照（5.4.8），但纯 LLM 组还没做。现有证据只是“在这个题集上回答正确”，不能替代对照。

---

## F. 学习路径、推荐、题库与批改（12 题）

### Q71. 学习路径算法是什么？

**简洁版**：
> 沿 PRECEDES 图遍历：前置查询走入边 `*1..5`；下一步推荐找“已掌握节点的后继，且全部前置已掌握”；目标路径从无入边起点走到目标 `*1..10`，按长度排序。

### Q72. 是 BFS 吗？

**简洁版**：
> 严格说不是手写队列 BFS，是 Neo4j 变长路径匹配 + Python 排序/裁剪。答辩应说“图遍历，由 Cypher 变长路径实现”，不要说“我手写了 BFS”。

### Q73. PRECEDES 质量怎么保证？

**简洁版**：
> 目前保证不了。早期四章 Gold 中 PRECEDES 为 0，六文档只有 7 条；路径算法能用，但路径质量上限由抽取质量决定。补 Gold 和环检测是下一步。

### Q74. 推荐算法是什么？

**简洁版**：
> 启发式七信号加权：薄弱度 0.30、到期 0.20、难度适配 0.15、新颖 0.10、最近答错 0.10、图谱重要性 0.05、语义相关 0.10；再加召回层、分桶、配额、题型均衡。

### Q75. 为什么这些权重？

**简洁版**：
> 手写常量，只对第 7 信号做过开关 A/B；没有完整消融。这是因为没有足够学生数据训练，规则可解释、冷启动可用。

### Q76. 召回层的 bias 和 filter 有什么区别？

**简洁版**：
> bias 只给未命中召回的 kp 题目降权 ×0.7，候选池仍是全量，不丢题；filter 硬过滤，缩小候选但会损失覆盖，实测 Recall@K 最低 0.2，只在题库 ≥2000 时才考虑。

### Q77. 怎么证明推荐有效？

**简洁版**：
> 只证明了召回安全（bias 默认 Recall@K=1.0，filter 规模化 0.8267；0.9867 是早期口径），没有证明学习效果。需要回放评估或课堂试点；这是明确局限。

### Q78. 题库导入是怎么做的？

**简洁版**：
> 规则解析，不是 LLM 出题：切题目区/答案区、按题号切块、解析选项和答案、标记 READY/NEEDS_REVIEW/ANSWER_MISSING、输出漏题号/幽灵题号；教师预览确认后入库，默认停用。

### Q79. 自动标注怎么做的？

**简洁版**：
> 三层证据：字面匹配 0.45、向量召回 0.45、图谱扩展 0.10；入候选 0.30，自动写库 0.60；默认只给建议，apply 才写；写库是合并，不覆盖已有主知识点。

### Q80. 客观题怎么判分？

**简洁版**：
> 单选归一化严格相等；多选集合严格相等、顺序无关；判断归一化 true/false；填空/解答不自动判，进教师批改队列。答案只在提交后下发。

### Q81. 主观题怎么批改？

**简洁版**：
> 教师单题或批量给 0–100 分和评语，≥60 记答对，可重批；记录 grade_source=TEACHER；没有 LLM 自动批改。

### Q82. 为什么不做 LLM 自动批改？

**简洁版**：
> 主观题评分标准难统一，LLM 评分不可解释、可能有偏差，成本也高；当前选择教师人工批改，保证可信度。这是有意的范围控制。

---

## G. 权限、安全与部署（10 题）

### Q83. 你们的认证是怎么做的？

**简洁版**：
> 密码 PBKDF2-SHA256 10 万次迭代加盐；登录发 JWT（HS256，24h，含 token_version）；后续请求 Bearer token，服务端验签 + 查账号态。

### Q84. JWT 怎么失效？

**简洁版**：
> 用户表有 token_version；登出/改密/禁用/改角色时 +1，旧 token 的 ver 对不上就 401。账号态有 30 秒缓存，主动失效会立即清理。

### Q85. 权限模型是什么？

**简洁版**：
> 三角色 admin/teacher/student；课程内关系 OWNER/TEACHER_MEMBER/MEMBER/PENDING/REJECTED/REMOVED/PUBLIC/NONE；三档权限：读元数据、读内容、管理。管理员不是超级教师。

### Q86. 教师注册为什么要邀请码？

**简洁版**：
> 教师能建课、上传、看学生数据，是高权限角色；开放注册会让任何人获得教师权限。邀请码由管理员签发、单次使用、不可枚举。

### Q87. 怎么防止学生越权看别的课程？

**简洁版**：
> 每个课程/文档/题目接口都在服务层做权限校验；练习接口曾漏校验，已修复并有 14 条测试；前端守卫只是体验，后端才是边界。

### Q88. 上传安全怎么做的？

**简洁版**：
> 扩展名白名单、非空、≤50MB、批量≤20、文件名清洗防路径穿越、sha256 去重、服务端生成存储路径、相对路径入库。

### Q89. 数据合规怎么考虑？

**简洁版**：
> 课程文本会发给 DeepSeek/SiliconFlow，不能承诺“数据不出校”。接口是 OpenAI 兼容的，可以接私有化模型，但我们还没有实测；这是明确局限。

### Q90. 系统怎么部署？

**简洁版**：
> 本地 `python start.py` 一键启动；对外用 `--public` 打包前端、后端 8000 单端口托管，再配局域网/内网穿透/云服务器。没有 Dockerfile。

### Q91. 如果断网或模型服务挂了，系统还能用吗？

**简洁版**：
> 部分可用：无 Neo4j 时图谱功能降级但服务启动；无 Embedding 时问答走关键词；LLM 失败返回固定文案；已抽取的图谱、题库、文档阅读不依赖模型。

### Q92. 外网访问怎么做的？

**简洁版**：
> `start.py --public` 构建前端并由后端同源托管；再用局域网 IP、Cloudflare Tunnel/cpolar/natapp/ngrok/frp 等穿透。注意 SSE 和免费隧道限制。

---

## H. 工程、测试与团队（8 题）

### Q93. 你们怎么测试？

**简洁版**：
> 后端 80 个自带断言的 test 脚本、13 个评测脚本；前端 14 个 Playwright spec；静态检查 ruff + ESLint；CI 跑 ruff、导入冒烟、ESLint、vite build。CI 不跑需要 Neo4j/LLM 的脚本。

### Q94. CI 都做什么？

**简洁版**：
> 后端 ruff（只查未定义名/语法错误）+ `import app.main` 冒烟；前端 ESLint + `vite build`。不连 Neo4j/LLM，不跑 Playwright。

### Q95. 代码规模多大？

**简洁版**：
> 后端 `backend/app` 113 个 .py、约 2.55 万行；前端 `src` 67 个 .vue + JS，约 3.49 万行；19 个 API 模块；24 张表；80 个 test 脚本（其中 `test_upload_flow.py` 已标注过时）、13 个 eval、14 个 Playwright spec（其中 `example.spec.ts` 是官方示例，不是业务用例）；`docs/*.md` 约 40 份 Markdown（不含本指南；本指南在 `docs/defense/`）。

### Q96. 文档和代码一致吗？

**简洁版**：
> 不完全一致，有几处过时：README 写 74 test/29 docs，实际 80/40；PPT 写 22 表/v1.5/41s；答辩版报告写 v1.9.1，但当前代码是 v1.8。答辩前必须统一口径。

### Q97. 最大的技术债是什么？

**简洁版**：
> 同步阻塞 IO 跑在 async 端点、双库无事务、kp_id 生命周期、进程内状态不适合多 worker、多处裸 except、巨型前端组件。这些不影响演示，但影响长期维护。

### Q98. 如果让你重做，会改什么？

**简洁版**：
> 先做评测再扩功能；长任务搬队列；kp_id 从第一天设计稳定业务键；早期做私有化模型验证。见 10.12。

### Q99. 你个人负责什么？

**简洁版**：
> 这一题必须用你本人确认的事实回答。仓库没有可靠的分工记录，不能根据文件作者或提交数推断。建议用第十三章的模板，把“负责/参与/熟悉/了解”分开说，不确定的明确说“这块是队友负责，我了解接口和原理”。

### Q100. 最后用一句话总结。

**简洁版**：
> 我们做的不是“又一个 LLM Demo”，而是把文档、图谱、问答、路径、题库、批改连成闭环，并且用可复现的评测说明它哪里行、哪里不行。

---

# 第十二章 深入追问与挑战性问题

> 这一章模拟“评委不满足于表面答案”的连续追问。每一组追问都有内在逻辑：**从业务目的 → 技术选型 → 实现原理 → 代码细节 → 效果 → 局限**。你要理解问题之间的联系，而不是背孤立答案。

## 12.1 RAG 追问链（7 问）

### 追问 1：你们为什么使用向量检索？

**答**：
> 因为学生提问的措辞和教材原文往往不一致。比如学生问“Python 怎么读用户输入”，教材里可能写“input 函数用于接收标准输入”。关键词 `CONTAINS` 匹配不到，但向量能按语义找到。向量检索解决的是“表述差异”问题。

### 追问 2：向量检索的基本原理是什么？

**答**：
> 用 embedding 模型把问题和每个知识点都变成 1024 维向量；语义相近的向量方向接近；用余弦相似度排序，取 top-5。本质上是“在高维空间里找方向最接近的邻居”。

### 追问 3：文本是怎么转换成向量的？

**答**：
> 调用 SiliconFlow 的 `BAAI/bge-m3` embedding 接口。它内部是一个 Transformer 编码器，把文本编码成定长向量。我们只负责调用和存储，不训练模型。

### 追问 4：相似度是怎么计算的？

**答**：
> 余弦：`dot(a,b)/(||a||·||b||)`。我们在加载向量时先做 L2 归一化，之后点积就等于余弦，所有向量拼成矩阵，一次矩阵乘法算完，再取 top-k。5000 条约 0.42ms。

### 追问 5：为什么选 bge-m3？

**答**：
> 中文/多语言效果稳定、支持长文本、SiliconFlow 提供 OpenAI 兼容接口。DeepSeek 没有 embedding 接口，所以必须另选供应商。我们没有做多模型对比，这是局限；如果重做，会在自己的课程数据上对比 bge-m3、text-embedding-3、m3e 等。

### 追问 6：如果检索到的内容不相关，怎么处理？

**答**：
> 分两层：第一，向量检索失败或为空时降级关键词；第二，如果上下文为空，Prompt 要求模型明确说“知识库中没有相关内容”，不拿通用知识冒充课程内容。但检索到“相关但不充分”的内容时，模型仍可能答偏，这是 RAG 的固有风险，需要靠评测和人工反馈改进。

### 追问 7：如何避免不同课程之间的知识串用？

**答**：
> 三层：第一，所有检索都带 `course_id`，文档级还带 `document_id`；第二，课程级检索用 `allowed_course_ids` 白名单，空列表直接返回空；第三，API 层校验课程成员权限。即使向量表里有别的课程，也不会被检索到。

**追问逻辑总结**：为什么用 → 原理 → 怎么转 → 怎么算 → 为什么选这个模型 → 检索错了怎么办 → 怎么隔离。这七问覆盖了 RAG 的完整链路。

---

## 12.2 Embedding 与向量存储追问链（6 问）

### 追问 1：向量存在哪里？

**答**：
> SQLite 的 `t_kp_embedding` 表，主键 `(course_id, kp_id)`，`document_id` 是普通列。双写 JSON 文本和 float32 BLOB。

### 追问 2：为什么不用向量数据库？

**答**：
> 当前规模小。单文档几十到几百个知识点，最大课程几千条；numpy 精确检索 5000 条 0.42ms。引入 Chroma/FAISS 会增加依赖、部署和调试成本，ANN 还有召回损失。等 N 过万再考虑。

### 追问 3：BLOB 和 JSON 为什么都存？

**答**：
> JSON 可读、兼容旧代码；BLOB 读取快、体积小，实测缩小 5.55 倍。读取优先 BLOB，缺失时回落 JSON。代价是写入要双写，存储略多。

### 追问 4：向量索引什么时候更新？

**答**：
> 每次问答前 `ensure_index` 比对 Neo4j 当前 kp_id 与 SQLite 已存 kp_id；模型漂移、集合不一致、融合 epoch 变化都会触发重建/增量同步。

### 追问 5：为什么不能“有向量就跳过”？

**答**：
> 重新抽取会整体换 kp_id，旧向量指向不存在的节点；如果只看表非空，索引永远不重建，问答会检索到幽灵节点。这是设计时踩过的坑。

### 追问 6：多 worker 下缓存怎么办？

**答**：
> 当前缓存是进程内的，多 worker 不共享；写侧 `invalidate()` 只作用于本进程，其他 worker 靠 60 秒 TTL 收敛。这是有意的简化；多 worker 部署需要外置缓存或版本表。

---

## 12.3 知识抽取追问链（7 问）

### 追问 1：为什么用 LLM 抽取，不用传统 NLP？

**答**：
> 课程文本的实体类型是开放域（概念/定理/公式/方法），传统 NER 需要大量标注，且关系类型自定义；LLM 零样本就能抽，配合 Prompt 可以控制格式和关系定义。代价是非确定性、成本和幻觉。

### 追问 2：分块为什么是 6000 tokens？

**答**：
> 上下文窗口、成本、抽取质量的折中。太小会切断语义，太大会贵且模型容易漏；6000 配合 400 重叠，在开发集上效果稳定。没有做系统的分块消融，这是可以补的实验。

### 追问 3：Prompt 里最关键的设计是什么？

**答**：
> 关系判定的**固定顺序决策树**：CONTAINS → PRECEDES → APPLIES_TO → RELATED_TO → 不输出；每个易错边界给反例；CONTAINS 输出前做方向自检。这比堆规则更稳定，因为模型有明确的判断顺序。

### 追问 4：模型输出格式坏了怎么办？

**答**：
> 三级 JSON 容错 + JSON mode 自动回退 + 错误分类重试 + 逐条校验。单条非法只丢那一条，不整块失败；截断识别 `finish_reason=length`。

### 追问 5：关系方向错了怎么发现？

**答**：
> Prompt 要求 `direction_basis`，评测单独报告方向错误率；人工抽样也会看方向。v1.8 四章方向错误率 0–0.0085，比 v1.5 的 0.05 明显下降。

### 追问 6：为什么准确率不是 100%？

**答**：
> LLM 抽取本质是概率生成，不是规则匹配；长文档跨块、学科表达差异、实体命名不一致、模型幻觉都会导致错误。我们能做的是用 Prompt、校验、评测和人工校对把错误控制到可接受范围。

### 追问 7：怎么证明你们的评测不是自欺欺人？

**答**：
> 四条：Gold 在看预测前冻结并记 SHA256；开发集/封存集分离；五轮均值不挑轮次；主动披露 D5/D6 不达标和 v1.9.1 开发集偏差。我们也承认单人标注、无 Cohen's κ 的局限。

---

## 12.4 Neo4j 追问链（6 问）

### 追问 1：为什么用图数据库？

**答**：
> 学习路径需要多跳/变长路径查询，关系型要递归 CTE，复杂且慢；Neo4j 的 `[:PRECEDES*1..10]` 是一等公民。

### 追问 2：节点和关系怎么建？

**答**：
> 节点单条 Cypher + UNWIND 批量 MERGE，键是 `(course_id, document_id, name)`；关系按类型分组 UNWIND，最多 4 次往返；非法类型白名单回退。

### 追问 3：为什么 MERGE 键不含 kp_id？

**答**：
> kp_id 是 uuid，重新抽取会变；如果用 kp_id 做 MERGE 键，同名节点会重复。用业务键 `(course_id, document_id, name)` 保证幂等，kp_id 只在 ON CREATE 生成。

### 追问 4：怎么防止 Cypher 注入？

**答**：
> 关系类型不能参数化，所以用白名单 `VALID_RELATION_TYPES` 校验，非法回退 `RELATED_TO`（批量写入也回退；抽取合并阶段会先把非法类型记作 `invalid_relation_type` 丢弃）。其他值全部参数化。删除关系改用 `elementId`，不拼关系类型。

### 追问 5：Neo4j 挂了系统还能用吗？

**答**：
> 服务仍启动，图谱功能降级。问答的向量路径中 `ensure_index` 异常会被捕获返回空，进而走关键词；但关键词 Cypher 也会失败，所以问答可能不可用。已抽取的文档、题库、阅读器不依赖 Neo4j。

### 追问 6：图谱数据怎么备份？

**答**：
> 当前没有自动备份，这是风险；SQLite 有启动自动备份。演示必须固定机器；生产化要加 Neo4j dump/恢复脚本。

---

## 12.5 双存储一致性追问链（6 问）

### 追问 1：为什么用两套数据库？

**答**：
> 业务事实适合关系型，知识结构适合图数据库；强行统一会牺牲一边。向量规模小，放 SQLite 避免额外组件。

### 追问 2：两套库怎么保证一致？

**答**：
> 不保证强一致。固定顺序级联清理、幂等、失败可重试、返回残留报告；没有分布式事务。

### 追问 3：删除文档时先删哪个？

**答**：
> 先删 Neo4j 图谱，再按依赖顺序清 SQLite 子表（向量、学习记录、收藏、任务、作答、题目、导入批次、融合），再删文件，最后删文档行。题目必须最后删，因为作答/收藏/关联都引用它。

### 追问 4：如果 Neo4j 删除失败怎么办？

**答**：
> SQLite 已经删了，图谱会残留；当前只写返回报告，提示可重试。没有自动补偿队列，这是架构债。改进方向是“删除中”状态 + 后台重试。

### 追问 5：重新抽取换 kp_id 怎么办？

**答**：
> 学习记录/收藏/题目关联可能悬空；我们有 kp_name 快照可以按同名回挂，但没有完整的新旧 id 映射迁移。这是下一步要补的。

### 追问 6：为什么不用消息队列做最终一致？

**答**：
> 当前单机、规模小，引入 MQ 增加运维和复杂度；先用幂等 + 重试 + 报告。规模大了会考虑。

---

## 12.6 权限与安全追问链（6 问）

### 追问 1：前端守卫和后端校验是什么关系？

**答**：前端守卫是体验，后端才是安全边界。学生改 URL、直接调接口，后端仍会 403/4003。

### 追问 2：JWT 怎么主动失效？

**答**：`token_version`：登出/改密/禁用/改角色 +1；旧 token 的 ver 不匹配就 401；账号态 30s 缓存，主动失效立即清理。

### 追问 3：管理员能不能直接改教师课程？

**答**：管理员走 `/api/v1/admin/*` 治理接口，不能直接调教师端上传/题库接口（`require_teacher` 拒绝 admin）。这是有意的权限分离。

### 追问 4：教师邀请码怎么防止爆破？

**答**：单次使用、`secrets.compare_digest`、不区分“不存在/已用/过期/错误”、并发用 `BEGIN IMMEDIATE` + UNIQUE 兜底。

### 追问 5：上传有没有路径穿越？

**答**：有 `_clean_filename`、扩展名白名单、大小限制、服务端生成存储路径、相对路径入库。历史文档说“存在路径穿越”已过时。

### 追问 6：数据合规怎么回答？

**答**：不承诺“数据不出校”；课程文本会发给外部 API；接口 OpenAI 兼容，可接私有化模型，但未实测。这是诚实答案。

---

## 12.7 异步、并发与缓存追问链（6 问）

### 追问 1：FastAPI 是异步的，为什么还会卡？

**答**：`async def` 里直接调用同步 OpenAI/Neo4j/SQLite 会阻塞事件循环；其他请求只能等。我们在问答/抽取用 `asyncio.to_thread` 隔离，但没有全局异步化。

### 追问 2：抽取为什么用 4 并发？

**答**：在吞吐和供应商限流之间折中；用 `asyncio.Semaphore(4)` 控制。没有做并发数消融，是经验值。

### 追问 3：同一文档会不会被重复处理？

**答**：`_running_docs` 集合 + 任务状态防重；但它是进程内状态，多 worker 不安全。

### 追问 4：缓存会不会脏？

**答**：向量缓存 TTL 60s；写侧 `invalidate()` 只清本进程，多 worker 靠 TTL 收敛。最多 60s 不一致。

### 追问 5：重试会不会重复扣费？

**答**：单块只重试 1 次，且只重试可恢复错误；已有抽取缓存，相同文本+Prompt+模型+温度不会重复调用。但失败前的调用仍会计费。

### 追问 6：多 worker 部署要改什么？

**答**：把 `_running_docs`、信号量、指标、限流、向量缓存外置到 Redis/数据库；关闭 `RECONCILE_ON_STARTUP` 或改成分布式锁；任务队列化。

---

## 12.8 推荐追问链（6 问）

### 追问 1：推荐系统怎么工作？

**答**：召回层先选知识点（路径下一步/到期/薄弱/错题/语义），精排层七信号加权，策略层分桶/配额/题型均衡。

### 追问 2：怎么知道学生薄弱？

**答**：掌握度 = 0.5×时间衰减正确率 + 0.5×自评；半衰期 14 天；没有证据默认 50。

### 追问 3：为什么召回用 bias 不用 filter？

**答**：filter 硬过滤会丢题，实测 Recall@K 最低 0.2，不满足 0.95 安全阀；bias 只降权不丢题，候选池仍是全量。

### 追问 4：Recall@K 1.0 说明什么？

**答**：bias 默认下 1.0 说明召回层没有删题，是全量候选的“不丢题”保证；filter 规模化实测 0.8267，才说明硬过滤的覆盖损失。它不说明推荐能提高成绩。早期文档里的 0.9867 是历史口径，答辩要说明配置。

### 追问 5：权重怎么定？

**答**：手写常量，只对第 7 信号做过开关 A/B；没有完整消融。这是局限，不是“训练出来的”。

### 追问 6：怎么验证效果？

**答**：回放评估（历史作答按时间切分，看推荐与下次错题重合/NDCG）、消融、课堂试点。目前都没做。

---

## 12.9 知识融合追问链（6 问）

### 追问 1：为什么要做融合？

**答**：同一文档里模型可能把“CNN”和“卷积神经网络”抽成两个节点；融合判断是否同义，读图时折叠。

### 追问 2：怎么判断同义？

**答**：硬负门（有 CONTAINS/PRECEDES/APPLIES_TO 不判同义）+ 词面/上下文/描述/语义加权 + 类别乘性惩罚 + 子串惩罚；分档：≥0.86 SAME、0.62–0.86 LLM、0.45–0.62 人工、<0.45 不建候选。

### 追问 3：LLM 会不会乱判？

**答**：LLM 只判“是否同一概念”，异常/超时/非法 JSON 一律 UNCERTAIN，绝不 SAME；规范节点由确定性规则选，不由 LLM 决定。

### 追问 4：为什么自动融合 F1 是 0？

**答**：有意的保守策略：错误融合比漏融合代价高，自动闸门几乎不自动合并，其余转人工/LLM。0 是“0 误融”，不是失败。

### 追问 5：融合会改 Neo4j 吗？

**答**：不会。Neo4j 全程只读，映射写 SQLite；读图时 `fold_graph` 在 Python 层折叠。这样可撤销、可审计。

### 追问 6：撤销怎么保证恢复？

**答**：映射置 REVOKED 不删行，epoch+1，删向量；没有映射时 `fold_graph` 是逐字节 no-op。

---

## 12.10 部署、成本与演示追问链（6 问）

### 追问 1：怎么部署？

**答**：本地 `python start.py`；对外 `--public` 单端口托管；再配局域网/内网穿透/云服务器。没有 Dockerfile。

### 追问 2：一门课要花多少钱？

**答**：当前没有精确 token 统计，这是待补。抽取成本随文档长度/分块数增长；问答每题 1 次 embedding + 1 次生成。我们不会编一个数字。

### 追问 3：能不能接学校自己的模型？

**答**：接口是 OpenAI 兼容的，理论上可以接 Ollama/vLLM；但我们没有实测，不能说“已验证”。

### 追问 4：断网了怎么演示？

**答**：准备录屏；已抽取的图谱/题库/阅读器不依赖模型；问答需要 Embedding+LLM，断网会降级或失败。演示前检查 API key 和余额。

### 追问 5：换一台电脑图谱还在吗？

**答**：不在。Neo4j 不随仓库走；换机器图谱为空，kp_id 悬空。必须固定演示机，提前备份/重建。

### 追问 6：为什么不用 Docker 一键部署？

**答**：当前没有 Dockerfile，Docker Compose 是计划稿；本地一键启动已经够用。生产化会补。

---

## 12.11 挑战性问题（15 题）

### 挑战 1：你们的系统是否真的实现了所声称的功能？

**诚实回答**：
> 核心链路都能现场演示：上传、抽取、图谱、编辑、问答、路径、题库、练习、批改、管理、融合。但有两类要区分：第一，部分功能是简化实现，比如路径是图遍历不是手写 BFS，推荐是规则不是模型；第二，有些是规划/未完成，比如问答基线对比、推荐效果验证、Docker。我们不会把规划说成已完成。（Git 分析孤岛模块已在技术债清理中删除。）

### 挑战 2：哪些部分是你们自己开发的，哪些依赖第三方？

**诚实回答**：
> 第三方：DeepSeek（抽取/生成）、bge-m3（向量化）、Neo4j（图存储）、G6（可视化）、FastAPI/Vue（框架）、numpy（矩阵）。自研：Prompt 设计、分块、JSON 容错、合并去重、检索编排、索引新鲜度、三层标注融合、推荐打分、融合流程、权限/审计、评测体系。没有自研大模型或图算法。

### 挑战 3：当前架构有哪些明显不足？

**诚实回答**：
> 五条：同步阻塞 IO；双库无事务；kp_id 生命周期；进程内状态不适合多 worker；SQLite/Neo4j 单机。另有前端巨型组件和文档数字过时。

### 挑战 4：数据量扩大十倍会怎样？

**诚实回答**：
> SQLite 写竞争、向量加载内存/时间、图谱 800 节点上限、抽取并发/成本、Neo4j 单机压力。需要 PostgreSQL/pgvector、任务队列、图谱分页/子图/聚类、外置缓存。当前架构不是为十倍规模设计的。

### 挑战 5：如何证明某个算法或模块确实有效？

**诚实回答**：
> 分模块说：抽取有 Gold P/R/F1、人工抽样、六文档复测；RAG 有 21 题和 top-3 召回，但没有基线；推荐只有 Recall@K，没有学习效果；融合有 93 对候选闸门，但样本小；路径没有充分评测。有效的说有效，没验证的说没验证。

### 挑战 6：你们的创新点是不是只是现有技术的简单组合？

**诚实回答**：
> 如果按“技术创新”标准，是的：我们没有新算法，是把 LLM、图数据库、向量检索组合到课程场景。但组合不等于简单：文档级隔离、抽取容错、sources 一致性、可撤销融合、评测纪律都是具体工程决策。我们更愿意把它称为“工程集成创新”，不冒充技术突破。

### 挑战 7：如果核心模型服务不可用，系统还能正常工作吗？

**诚实回答**：
> 部分可用。已抽取的图谱、文档阅读、题库、练习、批改不依赖模型；问答会降级关键词（Embedding 不可用）或失败（LLM 不可用）；新文档无法抽取。系统启动不依赖 Neo4j/LLM，会告警但不阻塞。

### 挑战 8：如果让你重新设计，你会改变什么？

**诚实回答**：见 10.12：先评测再扩功能；长任务队列化；kp_id 稳定业务键；早期私有化模型验证。

### 挑战 9：怎么保证演示稳定？

**诚实回答**：
> 固定演示机、提前一天完整跑一遍、备份 Neo4j/SQLite、准备录屏、检查 API key/余额、确认 EMBEDDING 没降级、准备一份已抽取好的文档。演示前不要临时上传超大文档。

### 挑战 10：系统安全吗？

**诚实回答**：
> 基础安全做了：PBKDF2、JWT+token_version、登录限流、教师邀请码、权限矩阵、上传清洗、审计。不足：没有 HTTPS/生产反向代理、头像公开、演示账号弱口令、docs 默认开放、外部 API 数据合规未解决。不能称“生产级安全”。

### 挑战 11：课程数据发给外部模型，学校能接受吗？

**诚实回答**：
> 不一定。我们没有做私有化实测，所以不能承诺数据不出校。如果学校要求，接口是 OpenAI 兼容的，可以接本地模型，但需要额外验证效果和资源。这是明确的合规局限。

### 挑战 12：为什么不用现成的 RAG 框架？

**诚实回答**：
> 链路短，自己写更可控：sources 一致性、降级、缓存、融合视图、流式都需要定制；框架会增加依赖和调试成本。当前规模用不上框架的复杂能力。

### 挑战 13：为什么准确率不是 100%？是不是模型不行？

**诚实回答**：
> 不是单纯模型问题。错误来自跨块漏抽、学科表达差异、实体命名不一致、方向判断、幻觉。换更强的模型可能提升，但成本和延迟也上升；工程上更值钱的是评测、校验和人工校对。

### 挑战 14：你们的学生端真的有人用吗？

**诚实回答**：
> 没有真实课堂大规模验证。我们有功能演示和 Playwright e2e，但没有 SUS/学习效果数据。这是待补的用户验证，不会编数字。

### 挑战 15：这个项目离开你们还能运行吗？

**诚实回答**：
> 能，但需要环境：Python/Node、Neo4j、API key、演示数据。`start.py` 会检查依赖和端口；Neo4j 不可用会降级。代码有 README、启动脚本、测试脚本，但文档数字有过时，交接前需要校准。

---

## 12.12 当你说“不知道”时，怎么说才得体

### 场景一：评委问你没负责的模块的实现细节

**模板**：
> “这块具体是队友负责的，我没有逐行看过实现。我了解它的**作用**是……，**接口**是……，**上游/下游**是……。如果您关心某个细节，我可以从设计文档/接口层面解释；代码级细节我回去确认后再答复，不想凭印象说。”

**要点**：
- 先说明边界，不冒充；
- 立刻给出你确定的部分（作用/接口/数据流）；
- 不编造函数名/参数；
- 表达“可以后续确认”，不硬撑。

### 场景二：评委问一个你不知道的数字

**模板**：
> “这个具体数字我没有记准，我不想给您一个错的。报告里有一个口径是……；如果您需要精确值，我可以现在查文档/代码确认。”

**不要**：
- 编一个“大概 0.85”；
- 把开发集数字说成整体；
- 把文档旧数字当最新。

### 场景三：评委问“这个功能是不是没做”

**模板**：
> “您说得对，这一块目前是**部分实现/规划**。当前能做到的是……；没做的是……；原因是……；下一步计划是……。”

**要点**：承认 → 说清边界 → 说原因 → 说计划。不要辩解“其实做了”，除非能演示。

### 场景四：评委质疑“你们是不是调包”

**模板**：
> “底层模型和数据库是第三方，我们不否认。我们做的是 Prompt 工程、抽取容错、检索编排、融合规则、推荐打分和评测体系。您可以理解为‘系统集成 + 工程约束’，不是算法创新。”

**要点**：不卑不亢，主动划边界，反而显得可信。

### 场景五：评委问“你们和别人的区别”

**模板**：
> “如果只看‘文档→图谱’，很多项目都能做。我们的区别在三点：文档级隔离、图谱接到学习闭环、评测纪律。技术上没有代差，工程完整度是我们的优势。”

### 场景六：评委连续追问，你开始慌

**三步**：
1. **复述问题**：“您问的是……，我理解对吗？”（争取思考时间，确认不答偏）
2. **给结论**：“结论是……，理由有三点。”
3. **不会就停**：“第三点我记不清了，我不编，回去确认。”

**不要**：越说越快、堆术语、转移话题、和评委争辩。

---

# 第十三章 个人贡献与答辩表达

> 这一章解决两个问题：**不是你负责的模块怎么讲**，以及**你负责的部分怎么讲清楚**。仓库没有可靠的模块级分工记录，因此本章不替你做任何推断；涉及个人贡献的地方一律标“需本人补充确认”。

## 13.1 三条表达原则

### 原则一：先给结构，再给细节

评委最怕听“流水账”。任何回答都先给一个结构：

> “这个问题我从三个方面回答：第一……第二……第三……”

或者：

> “结论是……，理由有两点……，限制是……”

### 原则二：区分“我负责 / 我参与 / 我了解”

不要把所有模块都说成自己做的。建议用三档：

| 档位 | 含义 | 怎么讲 |
|---|---|---|
| **负责** | 你设计/实现/调试过 | 可以讲代码、参数、踩坑、取舍 |
| **参与** | 你改过一部分/联调过 | 讲你改的部分 + 接口 + 与队友的协作 |
| **了解** | 你没写，但理解原理和接口 | 讲作用、数据流、设计理由；代码细节说“这块队友更熟” |

### 原则三：不会就承认，但要给出“我知道的边界”

差的回答：“这个我没做，不知道。”
好的回答：“这块是队友负责的，我了解它的作用是……，接口是……，上游是……；具体参数我没有记准，不想凭印象说。”

## 13.2 回答技术追问的六层结构

当评委连续追问时，按这六层组织，不要跳：

```mermaid
flowchart LR
    A["业务目的<br/>为什么需要"] --> B["技术选型<br/>为什么用这个"]
    B --> C["实现原理<br/>大致怎么跑"]
    C --> D["代码实现<br/>文件/函数/参数"]
    D --> E["实际效果<br/>数据/演示"]
    E --> F["局限与改进<br/>哪里不行"]
```

### 示例：评委问“为什么用向量检索”

1. **业务目的**：学生问法和教材表述不一致，关键词召回低。
2. **技术选型**：bge-m3 + 余弦 + SQLite，不用 Chroma，因为规模小。
3. **实现原理**：文本→1024 维向量→余弦 top-5→回查 Neo4j。
4. **代码实现**：`qa_service._vector_search`、`embedding.ensure_index`、`vector_index.kp_search`。
5. **实际效果**：21 题课内 20/20，top-3 命中率 95%/90%（历史口径，依赖原始 doc 4 图谱），均值 1.61s。
6. **局限**：前置知识召回不足；没有基线对比；Embedding 挂了降级关键词。

**这个结构的好处**：即使你第 4 层记不清，前 3 层也能撑住；评委能看出你理解系统，而不是背答案。

## 13.3 不是自己负责的模块怎么讲（三个模板）

### 模板 A：你了解原理，但没写代码

> “这个模块我没有直接开发，但我理解它的定位：它是……，解决……问题。核心流程是……，上游是……，下游是……。代码上主要由队友负责，具体函数名/参数我不敢说死；如果您关心设计取舍，我可以从……角度解释。”

### 模板 B：你参与过联调，熟悉接口

> “这块我参与过接口联调和前端对接。后端提供……接口，返回……；前端在……页面调用，处理……。内部实现是队友负责的，我知道它大致是……，但具体算法细节我没有逐行看过。”

### 模板 C：你完全不了解，但知道它存在

> “这个模块我了解得比较浅，只知道它是……，用于……；具体实现我没有参与，不想凭印象误导您。如果方便，我可以请负责这块的队友回答，或者会后确认。”

**注意**：模板 C 不是丢分，硬编才是丢分。评委更反感“不懂装懂”。

## 13.4 “项目不足”怎么讲

### 四步法

1. **承认具体问题**：不要说“还有提升空间”，要说“D5/D6 只有 0.36–0.38”。
2. **给证据**：报告/代码/测试。
3. **解释原因**：跨块、学科差异、命名不一致；标明哪些是推测。
4. **给改进**：错误归因、两阶段、新封存集、PRECEDES Gold、基线对比。

### 示例

> “最大的不足是关系抽取的跨章节泛化。六文档 v1.8 无偏复测整体 0.7168，但 D5/D6 只有 0.36–0.38。我们归因到三个可能原因：文本更长导致跨块漏抽、Prompt 主要针对树章、实体命名不一致；这些还需要进一步错误归因确认。下一步是先归因，再决定两阶段还是领域 Prompt，同时另建新封存集，避免又在测试集上调参。”

### 不要说的话

- “我们的模型还不够强。”（太笼统，像甩锅）
- “这是因为数据不好。”（没有证据）
- “其他组也这样。”（不比烂）
- “时间不够。”（可以提，但不要当唯一理由）

## 13.5 “创新点”怎么讲

### 四层拆法

| 层次 | 怎么说 | 本项目 |
|---|---|---|
| 技术创新 | “我们没有自研算法” | 如实否认 |
| 工程创新 | “文档级隔离、抽取容错、sources 一致性、可撤销融合、评测纪律” | 主亮点 |
| 业务创新 | “图谱不是展示页，接到问答/路径/题库/批改” | 主亮点 |
| 应用创新 | “把成熟技术用到课程场景” | 有，但门槛不高 |

### 30 秒版本

> “我们的创新不在训练新模型，而在工程闭环和评测纪律。具体三点：文档级隔离避免同名知识点互相污染；抽取链路有完整的 JSON 容错、校验、断点续跑；知识融合可审计、可撤销。再加上我们主动披露封存集和 D5/D6 不达标，这些是很多 demo 没有的。”

### 不要说的话

- “我们用了最先进的大模型。”（不是创新）
- “我们首次将知识图谱用于教育。”（不准确，别人也做）
- “我们的准确率很高。”（要看口径）

## 13.6 个人贡献模板（需本人补充确认）

⚠️ **以下不是对你分工的推断，而是填写模板。** 仓库没有可靠的模块级分工记录；不要根据文件作者、Git 提交数或代码量推断。请找队友确认后填写。

### 表一：模块责任矩阵

| 模块 | 你的角色 | 你能讲到的深度 | 证据（可选） | 需确认 |
|---|---|---|---|---|
| 知识抽取 / Prompt | 负责 / 参与 / 了解 | 能讲原理+参数+踩坑 / 只能讲流程 | 代码/报告/演示 | ☐ |
| RAG 问答 | 负责 / 参与 / 了解 | 能讲检索链路+降级+流式 | `qa_service.py` | ☐ |
| 图谱与 Neo4j | 负责 / 参与 / 了解 | 能讲模型+MERGE+路径 | `kg_manager.py` | ☐ |
| 前端页面 / G6 | 负责 / 参与 / 了解 | 能讲组件+状态+交互 | `GraphCanvas.vue` | ☐ |
| 题库 / 自动标注 / 推荐 | 负责 / 参与 / 了解 | 能讲三层证据/七信号 | `kp_labeler.py` 等 | ☐ |
| 权限 / 认证 | 负责 / 参与 / 了解 | 能讲 JWT/权限矩阵 | `permissions.py` | ☐ |
| 数据库 / 迁移 | 负责 / 参与 / 了解 | 能讲 24 表/级联/备份 | `schema.py` | ☐ |
| 知识融合 | 负责 / 参与 / 了解 | 能讲候选/评分/折叠 | `services/fusion/*` | ☐ |
| 管理端 | 负责 / 参与 / 了解 | 能讲治理/审计/监控 | `admin_service.py` | ☐ |
| 评测 / 文档 | 负责 / 参与 / 了解 | 能讲 Gold/六文档/人工抽样 | `eval_*.py`、docs | ☐ |
| 部署 / 启动 | 负责 / 参与 / 了解 | 能讲 start.py/public 模式 | `scripts/start.py` | ☐ |

### 表二：你的“三句话”自我介绍

请按实际填写：

> “我主要负责 **______** 模块，具体做了 **______** 和 **______**。  
> 我参与过 **______** 的联调/测试，了解 **______** 的接口和数据流。  
> 其他模块如 **______**，我理解它们的定位和原理，但代码细节由队友负责。”

### 表三：你负责模块的“四个能讲”

对每个你标“负责”的模块，准备：

1. **一个业务目的**：为什么需要它。
2. **一个核心函数**：文件+函数名。
3. **一个关键参数**：数值+为什么。
4. **一个踩坑/改进**：遇到过什么问题，怎么解决。

例如（如果你负责抽取）：
- 目的：把非结构化文本变成图谱。
- 函数：`KnowledgeExtractor.extract`、`_merge_results`。
- 参数：6000 tokens/400 重叠；为什么：上下文和跨块指代的折中。
- 踩坑：JSON 截断导致整块失败 → `max_tokens=8192` + `finish_reason=length` 识别。

### 表四：你参与/了解模块的“三个能讲”

1. **一句话职责**。
2. **一条数据流**：从哪来，到哪去。
3. **一个边界/局限**。

例如（如果你不负责融合）：
- 职责：判断同一文档内两个知识点是否同义，读图时折叠。
- 数据流：候选扫描 → 评分 → LLM/人工审核 → Dry Run → 写映射 → 读图折叠。
- 边界：只做单文档；自动融合 0（保守）；样本只有 93 对。

## 13.7 1 分钟个人介绍模板

> 各位老师好，我是 **______**，在团队中主要负责 **______**。
>
> 我做的核心工作是 **______**：具体来说，**______**（一个业务问题），我采用了 **______**（技术方案），实现了 **______**（结果/代码/数据）。
>
> 在这个过程中，我遇到的最大问题是 **______**，最后通过 **______** 解决/缓解。
>
> 除了自己负责的部分，我也参与了 **______** 的联调和测试，了解 **______** 的接口和数据流；对于 **______** 等模块，我理解它们的定位和原理，具体代码由队友负责。
>
> 通过这个项目，我最大的收获是 **______**。

**注意**：不要念简历；要讲“问题—方案—结果—反思”。

## 13.8 白板/画图技巧

评委说“你画一下架构”时，不要慌。按这个顺序画：

1. 画三个框：前端、后端、存储。
2. 存储画两个：SQLite、Neo4j。
3. 后端画三条线：抽取、问答、题库。
4. 外部画两个：LLM、Embedding。
5. 再用箭头标数据流：文档→抽取→Neo4j→问答/路径/题库。

**画图时说**：
> “我先画整体，再展开一条链路。整体是前端 Vue、后端 FastAPI、双存储；这条是上传链路……”

**不要**：一上来画细节、写一堆类名、画得满黑板。

## 13.9 答辩红线：这些话不能说

| 不能说 | 替代说法 |
|---|---|
| “我们自研了大模型/算法” | “我们使用 DeepSeek/bge-m3，自研的是工程链路” |
| “准确率 93%” | “开发集 0.8312；六文档无偏 0.7168；人工抽样 94%” |
| “六篇都达标” | “整体达标，D5/D6 未达标” |
| “7 项指标全部达成” | “逐项对照，抽取逐篇口径有 2 篇未达标” |
| “数据不出校” | “课程文本会发给外部 API，私有化未实测” |
| “推荐能提升学习效果” | “只验证了召回安全，效果未验证” |
| “支持 Docker 部署” | “本地一键启动；Docker 是规划” |
| “跨课程知识融合” | “只做单文档内融合” |
| “字符级原文定位” | “分块级证据 + 阅读器联动” |
| “LLM 自动批改” | “主观题教师批改” |
| “我们用了 Chroma/LangChain” | “自研 SQLite 向量 + numpy 检索” |

## 13.10 演示失败时的应对

### 预案

1. **提前一天完整跑一遍**：上传→抽取→图谱→问答→路径→练习→批改。
2. **固定演示机**：Neo4j 不随仓库走，换机器图谱为空。
3. **备份**：
   - SQLite `app.db`；
   - Neo4j dump/导出；
   - 一份已抽取好的文档和课程；
   - 完整演示录屏（断网/模型故障时播放）。
4. **检查**：
   - `LLM_API_KEY`、`EMBEDDING_API_KEY` 余额；
   - Neo4j 连通；
   - 后端 `/health/deps`；
   - 问答是否降级（看 `retrieval_mode`）。
5. **不要临时上传超大文档**：抽取慢、可能超时。

### 现场故障话术

- **模型超时**：“当前外部模型响应超时，我先用已抽取好的图谱继续演示；问答部分我们有一段录屏。”
- **Neo4j 没起来**：“图谱服务未连接，系统会降级；我先展示已缓存的图谱数据/录屏。”
- **网络断了**：“问答依赖外部 API，断网时不可用；但文档阅读、题库、已抽取图谱仍可用。”
- **前端报错**：“这是前端状态问题，我刷新/换一个页面继续；核心数据在后端。”

**原则**：不慌、不编、不让全场等你修环境；用备份继续讲。

## 13.11 答辩礼仪与节奏

- **听完整问题再答**，不要抢话。
- **不会的题不要超过 5 秒硬撑**；说“我确认一下”比编好。
- **控制长度**：简洁版 30 秒，追问再展开 60–90 秒。
- **多用“第一/第二/第三”**，少用“然后……然后……”。
- **不贬低队友**：不会的模块说“队友负责”，不要暗示“不是我做的所以不知道”。
- **不夸大**：宁可少说一个亮点，不要多说一个不存在的能力。
- **收尾**：回答完加一句“这是我们的现状，也是下一步要改进的地方”，显得成熟。

---

# 第十四章 答辩前快速复习清单

## 14.1 必须记住的 30 个数字

| # | 数字 | 含义 |
|---|---|---|
| 1 | 4 | 文档格式：PDF/DOCX/TXT/MD |
| 2 | 4 | 关系类型：CONTAINS/PRECEDES/RELATED_TO/APPLIES_TO |
| 3 | 4 | 实体类型：概念/定理/公式/方法 |
| 4 | 6000 | 分块 tokens |
| 5 | 400 | 分块重叠 tokens |
| 6 | 4 | 抽取并发 |
| 7 | 1 | 单块重试次数 |
| 8 | 8192 | 抽取 max_tokens |
| 9 | 0.15 | 抽取默认温度 |
| 10 | 1024 | bge-m3 向量维度 |
| 11 | 5 | RAG top_k |
| 12 | 0.42ms | N=5000 向量检索 |
| 13 | 60s | 向量缓存 TTL |
| 14 | 1.61s | QA 平均响应 |
| 15 | 2.55s | QA 最大响应 |
| 16 | 20/20 | 问答课内正确 |
| 17 | 1/1 | 边界拒答（样本少） |
| 18 | 95% | top-3 召回（≥1 个） |
| 19 | 0.8312 | 开发集树章关系 F1 |
| 20 | 0.7168 | 六文档 v1.8 均值 |
| 21 | 0.7635 | 六文档 v1.8 pooled |
| 22 | 0.3625/0.3769 | D5/D6 关系 F1 |
| 23 | 94/100 | v1.8 人工抽样关系 |
| 24 | 0.8263 | v1.9.1 六篇均值（开发集） |
| 25 | 24 | SQLite 表 |
| 26 | 19 | API 路由模块 |
| 27 | 80 / 13 / 14 | test / eval / Playwright |
| 28 | 约 2.55 万 / 3.49 万 | 后端/前端代码行 |
| 29 | 1.0 / 0.8267 | 推荐 Recall@30：bias 默认 1.0（不丢题）；filter 规模化 0.8267（最低 0.2）；0.9867 是早期口径 |
| 30 | 0.952 | 融合候选闸门 F1 |

## 14.2 必须能说出的 20 个文件/函数

| # | 文件/函数 | 一句话 |
|---|---|---|
| 1 | `backend/app/main.py` | 应用入口、路由注册、lifespan |
| 2 | `core/database.py` | Neo4j 单例、关系类型映射 |
| 3 | `core/sql_database.py` | SQLite 兼容出口 |
| 4 | `db/schema.py` | 24 张表建表 SQL |
| 5 | `core/permissions.py` | 课程权限矩阵 |
| 6 | `core/dependencies.py` | `get_current_user` / `require_teacher` |
| 7 | `services/document_service.py` | 上传、解析、抽取、入图、级联 |
| 8 | `services/document_parser.py` | PDF/DOCX/TXT/MD 解析 |
| 9 | `services/knowledge_extractor.py` | 分块、Prompt、LLM、JSON、合并 |
| 10 | `services/kg_manager.py` | 批量建图、编辑、查询 |
| 11 | `services/embedding.py` | `ensure_index` / `build_index` / `sync_index` |
| 12 | `services/vector_index.py` | numpy 检索 + TTL 缓存 |
| 13 | `services/qa_service.py` | RAG 链路、降级、SSE |
| 14 | `services/path_recommender.py` | 前置/下一步/目标路径 |
| 15 | `services/kp_labeler.py` | 三层证据自动标注 |
| 16 | `services/question_recommender.py` | 七信号推荐 |
| 17 | `services/question_recall.py` | 五通道召回 |
| 18 | `services/grading_service.py` | 主观题批改 |
| 19 | `services/fusion/fusion_pipeline.py` | 融合应用/撤销 |
| 20 | `frontend-vue/src/components/GraphCanvas.vue` | G6 画布 |

## 14.3 必须能画的 8 张图

1. **四层架构图**：前端/后端/双存储/外部模型。
2. **上传时序图**：教师→API→Service→Parser→Extractor→Neo4j。
3. **RAG 链路图**：问题→embedding→索引→余弦→Neo4j→LLM→sources。
4. **双存储 ER 草图**：用户/课程/文档/题库/学习/向量 ↔ 图谱。
5. **Neo4j 图模型**：KnowledgePoint + 四类关系。
6. **文档状态机**：UPLOADED→PARSING→PARSED→EXTRACTING→BUILDING→COMPLETED/FAILED。
7. **权限矩阵**：三种角色 × 三档权限。
8. **融合流程图**：候选→评分→LLM/人工→Dry Run→应用→折叠→撤销。

## 14.4 答辩前 48 小时计划

### 第 1 天上午：统一口径（2 小时）

- [ ] 确认演示机代码是 v1.8 还是 v1.9.1。
- [ ] 统一 PPT/讲稿/README 的数字：24 表、19 API、80 test、40 docs、v1.8 口径。
- [ ] 把“0.93”“Chroma”“7 项全部达成”“Docker”从讲稿里删掉或标注。
- [ ] 确认六文档报告的 D5/D6 数字能背。

### 第 1 天下午：跑通演示（3 小时）

- [ ] `python start.py` 启动。
- [ ] `/health/deps` 正常。
- [ ] 上传一份小文档 → 解析 → 抽取 → 入图。
- [ ] 打开图谱、编辑一个节点、保存。
- [ ] 问 3 个问题：课程内、前置知识、课外。
- [ ] 学习路径：下一步/目标/前置。
- [ ] 题库：导入预览、自动标注、练习、批改。
- [ ] 管理端：用户、课程、系统、审计、融合。

### 第 2 天上午：模拟问答（2 小时）

- [ ] 用第十一章随机抽 30 题，每题 60 秒。
- [ ] 用第十二章随机抽 5 条追问链，连续追问。
- [ ] 录音回听：有没有“然后”“就是”“嗯”过多。
- [ ] 练 1 分钟/3 分钟介绍各 3 遍。

### 第 2 天下午：备份与彩排（2 小时）

- [ ] 备份 SQLite、Neo4j、演示文档。
- [ ] 录一份完整演示视频。
- [ ] 检查 API 余额、网络。
- [ ] 准备白板笔/翻页器/转接头。
- [ ] 早睡。

## 14.5 答辩前 2 小时清单

- [ ] 演示机启动，前后端都在跑。
- [ ] Neo4j 有数据，图谱能打开。
- [ ] 问答能返回 sources，`retrieval_mode=vector`。
- [ ] 浏览器标签：系统、PPT、录屏、文档。
- [ ] 关闭无关通知/聊天软件。
- [ ] 手机静音。
- [ ] 打印：1 分钟介绍、30 个数字、5 条追问链。
- [ ] 喝水、上厕所。

## 14.6 答辩前 10 分钟清单

- [ ] 深呼吸三次。
- [ ] 默念开场第一句。
- [ ] 默念三条铁律：不编、不冒充、主动说局限。
- [ ] 看一眼 30 个数字里的前 10 个。
- [ ] 告诉自己：评委不是来抓你，是来了解你做了什么。

## 14.7 评委可能现场让你做的事

| 要求 | 怎么应对 |
|---|---|
| “画一下架构” | 按 13.8 的五步画 |
| “打开代码看看” | 打开 `knowledge_extractor.py` 或 `qa_service.py`，讲 2 个函数即可 |
| “现场传一个文档” | 用小文档；提前准备；说明可能需要几十秒 |
| “问一个课外问题” | 演示正确拒答；说明边界题样本少 |
| “解释这行代码” | 只讲你确认的；不确定说“这块队友更熟” |
| “对比其他方案” | 用第三章的对比表，不贬低 |
| “说一个你们没做的” | 主动说 RAG 基线/推荐效果/PRECEDES 评测 |

## 14.8 20 题快问快答（最后自测）

1. 项目解决什么问题？→ 建图贵/慢/建完用不上。
2. 核心链路？→ 文档→抽取→Neo4j→问答/路径/题库。
3. 为什么用 Neo4j？→ 多跳/变长路径。
4. 为什么用 SQLite？→ 业务事实、零运维。
5. 为什么不用 Chroma？→ 规模小、numpy 够、少依赖。
6. 抽取分块？→ 6000/400，4 并发。
7. 关系四类？→ CONTAINS/PRECEDES/RELATED_TO/APPLIES_TO。
8. 准确率？→ 开发集 0.8312；六文档 0.7168/pooled 0.7635；D5/D6 不达标；人工 94%。
9. 0.93 怎么回事？→ 玩具数据，不可信。
10. RAG 链路？→ embedding→top5→Neo4j→LLM→sources。
11. 为什么 sources 一致？→ 只检索一次。
12. 索引何时重建？→ kp_id 集合/模型/融合 epoch 变化。
13. 路径算法？→ PRECEDES 变长路径，不是手写 BFS。
14. 推荐七信号？→ 薄弱/到期/难度/新颖/错题/重要性/语义。
15. 自动标注三层？→ 字面/向量/图谱，0.45/0.45/0.10。
16. 主观题批改？→ 教师 0–100，≥60 对；不自动。
17. 权限模型？→ 三角色 + 课程关系 + 三档权限。
18. JWT 怎么失效？→ token_version +1。
19. 双库一致性？→ 无事务，固定顺序/幂等/重试。
20. 最大不足？→ 跨章节泛化；PRECEDES 评测弱；推荐效果未验证。

## 14.9 最后一段话（答辩收尾）

> “我们的项目不是完美的。关系抽取在化学新章节上只有 0.36–0.38，PRECEDES 的评测样本很少，推荐还没有证明能提升学习效果。但我们把一条完整链路跑通了，并且用可复现的评测说明它哪里行、哪里不行。我们认为，知道自己不行，和知道自己行同样重要。谢谢各位老师。”

---

# 附录

## 附录 A：文档与代码冲突表（答辩前必须处理）

| # | 冲突 | 文档说法 | 当前代码/最新报告 | 建议口径 |
|---|---|---|---|---|
| 1 | 抽取 0.93 | `项目说明_v2.md` 写“F1=0.93” | 玩具文本；真实章节 v1.2 为 0.1614 | 删除 0.93，用开发集/六文档/人工抽样 |
| 2 | 0.8312 未标开发集 | 讲稿/使用说明 | 只是树章开发集 | 明确说“开发集” |
| 3 | v1.9.1 不在工作区 | 答辩版报告 | `PROMPT_VERSION=v1.8`，无化学规则 | 确认演示机；否则用 v1.8 口径 ⚠️ |
| 4 | 表数量 | 文档 22/23；讲稿 22 | `schema.py` 中 `CREATE TABLE IF NOT EXISTS` 为 24 张 | 统一 24；注意 `grep -c "CREATE TABLE"` 会把注释算成 25 |
| 5 | API 模块 | 旧 PPT 16 | 19 个 | 统一 19 |
| 6 | 测试/文档数 | README 74 test、29 docs | 80 test、40 docs（docs/*.md） | 统一 80/40 |
| 7 | Chroma | v2 写 Chroma | SQLite + numpy；Chroma 未使用 | 写“自研 SQLite 向量 + numpy” |
| 8 | Docker | v2 写 Compose/Dockerfile | 仓库无 Dockerfile | 写“本地一键；Docker 规划” |
| 9 | 41 秒 | 讲稿/PPT | 最新 4 文档最大 11.37s | 写“最新 11.37s；41s 是早期单样本” |
| 10 | 温度 | 讲稿写 0；V1.1 写 0.15 | 六文档评测 0.3；代码默认 0.15 | 说明“口径不统一，评测用 0.3” |
| 11 | 问答 20/21 | v2 | 课内 20/20 + 边界 1/1 | 写“20/20 + 1/1 拒答” |
| 12 | 知识点字符级定位 | 使用说明“回到原始片段” | 分块级证据 + 阅读器联动 | 写“分块级证据” |
| 13 | PRECEDES 从未评测 | 使用说明 | 六文档有 7 条 Gold | 写“样本很少，早期四章为 0” |
| 14 | 题库题型 | 交付说明写只有 3 种 | 5 种 + 教师批改 | 写 5 种 |
| 15 | 路径穿越 | 交付说明写有风险 | 已修复 | 删除过时描述 |
| 16 | langchain 死依赖 | 已从 requirements 移除 | 已清理 | 无需再提 |
| 17 | 代码规模 | CLAUDE 写 12.6k/2.3万 | 约 2.55 万/3.49 万（2026-11-14 实测） | 更新或删具体行数 |
| 18 | ProfileView 改密 | — | 未写回新 token，旧 token 失效 | 需修复/说明 ⚠️ |
| 19 | join_mode 管理端映射 | — | `auto/closed` 显示英文 | 小问题，可修 |
| 20 | 头像公开 | — | GET 公开 | 说明为 `<img>` 限制 |
| 21 | 推荐信号数量 | 部分文档写 8 信号 | 代码实际 7 个权重项，权重和 1.00 | 以代码为准，说明“8”是旧口径 |
| 22 | 问答测试数据作用域 | `test_qa_testset.py` 硬编码 course 5/doc 4 | 截至 2026-11-14，当前 live 只有 doc 100/128；doc 4 仅在 `backup/` 旧库/旧图谱中 | 答辩前恢复原始图谱或改 doc_id，否则复跑为空 ⚠️ |
| 23 | 关键词兜底实现 | 文档称“关键词检索兜底” | `_keyword_search` 用 `question[:20]` 整串 `CONTAINS`，20/20 题真实匹配为 0 | 说明这是降级路径，不是公平关键词基线；勿引用 0% 当关键词能力 |

## 附录 B：术语速查

| 术语 | 一句话解释 |
|---|---|
| LLM | 大语言模型，本项目用 DeepSeek 做抽取和生成 |
| Embedding | 把文本变成向量 |
| 向量维度 | bge-m3 输出 1024 个数 |
| 余弦相似度 | 两个向量方向接近程度 |
| RAG | 检索增强生成：先找资料再让模型回答 |
| top_k | 取最相关的 k 个知识点，本项目 5 |
| chunk | 分块，本项目 6000 tokens/400 重叠 |
| JSON mode | 要求模型输出合法 JSON |
| 幻觉 | 模型编造不存在的内容 |
| Precision | 输出的有多少是对的 |
| Recall | 该找的找回多少 |
| F1 | P 和 R 的调和平均 |
| Gold | 人工标注的标准答案 |
| 封存集 | 调参时不看、最后只测一次的测试集 |
| MERGE | Neo4j 的“存在则复用，不存在则创建” |
| Cypher | Neo4j 的查询语言 |
| 变长路径 | `[:PRECEDES*1..10]`，走 1 到 10 跳 |
| MERGE 键 | 本项目 `(course_id, document_id, name)` |
| kp_id | 知识点唯一 id，重新抽取会变 |
| 逻辑外键 | 数据库不建约束，代码保证引用关系 |
| 级联删除 | 删父数据时一起删子数据 |
| WAL | SQLite 的预写日志模式，提升并发 |
| JWT | 带签名的登录令牌 |
| PBKDF2 | 密码哈希算法 |
| token_version | 让旧 JWT 失效的版本号 |
| SSE | 服务器单向流式推送 |
| ANN | 近似最近邻检索 |
| HNSW | 一种 ANN 索引 |
| 召回层 | 先缩小候选知识点 |
| 精排 | 给候选题打分排序 |
| 分桶 | weak/review/new/advanced |
| Dry Run | 只预览不写入 |
| epoch | 融合/向量索引的版本号 |
| 折叠 | 读图时把融合源节点合并到规范节点 |
| sources | 本次回答实际使用的知识点 |
| retrieval_mode | vector/keyword/empty |

## 附录 C：代码索引（按主题）

### 后端入口与基础设施

- `backend/app/main.py`：lifespan、路由、CORS、静态托管、异常处理。
- `backend/app/core/config.py`：全部配置。
- `backend/app/core/database.py`：Neo4j 单例、关系类型、CRUD。
- `backend/app/core/sql_database.py`：SQLite 兼容出口。
- `backend/app/db/schema.py`：24 张表。
- `backend/app/db/migrations.py`：迁移。
- `backend/app/core/permissions.py`：权限矩阵。
- `backend/app/core/dependencies.py`：鉴权依赖。
- `backend/app/core/security.py`：PBKDF2/JWT。
- `backend/app/core/user_state.py`：账号态缓存。

### 文档与抽取

- `api/documents.py`
- `services/document_service.py`
- `services/document_parser.py`
- `services/knowledge_extractor.py`
- `services/extraction_cache.py`
- `services/extraction_diagnostics.py`
- `utils/text_processor.py`

### 图谱

- `services/kg_manager.py`
- `api/graph.py`
- `api/knowledge_graph.py`（legacy）

### RAG 与向量

- `api/qa.py`
- `services/qa_service.py`
- `services/embedding.py`
- `services/vector_index.py`

### 学习与路径

- `api/learning_path.py`
- `services/path_recommender.py`
- `api/learning.py`
- `services/learning_service.py`
- `api/favorites.py`
- `services/favorite_service.py`

### 题库与推荐

- `api/questions.py`
- `services/question_service.py`
- `services/question_importer.py`
- `services/question_extractor.py`（未挂载）
- `services/kp_labeler.py`
- `services/question_recommender.py`
- `services/question_recall.py`
- `api/practice.py`
- `api/grading.py`
- `services/grading_service.py`

### 课程、成员、邀请

- `api/courses.py`
- `api/course_members.py`
- `api/invites.py`
- `services/course_service.py`
- `services/member_service.py`
- `core/codes.py`

### 管理端

- `api/admin.py`
- `api/admin_fusion.py`
- `services/admin_service.py`
- `services/fusion/*`

### 前端

- `src/router/index.js`：路由与守卫。
- `src/stores/app.js`：认证/课程/学习上下文。
- `src/stores/aiChat.js`：AI 会话。
- `src/api/request.js`：axios 封装。
- `src/api/qaStream.js`：SSE。
- `src/api/sse.js`：SSE 解析。
- `src/components/GraphCanvas.vue`：G6。
- `src/views/TeacherView.vue`、`StudentView.vue`、`DocumentReaderView.vue`。
- `src/views/admin/*`：管理后台。

## 附录 D：需要你本人确认的事实清单

请逐项打勾，未确认前不要在答辩中当既定事实：

- [ ] 演示机/提交代码是 v1.8 还是 v1.9.1？
- [ ] 当前演示机 Neo4j 是否还有 course 5/doc 4？若没有，`test_qa_testset.py` 硬编码 doc 4 会复跑为空，需恢复旧图谱或改 doc_id。
- [ ] 是否需要把关键词兜底 `_keyword_search` 改成 jieba/BM25？当前实现实测 20/20 题真实匹配为 0。
- [ ] 团队实际分工：你负责/参与/了解哪些模块？
- [ ] 是否有新的封存集/六文档之外的评测？
- [ ] 是否补齐了问答三组基线对比？
- [ ] 是否做了用户验证/SUS/课堂试点？
- [ ] 是否做了 token 成本统计？
- [ ] 是否实测了私有化模型（Ollama/vLLM）？
- [ ] 是否修复了 `ProfileView` 改密 token 问题？
- [ ] 是否统一了 PPT/讲稿/README 的数字？
- [ ] 演示数据是否与演示机 Neo4j 一致？
- [ ] 是否有 Neo4j 备份/恢复方案？
- [ ] 是否已录制演示视频？
- [ ] 团队是否同意主动披露 D5/D6 不达标？
- [ ] 答辩是否允许提到“v1.9.1 是开发集”？

## 附录 E：本指南的问题统计

| 类别 | 数量 |
|---|---:|
| 第十一章高频问题 | 100 |
| 第十二章追问链问题 | 62（10 条链 × 6–7 问） |
| 第十二章挑战性问题 | 15 |
| 第十二章“不知道”场景 | 6 |
| 合计 | **183 个问题/应对场景** |

### 高频必问 Top 15

1. 项目解决什么问题？
2. 核心链路/架构？
3. 为什么用 Neo4j + SQLite？
4. 为什么用向量检索/RAG？
5. 抽取准确率到底多少？0.93 怎么回事？
6. 封存集/D5/D6 为什么不达标？
7. 为什么不用 Chroma/ANN？
8. 索引什么时候重建？
9. sources 为什么一致？
10. 学习路径怎么算？是不是 BFS？
11. 推荐效果怎么证明？
12. 两套数据库怎么保证一致？
13. JWT 怎么失效/怎么防越权？
14. 哪些是自研，哪些是第三方？
15. 最大不足/如果重做？

### 最可能深入追问的 8 个点

1. 六文档评测口径与 D5/D6。
2. `ensure_index` 的新鲜度逻辑。
3. 抽取 JSON 容错与关系过滤。
4. 文档级隔离与 kp_id 悬空。
5. 双库级联删除。
6. 推荐 Recall@K 与学习效果的区别。
7. 知识融合为什么自动 F1 为 0。
8. 多 worker/同步阻塞/缓存一致性。

---

## 结语

答辩不是“证明我们完美”，而是“证明我们真的做了、真的想过、真的知道边界”。

记住三句话：

1. **先讲结论，再讲证据，最后讲局限。**
2. **自研的说自研，集成的说集成，不会的说不会。**
3. **主动披露问题，比被评委问出来更加分。**

祝答辩顺利。

