"""Render ReportContent as a PDF with reportlab (pure Python, no browser or system libraries).

The built-in Helvetica font covers Western European characters; anything else
(Greek letters, emoji, other scripts) is transliterated or replaced so the PDF
never fails to build.
"""

from __future__ import annotations

import io

import pandas as pd
from reportlab.graphics.charts.legends import Legend
from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from demandsense.config import PALETTE as P
from demandsense.reporting.report_data import ReportChart, ReportContent

_REPLACE = {
    "σ": "sigma",
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "φ": "phi",
    "×": "x",
    "÷": "/",
    "≥": ">=",
    "≤": "<=",
    "√": "sqrt",
    "–": "-",
    "—": "-",
    "’": "'",
    "‘": "'",
    "“": '"',
    "”": '"',
    "²": "2",
    "…": "...",
    "→": "->",
    "·": "-",
    "▲": "up",
    "▼": "down",
}


def pdf_text(text: str) -> str:
    """Make text safe for Helvetica and for reportlab's mini-markup."""
    for a, b in _REPLACE.items():
        text = text.replace(a, b)
    text = text.encode("cp1252", errors="replace").decode("cp1252")
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _color(hex_code: str):
    return colors.HexColor(hex_code)


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "t",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            textColor=_color(P.text),
            alignment=0,
            spaceAfter=4,
        ),
        "meta": ParagraphStyle(
            "m", parent=base["Normal"], fontSize=8.5, textColor=_color(P.muted), spaceAfter=10
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=13,
            textColor=_color(P.primary),
            spaceBefore=10,
            spaceAfter=4,
        ),
        "h3": ParagraphStyle(
            "h3",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.5,
            textColor=_color(P.text),
            spaceBefore=6,
            spaceAfter=3,
        ),
        "body": ParagraphStyle(
            "b", parent=base["Normal"], fontSize=9.5, leading=13, textColor=_color(P.text), spaceAfter=4
        ),
        "cell": ParagraphStyle("c", parent=base["Normal"], fontSize=8, leading=10, textColor=_color(P.text)),
    }


def _table(columns, rows, styles, width):
    data = [[Paragraph(f"<b>{pdf_text(c)}</b>", styles["cell"]) for c in columns]]
    data += [[Paragraph(pdf_text(str(v)), styles["cell"]) for v in row] for row in rows]
    # Column widths proportional to the longest text in each column (bounded), so names get room.
    lengths = [max([len(str(c))] + [len(str(r[i])) for r in rows]) for i, c in enumerate(columns)]
    weights = [min(max(n, 9), 34) for n in lengths]  # minimum keeps short headers on one line
    t = Table(data, colWidths=[width * w / sum(weights) for w in weights], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), _color(P.surface)),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, _color(P.border)),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, _color("#FAFCFB")]),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, _color(P.border)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return t


def _chart(chart: ReportChart, width: float, height: float = 62 * mm) -> Drawing:
    d = Drawing(width, height)
    d.add(
        String(
            0,
            height - 10,
            pdf_text(chart.title),
            fontName="Helvetica-Bold",
            fontSize=9,
            fillColor=_color(P.text),
        )
    )
    series = [(name, s.dropna()) for name, s in chart.series.items() if len(s.dropna()) > 1]
    if not series:
        return d
    origin = min(s.index.min() for _, s in series)
    data = [[((t - origin).days, float(v)) for t, v in s.items()] for _, s in series]
    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 32, 22, width - 44, height - 46
    plot.data = data
    palette = [P.history, P.forecast, P.slate, P.accent]  # history, forecast, comparisons
    for i in range(len(data)):
        plot.lines[i].strokeColor = _color(palette[i % len(palette)])
        plot.lines[i].strokeWidth = 1.4 if i == 0 else 2.4
    plot.xValueAxis.valueMin = 0
    plot.xValueAxis.labelTextFormat = lambda days: (origin + pd.Timedelta(days=days)).strftime("%b %y")
    for axis in (plot.xValueAxis, plot.yValueAxis):
        axis.labels.fontName = "Helvetica"
        axis.labels.fontSize = 7
        axis.labels.fillColor = _color(P.muted)
        axis.strokeColor = _color(P.border)
    plot.yValueAxis.valueMin = 0
    plot.yValueAxis.gridStrokeColor = _color(P.grid)
    plot.yValueAxis.visibleGrid = True
    d.add(plot)
    if len(series) > 1:
        legend = Legend()
        legend.x, legend.y = width - 120, height - 6
        legend.fontName, legend.fontSize, legend.columnMaximum, legend.alignment = (
            "Helvetica",
            7.5,
            1,
            "right",
        )
        legend.colorNamePairs = [
            (_color(palette[i % len(palette)]), pdf_text(n)) for i, (n, _) in enumerate(series)
        ]
        d.add(legend)
    return d


def render_pdf(content: ReportContent) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=content.title,
        author="DemandSense AI",
    )
    st = _styles()
    width = A4[0] - 32 * mm
    story = [
        Paragraph(pdf_text(content.title), st["title"]),
        Paragraph(
            pdf_text(
                f"{content.dataset_name} - generated {content.generated_at:%d %b %Y %H:%M}"
                + (f" - filters: {content.filters_text}" if content.filters_text else "")
            ),
            st["meta"],
        ),
        Paragraph(
            pdf_text(
                "All figures are computed from the loaded dataset. Forecasts and inventory suggestions are "
                "statistical estimates, not guarantees."
            ),
            st["body"],
        ),
    ]
    for section in content.sections:
        head = [Paragraph(pdf_text(section.title), st["h2"])]
        head += [Paragraph(pdf_text(p), st["body"]) for p in section.paragraphs]
        if section.chart is not None:  # heading, text and chart stay on the same page
            head += [_chart(section.chart, width), Spacer(1, 4)]
        story.append(KeepTogether(head))
        for t in section.tables:  # a table title never sits alone at the bottom of a page
            story.append(
                KeepTogether(
                    [
                        Paragraph(pdf_text(t.title), st["h3"]),
                        _table(t.columns, t.rows, st, width),
                        Spacer(1, 6),
                    ]
                )
            )

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(_color(P.muted))
        canvas.drawString(16 * mm, 9 * mm, "DemandSense AI")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
