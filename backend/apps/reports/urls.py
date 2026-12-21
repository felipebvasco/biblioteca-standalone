from django.urls import path

from . import views

lib = "libraries/<int:library_id>/"

urlpatterns = [
    path(f"{lib}dashboard/", views.Dashboard.as_view(), name="dashboard"),
    path(f"{lib}dashboard/overdue/", views.DashboardOverdue.as_view(), name="dashboard-overdue"),
    path(f"{lib}dashboard/export/", views.DashboardExport.as_view(), name="dashboard-export"),
]
