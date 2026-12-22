"""Business rules for library staff and membership."""

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.accounts.emails import send_staff_added_email, send_staff_invitation_email
from apps.accounts.models import Guardian, User

from . import cards, emails
from .models import (
    Library,
    LibraryMember,
    LibraryStaff,
    MembershipRequest,
    RequestStatus,
    StaffRole,
)


class RuleViolation(Exception):
    """A business rule was broken. Carries a stable code and a translated message."""

    def __init__(self, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.field = field


# --- Staff -----------------------------------------------------------------------


@transaction.atomic
def add_staff(
    library: Library,
    *,
    cpf: str,
    role: str,
    full_name: str = "",
    email: str = "",
) -> LibraryStaff:
    """Give a person a staff role, creating and inviting the account if needed.

    Existing accounts are notified by email; new accounts get a link to create a password.
    """
    user = User.objects.filter(cpf=cpf).first()
    is_new_account = user is None

    if is_new_account:
        if not full_name or not email:
            raise RuleViolation(
                "account_data_required",
                str(
                    _("No account uses this CPF. Enter the person's name and email to invite them.")
                ),
            )
        if User.objects.filter(email__iexact=email).exists():
            raise RuleViolation(
                "email_taken", str(_("An account with this email already exists.")), "email"
            )
        # Staff-only accounts hold only CPF, name and email (data minimization).
        user = User.objects.create_user(cpf=cpf, email=email, full_name=full_name)

    staff = LibraryStaff.objects.filter(library=library, user=user).first()
    if staff and staff.is_active:
        raise RuleViolation(
            "already_staff", str(_("This person is already on this library's staff.")), "cpf"
        )
    if staff:
        staff.role = role
        staff.is_active = True
        staff.save(update_fields=["role", "is_active", "updated_at"])
    else:
        staff = LibraryStaff.objects.create(library=library, user=user, role=role)

    if is_new_account:
        send_staff_invitation_email(user, library.brand_name, staff.get_role_display())
    else:
        send_staff_added_email(user, library.brand_name, staff.get_role_display())
    return staff


def _ensure_other_owner(staff: LibraryStaff) -> None:
    others = LibraryStaff.objects.filter(
        library=staff.library, role=StaffRole.OWNER, is_active=True
    ).exclude(pk=staff.pk)
    if not others.exists():
        raise RuleViolation(
            "last_owner",
            str(_("A library must always have at least one active owner.")),
        )


@transaction.atomic
def update_staff(staff: LibraryStaff, *, role: str | None = None, is_active: bool | None = None):
    loses_ownership = (
        staff.role == StaffRole.OWNER
        and staff.is_active
        and ((role is not None and role != StaffRole.OWNER) or is_active is False)
    )
    if loses_ownership:
        _ensure_other_owner(staff)
    if role is not None:
        staff.role = role
    if is_active is not None:
        staff.is_active = is_active
    staff.save(update_fields=["role", "is_active", "updated_at"])
    return staff


# --- Membership --------------------------------------------------------------------

PROFILE_FIELDS = ["birth_date", "phone", "cep", "street", "number", "neighborhood", "city", "state"]


def missing_profile_fields(user: User) -> list[str]:
    return [field for field in PROFILE_FIELDS if not getattr(user, field)]


def _activate_membership(user: User, library: Library) -> LibraryMember:
    membership = LibraryMember.objects.filter(library=library, user=user).first()
    if membership:
        membership.is_active = True
        membership.left_at = None
        membership.save(update_fields=["is_active", "left_at"])
    else:
        membership = LibraryMember.objects.create(library=library, user=user)
    # The digital card comes with the membership (kept if the membership ends and comes back).
    cards.ensure_card(user, library)
    return membership


@transaction.atomic
def join_library(user: User, library: Library) -> LibraryMember | MembershipRequest:
    """Starts the membership: adults at once; people aged 15-17 send a request that staff
    approve. Called at sign-up, and later for staff-only accounts or after a refusal."""
    if missing_profile_fields(user):
        raise RuleViolation(
            "profile_incomplete",
            str(
                _("Complete your personal data (birth date, phone and address) to become a member.")
            ),
        )
    if LibraryMember.objects.filter(library=library, user=user, is_active=True).exists():
        raise RuleViolation("already_member", str(_("You are already a member.")))
    pending = MembershipRequest.objects.filter(
        library=library, user=user, status=RequestStatus.PENDING
    )

    if user.is_minor():
        if not Guardian.objects.filter(minor=user).exists():
            raise RuleViolation(
                "guardian_required",
                str(_("Your legal guardian's details are missing. Ask the library for help.")),
            )
        if pending.exists():
            raise RuleViolation(
                "request_pending",
                str(_("Your membership request is already waiting for approval.")),
            )
        return MembershipRequest.objects.create(library=library, user=user)

    # Turned 18 while waiting: no approval needed anymore.
    pending.update(status=RequestStatus.CANCELLED, decided_at=timezone.now())
    return _activate_membership(user, library)


def _ensure_pending(request: MembershipRequest) -> None:
    if request.status != RequestStatus.PENDING:
        raise RuleViolation("request_decided", str(_("This request has already been decided.")))


@transaction.atomic
def approve_request(
    request: MembershipRequest, decided_by: User, *, guardian_authorized: bool
) -> LibraryMember:
    _ensure_pending(request)
    if not guardian_authorized:
        raise RuleViolation(
            "guardian_authorization_required",
            str(_("Confirm that the guardian authorized this in person.")),
            "guardian_authorized",
        )
    request.status = RequestStatus.APPROVED
    request.decided_by = decided_by
    request.decided_at = timezone.now()
    request.guardian_authorized_in_person = True
    request.save()
    membership = _activate_membership(request.user, request.library)
    transaction.on_commit(lambda: emails.send_membership_approved(request))
    return membership


@transaction.atomic
def reject_request(request: MembershipRequest, decided_by: User, *, reason: str) -> None:
    _ensure_pending(request)
    request.status = RequestStatus.REJECTED
    request.decided_by = decided_by
    request.decided_at = timezone.now()
    request.rejection_reason = reason
    request.save()
    transaction.on_commit(lambda: emails.send_membership_rejected(request))
