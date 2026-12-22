from django.conf import settings
from django.contrib.postgres.indexes import GinIndex, OpClass
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Upper
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _


def trigram_index(field: str, name: str) -> GinIndex:
    """A pg_trgm index matching Django's icontains on PostgreSQL (UPPER(field) LIKE ...)."""
    return GinIndex(OpClass(Upper(field), name="gin_trgm_ops"), name=name)


def issue_label(number: str) -> str:
    """How an issue is named: "nº 482" for a number, a named issue as typed."""
    return f"nº {number}" if number[:1].isdigit() else number


class AgeRating(models.TextChoices):
    """Brazilian age rating scale (classificação indicativa)."""

    FREE = "L", _("All ages")
    AGE_10 = "10", _("10+")
    AGE_12 = "12", _("12+")
    AGE_14 = "14", _("14+")
    AGE_16 = "16", _("16+")
    AGE_18 = "18", _("18+")

    @classmethod
    def minimum_age(cls, value: str) -> int:
        return 0 if value == cls.FREE else int(value)


class Genre(models.Model):
    """A standard genre (library is empty) or one a library added for itself."""

    library = models.ForeignKey(
        "libraries.Library",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="genres",
    )
    name_pt = models.CharField(_("name (Portuguese)"), max_length=60)
    name_en = models.CharField(_("name (English)"), max_length=60)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("genre")
        verbose_name_plural = _("genres")
        ordering = ["name_pt"]

    def __str__(self) -> str:
        return self.name_pt

    @property
    def name(self) -> str:
        return self.name_en if (get_language() or "").startswith("en") else self.name_pt


class Book(models.Model):
    """A title in one library's catalog. Each library keeps and edits its own records."""

    library = models.ForeignKey("libraries.Library", on_delete=models.PROTECT, related_name="books")
    isbn = models.CharField(_("ISBN"), max_length=13, blank=True)
    title = models.CharField(_("title"), max_length=300)
    subtitle = models.CharField(_("subtitle"), max_length=300, blank=True)
    authors = models.CharField(_("authors"), max_length=500, blank=True)
    publisher = models.CharField(_("publisher"), max_length=200, blank=True)
    year = models.PositiveSmallIntegerField(_("year"), null=True, blank=True)
    edition = models.CharField(_("edition"), max_length=50, blank=True)
    pages = models.PositiveIntegerField(_("pages"), null=True, blank=True)
    language = models.CharField(_("language"), max_length=40, blank=True)
    synopsis = models.TextField(_("synopsis"), blank=True)
    cover = models.ImageField(_("cover"), upload_to="covers/", blank=True)
    age_rating = models.CharField(_("age rating"), max_length=2, choices=AgeRating.choices)
    genres = models.ManyToManyField(Genre, blank=True, related_name="books")
    shelf_location = models.CharField(_("shelf location"), max_length=100, blank=True)
    classification = models.CharField(_("classification (CDD/CDU)"), max_length=50, blank=True)
    replacement_value = models.DecimalField(
        _("replacement value"),
        max_digits=9,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text=_("Used for late fees and damage or loss. Empty: the library's default."),
    )
    rule_profile = models.ForeignKey(
        "loans.LoanRuleProfile",
        verbose_name=_("loan rule"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="books",
        help_text=_("Empty: the library's general rule."),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = _("book")
        verbose_name_plural = _("books")
        ordering = ["title"]
        indexes = [
            # The catalog is listed by title, a page at a time.
            models.Index(fields=["title", "id"], name="catalog_book_title_order"),
            # Searches use icontains (UPPER(...) LIKE '%...%'): trigram indexes serve them.
            trigram_index("title", "catalog_book_title_trgm"),
            trigram_index("subtitle", "catalog_book_subtitle_trgm"),
            trigram_index("authors", "catalog_book_authors_trgm"),
            trigram_index("publisher", "catalog_book_publisher_trgm"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "isbn"],
                condition=~models.Q(isbn=""),
                name="catalog_book_isbn_per_library",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class Magazine(models.Model):
    """A magazine title in one library's catalog. Its issues hold the copies."""

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.PROTECT, related_name="magazines"
    )
    issn = models.CharField(_("ISSN"), max_length=8, blank=True)
    title = models.CharField(_("title"), max_length=300)
    publisher = models.CharField(_("publisher"), max_length=200, blank=True)
    language = models.CharField(_("language"), max_length=40, blank=True)
    description = models.TextField(_("description"), blank=True)
    age_rating = models.CharField(_("age rating"), max_length=2, choices=AgeRating.choices)
    genres = models.ManyToManyField(Genre, blank=True, related_name="magazines")
    shelf_location = models.CharField(_("shelf location"), max_length=100, blank=True)
    classification = models.CharField(_("classification (CDD/CDU)"), max_length=50, blank=True)
    replacement_value = models.DecimalField(
        _("replacement value"),
        max_digits=9,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
        help_text=_("Used for late fees and damage or loss. Empty: the library's default."),
    )
    rule_profile = models.ForeignKey(
        "loans.LoanRuleProfile",
        verbose_name=_("loan rule"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="magazines",
        help_text=_("Empty: the library's general rule."),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = _("magazine")
        verbose_name_plural = _("magazines")
        ordering = ["title"]
        indexes = [trigram_index("title", "catalog_magazine_title_trgm")]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "issn"],
                condition=~models.Q(issn=""),
                name="catalog_magazine_issn_per_library",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class Issue(models.Model):
    """One issue (edição) of a magazine. The age rating is the magazine's."""

    magazine = models.ForeignKey(Magazine, on_delete=models.PROTECT, related_name="issues")
    number = models.CharField(_("number"), max_length=50)
    year = models.PositiveSmallIntegerField(_("year"))
    month = models.PositiveSmallIntegerField(_("month"), null=True, blank=True)
    headline = models.CharField(_("cover headline"), max_length=300, blank=True)
    cover = models.ImageField(_("cover"), upload_to="covers/", blank=True)
    notes = models.CharField(_("notes"), max_length=300, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("issue")
        verbose_name_plural = _("issues")
        ordering = ["-year", "-month", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["magazine", "number"], name="catalog_issue_number_per_magazine"
            ),
            models.CheckConstraint(
                condition=models.Q(month__isnull=True) | models.Q(month__gte=1, month__lte=12),
                name="catalog_issue_month_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.magazine} - {self.label}"

    @property
    def label(self) -> str:
        """ "nº 482" for a number; a named issue ("Edição especial") as typed."""
        return issue_label(self.number)


class CopyCondition(models.TextChoices):
    GOOD = "good", _("Good")
    DAMAGED = "damaged", _("Damaged")
    UNDER_REPAIR = "repair", _("Under repair")
    LOST = "lost", _("Lost")


class Acquisition(models.TextChoices):
    PURCHASE = "purchase", _("Purchase")
    DONATION = "donation", _("Donation")
    OTHER = "other", _("Other")


class Copy(models.Model):
    """One physical copy (exemplar). Its registration number (tombo) is sequential per library."""

    library = models.ForeignKey(
        "libraries.Library", on_delete=models.PROTECT, related_name="copies"
    )
    # A copy is of a book or of a magazine issue, never both.
    book = models.ForeignKey(
        Book, null=True, blank=True, on_delete=models.PROTECT, related_name="copies"
    )
    issue = models.ForeignKey(
        Issue, null=True, blank=True, on_delete=models.PROTECT, related_name="copies"
    )
    registration_number = models.PositiveIntegerField(_("registration number"))
    condition = models.CharField(
        _("condition"), max_length=10, choices=CopyCondition.choices, default=CopyCondition.GOOD
    )
    acquisition = models.CharField(
        _("acquisition"), max_length=10, choices=Acquisition.choices, default=Acquisition.PURCHASE
    )
    acquired_on = models.DateField(_("acquired on"), null=True, blank=True)
    notes = models.CharField(_("notes"), max_length=300, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("copy")
        verbose_name_plural = _("copies")
        ordering = ["registration_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["library", "registration_number"], name="catalog_copy_number_per_library"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(book__isnull=False, issue__isnull=True)
                    | models.Q(book__isnull=True, issue__isnull=False)
                ),
                name="catalog_copy_book_or_issue",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.registration_number:06d} - {self.book or self.issue}"


class ConditionSource(models.TextChoices):
    REGISTERED = "registered", _("Registered")
    MANUAL = "manual", _("Changed by staff")
    PICKUP = "pickup", _("Checked at pickup")
    RETURN = "return", _("Checked at return")


class CopyConditionLog(models.Model):
    """Every condition a copy was found in: at registration, each pickup and return, and
    each change by staff. Shows when a copy got damaged, and on whose loan."""

    copy = models.ForeignKey(Copy, on_delete=models.CASCADE, related_name="condition_log")
    condition = models.CharField(_("condition"), max_length=10, choices=CopyCondition.choices)
    previous = models.CharField(
        _("previous condition"), max_length=10, choices=CopyCondition.choices, blank=True
    )
    source = models.CharField(_("source"), max_length=10, choices=ConditionSource.choices)
    loan = models.ForeignKey(
        "loans.Loan", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    notes = models.CharField(_("notes"), max_length=300, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("copy condition record")
        verbose_name_plural = _("copy condition history")
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"{self.copy}: {self.condition}"
