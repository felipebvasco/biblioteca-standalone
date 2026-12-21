from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.libraries.access import IsOwner

from . import services
from .models import DocumentKind, LegalDocument
from .serializers import AcceptSerializer, OwnerDocumentSerializer, PublicDocumentSerializer


class CurrentDocuments(APIView):
    """Current Terms and Privacy Policy (public: shown before sign-up)."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        return Response(PublicDocumentSerializer(services.current_documents(), many=True).data)


class CurrentDocument(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def get(self, request: Request, kind: str) -> Response:
        if kind not in DocumentKind.values:
            return Response(status=status.HTTP_404_NOT_FOUND)
        document = get_object_or_404(
            LegalDocument.objects.filter(kind=kind).order_by("-version")[:1]
        )
        return Response(PublicDocumentSerializer(document).data)


class AcceptDocuments(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> Response:
        serializer = AcceptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        current = {doc.pk: doc for doc in services.current_documents()}
        accepted_ids = set(serializer.validated_data["document_ids"])
        pending_ids = {doc.pk for doc in services.pending_documents(request.user)}
        if not accepted_ids <= current.keys() or not pending_ids <= accepted_ids:
            return Response(
                {
                    "code": "documents_changed",
                    "detail": _("The documents were updated. Reload the page and review them."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        services.accept(request.user, [current[i] for i in accepted_ids], request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class OwnerDocuments(generics.ListCreateAPIView):
    """Owners: every version of the library's Terms and Privacy Policy, and publishing one."""

    permission_classes = [IsOwner]
    serializer_class = OwnerDocumentSerializer
    queryset = LegalDocument.objects.select_related("published_by")

    def perform_create(self, serializer) -> None:
        data = dict(serializer.validated_data)
        kind = data.pop("kind")
        serializer.instance = services.publish(
            kind, self.request.user, request=self.request._request, **data
        )
