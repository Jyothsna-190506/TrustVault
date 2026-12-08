"""Phase 5 security-hardening regression, IDOR, storage isolation, audit, and concurrency tests."""

import json
import threading
import uuid
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.test import RequestFactory, TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit.admin import AuditLogAdmin
from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.documents.serializers import DocumentMetadataSerializer
from apps.documents.storage import StorageConfigurationError, SupabaseStorageService
from apps.documents.tests import FakeStorageService, PDF_BYTES
from apps.sharing.models import DocumentShare

User = get_user_model()

TEST_PASSWORD = "TrustVault!Phase5#2026"


class Phase5SecurityHardeningTests(APITestCase):
    """Regression suite covering Tasks 1-4 and 6-7."""

    def setUp(self):
        cache.clear()
        self.fake_storage = FakeStorageService(bucket="private-vault-bucket")
        self.storage_patcher = patch(
            "apps.documents.views.get_storage_service",
            side_effect=lambda: self.fake_storage,
        )
        self.storage_patcher.start()
        self.addCleanup(self.storage_patcher.stop)

        self.owner = User.objects.create_user(
            email="owner5@example.com",
            password=TEST_PASSWORD,
            full_name="Owner Five",
        )
        self.recipient = User.objects.create_user(
            email="recipient5@example.com",
            password=TEST_PASSWORD,
            full_name="Recipient Five",
        )
        self.attacker = User.objects.create_user(
            email="attacker5@example.com",
            password=TEST_PASSWORD,
            full_name="Attacker Five",
        )

    def _login_client(self, user) -> tuple[APIClient, str]:
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get(reverse("auth-csrf")).data["csrfToken"]
        resp = client.post(
            reverse("auth-login"),
            data={"email": user.email, "password": TEST_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        rotated_csrf = client.get(reverse("auth-csrf")).data["csrfToken"]
        return client, rotated_csrf

    def _upload_doc(self, client: APIClient, csrf: str, title: str = "Confidential") -> str:
        resp = client.post(
            reverse("document-upload"),
            data={
                "title": title,
                "file": SimpleUploadedFile("secret.pdf", PDF_BYTES, content_type="application/pdf"),
            },
            format="multipart",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        return resp.data["id"]

    def _share(self, client: APIClient, csrf: str, doc_id: str, email: str, perm: str):
        return client.post(
            reverse("document-shares", kwargs={"document_id": doc_id}),
            data={"recipient_email": email, "permission": perm},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )

    # ------------------------------------------------------------------
    # Task 1: Immediate revocation across sessions & cached URLs
    # ------------------------------------------------------------------

    def test_revocation_blocks_known_urls_and_survives_logout_relogin(self):
        owner_client, owner_csrf = self._login_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_id = self._share(
            owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD"
        ).data["id"]

        rec_client, rec_csrf = self._login_client(self.recipient)
        known_meta_url = reverse("document-detail", kwargs={"document_id": doc_id})
        known_view_url = reverse("document-content", kwargs={"document_id": doc_id})
        known_dl_url = reverse("document-download", kwargs={"document_id": doc_id})

        # Confirm access before revocation
        self.assertEqual(rec_client.get(known_meta_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(known_view_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(known_dl_url).status_code, status.HTTP_200_OK)

        # Revoke share
        self.assertEqual(
            owner_client.delete(
                reverse("share-detail", kwargs={"share_id": share_id}),
                HTTP_X_CSRFTOKEN=owner_csrf,
            ).status_code,
            status.HTTP_200_OK,
        )

        # Immediately blocked in active session
        self.assertEqual(rec_client.get(known_meta_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(rec_client.get(known_view_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(rec_client.get(known_dl_url).status_code, status.HTTP_404_NOT_FOUND)

        # Logout and log back in as recipient -> still blocked
        self.assertEqual(
            rec_client.post(reverse("auth-logout"), HTTP_X_CSRFTOKEN=rec_csrf).status_code,
            status.HTTP_200_OK,
        )
        cache.clear()
        fresh_rec_client, _ = self._login_client(self.recipient)
        self.assertEqual(
            fresh_rec_client.get(reverse("document-shared-with-me")).data["count"],
            0,
        )
        self.assertEqual(fresh_rec_client.get(known_meta_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(fresh_rec_client.get(known_view_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(fresh_rec_client.get(known_dl_url).status_code, status.HTTP_404_NOT_FOUND)

    # ------------------------------------------------------------------
    # Task 2: Full permission lifecycle transitions
    # ------------------------------------------------------------------

    def test_all_permission_state_transitions_enforced_immediately(self):
        owner_client, owner_csrf = self._login_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)

        rec_client, _ = self._login_client(self.recipient)
        meta_url = reverse("document-detail", kwargs={"document_id": doc_id})
        view_url = reverse("document-content", kwargs={"document_id": doc_id})
        dl_url = reverse("document-download", kwargs={"document_id": doc_id})

        # Grant VIEW
        share_1 = self._share(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW").data["id"]
        share_1_url = reverse("share-detail", kwargs={"share_id": share_1})
        self.assertEqual(rec_client.get(view_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_403_FORBIDDEN)

        # 1. VIEW -> DOWNLOAD
        self.assertEqual(
            owner_client.patch(
                share_1_url, data={"permission": "DOWNLOAD"}, format="json", HTTP_X_CSRFTOKEN=owner_csrf
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_200_OK)

        # 2. DOWNLOAD -> VIEW
        self.assertEqual(
            owner_client.patch(
                share_1_url, data={"permission": "VIEW"}, format="json", HTTP_X_CSRFTOKEN=owner_csrf
            ).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(rec_client.get(view_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            rec_client.get(f"{view_url}?download=true").status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # 4. VIEW -> REVOKED
        self.assertEqual(
            owner_client.delete(share_1_url, HTTP_X_CSRFTOKEN=owner_csrf).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(rec_client.get(meta_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(rec_client.get(view_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_404_NOT_FOUND)

        # 5. REVOKED -> newly granted VIEW
        share_2 = self._share(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW").data["id"]
        self.assertEqual(rec_client.get(view_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_403_FORBIDDEN)

        # Upgrade share_2 to DOWNLOAD, then 3. DOWNLOAD -> REVOKED
        share_2_url = reverse("share-detail", kwargs={"share_id": share_2})
        owner_client.patch(
            share_2_url, data={"permission": "DOWNLOAD"}, format="json", HTTP_X_CSRFTOKEN=owner_csrf
        )
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_200_OK)
        owner_client.delete(share_2_url, HTTP_X_CSRFTOKEN=owner_csrf)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_404_NOT_FOUND)

        # 6. REVOKED -> newly granted DOWNLOAD
        share_3 = self._share(
            owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD"
        ).data["id"]
        self.assertNotEqual(share_3, share_2)
        self.assertEqual(rec_client.get(meta_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(view_url).status_code, status.HTTP_200_OK)
        self.assertEqual(rec_client.get(dl_url).status_code, status.HTTP_200_OK)

    # ------------------------------------------------------------------
    # Task 3: IDOR & non-disclosing responses
    # ------------------------------------------------------------------

    def test_idor_and_non_disclosing_responses_across_all_endpoints(self):
        owner_client, owner_csrf = self._login_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_id = self._share(
            owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW"
        ).data["id"]

        attacker_client, attacker_csrf = self._login_client(self.attacker)
        random_uuid = str(uuid.uuid4())

        # Unrelated attacker gets identical 404 responses for existing doc UUID vs random UUID
        for target_id in (doc_id, random_uuid):
            self.assertEqual(
                attacker_client.get(
                    reverse("document-detail", kwargs={"document_id": target_id})
                ).status_code,
                status.HTTP_404_NOT_FOUND,
            )
            self.assertEqual(
                attacker_client.get(
                    reverse("document-content", kwargs={"document_id": target_id})
                ).status_code,
                status.HTTP_404_NOT_FOUND,
            )
            self.assertEqual(
                attacker_client.get(
                    reverse("document-download", kwargs={"document_id": target_id})
                ).status_code,
                status.HTTP_404_NOT_FOUND,
            )
            self.assertEqual(
                attacker_client.delete(
                    reverse("document-detail", kwargs={"document_id": target_id}),
                    HTTP_X_CSRFTOKEN=attacker_csrf,
                ).status_code,
                status.HTTP_404_NOT_FOUND,
            )
            self.assertEqual(
                attacker_client.post(
                    reverse("document-shares", kwargs={"document_id": target_id}),
                    data={"recipient_email": self.attacker.email, "permission": "DOWNLOAD"},
                    format="json",
                    HTTP_X_CSRFTOKEN=attacker_csrf,
                ).status_code,
                status.HTTP_404_NOT_FOUND,
            )

        # Document metadata cannot be modified via PATCH/PUT
        self.assertEqual(
            attacker_client.patch(
                reverse("document-detail", kwargs={"document_id": doc_id}),
                data={"title": "Hacked"},
                format="json",
                HTTP_X_CSRFTOKEN=attacker_csrf,
            ).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            owner_client.patch(
                reverse("document-detail", kwargs={"document_id": doc_id}),
                data={"title": "Hacked"},
                format="json",
                HTTP_X_CSRFTOKEN=owner_csrf,
            ).status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

        # Attacker cannot modify or revoke owner's share ID
        self.assertEqual(
            attacker_client.patch(
                reverse("share-detail", kwargs={"share_id": share_id}),
                data={"permission": "DOWNLOAD"},
                format="json",
                HTTP_X_CSRFTOKEN=attacker_csrf,
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            attacker_client.delete(
                reverse("share-detail", kwargs={"share_id": share_id}),
                HTTP_X_CSRFTOKEN=attacker_csrf,
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )

    # ------------------------------------------------------------------
    # Task 4: Storage URL security & authorization-before-storage order
    # ------------------------------------------------------------------

    def test_storage_authorization_runs_before_fetch_and_no_urls_or_keys_exposed(self):
        owner_client, owner_csrf = self._login_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        self._share(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")

        # Missing storage credentials fail closed
        with self.assertRaises(StorageConfigurationError):
            SupabaseStorageService(url="", service_role_key="", bucket="")

        rec_client, _ = self._login_client(self.recipient)
        attacker_client, _ = self._login_client(self.attacker)

        with patch.object(
            self.fake_storage, "download_bytes", wraps=self.fake_storage.download_bytes
        ) as spy_download:
            # Denied download and unauthorized access must NEVER touch storage
            self.assertEqual(
                rec_client.get(reverse("document-download", kwargs={"document_id": doc_id})).status_code,
                status.HTTP_403_FORBIDDEN,
            )
            self.assertEqual(
                attacker_client.get(reverse("document-content", kwargs={"document_id": doc_id})).status_code,
                status.HTTP_404_NOT_FOUND,
            )
            self.assertEqual(spy_download.call_count, 0)

        # Responses never contain bucket, storage_path, signed URLs, or service keys
        list_resp = owner_client.get(reverse("document-list"))
        shared_resp = rec_client.get(reverse("document-shared-with-me"))
        for payload in (list_resp.data, shared_resp.data):
            serialized = json.dumps(payload)
            self.assertNotIn("private-vault-bucket", serialized)
            self.assertNotIn("storage_path", serialized)
            self.assertNotIn("supabase", serialized.lower())
            self.assertNotIn("signed", serialized.lower())

        # Serializer fails closed if called without access/request context
        doc = Document.objects.get(id=doc_id)
        fail_closed_data = DocumentMetadataSerializer(doc).data
        self.assertFalse(fail_closed_data["is_owner"])
        self.assertEqual(fail_closed_data["permission"], "NONE")
        self.assertFalse(fail_closed_data["can_download"])
        self.assertIsNone(fail_closed_data["active_share_count"])

    # ------------------------------------------------------------------
    # Task 6: Audit tampering detection & failed-op non-logging
    # ------------------------------------------------------------------

    def test_audit_chain_detects_sql_tampering_and_admin_blocks_edits(self):
        owner_client, owner_csrf = self._login_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        self._share(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")

        # Failed duplicate share must NOT create a second DOCUMENT_SHARED event
        dup = self._share(owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD")
        self.assertEqual(dup.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            AuditLog.objects.filter(
                action=AuditLog.Action.DOCUMENT_SHARED,
                document_id_snapshot=doc_id,
            ).count(),
            1,
        )

        valid, offending = AuditLog.verify_chain()
        self.assertTrue(valid)
        self.assertIsNone(offending)

        # Admin explicitly forbids add/change/delete
        audit_admin = AuditLogAdmin(AuditLog, AdminSite())
        rf = RequestFactory()
        req = rf.get("/admin/")
        req.user = self.owner
        self.assertFalse(audit_admin.has_add_permission(req))
        self.assertFalse(audit_admin.has_change_permission(req))
        self.assertFalse(audit_admin.has_delete_permission(req))

        # Simulate raw SQL tampering bypassing ORM protections
        target_entry = AuditLog.objects.order_by("id").first()
        with connections["default"].cursor() as cursor:
            cursor.execute(
                "UPDATE audit_auditlog SET actor_email = %s WHERE id = %s",
                ["tampered@example.com", target_entry.id],
            )

        tampered_valid, tampered_id = AuditLog.verify_chain()
        self.assertFalse(tampered_valid)
        self.assertEqual(tampered_id, target_entry.id)


class ConcurrentSharingTransactionTests(TransactionTestCase):
    """Real multi-threaded PostgreSQL transaction tests for concurrency safety."""

    def setUp(self):
        cache.clear()
        self.fake_storage = FakeStorageService()
        self.storage_patcher = patch(
            "apps.documents.views.get_storage_service",
            side_effect=lambda: self.fake_storage,
        )
        self.storage_patcher.start()
        self.addCleanup(self.storage_patcher.stop)

        self.owner = User.objects.create_user(
            email="conc_owner@example.com",
            password=TEST_PASSWORD,
            full_name="Concurrent Owner",
        )
        self.recipient = User.objects.create_user(
            email="conc_recipient@example.com",
            password=TEST_PASSWORD,
            full_name="Concurrent Recipient",
        )

    def _new_authed_client(self, user) -> tuple[APIClient, str]:
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get(reverse("auth-csrf")).data["csrfToken"]
        resp = client.post(
            reverse("auth-login"),
            data={"email": user.email, "password": TEST_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        return client, client.get(reverse("auth-csrf")).data["csrfToken"]

    def test_concurrent_duplicate_share_requests_and_audit_chain_remain_consistent(self):
        c1, csrf1 = self._new_authed_client(self.owner)
        c2, csrf2 = self._new_authed_client(self.owner)

        upload = c1.post(
            reverse("document-upload"),
            data={
                "title": "Concurrent Doc",
                "file": SimpleUploadedFile("c.pdf", PDF_BYTES, content_type="application/pdf"),
            },
            format="multipart",
            HTTP_X_CSRFTOKEN=csrf1,
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED)
        doc_id = upload.data["id"]

        share_url = reverse("document-shares", kwargs={"document_id": doc_id})
        barrier = threading.Barrier(2)
        results: list[int] = []
        lock = threading.Lock()

        def worker(client: APIClient, csrf: str):
            try:
                barrier.wait(timeout=5)
                resp = client.post(
                    share_url,
                    data={"recipient_email": self.recipient.email, "permission": "VIEW"},
                    format="json",
                    HTTP_X_CSRFTOKEN=csrf,
                )
                with lock:
                    results.append(resp.status_code)
            finally:
                connections.close_all()

        t1 = threading.Thread(target=worker, args=(c1, csrf1))
        t2 = threading.Thread(target=worker, args=(c2, csrf2))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        self.assertEqual(sorted(results), [status.HTTP_201_CREATED, status.HTTP_409_CONFLICT])
        self.assertEqual(
            DocumentShare.objects.filter(document_id=doc_id, is_active=True).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action=AuditLog.Action.DOCUMENT_SHARED,
                document_id_snapshot=doc_id,
            ).count(),
            1,
        )
        valid, offending = AuditLog.verify_chain()
        self.assertTrue(valid, f"Audit chain broken at id={offending}")

    def test_concurrent_audit_logging_maintains_unbroken_hash_chain(self):
        barrier = threading.Barrier(4)
        errors: list[Exception] = []

        def log_worker(idx: int):
            try:
                barrier.wait(timeout=5)
                AuditLog.objects.record(
                    action=AuditLog.Action.USER_LOGIN,
                    actor=self.owner,
                    metadata={"worker": idx},
                )
            except Exception as exc:
                errors.append(exc)
            finally:
                connections.close_all()

        threads = [threading.Thread(target=log_worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        self.assertEqual(errors, [])
        self.assertEqual(AuditLog.objects.count(), 4)
        valid, offending = AuditLog.verify_chain()
        self.assertTrue(valid, f"Audit chain broken at id={offending}")

    def test_concurrent_revocation_and_access_leaves_no_stale_state(self):
        owner_client, owner_csrf = self._new_authed_client(self.owner)
        rec_client, _ = self._new_authed_client(self.recipient)

        upload = owner_client.post(
            reverse("document-upload"),
            data={
                "title": "Race Doc",
                "file": SimpleUploadedFile("r.pdf", PDF_BYTES, content_type="application/pdf"),
            },
            format="multipart",
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED)
        doc_id = upload.data["id"]

        share_resp = owner_client.post(
            reverse("document-shares", kwargs={"document_id": doc_id}),
            data={"recipient_email": self.recipient.email, "permission": "DOWNLOAD"},
            format="json",
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        share_id = share_resp.data["id"]

        barrier = threading.Barrier(2)
        statuses: dict[str, int] = {}
        lock = threading.Lock()

        def revoke_worker():
            try:
                barrier.wait(timeout=5)
                resp = owner_client.delete(
                    reverse("share-detail", kwargs={"share_id": share_id}),
                    HTTP_X_CSRFTOKEN=owner_csrf,
                )
                with lock:
                    statuses["revoke"] = resp.status_code
            finally:
                connections.close_all()

        def access_worker():
            try:
                barrier.wait(timeout=5)
                resp = rec_client.get(reverse("document-download", kwargs={"document_id": doc_id}))
                with lock:
                    statuses["access"] = resp.status_code
            finally:
                connections.close_all()

        t1 = threading.Thread(target=revoke_worker)
        t2 = threading.Thread(target=access_worker)
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        self.assertEqual(statuses["revoke"], status.HTTP_200_OK)
        self.assertIn(statuses["access"], {status.HTTP_200_OK, status.HTTP_404_NOT_FOUND})
        self.assertFalse(DocumentShare.objects.get(id=share_id).is_active)

        # Post-race: recipient MUST be denied on every subsequent request
        self.assertEqual(
            rec_client.get(reverse("document-detail", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            rec_client.get(reverse("document-download", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        valid, offending = AuditLog.verify_chain()
        self.assertTrue(valid, f"Audit chain broken at id={offending}")
