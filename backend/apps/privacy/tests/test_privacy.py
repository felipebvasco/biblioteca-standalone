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
from apps.libraries.services import RuleViolation
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person
from apps.loans import services as loans
from apps.loans.models import Loan, LoanStatus
from apps.privacy import services
from apps.privacy.models import (
    DataProtectionOfficer,
    DataRequest,
    LibraryPolicy,
    LibraryPolicyConsent,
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


def publish(library, by, version_texts="v"):
    return services.publish_policy(
        library,
        by,
        None,
        content_pt=f"Política {version_texts}",
        content_en=f"Policy {version_texts}",
        changes_pt="Mudou",
        changes_en="Changed",
    )


def ask(client, library, kind="correction", description="Meu telefone está errado"):
    return client.post(
        reverse("privacy-my-requests", args=[library.pk]),
        {"kind": kind, "description": description},
        format="json",
    )


# --- Access ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    ["privacy-requests", "privacy-policy", "privacy-dpo"],
)
def test_panel_is_for_owners_and_managers_only(name, library, owner, manager, worker, member):
    url = reverse(name, args=[library.pk])
    assert client_for(owner).get(url).status_code == 200
    assert client_for(manager).get(url).status_code == 200
    assert client_for(worker).get(url).status_code == 403
    assert client_for(member).get(url).status_code == 403


def test_other_librarys_requests_are_not_reachable(library, manager, member):
    other = make_library("Outra", cnpj="11444777000161")
    stranger = make_person(4)
    make_member(stranger, other)
    data_request = services.create_request(stranger, other, "access", "Quero meus dados", None)
    url = reverse("privacy-request", args=[library.pk, data_request.pk])
    assert client_for(manager).get(url).status_code == 404
    status_url = reverse("privacy-request-status", args=[library.pk, data_request.pk])
    response = client_for(manager).post(status_url, {"status": "in_review"}, format="json")
    assert response.status_code == 404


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


def test_people_who_never_joined_cannot_ask(library):
    assert ask(client_for(make_person(4)), library).status_code == 400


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
    response = client_for(member).post(
        reverse("privacy-my-requests", args=[library.pk]), data, format="json"
    )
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
    url = reverse("privacy-requests", args=[library.pk])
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
    body = (
        client_for(manager)
        .get(reverse("privacy-request", args=[library.pk, data_request.pk]))
        .json()
    )
    assert body["description"] == "Quero meus dados"
    assert [u["status"] for u in body["updates"]] == ["received"]
    viewed = AuditEvent.objects.get(action=Action.PERSONAL_DATA_VIEWED)
    assert viewed.target_id == str(data_request.pk)
    assert viewed.metadata == {"view": "privacy_request", "member": member.pk}


def test_status_flow_with_emails(library, manager, member, django_capture_on_commit_callbacks):
    data_request = services.create_request(member, library, "correction", "Telefone", None)
    client = client_for(manager)
    url = reverse("privacy-request-status", args=[library.pk, data_request.pk])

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
            reverse("privacy-request-status", args=[library.pk, data_request.pk]),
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
            reverse("privacy-request", args=[library.pk, data_request.pk]),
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
    body = client_for(member).get(reverse("library-privacy", args=[library.pk])).json()
    assert [r["id"] for r in body["requests"]] == [mine.pk]
    assert body["can_request"] is True
    assert len(body["kinds"]) == 10
    required = {k["value"]: k["description_required"] for k in body["kinds"]}
    assert required["access"] is False
    assert required["correction"] is True


# --- Policy ---------------------------------------------------------------------------------


def test_publish_versions_and_summary_required_after_the_first(library, manager):
    client = client_for(manager)
    url = reverse("privacy-policy", args=[library.pk])
    first = client.post(url, {"content_pt": "Texto", "content_en": "Text"}, format="json")
    assert first.status_code == 201
    assert first.json()["version"] == 1
    no_summary = client.post(url, {"content_pt": "Texto 2", "content_en": "Text 2"}, format="json")
    assert no_summary.status_code == 400
    assert "changes_pt" in no_summary.json()
    missing_en = client.post(url, {"content_pt": "Texto"}, format="json")
    assert "content_en" in missing_en.json()
    second = client.post(
        url,
        {
            "content_pt": "Texto 2",
            "content_en": "Text 2",
            "changes_pt": "Câmeras",
            "changes_en": "Cameras",
        },
        format="json",
    )
    assert second.json()["version"] == 2
    body = client.get(url).json()
    assert body["current"]["version"] == 2
    assert [v["version"] for v in body["versions"]] == [2, 1]
    assert AuditEvent.objects.filter(action=Action.PRIVACY_POLICY_PUBLISHED).count() == 2


def test_published_versions_never_change(library, manager):
    policy = publish(library, manager)
    policy.content_pt = "Outro"
    with pytest.raises(RuntimeError):
        policy.save()


def test_members_read_in_their_language(library, manager, member):
    publish(library, manager)
    url = reverse("library-privacy", args=[library.pk])
    assert client_for(member).get(url).json()["policy"]["content"] == "Política v"
    english = client_for(member, "en").get(url).json()["policy"]
    assert english["content"] == "Policy v"
    version = client_for(make_person(4)).get(
        reverse("privacy-policy-version", args=[library.pk, 1])
    )
    assert version.status_code == 200  # policies are public, for whoever is deciding to join


def test_join_requires_accepting_the_current_policy(library, manager):
    publish(library, manager)
    person = make_person(4)
    client = client_for(person)
    url = reverse("library-join", args=[library.pk])
    refused = client.post(url, {}, format="json")
    assert refused.status_code == 400
    assert refused.json()["code"] == "policy_required"
    assert not person.memberships.exists()
    assert client.post(url, {"policy_version": 1}, format="json").status_code == 204
    consent = LibraryPolicyConsent.objects.get(user=person)
    assert consent.policy.version == 1
    assert AuditEvent.objects.filter(action=Action.PRIVACY_POLICY_ACCEPTED).count() == 1


def test_failed_join_records_no_acceptance(library, manager):
    publish(library, manager)
    person = make_person(4, complete=False)
    response = client_for(person).post(
        reverse("library-join", args=[library.pk]), {"policy_version": 1}, format="json"
    )
    assert response.json()["code"] == "profile_incomplete"
    assert not LibraryPolicyConsent.objects.exists()


@pytest.fixture
def book(library):
    book = Book.objects.create(library=library, title="O Cortiço", age_rating="L")
    catalog.add_copies(book, 1)
    return book


def test_new_version_blocks_only_this_library(library, manager, member, book):
    publish(library, manager)
    services.accept_policy(member, LibraryPolicy.objects.get(), None)
    other = make_library("Outra", cnpj="11444777000161")
    make_member(member, other)
    other_book = Book.objects.create(library=other, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(other_book, 1)
    publish(library, manager, "v2")

    me = client_for(member).get(reverse("auth-me")).json()
    pending = {m["library_name"]: m["policy_pending"] for m in me["memberships"]}
    assert pending == {"Biblioteca Central": True, "Outra": False}

    with pytest.raises(RuleViolation) as caught:
        loans.request_loan(member, book)
    assert caught.value.code == "policy_pending"
    with pytest.raises(RuleViolation):
        loans.reserve(member, book)
    loans.request_loan(member, other_book)  # other libraries are not affected
    # Data requests are never blocked: LGPD rights do not depend on accepting.
    assert ask(client_for(member), library).status_code == 201


def test_renewal_is_blocked_until_accepted(library, manager, member, book):
    copy = book.copies.get()
    loan = Loan.objects.create(
        library=library,
        member=member,
        copy=copy,
        status=LoanStatus.ACTIVE,
        hold_until=timezone.localdate(),
        due_date=timezone.localdate() + timedelta(days=3),
    )
    publish(library, manager)
    with pytest.raises(RuleViolation) as caught:
        loans.renew(loan.pk, member)
    assert caught.value.code == "policy_pending"

    client = client_for(member)
    accept = reverse("privacy-accept", args=[library.pk])
    stale = client.post(accept, {"version": 0}, format="json")
    assert stale.status_code == 409
    assert client.post(accept, {"version": 1}, format="json").status_code == 200
    assert loans.renew(loan.pk, member).renewals == 1


def test_only_members_accept(library, manager):
    publish(library, manager)
    response = client_for(make_person(4)).post(
        reverse("privacy-accept", args=[library.pk]), {"version": 1}, format="json"
    )
    assert response.status_code == 403


def test_policy_panel_counts_acceptances(library, manager, member):
    policy = publish(library, manager)
    services.accept_policy(member, policy, None)
    other = make_person(4)
    make_member(other, library)
    body = client_for(manager).get(reverse("privacy-policy", args=[library.pk])).json()
    assert (body["accepted_by"], body["members"]) == (1, 2)


# --- DPO ------------------------------------------------------------------------------------


def test_dpo_name_and_email_required_phone_optional(library, manager, member):
    client = client_for(manager)
    url = reverse("privacy-dpo", args=[library.pk])
    assert client.get(url).json() == {"dpo": None}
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
    body = client_for(member).get(reverse("library-privacy", args=[library.pk])).json()
    assert body["dpo"]["name"] == "Fernanda Rocha"


# --- Audit log, export and anonymization -----------------------------------------------------


def test_audit_log_reads_the_new_events(library, manager, member):
    data_request = services.create_request(member, library, "correction", "Telefone", None)
    services.change_status(data_request, "refused", manager, None, answer="Não")
    publish(library, manager)
    services.save_dpo(library, manager, None, {"name": "F", "email": "f@example.com", "phone": ""})
    events = AuditEvent.objects.filter(library=library).order_by("id")
    shown = {r["action"]: r for r in rows(list(events), library=library)}
    created = shown[Action.PRIVACY_REQUEST_CREATED]
    assert (
        created["target"] == "Corrigir dados incompletos, inexatos ou desatualizados · Carla Membro"
    )
    assert created["summary"] == "Corrigir dados incompletos, inexatos ou desatualizados"
    assert "Situação: Recusado" in shown[Action.PRIVACY_REQUEST_UPDATED]["summary"]
    assert shown[Action.PRIVACY_POLICY_PUBLISHED]["summary"] == "Versão: 1"
    assert shown[Action.DPO_UPDATED]["summary"] == "Campos: nome, e-mail, telefone"


def test_export_and_anonymization(library, manager, member):
    policy = publish(library, manager)
    services.accept_policy(member, policy, None)
    data_request = services.create_request(member, library, "access", "Meu CPF é 123", None)
    services.change_status(data_request, "answered", manager, None, answer="Segue anexo")
    data = export_data(member)
    assert data["library_policies_accepted"][0]["version"] == 1
    assert data["data_requests"][0]["description"] == "Meu CPF é 123"

    member.deletion_requested_at = timezone.now()
    member.is_active = False
    member.save()
    still_open = services.create_request(member, library, "sharing", "Com quem?", None)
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
        reverse("privacy-request-status", args=[library.pk, own.pk]),
        {"status": "in_review"},
        format="json",
    )
    assert response.json()["code"] == "own_request"
    draft = client.patch(
        reverse("privacy-request", args=[library.pk, own.pk]), {"draft_answer": "x"}, format="json"
    )
    assert draft.json()["code"] == "own_request"


def test_managers_cannot_change_another_librarys_policy_or_dpo(library, manager):
    other = make_library("Outra", cnpj="11444777000161")
    client = client_for(manager)
    policy = client.post(
        reverse("privacy-policy", args=[other.pk]),
        {"content_pt": "x", "content_en": "y"},
        format="json",
    )
    assert policy.status_code == 403
    dpo = client.put(
        reverse("privacy-dpo", args=[other.pk]),
        {"name": "F", "email": "f@example.com"},
        format="json",
    )
    assert dpo.status_code == 403
    assert not LibraryPolicy.objects.exists()
    assert not DataProtectionOfficer.objects.exists()


def test_first_version_asks_current_members_too(library, manager, member):
    publish(library, manager)
    assert services.policy_pending(member, library)


def test_former_members_rejoining_accept_the_current_version(library, manager, member):
    membership = member.memberships.get()
    membership.is_active = False
    membership.save()
    publish(library, manager)
    client = client_for(member)
    url = reverse("library-join", args=[library.pk])
    assert client.post(url, {}, format="json").json()["code"] == "policy_required"
    assert client.post(url, {"policy_version": 1}, format="json").status_code == 204


def test_places_already_in_line_keep_being_served(library, manager, member, book):
    copy = book.copies.get()
    reader = make_person(4)
    make_member(reader, library)
    lent = Loan.objects.create(
        library=library,
        member=reader,
        copy=copy,
        status=LoanStatus.ACTIVE,
        hold_until=timezone.localdate(),
        due_date=timezone.localdate() + timedelta(days=3),
    )
    loans.reserve(member, book)
    publish(library, manager)  # the member has not accepted it
    Loan.objects.filter(pk=lent.pk).update(status=LoanStatus.RETURNED)
    served = loans.allocate(book)
    assert [r.member_id for r in served] == [member.pk]


def test_answer_email_names_the_dpo(library, manager, member, django_capture_on_commit_callbacks):
    services.save_dpo(
        library, manager, None, {"name": "Fernanda Rocha", "email": "dpo@example.com", "phone": ""}
    )
    data_request = services.create_request(member, library, "access", "", None)
    with django_capture_on_commit_callbacks(execute=True):
        services.change_status(data_request, "answered", manager, None, answer="Segue")
    assert "Fernanda Rocha (dpo@example.com)" in django_mail.outbox[-1].body
