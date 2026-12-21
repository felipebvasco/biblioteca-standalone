"""The period a report covers, and the one it is compared with."""

from dataclasses import dataclass
from datetime import date, timedelta

from django.utils import timezone
from django.utils.translation import gettext as _

PRESETS = ("7d", "30d", "month", "last_month", "year", "custom")
MAX_DAYS = 731  # two years: enough for a yearly comparison, light enough to compute


class PeriodError(ValueError):
    pass


@dataclass(frozen=True)
class Period:
    key: str
    start: date
    end: date  # inclusive
    prev_start: date
    prev_end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    @property
    def bucket(self) -> str:
        """Chart granularity: daily up to a month, weekly up to a quarter, then monthly."""
        if self.days <= 31:
            return "day"
        if self.days <= 92:
            return "week"
        return "month"


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _shift_years(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year + years)
    except ValueError:  # 29 February
        return day.replace(year=day.year + years, day=28)


def _preceding(start: date, end: date) -> tuple[date, date]:
    """The span of the same length right before."""
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def resolve(key: str | None, start: str | None = None, end: str | None = None) -> Period:
    """Build a period from the query string. Dates are local (America/Sao_Paulo)."""
    today = timezone.localdate()
    key = key or "30d"
    if key not in PRESETS:
        raise PeriodError(_("Unknown period."))
    if key == "7d":
        s, e = today - timedelta(days=6), today
        ps, pe = _preceding(s, e)
    elif key == "30d":
        s, e = today - timedelta(days=29), today
        ps, pe = _preceding(s, e)
    elif key == "month":
        # Month to date, compared with the same days of the month before.
        s, e = _month_start(today), today
        ps = _month_start(s - timedelta(days=1))
        pe = min(ps + (e - s), s - timedelta(days=1))
    elif key == "last_month":
        e = _month_start(today) - timedelta(days=1)
        s = _month_start(e)
        pe = s - timedelta(days=1)
        ps = _month_start(pe)
    elif key == "year":
        s, e = today.replace(month=1, day=1), today
        ps, pe = _shift_years(s, -1), _shift_years(e, -1)
    else:
        try:
            s, e = date.fromisoformat(start or ""), date.fromisoformat(end or "")
        except ValueError as exc:
            raise PeriodError(_("Choose a start and an end date.")) from exc
        if s > e:
            raise PeriodError(_("The start date must be before the end date."))
        if e > today:
            raise PeriodError(_("The end date cannot be in the future."))
        if (e - s).days + 1 > MAX_DAYS:
            raise PeriodError(_("Choose a period of at most two years."))
        ps, pe = _preceding(s, e)
    return Period(key=key, start=s, end=e, prev_start=ps, prev_end=pe)
