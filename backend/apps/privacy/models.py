"""The LGPD panel of each library: its own privacy policy (complementary to the platform's),
its data protection officer (DPO, "encarregado") and the members' requests about their data
(LGPD, art. 18), answered within 15 days."""

from django.conf import settings
from django.db import models
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from apps.core.br import validate_phone

ANSWER_DAYS = 15  # art. 19 II sets 15 days for confirmation/access; used for every kind
DESCRIPTION_MAX = 2000
ANSWER_MAX = 5000


class LibraryPolicy(models.Model):
    """One published version of a library's privacy policy. Versions never change."""

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.PROTECT, related_name="privacy_policies"
    )
    version = models.PositiveIntegerField(_("version"))
    content_pt = models.TextField(_("text (Portuguese)"))
    content_en = models.TextField(_("text (English)"))
    changes_pt = models.TextField(_("summary of changes (Portuguese)"), blank=True)
    changes_en = models.TextField(_("summary of changes (English)"), blank=True)
    published_at = models.DateTimeField(_("published at"), auto_now_add=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("library privacy policy")
        verbose_name_plural = _("library privacy policies")
        ordering = ["library", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["library", "version"], name="library_policy_version"),
        ]

    def __str__(self) -> str:
        return f"{self.library} v{self.version}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise RuntimeError("Published privacy policies cannot be changed.")
        super().save(*args, **kwargs)

    def localized(self, field: str) -> str:
        """content / changes in the active language (pt-BR by default)."""
        language = (get_language() or "pt-br").lower()
        return getattr(self, f"{field}_{'en' if language.startswith('en') else 'pt'}")


class LibraryPolicyConsent(models.Model):
    """Proof that a person accepted a version of a library's policy, and when."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="library_policy_consents"
    )
    policy = models.ForeignKey(LibraryPolicy, on_delete=models.PROTECT, related_name="consents")
    accepted_at = models.DateTimeField(_("accepted at"), auto_now_add=True)
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    user_agent = models.CharField(_("user agent"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("library policy consent")
        verbose_name_plural = _("library policy consents")
        constraints = [
            models.UniqueConstraint(fields=["user", "policy"], name="library_policy_consent"),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.policy}"


class DataProtectionOfficer(models.Model):
    """Who answers for personal data in the library (LGPD, art. 41)."""

    library = models.OneToOneField(
        "libraries.Library", on_delete=models.CASCADE, related_name="dpo"
    )
    name = models.CharField(_("name"), max_length=150)
    email = models.EmailField(_("email"))
    phone = models.CharField(_("phone"), max_length=11, blank=True, validators=[validate_phone])
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("data protection officer")
        verbose_name_plural = _("data protection officers")

    def __str__(self) -> str:
        return f"{self.name} ({self.library})"


class RequestKind(models.TextChoices):
    """The data subject's rights in LGPD art. 18 (plus objection, art. 18 § 2)."""

    CONFIRMATION = "confirmation", _("Confirm whether my data is processed")
    ACCESS = "access", _("Access my data")
    CORRECTION = "correction", _("Correct incomplete, inaccurate or outdated data")
    ANONYMIZATION = "anonymization", _("Anonymize, block or delete unnecessary or excessive data")
    PORTABILITY = "portability", _("Portability of my data")
    DELETION = "deletion", _("Delete data processed with my consent")
    SHARING = "sharing", _("Know who my data is shared with")
    CONSENT_INFO = "consent_info", _("Know what happens if I do not consent")
    REVOCATION = "revocation", _("Revoke a consent")
    OBJECTION = "objection", _("Object to a processing")


class RequestStatus(models.TextChoices):
    RECEIVED = "received", _("Received")
    IN_REVIEW = "in_review", _("In review")
    ANSWERED = "answered", _("Answered")
    REFUSED = "refused", _("Refused")


OPEN_STATUSES = (RequestStatus.RECEIVED, RequestStatus.IN_REVIEW)
CLOSED_STATUSES = (RequestStatus.ANSWERED, RequestStatus.REFUSED)


class DataRequest(models.Model):
    """A member's (or former member's) request about their data in one library."""

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.PROTECT, related_name="data_requests"
    )
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="data_requests"
    )
    kind = models.CharField(_("request"), max_length=20, choices=RequestKind.choices)
    description = models.TextField(_("description"), max_length=DESCRIPTION_MAX, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=RequestStatus.choices, default=RequestStatus.RECEIVED
    )
    created_at = models.DateTimeField(_("requested at"), auto_now_add=True)
    due_on = models.DateField(_("answer due on"))
    draft_answer = models.TextField(_("draft answer"), max_length=ANSWER_MAX, blank=True)
    answer = models.TextField(_("answer"), max_length=ANSWER_MAX, blank=True)
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("data request")
        verbose_name_plural = _("data requests")
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["library", "status"])]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} - {self.member}"

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES


class DataRequestUpdate(models.Model):
    """The request's history: each status it went through, when and by whom."""

    request = models.ForeignKey(DataRequest, on_delete=models.CASCADE, related_name="updates")
    status = models.CharField(_("status"), max_length=10, choices=RequestStatus.choices)
    created_at = models.DateTimeField(_("changed at"), auto_now_add=True)
    by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"{self.request_id}: {self.status}"
