import re

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.core.br import (
    normalize_cnpj,
    only_digits,
    validate_cep,
    validate_cnpj,
    validate_cpf,
    validate_phone,
)

from .models import Library, LibraryStaff, MemberBlock, MembershipRequest, StaffRole


def _check(validator, value: str) -> None:
    try:
        validator(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages) from exc


class LibraryDataMixin(serializers.ModelSerializer):
    """Accepts formatted Brazilian values and stores the normalized form.

    Declared explicitly so the model's max_length checks run on the normalized value,
    not on "11.222.333/0001-81".
    """

    cnpj = serializers.CharField()
    phone = serializers.CharField()
    cep = serializers.CharField()

    def validate_cnpj(self, value: str) -> str:
        cnpj = normalize_cnpj(value)
        _check(validate_cnpj, cnpj)
        duplicates = Library.objects.filter(cnpj=cnpj)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(_("A library with this CNPJ already exists."))
        return cnpj

    def validate_phone(self, value: str) -> str:
        phone = only_digits(value)
        _check(validate_phone, phone)
        return phone

    def validate_cep(self, value: str) -> str:
        cep = only_digits(value)
        _check(validate_cep, cep)
        return cep


LIBRARY_FIELDS = [
    "id",
    "name",
    "cnpj",
    "phone",
    "email",
    "cep",
    "street",
    "number",
    "complement",
    "neighborhood",
    "city",
    "state",
]


class LibraryRegistrationSerializer(LibraryDataMixin):
    """The library's registration data, edited by owners."""

    class Meta:
        model = Library
        fields = [*LIBRARY_FIELDS, "created_at"]
        read_only_fields = ["id", "created_at"]


class MembershipRequestSerializer(serializers.ModelSerializer):
    """What staff need to approve a member aged 15-17: identity and guardian, nothing more."""

    member = serializers.SerializerMethodField()
    guardian = serializers.SerializerMethodField()

    class Meta:
        model = MembershipRequest
        fields = ["id", "status", "created_at", "member", "guardian"]

    def get_member(self, request: MembershipRequest) -> dict:
        user = request.user
        return {
            "full_name": user.full_name,
            "cpf": user.cpf,
            "birth_date": user.birth_date,
            "age": user.age(),
            "email": user.email,
            "phone": user.phone,
        }

    def get_guardian(self, request: MembershipRequest) -> dict | None:
        from apps.accounts.models import Guardian
        from apps.accounts.serializers import GuardianSerializer

        guardian = Guardian.objects.filter(minor=request.user).first()
        if guardian is None:
            return None
        return {
            **GuardianSerializer(guardian).data,
            "relationship_display": guardian.get_relationship_display(),
        }


class ApproveRequestSerializer(serializers.Serializer):
    guardian_authorized = serializers.BooleanField()


class RejectRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class LibraryDetailSerializer(serializers.ModelSerializer):
    """Public data of the library: anyone can see it (also before logging in)."""

    branding = serializers.SerializerMethodField()

    class Meta:
        model = Library
        fields = [*(f for f in LIBRARY_FIELDS if f != "cnpj"), "branding"]

    def get_branding(self, library: Library) -> dict:
        from .branding import branding_data

        return branding_data(library)


class StaffUserSerializer(serializers.Serializer):
    full_name = serializers.CharField()
    cpf = serializers.CharField()
    email = serializers.EmailField()


class StaffSerializer(serializers.ModelSerializer):
    user = StaffUserSerializer(read_only=True)
    invitation_pending = serializers.SerializerMethodField()

    class Meta:
        model = LibraryStaff
        fields = ["id", "user", "role", "is_active", "invitation_pending", "created_at"]

    def get_invitation_pending(self, staff: LibraryStaff) -> bool:
        return not staff.user.has_usable_password()


class StaffCreateSerializer(serializers.Serializer):
    cpf = serializers.CharField()
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=StaffRole.choices)

    def validate_cpf(self, value: str) -> str:
        cpf = only_digits(value)
        _check(validate_cpf, cpf)
        return cpf

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class StaffUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=StaffRole.choices, required=False)
    is_active = serializers.BooleanField(required=False)


class BlockCreateSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    ends_on = serializers.DateField(required=False, allow_null=True)


class MemberBlockSerializer(serializers.ModelSerializer):
    """A block as staff see it in the Balcão member panel."""

    created_by = serializers.CharField(source="created_by.full_name", read_only=True)
    lifted_by = serializers.CharField(
        source="lifted_by.full_name", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = MemberBlock
        fields = ["id", "reason", "ends_on", "created_at", "created_by", "lifted_at", "lifted_by"]


class MyBlockSerializer(serializers.ModelSerializer):
    """A block as the member sees it: why and until when."""

    class Meta:
        model = MemberBlock
        fields = ["id", "reason", "ends_on", "created_at"]


class BrandingSerializer(serializers.ModelSerializer):
    """The editable part of a library's look (the logo has its own upload endpoint)."""

    primary_color = serializers.CharField(max_length=7, allow_blank=True)

    class Meta:
        model = Library
        fields = ["display_name", "primary_color"]

    def validate_display_name(self, value: str) -> str:
        return " ".join(value.split())

    def validate_primary_color(self, value: str) -> str:
        value = value.strip().upper()
        if value and not re.fullmatch(r"#[0-9A-F]{6}", value):
            raise serializers.ValidationError(_("Use a color like #2F5D8A."))
        return value
