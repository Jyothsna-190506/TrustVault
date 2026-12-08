"""Production readiness tests: health check, SPA routing, WhiteNoise staticfiles, and DatabaseCache throttling."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

User = get_user_model()


class ProductionConfigurationTests(APITestCase):
    """Verifies health check, single-origin SPA routing, and DatabaseCache throttling."""

    def test_health_check_verifies_database_connectivity(self):
        resp = self.client.get(reverse("health-check"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(
            resp.json(),
            {"status": "ok", "service": "trustvault-api", "database": "ok"},
        )

    def test_spa_routes_serve_index_without_intercepting_api_or_admin(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            dist_dir = Path(tmpdir)
            (dist_dir / "index.html").write_text(
                "<!doctype html><html><body>TrustVault SPA</body></html>",
                encoding="utf-8",
            )
            with override_settings(FRONTEND_DIST_DIR=dist_dir):
                for route in ("/", "/dashboard", "/vault", "/shared-with-me", "/login"):
                    resp = self.client.get(route)
                    self.assertEqual(resp.status_code, status.HTTP_200_OK, route)
                    self.assertIn("TrustVault SPA", resp.content.decode("utf-8"))
                    self.assertEqual(resp["X-Content-Type-Options"], "nosniff")
                    self.assertIn("no-store", resp["Cache-Control"])

                # Unmatched /api/ paths must NOT fall through to SPA index.html
                api_404 = self.client.get("/api/nonexistent-endpoint/")
                self.assertEqual(api_404.status_code, status.HTTP_404_NOT_FOUND)
                self.assertNotIn("TrustVault SPA", api_404.content.decode("utf-8"))

                # /admin/login/ must reach Django Admin, not SPA index.html
                admin_resp = self.client.get("/admin/login/")
                self.assertEqual(admin_resp.status_code, status.HTTP_200_OK)
                self.assertNotIn("TrustVault SPA", admin_resp.content.decode("utf-8"))

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.db.DatabaseCache",
                "LOCATION": "trustvault_cache",
            }
        }
    )
    def test_database_cache_shared_login_throttling_works(self):
        caches["default"].clear()
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get(reverse("auth-csrf")).data["csrfToken"]

        for _ in range(5):
            resp = client.post(
                reverse("auth-login"),
                data={"email": "nobody@example.com", "password": "BadPassword!1"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
            )
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        throttled = client.post(
            reverse("auth-login"),
            data={"email": "nobody@example.com", "password": "BadPassword!1"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        caches["default"].clear()

    def test_production_settings_require_secret_key_and_enforce_secure_flags(self):
        backend_dir = str(settings.BASE_DIR)

        # Missing DJANGO_SECRET_KEY when DJANGO_DEBUG=False must fail closed
        env_missing_secret = os.environ.copy()
        env_missing_secret["DJANGO_DEBUG"] = "False"
        env_missing_secret.pop("DJANGO_SECRET_KEY", None)
        # Prevent python-dotenv from loading local .env by running check script with isolated check
        fail_proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import os, unittest.mock as m; "
                    "m.patch('dotenv.load_dotenv').start(); "
                    "os.environ['DJANGO_DEBUG']='False'; "
                    "os.environ.pop('DJANGO_SECRET_KEY', None); "
                    "import config.settings"
                ),
            ],
            cwd=backend_dir,
            env=env_missing_secret,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(fail_proc.returncode, 0)
        self.assertIn("ImproperlyConfigured", fail_proc.stderr)

        # With DJANGO_DEBUG=False, DJANGO_SECRET_KEY, and RENDER_EXTERNAL_HOSTNAME set
        ok_env = os.environ.copy()
        for key in (
            "SESSION_COOKIE_SECURE",
            "CSRF_COOKIE_SECURE",
            "SECURE_SSL_REDIRECT",
            "REDIS_URL",
            "DJANGO_ALLOWED_HOSTS",
            "CORS_ALLOWED_ORIGINS",
            "CSRF_TRUSTED_ORIGINS",
        ):
            ok_env.pop(key, None)

        ok_proc = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import os, unittest.mock as m; "
                    "m.patch('dotenv.load_dotenv').start(); "
                    "os.environ['DJANGO_DEBUG']='False'; "
                    "os.environ['DJANGO_SECRET_KEY']='test-prod-secret-key-at-least-50-chars-long-xyz123'; "
                    "os.environ['RENDER_EXTERNAL_HOSTNAME']='trustvault.onrender.com'; "
                    "import config.settings as s; "
                    "assert s.DEBUG is False; "
                    "assert s.SESSION_COOKIE_SECURE is True; "
                    "assert s.CSRF_COOKIE_SECURE is True; "
                    "assert s.SESSION_COOKIE_HTTPONLY is True; "
                    "assert s.SESSION_COOKIE_SAMESITE == 'Lax'; "
                    "assert s.SECURE_SSL_REDIRECT is True; "
                    "assert 'trustvault.onrender.com' in s.ALLOWED_HOSTS; "
                    "assert 'https://trustvault.onrender.com' in s.CSRF_TRUSTED_ORIGINS; "
                    "assert s.CORS_ALLOWED_ORIGINS == []; "
                    "assert s.SESSION_COOKIE_DOMAIN is None; "
                    "assert s.CSRF_COOKIE_DOMAIN is None; "
                    "assert s.CACHES['default']['BACKEND'] == 'django.core.cache.backends.db.DatabaseCache'; "
                    "print('PROD_SETTINGS_OK')"
                ),
            ],
            cwd=backend_dir,
            env=ok_env,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok_proc.returncode, 0, ok_proc.stderr)
        self.assertIn("PROD_SETTINGS_OK", ok_proc.stdout)

    def test_whitenoise_serves_static_and_frontend_assets(self):
        assets_dir = settings.FRONTEND_DIST_DIR / "assets"
        if assets_dir.is_dir():
            js_files = list(assets_dir.glob("*.js"))
            self.assertTrue(len(js_files) >= 1)
            asset_resp = self.client.get(f"/assets/{js_files[0].name}")
            self.assertEqual(asset_resp.status_code, status.HTTP_200_OK)

        admin_css = Path(settings.STATIC_ROOT) / "admin" / "css" / "base.css"
        if admin_css.is_file():
            static_resp = self.client.get("/static/admin/css/base.css")
            self.assertEqual(static_resp.status_code, status.HTTP_200_OK)

    @override_settings(
        ALLOWED_HOSTS=["trustvault-api.onrender.com", "testserver"],
        CSRF_TRUSTED_ORIGINS=[
            "https://trustvault-ui.vercel.app",
            "https://trustvault-api.onrender.com",
        ],
        CORS_ALLOWED_ORIGINS=[],
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    )
    def test_vercel_proxy_session_csrf_and_no_cache_flow(self):
        User.objects.create_user(
            email="verceluser@example.com",
            full_name="Vercel Proxy User",
            password="StrongPassword!123",
        )
        client = APIClient(enforce_csrf_checks=True)
        proxy_headers = {
            "HTTP_HOST": "trustvault-api.onrender.com",
            "HTTP_ORIGIN": "https://trustvault-ui.vercel.app",
            "HTTP_REFERER": "https://trustvault-ui.vercel.app/login",
            "HTTP_X_FORWARDED_PROTO": "https",
        }

        csrf_resp = client.get(reverse("auth-csrf"), **proxy_headers)
        self.assertEqual(csrf_resp.status_code, status.HTTP_200_OK)
        self.assertIn("no-store", csrf_resp["Cache-Control"])
        self.assertIn("private", csrf_resp["Cache-Control"])
        self.assertNotIn("Access-Control-Allow-Origin", csrf_resp)
        csrf_token = csrf_resp.data["csrfToken"]
        self.assertEqual(csrf_resp.cookies["csrftoken"]["domain"], "")

        # Untrusted origin mimicking another Vercel tenant must be rejected by CSRF
        bad_login = client.post(
            reverse("auth-login"),
            data={"email": "verceluser@example.com", "password": "StrongPassword!123"},
            format="json",
            HTTP_HOST="trustvault-api.onrender.com",
            HTTP_ORIGIN="https://attacker-app.vercel.app",
            HTTP_REFERER="https://attacker-app.vercel.app/login",
            HTTP_X_FORWARDED_PROTO="https",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(bad_login.status_code, status.HTTP_403_FORBIDDEN)

        # Trusted Vercel origin succeeds with valid CSRF token
        login_resp = client.post(
            reverse("auth-login"),
            data={"email": "verceluser@example.com", "password": "StrongPassword!123"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
            **proxy_headers,
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        self.assertIn("no-store", login_resp["Cache-Control"])
        session_cookie = login_resp.cookies["sessionid"]
        self.assertEqual(session_cookie["domain"], "")
        self.assertTrue(session_cookie["httponly"])
        self.assertEqual(session_cookie["samesite"], "Lax")

        # Session persists across subsequent proxied requests
        me_resp = client.get(reverse("auth-me"), **proxy_headers)
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(me_resp.data["email"], "verceluser@example.com")
        self.assertIn("no-store", me_resp["Cache-Control"])

        # Refresh CSRF token after login rotation and verify logout invalidates session
        post_login_csrf = client.get(reverse("auth-csrf"), **proxy_headers).data["csrfToken"]
        logout_resp = client.post(
            reverse("auth-logout"),
            format="json",
            HTTP_X_CSRFTOKEN=post_login_csrf,
            **proxy_headers,
        )
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        after_logout = client.get(reverse("auth-me"), **proxy_headers)
        self.assertIn(
            after_logout.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )
