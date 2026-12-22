from rest_framework import serializers

from apps.loans.serializers import item_of

from .models import Fine, PaymentMethod

FINE_RELATED = [
    "library",
    "member__guardian",
    "loan__copy__book",
    "loan__copy__issue__magazine",
    "handled_by",
]


class FineSerializer(serializers.ModelSerializer):
    status_display = serializers.CharField(source="get_status_display")
    reason_display = serializers.CharField(source="get_reason_display")
    library = serializers.SerializerMethodField()
    item = serializers.SerializerMethodField()
    registration_number = serializers.IntegerField(source="loan.copy.registration_number")
    due_date = serializers.DateField(source="loan.due_date")
    ended_at = serializers.SerializerMethodField()

    class Meta:
        model = Fine
        fields = [
            "id",
            "status",
            "status_display",
            "reason",
            "reason_display",
            "library",
            "item",
            "registration_number",
            "due_date",
            "ended_at",
            "days_late",
            "late_fee",
            "damage_fee",
            "amount",
            "billed_to_guardian",
            "created_at",
            "paid_at",
            "payment_method",
            "waive_reason",
            "closed_at",
        ]

    def get_library(self, fine: Fine) -> dict:
        return {"id": fine.library_id, "name": fine.library.brand_name}

    def get_item(self, fine: Fine) -> dict:
        return item_of(fine.loan)

    def get_ended_at(self, fine: Fine):
        return fine.loan.returned_at


class StaffFineSerializer(FineSerializer):
    member = serializers.SerializerMethodField()
    handled_by = serializers.CharField(source="handled_by.full_name", default="")
    contact = serializers.SerializerMethodField()

    class Meta(FineSerializer.Meta):
        fields = [*FineSerializer.Meta.fields, "member", "handled_by", "contact"]

    def get_member(self, fine: Fine) -> dict:
        member = fine.member
        return {"id": member.id, "full_name": member.full_name, "cpf": member.cpf}

    def get_contact(self, fine: Fine) -> dict | None:
        """Who to call about a fine unpaid for weeks: the guardian for fines from a member's
        minority. Only in the lists meant for that (data minimization)."""
        if not self.context.get("with_contact"):
            return None
        guardian = getattr(fine.member, "guardian", None)
        if fine.billed_to_guardian and guardian is not None:
            return {
                "name": guardian.full_name,
                "phone": guardian.phone,
                "email": guardian.email,
                "is_guardian": True,
            }
        return {
            "name": fine.member.full_name,
            "phone": fine.member.phone,
            "email": fine.member.email,
            "is_guardian": False,
        }


class CounterPaymentSerializer(serializers.Serializer):
    method = serializers.ChoiceField(
        choices=[c for c in PaymentMethod.choices if c[0] != PaymentMethod.ONLINE]
    )


class WaiveSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300, min_length=3)
