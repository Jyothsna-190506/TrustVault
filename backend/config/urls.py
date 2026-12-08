"""URL configuration for TrustVault backend and single-origin React SPA."""

from django.conf import settings
from django.contrib import admin
from django.db import OperationalError, connection
from django.http import HttpResponse, JsonResponse
from django.urls import include, path, re_path
from django.views import View


def health_check(_request):
    """Liveness and database connectivity check for Render health monitoring."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse(
            {"status": "error", "service": "trustvault-api", "database": "unavailable"},
            status=503,
        )
    return JsonResponse({"status": "ok", "service": "trustvault-api", "database": "ok"})


class SpaIndexView(View):
    """Serves the compiled React SPA entrypoint without intercepting /api/, /admin/, or /static/."""

    http_method_names = ["get", "head"]

    def get(self, _request):
        index_path = settings.FRONTEND_DIST_DIR / "index.html"
        if not index_path.is_file():
            return HttpResponse(
                "Frontend production build not found.",
                status=404,
                content_type="text/plain; charset=utf-8",
            )
        response = HttpResponse(
            index_path.read_bytes(),
            content_type="text/html; charset=utf-8",
        )
        response["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response["X-Content-Type-Options"] = "nosniff"
        return response


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/documents/", include("apps.documents.urls")),
    path("api/shares/", include("apps.sharing.urls")),
    re_path(r"^(?!api/|admin/|static/|assets/).*$", SpaIndexView.as_view(), name="spa-index"),
]
