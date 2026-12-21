"""Rules of the LGPD panel.

- Requests: any current or former member of the library may ask (former members still have
  loans and fines kept there). One open request of each kind at a time. Owners and managers
  move them received -> in review -> answered / refused; answering or refusing needs a text,
  sent to the member. The member gets an email at every change.
- Policy: each library may publish its own policy, versioned, in Portuguese and English.
  Joining asks to accept the current version; a new version asks again. Until a member
  accepts, that library alone refuses new requests, renewals and joining waiting lines.
  Places already in line keep being served. Data requests are never refused for this:
  exercising LGPD rights cannot depend on accepting a policy. Publishing the FIRST version
  asks every current member too (it is the first policy they are shown).
- The 15-day answer deadline is applied to every kind of request: LGPD art. 19 II sets it
  for confirmation and access; using it for all kinds is this platform's choice.
- A manager or owner who is also a member cannot handle their own request.
"""

from datetime import timedelta

from django.db import transaction
from django.db.models import Max, OuterRef, Subquery
from django.http import HttpRequest
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.audit.log import client_ip, record
from apps.audit.models import Action
from apps.core import mail
from apps.libraries.models import Library, LibraryMember
from apps.libraries.services import RuleViolation

from .models import (
    ANSWER_DAYS,
    ANSWER_MAX,
    DESCRIPTION_MAX,
    OPEN_STATUSES,
    DataProtectionOfficer,
    DataRequest,
    DataRequestUpdate,
    LibraryPolicy,
    LibraryPolicyConsent,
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
POLICY_TEXT_MAX = 50_000
CHANGES_MAX = 1000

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


# --- Policy ---------------------------------------------------------------------------------


def current_policy(library: Library) -> LibraryPolicy | None:
    return LibraryPolicy.objects.filter(library=library).order_by("-version").first()


def accepted(user, policy: LibraryPolicy) -> LibraryPolicyConsent | None:
    return LibraryPolicyConsent.objects.filter(user=user, policy=policy).first()


def policy_pending(user, library: Library) -> bool:
    policy = current_policy(library)
    return policy is not None and accepted(user, policy) is None


def libraries_with_pending_policy(user, library_ids) -> set[int]:
    """Of these libraries, the ones whose current policy the user has not accepted."""
    latest = (
        LibraryPolicy.objects.filter(library=OuterRef("library"))
        .order_by("-version")
        .values("pk")[:1]
    )
    current = set(
        LibraryPolicy.objects.filter(library_id__in=library_ids, pk=Subquery(latest)).values_list(
            "library_id", "pk"
        )
    )
    taken = set(
        LibraryPolicyConsent.objects.filter(
            user=user, policy_id__in=[pk for _lib, pk in current]
        ).values_list("policy_id", flat=True)
    )
    return {library_id for library_id, pk in current if pk not in taken}


def check_policy_accepted(member, library: Library) -> None:
    """Raise if the member must still accept this library's current policy."""
    if policy_pending(member, library):
        raise RuleViolation(
            "policy_pending",
            _(
                "This library published a new privacy policy. Accept it on the library's "
                "page to request, renew and join waiting lines again."
            ),
        )


def accept_policy(user, policy: LibraryPolicy, request: HttpRequest | None) -> None:
    _consent, created = LibraryPolicyConsent.objects.get_or_create(
        user=user,
        policy=policy,
        defaults={
            "ip_address": client_ip(request),
            "user_agent": (request.META.get("HTTP_USER_AGENT", "") if request else "")[:255],
        },
    )
    if created:
        record(
            Action.PRIVACY_POLICY_ACCEPTED,
            request=request,
            actor=user,
            library=policy.library,
            target=policy,
            policy_version=policy.version,
        )


def _clean(text: str | None, limit: int, field: str, message: str) -> str:
    text = (text or "").strip()
    if not text:
        raise RuleViolation("required", message, field)
    if len(text) > limit:
        raise RuleViolation(
            "too_long", _("Use at most %(count)d characters.") % {"count": limit}, field
        )
    return text


@transaction.atomic
def publish_policy(
    library: Library,
    by,
    request: HttpRequest | None,
    *,
    content_pt,
    content_en,
    changes_pt="",
    changes_en="",
) -> LibraryPolicy:
    # Lock the library row: two publishes at once must not get the same version number.
    Library.objects.select_for_update().get(pk=library.pk)
    last = LibraryPolicy.objects.filter(library=library).aggregate(v=Max("version"))["v"] or 0
    required = _("This field is required.")
    texts = {
        "content_pt": _clean(content_pt, POLICY_TEXT_MAX, "content_pt", required),
        "content_en": _clean(content_en, POLICY_TEXT_MAX, "content_en", required),
    }
    if last:  # members are shown the summary when asked to accept the new version
        texts["changes_pt"] = _clean(changes_pt, CHANGES_MAX, "changes_pt", required)
        texts["changes_en"] = _clean(changes_en, CHANGES_MAX, "changes_en", required)
    policy = LibraryPolicy.objects.create(
        library=library, version=last + 1, published_by=by, **texts
    )
    record(
        Action.PRIVACY_POLICY_PUBLISHED,
        request=request,
        actor=by,
        library=library,
        target=policy,
        policy_version=policy.version,
    )
    return policy


# --- DPO --------------------------------------------------------------------------------------


@transaction.atomic
def save_dpo(
    library: Library, by, request: HttpRequest | None, data: dict
) -> DataProtectionOfficer:
    """data: validated name, email and phone (digits)."""
    # Lock the library row: two first saves at once must not both create one.
    Library.objects.select_for_update().get(pk=library.pk)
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
    """Current and former members: the library keeps their loans and fines."""
    return LibraryMember.objects.filter(user=user, library=library).exists()


def days_left(data_request: DataRequest) -> int:
    return (data_request.due_on - timezone.localdate()).days


@transaction.atomic
def create_request(
    member, library: Library, kind: str, description: str, request: HttpRequest | None
) -> DataRequest:
    if not can_request(member, library):
        raise RuleViolation("not_member", _("Only members of this library can make requests."))
    if kind not in RequestKind.values:
        raise RuleViolation("invalid", _("Choose what you want."), "kind")
    description = (description or "").strip()
    if kind not in DESCRIPTION_OPTIONAL or description:
        description = _clean(
            description, DESCRIPTION_MAX, "description", _("Tell the library what you need.")
        )
    # Serialize this member's requests in the library: one open request per kind.
    LibraryMember.objects.select_for_update().filter(user=member, library=library).first()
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
