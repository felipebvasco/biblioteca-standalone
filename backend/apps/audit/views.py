"""The audit log in the app: read-only, no export, and opening it is itself recorded."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import CappedPagination
from apps.libraries.access import MANAGEMENT_ROLES, HasLibraryRole, staff_role_in
from apps.libraries.models import StaffRole
from apps.libraries.views import LibraryScopedMixin

from . import viewer
from .log import record
from .models import Action, AuditEvent

VIEW_RECORD_WINDOW = timedelta(minutes=10)
FILTER_KEYS = ("start", "end", "category", "action", "person")


class AuditPagination(CappedPagination):
    page_size = 50
    count_cap = 10_000


def _is_owner(request: Request, library) -> bool:
    return staff_role_in(request.user, library) == StaffRole.OWNER


def record_view(request: Request, library, *, owner: bool) -> None:
    """Who opened the audit log and with which filters. Turning pages, or the same filters
    again within 10 minutes, adds no record; any other filter (a person searched) does."""
    filters = {key: request.query_params.get(key, "").strip()[:100] for key in FILTER_KEYS}
    # Only values the list really applied (unknown categories or actions are ignored there).
    valid = {"category": viewer.visible_categories(owner), "action": Action.values}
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


class LibraryAuditLog(LibraryScopedMixin, APIView):
    """The audit log, newest first: everything for owners, library operations for managers."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get(self, request: Request) -> Response:
        library = self.get_library()
        owner = _is_owner(request, library)
        try:
            events = viewer.library_events(library, request.query_params, owner=owner)
        except viewer.FilterError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        paginator = AuditPagination()
        page = paginator.paginate_queryset(events, request, view=self)
        record_view(request, library, owner=owner)
        return paginator.get_paginated_response(viewer.rows(page, library=library))


class LibraryAuditOptions(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get(self, request: Request) -> Response:
        library = self.get_library()
        return Response({"categories": viewer.filter_options(owner=_is_owner(request, library))})
