"""The staff Empréstimos page as CSV (opens in Excel in Portuguese) or PDF (to print).

Member name and card number only, never CPF or contact data.
"""

import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from django.utils import formats, timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import pgettext
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from apps.catalog.models import issue_label
from apps.core.pdf import INK, data_table, library_accent, library_title
from apps.core.spreadsheet import csv_safe
from apps.libraries.models import LibraryCard

from .models import LoanStatus

FILTERS = ("all", "active", "requested", "soon", "overdue")


def filter_label(key: str) -> str:
    """The filter as named on the Empréstimos page, in the export's language."""
    labels = {
        "all": _("All"),
        "active": _("On loan"),
        "requested": _("Waiting for pickup"),
        "soon": _("Due within 2 days"),
        "overdue": _("Overdue"),
    }
    return str(labels[key])


def _date(value) -> str:
    return formats.date_format(value, "SHORT_DATE_FORMAT") if value else ""


# What export_rows reads of each loan: plain values, not model instances (an export has
# tens of thousands of rows).
EXPORT_VALUES = (
    "member_id",
    "member__full_name",
    "status",
    "hold_until",
    "due_date",
    "picked_up_at",
    "copy__registration_number",
    "copy__book_id",
    "copy__book__title",
    "copy__issue__number",
    "copy__issue__magazine__title",
)


def export_rows(loans, library) -> list[list[str]]:
    """`loans`: dicts with EXPORT_VALUES (loans.values(*EXPORT_VALUES))."""
    loans = list(loans)
    cards = dict(
        LibraryCard.objects.filter(
            library=library,
            revoked_at__isnull=True,
            user_id__in={loan["member_id"] for loan in loans},
        ).values_list("user_id", "number")
    )
    today = timezone.localdate()
    labels = {status: str(status.label) for status in LoanStatus}
    dates: dict = {}

    def day(value) -> str:  # few distinct dates: format each once
        if value not in dates:
            dates[value] = _date(value)
        return dates[value]

    rows = []
    for loan in loans:
        if loan["copy__book_id"]:
            item = loan["copy__book__title"]
        else:
            label = issue_label(loan["copy__issue__number"])
            item = f"{loan['copy__issue__magazine__title']} · {label}"
        number = cards.get(loan["member_id"], "")
        status, due = loan["status"], loan["due_date"]
        requested = status == LoanStatus.REQUESTED
        late = (today - due).days if status == LoanStatus.ACTIVE and due and due < today else 0
        picked = loan["picked_up_at"]
        rows.append(
            [
                loan["member__full_name"],
                f"{number[:4]} {number[4:]}" if number else "",
                item,
                str(loan["copy__registration_number"]).zfill(6),
                labels[status],
                "" if requested or picked is None else day(timezone.localdate(picked)),
                day(loan["hold_until"] if requested else due),
                str(late) if late else "",
            ]
        )
    return rows


def header() -> list[str]:
    return [
        _("Member"),
        pgettext("library card", "Card"),
        _("Item"),
        _("Registration number"),
        _("Status"),
        _("Picked up on"),
        _("Due date / pick up by"),
        _("Days late"),
    ]


def loans_csv(loans, library, language: str | None) -> bytes:
    with translation.override(language or "pt-br"):
        buffer = StringIO()
        # ";" and a BOM: Excel set to Portuguese opens the file with the right columns and accents.
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(header())
        writer.writerows([csv_safe(c) for c in row] for row in export_rows(loans, library))
        return ("﻿" + buffer.getvalue()).encode("utf-8")


def loans_pdf(loans, library, filter_key: str, searched: bool, language: str | None) -> bytes:
    with translation.override(language or "pt-br"):
        shown_filter = filter_label(filter_key)
        if searched:
            shown_filter = f"{shown_filter} + {_('search')}"
        styles = getSampleStyleSheet()
        accent = library_accent(library)
        title = ParagraphStyle(
            "t", parent=styles["Title"], textColor=accent, fontSize=16, alignment=0
        )
        body = ParagraphStyle("b", parent=styles["BodyText"], textColor=INK, fontSize=9, leading=12)
        small = ParagraphStyle("s", parent=body, fontSize=8, leading=10)
        now = formats.date_format(timezone.localtime(), "SHORT_DATETIME_FORMAT")
        story = [
            library_title(library, f"{library.brand_name} · {_('Loans')}", title),
            Paragraph(
                escape(
                    _("Filter: %(filter)s · generated on %(date)s")
                    % {"filter": shown_filter, "date": now}
                ),
                body,
            ),
            Spacer(1, 3 * mm),
            data_table(
                header(),
                export_rows(loans, library),
                [50, 22, 80, 18, 28, 22, 26, 15],
                small,
                _("No loans match this filter."),
                accent=accent,
            ),
            Spacer(1, 4 * mm),
            Paragraph(
                _(
                    "Contains personal data (member names). For the library's internal use only, "
                    "as provided for in the LGPD."
                ),
                small,
            ),
        ]
        buffer = BytesIO()
        SimpleDocTemplate(
            buffer,
            pagesize=landscape(A4),
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
            title=_("Loans"),
            author="Hub dos Livros",
        ).build(story)
        return buffer.getvalue()
