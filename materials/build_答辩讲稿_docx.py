"""把 3 分钟答辩讲稿（第 4、5 章与结尾）导出为可直接打印的 Word 文档。

输入：materials/决赛答辩讲稿_第4-5章与结尾_3分钟.md 的内容（此处内联，避免依赖解析）
输出：materials/决赛答辩讲稿_第4-5章与结尾_3分钟.docx
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

OUT = Path("materials/决赛答辩讲稿_第4-5章与结尾_3分钟.docx")

FONT_CN = "微软雅黑"
FONT_EN = "Segoe UI"
INK = RGBColor(0x1F, 0x29, 0x37)
MUTED = RGBColor(0x6B, 0x72, 0x80)
ACCENT = RGBColor(0x1D, 0x4E, 0xD7)
RULE = "D9DDE3"
HEAD_FILL = "EEF2FF"


def set_run_font(run, size=11, bold=False, color=INK, cn=FONT_CN, en=FONT_EN):
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = en
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), en)
    rfonts.set(qn("w:hAnsi"), en)
    rfonts.set(qn("w:eastAsia"), cn)


def add_rich(paragraph, text, size=11, color=INK, cn=FONT_CN, bold_lead=None):
    """支持 **加粗** 标记的行内排版。"""
    if bold_lead:
        set_run_font(paragraph.add_run(bold_lead), size=size, bold=True, color=color, cn=cn)
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not chunk:
            continue
        set_run_font(paragraph.add_run(chunk), size=size, bold=(i % 2 == 1), color=color, cn=cn)


def para(doc, text="", size=11, color=INK, space_before=0, space_after=4,
         line=1.5, indent=None, first_line=None, align=None, bold_lead=None, cn=FONT_CN):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    pf.line_spacing = line
    if indent is not None:
        pf.left_indent = Cm(indent)
    if first_line is not None:
        pf.first_line_indent = Cm(first_line)
    if align is not None:
        p.alignment = align
    if text:
        add_rich(p, text, size=size, color=color, cn=cn, bold_lead=bold_lead)
    return p


def hair_rule(doc, color=RULE, space_before=2, space_after=8):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    ppr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    ppr.append(borders)
    return p


def shade(cell, hex_fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tcpr.append(shd)


def cell_text(cell, text, size=9.5, bold=False, color=INK, align=WD_ALIGN_PARAGRAPH.LEFT):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(2)
    pf.space_after = Pt(2)
    pf.line_spacing = 1.1
    set_run_font(p.add_run(text), size=size, bold=bold, color=color)


def page_number_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    set_run_font(p.add_run("第 "), size=8.5, color=MUTED)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "17")
    rpr.append(sz)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    p._p.append(fld)
    set_run_font(p.add_run(" 页"), size=8.5, color=MUTED)


doc = Document()

# ---------- 页面与正文样式 ----------
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(2.2)
sec.bottom_margin = Cm(2.0)
sec.left_margin = Cm(2.4)
sec.right_margin = Cm(2.4)

normal = doc.styles["Normal"]
normal.font.name = FONT_EN
normal.font.size = Pt(11)
normal.font.color.rgb = INK
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
normal.paragraph_format.line_spacing = 1.5

page_number_footer(sec)

# ---------- 封面区（不单独分页，便于控制 2 页内） ----------
para(doc, "A10 服务外包大赛 · 决赛答辩", size=9, color=MUTED, space_after=2, line=1.2)
para(doc, "决赛答辩讲稿：第 4、5 章与结尾", size=20, color=INK, space_before=2, space_after=2, line=1.2)
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(6)
set_run_font(p.add_run("配套 PPT（37 页版）第 25–34 页"), size=9.5, color=MUTED)
set_run_font(p.add_run("　｜　正文 611 字　｜　约 2 分 59 秒"), size=9.5, color=MUTED)

hair_rule(doc)

KICKER = "讲稿要点"
para(doc, "不念表格，只念数字和结论；每页只讲一句核心判断；提到局限时语气平稳，不解释过度。",
     size=10, color=MUTED, space_after=8, indent=0.0)

# ---------- 时间分配 ----------
para(doc, "时间分配", size=12.5, color=INK, space_before=4, space_after=6, line=1.2)

rows = [
    ("25", "04 成果展示 · 章节页", "0:00–0:07", "7 s"),
    ("26", "赛题考核指标（七项对照）", "0:07–0:55", "48 s"),
    ("27", "核心价值：一次构建，贯穿教—学—练—评", "0:55–1:29", "34 s"),
    ("28", "应用前景与部署成本", "1:29–1:49", "20 s"),
    ("29", "使用边界与演进路径", "1:49–2:02", "13 s"),
    ("30", "05 团队协作 · 章节页", "2:02–2:04", "2 s"),
    ("31", "团队分工：5 人全链路", "2:04–2:14", "10 s"),
    ("32", "协作机制：会议、代码、文档", "2:14–2:25", "11 s"),
    ("33", "八周推进：四个阶段", "2:25–2:37", "12 s"),
    ("34", "结尾：四个数字 + 致谢", "2:37–2:59", "22 s"),
]
table = doc.add_table(rows=1, cols=4)
table.style = "Table Grid"
table.alignment = WD_TABLE_ALIGNMENT.LEFT
table.autofit = False
widths = [Cm(1.5), Cm(9.3), Cm(3.4), Cm(2.0)]
for i, w in enumerate(widths):
    table.columns[i].width = w

heads = ["页码", "内容", "起止", "时长"]
for i, h in enumerate(heads):
    c = table.rows[0].cells[i]
    c.width = widths[i]
    cell_text(c, h, size=9, bold=True, color=INK,
              align=WD_ALIGN_PARAGRAPH.CENTER if i != 1 else WD_ALIGN_PARAGRAPH.LEFT)
    shade(c, HEAD_FILL)

for idx, (pg, label, span, dur) in enumerate(rows):
    cells = table.add_row().cells
    for i, val in enumerate([pg, label, span, dur]):
        cells[i].width = widths[i]
        cell_text(cells[i], val, size=9.5, color=INK,
                  align=WD_ALIGN_PARAGRAPH.CENTER if i != 1 else WD_ALIGN_PARAGRAPH.LEFT)
    if idx == 9:
        for c in cells:
            shade(c, "F7F8FA")

para(doc, "语速若降到 210 字/分钟，全程约 3 分 12 秒，按文末「超时删句」处理。",
     size=9, color=MUTED, space_before=6, space_after=10, line=1.3)

# ---------- 逐字稿 ----------
para(doc, "逐字稿", size=12.5, color=INK, space_before=8, space_after=2, line=1.2)
hair_rule(doc, space_before=0, space_after=6)

SCRIPT = [
    ("第 25 页 · 04 成果展示", "0:00–0:07", [
        ("前三部分讲的是我们做了什么、怎么做到的。", "beat"),
        ("这一部分，只讲结果。", "beat"),
    ]),
    ("第 26 页 · 赛题考核指标", "0:07–0:55", [
        ("七项考核指标，我们逐项实测。", "beat"),
        ("抽取准确率：四章金标准上的关系 F1 均值 **0.8920**，验收线是 0.70。", "item"),
        ("规模：单章知识点 38 到 62 个，要求是 20 个。", "item"),
        ("关系：前置、包含、相关、应用，四类全覆盖，要求三类。", "item"),
        ("速度：一到三万字一章，解析加抽取 **6.7 到 10.8 秒**，要求 60 秒。", "item"),
        ("问答：课内 20 题全对，课外问题全部正确拒答。", "item"),
        ("工程：两门以上课程隔离验证通过，普通笔记本、不用 GPU 就能跑。", "item"),
        ("七项全部过线。唯一还在补的是赛题口径的人工抽样复测。", "beat"),
    ]),
    ("第 27 页 · 核心价值", "0:55–1:29", [
        ("数字背后，是我们真正想解决的问题：**一次构建，贯穿教、学、练、评**。", "beat"),
        ("教师上传、校验、出题、批改，四步产出一份课程知识资产；学生看图、提问、走路径、做练习，四步沉淀掌握度和错题。", "beat"),
        ("而且它是活的：教师改一个节点，向量同步重建；学生做一道题，推荐信号立刻变化。", "beat"),
        ("图谱不是建完就结束的展示品，而是能反复使用的课程底座。", "beat"),
    ]),
    ("第 28 页 · 应用前景与部署成本", "1:29–1:49", [
        ("这条链路可以直接平移：高校课程、在线教育平台、企业内训、职业资格培训。", "beat"),
        ("成本上也做得起：一门课构建大约 **0.165 元**，模型走标准兼容接口，下一步换成学校自己的本地私有模型。", "beat"),
    ]),
    ("第 29 页 · 使用边界与演进路径", "1:49–2:02", [
        ("边界我们也写清楚了。接下来三个方向：沉淀跨学科本体模板，把前置关系纳入专项评测，再接入辅助批改和课堂应用。", "beat"),
    ]),
    ("第 30 页 · 05 团队协作", "2:02–2:04", [
        ("第五部分，团队协作。", "beat"),
    ]),
    ("第 31 页 · 团队分工", "2:04–2:14", [
        ("五个人覆盖全链路：项目统筹、后端、前端、系统测试、文档数据。一人一段，接口对齐，责任到人。", "beat"),
    ]),
    ("第 32 页 · 协作机制", "2:14–2:25", [
        ("机制上是三线同步：线下会议解决架构和联调，GitHub 管代码提交与合并，文档管阶段计划与交付，最后统一归档。", "beat"),
    ]),
    ("第 33 页 · 八周推进", "2:25–2:37", [
        ("八周四个阶段：需求与架构、核心开发、测试与优化、成果交付。每个阶段都有可检查的交付物，不是一张甘特图。", "beat"),
    ]),
    ("第 34 页 · 结尾", "2:37–2:59", [
        ("最后，用四个数字收尾：", "beat"),
        ("关系 F1 **0.8920**，解析加抽取**约 11 秒**，课内问答 **20 题全对**，推荐召回 **0.9867**。", "closing"),
        ("我们要做的，是让每一份课程资料，都长出可以导航的知识图谱。", "closing"),
        ("谢谢各位评委。", "closing"),
    ]),
]

for title, span, lines in SCRIPT:
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(11)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.2
    pf.keep_with_next = True
    set_run_font(p.add_run(title), size=12, bold=True, color=ACCENT)
    set_run_font(p.add_run("　" + span), size=9, color=MUTED)

    for text, kind in lines:
        if kind == "item":
            p = para(doc, text, size=11.5, space_after=3, line=1.5,
                     indent=0.6, first_line=-0.0)
        elif kind == "closing":
            p = para(doc, text, size=12.5, space_after=6, line=1.55)
        else:
            p = para(doc, text, size=12, space_after=7, line=1.55)

# ---------- 数字速查（放在讲稿末尾，占满第 3 页余白） ----------
para(doc, "数字速查（卡壳时扫一眼）", size=12, color=INK, space_before=14, space_after=4, line=1.2)

facts = [
    ("0.8920", "四章金标准关系 F1 均值，验收线 0.70"),
    ("38–62 个", "单章知识点数，要求 ≥ 20 个"),
    ("4 类", "前置 / 包含 / 相关 / 应用，要求 ≥ 3 类"),
    ("6.7–10.8 秒", "一章解析 + 抽取，要求 ≤ 60 秒"),
    ("20/20", "课内问答正确；课外全部正确拒答"),
    ("0.165 元", "单门课构建成本"),
    ("0.9867", "推荐召回 Recall@K，安全线 0.95"),
]
t2 = doc.add_table(rows=1, cols=2)
t2.style = "Table Grid"
t2.autofit = False
w2 = [Cm(4.2), Cm(11.4)]
for i, w in enumerate(w2):
    t2.columns[i].width = w
for i, h in enumerate(["数字", "含义与口径"]):
    c = t2.rows[0].cells[i]
    c.width = w2[i]
    cell_text(c, h, size=9, bold=True,
              align=WD_ALIGN_PARAGRAPH.CENTER if i == 0 else WD_ALIGN_PARAGRAPH.LEFT)
    shade(c, HEAD_FILL)
for num, desc in facts:
    cells = t2.add_row().cells
    cells[0].width = w2[0]
    cells[1].width = w2[1]
    cell_text(cells[0], num, size=9, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    cell_text(cells[1], desc, size=9)

# ---------- 现场调整 ----------
doc.add_page_break()
para(doc, "现场调整", size=13, color=INK, space_before=0, space_after=2, line=1.2)
hair_rule(doc, space_before=0, space_after=8)

para(doc, "超时 15 秒以上，按顺序删这三句", size=11.5, space_after=4, line=1.3)
for i, t in enumerate([
    "第 26 页「工程：两门以上课程隔离验证通过……」（评委看表格即可）",
    "第 27 页「而且它是活的……推荐信号立刻变化」",
    "第 33 页「不是一张甘特图」",
], 1):
    para(doc, t, size=10.5, space_after=2, line=1.4, indent=0.6, first_line=-0.6,
         bold_lead=f"{i}. ", cn=FONT_CN)

para(doc, "时间还宽裕，按顺序加这三句", size=11.5, space_before=12, space_after=4, line=1.3)
adds = [
    ("第 26 页末尾", "这也是我们对「可验证」的理解——每个结论背后都有可复现的评测脚本。"),
    ("第 28 页", "按一所学校五十门课算，构建成本不到十块钱。"),
    ("第 34 页", "从 8 月 21 日立项到今天，我们交出的不是一份演示，而是一个能接着做的系统。"),
]
for t, s in adds:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.first_line_indent = Cm(-0.6)
    set_run_font(p.add_run("· "), size=10.5, color=MUTED)
    set_run_font(p.add_run(t + "："), size=10.5, bold=True)
    set_run_font(p.add_run("「" + s + "」"), size=10.5)

para(doc, "讲台提示", size=11.5, space_before=14, space_after=4, line=1.3)
tips = [
    "后面第 35–37 页是提问备用页（向量检索、工程质量、评测口径），只在被问到对应问题时翻，不要主动讲。",
    "念数字时看评委而不是看屏幕；翻到第 26 页先停 1 秒，让评委看完表格再开口。",
    "结尾不要加「我的汇报完毕」之类的套话，说完「谢谢各位评委」就停住，等主持人接。",
    "注意：PPT 第 13 页写的是「课内 20 + 课外 10」共 30 题，第 26 页写的是 21 题（课外 1 题），两处题量口径不一致。本稿刻意只说「课内 20 题全对、课外问题全部正确拒答」，不报课外题数，两种算法下都成立；建议答辩前把两页数字统一，被追问时才不会自相矛盾。",
]
for t in tips:
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.4
    p.paragraph_format.first_line_indent = Cm(-0.6)
    set_run_font(p.add_run("· "), size=10.5, color=MUTED)
    if t.startswith("注意"):
        set_run_font(p.add_run(t), size=10, color=RGBColor(0xB4, 0x53, 0x09))
    else:
        set_run_font(p.add_run(t), size=10.5)

para(doc, "配套文件：决赛答辩讲稿_第4-5章与结尾_3分钟.md（同内容的可编辑版本）",
     size=8.5, color=MUTED, space_before=16, line=1.3)

doc.core_properties.title = "决赛答辩讲稿：第 4、5 章与结尾（3 分钟）"
doc.core_properties.author = "A10 参赛队"

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print("saved", OUT.resolve(), OUT.stat().st_size, "bytes")
