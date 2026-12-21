from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class NoticeKind(models.TextChoices):
    REQUEST_READY = "request_ready", _("Request ready for pickup")
    REQUEST_EXPIRED = "request_expired", _("Request not picked up")
    LINE_ARRIVED = "line_arrived", _("Copy from the waiting line arrived")
    DUE_SOON = "due_soon", _("Due in 2 days")
    DUE_TODAY = "due_today", _("Due today")
    OVERDUE = "overdue", _("Late")
    RETURNED = "returned", _("Return receipt")
    FINE_CHARGED = "fine_charged", _("Fine charged")
    FINE_REMINDER = "fine_reminder", _("Fine unpaid for 4 weeks")
    FINE_LEGAL = "fine_legal", _("Fine unpaid for 8 weeks")
    FINE_PAID = "fine_paid", _("Fine paid")
    FINE_WAIVED = "fine_waived", _("Fine waived")
    MEMBER_BLOCKED = "member_blocked", _("Blocked by the library")
    MEMBER_UNBLOCKED = "member_unblocked", _("Block lifted by the library")
    LOCAL_ONLY = "local_only", _("Item now for reading at the library only")
    DEADLINE_MOVED = "deadline_moved", _("Deadline moved: library closed")


class Notice(models.Model):
    """An email that was sent. `key` makes each notice go out once (the daily job can run
    again, or catch up after a missed day, without sending duplicates)."""

    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notices"
    )
    kind = models.CharField(_("kind"), max_length=20, choices=NoticeKind.choices)
    key = models.CharField(max_length=120, unique=True)
    to_guardian = models.BooleanField(_("sent to the guardian"), default=False)
    loan = models.ForeignKey(
        "loans.Loan", null=True, blank=True, on_delete=models.SET_NULL, related_name="notices"
    )
    fine = models.ForeignKey(
        "fines.Fine", null=True, blank=True, on_delete=models.SET_NULL, related_name="notices"
    )
    block = models.ForeignKey(
        "libraries.MemberBlock",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notices",
    )
    sent_at = models.DateTimeField(_("sent at"), auto_now_add=True)

    class Meta:
        verbose_name = _("email notice")
        verbose_name_plural = _("email notices")
        ordering = ["-sent_at"]

    def __str__(self) -> str:
        return f"{self.kind} → {self.member}"
