"""CEP (postal code) lookup, used to fill in addresses automatically.

Tries BrasilAPI first and falls back to ViaCEP. Lookups go through the backend so the
browser only talks to our own API.
"""

import logging
from dataclasses import asdict, dataclass

import requests

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5


@dataclass(frozen=True)
class Address:
    cep: str
    street: str
    neighborhood: str
    city: str
    state: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


class CepNotFound(Exception):
    pass


class CepServiceUnavailable(Exception):
    pass


def _from_brasilapi(cep: str) -> Address | None:
    response = requests.get(f"https://brasilapi.com.br/api/cep/v1/{cep}", timeout=TIMEOUT_SECONDS)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    data = response.json()
    return Address(
        cep=cep,
        street=data.get("street") or "",
        neighborhood=data.get("neighborhood") or "",
        city=data.get("city") or "",
        state=data.get("state") or "",
    )


def _from_viacep(cep: str) -> Address | None:
    response = requests.get(f"https://viacep.com.br/ws/{cep}/json/", timeout=TIMEOUT_SECONDS)
    if response.status_code in (400, 404):
        return None
    response.raise_for_status()
    data = response.json()
    if data.get("erro"):
        return None
    return Address(
        cep=cep,
        street=data.get("logradouro") or "",
        neighborhood=data.get("bairro") or "",
        city=data.get("localidade") or "",
        state=data.get("uf") or "",
    )


def lookup_cep(cep: str) -> Address:
    """Return the address for an 8-digit CEP.

    Raises CepNotFound if every provider says it does not exist, or
    CepServiceUnavailable if no provider could answer.
    """
    answered = False
    for provider in (_from_brasilapi, _from_viacep):
        try:
            address = provider(cep)
        except (requests.RequestException, ValueError):
            logger.warning("CEP provider %s failed", provider.__name__, exc_info=True)
            continue
        answered = True
        if address is not None:
            return address
    if answered:
        raise CepNotFound(cep)
    raise CepServiceUnavailable(cep)
