"""Automated security and functional tests for accounts and audit logging."""

import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import GENESIS_HASH, AuditLog

User = get_user_model()

STRONG_PASSWORD = "TrustVault!Test#2026"


class AuthSecurityTests(APITestCase):
    """Covers registration, login, session rotation, CSRF, logout, profile updates, and audit logs."""

    def setUp(self):
        cache.clear()
        self.csrf_url = reverse("auth-csrf")
        self.register_url = reverse("auth-register")
        self.login_url = reverse("auth-login")
        self.logout_url = reverse("auth-logout")
        self.me_url = reverse("auth-me")

    def _csrf_client(self) -> tuple[APIClient, str]:
        client = APIClient(enforce_csrf_checks=True)
        resp = client.get(self.csrf_url)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        token = resp.data["csrfToken"]
        return client, token

    def _register_user(
        self,
        email: str = "alice@example.com",
        password: str = STRONG_PASSWORD,
        full_name: str = "Alice Example",
    ):
        client, csrf = self._csrf_client()
        return client.post(
            self.register_url,
            data={
                "full_name": full_name,
                "email": email,
                "password": password,
                "password_confirm": password,
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )

    # ------------------------------------------------------------------
    # Registration tests
    # ------------------------------------------------------------------

    def test_successful_registration_normalizes_email_and_hashes_password(self):
        resp = self._register_user(email="  Alice.Smith@Example.COM ", full_name="  Alice Smith ")
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        user = User.objects.get(email="alice.smith@example.com")
        self.assertEqual(user.full_name, "Alice Smith")
        self.assertNotEqual(user.password, STRONG_PASSWORD)
        self.assertTrue(user.check_password(STRONG_PASSWORD))
        self.assertTrue(user.password.startswith("pbkdf2_"))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertNotIn("password", resp.data["user"])

    def test_duplicate_email_rejected_case_insensitively(self):
        first = self._register_user(email="alice@example.com")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)

        dup = self._register_user(email="ALICE@example.com")
        self.assertEqual(dup.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", dup.data)
        self.assertEqual(User.objects.count(), 1)

    def test_invalid_email_rejected(self):
        resp = self._register_user(email="not-an-email")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("email", resp.data)
        self.assertEqual(User.objects.count(), 0)

    def test_weak_password_and_mismatch_rejected(self):
        client, csrf = self._csrf_client()

        for weak_pw in ("short", "1234567890", "password123", "AliceExample2026"):
            resp = client.post(
                self.register_url,
                data={
                    "full_name": "Alice Example",
                    "email": "alice@example.com",
                    "password": weak_pw,
                    "password_confirm": weak_pw,
                },
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn("password", resp.data)

        mismatch = client.post(
            self.register_url,
            data={
                "full_name": "Alice Example",
                "email": "alice@example.com",
                "password": STRONG_PASSWORD,
                "password_confirm": STRONG_PASSWORD + "x",
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password_confirm", mismatch.data)
        self.assertEqual(User.objects.count(), 0)

    def test_registration_prevents_privilege_escalation(self):
        client, csrf = self._csrf_client()
        resp = client.post(
            self.register_url,
            data={
                "full_name": "Attacker",
                "email": "attacker@example.com",
                "password": STRONG_PASSWORD,
                "password_confirm": STRONG_PASSWORD,
                "is_staff": True,
                "is_superuser": True,
                "is_active": False,
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="attacker@example.com")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.is_active)

    # ------------------------------------------------------------------
    # Authentication, session, CSRF, and profile tests
    # ------------------------------------------------------------------

    def test_successful_login_creates_server_session_and_secure_cookie_settings(self):
        self._register_user(email="bob@example.com")
        client, csrf = self._csrf_client()

        resp = client.post(
            self.login_url,
            data={"email": "  BOB@Example.com ", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["user"]["email"], "bob@example.com")
        self.assertNotIn("sessionid", resp.data)
        self.assertNotIn("token", resp.data)

        session_cookie = resp.cookies.get(settings.SESSION_COOKIE_NAME)
        self.assertIsNotNone(session_cookie)
        self.assertTrue(session_cookie["httponly"])
        self.assertEqual(session_cookie["samesite"], "Lax")
        self.assertTrue(Session.objects.filter(session_key=session_cookie.value).exists())

    def test_incorrect_password_and_unknown_email_return_identical_generic_error(self):
        self._register_user(email="bob@example.com")
        client, csrf = self._csrf_client()

        wrong_pw = client.post(
            self.login_url,
            data={"email": "bob@example.com", "password": "WrongPassword!999"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        unknown = client.post(
            self.login_url,
            data={"email": "nobody@example.com", "password": "WrongPassword!999"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )

        self.assertEqual(wrong_pw.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(unknown.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(wrong_pw.data, unknown.data)
        self.assertEqual(wrong_pw.data["detail"], "Invalid email or password.")

    def test_session_rotates_after_login_and_deletes_prior_session(self):
        self._register_user(email="bob@example.com")
        client, csrf = self._csrf_client()

        # Establish an initial anonymous session before logging in
        session = client.session
        session["pre_login_marker"] = "anon"
        session.save()
        pre_login_key = session.session_key
        self.assertTrue(Session.objects.filter(session_key=pre_login_key).exists())

        login_resp = client.post(
            self.login_url,
            data={"email": "bob@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        first_auth_key = client.session.session_key
        self.assertIsNotNone(first_auth_key)
        self.assertNotEqual(first_auth_key, pre_login_key)
        self.assertFalse(Session.objects.filter(session_key=pre_login_key).exists())

        # Refresh CSRF token after login (since login rotates CSRF token) and log in again
        new_csrf = client.get(self.csrf_url).data["csrfToken"]
        relogin_resp = client.post(
            self.login_url,
            data={"email": "bob@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=new_csrf,
        )
        self.assertEqual(relogin_resp.status_code, status.HTTP_200_OK)
        second_auth_key = client.session.session_key
        self.assertNotEqual(second_auth_key, first_auth_key)
        self.assertFalse(Session.objects.filter(session_key=first_auth_key).exists())

    def test_csrf_enforced_on_register_login_logout_and_profile_patch(self):
        self._register_user(email="carol@example.com")
        client = APIClient(enforce_csrf_checks=True)

        # Unauthenticated POSTs without CSRF token must be rejected
        reg_no_csrf = client.post(
            self.register_url,
            data={
                "full_name": "Test",
                "email": "new@example.com",
                "password": STRONG_PASSWORD,
                "password_confirm": STRONG_PASSWORD,
            },
            format="json",
        )
        self.assertEqual(reg_no_csrf.status_code, status.HTTP_403_FORBIDDEN)

        login_no_csrf = client.post(
            self.login_url,
            data={"email": "carol@example.com", "password": STRONG_PASSWORD},
            format="json",
        )
        self.assertEqual(login_no_csrf.status_code, status.HTTP_403_FORBIDDEN)

        # Obtain CSRF cookie and log in
        csrf = client.get(self.csrf_url).data["csrfToken"]
        login_ok = client.post(
            self.login_url,
            data={"email": "carol@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_ok.status_code, status.HTTP_200_OK)

        # Authenticated PATCH & POST without CSRF token must be rejected
        patch_no_csrf = client.patch(
            self.me_url,
            data={"full_name": "Carol Updated"},
            format="json",
        )
        self.assertEqual(patch_no_csrf.status_code, status.HTTP_403_FORBIDDEN)

        logout_no_csrf = client.post(self.logout_url, format="json")
        self.assertEqual(logout_no_csrf.status_code, status.HTTP_403_FORBIDDEN)

    def test_logout_destroys_session_and_blocks_protected_endpoints(self):
        self._register_user(email="dave@example.com")
        client, csrf = self._csrf_client()

        client.post(
            self.login_url,
            data={"email": "dave@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        active_key = client.session.session_key
        self.assertTrue(Session.objects.filter(session_key=active_key).exists())

        me_before = client.get(self.me_url)
        self.assertEqual(me_before.status_code, status.HTTP_200_OK)

        csrf_after_login = client.get(self.csrf_url).data["csrfToken"]
        logout_resp = client.post(self.logout_url, format="json", HTTP_X_CSRFTOKEN=csrf_after_login)
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)
        self.assertFalse(Session.objects.filter(session_key=active_key).exists())

        me_after = client.get(self.me_url)
        self.assertEqual(me_after.status_code, status.HTTP_403_FORBIDDEN)

    def test_unauthenticated_access_rejected(self):
        client = APIClient(enforce_csrf_checks=True)
        self.assertEqual(client.get(self.me_url).status_code, status.HTTP_403_FORBIDDEN)

        csrf = client.get(self.csrf_url).data["csrfToken"]
        self.assertEqual(
            client.patch(self.me_url, data={"full_name": "X"}, format="json", HTTP_X_CSRFTOKEN=csrf).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            client.post(self.logout_url, format="json", HTTP_X_CSRFTOKEN=csrf).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_profile_update_only_updates_full_name_and_blocks_privilege_escalation(self):
        self._register_user(email="eve@example.com", full_name="Eve Original")
        client, csrf = self._csrf_client()
        client.post(
            self.login_url,
            data={"email": "eve@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )

        csrf_after_login = client.get(self.csrf_url).data["csrfToken"]
        patch_resp = client.patch(
            self.me_url,
            data={
                "full_name": "Eve Updated",
                "email": "hijacked@example.com",
                "is_staff": True,
                "is_superuser": True,
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_after_login,
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["full_name"], "Eve Updated")
        self.assertEqual(patch_resp.data["email"], "eve@example.com")
        self.assertFalse(patch_resp.data["is_staff"])

        user = User.objects.get(email="eve@example.com")
        self.assertEqual(user.full_name, "Eve Updated")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_login_throttling_blocks_excessive_attempts(self):
        client, csrf = self._csrf_client()
        for _ in range(5):
            resp = client.post(
                self.login_url,
                data={"email": "nobody@example.com", "password": "BadPassword!1"},
                format="json",
                HTTP_X_CSRFTOKEN=csrf,
            )
            self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)

        throttled = client.post(
            self.login_url,
            data={"email": "nobody@example.com", "password": "BadPassword!1"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(throttled.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    # ------------------------------------------------------------------
    # Audit logging tests
    # ------------------------------------------------------------------

    def test_audit_logs_recorded_once_with_valid_hash_chain_and_no_secrets(self):
        # 1. Register
        reg_resp = self._register_user(email="audit@example.com", full_name="Audit User")
        self.assertEqual(reg_resp.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email="audit@example.com")

        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.USER_REGISTERED).count(), 1)

        # 2. Failed login
        client, csrf = self._csrf_client()
        bad_pw = "SecretAttempt!999"
        fail_resp = client.post(
            self.login_url,
            data={"email": "audit@example.com", "password": bad_pw},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(fail_resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.LOGIN_FAILED).count(), 1)

        # 3. Successful login
        ok_resp = client.post(
            self.login_url,
            data={"email": "audit@example.com", "password": STRONG_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(ok_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.USER_LOGIN).count(), 1)

        # 4. Logout
        csrf_after_login = client.get(self.csrf_url).data["csrfToken"]
        out_resp = client.post(self.logout_url, format="json", HTTP_X_CSRFTOKEN=csrf_after_login)
        self.assertEqual(out_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(AuditLog.objects.filter(action=AuditLog.Action.USER_LOGOUT).count(), 1)

        # Verify total count, actors, hash chain integrity, and zero secret leakage
        logs = list(AuditLog.objects.order_by("id"))
        self.assertEqual(len(logs), 4)
        self.assertEqual(
            [entry.action for entry in logs],
            [
                AuditLog.Action.USER_REGISTERED,
                AuditLog.Action.LOGIN_FAILED,
                AuditLog.Action.USER_LOGIN,
                AuditLog.Action.USER_LOGOUT,
            ],
        )

        expected_prev = GENESIS_HASH
        for entry in logs:
            self.assertEqual(entry.actor_id, user.id)
            self.assertEqual(entry.previous_hash, expected_prev)
            self.assertTrue(entry.verify_entry_hash())
            serialized_meta = json.dumps(entry.metadata)
            self.assertNotIn(STRONG_PASSWORD, serialized_meta)
            self.assertNotIn(bad_pw, serialized_meta)
            self.assertNotIn("session", serialized_meta.replace('"method": "session"', ""))
            expected_prev = entry.entry_hash
