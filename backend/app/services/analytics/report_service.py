"""教师教学分析报告生成与导出（P1：教师教学分析报告生成与导出）。

内容完全复用学情分析的两份结果（`class_mastery` + `build_at_risk`），**不调用大模型**：
报告里的每个数字都能在「教学监测」页对应字段里找到，保证「导出的报告」与「页面看到的数据」
口径一致，且可复现。

支持四种格式，均不引入新依赖：
- `json`：结构化数据（前端预览）；
- `csv`：UTF-8-BOM，Excel 直接打开不乱码（分「概况 / 掌握度 / 预警」三段）；
- `html`：自包含可打印页面（浏览器「打印 → 另存为 PDF」）；
- `docx`：复用已有依赖 `python-docx` 生成 Word 文档。
"""
import csv
import html
import io
from datetime import datetime

from ...core.sql_database import sql_db
from .at_risk import LEVEL_LABELS, build_at_risk
from .class_mastery import class_mastery

REPORT_TITLE = "教师教学分析报告"
CSV_SECTIONS = ("班级概况", "知识点掌握度", "学习困难预警")


def _fmt(value, suffix: str = "") -> str:
    if value is None:
        return "—"
    return f"{value}{suffix}"


def _signal_text(signals) -> str:
    return "；".join(f"{s['label']}：{s['detail']}" for s in (signals or [])) or "—"


def build_teaching_report(course_id: int, now: datetime = None) -> dict:
    """汇总教学分析报告（课程名 + 班级概况 + 知识点掌握度 + 学习困难预警）。"""
    now = now or datetime.now()
    course = sql_db.get_course(course_id) or {}
    mastery = class_mastery(course_id, now=now)
    risk = build_at_risk(course_id, "all", now=now)
    return {
        "title": REPORT_TITLE,
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "course": {"course_id": course_id, "course_name": course.get("course_name") or f"课程 {course_id}"},
        "summary": {
            "student_count": mastery["student_count"],
            "total_knowledge": mastery["total_knowledge"],
            "avg_mastery": mastery["avg_mastery"],
            "weak_count": mastery["weak_count"],
            "no_data_count": mastery["no_data_count"],
            "risk": risk["summary"],
        },
        "distribution": mastery["distribution"],
        "weak_top": mastery["weak_top"],
        "mastery_items": mastery["items"],
        "risk_students": risk["students"],
        "thresholds": risk["thresholds"],
        "notes": [
            "掌握度 = 0.5×练习（14 天半衰期，已判分且未退回订正） + 0.5×自评；无证据显示「—」，不当作 0 分。",
            "学习进度按已掌握知识点 / 课程知识点总数计算；预警等级与触发原因见名单。",
            "本报告由系统按当前数据实时计算生成，未调用大模型，结果可复现。",
        ],
    }


def render_csv(report: dict) -> bytes:
    """CSV（UTF-8-BOM）：三段表（概况 / 掌握度 / 预警），Excel 可直接打开。"""
    buf = io.StringIO()
    writer = csv.writer(buf)
    course = report["course"]
    summary = report["summary"]
    writer.writerow([report["title"]])
    writer.writerow(["课程", course["course_name"], "生成时间", report["generated_at"]])
    writer.writerow([])

    writer.writerow([CSV_SECTIONS[0]])
    writer.writerow(["指标", "数值"])
    writer.writerow(["学生数", summary["student_count"]])
    writer.writerow(["知识点总数", summary["total_knowledge"]])
    writer.writerow(["平均掌握度", _fmt(summary["avg_mastery"])])
    writer.writerow(["薄弱知识点数", summary["weak_count"]])
    writer.writerow(["无数据知识点数", summary["no_data_count"]])
    writer.writerow(["预警-高风险", summary["risk"]["high"]])
    writer.writerow(["预警-中风险", summary["risk"]["medium"]])
    writer.writerow(["预警-正常", summary["risk"]["normal"]])
    writer.writerow([])

    writer.writerow([CSV_SECTIONS[1]])
    writer.writerow(["知识点", "类别", "已掌握", "学习中", "未学习", "练习正确率", "自评",
                     "掌握度", "分档", "证据人数"])
    for it in report["mastery_items"]:
        writer.writerow([
            it["name"], it["category"], it["mastered_count"], it["learning_count"],
            it["untouched_count"], _fmt(it["exercise_accuracy"], "%"),
            _fmt(it["self_mastery"]), _fmt(it["mastery"]), it["level"], it["evidence_count"],
        ])
    writer.writerow([])

    writer.writerow([CSV_SECTIONS[2]])
    writer.writerow(["学生", "风险等级", "风险分", "学习进度", "正确率", "已判分题数",
                     "最近活跃(天前)", "触发原因"])
    for s in report["risk_students"]:
        writer.writerow([
            s["student_name"], LEVEL_LABELS.get(s["risk_level"], s["risk_level"]), s["risk_score"],
            _fmt(s["progress"], "%"), _fmt(s["accuracy"], "%"), s["graded_count"],
            _fmt(s["last_active_days"]), _signal_text(s["signals"]),
        ])
    writer.writerow([])
    for note in report["notes"]:
        writer.writerow(["说明", note])
    return buf.getvalue().encode("utf-8-sig")


def render_html(report: dict) -> str:
    """自包含可打印 HTML（无外链资源；浏览器打印 → 另存为 PDF）。"""
    esc = html.escape
    course = report["course"]
    summary = report["summary"]

    def rows(values):
        return "".join(f"<td>{esc(str(v))}</td>" for v in values)

    mastery_rows = "".join(
        "<tr>" + rows([
            it["name"], it["category"], it["mastered_count"], it["learning_count"],
            it["untouched_count"], _fmt(it["exercise_accuracy"], "%"),
            _fmt(it["self_mastery"]), _fmt(it["mastery"]), it["level"], it["evidence_count"],
        ]) + "</tr>"
        for it in report["mastery_items"]
    )
    risk_rows = "".join(
        "<tr>" + rows([
            s["student_name"], LEVEL_LABELS.get(s["risk_level"], s["risk_level"]),
            s["risk_score"], _fmt(s["progress"], "%"), _fmt(s["accuracy"], "%"),
            s["graded_count"], _fmt(s["last_active_days"]), _signal_text(s["signals"]),
        ]) + "</tr>"
        for s in report["risk_students"]
    )
    notes = "".join(f"<li>{esc(n)}</li>" for n in report["notes"])
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>{esc(report['title'])} - {esc(course['course_name'])}</title>
<style>
body{{font-family:"Microsoft YaHei","PingFang SC",sans-serif;margin:32px;color:#303133;font-size:13px}}
h1{{font-size:20px;margin:0 0 4px}} h2{{font-size:15px;margin:22px 0 8px;border-left:4px solid #4f6ef7;padding-left:8px}}
.meta{{color:#909399;font-size:12px;margin-bottom:8px}}
.kpi{{display:flex;gap:12px;flex-wrap:wrap;margin:8px 0 4px}}
.kpi div{{border:1px solid #ebeef5;border-radius:8px;padding:8px 14px;min-width:110px}}
.kpi b{{display:block;font-size:18px;color:#4f6ef7}}
table{{border-collapse:collapse;width:100%;margin-top:6px}}
th,td{{border:1px solid #dcdfe6;padding:5px 8px;text-align:left;vertical-align:top}}
th{{background:#f5f7fa}} li{{margin:2px 0}} .notes{{color:#606266;font-size:12px}}
@media print{{body{{margin:12mm}} h2{{page-break-after:avoid}}}}
</style></head><body>
<h1>{esc(report['title'])}</h1>
<div class="meta">课程：{esc(course['course_name'])} ｜ 生成时间：{esc(report['generated_at'])}</div>
<h2>班级概况</h2>
<div class="kpi">
  <div><b>{summary['student_count']}</b>学生数</div>
  <div><b>{summary['total_knowledge']}</b>知识点总数</div>
  <div><b>{esc(_fmt(summary['avg_mastery']))}</b>平均掌握度</div>
  <div><b>{summary['weak_count']}</b>薄弱知识点</div>
  <div><b>{summary['no_data_count']}</b>无数据知识点</div>
  <div><b>{summary['risk']['high']}</b>高风险学生</div>
  <div><b>{summary['risk']['medium']}</b>中风险学生</div>
  <div><b>{summary['risk']['normal']}</b>正常学生</div>
</div>
<h2>知识点掌握度</h2>
<table><thead><tr><th>知识点</th><th>类别</th><th>已掌握</th><th>学习中</th><th>未学习</th>
<th>练习正确率</th><th>自评</th><th>掌握度</th><th>分档</th><th>证据人数</th></tr></thead>
<tbody>{mastery_rows or '<tr><td colspan="10">暂无知识点</td></tr>'}</tbody></table>
<h2>学习困难预警</h2>
<table><thead><tr><th>学生</th><th>风险等级</th><th>风险分</th><th>学习进度</th><th>正确率</th>
<th>已判分题数</th><th>最近活跃(天前)</th><th>触发原因</th></tr></thead>
<tbody>{risk_rows or '<tr><td colspan="8">暂无学生</td></tr>'}</tbody></table>
<h2>口径说明</h2><ul class="notes">{notes}</ul>
</body></html>"""


def render_docx(report: dict) -> bytes:
    """生成 Word 文档（python-docx，已在依赖清单中；未安装时给出可操作提示）。"""
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover - 依赖缺失时的明确提示
        raise RuntimeError("未安装 python-docx，无法导出 DOCX（可改用 CSV 或 HTML 导出）") from exc

    doc = Document()
    course = report["course"]
    summary = report["summary"]
    doc.add_heading(report["title"], level=1)
    doc.add_paragraph(f"课程：{course['course_name']}    生成时间：{report['generated_at']}")

    doc.add_heading("一、班级概况", level=2)
    overview = [
        ("学生数", summary["student_count"]),
        ("知识点总数", summary["total_knowledge"]),
        ("平均掌握度", _fmt(summary["avg_mastery"])),
        ("薄弱知识点数", summary["weak_count"]),
        ("无数据知识点数", summary["no_data_count"]),
        ("高风险 / 中风险 / 正常学生",
         f"{summary['risk']['high']} / {summary['risk']['medium']} / {summary['risk']['normal']}"),
    ]
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "指标", "数值"
    for label, value in overview:
        row = table.add_row().cells
        row[0].text, row[1].text = str(label), str(value)

    doc.add_heading("二、知识点掌握度", level=2)
    headers = ["知识点", "类别", "已掌握/学习中/未学习", "练习正确率", "自评", "掌握度", "分档"]
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for idx, name in enumerate(headers):
        table.rows[0].cells[idx].text = name
    for it in report["mastery_items"]:
        row = table.add_row().cells
        values = [
            it["name"], it["category"],
            f"{it['mastered_count']} / {it['learning_count']} / {it['untouched_count']}",
            _fmt(it["exercise_accuracy"], "%"), _fmt(it["self_mastery"]),
            _fmt(it["mastery"]), it["level"],
        ]
        for idx, value in enumerate(values):
            row[idx].text = str(value)
    if not report["mastery_items"]:
        doc.add_paragraph("暂无知识点。")

    doc.add_heading("三、学习困难预警", level=2)
    headers = ["学生", "风险等级", "风险分", "学习进度", "正确率", "触发原因"]
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    for idx, name in enumerate(headers):
        table.rows[0].cells[idx].text = name
    for s in report["risk_students"]:
        row = table.add_row().cells
        values = [
            s["student_name"], LEVEL_LABELS.get(s["risk_level"], s["risk_level"]),
            s["risk_score"], _fmt(s["progress"], "%"), _fmt(s["accuracy"], "%"),
            _signal_text(s["signals"]),
        ]
        for idx, value in enumerate(values):
            row[idx].text = str(value)
    if not report["risk_students"]:
        doc.add_paragraph("暂无学生。")

    doc.add_heading("四、口径说明", level=2)
    for note in report["notes"]:
        doc.add_paragraph(note, style="List Bullet")

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
