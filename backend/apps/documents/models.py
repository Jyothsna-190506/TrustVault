import uuid

from django.conf import settings
from django.db import models


class Document(models.Model):
    """Metadata for a private document stored in a private Supabase Storage bucket."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_documents",
    )
    title = models.CharField(max_length=255)
    original_filename = models.CharField(max_length=255)
    storage_bucket = models.CharField(max_length=128)
    storage_path = models.CharField(max_length=512, unique=True)
    mime_type = models.CharField(max_length=127)
    file_size = models.PositiveBigIntegerField()
    sha256_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="doc_owner_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.id})"
