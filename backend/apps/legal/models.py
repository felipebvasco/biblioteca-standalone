from django.conf import settings
from django.db import models
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _


class DocumentKind(models.TextChoices):
    TERMS = "terms", _("Terms of Use")
    PRIVACY = "privacy", _("Privacy Policy")


class LegalDocument(models.Model):
    """One published version of the Terms of Use or Privacy Policy.

    Published versions never change: a change means publishing a new version, which
    every user must accept at their next login (LGPD: consent to the current text).
    """

    kind = models.CharField(_("document"), max_length=10, choices=DocumentKind.choices)
    version = models.PositiveIntegerField(_("version"))
    title_pt = models.CharField(_("title (Portuguese)"), max_length=150)
    title_en = models.CharField(_("title (English)"), max_length=150)
    content_pt = models.TextField(_("text (Portuguese)"))
    content_en = models.TextField(_("text (English)"))
    # Shown to people who accepted an earlier version, instead of the whole text.
    changes_pt = models.TextField(_("summary of changes (Portuguese)"), blank=True)
    changes_en = models.TextField(_("summary of changes (English)"), blank=True)
    published_at = models.DateTimeField(_("published at"), auto_now_add=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("published by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        verbose_name = _("legal document")
        verbose_name_plural = _("legal documents")
        ordering = ["kind", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "version"], name="legal_document_version"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} v{self.version}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise RuntimeError("Published legal documents cannot be changed.")
        super().save(*args, **kwargs)

    def localized(self, field: str) -> str:
        """title / content / changes in the active language (pt-BR by default)."""
        language = (get_language() or "pt-br").lower()
        suffix = "en" if language.startswith("en") else "pt"
        return getattr(self, f"{field}_{suffix}")


class Consent(models.Model):
    """Proof that a person accepted a specific document version, and when."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="consents"
    )
    document = models.ForeignKey(LegalDocument, on_delete=models.PROTECT, related_name="consents")
    accepted_at = models.DateTimeField(_("accepted at"), auto_now_add=True)
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    user_agent = models.CharField(_("user agent"), max_length=255, blank=True)

    class Meta:
        verbose_name = _("consent")
        verbose_name_plural = _("consents")
        constraints = [
            models.UniqueConstraint(fields=["user", "document"], name="legal_consent_unique"),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.document}"
