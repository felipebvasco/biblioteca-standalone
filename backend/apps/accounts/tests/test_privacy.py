import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import PASSWORD
from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.fines.models import Fine, FineReason
from apps.libraries.models import LibraryMember, StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person
from apps.loans.models import Loan, LoanStatus
from apps.loans.tests.test_loans import client_for, pickup, request_book

pytestmark = pytest.mark.django_db


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def worker(library):
    person = make_person(0)
    give_role(person, library, StaffRole.WORKER)
    return person


@pytest.fixture
def member(library):
    person = make_person(1)
    make_member(person, library)
    return person


@pytest.fixture
def book(library):
    book = Book.objects.create(library=library, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(book, 2)
    return book


def link_params(body: str) -> dict:
    url = re.search(r"https?://\S+", body).group(0)
    return dict(re.findall(r"(uid|token)=([^&\s]+)", url))


# --- Profile ---------------------------------------------------------------------------------


def test_member_changes_contact_data_but_not_name_or_birth_date(member) -> None:
    client = client_for(member)
    response = client.patch(
        reverse("auth-me"),
        {"phone": "(21) 99999-8888", "city": "Rio de Janeiro", "state": "rj", "full_name": "Outro"},
        format="json",
    )
    assert response.status_code == 200
    member.refresh_from_db()
    assert member.phone == "21999998888" and member.city == "Rio de Janeiro"
    assert member.state == "RJ"
    assert member.full_name == "Pessoa Teste 1"  # only at the library
    event = AuditEvent.objects.get(action=Action.PROFILE_UPDATED)
    assert event.metadata["fields"] == ["city", "phone", "state"]  # names, never values


def test_member_cannot_blank_a_required_field(member) -> None:
    response = client_for(member).patch(reverse("auth-me"), {"street": " "}, format="json")
    assert response.status_code == 400
    assert "street" in response.json()


# --- Email change ----------------------------------------------------------------------------


def test_new_email_takes_effect_only_after_its_link(member) -> None:
    client = client_for(member)
    response = client.post(
        reverse("auth-email-change"), {"email": "Nova@Example.com"}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["pending_email"] == "nova@example.com"
    member.refresh_from_db()
    assert member.email == "pessoa1@example.com"  # still the old one
    assert mail.outbox[-1].to == ["nova@example.com"]

    params = link_params(mail.outbox[-1].body)
    confirm = APIClient().post(reverse("auth-confirm-email"), params, format="json")
    assert confirm.status_code == 200
    member.refresh_from_db()
    assert member.email == "nova@example.com" and member.pending_email == ""
    # The old address is told about it.
    assert mail.outbox[-1].to == ["pessoa1@example.com"]
    # Single use.
    assert APIClient().post(reverse("auth-confirm-email"), params, format="json").status_code == 400
    assert AuditEvent.objects.filter(action=Action.EMAIL_CHANGED).exists()


def test_email_of_another_account_is_refused(member, worker) -> None:
    response = client_for(member).post(
        reverse("auth-email-change"), {"email": worker.email.upper()}, format="json"
    )
    assert response.status_code == 400


# --- Export ----------------------------------------------------------------------------------


def test_export_as_json_and_pdf(library, worker, member, book) -> None:
    from apps.libraries import cards

    cards.ensure_card(member, library)
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    client = client_for(member)

    response = client.get(reverse("auth-export"))
    assert response.status_code == 200
    assert "attachment" in response["Content-Disposition"]
    data = response.json()
    assert data["account"]["cpf"] == member.cpf
    assert data["loans"][0]["item"] == "Dom Casmurro"
    assert data["memberships"][0]["library"] == library.name
    assert data["library_cards"]

    pdf = client.get(reverse("auth-export"), {"kind": "pdf"})
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")
    assert AuditEvent.objects.filter(action=Action.DATA_EXPORTED).count() == 2


# --- Deletion --------------------------------------------------------------------------------


def test_deletion_is_blocked_by_loans_fines_and_staff_roles(library, worker, member, book) -> None:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    blockers = client_for(member).get(reverse("auth-delete-account")).json()["blockers"]
    assert [b["code"] for b in blockers] == ["open_loan"]

    Loan.objects.filter(pk=loan_id).update(status=LoanStatus.RETURNED)
    Fine.objects.create(
        library=library,
        member=member,
        loan_id=loan_id,
        reason=FineReason.LATE,
        amount="12.50",
    )
    response = client_for(member).post(
        reverse("auth-delete-account"), {"password": PASSWORD}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["blockers"][0] == {
        "code": "unpaid_fine",
        "library": library.name,
        "count": 1,
        "amount": "12.50",
    }
    staff = client_for(worker).get(reverse("auth-delete-account")).json()["blockers"]
    assert staff[0]["code"] == "staff_role" and staff[0]["role"] == "worker"
    member.refresh_from_db()
    assert member.is_active


def test_deletion_waits_30_days_and_logging_in_cancels_it(
    library, member, book, django_capture_on_commit_callbacks
) -> None:
    request_book(client_for(member), library, book)  # waiting for pickup: cancelled
    client = client_for(member)
    wrong = client.post(reverse("auth-delete-account"), {"password": "nope"}, format="json")
    assert wrong.status_code == 400 and "password" in wrong.json()

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            reverse("auth-delete-account"), {"password": PASSWORD}, format="json"
        )
    assert response.status_code == 200
    member.refresh_from_db()
    assert not member.is_active and member.deletion_pending
    assert not LibraryMember.objects.get(user=member).is_active
    assert Loan.objects.get(member=member).status == LoanStatus.CANCELLED
    assert "deleted" in mail.outbox[-1].subject or "excluída" in mail.outbox[-1].subject

    # Logging in again within 30 days brings everything back.
    with django_capture_on_commit_callbacks(execute=True):
        login = APIClient().post(
            reverse("auth-login"), {"cpf": member.cpf, "password": PASSWORD}, format="json"
        )
    assert login.status_code == 200 and login.json()["deletion_cancelled"] is True
    assert "cancel" in mail.outbox[-1].subject.lower()
    member.refresh_from_db()
    assert member.is_active and member.deletion_requested_at is None
    assert LibraryMember.objects.get(user=member).is_active
    assert AuditEvent.objects.filter(action=Action.DELETION_CANCELLED).exists()


def test_after_the_grace_period_the_account_is_anonymized(library, member, book) -> None:
    client_for(member).post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")
    cpf = member.cpf
    # Not yet: still inside the 30 days.
    call_command("anonymize_deleted_accounts")
    assert User.objects.filter(cpf=cpf).exists()

    User.objects.filter(pk=member.pk).update(
        deletion_requested_at=timezone.now() - timedelta(days=31)
    )
    call_command("anonymize_deleted_accounts")
    member.refresh_from_db()
    assert member.anonymized_at is not None
    assert member.cpf.startswith("X") and member.email.endswith("@anonimo.invalid")
    assert member.phone == "" and member.birth_date is None
    assert not member.has_usable_password()
    # The CPF is free for a new account; the old login no longer works.
    login = APIClient().post(
        reverse("auth-login"), {"cpf": cpf, "password": PASSWORD}, format="json"
    )
    assert login.status_code == 400
    assert AuditEvent.objects.filter(action=Action.ACCOUNT_ANONYMIZED).exists()


def test_a_deleted_account_session_stops_working(member) -> None:
    client = APIClient()
    client.post(reverse("auth-login"), {"cpf": member.cpf, "password": PASSWORD}, format="json")
    assert client.get(reverse("auth-me")).status_code == 200
    other = APIClient()
    other.post(reverse("auth-login"), {"cpf": member.cpf, "password": PASSWORD}, format="json")
    client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")
    # Logged out everywhere, not only in the browser that asked.
    assert other.get(reverse("auth-me")).status_code == 403
