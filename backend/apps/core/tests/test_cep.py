from unittest import mock

import pytest
import requests
from django.urls import reverse
from rest_framework.test import APIClient

# Lookups are cached in the shared cache, a database table.
pytestmark = pytest.mark.django_db


def _response(status: int, payload: dict | None = None) -> mock.Mock:
    response = mock.Mock(status_code=status)
    response.json.return_value = payload or {}
    response.raise_for_status.side_effect = (
        requests.HTTPError(str(status)) if status >= 400 else None
    )
    return response


BRASILAPI_OK = {
    "cep": "01310100",
    "state": "SP",
    "city": "São Paulo",
    "neighborhood": "Bela Vista",
    "street": "Avenida Paulista",
}
VIACEP_OK = {
    "cep": "01310-100",
    "logradouro": "Avenida Paulista",
    "bairro": "Bela Vista",
    "localidade": "São Paulo",
    "uf": "SP",
}
EXPECTED = {
    "cep": "01310100",
    "street": "Avenida Paulista",
    "neighborhood": "Bela Vista",
    "city": "São Paulo",
    "state": "SP",
}


@pytest.fixture
def client() -> APIClient:
    return APIClient()


def test_cep_from_brasilapi(client: APIClient) -> None:
    with mock.patch("apps.core.cep.requests.get", return_value=_response(200, BRASILAPI_OK)):
        response = client.get(reverse("cep-lookup", args=["01310-100"]))
    assert response.status_code == 200
    assert response.json() == EXPECTED


def test_cep_falls_back_to_viacep(client: APIClient) -> None:
    with mock.patch(
        "apps.core.cep.requests.get",
        side_effect=[requests.ConnectionError(), _response(200, VIACEP_OK)],
    ):
        response = client.get(reverse("cep-lookup", args=["01310100"]))
    assert response.status_code == 200
    assert response.json() == EXPECTED


def test_cep_not_found(client: APIClient) -> None:
    with mock.patch(
        "apps.core.cep.requests.get",
        side_effect=[_response(404), _response(200, {"erro": "true"})],
    ):
        response = client.get(reverse("cep-lookup", args=["99999999"]))
    assert response.status_code == 404
    assert response.json()["code"] == "cep_not_found"


def test_cep_services_down(client: APIClient) -> None:
    with mock.patch("apps.core.cep.requests.get", side_effect=requests.Timeout()):
        response = client.get(reverse("cep-lookup", args=["01310100"]))
    assert response.status_code == 503


def test_cep_invalid_format(client: APIClient) -> None:
    response = client.get(reverse("cep-lookup", args=["123"]))
    assert response.status_code == 400
