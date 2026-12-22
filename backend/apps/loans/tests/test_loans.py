from datetime import date, timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book, ConditionSource, Copy, CopyConditionLog, Issue, Magazine
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import give_role, make_member, make_person
from apps.loans.dates import add_days
from apps.loans.models import Loan, LoanSettings, LoanStatus

pytestmark = pytest.mark.django_db


def delete_account(client):
    """Ending the membership = deleting the account (with the password)."""
    from apps.accounts.tests.factories import PASSWORD

    return client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")


def blocker_codes(response) -> set:
    return {b["code"] for b in response.json().get("blockers", [])}


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def request_book(client, library, book):
    return client.post(reverse("book-loan", args=[book.pk]))


def pickup(client, library, loan_id, condition="good"):
    url = reverse("loan-pickup", args=[loan_id])
    return client.post(url, {"condition": condition}, format="json")


def give_back(client, library, loan_id, condition="good"):
    url = reverse("loan-return", args=[loan_id])
    return client.post(url, {"condition": condition}, format="json")


def available(client, library, book) -> int:
    return client.get(reverse("book-detail", args=[book.pk])).json()["copies_available"]


def test_full_loan_cycle(library, worker, member, book) -> None:
    me, staff = client_for(member), client_for(worker)
    response = request_book(me, library, book)
    assert response.status_code == 201, response.data
    loan = response.json()
    assert loan["status"] == "requested"
    assert loan["registration_number"] == 1
    assert loan["hold_until"] == str(add_days(timezone.localdate(), 1, library))
    assert available(me, library, book) == 1
    detail = me.get(reverse("book-detail", args=[book.pk])).json()
    assert detail["my_loan"]["status"] == "requested"

    picked = pickup(staff, library, loan["id"])
    assert picked.status_code == 200, picked.data
    assert picked.json()["due_date"] == str(add_days(timezone.localdate(), 7, library))
    assert picked.json()["can_renew"] is True

    returned = give_back(staff, library, loan["id"], condition="damaged")
    assert returned.json()["status"] == "returned"
    copy = Copy.objects.get(registration_number=1)
    assert copy.condition == "damaged"
    sources = list(copy.condition_log.order_by("id").values_list("source", "condition"))
    assert sources == [
        (ConditionSource.REGISTERED, "good"),
        (ConditionSource.PICKUP, "good"),
        (ConditionSource.RETURN, "damaged"),
    ]
    assert available(me, library, book) == 1  # the damaged copy is not lent again
    history = me.get(reverse("my-loans"), {"scope": "history"}).json()
    assert [entry["status"] for entry in history] == ["returned"]
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {Action.LOAN_REQUESTED, Action.LOAN_PICKED_UP, Action.LOAN_RETURNED} <= actions


def test_renewal_rules(library, worker, member, book) -> None:
    me = client_for(member)
    loan_id = request_book(me, library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    loan = Loan.objects.get()
    due = loan.due_date

    renewed = me.post(reverse("loan-renew", args=[loan_id]))
    assert renewed.status_code == 200
    assert renewed.json()["due_date"] == str(add_days(due, 7, library))
    assert renewed.json()["renewals_left"] == 0
    again = me.post(reverse("loan-renew", args=[loan_id]))
    assert again.json()["code"] == "no_renewals_left"

    LoanSettings.objects.filter(library=library).update(renewals_allowed=3)
    Loan.objects.filter(pk=loan_id).update(due_date=timezone.localdate() - timedelta(days=1))
    late = me.post(reverse("loan-renew", args=[loan_id]))
    assert late.json()["code"] == "past_due"
    other = make_person(2)
    assert client_for(other).post(reverse("loan-renew", args=[loan_id])).status_code == 404


def test_request_refusals(library, worker, member, book) -> None:
    me = client_for(member)
    outsider = client_for(make_person(2))
    assert request_book(outsider, library, book).json()["code"] == "not_member"

    first = request_book(me, library, book).json()["id"]
    assert request_book(me, library, book).json()["code"] == "already_borrowed"

    another = make_person(3)
    make_member(another, library)
    assert request_book(client_for(another), library, book).status_code == 201
    third = make_person(4)
    make_member(third, library)
    assert request_book(client_for(third), library, book).json()["code"] == "no_copy"

    # Overdue items block new requests (and renewals).
    pickup(client_for(worker), library, first)
    Loan.objects.filter(pk=first).update(due_date=timezone.localdate() - timedelta(days=1))
    other_book = Book.objects.create(library=library, title="Outro", age_rating="L")
    catalog.add_copies(other_book, 1)
    assert request_book(me, library, other_book).json()["code"] == "overdue"


def test_limit_and_age(library, member) -> None:
    LoanSettings.objects.create(library=library, max_active=1)
    me = client_for(member)
    books = []
    for title in ("A", "B"):
        b = Book.objects.create(library=library, title=title, age_rating="L")
        catalog.add_copies(b, 1)
        books.append(b)
    assert request_book(me, library, books[0]).status_code == 201
    assert request_book(me, library, books[1]).json()["code"] == "limit_reached"

    adult_book = Book.objects.create(library=library, title="C", age_rating="18")
    catalog.add_copies(adult_book, 1)
    minor = make_person(2, birth_date=date(timezone.localdate().year - 16, 1, 1))
    make_member(minor, library)
    assert request_book(client_for(minor), library, adult_book).json()["code"] == "age_restricted"


def test_expired_request_frees_the_copy(library, member, book) -> None:
    me = client_for(member)
    request_book(me, library, book)
    Loan.objects.update(hold_until=timezone.localdate() - timedelta(days=1))
    assert available(me, library, book) == 2
    assert me.get(reverse("my-loans")).json() == []
    call_command("expire_loan_requests")
    assert Loan.objects.get().status == LoanStatus.EXPIRED


def test_cancel_by_member_and_staff(library, worker, member, book) -> None:
    me = client_for(member)
    first = request_book(me, library, book).json()["id"]
    assert me.post(reverse("loan-cancel", args=[first])).status_code == 204
    second = request_book(me, library, book).json()["id"]
    url = reverse("loan-staff-cancel", args=[second])
    assert client_for(worker).post(url).status_code == 200
    assert set(Loan.objects.values_list("status", flat=True)) == {LoanStatus.CANCELLED}


def test_staff_only(library, worker, member, book) -> None:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    assert pickup(client_for(member), library, loan_id).status_code == 403
    assert pickup(client_for(make_person(2)), library, loan_id).status_code == 403


def test_issue_loan(library, worker, member) -> None:
    magazine = Magazine.objects.create(library=library, title="Super", age_rating="L")
    issue = Issue.objects.create(magazine=magazine, number="482", year=2026)
    catalog.add_copies(issue, 1)
    me = client_for(member)
    response = me.post(reverse("issue-loan", args=[issue.pk]))
    assert response.status_code == 201
    assert response.json()["item"] == {
        "kind": "issue",
        "id": magazine.pk,
        "issue_id": issue.pk,
        "title": "Super",
        "detail": "482",
        "cover_url": "",
    }
    detail = me.get(reverse("magazine-detail", args=[magazine.pk])).json()
    assert detail["issues"][0]["my_loan"]["status"] == "requested"
    assert detail["copies_available"] == 0


def test_settings_change_is_audited_with_before_and_after(library) -> None:
    """The form sends every field, money included: only what changed is recorded, and the
    event is never lost (a Decimal used to make it fail silently)."""
    manager = make_person(2)
    give_role(manager, library, StaffRole.MANAGER)
    client = client_for(manager)
    form = client.get(reverse("loan-settings")).json()
    response = client.patch(reverse("loan-settings"), {**form, "loan_days": 14}, format="json")
    assert response.status_code == 200
    event = AuditEvent.objects.get(action=Action.LOAN_SETTINGS_UPDATED)
    assert event.metadata == {"changes": {"loan_days": [7, 14]}}

    client.patch(
        reverse("loan-settings"),
        {**form, "loan_days": 14, "default_replacement_value": "65.50"},
        format="json",
    )
    money = AuditEvent.objects.filter(action=Action.LOAN_SETTINGS_UPDATED).latest("id")
    assert money.metadata == {"changes": {"default_replacement_value": ["50.00", "65.50"]}}

    # Saving with nothing changed records nothing.
    client.patch(
        reverse("loan-settings"),
        {**form, "loan_days": 14, "default_replacement_value": "65.50"},
        format="json",
    )
    assert AuditEvent.objects.filter(action=Action.LOAN_SETTINGS_UPDATED).count() == 2


def test_settings_permissions(library, worker) -> None:
    url = reverse("loan-settings")
    assert client_for(worker).get(url).json() == {
        "loan_days": 7,
        "renewals_allowed": 1,
        "max_active": 5,
        "pickup_days": 1,
        "max_reservations": 3,
        "default_replacement_value": "50.00",
        "fine_days": 30,
    }
    assert client_for(worker).patch(url, {"loan_days": 14}, format="json").status_code == 403
    manager = make_person(2)
    give_role(manager, library, StaffRole.MANAGER)
    client = client_for(manager)
    assert client.patch(url, {"loan_days": 14, "max_active": 3}, format="json").status_code == 200
    assert client.patch(url, {"loan_days": 0}, format="json").status_code == 400
    assert LoanSettings.objects.get(library=library).loan_days == 14


def test_cannot_end_membership_or_deactivate_copy_with_open_loan(
    library, worker, member, book
) -> None:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    assert blocker_codes(delete_account(client_for(member))) == {"open_loan"}
    copy = Copy.objects.get(registration_number=1)
    url = reverse("copy-detail", args=[copy.pk])
    response = client_for(worker).patch(url, {"is_active": False}, format="json")
    assert response.json()["code"] == "copy_on_loan"


def test_manual_condition_change_is_in_history(library, worker, book) -> None:
    copy = Copy.objects.get(registration_number=2)
    client = client_for(worker)
    url = reverse("copy-detail", args=[copy.pk])
    client.patch(url, {"condition": "repair"}, format="json")
    client.patch(url, {"notes": "capa solta"}, format="json")  # no condition change: no entry
    history = client.get(reverse("copy-history", args=[copy.pk])).json()
    assert [(h["source"], h["previous"], h["condition"]) for h in history] == [
        ("manual", "good", "repair"),
        ("registered", "", "good"),
    ]
    assert history[0]["changed_by"] == worker.full_name
    assert CopyConditionLog.objects.count() == 3  # 2 registered + 1 manual


def test_circulation_desk(library, worker, member, book) -> None:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    staff = client_for(worker)
    overview = staff.get(reverse("circulation")).json()
    assert [p["id"] for p in overview["pickups"]] == [loan_id]
    assert overview["pickups"][0]["member"]["full_name"] == member.full_name

    found = staff.get(reverse("circulation-members"), {"q": "pessoa teste 1"})
    assert [m["id"] for m in found.json()] == [member.pk]
    by_cpf = staff.get(reverse("circulation-members"), {"q": member.cpf[:5]})
    assert [m["id"] for m in by_cpf.json()] == [member.pk]

    panel = staff.get(reverse("circulation-member", args=[member.pk])).json()
    assert [entry["id"] for entry in panel["loans"]] == [loan_id]
    assert panel["max_active"] == 5
    assert AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()

    copy = staff.get(reverse("circulation-copy", args=[1])).json()
    assert copy["loan"]["id"] == loan_id
    assert staff.get(reverse("circulation-copy", args=[99])).status_code == 404


def test_library_loans_list(library, worker, member, book) -> None:
    other = make_person(2, full_name="Zélia Leitora")
    make_member(other, library)
    second = Book.objects.create(library=library, title="Memórias", age_rating="L")
    catalog.add_copies(second, 1)
    staff = client_for(worker)
    waiting = request_book(client_for(member), library, book).json()["id"]
    late = request_book(client_for(other), library, second).json()["id"]
    soon = request_book(client_for(other), library, book).json()["id"]
    for loan_id in (late, soon):
        pickup(staff, library, loan_id)
    today = timezone.localdate()
    Loan.objects.filter(pk=late).update(due_date=today - timedelta(days=3))
    Loan.objects.filter(pk=soon).update(due_date=today + timedelta(days=1))
    Loan.objects.filter(pk=waiting).update(hold_until=today + timedelta(days=5))

    url = reverse("library-loans")
    body = staff.get(url).json()
    assert body["counts"] == {"all": 3, "active": 2, "requested": 1, "soon": 1, "overdue": 1}
    # Most urgent first: by due date (loans) or pickup deadline (requests).
    assert [entry["id"] for entry in body["results"]] == [late, soon, waiting]
    assert body["results"][0]["member"]["full_name"] == "Zélia Leitora"

    def ids(**params):
        return [entry["id"] for entry in staff.get(url, params).json()["results"]]

    assert ids(status="overdue") == [late]
    assert ids(status="soon") == [soon]
    assert ids(status="requested") == [waiting]
    assert ids(status="active") == [late, soon]
    assert ids(q="zélia") == [late, soon]
    assert ids(q="memórias") == [late]
    number = Loan.objects.get(pk=waiting).copy.registration_number
    assert ids(q=f"{number:06d}") == [waiting]
    assert ids(q=member.cpf[:5]) == [waiting]
    assert client_for(member).get(url).status_code == 403
