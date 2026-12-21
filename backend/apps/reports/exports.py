"""The dashboard as a PDF (numbers and tables, for printing) and as an Excel workbook.

Exports carry member names and card numbers only (never CPF or contact data), and the view
records each download in the audit log.
"""

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from django.utils import formats, timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import pgettext
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from apps.core.pdf import INK, data_table, library_accent, library_title
from apps.core.spreadsheet import store_as_text
from apps.fines.models import PaymentMethod
from apps.fines.services import brl

BRL_FORMAT = '"R$" #,##0.00'
DATE_FORMAT = "DD/MM/YYYY"


def PERSONAL_DATA_NOTE() -> str:  # noqa: N802 - reads as the constant it stands for
    """Printed on every export that lists members (translated in the active language)."""
    return _(
        "Contains personal data (member names). For the library's internal use only, "
        "as provided for in the LGPD."
    )


def _date(value: str) -> str:
    return formats.date_format(date.fromisoformat(value), "SHORT_DATE_FORMAT")


def _change(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%".replace(".", ",")


def _item(row: dict) -> str:
    return f"{row['title']} · {row['issue']}" if row.get("issue") else row["title"]


def _registration(row: dict) -> str:
    """Tombo as shown in the app: six digits."""
    return str(row["registration_number"]).zfill(6)


def _kind(row: dict) -> str:
    return _("Book") if row["kind"] == "book" else _("Magazine")


def _method(key: str) -> str:
    try:
        return str(PaymentMethod(key).label)
    except ValueError:
        return key


def filename(report: dict, extension: str) -> str:
    period = report["period"]
    return f"relatorio-{period['start']}-a-{period['end']}.{extension}"


def _summary_rows(report: dict) -> list[tuple[str, object, object, float | None]]:
    """(indicator, this period, previous period, change %): shared by both formats."""
    s = report["summary"]
    return [
        (_("Pickups"), s["pickups"], s["pickups_previous"], s["pickups_change"]),
        (_("Active loans (today)"), s["active_loans"], None, None),
        (_("Overdue (today)"), s["overdue_loans"], None, None),
        (
            _("Fine revenue"),
            Decimal(s["fine_revenue"]),
            Decimal(s["fine_revenue_previous"]),
            s["fine_revenue_change"],
        ),
        (_("Fines outstanding (today)"), Decimal(s["fines_outstanding"]), None, None),
        (_("Fines waived"), Decimal(s["fines_waived"]), None, None),
        (_("New members"), s["new_members"], s["new_members_previous"], s["new_members_change"]),
    ]


# --- PDF --------------------------------------------------------------------------------------


def report_pdf(report: dict, library, language: str | None) -> bytes:
    accent = library_accent(library)
    with translation.override(language or "pt-br"):
        styles = getSampleStyleSheet()
        title = ParagraphStyle(
            "t", parent=styles["Title"], textColor=accent, fontSize=18, alignment=0
        )
        h2 = ParagraphStyle("h", parent=styles["Heading2"], textColor=accent, spaceBefore=8)
        body = ParagraphStyle("b", parent=styles["BodyText"], textColor=INK, fontSize=9, leading=12)
        small = ParagraphStyle("s", parent=body, fontSize=8, leading=10)
        nothing = _("Nothing in this period.")
        period = report["period"]
        generated = formats.date_format(
            timezone.localtime(datetime.fromisoformat(report["generated_at"])),
            "SHORT_DATETIME_FORMAT",
        )

        def money_or_count(value) -> str:
            if value is None:
                return "—"
            return brl(value) if isinstance(value, Decimal) else str(value)

        story = [
            library_title(library, library.brand_name, title),
            Paragraph(
                _("Management report · %(start)s to %(end)s (compared with %(pstart)s to %(pend)s)")
                % {
                    "start": _date(period["start"]),
                    "end": _date(period["end"]),
                    "pstart": _date(period["previous_start"]),
                    "pend": _date(period["previous_end"]),
                },
                body,
            ),
            Paragraph(_("Generated on %(date)s by Hub dos Livros.") % {"date": generated}, small),
            Spacer(1, 4 * mm),
            Paragraph(_("Summary"), h2),
            data_table(
                [_("Indicator"), _("This period"), _("Previous period"), _("Change")],
                [
                    [label, money_or_count(now), money_or_count(before), _change(change)]
                    for label, now, before, change in _summary_rows(report)
                ],
                [70, 35, 35, 30],
                small,
                nothing,
                accent=accent,
            ),
            Paragraph(_("Most borrowed (top 10)"), h2),
            data_table(
                ["#", _("Title"), _("Type"), _("Pickups")],
                [
                    [str(i), _item(row), _kind(row), str(row["loans"])]
                    for i, row in enumerate(report["top_items"]["all"], start=1)
                ],
                [10, 110, 25, 25],
                small,
                nothing,
                accent=accent,
            ),
            Paragraph(_("Fine revenue by payment method"), h2),
            data_table(
                [_("Payment method"), _("Amount")],
                [
                    [_method(key), brl(Decimal(value))]
                    for key, value in sorted(report["fine_revenue_by_method"].items())
                ],
                [100, 40],
                small,
                nothing,
                accent=accent,
            ),
            Paragraph(_("Overdue now"), h2),
            data_table(
                [
                    _("Member"),
                    pgettext("library card", "Card"),
                    _("Item"),
                    _("Due date"),
                    _("Days late"),
                    _("Fine so far"),
                ],
                [
                    [
                        row["member_name"],
                        row["card_number"] or "—",
                        f"{_item(row)} · {_('reg.')} {_registration(row)}",
                        _date(row["due_date"]),
                        str(row["days_late"]),
                        brl(Decimal(row["fine_so_far"])),
                    ]
                    for row in report["overdue"]
                ],
                [38, 20, 54, 20, 15, 23],
                small,
                _("No items overdue."),
                accent=accent,
            ),
            Spacer(1, 6 * mm),
            Paragraph(PERSONAL_DATA_NOTE(), small),
        ]

        buffer = BytesIO()

        def footer(canvas, doc) -> None:
            canvas.saveState()
            canvas.setFont("Helvetica", 7)
            canvas.setFillColor(INK)
            canvas.drawRightString(
                A4[0] - 18 * mm, 10 * mm, _("Page %(page)s") % {"page": doc.page}
            )
            canvas.restoreState()

        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=18 * mm,
            rightMargin=18 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=_("Management report"),
            author="Hub dos Livros",
        )
        doc.build(story, onFirstPage=footer, onLaterPages=footer)
        return buffer.getvalue()


# --- Excel ------------------------------------------------------------------------------------

HEADER_FONT = Font(bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="8E5F5B")


def _sheet(wb: Workbook, title: str, header: list[str], rows: list[list], formats_: dict):
    """A sheet with a styled header row, frozen under it; `formats_` maps column → number format."""
    ws = wb.create_sheet(title=title[:31])
    ws.append(header)
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
    for row in rows:
        ws.append(row)
    for column, number_format in formats_.items():
        for (cell,) in ws.iter_rows(min_row=2, min_col=column, max_col=column):
            cell.number_format = number_format
    for i, text in enumerate(header, start=1):
        longest = max([len(str(text))] + [len(str(r[i - 1] or "")) for r in rows])
        ws.column_dimensions[get_column_letter(i)].width = min(max(longest + 2, 10), 60)
    ws.freeze_panes = "A2"
    return ws


def report_xlsx(report: dict, library, language: str | None) -> bytes:
    library_name = library.brand_name
    with translation.override(language or "pt-br"):
        wb = Workbook()
        wb.remove(wb.active)
        period = report["period"]
        series = report["series"]
        labels = [date.fromisoformat(d) for d in series["labels"]]

        summary = _sheet(
            wb,
            _("Summary"),
            [_("Indicator"), _("This period"), _("Previous period"), _("Change (%)")],
            [[label, now, before, change] for label, now, before, change in _summary_rows(report)],
            {},
        )
        for row in summary.iter_rows(min_row=2):
            if isinstance(row[1].value, Decimal):
                row[1].number_format = BRL_FORMAT
                row[2].number_format = BRL_FORMAT
        summary.append([])
        summary.append([_("Library"), library_name])
        summary.append(
            [_("Period"), date.fromisoformat(period["start"]), date.fromisoformat(period["end"])]
        )
        summary.cell(row=summary.max_row, column=2).number_format = DATE_FORMAT
        summary.cell(row=summary.max_row, column=3).number_format = DATE_FORMAT
        summary.append([])
        summary.append([PERSONAL_DATA_NOTE()])

        _sheet(
            wb,
            _("Pickups"),
            [_("From"), _("Pickups"), _("Previous period")],
            [
                [day, now, before]
                for day, now, before in zip(
                    labels,
                    series["pickups"],
                    series["pickups_previous"] + [None] * len(labels),
                    strict=False,
                )
            ],
            {1: DATE_FORMAT},
        )
        _sheet(
            wb,
            _("Most borrowed"),
            ["#", _("Title"), _("Issue"), _("Type"), _("Pickups")],
            [
                [i, row["title"], row.get("issue", ""), _kind(row), row["loans"]]
                for i, row in enumerate(report["top_items"]["all"], start=1)
            ],
            {},
        )
        _sheet(
            wb,
            _("Fines"),
            [_("From"), _("At the counter"), _("Online (confirmed)")],
            [
                [day, Decimal(counter), Decimal(online)]
                for day, counter, online in zip(
                    labels, series["fines_counter"], series["fines_online"], strict=True
                )
            ],
            {1: DATE_FORMAT, 2: BRL_FORMAT, 3: BRL_FORMAT},
        )
        _sheet(
            wb,
            _("New members"),
            [_("From"), _("Adults"), _("Minors (15–17)")],
            [
                [day, adults, minors]
                for day, adults, minors in zip(
                    labels, series["new_adults"], series["new_minors"], strict=True
                )
            ],
            {1: DATE_FORMAT},
        )
        _sheet(
            wb,
            _("Overdue"),
            [
                _("Member"),
                pgettext("library card", "Card"),
                _("Title"),
                _("Issue"),
                _("Registration number"),
                _("Due date"),
                _("Days late"),
                _("Fine so far"),
            ],
            [
                [
                    row["member_name"],
                    row["card_number"],
                    row["title"],
                    row["issue"],
                    _registration(row),
                    date.fromisoformat(row["due_date"]),
                    row["days_late"],
                    Decimal(row["fine_so_far"]),
                ]
                for row in report["overdue"]
            ],
            {6: DATE_FORMAT, 8: BRL_FORMAT},
        )
        for worksheet in wb.worksheets:
            store_as_text(worksheet)
        buffer = BytesIO()
        wb.save(buffer)
        return buffer.getvalue()
