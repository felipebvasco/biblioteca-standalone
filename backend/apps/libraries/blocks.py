"""Members blocked by staff in one library.

A block works like unpaid fines: no requesting, renewing or joining waiting lines in that
library. Browsing, returning items and leaving the library are not affected. Any staff
member (worker, manager, owner) blocks with a required reason and an optional last day,
and any of them can lift it early. The member is told in the app and by email (the
guardian too, for members aged 15-17).
"""

from datetime import date

from django.db import transaction
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from .models import Library, LibraryMember, MemberBlock
from .services import RuleViolation

REASON_MAX = 500


def active_blocks(today: date | None = None):
    return MemberBlock.objects.filter(MemberBlock.active_q(today or timezone.localdate()))


def active_block(member, library: Library) -> MemberBlock | None:
    return active_blocks().filter(user=member, library=library).first()


def block_message(block: MemberBlock) -> str:
    if block.ends_on:
        text = _("The library blocked you until %(date)s. Reason: %(reason)s") % {
            "date": date_format(block.ends_on, "SHORT_DATE_FORMAT"),
            "reason": block.reason,
        }
    else:
        text = _("The library blocked you. Reason: %(reason)s") % {"reason": block.reason}
    return text


def check_not_blocked(member, library: Library) -> None:
    block = active_block(member, library)
    if block is not None:
        raise RuleViolation("blocked", block_message(block))


@transaction.atomic
def block_member(
    library: Library, member, *, by, reason: str, ends_on: date | None = None
) -> MemberBlock:
    # One active block at a time: serialize blocks of the same person in this library.
    membership = (
        LibraryMember.objects.select_for_update()
        .filter(library=library, user=member, is_active=True)
        .first()
    )
    if membership is None:
        raise RuleViolation("not_member", _("This person is not a member of this library."))
    if member.pk == by.pk:
        raise RuleViolation("self", _("You cannot block yourself."))
    reason = (reason or "").strip()
    if not reason:
        raise RuleViolation("reason_required", _("Say why the member is blocked."), "reason")
    if len(reason) > REASON_MAX:
        raise RuleViolation(
            "reason_too_long",
            _("Use at most %(count)d characters.") % {"count": REASON_MAX},
            "reason",
        )
    if ends_on is not None and ends_on < timezone.localdate():
        raise RuleViolation("ends_in_past", _("Choose today or a later date."), "ends_on")
    if active_block(member, library) is not None:
        raise RuleViolation("already_blocked", _("This member is already blocked."))
    block = MemberBlock.objects.create(
        library=library, user=member, reason=reason, ends_on=ends_on, created_by=by
    )
    from apps.notifications import notify

    notify.after_commit(notify.member_blocked, block.pk)
    return block


@transaction.atomic
def lift_block(block: MemberBlock, *, by) -> MemberBlock:
    block = MemberBlock.objects.select_for_update().get(pk=block.pk)
    if not active_blocks().filter(pk=block.pk).exists():
        raise RuleViolation("not_blocked", _("This block has already ended."))
    block.lifted_at = timezone.now()
    block.lifted_by = by
    block.save(update_fields=["lifted_at", "lifted_by"])

    # Places in line kept while blocked: hand them copies that are free now.
    from apps.loans import services as loans
    from apps.loans.models import Reservation, ReservationStatus

    waiting = Reservation.objects.filter(
        member=block.user, library=block.library, status=ReservationStatus.WAITING
    ).select_related("book", "issue__magazine")
    items = {reservation.item for reservation in waiting}
    if items:
        loans.lock_library(block.library)
    served = []
    for item in items:
        served += loans.allocate(item)
    transaction.on_commit(lambda: loans._record_served(served))

    from apps.notifications import notify

    notify.after_commit(notify.member_unblocked, block.pk)
    return block
