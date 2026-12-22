from datetime import timedelta
from unittest import mock

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Guardian
from apps.fines import services as fines
from apps.fines.models import Fine
from apps.libraries.tests.factories import make_member, make_person
from apps.loans import services
from apps.loans.models import Loan
from apps.loans.tests.test_loans import client_for, give_back, pickup, request_book
from apps.notifications.models import Notice, NoticeKind
from apps.notifications.notify import send_daily

pytestmark = pytest.mark.django_db


@pytest.fixture
def emails(monkeypatch):
    """Tests never commit: run the after-commit work (emails, serving lines) right away."""
    monkeypatch.setattr(
        "django.db.transaction.on_commit", lambda func, using=None, robust=False: func()
    )
    return mail.outbox


def borrow(worker, member, library, book, *, due_in: int) -> Loan:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    Loan.objects.filter(pk=loan_id).update(due_date=timezone.localdate() + timedelta(days=due_in))
    return Loan.objects.get(pk=loan_id)


def minor_with_guardian(library, n=4):
    minor = make_person(n, birth_date=timezone.localdate() - timedelta(days=16 * 365 + 40))
    make_member(minor, library)
    Guardian.objects.create(
        minor=minor,
        full_name="Rosa Responsável",
        cpf="52998224725",
        phone="11999990000",
        email="rosa@example.com",
        relationship="mother",
    )
    return minor


def to(address):
    return [m for m in mail.outbox if m.to == [address]]


def test_request_email_is_html_and_in_the_members_language(library, member, book, emails):
    request_book(client_for(member), library, book)
    [message] = emails
    assert message.subject == f"Pronto para retirar: Dom Casmurro - {library.name}"
    assert "Retire no balcão da biblioteca até" in message.body
    html, kind = message.alternatives[0]
    assert kind == "text/html" and "Ver meus empréstimos" in html and "/loans" in html
    assert library.name in message.body.split("-- ")[-1]  # library contact in the footer

    member.language = "en"
    member.save()
    other = make_person(2, language="en")
    make_member(other, library)
    request_book(client_for(other), library, book)
    assert emails[-1].subject == f"Ready for pickup: Dom Casmurro - {library.name}"


def test_reminders_can_be_turned_off_but_line_arrivals_cannot(
    library, worker, member, book, emails
):
    response = client_for(member).patch(
        reverse("auth-preferences"), {"email_reminders": False, "language": "en"}, format="json"
    )
    assert response.json()["email_reminders"] is False and response.json()["language"] == "en"
    rival = make_member_and_get(library, 2)
    first = borrow(worker, rival, library, book, due_in=7)
    assert (
        request_book(client_for(make_member_and_get(library, 3)), library, book).status_code == 201
    )
    mail.outbox.clear()
    request = request_book(client_for(member), library, book)  # nothing free: join the line
    assert request.json()["code"] == "no_copy"
    client_for(member).post(reverse("book-reserve", args=[book.pk]))
    give_back(client_for(worker), library, first.pk)
    assert [m.subject for m in to(member.email)] == [
        f"Your turn in line: Dom Casmurro - {library.name}"
    ]
    assert to(rival.email)[0].subject.startswith("Devolução registrada")


def make_member_and_get(library, n):
    person = make_person(n)
    make_member(person, library)
    return person


def test_daily_warnings_late_reminders_and_no_duplicates(library, worker, member, book, emails):
    minor = minor_with_guardian(library)
    borrow(worker, member, library, book, due_in=2)
    late = borrow(worker, minor, library, book, due_in=-1)
    mail.outbox.clear()

    counts = send_daily()
    assert counts == {
        "due_soon": 1,
        "due_today": 0,
        "overdue": 2,
        "fine_reminder": 0,
        "fine_legal": 0,
    }
    assert to(member.email)[0].subject.startswith("Vence em breve: Dom Casmurro")
    minor_mail, guardian_mail = to(minor.email)[0], to("rosa@example.com")[0]
    assert "está 1 dia atrasado" in minor_mail.body and "R$ 1,67" in minor_mail.body
    assert "Olá, Rosa!" in guardian_mail.body
    assert "Pessoa Teste 4 ainda não devolveu" in guardian_mail.body
    assert "Preferências" not in guardian_mail.body  # guardians can't turn these off

    assert sum(send_daily().values()) == 0  # same day again: nothing new
    today = timezone.localdate()
    assert send_daily(today + timedelta(days=2))["due_today"] == 1
    assert send_daily(today + timedelta(days=6))["overdue"] == 1  # soon is now late
    assert send_daily(today + timedelta(days=7))["overdue"] == 2  # minor: 8 days, week 2
    assert Notice.objects.filter(loan=late, kind=NoticeKind.OVERDUE).count() == 4  # 2 x 2


def test_receipt_or_fine_email_at_return_and_guardian_copy(library, worker, member, book, emails):
    staff = client_for(worker)
    on_time = borrow(worker, member, library, book, due_in=3)
    mail.outbox.clear()
    give_back(staff, library, on_time.pk)
    assert [m.subject for m in emails] == [f"Devolução registrada: Dom Casmurro - {library.name}"]

    minor = minor_with_guardian(library)
    late = borrow(worker, minor, library, book, due_in=-3)
    mail.outbox.clear()
    staff.post(
        reverse("loan-return", args=[late.pk]),
        {"condition": "lost"},
        format="json",
    )
    assert {m.to[0] for m in emails} == {minor.email, "rosa@example.com"}
    guardian = to("rosa@example.com")[0]
    assert guardian.subject == f"Multa cobrada - {library.name}"
    assert "registrou Dom Casmurro (exemplar 000001) como perdido" in guardian.body
    assert "R$ 50,00" in guardian.body and "é cobrada de você" in guardian.body


def test_fine_reminders_with_the_exact_legal_text_and_closing_emails(
    library, worker, member, book, emails
):
    loan = borrow(worker, member, library, book, due_in=-2)
    give_back(client_for(worker), library, loan.pk)
    fine = Fine.objects.get(loan=loan)
    mail.outbox.clear()
    today = timezone.localdate()
    assert send_daily(today + timedelta(days=27))["fine_reminder"] == 0
    assert send_daily(today + timedelta(days=28))["fine_reminder"] == 1
    assert "Já se passou um mês desde a sua multa de R$ 3,33" in emails[-1].body
    assert send_daily(today + timedelta(days=56))["fine_legal"] == 1
    assert (
        "Sua multa de R$ 3,33 está em aberto há mais de 8 semanas. Se não for paga, a "
        "biblioteca poderá adotar as medidas legais cabíveis." in emails[-1].body
    )
    assert sum(send_daily(today + timedelta(days=60)).values()) == 0

    fines.pay_at_counter(fine, by=worker, method="pix")
    assert emails[-1].subject == f"Multa paga - {library.name}"
    assert "R$ 3,33" in emails[-1].body and "(Pix)" in emails[-1].body


def test_waived_and_expired_emails(library, worker, member, book, emails):
    loan = borrow(worker, member, library, book, due_in=-1)
    give_back(client_for(worker), library, loan.pk)
    fines.waive(Fine.objects.get(loan=loan), by=worker, reason="Primeira vez")
    assert emails[-1].subject == f"Multa perdoada - {library.name}"
    assert "Motivo: Primeira vez" in emails[-1].body

    request = services.request_loan(member, book)
    Loan.objects.filter(pk=request.pk).update(hold_until=timezone.localdate() - timedelta(days=1))
    mail.outbox.clear()
    services.expire_requests()
    assert emails[-1].subject == f"Pedido expirado: Dom Casmurro - {library.name}"


def test_email_problems_never_undo_the_change(library, member, book, emails):
    with mock.patch("apps.core.mail.EmailMultiAlternatives.send", side_effect=OSError):
        assert request_book(client_for(member), library, book).status_code == 201
    assert Loan.objects.filter(member=member).exists()
    assert not Notice.objects.exists()  # not logged: tried again next time


def test_scheduler_runs_each_job_once_a_day() -> None:
    with (
        mock.patch("apps.notifications.management.commands.run_scheduler.call_command") as run,
        mock.patch(
            "apps.notifications.management.commands.run_scheduler.timezone.localtime",
            return_value=timezone.localtime().replace(hour=9, minute=0),
        ),
    ):
        call_command("run_scheduler", "--once", stdout=open("/dev/null", "w"))  # noqa: SIM115
    assert [c.args[0] for c in run.call_args_list] == [
        "expire_loan_requests",
        "end_guardianships",
        "anonymize_deleted_accounts",
        "prune_audit_log",
        "send_notices",
    ]


def test_signup_language_is_saved() -> None:
    from rest_framework.test import APIClient

    from apps.accounts.models import User
    from apps.accounts.tests.factories import CPF_1, registration_payload

    client = APIClient(HTTP_ACCEPT_LANGUAGE="en")
    response = client.post(reverse("auth-register"), registration_payload(), format="json")
    assert response.status_code == 201
    assert User.objects.get(cpf=CPF_1).language == "en"
    # In English, ending with the installation's library (change 008).
    from apps.libraries.models import Library

    assert mail.outbox[-1].subject == f"Confirm your email - {Library.objects.get().brand_name}"
    assert "Confirm my email" in mail.outbox[-1].alternatives[0][0]
