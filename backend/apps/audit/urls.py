from django.urls import path

from . import views

lib = "libraries/<int:library_id>/"

urlpatterns = [
    path(f"{lib}audit/", views.LibraryAuditLog.as_view(), name="library-audit"),
    path(f"{lib}audit/options/", views.LibraryAuditOptions.as_view(), name="library-audit-options"),
    path("platform/audit/", views.PlatformAuditLog.as_view(), name="platform-audit"),
    path(
        "platform/audit/options/",
        views.PlatformAuditOptions.as_view(),
        name="platform-audit-options",
    ),
]
