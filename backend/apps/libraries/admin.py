from django.contrib import admin

from .models import (
    Library,
    LibraryCard,
    LibraryMember,
    LibraryStaff,
    MemberBlock,
    MembershipRequest,
)


@admin.register(Library)
class LibraryAdmin(admin.ModelAdmin):
    list_display = ["name", "cnpj", "city", "state", "is_active"]
    list_filter = ["is_active", "state"]
    search_fields = ["name", "cnpj", "city"]
    # The look changes only through the app: it re-encodes the logo and audits each change.
    readonly_fields = ["display_name", "primary_color", "logo"]


@admin.register(LibraryStaff)
class LibraryStaffAdmin(admin.ModelAdmin):
    list_display = ["user", "library", "role", "is_active"]
    list_filter = ["role", "is_active"]
    search_fields = ["user__full_name", "user__cpf", "library__name"]
    raw_id_fields = ["user", "library"]


@admin.register(LibraryMember)
class LibraryMemberAdmin(admin.ModelAdmin):
    list_display = ["user", "library", "is_active", "joined_at"]
    list_filter = ["is_active"]
    search_fields = ["user__full_name", "user__cpf", "library__name"]
    raw_id_fields = ["user", "library"]


@admin.register(MembershipRequest)
class MembershipRequestAdmin(admin.ModelAdmin):
    list_display = ["user", "library", "status", "created_at", "decided_by", "decided_at"]
    list_filter = ["status"]
    search_fields = ["user__full_name", "user__cpf", "library__name"]
    raw_id_fields = ["user", "library", "decided_by"]


@admin.register(MemberBlock)
class MemberBlockAdmin(admin.ModelAdmin):
    list_display = ["user", "library", "ends_on", "created_at", "lifted_at"]
    search_fields = ["user__full_name", "user__cpf", "library__name"]
    raw_id_fields = ["user", "library", "created_by", "lifted_by"]


@admin.register(LibraryCard)
class LibraryCardAdmin(admin.ModelAdmin):
    list_display = ["number", "user", "library", "created_at", "revoked_at"]
    search_fields = ["number", "user__full_name", "library__name"]
    raw_id_fields = ["user", "library", "created_by"]
    list_filter = ["library"]
