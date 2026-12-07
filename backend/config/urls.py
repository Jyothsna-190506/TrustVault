"""URL configuration for TrustVault backend."""

from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def health_check(_request):
    """Minimal liveness probe endpoint."""
    return JsonResponse({"status": "ok", "service": "trustvault-api"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/documents/", include("apps.documents.urls")),
    path("api/shares/", include("apps.sharing.urls")),
]
