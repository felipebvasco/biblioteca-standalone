from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.catalog.models import CopyCondition

from .models import Loan, LoanRuleProfile, LoanSettings, LoanStatus, Reservation


class LoanSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanSettings
        fields = [
            "loan_days",
            "renewals_allowed",
            "max_active",
            "pickup_days",
            "max_reservations",
            "default_replacement_value",
            "fine_days",
        ]


class LoanProfileSerializer(serializers.ModelSerializer):
    """A rule profile; empty rule fields follow the library's general rule."""

    items = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = LoanRuleProfile
        fields = ["id", "name", "local_only", "loan_days", "renewals_allowed", "fine_days", "items"]

    def validate_name(self, value: str) -> str:
        name = value.strip()
        if not name:
            raise serializers.ValidationError(_("Give the profile a name."))
        others = LoanRuleProfile.objects.filter(
            library=self.context["library"], is_active=True, name__iexact=name
        )
        if self.instance is not None:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(
                _("This library already has a profile with this name.")
            )
        return name


def renewals_allowed(loan: Loan) -> int:
    from .rules import loan_rules

    return loan_rules(loan).renewals_allowed


def item_of(loan: Loan) -> dict:
    copy = loan.copy
    return item_dict(copy.book if copy.book_id else None, copy.issue if copy.issue_id else None)


def item_dict(book, issue) -> dict:
    if book is not None:
        return {
            "kind": "book",
            "id": book.id,
            "title": book.title,
            "detail": book.authors.replace(";", ","),
            "cover_url": book.cover.url if book.cover else "",
        }
    return {
        "kind": "issue",
        "id": issue.magazine_id,
        "issue_id": issue.id,
        "title": issue.magazine.title,
        "detail": issue.number,
        "cover_url": issue.cover.url if issue.cover else "",
    }


class LoanSerializer(serializers.ModelSerializer):
    status = serializers.SerializerMethodField()
    status_display = serializers.SerializerMethodField()
    library = serializers.SerializerMethodField()
    item = serializers.SerializerMethodField()
    registration_number = serializers.IntegerField(source="copy.registration_number")
    renewals_left = serializers.SerializerMethodField()
    can_renew = serializers.SerializerMethodField()
    from_reservation = serializers.SerializerMethodField()
    someone_waiting = serializers.SerializerMethodField()
    accrued_fee = serializers.SerializerMethodField()
    fine = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = [
            "id",
            "status",
            "status_display",
            "library",
            "item",
            "registration_number",
            "requested_at",
            "hold_until",
            "picked_up_at",
            "due_date",
            "renewals",
            "renewals_left",
            "can_renew",
            "from_reservation",
            "someone_waiting",
            "accrued_fee",
            "fine",
            "returned_at",
            "closed_at",
        ]

    def _status(self, loan: Loan) -> str:
        # A request past its window is shown as expired before the daily command runs.
        if loan.status == LoanStatus.REQUESTED and loan.hold_until < timezone.localdate():
            return LoanStatus.EXPIRED
        return loan.status

    def get_status(self, loan: Loan) -> str:
        return self._status(loan)

    def get_status_display(self, loan: Loan) -> str:
        return LoanStatus(self._status(loan)).label

    def get_library(self, loan: Loan) -> dict:
        return {"id": loan.library_id, "name": loan.library.name}

    def get_item(self, loan: Loan) -> dict:
        return item_of(loan)

    def get_renewals_left(self, loan: Loan) -> int:
        return max(0, renewals_allowed(loan) - loan.renewals)

    def get_accrued_fee(self, loan: Loan) -> str | None:
        """While an item is late: the fine so far, payable once it is back."""
        if not loan.is_overdue:
            return None
        from apps.fines.services import late_fee

        return str(late_fee(loan)[1])

    def get_fine(self, loan: Loan) -> dict | None:
        fine = getattr(loan, "fine", None)
        if fine is None:
            return None
        return {"id": fine.id, "amount": str(fine.amount), "status": fine.status}

    def get_from_reservation(self, loan: Loan) -> bool:
        return hasattr(loan, "reservation")

    def get_someone_waiting(self, loan: Loan) -> bool:
        if loan.status != LoanStatus.ACTIVE:
            return False
        from .services import item_of_copy, waiting_line

        return waiting_line(item_of_copy(loan.copy)).exists()

    def get_can_renew(self, loan: Loan) -> bool:
        return (
            loan.status == LoanStatus.ACTIVE
            and loan.due_date is not None
            and loan.due_date >= timezone.localdate()
            and loan.renewals < renewals_allowed(loan)
            and not self.get_someone_waiting(loan)
        )


class StaffLoanSerializer(LoanSerializer):
    member = serializers.SerializerMethodField()
    condition = serializers.CharField(source="copy.condition")
    replacement_value = serializers.SerializerMethodField()

    class Meta(LoanSerializer.Meta):
        fields = [*LoanSerializer.Meta.fields, "member", "condition", "replacement_value"]

    def get_replacement_value(self, loan: Loan) -> str:
        from apps.fines.services import replacement_value

        return str(replacement_value(loan.copy))

    def get_member(self, loan: Loan) -> dict:
        return {"id": loan.member_id, "full_name": loan.member.full_name, "cpf": loan.member.cpf}


class CheckSerializer(serializers.Serializer):
    """Condition the copy was found in at pickup or return."""

    condition = serializers.ChoiceField(choices=CopyCondition.choices)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    # Damage or loss fee set by staff at the return (empty: none for damage, the
    # replacement value for a loss).
    charge = serializers.DecimalField(
        max_digits=9, decimal_places=2, min_value=0, required=False, allow_null=True
    )


class ReservationSerializer(serializers.ModelSerializer):
    library = serializers.SerializerMethodField()
    item = serializers.SerializerMethodField()
    position = serializers.SerializerMethodField()
    blocked = serializers.SerializerMethodField()

    class Meta:
        model = Reservation
        fields = ["id", "status", "library", "item", "created_at", "position", "blocked"]

    def get_library(self, reservation: Reservation) -> dict:
        return {"id": reservation.library_id, "name": reservation.library.name}

    def get_item(self, reservation: Reservation) -> dict:
        return item_dict(reservation.book, reservation.issue)

    def get_position(self, reservation: Reservation) -> int:
        from .services import position_in_line

        return position_in_line(reservation)

    def get_blocked(self, reservation: Reservation) -> dict | None:
        """Why the person would be skipped if a copy came back now (keeps their place)."""
        from .services import borrow_block

        block = borrow_block(reservation.member, reservation.item)
        return {"code": block.code, "message": str(block.message)} if block else None


class StaffReservationSerializer(ReservationSerializer):
    member = serializers.SerializerMethodField()

    class Meta(ReservationSerializer.Meta):
        fields = [*ReservationSerializer.Meta.fields, "member"]

    def get_member(self, reservation: Reservation) -> dict:
        member = reservation.member
        return {"id": member.id, "full_name": member.full_name, "cpf": member.cpf}


RESERVATION_RELATED = [
    "library__loan_settings",
    "member",
    "book__library",
    "issue__magazine__library",
]

LOAN_RELATED = [
    "reservation",
    "fine",
    "copy__book",
    "copy__issue__magazine",
    "copy__library__loan_settings",
    "library__loan_settings",
    "member",
    "copy__book",
    "copy__issue__magazine",
]
