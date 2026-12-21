import re
from datetime import timedelta

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User

from .factories import CPF_1, PASSWORD, make_user, registration_payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def _link_params(body: str) -> dict[str, str]:
    match = re.search(r"\?uid=([\w-]+)&token=([\w-]+)", body)
    assert match, body
    return {"uid": match.group(1), "token": match.group(2)}


# --- Registration -------------------------------------------------------------


def test_register_creates_unverified_user_and_sends_email(client: APIClient) -> None:
    response = client.post(reverse("auth-register"), registration_payload(), format="json")

    assert response.status_code == 201, response.json()
    user = User.objects.get(cpf=CPF_1)
    assert user.email == "maria@example.com"
    assert user.phone == "11987654321"
    assert user.cep == "01310100"
    assert not user.email_verified
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["maria@example.com"]
    assert "/verify-email?uid=" in mail.outbox[0].body


def test_register_email_follows_request_language(client: APIClient) -> None:
    client.post(
        reverse("auth-register"),
        registration_payload(),
        format="json",
        HTTP_ACCEPT_LANGUAGE="en",
    )
    assert mail.outbox[0].subject.startswith("Confirm your email")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("cpf", "529.982.247-24"),
        ("phone", "123"),
        ("cep", "123"),
        ("state", "XX"),
        ("full_name", "Maria"),
        ("password", "12345678"),
    ],
)
def test_register_rejects_invalid_fields(client: APIClient, field: str, value: str) -> None:
    response = client.post(
        reverse("auth-register"), registration_payload(**{field: value}), format="json"
    )
    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.parametrize("missing", ["phone", "cep", "street", "number", "city", "state"])
def test_register_requires_all_personal_data(client: APIClient, missing: str) -> None:
    payload = registration_payload()
    del payload[missing]
    response = client.post(reverse("auth-register"), payload, format="json")
    assert response.status_code == 400
    assert missing in response.json()


def test_register_rejects_duplicate_cpf_and_email(client: APIClient) -> None:
    make_user()
    response = client.post(reverse("auth-register"), registration_payload(), format="json")
    assert response.status_code == 400
    assert {"cpf", "email"} <= response.json().keys()


GUARDIAN = {
    "full_name": "Joana da Silva",
    "cpf": "153.509.460-56",
    "phone": "(11) 91234-5678",
    "email": "joana@example.com",
    "relationship": "mother",
}


def years_ago(years: int):
    today = timezone.localdate()
    return (today.replace(year=today.year - years) - timedelta(days=1)).isoformat()


@pytest.mark.parametrize(
    ("years", "guardian", "accepted"),
    [(14, True, False), (16, False, False), (16, True, True), (18, False, True)],
)
def test_register_age_rules(client: APIClient, years: int, guardian: bool, accepted: bool) -> None:
    payload = registration_payload(birth_date=years_ago(years))
    if guardian:
        payload["guardian"] = GUARDIAN
    response = client.post(reverse("auth-register"), payload, format="json")
    assert (response.status_code == 201) is accepted, response.json()


def test_register_minor_stores_guardian(client: APIClient) -> None:
    payload = registration_payload(birth_date=years_ago(16), guardian=GUARDIAN)
    client.post(reverse("auth-register"), payload, format="json")

    user = User.objects.get(cpf=CPF_1)
    assert user.is_minor()
    assert user.guardian.cpf == "15350946056"
    assert user.guardian.phone == "11912345678"
    assert user.guardian.get_relationship_display() == "Mãe"


def test_register_minor_requires_guardian_message(client: APIClient) -> None:
    response = client.post(
        reverse("auth-register"), registration_payload(birth_date=years_ago(16)), format="json"
    )
    assert "guardian" in response.json()


def test_guardian_must_be_another_person(client: APIClient) -> None:
    payload = registration_payload(
        birth_date=years_ago(16),
        guardian={**GUARDIAN, "cpf": CPF_1, "email": "maria@example.com"},
    )
    response = client.post(reverse("auth-register"), payload, format="json")
    assert response.status_code == 400
    assert {"cpf", "email"} <= response.json()["guardian"].keys()


def test_adult_guardian_data_is_ignored(client: APIClient) -> None:
    payload = registration_payload(guardian=GUARDIAN)
    client.post(reverse("auth-register"), payload, format="json")
    assert not hasattr(User.objects.get(cpf=CPF_1), "guardian")


# --- Email verification -----------------------------------------------------------


def test_verify_email_with_link_from_email(client: APIClient) -> None:
    client.post(reverse("auth-register"), registration_payload(), format="json")
    params = _link_params(mail.outbox[0].body)

    response = client.post(reverse("auth-verify-email"), params, format="json")

    assert response.status_code == 200
    assert User.objects.get(cpf=CPF_1).email_verified
    # Tokens are single-use.
    again = client.post(reverse("auth-verify-email"), params, format="json")
    assert again.status_code == 400


def test_verify_email_rejects_bad_token(client: APIClient) -> None:
    user = make_user(verified=False)
    response = client.post(
        reverse("auth-verify-email"), {"uid": "MQ", "token": "nope"}, format="json"
    )
    assert response.status_code == 400
    user.refresh_from_db()
    assert not user.email_verified


def test_resend_verification_does_not_reveal_accounts(client: APIClient) -> None:
    make_user(verified=False)
    known = client.post(
        reverse("auth-resend-verification"), {"email": "maria@example.com"}, format="json"
    )
    unknown = client.post(
        reverse("auth-resend-verification"), {"email": "nobody@example.com"}, format="json"
    )
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(mail.outbox) == 1


# --- Login / logout / me -------------------------------------------------------------


def test_login_with_formatted_cpf(client: APIClient) -> None:
    make_user()
    response = client.post(
        reverse("auth-login"), {"cpf": "529.982.247-25", "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200
    assert response.json()["cpf"] == CPF_1

    me = client.get(reverse("auth-me"))
    assert me.status_code == 200
    assert me.json()["full_name"] == "Maria da Silva"


def test_login_without_remember_me_ends_with_browser(client: APIClient) -> None:
    make_user()
    client.post(reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json")
    assert client.session.get_expire_at_browser_close()


def test_login_with_remember_me_lasts_two_weeks(client: APIClient) -> None:
    make_user()
    client.post(
        reverse("auth-login"),
        {"cpf": CPF_1, "password": PASSWORD, "remember_me": True},
        format="json",
    )
    assert not client.session.get_expire_at_browser_close()
    assert client.session.get_expiry_age() == int(timedelta(days=14).total_seconds())


def test_login_rejects_wrong_password(client: APIClient) -> None:
    make_user()
    response = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": "wrong"}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_credentials"


def test_login_requires_verified_email(client: APIClient) -> None:
    make_user(verified=False)
    response = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 403
    assert response.json()["code"] == "email_not_verified"
    assert client.get(reverse("auth-me")).status_code == 403


def test_login_rejects_inactive_user(client: APIClient) -> None:
    make_user(is_active=False)
    response = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 400


def test_lockout_after_five_failures(client: APIClient) -> None:
    make_user()
    for _ in range(5):
        client.post(reverse("auth-login"), {"cpf": CPF_1, "password": "wrong"}, format="json")

    # Even the right password is refused while locked out.
    response = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 429
    assert response.json()["code"] == "locked_out"


def test_logout(client: APIClient) -> None:
    make_user()
    client.post(reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json")
    assert client.post(reverse("auth-logout")).status_code == 204
    assert client.get(reverse("auth-me")).status_code == 403


def test_me_requires_login(client: APIClient) -> None:
    assert client.get(reverse("auth-me")).status_code == 403


def test_login_enforces_csrf() -> None:
    make_user()
    client = APIClient(enforce_csrf_checks=True)
    blocked = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": PASSWORD}, format="json"
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "csrf_failed"

    client.get(reverse("auth-csrf"))
    token = client.cookies["csrftoken"].value
    allowed = client.post(
        reverse("auth-login"),
        {"cpf": CPF_1, "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert allowed.status_code == 200


# --- Password reset ----------------------------------------------------------------------


def test_password_reset_flow(client: APIClient) -> None:
    make_user()
    response = client.post(
        reverse("auth-password-reset"), {"email": "MARIA@example.com"}, format="json"
    )
    assert response.status_code == 200
    params = _link_params(mail.outbox[0].body)

    new_password = "Outra#Senha2026"
    confirm = client.post(
        reverse("auth-password-reset-confirm"),
        {**params, "new_password": new_password},
        format="json",
    )
    assert confirm.status_code == 200

    login = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": new_password}, format="json"
    )
    assert login.status_code == 200
    # The reset link cannot be reused.
    reuse = client.post(
        reverse("auth-password-reset-confirm"),
        {**params, "new_password": "Mais#Uma2026x"},
        format="json",
    )
    assert reuse.status_code == 400


def test_password_reset_does_not_reveal_accounts(client: APIClient) -> None:
    response = client.post(
        reverse("auth-password-reset"), {"email": "nobody@example.com"}, format="json"
    )
    assert response.status_code == 200
    assert mail.outbox == []


def test_password_reset_rejects_weak_password(client: APIClient) -> None:
    make_user()
    client.post(reverse("auth-password-reset"), {"email": "maria@example.com"}, format="json")
    params = _link_params(mail.outbox[0].body)
    response = client.post(
        reverse("auth-password-reset-confirm"), {**params, "new_password": "123"}, format="json"
    )
    assert response.status_code == 400
    assert "new_password" in response.json()


def test_password_reset_unlocks_account(client: APIClient) -> None:
    make_user()
    for _ in range(5):
        client.post(reverse("auth-login"), {"cpf": CPF_1, "password": "wrong"}, format="json")
    client.post(reverse("auth-password-reset"), {"email": "maria@example.com"}, format="json")
    params = _link_params(mail.outbox[0].body)
    client.post(
        reverse("auth-password-reset-confirm"),
        {**params, "new_password": "Outra#Senha2026"},
        format="json",
    )
    login = client.post(
        reverse("auth-login"), {"cpf": CPF_1, "password": "Outra#Senha2026"}, format="json"
    )
    assert login.status_code == 200
