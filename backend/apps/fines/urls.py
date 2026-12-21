from django.urls import path

from . import views

lib = "libraries/<int:library_id>/"

urlpatterns = [
    path("fines/", views.MyFines.as_view(), name="my-fines"),
    path("fines/<int:fine_id>/pay-online/", views.PayOnline.as_view(), name="fine-pay-online"),
    path(f"{lib}fines/", views.LibraryFines.as_view(), name="library-fines"),
    path(
        f"{lib}fines/<int:fine_id>/confirm/",
        views.StaffFineAction.as_view(action="confirm"),
        name="fine-confirm",
    ),
    path(
        f"{lib}fines/<int:fine_id>/pay/",
        views.StaffFineAction.as_view(action="pay"),
        name="fine-pay",
    ),
    path(
        f"{lib}fines/<int:fine_id>/waive/",
        views.StaffFineAction.as_view(action="waive"),
        name="fine-waive",
    ),
]
