"""First-page overview, drawn as scalable vector art."""
from html import escape
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from app.services.report_summary import overview

INK, GREEN, MID = "#153D38", "#226857", "#47635D"


def draw_cover(c, report):
    view = overview(report)
    tone = {"hold": "#A63C2A", "review": "#9C5514", "clear": GREEN}[view["tone"]]
    tint = {"hold": "#FCEAE4", "review": "#FFF3D9", "clear": "#E0F1E9"}[view["tone"]]
    c.saveState()
    def fill(color):
        c.setFillColor(HexColor(color))

    def text(x, y, value, size=11, color=INK, bold=False):
        fill(color)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, value)

    def line(x, y, x2, y2, color=INK, width=1):
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(width)
        c.line(x, y, x2, y2)

    def box(x, y, width, height, color, radius=10):
        fill(color)
        c.roundRect(x, y, width, height, radius, stroke=0, fill=1)

    def paragraph(x, top, value, width, size=11, color=INK, bold=False):
        p = Paragraph(escape(value), ParagraphStyle("cover", fontName="Helvetica-Bold" if bold else "Helvetica",
                      fontSize=size, leading=size*1.29, textColor=HexColor(color)))
        _, height = p.wrap(width, 700)
        p.drawOn(c, x, top-height)
        return top-height

    c.setLineCap(1)
    fill("#FCFBF7")
    c.rect(0, 0, *A4, stroke=0, fill=1)
    text(38, 800, "VendorGuard AI", 15, GREEN, True)
    text(390, 801, report.generated_at.strftime("%d %b %Y  /  %H:%M UTC"), 10, MID)
    line(38, 786, 557, 786, "#C9D9D1")
    text(38, 763, "SUPPLIER REVIEW", 9, MID, True)
    name = report.supplier_name
    size = 23
    while c.stringWidth(name, "Helvetica-Bold", size) > 513 and size > 13:
        size -= 1
    while c.stringWidth(name, "Helvetica-Bold", size) > 513:
        name = name[:-4] + "..."
    text(38, 731, name, size, INK, True)
    box(38, 581, 519, 132, tint, 15)
    text(56, 672, view["title"], 22, tone, True)
    paragraph(56, 656, view["reason"], 340, 12)
    # Two sheets, a magnifying lens and a status mark.
    c.saveState()
    c.translate(468, 644)
    fill("#FFFFFF")
    c.circle(0, 0, 54, fill=1, stroke=0)
    c.rotate(10)
    box(-37, -39, 62, 80, "#8AB9A7", 5)
    c.rotate(-10)
    box(-29, -35, 62, 82, INK, 5)
    box(-27, -33, 58, 78, "#FFFFFF", 4)
    for j, length in enumerate([36, 29, 32, 14, 12]):
        line(-17, 32-j*10, -17+length, 32-j*10, GREEN if not j else "#A2BDB1", 3)
    line(31, -24, 49, -42, INK, 9)
    fill(tint)
    c.setStrokeColor(HexColor(INK))
    c.setLineWidth(4)
    c.circle(16, -10, 21, fill=1, stroke=1)
    if view["tone"] == "clear":
        line(6, -10, 13, -17, GREEN, 4)
        line(13, -17, 26, -3, GREEN, 4)
    else:
        line(16, 0, 16, -12, tone, 4)
        fill(tone)
        c.circle(16, -20, 2, fill=1, stroke=0)
    c.restoreState()

    score = "Withheld" if report.risk_score is None else f"{report.risk_score:g} / 100"
    label = "PARTIAL TRUST SCORE" if report.assessment_state == "PROVISIONAL" else "TRUST SCORE"
    text(39, 552, label, 9, MID, True)
    text(39, 522, score, 21, INK, True)
    text(39, 502, f"{report.document_count} file" + ("s" if report.document_count != 1 else "") + " submitted", 10, MID)
    line(205, 504, 205, 559, "#CEDAD3")
    text(226, 552, "EVIDENCE COVERAGE", 9, MID, True)
    coverage = max(0, min(report.evidence_coverage, 100))
    text(226, 523, f"{coverage:g}%", 20, INK, True)
    box(302, 528, 254, 10, "#DFE8E2", 5)
    if coverage:
        box(302, 528, 2.54*coverage, 10, GREEN, min(coverage, 5))
    text(226, 502, "How much information the checks could use.", 10, MID)
    line(38, 482, 557, 482, "#C9D9D1")

    def section(y, title, items, ordered):
        text(38, y, title, 16, INK, True)
        y -= 16
        for n, value in enumerate(items):
            fill(GREEN if ordered else "#DFEEE6")
            c.circle(49, y-8, 9, fill=1, stroke=0)
            if ordered:
                text(46.2, y-11.5, str(n+1), 10, "#FFFFFF", True)
            else:
                fill(GREEN)
                c.circle(49, y-8, 3, fill=1, stroke=0)
            y = paragraph(68, y, value, 480, 11.5)-13
        return y
    bottom = section(452, "What we found", view["facts"], False)
    section(bottom-22, "What to do next", view["steps"], True)
    box(38, 61, 519, 55, "#E6EFE9", 9)
    paragraph(52, 105, "Read the score together with coverage. Missing areas are left out of the score. It cannot predict fraud or replace a human decision.", 486, 10.5)
    text(39, 35, "Evidence and source details follow", 9, MID)
    text(504, 35, "01   /   VG", 9, MID, True)
    c.restoreState()
