"""Data-subject rights (LGPD Art. 18): a copy of one's data and account deletion.

Deletion has a grace period: the account is deactivated at once and anonymized by the
daily `anonymize_deleted_accounts` job after DELETION_GRACE_DAYS, unless the person logs in
again before that (which cancels it).
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import DELETION_GRACE_DAYS, Guardian, User


class DeletionBlocked(Exception):
    def __init__(self, blockers: list[dict]):
        super().__init__("deletion blocked")
        self.blockers = blockers


def deletion_blockers(user: User) -> list[dict]:
    """What must be settled before the account can be deleted, per library.

    Items on loan and unpaid fines (or online payments not confirmed yet) are kept for the
    library; staff roles must be removed by the library first, so no library is left
    without its people.
    """
    from apps.fines.models import Fine, FineStatus
    from apps.libraries.access import active_staff_roles
    from apps.loans.models import Loan, LoanStatus

    blockers: list[dict] = []
    loans = (
        Loan.objects.filter(member=user, status=LoanStatus.ACTIVE)
        .select_related("library")
        .order_by("library__name")
    )
    for loan in loans:
        blockers.append(
            {"code": "open_loan", "library": loan.library.name, "count": 1, "amount": None}
        )
    fines = (
        Fine.objects.filter(member=user, status__in=[FineStatus.OPEN, FineStatus.PENDING])
        .select_related("library")
        .order_by("library__name")
    )
    for fine in fines:
        blockers.append(
            {
                "code": "unpaid_fine",
                "library": fine.library.name,
                "count": 1,
                "amount": str(fine.amount),
            }
        )
    for role in active_staff_roles(user).select_related("library").order_by("library__name"):
        blockers.append(
            {
                "code": "staff_role",
                "library": role.library.name,
                "role": role.role,
                "count": 1,
                "amount": None,
            }
        )
    if user.is_superuser:
        blockers.append({"code": "platform_admin", "library": "", "count": 1, "amount": None})
    return _merge(blockers)


def _merge(blockers: list[dict]) -> list[dict]:
    """One line per kind and library, with the count (and the total of the fines)."""
    merged: dict[tuple, dict] = {}
    for b in blockers:
        key = (b["code"], b["library"], b.get("role"))
        if key in merged:
            merged[key]["count"] += 1
            if b["amount"] is not None:
                total = float(merged[key]["amount"]) + float(b["amount"])
                merged[key]["amount"] = f"{total:.2f}"
        else:
            merged[key] = dict(b)
    return list(merged.values())


def deletion_date(user: User):
    """When the personal data will be anonymized (local date)."""
    return timezone.localdate(user.deletion_requested_at + timedelta(days=DELETION_GRACE_DAYS))


@transaction.atomic
def request_deletion(user: User) -> None:
    """Deactivate the account now. Requests waiting for pickup and places in line are
    cancelled; memberships end and come back if the deletion is cancelled."""
    from apps.libraries.access import active_memberships
    from apps.loans.services import release_member

    user = User.objects.select_for_update().get(pk=user.pk)
    blockers = deletion_blockers(user)
    if blockers:
        raise DeletionBlocked(blockers)
    now = timezone.now()
    for membership in active_memberships(user).select_related("library"):
        release_member(user, membership.library)
        membership.is_active = False
        # The same instant as the request: how cancelling finds the memberships to restore.
        membership.left_at = now
        membership.save(update_fields=["is_active", "left_at"])
    user.deletion_requested_at = now
    user.is_active = False
    user.pending_email = ""
    user.save(update_fields=["deletion_requested_at", "is_active", "pending_email"])
    _end_sessions(user)


@transaction.atomic
def cancel_deletion(user: User) -> None:
    """Logging in during the grace period: the account and its memberships come back."""
    from apps.libraries.models import LibraryMember

    LibraryMember.objects.filter(
        user=user, is_active=False, left_at=user.deletion_requested_at
    ).update(is_active=True, left_at=None)
    user.deletion_requested_at = None
    user.is_active = True
    user.save(update_fields=["deletion_requested_at", "is_active"])


def _end_sessions(user: User) -> None:
    """Log the person out everywhere (other browsers and devices too)."""
    from django.contrib.sessions.models import Session

    for session in Session.objects.filter(expire_date__gt=timezone.now()).iterator():
        if str(session.get_decoded().get("_auth_user_id")) == str(user.pk):
            session.delete()


def due_for_anonymization(now=None):
    cutoff = (now or timezone.now()) - timedelta(days=DELETION_GRACE_DAYS)
    return User.objects.filter(
        deletion_requested_at__lte=cutoff, anonymized_at__isnull=True, is_active=False
    )


@transaction.atomic
def anonymize(user: User) -> None:
    """Erase what identifies the person. Loans, fines and consents stay, now anonymous, for
    the libraries' history and statistics; audit events keep their legal retention."""
    from apps.libraries.models import LibraryCard
    from apps.notifications.models import Notice
    from apps.privacy.models import OPEN_STATUSES, DataRequest, DataRequestUpdate
    from apps.privacy.models import RequestStatus as DataRequestStatus

    now = timezone.now()
    if user.photo:
        user.photo.delete(save=False)
    Guardian.objects.filter(minor=user).delete()
    Notice.objects.filter(member=user).delete()
    LibraryCard.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=now)
    # Data requests: what was written may identify the person (answers to access requests
    # list their data). Open ones are closed: nobody is left to answer. The status history
    # and the audit log keep the proof that each request was handled.
    still_open = list(DataRequest.objects.filter(member=user, status__in=OPEN_STATUSES))
    DataRequest.objects.filter(pk__in=[r.pk for r in still_open]).update(
        status=DataRequestStatus.REFUSED, closed_at=now
    )
    DataRequestUpdate.objects.bulk_create(
        DataRequestUpdate(request=r, status=DataRequestStatus.REFUSED) for r in still_open
    )
    DataRequest.objects.filter(member=user).update(description="", draft_answer="", answer="")
    # CPF and email must stay unique: placeholders that can never be real ones.
    user.cpf = f"X{user.pk:010d}"
    user.email = f"excluido-{user.pk}@anonimo.invalid"
    user.full_name = _("Deleted account")
    for field in (
        "phone",
        "cep",
        "street",
        "number",
        "complement",
        "neighborhood",
        "city",
        "state",
        "pending_email",
    ):
        setattr(user, field, "")
    user.birth_date = None
    user.photo = ""
    user.photo_consent_at = None
    user.email_reminders = False
    user.set_unusable_password()
    user.anonymized_at = now
    user.save()


# --- Copy of one's data --------------------------------------------------------------------


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def export_data(user: User) -> dict:
    """Everything kept about the person, as plain data (keys in English, for portability)."""
    from apps.audit.models import AuditEvent
    from apps.fines.models import Fine
    from apps.legal.models import Consent
    from apps.libraries.models import (
        LibraryCard,
        LibraryMember,
        LibraryStaff,
        MemberBlock,
        MembershipRequest,
    )
    from apps.loans.models import Loan, Reservation
    from apps.notifications.notify import item_label
    from apps.privacy.models import DataRequest, LibraryPolicyConsent

    guardian = Guardian.objects.filter(minor=user).first()

    def reservation_item(r: Reservation) -> str:
        if r.book_id:
            return r.book.title
        return f"{r.issue.magazine.title} · {r.issue.label}"

    return {
        "generated_at": timezone.now().isoformat(),
        "account": {
            "cpf": user.cpf,
            "full_name": user.full_name,
            "email": user.email,
            "email_verified_at": _iso(user.email_verified_at),
            "pending_email": user.pending_email or None,
            "birth_date": _iso(user.birth_date),
            "phone": user.phone,
            "address": {
                "cep": user.cep,
                "street": user.street,
                "number": user.number,
                "complement": user.complement,
                "neighborhood": user.neighborhood,
                "city": user.city,
                "state": user.state,
            },
            "language": user.language or "pt-br",
            "email_reminders": user.email_reminders,
            "has_card_photo": bool(user.photo),
            "photo_consent_at": _iso(user.photo_consent_at),
            "date_joined": _iso(user.date_joined),
        },
        "guardian": (
            {
                "full_name": guardian.full_name,
                "cpf": guardian.cpf,
                "phone": guardian.phone,
                "email": guardian.email,
                "relationship": guardian.relationship,
            }
            if guardian
            else None
        ),
        "memberships": [
            {
                "library": m.library.name,
                "active": m.is_active,
                "joined_at": _iso(m.joined_at),
                "left_at": _iso(m.left_at),
            }
            for m in LibraryMember.objects.filter(user=user).select_related("library")
        ],
        "membership_requests": [
            {
                "library": r.library.name,
                "status": r.status,
                "requested_at": _iso(r.created_at),
                "decided_at": _iso(r.decided_at),
                "reason_for_refusal": r.rejection_reason or None,
            }
            for r in MembershipRequest.objects.filter(user=user).select_related("library")
        ],
        "staff_roles": [
            {"library": s.library.name, "role": s.role, "active": s.is_active}
            for s in LibraryStaff.objects.filter(user=user).select_related("library")
        ],
        "library_cards": [
            {
                "library": c.library.name,
                "number": c.number,
                "created_at": _iso(c.created_at),
                "revoked_at": _iso(c.revoked_at),
            }
            for c in LibraryCard.objects.filter(user=user).select_related("library")
        ],
        "loans": [
            {
                "library": loan.library.name,
                "item": item_label(loan),
                "status": loan.status,
                "requested_at": _iso(loan.requested_at),
                "picked_up_at": _iso(loan.picked_up_at),
                "due_date": _iso(loan.due_date),
                "renewals": loan.renewals,
                "returned_at": _iso(loan.returned_at),
            }
            for loan in Loan.objects.filter(member=user)
            .select_related("library", "copy__book", "copy__issue__magazine")
            .order_by("-requested_at")
        ],
        "waiting_lines": [
            {
                "library": r.library.name,
                "item": reservation_item(r),
                "status": r.status,
                "joined_at": _iso(r.created_at),
                "closed_at": _iso(r.closed_at),
            }
            for r in Reservation.objects.filter(member=user)
            .select_related("library", "book", "issue__magazine")
            .order_by("-created_at")
        ],
        "fines": [
            {
                "library": f.library.name,
                "reason": f.reason,
                "amount": str(f.amount),
                "status": f.status,
                "charged_at": _iso(f.created_at),
                "paid_at": _iso(f.paid_at),
                "payment_method": f.payment_method or None,
                "reason_for_waiving": f.waive_reason or None,
                "billed_to_guardian": f.billed_to_guardian,
            }
            for f in Fine.objects.filter(member=user)
            .select_related("library")
            .order_by("-created_at")
        ],
        "blocks": [
            {
                "library": b.library.name,
                "reason": b.reason,
                "blocked_at": _iso(b.created_at),
                "ends_on": _iso(b.ends_on),
                "lifted_at": _iso(b.lifted_at),
            }
            for b in MemberBlock.objects.filter(user=user).select_related("library")
        ],
        "terms_accepted": [
            {
                "document": c.document.kind,
                "version": c.document.version,
                "accepted_at": _iso(c.accepted_at),
                "ip_address": c.ip_address,
            }
            for c in Consent.objects.filter(user=user)
            .select_related("document")
            .order_by("accepted_at")
        ],
        "library_policies_accepted": [
            {
                "library": c.policy.library.name,
                "version": c.policy.version,
                "accepted_at": _iso(c.accepted_at),
                "ip_address": c.ip_address,
            }
            for c in LibraryPolicyConsent.objects.filter(user=user)
            .select_related("policy__library")
            .order_by("accepted_at")
        ],
        "data_requests": [
            {
                "library": r.library.name,
                "kind": r.kind,
                "description": r.description,
                "status": r.status,
                "requested_at": _iso(r.created_at),
                "answer_due_on": _iso(r.due_on),
                "answer": r.answer or None,
                "closed_at": _iso(r.closed_at),
            }
            for r in DataRequest.objects.filter(member=user)
            .select_related("library")
            .order_by("-created_at")
        ],
        # Access records kept by law (Marco Civil da Internet, Art. 15): the person's own logins.
        "access_log": [
            {"at": _iso(e.created_at), "action": e.action, "ip_address": e.ip_address}
            for e in AuditEvent.objects.filter(actor=user, action__startswith="auth.").order_by(
                "-created_at"
            )
        ],
    }
