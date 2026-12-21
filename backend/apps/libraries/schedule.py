"""When a library is open: weekly hours, national holidays and the library's own special
days. Due dates and pickup deadlines that would fall on a closed day move to the next
open day (see loans.dates)."""

import logging
from dataclasses import dataclass
from datetime import date, time, timedelta

import requests
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from .models import Library, NationalHoliday, OpeningHours, SpecialDay

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5
# New libraries (and those created before opening hours existed): Monday to Friday.
DEFAULT_HOURS = (time(8), time(18))
# A deadline never moves further than this looking for an open day.
MAX_SEARCH_DAYS = 120


@dataclass(frozen=True)
class DayHours:
    """A library on one date: open with these hours, or closed (and why)."""

    date: date
    opens: time | None
    closes: time | None
    reason: str = ""  # holiday or special day name
    special: bool = False  # differs from the weekly hours

    @property
    def is_open(self) -> bool:
        return self.opens is not None


# --- National holidays ------------------------------------------------------------------------


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def computed_holidays(year: int) -> list[tuple[date, str]]:
    """National holidays computed locally, when BrasilAPI cannot be reached."""
    easter = _easter(year)
    fixed = [
        (1, 1, "Confraternização Universal"),
        (4, 21, "Tiradentes"),
        (5, 1, "Dia do Trabalho"),
        (9, 7, "Independência do Brasil"),
        (10, 12, "Nossa Senhora Aparecida"),
        (11, 2, "Finados"),
        (11, 15, "Proclamação da República"),
        (11, 20, "Dia Nacional de Zumbi e da Consciência Negra"),
        (12, 25, "Natal"),
    ]
    movable = [
        (easter - timedelta(days=47), "Carnaval"),
        (easter - timedelta(days=2), "Sexta-feira Santa"),
        (easter + timedelta(days=60), "Corpus Christi"),
    ]
    return sorted([(date(year, m, d), name) for m, d, name in fixed] + movable)


def fetch_holidays(year: int) -> list[tuple[date, str]] | None:
    """BrasilAPI's national holidays for the year, or None if it cannot be reached."""
    try:
        response = requests.get(
            f"https://brasilapi.com.br/api/feriados/v1/{year}", timeout=TIMEOUT_SECONDS
        )
        response.raise_for_status()
        return [(date.fromisoformat(h["date"]), h["name"]) for h in response.json()]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        logger.warning("BrasilAPI holidays unavailable for %s; using computed ones", year)
        return None


def ensure_holidays(year: int) -> None:
    """Load a year's national holidays once."""
    if NationalHoliday.objects.filter(date__year=year).exists():
        return
    holidays = fetch_holidays(year) or computed_holidays(year)
    for day, name in holidays:
        try:
            with transaction.atomic():
                NationalHoliday.objects.get_or_create(date=day, defaults={"name": name[:100]})
        except IntegrityError:  # loaded at the same time by another request
            pass


def holidays_between(start: date, end: date) -> dict[date, str]:
    for year in range(start.year, end.year + 1):
        ensure_holidays(year)
    return dict(
        NationalHoliday.objects.filter(date__gte=start, date__lte=end).values_list("date", "name")
    )


# --- Weekly hours -----------------------------------------------------------------------------


def weekly_hours(library: Library) -> list[OpeningHours]:
    """The 7 weekdays, created with the defaults (Monday to Friday) the first time."""
    hours = list(OpeningHours.objects.filter(library=library))
    if len(hours) < 7:
        have = {h.weekday for h in hours}
        for weekday in range(7):
            if weekday not in have:
                opens, closes = DEFAULT_HOURS if weekday < 5 else (None, None)
                OpeningHours.objects.get_or_create(
                    library=library, weekday=weekday, defaults={"opens": opens, "closes": closes}
                )
        hours = list(OpeningHours.objects.filter(library=library))
    return sorted(hours, key=lambda h: h.weekday)


# --- Calendar ---------------------------------------------------------------------------------


class Calendar:
    """A library's days over a period, read once (deadlines look at many days)."""

    def __init__(self, library: Library, start: date, end: date):
        self.weekly = {h.weekday: h for h in weekly_hours(library)}
        self.holidays = holidays_between(start, end)
        self.special = list(
            SpecialDay.objects.filter(library=library, is_active=True, date__lte=end)
            .filter(Q(end_date__gte=start) | Q(end_date__isnull=True, date__gte=start))
            .order_by("created_at")
        )

    def day(self, day: date) -> DayHours:
        # The library's own entries win; the newest one if several cover the day.
        for special in reversed(self.special):
            if special.date <= day <= special.last_day:
                return DayHours(day, special.opens, special.closes, special.reason, True)
        if day in self.holidays:
            return DayHours(day, None, None, self.holidays[day], True)
        hours = self.weekly[day.weekday()]
        return DayHours(day, hours.opens, hours.closes)


def calendar(library: Library, start: date, days: int = MAX_SEARCH_DAYS) -> Calendar:
    return Calendar(library, start, start + timedelta(days=days))


def day_hours(library: Library, day: date) -> DayHours:
    return Calendar(library, day, day).day(day)


def next_open_day(library: Library, day: date, cal: Calendar | None = None) -> date:
    """The day itself if the library opens then, else the next day it does."""
    cal = cal or calendar(library, day)
    for offset in range(MAX_SEARCH_DAYS):
        candidate = day + timedelta(days=offset)
        if cal.day(candidate).is_open:
            return candidate
    return day  # never open in the next months: keep the date rather than block lending


def status_now(library: Library) -> dict:
    """For the library page: open now, until when, or when it opens next."""
    now = timezone.localtime()
    today = now.date()
    cal = calendar(library, today, 30)
    current = cal.day(today)
    open_now = current.is_open and current.opens <= now.time() < current.closes
    next_opening = None
    if not open_now:
        for offset in range(30):
            day = cal.day(today + timedelta(days=offset))
            if day.is_open and (offset > 0 or now.time() < day.opens):
                next_opening = {"date": day.date.isoformat(), "opens": day.opens.strftime("%H:%M")}
                break
    return {
        "open_now": open_now,
        "closes_at": current.closes.strftime("%H:%M") if open_now else None,
        "next_opening": next_opening,
    }


def upcoming(library: Library, days: int) -> list[dict]:
    """National holidays and the library's own days from today on, for the settings and the
    library page. A national holiday shows whether the library opens on it."""
    today = timezone.localdate()
    end = today + timedelta(days=days)
    cal = Calendar(library, today, end)
    holiday_openings = {s.date: s for s in cal.special if s.for_holiday}
    entries = []
    for day, name in sorted(cal.holidays.items()):
        if day < today:
            continue
        hours = cal.day(day)
        opening = holiday_openings.get(day)
        entries.append(
            {
                "kind": "national",
                "id": opening.pk if opening and hours.is_open else None,
                "date": day,
                "end_date": None,
                "name": name,
                "opens": hours.opens,
                "closes": hours.closes,
                # Usual hours of that weekday, to start from when opening on it.
                "usual_opens": cal.weekly[day.weekday()].opens,
                "usual_closes": cal.weekly[day.weekday()].closes,
            }
        )
    for special in cal.special:
        if special.for_holiday:
            continue
        entries.append(
            {
                "kind": "library",
                "id": special.pk,
                "date": special.date,
                "end_date": special.end_date,
                "name": special.reason,
                "opens": special.opens,
                "closes": special.closes,
            }
        )
    return sorted(entries, key=lambda e: e["date"])
