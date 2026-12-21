from django.urls import path

from . import views

lib = "library/"

urlpatterns = [
    path(f"{lib}audit/", views.LibraryAuditLog.as_view(), name="library-audit"),
    path(f"{lib}audit/options/", views.LibraryAuditOptions.as_view(), name="library-audit-options"),
]
