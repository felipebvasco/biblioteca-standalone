from datetime import date, datetime, time, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.audit.log import record
from apps.audit.models import Action, AuditEvent
from apps.audit.viewer import browser
from apps.catalog import services as catalog
from apps.catalog.models import Book
from apps.fines.models import Fine, FineReason, FineStatus
from apps.libraries.models import LibraryStaff, StaffRole
from apps.libraries.tests.factories import give_role, make_library, make_member, make_person
from apps.loans.models import Loan, LoanStatus, Reservation

pytestmark = pytest.mark.django_db


def client_for(user, language: str = "pt-BR") -> APIClient:
    client = APIClient(HTTP_ACCEPT_LANGUAGE=language)
    client.force_authenticate(user)
    return client


def event(action, *, actor=None, library=None, target=None, when=None, **metadata):
    created = record(action, actor=actor, library=library, target=target, **metadata)
    if when is not None:  # audit events refuse save(): move the date with an update
        AuditEvent.objects.filter(pk=created.pk).update(created_at=when)
    return created


def local(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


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


@pytest.fixture
def loan(library, member):
    book = Book.objects.create(library=library, title="O Cortiço", age_rating="L")
    copy = catalog.add_copies(book, 1)[0]
    return Loan.objects.create(
        library=library,
        member=member,
        copy=copy,
        status=LoanStatus.ACTIVE,
        hold_until=timezone.localdate(),
        due_date=timezone.localdate() + timedelta(days=3),
    )


def results(response) -> list[dict]:
    assert response.status_code == 200, response.content
    return response.json()["results"]


# --- Access -----------------------------------------------------------------------------------


def test_only_owners_and_managers_of_the_library_open_it(library, owner, manager, worker, member):
    url = reverse("library-audit")
    assert client_for(owner).get(url).status_code == 200
    assert client_for(manager).get(url).status_code == 200
    assert client_for(worker).get(url).status_code == 403
    assert client_for(member).get(url).status_code == 403
    assert APIClient().get(url).status_code == 403
    assert client_for(worker).get(reverse("library-audit-options")).status_code == 403


# --- What the library sees --------------------------------------------------------------------


def test_managers_see_library_events_but_not_account_or_administration(
    library, manager, member, loan
):
    event(Action.LOAN_RETURNED, actor=manager, library=library, target=loan, condition="damaged")
    event(Action.LOGIN, actor=member)  # a person's own account: owners only
    event(Action.DATA_EXPORTED, actor=member, target=member, format="json")
    event(Action.LIBRARY_UPDATED, actor=manager, library=library, target=library)

    first = results(client_for(manager).get(reverse("library-audit")))
    assert [row["action"] for row in first] == [Action.LOAN_RETURNED]
    # Asking for a hidden category or action directly changes nothing.
    for params in ({"category": "account"}, {"action": "auth.login"}):
        rows = results(client_for(manager).get(reverse("library-audit"), params))
        assert Action.LOGIN not in [row["action"] for row in rows]
    rows = first
    row = rows[0]
    assert row["action_label"] == "Empréstimo devolvido"
    assert row["actor"] == {"id": manager.pk, "name": "Diego Gerente", "role": "manager"}
    assert row["target"] == "O Cortiço · tombo 000001 · Carla Membro"
    assert row["summary"] == "Danificado"
    assert row["category"] == "loans"


def test_readable_details(library, owner, manager, member, loan):
    fine = Fine.objects.create(
        library=library,
        member=member,
        loan=loan,
        reason=FineReason.LOST,
        amount="50.00",
        status=FineStatus.OPEN,
    )
    event(
        Action.FINE_CHARGED,
        actor=manager,
        library=library,
        target=fine,
        amount="50.00",
        reason="lost",
    )
    event(
        Action.PERSONAL_DATA_VIEWED,
        actor=manager,
        library=library,
        view="dashboard.overdue",
        user_ids=[member.pk],
    )
    event(
        Action.CARD_REGENERATED,
        actor=manager,
        library=library,
        target=member,
        old_number="45108679",
        new_number="69836514",
    )
    event(
        Action.STAFF_UPDATED,
        actor=owner,
        library=library,
        changes={"is_active": [True, False]},
    )
    event(
        Action.SPECIAL_DAY_ADDED,
        actor=owner,
        library=library,
        date="2026-12-25",
        end_date=None,
        opens="08:00",
        closes="18:00",
        reason="",
        for_holiday=True,
        deadlines_moved=1,
    )
    rows = {row["action"]: row for row in results(client_for(owner).get(reverse("library-audit")))}

    charged = rows[Action.FINE_CHARGED]
    assert charged["target"] == "Carla Membro · R$ 50,00"
    assert charged["summary"] == "R$ 50,00 · Item perdido"

    viewed = rows[Action.PERSONAL_DATA_VIEWED]
    assert viewed["summary"] == "Painel: atrasados agora · 1 pessoa"
    assert {"label": "Membros", "value": "Carla Membro"} in viewed["details"]

    card = rows[Action.CARD_REGENERATED]
    assert {"label": "Número da carteirinha", "value": "4510 8679 → 6983 6514"} in card["details"]

    assert rows[Action.STAFF_UPDATED]["summary"] == "ativo: sim → não"
    assert rows[Action.SPECIAL_DAY_ADDED]["summary"] == (
        "25/12/2026 · feriado, fechada · Prazos movidos: 1"
    )
    assert rows[Action.FINE_CHARGED]["actor"]["role"] == "manager"
    assert rows[Action.STAFF_UPDATED]["actor"]["role"] == "owner"


def test_labels_follow_the_language(library, manager, loan):
    event(Action.LOAN_RETURNED, actor=manager, library=library, target=loan, condition="good")
    rows = results(client_for(manager, "en").get(reverse("library-audit")))
    assert rows[0]["action_label"] == "Loan returned"
    assert rows[0]["summary"] == "Good"
    assert rows[0]["target"] == "O Cortiço · reg. no. 000001 · Carla Membro"


def test_filters(library, owner, manager, member, loan):
    today = timezone.localdate()
    event(Action.LOAN_REQUESTED, actor=member, library=library, target=loan, when=local(today))
    event(Action.FINE_WAIVED, actor=manager, library=library, when=local(today), amount="5.00")
    event(Action.BOOK_UPDATED, actor=owner, library=library, when=local(today - timedelta(days=10)))
    url = reverse("library-audit")
    client = client_for(owner)

    def actions(**params) -> list[str]:
        rows = results(client.get(url, params))
        return [row["action"] for row in rows if row["action"] != Action.AUDIT_VIEWED]

    assert actions(category="fines") == [Action.FINE_WAIVED]
    assert actions(action=Action.LOAN_REQUESTED) == [Action.LOAN_REQUESTED]
    assert actions(person="diego") == [Action.FINE_WAIVED]
    # Same time: newest id first.
    assert actions(start=str(today - timedelta(days=3))) == [
        Action.FINE_WAIVED,
        Action.LOAN_REQUESTED,
    ]
    assert actions(end=str(today - timedelta(days=5))) == [Action.BOOK_UPDATED]

    bad = client.get(url, {"start": str(today), "end": str(today - timedelta(days=1))})
    assert bad.status_code == 400
    assert bad.json()["detail"] == "A data de início deve ser igual ou anterior à data de fim."
    assert client.get(url, {"start": "15/12/2026"}).status_code == 400


def test_days_follow_sao_paulo_time(library, owner, member):
    day = date(2026, 12, 10)
    # 23:30 in São Paulo is already the next day in UTC: it still belongs to the 10th.
    event(Action.MEMBER_JOINED, actor=member, library=library, when=local(day, 23, 30))
    url = reverse("library-audit")
    on_the_day = results(client_for(owner).get(url, {"start": "2026-12-10", "end": "2026-12-10"}))
    assert len(on_the_day) == 1
    assert on_the_day[0]["created_at"].startswith("2026-12-10T23:30")
    next_day = results(client_for(owner).get(url, {"start": "2026-12-11", "end": "2026-12-11"}))
    assert next_day == []


def test_filter_options_list_categories_with_their_actions(library, owner):
    response = client_for(owner).get(reverse("library-audit-options"))
    categories = {c["value"]: c for c in response.json()["categories"]}
    assert categories["fines"]["label"] == "Multas"
    assert {"value": "fines.waived", "label": "Multa perdoada"} in categories["fines"]["actions"]
    assert categories["account"]["label"] == "Contas e segurança"
    assert {"value": "auth.login", "label": "Login"} in categories["account"]["actions"]


def test_owners_see_account_security_and_administration_events(library, owner, member):
    event(Action.LOGIN_FAILED, attempted_cpf="52998224725")
    event(Action.DATA_EXPORTED, actor=member, target=member, format="json")
    event(Action.LIBRARY_UPDATED, actor=owner, library=library, target=library)
    rows = results(client_for(owner).get(reverse("library-audit"), {"category": "account"}))
    assert [r["action"] for r in rows] == [Action.DATA_EXPORTED, Action.LOGIN_FAILED]
    assert rows[1]["summary"] == "CPF digitado: 529.982.247-25"
    admin_rows = results(
        client_for(owner).get(reverse("library-audit"), {"category": "administration"})
    )
    assert [r["action"] for r in admin_rows] == [Action.LIBRARY_UPDATED]


def test_managers_options_leave_out_owner_only_categories(library, manager):
    response = client_for(manager).get(reverse("library-audit-options"))
    keys = [c["value"] for c in response.json()["categories"]]
    assert "account" not in keys and "administration" not in keys
    assert "loans" in keys


def test_opening_the_log_is_recorded_once_per_window(library, owner):
    url = reverse("library-audit")
    client = client_for(owner)
    client.get(url, {"category": "fines", "person": "Maria"})
    client.get(url, {"category": "fines", "person": "Maria", "page": 2})  # same filters
    views = AuditEvent.objects.filter(action=Action.AUDIT_VIEWED)
    assert views.count() == 1
    view = views.get()
    assert view.actor == owner and view.library == library
    assert view.metadata == {"filters": {"category": "fines", "person": "Maria"}}

    # Searching someone else is a new look at the log, even right away.
    client.get(url, {"category": "fines", "person": "Carla"})
    assert views.count() == 2
    views.update(created_at=timezone.now() - timedelta(minutes=11))
    client.get(url, {"category": "fines", "person": "Maria"})
    assert AuditEvent.objects.filter(action=Action.AUDIT_VIEWED).count() == 3
    # ...and it shows up in the log itself, readable.
    rows = results(client.get(url, {"category": "management"}))
    assert rows[-1]["summary"] == "Filtros: Categoria: Multas, Pessoa: Maria"
    assert rows[-1]["action_label"] == "Log de auditoria consultado"


def test_query_count_does_not_grow_with_rows(library, owner, manager, member, loan):
    url = reverse("library-audit")

    def add_batch() -> None:
        event(Action.LOAN_RETURNED, actor=manager, library=library, target=loan, condition="good")
        event(Action.PERSONAL_DATA_VIEWED, actor=manager, library=library, user_ids=[member.pk])
        event(Action.MEMBER_JOINED, actor=member, library=library)
        event(Action.FINE_WAIVED, actor=owner, library=library, amount="1.00")

    add_batch()
    client = client_for(owner)
    client.get(url)  # the view record is written on the first call
    with CaptureQueriesContext(connection) as few:
        client.get(url)
    for _ in range(10):
        add_batch()
    with CaptureQueriesContext(connection) as many:
        client.get(url)
    assert len(many) == len(few)


def test_missing_records_have_no_label(library, owner):
    event(Action.BOOK_UPDATED, actor=owner, library=library, fields=["title"])
    AuditEvent.objects.filter(action=Action.BOOK_UPDATED).update(
        target_type="catalog.book", target_id="999999"
    )
    row = results(client_for(owner).get(reverse("library-audit")))[0]
    assert row["target"] == ""
    assert row["summary"] == "Campos: título"


# --- Platform view ----------------------------------------------------------------------------


# --- Personal-data reads now logged on Empréstimos, Multas and Filas ---------------------------


def viewed(view: str) -> AuditEvent:
    return AuditEvent.objects.get(action=Action.PERSONAL_DATA_VIEWED, metadata__view=view)


def test_loans_page_records_who_was_listed(library, worker, member, loan):
    client_for(worker).get(reverse("library-loans"))
    assert viewed("loans").metadata["user_ids"] == [member.pk]


def test_empty_loans_page_records_nothing(library, worker):
    client_for(worker).get(reverse("library-loans"))
    assert not AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()


def test_every_fines_list_records_who_was_listed(library, worker, member, loan):
    fine = Fine.objects.create(
        library=library,
        member=member,
        loan=loan,
        reason=FineReason.LATE,
        amount="3.00",
        status=FineStatus.OPEN,
    )
    client_for(worker).get(reverse("library-fines"), {"status": "open"})
    logged = viewed("fines.open")
    assert logged.metadata["user_ids"] == [member.pk]
    assert logged.metadata["fines"] == [fine.pk]


def test_waiting_line_of_an_item_records_who_was_listed(library, worker, member, loan):
    Reservation.objects.create(member=member, library=library, book=loan.copy.book)
    client_for(worker).get(reverse("book-queue", args=[loan.copy.book.pk]))
    assert viewed("queue").metadata["user_ids"] == [member.pk]


def test_browser_names():
    firefox = "Mozilla/5.0 (X11; Linux x86_64; rv:146.0) Gecko/20100101 Firefox/146.0"
    edge = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0 Safari/537.36 Edg/131.0"
    )
    iphone = (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
    )
    assert browser(firefox) == "Firefox · Linux"
    assert browser(edge) == "Edge · Windows"
    assert browser(iphone) == "Safari · iOS"
    assert browser("") == ""


# --- Review follow-ups ------------------------------------------------------------------------


def test_more_readable_details(library, owner, member):
    event(
        Action.HOURS_UPDATED,
        actor=owner,
        library=library,
        target=library,
        days=[[0, "08:00", "18:00"], [6, None, None]],
        deadlines_moved=0,
    )
    event(
        Action.LOAN_PROFILE_UPDATED,
        actor=owner,
        library=library,
        requests_cancelled=2,
        lines_cancelled=1,
    )
    event(Action.LOAN_PROFILE_DELETED, actor=owner, library=library, books=3, magazines=0)
    event(
        Action.MEMBER_BLOCKED,
        actor=owner,
        library=library,
        member=member.pk,
        reason="Danos",
        ends_on=None,
    )
    rows = {row["action"]: row for row in results(client_for(owner).get(reverse("library-audit")))}
    hours = rows[Action.HOURS_UPDATED]
    assert {
        "label": "Horário de funcionamento",
        "value": "Segunda-feira 08:00–18:00, Domingo fechada",
    } in hours["details"]
    assert hours["summary"].startswith("2 dias alterados")
    assert rows[Action.LOAN_PROFILE_UPDATED]["summary"] == (
        "Pedidos cancelados: 2 · Lugares em filas cancelados: 1"
    )
    assert rows[Action.LOAN_PROFILE_DELETED]["summary"] == (
        "Livros de volta à regra geral: 3 · Revistas de volta à regra geral: 0"
    )
    assert rows[Action.MEMBER_BLOCKED]["summary"] == (
        "Carla Membro · Motivo: Danos · Bloqueado até: até ser desbloqueado"
    )
    for row in rows.values():  # never raw Python
        assert "[" not in row["summary"] and "{" not in row["summary"], row


def test_every_recorded_key_is_shown_readably() -> None:
    """Each metadata key passed to record() anywhere is named by the viewer, or is a field of
    the model the action is about, so a new key cannot show up raw in the log."""
    import ast
    from pathlib import Path

    from apps.audit import viewer

    root = Path(viewer.__file__).resolve().parents[1]
    missing = []
    for path in root.rglob("*.py"):
        if "tests" in path.parts or "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", None) == "record"):
                continue
            if not node.args or not isinstance(node.args[0], ast.Attribute):
                continue
            action = Action[node.args[0].attr].value
            model = viewer._model_for(action)
            for keyword in node.keywords:
                key = keyword.arg
                if key in (None, "request", "actor", "library", "target"):
                    continue
                if key in viewer.HANDLED_KEYS or key in viewer.UNSHOWN_KEYS:
                    continue
                if model is not None and any(f.name == key for f in model._meta.get_fields()):
                    continue
                missing.append(f"{path.name}: {action} {key}")
    assert missing == []


def test_rows_of_removed_or_automatic_actors(library, owner, member):
    event(Action.MEMBER_JOINED, actor=None, library=library)
    assert results(client_for(owner).get(reverse("library-audit")))[0]["actor"] is None


def test_former_staff_get_no_role(library, owner):
    former = make_person(5, full_name="Ex Gerente")
    LibraryStaff.objects.create(
        user=former, library=library, role=StaffRole.MANAGER, is_active=False
    )
    event(Action.BOOK_UPDATED, actor=former, library=library, fields=["title"])
    rows = results(client_for(owner).get(reverse("library-audit")))
    assert next(r for r in rows if r["action"] == Action.BOOK_UPDATED)["actor"]["role"] == ""


def test_retention_period_bounds_the_log(library, owner, member):
    today = timezone.localdate()
    event(
        Action.MEMBER_JOINED, actor=member, library=library, when=local(today - timedelta(days=400))
    )
    event(
        Action.MEMBER_BLOCKED, actor=member, library=library, when=local(today - timedelta(days=30))
    )
    url = reverse("library-audit")
    rows = results(client_for(owner).get(url, {"start": str(today - timedelta(days=1000))}))
    assert [r["action"] for r in rows if r["action"] != Action.AUDIT_VIEWED] == [
        Action.MEMBER_BLOCKED
    ]


def test_filter_menu_for_managers_leaves_out_account_actions(library, manager):
    response = client_for(manager).get(reverse("library-audit-options"))
    offered = {a["value"] for c in response.json()["categories"] for a in c["actions"]}
    assert "privacy.personal_data_viewed" in offered
    assert "accounts.photo_removed" in offered  # staff remove card photos in the library
    account_only = ("privacy.email_changed", "privacy.data_exported", "accounts.photo_added")
    for action in account_only:
        assert action not in offered
    english = client_for(manager, "en").get(reverse("library-audit-options"))
    assert english.json()["categories"][0]["label"] == "Loans and waiting lines"


@pytest.mark.parametrize("status", ["pending", "open", "weeks4", "weeks8", "closed"])
def test_each_fines_list_is_recorded(library, worker, member, loan, status):
    old = timezone.now() - timedelta(weeks=9)
    fine_status = {
        "pending": FineStatus.PENDING,
        "closed": FineStatus.PAID,
    }.get(status, FineStatus.OPEN)
    fine = Fine.objects.create(
        library=library,
        member=member,
        loan=loan,
        reason=FineReason.LATE,
        amount="3.00",
        status=fine_status,
        closed_at=timezone.now() if status == "closed" else None,
    )
    Fine.objects.filter(pk=fine.pk).update(created_at=old)
    client_for(worker).get(reverse("library-fines"), {"status": status})
    assert viewed(f"fines.{status}").metadata["user_ids"] == [member.pk]


def test_waiting_line_of_an_issue_names_the_item(library, worker, member):
    from apps.catalog.models import Issue, Magazine

    magazine = Magazine.objects.create(library=library, title="Piauí", age_rating="L")
    issue = Issue.objects.create(magazine=magazine, number="312", year=2026)
    Reservation.objects.create(member=member, library=library, issue=issue)
    client_for(worker).get(reverse("issue-queue", args=[issue.pk]))
    logged = viewed("queue")
    assert logged.target_type == "catalog.issue" and logged.target_id == str(issue.pk)


def test_empty_waiting_line_records_nothing(library, worker, loan):
    client_for(worker).get(reverse("book-queue", args=[loan.copy.book.pk]))
    assert not AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).exists()


def test_the_same_data_view_within_a_minute_is_recorded_once(library, worker, member, loan):
    url = reverse("library-loans")
    client = client_for(worker)
    client.get(url)
    client.get(url)  # reloaded, or the tab came back into focus
    assert AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).count() == 1
    client.get(url, {"status": "overdue"})  # another list: no rows here, nothing recorded
    AuditEvent.objects.update(created_at=timezone.now() - timedelta(minutes=2))
    client.get(url)
    assert AuditEvent.objects.filter(action=Action.PERSONAL_DATA_VIEWED).count() == 2


def test_only_applied_filters_are_stored_in_the_view_record(library, owner):
    url = reverse("library-audit")
    client_for(owner).get(url, {"category": "nonsense", "action": "x" * 500, "person": "Ana"})
    view = AuditEvent.objects.get(action=Action.AUDIT_VIEWED)
    assert view.metadata == {"filters": {"person": "Ana"}}
