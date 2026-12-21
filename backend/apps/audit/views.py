"""The audit log in the app: read-only, no export, and opening it is itself recorded."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.libraries.access import MANAGEMENT_ROLES, HasLibraryRole, IsPlatformAdmin
from apps.libraries.views import LibraryScopedMixin

from . import viewer
from .log import record
from .models import Action, AuditEvent

VIEW_RECORD_WINDOW = timedelta(minutes=10)
FILTER_KEYS = ("start", "end", "category", "action", "person")
PLATFORM_FILTER_KEYS = ("start", "end", "category")


class AuditPagination(PageNumberPagination):
    page_size = 50


def record_view(request: Request, library) -> None:
    """Who opened the audit log and with which filters. Turning pages, or the same filters
    again within 10 minutes, adds no record; any other filter (a person searched) does."""
    keys = FILTER_KEYS if library is not None else PLATFORM_FILTER_KEYS
    filters = {key: request.query_params.get(key, "").strip()[:100] for key in keys}
    # Only values the list really applied (unknown categories or actions are ignored there).
    valid = {
        "category": viewer.CATEGORIES if library is not None else viewer.PLATFORM_CATEGORIES,
        "action": Action.values,
    }
    filters = {
        key: value
        for key, value in filters.items()
        if value and (key not in valid or value in valid[key])
    }
    repeated = AuditEvent.objects.filter(
        action=Action.AUDIT_VIEWED,
        actor=request.user,
        library=library,
        created_at__gte=timezone.now() - VIEW_RECORD_WINDOW,
        metadata__filters=filters,
    )
    if not repeated.exists():
        record(Action.AUDIT_VIEWED, request=request._request, library=library, filters=filters)


class AuditLogMixin:
    def page(self, request: Request, build, library) -> Response:
        try:
            events = build()
        except viewer.FilterError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        paginator = AuditPagination()
        page = paginator.paginate_queryset(events, request, view=self)
        record_view(request, library)
        return paginator.get_paginated_response(viewer.rows(page, library=library))


class LibraryAuditLog(AuditLogMixin, LibraryScopedMixin, APIView):
    """The library's events, newest first, for its owners and managers."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        return self.page(
            request, lambda: viewer.library_events(library, request.query_params), library
        )


class LibraryAuditOptions(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get(self, request: Request, library_id: int) -> Response:
        self.get_library()
        return Response({"categories": viewer.filter_options()})


class PlatformAuditLog(AuditLogMixin, APIView):
    """Platform events for the platform admin: libraries, legal documents, admins' access."""

    permission_classes = [IsPlatformAdmin]

    def get(self, request: Request) -> Response:
        return self.page(request, lambda: viewer.platform_events(request.query_params), None)


class PlatformAuditOptions(APIView):
    permission_classes = [IsPlatformAdmin]

    def get(self, request: Request) -> Response:
        return Response({"categories": viewer.filter_options(platform=True)})
