"""ISSN validation (magazines). No free service looks magazines up, so staff type them in."""

import re


class InvalidIssn(ValueError):
    pass


def normalize_issn(value: str) -> str:
    """The 8 characters of a valid ISSN (check digit may be X), without the hyphen."""
    raw = re.sub(r"[^0-9Xx]", "", value or "").upper()
    if len(raw) != 8 or not raw[:7].isdigit():
        raise InvalidIssn(value)
    total = sum(int(c) * (8 - i) for i, c in enumerate(raw[:7]))
    check = (11 - total % 11) % 11
    if raw[7] != ("X" if check == 10 else str(check)):
        raise InvalidIssn(value)
    return raw


def format_issn(raw: str) -> str:
    return f"{raw[:4]}-{raw[4:]}" if raw else ""
