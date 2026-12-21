"""Fines: computed when an item comes back late, damaged or lost, then paid or waived.

Late fee: the item's replacement value spread over the rule's fine days (30 by default),
per calendar day late, at most the replacement value. A loan gets one charge: the highest of the
late fee and the damage or loss fee.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.libraries.services import RuleViolation

from .models import Fine, FineReason, FineStatus, PaymentMethod

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def brl(value: Decimal) -> str:
    """R$ 1.234,56"""
    text = f"{money(value):,.2f}"
    return "R$ " + text.replace(",", "_").replace(".", ",").replace("_", ".")


def replacement_value(copy, general=None) -> Decimal:
    """The item's own replacement value, or the library's default (from `general`, the
    library's LoanSettings, when the caller already has them)."""
    from apps.loans.services import settings_for

    item = copy.book if copy.book_id else copy.issue.magazine
    if item.replacement_value is not None:
        return money(item.replacement_value)
    return money((general or settings_for(copy.library_id)).default_replacement_value)


def late_fee(loan, on: date | None = None, general=None) -> tuple[int, Decimal]:
    """(days late, fee) if the item came back, or comes back, on the given day.
    `general`: the library's LoanSettings, to avoid reading them again for each loan."""
    if loan.due_date is None:
        return 0, Decimal("0.00")
    from apps.loans.rules import loan_rules

    days = max(0, ((on or timezone.localdate()) - loan.due_date).days)
    value = replacement_value(loan.copy, general)
    return days, money(min(value * days / loan_rules(loan, general).fine_days, value))


def charge_on_return(loan, *, damage_fee: Decimal | None, lost: bool) -> Fine | None:
    """Create the fine for a loan that just ended (returned or lost), if anything is owed."""
    days, late = late_fee(loan, timezone.localdate())
    if lost and damage_fee is None:
        damage_fee = replacement_value(loan.copy)
    damage = money(damage_fee or 0)
    amount = max(late, damage)
    if amount <= 0:
        return None
    if damage > late or (lost and damage == late):
        reason = FineReason.LOST if lost else FineReason.DAMAGE
    else:
        reason = FineReason.LATE
    return Fine.objects.create(
        library=loan.library,
        member=loan.member,
        loan=loan,
        reason=reason,
        days_late=days,
        late_fee=late,
        damage_fee=damage,
        amount=amount,
        billed_to_guardian=loan.member.is_minor(),
    )


def open_fines(member, library):
    """Unpaid fines: they block borrowing, renewing and joining lines."""
    return Fine.objects.filter(member=member, library=library, status=FineStatus.OPEN)


def unsettled_fines(member, library):
    """Unpaid or paid online but not yet confirmed: they block leaving the library."""
    return Fine.objects.filter(
        member=member, library=library, status__in=[FineStatus.OPEN, FineStatus.PENDING]
    )


def check_no_open_fines(member, library) -> None:
    total = open_fines(member, library).aggregate(total=Sum("amount"))["total"]
    if total:
        raise RuleViolation(
            "unpaid_fines",
            _("You have %(amount)s in unpaid fines. Pay them to borrow again.")
            % {"amount": brl(total)},
        )


def _notify_closed(fine: Fine) -> None:
    from apps.notifications import notify

    notify.after_commit(notify.fine_closed, fine.pk)


def _locked(fine: Fine) -> Fine:
    return Fine.objects.select_for_update().get(pk=fine.pk)


@transaction.atomic
def pay_online(fine: Fine) -> Fine:
    """Simulated online payment: waits for a worker to confirm it."""
    fine = _locked(fine)
    if fine.status != FineStatus.OPEN:
        raise RuleViolation("wrong_status", _("This fine is not waiting for payment."))
    fine.status = FineStatus.PENDING
    fine.payment_method = PaymentMethod.ONLINE
    fine.paid_at = timezone.now()
    fine.save(update_fields=["status", "payment_method", "paid_at"])
    return fine


@transaction.atomic
def confirm_online(fine: Fine, *, by) -> Fine:
    fine = _locked(fine)
    if fine.status != FineStatus.PENDING:
        raise RuleViolation("wrong_status", _("This fine has no online payment to confirm."))
    fine.status = FineStatus.PAID
    fine.handled_by = by
    fine.closed_at = timezone.now()
    fine.save(update_fields=["status", "handled_by", "closed_at"])
    _notify_closed(fine)
    return fine


@transaction.atomic
def pay_at_counter(fine: Fine, *, by, method: str) -> Fine:
    fine = _locked(fine)
    if fine.status != FineStatus.OPEN:
        raise RuleViolation("wrong_status", _("This fine is not waiting for payment."))
    now = timezone.now()
    fine.status = FineStatus.PAID
    fine.payment_method = method
    fine.paid_at = now
    fine.handled_by = by
    fine.closed_at = now
    fine.save(update_fields=["status", "payment_method", "paid_at", "handled_by", "closed_at"])
    _notify_closed(fine)
    return fine


@transaction.atomic
def waive(fine: Fine, *, by, reason: str) -> Fine:
    fine = _locked(fine)
    if fine.status not in (FineStatus.OPEN, FineStatus.PENDING):
        raise RuleViolation("wrong_status", _("This fine is already closed."))
    fine.status = FineStatus.WAIVED
    fine.handled_by = by
    fine.waive_reason = reason
    fine.closed_at = timezone.now()
    fine.save(update_fields=["status", "handled_by", "waive_reason", "closed_at"])
    _notify_closed(fine)
    return fine
