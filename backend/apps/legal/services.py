from django.db import transaction
from django.db.models import Exists, Max, OuterRef
from django.http import HttpRequest

from apps.audit.log import client_ip, record
from apps.audit.models import Action

from .models import Consent, DocumentKind, LegalDocument


def _latest_per_kind():
    """The latest version of each kind, in one query (DISTINCT ON kind)."""
    return LegalDocument.objects.order_by("kind", "-version").distinct("kind")


def _in_kind_order(documents) -> list[LegalDocument]:
    order = {kind: n for n, kind in enumerate(DocumentKind.values)}
    return sorted(documents, key=lambda doc: order.get(doc.kind, len(order)))


def current_documents() -> list[LegalDocument]:
    """The latest version of each document kind that has been published (Terms first)."""
    return _in_kind_order(_latest_per_kind())


def pending_documents(user) -> list[LegalDocument]:
    """Current documents the user has not accepted yet. One query: the consent middleware
    asks on every API request of a logged-in person."""
    latest = _latest_per_kind().annotate(
        accepted=Exists(Consent.objects.filter(user=user, document=OuterRef("pk")))
    )
    return _in_kind_order(doc for doc in latest if not doc.accepted)


def accepted_earlier_version(user, document: LegalDocument) -> bool:
    return Consent.objects.filter(
        user=user, document__kind=document.kind, document__version__lt=document.version
    ).exists()


@transaction.atomic
def accept(user, documents: list[LegalDocument], request: HttpRequest | None) -> None:
    for document in documents:
        Consent.objects.get_or_create(
            user=user,
            document=document,
            defaults={
                "ip_address": client_ip(request),
                "user_agent": (request.META.get("HTTP_USER_AGENT", "") if request else "")[:255],
            },
        )
    record(
        Action.CONSENT_ACCEPTED,
        request=request,
        actor=user,
        documents=[{"kind": d.kind, "version": d.version} for d in documents],
    )


@transaction.atomic
def publish(kind: str, published_by, request: HttpRequest | None = None, **texts) -> LegalDocument:
    last = LegalDocument.objects.select_for_update().filter(kind=kind).aggregate(v=Max("version"))
    document = LegalDocument.objects.create(
        kind=kind, version=(last["v"] or 0) + 1, published_by=published_by, **texts
    )
    record(
        Action.LEGAL_DOCUMENT_PUBLISHED,
        request=request,
        actor=published_by,
        target=document,
        kind=kind,
        version=document.version,
    )
    return document
