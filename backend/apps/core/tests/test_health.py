from unittest import mock

import pytest
from django.db import DatabaseError
from django.urls import reverse
from rest_framework.test import APIClient


@pytest.fixture
def client() -> APIClient:
    return APIClient()


@pytest.mark.django_db
def test_health_reports_ok_when_database_is_reachable(client: APIClient) -> None:
    response = client.get(reverse("health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.django_db
def test_health_reports_error_when_database_is_unreachable(client: APIClient) -> None:
    with mock.patch("apps.core.views.connection.cursor", side_effect=DatabaseError):
        response = client.get(reverse("health"))

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "error"}


def test_health_does_not_require_login(client: APIClient) -> None:
    with mock.patch("apps.core.views.connection.cursor"):
        response = client.get(reverse("health"))

    assert response.status_code == 200
