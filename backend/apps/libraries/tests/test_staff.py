import pytest
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

from apps.libraries.models import LibraryStaff, StaffRole

from .factories import CPFS, give_role, make_library, make_person

pytestmark = pytest.mark.django_db


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def owner(library):
    person = make_person(0)
    give_role(person, library, StaffRole.OWNER)
    return person


@pytest.fixture
def owner_client(owner) -> APIClient:
    client = APIClient()
    client.force_authenticate(owner)
    return client


def staff_url(library, *rest) -> str:
    if rest:
        return reverse("library-staff-detail", args=[library.pk, *rest])
    return reverse("library-staff", args=[library.pk])


@pytest.mark.parametrize("role", [StaffRole.MANAGER, StaffRole.WORKER])
def test_only_owner_manages_staff(library, role) -> None:
    person = make_person(1)
    give_role(person, library, role)
    client = APIClient()
    client.force_authenticate(person)
    assert client.get(staff_url(library)).status_code == 403


def test_owner_of_another_library_has_no_access(library) -> None:
    other = make_library(name="Outra", cnpj="11444777000161")
    person = make_person(1)
    give_role(person, other, StaffRole.OWNER)
    client = APIClient()
    client.force_authenticate(person)
    assert client.get(staff_url(library)).status_code == 403


def test_add_existing_account_as_worker(owner_client, library) -> None:
    person = make_person(1)
    response = owner_client.post(
        staff_url(library), {"cpf": person.cpf, "role": "worker"}, format="json"
    )
    assert response.status_code == 201, response.json()
    assert response.json()["invitation_pending"] is False
    assert LibraryStaff.objects.get(user=person).role == StaffRole.WORKER
    assert "Biblioteca Central" in mail.outbox[0].subject


def test_invite_new_person(owner_client, library) -> None:
    response = owner_client.post(
        staff_url(library),
        {"cpf": CPFS[2], "role": "manager", "full_name": "Novo Gerente", "email": "g@example.com"},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["invitation_pending"] is True
    assert "invite=1" in mail.outbox[0].body


def test_cannot_add_same_person_twice(owner_client, library) -> None:
    person = make_person(1)
    give_role(person, library)
    response = owner_client.post(
        staff_url(library), {"cpf": person.cpf, "role": "manager"}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "already_staff"


def test_person_can_be_staff_in_two_libraries(owner_client, library) -> None:
    person = make_person(1)
    give_role(person, make_library(name="Outra", cnpj="11444777000161"))
    response = owner_client.post(
        staff_url(library), {"cpf": person.cpf, "role": "worker"}, format="json"
    )
    assert response.status_code == 201


def test_change_role_and_deactivate(owner_client, library) -> None:
    staff = give_role(make_person(1), library, StaffRole.WORKER)

    promoted = owner_client.patch(staff_url(library, staff.pk), {"role": "manager"}, format="json")
    assert promoted.json()["role"] == "manager"

    removed = owner_client.patch(staff_url(library, staff.pk), {"is_active": False}, format="json")
    assert removed.json()["is_active"] is False


def test_last_owner_cannot_leave_or_be_demoted(owner_client, owner, library) -> None:
    staff = LibraryStaff.objects.get(user=owner)
    demote = owner_client.patch(staff_url(library, staff.pk), {"role": "manager"}, format="json")
    leave = owner_client.patch(staff_url(library, staff.pk), {"is_active": False}, format="json")
    assert demote.status_code == leave.status_code == 400
    assert demote.json()["code"] == "last_owner"


def test_owner_can_step_down_when_another_owner_exists(owner_client, owner, library) -> None:
    give_role(make_person(1), library, StaffRole.OWNER)
    staff = LibraryStaff.objects.get(user=owner)
    response = owner_client.patch(staff_url(library, staff.pk), {"role": "manager"}, format="json")
    assert response.status_code == 200


def test_send_password_link(owner_client, library) -> None:
    staff = give_role(make_person(1), library)
    response = owner_client.post(
        reverse("library-staff-password-link", args=[library.pk, staff.pk])
    )
    assert response.status_code == 204
    assert "/reset-password?uid=" in mail.outbox[0].body


def test_suspended_library_blocks_staff(owner_client, library) -> None:
    library.is_active = False
    library.save()
    assert owner_client.get(staff_url(library)).status_code == 404
