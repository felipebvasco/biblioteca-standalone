"""The readable version of "Baixar meus dados": the same data as the JSON, as a PDF."""

from datetime import date, datetime
from io import BytesIO

from django.utils import formats, translation
from django.utils.translation import gettext as _
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from apps.core.mail import format_phone
from apps.core.pdf import ACCENT, INK, data_table


def _date(value: str | None) -> str:
    if not value:
        return "—"
    if "T" in value:
        parsed = datetime.fromisoformat(value)
        return formats.date_format(parsed, "SHORT_DATETIME_FORMAT")
    return formats.date_format(date.fromisoformat(value), "SHORT_DATE_FORMAT")


def _cpf(digits: str) -> str:
    if len(digits) != 11:
        return digits
    return f"{digits[:3]}.{digits[3:6]}.{digits[6:9]}-{digits[9:]}"


def _cep(digits: str) -> str:
    return f"{digits[:5]}-{digits[5:]}" if len(digits) == 8 else digits


def _money(value: str | None) -> str:
    if value is None:
        return "—"
    return "R$ " + f"{float(value):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _label(choices, value: str | None) -> str:
    if not value:
        return "—"
    try:
        return str(choices(value).label)
    except ValueError:
        return value


def export_pdf(data: dict, language: str | None) -> bytes:
    from apps.fines.models import FineReason, FineStatus, PaymentMethod
    from apps.libraries.models import RequestStatus, StaffRole
    from apps.loans.models import LoanStatus, ReservationStatus
    from apps.privacy.models import RequestKind
    from apps.privacy.models import RequestStatus as DataRequestStatus

    with translation.override(language or "pt-br"):
        styles = getSampleStyleSheet()
        title = ParagraphStyle("t", parent=styles["Title"], textColor=ACCENT, fontSize=20)
        h2 = ParagraphStyle("h", parent=styles["Heading2"], textColor=ACCENT, spaceBefore=10)
        body = ParagraphStyle("b", parent=styles["BodyText"], textColor=INK, fontSize=9, leading=12)
        small = ParagraphStyle("s", parent=body, fontSize=8, leading=10)

        def table(
            header: list[str], rows: list[list[str]], widths: list[float]
        ) -> Table | Paragraph:
            return data_table(header, rows, widths, small, _("Nothing recorded."))

        a = data["account"]
        address = a["address"]
        story = [
            Paragraph(_("My data on Hub dos Livros"), title),
            Paragraph(
                _("Copy generated on %(date)s, as provided for in the LGPD (Art. 18).")
                % {"date": _date(data["generated_at"])},
                body,
            ),
            Spacer(1, 4 * mm),
            Paragraph(_("Account"), h2),
            table(
                [_("Data"), _("Value")],
                [
                    [_("Full name"), a["full_name"]],
                    ["CPF", _cpf(a["cpf"])],
                    [_("Email"), a["email"]],
                    [_("Birth date"), _date(a["birth_date"])],
                    [_("Phone"), format_phone(a["phone"]) or "—"],
                    [
                        _("Address"),
                        ", ".join(
                            p
                            for p in [
                                f"{address['street']} {address['number']}".strip(),
                                address["complement"],
                                address["neighborhood"],
                                f"{address['city']}/{address['state']}" if address["city"] else "",
                                _cep(address["cep"]),
                            ]
                            if p
                        )
                        or "—",
                    ],
                    [_("Card photo"), _("Yes") if a["has_card_photo"] else _("No")],
                    [_("Account created"), _date(a["date_joined"])],
                ],
                [45, 125],
            ),
        ]
        if data["guardian"]:
            g = data["guardian"]
            story += [
                Paragraph(_("Legal guardian"), h2),
                table(
                    [_("Data"), _("Value")],
                    [
                        [_("Full name"), g["full_name"]],
                        ["CPF", _cpf(g["cpf"])],
                        [_("Phone"), format_phone(g["phone"])],
                        [_("Email"), g["email"]],
                    ],
                    [45, 125],
                ),
            ]
        story += [
            Paragraph(_("Libraries"), h2),
            table(
                [_("Library"), _("Joined"), _("Left"), _("Card")],
                [
                    [
                        m["library"],
                        _date(m["joined_at"]),
                        _date(m["left_at"]),
                        next(
                            (
                                c["number"]
                                for c in data["library_cards"]
                                if c["library"] == m["library"] and not c["revoked_at"]
                            ),
                            "—",
                        ),
                    ]
                    for m in data["memberships"]
                ],
                [70, 35, 35, 30],
            ),
        ]
        if data["membership_requests"]:
            story += [
                Paragraph(_("Requests to join"), h2),
                table(
                    [_("Library"), _("Requested"), _("Status"), _("Reason for refusal")],
                    [
                        [
                            r["library"],
                            _date(r["requested_at"]),
                            _label(RequestStatus, r["status"]),
                            r["reason_for_refusal"] or "—",
                        ]
                        for r in data["membership_requests"]
                    ],
                    [50, 30, 30, 60],
                ),
            ]
        if data["staff_roles"]:
            story += [
                Paragraph(_("Staff roles"), h2),
                table(
                    [_("Library"), _("Role"), _("Active")],
                    [
                        [
                            s["library"],
                            _label(StaffRole, s["role"]),
                            _("Yes") if s["active"] else _("No"),
                        ]
                        for s in data["staff_roles"]
                    ],
                    [90, 50, 30],
                ),
            ]
        story += [
            Paragraph(_("Loans"), h2),
            table(
                [_("Item"), _("Library"), _("Status"), _("Picked up"), _("Due"), _("Returned")],
                [
                    [
                        loan["item"],
                        loan["library"],
                        _label(LoanStatus, loan["status"]),
                        _date(loan["picked_up_at"]),
                        _date(loan["due_date"]),
                        _date(loan["returned_at"]),
                    ]
                    for loan in data["loans"]
                ],
                [48, 32, 24, 24, 18, 24],
            ),
            Paragraph(_("Waiting lines"), h2),
            table(
                [_("Item"), _("Library"), _("Status"), _("Joined")],
                [
                    [
                        r["item"],
                        r["library"],
                        _label(ReservationStatus, r["status"]),
                        _date(r["joined_at"]),
                    ]
                    for r in data["waiting_lines"]
                ],
                [70, 40, 30, 30],
            ),
            Paragraph(_("Fines"), h2),
            table(
                [_("Library"), _("Reason"), _("Amount"), _("Status"), _("Charged"), _("Payment")],
                [
                    [
                        f["library"],
                        _label(FineReason, f["reason"]),
                        _money(f["amount"]),
                        _label(FineStatus, f["status"]),
                        _date(f["charged_at"]),
                        _label(PaymentMethod, f["payment_method"]),
                    ]
                    for f in data["fines"]
                ],
                [36, 26, 22, 30, 28, 28],
            ),
            Paragraph(_("Blocks"), h2),
            table(
                [_("Library"), _("Reason"), _("Blocked"), _("Until"), _("Lifted")],
                [
                    [
                        b["library"],
                        b["reason"],
                        _date(b["blocked_at"]),
                        _date(b["ends_on"]),
                        _date(b["lifted_at"]),
                    ]
                    for b in data["blocks"]
                ],
                [36, 62, 24, 24, 24],
            ),
            Paragraph(_("Terms accepted"), h2),
            table(
                [_("Document"), _("Version"), _("Accepted"), _("IP address")],
                [
                    [
                        _("Terms of Use") if c["document"] == "terms" else _("Privacy Policy"),
                        str(c["version"]),
                        _date(c["accepted_at"]),
                        c["ip_address"] or "—",
                    ]
                    for c in data["terms_accepted"]
                ],
                [55, 25, 50, 40],
            ),
            Paragraph(_("Library privacy policies accepted"), h2),
            table(
                [_("Library"), _("Version"), _("Accepted"), _("IP address")],
                [
                    [
                        c["library"],
                        str(c["version"]),
                        _date(c["accepted_at"]),
                        c["ip_address"] or "—",
                    ]
                    for c in data["library_policies_accepted"]
                ],
                [55, 25, 50, 40],
            ),
            Paragraph(_("Data requests to libraries"), h2),
            table(
                [
                    _("Library"),
                    _("Request"),
                    _("Description"),
                    _("Status"),
                    _("Requested"),
                    _("Answer"),
                ],
                [
                    [
                        r["library"],
                        _label(RequestKind, r["kind"]),
                        r["description"] or "—",
                        _label(DataRequestStatus, r["status"]),
                        _date(r["requested_at"]),
                        r["answer"] or "—",
                    ]
                    for r in data["data_requests"]
                ],
                [25, 30, 35, 22, 23, 35],
            ),
            Paragraph(_("Access records"), h2),
            Paragraph(
                _("Kept for 1 year, as required by the Marco Civil da Internet (Art. 15)."), small
            ),
            table(
                [_("Date and time"), _("Event"), _("IP address")],
                [
                    [_date(e["at"]), _access_label(e["action"]), e["ip_address"] or "—"]
                    for e in data["access_log"]
                ],
                [50, 80, 40],
            ),
        ]
        buffer = BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            leftMargin=20 * mm,
            rightMargin=20 * mm,
            topMargin=18 * mm,
            bottomMargin=18 * mm,
            title=_("My data on Hub dos Livros"),
        )
        doc.build(story)
        return buffer.getvalue()


def _access_label(action: str) -> str:
    from apps.audit.models import Action

    return _label(Action, action)
