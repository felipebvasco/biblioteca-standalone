"""Digital library cards: the member's own cards and photo, and the staff actions."""

from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts import photos
from apps.audit.log import record
from apps.audit.models import Action

from . import blocks, branding, card_render, cards, services
from .models import LibraryMember
from .views import StaffOnlyMixin, rule_error


def _photo_response(user) -> HttpResponse:
    if not user.photo:
        return HttpResponse(status=status.HTTP_404_NOT_FOUND)
    response = FileResponse(user.photo.open("rb"), content_type="image/jpeg")
    # Personal data: never kept by shared caches.
    response["Cache-Control"] = "private, no-cache"
    return response


def _my_membership(request: Request, library_id: int) -> LibraryMember:
    return get_object_or_404(
        LibraryMember.objects.select_related("library", "user"),
        user=request.user,
        library_id=library_id,
        library__is_active=True,
        is_active=True,
    )


def card_data(membership: LibraryMember, card) -> dict:
    """One card as the member sees it (also what staff see with "Ver carteirinha")."""
    library = membership.library
    block = blocks.active_block(membership.user, library)
    return {
        "library_id": library.id,
        "library_name": library.brand_name,
        "branding": branding.branding_data(library),
        "number": card.display_number,
        "member_since": membership.joined_at.date(),
        "blocked": block is not None,
        "block_ends_on": block.ends_on if block else None,
    }


def pdf_response(card) -> HttpResponse:
    response = HttpResponse(card_render.card_pdf(card), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="carteirinha-{card.number}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


def qr_response(card) -> HttpResponse:
    response = HttpResponse(card_render.qr_svg(card), content_type="image/svg+xml")
    response["Cache-Control"] = "private, no-cache"
    return response


class MyCards(APIView):
    """The logged-in member's cards, one per library they belong to."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        user = request.user
        memberships = (
            LibraryMember.objects.filter(user=user, is_active=True, library__is_active=True)
            .select_related("library")
            .order_by("library__name")
        )
        result = [
            card_data(membership, cards.ensure_card(user, membership.library))
            for membership in memberships
        ]
        return Response(
            {
                "full_name": user.full_name,
                "is_minor": user.is_minor(),
                "photo_version": user.photo_consent_at.timestamp()
                if user.photo and user.photo_consent_at
                else None,
                "cards": result,
            }
        )


class MyCardQr(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, library_id: int) -> HttpResponse:
        membership = _my_membership(request, library_id)
        return qr_response(cards.ensure_card(request.user, membership.library))


class MyCardPdf(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request: Request, library_id: int) -> HttpResponse:
        membership = _my_membership(request, library_id)
        return pdf_response(cards.ensure_card(request.user, membership.library))


class MyPhoto(APIView):
    """The logged-in person's card photo: see, add or replace (with consent), remove."""

    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser]

    def get(self, request: Request) -> HttpResponse:
        return _photo_response(request.user)

    def post(self, request: Request) -> Response:
        upload = request.FILES.get("photo")
        if upload is None:
            return rule_error(
                services.RuleViolation("photo_required", _("Choose an image file."), "photo")
            )
        consent = str(request.data.get("consent", "")).lower() in ("true", "1", "on")
        try:
            photos.set_photo(request.user, upload.read(photos.MAX_BYTES + 1), consent=consent)
        except services.RuleViolation as exc:
            return rule_error(exc)
        record(Action.PHOTO_ADDED, request=request._request, target=request.user, consent=True)
        return Response(
            {"photo_version": request.user.photo_consent_at.timestamp()},
            status=status.HTTP_201_CREATED,
        )

    def delete(self, request: Request) -> Response:
        if photos.remove_photo(request.user):
            record(Action.PHOTO_REMOVED, request=request._request, target=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class StaffMemberMixin(StaffOnlyMixin):
    def get_membership(self) -> LibraryMember:
        return get_object_or_404(
            LibraryMember.objects.select_related("user"),
            library=self.get_library(),
            user_id=self.kwargs["user_id"],
            is_active=True,
        )


class MemberPhoto(StaffMemberMixin, APIView):
    """A member's card photo, for the desk; staff may remove an unsuitable one."""

    def get(self, request: Request, library_id: int, user_id: int) -> HttpResponse:
        return _photo_response(self.get_membership().user)

    def delete(self, request: Request, library_id: int, user_id: int) -> Response:
        membership = self.get_membership()
        if photos.remove_photo(membership.user):
            record(
                Action.PHOTO_REMOVED,
                request=request._request,
                library=membership.library,
                target=membership.user,
                by_staff=True,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class RegenerateCard(StaffMemberMixin, APIView):
    """A new card number; the old number and QR code stop working at once."""

    def post(self, request: Request, library_id: int, user_id: int) -> Response:
        membership = self.get_membership()
        card, old_number = cards.regenerate(membership.user, membership.library, by=request.user)
        record(
            Action.CARD_REGENERATED,
            request=request._request,
            library=membership.library,
            target=membership.user,
            old_number=old_number,
            new_number=card.number,
        )
        return Response({"number": card.display_number}, status=status.HTTP_201_CREATED)


class MemberCard(StaffMemberMixin, APIView):
    """ "Ver carteirinha": the member's card at this library, as they see it."""

    def get(self, request: Request, library_id: int, user_id: int) -> Response:
        membership = self.get_membership()
        user = membership.user
        card = cards.ensure_card(user, membership.library)
        record(
            Action.PERSONAL_DATA_VIEWED,
            request=request._request,
            library=membership.library,
            target=user,
            view="card",
        )
        return Response(
            {
                "full_name": user.full_name,
                "has_photo": bool(user.photo),
                "card": card_data(membership, card),
            }
        )


class MemberCardQr(StaffMemberMixin, APIView):
    def get(self, request: Request, library_id: int, user_id: int) -> HttpResponse:
        membership = self.get_membership()
        return qr_response(cards.ensure_card(membership.user, membership.library))


class MemberCardPdf(StaffMemberMixin, APIView):
    """The card's PDF, for staff to print it for the member."""

    def get(self, request: Request, library_id: int, user_id: int) -> HttpResponse:
        membership = self.get_membership()
        record(
            Action.PERSONAL_DATA_VIEWED,
            request=request._request,
            library=membership.library,
            target=membership.user,
            view="card_pdf",
        )
        return pdf_response(cards.ensure_card(membership.user, membership.library))
