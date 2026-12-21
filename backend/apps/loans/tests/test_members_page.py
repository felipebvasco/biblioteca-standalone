from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.fines.models import Fine, FineReason
from apps.libraries.models import LibraryMember, MemberBlock
from apps.libraries.tests.factories import make_member, make_person
from apps.loans.models import Loan, LoanStatus, Reservation
from apps.loans.tests.test_loans import client_for, pickup, request_book
from apps.loans.views import months_ago

pytestmark = pytest.mark.django_db


def members(worker, library, **params):
    url = reverse("library-members")
    return client_for(worker).get(url, params)


def borrow(worker, member, library, book) -> Loan:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    return Loan.objects.get(pk=loan_id)


def test_months_ago_handles_short_months_and_years():
    from datetime import date

    assert months_ago(date(2026, 5, 31), 3) == date(2026, 2, 28)
    assert months_ago(date(2026, 2, 10), 3) == date(2025, 11, 10)
    assert months_ago(date(2026, 12, 10), 12) == date(2025, 12, 10)


def test_lists_members_with_totals_filters_and_counts(library, worker, member, book):
    # member: borrowed today (active) and is late on it, with a fine and a block.
    loan = borrow(worker, member, library, book)
    Loan.objects.filter(pk=loan.pk).update(due_date=timezone.localdate() - timedelta(days=2))
    Reservation.objects.create(member=member, library=library, book=book)
    other_loan = Loan.objects.create(
        library=library,
        member=member,
        copy=loan.copy,
        status=LoanStatus.RETURNED,
        hold_until=timezone.localdate(),
        picked_up_at=timezone.now() - timedelta(days=400),
    )
    Fine.objects.create(
        library=library,
        member=member,
        loan=other_loan,
        reason=FineReason.LATE,
        amount=Decimal("4.50"),
    )
    MemberBlock.objects.create(library=library, user=member, reason="x", created_by=worker)
    # quiet: never borrowed (inactive); minor: 16 years old.
    quiet = make_person(2)
    make_member(quiet, library)
    minor = make_person(3, birth_date=timezone.localdate() - timedelta(days=16 * 365))
    make_member(minor, library)
    gone = make_person(4)
    LibraryMember.objects.create(user=gone, library=library, is_active=False)
    # The old loan and the reservation were written directly, not through the services that
    # keep the totals: recount them as the migration does.
    from apps.libraries import member_totals

    member_totals.rebuild()

    data = members(worker, library).json()
    assert data["counts"] == {
        "all": 3,
        "active": 1,
        "late": 1,
        "fines": 1,
        "blocked": 1,
        "minor": 1,
        "inactive": 2,
    }
    row = next(r for r in data["results"] if r["id"] == member.id)
    assert row["loans_total"] == 2 and row["reservations_total"] == 1
    assert row["is_late"] and row["is_blocked"] and row["owed"] == "4.50" and row["is_active"]
    assert row["last_loan"] == timezone.localdate().isoformat()

    assert [r["id"] for r in members(worker, library, filter="inactive").json()["results"]] == [
        quiet.id,
        minor.id,
    ]
    assert [r["id"] for r in members(worker, library, filter="minor").json()["results"]] == [
        minor.id
    ]
    assert [r["id"] for r in members(worker, library, q="Teste 2").json()["results"]] == [quiet.id]
    by_loans = members(worker, library, sort="-loans").json()["results"]
    assert by_loans[0]["id"] == member.id
    assert AuditEvent.objects.filter(
        action=Action.PERSONAL_DATA_VIEWED, metadata__screen="members"
    ).exists()


def test_period_changes_who_is_active(library, worker, member, book):
    loan = borrow(worker, member, library, book)
    Loan.objects.filter(pk=loan.pk).update(picked_up_at=timezone.now() - timedelta(days=120))
    from apps.libraries import member_totals

    member_totals.rebuild()  # the pickup date was rewritten directly
    assert members(worker, library).json()["counts"]["active"] == 0
    data = members(worker, library, period=6).json()
    assert data["counts"]["active"] == 1 and data["period"] == 6
    assert members(worker, library, period=99).json()["period"] == 3


def test_only_staff_see_the_members_page(library, member):
    assert members(member, library).status_code == 403


def test_pickups_and_reservations_keep_the_member_totals(library, worker, member, book):
    """The services update the totals the Membros page sorts by (no recount per visit)."""
    from apps.catalog import services as catalog
    from apps.catalog.models import Book
    from apps.loans import services as loans

    borrow(worker, member, library, book)
    row = LibraryMember.objects.get(library=library, user=member)
    assert row.loans_total == 1 and row.last_loan_at is not None

    single = Book.objects.create(library=library, title="Único", age_rating="L")
    catalog.add_copies(single, 1)
    other = make_person(2)
    make_member(other, library)
    borrow(worker, other, library, single)
    loans.reserve(member, single)
    assert LibraryMember.objects.get(library=library, user=member).reservations_total == 1


def test_rebuild_member_totals_command_repairs_totals(library, worker, member, book):
    """Data written outside the services (an import, a partial restore) is recounted."""
    from io import StringIO

    from django.core.management import call_command

    borrow(worker, member, library, book)
    LibraryMember.objects.filter(user=member).update(loans_total=0, last_loan_at=None)
    out = StringIO()
    call_command("rebuild_member_totals", stdout=out)
    row = LibraryMember.objects.get(library=library, user=member)
    assert row.loans_total == 1 and row.last_loan_at is not None
    assert "memberships updated" in out.getvalue()
