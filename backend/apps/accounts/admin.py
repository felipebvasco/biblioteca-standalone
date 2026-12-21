from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.translation import gettext_lazy as _

from .forms import UserChangeAdminForm, UserCreationAdminForm
from .models import Guardian, User


class GuardianInline(admin.StackedInline):
    model = Guardian
    extra = 0
    can_delete = False


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    inlines = [GuardianInline]
    form = UserChangeAdminForm
    add_form = UserCreationAdminForm
    ordering = ["full_name"]
    list_display = ["full_name", "cpf", "email", "email_verified_at", "is_active", "is_staff"]
    list_filter = ["is_active", "is_staff", "is_superuser"]
    search_fields = ["full_name", "cpf", "email"]
    fieldsets = [
        (None, {"fields": ["cpf", "password"]}),
        (_("Personal data"), {"fields": ["full_name", "email", "birth_date", "phone"]}),
        (
            _("Address"),
            {"fields": ["cep", "street", "number", "complement", "neighborhood", "city", "state"]},
        ),
        (
            _("Status"),
            {"fields": ["is_active", "email_verified_at", "is_staff", "is_superuser", "groups"]},
        ),
        (_("Dates"), {"fields": ["last_login", "date_joined"]}),
    ]
    add_fieldsets = [
        (
            None,
            {
                "classes": ["wide"],
                "fields": ["cpf", "full_name", "email", "password1", "password2"],
            },
        ),
    ]
