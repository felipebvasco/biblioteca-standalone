from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.fines.services import late_fee
from apps.libraries.models import StaffRole
from apps.libraries.tests.factories import give_role, make_member, make_person
from apps.loans.dates import add_days
from apps.loans.models import (
    Loan,
    LoanRuleProfile,
    LoanStatus,
    Reservation,
    ReservationEnd,
    ReservationStatus,
)
from apps.loans.tests.test_loans import client_for, pickup, request_book

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(library):
    person = make_person(2)
    give_role(person, library, StaffRole.MANAGER)
    return person


def profiles_url(library):
    return reverse("loan-profiles", args=[library.pk])


def profile_url(library, profile):
    return reverse("loan-profile", args=[library.pk, profile.pk])


def set_profile(staff, library, book, profile):
    url = reverse("book-detail", args=[library.pk, book.pk])
    return client_for(staff).patch(
        url, {"rule_profile": profile.pk if profile else None}, format="json"
    )


def test_managers_create_profiles_and_workers_only_read(library, worker, manager) -> None:
    data = {"name": "Lançamento", "loan_days": 3, "renewals_allowed": 0}
    assert client_for(worker).post(profiles_url(library), data, format="json").status_code == 403
    created = client_for(manager).post(profiles_url(library), data, format="json")
    assert created.status_code == 201
    assert created.json() == {
        "id": created.json()["id"],
        "name": "Lançamento",
        "local_only": False,
        "loan_days": 3,
        "renewals_allowed": 0,
        "fine_days": None,  # follows the general rule
        "items": 0,
    }
    assert client_for(worker).get(profiles_url(library)).json()[0]["name"] == "Lançamento"
    again = client_for(manager).post(profiles_url(library), {"name": "lançamento"}, format="json")
    assert again.status_code == 400 and "name" in again.json()
    assert AuditEvent.objects.filter(action=Action.LOAN_PROFILE_CREATED).exists()


def test_profile_rules_apply_at_pickup_and_stay_with_the_loan(
    library, worker, manager, member, book
) -> None:
    profile = LoanRuleProfile.objects.create(
        library=library, name="Lançamento", loan_days=3, renewals_allowed=0, fine_days=10
    )
    assert set_profile(worker, library, book, profile).status_code == 200

    # Members see only what differs from the general rule (7 days, 1 renewal).
    listed = client_for(member).get(reverse("books", args=[library.pk])).json()["results"]
    assert listed[0]["loan_rule"] == {"local_only": False, "loan_days": 3, "renewals_allowed": 0}

    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    loan = Loan.objects.get(pk=loan_id)
    assert loan.due_date == add_days(timezone.localdate(), 3, library)
    renew = client_for(member).post(reverse("loan-renew", args=[loan_id]))
    assert renew.json()["code"] == "no_renewals_left"

    # The fine reaches the replacement value (50) after 10 days, not 30.
    Loan.objects.filter(pk=loan_id).update(due_date=timezone.localdate() - timedelta(days=5))
    loan.refresh_from_db()
    assert late_fee(loan) == (5, Decimal("25.00"))

    # Changing the profile later does not change a loan already picked up.
    client_for(manager).patch(
        profile_url(library, profile), {"renewals_allowed": 3, "fine_days": 30}, format="json"
    )
    loan.refresh_from_db()
    assert late_fee(loan) == (5, Decimal("25.00"))
    listed = client_for(member).get(reverse("my-loans")).json()
    assert listed[0]["renewals_left"] == 0


def test_reading_only_cancels_requests_and_lines(
    library, worker, manager, member, django_capture_on_commit_callbacks
) -> None:
    book = Book.objects.create(library=library, title="Atlas", age_rating="L")
    catalog.add_copies(book, 1)
    other = make_person(3)
    make_member(other, library)
    loan_id = request_book(client_for(member), library, book).json()["id"]
    line = client_for(other).post(reverse("book-reserve", args=[library.pk, book.pk]))
    assert line.status_code == 201

    profile = LoanRuleProfile.objects.create(library=library, name="Obra rara")
    assert set_profile(worker, library, book, profile).status_code == 200
    staff_view = client_for(worker).get(reverse("book-detail", args=[library.pk, book.pk]))
    assert staff_view.json()["local_only_impact"] == {"requests": 1, "lines": 1}

    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(manager).patch(
            profile_url(library, profile), {"local_only": True}, format="json"
        )
    assert response.status_code == 200
    assert Loan.objects.get(pk=loan_id).status == LoanStatus.CANCELLED
    reservation = Reservation.objects.get(member=other)
    assert reservation.status == ReservationStatus.CANCELLED
    assert reservation.end_reason == ReservationEnd.LOCAL_ONLY
    assert sorted(m.to[0] for m in mail.outbox) == sorted([member.email, other.email])

    # Shown in the catalog, not lent, and out of the "available" filter.
    url = reverse("books", args=[library.pk])
    shown = client_for(member).get(url).json()["results"][0]
    assert shown["loan_rule"]["local_only"] is True
    assert client_for(member).get(url, {"available": "1"}).json()["results"] == []
    again = request_book(client_for(member), library, book)
    assert again.status_code == 400 and again.json()["code"] == "local_only"


def test_deleting_a_profile_puts_its_books_back_on_the_general_rule(
    library, worker, manager, book
) -> None:
    profile = LoanRuleProfile.objects.create(library=library, name="Lançamento", loan_days=3)
    set_profile(worker, library, book, profile)
    assert client_for(manager).get(profiles_url(library)).json()[0]["items"] == 1
    assert client_for(worker).delete(profile_url(library, profile)).status_code == 403
    assert client_for(manager).delete(profile_url(library, profile)).status_code == 204
    book.refresh_from_db()
    assert book.rule_profile is None
    assert client_for(manager).get(profiles_url(library)).json() == []
    # Soft delete: the name can be used again.
    reuse = client_for(manager).post(profiles_url(library), {"name": "Lançamento"}, format="json")
    assert reuse.status_code == 201


def test_a_profile_of_another_library_is_refused(library, worker, book) -> None:
    from apps.libraries.tests.factories import make_library

    elsewhere = make_library("Outra", "11444777000161")
    foreign = LoanRuleProfile.objects.create(library=elsewhere, name="Rara", local_only=True)
    response = set_profile(worker, library, book, foreign)
    assert response.status_code == 400 and "rule_profile" in response.json()
