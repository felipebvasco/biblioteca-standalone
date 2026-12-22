from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book, Copy, Issue, Magazine
from apps.libraries.models import LibraryMember
from apps.libraries.tests.factories import make_member, make_person
from apps.loans.models import Loan, LoanSettings, LoanStatus, Reservation, ReservationStatus

from .test_loans import client_for, give_back, pickup, request_book

pytestmark = pytest.mark.django_db


def delete_account(client):
    """Ending the membership = deleting the account (with the password)."""
    from apps.accounts.tests.factories import PASSWORD

    return client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")


def blocker_codes(response) -> set:
    return {b["code"] for b in response.json().get("blockers", [])}


@pytest.fixture
def single(library):
    """A book with one copy, so the line forms quickly."""
    book = Book.objects.create(library=library, title="Grande Sertão", age_rating="L")
    catalog.add_copies(book, 1)
    return book


def person(library, n, **extra):
    user = make_person(n, **extra)
    make_member(user, library)
    return user


def reserve(user, library, book):
    return client_for(user).post(reverse("book-reserve", args=[book.pk]))


def borrow(staff, user, library, book) -> int:
    """Request and hand over a copy: returns the loan id."""
    loan_id = request_book(client_for(user), library, book).json()["id"]
    assert pickup(staff, library, loan_id).status_code == 200
    return loan_id


def my_line(user) -> list:
    return client_for(user).get(reverse("my-reservations")).json()


def test_return_holds_the_copy_for_the_first_in_line(
    library, worker, member, single, django_capture_on_commit_callbacks
) -> None:
    staff = client_for(worker)
    loan_id = borrow(staff, member, library, single)
    ana, bia = person(library, 2), person(library, 3)

    # A copy is free only while nobody holds it: no line while one is available.
    assert reserve(ana, library, single).status_code == 201
    assert reserve(bia, library, single).status_code == 201
    assert reserve(ana, library, single).json()["code"] == "already_in_line"
    assert [r["position"] for r in my_line(ana)] == [1]
    assert [r["position"] for r in my_line(bia)] == [2]
    detail = client_for(bia).get(reverse("book-detail", args=[single.pk])).json()
    assert detail["my_reservation"]["position"] == 2
    assert "queue_length" not in detail  # members see only their own place
    staff_view = staff.get(reverse("book-detail", args=[single.pk])).json()
    assert staff_view["queue_length"] == 2

    # Someone is waiting: no online renewal.
    renew = client_for(member).post(reverse("loan-renew", args=[loan_id]))
    assert renew.json()["code"] == "reserved"
    mine = client_for(member).get(reverse("my-loans")).json()[0]
    assert mine["someone_waiting"] is True and mine["can_renew"] is False

    with django_capture_on_commit_callbacks(execute=True):
        give_back(staff, library, loan_id)
    held = Loan.objects.get(member=ana, status=LoanStatus.REQUESTED)
    assert held.reservation.status == ReservationStatus.FULFILLED
    ana_loans = client_for(ana).get(reverse("my-loans")).json()
    assert ana_loans[0]["from_reservation"] is True
    assert my_line(ana) == []
    assert [r["position"] for r in my_line(bia)] == [1]
    # An automatic action: no person did it ("Sistema"); the place it served is the target.
    served = AuditEvent.objects.get(action=Action.RESERVATION_FULFILLED)
    assert served.actor is None
    assert served.target_type == "loans.reservation"

    # Nobody jumps the line, even with the copy back on the shelf after a cancellation.
    client_for(ana).post(reverse("loan-cancel", args=[held.id]))
    assert Loan.objects.filter(member=bia, status=LoanStatus.REQUESTED).exists()


def test_who_cannot_borrow_is_skipped_but_keeps_their_place(library, worker, member, single):
    staff = client_for(worker)
    loan_id = borrow(staff, member, library, single)
    full, ready = person(library, 2), person(library, 3)
    LoanSettings.objects.update_or_create(library=library, defaults={"max_active": 1})
    other = Book.objects.create(library=library, title="Vidas Secas", age_rating="L")
    catalog.add_copies(other, 1)
    reserve(full, library, single)
    reserve(ready, library, single)
    full_loan = borrow(staff, full, library, other)  # now at the limit of 1

    line = my_line(full)[0]
    assert line["position"] == 1 and line["blocked"]["code"] == "limit_reached"
    queue = staff.get(reverse("book-queue", args=[single.pk])).json()
    assert [entry["member"]["id"] for entry in queue] == [full.id, ready.id]

    give_back(staff, library, loan_id)
    assert Loan.objects.filter(member=ready, status=LoanStatus.REQUESTED).exists()
    assert my_line(full)[0]["position"] == 1  # still first

    # When the skipped member frees a slot, a copy that is free goes to them.
    held = Loan.objects.get(member=ready, status=LoanStatus.REQUESTED)
    client_for(ready).post(reverse("loan-cancel", args=[held.id]))  # copy free again
    assert not Loan.objects.filter(member=full, status=LoanStatus.REQUESTED).exists()
    give_back(staff, library, full_loan)
    assert Loan.objects.filter(member=full, status=LoanStatus.REQUESTED, copy__book=single).exists()


def test_reservation_rules(library, worker, member, single, book) -> None:
    assert reserve(member, library, single).json()["code"] == "copy_available"
    borrow(client_for(worker), member, library, single)
    assert reserve(member, library, single).json()["code"] == "already_borrowed"
    outsider = make_person(5)
    assert reserve(outsider, library, single).json()["code"] == "not_member"
    LoanSettings.objects.update_or_create(library=library, defaults={"max_reservations": 1})
    reader = person(library, 2)
    assert reserve(reader, library, single).status_code == 201
    second = Book.objects.create(library=library, title="Iracema", age_rating="L")
    catalog.add_copies(second, 1)
    borrow(client_for(worker), member, library, second)
    assert reserve(reader, library, second).json()["code"] == "reservation_limit"
    LoanSettings.objects.filter(library=library).update(max_reservations=0)
    late = person(library, 3)
    assert reserve(late, library, second).json()["code"] == "reservations_off"
    young = person(library, 4, birth_date=timezone.localdate() - timedelta(days=16 * 365 + 10))
    adult = Book.objects.create(library=library, title="Adulto", age_rating="18")
    assert reserve(young, library, adult).json()["code"] == "age_restricted"


def test_leaving_the_line_and_staff_removal(library, worker, member, single) -> None:
    borrow(client_for(worker), member, library, single)
    ana, bia = person(library, 2), person(library, 3)
    first = reserve(ana, library, single).json()["id"]
    second = reserve(bia, library, single).json()["id"]
    assert client_for(ana).post(reverse("reservation-cancel", args=[first])).status_code == 204
    assert my_line(bia)[0]["position"] == 1
    assert client_for(ana).post(reverse("reservation-cancel", args=[first])).status_code == 400
    assert client_for(member).post(reverse("reservation-remove", args=[second])).status_code == 403
    url = reverse("reservation-remove", args=[second])
    assert client_for(worker).post(url).status_code == 204
    assert Reservation.objects.get(pk=second).end_reason == "staff"


def test_ending_the_membership_cancels_requests_and_lines(library, worker, member, single, book):
    staff = client_for(worker)
    borrow(staff, member, library, single)
    leaver, next_in_line = person(library, 2), person(library, 3)
    request_book(client_for(leaver), library, book)
    reserve(leaver, library, single)
    # Fill the book's other copy so the next person has to wait for the leaver's.
    borrow(staff, member, library, book)
    reserve(next_in_line, library, book)

    response = delete_account(client_for(leaver))
    assert response.status_code == 200
    assert not LibraryMember.objects.get(user=leaver, library=library).is_active
    assert Loan.objects.get(member=leaver).status == LoanStatus.CANCELLED
    assert Reservation.objects.get(member=leaver).end_reason == "left_library"
    # The copy the leaver had on hold went to the next person in line.
    assert Loan.objects.filter(member=next_in_line, status=LoanStatus.REQUESTED).exists()


def test_expired_hold_and_new_copies_serve_the_line(library, worker, member, single) -> None:
    staff = client_for(worker)
    loan_id = borrow(staff, member, library, single)
    ana, bia = person(library, 2), person(library, 3)
    reserve(ana, library, single)
    reserve(bia, library, single)
    give_back(staff, library, loan_id)
    Loan.objects.filter(member=ana).update(hold_until=timezone.localdate() - timedelta(days=1))
    call_command("expire_loan_requests", stdout=StringIO())
    assert Loan.objects.get(member=ana).status == LoanStatus.EXPIRED
    assert Loan.objects.filter(member=bia, status=LoanStatus.REQUESTED).exists()

    carla = person(library, 4)
    reserve(carla, library, single)
    staff.post(reverse("book-copies", args=[single.pk]), {"count": 1}, format="json")
    assert Loan.objects.filter(member=carla, status=LoanStatus.REQUESTED).exists()


def test_damaged_return_waits_for_repair(library, worker, member, single) -> None:
    staff = client_for(worker)
    loan_id = borrow(staff, member, library, single)
    ana = person(library, 2)
    reserve(ana, library, single)
    give_back(staff, library, loan_id, condition="repair")
    assert not Loan.objects.filter(member=ana).exists()
    copy = Copy.objects.get(book=single)
    staff.patch(reverse("copy-detail", args=[copy.pk]), {"condition": "good"}, format="json")
    assert Loan.objects.filter(member=ana, status=LoanStatus.REQUESTED).exists()


def test_magazine_issue_line(library, worker, member) -> None:
    magazine = Magazine.objects.create(library=library, title="Piauí", age_rating="L")
    issue = Issue.objects.create(magazine=magazine, number="200", year=2026)
    catalog.add_copies(issue, 1)
    staff = client_for(worker)
    loan_id = client_for(member).post(reverse("issue-loan", args=[issue.pk])).json()["id"]
    pickup(staff, library, loan_id)
    ana = person(library, 2)
    response = client_for(ana).post(reverse("issue-reserve", args=[issue.pk]))
    assert response.status_code == 201 and response.json()["item"]["kind"] == "issue"
    detail = client_for(ana).get(reverse("magazine-detail", args=[magazine.pk])).json()
    assert detail["issues"][0]["my_reservation"]["position"] == 1
    assert staff.get(reverse("issue-queue", args=[issue.pk])).json()[0]["member"]["id"] == ana.id
    give_back(staff, library, loan_id)
    assert Loan.objects.filter(member=ana, copy__issue=issue, status=LoanStatus.REQUESTED).exists()


def test_queues_page_lists_titles_with_people_waiting(library, worker, member, single, book):
    staff = client_for(worker)
    borrow(staff, member, library, single)
    magazine = Magazine.objects.create(library=library, title="Piauí", age_rating="L")
    issue = Issue.objects.create(magazine=magazine, number="200", year=2026)
    catalog.add_copies(issue, 1)
    request = client_for(member).post(reverse("issue-loan", args=[issue.pk]))
    pickup(staff, library, request.json()["id"])
    ana, bia = person(library, 2), person(library, 3)
    reserve(ana, library, single)  # waits longest
    client_for(bia).post(reverse("issue-reserve", args=[issue.pk]))
    reserve(bia, library, single)

    url = reverse("library-queues")
    page = staff.get(url).json()
    assert page["count"] == len(page["results"])  # 50 per page
    lines = page["results"]
    assert [(entry["item"]["kind"], entry["waiting"]) for entry in lines] == [
        ("book", 2),
        ("issue", 1),
    ]
    first = lines[0]
    assert first["item"]["title"] == "Grande Sertão"
    assert first["copies"] == {
        "total": 1,
        "free": 0,
        "on_loan": 1,
        "awaiting_pickup": 0,
        "unavailable": 0,
    }
    assert first["next_due"] is not None
    assert lines[1]["item"]["detail"] == "200"
    assert [
        entry["item"]["title"] for entry in staff.get(url, {"q": "piau"}).json()["results"]
    ] == ["Piauí"]
    assert client_for(member).get(url).status_code == 403
