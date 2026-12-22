"""تقارير CSV و PDF."""
import os
import pandas as pd
from fpdf import FPDF
from i18n import CATEGORIES, PRIORITIES, SENTIMENTS, lang, name, t

FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "DejaVuSans.ttf")


def safe_cell(v):
    """يمنع Excel من تنفيذ نص المكالمة كمعادلة."""
    return "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")) else v


def to_csv(rows):
    return pd.DataFrame(rows).map(safe_cell).to_csv(index=False).encode("utf-8-sig")


def _writer():
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("dejavu", "", FONT)
    pdf.set_text_shaping(True)
    rtl = lang() == "ar"

    def line(text, size=11, color=(13, 39, 68)):
        pdf.set_font("dejavu", size=size)
        pdf.set_text_color(*color)
        pdf.multi_cell(0, size * .6, str(text), align="R" if rtl else "L", new_x="LMARGIN", new_y="NEXT")

    return pdf, line


def to_pdf(insights, report):
    pdf, line = _writer()
    blue = (22, 114, 232)
    line(t("تقرير تجربة العملاء", "Customer Experience Report"), 18, blue)
    line(t("عدد المكالمات", "Analyzed calls") + f": {insights['total']}")
    for k, v in insights["sentiments"].items():
        line(f"{name(SENTIMENTS, k)}: {v}")
    line(t("أبرز المشاكل", "Top problems"), 14, blue)
    for p in insights["problems"][:6]:
        line(f"{p['title_' + lang()]} ({name(CATEGORIES, p['category'])}) - "
             f"{t('مكالمات', 'calls')}: {p['calls']} - {name(PRIORITIES, p['priority'])}")
    if report:
        line(t("ملخص الإدارة", "Management summary"), 14, blue)
        line(report["summary_" + lang()])
        line(t("التوصيات", "Recommendations"), 14, blue)
        for r in report["recommendations"]:
            line(f"[{name(PRIORITIES, r['priority'])}] {r['problem_' + lang()]}", 12)
            line(t("للموظف: ", "Employee: ") + r["action_employee_" + lang()])
            line(t("للإدارة: ", "Management: ") + r["action_management_" + lang()])
            line(t("الأثر المتوقع: ", "Expected impact: ") + r["impact_" + lang()])
    return bytes(pdf.output())


def call_pdf(call):
    from agents.qa import ITEMS, OUTCOMES
    pdf, line = _writer()
    a, blue, l = call["analysis"], (22, 114, 232), lang()
    line(t("تقرير جودة المكالمة", "Call Quality Report") + f" #{call['id']}", 17, blue)
    line(f"{call['call_date']}  |  {call['username']}")
    if a.get("qa_score") is not None:
        line(t("تقييم الجودة", "QA score") + f": {a['qa_score']}%")
    line(t("مشاعر العميل", "Customer sentiment") + f": {name(SENTIMENTS, a['sentiment'])}")
    if a.get("outcome"):
        line(t("النتيجة", "Outcome") + f": {name(OUTCOMES, a['outcome'])}")
    line(t("ملخص المكالمة", "Call summary"), 13, blue)
    line(a["summary_" + l])
    if a.get("qa"):
        line(t("بطاقة الجودة", "QA scorecard"), 13, blue)
        status = {"completed": ("مكتمل", "Completed"), "partial": ("جزئي", "Partial"),
                  "incomplete": ("غير مكتمل", "Incomplete"), "na": ("لا ينطبق", "N/A")}
        for k, v in a["qa"].items():
            line(f"{name(ITEMS, k)}: {name(status, v['status'])}")
        line(t("ملاحظات", "Feedback"), 13, blue)
        for f in a["feedback"]:
            line("- " + f[l])
    if a.get("segments"):
        line(t("النص", "Transcript"), 13, blue)
        for seg in a["segments"]:
            who = t("الموظف", "Agent") if seg["speaker"] == "agent" else t("العميل", "Customer")
            line(f"{who}: {seg['text']}", 10)
    return bytes(pdf.output())
