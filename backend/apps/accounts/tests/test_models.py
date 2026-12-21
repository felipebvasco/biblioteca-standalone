from datetime import date

import pytest
from django.db import IntegrityError

from apps.accounts.models import User, age_on

from .factories import CPF_1, CPF_2, make_user


@pytest.mark.parametrize(
    ("birth", "today", "expected"),
    [
        (date(2000, 5, 20), date(2026, 5, 19), 25),
        (date(2000, 5, 20), date(2026, 5, 20), 26),
        (date(2008, 2, 29), date(2026, 2, 28), 17),
        (date(2008, 2, 29), date(2026, 3, 1), 18),
    ],
)
def test_age_on(birth: date, today: date, expected: int) -> None:
    assert age_on(birth, today) == expected


@pytest.mark.django_db
def test_create_user_normalizes_cpf_and_email() -> None:
    user = make_user(cpf="529.982.247-25", email="Maria@Example.COM")
    assert user.cpf == CPF_1
    assert user.email == "maria@example.com"
    assert user.check_password("Biblioteca#2026")
    assert not user.is_staff


@pytest.mark.django_db
def test_email_is_unique_case_insensitive() -> None:
    make_user(cpf=CPF_1, email="maria@example.com")
    with pytest.raises(IntegrityError):
        User.objects.create_user(
            cpf=CPF_2,
            email="MARIA@example.com",
            full_name="Outra Pessoa",
            birth_date=date(1990, 1, 1),
        )


@pytest.mark.django_db
def test_superuser_is_verified_platform_admin() -> None:
    admin = User.objects.create_superuser(
        cpf=CPF_2,
        email="admin@example.com",
        password="x",
        full_name="Admin",
        birth_date=date(1980, 1, 1),
    )
    assert admin.is_staff and admin.is_superuser
    assert admin.email_verified
