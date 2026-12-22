from django.conf import settings
from django.db.models import Q
from django.utils.translation import gettext_lazy as _
from rest_framework import serializers

from .isbn import InvalidIsbn, normalize_isbn
from .issn import InvalidIssn, format_issn, normalize_issn
from .models import Acquisition, AgeRating, Book, Copy, CopyCondition, Genre, Issue, Magazine


def is_age_restricted(user, item) -> bool:
    """Members younger than a book's or magazine's rating see it but cannot borrow it."""
    age = user.age() if user and user.is_authenticated else None
    return age is not None and age < AgeRating.minimum_age(item.age_rating)


def loan_rule(serializer: serializers.Serializer, item) -> dict:
    """What differs from the library's general rule, for members (None = same as general).
    The general rule is read once per response."""
    from apps.loans.rules import differences, general_rules, rules_for

    cache = serializer.context.setdefault("_general_rules", {})
    general = cache.get(item.library_id)
    if general is None:
        general = cache[item.library_id] = general_rules(item.library_id)
    return differences(rules_for(item, general), general)


class RuleProfileField(serializers.PrimaryKeyRelatedField):
    """A loan rule profile of the item's library, or null for the general rule."""

    def get_queryset(self):
        from apps.loans.models import LoanRuleProfile

        return LoanRuleProfile.objects.filter(library=self.context["library"], is_active=True)


class GenreSerializer(serializers.ModelSerializer):
    name = serializers.CharField(read_only=True)
    is_standard = serializers.SerializerMethodField()

    class Meta:
        model = Genre
        fields = ["id", "name", "name_pt", "name_en", "is_standard", "is_active"]
        extra_kwargs = {"name_pt": {"write_only": True}, "name_en": {"write_only": True}}

    def get_is_standard(self, genre: Genre) -> bool:
        return genre.library_id is None


class BookListSerializer(serializers.ModelSerializer):
    genres = serializers.SerializerMethodField()
    cover_url = serializers.SerializerMethodField()
    age_rating_display = serializers.CharField(source="get_age_rating_display", read_only=True)
    copies_total = serializers.IntegerField(read_only=True, default=0)
    copies_available = serializers.IntegerField(read_only=True, default=0)
    age_restricted = serializers.SerializerMethodField()
    loan_rule = serializers.SerializerMethodField()

    class Meta:
        model = Book
        fields = [
            "id",
            "title",
            "subtitle",
            "authors",
            "year",
            "cover_url",
            "age_rating",
            "age_rating_display",
            "genres",
            "copies_total",
            "copies_available",
            "age_restricted",
            "loan_rule",
            "is_active",
        ]

    def get_loan_rule(self, book: Book) -> dict:
        return loan_rule(self, book)

    def get_genres(self, book: Book) -> list[dict]:
        return [{"id": g.id, "name": g.name} for g in book.genres.all()]

    def get_cover_url(self, book: Book) -> str:
        return book.cover.url if book.cover else ""

    def get_age_restricted(self, book: Book) -> bool:
        request = self.context.get("request")
        return is_age_restricted(request.user if request else None, book)


def library_default_value(serializer: serializers.Serializer, item) -> str:
    """The library's default replacement value, used when the item has none of its own."""
    from apps.loans.rules import general_rules

    return str(general_rules(item.library_id).default_replacement_value)


class BookDetailSerializer(BookListSerializer):
    default_replacement_value = serializers.SerializerMethodField()

    def get_default_replacement_value(self, book: Book) -> str:
        return library_default_value(self, book)

    class Meta(BookListSerializer.Meta):
        fields = [
            *BookListSerializer.Meta.fields,
            "isbn",
            "publisher",
            "edition",
            "pages",
            "language",
            "synopsis",
            "shelf_location",
            "classification",
            "replacement_value",
            "default_replacement_value",
            "rule_profile",
        ]


class BookWriteSerializer(serializers.ModelSerializer):
    """Staff create or edit a book. On create, copies can be registered at the same time."""

    isbn = serializers.CharField(required=False, allow_blank=True)
    genres = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Genre.objects.filter(is_active=True), required=False
    )
    age_rating = serializers.ChoiceField(choices=AgeRating.choices)
    cover_token = serializers.CharField(required=False, allow_blank=True, write_only=True)
    copies = serializers.IntegerField(
        required=False, min_value=0, max_value=50, default=0, write_only=True
    )
    acquisition = serializers.ChoiceField(
        choices=Acquisition.choices, required=False, default=Acquisition.PURCHASE, write_only=True
    )
    acquired_on = serializers.DateField(required=False, allow_null=True, write_only=True)
    rule_profile = RuleProfileField(required=False, allow_null=True)

    class Meta:
        model = Book
        fields = [
            "isbn",
            "title",
            "subtitle",
            "authors",
            "publisher",
            "year",
            "edition",
            "pages",
            "language",
            "synopsis",
            "age_rating",
            "genres",
            "shelf_location",
            "classification",
            "replacement_value",
            "rule_profile",
            "is_active",
            "cover_token",
            "copies",
            "acquisition",
            "acquired_on",
        ]

    def validate_isbn(self, value: str) -> str:
        if not value.strip():
            return ""
        try:
            isbn = normalize_isbn(value)
        except InvalidIsbn as exc:
            raise serializers.ValidationError(_("Enter a valid ISBN (10 or 13 digits).")) from exc
        library = self.context["library"]
        others = Book.objects.filter(library=library, isbn=isbn)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(_("This library already has a book with this ISBN."))
        return isbn

    def validate_genres(self, genres: list[Genre]) -> list[Genre]:
        library = self.context["library"]
        if any(g.library_id not in (None, library.pk) for g in genres):
            raise serializers.ValidationError(_("Choose genres from this library's list."))
        return genres


class CopySerializer(serializers.ModelSerializer):
    condition_display = serializers.CharField(source="get_condition_display", read_only=True)
    acquisition_display = serializers.CharField(source="get_acquisition_display", read_only=True)

    class Meta:
        model = Copy
        fields = [
            "id",
            "registration_number",
            "condition",
            "condition_display",
            "acquisition",
            "acquisition_display",
            "acquired_on",
            "notes",
            "is_active",
        ]
        read_only_fields = ["id", "registration_number", "acquisition", "acquired_on"]


class CopyCreateSerializer(serializers.Serializer):
    count = serializers.IntegerField(min_value=1, max_value=50, default=1)
    acquisition = serializers.ChoiceField(choices=Acquisition.choices, default=Acquisition.PURCHASE)
    acquired_on = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class CopyUpdateSerializer(serializers.ModelSerializer):
    condition = serializers.ChoiceField(choices=CopyCondition.choices, required=False)

    class Meta:
        model = Copy
        fields = ["condition", "notes", "is_active"]


def genres_for(library) -> Q:
    """Standard genres plus the library's own."""
    return Q(library__isnull=True) | Q(library=library)


# --- Magazines ---------------------------------------------------------------------------


class MagazineListSerializer(serializers.ModelSerializer):
    genres = serializers.SerializerMethodField()
    cover_url = serializers.SerializerMethodField()
    age_rating_display = serializers.CharField(source="get_age_rating_display", read_only=True)
    issues_count = serializers.IntegerField(read_only=True, default=0)
    copies_total = serializers.IntegerField(read_only=True, default=0)
    copies_available = serializers.IntegerField(read_only=True, default=0)
    age_restricted = serializers.SerializerMethodField()
    loan_rule = serializers.SerializerMethodField()

    class Meta:
        model = Magazine
        fields = [
            "id",
            "title",
            "publisher",
            "cover_url",
            "age_rating",
            "age_rating_display",
            "genres",
            "issues_count",
            "copies_total",
            "copies_available",
            "age_restricted",
            "loan_rule",
            "is_active",
        ]

    def get_loan_rule(self, magazine: Magazine) -> dict:
        return loan_rule(self, magazine)

    def get_genres(self, magazine: Magazine) -> list[dict]:
        return [{"id": g.id, "name": g.name} for g in magazine.genres.all()]

    def get_cover_url(self, magazine: Magazine) -> str:
        """The newest active issue's cover stands for the magazine."""
        latest = getattr(magazine, "latest_cover", None)
        if latest is not None:
            return f"{settings.MEDIA_URL}{latest}" if latest else ""
        issue = magazine.issues.filter(is_active=True).exclude(cover="").first()
        return issue.cover.url if issue else ""

    def get_age_restricted(self, magazine: Magazine) -> bool:
        request = self.context.get("request")
        return is_age_restricted(request.user if request else None, magazine)


class IssueSerializer(serializers.ModelSerializer):
    cover_url = serializers.SerializerMethodField()
    copies_total = serializers.IntegerField(read_only=True, default=0)
    copies_available = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Issue
        fields = [
            "id",
            "number",
            "year",
            "month",
            "headline",
            "notes",
            "cover_url",
            "copies_total",
            "copies_available",
            "is_active",
        ]

    def get_cover_url(self, issue: Issue) -> str:
        return issue.cover.url if issue.cover else ""


class MagazineDetailSerializer(MagazineListSerializer):
    issn = serializers.SerializerMethodField()
    default_replacement_value = serializers.SerializerMethodField()

    def get_default_replacement_value(self, magazine: Magazine) -> str:
        return library_default_value(self, magazine)

    class Meta(MagazineListSerializer.Meta):
        fields = [
            *MagazineListSerializer.Meta.fields,
            "issn",
            "language",
            "description",
            "shelf_location",
            "classification",
            "replacement_value",
            "default_replacement_value",
            "rule_profile",
        ]

    def get_issn(self, magazine: Magazine) -> str:
        return format_issn(magazine.issn)


class MagazineWriteSerializer(serializers.ModelSerializer):
    issn = serializers.CharField(required=False, allow_blank=True)
    genres = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Genre.objects.filter(is_active=True), required=False
    )
    age_rating = serializers.ChoiceField(choices=AgeRating.choices)
    rule_profile = RuleProfileField(required=False, allow_null=True)

    class Meta:
        model = Magazine
        fields = [
            "issn",
            "title",
            "publisher",
            "language",
            "description",
            "age_rating",
            "genres",
            "shelf_location",
            "classification",
            "replacement_value",
            "rule_profile",
            "is_active",
        ]

    def validate_issn(self, value: str) -> str:
        if not value.strip():
            return ""
        try:
            issn = normalize_issn(value)
        except InvalidIssn as exc:
            raise serializers.ValidationError(_("Enter a valid ISSN (8 digits).")) from exc
        others = Magazine.objects.filter(library=self.context["library"], issn=issn)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(
                _("This library already has a magazine with this ISSN.")
            )
        return issn

    def validate_genres(self, genres: list[Genre]) -> list[Genre]:
        library = self.context["library"]
        if any(g.library_id not in (None, library.pk) for g in genres):
            raise serializers.ValidationError(_("Choose genres from this library's list."))
        return genres


class IssueWriteSerializer(serializers.ModelSerializer):
    year = serializers.IntegerField(min_value=1800, max_value=2100)
    month = serializers.IntegerField(min_value=1, max_value=12, required=False, allow_null=True)
    copies = serializers.IntegerField(
        required=False, min_value=0, max_value=50, default=0, write_only=True
    )
    acquisition = serializers.ChoiceField(
        choices=Acquisition.choices, required=False, default=Acquisition.PURCHASE, write_only=True
    )
    acquired_on = serializers.DateField(required=False, allow_null=True, write_only=True)

    class Meta:
        model = Issue
        fields = [
            "number",
            "year",
            "month",
            "headline",
            "notes",
            "is_active",
            "copies",
            "acquisition",
            "acquired_on",
        ]

    def validate_number(self, value: str) -> str:
        value = value.strip()
        others = Issue.objects.filter(magazine=self.context["magazine"], number__iexact=value)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if others.exists():
            raise serializers.ValidationError(
                _("This magazine already has an issue with this number.")
            )
        return value
