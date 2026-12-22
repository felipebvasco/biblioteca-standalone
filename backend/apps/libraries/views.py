from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.emails import send_password_reset_email, send_staff_invitation_email
from apps.audit.log import record
from apps.audit.models import Action

from . import blocks, services
from .access import HasLibraryRole, active_memberships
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
    LibraryRegistrationSerializer,
    MemberBlockSerializer,
    MembershipRequestSerializer,
    MyBlockSerializer,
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


class LibraryScopedMixin:
    """Views about the installation's library (the only one)."""

    def get_library(self) -> Library:
        if not hasattr(self, "_library"):
            library = Library.solo_or_none()
            if library is None:
                raise NotFound(_("The library has not been set up yet."))
            self._library = library
        return self._library


def membership_status(user, library: Library) -> dict:
    """The person's standing as a member: none, pending/rejected request (15-17) or member."""
    if not user.is_authenticated:
        return {"status": "anonymous", "rejection_reason": None}
    if active_memberships(user).filter(library=library).exists():
        return {"status": "member", "rejection_reason": None}
    latest = MembershipRequest.objects.filter(library=library, user=user).order_by("-created_at")
    latest = latest.first()
    if latest is not None and latest.status in (RequestStatus.PENDING, RequestStatus.REJECTED):
        return {
            "status": latest.status,
            "rejection_reason": latest.rejection_reason or None,
        }
    return {"status": "none", "rejection_reason": None}


class LibraryDetail(LibraryScopedMixin, APIView):
    """The library's public page data: name, contact, look. Also the person's standing."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        library = self.get_library()
        data = LibraryDetailSerializer(library).data
        data["membership"] = membership_status(request.user, library)
        return Response(data)


class Membership(LibraryScopedMixin, APIView):
    """Become a member: staff-only accounts once their profile is complete, and members aged
    15-17 asking again after a refusal. Sign-up already starts the membership (or the request)."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        return Response(membership_status(request.user, self.get_library()))

    def post(self, request: Request) -> Response:
        try:
            result = start_membership(request.user, self.get_library(), request._request)
        except services.RuleViolation as exc:
            return rule_error(exc)
        if isinstance(result, MembershipRequest):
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
        return Response(status=status.HTTP_204_NO_CONTENT)


def start_membership(user, library: Library, http_request=None):
    """Starts the membership (adults) or sends the request (15-17), and records it."""
    result = services.join_library(user, library)
    if isinstance(result, MembershipRequest):
        action = Action.MEMBERSHIP_REQUESTED
    else:
        action = Action.MEMBER_JOINED
    record(action, request=http_request, actor=user, library=library, target=result)
    return result


class LibraryRegistration(LibraryScopedMixin, APIView):
    """The library's registration data (name, CNPJ, address, contact): owners edit it."""

    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = {StaffRole.OWNER}

    def get(self, request: Request) -> Response:
        return Response(LibraryRegistrationSerializer(self.get_library()).data)

    def patch(self, request: Request) -> Response:
        library = self.get_library()
        serializer = LibraryRegistrationSerializer(library, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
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
        if changes:
            record(
                Action.LIBRARY_UPDATED,
                request=request._request,
                library=library,
                target=library,
                changes=changes,
            )
        return Response(LibraryRegistrationSerializer(library).data)


# --- Staff management (owner only) --------------------------------------------------------


class OwnerOnlyMixin(LibraryScopedMixin):
    permission_classes = [IsAuthenticated, HasLibraryRole]
    allowed_roles = {StaffRole.OWNER}


class StaffListCreate(OwnerOnlyMixin, APIView):
    def get(self, request: Request) -> Response:
        staff = (
            LibraryStaff.objects.filter(library=self.get_library())
            .select_related("user")
            .order_by("-is_active", "user__full_name")
        )
        return Response(StaffSerializer(staff, many=True).data)

    def post(self, request: Request) -> Response:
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

    def patch(self, request: Request, staff_id: int) -> Response:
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

    def post(self, request: Request, staff_id: int) -> Response:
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
            send_staff_invitation_email(
                staff.user, staff.library.brand_name, staff.get_role_display()
            )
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
    def get(self, request: Request) -> Response:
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
    def post(self, request: Request, request_id: int) -> Response:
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
    def post(self, request: Request, request_id: int) -> Response:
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
    """The logged-in member's active blocks."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        mine = blocks.active_blocks().filter(user=request.user).select_related("library")
        return Response(MyBlockSerializer(mine, many=True).data)


class BlockMember(StaffOnlyMixin, APIView):
    def post(self, request: Request, user_id: int) -> Response:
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
    def post(self, request: Request, block_id: int) -> Response:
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
