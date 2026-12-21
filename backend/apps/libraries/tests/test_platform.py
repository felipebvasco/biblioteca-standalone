import re

import pytest
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.libraries.models import Library, LibraryStaff, StaffRole

from .factories import CPFS, LIBRARY_PAYLOAD, make_library, make_person

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client() -> APIClient:
    admin = make_person(0, is_superuser=True, is_staff=True)
    client = APIClient()
    client.force_authenticate(admin)
    return client


def test_only_platform_admin_can_manage_libraries() -> None:
    client = APIClient()
    client.force_authenticate(make_person(1))
    assert client.get(reverse("platform-libraries")).status_code == 403


def test_create_library_invites_new_owner(admin_client: APIClient) -> None:
    payload = {
        **LIBRARY_PAYLOAD,
        "owner": {"cpf": "111.444.777-35", "full_name": "Dona Ana", "email": "ana@example.com"},
    }
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")

    assert response.status_code == 201, response.json()
    library = Library.objects.get()
    assert library.cnpj == "11222333000181"
    assert library.phone == "1133334444"
    owner = User.objects.get(cpf=CPFS[1])
    assert not owner.has_usable_password()
    assert owner.birth_date is None  # staff-only account: minimal data
    assert LibraryStaff.objects.get(user=owner).role == StaffRole.OWNER
    assert response.json()["owners"] == [{"full_name": "Dona Ana", "email": "ana@example.com"}]
    assert "invite=1" in mail.outbox[0].body


def test_create_library_with_existing_account_as_owner(admin_client: APIClient) -> None:
    existing = make_person(2)
    payload = {**LIBRARY_PAYLOAD, "owner": {"cpf": existing.cpf}}
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")

    assert response.status_code == 201
    assert LibraryStaff.objects.get(user=existing).role == StaffRole.OWNER
    assert "invite=1" not in mail.outbox[0].body


def test_create_library_requires_owner_data_for_unknown_cpf(admin_client: APIClient) -> None:
    payload = {**LIBRARY_PAYLOAD, "owner": {"cpf": "111.444.777-35"}}
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "account_data_required"
    assert not Library.objects.exists()  # nothing half-created


def test_create_library_requires_owner(admin_client: APIClient) -> None:
    response = admin_client.post(reverse("platform-libraries"), LIBRARY_PAYLOAD, format="json")
    assert response.status_code == 400
    assert "owner" in response.json()


def test_cnpj_format_always_checked(admin_client: APIClient, settings) -> None:
    settings.CNPJ_VALIDATE_CHECK_DIGITS = False
    payload = {**LIBRARY_PAYLOAD, "cnpj": "123", "owner": {"cpf": make_person(2).cpf}}
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")
    assert response.status_code == 400
    assert "cnpj" in response.json()


def test_fake_cnpj_accepted_when_check_digits_disabled(admin_client: APIClient, settings) -> None:
    settings.CNPJ_VALIDATE_CHECK_DIGITS = False
    payload = {
        **LIBRARY_PAYLOAD,
        "cnpj": "11.222.333/0001-99",
        "owner": {"cpf": make_person(2).cpf},
    }
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")
    assert response.status_code == 201


def test_suspend_library(admin_client: APIClient) -> None:
    library = make_library()
    response = admin_client.patch(
        reverse("platform-library-detail", args=[library.pk]), {"is_active": False}, format="json"
    )
    assert response.status_code == 200
    library.refresh_from_db()
    assert not library.is_active


def test_invited_owner_sets_password_and_logs_in(admin_client: APIClient) -> None:
    payload = {
        **LIBRARY_PAYLOAD,
        "owner": {"cpf": CPFS[1], "full_name": "Dona Ana", "email": "ana@example.com"},
    }
    admin_client.post(reverse("platform-libraries"), payload, format="json")
    uid, token = re.search(r"uid=([\w-]+)&token=([\w-]+)", mail.outbox[0].body).groups()

    client = APIClient()
    confirm = client.post(
        reverse("auth-password-reset-confirm"),
        {"uid": uid, "token": token, "new_password": "Senha#Forte2026"},
        format="json",
    )
    assert confirm.status_code == 200
    login = client.post(
        reverse("auth-login"), {"cpf": CPFS[1], "password": "Senha#Forte2026"}, format="json"
    )
    assert login.status_code == 200
    assert login.json()["staff_roles"][0]["role"] == "owner"


def test_duplicate_cnpj_refused(admin_client: APIClient) -> None:
    make_library(cnpj="11222333000181")
    payload = {**LIBRARY_PAYLOAD, "owner": {"cpf": make_person(2).cpf}}
    response = admin_client.post(reverse("platform-libraries"), payload, format="json")
    assert response.status_code == 400
    assert "cnpj" in response.json()


# make_library() stored with the same data LIBRARY_PAYLOAD sends (masked) from the form.
SAME_AS_PAYLOAD = {
    "name": "Biblioteca do Bairro",
    "email": "contato@bairro.example",
    "number": "200",
}


def test_edit_records_only_the_fields_that_changed(admin_client: APIClient) -> None:
    from apps.audit.models import Action, AuditEvent

    library = make_library(**SAME_AS_PAYLOAD)
    url = reverse("platform-library-detail", args=[library.pk])
    # The form sends every field, masked; only the phone is different.
    payload = {**LIBRARY_PAYLOAD, "phone": "(11) 98888-7777"}
    response = admin_client.patch(url, payload, format="json")
    assert response.status_code == 200, response.json()

    event = AuditEvent.objects.get(action=Action.LIBRARY_UPDATED)
    assert event.metadata["changes"] == {"phone": ["1133334444", "11988887777"]}

    rows = admin_client.get(reverse("platform-audit")).json()["results"]
    details = next(r for r in rows if r["action"] == Action.LIBRARY_UPDATED)["details"]
    assert [(d["label"], d["value"]) for d in details] == [
        ("telefone", "(11) 3333-4444 → (11) 98888-7777")
    ]


def test_saving_without_changes_records_nothing(admin_client: APIClient) -> None:
    from apps.audit.models import Action, AuditEvent

    library = make_library(**SAME_AS_PAYLOAD)
    url = reverse("platform-library-detail", args=[library.pk])
    assert admin_client.patch(url, LIBRARY_PAYLOAD, format="json").status_code == 200
    assert not AuditEvent.objects.filter(action=Action.LIBRARY_UPDATED).exists()
