from datetime import timedelta

import pytest
from django.core import mail as django_mail
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.privacy import anonymize, export_data
from apps.audit.models import Action, AuditEvent
from apps.audit.viewer import rows
from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.libraries.models import LibraryCard, StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person
from apps.privacy import services
from apps.privacy.models import (
    DataProtectionOfficer,
    DataRequest,
    RequestStatus,
)

pytestmark = pytest.mark.django_db


def client_for(user, language: str = "pt-BR") -> APIClient:
    client = APIClient(HTTP_ACCEPT_LANGUAGE=language)
    client.force_authenticate(user)
    return client


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def owner(library):
    person = make_person(0, full_name="Ana Dona")
    give_role(person, library, StaffRole.OWNER)
    return person


@pytest.fixture
def manager(library):
    person = make_person(1, full_name="Diego Gerente")
    give_role(person, library, StaffRole.MANAGER)
    return person


@pytest.fixture
def worker(library):
    person = make_person(2, full_name="Maria Funcionária")
    give_role(person, library, StaffRole.WORKER)
    return person


@pytest.fixture
def member(library):
    person = make_person(3, full_name="Carla Membro")
    make_member(person, library)
    return person


def ask(client, library, kind="correction", description="Meu telefone está errado"):
    return client.post(
        reverse("privacy-my-requests"),
        {"kind": kind, "description": description},
        format="json",
    )


# --- Access ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["privacy-requests", "privacy-dpo"],
)
def test_panel_is_for_owners_and_managers_only(name, library, owner, manager, worker, member):
    url = reverse(name)
    assert client_for(owner).get(url).status_code == 200
    assert client_for(manager).get(url).status_code == 200
    assert client_for(worker).get(url).status_code == 403
    assert client_for(member).get(url).status_code == 403


# --- Requests -------------------------------------------------------------------------------


def test_member_makes_a_request_and_gets_an_email(
    library, member, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        response = ask(client_for(member), library)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "received"
    assert body["due_on"] == (timezone.localdate() + timedelta(days=15)).isoformat()
    assert len(django_mail.outbox) == 1
    message = django_mail.outbox[0]
    assert message.to == [member.email]
    assert "Biblioteca Central" in message.subject
    assert "Corrigir dados" in message.body
    event = AuditEvent.objects.get(action=Action.PRIVACY_REQUEST_CREATED)
    assert event.library == library
    assert event.metadata == {"request_kind": "correction"}


def test_former_members_can_still_ask(library, member):
    membership = member.memberships.get()
    membership.is_active = False
    membership.save()
    assert ask(client_for(member), library).status_code == 201


def test_one_open_request_per_kind(library, member):
    client = client_for(member)
    assert ask(client, library).status_code == 201
    second = ask(client, library)
    assert second.status_code == 400
    assert second.json()["code"] == "request_open"
    assert ask(client, library, kind="access").status_code == 201


@pytest.mark.parametrize(
    ("data", "field"),
    [
        ({"kind": "nonsense", "description": "x"}, "kind"),
        ({"kind": "correction", "description": "   "}, "description"),
        ({"kind": "access", "description": "x" * 2001}, "description"),
    ],
)
def test_invalid_requests(library, member, data, field):
    response = client_for(member).post(reverse("privacy-my-requests"), data, format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_staff_list_counts_and_due_soon(library, manager, member):
    soon = services.create_request(member, library, "access", "Quero meus dados", None)
    DataRequest.objects.filter(pk=soon.pk).update(due_on=timezone.localdate() + timedelta(days=2))
    later = services.create_request(member, library, "sharing", "Com quem?", None)
    closed = services.create_request(member, library, "portability", "Portar", None)
    services.change_status(closed, "answered", manager, None, answer="Feito")
    LibraryCard.objects.create(library=library, user=member, number="45108679")

    client = client_for(manager)
    url = reverse("privacy-requests")
    body = client.get(url).json()
    assert body["counts"] == {"open": 2, "due": 1, "closed": 1, "all": 3}
    assert [r["id"] for r in body["results"]] == [soon.pk, later.pk]  # nearest deadline first
    first = body["results"][0]
    assert first["member"] == {"id": member.pk, "name": "Carla Membro", "card": "45108679"}
    assert first["days_left"] == 2
    assert [r["id"] for r in client.get(url, {"status": "due"}).json()["results"]] == [soon.pk]
    closed_rows = client.get(url, {"status": "closed"}).json()["results"]
    assert [r["id"] for r in closed_rows] == [closed.pk]
    assert closed_rows[0]["days_left"] is None
    # The list shows names: it is a personal-data read.
    viewed = AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).first()
    assert viewed.metadata == {"view": "privacy_requests", "user_ids": [member.pk]}


def test_opening_a_request_is_recorded(library, manager, member):
    data_request = services.create_request(member, library, "access", "Quero meus dados", None)
    body = client_for(manager).get(reverse("privacy-request", args=[data_request.pk])).json()
    assert body["description"] == "Quero meus dados"
    assert [u["status"] for u in body["updates"]] == ["received"]
    viewed = AuditEvent.objects.get(action=Action.PERSONAL_DATA_VIEWED)
    assert viewed.target_id == str(data_request.pk)
    assert viewed.metadata == {"view": "privacy_request", "member": member.pk}


def test_status_flow_with_emails(library, manager, member, django_capture_on_commit_callbacks):
    data_request = services.create_request(member, library, "correction", "Telefone", None)
    client = client_for(manager)
    url = reverse("privacy-request-status", args=[data_request.pk])

    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(url, {"status": "in_review"}, format="json").status_code == 200
    assert "em análise" in django_mail.outbox[-1].subject

    missing = client.post(url, {"status": "answered", "answer": "  "}, format="json")
    assert missing.status_code == 400
    assert "answer" in missing.json()

    with django_capture_on_commit_callbacks(execute=True):
        response = client.post(
            url, {"status": "answered", "answer": "Corrigimos o telefone."}, format="json"
        )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "answered"
    assert body["closed_by"] == "Diego Gerente"
    assert [u["status"] for u in body["updates"]] == ["received", "in_review", "answered"]
    assert "Corrigimos o telefone." in django_mail.outbox[-1].body

    again = client.post(url, {"status": "refused", "answer": "Não"}, format="json")
    assert again.status_code == 400
    assert again.json()["code"] == "request_closed"
    updated = AuditEvent.objects.filter(action=Action.PRIVACY_REQUEST_UPDATED)
    assert [e.metadata["status"] for e in updated.order_by("id")] == ["in_review", "answered"]


def test_email_goes_out_in_the_members_language(
    library, manager, member, django_capture_on_commit_callbacks
):
    member.language = "en"
    member.save()
    data_request = services.create_request(member, library, "access", "My data", None)
    with django_capture_on_commit_callbacks(execute=True):
        client_for(manager).post(
            reverse("privacy-request-status", args=[data_request.pk]),
            {"status": "refused", "answer": "We need your card number."},
            format="json",
        )
    message = django_mail.outbox[-1]
    assert message.subject == "Your data request was refused - Biblioteca Central"
    assert "Access my data" in message.body


def test_draft_is_saved_without_sending(
    library, manager, member, django_capture_on_commit_callbacks
):
    data_request = services.create_request(member, library, "access", "Quero", None)
    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(manager).patch(
            reverse("privacy-request", args=[data_request.pk]),
            {"draft_answer": "Rascunho"},
            format="json",
        )
    assert response.json()["draft_answer"] == "Rascunho"
    assert response.json()["status"] == "received"
    assert django_mail.outbox == []


def test_member_sees_own_requests_only(library, member):
    other = make_person(4)
    make_member(other, library)
    services.create_request(other, library, "access", "Dados do outro", None)
    mine = services.create_request(member, library, "sharing", "Com quem?", None)
    body = client_for(member).get(reverse("library-privacy")).json()
    assert [r["id"] for r in body["requests"]] == [mine.pk]
    assert body["can_request"] is True
    assert len(body["kinds"]) == 10
    required = {k["value"]: k["description_required"] for k in body["kinds"]}
    assert required["access"] is False
    assert required["correction"] is True


# --- Policy ---------------------------------------------------------------------------------


@pytest.fixture
def book(library):
    book = Book.objects.create(library=library, title="O Cortiço", age_rating="L")
    catalog.add_copies(book, 1)
    return book


# --- DPO ------------------------------------------------------------------------------------


def test_managers_see_the_dpo_and_acceptances_but_only_owners_edit(library, manager, member):
    from apps.legal.services import accept, current_documents

    accept(member, current_documents(), None)
    client = client_for(manager)
    url = reverse("privacy-dpo")
    assert client.get(url).json() == {
        "dpo": None,
        "policy_version": 1,
        "accepted_by": 1,
        "members": 1,
        "can_edit": False,
    }
    response = client.put(url, {"name": "Fernanda", "email": "dpo@example.com"}, format="json")
    assert response.status_code == 403


def test_dpo_name_and_email_required_phone_optional(library, owner, member):
    client = client_for(owner)
    url = reverse("privacy-dpo")
    assert client.get(url).json()["can_edit"] is True
    missing = client.put(url, {"name": "", "email": "x"}, format="json")
    assert set(missing.json()) >= {"name", "email"}
    bad_phone = client.put(
        url, {"name": "Fernanda", "email": "dpo@example.com", "phone": "123"}, format="json"
    )
    assert "phone" in bad_phone.json()
    saved = client.put(
        url,
        {"name": "Fernanda Rocha", "email": "dpo@example.com", "phone": "(11) 3333-4444"},
        format="json",
    )
    assert saved.json() == {
        "name": "Fernanda Rocha",
        "email": "dpo@example.com",
        "phone": "1133334444",
    }
    client.put(url, {"name": "Fernanda Rocha", "email": "outro@example.com"}, format="json")
    assert DataProtectionOfficer.objects.get().phone == ""
    events = AuditEvent.objects.filter(action=Action.DPO_UPDATED).order_by("id")
    assert [e.metadata["fields"] for e in events] == [
        ["name", "email", "phone"],
        ["email", "phone"],
    ]
    # Members see it on the library's privacy page.
    body = client_for(member).get(reverse("library-privacy")).json()
    assert body["dpo"]["name"] == "Fernanda Rocha"


# --- Audit log, export and anonymization -----------------------------------------------------


def test_audit_log_reads_the_new_events(library, manager, member):
    data_request = services.create_request(member, library, "correction", "Telefone", None)
    services.change_status(data_request, "refused", manager, None, answer="Não")
    services.save_dpo(library, manager, None, {"name": "F", "email": "f@example.com", "phone": ""})
    events = AuditEvent.objects.filter(library=library).order_by("id")
    shown = {r["action"]: r for r in rows(list(events), library=library)}
    created = shown[Action.PRIVACY_REQUEST_CREATED]
    assert (
        created["target"] == "Corrigir dados incompletos, inexatos ou desatualizados · Carla Membro"
    )
    assert created["summary"] == "Corrigir dados incompletos, inexatos ou desatualizados"
    assert "Situação: Recusado" in shown[Action.PRIVACY_REQUEST_UPDATED]["summary"]
    assert shown[Action.DPO_UPDATED]["summary"] == "Campos: nome, e-mail, telefone"


def test_export_and_anonymization(library, manager, member):
    data_request = services.create_request(member, library, "access", "Meu CPF é 123", None)
    services.change_status(data_request, "answered", manager, None, answer="Segue anexo")
    data = export_data(member)
    assert "library_policies_accepted" not in data
    assert data["data_requests"][0]["description"] == "Meu CPF é 123"

    still_open = services.create_request(member, library, "sharing", "Com quem?", None)
    member.deletion_requested_at = timezone.now()
    member.is_active = False
    member.save()
    anonymize(member)
    data_request.refresh_from_db()
    assert (data_request.description, data_request.answer) == ("", "")
    assert data_request.status == RequestStatus.ANSWERED
    still_open.refresh_from_db()
    assert still_open.status == RequestStatus.REFUSED
    assert still_open.closed_at is not None
    assert [u.status for u in still_open.updates.all()] == ["received", "refused"]


def test_description_optional_only_for_simple_kinds(library, member):
    client = client_for(member)
    assert ask(client, library, kind="access", description="").status_code == 201
    correction = ask(client, library, kind="correction", description="")
    assert correction.status_code == 400
    assert "description" in correction.json()


def test_managers_cannot_handle_their_own_request(library, manager):
    make_member(manager, library)
    own = services.create_request(manager, library, "access", "", None)
    client = client_for(manager)
    response = client.post(
        reverse("privacy-request-status", args=[own.pk]),
        {"status": "in_review"},
        format="json",
    )
    assert response.json()["code"] == "own_request"
    draft = client.patch(
        reverse("privacy-request", args=[own.pk]), {"draft_answer": "x"}, format="json"
    )
    assert draft.json()["code"] == "own_request"


def test_answer_email_names_the_dpo(library, manager, member, django_capture_on_commit_callbacks):
    services.save_dpo(
        library, manager, None, {"name": "Fernanda Rocha", "email": "dpo@example.com", "phone": ""}
    )
    data_request = services.create_request(member, library, "access", "", None)
    with django_capture_on_commit_callbacks(execute=True):
        services.change_status(data_request, "answered", manager, None, answer="Segue")
    assert "Fernanda Rocha (dpo@example.com)" in django_mail.outbox[-1].body
