"""Library emails about loans, lines and fines.

Event emails are sent after the change is saved (`after_commit`); the daily ones by the
`send_notices` command. Each notice goes out once per recipient (see Notice.key).

- Members can turn off REMINDERS (due dates, receipts, request notices) in Preferências;
  line arrivals and fine emails are always sent.
- For members aged 15-17 the guardian also gets late reminders and fine emails (fines
  from a minor's account are billed to them). Guardians have no account: pt-BR.
"""

import contextlib
import logging
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core import mail

from .models import Notice, NoticeKind

logger = logging.getLogger(__name__)

REMINDERS = {
    NoticeKind.REQUEST_READY,
    NoticeKind.REQUEST_EXPIRED,
    NoticeKind.DUE_SOON,
    NoticeKind.DUE_TODAY,
    NoticeKind.OVERDUE,
    NoticeKind.RETURNED,
}
TO_GUARDIAN = {
    NoticeKind.OVERDUE,
    NoticeKind.FINE_CHARGED,
    NoticeKind.FINE_REMINDER,
    NoticeKind.FINE_LEGAL,
    NoticeKind.FINE_PAID,
    NoticeKind.FINE_WAIVED,
}
SUBJECTS = {
    NoticeKind.REQUEST_READY: _("Ready for pickup: %(item)s - %(library)s"),
    NoticeKind.REQUEST_EXPIRED: _("Request expired: %(item)s - %(library)s"),
    NoticeKind.LINE_ARRIVED: _("Your turn in line: %(item)s - %(library)s"),
    NoticeKind.DUE_SOON: _("Due soon: %(item)s - %(library)s"),
    NoticeKind.DUE_TODAY: _("Due today: %(item)s - %(library)s"),
    NoticeKind.OVERDUE: _("Late: %(item)s - %(library)s"),
    NoticeKind.RETURNED: _("Return registered: %(item)s - %(library)s"),
    NoticeKind.FINE_CHARGED: _("Fine charged - %(library)s"),
    NoticeKind.FINE_REMINDER: _("Unpaid fine - %(library)s"),
    NoticeKind.FINE_LEGAL: _("Unpaid fine for more than 8 weeks - %(library)s"),
    NoticeKind.FINE_PAID: _("Fine paid - %(library)s"),
    NoticeKind.FINE_WAIVED: _("Fine waived - %(library)s"),
    NoticeKind.MEMBER_BLOCKED: _("You were blocked - %(library)s"),
    NoticeKind.MEMBER_UNBLOCKED: _("Block lifted - %(library)s"),
    NoticeKind.LOCAL_ONLY: _("Now for reading at the library only: %(item)s - %(library)s"),
    NoticeKind.DEADLINE_MOVED: _("New date: %(item)s - %(library)s"),
}
BUTTONS = {
    "/loans": _("See my loans"),
    "/loans?tab=fines": _("See my fines"),
}


def item_label(loan) -> str:
    copy = loan.copy
    if copy.book_id:
        return copy.book.title
    return f"{copy.issue.magazine.title} · {copy.issue.label}"


def deliver(kind: str, loan, *, key: str, context: dict, fine=None, path: str = "/loans") -> int:
    """Send `kind` about `loan` to the member (and the guardian, if they get this kind).
    Returns how many emails went out."""
    member = loan.member
    library = loan.library
    recipients = []
    if kind not in REMINDERS or member.email_reminders:
        recipients.append(("m", member.email, member.get_short_name(), member.language, False))
    guardian = getattr(member, "guardian", None) if kind in TO_GUARDIAN else None
    billed = fine.billed_to_guardian if fine is not None else member.is_minor()
    if guardian is not None and billed:
        name = guardian.full_name.split(" ")[0]
        recipients.append(("g", guardian.email, name, mail.DEFAULT_LANGUAGE, True))

    sent = 0
    item = item_label(loan)
    for role, email, name, language, is_guardian in recipients:
        notice_key = f"{key}:{role}"
        if Notice.objects.filter(key=notice_key).exists():
            continue
        note = ""
        if kind in REMINDERS and not is_guardian:
            note = _("You can turn these reminders off in Preferências on Hub dos Livros.")
        try:
            mail.send(
                email,
                SUBJECTS[kind],
                f"notifications/emails/{kind}.txt",
                {
                    **context,
                    "name": name,
                    "member": member.full_name,
                    "guardian": is_guardian,
                    "item": item,
                    "copy": f"{loan.copy.registration_number:06d}",
                    "library": library.brand_name,
                    "link": mail.app_link("/login" if is_guardian else path),
                },
                language=language or None,
                subject_args={"item": item, "library": library.brand_name},
                button=_("Open Hub dos Livros") if is_guardian else BUTTONS[path],
                library=library,
                note=note,
            )
        except Exception:
            logger.exception("Could not send the %s email for loan %s", kind, loan.pk)
            continue
        # suppress: a concurrent run may have sent and logged it in the meantime.
        with contextlib.suppress(IntegrityError):
            Notice.objects.create(
                member=member,
                kind=kind,
                key=notice_key,
                to_guardian=is_guardian,
                loan=loan,
                fine=fine,
            )
        sent += 1
    return sent


def after_commit(function, *args) -> None:
    """Send once the change is saved; an email problem never undoes the change."""

    def run():
        try:
            function(*args)
        except Exception:
            logger.exception("Could not send %s%s", function.__name__, args)

    transaction.on_commit(run)


def _loan(loan_id: int):
    from apps.loans.models import Loan

    return Loan.objects.select_related(
        "member__guardian", "library", "copy__book", "copy__issue__magazine"
    ).get(pk=loan_id)


# Events -------------------------------------------------------------------------------


def request_ready(loan_id: int) -> None:
    loan = _loan(loan_id)
    deliver(
        NoticeKind.REQUEST_READY,
        loan,
        key=f"ready:{loan.pk}",
        context={"hold_until": loan.hold_until},
    )


def line_arrived(loan_id: int) -> None:
    loan = _loan(loan_id)
    deliver(
        NoticeKind.LINE_ARRIVED,
        loan,
        key=f"arrived:{loan.pk}",
        context={"hold_until": loan.hold_until},
    )


def request_expired(loan_id: int) -> None:
    loan = _loan(loan_id)
    deliver(
        NoticeKind.REQUEST_EXPIRED,
        loan,
        key=f"expired:{loan.pk}",
        context={"hold_until": loan.hold_until},
    )


def request_local_only(loan_id: int) -> None:
    """A request waiting for pickup was cancelled: the item is no longer lent."""
    loan = _loan(loan_id)
    deliver(
        NoticeKind.LOCAL_ONLY,
        loan,
        key=f"localonly:{loan.pk}",
        context={"was_in_line": False},
    )


def line_local_only(reservation_id: int) -> None:
    """A place in line was cancelled: the item is no longer lent (always sent)."""
    from apps.loans.models import Reservation

    reservation = Reservation.objects.select_related(
        "member", "library", "book", "issue__magazine"
    ).get(pk=reservation_id)
    member, library = reservation.member, reservation.library
    item = (
        reservation.book.title
        if reservation.book_id
        else (f"{reservation.issue.magazine.title} · {reservation.issue.label}")
    )
    key = f"localonly-line:{reservation.pk}:m"
    if Notice.objects.filter(key=key).exists():
        return
    mail.send(
        member.email,
        SUBJECTS[NoticeKind.LOCAL_ONLY],
        f"notifications/emails/{NoticeKind.LOCAL_ONLY}.txt",
        {
            "name": member.get_short_name(),
            "item": item,
            "library": library.brand_name,
            "was_in_line": True,
            "link": mail.app_link("/loans"),
        },
        language=member.language or None,
        subject_args={"item": item, "library": library.brand_name},
        button=BUTTONS["/loans"],
        library=library,
    )
    with contextlib.suppress(IntegrityError):
        Notice.objects.create(member=member, kind=NoticeKind.LOCAL_ONLY, key=key)


def deadline_moved(loan_id: int, old: str) -> None:
    """The library will be closed on a deadline, which moved to the next open day."""
    from datetime import date

    from apps.loans.models import LoanStatus

    loan = _loan(loan_id)
    pickup = loan.status == LoanStatus.REQUESTED
    new = loan.hold_until if pickup else loan.due_date
    deliver(
        NoticeKind.DEADLINE_MOVED,
        loan,
        key=f"moved:{loan.pk}:{new.isoformat()}",
        context={"old": date.fromisoformat(old), "new": new, "pickup": pickup},
    )


def returned(loan_id: int) -> None:
    """A receipt; with a fine, the fine email instead (always sent, also to the guardian)."""
    from apps.fines.services import brl
    from apps.loans.models import LoanStatus

    loan = _loan(loan_id)
    fine = getattr(loan, "fine", None)
    returned_at = timezone.localtime(loan.returned_at).date()
    if fine is None:
        deliver(
            NoticeKind.RETURNED,
            loan,
            key=f"returned:{loan.pk}",
            context={"returned_at": returned_at},
        )
        return
    deliver(
        NoticeKind.FINE_CHARGED,
        loan,
        key=f"fine_charged:{fine.pk}",
        fine=fine,
        path="/loans?tab=fines",
        context={
            "returned_at": returned_at,
            "lost": loan.status == LoanStatus.LOST,
            "amount": brl(fine.amount),
            "reason": fine_reason(fine),
        },
    )


def fine_reason(fine) -> str:
    from django.utils.translation import ngettext

    from apps.fines.models import FineReason

    if fine.reason == FineReason.LATE:
        return ngettext(
            "returned %(days)d day late", "returned %(days)d days late", fine.days_late
        ) % {"days": fine.days_late}
    return str(fine.get_reason_display()).lower()


def fine_closed(fine_id: int) -> None:
    """Paid (online confirmed or at the counter) or waived."""
    from apps.fines.models import Fine, FineStatus
    from apps.fines.services import brl

    fine = Fine.objects.select_related("loan").get(pk=fine_id)
    loan = _loan(fine.loan_id)
    if fine.status == FineStatus.WAIVED:
        kind, extra = NoticeKind.FINE_WAIVED, {"waive_reason": fine.waive_reason}
    else:
        kind, extra = NoticeKind.FINE_PAID, {"method": fine.get_payment_method_display()}
    deliver(
        kind,
        loan,
        key=f"{kind}:{fine.pk}",
        fine=fine,
        path="/loans?tab=fines",
        context={"amount": brl(fine.amount), **extra},
    )


def _deliver_block(kind: str, block_id: int) -> int:
    """Blocks are not about one loan: tell the member, and the guardian of a minor."""
    from apps.libraries.models import MemberBlock

    block = MemberBlock.objects.select_related("user__guardian", "library").get(pk=block_id)
    member, library = block.user, block.library
    recipients = [("m", member.email, member.get_short_name(), member.language, False)]
    guardian = getattr(member, "guardian", None)
    if guardian is not None and member.is_minor():
        name = guardian.full_name.split(" ")[0]
        recipients.append(("g", guardian.email, name, mail.DEFAULT_LANGUAGE, True))
    sent = 0
    for role, email, name, language, is_guardian in recipients:
        notice_key = f"{kind}:{block.pk}:{role}"
        if Notice.objects.filter(key=notice_key).exists():
            continue
        try:
            mail.send(
                email,
                SUBJECTS[kind],
                f"notifications/emails/{kind}.txt",
                {
                    "name": name,
                    "member": member.full_name,
                    "guardian": is_guardian,
                    "library": library.brand_name,
                    "reason": block.reason,
                    "ends_on": block.ends_on,
                    "link": mail.app_link("/login" if is_guardian else "/loans"),
                },
                language=language or None,
                subject_args={"library": library.brand_name},
                button=_("Open Hub dos Livros") if is_guardian else BUTTONS["/loans"],
                library=library,
            )
        except Exception:
            logger.exception("Could not send the %s email for block %s", kind, block.pk)
            continue
        with contextlib.suppress(IntegrityError):
            Notice.objects.create(
                member=member, kind=kind, key=notice_key, to_guardian=is_guardian, block=block
            )
        sent += 1
    return sent


def member_blocked(block_id: int) -> None:
    _deliver_block(NoticeKind.MEMBER_BLOCKED, block_id)


def member_unblocked(block_id: int) -> None:
    _deliver_block(NoticeKind.MEMBER_UNBLOCKED, block_id)


# Daily --------------------------------------------------------------------------------

REMINDER_DAYS = 28  # "a month has passed since the fine"
LEGAL_NOTICE_DAYS = 56  # 8 weeks


def send_daily(today: date | None = None) -> dict[str, int]:
    """Due-date warnings, weekly late reminders and the 4- and 8-week fine notices.
    Safe to run more than once a day; a missed day is caught up."""
    from apps.fines.models import Fine, FineStatus
    from apps.fines.services import brl, late_fee, replacement_value
    from apps.loans.models import Loan, LoanStatus

    today = today or timezone.localdate()
    counts = {
        kind: 0
        for kind in (
            NoticeKind.DUE_SOON,
            NoticeKind.DUE_TODAY,
            NoticeKind.OVERDUE,
            NoticeKind.FINE_REMINDER,
            NoticeKind.FINE_LEGAL,
        )
    }
    loans = Loan.objects.filter(status=LoanStatus.ACTIVE, due_date__isnull=False).select_related(
        "member__guardian", "library__loan_settings", "copy__book", "copy__issue__magazine"
    )
    for loan in loans.iterator(chunk_size=200):
        days_left = (loan.due_date - today).days
        due = loan.due_date.isoformat()
        can_renew = _can_renew(loan)
        if 1 <= days_left <= 2:
            counts[NoticeKind.DUE_SOON] += deliver(
                NoticeKind.DUE_SOON,
                loan,
                key=f"due_soon:{loan.pk}:{due}",
                context={"due_date": loan.due_date, "can_renew": can_renew},
            )
        elif days_left == 0:
            counts[NoticeKind.DUE_TODAY] += deliver(
                NoticeKind.DUE_TODAY,
                loan,
                key=f"due_today:{loan.pk}:{due}",
                context={"due_date": loan.due_date, "can_renew": can_renew},
            )
        elif days_left < 0:
            days_late = -days_left
            week = (days_late - 1) // 7  # day 1, 8, 15, ... (or the first run after them)
            counts[NoticeKind.OVERDUE] += deliver(
                NoticeKind.OVERDUE,
                loan,
                key=f"overdue:{loan.pk}:{due}:{week}",
                context={
                    "due_date": loan.due_date,
                    "days": days_late,
                    "fee": brl(late_fee(loan, today)[1]),
                    "cap": brl(replacement_value(loan.copy)),
                },
            )

    fines = Fine.objects.filter(status=FineStatus.OPEN).select_related("loan")
    for fine in fines.iterator(chunk_size=200):
        age = (today - timezone.localtime(fine.created_at).date()).days
        if age >= LEGAL_NOTICE_DAYS:
            kind = NoticeKind.FINE_LEGAL
        elif age >= REMINDER_DAYS:
            kind = NoticeKind.FINE_REMINDER
        else:
            continue
        counts[kind] += deliver(
            kind,
            _loan(fine.loan_id),
            key=f"{kind}:{fine.pk}",
            fine=fine,
            path="/loans?tab=fines",
            context={"amount": brl(fine.amount)},
        )
    return {str(kind): count for kind, count in counts.items()}


def _can_renew(loan) -> bool:
    from apps.loans.serializers import LoanSerializer

    try:
        return bool(LoanSerializer().get_can_renew(loan))
    except Exception:  # never block a reminder over this hint
        return False
