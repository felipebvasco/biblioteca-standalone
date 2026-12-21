from datetime import timedelta

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.log import record
from apps.audit.models import Action
from apps.libraries.access import MANAGEMENT_ROLES, HasLibraryRole, active_memberships
from apps.libraries.models import LibraryMember
from apps.libraries.services import RuleViolation
from apps.libraries.views import LibraryScopedMixin, rule_error

from . import services
from .models import (
    CLOSED_STATUSES,
    OPEN_STATUSES,
    DataProtectionOfficer,
    DataRequest,
    LibraryPolicy,
    RequestKind,
)
from .serializers import (
    DpoSerializer,
    MyRequestSerializer,
    PolicyAdminSerializer,
    PolicySerializer,
    PolicyVersionSerializer,
    StaffRequestDetailSerializer,
    StaffRequestSerializer,
    with_cards,
)

FILTERS = ("open", "due", "closed", "all")


class ManagementMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = MANAGEMENT_ROLES


def _dpo_data(library) -> dict | None:
    dpo = DataProtectionOfficer.objects.filter(library=library).first()
    return DpoSerializer(dpo).data if dpo else None


# --- Members (and anyone deciding whether to join) ----------------------------------------------


class LibraryPrivacy(LibraryScopedMixin, APIView):
    """The library's privacy page: DPO, current policy and, for members, their requests.

    Open to any signed-in person, unlike the library's contact page: the DPO's contact must
    be public (LGPD art. 41 § 1) and the policy is read before joining."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        policy = services.current_policy(library)
        consent = services.accepted(request.user, policy) if policy else None
        can_request = services.can_request(request.user, library)
        requests = (
            DataRequest.objects.filter(library=library, member=request.user)
            if can_request
            else DataRequest.objects.none()
        )
        return Response(
            {
                "library": {"id": library.pk, "name": library.name, "email": library.email},
                "dpo": _dpo_data(library),
                "policy": PolicySerializer(policy).data if policy else None,
                "accepted_at": consent.accepted_at if consent else None,
                "is_member": active_memberships(request.user).filter(library=library).exists(),
                "can_request": can_request,
                "kinds": [
                    {
                        "value": value,
                        "label": str(label),
                        "description_required": value not in services.DESCRIPTION_OPTIONAL,
                    }
                    for value, label in RequestKind.choices
                ],
                "requests": MyRequestSerializer(requests, many=True).data,
            }
        )


class PolicyVersion(LibraryScopedMixin, APIView):
    """An earlier (or the current) version, to read. Policies are public."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, library_id: int, version: int) -> Response:
        policy = get_object_or_404(LibraryPolicy, library=self.get_library(), version=version)
        return Response(PolicySerializer(policy).data)


class AcceptPolicy(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        if not active_memberships(request.user).filter(library=library).exists():
            return Response(
                {"detail": _("You are not a member of this library.")},
                status=status.HTTP_403_FORBIDDEN,
            )
        policy = services.current_policy(library)
        if policy is None or str(request.data.get("version")) != str(policy.version):
            # A newer version came out while the member was reading: show it first.
            return Response(
                {
                    "code": "policy_changed",
                    "detail": _("The policy changed in the meantime. Read the new version."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        services.accept_policy(request.user, policy, request._request)
        return Response({"version": policy.version}, status=status.HTTP_200_OK)


class MyRequests(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, library_id: int) -> Response:
        try:
            data_request = services.create_request(
                request.user,
                self.get_library(),
                str(request.data.get("kind", "")),
                str(request.data.get("description", "")),
                request._request,
            )
        except RuleViolation as exc:
            return rule_error(exc)
        return Response(MyRequestSerializer(data_request).data, status=status.HTTP_201_CREATED)


# --- Owners and managers ------------------------------------------------------------------------


class RequestPagination(PageNumberPagination):
    page_size = 50


class StaffRequestList(ManagementMixin, APIView):
    def get(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        chosen = request.query_params.get("status", "open")
        if chosen not in FILTERS:
            chosen = "open"
        today = timezone.localdate()
        due_q = Q(
            status__in=OPEN_STATUSES, due_on__lte=today + timedelta(days=services.DUE_SOON_DAYS)
        )
        base = DataRequest.objects.filter(library=library)
        counts = base.aggregate(
            open=Count("id", filter=Q(status__in=OPEN_STATUSES)),
            due=Count("id", filter=due_q),
            closed=Count("id", filter=Q(status__in=CLOSED_STATUSES)),
            all=Count("id"),
        )
        queryset = {
            "open": base.filter(status__in=OPEN_STATUSES).order_by("due_on", "id"),
            "due": base.filter(due_q).order_by("due_on", "id"),
            "closed": base.filter(status__in=CLOSED_STATUSES).order_by("-closed_at", "-id"),
            "all": base.order_by("-created_at", "-id"),
        }[chosen].select_related("member")
        paginator = RequestPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        if page:
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=library,
                view="privacy_requests",
                user_ids=sorted({r.member_id for r in page}),
            )
        response = paginator.get_paginated_response(
            with_cards(page, StaffRequestSerializer, many=True)
        )
        response.data["counts"] = counts
        return response


class RequestMixin(ManagementMixin):
    def get_request(self) -> DataRequest:
        return get_object_or_404(
            DataRequest.objects.select_related("member", "closed_by"),
            library=self.get_library(),
            pk=self.kwargs["pk"],
        )

    def _data(self, data_request: DataRequest) -> dict:
        return with_cards([data_request], StaffRequestDetailSerializer, many=True)[0]


class StaffRequestDetail(RequestMixin, APIView):
    def get(self, request: Request, library_id: int, pk: int) -> Response:
        data_request = self.get_request()
        record(
            Action.PERSONAL_DATA_VIEWED,
            request=request._request,
            library=data_request.library,
            target=data_request,
            view="privacy_request",
            member=data_request.member_id,
        )
        return Response(self._data(data_request))

    def patch(self, request: Request, library_id: int, pk: int) -> Response:
        """Save the answer as a draft (nothing is sent)."""
        try:
            data_request = services.save_draft(
                self.get_request(), str(request.data.get("draft_answer", "")), request.user
            )
        except RuleViolation as exc:
            return rule_error(exc)
        return Response(self._data(data_request))


class StaffRequestStatus(RequestMixin, APIView):
    def post(self, request: Request, library_id: int, pk: int) -> Response:
        try:
            data_request = services.change_status(
                self.get_request(),
                str(request.data.get("status", "")),
                request.user,
                request._request,
                answer=str(request.data.get("answer", "")),
            )
        except RuleViolation as exc:
            return rule_error(exc)
        return Response(self._data(data_request))


class StaffPolicy(ManagementMixin, APIView):
    """The current version in both languages, the list of versions, and publishing."""

    def get(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        policies = LibraryPolicy.objects.filter(library=library).select_related("published_by")
        current = policies.first()
        members = LibraryMember.objects.filter(library=library, is_active=True)
        return Response(
            {
                "current": PolicyAdminSerializer(current).data if current else None,
                "versions": PolicyVersionSerializer(policies, many=True).data,
                # How many current members accepted the version in force.
                "accepted_by": (
                    current.consents.filter(user__in=members.values("user")).count()
                    if current
                    else 0
                ),
                "members": members.count(),
            }
        )

    def post(self, request: Request, library_id: int) -> Response:
        fields = ("content_pt", "content_en", "changes_pt", "changes_en")
        try:
            policy = services.publish_policy(
                self.get_library(),
                request.user,
                request._request,
                **{f: str(request.data.get(f, "")) for f in fields},
            )
        except RuleViolation as exc:
            return rule_error(exc)
        return Response(PolicyAdminSerializer(policy).data, status=status.HTTP_201_CREATED)


class StaffDpo(ManagementMixin, APIView):
    def get(self, request: Request, library_id: int) -> Response:
        return Response({"dpo": _dpo_data(self.get_library())})

    def put(self, request: Request, library_id: int) -> Response:
        serializer = DpoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dpo = services.save_dpo(
            self.get_library(), request.user, request._request, serializer.validated_data
        )
        return Response(DpoSerializer(dpo).data)
