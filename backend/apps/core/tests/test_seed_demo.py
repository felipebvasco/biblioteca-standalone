from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.utils import timezone

from apps.catalog.models import Book
from apps.core.management.commands.seed_demo import DEMO_DOMAIN, demo_cpf
from apps.fines.models import Fine, FineStatus
from apps.libraries.models import (
    Library,
    LibraryMember,
    LibraryStaff,
    MemberBlock,
    MembershipRequest,
)
from apps.libraries.schedule import next_open_day
from apps.libraries.tests.factories import make_member, make_person
from apps.loans.models import Loan, LoanStatus, Reservation
from apps.privacy.models import DataProtectionOfficer

pytestmark = pytest.mark.django_db


@override_settings(DEBUG=True)
def test_demo_builds_every_situation_once():
    out = StringIO()
    call_command("seed_demo", stdout=out)
    today = timezone.localdate()

    assert LibraryStaff.objects.filter(user__email__endswith=DEMO_DOMAIN).count() == 3
    assert Book.objects.count() >= 100
    assert Book.objects.filter(rule_profile__local_only=True).count() == 3
    # Ana: on loan and waiting for pickup; Bruno: late and owing; Laura: paid online.
    ana, bruno = demo_cpf(4), demo_cpf(5)
    assert Loan.objects.filter(member__cpf=ana, status=LoanStatus.REQUESTED).exists()
    assert Loan.objects.filter(
        member__cpf=bruno, status=LoanStatus.ACTIVE, due_date__lt=today
    ).exists()
    assert Fine.objects.filter(member__cpf=bruno, status=FineStatus.OPEN).exists()
    assert Fine.objects.filter(member__cpf=demo_cpf(12), status=FineStatus.PENDING).exists()
    assert MemberBlock.objects.filter(user__cpf=demo_cpf(6)).exists()
    assert LibraryMember.objects.filter(user__cpf=demo_cpf(7), is_active=True).exists()
    assert MembershipRequest.objects.filter(user__cpf=demo_cpf(8), status="pending").exists()
    assert Reservation.objects.filter(status="waiting").count() == 2
    assert Loan.objects.filter(status=LoanStatus.RETURNED).count() >= 420
    assert "Demo#2026!" in out.getvalue()
    # Juliana (worker) is also a member, so the "Acessar como" switch can be tried.
    assert LibraryMember.objects.filter(user__cpf=demo_cpf(3), is_active=True).exists()
    # The privacy pages name a data protection officer.
    assert DataProtectionOfficer.objects.filter(library=Library.objects.get()).exists()
    # Moved-back loans still fall due on a day the library opens (never a holiday).
    library = Library.objects.get()
    for due in Loan.objects.filter(status=LoanStatus.ACTIVE).values_list("due_date", flat=True):
        assert next_open_day(library, due) == due
    # Everyone joined before their first loan (Membros: "Membro desde" before "Último empréstimo").
    for membership in LibraryMember.objects.select_related("user"):
        loans = Loan.objects.filter(member=membership.user, picked_up_at__isnull=False)
        first = loans.order_by("picked_up_at").values_list("picked_up_at", flat=True).first()
        assert first is None or membership.joined_at < first
        assert membership.joined_at < timezone.now() - timedelta(days=19)

    with pytest.raises(CommandError):
        call_command("seed_demo", stdout=StringIO())


def test_demo_refuses_outside_development():
    with pytest.raises(CommandError, match="development"):
        call_command("seed_demo", stdout=StringIO())


@override_settings(DEBUG=True)
def test_demo_refuses_a_library_with_people_unless_told():
    make_member(make_person(1), Library.objects.get())
    with pytest.raises(CommandError, match="--yes"):
        call_command("seed_demo", stdout=StringIO())
