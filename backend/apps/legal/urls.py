from django.urls import path

from . import views

urlpatterns = [
    path("legal/documents/", views.CurrentDocuments.as_view(), name="legal-documents"),
    path("legal/documents/<str:kind>/", views.CurrentDocument.as_view(), name="legal-document"),
    path("legal/accept/", views.AcceptDocuments.as_view(), name="legal-accept"),
    path("library/legal/", views.OwnerDocuments.as_view(), name="owner-legal"),
]
