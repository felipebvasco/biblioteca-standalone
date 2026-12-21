from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.core.br import validate_phone
from apps.libraries.models import LibraryCard

from . import services
from .models import DataProtectionOfficer, DataRequest, LibraryPolicy


class DpoSerializer(serializers.ModelSerializer):
    phone = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        model = DataProtectionOfficer
        fields = ["name", "email", "phone"]

    def validate_name(self, value: str) -> str:
        return value.strip()

    def validate_phone(self, value: str) -> str:
        digits = "".join(c for c in value if c.isdigit())
        if digits:
            try:
                validate_phone(digits)
            except DjangoValidationError as exc:
                raise serializers.ValidationError(exc.messages) from exc
        return digits


class PolicySerializer(serializers.ModelSerializer):
    """A version in the active language (members, and the join flow)."""

    content = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()

    class Meta:
        model = LibraryPolicy
        fields = ["version", "published_at", "content", "changes"]

    def get_content(self, policy: LibraryPolicy) -> str:
        return policy.localized("content")

    def get_changes(self, policy: LibraryPolicy) -> str:
        return policy.localized("changes")


class PolicyAdminSerializer(serializers.ModelSerializer):
    """Both languages, for the staff editor."""

    published_by = serializers.CharField(source="published_by.full_name", default=None)

    class Meta:
        model = LibraryPolicy
        fields = [
            "version",
            "published_at",
            "published_by",
            "content_pt",
            "content_en",
            "changes_pt",
            "changes_en",
        ]


class PolicyVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = LibraryPolicy
        fields = ["version", "published_at"]


class MyRequestSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")
    status_label = serializers.CharField(source="get_status_display")

    class Meta:
        model = DataRequest
        fields = [
            "id",
            "kind",
            "kind_label",
            "description",
            "status",
            "status_label",
            "created_at",
            "due_on",
            "answer",
            "closed_at",
        ]


def _card_numbers(requests) -> dict[tuple[int, int], str]:
    """(library, member) -> card number, one query."""
    pairs = {(r.library_id, r.member_id) for r in requests}
    if not pairs:
        return {}
    cards = LibraryCard.objects.filter(
        library_id__in={p[0] for p in pairs},
        user_id__in={p[1] for p in pairs},
        revoked_at__isnull=True,
    ).values_list("library_id", "user_id", "number")
    return {(lib, user): number for lib, user, number in cards}


class StaffRequestSerializer(serializers.ModelSerializer):
    kind_label = serializers.CharField(source="get_kind_display")
    status_label = serializers.CharField(source="get_status_display")
    member = serializers.SerializerMethodField()
    days_left = serializers.SerializerMethodField()

    class Meta:
        model = DataRequest
        fields = [
            "id",
            "member",
            "kind",
            "kind_label",
            "status",
            "status_label",
            "created_at",
            "due_on",
            "days_left",
            "closed_at",
        ]

    def get_member(self, data_request: DataRequest) -> dict:
        cards = self.context.get("cards", {})
        return {
            "id": data_request.member_id,
            "name": data_request.member.full_name,
            "card": cards.get((data_request.library_id, data_request.member_id)),
        }

    def get_days_left(self, data_request: DataRequest) -> int | None:
        return services.days_left(data_request) if data_request.is_open else None


class StaffRequestDetailSerializer(StaffRequestSerializer):
    updates = serializers.SerializerMethodField()
    closed_by = serializers.CharField(source="closed_by.full_name", default=None)

    class Meta(StaffRequestSerializer.Meta):
        fields = [
            *StaffRequestSerializer.Meta.fields,
            "description",
            "draft_answer",
            "answer",
            "closed_by",
            "updates",
        ]

    def get_updates(self, data_request: DataRequest) -> list[dict]:
        return [
            {
                "status": u.status,
                "status_label": u.get_status_display(),
                "created_at": u.created_at,
                "by": u.by.full_name if u.by else None,
            }
            for u in data_request.updates.select_related("by")
        ]


def with_cards(requests, serializer_class, **kwargs):
    requests = list(requests)
    return serializer_class(requests, context={"cards": _card_numbers(requests)}, **kwargs).data
