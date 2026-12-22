"""Follow-ups from the first end-to-end browser test (change 006): the library's display
name and look in every email and screen, the card's date, and readable audit values."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.core import mail as django_mail
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.emails import send_verification_email
from apps.audit.viewer import _field_value
from apps.catalog.models import Copy, CopyCondition
from apps.libraries import services as libraries
from apps.libraries.cards import ensure_card
from apps.libraries.models import LibraryStaff, StaffRole
from apps.libraries.tests.factories import make_library, make_member, make_person

pytestmark = pytest.mark.django_db


@pytest.fixture
def library():
    library = make_library()
    library.display_name = "+Leitura Brasil"
    library.save()
    return library


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_account_emails_carry_the_library(library) -> None:
    """Sign-up and password emails are sent with no library given: one per installation."""
    send_verification_email(make_person(1))
    html = django_mail.outbox[-1].alternatives[0][0]
    assert ">+Leitura Brasil</td>" in html  # the header is the library's
    assert "Enviado pelo Hub dos Livros" in html or "Sent by Hub dos Livros" in html
    assert "your libraries in one place" not in html
    assert "+Leitura Brasil" in django_mail.outbox[-1].body  # the text footer too
    # The subject ends with the library's name, not the software's (change 008).
    subject = django_mail.outbox[-1].subject
    assert subject.endswith(" - +Leitura Brasil") and "Hub dos Livros" not in subject


def test_staff_invitation_uses_the_display_name(library) -> None:
    libraries.add_staff(
        library,
        cpf="12345678909",
        role=StaffRole.WORKER,
        full_name="Nova Pessoa",
        email="nova@example.com",
    )
    assert LibraryStaff.objects.filter(user__cpf="12345678909").exists()
    message = django_mail.outbox[-1]
    assert "+Leitura Brasil" in message.subject
    assert library.name not in message.subject


def test_catalog_names_the_library_by_its_display_name(library) -> None:
    member = make_person(2)
    make_member(member, library)
    data = client_for(member).get(reverse("books")).json()
    assert data["library"]["name"] == "+Leitura Brasil"


def test_card_date_is_the_local_day(library) -> None:
    """Joined at 23:30 in São Paulo is already the next day in UTC: the card shows the local day."""
    member = make_person(3)
    membership = make_member(member, library)
    membership.joined_at = datetime(2026, 12, 21, 23, 30, tzinfo=ZoneInfo("America/Sao_Paulo"))
    membership.save(update_fields=["joined_at"])
    ensure_card(member, library)
    card = client_for(member).get(reverse("my-card")).json()["card"]
    assert card["member_since"] == "2026-12-21"


def test_audit_shows_fixed_options_by_their_label() -> None:
    assert _field_value("condition", "repair", Copy) == str(CopyCondition.UNDER_REPAIR.label)
    assert _field_value("condition", "good", Copy) != "good"
    # Free text and unknown values are shown as they are.
    assert _field_value("notes", "repair", Copy) == "repair"
    assert _field_value("condition", "gone", Copy) == "gone"
