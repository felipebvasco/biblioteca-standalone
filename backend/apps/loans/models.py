from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class LoanSettings(models.Model):
    """A library's loan rules. Owners and managers change them on the settings page."""

    library = models.OneToOneField(
        "libraries.Library", on_delete=models.CASCADE, related_name="loan_settings"
    )
    loan_days = models.PositiveSmallIntegerField(
        _("loan length (days)"), default=7, validators=[MinValueValidator(1), MaxValueValidator(90)]
    )
    renewals_allowed = models.PositiveSmallIntegerField(
        _("renewals allowed"), default=1, validators=[MaxValueValidator(10)]
    )
    max_active = models.PositiveSmallIntegerField(
        _("items per member"), default=5, validators=[MinValueValidator(1), MaxValueValidator(50)]
    )
    pickup_days = models.PositiveSmallIntegerField(
        _("days to pick up a request"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(7)],
    )
    default_replacement_value = models.DecimalField(
        _("default replacement value"),
        max_digits=9,
        decimal_places=2,
        default=50,
        validators=[MinValueValidator(1), MaxValueValidator(10000)],
    )
    max_reservations = models.PositiveSmallIntegerField(
        _("reservations per member"), default=3, validators=[MaxValueValidator(10)]
    )
    fine_days = models.PositiveSmallIntegerField(
        _("days late until the fine reaches the replacement value"),
        default=30,
        validators=[MinValueValidator(5), MaxValueValidator(120)],
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("loan settings")
        verbose_name_plural = _("loan settings")

    def __str__(self) -> str:
        return str(self.library)


class LoanRuleProfile(models.Model):
    """A named set of loan rules for some books or magazine titles (e.g. "Lançamento",
    "Obra rara"). Empty fields follow the library's general rule (LoanSettings)."""

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.CASCADE, related_name="loan_profiles"
    )
    name = models.CharField(_("name"), max_length=60)
    local_only = models.BooleanField(
        _("reading at the library only"),
        default=False,
        help_text=_("Not lent: the item can only be read at the library."),
    )
    loan_days = models.PositiveSmallIntegerField(
        _("loan length (days)"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(90)],
    )
    renewals_allowed = models.PositiveSmallIntegerField(
        _("renewals allowed"), null=True, blank=True, validators=[MaxValueValidator(10)]
    )
    fine_days = models.PositiveSmallIntegerField(
        _("days late until the fine reaches the replacement value"),
        null=True,
        blank=True,
        validators=[MinValueValidator(5), MaxValueValidator(120)],
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("loan rule profile")
        verbose_name_plural = _("loan rule profiles")
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "name"],
                condition=models.Q(is_active=True),
                name="loans_profile_name_per_library",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class LoanStatus(models.TextChoices):
    REQUESTED = "requested", _("Waiting for pickup")
    ACTIVE = "active", _("On loan")
    RETURNED = "returned", _("Returned")
    CANCELLED = "cancelled", _("Cancelled")
    EXPIRED = "expired", _("Not picked up")
    LOST = "lost", _("Lost")


def open_loan_q(prefix: str = "") -> models.Q:
    """Loans that hold a copy: on loan, or requested and still within the pickup window.

    A request past its window frees the copy at once, even before the daily command
    marks it as expired.
    """
    today = timezone.localdate()
    return models.Q(**{f"{prefix}status": LoanStatus.ACTIVE}) | models.Q(
        **{f"{prefix}status": LoanStatus.REQUESTED, f"{prefix}hold_until__gte": today}
    )


class Loan(models.Model):
    """A copy lent to a member: requested in the app, picked up at the counter, returned."""

    library = models.ForeignKey("libraries.Library", on_delete=models.PROTECT, related_name="loans")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="loans"
    )
    copy = models.ForeignKey("catalog.Copy", on_delete=models.PROTECT, related_name="loans")
    status = models.CharField(
        _("status"), max_length=10, choices=LoanStatus.choices, default=LoanStatus.REQUESTED
    )
    requested_at = models.DateTimeField(_("requested at"), auto_now_add=True)
    hold_until = models.DateField(_("pick up by"))
    picked_up_at = models.DateTimeField(_("picked up at"), null=True, blank=True)
    picked_up_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)
    renewals = models.PositiveSmallIntegerField(_("renewals"), default=0)
    returned_at = models.DateTimeField(_("returned at"), null=True, blank=True)
    returned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    closed_at = models.DateTimeField(_("cancelled or expired at"), null=True, blank=True)
    # The rules in force at pickup: later changes apply only to new loans. Empty on loans
    # from before rule profiles existed, which follow the library's current rule.
    rule_loan_days = models.PositiveSmallIntegerField(null=True, blank=True)
    rule_renewals = models.PositiveSmallIntegerField(null=True, blank=True)
    rule_fine_days = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = _("loan")
        verbose_name_plural = _("loans")
        ordering = ["-requested_at"]
        indexes = [
            models.Index(fields=["library", "status"]),
            # Reports by period and "who borrowed since..." (members page).
            models.Index(fields=["library", "picked_up_at"], name="loans_loan_pickup_idx"),
            # A member's history and last pickup.
            models.Index(fields=["member", "picked_up_at"], name="loans_loan_member_pickup_idx"),
            # Most-borrowed titles of a period (from each copy).
            models.Index(fields=["copy", "picked_up_at"], name="loans_loan_copy_pickup_idx"),
            # The desk's lists: requests by pickup deadline, loans by due date.
            models.Index(
                fields=["library", "status", "hold_until", "requested_at"],
                name="loans_loan_hold_idx",
            ),
            models.Index(fields=["library", "status", "due_date"], name="loans_loan_due_idx"),
            # The Empréstimos page: open loans, most urgent first (see library_loans).
            models.Index(
                Coalesce("due_date", "hold_until"),
                "id",
                name="loans_loan_open_urgency_idx",
                condition=models.Q(status__in=["active", "requested"]),
            ),
        ]

    def __str__(self) -> str:
        return f"{self.copy} - {self.member}"

    @property
    def is_overdue(self) -> bool:
        return (
            self.status == LoanStatus.ACTIVE
            and self.due_date is not None
            and self.due_date < timezone.localdate()
        )


class ReservationStatus(models.TextChoices):
    WAITING = "waiting", _("In line")
    FULFILLED = "fulfilled", _("Copy set aside")
    CANCELLED = "cancelled", _("Cancelled")


class ReservationEnd(models.TextChoices):
    """Why a reservation left the line without a copy."""

    MEMBER = "member", _("Left the line")
    STAFF = "staff", _("Removed by staff")
    LEFT_LIBRARY = "left_library", _("Left the library")
    UNAVAILABLE = "unavailable", _("Item removed from the catalog")
    LOCAL_ONLY = "local_only", _("Now for reading at the library only")


class Reservation(models.Model):
    """A member's place in line for a title (a book or a magazine issue), not a copy.

    When a copy becomes free it is held for the first person in line who can borrow it,
    as a normal pickup request (`loan`). Whoever cannot borrow right now (limit, overdue,
    age) is skipped but keeps their place.
    """

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.PROTECT, related_name="reservations"
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reservations"
    )
    book = models.ForeignKey(
        "catalog.Book", null=True, blank=True, on_delete=models.PROTECT, related_name="reservations"
    )
    issue = models.ForeignKey(
        "catalog.Issue",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=ReservationStatus.choices,
        default=ReservationStatus.WAITING,
    )
    created_at = models.DateTimeField(_("joined the line at"), auto_now_add=True)
    loan = models.OneToOneField(
        Loan, null=True, blank=True, on_delete=models.SET_NULL, related_name="reservation"
    )
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)
    end_reason = models.CharField(
        _("reason"), max_length=20, choices=ReservationEnd.choices, blank=True
    )

    class Meta:
        verbose_name = _("reservation")
        verbose_name_plural = _("reservations")
        ordering = ["created_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(book__isnull=False, issue__isnull=True)
                    | models.Q(book__isnull=True, issue__isnull=False)
                ),
                name="reservation_book_xor_issue",
            ),
            models.UniqueConstraint(
                fields=["member", "book"],
                condition=models.Q(status="waiting", book__isnull=False),
                name="one_waiting_reservation_per_book",
            ),
            models.UniqueConstraint(
                fields=["member", "issue"],
                condition=models.Q(status="waiting", issue__isnull=False),
                name="one_waiting_reservation_per_issue",
            ),
        ]
        indexes = [models.Index(fields=["library", "status"])]

    def __str__(self) -> str:
        return f"{self.item} - {self.member}"

    @property
    def item(self):
        return self.book if self.book_id else self.issue
