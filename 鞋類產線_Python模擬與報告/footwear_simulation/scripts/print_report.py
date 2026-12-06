"""Render the study's print layout as a PDF using ReportLab."""
from argparse import ArgumentParser
from html import escape
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Table, TableStyle
from make_report import report

INK = colors.HexColor("#171717")
GRAY = colors.HexColor("#454545")
WIDTH = 168 * mm


def configure_fonts(regular, bold):
    if regular:
        pdfmetrics.registerFont(TTFont("ReportBody", str(regular)))
        if bold:
            pdfmetrics.registerFont(TTFont("ReportBold", str(bold)))
        return "ReportBody", "ReportBold" if bold else "ReportBody"
    pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
    return "MSung-Light", "MSung-Light"


def make_styles(regular, bold):
    def style(name, font, size, leading, before=0, after=0, alignment=TA_LEFT, color=INK):
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=leading,
                              spaceBefore=before, spaceAfter=after, alignment=alignment,
                              textColor=color, wordWrap="CJK")
    return {
        "h1": style("Title", bold, 22, 30, after=6),
        "h2": style("Heading", bold, 14, 20, before=8, after=8),
        "p": style("Body", regular, 10.3, 16.4, after=9),
        "subtitle": style("Subtitle", regular, 11, 15.5, after=16, color=GRAY),
        "note": style("Note", regular, 9.2, 14.2, before=1, after=8, color=GRAY),
        "figcaption": style("Caption", bold, 10.0, 14, before=4, after=5),
        "text": style("Cell", regular, 9.15, 13.2),
        "num": style("CellNumeric", regular, 9.15, 13.2, alignment=TA_RIGHT),
        "th_text": style("HeaderCell", bold, 9.15, 13.2),
        "th_num": style("HeaderCellNumeric", bold, 9.15, 13.2, alignment=TA_RIGHT),
    }


def create_table(element, styles):
    rows = [
        [Paragraph(escape("".join(cell.itertext())),
                   styles[("th_" if cell.tag == "th" else "") + cell.attrib["class"]])
         for cell in row]
        for row in element.findall(".//tr")
    ]
    ncols = len(rows[0])
    fractions = {2: (.215, .785), 3: (.24, .37, .39), 4: (.25, .25, .25, .25),
                 6: (.19, .15, .17, .16, .16, .17)}[ncols]
    table = Table(rows, colWidths=[WIDTH * x for x in fractions], repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#efefef")),
        ("LINEABOVE", (0, 0), (-1, 0), .55, colors.HexColor("#a1a1a1")),
        ("LINEBELOW", (0, 0), (-1, -1), .32, colors.HexColor("#cfcfcf")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.2),
    ]))
    table.spaceAfter = 9
    return table


def build(data, destination, regular=None, bold=None):
    families = configure_fonts(regular, bold)
    styles = make_styles(*families)
    source = ET.fromstring("<pages>" + report(data).replace("<br>", "<br/>") + "</pages>")
    elements = []
    for i, article in enumerate(source):
        if i:
            elements.append(PageBreak())
        for element in article:
            if element.tag == "footer":
                continue
            if element.tag == "figure":
                label = element.find("figcaption").text
                caption = Paragraph(escape(label), styles["figcaption"])
                caption.keepWithNext = True
                elements.extend([caption, create_table(element, styles)])
                continue
            text = escape(element.text or "")
            for child in element:
                if child.tag == "br":
                    text += "<br/>" + escape(child.tail or "")
            elements.append(Paragraph(text, styles[element.attrib.get("class", element.tag)]))

    def footer(canvas, page):
        x, y = 21 * mm, 12 * mm
        canvas.setStrokeColor(colors.HexColor("#c5c5c5"))
        canvas.setLineWidth(.4)
        canvas.line(x, y + 4.5 * mm, A4[0] - x, y + 4.5 * mm)
        canvas.setFillColor(GRAY)
        canvas.setFont(families[0], 8.5)
        canvas.drawString(x, y, "鞋類組裝線離散事件模擬")
        canvas.drawRightString(A4[0] - x, y, str(page.page))

    destination.parent.mkdir(parents=True, exist_ok=True)
    pdf = SimpleDocTemplate(str(destination), pagesize=A4, leftMargin=21*mm-6,
                            rightMargin=21*mm-6, topMargin=16*mm, bottomMargin=20*mm,
                            title="少量多樣鞋類組裝線的動態瓶頸與投料決策模擬")
    pdf.build(elements, onFirstPage=footer, onLaterPages=footer)


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--summary", type=Path, default=Path("results/summary.json"))
    cli.add_argument("--out", type=Path, default=Path("docs/footwear-simulation-report.pdf"))
    cli.add_argument("--regular-font", type=Path)
    cli.add_argument("--bold-font", type=Path)
    args = cli.parse_args()
    build(json.loads(args.summary.read_text(encoding="utf-8")),
          args.out, args.regular_font, args.bold_font)


if __name__ == "__main__":
    main()
