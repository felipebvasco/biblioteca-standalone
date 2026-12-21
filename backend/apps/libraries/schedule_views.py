"""Opening hours, national holidays and the library's closed days or special hours.

Members and staff read them (library page); owners and managers change them. A change
moves deadlines that now fall on closed days to the next open day (never earlier)."""

from datetime import date, timedelta

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action

from . import schedule
from .access import active_memberships, staff_role_in
from .models import OpeningHours, SpecialDay, StaffRole
from .schedule_serializers import (
    MAX_RANGE_DAYS,
    OpeningHoursSerializer,
    SpecialDaySerializer,
    UpcomingSerializer,
    WeeklyHoursSerializer,
)
from .views import LibraryScopedMixin

# How far ahead the settings list holidays; the library page shows fewer.
SETTINGS_DAYS = 365
MEMBER_DAYS = 90
MEMBER_ITEMS = 6


class ScheduleMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated]

    def role(self, request: Request):
        library = self.get_library()
        role = staff_role_in(request.user, library)
        if role is None and not active_memberships(request.user).filter(library=library).exists():
            raise NotFound()
        return role

    def require_editor(self, request: Request) -> None:
        role = self.role(request)
        if role not in {StaffRole.OWNER, StaffRole.MANAGER}:
            raise PermissionDenied()

    def changed(self) -> int:
        from apps.loans.services import move_deadlines

        return move_deadlines(self.get_library())


class Schedule(ScheduleMixin, APIView):
    def get(self, request: Request, library_id: int) -> Response:
        role = self.role(request)
        library = self.get_library()
        can_edit = role in {StaffRole.OWNER, StaffRole.MANAGER}
        entries = schedule.upcoming(library, SETTINGS_DAYS if can_edit else MEMBER_DAYS)
        if not can_edit:
            entries = entries[:MEMBER_ITEMS]
        return Response(
            {
                "weekly": OpeningHoursSerializer(schedule.weekly_hours(library), many=True).data,
                "status": schedule.status_now(library),
                "upcoming": UpcomingSerializer(entries, many=True).data,
                "can_edit": can_edit,
            }
        )

    def put(self, request: Request, library_id: int) -> Response:
        """The weekly hours, all 7 days at once."""
        self.require_editor(request)
        library = self.get_library()
        serializer = WeeklyHoursSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        schedule.weekly_hours(library)  # make sure the 7 rows exist
        with transaction.atomic():
            for day in serializer.validated_data["days"]:
                OpeningHours.objects.filter(library=library, weekday=day["weekday"]).update(
                    opens=day.get("opens"), closes=day.get("closes")
                )
            moved = self.changed()
            record(
                Action.HOURS_UPDATED,
                request=request._request,
                library=library,
                target=library,
                days=[
                    [d["weekday"], _hm(d.get("opens")), _hm(d.get("closes"))]
                    for d in serializer.validated_data["days"]
                ],
                deadlines_moved=moved,
            )
        return self.get(request, library_id)


def _hm(value) -> str | None:
    return value.strftime("%H:%M") if value else None


class SpecialDayImpact(ScheduleMixin, APIView):
    """Before adding a closure: how many returns and pickups fall inside it (and would
    move), and the first open day after it."""

    def get(self, request: Request, library_id: int) -> Response:
        from apps.loans.models import Loan, LoanStatus

        self.require_editor(request)
        try:
            start = date.fromisoformat(request.query_params["date"])
            end_raw = request.query_params.get("end_date")
            end = date.fromisoformat(end_raw) if end_raw else start
        except (KeyError, ValueError) as exc:
            raise ValidationError({"date": _("Invalid date.")}) from exc
        if end < start or (end - start).days > MAX_RANGE_DAYS:
            raise ValidationError({"end_date": _("Invalid range.")})
        library = self.get_library()
        start = max(start, timezone.localdate())
        loans = Loan.objects.filter(library=library)
        returns = loans.filter(
            status=LoanStatus.ACTIVE, due_date__gte=start, due_date__lte=end
        ).count()
        pickups = loans.filter(
            status=LoanStatus.REQUESTED, hold_until__gte=start, hold_until__lte=end
        ).count()
        after = schedule.next_open_day(library, end + timedelta(days=1))
        return Response({"returns": returns, "pickups": pickups, "moves_to": after.isoformat()})


class SpecialDayList(ScheduleMixin, APIView):
    def post(self, request: Request, library_id: int) -> Response:
        self.require_editor(request)
        library = self.get_library()
        serializer = SpecialDaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if serializer.validated_data.get("for_holiday"):
                # One opening per holiday: replace an earlier one.
                SpecialDay.objects.filter(
                    library=library,
                    for_holiday=True,
                    date=serializer.validated_data["date"],
                    is_active=True,
                ).update(is_active=False)
            special = serializer.save(library=library, created_by=request.user)
            moved = self.changed()
            record(
                Action.SPECIAL_DAY_ADDED,
                request=request._request,
                library=library,
                target=special,
                **_describe(special),
                deadlines_moved=moved,
            )
        return Response(SpecialDaySerializer(special).data, status=status.HTTP_201_CREATED)


def _describe(special: SpecialDay) -> dict:
    return {
        "date": special.date.isoformat(),
        "end_date": special.end_date.isoformat() if special.end_date else None,
        "opens": _hm(special.opens),
        "closes": _hm(special.closes),
        "reason": special.reason,
        "for_holiday": special.for_holiday,
    }


class SpecialDayDetail(ScheduleMixin, APIView):
    def get_special(self, special_id: int) -> SpecialDay:
        return get_object_or_404(
            SpecialDay, pk=special_id, library=self.get_library(), is_active=True
        )

    def patch(self, request: Request, library_id: int, special_id: int) -> Response:
        self.require_editor(request)
        special = self.get_special(special_id)
        serializer = SpecialDaySerializer(special, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            special = serializer.save()
            moved = self.changed()
            record(
                Action.SPECIAL_DAY_UPDATED,
                request=request._request,
                library=self.get_library(),
                target=special,
                **_describe(special),
                deadlines_moved=moved,
            )
        return Response(SpecialDaySerializer(special).data)

    def delete(self, request: Request, library_id: int, special_id: int) -> Response:
        """Kept as history; deadlines already moved stay where they are."""
        self.require_editor(request)
        special = self.get_special(special_id)
        with transaction.atomic():
            special.is_active = False
            special.save(update_fields=["is_active"])
            moved = self.changed()  # removing a holiday opening closes the day again
            record(
                Action.SPECIAL_DAY_REMOVED,
                request=request._request,
                library=self.get_library(),
                target=special,
                **_describe(special),
                deadlines_moved=moved,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
