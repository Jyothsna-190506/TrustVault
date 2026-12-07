"""Private Supabase Storage service module.

All document storage access flows through this module using the backend-only
service-role key. Public URLs and unrestricted signed URLs are never generated.
"""

from django.conf import settings
from storage3.exceptions import StorageApiError, StorageException
from supabase import Client, create_client


class StorageError(Exception):
    """Base exception for storage failures."""


class StorageConfigurationError(StorageError):
    """Raised when required Supabase storage environment settings are missing."""


class StorageObjectNotFoundError(StorageError):
    """Raised when a referenced object does not exist in the private bucket."""


class StorageOperationError(StorageError):
    """Raised when an upload, download, or delete operation fails."""


def _is_not_found_error(exc: Exception) -> bool:
    """Return True if a Supabase storage exception indicates a missing object."""
    status_code = getattr(exc, "status", None) or getattr(exc, "status_code", None)
    if str(status_code) == "404":
        return True
    message = str(exc).lower()
    return "not found" in message or "404" in message


class SupabaseStorageService:
    """Wrapper around the Supabase Storage SDK for private bucket operations."""

    def __init__(self, url: str, service_role_key: str, bucket: str):
        if not url or not service_role_key or not bucket:
            raise StorageConfigurationError("Document storage service is not configured.")
        self.bucket = bucket
        self._client: Client = create_client(url, service_role_key)

    def upload_bytes(self, storage_path: str, data: bytes, content_type: str) -> None:
        """Upload raw file bytes into the private bucket without overwriting existing objects."""
        try:
            self._client.storage.from_(self.bucket).upload(
                path=storage_path,
                file=data,
                file_options={
                    "content-type": content_type,
                    "upsert": "false",
                },
            )
        except (StorageApiError, StorageException, Exception) as exc:
            raise StorageOperationError("Unable to store document securely.") from exc

    def download_bytes(self, storage_path: str, bucket: str | None = None) -> bytes:
        """Fetch raw file bytes from the private bucket."""
        target_bucket = bucket or self.bucket
        try:
            payload = self._client.storage.from_(target_bucket).download(storage_path)
            if not isinstance(payload, (bytes, bytearray)):
                raise StorageOperationError("Unexpected response from document storage.")
            return bytes(payload)
        except StorageError:
            raise
        except (StorageApiError, StorageException, Exception) as exc:
            if _is_not_found_error(exc):
                raise StorageObjectNotFoundError("Document content is unavailable.") from exc
            raise StorageOperationError("Unable to retrieve document content.") from exc

    def delete_object(self, storage_path: str, bucket: str | None = None) -> bool:
        """Delete an object from the private bucket.

        Returns True if the object was already missing in storage, False if deleted now.
        """
        target_bucket = bucket or self.bucket
        try:
            result = self._client.storage.from_(target_bucket).remove([storage_path])
            if isinstance(result, list) and len(result) == 0:
                return True
            return False
        except (StorageApiError, StorageException, Exception) as exc:
            if _is_not_found_error(exc):
                return True
            raise StorageOperationError("Unable to delete document from storage.") from exc


def get_storage_service() -> SupabaseStorageService:
    """Construct a SupabaseStorageService from Django settings."""
    return SupabaseStorageService(
        url=getattr(settings, "SUPABASE_URL", "").strip(),
        service_role_key=getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "").strip(),
        bucket=getattr(settings, "SUPABASE_STORAGE_BUCKET", "").strip(),
    )
