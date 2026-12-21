from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class FineStatus(models.TextChoices):
    OPEN = "open", _("Unpaid")
    PENDING = "pending", _("Paid online, waiting for confirmation")
    PAID = "paid", _("Paid")
    WAIVED = "waived", _("Waived")


class FineReason(models.TextChoices):
    LATE = "late", _("Late return")
    DAMAGE = "damage", _("Damaged item")
    LOST = "lost", _("Lost item")


class PaymentMethod(models.TextChoices):
    CASH = "cash", _("Cash")
    PIX = "pix", _("Pix")
    CARD = "card", _("Card")
    ONLINE = "online", _("Online")


class Fine(models.Model):
    """What a member owes for one loan: one charge, the highest of the late fee and the
    damage or loss fee. Payable once the item is back (or registered as lost)."""

    library = models.ForeignKey("libraries.Library", on_delete=models.PROTECT, related_name="fines")
    member = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="fines"
    )
    loan = models.OneToOneField("loans.Loan", on_delete=models.PROTECT, related_name="fine")
    reason = models.CharField(_("reason"), max_length=10, choices=FineReason.choices)
    days_late = models.PositiveIntegerField(_("days late"), default=0)
    late_fee = models.DecimalField(_("late fee"), max_digits=9, decimal_places=2, default=0)
    damage_fee = models.DecimalField(
        _("damage or loss fee"), max_digits=9, decimal_places=2, default=0
    )
    amount = models.DecimalField(_("amount"), max_digits=9, decimal_places=2)
    # Fines from a member's minority are billed to the guardian, whose data is then kept
    # while they are unpaid (see end_guardianships).
    billed_to_guardian = models.BooleanField(_("billed to the guardian"), default=False)
    status = models.CharField(
        _("status"), max_length=10, choices=FineStatus.choices, default=FineStatus.OPEN
    )
    created_at = models.DateTimeField(_("charged at"), auto_now_add=True)
    paid_at = models.DateTimeField(_("paid at"), null=True, blank=True)
    payment_method = models.CharField(
        _("payment method"), max_length=10, choices=PaymentMethod.choices, blank=True
    )
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    waive_reason = models.CharField(_("reason for waiving"), max_length=300, blank=True)
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)

    class Meta:
        verbose_name = _("fine")
        verbose_name_plural = _("fines")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["library", "status"])]

    def __str__(self) -> str:
        return f"{self.member} - R$ {self.amount}"
