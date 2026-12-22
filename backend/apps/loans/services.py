"""Loan rules: request in the app, pick up at the counter, renew online, return.

Waiting lines (reservations): when no copy is free a member joins the line for the title.
`allocate()` hands free copies to the line in order and runs whenever a copy may have
become free (return, cancelled or expired request, copies added or repaired) and before
any direct request, so nobody jumps the line.
"""

import logging

from django.db import models, transaction
from django.db.models import F
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from apps.catalog.models import Book, ConditionSource, Copy, CopyCondition, Issue
from apps.catalog.serializers import is_age_restricted
from apps.catalog.services import record_condition
from apps.libraries.models import Library, LibraryMember
from apps.libraries.services import RuleViolation

from .dates import add_days
from .models import (
    Loan,
    LoanSettings,
    LoanStatus,
    Reservation,
    ReservationEnd,
    ReservationStatus,
    open_loan_q,
)
from .rules import loan_rules, rules_for

logger = logging.getLogger(__name__)


def settings_for(library: Library) -> LoanSettings:
    from .rules import general_rules

    return general_rules(library)


def open_loans(member, library: Library):
    return Loan.objects.filter(member=member, library=library).filter(open_loan_q())


def overdue_loans(member, library: Library):
    return Loan.objects.filter(
        member=member,
        library=library,
        status=LoanStatus.ACTIVE,
        due_date__lt=timezone.localdate(),
    )


def is_member(member, library: Library) -> bool:
    return LibraryMember.objects.filter(library=library, user=member, is_active=True).exists()


def _check_member_can_borrow(member, library: Library, rules: LoanSettings) -> None:
    if not is_member(member, library):
        raise RuleViolation("not_member", _("Become a member to borrow from the library."))
    if overdue_loans(member, library).exists():
        raise RuleViolation(
            "overdue",
            _("Return your overdue items first. Then you can borrow and renew again."),
        )
    from apps.fines.services import check_no_open_fines
    from apps.libraries.blocks import check_not_blocked

    check_not_blocked(member, library)
    check_no_open_fines(member, library)
    if open_loans(member, library).count() >= rules.max_active:
        raise RuleViolation(
            "limit_reached",
            _(
                "You already have %(count)d items borrowed or waiting for pickup, "
                "this library's limit."
            )
            % {"count": rules.max_active},
        )


def item_parts(item: Book | Issue):
    """(library, the record carrying the age rating, still in the catalog?, its copies)."""
    if isinstance(item, Issue):
        magazine = item.magazine
        active = item.is_active and magazine.is_active
        return magazine.library, magazine, active, Copy.objects.filter(issue=item)
    return item.library, item, item.is_active, Copy.objects.filter(book=item)


def item_of_copy(copy: Copy) -> Book | Issue:
    return copy.book if copy.book_id else copy.issue


def _item_filter(item: Book | Issue) -> dict:
    return {"issue": item} if isinstance(item, Issue) else {"book": item}


def lock_library(library: Library) -> None:
    """Serialize everything that hands out copies in a library (requests, the lines).
    FOR NO KEY UPDATE: it waits only for other holders of this lock, never blocks the
    inserts that reference the library (loans, audit events take FOR KEY SHARE)."""
    Library.objects.select_for_update(no_key=True).get(pk=library.pk)


def free_copies(copies):
    return (
        copies.filter(is_active=True, condition=CopyCondition.GOOD)
        .exclude(pk__in=Loan.objects.filter(open_loan_q()).values("copy_id"))
        .order_by("registration_number")
    )


def waiting_line(item: Book | Issue):
    return Reservation.objects.filter(status=ReservationStatus.WAITING, **_item_filter(item))


def local_only_violation() -> RuleViolation:
    return RuleViolation(
        "local_only", _("This item is for reading at the library only: it is not lent.")
    )


def borrow_block(member, item: Book | Issue, member_checks: dict | None = None):
    """Why the member cannot borrow the item right now (a RuleViolation), or None.
    `member_checks`: a dict kept by the caller so that listing many items of one member
    runs the member's checks (overdue, fines, blocks, limit) once."""
    library, rated, _active, _copies = item_parts(item)
    if rules_for(item).local_only:
        return local_only_violation()
    if is_age_restricted(member, rated):
        return RuleViolation("age_restricted", _("This item is not available for your age."))
    key = (member.pk, library.pk)
    if member_checks is not None and key in member_checks:
        return member_checks[key]
    try:
        _check_member_can_borrow(member, library, settings_for(library))
        block = None
    except RuleViolation as exc:
        block = exc
    if member_checks is not None:
        member_checks[key] = block
    return block


def _hold(member, library: Library, copy: Copy, rules: LoanSettings) -> Loan:
    return Loan.objects.create(
        library=library,
        member=member,
        copy=copy,
        hold_until=add_days(timezone.localdate(), rules.pickup_days, library),
    )


def allocate(item: Book | Issue) -> list[Reservation]:
    """Hold free copies for the people in line, in order. Call with the library locked.

    Whoever cannot borrow right now is skipped and keeps their place; whoever left the
    library loses it. Returns the reservations that got a copy.
    """
    library, _rated, active, copies = item_parts(item)
    line = waiting_line(item).select_related("member").order_by("created_at", "id")
    now = timezone.now()
    if not active:
        line.update(
            status=ReservationStatus.CANCELLED,
            closed_at=now,
            end_reason=ReservationEnd.UNAVAILABLE,
        )
        return []
    if rules_for(item).local_only:
        return []  # its line was cancelled when it became local-only (cancel_local_only)
    rules = settings_for(library)
    served = []
    for reservation in line:
        copy = free_copies(copies).first()
        if copy is None:
            break
        member = reservation.member
        if not is_member(member, library):
            reservation.status = ReservationStatus.CANCELLED
            reservation.closed_at = now
            reservation.end_reason = ReservationEnd.LEFT_LIBRARY
            reservation.save(update_fields=["status", "closed_at", "end_reason"])
            continue
        if borrow_block(member, item) is not None:
            continue  # skipped for now, keeps their place
        loan = open_loans(member, library).filter(copy__in=copies).first()
        if loan is None:
            loan = _hold(member, library, copy, rules)
        reservation.status = ReservationStatus.FULFILLED
        reservation.loan = loan
        reservation.closed_at = now
        reservation.save(update_fields=["status", "loan", "closed_at"])
        served.append(reservation)
    return served


def _record_served(served: list[Reservation]) -> None:
    from apps.audit.log import record
    from apps.audit.models import Action
    from apps.notifications import notify

    for reservation in served:
        notify.after_commit(notify.line_arrived, reservation.loan_id)
        record(
            Action.RESERVATION_FULFILLED,
            actor=None,  # automatic (a return, a new copy, a lapsed hold): shown as "Sistema"
            library=reservation.library,
            target=reservation,
            loan=reservation.loan_id,
        )


def offer_free_copies(*items: Book | Issue) -> list[Reservation]:
    """Run the lines of these items after a copy may have become free (own transaction)."""
    served: list[Reservation] = []
    with transaction.atomic():
        for item in items:
            lock_library(item_parts(item)[0])
            served += allocate(item)
    _record_served(served)
    return served


def _after_release(copy: Copy, member, library: Library) -> None:
    """A copy is free and/or the member has a free slot: serve the affected lines."""
    items = {item_of_copy(copy)}
    for reservation in Reservation.objects.filter(
        member=member, library=library, status=ReservationStatus.WAITING
    ).select_related("book", "issue__magazine"):
        items.add(reservation.item)
    served = []
    for item in items:
        served += allocate(item)
    transaction.on_commit(lambda: _record_served(served))


@transaction.atomic
def request_loan(member, item: Book | Issue) -> Loan:
    """Hold an available copy for the member until the end of the pickup window."""
    library, rated, active, copies = item_parts(item)
    # Lock the library: concurrent requests for its last copy are served one at a time.
    lock_library(library)
    rules = settings_for(library)
    if not active:
        raise RuleViolation("unavailable", _("This item is no longer in the catalog."))
    if rules_for(item, rules).local_only:
        raise local_only_violation()
    if is_age_restricted(member, rated):
        raise RuleViolation("age_restricted", _("This item is not available for your age."))
    _check_member_can_borrow(member, library, rules)

    if open_loans(member, library).filter(copy__in=copies).exists():
        raise RuleViolation(
            "already_borrowed", _("You already have this item borrowed or waiting for pickup.")
        )
    # The people in line come first.
    served = allocate(item)
    transaction.on_commit(lambda: _record_served(served))
    held = open_loans(member, library).filter(copy__in=copies).first()
    if held is not None:  # they were in line themselves
        return held
    copy = free_copies(copies).first()
    if copy is None:
        raise RuleViolation("no_copy", _("No copy is available right now."))
    from apps.notifications import notify

    loan = _hold(member, library, copy, rules)
    notify.after_commit(notify.request_ready, loan.pk)
    return loan


@transaction.atomic
def reserve(member, item: Book | Issue) -> Reservation:
    """Join the line for an item with no copy free."""
    library, rated, active, copies = item_parts(item)
    lock_library(library)
    rules = settings_for(library)
    if not active:
        raise RuleViolation("unavailable", _("This item is no longer in the catalog."))
    if rules_for(item, rules).local_only:
        raise local_only_violation()
    if is_age_restricted(member, rated):
        raise RuleViolation("age_restricted", _("This item is not available for your age."))
    if not is_member(member, library):
        raise RuleViolation("not_member", _("Become a member to borrow from the library."))
    if overdue_loans(member, library).exists():
        raise RuleViolation(
            "overdue",
            _("Return your overdue items first. Then you can borrow and renew again."),
        )
    from apps.fines.services import check_no_open_fines
    from apps.libraries.blocks import check_not_blocked

    check_not_blocked(member, library)
    check_no_open_fines(member, library)
    if open_loans(member, library).filter(copy__in=copies).exists():
        raise RuleViolation(
            "already_borrowed", _("You already have this item borrowed or waiting for pickup.")
        )
    if waiting_line(item).filter(member=member).exists():
        raise RuleViolation("already_in_line", _("You are already in line for this item."))
    if rules.max_reservations == 0:
        raise RuleViolation("reservations_off", _("This library does not take reservations."))
    waiting = Reservation.objects.filter(
        member=member, library=library, status=ReservationStatus.WAITING
    ).count()
    if waiting >= rules.max_reservations:
        raise RuleViolation(
            "reservation_limit",
            _("You are already in %(count)d lines, this library's limit.")
            % {"count": rules.max_reservations},
        )
    served = allocate(item)
    transaction.on_commit(lambda: _record_served(served))
    if free_copies(copies).exists():
        raise RuleViolation("copy_available", _("A copy is available: request the loan instead."))
    reservation = Reservation.objects.create(member=member, library=library, **_item_filter(item))
    LibraryMember.objects.filter(library=library, user=member).update(
        reservations_total=F("reservations_total") + 1
    )
    return reservation


@transaction.atomic
def cancel_reservation(reservation: Reservation, reason: str) -> Reservation:
    reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)
    if reservation.status != ReservationStatus.WAITING:
        raise RuleViolation("wrong_status", _("You are no longer in this line."))
    reservation.status = ReservationStatus.CANCELLED
    reservation.closed_at = timezone.now()
    reservation.end_reason = reason
    reservation.save(update_fields=["status", "closed_at", "end_reason"])
    return reservation


def position_in_line(reservation: Reservation) -> int:
    ahead = waiting_line(reservation.item).filter(
        models.Q(created_at__lt=reservation.created_at)
        | models.Q(created_at=reservation.created_at, id__lt=reservation.id)
    )
    return ahead.count() + 1


def _get_open(loan_id: int, library: Library, status: str) -> Loan:
    loan = (
        Loan.objects.select_for_update()
        .select_related("copy")
        .filter(pk=loan_id, library=library)
        .first()
    )
    if loan is None:
        raise Loan.DoesNotExist
    # A request past its window no longer holds the copy (open_loan_q); the daily command
    # marks it expired. Not saved here: the error would roll the change back anyway.
    if loan.status == LoanStatus.REQUESTED and loan.hold_until < timezone.localdate():
        raise RuleViolation("expired", _("This request was not picked up in time and has expired."))
    if loan.status != status:
        raise RuleViolation("wrong_status", _("This loan can no longer be changed this way."))
    return loan


@transaction.atomic
def confirm_pickup(loan_id: int, library: Library, *, by, condition: str, notes: str = "") -> Loan:
    loan = _get_open(loan_id, library, LoanStatus.REQUESTED)
    rules = rules_for(item_of_copy(loan.copy))
    today = timezone.localdate()
    loan.status = LoanStatus.ACTIVE
    loan.picked_up_at = timezone.now()
    loan.picked_up_by = by
    loan.due_date = add_days(today, rules.loan_days, library)
    # Later rule changes apply only to new loans.
    loan.rule_loan_days = rules.loan_days
    loan.rule_renewals = rules.renewals_allowed
    loan.rule_fine_days = rules.fine_days
    loan.save(
        update_fields=[
            "status",
            "picked_up_at",
            "picked_up_by",
            "due_date",
            "rule_loan_days",
            "rule_renewals",
            "rule_fine_days",
        ]
    )
    LibraryMember.objects.filter(library=library, user_id=loan.member_id).update(
        loans_total=F("loans_total") + 1, last_loan_at=loan.picked_up_at
    )
    record_condition(
        loan.copy, condition, source=ConditionSource.PICKUP, by=by, loan=loan, notes=notes
    )
    return loan


@transaction.atomic
def renew(loan_id: int, member) -> Loan:
    """Members renew online, before the due date (on the due date itself is fine)."""
    loan = (
        Loan.objects.select_for_update(of=("self",))
        .select_related("copy__book", "copy__issue")
        .filter(pk=loan_id, member=member)
        .first()
    )
    if loan is None:
        raise Loan.DoesNotExist
    if loan.status != LoanStatus.ACTIVE:
        raise RuleViolation("wrong_status", _("Only items on loan can be renewed."))
    rules = loan_rules(loan)
    if loan.is_overdue:
        raise RuleViolation(
            "past_due",
            _("The due date has passed: return the item to the library. It can be borrowed again."),
        )
    if overdue_loans(member, loan.library).exists():
        raise RuleViolation(
            "overdue",
            _("Return your overdue items first. Then you can borrow and renew again."),
        )
    from apps.fines.services import check_no_open_fines
    from apps.libraries.blocks import check_not_blocked

    check_not_blocked(member, loan.library)
    check_no_open_fines(member, loan.library)
    if waiting_line(item_of_copy(loan.copy)).exists():
        raise RuleViolation(
            "reserved",
            _("Someone is waiting for this item, so it cannot be renewed. Return it by %(date)s.")
            % {"date": date_format(loan.due_date, "SHORT_DATE_FORMAT")},
        )
    if loan.renewals >= rules.renewals_allowed:
        raise RuleViolation(
            "no_renewals_left",
            _("This loan cannot be renewed again. Return it by %(date)s.")
            % {"date": date_format(loan.due_date, "SHORT_DATE_FORMAT")},
        )
    loan.renewals += 1
    loan.due_date = add_days(loan.due_date, rules.loan_days, loan.library)
    loan.save(update_fields=["renewals", "due_date"])
    return loan


def cancel_local_only(items) -> tuple[int, int]:
    """Items that just became reading-at-the-library-only: cancel the requests waiting for
    pickup and the lines, telling each person. Loans already picked up go on until returned.
    Returns (requests cancelled, places in line cancelled). Call inside a transaction."""
    from apps.notifications import notify

    now = timezone.now()
    requests = lines = 0
    for item in items:
        library = item_parts(item)[0]
        lock_library(library)
        for loan in Loan.objects.filter(
            status=LoanStatus.REQUESTED, copy__in=item_parts(item)[3]
        ).select_for_update():
            loan.status = LoanStatus.CANCELLED
            loan.closed_at = now
            loan.save(update_fields=["status", "closed_at"])
            notify.after_commit(notify.request_local_only, loan.pk)
            requests += 1
        for reservation in waiting_line(item).select_for_update():
            reservation.status = ReservationStatus.CANCELLED
            reservation.closed_at = now
            reservation.end_reason = ReservationEnd.LOCAL_ONLY
            reservation.save(update_fields=["status", "closed_at", "end_reason"])
            notify.after_commit(notify.line_local_only, reservation.pk)
            lines += 1
    return requests, lines


def deadlines_on_closed_days(library: Library, start=None, end=None):
    """Open loans and requests whose deadline falls on a day the library is now closed:
    [(loan, current deadline, next open day)]. Only from today on; optionally within
    [start, end] (to warn before a closure is added)."""
    from apps.libraries.schedule import calendar, next_open_day

    today = timezone.localdate()
    loans = Loan.objects.filter(library=library).filter(
        models.Q(status=LoanStatus.ACTIVE, due_date__gte=today)
        | models.Q(status=LoanStatus.REQUESTED, hold_until__gte=today)
    )
    cal = calendar(library, today, 400)
    moves = []
    for loan in loans.select_related("member"):
        deadline = loan.due_date if loan.status == LoanStatus.ACTIVE else loan.hold_until
        if start and not (start <= deadline <= (end or start)):
            continue
        if not cal.day(deadline).is_open:
            moves.append((loan, deadline, next_open_day(library, deadline, cal)))
    return moves


def move_deadlines(library: Library) -> int:
    """After the schedule changed: deadlines on days now closed move to the next open day
    (never earlier), and each person is emailed the new date. Returns how many moved."""
    from apps.notifications import notify

    moved = 0
    for loan, old, new in deadlines_on_closed_days(library):
        if new <= old:
            continue
        if loan.status == LoanStatus.ACTIVE:
            loan.due_date = new
            loan.save(update_fields=["due_date"])
        else:
            loan.hold_until = new
            loan.save(update_fields=["hold_until"])
        notify.after_commit(notify.deadline_moved, loan.pk, old.isoformat())
        moved += 1
    return moved


def local_only_impact(items) -> tuple[int, int]:
    """(requests waiting for pickup, people in line) that cancel_local_only would cancel."""
    requests = lines = 0
    for item in items:
        requests += Loan.objects.filter(
            status=LoanStatus.REQUESTED, copy__in=item_parts(item)[3]
        ).count()
        lines += waiting_line(item).count()
    return requests, lines


@transaction.atomic
def register_return(
    loan_id: int,
    library: Library,
    *,
    by,
    condition: str,
    notes: str = "",
    charge=None,
) -> Loan:
    """The item came back, or is registered as lost (condition "lost"). Charges the fine:
    the highest of the late fee and the damage or loss fee (`charge`, set by staff)."""
    from apps.fines.services import charge_on_return

    lock_library(library)
    loan = _get_open(loan_id, library, LoanStatus.ACTIVE)
    lost = condition == CopyCondition.LOST
    loan.status = LoanStatus.LOST if lost else LoanStatus.RETURNED
    loan.returned_at = timezone.now()
    loan.returned_by = by
    loan.save(update_fields=["status", "returned_at", "returned_by"])
    record_condition(
        loan.copy, condition, source=ConditionSource.RETURN, by=by, loan=loan, notes=notes
    )
    damage_fee = charge if condition in (CopyCondition.DAMAGED, CopyCondition.LOST) else None
    charge_on_return(loan, damage_fee=damage_fee, lost=lost)
    _after_release(loan.copy, loan.member, library)
    from apps.notifications import notify

    notify.after_commit(notify.returned, loan.pk)
    return loan


@transaction.atomic
def cancel_request(loan: Loan) -> Loan:
    lock_library(loan.library)
    loan = Loan.objects.select_for_update().select_related("copy", "member").get(pk=loan.pk)
    if loan.status != LoanStatus.REQUESTED:
        raise RuleViolation("wrong_status", _("Only requests waiting for pickup can be cancelled."))
    loan.status = LoanStatus.CANCELLED
    loan.closed_at = timezone.now()
    loan.save(update_fields=["status", "closed_at"])
    _after_release(loan.copy, loan.member, loan.library)
    return loan


@transaction.atomic
def release_member(member, library: Library) -> tuple[int, int]:
    """Before leaving a library: cancel requests waiting for pickup and places in line.

    Returns (requests cancelled, reservations cancelled). Items on loan block leaving and
    are checked by the caller.
    """
    lock_library(library)
    now = timezone.now()
    requests = list(
        open_loans(member, library).filter(status=LoanStatus.REQUESTED).select_related("copy")
    )
    for loan in requests:
        loan.status = LoanStatus.CANCELLED
        loan.closed_at = now
        loan.save(update_fields=["status", "closed_at"])
    reservations = Reservation.objects.filter(
        member=member, library=library, status=ReservationStatus.WAITING
    ).update(
        status=ReservationStatus.CANCELLED, closed_at=now, end_reason=ReservationEnd.LEFT_LIBRARY
    )
    served = []
    for item in {item_of_copy(loan.copy) for loan in requests}:
        served += allocate(item)
    transaction.on_commit(lambda: _record_served(served))
    return len(requests), reservations


def expire_requests() -> int:
    """Mark requests past their pickup window as not picked up, then serve the lines
    (daily command). Expired requests already freed their copies at midnight."""
    from apps.notifications import notify

    expired = Loan.objects.filter(status=LoanStatus.REQUESTED, hold_until__lt=timezone.localdate())
    ids = list(expired.values_list("pk", flat=True))
    count = Loan.objects.filter(pk__in=ids, status=LoanStatus.REQUESTED).update(
        status=LoanStatus.EXPIRED, closed_at=timezone.now()
    )
    for loan_id in ids:
        notify.after_commit(notify.request_expired, loan_id)
    waiting = Reservation.objects.filter(status=ReservationStatus.WAITING).select_related(
        "book__library", "issue__magazine__library"
    )
    items = {reservation.item for reservation in waiting}
    for item in items:
        try:
            offer_free_copies(item)
        except Exception:  # one broken line must not stop the others
            logger.exception("Could not serve the waiting line of %s", item)
    return count
