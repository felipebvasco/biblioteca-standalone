from django.db import transaction
from django.db.models import Exists, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.emails import send_password_reset_email, send_staff_invitation_email
from apps.audit.log import record
from apps.audit.models import Action

from . import blocks, services
from .access import HasLibraryRole, IsPlatformAdmin, active_memberships, staff_role_in
from .models import (
    Library,
    LibraryMember,
    LibraryStaff,
    MemberBlock,
    MembershipRequest,
    RequestStatus,
    StaffRole,
)
from .serializers import (
    LIBRARY_FIELDS,
    ApproveRequestSerializer,
    BlockCreateSerializer,
    LibraryDetailSerializer,
    LibraryListSerializer,
    MemberBlockSerializer,
    MembershipRequestSerializer,
    MyBlockSerializer,
    PlatformLibrarySerializer,
    RejectRequestSerializer,
    StaffCreateSerializer,
    StaffSerializer,
    StaffUpdateSerializer,
)


def rule_error(exc: services.RuleViolation) -> Response:
    body: dict = {"code": exc.code, "detail": exc.message}
    if exc.field:
        body[exc.field] = [exc.message]
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


def _search(queryset, request: Request):
    query = request.query_params.get("q", "").strip()
    if query:
        queryset = queryset.filter(Q(name__icontains=query) | Q(city__icontains=query))
    return queryset


# --- Platform admin -----------------------------------------------------------------


class PlatformLibraryListCreate(generics.ListCreateAPIView):
    permission_classes = [IsPlatformAdmin]
    serializer_class = PlatformLibrarySerializer

    def get_queryset(self):
        return _search(Library.objects.all(), self.request)

    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        owner = serializer.validated_data.pop("owner")
        try:
            with transaction.atomic():
                library = serializer.save()
                staff = services.add_staff(library, role=StaffRole.OWNER, **owner)
        except services.RuleViolation as exc:
            if exc.field:
                exc.field = f"owner.{exc.field}"
            return rule_error(exc)
        record(Action.LIBRARY_CREATED, request=request._request, library=library, target=library)
        record(
            Action.STAFF_ADDED,
            request=request._request,
            library=library,
            target=staff,
            role=staff.role,
            first_owner=True,  # shown in the platform's audit log; later staff are not
        )
        return Response(self.get_serializer(library).data, status=status.HTTP_201_CREATED)


class PlatformLibraryDetail(generics.RetrieveUpdateAPIView):
    """Edit a library or suspend/reactivate it (is_active). Libraries are never deleted."""

    permission_classes = [IsPlatformAdmin]
    serializer_class = PlatformLibrarySerializer
    queryset = Library.objects.all()
    http_method_names = ["get", "patch", "options"]

    def perform_update(self, serializer) -> None:
        library = serializer.instance
        was_active = library.is_active
        # The form sends every field: record only those that really changed, before and after.
        before = {
            field: getattr(library, field)
            for field in serializer.validated_data
            if field in LIBRARY_FIELDS
        }
        library = serializer.save()
        changes = {
            field: [old, getattr(library, field)]
            for field, old in sorted(before.items())
            if old != getattr(library, field)
        }
        if was_active != library.is_active:
            action = Action.LIBRARY_REACTIVATED if library.is_active else Action.LIBRARY_SUSPENDED
        elif changes:
            action = Action.LIBRARY_UPDATED
        else:
            return  # saved without changes: nothing to record
        extra = {"changes": changes} if changes else {}
        record(action, request=self.request._request, library=library, target=library, **extra)


# --- Visitors ------------------------------------------------------------------------


class LibraryList(generics.ListAPIView):
    """Active libraries a visitor can browse and join."""

    permission_classes = [IsAuthenticated]
    serializer_class = LibraryListSerializer

    def get_queryset(self):
        is_member = Exists(
            LibraryMember.objects.filter(
                library=OuterRef("pk"), user=self.request.user, is_active=True
            )
        )
        latest_request = MembershipRequest.objects.filter(
            library=OuterRef("pk"), user=self.request.user
        ).order_by("-created_at")
        queryset = Library.objects.filter(is_active=True).annotate(
            is_member=is_member,
            request_status=Subquery(latest_request.values("status")[:1]),
            rejection_reason=Subquery(latest_request.values("rejection_reason")[:1]),
        )
        if self.request.query_params.get("mine") == "1":
            queryset = queryset.filter(is_member=True)
        return _search(queryset, self.request)


class MyMembership(LibraryList):
    """The person's standing with one library (member, request pending or rejected), for the
    "Tornar-se membro" button on its catalog pages."""

    def get(self, request: Request, library_id: int) -> Response:
        library = get_object_or_404(self.get_queryset(), pk=library_id)
        return Response(self.get_serializer(library).data)


class LibraryScopedMixin:
    def get_library(self) -> Library:
        if not hasattr(self, "_library"):
            self._library = get_object_or_404(Library, pk=self.kwargs["library_id"], is_active=True)
        return self._library


class LibraryDetail(LibraryScopedMixin, APIView):
    """Library contact details, for its members and staff."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, library_id: int) -> Response:
        library = self.get_library()
        is_member = active_memberships(request.user).filter(library=library).exists()
        if not is_member and staff_role_in(request.user, library) is None:
            raise NotFound()
        return Response(LibraryDetailSerializer(library).data)


class JoinLibrary(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, library_id: int) -> Response:
        from apps.privacy.services import accept_policy, accepted, current_policy

        library = self.get_library()
        policy = current_policy(library)
        if (
            policy is not None
            and accepted(request.user, policy) is None
            and str(request.data.get("policy_version")) != str(policy.version)
        ):
            # Joining means accepting the library's own privacy policy (the version shown).
            return Response(
                {
                    "code": "policy_required",
                    "detail": _("Read and accept this library's privacy policy to join."),
                    "policy_version": policy.version,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            with transaction.atomic():
                result = services.join_library(request.user, library)
                if policy is not None:
                    accept_policy(request.user, policy, request._request)
        except services.RuleViolation as exc:
            return rule_error(exc)
        if isinstance(result, MembershipRequest):
            record(
                Action.MEMBERSHIP_REQUESTED,
                request=request._request,
                library=result.library,
                target=result,
            )
            return Response(
                {
                    "status": RequestStatus.PENDING,
                    "detail": _(
                        "Request sent. Go to the library with your legal guardian so the staff "
                        "can approve it."
                    ),
                },
                status=status.HTTP_202_ACCEPTED,
            )
        membership = result
        record(
            Action.MEMBER_JOINED,
            request=request._request,
            library=membership.library,
            target=membership,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeaveLibrary(LibraryScopedMixin, APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request, library_id: int) -> Response:
        try:
            membership = services.leave_library(request.user, self.get_library())
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.MEMBER_LEFT,
            request=request._request,
            library=membership.library,
            target=membership,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Staff management (owner only) --------------------------------------------------------


class OwnerOnlyMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = {StaffRole.OWNER}


class StaffListCreate(OwnerOnlyMixin, APIView):
    def get(self, request: Request, library_id: int) -> Response:
        staff = (
            LibraryStaff.objects.filter(library=self.get_library())
            .select_related("user")
            .order_by("-is_active", "user__full_name")
        )
        return Response(StaffSerializer(staff, many=True).data)

    def post(self, request: Request, library_id: int) -> Response:
        serializer = StaffCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            staff = services.add_staff(self.get_library(), **serializer.validated_data)
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.STAFF_ADDED,
            request=request._request,
            library=staff.library,
            target=staff,
            role=staff.role,
        )
        return Response(StaffSerializer(staff).data, status=status.HTTP_201_CREATED)


class StaffDetail(OwnerOnlyMixin, APIView):
    def get_staff(self) -> LibraryStaff:
        return get_object_or_404(
            LibraryStaff.objects.select_related("user"),
            pk=self.kwargs["staff_id"],
            library=self.get_library(),
        )

    def patch(self, request: Request, library_id: int, staff_id: int) -> Response:
        serializer = StaffUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        staff = self.get_staff()
        before = {"role": staff.role, "is_active": staff.is_active}
        try:
            staff = services.update_staff(staff, **serializer.validated_data)
        except services.RuleViolation as exc:
            return rule_error(exc)
        after = {"role": staff.role, "is_active": staff.is_active}
        changes = {key: [before[key], after[key]] for key in before if before[key] != after[key]}
        if changes:
            record(
                Action.STAFF_UPDATED,
                request=request._request,
                library=staff.library,
                target=staff,
                changes=changes,
            )
        return Response(StaffSerializer(staff).data)


class StaffSendPasswordLink(OwnerOnlyMixin, APIView):
    """Owner "resets" a staff password by emailing a link: owners never see passwords."""

    def post(self, request: Request, library_id: int, staff_id: int) -> Response:
        staff = get_object_or_404(
            LibraryStaff.objects.select_related("user"),
            pk=staff_id,
            library=self.get_library(),
            is_active=True,
        )
        if staff.user == request.user:
            raise PermissionDenied()
        if staff.user.has_usable_password():
            send_password_reset_email(staff.user)
        else:
            send_staff_invitation_email(staff.user, staff.library.name, staff.get_role_display())
        record(
            Action.STAFF_PASSWORD_LINK_SENT,
            request=request._request,
            library=staff.library,
            target=staff,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Membership requests of members aged 15-17 (any staff role) ----------------------


class StaffOnlyMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = {StaffRole.OWNER, StaffRole.MANAGER, StaffRole.WORKER}

    def get_membership_request(self) -> MembershipRequest:
        return get_object_or_404(
            MembershipRequest.objects.select_related("user", "library"),
            pk=self.kwargs["request_id"],
            library=self.get_library(),
        )


class MembershipRequestList(StaffOnlyMixin, APIView):
    def get(self, request: Request, library_id: int) -> Response:
        pending = (
            MembershipRequest.objects.filter(
                library=self.get_library(), status=RequestStatus.PENDING
            )
            .select_related("user")
            .order_by("created_at")
        )
        data = MembershipRequestSerializer(pending, many=True).data
        if pending:
            # Staff saw minors' and guardians' personal data (LGPD accountability).
            record(
                Action.PERSONAL_DATA_VIEWED,
                request=request._request,
                library=self.get_library(),
                screen="membership_requests",
                user_ids=[r.user_id for r in pending],
            )
        return Response(data)


class ApproveMembershipRequest(StaffOnlyMixin, APIView):
    def post(self, request: Request, library_id: int, request_id: int) -> Response:
        serializer = ApproveRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership_request = self.get_membership_request()
        try:
            services.approve_request(
                membership_request,
                request.user,
                guardian_authorized=serializer.validated_data["guardian_authorized"],
            )
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.MEMBERSHIP_APPROVED,
            request=request._request,
            library=membership_request.library,
            target=membership_request,
            guardian_authorized_in_person=True,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RejectMembershipRequest(StaffOnlyMixin, APIView):
    def post(self, request: Request, library_id: int, request_id: int) -> Response:
        serializer = RejectRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership_request = self.get_membership_request()
        try:
            services.reject_request(
                membership_request, request.user, reason=serializer.validated_data["reason"]
            )
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.MEMBERSHIP_REJECTED,
            request=request._request,
            library=membership_request.library,
            target=membership_request,
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Blocking members (any staff role) ---------------------------------------------------


class MyBlocks(APIView):
    """The logged-in member's active blocks, in every library."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        mine = blocks.active_blocks().filter(user=request.user).select_related("library")
        return Response(MyBlockSerializer(mine, many=True).data)


class BlockMember(StaffOnlyMixin, APIView):
    def post(self, request: Request, library_id: int, user_id: int) -> Response:
        serializer = BlockCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        library = self.get_library()
        membership = get_object_or_404(
            LibraryMember.objects.select_related("user"),
            library=library,
            user_id=user_id,
            is_active=True,
        )
        try:
            block = blocks.block_member(
                library,
                membership.user,
                by=request.user,
                reason=serializer.validated_data["reason"],
                ends_on=serializer.validated_data.get("ends_on"),
            )
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.MEMBER_BLOCKED,
            request=request._request,
            library=library,
            target=block,
            member=membership.user_id,
            reason=block.reason,
            ends_on=str(block.ends_on) if block.ends_on else None,
        )
        return Response(MemberBlockSerializer(block).data, status=status.HTTP_201_CREATED)


class LiftBlock(StaffOnlyMixin, APIView):
    def post(self, request: Request, library_id: int, block_id: int) -> Response:
        library = self.get_library()
        block = get_object_or_404(MemberBlock, pk=block_id, library=library)
        try:
            block = blocks.lift_block(block, by=request.user)
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(
            Action.MEMBER_UNBLOCKED,
            request=request._request,
            library=library,
            target=block,
            member=block.user_id,
        )
        return Response(MemberBlockSerializer(block).data)
