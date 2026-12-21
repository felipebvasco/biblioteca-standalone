from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Action(models.TextChoices):
    # Authentication
    LOGIN = "auth.login", _("Login")
    LOGIN_FAILED = "auth.login_failed", _("Failed login")
    LOCKED_OUT = "auth.locked_out", _("Account locked out")
    LOGOUT = "auth.logout", _("Logout")
    REGISTERED = "auth.registered", _("Account registered")
    EMAIL_VERIFIED = "auth.email_verified", _("Email verified")
    PASSWORD_RESET_REQUESTED = "auth.password_reset_requested", _("Password reset requested")
    PASSWORD_CHANGED = "auth.password_changed", _("Password changed")
    # Consent
    CONSENT_ACCEPTED = "legal.consent_accepted", _("Terms accepted")
    LEGAL_DOCUMENT_PUBLISHED = "legal.document_published", _("Legal document published")
    # Libraries
    LIBRARY_CREATED = "library.created", _("Library created")
    LIBRARY_UPDATED = "library.updated", _("Library updated")
    LIBRARY_BRANDING_UPDATED = "library.branding_updated", _("Library name or color changed")
    LIBRARY_LOGO_UPDATED = "library.logo_updated", _("Library logo changed")
    LIBRARY_LOGO_REMOVED = "library.logo_removed", _("Library logo removed")
    LIBRARY_SUSPENDED = "library.suspended", _("Library suspended")
    LIBRARY_REACTIVATED = "library.reactivated", _("Library reactivated")
    STAFF_ADDED = "library.staff_added", _("Staff member added")
    STAFF_UPDATED = "library.staff_updated", _("Staff member updated")
    STAFF_PASSWORD_LINK_SENT = "library.staff_password_link", _("Staff password link sent")
    MEMBER_JOINED = "library.member_joined", _("Member joined")
    MEMBER_LEFT = "library.member_left", _("Member left")
    MEMBERSHIP_REQUESTED = "library.membership_requested", _("Membership requested")
    MEMBERSHIP_APPROVED = "library.membership_approved", _("Membership approved")
    MEMBERSHIP_REJECTED = "library.membership_rejected", _("Membership refused")
    MEMBER_BLOCKED = "library.member_blocked", _("Member blocked")
    MEMBER_UNBLOCKED = "library.member_unblocked", _("Member block lifted")
    CARD_REGENERATED = "library.card_regenerated", _("Library card regenerated")
    PHOTO_ADDED = "accounts.photo_added", _("Card photo added")
    PHOTO_REMOVED = "accounts.photo_removed", _("Card photo removed")
    # Catalog
    BOOK_CREATED = "catalog.book_created", _("Book registered")
    BOOK_UPDATED = "catalog.book_updated", _("Book updated")
    BOOK_DEACTIVATED = "catalog.book_deactivated", _("Book deactivated")
    BOOK_REACTIVATED = "catalog.book_reactivated", _("Book reactivated")
    COPIES_ADDED = "catalog.copies_added", _("Copies added")
    COPY_UPDATED = "catalog.copy_updated", _("Copy updated")
    GENRE_CREATED = "catalog.genre_created", _("Genre created")
    MAGAZINE_CREATED = "catalog.magazine_created", _("Magazine registered")
    MAGAZINE_UPDATED = "catalog.magazine_updated", _("Magazine updated")
    MAGAZINE_DEACTIVATED = "catalog.magazine_deactivated", _("Magazine deactivated")
    MAGAZINE_REACTIVATED = "catalog.magazine_reactivated", _("Magazine reactivated")
    ISSUE_CREATED = "catalog.issue_created", _("Issue registered")
    ISSUE_UPDATED = "catalog.issue_updated", _("Issue updated")
    # Loans
    LOAN_REQUESTED = "loans.requested", _("Loan requested")
    LOAN_PICKED_UP = "loans.picked_up", _("Loan picked up")
    LOAN_RENEWED = "loans.renewed", _("Loan renewed")
    LOAN_RETURNED = "loans.returned", _("Loan returned")
    LOAN_CANCELLED = "loans.cancelled", _("Loan request cancelled")
    LOAN_SETTINGS_UPDATED = "loans.settings_updated", _("Loan rules changed")
    LOAN_PROFILE_CREATED = "loans.profile_created", _("Loan rule profile created")
    LOAN_PROFILE_UPDATED = "loans.profile_updated", _("Loan rule profile changed")
    LOAN_PROFILE_DELETED = "loans.profile_deleted", _("Loan rule profile deleted")
    HOURS_UPDATED = "libraries.hours_updated", _("Opening hours changed")
    SPECIAL_DAY_ADDED = "libraries.special_day_added", _("Closed day or special hours added")
    SPECIAL_DAY_UPDATED = "libraries.special_day_updated", _("Special hours changed")
    SPECIAL_DAY_REMOVED = "libraries.special_day_removed", _("Closed day or special hours removed")
    RESERVATION_CREATED = "reservations.created", _("Joined a waiting line")
    RESERVATION_CANCELLED = "reservations.cancelled", _("Left a waiting line")
    RESERVATION_FULFILLED = "reservations.fulfilled", _("Copy set aside from a waiting line")
    LOAN_LOST = "loans.lost", _("Loan registered as lost")
    FINE_CHARGED = "fines.charged", _("Fine charged")
    FINE_PAID_ONLINE = "fines.paid_online", _("Fine paid online (simulated)")
    FINE_CONFIRMED = "fines.confirmed", _("Online payment confirmed")
    FINE_PAID_COUNTER = "fines.paid_counter", _("Fine paid at the counter")
    FINE_WAIVED = "fines.waived", _("Fine waived")
    # Privacy
    PERSONAL_DATA_VIEWED = "privacy.personal_data_viewed", _("Personal data viewed")
    GUARDIAN_REMOVED = "privacy.guardian_removed", _("Guardian data deleted (turned 18)")
    PROFILE_UPDATED = "privacy.profile_updated", _("Profile updated")
    EMAIL_CHANGE_REQUESTED = "privacy.email_change_requested", _("Email change requested")
    EMAIL_CHANGED = "privacy.email_changed", _("Email changed")
    DATA_EXPORTED = "privacy.data_exported", _("Personal data downloaded")
    DELETION_REQUESTED = "privacy.deletion_requested", _("Account deletion requested")
    DELETION_CANCELLED = "privacy.deletion_cancelled", _("Account deletion cancelled")
    ACCOUNT_ANONYMIZED = "privacy.account_anonymized", _("Account anonymized")
    PRIVACY_REQUEST_CREATED = "privacy.request_created", _("Data request made")
    PRIVACY_REQUEST_UPDATED = "privacy.request_updated", _("Data request updated")
    PRIVACY_POLICY_PUBLISHED = "privacy.policy_published", _("Library privacy policy published")
    PRIVACY_POLICY_ACCEPTED = "privacy.policy_accepted", _("Library privacy policy accepted")
    DPO_UPDATED = "privacy.dpo_updated", _("Data protection officer changed")
    # Management
    REPORT_EXPORTED = "reports.exported", _("Report exported")
    AUDIT_VIEWED = "audit.viewed", _("Audit log viewed")


class AuditEvent(models.Model):
    """Append-only record of who did what, when, and in which library (LGPD accountability).

    Records are never edited or deleted by the application; only the retention command
    removes records older than AUDIT_RETENTION_DAYS. Never store passwords or tokens.
    """

    created_at = models.DateTimeField(_("date and time"), auto_now_add=True, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("actor"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    action = models.CharField(_("action"), max_length=50, choices=Action.choices, db_index=True)
    library = models.ForeignKey(
        "libraries.Library",
        verbose_name=_("library"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    target_type = models.CharField(_("target type"), max_length=50, blank=True)
    target_id = models.CharField(_("target id"), max_length=50, blank=True)
    # Access records (Marco Civil da Internet, Art. 15).
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    user_agent = models.CharField(_("user agent"), max_length=255, blank=True)
    metadata = models.JSONField(_("details"), default=dict, blank=True)

    class Meta:
        verbose_name = _("audit event")
        verbose_name_plural = _("audit events")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["library", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.created_at:%Y-%m-%d %H:%M} {self.action}"

    def save(self, *args, **kwargs) -> None:
        if self.pk is not None:
            raise RuntimeError("Audit events cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Audit events cannot be deleted.")
