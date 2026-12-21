from django.urls import path

from . import views

lib = "library/privacy/"

urlpatterns = [
    # Anyone (DPO); logged-in people: their requests
    path(lib, views.LibraryPrivacy.as_view(), name="library-privacy"),
    path(f"{lib}requests/", views.MyRequests.as_view(), name="privacy-my-requests"),
    # Owners and managers
    path(f"{lib}manage/requests/", views.StaffRequestList.as_view(), name="privacy-requests"),
    path(
        f"{lib}manage/requests/<int:pk>/",
        views.StaffRequestDetail.as_view(),
        name="privacy-request",
    ),
    path(
        f"{lib}manage/requests/<int:pk>/status/",
        views.StaffRequestStatus.as_view(),
        name="privacy-request-status",
    ),
    path(f"{lib}manage/dpo/", views.StaffDpo.as_view(), name="privacy-dpo"),
]
