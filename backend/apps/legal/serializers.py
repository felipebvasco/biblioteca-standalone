from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .models import LegalDocument


class PublicDocumentSerializer(serializers.ModelSerializer):
    """A document in the request's language."""

    title = serializers.SerializerMethodField()
    content = serializers.SerializerMethodField()
    changes = serializers.SerializerMethodField()

    class Meta:
        model = LegalDocument
        fields = ["id", "kind", "version", "title", "content", "changes", "published_at"]

    def get_title(self, doc: LegalDocument) -> str:
        return doc.localized("title")

    def get_content(self, doc: LegalDocument) -> str:
        return doc.localized("content")

    def get_changes(self, doc: LegalDocument) -> str:
        return doc.localized("changes")


class PendingDocumentSerializer(PublicDocumentSerializer):
    """What a user must accept: the summary of changes, or the whole text the first time."""

    first_acceptance = serializers.SerializerMethodField()

    class Meta(PublicDocumentSerializer.Meta):
        fields = ["id", "kind", "version", "title", "changes", "first_acceptance"]

    def get_first_acceptance(self, doc: LegalDocument) -> bool:
        from .services import accepted_earlier_version

        return not accepted_earlier_version(self.context["user"], doc)


class AcceptSerializer(serializers.Serializer):
    document_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False)


class PlatformDocumentSerializer(serializers.ModelSerializer):
    published_by_name = serializers.CharField(
        source="published_by.full_name", read_only=True, default=""
    )

    class Meta:
        model = LegalDocument
        fields = [
            "id",
            "kind",
            "version",
            "title_pt",
            "title_en",
            "content_pt",
            "content_en",
            "changes_pt",
            "changes_en",
            "published_at",
            "published_by_name",
        ]
        read_only_fields = ["id", "version", "published_at", "published_by_name"]

    def validate(self, attrs: dict) -> dict:
        has_previous = LegalDocument.objects.filter(kind=attrs["kind"]).exists()
        if has_previous:
            errors = {}
            for field in ("changes_pt", "changes_en"):
                if not attrs.get(field, "").strip():
                    errors[field] = _("Describe what changed: people will see this summary.")
            if errors:
                raise serializers.ValidationError(errors)
        return attrs
