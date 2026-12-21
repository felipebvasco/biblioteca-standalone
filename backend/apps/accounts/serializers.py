from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from apps.core.br import UF_CHOICES, only_digits, validate_cep, validate_cpf, validate_phone

from .models import ADULT_AGE, MINIMUM_AGE, Guardian, GuardianRelationship, User, age_on


def _run_django_validator(validator, value: str) -> None:
    try:
        validator(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(exc.messages) from exc


class GuardianSerializer(serializers.ModelSerializer):
    """Legal guardian of a member aged 15-17."""

    cpf = serializers.CharField()
    phone = serializers.CharField()
    relationship = serializers.ChoiceField(choices=GuardianRelationship.choices)

    class Meta:
        model = Guardian
        fields = ["full_name", "cpf", "phone", "email", "relationship"]

    def validate_full_name(self, value: str) -> str:
        name = " ".join(value.split())
        if len(name.split(" ")) < 2:
            raise serializers.ValidationError(_("Enter the guardian's full name."))
        return name

    def validate_cpf(self, value: str) -> str:
        cpf = only_digits(value)
        _run_django_validator(validate_cpf, cpf)
        return cpf

    def validate_phone(self, value: str) -> str:
        phone = only_digits(value)
        _run_django_validator(validate_phone, phone)
        return phone

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class UserSerializer(serializers.ModelSerializer):
    """The logged-in user, with their staff role and membership in the library."""

    email_verified = serializers.BooleanField(read_only=True)
    staff_role = serializers.SerializerMethodField()
    membership = serializers.SerializerMethodField()
    profile_complete = serializers.SerializerMethodField()
    pending_documents = serializers.SerializerMethodField()
    is_minor = serializers.SerializerMethodField()
    guardian = serializers.SerializerMethodField()

    def get_is_minor(self, user: User) -> bool:
        return user.is_minor()

    def get_guardian(self, user: User) -> dict | None:
        guardian = Guardian.objects.filter(minor=user).first()
        return GuardianSerializer(guardian).data if guardian else None

    def get_pending_documents(self, user: User) -> list[dict]:
        from apps.legal.serializers import PendingDocumentSerializer
        from apps.legal.services import pending_documents

        return PendingDocumentSerializer(
            pending_documents(user), many=True, context={"user": user}
        ).data

    def get_staff_role(self, user: User) -> dict | None:
        """The person's staff role in the library, with the counts shown as menu badges."""
        from apps.libraries.access import MANAGEMENT_ROLES, active_staff_roles
        from apps.libraries.models import MembershipRequest, RequestStatus
        from apps.privacy.models import OPEN_STATUSES, DataRequest

        staff = active_staff_roles(user).first()
        if staff is None:
            return None
        return {
            "role": staff.role,
            # Badge on the staff "Approvals" menu.
            "pending_requests": MembershipRequest.objects.filter(
                status=RequestStatus.PENDING
            ).count(),
            # Badge on the "LGPD" menu (owners and managers only).
            "open_privacy_requests": (
                DataRequest.objects.filter(status__in=OPEN_STATUSES).count()
                if staff.role in MANAGEMENT_ROLES
                else 0
            ),
        }

    def get_membership(self, user: User) -> dict:
        """member, pending or rejected (ages 15-17), or none (staff-only accounts)."""
        from apps.libraries.models import Library
        from apps.libraries.views import membership_status

        library = Library.solo_or_none()
        if library is None:
            return {"status": "none", "rejection_reason": None}
        return membership_status(user, library)

    def get_profile_complete(self, user: User) -> bool:
        from apps.libraries.services import missing_profile_fields

        return not missing_profile_fields(user)

    class Meta:
        model = User
        fields = [
            "id",
            "cpf",
            "full_name",
            "email",
            "email_verified",
            "birth_date",
            "phone",
            "cep",
            "street",
            "number",
            "complement",
            "neighborhood",
            "city",
            "state",
            "staff_role",
            "membership",
            "profile_complete",
            "pending_documents",
            "is_minor",
            "guardian",
            "language",
            "email_reminders",
            "pending_email",
        ]
        read_only_fields = fields


class PreferencesSerializer(serializers.ModelSerializer):
    language = serializers.ChoiceField(choices=["pt-br", "en"], required=False)

    class Meta:
        model = User
        fields = ["language", "email_reminders"]


class RegisterSerializer(serializers.Serializer):
    cpf = serializers.CharField()
    full_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    birth_date = serializers.DateField()
    phone = serializers.CharField()
    cep = serializers.CharField()
    street = serializers.CharField(max_length=200)
    number = serializers.CharField(max_length=20)
    complement = serializers.CharField(max_length=100, required=False, allow_blank=True)
    neighborhood = serializers.CharField(max_length=100)
    city = serializers.CharField(max_length=100)
    state = serializers.ChoiceField(choices=UF_CHOICES)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    # Ids of the Terms and Privacy Policy versions shown on the sign-up page.
    accepted_document_ids = serializers.ListField(child=serializers.IntegerField())
    # Required for people aged 15-17, refused for adults.
    guardian = GuardianSerializer(required=False)

    def validate_accepted_document_ids(self, value: list[int]) -> list[int]:
        from apps.legal.services import current_documents

        current = {doc.pk for doc in current_documents()}
        if set(value) != current:
            raise serializers.ValidationError(
                _("Accept the current Terms of Use and Privacy Policy to sign up.")
            )
        return value

    def validate_cpf(self, value: str) -> str:
        cpf = only_digits(value)
        _run_django_validator(validate_cpf, cpf)
        if User.objects.filter(cpf=cpf).exists():
            raise serializers.ValidationError(_("An account with this CPF already exists."))
        return cpf

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(_("An account with this email already exists."))
        return email

    def validate_full_name(self, value: str) -> str:
        name = " ".join(value.split())
        if len(name.split(" ")) < 2:
            raise serializers.ValidationError(_("Enter your full name."))
        return name

    def validate_birth_date(self, value):
        today = timezone.localdate()
        if value > today:
            raise serializers.ValidationError(_("Birth date cannot be in the future."))
        age = age_on(value, today)
        if age < MINIMUM_AGE:
            raise serializers.ValidationError(
                _("You must be at least %(age)d years old to register.") % {"age": MINIMUM_AGE}
            )
        return value

    def validate_phone(self, value: str) -> str:
        phone = only_digits(value)
        _run_django_validator(validate_phone, phone)
        return phone

    def validate_cep(self, value: str) -> str:
        cep = only_digits(value)
        _run_django_validator(validate_cep, cep)
        return cep

    def validate(self, attrs: dict) -> dict:
        self._validate_guardian(attrs)
        candidate = User(
            **{
                k: v
                for k, v in attrs.items()
                if k not in ("password", "accepted_document_ids", "guardian")
            }
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": exc.messages}) from exc
        return attrs

    def _validate_guardian(self, attrs: dict) -> None:
        is_minor = age_on(attrs["birth_date"], timezone.localdate()) < ADULT_AGE
        guardian = attrs.get("guardian")
        if is_minor and guardian is None:
            raise serializers.ValidationError(
                {"guardian": _("People under 18 must provide a legal guardian's details.")}
            )
        if not is_minor:
            attrs.pop("guardian", None)  # adults have no guardian
            return
        errors = {}
        if guardian["cpf"] == attrs["cpf"]:
            errors["cpf"] = [_("The guardian must be another person.")]
        if guardian["email"] == attrs["email"]:
            errors["email"] = [_("Use the guardian's own email, not yours.")]
        if errors:
            raise serializers.ValidationError({"guardian": errors})

    def create(self, validated_data: dict) -> User:
        validated_data.pop("accepted_document_ids")
        guardian = validated_data.pop("guardian", None)
        password = validated_data.pop("password")
        cpf = validated_data.pop("cpf")
        email = validated_data.pop("email")
        user = User.objects.create_user(cpf=cpf, email=email, password=password, **validated_data)
        if guardian:
            Guardian.objects.create(minor=user, **guardian)
        return user


class LoginSerializer(serializers.Serializer):
    cpf = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)
    remember_me = serializers.BooleanField(default=False)

    def validate_cpf(self, value: str) -> str:
        return only_digits(value)


class EmailSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()


class UidTokenSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()


class PasswordResetConfirmSerializer(UidTokenSerializer):
    new_password = serializers.CharField(trim_whitespace=False)


class ProfileSerializer(serializers.ModelSerializer):
    """Contact data the person changes themselves. Name, birth date and CPF change only at a
    library (identity and age rules); the email changes through EmailChangeSerializer."""

    # Plain text in, so masked input ("(11) 98765-4321", "rj") is cleaned before checking.
    phone = serializers.CharField(required=False, allow_blank=True)
    cep = serializers.CharField(required=False, allow_blank=True)
    state = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = User
        fields = ["phone", "cep", "street", "number", "complement", "neighborhood", "city", "state"]

    def validate_phone(self, value: str) -> str:
        phone = only_digits(value)
        if phone:
            _run_django_validator(validate_phone, phone)
        return phone

    def validate_cep(self, value: str) -> str:
        cep = only_digits(value)
        if cep:
            _run_django_validator(validate_cep, cep)
        return cep

    def validate_state(self, value: str) -> str:
        value = value.strip().upper()
        if value and value not in dict(UF_CHOICES):
            raise serializers.ValidationError(_("Choose a valid state."))
        return value

    def validate(self, attrs: dict) -> dict:
        # Members need a full address and phone (as at sign-up); staff-only accounts don't.
        user = self.instance
        if user is not None and user.birth_date is not None:
            from apps.libraries.services import PROFILE_FIELDS

            errors = {
                field: [_("This field is required.")]
                for field in PROFILE_FIELDS
                if field in self.Meta.fields
                and not str(attrs.get(field, getattr(user, field))).strip()
            }
            if errors:
                raise serializers.ValidationError(errors)
        return {k: v.strip() if isinstance(v, str) else v for k, v in attrs.items()}


class EmailChangeSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        email = value.strip().lower()
        user = self.context["user"]
        if email == user.email.lower():
            raise serializers.ValidationError(_("This is already your email."))
        if User.objects.filter(email__iexact=email).exclude(pk=user.pk).exists():
            raise serializers.ValidationError(_("This email is already in use by another account."))
        return email


class PasswordCheckSerializer(serializers.Serializer):
    password = serializers.CharField(trim_whitespace=False)
