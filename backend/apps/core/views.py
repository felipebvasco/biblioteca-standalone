import logging

from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .br import only_digits
from .cep import CepNotFound, CepServiceUnavailable, lookup_cep

logger = logging.getLogger(__name__)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def health(request: Request) -> Response:
    """Report whether the API and its database are reachable.

    Public on purpose (used by the frontend and monitoring); exposes no data.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        logger.exception("Health check: database unreachable")
        return Response(
            {"status": "error", "database": "error"},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ok", "database": "ok"})


class CepThrottle(AnonRateThrottle):
    """Per-IP limit for the public CEP lookup."""

    scope = "cep"


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([CepThrottle])
def cep_lookup(request: Request, cep: str) -> Response:
    """Address for a CEP. Public because it is used on the sign-up form."""
    digits = only_digits(cep)
    if len(digits) != 8:
        return Response(
            {"code": "invalid_cep", "detail": _("Enter a valid CEP.")},
            status=status.HTTP_400_BAD_REQUEST,
        )
    try:
        address = lookup_cep(digits)
    except CepNotFound:
        return Response(
            {"code": "cep_not_found", "detail": _("CEP not found.")},
            status=status.HTTP_404_NOT_FOUND,
        )
    except CepServiceUnavailable:
        return Response(
            {"code": "cep_unavailable", "detail": _("The CEP lookup service is unavailable.")},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response(address.as_dict())


def csrf_failure(request, reason: str = "") -> JsonResponse:
    """JSON instead of Django's HTML page, so the frontend can show a proper message."""
    return JsonResponse(
        {
            "code": "csrf_failed",
            "detail": _("Your session expired. Reload the page and try again."),
        },
        status=status.HTTP_403_FORBIDDEN,
    )
