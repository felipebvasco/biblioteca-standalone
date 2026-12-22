"""A library's look: owners and managers edit it; anyone may fetch its logo."""

from django.http import FileResponse, HttpResponse, HttpResponseRedirect
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from . import branding
from .access import MANAGEMENT_ROLES, HasLibraryRole
from .models import Library
from .serializers import BrandingSerializer
from .services import RuleViolation
from .views import LibraryScopedMixin, rule_error


def _data(library: Library) -> dict:
    return {
        **branding.branding_data(library),
        "display_name": library.display_name,
        "registered_name": library.name,
    }


class Branding(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get(self, request: Request) -> Response:
        return Response(_data(self.get_library()))

    def put(self, request: Request) -> Response:
        serializer = BrandingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        library = branding.save_branding(
            self.get_library(), request.user, request._request, serializer.validated_data
        )
        return Response(_data(library))


class BrandingLogo(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES
    parser_classes = [MultiPartParser]

    def post(self, request: Request) -> Response:
        upload = request.FILES.get("logo")
        if upload is None:
            return rule_error(RuleViolation("logo_required", _("Choose an image."), "logo"))
        # Read one byte past the limit: enough to tell "too large" without loading more.
        raw = upload.read(branding.LOGO_MAX_BYTES + 1)
        try:
            library = branding.set_logo(self.get_library(), request.user, request._request, raw)
        except RuleViolation as exc:
            return rule_error(exc)
        return Response(_data(library))

    def delete(self, request: Request) -> Response:
        branding.remove_logo(self.get_library(), request.user, request._request)
        library = Library.get_solo()
        return Response(_data(library))


class LibraryFavicon(APIView):
    """The browser tab icon, made from the logo (?size=32 or 180). Public, like the logo."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request) -> HttpResponse:
        library = Library.solo_or_none()
        if library is None or not library.logo:
            return HttpResponse(status=status.HTTP_404_NOT_FOUND)
        try:
            size = int(request.query_params.get("size", "32"))
        except ValueError:
            size = 0
        if size not in branding.FAVICON_SIZES:
            size = branding.FAVICON_SIZES[0]
        if request.query_params.get("v") != str(library.logo_version):
            # An old or made-up version: send to the current one (never drawn per request).
            response = HttpResponseRedirect(f"{branding.favicon_url(library)}&size={size}")
            response["Cache-Control"] = "public, no-cache"
            return response
        response = HttpResponse(branding.cached_favicon(library, size), content_type="image/png")
        response["Cache-Control"] = "public, max-age=31536000, immutable"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class LibraryLogo(APIView):
    """The logo image. Public: it appears in emails, which load it with no login."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request) -> HttpResponse:
        library = Library.solo_or_none()
        if library is None:
            return HttpResponse(status=status.HTTP_404_NOT_FOUND)
        if not library.logo:
            return HttpResponse(status=status.HTTP_404_NOT_FOUND)
        response = FileResponse(library.logo.open("rb"), content_type="image/png")
        # The URL carries ?v=<version>: the current one never changes, so it can be kept long;
        # any other URL (old version, none) must be checked again.
        current = request.query_params.get("v") == str(library.logo_version)
        response["Cache-Control"] = (
            "public, max-age=31536000, immutable" if current else "public, no-cache"
        )
        response["X-Content-Type-Options"] = "nosniff"
        return response
