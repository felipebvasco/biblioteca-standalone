from datetime import timedelta

from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.libraries.access import STAFF_ROLES, HasLibraryRole
from apps.libraries.services import RuleViolation
from apps.libraries.views import LibraryScopedMixin, rule_error

from . import services
from .models import Fine, FineStatus
from .serializers import (
    FINE_RELATED,
    CounterPaymentSerializer,
    FineSerializer,
    StaffFineSerializer,
    WaiveSerializer,
)

# Fines unpaid this long get a reminder (4 weeks) and then the legal notice (8 weeks).
REMINDER_AFTER = timedelta(weeks=4)
LEGAL_NOTICE_AFTER = timedelta(weeks=8)


def fines_qs():
    return Fine.objects.select_related(*FINE_RELATED)


class MyFines(APIView):
    """The logged-in person's fines in every library: unsettled first, then the rest."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        fines = fines_qs().filter(member=request.user).order_by("status", "-created_at")[:200]
        return Response(FineSerializer(fines, many=True).data)


class PayOnline(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, fine_id: int) -> Response:
        fine = get_object_or_404(Fine, pk=fine_id, member=request.user)
        try:
            fine = services.pay_online(fine)
        except RuleViolation as exc:
            return rule_error(exc)
        record(Action.FINE_PAID_ONLINE, request=request._request, library=fine.library, target=fine)
        return Response(FineSerializer(fines_qs().get(pk=fine.pk)).data)


class StaffMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = STAFF_ROLES


class LibraryFines(StaffMixin, APIView):
    """The library's fines by situation, with counts; the aging lists show who to contact."""

    def get(self, request: Request, library_id: int) -> Response:
        from apps.catalog.views import BookPagination

        library = self.get_library()
        now = timezone.now()
        fines = fines_qs().filter(library=library)
        groups = {
            "pending": Q(status=FineStatus.PENDING),
            "open": Q(status=FineStatus.OPEN),
            "weeks4": Q(status=FineStatus.OPEN, created_at__lte=now - REMINDER_AFTER),
            "weeks8": Q(status=FineStatus.OPEN, created_at__lte=now - LEGAL_NOTICE_AFTER),
            "closed": Q(status__in=[FineStatus.PAID, FineStatus.WAIVED]),
        }
        counts = {key: fines.filter(match).count() for key, match in groups.items()}
        owed = fines.filter(status=FineStatus.OPEN).aggregate(total=Sum("amount"))["total"] or 0

        chosen = request.query_params.get("status", "open")
        if chosen not in groups:
            chosen = "open"
        shown = fines.filter(groups[chosen])
        query = request.query_params.get("q", "").strip()
        if query:
            digits = "".join(c for c in query if c.isdigit())
            match = Q(member__full_name__icontains=query)
            if len(digits) >= 3:
                match |= Q(member__cpf__startswith=digits)
            shown = shown.filter(match)
        shown = shown.order_by("-closed_at" if chosen == "closed" else "created_at", "id")

        with_contact = chosen in ("weeks4", "weeks8")
        paginator = BookPagination()
        paginator.page_size = 50
        page = paginator.paginate_queryset(shown, request, view=self)
        if page:  # names on every list; phone and email on the aging lists
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=library,
                view=f"fines.{chosen}",
                fines=[fine.id for fine in page],
                user_ids=sorted({fine.member_id for fine in page}),
            )
        data = StaffFineSerializer(page, many=True, context={"with_contact": with_contact}).data
        response = paginator.get_paginated_response(data)
        response.data["counts"] = counts
        response.data["owed"] = str(owed)
        return response


class StaffFineAction(StaffMixin, APIView):
    """confirm (an online payment) / pay (at the counter) / waive, chosen by the URL."""

    action = ""

    def post(self, request: Request, library_id: int, fine_id: int) -> Response:
        library = self.get_library()
        fine = get_object_or_404(Fine, pk=fine_id, library=library)
        try:
            if self.action == "confirm":
                fine = services.confirm_online(fine, by=request.user)
                audit, extra = Action.FINE_CONFIRMED, {}
            elif self.action == "pay":
                serializer = CounterPaymentSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                method = serializer.validated_data["method"]
                fine = services.pay_at_counter(fine, by=request.user, method=method)
                audit, extra = Action.FINE_PAID_COUNTER, {"method": method}
            else:
                serializer = WaiveSerializer(data=request.data)
                serializer.is_valid(raise_exception=True)
                reason = serializer.validated_data["reason"]
                fine = services.waive(fine, by=request.user, reason=reason)
                audit, extra = Action.FINE_WAIVED, {"reason": reason}
        except RuleViolation as exc:
            return rule_error(exc)
        record(
            audit,
            request=request._request,
            library=library,
            target=fine,
            amount=str(fine.amount),
            **extra,
        )
        return Response(StaffFineSerializer(fines_qs().get(pk=fine.pk)).data)
