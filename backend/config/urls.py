from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.core.urls")),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/", include("apps.libraries.urls")),
    path("api/", include("apps.legal.urls")),
    path("api/", include("apps.catalog.urls")),
    path("api/", include("apps.loans.urls")),
    path("api/", include("apps.fines.urls")),
    path("api/", include("apps.reports.urls")),
    path("api/", include("apps.audit.urls")),
    path("api/", include("apps.privacy.urls")),
]

# Uploaded files (book covers) in development. In production the web server serves them.
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
