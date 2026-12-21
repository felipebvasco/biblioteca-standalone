from django.http import JsonResponse
from django.utils.translation import gettext as _

from .services import pending_documents

# Reachable before accepting: logging in/out, reading and accepting the documents.
ALLOWED_PREFIXES = ("/api/auth/", "/api/legal/", "/api/health/", "/api/cep/")


class ConsentRequiredMiddleware:
    """Blocks the API for logged-in users until they accept the current documents.

    The frontend shows the consent screen first; this is the server-side guarantee.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if (
            user is not None
            and user.is_authenticated
            and request.path.startswith("/api/")
            and not request.path.startswith(ALLOWED_PREFIXES)
            and pending_documents(user)
        ):
            return JsonResponse(
                {
                    "code": "consent_required",
                    "detail": _("Accept the updated Terms of Use and Privacy Policy to continue."),
                },
                status=403,
            )
        return self.get_response(request)
