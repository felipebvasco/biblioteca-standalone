from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.audit.models import Action, AuditEvent
from apps.catalog import services as catalog
from apps.catalog.models import Book, Issue, Magazine
from apps.fines.models import Fine, FineReason, FineStatus, PaymentMethod
from apps.libraries import cards
from apps.libraries.models import LibraryMember, StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person
from apps.loans.models import Loan, LoanStatus
from apps.reports import periods

pytestmark = pytest.mark.django_db


def client_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def at(day: date) -> datetime:
    """Noon local time on `day`, as an aware datetime."""
    return timezone.make_aware(datetime.combine(day, time(12)))


def make_loan(library, member, copy, *, picked: date | None, due: date | None, status):
    loan = Loan.objects.create(
        library=library,
        member=member,
        copy=copy,
        status=status,
        hold_until=picked or timezone.localdate(),
        due_date=due,
    )
    if picked:
        Loan.objects.filter(pk=loan.pk).update(picked_up_at=at(picked))
    return loan


def make_fine(loan, amount: str, status: str, *, closed: date | None = None, method: str = ""):
    return Fine.objects.create(
        library=loan.library,
        member=loan.member,
        loan=loan,
        reason=FineReason.LATE,
        amount=Decimal(amount),
        status=status,
        payment_method=method,
        closed_at=at(closed) if closed else None,
        paid_at=at(closed) if closed else None,
    )


@pytest.fixture
def library():
    return make_library()


@pytest.fixture
def manager(library):
    person = make_person(0)
    give_role(person, library, StaffRole.MANAGER)
    return person


@pytest.fixture
def worker(library):
    person = make_person(2)
    give_role(person, library, StaffRole.WORKER)
    return person


@pytest.fixture
def member(library):
    person = make_person(1)
    make_member(person, library)
    return person


@pytest.fixture
def book(library):
    book = Book.objects.create(library=library, title="Dom Casmurro", age_rating="L")
    catalog.add_copies(book, 3)
    return book


# --- Periods ----------------------------------------------------------------------------------


@pytest.fixture
def today(monkeypatch):
    day = date(2026, 12, 15)
    monkeypatch.setattr(periods.timezone, "localdate", lambda *a: day)
    return day


def test_rolling_periods_compare_with_the_span_before(today) -> None:
    p = periods.resolve("7d")
    assert (p.start, p.end) == (date(2026, 12, 9), today)
    assert (p.prev_start, p.prev_end) == (date(2026, 12, 2), date(2026, 12, 8))
    p = periods.resolve(None)  # 30 days by default
    assert p.key == "30d" and p.days == 30 and p.bucket == "day"
    assert p.prev_end == p.start - timedelta(days=1) and (p.prev_end - p.prev_start).days == 29


def test_month_periods(today) -> None:
    p = periods.resolve("month")
    assert (p.start, p.end) == (date(2026, 12, 1), today)
    assert (p.prev_start, p.prev_end) == (date(2026, 11, 1), date(2026, 11, 15))
    p = periods.resolve("last_month")
    assert (p.start, p.end) == (date(2026, 11, 1), date(2026, 11, 30))
    assert (p.prev_start, p.prev_end) == (date(2026, 10, 1), date(2026, 10, 31))


def test_month_to_date_is_capped_at_a_shorter_previous_month(monkeypatch) -> None:
    monkeypatch.setattr(periods.timezone, "localdate", lambda *a: date(2026, 3, 31))
    p = periods.resolve("month")
    assert (p.prev_start, p.prev_end) == (date(2026, 2, 1), date(2026, 2, 28))


def test_year_compares_with_the_same_days_last_year(today) -> None:
    p = periods.resolve("year")
    assert (p.start, p.end) == (date(2026, 1, 1), today)
    assert (p.prev_start, p.prev_end) == (date(2025, 1, 1), date(2025, 12, 15))
    assert p.bucket == "month"


def test_custom_period_validation(today) -> None:
    p = periods.resolve("custom", "2026-10-01", "2026-11-15")
    assert p.bucket == "week" and p.prev_end == date(2026, 9, 30)
    for start, end in [
        ("", ""),
        ("2026-11-02", "2026-11-01"),
        ("2026-12-01", "2026-12-16"),
        ("2024-01-01", "2026-12-01"),
    ]:
        with pytest.raises(periods.PeriodError):
            periods.resolve("custom", start, end)
    with pytest.raises(periods.PeriodError):
        periods.resolve("decade")


# --- Access -----------------------------------------------------------------------------------


def test_only_owners_and_managers_see_the_dashboard(library, manager, worker, member) -> None:
    url = reverse("dashboard", args=[library.pk])
    owner = make_person(3)
    give_role(owner, library, StaffRole.OWNER)
    assert client_for(manager).get(url).status_code == 200
    assert client_for(owner).get(url).status_code == 200
    assert client_for(worker).get(url).status_code == 403
    assert client_for(member).get(url).status_code == 403
    assert client_for(worker).get(reverse("dashboard-export", args=[library.pk])).status_code == 403


def test_a_manager_cannot_see_another_library(library, manager) -> None:
    other = make_library("Biblioteca do Bairro", cnpj="11444777000161")
    assert client_for(manager).get(reverse("dashboard", args=[other.pk])).status_code == 403


def test_invalid_period_is_a_bad_request(library, manager) -> None:
    url = reverse("dashboard", args=[library.pk])
    response = client_for(manager).get(url, {"period": "custom", "start": "2026-12-10"})
    assert response.status_code == 400


# --- Numbers ----------------------------------------------------------------------------------


@pytest.fixture
def history(library, member, book):
    """A small history: 2 pickups this period (one overdue), 1 in the previous one."""
    today = timezone.localdate()
    copies = list(book.copies.all())
    overdue = make_loan(
        library,
        member,
        copies[0],
        picked=today - timedelta(days=10),
        due=today - timedelta(days=3),
        status=LoanStatus.ACTIVE,
    )
    returned = make_loan(
        library,
        member,
        copies[1],
        picked=today - timedelta(days=5),
        due=today - timedelta(days=1),
        status=LoanStatus.RETURNED,
    )
    old = make_loan(
        library,
        member,
        copies[2],
        picked=today - timedelta(days=40),
        due=today - timedelta(days=33),
        status=LoanStatus.RETURNED,
    )
    make_fine(returned, "4.00", FineStatus.PAID, closed=today - timedelta(days=1), method="pix")
    make_fine(old, "10.00", FineStatus.PAID, closed=today - timedelta(days=35), method="cash")
    magazine = Magazine.objects.create(library=library, title="Revista Piauí", age_rating="L")
    issue = Issue.objects.create(magazine=magazine, number="312", year=2026)
    catalog.add_copies(issue, 1)
    mag_loan = make_loan(
        library,
        member,
        issue.copies.get(),
        picked=today - timedelta(days=2),
        due=today + timedelta(days=5),
        status=LoanStatus.ACTIVE,
    )
    make_fine(mag_loan, "2.50", FineStatus.WAIVED, closed=today)
    return {"overdue": overdue, "issue": issue}


def test_dashboard_numbers(library, manager, member, book, history) -> None:
    response = client_for(manager).get(reverse("dashboard", args=[library.pk]))
    assert response.status_code == 200
    data = response.json()
    s = data["summary"]
    assert s["active_loans"] == 2
    assert s["overdue_loans"] == 1
    assert s["pickups"] == 3 and s["pickups_previous"] == 1 and s["pickups_change"] == 200.0
    assert s["fine_revenue"] == "4.00" and s["fine_revenue_previous"] == "10.00"
    assert s["fines_waived"] == "2.50" and s["fines_outstanding"] == "0.00"
    assert data["fine_revenue_by_method"] == {"pix": "4.00"}
    assert sum(data["series"]["pickups"]) == 3
    assert sum(Decimal(v) for v in data["series"]["fines_counter"]) == Decimal("4.00")
    assert len(data["series"]["labels"]) == 30
    top = data["top_items"]
    assert top["all"][0] == {"kind": "book", "id": book.pk, "title": "Dom Casmurro", "loans": 2}
    assert top["magazines"][0]["issue"] == "nº 312"
    assert "overdue" not in data  # names are loaded separately
    assert not AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()


def test_new_members_are_split_into_adults_and_minors(library, manager) -> None:
    today = timezone.localdate()
    adult = make_person(4)
    minor = make_person(5, birth_date=date(today.year - 16, 1, 1))
    make_member(adult, library)
    make_member(minor, library)
    data = client_for(manager).get(reverse("dashboard", args=[library.pk])).json()
    assert data["summary"]["new_members"] == 2
    assert sum(data["series"]["new_adults"]) == 1
    assert sum(data["series"]["new_minors"]) == 1


def test_previous_period_members_are_counted(library, manager, member) -> None:
    LibraryMember.objects.filter(user=member).update(
        joined_at=at(timezone.localdate() - timedelta(days=45))
    )
    data = client_for(manager).get(reverse("dashboard", args=[library.pk])).json()
    assert data["summary"]["new_members"] == 0
    assert data["summary"]["new_members_previous"] == 1
    assert data["summary"]["new_members_change"] == -100.0


def test_overdue_rows_show_name_and_card_but_never_cpf(library, manager, member, history) -> None:
    card = cards.ensure_card(member, library)
    data = client_for(manager).get(reverse("dashboard-overdue", args=[library.pk])).json()
    (row,) = data
    assert row["member_name"] == member.full_name
    assert row["card_number"] == card.display_number
    assert row["days_late"] == 3 and Decimal(row["fine_so_far"]) > 0
    assert member.cpf not in str(data)
    event = AuditEvent.objects.get(action=Action.PERSONAL_DATA_VIEWED)
    assert event.metadata == {"view": "dashboard.overdue", "user_ids": [member.pk]}


def test_no_personal_data_view_is_logged_without_overdue_items(library, manager) -> None:
    response = client_for(manager).get(reverse("dashboard-overdue", args=[library.pk]))
    assert response.json() == []
    assert not AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()


def test_overdue_list_is_for_management_only(library, worker) -> None:
    url = reverse("dashboard-overdue", args=[library.pk])
    assert client_for(worker).get(url).status_code == 403


def test_overdue_list_query_count_does_not_grow_per_loan(
    library, manager, member, book, django_assert_max_num_queries
) -> None:
    today = timezone.localdate()
    catalog.add_copies(book, 7)
    for copy in book.copies.all():
        make_loan(
            library,
            member,
            copy,
            picked=today - timedelta(days=12),
            due=today - timedelta(days=4),
            status=LoanStatus.ACTIVE,
        )
    url = reverse("dashboard-overdue", args=[library.pk])
    with django_assert_max_num_queries(12):
        assert len(client_for(manager).get(url).json()) == 10


def test_day_boundaries_follow_sao_paulo_time(library, manager, member, book) -> None:
    """23:30 in São Paulo is 02:30 UTC the next day: it still counts on the local day."""
    yesterday = timezone.localdate() - timedelta(days=1)
    late_evening = timezone.make_aware(datetime.combine(yesterday, time(23, 30)))
    loan = make_loan(
        library, member, book.copies.first(), picked=None, due=None, status=LoanStatus.ACTIVE
    )
    Loan.objects.filter(pk=loan.pk).update(picked_up_at=late_evening)
    data = client_for(manager).get(reverse("dashboard", args=[library.pk])).json()
    labels = data["series"]["labels"]
    assert data["series"]["pickups"][labels.index(yesterday.isoformat())] == 1
    data = (
        client_for(manager)
        .get(
            reverse("dashboard", args=[library.pk]),
            {"period": "custom", "start": yesterday.isoformat(), "end": yesterday.isoformat()},
        )
        .json()
    )
    assert data["summary"]["pickups"] == 1


def test_online_revenue_counts_only_once_confirmed(library, manager, member, book) -> None:
    today = timezone.localdate()
    first, second = list(book.copies.all())[:2]
    confirmed = make_loan(library, member, first, picked=today, due=today, status="returned")
    pending = make_loan(library, member, second, picked=today, due=today, status="returned")
    make_fine(confirmed, "6.00", FineStatus.PAID, closed=today, method=PaymentMethod.ONLINE)
    fine = make_fine(pending, "9.00", FineStatus.PENDING, method=PaymentMethod.ONLINE)
    Fine.objects.filter(pk=fine.pk).update(paid_at=at(today))
    data = client_for(manager).get(reverse("dashboard", args=[library.pk])).json()
    assert data["summary"]["fine_revenue"] == "6.00"
    assert data["summary"]["fines_outstanding"] == "9.00"
    assert sum(Decimal(v) for v in data["series"]["fines_online"]) == Decimal("6.00")
    assert sum(Decimal(v) for v in data["series"]["fines_counter"]) == 0


def test_previous_series_is_aligned_and_keeps_every_day(
    library, manager, member, book, monkeypatch
) -> None:
    """April (30 days) against March (31): 31 March is added to the last bar, not lost."""
    monkeypatch.setattr(timezone, "localdate", lambda *a: date(2026, 5, 10))
    loan = make_loan(library, member, book.copies.first(), picked=None, due=None, status="returned")
    Loan.objects.filter(pk=loan.pk).update(picked_up_at=at(date(2026, 3, 31)))
    url = reverse("dashboard", args=[library.pk])
    data = client_for(manager).get(url, {"period": "last_month"}).json()
    series = data["series"]
    assert len(series["labels"]) == len(series["pickups_previous"]) == 30
    assert series["pickups_previous"][-1] == 1
    assert data["summary"]["pickups_previous"] == sum(series["pickups_previous"])


# --- Exports ----------------------------------------------------------------------------------


def test_export_pdf(library, manager, member, history) -> None:
    url = reverse("dashboard-export", args=[library.pk])
    response = client_for(manager).get(url, {"kind": "pdf", "period": "7d"})
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert 'filename="relatorio-' in response["Content-Disposition"]
    event = AuditEvent.objects.get(action=Action.REPORT_EXPORTED)
    assert event.metadata["report"] == "dashboard"
    assert event.metadata["format"] == "pdf"
    assert event.metadata["user_ids"] == [member.pk]


def test_export_xlsx(library, manager, member, history) -> None:
    url = reverse("dashboard-export", args=[library.pk])
    response = client_for(manager).get(url, {"kind": "xlsx"})
    assert response.status_code == 200
    wb = load_workbook(BytesIO(response.content))
    assert wb.sheetnames == [
        "Resumo",
        "Retiradas",
        "Mais emprestados",
        "Multas",
        "Novos membros",
        "Atrasados",
    ]
    summary = wb["Resumo"]
    assert summary["A2"].value == "Retiradas" and summary["B2"].value == 3
    assert "Contém dados pessoais" in summary.cell(row=summary.max_row, column=1).value
    overdue = wb["Atrasados"]
    assert overdue["A2"].value == member.full_name
    assert overdue["E2"].value == "000001"  # tombo as shown in the app
    assert isinstance(overdue["F2"].value, datetime)  # a real date, not text
    assert member.cpf not in str([[c.value for c in row] for row in overdue.iter_rows()])


def test_formula_like_names_are_stored_as_text(library, manager, worker, member, history) -> None:
    """CSV/formula injection: a name like "=HYPERLINK(...)" must never run in Excel."""
    member.full_name = '=HYPERLINK("http://example.com","Clique")'
    member.save(update_fields=["full_name"])
    xlsx = client_for(manager).get(reverse("dashboard-export", args=[library.pk]), {"kind": "xlsx"})
    cell = load_workbook(BytesIO(xlsx.content))["Atrasados"]["A2"]
    assert cell.value == member.full_name and cell.data_type == "s"
    csv = client_for(worker).get(
        reverse("library-loans-export", args=[library.pk]), {"kind": "csv"}
    )
    assert "'=HYPERLINK" in csv.content.decode("utf-8")
    assert "\n=HYPERLINK" not in csv.content.decode("utf-8")


def test_pdf_survives_markup_in_the_library_name(library, manager, history) -> None:
    library.name = "Livros <b> & Cia"
    library.save(update_fields=["name"])
    url = reverse("dashboard-export", args=[library.pk])
    assert client_for(manager).get(url, {"kind": "pdf"}).status_code == 200


def test_export_follows_the_users_language(library, manager, history) -> None:
    manager.language = "en"
    manager.save(update_fields=["language"])
    url = reverse("dashboard-export", args=[library.pk])
    wb = load_workbook(BytesIO(client_for(manager).get(url, {"kind": "xlsx"}).content))
    assert wb.sheetnames[0] == "Summary"


def test_export_rejects_unknown_kind(library, manager) -> None:
    url = reverse("dashboard-export", args=[library.pk])
    assert client_for(manager).get(url, {"kind": "doc"}).status_code == 400


# --- Empréstimos page export ------------------------------------------------------------------


def test_loans_csv_respects_the_filter_and_hides_cpf(library, worker, member, history) -> None:
    url = reverse("library-loans-export", args=[library.pk])
    response = client_for(worker).get(url, {"kind": "csv", "status": "overdue"})
    assert response.status_code == 200
    text = response.content.decode("utf-8")
    assert text.startswith("﻿Membro;Carteirinha;Item;")
    lines = text.strip().splitlines()
    assert len(lines) == 2  # header + the overdue loan only
    assert "Dom Casmurro" in lines[1] and lines[1].endswith(";3")
    assert ";000001;" in lines[1]
    assert member.cpf not in text
    event = AuditEvent.objects.get(action=Action.REPORT_EXPORTED)
    assert event.metadata == {
        "report": "loans",
        "format": "csv",
        "filter": "overdue",
        "user_ids": [member.pk],
    }


def test_loans_pdf_and_search_not_logged(library, worker, member, history) -> None:
    url = reverse("library-loans-export", args=[library.pk])
    response = client_for(worker).get(url, {"kind": "pdf", "q": member.cpf[:5]})
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    event = AuditEvent.objects.get(action=Action.REPORT_EXPORTED)
    assert member.cpf[:5] not in str(event.metadata)


def test_loans_export_is_for_staff_only(library, member) -> None:
    url = reverse("library-loans-export", args=[library.pk])
    assert client_for(member).get(url, {"kind": "csv"}).status_code == 403


def test_loans_export_of_another_library_is_refused(library, member, history) -> None:
    other = make_library("Biblioteca do Bairro", cnpj="11444777000161")
    outsider = make_person(4)
    give_role(outsider, other, StaffRole.WORKER)
    url = reverse("library-loans-export", args=[library.pk])
    assert client_for(outsider).get(url, {"kind": "csv"}).status_code == 403
    own = client_for(outsider).get(
        reverse("library-loans-export", args=[other.pk]), {"kind": "csv"}
    )
    assert "Dom Casmurro" not in own.content.decode("utf-8")


def test_loans_export_shows_card_and_issue_label(library, worker, member, history) -> None:
    card = cards.ensure_card(member, library)
    url = reverse("library-loans-export", args=[library.pk])
    text = client_for(worker).get(url, {"kind": "csv"}).content.decode("utf-8")
    assert card.display_number in text
    assert "Revista Piauí · nº 312" in text and "Piauí - " not in text
