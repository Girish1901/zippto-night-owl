"""Build the submission PDF from the checked local outputs.

Run after python run_analysis.py with: python report/build_report.py
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "report" / "Zippto_Night_Owl_Report.pdf"
INK = colors.HexColor("#191919")
MUTED = colors.HexColor("#666666")
BLUE = colors.HexColor("#257de0")
PALE = colors.HexColor("#eef4fb")


def register_fonts() -> tuple[str, str]:
    regular = Path(r"C:\Windows\Fonts\arial.ttf")
    bold = Path(r"C:\Windows\Fonts\arialbd.ttf")
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("ProjectSans", str(regular)))
        pdfmetrics.registerFont(TTFont("ProjectSans-Bold", str(bold)))
        return "ProjectSans", "ProjectSans-Bold"
    return "Helvetica", "Helvetica-Bold"


FONT, FONT_BOLD = register_fonts()
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="ProjectTitle", fontName=FONT_BOLD, fontSize=17, leading=20,
    textColor=INK, spaceAfter=8, alignment=TA_LEFT,
))
styles.add(ParagraphStyle(
    name="ProjectH1", fontName=FONT_BOLD, fontSize=14, leading=17,
    textColor=INK, spaceBefore=1, spaceAfter=7,
))
styles.add(ParagraphStyle(
    name="ProjectH2", fontName=FONT_BOLD, fontSize=10.5, leading=13,
    textColor=BLUE, spaceBefore=7, spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="ProjectBody", fontName=FONT, fontSize=8.4, leading=10.6,
    textColor=INK, spaceAfter=4,
))
styles.add(ParagraphStyle(
    name="ProjectSmall", fontName=FONT, fontSize=7.2, leading=8.5,
    textColor=INK,
))
styles.add(ParagraphStyle(
    name="ProjectSmallBold", fontName=FONT_BOLD, fontSize=7.2, leading=8.5,
    textColor=INK,
))
styles.add(ParagraphStyle(
    name="ProjectTableHead", fontName=FONT_BOLD, fontSize=7.4, leading=8.6,
    textColor=colors.white,
))
styles.add(ParagraphStyle(
    name="ProjectSubtitle", fontName=FONT, fontSize=8.8, leading=11,
    textColor=MUTED, spaceAfter=8,
))


def markup(text: str) -> str:
    text = html.escape(str(text), quote=False).replace(chr(96), "")
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    return text


def paragraph(text: str, style="ProjectBody") -> Paragraph:
    return Paragraph(markup(text), styles[style])


def table_from_markdown(lines: list[str], widths=None) -> Table:
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(re.fullmatch(r":?-{2,}:?", c.replace(" ", "")) for c in cells):
            continue
        if rows:
            rows.append([Paragraph(markup(cell), styles["ProjectSmall"]) for cell in cells])
        else:
            rows.append([Paragraph(markup(cell), styles["ProjectTableHead"]) for cell in cells])
    if widths is None and rows:
        cols = len(rows[0])
        widths = {5: [110, 70, 70, 210, 50], 4: [40, 110, 110, 250], 3: [120, 100, 290]}.get(cols)
    table = Table(rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d8d8d8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def add_markdown(story, path: Path, table_widths=None):
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i].strip())
                i += 1
            story.append(table_from_markdown(block, table_widths))
            story.append(Spacer(1, 5))
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line[level:].strip()
            story.append(paragraph(title, "ProjectTitle" if level == 1 else "ProjectH2"))
            i += 1
            continue
        if line.startswith("- "):
            story.append(paragraph("• " + line[2:], "ProjectBody"))
            i += 1
            continue
        block = [line]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if not nxt or nxt.startswith("#") or nxt.startswith("|") or nxt.startswith("- "):
                break
            block.append(nxt)
            i += 1
        story.append(paragraph(" ".join(block)))
    return story


def add_unit_economics(story, results: dict):
    a = results["answers"]
    story.append(paragraph("Unit economics", "ProjectTitle"))
    story.append(paragraph(
        f"Net revenue = 22% × (GMV − discount) + delivery fee. Rider and packaging costs are deducted per order; "
        f"₹2,060,800 of night store cost is charged across all {a['store_nights']} store-nights, including empty nights.",
        "ProjectBody",
    ))
    story.append(paragraph(
        f"Night contribution: {cash(a['q6_night'])} per order after store cost "
        f"(before store cost {cash(a['q6_before_store'] / a['q3_night'])}); "
        f"day contribution: {cash(a['q6_day'])} per order.",
        "ProjectBody",
    ))
    df = pd.read_csv(ROOT / "analysis" / "unit_economics_by_city_hour.csv")
    rows = [[
        Paragraph("City", styles["ProjectTableHead"]),
        Paragraph("IST hour band", styles["ProjectTableHead"]),
        Paragraph("Orders", styles["ProjectTableHead"]),
        Paragraph("Before store", styles["ProjectTableHead"]),
        Paragraph("Store / order", styles["ProjectTableHead"]),
        Paragraph("Contribution / order", styles["ProjectTableHead"]),
    ]]
    for r in df.itertuples(index=False):
        rows.append([
            Paragraph(markup(r.city), styles["ProjectSmall"]),
            Paragraph(markup(r.hour_band), styles["ProjectSmall"]),
            Paragraph(f"{int(r.orders):,}", styles["ProjectSmall"]),
            Paragraph(cash(r.margin_before_store), styles["ProjectSmall"]),
            Paragraph(cash(r.store_cost_per_order), styles["ProjectSmall"]),
            Paragraph(cash(r.contribution_margin_per_order), styles["ProjectSmall"]),
        ])
    table = Table(rows, colWidths=[70, 100, 50, 82, 82, 104], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#d8d8d8")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(table)
    story.append(Spacer(1, 8))
    story.append(paragraph(
        "The local pipeline separates 04:00–06:00 from the morning band. No orders fell in that early band in this dataset.",
        "ProjectBody",
    ))


def cash(value: float) -> str:
    return f"₹{value:,.2f}"


def on_page(canvas, doc):
    canvas.saveState()
    canvas.setFont(FONT, 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(15 * mm, 9 * mm, "Zippto Night Owl · local analysis of supplied v1.1 data")
    canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
    canvas.restoreState()


def main():
    results = json.loads((ROOT / "analysis" / "results.json").read_text(encoding="utf-8"))
    story = []
    # The CFO memo is deliberately the first page.
    add_markdown(story, ROOT / "docs" / "cfo_memo.md")
    story.append(PageBreak())
    add_markdown(story, ROOT / "docs" / "data_quality_log.md", [30, 230, 70, 70, 70])
    story.append(PageBreak())
    add_markdown(story, ROOT / "docs" / "answers.md", [24, 135, 140, 185])
    story.append(PageBreak())
    add_unit_economics(story, results)
    story.append(PageBreak())
    add_markdown(story, ROOT / "docs" / "experiment_readout.md")
    story.append(PageBreak())
    story.append(paragraph("AI judgment and reproducibility", "ProjectTitle"))
    add_markdown(story, ROOT / "docs" / "ai_judgment.md")
    story.append(Spacer(1, 8))
    story.append(paragraph("Dashboard and local run", "ProjectH2"))
    story.append(paragraph(
        "The Streamlit dashboard has city, IST hour band, week and experiment-group filters, plus city-to-store-to-order drill-down. "
        "From the project root, run `uv run --with-requirements requirements.txt python run_analysis.py --dataset-dir csv_files`, then "
        "`uv run --with-requirements requirements.txt streamlit run dashboard/app.py`.",
        "ProjectBody",
    ))

    doc = SimpleDocTemplate(
        str(OUT), pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=13 * mm, bottomMargin=15 * mm, title="Zippto Night Owl Report",
        author="Zippto Night Owl analysis",
    )
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()

