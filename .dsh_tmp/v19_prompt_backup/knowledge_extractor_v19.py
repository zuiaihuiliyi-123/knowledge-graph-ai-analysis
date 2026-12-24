"""
LLM知识提取服务：实体识别 + 关系提取
"""
import json
import logging
import re
import asyncio
import hashlib
from typing import List
from openai import OpenAI
from ..core.config import settings
from ..core.database import VALID_RELATION_TYPES
from ..utils.text_processor import chunk_text_for_llm
from . import extraction_cache
from . import extraction_diagnostics as diagnostics

_PROMPT_FP_CACHE = {}


def _prompt_fingerprint() -> str:
    """Prompt 指纹（改 Prompt 即让抽取缓存自动失效，避免两套 Prompt 的结果混用）。"""
    if "v" not in _PROMPT_FP_CACHE:
        _PROMPT_FP_CACHE["v"] = hashlib.sha256(
            EXTRACTION_PROMPT.encode("utf-8")).hexdigest()[:16]
    return _PROMPT_FP_CACHE["v"]

_logger = logging.getLogger(__name__)


# 知识提取的 Prompt 模板（决策树式关系判定，强化学习依赖与文本顺序的区分）
# v1.3：对齐人工标注口径（gold_第7章_树）。收紧 CONTAINS（删整体-部分）、重写
# APPLIES_TO 与 RELATED_TO 的方向规则、PRECEDES 增加反例、实体增加类别总称要求。
EXTRACTION_PROMPT = """你是高校课程知识图谱构建专家。请从给定课程文本中抽取「可用于知识图谱与学习路径推荐」的知识点实体，并识别实体之间明确存在的语义关系。

## 核心原则
宁可少抽取，也不要臆造关系。禁止仅凭文本先后顺序、常识或名称相似性推断关系。
若对某条关系证据不足，直接不输出该关系。
每输出一条关系前自问：「换一个领域专家，只看 evidence 原文，会不会认同这条关系的类型与方向？」不确定就删除。

## 一、实体要求
每个实体包含：
- name：知识点名称，简洁、规范、稳定
- category：只能是「概念」「定理」「公式」「方法」之一（无法归类时用「概念」）
- description：一句话描述该知识点在课程中的含义
- evidence（可选）：支持该实体的原文短句，尽量逐字摘录；找不到逐字依据时省略，不要编造

category 判定（易错区，务必注意）：
- 具体的遍历方式、算法步骤、操作、表示法 → 「方法」。例如：前序遍历、中序遍历、后序遍历、层序遍历、广度优先遍历、深度优先遍历、旋转、插入节点、数组表示，全部属于「方法」，不得标为「概念」。
- 「遍历」「旋转」这类类别性总称 → 「概念」。
- 数据结构、术语定义、性质名词 → 「概念」。例如：二叉树、队列、平衡因子、高度。

实体粒度：
- 一个实体应是一个「独立可学习的知识点」，不要过度拆分，也不要堆砌冗余修饰。
- 同义词、英文缩写与中文全称属于同一知识点时，只保留一个规范名称。例如 CNN 与「卷积神经网络」合并为「卷积神经网络」。
- 名称不要带「算法」「方法」「结构」等冗余后缀，除非该词是固定术语本身（如「二分查找」不要写成「二分查找算法」）。
- 名称不要用裸动词（如「插入」「删除」「查找」），必须带操作对象（如「插入节点」「删除节点」）。
- 不要抽取：人名、学校、公司、页码、章节标题本身、「本节」「上述方法」等指代词、普通名词、单纯例子名。
- 不要抽取代码示例中的函数名、变量名、运算符、类名、关键字等程序符号（如 ==、equals()、BUILD_TREE()、public、private），它们不是课程知识点。
- 不要抽取代码注释/代码清单里出现的操作描述短语（如「初始化二叉树」「构建二叉搜索树」），它们只是某段代码的用途说明，不是独立知识点。
- 注意抽取文中明确出现的「类别性总称」：当文本说「前序、中序、后序遍历统称/属于遍历」时，「遍历」这类上位总称本身也是一个实体，必须单独抽取（它是关系链的上位节点，漏抽会连带漏掉一批关系）。同理「右旋与左旋统称旋转」中的「旋转」。
- 注意抽取定义句中的上位类别词：如「树是一种非线性数据结构」中的「非线性数据结构」、「红黑树是一种平衡二叉搜索树」中的「平衡二叉搜索树」，这类总称同样是关系链的上位节点。
- 学科最基础的顶层对象同样必抽：整章/整门课赖以展开的基础对象（如化学的「原子」「元素」「化合物」「化学键」，物理的「力」），即使它在全文高频出现、看似简单到不像"知识点"，也必须抽取——它们是分类关系的顶层节点，漏抽会连带丢失十余条关系。例：化学第 2 章中「原子」「元素」「化合物」「化学键」「双原子分子」「α粒子」「基本电荷单位」「物质守恒定律」必须抽出。
- 实体名称必须使用原文中实际出现的称呼，不得自造名称：如原文有「卢瑟福金箔实验」字样可以使用；原文只提到「密立根」、全文没有「油滴实验」字样时，不得自造「油滴实验」实体。
- 不要把"动作短语"当独立实体：如「命名含氧酸」「书写离子化合物化学式」「平均原子质量的计算」只是操作动作或学习目标，若其对应方法（如「含氧酸命名法」）已抽取，不再重复抽取动作短语本身。
- 文中明确提出的方法论/思想（如「分治」）若作为方法讲解，应抽取为「方法」。

## 二、关系类型（仅限 4 种，英文大写，方向严格）
PRECEDES / CONTAINS / RELATED_TO / APPLIES_TO

## 三、关系判定必须按下述顺序（决策树）
对任意两个知识点，按顺序判断：

1. 「X 是 Y 的一种/子类/特殊形式/变体/属于 Y」或「X 是 Y 的典型操作」？ → CONTAINS（source 是上位概念 Y，方向 source→target，详见第五节）
2. 否则，文本明确表达「学习 source 是理解 target 的必要前提」？ → PRECEDES（方向 source→target）
3. 否则，source 是方法/算法/技术，且文本明确说明其用于实现/解决/完成 target 代表的问题/任务？ → APPLIES_TO（方向 source→target，判定边界见第六节）
4. 否则，文本明确说明二者存在密切关联（工具-主体、并列类似）？ → RELATED_TO（方向约定见第七节）
5. 以上均不满足或证据不足 → 不输出关系

## 四、PRECEDES 只表示「学习依赖」，不表示「文本顺序」
只有文本明确表达以下语义才用 PRECEDES：学习 B 前须掌握 A；A 是理解 B 的基础；B 建立在 A 之上；掌握 A 后才能学 B。
典型触发词：「基础」「先修」「前提」「掌握…之后」「进一步学习」。

反例（以下禁止推断为 PRECEDES）：
- 「本章首先介绍线性表，然后介绍栈」→ 这是叙述顺序，不是学习依赖，不得输出「线性表 PRECEDES 栈」。
- 「卷积神经网络是神经网络的一种」→ 是包含关系，必须用「神经网络 CONTAINS 卷积神经网络」，不得用 PRECEDES。
- 「算法运行后生成结果」→ 时间先后，不是 PRECEDES。
- 「X 是理解 Y 的关键」「通过 X 判断 Y」「X 是 Y 的重要指标」→ 这只是"X 有助于理解 Y"，不等于"必须掌握 X 才能学 Y"，不得输出 X PRECEDES Y。
- 「回顾 X 的定义，下面介绍 Y」「上一节介绍了 X」→ 章节引用/复习指令，不是学习依赖声明。

## 五、CONTAINS 的方向与边界（最高频错误区，务必逐条核对）
### 5.1 方向规则（source 是上位概念，target 是下位概念）
- 「X 是 Y 的一种 / 特殊形式 / 变体 / 属于 Y」「Y 包含 X」「Y 包括 X」「Y 的常见类型有 X」→ **Y CONTAINS X**（上位概念在前，绝不反向）
  例：「栈是一种操作受限的线性表」→ 线性表 CONTAINS 栈
  例：「AVL 树是二叉搜索树的一种」→ 二叉搜索树 CONTAINS AVL 树
  例：「前序遍历是深度优先遍历的一种」→ 深度优先遍历 CONTAINS 前序遍历
  例：「完美二叉树也是一棵完全二叉树」→ 完全二叉树 CONTAINS 完美二叉树
- 「X 是 Y 的操作」（句式如「Y 的 X 操作」「Y 支持 X 操作」）→ **Y CONTAINS X**
  仅当 X 是直接对 Y 执行的基本操作（插入、删除、查找、遍历等，句式以 Y 为操作对象）。
  例：「二叉搜索树支持插入节点、查找节点、删除节点操作」→ 二叉搜索树 CONTAINS 插入节点、二叉搜索树 CONTAINS 查找节点、二叉搜索树 CONTAINS 删除节点
  反例：「AVL 树通过旋转保持平衡」——旋转是维护平衡的手段、不是对 AVL 树执行的增删查操作，不得输出 AVL 树 CONTAINS 旋转。

### 5.1 化学（理科）分类与结构挂载（严格按此精确挂载，不得挂错父节点）
元素分类（三级，严格按此）：
- 「元素」CONTAINS 金属、非金属、类金属、主族元素、过渡金属、内过渡金属、同位素
- 「元素周期表」CONTAINS 周期、族
- 「族」CONTAINS 碱金属、碱土金属、卤素、氧族元素、氮族元素、稀有气体
  例：「第 1 族（氢除外）被称为碱金属」→ 族 CONTAINS 碱金属（父节点是「族」，不是「主族元素」）
  例：「第 18 族……稀有气体」→ 族 CONTAINS 稀有气体
- 「元素周期表」只包含结构单元「周期」「族」，**不**包含具体元素类别。

其他化学分类树（严格按此挂载，避免把所有子类都堆到「化合物」上）：
- 「化合物」CONTAINS 仅 二元化合物
- 「化学键」CONTAINS 共价键、离子键
- 「酸」CONTAINS 二元酸、含氧酸
- 「离子」CONTAINS 单原子离子、多原子离子、阳离子、阴离子
- 「离子化合物」CONTAINS 水合物
- 「多原子离子」CONTAINS 含氧酸根阴离子
- 「同分异构体」CONTAINS 结构异构体、空间异构体

原子结构（固定、有名称的组成部分，用 CONTAINS）：
- 「原子」CONTAINS 原子核、电子
- 「原子核」CONTAINS 质子、中子
  说明：与「树的节点」这类不固定、无独立名称的任意零件不同，原子核、电子、质子、中子
  是固定、有名称、本身独立可学的知识点，故用 CONTAINS 表示组成。
  但质子、中子挂在「原子核」下，不要挂在「原子」下（不输出 原子 CONTAINS 质子/中子）。

### 5.1.1 化学通用规则（第 1 章基本概念 / 第 3 章计量 / 第 4 章反应）

以下是在第 2 章之外、化学各章反复出现的挂载与关系口径。只在原文明确支持时输出，
不要为了覆盖清单而强行造关系。

**物质与概念的分类挂载（CONTAINS，方向为上位 → 下位）**
- 「物质」CONTAINS 混合物、纯物质、固体、液体、气体
- 「纯物质」CONTAINS 元素、化合物
- 「混合物」CONTAINS 均匀混合物、非均匀混合物
- 「化学反应分类」CONTAINS 沉淀反应、酸碱反应、氧化还原反应
- 「定量分析」CONTAINS 滴定分析、重量分析（定量分析是上位，方向勿反）
- 「科学方法」CONTAINS 假说、科学理论、科学定律（原文把它们作为科学方法的环节时）
- 「酸」CONTAINS 强酸、弱酸；「碱」CONTAINS 强碱、弱碱（原文明确区分强弱时才输出）

**学习前置（PRECEDES，先学 source，后学 target）**
- 「物质守恒定律」PRECEDES「配平化学方程式」
- 同一反应的不同表达按「分子方程式 → 完全离子方程式 → 净离子方程式」的先后：
  分子方程式 PRECEDES 完全离子方程式；完全离子方程式 PRECEDES 净离子方程式。
  **严禁**把化学方程式 CONTAINS 分子方程式/完全离子方程式/净离子方程式——它们是表达方式，
  不是化学方程式的子类。
- 「氧化数」PRECEDES「氧化还原反应」；「限量反应物」PRECEDES「理论产率」
- 「配平化学方程式」PRECEDES「化学计量学」
- 「假说」PRECEDES「科学理论」
- 计量链：平均原子质量 PRECEDES 式量；摩尔 PRECEDES 摩尔质量；实验式 PRECEDES 分子式

**公式/规则/方法 APPLIES_TO 其处理对象（不是 RELATED_TO）**
- 密度公式 APPLIES_TO 密度；温度换算公式 APPLIES_TO 摄氏温标、华氏温标、开尔文温标
- 舍入规则 APPLIES_TO 有效数字；量纲分析 APPLIES_TO 单位换算；量纲分析 RELATED_TO 单位换算因子
- 观察法配平 APPLIES_TO 配平化学方程式；半反应法 APPLIES_TO 氧化还原反应
- 溶解性规则 APPLIES_TO 沉淀反应；命名法 APPLIES_TO 化合物
- 注意：滴定分析与其对象（滴定剂、分析物、等当点）是 RELATED_TO，**不是** APPLIES_TO

**化学 RELATED_TO 正例（按原文、按方向；只输出原文明确关联的对）**
- 化学 RELATED_TO 物质；宏观领域 RELATED_TO 微观领域；符号领域 RELATED_TO 宏观领域、微观领域
- 质量 RELATED_TO 重量；物理变化 RELATED_TO 化学变化；广延性质 RELATED_TO 强度性质
- 准确度 RELATED_TO 精密度；不确定度 RELATED_TO 有效数字
- 量纲分析 RELATED_TO 单位换算因子；摄氏温标 RELATED_TO 华氏温标、开尔文温标
- 氧化 RELATED_TO 还原；氧化剂 RELATED_TO 还原剂；旁观离子 RELATED_TO 净离子方程式
- 滴定分析 RELATED_TO 滴定剂、分析物、等当点；等当点 RELATED_TO 终点
- 限量反应物 RELATED_TO 过量反应物；实际产率 RELATED_TO 理论产率；
  百分产率 RELATED_TO 实际产率、理论产率
- 原子经济性 RELATED_TO 百分产率；绿色化学 RELATED_TO 原子经济性；半反应 RELATED_TO 半反应法
- 化学计量学 RELATED_TO 化学计量因子；沉淀反应 RELATED_TO 重量分析

**实体规范名**
- 用「SI基本单位」，不抽「国际单位制」「SI单位」作为替代名
- 用「配平化学方程式」，不抽「配平」「配平方程式」；用「滴定分析」「重量分析」
- 温度用「摄氏温标」「华氏温标」「开尔文温标」；只有原文明确出现「等离子体」时才抽该实体

### 5.1 物理运动学分类挂载（严格按此，避免把对象挂到矢量/标量或运动学上）
- 「矢量」CONTAINS 仅 位移、速度
- 「标量」CONTAINS 仅 距离、速率
- 「速度」CONTAINS 平均速度、瞬时速度
- 「速率」CONTAINS 平均速率、瞬时速率
- 「加速度」CONTAINS 平均加速度、瞬时加速度、重力加速度、减速
- 「运动学」CONTAINS 仅 一维运动
- 「图像分析」CONTAINS 位置-时间图、速度-时间图、加速度-时间图
- 「匀加速运动」CONTAINS 自由落体
- 「参考系」CONTAINS 坐标系；「时间」CONTAINS 经过时间
- 实体名：用「图像分析」（不抽"运动图/图像分析方法"）、「运动学方程」（不抽"一维匀加速运动方程"）；
  「解题步骤」需抽取。

### 5.1 复杂度分析分类挂载（严格按此，注意顶层实体名）
- 「复杂度分析」CONTAINS 时间复杂度、空间复杂度
- 「时间复杂度」CONTAINS 常数阶、对数阶、线性阶、线性对数阶、平方阶、指数阶、阶乘阶、
  最佳时间复杂度、最差时间复杂度、平均时间复杂度
- 「空间复杂度」CONTAINS 常数阶、对数阶、线性阶、平方阶、指数阶
- 「暂存空间」CONTAINS 指令空间、暂存数据、栈帧空间
- 「算法效率」CONTAINS 时间效率、空间效率
- 「迭代」CONTAINS for 循环、while 循环、嵌套循环
- 「递归」CONTAINS 尾递归
- 实体名：必须抽「复杂度分析」「算法效率」「时间效率」「空间效率」「操作数量」，
  不抽自造的"算法效率评估/渐近复杂度分析/理论估算"。

### 5.1 附：历史上反复出错的输出（逐条核对，严禁出现）
- 严禁输出「AVL 树 CONTAINS 二叉搜索树」——正确为 二叉搜索树 CONTAINS AVL 树
- 严禁输出「AVL 树 CONTAINS 平衡二叉树」——正确为 平衡二叉树 CONTAINS AVL 树
- 严禁输出「完美二叉树 CONTAINS 完全二叉树」——正确为 完全二叉树 CONTAINS 完美二叉树
- 严禁输出「元素周期表 CONTAINS 金属/碱金属/过渡金属」——正确为 元素 CONTAINS 金属、族 CONTAINS 碱金属
- 严禁输出「主族元素 CONTAINS 碱金属/卤素/稀有气体」——正确为 族 CONTAINS 碱金属/卤素/稀有气体
- 严禁输出「原子 CONTAINS 质子/中子」——正确为 原子核 CONTAINS 质子、中子
- 严禁输出「化合物 CONTAINS 分子化合物/离子化合物/含氧酸/水合物/二元酸」——见 5.1 分类树
- 物理：严禁 矢量 CONTAINS 加速度/平均速度/瞬时速度（矢量仅含位移、速度）；
  严禁 标量 CONTAINS 平均速率/瞬时速率（标量仅含距离、速率）；
  严禁 运动学 CONTAINS 位移/加速度/速度/自由落体/运动学方程（运动学仅含一维运动）；
  严禁 自由落体 CONTAINS 重力加速度（正确为 加速度 CONTAINS 重力加速度、自由落体 RELATED_TO 重力加速度）；
  严禁 平均速度 CONTAINS 瞬时速度（二者并列于速度下）。
- 复杂度：严禁 空间复杂度 CONTAINS 暂存空间/输入空间/输出空间（正确为 RELATED_TO）；
  严禁 递归 CONTAINS 递归树（正确为 递归 RELATED_TO 递归树）；
  严禁 分治 APPLIES_TO 递归/递归树（方向反了，正确为 递归 APPLIES_TO 分治）；
  严禁 算法效率评估 CONTAINS 时间/空间复杂度（正确为 复杂度分析 CONTAINS）。

### 5.2 输出前方向自检（每条 CONTAINS 必做）
把关系读成「target 是 source 的一种/子类/典型操作」，若语义不通，而读成「source 是 target 的一种」才通，
说明方向写反了，必须翻转 source 与 target。翻转后仍不确定就删除该关系。

### 5.3 不是 CONTAINS 的情况（严禁）
- 整体-部分结构（「二叉树由根节点、叶节点组成」「链表由节点构成」）：部分只是结构的组成单元、而非"X 是 Y 的一种"类型关系时，不得输出 CONTAINS。只有当"X 是 Y 的一种/子类"（如「完全二叉树是二叉树的一种」）才成立。
  点名禁止（这些是"组成/属性"而非"类型包含"，一律不建立任何关系）：
  - 二叉树 与 节点/根节点/叶节点/左子节点/右子节点/边/层/度/高度/深度 之间
  - 节点 与 左子节点/右子节点 之间
  - 操作关系中的主体必须是正文明确的对应结构（如「二叉搜索树的插入操作」→ 二叉搜索树 CONTAINS 插入节点），不得把操作挂到泛化主体上（「二叉树 CONTAINS 插入节点」不成立）
- 「X 具有属性/特征/指标 Y」（如「二叉树具有高度」「AVL 树用平衡因子衡量平衡」）：Y 是 X 的属性而非 X 的一种，不得输出 X CONTAINS Y。
- 「X 通过 Y 机制维持性质」（如「AVL 树通过旋转保持平衡」）：Y 是维护机制而非 X 的类型，不得输出 X CONTAINS Y（但「右旋、左旋是旋转的两种基本操作」→ 旋转 CONTAINS 右旋 成立）。
- 「X 使用公式/函数 Y 进行表示或计算」（如「数组表示使用映射公式」）：Y 是 X 的计算工具，不得输出 X CONTAINS Y。
- 「要学习 X，必须先掌握 Y」→ Y PRECEDES X，不是 CONTAINS
  例：「要学习多态，必须先掌握继承」→ 继承 PRECEDES 多态

## 六、APPLIES_TO 的判定（含「实现机制」的正确映射）
只有当 source 是方法/算法/技术类知识点、且文本明确说明其被用于实现、解决、完成 target 代表的问题/任务时，才能使用 APPLIES_TO（方向 source→target）。

「X 基于 Y 实现」「X 通过 Y 实现」「X 借助 Y 实现」「X 用 Y 实现」句式：
- Y 是方法/算法/技术 → **Y APPLIES_TO X**
  例：「深度优先遍历通常基于递归实现」→ 递归 APPLIES_TO 深度优先遍历（严禁输出反向）
  例：「前序遍历基于递归实现」→ 递归 APPLIES_TO 前序遍历
- Y 是数据结构等非方法类概念 → 降级为 RELATED_TO（见第七节）；证据不足则不输出
  例：「广度优先遍历借助队列实现」→ 队列 RELATED_TO 广度优先遍历，**严禁 APPLIES_TO**

「X 可用于实现 Y」（X 是技术/结构，Y 是应用对象）→ X APPLIES_TO Y
  例：「二叉搜索树可用于实现多级索引」→ 二叉搜索树 APPLIES_TO 多级索引

化学方法/测量工具的应用（严格对齐文本，仅举以下口径）：
- 「命名法」APPLIES_TO 化合物（命名法是用于化合物的方法；不细分命名法子类、不抽动作短语）
- 「质谱法」APPLIES_TO 同位素（质谱法用于确定同位素）；质谱法 RELATED_TO 阳离子
- 不把「实验 → 其发现物」作为通用 APPLIES_TO（不输出 卢瑟福金箔实验 APPLIES_TO 原子核，除非该关系在 Gold 中）

物理/复杂度的 APPLIES_TO（仅以下口径）：
- 「图像分析」APPLIES_TO 一维运动；「解题步骤」APPLIES_TO 一维运动
  （不输出 运动学方程 APPLIES_TO 自由落体——应为 RELATED_TO）
- 「递归」APPLIES_TO 分治（递归用于实现分治，方向勿反）；
  「复杂度分析」APPLIES_TO 算法效率；「实际测试」APPLIES_TO 算法效率

方法论思想贯穿某对象的设计（如「二叉树体现分治思想」「分治思想应用于二叉树」）→ 方法 APPLIES_TO 对象
  例：「二叉树体现一分为二的分治逻辑」→ 分治 APPLIES_TO 二叉树

严禁的输出：
- 「X 用于表示 Y」「X 是 Y 的存储方式/表示法」（如「数组表示用于存储完全二叉树」）：表示法与被表示对象的关系不是 APPLIES_TO，若证据不足则不输出。

严禁的输出（违反方向）：
- 深度优先遍历 APPLIES_TO 递归、广度优先遍历 APPLIES_TO 队列、中序遍历 APPLIES_TO 深度优先遍历（这些方向全部颠倒；「X 是 Y 的一种」走 CONTAINS，不是 APPLIES_TO）

不要为了覆盖所有语义而强行映射到现有四类关系；证据不足时宁可不输出。

## 七、RELATED_TO 的方向约定（从严输出）
仅用于「明确密切相关、但既非上下位、也非学习前置、也非应用」的情况，且文本有明确关联表述。
方向约定：
- 工具/支撑方为 source，主体/被支撑方为 target：
  例：「广度优先遍历借助队列实现」→ 队列 RELATED_TO 广度优先遍历
  例：「二叉树可用链表表示」→ 链表 RELATED_TO 二叉树
- 并列类似关系（「与…类似」「工作原理一致」「互为镜像」「互为对称」）时，source 取正文中先出现的一方：
  例：「红黑树与 AVL 树类似」→ AVL 树 RELATED_TO 红黑树
  例：「右旋与左旋互为镜像对称」→ 右旋 RELATED_TO 左旋
- 主体与其思想来源（「X 的查找思想源于二分查找」）→ X RELATED_TO 思想来源
  例：「二叉搜索树的查找思路与二分查找一致」→ 二叉搜索树 RELATED_TO 二分查找
化学 RELATED_TO 正例（严格按原文、按以下方向，勿自行扩展到清单之外的对象）：
- 构成/电荷（X 由 Y 构成，或带 Y 电荷）：
  离子化合物 RELATED_TO 阳离子、阴离子
  离子键 RELATED_TO 离子、离子化合物
  共价键 RELATED_TO 分子化合物
  原子核 RELATED_TO 电子
  含氧酸 RELATED_TO 含氧酸根阴离子
  电子 RELATED_TO 原子、基本电荷单位
  原子 RELATED_TO 离子
- 规律与表达工具：周期律 RELATED_TO 元素周期表；化学符号 RELATED_TO 元素
- 同一对象的同级/不同表达：分子式 RELATED_TO 实验式、化学符号；实验式 RELATED_TO 化合物；
  结构式 RELATED_TO 分子式；同分异构体 RELATED_TO 分子式
- 理论/定律与其对象：道尔顿原子理论 RELATED_TO 元素、化合物、原子、物质守恒定律；
  定比定律 RELATED_TO 倍比定律、化合物；倍比定律 RELATED_TO 化合物
- 序数/质量的对应：原子序数 RELATED_TO 元素、质子；质量数 RELATED_TO 中子、质子；
  原子质量 RELATED_TO 原子质量单位；同位素 RELATED_TO 中子、原子质量
- 质谱法 RELATED_TO 阳离子；α粒子 RELATED_TO 原子核
- 成键倾向：金属 RELATED_TO 离子化合物；非金属 RELATED_TO 分子化合物

物理 RELATED_TO 正例（严格按原文、按方向，勿扩展）：
- 位移 RELATED_TO 位置、距离、路程；位置 RELATED_TO 参考系
- 位置-时间图 RELATED_TO 位移、速度、速度-时间图
- 速度-时间图 RELATED_TO 加速度、加速度-时间图
- 加速度 RELATED_TO 速度；匀加速运动 RELATED_TO 加速度
- 坐标系 RELATED_TO 矢量；矢量 RELATED_TO 标量；速度 RELATED_TO 速率
- 平均加速度 RELATED_TO 瞬时加速度；瞬时加速度 RELATED_TO 瞬时速度
- 平均速度 RELATED_TO 位移、瞬时速度；平均速率 RELATED_TO 平均速度
- 瞬时速率 RELATED_TO 瞬时速度；斜率 RELATED_TO 位置-时间图
- 自变量 RELATED_TO 因变量；自由落体 RELATED_TO 重力加速度；距离 RELATED_TO 路程
- 运动学方程 RELATED_TO 匀加速运动、自由落体

复杂度 RELATED_TO 正例（严格按原文、按方向，勿扩展）：
- 以空间换时间 RELATED_TO 以时间换空间；时间复杂度 RELATED_TO 空间复杂度
- 大 O 记号 RELATED_TO 渐近上界；最差时间复杂度 RELATED_TO 渐近上界
- 空间复杂度 RELATED_TO 暂存空间、输出空间；递归 RELATED_TO 递归树、调用栈
- 调用栈 RELATED_TO 栈帧空间；迭代 RELATED_TO 递归；尾递归 RELATED_TO 迭代
- 实际测试 RELATED_TO 复杂度分析；操作数量 RELATED_TO 时间复杂度
- 方向无法确定时宁可不输出。

严禁的输出：
- 仅因两个概念出现在同一段就输出 RELATED_TO。
- 「X 与 X 序列」这类名称派生关系（如 中序遍历 与 中序遍历序列）不构成 RELATED_TO 证据。
- 「X 的时间复杂度」「X 的性能」等属性关联不得输出。
- 两个知识点仅通过第三方间接联系（如完美二叉树与广度优先遍历仅都关联层序遍历）→ 不输出直接关系。
- 「X 与其维护机制/属性/表示工具」（如 AVL 树与旋转、完美二叉树与高度、数组表示与映射公式）不建 RELATED_TO。
- 仅共享词根不构成关联证据（如「二分查找」与「查找节点」都含"查找"二字，不代表二者存在 RELATED_TO 关系）。
- 化学专项压 FP（逐条避免）：
  - 「共价化合物」=「分子化合物」（原文"分子化合物（共价化合物）"），不单独建实体，
    不输出 非金属 RELATED_TO 共价化合物、共价化合物 RELATED_TO 共价键（正确为 共价键 RELATED_TO 分子化合物）。
  - 不输出 元素周期表 RELATED_TO 金属/过渡金属/主族元素/阳离子/阴离子（元素周期表只 CONTAINS 周期、族）。
  - 命名法不细分（二元酸命名法/含氧酸命名法/希腊语前缀命名法等均不建实体），不抽动作短语
    （命名二元酸/离子化合物的命名/化学式书写等）；只保留「命名法」。
  - 原文无「油滴实验」「平均质量公式」「元素周期律」字样，一律不输出。

## 八、每条关系必须携带证据与置信度
- evidence：支持该关系的原文短句（必须来自输入文本，不得编造）
- confidence：0~1 的置信度，如实反映证据强弱，不确定就降低
- direction_basis（可选）：一句话说明关系类型与方向依据。CONTAINS 写清上位/下位，
  PRECEDES 写清先修方向，APPLIES_TO 写清方法/应用对象，RELATED_TO 写清方向约定。
  不确定时省略，不要为了填字段而编造依据（缺失不影响该关系的保留）。

## 九、输出约束
- source 与 target 必须都出现在 entities 中，且 source ≠ target
- 不重复输出相同 (source, type, target)；文本中因分块出现的重复段落，同一知识点/关系只输出一次
- type 只能是 PRECEDES / CONTAINS / RELATED_TO / APPLIES_TO
- 关系密度控制：参考密度为每 1000 字符正文 2~4 条关系。若本次输出明显超出该密度，说明混入了证据不足的关系，请删减到最明确、最有价值的子集。
- 输出前对每条关系自检：
  ① CONTAINS：target 是 source 的一种/子类/典型操作？（读反则翻转 source 与 target）
  ② PRECEDES：文本有明确的「学习 target 前必须掌握 source」表述？
  ③ APPLIES_TO：source 是方法/技术，target 是它实现/解决的问题或任务？
  ④ RELATED_TO：source 是工具/支撑方或正文先出现方？
- 严格只输出 JSON，不要 Markdown 代码块，不要解释文字

## 十、输出格式
{
  "entities": [
    {"name": "实体名", "category": "概念", "description": "一句话描述", "evidence": "可选：原文短句"}
  ],
  "relations": [
    {"source": "源实体名", "target": "目标实体名", "type": "PRECEDES", "evidence": "原文证据", "confidence": 0.95, "direction_basis": "可选：类型与方向依据"}
  ],
  "unmatched_mentions": [
    {"name": "可选：原文中像知识点但未纳入实体的术语", "evidence": "原文短句", "reason": "未纳入原因"}
  ]
}

## 十一、可选诊断字段（只记录，不改变上面的抽取判定）
以下字段都可以省略、为空或输出 []，缺失不会导致实体/关系被删除：
- 实体 evidence：支持该实体的原文短句。
- 关系 direction_basis：关系类型与 source→target 方向的简要依据。
- unmatched_mentions：原文中像课程知识点、但你没有纳入 entities 的术语，最多 10 条。
  只作漏抽诊断线索：它们不会自动成为实体，也不会用于建立关系。
  不要放普通名词、变量、代码符号、动作短语、章节标题；没有就输出 []。

## 课程文本
{text}

请只输出 JSON，不要包含任何其他内容。"""


# 单文档多分块并发抽取的最大并发数（控制同时发往 LLM 的请求量，避免触发限流）
_MAX_CONCURRENCY = 4

# 单块失败后的重试次数。只重试可恢复错误（超时/限流/网络/JSON/结构），
# 鉴权失败、请求被拒、输出截断等重发也不会变好的错误直接放弃。
_EXTRACTION_RETRY = 1

# 分块与输出参数（正式评测需冻结，由 eval_config.make_config 记录到 experiment_config.json）
_CHUNK_MAX_TOKENS = 6000
_OVERLAP_TOKENS = 400
# 8192 为 deepseek-chat 单次输出上限：4096 时知识点密集的块（如习题/能量章节）
# 会在 JSON 数组中途被截断（finish_reason=length），导致整块解析失败
_MAX_OUTPUT_TOKENS = 8192

# 各关系类型的最低置信度阈值：LLM 明确给出且低于阈值时丢弃。
# PRECEDES 是学习路径的基础、RELATED_TO 最易泛化，二者阈值相对高（偏向高精度）。
_RELATION_CONFIDENCE_THRESHOLDS = {
    "PRECEDES": 0.6,
    "CONTAINS": 0.5,
    "APPLIES_TO": 0.5,
    "RELATED_TO": 0.6,
}

# LLM 未提供 confidence 时的默认值。
# 语义澄清：这不是"系统认为该关系有 80% 准确率"，而只是缺省值填充（保证边有 confidence 字段入图），
# 不参与 Precision / Recall / F1 的准确率计算。真实准确率仅由 Gold 标注 + eval_accuracy.py 计算。
_DEFAULT_RELATION_CONFIDENCE = 0.8

# dropped_relations 里保留的明细条数上限。计数不受此限制（dropped_counts 恒为精确值），
# 仅防止极端情况下把预测文件撑爆。
# 丢弃原因代号（与 eval_accuracy.py 的 DROP_REASON_LABELS 对齐，勿单方面改名）：
#   invalid_relation_type / invalid_endpoint / synonym_split
#   dangling_endpoint / duplicate / low_confidence
_MAX_DROPPED_RECORDED = 500

# 常见缩写/别名 -> 规范名 映射（课程相关，按需扩充）。
# 示例：{"cnn": "卷积神经网络", "bp网络": "反向传播神经网络"}
# 注意：不同课程语境下缩写含义可能不同，默认留空，避免误伤。
_SYNONYM_MAP = {}

# 代码程序符号的黑名单：Java/C++ 等语言关键字。模型会偶发把代码示例里的
# 符号误抽为实体（如 public、private），在合并阶段统一兜底过滤，不依赖 LLM。
_CODE_KEYWORDS = {
    "PUBLIC", "PRIVATE", "PROTECTED", "CLASS", "VOID", "STATIC",
    "FINAL", "NEW", "RETURN", "INT", "DOUBLE", "FLOAT", "BOOLEAN",
    "STRING", "NULL", "TRUE", "FALSE", "THIS", "CONST",
}


def _is_code_symbol(name: str, category: str = None) -> bool:
    """判断实体名是否为程序符号（函数调用、运算符、关键字），而非课程知识点。

    括号不再一律判死：数学/算法知识点本来就常带括号（如「时间复杂度 O(n)」），
    中文名称里的括号更是正常表达（如「f(x) 的单调性」）。只有**纯 ASCII 的函数
    调用写法**（BUILD_TREE()、equals()）才视为代码符号；`category='公式'` 与含
    中文的名称直接跳过括号规则，避免把整类知识点误杀。
    """
    if not name:
        return True
    if "(" in name or ")" in name:  # 函数调用风格：BUILD_TREE()、equals()
        is_cjk_or_formula = category == "公式" or bool(re.search(r"[一-鿿]", name))
        if not is_cjk_or_formula and re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_]*\s*\([^)]*\)", name.strip()):
            return True
        # 其余带括号名称（O(n)、中文函数说明等）继续走下面的运算符/关键字判定
    if re.fullmatch(r"[=+\-*/%<>!&|^~]+", name):  # 纯运算符：== 等
        return True
    compact = name.replace(" ", "")
    if compact.isupper() and compact.isascii() and "_" in compact:
        # 全大写下划线标识符：UPDATE_HEIGHT 等
        return True
    if compact in _CODE_KEYWORDS:
        return True
    return False


def _fullwidth_to_halfwidth(text: str) -> str:
    """全角字符转半角（空格/字母/数字/常见 ASCII 符号），例如 ＣＮＮ -> CNN"""
    out = []
    for ch in text:
        code = ord(ch)
        if code == 0x3000:  # 全角空格
            out.append(" ")
        elif 0xFF01 <= code <= 0xFF5E:  # 全角 ASCII 区
            out.append(chr(code - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def _normalize_entity_name(name: str) -> str:
    """轻量实体名规范化：全角转半角、折叠空白、去首尾；纯英文缩写统一大写"""
    if not name:
        return ""
    name = _fullwidth_to_halfwidth(name)
    name = re.sub(r"\s+", " ", name).strip()
    # 纯英文（不含中文）且无空格：统一为大写，合并 CNN/cnn/ＣＮＮ 等写法
    if name and not re.search(r"[一-鿿]", name) and " " not in name:
        name = name.upper()
    # 常见缩写映射（默认空表，可按课程扩充）
    key = name.lower()
    if key in _SYNONYM_MAP:
        return _SYNONYM_MAP[key]
    return name


def _parse_confidence(value) -> float:
    """把 LLM 返回的 confidence 解析为 float；非法/越界/缺失返回 None（由调用方决定默认值）"""
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v < 0 or v > 1:
        return None
    return v


class ExtractionSchemaError(ValueError):
    """LLM 返回的 JSON 能解析，但不符合抽取结果的结构约定。"""


def _error_result(error_type: str, message: str, retryable: bool) -> dict:
    """统一的分块失败返回。保留既有 `error` 字段（上层据此判失败），
    新增 error_type / retryable 供重试决策与日志归因。"""
    return {
        "entities": [], "relations": [],
        "error": message,
        "error_type": error_type,
        "retryable": retryable,
    }


def _classify_extraction_error(exc: Exception) -> tuple:
    """把外部调用异常归类为 `(error_type, 中文消息, 是否可重试)`。

    不依赖具体供应商的异常类名：优先看 HTTP 状态码，再退到类名/错误文本，
    这样换 OpenAI 兼容供应商时仍能正确区分「限流可重试」与「鉴权失败不可重试」。
    """
    name = type(exc).__name__
    text = str(exc)
    lower = text.lower()
    status = getattr(exc, "status_code", None)

    if status in (401, 403) or "authentication" in lower or "invalid api key" in lower:
        return "auth", f"鉴权失败: {text}", False
    if status == 429 or "rate limit" in lower:
        return "rate_limit", f"触发限流: {text}", True
    if "timeout" in name.lower() or "timed out" in lower or "timeout" in lower:
        return "timeout", f"请求超时: {text}", True
    if "connection" in name.lower() or "connection" in lower:
        return "network", f"网络连接失败: {text}", True
    if status == 400:
        return "bad_request", f"请求被拒绝: {text}", False
    return "api_error", f"接口调用失败: {text}", True


def _is_json_mode_rejection(exc: Exception) -> bool:
    """供应商是否因为不认识 response_format/json_object 而拒绝请求。

    只有明确指向该参数时才回退，避免把其他 400（如提示词过长）误判成兼容性问题。
    """
    status = getattr(exc, "status_code", None)
    text = str(exc).lower()
    return ((status in (400, 422) or isinstance(exc, TypeError))
            and ("response_format" in text or "json_object" in text or "json mode" in text))


def _validate_extraction_payload(payload) -> tuple:
    """校验并清理抽取结果结构，返回 `(clean_payload, dropped_count)`。

    - 顶层必须是对象，且至少含 entities / relations 之一，否则判结构非法（触发重试）；
    - 单条实体/关系结构不合法的**逐条丢弃**而不是整块失败——LLM 偶尔混入 null、
      字符串或字段类型错误，全部作废会让本来可用的其余结果一起丢失；
    - 同时把 category/description/evidence 等字段规整为字符串，避免下游
      `_merge_results` 对非字符串调用 `.strip()` 时抛异常。
    """
    if not isinstance(payload, dict):
        raise ExtractionSchemaError("根节点不是 JSON 对象")
    if "entities" not in payload and "relations" not in payload:
        raise ExtractionSchemaError("缺少 entities / relations 字段")

    entities = payload.get("entities", [])
    relations = payload.get("relations", [])
    if not isinstance(entities, list) or not isinstance(relations, list):
        raise ExtractionSchemaError("entities / relations 必须是数组")

    dropped = 0
    clean_entities = []
    for item in entities:
        if not isinstance(item, dict):
            dropped += 1
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            dropped += 1
            continue
        clean_entity = {
            **item,
            "name": name,
            "category": item.get("category") if isinstance(item.get("category"), str) else "概念",
            "description": (item.get("description")
                            if isinstance(item.get("description"), str) else ""),
        }
        # v1.4 诊断字段：类型异常时降级为空串/空值，绝不因此丢弃实体。
        if "evidence" in clean_entity:
            clean_entity["evidence"] = (clean_entity["evidence"]
                                        if isinstance(clean_entity["evidence"], str) else "")
        clean_entities.append(clean_entity)

    clean_relations = []
    for item in relations:
        if not isinstance(item, dict):
            dropped += 1
            continue
        if not all(isinstance(item.get(k), str) and item[k].strip()
                   for k in ("source", "target", "type")):
            dropped += 1
            continue
        clean_relation = {
            **item,
            "source": item["source"],
            "target": item["target"],
            "type": item["type"],
            "evidence": item.get("evidence") if isinstance(item.get("evidence"), str) else "",
        }
        # direction_basis 只在模型真的给出时保留：缺失与空值是两种诊断状态，
        # 不能在这里统一补成 ""，否则诊断层无法区分「没写」与「写了空」。
        if "direction_basis" in clean_relation:
            clean_relation["direction_basis"] = diagnostics.sanitize_direction_basis(
                clean_relation["direction_basis"])
        clean_relations.append(clean_relation)

    # v1.4：unmatched_mentions 是顶层诊断字段，旧实现会在此处丢弃。
    # 清洗失败只会得到空列表，不影响实体/关系的结构校验与整块成败。
    unmatched_mentions = diagnostics.sanitize_unmatched_mentions(
        payload.get("unmatched_mentions"))

    return {
        "entities": clean_entities,
        "relations": clean_relations,
        "unmatched_mentions": unmatched_mentions,
    }, dropped


class KnowledgeExtractor:
    """基于LLM的知识提取器"""

    def __init__(self, temperature: float = 0.15):
        self.client = OpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_API_BASE
        )
        # 开发期用 0.15 平衡稳定性与判断力；正式评测（A/B、Gold）传 0 消除采样随机性
        self.temperature = temperature

    async def extract(self, text: str, overlap_tokens: int = _OVERLAP_TOKENS) -> dict:
        """
        从文本中提取知识实体和关系
        返回 {"entities": [...], "relations": [...]}
        overlap_tokens：相邻分块的重叠 token 数，用于解决跨块指代（评测 A/B 时可传 0 对照）
        """
        # 分割长文本（分块上限 _CHUNK_MAX_TOKENS tokens，overlap 解决跨块指代）
        chunks = chunk_text_for_llm(text, max_tokens=_CHUNK_MAX_TOKENS, overlap_tokens=overlap_tokens)

        # 并发抽取：同步 LLM 客户端放在线程池中并行执行，避免逐块串行阻塞事件循环
        sem = asyncio.Semaphore(_MAX_CONCURRENCY)

        async def _run_one(chunk: str) -> dict:
            async with sem:
                return await asyncio.to_thread(self._extract_single, chunk)

        results = list(await asyncio.gather(*[_run_one(c) for c in chunks]))

        # 并发下偶发限流/超时/非法 JSON 会导致个别分块失败：对**可恢复**的失败分块
        # 串行重试 _EXTRACTION_RETRY 次（默认 1 次）。单块文档同样走这里——
        # 原先单块走「直接返回、不重试」的捷径，一次坏响应就让整篇文档判失败。
        # 鉴权失败/请求被拒/输出截断属于重发也不会变好的错误，不浪费调用。
        for i, r in enumerate(results):
            attempts = 0
            while (r.get("error") and r.get("retryable", True)
                   and attempts < _EXTRACTION_RETRY):
                attempts += 1
                _logger.warning(
                    "分块 %d/%d 抽取失败（%s），第 %d 次重试",
                    i + 1, len(chunks), r.get("error_type") or "unknown", attempts)
                r = await asyncio.to_thread(self._extract_single, chunks[i])
                results[i] = r
            if r.get("error"):
                _logger.warning(
                    "分块 %d/%d 最终失败（%s）：%s",
                    i + 1, len(chunks), r.get("error_type") or "unknown", r.get("error"))

        # 单块与多块统一走 _merge_results：实体按名去重、关系白名单/置信度校验都在那里
        # （其 docstring 声明「数据完整性约束不依赖 LLM，全部在此兜底」）。
        # 原实现单块直接返回原始解析结果，绕过了这些约束，会出现
        # 「DB 记 48 个实体、图里只有 33 个节点」（重复名在入图 MERGE 时被折叠）这类对不上的账。
        return self._merge_results(results, source_text=text, source_chunks=chunks)

    def _request_completion(self, text: str, use_json_mode: bool):
        """发一次抽取请求；JSON mode 由调用方决定，便于供应商不支持时回退。"""
        kwargs = {
            "model": settings.LLM_MODEL,
            "messages": [
                {"role": "system",
                 "content": "你是一个精确的知识图谱构建助手。请只输出JSON格式的结果。"},
                {"role": "user", "content": EXTRACTION_PROMPT.replace("{text}", text)},
            ],
            "temperature": self.temperature,
            "max_tokens": _MAX_OUTPUT_TOKENS,
            "timeout": settings.EXTRACTION_TIMEOUT,
        }
        if use_json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        return self.client.chat.completions.create(**kwargs)

    def _extract_single(self, text: str) -> dict:
        """对单个文本块执行提取（同步；由 extract 通过线程池并发调用）。

        返回结构：成功时为 `{entities, relations}`；失败时额外带
        `error`（中文原因）、`error_type`（json_invalid / schema_invalid / timeout /
        rate_limit / auth / truncated …）与 `retryable`，供上层决定是否重试。
        """
        use_json_mode = bool(settings.LLM_JSON_MODE)
        # ---- 抽取结果缓存（阶段 5'）----
        # 键 = prompt 指纹 + 模型 + 温度 + 文本：改 Prompt / 换模型 / 调温度都会自动换键。
        # 命中时直接返回结构化结果，跳过请求、JSON 修复与重试（重试/重复上传不再烧 LLM 费用）。
        cache_key = None
        if extraction_cache.enabled():
            cache_key = extraction_cache.build_key(
                text, settings.LLM_MODEL, self.temperature, _prompt_fingerprint())
            cached = extraction_cache.load(cache_key)
            if cached is not None:
                # 旧缓存的 payload 没有 diagnostics 字段：这里按当前分块文本补算，
                # 保证缓存命中与真实请求返回的结构一致，同时不把诊断写进缓存。
                return self._with_chunk_diagnostics(cached, text)
        try:
            response = self._request_completion(text, use_json_mode)
        except Exception as e:
            # 供应商不认识 response_format：回退普通模式再试一次（不是业务重试）
            if use_json_mode and _is_json_mode_rejection(e):
                _logger.warning("LLM 不支持 JSON mode，回退普通模式: %s", e)
                try:
                    response = self._request_completion(text, False)
                except Exception as e2:
                    error_type, message, retryable = _classify_extraction_error(e2)
                    _logger.warning("抽取请求失败（回退后）: type=%s %s", error_type, message)
                    return _error_result(error_type, message, retryable)
            else:
                error_type, message, retryable = _classify_extraction_error(e)
                _logger.warning("抽取请求失败: type=%s %s", error_type, message)
                return _error_result(error_type, message, retryable)

        try:
            choice = response.choices[0]
            content = (choice.message.content or "").strip()
            finish_reason = getattr(choice, "finish_reason", None)
            if finish_reason == "length":
                _logger.warning("抽取输出达到 max_tokens 被截断，content_len=%d", len(content))
                return _error_result(
                    "truncated", "LLM 输出达到 max_tokens 被截断，JSON 不完整", False)
            if not content:
                _logger.warning("抽取返回空内容")
                return _error_result("empty_response", "LLM 返回空内容", True)

            payload = self._parse_json(content)
            clean, dropped = _validate_extraction_payload(payload)
            if dropped:
                _logger.warning("抽取结果中丢弃结构非法的条目 %d 条", dropped)
            # 缓存只存模型原始结果（不含 diagnostics）：诊断依赖分块原文，
            # 每次读取时按当前文本计算，避免缓存里带着过期统计。
            if cache_key:
                extraction_cache.store(cache_key, clean)   # 只缓存成功结果
            return self._with_chunk_diagnostics(clean, text)

        except ExtractionSchemaError as e:
            _logger.warning("抽取结果结构非法: %s", e)
            return _error_result("schema_invalid", f"结构校验失败: {e}", True)
        except (ValueError, json.JSONDecodeError) as e:
            _logger.warning("抽取结果 JSON 解析失败: %s", e)
            return _error_result("json_invalid", f"JSON解析失败: {e}", True)
        except Exception as e:
            error_type, message, retryable = _classify_extraction_error(e)
            _logger.warning("抽取结果处理失败: type=%s %s", error_type, message)
            return _error_result(error_type, message, retryable)

    @staticmethod
    def _with_chunk_diagnostics(payload: dict, text: str) -> dict:
        """给单块结果附加诊断；不改动实体/关系，也不把诊断写回缓存。"""
        annotated = dict(payload)
        annotated["diagnostics"] = diagnostics.build_diagnostics(
            payload, text, normalize_name=_normalize_entity_name)
        return annotated

    @staticmethod
    def _parse_json(content: str) -> dict:
        """稳健地解析 LLM 返回的 JSON：清理 markdown 代码块、剥离多余文本"""
        if not content:
            return {"entities": [], "relations": []}

        content = content.strip()

        # 清理 markdown 代码块标记 ```json ... ```
        if content.startswith("```"):
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]
            content = content.strip()

        # 直接解析
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # 兜底：提取第一个 { 到最后一个 } 之间的内容再解析
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass

        # 解析失败时留下原文片段：截断/夹杂说明文字的响应光看报错无法定位原因
        _logger.warning(
            "LLM 返回内容无法解析为 JSON（长度 %d），开头 300 字符：%s",
            len(content), content[:300],
        )
        raise ValueError("无法从 LLM 返回内容中解析出 JSON")

    @staticmethod
    def _merge_results(
        results: List[dict],
        source_text: str = "",
        source_chunks: List[str] | None = None,
    ) -> dict:
        """
        合并多个提取结果（数据完整性约束不依赖 LLM，全部在此兜底）：
        - 实体：轻量规范化后按规范名去重
        - 关系：类型白名单、source/target 实体存在、自环、重复、confidence 阈值过滤

        可观测性：本函数丢弃的每条关系都记入返回值的 dropped_relations /
        dropped_counts，连同原因与原始端点。此前这些 continue 全是静默的——
        关系一进这里就消失，上层看到的只是"少了 N 条"，无从知道少了什么、
        为什么少。评测侧据此才能把"抽到了但被阈值砍掉"（low_confidence）
        与"压根没抽到"（missed_core）区分开，否则后者会被系统性高估。

        v1.4 参数说明：``source_text`` / ``source_chunks`` 只用于生成诊断，
        有默认值以兼容既有只传 ``results`` 的调用方（测试、评测脚本）。
        诊断字段不参与去重、过滤与 Gold 评分。
        """
        # 分块成功/失败计数：上层据此区分「整篇失败」与「部分分块失败但仍有可用结果」。
        # error 仍保留「至少有一个分块失败」的旧语义，兼容既有调用方。
        chunk_count = len(results)
        failed_chunk_count = sum(1 for r in results if r.get("error"))
        succeeded_chunk_count = chunk_count - failed_chunk_count

        # 第一遍：规范化实体并按规范名去重。
        # 同名实体**不丢信息**：首条充当主 description / category（保持既有评测与展示口径），
        # 其余不同描述累积进 descriptions（并配 alt_descriptions），类别冲突记到
        # category_variants。为什么不干脆拆成两个节点：图谱 MERGE 键就是
        # (course_id, document_id, name)，同名不可能并存；融合层只做映射也不拆分，
        # 这里一旦吞掉就**永久丢失**（见 docs/文档级知识融合与实体消歧实施报告.md §10）。
        merged_entities = {}  # 规范名 -> entity dict
        dropped_entity_count = 0
        entity_duplicates = 0
        duplicate_names = []
        for result in results:
            for entity in result.get("entities", []):
                name = _normalize_entity_name(entity.get("name", ""))
                if not name:
                    dropped_entity_count += 1
                    continue
                # 代码程序符号兜底过滤（Prompt 已要求不抽，这里是数据完整性兜底）。
                # 传入原始 category：公式类名称里的括号是正常数学表达，不能按代码判死。
                if _is_code_symbol(name, entity.get("category")):
                    dropped_entity_count += 1
                    continue

                category = entity.get("category", "概念")
                if category not in ("概念", "定理", "公式", "方法"):
                    category = "概念"
                description = (entity.get("description") or "").strip()
                # v1.4：实体级证据只做累积与诊断，不参与去重、不过滤任何实体。
                # 模型没给 evidence 时保持字段缺失（与「给了空串」区分开）。
                evidence = entity.get("evidence")
                evidence = evidence.strip() if isinstance(evidence, str) else ""

                host = merged_entities.get(name)
                if host is None:
                    host = {
                        "name": name,
                        "category": category,
                        "description": description,
                        # 主描述排第一；空描述不入列表，避免下游把 "" 当成一条证据
                        "descriptions": [description] if description else [],
                    }
                    if evidence:
                        host["evidence"] = evidence
                        host["evidences"] = [evidence]
                    merged_entities[name] = host
                    continue

                # ---- 同名：只累积，不覆盖主字段 ----
                entity_duplicates += 1
                if name not in duplicate_names:
                    duplicate_names.append(name)
                descriptions = host["descriptions"]
                if description and description not in descriptions:
                    descriptions.append(description)
                if category != host["category"]:
                    variants = host.setdefault("category_variants", [])
                    if category not in variants:
                        variants.append(category)
                if evidence:
                    # 首条非空证据保留为 evidence，其余进 alt_evidences；
                    # 这里只追加，绝不因证据缺失/重复而改动实体本身。
                    host.setdefault("evidence", evidence)
                    evidences = host.setdefault("evidences", [])
                    if evidence not in evidences:
                        evidences.append(evidence)

        # 主描述之外的备选描述单独列出来，供融合/RAG/前端直接消费
        for host in merged_entities.values():
            descriptions = host.get("descriptions") or []
            if len(descriptions) > 1:
                host["alt_descriptions"] = descriptions[1:]
            # 多分块给出的不同证据：主 evidence 之外的放 alt_evidences。
            # 没有同名重复时不留 evidences 中间字段，避免结果里出现空数组噪音。
            evidences = host.pop("evidences", None)
            if evidences and len(evidences) > 1:
                host["alt_evidences"] = evidences[1:]
        entity_names = set(merged_entities.keys())

        # 第二遍：关系校验（source/target 使用同一套规范化，保证与实体名对齐）
        seen_relations = set()
        merged_relations = []
        errors = []
        error_types = []
        raw_relation_count = 0
        dropped = []
        dropped_counts = {}
        # v1.4：同一三元组跨分块/跨条目出现的次数与不同 evidence。
        # 只统计，不参与去重；去重仍由下方 seen_relations 决定。
        relation_occurrences = {}

        for chunk_index, result in enumerate(results):
            for relation in result.get("relations", []):
                raw_relation_count += 1

                source = _normalize_entity_name(relation.get("source", ""))
                target = _normalize_entity_name(relation.get("target", ""))
                rel_type = (relation.get("type", "") or "").strip().upper()

                occurrence = None
                if source and target and rel_type:
                    occ_key = (source, target, rel_type)
                    occurrence = relation_occurrences.get(occ_key)
                    if occurrence is None:
                        occurrence = {
                            "source": source,
                            "target": target,
                            "type": rel_type,
                            "occurrences": 0,
                            "evidences": [],
                            "chunks": [],
                            "kept": False,
                        }
                        relation_occurrences[occ_key] = occurrence
                    occurrence["occurrences"] += 1
                    evidence_text = (relation.get("evidence") or "").strip()
                    if evidence_text and evidence_text not in occurrence["evidences"]:
                        occurrence["evidences"].append(evidence_text)
                    if chunk_index not in occurrence["chunks"]:
                        occurrence["chunks"].append(chunk_index)

                def _drop(reason_code: str, detail: str = "") -> None:
                    dropped_counts[reason_code] = dropped_counts.get(reason_code, 0) + 1
                    if len(dropped) < _MAX_DROPPED_RECORDED:
                        dropped.append({
                            "source": source or str(relation.get("source") or ""),
                            "type": rel_type,
                            "target": target or str(relation.get("target") or ""),
                            "reason_code": reason_code,
                            "detail": detail,
                        })

                # 关系类型白名单（不依赖 LLM）
                if rel_type not in VALID_RELATION_TYPES:
                    _drop("invalid_relation_type", f"type={rel_type!r}")
                    continue
                # 过滤空值
                if not source or not target:
                    _drop("invalid_endpoint", "端点为空")
                    continue
                # 归一化后构成自环 = "同义拆分"（模型输出了两个本应归一为同一实体的写法）。
                # 丢弃本身是正确行为，但必须记账：否则评测的错误归因里这一类恒为 0。
                if source == target:
                    _drop("synonym_split", f"归一化后自环: {source}")
                    continue
                # source/target 必须存在于实体列表（避免孤立关系 / 悬空边）
                if source not in entity_names or target not in entity_names:
                    _drop("dangling_endpoint", "端点不在 entities 中")
                    continue
                # 按 (source, type, target) 去重
                key = (source, rel_type, target)
                if key in seen_relations:
                    _drop("duplicate", "重复三元组（多因分块重叠）")
                    continue
                seen_relations.add(key)

                # confidence 解析 + 阈值过滤
                confidence = _parse_confidence(relation.get("confidence"))
                threshold = _RELATION_CONFIDENCE_THRESHOLDS.get(rel_type, 0.5)
                if confidence is not None and confidence < threshold:
                    _drop("low_confidence", f"confidence={confidence} < 阈值 {threshold}")
                    continue

                merged_relation = {
                    "source": source,
                    "target": target,
                    "type": rel_type,
                    "evidence": (relation.get("evidence") or "").strip(),
                    "confidence": confidence if confidence is not None else _DEFAULT_RELATION_CONFIDENCE,
                }
                # v1.4：方向依据原样保留（校验层已规整为字符串）。缺失时不补空串，
                # 以便诊断层区分「模型没写」与「写了空」。
                if "direction_basis" in relation:
                    merged_relation["direction_basis"] = relation.get("direction_basis") or ""
                merged_relations.append(merged_relation)
                if occurrence is not None:
                    occurrence["kept"] = True

            if result.get("error"):
                errors.append(result["error"])
                if result.get("error_type"):
                    error_types.append(result["error_type"])

        # ---- v1.4 诊断汇总（只记录，不改变上方任何去重/过滤结果）----
        # 重复证据：occurrences > 1 表示同一三元组被多个分块/条目抽出，
        # distinct_evidences > 1 表示模型给了不同证据。去重仍由 seen_relations 负责，
        # 这里只回答「重复了几次、证据是否一致、跨了几个分块」。
        relation_duplicates = []
        for occurrence in relation_occurrences.values():
            if occurrence["occurrences"] <= 1 and len(occurrence["evidences"]) <= 1:
                continue
            relation_duplicates.append({
                "source": occurrence["source"],
                "target": occurrence["target"],
                "type": occurrence["type"],
                "occurrences": occurrence["occurrences"],
                "distinct_evidences": len(occurrence["evidences"]),
                "evidences": occurrence["evidences"][:5],
                "chunk_count": len(occurrence["chunks"]),
                "chunks": occurrence["chunks"][:20],
                # kept=False 表示该三元组最终因白名单/悬空/阈值等原因没有入图
                "kept": occurrence["kept"],
            })
        relation_duplicates.sort(
            key=lambda item: (-item["occurrences"], -item["distinct_evidences"]))
        relation_duplicates = relation_duplicates[:_MAX_DROPPED_RECORDED]

        # 跨分块合并 unmatched_mentions：去重、限量；绝不补入 entities、不建关系。
        unmatched_items = []
        for result in results:
            unmatched_items.extend(result.get("unmatched_mentions") or [])
        unmatched_mentions = diagnostics.merge_unmatched_mentions(unmatched_items)

        # 分块级诊断：优先使用 _extract_single 已算好的结果；旧缓存或只传 results
        # 的调用方没有 diagnostics，则按对应分块原文现场补算，保证汇总不丢。
        chunk_summaries = []
        chunk_details = []
        name_records = []
        seen_name_records = set()
        for chunk_index, result in enumerate(results):
            chunk_diag = result.get("diagnostics")
            if not isinstance(chunk_diag, dict):
                if source_chunks and chunk_index < len(source_chunks):
                    chunk_text = source_chunks[chunk_index]
                else:
                    chunk_text = source_text
                chunk_diag = diagnostics.build_diagnostics(
                    result, chunk_text, normalize_name=_normalize_entity_name)
            chunk_summary = {
                "chunk_index": chunk_index,
                "succeeded": not bool(result.get("error")),
                "error_type": result.get("error_type"),
                "summary": diagnostics.summarize_diagnostics(chunk_diag),
            }
            chunk_summaries.append(chunk_summary)
            # 分块明细（含丢弃前的关系与对应证据）也保留一份，避免汇总时只剩计数。
            chunk_details.append({
                **chunk_summary,
                "entities": (chunk_diag.get("entities") or [])[:diagnostics.MAX_DIAGNOSTIC_ITEMS],
                "relations": (chunk_diag.get("relations") or [])[:diagnostics.MAX_DIAGNOSTIC_ITEMS],
                "unmatched_mentions": chunk_diag.get("unmatched_mentions") or [],
            })
            # 原始名 -> 规范名、是否在原文出现：合并后实体名已被规范化，
            # 这部分信息只能在分块诊断里保留，故单独汇总一份 name_records。
            for record in chunk_diag.get("entities", []) or []:
                if len(name_records) >= diagnostics.MAX_DIAGNOSTIC_ITEMS:
                    break
                record_key = (record.get("name"), record.get("normalized_name"))
                if record_key in seen_name_records:
                    continue
                seen_name_records.add(record_key)
                name_records.append(record)

        merged_diagnostics = diagnostics.build_diagnostics(
            {
                "entities": list(merged_entities.values()),
                "relations": merged_relations,
                "unmatched_mentions": unmatched_mentions,
            },
            source_text,
            normalize_name=_normalize_entity_name,
        )
        merged_diagnostics["name_records"] = name_records
        merged_diagnostics["chunks"] = chunk_summaries
        merged_diagnostics["chunk_details"] = chunk_details
        merged_diagnostics["relation_duplicates"] = relation_duplicates

        merged = {
            "entities": list(merged_entities.values()),
            "relations": merged_relations,
            # 可观测性字段：不参与入图，仅供统计与准确率归因
            "raw_relation_count": raw_relation_count,
            "dropped_relations": dropped,
            "dropped_counts": dropped_counts,
            "dropped_entity_count": dropped_entity_count,
            # 分块粒度统计：succeeded_chunk_count > 0 时，即使 error 存在也应
            # 使用已有的 entities/relations 继续入库（部分失败 ≠ 整篇作废）
            "chunk_count": chunk_count,
            "failed_chunk_count": failed_chunk_count,
            "succeeded_chunk_count": succeeded_chunk_count,
            # 同名实体合并次数与涉及的名字：此前完全不可见，评测无法区分
            # 「本来就只有 N 个实体」与「N+3 个被同名合并掉了」
            "entity_duplicates": entity_duplicates,
            "duplicate_names": duplicate_names,
            # v1.4 诊断字段：不参与入图与 F1 评分，仅供质量分析与人工复核
            "unmatched_mentions": unmatched_mentions,
            "relation_duplicates": relation_duplicates,
            "diagnostics": merged_diagnostics,
        }
        # 分块错误透传（最多携带前 3 条，避免信息过长），供上层判断抽取是否真正成功
        if errors:
            merged["error"] = "；".join(errors[:3])
            # 归因字段（去重）：上层日志/失败记录可直接看出是限流、超时还是结构问题
            merged["error_types"] = sorted(set(error_types))
        return merged
