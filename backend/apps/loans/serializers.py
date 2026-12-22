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


def _items_with_a_line(loans) -> tuple[set[int], set[int]]:
    """(book ids, issue ids) with someone waiting, for these loans: one query in all."""
    from django.db.models import Q

    from .models import ReservationStatus

    books = {loan.copy.book_id for loan in loans if loan.copy.book_id}
    issues = {loan.copy.issue_id for loan in loans if loan.copy.issue_id}
    if not (books or issues):
        return set(), set()
    rows = (
        Reservation.objects.filter(status=ReservationStatus.WAITING)
        .filter(Q(book_id__in=books) | Q(issue_id__in=issues))
        .order_by()
        .values_list("book_id", "issue_id")
        .distinct()
    )
    with_line = list(rows)
    return {b for b, _ in with_line if b}, {i for _, i in with_line if i}


class LoanListSerializer(serializers.ListSerializer):
    """Reads what every row needs once for the whole list (no query per loan)."""

    def to_representation(self, data):
        loans = list(data.all() if hasattr(data, "all") else data)
        active = [loan for loan in loans if loan.status == LoanStatus.ACTIVE]
        self.context["_lines"] = _items_with_a_line(active)
        if active:
            # Late fees and renewals need the library's general rule: read it once now
            # (kept for the request), not depending on which rows happen to need it.
            from .rules import general_rules

            general_rules(active[0].library_id)
        return super().to_representation(loans)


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
        list_serializer_class = LoanListSerializer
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
        return {"id": loan.library_id, "name": loan.library.brand_name}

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
        lines = self.context.get("_lines")
        if lines is not None:
            books, issues = lines
            return loan.copy.book_id in books if loan.copy.book_id else loan.copy.issue_id in issues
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


def _positions(reservations) -> dict[int, int]:
    """Place in line of these waiting reservations, in one query (window function)."""
    from django.db.models import F, Q, Window
    from django.db.models.functions import RowNumber

    from .models import ReservationStatus

    books = {r.book_id for r in reservations if r.book_id}
    issues = {r.issue_id for r in reservations if r.issue_id}
    if not (books or issues):
        return {}
    ranked = (
        Reservation.objects.filter(status=ReservationStatus.WAITING)
        .filter(Q(book_id__in=books) | Q(issue_id__in=issues))
        .annotate(
            place=Window(
                RowNumber(),
                partition_by=[F("book_id"), F("issue_id")],
                order_by=[F("created_at").asc(), F("id").asc()],
            )
        )
        .values_list("id", "place")
    )
    return dict(ranked)


class ReservationListSerializer(serializers.ListSerializer):
    """Places in line for the whole list in one query; each member's borrowing checks once."""

    def to_representation(self, data):
        from .models import ReservationStatus

        reservations = list(data.all() if hasattr(data, "all") else data)
        waiting = [r for r in reservations if r.status == ReservationStatus.WAITING]
        self.context["_positions"] = _positions(waiting)
        self.context.setdefault("_member_checks", {})
        return super().to_representation(reservations)


class ReservationSerializer(serializers.ModelSerializer):
    library = serializers.SerializerMethodField()
    item = serializers.SerializerMethodField()
    position = serializers.SerializerMethodField()
    blocked = serializers.SerializerMethodField()

    class Meta:
        model = Reservation
        list_serializer_class = ReservationListSerializer
        fields = ["id", "status", "library", "item", "created_at", "position", "blocked"]

    def get_library(self, reservation: Reservation) -> dict:
        return {"id": reservation.library_id, "name": reservation.library.brand_name}

    def get_item(self, reservation: Reservation) -> dict:
        return item_dict(reservation.book, reservation.issue)

    def get_position(self, reservation: Reservation) -> int:
        known = self.context.get("_positions", {}).get(reservation.id)
        if known is not None:
            return known
        from .services import position_in_line

        return position_in_line(reservation)

    def get_blocked(self, reservation: Reservation) -> dict | None:
        """Why the person would be skipped if a copy came back now (keeps their place)."""
        from .services import borrow_block

        block = borrow_block(
            reservation.member, reservation.item, member_checks=self.context.get("_member_checks")
        )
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
    "book__rule_profile",
    "issue__magazine__library",
    "issue__magazine__rule_profile",
]

LOAN_RELATED = [
    "reservation",
    "fine",
    "copy__book__rule_profile",
    "copy__issue__magazine__rule_profile",
    "library",
    "member",
]
