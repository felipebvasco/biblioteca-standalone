from django.contrib import admin

from .models import Book, Copy, Genre, Issue, Magazine


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    list_display = ["name_pt", "name_en", "library", "is_active"]
    list_filter = ["is_active"]


class CopyInline(admin.TabularInline):
    model = Copy
    extra = 0
    fields = ["registration_number", "condition", "acquisition", "acquired_on", "is_active"]
    readonly_fields = ["registration_number"]
    can_delete = False


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ["title", "authors", "library", "isbn", "age_rating", "is_active"]
    list_filter = ["library", "age_rating", "is_active"]
    search_fields = ["title", "authors", "isbn"]
    inlines = [CopyInline]
    filter_horizontal = ["genres"]


class IssueInline(admin.TabularInline):
    model = Issue
    extra = 0
    fields = ["number", "year", "month", "headline", "is_active"]
    can_delete = False


@admin.register(Magazine)
class MagazineAdmin(admin.ModelAdmin):
    list_display = ["title", "publisher", "library", "issn", "age_rating", "is_active"]
    list_filter = ["library", "age_rating", "is_active"]
    search_fields = ["title", "publisher", "issn"]
    inlines = [IssueInline]
    filter_horizontal = ["genres"]


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ["magazine", "number", "year", "month", "is_active"]
    list_filter = ["magazine__library", "is_active"]
    search_fields = ["magazine__title", "number", "headline"]
    inlines = [CopyInline]
