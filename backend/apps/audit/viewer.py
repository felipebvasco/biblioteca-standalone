"""Reading the audit log in the app: filters, categories and readable rows.

Owners and managers see their library's events. The platform admin sees platform events only
(libraries, legal documents, the admins' own access), never library members' data.
Labels come out in the active language (the request's Accept-Language).
"""

import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db.models import Q, QuerySet
from django.utils import formats, timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext, pgettext

from .models import Action, AuditEvent

# --- Filters ----------------------------------------------------------------------------------

# Categories in the library filter. An entry ending in "." or "_" is a prefix, else one action.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "loans": (
        "loans.requested",
        "loans.picked_up",
        "loans.renewed",
        "loans.returned",
        "loans.cancelled",
        "loans.lost",
        "reservations.",
    ),
    "fines": ("fines.",),
    "catalog": ("catalog.",),
    "people": (
        "library.member_",
        "library.membership_",
        "library.staff_",
        "library.card_regenerated",
        "accounts.photo_",
    ),
    "privacy": ("privacy.",),
    "settings": (
        "loans.settings_updated",
        "loans.profile_",
        "libraries.",
        "library.created",
        "library.updated",
        "library.branding_updated",
        "library.logo_",
        "library.suspended",
        "library.reactivated",
    ),
    "management": ("reports.", "audit."),
}

LOAN_FILTERS = ("all", "active", "requested", "soon", "overdue")


def category_label(key: str) -> str:
    return {
        "loans": _("Loans and waiting lines"),
        "fines": _("Fines"),
        "catalog": _("Catalog"),
        "people": _("Members and staff"),
        "privacy": _("Personal data and privacy"),
        "settings": _("Settings and opening hours"),
        "management": _("Reports and audit"),
        "libraries": _("Libraries"),
        "legal": _("Terms and privacy"),
        "access": _("Platform admins' access"),
    }[key]


def _matches(action: str, entry: str) -> bool:
    return action.startswith(entry) if entry.endswith((".", "_")) else action == entry


def category_of(action: str) -> str:
    for key, entries in CATEGORIES.items():
        if any(_matches(action, entry) for entry in entries):
            return key
    return ""


def _category_q(key: str) -> Q:
    match = Q()
    for entry in CATEGORIES[key]:
        match |= Q(action__startswith=entry) if entry.endswith((".", "_")) else Q(action=entry)
    return match


# Actions recorded with no library (a person's own account): never in a library's log, so
# never offered in its filter. Photo removal is recorded with a library when staff do it.
ACCOUNT_ACTIONS = frozenset(
    {
        Action.ACCOUNT_ANONYMIZED,
        Action.DATA_EXPORTED,
        Action.DELETION_CANCELLED,
        Action.DELETION_REQUESTED,
        Action.EMAIL_CHANGED,
        Action.EMAIL_CHANGE_REQUESTED,
        Action.GUARDIAN_REMOVED,
        Action.PHOTO_ADDED,
        Action.PROFILE_UPDATED,
    }
)

PLATFORM_CATEGORIES: dict[str, Q] = {
    # Library lifecycle is only ever done by platform admins: no condition on the actor, so the
    # history stays if an admin account is removed. Of the staff added, only first owners
    # (added by an admin when creating the library; older records: an owner added by an admin).
    "libraries": Q(
        action__in=(
            Action.LIBRARY_CREATED,
            Action.LIBRARY_UPDATED,
            Action.LIBRARY_SUSPENDED,
            Action.LIBRARY_REACTIVATED,
        )
    )
    | Q(action=Action.STAFF_ADDED, metadata__first_owner=True)
    | Q(action=Action.STAFF_ADDED, metadata__role="owner", actor__is_superuser=True),
    "legal": Q(action=Action.LEGAL_DOCUMENT_PUBLISHED),
    "access": Q(
        action__in=(Action.LOGIN, Action.LOGOUT, Action.PASSWORD_CHANGED, Action.AUDIT_VIEWED),
        actor__is_superuser=True,
        library__isnull=True,
    ),
}


def filter_options(platform: bool = False) -> list[dict]:
    """Categories with their actions, for the filter menus (in the request's language)."""
    if platform:
        return [
            {"value": key, "label": category_label(key), "actions": []}
            for key in PLATFORM_CATEGORIES
        ]
    grouped: dict[str, list[dict]] = defaultdict(list)
    for value, label in Action.choices:
        key = category_of(value)
        if key and value not in ACCOUNT_ACTIONS:
            grouped[key].append({"value": value, "label": str(label)})
    return [
        {"value": key, "label": category_label(key), "actions": grouped[key]} for key in CATEGORIES
    ]


class FilterError(ValueError):
    """A bad date filter; the message is translated."""


def _bounds(params) -> tuple[datetime, datetime]:
    """The requested days as aware datetimes (so the created_at index is used), within the
    retention period: older events no longer exist."""
    today = timezone.localdate()
    oldest = today - timedelta(days=settings.AUDIT_RETENTION_DAYS)
    try:
        start = date.fromisoformat(params["start"]) if params.get("start") else oldest
        end = date.fromisoformat(params["end"]) if params.get("end") else today
    except ValueError as exc:
        raise FilterError(_("Enter valid dates.")) from exc
    if start > end:
        raise FilterError(_("The start date must be on or before the end date."))
    start = max(start, oldest)
    zone = timezone.get_current_timezone()
    return (
        datetime.combine(start, time.min, tzinfo=zone),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone),
    )


def library_events(library, params) -> QuerySet[AuditEvent]:
    start, end = _bounds(params)
    events = AuditEvent.objects.filter(
        library=library, created_at__gte=start, created_at__lt=end
    ).select_related("actor")
    category = params.get("category", "")
    if category in CATEGORIES:
        events = events.filter(_category_q(category))
    action = params.get("action", "")
    if action in Action.values:
        events = events.filter(action=action)
    person = params.get("person", "").strip()
    if person:
        # Platform admins are not named to libraries: their rows never match a name search.
        events = events.filter(actor__full_name__icontains=person, actor__is_superuser=False)
    return events.order_by("-created_at", "-id")


def platform_events(params) -> QuerySet[AuditEvent]:
    start, end = _bounds(params)
    category = params.get("category", "")
    if category in PLATFORM_CATEGORIES:
        match = PLATFORM_CATEGORIES[category]
    else:
        match = Q()
        for q in PLATFORM_CATEGORIES.values():
            match |= q
    return (
        AuditEvent.objects.filter(match, created_at__gte=start, created_at__lt=end)
        .select_related("actor", "library")
        .order_by("-created_at", "-id")
    )


# --- Names of what events are about (batched) -------------------------------------------------


def _ids(events, target_type: str) -> list[int]:
    return [
        int(e.target_id) for e in events if e.target_type == target_type and e.target_id.isdigit()
    ]


def _tombo(number) -> str:
    return str(number).zfill(6)


def _item(book, issue) -> str:
    return book.title if book is not None else f"{issue.magazine.title} · {issue.label}"


def _copy_label(copy) -> str:
    return f"{_item(copy.book, copy.issue)} · {_('reg. no.')} {_tombo(copy.registration_number)}"


def _target_lookups(platform: bool) -> dict:
    from apps.accounts.models import User
    from apps.catalog.models import Book, Copy, Issue, Magazine
    from apps.fines.models import Fine
    from apps.fines.services import brl
    from apps.legal.models import LegalDocument
    from apps.libraries.models import (
        Library,
        LibraryMember,
        LibraryStaff,
        MemberBlock,
        MembershipRequest,
        SpecialDay,
    )
    from apps.loans.models import Loan, LoanRuleProfile, Reservation
    from apps.privacy.models import DataProtectionOfficer, DataRequest, LibraryPolicy

    def users_of(model):
        return lambda ids: {
            row.pk: row.user.full_name
            for row in model.objects.filter(pk__in=ids).select_related("user")
        }

    lookups = {
        "libraries.library": lambda ids: dict(
            Library.objects.filter(pk__in=ids).values_list("pk", "name")
        ),
        "libraries.librarystaff": users_of(LibraryStaff),
        "legal.legaldocument": lambda ids: {
            doc.pk: f"{doc.get_kind_display()} · {_('version')} {doc.version}"
            for doc in LegalDocument.objects.filter(pk__in=ids)
        },
    }
    if platform:  # nothing about members
        return lookups
    return lookups | {
        "accounts.user": lambda ids: dict(
            User.objects.filter(pk__in=ids).values_list("pk", "full_name")
        ),
        "catalog.book": lambda ids: dict(
            Book.objects.filter(pk__in=ids).values_list("pk", "title")
        ),
        "catalog.magazine": lambda ids: dict(
            Magazine.objects.filter(pk__in=ids).values_list("pk", "title")
        ),
        "catalog.issue": lambda ids: {
            issue.pk: _item(None, issue)
            for issue in Issue.objects.filter(pk__in=ids).select_related("magazine")
        },
        "catalog.copy": lambda ids: {
            copy.pk: _copy_label(copy)
            for copy in Copy.objects.filter(pk__in=ids).select_related("book", "issue__magazine")
        },
        "loans.loan": lambda ids: {
            loan.pk: f"{_copy_label(loan.copy)} · {loan.member.full_name}"
            for loan in Loan.objects.filter(pk__in=ids).select_related(
                "member", "copy__book", "copy__issue__magazine"
            )
        },
        "loans.reservation": lambda ids: {
            r.pk: f"{_item(r.book, r.issue)} · {r.member.full_name}"
            for r in Reservation.objects.filter(pk__in=ids).select_related(
                "member", "book", "issue__magazine"
            )
        },
        "fines.fine": lambda ids: {
            fine.pk: f"{fine.member.full_name} · {brl(fine.amount)}"
            for fine in Fine.objects.filter(pk__in=ids).select_related("member")
        },
        "libraries.librarymember": users_of(LibraryMember),
        "libraries.membershiprequest": users_of(MembershipRequest),
        "libraries.memberblock": users_of(MemberBlock),
        "libraries.specialday": lambda ids: {
            day.pk: _day(day.date) for day in SpecialDay.objects.filter(pk__in=ids)
        },
        "loans.loanruleprofile": lambda ids: dict(
            LoanRuleProfile.objects.filter(pk__in=ids).values_list("pk", "name")
        ),
        "loans.loansettings": lambda ids: {pk: _("General rule") for pk in ids},
        "privacy.datarequest": lambda ids: {
            r.pk: f"{r.get_kind_display()} · {r.member.full_name}"
            for r in DataRequest.objects.filter(pk__in=ids).select_related("member")
        },
        "privacy.librarypolicy": lambda ids: {
            p.pk: f"{_('Library privacy policy')} · {_('version')} {p.version}"
            for p in LibraryPolicy.objects.filter(pk__in=ids)
        },
        "privacy.dataprotectionofficer": lambda ids: dict(
            DataProtectionOfficer.objects.filter(pk__in=ids).values_list("pk", "name")
        ),
    }


def describe_targets(events: list[AuditEvent], platform: bool = False) -> dict[tuple, str]:
    """A short label per (target_type, target_id), one query per target type. Records that no
    longer exist get no label."""
    labels: dict[tuple, str] = {}
    for target_type, lookup in _target_lookups(platform).items():
        ids = _ids(events, target_type)
        if ids:
            for pk, label in lookup(ids).items():
                labels[(target_type, str(pk))] = label
    return labels


def _people_ids(event: AuditEvent) -> list[int]:
    ids = [i for i in event.metadata.get("user_ids", []) if isinstance(i, int)]
    member = event.metadata.get("member")
    return ids + ([member] if isinstance(member, int) else [])


def people_names(events: list[AuditEvent]) -> dict[int, str]:
    """Names of the people listed in events' details (data views, exports, blocks)."""
    from apps.accounts.models import User

    ids = {pk for event in events for pk in _people_ids(event)}
    return dict(User.objects.filter(pk__in=ids).values_list("pk", "full_name")) if ids else {}


def actor_roles(library, events: list[AuditEvent]) -> dict[int, str]:
    """Each actor's current role in the library: owner, manager, worker, member, or ''."""
    from apps.libraries.models import LibraryMember, LibraryStaff

    actor_ids = {e.actor_id for e in events if e.actor_id}
    if not actor_ids:
        return {}
    roles = dict(
        LibraryStaff.objects.filter(
            library=library, user_id__in=actor_ids, is_active=True
        ).values_list("user_id", "role")
    )
    members = set(
        LibraryMember.objects.filter(
            library=library, user_id__in=actor_ids, is_active=True
        ).values_list("user_id", flat=True)
    )
    return {pk: roles.get(pk) or ("member" if pk in members else "") for pk in actor_ids}


# --- Readable details --------------------------------------------------------------------------


def _day(value) -> str:
    if isinstance(value, str):
        try:
            value = date.fromisoformat(value)
        except ValueError:
            return value
    return formats.date_format(value, "SHORT_DATE_FORMAT")


def _yes_no(value) -> str:
    return _("yes") if value else _("no")


def _money(value) -> str:
    from apps.fines.services import brl

    try:
        return brl(Decimal(str(value)))
    except InvalidOperation:
        return str(value)


def _choice(choices, value) -> str:
    try:
        return str(choices(value).label)
    except ValueError:
        return str(value)


def _card(number) -> str:
    text = str(number or "")
    return f"{text[:4]} {text[4:]}" if len(text) == 8 else text or "—"


def _model_for(action: str):
    """The model whose field names an action's "fields"/"changes" lists refer to."""
    from apps.catalog.models import Book, Copy, Issue, Magazine
    from apps.libraries.models import Library, LibraryStaff
    from apps.loans.models import LoanRuleProfile, LoanSettings
    from apps.privacy.models import DataProtectionOfficer

    for prefix, model in (
        ("catalog.book", Book),
        ("catalog.magazine", Magazine),
        ("catalog.issue", Issue),
        ("catalog.cop", Copy),
        ("library.staff", LibraryStaff),
        ("loans.profile", LoanRuleProfile),
        ("loans.settings", LoanSettings),
        ("privacy.dpo", DataProtectionOfficer),
        ("library.", Library),
    ):
        if action.startswith(prefix):
            return model
    return None


def _field_name(model, name: str) -> str:
    """The field's name as the forms show it; a key that is no field reads as words."""
    try:
        return str(model._meta.get_field(name).verbose_name)
    except Exception:  # noqa: BLE001 - no model, or a field renamed or removed since
        return name.replace("_", " ")


def _value(value) -> str:
    if isinstance(value, list):
        return ", ".join(_value(item) for item in value) or "—"
    if isinstance(value, dict):
        return ", ".join(f"{k.replace('_', ' ')}: {_value(v)}" for k, v in value.items()) or "—"
    if isinstance(value, bool):
        return _yes_no(value)
    if value is None or value == "":
        return "—"
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return _day(value)
    return str(value)


def _week(days: list) -> str:
    """[[0, "08:00", "18:00"], [6, None, None]] → "Monday 08:00–18:00, Sunday closed"."""
    from apps.libraries.models import Weekday

    parts = []
    for entry in days:
        if not isinstance(entry, list) or len(entry) != 3:
            continue
        weekday, opens, closes = entry
        name = _choice(Weekday, weekday)
        parts.append(f"{name} {opens}–{closes}" if opens and closes else f"{name} {_('closed')}")
    return ", ".join(parts) or "—"


def _screen(view: str) -> str:
    labels = {
        "members": _("Members page"),
        "membership_requests": _("Approvals page"),
        "circulation": _("Circulation desk: member panel"),
        "card": _("Library card"),
        "card_pdf": _("Library card (PDF)"),
        "dashboard.overdue": _("Dashboard: overdue now"),
        "loans": _("Loans page"),
        "queue": _("Waiting line of an item"),
        "fines.pending": _("Fines page: awaiting confirmation"),
        "fines.open": _("Fines page: open"),
        "fines.weeks4": _("Fines page: open for 4+ weeks (with contact details)"),
        "fines.weeks8": _("Fines page: open for 8+ weeks (with contact details)"),
        "fines.closed": _("Fines page: settled"),
        "privacy_requests": _("LGPD panel: data requests"),
        "privacy_request": _("LGPD panel: a data request"),
    }
    return str(labels.get(view, view))


def _people(ids: list[int], names: dict[int, str]) -> tuple[str, str]:
    """(full list of names, short count) for a list of person ids."""
    shown = [names.get(pk, _("(account removed)")) for pk in ids]
    count = ngettext("%(count)d person", "%(count)d people", len(ids)) % {"count": len(ids)}
    return ", ".join(shown), count


# Every metadata key details() names itself. Other keys must be fields of _model_for(action)
# (rules and profiles are recorded as their changed fields); a test checks every record() call.
# The order lines are listed in (the database does not keep the keys' order).
KEY_ORDER = (
    "view", "screen", "report", "format", "filter", "start", "end",
    "member", "user_ids", "fines",
    "amount", "reason", "method", "condition", "role", "due_date", "by_staff",
    "days", "date", "end_date", "opens", "closes", "for_holiday", "deadlines_moved",
    "requests_cancelled", "lines_cancelled", "books", "magazines",
    "copies", "numbers", "fields", "changes", "loan",
    "guardian_authorized_in_person", "consent", "ends_on",
    "old_number", "new_number", "first_owner", "request_kind", "status", "policy_version",
    "filters",
)  # fmt: skip
HANDLED_KEYS = frozenset(KEY_ORDER)
# Recorded only with no library (never shown to a library), or never shown at all.
UNSHOWN_KEYS = frozenset({"attempted_cpf", "documents", "kind", "version"})


def details(event: AuditEvent, names: dict[int, str]) -> list[dict]:
    """The event's metadata as labelled lines; each carries a shorter value for the table."""
    from apps.catalog.models import CopyCondition
    from apps.fines.models import FineReason, PaymentMethod
    from apps.libraries.models import StaffRole
    from apps.loans.exports import filter_label
    from apps.privacy.models import RequestKind
    from apps.privacy.models import RequestStatus as DataRequestStatus

    meta = event.metadata
    lines: list[dict] = []

    def add(label, value, short=None, bare=False) -> None:
        """short: the table's version; bare: the value says what it is without its label."""
        label, value = str(label), str(value)
        short = str(short) if short else (value if bare else f"{label}: {value}")
        lines.append({"label": label, "value": value, "short": short})

    model = _model_for(event.action)
    special_day = event.action.startswith("libraries.special_day")
    rank = {key: index for index, key in enumerate(KEY_ORDER)}
    for key in sorted(meta, key=lambda k: (rank.get(k, len(rank)), k)):
        value = meta[key]
        if key in ("user_ids", "member"):
            ids = value if isinstance(value, list) else [value]
            full, count = _people([i for i in ids if isinstance(i, int)], names)
            if full and key == "member":
                add(_("Member"), full, bare=True)
            elif full:
                add(_("Members"), full, count)
        elif key in ("view", "screen"):
            add(_("Screen"), _screen(value), bare=True)
        elif key == "fines":
            add(_("Fines listed"), len(value))
        elif key == "amount":
            add(_("Amount"), _money(value), bare=True)
        elif key == "reason" and event.action == Action.FINE_CHARGED:
            add(_("Reason"), _choice(FineReason, value), bare=True)
        elif key == "reason":
            if value:
                add(_("Reason"), value)
        elif key == "days" and isinstance(value, list):
            add(
                _("Opening hours"),
                _week(value),
                ngettext("%(count)d day changed", "%(count)d days changed", len(value))
                % {"count": len(value)},
            )
        elif key == "requests_cancelled":
            add(_("Requests cancelled"), value)
        elif key == "lines_cancelled":
            add(_("Places in waiting lines cancelled"), value)
        elif key == "books":
            add(_("Books back on the general rule"), value)
        elif key == "magazines":
            add(_("Magazines back on the general rule"), value)
        elif key == "method":
            add(_("Payment method"), _choice(PaymentMethod, value), bare=True)
        elif key == "condition":
            add(_("Condition"), _choice(CopyCondition, value), bare=True)
        elif key == "role":
            add(_("Role"), _choice(StaffRole, value), bare=True)
        elif key == "due_date":
            add(_("New due date"), _day(value))
        elif key == "by_staff":
            add(_("Done by"), _("staff") if value else _("the member"))
        elif key == "copies":
            add(_("Copies"), value)
        elif key == "numbers":
            add(_("Registration numbers"), ", ".join(_tombo(n) for n in value))
        elif key == "fields":
            add(_("Fields"), ", ".join(_field_name(model, f) for f in value))
        elif key == "changes" and isinstance(value, dict):
            for field, pair in value.items():
                before, after = pair if isinstance(pair, list) and len(pair) == 2 else (None, pair)
                add(
                    _field_name(model, field),
                    f"{_field_value(field, before)} → {_field_value(field, after)}",
                )
        elif key == "loan":
            add(_("Loan"), f"#{value}")
        elif key == "report":
            add(_("Report"), _("Dashboard") if value == "dashboard" else _("Loans page"), bare=True)
        elif key == "format":
            add(_("Format"), str(value).upper(), bare=True)
        elif key == "filter":
            add(_("Filter"), filter_label(value) if value in LOAN_FILTERS else value)
        elif key == "deadlines_moved":
            add(_("Deadlines moved"), value)
        elif key == "guardian_authorized_in_person":
            add(_("Guardian authorized in person"), _yes_no(value))
        elif key == "consent":
            add(_("Consent given"), _yes_no(value))
        elif key == "ends_on":
            add(_("Blocked until"), _day(value) if value else _("until lifted"))
        elif (
            key in ("old_number", "new_number", "for_holiday", "first_owner")
            or (key in ("start", "end") and event.action == Action.REPORT_EXPORTED)
            or (special_day and key in ("opens", "closes", "date", "end_date"))
        ):
            continue  # shown together below
        elif key == "request_kind":
            add(_("Request"), _choice(RequestKind, value), bare=True)
        elif key == "status":
            add(_("Status"), _choice(DataRequestStatus, value))
        elif key == "policy_version":
            add(_("Version"), value)
        elif key == "filters" and isinstance(value, dict):
            add(_("Filters"), _filters(value))
        elif value not in (None, "", [], {}):
            add(_field_name(model, key), _value(value))  # a model field (rules, profiles)

    if "old_number" in meta:
        add(_("Card number"), f"{_card(meta['old_number'])} → {_card(meta.get('new_number'))}")
    if event.action == Action.REPORT_EXPORTED and meta.get("start"):
        add(_("Period"), f"{_day(meta['start'])} – {_day(meta['end'])}")
    if special_day and meta.get("date"):
        days = _day(meta["date"])
        if meta.get("end_date"):
            days += f" – {_day(meta['end_date'])}"
        if meta.get("for_holiday"):
            hours = _("holiday, closed")
        elif meta.get("opens"):
            hours = f"{meta['opens']}–{meta['closes']}"
        else:
            hours = _("closed")
        lines[:0] = [
            {"label": _("Days"), "value": days, "short": days},
            {"label": _("Hours"), "value": hours, "short": hours},
        ]
    return lines


def _filters(chosen: dict) -> str:
    """The filters someone used when opening the audit log, as the page names them."""
    labels = {
        "start": pgettext("date filter", "From"),
        "end": pgettext("date filter", "To"),
        "category": _("Category"),
        "action": _("Action"),
        "person": _("Person"),
    }
    parts = []
    for key in labels:  # a fixed order: the database does not keep the keys' order
        value = chosen.get(key)
        if not value:
            continue
        if key in ("start", "end"):
            value = _day(value)
        elif key == "category" and value in CATEGORIES:
            value = category_label(value)
        elif key == "action" and value in Action.values:
            value = Action(value).label
        parts.append(f"{labels[key]}: {value}")
    return ", ".join(parts) or _("none")


def _field_value(field: str, value) -> str:
    """A recorded field value as the forms show it (phone, CEP and CNPJ with their masks)."""
    from apps.core.mail import format_phone

    text = str(value or "")
    if field == "phone" and text:
        return format_phone(text)
    if field == "cep" and len(text) == 8:
        return f"{text[:5]}-{text[5:]}"
    if field == "cnpj" and len(text) == 14:
        return f"{text[:2]}.{text[2:5]}.{text[5:8]}/{text[8:12]}-{text[12:]}"
    return _value(value)


def _platform_details(event: AuditEvent) -> list[dict]:
    """Platform events carry only kind, version, role, or a library's own data (field names,
    and for edits the values before and after): no member data."""
    from apps.legal.models import DocumentKind
    from apps.libraries.models import Library, StaffRole

    meta = event.metadata
    lines = []
    if "role" in meta:
        lines.append((_("Role"), _choice(StaffRole, meta["role"])))
    if "kind" in meta:
        lines.append((_("Document"), _choice(DocumentKind, meta["kind"])))
    if "version" in meta:
        lines.append((_("Version"), str(meta["version"])))
    if "fields" in meta:  # older records: names only
        lines.append((_("Fields"), ", ".join(_field_name(Library, f) for f in meta["fields"])))
    for field, pair in (meta.get("changes") or {}).items():
        before, after = pair if isinstance(pair, list) and len(pair) == 2 else (None, pair)
        lines.append(
            (
                _field_name(Library, field),
                f"{_field_value(field, before)} → {_field_value(field, after)}",
            )
        )
    return [
        {"label": str(label), "value": value, "short": f"{label}: {value}"}
        for label, value in lines
    ]


def browser(user_agent: str) -> str:
    """'Firefox · Linux' from a user agent; '' when it is not recognised."""
    agent = user_agent or ""
    browsers = (
        (r"Edg/", "Edge"),
        (r"OPR/", "Opera"),
        (r"Firefox/", "Firefox"),
        (r"Chrome/", "Chrome"),
        (r"Safari/", "Safari"),
    )
    systems = (
        (r"Android", "Android"),
        (r"iPhone|iPad", "iOS"),
        (r"Windows", "Windows"),
        (r"Mac OS X|Macintosh", "macOS"),
        (r"Linux", "Linux"),
    )
    name = next((label for pattern, label in browsers if re.search(pattern, agent)), "")
    system = next((label for pattern, label in systems if re.search(pattern, agent)), "")
    return " · ".join(part for part in (name, system) if part)


def rows(events: list[AuditEvent], *, library=None) -> list[dict]:
    """Events as the viewer shows them. With no library it is the platform view, which never
    names members: its events are about libraries, their first owners and legal documents."""
    platform = library is None
    targets = describe_targets(events, platform=platform)
    names = {} if platform else people_names(events)
    roles = {} if platform else actor_roles(library, events)
    result = []
    for event in events:
        actor = event.actor
        who = None
        # Platform staff are not the library's people: a library sees "Platform administration",
        # not the admin's name, IP or browser.
        hidden_admin = not platform and actor is not None and actor.is_superuser
        if hidden_admin:
            who = {"id": None, "name": _("Platform administration"), "role": "platform_admin"}
        elif actor is not None:
            role = "platform_admin" if actor.is_superuser else roles.get(actor.pk, "")
            who = {"id": actor.pk, "name": actor.full_name, "role": role}
        lines = _platform_details(event) if platform else details(event, names)
        known = event.action in Action.values
        result.append(
            {
                "id": event.pk,
                "created_at": timezone.localtime(event.created_at).isoformat(),
                "actor": who,
                "action": event.action,
                "action_label": str(Action(event.action).label) if known else event.action,
                "category": category_of(event.action),
                "library": event.library.name if platform and event.library_id else None,
                "target": targets.get((event.target_type, event.target_id), ""),
                "summary": " · ".join(line["short"] for line in lines[:3]),
                "details": [{"label": line["label"], "value": line["value"]} for line in lines],
                "ip": "" if hidden_admin else event.ip_address or "",
                "browser": "" if hidden_admin else browser(event.user_agent),
            }
        )
    return result
