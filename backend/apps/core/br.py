"""Brazilian data standards: validators, normalizers and reference data."""

import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

UF_CHOICES = [
    ("AC", "Acre"),
    ("AL", "Alagoas"),
    ("AP", "Amapá"),
    ("AM", "Amazonas"),
    ("BA", "Bahia"),
    ("CE", "Ceará"),
    ("DF", "Distrito Federal"),
    ("ES", "Espírito Santo"),
    ("GO", "Goiás"),
    ("MA", "Maranhão"),
    ("MT", "Mato Grosso"),
    ("MS", "Mato Grosso do Sul"),
    ("MG", "Minas Gerais"),
    ("PA", "Pará"),
    ("PB", "Paraíba"),
    ("PR", "Paraná"),
    ("PE", "Pernambuco"),
    ("PI", "Piauí"),
    ("RJ", "Rio de Janeiro"),
    ("RN", "Rio Grande do Norte"),
    ("RS", "Rio Grande do Sul"),
    ("RO", "Rondônia"),
    ("RR", "Roraima"),
    ("SC", "Santa Catarina"),
    ("SP", "São Paulo"),
    ("SE", "Sergipe"),
    ("TO", "Tocantins"),
]


def only_digits(value: str) -> str:
    """Strip everything except digits: "123.456.789-09" -> "12345678909"."""
    return re.sub(r"\D", "", value or "")


def normalize_cnpj(value: str) -> str:
    """Strip punctuation and uppercase (CNPJs may be alphanumeric since July 2026)."""
    return re.sub(r"[^0-9A-Za-z]", "", value or "").upper()


# --- CPF ------------------------------------------------------------------


def _cpf_check_digit(digits: str) -> int:
    weight = len(digits) + 1
    total = sum(int(d) * (weight - i) for i, d in enumerate(digits))
    return (total * 10) % 11 % 10


def is_valid_cpf(value: str) -> bool:
    cpf = only_digits(value)
    if len(cpf) != 11 or cpf == cpf[0] * 11:
        return False
    return _cpf_check_digit(cpf[:9]) == int(cpf[9]) and _cpf_check_digit(cpf[:10]) == int(cpf[10])


def validate_cpf(value: str) -> None:
    if not is_valid_cpf(value):
        raise ValidationError(_("Enter a valid CPF."), code="invalid_cpf")


# --- CNPJ -----------------------------------------------------------------
# Alphanumeric CNPJ (IN RFB 2.229/2024): 12 alphanumeric characters followed by
# 2 numeric check digits. Each character is worth its ASCII code minus 48, which
# keeps the classic numeric-only algorithm unchanged.

_CNPJ_FORMAT = re.compile(r"^[0-9A-Z]{12}[0-9]{2}$")
_CNPJ_WEIGHTS = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]


def _cnpj_check_digit(chars: str) -> int:
    weights = _CNPJ_WEIGHTS[-len(chars) :]
    total = sum((ord(c) - 48) * w for c, w in zip(chars, weights, strict=True))
    remainder = total % 11
    return 0 if remainder < 2 else 11 - remainder


def is_valid_cnpj(value: str, *, check_digits: bool = True) -> bool:
    cnpj = normalize_cnpj(value)
    if not _CNPJ_FORMAT.match(cnpj) or cnpj == cnpj[0] * 14:
        return False
    if not check_digits:
        return True
    return _cnpj_check_digit(cnpj[:12]) == int(cnpj[12]) and _cnpj_check_digit(cnpj[:13]) == int(
        cnpj[13]
    )


def validate_cnpj(value: str) -> None:
    """Validate a CNPJ. Check digits are verified only if CNPJ_VALIDATE_CHECK_DIGITS is on."""
    check_digits = getattr(settings, "CNPJ_VALIDATE_CHECK_DIGITS", True)
    if not is_valid_cnpj(value, check_digits=check_digits):
        raise ValidationError(_("Enter a valid CNPJ."), code="invalid_cnpj")


# --- CEP and phone ----------------------------------------------------------


def validate_cep(value: str) -> None:
    cep = only_digits(value)
    if len(cep) != 8 or cep == "00000000":
        raise ValidationError(_("Enter a valid CEP."), code="invalid_cep")


def validate_phone(value: str) -> None:
    """Brazilian phone with area code: 10 digits (landline) or 11 digits (mobile, starts with 9)."""
    phone = only_digits(value)
    valid = (
        len(phone) in (10, 11)
        and phone[0] != "0"
        and phone[1] != "0"
        and (len(phone) == 10 or phone[2] == "9")
    )
    if not valid:
        raise ValidationError(_("Enter a valid phone number with area code."), code="invalid_phone")
