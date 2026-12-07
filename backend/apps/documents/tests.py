"""Automated security and functional tests for document management."""

import hashlib
import io
import zipfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from apps.audit.models import AuditLog
from apps.documents.models import Document
from apps.documents.storage import (
    StorageConfigurationError,
    StorageObjectNotFoundError,
    StorageOperationError,
)
from apps.documents.validators import sanitize_filename, sanitize_header_filename

User = get_user_model()

TEST_PASSWORD = "TrustVault!DocTest#2026"
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
JPEG_BYTES = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
TXT_BYTES = b"TrustVault confidential security report.\nLine 2."


def make_valid_docx_bytes() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")
    return buf.getvalue()


class FakeStorageService:
    """In-memory fake replacing SupabaseStorageService during automated tests."""

    def __init__(self, bucket: str = "test-private-bucket"):
        self.bucket = bucket
        self.objects: dict[str, bytes] = {}
        self.fail_upload = False
        self.fail_download = False
        self.fail_delete = False
        self.deleted_paths: list[str] = []

    def upload_bytes(self, storage_path: str, data: bytes, content_type: str) -> None:
        if self.fail_upload:
            raise StorageOperationError("Unable to store document securely.")
        self.objects[storage_path] = data

    def download_bytes(self, storage_path: str, bucket: str | None = None) -> bytes:
        if self.fail_download:
            raise StorageOperationError("Unable to retrieve document content.")
        if storage_path not in self.objects:
            raise StorageObjectNotFoundError("Document content is unavailable.")
        return self.objects[storage_path]

    def delete_object(self, storage_path: str, bucket: str | None = None) -> bool:
        if self.fail_delete:
            raise StorageOperationError("Unable to delete document from storage.")
        self.deleted_paths.append(storage_path)
        if storage_path not in self.objects:
            return True
        del self.objects[storage_path]
        return False


class DocumentSecurityTests(APITestCase):
    """Covers upload validation, isolation, private content streaming, deletion, and audits."""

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
            full_name="Document Owner",
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password=TEST_PASSWORD,
            full_name="Other User",
        )

        self.upload_url = reverse("document-upload")
        self.list_url = reverse("document-list")

    def _auth_client(self, user) -> tuple[APIClient, str]:
        client = APIClient(enforce_csrf_checks=True)
        csrf = client.get(reverse("auth-csrf")).data["csrfToken"]
        login_resp = client.post(
            reverse("auth-login"),
            data={"email": user.email, "password": TEST_PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        rotated_csrf = client.get(reverse("auth-csrf")).data["csrfToken"]
        return client, rotated_csrf

    def _upload_sample(
        self,
        client: APIClient,
        csrf: str,
        *,
        filename: str = "report.pdf",
        content: bytes = PDF_BYTES,
        content_type: str = "application/pdf",
        title: str = "Quarterly Report",
    ):
        uploaded = SimpleUploadedFile(filename, content, content_type=content_type)
        data = {"file": uploaded}
        if title is not None:
            data["title"] = title
        return client.post(
            self.upload_url,
            data=data,
            format="multipart",
            HTTP_X_CSRFTOKEN=csrf,
        )

    # ------------------------------------------------------------------
    # Upload tests
    # ------------------------------------------------------------------

    def test_authenticated_upload_succeeds_for_supported_formats_and_computes_sha256(self):
        client, csrf = self._auth_client(self.owner)
        docx_bytes = make_valid_docx_bytes()

        cases = [
            ("secret.pdf", PDF_BYTES, "application/pdf"),
            ("diagram.png", PNG_BYTES, "image/png"),
            ("photo.jpg", JPEG_BYTES, "image/jpeg"),
            ("notes.txt", TXT_BYTES, "text/plain"),
            (
                "contract.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        ]

        for filename, raw_bytes, mime in cases:
            resp = self._upload_sample(
                client,
                csrf,
                filename=filename,
                content=raw_bytes,
                content_type=mime,
                title=filename,
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED, resp.data)
            expected_hash = hashlib.sha256(raw_bytes).hexdigest()
            self.assertEqual(resp.data["sha256_hash"], expected_hash)
            self.assertEqual(resp.data["file_size"], len(raw_bytes))
            self.assertEqual(resp.data["mime_type"], mime)
            self.assertNotIn("storage_path", resp.data)
            self.assertNotIn("storage_bucket", resp.data)

            doc = Document.objects.get(id=resp.data["id"])
            self.assertEqual(doc.owner_id, self.owner.id)
            self.assertNotIn(filename, doc.storage_path)
            self.assertIn(str(self.owner.id), doc.storage_path)
            self.assertIn(doc.storage_path, self.fake_storage.objects)

        self.assertEqual(
            AuditLog.objects.filter(action=AuditLog.Action.DOCUMENT_UPLOADED).count(),
            len(cases),
        )

    def test_unauthenticated_and_csrf_missing_uploads_rejected(self):
        anon = APIClient(enforce_csrf_checks=True)
        csrf = anon.get(reverse("auth-csrf")).data["csrfToken"]
        resp = self._upload_sample(anon, csrf)
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

        client, _ = self._auth_client(self.owner)
        no_csrf = client.post(
            self.upload_url,
            data={"file": SimpleUploadedFile("a.txt", TXT_BYTES, content_type="text/plain")},
            format="multipart",
        )
        self.assertEqual(no_csrf.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Document.objects.count(), 0)

    def test_unsupported_and_executable_extensions_rejected(self):
        client, csrf = self._auth_client(self.owner)
        for bad_name, mime in [
            ("malware.exe", "application/octet-stream"),
            ("script.sh", "text/plain"),
            ("page.html", "text/html"),
            ("vector.svg", "image/svg+xml"),
            ("payload.pdf.exe", "application/pdf"),
        ]:
            resp = self._upload_sample(
                client,
                csrf,
                filename=bad_name,
                content=b"MZ\x90\x00test",
                content_type=mime,
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(len(self.fake_storage.objects), 0)

    def test_mime_spoofing_and_signature_mismatches_rejected(self):
        client, csrf = self._auth_client(self.owner)

        # Executable disguised as PDF
        spoof_pdf = self._upload_sample(
            client,
            csrf,
            filename="fake.pdf",
            content=b"MZ\x90\x00executable-payload",
            content_type="application/pdf",
        )
        self.assertEqual(spoof_pdf.status_code, status.HTTP_400_BAD_REQUEST)

        # Mismatched client MIME for .pdf
        wrong_mime = self._upload_sample(
            client,
            csrf,
            filename="report.pdf",
            content=PDF_BYTES,
            content_type="image/png",
        )
        self.assertEqual(wrong_mime.status_code, status.HTTP_400_BAD_REQUEST)

        # Arbitrary ZIP disguised as DOCX
        bad_zip_buf = io.BytesIO()
        with zipfile.ZipFile(bad_zip_buf, "w") as zf:
            zf.writestr("evil.txt", "not a docx")
        spoof_docx = self._upload_sample(
            client,
            csrf,
            filename="fake.docx",
            content=bad_zip_buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertEqual(spoof_docx.status_code, status.HTTP_400_BAD_REQUEST)

        # Binary ELF bytes disguised as .txt
        spoof_txt = self._upload_sample(
            client,
            csrf,
            filename="fake.txt",
            content=b"\x7fELF\x02\x01\x01\x00",
            content_type="text/plain",
        )
        self.assertEqual(spoof_txt.status_code, status.HTTP_400_BAD_REQUEST)

        # Empty file
        empty_txt = self._upload_sample(
            client,
            csrf,
            filename="empty.txt",
            content=b"",
            content_type="text/plain",
        )
        self.assertEqual(empty_txt.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Document.objects.count(), 0)

    @override_settings(MAX_UPLOAD_SIZE_BYTES=64)
    def test_oversized_file_rejected(self):
        client, csrf = self._auth_client(self.owner)
        oversized = b"%PDF-1.4\n" + (b"A" * 100)
        resp = self._upload_sample(
            client,
            csrf,
            filename="large.pdf",
            content=oversized,
            content_type="application/pdf",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(len(self.fake_storage.objects), 0)

    def test_path_traversal_filename_sanitized_and_storage_path_unpredictable(self):
        client, csrf = self._auth_client(self.owner)
        resp = self._upload_sample(
            client,
            csrf,
            filename="../../etc/passwd.txt",
            content=TXT_BYTES,
            content_type="text/plain",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["original_filename"], "passwd.txt")
        doc = Document.objects.get(id=resp.data["id"])
        self.assertNotIn("..", doc.storage_path)
        self.assertNotIn("passwd", doc.storage_path)

    def test_storage_failure_does_not_create_db_record(self):
        self.fake_storage.fail_upload = True
        client, csrf = self._auth_client(self.owner)

        resp = self._upload_sample(client, csrf)
        self.assertEqual(resp.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(
            AuditLog.objects.filter(action=AuditLog.Action.DOCUMENT_UPLOADED).count(),
            0,
        )

    def test_missing_storage_config_fails_safely(self):
        client, csrf = self._auth_client(self.owner)
        with patch(
            "apps.documents.views.get_storage_service",
            side_effect=StorageConfigurationError("Document storage service is not configured."),
        ):
            resp = self._upload_sample(client, csrf)

        self.assertEqual(resp.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertNotIn("SUPABASE", resp.data["detail"])
        self.assertEqual(Document.objects.count(), 0)

    def test_db_failure_cleans_up_uploaded_storage_object(self):
        client, csrf = self._auth_client(self.owner)
        with patch(
            "apps.documents.views.Document.objects.create",
            side_effect=RuntimeError("Simulated DB failure"),
        ):
            with self.assertRaises(RuntimeError):
                self._upload_sample(client, csrf)

        self.assertEqual(Document.objects.count(), 0)
        self.assertEqual(len(self.fake_storage.objects), 0)
        self.assertEqual(len(self.fake_storage.deleted_paths), 1)

    # ------------------------------------------------------------------
    # Listing & metadata tests
    # ------------------------------------------------------------------

    def test_listing_isolation_pagination_and_metadata_access(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        other_client, other_csrf = self._auth_client(self.other_user)

        for i in range(3):
            resp = self._upload_sample(
                owner_client,
                owner_csrf,
                filename=f"owner-{i}.txt",
                content=TXT_BYTES,
                content_type="text/plain",
                title=f"Owner Doc {i}",
            )
            self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        other_upload = self._upload_sample(
            other_client,
            other_csrf,
            filename="other.txt",
            content=TXT_BYTES,
            content_type="text/plain",
            title="Other Secret Doc",
        )
        self.assertEqual(other_upload.status_code, status.HTTP_201_CREATED)
        other_doc_id = other_upload.data["id"]

        # Owner sees only their 3 docs, paginated
        page1 = owner_client.get(f"{self.list_url}?page=1&page_size=2")
        self.assertEqual(page1.status_code, status.HTTP_200_OK)
        self.assertEqual(page1.data["count"], 3)
        self.assertEqual(len(page1.data["results"]), 2)
        self.assertIsNotNone(page1.data["next"])
        for item in page1.data["results"]:
            self.assertNotEqual(item["id"], other_doc_id)
            self.assertNotIn("storage_path", item)
            self.assertNotIn("storage_bucket", item)

        page2 = owner_client.get(f"{self.list_url}?page=2&page_size=2")
        self.assertEqual(page2.status_code, status.HTTP_200_OK)
        self.assertEqual(len(page2.data["results"]), 1)

        # Owner cannot access other user's metadata (returns 404 to prevent existence leak)
        cross_detail = owner_client.get(
            reverse("document-detail", kwargs={"document_id": other_doc_id})
        )
        self.assertEqual(cross_detail.status_code, status.HTTP_404_NOT_FOUND)

        # Invalid UUID returns 404
        invalid_uuid = owner_client.get("/api/documents/not-a-valid-uuid/")
        self.assertEqual(invalid_uuid.status_code, status.HTTP_404_NOT_FOUND)

    # ------------------------------------------------------------------
    # Content viewing & downloading tests
    # ------------------------------------------------------------------

    def test_owner_can_view_and_download_with_secure_headers_and_audit_logs(self):
        # Direct sanitizer checks against header injection and path/control chars
        self.assertEqual(sanitize_filename('my "report";\r\nv1.pdf'), "my _report____v1.pdf")
        header_safe = sanitize_header_filename('my "report";\r\nv1.pdf')
        self.assertNotIn("\r", header_safe)
        self.assertNotIn("\n", header_safe)
        self.assertNotIn('"', header_safe)

        client, csrf = self._auth_client(self.owner)
        upload = self._upload_sample(
            client,
            csrf,
            filename="my report (final).pdf",
            content=PDF_BYTES,
            content_type="application/pdf",
        )
        self.assertEqual(upload.status_code, status.HTTP_201_CREATED, upload.data)
        doc_id = upload.data["id"]
        content_url = reverse("document-content", kwargs={"document_id": doc_id})

        view_resp = client.get(content_url)
        self.assertEqual(view_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(view_resp.content, PDF_BYTES)
        self.assertEqual(view_resp["Content-Type"], "application/pdf")
        self.assertEqual(view_resp["X-Content-Type-Options"], "nosniff")
        self.assertIn("no-store", view_resp["Cache-Control"])
        self.assertIn("private", view_resp["Cache-Control"])
        self.assertTrue(view_resp["Content-Disposition"].startswith("inline;"))
        self.assertNotIn("\r", view_resp["Content-Disposition"])
        self.assertNotIn("\n", view_resp["Content-Disposition"])

        dl_resp = client.get(f"{content_url}?download=true")
        self.assertEqual(dl_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(dl_resp.content, PDF_BYTES)
        self.assertTrue(dl_resp["Content-Disposition"].startswith("attachment;"))

        self.assertEqual(
            AuditLog.objects.filter(
                action=AuditLog.Action.DOCUMENT_VIEWED, document_id_snapshot=doc_id
            ).count(),
            1,
        )
        self.assertEqual(
            AuditLog.objects.filter(
                action=AuditLog.Action.DOCUMENT_DOWNLOADED, document_id_snapshot=doc_id
            ).count(),
            1,
        )

    def test_docx_forces_attachment_disposition(self):
        client, csrf = self._auth_client(self.owner)
        docx_bytes = make_valid_docx_bytes()
        upload = self._upload_sample(
            client,
            csrf,
            filename="memo.docx",
            content=docx_bytes,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        content_url = reverse("document-content", kwargs={"document_id": upload.data["id"]})
        resp = client.get(f"{content_url}?disposition=inline")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp["Content-Disposition"].startswith("attachment;"))

    def test_unauthorized_and_unauthenticated_content_access_rejected(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        upload = self._upload_sample(owner_client, owner_csrf)
        doc_id = upload.data["id"]
        content_url = reverse("document-content", kwargs={"document_id": doc_id})

        anon = APIClient()
        self.assertEqual(anon.get(content_url).status_code, status.HTTP_403_FORBIDDEN)

        other_client, _ = self._auth_client(self.other_user)
        self.assertEqual(other_client.get(content_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            AuditLog.objects.filter(
                action__in=[AuditLog.Action.DOCUMENT_VIEWED, AuditLog.Action.DOCUMENT_DOWNLOADED]
            ).count(),
            0,
        )

    # ------------------------------------------------------------------
    # Deletion tests
    # ------------------------------------------------------------------

    def test_owner_can_delete_document_and_audit_preserves_hash_chain(self):
        client, csrf = self._auth_client(self.owner)
        upload = self._upload_sample(client, csrf)
        doc_id = upload.data["id"]
        doc = Document.objects.get(id=doc_id)
        storage_path = doc.storage_path
        detail_url = reverse("document-detail", kwargs={"document_id": doc_id})

        # CSRF required for DELETE
        self.assertEqual(client.delete(detail_url).status_code, status.HTTP_403_FORBIDDEN)

        del_resp = client.delete(detail_url, HTTP_X_CSRFTOKEN=csrf)
        self.assertEqual(del_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Document.objects.filter(id=doc_id).exists())
        self.assertNotIn(storage_path, self.fake_storage.objects)

        deleted_audit = AuditLog.objects.get(
            action=AuditLog.Action.DOCUMENT_DELETED,
            document_id_snapshot=doc_id,
        )
        self.assertEqual(deleted_audit.actor_id, self.owner.id)
        self.assertTrue(deleted_audit.verify_entry_hash())

    def test_other_user_and_unauthenticated_cannot_delete_document(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        upload = self._upload_sample(owner_client, owner_csrf)
        doc_id = upload.data["id"]
        detail_url = reverse("document-detail", kwargs={"document_id": doc_id})

        anon = APIClient(enforce_csrf_checks=True)
        anon_csrf = anon.get(reverse("auth-csrf")).data["csrfToken"]
        self.assertEqual(
            anon.delete(detail_url, HTTP_X_CSRFTOKEN=anon_csrf).status_code,
            status.HTTP_403_FORBIDDEN,
        )

        other_client, other_csrf = self._auth_client(self.other_user)
        self.assertEqual(
            other_client.delete(detail_url, HTTP_X_CSRFTOKEN=other_csrf).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        self.assertTrue(Document.objects.filter(id=doc_id).exists())
        self.assertEqual(len(self.fake_storage.objects), 1)

    def test_storage_deletion_failure_preserves_db_record_safely(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        upload = self._upload_sample(owner_client, owner_csrf)
        doc_id = upload.data["id"]
        detail_url = reverse("document-detail", kwargs={"document_id": doc_id})

        self.fake_storage.fail_delete = True
        fail_resp = owner_client.delete(detail_url, HTTP_X_CSRFTOKEN=owner_csrf)
        self.assertEqual(fail_resp.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertTrue(Document.objects.filter(id=doc_id).exists())
        self.assertEqual(
            AuditLog.objects.filter(action=AuditLog.Action.DOCUMENT_DELETED).count(),
            0,
        )

        # Retry succeeds once storage recovers
        self.fake_storage.fail_delete = False
        retry_resp = owner_client.delete(detail_url, HTTP_X_CSRFTOKEN=owner_csrf)
        self.assertEqual(retry_resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Document.objects.filter(id=doc_id).exists())

    def test_missing_storage_object_during_deletion_cleans_up_db_safely(self):
        owner_client, owner_csrf = self._auth_client(self.owner)
        upload = self._upload_sample(owner_client, owner_csrf)
        doc_id = upload.data["id"]
        doc = Document.objects.get(id=doc_id)
        # Simulate object already missing from storage
        del self.fake_storage.objects[doc.storage_path]

        resp = owner_client.delete(
            reverse("document-detail", kwargs={"document_id": doc_id}),
            HTTP_X_CSRFTOKEN=owner_csrf,
        )
        self.assertEqual(resp.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Document.objects.filter(id=doc_id).exists())
        audit_entry = AuditLog.objects.get(
            action=AuditLog.Action.DOCUMENT_DELETED,
            document_id_snapshot=doc_id,
        )
        self.assertTrue(audit_entry.metadata.get("storage_already_missing"))
