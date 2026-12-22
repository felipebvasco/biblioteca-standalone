from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.br import UF_CHOICES, validate_cep, validate_cnpj, validate_phone
from apps.core.storage import private_storage

validate_hex_color = RegexValidator(r"^#[0-9A-F]{6}$", _("Use a color like #2F5D8A."))


class LibraryNotConfigured(Exception):
    """The installation has no library yet: the setup has not been completed."""


class Library(models.Model):
    """The library this installation serves. There is exactly one (a singleton): every other
    record still points to it, so the rules carried over from the multi-tenant edition keep
    working unchanged."""

    name = models.CharField(_("name"), max_length=150)
    cnpj = models.CharField(_("CNPJ"), max_length=14, unique=True, validators=[validate_cnpj])
    phone = models.CharField(_("phone"), max_length=11, validators=[validate_phone])
    email = models.EmailField(_("contact email"))

    cep = models.CharField(_("CEP"), max_length=8, validators=[validate_cep])
    street = models.CharField(_("street"), max_length=200)
    number = models.CharField(_("number"), max_length=20)
    complement = models.CharField(_("complement"), max_length=100, blank=True)
    neighborhood = models.CharField(_("neighborhood"), max_length=100)
    city = models.CharField(_("city"), max_length=100)
    state = models.CharField(_("state"), max_length=2, choices=UF_CHOICES)

    # Branding (Phase 3), edited by owners and managers. Blank = the Hub's own look.
    display_name = models.CharField(
        _("display name"),
        max_length=60,
        blank=True,
        help_text=_("Shown in the app, cards, PDFs and emails. Blank: the registered name."),
    )
    primary_color = models.CharField(
        _("primary color"), max_length=7, blank=True, validators=[validate_hex_color]
    )
    # A re-encoded PNG (no metadata), served by a public view; not personal data.
    logo = models.ImageField(_("logo"), upload_to="logos/", storage=private_storage, blank=True)
    # Bumped at each logo change, so browsers and email clients fetch the new one.
    logo_version = models.PositiveIntegerField(default=0, editable=False)

    # Always True and unique: the database itself refuses a second library.
    singleton = models.BooleanField(default=True, editable=False, unique=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("library")
        verbose_name_plural = _("library")
        constraints = [
            models.CheckConstraint(condition=models.Q(singleton=True), name="library_singleton"),
        ]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def get_solo(cls) -> "Library":
        """The installation's library. Raises LibraryNotConfigured before the setup."""
        library = cls.objects.first()
        if library is None:
            raise LibraryNotConfigured()
        return library

    @classmethod
    def solo_or_none(cls) -> "Library | None":
        return cls.objects.first()

    @property
    def brand_name(self) -> str:
        """The name members see: the display name when set, else the registered name."""
        return self.display_name or self.name


class StaffRole(models.TextChoices):
    OWNER = "owner", _("Owner")
    MANAGER = "manager", _("Manager")
    WORKER = "worker", _("Worker")


class LibraryStaff(models.Model):
    """A person's staff role in one library. At most one staff role per person per library."""

    library = models.ForeignKey(Library, on_delete=models.PROTECT, related_name="staff")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="staff_roles"
    )
    role = models.CharField(_("role"), max_length=10, choices=StaffRole.choices)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("staff member")
        verbose_name_plural = _("staff members")
        constraints = [
            models.UniqueConstraint(fields=["library", "user"], name="libraries_staff_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.get_role_display()} @ {self.library}"


class LibraryMember(models.Model):
    """A visitor's membership in one library (a person can join several libraries)."""

    library = models.ForeignKey(Library, on_delete=models.PROTECT, related_name="members")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="memberships"
    )
    is_active = models.BooleanField(_("active"), default=True)
    joined_at = models.DateTimeField(_("joined at"), auto_now_add=True)
    left_at = models.DateTimeField(_("left at"), null=True, blank=True)
    # All-time totals for the staff Membros page (see member_totals.py).
    loans_total = models.PositiveIntegerField(_("loans picked up"), default=0)
    reservations_total = models.PositiveIntegerField(_("places taken in a line"), default=0)
    last_loan_at = models.DateTimeField(_("last pickup"), null=True, blank=True)

    class Meta:
        verbose_name = _("member")
        verbose_name_plural = _("members")
        constraints = [
            models.UniqueConstraint(fields=["library", "user"], name="libraries_member_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.library}"


class RequestStatus(models.TextChoices):
    PENDING = "pending", _("Pending")
    APPROVED = "approved", _("Approved")
    REJECTED = "rejected", _("Rejected")
    CANCELLED = "cancelled", _("Cancelled")


class MembershipRequest(models.Model):
    """A member aged 15-17 asking to join a library; staff approve after meeting the guardian."""

    library = models.ForeignKey(
        Library, on_delete=models.PROTECT, related_name="membership_requests"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="membership_requests"
    )
    status = models.CharField(
        _("status"), max_length=10, choices=RequestStatus.choices, default=RequestStatus.PENDING
    )
    created_at = models.DateTimeField(_("requested at"), auto_now_add=True)
    decided_at = models.DateTimeField(_("decided at"), null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("decided by"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    # Confirmed by the staff member who approved: the guardian authorized it in person.
    guardian_authorized_in_person = models.BooleanField(
        _("guardian authorized in person"), default=False
    )
    rejection_reason = models.TextField(_("reason for refusal"), blank=True)

    class Meta:
        verbose_name = _("membership request")
        verbose_name_plural = _("membership requests")
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "user"],
                condition=models.Q(status="pending"),
                name="libraries_one_pending_request",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} -> {self.library} ({self.status})"


class MemberBlock(models.Model):
    """Staff blocked a member in one library: like unpaid fines, no requesting, renewing or
    joining lines there (browsing, returns and leaving still work). It ends on `ends_on`
    (the last blocked day; empty = until lifted) or when staff lift it. Kept as history."""

    library = models.ForeignKey(Library, on_delete=models.PROTECT, related_name="blocks")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_blocks"
    )
    reason = models.TextField(_("reason"), max_length=500)
    ends_on = models.DateField(_("blocked until"), null=True, blank=True)
    created_at = models.DateTimeField(_("blocked at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("blocked by"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    lifted_at = models.DateTimeField(_("lifted at"), null=True, blank=True)
    lifted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("lifted by"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        verbose_name = _("member block")
        verbose_name_plural = _("member blocks")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["library", "user"])]

    def __str__(self) -> str:
        return f"{self.user} blocked @ {self.library}"

    @staticmethod
    def active_q(today) -> models.Q:
        return models.Q(lifted_at__isnull=True) & (
            models.Q(ends_on__isnull=True) | models.Q(ends_on__gte=today)
        )


class LibraryCard(models.Model):
    """A member's digital card at one library. The number (8 random digits, shown on the card
    and in its QR code) finds the member at the desk. Regenerating revokes the old card, whose
    number then never works or gets reused again. Never shows the CPF."""

    library = models.ForeignKey(Library, on_delete=models.PROTECT, related_name="cards")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_cards"
    )
    number = models.CharField(_("card number"), max_length=8, unique=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    # Empty when generated automatically.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("generated by"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)

    class Meta:
        verbose_name = _("library card")
        verbose_name_plural = _("library cards")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "user"],
                condition=models.Q(revoked_at__isnull=True),
                name="libraries_one_active_card",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.number} - {self.user} @ {self.library}"

    @property
    def display_number(self) -> str:
        return f"{self.number[:4]} {self.number[4:]}"


class Weekday(models.IntegerChoices):
    MONDAY = 0, _("Monday")
    TUESDAY = 1, _("Tuesday")
    WEDNESDAY = 2, _("Wednesday")
    THURSDAY = 3, _("Thursday")
    FRIDAY = 4, _("Friday")
    SATURDAY = 5, _("Saturday")
    SUNDAY = 6, _("Sunday")


class OpeningHours(models.Model):
    """A library's hours on one weekday. No times: closed that weekday."""

    library = models.ForeignKey(Library, on_delete=models.CASCADE, related_name="opening_hours")
    weekday = models.PositiveSmallIntegerField(_("weekday"), choices=Weekday.choices)
    opens = models.TimeField(_("opens at"), null=True, blank=True)
    closes = models.TimeField(_("closes at"), null=True, blank=True)

    class Meta:
        verbose_name = _("opening hours")
        verbose_name_plural = _("opening hours")
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(fields=["library", "weekday"], name="libraries_hours_weekday"),
        ]

    def __str__(self) -> str:
        return f"{self.library_id} {self.get_weekday_display()}"

    @property
    def is_open(self) -> bool:
        return self.opens is not None


class NationalHoliday(models.Model):
    """Brazilian national holidays, loaded once per year from BrasilAPI (or computed)."""

    date = models.DateField(_("date"), unique=True)
    name = models.CharField(_("name"), max_length=100)

    class Meta:
        verbose_name = _("national holiday")
        verbose_name_plural = _("national holidays")
        ordering = ["date"]

    def __str__(self) -> str:
        return f"{self.date} {self.name}"


class SpecialDay(models.Model):
    """A day (or range of days) a library is closed, or open with other hours: its own
    holidays, recesses and closures, and national holidays it opens on anyway."""

    library = models.ForeignKey(Library, on_delete=models.CASCADE, related_name="special_days")
    date = models.DateField(_("date"))
    end_date = models.DateField(_("until"), null=True, blank=True)
    opens = models.TimeField(_("opens at"), null=True, blank=True)
    closes = models.TimeField(_("closes at"), null=True, blank=True)
    reason = models.CharField(_("reason"), max_length=120, blank=True)
    # Opening on a national holiday (shown on the holiday's row, not as the library's own day).
    for_holiday = models.BooleanField(default=False)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = _("special day")
        verbose_name_plural = _("special days")
        ordering = ["date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.date} {self.reason}"

    @property
    def last_day(self):
        return self.end_date or self.date

    @property
    def is_open(self) -> bool:
        return self.opens is not None
