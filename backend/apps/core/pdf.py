"""Shared look for the PDFs the app generates (data export, reports, loan lists)."""

from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, Table, TableStyle

INK = HexColor("#1F2232")
ACCENT = HexColor("#8E5F5B")
LINE = HexColor("#E3BAC6")


def library_accent(library) -> HexColor:
    """The library's own color when it chose one (a shade that passes AA on white)."""
    from apps.libraries.branding import accent

    color = accent(library)
    return HexColor(color) if color else ACCENT


def library_title(library, text: str, style: ParagraphStyle):
    """The title line of a library's PDF: its logo (if any) beside the text."""
    title = Paragraph(escape(text), style)
    if not library.logo:
        return title
    side = 12 * mm
    try:
        with library.logo.open("rb") as f:
            logo = Image(BytesIO(f.read()), width=side, height=side, kind="proportional")
    except OSError:
        return title  # the file went missing: the PDF still comes out, without it
    table = Table([[logo, title]], colWidths=[side + 3 * mm, None], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def data_table(
    header: list[str],
    rows: list[list[str]],
    widths_mm: list[float],
    style: ParagraphStyle,
    empty_text: str,
    accent: HexColor = ACCENT,
) -> Table | Paragraph:
    """A table with a bold header row repeated on each page, or `empty_text` when empty."""
    if not rows:
        return Paragraph(escape(empty_text), style)
    cells = [[Paragraph(f"<b>{escape(h)}</b>", style) for h in header]] + [
        [Paragraph(escape(str(c)), style) for c in row] for row in rows
    ]
    table = Table(cells, colWidths=[w * mm for w in widths_mm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, accent),
                ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return table
