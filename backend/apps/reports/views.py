from django.core.cache import cache
from django.http import HttpResponse
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.libraries.access import MANAGEMENT_ROLES, HasLibraryRole
from apps.libraries.views import LibraryScopedMixin

from . import exports, periods
from .services import build_report, overdue_loans, overdue_queryset

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ManagementMixin(LibraryScopedMixin):
    """Owners and managers only: workers do not see the dashboard or reports."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES

    def get_period(self, request: Request) -> periods.Period:
        params = request.query_params
        return periods.resolve(params.get("period"), params.get("start"), params.get("end"))


def _member_ids(rows: list[dict]) -> list[int]:
    return sorted({row["member_id"] for row in rows})


class Dashboard(ManagementMixin, APIView):
    """The numbers only: no member names, so nothing to log as a personal-data view.

    About 25 aggregate queries over up to a million loans: the result is kept for
    CACHE_SECONDS per period, and the screen says when the numbers were taken."""

    CACHE_SECONDS = 300

    def get(self, request: Request) -> Response:
        library = self.get_library()
        try:
            period = self.get_period(request)
        except periods.PeriodError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        key = f"dashboard:{library.pk}:{period.start}:{period.end}"
        key += f":{period.prev_start}:{period.prev_end}"
        report = cache.get(key)
        if report is None:
            report = build_report(library, period)  # carries generated_at
            cache.set(key, report, self.CACHE_SECONDS)
        return Response(report)


class OverduePagination(PageNumberPagination):
    page_size = 50


class DashboardOverdue(ManagementMixin, APIView):
    """The "Overdue now" table: member names, so opening it is logged as a personal-data view.
    It does not depend on the period, so the screen loads it once, not on every period change."""

    def get(self, request: Request) -> Response:
        library = self.get_library()
        paginator = OverduePagination()
        page = paginator.paginate_queryset(overdue_queryset(library), request, view=self)
        rows = overdue_loans(library, page or [])
        if rows:
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=library,
                view="dashboard.overdue",
                user_ids=_member_ids(rows),
            )
        return paginator.get_paginated_response(rows)


class DashboardExport(ManagementMixin, APIView):
    """?kind=pdf|xlsx (DRF reserves ?format=), plus the same period parameters."""

    def get(self, request: Request) -> HttpResponse | Response:
        library = self.get_library()
        kind = request.query_params.get("kind", "pdf")
        if kind not in CONTENT_TYPES:
            return Response(
                {"detail": _("Unknown export format.")}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            period = self.get_period(request)
        except periods.PeriodError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        report = build_report(library, period, with_overdue=True)
        language = request.user.language or None
        render = exports.report_pdf if kind == "pdf" else exports.report_xlsx
        content = render(report, library, language)
        record(
            Action.REPORT_EXPORTED,
            request=request._request,
            library=library,
            report="dashboard",
            format=kind,
            start=report["period"]["start"],
            end=report["period"]["end"],
            user_ids=_member_ids(report["overdue"]),
        )
        response = HttpResponse(content, content_type=CONTENT_TYPES[kind])
        response["Content-Disposition"] = f'attachment; filename="{exports.filename(report, kind)}"'
        return response
