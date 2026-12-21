import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import CPF_1, PASSWORD, make_user, registration_payload
from apps.audit.models import Action, AuditEvent
from apps.legal.models import Consent, LegalDocument
from apps.legal.services import current_documents, publish
from apps.libraries.tests.factories import make_person

pytestmark = pytest.mark.django_db


def logged_in(user) -> APIClient:
    """A real session login, so the consent middleware sees the user."""
    client = APIClient(REMOTE_ADDR="198.51.100.4")
    response = client.post(
        reverse("auth-login"), {"cpf": user.cpf, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200
    return client


def publish_v2(kind: str = "terms", admin=None) -> LegalDocument:
    return publish(
        kind,
        admin,
        title_pt="Termos de Uso",
        title_en="Terms of Use",
        content_pt="Novo texto",
        content_en="New text",
        changes_pt="Mudamos o prazo de guarda.",
        changes_en="We changed the retention period.",
    )


def test_drafts_are_published_as_version_1() -> None:
    docs = {d.kind: d for d in current_documents()}
    assert docs.keys() == {"terms", "privacy"}
    assert docs["privacy"].version == 1
    assert "RASCUNHO" in docs["privacy"].content_pt
    assert "DRAFT" in docs["privacy"].content_en


def test_public_documents_follow_request_language() -> None:
    client = APIClient()
    pt = client.get(reverse("legal-document", args=["privacy"])).json()
    en = client.get(reverse("legal-document", args=["privacy"]), HTTP_ACCEPT_LANGUAGE="en").json()
    assert pt["title"] == "Política de Privacidade"
    assert en["title"] == "Privacy Policy"


def test_sign_up_records_consent_with_ip() -> None:
    client = APIClient(REMOTE_ADDR="198.51.100.4")
    client.post(reverse("auth-register"), registration_payload(), format="json")

    user = User.objects.get(cpf=CPF_1)
    consents = Consent.objects.filter(user=user)
    assert {c.document.kind for c in consents} == {"terms", "privacy"}
    assert {c.ip_address for c in consents} == {"198.51.100.4"}
    assert AuditEvent.objects.filter(action=Action.CONSENT_ACCEPTED, actor=user).exists()


@pytest.mark.parametrize("ids", [[], "only_one", "stale"])
def test_sign_up_requires_current_documents(ids) -> None:
    current = [d.pk for d in current_documents()]
    if ids == "only_one":
        ids = current[:1]
    elif ids == "stale":
        publish_v2()
        ids = current
    response = APIClient().post(
        reverse("auth-register"), registration_payload(accepted_document_ids=ids), format="json"
    )
    assert response.status_code == 400
    assert "accepted_document_ids" in response.json()


def test_user_without_consent_is_blocked_until_accepting() -> None:
    user = make_user()  # existing account, never accepted anything
    client = logged_in(user)

    me = client.get(reverse("auth-me")).json()
    assert {d["kind"] for d in me["pending_documents"]} == {"terms", "privacy"}
    assert all(d["first_acceptance"] for d in me["pending_documents"])

    blocked = client.get(reverse("libraries"))
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "consent_required"

    ids = [d["id"] for d in me["pending_documents"]]
    assert (
        client.post(reverse("legal-accept"), {"document_ids": ids}, format="json").status_code
        == 204
    )
    assert client.get(reverse("libraries")).status_code == 200
    assert client.get(reverse("auth-me")).json()["pending_documents"] == []


def test_new_version_shows_only_the_changes_and_blocks_again() -> None:
    user = make_user()
    client = logged_in(user)
    ids = [d.pk for d in current_documents()]
    client.post(reverse("legal-accept"), {"document_ids": ids}, format="json")

    v2 = publish_v2("terms")

    pending = client.get(reverse("auth-me")).json()["pending_documents"]
    assert pending == [
        {
            "id": v2.pk,
            "kind": "terms",
            "version": 2,
            "title": "Termos de Uso",
            "changes": "Mudamos o prazo de guarda.",
            "first_acceptance": False,
        }
    ]
    assert client.get(reverse("libraries")).status_code == 403


def test_accepting_must_cover_every_pending_document() -> None:
    user = make_user()
    client = logged_in(user)
    terms = next(d for d in current_documents() if d.kind == "terms")
    response = client.post(reverse("legal-accept"), {"document_ids": [terms.pk]}, format="json")
    assert response.status_code == 400
    assert response.json()["code"] == "documents_changed"


def test_published_documents_cannot_be_edited() -> None:
    document = current_documents()[0]
    document.content_pt = "outro texto"
    with pytest.raises(RuntimeError):
        document.save()


def test_platform_admin_publishes_new_version() -> None:
    admin = make_person(0, is_superuser=True, is_staff=True)
    client = APIClient()
    client.force_authenticate(admin)
    payload = {
        "kind": "privacy",
        "title_pt": "Política de Privacidade",
        "title_en": "Privacy Policy",
        "content_pt": "Texto novo",
        "content_en": "New text",
        "changes_pt": "Novo encarregado.",
        "changes_en": "New DPO.",
    }
    response = client.post(reverse("platform-legal"), payload, format="json")

    assert response.status_code == 201, response.json()
    assert response.json()["version"] == 2
    assert response.json()["published_by_name"] == admin.full_name
    assert AuditEvent.objects.filter(action=Action.LEGAL_DOCUMENT_PUBLISHED).exists()


def test_new_version_requires_summary_of_changes() -> None:
    client = APIClient()
    client.force_authenticate(make_person(0, is_superuser=True))
    response = client.post(
        reverse("platform-legal"),
        {"kind": "terms", "title_pt": "T", "title_en": "T", "content_pt": "x", "content_en": "x"},
        format="json",
    )
    assert response.status_code == 400
    assert {"changes_pt", "changes_en"} <= response.json().keys()


def test_only_platform_admin_can_publish() -> None:
    client = APIClient()
    client.force_authenticate(make_person(1))
    assert client.get(reverse("platform-legal")).status_code == 403
