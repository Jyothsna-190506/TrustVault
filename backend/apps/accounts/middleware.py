"""Middleware ensuring API responses are never cached by CDNs or browsers."""


class ApiNoCacheMiddleware:
    """Apply strict no-store cache headers to all /api/ responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/api/"):
            response.headers.setdefault(
                "Cache-Control",
                "private, no-store, no-cache, must-revalidate, max-age=0",
            )
            response.headers.setdefault("Pragma", "no-cache")
        return response
