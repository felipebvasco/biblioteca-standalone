from datetime import date

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.db import models
from django.db.models.functions import Lower, Upper
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.br import UF_CHOICES, only_digits, validate_cep, validate_cpf, validate_phone
from apps.core.storage import private_storage

MINIMUM_AGE = 15
ADULT_AGE = 18
# Days between asking for account deletion and the personal data being anonymized.
DELETION_GRACE_DAYS = 30


def age_on(birth_date: date, today: date) -> int:
    """Full years completed on `today`."""
    had_birthday = (today.month, today.day) >= (birth_date.month, birth_date.day)
    return today.year - birth_date.year - (0 if had_birthday else 1)


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    def _create_user(self, cpf: str, email: str, password: str | None, **extra) -> "User":
        if not cpf:
            raise ValueError("The CPF must be set")
        user = self.model(cpf=only_digits(cpf), email=self.normalize_email(email).lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, cpf: str, email: str, password: str | None = None, **extra) -> "User":
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(cpf, email, password, **extra)

    def create_superuser(
        self, cpf: str, email: str, password: str | None = None, **extra
    ) -> "User":
        """Platform admin. Created from the command line, so the email counts as verified."""
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("email_verified_at", timezone.now())
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Superuser must have is_staff=True and is_superuser=True.")
        return self._create_user(cpf, email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    """A person on the platform, identified by CPF.

    One account per person; roles are granted per library (see the libraries app).
    Personal data is limited to what the requirements list (LGPD data minimization).
    """

    cpf = models.CharField(
        _("CPF"),
        max_length=11,
        unique=True,
        validators=[validate_cpf],
        help_text=_("Digits only."),
    )
    full_name = models.CharField(_("full name"), max_length=150)
    email = models.EmailField(_("email"))
    # Required for members (checked at sign-up and when joining a library); staff-only
    # accounts created by invitation do not need it (data minimization).
    birth_date = models.DateField(_("birth date"), null=True, blank=True)
    phone = models.CharField(_("phone"), max_length=11, blank=True, validators=[validate_phone])

    # Address (required at sign-up; blank allowed for command-line platform admins).
    cep = models.CharField(_("CEP"), max_length=8, blank=True, validators=[validate_cep])
    street = models.CharField(_("street"), max_length=200, blank=True)
    number = models.CharField(_("number"), max_length=20, blank=True)
    complement = models.CharField(_("complement"), max_length=100, blank=True)
    neighborhood = models.CharField(_("neighborhood"), max_length=100, blank=True)
    city = models.CharField(_("city"), max_length=100, blank=True)
    state = models.CharField(_("state"), max_length=2, blank=True, choices=UF_CHOICES)

    email_verified_at = models.DateTimeField(_("email verified at"), null=True, blank=True)
    # Emails go out in this language; empty until the person picks one in the app (pt-BR).
    language = models.CharField(
        _("language"), max_length=5, blank=True, choices=[("pt-br", "Português"), ("en", "English")]
    )
    # Off: no due-date reminders, return receipts or request notices. Line arrivals and
    # fine emails are always sent.
    email_reminders = models.BooleanField(_("email reminders"), default=True)
    # Optional photo for the digital library cards, added by the person with consent.
    # Kept in private storage and only served to them and to staff of their libraries.
    photo = models.ImageField(_("photo"), upload_to="photos/", storage=private_storage, blank=True)
    photo_consent_at = models.DateTimeField(_("photo consent given at"), null=True, blank=True)
    # New address waiting for the person to open the confirmation link sent to it. Until
    # then, emails keep going to `email`.
    pending_email = models.EmailField(_("new email (not confirmed yet)"), blank=True)
    # Account deletion asked by the person: the account is inactive from then on, and
    # logging in again within DELETION_GRACE_DAYS cancels it. After that, the daily job
    # anonymizes the personal data (anonymized_at).
    deletion_requested_at = models.DateTimeField(_("deletion requested at"), null=True, blank=True)
    anonymized_at = models.DateTimeField(_("anonymized at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    is_staff = models.BooleanField(
        _("platform admin site access"),
        default=False,
        help_text=_("Can log into the Django admin site. Not a library role."),
    )
    date_joined = models.DateTimeField(_("date joined"), default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "cpf"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["email", "full_name"]

    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
        ]
        indexes = [
            # Staff find people by name (icontains): see catalog.models.trigram_index.
            GinIndex(
                OpClass(Upper("full_name"), name="gin_trgm_ops"), name="accounts_user_name_trgm"
            ),
            models.Index(fields=["full_name"], name="accounts_user_name_order"),
        ]

    def __str__(self) -> str:
        return self.full_name or self.cpf

    def get_full_name(self) -> str:
        return self.full_name

    def get_short_name(self) -> str:
        return self.full_name.split(" ")[0] if self.full_name else ""

    @property
    def deletion_pending(self) -> bool:
        return self.deletion_requested_at is not None and self.anonymized_at is None

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    def age(self, today: date | None = None) -> int | None:
        if self.birth_date is None:
            return None
        return age_on(self.birth_date, today or timezone.localdate())

    def is_minor(self, today: date | None = None) -> bool:
        """15-17 years old: needs a guardian and library approval to become a member."""
        age = self.age(today)
        return age is not None and age < ADULT_AGE


class GuardianRelationship(models.TextChoices):
    FATHER = "father", _("Father")
    MOTHER = "mother", _("Mother")
    LEGAL_GUARDIAN = "legal_guardian", _("Legal guardian")
    OTHER = "other", _("Other")


class Guardian(models.Model):
    """Legal guardian of a member aged 15-17 (LGPD Art. 14).

    Billed for the minor's fines and notified about approvals, due dates and fines.
    Deleted when the member turns 18 (data minimization), unless still needed.
    """

    minor = models.OneToOneField(User, on_delete=models.CASCADE, related_name="guardian")
    full_name = models.CharField(_("full name"), max_length=150)
    cpf = models.CharField(_("CPF"), max_length=11)
    phone = models.CharField(_("phone"), max_length=11)
    email = models.EmailField(_("email"))
    relationship = models.CharField(
        _("relationship"), max_length=20, choices=GuardianRelationship.choices
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        verbose_name = _("guardian")
        verbose_name_plural = _("guardians")

    def __str__(self) -> str:
        return f"{self.full_name} ({self.get_relationship_display()})"
