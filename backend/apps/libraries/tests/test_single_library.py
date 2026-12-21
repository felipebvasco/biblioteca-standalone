"""One library per installation: what the multi-tenant edition had and this one must not, and
the membership rules that replace joining and leaving."""

import importlib
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.factories import PASSWORD
from apps.audit.log import record
from apps.audit.models import Action, AuditEvent
from apps.audit.viewer import category_of, library_events, visible_categories
from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.libraries.cards import ensure_card
from apps.libraries.models import (
    Library,
    LibraryCard,
    LibraryMember,
    MembershipRequest,
    RequestStatus,
    StaffRole,
)

from .factories import give_role, make_library, make_member, make_person
from .test_minor_requests import make_minor

pytestmark = pytest.mark.django_db


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def library():
    return make_library()


# --- The data migration ------------------------------------------------------------------------


class _FakeApps:
    """Stands in for the migration's app registry with a given number of libraries."""

    def __init__(self, count: int):
        self.count = count

    def get_model(self, app_label, name):
        count = self.count

        class Manager:
            def count(self):
                return count

        class Model:
            objects = Manager()

        return Model


def test_the_migration_refuses_a_database_with_several_libraries() -> None:
    migration = importlib.import_module("apps.libraries.migrations.0008_single_library")
    migration.ensure_single_library(_FakeApps(1), None)  # one (or none) is fine
    migration.ensure_single_library(_FakeApps(0), None)
    with pytest.raises(RuntimeError, match="more than one library"):
        migration.ensure_single_library(_FakeApps(2), None)


# --- Routes of the multi-tenant edition are gone --------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "/api/platform/libraries/",
        "/api/platform/legal/",
        "/api/platform/audit/",
        "/api/libraries/",
        "/api/libraries/1/",
        "/api/libraries/1/books/",
        "/api/libraries/1/join/",
        "/api/libraries/1/leave/",
        "/api/library/privacy/policy/1/",
        "/api/library/privacy/accept/",
        "/api/cards/1/",
    ],
)
def test_multi_tenant_routes_answer_404(library, path) -> None:
    owner = make_person(0)
    give_role(owner, library, StaffRole.OWNER)
    client = client_for(owner)
    assert client.get(path).status_code == 404
    assert client.post(path, {}, format="json").status_code == 404


def test_a_django_superuser_has_no_role_in_the_app(library) -> None:
    admin = User.objects.create_superuser(cpf="39053344705", email="a@example.com", password="x")
    me = client_for(admin).get(reverse("auth-me")).json()
    assert me["staff_role"] is None
    assert me["membership"]["status"] == "none"
    assert client_for(admin).get(reverse("library-staff")).status_code == 403


# --- Members only: people waiting for approval cannot borrow ----------------------------------


@pytest.mark.parametrize("decision", [RequestStatus.PENDING, RequestStatus.REJECTED])
def test_a_minor_waiting_or_refused_cannot_borrow_or_reserve(library, decision) -> None:
    minor = make_minor()
    MembershipRequest.objects.create(library=library, user=minor, status=decision)
    book = Book.objects.create(library=library, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(book, 1)
    client = client_for(minor)

    loan = client.post(reverse("book-loan", kwargs={"book_id": book.pk}))
    assert loan.status_code == 400
    assert loan.json()["code"] == "not_member"
    reserve = client.post(reverse("book-reserve", kwargs={"book_id": book.pk}))
    assert reserve.status_code == 400
    # The catalog stays open to them.
    assert client.get(reverse("books")).status_code == 200


# --- Membership events in the audit log ---------------------------------------------------------


def test_becoming_a_member_later_is_recorded(library) -> None:
    person = make_person(1)
    assert client_for(person).post(reverse("library-membership")).status_code == 204
    event = AuditEvent.objects.get(action=Action.MEMBER_JOINED)
    membership = LibraryMember.objects.get(user=person)
    assert (event.actor, event.library, event.target_id) == (person, library, str(membership.pk))


def test_deleting_the_account_ends_the_membership_and_logging_in_brings_it_back(library) -> None:
    person = make_person(1)
    make_member(person, library)
    card = ensure_card(person, library)
    client = APIClient()
    client.post(reverse("auth-login"), {"cpf": person.cpf, "password": PASSWORD}, format="json")
    response = client.post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")
    assert response.status_code == 200
    assert AuditEvent.objects.filter(action=Action.DELETION_REQUESTED, actor=person).exists()
    assert not LibraryMember.objects.get(user=person).is_active

    # Logging in within 30 days: the membership and the same card come back.
    login = APIClient()
    answer = login.post(
        reverse("auth-login"), {"cpf": person.cpf, "password": PASSWORD}, format="json"
    )
    assert answer.json()["deletion_cancelled"] is True
    assert answer.json()["membership"] == {"status": "member", "rejection_reason": None}
    card.refresh_from_db()
    assert card.revoked_at is None
    # The terms are still enforced (this edition has no library policy of its own any more).
    blocked = login.get(reverse("my-card"))
    assert (blocked.status_code, blocked.json()["code"]) == (403, "consent_required")
    pending = [doc["id"] for doc in answer.json()["pending_documents"]]
    accepted = login.post(reverse("legal-accept"), {"document_ids": pending}, format="json")
    assert accepted.status_code == 204
    shown = login.get(reverse("my-card")).json()["card"]["number"]
    assert shown.replace(" ", "") == card.number
    assert AuditEvent.objects.filter(action=Action.DELETION_CANCELLED, actor=person).exists()


def test_anonymization_revokes_the_card(library) -> None:
    person = make_person(1)
    make_member(person, library)
    card = ensure_card(person, library)
    client_for(person).post(reverse("auth-delete-account"), {"password": PASSWORD}, format="json")
    User.objects.filter(pk=person.pk).update(
        deletion_requested_at=timezone.now() - timedelta(days=31)
    )
    call_command("anonymize_deleted_accounts")
    card.refresh_from_db()
    assert card.revoked_at is not None
    assert not LibraryCard.objects.filter(user=person, revoked_at__isnull=True).exists()


# --- Audit categories: what managers see -----------------------------------------------------


def test_managers_see_policy_publications_and_dpo_changes_but_not_administration(library) -> None:
    owner = make_person(0)
    give_role(owner, library, StaffRole.OWNER)
    record(Action.LEGAL_DOCUMENT_PUBLISHED, actor=owner, library=library)
    record(Action.DPO_UPDATED, actor=owner, library=library)
    record(Action.LIBRARY_UPDATED, actor=owner, library=library)

    assert category_of(Action.LEGAL_DOCUMENT_PUBLISHED.value) == "privacy"
    assert category_of(Action.DPO_UPDATED.value) == "privacy"
    assert category_of(Action.LIBRARY_UPDATED.value) == "administration"
    assert "administration" not in visible_categories(owner=False)

    seen_by_manager = set(library_events(library, {}, owner=False).values_list("action", flat=True))
    assert Action.LEGAL_DOCUMENT_PUBLISHED.value in seen_by_manager
    assert Action.DPO_UPDATED.value in seen_by_manager
    assert Action.LIBRARY_UPDATED.value not in seen_by_manager
    seen_by_owner = set(library_events(library, {}, owner=True).values_list("action", flat=True))
    assert Action.LIBRARY_UPDATED.value in seen_by_owner


# --- Query counts --------------------------------------------------------------------------------


def test_the_library_page_uses_few_queries_whatever_the_number_of_members(
    library, django_assert_max_num_queries
) -> None:
    for n in range(1, 6):
        make_member(make_person(n), library)
    member = User.objects.get(cpf="11144477735")

    with django_assert_max_num_queries(2):
        assert APIClient().get(reverse("library-detail")).status_code == 200
    client = client_for(member)
    with django_assert_max_num_queries(4):
        response = client.get(reverse("library-detail"))
    assert response.json()["membership"]["status"] == "member"


def test_scoped_views_look_the_library_up_once(library, django_assert_max_num_queries) -> None:
    worker = make_person(0)
    give_role(worker, library, StaffRole.WORKER)
    book = Book.objects.create(library=library, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(book, 2)
    client = client_for(worker)
    client.get(reverse("books"))  # warm caches (genres, settings)

    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as queries:
        assert client.get(reverse("books")).status_code == 200
    library_lookups = [
        q["sql"]
        for q in queries.captured_queries
        if 'FROM "libraries_library"' in q["sql"] and "JOIN" not in q["sql"]
    ]
    assert len(library_lookups) == 1, library_lookups
    assert Library.objects.count() == 1
