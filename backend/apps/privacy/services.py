"""Rules of the LGPD panel.

- Requests: any person with an active account may ask (members, people whose membership
  request is pending, staff). One open request of each kind at a time. Owners and managers
  move them received -> in review -> answered / refused; answering or refusing needs a text,
  sent to the person. They get an email at every change. Data requests are never refused
  because the Terms or Privacy Policy wait for acceptance (LGPD rights come first).
- The library's privacy policy is the legal document in apps.legal (one set per installation).
- The 15-day answer deadline is applied to every kind of request: LGPD art. 19 II sets it
  for confirmation and access; using it for all kinds is this system's choice.
- A manager or owner who is also a member cannot handle their own request.
"""

from datetime import timedelta

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.audit.log import record
from apps.audit.models import Action
from apps.core import mail
from apps.libraries.models import Library
from apps.libraries.services import RuleViolation

from .models import (
    ANSWER_DAYS,
    ANSWER_MAX,
    DESCRIPTION_MAX,
    OPEN_STATUSES,
    DataProtectionOfficer,
    DataRequest,
    DataRequestUpdate,
    RequestKind,
    RequestStatus,
)

DUE_SOON_DAYS = 3
# LGPD art. 18 § 3: no justification needed. Corrections, deletions, revocations and
# objections still say which data or processing they are about.
DESCRIPTION_OPTIONAL = frozenset(
    {
        RequestKind.CONFIRMATION,
        RequestKind.ACCESS,
        RequestKind.PORTABILITY,
        RequestKind.SHARING,
        RequestKind.CONSENT_INFO,
    }
)

# Which statuses a request can move to from each status.
TRANSITIONS = {
    RequestStatus.RECEIVED: {
        RequestStatus.IN_REVIEW,
        RequestStatus.ANSWERED,
        RequestStatus.REFUSED,
    },
    RequestStatus.IN_REVIEW: {RequestStatus.ANSWERED, RequestStatus.REFUSED},
    RequestStatus.ANSWERED: set(),
    RequestStatus.REFUSED: set(),
}


def _clean(text: str | None, limit: int, field: str, message: str) -> str:
    text = (text or "").strip()
    if not text:
        raise RuleViolation("required", message, field)
    if len(text) > limit:
        raise RuleViolation(
            "too_long", _("Use at most %(count)d characters.") % {"count": limit}, field
        )
    return text


# --- DPO --------------------------------------------------------------------------------------


@transaction.atomic
def save_dpo(
    library: Library, by, request: HttpRequest | None, data: dict
) -> DataProtectionOfficer:
    """data: validated name, email and phone (digits)."""
    # Lock the library row: two first saves at once must not both create one.
    Library.objects.select_for_update(no_key=True).get(pk=library.pk)
    dpo = DataProtectionOfficer.objects.filter(library=library).first()
    fields = ("name", "email", "phone")
    if dpo is None:
        dpo = DataProtectionOfficer.objects.create(library=library, **data)
        changed = list(fields)
    else:
        changed = [f for f in fields if getattr(dpo, f) != data[f]]
        for field in changed:
            setattr(dpo, field, data[field])
        if changed:
            dpo.save()
    if changed:
        record(
            Action.DPO_UPDATED,
            request=request,
            actor=by,
            library=library,
            target=dpo,
            fields=changed,
        )
    return dpo


# --- Requests ---------------------------------------------------------------------------------


def can_request(user, library: Library) -> bool:
    """Anyone with an active account (the library holds data about all of them)."""
    return bool(user.is_authenticated and user.is_active)


def days_left(data_request: DataRequest) -> int:
    return (data_request.due_on - timezone.localdate()).days


@transaction.atomic
def create_request(
    member, library: Library, kind: str, description: str, request: HttpRequest | None
) -> DataRequest:
    if not can_request(member, library):
        raise RuleViolation("not_allowed", _("Log in to make a request."))
    if kind not in RequestKind.values:
        raise RuleViolation("invalid", _("Choose what you want."), "kind")
    description = (description or "").strip()
    if kind not in DESCRIPTION_OPTIONAL or description:
        description = _clean(
            description, DESCRIPTION_MAX, "description", _("Tell the library what you need.")
        )
    # Serialize this person's requests (lock their account row): one open request per kind.
    from apps.accounts.models import User

    User.objects.select_for_update().filter(pk=member.pk).first()
    if DataRequest.objects.filter(
        member=member, library=library, kind=kind, status__in=OPEN_STATUSES
    ).exists():
        raise RuleViolation(
            "request_open",
            _("You already have an open request of this kind. Wait for the library's answer."),
            "kind",
        )
    data_request = DataRequest.objects.create(
        library=library,
        member=member,
        kind=kind,
        description=description,
        due_on=timezone.localdate() + timedelta(days=ANSWER_DAYS),
    )
    DataRequestUpdate.objects.create(request=data_request, status=RequestStatus.RECEIVED, by=member)
    record(
        Action.PRIVACY_REQUEST_CREATED,
        request=request,
        actor=member,
        library=library,
        target=data_request,
        request_kind=kind,
    )
    _email_after_commit(data_request.pk)
    return data_request


def _check_not_own(data_request: DataRequest, by) -> None:
    if by is not None and data_request.member_id == by.pk:
        raise RuleViolation(
            "own_request",
            _("This is your own request: another manager or the owner must handle it."),
        )


@transaction.atomic
def save_draft(data_request: DataRequest, text: str, by=None) -> DataRequest:
    data_request = DataRequest.objects.select_for_update().get(pk=data_request.pk)
    _check_not_own(data_request, by)
    if not data_request.is_open:
        raise RuleViolation("request_closed", _("This request has already been closed."))
    text = (text or "").strip()
    if len(text) > ANSWER_MAX:
        raise RuleViolation(
            "too_long", _("Use at most %(count)d characters.") % {"count": ANSWER_MAX}, "answer"
        )
    data_request.draft_answer = text
    data_request.save(update_fields=["draft_answer"])
    return data_request


@transaction.atomic
def change_status(
    data_request: DataRequest, new_status: str, by, request: HttpRequest | None, answer: str = ""
) -> DataRequest:
    data_request = DataRequest.objects.select_for_update().get(pk=data_request.pk)
    _check_not_own(data_request, by)
    if new_status not in TRANSITIONS.get(data_request.status, set()):
        if not data_request.is_open:
            raise RuleViolation("request_closed", _("This request has already been closed."))
        raise RuleViolation("invalid", _("This status change is not possible."), "status")
    if new_status in (RequestStatus.ANSWERED, RequestStatus.REFUSED):
        message = (
            _("Write the answer to the member.")
            if new_status == RequestStatus.ANSWERED
            else _("Explain to the member why the request was refused.")
        )
        data_request.answer = _clean(answer, ANSWER_MAX, "answer", message)
        data_request.draft_answer = ""
        data_request.closed_at = timezone.now()
        data_request.closed_by = by
    data_request.status = new_status
    data_request.save()
    DataRequestUpdate.objects.create(request=data_request, status=new_status, by=by)
    record(
        Action.PRIVACY_REQUEST_UPDATED,
        request=request,
        actor=by,
        library=data_request.library,
        target=data_request,
        request_kind=data_request.kind,
        status=new_status,
    )
    _email_after_commit(data_request.pk)
    return data_request


# --- Emails -----------------------------------------------------------------------------------

SUBJECTS = {
    RequestStatus.RECEIVED: gettext_lazy("We received your data request - %(library)s"),
    RequestStatus.IN_REVIEW: gettext_lazy("Your data request is in review - %(library)s"),
    RequestStatus.ANSWERED: gettext_lazy("Your data request was answered - %(library)s"),
    RequestStatus.REFUSED: gettext_lazy("Your data request was refused - %(library)s"),
}


def send_status_email(request_id: int) -> None:
    """Tell the member where their request stands (its status as it is now)."""
    data_request = DataRequest.objects.select_related("library", "member").get(pk=request_id)
    member = data_request.member
    if member.anonymized_at is not None:
        return
    library = data_request.library
    mail.send(
        member.email,
        SUBJECTS[data_request.status],
        f"privacy/emails/{data_request.status}.txt",
        {
            "name": member.get_short_name(),
            "library": library.brand_name,
            "kind": RequestKind(data_request.kind).label,  # lazy: in the member's language
            "due_on": data_request.due_on,
            "answer": data_request.answer,
            "dpo": DataProtectionOfficer.objects.filter(library=library).first(),
            "link": mail.app_link(f"/libraries/{library.pk}/privacy"),
        },
        language=member.language or None,
        subject_args={"library": library.brand_name},
        button=gettext_lazy("See my requests"),
        library=library,
    )


def _email_after_commit(request_id: int) -> None:
    from apps.notifications.notify import after_commit

    after_commit(send_status_email, request_id)
