from datetime import date, time, timedelta
from unittest import mock

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import Action, AuditEvent
from apps.libraries import schedule
from apps.libraries.models import NationalHoliday, OpeningHours, StaffRole
from apps.libraries.tests.factories import give_role, make_person
from apps.loans.dates import add_days
from apps.loans.models import Loan
from apps.loans.tests.test_loans import client_for, pickup, request_book

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(library):
    person = make_person(2)
    give_role(person, library, StaffRole.MANAGER)
    return person


def schedule_url(library):
    return reverse("library-schedule", args=[library.pk])


def days_url(library):
    return reverse("special-days", args=[library.pk])


def week(**overrides):
    """Monday to Friday 8-18 unless overridden, e.g. week(saturday=("09:00", "13:00"))."""
    names = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    days = []
    for weekday, name in enumerate(names):
        opens, closes = ("08:00", "18:00") if weekday < 5 else (None, None)
        opens, closes = overrides.get(name, (opens, closes))
        days.append({"weekday": weekday, "opens": opens, "closes": closes})
    return {"days": days}


def test_computed_holidays_cover_movable_dates() -> None:
    holidays = dict(schedule.computed_holidays(2027))
    assert holidays[date(2027, 3, 26)] == "Sexta-feira Santa"  # Easter 2027: 28 March
    assert holidays[date(2027, 2, 9)] == "Carnaval"
    assert holidays[date(2027, 11, 20)].startswith("Dia Nacional de Zumbi")


def test_holidays_load_from_brasilapi_once(library) -> None:
    fetched = [(date(2030, 1, 1), "Confraternização mundial")]
    with mock.patch.object(schedule, "fetch_holidays", return_value=fetched) as fetch:
        schedule.ensure_holidays(2030)
        schedule.ensure_holidays(2030)
    assert fetch.call_count == 1
    assert NationalHoliday.objects.get(date=date(2030, 1, 1)).name == "Confraternização mundial"


def test_deadlines_follow_the_library_schedule(library) -> None:
    friday = date(2027, 1, 8)
    # Default: Monday to Friday; Saturday moves to Monday, and so does New Year's Day.
    assert add_days(friday, 1, library) == date(2027, 1, 11)
    assert add_days(date(2026, 12, 31), 1, library) == date(2027, 1, 4)
    # Open on Saturdays: Saturday is a due date.
    OpeningHours.objects.filter(library=library, weekday=5).update(opens=time(9), closes=time(13))
    assert add_days(friday, 1, library) == date(2027, 1, 9)
    # A library closure and an opening on a holiday.
    library.special_days.create(date=date(2027, 1, 9), reason="Reforma")
    assert add_days(friday, 1, library) == date(2027, 1, 11)
    library.special_days.create(
        date=date(2027, 1, 1), opens=time(9), closes=time(12), for_holiday=True
    )
    assert add_days(date(2026, 12, 31), 1, library) == date(2027, 1, 1)


def test_managers_edit_hours_members_read_them(library, worker, member, manager) -> None:
    read = client_for(member).get(schedule_url(library))
    assert read.status_code == 200
    body = read.json()
    assert body["can_edit"] is False
    assert body["weekly"][0] == {"weekday": 0, "opens": "08:00", "closes": "18:00"}
    assert body["weekly"][6] == {"weekday": 6, "opens": None, "closes": None}
    assert set(body["status"]) == {"open_now", "closes_at", "next_opening"}

    data = week(saturday=("09:00", "13:00"))
    assert client_for(worker).put(schedule_url(library), data, format="json").status_code == 403
    assert client_for(member).put(schedule_url(library), data, format="json").status_code == 403
    saved = client_for(manager).put(schedule_url(library), data, format="json")
    assert saved.status_code == 200
    assert saved.json()["weekly"][5] == {"weekday": 5, "opens": "09:00", "closes": "13:00"}
    assert saved.json()["can_edit"] is True
    assert AuditEvent.objects.filter(action=Action.HOURS_UPDATED).exists()

    bad = client_for(manager).put(
        schedule_url(library), week(monday=("18:00", "08:00")), format="json"
    )
    assert bad.status_code == 400
    closed = {"days": [{"weekday": d, "opens": None, "closes": None} for d in range(7)]}
    assert client_for(manager).put(schedule_url(library), closed, format="json").status_code == 400


def test_closing_a_day_moves_deadlines_and_emails(library, worker, member, manager, book) -> None:
    loan_id = request_book(client_for(member), library, book).json()["id"]
    pickup(client_for(worker), library, loan_id)
    loan = Loan.objects.get(pk=loan_id)
    due = loan.due_date
    impact = client_for(manager).get(
        reverse("special-day-impact", args=[library.pk]), {"date": due.isoformat()}
    )
    assert impact.json()["returns"] == 1
    assert impact.json()["pickups"] == 0
    new_due = date.fromisoformat(impact.json()["moves_to"])
    assert new_due > due

    mail.outbox.clear()
    with mock.patch("django.db.transaction.on_commit", side_effect=lambda f: f()):
        added = client_for(manager).post(
            days_url(library), {"date": due.isoformat(), "reason": "Feriado municipal"}
        )
    assert added.status_code == 201, added.data
    loan.refresh_from_db()
    assert loan.due_date == new_due
    assert len(mail.outbox) == 1
    assert new_due.strftime("%d/%m/%Y") in mail.outbox[0].body

    # Removing the closure never brings the deadline back earlier.
    removed = client_for(manager).delete(
        reverse("special-day", args=[library.pk, added.json()["id"]])
    )
    assert removed.status_code == 204
    loan.refresh_from_db()
    assert loan.due_date == new_due
    actions = set(AuditEvent.objects.values_list("action", flat=True))
    assert {Action.SPECIAL_DAY_ADDED, Action.SPECIAL_DAY_REMOVED} <= actions


def test_opening_on_a_national_holiday_with_special_hours(library, member, manager) -> None:
    today = timezone.localdate()
    schedule.ensure_holidays(today.year + 1)
    holiday = NationalHoliday.objects.filter(date__gt=today).order_by("date").first()
    data = {"date": holiday.date.isoformat(), "for_holiday": True}
    missing = client_for(manager).post(days_url(library), data, format="json")
    assert missing.status_code == 400  # needs the hours
    opened = client_for(manager).post(
        days_url(library), {**data, "opens": "09:00", "closes": "13:00"}, format="json"
    )
    assert opened.status_code == 201, opened.data
    not_holiday = client_for(manager).post(
        days_url(library),
        {"date": (holiday.date + timedelta(days=1)).isoformat(), "for_holiday": True}
        | {"opens": "09:00", "closes": "13:00"},
        format="json",
    )
    if not NationalHoliday.objects.filter(date=holiday.date + timedelta(days=1)).exists():
        assert not_holiday.status_code == 400

    entry = next(
        e
        for e in client_for(manager).get(schedule_url(library)).json()["upcoming"]
        if e["date"] == holiday.date.isoformat()
    )
    assert entry["kind"] == "national"
    assert (entry["opens"], entry["closes"]) == ("09:00", "13:00")
    assert entry["id"] == opened.json()["id"]
    assert schedule.day_hours(library, holiday.date).is_open

    # Special hours on the library's own date (e.g. Christmas Eve), and validation.
    eve = client_for(manager).post(
        days_url(library),
        {"date": (today + timedelta(days=3)).isoformat(), "opens": "08:00", "closes": "12:00"}
        | {"reason": "Véspera"},
        format="json",
    )
    assert eve.status_code == 201
    past = client_for(manager).post(
        days_url(library), {"date": (today - timedelta(days=1)).isoformat(), "reason": "x"}
    )
    assert past.status_code == 400
    no_reason = client_for(manager).post(days_url(library), {"date": today.isoformat()})
    assert no_reason.status_code == 400
    assert (
        client_for(member).post(days_url(library), {"date": today.isoformat()}).status_code == 403
    )
