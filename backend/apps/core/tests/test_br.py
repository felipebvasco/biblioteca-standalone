import pytest
from django.core.exceptions import ValidationError

from apps.core.br import (
    is_valid_cnpj,
    is_valid_cpf,
    only_digits,
    validate_cep,
    validate_cnpj,
    validate_phone,
)

# Valid test numbers (generated; they belong to nobody).
VALID_CPFS = ["529.982.247-25", "52998224725", "111.444.777-35"]
VALID_CNPJS = ["11.222.333/0001-81", "11222333000181", "12.ABC.345/01DE-35"]


def test_only_digits() -> None:
    assert only_digits("529.982.247-25") == "52998224725"
    assert only_digits("") == ""


@pytest.mark.parametrize("cpf", VALID_CPFS)
def test_valid_cpf(cpf: str) -> None:
    assert is_valid_cpf(cpf)


@pytest.mark.parametrize(
    "cpf", ["529.982.247-24", "111.111.111-11", "123", "", "5299822472512", "abc.def.ghi-jk"]
)
def test_invalid_cpf(cpf: str) -> None:
    assert not is_valid_cpf(cpf)


@pytest.mark.parametrize("cnpj", VALID_CNPJS)
def test_valid_cnpj(cnpj: str) -> None:
    assert is_valid_cnpj(cnpj)


@pytest.mark.parametrize("cnpj", ["11.222.333/0001-82", "00000000000000", "1122233300018", ""])
def test_invalid_cnpj(cnpj: str) -> None:
    assert not is_valid_cnpj(cnpj)


def test_cnpj_check_digits_can_be_disabled(settings) -> None:
    settings.CNPJ_VALIDATE_CHECK_DIGITS = False
    validate_cnpj("11.222.333/0001-99")  # wrong digits, right format: accepted
    with pytest.raises(ValidationError):
        validate_cnpj("123")  # wrong format: still rejected


def test_cnpj_check_digits_enforced_when_enabled(settings) -> None:
    settings.CNPJ_VALIDATE_CHECK_DIGITS = True
    with pytest.raises(ValidationError):
        validate_cnpj("11.222.333/0001-99")


@pytest.mark.parametrize("cep", ["01310-100", "01310100"])
def test_valid_cep(cep: str) -> None:
    validate_cep(cep)


@pytest.mark.parametrize("cep", ["0131010", "00000-000", ""])
def test_invalid_cep(cep: str) -> None:
    with pytest.raises(ValidationError):
        validate_cep(cep)


@pytest.mark.parametrize("phone", ["(11) 98765-4321", "11987654321", "(11) 3333-4444"])
def test_valid_phone(phone: str) -> None:
    validate_phone(phone)


@pytest.mark.parametrize("phone", ["(11) 88765-4321", "(01) 98765-4321", "98765-4321", ""])
def test_invalid_phone(phone: str) -> None:
    with pytest.raises(ValidationError):
        validate_phone(phone)
