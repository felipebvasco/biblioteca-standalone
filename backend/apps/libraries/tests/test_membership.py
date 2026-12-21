"""One library per installation: signing up is becoming a member."""

from datetime import date

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import registration_payload
from apps.audit.models import Action, AuditEvent
from apps.libraries.models import (
    Library,
    LibraryCard,
    LibraryMember,
    LibraryStaff,
    MembershipRequest,
    RequestStatus,
    StaffRole,
)

from .factories import give_role, make_library, make_member, make_person

pytestmark = pytest.mark.django_db


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def years_ago(years: int) -> str:
    today = date.today()
    return today.replace(year=today.year - years).isoformat()


# --- The library is a singleton ---------------------------------------------------------------


def test_a_second_library_is_refused_by_the_database() -> None:
    first = Library.get_solo()
    with pytest.raises(IntegrityError), transaction.atomic():
        Library.objects.create(
            name="Outra",
            cnpj="11444777000161",
            phone="1133334444",
            email="x@example.com",
            cep="01310100",
            street="Rua",
            number="1",
            neighborhood="Centro",
            city="São Paulo",
            state="SP",
        )
    assert list(Library.objects.all()) == [first]


def test_library_page_is_public_without_cnpj() -> None:
    response = APIClient().get(reverse("library-detail"))
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Biblioteca Central"
    assert "cnpj" not in body
    assert body["branding"]["name"] == "Biblioteca Central"
    assert body["membership"] == {"status": "anonymous", "rejection_reason": None}


def test_not_set_up_yet() -> None:
    Library.objects.all().delete()
    assert APIClient().get(reverse("library-detail")).status_code == 404
    response = APIClient().post(reverse("auth-register"), registration_payload(), format="json")
    assert response.status_code == 503
    assert response.json()["code"] == "not_configured"
    assert not User.objects.exists()


# --- Signing up is becoming a member -----------------------------------------------------------


def test_adult_sign_up_starts_the_membership_and_the_card() -> None:
    response = APIClient().post(reverse("auth-register"), registration_payload(), format="json")
    assert response.status_code == 201
    user = User.objects.get()
    membership = LibraryMember.objects.get(user=user, is_active=True)
    assert LibraryCard.objects.filter(user=user, revoked_at__isnull=True).count() == 1
    event = AuditEvent.objects.get(action=Action.MEMBER_JOINED)
    assert (event.actor, event.target_id) == (user, str(membership.pk))
    me = client_for(user).get(reverse("auth-me")).json()
    assert me["membership"] == {"status": "member", "rejection_reason": None}
    assert me["staff_role"] is None


def test_minor_sign_up_sends_a_membership_request() -> None:
    payload = registration_payload(
        birth_date=years_ago(16),
        guardian={
            "full_name": "Rosa Responsável",
            "cpf": "111.444.777-35",
            "phone": "(11) 98888-7777",
            "email": "rosa@example.com",
            "relationship": "mother",
        },
    )
    response = APIClient().post(reverse("auth-register"), payload, format="json")
    assert response.status_code == 201, response.json()
    user = User.objects.get(cpf="52998224725")
    assert not LibraryMember.objects.filter(user=user).exists()
    assert MembershipRequest.objects.get(user=user).status == RequestStatus.PENDING
    me = client_for(user).get(reverse("auth-me")).json()
    assert me["membership"]["status"] == "pending"


def test_becoming_a_member_later_needs_a_complete_profile() -> None:
    """Staff-only accounts (invited) hold only CPF, name and email."""
    staff_only = make_person(0, complete=False)
    response = client_for(staff_only).post(reverse("library-membership"))
    assert response.status_code == 400
    assert response.json()["code"] == "profile_incomplete"

    person = make_person(1)
    client = client_for(person)
    assert client.get(reverse("library-membership")).json()["status"] == "none"
    assert client.post(reverse("library-membership")).status_code == 204
    assert client.get(reverse("library-membership")).json()["status"] == "member"
    again = client.post(reverse("library-membership"))
    assert again.status_code == 400
    assert again.json()["code"] == "already_member"


def test_worker_can_also_be_a_member() -> None:
    library = make_library()
    person = make_person(0)
    give_role(person, library, StaffRole.WORKER)
    make_member(person, library)
    me = client_for(person).get(reverse("auth-me")).json()
    assert me["staff_role"]["role"] == "worker"
    assert me["membership"]["status"] == "member"


def test_leaving_is_no_longer_an_endpoint() -> None:
    """Ending the membership is the account deletion in Meu perfil."""
    from django.urls import NoReverseMatch

    with pytest.raises(NoReverseMatch):
        reverse("library-leave")


# --- Registration data (owners) ---------------------------------------------------------------


def test_owner_edits_the_registration_data_and_it_is_audited() -> None:
    library = make_library()
    owner = make_person(0)
    give_role(owner, library, StaffRole.OWNER)
    client = client_for(owner)
    assert client.get(reverse("library-registration")).json()["cnpj"] == "11222333000181"
    response = client.patch(
        reverse("library-registration"),
        {"name": "Biblioteca Nova", "phone": "(11) 3333-5555", "city": library.city},
        format="json",
    )
    assert response.status_code == 200, response.json()
    event = AuditEvent.objects.get(action=Action.LIBRARY_UPDATED)
    assert event.metadata["changes"] == {
        "name": ["Biblioteca Central", "Biblioteca Nova"],
        "phone": ["1133334444", "1133335555"],
    }


@pytest.mark.parametrize("role", [StaffRole.MANAGER, StaffRole.WORKER, None])
def test_only_owners_see_the_registration_data(role) -> None:
    person = make_person(0)
    if role:
        give_role(person, make_library(), role)
    assert client_for(person).get(reverse("library-registration")).status_code == 403


# --- Command line ------------------------------------------------------------------------------


def test_create_owner_promotes_an_existing_staff_member(capsys) -> None:
    library = make_library()
    worker = make_person(0)
    give_role(worker, library, StaffRole.WORKER)
    call_command("create_owner", cpf="529.982.247-25")
    assert LibraryStaff.objects.get(user=worker).role == StaffRole.OWNER
    assert "/reset-password?uid=" in capsys.readouterr().out
    event = AuditEvent.objects.get(action=Action.STAFF_UPDATED)
    assert event.metadata["command_line"] is True


def test_create_owner_invites_a_new_person() -> None:
    call_command("create_owner", cpf="11144477735", name="Nova Dona", email="Dona@Example.com")
    staff = LibraryStaff.objects.get(user__cpf="11144477735")
    assert (staff.role, staff.user.email) == (StaffRole.OWNER, "dona@example.com")
    with pytest.raises(CommandError):
        call_command("create_owner", cpf="39053344705")  # new person without name and email


def test_init_library_only_once() -> None:
    with pytest.raises(CommandError):
        call_command(
            "init_library",
            name="X",
            cnpj="11444777000161",
            phone="1133334444",
            email="x@example.com",
            cep="01310100",
            street="Rua",
            number="1",
            neighborhood="Centro",
            city="São Paulo",
            state="SP",
        )
    Library.objects.all().delete()
    call_command(
        "init_library",
        name="Biblioteca X",
        cnpj="11.444.777/0001-61",
        phone="(11) 3333-4444",
        email="x@example.com",
        cep="01310-100",
        street="Rua",
        number="1",
        neighborhood="Centro",
        city="São Paulo",
        state="SP",
    )
    assert Library.get_solo().cnpj == "11444777000161"
