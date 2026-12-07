"""Automated security and functional tests for document sharing and immediate revocation."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import GENESIS_HASH, AuditLog
from apps.documents.models import Document
from apps.documents.tests import FakeStorageService, PDF_BYTES, make_valid_docx_bytes
from apps.sharing.models import DocumentShare

User = get_user_model()

TEST_PASSWORD = "TrustVault!ShareTest#2026"


class DocumentSharingSecurityTests(APITestCase):
    """Covers sharing, VIEW/DOWNLOAD enforcement, immediate revocation, isolation, and audit."""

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
            email="owner@example.com",
            password=TEST_PASSWORD,
            full_name="Owner User",
        )
        self.recipient = User.objects.create_user(
            email="recipient@example.com",
            password=TEST_PASSWORD,
            full_name="Recipient User",
        )
        self.outsider = User.objects.create_user(
            email="outsider@example.com",
            password=TEST_PASSWORD,
            full_name="Outsider User",
        )

    def _auth_client(self, user) -> tuple[APIClient, str]:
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

    def _upload_doc(
        self,
        client: APIClient,
        csrf: str,
        *,
        filename: str = "policy.pdf",
        content: bytes = PDF_BYTES,
        content_type: str = "application/pdf",
        title: str = "Security Policy",
    ) -> str:
        resp = client.post(
            reverse("document-upload"),
            data={
                "title": title,
                "file": SimpleUploadedFile(filename, content, content_type=content_type),
            },
            format="multipart",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        return resp.data["id"]

    def _share_doc(
        self,
        client: APIClient,
        csrf: str,
        doc_id: str,
        recipient_email: str,
        permission: str = "VIEW",
    ):
        return client.post(
            reverse("document-shares", kwargs={"document_id": doc_id}),
            data={"recipient_email": recipient_email, "permission": permission},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )

    # ------------------------------------------------------------------
    # A. Sharing tests
    # ------------------------------------------------------------------

    def test_owner_can_share_and_handles_invalid_inputs_safely(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)

        # Unregistered email rejected
        unreg = self._share_doc(owner_client, owner_csrf, doc_id, "unknown@example.com", "VIEW")
        self.assertEqual(unreg.status_code, status.HTTP_400_BAD_REQUEST)

        # Self-sharing rejected
        self_share = self._share_doc(owner_client, owner_csrf, doc_id, self.owner.email, "VIEW")
        self.assertEqual(self_share.status_code, status.HTTP_400_BAD_REQUEST)

        # Invalid permission rejected
        bad_perm = self._share_doc(
            owner_client, owner_csrf, doc_id, self.recipient.email, "ADMIN"
        )
        self.assertEqual(bad_perm.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid share with mixed-case email succeeds
        ok = self._share_doc(
            owner_client, owner_csrf, doc_id, "  RECIPIENT@Example.com ", "VIEW"
        )
        self.assertEqual(ok.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ok.data["recipient_email"], self.recipient.email)
        self.assertEqual(ok.data["permission"], "VIEW")
        self.assertTrue(ok.data["is_active"])

        # Duplicate active share prevented cleanly
        dup = self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD")
        self.assertEqual(dup.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(
            DocumentShare.objects.filter(document_id=doc_id, is_active=True).count(),
            1,
        )

    def test_non_owner_cannot_share_or_view_share_management(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD")

        # Outsider gets 404 (does not disclose document existence)
        outsider_client, outsider_csrf = self._auth_client(self.outsider)
        self.assertEqual(
            self._share_doc(
                outsider_client, outsider_csrf, doc_id, self.outsider.email, "VIEW"
            ).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            outsider_client.get(reverse("document-shares", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Recipient can identify the document, so share management returns 403 Forbidden
        recipient_client, recipient_csrf = self._auth_client(self.recipient)
        self.assertEqual(
            self._share_doc(
                recipient_client, recipient_csrf, doc_id, self.outsider.email, "VIEW"
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            recipient_client.get(reverse("document-shares", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_owner_can_update_permission_and_reshare_after_revocation(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_resp = self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")
        share_id = share_resp.data["id"]

        # Upgrade VIEW -> DOWNLOAD
        patch_resp = owner_client.patch(
            reverse("share-detail", kwargs={"share_id": share_id}),
            data={"permission": "DOWNLOAD"},
            format="json",
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(patch_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_resp.data["permission"], "DOWNLOAD")

        # Revoke
        rev_resp = owner_client.delete(
            reverse("share-detail", kwargs={"share_id": share_id}),
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(rev_resp.status_code, status.HTTP_200_OK)

        # Re-share after revocation creates a fresh active share safely
        reshare = self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")
        self.assertEqual(reshare.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(reshare.data["id"], share_id)
        self.assertEqual(DocumentShare.objects.filter(document_id=doc_id).count(), 2)
        self.assertEqual(
            DocumentShare.objects.filter(document_id=doc_id, is_active=True).count(),
            1,
        )

    # ------------------------------------------------------------------
    # B. VIEW permission tests
    # ------------------------------------------------------------------

    def test_view_permission_allows_metadata_and_inline_view_but_denies_download(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")

        recipient_client, _ = self._auth_client(self.recipient)

        # Listed in Shared With Me
        shared_list = recipient_client.get(reverse("document-shared-with-me"))
        self.assertEqual(shared_list.status_code, status.HTTP_200_OK)
        self.assertEqual(shared_list.data["count"], 1)
        item = shared_list.data["results"][0]
        self.assertEqual(item["id"], doc_id)
        self.assertEqual(item["permission"], "VIEW")
        self.assertFalse(item["can_download"])

        # Metadata accessible
        meta = recipient_client.get(reverse("document-detail", kwargs={"document_id": doc_id}))
        self.assertEqual(meta.status_code, status.HTTP_200_OK)
        self.assertFalse(meta.data["is_owner"])
        self.assertEqual(meta.data["permission"], "VIEW")
        self.assertFalse(meta.data["can_download"])

        # Inline view succeeds
        view_resp = recipient_client.get(reverse("document-content", kwargs={"document_id": doc_id}))
        self.assertEqual(view_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(view_resp.content, PDF_BYTES)
        self.assertTrue(view_resp["Content-Disposition"].startswith("inline;"))

        # Download attempts via /content/?download=true, ?disposition=attachment, and /download/ are all denied
        content_url = reverse("document-content", kwargs={"document_id": doc_id})
        download_url = reverse("document-download", kwargs={"document_id": doc_id})

        self.assertEqual(
            recipient_client.get(f"{content_url}?download=true").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            recipient_client.get(f"{content_url}?disposition=attachment").status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            recipient_client.get(download_url).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action=AuditLog.Action.SHARE_ACCESS_DENIED,
                actor=self.recipient,
                document_id_snapshot=doc_id,
            ).count(),
            3,
        )

    def test_view_only_recipient_cannot_bypass_via_non_inline_docx_content_endpoint(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        docx_bytes = make_valid_docx_bytes()
        doc_id = self._upload_doc(
            owner_client,
            owner_csrf,
            filename="contract.docx",
            content=docx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            title="Contract",
        )
        self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW")

        recipient_client, _ = self._auth_client(self.recipient)
        resp = recipient_client.get(reverse("document-content", kwargs={"document_id": doc_id}))
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    # ------------------------------------------------------------------
    # C. DOWNLOAD permission tests
    # ------------------------------------------------------------------

    def test_download_permission_allows_metadata_inline_view_and_download(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        self._share_doc(owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD")

        recipient_client, _ = self._auth_client(self.recipient)

        meta = recipient_client.get(reverse("document-detail", kwargs={"document_id": doc_id}))
        self.assertEqual(meta.status_code, status.HTTP_200_OK)
        self.assertTrue(meta.data["can_download"])

        view_resp = recipient_client.get(reverse("document-content", kwargs={"document_id": doc_id}))
        self.assertEqual(view_resp.status_code, status.HTTP_200_OK)
        self.assertTrue(view_resp["Content-Disposition"].startswith("inline;"))

        dl_resp = recipient_client.get(reverse("document-download", kwargs={"document_id": doc_id}))
        self.assertEqual(dl_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(dl_resp.content, PDF_BYTES)
        self.assertTrue(dl_resp["Content-Disposition"].startswith("attachment;"))

        dl_via_query = recipient_client.get(
            f"{reverse('document-content', kwargs={'document_id': doc_id})}?download=true"
        )
        self.assertEqual(dl_via_query.status_code, status.HTTP_200_OK)
        self.assertTrue(dl_via_query["Content-Disposition"].startswith("attachment;"))

    # ------------------------------------------------------------------
    # D. Immediate revocation tests
    # ------------------------------------------------------------------

    def test_immediate_revocation_blocks_all_recipient_endpoints_and_preserves_document(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_resp = self._share_doc(
            owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD"
        )
        share_id = share_resp.data["id"]

        recipient_client, _ = self._auth_client(self.recipient)
        detail_url = reverse("document-detail", kwargs={"document_id": doc_id})
        content_url = reverse("document-content", kwargs={"document_id": doc_id})
        download_url = reverse("document-download", kwargs={"document_id": doc_id})

        # Confirm access works before revocation
        self.assertEqual(recipient_client.get(detail_url).status_code, status.HTTP_200_OK)
        self.assertEqual(recipient_client.get(content_url).status_code, status.HTTP_200_OK)
        self.assertEqual(recipient_client.get(download_url).status_code, status.HTTP_200_OK)

        # Owner revokes share
        revoke_resp = owner_client.delete(
            reverse("share-detail", kwargs={"share_id": share_id}),
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(revoke_resp.status_code, status.HTTP_200_OK)

        share_obj = DocumentShare.objects.get(id=share_id)
        self.assertFalse(share_obj.is_active)
        self.assertIsNotNone(share_obj.revoked_at)
        self.assertEqual(share_obj.revoked_by_id, self.owner.id)
        self.assertTrue(Document.objects.filter(id=doc_id).exists())

        # Recipient immediately loses all access even using old document URLs
        shared_list = recipient_client.get(reverse("document-shared-with-me"))
        self.assertEqual(shared_list.data["count"], 0)
        self.assertEqual(recipient_client.get(detail_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(recipient_client.get(content_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(recipient_client.get(download_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_non_owner_cannot_revoke_or_modify_share(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_id = self._share_doc(
            owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW"
        ).data["id"]

        share_url = reverse("share-detail", kwargs={"share_id": share_id})

        # Recipient cannot escalate or revoke their share (403)
        recipient_client, recipient_csrf = self._auth_client(self.recipient)
        self.assertEqual(
            recipient_client.patch(
                share_url,
                data={"permission": "DOWNLOAD"},
                format="json",
                HTTP_X_CSRFTOKEN=recipient_csrf,
            ).status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            recipient_client.delete(share_url, HTTP_X_CSRFTOKEN=recipient_csrf).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Unrelated outsider gets 404
        outsider_client, outsider_csrf = self._auth_client(self.outsider)
        self.assertEqual(
            outsider_client.delete(share_url, HTTP_X_CSRFTOKEN=outsider_csrf).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertTrue(DocumentShare.objects.get(id=share_id).is_active)

    # ------------------------------------------------------------------
    # E. Isolation & owner continuity tests
    # ------------------------------------------------------------------

    def test_isolation_recipient_cannot_delete_and_owner_retains_full_access(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)
        share_id = self._share_doc(
            owner_client, owner_csrf, doc_id, self.recipient.email, "DOWNLOAD"
        ).data["id"]

        # Unrelated outsider cannot access any endpoint
        outsider_client, _ = self._auth_client(self.outsider)
        self.assertEqual(
            outsider_client.get(reverse("document-detail", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            outsider_client.get(reverse("document-content", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertEqual(
            outsider_client.get(reverse("document-download", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Recipient cannot delete owner's document
        recipient_client, recipient_csrf = self._auth_client(self.recipient)
        del_attempt = recipient_client.delete(
            reverse("document-detail", kwargs={"document_id": doc_id}),
            HTTP_X_CSRFTOKEN=recipient_csrf,
        )
        self.assertEqual(del_attempt.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Document.objects.filter(id=doc_id).exists())

        # Owner retains full access after sharing and after revoking
        owner_client.delete(
            reverse("share-detail", kwargs={"share_id": share_id}),
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(
            owner_client.get(reverse("document-detail", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            owner_client.get(reverse("document-content", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            owner_client.get(reverse("document-download", kwargs={"document_id": doc_id})).status_code,
            status.HTTP_200_OK,
        )

    # ------------------------------------------------------------------
    # F. Audit logging, hash chain, and immutability tests
    # ------------------------------------------------------------------

    def test_sharing_audit_events_and_hash_chain_integrity(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        doc_id = self._upload_doc(owner_client, owner_csrf)

        share_id = self._share_doc(
            owner_client, owner_csrf, doc_id, self.recipient.email, "VIEW"
        ).data["id"]
        owner_client.patch(
            reverse("share-detail", kwargs={"share_id": share_id}),
            data={"permission": "DOWNLOAD"},
            format="json",
            HTTP_X_CSRFTOKEN=owner_csrf,
        )

        recipient_client, _ = self._auth_client(self.recipient)
        recipient_client.get(reverse("document-content", kwargs={"document_id": doc_id}))
        recipient_client.get(reverse("document-download", kwargs={"document_id": doc_id}))

        owner_client.delete(
            reverse("share-detail", kwargs={"share_id": share_id}),
            HTTP_X_CSRFTOKEN=owner_csrf,
        )

        actions = list(AuditLog.objects.order_by("id").values_list("action", flat=True))
        self.assertIn(AuditLog.Action.DOCUMENT_SHARED, actions)
        self.assertIn(AuditLog.Action.DOCUMENT_SHARE_PERMISSION_CHANGED, actions)
        self.assertIn(AuditLog.Action.SHARED_DOCUMENT_VIEWED, actions)
        self.assertIn(AuditLog.Action.SHARED_DOCUMENT_DOWNLOADED, actions)
        self.assertIn(AuditLog.Action.DOCUMENT_SHARE_REVOKED, actions)

        # Verify entire hash chain from genesis to latest
        expected_prev = GENESIS_HASH
        for entry in AuditLog.objects.order_by("id"):
            self.assertEqual(entry.previous_hash, expected_prev)
            self.assertTrue(entry.verify_entry_hash())
            expected_prev = entry.entry_hash

        # Verify audit records remain immutable
        sample_entry = AuditLog.objects.first()
        with self.assertRaises(PermissionDenied):
            sample_entry.action = AuditLog.Action.ACCESS_DENIED
            sample_entry.save()
        with self.assertRaises(PermissionDenied):
            sample_entry.delete()
        with self.assertRaises(PermissionDenied):
            AuditLog.objects.filter(pk=sample_entry.pk).update(actor_email="evil@example.com")
