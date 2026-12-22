"""No N+1 queries (requirements §8.1): a page with many rows makes the same number of
queries as a page with few, and stays under a small ceiling.

The data comes from seed_mass at a tiny scale, so every list has rows of every kind.
"""

import pytest
from django.core.management import call_command
from django.db import connection
from django.db.models import Count
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.management.commands.seed_mass import SEED_DOMAIN, cpf_for
from apps.legal.models import Consent, DocumentKind, LegalDocument
from apps.loans.models import Loan, LoanStatus, Reservation

pytestmark = pytest.mark.django_db

# Generous on purpose: a list with an N+1 makes at least one query per row (24 or 50 here).
CEILING = 20


@pytest.fixture
def seeded():
    call_command("seed_mass", scale=0.001, stdout=open("/dev/null", "w"))  # noqa: SIM115


def client_for(cpf: str) -> APIClient:
    client = APIClient()
    client.force_login(User.objects.get(cpf=cpf))
    return client


def measure(client: APIClient, url: str, **params) -> tuple[int, int]:
    """(queries, rows) for one request."""
    client.get(url, params)  # warm per-process caches (genres, holidays)
    with CaptureQueriesContext(connection) as queries:
        response = client.get(url, params)
    assert response.status_code == 200, response.content[:200]
    data = response.json()
    rows = data.get("results", data) if isinstance(data, dict) else data
    if isinstance(rows, dict):  # e.g. {"current": [...]} shapes
        rows = next((v for v in rows.values() if isinstance(v, list)), [])
    return len(queries), len(rows)


def assert_flat(few: tuple[int, int], many: tuple[int, int]) -> None:
    (q_few, rows_few), (q_many, rows_many) = few, many
    assert rows_many > rows_few >= 1, (rows_few, rows_many)
    assert q_many == q_few, f"{q_few} queries for {rows_few} rows, {q_many} for {rows_many}"
    assert q_many <= CEILING, q_many


def members_by_loans(**filters) -> tuple[str, str]:
    """CPFs of the seeded member with the most and the fewest (at least one) such loans."""
    ranked = list(
        Loan.objects.filter(member__email__endswith=f"@{SEED_DOMAIN}", **filters)
        .values("member__cpf")
        .annotate(n=Count("id"))
        .order_by("-n", "member__cpf")
    )
    return ranked[0]["member__cpf"], ranked[-1]["member__cpf"]


def manager() -> APIClient:
    return client_for(cpf_for(1))


def worker() -> APIClient:
    return client_for(cpf_for(3))


# --- Members --------------------------------------------------------------------------------------


def test_catalog_pages(seeded) -> None:
    client = client_for(cpf_for(100))
    url = reverse("books")
    assert_flat(measure(client, url, page=3), measure(client, url, page=1))


def test_magazine_list(seeded) -> None:
    client = client_for(cpf_for(100))
    url = reverse("magazines")
    from apps.catalog.models import Magazine

    one = Magazine.objects.order_by("id").first().title
    assert_flat(measure(client, url, q=one), measure(client, url))


def test_book_detail_and_queue(seeded, django_assert_max_num_queries) -> None:
    busy = Reservation.objects.values("book").annotate(n=Count("id")).order_by("-n")[0]["book"]
    for name, client in (("book-detail", client_for(cpf_for(100))), ("book-queue", worker())):
        kwargs = {"book_id": busy} if name == "book-detail" else {"item_id": busy}
        client.get(reverse(name, kwargs=kwargs))
        with django_assert_max_num_queries(CEILING):
            assert client.get(reverse(name, kwargs=kwargs)).status_code == 200


def test_my_current_loans(seeded) -> None:
    # Ranked by loans on loan, so both lists need the "someone waiting?" read.
    heavy, light = members_by_loans(status=LoanStatus.ACTIVE)
    url = reverse("my-loans")
    assert_flat(measure(client_for(light), url), measure(client_for(heavy), url))


def test_my_loan_history(seeded) -> None:
    heavy, light = members_by_loans(status=LoanStatus.RETURNED)
    url = reverse("my-loans")
    assert_flat(
        measure(client_for(light), url, scope="history"),
        measure(client_for(heavy), url, scope="history"),
    )


def test_my_reservations(seeded) -> None:
    # The same member with one place in line, then with all of them: the member checks stop
    # at the first problem found, so two different members could differ by a query.
    first = Reservation.objects.select_related("member").first()
    user = first.member
    rest = Reservation.objects.exclude(pk=first.pk)
    parked = User.objects.filter(email__endswith=f"@{SEED_DOMAIN}").exclude(pk=user.pk).first()
    ids = list(rest.values_list("pk", flat=True))
    rest.update(member=parked)
    url = reverse("my-reservations")
    client = client_for(user.cpf)
    few = measure(client, url)
    Reservation.objects.filter(pk__in=ids).update(member=user)
    assert_flat(few, measure(client, url))


# --- Staff ----------------------------------------------------------------------------------------


def test_staff_loans(seeded) -> None:
    url = reverse("library-loans")
    client = worker()
    # Both lists hold loans on loan and requests, so the same extra reads apply.
    one = Loan.objects.filter(status=LoanStatus.ACTIVE).select_related("member").first().member
    assert_flat(measure(client, url, q=one.full_name), measure(client, url, status="all"))


def last_page(client: APIClient, url: str, size: int) -> int:
    return (client.get(url).json()["count"] + size - 1) // size


def test_members_page(seeded) -> None:
    url = reverse("library-members")
    client = manager()
    assert_flat(measure(client, url, filter="late"), measure(client, url))


def test_staff_fines(seeded) -> None:
    url = reverse("library-fines")
    client = worker()
    assert_flat(measure(client, url, status="open"), measure(client, url, status="closed"))


def test_waiting_lines(seeded) -> None:
    url = reverse("library-queues")
    client = worker()
    title = Reservation.objects.select_related("book").first().book.title
    assert_flat(measure(client, url, q=title), measure(client, url))


def test_desk_member_view(seeded) -> None:
    heavy, light = members_by_loans(status__in=[LoanStatus.ACTIVE, LoanStatus.REQUESTED])
    client = worker()
    counts = []
    for cpf in (light, heavy):
        user_id = User.objects.get(cpf=cpf).pk
        url = reverse("circulation-member", kwargs={"user_id": user_id})
        client.get(url)
        with CaptureQueriesContext(connection) as queries:
            assert client.get(url).status_code == 200
        counts.append(len(queries))
    assert counts[0] == counts[1] <= CEILING, counts


def test_audit_log(seeded) -> None:
    url = reverse("library-audit")
    client = manager()
    assert_flat(measure(client, url, page=last_page(client, url, 50)), measure(client, url))


def test_dashboard(seeded, django_assert_max_num_queries) -> None:
    client = manager()
    for name in ("dashboard", "dashboard-overdue", "circulation"):
        client.get(reverse(name))
        with django_assert_max_num_queries(40 if name == "dashboard" else CEILING):
            assert client.get(reverse(name)).status_code == 200


# --- Every request --------------------------------------------------------------------------------


def test_the_terms_check_is_one_query_per_request(seeded) -> None:
    """The consent middleware runs on every API call of a logged-in person."""
    from apps.legal.services import pending_documents

    top = 10
    for kind in DocumentKind.values:
        for version in (top + 1, top + 2, top + 3):
            LegalDocument.objects.create(
                kind=kind,
                version=version,
                title_pt="T",
                title_en="T",
                content_pt="x",
                content_en="x",
            )
    user = User.objects.get(cpf=cpf_for(100))
    with CaptureQueriesContext(connection) as queries:
        pending = pending_documents(user)
    assert len(queries) == 1
    assert [(d.kind, d.version) for d in pending] == [("terms", 13), ("privacy", 13)]

    Consent.objects.create(user=user, document=pending[0])
    assert [d.kind for d in pending_documents(user)] == ["privacy"]
