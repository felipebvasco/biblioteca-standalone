import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.tests.factories import PASSWORD
from apps.libraries.models import StaffRole

from .factories import give_role, make_library, make_member, make_person

pytestmark = pytest.mark.django_db

THIRTY_MINUTES = 30 * 60


def login(client: APIClient, user, remember_me: bool = True):
    return client.post(
        reverse("auth-login"),
        {"cpf": user.cpf, "password": PASSWORD, "remember_me": remember_me},
        format="json",
    )


def test_staff_session_expires_after_30_idle_minutes_even_with_remember_me() -> None:
    person = make_person(1)
    give_role(person, make_library(), StaffRole.WORKER)
    client = APIClient()
    login(client, person, remember_me=True)

    assert client.session.get_expiry_age() == THIRTY_MINUTES
    client.get(reverse("auth-me"))  # activity keeps pushing the deadline forward
    assert client.session.get_expiry_age() == THIRTY_MINUTES


def test_staff_timeout_applies_while_acting_as_member() -> None:
    person = make_person(1)
    library = make_library()
    give_role(person, library, StaffRole.WORKER)
    make_member(person, make_library(name="Outra", cnpj="11444777000161"))
    client = APIClient()
    login(client, person)
    assert client.session.get_expiry_age() == THIRTY_MINUTES


def test_platform_admin_has_staff_timeout() -> None:
    admin = make_person(1, is_superuser=True, is_staff=True)
    client = APIClient()
    login(client, admin)
    assert client.session.get_expiry_age() == THIRTY_MINUTES


def test_visitor_keeps_remember_me() -> None:
    client = APIClient()
    login(client, make_person(1), remember_me=True)
    assert client.session.get_expiry_age() == 14 * 24 * 60 * 60


def test_me_lists_roles_for_the_switcher() -> None:
    person = make_person(1)
    library = make_library()
    give_role(person, library, StaffRole.MANAGER)
    client = APIClient()
    login(client, person)

    me = client.get(reverse("auth-me")).json()
    assert me["staff_roles"] == [
        {
            "library_id": library.pk,
            "library_name": "Biblioteca Central",
            "branding": HUB_LOOK,
            "role": "manager",
            "pending_requests": 0,
            "open_privacy_requests": 0,
        }
    ]
    assert me["is_platform_admin"] is False
    assert me["profile_complete"] is True


HUB_LOOK = {"name": "Biblioteca Central", "primary_color": None, "palette": None, "logo_url": None}


def test_deactivated_staff_role_disappears() -> None:
    person = make_person(1)
    staff = give_role(person, make_library())
    staff.is_active = False
    staff.save()
    client = APIClient()
    client.force_authenticate(person)
    assert client.get(reverse("auth-me")).json()["staff_roles"] == []
