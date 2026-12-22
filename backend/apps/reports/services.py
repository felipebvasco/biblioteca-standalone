"""The numbers behind the dashboard and its exports, for one library and one period.

Every figure comes from data the app already keeps; nothing here writes to the database.
"""

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import ADULT_AGE, age_on
from apps.catalog.models import Issue
from apps.fines.models import Fine, FineStatus, PaymentMethod
from apps.fines.services import late_fee, money
from apps.libraries.models import Library, LibraryCard, LibraryMember
from apps.loans.models import Loan, LoanStatus
from apps.loans.serializers import LOAN_RELATED
from apps.loans.services import settings_for

from .periods import Period

TOP_LIMIT = 10
COUNTER_METHODS = (PaymentMethod.CASH, PaymentMethod.PIX, PaymentMethod.CARD)


def local_days(field: str, start: date, end: date) -> dict:
    """`field` within these São Paulo days, as a plain range on the column (an index can
    serve it, unlike field__date, which converts every row)."""
    tz = timezone.get_current_timezone()
    first = datetime.combine(start, time.min, tzinfo=tz)
    after = datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz)
    return {f"{field}__gte": first, f"{field}__lt": after}


# --- Buckets for the charts ------------------------------------------------------------------


def bucket_starts(start: date, end: date, bucket: str) -> list[date]:
    """First day of each chart bucket: every day, every 7 days from the start, or each month."""
    starts = []
    day = start
    while day <= end:
        starts.append(day)
        if bucket == "day":
            day += timedelta(days=1)
        elif bucket == "week":
            day += timedelta(days=7)
        else:
            day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
    return starts


def _bucket_of(day: date, start: date, bucket: str) -> int:
    """Bucket position of `day`, counted from the period's first day. The previous period is
    counted from its own first day, so both line up bucket by bucket on the chart."""
    if bucket == "day":
        return (day - start).days
    if bucket == "week":
        return (day - start).days // 7
    return (day.year - start.year) * 12 + day.month - start.month


def _series(counts: dict[date, int | Decimal], start: date, bucket: str, size: int, zero) -> list:
    """Values per bucket, always `size` long. Days past the last bucket (a previous month
    with 31 days against one with 30) are added to the last one, so nothing is dropped."""
    values = [zero for _ in range(size)]
    for day, value in counts.items():
        values[min(max(_bucket_of(day, start, bucket), 0), size - 1)] += value
    return values


# --- Queries ----------------------------------------------------------------------------------


def _pickups_per_day(library: Library, start: date, end: date) -> dict[date, int]:
    rows = (
        Loan.objects.filter(library=library, **local_days("picked_up_at", start, end))
        .annotate(day=TruncDate("picked_up_at"))
        .values("day")
        .annotate(n=Count("id"))
    )
    return {row["day"]: row["n"] for row in rows}


def _paid_fines(library: Library, start: date, end: date):
    # Revenue counts when the money is confirmed: at the counter, or when staff confirm
    # a (simulated) online payment. Both set closed_at.
    return Fine.objects.filter(
        library=library, status=FineStatus.PAID, **local_days("closed_at", start, end)
    )


def _revenue_per_day(library: Library, start: date, end: date, methods) -> dict[date, Decimal]:
    rows = (
        _paid_fines(library, start, end)
        .filter(payment_method__in=methods)
        .annotate(day=TruncDate("closed_at"))
        .values("day")
        .annotate(total=Sum("amount"))
    )
    return {row["day"]: row["total"] for row in rows}


def _total(queryset) -> Decimal:
    return money(queryset.aggregate(total=Sum("amount"))["total"] or 0)


def _joins(library: Library, start: date, end: date) -> list[tuple[date, bool]]:
    """(local join day, was a minor that day) for each membership started in the period."""
    rows = LibraryMember.objects.filter(
        library=library, **local_days("joined_at", start, end)
    ).values_list("joined_at", "user__birth_date")
    joins = []
    for joined_at, birth_date in rows:
        day = timezone.localdate(joined_at)
        minor = birth_date is not None and age_on(birth_date, day) < ADULT_AGE
        joins.append((day, minor))
    return joins


def _top_items(library: Library, start: date, end: date) -> dict[str, list[dict]]:
    picked = Loan.objects.filter(library=library, **local_days("picked_up_at", start, end))
    books = [
        {
            "kind": "book",
            "id": row["copy__book_id"],
            "title": row["copy__book__title"],
            "loans": row["n"],
        }
        for row in picked.filter(copy__book__isnull=False)
        .values("copy__book_id", "copy__book__title")
        .annotate(n=Count("id"))
        .order_by("-n", "copy__book__title")[:TOP_LIMIT]
    ]
    issue_rows = list(
        picked.filter(copy__issue__isnull=False)
        .values("copy__issue_id", "copy__issue__magazine__title")
        .annotate(n=Count("id"))
        .order_by("-n", "copy__issue__magazine__title")[:TOP_LIMIT]
    )
    labels = Issue.objects.in_bulk([row["copy__issue_id"] for row in issue_rows])
    issues = [
        {
            "kind": "issue",
            "id": row["copy__issue_id"],
            "title": row["copy__issue__magazine__title"],
            "issue": labels[row["copy__issue_id"]].label,
            "loans": row["n"],
        }
        for row in issue_rows
    ]
    combined = sorted(books + issues, key=lambda item: (-item["loans"], item["title"]))
    return {"all": combined[:TOP_LIMIT], "books": books, "magazines": issues}


def overdue_queryset(library: Library):
    """Loans late right now, the longest overdue first."""
    return (
        Loan.objects.select_related(*LOAN_RELATED)
        .filter(library=library, status=LoanStatus.ACTIVE, due_date__lt=timezone.localdate())
        .order_by("due_date", "member__full_name", "id")
    )


def overdue_loans(library: Library, loans=None) -> list[dict]:
    """Items late right now (all of them, or the given page of overdue_queryset): member
    name and card number only, never CPF or contact."""
    today = timezone.localdate()
    general = settings_for(library)  # read once, not once per loan
    loans = list(overdue_queryset(library) if loans is None else loans)
    cards = dict(
        LibraryCard.objects.filter(
            library=library,
            revoked_at__isnull=True,
            user_id__in={loan.member_id for loan in loans},
        ).values_list("user_id", "number")
    )
    rows = []
    for loan in loans:
        days, fee = late_fee(loan, today, general)
        copy = loan.copy
        if copy.book_id:
            title, issue = copy.book.title, ""
        else:
            title, issue = copy.issue.magazine.title, copy.issue.label
        number = cards.get(loan.member_id, "")
        rows.append(
            {
                "loan_id": loan.pk,
                "member_id": loan.member_id,
                "member_name": loan.member.full_name,
                "card_number": f"{number[:4]} {number[4:]}" if number else "",
                "title": title,
                "issue": issue,
                "registration_number": copy.registration_number,
                "due_date": loan.due_date.isoformat(),
                "days_late": days,
                "fine_so_far": str(fee),
            }
        )
    return rows


# --- The report -------------------------------------------------------------------------------


def _change(current, previous) -> float | None:
    """Relative change in percent, or None when there is nothing to compare with."""
    if not previous:
        return None
    return round((float(current) - float(previous)) / float(previous) * 100, 1)


def build_report(library: Library, period: Period, *, with_overdue: bool = False) -> dict:
    """The dashboard's numbers. Member names (the overdue list) only `with_overdue`: the
    screen loads them separately, so the numbers never carry personal data."""
    today = timezone.localdate()
    bucket = period.bucket
    size = len(bucket_starts(period.start, period.end, bucket))

    def series(counts, start: date, zero=0) -> list:
        return _series(counts, start, bucket, size, zero)

    pickups_now = _pickups_per_day(library, period.start, period.end)
    pickups_prev = _pickups_per_day(library, period.prev_start, period.prev_end)
    pickups = sum(pickups_now.values())
    pickups_before = sum(pickups_prev.values())

    revenue = _total(_paid_fines(library, period.start, period.end))
    revenue_before = _total(_paid_fines(library, period.prev_start, period.prev_end))
    by_method = {
        row["payment_method"]: str(money(row["total"]))
        for row in _paid_fines(library, period.start, period.end)
        .values("payment_method")
        .annotate(total=Sum("amount"))
    }
    outstanding = _total(
        Fine.objects.filter(library=library, status__in=(FineStatus.OPEN, FineStatus.PENDING))
    )
    waived = _total(
        Fine.objects.filter(
            library=library,
            status=FineStatus.WAIVED,
            **local_days("closed_at", period.start, period.end),
        )
    )

    joins = _joins(library, period.start, period.end)
    joins_before = LibraryMember.objects.filter(
        library=library, **local_days("joined_at", period.prev_start, period.prev_end)
    ).count()
    adults = Counter(day for day, minor in joins if not minor)
    minors = Counter(day for day, minor in joins if minor)

    open_loans = Loan.objects.filter(library=library, status=LoanStatus.ACTIVE)
    loan_counts = open_loans.aggregate(
        active=Count("id"), overdue=Count("id", filter=Q(due_date__lt=today))
    )

    zero = Decimal("0.00")
    counter = _revenue_per_day(library, period.start, period.end, COUNTER_METHODS)
    online = _revenue_per_day(library, period.start, period.end, (PaymentMethod.ONLINE,))
    report = {
        "period": {
            "key": period.key,
            "start": period.start.isoformat(),
            "end": period.end.isoformat(),
            "previous_start": period.prev_start.isoformat(),
            "previous_end": period.prev_end.isoformat(),
            "bucket": bucket,
        },
        "generated_at": timezone.localtime().isoformat(),
        "summary": {
            "active_loans": loan_counts["active"],
            "overdue_loans": loan_counts["overdue"],
            "pickups": pickups,
            "pickups_previous": pickups_before,
            "pickups_change": _change(pickups, pickups_before),
            "fine_revenue": str(revenue),
            "fine_revenue_previous": str(revenue_before),
            "fine_revenue_change": _change(revenue, revenue_before),
            "fines_outstanding": str(outstanding),
            "fines_waived": str(waived),
            "new_members": len(joins),
            "new_members_previous": joins_before,
            "new_members_change": _change(len(joins), joins_before),
        },
        "fine_revenue_by_method": by_method,
        "series": {
            "labels": [day.isoformat() for day in bucket_starts(period.start, period.end, bucket)],
            "pickups": series(pickups_now, period.start),
            # Lined up by position from the previous period's own first day.
            "pickups_previous": series(pickups_prev, period.prev_start),
            "fines_counter": [str(v) for v in series(counter, period.start, zero)],
            "fines_online": [str(v) for v in series(online, period.start, zero)],
            "new_adults": series(adults, period.start),
            "new_minors": series(minors, period.start),
        },
        "top_items": _top_items(library, period.start, period.end),
    }
    if with_overdue:
        report["overdue"] = overdue_loans(library)
    return report
