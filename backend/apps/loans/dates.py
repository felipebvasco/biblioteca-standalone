"""Due dates and pickup deadlines. A date on which the library is closed (a closed weekday,
a holiday or a closure; see libraries.schedule) moves to the next day it opens."""

from datetime import date, timedelta


def add_days(start: date, days: int, library) -> date:
    from apps.libraries.schedule import next_open_day

    return next_open_day(library, start + timedelta(days=days))
