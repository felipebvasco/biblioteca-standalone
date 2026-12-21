from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.libraries.models import MemberBlock
from apps.libraries.tests.factories import make_member, make_person
from apps.loans.models import Loan, LoanStatus, Reservation, ReservationStatus
from apps.loans.tests.test_loans import client_for, give_back, pickup, request_book
from apps.notifications.models import Notice, NoticeKind
from apps.notifications.tests.test_notices import minor_with_guardian, to

pytestmark = pytest.mark.django_db


def delete_account(client):
    """Ending the membership = deleting the account (with the password)."""
    from apps.accounts.tests.factories import PASSWORD

    return client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")


def blocker_codes(response) -> set:
    return {b["code"] for b in response.json().get("blockers", [])}


@pytest.fixture
def emails(monkeypatch):
    monkeypatch.setattr(
        "django.db.transaction.on_commit", lambda func, using=None, robust=False: func()
    )
    return mail.outbox


def block(staff_user, library, member, reason="Danificou um livro", ends_on=None):
    data = {"reason": reason}
    if ends_on is not None:
        data["ends_on"] = ends_on.isoformat()
    url = reverse("library-member-block", args=[member.pk])
    return client_for(staff_user).post(url, data, format="json")


def lift(staff_user, library, block_id):
    url = reverse("library-block-lift", args=[block_id])
    return client_for(staff_user).post(url)


def test_blocked_member_cannot_request_renew_or_join_a_line(library, worker, member, book):
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    response = block(worker, library, member)
    assert response.status_code == 201

    blocked = request_book(client_for(member), library, book)
    assert blocked.status_code == 400 and blocked.json()["code"] == "blocked"
    assert "Danificou um livro" in blocked.json()["detail"]
    renew = client_for(member).post(reverse("loan-renew", args=[loan_id]))
    assert renew.json()["code"] == "blocked"
    reserve = client_for(member).post(reverse("book-reserve", args=[book.pk]))
    assert reserve.json()["code"] == "blocked"

    # Returns still work, and so does ending the membership (deleting the account).
    assert give_back(client_for(worker), library, loan_id).status_code == 200
    assert delete_account(client_for(member)).status_code == 200


def test_block_needs_a_reason_and_no_past_date(library, worker, member):
    assert block(worker, library, member, reason="  ").status_code == 400
    yesterday = timezone.localdate() - timedelta(days=1)
    response = block(worker, library, member, ends_on=yesterday)
    assert response.status_code == 400 and "ends_on" in response.json()
    assert block(worker, library, member).status_code == 201
    again = block(worker, library, member)
    assert again.json()["code"] == "already_blocked"


def test_only_staff_of_the_library_block_members(library, worker, member):
    other = make_person(2)
    make_member(other, library)
    assert block(other, library, member).status_code == 403
    outsider = make_person(3)
    assert block(worker, library, outsider).status_code == 404


def test_block_ends_on_its_last_day_or_when_lifted(library, worker, member, book):
    today = timezone.localdate()
    block_id = block(worker, library, member, ends_on=today).json()["id"]
    assert request_book(client_for(member), library, book).json()["code"] == "blocked"
    MemberBlock.objects.filter(pk=block_id).update(ends_on=today - timedelta(days=1))
    assert request_book(client_for(member), library, book).status_code == 201
    assert client_for(member).get(reverse("my-blocks")).json() == []

    # A new one, lifted early by another staff role.
    Loan.objects.update(status=LoanStatus.CANCELLED)
    block_id = block(worker, library, member).json()["id"]
    mine = client_for(member).get(reverse("my-blocks")).json()
    assert [b["id"] for b in mine] == [block_id]
    assert mine[0]["reason"] == "Danificou um livro" and mine[0]["ends_on"] is None
    response = lift(worker, library, block_id)
    assert response.status_code == 200 and response.json()["lifted_by"] == worker.full_name
    assert lift(worker, library, block_id).json()["code"] == "not_blocked"
    assert request_book(client_for(member), library, book).status_code == 201
    assert AuditEvent.objects.filter(action=Action.MEMBER_BLOCKED).count() == 2
    assert AuditEvent.objects.filter(action=Action.MEMBER_UNBLOCKED).count() == 1


def test_place_in_line_is_kept_and_served_when_the_block_is_lifted(
    library, worker, member, book, emails
):
    other = make_person(2)
    make_member(other, library)
    third = make_person(3)
    make_member(third, library)
    first = request_book(client_for(other), library, book).json()["id"]
    request_book(client_for(third), library, book)
    client_for(member).post(reverse("book-reserve", args=[book.pk]))
    block_id = block(worker, library, member).json()["id"]

    # A copy comes back while blocked: it stays free, the member keeps their place.
    client_for(worker).post(reverse("loan-staff-cancel", args=[first]))
    reservation = Reservation.objects.get(member=member)
    assert reservation.status == ReservationStatus.WAITING
    line = client_for(member).get(reverse("book-detail", args=[book.pk])).json()
    assert line["my_reservation"]["blocked"]["code"] == "blocked"
    lift(worker, library, block_id)
    reservation.refresh_from_db()
    assert reservation.status == ReservationStatus.FULFILLED
    assert Loan.objects.get(member=member).status == LoanStatus.REQUESTED


def test_staff_panel_shows_the_block_and_its_history(library, worker, member):
    block_id = block(worker, library, member, reason="Primeiro").json()["id"]
    lift(worker, library, block_id)
    block(worker, library, member, reason="Segundo")
    url = reverse("circulation-member", args=[member.pk])
    panel = client_for(worker).get(url).json()
    assert panel["block"]["reason"] == "Segundo"
    assert panel["block"]["created_by"] == worker.full_name
    assert [b["reason"] for b in panel["past_blocks"]] == ["Primeiro"]


def test_member_and_guardian_are_emailed(library, worker, emails):
    minor = minor_with_guardian(library)
    ends_on = timezone.localdate() + timedelta(days=10)
    block_id = block(worker, library, minor, reason="Atrasos repetidos", ends_on=ends_on).json()[
        "id"
    ]
    [mine], [guardian] = to(minor.email), to("rosa@example.com")
    assert mine.subject == f"Conta bloqueada - {library.name}"
    assert "Atrasos repetidos" in mine.body and ends_on.strftime("%d/%m/%Y") in mine.body
    assert minor.full_name in guardian.body
    lift(worker, library, block_id)
    assert len(to(minor.email)) == 2 and len(to("rosa@example.com")) == 2
    assert Notice.objects.filter(kind=NoticeKind.MEMBER_UNBLOCKED).count() == 2
