"""Who can do what in the library. Every staff view goes through these checks."""

from django.db.models import QuerySet
from rest_framework.permissions import BasePermission

from apps.accounts.models import User

from .models import Library, LibraryMember, LibraryStaff, StaffRole

STAFF_ROLES = {StaffRole.OWNER, StaffRole.MANAGER, StaffRole.WORKER}
# Dashboard, reports, audit log, LGPD panel and branding: not for workers.
MANAGEMENT_ROLES = {StaffRole.OWNER, StaffRole.MANAGER}


def active_staff_roles(user: User) -> QuerySet[LibraryStaff]:
    return LibraryStaff.objects.filter(user=user, is_active=True)


def active_memberships(user: User) -> QuerySet[LibraryMember]:
    return LibraryMember.objects.filter(user=user, is_active=True)


def has_any_staff_access(user: User) -> bool:
    """Any staff role: used for the stricter session timeout."""
    return bool(user.is_authenticated) and active_staff_roles(user).exists()


def staff_role_in(user: User, library: Library) -> str | None:
    if not user.is_authenticated:
        return None
    staff = active_staff_roles(user).filter(library=library).first()
    return staff.role if staff else None


def is_owner(user: User) -> bool:
    return bool(user.is_authenticated) and (
        active_staff_roles(user).filter(role=StaffRole.OWNER).exists()
    )


class IsOwner(BasePermission):
    """Owners only: Administração, staff accounts, legal documents."""

    def has_permission(self, request, view) -> bool:
        return is_owner(request.user)


class HasLibraryRole(BasePermission):
    """Allows the request if the user's staff role is in view.allowed_roles."""

    def has_permission(self, request, view) -> bool:
        library = view.get_library()
        role = staff_role_in(request.user, library)
        return role is not None and role in view.allowed_roles
