from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Guardian
from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book, Copy, CopyCondition
from apps.fines.models import Fine, FineReason, FineStatus
from apps.fines.services import brl, late_fee
from apps.libraries.models import LibraryMember
from apps.libraries.tests.factories import make_member, make_person
from apps.loans.models import Loan, LoanSettings, LoanStatus
from apps.loans.tests.test_loans import client_for, give_back, pickup, request_book

pytestmark = pytest.mark.django_db


def delete_account(client):
    """Ending the membership = deleting the account (with the password)."""
    from apps.accounts.tests.factories import PASSWORD

    return client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")


def blocker_codes(response) -> set:
    return {b["code"] for b in response.json().get("blockers", [])}


def borrow(staff, member, library, book) -> Loan:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(staff, library, loan_id)
    return Loan.objects.get(pk=loan_id)


def late_by(loan: Loan, days: int) -> None:
    Loan.objects.filter(pk=loan.pk).update(due_date=timezone.localdate() - timedelta(days=days))
    loan.refresh_from_db()


def end(staff, library, loan, condition="good", charge=None):
    data = {"condition": condition}
    if charge is not None:
        data["charge"] = charge
    url = reverse("loan-return", args=[loan.pk])
    return staff.post(url, data, format="json")


def test_late_fee_is_a_thirtieth_of_the_value_per_day_capped_at_the_value(library, worker, member):
    book = Book.objects.create(
        library=library, title="Caro", age_rating="L", replacement_value=Decimal("60")
    )
    catalog.add_copies(book, 1)
    loan = borrow(client_for(worker), member, library, book)
    assert late_fee(loan) == (0, Decimal("0.00"))
    late_by(loan, 3)
    assert late_fee(loan) == (3, Decimal("6.00"))
    late_by(loan, 45)
    assert late_fee(loan) == (45, Decimal("60.00"))  # capped after 30 days
    # The person sees what is accruing; nothing is payable yet.
    mine = client_for(member).get(reverse("my-loans")).json()[0]
    assert mine["accrued_fee"] == "60.00" and mine["fine"] is None
    assert Fine.objects.count() == 0
    assert brl(Decimal("1234.5")) == "R$ 1.234,50"


def test_library_default_value_and_fine_on_return(library, worker, member, book) -> None:
    LoanSettings.objects.update_or_create(
        library=library, defaults={"default_replacement_value": Decimal("45")}
    )
    staff = client_for(worker)
    loan = borrow(staff, member, library, book)
    late_by(loan, 2)
    assert end(staff, library, loan).status_code == 200
    fine = Fine.objects.get(loan=loan)
    assert (fine.reason, fine.days_late, fine.amount, fine.status) == (
        FineReason.LATE,
        2,
        Decimal("3.00"),
        FineStatus.OPEN,
    )
    assert AuditEvent.objects.filter(action=Action.FINE_CHARGED).exists()
    staff.post(
        reverse("fine-waive", args=[fine.pk]),
        {"reason": "Combinado com a equipe"},
        format="json",
    )
    on_time = borrow(staff, member, library, book)
    end(staff, library, on_time)
    assert not Fine.objects.filter(loan=on_time).exists()


def test_one_charge_with_the_highest_fee(library, worker, member, book) -> None:
    staff = client_for(worker)
    # Late (R$ 5,00 after 3 days of a R$ 50 item) and damaged (R$ 12): one charge of R$ 12.
    loan = borrow(staff, member, library, book)
    late_by(loan, 3)
    end(staff, library, loan, condition="damaged", charge="12")
    fine = Fine.objects.get(loan=loan)
    assert (fine.reason, fine.late_fee, fine.damage_fee, fine.amount) == (
        FineReason.DAMAGE,
        Decimal("5.00"),
        Decimal("12.00"),
        Decimal("12.00"),
    )
    client_for(member).post(reverse("fine-pay-online", args=[fine.pk]))  # free the member
    staff.post(reverse("fine-confirm", args=[fine.pk]))
    # Late for long (R$ 50 cap) and damaged for R$ 10: the late fee wins.
    second = borrow(staff, member, library, Copy.objects.get(registration_number=2).book)
    late_by(second, 40)
    end(staff, library, second, condition="damaged", charge="10")
    fine = Fine.objects.get(loan=second)
    assert (fine.reason, fine.amount) == (FineReason.LATE, Decimal("50.00"))


def test_lost_item_charges_the_replacement_value(library, worker, member, book) -> None:
    staff = client_for(worker)
    loan = borrow(staff, member, library, book)
    late_by(loan, 6)  # late fee R$ 10, lower than the R$ 50 value
    response = end(staff, library, loan, condition="lost")
    assert response.json()["status"] == "lost"
    fine = Fine.objects.get(loan=loan)
    assert (fine.reason, fine.amount) == (FineReason.LOST, Decimal("50.00"))
    assert Copy.objects.get(pk=loan.copy_id).condition == CopyCondition.LOST
    assert AuditEvent.objects.filter(action=Action.LOAN_LOST).exists()
    history = client_for(member).get(reverse("my-loans"), {"scope": "history"}).json()
    assert history[0]["status"] == "lost" and history[0]["fine"]["amount"] == "50.00"


def test_unpaid_fines_block_borrowing_renewing_lines_and_leaving(library, worker, member, book):
    staff = client_for(worker)
    other = Book.objects.create(library=library, title="Outro", age_rating="L")
    catalog.add_copies(other, 1)
    keep = borrow(staff, member, library, other)
    late = borrow(staff, member, library, book)
    late_by(late, 1)
    end(staff, library, late)
    me = client_for(member)
    assert request_book(me, library, book).json()["code"] == "unpaid_fines"
    assert "R$ 1,67" in request_book(me, library, book).json()["detail"]
    assert me.post(reverse("loan-renew", args=[keep.pk])).json()["code"] == "unpaid_fines"
    reserve = me.post(reverse("book-reserve", args=[other.pk]))
    assert reserve.json()["code"] == "unpaid_fines"
    give_back(staff, library, keep.pk)
    assert blocker_codes(delete_account(me)) == {"unpaid_fine"}

    # Paid online: borrowing works again, ending the membership waits for the confirmation.
    fine = Fine.objects.get(loan=late)
    paid = me.post(reverse("fine-pay-online", args=[fine.pk])).json()
    assert paid["status"] == "pending"
    assert request_book(me, library, book).status_code == 201
    assert blocker_codes(delete_account(me)) == {"unpaid_fine"}
    staff.post(reverse("fine-confirm", args=[fine.pk]))
    assert delete_account(me).status_code == 200


def test_staff_confirm_register_and_waive(library, worker, member, book) -> None:
    staff = client_for(worker)
    fines = []
    people = [member, make_person(2), make_person(3)]
    for person in people[1:]:
        make_member(person, library)
    for person in people:
        loan = borrow(staff, person, library, book)
        late_by(loan, 1)
        end(staff, library, loan)
        fines.append(Fine.objects.get(loan=loan))
    online, counter, forgiven = fines

    client_for(member).post(reverse("fine-pay-online", args=[online.pk]))
    assert staff.post(reverse("fine-confirm", args=[online.pk])).json()["status"] == "paid"
    url = reverse("fine-pay", args=[counter.pk])
    assert staff.post(url, {"method": "online"}, format="json").status_code == 400
    paid = staff.post(url, {"method": "pix"}, format="json").json()
    assert (paid["status"], paid["payment_method"], paid["handled_by"]) == (
        "paid",
        "pix",
        worker.full_name,
    )
    url = reverse("fine-waive", args=[forgiven.pk])
    assert staff.post(url, {"reason": ""}, format="json").status_code == 400
    waived = staff.post(url, {"reason": "Primeira vez"}, format="json").json()
    assert (waived["status"], waived["waive_reason"]) == ("waived", "Primeira vez")
    assert staff.post(url, {"reason": "de novo"}, format="json").json()["code"] == "wrong_status"
    assert AuditEvent.objects.filter(action=Action.FINE_WAIVED).count() == 1
    assert client_for(member).post(url, {"reason": "eu"}, format="json").status_code == 403


def test_staff_list_with_aging_and_contact(library, worker, member, book) -> None:
    staff = client_for(worker)
    minor = make_person(4, birth_date=timezone.localdate() - timedelta(days=16 * 365 + 30))
    make_member(minor, library)
    recent = make_person(2)
    make_member(recent, library)
    Guardian.objects.create(
        minor=minor,
        full_name="Rosa Responsável",
        cpf="52998224725",
        phone="11999990000",
        email="rosa@example.com",
        relationship="mother",
    )
    ids = []
    for person, weeks in ((member, 9), (minor, 5), (recent, 0)):
        loan = borrow(staff, person, library, book)
        late_by(loan, 2)
        end(staff, library, loan)
        fine = Fine.objects.get(loan=loan)
        Fine.objects.filter(pk=fine.pk).update(created_at=timezone.now() - timedelta(weeks=weeks))
        ids.append(fine.pk)
    url = reverse("library-fines")
    body = staff.get(url).json()
    assert body["counts"] == {"pending": 0, "open": 3, "weeks4": 2, "weeks8": 1, "closed": 0}
    assert body["owed"] == "9.99"
    assert body["results"][0]["contact"] is None  # no contact data outside the aging lists
    weeks4 = staff.get(url, {"status": "weeks4"}).json()["results"]
    assert [f["id"] for f in weeks4] == ids[:2]
    guardian = weeks4[1]["contact"]
    assert guardian == {
        "name": "Rosa Responsável",
        "phone": "11999990000",
        "email": "rosa@example.com",
        "is_guardian": True,
    }
    assert weeks4[0]["contact"]["phone"] == member.phone
    assert AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()
    assert [f["id"] for f in staff.get(url, {"status": "weeks8"}).json()["results"]] == ids[:1]
    assert client_for(member).get(url).status_code == 403


def test_guardian_kept_while_fines_from_minority_are_unpaid(library, worker, book) -> None:
    staff = client_for(worker)
    minor = make_person(5, birth_date=timezone.localdate() - timedelta(days=17 * 365))
    make_member(minor, library)
    Guardian.objects.create(
        minor=minor,
        full_name="Rosa",
        cpf="52998224725",
        phone="11999990000",
        email="rosa@example.com",
        relationship="mother",
    )
    loan = borrow(staff, minor, library, book)
    late_by(loan, 1)
    end(staff, library, loan)
    fine = Fine.objects.get(loan=loan)
    assert fine.billed_to_guardian
    type(minor).objects.filter(pk=minor.pk).update(
        birth_date=timezone.localdate() - timedelta(days=19 * 365)
    )
    call_command("end_guardianships", stdout=open("/dev/null", "w"))  # noqa: SIM115
    assert Guardian.objects.filter(minor=minor).exists()
    staff.post(
        reverse("fine-waive", args=[fine.pk]),
        {"reason": "Combinado com a equipe"},
        format="json",
    )
    call_command("end_guardianships", stdout=open("/dev/null", "w"))  # noqa: SIM115
    assert not Guardian.objects.filter(minor=minor).exists()


def test_member_list_and_circulation_panel(library, worker, member, book) -> None:
    staff = client_for(worker)
    loan = borrow(staff, member, library, book)
    late_by(loan, 4)
    end(staff, library, loan)
    mine = client_for(member).get(reverse("my-fines")).json()
    assert mine[0]["amount"] == "6.67" and mine[0]["item"]["title"] == book.title
    panel = staff.get(reverse("circulation-member", args=[member.pk])).json()
    assert panel["fines"][0]["amount"] == "6.67"
    assert LibraryMember.objects.filter(user=member, library=library, is_active=True).exists()
    assert LoanStatus.LOST == "lost"
