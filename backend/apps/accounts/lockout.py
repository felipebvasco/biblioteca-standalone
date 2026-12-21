from django.http import HttpRequest, JsonResponse
from django.utils.translation import gettext as _


def lockout_response(request: HttpRequest, *args, **kwargs) -> JsonResponse:
    """JSON response used by django-axes when a CPF is locked out."""
    return JsonResponse(
        {
            "code": "locked_out",
            "detail": _("Too many failed attempts. Try again in 15 minutes."),
        },
        status=429,
    )
